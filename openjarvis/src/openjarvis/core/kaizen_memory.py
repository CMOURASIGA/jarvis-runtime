"""Explicit, encrypted, scoped local knowledge. No inference or network access."""
import json
import os
import re
import tempfile
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

from openjarvis.core import kaizen_vault as vault
from openjarvis.memory.store import _cross_process_lock

SCOPES = ("personal", "professional", "specialized")
CLASSIFICATIONS = ("private", "public")
MAX_RECORDS = 100
MAX_FILE = 12 * 1024 * 1024
MAX_CONTENT = 16000


def available():
    return os.environ.get("KAIZEN_LOCAL_PROFILE") == "1" and vault.available()


def _path(scope):
    if scope not in SCOPES:
        raise ValueError("Contexto inválido.")
    if not available():
        raise OSError("Memória local Windows indisponível.")
    return vault.path().parent / ("knowledge-" + scope + ".dpapi")


def _load(path):
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_FILE + 1)
    except FileNotFoundError:
        return []
    if len(raw) > MAX_FILE:
        raise OSError("Limite de armazenamento excedido.")
    rows = json.loads(vault.crypt(raw, decrypt=True))
    if not isinstance(rows, list) or len(rows) > MAX_RECORDS:
        raise OSError("Memória inválida.")
    return rows


def _save(path, rows):
    if not rows:
        path.unlink(missing_ok=True)
        return
    raw = vault.crypt(json.dumps(rows, ensure_ascii=False).encode("utf-8"))
    if len(raw) > MAX_FILE:
        raise ValueError("Limite de armazenamento excedido.")
    fd, temp = tempfile.mkstemp(prefix=".knowledge-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _fields(body):
    if set(body) != {"title", "content", "classification", "source"}:
        raise ValueError("Campos inválidos.")
    limits = {"title":160, "content":MAX_CONTENT, "source":300}
    fields = {}
    for key, limit in limits.items():
        value = body[key]
        if not isinstance(value,str) or len(value) > limit or (key != "source" and not value.strip()):
            raise ValueError("Texto inválido ou acima do limite.")
        fields[key] = value.strip()
    if body["classification"] not in CLASSIFICATIONS:
        raise ValueError("Classificação inválida.")
    fields["classification"] = body["classification"]
    return fields


def _norm(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def _retrieve(rows, query):
    tokens = set(re.findall(r"[^\W_]+", _norm(query))) - {"a","o","e","de","da","do","das","dos","em","para","um","uma","qual","quais","sobre"}
    if not tokens:
        return []
    hits = []
    for row in rows:
        title = set(re.findall(r"[^\W_]+", _norm(row["title"])))
        content = row["content"]
        for offset in range(0, len(content), 650):
            chunk = content[offset:offset+850]
            words = set(re.findall(r"[^\W_]+", _norm(chunk)))
            score = 3*len(title & tokens)+len(words & tokens)
            if score:
                hits.append({"id":row["id"],"title":row["title"],"classification":row["classification"],
                             "source":row["source"],"excerpt":chunk,"offset":offset,"score":score})
    hits.sort(key=lambda hit:(-hit["score"],hit["id"],hit["offset"]))
    return hits[:8]


def execute(scope, action, body):
    path = _path(scope)
    with _cross_process_lock(path.with_suffix(".lock")):
        rows = _load(path)
        if action == "list" and body == {}:
            return {"scope":scope,"records":rows,"limit":MAX_RECORDS,"storage":"windows_dpapi"}
        if action == "search":
            if set(body)!={"query"} or not isinstance(body["query"],str) or not 1 <= len(body["query"].strip()) <= 500:
                raise ValueError("Consulta inválida.")
            return {"scope":scope,"hits":_retrieve(rows,body["query"])}
        if action == "create":
            fields = _fields(body)
            if len(rows)>=MAX_RECORDS:
                raise ValueError("Limite de registros atingido.")
            now = datetime.now(timezone.utc).isoformat()
            row = dict(fields,id=uuid.uuid4().hex,created_at=now,updated_at=now,revision=1,scope=scope)
            rows.append(row)
            _save(path,rows)
            return {"record":row}
        if action not in ("update","delete"):
            raise ValueError("Operação inválida.")
        keys = {"id","revision"} | ({"title","content","classification","source"} if action=="update" else set())
        if set(body)!=keys or not isinstance(body["id"],str) or type(body["revision"]) is not int:
            raise ValueError("Solicitação inválida.")
        idx = next((i for i,row in enumerate(rows) if row["id"]==body["id"]),None)
        if idx is None:
            raise LookupError("Registro não encontrado neste contexto.")
        row = rows[idx]
        if row["revision"] != body["revision"]:
            raise RuntimeError("Registro modificado. Atualize a lista.")
        if action=="delete":
            rows.pop(idx)
            _save(path,rows)
            return {"deleted":True}
        fields = _fields({k:body[k] for k in ("title","content","classification","source")})
        row = dict(row,**fields)
        row["revision"] += 1
        row["updated_at"] = datetime.now(timezone.utc).isoformat()
        rows[idx] = row
        _save(path,rows)
        return {"record":row}
