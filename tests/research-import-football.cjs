'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const F=require('../dist/research-import-football');
const CSV=require('../dist/research-import-csv');
const P=require('../dist/research-player-core');
const C=require('../dist/research-deep-core');
const Odds=require('../dist/research-team-odds');
const row=overrides=>({
 Div:'E0',Date:'15/08/2025',Time:'20:00',HomeTeam:'North',AwayTeam:'South',FTHG:'2',FTAG:'1',FTR:'H',HTHG:'0',HTAG:'1',HTR:'A',
 B365H:'1.65',B365D:'3.77',B365A:'5.1','B365>2.5':'1.9','B365<2.5':'1.99',AHh:'-0.75',B365AHH:'2.06',B365AHA:'1.8',
 B365CH:'1.77',B365CD:'3.8',B365CA:'4.9','B365C>2.5':'1.98','B365C<2.5':'1.93',AHCh:'-1.25',B365CAHH:'1.78',B365CAHA:'2.15',
 ...overrides
});
const file=(...rows)=>({name:'sample.csv',rows,headers:Object.keys(rows[0])});
const from=(...changes)=>F.build([],[file(...changes.map(row))]);
const get=(r,phase,market)=>r.quotes.find(q=>q.phase===phase&&q.market===market);

test('Football import is available in the browser and uses the real CSV parser without trusting filenames',()=>{
 const window={};
 runInNewContext(readFileSync(require.resolve('../dist/research-import-football'),'utf8'),{window});
 const r=row({HomeTeam:'North, FC'});
 const csv=CSV.parse('\uFEFF'+Object.keys(r).join(',')+'\r\n'+Object.values(r).map(v=>'"'+v+'"').join(',')+'\r\n','wrong-league.csv');
 const existing=Object.freeze([Object.freeze({id:'none'})]);
 const result=window.ResearchImportFootball.build(existing,[csv]);
 assert.equal(result.read,1);
 assert.equal(result.rejected,0);
 assert.equal(result.rows.length,1);
 const [a]=result.rows;
 assert.equal(a.provider,result.provider);
 assert.equal(a.localArchive,true);
 assert.equal(a.a,'North, FC');
 assert.equal(a.home,'a');
 assert.equal(a.time,'');
 assert.equal(a.start,'');
 assert.equal(a.league,'Premier League');
 assert.equal(a.date,'2025-08-15');
 assert.equal(a.season,'2025-26');
 assert.equal(a.quotes.length,6);
 assert.ok(a.quotes.every(q=>q.book==='Bet365'&&q.at===null&&q.unit===null&&q.period==='ft'&&q.market!=='dc'));
 assert.deepEqual(JSON.parse(JSON.stringify(a.periods)),[[0,1],[2,0]]);
 assert.ok(result.summary.every(([label,n])=>typeof label==='string'&&Number.isInteger(n)));
});

test('Only the 12 supported division codes qualify. A promoted club keeps its ID across seasons and divisions',()=>{
 const codes=['E0','E1','D1','I1','SP1','F1','N1','P1','B1','T1','SC0','G1'];
 const d=from(...codes.map((Div,i)=>({Div,Date:i===1?'24/05/25':'15/08/2025'})),{Div:'E2'},{Div:'__proto__'},{Div:''});
 assert.equal(d.read,15);
 assert.equal(d.rejected,3);
 assert.equal(new Set(d.rows.map(r=>r.league)).size,12);
 const [bank]=P.build(d.rows,'football');
 assert.equal(bank.players.size,22);
 assert.equal(bank.list[0].rows.length,2);
 assert.deepEqual(bank.list[0].rows.map(r=>r.season),['2025-26','2024-25']);
 assert.equal(new Set(d.rows.map(r=>r.id)).size,12);
 assert.equal(from({Date:'16/08/99'}).rows[0].season,'1999-00');
 assert.equal(from({Date:'02/08/2020',Div:'I1'}).rows[0].season,'2019-20');
 assert.equal(from({Date:'01/08/2020',Div:'SC0'}).rows[0].season,'2020-21');
});

test('Reject invalid dates, unsafe identities, invalid finals and result-code conflicts',()=>{
 const changes=[...['31/04/2025','29/02/2025','00/06/2025','2025-08-15','15/08/2999',''].map(Date=>({Date})),
  ...['','-2','+3','1.5','1e1','Infinity','1000',null,0].map(FTHG=>({FTHG})),
  ...['','south',' SouTh ','=North', '<img>', '123','@club','N\u0000orth'].map(HomeTeam=>({HomeTeam})),
  {FTR:'D'},{FTR:'?'},{FTAG:''}];
 const data=from(...changes);
 assert.equal(data.rejected,changes.length);
 assert.equal(data.rows.length,0);
 assert.equal(from({Date:'29/02/24'}).rows[0].date,'2024-02-29');
 assert.throws(()=>F.build([],[file({Div:'E0',Date:'15/08/2025'})]),/Football-Data/);
 const dup=file(row());dup.headers.push('Date');
 assert.throws(()=>F.build([],[dup]),/Football-Data/);
});

