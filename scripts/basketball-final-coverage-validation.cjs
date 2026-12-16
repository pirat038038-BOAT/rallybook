'use strict';
// Advisory validation: compare stored boards at one clock. No source requests,
// no publication and no claim of worldwide fixture completeness.
const assert=require('node:assert/strict');
const A=require('./basketball-daily-column-audit.cjs');
const I=require('./basketball-refresh-integrity.cjs');
const R=require('./basketball-daily-recovery-routing.cjs');
const pct=(n,d)=>d?Math.round(10000*n/d)/100:null;
function observe(reader,date,now){
 let r;
 try{r=reader(date,now);}catch{return {date,status:'board_unavailable'};}
 try{
  if(r.date!==date||Date.parse(r.checkedAt)!==now)throw Error('scope');
  const plan=R.build(r); // validates fixture-to-column reconciliation
  return {date,status:'observed',rows:r.rows,fixtures:r.fixtureCells,columns:plan.columns,
   unmeasured:plan.unmeasured,boardAgeState:r.qualitySummary?.boardAgeState??'unknown'};
 }catch{return {date,status:'invalid_audit'};}
}
function build(now,baselineReader,currentReader){
 if(!Number.isFinite(now))throw Error('invalid clock');
 const date=A.bangkokDate(now),start=Date.parse(date+'T00:00:00Z');
 const dates=Array.from({length:5},(_,i)=>new Date(start+(i-2)*86400000).toISOString().slice(0,10));
 const before=dates.map(d=>observe(baselineReader,d,now)),after=dates.map(d=>observe(currentReader,d,now));
 const checkedAt=new Date(now).toISOString();
 const snapshot=days=>({checkedAt,days:days.map(d=>({date:d.date,status:d.status,fixtures:d.fixtures||[]}))});
 const matched=I.compare(snapshot(before),snapshot(after));
 const days=after.map((cur,i)=>{
  const old=before[i],m=matched.days[i],b=new Map((old.columns||[]).map(c=>[c.name,c])),a=new Map((cur.columns||[]).map(c=>[c.name,c]));
  const fields=[...new Set([...a.keys(),...b.keys()])].sort().map(name=>{
   const x=b.get(name),y=a.get(name),f=m.fields?.find(f=>f.name===name);
   const n=f?f.retained+f.recovered+f.lost+f.stillMissing:0;
   return {name,baseline:x??null,current:y??null,
    deltaPp:x?.coveragePct!=null&&y?.coveragePct!=null?Math.round((y.coveragePct-x.coveragePct)*100)/100:null,
    matchedEligible:n,matchedBaselinePct:n?pct(f.retained+f.lost,n):null,matchedCurrentPct:n?pct(f.retained+f.recovered,n):null,
    recovered:f?.recovered??null,lost:f?.lost??null,newlyEligible:f?.newlyEligible??null,noLongerEligible:f?.noLongerEligible??null};
  });
  const applicable=(cur.columns||[]).filter(c=>c.eligible>0),below=applicable.filter(c=>c.status==='below_target');
  const targetStatus=cur.status!=='observed'?'unavailable':below.length?'below_target':!applicable.length?'no_eligible_cells':cur.unmeasured.length?'unmeasured_fields':'met_for_measured_columns';
  const summary=columns=>{if(!columns)return null;const eligible=columns.reduce((n,c)=>n+c.eligible,0),available=columns.reduce((n,c)=>n+c.available,0);return {eligible,available,coveragePct:pct(available,eligible)};};
  const {fields:unused,...identity}=m;
  return {date:cur.date,baselineStatus:old.status,currentStatus:cur.status,baselineRows:old.rows??null,currentRows:cur.rows??null,
   baseline:summary(old.columns),current:summary(cur.columns),boardAgeState:cur.boardAgeState??'unknown',targetStatus,
   measuredColumns:applicable.length,metColumns:applicable.length-below.length,belowTargetColumns:below.length,
   additionalCellsTo90:applicable.length?below.reduce((n,c)=>n+c.additionalCellsTo90,0):null,
   unmeasured:cur.unmeasured??null,identity,fields};
 });
 const today=days.find(d=>d.date===date);
 return {schema:1,sport:'basketball',checkedAt,date,targetPct:90,
  scope:'five_bangkok_dates_same_clock_stored_canonical_evidence_only',worldwideCoveragePct:null,requestsAttempted:0,
  todayTargetStatus:today.targetStatus,windowTargetStatus:days.some(d=>d.targetStatus==='below_target')?'below_target':days.every(d=>d.targetStatus==='met_for_measured_columns')?'met_for_measured_columns':'incomplete_evidence',
  comparedDays:matched.comparedDays,matchedTotals:matched.totals,
  note:'Matched changes exclude new/removed/conflicting identities and eligibility changes. Availability is not proof of source accuracy or causal recovery.',days};
}
function selfTest(){
 const now=Date.parse('2026-12-16T10:00:00Z');
 const row=(date,id,rank,price)=>({id,provider:'ESPN',aId:'1',bId:'2',start:date+'T12:00:00Z',competition:'NBA',country:'US',
  fields:[{name:'อันดับลีก A',eligible:1,available:rank},{name:'ราคา A',eligible:1,available:price}]});
 const report=(date,rows)=>({status:'observed_board',date,checkedAt:new Date(now).toISOString(),rows:rows.length,fixtureCells:rows,
  columns:['อันดับลีก A','ราคา A'].map(name=>({name,eligible:rows.length,available:rows.reduce((n,r)=>n+r.fields.find(f=>f.name===name).available,0)}))});
 const baseline=d=>report(d,[row(d,'same',0,1),row(d,'removed',1,1)]);
 const current=d=>report(d,[row(d,'same',1,0),row(d,'new',1,1)]);
 const r=build(now,baseline,current),day=r.days[2];
 assert.equal(r.todayTargetStatus,'below_target');assert.equal(day.additionalCellsTo90,1);
 assert.equal(day.identity.matchedFixtures,1);assert.equal(day.identity.removedFixtures,1);assert.equal(day.identity.newFixtures,1);
 assert.equal(day.fields.find(f=>f.name==='อันดับลีก A').recovered,1);
 assert.equal(day.fields.find(f=>f.name==='ราคา A').lost,1);
 assert.equal(r.matchedTotals.recovered,5);assert.equal(r.matchedTotals.lost,5);
 assert.equal(day.fields.find(f=>f.name==='ราคา A').matchedCurrentPct,0);
 assert.equal(day.fields.find(f=>f.name==='ราคา A').current.coveragePct,50);
 assert.equal(build(now,baseline,()=>{throw Error('absent')}).todayTargetStatus,'unavailable');
 assert.equal(build(now,baseline,d=>({...current(d),date:'wrong'})).days[2].currentStatus,'invalid_audit');
 assert.equal(build(now,baseline,d=>report(d,[])).todayTargetStatus,'no_eligible_cells');
 assert.equal(build(now,baseline,d=>report(d,[row(d,'same',1,1)])).windowTargetStatus,'met_for_measured_columns');
 assert.equal(build(now,baseline,d=>({...report(d,[row(d,'same',1,1)]),qualitySummary:{groups:[{fields:[{name:'Q1',status:'not_measured'}]}]}})).todayTargetStatus,'unmeasured_fields');
 assert.equal(r.requestsAttempted,0);assert.equal(r.worldwideCoveragePct,null);
 console.log('PASS basketball final coverage validation');
}
module.exports={build,selfTest};
if(require.main===module){
 if(process.argv[2]==='--self-test')selfTest();
 else if(process.argv[2]==='--baseline'){
  const now=Date.now(),sha=process.argv[3];
  const report=build(now,A.gitBaselineReader(sha,true),(d,t)=>A.read(d,t,undefined,true));
  console.log(JSON.stringify({...report,baselineSha:sha}));
 }else throw Error('use --self-test or --baseline SHA');
}
