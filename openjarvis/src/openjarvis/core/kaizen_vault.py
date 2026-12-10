"""Windows current-user DPAPI vault. No plaintext file or non-Windows fallback.
Only for loopback personal installations; not a remote authentication mechanism.
"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import tempfile
import threading

_LOCK = threading.RLock()
FLAG = "KAIZEN_CF_VAULT_ENABLED"

def available():
    return os.name == "nt" and bool(os.environ.get("LOCALAPPDATA"))

def enabled():
    return os.environ.get("KAIZEN_LOCAL_PROFILE") == "1" and os.environ.get(FLAG) == "1"

def path():
    if not available():
        raise OSError("Windows DPAPI indisponível")
    return Path(os.environ["LOCALAPPDATA"]) / "ConsultServices" / "Kaizen" / "workers-ai.dpapi"

class Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

def crypt(data, decrypt=False):
    if not available():
        raise OSError("Windows DPAPI indisponível")
    source = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    inp = Blob(len(data), source)
    out = Blob()
    dll = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    fn = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    try:
        if not fn(ctypes.byref(inp), None, None, None, None, 1, ctypes.byref(out)):
            raise OSError("Operação DPAPI falhou")
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.memset(source, 0, len(data))
        if out.pbData:
            ctypes.memset(out.pbData, 0, out.cbData)
            kernel.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))

def validate(account, token):
    if not isinstance(account,str) or not re.fullmatch(r"[a-fA-F0-9]{32}",account):
        raise ValueError("Account ID inválido.")
    if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{20,256}",token):
        raise ValueError("Formato de token inválido.")
    return account.lower(),token

def save(account, token):
    account,token=validate(account,token)
    with _LOCK:
        target=path()
        target.parent.mkdir(parents=True,exist_ok=True)
        data=crypt(json.dumps({"account":account,"token":token,"free_confirmed":True}).encode("utf-8"))
        fd,temp=tempfile.mkstemp(prefix=".vault-",dir=target.parent)
        try:
            with os.fdopen(fd,"wb") as fp:
                fp.write(data)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(temp,target)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

def load():
    with _LOCK:
        try:
            target=path()
            with target.open("rb") as fp:
                data=fp.read(16385)
            if len(data)>16384:
                raise ValueError("Cofre inválido")
            row=json.loads(crypt(data,decrypt=True))
            if row.get("free_confirmed") is not True:
                raise ValueError("Plano não confirmado")
            return validate(row["account"],row["token"])
        except FileNotFoundError:
            return None

def remove():
    with _LOCK:
        path().unlink(missing_ok=True)
