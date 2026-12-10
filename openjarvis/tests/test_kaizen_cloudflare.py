import httpx
import pytest
from openjarvis.core import kaizen_cloudflare as cf

@pytest.fixture
def configured(monkeypatch):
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
