"""Explicit, isolated, public-question-only Cloudflare pilot."""
from __future__ import annotations

import os
import re
import threading
from typing import Any

import httpx

from openjarvis.core.kaizen_capacity import enabled as local_profile

MODEL = "@cf/google/gemma-4-26b-a4b-it"
_LOCK = threading.Lock()
_attempts = 0
_neurons = 0.0
MAX_ATTEMPTS = 100

class CloudflareError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status

def credentials() -> tuple[str, str] | None:
    account = os.environ.get("KAIZEN_CF_ACCOUNT_ID", "").strip()
    token = os.environ.get("KAIZEN_CF_TOKEN", "").strip()
    if (local_profile() and os.environ.get("KAIZEN_CF_FREE_CONFIRMED") == "1"
            and re.fullmatch(r"[a-fA-F0-9]{32}", account) and token):
        return account, token
    return None

def status() -> dict[str, Any]:
    return {"configured": credentials() is not None, "model": MODEL,
            "session_attempts": _attempts, "session_limit": MAX_ATTEMPTS,
            "session_neurons_reported": round(_neurons, 4)}

def ask(prompt: str, *, consent: bool, transport=None) -> dict:
    global _attempts, _neurons
    if consent is not True:
        raise CloudflareError(403, "Confirme o envio exclusivo de uma pergunta pública à Cloudflare.")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 4000:
        raise CloudflareError(400, "Informe uma pergunta pública de até 4.000 caracteres.")
    keys = credentials()
    if keys is None:
        raise CloudflareError(503, "Cloudflare não configurada no perfil gratuito autorizado.")
    if not _LOCK.acquire(blocking=False):
        raise CloudflareError(429, "Já existe uma solicitação remota em andamento.")
    try:
        if _attempts >= MAX_ATTEMPTS:
            raise CloudflareError(429, "Limite preventivo desta sessão atingido. Confira a franquia no painel Cloudflare.")
        account, token = keys
        _attempts += 1
        payload = {
            "messages": [
                {"role": "system", "content": "Você é Kaizen, assistente da Consult Services. Responda diretamente em português do Brasil. Não invente fontes nem alegue acesso à internet, arquivos ou informações atuais."},
                {"role": "user", "content": prompt.strip()},
            ],
            "chat_template_kwargs": {"enable_thinking": False},
            "max_completion_tokens": 1024,
            "temperature": 0.3,
            "stream": False,
            "store": False,
        }
        try:
            with httpx.Client(timeout=120, follow_redirects=False, trust_env=False, transport=transport) as client:
                response = client.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODEL}",
                    headers={"Authorization": f"Bearer {token}"},
                    json=payload,
                )
            if response.status_code == 429:
                raise CloudflareError(429, "Cota ou limite da Cloudflare atingido. Nenhuma tentativa adicional foi realizada.")
            if response.status_code in (401, 403):
                raise CloudflareError(403, "Credencial Cloudflare inválida ou sem permissão.")
            if response.status_code == 402:
                raise CloudflareError(402, "Cloudflare exige pagamento. Operação interrompida.")
            if response.status_code != 200:
                raise CloudflareError(502, "Cloudflare indisponível ou solicitação recusada.")
            data = response.json()
            if data.get("success") is not True:
                raise CloudflareError(502, "Cloudflare não confirmou a solicitação.")
            result = data["result"]
            usage = result.get("usage") or {}
            neurons = usage.get("neurons")
            if isinstance(neurons, (int, float)) and 0 <= neurons < float("inf"):
                _neurons += neurons
            choice = result["choices"][0]
            content = choice["message"].get("content")
            if not isinstance(content, str) or not content.strip():
                raise CloudflareError(502, "O modelo não gerou uma resposta final. Nenhuma repetição automática foi feita.")
            return {"content": content, "finish_reason": choice.get("finish_reason"),
                    "usage": {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens", "neurons") if k in usage}}
        except CloudflareError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            raise CloudflareError(502, "Falha de comunicação com a Cloudflare. Nenhuma repetição automática foi feita.") from None
    finally:
        _LOCK.release()
