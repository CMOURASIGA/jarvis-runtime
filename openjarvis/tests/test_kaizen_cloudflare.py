import httpx
import pytest
from openjarvis.core import kaizen_cloudflare as cf

@pytest.fixture
def configured(monkeypatch, tmp_path):
    monkeypatch.setattr(cf.budget, 'get_data_dir', lambda: tmp_path)
    monkeypatch.setenv("KAIZEN_LOCAL_PROFILE", "1")
    monkeypatch.setenv("KAIZEN_CF_FREE_CONFIRMED", "1")
    monkeypatch.setenv("KAIZEN_CF_ACCOUNT_ID", "a"*32)
    monkeypatch.setenv("KAIZEN_CF_TOKEN", "fictional")
    monkeypatch.setattr(cf, "_attempts", 0)
    monkeypatch.setattr(cf, "_neurons", 0.0)

def test_consent_and_configuration(configured, monkeypatch):
    with pytest.raises(cf.CloudflareError, match="Confirme"):
        cf.ask("public", consent=False)
    monkeypatch.delenv("KAIZEN_CF_FREE_CONFIRMED")
    assert not cf.status()["configured"]
    with pytest.raises(cf.CloudflareError, match="não configurada"):
        cf.ask("public", consent=True)

def test_isolated_request(configured):
    import json
    def handler(req):
        assert req.url.host == "api.cloudflare.com"
        assert req.headers["Authorization"] == "Bearer fictional"
        body = json.loads(req.content)
        assert body["messages"][1] == {"role": "user", "content": "pergunta pública"}
        assert len(body["messages"]) == 2
        assert not body["store"] and not body["chat_template_kwargs"]["enable_thinking"]
        assert body["max_completion_tokens"] == 1024 and "tools" not in body
        return httpx.Response(200, json={"success": True, "result": {"choices":[{"message":{"content":"Resposta", "reasoning_content":"never return"},"finish_reason":"stop"}],"usage":{"total_tokens":137,"neurons":2.77}}})
    result = cf.ask("pergunta pública", consent=True, transport=httpx.MockTransport(handler))
    assert result["content"] == "Resposta" and "reasoning_content" not in result
    assert cf.status()["session_neurons_reported"] == 2.77

def test_no_retry_or_fallback(configured):
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(429)
    with pytest.raises(cf.CloudflareError) as err:
        cf.ask("public", consent=True, transport=httpx.MockTransport(handler))
    assert err.value.status == 429 and len(calls) == 1
    assert cf.status()["session_attempts"] == 1

def test_empty_answer_and_session_cap(configured, monkeypatch):
    def handler(req):
        return httpx.Response(200, json={"success":True,"result":{"choices":[{"message":{"content":""}}]}})
    with pytest.raises(cf.CloudflareError, match="resposta final"):
        cf.ask("public", consent=True, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(cf, "_attempts", cf.MAX_ATTEMPTS)
    with pytest.raises(cf.CloudflareError, match="Limite preventivo"):
        cf.ask("public", consent=True)

def test_research_consent_sources_and_persistence(configured):
    import json
    def search_handler(req):
        assert req.url.host == "api.you.com"
        assert "site:gov.br" in req.url.params["query"]
        assert "private history" not in str(req.url)
        assert "authorization" not in req.headers
        return httpx.Response(200, json={"results":{"web":[{"url":"https://www.gov.br/receitafederal/pt-br","title":"Receita","snippets":["Texto oficial de teste"]},{"url":"https://other.example","title":"Other","snippets":["ignore"]}]}})
    def model_handler(req):
        body = json.loads(req.content)
        assert body["messages"][1]["content"] == "private history"
        assert "Texto oficial de teste" in body["messages"][-1]["content"]
        assert "other.example" not in body["messages"][-1]["content"]
        return httpx.Response(200,json={"success":True,"result":{"choices":[{"message":{"content":"Resposta [1]"},"finish_reason":"stop"}],"usage":{"neurons":3}}})
    with pytest.raises(cf.CloudflareError, match="Autorize"):
        cf.ask("reforma tributária",consent=True,research=True)
    result = cf.ask("reforma tributária",consent=True,research=True,search_consent=True,history=[{"role":"user","content":"private history"}],transport=httpx.MockTransport(model_handler),search_transport=httpx.MockTransport(search_handler))
    assert len(result["sources"]) == 1
    assert cf.budget.read("a"*32)["daily_neurons_reported"] == 3
    assert cf.budget.read("a"*32)["daily_attempts"] == 1

def test_no_source_no_model(configured):
    def no_model(req):
        pytest.fail("must not invoke model")
    with pytest.raises(cf.CloudflareError, match="Nenhuma fonte"):
        cf.ask("reforma tributária",consent=True,research=True,search_consent=True,transport=httpx.MockTransport(no_model),search_transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"results":{}})))
    assert cf.budget.read("a"*32)["daily_neurons_reserved"] == 0

