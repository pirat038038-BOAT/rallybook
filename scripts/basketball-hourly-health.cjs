'use strict';
// Read-only monitor: attempt freshness, provider health and public readback
// are separate. A successful attempt is not proof of fresh underlying odds.
const localDate=ms=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(ms));
const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
function age(value,now,limit){
 const at=stamp(value);
 if(!Number.isFinite(at)||at>now)return {state:value==null?'missing':'invalid',at:null,ageMinutes:null};
 const minutes=(now-at)/60000;
 return {state:minutes>limit?'stale':'fresh',at:new Date(at).toISOString(),ageMinutes:Math.round(minutes*100)/100};
}
function dailyLeagueHealth(master,plan,fieldGoals,date,now){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||new Set(master.leagues.map(l=>l?.id)).size!==master.leagues.length||typeof fieldGoals!=='function')return null;
 const checked=age(plan?.checkedAt,now,60),valid=plan?.schema===1&&plan.sport==='basketball'&&plan.basis==='priority_a_exact_native_daily_column_observations'&&checked.at&&Array.isArray(plan.days);
 const days=[date,new Date(Date.parse(date+'T00:00:00Z')+86400000).toISOString().slice(0,10)];
 const rows=[];
 for(const day of days){
  const boards=valid?plan.days.filter(d=>d?.date===day):[],byId=new Map();
  if(boards.length===1&&Array.isArray(boards[0].leagues))for(const l of boards[0].leagues){if(!byId.has(l?.id))byId.set(l?.id,[]);byId.get(l?.id).push(l);}
  for(const l of master.leagues){
   const found=byId.get(l.id),p=found?.length===1&&found[0].provider===(l.binding?.provider??null)?found[0]:null;
   const fields=fieldGoals(p?.columns),measured=fields.filter(f=>f.eligible>0),below=measured.filter(f=>f.state==='below_target'),unmeasured=fields.filter(f=>f.state==='unmeasured').length;
   rows.push({date:day,id:l.id,provider:l.binding?.provider??null,status:!l.binding?'unmapped':!p?'unmeasured':!measured.length?'no_sample':below.length?'below_target':unmeasured?'partial_scope':'target_met',observedMatches:Number.isSafeInteger(p?.rows)&&p.rows>=0?p.rows:null,measuredFields:measured.length,unmeasuredFields:unmeasured,belowTargetFields:below.length,cellsToTarget:measured.length?below.reduce((n,f)=>n+f.gap,0):null,oddsFreshness:fields.filter(f=>['ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.'].includes(f.name))});
  }
 }
 return {checkedAt:checked.at,state:valid?checked.state:'unmeasured',days,rows};
}
const sourceKeys=['ESPN|basketball/nba','ESPN|basketball/wnba','ESPN|basketball/mens-college-basketball','ESPN|basketball/womens-college-basketball','Scores24','Betapilive','AiScore'];
function sourceFreshness(history,date,now){
 return Array.from({length:8},(_,offset)=>{
  const day=new Date(Date.parse(date+'T00:00:00Z')+offset*86400000).toISOString().slice(0,10);
  // The extended horizon is sampled, not promised hourly. Keep a separate
  // six-hour observation target for D+2..D+7 and never count absent data.
  const thresholdMinutes=offset<=1?60:360;
  const sources=sourceKeys.map(key=>{
   const row=history?.[day]?.[key],attempt=age(row?.attemptedAt,now,thresholdMinutes);
   let observation=age(row?.lastUsableAt,now,thresholdMinutes);
   const count=row?.lastUsableRows,status=row?.lastUsableStatus;
   const valid=Number.isSafeInteger(count)&&count>=0&&(status==='ok'||status==='partial'&&count>0)&&!(key==='AiScore'&&count===0);
   if(!valid||!observation.at)observation={state:observation.state==='invalid'||row?.lastUsableAt!=null?'invalid':'missing',at:null,ageMinutes:null};
   return {key,scope:key==='AiScore'?'rolling_board_exact_date_rows':'dated_board',attempt,latestStatus:row?.status??'not_checked',observation,observedRows:observation.at?count:null,observationStatus:observation.at?status:null};
  });
  return {date:day,offset,thresholdMinutes,sources,freshSources:sources.filter(s=>s.observation.state==='fresh').length,
   completeFreshSources:sources.filter(s=>s.observation.state==='fresh'&&s.observationStatus==='ok').length,
   expectedSources:sources.length};
 });
}
function build(index,receipt,integrity,now=Date.now(),extra={}){
 if(!Number.isFinite(now))throw Error('invalid clock');
 const date=localDate(now),sport=index?.sports?.basketball,board=sport?.dates?.[date],pub=receipt?.sportsDaily?.basketball;
 const attempt=age(sport?.lastAttemptAt,now,60),snapshot=age(board?.checkedAt,now,60);
 const proof=age(receipt?.readbackAt,now,60),publishedAttempt=stamp(pub?.attemptedAt);
 const validCount=n=>Number.isSafeInteger(n)&&n>=0;
 const publication=pub?.date===date&&pub.readbackVerified===true&&validCount(pub.matches)&&proof.at&&Number.isFinite(publishedAttempt)&&publishedAttempt<=stamp(proof.at)&&localDate(publishedAttempt)===date;
 const matches=validCount(board?.matches)?board.matches:null;
 const aligned=!!publication&&matches!==null&&matches===pub.matches&&stamp(board?.checkedAt)===publishedAttempt;
 const providers={};
 for(const s of Array.isArray(sport?.sources)?sport.sources:[]){
  if(!s||s.date!==date||typeof s.provider!=='string'||!s.provider)continue;
  const row=providers[s.provider]??={ok:0,failed:0,other:0};
  row[s.status==='ok'?'ok':s.status==='failed'?'failed':'other']++;
 }
 const windows=[-1,0,1,2].map(offset=>{
  const day=new Date(Date.parse(date+'T00:00:00Z')+offset*86400000).toISOString().slice(0,10),v=sport?.dates?.[day],freshness=age(v?.checkedAt,now,60);
  return {date:day,offset,...freshness,matches:validCount(v?.matches)?v.matches:null,connectionStatus:v?.connectionStatus??null};
 });
 const sourceWindows=sourceFreshness(sport?.sourceObservationHistory,date,now);
 const leagueHealth=dailyLeagueHealth(extra.master,extra.plan,extra.fieldGoals,date,now);
 const warnings=[];
 if(attempt.state!=='fresh')warnings.push('attempt_'+attempt.state);
 if(sourceWindows.slice(0,2).some(d=>d.freshSources<d.expectedSources))warnings.push('today_or_tomorrow_source_observation_not_fresh');
 if(sourceWindows.slice(0,2).some(d=>d.completeFreshSources<d.freshSources))warnings.push('today_or_tomorrow_source_observation_partial');
 if(sourceWindows.slice(0,2).some(d=>d.sources.some(s=>['failed','deferred','ambiguous_attempt','retained_observation','unverified_observation'].includes(s.latestStatus))))warnings.push('today_or_tomorrow_latest_source_attempt_unusable');
 if(snapshot.state!=='fresh'||matches===null)warnings.push('board_not_verified_fresh');
 if(board?.connectionStatus!=='ok')warnings.push('board_connection_'+(board?.connectionStatus==='partial'?'partial':'unverified'));
 if(Object.values(providers).some(p=>p.failed))warnings.push('provider_partial_failure');
 if(!publication||proof.state!=='fresh'||!aligned)warnings.push('public_readback_not_current');
 if(windows.some(v=>v.offset>0&&(v.state!=='fresh'||v.matches===null)))warnings.push('future_board_not_verified_fresh');
 if(windows.some(v=>v.offset>0&&v.connectionStatus!=='ok'))warnings.push('future_board_partial_or_unverified');
 if(leagueHealth?.state!=='fresh')warnings.push('league_column_audit_not_fresh');
 if(leagueHealth?.rows.some(r=>r.status==='below_target'))warnings.push('league_columns_below_target');
 const lossAge=age(integrity?.checkedAt,now,60),lost=integrity?.totals?.lost,compared=integrity?.comparedDays;
 const measured=integrity?.sport==='basketball'&&lossAge.at&&validCount(lost)&&validCount(compared)&&compared>0;
 if(measured&&lossAge.state==='fresh'&&lost>0)warnings.push('cell_availability_decreased');
 return {schema:1,sport:'basketball',basis:'hourly_retained_evidence_not_live_source_validation',checkedAt:new Date(now).toISOString(),date,thresholdMinutes:60,
  attempt,snapshot:{...snapshot,matches,connectionStatus:board?.connectionStatus??null},providers,
  publication:{...proof,verified:!!publication,alignedWithIndex:aligned,matches:publication?pub.matches:null},
  integrity:{...lossAge,comparedDays:measured?compared:null,lostCells:measured?lost:null},
  windows,sourceWindows,leagueHealth,warnings,requestsAttempted:0};
}
function selfTest(){
 const now=Date.parse('2026-12-15T03:00:00Z'),date='2026-12-15',at='2026-12-15T02:30:00Z';
 const index={sports:{basketball:{lastAttemptAt:at,dates:{[date]:{checkedAt:at,matches:0,connectionStatus:'ok'}},sources:[{provider:'ESPN',date,status:'ok'},{provider:'Scores24',date,status:'failed'}]}}};
 const receipt={readbackAt:'2026-12-15T02:40:00Z',sportsDaily:{basketball:{date,readbackVerified:true,matches:0,attemptedAt:at}}};
 const integrity={sport:'basketball',checkedAt:at,comparedDays:1,totals:{lost:2}};
 const r=build(index,receipt,integrity,now);
 const tomorrow='2026-12-16';
 const matrix=sourceFreshness({[date]:{Scores24:{attemptedAt:at,status:'failed',lastUsableAt:at,lastUsableStatus:'ok',lastUsableRows:0},Betapilive:{attemptedAt:at,status:'partial',lastUsableAt:at,lastUsableStatus:'partial',lastUsableRows:2},AiScore:{lastUsableAt:at,lastUsableStatus:'ok',lastUsableRows:0}},[tomorrow]:{Scores24:{lastUsableAt:'2026-12-15T01:00:00Z',lastUsableStatus:'ok',lastUsableRows:3}}},date,now);
 const sourceMatrix=matrix.length===8&&matrix[0].freshSources===2&&matrix[0].completeFreshSources===1&&matrix[0].sources.find(s=>s.key==='Scores24').latestStatus==='failed'&&matrix[0].sources.find(s=>s.key==='AiScore').observation.state==='invalid'&&matrix[1].sources.find(s=>s.key==='Scores24').observation.state==='stale'&&matrix[2].thresholdMinutes===360&&matrix[7].date==='2026-12-22';
 return {sourceMatrix,fresh:r.attempt.state==='fresh',emptyBoard:r.snapshot.matches===0,aligned:r.publication.alignedWithIndex,partial:r.warnings.includes('provider_partial_failure'),loss:r.warnings.includes('cell_availability_decreased'),stale:build(index,receipt,integrity,now+3600000).attempt.state==='stale',missing:build(null,null,null,now).snapshot.matches===null,mismatch:!build(index,{...receipt,sportsDaily:{basketball:{...receipt.sportsDaily.basketball,matches:1}}},null,now).publication.alignedWithIndex,future:age('2026-12-16T00:00:00Z',now,60).state==='invalid',midnight:build(index,receipt,integrity,Date.parse('2026-12-15T17:01:00Z')).snapshot.matches===null};
}
module.exports={build,selfTest,dailyLeagueHealth,sourceFreshness};
if(require.main===module){const checks=selfTest();console.log(JSON.stringify(checks));if(!Object.values(checks).every(Boolean))process.exitCode=1;}
