import {useEffect,useState} from 'react';
import {fetchModels} from '../lib/api';
import {useAppStore} from '../lib/store';
import {modelDisplayName} from '../lib/kaizen-navigation';

type VaultState={manageable:boolean;configured:boolean;storage:string;vault_error?:boolean;metadata_verified?:boolean};
const localOrigins=['http://localhost:5173','http://127.0.0.1:5173','http://localhost:8000','http://127.0.0.1:8000'];
async function vaultRequest(action?:string,body?:object):Promise<VaultState>{
 if(!localOrigins.includes(window.location.origin))throw new Error('Cofre disponível exclusivamente no navegador local.');
 const r=await fetch('/v1/kaizen/credentials'+(action?'/'+action:''),{
  method:action?'POST':'GET',headers:{'X-Kaizen-Local':'vault-v1',...(action?{'Content-Type':'application/json'}:{})},
  body:action?JSON.stringify(body):undefined,cache:'no-store',credentials:'same-origin',redirect:'error'});
 if(!r.ok){const d=await r.json().catch(()=>({}));throw new Error(typeof d.detail==='string'?d.detail:'Operação local indisponível.');}
 return r.json();
}
export function KaizenModelCenter(){
 const models=useAppStore(s=>s.models),selected=useAppStore(s=>s.selectedModel);
 const [state,setState]=useState<VaultState|null>(null),[account,setAccount]=useState(''),[token,setToken]=useState(''),[free,setFree]=useState(false),[editing,setEditing]=useState(false),[busy,setBusy]=useState(false),[msg,setMsg]=useState('');
 useEffect(()=>{vaultRequest().then(setState).catch(()=>setMsg('Cofre local indisponível. Confira o inicializador do backend.'));},[]);
 async function execute(action:string,body:object){
  setBusy(true);setMsg('');
  try{
   const data=await vaultRequest(action,body);setState(data);
   setMsg(action==='remove'?'Credencial removida deste computador. Revogação na Cloudflare é separada.':action==='save'?'Credencial protegida e catálogo validado.':'Catálogo confirmado. Nenhuma inferência executada.');
   if(action!=='test'){try{useAppStore.getState().setModels(await fetchModels());}catch{setMsg('Operação concluída. Recarregue a página para atualizar os modelos.');}}
   setEditing(false);
  }catch(e){setMsg(e instanceof Error?e.message:'Operação indisponível.');}
  finally{setToken('');setAccount('');setFree(false);setBusy(false);}
 }
 return <div className="space-y-4">
  <div className="hud-panel p-4 space-y-3">
   <h3 className="font-semibold">Cloudflare Workers AI</h3>
   <p className="text-sm">Google Gemma 4 26B · processamento remoto de conteúdo público</p>
   <p className="text-xs">{state===null?'Estado indisponível':state.vault_error?'Cofre ilegível. Substitua a credencial.':state.configured?(state.storage==='windows_dpapi'?'Credencial protegida pelo Windows':'Credencial temporária da sessão'):'Não configurado'}</p>
   <p className="text-xs">A credencial fica no computador, protegida pelo usuário Windows (DPAPI). A consulta de catálogo não executa o modelo e não confirma plano, saldo ou permissão de inferência.</p>
   {state?.manageable&&<div className="flex flex-wrap gap-2">
    <button className="kaizen-control" disabled={busy} onClick={()=>{setEditing(v=>!v);setToken('');setAccount('');setFree(false);}}>{editing?'Cancelar edição':state.configured?'Substituir credencial':'Cadastrar credencial'}</button>
    <button className="kaizen-control" disabled={busy||!state.configured} onClick={()=>{if(window.confirm('Consultar o catálogo oficial Cloudflare usando a credencial armazenada, sem enviar perguntas?'))void execute('test',{metadata_consent:true});}}>Testar conexão</button>
    <button className="kaizen-control" disabled={busy||(!state.configured&&!state.vault_error)} onClick={()=>{if(window.confirm('Remover a credencial deste computador? A revogação no fornecedor é separada.'))void execute('remove',{confirm_remove:true});}}>Remover credencial</button>
   </div>}
   {!state?.manageable&&<p className="text-xs">Para gerenciamento permanente, inicie o backend pelo novo start-kaizen-cloudflare.ps1 no Windows.</p>}
   {editing&&state?.manageable&&<form autoComplete="off" className="space-y-3" onSubmit={e=>{e.preventDefault();if(window.confirm('Validar o catálogo Cloudflare e proteger a credencial neste computador?'))void execute('save',{account:account.trim(),token:token.trim(),free_confirmed:free,metadata_consent:true});}}>
    <label className="block text-sm">Account ID<input className="block w-full p-2 rounded border bg-transparent" autoComplete="off" value={account} onChange={e=>setAccount(e.target.value)} required pattern="[a-fA-F0-9]{32}"/></label>
    <label className="block text-sm">Token Workers AI<input className="block w-full p-2 rounded border bg-transparent" type="password" autoComplete="new-password" value={token} onChange={e=>setToken(e.target.value)} required minLength={20} maxLength={256}/></label>
    <label className="flex gap-2 text-xs items-start"><input type="checkbox" checked={free} onChange={e=>setFree(e.target.checked)}/>Confirmo que a conta está no Workers Free, sem plano pago, e que o uso remoto se restringe a conteúdo público.</label>
    <button className="kaizen-control" disabled={busy||!free||!account||!token} type="submit">{busy?'Validando...':'Validar e guardar'}</button>
   </form>}
   {msg&&<p role="status" className="text-sm">{msg}</p>}
  </div>
  <div className="hud-panel p-4 space-y-2"><h3 className="font-semibold">Modelos anunciados</h3>{models.length?models.map(m=><div key={m.id} className="flex justify-between gap-2 flex-wrap text-sm"><span>{modelDisplayName(m.id)}</span><span>{m.id===selected?'Selecionado':m.owned_by==='kaizen-cloudflare'?'Remoto':'Servidor local'}</span></div>):<p className="text-xs">Nenhum modelo anunciado.</p>}</div>
  <div className="hud-panel p-4 space-y-2"><h3 className="font-semibold">Provedores em avaliação</h3><p className="text-xs">Google Gemini, Alibaba Qwen e Groq: sem integração ativa nesta versão. Nenhuma credencial é solicitada e nenhuma chamada é realizada.</p></div>
 </div>;
}
