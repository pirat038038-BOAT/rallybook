'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
const C=require('../dist/research-deep-core');
const P=require('../dist/research-player-core');
const X=require('../dist/research-player-extra');
const M=require('../dist/research-situations-racket');

function entry(sport,score,periods=[],reverse=false){
 const r={ak:'a',bk:'b',a:'A',b:'B',score,periods,quotes:[]};
 const player={id:reverse?'b':'a',rows:[r]};
 return P.study(player,sport,{period:'ft'}).selected[0];
}
function evaluate(sport,slug,...args){
 const e=entry(sport,...args);
 return M.rules(sport).find(r=>r.id===sport+'-'+slug).evaluate(e);
}

test('Distinct Thai definitions return null on absent, tied or inconsistent full-match scores',()=>{
 const keys=new Set();
 assert.deepEqual(M.rules('unknown'),[]);
 const browser={};
 require('node:vm').runInNewContext(fs.readFileSync(__dirname+'/../dist/research-situations-racket.js','utf8'),browser);
 assert.deepEqual(Array.from(browser.ResearchSituationsRacket.sports),M.sports);
 for(const sport of M.sports){
  const rules=M.rules(sport);
  assert.ok(rules.length>=5&&rules.length<=8);
  for(const rule of rules){
   assert.match(rule.id,/^[a-z]+(?:-[a-z]+)+$/);
   assert.ok(!keys.has(rule.id));keys.add(rule.id);
   for(const field of ['title','basis','detail'])assert.match(rule[field],/[ก-๙]/);
   for(const input of [null,{}, {r:{},sc:[1,1],result:'d'}, {r:{},sc:[-1,2],result:'l'},
       {r:{},sc:[3,1],result:'l'}, {r:{score:[3,0]},sc:[2,0],result:'w',x:{flip:false}}]){
    assert.equal(rule.evaluate(input),null,rule.id);
   }
  }
 }
});

test('Tennis counts the first 7–6 from either side once and never mixes tie-break points with games',()=>{
 const ask=(key,ps,b)=>evaluate('tennis',key,[2,1],ps,b);
 const p=[[6,7],[7,6],[6,0]];
 assert.equal(ask('seven-six',p),true);
 assert.equal(ask('first-seven-six',p),false);
 assert.equal(ask('first-seven-six',p,true),true);
 assert.equal(ask('bagel',p),true);
 assert.equal(ask('comeback',p),true);
 assert.equal(ask('comeback',p,true),null);
 assert.equal(ask('hold-lead',p,true),false);
 assert.equal(ask('fewer-games',[[7,6],[0,6],[7,6]]),true);
 assert.equal(ask('fewer-games',[[6,4],[2,6],[10,8]]),null);
 assert.equal(ask('seven-six',[[6,4],[2,6],[10,8]]),false);
 assert.equal(evaluate('tennis','split',[3,1]),true);
 assert.equal(evaluate('tennis','narrow-win',[3,1]),null);
 assert.equal(evaluate('tennis','narrow-win',[3,2]),true);
});

test('Badminton recognizes the 30–29 cap and excludes incomplete periods without dropping the final',()=>{
 const p=[[30,29],[15,21],[21,19]];
 assert.equal(evaluate('badminton','first-tight',[2,1],p),true);
 assert.equal(evaluate('badminton','first-tight',[2,1],p,true),false);
 assert.equal(evaluate('badminton','lower-total',[2,1],p),true);
 assert.equal(evaluate('badminton','lower-total',[2,1],p,true),null);
 assert.equal(evaluate('badminton','three',[2,1],[]),true);
 for(const invalid of [[],[[21,10]],[[31,29],[21,10]],[[21,20],[21,18]],[[21,19],[18,21]]]){
  assert.equal(evaluate('badminton','twenty-all',[2,0],invalid),null);
 }
 assert.equal(evaluate('badminton','twenty-all',[2,0],[[21,19],[21,18]]),false);
});

