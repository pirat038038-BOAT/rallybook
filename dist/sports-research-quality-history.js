/* RC19: observed daily quality snapshots, not reconstructed data. */
(function(root){
'use strict';
const schema='rallybook.research.quality-history.v1',sports=['tennis','football','basketball','volleyball','badminton'],DAY=86400000;
const count=x=>Number.isSafeInteger(x)&&x>=0,stamp=x=>typeof x==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(x)?Date.parse(x):NaN;
const day=t=>new Date(t+7*3600000).toISOString().slice(0,10);
const fields=['raw','accepted','scopeRejected','testCandidates','testN','selectedScopes','readyScopes'];
function point(r){
 const t=stamp(r.generatedAt);if(!Number.isFinite(t)||r.window?.today!==day(t)||r.sports?.length!==5)throw Error('Invalid quality observation');
 return {at:r.generatedAt,day:day(t),sports:sports.map((sport,i)=>{
  const s=r.sports[i];if(s.sport!==sport)throw Error('Sport mismatch');
  let raw=null,accepted=null,scopeRejected=null,testCandidates=null,testN=null,selectedScopes=null,readyScopes=null;
  if(Array.isArray(s.archiveQuality)&&s.archiveQuality.every(v=>[v.raw,v.accepted,v.excluded,v.duplicates,v.reasons?.scope??0].every(count)&&v.raw===v.accepted+v.excluded+v.duplicates&&(v.reasons?.scope??0)<=v.excluded)){
   raw=s.archiveQuality.reduce((n,v)=>n+v.raw,0);accepted=s.archiveQuality.reduce((n,v)=>n+v.accepted,0);scopeRejected=s.archiveQuality.reduce((n,v)=>n+(v.reasons?.scope??0),0);
  }
  const scopes=s.breakdown?.scopes;
  if(Array.isArray(scopes)&&scopes.every(v=>['ready','insufficient_test'].includes(v.status)&&count(v.testCandidates)&&count(v.testN)&&v.testN<=v.testCandidates)){
   selectedScopes=scopes.length;readyScopes=scopes.filter(v=>v.status==='ready').length;testCandidates=scopes.reduce((n,v)=>n+v.testCandidates,0);testN=scopes.reduce((n,v)=>n+v.testN,0);
  }
  return {sport,raw,accepted,scopeRejected,testCandidates,testN,selectedScopes,readyScopes};
 })};
}
function validate(h){
 if(h?.schema!==schema||!Array.isArray(h.daily)||h.daily.length>90)throw Error('Invalid quality history');
 let prior='';for(const p of h.daily){
  const t=stamp(p.at);if(!Number.isFinite(t)||p.day!==day(t)||p.day<=prior||!Array.isArray(p.sports)||p.sports.length!==5)throw Error('Invalid quality date');prior=p.day;
  for(let i=0;i<5;i++){const s=p.sports[i];if(s.sport!==sports[i]||!fields.every(k=>s[k]===null||count(s[k]))||[s.raw,s.accepted,s.scopeRejected].some(v=>(v===null)!==(s.raw===null))||[s.testCandidates,s.testN,s.selectedScopes,s.readyScopes].some(v=>(v===null)!==(s.testCandidates===null))||s.accepted+s.scopeRejected>s.raw||s.testN>s.testCandidates||s.readyScopes>s.selectedScopes)throw Error('Invalid quality counts')}
 }
 return h;
}
function append(old,r){
 const p=point(r),t=stamp(p.at);if(old)validate(old);
 if(old?.daily.length&&stamp(old.daily.at(-1).at)>t)throw Error('Out-of-order quality observation');
 const m=new Map((old?.daily||[]).map(v=>[v.day,v]));m.set(p.day,p);
 const cutoff=new Date(Date.parse(p.day)-89*DAY).toISOString().slice(0,10);
 return validate({schema,daily:[...m.values()].filter(v=>v.day>=cutoff).sort((a,b)=>a.day.localeCompare(b.day)).slice(-90)});
}
const pct=(n,c)=>count(n)&&n>0&&count(c)?100*c/n:null;
function rows(h,sport){validate(h);if(!sports.includes(sport))throw Error('Invalid sport');
 return h.daily.map(p=>{const s=p.sports.find(v=>v.sport===sport);return {day:p.day,at:p.at,...s,acceptancePct:pct(s.raw,s.accepted),scopeRejectedPct:pct(s.raw,s.scopeRejected),eligibilityPct:pct(s.testCandidates,s.testN)}})}
const api={point,validate,append,rows};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchQualityHistory=api;
})(typeof globalThis!=='undefined'?globalThis:this);
