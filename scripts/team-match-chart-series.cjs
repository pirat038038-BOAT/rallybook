'use strict';
// Shared read-only match chart adapter for football, basketball and volleyball.
// Every eligible completed fixture is retained, including missing rank/odds evidence.
const {identity,validRank,prePrices}=require('./build_team_historical_ranks.cjs');
const SPORTS=new Set(['football','basketball','volleyball']);
const scope=v=>JSON.stringify([v.provider,v.season,v.league??null,v.scope??null,v.group??null,v.conference??null,v.split??null]);
function chartSeries(history,overlay,{sport,provider,teamId,country,competition,gender,from,to,limit}={}){
 if(!SPORTS.has(sport)||overlay?.version!==1||overlay.sport!==sport||!Array.isArray(overlay.entries)||!Array.isArray(history?.matches)||typeof provider!=='string'||!provider||teamId==null||!String(teamId).trim())throw Error('Invalid chart inputs');
 teamId=String(teamId);
 const dateOK=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
 if((from!=null&&!dateOK(from))||(to!=null&&!dateOK(to))||(from&&to&&from>to)||(limit!=null&&(!Number.isSafeInteger(limit)||limit<1)))throw Error('Invalid chart filters');
 const byId=new Map(),evidence=new Map(),duplicateEvidence=new Set();
 for(const e of overlay.entries){
  if(!e||typeof e.identity!=='string')continue;
  if(evidence.has(e.identity))duplicateEvidence.add(e.identity);
  else evidence.set(e.identity,e);
 }
 for(const r of history.matches){
  if(!r||r.id==null)continue;
  const id=String(r.id),rows=byId.get(id)||[];rows.push(r);byId.set(id,rows);
 }
 const points=[];let identityReview=0;
 for(const [id,rows] of byId){
  const matchesTeam=r=>r.provider===provider&&[String(r.aId),String(r.bId)].includes(teamId);
  const inFilter=r=>(country==null||r.country===country)&&(competition==null||r.competition===competition)&&(gender==null||r.gender===gender)&&(!from||r.date>=from)&&(!to||r.date<=to);
  const completed=r=>r.status==='completed'&&[1,2,'draw'].includes(r.winner)&&Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>v!=null);
  const r=rows.find(v=>matchesTeam(v)&&inFilter(v)&&completed(v));
  if(!r)continue;
  const key=identity(r);
  if(!key||rows.some(v=>identity(v)!==key||(completed(v)&&(v.winner!==r.winner||JSON.stringify(v.score)!==JSON.stringify(r.score))))){identityReview++;continue;}
  const e=evidence.get(key),bound=e&&String(e.id)===id&&!duplicateEvidence.has(key)?e:null;
  const start=Date.parse(r.start),side=String(r.aId)===teamId?0:1,other=1-side;
  const ranks=[0,1].map(i=>{
   const v=bound?.ranks?.[i];
   return !bound?.rankConflicts?.[i]&&validRank(v,start)?v:null;
  });
  const comparable=!!ranks[0]&&!!ranks[1]&&scope(ranks[0])===scope(ranks[1])&&ranks[0].rank!==ranks[1].rank;
  const p=bound?.prematch;
  const odds=!bound?.prematchConflict&&p?.start===r.start&&prePrices(p)?p:null;
  const reasons=[];
  if(e&&!bound)reasons.push('overlay_identity_review');
  for(const i of [0,1])if(!ranks[i])reasons.push(bound?.rankConflicts?.[i]?'rank_conflict_'+(i===side?'own':'opponent'):'missing_rank_'+(i===side?'own':'opponent'));
  if(ranks.every(Boolean)&&!comparable)reasons.push('rank_scope_review');
  if(!odds)reasons.push(bound?.prematchConflict?'odds_conflict':'missing_prematch_odds');
  points.push({matchId:id,start:r.start,date:r.date,country:r.country??null,competition:r.competition,gender:r.gender??null,
   side:side===0?'A':'B',opponentId:String(r[other===0?'aId':'bId']),opponent:r[other===0?'a':'b']??null,
   outcome:r.winner==='draw'?'D':r.winner===side+1?'W':'L',score:[r.score[side],r.score[other]],
   ownRank:ranks[side]?.rank??null,opponentRank:ranks[other]?.rank??null,
   ownRankEvidence:ranks[side],opponentRankEvidence:ranks[other],
   rankGap:comparable?ranks[other].rank-ranks[side].rank:null,comparable,
   ownOdds:odds?.prices[side]??null,opponentOdds:odds?.prices[other]??null,
   oddsAsOf:odds?.priceInfo.checkedAt??null,oddsEvidence:odds?.priceInfo??null,reasons});
 }
 points.sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.matchId.localeCompare(b.matchId));
 const selected=limit==null?points:points.slice(-limit);
 // A change of competition/season/group or a missing observation breaks the rank line.
 for(let i=0;i<selected.length;i++){
  const p=selected[i],prev=selected[i-1];
  for(const k of ['own','opponent']){
   const a=p[k+'RankEvidence'],b=prev?.[k+'RankEvidence'];
   p[k+'RankBreakBefore']=!a||!b||scope(a)!==scope(b);
  }
 }
 const n=selected.length,counts={completed:n,ownRank:selected.filter(p=>p.ownRank!=null).length,opponentRank:selected.filter(p=>p.opponentRank!=null).length,both:selected.filter(p=>p.ownRank!=null&&p.opponentRank!=null).length,comparable:selected.filter(p=>p.comparable).length,prematchOdds:selected.filter(p=>p.ownOdds!=null).length,chartReady:selected.filter(p=>p.comparable&&p.ownOdds!=null).length};
 const pct=Object.fromEntries(Object.entries(counts).filter(([k])=>k!=='completed').map(([k,v])=>[k,n?Number((100*v/n).toFixed(2)):null]));
 return {version:1,sport,provider,teamId,identityReview,eligibleBeforeLimit:points.length,points:selected,coverage:{...counts,pct,targetPct:90,missingChartTarget:Math.max(0,Math.ceil(n*.9)-counts.chartReady)},
 chart:{bar:{field:'rankGap',axis:'left',labels:'above',positiveMeans:'own_rank_better'},rankAxis:{axis:'right',reversed:true,lines:[{field:'ownRank',breakBefore:'ownRankBreakBefore',labels:'above'},{field:'opponentRank',breakBefore:'opponentRankBreakBefore',labels:'above'}],connectNulls:false},
 oddsPanel:{axis:'decimal_odds',lines:[{field:'ownOdds',dash:true,labels:'above'},{field:'opponentOdds',dash:true,labels:'above'}],connectNulls:false}}};
}
function selfTest(){
 const eq=(a,b)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw Error('Expected '+JSON.stringify(b)+' got '+JSON.stringify(a));};
 const r={id:'m1',provider:'ESPN',aId:'1',bId:'2',a:'A',b:'B',start:'2026-12-01T12:00:00Z',date:'2026-12-01',competition:'League',country:'X',gender:'men',discipline:'teams',status:'completed',winner:1,score:[2,1]};
 const rank=(n,extra={})=>({rank:n,checkedAt:'2026-12-01T08:00:00Z',provider:'ESPN',source:'https://example.test',season:'2026',league:'League',scope:'overall',...extra});
 const quote={start:r.start,prices:[1.5,3],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}};
 const e={id:r.id,identity:identity(r),ranks:[rank(4),rank(8)],prematch:quote};
 const missing={...r,id:'m2',start:'2026-12-02T12:00:00Z',date:'2026-12-02'};
 let cases=0;
 const check=(a,b)=>{eq(a,b);cases++;};
 for(const sport of SPORTS){
  const run=(entries=[e],matches=[r,missing],opts={})=>chartSeries({matches},{version:1,sport,entries},{sport,provider:'ESPN',teamId:'2',...opts});
  let out=run(),p=out.points[0];
  check([p.ownRank,p.opponentRank,p.rankGap,p.ownOdds,p.opponentOdds,p.outcome,p.score],[8,4,-4,3,1.5,'L',[1,2]]);
  check([out.points.length,out.points[1].ownRank,out.points[1].ownOdds,out.points[1].ownRankBreakBefore,out.coverage.chartReady,out.coverage.pct.chartReady],[2,null,null,true,1,50]);
  check(run([e],[r,r]).points.length,1);
  check(run([e],[r,{...r,bId:'99'}]).identityReview,1);
  check(run([e,e]).points[0].ownRank,null);
  check(run([{...e,ranks:[rank(4),rank(8,{scope:'other'})]}]).points[0].rankGap,null);
  check(run([{...e,ranks:[rank(4),rank(8,{checkedAt:r.start})]}]).points[0].ownRank,null);
  check(run([{...e,prematch:{...quote,priceInfo:{...quote.priceInfo,inPlay:true}}}]).points[0].ownOdds,null);
  check(run([{...e,rankConflicts:[false,true],prematchConflict:true}]).points[0].reasons,['rank_conflict_own','odds_conflict']);
  check(run([e],[r,missing],{limit:1}).points.map(p=>p.matchId),['m2']);
  check(run([e],[r,missing],{from:'2026-12-02',to:'2026-12-02'}).coverage.completed,1);
  check(run([e],[r],{competition:'other'}).coverage.pct.chartReady,null);
  check(run([e],[r],{teamId:'1'}).points[0].rankGap,4);
  check(run([e],[r],{teamId:'1'}).points[0].outcome,'W');
 }
 return {passed:cases};
}
module.exports={chartSeries,selfTest};
if(require.main===module){
 const fs=require('node:fs'),z=require('node:zlib');
 const [sport,history,overlay,provider,teamId]=process.argv.slice(2);
 if(sport==='--self-test')console.log(JSON.stringify(selfTest()));
 else{
  const read=p=>JSON.parse((p.endsWith('.gz')?z.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p)).toString('utf8'));
  console.log(JSON.stringify(chartSeries(read(history),read(overlay),{sport,provider,teamId}),null,2));
 }
}
