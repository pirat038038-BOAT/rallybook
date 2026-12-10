import {identitySports,normalizeIdentityMapping} from './identity.mjs';
// Independent private identity backup namespace; never overwrite existing objects.
export const IDENTITY_BACKUP_CRON='30 20 * * *'; // 03:30 Thailand time, following day
const MAX=1000000,MAX_ENVELOPE=2200000;
const encode=s=>new TextEncoder().encode(s);
async function sha256(bytes){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('')}
function validDay(s){return typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s}
function validRev(n){return Number.isSafeInteger(n)&&n>=1&&n<=999999999999999}
function identityKey(sport,day,revision){
 if(!identitySports.includes(sport)||!validDay(day)||!validRev(revision))throw Error('INVALID_IDENTITY_BACKUP_KEY');
 return 'research-identity/v1/'+sport+'/'+day+'/r'+revision+'.json';
}
export async function buildIdentityBackup(row,scheduledTime,{digest=sha256,encodeBytes=encode}={}){
 if(!row||!Number.isFinite(scheduledTime)||!validRev(row.revision)||typeof row.updated_at!=='string'||!Number.isFinite(Date.parse(row.updated_at)))throw Error('INVALID_IDENTITY_ROW');
 const dayUTC=new Date(scheduledTime).toISOString().slice(0,10),key=identityKey(row.sport,dayUTC,row.revision);
 const payload=normalizeIdentityMapping(row.payload,row.sport),bytes=encodeBytes(payload);
 if(bytes.byteLength>MAX)throw Error('IDENTITY_BACKUP_TOO_LARGE');
 const checksum=await digest(bytes);if(!/^[a-f0-9]{64}$/.test(checksum))throw Error('INVALID_CHECKSUM');
 const envelope={schema:'rallybook-identity-backup-v1',sport:row.sport,dayUTC,revision:row.revision,updatedAt:row.updated_at,sha256:checksum,mapping:JSON.parse(payload)};
 const body=JSON.stringify(envelope);if(encodeBytes(body).byteLength>MAX_ENVELOPE)throw Error('IDENTITY_BACKUP_TOO_LARGE');
 return {key,envelope,body};
}
export async function verifyIdentityBackup(raw,expected,{digest=sha256,encodeBytes=encode}={}){
 if(typeof raw!=='string'||encodeBytes(raw).byteLength>MAX_ENVELOPE)throw Error('INVALID_IDENTITY_BACKUP_SIZE');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-identity-backup-v1'||d.sport!==expected.sport||d.dayUTC!==expected.dayUTC||d.revision!==expected.revision||d.updatedAt!==expected.updatedAt||d.sha256!==expected.sha256)throw Error('IDENTITY_BACKUP_METADATA_MISMATCH');
 identityKey(d.sport,d.dayUTC,d.revision);
 if(typeof d.updatedAt!=='string'||!Number.isFinite(Date.parse(d.updatedAt))||!/^[a-f0-9]{64}$/.test(d.sha256))throw Error('INVALID_IDENTITY_BACKUP_METADATA');
 const payload=normalizeIdentityMapping(JSON.stringify(d.mapping),d.sport),bytes=encodeBytes(payload);
 if(bytes.byteLength>MAX||await digest(bytes)!==d.sha256)throw Error('IDENTITY_BACKUP_INTEGRITY_FAILED');
 return {...expected,mapping:JSON.parse(payload),integrity:'VERIFIED'};
}
export async function runScheduledIdentityBackup(event,env,deps={}){
 if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return {status:'DISABLED'};
 if(event.cron!==IDENTITY_BACKUP_CRON)return {status:'IGNORED_CRON'};
 if(!env.RESEARCH_DB||!env.RESEARCH_IDENTITY_BACKUP_BUCKET)throw Error('IDENTITY_BACKUP_BINDINGS_REQUIRED');
 const res=await env.RESEARCH_DB.prepare('SELECT sport,revision,payload,updated_at FROM research_identity_mapping ORDER BY sport').all();
 if(!Array.isArray(res?.results)||res.results.length>5)throw Error('IDENTITY_BACKUP_READ_FAILED');
 const rows=new Map();for(const row of res.results){if(!identitySports.includes(row.sport)||rows.has(row.sport))throw Error('INVALID_IDENTITY_ROW');rows.set(row.sport,row)}
 const bucket=env.RESEARCH_IDENTITY_BACKUP_BUCKET,results=[];
 // Continue with other sports even when one backup fails; never report overall success after partial failure.
 for(const sport of identitySports){
  const row=rows.get(sport);if(!row){results.push({sport,status:'NO_MAPPING'});continue}
  try{
   const b=await buildIdentityBackup(row,event.scheduledTime,deps);
   const put=await bucket.put(b.key,b.body,{onlyIf:{etagDoesNotMatch:'*'},httpMetadata:{contentType:'application/json'}});
   const saved=await bucket.get(b.key);
   if(!saved||!Number.isSafeInteger(saved.size)||saved.size<1||saved.size>MAX_ENVELOPE)throw Error('IDENTITY_BACKUP_READBACK_FAILED');
   await verifyIdentityBackup(await saved.text(),b.envelope,deps);
   results.push({sport,revision:row.revision,status:put?'CREATED_VERIFIED':'EXISTING_VERIFIED'});
  }catch{results.push({sport,status:'FAILED'})}
 }
 return {status:results.some(r=>r.status==='FAILED')?'FAILED':rows.size?'VERIFIED':'NO_MAPPING',results};
}
export async function loadIdentityBackup(bucket,sport,dayUTC,revision,deps={}){
 const key=identityKey(sport,dayUTC,revision),obj=await bucket.get(key);
 if(!obj)return null;
 if(!Number.isSafeInteger(obj.size)||obj.size<1||obj.size>MAX_ENVELOPE)throw Error('INVALID_IDENTITY_BACKUP_SIZE');
 const raw=await obj.text(),d=JSON.parse(raw);
 if(!d||typeof d.updatedAt!=='string'||!Number.isFinite(Date.parse(d.updatedAt))||typeof d.sha256!=='string'||!/^[a-f0-9]{64}$/.test(d.sha256))throw Error('INVALID_IDENTITY_BACKUP_METADATA');
 return verifyIdentityBackup(raw,{sport,dayUTC,revision,updatedAt:d.updatedAt,sha256:d.sha256},deps);
}

