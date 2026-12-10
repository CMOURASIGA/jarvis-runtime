import { describe, expect, it, vi, beforeEach } from 'vitest';
const api = vi.hoisted(() => ({ apiFetch: vi.fn() }));
vi.mock('./api', () => ({apiFetch: api.apiFetch, getBase: () => '', authHeaders: () => ({})}));
import { streamChat } from './sse';
import { CLOUDFLARE_MODEL } from './kaizen-cloudflare';
const request = {model:CLOUDFLARE_MODEL, stream:true as const, messages:[{role:'system',content:'private system'},{role:'user',content:'private previous message'},{role:'assistant',content:'private answer'},{role:'user',content:'public question'}]};
beforeEach(() => api.apiFetch.mockReset());
describe('isolated Cloudflare transport', () => {
 it('does not send any request without consent', async () => {
  await expect(streamChat(request).next()).rejects.toThrow('não autorizado');
  expect(api.apiFetch).not.toHaveBeenCalled();
 });
 it('sends only the current public question and returns the final answer', async () => {
  api.apiFetch.mockResolvedValue(new Response(JSON.stringify({content:'Resposta',usage:{total_tokens:137,neurons:2.77}})));
  const iterator = streamChat({...request,public_consent:true});
  const result = await iterator.next();
  expect(api.apiFetch.mock.calls[0][0]).toBe('/v1/kaizen/cloudflare/chat');
  expect(JSON.parse(api.apiFetch.mock.calls[0][1].body)).toEqual({prompt:'public question',public_consent:true});
  expect(JSON.parse(result.value!.data).choices[0].delta.content).toBe('Resposta');
  expect((await iterator.next()).done).toBe(true);
 });
 it('does not retry or fall back when the provider refuses', async () => {
  api.apiFetch.mockResolvedValue(new Response(JSON.stringify({detail:{code:'KAIZEN_CLOUDFLARE',message:'Cota atingida'}}),{status:429}));
  await expect(streamChat({...request,public_consent:true}).next()).rejects.toThrow('Cota atingida');
  expect(api.apiFetch).toHaveBeenCalledTimes(1);
 });
});

it('sends only explicitly approved context and research consent',async()=>{
 api.apiFetch.mockResolvedValue(new Response(JSON.stringify({content:'Resposta [1]',sources:[{ref:1,url:'https://www.gov.br/noticia'}],usage:{total_tokens:20}})));
 const h=[{role:'user',content:'public earlier question'},{role:'assistant',content:'public earlier answer'}];
 const result=await streamChat({...request,public_consent:true,public_history:h,public_research:true}).next();
 expect(JSON.parse(api.apiFetch.mock.calls[0][1].body)).toEqual({prompt:'public question',public_consent:true,history:h,research:true,search_consent:true});
 expect(JSON.parse(result.value!.data).sources[0].ref).toBe(1);
});
