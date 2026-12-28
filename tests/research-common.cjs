'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const P=require('../dist/research-player-core');
const K=require('../dist/research-common-core');
function game(date,id='o1',score=[1,0],extra={}){
 const r={date:'2025-01-'+String(date).padStart(2,'0'),ak:'p',bk:id,a:'P',b:'Opponent',id:'x'+date,
  score,outcome:null,discipline:'teams',provider:'source',periods:[[1,0],[0,0]],home:'a',quotes:[],...extra};
 return P.orient(r,'p','football');
}
test('common opponents always use latest observation, never the best score or nearest date',()=>{
 const A=[game(1),game(15,'o1',[0,1]),game(3,'o2')],B=[game(2),game(1,'o2',[0,0])];
 const x=K.compare(A,B);
 assert.deepEqual([x.full[0].n,x.full[0].w,x.raw[0].w,x.raw[1].d,x.paired.length],[3,2,1,1,2]);
 assert.equal(x.paired[0].items[0][0],A[1]);
 const y=K.compare(A,B,{days:3});
 assert.deepEqual([y.paired.length,y.tooFar,y.excluded[0].days],[1,1,13]);
 assert.throws(()=>K.compare(A,B,{days:-2}));
});
test('one vote per opponent differs from one vote per match; point means skip missing scores',()=>{
 const A=[game(1),game(2),game(3,'o2',[0,1]),game(4,'o3',null,{outcome:'d'})];
 const B=[game(2),game(4,'o2'),game(5,'o3')];
 const x=K.compare(A,B,{weight:'equal',days:1});
 assert.deepEqual([x.raw[0].n,x.raw[0].win,x.equal[0].n,x.equal[0].scored],[4,50,3,2]);
 assert.ok(Math.abs(x.shared[0].win-100/3)<1e-8);
 assert.equal(x.shared[0].avg,0.5);
 assert.equal(x.shared[0].draw,x.shared[0].win);
 assert.equal(x.limit,0);
});
test('strict identities keep direct meetings separate and reject name-only, mixed types and cross-provider links',()=>{
 const A=[game(1,'b'),game(2,'x'),game(3,'y'),game(4,'abc'),game(5,'q')];
 const B=[game(1,'p'),game(2,'x',[1,0],{provider:'other'}),game(3,'y',[1,0],{discipline:'other'}),game(4,'def'),game(6,'q')];
 const x=K.compare(A,B,{actor:'p',peer:'b'});
 assert.deepEqual(x.duels.map(a=>a.length),[1,1]);
 assert.equal(x.paired.length,1);assert.equal(x.paired[0].id,'q');
 const empty=K.compare([],[]);
 assert.equal(empty.shared[0].win,null);
 assert.equal(empty.equal[1].avg,null);
});
test('unresolved double-header excluded in latest mode only',()=>{
 const a=game(3),b=game(3,'o1',[0,1]),c=game(4);
 assert.equal(K.compare([a,b],[c]).ambiguous,1);
 assert.equal(K.compare([a,b],[c],{weight:'equal'}).raw[0].n,2);
 a.r.start='2025-01-03T16:00:00+07:00';b.r.start='2025-01-03T10:00:00Z';
 assert.equal(K.last([a,b]),b);
 a.r.start='2025-01-03T17:00:00+07:00';
 assert.equal(K.last([a,b]),null);
});
test('venue, color, surface and opening result are independent splits; cap each side separately',()=>{
 const a=game(4,'x',[1,2],{surface:'CLAY'});
 const b=game(3,'y',[1,0],{home:'b',surface:'HARD',periods:[[0,1],[1,0]]});
 const c=game(2,'z',[2,0],{home:'neutral',periods:[]});
 const d=game(1,'w',[1,1],{periods:[[0,0],[1,1]]});
 const items=[a,b,c,d];
 const v=K.split(items,{mode:'venue',left:'home',right:'away',last:'1'});
 assert.deepEqual(v.available,[2,1]);assert.equal(v.ignored,1);
 assert.deepEqual(v.rows,[[a],[b]]);
 assert.deepEqual(K.split(items,{mode:'surface',left:'CLAY',right:'HARD'}).rows,[[a],[b]]);
 const m=K.split(items,{mode:'start',sport:'football',actor:'p'});
 assert.deepEqual(m.rows,[[a],[b]]);assert.equal(m.ignored,2);
 assert.equal(m.rows[0][0].result,'l');
 a.role='black';b.role='white';
 assert.deepEqual(K.split(items,{mode:'color',left:'white',right:'black'}).rows,[[b],[a]]);
 assert.throws(()=>K.split(items,{mode:'venue',left:'home',right:'home'}));
});
test('all 19 sports support non-overlapping time and dual-profile comparisons',()=>{
 const items=[game(29),game(26),game(10),game(1)];
 const bounds=K.dates(items);
 assert.equal(K.dates([items[0]]),null);
 assert.equal(P.sports.length,19);
 for(const sport of P.sports){
  const v=K.split(items,{mode:'dates',bounds,sport});
  assert.deepEqual(v.available,[2,2]);
  assert.equal(K.compare(...v.rows).paired.length,1);
  const x=K.split(items,{mode:'profiles',sport,last:1},[items[1]]);
  assert.deepEqual(x.rows,[[items[0]],[items[1]]]);
 }
 assert.throws(()=>K.split(items,{mode:'dates',bounds:[bounds[0],bounds[2],bounds[2],bounds[3]]}));
 assert.throws(()=>K.split(items,{mode:'dates',bounds:['2025-02-30',...bounds.slice(1)]}));
 assert.throws(()=>K.split(items,{mode:'start',sport:'boxing'}));
});
