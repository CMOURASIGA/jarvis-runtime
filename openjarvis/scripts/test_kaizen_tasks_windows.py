"""Real DPAPI local task board lifecycle; synthetic data only."""
import os
import tempfile
from openjarvis.core import kaizen_tasks as t,kaizen_agents as a
assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    agent=a.execute("create",{"name":"Synthetic","instructions":"Local","scope":"professional","mode":"local"})["agent"]
    row=t.execute("create",{"title":"SYNTHETIC_TASK_KAI","description":"Test","scope":"professional","agent_id":agent["id"],"priority":"high","due_date":"2000-01-01"})["task"]
    assert b"SYNTHETIC_TASK_KAI" not in t._path().read_bytes()
    assert t.execute("list",{"scope":"professional"})["tasks"]==[row] and row["overdue"]
    assert not t.execute("list",{"scope":"personal"})["tasks"]
    row=t.execute("status",{"id":row["id"],"revision":1,"scope":"professional","status":"done","note":"Conferida"})["task"]
    assert not row["overdue"] and row["closed_at"]
    assert t.execute("delete",{"id":row["id"],"revision":2,"scope":"professional"})["deleted"]
    assert not t._path().exists()
    a.execute("delete",{"id":agent["id"],"revision":1})
print("PASS Windows DPAPI task board")
