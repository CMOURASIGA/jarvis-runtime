"""Isolated genuine Windows DPAPI test. No real user data or external calls."""
import os
import tempfile
from openjarvis.core import kaizen_memory as m

assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    fields={"title":"SyntheticMemory-7f","content":"Marcador fictício para homologação","classification":"private","source":"CI"}
    row=m.execute("personal","create",fields)["record"]
    path=m._path("personal")
    assert b"SyntheticMemory-7f" not in path.read_bytes()
    assert m.execute("personal","list",{})["records"][0]==row
    assert not m.execute("professional","search",{"query":"SyntheticMemory"})["hits"]
    assert m.execute("personal","search",{"query":"homologacao"})["hits"][0]["id"]==row["id"]
    row=m.execute("personal","update",dict(fields,content="Revisão sintética",id=row["id"],revision=1))["record"]
    assert row["revision"]==2
    assert m.execute("personal","delete",{"id":row["id"],"revision":2})["deleted"]
    assert not path.exists()
print("PASS: Windows DPAPI knowledge lifecycle and scope isolation")
