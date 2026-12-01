const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
function load(path,name){
 const c={window:{addEventListener(){}},document:{getElementById(id){return id==='section-select'?{value:'history'}:null}},location:{search:''},URLSearchParams,Intl,Date,setInterval(){}};
 vm.createContext(c);vm.runInContext(fs.readFileSync(path,'utf8'),c);return c.window[name];
}
const tennis=load('dist/daily.js','RallybookDaily'),sports=load('dist/sports-daily.js','RallybookSports');
for(const sport of ['tennis','football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']){
 const api=sport==='tennis'?tennis:sports;
 const row=(id,title,country,status,edition='A')=>sport==='tennis'?{id,status,event:{title,country,url:'https://example.com/'+edition,level:'ITF W15',gender:'men'}}:{id,status,competition:title,country,gender:'men'};
 const rows=[row('a','Cup','TH','scheduled'),row('b','Cup','TH','live'),row('c','Cup','TH','completed'),row('d','Cup','JP','cancelled','B'),row('e','Cup','JP','scheduled','B'),row('a','Cup','TH','scheduled')];
 const groups=api.tournamentGroups(rows);
 assert.equal(groups.length,2);assert.equal(groups.reduce((n,g)=>n+g.matches,0),5);
 const a=groups.find(g=>g.matches===3),b=groups.find(g=>g.matches===2);
 assert.equal(a.scheduled,1);assert.equal(a.live,1);assert.equal(a.completed,1);assert.equal(b.other,1);
 assert(api.tournamentSearchMatches(a,'cup th'));assert(!api.tournamentSearchMatches(b,'cup th'));assert(api.tournamentSearchMatches({...a,countryLabel:'ไทย'},'ไทย'));
 const html=api.tournamentListHTML(groups,new Set([a.key]));assert(html.includes('3 แมตช์'));assert(html.includes('2 แมตช์'));assert(html.includes('data-tournament-row'));assert(html.includes('data-view-tournament'));assert(html.includes('อื่น ๆ 1'));
 const special=row('z','<script>','TH','scheduled','Z');const h=api.tournamentListHTML(api.tournamentGroups([special]),new Set());assert(!h.includes('<script>'));assert(h.includes('&lt;script&gt;'));
 assert.equal(api.tournamentGroups([]).length,0);
 if(sport!=='tennis')assert.equal(api.filter(rows.slice(0,5),{tournamentKeys:new Set([a.key])}).length,3);
}
console.log('PASS: 12 daily sports, unique match counts, exact tournament identity, status totals, separate multilingual directory search and existing match filtering.');

for(const api of [tennis,sports]){
 const groups=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:4,live:2,completed:4,other:0},{key:'b',title:'La Liga',country:'ES',matches:8,scheduled:5,live:2,completed:1,other:0},{key:'c',title:'Thai League',country:'TH',matches:8,scheduled:4,live:0,completed:2,other:2}];
 assert.equal(api.tournamentTotals(groups).matches,26);assert.equal(api.tournamentTotals(groups).other,2);
 assert(api.tournamentVisible(groups[0],{query:'premier',country:'GB',status:'live'},false));
 assert(!api.tournamentVisible(groups[0],{selectedOnly:true},false));assert(!api.tournamentVisible(groups[2],{status:'live'},true));
 let next=api.tournamentSelection(groups,new Set(['c']),[groups[0],groups[1]],'select');assert.equal(next.size,3);
 next=api.tournamentSelection(groups,next,[groups[0]],'clear');assert.equal(next.size,2);assert(next.has('b')&&next.has('c')&&!next.has('a'));
 assert.equal(api.tournamentSelection(groups,null,[groups[1]],'clear').size,2);
 assert.equal(api.tournamentSort(groups,'matches-asc',x=>x)[0].matches,8);assert.equal(api.tournamentSort(groups,'matches-desc',x=>x)[0].key,'a');assert.equal(api.tournamentSort(groups,'live-desc',x=>x).at(-1).key,'c');
 const html=api.tournamentListHTML(groups,new Set(['a']));assert(html.includes('<table class="tournament-directory-table"'));assert(html.includes('data-tournament-totals'));assert(html.includes('Match ทั้งหมด'));assert.equal((html.match(/type="checkbox"/g)||[]).length,4);assert.equal((html.match(/data-view-tournament=/g)||[]).length,3);
}
console.log('PASS: screenshot-style tournament table, country/status/selected filters, sort, visible-only multi-selection, preserved hidden selections and exact footer totals.');

