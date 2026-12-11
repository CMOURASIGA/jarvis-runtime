import { describe,it,expect } from 'vitest';
import { KAIZEN_SECTIONS,KAIZEN_GROUPS,matchesConversation,modelDisplayName } from './kaizen-navigation';
describe('Kaizen menu',()=>{
 it('preserves existing routes and adds tasks without duplicates',()=>{
  expect(KAIZEN_SECTIONS.map(s=>s.path).sort()).toEqual(['/','/agents','/dashboard','/data-sources','/get-started','/logs','/settings','/tasks','/automations'].sort());
  expect(KAIZEN_SECTIONS.every(s=>KAIZEN_GROUPS.includes(s.group))).toBe(true);
 });
 it('searches titles in Portuguese without case or accent sensitivity',()=>{
  expect(matchesConversation('Reforma Tributária',' TRIBUTARIA ')).toBe(true);
  expect(matchesConversation('Gestão de Projetos','gestao')).toBe(true);
  expect(matchesConversation('Gestão','fiscal')).toBe(false);
 });
 it('identifies the approved remote model without inventing availability',()=>{
  expect(modelDisplayName('@cf/google/gemma-4-26b-a4b-it')).toBe('Gemma 4 · Cloudflare');
  expect(modelDisplayName('gemma3:4b')).toBe('gemma3:4b');
 });
});
