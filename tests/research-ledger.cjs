'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
const L=require('../dist/research-ledger-core'),U=require('../dist/research-import-universal');
const CSV=require('../dist/research-import-csv'),P=require('../dist/research-player-core');
const result={date:'2024-03-05',startAt:'2024-03-05T14:00:00Z',league:'Cup',a:'Alpha',b:'Bravo',scoreA:'2',scoreB:'1',outcome:'A',home:'a'};
const odds={book:'One',market:'ah',period:'ft',unit:'',line:'-1.25',phase:'open',at:'2024-03-05T10:00:00Z',prices:'1.8|2.05'};
const step={...odds,phase:'snapshot',at:'2024-03-05T11:00:00Z',prices:'1.85|2.02'};
const close={...odds,phase:'close',at:'2024-03-05T13:00:00Z',prices:'1.92|1.97'};
const periods=[{segment:'1',scoreA:'1',scoreB:'0'},{segment:'2',scoreA:'1',scoreB:'1'}];
function file(type,rows,sport='football'){
 const headers=L.fields[type];
 return CSV.parse(L.csv(headers,rows.map(r=>{
  const x={sport,id:'1',source:'Feed',...r};
  return headers.map(k=>x[k]??'');
 })),type+'.csv');
}
function build({s='football',events=[result],prices=[],scores=[],decisions}={}){
 const files=[file('result',events,s)];
 if(prices.length)files.push(file('odds',prices,s));
 if(scores.length)files.push(file('period',scores,s));
 return L.build(s,files,decisions);
}
test('one event, two books and three markets support six independent pre-match timelines',()=>{
 const prices=[];
 for(const book of ['X','Y'])for(const [market,line,period]of [['ml','','ft'],['ah','-1.25','ft'],['ou','1.5','h1']]){
  for(const q of [close,step,odds])prices.push({...q,book,market,line,period});
 }
 const report=build({prices,scores:periods});
 assert.equal(report.rows.length,1);
 assert.equal(report.bad.length,0);
 const study=L.study(report,{verified:true,paired:true});
 assert.deepEqual([study.unique,study.known,study.paired,study.moved,study.up],[1,2,1,6,6]);
 assert.deepEqual(study.grades,{W:2,HW:0,P:0,HL:2,L:2});
 assert.equal(study.list[0].item.samples[1].at,step.at);
 const one=L.study(report,{market:'ah',book:'X',pick:1,phase:'snapshot',home:'a',search:'ALP',min:2,max:2.1,lineMax:-1.25});
 assert.deepEqual([one.list.length,one.grades.HW,one.list[0].price,one.list[0].diff],[1,1,2.02,-0.08]);
 for(const f of [{home:'neutral'},{lineMin:1,lineMax:1},{league:'Test'},{source:'Other'},{from:'2024-03-06'},{max:1.2}])
  assert.equal(L.study(report,f).list.length,0);
});
test('matching canonical ID across sources counts once while preserving all evidence and repeated-round games',()=>{
 const events=['A','B','C'].map(source=>({...result,source,sourceId:'123'}));
 const d=build({events:[...events,events[0]]});
 assert.deepEqual([d.rows.length,d.rows[0].evidence.length,d.bad.length],[1,3,1]);
 const sameDay=[result,{...result,id:'2',startAt:'2024-03-05T18:00:00Z'}];
 assert.equal(build({events:sameDay}).rows.length,2);
 const duplicate=[result,{...result,id:'2'}];
 const dup=build({events:duplicate});
 assert.equal(dup.rows.length,0);
 assert.equal(build({events:duplicate,decisions:new Map([[dup.reviews[0].code,'both']])}).rows.length,2);
 assert.equal(build({events:duplicate.map(r=>({...r,sourceId:'123'}))}).rows.length,0);
});
test('disagreement requires explicit reversible choices, rejected source prices stay out',()=>{
 const events=[result,{...result,source:'X',scoreA:'3'}];
 const prices=[odds,{...close,source:'X'}];
 const d=build({events,prices});
 assert.deepEqual([d.rows.length,d.reviews.length,d.bad.length],[0,1,4]);
 const decisions=new Map([[d.reviews[0].code,'1/2']]);
 const resolved=build({events,prices,decisions});
 assert.equal(resolved.rows[0].r.score[0],2);
 assert.equal(resolved.series[0].paired,false);
 assert.equal(resolved.series.length,1);
 decisions.clear();
 assert.equal(build({events,prices,decisions}).rows.length,0);
});
test('never mix archives and timed odds, sources, lines or different periods to create pairs',()=>{
 for(const q of [{at:''},{source:'Other'},{line:'-1'},{period:'h2'},{book:'Other'}]){
  const d=build({prices:[odds,{...close,...q}]});
  assert.deepEqual([d.series.length,L.study(d).moved],[2,0]);
 }
 const frozen=build({prices:[{...odds,at:''},{...close,at:''}]});
 assert.equal(L.study(frozen).moved,1);
 assert.equal(L.study(frozen,{verified:true}).list.length,0);
});
test('post-start, impossible date, invalid markets and contradicted timelines are quarantined',()=>{
 for(const x of [{at:result.startAt},{at:'2023-02-29T10:00Z'},{at:'2024-03-04T00:00'},{period:'p1'},
  {prices:'1.5|NaN'},{prices:'1|2'},{unit:'SETS'},{line:'-0.3'},{market:'dc'},{book:'<bad>'}]){
  const d=build({prices:[{...odds,...x}]});
  assert.deepEqual([d.series.length,d.bad.length,d.rows.length],[0,1,1],JSON.stringify(x));
 }
 assert.equal(build({prices:[odds,{...close,at:odds.at}]}).bad.length,2);
 assert.equal(build({prices:[odds,{...step,at:'2024-03-05T09:00:00Z'},close]}).bad.length,3);
 assert.equal(build({prices:[odds,odds,close]}).bad.length,1);
 const d=build({prices:[odds,{...odds,prices:'1.99|1.99'},close]});
 assert.equal(d.reviews.length,1);
 assert.equal(L.study(d).moved,0);
});
test('missing or inconsistent segments do not turn into fabricated grades',()=>{
 const prices=[{...odds,period:'h2'}];
 for(const scores of [[],periods.slice(1),[periods[0],{...periods[1],scoreA:'2'}]]){
  const study=L.study(build({prices,scores}));
  assert.deepEqual([study.graded,study.known,study.list.length],[0,0,1]);
 }
 assert.equal(L.study(build({prices,scores:periods})).grades.L,1);
 const tennis={s:'tennis',prices:[{...odds,unit:'GAMES'}],scores:[{scoreA:'6',scoreB:'1'},{scoreA:'4',scoreB:'6'},{scoreA:'6',scoreB:'2'}].map((r,i)=>({...r,segment:String(i+1)}))};
 assert.equal(L.study(build(tennis)).grades.W,1);
 assert.equal(L.study(build({...tennis,scores:[]})).graded,0);
});
test('every sport supports data-backed result and moneyline analysis using the displayed sample packs',()=>{
 for(const s of P.sports){
  const raw=JSON.parse(z.gunzipSync(fs.readFileSync(path.join(__dirname,'../dist',L.samplePath(s)))));
  const files=L.preview(raw,s);
  const d=L.build(s,files);
  assert.ok(d.rows.length>0&&d.rows.length<=30,s);
  assert.equal(d.raw.length,d.bad.length+d.accepted);
  const r=files[0].rows.find(x=>d.rows.some(e=>e.r.id===x.id));
  const f=build({s,events:[r],prices:[{...odds,source:r.source,id:r.id,market:'ml',line:'',at:''}]});
  assert.equal(f.series.length,1,s);
  assert.equal(L.study(f).graded,r.outcome==='D'?0:1,s);
 }
});
test('private result imports retain distinct books and lines under the same ID in the profile importer',()=>{
 const rows=[odds,{...odds,book:'Other'},{...odds,line:'-1'},odds];
 const data=U.build('football',[{headers:U.headers,rows:rows.map(({book,prices,market,line})=>({...result,sport:'football',id:'1',book,prices,market,line}))}]);
 assert.deepEqual([data.rows.length,data.accepted,data.rejected,data.rows[0].quotes.length],[1,3,1,3]);
 assert.ok(L.csv(['name','value'],[['=A1','-1.25']]).includes("'=A1"));
});
