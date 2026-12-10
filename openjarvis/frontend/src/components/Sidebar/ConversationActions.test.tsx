import {renderToStaticMarkup} from 'react-dom/server';
import {it,expect,vi} from 'vitest';
import type {Conversation} from '../../types';
it('renders explicit labeled conversation actions independent of hover or icon discovery',async()=>{
 vi.stubGlobal('localStorage',{getItem:()=>null});
 try{
  const {ConversationActions}=await import('./ConversationActions');
  const c:Conversation={id:'a',title:'Projeto',model:'test',createdAt:1,updatedAt:2,messages:[]};
  const html=renderToStaticMarkup(<ConversationActions conversation={c} locked={false} onDone={()=>{}}/>);
  for(const label of ['Renomear conversa','Mover para pasta','Fixar conversa','Arquivar conversa','Exportar JSON','Excluir conversa'])expect(html).toContain(label);
  expect(renderToStaticMarkup(<ConversationActions conversation={{...c,archived:true}} locked={true} onDone={()=>{}}/>)).toContain('Restaurar conversa');
 }finally{vi.unstubAllGlobals();}
});
