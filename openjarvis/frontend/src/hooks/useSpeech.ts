import { useState, useCallback, useRef, useEffect } from 'react';
import { transcribeAudio, fetchSpeechHealth } from '../lib/api';

export type SpeechState = 'idle' | 'recording' | 'transcribing';
export type AutoSpeechOptions = {onText:(text:string)=>void;onEnd:()=>void;onLevel?:(level:number)=>void};
export function useSpeech() {
  const [state,setState]=useState<SpeechState>('idle');
  const [error,setError]=useState<string|null>(null);
  const [available,setAvailable]=useState(false);
  const mediaRecorderRef=useRef<MediaRecorder|null>(null);
  const streamRef=useRef<MediaStream|null>(null);
  const contextRef=useRef<AudioContext|null>(null);
  const timerRef=useRef<ReturnType<typeof setInterval>|null>(null);
  const generation=useRef(0);
  const levelCallback=useRef<((level:number)=>void)|undefined>(undefined);
  const pendingStop=useRef<((text:string)=>void)|null>(null);
  const busy=useRef(false);
  const chunks=useRef<Blob[]>([]);
  const stopMonitor=useCallback(()=>{
    if(timerRef.current!==null) clearInterval(timerRef.current);
    timerRef.current=null;
    levelCallback.current?.(0);levelCallback.current=undefined;
    if(contextRef.current) void contextRef.current.close().catch(()=>{});
    contextRef.current=null;
  },[]);
  const release=useCallback(()=>{
    stopMonitor();
    streamRef.current?.getTracks().forEach(t=>t.stop());
    streamRef.current=null;
  },[stopMonitor]);
  const discard=useCallback(()=>{
    generation.current++;
    pendingStop.current?.('');pendingStop.current=null;
    const recorder=mediaRecorderRef.current;
    if(recorder){recorder.onstop=null;recorder.ondataavailable=null;if(recorder.state!=='inactive')recorder.stop();}
    mediaRecorderRef.current=null;
    chunks.current=[];
    release();
    busy.current=false;
    setState('idle');
  },[release]);
  useEffect(()=>{
    let active=true;
    fetchSpeechHealth().then(h=>{if(active)setAvailable(h.available);}).catch(()=>{if(active)setAvailable(false);});
    return ()=>{active=false;discard();};
  },[discard]);
  const stopRecording=useCallback(async():Promise<string>=>{
    const recorder=mediaRecorderRef.current;
    if(!recorder||recorder.state!=='recording')return '';
    const mine=generation.current;
    stopMonitor();
    return new Promise((resolve,reject)=>{
      pendingStop.current=resolve;
      recorder.onstop=async()=>{
        pendingStop.current=null;
        release();
        mediaRecorderRef.current=null;
        const blob=new Blob(chunks.current,{type:recorder.mimeType||'audio/webm'});
        chunks.current=[];
        if(mine!==generation.current){resolve('');return;}
        setState('transcribing');
        try{
          const result=await transcribeAudio(blob,'recording.webm',{language:'pt'});
          const detectedLanguage=result.language?.toLowerCase().replace('_','-');
          if(detectedLanguage && !['pt','pt-br','pt-pt','portuguese','português'].includes(detectedLanguage))throw new Error('Idioma de transcrição incompatível');
          if(mine===generation.current){busy.current=false;setState('idle');resolve(result.text);}else resolve('');
        }catch(err){
          if(mine===generation.current){busy.current=false;setState('idle');setError('Não foi possível transcrever o áudio.');reject(err);}else resolve('');
        }
      };
      recorder.stop();
    });
  },[release,stopMonitor]);
  const startRecording=useCallback(async(auto?:AutoSpeechOptions):Promise<void>=>{
    if(busy.current)return;
    busy.current=true;
    const mine=++generation.current;
    setError(null);
    try{
      if(!navigator.mediaDevices?.getUserMedia)throw new Error();
      const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
      if(mine!==generation.current){stream.getTracks().forEach(t=>t.stop());return;}
      streamRef.current=stream;
      const recorder=new MediaRecorder(stream);
      chunks.current=[];
      recorder.ondataavailable=e=>{if(mine===generation.current&&e.data.size>0)chunks.current.push(e.data);};
      recorder.start();mediaRecorderRef.current=recorder;setState('recording');
      if(auto){
        levelCallback.current=auto.onLevel;
        const context=new AudioContext();contextRef.current=context;
        await context.resume();
        if(mine!==generation.current)return;
        const analyser=context.createAnalyser();analyser.fftSize=512;
        context.createMediaStreamSource(stream).connect(analyser);
        const samples=new Float32Array(analyser.fftSize);
        const start=performance.now();let lastVoice=start;let voiced=0;let lastSample=start;
        timerRef.current=setInterval(()=>{
          const now=performance.now();analyser.getFloatTimeDomainData(samples);
          const rms=Math.sqrt(samples.reduce((sum,x)=>sum+x*x,0)/samples.length);
          auto.onLevel?.(Math.min(1,rms*5));
          if(rms>.018){voiced+=Math.min(now-lastSample,120);lastVoice=now;}
          lastSample=now;
          const detected=voiced>=250;
          if((detected&&now-lastVoice>=1100)||now-start>=30000){
            stopMonitor();
            if(!detected){discard();auto.onEnd();return;}
            void stopRecording().then(t=>{if(mine===generation.current)auto.onText(t.trim());}).catch(()=>{if(mine===generation.current)auto.onEnd();});
          }
        },80);
      }
    }catch{
      if(mine!==generation.current)return;
      discard();setError('Microfone ou análise de áudio indisponível.');auto?.onEnd();
    }
  },[discard,stopRecording,stopMonitor]);
  return {state,error,available,startRecording,stopRecording,discard,isRecording:state==='recording',isTranscribing:state==='transcribing'};
}