def test_persistent_daily_cap(configured, monkeypatch):
    monkeypatch.setattr(cf.budget,"MAX_ATTEMPTS",1)
    assert cf.budget.reserve("a"*32)
    assert cf.budget.reserve("a"*32) is None
    assert cf.budget.read("a"*32)["daily_attempts"] == 1

def test_legal_question_must_not_use_unverified_model(configured):
    with pytest.raises(cf.CloudflareError,match="exige pesquisa"):
        cf.ask("Quais leis complementares regulamentam a reforma tributária?",consent=True)
    assert cf.budget.read("a"*32)["daily_attempts"] == 0

def test_legal_search_uses_primary_domain(configured):
    from openjarvis.core.kaizen_public_search import search
    def handler(req):
        assert "site:planalto.gov.br" in req.url.params["query"]
        return httpx.Response(200,json={"results":{"web":[{"url":"https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm","title":"Lei","snippets":["Texto de teste"]}]}})
    sources, _, _ = search("Quais leis complementares regulamentam a reforma tributária?",transport=httpx.MockTransport(handler))
    assert len(sources) == 1

def test_recent_sources_and_direct_read():
    from openjarvis.core.kaizen_public_search import search
    def index(req):
        return httpx.Response(200,json={"results":{"web":[
            {"url":"https://www.gov.br/receitafederal/pt-br","title":"Portal genérico","date":"2026-12-10","snippets":["Portal"]},
            {"url":"https://www.gov.br/receitafederal/pt-br/noticias/antiga","title":"Antiga","date":"2025-01-01","snippets":["Antiga"]},
            {"url":"https://www.gov.br/receitafederal/pt-br/noticias/nova","title":"Nova","date":"2026-12-08","snippets":["Nova"]}
        ]}})
    def page(req):
        assert req.url.host=="www.gov.br" and "authorization" not in req.headers
        if req.url.path.endswith("/nova"):
            return httpx.Response(200,headers={"content-type":"text/html; charset=utf-8"},text='<meta property="article:published_time" content="2026-12-09T10:00:00Z"><article><p>'+("Texto oficial sobre a reforma tributária e a Receita Federal. "*8)+'</p><script>não incluir</script></article>')
        return httpx.Response(302,headers={"location":"http://127.0.0.1"})
    sources,evidence,_=search("notícias recentes da reforma tributária",transport=httpx.MockTransport(index),page_transport=httpx.MockTransport(page))
    assert sources[0]["title"]=="Nova" and sources[0]["access"]=="official_html"
    assert sources[0]["date"]=="2026-12-09" and sources[0]["date_origin"]=="publication"
    assert "não incluir" not in evidence
    assert sources[-1]["title"]=="Portal genérico"

def test_citation_gate(configured):
    index=httpx.MockTransport(lambda req:httpx.Response(200,json={"results":{"web":[{"url":"https://www.gov.br/noticia","title":"Fonte","snippets":["Texto"]}]}}))
    model=httpx.MockTransport(lambda req:httpx.Response(200,json={"success":True,"result":{"choices":[{"message":{"content":"Afirmação [99]"}}],"usage":{"neurons":2}}}))
    with pytest.raises(cf.CloudflareError,match="referências numeradas"):
        cf.ask("reforma tributária",consent=True,research=True,search_consent=True,transport=model,search_transport=index)
    assert cf.budget.read("a"*32)["daily_neurons_reported"]==2

