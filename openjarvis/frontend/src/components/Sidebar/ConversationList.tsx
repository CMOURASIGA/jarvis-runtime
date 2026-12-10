import { useState } from 'react';
import { Archive, Ellipsis, Pin, Folder, Download } from 'lucide-react';
import { useNavigate } from 'react-router';
import { useAppStore } from '../../lib/store';
import { FOLDERS,filterConversations,exportConversation } from '../../lib/kaizen-conversations';
import type {Conversation} from '../../types';
interface Props {searchQuery:string;onSelect?:()=>void}
function relative(t:number){const m=Math.max(0,Math.floor((Date.now()-t)/60000));return m<1?'Agora':m<60?'Há '+m+' min':m<1440?'Há '+Math.floor(m/60)+' h':new Date(t).toLocaleDateString('pt-BR');}
function download(c:Conversation){const url=URL.createObjectURL(new Blob([exportConversation(c)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='kaizen-conversa-'+c.id.replace(/[^a-zA-Z0-9_-]/g,'_')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export function ConversationList({searchQuery,onSelect}:Props){
 const navigate=useNavigate(), rows=useAppStore(s=>s.conversations),active=useAppStore(s=>s.activeId),stream=useAppStore(s=>s.streamState),edit=useAppStore(s=>s.editConversation),remove=useAppStore(s=>s.deleteConversation),select=useAppStore(s=>s.selectConversation);
 const [folder,setFolder]=useState('*'),[archived,setArchived]=useState(false),[menu,setMenu]=useState<string|null>(null),[error,setError]=useState('');
 const folders=[...new Set([...FOLDERS,...rows.map(c=>c.folder||'').filter(Boolean)])];
 const filtered=filterConversations(rows,searchQuery,folder,archived);
 function change(id:string,p:Parameters<typeof edit>[1]){setError(edit(id,p)?'':'Não foi possível salvar a alteração local.');setMenu(null);}
 return <div className="py-1 space-y-1">
 <div className="px-2 py-1 space-y-1"><label className="text-[11px] flex items-center gap-1"><Folder size={12}/> Pasta</label><select aria-label="Filtrar por pasta" className="w-full min-w-0 rounded p-1 text-xs" style={{background:'var(--color-bg-secondary)',color:'var(--color-text)'}} value={folder} onChange={e=>setFolder(e.target.value)}><option value="*">Todas as pastas</option><option value="">Sem pasta</option>{folders.map(n=><option key={n} value={n}>{n}</option>)}</select><button className="text-xs underline py-1" onClick={()=>{setArchived(v=>!v);setMenu(null);}}><Archive size={12} className="inline mr-1"/>{archived?'Voltar às conversas ativas':'Arquivadas ('+rows.filter(c=>c.archived).length+')'}</button></div>
 {error&&<p role="alert" className="text-xs px-2">{error}</p>}
 {!filtered.length&&<p className="text-xs p-3" style={{color:'var(--color-text-tertiary)'}}>Nenhuma conversa encontrada</p>}
 {filtered.map(c=>{const locked=stream.isStreaming&&stream.conversationId===c.id;return <div key={c.id} className="rounded-lg" style={{background:active===c.id?'var(--color-bg-tertiary)':'transparent'}}>
 <div className="flex items-center"><button className="flex-1 min-w-0 text-left px-3 py-2" title={c.title} onClick={()=>{select(c.id);navigate('/');onSelect?.();}}><div className="truncate text-sm">{c.pinned&&<Pin size={11} className="inline mr-1"/>}{c.title==='New chat'?'Nova conversa':c.title}</div><div className="text-[11px] truncate" style={{color:'var(--color-text-tertiary)'}}>{relative(c.updatedAt)}{c.folder?' · '+c.folder:''}</div></button><button aria-label={'Opções da conversa '+c.title} aria-expanded={menu===c.id} className="p-2 shrink-0" onClick={()=>setMenu(v=>v===c.id?null:c.id)}><Ellipsis size={16}/></button></div>
 {menu===c.id&&<div className="flex flex-col items-stretch gap-1 p-2 text-xs border-t" style={{borderColor:'var(--color-border)'}}>
 <button disabled={locked} className="text-left py-1" onClick={()=>{const v=window.prompt('Novo título da conversa',c.title);if(v?.trim())change(c.id,{title:v});}}>Renomear</button>
 <label>Mover para pasta<select disabled={locked} aria-label="Mover para pasta" className="w-full p-1 rounded" style={{background:'var(--color-bg-secondary)'}} value={c.folder||''} onChange={e=>{if(e.target.value==='__new__'){const v=window.prompt('Nome da nova pasta');if(v?.trim())change(c.id,{folder:v});}else change(c.id,{folder:e.target.value});}}><option value="">Sem pasta</option>{folders.map(n=><option key={n} value={n}>{n}</option>)}<option value="__new__">+ Nova pasta</option></select></label>
 <button disabled={locked} className="text-left py-1" onClick={()=>change(c.id,{pinned:!c.pinned})}>{c.pinned?'Desafixar':'Fixar'}</button>
 <button disabled={locked} className="text-left py-1" onClick={()=>change(c.id,{archived:!c.archived})}>{c.archived?'Restaurar conversa':'Arquivar'}</button>
 <button className="text-left py-1" onClick={()=>{download(c);setMenu(null);}}><Download size={12} className="inline mr-1"/>Exportar JSON</button>
 <button disabled={locked} className="text-left py-1" style={{color:'var(--color-error)'}} onClick={()=>{if(window.confirm('Excluir definitivamente esta conversa local?')){remove(c.id);setMenu(null);}}}>Excluir</button>
 </div>}</div>;})}
 </div>;
}
