import { useState, useRef, useCallback, useEffect } from 'react';
import { Send, Square, Paperclip, Search, Mic } from 'lucide-react';
import { toast } from 'sonner';
import { useAppStore, generateId } from '../../lib/store';
import { streamChat, streamResearch } from '../../lib/sse';
import { isCloudflareModel, requiresPublicResearch, refersToPrevious, isSystemPanelCommand, approvedPublicHistory, approvePublicRequest } from '../../lib/kaizen-cloudflare';
import { fetchSavings } from '../../lib/api';
import { listConnectors, getSyncStatus } from '../../lib/connectors-api';
import { serializeToolCallArguments } from '../../lib/tool-call';
import {
  audioFromCompletionChunk,
  engineFromCompletionChunk,
  resolveChatEngine,
} from '../../lib/chat-telemetry';
import { MemoryChatPanel } from './MemoryChatPanel';
import { memoryCommand,learningHint,type MemoryDraft } from '../../lib/kaizen-memory-chat';
import { MicButton } from './MicButton';
import { useSpeech } from '../../hooks/useSpeech';
import { useTtsStore } from '../../lib/tts';
import type {
  ChatMessage,
  MessageTelemetry,
  ResearchSearchTrace,
  ResearchSource,
  TokenUsage,
  ToolCallInfo,
} from '../../types';

