"""Exercise real DPAPI account storage without Google credentials or network."""
import os
import tempfile
from openjarvis.core import kaizen_drive as drive

assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    row={"id":"synthetic","email":"example@example.test","permission_id":"fake","client_id":"synthetic","client_secret":"FAKE_SECRET_WINDOWS_TEST","refresh_token":"FAKE_REFRESH_WINDOWS_TEST"}
    drive._store([row])
    encrypted=drive._path().read_bytes()
    assert b"FAKE_SECRET_WINDOWS_TEST" not in encrypted and b"FAKE_REFRESH_WINDOWS_TEST" not in encrypted
    assert drive._accounts()==[row]
    assert drive.execute("accounts",{})["accounts"]==[{"id":"synthetic","email":"example@example.test"}]
    assert drive.execute("forget",{"account":"synthetic","confirmed":True})["removed"]
    assert not drive._path().exists()
print("PASS Windows DPAPI Google account vault")
