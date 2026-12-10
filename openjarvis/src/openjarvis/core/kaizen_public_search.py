"""Bounded keyless search and restricted official HTML retrieval."""
from datetime import datetime, timezone
from urllib.parse import urlsplit, urljoin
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

DIRECT_HOSTS = frozenset({"www.gov.br", "gov.br", "www.planalto.gov.br", "planalto.gov.br", "www.camara.leg.br", "www12.senado.leg.br", "www2.camara.leg.br", "legis.senado.gov.br"})
MAX_PAGE_BYTES = 2 * 1024 * 1024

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
        self.date_parts = []
        self.hidden = 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in {"script","style","noscript"}:
            self.hidden += 1
        if not self.hidden:
            self.date_parts.append(" ")
        if tag in {"script","style","nav","footer","header","aside","noscript","svg","form"}:
            self.skip.append(tag)
        if tag in {"meta","time"}:
            field = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if field in {"article:published_time","datepublished","dc.date.issued","dc.date.created","publication_date","dcterms.issued"} and field != "dc.date.created":
                self.date = date_key(a.get("content") or a.get("datetime") or "") or self.date
        if tag in {"p","div","li","h1","h2","h3","br","tr","section","article"} and not self.skip:
            self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in {"script","style","noscript"}:
            self.hidden = max(0,self.hidden-1)
        if not self.hidden:
            self.date_parts.append(" ")
        if self.skip and tag == self.skip[-1]:
            self.skip.pop()
        elif not self.skip and tag in {"p","div","li","h1","h2","h3","tr","section","article"}:
            self.parts.append("\n")
    def handle_data(self, data):
        if not self.hidden:
            self.date_parts.append(data)
        if not self.skip:
            self.parts.append(data)

def decode_html(raw, encoding):
    declared = re.search(br"charset\s*=\s*['\"]?([a-zA-Z0-9._-]+)", raw[:8192], re.I)
    if declared:
        encoding = declared.group(1).decode("ascii")
    try:
        return raw.decode(encoding or "utf-8", errors="strict")
    except (UnicodeError, LookupError):
        try:
            return raw.decode("utf-8")
        except UnicodeError:
            return raw.decode("cp1252", errors="replace")

def get_official_html(url, transport=None):
    if not direct_url(url):
        return ""
    try:
        with httpx.Client(timeout=8, follow_redirects=False, trust_env=False, transport=transport) as client:
            for _ in range(3):
                with client.stream("GET", url, headers={"Accept":"text/html","User-Agent":"Kaizen/1.0"}) as response:
                    if response.status_code in (301,302,303,307,308):
                        target = urljoin(url,response.headers.get("location",""))
                        # Only canonical redirects within the same official domain.
                        host = urlsplit(url).hostname or ""
                        target_host = urlsplit(target).hostname or ""
                        if (not direct_url(target) or
                            host.removeprefix("www.") != target_host.removeprefix("www.") or
                            target == url):
                            return ""
                        url = target
                        continue
                    if response.status_code != 200 or "text/html" not in response.headers.get("content-type","").lower():
                        return ""
                    chunks, size = [], 0
                    for chunk in response.iter_bytes():
                        remaining = MAX_PAGE_BYTES-size
                        if remaining <= 0:
                            break
                        chunks.append(chunk[:remaining])
                        size += min(len(chunk),remaining)
                        if size >= MAX_PAGE_BYTES:
                            break
                    return decode_html(b"".join(chunks), response.encoding)
        return ""
    except (httpx.HTTPError, ValueError, LookupError, UnicodeError):
        return ""