export async function listIdentityBackups(bucket,sport,dayUTC){
 const prefix=identityKey(sport,dayUTC,1).replace(/r1\.json$/,'');
 const backups=[],seen=new Set();let scanned=0,cursor=null;
 do{
  const page=await bucket.list({prefix,limit:100,...(cursor?{cursor}:{})});
  if(!Array.isArray(page?.objects)||page.objects.length>100)throw Error('IDENTITY_BACKUP_LIST_FAILED');
  scanned+=page.objects.length;if(scanned>500)throw Error('IDENTITY_BACKUP_LIST_LIMIT');
  for(const o of page.objects){
   if(!o||typeof o.key!=='string'||seen.has(o.key))throw Error('IDENTITY_BACKUP_LIST_FAILED');
   seen.add(o.key);
   if(!o.key.startsWith(prefix))continue;
   const match=o.key.slice(prefix.length).match(/^r([1-9]\d{0,14})\.json$/);
   if(!match||!Number.isSafeInteger(o.size)||o.size<1||o.size>MAX_ENVELOPE)continue;
   const uploadedAt=o.uploaded instanceof Date&&Number.isFinite(o.uploaded.getTime())?o.uploaded.toISOString():null;
   backups.push({revision:Number(match[1]),size:o.size,uploadedAt});
  }
  if(!page.truncated)break;
  if(scanned>=500)throw Error('IDENTITY_BACKUP_LIST_LIMIT');
  if(typeof page.cursor!=='string'||!page.cursor||page.cursor===cursor||!page.objects.length)throw Error('IDENTITY_BACKUP_LIST_FAILED');
  cursor=page.cursor;
 }while(true);
 return {sport,dayUTC,backups:backups.sort((a,b)=>b.revision-a.revision),scanned,ignored:scanned-backups.length,integrity:'NOT_CHECKED'};
}

