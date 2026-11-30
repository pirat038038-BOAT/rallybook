'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {selectFootballMatches:select,footballLeagueDirectory,footballLeagueTargets,footballLeagueCoverage,footballLeagueCoverageHtml,footballDirectoryHtml,footballLeagueOverview,footballLeagueOverviewHtml,footballLeaguePage,footballValidScore,footballVerifiedVenue,footballVenueMetrics,footballVenueHtml,footballGoalBucket,footballGoalEvents,footballGoalTiming,footballGoalTimingHtml,footballVerifiedHalves,footballHalfMetrics,footballHalfGoalChart,footballHalfHtml,footballVerifiedTeamStats,footballTeamStatsModel,footballTeamStatsTrend,footballTeamStatsTrendHtml,footballTeamStatsHtml,footballTeamStatsComparisonHtml,footballPreKickoffRanks,footballRankFormModel,footballRankFormHtml,footballTeamForm,footballTeamFormHtml,footballClubOptions,footballClubProfile,footballClubProfileHtml,footballPlayerProfile,footballPlayerProfileHtml,footballPlayerDirectory,footballPlayerSearch,footballPlayerDirectoryHtml,footballRosterCoverageHtml,footballFormGoalMetrics,footballScoreDistribution,footballScoreDistributionHtml,footballScoreComparisonHtml,footballFormGoalChart,footballFormResultChart,footballFormCumulative,footballFormCumulativeHtml,footballTeamComparison,footballTeamComparisonHtml,footballTeamH2HCsv,footballPlayerMatchHistory,footballPlayerHistoryHtml,footballExplicitPlayerStats,footballPlayerPerformance,footballPlayerPerformanceHtml,footballPlayerSeasonChart,footballPlayerHistoryFilter,footballPlayerHistoryPage,footballPlayerMatchTable,footballMountPlayerHistory,footballPlayerAffiliations,footballPlayerAffiliationsHtml,footballMetadataCoverage,footballMetadataCoverageHtml,footballMarketRecord,footballPlayerMarketHtml,footballTransferRows,footballTransferFilter,footballTransferExportRows,footballTransferCSV,footballTransferTable,footballMarketSeries,footballMarketChart,footballMarketFreshness,footballMarketFreshnessHtml}=require('../dist/football.js');
const rows=[
{id:'a',date:'2026-11-28',start:'2026-11-28T18:00:00+07:00',country:'TH',competition:'League',gender:'men',a:'Alpha',b:'Beta',status:'completed',winner:1,score:[2,1]},
{id:'b',date:'2026-11-28',start:'2026-11-28T12:00:00Z',country:'TH',competition:'League',gender:'women',a:'Beta',b:'Alpha',status:'scheduled'},
{id:'c',date:'2026-11-29',start:null,a:'Unknown',b:'Alpha'},
{id:'d',date:'2026-11-29',start:'2026-11-29T10:00:00Z',country:'TH',competition:'Cup',gender:'men',a:'Gamma',b:'Delta',status:'completed',winner:1,sourceConflicts:true}
];
const ids=f=>select(rows,f).rows.map(r=>r.id);
assert.deepEqual(ids({}),['d','b','a','c']);
assert.deepEqual(ids({team:null}),ids({}));
assert.deepEqual(ids({team:undefined}),ids({}));
assert.deepEqual(ids({team:123}),[]);
assert.deepEqual(ids({order:'asc'}),['a','b','d','c']);
assert.deepEqual(ids({gender:'women'}),['b']);
assert.deepEqual(ids({gender:'unknown'}),['c']);
assert.deepEqual(ids({team:'alpha',side:'a'}),['a']);
assert.deepEqual(ids({team:' ALPHA ',side:'b'}),['b','c']);
assert.deepEqual(ids({from:'2026-11-29'}),['d','c']);
assert.deepEqual(ids({to:'2026-11-28'}),['b','a']);
assert(select(rows,{from:'2026-11-30',to:'2026-11-28'}).invalidRange);
assert(select(rows,{from:'2026-02-30'}).invalidRange);
assert.deepEqual(ids({country:'TH',league:'League',state:'completed'}),['a']);
assert.deepEqual(rows.map(r=>r.id),['a','b','c','d']);
// Directory: real evidence is separate from configured target leagues.
const directory=footballLeagueDirectory([
 {country:'England',competition:'English League Championship',provider:'ESPN',tableKeys:['ESPN|soccer/eng.2|2026']},
 {country:'eng',competition:'Premier League',provider:'Scores24'},
 {country:'Spain',competition:'Premier League',provider:'Test'},
 {country:'Thailand',competition:'Thai League 1',provider:'AiScore',tableKeys:['AiScore|football|thai']},
 {country:'England',competition:'U18 Women League',gender:'women',provider:'Test'},
 {country:'England',competition:'Reserve League',provider:'Test'},
 {country:'England',competition:'<unsafe>',provider:'Test'}
],[
 {key:'ESPN|soccer/eng.2|2026',leagueName:'English League Championship',provider:'ESPN',rows:[{season:'2026-27'}]},
 {key:'ESPN|soccer/eng.1|2026',leagueName:'English Premier League',provider:'ESPN',rows:[{season:'2026-27'}]},
 {key:'AiScore|football|thai',leagueName:'Thai League 1',provider:'AiScore',rows:[]},
 {key:'ESPN|soccer/uefa.champions|2026',leagueName:'UEFA Champions League',provider:'ESPN',rows:[]},
 {key:'unmapped',leagueName:'Unknown League',rows:[]}
]);
const entry=(country,name)=>directory.find(r=>r.country===country&&r.name===name);
assert.equal(entry('England','Championship').tier,2);
assert.equal(entry('England','Championship').matches,1);
assert.equal(entry('England','Championship').tables,1);
assert.deepEqual(entry('England','Championship').seasons,['2026-27']);
assert.equal(entry('England','Premier League').matches,1);
assert.equal(entry('Spain','Premier League').tier,null);
assert.equal(entry('England','National League North').matches,0);
assert.equal(entry('England','National League North').tables,0);
assert.equal(entry('Thailand','Thai League 1').tables,1);
assert(entry('นานาชาติ','UEFA Champions League'));
assert(entry('ไม่ระบุประเทศ','Unknown League'));
assert.equal(entry('England','U18 Women League').category,'womenYouth');
assert.equal(entry('England','Reserve League').category,'reserve');
assert(footballDirectoryHtml(directory,s=>String(s).replace(/</g,'&lt;')).includes('&lt;unsafe>'));
assert(footballDirectoryHtml(directory,String).includes('ยังไม่พบข้อมูลในคลัง / เป้าหมาย'));
assert(footballDirectoryHtml(directory,String).indexOf('Division 1 · Premier League')<footballDirectoryHtml(directory,String).indexOf('Division 2 · Championship'));
const divisions=footballLeagueDirectory([{country:'Spain',competition:'Spanish Segunda División RFEF'},{country:'England',competition:'Premier League',gender:'women'}],[{key:'ESPN|soccer/esp.2|2026',leagueName:'Spanish LALIGA 2',rows:[]},{key:'ESPN|soccer/ger.2|2026',leagueName:'German 2. Bundesliga',rows:[]}]);
assert.equal(divisions.find(r=>r.name==='La Liga 2').tier,2);
assert.equal(divisions.find(r=>r.name==='Segunda RFEF').tier,4);
assert.equal(divisions.find(r=>r.name==='2. Bundesliga').tier,2);
assert.equal(divisions.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='women').matches,1);
assert.equal(divisions.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='senior').matches,0);
// Season views use explicit source keys, never the calendar year of kickoff.
const seasonKey='ESPN|soccer/eng.1|2026';
const seasonTable={key:seasonKey,leagueName:'English Premier League',provider:'ESPN',rows:[{name:'Alpha',season:'2026-27',views:{overall:{points:3},home:{points:3}}}]};
const seasonRows=[
 {...rows[0],country:'England',competition:'Premier League',tableKeys:[seasonKey],aKey:'A',bKey:'B'},
 {...rows[1],country:'England',competition:'Premier League',tableKeys:['ESPN|soccer/eng.1|2025'],aKey:'B',bKey:'A'},
 {...rows[3],country:'England',competition:'Premier League',tableKeys:[seasonKey]},
 {...rows[0],id:'bad-score',country:'England',competition:'Premier League',tableKeys:[seasonKey],score:[null,1]},
 {...rows[0],id:'other-season',country:'England',competition:'Premier League',tableKeys:[],date:'2026-11-29'}
];
const leagueEntry=footballLeagueDirectory(seasonRows,[seasonTable,{key:'Scores24|football|england-premier-league',leagueName:'Premier League',rows:[{name:'Alpha',season:'2026-27'}]}]).find(r=>r.country==='England'&&r.name==='Premier League');
const overview=footballLeagueOverview(leagueEntry,0,'away');
assert(overview.bound);
assert.equal(overview.total,3);
assert.equal(overview.confirmed,2);
assert.equal(overview.scored,1);
assert.equal(overview.goals,3);
assert.equal(overview.unconfirmed,1);
assert.equal(overview.standings[0].values,null);
// The fifth fixture is a women's match; never merge it into the senior league.
const combinedDirectory=footballLeagueDirectory(seasonRows,[seasonTable,{key:'Scores24|football|england-premier-league',leagueName:'Premier League',rows:[{name:'Alpha',season:'2026-27'}]}]);
const seniorEntry=combinedDirectory.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='senior');
const womenEntry=combinedDirectory.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='women');
assert.equal(footballLeagueOverview(seniorEntry).total,4);
assert.equal(footballLeagueOverview(womenEntry).total,1);
assert.equal(footballLeagueOverview(womenEntry).matches[0].id,'b');
assert(!footballLeagueOverview(seniorEntry).matches.some(r=>r.id==='b'));
assert.equal(seniorEntry.matches+womenEntry.matches,seasonRows.length);
assert.equal(footballLeagueOverview(leagueEntry,1).total,0);
assert(!footballLeagueOverview(leagueEntry,1).bound);
assert(footballLeagueOverviewHtml(leagueEntry,overview,String).includes('3.00'));
assert(footballLeagueOverviewHtml(leagueEntry,footballLeagueOverview(leagueEntry,1),String).includes('ไม่จับคู่แมตช์ย้อนหลังโดยการคาดเดา'));
assert.equal(footballLeagueOverview(null).total,0);
// Pagination includes all rows, clamps invalid page requests and never fabricates matches.
const largeRows=Array.from({length:126},(_,i)=>({...rows[0],id:'page-'+i,a:'Team '+i}));
const largeEntry={country:'Test',name:'Large league',matchRows:largeRows,tableSnapshots:[]};
const large=footballLeagueOverview(largeEntry);
const chunks=Array.from({length:6},(_,i)=>footballLeaguePage(large.matches,i,25).rows).flat();
assert.deepEqual(chunks,large.matches);
assert.equal(footballLeaguePage(large.matches,99,25).rows.length,1);
assert.equal(footballLeaguePage(large.matches,-1,25).index,0);
assert.equal(footballLeaguePage([],9,25).pages,1);
assert.equal(footballLeaguePage(large.matches,0,99).limit,100);
assert(footballLeagueOverviewHtml(largeEntry,large,String,5,25).includes('หน้า 6 / 6'));
assert(footballLeagueOverviewHtml(largeEntry,large,String,5,25).includes('126–126'));
for(const score of [[-1,0],[0.5,1],['bad',0],[true,0],[null,0],['',0],[1,2,3]]){
 const bad={...rows[0],score};
 assert(!footballValidScore(bad));
 const model=footballLeagueOverview({...largeEntry,matchRows:[bad]});
 assert.equal(model.scored,0);
 assert(footballLeagueOverviewHtml(largeEntry,model,String).includes('ยังไม่ยืนยัน'));
}
assert(footballValidScore({score:['0',2]}));
// Team form must use source-backed identity, orientation and verified kickoff/result.
const formRows=Array.from({length:30},(_,i)=>({id:'f'+i,date:'2026-10-'+String(i+1).padStart(2,'0'),start:'2026-10-'+String(i+1).padStart(2,'0')+'T12:00:00Z',a:'Alpha',b:'Beta',aKey:'A',bKey:'B',status:'completed',winner:1,score:[2,0]}));
formRows[29]={...formRows[29],a:'Beta',b:'Alpha',aKey:'B',bKey:'A',winner:2,score:[1,3]};
formRows[28]={...formRows[28],winner:'draw',score:[1,1]};
formRows[27]={...formRows[27],winner:2,score:[0,2]};
formRows[26]={...formRows[26],score:[null,2]};
formRows[25]={...formRows[25],sourceConflicts:true};
formRows[24]={...formRows[24],start:'2026-10-25T12:00:00'};
formRows[23]={...formRows[23],bKey:'provider|0'};
formRows[22]={...formRows[22],status:'scheduled'};
formRows[21]={...formRows[21],aKey:'OTHER'};
const form=footballTeamForm(formRows,'A',5);
assert.equal(form.available,25);
assert.equal(form.rows.length,5);
assert.deepEqual([form.w,form.d,form.l,form.scored,form.gf,form.ga],[3,1,1,4,6,4]);
assert.deepEqual(form.rows[0].score,[3,1]);
assert.equal(form.rows[0].side,'B');
assert.equal(footballTeamForm(formRows,'A',25,'b').rows.length,1);
assert.equal(footballTeamForm(formRows,'A',25,'a').rows.length,24);
for(const n of [5,10,15,20,25])assert.equal(footballTeamForm(formRows,'A',n).rows.length,n);
assert.equal(footballTeamForm(formRows,'provider|0').rows.length,0);
assert.equal(footballTeamForm(formRows,'A',5,'home').rows.length,0);
assert(footballTeamFormHtml(footballTeamForm(formRows,'A',25,'b'),String).includes('ข้อมูลยังไม่ครบ'));
assert(footballTeamFormHtml(form,String).includes('60.00%'));
const goals=footballFormGoalMetrics(form);
assert.deepEqual([goals.scored,goals.missing,goals.avgFor,goals.avgAgainst,goals.cleanSheets,goals.failedToScore,goals.goalDifference],[4,1,1.5,1,1,1,2]);
assert.equal(goals.points[0].date,'2026-10-21');
assert.equal(goals.points.at(-1).date,'2026-10-30');
assert.equal(goals.points[1].score,null);
assert(footballFormGoalChart(form,String).includes('ไม่มีสกอร์ 1 นัด'));
assert(footballFormGoalChart(form,String).includes('ประตูได้เฉลี่ย 1.50'));
assert(footballFormGoalChart({rows:[{score:null}]},String).includes('ยังไม่มีสกอร์'));
assert.equal(footballFormGoalMetrics({rows:[]}).avgFor,null);
assert(footballTeamFormHtml(form,String).includes('<svg'));
// Club profile: direct scoped ESPN identity; no name matching or historical roster inference.
const clubKey='ESPN|football|men||123',otherKey='ESPN|football|women||123',clubTable={key:'ESPN|soccer/eng.1|2026',provider:'ESPN',leagueName:'Premier League',rows:[{teamKey:clubKey,teamId:'123',name:'Alpha',season:'2026-27',rank:2,points:12},{teamKey:'ESPN|football|men||456',teamId:'456',name:'Other Alpha',season:'2026-27'}]};
const clubEntry={tableSnapshots:[clubTable]},clubModel={teams:[],snapshot:clubTable};
const roster={feed:'soccer/eng.1',teamId:'123',checkedAt:'2026-11-29T00:00:00Z',players:[{id:'1',displayName:'Test Player'}]};
assert.equal(footballClubOptions(clubEntry,clubModel).length,2);
const club=footballClubProfile(clubEntry,clubModel,clubKey,{teams:{'soccer/eng.1|123':roster}});
assert.equal(club.roster.players[0].displayName,'Test Player');
assert.equal(club.memberships[0].rank,2);
const ambiguousTable={...clubTable,rows:[...clubTable.rows,{teamKey:otherKey,teamId:'123',name:'Alpha Women'}]};
assert.equal(footballClubProfile({tableSnapshots:[ambiguousTable]},{teams:[],snapshot:ambiguousTable},clubKey,{teams:{'soccer/eng.1|123':roster}}).roster,null);
assert(footballClubProfileHtml(club,String).includes('ไม่ใช่รายชื่อย้อนหลัง'));
assert.equal(footballClubProfile(clubEntry,clubModel,'unknown',{}),null);
assert.equal(footballClubProfile(clubEntry,clubModel,clubKey,{teams:{'soccer/eng.2|123':roster}}).roster,null);
assert.equal(footballClubProfile(clubEntry,clubModel,clubKey,{teams:{'soccer/eng.1|123':{...roster,teamId:'456'}}}).roster,null);
assert(footballClubProfileHtml(footballClubProfile(clubEntry,clubModel,clubKey,{unavailable:true}),String).includes('โหลดคลังรายชื่อผู้เล่นไม่สำเร็จ'));
// Player records must be unique within the selected verified squad.
const player=footballPlayerProfile(club,'1');
assert.equal(player.name,'Test Player');
assert.equal(player.club,'Alpha');
assert.equal(player.checkedAt,roster.checkedAt);
assert(footballPlayerProfileHtml(player,String).includes('ยังไม่มีข้อมูลรายบุคคล'));
assert(footballPlayerProfileHtml(player,String).includes('ไม่มีข้อมูล'));
assert(footballClubProfileHtml(club,String).includes('data-player-id="1"'));
assert.equal(footballPlayerProfile(club,'2'),null);
assert.equal(footballPlayerProfile(club,'0'),null);
assert.equal(footballPlayerProfile(club,'x'),null);
assert.equal(footballPlayerProfile(null,'1'),null);
assert.equal(footballPlayerProfile({...club,roster:{...roster,players:[...roster.players,...roster.players]}},'1'),null);
assert.equal(footballPlayerProfile({...club,roster:{...roster,players:[{id:'1',displayName:''}]}},'1'),null);
assert(footballPlayerProfileHtml(null,String).includes('คลิกชื่อ'));
// Global search keeps each verified roster context separate.
const rosterCache={teams:{'soccer/eng.1|123':{...roster,name:'Alpha',players:[{id:'1',displayName:'Test Player',position:'Forward',nationality:'Thai'},{id:'2',displayName:'Same Name'},{id:'3',displayName:'Same Name'}]}}};
const players=footballPlayerDirectory([clubTable],rosterCache);
assert.equal(players.length,3);
assert.equal(footballPlayerSearch(players,' same name ').length,2);
assert.equal(footballPlayerSearch(players,'thai','soccer/eng.1','Forward').length,1);
assert.equal(footballPlayerSearch(players,'','soccer/eng.2').length,0);
assert.equal(footballPlayerDirectory([ambiguousTable],rosterCache).length,0);
assert.equal(footballPlayerDirectory([],rosterCache).length,0);
assert.equal(footballPlayerDirectory([clubTable],{teams:{'soccer/eng.1|123':{...roster,players:[...roster.players,...roster.players]}}}).length,0);
assert(footballPlayerDirectoryHtml(players,String).includes('data-directory-index="0"'));
assert(footballPlayerDirectoryHtml(Array(51).fill(players[0]),String,1).includes('data-directory-index="50"'));
assert(footballRosterCoverageHtml({coverage:{eligibleTeams:10,verifiedTeams:8,missingTeams:2,excludedAmbiguous:1,attempted:4,succeeded:3,failed:1,lastAttemptAt:'time'}},String).includes('80.00%'));
assert(footballRosterCoverageHtml({coverage:{eligibleTeams:0}},String).includes('ยังไม่มีรายงาน'));
// Explicit club/feed/season identity, not inferred appearances.
const matchForPlayer=(id,starter,extra={})=>{const start='2026-11-29T12:00:00Z';return {id:'espn-football-'+id,date:'2026-11-29',start,provider:'ESPN',aId:'123',bId:'456',aKey:clubKey,bKey:'ESPN|football|men||456',a:'Alpha',b:'Opponent',status:'completed',winner:1,tableKeys:['ESPN|soccer/eng.1|2026'],matchMetadata:{provider:'ESPN',eventId:String(id),start,teamIds:['123','456'],homeAwayVerified:true,lineups:[{teamId:'123',players:[{id:'1',name:'Test Player',starter}]}]},...extra}};
const mh=footballPlayerMatchHistory(player,[matchForPlayer(1,true),matchForPlayer(2,false),matchForPlayer(3,null),matchForPlayer(4,true,{sourceConflicts:true}),matchForPlayer(5,true,{tableKeys:['ESPN|soccer/eng.2|2026']}),matchForPlayer(6,true,{status:'scheduled'}),matchForPlayer(7,true,{matchMetadata:null}),matchForPlayer(1,true)]);
assert.equal(mh.rows.length,3);
assert.deepEqual([mh.starts,mh.bench,mh.unknown,mh.eligibleMatches,mh.lineupMatches],[1,1,1,4,3]);
assert.equal(mh.seasons[0].season,'2026');
assert(footballPlayerHistoryHtml(mh,String).includes('ไม่ยืนยันลงสนาม'));
assert(footballPlayerProfileHtml(player,String,mh).includes('ตัวจริงตามต้นทาง 1'));
assert.equal(footballPlayerMatchHistory({...player,clubKey:otherKey},[matchForPlayer(1,true)]).rows.length,0);
// Explicit per-match stats retain real zero, missing values and coverage counts.
const statsA=matchForPlayer(8,true),statsB=matchForPlayer(9,false),statsC=matchForPlayer(10,null);
statsA.matchMetadata.lineups[0].players[0].matchStats={played:true,minutesPlayed:90,goals:0,assists:1,yellowCards:1};
statsB.matchMetadata.lineups[0].players[0].matchStats={played:false,minutesPlayed:0,goals:0};
const perfHist=footballPlayerMatchHistory(player,[statsA,statsB,statsC]);
const perf=footballPlayerPerformance(perfHist.rows);
assert.deepEqual(perf.appearances,{known:2,total:1});
assert.deepEqual(perf.metrics.minutesPlayed,{known:2,total:90});
assert.deepEqual(perf.metrics.goals,{known:2,total:0});
assert.deepEqual(perf.metrics.assists,{known:1,total:1});
assert.deepEqual(perf.metrics.redCards,{known:0,total:null});
assert.deepEqual(footballExplicitPlayerStats({matchStats:{played:false,minutesPlayed:30,goals:1}}),{});
assert.deepEqual(footballExplicitPlayerStats({matchStats:{goals:'3',assists:-1,redCards:true}}),{});
assert(footballPlayerPerformanceHtml(perfHist.rows,String).includes('0 <small>(2 นัด)</small>'));
assert(footballPlayerProfileHtml(player,String,perfHist).includes('สถิติรายบุคคลตามหลักฐานต้นทาง'));
const seasonChart=footballPlayerSeasonChart(perfHist.rows,String);
assert(seasonChart.includes('<svg')&&seasonChart.includes('2/3')&&seasonChart.includes('1/3'));
assert(footballPlayerSeasonChart(mh.rows,String).includes('ยังไม่มีข้อมูลประตู'));
assert.equal(footballPlayerHistoryFilter(perfHist.rows,{role:'starter',season:'2026',query:' opponent '}).length,1);
assert.equal(footballPlayerHistoryFilter(perfHist.rows,{season:'2025'}).length,0);
assert.equal(footballPlayerHistoryPage(Array(51).fill(perfHist.rows[0]),2).rows.length,1);
assert.equal(footballPlayerHistoryPage([],99).index,0);
assert(footballPlayerMatchTable(perfHist.rows,String).includes('<td>0</td>'));
const controls=Object.fromEntries(['query','season','role','prev','next','results'].map(k=>[k,{value:'',innerHTML:''}]));
footballMountPlayerHistory({querySelector:q=>controls[q.slice(21,-1)]},{rows:perfHist.rows},String);
assert(controls.results.innerHTML.includes('พบ 3 นัด'));
controls.role.value='bench';controls.role.onchange();
assert(controls.results.innerHTML.includes('พบ 1 นัด'));
assert(controls.prev.disabled&&controls.next.disabled);
const aff=footballPlayerAffiliations(player,[player,{...player,club:'Other club',clubKey:'ESPN|football|men||456'},{...player,club:'Wrong gender',clubKey:'ESPN|football|women||456'},{...player,id:'2'}],[statsA,statsB,statsC]);
assert.equal(aff.length,2);
assert.equal(aff.find(r=>r.clubKey===player.clubKey).listed,3);
assert.equal(aff.find(r=>r.club==='Other club').listed,0);
assert(footballPlayerAffiliationsHtml(aff,String).includes('ไม่ใช่ประวัติการย้ายทีม'));
const mc=footballMetadataCoverage([statsA,statsB,statsC,matchForPlayer(11,true,{matchMetadata:null}),matchForPlayer(12,true,{status:'scheduled'}),matchForPlayer(13,true,{provider:'Other'})]);
assert.deepEqual(mc,{completed:5,espn:4,metadata:3,venue:0,events:0,lineup:3,bothLineups:0,playerStats:2});
assert(footballMetadataCoverageHtml(mc,String).includes('75.00%'));
assert(footballMetadataCoverageHtml(footballMetadataCoverage([]),String).includes('—'));
const marketDoc={schema:1,players:{'ESPN|football|men||1':{currentClub:{name:'<Club>',asOf:'2026-11-29',provider:'Test'},marketValues:[{date:'2026-11-01',amount:50000000,currency:'EUR'}],transfers:[{date:'2026-07-01',from:{name:'A'},to:{name:'B'},fee:{kind:'fee',raw:'€45M',amount:45000000,currency:'EUR'}}]}}};
const marketRecord=footballMarketRecord(player,marketDoc);
assert(marketRecord);
assert.equal(footballMarketRecord({...player,id:'999'},marketDoc),null);
assert.equal(footballMarketRecord({...player,clubKey:'ESPN|football|women||123'},marketDoc),null);
const marketHtml=footballPlayerMarketHtml(marketRecord,String);
assert(marketHtml.includes('50,000,000 EUR')&&marketHtml.includes('45,000,000 EUR')&&marketHtml.includes('2026-07-01'));
assert(footballPlayerMarketHtml(null,String).includes('ยังไม่มีรายการซื้อขาย'));
assert(footballPlayerProfileHtml(player,String,perfHist,[],marketRecord).includes('มูลค่าตลาดนักฟุตบอล'));
const transferFixture={schema:1,players:{'ESPN|football|men||1':{transfers:[{date:'2026-07-01',from:{id:'1',name:'A'},to:{id:'2',name:'B'},fee:{kind:'fee',amount:45000000,currency:'EUR',raw:'€45M'},provider:'API-Football',source:'https://example.test',checkedAt:'2026-11-29T00:00:00Z'},{date:'2025-07-01',from:{id:'2',name:'B'},to:{id:'3',name:'C'},fee:{kind:'loan',amount:null,raw:'Loan'},provider:'API-Football',source:'https://example.test',checkedAt:'2026-11-29T00:00:00Z'}]}}};
const transferRows=footballTransferRows(transferFixture,[player]);
assert.equal(transferRows.length,2);
assert.equal(transferRows[0].name,player.name);
assert.equal(footballTransferFilter(transferRows,{currency:'EUR',min:'10000000',max:'50000000',club:'B',query:player.name}).rows.length,1);
assert(footballTransferFilter(transferRows,{min:'0'}).invalid);
assert(footballTransferFilter(transferRows,{from:'2026-01-01',to:'2025-01-01'}).invalid);
assert.equal(footballTransferFilter(transferRows,{kind:'loan'}).rows[0].amount,null);
assert.equal(footballTransferExportRows(transferRows).length,3);
assert(footballTransferCSV([{...transferRows[0],name:'=1+1'}]).includes("'=1+1"));
assert(footballTransferTable(transferRows,String).html.includes('45000000'));
assert.equal(footballTransferTable(Array(51).fill(transferRows[0]),String,1).index,1);
assert.equal(footballTransferRows(null,[]).length,0);
const valuations=[{date:'2025-01-01',amount:10,currency:'EUR'},{date:'2026-01-01',amount:15,currency:'EUR'},{date:'2026-01-01',amount:15,currency:'EUR'},{date:'2026-02-01',amount:20,currency:'GBP'},{date:'2026-02-30',amount:999,currency:'EUR'}];
const marketSeries=footballMarketSeries(valuations);
assert.equal(marketSeries.length,2);
assert.deepEqual([marketSeries[0].points.length,marketSeries[0].change,marketSeries[0].percent],[2,5,50]);
assert.equal(marketSeries[1].change,null);
const conflictSeries=footballMarketSeries([...valuations,{date:'2026-01-01',amount:99,currency:'EUR'}]);
assert.equal(conflictSeries[0].latest.amount,null);
assert.equal(conflictSeries[0].change,null);
assert.equal(conflictSeries[0].conflicts,1);
assert(footballMarketChart(valuations,String).includes('<svg'));
assert(footballMarketChart(valuations,String).includes('+50.00%'));
assert(footballMarketChart([],String).includes('ยังไม่มีข้อมูล'));
assert.equal(footballMarketSeries([{date:'2025-01-01',amount:0,currency:'EUR'},{date:'2026-01-01',amount:10,currency:'EUR'}])[0].percent,null);
const asOf=Date.parse('2026-11-29T00:00:00Z');
const fresh=footballMarketFreshness({currentClub:{checkedAt:'2026-11-28T00:00:00Z'},transfers:[{checkedAt:'2026-11-20T00:00:00Z'}],marketValues:[{checkedAt:'2026-11-30T00:00:00Z'}]},asOf);
assert.deepEqual([fresh.club.status,fresh.transfers.status,fresh.values.status],['recent','stale','unknown']);
assert(footballMarketFreshnessHtml(null,String,asOf).includes('ยังไม่ทราบเวลาตรวจ'));
const zlib=require('node:zlib');
const load=p=>JSON.parse(zlib.gunzipSync(fs.readFileSync(p)));
const realHistory=load('dist/sports-detail/football/history.json.gz'),realTables=load('dist/sports-detail/football/tables.json.gz');
const realDir=footballLeagueDirectory(realHistory.matches,realTables.tables);
const realCoverage=footballMetadataCoverage(realHistory.matches);console.log('Actual checked-out football metadata coverage: '+JSON.stringify(realCoverage));assert(realCoverage.playerStats<=realCoverage.lineup&&realCoverage.bothLineups<=realCoverage.lineup&&realCoverage.lineup<=realCoverage.metadata&&realCoverage.metadata<=realCoverage.espn&&realCoverage.espn<=realCoverage.completed);
assert.equal(realDir.reduce((n,r)=>n+r.matches,0),realHistory.matches.filter(r=>r.competition).length);
assert.equal(realDir.reduce((n,r)=>n+r.tables,0),realTables.tables.filter(t=>t.leagueName).length);
assert(realDir.some(r=>r.country==='England'&&r.tier===1&&r.tables>0));
let boundCount=0;for(const e of realDir){for(let i=0;i<e.tableSnapshots.length;i++){const m=footballLeagueOverview(e,i);if(m.bound){boundCount++;assert(m.matches.every(r=>(r.tableKeys||[]).includes(m.snapshot.key)));}else assert.equal(m.total,0);}}
console.log('League directory real data: '+realHistory.matches.length+' archive matches, '+realTables.tables.length+' standings snapshots, '+boundCount+' season-keyed snapshots; all counted without dropping named entries');
async function run(failed){
 const elements=new Map();
 const el=id=>{if(!elements.has(id))elements.set(id,{value:'',innerHTML:'',textContent:''});return elements.get(id)};
 const doc={getElementById:el,createElement:()=>({}),querySelector:()=>({after(){}})};
 const data={'sports-detail/football/history.json.gz':{matches:rows},'sports-detail/football/tables.json.gz':{tables:[{leagueName:'Test',provider:'Source',source:'https://example.test',rows:[{name:'Alpha',views:{overall:{rank:1}}}]}]},'football-rosters.json.gz':{teams:{one:{name:'Alpha',players:[]}}}};
 const context={document:doc,URLSearchParams,URL,Blob,setTimeout,RallybookHubCore:{get:async p=>{if(p===failed)throw Error('test unavailable');return data[p]}}};
 await vm.runInNewContext(fs.readFileSync('dist/football.js','utf8'),context);
 return el;
}
(async()=>{
 const el=await run('sports-detail/football/tables.json.gz');
 assert(el('standing').textContent.includes('โหลดตารางคะแนนไม่สำเร็จ'));
 assert(el('summary').textContent.includes('ผลจบที่ยืนยันได้ 1'));
 assert(el('summary').textContent.includes('ผลจบที่ยังไม่ยืนยัน 1'));
 el('football-from').value='2026-11-30';el('football-to').value='2026-11-28';el('football-to').oninput();assert.equal(el('summary').textContent,'ช่วงวันที่ไม่ถูกต้อง');
 el('football-reset').onclick();assert.equal(el('football-from').value,'');assert(el('summary').textContent.includes('4 แมตช์'));
 assert(el('league-form-body').innerHTML.includes('เลือกทีม'));
 assert(el('league-club-body').innerHTML.includes('เลือกทีม'));
 assert(el('league-player-body').innerHTML.includes('คลิกชื่อ'));
 assert(el('player-directory-body').innerHTML.includes('ข้อมูลต้นทางบางส่วนโหลดไม่สำเร็จ'));
 assert(el('player-directory-next').disabled);assert(el('transfer-csv').disabled&&el('transfer-xlsx').disabled);assert(el('transfer-body').innerHTML.includes('ยังโหลดฐานข้อมูลซื้อขายไม่ได้'));
 assert(el('league-center-prev').disabled);
 assert(el('league-center-next').disabled);
 el('league-center-size').value='25';el('league-center-size').onchange();
 assert(el('league-center-next').disabled);
 const noHistory=await run('sports-detail/football/history.json.gz');
 assert(noHistory('coverage').textContent.includes('คลังแมตช์โหลดไม่สำเร็จ'));
 assert(noHistory('standing').innerHTML.includes('Alpha'));
 const noRoster=await run('football-rosters.json.gz');assert(noRoster('squad').textContent.includes('โหลดรายชื่อผู้เล่นไม่สำเร็จ'));
 console.log('PASS: football combined filters, Bangkok date range, timezone ordering, unknown gender, A/B search, disputed results and independent panel failures');
})().catch(e=>{console.error(e);process.exitCode=1});

