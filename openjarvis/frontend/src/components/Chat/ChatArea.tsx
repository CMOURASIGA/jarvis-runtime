import { useRef, useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router';
import { MessageBubble } from './MessageBubble';
import { InputArea } from './InputArea';
import { ConversationActions } from '../Sidebar/ConversationActions';
import { ApprovalBell } from '../ApprovalBell';
import { StreamingDots } from './StreamingDots';
import { useAppStore } from '../../lib/store';
import { shouldAutoplayFinishedReply, useTtsStore } from '../../lib/tts';
import { stripThinkTags } from '../../lib/message-text';
import { PanelRightOpen, PanelRightClose, Database, X } from 'lucide-react';
import './kaizen.css';
import { listConnectors } from '../../lib/connectors-api';
import { apiFetch } from '../../lib/api';
import { isCloudflareModel } from '../../lib/kaizen-cloudflare';

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return 'Bom dia';
  if (hour < 18) return 'Boa tarde';
  return 'Boa noite';
}


function Presence({status,blocked,onModel,compact}:{status:string;blocked:boolean;onModel:()=>void;compact:boolean}) {
  return <section className="kaizen-presence" data-compact={compact} aria-label="Kaizen Presence">
    <div className="presence-stage" aria-hidden="true">
      <div className="presence-sphere"><div className="presence-ribbon"/><div className="presence-ribbon"/><div className="presence-ribbon"/><div className="presence-glint"/></div>
    </div>
    <span className="presence-state" role="status">{status}</span>
    {!compact && <><h1>{getGreeting()}.</h1><p>Estou aqui. Como posso ajudar?</p></>}
    {blocked && <button className="kaizen-control" onClick={onModel}>Escolher modelo compatível</button>}
  </section>;
}

