const test=require('node:test');
const assert=require('node:assert/strict');
const P=require('../dist/research-player-core');
const A=require('../dist/research-study-core');

function fixture(n=46,s='football',fn=()=>({})){
 const rows=Array.from({length:n},(_,i)=>({
  ak:'a',bk:'b',a:'A',b:'B',score:i%2?[1,1]:[2,1],periods:[[0,1],[2,0]],
  quotes:[],provider:'Test',home:['a','b','neutral'][i%3],league:'C',
  date:new Date(Date.UTC(2025,0,1+i)).toISOString().slice(0,10),time:'',id:String(i),...fn(i)
 })).reverse();
 const bank=P.build(rows,s)[0],p=bank.players.get('a');
 return {bank,p,rows,d:P.study(p,s,{last:5}),all:P.study(p,s,{})};
}
test('compare two non-overlapping windows, including a partial last window',()=>{
 const {p,d}=fixture(12);
 const r=A.compare('recent',p,'football',{},d,10);
 assert.deepEqual([r.a.n,r.b.n,r.overlap,r.difference],[10,2,0,0]);
 assert.equal(r.a.rate,50);
 assert.ok(r.a.interval[0]<50&&r.a.interval[1]>50);
 assert.ok(Math.abs(r.a.volatility-Math.sqrt(2.5/9))<1e-10);
 assert.throws(()=>A.compare('recent',p,'football',{},d,3));
 assert.deepEqual(A.pair(d.selected,d.all).overlap,5);
});
test('venue and color comparisons exclude unmarked games and count from the selected perspective',()=>{
 const {p,d}=fixture(12);
 const r=A.compare('venue',p,'football',{last:5,role:'neutral'},d,5);
 assert.deepEqual([r.a.n,r.b.n,r.overlap],[4,4,0]);
 const c=fixture(6,'chess',i=>({sideA:i%2?'white':'black',sideB:i%2?'black':'white'}));
 const x=A.compare('color',c.p,'chess',{},c.d,5);
 assert.deepEqual([x.a.w,x.b.w,x.difference],[0,3,-100]);
});
test('compare halves only where both exist, excluding missing observations',()=>{
 const {p,d}=fixture(5,'football',i=>({periods:i?[[0,1],[2,0]]:[[1,0]]}));
 const r=A.compare('halves',p,'football',{},d,5);
 assert.deepEqual([r.a.l,r.b.w,r.overlap,r.a.n,r.b.n],[4,4,4,4,4]);
 assert.deepEqual([r.a.min,r.b.max],[1,2]);
});
test('context never looks ahead and treats multiple games on one date as unknown rest',()=>{
 const {bank,p,all}=fixture(9,'football',i=>i===8?{date:'2025-01-08'}:{});
 const c=A.context(p,bank,'football',all.selected);
 assert.deepEqual(c.rest.map(x=>x.n),[6,0,0,3]);
 assert.deepEqual(c.strength.map(x=>x.n),[4,0,0,5]);
 assert.deepEqual([c.recovery.w,c.hold.n],[5,0]);
 assert.equal(A.priorForm(p,'football','2025-01-08'),4/7);
 assert.equal(A.priorForm(p,'football','2025-01-05'),null);
});
test('walk-forward excludes all same-day entries, calibrates and preserves earlier predictions',()=>{
 const {all}=fixture(46,'football',i=>i===21?{date:'2025-01-21'}:{});
 const t=A.validate(all.selected);
 assert.equal(t.records.length,26);
 assert.equal(t.calibration.reduce((sum,b)=>sum+b.n,0),26);
 assert.equal(t.records[0].n,20);
 assert.equal(t.records[1].n,20);
 assert.equal(t.records[1].prediction,0.5);
 assert.ok(Number.isFinite(t.change));
 const subset=A.validate(all.selected.slice(2));
 assert.deepEqual(subset.records,t.records.slice(0,-2));
 assert.equal(A.validate(all.selected.slice(0,20)).loss,null);
});
test('thresholds distinguish zero wins from missing data',()=>{
 const {all}=fixture(2);
 const rule={metric:'wins',limit:0,direction:'under'};
 assert.equal(A.evaluate(rule,A.describe([])),null);
 assert.equal(A.evaluate(rule,A.describe([all.selected[0]])),true);
 assert.equal(A.evaluate(rule,A.describe(all.selected)),false);
 assert.equal(A.describe([]).interval,null);
});
