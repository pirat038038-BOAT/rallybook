'use strict';
const A=require('../dist/basketball-center.js');
const dateOk=A.dateOk;
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
function coverageCell(eligible,available){
 return {eligible,available,missing:eligible-available,pct:eligible?Math.round(10000*available/eligible)/100:null,additionalTo90:Math.max(0,Math.ceil(.9*eligible)-available)};
}
// Observed players in verified boxscores, not a complete roster.
const BIO=['birthDate','nationality','height','weight','position','photo'];
function playerInventory(records,provider,now){
 if(!['ESPN','API-Basketball'].includes(provider))return null;
 const metrics=A.playerMetricKeys(provider);
 const groups=new Map(),cutoff=shift(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),1);
 for(const r of records){
  if(r.match?.provider!==provider||!dateOk(r.match.date)||!A.final(r.match)||!Number.isFinite(Date.parse(r.match.start))||Date.parse(r.match.start)>now||typeof r.playerId!=='string'||typeof r.name!=='string'||!r.name.trim())continue;
  const season=A.seasonOf(r.match)??'unknown',key=JSON.stringify([season,r.playerId]);
  if(!groups.has(key))groups.set(key,{season,id:r.playerId,records:[]});
  groups.get(key).records.push(r);
 }
 const entries=[...groups.values()].map(g=>{
  const names=new Set(g.records.map(r=>r.name.trim().toLowerCase())),ids=new Set(g.records.map(r=>r.match.id)),review=names.size!==1||ids.size!==g.records.length;
  const played=g.records.filter(r=>r.didNotPlay===false),latest=g.records.slice().sort((a,b)=>Date.parse(b.match.start)-Date.parse(a.match.start))[0];
  const bio=provider==='ESPN'&&!review?A.playerBiography(g.records,g.id,cutoff,now):null;
  const observed=Object.fromEntries(metrics.map(k=>[k,0]));
  let shootingGames=0;
  for(const r of played){
   const shots=A.playerShooting(r.stats);
   if(Object.keys(shots).length===6)shootingGames++;
   const minutes=A.playerMinutes(r.stats,provider);
   for(const field of metrics){
    if(field==='MIN')observed.MIN+=Number(minutes!==null);
    else if(field==='seconds')observed.seconds+=Number(minutes!==null&&r.stats.seconds!=null);
    else if(['FGM','FGA','3PM','3PA','FTM','FTA'].includes(field))observed[field]+=Number(Object.hasOwn(shots,field));
    else if(Number.isSafeInteger(r.stats?.[field])&&r.stats[field]>=0&&r.stats[field]<=10000)observed[field]++;
   }
  }
  return {id:g.id,season:g.season,name:latest.name,identityReview:review,reportedGames:ids.size,appearances:played.length,teams:new Set(g.records.map(r=>r.teamId)).size,latest:latest.match.start,bioFields:provider==='ESPN'?BIO.filter(k=>bio?.fields?.[k]!=null):null,metrics:observed,shootingGames};
 }).sort((a,b)=>a.season.localeCompare(b.season)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
 const n=entries.length,clean=entries.filter(t=>!t.identityReview);
 return {basis:'verified_boxscore_player_season_observations_not_roster_completeness',playerSeasonPairs:n,uniquePlayerIds:new Set(entries.map(t=>t.id)).size,identityReview:n-clean.length,appearance:coverageCell(n,clean.filter(t=>t.appearances>0).length),biography:provider==='ESPN'?Object.fromEntries(BIO.map(k=>[k,coverageCell(n,clean.filter(t=>t.bioFields.includes(k)).length)])):null,completeBiography:provider==='ESPN'?coverageCell(n,clean.filter(t=>t.bioFields.length===BIO.length).length):null,windows:[5,10,15,20,25].map(size=>({size,...coverageCell(n,clean.filter(t=>t.appearances>=size).length)})),metrics:Object.fromEntries(metrics.map(k=>[k,coverageCell(clean.reduce((n,t)=>n+t.appearances,0),clean.reduce((n,t)=>n+t.metrics[k],0))])),entries};
}
// Starting five and continuity are measured against retained final fixtures.
// Missing intermediate lineups break a comparison; do not bridge the gap.
function lineupInventory(finals,records,provider){
 if(!['ESPN','API-Basketball'].includes(provider))return null;
 const byMatch=new Map();
 for(const r of records){if(!byMatch.has(r.match.id))byMatch.set(r.match.id,[]);byMatch.get(r.match.id).push(r);}
 const groups=new Map(),eligible=finals.length;
 let verified=0,benchObserved=0,dnpObserved=0;
 for(const r of finals){
  const ids=[String(r.aId),String(r.bId)],season=A.seasonOf(r)??'unknown';
  const players=byMatch.get(r.id)??[];
  const sides=ids.map(id=>players.filter(p=>p.teamId===id));
  const valid=r.provider===provider&&A.verifiedLineup(players,r);
  if(valid){verified++;if(sides.every(ps=>ps.some(p=>!p.starter&&!p.didNotPlay)))benchObserved++;if(provider==='ESPN'&&sides.some(ps=>ps.some(p=>p.didNotPlay)))dnpObserved++;}
  for(const i of [0,1]){
   const id=ids[i],k=JSON.stringify([season,id]),name=i?r.b:r.a,g=groups.get(k)??{id,season,name,games:[]};
   const ps=valid?sides[i]:null;
   g.games.push({id:r.id,start:r.start,name,starters:ps?ps.filter(p=>p.starter).map(p=>p.playerId).sort():null,bench:ps?ps.filter(p=>!p.starter&&!p.didNotPlay).length:null,dnp:ps&&provider==='ESPN'?ps.filter(p=>p.didNotPlay).length:null});
   groups.set(k,g);
  }
 }
 const teams=[...groups.values()].map(g=>{
  const games=g.games.sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id)),valid=games.filter(x=>x.starters),hist=Array(6).fill(0);
  let comparable=0;
  for(let i=1;i<games.length;i++){const a=games[i-1],b=games[i];if(a.starters&&b.starters&&Date.parse(a.start)<Date.parse(b.start)){comparable++;hist[b.starters.filter(id=>a.starters.includes(id)).length]++;}}
  return {id:g.id,season:g.season,name:games.at(-1).name,eligible:games.length,verified:valid.length,benchObserved:valid.filter(x=>x.bench>0).length,dnpObserved:provider==='ESPN'?valid.filter(x=>x.dnp>0).length:null,adjacentPairs:Math.max(0,games.length-1),comparablePairs:comparable,retainedStarterCounts:hist,distinctFives:new Set(valid.map(x=>JSON.stringify(x.starters))).size,latest:games.at(-1).start};
 }).sort((a,b)=>a.season.localeCompare(b.season)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
 const sum=k=>teams.reduce((n,t)=>n+t[k],0);
 return {basis:'retained_final_lineup_and_adjacent_observed_fixture_coverage',startingFive:coverageCell(eligible,verified),benchBothObserved:coverageCell(eligible,benchObserved),dnpObservedMatches:provider==='ESPN'?dnpObserved:null,continuity:coverageCell(sum('adjacentPairs'),sum('comparablePairs')),teams};
}
// Match-stat coverage is measured against observed final fixtures, not a
// global fixture inventory. Unsupported source routes remain null.
const TEAM_STAT_KEYS=['fg','three','ft','orb','drb','reb','ast','tov','stl','blk','pf'];
function matchStatObservation(r,league,bound=null,events=null,apiPlayers=false){
 const provider=A.sourceScope(league)?.provider,score=A.final(r),periods=A.verifiedPeriods(r);
 const espn=provider==='ESPN',api=provider==='API-Basketball',feed=league.binding?.feed;
 const quarter=espn?feed!=='basketball/mens-college-basketball':periods?!!periods.Q1:null;
 const count=v=>Number.isSafeInteger(v)&&v>=0&&v<=10000;
 const pair=v=>Array.isArray(v)&&v.length===2&&v.every(count)&&v[0]<=v[1];
 const raw=bound?.box?.teams,teams=Array.isArray(raw)&&raw.length===2&&raw.every(t=>t&&typeof t==='object'&&!Array.isArray(t))?raw:null;
 const shotValid=(t,i)=>['fg','three','ft'].every(k=>pair(t[k]))&&t.three[0]<=t.fg[0]&&t.three[1]<=t.fg[1]&&t.three[1]-t.three[0]<=t.fg[1]-t.fg[0]&&2*t.fg[0]+t.three[0]+t.ft[0]===score[i];
 const shots=teams&&score?teams.map(shotValid):[false,false];
 const validField=(t,k,i)=>['fg','three','ft'].includes(k)?shots[i]:k==='reb'?count(t.reb)&&(!count(t.orb)||!count(t.drb)||t.reb===t.orb+t.drb):k==='tov'?count(t.tov)&&['totalTurnovers','turnovers'].includes(t.turnoverBasis):count(t[k]);
 const fields=espn?Object.fromEntries(TEAM_STAT_KEYS.map(k=>[k,!!teams&&teams.every((t,i)=>validField(t,k,i))])):null;
 // Compute evidence availability from raw inputs; never trust an arbitrary
 // stored rating value. Both sides must have a positive possession estimate.
 const ratings=!!teams&&shots.every(Boolean)&&teams.every(t=>count(t.orb)&&count(t.tov)&&['totalTurnovers','turnovers'].includes(t.turnoverBasis)&&100*(t.fg[1]-t.orb+t.tov)+44*t.ft[1]>0);
 const played=bound?.players?.flatMap(t=>t.players).filter(p=>!p.didNotPlay)??[];
 const nativeLeagueId=espn?feed:api?league.binding.leagueId:league.binding?.leagueSlug;
 const ot=A.overtimeEvidence(r,periods);
 return {id:r.id,date:r.date,season:A.seasonOf(r)??'unknown',nativeLeagueId,
  start:r.start,teamIds:[String(r.aId),String(r.bId)],score,a:r.a,b:r.b,period:!!periods,quarterApplicable:quarter,quarters:!!periods?.Q1&&!!periods?.Q2&&!!periods?.Q3&&!!periods?.Q4,halves:!!periods?.H1&&!!periods?.H2,observedOT:!!periods?.OT,otExpected:ot.expected,otIndividualCount:ot.individualCount,otIndividualVerified:ot.individual,teamBox:espn?!!teams:null,playerBox:espn?!!bound?.players:api?apiPlayers:null,shooting:espn?shots.every(Boolean):null,playerShooting:espn?played.length>0&&played.every(p=>Object.keys(A.playerShooting(p.stats)).length===6):null,ratings:espn?ratings:null,events:espn?!!events:null,fields};
}
function matchStatisticsInventory(rows,provider){
 const cell=k=>{const a=rows.filter(r=>typeof r[k]==='boolean');return a.length||!rows.length&&(provider==='ESPN'||provider==='API-Basketball'&&k==='playerBox'||['period','halves'].includes(k))?coverageCell(a.length,a.filter(r=>r[k]).length):null;};
 const quarters=rows.filter(r=>r.quarterApplicable===true);
 const fields=provider==='ESPN'?Object.fromEntries(TEAM_STAT_KEYS.map(k=>[k,coverageCell(rows.length,rows.filter(r=>r.fields?.[k]).length)])):null;
 return {basis:'observed_final_match_statistics_and_explicit_source_scope',finals:rows.length,groups:{period:coverageCell(rows.length,rows.filter(r=>r.period).length),quarters:coverageCell(quarters.length,quarters.filter(r=>r.quarters).length),halves:coverageCell(rows.length,rows.filter(r=>r.halves).length),...Object.fromEntries(['teamBox','playerBox','shooting','playerShooting','ratings','events'].map(k=>[k,cell(k)]))},quarterFormatUnknown:rows.filter(r=>r.quarterApplicable===null).length,halfOnly:rows.filter(r=>r.quarterApplicable===false).length,observedOT:rows.filter(r=>r.observedOT).length,fields,rows};
}
function detailCoverage(finals,league,readBox,now,readApi=()=>null){
 const period=coverageCell(finals.length,finals.filter(r=>A.verifiedPeriods(r)).length);
 period.target=95;
 period.recordsToTarget=period.eligible?Math.max(0,Math.ceil(period.eligible*.95)-period.available):null;
 const provider=A.sourceScope(league)?.provider;
 if(provider==='API-Basketball'){
  let available=0;const records=[],stats=[];
  for(const r of finals){let doc;try{doc=readApi(r)}catch{}const v=A.apiPlayerRecords([r],league,new Map([[r.id,doc]]),now);available+=v.verifiedMatches;records.push(...v.records);stats.push(matchStatObservation(r,league,null,null,v.verifiedMatches===1));}
  return {period,boxscore:null,players:coverageCell(finals.length,available),lineups:coverageCell(finals.length,available),shooting:null,events:null,playerProfileInventory:playerInventory(records,provider,now),lineupInventory:lineupInventory(finals,records,provider),matchStatisticsInventory:matchStatisticsInventory(stats,provider),detailRoute:'optional_api_player_stats_archive_not_entitlement'};
 }
 if(provider!=='ESPN')return {period,boxscore:null,players:null,lineups:null,shooting:null,events:null,matchStatisticsInventory:provider?matchStatisticsInventory(finals.map(r=>matchStatObservation(r,league)),provider):null,detailRoute:'not_implemented_for_provider'};
 let boxscore=0,players=0,shooting=0,events=0;const records=[],stats=[];
 for(const r of finals){
  const d=readBox(r.date);
  const entry=d?.sport==='basketball'&&d.date===r.date?d.matches?.[r.id]:null,bound=A.boundBox(entry,r,league,now);
  const event=bound?A.boundEvents(entry,r,league,now):null;
  stats.push(matchStatObservation(r,league,bound,event));
  if(!bound)continue;
  boxscore++;
  if(bound.players){
   players++;
   records.push(...A.playerRecords([r],league,new Map([[r.date,d]]),now).records);
   const played=bound.players.flatMap(t=>t.players).filter(p=>!p.didNotPlay);
   if(played.length&&played.every(p=>Object.keys(A.playerShooting(p.stats)).length===6))shooting++;
  }
  if(event)events++;
 }
 return {period,boxscore:coverageCell(finals.length,boxscore),players:coverageCell(finals.length,players),lineups:coverageCell(finals.length,players),shooting:coverageCell(finals.length,shooting),events:coverageCell(finals.length,events),playerProfileInventory:playerInventory(records,provider,now),lineupInventory:lineupInventory(finals,records,provider),matchStatisticsInventory:matchStatisticsInventory(stats,provider),detailRoute:'existing_espn_summary_queue'};
}
const DETAIL_GROUPS=['period','boxscore','players','lineups','shooting','events'];
function summarizeCoverage(leagues,measured){
 const valid=(c,n)=>c&&Number.isSafeInteger(c.eligible)&&c.eligible===n&&Number.isSafeInteger(c.available)&&c.available>=0&&c.available<=n&&c.missing===n-c.available;
 const observed=leagues.filter(l=>l.status==='observed_matches'),mapped=leagues.filter(l=>l.provider);
 const completed=observed.reduce((s,l)=>s+l.completed,0);
 const groups=Object.fromEntries(DETAIL_GROUPS.map(k=>{
  let eligible=0,available=0,unsupported=0,unmeasured=0;
  for(const l of observed){
   const n=l.completed,c=l.detailCoverage?.[k];
   if(c===null){unsupported+=n;continue;}
   if(!valid(c,n)){unmeasured+=n;continue;}
   eligible+=c.eligible;available+=c.available;
  }
  const target=k==='period'?95:90;
  const recordsToTarget=eligible?Math.max(0,Math.ceil(eligible*target/100)-available):null;
  const status=!completed?'no_samples':unsupported||unmeasured?'incomplete_scope':
   recordsToTarget===0?'measured_target_met':'below_target';
  return [k,{...coverageCell(eligible,available),target,recordsToTarget,unsupportedCompleted:unsupported,
   unmeasuredCompleted:unmeasured,observedCompleted:completed,
   observedLowerBoundPct:completed?Math.round(10000*available/completed)/100:null,status}];
 }));
 const mapping=coverageCell(leagues.length,mapped.length);
 const observedLeagueShare=coverageCell(leagues.length,observed.length);
 const archive=Object.fromEntries(Object.entries(measured).map(([k,v])=>[k,coverageCell(v.expectedDays,v.validDays)]));
 const byProvider={};
 for(const l of leagues){const key=l.provider||'unmapped',p=byProvider[key]??={leagues:0,observedLeagues:0,matches:0,completed:0,upcoming:0};p.leagues++;if(l.status==='observed_matches'){p.observedLeagues++;p.matches+=l.matches;p.completed+=l.completed;p.upcoming+=l.upcoming;}}
 // Without an independent fixture inventory no worldwide completeness claim is valid.
 return {basis:'retained_observations_with_explicit_unsupported_scope',target:90,mapping,observedLeagueShare,archive,byProvider,groups,worldwideFixtureCoverage:null,overallTargetStatus:'not_verified',blockers:{unmappedLeagues:leagues.length-mapped.length,mappedWithoutObservedMatches:mapped.length-observed.length,missingIndependentFixtureInventory:true,unsupportedOrUnmeasuredGroups:DETAIL_GROUPS.filter(k=>groups[k].unsupportedCompleted||groups[k].unmeasuredCompleted)}};
}
function fixtureRecovery(report,collector,reservation,cooldowns,now=Date.now()){
 const validTime=v=>typeof v==='string'&&Number.isFinite(Date.parse(v))&&Date.parse(v)<=now;
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const codes=new Set(['provider_error_or_invalid_schema','provider_plan_restricted','games_date_cooldown','http_429','free_plan_headers_unconfirmed','invalid_quota_header','provider_error_date','provider_error_timezone','provider_error_parameters','provider_error_multiple_or_unknown','response_not_list','envelope_not_object']);
 const code=v=>codes.has(v)?v:'other_or_unreported';
 const latest=collector?.mode==='approved_supplement'&&validTime(collector.attemptedAt)?collector:null;
 const reserved=reservation?.sport==='basketball'&&validTime(reservation.recordedAt)?reservation:null;
 const holds=[];
 for(const [day,v] of Object.entries(cooldowns&&typeof cooldowns==='object'?cooldowns:{})){
  if(!dateOk(day)||day<today||!validTime(v?.checkedAt)||v.reason!=='provider_error_or_invalid_schema')continue;
  const until=Date.parse(v.checkedAt)+3*3600000;
  if(until>now)holds.push({date:day,checkedAt:v.checkedAt,issue:code(v.issue),reviewAfter:new Date(until).toISOString()});
 }
 holds.sort((a,b)=>a.date.localeCompare(b.date));
 const archive=Object.fromEntries(['canonical','api'].map(k=>{
  const dates=report.archiveDates[k],expected=Array.from({length:8},(_,i)=>shift(today,i)),present=expected.filter(d=>dates.includes(d));
  return [k,{expectedDates:expected,storedDates:present,missingDates:expected.filter(d=>!dates.includes(d)),lastStoredDate:dates.at(-1)??null,scope:'file_presence_not_fixture_completeness'}];
 }));
 const unmapped=report.leagues.filter(l=>!l.provider).map(l=>l.id);
 const noMatches=report.leagues.filter(l=>l.provider&&l.status!=='observed_matches').map(l=>l.id);
 const future=report.leagues.filter(l=>l.provider).map(l=>({id:l.id,provider:l.provider,upcoming:l.upcoming,route:l.recoveryRoute}));
 return {schema:1,basis:'retained_archive_and_allowlisted_collector_diagnostics',checkedAt:new Date(now).toISOString(),today,archive,collector:latest?{attemptedAt:latest.attemptedAt,status:['ok','stopped','league_catalogue_after_games_date_error','league_catalogue_during_games_cooldown'].includes(latest.status)?latest.status:'other',reason:code(latest.reason),issue:code(latest.gamesResponseIssue),targetDate:dateOk(latest.targetDate)?latest.targetDate:null,requests:Number.isInteger(latest.requests)&&latest.requests>=0&&latest.requests<=2?latest.requests:null,remaining:Number.isInteger(latest.remaining)&&latest.remaining>=0&&latest.remaining<=100?latest.remaining:null}:null,reservation:reserved?{recordedAt:reserved.recordedAt,status:['collector_returned','reservation_git_failed','reserved_not_confirmed','expired_before_collection'].includes(reserved.status)?reserved.status:'other'}:null,activeDateHolds:holds,unmapped,noMatches,future,policy:'respect_existing_permissions_quota_and_cooldowns_no_new_provider_requests'};
}
function build(master,archiveDates,read,now=Date.now()){
 const boxes=new Map();const readBox=date=>{if(!boxes.has(date)){try{boxes.set(date,read('boxscore',date))}catch{boxes.set(date,null)}}return boxes.get(date);};
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid league master');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),from=shift(today,-30),to=shift(today,7);
 const manifests=Object.fromEntries(['canonical','api'].map(k=>[k,[...new Set(archiveDates[k].filter(dateOk))].sort()]));
 const rawIdentityCounts=new Map(),assignmentCounts=new Map();
 const measured={},leagues=master.leagues.map(l=>({id:l.id,region:l.region,country:l.country,gender:l.gender,provider:A.sourceScope(l)?.provider??null,mappingStatus:l.status,rows:[],boardDays:0}));
 for(const kind of ['canonical','api']){
  const subset=leagues.filter(l=>l.provider&&(kind==='api'?l.provider==='API-Basketball':l.provider!=='API-Basketball'));
  const candidates=manifests[kind].filter(d=>from<=d&&d<=to);
  let valid=0,failed=0;
  for(const date of candidates){
   try{
    const board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    const matches=subset.map(l=>A.leagueRows(board,master.leagues.find(x=>x.id===l.id),date));
    valid++;
    for(const r of board.matches)if(typeof r?.id==='string'&&r.id){const key=kind+'|'+r.id;rawIdentityCounts.set(key,(rawIdentityCounts.get(key)||0)+1);}
    subset.forEach((l,i)=>{l.boardDays++;l.rows.push(...matches[i]);for(const r of matches[i]){const key=kind+'|'+r.id;assignmentCounts.set(key,(assignmentCounts.get(key)||0)+1);}});
   }catch{failed++}
  }
  measured[kind]={archiveDays:manifests[kind].length,expectedDays:38,availableFiles:candidates.length,validDays:valid,failedDays:failed,missingDays:38-candidates.length,latestArchiveDate:manifests[kind].at(-1)??null};
 }
 const results=leagues.map(({rows,...l})=>{
  const ids=new Map();for(const r of rows)ids.set(r.id,(ids.get(r.id)||0)+1);
  const kind=l.provider==='API-Basketball'?'api':'canonical';
  const clean=rows.filter(r=>ids.get(r.id)===1&&rawIdentityCounts.get(kind+'|'+r.id)===1&&assignmentCounts.get(kind+'|'+r.id)===1);
  const finals=clean.filter(r=>A.final(r)&&Date.parse(r.start)<=now);
  const future=clean.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now);
  return {...l,status:!l.provider?'unmapped':!l.boardDays?'archive_unavailable':clean.length?'observed_matches':'no_matching_rows_in_observed_boards',
   matches:l.provider&&l.boardDays?clean.length:null,completed:l.provider&&l.boardDays?finals.length:null,upcoming:l.provider&&l.boardDays?future.length:null,
   detailCoverage:detailCoverage(finals,master.leagues.find(x=>x.id===l.id),readBox,now,r=>read('apiPlayer',r.date,r.sourceMatchId)),recoveryRoute:!l.provider?'review_source_mapping':!l.boardDays?'restore_or_verify_archive':!clean.length?'verify_source_schedule_or_offseason':l.provider==='ESPN'?'existing_summary_and_daily_recovery':l.provider==='API-Basketball'?'existing_approved_source_only_recovery':'existing_daily_and_standings_recovery',duplicateRowsExcluded:rows.length-clean.length,observedMatchDays:new Set(clean.map(r=>r.date)).size,latestMatchDate:clean.map(r=>r.date).sort().at(-1)??null};
 });
 return {schema:1,sport:'basketball',basis:'retained_native_fixture_observations_not_worldwide_coverage',checkedAt:new Date(now).toISOString(),from,to,archiveDates:manifests,measured,leagues:results,coverage:summarizeCoverage(results,measured),summary:{total:results.length,mapped:results.filter(l=>l.provider).length,catalogueOnly:results.filter(l=>l.mappingStatus==='catalogue_scope_only').length,observedLeagues:results.filter(l=>l.status==='observed_matches').length,unmapped:results.filter(l=>l.status==='unmapped').length}};
}
function selfTest(assert){
 const day='2026-12-06',now=Date.parse('2026-12-07T10:00:00Z'),source='https://api-sports.io/sports/basketball';
 const l={id:'BB0001',gender:'women',status:'catalogue_scope_only',binding:{provider:'API-Basketball',leagueId:'125',sourceCountry:'China',sourceNames:['WCBA Women']}};
 const master={sport:'basketball',leagues:[l,...Array.from({length:118},(_,i)=>({id:'X'+i,gender:'men'}))]};
 const r={id:'api-basketball-123',sourceMatchId:'123',provider:'API-Basketball',source,leagueId:'125',country:'China',competition:'WCBA Women',competitionType:'League',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:day,start:day+'T12:00:00+07:00',score:[80,75],winner:1,status:'completed'};
 const board={sport:'basketball',date:day,provider:'API-Basketball',source,sourceOnly:true,checkedAt:day+'T10:00:00Z',matches:[r]};
 const report=build(master,{canonical:[],api:[day]},()=>board,now);
 for(const size of [1,120,150]){
  const expanded={sport:'basketball',leagues:[l,...Array.from({length:size-1},(_,i)=>({id:'X'+i,gender:'men'}))]};
  const result=build(expanded,{canonical:[],api:[day]},()=>board,now);
  assert.equal(result.summary.total,size);assert.equal(result.summary.mapped,1);assert.equal(result.summary.unmapped,size-1);assert.equal(result.coverage.mapping.eligible,size);assert.equal(result.leagues[0].completed,1);
 }
 for(const leagues of [[],[l,l],[{id:' '}],[null]])assert.throws(()=>build({sport:'basketball',leagues},{canonical:[],api:[]},()=>null,now),/invalid league master/);
 assert.equal(report.summary.observedLeagues,1);assert.equal(report.leagues[0].completed,1);assert.equal(report.leagues[1].matches,null);assert.equal(report.measured.api.missingDays,37);
 const missing=build(master,{canonical:[],api:[]},()=>null,now);assert.equal(missing.leagues[0].status,'archive_unavailable');assert.equal(missing.leagues[0].matches,null);
 const empty=build(master,{canonical:[],api:[day]},()=>({...board,matches:[]}),now);assert.equal(empty.leagues[0].matches,0);assert.equal(empty.leagues[0].status,'no_matching_rows_in_observed_boards');
 const duplicates=build(master,{canonical:[],api:[day]},()=>({...board,matches:[r,r]}),now);assert.equal(duplicates.leagues[0].matches,0);
 const next='2026-12-07';
 const rawDuplicate=build(master,{canonical:[],api:[day,next]},(kind,d)=>d===day?board:{...board,date:next,checkedAt:next+'T09:00:00Z',matches:[{...r,date:next,start:next+'T12:00:00+07:00',competition:'Other league'}]},now);
 assert.equal(rawDuplicate.leagues[0].matches,0);assert.equal(rawDuplicate.leagues[0].duplicateRowsExcluded,1);
 const overlap=build({...master,leagues:[l,{...l,id:'BB9999'},...master.leagues.slice(2)]},{canonical:[],api:[day]},()=>board,now);
 assert.equal(overlap.leagues[0].matches,0);assert.equal(overlap.leagues[1].matches,0);
 const c=summarizeCoverage([
  {provider:'ESPN',status:'observed_matches',matches:10,completed:10,upcoming:0,detailCoverage:{period:coverageCell(10,9),players:coverageCell(10,9)}},
  {provider:'Scores24',status:'observed_matches',matches:10,completed:10,upcoming:0,detailCoverage:{period:coverageCell(10,10),players:null}},
  {provider:null,status:'unmapped'}
 ],{canonical:{expectedDays:38,validDays:37}});
 assert.equal(c.groups.players.pct,90);
 assert.equal(c.groups.players.unsupportedCompleted,10);
 assert.equal(c.groups.players.observedLowerBoundPct,45);
 assert.equal(c.groups.players.status,'incomplete_scope');
 assert.equal(c.groups.period.pct,95);
 assert.equal(c.groups.period.status,'measured_target_met');
 assert.equal(c.groups.period.target,95);
 assert.equal(c.groups.period.recordsToTarget,0);
 assert.equal(c.groups.events.unmeasuredCompleted,20);
 assert.equal(c.mapping.additionalTo90,1);
 assert.equal(c.worldwideFixtureCoverage,null);
 assert.equal(c.overallTargetStatus,'not_verified');
 assert.equal(c.archive.canonical.available,37);
 console.log('PASS basketball league readiness and coverage verification');
}
module.exports={matchStatObservation,matchStatisticsInventory,lineupInventory,playerInventory,build,dateOk,selfTest,coverageCell,detailCoverage,summarizeCoverage,fixtureRecovery};
