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