for(const api of [tennis,sports]){const gs=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:5,live:2,completed:3,level:'ATP 250'},{key:'b',title:'UTR Pro Tennis',country:'US',matches:8,scheduled:4,live:1,completed:2,level:'UTR Series'},{key:'c',title:'La Liga',country:'ES',matches:6,scheduled:2,live:0,completed:4}];const visible=api.tournamentSearch(gs,'utr');assert.equal(visible.length,1);const chosen=api.tournamentSelection(gs,new Set(['a']),visible,'add');assert.equal(chosen.size,2);assert.equal(api.tournamentSelection(gs,chosen,visible,'remove').size,1);assert.equal(api.tournamentSearch(gs,'',true,chosen).length,2);assert.equal(api.tournamentSearch(gs,'',false,chosen,'count')[0].key,'a');const html=api.tournamentListHTML(gs,chosen);assert(html.includes('รวมผลค้นหารายการ')&&html.includes('data-tournament-check')&&html.includes('data-open-tournament'));}
console.log('PASS: compatibility with concurrent main tournament search, direct name and open button, and selected match view.');

for(const api of [tennis,sports]){
 const groups=[{key:'a',title:'Premier',matches:10,scheduled:4,live:2,completed:4,other:0},{key:'b',title:'La Liga',matches:8,scheduled:5,live:2,completed:1,other:0}];
 const presets=api.tournamentPresetAdd([],'  ลีกหลัก  ',['a','b','a','future']);assert.equal(presets[0].name,'ลีกหลัก');assert.equal(presets[0].keys.length,3);
 const match=api.tournamentPresetMatch(groups,presets[0]);assert.equal(match.selected.size,2);assert.equal(match.missing.length,1);assert.equal(match.totals.matches,18);
 assert.equal(api.tournamentPresetMatch([] ,presets[0]).selected.size,0);
 assert.equal(api.tournamentPresetList(JSON.stringify(presets)).length,1);assert.equal(api.tournamentPresetList('broken').length,0);assert.equal(api.tournamentPresetList('[{"name":"x","keys":[null]}]').length,0);
 let rejected=0;for(const [name,keys] of [['ลีกหลัก',['b']],['', ['a']],['empty',[]]])try{api.tournamentPresetAdd(presets,name,keys)}catch{rejected++}assert.equal(rejected,3);
 assert(api.tournamentPresetStorageKey('football')!==api.tournamentPresetStorageKey('tennis'));
 const html=api.tournamentListHTML(groups,new Set(['a']));assert(html.includes('data-tournament-master'));assert.equal((html.match(/data-tournament-check=/g)||[]).length,2);
}
console.log('PASS: sport-specific reusable presets, exact-match restore, unmatched preservation, corrupt storage handling, duplicate name validation and header selection.');

for(const api of [tennis,sports]){
 const rows=[{prices:[1.8,2.1]},{prices:[1.8,null]},{prices:[null,1]},{prices:[Infinity,2]},{prices:[1.9,2],priceInfo:{provider:'test'}}];
 assert.equal(api.tournamentPriceState(rows[0]),'priced');assert.equal(api.tournamentPriceState(rows[1]),'partial');assert.equal(api.tournamentPriceState(rows[2]),'missing');assert.equal(api.tournamentPriceState(rows[3]),'partial');assert.equal(api.tournamentPriceState(rows[0],false),'priceUnknown');assert.equal(api.tournamentPriceState(rows[0],true,true),'priceUnknown');assert.equal(api.tournamentPriceState(rows[4],true,true),'priced');
 const g={key:'a',title:'Cup',country:'TH',matches:10,scheduled:5,live:2,completed:2,other:1,priced:8,partial:1,missing:1,priceUnknown:0},h={...g,key:'b',matches:2,priced:0,partial:0,missing:2},u={...g,key:'c',matches:3,priced:0,partial:0,missing:0,priceUnknown:3};
 assert.equal(api.tournamentPriceCoverage(g),80);assert.equal(api.tournamentPriceCoverage(api.tournamentTotals([g,h])),100*8/12);assert.equal(api.tournamentPriceCoverage(api.tournamentTotals([g,u])),null);
 assert(api.tournamentVisible(g,{price:'gap'}));assert(!api.tournamentVisible(u,{price:'gap'}));assert(api.tournamentVisible(u,{price:'priceUnknown'}));assert.equal(api.tournamentSort([u,g,h],'coverage-asc',x=>x).at(-1).key,'c');
 const sheets=api.tournamentReportSheets([g,h,u],[g],new Set(['a','c']),x=>x,'football','2026-11-27');assert.equal(sheets.length,5);assert.equal(sheets[0].rows[1][11],'');assert.equal(sheets[0].rows[2][11],80);assert.equal(sheets[2].rows.length,2);assert.equal(sheets[3].rows.length,3);
 const html=api.tournamentListHTML([g,h,u],new Set(['a']));assert(html.includes('80.00%')&&html.includes('Coverage A/B %')&&html.includes('data-tournament-index'));
}
const tr=[{id:'a',event:{url:'cup',title:'Cup'},status:'scheduled',prices:[1.8,2]},{id:'b',event:{url:'cup',title:'Cup'},status:'retired',prices:[1.8,null]},{id:'c',event:{url:'cup',title:'Cup'},status:'scheduled',prices:[]}];
const tg=tennis.tournamentGroups(tr)[0];assert.equal(tg.priced,1);assert.equal(tg.partial,1);assert.equal(tg.missing,1);assert.equal(tg.other,1);
const sr=[{id:'a',competition:'Cup',country:'TH',status:'scheduled',prices:[1.8,2],priceInfo:{}},{id:'b',competition:'Cup',country:'TH',status:'scheduled',prices:[1.8,2]}];
assert.equal(sports.tournamentGroups(sr,'football')[0].priceUnknown,1);assert.equal(sports.tournamentGroups(sr,'baseball')[0].priceUnknown,2);
console.log('PASS: daily A/B coverage, unknown states, weighted totals, price filters, status drilldown markup and five-sheet export.');

