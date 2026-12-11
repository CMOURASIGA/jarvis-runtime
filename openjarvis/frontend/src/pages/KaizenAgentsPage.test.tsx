import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenAgentsPage} from './KaizenAgentsPage';
it('shows manual specialist profiles without legacy external tool controls',()=>{
 const html=renderToStaticMarkup(<KaizenAgentsPage/>);
 for(const label of ['Central de agentes especializados','Criar agente personalizado','Meus agentes','DPAPI','Sem automações'])expect(html).toContain(label);
 expect(html).not.toContain('Client Secret');
 expect(html).not.toContain('Executar ferramentas');
});
