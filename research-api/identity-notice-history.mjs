import {sendIdentityNotice} from './identity-alert.mjs';
const events=['IDENTITY_BACKUP_FAILED','IDENTITY_INTEGRITY_FAILED','IDENTITY_INTEGRITY_REVIEW_REQUIRED'];
const codes=['ALERT_CONFIG_INVALID','ALERT_DELIVERY_FAILED','INVALID_NOTICE'];
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export async function sendAuditedIdentityNotice(payload,env,{send=sendIdentityNotice,clock=Date.now,log=code=>console.error(code)}={}){
 if(env.RESEARCH_IDENTITY_ALERT_ENABLED!=='1')return {status:'DISABLED'};
 if(!payload||!events.includes(payload.event)||!validTime(payload.scheduledAt))throw Error('INVALID_NOTICE');
 const attemptedAt=new Date(clock()).toISOString();
 let result,status,errorCode=null;
 try{
  result=await send(payload,env);
  if(result?.status!=='ACCEPTED')throw Error('ALERT_DELIVERY_FAILED');
  status='ACCEPTED';
 }catch(e){status='FAILED';errorCode=codes.includes(e?.message)?e.message:'ALERT_DELIVERY_FAILED'}
 try{
  if(!env.RESEARCH_DB)throw Error('AUDIT_UNAVAILABLE');
  const saved=await env.RESEARCH_DB.prepare('INSERT INTO research_identity_notice_runs (event_type,scheduled_at,attempted_at,finished_at,status,error_code) VALUES (?,?,?,?,?,?)').bind(payload.event,payload.scheduledAt,attemptedAt,new Date(clock()).toISOString(),status,errorCode).run();
  if(saved?.meta?.changes!==1)throw Error('AUDIT_WRITE_FAILED');
 }catch{
  // Delivery may have succeeded. Never resend merely because history storage failed.
  log('RESEARCH_IDENTITY_NOTICE_HISTORY_WRITE_FAILED');
 }
 if(errorCode)throw Error(errorCode);
 return result;
}
export async function readIdentityNoticeRuns(db,limit){
 if(![10,30,100].includes(limit))throw Error('INVALID_NOTICE_HISTORY_QUERY');
 const d=await db.prepare('SELECT id,event_type,scheduled_at,attempted_at,finished_at,status,error_code FROM research_identity_notice_runs ORDER BY id DESC LIMIT ?').bind(limit).all();
 if(!Array.isArray(d?.results)||d.results.length>limit)throw Error('INVALID_NOTICE_HISTORY');
 const runs=d.results.map((r,i)=>{
  if(!r||!Number.isSafeInteger(r.id)||r.id<1||(i&&r.id>=d.results[i-1].id)||!events.includes(r.event_type)||![r.scheduled_at,r.attempted_at,r.finished_at].every(validTime)||!['ACCEPTED','FAILED'].includes(r.status)||(r.status==='ACCEPTED'?r.error_code!==null:!codes.includes(r.error_code)))throw Error('INVALID_NOTICE_HISTORY');
  return {id:r.id,event:r.event_type,scheduledAt:r.scheduled_at,attemptedAt:r.attempted_at,finishedAt:r.finished_at,status:r.status,errorCode:r.error_code};
 });
 return {limit,retention:100,runs};
}
