"""HOM-KAI-011: one local acceptance scenario; no inference, real files are synthetic."""
import base64
import json
import sys
import uuid
from pathlib import Path
from urllib.request import Request
from urllib.error import HTTPError
import kaizen_memory_homologacao as helper
from kaizen_document_fixtures import pdf_fixture,docx_fixture
from kaizen_memory_homologacao import check,checks,counters,api

def long_call(path,body=None,override=None):
    req=Request(helper.BASE+path,headers={**helper.headers,**(override or {})},data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8"))
    try:
        with helper.opener.open(req,timeout=60) as r:
            return r.status,json.load(r)
    except HTTPError as e:
        return e.code,{}
helper.call=long_call

def run():
    tag="DOCKAI"+uuid.uuid4().hex
    before=counters()
    scope="specialized"
    records=[]
    try:
        cases=[("pdf",pdf_fixture(["Pagina inicial",tag+"PDF"]),"Página 2"),("docx",docx_fixture(tag+"DOCX"),"Corpo do documento"),("txt",(tag+"TXT").encode(),"Texto integral"),("md",("# "+tag+"MD").encode(),"Texto integral")]
        for ext,raw,locator in cases:
            marker=tag+ext.upper()
            body={"filename":tag+"."+ext,"data":base64.b64encode(raw).decode()}
            status,preview=api(scope,"document-preview",body)
            ok=status==200 and marker in preview.get("content","") and not preview.get("duplicate")
            if ok:
                code,data=api(scope,"document-import",dict(body,digest=preview["digest"],classification="private",confirmed=True))
                row=data.get("record")
                if code==200 and row:
                    records.append(row)
                ok=code==200 and bool(row)
                if ok:
                    code,hits=api(scope,"search",{"query":marker})
                    ok=code==200 and any(h.get("id")==row["id"] and h.get("locator")==locator and marker in h.get("excerpt","") for h in hits.get("hits",[]))
            check("Importação e origem "+ext.upper(),ok)
            if ext=="pdf" and ok:
                pdf_body,pdf_preview,pdf_row=body,preview,row
        if len(records)!=4:
            return
        code,_=api(scope,"document-import",dict(pdf_body,digest=pdf_preview["digest"],classification="private",confirmed=False))
        check("Bloqueio sem confirmação",code==400)
        code,_=api(scope,"document-import",dict(pdf_body,digest="0"*64,classification="private",confirmed=True))
        check("Bloqueio de revisão inválida",code==409)
        code,preview=api(scope,"document-preview",pdf_body)
        duplicate=code==200 and preview.get("duplicate") is True
        code,_=api(scope,"document-import",dict(pdf_body,digest=pdf_preview["digest"],classification="private",confirmed=True))
        check("Duplicidade por hash",duplicate and code==409)
        code,hits=api("personal","search",{"query":tag+"PDF"})
        check("Isolamento de contexto",code==200 and all(h.get("id")!=pdf_row["id"] for h in hits.get("hits",[])))
        code,preview=api(scope,"public-preview",{"query":tag+"PDF"})
        check("Documento privado excluído da revisão pública",code==200 and all(h.get("id")!=pdf_row["id"] for h in preview.get("hits",[])) and tag+"PDF" not in preview.get("context",""))
        code,data=api(scope,"document-classify",{"id":pdf_row["id"],"revision":pdf_row["revision"],"classification":"public"})
        if code==200:
            records[0]=data["record"]
        check("Reclassificação explícita",code==200)
        code,data=api(scope,"public-preview",{"query":tag+"PDF"})
        check("Origem documental preservada na revisão pública",code==200 and any(h.get("id")==pdf_row["id"] and h.get("locator")=="Página 2" for h in data.get("hits",[])) and "Página 2" in data.get("context",""))
        code,_=api(scope,"document-preview",{"filename":"empty.pdf","data":base64.b64encode(pdf_fixture([""])).decode()})
        check("PDF sem texto recusado",code==400)
        code,_=api(scope,"document-preview",{"filename":"invalid.doc","data":base64.b64encode(b"fake").decode()})
        check("Formato não suportado recusado",code==400)
    finally:
        removed=True
        for row in records:
            code,_=api(scope,"delete",{"id":row["id"],"revision":row["revision"]})
            removed=removed and code==200
        check("Remoção dos quatro documentos sintéticos",removed and len(records)==4)
        code,data=api(scope,"search",{"query":tag+"PDF"})
        check("Trecho removido da recuperação",code==200 and all(h.get("id") not in {r["id"] for r in records} for h in data.get("hits",[])))
        check("Consumo Cloudflare inalterado",before is not None and counters()==before)

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    try:
        run()
    except Exception:
        check("Comunicação com backend local",False)
    passed=len(checks)==16 and all(c["pass"] for c in checks)
    verdict="PASS_TECHNICAL" if passed else "FAIL"
    Path("hom-kaizen-011-result.json").write_text(json.dumps({"scenario":"HOM-KAI-011","verdict":verdict,"checks":checks},ensure_ascii=False,indent=2),encoding="utf-8")
    print("RESULTADO:",verdict,"|",sum(c["pass"] for c in checks),"/",len(checks))
    sys.exit(0 if passed else 1)
