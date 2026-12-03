const fs=require('fs'),vm=require('vm'),assert=require('assert');const c={URL,URLSearchParams,window:{RallybookHubCore:{esc:s=>String(s??''),day:()=> '2026-11-10'}},location:{href:'https://example.test/career.html'}};vm.createContext(c);vm.runInContext(fs.readFileSync('dist/history-controls.js','utf8'),c);vm.runInContext(fs.readFileSync('dist/career-matches.js','utf8'),c);const C=c.window.RallybookCareerMatches,p={id:'p',name:'Selected',url:'https://example.test/player/p/'};const doc={date:'2026-11-01',players:{a:{name:'Opponent',url:'https://example.test/player/o/'},b:{name:'Selected',url:p.url}},matches:[['te-1','12:00','e','a','b','completed',2,'2-6 4-6',[],'F','singles']]};let r=C.fromArchive(doc,['te-1',doc.date],p,{discipline:'singles'});assert.equal(r.side,1);assert.equal(r.winner,true);assert(C.matchHTML(r,p).includes('ชนะ'));for(const side of [0,1]){for(const status of ['completed','retired']){for(const winner of [true,false]){const html=C.matchHTML({...r,side,status,winner,played:true},p);assert(html.includes(winner?'<b class="win" style="color:#0057C2">ชนะ</b>':'<b class="loss" style="color:#C62828">แพ้</b>'));assert(!html.includes(winner?'color:#C62828':'color:#0057C2'));}}}for(const status of ['scheduled','live','unconfirmed','walkover','cancelled','postponed']){const html=C.matchHTML({...r,status,winner:true},p);assert(!html.includes('style="color:#0057C2"')&&!html.includes('style="color:#C62828"'));}for(const patch of [{winner:null},{played:false}]){const html=C.matchHTML({...r,...patch},p);assert(!html.includes('style="color:#0057C2"')&&!html.includes('style="color:#C62828"'));}assert(C.matchHTML({...r,status:'scheduled',winner:null},p).includes('ยังไม่ยืนยันผล'));assert(!C.completed('walkover',true));assert(C.completed('retired',false));doc.players.a={members:[{name:'p',url:p.url},{name:'Partner',url:'https://example.test/player/q/'}]};doc.players.b={members:[{name:'O1',url:'https://example.test/player/o1/'},{name:'O2',url:'https://example.test/player/o2/'}]};doc.matches[0][10]='doubles';r=C.fromArchive(doc,['te-1',doc.date],p,{discipline:'doubles'});assert.equal(r.winner,false);assert(r.names[0].includes('Partner'));assert(r.names[1].includes('O2'));const entry={event:'e',discipline:'doubles',gender:'mixed',finished:1,wins:0,losses:1,walkovers:0,unresolved:0},target={innerHTML:'',insertAdjacentHTML(_,s){this.innerHTML+=s},querySelector(){return {}}},get=async path=>path.startsWith('careers/details/')?{p:{'e:doubles:mixed':[['te-1',doc.date]]}}:doc;(async()=>{await C.render(target,{events:{e:{title:'Only this tournament'}}},p,'2026',entry,get);assert(target.innerHTML.includes('Only this tournament'));assert(target.innerHTML.includes('Partner'));assert(target.innerHTML.includes('แพ้'));target.historyData=null;await C.render(target,{events:{e:{title:'Event'}}},p,'2026',entry,async path=>{if(path.startsWith('careers/details/'))return {p:{'e:doubles:mixed':[['te-1','2026-11-01']]}};throw Error('offline')});assert(target.innerHTML.includes('ตารางนี้ยังแสดงไม่ครบ'));console.log('Tournament detail isolation, singles/doubles identity, A/B outcome, pending/W/O exclusions and failed-day warning passed')})().catch(e=>{console.error(e);process.exitCode=1});

