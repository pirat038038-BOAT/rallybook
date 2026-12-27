'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {runInNewContext}=require('node:vm');
const {readFileSync}=require('node:fs');
const {build}=require('../dist/research-import-mma');
const E=require('../dist/research-player-extra');
const P=require('../dist/research-player-core');
const D=require('../dist/research-situations-duel');

const checkedAt='2026-01-08T12:00:00Z';
const match={id:'espn-ufc-187',provider:'ESPN',competition:'UFC',stage:'UFC 900: River vs. Cloud',
 status:'completed',source:'https://site.api.espn.com/mma/ufc/',checkedAt,start:'2025-12-31T19:00:00Z',
 date:'2026-01-01',a:'Àlex River',aId:21,b:'Joe Cloud',bId:25,round:2,winner:'b',score:null,detail:'เวลาไทย'};
const [base]=E.adapt({sport:'mma',matches:[match],checkedAt},'mma',Date.parse(checkedAt)).rows;
const card={EVENT:'UFC 900: River vs. Cloud',DATE:'December 31, 2025',URL:'http://ufcstats.com/event-details/a112233445566778'};
const bout={EVENT:'UFC 900 River vs Cloud ',BOUT:'Joe Cloud vs. Alex River ',OUTCOME:'W/L',ROUND:'2',
 METHOD:'Submission ',URL:'http://ufcstats.com/fight-details/b112233445566778'};
