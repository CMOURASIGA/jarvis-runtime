"""Bounded keyless public search; do not fetch result URLs."""
from datetime import datetime, timezone
from urllib.parse import urlsplit
import re
import unicodedata
import httpx

SEARCH_URL = "https://api.you.com/v1/agents/search"

def requires_research(prompt):
    s = "".join(c for c in unicodedata.normalize("NFD", prompt.lower()) if not unicodedata.combining(c))
    return bool(re.search(r"\b(pesquis\w*|noticias?|atualizad\w*|mais recent\w*|em tempo real|hoje|ontem|vigent\w*|legislacao|lei[s]?|decreto[s]?|portaria[s]?|tributari\w*|receita federal|simples nacional|imposto[s]?|ibs|cbs|links? oficiais|fontes oficiais)\b", s))

def official_topic(prompt):
    return bool(re.search(r"\b(tribut[aá]ri\w*|receita federal|simples nacional|imposto[s]?|legisla[cç][aã]o brasileira|ibs|cbs)\b", prompt, re.I))

def safe_url(url):
    try:
        p = urlsplit(url)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password and len(url) <= 1000
    except (ValueError, TypeError):
        return False

def official(url):
    host = urlsplit(url).hostname or ""
    return host == "gov.br" or host.endswith(".gov.br") or host.endswith(".leg.br") or host.endswith(".jus.br")

def search(prompt, transport=None):
    restricted = official_topic(prompt)
    legal = bool(re.search(r"\b(leis? complementares?|leis? complementar|plp|legisla[cç][aã]o|decreto[s]?)\b", prompt, re.I))
    query = prompt[:1000] + (" site:planalto.gov.br" if restricted and legal else " site:gov.br" if restricted else "")
    with httpx.Client(timeout=25, follow_redirects=False, trust_env=False, transport=transport) as client:
        response = client.get(SEARCH_URL, params={"query":query,"count":6},
            headers={"Accept":"application/json","User-Agent":"Kaizen/1.0"})
        response.raise_for_status()
        results = response.json().get("results") or {}
    sources, evidence, seen = [], [], set()
    for section in ("web","news"):
        for item in results.get(section) or []:
            url = item.get("url","")
            if not isinstance(url,str) or not safe_url(url) or url in seen or (restricted and not official(url)):
                continue
            snippets = item.get("snippets") or []
            if not isinstance(snippets,list):
                snippets = []
            excerpt = (" ".join(str(x) for x in snippets) or str(item.get("description") or "")).strip()[:1800]
            if not excerpt:
                continue
            seen.add(url)
            ref = len(sources)+1
            title = str(item.get("title") or url)[:180]
            date = str(item.get("page_age") or item.get("date") or "")[:60]
            source = {"ref":ref,"title":title,"url":url}
            if date: source["date"] = date
            sources.append(source)
            evidence.append(f"[{ref}] {title}\nURL: {url}\nData informada: {date or 'não informada'}\nTrechos: {excerpt}")
            if len(sources) == 5: break
        if len(sources) == 5: break
    return sources, "\n\n".join(evidence), datetime.now(timezone.utc).isoformat()
