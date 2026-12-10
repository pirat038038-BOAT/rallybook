const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../dist/sports-daily.js'),'utf8');
const start=src.indexOf('function footballGoalRecovery('),end=src.indexOf('function footballProviderStandings(',start);
assert.ok(start>=0&&end>start);
const recover=Function(src.slice(start,end)+'\nreturn footballGoalRecovery;')();
const row={id:'espn-football-42',provider:'ESPN',date:'2026-12-09',gender:'men',aId:'11',bId:'22',a:'A',b:'B',start:'2026-12-09T23:00:00+07:00',competition:'English Premier League',standings:[{rank:1,goalsFor:0},{rank:2}]};
const binding=['provider','sourceMatchId','aId','bId','a','b','start','competition'].map(k=>row[k]??null);
const tables=[1,2].map(rank=>({provider:'SportAPI.ai',source:'https://sportapi.ai/',scope:'English Premier League',season:'2026/27',checkedAt:'2026-12-09T21:00:00+07:00',rank,points:14,played:10,wins:4,draws:2,losses:4,goalsFor:0,goalsAgainst:12,goalDifference:-12}));
const doc={goalRecovery:{[row.id]:{binding,date:row.date,before:structuredClone(row.standings),tables,changes:[{goalsAgainst:12},{goalsFor:0,goalsAgainst:12}],basis:'verified_overall_league_goals_missing_only'}}};
const now=Date.parse('2026-12-09T22:00:00+07:00'),before=structuredClone(row);
const out=recover(row,doc,now);
assert.equal(out[0].goalsFor,0);
assert.equal(out[1].goalsAgainst,12);
assert.deepEqual(row,before);
for(const patch of [g=>g.tables[0].goalDifference=0,g=>g.changes[0].goalsFor=0,g=>g.changes[1].goalsAgainst=1,g=>g.tables[0].checkedAt='2026-12-10T00:00:00+07:00']){
 const bad=structuredClone(doc);patch(bad.goalRecovery[row.id]);assert.equal(recover(row,bad,now),null);
}
assert.equal(recover({...row,gender:'women'},doc,now),null);
assert.equal(recover({...row,aId:'33'},doc,now),null);
const modern=structuredClone(doc),g=modern.goalRecovery[row.id];
g.basis='verified_overall_league_goals_and_difference_missing_only';
g.changes[0].goalDifference=-12;g.changes[1].goalDifference=-12;
assert.equal(recover(row,modern,now)[0].goalDifference,-12);
assert.equal(recover(row,doc,now)[0].goalDifference,undefined);
for(const difference of [3,0,-12]){
 const test=structuredClone(modern),p=test.goalRecovery[row.id];
 p.tables[1].goalsFor=12+difference;p.tables[1].goalDifference=difference;
 p.changes[1].goalsFor=12+difference;p.changes[1].goalDifference=difference;
 assert.equal(recover(row,test,now)[1].goalDifference,difference);
 p.changes[1].goalDifference=difference+1;
 assert.equal(recover(row,test,now),null);
}
const cell=Function('esc','sourceLink',src.slice(start,end)+'\nreturn footballGoalCell;')(String,()=>'<a>source</a>');
assert.match(cell({footballGoalStats:[{goalsFor:15,goalsAgainst:12,goalDifference:3}]},0),/GD \+3/);
assert.match(cell({footballGoalStats:[{goalsFor:0,goalsAgainst:12,goalDifference:-12}]},0),/GD -12/);
assert.match(cell({footballGoalStats:[{goalsFor:12,goalsAgainst:12,goalDifference:0}]},0),/GD 0/);
console.log('Football V10.10.4 GF/GA/GD UI tests passed');