export function ChatArea() {
  const activeId = useAppStore((s) => s.activeId);
  const conversation=useAppStore(s=>s.conversations.find(c=>c.id===s.activeId));
  const sidebarOpen=useAppStore(s=>s.sidebarOpen);
  const setSidebarOpen=useAppStore(s=>s.setSidebarOpen);
  const [manage,setManage]=useState(false);
  const [voiceSession,setVoiceSession]=useState(false);
  const [voiceState,setVoiceState]=useState('idle');
  const onVoiceState=useCallback((live:boolean,state:string)=>{setVoiceSession(live);setVoiceState(state);},[]);
  useEffect(()=>setManage(false),[activeId]);
  const messages = useAppStore((s) => s.messages);
  const streamState = useAppStore((s) => s.streamState);
  const systemPanelOpen = useAppStore((s) => s.systemPanelOpen);
  const toggleSystemPanel = useAppStore((s) => s.toggleSystemPanel);
  const navigate = useNavigate();
  const listRef = useRef<HTMLDivElement>(null);
  const latestAssistantRef = useRef<HTMLDivElement>(null);
  const shouldAutoScroll = useRef(true);
  const wasStreaming = useRef(false);
  const lastScrollTop = useRef(0);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);
  const isCurrentChatStreaming = streamState.isStreaming && streamState.conversationId === activeId;

  // Autoplay: speak a reply once it is finished, never while it streams -- a
  // partial sentence would be synthesized and then cut off by the next chunk.
  // autoSpokenId fences the message so re-renders cannot repeat it.
  const voiceOutputEnabled = useAppStore((s) => s.settings.voiceOutputEnabled);
  const voiceAutoplay = useAppStore((s) => s.settings.voiceAutoplay);
  // Probe the backend as soon as voice output is switched on. Without this the
  // first reply could never autoplay: `available` is only set by ensureHealth,
  // which until now ran solely from the per-message read-aloud button -- and
  // that button does not exist until a reply is already on screen.
  useEffect(() => {
    if (!voiceOutputEnabled) return;
    useTtsStore.getState().ensureHealth();
  }, [voiceOutputEnabled]);

  // Speak on the falling edge of a stream -- the moment a reply finishes -- and
  // never merely because a finished reply happens to be on screen. Opening the
  // app or switching conversations would otherwise read stale history aloud,
  // and browsers block that anyway: playback with no preceding user gesture is
  // rejected outright, so the failure would be silent in both senses.
  const streamingConversationRef = useRef<string | null>(null);
  useEffect(() => {
    const last = messages[messages.length - 1];
    const tts = useTtsStore.getState();
    const justFinished = shouldAutoplayFinishedReply(
      streamingConversationRef.current,
      activeId,
      streamState.isStreaming,
      last,
      tts.autoSpokenId,
    );
    streamingConversationRef.current = isCurrentChatStreaming ? activeId : null;

    if (!justFinished) return;
    if (!voiceOutputEnabled || !voiceAutoplay) return;

    if (!last || last.role !== 'assistant' || activeId === null) return;

    // Model loading may still be in flight when a fast reply completes. Wait
    // for the probe, then confirm that this is still the active finished reply.
    const completedConversationId = activeId;
    const completedMessageId = last.id;
    void tts.ensureHealth().then(() => {
      const app = useAppStore.getState();
      const currentTts = useTtsStore.getState();
      const currentLast = app.messages[app.messages.length - 1];
      if (app.activeId !== completedConversationId || app.streamState.isStreaming) return;
      if (!app.settings.voiceOutputEnabled || !app.settings.voiceAutoplay) return;
      if (currentLast?.id !== completedMessageId || currentTts.available !== true) return;
      if (currentTts.autoSpokenId === completedMessageId) return;

      const text = stripThinkTags(currentLast.content);
      if (!text) return;
      currentTts.markAutoSpoken(completedMessageId);
      void currentTts.speak(completedMessageId, text);
    });
  }, [activeId, messages, streamState.isStreaming, isCurrentChatStreaming, voiceOutputEnabled, voiceAutoplay]);
  const currentStreamContent = isCurrentChatStreaming ? streamState.content : '';

  // Check if any data sources are connected
  const [hasConnectedSources, setHasConnectedSources] = useState<boolean | null>(null);
  const [bannerDismissed, setBannerDismissed] = useState(false);

  useEffect(() => {
    listConnectors()
      .then((list) => setHasConnectedSources(list.some((c) => c.connected)))
      .catch(() => setHasConnectedSources(null));
  }, []);

  useEffect(() => {
    // Sending a message always pins the view to the bottom, even if the
    // user had scrolled up to read earlier messages.
    const justFinished = wasStreaming.current && !isCurrentChatStreaming;
    if (isCurrentChatStreaming && !wasStreaming.current) {
      shouldAutoScroll.current = true;
    }
    wasStreaming.current = isCurrentChatStreaming;
    // Ao terminar, mostre o começo da resposta longa, sem deslocar quem
    // escolheu ler outra parte da conversa durante a geração.
    if (justFinished && shouldAutoScroll.current && listRef.current && latestAssistantRef.current) {
      const list = listRef.current;
      const target = latestAssistantRef.current;
      list.scrollTop += target.getBoundingClientRect().top - list.getBoundingClientRect().top;
      shouldAutoScroll.current = false;
      lastScrollTop.current = list.scrollTop;
      setShowJumpToLatest(list.scrollHeight - list.scrollTop - list.clientHeight > 16);
      return;
    }
    if (shouldAutoScroll.current && listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages, currentStreamContent, isCurrentChatStreaming, voiceSession]);

  const handleScroll = () => {
    if (!listRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = listRef.current;
    const distance = scrollHeight - scrollTop - clientHeight;
    setShowJumpToLatest(distance > 16);
    const scrolledUp = scrollTop < lastScrollTop.current;
    lastScrollTop.current = scrollTop;
    if (scrolledUp && distance >= 1) {
      // Any upward scroll away from the bottom stops autoscroll immediately,
      // so streaming content never fights the user (no jitter). Sub-1px
      // upward movement (elastic bounce settling at the bottom) is ignored.
      shouldAutoScroll.current = false;
    } else if (!scrolledUp) {
      // Re-engage when scrolled back to the bottom. < 2 rather than < 1:
      // at fractional zoom levels the at-bottom residual can reach 1px,
      // which would otherwise leave autoscroll permanently disengaged.
      shouldAutoScroll.current = distance < 2;
    }
  };

  const isEmpty = messages.length === 0 && !isCurrentChatStreaming;

  const PanelIcon = systemPanelOpen ? PanelRightClose : PanelRightOpen;
  const ttsState = useTtsStore((s) => s.state);
  const selectedModel = useAppStore((s) => s.selectedModel);
  const setCommandPaletteOpen = useAppStore((s) => s.setCommandPaletteOpen);
  const [capacity, setCapacity] = useState<{available_gib:number; profile_enabled:boolean; requirements:Record<string,number>} | null>(null);
  const [capacityState, setCapacityState] = useState<'checking'|'ready'|'unavailable'>('checking');
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const refresh = async () => {
      if (document.hidden) return;
      try {
        const response = await apiFetch('/v1/kaizen/capacity', { signal: controller.signal });
        if (!response.ok) throw new Error('Capacity unavailable');
        const data = await response.json();
        if (active) { setCapacity(data); setCapacityState('ready'); }
      } catch { if (active) { setCapacity(null); setCapacityState('unavailable'); } }
    };
    void refresh();
    const timer = setInterval(refresh, 5000);
    document.addEventListener('visibilitychange', refresh);
    return () => { active = false; controller.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', refresh); };
  }, [selectedModel]);
  const required = capacity?.requirements[selectedModel];
  const remote = isCloudflareModel(selectedModel);
  const blocked = !remote && capacity?.profile_enabled && selectedModel && (required == null || capacity.available_gib < required);
  const capacityNotice = blocked ? (required == null ? 'Modelo ainda não homologado para o perfil local.' : 'RAM disponível: ' + capacity!.available_gib.toFixed(2) + ' GiB. Mínimo provisório: ' + required + ' GiB. Libere memória ou escolha outro modelo compatível.') : null;
  const idleStatus = !selectedModel ? 'Selecione um modelo' : remote ? 'Gemma 4 · Cloudflare' : capacityState === 'checking' ? 'Verificando capacidade' : capacityState === 'unavailable' ? 'Capacidade não confirmada' : blocked ? 'Modelo indisponível' : 'Capacidade preliminar disponível';
  const status = voiceState==='recording' ? 'Ouvindo' : voiceState==='transcribing' ? 'Transcrevendo' : ttsState === 'speaking' ? 'Falando' : ttsState === 'loading' || isCurrentChatStreaming ? 'Processando' : idleStatus;
  const orbState = ttsState === 'speaking' ? 'speaking' : isCurrentChatStreaming || ttsState === 'loading' ? 'thinking' : 'idle';

  return (
    <div className="kaizen-chat flex flex-col h-full" data-orb-state={orbState} data-workspace-mode={isEmpty ? "command" : isCurrentChatStreaming ? "execution" : "results"}>
      {/* Toggle bar */}
      <div className="kaizen-top shrink-0">
        <div className="kaizen-brand"><span>KAIZEN</span><small>CONSULT SERVICES</small></div>
        <div className="kaizen-top-actions">
        <button type="button" className="kaizen-control" onClick={() => setCommandPaletteOpen(true)} aria-label="Selecionar modelo de inteligência artificial">{remote ? "Gemma 4 · Cloudflare" : selectedModel || "Selecionar modelo"}</button>
        <ApprovalBell />
        <button
          onClick={toggleSystemPanel}
          className="p-1.5 rounded-md transition-colors cursor-pointer"
          style={{ color: 'var(--color-text-tertiary)' }}
          title={`${systemPanelOpen ? 'Fechar' : 'Abrir'} painel Sistema (Ctrl+I)`}
          aria-label={systemPanelOpen ? 'Fechar painel Sistema' : 'Abrir painel Sistema'}
          aria-expanded={systemPanelOpen}
        >
          <PanelIcon size={16} />
        </button>
        </div>
      </div>

      <div className="kaizen-conversation-bar shrink-0">
        <button type="button" className="kaizen-control" onClick={()=>setSidebarOpen(!sidebarOpen)} aria-expanded={sidebarOpen}>{sidebarOpen?'Fechar conversas':'Abrir conversas'}</button>
        {conversation&&<><span className="kaizen-conversation-title" title={conversation.title}>{conversation.title==='New chat'?'Nova conversa':conversation.title}</span><button type="button" className="kaizen-control" aria-expanded={manage} onClick={()=>setManage(v=>!v)}>{manage?'Fechar opções':'Gerenciar conversa'}</button></>}
      </div>
      {manage&&conversation&&<div className="kaizen-conversation-actions shrink-0"><ConversationActions key={conversation.id} conversation={conversation} locked={streamState.isStreaming} onDone={()=>setManage(false)}/></div>}

      {/* Data sources banner */}
      {!isEmpty && hasConnectedSources === false && !bannerDismissed && (
        <div
          className="mx-4 mb-2 flex items-center gap-3 px-4 py-3 rounded-lg text-sm shrink-0"
          style={{
            background: 'var(--color-accent-subtle)',
            border: '1px solid var(--color-border)',
          }}
        >
          <Database size={16} style={{ color: 'var(--color-accent)', flexShrink: 0 }} />
          <span style={{ color: 'var(--color-text-secondary)', flex: 1 }}>
            Cadastre conhecimento local ou consulte a memória pelo chat. Integrações externas ainda não homologadas.
          </span>
          <button
            onClick={() => navigate('/data-sources')}
            className="px-3 py-1 rounded text-xs font-medium cursor-pointer"
            style={{ background: 'var(--color-accent)', color: 'var(--color-on-accent)', border: 'none' }}
          >
            Abrir memória
          </button>
          <button
            onClick={() => setBannerDismissed(true)}
            className="p-1 rounded cursor-pointer"
            style={{ color: 'var(--color-text-tertiary)', background: 'transparent', border: 'none' }}
          >
            <X size={14} />
          </button>
        </div>
      )}
      <div className="presence-permanent shrink-0" data-expanded={isEmpty}><Presence compact={!isEmpty} status={status} blocked={!!blocked} onModel={()=>setCommandPaletteOpen(true)}/></div>
      <div
        ref={listRef}
        onScroll={handleScroll}
        className={`kaizen-message-scroll overflow-y-auto min-h-0 ${isEmpty ? "shrink-0" : "flex-1"}`}
        aria-label="Mensagens da conversa"
        tabIndex={0}
      >
        <div className="kaizen-workspace">
          {isEmpty ? (
            <div className="kaizen-workspace-intro">
              {capacityNotice && <div className="kaizen-capacity-alert" role="status"><span>{capacityNotice}</span><button className="kaizen-control" onClick={()=>setCommandPaletteOpen(true)}>Escolher modelo</button></div>}
            </div>
          ) : (
          <div className="kaizen-results">
            {capacityNotice && <p role="status" className="text-xs px-3 py-2 mb-3 rounded-lg" style={{color:"var(--color-text-secondary)",border:"1px solid var(--color-border)"}}>{capacityNotice}</p>}
            {messages.map((msg, i) => {
              const isLastAssistant =
                i === messages.length - 1 && msg.role === 'assistant';
              return (
                <div key={msg.id} ref={isLastAssistant ? latestAssistantRef : undefined}>
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  isLive={isLastAssistant && isCurrentChatStreaming}
                />
                </div>
              );
            })}
            {(() => {
              if (!isCurrentChatStreaming || streamState.content !== '') return null;
              // For research messages the ResearchTimeline handles its own
              // pre-content loading state — suppress the generic dots.
              const last = messages[messages.length - 1];
              if (last?.role === 'assistant' && last.isResearch) return null;
              return (
                <div className="flex justify-start mb-4">
                  <StreamingDots phase={streamState.phase} />
                </div>
              );
            })()}
          </div>
        )}
        </div>
      </div>
      {!isEmpty && showJumpToLatest && <button type="button" className="kaizen-scroll-latest" onClick={() => {
        const list = listRef.current;
        if (!list) return;
        shouldAutoScroll.current = true;
        list.scrollTop = list.scrollHeight;
        lastScrollTop.current = list.scrollTop;
        setShowJumpToLatest(false);
      }}>Ir para o final da conversa</button>}
      <InputArea onVoiceState={onVoiceState} voiceBlocked={!!blocked || !selectedModel || (!remote && capacityState !== "ready")} />
    </div>
  );
}
