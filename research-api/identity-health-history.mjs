import {IDENTITY_HEALTH_CRON,identityHealthSlots,runScheduledIdentityHealth} from './identity-health.mjs';
const states=['VERIFIED','NO_MAPPING','REVIEW_REQUIRED','FAILED','AWAITING_COMPLETION','NO_COMPLETION_RECORDED','DISABLED'];
const errors=['HEALTH_STORAGE_UNAVAILABLE','HEALTH_CHECK_FAILED','HEALTH_REPORT_INVALID'];
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export function validateHealthSnapshot(d,scheduledAt){
 if(!validTime(scheduledAt)||!d||d.schema!=='rallybook-identity-completion-health-v1'||d.asOf!==scheduledAt||d.days!==3||d.graceMinutes!==30||!Array.isArray(d.rows)||d.rows.length!==6||!d.counts)throw Error('HEALTH_REPORT_INVALID');
 const now=Date.parse(scheduledAt),slots=identityHealthSlots(3,now),counts=Object.fromEntries(states.map(s=>[s,0]));
 const rows=d.rows.map((r,i)=>{
  const s=slots[i];
  if(!r||r.kind!==s.kind||r.dayUTC!==s.dayUTC||r.scheduledAt!==s.scheduledAt||r.deadlineAt!==s.deadlineAt||!states.includes(r.status))throw Error('HEALTH_REPORT_INVALID');
  if(r.status==='DISABLED'){if(r.attempts!==null||r.finishedAt!==null)throw Error('HEALTH_REPORT_INVALID')}
  else if(['AWAITING_COMPLETION','NO_COMPLETION_RECORDED'].includes(r.status)){
   if(r.attempts!==0||r.finishedAt!==null||r.status!==(now<Date.parse(s.deadlineAt)?'AWAITING_COMPLETION':'NO_COMPLETION_RECORDED'))throw Error('HEALTH_REPORT_INVALID');
  }else{
   const allowed=s.kind==='backup'?['VERIFIED','NO_MAPPING','FAILED']:['VERIFIED','REVIEW_REQUIRED','FAILED'];
   if(!allowed.includes(r.status)||!Number.isSafeInteger(r.attempts)||r.attempts<1||!validTime(r.finishedAt))throw Error('HEALTH_REPORT_INVALID');
  }
  counts[r.status]++;return {...s,status:r.status,attempts:r.attempts,finishedAt:r.finishedAt};
 });
 if(states.some(s=>d.counts[s]!==counts[s]))throw Error('HEALTH_REPORT_INVALID');
 return {schema:d.schema,asOf:scheduledAt,days:3,graceMinutes:30,counts,rows};
}
function outcome(report){const c=report.counts;return c.NO_COMPLETION_RECORDED||c.FAILED||c.REVIEW_REQUIRED?'REVIEW_REQUIRED':'NO_REVIEW_FLAGS'}
export async function runAuditedIdentityHealth(event,env,{run=runScheduledIdentityHealth,clock=Date.now,log=code=>console.error(code)}={}){
 if(env.RESEARCH_IDENTITY_HEALTH_ENABLED!=='1'||env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||event?.cron!==IDENTITY_HEALTH_CRON)return run(event,env);
 const scheduledAt=new Date(event.scheduledTime).toISOString();
 let report=null,status='FAILED',errorCode=null;
 try{
  const result=await run(event,env);
  const normalized=validateHealthSnapshot(result?.report,scheduledAt);
  if(result.status!==outcome(normalized))throw Error('HEALTH_REPORT_INVALID');
  report=normalized;status=result.status;
 }catch(e){errorCode=errors.includes(e?.message)?e.message:'HEALTH_CHECK_FAILED'}
 try{
  if(!env.RESEARCH_DB)throw Error('HEALTH_STORAGE_UNAVAILABLE');
  const saved=await env.RESEARCH_DB.prepare('INSERT INTO research_identity_health_runs (scheduled_at,finished_at,status,report,error_code) VALUES (?,?,?,?,?)').bind(scheduledAt,new Date(clock()).toISOString(),status,report===null?null:JSON.stringify(report),errorCode).run();
  if(saved?.meta?.changes!==1)throw Error('HEALTH_STORAGE_UNAVAILABLE');
 }catch{log('RESEARCH_IDENTITY_HEALTH_HISTORY_WRITE_FAILED');throw Error(errorCode??'HEALTH_STORAGE_UNAVAILABLE')}
 if(errorCode)throw Error(errorCode);
 return {status,report};
}
export async function readIdentityHealthRuns(db,limit){
 if(![10,30,100].includes(limit))throw Error('INVALID_HEALTH_HISTORY_QUERY');
 const result=await db.prepare('SELECT id,scheduled_at,finished_at,status,report,error_code FROM research_identity_health_runs ORDER BY id DESC LIMIT ?').bind(limit).all();
 if(!Array.isArray(result?.results)||result.results.length>limit)throw Error('HEALTH_REPORT_INVALID');
 const runs=result.results.map((r,i)=>{
  if(!r||!Number.isSafeInteger(r.id)||r.id<1||(i&&r.id>=result.results[i-1].id)||!validTime(r.scheduled_at)||!validTime(r.finished_at)||!['FAILED','REVIEW_REQUIRED','NO_REVIEW_FLAGS'].includes(r.status))throw Error('HEALTH_REPORT_INVALID');
  let report=null;
  if(r.status==='FAILED'){if(r.report!==null||!errors.includes(r.error_code))throw Error('HEALTH_REPORT_INVALID')}
  else{
   if(r.error_code!==null||typeof r.report!=='string'||r.report.length>16000)throw Error('HEALTH_REPORT_INVALID');
   report=validateHealthSnapshot(JSON.parse(r.report),r.scheduled_at);
   if(r.status!==outcome(report))throw Error('HEALTH_REPORT_INVALID');
  }
  return {id:r.id,scheduledAt:r.scheduled_at,finishedAt:r.finished_at,status:r.status,report,errorCode:r.error_code};
 });
 return {limit,retention:100,runs};
}
