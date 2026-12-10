import { ChatArea } from '../components/Chat/ChatArea';
import { SystemPanel } from '../components/Chat/SystemPanel';
import { useAppStore } from '../lib/store';

export function ChatPage() {
  const systemPanelOpen = useAppStore((s) => s.systemPanelOpen);
  const close = useAppStore(s=>s.setSystemPanelOpen);

  return (
    <div className="flex h-full overflow-hidden relative">
      <div className="flex-1 min-w-0">
        <ChatArea />
      </div>
      {systemPanelOpen && <><button type="button" aria-label="Fechar painel Sistema" onClick={()=>close(false)} className="absolute inset-0 bg-black/40 z-30 md:hidden"/><div className="absolute right-0 top-0 bottom-0 z-40 md:relative md:z-auto h-full max-w-full"><SystemPanel /></div></>}
    </div>
  );
}
