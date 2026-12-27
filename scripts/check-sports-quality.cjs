const assert=require('node:assert/strict');
const q=require('../dist/sports-dashboard-quality.js');
const a=q.summarize({matches:[{gender:'men',status:'completed',prices:[1.5,2.1],priceInfo:{},country:'TH',competition:'L'},{gender:'women',prices:[2,2],country:'TH',competition:'L'}]},'football');
assert.equal(a.coverage,50);assert.equal(a.prices.unverified,1);assert.equal(a.states.completed,1);assert.equal(a.gender.women,1);assert.deepEqual(a.countries,[['TH',2]]);
const b=q.summarize({matches:[{prices:[2,2]}]},'snooker');
assert.equal(b.coverage,null);assert.equal(b.prices.unsupported,1);
const t=q.combine([a,b]);assert.equal(t.rows,3);assert.equal(t.coverage,50);assert.equal(t.eligible,2);
const tennis=q.summarize({events:{e:{title:'T',country:'TH',gender:'women'}},matches:[['id','10:00','e','a','b','scheduled',null,null,[1.7,2.2]]]},'tennis');
assert.equal(tennis.coverage,100);assert.equal(tennis.gender.women,1);assert.equal(tennis.states.scheduled,1);
assert.equal(q.snapshotPath('chess','2026-12-11'),'center-feeds/EX-chess.json.gz');assert.equal(q.snapshotPath('tennis','2026-02-30'),null);assert.equal(q.summarize({matches:[]},'football').coverage,null);assert.throws(()=>q.summarize({matches:[null]},'football'));
console.log('PASS: snapshot coverage, status, gender, country, supported sports and empty data');

const groups=[{id:'football',value:q.summarize({matches:[{country:'TH',competition:'Open'},{country:'TH',competition:'Open'},{country:'JP',competition:'Open'}]},'football')},{id:'basketball',value:q.summarize({matches:[{country:'TH',competition:'Open'},{competition:'Unknown'}]},'basketball')},{id:'tennis',error:'HTTP 404'}];
const countries=q.breakdown(groups,{mode:'country'});
assert.equal(countries[0].matches,3);assert.deepEqual(countries[0].sports,['basketball','football']);
assert.equal(countries.reduce((n,g)=>n+g.matches,0),5);
assert.equal(q.breakdown(groups,{country:'TH'}).length,2);
assert.equal(q.breakdown(groups,{sport:'basketball',query:'unknown'})[0].matches,1);
assert.equal(q.breakdown(groups,{sport:'tennis'}).length,0);
console.log('PASS: country totals, separate league identities, filtering and missing feed exclusion');

const results=q.summarize({matches:[{status:'completed',winner:1},{status:'completed',winner:2},{status:'completed',winner:'draw'},{status:'completed',winner:1,sourceConflicts:['conflict']},{status:'completed',score:[2,1]},{status:'live',winner:1}]},'football');
assert.equal(results.resultMetrics.coverage,60);
assert.deepEqual(results.results,{a:1,b:1,draw:1,unknown:1,conflict:1,notCompleted:1});
const tResult=q.summarize({matches:[['m','10:00','e','a','b','completed',2],['n','12:00','e','a','b','completed','draw']]},'tennis');
assert.equal(tResult.results.b,1);assert.equal(tResult.results.unknown,1);
assert.equal(q.combine([results,tResult]).resultMetrics.confirmed,4);
assert.equal(q.combine([results,tResult]).resultMetrics.completed,7);
assert.equal(q.combine([]).resultMetrics.coverage,null);
console.log('PASS: explicit completed results, conflicts, unknown winners, weighted coverage and empty scope');

const priceSample=q.summarize({matches:[{prices:[1.1,1.15],priceInfo:{}},{prices:[1.16,3.01],priceInfo:{}},{prices:[1.3,2]},{prices:[1,2],priceInfo:{}},{prices:[null,null]}]},'football');
const priceExtra=q.summarize({matches:[{prices:[2,2]}]},'snooker'),priceTotal=q.combine([priceSample,priceExtra]).priceRanges;
assert.equal(priceTotal.a.valid,2);assert.equal(priceTotal.b.valid,3);
assert.equal(priceTotal.a.unverified,1);assert.equal(priceTotal.a.missing,2);assert.equal(priceTotal.a.unsupported,1);
for(const side of [priceTotal.a,priceTotal.b]){assert.equal(side.bands.reduce((n,x)=>n+x,0),side.valid);assert.equal(side.valid+side.missing+side.unverified+side.unsupported,6)}
assert.equal(q.priceBand(1.15),1);assert.equal(q.priceBand(1.15001),2);assert.equal(q.priceBand(1),-1);assert.equal(q.priceBand(Infinity),-1);
assert.equal(q.rangeRows(priceTotal)[0].aPct,50);assert.equal(q.rangeRows(q.combine([]).priceRanges)[0].aPct,null);
console.log('PASS: price band boundaries, A/B denominators, missing/unverified/unsupported audit and reconciliation');