assert.equal(tennis.tournamentGroups(tr)[0].fixtures.length,3);
assert.equal(sports.tournamentGroups(sr,'football')[0].fixtures.length,2);
assert(fs.readFileSync('dist/daily.js','utf8').includes('mountTournamentMarketCoverage'));
assert(fs.readFileSync('dist/sports-daily.js','utf8').includes('mountTournamentMarketCoverage'));
console.log('PASS: daily tournament fixture scope and lazy coverage integration.');

for(const path of ['dist/daily.js','dist/sports-daily.js']){const code=fs.readFileSync(path,'utf8');assert(code.includes('reportSelection!==selectionSignature()'));assert(code.includes("marketResult._marketCoverageToken=null;marketResult.textContent"));assert(code.includes("q('market-coverage').disabled=!picked.length||!date"));}
console.log('PASS: selected-scope report invalidation and empty selection protection.');

for(const api of [tennis,sports]){
 const g={key:'edition-2026',title:' Cup ',country:'TH',level:'ITF W15',watchLevel:'ITF'},h={...g,key:'edition-2027'},item=api.tournamentFavorite(g,'tennis');
 assert.equal(item.key,JSON.stringify(['league','tennis','th','cup','itf']));assert.equal(api.tournamentFavorite(h,'tennis').key,item.key);
 assert(api.tournamentFavorite(g,'football').key!==item.key);
 const match={key:'match',kind:'match',sport:'football'},other=api.tournamentFavorite(g,'football');
 const items=api.tournamentWatchChange([match,other],[item,item]);assert.equal(items.length,3);assert.equal(api.tournamentWatchParse(JSON.stringify(items)).length,3);
 assert.equal(api.tournamentFavoriteGroups([h],items,'tennis').length,1);assert.equal(api.tournamentFavoriteGroups([h],items,'basketball').length,0);
 const removed=api.tournamentWatchChange(items,[item],true);assert.equal(removed.length,2);assert(removed.some(x=>x.key==='match'));
 let rejected=false;try{api.tournamentWatchParse('broken')}catch{rejected=true}assert(rejected);
 assert(api.tournamentListHTML([{...g,matches:1,scheduled:1,live:0,completed:0,other:0}],new Set()).includes('data-tournament-star'));
}
assert.equal(sports.filter([{id:'x',status:'cancelled'},{id:'y',status:'scheduled'}],{status:'other'}).length,1);
console.log('PASS: shared multi-sport watchlist, stable league identity across editions, no overwrite of corrupt storage, match favorites preserved and other-status drilldown.');

