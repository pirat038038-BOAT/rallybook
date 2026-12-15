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
assert.deepEqual(Array.from(dashboard.matchAll(/data-rh-jump="([^"]+)"/g),m=>m[1]),['chart','trend','alerts','best','table','export']);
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
 // Whole-archive quality and coverage panels intentionally ignore the chart date filter.
 const history=nodes.body.innerHTML.match(/<details open data-rh-history-table>[\s\S]*?<\/details>/)?.[0];
 assert(history&&history.includes('<b>#90</b>'));
 assert(!history.includes('<b>#100</b>')&&!history.includes('<b>#80</b>'));
 assert(history.includes('2026-02-23')&&!history.includes('2026-01-26')&&!history.includes('2026-03-30'));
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

const viewRow=Array.from({length:12},(_,i)=>make(100-i,i));
const viewport=R.rankViewAction(12,{},'in');
assert.equal(viewport.start,6);assert.equal(viewport.count,6);
assert.equal(R.rankViewAction(12,viewport,'left').start,3);
assert.equal(R.rankViewAction(12,viewport,'right').start,6);
assert.equal(R.rankViewAction(12,viewport,'first').start,0);
assert.equal(R.rankViewAction(12,viewport,'out').count,12);
assert.equal(R.rankViewAction(12,viewport,'reset').start,0);
assert.equal(R.rankViewAction(12,viewport,'reset').count,12);
assert.equal(R.rankViewAction(2,{},'in').count,2);
assert.equal(R.rankViewAction(0,{},'in').count,0);
const zoomChart=R.combinedChart({name:'A'},viewRow,true,viewport);
assert.equal((zoomChart.match(/data-rh-bar="/g)||[]).length,6);
assert.equal((zoomChart.match(/data-rh-rank-label="/g)||[]).length,6);
assert(zoomChart.includes('P6')&&!zoomChart.includes('>P5<')&&zoomChart.includes('11 / 11'));
assert.equal((R.rankImageSVG({name:'A'},viewRow).match(/data-rh-rank-label="/g)||[]).length,12);
assert.equal(R.rankExportSheets([{name:'A'}],[viewRow])[0].rows.length,13);
assert(R.combinedHtml([{name:'A'}],[viewRow]).includes('data-rh-view-panel'));
console.log('PASS: V13 viewport zoom, pan, boundaries, first visible delta preserved, full scope summary and exports');

const comparePlayers=[{name:'A & B',gender:'men'},{name:'C',gender:'men'},{name:'D',gender:'women'}];
const compareRows=[[make(10,0),make(20,1),make(20,2,1),make(null,3),make(30,4)],[make(15,0),make(15,1),make(15,2,1),make(10,3),make(30,4)],[make(1,0)]];
const pairStats=R.rankComparisonPairs(comparePlayers,compareRows);
assert.equal(pairStats[0].comparable,3);assert.equal(pairStats[0].aheadA,1);assert.equal(pairStats[0].aheadB,1);assert.equal(pairStats[0].ties,1);
assert.equal(pairStats[0].latest.gap,0);assert.equal(pairStats[1].sameList,false);assert.equal(pairStats[1].comparable,0);
assert.equal(R.rankComparisonPairs(comparePlayers.slice(0,2),[[make(10,1,0)],[make(15,1)]])[0].comparable,0);
const comparisonHtml=R.rankComparisonHtml(comparePlayers,compareRows);
assert(comparisonHtml.includes('A &amp; B')&&comparisonHtml.includes('data-rh-compare-chart'));
assert.equal((comparisonHtml.match(/data-rh-compare-toggle=/g)||[]).length,3);
assert.equal((R.rankComparisonChart(comparePlayers,compareRows,true,[1]).match(/data-rh-compare-line=/g)||[]).length,1);
assert.equal((comparisonHtml.match(/data-rh-compare-line="0" d="([^"]+)"/)[1].match(/M/g)||[]).length,2);
assert.equal(R.rankComparisonHtml(comparePlayers.slice(0,1),compareRows.slice(0,1)),'');
console.log('PASS: V14 shared axes, selected series, same-publication comparison, held-date deduplication, cross-list exclusion and gaps');

const nativeSheets=R.rankExportSheets([{name:'A & B'}],[comboRow],{year:'2026',nativeCharts:true});
const native=nativeSheets.at(-1);
assert.equal(native.chart.kind,'rankingCombo');
assert.equal(native.rows[2][1],10);assert.equal(native.rows[3][2],-2);assert.equal(native.rows[4][3],0);
assert.equal(native.rows[5][3],null);assert.equal(native.rows[6][4],null);
assert.equal(R.rankNativeChartSheets([{name:'A'}],[[make(null,0)]]).length,0);
const excelEnv={window:{},document:{addEventListener(){},readyState:'loading'},TextEncoder:require('util').TextEncoder};
vm.createContext(excelEnv);vm.runInContext(fs.readFileSync('dist/excel-export.js','utf8'),excelEnv);
const nativeWorkbook=Buffer.from(excelEnv.window.RallybookExcel.workbook(nativeSheets));
const entries=new Map();for(let offset=0;nativeWorkbook.readUInt32LE(offset)===0x04034b50;){
 const length=nativeWorkbook.readUInt32LE(offset+18),nameLength=nativeWorkbook.readUInt16LE(offset+26),extraLength=nativeWorkbook.readUInt16LE(offset+28),name=nativeWorkbook.toString('utf8',offset+30,offset+30+nameLength),start=offset+30+nameLength+extraLength;
 entries.set(name,nativeWorkbook.toString('utf8',start,start+length));offset=start+length;
}
const nativeXml=entries.get('xl/charts/chart3.xml');
assert(nativeXml.includes('<c:barChart>')&&nativeXml.includes('<c:lineChart>'));
assert(nativeXml.includes('orientation val="maxMin"')&&nativeXml.includes('axPos val="r"'));
assert(nativeXml.includes('dLblPos val="ctr"')&&nativeXml.includes('dLblPos val="t"'));
assert(nativeXml.includes('$E$2:$E$8')&&nativeXml.includes('c:dispBlanksAs val="gap"'));
assert(nativeXml.includes('<c:pt idx="2"><c:v>-2</c:v>')&&nativeXml.includes('<c:pt idx="3"><c:v>0</c:v>'));
assert(entries.get('xl/worksheets/sheet3.xml').includes('<drawing r:id="rId1"/>'));
assert(entries.has('xl/drawings/_rels/drawing3.xml.rels'));
console.log('PASS: V15 editable native Excel combination chart package, primary/secondary axis, worksheet references, signed values, zero and blank gaps');

const auditDates=['2026-01-05','2026-01-12','2026-01-19','2026-01-26','2026-02-02','2026-02-09','2026-02-16'];
const auditDoc={today:'2026-02-10',calendarVerified:true,expected:auditDates,publications:[[auditDates[0],'https://example.test/a',true],[auditDates[1],'',true],[auditDates[3],'',false],[auditDates[4],'',true],[auditDates[4],'',true],[auditDates[5],'',true],['2026-02-03','',true]],players:{'https://example.test/audit/':[[0,80],[5,-1],[6,90]]}};
const auditResult=R.rankCoverageAudit(auditDoc,'https://example.test/audit/','2026-01-01','2026-02-28');
assert.equal(auditResult.expected,6);assert.equal(auditResult.ranked,1);assert.equal(auditResult.unranked,1);
assert.equal(auditResult.missing,1);assert.equal(auditResult.incomplete,1);assert.equal(auditResult.duplicate,1);assert.equal(auditResult.invalid,1);
assert.equal(auditResult.unexpected,1);assert.equal(auditResult.additional,4);assert.equal(auditResult.coverage,100*2/6);
assert.equal(auditResult.ranked+auditResult.unranked+auditResult.missing+auditResult.incomplete+auditResult.duplicate+auditResult.invalid,auditResult.expected);
assert.equal(R.rankCoverageAudit(auditDoc,'https://example.test/audit/','2026-02-11','2026-02-28').coverage,null);
assert.equal(R.rankCoverageAudit({...auditDoc,calendarVerified:false},'https://example.test/audit/','2026-01-01','2026-02-28').calendarVerified,false);
const auditConflict={...auditDoc,publications:auditDoc.publications.filter(p=>p[0]!=='2026-02-03')};
assert.equal(R.series(auditConflict,'https://example.test/audit/','2026','week').find(p=>p.start===auditDates[4]).value,null);
const auditSheets=R.rankExportSheets([{name:'A'}],[[]],{coverageAudits:[auditResult]});
assert.equal(auditSheets.at(-2).name,'Coverage summary');assert.equal(auditSheets.at(-1).name,'Publication audit');assert.equal(auditSheets.at(-1).rows.length,8);
assert(R.rankCoverageHtml([{name:'A & B'}],[auditResult]).includes('A &amp; B'));
console.log('PASS: V16 historical coverage reconciliation, publication conflicts, missing and invalid records, target gap, future cutoff and Excel audit');

const mobileView=R.rankInitialView(12,true);
assert.equal(mobileView.start,8);assert.equal(mobileView.count,4);assert.equal(mobileView.compact,true);
assert.equal(R.rankInitialView(2,true).count,2);assert.equal(R.rankInitialView(0,true).count,0);
assert.equal(R.rankInitialView(12,false).count,12);
assert(R.rankViewDisabled(12,mobileView,'in'));assert(!R.rankViewDisabled(12,mobileView,'left'));assert(!R.rankViewDisabled(12,mobileView,'reset'));
const mobileMarkup=R.combinedHtml([{name:'A'}],[viewRow],true,true);
assert(mobileMarkup.includes('viewBox="0 0 400 356"')&&mobileMarkup.includes('แสดงช่วง 9–12 / 12'));
assert.equal((mobileMarkup.match(/data-rh-rank-label="/g)||[]).length,4);
assert(mobileMarkup.includes('data-rh-local-detail')&&mobileMarkup.includes('11 / 11'));
assert.equal((R.combinedHtml([{name:'A'}],[viewRow]).match(/data-rh-rank-label="/g)||[]).length,12);
assert.equal((R.rankImageSVG({name:'A'},viewRow).match(/data-rh-rank-label="/g)||[]).length,12);
const mobileCSS=fs.readFileSync('dist/rank-history-charts.css','utf8');
assert(mobileCSS.includes('@media(max-width:600px)')&&mobileCSS.includes('min-height:44px')&&mobileCSS.includes('overscroll-behavior-x:contain'));
console.log('PASS: V17 compact mobile viewport, control boundaries, local detail, full-scope indicators and exports, responsive CSS');

const masterPlayers=[{name:'A',gender:'men'},{name:'B',gender:'men'}],masterRows=[[],[]];
const masterAuditBase={rows:[],ranked:0,unranked:0,missing:0,duplicate:0,incomplete:0,invalid:0,unexpected:0,target:90};
const masterAudits=[{...masterAuditBase,expected:10,verified:9,coverage:90,calendarVerified:true},{...masterAuditBase,expected:90,verified:45,coverage:50,calendarVerified:false}];
const master=R.rankMasterSummary(masterPlayers,masterRows,masterAudits);
assert.equal(master.expected,100);assert.equal(master.verified,54);assert.equal(master.coverage,54);
assert.equal(master.belowTarget,0);assert.equal(master.unknownTarget,1);assert.equal(master.unverifiedCalendars,1);
assert.equal(R.rankMasterSummary(masterPlayers,masterRows,[]).coverage,null);
assert.equal(R.rankMasterSummary(masterPlayers,masterRows,[masterAudits[0],{...masterAudits[1],calendarVerified:true}]).belowTarget,1);
const masterMarkup=R.rankMasterHtml(masterPlayers,masterRows,masterAudits,{year:'2025–2026',auditFrom:'2025-01-01',auditTo:'2026-12-31'});
assert(masterMarkup.includes('54.00%')&&masterMarkup.includes('data-rh-jump="coverage"')&&masterMarkup.includes('data-rh-jump="comparison"')&&masterMarkup.includes('data-rh-jump="annual"'));
assert(!R.rankMasterHtml(masterPlayers.slice(0,1),[[]],[masterAudits[0]],{year:'2026'}).includes('data-rh-jump="comparison"'));
const masterSheets=R.rankExportSheets(masterPlayers,masterRows,{master:true,coverageAudits:masterAudits});
assert.equal(masterSheets.find(s=>s.name==='Master overview').rows.find(r=>r[0]==='Coverage ถ่วงน้ำหนัก (%)')[1],54);
assert.equal(masterSheets.find(s=>s.name==='Player comparison').rows.length,2);
console.log('PASS: V18 weighted master coverage, unconfirmed calendar classification, scoped navigation and workbook summary/pair sheets');

const qualityFixture={today:'2026-02-01',calendarVerified:true,expected:['2026-01-05','2026-01-05','2026-01-12','bad'],publications:[['2026-01-05','',true],['2026-01-05','',false],['2026-01-19','',true]],players:{'https://example.test/a/':[[0,10],[0,11],[8,15],[1,0],[2]],'https://example.test/a?x':null}};
const quality=R.rankDatabaseQuality(qualityFixture);
assert.equal(quality.records,5);assert.equal(quality.validRecords,1);
for(const key of ['duplicateProfileKey','invalidProfile','missingPublication','duplicatePublicationDate','unexpectedPublication','invalidExpectedDate','duplicateExpectedDate','invalidRank','badReference','duplicateReference','malformedRecord','incompletePublication'])assert.equal(quality[key],1,key);
assert.equal(quality.issueCount,12);assert.equal(quality.recordQuality,20);
assert.equal(R.rankDatabaseQuality(qualityFixture),quality);
const manyIssues=R.rankDatabaseQuality({...qualityFixture,players:{'https://example.test/b/':Array.from({length:250},()=>[99,-1])}});
assert.equal(manyIssues.badReference,250);assert.equal(manyIssues.invalidRank,250);assert.equal(manyIssues.issues.length,200);assert.equal(manyIssues.omitted,manyIssues.issueCount-200);
const archiveQuality=R.rankQualityArchives([{gender:'men'},{gender:'men'}],[qualityFixture,qualityFixture],'singles');
assert.equal(archiveQuality.length,1);
assert(R.rankQualityHtml(archiveQuality).includes('Ranking Database Quality Center'));
const qualitySheets=R.rankExportSheets([],[],{qualityArchives:archiveQuality});
assert.equal(qualitySheets.at(-2).name,'Database quality');assert.equal(qualitySheets.at(-1).rows.length,13);
console.log('PASS: V19 archive quality, issue sample cap, cache, unique archive and workbook reports');

const recoveryV20=require('./rank-recovery-v20.cjs'),recoveryUrl='https://example.test/player/';
const recoveryArchive={today:'2026-02-01',calendarVerified:true,expected:['2026-01-05','2026-01-12','2026-01-19','2026-01-26','2026-02-02'],publications:[['2026-01-05','https://example.test/a',true],['2026-01-12','https://example.test/b',false]],players:{[recoveryUrl]:[[0,12],[1,11]]}};
const recoverySnapshot=(date,rank)=>({date,gender:'men',discipline:'singles',complete:true,source:'https://example.test/source',players:{[recoveryUrl]:{rank}}});
const recoveryBefore=JSON.stringify(recoveryArchive);
const recoveryPlan=recoveryV20.planRecovery(recoveryArchive,'men-singles',[recoverySnapshot('2026-01-05',99),recoverySnapshot('2026-01-12',11),recoverySnapshot('2026-01-19',9),recoverySnapshot('2026-01-26',6),recoverySnapshot('2026-01-26',7),recoverySnapshot('2026-02-02',1)]);
assert.equal(recoveryPlan.ready.length,2);assert.equal(recoveryPlan.expected,4);
assert.equal(recoveryPlan.queue.map(r=>r.status).join(','),'ready_upgrade,ready_missing,candidate_conflict');
assert.equal(JSON.stringify(recoveryArchive),recoveryBefore);
assert.equal(recoveryV20.planRecovery(recoveryArchive,'men-singles',[recoverySnapshot('2026-01-12',5)]).queue[0].status,'would_change_verified_rank');
assert.equal(recoveryV20.planRecovery({...recoveryArchive,calendarVerified:false},'men-singles',[]).queue[0].status,'calendar_unverified');
assert.equal(recoveryV20.planRecovery(recoveryArchive,'men-singles',[{...recoverySnapshot('2026-01-12',11),complete:false}]).queue[0].status,'candidate_invalid');
assert.equal(recoveryV20.planRecovery(recoveryArchive,'men-singles',[{...recoverySnapshot('2026-01-12',11),gender:'women'}]).queue[0].status,'candidate_missing');
const recoveryPath=require('node:path'),recoveryDir=fs.mkdtempSync(recoveryPath.join(require('node:os').tmpdir(),'rallybook-rank-recovery-'));
try{
 const staged=recoveryV20.stageRecovery(recoveryPlan,recoveryDir);
 assert.equal(staged.length,2);assert(staged.every(x=>/^[a-f0-9]{64}$/.test(x.sha256)));
 assert.equal(JSON.parse(z.gunzipSync(fs.readFileSync(recoveryPath.join(recoveryDir,staged[0].file)))).players[recoveryUrl].rank,11);
 assert.throws(()=>recoveryV20.stageRecovery(recoveryPlan,recoveryDir),/Existing staged file/);
}finally{fs.rmSync(recoveryDir,{recursive:true,force:true})}
console.log('PASS: V20 recovery plan, trusted candidate schema, conflict blocks, immutable archive and no-overwrite staging');

const coverage21Doc={today:'2026-01-31',calendarVerified:true,expected:['2026-01-01','2026-01-02','2026-01-02','2026-01-03','2026-01-04','2026-02-01'],publications:[['2026-01-01','',true],['2026-01-02','',false],['2026-01-03','',true],['2026-01-03','',true]],players:{}};
const coverage21=R.rankArchiveCoverage(coverage21Doc,'men-singles');
assert.equal(coverage21.expected,4);assert.equal(coverage21.complete,1);assert.equal(coverage21.partial,1);assert.equal(coverage21.missing,1);assert.equal(coverage21.conflict,1);
assert.equal(coverage21.coverage,25);assert.equal(coverage21.needed,3);
assert.equal(coverage21.queue[0].date,'2026-01-04');assert.equal(coverage21.queue.at(-1).action,'review_conflict');
assert.equal(R.rankArchiveCoverage({...coverage21Doc,calendarVerified:false},'men-singles').needed,null);
assert.equal(R.rankArchiveCoverage({...coverage21Doc,expected:[]},'men-singles').coverage,null);
const coverage21Sheets=R.rankCoverage21Sheets([coverage21,{key:'women-singles',error:'unavailable'}]);
assert.equal(coverage21Sheets[0].rows.length,3);assert.equal(coverage21Sheets[1].rows.length,4);
assert(R.rankCoverage21Html([coverage21]).includes('25.00%'));
for(const key of ['men-singles','women-singles','men-doubles','women-doubles']){
 const doc=JSON.parse(z.gunzipSync(fs.readFileSync('dist/rank-chart-history/'+key+'.json.gz')));
 const report=R.rankArchiveCoverage(doc,key);
 assert.equal(report.complete+report.partial+report.missing+report.conflict,report.expected);
 assert.equal(report.queue.length,report.expected-report.complete);
 const {queue,...summary}=report;
 console.log('V21_ARCHIVE_COVERAGE '+JSON.stringify(summary));
}
console.log('PASS: V21 four-category historical publication coverage, target gap, duplicate-date handling, future-date exclusion and recovery priority exports');

const v23CareerUrl='https://www.tennisexplorer.com/player/example/';
const v23CareerPlayer={name:'Example',url:v23CareerUrl,gender:'men'};
const v23CareerDoc={today:'2026-02-01',expected:['2026-01-05','2026-01-12'],publications:[['2026-01-05','https://example.test',true],['2026-01-12','https://example.test',true]],players:{[v23CareerUrl]:[[0,10],[1,5]]}};
const v23CareerResult=R.rankCareerArchiveCheck(v23CareerPlayer,v23CareerDoc,'singles',{}, {resolve:()=>({rank:8,confirmed:true,source:'ATP Official'})});
assert.equal(v23CareerResult.historyRank,5);assert.equal(v23CareerResult.historyDate,'2026-01-12');
assert.equal(v23CareerResult.comparison,'history_better');assert.equal(v23CareerResult.needsReview,true);
assert(R.rankCareerCheckHtml([v23CareerResult]).includes('รอตรวจ'));
assert.equal(R.rankCareerArchiveCheck(v23CareerPlayer,v23CareerDoc,'singles',{}, {resolve:()=>null}).comparison,'profile_missing');
console.log('PASS V23 complete archive career-high comparison');

const v24Url='https://example.test/player/';
const v24Dates=Array.from({length:9},(_,i)=>'2026-01-0'+(i+1));
const v24Doc={today:v24Dates[8],calendarVerified:true,expected:v24Dates,publications:v24Dates.filter((_,i)=>i!==5).map(d=>[d,'https://example.test',true]),players:{[v24Url]:[[1,100],[2,90],[4,95],[5,80],[6,85]]}};
const v24=R.rankMovementAlerts(v24Doc,v24Url,v24Dates[1],v24Dates[8]);
assert.equal(v24.rows.map(r=>r.event).join(','),'entry,up,drop,returning,unknown,unknown,down,drop');
assert.equal(v24.counts.newBest,2);assert.equal(v24.counts.drop,2);assert.equal(v24.rows[1].delta,10);
assert.equal(v24.rows[5].delta,null);assert.equal(v24.rows[5].newBest,true);
assert.equal(R.rankMovementAlerts(v24Doc,v24Url,v24Dates[2],v24Dates[2]).rows[0].delta,10);
assert.equal(R.rankMovementAlerts({...v24Doc,calendarVerified:false},v24Url,v24Dates[0],v24Dates[8]).counts.drop,0);
const v24Partial={...v24Doc,publications:v24Doc.publications.map(p=>p[0]===v24Dates[3]?[p[0],p[1],false]:p)};
assert.equal(R.rankMovementAlerts(v24Partial,v24Url,v24Dates[3],v24Dates[3]).rows[0].event,'unknown');
const v24Duplicate={...v24Doc,players:{[v24Url]:[...v24Doc.players[v24Url],[2,91]]}};
assert.equal(R.rankMovementAlerts(v24Duplicate,v24Url,v24Dates[2],v24Dates[2]).rows[0].event,'unknown');
assert.equal(R.rankMovementAlerts(v24Doc,v24Url,'2026-01-10','2026-01-31').rows.length,0);
assert.equal(R.rankAlertSheets([{name:'Test'}],[v24])[1].rows.length,9);
assert(R.rankAlertsHtml([{name:'A & B'}],[v24]).includes('A &amp; B'));
console.log('PASS V24 exact publication transitions, pre-filter baseline, entry/return/drop, missing and partial data, duplicate references, archive-best evidence and export');

const moversDoc={today:'2026-02-01',calendarVerified:true,expected:['2026-01-05','2026-01-12','2026-02-02'],publications:[['2026-01-05','',true],['2026-01-12','',true]],players:{'https://example.test/a/':[[0,10],[1,5]],'https://example.test/b/':[[0,5],[1,10]],'https://example.test/c/':[[1,20]],'https://example.test/d/':[[0,21]],'https://example.test/e/':[[0,40],[1,40]],'https://example.test/f/':[[0,9],[0,8]]}};
const moversReport=R.rankLatestMovers(moversDoc,'men-singles');
assert.equal(moversReport.status,'ready');assert.equal(moversReport.date,'2026-01-12');assert.equal(moversReport.rows.length,4);
for(const key of ['up','down','same','entry','drop','invalid'])assert.equal(moversReport.counts[key],1,key);
const moversMissing=R.rankLatestMovers({...moversDoc,publications:[moversDoc.publications[0]]},'men-singles');
assert.equal(moversMissing.status,'incomplete_pair');
assert.equal(R.rankLatestMovers({...moversDoc,calendarVerified:false},'men-singles').status,'unverified_calendar');
assert.equal(R.rankLatestMoversSheets([moversReport,moversMissing])[0].rows[2][4],null);
assert.equal(R.rankLatestMoversSheets([moversReport])[1].rows.length,5);
assert(R.rankLatestMoversHtml([moversReport],'entry').includes('เข้าอันดับระหว่างสองประกาศ'));
console.log('PASS V24 latest movers archive comparison and export');

vm.runInContext(fs.readFileSync('dist/ranking-history-master.js','utf8'),c);
const historicalMaster=c.window.RallybookHistoricalMaster;
const historicalDoc={today:'2026-02-01',calendarVerified:true,expected:['2025-12-29','2026-01-05','2026-01-12','2026-01-12','2026-02-02'],publications:[['2025-12-29','',true],['2026-01-05','',true],['2026-01-20','',false]],players:{}};
const historicalReport=historicalMaster.analyze(historicalDoc,'men-singles',{checkedAt:'2026-02-01T00:00:00Z',publications:{'men-singles':historicalDoc.expected}},'2026-02-01T01:00:00Z','2026-02-01',R);
assert.equal(historicalReport.years[0].year,'2026');assert.equal(historicalReport.years[0].expected,2);assert.equal(historicalReport.years[0].coverage,50);assert.equal(historicalReport.years[0].unexpected,1);
assert.equal(historicalReport.years[1].coverage,100);assert.equal(historicalReport.years.reduce((n,y)=>n+y.complete,0),historicalReport.coverage.complete);
assert.equal(historicalMaster.annualCoverage({...historicalDoc,calendarVerified:false})[0].needed,null);
const historicalSheets=historicalMaster.sheets([historicalReport,{key:'women-singles',error:'unavailable'}],R);
assert.equal(historicalSheets.length,10);assert.equal(historicalSheets[0].rows.length,3);assert.equal(historicalSheets[0].rows[2][8],null);
assert(historicalMaster.render([historicalReport],R).includes('50.00%'));
assert(fs.readFileSync('dist/ranking-history-master.html','utf8').includes('historical-master-export'));
assert(fs.readFileSync('dist/players.html','utf8').includes('href="ranking-history-master.html"'));
console.log('PASS V25 historical master: annual coverage reconciliation, future cutoff, missing category, unified Excel and navigation');

const strictUrl='https://example.test/strict/',strictDates=['2026-01-05','2026-01-12','2026-01-19','2026-01-26','2026-02-02','2026-02-09','2026-02-16','2026-02-23'];
const strictDoc={today:'2026-02-28',calendarVerified:true,expected:strictDates,publications:strictDates.map((d,i)=>[d,'https://example.test',i!==6]),players:{[strictUrl]:[[0,10],[1,'9'],[2,0],[3,7.5],[4,6],[4,5],[5,null]]}};
const strictAudit=R.rankCoverageAudit(strictDoc,strictUrl,strictDates[0],strictDates.at(-1));
assert.equal(strictAudit.ranked,1);assert.equal(strictAudit.invalid,5);assert.equal(strictAudit.incomplete,1);assert.equal(strictAudit.unranked,1);
const strictBest=R.annualBestEvidence(strictDoc,strictUrl,strictDates[0],strictDates.at(-1))[0];
assert.equal(strictBest.best,10);assert.equal(strictBest.unknown,6);assert.equal(strictBest.unranked,1);
assert(R.series(strictDoc,strictUrl,'2026','week').every(p=>p.value===null||p.value===0||p.value===10));
const strictMovement=R.rankMovementAlerts(strictDoc,strictUrl,strictDates[0],strictDates.at(-1));
assert.equal(strictMovement.counts.up,0);assert.equal(strictMovement.counts.drop,0);assert.equal(strictMovement.counts.newBest,0);
assert.equal(R.rankCoverageAudit({...strictDoc,players:{[strictUrl]:null}},strictUrl,strictDates[0],strictDates.at(-1)).invalid,8);
console.log('PASS V26 identical rank validity across chart, coverage, best rank and movement; duplicate, decimal, string, explicit zero and null rejected');

const v27GapRows=historicalMaster.gapMatrix([historicalReport,{...historicalReport,key:'women-singles'}]);
assert.equal(v27GapRows.length,1);assert.equal(v27GapRows[0].date,'2026-01-12');assert.equal(Object.keys(v27GapRows[0].items).length,2);
const v27Matrix=historicalMaster.gapMatrixSheet([historicalReport,{key:'women-singles',error:'unavailable'}]);
assert.equal(v27Matrix.rows[1][2],1);assert.equal(v27Matrix.rows[1][4],'โหลดไม่ได้');
assert(historicalMaster.render([historicalReport],R).includes('V27 · วันที่'));
console.log('PASS V27 date matrix, category batching, unavailable category and Excel');

const officialGap={key:'women-doubles',coverage:{queue:[{date:'2024-11-11',state:'missing'}]}};
const officialRefs=historicalMaster.sourceReferences([officialGap]);
assert.equal(officialRefs.length,1);assert.equal(officialRefs[0].pages,31);
assert.equal(historicalMaster.sourceReferences([{...officialGap,coverage:{queue:[]}}]).length,0);
assert.equal(historicalMaster.sourceReferences([{...officialGap,error:'offline'}]).length,0);
const v39Register=JSON.parse(fs.readFileSync('docs/ranking-source-register-v33.json','utf8'));
for(const item of v39Register.requests.filter(x=>x.referenceEvidence)){
 const refs=historicalMaster.sourceReferences([{key:item.category,coverage:{queue:[{date:item.date,state:'missing'}]}}]);
 assert.equal(refs.length,1);assert.equal(refs[0].url,item.sampleReference);
 assert.equal(item.referenceEvidence.completeSnapshotApproved,false);
}
assert.equal(historicalMaster.sourceReferenceSheet([officialGap]).rows.length,2);
console.log('PASS V39 official WTA references filtered by active gap and source register; not counted as restored');
