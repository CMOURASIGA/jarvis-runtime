"""Bounded keyless search and restricted official HTML retrieval."""
from datetime import datetime, timezone
from urllib.parse import urlsplit
import re
from html.parser import HTMLParser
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

DIRECT_HOSTS = frozenset({"www.gov.br", "gov.br", "www.planalto.gov.br", "planalto.gov.br", "www.camara.leg.br", "www12.senado.leg.br"})
MAX_PAGE_BYTES = 1024 * 1024

def date_key(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z","+00:00")).date().isoformat()
    except (ValueError, TypeError):
        return ""

def current_query(prompt):
    return bool(re.search(r"\b(recent\w*|atualizad\w*|hoje|not[ií]cias|[uú]ltim\w*|vigent\w*)\b", prompt, re.I))

def direct_url(url):
    if not safe_url(url):
        return False
    p = urlsplit(url)
    try:
        return p.hostname in DIRECT_HOSTS and p.port in (None,443) and not p.query and not p.fragment
    except ValueError:
        return False

class OfficialHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = []
        self.parts = []
        self.date = ""
    def handle_starttag(self, tag, attrs):
        if tag in {"script","style","nav","footer","header","aside","noscript","svg","form"}:
            self.skip.append(tag)
        if tag == "meta":
            a = dict(attrs)
            if (a.get("property") or a.get("name") or "").lower() in {"article:published_time","datepublished","dc.date.issued","publication_date","dcterms.issued"}:
                self.date = date_key(a.get("content","")) or self.date
        if tag in {"p","div","li","h1","h2","h3","br","tr","section","article"} and not self.skip:
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if self.skip and tag == self.skip[-1]:
            self.skip.pop()
        elif not self.skip and tag in {"p","div","li","h1","h2","h3","tr","section","article"}:
            self.parts.append("\n")
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

def read_official(url, prompt, transport=None):
    # Fixed host allowlist; no redirects, credentials, proxies, or arbitrary URL retrieval.
    if not direct_url(url):
        return "", ""
    try:
        with httpx.Client(timeout=8, follow_redirects=False, trust_env=False, transport=transport) as client:
            with client.stream("GET", url, headers={"Accept":"text/html","User-Agent":"Kaizen/1.0"}) as response:
                if response.status_code != 200 or "text/html" not in response.headers.get("content-type","").lower():
                    return "", ""
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_PAGE_BYTES:
                        return "", ""
                    chunks.append(chunk)
                raw = b"".join(chunks)
                parser = OfficialHTML()
                parser.feed(raw.decode(response.encoding or "utf-8", errors="replace"))
        lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
        lines = [line for line in lines if len(line) >= 45]
        if not lines:
            return "", ""
        terms = set(re.findall(r"\w{4,}", prompt.lower())) - {"quais","sobre","para","mais","pesquise","brasileira","informe","links","oficiais","considerando","anterior"}
        ranked = sorted(enumerate(lines), key=lambda pair: (-sum(t in pair[1].lower() for t in terms), pair[0]))
        chosen = sorted(ranked[:12])
        text = "\n".join(line for _,line in chosen)[:3500]
        return (text, parser.date) if len(text) >= 150 else ("","")
    except (httpx.HTTPError, ValueError, LookupError, UnicodeError):
        return "", ""

def search(prompt, transport=None, page_transport=None):
    restricted = official_topic(prompt)
    legal = bool(re.search(r"\b(leis? complementares?|leis? complementar|plp|legisla[cç][aã]o|decreto[s]?)\b", prompt, re.I))
    current = current_query(prompt)
    query = prompt[:1000] + (" site:planalto.gov.br" if restricted and legal else " site:gov.br" if restricted else "")
    with httpx.Client(timeout=25, follow_redirects=False, trust_env=False, transport=transport) as client:
        response = client.get(SEARCH_URL, params={"query":query,"count":10},
            headers={"Accept":"application/json","User-Agent":"Kaizen/1.0"})
        response.raise_for_status()
        results = response.json().get("results") or {}
    candidates, seen = [], set()
    for section in ("web","news"):
        for item in (results.get(section) or [])[:20]:
            if not isinstance(item,dict):
                continue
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
            title = str(item.get("title") or url)[:180]
            date = date_key(item.get("page_age") or item.get("date") or "")
            path = urlsplit(url).path.lower().rstrip("/")
            generic = bool(re.search(r"/(ultimas-noticias|noticias|tributacao|pt-br|reforma-tributaria)$",path)) or "últimas notícias" in title.lower()
            direct_law = bool(re.search(r"/(?:lcp|lei|decreto)[^/]*[0-9][^/]*\.htm",path))
            score = (not generic, date if current else "", direct_law if legal else False, bool(date))
            candidates.append((score,{"title":title,"url":url,"date":date,"access":"indexed","date_origin":"index" if date else ""},excerpt))
    candidates.sort(key=lambda x:x[0], reverse=True)
    selected = candidates[:5]
    enriched = []
    fetched = 0
    for score,source,excerpt in selected:
        if restricted and fetched < 3 and direct_url(source["url"]) and (transport is None or page_transport is not None):
            fetched += 1
            text,published = read_official(source["url"],prompt,transport=page_transport)
            if text:
                excerpt = text
                source["access"] = "official_html"
                if published:
                    source["date"] = published
                    source["date_origin"] = "publication"
        enriched.append((score,source,excerpt))
    if current:
        enriched.sort(key=lambda x:(x[0][0],x[1]["date"]),reverse=True)
    sources,evidence = [],[]
    for _,source,excerpt in enriched:
        ref = len(sources)+1
        source["ref"] = ref
        sources.append(source)
        date_label = "Data de publicação declarada na página" if source["date_origin"]=="publication" else "Data informada pelo índice (não confirmada)"
        kind = "Trechos extraídos da página oficial" if source["access"]=="official_html" else "Trechos indexados"
        evidence.append(f"[{ref}] {source['title']}\nURL: {source['url']}\n{date_label}: {source['date'] or 'não informada'}\n{kind}: {excerpt}")
    return sources, "\n\n".join(evidence), datetime.now(timezone.utc).isoformat()
