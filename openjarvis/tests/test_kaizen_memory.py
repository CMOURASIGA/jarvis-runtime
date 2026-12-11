import json
import pytest
from openjarvis.core import kaizen_memory as m

@pytest.fixture
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    # Fake codec only for platform-independent behavioral tests. Real DPAPI is tested on Windows.
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    return tmp_path

def fields(title="Projeto Alfa",content="Gestão de projetos e cronograma",classification="private"):
    return {"title":title,"content":content,"classification":classification,"source":"Teste sintético"}

def test_lifecycle_scope_retrieval_and_conflict(isolated):
    r=m.execute("professional","create",fields())["record"]
    assert m.execute("personal","search",{"query":"gestao"})["hits"]==[]
    assert m.execute("professional","search",{"query":"gestao"})["hits"][0]["id"]==r["id"]
    assert m.execute("professional","list",{})["records"]==[r]
    assert b"Projeto Alfa" not in (isolated/"knowledge-professional.dpapi").read_bytes()
    with pytest.raises(LookupError):
        m.execute("personal","delete",{"id":r["id"],"revision":1})
    updated=m.execute("professional","update",dict(fields(content="Orçamento revisado"),id=r["id"],revision=1))["record"]
    assert updated["revision"]==2 and updated["id"]==r["id"]
    assert m.execute("professional","search",{"query":"cronograma"})["hits"]==[]
    with pytest.raises(RuntimeError):
        m.execute("professional","delete",{"id":r["id"],"revision":1})
    assert m.execute("professional","delete",{"id":r["id"],"revision":2})["deleted"]
    assert not (isolated/"knowledge-professional.dpapi").exists()

def test_validation_and_fail_closed(isolated,monkeypatch):
    for scope in ("../outside","all",""):
        with pytest.raises(ValueError):
            m.execute(scope,"list",{})
    for bad in (dict(fields(),classification="external"),dict(fields(),content="x"*16001),dict(fields(),send_remote=True),dict(fields(),title=" ")):
        with pytest.raises(ValueError):
            m.execute("personal","create",bad)
    monkeypatch.setattr(m,"available",lambda:False)
    with pytest.raises(OSError):
        m.execute("personal","list",{})

def test_classification_does_not_authorize_external_use(isolated):
    r=m.execute("specialized","create",fields(classification="public"))["record"]
    assert r["classification"]=="public"
    assert m.execute("specialized","search",{"query":"cronograma"})["hits"][0]["classification"]=="public"
    assert not hasattr(m,"send_remote")

def test_route_blocks_cross_origin(isolated):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from openjarvis.server.routes import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",12345))
    headers={"origin":"http://localhost:5173","x-kaizen-local":"vault-v1","sec-fetch-site":"same-origin"}
    url="/v1/kaizen/knowledge/personal/list"
    assert client.post(url,json={},headers=headers).status_code==200
    assert client.post(url,json={},headers={**headers,"origin":"https://example.org"}).status_code==403
    assert client.post(url,json={},headers={**headers,"sec-fetch-site":"cross-site"}).status_code==403
    assert client.post(url,json={},headers={}).status_code==403
    assert client.post("/v1/kaizen/knowledge/personal/create",json=fields(),headers=headers).status_code==200

def test_public_memory_preview_and_answer(isolated,monkeypatch):
    from openjarvis.core import kaizen_cloudflare as cf
    private=m.execute("professional","create",fields(content="Projeto Alfa SEGREDO-FICTICIO"))["record"]
    public=m.execute("professional","create",fields(content="Projeto Alfa MARCADOR-PUBLICO",classification="public"))["record"]
    m.execute("personal","create",fields(content="Projeto Alfa OUTRO-CONTEXTO",classification="public"))
    snap=m.execute("professional","public-preview",{"query":"Projeto Alfa"})
    assert [h["id"] for h in snap["hits"]]==[public["id"]]
    assert "SEGREDO-FICTICIO" not in snap["context"] and "OUTRO-CONTEXTO" not in snap["context"]
    calls=[]
    def ask(prompt,**kwargs):
        calls.append((prompt,kwargs))
        assert kwargs=={"consent":True,"history":[{"role":"user","content":snap["context"]}]}
        return {"content":"MARCADOR-PUBLICO [M1]","finish_reason":"stop","usage":{"neurons":1}}
    monkeypatch.setattr(cf,"ask",ask)
    with pytest.raises(cf.CloudflareError):
        m.execute("professional","public-answer",{"query":"Projeto Alfa","digest":snap["digest"],"consent":False})
    assert not calls
    result=m.execute("professional","public-answer",{"query":"Projeto Alfa","digest":snap["digest"],"consent":True})
    assert result["content"]=="MARCADOR-PUBLICO [M1]" and len(calls)==1
    m.execute("professional","update",dict(fields(content="Projeto Alfa agora privado"),id=public["id"],revision=1))
    with pytest.raises(RuntimeError):
        m.execute("professional","public-answer",{"query":"Projeto Alfa","digest":snap["digest"],"consent":True})
    assert len(calls)==1
    assert m.execute("professional","search",{"query":"SEGREDO"})["hits"][0]["id"]==private["id"]

