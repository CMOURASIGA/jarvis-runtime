import {useState} from 'react';
import {Download} from 'lucide-react';
import {useAppStore} from '../../lib/store';
import {FOLDERS,exportConversation} from '../../lib/kaizen-conversations';
import type {Conversation} from '../../types';
function download(c:Conversation){const url=URL.createObjectURL(new Blob([exportConversation(c)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='kaizen-conversa-'+c.id.replace(/[^a-zA-Z0-9_-]/g,'_')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export function ConversationActions({conversation:c,locked,onDone}:{conversation:Conversation;locked:boolean;onDone:()=>void}){
 const edit=useAppStore(s=>s.editConversation),remove=useAppStore(s=>s.deleteConversation),rows=useAppStore(s=>s.conversations);
 const [error,setError]=useState('');
 const folders=[...new Set([...FOLDERS,...rows.map(x=>x.folder||'').filter(Boolean)])];
 function change(p:Parameters<typeof edit>[1]){if(edit(c.id,p))onDone();else setError('Não foi possível salvar a alteração local.');}
 const buttonClass='text-left rounded-md px-2 py-2 hover:bg-white/5 disabled:opacity-50 cursor-pointer';
 return <div className="flex flex-col gap-1 p-2 text-sm border rounded-lg" style={{borderColor:'var(--color-border)',background:'var(--color-bg-secondary)',color:'var(--color-text)'}}>
 {error&&<p role="alert" className="text-xs">{error}</p>}
 <button type="button" disabled={locked} className={buttonClass} onClick={()=>{const v=window.prompt('Novo título da conversa',c.title);if(v?.trim())change({title:v});}}>Renomear conversa</button>
 <label className="px-2 py-1">Mover para pasta<select disabled={locked} aria-label="Mover para pasta" className="w-full p-2 rounded border mt-1 text-xs" style={{background:'var(--color-bg-secondary)',borderColor:'var(--color-border)'}} value={c.folder||''} onChange={e=>{if(e.target.value==='__new__'){const v=window.prompt('Nome da nova pasta');if(v?.trim())change({folder:v});else e.target.value=c.folder||'';}else change({folder:e.target.value});}}><option value="">Sem pasta</option>{folders.map(n=><option key={n} value={n}>{n}</option>)}<option value="__new__">+ Nova pasta</option></select></label>
 <button type="button" disabled={locked} className={buttonClass} onClick={()=>change({pinned:!c.pinned})}>{c.pinned?'Desafixar conversa':'Fixar conversa'}</button>
 <button type="button" disabled={locked} className={buttonClass} onClick={()=>change({archived:!c.archived})}>{c.archived?'Restaurar conversa':'Arquivar conversa'}</button>
 <button type="button" className={buttonClass} onClick={()=>{download(c);onDone();}}><Download size={14} className="inline mr-1"/>Exportar JSON</button>
 <button type="button" disabled={locked} className={buttonClass} style={{color:'var(--color-error)'}} onClick={()=>{if(window.confirm('Excluir definitivamente esta conversa local?')){remove(c.id);onDone();}}}>Excluir conversa</button>
 </div>;
}
