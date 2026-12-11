"""Explicit local task board. No model, scheduler, external tools or network."""
import uuid
from datetime import date, datetime, timezone
from openjarvis.core import kaizen_memory as memory, kaizen_agents as agents, kaizen_vault as vault
from openjarvis.memory.store import _cross_process_lock

STATUSES=("pending","in_progress","blocked","done","cancelled")
PRIORITIES=("low","normal","high","urgent")
LIMIT=100
FIELDS={"title","description","scope","agent_id","priority","due_date"}

def _path():
    if not memory.available():
        raise OSError("Tarefas restritas ao Windows local.")
    return vault.path().parent/"tasks.dpapi"

def _now():
    return datetime.now(timezone.utc).isoformat()

def _text(value,limit,required=False):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):
        raise ValueError("Texto inválido ou acima do limite.")
    return value.strip()

def _fields(body,profiles):
    if set(body)!=FIELDS:
        raise ValueError("Campos inválidos.")
    result={**body,"title":_text(body["title"],160,True),"description":_text(body["description"],4000)}
    if body["scope"] not in memory.SCOPES or body["priority"] not in PRIORITIES:
        raise ValueError("Contexto ou prioridade inválidos.")
    due=body["due_date"]
    if due is not None:
        if not isinstance(due,str) or len(due)!=10 or date.fromisoformat(due).isoformat()!=due:
            raise ValueError("Prazo inválido.")
    agent_id=body["agent_id"]
    if agent_id is not None:
        if not isinstance(agent_id,str):
            raise ValueError("Agente inválido.")
        agent=profiles.get(agent_id)
        if not agent or agent["scope"]!=body["scope"] or agent["paused"]:
            raise ValueError("Selecione um agente ativo do mesmo contexto.")
    return result

def _view(row,profiles,today):
    agent=profiles.get(row["agent_id"])
    link="unassigned" if row["agent_id"] is None else "missing" if agent is None else "different_scope" if agent["scope"]!=row["scope"] else "paused" if agent["paused"] else "active"
    return {**row,"agent_name":agent["name"] if agent and agent["scope"]==row["scope"] else None,
            "agent_state":link,"overdue":bool(row["due_date"] and row["due_date"]<today and row["status"] not in ("done","cancelled"))}

def _event(row,kind,note=""):
    row["events"]=(row.get("events",[])+[{"at":_now(),"kind":kind,"status":row["status"],"note":note}])[-30:]

def execute(action,body):
    path=_path()
    # Snapshot profile metadata only. A deleted/paused profile never executes a task.
    profiles={a["id"]:a for a in agents.execute("list",{})["agents"]}
    today=date.today().isoformat()
    with _cross_process_lock(path.with_suffix(".lock")):
        rows=memory._load(path)
        if action=="list" and set(body)=={"scope"}:
            if body["scope"] not in memory.SCOPES:
                raise ValueError("Contexto inválido.")
            scope=body["scope"]
            return {"tasks":[_view(r,profiles,today) for r in rows if r["scope"]==scope],
                    "agents":[{"id":a["id"],"name":a["name"],"paused":a["paused"]} for a in profiles.values() if a["scope"]==scope],
                    "today":today,"limit":LIMIT}
        if action=="create":
            fields=_fields(body,profiles)
            if len(rows)>=LIMIT:
                raise ValueError("Limite local de tarefas atingido.")
            now=_now()
            row={**fields,"id":uuid.uuid4().hex,"status":"pending","revision":1,"created_at":now,"updated_at":now,"closed_at":None,"outcome":"","events":[]}
            _event(row,"created")
            rows.append(row)
            memory._save(path,rows)
            return {"task":_view(row,profiles,today)}
        if action not in ("update","status","delete"):
            raise ValueError("Operação inválida.")
        keys={"id","revision","scope"}
        expected=keys | (FIELDS-{"scope"} if action=="update" else {"status","note"} if action=="status" else set())
        if set(body)!=expected or type(body["revision"]) is not int or body["scope"] not in memory.SCOPES or not isinstance(body["id"],str):
            raise ValueError("Solicitação inválida.")
        idx=next((i for i,r in enumerate(rows) if r["id"]==body["id"] and r["scope"]==body["scope"]),None)
        if idx is None:
            raise LookupError("Tarefa não encontrada neste contexto.")
        row=rows[idx]
        if row["revision"]!=body["revision"]:
            raise RuntimeError("Tarefa alterada. Atualize a lista.")
        if action=="delete":
            rows.pop(idx)
            memory._save(path,rows)
            return {"deleted":True}
        if action=="update":
            row={**row,**_fields({k:body[k] for k in FIELDS},profiles)}
            _event(row,"updated")
        else:
            status=body["status"]
            if status not in STATUSES or status==row["status"]:
                raise ValueError("Selecione uma nova situação.")
            note=_text(body["note"],1000,status in ("blocked","done","cancelled"))
            row={**row,"status":status,"closed_at":_now() if status in ("done","cancelled") else None,
                 "outcome":note if status in ("done","cancelled") else ""}
            _event(row,"status",note)
        row.update(revision=row["revision"]+1,updated_at=_now())
        rows[idx]=row
        memory._save(path,rows)
        return {"task":_view(row,profiles,today)}
