import { DollarSign, HardDrive } from 'lucide-react';
import { useAppStore } from '../../lib/store';
export function CostComparison() {
 const savings = useAppStore(s => s.savings);
 return <div className="hud-panel p-6"><h3 className="hud-label flex items-center gap-2 mb-4"><DollarSign size={12}/>Custo local estimado</h3><div className="flex gap-3 items-center"><HardDrive size={18}/><div><p>{savings ? '$' + savings.local_cost.toFixed(4) : 'Sem medição'}</p><p className="text-xs">Estimativa de energia. Nenhum modelo externo é presumido como disponível.</p></div></div></div>;
}
