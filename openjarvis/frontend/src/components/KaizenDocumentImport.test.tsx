import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {KaizenDocumentImport} from './KaizenDocumentImport';
it('offers local document extraction and supported formats',()=>{
 const html=renderToStaticMarkup(<KaizenDocumentImport scope="professional" disabled={false} onSaved={()=>{}} onBusy={()=>{}}/>);
 expect(html).toContain('Central de documentos');
 expect(html).toContain('accept=".pdf,.docx,.txt,.md"');
 expect(html).toContain('Extrair e revisar documento');
 expect(html).not.toContain('Cloudflare');
});
