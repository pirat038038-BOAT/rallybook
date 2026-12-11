const assert=require('node:assert/strict');
const {summarize,aggregate,detailSummary,detailPath,pathFor,makeSummaryCache}=require('../dist/sport-center-dashboard.js');
async function run(){
 const dates={'2026-12-01':{matches:0,tournaments:0},'2026-12-02':{matches:5,tournaments:2,checkedAt:'2026-12-02T08:00:00Z'},'2026-12-04':{matches:3}};
 const root={dates},now=Date.parse('2026-12-02T08:30:00Z');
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
 console.log('PASS: dashboard summary, all 12 sport adapters, periods, missing values, snapshot checks, cache');
}
run().catch(e=>{console.error(e);process.exitCode=1});
