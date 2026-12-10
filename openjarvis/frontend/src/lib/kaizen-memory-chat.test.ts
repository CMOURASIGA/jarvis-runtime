import {expect,it,vi} from 'vitest';
import {memoryCommand,knowledgeCall} from './kaizen-memory-chat';
it('intercepts explicit memory commands without remote chat routing',()=>{
 expect(memoryCommand('Guarde na memória profissional: informação de teste')).toEqual({scope:'professional',mode:'save',text:'informação de teste'});
 expect(memoryCommand('Consulte minha memória pessoal: calendário')).toEqual({scope:'personal',mode:'lookup',text:'calendário'});
 expect(memoryCommand('Guarde essa informação na sua memória profissional')?.mode).toBe('save');
 expect(memoryCommand('Explique o que é memória RAM')).toBeNull();
});
it('keeps memory calls on the local origin, without history',async()=>{
 vi.stubGlobal('window',{location:{origin:'https://example.org'}});
 const fetch=vi.fn();vi.stubGlobal('fetch',fetch);
 try{await expect(knowledgeCall('personal','search',{query:'teste'})).rejects.toThrow();expect(fetch).not.toHaveBeenCalled();
 vi.stubGlobal('window',{location:{origin:'http://localhost:5173'}});
 fetch.mockResolvedValue(new Response(JSON.stringify({hits:[]})));
 await knowledgeCall('personal','search',{query:'teste'});
 expect(fetch.mock.calls[0][0]).toBe('/v1/kaizen/knowledge/personal/search');
 expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({query:'teste'});
 }finally{vi.unstubAllGlobals();}
});
