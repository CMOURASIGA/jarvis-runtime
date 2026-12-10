import {expect,it} from 'vitest';
import {editConversation,filterConversations,exportConversation,mergeImportedConversations} from './kaizen-conversations';
import type {Conversation} from '../types';
const base:Conversation={id:'a',title:'Gestão',model:'test',createdAt:1,updatedAt:2,messages:[]};
it('preserves messages while organizing, pinning and archiving',()=>{const c=editConversation(base,{title:'Projeto',folder:'Consult Services',pinned:true});expect(c.messages).toBe(base.messages);expect(c.title).toBe('Projeto');expect(filterConversations([base,c],'consult','*',false)).toEqual([c]);const archived=editConversation(c,{archived:true});expect(filterConversations([archived],'','*',false)).toEqual([]);expect(filterConversations([archived],'','*',true)).toEqual([archived]);expect(filterConversations([editConversation(archived,{archived:false})],'','Consult Services',false)).toHaveLength(1);});
it('exports portable history without remote authorization flags',()=>{const c={...base,messages:[{role:'user',content:'local',publicCloudApproved:true}]} as Conversation;const exported=exportConversation(c);expect(exported).toContain('local');expect(exported).not.toContain('publicCloudApproved');expect(JSON.parse(exported).version).toBe(1);});

it('merges without overwriting and removes imported authorization and tool metadata',()=>{
 const imported={...base,id:'b',messages:[{id:'msg',role:'user',content:'public',timestamp:1,publicCloudApproved:true,telemetry:{engine:'cloudflare'}}]};
 const current={version:1 as const,conversations:{a:base},activeId:'a'};
 const result=mergeImportedConversations(current,{version:1,conversations:{a:{...base,title:'other'},b:imported}});
 expect(result.conversations.a.title).toBe(base.title);
 expect(result.conversations.b.messages[0].publicCloudApproved).toBeUndefined();
 expect(result.conversations.b.messages[0].telemetry).toBeUndefined();
 expect(result.activeId).toBe('a');
 expect(()=>mergeImportedConversations(current,{version:1,conversations:{bad:{}}})).toThrow();
});
