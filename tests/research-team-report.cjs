'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const T=require('../dist/research-team-report');
const start='2025-01-01T12:00:00Z',at='2025-01-01T11:30:00Z';
const quote=(price,extra={})=>({market:'1x2',period:'ft',at,phase:'snapshot',book:'Common',line:null,prices:[price,3,3.5],...extra});
const row=(id,extra={})=>({id,a:'Team',b:'Other',ak:'a',bk:'b',home:id%2?'b':'a',score:[2,1],
 periods:[[1,0],[1,1]],season:id<10?'2025':'2024',quotes:[],start,...extra});
const run=(rows,extra={})=>T.study(rows,'a','football',{venue:'',threshold:1.5,metric:'for',last:5,
 odds:{market:'1x2'},...extra});
const ids=g=>g.list.map(e=>e.x.r.id);
test('Each venue has its own most recent matches. Other teams and unknown sides stay out of home and away',()=>{
 const rows=[row(-2,{home:'neutral'}),row(-1,{home:'unknown'}),row(33,{ak:'x'}),...Array.from({length:30},(_,i)=>row(i))];
 const {venueGroups,active,trends}=run(rows);
 assert.deepEqual(venueGroups.map(ids),[[-2,-1,0,1,2],[0,2,4,6,8],[1,3,5,7,9],[-2],[-1]]);
 assert.deepEqual(trends.map(g=>g.stats.n),[5,10,15,20,25,32]);
 assert.equal(active.stats.n,5);
 const away=run(rows,{last:20,venue:'away'});
 assert.equal(away.active.stats.n,15);
 assert.deepEqual(away.trends.map(g=>g.stats.n),[5,10,15,15,15,15]);
 assert.deepEqual(run(rows,{last:'',venue:'neutral'}).active.stats.n,1);
});
test('Oriented W/D/L, goal means and ties on the scoring line use available scores only',()=>{
 const rows=[row(1,{ak:'b',bk:'a'}),row(2,{score:[1,1]}),row(3),row(4,{score:[0,0],periods:[]})];
 const {stats:s}=run(rows,{threshold:1}).active;
 assert.deepEqual([s.n,s.w,s.d,s.l,s.over,s.equal,s.under],[4,1,2,1,1,2,1]);
 assert.deepEqual([s.made,s.allowed,s.forAvg,s.againstAvg,s.totalAvg,s.min,s.max],[4,4,1,1,2,0,2]);
 const h=run(rows,{period:'h1',threshold:0,metric:'against'});
 assert.equal(h.missing,1);
 assert.equal(h.active.stats.n,3);
 assert.equal(h.active.stats.over,1);
 assert.equal(h.active.stats.equal,2);
 const empty=run(rows,{priced:true}).active.stats;
 assert.deepEqual([empty.n,empty.forAvg,empty.min,empty.meanPrice],[0,null,null,null]);
});
test('Price conditions run before N. Decimal bounds are inclusive, band upper edge is exclusive',()=>{
 const rows=[row(0),...[1.6,1.75,2,2.1,2.25,2.5,2.6].map((v,i)=>row(i+1,{quotes:[quote(v),quote(v,{book:'B'})]}))];
 const odds={market:'1x2',minPrice:1.75,maxPrice:2.5};
 const data=run(rows,{odds,priced:true,last:3});
 assert.deepEqual([data.matched,data.total,data.available],[5,5,8]);
 assert.deepEqual(ids(data.active),[2,3,4]);
 assert.deepEqual(ids(run(rows,{odds,priced:false,last:3}).active),[0,1,2]);
 const list=data.trends.at(-1).list;
 const bands=T.groups(list,'price','0.25');
 assert.deepEqual(bands.map(g=>[g.lo,g.hi,ids(g)]),[[1.75,2,[2]],[2,2.25,[3,4]],[2.25,2.5,[5]],[2.5,2.75,[6]]]);
 for(const key of ['venue','role','season','league','price'])
  assert.equal(T.groups(list,key,'exact').reduce((sum,g)=>sum+g.stats.n,0),5);
 assert.equal(run([row(1,{start:null,quotes:[quote(1.9)]})]).matched,0);
});
test('Handicap results differ from wins in play. Moneyline draws are recorded but ungraded',()=>{
 const ah=quote(1.9,{market:'ah',line:-1.25,prices:[1.9,1.95]});
 const rows=[row(1,{quotes:[ah]}),row(2,{quotes:[ah],score:[3,1]})];
 const data=run(rows,{odds:{market:'ah'}});
 const s=data.active.stats;
 assert.deepEqual([s.n,s.w,s.W,s.HL,s.graded],[2,2,1,1,2]);
 assert.equal(T.groups(data.priced,'line')[0].key,-1.25);
 const ml=quote(1.7,{market:'ml',prices:[1.7,2]});
 const draw=run([row(3,{quotes:[ml],score:[1,1]})],{odds:{market:'ml'},priced:true}).active.stats;
 assert.deepEqual([draw.d,draw.priced,draw.graded,draw.P],[1,1,0,0]);
});
test('Scoring in points never changes a win by sets',()=>{
 const rows=[row(1,{score:[3,2],periods:[[25,23],[10,25],[25,23],[10,25],[15,13]]})];
 const {stats:s}=T.study(rows,'a','volleyball',{venue:'',metric:'total',unit:'POINTS',threshold:194}).active;
 assert.deepEqual([s.n,s.w,s.made,s.allowed,s.totalAvg,s.equal],[1,1,85,109,194,1]);
});
