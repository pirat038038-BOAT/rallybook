'use strict';
const assert=require('node:assert/strict');
const A=require('../dist/basketball-center.js');
const league={binding:{provider:'ESPN',feed:'basketball/nba'}};
const now=Date.parse('2026-12-13T06:00:00Z'),cutoff='2026-12-13';
const r={id:'m1',provider:'ESPN',date:'2026-12-10',start:'2026-12-10T12:00:00Z',status:'completed',aId:'1',bId:'2',a:'A',b:'B',score:[100,90],winner:1,halfScoreBasis:'verified_quarter_sum',periodScores:[[20,25,25,20,10],[20,25,20,25,0]],halfScores:[[45,45],[45,45]]};
const rev={...r,id:'m2',date:'2026-12-11',start:'2026-12-11T12:00:00Z',aId:'2',bId:'1',a:'B',b:'A'};
const compare=(rows,scope='h2h',date=cutoff)=>A.historicalComparison(rows,league,'1','2',scope,5,date,now);
const h=compare([r,rev]);
assert.equal(h.a.sample.matches,2);
assert.equal(h.a.sample.wins,1);
assert.equal(h.b.sample.losses,1);
assert.deepEqual(h.a.trend.map(p=>p.margin),[10,-10]);
assert.equal(h.a.periods.H1.pointsFor,45);
assert.equal(h.a.periods.OT.observed,2);
assert.equal(compare([r,rev],'home').a.sample.wins,1);
assert.equal(compare([r,rev],'away').a.sample.losses,1);
assert.equal(compare([r,rev],'overall','2026-12-11').a.sample.matches,1);
assert.equal(compare([r,r]).a.sample.matches,0);
assert.equal(A.verifiedPeriods({...r,periodScoreConflict:true}),null);
assert.equal(A.verifiedPeriods({...r,halfScoreConflict:true}),null);
assert.equal(A.verifiedPeriods({...r,score:[101,90]}),null);
assert.equal(A.verifiedPeriods({...r,halfScores:[[0,0],[0,0]]}),null);
assert.equal(A.verifiedPeriods({...r,periodScoreBasis:'provider_slots_unverified_format'}),null);
const half={...r,halfScoreBasis:'reported_halves',periodScores:[[50,50],[45,45]],halfScores:[[50,45],[50,45]]};
assert.equal(A.verifiedPeriods(half).H1[0],50);
assert.equal(Object.hasOwn(A.verifiedPeriods(half),'Q1'),false);
assert.equal(Object.hasOwn(A.verifiedPeriods(half),'OT'),false);
const s={binding:{provider:'Scores24',leagueSlug:'international-euroleague',leagueName:'Euroleague',sourceCountry:'Europe'}};
assert.equal(A.historicalComparison([],s,'1','2','home',5,cutoff,now),null);
console.log('PASS historical comparison, team orientation and retained period integrity');

// Native ESPN boards may have the full sequence but predate stored half totals.
const source='https://www.espn.com/mens-college-basketball/game/_/gameId/1234/a-b';
const context={
 provider:'ESPN',feed:'basketball/mens-college-basketball',leagueSlug:'mens-college-basketball',
 tableKey:'ESPN|basketball/mens-college-basketball|2021',seasonYear:2021,teamIds:['1','2'],source
};
const triple={
 ...r,id:'espn-basketball-1234',gender:'men',source,sourceContexts:[context],
 start:'2020-12-09T17:00:00Z',date:'2020-12-10',checkedAt:'2020-12-10T00:00:00Z',
 statusDetail:'Final/3OT',score:[62,60],periodScores:[['20','30','5','0','7'],['25','25','5','0','5']],
 halfScoreBasis:null,halfScores:null
};
const snapshot=structuredClone(triple);
const breakdown=A.verifiedPeriods(triple);
assert.deepEqual(breakdown,{H1:[20,25],H2:[30,25],OT1:[5,5],OT2:[0,0],OT3:[7,5],OT:[12,10]});
assert.deepEqual(triple,snapshot);
const game=A.historicalComparison([triple],{binding:{provider:'ESPN',feed:context.feed}},'1','2','h2h',5,cutoff,now);
assert.equal(game.a.periods.OT2.ties,1);
assert.equal(game.b.periods.OT3.losses,1);
assert.equal(game.b.periods.OT3.pointsAgainst,7);
assert.equal(game.a.periods.Q1.observed,0);
const proof={provider:'ESPN',source,sourceMatchId:triple.id,checkedAt:'2020-12-09T22:00:00Z'};
const retained=proof=>A.verifiedPeriods({...triple,fieldEvidence:{periodScores:proof}});
assert.deepEqual(retained(proof),breakdown);
const halves={...proof,periodBasis:'reported_halves',overtimeExcluded:true};
const stored={...triple,halfScores:[[20,25],[30,25]],halfScoreBasis:'reported_halves'};
assert.deepEqual(A.verifiedPeriods({...stored,fieldEvidence:{halfScores:halves}}),breakdown);
assert.equal(A.verifiedPeriods({...stored,fieldEvidence:{halfScores:{...halves,overtimeExcluded:false}}}),null);
assert.equal(A.verifiedPeriods({...stored,fieldEvidence:{halfScores:{...halves,sourceMatchId:'123'}}}),null);
assert.equal(A.verifiedPeriods(null),null);
for(const mismatch of [
 {sourceMatchId:'123'}, {source:'https://www.espn.com/'}, {provider:'other'},
 {checkedAt:'2020-12-09T16:59:00Z'}, {checkedAt:'2020-12-10T01:00:00Z'},
 {sourceSidesReversed:true}, {sourceTeamIds:['2','1']}
])assert.equal(retained({...proof,...mismatch}),null);

