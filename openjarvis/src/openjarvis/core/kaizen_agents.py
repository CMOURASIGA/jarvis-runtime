"""Manual specialist profiles using the existing Kaizen inference and memory gates.

The upstream managed-agent executor, scheduler and tools are deliberately not
started by this pilot: they require a separate authorization and storage audit.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone

from openjarvis.core import kaizen_memory as memory, kaizen_vault as vault
from openjarvis.memory.store import _cross_process_lock

TEMPLATES=(
    ("personal","Assistente pessoal","personal","Organize prioridades, atividades e próximos passos. Diferencie sugestões de compromissos confirmados."),
    ("projects","Gestor de projetos","professional","Analise escopo, prazos, riscos, dependências, responsáveis e critérios de aceite. Não invente indicadores."),
    ("technology","Especialista em tecnologia","specialized","Analise arquitetura, requisitos, segurança, testes e manutenção. Não afirme executar código ou acessar sistemas."),
    ("research","Pesquisador","specialized","Separe evidências, hipóteses e lacunas. Não invente referências ou declare pesquisa externa não realizada."),
    ("business","Consultor de negócios","professional","Analise processos, objetivos, custos, riscos e opções. Separe premissas de resultados comprovados."),
)
MAX_AGENTS=30
_LOCK=threading.RLock()
_REVIEW=None


def _path():
    if not memory.available():
        raise OSError("Perfis restritos ao Windows local.")
    return vault.path().parent/"specialists.dpapi"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _fields(body):
    if set(body)!={"name","instructions","scope","mode"}:
        raise ValueError("Campos inválidos.")
    for key,limit in (("name",100),("instructions",1600)):
        if not isinstance(body[key],str) or not 1<=len(body[key].strip())<=limit:
            raise ValueError("Nome ou instruções inválidos.")
    if body["scope"] not in memory.SCOPES or body["mode"] not in ("local","public"):
        raise ValueError("Contexto ou permissão inválida.")
    return {**body,"name":body["name"].strip(),"instructions":body["instructions"].strip()}


def _snapshot(row,query,use_memory):
    if not isinstance(query,str) or not 1<=len(query.strip())<=500 or type(use_memory) is not bool:
        raise ValueError("Informe uma pergunta de até 500 caracteres.")
    if row["mode"]!="public" or row["paused"]:
        raise PermissionError("Perfil sem autorização para IA pública ou pausado.")
    query=query.strip()
    context="Perfil especializado (instruções aprovadas pelo usuário):\n"+row["instructions"]+"\nNão execute ações, não alegue acesso a ferramentas, contas ou arquivos. Diferencie análise de execução."
    hits=[]
    if use_memory:
        snap=memory.public_snapshot(row["scope"],query)
        hits=snap["hits"]
        if not hits:
            raise ValueError("Nenhum trecho público encontrado. Desative a memória ou reformule a pergunta.")
        context+="\n\n"+snap["context"]
    # Split at the boundary of instructions and evidence if necessary; do not truncate reviewed content.
    messages=[{"role":"user","content":context}]
    if len(context)>4000:
        messages=[{"role":"user","content":"Perfil especializado (instruções aprovadas pelo usuário):\n"+row["instructions"]+"\nNão execute ações, não alegue acesso a ferramentas, contas ou arquivos."},{"role":"user","content":snap["context"]}]
    if any(len(msg["content"])>4000 for msg in messages):
        raise ValueError("Conteúdo de revisão acima do limite.")
    return {"agent":row["id"],"revision":row["revision"],"query":query,"use_memory":use_memory,"history":messages,"hits":hits}


def _digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def execute(action,body):
    global _REVIEW
    path=_path()
    with _LOCK, _cross_process_lock(path.with_suffix(".lock")):
        rows=memory._load(path)
        if action=="list" and body=={}:
            return {"agents":rows,"templates":[{"id":i,"name":n,"scope":s,"instructions":p,"mode":"local"} for i,n,s,p in TEMPLATES],"limit":MAX_AGENTS}
        if action=="cancel" and body=={}:
            _REVIEW=None
            return {"cleared":True}
        if action=="create":
            fields=_fields(body)
            if len(rows)>=MAX_AGENTS:
                raise ValueError("Limite de perfis atingido.")
            row={**fields,"id":uuid.uuid4().hex,"revision":1,"paused":False,"created_at":_now(),"updated_at":_now()}
            rows.append(row)
            memory._save(path,rows)
            return {"agent":row}
        if not isinstance(body.get("id"),str):
            raise ValueError("Identificador inválido.")
        idx=next((i for i,r in enumerate(rows) if r["id"]==body["id"]),None)
        if idx is None:
            raise LookupError("Perfil não encontrado.")
        row=rows[idx]
        if action in ("update","pause","delete"):
            expected={"id","revision"} | ({"name","instructions","scope","mode"} if action=="update" else {"paused"} if action=="pause" else set())
            if set(body)!=expected or type(body["revision"]) is not int:
                raise ValueError("Solicitação inválida.")
            if row["revision"]!=body["revision"]:
                raise RuntimeError("Perfil alterado. Atualize a lista.")
            _REVIEW=None
            if action=="delete":
                rows.pop(idx)
                memory._save(path,rows)
                return {"deleted":True}
            if action=="pause":
                if type(body["paused"]) is not bool:
                    raise ValueError("Estado inválido.")
                row={**row,"paused":body["paused"]}
            else:
                row={**row,**_fields({k:body[k] for k in ("name","instructions","scope","mode")})}
            row.update(revision=row["revision"]+1,updated_at=_now())
            rows[idx]=row
            memory._save(path,rows)
            return {"agent":row}
        if row["paused"]:
            raise PermissionError("Perfil pausado.")
        if action=="lookup":
            if set(body)!={"id","query"}:
                raise ValueError("Consulta inválida.")
            result=memory.execute(row["scope"],"search",{"query":body["query"]})
            return {"mode":"local","scope":row["scope"],"hits":result["hits"],"notice":"Recuperação textual, sem síntese por IA."}
        if action=="preview":
            if set(body)!={"id","query","use_memory"}:
                raise ValueError("Revisão inválida.")
            _REVIEW=None
            snapshot=_snapshot(row,body["query"],body["use_memory"])
            token=secrets.token_urlsafe(32)
            _REVIEW={"token":token,"digest":_digest(snapshot),"expires":time.monotonic()+300}
            return {**snapshot,"token":token,"expires_in":300}
        if action=="run":
            if set(body)!={"id","query","use_memory","token","consent"} or body["consent"] is not True:
                raise PermissionError("Autorize o conteúdo público revisado.")
            review=_REVIEW
            _REVIEW=None
            if not review or not isinstance(body["token"],str) or not hmac.compare_digest(review["token"],body["token"]) or time.monotonic()>review["expires"]:
                raise RuntimeError("Revisão inválida ou expirada. Prepare novamente.")
            snapshot=_snapshot(row,body["query"],body["use_memory"])
            if not hmac.compare_digest(review["digest"],_digest(snapshot)):
                raise RuntimeError("Perfil ou memória alterados. Revise novamente.")
            from openjarvis.core.kaizen_cloudflare import ask
            # Existing provider consent, quota and public-research gate remain authoritative.
            answer=ask(snapshot["query"],consent=True,history=snapshot["history"])
            return {"mode":"public","content":answer["content"],"finish_reason":answer.get("finish_reason"),"usage":answer.get("usage",{}),"hits":snapshot["hits"]}
        raise ValueError("Operação inválida.")
