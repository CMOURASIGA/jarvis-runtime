import pytest
from openjarvis.core import kaizen_tasks as t,kaizen_agents as a,kaizen_memory as m

@pytest.fixture
def pilot(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    return tmp_path

def fields(**kw):
    return {"title":"Tarefa sintética","description":"Critérios de teste","scope":"professional","agent_id":None,"priority":"high","due_date":"2000-01-01",**kw}

def agent(scope="professional"):
    return a.execute("create",{"name":"Perfil sintético","instructions":"Apoio","scope":scope,"mode":"local"})["agent"]

def test_task_lifecycle(pilot):
    profile=agent()
    row=t.execute("create",fields(agent_id=profile["id"]))["task"]
    assert row["status"]=="pending" and row["overdue"] and row["agent_state"]=="active"
    assert t.execute("list",{"scope":"professional"})["tasks"]==[row]
    assert not t.execute("list",{"scope":"personal"})["tasks"]
    assert "Tarefa sintética".encode() not in (pilot/"tasks.dpapi").read_bytes()
    keys={"id":row["id"],"revision":1,"scope":"professional"}
    with pytest.raises(LookupError):
        t.execute("delete",dict(keys,scope="personal"))
    with pytest.raises(ValueError):
        t.execute("status",dict(keys,status="done",note=""))
    row=t.execute("status",dict(keys,status="blocked",note="Dependência fictícia"))["task"]
    assert row["revision"]==2
    with pytest.raises(RuntimeError):
        t.execute("delete",keys)
    row=t.execute("status",dict(keys,revision=2,status="done",note="Entrega conferida"))["task"]
    assert not row["overdue"] and row["closed_at"] and row["outcome"]=="Entrega conferida"
    row=t.execute("status",dict(keys,revision=3,status="pending",note="Reabertura"))["task"]
    assert row["overdue"] and row["closed_at"] is None and row["outcome"]==""
    assert len(row["events"])==4
    row=t.execute("update",dict(fields(agent_id=None,due_date=None),id=row["id"],revision=4))["task"]
    assert not row["overdue"] and row["agent_state"]=="unassigned"
    assert t.execute("delete",dict(keys,revision=5))["deleted"]
    assert not (pilot/"tasks.dpapi").exists()

def test_agent_context_and_stale_links(pilot):
    other=agent("personal")
    with pytest.raises(ValueError):
        t.execute("create",fields(agent_id=other["id"]))
    profile=agent()
    row=t.execute("create",fields(agent_id=profile["id"]))["task"]
    a.execute("pause",{"id":profile["id"],"revision":1,"paused":True})
    assert t.execute("list",{"scope":"professional"})["tasks"][0]["agent_state"]=="paused"
    with pytest.raises(ValueError):
        t.execute("create",fields(agent_id=profile["id"]))
    a.execute("delete",{"id":profile["id"],"revision":2})
    result=t.execute("list",{"scope":"professional"})["tasks"][0]
    assert result["id"]==row["id"] and result["agent_state"]=="missing"

def test_no_implicit_execution_and_invalid_input(pilot,monkeypatch):
    from openjarvis.core import kaizen_cloudflare as cf
    monkeypatch.setattr(cf,"ask",lambda *a,**k:pytest.fail("Unexpected remote execution"))
    for invalid in (fields(due_date="2026-02-30"),fields(priority="critical"),fields(run=True),fields(title=" ")):
        with pytest.raises(ValueError):
            t.execute("create",invalid)
    row=t.execute("create",fields())["task"]
    with pytest.raises(ValueError):
        t.execute("run",{"id":row["id"]})
    with pytest.raises(ValueError):
        t.execute("schedule",{"id":row["id"]})

def test_loopback_guard(pilot):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from openjarvis.server.routes import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",12345))
    headers={"origin":"http://localhost:5173","x-kaizen-local":"vault-v1","sec-fetch-site":"same-origin"}
    url="/v1/kaizen/tasks/list"
    assert client.post(url,json={"scope":"professional"},headers=headers).status_code==200
    assert client.post(url,json={"scope":"professional"},headers={**headers,"origin":"https://example.org"}).status_code==403
    assert client.post(url,json={"scope":"professional"}).status_code==403
