import type { ResearchEvent, SSEEvent } from '../types';
import { getBase, authHeaders, apiFetch } from './api';
import { isCloudflareModel } from './kaizen-cloudflare';
import { timeZoneHeaders } from './timezone';

export interface ChatRequest {
  model: string;
  messages: Array<{ role: string; content: string }>;
  stream: true;
  temperature?: number;
  max_tokens?: number;
  public_consent?: boolean;
  public_history?: Array<{role:string;content:string}>;
  public_research?: boolean;
}

export async function chatFailure(response: Response): Promise<string> {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (detail?.code === 'KAIZEN_CLOUDFLARE' || (response.status === 503 && detail?.code === 'KAIZEN_CAPACITY')) {
      return typeof detail.message === 'string' ? detail.message : 'Modelo indisponível por falta de recursos.';
    }
    if (response.status === 503 && typeof detail === 'string' && detail.startsWith('Kaizen:')) {
      return detail;
    }
  } catch { /* non-JSON response */ }
  if (response.status === 503) return 'Servidor de IA indisponível (503). Verifique a conexão e a capacidade no painel Sistema.';
  if (response.status === 401 || response.status === 403) return 'Acesso não autorizado. Verifique as configurações de conexão.';
  return 'Não foi possível processar a solicitação (HTTP ' + response.status + ').';
}

export async function* streamChat(
  request: ChatRequest,
  signal?: AbortSignal,
): AsyncGenerator<SSEEvent> {
  if (isCloudflareModel(request.model)) {
    if (request.public_consent !== true) throw new Error('Envio público não autorizado.');
    const prompt = [...request.messages].reverse().find(m => m.role === 'user')?.content;
    const res = await apiFetch('/v1/kaizen/cloudflare/chat', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({prompt, public_consent:true, ...(request.public_history?.length ? {history:request.public_history} : {}), ...(request.public_research ? {research:true,search_consent:true} : {})}), signal,
    });
    if (!res.ok) throw new Error(await chatFailure(res));
    const data = await res.json();
    yield {data: JSON.stringify({choices:[{delta:{content:data.content + (data.finish_reason === 'length' ? '\n\n**Resposta interrompida pelo limite de geração.**' : '')},finish_reason:'stop'}], usage:data.usage, sources:data.sources, searched_at:data.searched_at, telemetry:{engine:'cloudflare'}})};
    return;
  }
  const base = getBase();
  const response = await fetch(`${base}/v1/chat/completions`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json', ...timeZoneHeaders() }),
    body: JSON.stringify(request),
    signal,
  });

  if (!response.ok) {
    throw new Error(await chatFailure(response));
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      let currentEvent: string | undefined;

      for (const line of lines) {
        if (line.startsWith('event: ')) {
          currentEvent = line.slice(7).trim();
        } else if (line.startsWith('data: ')) {
          const data = line.slice(6);
          if (data === '[DONE]') return;
          yield { event: currentEvent, data };
          currentEvent = undefined;
        } else if (line.trim() === '') {
          currentEvent = undefined;
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

export async function* streamResearch(
  query: string,
  model?: string,
  signal?: AbortSignal,
): AsyncGenerator<ResearchEvent> {
  // /api/research is mounted at the server root — strip any trailing /v1
  // from the base so configurations like "http://host:8000/v1" still resolve.
  const base = getBase().replace(/\/v1\/?$/, '');
  const response = await fetch(`${base}/api/research`, {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ query, ...(model ? { model } : {}) }),
    signal,
  });

  if (!response.ok) {
    throw new Error(`Research request failed: ${response.status}`);
  }

  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6);
        if (data === '[DONE]') return;
        try {
          const parsed = JSON.parse(data) as ResearchEvent;
          yield parsed;
          if (parsed.type === 'done') return;
        } catch {
          // skip malformed chunks
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
