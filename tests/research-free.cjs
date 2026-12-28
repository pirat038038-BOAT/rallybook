'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const R=require('../dist/research-prematch'),A=require('../dist/research-archive');
const K=require('../dist/research-specific-core'),P=require('../dist/research-player-core');
const w={};
for(const file of ['research-archive-index','research-free-status'])
 vm.runInNewContext(fs.readFileSync(path.resolve(__dirname,'../dist/'+file+'.js'),'utf8'),{window:w});

test('every sport has verified no-key packs with health and separate price stages',()=>{
 const health=w.ResearchFreeStatus.packs,seen=new Set();
 for(const s of P.sports){
  const entries=w.ResearchArchiveIndex[s].filter(e=>Object.hasOwn(health,e.pack+'-'+s));
  assert.ok(entries.length,s);
  for(const e of entries){
   const key=e.pack+'-'+s;
   const status=health[key];seen.add(key);
   assert.match(status.checked,/^\d{4}-\d{2}-\d{2}$/);
   assert.ok(status.lastOK<=status.checked);
   assert.ok(e.n>0&&e.reported<=e.paired&&e.paired<=e.priced&&e.priced<=e.n&&e.details<=e.n);
   if(e.observations)assert.ok(e.observedTeam&&e.stages.includes('archiveFirst')&&e.stages.includes('archiveLast'));
   if(e.reported)assert.ok(e.pairMarkets.length&&e.pairedCount>0);
   const q=w.ResearchArchiveQuality[s].packs.find(p=>p.pack===e.pack);
   assert.equal(q.invalid+q.duplicates+q.badPeriods+q.badQuotes,0,key);
  }
 }
 assert.deepEqual([...seen].sort(),Object.keys(health).sort());
});

const game={id:'t',provider:'Test',a:'A',b:'B',ak:'a',bk:'b',score:[3,1],periods:[],league:'League',date:'2025-01-10',start:'2025-01-10T12:00:00Z',home:'a',historical:true};
const q=(phase,h,prices)=>({phase,prices,at:null,period:'ft',market:'1x2',book:'Test',observedAt:'2025-01-10T'+h+':00:00Z'});
test('first/last require two distinct pre-match instants. No fallback to an official opening or close',()=>{
 const first=q('archiveFirst','09',[1.8,3.1,3.9]),last=q('archiveLast','11',[1.7,3.2,4.2]);
 function pick(quotes){
  const doc=A.normalize({sport:'football',sources:[],rows:[{...game,quotes}]},'football');
  const e=P.orient(doc.rows[0],'b','football');
  const opts={market:'1x2',period:'ft',phase:'archiveFirst',index:0};
  e.quote=A.select(e,'football',opts);
  return A.movement(e,'football',opts);
 }
 assert.deepEqual(pick([first,last]),[3.9,4.2]);
 for(const patch of [{observedAt:first.observedAt},{book:'Other'},{phase:'archiveClose'},{observedAt:game.start},{observedAt:'bad'}])
  assert.equal(pick([first,{...last,...patch}]),null);
});
test('away measurements use the correct side, missing values stay unreported',()=>{
 const game2={...game,stats:{Shots:[20,5],Target:[6,3],Fouls:[9,7]}};
 const e=P.orient(game2,'b','football');
 const result=K.analyze('football',[e],item=>R.lookup(null,item,'football',{}));
 const metric=label=>result.metrics.find(m=>m.label===label);
 assert.equal(metric('ยิงตรงกรอบ').value,60);
 assert.equal(metric('ฟาวล์').value,7);
 assert.equal(metric('ฟาวล์ · คู่แข่ง').value,9);
 assert.ok(!metric('ใบแดง'));
 const x=P.orient({...game,profileStats:[{minutes:100,hand:'right'},{minutes:100,hand:'left'}]},'b','tennis');
 assert.equal(R.lookup(null,x,'tennis',{}).hand,'left');
 assert.deepEqual(R.lookup(null,x,'tennis',{local:true}),{});
});

test('rugby regulation markets retain movement without settling against possible extra time',()=>{
 const quotes=[q('archiveFirst','08',[1.8,3.1,3.9]),q('archiveLast','11',[1.7,3.2,4.2])].map(v=>({...v,ungraded:true}));
 for(const team of ['a','b']){
  const e=P.orient({...game,quotes},team,'rugby');
  const opts={market:'1x2',period:'ft',phase:'archiveFirst',index:0};
  e.quote=A.select(e,'rugby',opts);
  assert.equal(e.quote.grade,null);
  assert.deepEqual(A.movement(e,'rugby',opts),team==='a'?[1.8,1.7]:[3.9,4.2]);
  assert.equal(P.stats([e]).graded,0);
 }
});
