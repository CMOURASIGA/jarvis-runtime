export const CLOUDFLARE_MODEL = '@cf/google/gemma-4-26b-a4b-it';
export const isCloudflareModel = (model: string) => model === CLOUDFLARE_MODEL;

export function requiresPublicResearch(text: string): boolean {
  const s = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  return /\b(pesquis\w*|noticias?|atualizad\w*|mais recent\w*|em tempo real|hoje|ontem|vigent\w*|legislacao|lei[s]?|decreto[s]?|portaria[s]?|tributari\w*|receita federal|simples nacional|imposto[s]?|ibs|cbs|links? oficiais|fontes oficiais)\b/.test(s);
}
export function refersToPrevious(text: string): boolean {
  const s = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  return /\b(resposta anterior|mensagem anterior|pergunta anterior|assunto anterior|contexto anterior|conforme conversamos|conforme falamos|o que voce (disse|falou)|considerando (isso|o que)|com base (nisso|no que))\b/.test(s);
}
export function isSystemPanelCommand(text: string): boolean {
  const s = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  return /^(abrir|abra|mostre|mostrar) (o )?painel (do )?sistema(?: e (conferir|confira|verificar|verifique|mostrar|mostre) o consumo diario de neurons)?[.!]?$/.test(s);
}
type PublicMessage = {role:string;content:string;publicCloudApproved?:boolean;telemetry?:{engine?:string};usage?:{total_tokens:number}};
export function approvedPublicHistory(prev: PublicMessage[]): Array<{role:string;content:string}> {
  const pairs: Array<{role:string;content:string}> = [];
  for (let i=0; i+1<prev.length; i++) {
    const u=prev[i], a=prev[i+1];
    if (u.role==='user' && u.publicCloudApproved && a.role==='assistant' && a.telemetry?.engine==='cloudflare' && a.usage?.total_tokens) {
      const bound=(s:string)=>s.length<=4000?s:s.slice(0,3990)+' [corte]';
      pairs.push({role:'user',content:bound(u.content)},{role:'assistant',content:bound(a.content)});
    }
  }
  const recent=pairs.slice(-4);
  return recent.reduce((n,m)=>n+m.content.length,0)>10000?recent.slice(-2):recent;
}

export function approvePublicRequest(prompt:string, history:Array<{role:string;content:string}>, research:boolean, confirm:(message:string)=>boolean):boolean {
  const preview=history.map(m=>m.role+': '+m.content).join('\n\n');
  const message='Confirme que a pergunta e o contexto exibido são públicos, sem dados pessoais ou sigilosos. Envio para Cloudflare'+(research?' e consulta da pergunta no You.com (sem histórico), com leitura de páginas oficiais quando disponível.':'.')+'\n\nPergunta: '+prompt+(preview?'\n\nContexto a enviar somente à Cloudflare:\n'+preview:'\n\nSem histórico.');
  return confirm(message) === true;
}
