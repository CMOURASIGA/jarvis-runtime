import json
from urllib.parse import parse_qs,urlsplit
import httpx
import pytest
from openjarvis.core import kaizen_drive as d,kaizen_memory as m

@pytest.fixture
def pilot(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    monkeypatch.setattr(d,"_PREVIEW",None)
    rows=[{"id":"a","email":"alpha@example.test","permission_id":"pa","client_id":"dummy","client_secret":"dummy","refresh_token":"ra"},{"id":"b","email":"beta@example.test","permission_id":"pb","client_id":"dummy","client_secret":"dummy","refresh_token":"rb"}]
    d._store(rows)
    calls=[]
    meta={"id":"f","name":"synthetic.txt","mimeType":"text/plain","size":"23","version":"1","modifiedTime":"2026-01-01T00:00:00Z","trashed":False,"capabilities":{"canDownload":True}}
    def handler(req):
        calls.append(req)
        path=req.url.path
        if str(req.url)==d.TOKEN:
            token=parse_qs(req.content.decode()).get("refresh_token",["ra"])[0]
            return httpx.Response(200,json={"scope":d.SCOPE,"access_token":token})
        if path.endswith("/about"):
            a=req.headers["authorization"]=="Bearer ra"
            return httpx.Response(200,json={"user":{"permissionId":"pa" if a else "pb","emailAddress":"alpha@example.test" if a else "beta@example.test"}})
        if path.endswith("/files"):
            return httpx.Response(200,json={"files":[meta],"nextPageToken":"next"})
        if path.endswith("/files/f"):
            return httpx.Response(200,content=b"SINTETICO AZIMUTAL" if req.url.params.get("alt")=="media" else json.dumps(meta).encode())
        if str(req.url)==d.REVOKE:
            return httpx.Response(200)
        return httpx.Response(404)
    monkeypatch.setattr(d,"_client",lambda:httpx.Client(transport=httpx.MockTransport(handler),follow_redirects=False))
    return calls,meta

def test_accounts_review_and_import(pilot):
    calls,meta=pilot
    assert d.execute("accounts",{})["accounts"]==[{"id":"a","email":"alpha@example.test"},{"id":"b","email":"beta@example.test"}]
    assert calls==[]
    files=d.execute("files",{"account":"a","folder":"root","query":"O'Brien","page_token":""})
    assert files["files"][0]["supported"]
    assert "O\\'Brien" in calls[-1].url.params["q"]
    body={"account":"a","file":"f","scope":"professional"}
    preview=d.execute("preview",body)
    assert preview["origin"]["account"]=="alpha@example.test" and "AZIMUTAL" in preview["content"]
    assert not m.execute("professional","list",{})["records"]
    with pytest.raises(ValueError):
        d.execute("import",dict(body,digest=preview["digest"],confirmed=False))
    row=d.execute("import",dict(body,digest=preview["digest"],confirmed=True))["record"]
    assert row["classification"]=="private" and row["document"]["origin"]["file_id"]=="f"
    assert not m.execute("personal","search",{"query":"AZIMUTAL"})["hits"]
    assert not m.execute("professional","public-preview",{"query":"AZIMUTAL"})["hits"]
    with pytest.raises(ValueError):
        m.execute("professional","document-classify",{"id":row["id"],"revision":1,"classification":"public"})
    assert m.execute("professional","search",{"query":"AZIMUTAL"})["hits"][0]["origin"]["account"]=="alpha@example.test"
    assert d.execute("preview",body)["duplicate"]
    with pytest.raises(RuntimeError):
        d.execute("import",dict(body,digest=preview["digest"],confirmed=True))
    assert all(req.method=="GET" or str(req.url) in (d.TOKEN,d.REVOKE) for req in calls)

def test_changed_version_and_wrong_account(pilot):
    calls,meta=pilot
    body={"account":"a","file":"f","scope":"professional"}
    p=d.execute("preview",body)
    with pytest.raises(d.DriveError) as error:
        d.execute("import",dict(body,account="b",digest=p["digest"],confirmed=True))
    assert error.value.status==409
    p=d.execute("preview",body)
    meta["version"]="2"
    with pytest.raises(d.DriveError) as error:
        d.execute("import",dict(body,digest=p["digest"],confirmed=True))
    assert error.value.status==409
    assert not m.execute("professional","list",{})["records"]

def test_revocation_and_no_secret_in_status(pilot):
    assert d.execute("disconnect",{"account":"a","confirmed":True})["revoked"]
    assert d.execute("accounts",{})["accounts"]==[{"id":"b","email":"beta@example.test"}]
    assert not d.execute("forget",{"account":"b","confirmed":True})["revoked"]
    assert d.execute("accounts",{})["accounts"]==[]

def test_scope_mismatch_rejected():
    with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"access_token":"fake","scope":"https://www.googleapis.com/auth/drive"}))) as client:
        with pytest.raises(d.DriveError) as error:
            d._token(client,{"client_id":"fake","client_secret":"fake"},grant_type="authorization_code")
    assert error.value.status==403

def test_loopback_callback_pkce(pilot,monkeypatch):
    import time
    from urllib.request import urlopen
    captured=[]
    monkeypatch.setattr(d,"_finish",lambda pending,code:captured.append((pending,code)))
    monkeypatch.setattr(d,"_PENDING",None)
    response=d.start({"client_id":"syntheticclient123.apps.googleusercontent.com","client_secret":"synthetic_secret","confirmed":True})
    params=parse_qs(urlsplit(response["url"]).query)
    assert params["scope"]==[d.SCOPE] and params["code_challenge_method"]==["S256"]
    redirect=params["redirect_uri"][0]
    assert redirect.startswith("http://127.0.0.1:")
    from urllib.error import HTTPError
    with pytest.raises(HTTPError):
        urlopen(redirect+"?state=wrong&code=fake",timeout=5)
    assert not captured
    with urlopen(redirect+"?state="+params["state"][0]+"&code=fake",timeout=5) as r:
        assert r.status==200
    for _ in range(50):
        if d._PENDING is None:
            break
        time.sleep(.02)
    assert d._PENDING is None and captured[0][1]=="fake"
    import base64,hashlib
    assert params["code_challenge"][0]==base64.urlsafe_b64encode(hashlib.sha256(captured[0][0]["verifier"].encode()).digest()).decode().rstrip("=")