// Read-only integrity audit: latest listed revision for each sport and due UTC day.
// Missing files may mean there was no mapping at backup time, not a confirmed failure.
export const IDENTITY_INTEGRITY_CRON='0 21 * * *'; // 04:00 Thailand time
export async function auditIdentityBackups(bucket,days=3,now=Date.now(),{list=listIdentityBackups,load=loadIdentityBackup}={}){
 if(![1,3,7].includes(days)||!Number.isFinite(now))throw Error('INVALID_IDENTITY_AUDIT_WINDOW');
 const today=new Date(now).toISOString().slice(0,10),start=Date.parse(today+'T00:00:00Z')-(now<Date.parse(today+'T20:30:00Z')?86400000:0);
 const statuses=['VERIFIED','NO_BACKUP_FOUND','LIST_FAILED','MISSING_ON_READ','READ_OR_VALIDATION_FAILED','INVALID_OBJECTS_FOUND'];
 const counts=Object.fromEntries(statuses.map(s=>[s,0])),rows=[];
 for(let i=0;i<days;i++){
  const dayUTC=new Date(start-i*86400000).toISOString().slice(0,10);
  for(const sport of identitySports){
   let revision=null,ignored=null,status;
   try{
    const inventory=await list(bucket,sport,dayUTC);
    if(!inventory||inventory.sport!==sport||inventory.dayUTC!==dayUTC||!Array.isArray(inventory.backups)||!Number.isSafeInteger(inventory.ignored)||inventory.ignored<0)throw Error('INVALID_INVENTORY');
    ignored=inventory.ignored;revision=inventory.backups[0]?.revision??null;
   }catch{status='LIST_FAILED'}
   if(!status){
    if(revision===null)status=ignored?'INVALID_OBJECTS_FOUND':'NO_BACKUP_FOUND';
    else{
     try{
      const d=await load(bucket,sport,dayUTC,revision);
      status=d===null?'MISSING_ON_READ':d.integrity==='VERIFIED'&&d.sport===sport&&d.dayUTC===dayUTC&&d.revision===revision?(ignored?'INVALID_OBJECTS_FOUND':'VERIFIED'):'READ_OR_VALIDATION_FAILED';
     }catch{status='READ_OR_VALIDATION_FAILED'}
    }
   }
   counts[status]++;rows.push({sport,dayUTC,revision,ignored,status});
  }
 }
 return {schema:'rallybook-identity-integrity-v1',asOf:new Date(now).toISOString(),days,mode:'LATEST_PER_SPORT_DUE_DAY',counts,rows};
}
export async function runScheduledIdentityIntegrity(event,env,{audit=auditIdentityBackups}={}){
 if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||env.RESEARCH_IDENTITY_INTEGRITY_ENABLED!=='1')return {status:'DISABLED'};
 if(event.cron!==IDENTITY_INTEGRITY_CRON)return {status:'IGNORED_CRON'};
 if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)throw Error('IDENTITY_BACKUP_BINDINGS_REQUIRED');
 const report=await audit(env.RESEARCH_IDENTITY_BACKUP_BUCKET,3,event.scheduledTime);
 // Missing files are an attention state, not proof of corruption.
 const status=report.counts.VERIFIED===report.rows.length?'VERIFIED':'REVIEW_REQUIRED';
 // Fixed diagnostic only; no mappings, tokens or raw errors are logged.
 console.log('IDENTITY_INTEGRITY_'+status);
 return {status,report};
}
