const assert=require('node:assert/strict');
const {summarize,aggregate,detailSummary,detailPath,pathFor,makeSummaryCache}=require('../dist/sport-center-dashboard.js');
const home=require('../dist/sports-home-dashboard.js');
async function run(){
 await require('./check-home-rollover.cjs')();
 const dates={'2026-12-01':{matches:0,tournaments:0},'2026-12-02':{matches:5,tournaments:2,checkedAt:'2026-12-02T08:00:00Z'},'2026-12-04':{matches:3}};
 const root={dates},now=Date.parse('2026-12-02T08:30:00Z');
 // Main-sport navigation and daily source storage have different groupings.
 const fromExtra=['beachvolleyball','baseball','hockey','americanfootball','tabletennis'];
 const date='2026-12-02',feeds={tennis:root,extra:{sports:Object.fromEntries([...fromExtra,'snooker'].map(id=>[id,root]))}};
 const summary=home.withCatalogDays(feeds,{baseball:{[date]:{total:16,competitions:4},invalid:{total:100}}});
 const projected=home.trend(summary,date,date,'day','matches','main')[0];
 assert.equal(projected.value,41);
 assert.deepEqual(Object.keys(summary.extra.sports.baseball.dates),[date]);
 assert.equal(summary.extra.sports.baseball.dates[date].tournaments,4);
 const main=home.compareSports(feeds,date,date,'matches','main');
 assert.equal(main.length,10);
 for(const id of [...fromExtra,'tennis'])assert.equal(main.find(r=>r.id===id).value,5);
 const extra=home.compareSports(feeds,date,date,'matches','extra');
 assert.deepEqual(extra.map(r=>r.id).sort(),['boxing', 'chess', 'cricket', 'futsal', 'handball', 'mma', 'muaythai', 'rugby', 'snooker']);
 const mainDay=home.trend(feeds,date,date,'day','matches','main')[0];
 assert.deepEqual([mainDay.expected,mainDay.known,mainDay.value],[10,6,30]);
 const extraDay=home.trend(feeds,date,date,'day','matches','extra')[0];
 assert.deepEqual([extraDay.expected,extraDay.known,extraDay.value],[9,1,5]);
 const s=summarize(root,'tennis','2026-12-02',now);
 assert.equal(s.matches,5);assert.equal(s.previous.matches,0);assert.equal(s.future.matches,3);assert.equal(s.stale,false);
 assert.equal(summarize(root,'tennis','2026-12-03',now).matches,null);
 assert.equal(summarize(root,'tennis','2026-12-02',now+3600000).stale,true);
 for(const period of ['day','week','month','year']){
  const rows=aggregate(root,'tennis','2026-12-01','2026-12-04',period,'matches');
  assert.equal(rows.reduce((n,g)=>n+(g.value??0),0),8);
  assert.equal(rows.reduce((n,g)=>n+g.known,0),3);
  assert.equal(rows.reduce((n,g)=>n+g.days,0),4);
 }
 for(const id of ['football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']){
  assert.ok(pathFor(id));assert.ok(detailPath(id,'2026-12-02'));assert.equal(summarize({sports:{[id]:root}},id,'2026-12-02',now).matches,5);
 }
 assert.equal(pathFor('chess'),null);assert.equal(detailPath('tennis','2026-02-30'),null);
 const m=detailSummary({matches:[{id:'1',a:'A',b:'B',competition:'L',status:'completed'},{id:'1',a:'A',b:'',competition:'L',status:'scheduled'}]},'football');
 assert.equal(m.rows,2);assert.equal(m.duplicateIds,1);assert.equal(m.missingSides,1);assert.equal(m.completed,1);
 assert.equal(detailSummary({matches:[['x','10:00','e','a','b','live']]},'tennis').live,1);
 assert.throws(()=>detailSummary({matches:[null]},'football'));
 let clock=1000,calls=0;const cache=makeSummaryCache(2,120,()=>clock),load=async()=>++calls;
 await Promise.all([cache.get('a',load),cache.get('a',load)]);assert.equal(calls,1);
 assert.equal((await cache.get('a',load)).cached,true);clock+=121;
 assert.equal((await cache.get('a',load)).value,2);assert.equal((await cache.get('a',load,true)).value,3);
 await cache.get('b',load);await cache.get('c',load);assert.equal((await cache.get('a',load)).cached,false);
 await assert.rejects(cache.get('bad',()=>Promise.reject(Error('bad'))));assert.equal((await cache.get('bad',()=>7)).value,7);
 console.log('PASS: dashboard summary, 19 sports and legacy adapters, periods, missing values, snapshot checks, cache');
}
run().catch(e=>{console.error(e);process.exitCode=1});
