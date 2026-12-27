'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const C=require('../dist/research-deep-core');
const {summarize,group}=require('../dist/research-breakdown');

const row={a:'Ada',ak:'a',b:'Bee',bk:'b',home:'a',date:'2026-01-03',league:'League',group:'L',
 season:'2025-26',round:'Final',score:[3,1],periods:[[1,1],[2,0]]};
const match=(extra={},team='a')=>C.orient({...row,...extra},team);
const empty={n:0,w:0,d:0,l:0,a:null,b:null,avg:null,min:null,max:null,over:0,equal:0,under:0};

test('Browser global and CommonJS agree',()=>{
 const context={ResearchDeep:C};
 runInNewContext(readFileSync(__dirname+'/../dist/research-breakdown.js','utf8'),context);
 const api=context.ResearchBreakdown;
 assert.equal(api.summarize([match()],'football','ft',4).equal,1);
 assert.equal(api.group([match()],'venue')[0].key,'home');
});

test('Use the selected perspective across totals, scoring, concessions and missing periods',()=>{
 const list=[match(),match({},'b'),match({score:[0,0],periods:[[0,0],[0,0]]}),match({periods:[]}),null];
 const first=summarize(list,'football','h1',1);
 assert.deepEqual(first,{n:3,w:0,d:3,l:0,a:2/3,b:2/3,avg:4/3,min:0,max:2,over:2,equal:0,under:1});
 assert.deepEqual(summarize(list,'football','h2',2,'for'),
  {n:3,w:1,d:1,l:1,a:2/3,b:2/3,avg:2/3,min:0,max:2,over:0,equal:1,under:2});
 assert.deepEqual(summarize([list[1]],'football','ft',2.5,'against'),
  {n:1,w:0,d:0,l:1,a:1,b:3,avg:3,min:3,max:3,over:1,equal:0,under:0});
 assert.equal(summarize(list,'football','ft',0).equal,1);
 assert.equal(summarize(list,'football','ft',100000).under,4);
 assert.deepEqual(summarize(list,'football','p1',0),empty);
 assert.deepEqual(summarize([null,match({score:[null,0]})],'football','ft',0),empty);
 for(const threshold of [null,undefined,-1,NaN,'0',100001,Infinity]){
  const {n,over,equal,under}=summarize(list,'football','ft',threshold);
  assert.deepEqual([n,over,equal,under],[4,0,0,0]);
 }
});

test('Only include measured units, with W/D/L set by match or period, never combined points',()=>{
 const list=[match({score:[2,1],periods:[[7,6],[0,6],[7,6]]}),match({score:[2,0],periods:[]}),
  match({score:[2,1],periods:[[6,3],[2,6],[10,8]]})];
 assert.deepEqual(summarize(list,'tennis','ft',32,'total','GAMES'),
  {n:1,w:1,d:0,l:0,a:14,b:18,avg:32,min:32,max:32,over:0,equal:1,under:0});
 assert.equal(summarize(list,'tennis','ft',3).w,3);
 assert.equal(summarize(list,'tennis','p2',6,'total','GAMES').l,2);
 assert.deepEqual(summarize(list,'tennis','ft',1,'total','POINTS'),empty);
 const beach=match({score:[2,1],periods:[[21,19],[10,21],[15,13]]},'b');
 assert.deepEqual(summarize([beach],'beachvolleyball','ft',53,'for','POINTS'),
  {n:1,w:0,d:0,l:1,a:53,b:46,avg:53,min:53,max:53,over:0,equal:1,under:0});
});

test('Season spans leagues, round stays within league, venue follows team, absent values stay visible',()=>{
 const rows=[match(),match({group:'W',gender:'women',date:'2026-02-01'},'b'),
  match({round:'',season:'',date:'',home:'unknown'}),
  match({home:'neutral',date:'2025-12-31',season:'2024-25'})];
 const keys=d=>group(rows,d).map(g=>g.key);
 assert.deepEqual(keys('all'),['all']);
 assert.deepEqual(keys('league'),['L','W']);
 assert.deepEqual(keys('season'),['2025-26','2024-25','']);
 assert.deepEqual(keys('year'),['2026','2025','']);
 assert.deepEqual(keys('month'),['2026-02','2026-01','2025-12','']);
 assert.deepEqual(new Set(keys('venue')),new Set(['home','away','neutral','unknown']));
 const rounds=group(rows,'round');
 assert.equal(rounds.length,3);
 assert.deepEqual(rounds[0].matches,[rows[0],rows[3]]);
 assert.ok(rounds.some(g=>g.label.includes('ไม่ระบุ')));
 assert.equal(group(rows,'season').at(-1).label,'ไม่ระบุ');
 assert.equal(group(rows,'venue').find(g=>g.key==='away').matches[0],rows[1]);
 assert.deepEqual(group([],'all'),[]);
});

for(const sport of C.sports)test('Every archive match and period reconciles · '+sport,()=>{
 const raw=JSON.parse(gunzipSync(readFileSync(__dirname+'/../dist/research-data/deep-'+sport+'.json.gz')));
 const {rows}=C.normalize(raw,sport);
 const matches=rows.map(r=>C.orient(r,r.ak));
 const total=summarize(matches,sport,'ft',0);
 assert.equal(total.n,raw.rows.length);
 assert.equal(total.w,raw.rows.filter(r=>r.score[0]>r.score[1]).length);
 assert.equal(total.avg,raw.rows.reduce((sum,r)=>sum+r.score[0]+r.score[1],0)/total.n);
 for(const [period] of C.periods(sport,rows)){
  const base=C.stats(matches,sport,period);
  const summary=summarize(matches,sport,period,2);
  for(const key of ['n','w','d','l','a','b','avg','min','max'])assert.equal(summary[key],base[key],period+' '+key);
  assert.equal(summary.over+summary.under+summary.equal,summary.n);
 }
 for(const dimension of ['all','venue','league','round','season','year','month']){
  const groups=group(matches,dimension);
  assert.equal(groups.reduce((n,g)=>n+g.matches.length,0),total.n);
  assert.equal(new Set(groups.flatMap(g=>g.matches)).size,total.n);
 }
 if(C.sets(sport)){
  const measured=rows.filter(r=>r.periods.length&&(sport!=='tennis'||r.periods.every(([a,b])=>a<10&&b<10)));
  const units=summarize(matches,sport,'ft',0,'total',sport==='tennis'?'GAMES':'POINTS');
  assert.equal(units.n,measured.length);
  assert.equal(units.avg,measured.length?measured.reduce((sum,r)=>r.periods.reduce((n,[a,b])=>n+a+b,sum),0)/measured.length:null);
 }
});