const {footballPlayerMonthlyModel,footballPlayerMonthlyHtml}=require('../dist/football.js');
const monthlyRows=[
 {date:'2026-01-03',stats:{goals:0,minutesPlayed:0,played:false}},
 {date:'2026-01-10',stats:{goals:2,assists:1,minutesPlayed:90,played:true}},
 {date:'2026-03-01',stats:{}},
 {date:'2026-02-30',stats:{goals:99}},
 {date:'bad',stats:{played:true}}
];
const monthlyPlayer=footballPlayerMonthlyModel(monthlyRows);
assert.equal(monthlyPlayer.undated,2);
assert.deepEqual(monthlyPlayer.months.map(r=>r.month),['2026-01','2026-03']);
assert.deepEqual(monthlyPlayer.months[0].metrics.goals,{known:2,total:2});
assert.deepEqual(monthlyPlayer.months[0].appearances,{known:2,total:1});
assert.deepEqual(monthlyPlayer.months[1].metrics.goals,{known:0,total:null});
const playerChart=footballPlayerMonthlyHtml(monthlyRows,String);
assert(playerChart.includes('aria-label="ประตู รายเดือน"')&&playerChart.includes('2/2')&&playerChart.includes('0/1')&&playerChart.includes('—'));
assert(!playerChart.includes('2026-02'));
assert(footballPlayerMonthlyHtml([{date:'2026-01-01',stats:{goals:0}}],String).includes('>0</text>'));
assert(footballPlayerMonthlyHtml([],String).includes('ไม่มีข้อมูลวันที่'));
assert(controls.results.innerHTML.includes('Monitoring สถิตินักฟุตบอลรายเดือน')&&controls.results.innerHTML.includes('1 นัดที่พบชื่อ'));
controls.role.value='';controls.role.onchange();
assert(controls.results.innerHTML.includes('3 นัดที่พบชื่อ'));
console.log('PASS: filtered football player monthly charts, explicit counts, missing vs zero, valid dates and live filter wiring');

