'use strict';
// Read-only daily recovery routing. Reuse the canonical display audit;
// no provider requests, identity approval, odds publication or data writes.
const assert=require('node:assert/strict');
const rankRoutes={
 'อันดับลีก A':'current_standings','อันดับลีก B':'current_standings',
 'อันดับฤดูกาลก่อน A':'previous_season_standings','อันดับฤดูกาลก่อน B':'previous_season_standings',
 'ชนะ A':'current_standings','ชนะ B':'current_standings',
 'แพ้ A':'current_standings','แพ้ B':'current_standings',
 'Win % A':'current_standings','Win % B':'current_standings',
 'ราคา A':'winner_market','ราคา B':'winner_market',
 'ราคา A ตรวจภายใน 1 ชม.':'winner_market','ราคา B ตรวจภายใน 1 ชม.':'winner_market',
 'สกอร์':'final_result','สถานะ':'fixture_metadata'
};
function route(name){
 if(Object.hasOwn(rankRoutes,name))return rankRoutes[name];
 if(/^(Q[1-4]|H[12])$/.test(name)||name.startsWith('คะแนนรายช่วง')||name.startsWith('คะแนน OT')||name==='รูปแบบช่วงคะแนนที่ยืนยันแล้ว')return 'verified_period_result';
 return 'fixture_metadata_review';
}
function counts(f){
 if(!f||typeof f.name!=='string'||!f.name.trim()||!Number.isSafeInteger(f.eligible)||!Number.isSafeInteger(f.available)||f.eligible<0||f.available<0||f.available>f.eligible)throw Error('invalid cell counts');
}
function build(report){
 if(report?.status!=='observed_board'||!Array.isArray(report.columns)||!Array.isArray(report.fixtureCells)||report.fixtureCells.length!==report.rows||!Number.isFinite(Date.parse(report.checkedAt)))throw Error('invalid daily audit');
 const now=Date.parse(report.checkedAt),totals=new Map(),ids=new Set(),tasks=[];
 const columns=report.columns.map(f=>{
  counts(f);if(totals.has(f.name))throw Error('duplicate column');
  const target=Math.ceil(f.eligible*9/10),shortfall=Math.max(0,target-f.available);
  totals.set(f.name,{eligible:0,available:0});
  return {name:f.name,eligible:f.eligible,available:f.available,missing:f.eligible-f.available,
   coveragePct:f.eligible?Math.round(10000*f.available/f.eligible)/100:null,additionalCellsTo90:shortfall,
   status:!f.eligible?'not_applicable':shortfall?'below_target':'met'};
 });
 const byName=new Map(columns.map(c=>[c.name,c]));
 for(const r of report.fixtureCells){
  if(!r||typeof r.id!=='string'||!r.id.trim()||ids.has(r.id)||!Array.isArray(r.fields))throw Error('invalid fixture identity');
  ids.add(r.id);const seen=new Set(),groups=new Map();
  for(const f of r.fields){
   counts(f);if(f.eligible>1||seen.has(f.name)||!totals.has(f.name))throw Error('invalid fixture cells');
   seen.add(f.name);const t=totals.get(f.name);t.eligible+=f.eligible;t.available+=f.available;
   if(f.eligible===f.available||byName.get(f.name).status!=='below_target')continue;
   const k=route(f.name);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(f.name);
  }
  const start=Date.parse(r.start),identityOK=!!(r.provider&&r.aId!=null&&r.bId!=null&&String(r.aId).trim()&&String(r.bId).trim()&&String(r.aId)!==String(r.bId)&&Number.isFinite(start)&&r.country&&r.competition);
  for(const [kind,fields] of groups){
   const review=r.conflicted||!identityOK;
   const deadline=kind==='winner_market'&&Number.isFinite(start)&&start>now?Math.ceil((start-now)/60000):null;
   tasks.push({matchId:r.id,provider:r.provider,country:r.country,competition:r.competition,gender:r.gender,discipline:r.discipline,
    aId:r.aId,bId:r.bId,start:r.start,route:kind,fields:fields.sort(),
    status:review?'identity_review':'candidate_requires_source_and_quota_review',
    minutesUntilStart:deadline,priority:fields.length+(deadline!==null&&deadline<=60?4:0)});
  }
 }
 for(const c of columns){const t=totals.get(c.name);if(t.eligible!==c.eligible||t.available!==c.available)throw Error('fixture/column reconciliation failed');}
 tasks.sort((a,b)=>Number(a.status==='identity_review')-Number(b.status==='identity_review')||b.priority-a.priority||a.matchId.localeCompare(b.matchId)||a.route.localeCompare(b.route));
 const below=columns.filter(c=>c.status==='below_target');
 const unmeasured=[...new Set((report.qualitySummary?.groups||[]).flatMap(g=>g.fields||[]).filter(f=>f.status==='not_measured').map(f=>f.name))].sort();
 const routes={};for(const t of tasks){const v=routes[t.route]??={candidates:0,missingCells:0,identityReview:0};v.candidates++;v.missingCells+=t.fields.length;if(t.status==='identity_review')v.identityReview++;}
 assert.equal(tasks.reduce((n,t)=>n+t.fields.length,0),below.reduce((n,c)=>n+c.missing,0));
 return {schema:1,sport:'basketball',date:report.date,checkedAt:report.checkedAt,rows:report.rows,targetPct:90,
  status:below.length?'below_target':!columns.some(c=>c.eligible)?'no_eligible_cells':unmeasured.length?'unmeasured_fields':'met_for_measured_columns',
  scope:'canonical_display_audit_only_not_worldwide_or_all_possible_fields',worldwideFixtureCoverage:null,requestsAttempted:0,
  columns,unmeasured,additionalCellsTo90:below.reduce((n,c)=>n+c.additionalCellsTo90,0),candidateCount:tasks.length,routes,tasks};
}
function summarize(report){
 const plan=build(report);
 const routes=Object.entries(plan.routes).map(([route,v])=>{
  const tasks=plan.tasks.filter(t=>t.route===route);
  const ready=tasks.filter(t=>t.status==='candidate_requires_source_and_quota_review');
  return {route,candidates:v.candidates,missingCells:v.missingCells,identityReview:v.identityReview,
   sourceReviewCandidates:ready.length,sourceReviewMissingCells:ready.reduce((n,t)=>n+t.fields.length,0),
   startingWithin60Minutes:ready.filter(t=>t.minutesUntilStart!==null&&t.minutesUntilStart<=60).length};
 }).sort((a,b)=>b.sourceReviewMissingCells-a.sourceReviewMissingCells||a.route.localeCompare(b.route));
 return {status:'advisory_only',scope:'below_target_cells_not_authorized_requests',candidateCount:plan.candidateCount,
  additionalCellsTo90:plan.additionalCellsTo90,identityReview:plan.tasks.filter(t=>t.status==='identity_review').length,
  unmeasured:plan.unmeasured,routes,requestsAttempted:0};
}
function selfTest(){
 const date='2026-12-16',checkedAt=date+'T10:00:00Z';
 const row={id:'a',provider:'ESPN',country:'US',competition:'NBA',aId:'1',bId:'2',start:date+'T10:30:00Z',
  fields:[{name:'ราคา A',eligible:1,available:0},{name:'อันดับลีก A',eligible:1,available:0},{name:'Q1',eligible:0,available:0}]};
 const report={status:'observed_board',date,checkedAt,rows:2,fixtureCells:[row,{...row,id:'b',conflicted:true}],columns:row.fields.map(f=>({...f,eligible:f.eligible*2,available:0}))};
 const before=JSON.stringify(report),r=build(report);
 assert.equal(r.status,'below_target');assert.equal(r.additionalCellsTo90,4);assert.equal(r.candidateCount,4);
 assert.equal(r.tasks[0].route,'winner_market');assert.equal(r.tasks[0].minutesUntilStart,30);
 assert.equal(r.routes.winner_market.identityReview,1);assert.equal(r.columns[2].status,'not_applicable');
 assert.equal(JSON.stringify(report),before);assert.equal(r.requestsAttempted,0);
 const summary=summarize(report),market=summary.routes.find(v=>v.route==='winner_market');
 assert.equal(summary.candidateCount,4);assert.equal(summary.identityReview,2);
 assert.equal(market.sourceReviewCandidates,1);assert.equal(market.sourceReviewMissingCells,1);
 assert.equal(market.startingWithin60Minutes,1);assert.equal(summary.requestsAttempted,0);
 assert(!JSON.stringify(summary).includes('matchId'));assert(!JSON.stringify(summary).includes('aId'));
 assert.throws(()=>build({...report,fixtureCells:[row,row]}),/identity/);
 assert.throws(()=>build({...report,columns:report.columns.map(f=>({...f,available:f.eligible}))}),/reconciliation/);
 assert.equal(build({...report,rows:0,fixtureCells:[],columns:[]}).status,'no_eligible_cells');
 console.log('PASS basketball daily recovery routing');
}
module.exports={build,summarize,selfTest};
if(require.main===module){
 if(process.argv[2]==='--self-test')selfTest();
 else{
  const A=require('./basketball-daily-column-audit.cjs');
  const now=Date.now(),day=process.argv[2]||A.bangkokDate(now);
  console.log(JSON.stringify(build(A.read(day,now,undefined,true)),null,2));
 }
}
