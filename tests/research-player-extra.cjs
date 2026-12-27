'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const Extra=require('../dist/research-player-extra');
const {orient}=require('../dist/research-deep-core');
const checkedAt='2026-03-10T22:00:00Z', now=Date.parse(checkedAt);
const fixture=changes=>({id:'m',provider:'Test',source:'https://example.org/results/m',checkedAt,
 date:'2026-03-11',start:'2026-03-10T18:30:00Z',status:'completed',competition:'Open',country:'World',
 a:'Alpha',b:'Bravo',aId:'1',bId:'2',score:[3,1],winner:'a',...changes});
const adapted=(sport,...matches)=>Extra.adapt({sport,checkedAt,matches},sport,now);
const one=(sport,changes)=>adapted(sport,fixture(changes)).rows[0];

test('Browser and CommonJS expose the same nine allowlisted paths and adapter',()=>{
 const window={};
 runInNewContext(readFileSync(require.resolve('../dist/research-player-extra'),'utf8'),{window,URL});
 const api=window.ResearchPlayerExtra;
 assert.deepEqual([...api.sports],['futsal','snooker','chess','mma','boxing','muaythai','handball','rugby','cricket']);
 for(const sport of api.sports)assert.equal(api.url(sport),'/api/data/center-feeds/EX-'+sport+'.json.gz');
 assert.equal(api.adapt({sport:'rugby',checkedAt,matches:[fixture()]},'rugby',now).rows[0].outcome,'w');
 assert.throws(()=>api.url('../tennis'));
 assert.throws(()=>api.adapt({sport:'rugby',checkedAt,matches:[]},'futsal',now));
 assert.throws(()=>api.adapt({sport:'rugby',checkedAt,matches:null},'rugby',now));
 assert.throws(()=>api.adapt({sport:'rugby',checkedAt,matches:[]},'rugby',now-1));
});

test('Worker routes resolve the actual static gzip archives without a network request',async()=>{
 const {default:worker}=await import('../worker/index.mjs');
 for(const sport of Extra.sports){
  const path='/center-feeds/EX-'+sport+'.json.gz';
  const ASSETS={fetch(req){
   assert.equal(new URL(req.url).pathname,path);
   return new Response(readFileSync(__dirname+'/../dist'+path),{headers:{'content-type':'application/gzip'}});
  }};
  const request=new Request('https://example.org'+Extra.url(sport));
  const response=await worker.fetch(request,{ASSETS});
  assert.equal(response.status,200);
  assert.equal(response.headers.get('content-type'),'application/gzip');
  assert.equal(JSON.parse(gunzipSync(new Uint8Array(await response.arrayBuffer()))).sport,sport);
 }
});

test('Bangkok date rolls over correctly. Require valid, completed and observed results, not scheduled scores',()=>{
 const row=one('futsal',{homeAwayVerified:true});
 assert.deepEqual([row.date,row.time,row.sideA,row.sideB,row.home],['2026-03-11','01:30','home','away','a']);
 assert.equal(orient(row,row.bk).side,'away');
 for(const bad of [{status:'live'},{status:'scheduled'},{status:'cancelled'},{status:'postponed'},{status:''},
  {id:''},{aId:'2'},{a:' bravo '},{b:' '},{competition:''},{source:'javascript:alert(1)'},
  {source:'https://x:y@example.org/'},{checkedAt:'2026-03-10T19:30:00'},{checkedAt:'2026-03-10T22:01:00Z'},
  {date:'2026-02-29',start:null},{date:'2026-03-12',start:null},{date:'2026-03-10'},
  {start:'2026-03-10T22:00:01Z'},{start:'2026-03-10T24:00:00Z'},
  {winner:'b'},{winner:null},{winner:'nc'},{winner:'draw'},{score:[3,null]},{score:[3.5,2]},{score:[2,-1]}]){
  assert.equal(one('futsal',bad),undefined,JSON.stringify(bad));
 }
 const audit=adapted('handball',null,fixture({id:'p',status:'live'}),fixture({id:'n',winner:null}),fixture({id:'ok'}));
 assert.deepEqual([audit.invalid,audit.pending,audit.noResult,audit.rows.length],[1,1,1,1]);
});

test('Repeated IDs and conflicting fixtures do not add wins. Distinct rounds survive',()=>{
 const first=fixture();
 const reverse=fixture({id:'other',a:first.b,b:first.a,aId:first.bId,bId:first.aId});
 for(const second of [fixture({winner:'b',score:[1,3]}),reverse]){
  const {duplicates,rows}=adapted('handball',first,second);
  assert.equal(duplicates,2);
  assert.equal(rows.length,0);
 }
 assert.equal(adapted('snooker',first,{...reverse,round:'SF'}).rows.length,2);
});

test('Combat outcomes remain scoreless, draws count, no contests and absent decisions do not',()=>{
 for(const sport of ['boxing','mma','muaythai']){
  const result=one(sport,{score:null,winner:'b',method:'TKO',division:'Featherweight',stage:'Event',timeBasis:'event'});
  assert.deepEqual([result.score,result.outcome,result.category,result.level,result.method,result.timeBasis],
   [null,'l','Featherweight','Event','TKO','event']);
  assert.equal(one(sport,{score:null,method:'Draw',winner:'draw'}).outcome,'d');
  for(const bad of [{winner:'nc'},{winner:null},{method:'No Contest'},{method:'Draw'},{score:[1,0]}]){
   assert.equal(one(sport,{score:null,...bad}),undefined);
  }
 }
});