const chartMatch={id:'test-a',date:'2026-11-01',time:'12:00',discipline:'singles',gender:'women',side:1,names:['Opponent','Selected'],status:'completed',winner:true,opponentRanks:[24],prices:{values:[2.6,1.55],kind:'source_display',date:'2026-11-01',source:'https://example.test/source'}};
const chartOther={...chartMatch,id:'test-b',date:'2026-11-02',side:0,names:['Selected','Other'],winner:false,prices:{...chartMatch.prices,values:[1.7,2.2]}};
const missingQuote={...chartMatch,id:'test-c',date:'2026-11-03',prices:{...chartMatch.prices,values:[1.7,null]}};
const pair={...chartMatch,id:'test-d',discipline:'doubles',gender:'mixed',opponentRanks:[20,40]};
const chartRows=C.historyPriceRows([pair,missingQuote,chartOther,chartMatch]);
assert.equal(chartRows.length,4);
assert.equal(chartRows.find(p=>p.id==='test-a').own,1.55);
assert.equal(chartRows.find(p=>p.id==='test-a').opp,2.6);
assert.equal(chartRows.find(p=>p.id==='test-b').own,1.7);
assert.equal(chartRows.find(p=>p.id==='test-b').opp,2.2);
assert.equal(chartRows.find(p=>p.id==='test-c').own,null);
assert.equal(chartRows.find(p=>p.id==='test-c').opp,null);
assert.equal(chartRows.find(p=>p.id==='test-d').rank,30);
assert.equal(C.historyPriceRows([{...pair,opponentRanks:[20,null]}])[0].rank,null);
assert.equal(C.historyPriceRows([{...chartMatch,prices:{...chartMatch.prices,date:'2026-11-02'}}])[0].own,null);
assert.equal(C.historyPriceRows([{...chartMatch,side:2}])[0].opp,null);
assert.equal(C.historyPriceRows([{...chartMatch,status:'walkover'}])[0].outcome,'pending');
assert.equal(C.historyPriceRows([{...chartMatch,gender:'unknown'}]).length,0);
assert.equal(C.historyPriceRows([{...chartMatch,warning:'identity conflict'}]).length,0);
const priceChart=C.historyPriceChart([pair,missingQuote,chartOther,chartMatch]);
for(const expected of ['1.55','2.60','1.70','2.20','เดี่ยวหญิง','คู่ผสม','#0057C2','#C62828','ไม่มีคู่ราคา 1','ราคา A/B'])assert(priceChart.includes(expected),expected);
assert(!priceChart.includes('NaN')&&!priceChart.includes('Infinity'));
assert(C.historyPriceChart([]).includes('ยังไม่มีแมตช์'));
const gapChart=C.historyPriceChart([chartMatch,{...missingQuote,date:'2026-11-02'},{...chartOther,date:'2026-11-03'}]);
assert(/<path d="M[^"]+ M[^"]+" fill="none" stroke="#16644f"/.test(gapChart),'missing price must break line');
console.log('Career historical paired price chart: exact selected side, all disciplines, gaps, rank average, provenance and outcome markers passed');


