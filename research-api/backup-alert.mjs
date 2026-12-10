// Optional operator-controlled HTTPS webhook. Never send workspace contents or API credentials.
const CODES=new Set(['BINDINGS_REQUIRED','INTEGRITY_FAILED','BACKUP_FAILED','BACKUP_AUDIT_FAILED','BACKUP_AND_AUDIT_FAILED','BACKUP_RESULT_INVALID']);
export function failureCode(error){return CODES.has(error?.message)?error.message:'BACKUP_FAILED'}
export function buildFailureNotice(event,error){
 const ms=event?.scheduledTime;
 const scheduledAt=Number.isFinite(ms)&&Math.abs(ms)<=8640000000000000?new Date(ms).toISOString():null;
 return {schema:'rallybook-backup-alert-v1',service:'sports-research',event:'BACKUP_EXECUTION_FAILED',scheduledAt,errorCode:failureCode(error),eventKey:'research-backup-failure:'+String(scheduledAt??'unknown')};
}
export async function sendBackupFailureNotice(event,error,env,{fetcher=fetch,timeoutSignal=()=>AbortSignal.timeout(5000)}={}){
 if(env.RESEARCH_BACKUP_ALERT_ENABLED!=='1')return {status:'DISABLED'};
 let target;
 try{target=new URL(env.RESEARCH_BACKUP_ALERT_URL)}catch{throw Error('ALERT_CONFIG_INVALID')}
 if(target.protocol!=='https:'||target.username||target.password||target.hash||target.search||!target.hostname)throw Error('ALERT_CONFIG_INVALID');
 const token=env.RESEARCH_BACKUP_ALERT_TOKEN;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token)||token===env.RESEARCH_API_TOKEN)throw Error('ALERT_CONFIG_INVALID');
 const payload=buildFailureNotice(event,error);
 let response;
 try{response=await fetcher(target.toString(),{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,'Idempotency-Key':payload.eventKey},body:JSON.stringify(payload),redirect:'error',signal:timeoutSignal()})}catch{throw Error('ALERT_DELIVERY_FAILED')}
 if(!response.ok)throw Error('ALERT_DELIVERY_FAILED');
 // No response body is read or logged.
 return {status:'ACCEPTED'};
}
export async function runBackupWithFailureNotice(event,env,normalize,{run,notify=sendBackupFailureNotice,log=code=>console.error(code)}={}){
 if(typeof run!=='function')throw Error('BACKUP_RUNNER_REQUIRED');
 try{return await run(event,env,normalize)}catch(error){
  const code=failureCode(error);
  if(env.RESEARCH_BACKUP_ENABLED==='1'&&event?.cron==='15 20 * * *'&&env.RESEARCH_BACKUP_ALERT_ENABLED==='1'){
   try{await notify(event,Error(code),env)}catch{log('RESEARCH_BACKUP_ALERT_DELIVERY_FAILED')}
  }
  // Notification failures never mask the original backup failure.
  throw Error(code);
 }
}
