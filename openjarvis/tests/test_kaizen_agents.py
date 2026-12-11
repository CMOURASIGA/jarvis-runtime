import pytest
from openjarvis.core import kaizen_agents as a, kaizen_memory as m, kaizen_cloudflare as cf

@pytest.fixture
def pilot(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    monkeypatch.setattr(a,"_REVIEW",None)
    calls=[]
    def fake(prompt,**kw):
        calls.append((prompt,kw))
        return {"content":"AZIMUTAL [M1]","finish_reason":"stop","usage":{"neurons":1}}
    monkeypatch.setattr(cf,"ask",fake)
    return calls,tmp_path

def profile(mode="local"):
    return {"name":"Gestor sintético","instructions":"Analise as evidências públicas.","scope":"professional","mode":mode}

def seed(scope,classification,content):
    return m.execute(scope,"create",{"title":"Teste sintético","content":content,"classification":classification,"source":"CI"})["record"]

def test_lifecycle_and_encrypted_storage(pilot):
    calls,path=pilot
    catalog=a.execute("list",{})
    assert len(catalog["templates"])==5 and all(t["mode"]=="local" for t in catalog["templates"])
    row=a.execute("create",profile())["agent"]
    assert a.execute("list",{})["agents"]==[row]
    assert "Gestor sintético".encode() not in (path/"specialists.dpapi").read_bytes()
    row=a.execute("update",dict(profile("public"),id=row["id"],revision=1))["agent"]
    with pytest.raises(RuntimeError):
        a.execute("delete",{"id":row["id"],"revision":1})
    row=a.execute("pause",{"id":row["id"],"revision":2,"paused":True})["agent"]
    with pytest.raises(PermissionError):
        a.execute("lookup",{"id":row["id"],"query":"teste"})
    with pytest.raises(PermissionError):
        a.execute("preview",{"id":row["id"],"query":"teste","use_memory":False})
    row=a.execute("pause",{"id":row["id"],"revision":3,"paused":False})["agent"]
    assert a.execute("delete",{"id":row["id"],"revision":4})["deleted"]
    assert not (path/"specialists.dpapi").exists() and not calls

def test_local_and_public_scope(pilot):
    calls,_=pilot
    private=seed("professional","private","AZIMUTAL PRIVADO_FICTICIO")
    public=seed("professional","public","AZIMUTAL PUBLICO_FICTICIO")
    seed("personal","public","AZIMUTAL OUTRO_CONTEXTO")
    agent=a.execute("create",profile())["agent"]
    query={"id":agent["id"],"query":"AZIMUTAL"}
    hits=a.execute("lookup",query)["hits"]
    assert {h["id"] for h in hits}=={private["id"],public["id"]} and not calls
    with pytest.raises(PermissionError):
        a.execute("preview",dict(query,use_memory=True))
    agent=a.execute("update",dict(profile("public"),id=agent["id"],revision=1))["agent"]
    body=dict(query,use_memory=True)
    p=a.execute("preview",body)
    assert {h["id"] for h in p["hits"]}=={public["id"]}
    assert "PRIVADO_FICTICIO" not in str(p) and "OUTRO_CONTEXTO" not in str(p)
    with pytest.raises(PermissionError):
        a.execute("run",dict(body,token=p["token"],consent=False))
    assert not calls
    r=a.execute("run",dict(body,token=p["token"],consent=True))
    assert r["content"]=="AZIMUTAL [M1]"
    assert calls==[("AZIMUTAL",{"consent":True,"history":p["history"]})]
    with pytest.raises(RuntimeError):
        a.execute("run",dict(body,token=p["token"],consent=True))
    assert len(calls)==1

def test_changes_expiration_cancel_and_no_implicit_tools(pilot,monkeypatch):
    calls,_=pilot
    row=seed("professional","public","AZIMUTAL conteúdo público")
    agent=a.execute("create",profile("public"))["agent"]
    body={"id":agent["id"],"query":"AZIMUTAL","use_memory":True}
    p=a.execute("preview",body)
    m.execute("professional","update",{"id":row["id"],"revision":1,"title":row["title"],"content":row["content"],"classification":"private","source":row["source"]})
    with pytest.raises((RuntimeError,ValueError)):
        a.execute("run",dict(body,token=p["token"],consent=True))
    body["use_memory"]=False
    p=a.execute("preview",body)
    a.execute("cancel",{})
    with pytest.raises(RuntimeError):
        a.execute("run",dict(body,token=p["token"],consent=True))
    p=a.execute("preview",body)
    a._REVIEW["expires"]=0
    with pytest.raises(RuntimeError):
        a.execute("run",dict(body,token=p["token"],consent=True))
    p=a.execute("preview",body)
    a.execute("update",dict(profile("public"),id=agent["id"],revision=1,instructions="Alterado"))
    with pytest.raises(RuntimeError):
        a.execute("run",dict(body,token=p["token"],consent=True))
    with pytest.raises(ValueError):
        a.execute("create",dict(profile(),tools=["shell"]))
    with pytest.raises(ValueError):
        a.execute("schedule",{"id":agent["id"]})
    assert not calls

def test_loopback_guard(pilot):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from openjarvis.server.routes import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",12345))
    path="/v1/kaizen/specialists/list"
    headers={"origin":"http://localhost:5173","x-kaizen-local":"vault-v1","sec-fetch-site":"same-origin"}
    assert client.post(path,json={},headers=headers).status_code==200
    assert client.post(path,json={},headers={**headers,"origin":"https://example.org"}).status_code==403
    assert client.post(path,json={}).status_code==403
