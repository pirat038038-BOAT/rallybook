// Bounded read-only pre-retention integrity review. No deletion or authorization to delete.
import {previewIdentityRetention} from './identity-retention.mjs';
import {loadIdentityBackup} from './identity-backup.mjs';
import {identitySports} from './identity.mjs';
const LIMIT=10;
export async function reviewIdentityRetentionIntegrity(bucket,sport,keepDays=90,now=Date.now(),{preview=previewIdentityRetention,load=loadIdentityBackup}={}){
 if(!identitySports.includes(sport)||![30,60,90,180,365].includes(keepDays)||!Number.isFinite(now))throw Error('INVALID_RETENTION_CHECK_SCOPE');
 const plan=await preview(bucket,keepDays,now);
 const all=plan.rows.filter(r=>r.sport===sport),candidates=all.filter(r=>r.status==='REVIEW_CANDIDATE'),protectedRows=all.filter(r=>r.status!=='REVIEW_CANDIDATE');
 // Inspect retained copies first: newest object and up to four distinct-revision anchors.
 const selectedProtected=[],seenRevisions=new Set();
 for(const row of protectedRows){
  if(seenRevisions.has(row.revision))continue;
  selectedProtected.push(row);seenRevisions.add(row.revision);
  if(selectedProtected.length===5)break;
 }
 // Inspect oldest candidates first, limited to the remaining per-request budget.
 const selectedCandidates=candidates.slice().reverse().slice(0,LIMIT-selectedProtected.length);
 const rows=[];
 for(const row of [...selectedProtected,...selectedCandidates]){
  let status;
  try{
   const verified=await load(bucket,row.sport,row.dayUTC,row.revision);
   status=verified===null?'MISSING_ON_READ':verified?.integrity==='VERIFIED'&&verified.sport===row.sport&&verified.dayUTC===row.dayUTC&&verified.revision===row.revision?'VERIFIED':'READ_OR_VALIDATION_FAILED';
  }catch{status='READ_OR_VALIDATION_FAILED'}
  rows.push({sport:row.sport,dayUTC:row.dayUTC,revision:row.revision,size:row.size,retentionStatus:row.status,role:row.status==='REVIEW_CANDIDATE'?'CANDIDATE':'PROTECTED',status});
 }
 const checkedProtected=rows.filter(r=>r.role==='PROTECTED'),checkedCandidates=rows.filter(r=>r.role==='CANDIDATE');
 const counts={VERIFIED:0,MISSING_ON_READ:0,READ_OR_VALIDATION_FAILED:0};
 for(const row of rows)counts[row.status]++;
 const outcome=!all.length?'NO_VALID_OBJECTS':counts.MISSING_ON_READ||counts.READ_OR_VALIDATION_FAILED?'REVIEW_REQUIRED':!candidates.length?'NO_CANDIDATES':'SAMPLE_VERIFIED';
 return {schema:'rallybook-identity-retention-check-v1',mode:'READ_ONLY_SAMPLE',sport,asOf:plan.asOf,keepDays,cutoffUTC:plan.cutoffUTC,limit:LIMIT,inventoryIgnored:plan.ignored,listedObjects:all.length,protectedObjects:protectedRows.length,candidateObjects:candidates.length,checkedProtected:checkedProtected.length,checkedCandidates:checkedCandidates.length,uncheckedProtected:protectedRows.length-checkedProtected.length,uncheckedCandidates:candidates.length-checkedCandidates.length,counts,outcome,rows};
}
