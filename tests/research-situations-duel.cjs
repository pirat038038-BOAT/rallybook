'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const D=require('../dist/research-situations-duel');
const S=require('../dist/research-situations');
const E=require('../dist/research-player-extra');
const P=require('../dist/research-player-core');
const load=path=>JSON.parse(gunzipSync(readFileSync(__dirname+'/../dist/'+path+'.json.gz')));
const checkedAt='2025-11-12T20:00:00Z';
function game(sport,changes={},flip=false){
 const m={id:'id',provider:'test',source:'https://example.org/result',checkedAt,competition:'Test',
  date:'2025-11-12',a:'A',b:'B',status:'completed',winner:'a',score:null,...changes};
 const [r]=E.adapt({sport,matches:[m],checkedAt},sport,Date.parse(checkedAt)).rows;
 assert.ok(r);
 return P.orient(r,flip?r.bk:r.ak,sport);
}
const evaluate=(sport,id,e)=>D.rules(sport).find(r=>r.id===sport+'-'+id).evaluate(e);

test('Duel rules have unique links and localized definitions, browser and CommonJS agree',()=>{
 const window={};
 runInNewContext(readFileSync(require.resolve('../dist/research-situations-duel'),'utf8'),{window});
 const seen=new Set();
 assert.equal(D.sports.length,5);
 for(const sport of D.sports){
  const rules=D.rules(sport);
  assert.ok(rules.length>=5&&rules.length<=8);
  assert.deepEqual(Array.from(window.ResearchSituationsDuel.rules(sport),r=>r.id),rules.map(r=>r.id));
  for(const r of rules){
   assert.match(r.id,/^[a-z][a-z0-9-]+$/);
   assert.ok(!seen.has(r.id));seen.add(r.id);
   for(const text of [r.title,r.detail,r.basis])assert.match(text,/[ก-๙]/);
   for(const e of [null,{},{r:{},result:'nc'}])assert.equal(r.evaluate(e),null);
  }
 }
 assert.deepEqual(D.rules('football'),[]);
});

test('Chess preserves color, Elo orientation, draws and exact gap thresholds',()=>{
 const chess=(id,Elo,flip=false,changes={})=>evaluate('chess',id,game('chess',{score:[1,0],stats:{Elo},...changes},flip));
 const draw={winner:'draw',score:[.5,.5]};
 assert.equal(chess('white-win',[2500,2400]),true);
 assert.equal(chess('white-win',[2500,2400],true),null);
 assert.equal(chess('black-hold',[2500,2400],true),false);
 assert.equal(chess('black-hold',[2500,2400],true,draw),true);
 assert.equal(chess('gap-hold',[2500,2400],true),false);
 assert.equal(chess('gap-hold',[2500,2401],true),null);
 assert.equal(chess('gap-win',[2500,2400]),true);
 assert.equal(chess('upset',[2500,2400],true,{score:[0,1],winner:'b'}),true);
 assert.equal(chess('upset',[2400,2400]),null);
 assert.equal(chess('elite-hold',[2500,2400],true,draw),true);
 assert.equal(chess('close-draw',[2450,2400],false,draw),true);
 assert.equal(chess('close-draw',[2451,2400],false,draw),null);
 for(const invalid of [null,[0,2450],['2510',2600],[2500,null],[4001,2200],[1500]]){
  assert.equal(chess('upset',invalid),null);
  assert.equal(chess('nonloss',invalid),true);
 }
});

test('Combat distinguishes the ending round from scheduled rounds, scorecards and methods',()=>{
 for(const sport of ['boxing','muaythai']){
  const query=(id,method,round,flip=false,winner='a')=>evaluate(sport,id,game(sport,{method,round,winner},flip));
  assert.equal(query('ko-win','Knockout','1'),true);
  assert.equal(query('ko-win','TKO','1',true),false);
  assert.equal(query('ko-loss','TKO','1',true),true);
  assert.equal(query('ko-loss','TKO','1'),null);
  assert.equal(query('ko-win','RTD','1'),false);
  assert.equal(query('ko-win',null,'1'),null);
  assert.equal(query('opening-ko','KO','1 (10), 1:43'),true);
  assert.equal(query('opening-ko','TKO','2 (?)'),false);
  assert.equal(query('opening-ko','KO',''),null);
  assert.equal(query('early-win','KO','3 (10), 1:43'),sport==='boxing'?true:null);
  assert.equal(query('late-win','KO','3'),sport==='boxing'?null:true);
  for(const invalid of ['12 (10)','0','elapsed 2','2 (10), 3:99'])assert.equal(query('early-win','KO',invalid),null);
  assert.equal(query('unanimous','Unanimous Decision · 119-109, 118-110','12'),true);
  assert.equal(query('decision-win','Won on points, 60-54.','6'),true);
  assert.equal(query('unanimous','PTS','6'),null);
  assert.equal(query('unanimous','MD','3'),false);
  assert.equal(query('split-win','SD','3',false,'draw'),false);
  assert.equal(query('split-win','Majority Decision','3',true),false);
 }
});

