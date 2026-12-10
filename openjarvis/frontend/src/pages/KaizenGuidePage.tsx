import { useNavigate } from 'react-router';
import { KAIZEN_SECTIONS } from '../lib/kaizen-navigation';

export function KaizenGuidePage() {
  const navigate = useNavigate();
  return <div className="flex-1 min-h-0 overflow-y-auto px-4 py-8 sm:px-8" style={{color:'var(--color-text)'}}>
    <div className="max-w-3xl mx-auto space-y-6">
      <header><p className="text-xs tracking-widest uppercase" style={{color:'var(--color-text-secondary)'}}>Consult Services</p><h1 className="text-2xl font-semibold">Guia do Kaizen</h1><p className="text-sm mt-2">Conheça as funcionalidades e os limites da versão atual. Este guia não instala programas nem ativa integrações.</p></header>
      <section className="hud-panel p-4 space-y-3"><h2 className="font-semibold">Uso diário</h2><p className="text-sm">Selecione Gemma 4 · Cloudflare para perguntas públicas. O envio externo exige autorização. Perguntas atuais podem consultar o You.com e páginas oficiais; a leitura de documentos privados não faz parte do piloto remoto.</p><p className="text-sm">Ollama processa localmente quando houver memória disponível. A proteção de RAM permanece ativa. Não há fallback remoto automático.</p><button className="underline text-sm cursor-pointer" onClick={()=>navigate('/')}>Abrir conversas</button></section>
      <section className="hud-panel p-4 space-y-3"><h2 className="font-semibold">Atalhos</h2><p className="text-sm"><kbd>Ctrl+K</kbd> · Central de modelos</p><p className="text-sm"><kbd>Ctrl+I</kbd> · Painel Sistema</p><p className="text-sm">No chat, “Abrir o painel Sistema” é um comando local que não usa a franquia de IA.</p></section>
      <section className="space-y-3"><h2 className="font-semibold">Mapa de funcionalidades</h2>{KAIZEN_SECTIONS.filter(s=>s.path!=='/get-started').map(s=><div key={s.path} className="hud-panel p-4"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-medium">{s.label}</h3><span className="text-xs" style={{color:'var(--color-text-secondary)'}}>{s.status}</span></div><p className="text-sm my-2">{s.description}</p><button onClick={()=>navigate(s.path)} className="text-sm underline cursor-pointer">Abrir {s.label}</button></div>)}</section>
      <section className="hud-panel p-4 space-y-2"><h2 className="font-semibold">Privacidade e segurança</h2><p className="text-sm">Não conecte e-mails, pastas ou contas empresariais, não execute agentes nem cadastre credenciais adicionais antes de sua homologação específica. O piloto Cloudflare aceita somente conteúdo público; o histórico elegível é revisado antes do envio.</p><p className="text-sm">O limite interno diário é de 8.000 Neurons e 100 tentativas; o saldo exibido é uma estimativa local, não a franquia global do fornecedor. Mantenha a conta Workers Free.</p></section>
    </div>
  </div>;
}
