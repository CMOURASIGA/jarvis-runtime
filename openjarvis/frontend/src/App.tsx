import { useEffect, useState, useCallback, lazy, Suspense } from 'react';
import { Routes, Route, Link } from 'react-router';
import { Layout } from './components/Layout';
import { ChatPage } from './pages/ChatPage';
const DashboardPage = lazy(() => import('./pages/DashboardPage').then(m => ({ default: m.DashboardPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then(m => ({ default: m.SettingsPage })));
const KaizenGuidePage = lazy(() => import('./pages/KaizenGuidePage').then(m => ({ default: m.KaizenGuidePage })));
const KaizenAutomationsPage = lazy(() => import('./pages/KaizenAutomationsPage').then(m => ({ default: m.KaizenAutomationsPage })));
const KaizenTasksPage = lazy(() => import('./pages/KaizenTasksPage').then(m => ({ default: m.KaizenTasksPage })));
const KaizenAgentsPage = lazy(() => import('./pages/KaizenAgentsPage').then(m => ({ default: m.KaizenAgentsPage })));
const KaizenKnowledgePage = lazy(() => import('./pages/KaizenKnowledgePage').then(m => ({ default: m.KaizenKnowledgePage })));
const LogsPage = lazy(() => import('./pages/LogsPage').then(m => ({ default: m.LogsPage })));
import { CommandPalette } from './components/CommandPalette';
import { SetupScreen } from './components/SetupScreen';
import { Toaster } from './components/ui/sonner';
import { useAppStore } from './lib/store';
import { fetchModels, fetchServerInfo, fetchSavings, isTauri } from './lib/api';
import { toast } from 'sonner';

export default function App() {
  const [setupDone, setSetupDone] = useState(!isTauri());
  const handleSetupReady = useCallback(() => {
    setSetupDone(true);
  }, []);
  const setModels = useAppStore((s) => s.setModels);
  const setModelsLoading = useAppStore((s) => s.setModelsLoading);
  const setServerInfo = useAppStore((s) => s.setServerInfo);
  const settings = useAppStore((s) => s.settings);
  const commandPaletteOpen = useAppStore((s) => s.commandPaletteOpen);
  const setCommandPaletteOpen = useAppStore((s) => s.setCommandPaletteOpen);

  // Apply theme class to <html>
  useEffect(() => {
    const root = document.documentElement;
    root.classList.remove('dark', 'light');
    if (settings.theme === 'dark') root.classList.add('dark');
    else if (settings.theme === 'light') root.classList.add('light');
  }, [settings.theme]);

  // Sync overlay conversations into the main app
  const importOverlay = useAppStore((s) => s.importOverlayConversation);
  useEffect(() => {
    if (!isTauri()) return;
    const refresh = () => { if (!document.hidden) importOverlay(); };
    refresh();
    const interval = setInterval(refresh, 5000);
    document.addEventListener('visibilitychange', refresh);
    return () => { clearInterval(interval); document.removeEventListener('visibilitychange', refresh); };
  }, [importOverlay]);

  // Wait for desktop setup so a startup request cannot clear the models
  // SetupScreen loaded before handing off to chat.
  useEffect(() => {
    if (!setupDone) return;
    let cancelled = false;
    setModelsLoading(true);
    fetchModels()
      .then((m) => {
        if (!cancelled) setModels(m);
      })
      // Preserve models already loaded by setup if this refresh fails.
      .catch(() => { if (!cancelled) toast.error('Não foi possível atualizar os modelos. Verifique a conexão local.'); })
      .finally(() => {
        if (!cancelled) setModelsLoading(false);
      });
    return () => { cancelled = true; };
  }, [setupDone, setModels, setModelsLoading]);

  // Fetch server info
  useEffect(() => {
    if (!setupDone) return;
    fetchServerInfo().then(setServerInfo).catch(() => {});
  }, [setupDone, setServerInfo]);

  const setSavings = useAppStore(s => s.setSavings);
  useEffect(() => {
    if (!setupDone) return;
    let pending = false;
    const refresh = () => {
      if (document.hidden || pending) return;
      pending = true;
      void fetchSavings().then(setSavings).catch(() => {}).finally(() => { pending = false; });
    };
    refresh();
    const timer = setInterval(refresh, 30000);
    document.addEventListener('visibilitychange', refresh);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', refresh); };
  }, [setupDone, setSavings]);

  const toggleSystemPanel = useAppStore((s) => s.toggleSystemPanel);

  // Global keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
      }
      if ((e.metaKey || e.ctrlKey) && e.key === 'i') {
        e.preventDefault();
        toggleSystemPanel();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [commandPaletteOpen, setCommandPaletteOpen, toggleSystemPanel]);


  if (!setupDone) {
    return <SetupScreen onReady={handleSetupReady} />;
  }

  return (
    <>
      <Suspense fallback={<div role="status" className="p-6 text-sm" style={{color:'var(--color-text-secondary)'}}>Carregando Kaizen…</div>}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<ChatPage />} />
          <Route path="dashboard" element={<DashboardPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="get-started" element={<KaizenGuidePage />} />
          <Route path="data-sources" element={<KaizenKnowledgePage />} />
          <Route path="automations" element={<KaizenAutomationsPage />} />
          <Route path="tasks" element={<KaizenTasksPage />} />
          <Route path="agents" element={<KaizenAgentsPage />} />
          <Route path="logs" element={<LogsPage />} />
          <Route path="*" element={<section className="p-6"><h1 className="text-xl font-semibold">Página não encontrada</h1><Link className="underline" to="/">Voltar à conversa</Link></section>} />
        </Route>
      </Routes>
      </Suspense>
      <Toaster position="bottom-right" />
      {commandPaletteOpen && <CommandPalette />}
    </>
  );
}
