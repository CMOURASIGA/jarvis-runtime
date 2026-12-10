import { useState } from 'react';
import { Archive, Pin, Folder } from 'lucide-react';
import { useNavigate } from 'react-router';
import { useAppStore } from '../../lib/store';
import { FOLDERS,filterConversations } from '../../lib/kaizen-conversations';
import { ConversationActions } from './ConversationActions';
interface Props {searchQuery:string;onSelect?:()=>void}
function relative(t:number){const m=Math.max(0,Math.floor((Date.now()-t)/60000));return m<1?'Agora':m<60?'Há '+m+' min':m<1440?'Há '+Math.floor(m/60)+' h':new Date(t).toLocaleDateString('pt-BR');}
export function ConversationList({searchQuery,onSelect}:Props){
 const navigate=useNavigate(), rows=useAppStore(s=>s.conversations),active=useAppStore(s=>s.activeId),stream=useAppStore(s=>s.streamState),select=useAppStore(s=>s.selectConversation);
 const [folder,setFolder]=useState('*'),[archived,setArchived]=useState(false),[menu,setMenu]=useState<string|null>(null);
 const folders=[...new Set([...FOLDERS,...rows.map(c=>c.folder||'').filter(Boolean)])];
 const filtered=filterConversations(rows,searchQuery,folder,archived);
 return <div className="py-1 space-y-1">
 <div className="px-2 py-1 space-y-1"><label className="text-[11px] flex items-center gap-1"><Folder size={12}/> Pasta</label><select aria-label="Filtrar por pasta" className="w-full min-w-0 rounded p-1 text-xs" style={{background:'var(--color-bg-secondary)',color:'var(--color-text)'}} value={folder} onChange={e=>setFolder(e.target.value)}><option value="*">Todas as pastas</option><option value="">Sem pasta</option>{folders.map(n=><option key={n} value={n}>{n}</option>)}</select><button className="text-xs underline py-1" onClick={()=>{setArchived(v=>!v);setMenu(null);}}><Archive size={12} className="inline mr-1"/>{archived?'Voltar às conversas ativas':'Arquivadas ('+rows.filter(c=>c.archived).length+')'}</button></div>
 {!filtered.length&&<p className="text-xs p-3" style={{color:'var(--color-text-tertiary)'}}>Nenhuma conversa encontrada</p>}
 {filtered.map(c=>{const locked=stream.isStreaming;return <div key={c.id} className="rounded-lg" style={{background:active===c.id?'var(--color-bg-tertiary)':'transparent'}}>
 <div className="flex items-center"><button className="flex-1 min-w-0 text-left px-3 py-2" title={c.title} onClick={()=>{select(c.id);navigate('/');onSelect?.();}}><div className="truncate text-sm">{c.pinned&&<Pin size={11} className="inline mr-1"/>}{c.title==='New chat'?'Nova conversa':c.title}</div><div className="text-[11px] truncate" style={{color:'var(--color-text-tertiary)'}}>{relative(c.updatedAt)}{c.folder?' · '+c.folder:''}</div></button></div>
 <div className="px-3 pb-2"><button type="button" aria-label={'Opções da conversa '+c.title} aria-expanded={menu===c.id} className="w-full rounded-md border px-2 py-1.5 text-left text-xs font-medium cursor-pointer" style={{color:'var(--color-text)',borderColor:'var(--color-border)',background:'var(--color-bg-secondary)'}} onClick={()=>setMenu(v=>v===c.id?null:c.id)}>{menu===c.id?'Fechar opções':'Opções da conversa'} <span aria-hidden="true">⌄</span></button></div>
 {menu===c.id&&<ConversationActions conversation={c} locked={locked} onDone={()=>setMenu(null)}/>}</div>;})}
 </div>;
}