def test_official_fallback_when_index_unavailable(configured):
    from openjarvis.core.kaizen_public_search import search
    def page(req):
        assert req.url.host=="www.planalto.gov.br"
        n="214" if "214" in req.url.path else "227"
        text=("<html><meta charset='windows-1252'><p>LEI COMPLEMENTAR Nº "+n+", DE 16 DE JANEIRO DE 2025</p><p>"+("Institui o Imposto sobre Bens e Serviços e disciplina os objetivos da reforma tributária. "*5)+"</p></html>")
        return httpx.Response(200,headers={"content-type":"text/html"},content=text.encode("cp1252"))
    results,evidence,_=search("Quais leis complementares regulamentam a reforma tributária?",transport=httpx.MockTransport(lambda req:httpx.Response(429)),page_transport=httpx.MockTransport(page))
    assert len(results)==2 and all(x["access"]=="official_html" for x in results)
    assert "LEI COMPLEMENTAR Nº 214" in evidence and "Serviços" in evidence
    assert "LEI COMPLEMENTAR Nº 227" in evidence

def test_receita_index_discovers_specific_news():
    from openjarvis.core.kaizen_public_search import primary_candidates
    def page(req):
        assert req.url.host=="www.gov.br"
        if req.url.path.endswith("/noticias/"):
            return httpx.Response(200,headers={"content-type":"text/html"},text='<a href="/receitafederal/pt-br/assuntos/noticias/2026/dezembro/ipi">Receita prorroga consulta IPI</a><a href="https://evil.example/noticias">Reforma tributária</a>')
        assert req.url.path.endswith("/ipi")
        return httpx.Response(200,headers={"content-type":"text/html; charset=utf-8"},text='<meta property="article:published_time" content="2026-12-08"><p>'+("Consulta pública sobre IPI e a reforma tributária. "*8)+'</p>')
    rows=primary_candidates("publicações mais recentes da Receita Federal sobre a reforma tributária",transport=httpx.MockTransport(page))
    assert len(rows)==1 and rows[0][0]["date"]=="2026-12-08"

def test_search_error_explains_no_cloudflare(configured):
    with pytest.raises(cf.CloudflareError,match="HTTP 429"):
        cf.ask("pesquise notícias",consent=True,research=True,search_consent=True,search_transport=httpx.MockTransport(lambda req:httpx.Response(429)),transport=httpx.MockTransport(lambda req:pytest.fail("model invoked")))
    assert cf.budget.read("a"*32)["daily_neurons_reserved"]==0

def test_official_canonical_redirect_only():
    from openjarvis.core.kaizen_public_search import get_official_html
    calls=[]
    def handler(req):
        calls.append(str(req.url))
        if req.url.host=="www.planalto.gov.br":
            return httpx.Response(301,headers={"location":"https://planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm"})
        return httpx.Response(200,headers={"content-type":"text/html"},text="<p>Texto oficial</p>")
    assert "Texto oficial" in get_official_html("https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm",transport=httpx.MockTransport(handler))
    assert len(calls)==2
    calls.clear()
    def blocked(req):
        calls.append(str(req.url))
        return httpx.Response(302,headers={"location":"http://127.0.0.1/private"})
    assert not get_official_html("https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm",transport=httpx.MockTransport(blocked))
    assert len(calls)==1

def test_publication_date_after_navigation_and_split_markup():
    from openjarvis.core.kaizen_public_search import read_official
    html="<html>"+("<p>Conteúdo de navegação longo sem relação com o artigo.</p>"*100)+"<header><span>Publicado</span> <span>em</span> <span>08/12/2026</span> 16h25 Atualizado em 10/12/2026</header><article><p>"+("Texto oficial sobre a reforma tributária. "*10)+"</p></article></html>"
    text,published=read_official("https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/dezembro/ipi","reforma tributária",transport=httpx.MockTransport(lambda req:httpx.Response(200,headers={"content-type":"text/html; charset=utf-8"},text=html)))
    assert text and published=="2026-12-08"