const {footballPlayerPer90,footballPlayerRecentRows,footballPlayerRecentHtml}=require('../dist/football.js');
const per90Rows=[
 {id:'a',date:'2026-01-01',start:'2026-01-01T12:00:00Z',opponent:'<A>',stats:{played:true,minutesPlayed:30,goals:1,assists:0}},
 {id:'b',date:'2026-01-02',start:'2026-01-02T12:00:00Z',stats:{minutesPlayed:90,goals:0}},
 {id:'c',date:'2026-01-03',start:'2026-01-03T12:00:00Z',stats:{minutesPlayed:60,assists:2}},
 {id:'d',date:'2026-01-04',start:'2026-01-04T12:00:00Z',stats:{minutesPlayed:0,goals:5}},
 {id:'e',date:'2026-01-05',start:'2026-01-05T12:00:00Z',stats:{played:false,minutesPlayed:90,goals:3}},
 {id:'f',date:'2026-01-06',start:'2026-01-06T12:00:00',stats:{goals:7}}
];
const p90=footballPlayerPer90(per90Rows);
assert.deepEqual(p90.metrics.goals,{known:2,minutes:120,events:1,rate:0.75});
assert.deepEqual(p90.metrics.assists,{known:2,minutes:90,events:2,rate:2});
assert.deepEqual(p90.metrics.redCards,{known:0,minutes:0,events:0,rate:null});
assert.equal(footballPlayerPer90([per90Rows[1]]).metrics.goals.rate,0);
assert.deepEqual(footballPlayerRecentRows(per90Rows).map(r=>r.id),['e','d','c','b','a']);
const recentPlayer=footballPlayerRecentHtml(per90Rows,escapeHtmlForPlayerTest);
function escapeHtmlForPlayerTest(v){return String(v??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
assert(recentPlayer.includes('0.75')&&recentPlayer.includes('2.00')&&recentPlayer.includes('120 นาที')&&recentPlayer.includes('ไม่รวม 1 นัด'));
assert(recentPlayer.includes('&lt;A&gt;')&&recentPlayer.includes('aria-label="ประตู รายแมตช์"'));
assert(footballPlayerRecentHtml([],String).includes('ไม่พบแมตช์'));
assert(controls.results.innerHTML.includes('ผลงานรายนัดและสถิติต่อ 90 นาที'));
controls.role.value='bench';controls.role.onchange();
assert(controls.results.innerHTML.includes('ผลงานรายนัดและสถิติต่อ 90 นาที'));
assert(controls.results.innerHTML.includes('1 นัดที่พบชื่อ'));
controls.role.value='';controls.role.onchange();
console.log('PASS: player per-90 paired denominators, weighted rates, zero and missing, timezone ordering, escaped chart labels and filter integration');

const {footballPlayerCalendarModel,footballPlayerCalendarHtml,footballPlayerAllCalendarHtml}=require('../dist/football.js');
const calendarPlayer=[
 {date:'2025-12-28',stats:{goals:0,played:true,minutesPlayed:90}},
 {date:'2025-12-29',stats:{goals:2,played:true,minutesPlayed:90}},
 {date:'2026-01-04',stats:{goals:1,minutesPlayed:30}},
 {date:'2026-01-05',stats:{}},
 {date:'2026-12-31',stats:{assists:1}},
 {date:'2027-01-01',stats:{assists:0}},
 {date:'2026-02-30',stats:{goals:99}}
];
const playerWeeks=footballPlayerCalendarModel(calendarPlayer,'week');
assert.deepEqual(playerWeeks.periods.map(r=>[r.key,r.matches]),[['2025-W52',1],['2026-W01',2],['2026-W02',1],['2026-W53',2]]);
assert.equal(playerWeeks.undated,1);
assert.equal(playerWeeks.periods[1].metrics.goals.total,3);
assert.equal(playerWeeks.periods[1].per90.metrics.goals.rate,2.25);
assert.equal(playerWeeks.periods[2].metrics.goals.total,null);
assert.deepEqual(footballPlayerCalendarModel(calendarPlayer,'year').periods.map(r=>[r.key,r.matches]),[['2025',2],['2026',3],['2027',1]]);
assert.equal(footballPlayerCalendarModel(calendarPlayer,'day').periods.length,6);
assert.equal(footballPlayerCalendarModel(calendarPlayer,'invalid').scope,'month');
const playerWeekHtml=footballPlayerCalendarHtml(calendarPlayer,String,'week');
assert(playerWeekHtml.includes('2026-W53')&&playerWeekHtml.includes('aria-label="ประตู รายสัปดาห์"')&&playerWeekHtml.includes('0/1')&&playerWeekHtml.includes('—'));
const playerAllCalendar=footballPlayerAllCalendarHtml(calendarPlayer,String);
for(const period of ['วัน','สัปดาห์','เดือน','ปี'])assert(playerAllCalendar.includes('Monitoring สถิตินักฟุตบอลราย'+period));
assert(controls.results.innerHTML.includes('Monitoring สถิตินักฟุตบอลรายสัปดาห์'));
controls.role.value='bench';controls.role.onchange();
assert(controls.results.innerHTML.includes('Monitoring สถิตินักฟุตบอลรายปี')&&controls.results.innerHTML.includes('1 นัดที่พบชื่อ'));
controls.role.value='';controls.role.onchange();
console.log('PASS: player calendar periods, ISO week-year boundaries, missing dates, per-90 samples and shared filters');

const {footballPlayerCalendarPer90Html}=require('../dist/football.js');
const weekRates=footballPlayerCalendarPer90Html(playerWeeks,String);
assert(weekRates.includes('aria-label="ประตู / 90 นาที รายสัปดาห์"'));
assert(weekRates.includes('2.25')&&weekRates.includes('120 นาที')&&weekRates.includes('2/2')&&weekRates.includes('0.00'));
assert(weekRates.includes('2026-W53')&&weekRates.includes('—'));
assert(weekRates.includes('3 เหตุการณ์')&&weekRates.includes('ตารางต่อ 90 นาทีทุกช่วง'));
assert(footballPlayerCalendarPer90Html(footballPlayerCalendarModel([], 'day'),String).includes('ไม่มีข้อมูลช่วงเวลา'));
for(const [scope,label] of [['day','วัน'],['week','สัปดาห์'],['month','เดือน'],['year','ปี']]){
 assert(footballPlayerCalendarHtml(calendarPlayer,String,scope).includes('ประสิทธิภาพต่อ 90 นาที ราย'+label));
}
assert(controls.results.innerHTML.includes('ประสิทธิภาพต่อ 90 นาที รายเดือน'));
controls.role.value='bench';controls.role.onchange();
assert(controls.results.innerHTML.includes('ประสิทธิภาพต่อ 90 นาที รายปี')&&controls.results.innerHTML.includes('1 นัดที่พบชื่อ'));
controls.role.value='';controls.role.onchange();
console.log('PASS: calendar per-90 charts, weighted paired rates, true zero, missing sample, minute labels and filter integration');

const {footballPlayerComparison,footballPlayerComparisonHtml,footballMountPlayerComparison}=require('../dist/football.js');
const compareB={...player,id:'2',name:'<Player B>',club:'Opponent',clubKey:'ESPN|football|men||456'};
const compareMatch=JSON.parse(JSON.stringify(statsA));
compareMatch.matchMetadata.lineups.push({teamId:'456',players:[{id:'2',name:'Player B',starter:true,matchStats:{played:true,minutesPlayed:45,goals:2}}]});
const compared=footballPlayerComparison(player,compareB,[compareMatch,statsB,statsC],{from:'2026-11-29',to:'2026-11-29'});
assert.equal(compared.a.rows.length,3);
assert.equal(compared.b.rows.length,1);
assert.equal(compared.a.per90.metrics.goals.rate,0);
assert.equal(compared.b.per90.metrics.goals.rate,4);
assert.equal(compared.b.per90.metrics.assists.rate,null);
assert.equal(footballPlayerComparison(player,compareB,[compareMatch],{to:'2026-11-28'}).a.rows.length,0);
assert(footballPlayerComparison(player,compareB,[],{from:'2026-02-30'}).error);
assert(footballPlayerComparison(player,compareB,[],{from:'2026-12-01',to:'2026-11-01'}).error);
assert(footballPlayerComparison(player,player,[]).error);
assert(footballPlayerComparison(null,compareB,[]).error);
const comparisonHtml=footballPlayerComparisonHtml(compared,escapeHtmlForPlayerTest);
assert(comparisonHtml.includes('&lt;Player B&gt;')&&comparisonHtml.includes('4.00')&&comparisonHtml.includes('0.00')&&comparisonHtml.includes('45 นาที')&&comparisonHtml.includes('—'));
assert(footballPlayerComparisonHtml(footballPlayerComparison(null,compareB,[]),String).includes('เลือกนักฟุตบอล'));
const cmpControls=Object.fromEntries(['qa','qb','a','b','from','to','go','out'].map(k=>[k,{value:'',innerHTML:''}]));
footballMountPlayerComparison({querySelector:q=>cmpControls[q.slice(21,-1)]},[player,compareB],[compareMatch],escapeHtmlForPlayerTest);
cmpControls.qa.value=player.name;cmpControls.qa.oninput();cmpControls.qb.value='Player B';cmpControls.qb.oninput();
assert(cmpControls.a.innerHTML.includes('value="0"')&&cmpControls.b.innerHTML.includes('value="1"'));
cmpControls.a.value='0';cmpControls.b.value='1';cmpControls.go.onclick();
assert(cmpControls.out.innerHTML.includes('4.00'));
cmpControls.from.value='2026-12-01';cmpControls.from.onchange();
assert(!cmpControls.out.innerHTML.includes('4.00'));
cmpControls.go.onclick();assert(cmpControls.out.innerHTML.includes('พบชื่อ 0 นัด'));
console.log('PASS: football player A/B comparison, date bounds, same-ID rejection, paired denominators, missing values, safe labels and search wiring');

// W/D/L monitoring uses only the selected verified result sample.
const resultChart=footballFormResultChart({rows:[{},{},{},{}],w:2,d:1,l:1},String);
assert(resultChart.includes('50.00%'));
assert.equal((resultChart.match(/width:25\.00%/g)||[]).length,2);
assert(resultChart.includes('1.75'));
assert.equal(footballFormResultChart({rows:[],w:0,d:0,l:0},String),'');

// Cumulative sample points and goals: chronological order, missing scores stay missing.
const cumulativeSample={rows:[{date:'2026-11-03',result:'L',score:[0,2]},{date:'2026-11-02',result:'D',score:null},{date:'2026-11-01',result:'W',score:[3,1]}]};
const cumulative=footballFormCumulative(cumulativeSample);
assert.deepEqual(cumulative.map(r=>r.points),[3,4,4]);
assert.deepEqual(cumulative.map(r=>r.gf),[3,3,3]);
assert.deepEqual(cumulative.map(r=>r.ga),[1,1,3]);
assert.deepEqual(cumulative.map(r=>r.hasScore),[true,false,true]);
assert.deepEqual(cumulative.map(r=>r.scored),[1,1,2]);
assert.equal(cumulativeSample.rows[0].date,'2026-11-03');
assert(footballFormCumulativeHtml(cumulativeSample,String).includes('2 / 3'));
assert.equal(footballFormCumulativeHtml({rows:[]},String),'');

// Team comparison: independent denominators, exact IDs and reversed H2H orientation.
const compareSample=[
 {id:'cmp1',date:'2026-11-01',start:'2026-11-01T12:00:00Z',a:'Alpha',b:'Beta',aKey:'A',bKey:'B',status:'completed',winner:1,score:[2,1]},
 {id:'cmp2',date:'2026-11-02',start:'2026-11-02T12:00:00Z',a:'Beta',b:'Alpha',aKey:'B',bKey:'A',status:'completed',winner:1,score:[3,0]},
 {id:'cmp3',date:'2026-11-03',start:'2026-11-03T12:00:00Z',a:'Alpha',b:'Other',aKey:'A',bKey:'C',status:'completed',winner:'draw',score:[1,1]},
 {id:'cmp4',date:'2026-11-04',start:'2026-11-04T12:00:00Z',a:'Alpha',b:'Beta',aKey:'A',bKey:'B',status:'scheduled'},
 {id:'cmp5',date:'2026-11-05',start:'2026-11-05T12:00:00Z',a:'Alpha',b:'Beta',aKey:'X',bKey:'B',status:'completed',winner:2,score:[0,1]}
];
const comparison=footballTeamComparison(compareSample,'A','B',5);
assert.deepEqual([comparison.left.w,comparison.left.d,comparison.left.l],[1,1,1]);
assert.deepEqual([comparison.right.w,comparison.right.d,comparison.right.l],[2,0,1]);
assert.deepEqual(comparison.h2h.rows.map(r=>r.id),['cmp2','cmp1']);
assert.deepEqual(comparison.h2h.rows[0].score,[0,3]);
assert(footballTeamComparisonHtml(comparison,'Alpha','Beta',String).includes('33.33%'));
assert(footballTeamComparisonHtml(comparison,'Alpha','Beta',String).includes('66.67%'));
assert.equal(footballTeamComparison(compareSample,'A','A',5),null);
assert.equal(footballTeamComparison(compareSample,'A','0',5),null);
assert(footballTeamComparisonHtml(footballTeamComparison([],'A','B',5),'A','B',String).includes('—'));

// Expanded H2H: dates, independent sample sizes, full CSV, bounded rendering.
const h2hArchive=Array.from({length:30},(_,i)=>({...compareSample[0],id:'archive-'+i,date:'2026-11-'+String(i+1).padStart(2,'0'),start:'2026-11-'+String(i+1).padStart(2,'0')+'T12:00:00Z'}));
const allH2H=footballTeamComparison(h2hArchive,'A','B',5,{h2hLimit:'all'});
assert.equal(allH2H.left.rows.length,5);
assert.equal(allH2H.h2h.rows.length,30);
assert.equal(allH2H.h2hPreview.rows.length,25);
assert.equal(footballTeamH2HCsv(allH2H).split('\r\n').length,31);
assert(footballTeamComparisonHtml(allH2H,'Alpha','Beta',String).includes('30 นัด'));
assert(footballTeamComparisonHtml(allH2H,'Alpha','Beta',String).includes('25 นัด'));
const limitedH2H=footballTeamComparison(h2hArchive,'A','B',5,{from:'2026-11-10',to:'2026-11-12',h2hLimit:10});
assert.equal(limitedH2H.h2h.rows.length,3);
assert.equal(limitedH2H.h2h.rows[0].date,'2026-11-12');
assert(footballTeamComparison(h2hArchive,'A','B',5,{from:'2026-02-30'}).invalidRange);
assert(footballTeamComparisonHtml({invalidRange:true},'A','B',String).includes('ช่วงวันที่ไม่ถูกต้อง'));
assert(footballTeamH2HCsv({h2h:{rows:[{id:'=1+1',opponent:'  +1',score:null}]}}).includes("\"'=1+1\""));
assert(footballTeamH2HCsv({h2h:{rows:[{id:'=1+1',opponent:'  +1',score:null}]}}).includes("\"'  +1\""));

const venueBase={...compareSample[0],id:'espn-football-42',provider:'ESPN',aId:101,bId:102,matchMetadata:{provider:'ESPN',eventId:'42',teamIds:['101','102'],start:compareSample[0].start,homeAwayVerified:true,neutralSite:false}};
assert.equal(footballVerifiedVenue(venueBase,'A'),'home');
assert.equal(footballVerifiedVenue(venueBase,'B'),'away');
assert.equal(footballVerifiedVenue({...venueBase,matchMetadata:{...venueBase.matchMetadata,neutralSite:true}},'A'),'neutral');
for(const patch of [{neutralSite:null},{homeAwayVerified:false},{teamIds:['102','101']},{start:'wrong'},{eventId:'43'}])assert.equal(footballVerifiedVenue({...venueBase,matchMetadata:{...venueBase.matchMetadata,...patch}},'A'),'unknown');
assert.equal(footballVerifiedVenue(venueBase,'C'),'unknown');
const venueSample=[venueBase,compareSample[1]];
assert.equal(footballTeamForm(venueSample,'A',5,'home').rows.length,1);
assert.equal(footballTeamForm(venueSample,'A',5,'away').rows.length,0);
assert.equal(footballTeamForm(venueSample,'B',5,'away').rows.length,1);
assert.equal(footballTeamForm(venueSample,'A',5,'unknown').rows.length,1);
const venueModel=footballTeamForm(venueSample,'A',5);
assert.deepEqual(footballVenueMetrics(venueModel).map(v=>v.n),[1,0,0,1]);
assert(footballVenueHtml(venueModel,String).includes('50.00%'));
assert.equal(footballVenueHtml({rows:[]},String),'');
const venueCompare=footballTeamComparison(venueSample,'A','B',5,{venue:'home',h2hVenue:'home'});
assert.equal(venueCompare.left.rows.length,1);
assert.equal(venueCompare.right.rows.length,0);
assert.equal(venueCompare.h2h.rows.length,1);
assert(footballTeamH2HCsv(venueCompare).includes('"home"'));

assert.equal(footballGoalBucket("45'+2"),2);
assert.equal(footballGoalBucket("90+4'"),5);
assert.equal(footballGoalBucket("105+1"),6);
assert.equal(footballGoalBucket("120'"),7);
assert.equal(footballGoalBucket("46'"),3);
for(const clock of ["0","121","15+3","45:23","PK",""])assert.equal(footballGoalBucket(clock),-1);
const goalBase={...venueBase,matchMetadata:{...venueBase.matchMetadata,events:[
 {id:'g1',teamId:'101',clock:"45'+2",type:'Goal',scoringPlay:true},
 {id:'g1',teamId:'101',clock:"45'+2",type:'Goal',scoringPlay:true},
 {id:'g2',teamId:'102',clock:"60'",type:'Goal',scoringPlay:true},
 {id:'g3',teamId:'101',clock:"90'",type:'Goal',scoringPlay:true,ownGoal:true},
 {id:'g4',teamId:'101',clock:"90'",type:'Penalty Shootout',scoringPlay:true},
 {teamId:'101',clock:"90'",type:'Goal',scoringPlay:true},
 {id:'g5',teamId:'101',clock:"30'",type:'Goal',scoringPlay:true},
 {id:'g5',teamId:'102',clock:"30'",type:'Goal',scoringPlay:true}
]}};
const goalEvents=footballGoalEvents(goalBase,'A');
assert.deepEqual(goalEvents.events,[{bucket:2,side:'for'},{bucket:3,side:'against'}]);
assert.equal(goalEvents.excluded,4);
assert.equal(footballGoalEvents(goalBase,'B').events[0].side,'against');
assert.equal(footballGoalEvents({...goalBase,sourceConflicts:true},'A'),null);
assert.equal(footballGoalEvents({...goalBase,matchMetadata:{...goalBase.matchMetadata,start:'wrong'}},'A'),null);
const timing=footballGoalTiming(footballTeamForm([goalBase,compareSample[1]],'A',5));
assert.equal(timing.reports,1);
assert.equal(timing.total,2);
assert.equal(timing.rows[2].for,1);
assert.equal(timing.rows[3].against,1);
assert(footballGoalTimingHtml(footballTeamForm([goalBase,compareSample[1]],'A',5),String).includes('1 / 2'));
assert(footballGoalTimingHtml(footballTeamForm([compareSample[1]],'A',5),String).includes('ไม่ได้แปลว่าไม่มีประตู'));

const halfBase={...venueBase,score:[2,1],matchMetadata:{...venueBase.matchMetadata,regulationHalves:{basis:'ESPN explicit period IDs, regulation final',periods:[1,2],scores:[[0,2],[1,0]]}}};
assert.deepEqual(footballVerifiedHalves(halfBase,'A'),[[0,1],[2,0]]);
assert.deepEqual(footballVerifiedHalves(halfBase,'B'),[[1,0],[0,2]]);
assert.equal(footballVerifiedHalves({...halfBase,score:[3,1]},'A'),null);
assert.equal(footballVerifiedHalves({...halfBase,sourceConflicts:true},'A'),null);
assert.equal(footballVerifiedHalves({...halfBase,status:'live'},'A'),null);
const halfModel=footballTeamForm([halfBase,compareSample[1]],'A',5);
const halfStats=footballHalfMetrics(halfModel);
assert.equal(halfStats.n,1);
assert.equal(halfStats.total,2);
assert.equal(halfStats.periods[0].l,1);
assert.equal(halfStats.periods[1].w,1);
assert.equal(halfStats.transitions['L/W'],1);
assert(footballHalfHtml(halfModel,String).includes('1 / 2'));
assert(footballHalfHtml(halfModel,String).includes('100.00%'));
assert(footballHalfHtml(footballTeamForm([compareSample[1]],'A',5),String).includes('ยังไม่มีสกอร์สองครึ่ง'));
assert(footballTeamH2HCsv(footballTeamComparison([halfBase],'A','B',5)).includes('"0","1","2","0"'));

const halfChart=footballHalfGoalChart(halfModel,String);
assert(halfChart.includes('1H ได้')&&halfChart.includes('2H เสีย'));
assert(halfChart.includes('—'));
assert(halfChart.includes('11-01'));
assert.equal(footballHalfGoalChart({rows:[]},String),'');
assert(footballTeamFormHtml(halfModel,String).includes('<th>1H</th><th>2H</th>'));

const distributionSample={rows:[{score:[0,0]},{score:[2,1]},{score:[2,1]},{score:[5,2]},{score:[0,2]},{score:null},{score:[-1,2]}]};
const distribution=footballScoreDistribution(distributionSample);
assert.equal(distribution.n,5);
assert.equal(distribution.total,7);
assert.deepEqual(distribution.totals,[1,0,1,2,0,1]);
assert.deepEqual(distribution.scores[0],{score:'2:1',count:2});
assert.equal(distribution.btts,3);
assert.equal(distribution.clean,1);
assert.equal(distribution.blank,2);
assert(footballScoreDistributionHtml(distributionSample,String).includes('60.00%'));
assert(footballScoreDistributionHtml(distributionSample,String).includes('5 / 7'));
assert(footballScoreDistributionHtml({rows:[{score:null}]},String).includes('ยังไม่มีสกอร์'));
assert(footballScoreComparisonHtml(distributionSample,{rows:[]},'A','B',String).includes('—'));
assert.equal(footballScoreDistribution({rows:[{score:[true,0]},{score:[1,2,3]},{score:[1.5,0]}]}).n,0);

const statBase={...venueBase,matchMetadata:{...venueBase.matchMetadata,teamStats:{'101':{possessionPct:55.5,totalShots:10,wonCorners:0,expectedGoals:1.2,yellowCards:true},'102':{possessionPct:44.5,totalShots:5,wonCorners:2,expectedGoals:null,yellowCards:1}}}};
assert.equal(footballVerifiedTeamStats(statBase,'A')[0].totalShots,10);
assert.equal(footballVerifiedTeamStats(statBase,'B')[0].totalShots,5);
assert.equal(footballVerifiedTeamStats(statBase,'A')[0].yellowCards,undefined);
assert.equal(footballVerifiedTeamStats({...statBase,sourceConflicts:true},'A'),null);
const statModel=footballTeamForm([statBase,compareSample[1]],'A',5);
const statMetrics=footballTeamStatsModel(statModel);
assert.deepEqual(statMetrics.find(x=>x.key==='wonCorners'),{key:'wonCorners',label:'เตะมุม',n:1,total:2,own:0,opponent:2});
assert.equal(statMetrics.find(x=>x.key==='expectedGoals').n,0);
assert.equal(statMetrics.find(x=>x.key==='possessionPct').own,55.5);
assert(footballTeamStatsHtml(statModel,String).includes('55.50'));
assert(footballTeamStatsHtml(statModel,String).includes('1 / 2'));
assert(footballTeamStatsComparisonHtml(statModel,{rows:[]},'A','B',String).includes('—'));

const trendSample={rows:[{date:'2026-11-03',opponent:'New',teamStats:[{totalShots:12},{totalShots:7}]},{date:'2026-11-02',opponent:'Gap',teamStats:null},{date:'2026-11-01',opponent:'Old',teamStats:[{totalShots:0},{totalShots:4}]}]};
const trend=footballTeamStatsTrend(trendSample,'totalShots');
assert.deepEqual(trend.map(r=>r.own),[0,null,12]);
assert.deepEqual(trend.map(r=>r.against),[4,null,7]);
assert.deepEqual(footballTeamStatsTrend(trendSample,'invalid'),[]);
const trendHtml=footballTeamStatsTrendHtml(trendSample,'totalShots',String);
assert(trendHtml.includes('11-01')&&trendHtml.includes('11-03'));
assert.equal((trendHtml.match(/<circle /g)||[]).length,4);
assert(!trendHtml.includes('stroke-width="2"'));
assert(footballTeamStatsTrendHtml(trendSample,'expectedGoals',String).includes('ยังไม่มีข้อมูล'));
assert.equal((footballTeamStatsHtml(statModel,String).match(/<details>/g)||[]).length,9);
const statsCsv=footballTeamH2HCsv(footballTeamComparison([statBase],'A','B',5));
assert(statsCsv.includes('"totalShots team A","totalShots opponent"'));
assert(statsCsv.includes('"55.5","44.5","10","5"'));

const rankedMatch={...venueBase,tableKeys:['ESPN|soccer/eng.1|2026'],preKickoffRanks:{basis:'observed_pre_kickoff',matchId:venueBase.id,start:venueBase.start,teamIds:['101','102'],ranks:[2,5],tableKey:'ESPN|soccer/eng.1|2026',scope:'League',season:'2026',source:'ESPN source',checkedAt:new Date(Date.parse(venueBase.start)-3600000).toISOString()}};
assert.equal(footballPreKickoffRanks(rankedMatch,'A').own,2);
assert.equal(footballPreKickoffRanks(rankedMatch,'B').opponent,2);
for(const patch of [{checkedAt:venueBase.start},{checkedAt:'2000-01-01T00:00:00Z'},{teamIds:['102','101']},{ranks:[0,5]},{tableKey:'wrong'}])assert.equal(footballPreKickoffRanks({...rankedMatch,preKickoffRanks:{...rankedMatch.preKickoffRanks,...patch}},'A'),null);
const rankModel=footballTeamForm([rankedMatch,compareSample[1]],'A',5);
assert.equal(footballRankFormModel(rankModel).valid,1);
assert.equal(footballRankFormModel(rankModel).groups[1].n,1);
assert(footballRankFormHtml(rankModel,String).includes('1 / 2'));
assert(!footballRankFormModel({rows:[{ranks:rankModel.rows.find(r=>r.ranks).ranks},{ranks:{...rankModel.rows.find(r=>r.ranks).ranks,season:'2025'}}]}).comparable);
assert(footballTeamH2HCsv(footballTeamComparison([rankedMatch],'A','B',5)).includes('Observed opponent rank'));

assert.equal(footballPreKickoffRanks(rankedMatch,'A').ageHours,1);
assert.equal(footballRankFormModel(rankModel).relative[1].n,1);
assert.equal(footballPreKickoffRanks({...rankedMatch,preKickoffRanks:{...rankedMatch.preKickoffRanks,ranks:[2,2]}},'A'),null);
assert(footballTeamH2HCsv(footballTeamComparison([rankedMatch],'A','B',5)).includes('Rank age hours'));

const leagueCoverageSample=[{country:'England',matches:10,tables:1},{country:'England',matches:4,tables:0},{country:'England',matches:0,tables:0},{country:'Japan',matches:0,tables:1}];
assert.deepEqual(footballLeagueCoverage(leagueCoverageSample)[0],{country:'England',total:3,withMatches:2,withTables:1,both:1,missing:1,matches:14});
assert(footballLeagueCoverageHtml(leagueCoverageSample,String).includes('66.67%'));
assert(footballLeagueCoverageHtml(leagueCoverageSample,String).includes('ไม่ใช่ทุกลีกทั่วโลก'));
assert.deepEqual(footballLeagueCoverage([]),[]);

const configuredTargets=footballLeagueTargets();
const emptyRegistry=footballLeagueDirectory([],[]);
assert.equal(emptyRegistry.length,configuredTargets.length);
assert.equal(new Set(configuredTargets.map(r=>r.country)).size,16);
assert(emptyRegistry.every(r=>r.target===true&&r.matches===0&&r.tables===0));
assert(emptyRegistry.some(r=>r.country==='Japan'&&r.name==='J3 League'&&r.tier===3));
assert(emptyRegistry.some(r=>r.country==='Thailand'&&r.name==='Thai League 3'&&r.tier===3));
assert.equal(footballLeagueCoverage(directory,true).find(r=>r.country==='England').total,19);
assert(!directory.find(r=>r.name==='<unsafe>').target);
assert(footballLeagueCoverageHtml(emptyRegistry,String).includes('0 / '+configuredTargets.length));
