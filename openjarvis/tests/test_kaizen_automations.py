from datetime import datetime
import threading
import pytest
from openjarvis.core import kaizen_automations as a,kaizen_tasks as t,kaizen_memory as m

@pytest.fixture
def pilot(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    return tmp_path

def at(s):
    return datetime.fromisoformat("2026-"+s)

def fields(**extra):
    return {"name":"Rotina sintética","scope":"professional","kind":"reminder","frequency":"daily","start_date":"2026-12-11","time":"09:00",**extra}

def key(row,**extra):
    return {"id":row["id"],"scope":row["scope"],"revision":row["revision"],**extra}

def listed(now):
    return a.execute("list",{"scope":"professional"},now)["automations"]

def test_restart_catchup_dedup_and_read(pilot):
    now=at("12-11T08:00")
    row=a.execute("create",fields(),now)["automation"]
    assert row["next_slot"]=="2026-12-11T09:00"
    assert a.tick(now)==0
    assert a.tick(at("12-14T10:00"))==1
    assert a.tick(at("12-14T10:00"))==0
    assert a.tick(at("12-13T10:00"))==0
    row=listed(at("12-14T10:01"))[0]
    assert row["last_slot"]=="2026-12-14T09:00" and len(row["events"])==1
    assert row["next_slot"]=="2026-12-15T09:00"
    assert a.execute("summary",{})["unread"]==1
    with pytest.raises(RuntimeError):
        a.execute("delete",dict(key(row),revision=1))
    row=a.execute("read",key(row,event_id=row["events"][0]["id"]),now)["automation"]
    assert row["unread"]==0
    assert "Rotina sintética".encode() not in (pilot/"automations.dpapi").read_bytes()
    assert a.execute("delete",key(row),now)["deleted"]

def test_once_pause_resume_and_weekly(pilot):
    now=at("12-11T08:00")
    once=a.execute("create",fields(frequency="once"),now)["automation"]
    weekly=a.execute("create",fields(frequency="weekly"),now)["automation"]
    assert a.tick(at("12-11T09:00"))==2
    once,weekly=listed(at("12-11T09:00"))
    assert not once["enabled"] and once["next_slot"] is None
    with pytest.raises(ValueError):
        a.execute("toggle",key(once,enabled=True),at("12-11T10:00"))
    assert weekly["next_slot"]=="2026-12-18T09:00"
    weekly=a.execute("toggle",key(weekly,enabled=False),at("12-11T10:00"))["automation"]
    assert a.tick(at("12-20T10:00"))==0
    weekly=a.execute("toggle",key(weekly,enabled=True),at("12-20T10:00"))["automation"]
    assert weekly["next_slot"]=="2026-12-25T09:00" and a.tick(at("12-20T10:00"))==0
    weekly=a.execute("update",key(weekly,**{k:v for k,v in fields(frequency="weekly",name="Renomeada").items() if k!="scope"}),at("12-20T10:00"))["automation"]
    assert weekly["next_slot"]=="2026-12-25T09:00"
    assert a.tick(at("12-25T09:00"))==1

def test_manual_monitor_no_network_and_scope(pilot,monkeypatch):
    from openjarvis.core import kaizen_cloudflare as cf
    monkeypatch.setattr(cf,"ask",lambda *args,**kwargs:pytest.fail("unexpected AI"))
    data={"title":"Sintética","description":"","scope":"professional","agent_id":None,"priority":"normal","due_date":"2000-01-01"}
    task=t.execute("create",data)["task"]
    t.execute("create",{**data,"scope":"personal"})
    task=t.execute("status",{"id":task["id"],"scope":"professional","revision":1,"status":"blocked","note":"Teste"})["task"]
    before=t._path().read_bytes()
    now=at("12-11T08:00")
    for kind in ("overdue","blocked"):
        row=a.execute("create",fields(kind=kind),now)["automation"]
        row=a.execute("run-now",key(row),now)["automation"]
        assert row["events"][-1]["count"]==1 and row["events"][-1]["manual"]
        assert row["last_slot"] is None
    assert t._path().read_bytes()==before
    assert not a.execute("list",{"scope":"personal"},now)["automations"]
    assert a.execute("summary",{})=={"unread":2}
    with pytest.raises(LookupError):
        a.execute("delete",dict(key(row),scope="personal"),now)
    for invalid in (fields(kind="shell"),fields(frequency="minute"),fields(time="25:00"),fields(start_date="2026-02-30"),fields(run_ai=True)):
        with pytest.raises(ValueError):
            a.execute("create",invalid,now)

def test_worker_lifecycle_and_sanitized_errors(pilot,monkeypatch):
    calls=threading.Event()
    def broken():
        calls.set()
        raise OSError("PRIVATE")
    monkeypatch.setattr(a,"tick",broken)
    worker=a.LocalScheduler(interval=.01)
    worker.start()
    assert calls.wait(2)
    worker.stop()
    assert not worker.status()["running"] and worker.status()["degraded"]

def test_concurrent_ticks_once(pilot):
    now=at("12-11T08:00")
    a.execute("create",fields(),now)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        result=list(pool.map(lambda _:a.tick(at("12-11T09:00")),range(4)))
    assert sum(result)==1
    assert len(listed(now)[0]["events"])==1

def test_route_origin_and_summary(pilot):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from openjarvis.server.routes import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",12345))
    headers={"origin":"http://localhost:5173","x-kaizen-local":"vault-v1","sec-fetch-site":"same-origin"}
    url="/v1/kaizen/automations/list"
    assert client.post(url,json={"scope":"professional"},headers=headers).json()["scheduler"]["running"] is False
    assert client.post(url,json={"scope":"professional"},headers={**headers,"origin":"https://example.org"}).status_code==403
    assert client.post(url,json={"scope":"professional"}).status_code==403
