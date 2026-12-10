"""Integrated local-memory chat acceptance; optional single real public inference."""
import argparse
import json
import sys
import uuid
from pathlib import Path
from kaizen_memory_homologacao import api, counters, call, check, checks

def run(live):
    tag="HOMKAI"+uuid.uuid4().hex
    private_marker="PRIVADO-"+uuid.uuid4().hex
    public_marker="PUBLICO-"+uuid.uuid4().hex
    other_marker="OUTRO-"+uuid.uuid4().hex
    rows=[]
    before=counters()
    expected=0
    spent=None
    try:
        for scope,classification,marker in (("professional","private",private_marker),("professional","public",public_marker),("personal","public",other_marker)):
            status,data=api(scope,"create",{"title":tag,"content":tag+" identificador fictício "+marker,"classification":classification,"source":"Homologação sintética"})
            if status==200:
                rows.append((scope,data["record"]))
            else:
                check("Cadastro de dados sintéticos",False)
                return
        check("Cadastro de dados sintéticos",len(rows)==3)
        status,data=api("professional","search",{"query":tag})
        local=json.dumps(data,ensure_ascii=False)
        check("Consulta local encontra privado e público",status==200 and private_marker in local and public_marker in local and other_marker not in local)
        query="Qual é o identificador fictício de "+tag+"? Repita exatamente."
        status,preview=api("professional","public-preview",{"query":query})
        check("Revisão pública contém exclusivamente o registro sintético autorizado",status==200 and bool(preview.get("hits")) and all(h.get("id")==rows[1][1]["id"] for h in preview["hits"]) and public_marker in preview.get("context","") and private_marker not in json.dumps(preview) and other_marker not in json.dumps(preview))
        if status!=200 or not preview.get("digest"):
            return
        digest=preview["digest"]
        status,_=api("professional","public-answer",{"query":query,"digest":digest,"consent":False})
        check("Recusa sem consentimento",status==403)
        status,_=api("professional","public-answer",{"query":query,"digest":"0"*64,"consent":True})
        check("Recusa revisão inválida",status==409)
        check("Nenhum consumo antes da autorização",before is not None and counters()==before)
        if not all(c["pass"] for c in checks):
            return
        if live:
            stat,quota=call("/v1/kaizen/cloudflare/status")
            if stat!=200 or before is None or quota.get("daily_estimated_remaining",0)<100 or quota.get("session_attempts",100)>=quota.get("session_limit",100) or before[1]>=100:
                check("Margem para inferência",False)
                return
            status,answer=api("professional","public-answer",{"query":query,"digest":digest,"consent":True})
            expected=1
            spent=answer.get("usage",{}).get("neurons")
            text=answer.get("content","")
            check("Gemma 4 recupera conhecimento público real",status==200 and answer.get("finish_reason")=="stop" and public_marker in text and private_marker not in text and other_marker not in text)
        scope,row=rows[1]
        body={k:row[k] for k in ("title","content","source","classification")}
        body.update(classification="private",id=row["id"],revision=row["revision"])
        status,data=api(scope,"update",body)
        if status==200:
            rows[1]=(scope,data["record"])
        check("Reclassificação de registro",status==200)
        status,_=api("professional","public-answer",{"query":query,"digest":digest,"consent":True})
        check("Bloqueio após reclassificação",status==409)
        status,data=api("professional","public-preview",{"query":query})
        check("Nova revisão não contém registro reclassificado",status==200 and all(h.get("id")!=rows[1][1]["id"] for h in data.get("hits",[])) and public_marker not in data.get("context",""))
    finally:
        cleaned=True
        for scope,row in rows:
            status,_=api(scope,"delete",{"id":row["id"],"revision":row["revision"]})
            cleaned=cleaned and status==200
        check("Remoção dos registros sintéticos",cleaned and len(rows)==3)
        after=counters()
        ok=before is not None and after is not None and before[0]==after[0] and after[1]==before[1]+expected and after[3]==before[3]
        if ok:
            ok=(abs(after[2]-before[2]-spent)<0.02) if expected and isinstance(spent,(int,float)) else (expected==0 and after[2]==before[2])
        check("Consumo conciliado",ok)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live-public",action="store_true",help="Autoriza uma chamada Cloudflare com dados públicos fictícios.")
    args=parser.parse_args()
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    # The legacy helper uses a 20-second timeout; a real inference can exceed that.
    import kaizen_memory_homologacao as helper
    from urllib.request import Request
    from urllib.error import HTTPError
    def long_call(path,body=None,override=None):
        req=Request(helper.BASE+path,headers={**helper.headers,**(override or {})},data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8"))
        try:
            with helper.opener.open(req,timeout=180) as response:
                return response.status,json.load(response)
        except HTTPError as e:
            return e.code,{}
    helper.call=long_call
    call=long_call
    try:
        run(args.live_public)
    except Exception:
        check("Comunicação com backend local",False)
    total=12 if args.live_public else 11
    passed=len(checks)==total and all(c["pass"] for c in checks)
    verdict=("PASS_TECHNICAL" if args.live_public else "PASS_LOCAL_ONLY") if passed else "FAIL"
    Path("hom-kaizen-010-result.json").write_text(json.dumps({"scenario":"HOM-KAI-010","verdict":verdict,"checks":checks},ensure_ascii=False,indent=2),encoding="utf-8")
    print("RESULTADO:",verdict,"|",sum(c["pass"] for c in checks),"/",len(checks))
    sys.exit(0 if passed else 1)
