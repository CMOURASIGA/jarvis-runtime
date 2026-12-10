import type {Conversation} from '../types';
import {matchesConversation} from './kaizen-navigation';
export const FOLDERS=['Consult Services','Gestão de projetos','Tecnologia e IA','Finanças','Pessoal','Estudos e conhecimento'] as const;
export type ConversationPatch={title?:string;folder?:string;pinned?:boolean;archived?:boolean};
export function editConversation(c:Conversation,p:ConversationPatch):Conversation{
 const next={...c};
 if(typeof p.title==='string'&&p.title.trim())next.title=p.title.trim().slice(0,160);
 if(typeof p.folder==='string')next.folder=p.folder.trim().slice(0,80);
 if(typeof p.pinned==='boolean')next.pinned=p.pinned;
 if(typeof p.archived==='boolean')next.archived=p.archived;
 return next;
}
export function filterConversations(rows:Conversation[],q:string,folder:string,archived:boolean){
 return rows.filter(c=>!!c.archived===archived&&(folder==='*'||(c.folder||'')===folder)&&(!q||matchesConversation(c.title,q)||matchesConversation(c.folder||'',q)||c.messages.some(m=>matchesConversation(m.content,q))))
 .sort((a,b)=>Number(!!b.pinned)-Number(!!a.pinned)||b.updatedAt-a.updatedAt);
}
export function exportConversation(c:Conversation):string{
 // Exports are portable local files, not authorization to retransmit imported history.
 return JSON.stringify({version:1,conversations:{[c.id]:c},activeId:c.id},(key,value)=>key==='publicCloudApproved'?undefined:value,2);
}

export function mergeImportedConversations(current:{version:1;conversations:Record<string,Conversation>;activeId:string|null},incoming:unknown){
 const input=incoming as {version?:number;conversations?:Record<string,Conversation>};
 if(input?.version!==1||!input.conversations||typeof input.conversations!=='object'||Array.isArray(input.conversations))throw Error('Formato inválido');
 const conversations={...current.conversations};
 for(const [id,c] of Object.entries(input.conversations)){
  if(!/^[a-zA-Z0-9_-]{1,128}$/.test(id)||['__proto__','constructor','prototype'].includes(id)||!c||c.id!==id||typeof c.title!=='string'||typeof c.model!=='string'||!Number.isFinite(c.createdAt)||!Number.isFinite(c.updatedAt)||!Array.isArray(c.messages))throw Error('Conversa inválida');
  if(c.messages.some(m=>!m||typeof m.content!=='string'||!['user','assistant','system','tool'].includes(m.role)||typeof m.id!=='string'||!Number.isFinite(m.timestamp)))throw Error('Mensagem inválida');
  if(Object.prototype.hasOwnProperty.call(conversations,id))continue;
  // Rebuild only inert message fields. Do not trust imported tool calls, telemetry or consent.
  conversations[id]={id,title:c.title.slice(0,160),model:c.model,createdAt:c.createdAt,updatedAt:c.updatedAt,folder:typeof c.folder==='string'?c.folder.slice(0,80):undefined,pinned:c.pinned===true,archived:c.archived===true,messages:c.messages.map(m=>({id:m.id,role:m.role,content:m.content,timestamp:m.timestamp}))};
 }
 return {...current,conversations};
}