function files(results=[bout],events=[card]){
 return [
  {name:'ufc_fight_results.csv',headers:Object.keys(bout),rows:results},
  {name:'ufc_event_details.csv',headers:Object.keys(card),rows:events}
 ];
}
function check(existing=[base],inputs=files()){
 const data=build(existing,inputs);
 assert.equal(data.read,data.rows.length+data.rejected);
 assert.equal(data.summary.reduce((n,[label,count])=>n+count,0),data.read);
 assert.ok(data.rows.every(r=>r.provider===data.provider));
 return data;
}
test('MMA import accepts a unique official result in either order without changing the ESPN feed',()=>{
 const input=files();
 const before=JSON.stringify([base,input]);
 const data=check([base],input),[r]=data.rows;
 assert.equal(data.rows.length,1);
 assert.equal(data.read,1);
 assert.equal(data.rejected,0);
 assert.equal(r.source,base.source);
 assert.equal(r.id,base.id);
 assert.equal(r.methodSource,bout.URL);
 assert.equal(r.eventSource,card.URL);
 assert.equal(r.outcome,'l');
 assert.equal(r.method,'Submission');
 assert.match(r.detail,/เวลาไทย.*Greco1899.*ufcstats\.com/);
 assert.notEqual(r.provider,'ESPN');
 assert.equal(JSON.stringify([base,input]),before);
 const banks=P.build([base,r],'mma');
 assert.equal(banks.length,2);
 const bank=banks.find(b=>b.name===data.provider);
 assert.equal(bank.players.size,2);
 const [winner]=P.study(bank.players.get(base.bk),'mma',{period:'ft'}).selected;
 assert.equal(winner.result,'w');
 assert.equal(D.rules('mma').find(d=>d.id==='mma-submission').evaluate(winner),true);
 assert.deepEqual(check([base],input.reverse()),data);
 assert.deepEqual(check([base],files([{...bout,BOUT:'Alex River vs. Joe Cloud',OUTCOME:'L/W'}])),data);
 assert.equal(check([base,r]).rows.length,1);
});
test('ESPN day is precisely the card day or one calendar day later, with valid dates',()=>{
 for(const date of ['2025-12-31','2026-01-01'])assert.equal(check([{...base,date}]).rows.length,1);
 for(const date of ['2025-12-30','2026-01-02','2025-12-32'])assert.equal(check([{...base,date}]).rows.length,0);
 for(const DATE of ['February 29, 2025','February 30, 2024','Dec 31, 2025','December 32, 2025','INVALID',''])
  assert.equal(check([{...base,date:'2025-03-01'}],files([bout],[{...card,DATE}])).rows.length,0);
 assert.equal(check([{...base,date:'2024-03-01'}],files([bout],[{...card,DATE:'February 29, 2024'}])).rows.length,1);
});
test('League, provider, event, both names, round and winner must agree and a known method always wins',()=>{
 for(const change of [{level:'UFC 901'},{league:'PFL'},{provider:'Other'},{id:'espn-bellator-187'},{method:'TKO'},
  {method:'Unknown'},{outcome:'d'},{outcome:'w'},{b:'Jo Cloud'},{a:'Alex River Jr'},{round:'3'},{round:''}])
  assert.equal(check([{...base,...change}]).rejected,1,JSON.stringify(change));
 for(const change of [{BOUT:'John Cloud vs. Alex River'},{BOUT:'Joe Cloud vs. Joe Cloud'},{BOUT:'Joe Cloud vs. Alex River vs. X'},
  {OUTCOME:'L/W'},{OUTCOME:'D/D'},{OUTCOME:'NC/NC'},{EVENT:'unknown'},{ROUND:'2.0'},{METHOD:'Other'},
  {METHOD:'Could Not Continue'},{METHOD:'Overturned'},{METHOD:'Submission · KO'},{METHOD:'<script>'},
  {URL:'https://ufcstats.com.other.example/fight-details/b112233445566778'},{URL:card.URL},{URL:bout.URL+'?debug=1'}])
  assert.equal(check([base],files([{...bout,...change}])).rejected,1,JSON.stringify(change));
 assert.equal(check([base],files([bout],[{...card,URL:'javascript:alert(1)'}])).rejected,1);
});
test('Reject all collisions, even when another row with the same identity is inconsistent',()=>{
 for(const extra of [{...base,id:'espn-ufc-189'},{...base,level:'Other'},{...base,method:'Submission'}])
  assert.equal(check([base,extra]).rejected,1);
 for(const extra of [{...card,DATE:''},{...card,EVENT:'UFC 901'},{...card,URL:card.URL.replace('a112','c112')}])
  assert.equal(check([base],files([bout],[card,extra])).rejected,1);
 for(const extra of [bout,{...bout,URL:bout.URL.replace('http:','https:'),BOUT:'Other vs. Participant'},
  {...bout,URL:bout.URL.replace('b112','c112'),BOUT:'Alex River vs. Joe Cloud',METHOD:'KO/TKO'}])
  assert.equal(check([base],files([bout,extra])).rejected,2);
});
test('All accepted methods remain usable in the browser and the KO/TKO situation',()=>{
 const window={};
 runInNewContext(readFileSync(require.resolve('../dist/research-import-mma'),'utf8'),{window});
 const ko=D.rules('mma').find(r=>r.id==='mma-ko-win');
 for(const METHOD of ['Decision - Unanimous','Decision - Split','Decision - Majority','DQ','Submission','KO/TKO',"TKO - Doctor's Stoppage"]){
  const input=files([{...bout,METHOD}]);
  const [r]=window.ResearchImportMma.build([base],input).rows;
  assert.equal(r.method,METHOD);
  assert.equal(ko.evaluate(P.orient(r,r.bk,'mma')),METHOD.includes('TKO'));
  assert.equal(ko.evaluate(P.orient(r,r.ak,'mma')),false);
 }
});
test('A missing, ambiguous or malformed pair of CSV files raises an actionable error',()=>{
 const [a,b]=files();
 for(const invalid of [undefined,[],[a],[b,b],[a,b,a],[a,{...b,headers:['DATE','URL']}],
  [a,{...b,headers:[...b.headers,'DATE']}],[a,{...a,headers:[...a.headers,'DATE']}],[null,b]])
  assert.throws(()=>build([base],invalid),/ufc_fight_results\.csv/);
});
