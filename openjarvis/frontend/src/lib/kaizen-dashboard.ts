export interface CloudUsage {configured:boolean;daily_attempts?:number;daily_attempt_limit?:number;daily_neurons_reported?:number;daily_neurons_reserved?:number;daily_internal_limit?:number;daily_estimated_remaining?:number;day_utc?:string;month_utc?:string;month_attempts?:number;month_neurons?:number;daily_history?:Array<{day:string;attempts:number;neurons:number}>}
export interface Capacity {available_gib:number;total_gib:number;profile_enabled:boolean;requirements:Record<string,number>}
export function measured(n:unknown):number|null {return typeof n==='number' && Number.isFinite(n) && n>=0?n:null;}
export function percent(used:unknown,limit:unknown):number|null {
 const u=measured(used),l=measured(limit);
 return u===null||l===null||l===0?null:Math.min(100,Math.max(0,u/l*100));
}
export function modelStatus(model:{id:string;owned_by:string},cap:Capacity|null,cloud:CloudUsage|null):string {
 if(model.owned_by==='kaizen-cloudflare')return cloud?.configured?'Remoto configurado · conteúdo público':'Disponibilidade remota não confirmada';
 if(!cap?.profile_enabled)return 'Proteção de RAM não confirmada';
 const need=measured(cap.requirements?.[model.id]),free=measured(cap.available_gib);
 return need===null||free===null?'Capacidade não homologada':free<need?'RAM insuficiente':'RAM preliminar compatível';
}
