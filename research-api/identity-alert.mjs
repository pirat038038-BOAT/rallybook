import {IDENTITY_BACKUP_CRON,IDENTITY_INTEGRITY_CRON} from './identity-backup.mjs';
// Optional separate operator-configured receiver; no mapping payloads, credentials or raw errors.
const sports=['football','tennis','basketball','volleyball','badminton'];
const codes=new Set(['IDENTITY_BACKUP_BINDINGS_REQUIRED','IDENTITY_BACKUP_READ_FAILED','IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_RESULT_INVALID']);
function safeCode(err,kind){return codes.has(err?.message)?err.message:kind==='backup'?'IDENTITY_BACKUP_FAILED':'IDENTITY_INTEGRITY_FAILED'}
function enabled(event,env,kind){
 return env.RESEARCH_IDENTITY_ENABLED==='1'&&env.RESEARCH_IDENTITY_BACKUP_ENABLED==='1'&&
 (kind==='backup'?event?.cron===IDENTITY_BACKUP_CRON:kind==='integrity'&&event?.cron===IDENTITY_INTEGRITY_CRON&&env.RESEARCH_IDENTITY_INTEGRITY_ENABLED==='1');
}
export function buildIdentityNotice(event,kind,result,error=null){
 if(!['backup','integrity'].includes(kind))throw Error('INVALID_NOTICE_KIND');
 const ms=event?.scheduledTime;
 const scheduledAt=Number.isFinite(ms)&&Math.abs(ms)<=8640000000000000?new Date(ms).toISOString():null;
 let failedSports=[],reviewCount=null,eventType,errorCode=null;
 if(error){
  eventType=kind==='backup'?'IDENTITY_BACKUP_FAILED':'IDENTITY_INTEGRITY_FAILED';errorCode=safeCode(error,kind);
  if(kind==='backup'&&Array.isArray(result?.results))failedSports=sports.filter(s=>result.results.some(r=>r?.sport===s&&r.status==='FAILED'));
 }else{
  if(kind!=='integrity'||result?.status!=='REVIEW_REQUIRED')throw Error('INVALID_NOTICE_RESULT');
  eventType='IDENTITY_INTEGRITY_REVIEW_REQUIRED';
  const rows=result.report?.rows;
  if(!Array.isArray(rows)||rows.length!==15)throw Error('IDENTITY_RESULT_INVALID');
  const review=rows.filter(r=>r?.status!=='VERIFIED');
  reviewCount=review.length;
  failedSports=sports.filter(s=>review.some(r=>r?.sport===s));
 }
 return {schema:'rallybook-identity-alert-v1',service:'sports-research',event:eventType,scheduledAt,errorCode,affectedSports:failedSports,reviewCount,eventKey:'research-identity:'+eventType+':'+String(scheduledAt??'unknown')};
}
export async function sendIdentityNotice(payload,env,{fetcher=fetch,timeoutSignal=()=>AbortSignal.timeout(5000)}={}){
 if(env.RESEARCH_IDENTITY_ALERT_ENABLED!=='1')return {status:'DISABLED'};
 let target;try{target=new URL(env.RESEARCH_IDENTITY_ALERT_URL)}catch{throw Error('ALERT_CONFIG_INVALID')}
 if(target.protocol!=='https:'||!target.hostname||target.username||target.password||target.search||target.hash)throw Error('ALERT_CONFIG_INVALID');
 const token=env.RESEARCH_IDENTITY_ALERT_TOKEN;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token)||token===env.RESEARCH_API_TOKEN||token===env.RESEARCH_BACKUP_ALERT_TOKEN)throw Error('ALERT_CONFIG_INVALID');
 // Rebuild an allowlisted body, even if a caller accidentally passes extra data.
 if(!payload||payload.schema!=='rallybook-identity-alert-v1'||payload.service!=='sports-research'||!['IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_INTEGRITY_REVIEW_REQUIRED'].includes(payload.event)||!Array.isArray(payload.affectedSports)||payload.affectedSports.some(s=>!sports.includes(s))||payload.affectedSports.length>5||!(payload.errorCode===null||codes.has(payload.errorCode))||!(payload.reviewCount===null||Number.isInteger(payload.reviewCount)&&payload.reviewCount>=1&&payload.reviewCount<=15))throw Error('INVALID_NOTICE');
 const stamp=payload.scheduledAt;
 if(stamp!==null&&(typeof stamp!=='string'||!Number.isFinite(Date.parse(stamp))||new Date(stamp).toISOString()!==stamp))throw Error('INVALID_NOTICE');
 const eventKey='research-identity:'+payload.event+':'+String(stamp??'unknown');
 const body={schema:payload.schema,service:payload.service,event:payload.event,scheduledAt:stamp,errorCode:payload.errorCode,affectedSports:[...new Set(payload.affectedSports)],reviewCount:payload.reviewCount,eventKey};
 let res;try{res=await fetcher(target.toString(),{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,'Idempotency-Key':eventKey},body:JSON.stringify(body),redirect:'error',signal:timeoutSignal()})}catch{throw Error('ALERT_DELIVERY_FAILED')}
 if(!res.ok)throw Error('ALERT_DELIVERY_FAILED');
 return {status:'ACCEPTED'};
}
export async function runIdentityWithNotice(event,env,kind,{run,notify=sendIdentityNotice,log=code=>console.error(code)}={}){
 if(typeof run!=='function'||!['backup','integrity'].includes(kind))throw Error('IDENTITY_RUNNER_REQUIRED');
 let result;
 const notice=async error=>{
  if(!enabled(event,env,kind)||env.RESEARCH_IDENTITY_ALERT_ENABLED!=='1')return;
  try{await notify(buildIdentityNotice(event,kind,result,error),env)}catch{log('RESEARCH_IDENTITY_ALERT_DELIVERY_FAILED')}
 };
 try{
  result=await run(event,env);
  if(result?.status==='DISABLED'||result?.status==='IGNORED_CRON')return result;
  if(kind==='backup'){
   if(result?.status==='FAILED')throw Error('IDENTITY_BACKUP_FAILED');
   if(!['VERIFIED','NO_MAPPING'].includes(result?.status))throw Error('IDENTITY_RESULT_INVALID');
  }else{
   if(!['VERIFIED','REVIEW_REQUIRED'].includes(result?.status))throw Error('IDENTITY_RESULT_INVALID');
   if(result.status==='REVIEW_REQUIRED')await notice(null);
  }
  return result;
 }catch(err){
  const code=safeCode(err,kind);await notice(Error(code));
  throw Error(code);
 }
}