def test_camara_fallback_for_each_law():
    from openjarvis.core.kaizen_public_search import primary_candidates
    calls=[]
    def page(req):
        calls.append(req.url.host)
        if req.url.host=="www.planalto.gov.br":
            return httpx.Response(403)
        assert req.url.host=="www2.camara.leg.br"
        n="214" if "214" in req.url.path else "227"
        body="<h1>LEI COMPLEMENTAR Nº "+n+", DE 16 DE JANEIRO DE 2025</h1><p>EMENTA: "+("Descrição oficial dos objetivos e das regras do Imposto sobre Bens e Serviços. "*5)+"</p>"
        return httpx.Response(200,headers={"content-type":"text/html; charset=utf-8"},text=body)
    rows=primary_candidates("leis complementares da reforma tributária",transport=httpx.MockTransport(page))
    assert len(rows)==2 and all("www2.camara.leg.br" in row[0]["url"] for row in rows)
    assert calls==["www.planalto.gov.br","www2.camara.leg.br"]*2

def test_vault_lifecycle_metadata_only(configured, monkeypatch):
    monkeypatch.setenv("KAIZEN_CF_VAULT_ENABLED","1")
    monkeypatch.setattr(cf.vault,"available",lambda:True)
    rows={}
    monkeypatch.setattr(cf.vault,"load",lambda:rows.get("keys"))
    monkeypatch.setattr(cf.vault,"save",lambda a,t:rows.update(keys=(a,t)))
    monkeypatch.setattr(cf.vault,"remove",lambda:rows.clear())
    token="synthetic-token-not-real-123"
    body={"account":"a"*32,"token":token,"free_confirmed":True,"metadata_consent":True}
    def handler(req):
        assert req.method=="GET" and req.url.host=="api.cloudflare.com"
        assert req.url.path.endswith("/ai/models/search")
        assert req.headers["Authorization"]=="Bearer "+token
        return httpx.Response(200,json={"success":True,"result":[{"name":cf.MODEL}]})
    assert cf.credentials() is None # no fallback to environment
    tr=httpx.MockTransport(handler)
    with pytest.raises(cf.CloudflareError):
        cf.manage_vault("save",{**body,"metadata_consent":False},transport=tr)
    assert not rows
    result=cf.manage_vault("save",body,transport=tr)
    assert result["configured"] and token not in str(result) and "account" not in result
    assert cf.manage_vault("test",{"metadata_consent":True},transport=tr)["metadata_verified"]
    with pytest.raises(cf.CloudflareError):
        cf.manage_vault("save",{**body,"token":"different-fictitious-token"},transport=httpx.MockTransport(lambda req:httpx.Response(403)))
    assert rows["keys"]==("a"*32,token)
    assert not cf.manage_vault("remove",{"confirm_remove":True})["configured"]
    assert cf.credentials() is None and cf.budget.read("a"*32)["daily_attempts"]==0

def test_vault_http_guard():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from openjarvis.server.routes import _kaizen_vault_guard
    req=SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"),method="POST",headers={"host":"127.0.0.1:8000","x-kaizen-local":"vault-v1","origin":"http://localhost:5173","sec-fetch-site":"same-origin"})
    _kaizen_vault_guard(req)
    for key,value in [("origin","https://evil.example"),("host","evil.example:8000"),("sec-fetch-site","cross-site"),("x-kaizen-local","wrong"),("origin",None)]:
        old=req.headers[key]
        req.headers[key]=value
        with pytest.raises(HTTPException) as exc:
            _kaizen_vault_guard(req)
        assert exc.value.status_code==403
        req.headers[key]=old

def test_history_preserves_account_isolation(configured):
    a="a"*32
    d=cf.budget.reserve(a)
    cf.budget.settle(a,d,2.5)
    row=cf.budget.history(a)
    assert row["month_neurons"]==2.5 and row["daily_history"][0]["attempts"]==1
    assert cf.budget.history("b"*32)["daily_history"]==[]
