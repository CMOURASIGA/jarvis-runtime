import { describe, expect, it } from 'vitest';
import { chatFailure } from './sse';
describe('Kaizen chat availability', () => {
 it('preserves the capacity explanation instead of a generic 503', async () => {
   const r = new Response(JSON.stringify({detail:{code:'KAIZEN_CAPACITY',message:'Memória insuficiente: 1.35 GiB'}}), {status:503});
   expect(await chatFailure(r)).toBe('Memória insuficiente: 1.35 GiB');
 });
 it('handles a legacy capacity error', async () => {
   const r = new Response(JSON.stringify({detail:'Kaizen: RAM insuficiente'}), {status:503});
   expect(await chatFailure(r)).toBe('Kaizen: RAM insuficiente');
 });
 it('does not assume that any 503 means low RAM', async () => {
   expect(await chatFailure(new Response('unavailable', {status:503}))).toContain('Servidor de IA indisponível');
 });
});
