/* RC5: offline analytics from the existing approved public data pipeline. */
(function(root){
'use strict';
const sports=['tennis','football','basketball','volleyball','badminton'],schema='rallybook.research.auto.v1';
const stamp=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const count=v=>Number.isSafeInteger(v)&&v>=0;
const pct=v=>v===null||typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100;
const iso=t=>new Date(t).toISOString().slice(0,10),DAY=86400000;
function windowFor(now){
 if(!Number.isFinite(now))throw Error('Invalid clock');
 const today=iso(now+7*3600000),t=Date.parse(today+'T00:00:00Z');
 return {today,from:iso(t-90*DAY),split:iso(t-21*DAY),to:iso(t-DAY)};
}
function build(io,lib,now){
 const w=windowFor(now),{R,E,P,M,G,F,Q,L,K}=lib,errors=[],docs={};
 for(const [k,path] of Object.entries({tennis:'daily/index.json',sports:'sports-daily/index.json',enrichment:'sports-daily/enrichment-health.json',health:'daily/update-health.json'})){
  try{docs[k]=io.json(path)}catch{errors.push(k)}
 }
 const report={schema,modelOrientation:'tennis_lexical_participant_key_v1',generatedAt:new Date(now).toISOString(),window:w,indexAt:docs.tennis?.lastSuccessAt||docs.tennis?.updatedAt||null,sportsIndexAt:docs.sports?.updatedAt||null,healthAt:docs.health?.generatedAt||null,oddsAt:docs.health?.oddsFreshness?.generatedAt||null,errors,sports:[]};
 for(const sport of sports){
  const r={sport,status:'unavailable',archiveAt:null,scope:null,accepted:null,excluded:null,duplicates:null,scoped:null,trainN:null,testCandidates:null,testN:null,ratings:null,weightN:null,models:[],missingDays:[],snapshot:null,fresh:null,footballEvidence:null};
  try{const v=R.summarize(R.rowsFor(sport,docs,w.today,w.today));r.snapshot={matches:v.matches,priced:v.priced,coverage:v.coverage};const f=R.freshPrimary(sport,docs.health,w.today,now);r.fresh={market:f.market,matches:f.matches,complete:f.complete,coverage:f.coverage}}catch{errors.push(sport+':coverage')}
  try{
   let sample;
   if(sport==='tennis'){
    const days=[];for(let t=Date.parse(w.from);t<=Date.parse(w.to);t+=DAY){const d=iso(t);try{days.push(E.adapt(io.gz('daily/dates/'+d+'.json.gz'),d))}catch{r.missingDays.push(d)}}
    if(r.missingDays.length){r.status='incomplete_archive';report.sports.push(r);continue}
    sample=P.fromTennis(days);r.archiveAt=report.indexAt;
   }else{
    const doc=io.gz('sports-detail/'+sport+'/history.json.gz');sample=P.fromSports(doc,sport);r.archiveQuality=sample.quality||null;r.archiveAt=doc.generatedAt||null;
    if(sport==='football'){const a=F.adapt(doc,P);r.footballEvidence={counts:a.counts,reasons:a.reasons}}
   }
   const rows=sample.rows.filter(v=>v.date>=w.from&&v.date<=w.to);
   r.accepted=rows.length;r.excluded=sample.excluded;r.duplicates=sample.duplicates;
   if(L){try{r.breakdown=L.build(rows,sport,w,P,M,G,K)}catch{errors.push(sport+':scope_breakdown')}}
   // Select the largest TRAINING scope, not the best test score or holdout sample size.
   const selected=P.scopes(rows.filter(v=>v.date<w.split))[0];
   if(!selected){r.status='insufficient_training';report.sports.push(r);continue}
   r.scope={provider:selected.provider,gender:selected.gender,discipline:selected.discipline};
   const a=M.compare(rows,{sport,scope:selected.key,from:w.from,split:w.split,to:w.to,recent:10,surface:'',advanced:true},G);
   r.scoped=a.count;r.trainN=a.trainRows;r.testCandidates=a.testCandidates;r.testN=a.testN;r.eligibility=a.eligibility||null;r.ratings=a.ratings.length;r.weightN=a.weightN;
   r.models=M.report(a).map(v=>({name:v.name,n:v.n,brier:v.brier,logloss:v.logloss,accuracy:v.accuracy}));
   r.status=r.models.length?'ready':'insufficient_test';
  }catch{r.status='analysis_error';r.models=[];errors.push(sport+':analysis')}
  report.sports.push(r);
 }
 if(Q){for(const [k,path] of Object.entries({quota:'odds-history/free-quota-plan.json',fallback:'sports-daily/fallback-odds-health.json',reconcile:'daily/reconciliation-report.json'})){try{docs[k]=io.json(path)}catch{errors.push(k)}}report.monitor=Q.build(docs,report)}
 return report;
}
function validate(report){
 if(report?.schema!==schema||stamp(report.generatedAt)===null||!Array.isArray(report.sports)||report.sports.length!==5||report.sports.some((r,i)=>r?.sport!==sports[i])||!Array.isArray(report.errors))throw Error('Invalid auto-analysis report');
 const w=report.window;if(!w||!['today','from','split','to'].every(k=>dayOk(w[k]))||JSON.stringify(w)!==JSON.stringify(windowFor(stamp(report.generatedAt))))throw Error('Invalid analysis dates');
 for(const r of report.sports){
  if(!['ready','insufficient_test','insufficient_training','incomplete_archive','analysis_error','unavailable'].includes(r.status)||!Array.isArray(r.models)||!Array.isArray(r.missingDays))throw Error('Invalid sport status');
  if(!['accepted','excluded','duplicates','scoped','trainN','testCandidates','testN','ratings','weightN'].every(k=>r[k]===null||count(r[k])))throw Error('Invalid sample counts');
  if(r.status==='ready'&&(!count(r.testN)||r.testN<20||!r.scope||r.models.length!==(r.sport==='football'?6:7)))throw Error('Incomplete model report');
  if(r.status!=='ready'&&r.models.length)throw Error('Unexpected model scores');
  for(const m of r.models){if(typeof m.name!=='string'||m.n!==r.testN||![m.brier,m.logloss,m.accuracy].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0)||m.brier>1||m.accuracy>1)throw Error('Invalid metrics')}
  for(const x of [r.snapshot,r.fresh])if(x&&!pct(x.coverage))throw Error('Invalid coverage');
 }
 return report;
}
function freshness(report,now){
 validate(report);const t=stamp(report.generatedAt);
 if(!Number.isFinite(now)||now<t-60000)return 'clock_mismatch';
 return now-t>3600000?'stale':'current';
}
function freshOdds(report,now){const t=stamp(report.oddsAt);return freshness(report,now)==='current'&&t!==null&&now>=t&&now-t<=3600000&&windowFor(now).today===report.window.today}
const api={sports,schema,windowFor,build,validate,freshness,freshOdds};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchAuto=api;
})(typeof globalThis!=='undefined'?globalThis:this);
