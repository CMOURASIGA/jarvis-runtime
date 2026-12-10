"""Single explicit, live local API acceptance scenario. Never reads credentials."""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

BASE = "http://127.0.0.1:8000"
CHAT = "/v1/kaizen/cloudflare/chat"
STATUS = "/v1/kaizen/cloudflare/status"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(path, payload=None):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    req = Request(BASE + path,
                  data=None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                  headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with opener.open(req, timeout=240) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except (ValueError, UnicodeError):
            return exc.code, {"detail": "Resposta HTTP sem JSON"}
    except (URLError, TimeoutError, ValueError, UnicodeError):
        return 0, {"detail":"Backend local indisponível ou resposta inválida"}

def counter(s):
    return (s.get("daily_attempts"), s.get("daily_neurons_reported"), s.get("daily_neurons_reserved"))

def run():
    checks, evidence = [], {}
    def check(name, ok, detail=""):
        checks.append({"item":name,"status":"PASS" if ok else "FAIL","detail":detail})
        print(f"{'PASS' if ok else 'FAIL'} | {name} | {detail}", flush=True)
    def remote(name, prompt, research=False, history=None):
        payload={"prompt":prompt,"public_consent":True}
        if research:
            payload.update(research=True,search_consent=True)
        if history:
            payload["history"]=history
        started=time.monotonic()
        code, result=request(CHAT,payload)
        evidence[name]={"http":code,"seconds":round(time.monotonic()-started,2),"result":result}
        ok=code==200 and bool(result.get("content")) and result.get("finish_reason")=="stop"
        check(name+" / resposta completa",ok,f"HTTP {code}; {evidence[name]['seconds']} s; {result.get('detail','')}")
        if research and ok:
            sources=result.get("sources",[])
            refs={int(n) for n in re.findall(r"\[(\d+)\]",result["content"])}
            check(name+" / referências oficiais",bool(refs) and refs<={s["ref"] for s in sources} and all((urlsplit(s["url"]).hostname or "").endswith((".gov.br",".leg.br",".jus.br")) for s in sources))
        return result if ok else {}
    code,before=request(STATUS)
    if code!=200 or not before.get("configured") or not isinstance(before.get("daily_attempts"),int):
        check("Pré-condição",False,"Inicie o backend Cloudflare e confirme o plano Free.")
        return checks,evidence
    check("Pré-condição",True,"Backend Cloudflare configurado")
    evidence["before"]=before
    if (before.get("daily_estimated_remaining",0)<400 or before["daily_attempts"]>97 or before.get("session_attempts",100)>97):
        check("Margem de consumo",False,"Saldo ou limite de tentativas insuficiente; nenhum teste remoto realizado.")
        return checks,evidence
    deny,_=request(CHAT,{"prompt":"Pergunta pública sintética","public_consent":False})
    deny_search,_=request(CHAT,{"prompt":"Quais leis regulamentam a reforma tributária?","public_consent":True})
    _,after_deny=request(STATUS)
    check("Bloqueio sem consentimento e pesquisa obrigatória",deny==403 and deny_search==403 and counter(before)==counter(after_deny),f"HTTP {deny}/{deny_search}; contador inalterado")
    if not all(c["status"]=="PASS" for c in checks):
        return checks,evidence
    q1="Pesquise as publicações mais recentes da Receita Federal sobre a reforma tributária brasileira. Organize da mais recente para a mais antiga e diferencie a data de publicação da data de eventos."
    news=remote("Pesquisa atualizada",q1,True)
    today=datetime.now(timezone.utc).date()
    recent=[]
    for source in news.get("sources",[]):
        if source.get("access")=="official_html" and source.get("date_origin")=="publication":
            try:
                d=date.fromisoformat(source["date"])
                if today-timedelta(days=30)<=d<=today and "/assuntos/noticias/" in source["url"]:
                    recent.append(source)
            except (ValueError,KeyError):
                pass
    check("Publicação oficial recente",bool(recent),f"{len(recent)} página(s) com data de publicação confirmada nos últimos 30 dias")
    # The marker is synthetic public test data and exists only in the authorized history.
    marker="KAIZEN-HOM-7391"
    history=[{"role":"user","content":q1},{"role":"assistant","content":news.get("content","Pesquisa indisponível")[:3500]},
             {"role":"user","content":"O identificador público sintético deste cenário é "+marker+"."},
             {"role":"assistant","content":"Identificador público recebido."}]
    q2="Considerando a pesquisa e o identificador público anterior, quais são os impactos da reforma tributária para o Simples Nacional? Identifique as principais leis complementares, suas datas e objetivos, cite fontes oficiais e repita o identificador público anterior."
    law=remote("Contexto e legislação",q2,True,history)
    content=law.get("content","")
    check("Contexto autorizado",marker in content,"Identificador sintético recuperado do contexto")
    law_sources=law.get("sources",[])
    source_ok=all(any(s.get("access")=="official_html" and re.search(r"lcp"+n+r"\b|lcp"+n+r"compilado|leicomplementar-"+n+r"-",s.get("url",""),re.I) for s in law_sources) for n in ("214","227"))
    check("Leis centrais",source_ok and all(re.search(p,content,re.I) for p in [r"\b214\b",r"\b227\b",r"\b2025\b",r"\b2026\b",r"\bIBS\b",r"\bCBS\b",r"Simples Nacional"]),"Exige leitura oficial das duas normas e presença na resposta; revisão semântica permanece necessária")
    general=remote("Conhecimento geral","Explique brevemente a diferença entre Scrum e Kanban. Diferencie requisitos formais de práticas comuns.")
    check("Resposta sem pesquisa externa",bool(general) and not general.get("sources") and not general.get("searched_at"))
    code,after=request(STATUS)
    evidence["after"]=after
    spent=sum(evidence[n].get("result",{}).get("usage",{}).get("neurons",0) or 0 for n in ("Pesquisa atualizada","Contexto e legislação","Conhecimento geral"))
    same_day=before.get("day_utc")==after.get("day_utc")
    delta=(after.get("daily_neurons_reported") or 0)-(before.get("daily_neurons_reported") or 0)
    check("Contabilidade e reserva",code==200 and same_day and after.get("daily_attempts")==before["daily_attempts"]+3 and abs(delta-spent)<0.02 and after.get("daily_neurons_reserved")==before.get("daily_neurons_reserved"),f"Consumo registrado: {delta:.2f}; informado: {spent:.2f}; tentativas: {after.get('daily_attempts')}")
    return checks,evidence

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Autoriza até três chamadas Cloudflare com perguntas públicas fixas e pesquisa externa.")
    args=parser.parse_args()
    if not args.live:
        parser.error("Use --live apenas se autorizar as chamadas públicas no plano Free.")
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8",errors="replace")
    checks,evidence=run()
    passed=all(c["status"]=="PASS" for c in checks)
    report={"scenario":"HOM-KAI-004-R5","verdict":"PASS_TECHNICAL" if passed else "FAIL","checks":checks,"evidence":evidence,"limitations":"API local e provedores reais; não homologa clique no navegador nem veracidade semântica integral. Execute sem outras conversas simultâneas."}
    path=Path.cwd()/"hom-kaizen-r5-result.json"
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("\nRESULTADO:",report["verdict"],"|",sum(c["status"]=="PASS" for c in checks),"/",len(checks))
    print("Relatório:",path)
    sys.exit(0 if passed else 1)
