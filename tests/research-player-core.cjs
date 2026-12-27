'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const P=require('../dist/research-player-core');
const E=require('../dist/research-player-extra');
const C=require('../dist/research-deep-core');
const read=name=>JSON.parse(require('node:zlib').gunzipSync(require('node:fs').readFileSync(__dirname+'/../dist/'+name+'.json.gz')));
const row=(id,extra={})=>({id,provider:'source',a:'A',b:'B',ak:'a',bk:'b',home:'unknown',date:'2026-02-21',level:'WTA 500',
 season:'2026',surface:'HARD',league:'Example',round:'F',score:[2,1],periods:[[7,6],[1,6],[7,6]],quotes:[],...extra});
test('Simultaneous tournament, year, opponent, surface and tier conditions precede recent N',()=>{
 const player={id:'a',rows:[row(1,{level:'WTA 250'}),row(2,{surface:'CLAY'}),row(3,{bk:'x'}),row(4,{round:'SF'}),
  row(5,{league:'Other'}),row(6,{date:'2025-10-01'}),row(7),row(8,{surface:''}),row(9,{surface:'GRASS'})]};
 const q={surface:'HARD,GRASS',opponent:'b',level:'WTA 500',league:'Example',season:'2026',round:'F',year:'2026',last:1};
 const study=P.study(player,'tennis',q);
 assert.deepEqual(study.all.map(e=>e.r.id),[7,9]);
 assert.deepEqual(study.selected.map(e=>e.r.id),[7]);
 assert.equal(P.study(player,'tennis',{...q,from:'2026-02-22'}).all.length,0);
 assert.equal(P.study(player,'tennis',{...q,opponent:'a'}).all.length,0);
 assert.equal(P.study(player,'tennis',{...q,surface:'~'}).all[0].r.id,8);
});
test('Wins by sets survive lower total games, missing scores stay out of score denominators',()=>{
 const player={id:'a',rows:[row(1),row(2,{periods:[]})]};
 const values=P.study(player,'tennis',{unit:'GAMES',cut:33}).selected;
 const s=P.stats(values);
 assert.deepEqual([s.n,s.w,s.points,s.made,s.lost,s.equal,s.total],[2,2,1,15,18,1,33]);
 assert.deepEqual(P.specialties(values,'tennis','ft')[0].slice(1),[1,1]);
 const second=P.study(player,'tennis',{period:'p2',cut:7});
 assert.equal(second.missingPeriod,1);
 assert.deepEqual(second.selected.map(e=>[e.result,e.band]),[['l','equal']]);
 const reverse=P.study({...player,id:'b'},'tennis',{period:'p2',metric:'for',cut:5});
 assert.deepEqual(reverse.selected.map(e=>[e.result,e.value,e.band]),[['w',6,'over']]);
});
test('Source and partner identities are never collapsed by name',()=>{
 const d=P.build([row(1),row(2,{provider:'other'}),row(3,{ak:'pair',discipline:'doubles'})],'tennis');
 assert.deepEqual(d.map(b=>b.players.get('a').rows.length),[1,1]);
 assert.equal(d[0].players.get('pair').rows.length,1);
 assert.equal(P.textMatch({search:P.canonical('Fernández, Leylah')},'leylah fernandez'),true);
});
test('Outcome respects official decisions, no simulated fight score and no automatic win on runs',()=>{
 const a=row(1,{score:[110,125],outcome:'w'});
 assert.equal(P.orient(a,'a','cricket').result,'w');
 assert.equal(P.orient(a,'b','cricket').result,'l');
 const fight=row(2,{score:null,outcome:'l',method:'TKO',periods:[]});
 const events=P.study({id:'b',rows:[fight]},'boxing',{cut:0}).all;
 const s=P.stats(events);
 assert.deepEqual([s.n,s.w,s.points,s.total,s.equal],[1,1,0,null,0]);
 assert.deepEqual(P.specialties(events,'boxing','ft')[0].slice(1),[1,1]);
});
test('White and black points, frame scores and second halves follow the selected side',()=>{
 const r=row(1,{score:[.5,.5],periods:[],outcome:'d',sideA:'white',sideB:'black'});
 const x=P.study({id:'b',rows:[r]},'chess',{role:'black',metric:'for',cut:.5});
 assert.equal(x.selected[0].result,'d');
 assert.equal(P.stats(x.selected).equal,1);
 assert.equal(P.study({id:'a',rows:[r]},'chess',{role:'black'}).selected.length,0);
 for(const [s,p] of [['snooker','p2'],['handball','h2']]){
  assert.deepEqual(P.orient(row(1),'b',s,p).sc,[6,1]);
 }
});
test('Price bands at an exact edge do not duplicate matches or affect actual results',()=>{
 const data=[1.49,1.5,1.75,2,2.01,4.9,5].map((price,i)=>({result:i===0?'w':'l',quote:{price,grade:'W'}}));
 const grouped=P.priceGroups(data,'price');
 assert.equal(grouped.reduce((n,v)=>n+v.stats.n,0),data.length);
 assert.equal(grouped.find(g=>g.value==='2.00 ถึง < 2.25').stats.n,2);
 assert.equal(grouped.at(-1).value,'≥ 5.00');
 assert.equal(P.stats(data).W,7);
 assert.equal(P.stats(data).w,1);
});
test('Every sport has working identity, history, outcome and item drill-down',()=>{
 assert.equal(new Set(P.sports).size,19);
 for(const sport of P.sports){
  const entries=E.sports.includes(sport)?E.adapt(read('center-feeds/EX-'+sport),sport,Date.UTC(2100,0,1)).rows:
   C.normalize(read('research-data/deep-'+sport),sport).rows;
  const bank=P.build(entries,sport)[0];
  assert.ok(bank.list[0],sport);
  const q={metric:'total',cut:2.5};
  const {all}=P.study(bank.list[0],sport,q);
  const s=P.stats(all);
  assert.equal(s.n,bank.list[0].rows.length);
  assert.equal(s.w+s.d+s.l,s.n);
  assert.equal(s.points,s.over+s.equal+s.under);
  for(const k of ['year','league','opponent'])assert.equal(P.groups(all,k).reduce((a,b)=>a+b.stats.n,0),s.n);
 }
});
