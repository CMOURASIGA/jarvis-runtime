"""Single live local knowledge test. Synthetic data only; never invokes inference."""
import json
import sys
import uuid
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from pathlib import Path

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
opener=build_opener(ProxyHandler({}),NoRedirect())
BASE="http://127.0.0.1:8000"
headers={"Content-Type":"application/json","Origin":"http://localhost:5173","X-Kaizen-Local":"vault-v1","Sec-Fetch-Site":"same-origin"}
checks=[]
def call(path,body=None,override=None):
    req=Request(BASE+path,headers={**headers,**(override or {})},data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8"))
    try:
        with opener.open(req,timeout=20) as r:
            return r.status,json.load(r)
    except HTTPError as e:
        return e.code,{}
def check(name,value):
    checks.append({"check":name,"pass":bool(value)})
    print(("PASS" if value else "FAIL")+" | "+name,flush=True)
def api(scope,action,body):
    return call("/v1/kaizen/knowledge/"+scope+"/"+action,body)
def counters():
    status,data=call("/v1/kaizen/cloudflare/status")
    if status!=200 or not data.get("configured"):
        return None
    return tuple(data.get(k) for k in ("day_utc","daily_attempts","daily_neurons_reported","daily_neurons_reserved"))
def run():
    marker="HOM-KAI-009-"+uuid.uuid4().hex
    row=None
    before=counters()
    try:
        status,_=call("/v1/kaizen/knowledge/personal/list",{},{"Origin":"https://example.org"})
        check("Bloqueio de origem externa",status==403)
        if status!=403:
            return
        fields={"title":marker,"content":"Conhecimento fictício: calendário azimutal "+marker,"classification":"private","source":"Homologação sintética"}
        status,data=api("personal","create",fields)
        row=data.get("record")
        check("Cadastro privado",status==200 and bool(row))
        if not row:
            return
        status,data=api("personal","list",{})
        check("Leitura persistente",status==200 and any(r.get("id")==row["id"] and r.get("content")==fields["content"] for r in data.get("records",[])))
        status,data=api("personal","search",{"query":marker})
        check("Recuperação de trechos",status==200 and any(h.get("id")==row["id"] for h in data.get("hits",[])))
        for scope in ("professional","specialized"):
            status,data=api(scope,"search",{"query":marker})
            check("Isolamento "+scope,status==200 and not any(h.get("id")==row["id"] for h in data.get("hits",[])))
        status,data=api("personal","update",dict(fields,content="Revisão fictícia "+marker,id=row["id"],revision=row["revision"]))
        updated=data.get("record")
        check("Edição e revisão",status==200 and updated is not None and updated.get("revision")==2)
        if updated:
            row=updated
        status,_=api("personal","delete",{"id":row["id"],"revision":0})
        check("Bloqueio de revisão antiga",status==409)
    finally:
        if row:
            status,_=api("personal","delete",{"id":row["id"],"revision":row["revision"]})
            check("Remoção do registro sintético",status==200)
            status,data=api("personal","search",{"query":marker})
            check("Registro não recuperado após remoção",status==200 and not any(h.get("id")==row["id"] for h in data.get("hits",[])))
        after=counters()
        check("Consumo Cloudflare inalterado",before is not None and before==after)

if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    try:
        run()
    except Exception:
        check("Comunicação com backend local",False)
    passed=len(checks)==11 and all(x["pass"] for x in checks)
    result={"scenario":"HOM-KAI-009","verdict":"PASS_TECHNICAL" if passed else "FAIL","checks":checks}
    Path("hom-kaizen-009-result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("RESULTADO:",result["verdict"],"|",sum(x["pass"] for x in checks),"/",len(checks))
    sys.exit(0 if passed else 1)
