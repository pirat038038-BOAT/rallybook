'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const csv=require('../dist/research-import-csv');
const football=require('../dist/research-import-football');
const odds=require('../dist/research-team-odds');
const player=require('../dist/research-player-core');

test('quoted commas, CRLF, newlines, escaped quotes and final empty cells',()=>{
 const f=csv.parse('\ufeffName,Detail,Rank\r\n"A, B","line 1\r\n""two""",\r\n\r\nC,,3');
 assert.deepEqual(f.headers,['Name','Detail','Rank']);
 assert.deepEqual(f.rows.map(Object.values),[['A, B','line 1\r\n"two"',''],['C','','3']]);
 assert.equal(Object.getPrototypeOf(f.rows[0]),null);
});

test('reject malformed, ambiguous, binary and oversized inputs before analysis',async()=>{
 for(const s of ['X, X\n1,2','X,\n1,2','X,Y\n1,2,3','X,Y\n1,"2','X,Y\n1,"2"x',
  'X,Y\n1,\0','X,Y\n1,2"3','X,__proto__\n1,2','X,Y\n1,'+'z'.repeat(4097),'X,Y\n']){
  assert.throws(()=>csv.parse(s));
 }
 assert.throws(()=>csv.parse('a,b\n1,2\n3,4','demo',1));
 assert.throws(()=>csv.parse('a,b\n1,2','demo',2,3));
 for(const files of [[],[{name:'a.csv',size:0}],[{name:'a.xls',size:1}],
  Array(25).fill({name:'a.csv',size:1}),[{name:'a.csv',size:csv.limits.bytes+1}]]){
  await assert.rejects(csv.read(files,'football'),/CSV|MB/);
 }
});

test('legacy football encodings do not change strict UTF-8 handling for other feeds',async()=>{
 const bytes=Buffer.from('Name,ID\nKöln,1','latin1');
 const file={name:'sample.CSV',size:bytes.length,arrayBuffer:async()=>bytes};
 assert.equal((await csv.read([file],'football'))[0].rows[0].Name,'Köln');
 await assert.rejects(csv.read([file],'mma'),/UTF-8/);
});

test('archive odds require explicit opt-in, phase, market and venue orientation',()=>{
 const input=csv.parse('Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,B365H,B365D,B365A,B365CH,B365CD,B365CA,AHh,B365AHH,B365AHA\nE0,01/09/2025,Club A,Club B,2,2,1,1,2,3,4,1.90,3.10,4.01,-0.25,1.8,2');
 const {rows}=football.build([], [input]);
 const who=player.build(rows,'football')[0].players.get(rows[0].bk);
 const away=player.orient(rows[0],who.id,'football').x;
 const o={phase:'archive',market:'ah',index:0};
 assert.equal(odds.select(away,'football',o),null);
 assert.equal(odds.selectLocal(away,'basketball',o),null);
 for(const change of [{period:'h1'},{phase:'latest'},{phase:'archiveClose'},{market:'dc'},{role:'fav'},{minPrice:2.01},{lineMax:0}]){
  assert.equal(odds.selectLocal(away,'football',{...o,...change}),null);
 }
 const result=odds.selectLocal(away,'football',{...o,role:'dog',lineMin:0.25,maxPrice:2});
 assert.equal(result.q.line,0.25);
 assert.equal(result.price,2);
 assert.equal(result.grade,'HW');
 const q={priced:true,odds:{market:'1x2',phase:'archiveClose',index:0},role:'away'};
 assert.equal(player.study(who,'football',q).selected.length,0);
 const sample=player.study(who,'football',{...q,local:true}).selected;
 assert.equal(sample[0].quote.price,4.01);
 assert.equal(sample[0].quote.grade,'L');
 assert.equal(sample[0].result,'d');
 rows[0].localArchive=false;
 assert.equal(player.study(who,'football',{...q,local:true}).selected.length,0);
});

test('published archive counts reconcile across periods, markets, grades and fight methods',()=>{
 const window={};
 vm.runInNewContext(fs.readFileSync(require.resolve('../dist/research-import-stats'),'utf8'),{window});
 const {football,ufc,checked,matched}=window.ResearchImportStats;
 const sum=arr=>arr.reduce((a,b)=>a+b,0);
 assert.equal(Object.keys(football).length,12);
 assert.equal(sum(Object.values(football).map(v=>v.ft[0])),3997);
 for(const {ft,h1,h2,archive,archiveClose} of Object.values(football)){
  for(const v of [ft,h1,h2]){
   assert.equal(sum(v.slice(1,4)),ft[0]);
   assert.equal(v[0],ft[0]);assert.ok(v[5]<=v[0]);
  }
  assert.equal(ft[4],h1[4]+h2[4]);
  for(const series of [archive,archiveClose]){
   for(const v of Object.values(series)){
    assert.equal(sum(v.slice(1)),v[0]);assert.ok(v[0]<=ft[0]);
   }
   assert.equal(series.home[1]+series.draw[1]+series.away[1],series.home[0]);
   assert.equal(series.over[1],series.under[5]);
   assert.deepEqual(series.ahHome.slice(1),series.ahAway.slice(1).reverse());
  }
 }
 assert.equal(checked,9075);
 assert.equal(matched,7682);
 assert.equal(sum(Object.values(ufc).map(v=>v[0])),matched);
 for(const v of Object.values(ufc)){
  assert.equal(sum(v.slice(1,6)),v[0]);assert.ok(v[6]<=v[0]);
 }
});
