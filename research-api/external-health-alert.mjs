// Independent receiver, usable even when the monitored Worker is unavailable.
const reviewStates=['FAILED','REVIEW_REQUIRED','NO_COMPLETION_RECORDED','DISABLED'];
const codes=['MONITOR_CONFIG_INVALID','MONITOR_NETWORK_OR_TIMEOUT','MONITOR_HTTP_FAILURE','MONITOR_INVALID_OR_STALE_REPORT','MONITOR_RESPONSE_TOO_LARGE','MONITOR_UNEXPECTED_FAILURE'];
const kinds=['backup','integrity'];
export function buildExternalHealthNotice(result,now=Date.now()){
 if(!Number.isFinite(now))throw Error('ALERT_INVALID_RESULT');
 if(!result||!['CHECK_FAILED','REVIEW_REQUIRED','AWAITING_COMPLETION','NO_REVIEW_FLAGS'].includes(result.status))throw Error('ALERT_INVALID_RESULT');
 if(['AWAITING_COMPLETION','NO_REVIEW_FLAGS'].includes(result.status))return null;
 const checkedAt=new Date(now).toISOString(),hour=checkedAt.slice(0,13)+':00:00Z';
 const event=result.status==='CHECK_FAILED'?'EXTERNAL_HEALTH_CHECK_FAILED':'EXTERNAL_HEALTH_REVIEW_REQUIRED';
 let errorCode=null,httpStatus=null,review=[],dayUTC=null;
 if(result.status==='CHECK_FAILED'){
  if(!codes.includes(result.errorCode))throw Error('ALERT_INVALID_RESULT');
  errorCode=result.errorCode;
  if(errorCode==='MONITOR_HTTP_FAILURE'){
   if(!Number.isInteger(result.httpStatus)||result.httpStatus<100||result.httpStatus>599)throw Error('ALERT_INVALID_RESULT');
   httpStatus=result.httpStatus;
  }
 }else{
  dayUTC=result.dayUTC;
  if(typeof dayUTC!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(dayUTC)||!Number.isFinite(Date.parse(dayUTC))||new Date(dayUTC).toISOString().slice(0,10)!==dayUTC||!Array.isArray(result.review)||result.review.length<1||result.review.length>2)throw Error('ALERT_INVALID_RESULT');
  const seen=new Set();
  review=result.review.map(r=>{
   if(!r||!kinds.includes(r.kind)||seen.has(r.kind)||!reviewStates.includes(r.status)||(r.kind==='backup'&&r.status==='REVIEW_REQUIRED'))throw Error('ALERT_INVALID_RESULT');
   seen.add(r.kind);return {kind:r.kind,status:r.status};
  });
  review.sort((a,b)=>kinds.indexOf(a.kind)-kinds.indexOf(b.kind));
 }
 const signature=errorCode?errorCode+(httpStatus===null?'':':'+httpStatus):review.map(r=>r.kind+'-'+r.status).join('+');
 return {schema:'rallybook-external-health-alert-v1',service:'sports-research',event,checkedAt,dayUTC,errorCode,httpStatus,review,eventKey:'research-external-health:'+hour+':'+event+':'+signature};
}
export async function notifyExternalHealth(result,env,{fetcher=fetch,clock=Date.now,timeout=()=>AbortSignal.timeout(5000)}={}){
 if(env.RESEARCH_EXTERNAL_HEALTH_ALERT_ENABLED!=='1')return {status:'DISABLED'};
 const payload=buildExternalHealthNotice(result,clock());
 if(!payload)return {status:'NOT_REQUIRED'};
 let target;try{target=new URL(env.RESEARCH_EXTERNAL_HEALTH_ALERT_URL)}catch{throw Error('ALERT_CONFIG_INVALID')}
 if(target.protocol!=='https:'||target.username||target.password||target.search||target.hash||!target.hostname)throw Error('ALERT_CONFIG_INVALID');
 const token=env.RESEARCH_EXTERNAL_HEALTH_ALERT_TOKEN;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token)||[env.RESEARCH_IDENTITY_MONITOR_TOKEN,env.RESEARCH_API_TOKEN,env.RESEARCH_IDENTITY_ALERT_TOKEN,env.RESEARCH_BACKUP_ALERT_TOKEN].includes(token))throw Error('ALERT_CONFIG_INVALID');
 let res;try{res=await fetcher(target.toString(),{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,'Idempotency-Key':payload.eventKey},body:JSON.stringify(payload),redirect:'error',signal:timeout()})}catch{throw Error('ALERT_DELIVERY_FAILED')}
 if(!res.ok)throw Error('ALERT_DELIVERY_FAILED');
 return {status:'ACCEPTED'};
}
export async function runExternalHealthNotice(result,env,{notify=notifyExternalHealth,log=code=>console.error(code)}={}){
 try{return await notify(result,env)}catch(e){
  const errorCode=['ALERT_CONFIG_INVALID','ALERT_DELIVERY_FAILED','ALERT_INVALID_RESULT'].includes(e?.message)?e.message:'ALERT_DELIVERY_FAILED';
  log('EXTERNAL_HEALTH_'+errorCode);
  return {status:'FAILED',errorCode};
 }
}
