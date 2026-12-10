import { describe, expect, it } from 'vitest';
import { approvePublicRequest, approvedPublicHistory, isSystemPanelCommand, refersToPrevious, requiresPublicResearch } from './kaizen-cloudflare';
describe('Kaizen routing regression',()=>{
 it('requires research for the failed legal test and current questions',()=>{
  expect(requiresPublicResearch('Quais leis complementares regulamentam a reforma tributária? Informe as datas e os links oficiais.')).toBe(true);
  expect(requiresPublicResearch('Explique a diferença entre Scrum e Kanban.')).toBe(false);
  expect(requiresPublicResearch('Considerando sua resposta anterior, quais são os impactos para as empresas do Simples Nacional?')).toBe(true);
 });
 it('recognizes previous context and local UI commands',()=>{
  expect(refersToPrevious('Considerando sua resposta anterior, quais são os impactos?')).toBe(true);
  expect(isSystemPanelCommand('Abrir o painel Sistema e conferir o consumo diário de Neurons.')).toBe(true);
  expect(isSystemPanelCommand('Como abrir o painel Sistema?')).toBe(false);
 });
 it('excludes private history and bounds lengthy approved answers',()=>{
  const h=approvedPublicHistory([{role:'user',content:'private'},{role:'assistant',content:'private answer',telemetry:{engine:'cloudflare'},usage:{total_tokens:10}},{role:'user',content:'public',publicCloudApproved:true},{role:'assistant',content:'x'.repeat(4300),telemetry:{engine:'cloudflare'},usage:{total_tokens:100}}]);
  expect(h).toHaveLength(2);
  expect(h[0].content).toBe('public');
  expect(h[1].content.length).toBeLessThanOrEqual(4000);
  expect(h[1].content).toContain('[corte]');
 });
});

it('does not authorize cancellation and previews exact public context and search destination',()=>{
 const h=[{role:'assistant',content:'contexto público revisado'}];
 let preview='';
 expect(approvePublicRequest('pergunta pública',h,true,msg=>{preview=msg;return false;})).toBe(false);
 expect(preview).toContain('pergunta pública');
 expect(preview).toContain('contexto público revisado');
 expect(preview).toContain('You.com (sem histórico)');
 expect(preview).toContain('somente à Cloudflare');
 expect(approvePublicRequest('pergunta pública',[],false,()=>true)).toBe(true);
});
