const fs=require('fs'),vm=require('vm'),z=require('zlib'),assert=require('assert');const c={window:{},Intl,Date,Map,Set};vm.createContext(c);vm.runInContext(fs.readFileSync('dist/rank-chart.js','utf8'),c);vm.runInContext(fs.readFileSync('dist/rank-history-charts.js','utf8'),c);const R=c.window.RallybookRankHistory;
let count=0;for(const gender of ['men','women'])for(const discipline of ['singles','doubles']){const doc=JSON.parse(z.gunzipSync(fs.readFileSync(`dist/rank-chart-history/${gender}-${discipline}.json.gz`)));const url=Object.keys(doc.players)[0];for(const period of ['week','month']){const row=R.series(doc,url,'2026',period);const jan=new Date('2026-01-01T00:00:00Z'),first=+jan-((jan.getUTCDay()+6)%7)*86400000,expectedWeeks=Math.floor((Date.parse(doc.today+'T00:00:00Z')-first)/(7*86400000))+1;assert.equal(row.length,period==='week'?expectedWeeks:Number(doc.today.slice(5,7)));for(const p of row){if(p.value>0){const i=doc.publications.findIndex(d=>d[0]===p.publication);assert.equal(new Map(doc.players[url]).get(i),p.value);assert(p.publication<=p.end);count++}}const html=R.chart([{name:'Test & Player'}],[row],true);assert(!html.includes('NaN'));assert(html.includes('Test &amp; Player'));assert(html.includes('tabindex="0"'));assert.equal((html.match(/<circle /g)||[]).length,row.filter(p=>p.value>0).length);assert.equal((R.chart([{name:'Test'}],[row],false).match(/fill="white"/g)||[]).length,0)}}
const fixture={today:'2026-02-15',calendarVerified:true,expected:['2026-01-05','2026-01-19','2026-02-02'],publications:[['2026-01-05','https://example.test',true],['2026-02-02','https://example.test',false]],players:{'https://example.test/p/':[[0,10]]}};const weeks=R.series(fixture,'https://example.test/p/?t=doubles','2026','week');assert.equal(weeks.find(p=>p.start==='2026-01-12').value,10);assert.equal(weeks.find(p=>p.start==='2026-01-19').value,null);assert.equal(weeks.find(p=>p.start==='2026-02-02').value,null);assert.equal(R.series(fixture,'https://example.test/p/','2026','month')[0].value,null);assert.equal(R.periods('2025','month','2026-11-15').length,12);assert.equal(R.periods('2027','month','2026-11-15').length,0);
console.log('PASS: four categories; weekly/monthly exact publication ranks; gaps, held publications, positive-only unknowns, escaped names, point labels and keyboard targets;',count,'verified plotted periods');

