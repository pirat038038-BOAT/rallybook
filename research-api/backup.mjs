// Separate, private R2 backup bucket; no public read routes or automatic restore.
export const BACKUP_CRON='15 20 * * *'; // 03:15 Thailand time (UTC+7)
const MAX=1000000,MAX_ENVELOPE=2200000;
async function sha256(bytes){
 const hash=await crypto.subtle.digest('SHA-256',bytes);
 return [...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join('');
}
function backupDate(scheduledTime){
 if(!Number.isFinite(scheduledTime))throw Error('INVALID_SCHEDULE');
 return new Date(scheduledTime).toISOString().slice(0,10);
}
export async function buildBackup(row,scheduledTime,normalize,{encode=v=>new TextEncoder().encode(v),digest=sha256}={}){
 if(!row||!Number.isSafeInteger(row.revision)||row.revision<1||row.revision>999999999999999||typeof row.updated_at!=='string'||!Number.isFinite(Date.parse(row.updated_at)))throw Error('INVALID_ROW');
 const payload=normalize(row.payload),bytes=encode(payload);
 if(bytes.byteLength>MAX)throw Error('BACKUP_TOO_LARGE');
 const day=backupDate(scheduledTime),checksum=await digest(bytes);
 if(!/^[a-f0-9]{64}$/.test(checksum))throw Error('INVALID_CHECKSUM');
 const envelope={schema:'rallybook-research-backup-v1',dayUTC:day,revision:row.revision,updatedAt:row.updated_at,sha256:checksum,workspace:JSON.parse(payload)};
 return {key:'research-workspace/v1/'+day+'/r'+row.revision+'.json',envelope,body:JSON.stringify(envelope)};
}
export async function verifyBackup(raw,expected,normalize,{encode=v=>new TextEncoder().encode(v),digest=sha256}={}){
 if(typeof raw!=='string'||encode(raw).byteLength>MAX_ENVELOPE)throw Error('INVALID_BACKUP_SIZE');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-research-backup-v1'||d.dayUTC!==expected.dayUTC||d.revision!==expected.revision||d.updatedAt!==expected.updatedAt||d.sha256!==expected.sha256)throw Error('BACKUP_METADATA_MISMATCH');
 const normalized=normalize(JSON.stringify(d.workspace)),bytes=encode(normalized);
 if(bytes.byteLength>MAX||await digest(bytes)!==d.sha256)throw Error('BACKUP_INTEGRITY_FAILED');
 return true;
}
export async function runScheduledResearchBackup(event,env,normalize,deps={}){
 if(env.RESEARCH_BACKUP_ENABLED!=='1')return {status:'DISABLED'};
 if(event.cron!==BACKUP_CRON)return {status:'IGNORED_CRON'};
 if(!env.RESEARCH_DB||!env.RESEARCH_BACKUP_BUCKET)throw Error('BACKUP_BINDINGS_REQUIRED');
 const row=await env.RESEARCH_DB.prepare('SELECT revision, payload, updated_at FROM research_workspace WHERE id = 1').first();
 if(!row)return {status:'NO_WORKSPACE'};
 const b=await buildBackup(row,event.scheduledTime,normalize,deps),bucket=env.RESEARCH_BACKUP_BUCKET;
 // Conditional create: an existing key is never overwritten, including retries.
 const put=await bucket.put(b.key,b.body,{onlyIf:{etagDoesNotMatch:'*'},httpMetadata:{contentType:'application/json'}});
 const saved=await bucket.get(b.key);
 if(!saved||!Number.isSafeInteger(saved.size)||saved.size>MAX_ENVELOPE)throw Error('BACKUP_READBACK_FAILED');
 await verifyBackup(await saved.text(),b.envelope,normalize,deps);
 return {status:put?'CREATED_VERIFIED':'EXISTING_VERIFIED',revision:row.revision,dayUTC:b.envelope.dayUTC};
}

const BACKUP_PREFIX='research-workspace/v1/';
function parseBackupKey(key){
 if(typeof key!=='string')return null;
 const m=key.match(/^research-workspace\/v1\/(\d{4}-\d{2}-\d{2})\/r([1-9]\d{0,14})\.json$/);
 if(!m)return null;
 const time=Date.parse(m[1]+'T00:00:00Z');
 if(!Number.isFinite(time)||new Date(time).toISOString().slice(0,10)!==m[1])return null;
 return {dayUTC:m[1],revision:Number(m[2])};
}
export async function listResearchBackups(bucket,dayUTC){
 const day=parseBackupKey(BACKUP_PREFIX+dayUTC+'/r1.json');
 if(!day)throw Error('INVALID_BACKUP_DATE');
 const objects=[];let cursor,scanned=0;
 do{
  const page=await bucket.list({prefix:BACKUP_PREFIX+dayUTC+'/',limit:100,...(cursor?{cursor}:{})});
  if(!Array.isArray(page?.objects)||page.objects.length>100)throw Error('BACKUP_LIST_FAILED');
  scanned+=page.objects.length;if(scanned>500)throw Error('BACKUP_LIST_LIMIT');
  for(const obj of page.objects){
   const meta=parseBackupKey(obj.key);
   if(!meta||meta.dayUTC!==dayUTC||!Number.isSafeInteger(obj.size)||obj.size<1||obj.size>MAX_ENVELOPE)continue;
   objects.push({...meta,size:obj.size,uploadedAt:obj.uploaded instanceof Date?obj.uploaded.toISOString():null});
  }
  if(!page.truncated)break;
  if(scanned>=500)throw Error('BACKUP_LIST_LIMIT');
  if(!page.cursor||page.cursor===cursor||!page.objects.length)throw Error('BACKUP_LIST_FAILED');
  cursor=page.cursor;
 }while(scanned<500);
 return objects.sort((a,b)=>b.revision-a.revision);
}
export async function loadResearchBackup(bucket,dayUTC,revision,normalize,deps={}){
 const key=BACKUP_PREFIX+dayUTC+'/r'+revision+'.json',meta=parseBackupKey(key);
 if(!meta||meta.revision!==revision)throw Error('INVALID_BACKUP_KEY');
 const obj=await bucket.get(key);if(!obj)return null;
 if(!Number.isSafeInteger(obj.size)||obj.size<1||obj.size>MAX_ENVELOPE)throw Error('INVALID_BACKUP_SIZE');
 const raw=await obj.text(),d=JSON.parse(raw);
 if(!d||typeof d.updatedAt!=='string'||!Number.isFinite(Date.parse(d.updatedAt))||typeof d.sha256!=='string'||!/^[a-f0-9]{64}$/.test(d.sha256))throw Error('INVALID_BACKUP_METADATA');
 await verifyBackup(raw,{...meta,updatedAt:d.updatedAt,sha256:d.sha256},normalize,deps);
 return {dayUTC,revision,updatedAt:d.updatedAt,sha256:d.sha256,workspace:JSON.parse(normalize(JSON.stringify(d.workspace))),integrity:'VERIFIED'};
}

// Read-only coverage review. Counts object metadata, not verified contents.
export async function reviewBackupCoverage(bucket,days,now=Date.now(),list=listResearchBackups){
 if(![7,14,30].includes(days)||!Number.isFinite(now))throw Error('INVALID_REVIEW_WINDOW');
 const today=new Date(now).toISOString().slice(0,10),start=Date.parse(today+'T00:00:00Z'),out=[];
 for(let i=0;i<days;i++){
  const dayUTC=new Date(start-i*86400000).toISOString().slice(0,10);
  const dueAt=Date.parse(dayUTC+'T20:15:00Z'),due=now>=dueAt;
  try{
   const items=await list(bucket,dayUTC);
   const bytes=items.reduce((sum,v)=>sum+v.size,0);
   out.push({dayUTC,due,count:items.length,bytes,latestRevision:items[0]?.revision??null,status:items.length?'PRESENT_UNVERIFIED':due?'NO_BACKUP_FOUND':'NOT_DUE'});
  }catch{out.push({dayUTC,due,count:null,bytes:null,latestRevision:null,status:'LIST_FAILED'})}
 }
 const sum=field=>out.reduce((s,v)=>s+(v[field]??0),0);
 const failed=out.filter(v=>v.status==='LIST_FAILED').length;
 const dueDays=out.filter(v=>v.due).length,presentDue=out.filter(v=>v.due&&v.status==='PRESENT_UNVERIFIED').length,missingDue=out.filter(v=>v.due&&v.status==='NO_BACKUP_FOUND').length,unknownDue=out.filter(v=>v.due&&v.status==='LIST_FAILED').length;
 return {asOf:new Date(now).toISOString(),days,scheduledUTC:'20:15',dueDays,presentDue,missingDue,unknownDue,failedDays:failed,listedBytes:sum('bytes'),listedObjects:sum('count'),complete:failed===0,rows:out};
}

function safeBackupError(error){
 const m=error?.message;
 if(m==='BACKUP_BINDINGS_REQUIRED')return 'BINDINGS_REQUIRED';
 if(['BACKUP_INTEGRITY_FAILED','BACKUP_METADATA_MISMATCH','INVALID_CHECKSUM','BACKUP_READBACK_FAILED'].includes(m))return 'INTEGRITY_FAILED';
 return 'BACKUP_FAILED';
}
export async function runAuditedBackup(event,env,normalize,{run=runScheduledResearchBackup,clock=Date.now}={}){
 if(env.RESEARCH_BACKUP_ENABLED!=='1'||event.cron!==BACKUP_CRON)return {status:env.RESEARCH_BACKUP_ENABLED!=='1'?'DISABLED':'IGNORED_CRON'};
 const scheduledAt=new Date(event.scheduledTime).toISOString();
 let result,errorCode=null;
 try{result=await run(event,env,normalize)}catch(e){errorCode=safeBackupError(e);result={status:'FAILED'}}
 if(!['CREATED_VERIFIED','EXISTING_VERIFIED','NO_WORKSPACE','FAILED'].includes(result?.status))throw Error('BACKUP_RESULT_INVALID');
 const revision=result.status==='CREATED_VERIFIED'||result.status==='EXISTING_VERIFIED'?result.revision:null;
 if(revision!==null&&(!Number.isSafeInteger(revision)||revision<1||revision>999999999999999))throw Error('BACKUP_RESULT_INVALID');
 // If D1 is unavailable the audit cannot be persisted. Fail visibly, never claim success.
 try{
  if(!env.RESEARCH_DB)throw Error('NO_DB');
  const saved=await env.RESEARCH_DB.prepare('INSERT INTO research_backup_runs (scheduled_at,finished_at,status,revision,error_code) VALUES (?,?,?,?,?)').bind(scheduledAt,new Date(clock()).toISOString(),result.status,revision,errorCode).run();
  if(saved?.meta?.changes!==1)throw Error('AUDIT_WRITE_FAILED');
 }catch{throw Error(errorCode?'BACKUP_AND_AUDIT_FAILED':'BACKUP_AUDIT_FAILED')}
 if(errorCode)throw Error(errorCode);
 return result;
}
export async function readBackupRuns(db,limit=30){
 if(![10,30,100].includes(limit))throw Error('INVALID_RUN_LIMIT');
 const res=await db.prepare('SELECT id,scheduled_at,finished_at,status,revision,error_code FROM research_backup_runs ORDER BY id DESC LIMIT ?').bind(limit).all();
 if(!Array.isArray(res?.results)||res.results.length>limit)throw Error('AUDIT_READ_FAILED');
 const runs=res.results.map(r=>({id:r.id,scheduledAt:r.scheduled_at,finishedAt:r.finished_at,status:r.status,revision:r.revision,errorCode:r.error_code}));
 return {limit,retention:100,runs,failed:runs.filter(r=>r.status==='FAILED').length,verified:runs.filter(r=>['CREATED_VERIFIED','EXISTING_VERIFIED'].includes(r.status)).length,noWorkspace:runs.filter(r=>r.status==='NO_WORKSPACE').length};
}

// Advisory retention preview only. Never delete objects, even when all checks pass.
export async function previewBackupRetention(bucket,keepDays=90,now=Date.now()){
 if(![30,60,90,180].includes(keepDays)||!Number.isFinite(now))throw Error('INVALID_RETENTION_POLICY');
 const cutoff=new Date(now-keepDays*86400000).toISOString().slice(0,10),items=[],seen=new Set();
 let cursor,scanned=0,ignored=0;
 do{
  const page=await bucket.list({prefix:BACKUP_PREFIX,limit:100,...(cursor?{cursor}:{})});
  if(!Array.isArray(page?.objects)||page.objects.length>100)throw Error('BACKUP_LIST_FAILED');
  scanned+=page.objects.length;if(scanned>1000)throw Error('RETENTION_SCAN_LIMIT');
  for(const o of page.objects){
   if(!o||typeof o.key!=='string'||seen.has(o.key))throw Error('BACKUP_LIST_FAILED');
   seen.add(o.key);const meta=parseBackupKey(o.key);
   if(!meta||!Number.isSafeInteger(o.size)||o.size<1||o.size>MAX_ENVELOPE){ignored++;continue}
   items.push({...meta,size:o.size});
  }
  if(!page.truncated)break;
  if(scanned>=1000)throw Error('RETENTION_SCAN_LIMIT');
  if(typeof page.cursor!=='string'||!page.cursor||page.cursor===cursor||!page.objects.length)throw Error('BACKUP_LIST_FAILED');
  cursor=page.cursor;
 }while(true);
 items.sort((a,b)=>b.dayUTC.localeCompare(a.dayUTC)||b.revision-a.revision);
 const rows=items.map((o,i)=>({...o,status:i<10?'KEEP_NEWEST_10':o.dayUTC>=cutoff?'KEEP_WITHIN_WINDOW':'REVIEW_CANDIDATE'}));
 const candidates=rows.filter(o=>o.status==='REVIEW_CANDIDATE'),sum=arr=>arr.reduce((s,o)=>s+o.size,0);
 return {mode:'PREVIEW_ONLY',asOf:new Date(now).toISOString(),keepDays,cutoffUTC:cutoff,minKeep:10,scanned,ignored,listedObjects:rows.length,listedBytes:sum(rows),candidateCount:candidates.length,candidateBytes:sum(candidates),rows};
}

// Bounded read-only audit: newest revision for each completed UTC schedule day.
// A failed read is not necessarily corruption; no data is restored or deleted.
export async function auditBackupIntegrity(bucket,days,normalize,now=Date.now(),{list=listResearchBackups,load=loadResearchBackup}={}){
 if(![1,3,7].includes(days)||!Number.isFinite(now))throw Error('INVALID_INTEGRITY_WINDOW');
 const day=new Date(now).toISOString().slice(0,10);
 const start=Date.parse(day+'T00:00:00Z')-(now<Date.parse(day+'T20:15:00Z')?86400000:0);
 const rows=[];
 for(let i=0;i<days;i++){
  const dayUTC=new Date(start-i*86400000).toISOString().slice(0,10);
  let items;
  try{items=await list(bucket,dayUTC)}catch{rows.push({dayUTC,revision:null,status:'LIST_FAILED'});continue}
  if(!items.length){rows.push({dayUTC,revision:null,status:'NO_BACKUP_FOUND'});continue}
  const revision=items[0].revision;
  try{
   const result=await load(bucket,dayUTC,revision,normalize);
   rows.push({dayUTC,revision,status:result?.integrity==='VERIFIED'?'VERIFIED':result===null?'MISSING_ON_READ':'READ_FAILED'});
  }catch(e){
   const invalid=['BACKUP_INTEGRITY_FAILED','BACKUP_METADATA_MISMATCH','INVALID_BACKUP_METADATA','INVALID_BACKUP_SIZE'].includes(e?.message)||e instanceof SyntaxError;
   rows.push({dayUTC,revision,status:invalid?'INVALID_BACKUP':'READ_FAILED'});
  }
 }
 const counts={};for(const status of ['VERIFIED','NO_BACKUP_FOUND','LIST_FAILED','MISSING_ON_READ','INVALID_BACKUP','READ_FAILED'])counts[status]=rows.filter(r=>r.status===status).length;
 return {mode:'LATEST_PER_DUE_DAY',asOf:new Date(now).toISOString(),days,counts,rows};
}

export const INTEGRITY_CRON='45 20 * * *'; // 03:45 Thailand time
const INTEGRITY_STATUSES=['VERIFIED','NO_BACKUP_FOUND','LIST_FAILED','MISSING_ON_READ','INVALID_BACKUP','READ_FAILED'];
function normalizeIntegrityReport(d,scheduledTime){
 if(!d||d.mode!=='LATEST_PER_DUE_DAY'||d.days!==3||!Array.isArray(d.rows)||d.rows.length!==3||d.asOf!==new Date(scheduledTime).toISOString())throw Error('INTEGRITY_REPORT_INVALID');
 const day=backupDate(scheduledTime),start=Date.parse(day+'T00:00:00Z')-(scheduledTime<Date.parse(day+'T20:15:00Z')?86400000:0);
 const counts=Object.fromEntries(INTEGRITY_STATUSES.map(s=>[s,0]));
 const rows=d.rows.map((r,i)=>{
  if(!r||r.dayUTC!==backupDate(start-i*86400000)||!INTEGRITY_STATUSES.includes(r.status))throw Error('INTEGRITY_REPORT_INVALID');
  if(['NO_BACKUP_FOUND','LIST_FAILED'].includes(r.status)?r.revision!==null:!Number.isSafeInteger(r.revision)||r.revision<1||r.revision>999999999999999)throw Error('INTEGRITY_REPORT_INVALID');
  counts[r.status]++;return {dayUTC:r.dayUTC,revision:r.revision,status:r.status};
 });
 if(INTEGRITY_STATUSES.some(s=>d.counts?.[s]!==counts[s]))throw Error('INTEGRITY_REPORT_INVALID');
 return {mode:'LATEST_PER_DUE_DAY',asOf:d.asOf,days:3,counts,rows};
}
export async function runScheduledIntegrityAudit(event,env,normalize,{audit=auditBackupIntegrity,clock=Date.now}={}){
 if(env.RESEARCH_BACKUP_ENABLED!=='1'||env.RESEARCH_INTEGRITY_AUDIT_ENABLED!=='1')return {status:'DISABLED'};
 if(event.cron!==INTEGRITY_CRON)return {status:'IGNORED_CRON'};
 const scheduledAt=new Date(event.scheduledTime).toISOString();
 let status='FAILED',report=null;
 try{
  if(!env.RESEARCH_BACKUP_BUCKET)throw Error('MISSING_BUCKET');
  report=normalizeIntegrityReport(await audit(env.RESEARCH_BACKUP_BUCKET,3,normalize,event.scheduledTime),event.scheduledTime);
  status=report.counts.VERIFIED===3?'VERIFIED':'REVIEW_REQUIRED';
 }catch{report=null;status='FAILED'}
 try{
  if(!env.RESEARCH_DB)throw Error('MISSING_DB');
  const result=await env.RESEARCH_DB.prepare('INSERT INTO research_integrity_runs (scheduled_at,finished_at,status,report) VALUES (?,?,?,?)').bind(scheduledAt,new Date(clock()).toISOString(),status,report?JSON.stringify(report):null).run();
  if(result?.meta?.changes!==1)throw Error('WRITE_FAILED');
 }catch{throw Error('INTEGRITY_AUDIT_LOG_FAILED')}
 if(status==='FAILED')throw Error('INTEGRITY_AUDIT_FAILED');
 // A missing workspace can legitimately mean no backup. Record review, do not treat it as corruption.
 return {status,report};
}
export async function readIntegrityRuns(db,limit=30){
 if(![10,30,60].includes(limit))throw Error('INVALID_INTEGRITY_LIMIT');
 const res=await db.prepare('SELECT id,scheduled_at,finished_at,status,report FROM research_integrity_runs ORDER BY id DESC LIMIT ?').bind(limit).all();
 if(!Array.isArray(res?.results)||res.results.length>limit)throw Error('INTEGRITY_LOG_READ_FAILED');
 const runs=res.results.map(r=>{
  if(!Number.isSafeInteger(r.id)||r.id<1||!Number.isFinite(Date.parse(r.scheduled_at))||!Number.isFinite(Date.parse(r.finished_at)))throw Error('INTEGRITY_LOG_INVALID');
  const report=r.report===null?null:normalizeIntegrityReport(JSON.parse(r.report),Date.parse(r.scheduled_at));
  const status=report===null?'FAILED':report.counts.VERIFIED===3?'VERIFIED':'REVIEW_REQUIRED';
  if(r.status!==status)throw Error('INTEGRITY_LOG_INVALID');
  return {id:r.id,scheduledAt:r.scheduled_at,finishedAt:r.finished_at,status,report};
 });
 return {limit,retention:60,runs};
}
