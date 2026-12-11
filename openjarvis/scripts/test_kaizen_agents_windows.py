"""Real Windows DPAPI profile persistence, no remote inference."""
import os
import tempfile
from openjarvis.core import kaizen_agents as a, kaizen_memory as m

assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    row=a.execute("create",{"name":"SYNTHETIC_AGENT_KAI","instructions":"Consulta local sintética","scope":"professional","mode":"local"})["agent"]
    assert b"SYNTHETIC_AGENT_KAI" not in a._path().read_bytes()
    assert a.execute("list",{})["agents"]==[row]
    record=m.execute("professional","create",{"title":"Teste","content":"AZIMUTAL","classification":"private","source":"CI"})["record"]
    assert a.execute("lookup",{"id":row["id"],"query":"AZIMUTAL"})["hits"][0]["id"]==record["id"]
    row=a.execute("pause",{"id":row["id"],"revision":1,"paused":True})["agent"]
    try:
        a.execute("lookup",{"id":row["id"],"query":"AZIMUTAL"})
        raise AssertionError("Paused profile was usable")
    except PermissionError:
        pass
    assert a.execute("delete",{"id":row["id"],"revision":2})["deleted"]
    assert not a._path().exists()
    assert m.execute("professional","delete",{"id":record["id"],"revision":1})["deleted"]
print("PASS Windows DPAPI specialist profiles")
