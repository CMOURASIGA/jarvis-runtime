"""Local desktop Google Drive read-only pilot. No sync, no AI, no writes to Drive."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlsplit, parse_qs

import httpx
from openjarvis.core import kaizen_memory as memory, kaizen_vault as vault, kaizen_documents as docs
from openjarvis.memory.store import _cross_process_lock

SCOPE="https://www.googleapis.com/auth/drive.readonly"
TOKEN="https://oauth2.googleapis.com/token"
API="https://www.googleapis.com/drive/v3"
AUTH="https://accounts.google.com/o/oauth2/v2/auth"
REVOKE="https://oauth2.googleapis.com/revoke"
_LOCK=threading.RLock()
_PENDING=None
_PREVIEW=None
_LAST="Nenhuma autorização em andamento."
FOLDER="application/vnd.google-apps.folder"
FORMATS={"application/pdf":".pdf","application/vnd.openxmlformats-officedocument.wordprocessingml.document":".docx","text/plain":".txt","text/markdown":".md","application/vnd.google-apps.document":".docx"}


class DriveError(Exception):
    def __init__(self,status,message):
        super().__init__(message)
        self.status=status


def _path():
    if not memory.available():
        raise DriveError(403,"Integração restrita ao Windows local.")
    return vault.path().parent/"drive-accounts.dpapi"


def _accounts():
    path=_path()
    with _cross_process_lock(path.with_suffix(".lock")):
        return memory._load(path)


def _store(rows):
    path=_path()
    with _cross_process_lock(path.with_suffix(".lock")):
        memory._save(path,rows)


def _client():
    return httpx.Client(timeout=20,follow_redirects=False,trust_env=False)


def _json(client,method,url,**kwargs):
    try:
        response=client.request(method,url,**kwargs)
        if response.status_code!=200:
            raise DriveError(401 if response.status_code in (400,401) and url==TOKEN else 502,"Google recusou a operação. Verifique permissões, conta e validade da autorização.")
        return response.json()
    except (httpx.HTTPError,ValueError):
        raise DriveError(502,"Comunicação com Google indisponível.") from None


def _token(client,credentials,**fields):
    data=_json(client,"POST",TOKEN,data={"client_id":credentials["client_id"],"client_secret":credentials["client_secret"],**fields})
    granted=data.get("scope")
    if (granted is not None and set(granted.split())!={SCOPE}) or (granted is None and fields.get("grant_type")!="refresh_token") or not isinstance(data.get("access_token"),str):
        raise DriveError(403,"Google não confirmou exclusivamente o escopo de leitura do Drive.")
    return data


def _identity(client,access):
    row=_json(client,"GET",API+"/about",headers={"Authorization":"Bearer "+access},params={"fields":"user(emailAddress,permissionId)"})["user"]
    if not row.get("permissionId") or not row.get("emailAddress"):
        raise DriveError(502,"Identidade Google não confirmada.")
    return row


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}",value):
        raise ValueError("Identificador inválido.")
    return value


def _finish(pending,code):
    global _LAST
    with _LOCK:
        with _client() as client:
            token=_token(client,pending,code=code,code_verifier=pending["verifier"],redirect_uri=pending["redirect"],grant_type="authorization_code")
            if not token.get("refresh_token"):
                raise DriveError(401,"Google não emitiu autorização persistente. Repita o consentimento.")
            user=_identity(client,token["access_token"])
            rows=_accounts()
            key=hashlib.sha256(user["permissionId"].encode()).hexdigest()[:32]
            row={"id":key,"email":user["emailAddress"],"permission_id":user["permissionId"],"client_id":pending["client_id"],"client_secret":pending["client_secret"],"refresh_token":token["refresh_token"]}
            rows=[r for r in rows if r["id"]!=key]
            if len(rows)>=5:
                raise DriveError(409,"Limite de cinco contas atingido.")
            rows.append(row)
            _store(rows)
            _LAST="Conta autorizada e protegida pelo Windows."


def start(body):
    global _PENDING,_LAST
    if set(body)!={"client_id","client_secret","confirmed"} or body["confirmed"] is not True:
        raise ValueError("Confirme o acesso de leitura.")
    cid,secret=body["client_id"],body["client_secret"]
    if not isinstance(cid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}\.apps\.googleusercontent\.com",cid) or not isinstance(secret,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,256}",secret):
        raise ValueError("Credencial de aplicativo desktop inválida.")
    with _LOCK:
        if _PENDING is not None:
            raise DriveError(409,"Já existe autorização em andamento.")
        state=secrets.token_urlsafe(32)
        verifier=secrets.token_urlsafe(64)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        pending={"client_id":cid,"client_secret":secret,"state":state,"verifier":verifier,"expires":time.monotonic()+180,"done":False}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def setup(self):
                super().setup()
                self.connection.settimeout(5)
            def do_GET(self):
                global _LAST
                url=urlsplit(self.path)
                query=parse_qs(url.query)
                valid=url.path=="/callback" and self.headers.get("Host")==f"127.0.0.1:{server.server_port}" and hmac.compare_digest(query.get("state",[""])[0],state) and time.monotonic()<pending["expires"] and not pending["done"]
                if not valid:
                    self.send_error(400,"Retorno invalido")
                    return
                pending["done"]=True
                try:
                    if query.get("error") or not query.get("code"):
                        raise DriveError(403,"Autorização cancelada ou recusada.")
                    _finish(pending,query["code"][0])
                    message="Autorizacao concluida. Volte ao Kaizen e atualize as contas."
                except Exception:
                    _LAST="Autorização não concluída. Revise o tipo de cliente, a conta de teste e as permissões."
                    message="Autorizacao nao concluida. Volte ao Kaizen."
                self.send_response(200)
                self.send_header("Content-Type","text/plain; charset=utf-8")
                self.send_header("Cache-Control","no-store")
                self.send_header("Referrer-Policy","no-referrer")
                self.end_headers()
                self.wfile.write(message.encode())
        server=HTTPServer(("127.0.0.1",0),Handler)
        server.timeout=1
        pending["redirect"]=f"http://127.0.0.1:{server.server_port}/callback"
        _PENDING=pending
        _LAST="Aguardando autorização no Google (até 3 minutos)."
        def listen():
            global _PENDING,_LAST
            try:
                while time.monotonic()<pending["expires"] and not pending["done"]:
                    server.handle_request()
            finally:
                server.server_close()
                with _LOCK:
                    if _PENDING is pending:
                        _PENDING=None
                        if not pending["done"]:
                            _LAST="Janela de autorização expirada."
        threading.Thread(target=listen,daemon=True).start()
        return {"url":AUTH+"?"+urlencode({"client_id":cid,"redirect_uri":pending["redirect"],"response_type":"code","scope":SCOPE,"state":state,"code_challenge":challenge,"code_challenge_method":"S256","access_type":"offline","prompt":"consent select_account"}),"expires_in":180}


def _refresh(client,row):
    data=_token(client,row,refresh_token=row["refresh_token"],grant_type="refresh_token")
    user=_identity(client,data["access_token"])
    if user["permissionId"]!=row["permission_id"]:
        raise DriveError(403,"Identidade da conta divergente.")
    return {"Authorization":"Bearer "+data["access_token"]}


def _escape(value):
    return value.replace("\\","\\\\").replace("'","\\'")


def _metadata(client,headers,file_id):
    return _json(client,"GET",API+"/files/"+file_id,headers=headers,params={"fields":"id,name,mimeType,size,trashed,capabilities(canDownload),modifiedTime,version"})


def _download(client,headers,file_id):
    meta=_metadata(client,headers,file_id)
    if meta.get("id")!=file_id or not meta.get("version"):
        raise DriveError(409,"Identidade ou versão do arquivo não confirmada.")
    mime=meta.get("mimeType")
    if meta.get("trashed") or mime not in FORMATS or meta.get("capabilities",{}).get("canDownload") is not True:
        raise DriveError(400,"Arquivo não suportado ou download não permitido.")
    if int(meta.get("size") or 0)>docs.MAX_BYTES:
        raise DriveError(400,"Arquivo acima do limite local de 3 MiB.")
    native=mime=="application/vnd.google-apps.document"
    name=meta["name"]
    if native or not name.lower().endswith(FORMATS[mime]):
        name+=FORMATS[mime]
    name=docs.filename(name)
    url=API+"/files/"+file_id+("/export" if native else "")
    params={"mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"} if native else {"alt":"media"}
    try:
        with client.stream("GET",url,headers=headers,params=params) as response:
            if response.status_code!=200:
                raise DriveError(502,"Google não disponibilizou o conteúdo selecionado.")
            raw=bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw)>docs.MAX_BYTES:
                    raise DriveError(400,"Documento acima de 3 MiB.")
    except httpx.HTTPError:
        raise DriveError(502,"Falha na leitura do arquivo Google.") from None
    return name,base64.b64encode(raw).decode(),meta


def execute(action,body):
    global _PREVIEW
    _path()
    with _LOCK:
        if action=="accounts" and body=={}:
            return {"accounts":[{"id":r["id"],"email":r["email"]} for r in _accounts()],"pending":_PENDING is not None,"message":_LAST}
        if action=="start":
            return start(body)
        if action=="cancel-preview" and body=={}:
            _PREVIEW=None
            return {"cleared":True}
        rows=_accounts()
        row=next((r for r in rows if r["id"]==body.get("account")),None)
        if row is None:
            raise DriveError(404,"Conta não autorizada.")
        with _client() as client:
            if action=="disconnect":
                if set(body)!={"account","confirmed"} or body["confirmed"] is not True:
                    raise ValueError("Confirme a revogação.")
                result=client.post(REVOKE,data={"token":row["refresh_token"]})
                if result.status_code!=200:
                    raise DriveError(502,"Revogação não confirmada. Credencial local preservada; revogue também em myaccount.google.com/connections.")
                _PREVIEW=None
                _store([r for r in rows if r["id"]!=row["id"]])
                return {"revoked":True}
            if action=="forget":
                if set(body)!={"account","confirmed"} or body["confirmed"] is not True:
                    raise ValueError("Confirme a remoção local.")
                _store([r for r in rows if r["id"]!=row["id"]])
                return {"removed":True,"revoked":False}
            headers=_refresh(client,row)
            if action=="files":
                if set(body)!={"account","folder","query","page_token"}:
                    raise ValueError("Consulta inválida.")
                folder=_id(body["folder"])
                query,page=body["query"],body["page_token"]
                if not isinstance(query,str) or len(query)>100 or not isinstance(page,str) or len(page)>2048:
                    raise ValueError("Consulta inválida.")
                q="trashed = false and '"+folder+"' in parents"
                if query.strip():
                    q+=" and name contains '"+_escape(query.strip())+"'"
                params={"q":q,"pageSize":50,"fields":"nextPageToken,files(id,name,mimeType,size,modifiedTime,capabilities(canDownload))","orderBy":"folder,name"}
                if page: params["pageToken"]=page
                data=_json(client,"GET",API+"/files",headers=headers,params=params)
                return {"files":[{**r,"supported":r.get("mimeType") in FORMATS and r.get("capabilities",{}).get("canDownload") is True} for r in data.get("files",[])],"next":data.get("nextPageToken","")}
            if action not in ("preview","import"):
                raise ValueError("Operação inválida.")
            required={"account","file","scope"} | ({"digest","confirmed"} if action=="import" else set())
            if set(body)!=required or body["scope"] not in memory.SCOPES:
                raise ValueError("Solicitação inválida.")
            if action=="import" and (body["confirmed"] is not True or not isinstance(body["digest"],str)):
                raise ValueError("Confirme a importação privada.")
            file_id=_id(body["file"])
            if action=="preview":
                _PREVIEW=None
                name,encoded,meta=_download(client,headers,file_id)
                provenance={"provider":"google_drive","account":row["email"],"file_id":meta["id"],"modified_time":meta.get("modifiedTime",""),"version":meta.get("version","")}
                preview=memory.execute(body["scope"],"document-preview",{"filename":name,"data":encoded},provenance=provenance)
                _PREVIEW={"account":row["id"],"file":file_id,"scope":body["scope"],"digest":preview["digest"],"name":name,"encoded":encoded,"meta":meta,"origin":provenance,"expires":time.monotonic()+300}
                nonce=secrets.token_hex(16)
                _PREVIEW["nonce"]=nonce
                def expire():
                    global _PREVIEW
                    with _LOCK:
                        if _PREVIEW and _PREVIEW.get("nonce")==nonce:
                            _PREVIEW=None
                timer=threading.Timer(300,expire)
                timer.daemon=True
                timer.start()
                return preview
            pending=_PREVIEW
            _PREVIEW=None
            if not pending or time.monotonic()>pending["expires"] or any(pending[k]!=body[k] for k in ("account","file","scope")) or not hmac.compare_digest(pending["digest"],body["digest"]):
                raise DriveError(409,"Revisão ausente, expirada ou divergente. Revise novamente.")
            current=_metadata(client,headers,file_id)
            if current!=pending["meta"] or not current.get("version"):
                raise DriveError(409,"Arquivo alterado ou versão não confirmada. Revise novamente.")
            return memory.execute(body["scope"],"document-import",{"filename":pending["name"],"data":pending["encoded"],"digest":pending["digest"],"confirmed":True,"classification":"private"},provenance=pending["origin"])