def read_official(url, prompt, transport=None):
    try:
        html = get_official_html(url, transport=transport)
        if not html:
            return "", ""
        parser = OfficialHTML()
        parser.feed(html)
        lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
        lines = [line for line in lines if len(line) >= 45 or re.search(r"LEI COMPLEMENTAR|EMENTA|Publicado em",line,re.I)]
        if not lines:
            return "", ""
        terms = set(re.findall(r"\w{4,}", prompt.lower())) - {"quais","sobre","para","mais","pesquise","brasileira","informe","links","oficiais","considerando","anterior"}
        ranked = sorted(enumerate(lines), key=lambda pair: (-sum(t in pair[1].lower() for t in terms), pair[0]))
        is_law = bool(re.search(r"/lcp/lcp\d+[^/]*\.htm$|/leicomplementar-\d+-",urlsplit(url).path,re.I))
        if not is_law:
            match = re.search(r"Publicado\s+em\s*:?\s*(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})", " ".join(parser.date_parts), re.I)
            if match:
                parser.date = date_key(f"{match[3]}-{int(match[2]):02d}-{int(match[1]):02d}") or parser.date
        if is_law:
            heading = next((i for i,line in enumerate(lines) if re.search(r"LEI\s+COMPLEMENTAR\s+N[º°O.�]?\s*\d+",line,re.I)),None)
            if heading is None:
                return "", ""
            head = "\n".join(lines[heading:heading+12])[:2300]
            tail = "\n".join(line for _,line in sorted(ranked[:8]))[:1200]
            text = head+"\n"+tail
        else:
            chosen = sorted(ranked[:12])
            text = "\n".join(line for _,line in chosen)[:3500]
        return (text, parser.date) if len(text) >= 150 else ("","")
    except (httpx.HTTPError, ValueError, LookupError, UnicodeError):
        return "", ""

# Public primary-source entry points; no cached legal assertions.
REFORM_LAWS = (
    ("Lei Complementar 214", ("https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214compilado.htm", "https://www2.camara.leg.br/legin/fed/leicom/2025/leicomplementar-214-16-janeiro-2025-796905-norma-pl.html")),
    ("Lei Complementar 227", ("https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp227.htm", "https://www2.camara.leg.br/legin/fed/leicom/2026/leicomplementar-227-13-janeiro-2026-798657-norma-pl.html")),
)
SIMPLES_GUIDANCE = "https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/setembro/simples-nacional-2027-entenda-os-novos-prazos-e-faca-sua-escolha-com-consciencia-e-tranquilidade"
RECEITA_NEWS = "https://www.gov.br/receitafederal/pt-br/assuntos/noticias/"

class NewsLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.href = None
        self.parts = []
        self.links = []
    def handle_starttag(self,tag,attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.parts = []
    def handle_data(self,data):
        if self.href:
            self.parts.append(data)
    def handle_endtag(self,tag):
        if tag == "a" and self.href:
            self.links.append((self.href," ".join(" ".join(self.parts).split())))
            self.href = None

def tax_reform(prompt):
    return bool(re.search(r"reforma tribut[aá]ria|ibs\b|cbs\b",prompt,re.I))

def primary_candidates(prompt, transport=None):
    result = []
    if tax_reform(prompt) and re.search(r"leis? complementares?|legisla[cç][aã]o|simples nacional",prompt,re.I):
        for title,urls in REFORM_LAWS:
            number = title.rsplit(" ",1)[-1]
            for url in urls:
                text,_ = read_official(url,prompt,transport=transport)
                if text and re.search(r"LEI\s+COMPLEMENTAR\s+N[º°O.�]?\s*"+number+r"\b",text,re.I):
                    result.append(({"title":title,"url":url,"date":"","access":"official_html","date_origin":""},text))
                    break
        if re.search(r"simples nacional",prompt,re.I):
            text,published = read_official(SIMPLES_GUIDANCE,prompt,transport=transport)
            if text:
                result.append(({"title":"Receita Federal: opções do Simples Nacional para 2027","url":SIMPLES_GUIDANCE,"date":published,"access":"official_html","date_origin":"publication" if published else ""},text))
        return result
    if official_topic(prompt) and current_query(prompt) and re.search(r"receita federal|reforma tribut[aá]ria",prompt,re.I):
        parser = NewsLinks()
        parser.feed(get_official_html(RECEITA_NEWS,transport=transport))
        seen = set()
        for href,title in parser.links:
            url = urljoin(RECEITA_NEWS,href).split("?")[0].split("#")[0]
            if not direct_url(url) or url in seen or not re.search(r"/receitafederal/pt-br/assuntos/noticias/\d{4}/[^/]+/[^/]+/?$",urlsplit(url).path):
                continue
            if not re.search(r"reforma tribut[aá]ri|\b(?:ipi|ibs|cbs|pnct)\b|zona franca|nota fiscal de servi[cç]o",title+" "+url,re.I):
                continue
            seen.add(url)
            text,published=read_official(url,prompt,transport=transport)
            if text:
                result.append(({"title":title[:180] or url,"url":url,"date":published,"access":"official_html","date_origin":"publication" if published else ""},text))
            if len(seen)>=3:
                break
    return result

def search(prompt, transport=None, page_transport=None):
    restricted = official_topic(prompt)
    legal = bool(re.search(r"\b(leis? complementares?|leis? complementar|plp|legisla[cç][aã]o|decreto[s]?)\b", prompt, re.I))
    current = current_query(prompt)
    query = prompt[:1000] + (" site:planalto.gov.br" if restricted and legal else " site:gov.br" if restricted else "")
    primary = primary_candidates(prompt, transport=page_transport) if (transport is None or page_transport is not None) else []
    try:
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False, transport=transport) as client:
            response = client.get(SEARCH_URL, params={"query":query,"count":10},
                headers={"Accept":"application/json","User-Agent":"Kaizen/1.0"})
            response.raise_for_status()
            results = response.json().get("results") or {}
    except (httpx.HTTPError, ValueError, AttributeError):
        if not primary:
            raise
        results = {}

    candidates, seen = [], {source["url"].rstrip("/") for source,_ in primary}
    for section in ("web","news"):
        for item in (results.get(section) or [])[:20]:
            if not isinstance(item,dict):
                continue
            url = item.get("url","")
            if not isinstance(url,str) or not safe_url(url) or url.rstrip("/") in seen or (restricted and not official(url)):
                continue
            snippets = item.get("snippets") or []
            if not isinstance(snippets,list):
                snippets = []
            excerpt = (" ".join(str(x) for x in snippets) or str(item.get("description") or "")).strip()[:1800]
            if not excerpt:
                continue
            seen.add(url.rstrip("/"))
            title = str(item.get("title") or url)[:180]
            date = date_key(item.get("page_age") or item.get("date") or "")
            path = urlsplit(url).path.lower().rstrip("/")
            generic = bool(re.search(r"/(ultimas-noticias|noticias|tributacao|pt-br|reforma-tributaria)$",path)) or "últimas notícias" in title.lower()
            direct_law = bool(re.search(r"/(?:lcp|lei|decreto)[^/]*[0-9][^/]*\.htm",path))
            score = (not generic, date if current else "", direct_law if legal else False, bool(date))
            candidates.append((score,{"title":title,"url":url,"date":date,"access":"indexed","date_origin":"index" if date else ""},excerpt))
    candidates.sort(key=lambda x:x[0], reverse=True)
    selected = candidates[:max(0,5-len(primary))]
    enriched = [((True,source["date"],True,True),source,excerpt) for source,excerpt in primary]
    fetched = len(primary)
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
        enriched.sort(key=lambda x:(x[1]["date_origin"]=="publication",x[0][0],x[1]["date"]),reverse=True)
    sources,evidence = [],[]
    for _,source,excerpt in enriched:
        ref = len(sources)+1
        source["ref"] = ref
        sources.append(source)
        date_label = "Data de publicação declarada na página" if source["date_origin"]=="publication" else "Data informada pelo índice (não confirmada)"
        kind = "Trechos extraídos da página oficial" if source["access"]=="official_html" else "Trechos indexados"
        evidence.append(f"[{ref}] {source['title']}\nURL: {source['url']}\n{date_label}: {source['date'] or 'não informada'}\n{kind}: {excerpt}")
    return sources, "\n\n".join(evidence), datetime.now(timezone.utc).isoformat()
