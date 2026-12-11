import {useEffect,useState,useRef} from 'react';
import {KaizenDocumentImport} from '../components/KaizenDocumentImport';
const contexts=[{id:'personal',title:'Pessoal',description:'Preferências, rotinas e objetivos'},{id:'professional',title:'Profissional',description:'Empresas, projetos e processos'},{id:'specialized',title:'Especializado',description:'Referências, métodos e conhecimento técnico'}] as const;
type Scope=typeof contexts[number]['id'];
type Fields={title:string;content:string;classification:'private'|'public';source:string};
type Entry=Fields&{id:string;scope:Scope;revision:number;updated_at:string;document?:{filename:string;format:string;characters:number;units:{label:string;start:number;end:number}[];warnings:string[];sha256:string;origin?:{provider:string;account:string;file_id:string}}};
type Hit={id:string;title:string;classification:string;source:string;excerpt:string;offset:number;score:number;locator?:string;match?:string;matched_terms?:string[]};
const blank:Fields={title:'',content:'',classification:'private',source:''};
const origins=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:8000','http://127.0.0.1:8000'];
async function call<T>(scope:Scope,action:string,body:object):Promise<T>{
 if(!origins.includes(window.location.origin))throw Error('Disponível apenas no ambiente local Windows.');
 const r=await fetch('/v1/kaizen/knowledge/'+scope+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Kaizen-Local':'vault-v1'},body:JSON.stringify(body),cache:'no-store',credentials:'same-origin',redirect:'error'});
 const data=await r.json();
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Operação indisponível.');
 return data as T;
}
export function KaizenKnowledgePage(){
 const [scope,setScope]=useState<Scope>('personal'),[rows,setRows]=useState<Entry[]>([]),[query,setQuery]=useState(''),[hits,setHits]=useState<Hit[]|null>(null),[editing,setEditing]=useState<Entry|null>(null),[form,setForm]=useState<Fields>(blank),[show,setShow]=useState(false),[busy,setBusy]=useState(false),[ready,setReady]=useState(false),[msg,setMsg]=useState('');
 const [docBusy,setDocBusy]=useState(false),[reload,setReload]=useState(0);
 const generation=useRef(0);
 const inFlight=useRef(false);
 useEffect(()=>{const epoch=++generation.current;setRows([]);setHits(null);setReady(false);setMsg('');setBusy(true);
  call<{records:Entry[]}>(scope,'list',{}).then(r=>{if(generation.current===epoch){setRows(r.records);setReady(true);}}).catch(e=>{if(generation.current===epoch)setMsg(e.message);}).finally(()=>{if(generation.current===epoch)setBusy(false);});
  return ()=>{generation.current++;};
 },[scope,reload]);
 function reset(){setForm(blank);setEditing(null);setShow(false);}
 function switchScope(next:Scope){if(busy||docBusy||inFlight.current||next===scope)return;reset();setQuery('');setHits(null);setRows([]);setReady(false);setScope(next);}
 async function run(action:string,body:object){
  if(busy||docBusy||inFlight.current)return;inFlight.current=true;setBusy(true);setMsg('');const epoch=generation.current;
  try{
   if(action==='search'){const r=await call<{hits:Hit[]}>(scope,action,body);if(generation.current===epoch)setHits(r.hits);}
   else{await call(scope,action,body);if(generation.current===epoch){reset();setHits(null);setMsg(action==='delete'?'Registro removido da base ativa.':'Registro salvo na memória local.');}
    const r=await call<{records:Entry[]}>(scope,'list',{});if(generation.current===epoch)setRows(r.records);}
  }catch(e){if(generation.current===epoch)setMsg(e instanceof Error?e.message:'Operação indisponível.');}
  finally{inFlight.current=false;if(generation.current===epoch)setBusy(false);}
 }
 const inputClass='w-full rounded border p-2 bg-transparent text-sm';
 return <div className="flex-1 min-w-0 min-h-0 overflow-y-auto px-4 py-8 sm:px-8" style={{color:'var(--color-text)',background:'radial-gradient(ellipse at 30% 0%, #102b3c33, transparent 75%)'}}>
 <div className="max-w-5xl mx-auto space-y-5">
 <header><p className="text-xs tracking-widest">KAIZEN · CONHECIMENTO</p><h1 className="text-2xl font-semibold mt-1">Memória e fontes de dados</h1><p className="text-sm mt-2">Gerencie informações de forma explícita, em três contextos separados. Busca local sem consumo de IA.</p></header>
 <div className="hud-panel p-3 text-sm">Proteção Windows DPAPI. Todas as classificações permanecem locais, inclusive conteúdo marcado como público. Nenhum registro é enviado automaticamente ao chat, à Cloudflare ou ao buscador. O chat oferece consulta local e revisão explícita de trechos públicos. Não armazene senhas ou tokens aqui.</div>
 <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">{contexts.map(c=><button type="button" key={c.id} disabled={busy||docBusy} aria-pressed={scope===c.id} onClick={()=>switchScope(c.id)} className="hud-panel text-left p-3" style={{borderColor:scope===c.id?'#42c8e2':undefined}}><strong>{c.title}</strong><p className="text-xs mt-1">{c.description}</p></button>)}</div>
 <div className="flex flex-wrap justify-between gap-2 items-center"><h2 className="font-semibold">{contexts.find(c=>c.id===scope)?.title} · {ready?rows.length+' / 100 registros':'Consultando base'}</h2><button className="kaizen-control" disabled={!ready||busy||docBusy} onClick={()=>{reset();setShow(true);}}>Cadastrar conhecimento</button></div>
 <section className="hud-panel p-3"><h2 className="font-semibold">Google Workspace · Suspenso</h2><p className="text-sm mt-1">A integração está preservada para revisão da autenticação unificada. Nenhuma configuração Google necessária agora.</p></section>
 <KaizenDocumentImport key={scope} scope={scope} disabled={!ready||busy||docBusy} onBusy={setDocBusy} onSaved={()=>setReload(v=>v+1)}/>
 {msg&&<p role="status" className="hud-panel p-3 text-sm">{msg}</p>}
 {show&&<form className="hud-panel p-4 space-y-3" onSubmit={e=>{e.preventDefault();void run(editing?'update':'create',editing?{...form,id:editing.id,revision:editing.revision}:form);}}>
 <h3 className="font-semibold">{editing?'Editar registro':'Novo registro'}</h3>
 <label className="block text-sm">Título<input className={inputClass} value={form.title} required maxLength={160} onChange={e=>setForm(v=>({...v,title:e.target.value}))}/></label>
 <label className="block text-sm">Conteúdo<textarea className={inputClass} rows={7} value={form.content} required maxLength={16000} onChange={e=>setForm(v=>({...v,content:e.target.value}))}/></label>
 <label className="block text-sm">Fonte ou referência (opcional)<input className={inputClass} value={form.source} maxLength={300} onChange={e=>setForm(v=>({...v,source:e.target.value}))}/></label>
 <label className="block text-sm">Classificação<select className={inputClass} style={{background:'var(--color-bg-secondary)'}} value={form.classification} onChange={e=>setForm(v=>({...v,classification:e.target.value as Fields['classification']}))}><option value="private">Privado · somente local</option><option value="public">Público · ainda somente local</option></select></label>
 <div className="flex gap-2"><button className="kaizen-control" disabled={busy||docBusy} type="submit">Salvar registro</button><button className="kaizen-control" disabled={busy} type="button" onClick={reset}>Cancelar</button></div></form>}
 <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();void run('search',{query:query.trim()});}}><input aria-label="Pesquisar no contexto" className="flex-1 min-w-40 rounded border bg-transparent p-2 text-sm" placeholder="Pesquisar somente neste contexto..." value={query} maxLength={500} onChange={e=>setQuery(e.target.value)}/><button className="kaizen-control" disabled={busy||docBusy||!ready||!query.trim()}>Pesquisar memória</button>{hits!==null&&<button className="kaizen-control" type="button" onClick={()=>setHits(null)}>Limpar pesquisa</button>}</form>
 {hits!==null&&<section className="space-y-2"><h3 className="font-semibold">Trechos recuperados · {hits.length}</h3>{hits.length===0&&<p className="text-sm">Nenhuma correspondência neste contexto.</p>}{hits.map(h=><article key={h.id+':'+h.offset} className="hud-panel p-3 space-y-2"><strong>{h.title}</strong><p className="text-xs">{h.classification==='private'?'Privado':'Público'} · {h.match==='title'?'Somente título · ':'Trecho correspondente · '}{h.source||'Cadastro manual'}{h.locator?' · '+h.locator:''} · posição {h.offset}</p><p className="text-sm whitespace-pre-wrap break-words">{h.excerpt}</p></article>)}</section>}
 <section className="space-y-2"><h3 className="font-semibold">Registros cadastrados</h3>{ready&&!rows.length&&<p className="text-sm">Nenhum registro neste contexto.</p>}{rows.map(r=><article key={r.id} className="hud-panel p-3 space-y-2"><div className="flex flex-wrap justify-between gap-2"><strong className="break-words">{r.title}{r.document?' · Documento':''}</strong><span className="text-xs">{r.classification==='private'?'Privado':'Público'} · local</span></div><p className="text-xs">{r.source||'Cadastro manual'}{r.document?.origin?' · Google Drive · '+r.document.origin.account:''}{r.document?' · '+r.document.characters+' caracteres · '+r.document.units.length+' unidades':''}</p><details><summary className="cursor-pointer text-sm">Consultar conteúdo</summary><p className="text-sm whitespace-pre-wrap break-words mt-2">{r.content}</p></details><div className="flex gap-2">{r.document?r.document.origin?.provider==='google_drive'?<span className="text-xs">Privado obrigatório · Google Drive</span>:<button className="kaizen-control" disabled={busy||docBusy} onClick={()=>{if(window.confirm('Alterar classificação do documento inteiro?'))void run('document-classify',{id:r.id,revision:r.revision,classification:r.classification==='private'?'public':'private'});}}>{r.classification==='private'?'Classificar como público':'Classificar como privado'}</button>:<button className="kaizen-control" disabled={busy||docBusy} onClick={()=>{setEditing(r);setForm({title:r.title,content:r.content,classification:r.classification,source:r.source});setShow(true);}}>Editar</button>}<button className="kaizen-control" disabled={busy||docBusy} onClick={()=>{if(window.confirm('Remover este registro da memória ativa?'))void run('delete',{id:r.id,revision:r.revision});}}>Excluir</button></div></article>)}</section>
 <section className="hud-panel p-3"><h3 className="font-semibold">Próximas integrações</h3><p className="text-sm mt-1">Google Drive, Gmail e calendário suspensos até a revisão da arquitetura. PDFs digitalizados e Word antigo (.doc) ainda não são suportados. As integrações originais não foram ativadas nesta página.</p></section>
 </div></div>;
}
