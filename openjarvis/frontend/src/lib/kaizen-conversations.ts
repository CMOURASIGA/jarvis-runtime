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
