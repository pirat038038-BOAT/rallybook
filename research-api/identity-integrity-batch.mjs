// Read-only paginated verification. Inventory fingerprint binds metadata, not object contents.
import {previewIdentityRetention} from './identity-retention.mjs';
import {loadIdentityBackup} from './identity-backup.mjs';
import {identitySports} from './identity.mjs';
const LIMIT=10;
async function fingerprint(value){
 const bytes=new TextEncoder().encode(JSON.stringify(value));
 return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
}
export async function verifyIdentityBatch(bucket,sport,keepDays,offset,expected,now=Date.now(),{preview=previewIdentityRetention,load=loadIdentityBackup,digest=fingerprint}={}){
 if(!identitySports.includes(sport)||![30,60,90,180,365].includes(keepDays)||!Number.isSafeInteger(offset)||offset<0||offset>5000||offset%LIMIT!==0||!Number.isFinite(now)||(offset===0?expected!==null:typeof expected!=='string'||!/^[a-f0-9]{64}$/.test(expected)))throw Error('INVALID_INTEGRITY_BATCH_SCOPE');
 const plan=await preview(bucket,keepDays,now),all=plan.rows.filter(r=>r.sport===sport);
 const inventoryId=await digest([sport,keepDays,plan.cutoffUTC,plan.ignored,all.map(r=>[r.dayUTC,r.revision,r.size,r.status])]);
 if(!/^[a-f0-9]{64}$/.test(inventoryId))throw Error('INTEGRITY_BATCH_FAILED');
 if(expected!==null&&expected!==inventoryId)throw Error('INVENTORY_CHANGED');
 if(offset>0&&offset>=all.length)throw Error('INVALID_INTEGRITY_BATCH_SCOPE');
 const rows=[],counts={VERIFIED:0,MISSING_ON_READ:0,READ_OR_VALIDATION_FAILED:0};
 for(const row of all.slice(offset,offset+LIMIT)){
  let status;
  try{
   const value=await load(bucket,sport,row.dayUTC,row.revision);
   status=value===null?'MISSING_ON_READ':value?.integrity==='VERIFIED'&&value.sport===sport&&value.dayUTC===row.dayUTC&&value.revision===row.revision?'VERIFIED':'READ_OR_VALIDATION_FAILED';
  }catch{status='READ_OR_VALIDATION_FAILED'}
  counts[status]++;rows.push({sport,dayUTC:row.dayUTC,revision:row.revision,size:row.size,retentionStatus:row.status,status});
 }
 const nextOffset=offset+rows.length<all.length?offset+rows.length:null;
 const operations={listCalls:plan.listCalls,listCallBudget:plan.listCallBudget,pageLimit:plan.pageLimit,objectReadAttempts:rows.length,inventorySource:plan.inventorySource??'FRESH',inventoryAsOf:plan.inventoryAsOf??plan.asOf};
 return {schema:'rallybook-identity-integrity-batch-v1',mode:'READ_ONLY_BATCH',sport,keepDays,cutoffUTC:plan.cutoffUTC,asOf:plan.asOf,inventoryId,inventoryIgnored:plan.ignored,total:all.length,offset,limit:LIMIT,nextOffset,counts,operations,rows};
}
