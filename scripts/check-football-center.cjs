'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {selectFootballMatches:select}=require('../dist/football.js');
const rows=[
{id:'a',date:'2026-11-28',start:'2026-11-28T18:00:00+07:00',country:'TH',competition:'League',gender:'men',a:'Alpha',b:'Beta',status:'completed',winner:1,score:[2,1]},
{id:'b',date:'2026-11-28',start:'2026-11-28T12:00:00Z',country:'TH',competition:'League',gender:'women',a:'Beta',b:'Alpha',status:'scheduled'},
{id:'c',date:'2026-11-29',start:null,a:'Unknown',b:'Alpha'},
{id:'d',date:'2026-11-29',start:'2026-11-29T10:00:00Z',country:'TH',competition:'Cup',gender:'men',a:'Gamma',b:'Delta',status:'completed',winner:1,sourceConflicts:true}
];
const ids=f=>select(rows,f).rows.map(r=>r.id);
assert.deepEqual(ids({}),['d','b','a','c']);
assert.deepEqual(ids({order:'asc'}),['a','b','d','c']);
assert.deepEqual(ids({gender:'women'}),['b']);
assert.deepEqual(ids({gender:'unknown'}),['c']);
assert.deepEqual(ids({team:'alpha',side:'a'}),['a']);
assert.deepEqual(ids({team:' ALPHA ',side:'b'}),['b','c']);
assert.deepEqual(ids({from:'2026-11-29'}),['d','c']);
assert.deepEqual(ids({to:'2026-11-28'}),['b','a']);
assert(select(rows,{from:'2026-11-30',to:'2026-11-28'}).invalidRange);
assert(select(rows,{from:'2026-02-30'}).invalidRange);
assert.deepEqual(ids({country:'TH',league:'League',state:'completed'}),['a']);
assert.deepEqual(rows.map(r=>r.id),['a','b','c','d']);
async function run(failed){
 const elements=new Map();
 const el=id=>{if(!elements.has(id))elements.set(id,{value:'',innerHTML:'',textContent:''});return elements.get(id)};
 const doc={getElementById:el,createElement:()=>({}),querySelector:()=>({after(){}})};
 const data={'sports-detail/football/history.json.gz':{matches:rows},'sports-detail/football/tables.json.gz':{tables:[{leagueName:'Test',provider:'Source',source:'https://example.test',rows:[{name:'Alpha',views:{overall:{rank:1}}}]}]},'football-rosters.json.gz':{teams:{one:{name:'Alpha',players:[]}}}};
 const context={document:doc,URLSearchParams,URL,Blob,setTimeout,RallybookHubCore:{get:async p=>{if(p===failed)throw Error('test unavailable');return data[p]}}};
 await vm.runInNewContext(fs.readFileSync('dist/football.js','utf8'),context);
 return el;
}
(async()=>{
 const el=await run('sports-detail/football/tables.json.gz');
 assert(el('standing').textContent.includes('โหลดตารางคะแนนไม่สำเร็จ'));
 assert(el('summary').textContent.includes('ผลจบที่ยืนยันได้ 1'));
 assert(el('summary').textContent.includes('ผลจบที่ยังไม่ยืนยัน 1'));
 el('football-from').value='2026-11-30';el('football-to').value='2026-11-28';el('football-to').oninput();assert.equal(el('summary').textContent,'ช่วงวันที่ไม่ถูกต้อง');
 el('football-reset').onclick();assert.equal(el('football-from').value,'');assert(el('summary').textContent.includes('4 แมตช์'));
 const noHistory=await run('sports-detail/football/history.json.gz');
 assert(noHistory('coverage').textContent.includes('คลังแมตช์โหลดไม่สำเร็จ'));
 assert(noHistory('standing').innerHTML.includes('Alpha'));
 const noRoster=await run('football-rosters.json.gz');assert(noRoster('squad').textContent.includes('โหลดรายชื่อผู้เล่นไม่สำเร็จ'));
 console.log('PASS: football combined filters, Bangkok date range, timezone ordering, unknown gender, A/B search, disputed results and independent panel failures');
})().catch(e=>{console.error(e);process.exitCode=1});