function priceMarks(html,key){
 return [...html.matchAll(new RegExp('<g data-series="'+key+'" data-result="([^"]+)"[^>]*>[\\s\\S]*?<\\/g>','g'))].map(m=>({result:m[1],svg:m[0]}));
}
const singles=C.historyPriceChart([chartMatch,chartOther,{...chartMatch,id:'pending',date:'2026-11-03',status:'scheduled'},{...chartMatch,id:'tie',date:'2026-11-04',prices:{...chartMatch.prices,values:[2,2]}}]);
const aMarks=priceMarks(singles,'own'),bMarks=priceMarks(singles,'opp');
assert.deepEqual(aMarks.map(m=>m.result),['won','lost','pending','won']);
assert.deepEqual(bMarks.map(m=>m.result),['lost','won','pending','lost']);
for(const marks of [aMarks,bMarks,priceMarks(singles,'rank')])for(const m of marks){
 const color={won:'#0057C2',lost:'#C62828',pending:'#737b87'}[m.result];
 assert(m.svg.includes('fill="'+color+'"')||m.svg.includes('stroke="'+color+'"'));
 const point=m.svg.match(/<circle[^>]* cy="([^"]+)"/);
 const square=m.svg.match(/<rect[^>]* y="([^"]+)"/);
 const y=point?Number(point[1]):Number(square[1])+4;
 const label=Number(m.svg.match(/<text[^>]* y="([^"]+)"/)[1]);
 assert(label<=y-10+1e-8,'all labels must be above their points');
}
for(const color of ['#16644f','#d97706']){
 const line=singles.match(new RegExp('<path[^>]* stroke="'+color+'"[^>]*>'));
 assert(line&&!line[0].includes('stroke-dasharray'),'price paths must be solid');
}
assert(bMarks[3].svg.includes('r="6" fill="none" stroke="#C62828"'),'equal quotes preserve both results');
const tieLabels=[aMarks[3],bMarks[3]].map(m=>Number(m.svg.match(/<text[^>]* y="([^"]+)"/)[1]));
assert(Math.abs(tieLabels[0]-tieLabels[1])>=12);
assert(priceMarks(gapChart,'own').length===2&&priceMarks(gapChart,'opp').length===2);
const mixed=C.historyPriceChart([pair]);
assert.equal(priceMarks(mixed,'own')[0].result,'won');
assert.equal(priceMarks(mixed,'opp')[0].result,'lost');
console.log('Career price A/B solid lines, inverse result colors, above-point labels and equal-price markers passed');

for(const discipline of ['singles','doubles'])for(const gender of ['men','women','mixed'])for(const side of [0,1])for(const status of ['completed','retired'])for(const winner of [true,false]){
 const html=C.matchHTML({...chartMatch,discipline,gender,side,status,winner,played:true},p);
 const color=winner?'#0057C2':'#C62828',background=winner?'#87CEEB':'#FFC0CB';
 assert(html.includes('<td class="career-result career-result-'+(winner?'win':'loss')+'" style="background-color:'+background+';color:'+color+'">'));
 assert(html.includes('<small style="color:'+color+'">'));
 assert.equal((html.match(/background-color:/g)||[]).length,3);
}
for(const patch of [{status:'scheduled'},{status:'live'},{status:'unconfirmed'},{status:'walkover'},{status:'cancelled'},{status:'postponed'},{winner:null},{played:false}]){
 const html=C.matchHTML({...chartMatch,...patch},p);
 assert(html.includes('<td class="career-result">'));
 assert(!html.includes('background-color:'));
}
console.log('Career result cell: full background and text color for confirmed wins and losses only, all disciplines and both sides');

const rangeFixtures=Array.from({length:12},(_,i)=>({...chartMatch,id:'range-'+i,date:'2026-11-'+String(i+1).padStart(2,'0'),winner:i%2===0,prices:i===11?null:chartMatch.prices,opponentRanks:[i+1]}));
const rangeMixed=rangeFixtures.map(v=>({...v,id:v.id+'-mixed',discipline:'doubles',gender:'mixed',opponentRanks:[10,20]}));
const recentFive=C.historyPriceChart([...rangeFixtures,...rangeMixed].reverse(),'5');
assert(recentFive.includes('<option value="5" selected>'));
assert.equal((recentFive.match(/แมตช์ 5 \/ 12/g)||[]).length,2);
assert.equal(priceMarks(recentFive,'rank').length,10);
assert.equal(priceMarks(recentFive,'own').length,8);
assert(!recentFive.includes('2026-11-07'));
assert(recentFive.includes('2026-11-08')&&recentFive.includes('2026-11-12'));
assert.equal(priceMarks(C.historyPriceChart(rangeFixtures,'10'),'rank').length,10);
assert.equal(priceMarks(C.historyPriceChart(rangeFixtures,'bad'),'rank').length,12);
assert.equal(C.historyChartRange('0'),'all');
assert(C.historyPriceChart([],'25').includes('<option value="25" selected>'));
assert.equal(C.queryOptions(new URLSearchParams('h_chartRange=20')).chartRange,'20');
assert.equal(rangeFixtures.length,12);
console.log('Career chart range: latest per category, independent of sort, missing quotes counted, all and invalid range defaults');

const onlyPrices=C.historyPriceChart([chartMatch,chartOther,missingQuote],'all','prices');
const onlyRank=C.historyPriceChart([chartMatch,chartOther,missingQuote],'all','rank');
assert(onlyPrices.includes('<option value="prices" selected>'));
assert(onlyRank.includes('<option value="rank" selected>'));
assert.equal(priceMarks(onlyPrices,'own').length,2);
assert.equal(priceMarks(onlyPrices,'opp').length,2);
assert.equal(priceMarks(onlyPrices,'rank').length,0);
assert.equal(priceMarks(onlyRank,'own').length,0);
assert.equal(priceMarks(onlyRank,'opp').length,0);
assert.equal(priceMarks(onlyRank,'rank').length,3);
assert(onlyPrices.includes('Decimal odds'));
assert(!onlyRank.includes('>Decimal odds</text>'));
assert(!onlyPrices.includes('>อันดับคู่แข่ง</text>'));
assert(onlyPrices.includes('อัตราชนะ 66.67%'));
assert(onlyPrices.includes('ราคา Coverage 66.67%'));
assert(onlyRank.includes('อันดับ Coverage 100.00%'));
assert(C.historyPriceChart([missingQuote],'all','prices').includes('ยังไม่มีข้อมูลยืนยันสำหรับรูปแบบกราฟที่เลือก'));
assert(C.historyPriceChart([{...chartMatch,opponentRanks:[]}],'all','rank').includes('ยังไม่มีข้อมูลยืนยันสำหรับรูปแบบกราฟที่เลือก'));
assert.equal(C.historyChartView('invalid'),'combined');
assert.equal(C.historyChartView('__proto__'),'combined');
assert.equal(C.queryOptions(new URLSearchParams('h_chartView=rank')).chartView,'rank');
assert.equal(priceMarks(C.historyPriceChart(rangeFixtures,'5','rank'),'rank').length,5);
assert(C.historyPriceChart([],'25','rank').includes('<option value="rank" selected>'));
console.log('Career chart view: prices-only and rank-only, independent axes and range, win rate, coverage, empty states and URL selection');

for(const discipline of ['singles','doubles'])for(const side of [0,1])for(const winner of [true,false]){
 const html=C.matchHTML({...chartMatch,discipline,side,winner,played:true},p);
 const expectedA=side===0?winner:!winner;
 const prices=[...html.matchAll(/<td class="career-price-cell career-price-([ab])" title="[^"]+"><b class="career-price-highlight career-price-(win|loss)" style="background-color:([^;]+);color:#000000;[^"]+">([^<]+)/g)];
 assert.equal(prices.length,2);
 assert.equal(prices[0][1],'a');assert.equal(prices[1][1],'b');
 assert.equal(prices[0][2],expectedA?'win':'loss');assert.equal(prices[1][2],expectedA?'loss':'win');
 assert.equal(prices[0][3],expectedA?'#87CEEB':'#FCE1E7');assert.equal(prices[1][3],expectedA?'#FCE1E7':'#87CEEB');
 assert.equal(prices[0][4],'2.60');assert.equal(prices[1][4],'1.55');
 assert(!/<td class="career-price-cell[^>]*style=/.test(html),'price cells must retain normal background');
 assert(/career-price-a[^]*?<\/td><td class="career-price-cell career-price-b/.test(html));
}
for(const patch of [{status:'walkover'},{status:'scheduled'},{winner:null},{played:false},{warning:'identity conflict'},{prices:null},{prices:{values:[1.5]}},{prices:{values:[1.5,null]}}]){
 const html=C.matchHTML({...chartMatch,...patch},p);
 assert(!html.includes('career-price-win')&&!html.includes('career-price-loss'));
}
const careerSource=fs.readFileSync('dist/career-matches.js','utf8');
assert(careerSource.includes("header('อันดับ B ณ ช่วงแข่ง','rankB')+header('ราคา A','priceA')+header('ราคา B','priceB')"));
console.log('Adjacent historical price columns, exact A/B outcome mapping, black text, missing and unconfirmed neutral');

const exportFixtures=Array.from({length:40},(_,i)=>({...chartMatch,id:'csv-'+i,discipline:i<32?'singles':'doubles',gender:i<32?'women':i<36?'women':'mixed',date:'2026-11-'+String(i%20+1).padStart(2,'0'),eventTitle:'รายการ, "ทดสอบ"',surface:'HARD',opponents:[],ownMembers:[],ownRank:12,ownPrice:1.55,opponentPrice:2.6,people:[[{name:'Opponent',country:'TH',age:24}],[{name:'Selected'}]],ranks:[[{rank:104,date:'2026-10-30'}],[{rank:12}]],score:'6-4 6-3'}));
assert.equal(C.historyExportRows(exportFixtures,{filter:'singles',page:1},'current').length,32);
assert.equal(C.historyExportRows(exportFixtures,{filter:'singles',page:1},'all').length,40);
assert.equal(C.historyExportRows(exportFixtures,{filter:'singles'},'doubles').length,8);
assert.equal(C.historyExportRows(exportFixtures,{},'doubles-mixed').length,4);
assert.equal(C.historyExportRows(exportFixtures,{surface:'CLAY'},'all').length,0);
assert.equal(C.historyExportRows(exportFixtures,{from:'2026-11-20'},'all').length,2);
assert.equal(C.historyExportType('__proto__'),'current');
assert.equal(C.queryOptions(new URLSearchParams('h_exportType=doubles')).exportType,'doubles');
const csvRows=C.historyExportRows(exportFixtures,{sort:'date',dir:'asc'},'all');
const csv=C.historyCSV(csvRows,p,'2026','season',true);
assert(csv.startsWith('\uFEFF"MatchID"'));
assert.equal(csv.trimEnd().split('\r\n').length,41);
assert(csv.includes('"รายการ, ""ทดสอบ"""'));
assert(csv.includes('"A1_RankAtMatch"')&&csv.includes('"B2_RankSource"'));
assert(csv.includes('"PriceA","PriceB"'));
assert(csv.includes('"2.6","1.55"'));
assert(csv.includes('"season","yes"'));
assert(csv.includes('"B","won","completed"'));
const hostile=C.historyCSV([{...exportFixtures[0],eventTitle:'=HYPERLINK("evil")',prices:null,score:'-1+1'}],p,'2026');
assert(hostile.includes('"\'=HYPERLINK(""evil"")"'));
assert(hostile.includes('"\'-1+1"'));
assert(!hostile.includes('"undefined"')&&!hostile.includes('"NaN"'));
const blank=C.historyCSV([{...exportFixtures[0],winner:null,status:'scheduled'}],p,'2026');
assert(blank.includes('"","pending","scheduled"'));
console.log('Career CSV: category override, filters and sorting, all pages, Thai BOM, quote escaping, source-side prices, partial archive, missing and unsafe text');

const exportOpts={filter:'singles',surface:'CLAY',from:'2026-11-20',result:'lost',sort:'date',dir:'asc',page:1,chartRange:'5'};
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'all','filtered').length,0);
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'all','archive').length,40);
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'current','archive').length,32);
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'doubles','archive').length,8);
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'doubles-mixed','archive').length,4);
assert.equal(C.historyExportRows(exportFixtures,exportOpts,'all','invalid').length,0);
assert.equal(C.historyExportScope('__proto__'),'filtered');
assert.equal(C.queryOptions(new URLSearchParams('h_exportScope=archive')).exportScope,'archive');
const summary=C.historyExportSummary([...exportFixtures,{...exportFixtures[0],id:'unknown-type',gender:'unknown',prices:null,ownRank:null}]);
assert.equal(summary.total,41);
assert.equal(summary.byType['singles-women'],32);
assert.equal(summary.byType['doubles-women'],4);
assert.equal(summary.byType['doubles-mixed'],4);
assert.equal(summary.byType.unconfirmed,1);
assert.equal(summary.priced,40);
assert.equal(summary.ranked,40);
assert.equal(C.historyExportSummary([]).total,0);
const sortedExport=C.historyExportRows(exportFixtures,exportOpts,'all','archive');
assert.equal(sortedExport[0].date,'2026-11-01');
assert.equal(sortedExport.at(-1).date,'2026-11-20');
assert.equal(exportFixtures.length,40);
console.log('Career CSV scope: preserve or ignore other filters explicitly, all pages, independent type selection, counts and coverage, sort preserved');
