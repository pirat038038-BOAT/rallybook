/* RC15: report eligibility and exclusive rejection counts, not a completeness score. */
(function(root){
'use strict';
const reasonKeys=['identity','scope','date_time','not_completed','source_conflict','nonstandard_result','score','winner_mismatch'];
const n=x=>Number.isSafeInteger(x)&&x>=0;
function providerRows(report){
 return report.sports.flatMap(s=>(s.archiveQuality||[]).map(q=>{
  if(![q.raw,q.accepted,q.excluded,q.duplicates].every(n)||q.raw!==q.accepted+q.excluded+q.duplicates||reasonKeys.reduce((a,k)=>a+(q.reasons[k]||0),0)!==q.excluded)throw Error('Invalid archive quality counts');
  return {sport:s.sport,provider:q.provider,raw:q.raw,accepted:q.accepted,excluded:q.excluded,duplicates:q.duplicates,acceptancePct:q.raw?100*q.accepted/q.raw:null,...Object.fromEntries(reasonKeys.map(k=>[k,q.reasons[k]||0]))};
 }));
}
function eligibilityRows(report){
 return report.sports.flatMap(s=>(s.breakdown?.scopes||[]).filter(v=>v.eligibility).map(v=>{
  const e=v.eligibility;
  if(![v.testCandidates,v.testN,e.bothReady,e.aOnlyMissing,e.bOnlyMissing,e.bothMissing,e.priorSlotsMissing].every(n)||e.bothReady!==v.testN||e.bothReady+e.aOnlyMissing+e.bOnlyMissing+e.bothMissing!==v.testCandidates)throw Error('Invalid eligibility counts');
  return {sport:s.sport,...v.scope,train:v.train,testCandidates:v.testCandidates,testN:v.testN,eligiblePct:v.testCandidates?100*v.testN/v.testCandidates:null,minimumTestGap:Math.max(0,20-v.testN),...e};
 }));
}
const api={reasonKeys,providerRows,eligibilityRows};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchQualityAudit=api;
})(typeof globalThis!=='undefined'?globalThis:this);
