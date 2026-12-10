// Independent private-runner history: never persist raw responses or credentials.
import {mkdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
const statuses=['CHECK_FAILED','REVIEW_REQUIRED','AWAITING_COMPLETION','NO_REVIEW_FLAGS'];
const codes=['MONITOR_CONFIG_INVALID','MONITOR_NETWORK_OR_TIMEOUT','MONITOR_HTTP_FAILURE','MONITOR_INVALID_OR_STALE_REPORT','MONITOR_RESPONSE_TOO_LARGE','MONITOR_UNEXPECTED_FAILURE'];
const noticeStates=['DISABLED','NOT_REQUIRED','ACCEPTED','FAILED'];
const noticeCodes=['ALERT_CONFIG_INVALID','ALERT_DELIVERY_FAILED','ALERT_INVALID_RESULT'];
const jobStates={backup:['VERIFIED','NO_MAPPING','FAILED','AWAITING_COMPLETION','NO_COMPLETION_RECORDED','DISABLED'],integrity:['VERIFIED','REVIEW_REQUIRED','FAILED','AWAITING_COMPLETION','NO_COMPLETION_RECORDED','DISABLED']};
const validDay=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
export function buildExternalHealthRecord(result,notice,started,finished){
 if(!Number.isFinite(started)||!Number.isFinite(finished)||finished<started||!result||!statuses.includes(result.status)||!notice||!noticeStates.includes(notice.status))throw Error('HISTORY_INVALID_RESULT');
 const startedAt=new Date(started).toISOString(),finishedAt=new Date(finished).toISOString();
 let errorCode=null,httpStatus=null,dayUTC=null,rows=[],review=[];
 if(result.status==='CHECK_FAILED'){
  if(!codes.includes(result.errorCode))throw Error('HISTORY_INVALID_RESULT');
  errorCode=result.errorCode;
  if(errorCode==='MONITOR_HTTP_FAILURE'){
   if(!Number.isInteger(result.httpStatus)||result.httpStatus<100||result.httpStatus>599)throw Error('HISTORY_INVALID_RESULT');
   httpStatus=result.httpStatus;
  }
 }else{
  if(!validDay(result.dayUTC)||!Array.isArray(result.rows)||result.rows.length!==2||!Array.isArray(result.review)||result.review.length>2)throw Error('HISTORY_INVALID_RESULT');
  dayUTC=result.dayUTC;
  rows=result.rows.map((r,i)=>{
   const kind=i?'integrity':'backup';
   if(!r||r.kind!==kind||!jobStates[kind].includes(r.status))throw Error('HISTORY_INVALID_RESULT');
   const empty=['AWAITING_COMPLETION','NO_COMPLETION_RECORDED'].includes(r.status);
   if(r.status==='DISABLED'?r.attempts!==null:empty?r.attempts!==0:!Number.isSafeInteger(r.attempts)||r.attempts<1)throw Error('HISTORY_INVALID_RESULT');
   return {kind,status:r.status,attempts:r.attempts};
  });
  const seen=new Set();
  review=result.review.map(r=>{
   if(!r||seen.has(r.kind)||!['FAILED','REVIEW_REQUIRED','NO_COMPLETION_RECORDED','DISABLED'].includes(r.status)||!rows.some(x=>x.kind===r.kind&&x.status===r.status))throw Error('HISTORY_INVALID_RESULT');
   seen.add(r.kind);return {kind:r.kind,status:r.status};
  });
  if((result.status==='REVIEW_REQUIRED')!==Boolean(review.length))throw Error('HISTORY_INVALID_RESULT');
 }
 const notificationError=notice.status==='FAILED'?notice.errorCode:null;
 if(notice.status==='FAILED'&&!noticeCodes.includes(notificationError))throw Error('HISTORY_INVALID_RESULT');
 return {schema:'rallybook-external-health-record-v1',startedAt,finishedAt,durationMs:finished-started,status:result.status,errorCode,httpStatus,dayUTC,rows,review,notification:{status:notice.status,errorCode:notificationError}};
}
export async function saveExternalHealthRecord(env,result,notice,started,finished,{makeDir=mkdir,write=writeFile,makeId=randomUUID,joinPath=join}={}){
 if(env.RESEARCH_EXTERNAL_HISTORY_ENABLED!=='1')return {status:'DISABLED'};
 const dir=env.RESEARCH_EXTERNAL_HISTORY_DIR;
 if(typeof dir!=='string'||!dir.trim()||dir.length>4096)throw Error('HISTORY_CONFIG_INVALID');
 const record=buildExternalHealthRecord(result,notice,started,finished),id=makeId();
 if(typeof id!=='string'||!/^[a-f0-9-]{36}$/.test(id))throw Error('HISTORY_WRITE_FAILED');
 try{
  await makeDir(dir,{recursive:true,mode:0o700});
  await write(joinPath(dir,record.startedAt.replace(/[:.]/g,'-')+'-'+id+'.json'),JSON.stringify(record)+'\n',{encoding:'utf8',flag:'wx',mode:0o600});
 }catch{throw Error('HISTORY_WRITE_FAILED')}
 return {status:'SAVED'};
}
export async function runExternalHistorySave(env,result,notice,started,finished,{save=saveExternalHealthRecord,log=code=>console.error(code)}={}){
 try{return await save(env,result,notice,started,finished)}catch(e){
  const errorCode=['HISTORY_CONFIG_INVALID','HISTORY_WRITE_FAILED','HISTORY_INVALID_RESULT'].includes(e?.message)?e.message:'HISTORY_WRITE_FAILED';
  log('EXTERNAL_HEALTH_'+errorCode);return {status:'FAILED',errorCode};
 }
}
