"""Read-only local startup checks. No installation, secrets or remote inference."""
import os
import socket
import sys
from pathlib import Path
import httpx
from openjarvis.core import kaizen_capacity as capacity, kaizen_vault as vault

def main():
    checks = []
    def check(name, ok, detail):
        checks.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'} | {name} | {detail}")
    check("Windows e perfil local", os.name == "nt" and capacity.enabled(), "Windows com KAIZEN_LOCAL_PROFILE=1")
    check("Cofre DPAPI", vault.available(), "Proteção local disponível")
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8000))
            free = True
        except OSError:
            free = False
    check("Porta 8000", free, "Livre" if free else "Encerre a instância anterior do Kaizen")
    try:
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=3) as client:
            r = client.get("http://127.0.0.1:11434/api/tags")
            r.raise_for_status()
            models = {m["name"] for m in r.json()["models"]}
        check("Ollama local", True, "Conectado")
        check("Modelo padrão", "gemma3:4b" in models, "gemma3:4b instalado" if "gemma3:4b" in models else "Instale o modelo padrão antes de usar respostas locais")
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        check("Ollama local", False, "Inicie Ollama; nenhuma solicitação externa efetuada")
    available = capacity.snapshot()["available_gib"]
    print(f"INFO | RAM livre | {available} GiB; proteção em tempo de execução permanece ativa")
    print("RESULTADO:", "PASS" if all(checks) else "FAIL")
    return 0 if all(checks) else 1

if __name__ == "__main__":
    sys.exit(main())