test('Table tennis distinguishes comeback, deuce and a run of three consecutive games',()=>{
 const p=[[11,8],[13,11],[8,11],[10,12],[4,11]];
 for(const key of ['down-two','three-straight','comeback']){
  assert.equal(evaluate('tabletennis',key,[2,3],p,true),true,key);
 }
 assert.equal(evaluate('tabletennis','first-tight',[2,3],p,true),false);
 assert.equal(evaluate('tabletennis','down-two',[2,3],p),null);
 assert.equal(evaluate('tabletennis','narrow',[4,3]),true);
 assert.equal(evaluate('tabletennis','narrow',[3,1]),false);
 assert.equal(evaluate('tabletennis','down-two',[2,1],[[11,7],[7,11],[11,8]]),null);
});

test('Indoor and beach volleyball have different opening and last set thresholds',()=>{
 const p=[[25,22],[25,18],[23,25],[19,25],[14,16]];
 assert.equal(evaluate('volleyball','five',[2,1]),null);
 assert.equal(evaluate('volleyball','five',[3,0]),false);
 assert.equal(evaluate('volleyball','fifth-win',[2,3],[],true),true);
 assert.equal(evaluate('volleyball','reverse-sweep',[2,3],p,true),true);
 assert.equal(evaluate('volleyball','sweep-lead',[2,3],p),false);
 assert.equal(evaluate('volleyball','first-tight',[2,3],p),false);
 assert.equal(evaluate('volleyball','one-all',[2,3],p),null);
 assert.equal(evaluate('volleyball','first-tight',[3,0],[[25,21],[25,21],[25,19]]),null);
 assert.equal(evaluate('volleyball','first-tight',[2,1],[[25,21],[19,25],[16,14]]),true);
 const beach=[[21,19],[18,21],[16,14]];
 assert.equal(evaluate('beachvolleyball','first-tight',[2,1],beach),true);
 assert.equal(evaluate('beachvolleyball','tight-third',[2,1],beach,true),false);
 assert.equal(evaluate('beachvolleyball','close-opening',[2,1],beach),true);
 assert.equal(evaluate('beachvolleyball','tight-third',[2,0],beach.slice(0,2)),null);
 assert.equal(evaluate('beachvolleyball','first-tight',[2,1],[[21,17],[18,21],[15,14]]),null);
});

test('Snooker excludes single frames from multi-frame margins and scoreless records from frame-point rates',()=>{
 assert.equal(evaluate('snooker','one-frame',[1,0]),true);
 assert.equal(evaluate('snooker','narrow',[1,0]),null);
 assert.equal(evaluate('snooker','whitewash',[1,0]),null);
 assert.equal(evaluate('snooker','hundred',[4,0]),null);
 assert.equal(evaluate('snooker','whitewash',[4,0]),true);
 assert.equal(evaluate('snooker','long-win',[5,4],[],true),false);
 const p=[[87,6],[63,70],[11,100]];
 assert.equal(evaluate('snooker','hundred',[1,2],p),false);
 assert.equal(evaluate('snooker','hundred',[1,2],p,true),true);
 assert.equal(evaluate('snooker','first-close',[1,2],p,true),true);
 assert.equal(evaluate('snooker','comeback',[1,2],p,true),true);
 assert.equal(evaluate('snooker','comeback',[1,2],p.slice().reverse(),true),null);
 assert.deepEqual(p,[[87,6],[63,70],[11,100]]);
});

test('Every question has hits and misses on the published archives in full-match orientation',()=>{
 for(const sport of M.sports){
  const name=sport==='snooker'?'center-feeds/EX-snooker':'research-data/deep-'+sport;
  const raw=JSON.parse(gunzipSync(fs.readFileSync(__dirname+'/../dist/'+name+'.json.gz')));
  const d=sport==='snooker'?X.adapt(raw,sport,Date.parse(raw.checkedAt)):C.normalize(raw,sport);
  const rules=M.rules(sport);
  const counts=rules.map(()=>[0,0]);
  for(const r of d.rows){
   for(const id of [r.ak,r.bk]){
    const e=P.study({id,rows:[r]},sport,{period:'ft'}).selected[0];
    for(let i=0;i<rules.length;i++){
     const observed=rules[i].evaluate(e);
     if(observed===null)continue;
     assert.equal(typeof observed,'boolean',rules[i].id);
     counts[i][+observed]++;
    }
   }
  }
  for(let i=0;i<rules.length;i++){
   assert.ok(counts[i].every(n=>n>0),rules[i].id);
  }
  assert.ok(counts[0][0]+counts[0][1]>=d.rows.length,sport);
 }
});
