import { useState, useEffect, useCallback } from 'react';
import {
  Zap,
  Activity,
  Thermometer,
  HardDrive,
  Hash,
  X,
} from 'lucide-react';
import { useAppStore } from '../../lib/store';
import { apiFetch } from '../../lib/api';

interface EnergyData {
  total_energy_j?: number;
  energy_per_token_j?: number;
  avg_power_w?: number;
  cpu_temp_c?: number | null;
  gpu_temp_c?: number | null;
}

interface TelemetryStats {
  total_requests?: number;
  total_tokens?: number;
}


export function SystemPanel() {
  const savings = useAppStore((s) => s.savings);
  const toggleSystemPanel = useAppStore((s) => s.toggleSystemPanel);
  const models = useAppStore((s) => s.models);
  const selectedModel = useAppStore((s) => s.selectedModel);
  const setCommandPaletteOpen = useAppStore((s) => s.setCommandPaletteOpen);
  const liveEnergy = useAppStore((s) => s.liveEnergy);
  const [capacity, setCapacity] = useState<{available_gib:number; total_gib:number; profile_enabled:boolean; requirements:Record<string,number>} | null>(null);
  const [cloud, setCloud] = useState<{configured:boolean;daily_attempts?:number;daily_attempt_limit?:number;daily_neurons_reported?:number;daily_estimated_remaining?:number;daily_neurons_reserved?:number;daily_internal_limit?:number;day_utc?:string}|null>(null);
  const [energy, setEnergy] = useState<EnergyData | null>(null);
  const [telemetry, setTelemetry] = useState<TelemetryStats | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const [energyRes, telRes, capRes, cloudRes] = await Promise.allSettled([
        apiFetch('/v1/telemetry/energy').then((r) => (r.ok ? r.json() : null)),
        apiFetch('/v1/telemetry/stats').then((r) => (r.ok ? r.json() : null)),
        apiFetch('/v1/kaizen/capacity').then(r => r.ok ? r.json() : null),
        apiFetch('/v1/kaizen/cloudflare/status').then(r => r.ok ? r.json() : null),
      ]);
      setCloud(cloudRes.status==='fulfilled'?cloudRes.value:null);
      setCapacity(capRes.status === 'fulfilled' ? capRes.value : null);
      if (energyRes.status === 'fulfilled' && energyRes.value) {
        setEnergy(energyRes.value as EnergyData);
      }
      if (telRes.status === 'fulfilled' && telRes.value) {
        setTelemetry(telRes.value as TelemetryStats);
      }
    } catch {
      // best-effort
    }
  }, []);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 3000);
    return () => clearInterval(interval);
  }, [fetchData]);

  // Re-fetch energy/telemetry when savings updates (after a chat message)
  useEffect(() => {
    if (savings) fetchData();
  }, [savings, fetchData]);


  return (
    <div
      className="flex flex-col h-full overflow-y-auto overflow-x-hidden"
      style={{
        width: 'min(320px, 100vw)',
        minWidth: 0,
        flexShrink: 0,
        background: 'var(--color-bg)',
        borderLeft: '1px solid var(--color-border)',
      }}
    >
      {/* Header */}
      <div
        className="flex items-center justify-between px-4 py-3 shrink-0"
        style={{ borderBottom: '1px solid var(--color-border)' }}
      >
        <span className="text-xs font-semibold tracking-wide uppercase" style={{ color: 'var(--color-text-secondary)' }}>
          Sistema
        </span>
        <button
          onClick={toggleSystemPanel}
          className="p-1 rounded-md transition-colors cursor-pointer"
          style={{ color: 'var(--color-text-tertiary)' }}
          title="Fechar painel" aria-label="Fechar painel Sistema"
        >
          <X size={14} />
        </button>
      </div>

      <div className="flex flex-col gap-4 p-4">
        {/* Session Stats */}
        <section>
          <h4 className="text-[11px] font-medium uppercase tracking-wide mb-2" style={{ color: 'var(--color-text-tertiary)' }}>
            Sessão local (Ollama)
          </h4>
          <div className="grid grid-cols-2 gap-2">
            <MiniStat icon={Hash} label="Solicitações" value={String(savings?.total_calls ?? telemetry?.total_requests ?? "—")} />
            <MiniStat icon={Hash} label="Tokens de saída" value={savings?.total_completion_tokens != null ? formatNumber(savings.total_completion_tokens) : "—"} />
          </div>
        </section>

        {cloud?.configured && <section className="text-xs flex flex-col gap-2"><h4 className="font-medium uppercase">Cloudflare · consumo diário</h4><p>Consumo registrado pelo Kaizen: {cloud.daily_neurons_reported?.toFixed(2) ?? 'indisponível'} Neurons</p><p>Reserva conservadora: {cloud.daily_neurons_reserved?.toFixed(2) ?? 'indisponível'}</p><p>Saldo interno estimado: {cloud.daily_estimated_remaining?.toFixed(2) ?? 'indisponível'} / {cloud.daily_internal_limit ?? '—'}</p><p>Tentativas reservadas: {cloud.daily_attempts ?? '—'} / {cloud.daily_attempt_limit ?? '—'}</p><p>Dia UTC: {cloud.day_utc}. Não inclui outros aplicativos. Confira a franquia real no painel Cloudflare; renovação às 00h UTC.</p></section>}
        {/* Device */}
        <section>
          <h4 className="text-[11px] font-medium uppercase tracking-wide mb-2" style={{ color: 'var(--color-text-tertiary)' }}>
            Servidor de IA
          </h4>
          <div className="grid grid-cols-2 gap-2">
            {energy?.cpu_temp_c != null && (
              <MiniStat icon={Thermometer} label="Temperatura CPU" value={String(Math.round(energy.cpu_temp_c))} unit="°C" />
            )}
            {energy?.gpu_temp_c != null && (
              <MiniStat icon={Thermometer} label="Temperatura GPU" value={String(Math.round(energy.gpu_temp_c))} unit="°C" />
            )}
            <MiniStat
              icon={Zap}
              label="Potência"
              value={(liveEnergy?.power_w ?? energy?.avg_power_w)?.toFixed(1) ?? "—"}
              unit="W"
            />
            <MiniStat
              icon={Activity}
              label="Energia"
              value={(
                (liveEnergy?.energy_j ?? energy?.total_energy_j) != null ? ((liveEnergy?.energy_j ?? energy?.total_energy_j ?? 0) / 1000).toFixed(1) : "—"
              )}
              unit="kJ"
            />
          </div>
        </section>


        <section>
          <h4 className="text-[11px] font-medium uppercase tracking-wide mb-2">Modelos do servidor</h4>
          <div className="flex flex-col gap-2">
            {capacity && <p className="text-xs">RAM disponível: {capacity.available_gib.toFixed(2)} / {capacity.total_gib.toFixed(2)} GiB · {capacity.profile_enabled ? "Proteção ativa" : "Proteção não ativa"}</p>}
            {models.map(model => <div key={model.id} className="rounded-lg px-3 py-2 flex gap-2 items-start flex-wrap" style={{background:'var(--color-bg-secondary)',border:'1px solid var(--color-border)'}}>
              <HardDrive size={14}/><span className="text-xs min-w-0 flex-1 break-words">{model.owned_by === 'kaizen-cloudflare' ? 'Gemma 4 26B · Cloudflare' : model.id}</span>
              {model.owned_by === 'kaizen-cloudflare' && <span className="text-[10px]">Remoto · público</span>}
              {model.owned_by !== 'kaizen-cloudflare' && capacity?.profile_enabled && <span className="text-[10px]">{capacity.requirements[model.id] == null ? "Não homologado" : capacity.available_gib < capacity.requirements[model.id] ? "RAM insuficiente" : "RAM preliminar OK"}</span>}
              {model.id === selectedModel && <span className="text-[10px]" style={{color:'var(--color-success)'}}>Selecionado</span>}
            </div>)}
            {models.length === 0 && <p className="text-xs">Nenhum modelo informado pelo servidor.</p>}
            <button type="button" className="kaizen-control" onClick={() => setCommandPaletteOpen(true)}>Central de modelos</button>
          </div>
        </section>
        <section>
          <h4 className="text-[11px] font-medium uppercase tracking-wide mb-2">Custo local estimado</h4>
          <p className="text-sm">{savings ? 'US$ ' + savings.local_cost.toFixed(4) : 'Sem medição'}</p>
          <p className="text-[10px]">Estimativa de energia, não cobrança de API.</p>
        </section>
      </div>
    </div>
  );
}

function MiniStat({
  icon: Icon,
  label,
  value,
  unit,
}: {
  icon: typeof Zap;
  label: string;
  value: string;
  unit?: string;
}) {
  return (
    <div
      className="rounded-lg px-2.5 py-2"
      style={{ background: 'var(--color-bg-secondary)', border: '1px solid var(--color-border)' }}
    >
      <div className="flex items-center gap-1 mb-0.5">
        <Icon size={10} style={{ color: 'var(--color-accent)' }} />
        <span className="text-[10px]" style={{ color: 'var(--color-text-tertiary)' }}>
          {label}
        </span>
      </div>
      <div className="text-sm font-semibold" style={{ color: 'var(--color-text)' }}>
        {value}
        {unit && (
          <span className="text-[10px] font-normal ml-0.5" style={{ color: 'var(--color-text-tertiary)' }}>
            {unit}
          </span>
        )}
      </div>
    </div>
  );
}

function formatNumber(n: number): string {
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
  if (n >= 1_000) return (n / 1_000).toFixed(1) + 'K';
  return String(n);
}
