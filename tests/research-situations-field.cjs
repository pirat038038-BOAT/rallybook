'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const {gunzipSync}=require('node:zlib');
const F=require('../dist/research-situations-field');
const C=require('../dist/research-deep-core');
const E=require('../dist/research-player-extra');
const P=require('../dist/research-player-core');

const sports=['football','futsal','handball','basketball','americanfootball','hockey','rugby','baseball'];
const dist=path.resolve(__dirname,'../dist');
const rules=Object.fromEntries(sports.map(s=>[s,new Map(F.rules(s).map(r=>[r.id.slice(s.length+1),r]))]));
const sum=parts=>parts.reduce(([a,b],[x,y])=>[a+x,b+y],[0,0]);
function sides(s,parts,score=sum(parts),outcome){
 const r={ak:'A',bk:'B',a:'Alpha',b:'Beta',score,outcome,periods:parts,home:'unknown',quotes:[]};
 return ['A','B'].map(id=>P.study({id,rows:[r]},s,{period:'ft'}).selected[0]);
}
function expect(s,entries,checks){
 for(const [suffix,expected] of Object.entries(checks)){
  const rule=rules[s].get(suffix);
  assert.ok(rule,s+' '+suffix);
  assert.deepEqual(entries.map(e=>rule.evaluate(e)),expected,rule.id);
 }
}

test('browser and Node exports have the same sport list, unique selectors and Thai explanations',()=>{
 const web={};
 vm.runInNewContext(fs.readFileSync(path.join(dist,'research-situations-field.js'),'utf8'),web);
 assert.deepEqual([...web.ResearchSituationsField.sports],sports);
 assert.deepEqual(F.sports,sports);
 assert.deepEqual(F.rules('tennis'),[]);
 assert.deepEqual(F.rules('__proto__'),[]);
 const ids=new Set();
 for(const s of sports){
  const defs=F.rules(s);
  assert.equal(defs.length,8);
  for(const r of defs){
   assert.match(r.id,/^[a-z][a-z0-9]+(?:-[a-z0-9]+)+$/);
   assert.ok(!ids.has(r.id));ids.add(r.id);
   for(const t of [r.title,r.basis,r.detail])assert.match(t,/[ก-๙]/);
   for(const sc of [null,undefined,[1],[1,'0'],[1,-1],[NaN,2]])assert.equal(r.evaluate({sc,result:'w'}),null);
   for(const e of [null,{}, {sc:[1,0]}, {sc:[1,0],result:'l'}])assert.equal(r.evaluate(e),null);
  }
 }
});

test('football distinguishes a scoreless draw, a blank first half and a comeback',()=>{
 expect('football',sides('football',[[0,0],[0,0]]),{
  shutout:[true,true],'close-win':[null,null],'both-score':[false,false],
  'hold-half':[null,null],'comeback-half':[null,null],'score-after-blank':[false,false]
 });
 expect('football',sides('football',[[0,0],[1,0]]),{'score-after-blank':[true,false],'close-win':[true,false]});
 expect('football',sides('football',[[1,0],[0,2]]),{
  'hold-half':[false,null],'comeback-half':[null,true],'score-after-blank':[null,null],
  'both-halves':[false,false],'three-total':[true,true],'both-score':[true,true]
 });
 expect('football',sides('football',[[1,0],[1,1]]),{'both-halves':[true,false],'hold-half':[true,null]});
});

test('futsal respects an explicit decision after a tied score, without inventing an extra goal',()=>{
 expect('futsal',sides('futsal',[[1,2],[2,1]],[3,3],'w'),{
  'close-win':[null,null],'scored-3':[true,true],'allowed-2':[false,false],
  'seven-total':[false,false],'win-despite-3':[true,false],'hold-half':[null,false],
  'comeback-half':[true,null],'both-halves':[true,true]
 });
 expect('futsal',sides('futsal',[],[5,2]),{
  'seven-total':[true,true],'allowed-2':[true,false],'win-despite-3':[null,false],
  'hold-half':[null,null],'both-halves':[null,null]
 });
});

test('handball separates second-half scoring increases from winning the second half',()=>{
 expect('handball',sides('handball',[[14,17],[17,12]]),{
  'scored-30':[true,false],'close-win':[true,false],'second-half':[true,false],
  'stronger-second':[true,false],'win-despite-30':[null,false],'comeback-half':[true,null]
 });
 expect('handball',sides('handball',[[13,12],[15,16]]),{
  'stronger-second':[false,true],'second-half':[false,true],'hold-half':[false,null],
  'comeback-half':[null,false],'close-win':[null,null]
 });
});

