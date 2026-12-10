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
