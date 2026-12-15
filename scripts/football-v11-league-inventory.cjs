'use strict';
// Read-only inventory of the same league directory used by the football page.
const fs=require('node:fs');
const path=require('node:path');
const zlib=require('node:zlib');
const {createHash}=require('node:crypto');
const {footballLeagueDirectory,footballLeagueCoverage,footballPreKickoffRanks,footballVerifiedTeamStats,footballExplicitPlayerStats}=require('../dist/football.js');
function read(root,file,key){
 const obj=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,file))).toString('utf8'));
 if(!Array.isArray(obj[key])) throw new Error('Invalid archive: '+file);
 return obj[key];
}
function assess(r){
 // Only explicit senior division labels are safe enough for a standings-gap queue.
 // Cup, youth, reserve and unknown formats require a separate applicability review.
 const standingsApplicable=['senior','women'].includes(r.category)&&Number.isInteger(r.tier)&&r.tier>0;
 const actions=[];
 if(!r.matches)actions.push('fixture_history_missing');
 if(!r.tables)actions.push(standingsApplicable?'standings_recovery':'standings_applicability_review');
 if(r.country==='ไม่ระบุประเทศ')actions.push('country_identity_review');
 return {directoryId:'FB-'+createHash('sha256').update(JSON.stringify([r.country,r.category,r.name.normalize('NFKC').trim().toLowerCase()])).digest('hex').slice(0,24),standingsApplicable:standingsApplicable?true:null,actions,completion:'not_verified'};
}
// Exact punctuation/spacing variants are review candidates, never automatic merges.
function aliasCandidates(leagues){
 const groups=new Map();
 for(const l of leagues){
  const name=l.name.normalize('NFKC').toLowerCase().replace(/[\p{P}\p{Z}\s]+/gu,' ').trim();
  if(!name||l.country==='ไม่ระบุประเทศ')continue;
  const key=JSON.stringify([l.country,l.category,name]);
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(l);
 }
 return [...groups.values()].filter(g=>g.length>1).map(g=>({
  country:g[0].country,category:g[0].category,reason:'punctuation_or_spacing_variant',
  entries:g.map(({directoryId,name,tier,providers})=>({directoryId,name,tier,providers})),
  status:'manual_review_required'
 }));
}
// Prioritize explicitly classified divisions, not unverified name guesses.
function priorityQueue(leagues,limit=200){
 return leagues.filter(l=>['senior','women'].includes(l.category)&&Number.isInteger(l.tier)&&l.tier>0&&l.country!=='ไม่ระบุประเทศ')
 .sort((a,b)=>a.tier-b.tier||Number(Boolean(b.matches))-Number(Boolean(a.matches))||a.country.localeCompare(b.country)||a.name.localeCompare(b.name))
 .slice(0,limit).map(l=>({directoryId:l.directoryId,country:l.country,name:l.name,category:l.category,tier:l.tier,actions:l.actions,status:l.status}));
}
// Preserve source season labels verbatim; never infer season from match calendar year.
function seasonInventory(r){
 const seasons=new Map();
 for(const t of r.tableSnapshots||[]){
  const labels=new Set((t.rows||[]).map(x=>x.season).filter(x=>typeof x==='string'&&x.trim()||typeof x==='number'&&Number.isFinite(x)).map(x=>String(x).trim()));
  for(const label of labels){
   if(!seasons.has(label))seasons.set(label,{season:label,tableSnapshots:0});
   seasons.get(label).tableSnapshots++;
  }
 }
 return {seasons:[...seasons.values()].sort((a,b)=>a.season.localeCompare(b.season)),unboundMatchRows:r.matches,scope:'Table season labels only; fixture season linkage not verified'};
}
// Coverage denominator is all stored completed fixtures in explicitly ranked divisions.
 // Unknown competition formats are reported separately, not classified as failures.