const make=(value,i,pub=i)=>({value,status:value===null?'unknown':'ranked',label:'P'+i,start:'2026-01-'+String(i+1).padStart(2,'0'),end:'2026-01-'+String(i+1).padStart(2,'0'),publication:value===null?null:'2026-01-'+String(pub+1).padStart(2,'0')});
const comboRow=[make(100,0),make(90,1),make(92,2),make(92,3),make(92,4,3),make(null,5),make(80,6)];
const combo=R.combinedHtml([{name:'A & B'}],[comboRow],true);
assert.equal((combo.match(/data-rh-combined/g)||[]).length,1);
assert.equal((combo.match(/data-rh-bar="/g)||[]).length,3);
assert.equal((combo.match(/data-rh-bar-label="/g)||[]).length,3);
assert.equal((combo.match(/data-rh-rank-label="/g)||[]).length,6);
assert(combo.includes('A &amp; B')&&combo.includes('คงเดิม')&&combo.includes('แกนขวา'));
assert(!combo.includes('NaN')&&!combo.includes('Infinity'));
assert.equal((combo.match(/data-rh-rank-line d="([^"]+)"/)[1].match(/M/g)||[]).length,2);
assert.equal((R.combinedChart({name:'A'},comboRow,false).match(/data-rh-rank-label="/g)||[]).length,0);
assert(R.combinedChart({name:'A'},[make(null,0)]).includes('ยังไม่มีอันดับ'));
console.log('PASS: dual axes, one shared calendar, centered bar indicators, rank point labels, held publication and gap handling');

const stats=R.combinedStats(comboRow);
assert.equal(stats.latest.value,80);assert.equal(stats.best,80);assert.equal(stats.worst,100);
assert.equal(stats.up,1);assert.equal(stats.down,1);assert.equal(stats.same,1);assert.equal(stats.held,1);assert.equal(stats.comparable,3);
assert.equal(R.combinedStats([make(null,0)]).best,null);
assert(combo.includes('data-rh-summary')&&combo.includes('role="button" data-rh-bar'));
assert.equal(R.rankAxisStep(80),20);assert.equal(R.rankAxisStep(0),1);
const edge=R.combinedChart({name:'Rank 1'},[make(1,0),make(1,1)]);
assert(edge.includes('data-rh-summary')&&!edge.includes('NaN')&&!edge.includes('Infinity'));
console.log('PASS: ranking summaries, accessible movement bars, axis intervals, rank 1 and empty periods');

const sliced=R.selectRankRange([comboRow,comboRow.slice()],'last3','month');
assert.equal(sliced[0].length,3);assert.equal(sliced[1].length,3);assert.equal(sliced[0][0],comboRow[4]);assert.equal(comboRow.length,7);
assert.equal(R.movementSeries(sliced[0])[0].delta,null);
assert.equal(R.selectRankRange([comboRow],'last4','week')[0].length,4);
assert.equal(R.selectRankRange([comboRow],'last26','week')[0].length,7);
assert.equal(R.selectRankRange([comboRow],'last4','month')[0].length,7);
assert(R.rankRangeOptions('week').some(([v])=>v==='last12'));assert(!R.rankRangeOptions('month').some(([v])=>v==='last12'));
assert(R.combinedChart({name:'A'},comboRow).includes('data-rh-bar-label="1"><title>'));
console.log('PASS: range filters, aligned periods, first-period no invented delta and clickable center labels');

const dateRows=[[{end:'2026-01-31'},{end:'2026-02-28'},{end:'2026-03-31'}]];
assert.equal(R.selectRankDates(dateRows,'2026-01-15','2026-03-15')[0].length,2);
assert.equal(R.selectRankDates(dateRows,'2026-03-01','2026-03-15')[0].length,0);
assert.equal(R.selectRankDates(dateRows,'2026-02-28','2026-02-28')[0].length,1);
assert.throws(()=>R.selectRankDates(dateRows,'2026-02-30','2026-03-31'));
assert.throws(()=>R.selectRankDates(dateRows,'2026-03-31','2026-01-01'));
assert(R.rankRangeOptions('week').some(([key])=>key==='custom'));
assert(R.rankRangeOptions('month').some(([key])=>key==='custom'));
console.log('PASS: custom period-end date ranges, inclusive boundaries, invalid dates and no future observations');

const exportPlayers=[{name:'=unsafe',gender:'men',url:'https://example.test/p/'},{name:'B',gender:'women'}];
const exportSheets=R.rankExportSheets(exportPlayers,[comboRow,[make(7,0),make(9,1)]],{year:'2026',period:'week',kind:'doubles'});
assert.equal(exportSheets.length,2);assert.equal(exportSheets[0].rows.length,10);
assert.equal(exportSheets[0].rows[2][9],10);assert.equal(exportSheets[0].rows[3][9],-2);assert.equal(exportSheets[0].rows[4][9],0);
assert.equal(exportSheets[0].rows[5][9],null);assert.equal(exportSheets[0].rows[6][8],null);
assert.equal(exportSheets[1].rows[1][8],80);assert.equal(exportSheets[1].rows[2][8],7);
const exportCSV=R.rankCSV(exportSheets[0]);assert(exportCSV.startsWith('\uFEFF'));assert(exportCSV.includes('"-2"'));assert(exportCSV.includes('"\'=unsafe"'));
assert.equal(R.rankExportSheets(exportPlayers.slice(0,1),[comboRow.slice(-3)],{period:'month'})[0].rows.length,4);
console.log('PASS: ranking export scope, summary/detail reconciliation, numeric deltas, missing values and safe UTF-8 CSV');

const imageSvg=R.rankImageSVG({name:'A & B'},comboRow,true,{kind:'doubles',period:'week'});
assert(imageSvg.startsWith('<svg xmlns="http://www.w3.org/2000/svg"'));
assert(imageSvg.includes('A &amp; B')&&imageSvg.includes('คู่รายบุคคล')&&imageSvg.includes('รายสัปดาห์'));
assert(imageSvg.includes('fill="#ffffff"')&&imageSvg.includes('อันดับจริง'));
assert.equal((imageSvg.match(/data-rh-bar="/g)||[]).length,3);
assert.equal((imageSvg.match(/data-rh-rank-label="/g)||[]).length,6);
assert.equal((R.rankImageSVG({name:'A'},comboRow,false).match(/data-rh-rank-label="/g)||[]).length,0);
assert.throws(()=>R.rankImageSVG({name:'A'},[make(null,0)]));
assert.equal((R.combinedHtml([{name:'A'}],[comboRow]).match(/data-rh-image=/g)||[]).length,2);
assert.equal((R.combinedHtml([{name:'A'}],[[make(null,0)]]).match(/data-rh-image=/g)||[]).length,0);
const pngSmall=R.rankImageSize(984,466);assert.equal(pngSmall.width,1968);assert.equal(pngSmall.height,932);
const pngLarge=R.rankImageSize(5500,466);assert(pngLarge.width<=8192&&pngLarge.width*pngLarge.height<=16000000);
assert.throws(()=>R.rankImageSize(0,466));
console.log('PASS: standalone SVG, full chart scope, indicator visibility, per-player export controls and bounded PNG dimensions');

const crossDoc={today:'2026-01-20',calendarVerified:true,expected:['2025-12-22','2025-12-29','2026-01-05','2026-01-12','2026-01-19'],publications:['2025-12-22','2025-12-29','2026-01-05','2026-01-12','2026-01-19'].map(d=>[d,'https://example.test',true]),players:{'https://example.test/cross/':[[0,100],[1,95],[2,90],[3,85],[4,80]]}};
const cross=R.multiYearSeries(crossDoc,'https://example.test/cross/','2025','2026','week');
assert.equal(cross.filter(p=>p.start==='2025-12-29').length,1);
assert.equal(cross.at(-1).end,'2026-01-20');assert.equal(cross.at(-1).value,80);
assert.equal(new Set(cross.map(p=>p.start)).size,cross.length);
assert.equal(R.annualRankRows(cross).length,2);
assert.equal(R.annualRankRows(cross)[1].best,80);
assert.equal(R.multiYearSeries(crossDoc,'https://example.test/cross/','2025','2026','month').length,13);
assert.throws(()=>R.multiYearSeries(crossDoc,'https://example.test/cross/','2020','2026','week'));
assert.equal(R.yearEndChoices('2022',['2026']).length,5);
assert.equal(R.rankExportSheets([{name:'A'}],[cross],{year:'2025–2026',period:'week'}).length,3);
console.log('PASS: multi-year calendar, boundary-week deduplication, actual publication cutoff, annual comparison and export');

const trendRow=[make(100,0),make(90,1),make(80,2),make(null,3),make(60,4),make(65,5),{...make(0,6),status:'unranked'},make(50,7)];
const trend=R.rankTrend(trendRow);
assert.equal(trend.endpointChange,50);assert.equal(trend.observedNet,15);
assert.equal(trend.biggestUp,10);assert.equal(trend.biggestDown,-5);
assert.equal(trend.longestUp,2);assert.equal(trend.longestDown,1);
assert.equal(trend.ranked,6);assert.equal(trend.unranked,1);assert.equal(trend.unknown,1);
assert.equal(trend.coverage,87.5);assert.equal(trend.comparisonCoverage,300/7);
assert.equal(trend.bands.reduce((n,b)=>n+b.count,0),trend.ranked);
assert.equal(R.rankTrend([]).coverage,null);assert.equal(R.rankTrend([make(10,0)]).observedNet,null);
assert.equal(R.rankTrend([make(100,0),make(90,1),make(90,2,1),make(80,3)]).longestUp,2);
const trendSheet=R.rankExportSheets([{name:'A'}],[trendRow],{year:'2026'})[1];
assert.equal(trendSheet.rows[1][19],50);assert.equal(trendSheet.rows[1][20],15);
assert.equal(trendSheet.rows[0].length,trendSheet.rows[1].length);
assert(R.rankTrendHtml([{name:'A & B'}],[trendRow]).includes('A &amp; B'));
console.log('PASS: rank trend endpoints versus verified deltas, streaks, gap handling, status coverage, band reconciliation and Excel summary');

const bestDoc={today:'2026-02-20',expected:['2025-12-29','2026-01-05','2026-01-12','2026-01-19','2026-02-02','2026-02-09','2026-02-16'],publications:[['2025-12-29','https://example.test/old',true],['2026-01-05','https://example.test/a',true],['2026-01-12','https://example.test/b',true],['2026-01-19','https://example.test/c',true],['2026-02-02','https://example.test/d',true],['2026-02-09','https://example.test/e',false]],players:{'https://example.test/best/':[[0,100],[1,80],[2,60],[3,60]]}};
const bestEvidence=R.annualBestEvidence(bestDoc,'https://example.test/best/','2025-01-01','2026-12-31');
assert.equal(bestEvidence.length,2);assert.equal(bestEvidence[0].best,100);
assert.equal(bestEvidence[1].best,60);assert.equal(bestEvidence[1].bestCount,2);
assert.equal(bestEvidence[1].firstDate,'2026-01-12');assert.equal(bestEvidence[1].lastDate,'2026-01-19');
assert.equal(bestEvidence[1].source,'https://example.test/b');
assert.equal(bestEvidence[1].ranked,3);assert.equal(bestEvidence[1].unranked,1);assert.equal(bestEvidence[1].unknown,1);
assert.equal(bestEvidence[1].coverage,100*5/6);
assert.equal(R.annualBestEvidence(bestDoc,'https://example.test/best/','2026-01-01','2026-01-10')[0].best,80);
assert.equal(R.annualBestEvidence(bestDoc,'https://example.test/absent/','2026-01-01','2026-02-20')[0].best,null);
const conflicting={...bestDoc,publications:[...bestDoc.publications,['2026-01-12','https://example.test/conflict',true]],players:{'https://example.test/best/':[[0,100],[1,80],[2,60],[3,60],[6,1]]}};
assert.equal(R.annualBestEvidence(conflicting,'https://example.test/best/','2026-01-01','2026-02-20')[0].best,60);
assert.equal(R.annualBestEvidence(conflicting,'https://example.test/best/','2026-01-01','2026-02-20')[0].firstDate,'2026-01-19');
const bestSheets=R.rankExportSheets([{name:'A'}],[cross],{year:'2025–2026',annualEvidence:[bestEvidence]});
assert.equal(bestSheets.length,4);assert.equal(bestSheets[3].rows[2][3],60);
assert(R.annualBestHtml([{name:'A & B'}],[bestEvidence]).includes('A &amp; B'));
console.log('PASS: annual best archived rank, first/latest dates, repeated rank, missing publications, duplicate-date conflict, exact date cutoff and Excel evidence');

const dashboardEvidence=[{year:'2024',best:120,firstDate:'2024-05-01'},{year:'2025',best:null},{year:'2026',best:60,firstDate:'2026-05-01'}];
const dashboardChart=R.annualBestChart({name:'A & B'},dashboardEvidence);
assert.equal((dashboardChart.match(/data-rh-annual-point/g)||[]).length,2);
assert.equal((dashboardChart.match(/data-rh-annual-line d="([^"]+)"/)[1].match(/M/g)||[]).length,2);
assert(dashboardChart.includes('A &amp; B')&&!dashboardChart.includes('NaN'));
assert(R.annualBestChart({name:'A'},[{year:'2025',best:null}]).includes('ไม่มีอันดับ'));
const dashboard=R.rankDashboardOverview([{name:'A & B'}],[comboRow],[dashboardEvidence],{year:'2024–2026',kind:'singles',period:'month'});
assert.equal((dashboard.match(/data-rh-jump=/g)||[]).length,5);
assert(dashboard.includes('A &amp; B')&&dashboard.includes('2026-05-01')&&dashboard.includes('ดีที่สุดจากทุกประกาศในช่วง'));
assert(!dashboard.includes('undefined')&&!dashboard.includes('NaN'));
assert(R.combinedHtml([{name:'A'}],[comboRow]).includes('data-rh-main-chart'));
assert(R.annualBestHtml([{name:'A'}],[bestEvidence]).includes('data-rh-annual-chart'));
console.log('PASS: V10 integrated dashboard, actual annual chart, missing-year breaks, quick navigation, distinct archive/sample rank KPIs');


async function checkRankMount(R,env){
 const players=[{name:'Fixture & Player',url:'https://example.test/mount/',gender:'men'}],dates=['2026-01-26','2026-02-23','2026-03-30'];
 const doc={today:'2026-03-31',calendarVerified:true,expected:dates,publications:dates.map(d=>[d,'https://example.test/'+d,true]),players:{'https://example.test/mount/':[[0,100],[1,90],[2,80]]}};
 let fetches=0;
 env.window.RallybookHubCore={get:async()=>{fetches++;return doc}};
 const selectors=['kind','period','year','end-year','labels','range','from','to','body','detail','export-status','main-chart','trend','annual-best','history-table','export-area'];
 const nodes=Object.fromEntries(selectors.map(key=>[key,{value:'',innerHTML:'',textContent:'',dataset:{},scrollIntoView(){this.scrolled=true}}]));
 nodes.period.value='month';nodes.range.value='all';nodes.labels.checked=true;nodes['history-table'].tagName='DETAILS';
 const buttons=['xlsx','csv'].map(format=>({dataset:{rhExport:format},disabled:true}));
 const handlers={},downloads=[],blobs=[];
 env.document={createElement:()=>({click(){downloads.push(this.download)}})};
 env.Blob=class {constructor(parts,options){this.parts=parts;this.type=options.type}};
 env.URL={createObjectURL(blob){blobs.push(blob);return 'blob:fixture'},revokeObjectURL(){}};
 env.setTimeout=fn=>fn();
 const root={dataset:{rankHistory:R.placeholder(players,{year:'2026'}).match(/data-rank-history="(\d+)"/)[1]},isConnected:true,
 querySelector(sel){return nodes[sel.slice(9,-1)]},querySelectorAll(sel){return sel==='[data-rh-export]'?buttons:[]},addEventListener(type,fn){(handlers[type]||=[]).push(fn)}};
 await R.mount(root);
 assert(nodes.body.innerHTML.includes('data-rh-dashboard')&&nodes.body.innerHTML.includes('data-rh-combined'),nodes.body.textContent);
 assert(buttons.every(b=>!b.disabled));assert.equal(fetches,1);
 buttons[1].onclick();assert(downloads.at(-1).endsWith('.csv'));assert.equal(blobs.at(-1).parts[0].split('\r\n').length,4);
 nodes.range.value='custom';await handlers.change[0]();
 nodes.from.value='2026-02-01';nodes.to.value='2026-02-28';
 const pending=handlers.change[0]();assert(buttons.every(b=>b.disabled));await pending;
 assert(nodes.body.innerHTML.includes('#90'));assert(!nodes.body.innerHTML.includes('>100<'));
 buttons[1].onclick();assert.equal(blobs.at(-1).parts[0].split('\r\n').length,2);assert(blobs.at(-1).parts[0].includes('"90"'));
 assert(downloads.at(-1).includes('2026-02-01-2026-02-28'));
 const jump={dataset:{rhJump:'table'}};
 for(const fn of handlers.click)await fn({target:{closest:sel=>sel==='[data-rh-jump]'?jump:null}});
 assert(nodes['history-table'].open&&nodes['history-table'].scrolled);
 nodes.from.value='2026-03-01';nodes.to.value='2026-02-28';await handlers.change[0]();
 assert(buttons.every(b=>b.disabled));const before=downloads.length;buttons[1].onclick();assert.equal(downloads.length,before);
 assert(nodes.body.textContent.includes('กรุณาเลือกช่วงวันที่'));assert.equal(fetches,1);
 console.log('PASS: mounted dashboard filters, export disable during redraw, CSV scope, navigation, invalid date and memoized data');
}

(async()=>{const env={window:{},Intl,Date,Map,Set,console};vm.createContext(env);vm.runInContext(fs.readFileSync('dist/rank-history-charts.js','utf8'),env);await checkRankMount(env.window.RallybookRankHistory,env)})().catch(e=>{console.error(e);process.exitCode=1});

const indexedDoc={today:'2026-02-28',calendarVerified:true,expected:['2026-02-23','2026-01-26','2026-02-02','2026-02-23'],publications:[['2026-02-23','https://example.test/b',true],['2026-01-26','https://example.test/a',true]],players:{'https://example.test/index/':[[0,75],[1,100]]}};
const indexed=R.rankArchiveIndex(indexedDoc),again=R.rankArchiveIndex({...indexedDoc});
assert.equal(indexed.publications,again.publications);assert.equal(indexed.expected,again.expected);
assert.equal(R.rankDateBound(indexed.expected.dates,'2026-02-02'),1);assert.equal(R.rankDateBound(indexed.expected.dates,'2026-02-02',true),2);
assert.equal(R.rankDateBound([], '2026-01-01',true),0);
assert.equal(R.series(indexedDoc,'https://example.test/index/','2026','month')[0].value,100);
assert.equal(R.series(indexedDoc,'https://example.test/index/','2026','month')[1].value,75);
const evIndex=R.annualBestEvidence(indexedDoc,'https://example.test/index/','2026-01-01','2026-02-28')[0];
assert.equal(evIndex.best,75);assert.equal(evIndex.expected,3);assert.equal(evIndex.coverage,200/3);
assert.equal(indexedDoc.publications[0][0],'2026-02-23');
assert.notEqual(R.rankArchiveIndex({...indexedDoc,publications:indexedDoc.publications.slice()}).publications,indexed.publications);
console.log('PASS: V12 shared archive indexes, unsorted sources, unique expected dates, exact binary search boundaries, no archive mutation');
