'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {selectFootballMatches:select,footballLeagueDirectory,footballDirectoryHtml}=require('../dist/football.js');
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
// Directory: real evidence is separate from configured target leagues.
const directory=footballLeagueDirectory([
 {country:'England',competition:'English League Championship',provider:'ESPN',tableKeys:['ESPN|soccer/eng.2|2026']},
 {country:'eng',competition:'Premier League',provider:'Scores24'},
 {country:'Spain',competition:'Premier League',provider:'Test'},
 {country:'Thailand',competition:'Thai League 1',provider:'AiScore',tableKeys:['AiScore|football|thai']},
 {country:'England',competition:'U18 Women League',gender:'women',provider:'Test'},
 {country:'England',competition:'Reserve League',provider:'Test'},
 {country:'England',competition:'<unsafe>',provider:'Test'}
],[
 {key:'ESPN|soccer/eng.2|2026',leagueName:'English League Championship',provider:'ESPN',rows:[{season:'2026-27'}]},
 {key:'ESPN|soccer/eng.1|2026',leagueName:'English Premier League',provider:'ESPN',rows:[{season:'2026-27'}]},
 {key:'AiScore|football|thai',leagueName:'Thai League 1',provider:'AiScore',rows:[]},
 {key:'ESPN|soccer/uefa.champions|2026',leagueName:'UEFA Champions League',provider:'ESPN',rows:[]},
 {key:'unmapped',leagueName:'Unknown League',rows:[]}
]);
const entry=(country,name)=>directory.find(r=>r.country===country&&r.name===name);
assert.equal(entry('England','Championship').tier,2);
assert.equal(entry('England','Championship').matches,1);
assert.equal(entry('England','Championship').tables,1);
assert.deepEqual(entry('England','Championship').seasons,['2026-27']);
assert.equal(entry('England','Premier League').matches,1);
assert.equal(entry('Spain','Premier League').tier,null);
assert.equal(entry('England','National League North').matches,0);
assert.equal(entry('England','National League North').tables,0);
assert.equal(entry('Thailand','Thai League 1').tables,1);
assert(entry('นานาชาติ','UEFA Champions League'));
assert(entry('ไม่ระบุประเทศ','Unknown League'));
assert.equal(entry('England','U18 Women League').category,'womenYouth');
assert.equal(entry('England','Reserve League').category,'reserve');
assert(footballDirectoryHtml(directory,s=>String(s).replace(/</g,'&lt;')).includes('&lt;unsafe>'));
assert(footballDirectoryHtml(directory,String).includes('ยังไม่พบข้อมูลในคลัง / เป้าหมาย'));
assert(footballDirectoryHtml(directory,String).indexOf('Division 1 · Premier League')<footballDirectoryHtml(directory,String).indexOf('Division 2 · Championship'));
const divisions=footballLeagueDirectory([{country:'Spain',competition:'Spanish Segunda División RFEF'},{country:'England',competition:'Premier League',gender:'women'}],[{key:'ESPN|soccer/esp.2|2026',leagueName:'Spanish LALIGA 2',rows:[]},{key:'ESPN|soccer/ger.2|2026',leagueName:'German 2. Bundesliga',rows:[]}]);
assert.equal(divisions.find(r=>r.name==='La Liga 2').tier,2);
assert.equal(divisions.find(r=>r.name==='Segunda RFEF').tier,4);
assert.equal(divisions.find(r=>r.name==='2. Bundesliga').tier,2);
assert.equal(divisions.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='women').matches,1);
assert.equal(divisions.find(r=>r.country==='England'&&r.name==='Premier League'&&r.category==='senior').matches,0);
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
