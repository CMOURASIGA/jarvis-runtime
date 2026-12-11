import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenKnowledgePage} from './KaizenKnowledgePage';
it('exposes scoped local knowledge and no external connector inputs',()=>{
 const html=renderToStaticMarkup(<KaizenKnowledgePage/>);
 for(const label of ['Pessoal','Profissional','Especializado','Cadastrar conhecimento','Pesquisar memória','Proteção Windows DPAPI','Nenhum registro é enviado automaticamente'])expect(html).toContain(label);
 expect(html).toContain('Google Workspace · Suspenso');
 expect(html).not.toContain('Client Secret');
 expect(html).not.toContain('Preparar autorização Google');
});