for(const mismatch of [
 {sourceContexts:[]}, {sourceContexts:[context,context]},
 {sourceContexts:[{...context,teamIds:['2','1']}]}, {gender:'women'},
 {sourceContexts:[{...context,seasonYear:2022}]}, {sourceContexts:[{...context,feed:'basketball/unreviewed'}]},
 {date:'2020-12-09'}, {id:'espn-basketball-123'}, {halfScoreBasis:'verified_quarter_sum'},
 {checkedAt:'2020-12-09T12:00:00Z'}, {checkedAt:'2100-12-09T12:00:00Z'},
 {statusDetail:'Final/2OT'}, {statusDetail:undefined}, {score:[62,59]},
 {periodScores:[[20,30,5,0,7],[25,25,5,5]]},
 {periodScores:[[20,30,5,,7],[25,25,5,0,5]]},
 {periodScores:[[20,30,5,null,7],[25,25,5,0,5]]},
 {periodScores:[[20,30,5,-1,8],[25,25,5,0,5]]},
 {periodScores:[[20,30,5.5,0,6.5],[25,25,5,0,5]]},
 {periodScores:[[20,31,4,0,7],[25,25,5,0,5]]}, // no tie at regulation
 {periodScores:[[20,30,4,1,7],[25,25,5,0,5]]}, // no tie before OT2
 {periodScores:[[20,30,5,1,6],[25,25,5,0,5]]}  // no tie before OT3
])assert.equal(A.verifiedPeriods({...triple,...mismatch}),null,JSON.stringify(mismatch));

const nbaSource='https://www.espn.com/nba/game/_/gameId/1234';
const nba={...triple,score:r.score,periodScores:r.periodScores,statusDetail:'Final/OT',source:nbaSource,
 sourceContexts:[{...context,leagueSlug:'nba',feed:'basketball/nba',tableKey:'ESPN|basketball/nba|2021',source:nbaSource}]};
assert.deepEqual(A.verifiedPeriods(nba),{Q1:[20,20],Q2:[25,25],Q3:[25,20],Q4:[20,25],H1:[45,45],H2:[45,45],OT1:[10,0],OT:[10,0]});
const api={...r,provider:'API-Basketball',leagueId:'125',sourceStatus:'AOT'};
assert.deepEqual(A.verifiedPeriods(api).OT,[10,0]);
assert.equal(Object.hasOwn(A.verifiedPeriods(api),'OT1'),false);
assert.equal(A.verifiedPeriods({...api,sourceStatus:'FT'}),null);
assert.equal(A.verifiedPeriods({...api,leagueId:'116'}),null);
assert.equal(A.verifiedPeriods({...api,score:[100,100],winner:'draw',periodScores:[[20,25,25,20,10],[20,25,20,25,10]]}),null);
console.log('PASS native ESPN period recovery, OT1–OT3, half/quarter formats, retained proof and aggregate-only API overtime');


