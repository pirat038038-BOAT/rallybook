'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const S=require('../dist/research-situations'),P=require('../dist/research-player-core');
test('Every research sport has distinct, described situation rules',()=>{
 assert.equal(P.sports.length,19);
 for(const sport of P.sports){
  const defs=S.rules(sport);
  assert.ok(defs.length>=4,sport);
  assert.equal(new Set(defs.map(d=>d.id)).size,defs.length,sport);
  for(const rule of defs){
   assert.match(rule.id,/^[a-z0-9][a-z0-9-]*$/i);
   for(const key of ['title','basis','detail'])assert.ok(rule[key]?.trim(),sport+' '+rule.id+' '+key);
   assert.equal(typeof rule.evaluate,'function');
  }
 }
 assert.deepEqual(S.rules('other'),[]);
});
test('Eligibility, evidence and score interval keep missing observations separate',()=>{
 const rule={evaluate:e=>e.value};
 const list=[true,null,false,true,undefined].map(value=>({value}));
 const count=S.count(list,rule);
 assert.deepEqual(count.base,[list[0],list[2],list[3]]);
 assert.deepEqual(count.hit,[list[0],list[3]]);
 assert.deepEqual(count.miss,[list[2]]);
 assert.equal(count.total,5);
 assert.equal(S.interval(0,0),null);
 assert.deepEqual(S.interval(5,10).map(v=>Math.round(v*1000)),[237,763]);
 assert.equal(S.interval(0,10)[0],0);
 assert.equal(S.interval(10,10)[1],1);
});
test('A second condition selects only proven hits after applying the main filters',()=>{
 const sport='tennis',rules=S.rules(sport);
 const list=[[[6,3],[6,3]],[[4,6],[7,5],[6,3]],[[7,6],[2,6],[2,6]],[[6,4],[3,6],[6,4]]]
  .map((periods,i)=>({r:{id:String(i),periods,surface:i%2?'HARD':'CLAY'},sc:i===2?[1,2]:[2,periods.length-2],x:{flip:false},result:i===2?'l':'w'}));
 for(const focus of rules)for(const given of rules){
  if(focus===given)continue;
  const a=S.analyze(sport,list,focus.id,given.id);
  const expected=list.filter(e=>given.evaluate(e)===true);
  assert.deepEqual(a.sample,expected);
  assert.deepEqual(a.focus.hit,expected.filter(e=>focus.evaluate(e)===true));
  assert.equal(a.overview.length,rules.length-1);
  const groups=S.breakdown(a,'surface');
  assert.equal(groups.reduce((sum,c)=>sum+c.base.length,0),a.focus.base.length);
 }
 const a=S.analyze(sport,[...list,...list,...list],'unknown','unknown');
 assert.equal(a.given,undefined);
 assert.deepEqual(S.breakdown(a,'recent5').map(c=>c.total),[5,5,2]);
 assert.equal(S.breakdown(a,'prices').length,0);
});
test('The peer comparison and detail view respect the same sample cutoff and orientation',()=>{
 const rules=S.rules('football'),def=rules.find(r=>r.id==='football-both-score');
 const rows=[[1,1],[2,1],[0,1],[3,1]].map(score=>({score,ak:'A',bk:'B',a:'Home',b:'Away',quotes:[],periods:[]}));
 const p={rows,id:'B'},q={last:'3',period:'ft'};
 const result=S.peer(p,'football',q,def,null);
 assert.deepEqual(result,{p,total:3,n:3,k:2});
 assert.deepEqual(S.peer(p,'football',q,def,rules[0]),{p,total:3,n:1,k:0});
 assert.equal(S.peer(p,'football',q,rules.find(r=>r.id==='football-hold-half'),null),null);
});
