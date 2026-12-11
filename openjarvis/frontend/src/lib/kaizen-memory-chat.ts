export type Scope='personal'|'professional'|'specialized';
export const scopes=[{id:'personal',label:'Pessoal'},{id:'professional',label:'Profissional'},{id:'specialized',label:'Especializado'}] as const;
export type MemoryDraft={scope:Scope;mode:'lookup'|'save'|'public'|'local';text:string;learningKind?:'correction'|'preference'|'lesson'|'knowledge';learningTitle?:string};
export type Hit={id:string;title:string;classification:'private'|'public';source:string;excerpt:string;offset:number;score:number;revision?:number;locator?:string;document?:string;match?:'content'|'title';matched_terms?:string[]};
export type Preview={query:string;context:string;hits:Hit[];digest:string};
export function memoryCommand(input:string):MemoryDraft|null{
 const text=input.trim();
 const normalized=text.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 if(!/^(?:kaizen[,\s]+)?(?:guarde|memorize|salve|registre|consulte|busque|pesquise)\b/.test(normalized)||!/\bmemoria\b/.test(normalized))return null;
 const scope= /\bprofissional\b/.test(normalized)?'professional':/\bespecializad[ao]\b/.test(normalized)?'specialized':'personal';
 const save=/^(?:kaizen[,\s]+)?(?:guarde|memorize|salve|registre)\b/.test(normalized);
 const colon=text.indexOf(':');
 const rest=colon>=0?text.slice(colon+1).trim():'';
 return {scope,mode:save?'save':'lookup',text:rest};
}
const origins=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:8000','http://127.0.0.1:8000'];
export async function knowledgeCall<T>(scope:Scope,action:string,body:object,signal?:AbortSignal):Promise<T>{
 if(!origins.includes(window.location.origin))throw Error('Memória disponível somente no ambiente local.');
 const r=await fetch('/v1/kaizen/knowledge/'+scope+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Kaizen-Local':'vault-v1'},body:JSON.stringify(body),credentials:'same-origin',cache:'no-store',redirect:'error',signal});
 const data=await r.json();
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Operação indisponível.');
 return data as T;
}

/** Conservative, local-only hints. Never writes or sends anything. */
export function learningHint(input:string):MemoryDraft|null{
 const value=input.trim();
 if(value.length<12||value.length>500||/[\r\n]/.test(value))return null;
 const normalized=value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 if(/\b(?:senha|token|segredo|cpf|password|api[_ -]?key|credencial)\b|https?:\/\/|\S+@\S+/.test(normalized))return null;
 const match=normalized.match(/^(?:(?:kaizen)[, ]+)?(eu prefiro|minha preferencia e|corrigindo|correcao|licao aprendida)\s*[:,-]?\s+\S/);
 if(!match)return null;
 const kind=match[1].includes('pref')?'preference':match[1]==='licao aprendida'?'lesson':'correction';
 return {scope:'personal',mode:'save',text:value,learningKind:kind,learningTitle:kind==='preference'?'Preferência identificada':kind==='lesson'?'Lição aprendida':'Correção identificada'};
}