for(const [sport,api] of [['tennis',tennis],['football',sports],['basketball',sports],['volleyball',sports],['badminton',sports],['baseball',sports],['hockey',sports],['americanfootball',sports],['futsal',sports],['beachvolleyball',sports],['snooker',sports],['tabletennis',sports]]){
 const row=(id,league,time,status='scheduled',extra={})=>({id,time,status,...(sport==='tennis'?{event:{url:league,title:league,country:'TH'}}:{competition:league,country:'TH'}),...extra});
 const gs=api.tournamentGroups([row('a','Cup','23:30'),row('b','Cup','00:00','completed'),row('c','Cup','08:00','live'),row('d','Cup','24:00'),row('e','Cup','05:00','postponed'),row('f','Cup','10:00','scheduled',{timeValid:false}),row('g','Cup','13:00','scheduled',{sourceConflicts:[{}]}),row('a','Cup','23:59'),row('h','Single','12:30'),row('i','Unknown',null),row('j','Cancelled','01:00','cancelled'),row('k','Cup','23:58','walkover'),row('l','Cup','23:59','abandoned')],sport);
 const g=gs.find(x=>x.title==='Cup');
 assert.equal(g.firstTime,'00:00');assert.equal(g.lastTime,'23:30');assert.equal(g.timedMatches,3);assert.equal(g.timeEligible,6);assert.equal(g.matches,9);
 const total=api.tournamentTotals(gs);assert.equal(total.timedMatches,4);assert.equal(total.timeEligible,8);assert.equal(total.firstTime,'00:00');assert.equal(total.lastTime,'23:30');
 const html=api.tournamentListHTML(gs,new Set([g.key]));assert(html.includes('00:00 – 23:30')&&html.includes('ทราบเวลา 3/6'));
 const header=html.match(/<thead[^>]*>([\s\S]*?)<\/thead>/)[1];const foot=html.match(/<tfoot[^>]*>([\s\S]*?)<\/tfoot>/)[1];const n=(header.match(/<th\b/g)||[]).length;
 for(const tr of foot.matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/g))assert.equal((tr[1].match(/<td\b/g)||[]).length+2,n);
 const sheets=api.tournamentReportSheets(gs,[g],new Set([g.key]),x=>x,sport,'2026-12-01');assert.deepEqual(Array.from(sheets[0].rows[2].slice(-4)),['00:00','23:30',3,6]);assert.deepEqual(Array.from(sheets[2].rows[1].slice(-4)),['00:00','23:30',3,6]);
}
for(const path of ['dist/daily.js','dist/sports-daily.js']){
 const code=fs.readFileSync(path,'utf8');
 assert.equal((code.match(/\['matches','timeRange','scheduled','live','completed','other'\]/g)||[]).length,2);
}
console.log('PASS: consistent initial and interactive kickoff footer, filtered Excel summary and exclusion of disputed times across 12 sports.');

for(const sport of ['tennis','football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']){
 const api=sport==='tennis'?tennis:sports;
 const make=(id,time,status='scheduled',country='TH',extra={})=>sport==='tennis'?{id,time,status,event:{title:'Time Cup',url:'https://example.com/'+country,country,level:'ITF W15'},...extra}:{id,time,status,competition:'Time Cup',country,...extra};
 const rows=[make('1','20:15'),make('2','00:00','completed','TH',{sourceConflicts:[]}),make('3','09:30','live'),make('4','24:00'),make('5',''),make('6','23:59','cancelled'),make('7','00:01','postponed'),make('10','23:58','canceled'),make('11','23:59','walkover'),make('12','23:59','abandoned'),make('13','23:59','scheduled','TH',{sourceConflicts:[{}]}),make('14','23:59','scheduled','TH',{timeValid:false}),make('1','23:00'),make('8','14:00','scheduled','JP'),make('9','TBD','scheduled','US')];
 const groups=api.tournamentGroups(rows,sport),a=groups.find(g=>g.country==='TH'),b=groups.find(g=>g.country==='JP'),c=groups.find(g=>g.country==='US');
 assert.equal(a.firstTime,'00:00');assert.equal(a.lastTime,'20:15');assert.equal(a.timedMatches,3);assert.equal(a.timeEligible,7);
 assert.equal(b.firstTime,'14:00');assert.equal(b.lastTime,'14:00');assert(!c.firstTime);
 assert.equal(api.tournamentSort(groups,'start-asc',x=>x)[0].country,'TH');
 assert.equal(api.tournamentSort(groups,'end-asc',x=>x).at(-1).country,'US');
 const totals=api.tournamentTotals(groups);assert.equal(totals.firstTime,'00:00');assert.equal(totals.lastTime,'20:15');assert.equal(totals.timedMatches,4);assert.equal(totals.timeEligible,9);
 const html=api.tournamentListHTML([b],new Set([a.key]),groups);
 assert(html.includes('00:00 – 20:15')&&html.includes('14:00 – 14:00')&&html.includes('ขาด 5 คู่')&&html.includes('ขาด 4 คู่'));
 const sheets=api.tournamentReportSheets(groups,[b],new Set([a.key]),x=>x,sport,'2026-12-01');
 assert.deepEqual(Array.from(sheets[0].rows[1].slice(-5)),['00:00','20:15',4,9,5]);
 assert.deepEqual(Array.from(sheets[0].rows[2].slice(-5)),['14:00','14:00',1,1,0]);
 assert.deepEqual(Array.from(sheets[0].rows[3].slice(-5)),['00:00','20:15',3,7,4]);
 for(const sheet of sheets.slice(0,4))for(const row of sheet.rows)assert.equal(row.length,sheet.rows[0].length);
}
console.log('PASS: all 12 sports, known/unknown kickoff counts, empty conflict arrays, real conflict rejection, source validity, excluded statuses and summary exports');
