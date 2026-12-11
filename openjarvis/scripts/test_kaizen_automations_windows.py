"""Real DPAPI local automation state, simulated clock, no network."""
import os
import tempfile
from datetime import datetime
from openjarvis.core import kaizen_automations as a
assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    start=datetime(2026,12,11,8)
    now=datetime(2026,12,14,10)
    row=a.execute("create",{"name":"SYNTHETIC_ROUTINE_KAI","scope":"professional","kind":"reminder","frequency":"daily","start_date":"2026-12-11","time":"09:00"},start)["automation"]
    assert b"SYNTHETIC_ROUTINE_KAI" not in a._path().read_bytes()
    assert a.tick(now)==1 and a.tick(now)==0
    row=a.execute("list",{"scope":"professional"},now)["automations"][0]
    assert row["last_slot"]=="2026-12-14T09:00" and row["unread"]==1
    assert a.execute("summary",{})["unread"]==1
    assert not a.execute("list",{"scope":"personal"},now)["automations"]
    assert a.execute("delete",{"id":row["id"],"scope":"professional","revision":row["revision"]},now)["deleted"]
    assert not a._path().exists()
print("PASS Windows DPAPI automation scheduler")
