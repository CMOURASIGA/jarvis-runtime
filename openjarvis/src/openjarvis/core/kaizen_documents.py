"""Bounded local extraction of user-selected documents; no OCR, network or execution."""
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import threading
import zipfile
from pathlib import PurePath
from xml.etree import ElementTree as ET

MAX_BYTES = 3 * 1024 * 1024
MAX_CHARS = 120000
MAX_PAGES = 40
MAX_XML = 6 * 1024 * 1024
FORMATS = (".pdf", ".docx", ".txt", ".md")
_PARSER_LOCK=threading.Lock()


def filename(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 180 or re.search(r"[/\\:\x00-\x1f]",value):
        raise ValueError("Nome de arquivo inválido.")
    if PurePath(value).suffix.lower() not in FORMATS:
        raise ValueError("Formato não suportado. Use PDF, DOCX, TXT ou MD.")
    return value


def decode(value):
    if not isinstance(value,str) or len(value)>4*((MAX_BYTES+2)//3):
        raise ValueError("Arquivo acima de 3 MiB.")
    try:
        raw=base64.b64decode(value,validate=True)
    except (ValueError,TypeError) as exc:
        raise ValueError("Arquivo inválido.") from exc
    if not 0<len(raw)<=MAX_BYTES:
        raise ValueError("Arquivo vazio ou acima de 3 MiB.")
    return raw


def extract(name,raw):
    ext=PurePath(filename(name)).suffix.lower()
    if not 0<len(raw)<=MAX_BYTES:
        raise ValueError("Arquivo vazio ou acima de 3 MiB.")
    units=[]
    warnings=[]
    if ext==".pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("PDF inválido.")
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            if len(pdf.pages)>MAX_PAGES:
                raise ValueError("PDF acima de 40 páginas.")
            total=0
            for number,page in enumerate(pdf.pages,1):
                text=(page.extract_text() or "").strip()
                page.close()
                total+=len(text)
                if total>MAX_CHARS:
                    raise ValueError("Texto acima do limite de 120 mil caracteres.")
                units.append((f"Página {number}",text))
                if not text:
                    warnings.append(f"Página {number} sem texto extraível. OCR não disponível.")
    elif ext==".docx":
        ns="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)>1000 or sum(i.file_size for i in infos)>32*1024*1024:
                raise ValueError("DOCX acima do limite de expansão.")
            matches=[i for i in infos if i.filename=="word/document.xml"]
            if len(matches)!=1 or matches[0].file_size>MAX_XML:
                raise ValueError("Estrutura DOCX inválida ou acima do limite.")
            if any(i.filename.lower().endswith("vbaproject.bin") for i in infos):
                raise ValueError("Documentos com macros não são aceitos.")
            xml=z.read(matches[0])
            # Require UTF-8 and reject declarations before XML processing; no external relationships read.
            text_xml=xml.decode("utf-8-sig")
            if re.search(r"<!\s*(DOCTYPE|ENTITY)",text_xml,re.I):
                raise ValueError("Declarações XML não permitidas.")
            tree=ET.fromstring(text_xml)
            body=tree.find(ns+"body")
            if tree.tag!=ns+"document" or body is None:
                raise ValueError("Documento Word inválido.")
            paragraphs=[]
            for p in body.iter(ns+"p"):
                content="".join(t.text or "" for t in p.iter(ns+"t")).strip()
                if content:
                    paragraphs.append(content)
            # Word pages depend on rendering; never invent pagination.
            units=[("Corpo do documento", "\n".join(paragraphs))]
            warnings.append("Word: texto do corpo, inclusive células de tabelas; sem paginação, imagens, cabeçalhos, rodapés ou comentários.")
    else:
        try:
            text=raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            if raw.startswith((b"\xff\xfe",b"\xfe\xff")):
                text=raw.decode("utf-16")
            else:
                raise ValueError("TXT/MD deve estar em UTF-8 ou UTF-16 com BOM.") from None
        if "\x00" in text or any(ord(c)<32 and c not in "\r\n\t" for c in text):
            raise ValueError("Arquivo contém dados binários ou controles não permitidos.")
        units=[("Texto integral",text.strip())]
    text_parts=[]
    spans=[]
    position=0
    for label,text in units:
        if not text:
            continue
        if text_parts:
            position+=2
        spans.append({"label":label,"start":position,"end":position+len(text)})
        text_parts.append(text)
        position+=len(text)
        if position>MAX_CHARS:
            raise ValueError("Texto acima do limite de 120 mil caracteres.")
    content="\n\n".join(text_parts)
    if not content.strip():
        raise ValueError("Nenhum texto extraível. PDFs digitalizados exigem OCR, ainda indisponível.")
    return {"filename":name,"format":ext[1:],"sha256":hashlib.sha256(raw).hexdigest(),
            "content":content,"units":spans,"warnings":warnings,"characters":len(content),"bytes":len(raw)}


def preview(name, encoded):
    name=filename(name)
    raw=decode(encoded)
    # Extraction runs in a separate bounded-duration process, with no temporary document files.
    if not _PARSER_LOCK.acquire(blocking=False):
        raise ValueError("Outra extração documental está em andamento. Tente novamente.")
    try:
        result=subprocess.run([sys.executable,"-m",__name__,name],input=raw,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,timeout=35,check=False)
    except subprocess.TimeoutExpired:
        raise ValueError("Extração interrompida por tempo limite.") from None
    finally:
        _PARSER_LOCK.release()
    if result.returncode or len(result.stdout)>1024*1024:
        raise ValueError("Não foi possível extrair o documento com segurança.")
    data=json.loads(result.stdout)
    if "error" in data:
        raise ValueError(data["error"])
    if data["sha256"]!=hashlib.sha256(raw).hexdigest():
        raise ValueError("Falha na integridade da extração.")
    data["digest"]=hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True).encode("utf-8")).hexdigest()
    return data


if __name__=="__main__":
    try:
        data=extract(sys.argv[1],sys.stdin.buffer.read(MAX_BYTES+1))
    except ImportError:
        data={"error":"Leitor PDF não instalado. Execute uv sync com o extra memory-pdf."}
    except ValueError as exc:
        data={"error":str(exc)}
    except Exception:
        data={"error":"Documento inválido, protegido por senha ou não suportado."}
    sys.stdout.buffer.write(json.dumps(data,ensure_ascii=False).encode("utf-8"))
