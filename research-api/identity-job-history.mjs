import {IDENTITY_BACKUP_CRON,IDENTITY_INTEGRITY_CRON} from './identity-backup.mjs';
const sports=['football','tennis','basketball','volleyball','badminton'];
const codes=new Set(['IDENTITY_BACKUP_BINDINGS_REQUIRED','IDENTITY_BACKUP_READ_FAILED','IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_RESULT_INVALID']);
const auditStatuses=['VERIFIED','NO_BACKUP_FOUND','LIST_FAILED','MISSING_ON_READ','READ_OR_VALIDATION_FAILED','INVALID_OBJECTS_FOUND'];
const validRevision=n=>Number.isSafeInteger(n)&&n>=1&&n<=999999999999999;
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
function safeCode(e,kind){return codes.has(e?.message)?e.message:kind==='backup'?'IDENTITY_BACKUP_FAILED':'IDENTITY_INTEGRITY_FAILED'}
export function summarizeIdentityRun(kind,result,scheduledAt){
 if(!validTime(scheduledAt))throw Error('IDENTITY_RESULT_INVALID');
 if(kind==='backup'){
  if(!Array.isArray(result?.results)||result.results.length!==5)throw Error('IDENTITY_RESULT_INVALID');
  const rows=result.results.map((r,i)=>{
   if(!r||r.sport!==sports[i]||!['CREATED_VERIFIED','EXISTING_VERIFIED','NO_MAPPING','FAILED'].includes(r.status))throw Error('IDENTITY_RESULT_INVALID');
   const verified=['CREATED_VERIFIED','EXISTING_VERIFIED'].includes(r.status);
   if(verified&&!validRevision(r.revision))throw Error('IDENTITY_RESULT_INVALID');
   return {sport:r.sport,status:r.status,revision:verified?r.revision:null};
  });
  const status=rows.some(r=>r.status==='FAILED')?'FAILED':rows.every(r=>r.status==='NO_MAPPING')?'NO_MAPPING':'VERIFIED';
  if(result.status!==status)throw Error('IDENTITY_RESULT_INVALID');
  return {status,summary:{rows}};
 }
 if(kind!=='integrity')throw Error('IDENTITY_RESULT_INVALID');
 const d=result?.report;
 if(!d||d.schema!=='rallybook-identity-integrity-v1'||d.mode!=='LATEST_PER_SPORT_DUE_DAY'||d.days!==3||d.asOf!==scheduledAt||!Array.isArray(d.rows)||d.rows.length!==15||!d.counts)throw Error('IDENTITY_RESULT_INVALID');
 const now=Date.parse(scheduledAt),today=scheduledAt.slice(0,10),start=Date.parse(today+'T00:00:00Z')-(now<Date.parse(today+'T20:30:00Z')?86400000:0);
 const counts=Object.fromEntries(auditStatuses.map(s=>[s,0]));
 const rows=d.rows.map((r,i)=>{
  const dayUTC=new Date(start-Math.floor(i/5)*86400000).toISOString().slice(0,10);
  if(!r||r.sport!==sports[i%5]||r.dayUTC!==dayUTC||!auditStatuses.includes(r.status))throw Error('IDENTITY_RESULT_INVALID');
  if(r.status==='LIST_FAILED'){if(r.revision!==null||r.ignored!==null)throw Error('IDENTITY_RESULT_INVALID')}
  else{
   if(!Number.isSafeInteger(r.ignored)||r.ignored<0||r.ignored>500)throw Error('IDENTITY_RESULT_INVALID');
   if(r.status==='NO_BACKUP_FOUND'){if(r.revision!==null||r.ignored!==0)throw Error('IDENTITY_RESULT_INVALID')}
   else if(r.status==='INVALID_OBJECTS_FOUND'){if(!r.ignored||r.revision!==null&&!validRevision(r.revision))throw Error('IDENTITY_RESULT_INVALID')}
   else if(!validRevision(r.revision)||r.status==='VERIFIED'&&r.ignored!==0)throw Error('IDENTITY_RESULT_INVALID');
  }
  counts[r.status]++;return {sport:r.sport,dayUTC,revision:r.revision,ignored:r.ignored,status:r.status};
 });
 if(auditStatuses.some(s=>d.counts[s]!==counts[s]))throw Error('IDENTITY_RESULT_INVALID');
 const status=counts.VERIFIED===15?'VERIFIED':'REVIEW_REQUIRED';
 if(result.status!==status)throw Error('IDENTITY_RESULT_INVALID');
 return {status,summary:{rows,counts}};
}
function enabled(event,env,kind){
 return env.RESEARCH_IDENTITY_ENABLED==='1'&&env.RESEARCH_IDENTITY_BACKUP_ENABLED==='1'&&(kind==='backup'?event?.cron===IDENTITY_BACKUP_CRON:kind==='integrity'&&event?.cron===IDENTITY_INTEGRITY_CRON&&env.RESEARCH_IDENTITY_INTEGRITY_ENABLED==='1');
}
export async function runAuditedIdentityJob(event,env,kind,{run,clock=Date.now,log=code=>console.error(code)}={}){
 if(!['backup','integrity'].includes(kind)||typeof run!=='function')throw Error('IDENTITY_RESULT_INVALID');
 if(!enabled(event,env,kind))return run(event,env);
 const scheduledAt=new Date(event.scheduledTime).toISOString();
 let result,record,errorCode=null,executionError=false;
 try{
  result=await run(event,env);record=summarizeIdentityRun(kind,result,scheduledAt);
  if(record.status==='FAILED')errorCode='IDENTITY_BACKUP_FAILED';
 }catch(e){executionError=true;errorCode=safeCode(e,kind);record={status:'FAILED',summary:null}}
 try{
  if(!env.RESEARCH_DB)throw Error('AUDIT_UNAVAILABLE');
  const saved=await env.RESEARCH_DB.prepare('INSERT INTO research_identity_job_runs (kind,scheduled_at,finished_at,status,summary,error_code) VALUES (?,?,?,?,?,?)').bind(kind,scheduledAt,new Date(clock()).toISOString(),record.status,record.summary===null?null:JSON.stringify(record.summary),errorCode).run();
  if(saved?.meta?.changes!==1)throw Error('AUDIT_WRITE_FAILED');
 }catch{
  log('RESEARCH_IDENTITY_JOB_HISTORY_WRITE_FAILED');
  if(errorCode){if(executionError)throw Error(errorCode);return result}
  throw Error(kind==='backup'?'IDENTITY_BACKUP_FAILED':'IDENTITY_INTEGRITY_FAILED');
 }
 if(executionError)throw Error(errorCode);
 return result;
}
export async function readIdentityJobRuns(db,kind,limit){
 if(!['backup','integrity'].includes(kind)||![10,30,100].includes(limit))throw Error('INVALID_JOB_HISTORY_QUERY');
 const d=await db.prepare('SELECT id,kind,scheduled_at,finished_at,status,summary,error_code FROM research_identity_job_runs WHERE kind=? ORDER BY id DESC LIMIT ?').bind(kind,limit).all();
 if(!Array.isArray(d?.results)||d.results.length>limit)throw Error('INVALID_JOB_HISTORY');
 const runs=d.results.map((r,i)=>{
  if(!r||r.kind!==kind||!Number.isSafeInteger(r.id)||r.id<1||(i&&r.id>=d.results[i-1].id)||!validTime(r.scheduled_at)||!validTime(r.finished_at)||!['VERIFIED','NO_MAPPING','REVIEW_REQUIRED','FAILED'].includes(r.status)||r.status==='FAILED'&&!codes.has(r.error_code)||r.status!=='FAILED'&&r.error_code!==null)throw Error('INVALID_JOB_HISTORY');
  let summary=null;
  if(r.summary!==null){
   if(typeof r.summary!=='string'||r.summary.length>12000)throw Error('INVALID_JOB_HISTORY');
   const raw=JSON.parse(r.summary);
   const result=kind==='backup'?{status:r.status,results:raw.rows}:{status:r.status,report:{schema:'rallybook-identity-integrity-v1',mode:'LATEST_PER_SPORT_DUE_DAY',days:3,asOf:r.scheduled_at,rows:raw.rows,counts:raw.counts}};
   summary=summarizeIdentityRun(kind,result,r.scheduled_at).summary;
  }else if(r.status!=='FAILED')throw Error('INVALID_JOB_HISTORY');
  return {id:r.id,kind,scheduledAt:r.scheduled_at,finishedAt:r.finished_at,status:r.status,summary,errorCode:r.error_code};
 });
 return {kind,limit,retention:100,runs};
}
