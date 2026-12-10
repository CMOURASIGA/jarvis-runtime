"""Local-only capacity policy, with no external telemetry."""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager, aclosing
from functools import wraps
from urllib.parse import urlparse

import psutil

# Conservative, provisional available RAM floors in GiB for a 2k context.
# Unknown models require an explicit future evaluation, not an optimistic guess.
REQUIREMENTS = {
    "gemma3:1b": 3.0, "qwen3.5:0.8b": 3.5, "llama3.2:1b": 3.5,
    "llama3.2:3b": 5.0, "qwen3.5:2b": 5.0,
    "gemma3:4b": 6.0, "qwen2.5:7b": 8.0,
}
_LOCK = threading.Lock()

def enabled() -> bool:
    return os.environ.get("KAIZEN_LOCAL_PROFILE") == "1"

def snapshot() -> dict:
    mem = psutil.virtual_memory()
    return {"available_gib": round(mem.available / 2**30, 2),
            "total_gib": round(mem.total / 2**30, 2),
            "profile_enabled": enabled(), "requirements": dict(REQUIREMENTS)}

def check(model: str, available_bytes: int) -> None:
    required = REQUIREMENTS.get(model)
    if required is None:
        raise RuntimeError("Kaizen: modelo não homologado para o perfil local.")
    if available_bytes < required * 2**30:
        raise RuntimeError(f"Kaizen: RAM insuficiente para {model}; mínimo provisório {required:g} GiB livres.")

@contextmanager
def lease(host: str, model: str):
    if not enabled():
        yield
        return
    if urlparse(host).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Kaizen: perfil local não permite servidor Ollama remoto.")
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError("Kaizen: outro processamento está em andamento.")
    try:
        check(model, psutil.virtual_memory().available)
        yield
    finally:
        _LOCK.release()

def guarded(fn):
    @wraps(fn)
    def wrapper(self, *args, **kwargs):
        with lease(self._host, kwargs["model"]):
            return fn(self, *args, **kwargs)
    return wrapper

def guarded_stream(fn):
    @wraps(fn)
    async def wrapper(self, *args, **kwargs):
        with lease(self._host, kwargs["model"]):
            async with aclosing(fn(self, *args, **kwargs)) as stream:
                async for chunk in stream:
                    yield chunk
    return wrapper
