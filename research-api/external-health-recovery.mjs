// Opt-in recovery notice for a single persistent, private external runner.
import {mkdir,open,readFile,writeFile,rename,unlink} from 'node:fs/promises';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {appendRecoveryJournal} from './external-recovery-journal.mjs';
const schema='rallybook-external-recovery-state-v1';
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
const validResponses=['NO_REVIEW_FLAGS','REVIEW_REQUIRED','AWAITING_COMPLETION'];
const maxGap=90*60000;
export function normalizeRecoveryState(s){
 if(!s||s.schema!==schema||!['IDLE','FAILED','PENDING'].includes(s.phase)||!validTime(s.lastCheckAt))throw Error('RECOVERY_STATE_INVALID');
 const state={schema,phase:s.phase,lastCheckAt:s.lastCheckAt,firstFailedAt:null,lastFailedAt:null,recoveredAt:null,responseStatus:null,classification:null};
 if(s.phase==='IDLE')return state;
 if(!validTime(s.firstFailedAt)||!validTime(s.lastFailedAt)||s.firstFailedAt>s.lastFailedAt||s.lastFailedAt>s.lastCheckAt)throw Error('RECOVERY_STATE_INVALID');
 state.firstFailedAt=s.firstFailedAt;state.lastFailedAt=s.lastFailedAt;
 if(s.phase==='FAILED')return state;
 if(!validTime(s.recoveredAt)||s.recoveredAt<=s.lastFailedAt||s.recoveredAt>s.lastCheckAt||!validResponses.includes(s.responseStatus)||!['RESPONSE_OBSERVED','RESPONSE_AFTER_LONG_GAP'].includes(s.classification))throw Error('RECOVERY_STATE_INVALID');
 if(s.classification!==(Date.parse(s.recoveredAt)-Date.parse(s.lastFailedAt)>maxGap?'RESPONSE_AFTER_LONG_GAP':'RESPONSE_OBSERVED'))throw Error('RECOVERY_STATE_INVALID');
 return {...state,recoveredAt:s.recoveredAt,responseStatus:s.responseStatus,classification:s.classification};
}
export function advanceRecovery(previous,result,now){
 if(!Number.isFinite(now)||!result||!['CHECK_FAILED',...validResponses].includes(result.status))throw Error('RECOVERY_STATE_INVALID');
 const at=new Date(now).toISOString(),p=previous===null?null:normalizeRecoveryState(previous);
 if(p&&at<=p.lastCheckAt)throw Error('RECOVERY_CLOCK_REGRESSION');
 const idle={schema,phase:'IDLE',lastCheckAt:at,firstFailedAt:null,lastFailedAt:null,recoveredAt:null,responseStatus:null,classification:null};
 if(result.status==='CHECK_FAILED')return {...idle,phase:'FAILED',firstFailedAt:p?.phase==='FAILED'?p.firstFailedAt:at,lastFailedAt:at};
 if(p?.phase==='PENDING')return {...p,lastCheckAt:at};
 if(p?.phase!=='FAILED')return idle;
 return {...p,phase:'PENDING',lastCheckAt:at,recoveredAt:at,responseStatus:result.status,classification:now-Date.parse(p.lastFailedAt)>maxGap?'RESPONSE_AFTER_LONG_GAP':'RESPONSE_OBSERVED'};
}
export function buildRecoveryNotice(state){
 const s=normalizeRecoveryState(state);
 if(s.phase!=='PENDING')throw Error('RECOVERY_STATE_INVALID');
 return {schema:'rallybook-external-recovery-alert-v1',service:'sports-research',event:'EXTERNAL_HEALTH_RESPONSE_RECOVERED',firstFailedAt:s.firstFailedAt,lastFailedAt:s.lastFailedAt,recoveredAt:s.recoveredAt,responseStatus:s.responseStatus,classification:s.classification,eventKey:'research-external-recovery:'+s.firstFailedAt+':'+s.recoveredAt};
}
export async function sendRecoveryNotice(state,env,{fetcher=fetch,timeout=()=>AbortSignal.timeout(5000)}={}){
 const body=buildRecoveryNotice(state);
 let url;try{url=new URL(env.RESEARCH_EXTERNAL_HEALTH_ALERT_URL)}catch{throw Error('RECOVERY_CONFIG_INVALID')}
 if(url.protocol!=='https:'||!url.hostname||url.username||url.password||url.search||url.hash)throw Error('RECOVERY_CONFIG_INVALID');
 const token=env.RESEARCH_EXTERNAL_HEALTH_ALERT_TOKEN;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token)||[env.RESEARCH_IDENTITY_MONITOR_TOKEN,env.RESEARCH_API_TOKEN,env.RESEARCH_IDENTITY_ALERT_TOKEN,env.RESEARCH_BACKUP_ALERT_TOKEN].includes(token))throw Error('RECOVERY_CONFIG_INVALID');
 let res;try{res=await fetcher(url.toString(),{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,'Idempotency-Key':body.eventKey},body:JSON.stringify(body),redirect:'error',signal:timeout()})}catch{throw Error('RECOVERY_DELIVERY_FAILED')}
 if(!res.ok)throw Error('RECOVERY_DELIVERY_FAILED');
 return {status:'ACCEPTED'};
}
async function withPrivateState(dir,fn){
 await mkdir(dir,{recursive:true,mode:0o700});
 const lock=join(dir,'external-recovery.lock'),path=join(dir,'external-recovery-state.json');
 let handle;try{handle=await open(lock,'wx',0o600)}catch{throw Error('RECOVERY_LOCK_UNAVAILABLE')}
 try{
  let previous=null;
  // Read at most 8 KiB; do not accept malformed or truncated state as a reset.
  let source;
  try{source=await open(path,'r')}catch(e){if(e?.code!=='ENOENT')throw Error('RECOVERY_STATE_READ_FAILED')}
  if(source){
   try{
    const st=await source.stat();if(!st.isFile()||st.size>8192||st.size<1)throw Error('RECOVERY_STATE_INVALID');
    const buf=Buffer.alloc(8193);let n=0;
    while(n<buf.length){const {bytesRead}=await source.read(buf,n,buf.length-n,null);if(!bytesRead)break;n+=bytesRead}
    if(n>8192)throw Error('RECOVERY_STATE_INVALID');
    previous=normalizeRecoveryState(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,n))));
   }catch{throw Error('RECOVERY_STATE_INVALID')}finally{await source.close()}
  }
  const save=async state=>{
   const tmp=join(dir,'external-recovery-'+randomUUID()+'.tmp');
   try{await writeFile(tmp,JSON.stringify(normalizeRecoveryState(state))+'\n',{encoding:'utf8',flag:'wx',mode:0o600});await rename(tmp,path)}
   catch{try{await unlink(tmp)}catch{}throw Error('RECOVERY_STATE_WRITE_FAILED')}
  };
  return await fn(previous,save);
 }finally{
  try{await handle.close()}finally{await unlink(lock)}
 }
}
export async function runExternalRecovery(result,env,{clock=Date.now,withState=withPrivateState,send=sendRecoveryNotice,journal=appendRecoveryJournal,log=code=>console.error(code)}={}){
 if(env.RESEARCH_EXTERNAL_RECOVERY_ENABLED!=='1')return {status:'DISABLED',journalStatus:'DISABLED'};
 const enabled=env.RESEARCH_EXTERNAL_RECOVERY_JOURNAL_ENABLED==='1';
 let journalStatus=enabled?'NOT_REQUIRED':'DISABLED';
 const record=async(dir,state,outcome)=>{
  if(!enabled)return;
  try{await journal(dir,state,outcome,clock());if(journalStatus!=='FAILED')journalStatus='SAVED'}
  catch{journalStatus='FAILED';log('EXTERNAL_HEALTH_RECOVERY_JOURNAL_WRITE_FAILED')}
 };
 try{
  const dir=env.RESEARCH_EXTERNAL_RECOVERY_DIR;
  if(env.RESEARCH_EXTERNAL_HEALTH_ALERT_ENABLED!=='1'||typeof dir!=='string'||!dir.trim()||dir.length>4096)throw Error('RECOVERY_CONFIG_INVALID');
  const output=await withState(dir,async(previous,save)=>{
   const next=advanceRecovery(previous,result,clock());
   await save(next);
   // State and journal are not a transaction; audit failure must not prevent recovery delivery.
   if(next.phase==='FAILED'){
    if(previous?.phase==='PENDING')await record(dir,previous,'PENDING_SUPERSEDED');
    await record(dir,next,'FAILURE_TRACKED');
    return {status:'FAILURE_TRACKED'};
   }
   if(next.phase!=='PENDING')return {status:'NOT_REQUIRED'};
   await record(dir,next,'RECOVERY_PENDING');
   try{
    const delivery=await send(next,env);
    if(delivery?.status!=='ACCEPTED')throw Error('RECOVERY_DELIVERY_FAILED');
   }catch(e){await record(dir,next,'DELIVERY_FAILED');throw e}
   try{await save({schema,phase:'IDLE',lastCheckAt:next.lastCheckAt})}
   catch(e){await record(dir,next,'ACCEPTED_CLEAR_FAILED');throw e}
   await record(dir,next,'RECEIVER_ACCEPTED');
   return {status:'ACCEPTED',classification:next.classification};
  });
  return {...output,journalStatus};
 }catch(e){
  const codes=['RECOVERY_CONFIG_INVALID','RECOVERY_STATE_INVALID','RECOVERY_CLOCK_REGRESSION','RECOVERY_LOCK_UNAVAILABLE','RECOVERY_STATE_READ_FAILED','RECOVERY_STATE_WRITE_FAILED','RECOVERY_DELIVERY_FAILED'];
  const errorCode=codes.includes(e?.message)?e.message:'RECOVERY_OPERATION_FAILED';
  log('EXTERNAL_HEALTH_'+errorCode);return {status:'FAILED',errorCode,journalStatus};
 }
}