function rankCoverage(r){
 const rows=r.matchRows||[];
 const applicable=['senior','women'].includes(r.category)&&Number.isInteger(r.tier)&&r.tier>0;
 const completed=rows.filter(x=>x.status==='completed');
 const verified=completed.filter(x=>footballPreKickoffRanks(x,x.aKey)&&footballPreKickoffRanks(x,x.bKey)).length;
 const eligible=applicable?completed.length:0;
 return {applicability:applicable?'ranked_division':'review_required',completed:completed.length,verified,eligible,
  missing:applicable?eligible-verified:null,coveragePct:eligible?Math.round(10000*verified/eligible)/100:null,
  targetPct:95,scope:'Stored completed fixtures; verified pre-kickoff observations only; not full season coverage'};
}
// Native table keys are evidence for routing, not proof of provider availability.
function standingsRecovery(r){
 const applicable=['senior','women'].includes(r.category)&&Number.isInteger(r.tier)&&r.tier>0;
 const supported=new Set(['eng.1','eng.2','esp.1','ger.1','ita.1','fra.1','ned.1','por.1','bra.1']);
 const retained=new Set((r.tableSnapshots||[]).filter(t=>Array.isArray(t.rows)&&t.rows.length>0).map(t=>t.key));
 const keys=new Set();
 for(const m of r.matchRows||[])for(const key of Array.isArray(m.tableKeys)?m.tableKeys:[]){
  if(typeof key==='string'&&/^ESPN\|soccer\/[a-z]+\.[a-z0-9.]+\|\d{4}$/.test(key))keys.add(key);
 }
 const tasks=[...keys].sort().map(key=>{
  const feed=key.split('|')[1].slice(7);
  return {tableKey:key,seasonYear:Number(key.split('|')[2]),route:retained.has(key)?'retained_table_review':!applicable?'applicability_review':r.category==='senior'&&supported.has(feed)?'football_data_candidate':'provider_mapping_review'};
 });
 return {applicable:applicable?true:null,tasks,unmapped:applicable&&keys.size===0,scope:'Read-only routing candidates; no network calls or publication authorization'};
}
// Audit usable archived results and observed same-league H2H depth.
function historyCoverage(r){
 const completed=(r.matchRows||[]).filter(m=>m.status==='completed');
 const seen=new Set(),pairs=new Map(),teams=new Map();
 let verified=0,scored=0,duplicates=0,unbound=0;
 for(const m of completed){
  if(typeof m.id!=='string'||!m.id.trim()){unbound++;continue;}
  if(seen.has(m.id)){duplicates++;continue;}seen.add(m.id);
  if(m.sourceConflicts&&(Array.isArray(m.sourceConflicts)?m.sourceConflicts.length:true))continue;
  if(![1,2,'draw'].includes(m.winner))continue;
  verified++;
  if(Array.isArray(m.score)&&m.score.length===2&&m.score.every(x=>(typeof x==='number'||typeof x==='string'&&/^\d+$/.test(x))&&Number.isSafeInteger(Number(x))&&Number(x)>=0))scored++;
  const keys=[m.aKey,m.bKey];
  if(keys.some(k=>typeof k!=='string'||!k.trim()||['0','-1','-2','None','null','undefined'].includes(k.split('|').at(-1)))||keys[0]===keys[1])continue;
  if(!Number.isFinite(Date.parse(m.start))||typeof m.start!=='string'||!/(Z|[+-]\d{2}:\d{2})$/i.test(m.start))continue;
  for(const k of keys)teams.set(k,(teams.get(k)||0)+1);
  const pair=JSON.stringify(keys.sort());pairs.set(pair,(pairs.get(pair)||0)+1);
 }
 const windows=[5,10,15,20].map(n=>({window:n,teamsWithDepth:[...teams.values()].filter(x=>x>=n).length,pairsWithDepth:[...pairs.values()].filter(x=>x>=n).length}));
 const eligible=completed.length-duplicates;
 return {completed:completed.length,duplicateRows:duplicates,unboundRows:unbound,eligible,verified,scored,resultCoveragePct:eligible?Math.round(10000*verified/eligible)/100:null,scoreCoveragePct:eligible?Math.round(10000*scored/eligible)/100:null,teams:teams.size,pairs:pairs.size,windows,scope:'Observed archive only; not season completeness or full cross-league H2H'};
}
// Audit archived match detail availability; a partial lineup is not a full lineup.
function detailCoverage(r){
 const rows=(r.matchRows||[]).filter(m=>m.status==='completed');
 const counts=new Map();
 for(const m of rows)if(typeof m.id==='string'&&m.id.trim())counts.set(m.id,(counts.get(m.id)||0)+1);
 const totals={completedRows:rows.length,uniqueFixtures:counts.size,duplicateOrUnboundRows:0,teamStatsBoth:0,lineupsBoth:0,startingXIBoth:0,playerStatsAny:0,playerStatsBoth:0};
 const metrics={};
 for(const m of rows){
  if(counts.get(m.id)!==1){totals.duplicateOrUnboundRows++;continue;}
  const stats=footballVerifiedTeamStats(m,m.aKey);
  if(stats?.length===2&&stats.every(x=>Object.keys(x).length)){
   totals.teamStatsBoth++;
   for(const k of Object.keys(stats[0]))if(Number.isFinite(stats[1][k]))metrics[k]=(metrics[k]||0)+1;
  }
  const d=m.matchMetadata;
  if(m.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(m.id)||![1,2,'draw'].includes(m.winner)||(m.sourceConflicts&&(Array.isArray(m.sourceConflicts)?m.sourceConflicts.length:true))||!d||d.provider!=='ESPN'||'espn-football-'+d.eventId!==m.id||d.start!==m.start||d.homeAwayVerified!==true||!Array.isArray(d.teamIds)||d.teamIds.length!==2||d.teamIds[0]!==String(m.aId)||d.teamIds[1]!==String(m.bId)||d.teamIds[0]===d.teamIds[1]||!d.teamIds.every(x=>/^[1-9]\d*$/.test(x))||!Array.isArray(d.lineups))continue;
  const groups=d.teamIds.map(id=>d.lineups.filter(g=>g?.teamId===id));
  if(groups.some(g=>g.length!==1||!Array.isArray(g[0].players)||!g[0].players.length))continue;
  const players=groups.map(g=>g[0].players),all=players.flat();
  if(all.some(p=>!p||!/^[1-9]\d*$/.test(String(p.id))||typeof p.name!=='string'||!p.name.trim())||new Set(all.map(p=>String(p.id))).size!==all.length)continue;
  totals.lineupsBoth++;
  if(players.every(ps=>ps.filter(p=>p.starter===true).length===11))totals.startingXIBoth++;
  const available=players.map(ps=>ps.some(p=>Object.keys(footballExplicitPlayerStats(p)).some(k=>k!=='played')));
  if(available.some(Boolean))totals.playerStatsAny++;
  if(available.every(Boolean))totals.playerStatsBoth++;
 }
 const denominator=rows.length;
 const pct=n=>denominator?Math.round(10000*n/denominator)/100:null;
 return {...totals,targetPct:90,coveragePct:{teamStatsBoth:pct(totals.teamStatsBoth),lineupsBoth:pct(totals.lineupsBoth),startingXIBoth:pct(totals.startingXIBoth),playerStatsBoth:pct(totals.playerStatsBoth)},pairedTeamMetrics:metrics,scope:'All stored completed rows; ambiguous IDs excluded from numerators; playerStatsBoth means at least one numeric metric per team, not complete player statistics'};
}
function inventory(matches,tables){
 const rows=footballLeagueDirectory(matches,tables);
 const countries=footballLeagueCoverage(rows);
 const totals={registered:rows.length,withMatches:0,withTables:0,both:0,onlyMatches:0,onlyTables:0,noData:0};
 for(const r of rows){
  const m=r.matches>0,t=r.tables>0;
  totals.withMatches+=Number(m);totals.withTables+=Number(t);
  totals.both+=Number(m&&t);totals.onlyMatches+=Number(m&&!t);
  totals.onlyTables+=Number(!m&&t);totals.noData+=Number(!m&&!t);
 }
 const leagues=rows.map(({country,name,category,tier,matches,tables,seasons,providers,...rest})=>({country,name,category,tier,matches,tables,seasons,providers,status:matches&&tables?'both':matches?'matches_only':tables?'tables_only':'planned_no_data',...assess({country,name,category,tier,matches,tables}),seasonInventory:seasonInventory({matches,...rest}),historicalRanks:rankCoverage({category,tier,...rest}),standingsRecovery:standingsRecovery({category,tier,...rest}),historyCoverage:historyCoverage(rest),detailCoverage:detailCoverage(rest)}));
 const queues={};
 for(const league of leagues)for(const action of league.actions)queues[action]=(queues[action]||0)+1;
 const candidates=aliasCandidates(leagues);
 const standingsRoutes={};for(const l of leagues){for(const t of l.standingsRecovery.tasks)standingsRoutes[t.route]=(standingsRoutes[t.route]||0)+1;if(l.standingsRecovery.unmapped)standingsRoutes.unmapped=(standingsRoutes.unmapped||0)+1;}
 const rankTotals=leagues.reduce((a,l)=>{const x=l.historicalRanks;if(x.eligible){a.eligible+=x.eligible;a.verified+=x.verified;a.missing+=x.missing;}return a;},{eligible:0,verified:0,missing:0});
 rankTotals.coveragePct=rankTotals.eligible?Math.round(10000*rankTotals.verified/rankTotals.eligible)/100:null;
 const idCollisions=leagues.length-new Set(leagues.map(l=>l.directoryId)).size;
 return {standingsRoutes,historicalRankTotals:rankTotals,priorityA:{target:200,scope:'Explicitly classified senior and women divisions; unknown tiers require review',candidates:priorityQueue(leagues)},aliasReview:{candidateGroups:candidates.length,candidateEntries:candidates.reduce((n,g)=>n+g.entries.length,0),idCollisions,candidates},queues,scope:'Existing site directory; aliases may remain; not worldwide league count or 90% completion evidence',
  totals:{...totals,withAnyData:totals.registered-totals.noData},
  input:{matches:matches.length,tables:tables.length},countries,
  leagues};
}
if(require.main===module){
 const root=process.argv[2]||path.join(__dirname,'../dist/sports-detail/football');
 const report=inventory(read(root,'history.json.gz','matches'),read(root,'tables.json.gz','tables'));
 process.stdout.write(JSON.stringify(report,null,2)+'\n');
}
module.exports={inventory,aliasCandidates,priorityQueue,seasonInventory,rankCoverage,standingsRecovery,historyCoverage,detailCoverage};
