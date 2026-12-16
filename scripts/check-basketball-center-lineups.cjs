'use strict';
const assert=require('node:assert/strict');
const A=require('../dist/basketball-center.js');
const C=require('./basketball-center-readiness-core.cjs');
const source='https://api-sports.io/sports/basketball',now=Date.parse('2026-12-14T09:00:00Z');
const league={id:'BB0248',gender:'women',binding:{provider:'API-Basketball',leagueId:'360',sourceCountry:'Europe',sourceNames:['EuroCup Women'],competitionType:'cup'}};
const row={id:'api-basketball-1',sourceMatchId:'1',provider:'API-Basketball',source,leagueId:'360',country:'Europe',competition:'EuroCup Women',competitionType:'cup',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:'2026-12-12',start:'2026-12-12T12:00:00Z',score:[12,5],winner:1,status:'completed'};
const team=(id,pts)=>({teamId:String(id),players:Array.from({length:5},(_,i)=>({playerId:String(id*10+i),name:'P'+id+i,starter:true,didNotPlay:false,stats:{PTS:pts,MIN:'12:00',seconds:720}}))});
const teams=[team(1,2),team(2,1)];
teams[0].players.push({playerId:'16',name:'Bench',starter:false,didNotPlay:false,stats:{PTS:2,MIN:'05:00',seconds:300}});
const fixture=Object.fromEntries(['id','sourceMatchId','date','start','leagueId','season','aId','bId','score'].map(k=>[k,row[k]]));
const doc={provider:row.provider,source,sourceOnly:true,status:'ok',basis:'exact_native_final_player_points_reconciled',fixture,checkedAt:'2026-12-13T00:00:00Z',attemptedAt:'2026-12-13T00:00:00Z',teams};
const records=A.apiPlayerRecords([row],league,new Map([[row.id,doc]]),now);
assert.equal(records.verifiedMatches,1);
const history=A.lineupHistory(records.records,'1','2026-12-14');
assert.equal(history.length,1);
assert.equal(history[0].starters.length,5);
assert.equal(history[0].bench.length,1);
assert.equal(A.lineupHistory(records.records,'1','2026-12-12').length,0);
assert.equal(A.lineupHistory([...records.records,records.records[0]],'1','2026-12-14').length,0);
assert.equal(A.lineupContinuity(history).groups[0].wins,1);
const next={...history[0],match:{...row,date:'2026-12-13',id:'api-basketball-2',start:'2026-12-13T12:00:00Z',score:[5,12],winner:2},starters:[...history[0].starters.slice(0,4),{...history[0].bench[0],starter:true}]};
const changed=A.lineupContinuity([next,history[0]]);
assert.equal(changed.changes[0].retained,4);
assert.equal(changed.changes[1].retained,null);
assert.equal(changed.groups.reduce((n,g)=>n+g.losses,0),1);
const invalid=JSON.parse(JSON.stringify(doc));invalid.teams[0].players[0].starter=false;
assert.equal(A.boundApiPlayers(invalid,row,league,now),null);
const coverage=C.detailCoverage([row],league,()=>null,now,()=>doc);
assert.equal(coverage.lineups.available,1);
assert.equal(coverage.players.available,1);
assert.equal(coverage.boxscore,null);
assert.equal(coverage.shooting,null);
assert.equal(C.detailCoverage([row],league,()=>null,now,()=>invalid).lineups.available,0);
assert.equal(C.detailCoverage([row],league,()=>null,now,()=>null).lineups.additionalTo90,1);
const games=[next,history[0]];
const between={...row,id:'api-basketball-3',start:'2026-12-12T18:00:00Z'};
assert.equal(A.lineupContinuity(games,[row,next.match]).changes[0].retained,4);
assert.equal(A.lineupContinuity(games,[row,between,next.match]).changes[0].retained,null);
assert.equal(A.lineupContinuity(games,[row,row,next.match]).changes[0].retained,null);
assert.equal(A.lineupContinuity(games,[row,{...between,aId:3},next.match]).changes[0].retained,4);
assert.equal(A.lineupContinuity([{...next,match:{...next.match,season:'2027-2028'}},history[0]]).changes[0].retained,null);
for(const fields of [{playerId:''},{starter:1},{didNotPlay:true},{starter:false},{teamId:'2'},{stats:{PTS:3}},{match:{...row,season:'2025-2026'}}]){
 const badRecords=structuredClone(records.records);
 Object.assign(badRecords[0],fields);
 assert.equal(A.lineupHistory(badRecords,'1','2026-12-14').length,0);
 assert.equal(C.lineupInventory([row],badRecords,row.provider).startingFive.available,0);
}
const moreRecords=records.records.map(p=>({...p,match:{...row,id:next.match.id,start:next.match.start,date:next.match.date}}));
const inv=C.lineupInventory([row,between,moreRecords[0].match],[...records.records,...moreRecords],row.provider);
assert.equal(inv.startingFive.available,2);
assert.equal(inv.continuity.available,0);
assert.equal(inv.continuity.eligible,4);

