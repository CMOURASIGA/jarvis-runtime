import { useCallback,useEffect,useState } from 'react';
import { apiFetch } from '../lib/api';
import { useAppStore } from '../lib/store';
import { measured,percent,modelStatus } from '../lib/kaizen-dashboard';
import type { CloudUsage,Capacity } from '../lib/kaizen-dashboard';
import { modelDisplayName } from '../lib/kaizen-navigation';
import { TraceDebugger } from '../components/Dashboard/TraceDebugger';

type Energy={avg_power_w?:number;total_energy_j?:number;samples?:unknown[]};
const fmt=(v:unknown,digits=2)=>{const n=measured(v);return n===null?'Indisponível':n.toLocaleString('pt-BR',{maximumFractionDigits:digits,minimumFractionDigits:digits});};
function Metric({label,value,detail}:{label:string;value:string;detail?:string}) {
 return <div className="hud-panel p-4 min-w-0"><p className="text-xs" style={{color:'var(--color-text-secondary)'}}>{label}</p><p className="text-xl font-semibold mt-2 break-words">{value}</p>{detail&&<p className="text-xs mt-1" style={{color:'var(--color-text-tertiary)'}}>{detail}</p>}</div>;
}
async function read<T>(path:string):Promise<T|null>{try{const r=await apiFetch(path);return r.ok?await r.json():null;}catch{return null;}}
export function DashboardPage(){
 const models=useAppStore(s=>s.models),selected=useAppStore(s=>s.selectedModel),openModels=useAppStore(s=>s.setCommandPaletteOpen);
 const [cloud,setCloud]=useState<CloudUsage|null>(null),[cap,setCap]=useState<Capacity|null>(null),[energy,setEnergy]=useState<Energy|null>(null),[stamp,setStamp]=useState(''),[busy,setBusy]=useState(false),[traces,setTraces]=useState(false);
 const refresh=useCallback(async()=>{setBusy(true);try{const [c,m,e]=await Promise.all([read<CloudUsage>('/v1/kaizen/cloudflare/status'),read<Capacity>('/v1/kaizen/capacity'),read<Energy>('/v1/telemetry/energy')]);setCloud(c);setCap(m);setEnergy(e);setStamp(new Date().toLocaleString('pt-BR'));}finally{setBusy(false);}},[]);
 useEffect(()=>{void refresh();},[refresh]);
 const used=percent(cloud?.daily_neurons_reported,cloud?.daily_internal_limit);
 const memory=cap&&measured(cap.total_gib)!==null&&measured(cap.available_gib)!==null?percent(cap.total_gib-cap.available_gib,cap.total_gib):null;
 const samples=Array.isArray(energy?.samples)&&energy.samples.length>0;
 return <div className="flex-1 min-h-0 overflow-y-auto px-4 py-8 sm:px-8" style={{color:'var(--color-text)'}}>
 <div className="max-w-5xl mx-auto space-y-6">
 <header className="flex flex-wrap justify-between gap-3 items-center"><div><h1 className="text-2xl font-semibold">Painel técnico</h1><p className="text-sm">Capacidade, modelos e consumo efetivamente registrados pelo Kaizen.</p><p className="text-xs mt-1">Última consulta local: {stamp||'Aguardando'}</p></div><button type="button" disabled={busy} className="kaizen-control" onClick={()=>void refresh()}>{busy?'Consultando...':'Atualizar indicadores'}</button></header>
 <section className="space-y-3"><h2 className="font-semibold">Processamento remoto · Cloudflare</h2><p className="text-sm">{cloud===null?'Não foi possível consultar o estado remoto.':cloud.configured?'Credencial configurada no backend. Não representa uma nova verificação externa.':'Cloudflare não configurada.'}</p>
 <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3"><Metric label="Neurons registrados hoje" value={fmt(cloud?.daily_neurons_reported)}/><Metric label="Saldo interno estimado" value={fmt(cloud?.daily_estimated_remaining)} detail={'Limite: '+fmt(cloud?.daily_internal_limit,0)}/><Metric label="Tentativas registradas" value={fmt(cloud?.daily_attempts,0)} detail={'Limite: '+fmt(cloud?.daily_attempt_limit,0)}/><Metric label="Reserva pendente" value={fmt(cloud?.daily_neurons_reserved)}/></div>
 {used!==null&&<div><progress className="w-full" max={100} value={used}/><p className="text-xs">{fmt(used)}% do limite interno consumido</p></div>}<p className="text-xs">Dia UTC: {cloud?.day_utc||'Indisponível'}. Não inclui chamadas externas ao Kaizen. A reserva também reduz o saldo estimado. Não representa fatura nem saldo global da Cloudflare.</p></section>
 <section className="space-y-3"><h2 className="font-semibold">Capacidade local · servidor de IA</h2><div className="grid grid-cols-1 sm:grid-cols-3 gap-3"><Metric label="RAM disponível" value={cap?fmt(cap.available_gib)+' GiB':'Indisponível'}/><Metric label="RAM total" value={cap?fmt(cap.total_gib)+' GiB':'Indisponível'}/><Metric label="Proteção de memória" value={cap?cap.profile_enabled?'Ativa':'Não ativa':'Indisponível'}/></div>{memory!==null&&<div><progress className="w-full" max={100} value={memory}/><p className="text-xs">{fmt(memory)}% de RAM em uso no servidor, não necessariamente no dispositivo que acessa a interface.</p></div>}</section>
 <section className="space-y-3"><div className="flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">Modelos anunciados pelo servidor</h2><button type="button" className="kaizen-control" onClick={()=>openModels(true)}>Central de modelos</button></div>{models.length===0&&<p className="text-sm">Nenhum modelo anunciado.</p>}{models.map(m=><div key={m.id} className="hud-panel p-3 flex flex-wrap justify-between gap-2"><div className="min-w-0"><p className="font-medium break-words">{modelDisplayName(m.id)}</p><p className="text-xs">{modelStatus(m,cap,cloud)}</p></div>{m.id===selected&&<span className="text-xs" style={{color:'var(--color-accent)'}}>Selecionado</span>}</div>)}</section>
 <section className="space-y-3"><h2 className="font-semibold">Medições locais de energia</h2><div className="grid grid-cols-1 sm:grid-cols-2 gap-3"><Metric label="Potência média" value={samples?fmt(energy?.avg_power_w)+' W':'Sem medição confirmada'}/><Metric label="Energia acumulada" value={samples&&measured(energy?.total_energy_j)!==null?fmt(energy!.total_energy_j!/1000)+' kJ':'Sem medição confirmada'}/></div><p className="text-xs">Não inferimos temperatura ou custo financeiro a partir de valores ausentes ou zerados. Nenhuma informação de hardware é enviada por este painel a provedores externos.</p></section>
 <section className="hud-panel p-4 space-y-2"><h2 className="font-semibold">Diagnóstico detalhado</h2><p className="text-xs">Os rastros podem conter perguntas e dados operacionais locais. Abra apenas quando necessário.</p><button className="kaizen-control" onClick={()=>setTraces(v=>!v)}>{traces?'Ocultar rastros':'Consultar rastros locais'}</button>{traces&&<TraceDebugger/>}</section>
 </div></div>;
}
