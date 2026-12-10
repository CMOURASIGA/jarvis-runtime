import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenDriveCenter} from './KaizenDriveCenter';
it('renders read-only explicit authorization without automatic account access',()=>{
 const html=renderToStaticMarkup(<KaizenDriveCenter scope="professional" disabled={false} onSaved={()=>{}} onBusy={()=>{}}/>);
 for(const label of ['Google Drive','Somente leitura','Preparar autorização Google','Atualizar contas e autorização','type="password"','Sem sincronização automática'])expect(html).toContain(label);
});