// V8.58: known overtime finals remain in the denominator even without scores.
const C=require('./basketball-center-readiness-core.cjs');
assert.deepEqual(A.overtimeEvidence(triple),{expected:true,individualCount:3,aggregate:true,individual:true});
assert.deepEqual(A.overtimeEvidence({...triple,periodScores:null}),{expected:true,individualCount:3,aggregate:false,individual:false});
assert.deepEqual(A.overtimeEvidence(api),{expected:true,individualCount:null,aggregate:true,individual:false});
assert.deepEqual(A.overtimeEvidence({...api,periodScores:null}),{expected:true,individualCount:null,aggregate:false,individual:false});
assert.deepEqual(A.overtimeEvidence({...half,statusDetail:'Final'}),{expected:false,individualCount:null,aggregate:false,individual:false});
assert.deepEqual(A.overtimeEvidence({...r,periodScores:null}),{expected:null,individualCount:null,aggregate:false,individual:false});
assert.equal(A.overtimeEvidence({...triple,status:'scheduled'}).expected,null);
const otLeague={binding:{provider:'ESPN',feed:context.feed}};
const observed=C.matchStatObservation(triple,otLeague);
assert.equal(observed.otExpected,true);
assert.equal(observed.otIndividualCount,3);
assert.equal(observed.otIndividualVerified,true);
const missing=C.matchStatObservation({...triple,id:'missing',periodScores:null},otLeague);
assert.equal(missing.otExpected,true);
assert.equal(missing.observedOT,false);
const legacy={...observed,id:'legacy',season:'old'};
delete legacy.otExpected;delete legacy.otIndividualCount;delete legacy.otIndividualVerified;
const inv=C.matchStatisticsInventory([observed,missing,legacy],'ESPN');
const season=A.matchStatisticsSlice(inv,observed.season);
assert.equal(season.finals,2);
assert.equal(season.groups.period.pct,50);
assert.equal(season.groups.quarters.pct,null);
assert.equal(season.groups.halves.toTarget,1);
assert.equal(season.overtime.eligible,2);
assert.equal(season.overtime.available,1);
assert.equal(season.overtime.toTarget,1);
assert.equal(season.individualOT.pct,50);
assert.equal(A.matchStatisticsSlice(inv).otUnknown,1);
assert.equal(A.matchStatisticsSlice(inv,'old').overtime.pct,null);
assert.equal(A.matchStatisticsSlice(inv,'absent').groups.period.toTarget,null);
const apiInv=C.matchStatisticsInventory([C.matchStatObservation(api,{binding:{provider:'API-Basketball',leagueId:'125'}})],'API-Basketball');
assert.equal(A.matchStatisticsSlice(apiInv).individualOT.pct,null);
assert.equal(A.matchStatisticsSlice(apiInv).groups.teamBox,null);
console.log('PASS known overtime denominator, individual versus aggregate OT, legacy inventory and season-specific period coverage');


// V8.59: exercise the actual producer -> JSON -> browser validator boundary.
const mapped={...otLeague,id:'BB0003',status:'verified'};
const makeReport=rows=>JSON.parse(JSON.stringify({
 schema:1,sport:'basketball',basis:'retained_native_fixture_observations_not_worldwide_coverage',
 checkedAt:new Date(now).toISOString(),from:'2020-12-01',to:'2020-12-31',
 leagues:[{id:mapped.id,provider:'ESPN',mappingStatus:mapped.status,completed:rows.length,
 detailCoverage:{matchStatisticsInventory:C.matchStatisticsInventory(rows,'ESPN')}}]
}));
const roundTrip=A.matchStatisticsCoverage(makeReport([observed,missing,legacy]),mapped,now);
assert.ok(roundTrip);
assert.equal(A.matchStatisticsSlice(roundTrip).overtime.pct,50);
assert.equal(A.matchStatisticsSlice(roundTrip).individualOT.pct,50);
assert.equal(A.matchStatisticsSlice(roundTrip).otUnknown,1);
for(const row of [
 {...observed,otExpected:false},{...observed,otIndividualCount:0},
 {...observed,otIndividualCount:19},{...observed,otIndividualVerified:undefined},
 {...observed,otIndividualCount:null},{...observed,observedOT:false}
])assert.equal(A.matchStatisticsCoverage(makeReport([row]),mapped,now),null);
const legacyOnly=A.matchStatisticsCoverage(makeReport([legacy]),mapped,now);
assert.ok(legacyOnly);
assert.equal(A.matchStatisticsSlice(legacyOnly).overtime.pct,null);
console.log('PASS readiness producer/JSON/browser validation round-trip and malformed overtime rejection');
