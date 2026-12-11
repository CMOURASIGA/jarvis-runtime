import {useEffect,useRef,useState} from 'react';
import {knowledgeCall,scopes,type MemoryDraft,type Hit,type Preview} from '../../lib/kaizen-memory-chat';
type Props={draft:MemoryDraft;onClose:()=>void};
export function MemoryChatPanel({draft,onClose}:Props){
 const [scope,setScope]=useState(draft.scope),[mode,setMode]=useState(draft.mode),[text,setText]=useState(draft.text),[title,setTitle]=useState(''),[source,setSource]=useState(''),[classification,setClassification]=useState<'private'|'public'>('private');
 const [busy,setBusy]=useState(false),[msg,setMsg]=useState(''),[hits,setHits]=useState<Hit[]|null>(null),[preview,setPreview]=useState<Preview|null>(null),[answer,setAnswer]=useState(''),[approved,setApproved]=useState(false);
 const controller=useRef<AbortController|null>(null);
 useEffect(()=>()=>controller.current?.abort(),[]);
 function clear(){setHits(null);setPreview(null);setAnswer('');setApproved(false);setMsg('');}
 async function run(action:string,body:object){
  if(controller.current)return;
  const abort=new AbortController();controller.current=abort;setBusy(true);setMsg('');
  try{
   if(action==='create'){await knowledgeCall(scope,action,body,abort.signal);setText('');setTitle('');setSource('');setClassification('private');setMsg('Informação salva na memória criptografada. Nenhum envio externo.');}
   else if(action==='search'){const r=await knowledgeCall<{hits:Hit[]}>(scope,action,body,abort.signal);setHits(r.hits);}
   else if(action==='public-preview'){const r=await knowledgeCall<Preview>(scope,action,body,abort.signal);setPreview(r);setHits(r.hits);}
   else {const r=await knowledgeCall<{content:string;finish_reason?:string;hits:Hit[]}>(scope,action,body,abort.signal);setAnswer(r.content+(r.finish_reason==='length'?'\n\nResposta interrompida pelo limite de geração.':''));setHits(r.hits);setPreview(null);setApproved(false);}
  }catch(e){if(!abort.signal.aborted){setMsg(e instanceof Error?e.message:'Operação indisponível.');if(action==='public-answer'){setPreview(null);setApproved(false);}}}
  finally{controller.current=null;if(!abort.signal.aborted)setBusy(false);}
 }
 const cls='w-full rounded border p-2 bg-transparent text-sm';
 return <section aria-label="Memória no chat" className="hud-panel p-3 mb-2 space-y-3 max-h-[48vh] overflow-y-auto" style={{color:'var(--color-text)'}}>
 <header className="flex justify-between gap-2 items-center"><strong>Memória no chat</strong><button type="button" className="kaizen-control" disabled={busy} onClick={onClose}>Fechar memória</button></header>
 <p className="text-xs">Área temporária: perguntas e trechos não são incluídos no histórico de conversas, logs do chat ou leitura por voz. Fechar limpa a consulta da interface.</p>
 <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
 <label className="text-xs">Contexto<select className={cls} style={{background:'var(--color-bg-secondary)'}} disabled={busy} value={scope} onChange={e=>{setScope(e.target.value as MemoryDraft['scope']);clear();}}>{scopes.map(s=><option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
 <label className="text-xs">Operação<select className={cls} style={{background:'var(--color-bg-secondary)'}} disabled={busy} value={mode} onChange={e=>{setMode(e.target.value as MemoryDraft['mode']);clear();}}><option value="lookup">Consultar localmente (sem IA)</option><option value="save">Memorizar informação</option><option value="public">Responder com memória pública (Cloudflare)</option></select></label></div>
 {mode==='save'&&<><label className="block text-xs">Título<input className={cls} disabled={busy} value={title} maxLength={160} onChange={e=>setTitle(e.target.value)}/></label><label className="block text-xs">Fonte opcional<input className={cls} disabled={busy} value={source} maxLength={300} onChange={e=>setSource(e.target.value)}/></label><label className="block text-xs">Classificação<select className={cls} style={{background:'var(--color-bg-secondary)'}} value={classification} disabled={busy} onChange={e=>setClassification(e.target.value as 'private'|'public')}><option value="private">Privado · somente local</option><option value="public">Público · envio depende de revisão</option></select></label></>}
 <label className="block text-xs">{mode==='save'?'Conteúdo a memorizar':'Pergunta para a memória'}<textarea className={cls} rows={3} disabled={busy} maxLength={mode==='save'?16000:500} value={text} onChange={e=>{setText(e.target.value);clear();}}/></label>
 <p className="text-xs">{mode==='public'?'Somente registros classificados como públicos serão recuperados. Revise a pergunta e os trechos completos antes de autorizar. Não consulta o buscador.':mode==='lookup'?'Busca textual local por relevância (BM25), sem síntese por IA ou rede externa.':'O registro será salvo somente após sua confirmação. Não armazene senhas ou tokens.'}</p>
 <button type="button" className="kaizen-control" disabled={busy||!text.trim()||(mode==='save'&&!title.trim())} onClick={()=>{clear();if(mode==='save'){if(window.confirm('Salvar esta informação no contexto selecionado da memória local?'))void run('create',{title,content:text,source,classification});}else void run(mode==='lookup'?'search':'public-preview',{query:text.trim()});}}>{busy?'Processando...':mode==='save'?'Salvar na memória':mode==='lookup'?'Consultar memória':'Preparar revisão pública'}</button>
 {msg&&<p role="status" className="text-sm">{msg}</p>}
 {preview&&<div className="rounded border p-3 space-y-2"><strong>Revisão exata do conteúdo a enviar</strong><p className="text-xs">Destino: Cloudflare Workers AI. Nenhum histórico do chat ou busca web será enviado.</p><pre className="whitespace-pre-wrap break-words text-xs">{preview.context}</pre><p className="text-sm whitespace-pre-wrap">Pergunta: {preview.query}</p><label className="flex gap-2 text-xs"><input type="checkbox" disabled={busy} checked={approved} onChange={e=>setApproved(e.target.checked)}/>Confirmo que toda a pergunta e os trechos acima são públicos, sem informações pessoais, empresariais confidenciais ou segredos.</label><button type="button" className="kaizen-control" disabled={busy||!approved||!preview.hits.length} onClick={()=>void run('public-answer',{query:preview.query,digest:preview.digest,consent:true})}>Autorizar e responder com Gemma 4</button><button type="button" className="kaizen-control ml-2" disabled={busy} onClick={clear}>Cancelar envio</button></div>}
 {answer&&<article className="space-y-2"><strong>Resposta Gemma 4 · Cloudflare</strong><p className="text-sm whitespace-pre-wrap break-words">{answer}</p></article>}
 {hits!==null&&<div className="space-y-2"><strong>{answer?'Trechos fornecidos ao modelo':'Trechos recuperados'} · {hits.length}</strong>{!hits.length&&<p className="text-sm">Nenhuma correspondência neste contexto.</p>}{hits.map((h,i)=><article key={h.id+':'+h.offset} className="rounded border p-2"><p className="text-sm font-medium">{mode==='public'?'[M'+(i+1)+'] ':''}{h.title}</p><p className="text-xs">{h.match==='title'?'Somente título · ':''}{h.classification==='private'?'Privado':'Público'} · {h.source||'Cadastro manual'}{h.locator?' · '+h.locator:''}</p><p className="text-sm whitespace-pre-wrap break-words">{h.excerpt}</p></article>)}</div>}
 </section>;
}