test('basketball supports two halves, ignores overtime for quarter comparisons and includes it in the result',()=>{
 expect('basketball',sides('basketball',[[43,41],[30,42]]),{
  'double-digit':[false,true],'close-win':[null,null],'hold-half':[false,null],'comeback-half':[null,true],
  'fourth':[null,null],'three-quarters':[null,null],'hold-third':[null,null],'comeback-third':[null,null]
 });
 expect('basketball',sides('basketball',[[22,20],[21,20],[18,17],[13,17],[6,6],[8,12]]),{
  fourth:[false,true],'three-quarters':[true,false],'close-win':[false,true],
  'hold-third':[false,null],'comeback-third':[null,true]
 });
 expect('basketball',sides('basketball',[],[86,81]),{'close-win':[true,false]});
 expect('basketball',sides('basketball',[],[86,80]),{'close-win':[null,null]});
});

test('American football applies the eight-point cutoff to the deficit entering Q4 independently of the final margin',()=>{
 expect('americanfootball',sides('americanfootball',[[7,0],[0,3],[7,3],[0,10]]),{
  'comeback-eight':[null,true],'close-win':[false,true],fourth:[false,true],
  'opening-shutout':[true,false],'hold-half':[false,null],'comeback-half':[null,true]
 });
 expect('americanfootball',sides('americanfootball',[[14,3],[3,3],[0,2],[0,16]]),{
  'comeback-eight':[null,null],'scored-24':[false,true],'allowed-17':[false,true]
 });
 expect('americanfootball',sides('americanfootball',[[0,0],[7,7],[0,0],[7,7],[3,0]]),{
  fourth:[false,false],'comeback-eight':[null,null],'hold-half':[null,null]
 });
});

test('hockey uses the first two periods for the checkpoint and exactly period three for its own result',()=>{
 expect('hockey',sides('hockey',[[1,0],[0,2],[1,0],[0,1]]),{
  'opening-goal':[true,false],'hold-second':[null,true],'comeback-second':[false,null],
  third:[true,false],'tied-second':[null,null],'scored-3':[false,true]
 });
 expect('hockey',sides('hockey',[[1,0],[0,1],[1,0]]),{
  'tied-second':[true,false],'hold-second':[null,null],'comeback-second':[null,null]
 });
});

test('rugby uses recorded points without assumptions about tries or the competition format',()=>{
 expect('rugby',sides('rugby',[[10,17],[10,2]]),{
  'scored-20':[true,false],'allowed-14':[false,false],'win-despite-20':[null,false],
  'second-half':[true,false],'both-halves':[true,true],'comeback-half':[true,null]
 });
 expect('rugby',sides('rugby',[],[21,14]),{'close-win':[true,false],'allowed-14':[true,false]});
 expect('rugby',sides('rugby',[],[22,14]),{'close-win':[null,null]});
});

test('baseball requires later innings for a comeback and excludes extra innings from the 7–9 window',()=>{
 const p=[[0,0],[1,0],[0,1],[0,1],[0,0],[1,0],[0,0],[0,0],[0,0],[3,1]];
 expect('baseball',sides('baseball',p),{
  'opening-run':[false,false],'blank-first':[true,true],'hold-five':[null,false],
  'comeback-five':[true,null],'late-runs':[false,false]
 });
 expect('baseball',sides('baseball',p.slice(0,5)),{
  'hold-five':[null,null],'comeback-five':[null,null],'late-runs':[null,null]
 });
 expect('baseball',sides('baseball',[[1,0],...p.slice(1,8)]),{
  'opening-run':[true,false],'late-runs':[null,null],'blank-first':[false,false]
 });
});

test('unverified segments, impossible extra time and missing orientation are excluded, never counted as losses',()=>{
 for(const parts of [
  [[1,0],[1,0],[0,0]],[[1,0],[1,0],[0,0],[0,0],[0,0]],[[1,0],['1',0]],[[3,0],[0,0]]
 ]){
  expect('basketball',sides('basketball',parts,[2,0]),{
   'hold-half':[null,null],'comeback-half':[null,null],fourth:[null,null],'close-win':[true,false]
  });
 }
 const e={sc:[1,0],result:'w',r:{periods:[[1,0],[0,0]]}};
 assert.equal(rules.football.get('hold-half').evaluate(e),null);
});

test('checked-in archive adapters produce a usable primary rule for both orientations of every verified result',()=>{
 for(const s of sports){
  const extra=E.sports.includes(s);
  const file=(extra?'center-feeds/EX-':'research-data/deep-')+s+'.json.gz';
  const raw=JSON.parse(gunzipSync(fs.readFileSync(path.join(dist,file))));
  const {rows}=extra?E.adapt(raw,s):C.normalize(raw,s);
  assert.ok(rows.length,s);
  const [primary]=F.rules(s),close=rules[s].get('close-win');
  for(const r of rows){
   const a=P.orient(r,r.ak,s),b=P.orient(r,r.bk,s);
   assert.equal(typeof primary.evaluate(a),'boolean',s);
   assert.equal(typeof primary.evaluate(b),'boolean',s);
   const winner=close.evaluate(a),other=close.evaluate(b);
   assert.equal(winner===null?null:!winner,other,s);
  }
 }
});
