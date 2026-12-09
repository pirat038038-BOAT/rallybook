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
