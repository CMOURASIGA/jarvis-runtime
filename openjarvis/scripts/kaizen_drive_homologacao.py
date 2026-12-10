"""HOM-KAI-012: read a user-selected synthetic TXT from an authorized Drive account."""
import json
import sys
from pathlib import Path
from kaizen_memory_homologacao import call,api,counters,check,checks

def drive(action,body):
    return call("/v1/kaizen/drive/"+action,body)

def run():
    before=counters()
    code,data=drive("accounts",{})
    accounts=data.get("accounts",[])
    check("Conta Google autorizada",code==200 and bool(accounts))
    if not accounts:
        return
    for i,row in enumerate(accounts,1):
        print(f"{i}: {row['email']}")
    try:
        choice=int(input("Número da conta de teste: "))
        if not 1<=choice<=len(accounts):
            raise ValueError("Conta inválida")
        account=accounts[choice-1]["id"]
    except (ValueError,IndexError):
        check("Seleção de conta",False)
        return
    code,data=drive("files",{"account":account,"folder":"root","query":"HOM-KAI-012.txt","page_token":""})
    matches=[f for f in data.get("files",[]) if f["name"]=="HOM-KAI-012.txt" and f["supported"] and f["mimeType"]=="text/plain"]
    check("Localização do TXT sintético na raiz",code==200 and len(matches)==1)
    if len(matches)!=1:
        return
    body={"account":account,"file":matches[0]["id"],"scope":"specialized"}
    marker="KAIZEN-DRIVE-SINTETICO-012"
    row=None
    try:
        code,p=drive("preview",body)
        check("Revisão de conteúdo sintético e origem",code==200 and p.get("content","").strip()==marker and p.get("origin",{}).get("file_id")==body["file"] and not p.get("duplicate"))
        if not checks[-1]["pass"]:
            return
        code,_=drive("import",dict(body,digest=p["digest"],confirmed=False))
        check("Importação sem confirmação recusada",code==400)
        if input("Autoriza importar exclusivamente esse TXT fictício? Digite SIM: ")!="SIM":
            return
        code,data=drive("import",dict(body,digest=p["digest"],confirmed=True))
        row=data.get("record")
        check("Importação privada",code==200 and bool(row) and row.get("classification")=="private")
        if not row:
            return
        code,data=api("specialized","search",{"query":marker})
        check("Consulta e origem Google",code==200 and any(h.get("id")==row["id"] and h.get("origin",{}).get("file_id")==body["file"] for h in data.get("hits",[])))
        code,data=api("specialized","public-preview",{"query":marker})
        check("Exclusão do documento da revisão pública",code==200 and all(h.get("id")!=row["id"] for h in data.get("hits",[])))
        code,_=api("specialized","document-classify",{"id":row["id"],"revision":row["revision"],"classification":"public"})
        check("Reclassificação pública bloqueada",code==400)
    finally:
        drive("cancel-preview",{})
        if row:
            code,_=api("specialized","delete",{"id":row["id"],"revision":row["revision"]})
            check("Remoção da cópia sintética local",code==200)
        check("Consumo Cloudflare inalterado",before is not None and counters()==before)
if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    try:run()
    except Exception:check("Comunicação com backend local",False)
    passed=len(checks)==10 and all(c["pass"] for c in checks)
    verdict="PASS_TECHNICAL" if passed else "FAIL"
    Path("hom-kaizen-012-result.json").write_text(json.dumps({"scenario":"HOM-KAI-012","verdict":verdict,"checks":checks},ensure_ascii=False,indent=2),encoding="utf-8")
    print("RESULTADO:",verdict,"|",sum(c["pass"] for c in checks),"/",len(checks))
    sys.exit(0 if passed else 1)