test('Keep a draw on the chess board as half a point each and preserve side identity',()=>{
 const game={score:[.5,.5],winner:'draw',competition:'Rapid & Blitz | Rapid | Open',method:'15 min + 10 sec'};
 const c=one('chess',game);
 assert.deepEqual([c.outcome,c.score,c.sideA,c.sideB,c.home,c.timeBasis,c.category],
  ['d',[.5,.5],'white','black','unknown','round','Rapid']);
 assert.equal(one('chess',{...game,score:[0,0]}),undefined);
 assert.equal(one('chess',{...game,winner:'b'}),undefined);
 const other=one('chess',{score:[0,1],winner:'b',aId:'2',bId:'1',a:'Bravo',b:'Alpha'});
 assert.equal(c.ak,other.bk);
});

test('Cricket relies on official outcomes, preserves runs, and separates identically named national teams',()=>{
 const game={aId:null,bId:null,provider:'Cricsheet',source:'https://cricsheet.org/downloads/ipl_json.zip',
  winner:'b',score:[185,156],method:'D/L · 2 runs',detail:'185/6 – 156/5'};
 const x=one('cricket',game);
 assert.deepEqual([x.outcome,x.score,x.method,x.detail,x.category],['l',[185,156],'D/L · 2 runs','185/6 – 156/5','T20']);
 assert.equal(one('cricket',{...game,score:[150,150],method:'Super Over'}).outcome,'l');
 assert.equal(one('cricket',{...game,winner:'nc'}),undefined);
 const data=adapted('cricket',fixture({...game,gender:'Men'}),fixture({...game,id:'other',gender:'Women'}));
 assert.equal(data.rows.length,2);
 assert.notEqual(data.rows[0].ak,data.rows[1].ak);
 assert.match(data.sources[0].note,/ODC-By/);
});

test('Snooker frame points and field halves require consistency. UEFA shootout preserves tied score',()=>{
 const frames=[[58,30],[21,64],[73,0],[88,1]];
 assert.deepEqual(one('snooker',{periods:frames}).periods,frames);
 const mixed=adapted('snooker',fixture({score:[1,0],periods:[[15,15]]}));
 assert.equal(mixed.badPeriods,1);
 assert.deepEqual(mixed.rows[0].periods,[]);
 assert.deepEqual(mixed.rows[0].score,[1,0]);
 for(const sport of ['handball','futsal','rugby']){
  assert.equal(one(sport,{periods:[[0,1],[3,0]]}).periods.length,2);
  assert.equal(one(sport,{periods:[[0,1],[2,0]]}).periods.length,0);
  assert.equal(one(sport,{homeAwayVerified:'yes'}).home,'unknown');
 }
 const shootout=one('futsal',{provider:'UEFA',source:'https://www.uefa.com/',score:[2,2],winner:'b'});
 assert.deepEqual([shootout.score,shootout.outcome],[[2,2],'l']);
 assert.equal(one('rugby',{division:'Rugby Union'}).category,'Rugby Union');
});

for(const sport of Extra.sports)test('Every confirmed result reconciles with the shipped feed · '+sport,()=>{
 const path=__dirname+'/../dist/center-feeds/EX-'+sport+'.json.gz';
 const raw=JSON.parse(gunzipSync(readFileSync(path)));
 const data=Extra.adapt(raw,sport,Date.parse(raw.checkedAt));
 const confirmed=raw.matches.filter(m=>m.status==='completed'&&['a','b','draw'].includes(m.winner));
 assert.equal(data.rows.length,confirmed.length);
 assert.ok(data.rows.length>0);
 assert.equal(data.invalid+data.duplicates,0);
 assert.equal(data.rows.length+data.pending+data.noResult,raw.matches.length);
 assert.deepEqual(new Set(data.sources.map(s=>s.name)),new Set(confirmed.map(m=>m.provider)));
 assert.ok(data.sources.every(s=>s.note&&s.url.startsWith('https://')));
 const original=new Map(confirmed.map(m=>[m.id,m]));
 for(const [i,row] of data.rows.entries()){
  const m=original.get(row.id);
  assert.ok(m);
  assert.equal(row.outcome,({a:'w',b:'l',draw:'d'})[m.winner]);
  assert.deepEqual(row.score,m.score);
  assert.equal(row.home,m.homeAwayVerified?'a':'unknown');
  assert.notEqual(row.ak,row.bk);
  assert.equal(orient(row,row.bk).a,row.b);
  assert.deepEqual(row.quotes,[]);
  if(row.periods.length)assert.deepEqual(row.periods,m.periods);
  if(i)assert.ok(data.rows[i-1].date+data.rows[i-1].time>=row.date+row.time);
  original.delete(row.id);
 }
 assert.equal(original.size,0);
});