const targetRows=Array.from({length:10},(_,i)=>({id:'m'+i,status:i<5?'completed':'scheduled',winner:i<4?1:null,prices:i<8?[1.5,2]:[null,2],priceInfo:{}}));
const targetDoc=q.summarize({matches:targetRows},'football');
const target=(value=targetDoc,indexed=10)=>q.coverageTargets([{id:'football',value}],[{id:'football',matches:indexed}])[0];
const goal=target();
assert.equal(goal.state,'checked');
assert.equal(goal.oddsPct,80);assert.equal(goal.oddsGap,1);assert.equal(goal.oddsTarget,'below');
assert.equal(goal.resultPct,80);assert.equal(goal.resultGap,1);
const met=target(q.summarize({matches:targetRows.map((m,i)=>({...m,prices:i<9?[1.5,2]:m.prices,winner:i<5?1:null}))},'football'));
assert.equal(met.oddsTarget,'met');assert.equal(met.oddsGap,0);assert.equal(met.resultTarget,'met');
assert.equal(target(targetDoc,11).state,'count_mismatch');assert.equal(target(targetDoc,11).oddsGap,null);
assert.equal(target(targetDoc,null).state,'index_unknown');
assert.equal(target(q.summarize({matches:[]},'football'),0).state,'empty');
assert.equal(target(q.summarize({matches:[]},'football'),0).oddsGap,null);
const dup=q.summarize({matches:[targetRows[0],targetRows[0]]},'football');
assert.equal(target(dup,2).duplicateIds,1);assert.equal(target(dup,2).state,'identity_issue');
const missing=q.summarize({matches:[{...targetRows[0],id:null}]},'football');
assert.equal(target(missing,1).missingIds,1);assert.equal(target(missing,1).oddsGap,null);
assert.equal(target({...targetDoc,eligible:9}).state,'invalid_snapshot');
assert.equal(target({...targetDoc,resultMetrics:{completed:2,confirmed:3}}).state,'invalid_snapshot');
assert.equal(q.coverageTargets([],[]).length,10);
for(const id of ['beachvolleyball','baseball','hockey','americanfootball','tabletennis']){
 const day='2026-12-26';
 assert.equal(q.snapshotPath(id,day),'sports-extra/'+id+'/'+day+'.json.gz');
 const value=q.summarize({matches:targetRows},id);
 const record=q.coverageTargets([{id,value}],[{id,matches:targetRows.length}]).find(r=>r.id===id);
 assert.equal(record.state,'checked');assert.equal(record.resultGap,1);
 assert.equal(record.oddsGap,null);assert.equal(record.oddsPct,null);
}
assert.ok(q.coverageTargets([],[]).every(r=>r.state==='load_failed'&&r.oddsGap===null));
const tGoal=q.coverageTargets([{id:'tennis',value:tennis}],[{id:'tennis',matches:1}]).find(r=>r.id==='tennis');
assert.equal(tGoal.oddsTarget,'met');assert.equal(tGoal.resultGap,null);
console.log('PASS: ten-sport targets, exact 90% boundary, rounded gaps, count mismatch, missing/duplicate IDs and empty/failed data');

const samplePrice={book:'book',market:'1x2',prices:[1.6,4.2,3.6],provider:'board',source:'https://example.org',checkedAt:'2026-12-11T00:30:00Z'};
assert.equal(q.supported.length,19);
const sampleDay=q.dailyExtra({sport:'futsal',matches:[{date:'2026-12-11',winner:'a',status:'completed',quotes:[samplePrice]},{date:'2026-12-10'}]},'futsal','2026-12-11');
assert.deepEqual(sampleDay.matches[0].prices,[1.6,3.6]);
assert.equal(q.summarize(sampleDay,'futsal').results.a,1);
assert.equal(q.summarize(sampleDay,'futsal').prices.both,1);
assert.equal(sampleDay.matches.length,1);
assert.throws(()=>q.dailyExtra({sport:'futsal',matches:[]},'cricket','2026-12-11'));
console.log('PASS supplementary results, day and A/B price projection');
