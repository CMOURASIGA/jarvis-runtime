import {useEffect,useState} from 'react';
import {useNavigate} from 'react-router';
import {automationCall} from '../lib/kaizen-automations';
export function LocalNotificationBell(){
 const [count,setCount]=useState(0);const navigate=useNavigate();
 useEffect(()=>{let alive=true;let busy=false;const refresh=async()=>{if(busy)return;busy=true;try{const r=await automationCall<{unread:number}>('summary',{});if(alive)setCount(r.unread);}catch{if(alive)setCount(0);}finally{busy=false;}};
 void refresh();const timer=setInterval(refresh,30000);window.addEventListener('focus',refresh);return()=>{alive=false;clearInterval(timer);window.removeEventListener('focus',refresh);};},[]);
 return count>0?<div className="relative z-20 flex justify-end shrink-0 px-12 py-1"><button className="kaizen-control text-xs" onClick={()=>navigate('/automations')}>Notificações locais: {count} não lidas</button></div>:null;
}
