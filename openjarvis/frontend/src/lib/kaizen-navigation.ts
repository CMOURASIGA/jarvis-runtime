export const KAIZEN_SECTIONS = [
  {path:'/', label:'Conversas', group:'Uso diário', description:'Conversar e consultar seu histórico.', status:'Piloto homologado'},
  {path:'/tasks', label:'Tarefas', group:'Uso diário', description:'Atividades, prioridades, prazos e responsáveis.', status:'Piloto local'},
  {path:'/dashboard', label:'Painel técnico', group:'Gestão e diagnóstico', description:'Indicadores locais de energia, custo e rastreamento.', status:'Em avaliação'},
  {path:'/data-sources', label:'Fontes de dados', group:'Conhecimento e automação', description:'Memória manual e consulta local de conhecimento por contexto.', status:'Piloto local em homologação'},
  {path:'/automations', label:'Automações', group:'Conhecimento e automação', description:'Lembretes e acompanhamento local de tarefas.', status:'Piloto local'},
  {path:'/agents', label:'Agentes', group:'Conhecimento e automação', description:'Perfis especializados, contexto e execução manual revisada.', status:'Piloto manual'},
  {path:'/logs', label:'Logs', group:'Gestão e diagnóstico', description:'Diagnóstico e registros locais.', status:'Em avaliação'},
  {path:'/settings', label:'Configurações', group:'Gestão e diagnóstico', description:'Modelos, conexão, voz, aparência e dados.', status:'Parcialmente homologado'},
  {path:'/get-started', label:'Guia do Kaizen', group:'Gestão e diagnóstico', description:'Orientações e limites de uso da versão atual.', status:'Guia local'},
] as const;

export const KAIZEN_GROUPS = ['Uso diário','Conhecimento e automação','Gestão e diagnóstico'] as const;
export function modelDisplayName(id: string): string {
  return id === '@cf/google/gemma-4-26b-a4b-it' ? 'Gemma 4 · Cloudflare' : id;
}
export function normalizeConversationSearch(value:string):string {
  return value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('pt-BR').trim();
}
export function matchesConversation(title:string,query:string):boolean {
  return normalizeConversationSearch(title).includes(normalizeConversationSearch(query));
}
