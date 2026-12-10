// Completion-history monitor, not proof of cron invocation or independent uptime.
export const IDENTITY_HEALTH_CRON='35 21 * * *'; // 04:35 Thailand time
const graceMinutes=30;
const kinds=['backup','integrity'];
const schedule={backup:'20:30',integrity:'21:00'};
const statuses=['VERIFIED','NO_MAPPING','REVIEW_REQUIRED','FAILED','AWAITING_COMPLETION','NO_COMPLETION_RECORDED','DISABLED'];
export function identityHealthSlots(days,now){
 if(![1,3,7].includes(days)||!Number.isFinite(now))throw Error('INVALID_HEALTH_WINDOW');
 const today=new Date(now).toISOString().slice(0,10);
 const start=Date.parse(today+'T00:00:00Z')-(now<Date.parse(today+'T20:30:00Z')?86400000:0);
 return Array.from({length:days},(_,i)=>new Date(start-i*86400000).toISOString().slice(0,10)).flatMap(dayUTC=>kinds.map(kind=>{
  const scheduledAt=dayUTC+'T'+schedule[kind]+':00.000Z',deadlineAt=new Date(Date.parse(scheduledAt)+graceMinutes*60000).toISOString();
  return {kind,dayUTC,scheduledAt,deadlineAt};
 }));
}
export async function readIdentityCompletionHealth(db,env,days=3,now=Date.now()){
 const slots=identityHealthSlots(days,now),rows=[],counts=Object.fromEntries(statuses.map(s=>[s,0]));
 for(const kind of kinds){
  const group=slots.filter(s=>s.kind===kind),active=env.RESEARCH_IDENTITY_ENABLED==='1'&&env.RESEARCH_IDENTITY_BACKUP_ENABLED==='1'&&(kind==='backup'||env.RESEARCH_IDENTITY_INTEGRITY_ENABLED==='1');
  const records=new Map();
  if(active){
   const times=group.map(s=>s.scheduledAt),marks=times.map(()=>'?').join(',');
   const query='WITH attempts AS (SELECT scheduled_at,COUNT(*) AS attempts,MAX(id) AS latest_id FROM research_identity_job_runs WHERE kind=? AND scheduled_at IN ('+marks+') GROUP BY scheduled_at) SELECT a.scheduled_at,a.attempts,r.status,r.finished_at FROM attempts a JOIN research_identity_job_runs r ON r.id=a.latest_id';
   const result=await db.prepare(query).bind(kind,...times).all();
   if(!Array.isArray(result?.results)||result.results.length>days)throw Error('HEALTH_STORAGE_INVALID');
   for(const v of result.results){
    const allowed=kind==='backup'?['VERIFIED','NO_MAPPING','FAILED']:['VERIFIED','REVIEW_REQUIRED','FAILED'];
    if(!times.includes(v.scheduled_at)||records.has(v.scheduled_at)||!Number.isSafeInteger(v.attempts)||v.attempts<1||!allowed.includes(v.status)||typeof v.finished_at!=='string'||!Number.isFinite(Date.parse(v.finished_at))||new Date(v.finished_at).toISOString()!==v.finished_at)throw Error('HEALTH_STORAGE_INVALID');
    records.set(v.scheduled_at,v);
   }
  }
  for(const slot of group){
   const record=records.get(slot.scheduledAt);
   const status=!active?'DISABLED':record?record.status:now<Date.parse(slot.deadlineAt)?'AWAITING_COMPLETION':'NO_COMPLETION_RECORDED';
   rows.push({...slot,status,attempts:active?(record?.attempts??0):null,finishedAt:record?.finished_at??null});counts[status]++;
  }
 }
 rows.sort((a,b)=>b.dayUTC.localeCompare(a.dayUTC)||kinds.indexOf(a.kind)-kinds.indexOf(b.kind));
 return {schema:'rallybook-identity-completion-health-v1',asOf:new Date(now).toISOString(),days,graceMinutes,counts,rows};
}
export async function runScheduledIdentityHealth(event,env,{read=readIdentityCompletionHealth,log=code=>console.log(code)}={}){
 if(env.RESEARCH_IDENTITY_HEALTH_ENABLED!=='1'||env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return {status:'DISABLED'};
 if(event?.cron!==IDENTITY_HEALTH_CRON)return {status:'IGNORED_CRON'};
 if(!env.RESEARCH_DB)throw Error('HEALTH_STORAGE_UNAVAILABLE');
 const report=await read(env.RESEARCH_DB,env,3,event.scheduledTime);
 const c=report.counts,status=c.NO_COMPLETION_RECORDED||c.FAILED||c.REVIEW_REQUIRED?'REVIEW_REQUIRED':'NO_REVIEW_FLAGS';
 log('IDENTITY_COMPLETION_HEALTH_'+status);
 return {status,report};
}
