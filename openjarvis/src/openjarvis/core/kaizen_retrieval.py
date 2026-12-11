"""Local, query-dependent BM25 ranking over decrypted, authorized rows only.

No persistence, embeddings, network, model loading or corpus outside the
selected scope. Public callers must filter the corpus before ranking.
"""
import math
import re
import unicodedata
from collections import Counter

STOP=set("a o as os e de da do das dos em no na nos nas para por com um uma uns umas ao aos que qual quais como sobre me meu minha seus suas se foi ser sao esta estao esse essa isso ele ela eles elas muito mais pode poderia diga informe mostre explique".split())
WORD=re.compile(r"[^\W_]+")
K1=1.2
B=0.75


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD",text.casefold()) if not unicodedata.combining(c))


def tokens(text):
    return [w for w in WORD.findall(normalize(text)) if w not in STOP]


def windows(content,start,end):
    """Bounded overlapping windows, never across a provenance unit."""
    offset=start
    while offset<end:
        stop=min(offset+850,end)
        if stop<end:
            boundary=content.rfind(" ",max(offset+650,stop-100),stop)
            newline=content.rfind("\n",max(offset+650,stop-100),stop)
            boundary=max(boundary,newline)
            if boundary>offset:
                stop=boundary
        yield offset,content[offset:stop]
        if stop==end:
            break
        nxt=max(offset+1,stop-150)
        while nxt>offset+1 and not content[nxt-1].isspace() and not content[nxt].isspace():
            nxt-=1
        if nxt<=offset+1:
            nxt=max(offset+1,stop-150)
        while nxt<stop and content[nxt].isspace():
            nxt+=1
        offset=nxt


def rank(rows,query,limit=8):
    query_words=tokens(query)
    terms=set(query_words)
    if not terms:
        return []
    # Bound working memory: retain only query-term counts, not all token lists.
    df=Counter()
    candidates=[]
    fallback=[]
    count=0
    total_length=0
    phrase=" ".join(query_words)
    for row in rows:
        title_terms=terms.intersection(tokens(row["title"]))
        content=row["content"]
        doc=row.get("document")
        units=doc["units"] if doc else [{"start":0,"end":len(content),"label":""}]
        first=None
        found=False
        for unit in units:
            for offset,chunk in windows(content,unit["start"],unit["end"]):
                words=tokens(chunk)
                counts=Counter(w for w in words if w in terms)
                count+=1
                total_length+=len(words)
                df.update(counts.keys())
                hit={"id":row["id"],"title":row["title"],"classification":row["classification"],"source":row["source"],"excerpt":chunk,"offset":offset}
                if doc:
                    hit.update(locator=unit["label"],document=doc["filename"])
                    if doc.get("origin"):
                        hit["origin"]=doc["origin"]
                if first is None:
                    first=hit
                if counts:
                    found=True
                    exact=len(query_words)>1 and (" "+phrase+" ") in (" "+" ".join(words)+" ")
                    candidates.append((hit,counts,len(words),len(title_terms),exact))
        if not found and title_terms and first is not None:
            fallback.append({**first,"score":0.01*len(title_terms),"match":"title","matched_terms":sorted(title_terms)})
    avg=max(total_length/max(count,1),1)
    ranked=[]
    for hit,counts,length,title_overlap,exact in candidates:
        score=sum(math.log(1+(count-df[t]+0.5)/(df[t]+0.5))*tf*(K1+1)/(tf+K1*(1-B+B*length/avg)) for t,tf in sorted(counts.items()))
        coverage=len(counts)/len(terms)
        score=score*(1+coverage)+0.15*title_overlap+(0.8 if exact else 0)
        ranked.append({**hit,"score":round(score,6),"match":"content","matched_terms":sorted(counts)})
    ranked.sort(key=lambda h:(-h["score"],h["id"],h["offset"]))
    # Do not fill the limited result set with near-identical overlapping windows.
    selected=[]
    for hit in ranked:
        duplicate=any(h["id"]==hit["id"] and h.get("locator")==hit.get("locator") and
                      max(h["offset"],hit["offset"])<min(h["offset"]+len(h["excerpt"]),hit["offset"]+len(hit["excerpt"])) and
                      set(hit["matched_terms"])<=set(h["matched_terms"]) for h in selected)
        if not duplicate:
            selected.append(hit)
        if len(selected)>=limit:
            return selected
    fallback.sort(key=lambda h:(-h["score"],h["id"],h["offset"]))
    return (selected+fallback)[:limit]
