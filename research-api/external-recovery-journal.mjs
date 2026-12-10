// Private append-only observation journal, separate from active recovery state.
import {mkdir,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
const outcomes=['FAILURE_TRACKED','RECOVERY_PENDING','DELIVERY_FAILED','RECEIVER_ACCEPTED','ACCEPTED_CLEAR_FAILED','PENDING_SUPERSEDED'];
const responseStates=['NO_REVIEW_FLAGS','REVIEW_REQUIRED','AWAITING_COMPLETION'];
export function buildRecoveryJournalRecord(state,outcome,at){
 if(!outcomes.includes(outcome)||!Number.isFinite(at)||!state||!validTime(state.firstFailedAt)||!validTime(state.lastFailedAt)||state.firstFailedAt>state.lastFailedAt)throw Error('RECOVERY_JOURNAL_INVALID');
 const recordedAt=new Date(at).toISOString();
 if(recordedAt<state.lastFailedAt)throw Error('RECOVERY_JOURNAL_INVALID');
 let recoveredAt=null,responseStatus=null,classification=null;
 if(outcome==='FAILURE_TRACKED'){
  if(state.phase!=='FAILED')throw Error('RECOVERY_JOURNAL_INVALID');
 }else{
  if(state.phase!=='PENDING'||!validTime(state.recoveredAt)||state.recoveredAt<=state.lastFailedAt||recordedAt<state.recoveredAt||!responseStates.includes(state.responseStatus)||!['RESPONSE_OBSERVED','RESPONSE_AFTER_LONG_GAP'].includes(state.classification))throw Error('RECOVERY_JOURNAL_INVALID');
  recoveredAt=state.recoveredAt;responseStatus=state.responseStatus;classification=state.classification;
  if(classification!==(Date.parse(recoveredAt)-Date.parse(state.lastFailedAt)>90*60000?'RESPONSE_AFTER_LONG_GAP':'RESPONSE_OBSERVED'))throw Error('RECOVERY_JOURNAL_INVALID');
 }
 return {schema:'rallybook-external-recovery-journal-v1',incidentKey:'research-external-incident:'+state.firstFailedAt,outcome,recordedAt,firstFailedAt:state.firstFailedAt,lastFailedAt:state.lastFailedAt,recoveredAt,responseStatus,classification,eventKey:recoveredAt?'research-external-recovery:'+state.firstFailedAt+':'+recoveredAt:null};
}
export async function appendRecoveryJournal(dir,state,outcome,at,{makeDir=mkdir,write=writeFile,id=randomUUID,joinPath=join}={}){
 if(typeof dir!=='string'||!dir.trim()||dir.length>4096)throw Error('RECOVERY_JOURNAL_INVALID');
 const record=buildRecoveryJournalRecord(state,outcome,at),uuid=id();
 if(typeof uuid!=='string'||!/^[a-f0-9-]{36}$/.test(uuid))throw Error('RECOVERY_JOURNAL_WRITE_FAILED');
 try{
  const folder=joinPath(dir,'incident-journal');
  await makeDir(folder,{recursive:true,mode:0o700});
  await write(joinPath(folder,record.recordedAt.replace(/[:.]/g,'-')+'-'+uuid+'.json'),JSON.stringify(record)+'\n',{encoding:'utf8',flag:'wx',mode:0o600});
 }catch{throw Error('RECOVERY_JOURNAL_WRITE_FAILED')}
 return record;
}
