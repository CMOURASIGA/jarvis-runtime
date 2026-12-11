"""Local reminder scheduler with atomic DPAPI state and no external execution."""
import re
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from openjarvis.core import kaizen_memory as memory, kaizen_vault as vault, kaizen_tasks as tasks
from openjarvis.memory.store import _cross_process_lock

LIMIT=30
FIELDS={"name","scope","kind","frequency","start_date","time"}
KINDS=("reminder","overdue","blocked")
FREQUENCIES=("once","daily","weekly")

def _path():
    if not memory.available():
        raise OSError("Automações restritas ao Windows local.")
    return vault.path().parent/"automations.dpapi"

def _wall():
    return datetime.now().replace(second=0,microsecond=0)

def _stamp():
    return datetime.now(timezone.utc).isoformat()

def _first(row):
    return datetime.fromisoformat(row["start_date"]+"T"+row["time"])

def latest_slot(row,now):
    first=_first(row)
    if now<first:
        return None
    days=(now.date()-first.date()).days
    if row["frequency"]=="once":
        return first.isoformat(timespec="minutes")
    step=7 if row["frequency"]=="weekly" else 1
    slot=first+timedelta(days=(days//step)*step)
    if slot>now:
        slot-=timedelta(days=step)
    return slot.isoformat(timespec="minutes") if slot>=first else None

def next_slot(row,now):
    if not row["enabled"]:
        return None
    first=_first(row)
    if row["frequency"]=="once":
        return None if row["last_slot"] else first.isoformat(timespec="minutes")
    previous=datetime.fromisoformat(row["last_slot"]) if row["last_slot"] else None
    return (previous+timedelta(days=7 if row["frequency"]=="weekly" else 1) if previous else first).isoformat(timespec="minutes")

def _fields(body,now,allow_past=False):
    if set(body)!=FIELDS:
        raise ValueError("Campos inválidos.")
    if not isinstance(body["name"],str) or not 1<=len(body["name"].strip())<=120:
        raise ValueError("Nome inválido.")
    if body["scope"] not in memory.SCOPES or body["kind"] not in KINDS or body["frequency"] not in FREQUENCIES:
        raise ValueError("Tipo de rotina inválido.")
    d,t=body["start_date"],body["time"]
    if not isinstance(d,str) or len(d)!=10 or date.fromisoformat(d).isoformat()!=d or not isinstance(t,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",t):
        raise ValueError("Data ou hora inválida.")
    if (not allow_past and date.fromisoformat(d)<now.date()) or date.fromisoformat(d)>now.date()+timedelta(days=3660):
        raise ValueError("Data inicial fora do intervalo permitido.")
    if not allow_past and body["frequency"]=="once" and _first(body)<=now:
        raise ValueError("Agende uma ocorrência futura.")
    return {**body,"name":body["name"].strip()}

def _view(row,now):
    return {**row,"next_slot":next_slot(row,now),"unread":sum(not e["read"] for e in row["events"])}

def _counts(scope,today):
    path=tasks._path()
    with _cross_process_lock(path.with_suffix(".lock")):
        rows=memory._load(path)
    opened=[r for r in rows if r["scope"]==scope and r["status"] not in ("done","cancelled")]
    return {"overdue":sum(bool(r["due_date"] and r["due_date"]<today) for r in opened),
            "blocked":sum(r["status"]=="blocked" for r in opened)}

def _record(row,slot,now,manual=False):
    event={"id":uuid.uuid4().hex,"slot":slot,"at":_stamp(),"manual":manual,"read":False,"state":"success","count":None}
    if row["kind"]=="reminder":
        event["message"]="Lembrete programado."
    else:
        try:
            event["count"]=_counts(row["scope"],now.date().isoformat())[row["kind"]]
            event["message"]=("Tarefas atrasadas: " if row["kind"]=="overdue" else "Tarefas bloqueadas: ")+str(event["count"])
        except (OSError,ValueError,KeyError,TypeError):
            event.update(state="error",message="Não foi possível consultar as tarefas locais.")
    row["events"]=(row["events"]+[event])[-20:]
    row["revision"]+=1
    if not manual:
        row["last_slot"]=slot
        if row["frequency"]=="once":
            row["enabled"]=False
    return event

def tick(now=None):
    now=_wall() if now is None else now
    path=_path()
    with _cross_process_lock(path.with_suffix(".lock")):
        rows=memory._load(path)
        ran=0
        for row in rows:
            if not row["enabled"]:
                continue
            slot=latest_slot(row,now)
            if slot and (row["last_slot"] is None or slot>row["last_slot"]):
                _record(row,slot,now)
                ran+=1
        if ran:
            memory._save(path,rows)
        return ran

def execute(action,body,now=None):
    now=_wall() if now is None else now
    path=_path()
    with _cross_process_lock(path.with_suffix(".lock")):
        rows=memory._load(path)
        if action=="summary" and body=={}:
            return {"unread":sum(not e["read"] for r in rows for e in r["events"])}
        if action=="list" and set(body)=={"scope"} and body["scope"] in memory.SCOPES:
            return {"automations":[_view(r,now) for r in rows if r["scope"]==body["scope"]],"limit":LIMIT,"clock":now.isoformat(timespec="minutes")}
        if action=="create":
            fields=_fields(body,now)
            if len(rows)>=LIMIT:
                raise ValueError("Limite de rotinas atingido.")
            row={**fields,"id":uuid.uuid4().hex,"enabled":True,"revision":1,"created_at":_stamp(),"events":[],"last_slot":latest_slot(fields,now)}
            rows.append(row)
            memory._save(path,rows)
            return {"automation":_view(row,now)}
        keys={"id","scope","revision"}
        extra={"update":FIELDS-{"scope"},"toggle":{"enabled"},"delete":set(),"run-now":set(),"read":{"event_id"}}
        if action not in extra or set(body)!=keys|extra[action] or type(body["revision"]) is not int or body["scope"] not in memory.SCOPES:
            raise ValueError("Solicitação inválida.")
        idx=next((i for i,r in enumerate(rows) if r["id"]==body["id"] and r["scope"]==body["scope"]),None)
        if idx is None:
            raise LookupError("Rotina não encontrada.")
        row=rows[idx]
        if row["revision"]!=body["revision"]:
            raise RuntimeError("Rotina alterada. Atualize a lista.")
        if action=="delete":
            rows.pop(idx)
            memory._save(path,rows)
            return {"deleted":True}
        if action=="run-now":
            if not row["enabled"]:
                raise ValueError("Rotina pausada ou concluída.")
            _record(row,now.isoformat(timespec="minutes"),now,manual=True)
        else:
            if action=="update":
                unchanged=all(body[k]==row[k] for k in ("frequency","start_date","time"))
                fields=_fields({k:body[k] for k in FIELDS},now,allow_past=unchanged)
                row={**row,**fields,"last_slot":row["last_slot"] if unchanged else latest_slot(fields,now)}
            elif action=="toggle":
                enabled=body["enabled"]
                if type(enabled) is not bool or enabled==row["enabled"]:
                    raise ValueError("Estado inválido.")
                if enabled:
                    if row["frequency"]=="once" and _first(row)<=now:
                        raise ValueError("Reagende a ocorrência única para uma data futura.")
                    slot=latest_slot(row,now)
                    if slot and (not row["last_slot"] or slot>row["last_slot"]):
                        row["last_slot"]=slot
                row["enabled"]=enabled
            else:
                event=next((e for e in row["events"] if e["id"]==body["event_id"]),None)
                if event is None:
                    raise LookupError("Notificação não encontrada.")
                event["read"]=True
            row["revision"]+=1
        rows[idx]=row
        memory._save(path,rows)
        return {"automation":_view(row,now)}

class LocalScheduler:
    """One bounded polling worker. Persistent slot markers prevent duplicate runs."""
    def __init__(self,interval=30):
        self.interval=interval
        self.stop_event=threading.Event()
        self.thread=None
        self.last_error=False

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread=threading.Thread(target=self._loop,name="kaizen-local-reminders",daemon=True)
        self.thread.start()

    def _loop(self):
        while not self.stop_event.is_set():
            try:
                tick()
                self.last_error=False
            except Exception:
                # No raw exception, task content or credentials in logs.
                self.last_error=True
            self.stop_event.wait(self.interval)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)

    def status(self):
        return {"running":bool(self.thread and self.thread.is_alive() and not self.stop_event.is_set()),"degraded":self.last_error,"interval_seconds":self.interval}
