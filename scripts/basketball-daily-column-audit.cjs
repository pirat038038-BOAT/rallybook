/* Read-only stored basketball daily-board coverage; shares the displayed UI rules. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),vm=require('node:vm'),assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..');
const c={window:{},Intl,Date,Set,URLSearchParams};vm.createContext(c);
for(const f of ['hub-core.js','sports-daily.js'])vm.runInContext(fs.readFileSync(path.join(ROOT,'dist',f),'utf8'),c);
const S=c.window.RallybookSports;
function bangkokDate(now){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(now));
 return ['year','month','day'].map(k=>parts.find(p=>p.type===k).value).join('-');
}
function validDate(day){return typeof day==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(Date.parse(day))&&new Date(day).toISOString().slice(0,10)===day;}
// Read-only operational targets; missing metrics are not assumed complete.
// These are proposed recovery goals, not publication-blocking requirements.
const QUALITY_TARGETS=[
 ['fixtures',100,['วันแข่งขัน','เวลาแข่งขัน','ประเทศ','ลีก / ทัวร์นาเมนต์','ประเภทการแข่งขัน','ทีม A','ทีม B','สถานะ']],
 ['currentRank',95,['อันดับลีก A','อันดับลีก B']],
 ['previousRank',95,['อันดับฤดูกาลก่อน A','อันดับฤดูกาลก่อน B']],
 ['teamRecord',95,['ชนะ A','แพ้ A','Win % A','ชนะ B','แพ้ B','Win % B']],
 ['winnerPrices',90,['ราคา A','ราคา B']],
 ['priceFreshness',90,['ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.']],
 ['finalScore',100,['สกอร์']],
 ['quarterScores',95,['Q1','Q2','Q3','Q4']],
 ['reportedHalfScores',95,['H1','H2']],
 ['observedOvertimeScores',95,['คะแนน OT (มีช่วงต่อเวลาจากต้นทาง)']],
 ['periodReconciliation',95,['คะแนนรายช่วงตรงกับผลจบ']],
 ['periodFormat',95,['รูปแบบช่วงคะแนนที่ยืนยันแล้ว']],
 ['periodIntegrity',100,['คะแนนรายช่วงไม่มีข้อมูลขัดแย้ง']]
];
function fieldRecoveryPriorities(groups){
 // Report measurable cell shortfalls, not distinct matches or API requests.
 return groups.flatMap(g=>g.fields.filter(f=>f.status==='below_target').map(f=>({
  group:g.group,name:f.name,targetPct:g.targetPct,eligible:f.eligible,
  available:f.available,coveragePct:f.coveragePct,additionalCellsToTarget:f.additionalCellsToTarget
 }))).sort((a,b)=>b.additionalCellsToTarget-a.additionalCellsToTarget||a.group.localeCompare(b.group)||a.name.localeCompare(b.name));
}
function qualityTargets(columns){
 return QUALITY_TARGETS.map(([group,targetPct,names])=>{
  const fields=names.map(name=>{
   const col=columns.find(c=>c.name===name);
   if(!col)return {name,status:'not_measured',eligible:null,available:null,coveragePct:null,additionalCellsToTarget:null};
   const needed=col.eligible?Math.ceil(col.eligible*targetPct/100):0;
   return {name,eligible:col.eligible,available:col.available,coveragePct:col.coveragePct,
    status:!col.eligible?'not_applicable':col.available>=needed?'met':'below_target',
    additionalCellsToTarget:col.eligible?Math.max(0,needed-col.available):null};
  });
  const applicable=fields.filter(f=>f.eligible>0);
  const status=applicable.some(f=>f.status==='below_target')?'below_target':
   fields.some(f=>f.status==='not_measured')?'not_measured':applicable.length?'met':'not_applicable';
  return {group,targetPct,status,fields,additionalCellsToTarget:applicable.length?applicable.reduce((n,f)=>n+f.additionalCellsToTarget,0):null};
 });
}
function audit(board,day,now=Date.now(),formDoc=null,formStatus=null,includeCells=false){
 if(!validDate(day)||!Number.isFinite(now)||!board||board.sport!=='basketball'||board.date!==day||!Array.isArray(board.matches))throw Error('invalid board scope');
 const validForms=formDoc&&typeof formDoc==='object'&&!Array.isArray(formDoc)&&formDoc.matches&&typeof formDoc.matches==='object'&&!Array.isArray(formDoc.matches)&&(!Object.hasOwn(formDoc,'sport')||formDoc.sport==='basketball')&&(!Object.hasOwn(formDoc,'date')||formDoc.date===day);
 const sidecarStatus=formStatus||(validForms?'observed':formDoc?'invalid':'missing');
 const seen=new Set(),providers=new Map(),canonical=[];let boundForms=0;
 for(const r of board.matches){
  if(!r||r.date!==day||typeof r.id!=='string'||!r.id.trim()||seen.has(r.id))throw Error('invalid or duplicate board row');
  seen.add(r.id);
  const form=validForms&&Object.hasOwn(formDoc.matches,r.id)?formDoc.matches[r.id]:null;
  const bound=!!(form&&typeof r.start==='string'&&r.start&&form.start===r.start&&Array.isArray(form.ids)&&form.ids.length===2&&r.aId!=null&&r.bId!=null&&r.aId!==r.bId&&form.ids[0]===r.aId&&form.ids[1]===r.bId&&!r.sourceConflicts);
  if(bound)boundForms++;
  const row={...r,form:bound?form:null};canonical.push(row);
  const p=typeof r.provider==='string'&&r.provider.trim()?r.provider:'unknown';
  if(!providers.has(p))providers.set(p,[]);
  providers.get(p).push(row);
 }
 function cols(rows){
  const fields=new Map(S.dailyMissingColumns(rows,'basketball',now).map(f=>[f.name,{name:f.name,eligible:f.eligible,missing:f.missing}]));
  const add=(name,ok)=>{const f=fields.get(name)||{name,eligible:0,missing:0};f.eligible++;if(!ok)f.missing++;fields.set(name,f);};
  const points=v=>{if(typeof v==='string'&&/^\d+$/.test(v))v=Number(v);return Number.isSafeInteger(v)&&v>=0?v:null;};
  const count=v=>points(v)!==null;
  for(const r of rows){
   if(r.status!=='completed'||r.discipline==='ebasketball')continue;
   // Conflicting completed evidence is a recovery gap, not an exemption.
   const conflict=!!(r.sourceConflicts||r.periodScoreConflict||r.halfScoreConflict);
   add('คะแนนรายช่วงไม่มีข้อมูลขัดแย้ง',!conflict);
   if(conflict){
    add('คะแนนรายช่วง (ผลจบ)',false);
    add('คะแนนรายช่วงตรงกับผลจบ',false);
    add('รูปแบบช่วงคะแนนที่ยืนยันแล้ว',false);
    continue; // Never assign Q/H/OT eligibility from disputed format.
   }
   const p=r.periodScores,format=r.halfScoreBasis;
   const pair=i=>Array.isArray(p)&&p.length===2&&p.every(a=>Array.isArray(a)&&count(a[i]));
   const total=Array.isArray(p)&&p.length===2&&p.every(a=>Array.isArray(a)&&a.every(count))&&p[0].length===p[1].length&&p[0].length>0;
   add('คะแนนรายช่วง (ผลจบ)',!!total);
   const finalScore=Array.isArray(r.score)&&r.score.length===2?r.score.map(v=>typeof v==='string'&&/^\d+$/.test(v)?Number(v):v):[];
   const reconciled=total&&finalScore.length===2&&finalScore.every(count)&&p.every((a,i)=>a.reduce((sum,v)=>sum+points(v),0)===points(finalScore[i]));
   add('คะแนนรายช่วงตรงกับผลจบ',!!reconciled);
   const formatKnown=r.periodScoreBasis!=='provider_slots_unverified_format'&&['verified_quarter_sum','reported_halves'].includes(format);
   add('รูปแบบช่วงคะแนนที่ยืนยันแล้ว',formatKnown);
   if(!formatKnown)continue;
   const regular=format==='verified_quarter_sum'?4:2;
   for(let i=0;i<regular;i++)add((regular===4?'Q':'H')+(i+1),pair(i));
   // Count OT only when extra provider slots explicitly exist in a verified
   // format. Missing OT evidence cannot establish whether overtime occurred.
   if(Array.isArray(p)&&p.length===2&&p.every(Array.isArray)&&Math.max(p[0].length,p[1].length)>regular){
    const extra=Math.max(p[0].length,p[1].length)-regular;
    add('คะแนน OT (มีช่วงต่อเวลาจากต้นทาง)',!!reconciled&&Array.from({length:extra},(_,i)=>pair(regular+i)).every(Boolean));
   }
  }
  return [...fields.values()].map(f=>({...f,available:f.eligible-f.missing,coveragePct:f.eligible?Math.round(10000*(f.eligible-f.missing)/f.eligible)/100:null})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
 }
 const states=new Map();
 for(const row of canonical){
  const state=['scheduled','live','completed','cancelled','postponed','abandoned','walkover','unconfirmed'].includes(row.status)?row.status:'other';
  if(!states.has(state))states.set(state,[]);
  states.get(state).push(row);
 }
 const statusGroups=[...states].sort(([a],[b])=>a.localeCompare(b)).map(([status,rows])=>({status,rows:rows.length,columns:cols(rows)}));
 const columns=cols(canonical),groups=[...providers].sort(([a],[b])=>a.localeCompare(b)).map(([provider,rows])=>({provider,rows:rows.length,columns:cols(rows)}));
 // Separate same-named leagues by country, gender and discipline; a blank
 // field stays unknown rather than borrowing identity from another league.
 const leagues=new Map();
 const label=v=>typeof v==='string'&&v.trim()?v.trim():null;
 for(const row of canonical){
  const identity=[row.provider||'unknown',label(row.country),label(row.competition),label(row.gender),label(row.discipline)];
  const key=JSON.stringify(identity);
  if(!leagues.has(key))leagues.set(key,{identity,rows:[]});
  leagues.get(key).rows.push(row);
 }
 const targets=['อันดับลีก A','อันดับลีก B','อันดับฤดูกาลก่อน A','อันดับฤดูกาลก่อน B','Win % A','Win % B','ราคา A','ราคา B','คะแนนรายช่วงตรงกับผลจบ'];
 const leagueGaps=[...leagues.values()].map(({identity,rows})=>{
  const [provider,country,competition,gender,discipline]=identity;
  const allColumns=cols(rows);
  const columns=allColumns.filter(f=>targets.includes(f.name));
  const qualityGroups=qualityTargets(allColumns);
  const below=qualityGroups.filter(g=>g.status==='below_target');
  const targetShortfallCells=below.reduce((n,g)=>n+(g.additionalCellsToTarget??0),0);
  return {provider,country,competition,gender,discipline,rows:rows.length,columns,allColumns,gapWeight:columns.reduce((n,f)=>n+f.missing,0),allColumnGapWeight:allColumns.reduce((n,f)=>n+f.missing,0),
   quality:{groups:qualityGroups,belowTargetGroups:below.map(g=>g.group),unmeasuredGroups:qualityGroups.filter(g=>g.status==='not_measured').map(g=>g.group),targetShortfallCells}};
 }).sort((a,b)=>b.gapWeight-a.gapWeight||b.rows-a.rows||JSON.stringify(a).localeCompare(JSON.stringify(b)));
 assert.equal(leagueGaps.reduce((n,g)=>n+g.rows,0),canonical.length);
 for(const col of columns.filter(c=>targets.includes(c.name)))for(const k of ['eligible','missing','available'])assert.equal(leagueGaps.reduce((n,g)=>n+(g.columns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);
 for(const col of columns){for(const k of ['eligible','missing','available']){
  assert.equal(groups.reduce((n,g)=>n+(g.columns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);
  assert.equal(statusGroups.reduce((n,g)=>n+(g.columns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);
  assert.equal(leagueGaps.reduce((n,g)=>n+(g.allColumns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);
 }}
 // Denominator is eligible cells in the stored board, not worldwide
 // fixtures or a claim that unavailable provider columns can be recovered.
 const columnSummary={eligibleCells:columns.reduce((n,f)=>n+f.eligible,0),availableCells:columns.reduce((n,f)=>n+f.available,0),missingCells:columns.reduce((n,f)=>n+f.missing,0),completeColumns:columns.filter(f=>f.eligible>0&&f.missing===0).length,partialColumns:columns.filter(f=>f.available>0&&f.missing>0).length,emptyColumns:columns.filter(f=>f.eligible>0&&f.available===0).length,notApplicableColumns:columns.filter(f=>f.eligible===0).length};
 columnSummary.eligibleCellCoveragePct=columnSummary.eligibleCells?Math.round(10000*columnSummary.availableCells/columnSummary.eligibleCells)/100:null;
 assert.equal(columnSummary.eligibleCells,columnSummary.availableCells+columnSummary.missingCells);
 assert.equal(leagueGaps.reduce((n,g)=>n+g.allColumnGapWeight,0),columnSummary.missingCells);
 // Per-league targets round independently; never equate their summed shortfall
 // with the global target or count it as a number of distinct matches.
 const leagueQualityPriorities=leagueGaps.filter(g=>g.quality.targetShortfallCells>0)
  .map(({provider,country,competition,gender,discipline,rows,quality})=>({provider,country,competition,gender,discipline,rows,targetShortfallCells:quality.targetShortfallCells,belowTargetGroups:quality.belowTargetGroups,
   fields:quality.groups.flatMap(g=>g.fields.filter(f=>f.additionalCellsToTarget>0).map(f=>({group:g.group,name:f.name,eligible:f.eligible,available:f.available,additionalCellsToTarget:f.additionalCellsToTarget}))).sort((a,b)=>b.additionalCellsToTarget-a.additionalCellsToTarget||a.name.localeCompare(b.name))}))
  .sort((a,b)=>b.targetShortfallCells-a.targetShortfallCells||b.rows-a.rows||JSON.stringify(a).localeCompare(JSON.stringify(b)));
 for(const g of leagueQualityPriorities)assert.equal(g.fields.reduce((n,f)=>n+f.additionalCellsToTarget,0),g.targetShortfallCells);
 const at=Date.parse(board.attemptedAt);
 const observedAt=Number.isFinite(at)&&at<=now?new Date(at).toISOString():null;
 const ageMinutes=observedAt?Math.round((now-at)/6000)/10:null;
 const quality=qualityTargets(columns);
 const qualitySummary={mode:'advisory_only',boardAgeMinutes:ageMinutes,boardAgeState:ageMinutes===null?'unknown':now-at>3600000?'over_one_hour':'within_one_hour',groups:quality,
  fieldRecoveryPriorities:fieldRecoveryPriorities(quality),
  belowTargetGroups:quality.filter(g=>g.status==='below_target').map(g=>g.group),
  unmeasuredGroups:quality.filter(g=>g.status==='not_measured').map(g=>g.group)};
 return {...(includeCells?{fixtureCells:canonical.map(r=>({id:r.id,provider:r.provider??null,aId:r.aId??null,bId:r.bId??null,start:r.start??null,competition:r.competition??null,country:r.country??null,gender:r.gender??null,discipline:r.discipline??null,conflicted:!!r.sourceConflicts,fields:cols([r]).map(({name,eligible,available})=>({name,eligible,available}))}))}:{}),status:'observed_board',date:day,checkedAt:new Date(now).toISOString(),boardAttemptedAt:Number.isFinite(at)&&at<=now?new Date(at).toISOString():null,rows:seen.size,formSidecar:sidecarStatus,boundForms,columns,columnSummary,qualitySummary,providers:groups,statusGroups,leagueGaps,leagueQualityPriorities,scope:'stored_canonical_board_with_exact_bound_form_excludes_browser_overlays',worldwideCoveragePct:null,requestsAttempted:0};
}
function read(day,now=Date.now(),root=ROOT,includeCells=false){
 if(!validDate(day))throw Error('invalid date');
 const load=p=>JSON.parse(zlib.gunzipSync(fs.readFileSync(p),{maxOutputLength:32000000}));
 const board=load(path.join(root,'dist/sports-daily/basketball',day+'.json.gz'));
 const formPath=path.join(root,'dist/sports-detail/basketball/form',day+'.json.gz');
 let form=null,status=null;
 // A broken optional form sidecar must not hide all canonical columns.
 // Count its unbound rank/form cells conservatively under the existing rules.
 try{form=load(formPath);if(!form)status='invalid';}catch(e){status=e.code==='ENOENT'?'missing':'unreadable';}
 return audit(board,day,now,form,status,includeCells);
}
function compareDays(previous,current){
 // Compare adjacent calendar dates only, using each date's own eligible cells.
 // This is a cross-sectional comparison, not proof that the same fixtures improved.
 const unavailable={previousDate:previous.date,date:current.date,status:'not_comparable',coverageDeltaPp:null,fields:[]};
 if(previous.status!=='observed_board'||current.status!=='observed_board'||Date.parse(current.date)-Date.parse(previous.date)!==86400000)return unavailable;
 const delta=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)?Math.round((b-a)*100)/100:null;
 const earlier=new Map(previous.columns.map(f=>[f.name,f]));
 const later=new Map(current.columns.map(f=>[f.name,f]));
 const names=[...new Set([...earlier.keys(),...later.keys()])].sort();
 const fields=names.map(name=>{
  const a=earlier.get(name),b=later.get(name);
  const comparable=!!(a?.eligible>0&&b?.eligible>0);
  return {name,previousEligible:a?.eligible??null,eligible:b?.eligible??null,
   previousAvailable:a?.available??null,available:b?.available??null,
   previousCoveragePct:a?.coveragePct??null,coveragePct:b?.coveragePct??null,
   coverageDeltaPp:comparable?delta(a.coveragePct,b.coveragePct):null,
   status:comparable?'comparable':'not_comparable'};
 });
 const coverageDeltaPp=delta(previous.columnSummary.eligibleCellCoveragePct,current.columnSummary.eligibleCellCoveragePct);
 return {...unavailable,status:coverageDeltaPp===null?'not_comparable':'comparable',coverageDeltaPp,fields};
}
function aggregateLeagueCoverage(observations,columns){
 // Preserve provider, country, competition, gender and discipline boundaries
 // across dates. Sum observed eligible cells, not daily percentages.
 const leagues=new Map();
 for(const report of observations){
  if(report.status!=='observed_board')continue;
  for(const g of report.leagueGaps){
   const identity=[g.provider,g.country,g.competition,g.gender,g.discipline],key=JSON.stringify(identity);
   const entry=leagues.get(key)||{identity,rows:0,dates:new Set(),fields:new Map()};
   entry.rows+=g.rows;entry.dates.add(report.date);
   for(const f of g.allColumns){
    const t=entry.fields.get(f.name)||{name:f.name,eligible:0,available:0,missing:0};
    for(const k of ['eligible','available','missing'])t[k]+=f[k];
    entry.fields.set(f.name,t);
   }
   leagues.set(key,entry);
  }
 }
 const groups=[...leagues.values()].map(({identity,rows,dates,fields})=>{
  const [provider,country,competition,gender,discipline]=identity;
  const allColumns=[...fields.values()].map(f=>({...f,coveragePct:f.eligible?Math.round(10000*f.available/f.eligible)/100:null})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
  const eligibleCells=allColumns.reduce((n,f)=>n+f.eligible,0),availableCells=allColumns.reduce((n,f)=>n+f.available,0),missingCells=allColumns.reduce((n,f)=>n+f.missing,0);
  assert.equal(eligibleCells,availableCells+missingCells);
  const targets=qualityTargets(allColumns),below=targets.filter(t=>t.status==='below_target');
  return {provider,country,competition,gender,discipline,fixtureDateRows:rows,measuredDays:dates.size,eligibleCells,availableCells,missingCells,coveragePct:eligibleCells?Math.round(10000*availableCells/eligibleCells)/100:null,targetShortfallCells:below.reduce((n,t)=>n+t.additionalCellsToTarget,0),belowTargetGroups:below.map(t=>t.group),columns:allColumns};
 }).sort((a,b)=>b.targetShortfallCells-a.targetShortfallCells||b.missingCells-a.missingCells||JSON.stringify(a).localeCompare(JSON.stringify(b)));
 for(const f of columns)for(const k of ['eligible','available','missing'])assert.equal(groups.reduce((n,g)=>n+(g.columns.find(c=>c.name===f.name)?.[k]||0),0),f[k]);
 assert.equal(groups.reduce((n,g)=>n+g.fixtureDateRows,0),observations.filter(r=>r.status==='observed_board').reduce((n,r)=>n+r.rows,0));
 return groups;
}
function aggregateStatusCoverage(observations,columns){
 const states=new Map();
 for(const r of observations){
  if(r.status!=='observed_board')continue;
  for(const group of r.statusGroups){
   const t=states.get(group.status)||{status:group.status,fixtureDateRows:0,fields:new Map()};
   t.fixtureDateRows+=group.rows;
   for(const f of group.columns){
    const v=t.fields.get(f.name)||{name:f.name,eligible:0,available:0,missing:0};
    for(const k of ['eligible','available','missing'])v[k]+=f[k];
    t.fields.set(f.name,v);
   }
   states.set(group.status,t);
  }
 }
 const groups=[...states.values()].map(({status,fixtureDateRows,fields})=>{
  const columns=[...fields.values()].map(f=>({...f,coveragePct:f.eligible?Math.round(10000*f.available/f.eligible)/100:null})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
  const sum=k=>columns.reduce((n,f)=>n+f[k],0);
  const eligibleCells=sum('eligible'),availableCells=sum('available'),missingCells=sum('missing');
  assert.equal(eligibleCells,availableCells+missingCells);
  return {status,fixtureDateRows,eligibleCells,availableCells,missingCells,coveragePct:eligibleCells?Math.round(10000*availableCells/eligibleCells)/100:null,columns};
 }).sort((a,b)=>b.missingCells-a.missingCells||a.status.localeCompare(b.status));
 for(const f of columns)for(const k of ['eligible','available','missing'])assert.equal(groups.reduce((n,g)=>n+(g.columns.find(c=>c.name===f.name)?.[k]||0),0),f[k]);
 assert.equal(groups.reduce((n,g)=>n+g.fixtureDateRows,0),observations.filter(r=>r.status==='observed_board').reduce((n,r)=>n+r.rows,0));
 return groups;
}
function auditRange(days,now=Date.now(),reader=read){
 if(!Array.isArray(days)||days.length===0||days.length>31||new Set(days).size!==days.length||!days.every(validDate)||!Number.isFinite(now))throw Error('invalid audit date range');
 const daily=[],totals=new Map(),observations=[];
 for(const day of [...days].sort()){
  let report;
  try{report=reader(day,now);}catch(e){const absent={date:day,status:e.code==='ENOENT'?'missing_board':'audit_unavailable',rows:null,columnSummary:null};daily.push(absent);observations.push(absent);continue;}
  if(report.status!=='observed_board'||report.date!==day)throw Error('invalid observed report');
  observations.push(report);
  daily.push({date:day,status:report.status,rows:report.rows,boardAttemptedAt:report.boardAttemptedAt,formSidecar:report.formSidecar,boundForms:report.boundForms,columnSummary:report.columnSummary,belowTargetGroups:report.qualitySummary.belowTargetGroups});
  for(const f of report.columns){
   const t=totals.get(f.name)||{name:f.name,eligible:0,available:0,missing:0,measuredDays:0};
   for(const k of ['eligible','available','missing'])t[k]+=f[k];
   if(f.eligible>0)t.measuredDays++;
   totals.set(f.name,t);
  }
 }
 const measured=daily.filter(d=>d.status==='observed_board');
 const columns=[...totals.values()].map(f=>({...f,coveragePct:f.eligible?Math.round(10000*f.available/f.eligible)/100:null})).sort((a,b)=>b.missing-a.missing||a.name.localeCompare(b.name));
 const eligible=columns.reduce((n,f)=>n+f.eligible,0),available=columns.reduce((n,f)=>n+f.available,0),missing=columns.reduce((n,f)=>n+f.missing,0);
 assert.equal(eligible,available+missing);
 for(const [k,v] of [['eligibleCells',eligible],['availableCells',available],['missingCells',missing]])assert.equal(measured.reduce((n,d)=>n+d.columnSummary[k],0),v);
 return {scope:'stored_canonical_date_cells_not_worldwide_coverage',checkedAt:new Date(now).toISOString(),requestedDays:days.length,measuredDays:measured.length,unavailableDays:days.length-measured.length,fixtureDateRows:measured.length?measured.reduce((n,d)=>n+d.rows,0):null,
  columnSummary:{eligibleCells:measured.length?eligible:null,availableCells:measured.length?available:null,missingCells:measured.length?missing:null,eligibleCellCoveragePct:eligible?Math.round(10000*available/eligible)/100:null},
  qualityTargets:qualityTargets(columns),columns,statusCoverage:aggregateStatusCoverage(observations,columns),leagueCoverage:aggregateLeagueCoverage(observations,columns),leagueCoverageScope:'provider_country_competition_gender_discipline_observed_date_cells',days:daily,dailyComparisons:observations.slice(1).map((r,i)=>compareDays(observations[i],r)),comparisonScope:'adjacent_calendar_dates_own_eligible_cells_not_same_fixture_progress',requestsAttempted:0,worldwideCoveragePct:null};
}
function systemCheck(now=Date.now(),reader=read){
 const today=bangkokDate(now),base=Date.parse(today+'T00:00:00Z');
 const dates=[2,1,0].map(n=>new Date(base-n*86400000).toISOString().slice(0,10));
 const report=auditRange(dates,now,reader);
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 for(const f of report.columns){
  assert([f.eligible,f.available,f.missing].every(count));
  assert.equal(f.eligible,f.available+f.missing);
 }
 const current=report.days.find(d=>d.date===today);
 const status=current.status!=='observed_board'?'current_board_unavailable':report.measuredDays!==dates.length?'partial':'measured';
 return {status,scope:report.scope,checkedAt:report.checkedAt,requestedDays:report.requestedDays,measuredDays:report.measuredDays,unavailableDays:report.unavailableDays,fixtureDateRows:report.fixtureDateRows,columnSummary:report.columnSummary,columns:report.columns,qualityTargets:report.qualityTargets,fieldRecoveryPriorities:fieldRecoveryPriorities(report.qualityTargets),statusCoverage:report.statusCoverage,leagueCoverageScope:report.leagueCoverageScope,leagueCoverage:report.leagueCoverage,days:report.days,requestsAttempted:0,worldwideCoveragePct:null};
}
function hourlyCheck(now=Date.now(),reader=read){
 const r=systemCheck(now,reader);
 // Keep hourly logs bounded and distinguish missing boards from measured
 // zero values. Full league detail remains available in --system-check.
 return {status:r.status,scope:r.scope,checkedAt:r.checkedAt,requestedDays:r.requestedDays,measuredDays:r.measuredDays,fixtureDateRows:r.fixtureDateRows,columnSummary:r.columnSummary,columns:r.columns,qualityTargets:r.qualityTargets,fieldRecoveryPriorities:r.fieldRecoveryPriorities,statusCoverage:r.statusCoverage,days:r.days,leagueGroups:r.leagueCoverage.length,topLeagueGaps:r.leagueCoverage.slice(0,10).map(({columns,...g})=>g),requestsAttempted:0,worldwideCoveragePct:null};
}
function forwardDailyTargets(now=Date.now(),reader=read,activeOnly=false){
 const base=bangkokDate(now),start=Date.parse(base+'T00:00:00Z'),days=[];
 for(let i=activeOnly?0:-2;i<=(activeOnly?7:2);i++){
  const date=new Date(start+i*86400000).toISOString().slice(0,10);
  let r;
  try{r=reader(date,now);}catch(e){days.push({date,status:'board_unavailable',coveragePct:null,columns:[],shortfallCells:null});continue;}
  if(r.status!=='observed_board'||!Array.isArray(r.columns)||!r.columnSummary){days.push({date,status:'board_unavailable',coveragePct:null,columns:[],shortfallCells:null});continue;}
  // Check EVERY measured column independently: a high aggregate cannot hide
  // a poor field. Preserve the existing stricter operational targets too.
  const columns=r.columns.map(c=>{
   const eligible=c.eligible,available=c.available,applicable=eligible>0;
   const need=applicable?Math.max(0,Math.ceil(eligible*.9)-available):null;
   return {name:c.name,eligible,available,coveragePct:c.coveragePct,targetPct:90,
    additionalCellsTo90:need,status:!applicable?'not_applicable':need?'below_target':'met'};
  });
  const applicable=columns.filter(c=>c.eligible>0);
  const shortfall=applicable.reduce((n,c)=>n+c.additionalCellsTo90,0);
  let recoveryRouting={status:'fixture_cells_unavailable',requestsAttempted:0};
  if(Array.isArray(r.fixtureCells)){
   try{
    const summary=require('./basketball-daily-recovery-routing.cjs').summarize(r);
    if(summary.additionalCellsTo90!==shortfall)throw Error('routing target mismatch');
    recoveryRouting=summary;
   }catch(e){recoveryRouting={status:'reconciliation_failed',requestsAttempted:0};}
  }
  // Pending score/period fields are not failed pre-match statistics.
  days.push({date,status:!applicable.length?'no_eligible_cells':shortfall?'below_target':'met_for_measured_columns',
   rows:r.rows,coveragePct:r.columnSummary.eligibleCellCoveragePct,
   eligibleCells:r.columnSummary.eligibleCells,availableCells:r.columnSummary.availableCells,
   shortfallCells:applicable.length?shortfall:null,columns,recoveryRouting,
   unmeasuredGroups:r.qualitySummary?.unmeasuredGroups||[],
   priority:applicable.filter(c=>c.additionalCellsTo90>0).sort((a,b)=>b.additionalCellsTo90-a.additionalCellsTo90||a.name.localeCompare(b.name)).map(c=>c.name)});
 }
 return {schema:1,sport:'basketball',scope:activeOnly?'per_day_measured_eligible_columns_today_plus7_bangkok':'per_day_measured_eligible_columns_rolling_minus2_plus2_bangkok',
  checkedAt:new Date(now).toISOString(),targetPct:90,requestsAttempted:0,days};
}
function publishForwardTargets(now=Date.now(),root=ROOT,reader=(date,clock)=>read(date,clock,root,true)){
 const cache=new Map();
 const shared=(date,clock)=>{
  if(!cache.has(date))cache.set(date,reader(date,clock));
  return cache.get(date);
 };
 const report=forwardDailyTargets(now,shared),file=path.join(root,'dist/basketball-api/forward-column-targets.json');
 fs.mkdirSync(path.dirname(file),{recursive:true});const tmp=file+'.tmp';
 fs.writeFileSync(tmp,JSON.stringify(report));fs.renameSync(tmp,file);
 // Preserve the original five-day contract for existing dashboards.
 // The active horizon is independently measured and never assumes absent
 // boards or inapplicable result columns have reached the target.
 const active=forwardDailyTargets(now,shared,true);
 const activeFile=path.join(root,'dist/basketball-api/active-column-targets.json'),activeTmp=activeFile+'.tmp';
 fs.writeFileSync(activeTmp,JSON.stringify(active));fs.renameSync(activeTmp,activeFile);
 return report;
}
function columnHistory(existing,report,now){
 const scope='rolling_three_bangkok_dates_eligible_cells';
 const points=new Map(),cutoff=bangkokDate(now-30*86400000);
 function accept(p){
  const at=Date.parse(p?.observedAt),n=p?.eligibleCells,c=p?.availableCells;
  if(!Number.isFinite(at)||at>now||bangkokDate(at)<cutoff||p.date!==bangkokDate(at))return;
  if(!Number.isSafeInteger(n)||!Number.isSafeInteger(c)||n<0||c<0||c>n)return;
  const hour=Math.floor(at/3600000),prior=points.get(hour);
  if(!prior||at>Date.parse(prior.observedAt))points.set(hour,{date:p.date,observedAt:new Date(at).toISOString(),eligibleCells:n,availableCells:c});
 }
 if(existing?.schema===1&&existing.sport==='basketball'&&existing.scope===scope&&Array.isArray(existing.points)&&existing.points.length<=744)for(const p of existing.points)accept(p);
 const at=Date.parse(report?.checkedAt),c=report?.columnSummary;
 if(report?.status==='measured'&&report.measuredDays===3&&at===now&&c)accept({date:bangkokDate(now),observedAt:report.checkedAt,eligibleCells:c.eligibleCells,availableCells:c.availableCells});
 return {schema:1,sport:'basketball',scope,checkedAt:new Date(now).toISOString(),points:[...points.values()].sort((a,b)=>a.observedAt.localeCompare(b.observedAt))};
}
function publishColumnHistory(report,now,root=ROOT){
 const file=path.join(root,'dist/basketball-api/column-coverage-history.json.gz');
 let prior=null;
 if(fs.existsSync(file))prior=JSON.parse(zlib.gunzipSync(fs.readFileSync(file),{maxOutputLength:2000000}));
 if(prior&&(prior.schema!==1||prior.sport!=='basketball'||prior.scope!=='rolling_three_bangkok_dates_eligible_cells'||!Array.isArray(prior.points)||prior.points.length>744||!Number.isFinite(Date.parse(prior.checkedAt))||Date.parse(prior.checkedAt)>now))throw Error('invalid retained column history');
 const doc=columnHistory(prior,report,now);
 if(report.status!=='measured'||!doc.points.some(p=>p.observedAt===report.checkedAt))return false;
 fs.mkdirSync(path.dirname(file),{recursive:true});
 const tmp=file+'.tmp';fs.writeFileSync(tmp,zlib.gzipSync(JSON.stringify(doc)));fs.renameSync(tmp,file);
 return true;
}
function checkpointComparison(now,baselineReader,currentReader=read){
 // Same audit rules and observation clock for both stored snapshots.
 // Different fixture populations may still exist; no causal recovery claim.
 const before=systemCheck(now,baselineReader),after=systemCheck(now,currentReader);
 const comparable=before.status==='measured'&&after.status==='measured';
 const prior=new Map(before.columns.map(f=>[f.name,f]));
 const current=new Map(after.columns.map(f=>[f.name,f]));
 const delta=(a,b)=>comparable&&Number.isFinite(a)&&Number.isFinite(b)?Math.round((b-a)*100)/100:null;
 const fields=[...new Set([...prior.keys(),...current.keys()])].sort().map(name=>{
  const a=prior.get(name),b=current.get(name);
  return {name,baselineEligible:a?.eligible??null,currentEligible:b?.eligible??null,baselineAvailable:a?.available??null,currentAvailable:b?.available??null,baselinePct:a?.coveragePct??null,currentPct:b?.coveragePct??null,deltaPp:delta(a?.coveragePct,b?.coveragePct)};
 });
 return {scope:'same_dates_same_audit_rules_stored_snapshots_not_matched_fixture_progress',checkedAt:after.checkedAt,status:comparable?'comparable':'not_comparable',baselineStatus:before.status,currentStatus:after.status,baselineRows:before.fixtureDateRows,currentRows:after.fixtureDateRows,baseline:before.columnSummary,current:after.columnSummary,coverageDeltaPp:delta(before.columnSummary.eligibleCellCoveragePct,after.columnSummary.eligibleCellCoveragePct),fields,dates:after.days.map((d,i)=>({date:d.date,baselineStatus:before.days[i].status,currentStatus:d.status})),requestsAttempted:0};
}
function gitBaselineReader(sha,includeCells=false){
 if(typeof sha!=='string'||!/^[a-f0-9]{40}$/.test(sha))throw Error('invalid baseline SHA');
 const exec=require('node:child_process').execFileSync;
 const git=(args)=>exec('git',args,{cwd:ROOT,maxBuffer:32000000,stdio:['ignore','pipe','pipe']});
 git(['cat-file','-e',sha+'^{commit}']);
 function load(p){
  // Distinguish an absent tracked path from a failed/corrupt read.
  const names=git(['ls-tree','--name-only',sha,'--',p]).toString().trim();
  if(!names)throw Object.assign(Error('baseline path absent'),{code:'ENOENT'});
  return JSON.parse(zlib.gunzipSync(git(['show',sha+':'+p]),{maxOutputLength:32000000}));
 }
 return (day,now)=>{
  if(!validDate(day))throw Error('invalid date');
  const board=load('dist/sports-daily/basketball/'+day+'.json.gz');
  let form=null,status=null;
  try{form=load('dist/sports-detail/basketball/form/'+day+'.json.gz');if(!form)status='invalid';}
  catch(e){status=e.code==='ENOENT'?'missing':'unreadable';}
  return audit(board,day,now,form,status,includeCells);
 };
}
function selfTest(){
 const date='2026-12-08',now=Date.parse(date+'T14:00:00Z'),r={id:'a',date,provider:'ESPN',status:'completed',a:'A',b:'B',score:[80,72],periodScores:[[20,20,20,20],[18,18,18,18]],halfScoreBasis:'verified_quarter_sum'};
 const half={...r,id:'b',provider:'Scores24',periodScores:[[40,40],[36,36]],halfScoreBasis:'reported_halves'};
 const unknown={...r,id:'c',periodScoreBasis:'provider_slots_unverified_format'};
 const scheduled={...r,id:'d',status:'scheduled'};
 const bad={...r,id:'e',periodScores:[[20,20,null,20],[18,18,18,18]]};
 const board={sport:'basketball',date,matches:[r,half,unknown,scheduled,bad]},before=JSON.stringify(board);
 const report=audit(board,date,now),col=name=>report.columns.find(f=>f.name===name);
 assert.equal(report.rows,5);assert.equal(col('Q1').eligible,2);assert.equal(col('Q3').available,1);assert.equal(col('H1').eligible,1);assert.equal(col('คะแนนรายช่วง (ผลจบ)').available,3);assert.equal(report.requestsAttempted,0);assert.equal(JSON.stringify(board),before);
 assert.equal(col('คะแนนรายช่วงตรงกับผลจบ').available,3);
 const byState=auditRange([date],now,()=>report).statusCoverage;
 assert.equal(byState.find(g=>g.status==='completed').fixtureDateRows,4);
 assert.equal(byState.find(g=>g.status==='scheduled').fixtureDateRows,1);
 assert(!byState.find(g=>g.status==='scheduled').columns.some(f=>f.name==='คะแนนรายช่วง (ผลจบ)'));
 assert.equal(byState.reduce((n,g)=>n+g.missingCells,0),report.columnSummary.missingCells);
 const emptyState=auditRange([date],now,()=>{throw Error('missing');});
 assert.deepEqual(emptyState.statusCoverage,[]);
 assert.equal(emptyState.columnSummary.eligibleCells,null);
 assert.equal(col('รูปแบบช่วงคะแนนที่ยืนยันแล้ว').available,3);
 const ot={...r,id:'ot',score:[90,80],periodScores:[[20,20,20,20,10],[18,18,18,18,8]]};
 const incomplete={...ot,id:'bad-ot',periodScores:[[20,20,20,20,10],[18,18,18,18]]};
 const strings={...r,id:'strings',aId:'1',bId:'2',start:date+'T10:00:00Z',periodScores:r.periodScores.map(a=>a.map(String)),score:['80','72']};
 const sidecar={matches:{strings:{ids:['1','2'],start:strings.start,previous:[{rank:4},null],records:[[3,0,2],[0,0,4]]}}};
 const sr=audit({...board,matches:[strings]},date,now,sidecar);
 assert.equal(sr.boundForms,1);assert.equal(sr.columns.find(f=>f.name==='คะแนนรายช่วงตรงกับผลจบ').available,1);assert.equal(sr.columns.find(f=>f.name==='อันดับฤดูกาลก่อน A').available,1);
 const wrong=audit({...board,matches:[{...strings,bId:'3'}]},date,now,sidecar);assert.equal(wrong.boundForms,0);assert.equal(wrong.columns.find(f=>f.name==='อันดับฤดูกาลก่อน A').available,0);
 for(const malformed of [{matches:[]},{matches:null},{...sidecar,sport:'football'},{...sidecar,date:'2026-12-07'}]){
  const m=audit({...board,matches:[strings]},date,now,malformed);
  assert.equal(m.formSidecar,'invalid');assert.equal(m.boundForms,0);
  assert.equal(m.columns.find(f=>f.name==='อันดับฤดูกาลก่อน A').available,0);
  assert.equal(m.columns.find(f=>f.name==='คะแนนรายช่วงตรงกับผลจบ').available,1);
 }
 const tmp=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'basketball-column-audit-'));
 try{
  const bp=path.join(tmp,'dist/sports-daily/basketball',date+'.json.gz'),fp=path.join(tmp,'dist/sports-detail/basketball/form',date+'.json.gz');
  for(const p of [bp,fp])fs.mkdirSync(path.dirname(p),{recursive:true});
  fs.writeFileSync(bp,zlib.gzipSync(JSON.stringify({...board,matches:[strings]})));
  assert.equal(read(date,now,tmp).formSidecar,'missing');
  fs.writeFileSync(fp,Buffer.from('broken gzip'));
  const broken=read(date,now,tmp);
  assert.equal(broken.formSidecar,'unreadable');assert.equal(broken.rows,1);assert.equal(broken.boundForms,0);
  assert.equal(broken.columns.find(f=>f.name==='คะแนนรายช่วงตรงกับผลจบ').available,1);
  assert.equal(auditRange([date],now,(d,t)=>read(d,t,tmp)).measuredDays,1);
  assert.equal(fs.readFileSync(fp,'utf8'),'broken gzip');
  fs.writeFileSync(fp,zlib.gzipSync(JSON.stringify(sidecar)));
  assert.equal(read(date,now,tmp).boundForms,1);
  fs.writeFileSync(bp,Buffer.from('broken canonical'));
  assert.equal(auditRange([date],now,(d,t)=>read(d,t,tmp)).measuredDays,0);
 }finally{fs.rmSync(tmp,{recursive:true,force:true});}
 const otReport=audit({...board,matches:[r,ot,incomplete]},date,now);
 const otCol=otReport.columns.find(f=>f.name==='คะแนน OT (มีช่วงต่อเวลาจากต้นทาง)');
 assert.equal(otCol.eligible,2);assert.equal(otCol.available,1);
 const qTarget=report.qualitySummary.groups.find(g=>g.group==='quarterScores');
 assert.equal(qTarget.status,'below_target');assert.equal(qTarget.fields.find(f=>f.name==='Q3').additionalCellsToTarget,1);
 assert.equal(report.qualitySummary.groups.find(g=>g.group==='reportedHalfScores').status,'met');
 assert.equal(otReport.qualitySummary.groups.find(g=>g.group==='observedOvertimeScores').additionalCellsToTarget,1);
 assert.equal(report.qualitySummary.groups.find(g=>g.group==='observedOvertimeScores').status,'not_measured');
 const split=audit({...board,matches:[{...r,country:'US',competition:'League',gender:'men'},{...half,country:'US',competition:'League',gender:'men'},{...unknown,country:'CA',competition:'League',gender:'men'},{...scheduled,country:'US',competition:'League',gender:'women'},{...bad,country:'US',competition:'League',gender:'men'}]},date,now);
 assert.equal(split.leagueGaps.length,4);
 assert.equal(split.leagueGaps.reduce((n,g)=>n+g.rows,0),5);
 assert(split.leagueGaps.some(g=>g.provider==='ESPN'&&g.country==='US'&&g.gender==='men'&&g.rows===2));
 assert(split.leagueGaps.every((g,i)=>i===0||split.leagueGaps[i-1].gapWeight>=g.gapWeight));
 assert(split.leagueGaps.every(g=>Array.isArray(g.allColumns)&&g.allColumnGapWeight>=g.gapWeight));
 assert.equal(split.leagueGaps.reduce((n,g)=>n+g.allColumnGapWeight,0),split.columnSummary.missingCells);
 assert.equal(split.columnSummary.eligibleCells,split.columnSummary.availableCells+split.columnSummary.missingCells);
 for(const col of split.columns)for(const k of ['eligible','available','missing'])assert.equal(split.leagueGaps.reduce((n,g)=>n+(g.allColumns.find(f=>f.name===col.name)?.[k]||0),0),col[k]);
 assert(split.leagueGaps.some(g=>g.allColumns.some(f=>f.name==='Q1')));
 assert(split.leagueGaps.every(g=>Array.isArray(g.quality.groups)));
 assert(split.leagueQualityPriorities.length>0);
 assert(split.leagueQualityPriorities.every((g,i,a)=>g.targetShortfallCells>0&&(!i||a[i-1].targetShortfallCells>=g.targetShortfallCells)&&g.fields.every(f=>f.additionalCellsToTarget>0)));
 assert(split.leagueQualityPriorities.every(g=>g.fields.reduce((n,f)=>n+f.additionalCellsToTarget,0)===g.targetShortfallCells));
 assert(split.leagueQualityPriorities.some(g=>g.country==='US'&&g.gender==='men'));
 assert(split.leagueQualityPriorities.some(g=>g.country==='US'&&g.gender==='women'));
 assert(split.leagueQualityPriorities.some(g=>g.country==='CA'));
 const conflictRows=[{...r,id:'conflict-source',sourceConflicts:true},{...r,id:'conflict-period',periodScoreConflict:true},{...half,id:'conflict-half',halfScoreConflict:true}];
 const cr=audit({...board,matches:[r,...conflictRows,{...r,id:'virtual',discipline:'ebasketball'},{...r,id:'upcoming',status:'scheduled'}]},date,now);
 const cc=name=>cr.columns.find(f=>f.name===name);
 for(const name of ['คะแนนรายช่วง (ผลจบ)','คะแนนรายช่วงตรงกับผลจบ','รูปแบบช่วงคะแนนที่ยืนยันแล้ว','คะแนนรายช่วงไม่มีข้อมูลขัดแย้ง']){
  assert.equal(cc(name).eligible,4);assert.equal(cc(name).available,1);assert.equal(cc(name).missing,3);
 }
 assert.equal(cc('Q1').eligible,1);
 assert.equal(cr.qualitySummary.groups.find(g=>g.group==='periodIntegrity').status,'below_target');
 assert.equal(cr.qualitySummary.groups.find(g=>g.group==='periodIntegrity').additionalCellsToTarget,3);
 const empty=audit({...board,matches:[]},date,now);
 assert.equal(empty.columnSummary.eligibleCells,0);assert.equal(empty.columnSummary.eligibleCellCoveragePct,null);assert.deepEqual(empty.leagueQualityPriorities,[]);
 const targets=qualityTargets([{name:'ราคา A',eligible:115,available:45,coveragePct:39.13},{name:'ราคา B',eligible:115,available:104,coveragePct:90.43}]);
 const prices=targets.find(g=>g.group==='winnerPrices');
 assert.equal(prices.status,'below_target');assert.equal(prices.fields[0].additionalCellsToTarget,59);assert.equal(prices.fields[1].additionalCellsToTarget,0);
 assert.equal(targets.find(g=>g.group==='priceFreshness').status,'not_measured');
 const priority=fieldRecoveryPriorities(targets);
 assert.equal(priority.length,1);assert.equal(priority[0].name,'ราคา A');assert.equal(priority[0].additionalCellsToTarget,59);
 assert.deepEqual(fieldRecoveryPriorities(qualityTargets([])),[]);
 assert.deepEqual(hourlyCheck(now,()=>{throw Error('missing');}).fieldRecoveryPriorities,[]);
 assert.equal(qualityTargets([{name:'สกอร์',eligible:0,available:0,coveragePct:null}]).find(g=>g.group==='finalScore').status,'not_applicable');
 assert.equal(report.qualitySummary.boardAgeState,'unknown');
 assert.equal(audit({...board,attemptedAt:new Date(now-3600000).toISOString()},date,now).qualitySummary.boardAgeState,'within_one_hour');
 assert.equal(audit({...board,attemptedAt:new Date(now-3600001).toISOString()},date,now).qualitySummary.boardAgeState,'over_one_hour');
 assert.equal(audit({...board,attemptedAt:new Date(now+1).toISOString()},date,now).qualitySummary.boardAgeState,'unknown');
 assert.equal(report.qualitySummary.mode,'advisory_only');
 assert.throws(()=>audit({...board,matches:[r,r]},date,now));assert.throws(()=>audit(board,'2026-12-07',now));assert.throws(()=>audit({...board,matches:[{...r,date:'2026-12-07'}]},date,now));
 const day2='2026-12-07',day3='2026-12-06';
 const range=auditRange([date,day2,day3],now,(d,t)=>{
  if(d===day3)throw Object.assign(Error('absent'),{code:'ENOENT'});
  return d===date?report:audit({...board,date:d,matches:[{...r,date:d}]},d,t);
 });
 assert.equal(range.measuredDays,2);assert.equal(range.unavailableDays,1);assert.equal(range.fixtureDateRows,6);
 assert.equal(range.days[0].status,'missing_board');
 assert.equal(range.columns.find(f=>f.name==='Q1').eligible,3);
 assert.equal(range.columnSummary.eligibleCells,range.columnSummary.availableCells+range.columnSummary.missingCells);
 assert.equal(range.qualityTargets.find(g=>g.group==='periodIntegrity').status,'met');
 assert.equal(range.leagueCoverage.reduce((n,g)=>n+g.fixtureDateRows,0),6);
 assert.equal(range.leagueCoverage.reduce((n,g)=>n+g.missingCells,0),range.columnSummary.missingCells);
 const leagueRange=auditRange([date,day2],now,(d,t)=>audit({...board,date:d,matches:[{...r,date:d,country:'US',competition:'League',gender:'men'}, {...half,date:d,country:'US',competition:'League',gender:'women'}, {...bad,date:d,country:'CA',competition:'League',gender:'men'}]},d,t));
 assert.equal(leagueRange.leagueCoverage.length,3);
 assert(leagueRange.leagueCoverage.every(g=>g.measuredDays===2&&g.fixtureDateRows===2));
 assert.equal(leagueRange.leagueCoverage.find(g=>g.country==='CA').columns.find(f=>f.name==='Q3').missing,2);
 assert.equal(leagueRange.leagueCoverage.find(g=>g.gender==='women').columns.find(f=>f.name==='H1').eligible,2);
 assert(leagueRange.leagueCoverage.every((g,i,a)=>!i||a[i-1].targetShortfallCells>=g.targetShortfallCells));

 assert.equal(range.dailyComparisons.length,2);
 assert.equal(range.dailyComparisons[0].status,'not_comparable');
 assert.equal(range.dailyComparisons[1].status,'comparable');
 const q3=range.dailyComparisons[1].fields.find(f=>f.name==='Q3');
 assert.equal(q3.previousEligible,1);assert.equal(q3.eligible,2);assert.equal(q3.coverageDeltaPp,-50);
 assert.equal(range.dailyComparisons[1].fields.find(f=>f.name==='H1').coverageDeltaPp,null);
 const skipped=auditRange([date,day3],now,(d,t)=>audit({...board,date:d,matches:[{...r,date:d}]},d,t));
 assert.equal(skipped.dailyComparisons[0].status,'not_comparable');
 const noRows=auditRange([date,day2],now,(d,t)=>d===date?report:audit({...board,date:d,matches:[]},d,t));
 assert.equal(noRows.dailyComparisons[0].coverageDeltaPp,null);
 const none=auditRange([date],now,()=>{throw Error('bad archive');});
 assert.deepEqual(none.leagueCoverage,[]);
 assert.equal(none.measuredDays,0);assert.equal(none.fixtureDateRows,null);assert.equal(none.columnSummary.eligibleCells,null);assert.equal(none.columnSummary.eligibleCellCoveragePct,null);
 assert.throws(()=>auditRange([date,date],now));assert.throws(()=>auditRange(['bad'],now));
 const system=systemCheck(now,(d,t)=>audit({...board,date:d,matches:[{...r,date:d}]},d,t));
 assert.equal(system.status,'measured');assert.equal(system.measuredDays,3);assert.equal(system.fixtureDateRows,3);
 assert.equal(system.days[2].date,date);
 const hourly=hourlyCheck(now,(d,t)=>audit({...board,date:d,matches:[{...r,date:d}]},d,t));
 assert.equal(hourly.status,'measured');assert.deepEqual(hourly.columnSummary,system.columnSummary);
 assert.equal(hourly.requestsAttempted,0);assert.equal(hourly.leagueGroups,1);
 assert(!Object.hasOwn(hourly.topLeagueGaps[0],'columns'));
 const history=columnHistory(null,hourly,now);
 assert.equal(history.points.length,1);assert.equal(history.points[0].availableCells,hourly.columnSummary.availableCells);
 const later=now+60000,updated=columnHistory(history,{...hourly,checkedAt:new Date(later).toISOString()},later);
 assert.equal(updated.points.length,1);assert.equal(updated.points[0].observedAt,new Date(later).toISOString());
 assert.equal(columnHistory(updated,{...hourly,status:'partial',checkedAt:new Date(later+3600000).toISOString()},later+3600000).points.length,1);
 assert.equal(columnHistory(history,null,now+32*86400000).points.length,0);
 const historyRoot=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'basketball-history-'));
 try{
  assert(publishColumnHistory(hourly,now,historyRoot));
  const p=path.join(historyRoot,'dist/basketball-api/column-coverage-history.json.gz'),before=fs.readFileSync(p);
  assert(!publishColumnHistory({...hourly,status:'partial'},now,historyRoot));
  assert.deepEqual(fs.readFileSync(p),before);
 }finally{fs.rmSync(historyRoot,{recursive:true,force:true});}
 const unavailableHourly=hourlyCheck(now,()=>{throw Error('missing');});
 assert.equal(unavailableHourly.status,'current_board_unavailable');assert.equal(unavailableHourly.columnSummary.eligibleCells,null);
 assert.deepEqual(unavailableHourly.topLeagueGaps,[]);
 assert.equal(systemCheck(now,(d,t)=>{if(d===day2)throw Error('bad board');return audit({...board,date:d,matches:[]},d,t);}).status,'partial');
 assert.equal(systemCheck(now,()=>{throw Error('unavailable');}).status,'current_board_unavailable');
 assert.equal(systemCheck(Date.parse('2026-12-08T17:00:00Z'),(d,t)=>audit({...board,date:d,matches:[]},d,t)).days[2].date,'2026-12-09');
 const baselineReader=(d,t)=>audit({...board,date:d,matches:[{...r,date:d}]},d,t);
 const currentReader=(d,t)=>audit({...board,date:d,matches:[{...r,date:d,country:'US'}]},d,t);
 const checkpoint=checkpointComparison(now,baselineReader,currentReader);
 assert.equal(checkpoint.status,'comparable');assert.equal(checkpoint.baselineRows,3);assert.equal(checkpoint.currentRows,3);
 assert.equal(checkpoint.fields.find(f=>f.name==='ประเทศ').deltaPp,100);
 assert(checkpoint.coverageDeltaPp>0);
 const partialCheckpoint=checkpointComparison(now,(d,t)=>{if(d===day2)throw Error('unavailable');return baselineReader(d,t);},currentReader);
 assert.equal(partialCheckpoint.status,'not_comparable');assert.equal(partialCheckpoint.coverageDeltaPp,null);
 assert(partialCheckpoint.fields.every(f=>f.deltaPp===null));
 assert.throws(()=>gitBaselineReader('not-a-sha'));
 const forward=forwardDailyTargets(now,(d,t)=>{if(d===day2)throw Error('missing');return {status:'observed_board',rows:10,columns:[{name:'ราคา A',eligible:10,available:8,coveragePct:80},{name:'Q1',eligible:0,available:0,coveragePct:null}],columnSummary:{eligibleCellCoveragePct:80,eligibleCells:10,availableCells:8}};});
 const active=forwardDailyTargets(Date.parse('2026-12-31T17:00:00Z'),(d,t)=>{if(d==='2027-01-08')throw Error('missing');return {status:'observed_board',rows:10,columns:[{name:'ราคา A',eligible:10,available:8,coveragePct:80},{name:'Q1',eligible:0,available:0,coveragePct:null}],columnSummary:{eligibleCellCoveragePct:80,eligibleCells:10,availableCells:8}};},true);
 assert.equal(active.days.length,8);
 assert.equal(active.days[0].date,'2027-01-01');
 assert.equal(active.days[7].date,'2027-01-08');
 assert.equal(active.days[7].status,'board_unavailable');
 assert.equal(active.days[7].shortfallCells,null);
 assert.equal(active.days[0].shortfallCells,1);
 assert.equal(active.days[0].columns[1].status,'not_applicable');
 assert.equal(forward.days.length,5);
 assert.equal(forward.days.find(d=>d.date===day2).status,'board_unavailable');
 assert.equal(forward.days.find(d=>d.date===date).shortfallCells,1);
 assert.equal(forward.days.find(d=>d.date===date).columns[1].status,'not_applicable');
 assert.equal(forward.days[4].date,'2026-12-10');
 assert.equal(forward.days.find(d=>d.date===date).recoveryRouting.status,'fixture_cells_unavailable');
 const routed=forwardDailyTargets(now,(day,clock)=>({
  status:'observed_board',date:day,checkedAt:new Date(clock).toISOString(),rows:1,
  columns:[{name:'อันดับลีก A',eligible:1,available:0,coveragePct:0}],
  columnSummary:{eligibleCellCoveragePct:0,eligibleCells:1,availableCells:0},
  fixtureCells:[{id:'fixture-private',provider:'ESPN',aId:'1',bId:'2',start:day+'T12:00:00Z',country:'US',competition:'NBA',
   fields:[{name:'อันดับลีก A',eligible:1,available:0}]}]
 }));
 assert.equal(routed.days[0].recoveryRouting.status,'advisory_only');
 assert.equal(routed.days[0].recoveryRouting.additionalCellsTo90,1);
 assert.equal(routed.days[0].recoveryRouting.routes[0].route,'current_standings');
 assert(!JSON.stringify(routed).includes('fixture-private'));
 const badRouting=forwardDailyTargets(now,()=>({status:'observed_board',rows:1,columns:[{name:'Q1',eligible:1,available:0,coveragePct:0}],columnSummary:{eligibleCellCoveragePct:0,eligibleCells:1,availableCells:0},fixtureCells:[]}));
 assert.equal(badRouting.days[0].recoveryRouting.status,'reconciliation_failed');
 assert.equal(badRouting.days[0].shortfallCells,1);
 console.log('PASS basketball stored column audit: provider totals, verified quarter/half eligibility, null scores, duplicates, cross-date cell reconciliation and no writes');
}
module.exports={audit,read,forwardDailyTargets,publishForwardTargets,auditRange,compareDays,bangkokDate,systemCheck,aggregateLeagueCoverage,aggregateStatusCoverage,hourlyCheck,columnHistory,publishColumnHistory,checkpointComparison,gitBaselineReader,selfTest};
if(require.main===module){
 try{if(process.argv[2]==='--self-test')selfTest();else if(process.argv[2]==='--system-check')console.log('BASKETBALL_SYSTEM_COVERAGE '+JSON.stringify(systemCheck()));else if(process.argv[2]==='--hourly-check'){const now=Date.now(),r=hourlyCheck(now);console.log('BASKETBALL_HOURLY_FINAL_COVERAGE '+JSON.stringify(r));if(process.argv[3]==='--publish-history'){try{console.log('BASKETBALL_COLUMN_HISTORY_SAVED '+publishColumnHistory(r,now));}finally{const plan=publishForwardTargets(now);console.log('BASKETBALL_FORWARD_TARGETS '+JSON.stringify(plan.days.map(({columns,...day})=>day)));}}}else if(process.argv[2]==='--compare-baseline')console.log('BASKETBALL_CHECKPOINT_COMPARISON '+JSON.stringify({baselineSha:process.argv[3],...checkpointComparison(Date.now(),gitBaselineReader(process.argv[3]))}));else if(process.argv[2]==='--range')console.log(JSON.stringify(auditRange(process.argv.slice(3))));else console.log(JSON.stringify(read(process.argv[2]||bangkokDate(Date.now()))));}
 catch(e){console.error('Basketball audit failed: '+e.message);process.exitCode=1;}
}
