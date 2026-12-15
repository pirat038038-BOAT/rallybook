'use strict';
const A=require('../dist/basketball-center.js');
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const windows=[7,15,30,60,90,180,365];
// Observed team universe only: past fixtures with exact native league membership.
// A team without verified results still belongs in the denominator.
function teamInventory(rows,provider,rankLookup){
 const teams=new Map();
 for(const r of rows){
  const score=A.final(r),season=A.seasonOf(r)??'unknown',orientation=A.nativeOrientation(r);
  const rank=score?rankLookup(r):null;
  for(const i of [0,1]){
   const id=String(i?r.bId:r.aId),name=i?r.b:r.a;
   const k=JSON.stringify([season,id]),t=teams.get(k)??{id,season,name,names:new Set(),observedFixtures:0,verifiedFinals:0,homeFinals:provider==='Scores24'?null:0,awayFinals:provider==='Scores24'?null:0,rankedFinals:0,periodFinals:0,opponents:new Set(),latest:null};
   t.names.add(name.trim().toLowerCase());t.observedFixtures++;
   if(!t.latest||Date.parse(r.start)>Date.parse(t.latest)){t.name=name;t.latest=r.start;}
   if(score){
    t.verifiedFinals++;
    if(orientation[i]==='home'&&t.homeFinals!==null)t.homeFinals++;
    if(orientation[i]==='away'&&t.awayFinals!==null)t.awayFinals++;
    t.opponents.add(String(i?r.aId:r.bId));
    if((i?rank?.opponentRank:rank?.ownRank)!=null)t.rankedFinals++;
    if(A.verifiedPeriods(r))t.periodFinals++;
   }
   teams.set(k,t);
  }
 }
 const entries=[...teams.values()].map(({names,opponents,...t})=>({...t,identityReview:names.size!==1,observedOpponents:opponents.size})).sort((a,b)=>a.season.localeCompare(b.season)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
 const cell=(n,available)=>({eligible:n,available,missing:n-available,pct:n?Math.round(10000*available/n)/100:null,to90:n?Math.max(0,Math.ceil(.9*n)-available):null});
 const clean=entries.filter(t=>!t.identityReview),n=entries.length;
 return {basis:'observed_native_team_season_pairs_not_complete_roster',teamSeasonPairs:n,uniqueTeamIds:new Set(entries.map(t=>t.id)).size,identityReview:entries.length-clean.length,history:cell(n,clean.filter(t=>t.verifiedFinals>0).length),windows:[5,10,15,20,25].map(size=>({size,...cell(n,clean.filter(t=>t.verifiedFinals>=size).length),home:provider==='Scores24'?null:cell(n,clean.filter(t=>t.homeFinals>=size).length),away:provider==='Scores24'?null:cell(n,clean.filter(t=>t.awayFinals>=size).length)})),entries};
}
function build(master,archiveDates,read,now=Date.now(),overlay=null){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid master');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const dates=Array.from({length:365},(_,i)=>shift(today,-i-1));
 const entries=master.leagues.map(l=>({id:l.id,name:l.name,country:l.country,gender:l.gender,provider:A.sourceScope(l)?.provider??null,rows:[]}));
 const archives={},occurrences=new Map(),assignments=new Map(),masterById=new Map(master.leagues.map(l=>[l.id,l]));
 for(const kind of ['canonical','api']){
  const manifest=new Set(archiveDates[kind]??[]);
  const scoped=entries.filter(l=>l.provider&&(l.provider==='API-Basketball')===(kind==='api'));
  archives[kind]=[];
  for(const date of dates){
   const state={date,status:'missing'};archives[kind].push(state);
   if(!manifest.has(date))continue;
   try{
    const board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    const selections=scoped.map(l=>A.leagueRows(board,masterById.get(l.id),date));
    state.status='valid';
    for(const r of board.matches)if(typeof r?.id==='string'){const k=kind+'|'+r.id;occurrences.set(k,(occurrences.get(k)||0)+1);}
    scoped.forEach((l,i)=>{for(const r of selections[i]){const k=kind+'|'+r.id;assignments.set(k,(assignments.get(k)||0)+1);l.rows.push({k,r});}});
   }catch{state.status='invalid';}
  }
 }
 // Index once instead of scanning the entire rank overlay twice per fixture.
 const indexed=new Map(),validOverlay=overlay?.version===1&&overlay.sport==='basketball'&&Array.isArray(overlay.entries);
 if(validOverlay)for(const e of overlay.entries){if(typeof e?.id!=='string')continue;if(!indexed.has(e.id))indexed.set(e.id,[]);indexed.get(e.id).push(e);}
 const leagues=entries.map(({rows,...l})=>{
  const unique=rows.filter(({k,r})=>occurrences.get(k)===1&&assignments.get(k)===1&&Date.parse(r.start)<=now);
  const clean=unique.filter(({r})=>A.final(r));
  // Classify retained past fixtures, including missing final results.
  // Postponed/cancelled rows do not create an assumed result obligation.
  const lifecycle=unique.map(({r})=>({date:r.date,kind:A.final(r)?'verified_final':r.status==='completed'?'invalid_final':['cancelled','canceled','postponed'].includes(r.status)?'deferred_or_cancelled':['scheduled','live','unconfirmed'].includes(r.status)?'unresolved_past':'other_review'}));
  const lifecycleCounts=from=>{
   const counts={verified_final:0,invalid_final:0,deferred_or_cancelled:0,unresolved_past:0,other_review:0};
   for(const r of lifecycle)if(r.date>=from)counts[r.kind]++;
   const eligible=counts.verified_final+counts.invalid_final+counts.unresolved_past;
   return {observedRows:Object.values(counts).reduce((a,b)=>a+b,0),...counts,eligibleResultRows:eligible,resultCoveragePct:eligible?Math.round(10000*counts.verified_final/eligible)/100:null,resultRowsTo90:eligible?Math.max(0,Math.ceil(.9*eligible)-counts.verified_final):null,duplicateAssignmentsExcluded:rows.filter(({k,r})=>r.date>=from&&(occurrences.get(k)!==1||assignments.get(k)!==1)).length};
  };
  const kind=l.provider==='API-Basketball'?'api':'canonical';
  const measured=clean.map(({r})=>{
   const exact=validOverlay?{version:1,sport:'basketball',entries:indexed.get(r.id)??[]}:null;
   const rank=A.historicalRankPair(r,String(r.aId),exact),odds=A.historicalPreOdds(r,String(r.aId),exact);
   return {date:r.date,season:A.seasonOf(r)??'unknown',aId:String(r.aId),bId:String(r.bId),score:A.final(r),orientation:A.nativeOrientation(r),period:!!A.verifiedPeriods(r),rankA:rank?.ownRank!=null,rankB:rank?.opponentRank!=null,comparable:rank?.comparable===true,odds:odds.ownOdds!=null&&odds.opponentOdds!=null};
  });
  const cell=(rows,key)=>{
   const eligible=rows.length,available=rows.filter(r=>r[key]).length;
   return {eligible,available,missing:eligible-available,pct:eligible?Math.round(10000*available/eligible)/100:null,to90:eligible?Math.max(0,Math.ceil(eligible*9/10)-available):null};
  };
  const metrics=rows=>Object.fromEntries(['period','rankA','rankB','comparable','odds'].map(k=>[k,cell(rows,k)]));
  const seasons=[...new Set(measured.map(r=>r.season))].sort().map(season=>{
   const sample=measured.filter(r=>r.season===season),days=[...new Set(sample.map(r=>r.date))].sort(),teams=new Set(sample.flatMap(r=>[r.aId,r.bId]));
   const oriented=sample.filter(r=>r.orientation[0]==='home'&&r.orientation[1]==='away');
   return {season,firstObserved:days[0],lastObserved:days.at(-1),observedMatchDays:days.length,verifiedFinals:sample.length,observedTeams:teams.size,
    score:{totalPoints:sample.reduce((n,r)=>n+r.score[0]+r.score[1],0),averageTotalPoints:sample.reduce((n,r)=>n+r.score[0]+r.score[1],0)/sample.length,
     sideAWins:sample.filter(r=>r.score[0]>r.score[1]).length,sideBWins:sample.filter(r=>r.score[1]>r.score[0]).length,ties:sample.filter(r=>r.score[0]===r.score[1]).length,
     homeAwayObserved:oriented.length,homeWins:oriented.length?oriented.filter(r=>r.score[0]>r.score[1]).length:null,awayWins:oriented.length?oriented.filter(r=>r.score[1]>r.score[0]).length:null},
    metrics:metrics(sample)};
  });
  const rankLookup=r=>A.historicalRankPair(r,String(r.aId),validOverlay?{version:1,sport:'basketball',entries:indexed.get(r.id)??[]}:null);
  const profileInventory=l.provider&&archives[kind].some(d=>d.status==='valid')?teamInventory(unique.map(v=>v.r),l.provider,rankLookup):null;
  return {...l,seasons,profileInventory,windows:windows.map(days=>{
   const from=shift(today,-days),sample=measured.filter(r=>r.date>=from),valid=l.provider?archives[kind].slice(0,days).filter(d=>d.status==='valid').length:0;
   const period=sample.filter(r=>r.period).length;
   return {days,from,to:shift(today,-1),validArchiveDays:l.provider?valid:null,missingOrInvalidDays:l.provider?days-valid:null,verifiedFinals:valid?sample.length:null,verifiedPeriods:valid?period:null,periodCoveragePct:sample.length?Math.round(10000*period/sample.length)/100:null,periodCellsTo90:sample.length?Math.max(0,Math.ceil(.9*sample.length)-period):null,metrics:valid?metrics(sample):null,resultLifecycle:valid?lifecycleCounts(from):null};
  })};
 });
 return {schema:1,sport:'basketball',basis:'retained_historical_observations_not_fixture_completeness',checkedAt:new Date(now).toISOString(),today,archives,leagues,requestsAttempted:0,worldwideFixtureCoverage:null};
}
function selfTest(){
 const assert=require('node:assert/strict'),now=Date.parse('2026-12-15T04:00:00Z'),day='2026-12-14';
 const m={sport:'basketball',leagues:[{id:'1',name:'NBA',gender:'men',binding:{provider:'ESPN',feed:'basketball/nba'}},{id:'2',name:'Unknown',gender:'women'}]};
 const b=build(m,{canonical:[day],api:[]},()=>({sport:'basketball',date:day,matches:[]}),now);
 assert.equal(b.leagues[0].windows[0].validArchiveDays,1);
 assert.equal(b.leagues[0].windows[0].verifiedFinals,0);
 assert.equal(b.leagues[0].windows[0].missingOrInvalidDays,6);
 assert.equal(b.leagues[1].windows[0].verifiedFinals,null);
 assert.equal(b.leagues[0].windows[0].periodCoveragePct,null);
 assert.equal(b.worldwideFixtureCoverage,null);
 assert.equal(b.leagues[0].windows.at(-1).days,365);
 assert.equal(b.leagues[0].windows.at(-1).missingOrInvalidDays,364);
 assert.equal(b.leagues[1].windows.at(-1).metrics,null);
 const old='2026-06-15',row={id:'espn-basketball-1',provider:'ESPN',date:old,start:old+'T10:00:00Z',aId:'1',bId:'2',a:'A',b:'B',competition:'NBA',gender:'men',status:'completed',score:[100,90],winner:1,sourceContexts:[{provider:'ESPN',feed:'basketball/nba',seasonYear:2026,tableKey:'ESPN|basketball/nba|2026',teamIds:['1','2']}],prices:[1.5,2.5],priceInfo:{phase:'prematch',checkedAt:old+'T09:00:00Z'}};
 const long=build(m,{canonical:[old],api:[]},()=>({sport:'basketball',date:old,matches:[row]}),now);
 assert.equal(long.leagues[0].windows.at(-1).verifiedFinals,1);
 assert.equal(long.leagues[0].windows.at(-1).metrics.odds.available,1);
 assert.equal(long.leagues[0].windows.at(-1).metrics.rankA.available,0);
 assert.equal(long.leagues[0].seasons.length,1);
 const season=long.leagues[0].seasons[0];
 assert.equal(season.verifiedFinals,1);assert.equal(season.observedTeams,2);
 assert.equal(season.firstObserved,old);assert.equal(season.lastObserved,old);
 assert.equal(season.score.averageTotalPoints,190);assert.equal(season.score.homeWins,1);
 assert.equal(season.score.awayWins,0);
 assert.equal(b.leagues[1].seasons.length,0);
 const inventory=long.leagues[0].profileInventory;
 assert.equal(inventory.teamSeasonPairs,2);assert.equal(inventory.history.available,2);assert.equal(inventory.windows[0].available,0);
 assert.equal(inventory.entries.find(t=>t.id==='1').homeFinals,1);assert.equal(inventory.entries.find(t=>t.id==='2').awayFinals,1);
 assert.equal(b.leagues[1].profileInventory,null);
 const unresolved={...row,id:'espn-basketball-8',aId:'3',a:'C',status:'scheduled',score:null,winner:null};
 const review=teamInventory([row,unresolved,{...row,id:'espn-basketball-9',a:'Different'}],'ESPN',()=>null);
 assert.equal(review.teamSeasonPairs,3);assert.equal(review.identityReview,1);assert.equal(review.history.available,1);
 assert.equal(review.entries.find(t=>t.id==='3').verifiedFinals,0);
 assert.equal(teamInventory([row],'Scores24',()=>null).windows[0].home,null);
 const rows=[row,{...row,id:'espn-basketball-2',status:'scheduled',score:null,winner:null},{...row,id:'espn-basketball-3',status:'completed',score:[90,100],winner:1},{...row,id:'espn-basketball-4',status:'postponed',score:null,winner:null}];
 const life=build(m,{canonical:[old],api:[]},()=>({sport:'basketball',date:old,matches:rows}),now).leagues[0].windows.at(-1).resultLifecycle;
 assert.equal(life.observedRows,4);assert.equal(life.verified_final,1);assert.equal(life.invalid_final,1);assert.equal(life.unresolved_past,1);assert.equal(life.deferred_or_cancelled,1);assert.equal(life.resultCoveragePct,33.33);assert.equal(life.resultRowsTo90,2);
 assert.equal(b.leagues[0].windows[0].resultLifecycle.resultCoveragePct,null);assert.equal(b.leagues[1].windows[0].resultLifecycle,null);
 // The report must count the same exact-fixture historical odds as the UI.
 const identity=JSON.stringify([row.id,row.provider,row.aId,row.bId,row.start,row.date,row.competition,null,row.gender,null]);
 const prematch={start:row.start,prices:row.prices,priceInfo:row.priceInfo};
 const overlay={version:1,sport:'basketball',entries:[{id:row.id,identity,prematch}]};
 const stripped={...row,prices:null,priceInfo:null};
 const read=()=>({sport:'basketball',date:old,matches:[stripped]});
 assert.equal(build(m,{canonical:[old],api:[]},read,now,overlay).leagues[0].windows.at(-1).metrics.odds.available,1);
 const conflict={...overlay,entries:[{id:row.id,identity,prematchConflict:true}]};
 assert.equal(build(m,{canonical:[old],api:[]},()=>({sport:'basketball',date:old,matches:[row]}),now,conflict).leagues[0].windows.at(-1).metrics.odds.available,0);
 const duplicate={...overlay,entries:[overlay.entries[0],overlay.entries[0]]};
 assert.equal(build(m,{canonical:[old],api:[]},read,now,duplicate).leagues[0].seasons[0].metrics.odds.available,0);
}
if(require.main===module){
 if(process.argv.includes('--self-test')){selfTest();console.log('PASS historical coverage');}
 else{
  const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),dist=path.resolve(__dirname,'../dist');
  const folders={canonical:path.join(dist,'sports-daily','basketball'),api:path.join(dist,'basketball-api')};
  const readFile=p=>JSON.parse(p.endsWith('.gz')?z.gunzipSync(fs.readFileSync(p),{maxOutputLength:64*1024*1024}).toString('utf8'):fs.readFileSync(p,'utf8'));
  const master=readFile(path.join(folders.api,'league-master-priority-a.json'));
  const dates=Object.fromEntries(Object.entries(folders).map(([k,p])=>[k,fs.readdirSync(p).filter(f=>/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(f)).map(f=>f.slice(0,-8))]));
  let overlay=null;try{overlay=readFile(path.join(dist,'sports-detail','basketball','historical-ranks.json.gz'));}catch{}
  const report=build(master,dates,(k,d)=>readFile(path.join(folders[k],d+'.json.gz')),Date.now(),overlay);
  if(process.argv.includes('--write')){const out=path.join(folders.api,'historical-coverage.json');fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);}
  console.log(JSON.stringify(process.argv.includes('--write')?{checkedAt:report.checkedAt,leagues:report.leagues.length,windows,archiveDays:Object.fromEntries(Object.entries(report.archives).map(([k,v])=>[k,v.filter(d=>d.status==='valid').length])),requestsAttempted:0}:report));
 }
}
module.exports={build,selfTest,teamInventory};
