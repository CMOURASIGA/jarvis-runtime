import base64
import io
import zipfile
import pytest
from openjarvis.core import kaizen_documents as d
from openjarvis.core import kaizen_memory as m
from scripts.kaizen_document_fixtures import pdf_fixture, docx_fixture

@pytest.fixture
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"available",lambda:True)
    monkeypatch.setattr(m.vault,"path",lambda:tmp_path/"workers-ai.dpapi")
    monkeypatch.setattr(m.vault,"crypt",lambda data,decrypt=False:bytes(x^0xA5 for x in data))
    return tmp_path

def payload(name,raw):
    return {"filename":name,"data":base64.b64encode(raw).decode("ascii")}

@pytest.mark.parametrize("name,raw,needle,locator",[
    ("test.pdf",pdf_fixture(["Primeira pagina","MarcadorAZIMUTAL"]), "MarcadorAZIMUTAL","Página 2"),
    ("test.docx",docx_fixture("MarcadorAZIMUTAL"),"MarcadorAZIMUTAL","Corpo do documento"),
    ("test.txt","MarcadorAZIMUTAL 🚀".encode(),"MarcadorAZIMUTAL","Texto integral"),
    ("test.md",b"# MarcadorAZIMUTAL","MarcadorAZIMUTAL","Texto integral"),
])
def test_import_formats_and_locator(isolated,name,raw,needle,locator):
    body=payload(name,raw)
    preview=m.execute("professional","document-preview",body)
    assert needle in preview["content"] and not preview["duplicate"]
    assert m.execute("professional","list",{})["records"]==[]
    with pytest.raises(ValueError):
        m.execute("professional","document-import",dict(body,digest=preview["digest"],classification="private",confirmed=False))
    with pytest.raises(RuntimeError):
        m.execute("professional","document-import",dict(body,digest="0"*64,classification="private",confirmed=True))
    row=m.execute("professional","document-import",dict(body,digest=preview["digest"],classification="private",confirmed=True))["record"]
    hits=m.execute("professional","search",{"query":needle})["hits"]
    assert any(h["locator"]==locator and h["document"]==name and needle in h["excerpt"] for h in hits)
    assert m.execute("personal","search",{"query":needle})["hits"]==[]
    assert not m.execute("professional","public-preview",{"query":needle})["hits"]
    assert m.execute("professional","document-preview",body)["duplicate"]
    with pytest.raises(RuntimeError):
        m.execute("professional","document-import",dict(body,digest=preview["digest"],classification="private",confirmed=True))
    with pytest.raises(ValueError):
        m.execute("professional","update",{"id":row["id"],"revision":1,"title":"Edited","content":"fake","source":"fake","classification":"public"})
    row=m.execute("professional","document-classify",{"id":row["id"],"revision":1,"classification":"public"})["record"]
    assert locator in m.execute("professional","public-preview",{"query":needle})["context"]
    assert m.execute("professional","delete",{"id":row["id"],"revision":2})["deleted"]
    assert not m.execute("professional","search",{"query":needle})["hits"]

def test_reject_invalid_and_unsupported():
    for name,raw in [("fake.pdf",b"not pdf"),("empty.pdf",pdf_fixture([""])),("big.pdf",pdf_fixture(["Page"]*41)),("fake.docx",b"bad zip"),("bad.txt",b"\0\x01"),("old.doc",b"fake"),("../bad.txt",b"text")]:
        with pytest.raises(ValueError):
            d.preview(name,base64.b64encode(raw).decode())
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("word/document.xml",'<!DOCTYPE a [<!ENTITY x "bad">]><a>&x;</a>')
    with pytest.raises(ValueError):
        d.preview("unsafe.docx",base64.b64encode(out.getvalue()).decode())