// While Deep Research is toggled on, poll connected sources for sync
// progress so we can surface "Searching over N items — sync in progress"
// next to the toggle. Polling is gated on `enabled` so toggling DR off
// stops the network chatter immediately.
function useResearchCorpusSync(enabled: boolean): {
  syncing: boolean;
  itemsSynced: number;
} {
  const [state, setState] = useState({ syncing: false, itemsSynced: 0 });

  useEffect(() => {
    if (!enabled) {
      setState({ syncing: false, itemsSynced: 0 });
      return;
    }
    let cancelled = false;

    const poll = async () => {
      try {
        const list = await listConnectors();
        const connected = list.filter((c) => c.connected);
        if (connected.length === 0) {
          if (!cancelled) setState({ syncing: false, itemsSynced: 0 });
          return;
        }
        const results = await Promise.all(
          connected.map(async (c) => {
            try {
              return await getSyncStatus(c.connector_id);
            } catch {
              return null;
            }
          }),
        );
        let syncing = false;
        let itemsSynced = 0;
        for (const r of results) {
          if (!r) continue;
          if (r.state === 'syncing') syncing = true;
          itemsSynced += r.items_synced ?? 0;
        }
        if (!cancelled) setState({ syncing, itemsSynced });
      } catch {
        // Network blip — leave previous state intact.
      }
    };

    poll();
    const interval = setInterval(poll, 5000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [enabled]);

  return state;
}

export function InputArea({voiceBlocked=false,onVoiceState}:{voiceBlocked?:boolean;onVoiceState?:(live:boolean,state:string)=>void} = {}) {
  const [live,setLive]=useState(false);
  const [optionsOpen,setOptionsOpen]=useState(false);
  const [publicSession,setPublicSession]=useState(false);
  const [consent,setConsent]=useState<{message:string;resolve:(ok:boolean)=>void}|null>(null);
  const consentRef=useRef<((ok:boolean)=>void)|null>(null);
  const settleConsent=(ok:boolean)=>{const resolve=consentRef.current;consentRef.current=null;setConsent(null);resolve?.(ok);};
  useEffect(()=>()=>{consentRef.current?.(false);consentRef.current=null;},[]);
  const liveRef=useRef(false);
  const turnRef=useRef(false);
  const [liveStatus,setLiveStatus]=useState('');
  const liveGeneration=useRef(0);
  const [input, setInput] = useState('');
  const [memoryDraft,setMemoryDraft]=useState<MemoryDraft|null>(null);
  const [includePublicContext, setIncludePublicContext] = useState(false);
  const [publicResearch, setPublicResearch] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const activeId = useAppStore((s) => s.activeId);
  useEffect(()=>{setMemoryDraft(null);consentRef.current?.(false);consentRef.current=null;setConsent(null);},[activeId]);
  const selectedModel = useAppStore((s) => s.selectedModel);
  const streamState = useAppStore((s) => s.streamState);
  const messages = useAppStore((s) => s.messages);
  const speechEnabled = useAppStore((s) => s.settings.speechEnabled);
  const maxTokens = useAppStore((s) => s.settings.maxTokens);
  const temperature = useAppStore((s) => s.settings.temperature);
  const createConversation = useAppStore((s) => s.createConversation);
  const addMessage = useAppStore((s) => s.addMessage);
  const updateLastAssistant = useAppStore((s) => s.updateLastAssistant);
  const setStreamState = useAppStore((s) => s.setStreamState);
  const resetStream = useAppStore((s) => s.resetStream);
  const modelLoading = useAppStore((s) => s.modelLoading);
  const deepResearch = useAppStore((s) => s.deepResearch);
  const setDeepResearch = useAppStore((s) => s.setDeepResearch);
  const remote = isCloudflareModel(selectedModel);
  const corpusSync = useResearchCorpusSync(deepResearch && !remote);
  useEffect(() => { if (remote && deepResearch) setDeepResearch(false); }, [remote, deepResearch, setDeepResearch]);
  const isCurrentChatStreaming = streamState.isStreaming && streamState.conversationId === activeId;

  const {
    state: speechState,
    error: speechError,
    available: speechAvailable,
    startRecording,
    stopRecording,
    discard,
  } = useSpeech();

  useEffect(()=>{onVoiceState?.(live,speechState);},[onVoiceState,live,speechState]);

  // Abort in-flight stream when the user switches models mid-generation.
  // This prevents errors from trying to continue a stream with a stale model.
  const prevModelRef = useRef(selectedModel);
  useEffect(() => {
    if (prevModelRef.current !== selectedModel && streamState.isStreaming) {
      abortRef.current?.abort();
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      resetStream();
      abortRef.current = null;
    }
    prevModelRef.current = selectedModel;
  }, [selectedModel, streamState.isStreaming, resetStream]);

  const micDisabled = live || !!consent || !!memoryDraft || !speechEnabled || !speechAvailable || streamState.isStreaming;
  const micReason: 'not-enabled' | 'no-backend' | 'streaming' | undefined =
    !speechEnabled ? 'not-enabled'
    : !speechAvailable ? 'no-backend'
    : streamState.isStreaming ? 'streaming'
    : undefined;

  useEffect(() => {
    if (speechError) {
      toast.error(speechError, { duration: 8000 });
    }
  }, [speechError]);

  const handleMicClick = useCallback(async () => {
    if (speechState === 'recording') {
      try {
        const text = await stopRecording();
        if (text) {
          setInput((prev) => (prev ? prev + ' ' + text : text));
        }
      } catch {
        // Error is captured in useSpeech
      }
    } else {
      await startRecording();
    }
  }, [speechState, startRecording, stopRecording]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 200) + 'px';
  }, [input]);

  const stopStreaming = useCallback(() => {
    abortRef.current?.abort();
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    resetStream();
  }, [resetStream]);

  const sendMessage = useCallback(async (spoken?: string) => {
    if(consentRef.current)return;
    const requestConversation=useAppStore.getState().activeId;
    const requestGeneration=liveGeneration.current;
    const content = (spoken ?? input).trim();
    if (!content || useAppStore.getState().streamState.isStreaming || memoryDraft) return;
    const command=memoryCommand(content);
    if(command){setMemoryDraft(command);setInput('');return;}
    if (isSystemPanelCommand(content)) {
      useAppStore.getState().setSystemPanelOpen(true);
      setInput('');
      toast.success('Painel Sistema aberto localmente, sem consumo de IA.');
      return;
    }
    if (!selectedModel) {
      toast.error('Pick a model first (⌘K)');
      return;
    }

    const remoteRequest = isCloudflareModel(selectedModel);
    let publicHistory: Array<{role:string;content:string}> = [];
    const researchRequested = remoteRequest && (publicResearch || requiresPublicResearch(content));
    if (remoteRequest) {
      if (deepResearch) { toast.error('Pesquisa e agentes indisponíveis no piloto remoto.'); return; }
      if (content.length > 4000) { toast.error('Limite de 4.000 caracteres para pergunta pública.'); return; }
      const followUp = refersToPrevious(content);
      if (includePublicContext || followUp) {
        publicHistory = approvedPublicHistory(useAppStore.getState().messages);
        if (!publicHistory.length) {
          toast.error('Não há contexto público autorizado nesta conversa. Abra a conversa anterior ou reformule a pergunta completa.');
          return;
        }
      }
      let approved=false;
      if(publicSession && !researchRequested && !publicHistory.length){approved=true;}else{
        let message='';approvePublicRequest(content,publicHistory,researchRequested,m=>{message=m;return false;});
        approved=await new Promise<boolean>(resolve=>{consentRef.current=resolve;setConsent({message,resolve});});
      }
      if (!approved || useAppStore.getState().selectedModel!==selectedModel || useAppStore.getState().activeId!==requestConversation || (spoken!==undefined && (!liveRef.current || liveGeneration.current!==requestGeneration))) {
        toast.info('Envio cancelado. Nenhuma solicitação foi enviada.');
        return;
      }
    }
    if(useAppStore.getState().activeId!==requestConversation || useAppStore.getState().streamState.isStreaming)return;
    setInput('');

    let convId = requestConversation;
    if (!convId) {
      convId = createConversation(selectedModel);
    }

    const userMsg: ChatMessage = {
      id: generateId(),
      role: 'user',
      content,
      timestamp: Date.now(),
      publicCloudApproved: remoteRequest || undefined,
    };
    addMessage(convId, userMsg);

    // Build API messages before adding assistant placeholder
    const currentMessages = useAppStore.getState().messages;
    const apiMessages = currentMessages.map((m) => ({
      role: m.role,
      content: m.content,
    }));

    const assistantMsg: ChatMessage = {
      id: generateId(),
      role: 'assistant',
      content: '',
      timestamp: Date.now(),
      isResearch: deepResearch || undefined,
    };
    addMessage(convId, assistantMsg);

    // Start streaming
    const startTime = Date.now();
    const timer = setInterval(() => {
      setStreamState({ elapsedMs: Date.now() - startTime });
    }, 100);
    timerRef.current = timer;

    const controller = new AbortController();
    abortRef.current = controller;

    let accumulatedContent = '';
    let replySucceeded=true;
    let usage: TokenUsage | undefined;
    let complexity: { score: number; tier: string; suggested_max_tokens: number } | undefined;
    let audioMeta: { url: string } | undefined;
    let routedEngine: string | undefined;
    let searchedAt: string | undefined;
    const toolCalls: ToolCallInfo[] = [];
    const researchTraces: ResearchSearchTrace[] = [];
    const researchSourcesByRef = new Map<number, ResearchSource>();
    const flushSources = () =>
      Array.from(researchSourcesByRef.values()).sort((a, b) => a.ref - b.ref);
    let lastFlush = 0;
    let ttftMs: number | undefined;

    setStreamState({
      conversationId: convId,
      isStreaming: true,
      phase: deepResearch ? 'Researching...' : 'Generating...',
      elapsedMs: 0,
      activeToolCalls: [],
      content: '',
    });
    useAppStore.getState().addLogEntry({
      timestamp: Date.now(),
      level: 'info',
      category: 'chat',
      message: deepResearch
        ? `Research: "${content.slice(0, 80)}${content.length > 80 ? '...' : ''}"`
        : `Request: "${content.slice(0, 80)}${content.length > 80 ? '...' : ''}" → ${selectedModel}`,
    });

    try {
      if (deepResearch) {
        for await (const ev of streamResearch(
          content,
          selectedModel,
          controller.signal,
        )) {
          if (ev.type === 'search_call') {
            const trace: ResearchSearchTrace = {
              id: generateId(),
              query: ev.arguments?.query ?? '',
              person: ev.arguments?.person,
              timeRange: ev.arguments?.time_range,
              status: 'pending',
            };
            researchTraces.push(trace);
            setStreamState({ phase: `Searching: ${trace.query}` });
            updateLastAssistant(
              convId,
              accumulatedContent,
              undefined,
              undefined,
              undefined,
              undefined,
              [...researchTraces],
              flushSources(),
            );
            useAppStore.getState().addLogEntry({
              timestamp: Date.now(),
              level: 'info',
              category: 'tool',
              message: `Search: "${trace.query}"${trace.person ? ` (person: ${trace.person})` : ''}`,
            });
          } else if (ev.type === 'search_result') {
            const pending = [...researchTraces].reverse().find((t) => t.status === 'pending');
            if (pending) {
              pending.status = 'complete';
              pending.numHits = ev.num_hits;
              pending.topTitles = ev.top_titles;
            }
            if (ev.sources) {
              for (const src of ev.sources) {
                if (src && typeof src.ref === 'number' && !researchSourcesByRef.has(src.ref)) {
                  researchSourcesByRef.set(src.ref, src);
                }
              }
            }
            updateLastAssistant(
              convId,
              accumulatedContent,
              undefined,
              undefined,
              undefined,
              undefined,
              [...researchTraces],
              flushSources(),
            );
          } else if (ev.type === 'synthesis') {
            if (!ttftMs) ttftMs = Date.now() - startTime;
            accumulatedContent += ev.text;
            setStreamState({ content: accumulatedContent, phase: '' });
            const now = Date.now();
            if (now - lastFlush >= 80) {
              updateLastAssistant(
                convId,
                accumulatedContent,
                undefined,
                undefined,
                undefined,
                undefined,
                [...researchTraces],
                flushSources(),
              );
              lastFlush = now;
            }
          } else if (ev.type === 'system_metrics') {
            // Live GPU sample — feed straight to the System panel so Power
            // (W) and Energy (kJ) tick up in real time as the agent runs.
            useAppStore.getState().setLiveEnergy({
              power_w: ev.power_w,
              energy_j: ev.energy_j,
              duration_s: ev.duration_s,
            });
          } else if (ev.type === 'error') {
            // Backend setup/worker failure (Ollama down, planner model
            // missing, KnowledgeStore locked, etc.). Without surfacing the
            // message, the user sees only the generic "No response was
            // generated" fallback and has no way to self-diagnose.
            const msg = ev.message || 'Research failed (no detail provided)';
            accumulatedContent = accumulatedContent
              ? `${accumulatedContent}\n\n**Research stopped:** ${msg}`
              : `**Research failed:** ${msg}`;
            setStreamState({ content: accumulatedContent, phase: '' });
            useAppStore.getState().addLogEntry({
              timestamp: Date.now(),
              level: 'error',
              category: 'chat',
              message: `Deep Research error: ${msg}`,
            });
            toast.error(msg, { duration: 8000 });
          } else if (ev.type === 'done') {
            if (ev.usage) {
              usage = {
                prompt_tokens: ev.usage.prompt_tokens ?? 0,
                completion_tokens: ev.usage.completion_tokens ?? 0,
                total_tokens:
                  ev.usage.total_tokens ??
                  (ev.usage.prompt_tokens ?? 0) +
                    (ev.usage.completion_tokens ?? 0),
              };
              // Optimistically roll this research turn into the session
              // counters so the Session panel updates the moment the
              // stream finishes, regardless of how /v1/savings aggregates
              // research telemetry server-side.
              useAppStore.getState().incrementSavings(usage);
            }
            // Hold the final live numbers visible for a beat so the panel
            // doesn't flash to 0 between the SSE close and the next
            // /v1/telemetry/energy poll picking up the persisted record.
            window.setTimeout(() => {
              useAppStore.getState().setLiveEnergy(null);
            }, 1500);
            break;
          }
        }
      } else {
      for await (const sseEvent of streamChat(
        { model: selectedModel, messages: apiMessages, stream: true, temperature, max_tokens: maxTokens, public_consent: remoteRequest ? true : undefined, public_history: remoteRequest ? publicHistory : undefined, public_research: researchRequested },
        controller.signal,
      )) {
        const eventName = sseEvent.event;

        if (eventName === 'agent_turn_start') {
          setStreamState({ phase: 'Agent thinking...' });
        } else if (eventName === 'inference_start') {
          setStreamState({ phase: 'Generating...' });
          useAppStore.getState().addLogEntry({
            timestamp: Date.now(), level: 'info', category: 'chat',
            message: `Generating with ${selectedModel}...`,
          });
        } else if (eventName === 'tool_call_start') {
          try {
            const data = JSON.parse(sseEvent.data);
            const tc: ToolCallInfo = {
              id: generateId(),
              tool: data.tool,
              arguments: serializeToolCallArguments(data.arguments),
              status: 'running',
            };
            toolCalls.push(tc);
            setStreamState({
              phase: `Calling ${data.tool}...`,
              activeToolCalls: [...toolCalls],
            });
            updateLastAssistant(convId, accumulatedContent, [...toolCalls]);
            useAppStore.getState().addLogEntry({
              timestamp: Date.now(), level: 'info', category: 'tool',
              message: `Calling ${data.tool}(${serializeToolCallArguments(data.arguments)})`,
            });
          } catch {}
        } else if (eventName === 'tool_call_end') {
          try {
            const data = JSON.parse(sseEvent.data);
            const tc = toolCalls.find(
              (t) => t.tool === data.tool && t.status === 'running',
            );
            if (tc) {
              tc.status = data.success ? 'success' : 'error';
              tc.latency = data.latency;
              tc.result = data.result;
            }
            setStreamState({
              phase: 'Generating...',
              activeToolCalls: [...toolCalls],
            });
            updateLastAssistant(convId, accumulatedContent, [...toolCalls]);
          } catch {}
        } else {
          try {
            const data = JSON.parse(sseEvent.data);
            const delta = data.choices?.[0]?.delta;
            if (data.usage) usage = data.usage;
            if (remoteRequest && Array.isArray(data.sources)) for (const src of data.sources) if (typeof src.ref === 'number') researchSourcesByRef.set(src.ref,src);
            if (remoteRequest && typeof data.searched_at === 'string') searchedAt = data.searched_at;
            if (data.complexity) complexity = data.complexity;
            audioMeta = audioFromCompletionChunk(data) ?? audioMeta;
            routedEngine = engineFromCompletionChunk(data) ?? routedEngine;
            if (delta?.content) {
              if (!ttftMs) ttftMs = Date.now() - startTime;
              accumulatedContent += delta.content;
              setStreamState({ content: accumulatedContent, phase: '' });

              const now = Date.now();
              if (now - lastFlush >= 80) {
                updateLastAssistant(
                  convId,
                  accumulatedContent,
                  toolCalls.length > 0 ? [...toolCalls] : undefined,
                );
                lastFlush = now;
              }
            }
            if (data.choices?.[0]?.finish_reason === 'stop') break;
          } catch {}
        }
      }
      }
    } catch (err: any) {
      replySucceeded=false;
      if (err.name === 'AbortError') {
        // User cancelled or model switch — keep whatever was accumulated
        if (!accumulatedContent) accumulatedContent = remoteRequest ? 'Exibição interrompida. A Cloudflare pode concluir e contabilizar a solicitação já enviada.' : 'Geração interrompida.';
      } else {
        const errMsg = err?.message || String(err);
        accumulatedContent =
          accumulatedContent || `Não consegui processar a solicitação. ${errMsg}`;
        useAppStore.getState().addLogEntry({
          timestamp: Date.now(), level: 'error', category: 'chat',
          message: `Stream error: ${errMsg}`,
        });
      }
      // If we tore out mid-research, make sure the live System panel
      // numbers don't get stuck on the last sample.
      useAppStore.getState().setLiveEnergy(null);
    } finally {
      if (!accumulatedContent) {
        replySucceeded=false;
        accumulatedContent = 'Nenhuma resposta foi gerada. Verifique a disponibilidade do modelo e tente novamente.';
      }
      const totalMs = Date.now() - startTime;
      const appState = useAppStore.getState();
      const selectedOwner = appState.models.find((m) => m.id === selectedModel)?.owned_by;
      const engineLabel = remoteRequest ? 'cloudflare' : resolveChatEngine({
        routedEngine,
        serverEngine: appState.serverInfo?.engine,
        selectedModel,
        selectedOwner,
      });
      const telemetry: MessageTelemetry = {
        engine: engineLabel,
        model_id: selectedModel,
        searched_at: searchedAt,
        total_ms: totalMs,
        ttft_ms: ttftMs,
        tokens_per_sec: usage?.completion_tokens
          ? usage.completion_tokens / (totalMs / 1000)
          : undefined,
        complexity_score: complexity?.score,
        complexity_tier: complexity?.tier,
        suggested_max_tokens: complexity?.suggested_max_tokens,
      };
      // audioMeta comes from the completion itself, above: the server sets it
      // only when this run produced audio.

      updateLastAssistant(
        convId,
        accumulatedContent,
        toolCalls.length > 0 ? toolCalls : undefined,
        usage,
        telemetry,
        audioMeta,
        researchTraces.length > 0 ? researchTraces : undefined,
        researchSourcesByRef.size > 0 ? flushSources() : undefined,
      );
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      if(spoken!==undefined)useTtsStore.getState().markAutoSpoken(assistantMsg.id);
      resetStream();
      useAppStore.getState().addLogEntry({
        timestamp: Date.now(), level: 'info', category: 'chat',
        message: `Response: ${accumulatedContent.length} chars`,
      });
      abortRef.current = null;

      // Research path updates session counters optimistically from the
      // `done` event's usage payload — re-fetching here would overwrite
      // it with a potentially stale snapshot if the server's research
      // telemetry hasn't been merged into /v1/savings yet.
      if (!deepResearch) {
        fetchSavings()
          .then((data) => useAppStore.getState().setSavings(data))
          .catch(() => {});
      }
    }
    return replySucceeded&&!controller.signal.aborted?{conversationId:convId,messageId:assistantMsg.id}:undefined;
  }, [
    input,
    publicSession,
    activeId,
    selectedModel,
    streamState.isStreaming,
    createConversation,
    addMessage,
    updateLastAssistant,
    setStreamState,
    resetStream,
    deepResearch,
    temperature,
    maxTokens,
    includePublicContext,
    publicResearch,
    memoryDraft,
  ]);

  // Live mode uses the same send path, including per-request public consent.
  const sendRef=useRef(sendMessage);
  sendRef.current=sendMessage;
  const stopLive=useCallback(()=>{
    consentRef.current?.(false);consentRef.current=null;setConsent(null);
    liveGeneration.current++;
    if(turnRef.current)abortRef.current?.abort();
    liveRef.current=false;
    turnRef.current=false;
    setLive(false);
    setLiveStatus('');
    discard();
    document.documentElement.style.removeProperty('--kaizen-mic-level');
    useTtsStore.getState().stop();
  },[discard]);
  const stopLiveRef=useRef(stopLive);
  stopLiveRef.current=stopLive;
  useEffect(()=>()=>{if(liveRef.current)stopLiveRef.current();},[]);
  useEffect(()=>{setPublicSession(false);consentRef.current?.(false);consentRef.current=null;setConsent(null);if(liveRef.current)stopLive();},[selectedModel,stopLive]);
  useEffect(()=>{if(liveRef.current && (voiceBlocked || memoryDraft || deepResearch))stopLive();},[voiceBlocked,memoryDraft,deepResearch,stopLive]);
  useEffect(()=>{
    const onHide=()=>{if(document.hidden&&liveRef.current)stopLive();};
    document.addEventListener('visibilitychange',onHide);
    return ()=>document.removeEventListener('visibilitychange',onHide);
  },[stopLive]);
  const voiceConversation=useRef(activeId);
  useEffect(()=>{
    if(liveRef.current && voiceConversation.current!==activeId){
      if(voiceConversation.current===null && turnRef.current)voiceConversation.current=activeId;
      else stopLive();
    }
  },[activeId,stopLive]);
  const listenRef=useRef<()=>Promise<void>>(async()=>{});
  listenRef.current=async()=>{
    if(!liveRef.current || turnRef.current)return;
    const mine=liveGeneration.current;
    setLiveStatus('Preparando microfone');
    await startRecording({
      onLevel:level=>{if(mine===liveGeneration.current)document.documentElement.style.setProperty('--kaizen-mic-level',String(level));},
      onEnd:()=>{if(mine===liveGeneration.current){stopLive();toast.info('Sessão de voz encerrada.');}},
      onText:async(text)=>{
        if(!liveRef.current||mine!==liveGeneration.current)return;
        if(!text){stopLive();return;}
        turnRef.current=true;
        setInput(text);
        setLiveStatus('Processando');
        try{
          const result=await sendRef.current(text);
          if(!liveRef.current||mine!==liveGeneration.current)return;
          const after=useAppStore.getState().messages;
          const last=after[after.length-1];
          if(!result||useAppStore.getState().activeId!==result.conversationId||!last||last.role!=='assistant'||last.id!==result.messageId||!last.content.trim()){
            stopLive();return;
          }
          const tts=useTtsStore.getState();
          tts.markAutoSpoken(last.id);
          setLiveStatus('Preparando voz');
          await tts.speak(last.id,last.content);
          if(!liveRef.current||mine!==liveGeneration.current)return;
          await new Promise<void>(resolve=>{
            const off=useTtsStore.subscribe(s=>{if(s.state==='idle'){off();resolve();}});
            if(useTtsStore.getState().state==='idle'){off();resolve();}
          });
          if(!liveRef.current||mine!==liveGeneration.current)return;
          if(useTtsStore.getState().error){stopLive();toast.error('Falha na reprodução de voz.');return;}
          turnRef.current=false;
          void listenRef.current();
        }catch{if(mine===liveGeneration.current){stopLive();toast.error('Sessão de voz interrompida.');}}
      }
    });
  };
  const toggleLive=async()=>{
    if(liveRef.current){stopLive();return;}
    if(voiceBlocked||!speechAvailable||!selectedModel||streamState.isStreaming||consentRef.current||memoryDraft||deepResearch||input.trim()||speechState!=='idle')return;
    if(useTtsStore.getState().state!=='idle'){toast.info('Aguarde o término da reprodução atual.');return;}
    const mine=++liveGeneration.current;
    voiceConversation.current=useAppStore.getState().activeId;
    liveRef.current=true;
    setLive(true);
    setLiveStatus('Verificando voz');
    await useTtsStore.getState().ensureHealth();
    if(!liveRef.current||mine!==liveGeneration.current)return;
    if(useTtsStore.getState().available!==true){stopLive();toast.error('Síntese de voz local indisponível.');return;}
    void listenRef.current();
  };
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if(!live&&!consentRef.current)void sendMessage();
    }
  };

  return (
    <div data-kaizen-live={live} data-kaizen-speech={speechState} className="kaizen-composer px-4 pb-4 pt-2" style={{ maxWidth: 'var(--chat-max-width)', margin: '0 auto', width: '100%' }}>
      <div className="kaizen-composer-toolbar">
      <div className="presence-voice-bar"><button type="button" className="presence-live-button" aria-pressed={live} disabled={!live&&(voiceBlocked||!speechAvailable||streamState.isStreaming||!!consent||!!memoryDraft||deepResearch||!!input.trim()||speechState!=='idle')} onClick={()=>void toggleLive()}><Mic size={18}/>{live?"Encerrar conversa ao vivo":"Conversar ao vivo"}</button>{live&&<span role="status" className="text-sm">{speechState==="transcribing"?"Transcrevendo":speechState==="recording"?"Ouvindo":consent?"Aguardando autorização":liveStatus}</span>}{!live&&voiceBlocked&&<span className="text-xs">Selecione um modelo disponível para conversar.</span>}</div>
      <div className="presence-utility-row"><button type="button" className="kaizen-control" aria-expanded={optionsOpen} onClick={()=>setOptionsOpen(v=>!v)}>Memória e opções</button>{remote&&<span className="text-xs">Cloudflare · {publicSession?'sessão pública autorizada':'autorização por pergunta'}</span>}{remote&&publicSession&&<button className="kaizen-control" onClick={()=>setPublicSession(false)}>Revogar</button>}</div>
      </div>
      {consent && <section className="presence-consent" role="dialog" aria-label="Autorizar processamento externo"><strong>Processamento externo</strong><p className="text-sm whitespace-pre-wrap">{consent.message}</p><div className="flex flex-wrap gap-2"><button className="kaizen-control" onClick={()=>settleConsent(true)}>Autorizar pergunta</button><button className="kaizen-control" onClick={()=>settleConsent(false)}>Cancelar</button></div></section>}
      <fieldset disabled={live} hidden={!optionsOpen && !memoryDraft && !learningHint(input)} className="presence-options mb-2 flex flex-col gap-1 min-w-0">
        {remote && <label className="text-xs"><input type="checkbox" checked={publicSession} onChange={e=>setPublicSession(e.target.checked)}/> Autorizo nesta sessão somente perguntas públicas, sem dados pessoais ou sigilosos. Histórico e pesquisa externa exigem aprovação específica.</label>}
        {!memoryDraft&&<div className="flex flex-wrap gap-2"><button type="button" className="kaizen-control" disabled={streamState.isStreaming} onClick={()=>{setMemoryDraft({scope:'personal',mode:'lookup',text:input.trim()});setInput('');}}>Consultar ou salvar na memória</button>{messages.length>0&&messages[messages.length-1].role==='assistant'&&<button type="button" className="kaizen-control" disabled={streamState.isStreaming||!!input.trim()} onClick={()=>setMemoryDraft({scope:'personal',mode:'save',text:messages[messages.length-1].content.slice(0,16000)})}>Salvar última resposta na memória</button>}</div>}
        {!memoryDraft&&learningHint(input)&&<div className="hud-panel p-2 flex flex-wrap items-center gap-2 text-xs"><span>Possível aprendizagem identificada localmente. Você pode revisar ou enviar a mensagem normalmente.</span><button type="button" className="kaizen-control" disabled={streamState.isStreaming} onClick={()=>{const hint=learningHint(input);if(hint)setMemoryDraft(hint);}}>Revisar sugestão de aprendizagem</button></div>}
        {memoryDraft&&<MemoryChatPanel draft={memoryDraft} onClose={()=>setMemoryDraft(null)}/>}
        {remote && <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs"><span>Cloudflare · somente conteúdo público</span><label><input type="checkbox" checked={includePublicContext} onChange={e=>setIncludePublicContext(e.target.checked)} disabled={streamState.isStreaming}/> Incluir contexto público anterior</label><label><input type="checkbox" checked={publicResearch} onChange={e=>setPublicResearch(e.target.checked)} disabled={streamState.isStreaming}/> Pesquisar na web (You.com)</label></div>}
        {!remote && <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setDeepResearch(!deepResearch)}
            disabled={streamState.isStreaming || remote}
            aria-pressed={deepResearch && !remote}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs transition-colors cursor-pointer disabled:cursor-default disabled:opacity-50"
            style={{
              background: deepResearch ? 'var(--color-accent-subtle)' : 'transparent',
              border: `1px solid ${deepResearch ? 'var(--color-accent)' : 'var(--color-border)'}`,
              color: deepResearch ? 'var(--color-accent)' : 'var(--color-text-tertiary)',
            }}
            title={deepResearch ? 'Deep Research: on' : 'Deep Research: off'}
          >
            <Search size={12} />
            Pesquisa aprofundada
          </button>
        </div>}
        {deepResearch && corpusSync.syncing && corpusSync.itemsSynced > 0 && (
          <div
            className="text-[11px] leading-snug"
            style={{ color: 'var(--color-text-tertiary)' }}
          >
            Searching over{' '}
            <span key={corpusSync.itemsSynced} className="sync-bump" style={{ color: 'var(--color-text-secondary)' }}>
              {corpusSync.itemsSynced.toLocaleString()}
            </span>{' '}
            items — sync in progress, results will improve as more data is indexed.
          </div>
        )}
      </fieldset>
      <div
        className="flex items-center gap-2 rounded-2xl px-4 py-3 transition-shadow"
        style={{
          background: 'var(--color-input-bg)',
          border: '1px solid var(--color-input-border)',
          boxShadow: 'var(--shadow-sm)',
        }}
      >
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={selectedModel ? 'Escreva ou fale com o Kaizen...' : 'Selecione um modelo (Ctrl+K)...'}
          rows={1}
          className="flex-1 bg-transparent outline-none resize-none text-sm leading-relaxed"
          style={{ color: 'var(--color-text)', maxHeight: '200px' }}
          disabled={live || !!consent || streamState.isStreaming || modelLoading || !!memoryDraft}
        />
        {isCurrentChatStreaming ? (
          <button
            onClick={live ? stopLive : stopStreaming}
            className="p-2 rounded-xl transition-colors shrink-0 cursor-pointer"
            style={{ background: 'var(--color-error)', color: 'var(--color-on-accent)' }}
            title="Interromper resposta"
          >
            <Square size={16} />
          </button>
        ) : (
          <div className="flex items-center gap-1">
            <MicButton
              state={speechState}
              onClick={handleMicClick}
              disabled={micDisabled}
              reason={micReason}
            />
            <button
              onClick={()=>void sendMessage()}
              disabled={live || !!consent || !!memoryDraft || streamState.isStreaming || !input.trim() || modelLoading || (!selectedModel && !isSystemPanelCommand(input) && !memoryCommand(input))}
              title={selectedModel ? 'Enviar mensagem' : 'Selecione um modelo'}
              className="p-2 rounded-xl transition-colors shrink-0 cursor-pointer disabled:opacity-30 disabled:cursor-default"
              style={{
                background: input.trim() ? 'var(--color-accent)' : 'var(--color-bg-tertiary)',
                color: input.trim() ? 'var(--color-on-accent)' : 'var(--color-text-tertiary)',
              }}
            >
              <span className="inline-flex items-center gap-2"><Send size={16} /> <span className="hidden sm:inline">Enviar</span></span>
            </button>
          </div>
        )}
      </div>
      <div className="flex items-center justify-center mt-2 text-[11px]" style={{ color: 'var(--color-text-tertiary)' }}>
        <span>
          <kbd className="font-mono">Enter</kbd> para enviar &middot;{' '}
          <kbd className="font-mono">Shift+Enter</kbd> para nova linha
        </span>
      </div>
    </div>
  );
}
