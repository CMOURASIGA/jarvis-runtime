"""Real Windows DPAPI and document parser smoke test, using only synthetic data."""
import base64
import os
import tempfile
from openjarvis.core import kaizen_memory as m
from kaizen_document_fixtures import pdf_fixture,docx_fixture

assert os.name=="nt"
with tempfile.TemporaryDirectory() as directory:
    os.environ["LOCALAPPDATA"]=directory
    os.environ["KAIZEN_LOCAL_PROFILE"]="1"
    for ext,raw,locator in (
        ("pdf",pdf_fixture(["Primeira pagina","MarcadorAZIMUTAL"]),"Página 2"),
        ("docx",docx_fixture("MarcadorAZIMUTAL"),"Corpo do documento"),
        ("txt","MarcadorAZIMUTAL 🚀".encode(),"Texto integral"),
        ("md",b"# MarcadorAZIMUTAL","Texto integral"),
    ):
        body={"filename":"synthetic."+ext,"data":base64.b64encode(raw).decode()}
        preview=m.execute("specialized","document-preview",body)
        assert "MarcadorAZIMUTAL" in preview["content"] and not preview["duplicate"]
        row=m.execute("specialized","document-import",dict(body,digest=preview["digest"],classification="private",confirmed=True))["record"]
        path=m._path("specialized")
        assert b"MarcadorAZIMUTAL" not in path.read_bytes()
        assert any(h["locator"]==locator for h in m.execute("specialized","search",{"query":"MarcadorAZIMUTAL"})["hits"])
        assert not m.execute("professional","search",{"query":"MarcadorAZIMUTAL"})["hits"]
        assert not m.execute("specialized","public-preview",{"query":"MarcadorAZIMUTAL"})["hits"]
        assert m.execute("specialized","delete",{"id":row["id"],"revision":row["revision"]})["deleted"]
        assert not path.exists()
        print("PASS Windows DPAPI document "+ext.upper())