// Raw whole-minute strings are ESPN-only and do not imply an exact clock.
for(const [stats,expected] of [
 [{MIN:'32:45',seconds:1965},32.75],[{MIN:'32',seconds:null},32],[{seconds:1965},32.75],
 [{MIN:'0'},0],[{MIN:'0:00',seconds:0},0],[{MIN:'56:42',seconds:3402},56.7],
 [{},null],[{MIN:1965},null],[{MIN:'32:60'},null],[{MIN:'-1'},null],[{MIN:'32:45',seconds:32},null],
 [{MIN:'DNP'},null],[{MIN:'32',seconds:1920},null],[{seconds:-2},null],[{seconds:true},null]
])assert.equal(A.playerMinutes(stats,'ESPN'),expected);
assert.equal(A.playerMinutes({MIN:'32'},'API-Basketball'),null);
const espnRows=[{MIN:'32',seconds:null},{MIN:'0'}, {MIN:'32:45',seconds:1965}, {}, {MIN:'33:70'}, {MIN:'35'}].map((stats,i)=>({
  ...records.records[0], match:{...row,id:'espn-basketball-'+i,provider:'ESPN',sourceContexts:[{provider:'ESPN',seasonYear:2027}]},
  didNotPlay:i===5,starter:i!==5,stats
}));
const profile=C.playerInventory(espnRows,'ESPN',now);
assert.equal(profile.metrics.MIN.eligible,5);
assert.equal(profile.metrics.MIN.available,3);
assert.equal(profile.metrics.seconds.available,1);
const player=A.playerHistory(espnRows,espnRows[0].playerId,'2026-12-14','all');
assert.equal(player.metrics.MIN.observed,3);
assert.equal(player.metrics.MIN.total,64.75);
assert.equal(player.metrics.seconds.total,1965);
assert.equal(A.performanceWindows(espnRows,espnRows[0].playerId,'2026-12-14')[0].lineN,3);
const sourceMetadata={source:'https://example.org',checkedAt:'2026-12-12T16:00:00Z',basis:'exact_final_espn_player_metadata_observed',
 players:[{teamId:'1',name:espnRows[0].name,playerId:espnRows[0].playerId,fields:{position:'Forward',height:'2.0 m',weight:'88 kg'},
 fieldObservedAt:{height:'2026-12-13T16:00:00Z',weight:'2026-12-16T00:00:00Z'}}]};
const metadata=A.boundPlayerMetadata({boxscore:{source:sourceMetadata.source},playerProfiles:sourceMetadata},espnRows[0].match,team(1,2),espnRows[0],now);
const biography=A.playerBiography([{...espnRows[0],metadata}],espnRows[0].playerId,'2026-12-14',now);
assert.equal(biography.fields.position.checkedAt,sourceMetadata.checkedAt);
assert.equal(biography.fields.height.checkedAt,sourceMetadata.players[0].fieldObservedAt.height);
assert.equal(biography.fields.weight,null);
console.log('PASS verified player minutes, profile observations, strict starting fives and fixture-adjacent continuity');


// V8.56: coverage follows the selected season, and missing-field filters
// never interpret DNP, an identity-review record or an unsupported metric as zero.
const basePlayer=profile.entries[0];
const oldPlayer={...basePlayer,season:'2026',id:'12345',name:'Older player'};
const newPlayer={...basePlayer,season:'2027',id:'12346',name:'New player'};
const reviewPlayer={...newPlayer,id:'12347',identityReview:true};
const dnpPlayer={...newPlayer,id:'12348',appearances:0,reportedGames:1,shootingGames:0,
 metrics:Object.fromEntries(Object.keys(profile.metrics).map(k=>[k,0]))};
