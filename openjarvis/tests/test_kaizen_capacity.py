import pytest
from openjarvis.core.kaizen_capacity import check, lease
from openjarvis.engine.ollama import _ollama_request_options

def test_low_ram_and_unknown(monkeypatch):
    for model, gib in [("gemma3:4b", 1.35), ("qwen2.5:7b", 7), ("gemma3:1b", 2)]:
        with pytest.raises(RuntimeError, match="RAM insuficiente"):
            check(model, int(gib * 2**30))
    with pytest.raises(RuntimeError, match="não homologado"):
        check("unknown", 100 * 2**30)
    check("gemma3:4b", 6 * 2**30)

def test_local_only_and_serial(monkeypatch):
    monkeypatch.setenv("KAIZEN_LOCAL_PROFILE", "1")
    monkeypatch.setattr("openjarvis.core.kaizen_capacity.psutil.virtual_memory", lambda: type("M", (), {"available": 10 * 2**30})())
    with pytest.raises(RuntimeError, match="remoto"):
        with lease("https://remote.invalid", "gemma3:1b"):
            pass
    with lease("http://127.0.0.1:11434", "gemma3:1b"):
        with pytest.raises(RuntimeError, match="andamento"):
            with lease("http://127.0.0.1:11434", "gemma3:1b"):
                pass
    with lease("http://127.0.0.1:11434", "gemma3:1b"):
        pass
    opts = _ollama_request_options(temperature=.7, max_tokens=2048, kwargs={"num_ctx":16384})
    assert opts["num_ctx"] == 2048 and opts["num_predict"] == 512


def test_nemotron_nano_pilot_capacity(monkeypatch):
    from openjarvis.core.kaizen_capacity import snapshot
    monkeypatch.setenv("KAIZEN_LOCAL_PROFILE", "1")
    gib = 2**30
    model = "nemotron-3-nano:4b"
    assert snapshot()["requirements"][model] == 6.0
    with pytest.raises(RuntimeError, match="RAM insuficiente"):
        check(model, 6 * gib - 1)
    check(model, 6 * gib)
    with pytest.raises(RuntimeError, match="não homologado"):
        check("nemotron-3-nano:30b", 100 * gib)
    monkeypatch.setattr("openjarvis.core.kaizen_capacity.psutil.virtual_memory", lambda: type("M", (), {"available": 6 * gib})())
    with lease("http://127.0.0.1:11434", model):
        pass
