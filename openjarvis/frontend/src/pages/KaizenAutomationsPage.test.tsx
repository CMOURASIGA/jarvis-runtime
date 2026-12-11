import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenAutomationsPage} from './KaizenAutomationsPage';
it('shows the local automation center and scheduling limitations',()=>{
 const html=renderToStaticMarkup(<KaizenAutomationsPage/>);
 for(const s of ['Central de automações','Nova automação','Pessoal','Profissional','Especializado','sem IA','backend estiver aberto','30 segundos'])expect(html).toContain(s);
});
