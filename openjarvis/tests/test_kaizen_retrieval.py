from openjarvis.core.kaizen_retrieval import rank,windows

def row(key,title,content,units=None):
    r={"id":key,"title":title,"content":content,"classification":"private","source":"synthetic"}
    if units is not None:
        r["document"]={"filename":title,"units":units}
    return r

def test_body_before_title_and_no_fake_page():
    pages=["Introdução sem resposta.", "Critérios de encerramento: aceite formal e lições aprendidas."]
    content="\n\n".join(pages)
    units=[{"start":0,"end":len(pages[0]),"label":"Página 1"},{"start":len(pages[0])+2,"end":len(content),"label":"Página 2"}]
    hits=rank([row("a","Critérios de encerramento",content,units),row("b","Encerramento","Texto genérico.")],"critérios de encerramento")
    assert hits[0]["locator"]=="Página 2" and hits[0]["match"]=="content"
    assert all(h.get("locator")!="Página 1" for h in hits)
    assert hits[-1]["match"]=="title"

def test_rare_terms_and_coverage():
    rows=[row("a","Genérico","projeto projeto projeto projeto"),row("b","Especializado","projeto com verificação azimutal"),row("c","Outros","projeto de vendas")]
    assert rank(rows,"projeto azimutal")[0]["id"]=="b"
    assert rank(rows,"qual é o meu projeto?") # stop words do not disable meaningful term
    assert not rank(rows,"qual é o meu? impossível")
    assert not rank(rows,"qual é o meu?") # 'é' normalized to e

def test_offsets_and_no_cross_page():
    content=("texto comum "*150)+"MARCADOR_AZIMUTAL "+("outro texto "*160)
    hits=rank([row("a","Relatório",content)],"MARCADOR AZIMUTAL")
    assert hits and len(hits)<=8
    assert all(h["excerpt"]==content[h["offset"]:h["offset"]+len(h["excerpt"])] for h in hits)
    assert all(len(h["excerpt"])<=850 for h in hits)
    assert any("MARCADOR_AZIMUTAL" in h["excerpt"] for h in hits)
    assert len(hits)==1 or not (hits[0]["offset"]<hits[1]["offset"]+len(hits[1]["excerpt"]) and hits[1]["offset"]<hits[0]["offset"]+len(hits[0]["excerpt"]))

def test_deterministic_result_and_no_match():
    rows=[row("b","B","Termo exato"),row("a","A","Termo exato")]
    assert rank(rows,"TERMO")==rank(list(reversed(rows)),"termo")
    assert rank(rows,"inexistente")==[]
