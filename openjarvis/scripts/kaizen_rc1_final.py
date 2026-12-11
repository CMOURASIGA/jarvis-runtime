"""Live local RC1 checks. No remote inference. Only synthetic records are written."""
import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import psutil

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "hom-kaizen-rc1-checkpoint.json"
REPORT = ROOT / "hom-kaizen-rc1-final.json"
BASE = "http://127.0.0.1:8000"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None
opener = build_opener(ProxyHandler({}), NoRedirect())
checks = []
def call(path, body, timeout=10):
    req = Request(BASE+path, data=json.dumps(body).encode(), headers={
        "Content-Type":"application/json","Origin":"http://localhost:5173",
        "X-Kaizen-Local":"vault-v1","Sec-Fetch-Site":"same-origin"})
    try:
        with opener.open(req, timeout=timeout) as response:
            return response.status, json.load(response)
    except HTTPError as e:
        return e.code, {}
    except (URLError, TimeoutError, ValueError, OSError):
        return 0, {}
def record(name, ok, detail=""):
    status = "PASS" if ok is True else "FAIL" if ok is False else "BLOCKED"
    checks.append({"test":name,"status":status,"detail":detail})
    print(f"{status} | {name} | {detail}",flush=True)
def api(action, body, timeout=10):
    return call("/v1/kaizen/knowledge/specialized/"+action,body,timeout)
def auto(action,body):
    return call("/v1/kaizen/automations/"+action,body)
def process_identity():
    try:
        import socket
        for c in psutil.net_connections(kind="tcp"):
            if c.status=="LISTEN" and c.laddr.port==8000 and c.laddr.ip=="127.0.0.1" and c.pid:
                p=psutil.Process(c.pid)
                if "openjarvis" in " ".join(p.cmdline()).lower():
                    return [p.pid,p.create_time()]
    except (psutil.Error,OSError):
        pass
    return None
def persist(state):
    temp=STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state),encoding="utf-8")
    temp.replace(STATE)
def first():
    if STATE.exists():
        record("Checkpoint anterior",None,"Use --after-restart; não crie registros duplicados.")
        return
    identity=process_identity()
    if not identity:
        record("Backend Kaizen identificado",None,"Inicie o backend local.")
        return
    marker="RC1"+uuid.uuid4().hex
    state={"marker":marker,"process":identity,"memory":None,"automation":None}
    persist(state)
    code,data=api("create",{"title":marker,"content":"Identificador sintético "+marker,"source":"HOM-KAI-RC1","classification":"private"})
    row=data.get("record")
    record("CT-05 cadastro sintético",code==200 and bool(row))
    if not row:
        return
    state["memory"]=row["id"];persist(state)
    code,snap=api("local-preview",{"query":marker})
    ok=code==200 and any(h.get("id")==row["id"] for h in snap.get("hits",[]))
    record("CT-05 recuperação e revisão",ok)
    if ok:
        body={"query":marker,"digest":snap["digest"],"consent":False,"model":"gemma3:4b"}
        code,_=api("local-answer",body)
        record("CT-05 bloqueio sem autorização",code==400)
        code,_=api("local-answer",dict(body,consent=True,model="cloud"))
        record("CT-05 bloqueio externo",code==400)
        available=psutil.virtual_memory().available/2**30
        if available>=6:
            code,answer=api("local-answer",dict(body,consent=True),200)
            record("CT-05 / CT-08 inferência Ollama",code==200 and answer.get("destination")=="ollama-local" and marker in answer.get("content",""),f"HTTP {code}")
        else:
            record("CT-05 / CT-08 inferência Ollama",None,f"RAM {available:.2f} GiB; mínimo 6 GiB")
    code,data=auto("list",{"scope":"specialized"})
    record("CT-07 scheduler ativo",code==200 and data.get("scheduler",{}).get("running") is True and not data.get("scheduler",{}).get("degraded"))
    due=datetime.now()+timedelta(minutes=2)
    code,data=auto("create",{"name":marker,"scope":"specialized","kind":"reminder","frequency":"once","start_date":due.date().isoformat(),"time":due.strftime("%H:%M")})
    routine=data.get("automation")
    record("CT-07 agendamento",code==200 and bool(routine))
    if routine:
        state["automation"]=routine["id"];persist(state)
        deadline=time.monotonic()+155
        event=None
        while time.monotonic()<deadline:
            code,data=auto("list",{"scope":"specialized"})
            current=next((r for r in data.get("automations",[]) if r["id"]==routine["id"]),{})
            event=next((e for e in current.get("events",[]) if not e.get("manual") and e.get("state")=="success"),None)
            if event:
                break
            time.sleep(5)
        record("CT-07 execução real do agendador",bool(event))
    state["checks"]=checks;persist(state)
    print("Reinicie o backend normalmente e execute novamente com --after-restart.")
def after():
    if not STATE.exists():
        record("Checkpoint",None,"Execute primeiro sem parâmetros.")
        return
    state=json.loads(STATE.read_text(encoding="utf-8"))
    checks.extend(state.get("checks",[]))
    identity=process_identity()
    if not identity or identity==state["process"]:
        record("CT-09 reinício",None,"Reinicie o backend antes de concluir.")
        return
    record("CT-09 reinício confirmado",True)
    if state.get("memory"):
        code,data=api("list",{})
        row=next((r for r in data.get("records",[]) if r["id"]==state["memory"] and r["title"]==state["marker"]),None)
        record("CT-09 memória após reinício",code==200 and bool(row))
        if row:
            code,_=api("delete",{"id":row["id"],"revision":row["revision"]})
            record("Limpeza memória sintética",code==200)
    if state.get("automation"):
        code,data=auto("list",{"scope":"specialized"})
        row=next((r for r in data.get("automations",[]) if r["id"]==state["automation"] and r["name"]==state["marker"]),None)
        record("CT-09 histórico após reinício",code==200 and bool(row) and bool(row.get("events")))
        if row:
            code,_=auto("delete",{"id":row["id"],"scope":"specialized","revision":row["revision"]})
            record("Limpeza automação sintética",code==200)
    if all(c["status"]=="PASS" for c in checks if c["test"].startswith("Limpeza")):
        STATE.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--after-restart",action="store_true")
    args=p.parse_args()
    try:
        after() if args.after_restart else first()
    finally:
        REPORT.write_text(json.dumps({"scenario":"HOM-KAI-RC1-FINAL","checks":checks,"limitations":"Não comprova persistência visual do histórico do navegador ou perfil; inferência local depende da RAM."},ensure_ascii=False,indent=2),encoding="utf-8")
        print("Relatório:",REPORT)
if __name__=="__main__":
    main()
