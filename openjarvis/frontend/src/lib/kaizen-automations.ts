export async function automationCall<T>(action:string,body:object):Promise<T>{
 if(!['http://localhost:5173','http://127.0.0.1:5173','http://localhost:8000','http://127.0.0.1:8000'].includes(window.location.origin))throw Error('Disponível somente no ambiente local.');
 const r=await fetch('/v1/kaizen/automations/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Kaizen-Local':'vault-v1'},body:JSON.stringify(body),cache:'no-store',redirect:'error',credentials:'same-origin'});
 const data=await r.json();if(!r.ok)throw Error(data.detail||'Operação indisponível.');return data as T;
}
