"""Real DPAPI smoke test in isolated temporary directory with fictional credentials."""
import importlib.util
import os
from pathlib import Path
import tempfile

spec=importlib.util.spec_from_file_location("kaizen_vault",Path(__file__).resolve().parents[1]/"src/openjarvis/core/kaizen_vault.py")
vault=importlib.util.module_from_spec(spec)
spec.loader.exec_module(vault)
assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    a="a"*32
    first="fictional-windows-token-123456"
    second="fictional-replacement-123456"
    assert vault.load() is None
    vault.save(a,first)
    assert first.encode() not in vault.path().read_bytes()
    assert vault.load()==(a,first)
    vault.save(a,second)
    assert vault.load()==(a,second)
    assert second.encode() not in vault.path().read_bytes()
    vault.remove()
    assert vault.load() is None and not vault.path().exists()
print("PASS: Windows DPAPI save/read/replace/remove")
