import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenTasksPage} from './KaizenTasksPage';
it('exposes task navigation and manual-only policy',()=>{
 const html=renderToStaticMarkup(<KaizenTasksPage/>);
 for(const label of ['Central de tarefas','Nova tarefa','Atrasadas','Pessoal','Profissional','Especializado','DPAPI','não autoriza execução automática'])expect(html).toContain(label);
});