test('MMA never infers submission or KO from the final round or home status from a venue alone',()=>{
 const query=(id,changes,flip=false)=>evaluate('mma',id,game('mma',{country:'USA',round:'1',...changes},flip));
 assert.equal(query('opening',{}),true);
 assert.equal(query('ko-win',{}),null);
 assert.equal(query('submission',{}),null);
 assert.equal(query('submission',{method:'Submission'}),true);
 assert.equal(query('submission',{method:'Decision - Split'}),false);
 assert.equal(query('ko-win',{method:"TKO - Doctor's Stoppage"}),true);
 assert.equal(query('opening-win',{},true),false);
 assert.equal(query('local',{}),null);
 const eligible={aCountry:'United States',bCountry:'Brazil'};
 assert.equal(query('local',eligible),true);
 assert.equal(query('local',eligible,true),null);
 assert.equal(query('visitor',eligible,true),false);
 assert.equal(query('visitor',{aCountry:'USA',bCountry:'USA'}),null);
 assert.equal(query('local',{aCountry:'USA',bCountry:'Brazil / USA'}),null);
});

test('Cricket trusts the official outcome, distinguishes wickets lost from the margin, rejects invalid pairs',()=>{
 const input={score:[156,149],winner:'b',method:'D/L · 2 wickets',stats:{'Wickets lost':[10,6],Sixes:[2,4],Fours:[7,7]}};
 const query=(id,changes={},flip=true)=>evaluate('cricket',id,game('cricket',{...input,...changes},flip));
 assert.equal(query('150'),false);
 assert.equal(query('150',{score:[156,150]}),true);
 assert.equal(query('wickets-win'),true);
 assert.equal(query('wickets-win',{},false),false);
 assert.equal(query('runs-win'),null);
 assert.equal(query('wickets'),true);
 assert.equal(query('ten'),true);
 assert.equal(query('sixes'),true);
 assert.equal(query('sixes',{},false),null);
 assert.equal(query('fours'),null);
 assert.equal(query('close'),true);
 assert.equal(query('close',{method:'3 wickets'}),null);
 assert.equal(query('close',{method:'10 runs'}),true);
 assert.equal(query('close',{method:'11 runs'}),null);
 assert.equal(query('runs-win',{method:'Super Over',score:[156,156]}),null);
 assert.equal(query('runs-win',{winner:'draw',method:'10 runs'}),null);
 assert.equal(query('wickets-win',{method:'11 wickets'}),null);
 assert.equal(query('sixes',{stats:{Sixes:[1,100]}}),null);
 assert.equal(query('wickets',{stats:{'Wickets lost':[11,4]}}),null);
});

for(const sport of D.sports)test('Both player orientations reconcile with source rows · '+sport,()=>{
 const raw=load('center-feeds/EX-'+sport);
 let data=E.adapt(raw,sport,Date.parse(raw.checkedAt));
 if(sport==='chess'){
  const archive=load('research-data/player-chess');
  data=P.attachArchive(data,E.adapt(archive,sport,Date.parse(archive.checkedAt)),archive,sport);
 }
 const rules=D.rules(sport),observed=rules.map(()=>[0,0]);
 const banks=P.build(data.rows,sport);
 let total=0;
 for(const bank of banks)for(const person of bank.list){
  const entries=P.study(person,sport,{period:'ft',last:0}).selected;
  total+=entries.length;
  for(const e of entries){
   for(const [i,r] of rules.entries()){
    const result=r.evaluate(e);
    if(result===null)continue;
    assert.equal(typeof result,'boolean');
    observed[i][+result]++;
   }
  }
 }
 assert.equal(total,data.rows.length*2);
 for(const [i,[miss,hit]] of observed.entries()){
  assert.ok(hit>0&&miss>0,rules[i].id);
  assert.ok(hit+miss<=total);
 }
 assert.ok(observed[0][0]+observed[0][1]>total*.95);
 // Exercise the same conditional filter and annual subtotals as the page.
 const entries=P.study(banks[0].list[0],sport,{period:'ft',last:0}).selected;
 for(const focus of rules)for(const given of rules){
  const analysis=S.analyze(sport,entries,focus.id,given.id);
  const eligible=focus===given?entries:entries.filter(e=>given.evaluate(e)===true);
  assert.deepEqual(analysis.focus.hit,eligible.filter(e=>focus.evaluate(e)===true));
  const groups=S.breakdown(analysis,'year');
  assert.equal(groups.reduce((n,c)=>n+c.base.length,0),analysis.focus.base.length);
 }
 if(sport==='chess')assert.equal(observed[1][1],data.rows.filter(r=>r.outcome==='w').length);
 if(sport==='mma')assert.equal(observed[0][1],data.rows.filter(r=>r.round==='1').length*2);
 if(sport==='cricket')assert.equal(observed[0][1],data.rows.flatMap(r=>r.score).filter(v=>v>=150).length);
});