const inv2={...profile,entries:[oldPlayer,newPlayer,reviewPlayer,dnpPlayer]};
const all=A.playerCoverageSlice(inv2),season=A.playerCoverageSlice(inv2,'2027');
assert.equal(all.playerSeasonPairs,4);
assert.equal(season.playerSeasonPairs,3);
assert.equal(season.identityReview,1);
assert.equal(season.appearances,5);
assert.equal(season.metrics.MIN.eligible,5);
assert.equal(season.metrics.MIN.available,3);
assert.equal(season.metrics.MIN.missing,2);
assert.equal(season.metrics.MIN.pct,60);
assert.equal(season.metrics.MIN.additionalTo90,2);
assert.equal(season.metrics.seconds.available,1);
assert.equal(season.history.available,1);
assert.equal(season.history.eligible,3);
assert.equal(all.metrics.MIN.eligible,10);
assert.equal(A.playerCoverageSlice(inv2,'unknown').metrics.MIN.pct,null);
assert.equal(A.playerCoverageSlice(inv2,'unknown').metrics.MIN.additionalTo90,null);
assert.deepEqual(A.playerCoverageRows(inv2,'2027','metric:MIN').map(t=>t.id),['12346']);
assert.deepEqual(A.playerCoverageRows(inv2,'2027','review').map(t=>t.id),['12347']);
assert.deepEqual(A.playerCoverageRows(inv2,'2027','metric:unsupported'),[]);
const apiProfile=coverage.playerProfileInventory;
const apiSlice=A.playerCoverageSlice(apiProfile);
assert.equal(apiSlice.biography,null);
assert.equal(apiSlice.metrics.PTS.eligible,11);
assert.equal(apiSlice.metrics.PTS.available,11);
assert.equal(Object.hasOwn(apiSlice.metrics,'FGM'),false);
assert.deepEqual(A.playerCoverageRows(apiProfile,'','metric:FGM'),[]);
console.log('PASS player season coverage, missing-field filtering, DNP exclusion and unsupported metric separation');


// V8.57: season/team scope, observed continuity and explicit team-game units.
const lineA={...inv.teams[0],id:'101',season:'2026',name:'Alpha',eligible:4,verified:3,benchObserved:2,dnpObserved:1,adjacentPairs:3,comparablePairs:2,retainedStarterCounts:[0,0,0,0,1,1],distinctFives:2};
const lineB={...lineA,id:'102',name:'Beta',eligible:4,verified:4,benchObserved:4,dnpObserved:0,comparablePairs:3,retainedStarterCounts:[0,0,0,0,0,3],distinctFives:1};
const lineC={...lineA,season:'2027',eligible:2,verified:0,benchObserved:0,dnpObserved:0,adjacentPairs:1,comparablePairs:0,retainedStarterCounts:[0,0,0,0,0,0],distinctFives:0};
const lineReport={provider:'ESPN',teams:[lineA,lineB,lineC]};
const lineSeason=A.lineupCoverageSlice(lineReport,'2026');
assert.equal(lineSeason.teamSeasonPairs,2);
assert.equal(lineSeason.uniqueTeams,2);
assert.equal(lineSeason.startingFive.eligible,8);
assert.equal(lineSeason.startingFive.available,7);
assert.equal(lineSeason.startingFive.pct,87.5);
assert.equal(lineSeason.startingFive.additionalTo90,1);
assert.equal(lineSeason.benchObserved.available,6);
assert.equal(lineSeason.continuity.eligible,6);
assert.equal(lineSeason.continuity.available,5);
assert.equal(lineSeason.sameFive.pct,80);
assert.deepEqual(lineSeason.retainedStarterCounts,[0,0,0,0,1,4]);
assert.equal(lineSeason.dnpObservedTeamGames,1);
assert.equal(A.lineupCoverageSlice(lineReport).startingFive.eligible,10);
assert.equal(A.lineupCoverageSlice(lineReport).uniqueTeams,2);
assert.equal(A.lineupCoverageSlice(lineReport,'2027').sameFive.pct,null);
assert.equal(A.lineupCoverageSlice(lineReport,'unknown').startingFive.additionalTo90,null);
assert.equal(A.lineupCoverageSlice({...lineReport,provider:'API-Basketball'}).dnpObservedTeamGames,null);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2026','missing').map(t=>t.id),['101']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2026','continuity').map(t=>t.id),['101']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2026','bench').map(t=>t.id),['101']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2026','changed').map(t=>t.id),['101']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2026','',' BETA ').map(t=>t.id),['102']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2027','','101').map(t=>t.id),['101']);
assert.deepEqual(A.lineupCoverageRows(lineReport,'2027','changed'),[]);
console.log('PASS lineup season coverage, team-game denominators, retention histogram and team gap filters');