def test_public_memory_current_topic_stops_without_inference(isolated,monkeypatch):
    from openjarvis.core import kaizen_cloudflare as cf
    m.execute("specialized","create",fields(title="Legislação",content="Lei de teste",classification="public"))
    query="Qual lei vigente?"
    snapshot=m.execute("specialized","public-preview",{"query":query})
    monkeypatch.setattr(cf,"ask",lambda *a,**k:pytest.fail("Unexpected inference"))
    with pytest.raises(cf.CloudflareError) as error:
        m.execute("specialized","public-answer",{"query":query,"digest":snapshot["digest"],"consent":True})
    assert error.value.status==403

def test_google_pilot_suspended(isolated,monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from openjarvis.server.routes import router
    from openjarvis.core import kaizen_drive
    monkeypatch.setattr(kaizen_drive,"execute",lambda *a,**k:pytest.fail("Drive must not be invoked"))
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",12345))
    headers={"origin":"http://localhost:5173","x-kaizen-local":"vault-v1","sec-fetch-site":"same-origin"}
    for action in ("start","files","preview","import"):
        assert client.post("/v1/kaizen/drive/"+action,json={},headers=headers).status_code==403

def test_title_only_not_sent_as_public_evidence(isolated):
    m.execute("professional","create",fields(title="AZIMUTAL",content="Texto sem relação com o título.",classification="public"))
    hits=m.execute("professional","search",{"query":"AZIMUTAL"})["hits"]
    assert hits and hits[0]["match"]=="title"
    assert not m.execute("professional","public-preview",{"query":"AZIMUTAL"})["hits"]


def test_learning_approval_and_scope(isolated):
    body = {"kind":"preference","title":"Preferência","content":"Consolidar homologacoes","source":"Teste sintético"}
    row = m.execute("professional","learning-suggest",body)["suggestion"]
    assert m.execute("professional","search",{"query":"homologacoes"})["hits"] == []
    assert m.execute("personal","learning-list",{})["suggestions"] == []
    with pytest.raises(RuntimeError):
        m.execute("professional","learning-suggest",body)
    decision = {"id":row["id"],"revision":1,"decision":"approve","confirmed":False}
    with pytest.raises(ValueError):
        m.execute("professional","learning-review",decision)
    with pytest.raises(LookupError):
        m.execute("personal","learning-review",dict(decision,confirmed=True))
    approved = m.execute("professional","learning-review",dict(decision,confirmed=True))["record"]
    assert approved["classification"] == "private"
    assert m.execute("professional","learning-list",{})["suggestions"] == []
    assert m.execute("professional","search",{"query":"homologacoes"})["hits"][0]["id"] == row["id"]
    assert m.public_snapshot("professional","homologacoes")["hits"] == []
    with pytest.raises(RuntimeError):
        m.execute("professional","learning-suggest",body)


def test_learning_reject_and_revision(isolated):
    row = m.execute("personal","learning-suggest",{"kind":"lesson","title":"Lição","content":"Teste rejeitado","source":""})["suggestion"]
    review = {"id":row["id"],"revision":2,"decision":"reject","confirmed":True}
    with pytest.raises(RuntimeError):
        m.execute("personal","learning-review",review)
    assert m.execute("personal","learning-review",dict(review,revision=1))["rejected"]
    assert m.execute("personal","learning-list",{})["suggestions"] == []
    assert m.execute("personal","list",{})["records"] == []


def test_learning_edit_requires_fresh_approval_and_persists(isolated):
    body = {"kind":"correction","title":"Prazo","content":"Cronograma antigo","source":"Teste sintético"}
    row = m.execute("professional","learning-suggest",body)["suggestion"]
    assert b"Cronograma antigo" not in (isolated/"learning-professional.dpapi").read_bytes()
    edit = dict(body,id=row["id"],revision=1,content="Cronograma atualizado")
    revised = m.execute("professional","learning-edit",edit)["suggestion"]
    assert revised["revision"] == 2 and revised["id"] == row["id"]
    assert m.execute("professional","learning-list",{})["suggestions"] == [revised]
    assert m.execute("professional","search",{"query":"cronograma"})["hits"] == []
    with pytest.raises(RuntimeError):
        m.execute("professional","learning-edit",edit)
    decision = {"id":row["id"],"revision":1,"decision":"approve","confirmed":True}
    with pytest.raises(RuntimeError):
        m.execute("professional","learning-review",decision)
    record = m.execute("professional","learning-review",dict(decision,revision=2))["record"]
    assert record["content"] == "Cronograma atualizado"
    assert m.execute("professional","list",{})["records"] == [record]
    assert m.execute("professional","delete",{"id":record["id"],"revision":2})["deleted"]
    assert m.execute("professional","search",{"query":"cronograma"})["hits"] == []


def test_local_context_consent_scope_and_stale_revision(isolated, monkeypatch):
    row = m.execute("professional", "create", fields(content="Cronograma PRIVADO-FICTICIO"))["record"]
    m.execute("personal", "create", fields(content="Cronograma OUTRO-CONTEXTO"))
    m.execute("professional", "learning-suggest", {"kind":"lesson","title":"Pendente","content":"Cronograma PENDENTE-FICTICIO","source":""})
    snap = m.execute("professional", "local-preview", {"query":"cronograma"})
    assert [h["id"] for h in snap["hits"]] == [row["id"]]
    assert "PRIVADO-FICTICIO" in snap["context"]
    assert "OUTRO-CONTEXTO" not in snap["context"] and "PENDENTE-FICTICIO" not in snap["context"]
    calls = []
    monkeypatch.setattr(m, "_infer_local", lambda snapshot, model: calls.append((snapshot, model)) or "Resposta [M1]")
    body = {"query":"cronograma","digest":snap["digest"],"consent":True,"model":"gemma3:1b"}
    with pytest.raises(ValueError):
        m.execute("professional", "local-answer", dict(body, consent=False))
    with pytest.raises(ValueError):
        m.execute("professional", "local-answer", dict(body, model="cloud"))
    assert not calls
    result = m.execute("professional", "local-answer", body)
    assert result["destination"] == "ollama-local" and len(calls) == 1
    m.execute("professional", "update", dict(fields(content="Cronograma revisado"),id=row["id"],revision=1))
    with pytest.raises(RuntimeError):
        m.execute("professional", "local-answer", body)
    assert len(calls) == 1


def test_local_inference_transport_is_fixed(isolated, monkeypatch):
    import httpx
    from contextlib import nullcontext
    from openjarvis.core import kaizen_capacity as cap
    monkeypatch.setattr(cap, "enabled", lambda: True)
    monkeypatch.setattr(cap, "lease", lambda host, model: nullcontext())
    original = httpx.Client
    calls = []
    def handler(request):
        assert str(request.url) == "http://127.0.0.1:11434/api/chat"
        payload = json.loads(request.content)
        assert "tools" not in payload and payload["keep_alive"] == 0
        assert payload["options"]["num_ctx"] == 2048
        calls.append(payload)
        return httpx.Response(200, json={"message":{"content":"Resposta local"}})
    def client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return original(**kwargs, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "Client", client)
    assert m._infer_local({"context":"Dados fictícios","query":"Pergunta fictícia"}, "gemma3:1b") == "Resposta local"
    assert len(calls) == 1


def test_profile_scoped_and_reviewed(isolated, monkeypatch):
    data = {"name":"Nome sintético","role":"Gestão fictícia","style":"concise","revision":0}
    saved = m.execute("professional","profile-save",data)["profile"]
    assert saved["revision"] == 1
    assert m.execute("professional","profile-get",{})["profile"] == saved
    assert m.execute("personal","profile-get",{})["profile"]["name"] == ""
    assert b"Nome sint" not in (isolated/"profile-professional.dpapi").read_bytes()
    with pytest.raises(RuntimeError):
        m.execute("professional","profile-save",data)
    m.execute("professional","create",fields(content="Cronograma fictício"))
    snap = m.execute("professional","local-preview",{"query":"cronograma"})
    assert "Nome sintético" in snap["context"]
    assert "Nome sintético" not in m.public_snapshot("professional","cronograma")["context"]
    m.execute("professional","profile-save",dict(data,revision=1,style="detailed"))
    monkeypatch.setattr(m,"_infer_local",lambda *a:pytest.fail("Stale context must not be sent"))
    with pytest.raises(RuntimeError):
        m.execute("professional","local-answer",{"query":"cronograma","digest":snap["digest"],"consent":True,"model":"gemma3:1b"})
    assert m.execute("professional","profile-delete",{"revision":2})["deleted"]
    assert m.execute("professional","profile-get",{})["profile"]["name"] == ""
