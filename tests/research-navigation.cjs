'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {sports}=require('../dist/research-player-core.js');
const deep=require('../dist/research-deep-core.js');
const read=name=>fs.readFileSync(path.join(__dirname,'../dist',name),'utf8');

test('the athlete directory covers all 19 sports without extending the 53-module switcher',()=>{
 const html=read('sports-research.html');
 const base=[...html.matchAll(/data-research-sport="([^"]+)"/g)].map(m=>m[1]);
 const links=[...html.matchAll(/<a [^>]*data-player-sport="([^"]+)"[^>]*>/g)];
 const extra=JSON.parse(read('center/extra-center.js').match(/^const sports=(.*)$/m)[1]);
 assert.deepEqual(base,deep.sports);
 assert.equal(links.length,19);
 assert.deepEqual(new Set(links.map(m=>m[1])),new Set(sports));
 assert.deepEqual(new Set([...base,...extra.map(row=>row[0])]),new Set(sports));
 for(const [tag,sport] of links){
  assert.ok(tag.includes('href="research-player.html?sport='+sport+'"'));
  assert.doesNotMatch(tag,/target=|data-research-(sport|switch)/);
 }
 for(const file of ['sports-research.html','research-deep.html','center/extra.html']){
  const primary=read(file).match(/<a [^>]*id="research-player-link"[^>]*>/g);
  assert.equal(primary?.length,1,file);
  assert.doesNotMatch(primary[0],/target=/);
 }
});

test('the deep study forwards only a verified provider and participant with applicable dates',()=>{
 const src=read('research-deep.js');
 const link={},person='ชื่อเดียวกัน',key='person/?45&test=a+b';
 const data={provider:'Provider + A',team:key,opponent:'opponent',market:'dc'};
 const scope={preset:'date',season:'2025/26',from:'2025-09-01',to:'2026-02-28'};
 const ctx={sport:'tennis',team:key,C:deep,people:new Map([[key,person]]),
  base:[{provider:data.provider,ak:'opponent',bk:key}],$:()=>link,read:k=>data[k],timeState:()=>scope,URLSearchParams};
 vm.runInNewContext(src.slice(src.indexOf('function syncPlayerLink('),src.indexOf('function sync(){')),ctx);
 function target(ready=true){
  ctx.syncPlayerLink(ready);
  const u=new URL(link.href,'https://example.invalid/');
  assert.equal(u.pathname,'/research-player.html');
  return Object.fromEntries(u.searchParams);
 }
 const bare={sport:'tennis'};
 assert.deepEqual(target(),{...bare,provider:data.provider,team:key,season:scope.season,from:scope.from,to:scope.to});
 assert.deepEqual(target(false),bare);
 scope.to='2020-01-01';
 assert.deepEqual(target(),{...bare,provider:data.provider,team:key,season:scope.season});
 ctx.team=person;
 assert.deepEqual(target(),bare);
 ctx.team=key;data.provider='Provider B';
 assert.deepEqual(target(),bare);
 ctx.sport='football';
 assert.deepEqual(target(false),{sport:'football'});
});