test('Keep valid full-time evidence, dropping absent or inconsistent half scores as a unit',()=>{
 for(const patch of [{HTHG:''},{HTAG:'-'},{HTHG:'3'},{HTR:'H'},{HTAG:'2'}]){
  const [r]=from(patch).rows;
  assert.deepEqual(C.score(r,'football','ft'),[2,1]);
  assert.deepEqual(r.periods,[]);
  assert.equal(C.score(r,'football','h1'),null);
  assert.equal(C.score(r,'football','h2'),null);
 }
 const [r]=from({}).rows;
 assert.deepEqual(C.value(C.orient(r,r.bk),'football','h2'),[0,2]);
});

test('Duplicates count once, while ambiguous finals, prices or reversed venues quarantine the whole fixture',()=>{
 const one=file(row()),copy=file(row({Date:'15/08/25',B365H:'1.650'}));
 const same=F.build([],[one,copy]);
 assert.deepEqual([same.read,same.rows.length,same.rejected],[2,1,1]);
 for(const patch of [{FTHG:'3'},{B365H:'2.21'},{HomeTeam:'South',AwayTeam:'North'}]){
  const changed=file(row(patch));
  for(const files of [[one,copy,changed],[changed,copy,one],[one,changed,copy]]){
   const data=F.build([],files);
   assert.deepEqual([data.read,data.rejected,data.rows.length],[3,3,0]);
   assert.equal(Object.fromEntries(data.summary)['แถวขัดแย้งที่ตัดออก'],3);
  }
 }
});

test('Base and closing market lines remain independent. Missing columns are never inferred',()=>{
 const [r]=from({}).rows;
 assert.deepEqual(get(r,'archive','1x2').prices,[1.65,3.77,5.1]);
 assert.deepEqual(get(r,'archiveClose','1x2').prices,[1.77,3.8,4.9]);
 assert.equal(get(r,'archive','ah').line,-0.75);
 assert.equal(get(r,'archiveClose','ah').line,-1.25);
 assert.equal(get(r,'archiveClose','ou').line,2.5);
 for(const [patch,phase,market] of [
  [{B365D:''},'archive','1x2'],[{B365A:'1'},'archive','1x2'],
  [{B365CH:'100000'},'archiveClose','1x2'],[{B365CD:'Infinity'},'archiveClose','1x2'],
  [{'B365>2.5':'1e2'},'archive','ou'],[{'B365C<2.5':''},'archiveClose','ou'],
  [{AHh:''},'archive','ah'],[{AHh:'-0.2'},'archive','ah'],
  [{AHCh:''},'archiveClose','ah'],[{AHCh:'-Infinity'},'archiveClose','ah'],
  [{B365CAHA:'1,7'},'archiveClose','ah'],[{B365AHH:'0.95'},'archive','ah']
 ]){
  const [broken]=from(patch).rows;
  assert.equal(get(broken,phase,market),undefined);
  assert.equal(broken.quotes.length,5);
 }
 assert.equal(get(from({AHh:'0'}).rows[0],'archive','ah').line,0);
 const incomplete=file(row());
 incomplete.headers=incomplete.headers.filter(k=>!['AHh','B365CH'].includes(k));
 const [missing]=F.build([],[incomplete]).rows;
 assert.equal(get(missing,'archive','ah'),undefined);
 assert.equal(get(missing,'archiveClose','1x2'),undefined);
});

test('Local prices never enter the timestamped path and away lines flip before settlement',()=>{
 const [r]=from({}).rows;
 const x=C.orient(r,r.ak),y=C.orient(r,r.bk);
 const query={market:'ah',phase:'archiveClose'};
 assert.equal(Odds.select(x,'football',query),null);
 assert.equal(Odds.selectLocal(x,'football',{market:'ah',phase:'latest'}),null);
 assert.equal(Odds.selectLocal(y,'football',{...query,period:'h1'}),null);
 const home=Odds.selectLocal(x,'football',query),away=Odds.selectLocal(y,'football',query);
 assert.deepEqual([home.price,home.q.line,home.grade],[1.78,-1.25,'HL']);
 assert.deepEqual([away.price,away.q.line,away.grade],[2.15,1.25,'HW']);
 assert.equal(Odds.selectLocal(x,'football',{...query,phase:'archive'}).grade,'HW');
 assert.deepEqual(Odds.selectLocal(y,'football',{...query,market:'1x2'}).q.prices,[4.9,3.8,1.77]);
 assert.deepEqual(Odds.selectLocal(y,'football',{...query,market:'ou'}).q.prices,[1.98,1.93]);
 const person=P.build([r],'football')[0].players.get(r.bk);
 const q={period:'ft',role:'away',odds:query,priced:true};
 assert.equal(P.study(person,'football',q).selected.length,0);
 const [e]=P.study(person,'football',{...q,local:true}).selected;
 assert.equal(e.quote.grade,'HW');
 assert.equal(e.result,'l');
});
