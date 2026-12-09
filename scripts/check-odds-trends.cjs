const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const ctx={window:{},Intl,Date,Set,Map,Math,Number};
vm.createContext(ctx);vm.runInContext(fs.readFileSync('dist/odds-history.js','utf8'),ctx);
const H=ctx.window.RallybookOddsHistory,json=v=>JSON.parse(JSON.stringify(v));
const base={matchId:'m1',a:'A',b:'B',market:'totals',period:'match',unit:'goals',line:'2.5',bookmaker:'Book A',selection:'Over',price:1.8,phase:'source_display',checkedAt:'2026-11-27T01:00:00Z',provider:'Feed 1',quotedAt:null};
const rows=[
 base,{...base,price:1.9,checkedAt:'2026-11-27T02:00:00Z',line:'2.50'},
 {...base,bookmaker:'Book B',price:2.0},{...base,bookmaker:'Book B',price:1.95,checkedAt:'2026-11-27T02:00:00Z'},
 {...base,line:'3.5'},{...base,period:'set-1'},{...base,unit:'sets'},{...base,selection:'Under'},
 {...base,phase:'opening',price:1.6,quotedAt:'27.11. 03:00'},
 {...base,phase:'previous',price:1.7,quotedAt:'27.11. 05:00'},
 {...base,phase:'opening',price:1.5,quotedAt:'2026-11-26T20:00:00+07:00'},
 {...base,provider:'Feed 2',price:2.1}
];
for(const sport of ['tennis','football','basketball','volleyball','badminton']){
 const groups=H.trendGroups(rows.map(r=>({...r,sport})));
 assert.equal(groups.length,4);
 const g=groups.find(g=>g.period==='match'&&g.unit==='goals'&&g.line==='2.5');
 assert.equal(g.rows.length,9);
 const m=H.trendSeries(g.rows,'observed','Over');
 assert.equal(m.excluded,3);assert.equal(m.series.length,3);
 const a=m.series.find(s=>s.book==='Book A'&&s.provider==='Feed 1');
 assert.deepEqual(json(a.points.map(p=>p.price)),[1.8,1.9]);
 assert(Math.abs(H.trendStats(a).delta-.1)<1e-10);
 const b=m.series.find(s=>s.book==='Book B');assert(H.trendStats(b).delta<0);
 assert.equal(H.trendSeries(g.rows,'observed','Under').series.length,1);
 assert.equal(H.trendSeries(g.rows,'observed','Over',new Set(['Book B'])).series.length,1);
 const quoted=H.trendSeries(g.rows,'quoted','Over');
 assert.equal(quoted.series.length,1);assert.equal(quoted.series[0].points[0].price,1.5);
 assert.equal(H.trendStats(quoted.series[0]).delta,null);
 const svg=H.trendSVG(m.series);assert(svg.includes('<svg')&&svg.includes('Book A')&&svg.includes('Book B')&&svg.includes('08:00')&&svg.includes('09:00'));assert(!svg.includes('NaN'));
 const labels=[...svg.matchAll(/<text class="odds-point-label" x="([^"]+)" y="([^"]+)"[^>]*>([^<]+)<\/text>/g)];
 const dots=[...svg.matchAll(/<circle cx="([^"]+)" cy="([^"]+)"/g)];
 assert.equal(labels.length,dots.length);assert.equal(labels.length,5);
 assert.deepEqual(labels.map(m=>m[3]).sort(),['1.80','1.90','1.95','2.00','2.10']);
 for(const label of labels)assert(dots.some(dot=>dot[1]===label[1]&&Number(dot[2])>Number(label[2])));
 assert(svg.includes('paint-order="stroke fill"'));

}
assert.equal(H.exactTime('27.11. 03:00'),null);
assert.equal(H.exactTime('2026-11-27T01:00:00'),null);
assert.equal(H.exactTime('2026-11-27T08:00:00+07:00'),Date.parse(base.checkedAt));
const conflict=H.trendSeries([base,{...base,price:2}, {...base,checkedAt:'2026-11-27T02:00:00Z'}, {...base,checkedAt:'2026-11-27T02:00:00Z'}]);
assert.equal(H.trendStats(conflict.series[0]).conflicts,1);assert.equal(H.trendStats(conflict.series[0]).count,1);
assert(H.trendSVG(conflict.series).includes('<circle'));
assert(!H.trendSVG(conflict.series).includes('NaN'));
assert(H.trendPanel('1x2',rows,'m1').includes('ยังไม่มี'));
assert(H.trendPanel('totals',rows,'').includes('เลือกคู่แข่งขัน'));
const panel=H.trendPanel('totals',[...rows,{...base,matchId:'other',line:'8.5'}],'m1');
assert(panel.includes('data-trend="group"')&&panel.includes('data-trend="selection"')&&panel.includes('data-trend="books"')&&panel.includes('2.5')&&panel.includes('3.5')&&!panel.includes('8.5'));
for(const market of ['1x2','doubleChance','moneyline','setHandicap','gameHandicap','handicap','totals','correctScore','oddEven']){
 const p=H.trendPanel(market,[{...base,market}],'m1');assert(p.includes('data-trend-market="'+market+'"'));
}
assert(H.csv([base]).includes('Book A'));
const unknown=H.trendSeries([{...base,bookmaker:'ไม่ระบุ Bookmaker'},{...base,bookmaker:''}]);assert.equal(unknown.series.length,0);assert.equal(unknown.unknownBooks,2);
console.log('PASS: nine odds-market chart panels, five sports, exact lines/periods/units, bookmaker/provider/selection separation, actual Thai timeline, quote/observation distinction, conflicts, sparse points and legacy CSV.');

const conflictSvg=H.trendSVG(conflict.series);assert.equal((conflictSvg.match(/class="odds-point-label"/g)||[]).length,1);assert(conflictSvg.includes('>1.80</text>'));
console.log('PASS: price label above each valid point, two decimals, all five sports, conflicted data omitted.');
{
 const t='2026-11-27T01:00:00Z',rec=(phase,price,stage)=>({...base,phase,stage,price,quotedAt:t,checkedAt:t});
 const sample=[rec('open',1.5),rec('opening',1.5),rec('close',2.1),rec('previous',1.7),rec('source_display',1.8,'prematch'),rec('source_display',1.9,'inplay')];
 const quoted=H.trendSeries(sample,'quoted');
 assert.equal(quoted.series.length,5);
 assert.equal(quoted.series.find(s=>s.phase==='opening').points.length,1);
 assert.equal(quoted.series.find(s=>s.phase==='closing').points[0].price,2.1);
 assert.equal(quoted.series.filter(s=>s.phase==='source_display').length,2);
 const observed=H.trendSeries(sample,'observed');
 assert.equal(observed.series.length,2);assert.equal(observed.excluded,4);
 assert(observed.series.every(s=>s.phase==='source_display'));
 const pairs=[...['Over','Under'].map(selection=>({...rec('closing',9),selection})),...['Over','Under'].map(selection=>({...rec('source_display',2,'prematch'),selection}))];
 const g=H.trendGroups(pairs)[0],overview=H.overviewSeries(pairs,'totals',g,'quoted');
 assert.equal(overview.data.length,1);assert.equal(overview.data[0].prices.Over.price,2);
 const split=[{...rec('source_display',1.8,'prematch'),selection:'Over',sourceMatchId:'one'},{...rec('source_display',2.1,'prematch'),selection:'Under',sourceMatchId:'two'}];
 assert.equal(H.overviewSeries(split,'totals',H.trendGroups(split)[0],'quoted').data.length,0);
}
console.log('PASS: explicit historical price type isolation on both time axes; no opening/closing average or mixed source-match sets.');


async function matchPageChecks(){
 const context={window:{},document:{getElementById:()=>null},Intl,Date,Set,Map,Math,Number};
 vm.createContext(context);vm.runInContext(fs.readFileSync('dist/odds-history.js','utf8'),context);
 const C=context.window.RallybookOddsHistory;
 assert.equal(typeof C.mountMatchGrid,'function');assert.equal(typeof C.mountMatchMarket,'function');
 const t=C.tennisMatchRows({provider:'Test',source:'https://example.com',checkedAt:'2026-11-27T02:00:00Z',retainedMarkets:{handicap:{checkedAt:base.checkedAt}},markets:{handicap:[{period:'match',unit:'sets',line:'-1.5',bookmakers:[{name:'Book A',selections:{A:{price:1.8,time:'27.11. 08:00',opening:{price:1.7,time:'27.11. 07:00'}}}}]}]}},'m1');
 assert.equal(t.length,2);assert(t.every(r=>r.checkedAt===base.checkedAt));
 const hist=await C.matchHistory(async path=>{assert.equal(path,'odds-history/tennis/2026-11-27.json.gz');return {records:[{...t[0],market:'setHandicap'},{...t[0],matchId:'m2'},{...t[0],market:'gameHandicap',unit:'games'}]}},'tennis','2026-11-27','m1',t);
 assert.equal(hist.rows.length,3);assert(hist.rows.every(r=>r.matchId==='m1'&&r.market==='handicap'));
 assert.equal(C.trendGroups(hist.rows).length,2);
 assert.equal(C.trendSeries(hist.rows.filter(r=>r.unit==='sets')).series[0].points.length,1);
 assert(C.trendSVG(C.trendSeries(hist.rows.filter(r=>r.unit==='sets')).series).includes('odds-point-label'));
 const row={id:'m1',priceQuotes:[{market:'match_winner',provider:'Test',checkedAt:base.checkedAt,sides:[{price:1.8,bookmaker:'Book A'},{price:2.1,bookmaker:'Book B'}],draw:3.2}]};
 assert.equal(C.sportsMatchRows(row,'m2').length,0);
 for(const sport of ['football','basketball','volleyball','badminton']){
  const current=C.sportsMatchRows(row,'m1');assert.equal(current.length,3);assert.equal(current[2].bookmaker,undefined);
  const res=await C.matchHistory(async()=>{throw Error('offline')},sport,'2026-11-27','m1',current);
  assert.equal(res.archiveError,true);assert.equal(res.rows.length,3);
  assert.equal(C.trendSeries(res.rows).series.length,2);
  assert.equal(C.trendSeries(res.rows).unknownBooks,1);
 }
 const host={innerHTML:'',querySelectorAll:()=>[]};C.mountMatchGrid(host,[],'m1');assert.equal((host.innerHTML.match(/data-match-trend=/g)||[]).length,9);
 const tennisSource=fs.readFileSync('dist/match-markets.js','utf8'),sportsSource=fs.readFileSync('dist/sports-match.js','utf8');
 new vm.Script(tennisSource);new vm.Script(sportsSource);
 assert(tennisSource.includes('H.mountMatchMarket(')&&tennisSource.includes("script.src='/api/data/odds-history.js'"));
 assert(sportsSource.includes('H.mountMatchGrid(')&&sportsSource.includes("script.src='/api/data/odds-history.js'"));
 console.log('PASS: embedded match charts on all five sports, history scoped to exact match, handicap units kept separate, retained quote timestamps, fallback and shared price labels.');
}
matchPageChecks().catch(e=>{console.error(e);process.exitCode=1});

function checkOverview(){
 const gbase={...base,market:'handicap',unit:'goals',period:'match',line:'-2.5',selection:'A'};
 const pair=(book,line,t,a,b,extra={})=>[{...gbase,...extra,bookmaker:book,line,checkedAt:t,selection:'A',price:a},{...gbase,...extra,bookmaker:book,line,checkedAt:t,selection:'B',price:b}];
 const t0='2026-11-27T01:05:00Z',t1='2026-11-27T02:05:00Z';
 const data=[...pair('Book A','-2.5',t0,1.8,2.0),...pair('Book B','-2.50',t0,2.0,1.8),...pair('Book A','-0.5',t1,1.6,2.3),...pair('Book B','-0.5',t1,1.8,2.1),...pair('Book A','-2.5',t1,3,1.4),...pair('Book A','-2.5',t0,9,9,{phase:'opening'}),{...gbase,bookmaker:'Incomplete',price:10,checkedAt:t0}];
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const rows=data.map(r=>({...r,sport})),g=H.trendGroups(rows).find(g=>g.line==='-2.5');
  const fixed=H.overviewSeries(rows,'handicap',g);
  assert.equal(fixed.series.length,3);assert.equal(fixed.data.length,2);
  assert(Math.abs(fixed.data[0].prices.A.price-1.9)<1e-10);assert.equal(fixed.data[0].bookCount,2);assert.equal(fixed.data[1].line,'-2.5');
  const moving=H.overviewSeries(rows,'handicap',g,'observed','moving');
  assert.deepEqual(json(moving.data.map(d=>d.line)),['-2.5','-0.5']);
  assert(Math.abs(moving.data[1].prices.B.price-2.2)<1e-10);
  const svg=H.trendSVG(moving.series,true);assert(svg.includes('เส้นต่อรอง')&&svg.includes('>-2.50</text>')&&svg.includes('>-0.50</text>')&&!svg.includes('NaN'));
  const detail=H.outcomeCharts(H.trendSeries(g.rows),'handicap',g.rows);
  assert(detail.includes('data-outcome-chart="A"')&&detail.includes('data-outcome-chart="B"'));
 }
 assert.deepEqual(json(H.outcomesFor('1x2',[{selection:'A'},{selection:'B'},{selection:'X'}])),['1','X','2']);
 const one=H.outcomeCharts({series:[]},'1x2',[]);assert.equal((one.match(/data-outcome-chart=/g)||[]).length,3);
 assert.deepEqual(json(H.outcomesFor('doubleChance',[])),['1X','12','X2']);
 assert.equal(H.overviewSeries(data,'handicap',H.trendGroups(data)[0],'quoted').data.length,0);
 console.log('PASS: simultaneous outcome charts; hourly bookmaker-independent means; fixed/moving line; signed line on secondary axis; five sports.');
}
checkOverview();

const ml=[{...base,market:'moneyline',unit:'winner',line:'',selection:'A'},{...base,market:'moneyline',unit:'winner',line:'',selection:'B',price:2.1}];
assert.equal(H.overviewSeries(ml,'moneyline',H.trendGroups(ml)[0]).series.length,2);
const spread=ml.map(r=>({...r,line:'-0.5'}));assert.equal(H.overviewSeries(spread,'moneyline',H.trendGroups(spread)[0]).series.length,3);
const tri=[{...base,market:'1x2',unit:'winner',line:'',selection:'A'},{...base,market:'1x2',unit:'winner',line:'',selection:'X',price:3.2},{...base,market:'1x2',unit:'winner',line:'',selection:'B',price:2.1}];
const three=H.overviewSeries(tri,'1x2',H.trendGroups(tri)[0]);assert.equal(three.series.length,3);assert.equal(three.data[0].bookCount,1);
assert(H.overviewHTML(tri,'1x2',H.trendGroups(tri)[0],'observed','fixed').includes('ราคาเฉลี่ย'));

function checkOverviewDashboard(){
 const markets=['1x2','doubleChance','moneyline','handicap','setHandicap','gameHandicap','totals','correctScore','oddEven'];
 const row=(market,selection,extra={})=>({...base,matchId:'m1',market,selection,unit:'winner',line:'',...extra});
 const data=[row('1x2','1'),row('1x2','X',{price:3}),row('1x2','2',{price:2.2}),row('handicap','A',{unit:'sets',line:'-1.5'}),row('handicap','B',{unit:'sets',line:'-1.5'}),row('totals','Over',{unit:'goals',line:'2.5'}),row('totals','Under',{unit:'goals',line:'2.5'}),row('oddEven','Odd',{matchId:'another'})];
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const rows=data.map(r=>({...r,sport})),html=H.overviewDashboardMarkup(rows,'m1');
  assert.equal((html.match(/data-overview-market=/g)||[]).length,9);
  for(const market of markets)assert(html.includes('data-overview-market="'+market+'"'));
  assert(!html.includes('data-trend="books"'));
  const normalized=H.overviewMarketRows(rows,'m1');assert.equal(normalized.length,7);assert.equal(normalized.filter(r=>r.market==='setHandicap').length,2);
  const group={value:''},mode={value:''},basis={value:''},plot={innerHTML:''},state={};
  const panel={dataset:{overviewMarket:'1x2'},querySelector:s=>s==='[data-overview-plot]'?plot:({'[data-overview-control="group"]':group,'[data-overview-control="mode"]':mode,'[data-overview-control="basis"]':basis})[s]};
  const root={innerHTML:'',querySelectorAll:()=>[panel]};
  H.mountOverviewDashboard(root,rows,'m1',state);assert(plot.innerHTML.includes('<svg'));assert(plot.innerHTML.includes('ราคาเฉลี่ย'));assert.equal(mode.disabled,true);
  basis.value='quoted';basis.onchange();assert.equal(state['1x2'].basis,'quoted');assert(plot.innerHTML.includes('ยังไม่มีจุด'));
 }
 assert(H.overviewDashboardMarkup(data,'').includes('เลือกคู่แข่งขัน'));
 assert(fs.readFileSync('dist/match-markets.js','utf8').includes('H.mountOverviewDashboard(overview,history.rows,id'));
 console.log('PASS: all-market independent overview dashboard on five sports; nine cards, isolated match, separate set/game handicap and time controls.');
}
checkOverviewDashboard();

function checkTimeWindows(){
 const market='moneyline',first='2026-11-26T10:00:00Z',boundary='2026-11-27T04:00:00Z',inside='2026-11-27T05:00:00Z',last='2026-11-27T10:00:00Z';
 const pair=(book,checkedAt,a,b)=>[{...base,market,unit:'winner',line:'',bookmaker:book,checkedAt,selection:'A',price:a},{...base,market,unit:'winner',line:'',bookmaker:book,checkedAt,selection:'B',price:b}];
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const rows=[...pair('Old',first,1.8,2.2),...pair('Book A',boundary,1.9,2.1),...pair('Book A',inside,2,2),...pair('Book B',last,2.1,1.9)].map(r=>({...r,sport}));
  const reference=H.trendSeries(rows),onlyA=H.trendSeries(rows,'observed','',new Set(['Book A']));
  const clipped=H.windowTrend(onlyA,reference,'6');
  assert.equal(clipped.bounds.end,Date.parse(last));assert.equal(clipped.bounds.start,Date.parse(boundary));assert.equal(clipped.series.length,2);
  assert(clipped.series.every(s=>s.points.length===1&&s.points[0].t===Date.parse(inside)));
  assert.equal(H.windowTrend(H.trendSeries(rows,'observed','',new Set(['Old'])),reference,'6').series.length,0);
  assert.equal(H.windowTrend(reference,reference,'all').series.length,reference.series.length);
  const g=H.trendGroups(rows)[0],overview=H.overviewSeries(rows,market,g);
  assert.equal(overview.data.length,4);
  const recent=H.windowOverview(overview,'6');
  assert.deepEqual(json(recent.data.map(d=>d.t)),[Date.parse(inside),Date.parse(last)]);
  assert.equal(recent.data[1].bookCount,1);
  assert.equal(H.windowOverview(overview,'invalid').data.length,4);
  assert(H.overviewHTML(rows,market,g,'observed','fixed','6').includes('ช่วงเวลาไทยหลัง'));
  assert(H.trendPanel(market,rows,'m1').includes('data-trend="window"'));
  assert(H.overviewDashboardMarkup(rows,'m1').includes('data-overview-control="window"'));
  const group={value:''},mode={value:''},basis={value:''},range={value:''},plot={innerHTML:''},state={};
  const panel={dataset:{overviewMarket:market},querySelector:s=>s==='[data-overview-plot]'?plot:({'[data-overview-control="group"]':group,'[data-overview-control="mode"]':mode,'[data-overview-control="basis"]':basis,'[data-overview-control="window"]':range})[s]};
  H.mountOverviewDashboard({innerHTML:'',querySelectorAll:()=>[panel]},rows,'m1',state);
  assert.equal(range.value,'all');range.value='6';range.onchange();assert.equal(state[market].hours,'6');assert(plot.innerHTML.includes('ช่วงเวลาไทยหลัง'));
  basis.value='quoted';basis.onchange();assert(plot.innerHTML.includes('ยังไม่มีจุด'));
 }
 assert.equal(H.windowBounds([{t:Date.parse(last),conflict:true}],'6'),null);
 console.log('PASS: time windows for five sports, independent bookmaker reference, exact boundaries, hourly overview, saved UI state, no quoted-time fabrication.');
}
checkTimeWindows();

function checkCustomAndStats(){
 const market='moneyline', times=['2026-11-27T00:59:59Z','2026-11-27T01:00:00Z','2026-11-27T01:30:00Z','2026-11-27T02:00:59Z','2026-11-27T02:01:00Z'];
 const prices=[1.5,2,1.8,2.4,3],setting={hours:'custom',start:'2026-11-27T08:00',end:'2026-11-27T09:00'};
 assert.equal(H.thaiMinute(setting.start),Date.parse(times[1]));
 assert.equal(H.thaiMinute('2026-02-30T08:00'),null);
 assert.equal(H.thaiMinute('2026-11-27T24:00'),null);
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const rows=times.flatMap((checkedAt,i)=>[{...base,sport,market,unit:'winner',line:'',checkedAt,selection:'A',price:prices[i]},{...base,sport,market,unit:'winner',line:'',checkedAt,selection:'B',price:2}]);
  const m=H.trendSeries(rows),filtered=H.windowTrend(m,m,setting),a=filtered.series.find(s=>s.selection==='A'),stats=H.trendStats(a);
  assert.equal(stats.count,3);assert.equal(stats.first.price,2);assert.equal(stats.last.price,2.4);assert.equal(stats.min.price,1.8);assert.equal(stats.max.price,2.4);assert(Math.abs(stats.deltaPct-20)<1e-9);
  assert(H.statsTable([a]).includes('+20.00%'));assert(H.statsTable([a]).includes('ต่ำสุด'));
  assert.equal(H.windowTrend(m,m,{hours:'custom',start:setting.end,end:setting.start}).series.length,0);
  assert.equal(H.windowTrend(m,m,{hours:'custom',start:'',end:setting.end}).series.length,0);
  const g=H.trendGroups(rows)[0],overview=H.overviewSeries(rows,market,g),clip=H.windowOverview(overview,setting);
  assert.equal(clip.data.length,2);assert(H.overviewHTML(rows,market,g,'observed','fixed',setting).includes('สรุปราคาเฉลี่ย'));
  assert(H.overviewHTML(rows,market,g,'observed','fixed',{hours:'custom'}).includes('กรุณาระบุวัน'));
  const group={value:''},mode={value:''},basis={value:''},range={value:''},start={value:'',parentElement:{}},end={value:'',parentElement:{}},plot={innerHTML:''},state={};
  const fields={'group':group,'mode':mode,'basis':basis,'window':range,'start':start,'end':end};
  const panel={dataset:{overviewMarket:market},querySelector:s=>s==='[data-overview-plot]'?plot:fields[s.match(/"([^"]+)"/)[1]]};
  H.mountOverviewDashboard({innerHTML:'',querySelectorAll:()=>[panel]},rows,'m1',state);
  assert.equal(start.disabled,true);range.value='custom';range.onchange();assert.equal(start.disabled,false);assert(plot.innerHTML.includes('กรุณาระบุวัน'));
  start.value=setting.start;end.value=setting.end;end.onchange();assert.equal(state[market].start,setting.start);assert(plot.innerHTML.includes('<svg'));
  range.value='all';range.onchange();assert.equal(end.disabled,true);
  const empty=H.trendStats({points:[{t:1,conflict:true}]});assert.equal(empty.min,null);assert.equal(empty.deltaPct,null);
 }
 console.log('PASS: custom Thai date/time, inclusive end minute, invalid dates, fixed-line stats and percent change for five sports.');
}
checkCustomAndStats();

function checkViewport(){
 const points=[0,1,2,3,4,5,6,7,8].map(i=>({t:Date.parse('2026-11-27T00:00:00Z')+i*3600000,price:1.8+i*.01}));
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const a={key:'a',book:'Book A',selection:'A',points},b={key:'b',book:'Book B',selection:'B',points:points.map(p=>({...p,price:2}))},series=[a,b];
  const full=H.chartDomain(series),v=H.viewportModel(series,2,100,['b']);
  assert.equal(v.series.length,1);assert.equal(v.series[0].points.length,5);assert.equal(v.domain[0],points[4].t);
  assert.equal(H.viewportModel(series,2,0).domain[1],points[4].t);
  assert.equal(H.viewportModel(series,4,50).domain[0],points[3].t);
  assert.equal(H.viewportModel(series,16,100).series[0].points.length,1);
  assert.deepEqual(json(H.viewportModel(series,2,100,['a','b']).domain),json(v.domain));
  assert.equal(H.viewportModel(series,0,-20).zoom,1);assert.equal(H.viewportModel(series,0,-20).position,0);
  assert.equal(series[0].points.length,9);assert.equal(H.trendStats(a).count,9);
  const fields={zoom:{},position:{},prev:{},next:{},reset:{},status:{},plot:{}},checks=series.map(s=>({checked:true,getAttribute:()=>s.key}));
  const host={querySelector:s=>fields[s.match(/"([^"]+)"/)[1]],querySelectorAll:()=>checks};
  const root={querySelector:()=>host};
  H.bindViewport(root,series,(ss,d)=>H.trendSVG(ss,false,d));
  assert.equal(fields.position.disabled,true);assert.equal(fields.zoom.disabled,false);
  fields.zoom.value='2';fields.zoom.onchange();assert.equal(fields.position.disabled,false);assert.equal(fields.next.disabled,true);
  assert.equal((fields.plot.innerHTML.match(/<circle /g)||[]).length,10);
  checks[1].checked=false;checks[1].onchange();assert.equal((fields.plot.innerHTML.match(/<circle /g)||[]).length,5);
  fields.prev.onclick();assert.equal(fields.position.value,'75');fields.next.onclick();assert.equal(fields.position.value,'100');
  fields.reset.onclick();assert.equal(fields.zoom.value,'1');assert(checks.every(c=>c.checked));assert.equal((fields.plot.innerHTML.match(/<circle /g)||[]).length,18);
  assert(H.viewportMarkup(series,'').includes('เปิด / ปิดเส้นกราฟ'));
  assert.equal(H.viewportModel([],2,100).domain,null);
  assert.equal(H.viewportModel([a],2,100,[],full).series[0].points.length,5);
  H.bindViewport(root,[{...a,points:[points[0]]}],(ss,d)=>H.trendSVG(ss,false,d));
  assert.equal(fields.zoom.disabled,true);
 }
 console.log('PASS: shared visual-only chart zoom, time pan, hide/show, reset, single/empty point handling and original data integrity across five sports.');
}
checkViewport();

function checkChartExports(){
 const first=Date.parse('2026-11-27T01:00:00Z'),second=first+3600000,third=second+3600000;
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const context={id:'m1',sport,a:'A & B',b:'=TEST',market:'handicap',period:'match',unit:'goals',line:'-2.5',basis:'observed',kind:'bookmaker'};
  const points=[{t:first,price:1.8,record:{source:'https://example.com/'}},{t:second,price:1.9,record:{}},{t:third,conflict:true,price:null}];
  const series=[{key:'a',book:'Book A',selection:'A',provider:'Feed',points},{key:'b',book:'Book B',selection:'B',points:[{t:second,price:2.2,record:{}}]}];
  const rows=H.chartExportRows(series,context);assert.equal(rows.length,3);assert.equal(rows[0][1],sport);assert.equal(rows[0][16],1.8);assert.equal(rows[0][10],'2026-11-27 08:00:00');assert.equal(rows[0][7],'-2.5');
  const view=H.viewportModel(series,2,100,['b']);assert.equal(H.chartExportRows(view.series,context).length,1);assert.equal(H.chartExportRows(series,context).length,3);
  const csv=H.chartExportCSV(rows);assert(csv.startsWith('\uFEFF'));assert(csv.includes("'=TEST"));assert(csv.includes('"1.8"'));
  const sheets=H.chartExportSheets(rows,context,'filtered',H.chartDomain(series));assert.equal(sheets.length,2);assert.equal(sheets[0].rows[1][16],1.8);
  const pic=H.chartImageSVG(series,H.chartDomain(series),context);assert(pic.svg.includes('xmlns="http://www.w3.org/2000/svg"'));assert(pic.svg.includes('A &amp; B'));assert(pic.svg.includes('Book A'));assert(pic.svg.includes('Book B'));assert(pic.svg.includes('1.80'));assert.equal((pic.svg.match(/<svg /g)||[]).length,3);assert(pic.height>800);assert(!pic.svg.includes('NaN'));
  const aggregate={...context,kind:'overview',mode:'moving'},agg=[{key:'overview:A',book:'ราคาเฉลี่ย',selection:'A',points:[{t:first,price:1.95,count:3,line:'-1.5'}]},{key:'overview:line',book:'เส้นต่อรอง',axis:'line',points:[{t:first,price:-1.5,count:3,line:'-1.5'}]}];
  const ar=H.chartExportRows(agg,aggregate);assert.equal(ar.length,2);assert(ar.every(r=>r[7]==='-1.5'&&r[17]===3));assert(ar.some(r=>r[16]===-1.5));assert(H.chartExportCSV(ar).includes('"-1.5"'));
  assert(H.viewportMarkup(series,'').includes('data-vp="xlsx"'));assert(H.viewportMarkup(series,'').includes('data-vp="png"'));
 }
 let failed=false;try{H.chartImageSVG([],null,{})}catch{failed=true}assert(failed);
 console.log('PASS: filtered and visible chart data export, numeric Excel cells, CSV formula safety, escaped image source and aggregate line/count metadata for five sports.');
}
checkChartExports();

function checkNativeChartSheets(){
 const first=Date.parse('2026-11-27T01:00:00Z'),second=first+3600000,third=second+3600000;
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const context={id:'m1',sport,market:'handicap',period:'match',unit:'goals',line:'-2.5',basis:'observed',kind:'bookmaker'};
  const a={key:'a',book:'Book A',selection:'A',points:[{t:first,price:1.8},{t:second,conflict:true,price:null},{t:third,price:2.1}]},b={key:'b',book:'Book B',selection:'B',points:[{t:second,price:2.2}]};
  const rows=H.chartExportRows([a,b],context),sheets=H.chartWorkbookSheets(rows,context,'view',[first,third],[a,b]);
  assert.equal(sheets.length,4);assert.equal(sheets[2].chart.series[0].count,3);assert.equal(sheets[2].rows[2][1],'');
  assert(Math.abs(sheets[2].rows[1][0].value-(first/86400000+25569+7/24))<1e-9);
  assert.equal(sheets[2].rows[1][1].value,1.8);assert.equal(sheets[3].rows[1][1].value,2.2);
  const agg={...context,kind:'overview',mode:'moving'},line={key:'line',book:'เส้นต่อรอง',axis:'line',points:[{t:first,price:-1.5}]};
  const overview=H.chartWorkbookSheets(H.chartExportRows([a,b,line],agg),agg,'filtered',[first,third],[a,b,line]);
  assert.equal(overview.length,4);assert.equal(overview[2].chart.series.length,2);assert.equal(overview[3].chart.yTitle,'เส้นต่อรอง');assert.equal(overview[3].rows[1][1].value,-1.5);
 }
 console.log('PASS: editable Excel chart data, true Thai time axis, distinct outcome and line sheets, conflicts as blanks, five sports.');
}
checkNativeChartSheets();

function checkBatchExport(){
 const first='2026-11-27T01:00:00Z',second='2026-11-27T02:00:00Z';
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const pair=(id,market,line,book,time,unit='goals')=>['A','B'].map((selection,i)=>({...base,sport,matchId:id,a:id+' A',b:id+' B',market,period:'match',unit,line,bookmaker:book,checkedAt:time,selection,price:1.8+i*.3}));
  const records=[...pair('m1','handicap','-1.5','Book A',first),...pair('m1','handicap','-1.5','Book B',first),...pair('m1','handicap','-2.5','Book A',second),...pair('m2','handicap','-1.5','Book A',first),...pair('m2','handicap','-1.5','Book A',first,'sets'),...pair('m3','handicap','-1.5','Book A',first)];
  const options={ids:['m1','m2'],markets:['handicap','setHandicap'],books:['Book A'],sport,kind:'both',basis:'observed'};
  const result=H.batchExport(records,options,true);
  assert(result.rows.every(r=>r[0]!=='m3'));assert(result.rows.every(r=>r[1]===sport));
  assert(result.rows.filter(r=>r[8]==='แยก Bookmaker').every(r=>r[12]==='Book A'));
  assert(result.rows.some(r=>r[8]==='ค่าเฉลี่ยรายชั่วโมง'&&r[17]===2));
  assert(result.rows.some(r=>r[6]==='sets'));assert(result.rows.some(r=>r[7]==='-2.5'));
  assert(result.sheets.length>3);assert.equal(new Set(result.sheets.map(s=>s.name)).size,result.sheets.length);
  assert(result.sheets.slice(3).every(s=>s.chart.title.includes('m1')||s.chart.title.includes('m2')));
  assert.equal(H.batchExport(records,options,false).sheets.length,3);
  const overview=H.batchExport(records,{...options,kind:'overview',books:[]});assert(overview.rows.length>0);
  const data=H.batchExport(records,{...options,kind:'bookmaker',settings:{hours:'custom',start:'2026-11-27T09:00',end:'2026-11-27T09:00'}});assert(data.rows.every(r=>r[10]==='2026-11-27 09:00:00'));
  let error=false;try{H.batchExport(records,{...options,ids:[]})}catch{error=true}assert(error);
  error=false;try{H.batchExport(records,{...options,basis:'quoted'})}catch{error=true}assert(error);
 }
 console.log('PASS: multi-match and multi-market batch, bookmaker selection, independent overview, exact lines, custom time, chart index and CSV data isolation across five sports.');
}
checkBatchExport();

async function checkMultiArchive(){
 const plan=H.archivePlan(['football','tennis','football'],'2026-11-26','2026-11-27');assert.equal(plan.length,4);
 const fail=fn=>{let error=false;try{fn()}catch{error=true}assert(error)};
 fail(()=>H.archivePlan(['football'],'2026-02-30','2026-03-01'));fail(()=>H.archivePlan(['football','tennis','basketball','volleyball','badminton'],'2026-11-01','2026-11-08'));
 const calls=[],progress=[];
 const result=await H.loadArchives(async path=>{
  calls.push(path);const [,sport,dateFile]=path.split('/'),date=dateFile.slice(0,10);
  if(sport==='tennis'&&date==='2026-11-27')throw Error('HTTP 404');
  return {records:['A','B'].map((selection,i)=>({...base,sport,matchId:'same',a:sport+' A',b:sport+' B',market:'moneyline',period:'match',unit:'match',line:'',bookmaker:'Book A',selection,price:1.8+i*.3,checkedAt:date+'T01:00:00Z'}))};
 },plan,(n,total)=>progress.push([n,total]));
 assert.equal(calls.length,4);assert.equal(result.records.length,6);assert.equal(result.report.filter(r=>r.status==='unavailable').length,1);
 const ids=[...new Set(result.records.map(r=>r.matchId))];assert.equal(ids.length,3);
 const out=H.multiBatchExport(result.records,{ids,markets:['moneyline'],books:['Book A'],kind:'both',sport:'multi'},true,result.report);
 assert(out.rows.every(r=>r[0]==='same'));assert.equal(new Set(out.rows.map(r=>r[1]+' '+r[20])).size,3);assert.equal(out.headers.length,21);
 assert.equal(out.sheets[3].name,'สถานะคลังราคา');assert.equal(out.sheets[3].rows.length,5);assert.equal(out.chartCount,out.sheets.length-4);
 assert(out.sheets.slice(4).every(s=>s.chart.title.includes('2026-11-')&&!s.chart.title.includes('["')));
 assert(H.chartExportCSV(out.rows,out.headers).includes('วันแข่ง (คลังราคา)'));
 const one=H.multiBatchExport(result.records,{ids:[ids[0]],markets:['moneyline'],kind:'bookmaker'},false,result.report);assert.equal(one.rows.length,2);
 let active=true;const stopped=await H.loadArchives(async()=>{active=false;return {records:[]}},plan,()=>{},()=>active);assert.equal(stopped,null);
 console.log('PASS: multi-day multi-sport archive loading, collision-proof match identity, partial-load report, Excel/CSV archive date and chart isolation.');
}
checkMultiArchive().catch(e=>{console.error(e);process.exitCode=1});

async function checkQualityDashboard(){
 const now=Date.parse('2026-11-27T04:00:00Z'),day='2026-11-27',time='2026-11-27T03:30:00Z',old='2026-11-27T01:00:00Z';
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const fixtures=[{id:'m1',a:'A',b:'B',country:'TH',league:'L',status:'scheduled'},{id:'m2',a:'C',b:'D',country:'TH',league:'L',status:'live'},{id:'m3',a:'E',b:'F',country:'TH',league:'L2',status:'completed'},{id:'m4',a:'G',b:'H',country:'TH',league:'L2',status:'scheduled'}];
  const row=(id,selection,price,checkedAt=time,more={})=>({...base,sport,matchId:id,market:'moneyline',period:'match',unit:'winner',line:'',bookmaker:'Book A',provider:'Feed',phase:'source_display',selection,price,checkedAt,...more});
  const records=[row('m1','A',1.8),row('m1','B',2.1),row('m1','A',1.8),row('m2','A',1.9,old),row('m2','B',2.2,old),row('m3','A',1.7,time,{phase:'opening'}),row('m4','A',1.7),row('m4','A',1.9),row('unknown','A',1.8),row('m4','B',1),row('m4','B',2,'2026-11-27T05:00:00Z'),row('m4','B',2,'27.11 10:30')];
  const scope={sport,date:day,archiveStatus:'loaded',fixtureStatus:'loaded'},r=H.qualityAudit(records,fixtures,scope,now);
  assert.equal(r.total,4);assert.equal(r.any,3);assert.equal(r.missing,1);assert.equal(r.coverage,75);assert.equal(r.complete,2);assert.equal(r.active,3);assert.equal(r.fresh,1);assert.equal(r.stale,1);assert.equal(r.activeNoCurrent,1);
  assert.equal(r.anomalies.duplicate,1);assert.equal(r.anomalies.conflict,1);assert.equal(r.anomalies.orphan,1);assert.equal(r.anomalies.invalidPrice,1);assert.equal(r.anomalies.futureTime,1);assert.equal(r.anomalies.invalidTime,1);
  assert.equal(r.leagues.find(x=>x.league==='L').coverage,100);assert.equal(r.books[0].matches,3);assert.equal(r.providers[0].matches,3);
  assert.equal(r.markets.find(x=>x.market==='correctScore').complete,null);
  const missing=H.qualityAudit([],fixtures,{...scope,archiveStatus:'unavailable'},now);assert.equal(missing.coverage,null);assert.equal(missing.missing,null);assert.equal(missing.matches[0].any,null);
  const noFixtures=H.qualityAudit(records,[],{...scope,fixtureStatus:'unavailable'},now);assert.equal(noFixtures.total,null);assert.equal(noFixtures.any,null);assert.equal(noFixtures.books[0].coverage,null);
  const empty=H.qualityAudit([],fixtures,{...scope,archiveStatus:'empty'},now);assert.equal(empty.coverage,0);assert.equal(empty.missing,4);
  const past=H.qualityAudit(records,fixtures,{...scope,date:'2026-11-26'},now);assert.equal(past.active,null);assert.equal(past.fresh,null);
  const sh=H.qualitySheets([r,missing]);assert.equal(sh.length,10);assert.equal(sh[0].rows[2][9],'');assert.equal(sh[5].rows[1][7],'scheduled');assert(sh[5].rows[1][8].includes('60'));
  const doc=sport==='tennis'?{matches:[['m1','','e','a','b','scheduled']],events:{e:{title:'L',country:'TH'}},players:{a:{name:'A'},b:{name:'B'}}}:{matches:[{id:'m1',a:'A',b:'B',competition:'L',country:'TH',status:'scheduled'}]};
  assert.equal(H.qualityFixtures(doc,sport)[0].league,'L');
  const report=await H.auditArchives(async path=>{assert(path===(sport==='tennis'?'daily/dates/':'sports-daily/'+sport+'/')+day+'.json.gz');return doc},{records:records.map(x=>({...x,archiveDate:day,originalId:x.matchId})),report:[{sport,date:day,status:'loaded'}]},()=>{},()=>true,now);
  assert.equal(report[0].total,1);assert.equal(report[0].any,1);assert.equal(report[0].coverage,100);
 }
 console.log('PASS: five-sport quality audit, fixture denominators, missing vs unavailable, current freshness, exact complete snapshots, duplicates/conflicts, league/book/provider coverage, export sheets.');
}
checkQualityDashboard().catch(e=>{console.error(e);process.exitCode=1});

function checkMovementAndRollup(){
 const now=Date.parse('2026-11-27T07:00:00Z'),scope={sport:'football',date:'2026-11-27',archiveStatus:'loaded',fixtureStatus:'loaded'},fixtures=[{id:'m1',status:'scheduled',league:'L',country:'TH'}];
 const row=(h,price,more={})=>({...base,matchId:'m1',market:'moneyline',period:'match',unit:'winner',line:'',bookmaker:'Book A',provider:'Feed',phase:'source_display',selection:'A',price,checkedAt:'2026-11-27T0'+h+':00:00Z',...more});
 const rows=[row(1,2),row(2,2.5),row(3,3),row(3,3.1),row(4,1.5),row(5,2),row(5,10,{bookmaker:'Other'}),row(5,8,{provider:'Other'}),row(6,10,{phase:'opening'}),row(6,4,{selection:'B'})];
 const r=H.qualityAudit(rows,fixtures,scope,now,60,20);assert.equal(r.moves.length,2);assert.equal(r.moves[0].pct,33.33);assert.equal(r.moves[1].pct,25);
 const strict=H.qualityAudit(rows,fixtures,scope,now,60,50);assert.equal(strict.moves.length,0);
 const missing=H.qualityAudit([],fixtures,{...scope,date:'2026-11-26',archiveStatus:'unavailable'},now);
 const unknown=H.qualityAudit([],[],{...scope,date:'2026-11-25',fixtureStatus:'unavailable'},now);
 const total=H.qualityRollup([r,missing,unknown])[0];assert.equal(total.days,3);assert.equal(total.comparable,1);assert.equal(total.total,1);assert.equal(total.coverage,100);assert.equal(total.knownFixturesWithoutArchive,1);assert.equal(total.unknownFixtures,1);
 assert.equal(H.qualityRollup([missing])[0].coverage,null);
 const sheets=H.qualitySheets([r]);assert.equal(sheets.find(s=>s.name==='ราคาเปลี่ยนแรง').rows.length,3);assert.equal(sheets.find(s=>s.name==='สรุปรายกีฬา').rows[1][8],100);
 console.log('PASS: movement flags use exact source and market identity, conflict breaks, configurable threshold, weighted coverage and missing-scope exclusions.');
}
checkMovementAndRollup();

function checkQualityTrends(){
 const make=(date,sport,total,any,named,complete)=>({date,sport,total,any,named,complete,missing:any===null||total===null?null:total-any});
 const reports=[make('2026-11-29','football',100,90,80,70),make('2026-11-30','football',10,0,0,0),make('2026-12-01','football',90,45,30,20),make('2026-12-02','football',50,null,null,null),make('2026-12-03','football',null,null,null,null),make('2026-12-01','tennis',10,10,8,7)];
 assert.equal(H.qualityPeriodKey('2026-11-29','week'),'2026-11-23');assert.equal(H.qualityPeriodKey('2026-12-01','week'),'2026-11-30');
 const week=H.qualityPeriods(reports,'week','all');assert.equal(week.length,2);assert.equal(week[1].total,110);assert.equal(week[1].any,55);assert.equal(week[1].coverage,50);assert.equal(week[1].available,3);assert.equal(week[1].expected,5);assert.equal(week[1].knownFixturesWithoutArchive,50);
 const month=H.qualityPeriods(reports,'month','football');assert.equal(month[0].coverage,81.82);assert.equal(month[1].coverage,50);
 const day=H.qualityPeriods(reports,'day','football');assert.equal(day[1].coverage,0);assert.equal(day[3].coverage,null);assert.equal(day[4].total,null);
 const svg=H.qualityTrendSVG(day,'coverage');assert(svg.includes('0.00%'));assert(svg.includes('quality-point-label'));assert(svg.includes('2026-12-02 *'));assert(!svg.includes('NaN'));
 assert.equal(H.qualityTrendSVG([], 'counts'),'<p>ไม่มีช่วงข้อมูลตามตัวกรอง</p>');
 const sheets=H.qualityTrendSheets(reports);assert.equal(sheets.length,9);assert.equal(sheets.filter(s=>s.chart).length,6);assert(sheets.find(s=>s.name==='แนวโน้มรายเดือน').rows.some(r=>r[0]==='football'&&r[9]===81.82));
 const chart=sheets.find(s=>s.name==='กราฟ%วัน');assert.equal(chart.rows[2][1].value,0);assert.equal(chart.rows[4][1],'');
 const fields={period:{value:'day'},sport:{value:'all'},plot:{innerHTML:''}};H.bindQualityTrends({querySelector:s=>fields[s.match(/"([^"]+)"/)[1]]},reports);assert(fields.plot.innerHTML.includes('จำนวน Match'));fields.sport.value='tennis';fields.sport.onchange();assert(fields.plot.innerHTML.includes('100.00%'));
 console.log('PASS: weighted daily/weekly/monthly quality trends, Thai date periods, zero vs unavailable, sport filter, indicators and native Excel charts.');
}
checkQualityTrends();

function checkQualityDimensions(){
 const r=(date,sport,total,any,books,providers,leagues)=>({date,sport,total,any,books,providers,leagues});
 const reports=[
 r('2026-11-30','football',100,90,[{name:'a',matches:60},{name:'b',matches:30}],[{name:'P',matches:90}],[{country:'TH',league:'L',total:70,any:60},{country:'TH',league:'Q',total:30,any:30}]),
 r('2026-12-01','football',10,0,[],[],[{country:'TH',league:'L',total:10,any:0}]),
 r('2026-12-02','football',50,null,[],[],[{country:'TH',league:'L',total:50,any:null}]),
 r('2026-12-03','football',null,null,[],[],[]),
 r('2026-12-04','football',20,10,[{name:'b',matches:10}],[{name:'P',matches:10}],[{country:'JP',league:'L',total:20,any:10}]),
 r('2026-12-01','tennis',10,10,[{name:'a',matches:10}],[{name:'P',matches:10}],[{country:'TH',league:'L',total:10,any:10}])];
 const ids=H.qualityDimensionItems(reports,'books','football');assert.equal(ids.length,2);
 const week=H.qualityDimensionPeriods(reports,'books',['a','b'],'week','football')[0];assert.equal(week.values[0].total,130);assert.equal(week.values[0].any,60);assert.equal(week.values[0].coverage,46.15);assert.equal(week.values[0].knownWithoutArchive,50);assert.equal(week.values[0].unknownFixtures,1);assert(week.partial);
 const daily=H.qualityDimensionPeriods(reports,'books',['a'],'day','football');assert.equal(daily[1].values[0].coverage,0);assert.equal(daily[2].values[0].coverage,null);assert.equal(daily[3].values[0].coverage,null);
 const league=H.qualityDimensionPeriods(reports,'leagues',[JSON.stringify(['TH','L'])],'week','football')[0];assert.equal(league.values[0].total,80);assert.equal(league.values[0].coverage,75);
 const absent=H.qualityDimensionPeriods(reports,'leagues',[JSON.stringify(['TH','L'])],'day','football').at(-1);assert.equal(absent.values[0].coverage,null);assert.equal(absent.values[0].expected,0);
 const country=H.qualityDimensionPeriods(reports,'countries',['TH'],'week','all')[0];assert.equal(country.values[0].total,120);assert.equal(country.values[0].any,100);assert.equal(country.values[0].coverage,83.33);
 const provider=H.qualityDimensionPeriods(reports,'providers',['P'],'week','football')[0];assert.equal(provider.values[0].coverage,76.92);
 const plot=H.qualityDimensionPlot([week],ids,'coverage');const svg=H.qualityTrendSVG(plot.data,plot.def);assert(svg.includes('46.15%'));assert(svg.includes('quality-point-label'));assert(!svg.includes('NaN'));
 const sheets=H.qualityDimensionSheets(reports,'books',ids,'football');assert.equal(sheets.length,13);assert.equal(sheets.filter(s=>s.chart).length,9);assert(sheets.find(s=>s.name==='เปรียบเทียบรายสัปดาห์').rows.some(r=>r[2]==='a'&&r[9]===46.15));assert.equal(sheets.find(s=>s.name==='กราฟ%วัน').rows[3][1],'');
 console.log('PASS: comparative bookmaker/provider/league/country coverage, independent denominators, weighted periods, missing archive gaps, sport filters and native Excel comparison sheets.');
}
checkQualityDimensions();

function checkMonitoring(){
 const doc={generatedAt:'2026-11-27T12:00:00Z',quotas:[{name:'MoviOdds',reservedUtcDay:4,remainingInternalDay:116},{name:'API-Football',reservedUtcDay:null}],points:[{observedAt:'2026-11-27T12:00:00Z',sports:{football:{matches:10,markets:{moneyline:{recorded:8,fresh:5,namedFresh:4}}}}},{observedAt:'2026-11-27T11:00:00Z',sports:{football:{matches:10,markets:{moneyline:{recorded:0,fresh:0,namedFresh:0}}}}},{observedAt:'2026-11-27T13:00:00Z',sports:{football:{matches:null,markets:{}}}},{observedAt:'bad'}]};
 const rows=H.monitoringRows(doc,'football','moneyline');assert.equal(rows.length,3);assert.equal(rows[0].coverage,0);assert.equal(rows[1].coverage,50);assert.equal(rows[1].namedPct,40);assert.equal(rows[2].coverage,null);assert(H.monitoringRows(doc,'tennis','1x2').every(r=>r.coverage===null));
 const sheets=H.monitoringSheets(doc,'football','moneyline');assert.equal(sheets.length,5);assert.equal(sheets[0].rows[1][1],4);assert.equal(sheets[0].rows[2][1],null);assert.equal(sheets[1].rows[2][8],50);
 console.log('PASS: hourly monitoring preserves unknown vs zero, real timestamp ordering, sport/market isolation and internal quota export.');
}
checkMonitoring();

function checkMonitoringAlerts(){
 const now=Date.parse('2026-11-27T12:30:00Z'),p=(hour,total,fresh)=>({observedAt:'2026-11-27T'+hour+':00:00Z',sports:{football:{matches:total,markets:{moneyline:{fresh}}}}});
 const doc={generatedAt:'2026-11-27T12:00:00Z',points:[p('11',20,18),p('12',20,12)],quotas:[{name:'MoviOdds',reservedUtcDay:100,internalDailyCap:120,reservedUtcMonth:4000,internalMonthlyCap:4000},{name:'API-Football',internalDailyCap:90,reservedUtcDay:null}],efficiency:[{provider:'MoviOdds',sport:'tennis',observedAt:'2026-11-27T12:00:00Z',requests:1,matched:10,newRecords:48,matchedPerRequest:10,newRecordsPerRequest:48}]};
 const alerts=H.monitoringAlerts(doc,now);
 assert(alerts.some(a=>a.code==='quota_วัน'&&a.level==='warning'));assert(alerts.some(a=>a.code==='quota_เดือน'&&a.level==='critical'));assert(alerts.some(a=>a.code==='quota_unknown'));
 assert(alerts.some(a=>a.code==='freshness_drop'&&a.value===-30));assert(!alerts.some(a=>a.code==='report_stale'));
 assert(H.monitoringAlerts(doc,now+3*3600000).some(a=>a.code==='observation_stale'));
 assert(H.monitoringAlerts({...doc,points:[p('11',5,5),p('12',5,0)]},now).every(a=>a.code!=='freshness_drop'));
 assert(H.monitoringAlerts({...doc,points:[{...p('11',20,20),observedAt:'2026-11-26T16:00:00Z'},p('12',20,0)]},now).every(a=>a.code!=='freshness_drop'));
 assert.equal(H.monitoringEfficiencyRows(doc)[1][10],10);assert.equal(H.monitoringEfficiencyRows(doc)[1][11],48);
 assert.equal(H.monitoringSheets(doc,'football','moneyline',now).find(s=>s.name==='Alerts').rows.length,alerts.length+1);
 console.log('PASS: quota thresholds, stale-report alerts, same-day freshness drop and source efficiency export with unknown values preserved.');
}
checkMonitoringAlerts();

function checkProviderOverlap(){
 const now=Date.parse('2026-11-27T04:00:00Z'),time='2026-11-27T03:30:00Z',fixtures=['m1','m2','m3','m4','m5','m6','m7'].map((id,i)=>({id,a:id+' A',b:id+' B',league:'L',country:'TH',status:i===6?'completed':i===5?'live':'scheduled'}));
 const row=(id,provider,selection='A',more={})=>({...base,matchId:id,market:'moneyline',period:'match',unit:'winner',line:'',bookmaker:'Book A',provider,phase:'source_display',selection,price:1.8,checkedAt:time,...more});
 const rows=[row('m1','P'),row('m1','P','B'),row('m1','Q'),row('m1','Q','B'),row('m2','P'),row('m2','P','B'),row('m2',''),row('m3','Q'),row('m3','Q','B'),row('m3','R'),row('m4','R'),row('m5',''),row('m7','P'),row('m7','P','A',{price:2.1})];
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const scope={sport,date:'2026-11-27',archiveStatus:'loaded',fixtureStatus:'loaded'},r=H.qualityAudit(rows,fixtures,scope,now),missing=H.qualityAudit([],fixtures,{...scope,date:'2026-11-26',archiveStatus:'unavailable'},now);
  const options={sport,market:'moneyline',mode:'presence',a:'P',b:'Q'},result=H.providerOverlap([r,missing],options),x=result.totals;
  assert.equal(x.total,7);assert.equal(x.both,1);assert.equal(x.onlyA,1);assert.equal(x.onlyB,1);assert.equal(x.neither,4);assert.equal(x.union,3);assert.equal(x.overlapPct,33.33);assert.equal(x.exclusiveA,0);assert.equal(x.exclusiveB,0);assert.equal(x.otherOnly,1);assert.equal(x.unknownOnly,1);assert.equal(x.uncovered,2);assert.equal(x.unknown,7);assert.equal(x.unavailableScopes,1);
  assert.equal(H.providerOverlap([r],{...options,mode:'complete'}).totals.union,3);assert.equal(H.providerOverlap([r],{...options,mode:'complete'}).totals.exclusiveA,1);
  assert.equal(H.providerOverlap([r],{...options,market:'1x2'}).totals.union,0);assert.equal(H.overlapProviderItems([r],sport,'moneyline','presence').length,3);assert.equal(H.overlapSheets(result,options)[1].rows.length,8);
  const queue=H.recoveryCandidates([r,missing],sport,'moneyline');assert.equal(queue[0].id,'m6');assert(queue.every(m=>m.id!=='m7'));assert(queue.some(m=>m.id==='m4'));assert(queue.some(m=>m.id==='m5'));assert(!queue.some(m=>m.id==='m1'));assert.equal(H.recoverySheets([r],sport,'moneyline')[0].rows.length,queue.length+1);
 }
 console.log('PASS: provider overlap and incremental coverage across five sports, complete snapshots, unknown source exclusion, conflict filtering and read-only recovery queue.');
}
checkProviderOverlap();

function checkProviderStrategy(){
 const match=(id,providers,complete=providers)=>({id,providerMarkets:[['moneyline',providers]],completeProviders:[['moneyline',complete]]});
 const r=(date,sport,matches)=>({date,sport,total:matches.length,any:matches.length,matches});
 const reports=[r('2026-11-30','football',[match('a',['P','Q']),match('b',['P']),match('c',['Q','R']),match('d',['']),match('e',[])]),r('2026-12-01','football',[match('a',['R']),match('b',['Q'],[])]),{date:'2026-12-02',sport:'football',total:10,any:null,matches:[]},r('2026-12-01','tennis',[match('a',['P','R'])])];
 const opts={sport:'football',market:'moneyline',mode:'presence',a:'P',b:'Q'};
 const rank=H.providerRanking(reports,{...opts,baseline:'P'});assert.equal(rank.total,7);assert.equal(rank.baselineCount,2);assert.equal(rank.covered,5);assert.equal(rank.unknown,10);assert.equal(rank.unavailableScopes,1);assert.equal(rank.rows[0].name,'Q');assert.equal(rank.rows[0].added,2);assert.equal(rank.rows[0].combined,4);assert.equal(rank.rows[0].combinedPct,57.14);
 assert.equal(rank.rows.find(x=>x.name==='P').added,0);assert.equal(rank.rows.find(x=>x.name==='R').exclusive,1);
 assert.equal(H.providerRanking(reports,{...opts,mode:'complete',baseline:'P'}).rows.find(x=>x.name==='Q').added,1);
 assert.equal(H.providerRanking(reports,{...opts,baseline:''}).rows[0].name,'Q');
 const weekly=H.providerOverlapPeriods(reports,opts,'week');assert.equal(weekly.length,1);assert.equal(weekly[0].date,'2026-11-30');assert.equal(weekly[0].unionPct,57.14);assert.equal(weekly[0].overlapPct,25);assert(weekly[0].partial);
 const daily=H.providerOverlapPeriods(reports,opts,'day');assert.equal(daily[2].unionPct,null);assert.equal(daily[2].both,null);assert.equal(daily[2].unknown,10);
 const sheets=H.providerStrategySheets(reports,opts);assert.equal(sheets.length,14);assert.equal(sheets.filter(s=>s.chart).length,9);assert.equal(sheets.find(s=>s.name==='Overlap รายวัน').rows[3][3],'');
 assert(H.providerStrategyHTML(reports,opts,'week').includes('57.14%'));assert(H.providerStrategyHTML(reports,opts,'week').includes('quality-point-label'));
 console.log('PASS: source rankings, verified incremental baseline coverage, weighted overlap periods, unknown gaps and editable comparison charts.');
}
checkProviderStrategy();

async function checkInplayCenter(){
 const now=Date.parse('2026-11-27T04:00:00Z'),date='2026-11-27',at='2026-11-27T03:30:00Z',old='2026-11-27T01:00:00Z';
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const doc=sport==='tennis'?{matches:[['m1','10:00','e','a','b','live',null,'6:4 2:1',null,null,null,null,null,null,null,null,{checkedAt:at}],['m2','','e','a','b','live'],['m3','','e','a','b','completed',1,'6:4 6:3']],players:{a:{name:'A'},b:{name:'B'}},events:{e:{title:'L'}}}:{matches:[{id:'m1',a:'A',b:'B',competition:'L',status:'live',score:[0,1],periodScores:[[0,2],[1,3]],statusDetail:'source period',checkedAt:at},{id:'m2',a:'C',b:'D',status:'live',checkedAt:old},{id:'m3',a:'E',b:'F',status:'completed',score:[2,1]}]};
  const live={...base,matchId:'m1',market:'moneyline',period:'match-inplay',unit:'winner',line:'',phase:'live',selection:'A',checkedAt:at,observationBasis:'market_polled_at'};
  const records=[live,{...live,selection:'B',price:2.1,observationBasis:'last_price_change'},{...live,phase:'source_display',price:5},{...live,phase:'opening',price:6},{...live,bookmaker:'Conflict',price:1.9},{...live,bookmaker:'Conflict',price:2.0},{...live,checkedAt:'2026-11-27T05:00:00Z'},{...live,matchId:'m3'},{...live,matchId:'orphan'}];
  const fixtures=H.inplayFixtures(doc,sport,date);assert.equal(fixtures.length,3);assert.equal(fixtures[0].score,sport==='tennis'?'6:4 2:1':'0 : 1');assert.equal(fixtures[0].periodScores.length,sport==='tennis'?0:2);
  const model=H.inplayModel(fixtures[0],records,'loaded',now);assert(model.verified);assert.equal(model.quotes.length,2);assert.equal(model.conflicts,1);assert.equal(model.rejected.phase,2);assert.equal(model.rejected.time,1);assert(model.quotes.some(r=>r.freshness.includes('ไม่ยืนยันเวลาตรวจล่าสุด')));assert(model.rows.every(r=>r.phase==='live'));
  assert(!H.inplayModel(fixtures[1],[],'unavailable',now).verified);assert(!H.inplayModel({...fixtures[0],date:'2026-11-26'},records,'loaded',now).verified);
  const result=await H.loadInplayScope(async path=>path.startsWith('odds-history/')?{records}:doc,sport,date,now);assert.equal(result.matches.length,3);assert.equal(result.unlinked,1);assert.equal(result.matches.find(m=>m.fixture.id==='m2').quotes.length,0);
  const missing=await H.loadInplayScope(async path=>{if(path.startsWith('odds-history/'))throw Error('404');return doc},sport,date,now);assert.equal(missing.archiveStatus,'unavailable');assert.equal(missing.matches.length,2);
  const sheets=H.inplaySheets([model]);assert.equal(sheets.length,4);assert.equal(sheets[1].rows.length,3);assert.equal(sheets[0].rows[1][8],model.score);
 }
 assert(fs.readFileSync('dist/sports-match.js','utf8').includes('H.mountInplayMatch'));assert(fs.readFileSync('dist/match-markets.js','utf8').includes('H.mountInplayMatch'));
 console.log('PASS: five-sport In-Play hub, sport-specific scores, explicit live phase only, stale/unknown status, conflict exclusion, missing archive, historical match isolation and Excel export.');
}
checkInplayCenter().catch(e=>{console.error(e);process.exitCode=1});

function checkLiveOddsBoard(){
 const now=Date.parse('2026-11-27T04:00:00Z'),fixture={id:'m1',sport:'football',date:'2026-11-27',status:'live',checkedAt:'2026-11-27T03:55:00Z',a:'A',b:'B'},row=(market,selection,price,minute,more={})=>({...base,matchId:'m1',market,selection,price,phase:'live',period:'match-inplay',unit:market==='totals'?'goals':'winner',line:market==='totals'?'2.5':'',checkedAt:'2026-11-27T03:'+minute+':00Z',observationBasis:'market_polled_at',...more});
 const rows=[row('1x2','1',1.8,'50'),row('1x2','X',3.2,'50'),row('1x2','2',4.4,'50'),row('1x2','1',1.7,'55'),row('1x2','X',3.4,'55'),row('1x2','2',4.7,'55'),row('1x2','1',1.6,'56'),row('1x2','1',1.5,'57',{observationBasis:'last_price_change'}),row('1x2','X',3.8,'57',{observationBasis:'last_price_change'}),row('1x2','2',5,'57',{observationBasis:'last_price_change'}),row('totals','Over',1.9,'55'),row('totals','Under',1.9,'55'),row('totals','Over',2.1,'55',{line:'3.5'}),row('totals','Under',1.7,'55',{line:'3.5'}),row('1x2','1',1.3,'55',{period:'half-2-inplay'}),row('1x2','1',9,'59',{phase:'source_display'})];
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const model=H.inplayModel({...fixture,sport},rows,'loaded',now),summary=H.inplayMarketSummary(model);assert.equal(summary.length,9);assert.equal(summary.find(x=>x.market==='totals').groups,2);assert.equal(summary.find(x=>x.market==='1x2').groups,2);
  const group=H.trendGroups(model.rows.filter(r=>r.market==='1x2')).find(g=>g.period==='match-inplay'),snap=H.inplaySnapshotSets(model,'1x2',group);
  assert.equal(snap.sets.length,2);assert.equal(snap.sets.find(x=>x.basis==='market_polled_at').complete,false);assert.equal(snap.sets.find(x=>x.basis==='last_price_change').complete,true);
  const chart=H.inplayChartModel(model,'1x2',group,'observed',5,'fixed','all',new Set());
  assert.equal(chart.detail.series.length,0);assert.equal(chart.overview.data.length,2);assert.equal(chart.overview.data[1].prices['1'].price,1.7);assert.equal(chart.overviewRows.some(r=>r.observationBasis==='last_price_change'),false);
  assert.equal(H.inplayChartModel(model,'1x2',group,'observed',60).overview.data.length,1);
  assert.equal(H.inplayMarketSummary(H.inplayModel({...fixture,sport},[],'unavailable',now))[0].status,'ไม่ทราบ (คลังโหลดไม่ได้)');
 }
 console.log('PASS: all nine live market summaries, exact latest snapshot sets, partial sets, poll vs last-change separation, independent 5/60-minute overview, five sports.');
}
checkLiveOddsBoard();

function checkLiveOverviewDashboard(){
 const r={...base,phase:'live',period:'match-inplay'};
 const html=H.overviewDashboardMarkup([r],'m1',5);assert(html.includes('ค่าเฉลี่ยทุก 5 นาที'));assert(html.includes('เส้นที่พบมากที่สุดในช่วงที่เลือก'));
 const legacy=H.overviewDashboardMarkup([r],'m1');assert(legacy.includes('ค่าเฉลี่ยทุก 60 นาที'));
 console.log('PASS: dedicated all-market overview supports live bucket intervals without changing legacy aggregation.');
}
checkLiveOverviewDashboard();

function checkTournamentMarketCoverage(){
 const now=Date.parse('2026-11-27T04:00:00Z'),groups=[{key:'A',title:'Cup A',country:'TH',fixtures:[{id:'m1',status:'live'},{id:'m2',status:'scheduled'}]},{key:'B',title:'Cup B',country:'JP',fixtures:[{id:'m3',status:'completed'}]}];
 const p=(id,phase,selection,more={})=>({...base,matchId:id,phase,market:'moneyline',selection,unit:'winner',line:'',...more});
 const rows=[p('m1','opening','A'),p('m1','opening','B'),p('m1','live','A'),p('m1','live','B',{checkedAt:'2026-11-27T02:00:00Z'}),p('m2','source_display','A'),p('m2','source_display','B',{provider:'MoviOdds'}),p('m3','live','A'),p('m3','live','A',{price:2.2}),p('m3','live','B',{price:1}),p('orphan','live','A')];
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const scope={sport,date:'2026-11-27',archiveStatus:'loaded'},m=H.tournamentMarketCoverage(groups,rows,scope,now),get=(k,p,mk='moneyline')=>m.rows.find(r=>r.key===k&&r.phase===p&&r.market===mk);
  assert.equal(m.rows.length,54);assert.equal(get('A','pre').any,2);assert.equal(get('A','pre').complete,1);assert.equal(get('A','live').any,1);assert.equal(get('A','live').complete,0);assert.equal(get('A','unknown').any,1);assert.equal(get('B','live').any,0);assert.equal(get('A','live','correctScore').complete,null);
  assert.equal(H.tournamentMarketRollup(m.rows).find(r=>r.phase==='pre'&&r.market==='moneyline').coverage,66.67);
  assert.equal(H.tournamentMarketGaps(m,'A','live','moneyline').length,1);assert.equal(H.tournamentMarketGaps(m,'','live','moneyline','incomplete').length,3);
  const missing=H.tournamentMarketCoverage(groups,[],{...scope,archiveStatus:'unavailable'},now);assert(missing.rows.every(r=>r.any===null&&r.coverage===null));assert.equal(H.tournamentMarketGaps(missing,'','live','moneyline').length,0);
  assert.equal(H.tournamentMarketSheets(m)[1].rows.length,55);
 }
 console.log('PASS: daily tournament nine-market coverage, explicit phase isolation, incomplete snapshots, conflict exclusion, weighted totals, unavailable archives, match drilldown and Excel.');
}
checkTournamentMarketCoverage();

function checkTournamentCoverageScope(){
 const now=Date.parse('2026-11-27T04:00:00Z'),groups=[{key:'a',title:'Cup',fixtures:[{id:'m1',status:'live'},{id:'m2',status:'scheduled'},{id:'m3',status:'completed'},{id:'m4',status:'cancelled'}]}];
 const p=(id,sel,basis)=>({...base,matchId:id,phase:'live',market:'moneyline',unit:'winner',line:'',selection:sel,observationBasis:basis});
 const rows=[p('m1','A','market_polled_at'),p('m1','B','last_price_change'),p('m3','A','market_polled_at'),p('m3','B','market_polled_at')];
 const model=H.tournamentMarketCoverage(groups,rows,{sport:'football',date:'2026-11-27',archiveStatus:'loaded'},now);
 const row=m=>m.rows.find(r=>r.phase==='live'&&r.market==='moneyline');
 assert.equal(row(model).total,4);assert.equal(row(model).any,2);assert.equal(row(model).complete,1);
 const played=H.tournamentMarketView(model,'played'),live=H.tournamentMarketView(played,'live'),scheduled=H.tournamentMarketView(model,'scheduled');
 assert.equal(row(played).total,2);assert.equal(row(played).coverage,100);assert.equal(row(played).completeCoverage,50);
 assert.equal(row(live).total,1);assert.equal(row(live).complete,0);
 assert.equal(row(scheduled).coverage,0);assert.equal(row(H.tournamentMarketView(live,'all')).total,4);
 assert.equal(H.tournamentMarketGaps(live,'','live','moneyline','incomplete').length,1);
 assert.equal(H.tournamentMarketGapSheets(live,'','live','moneyline','incomplete')[0].rows.length,2);
 assert(H.tournamentMarketBars([row(played)]).includes('100.00%'));
 const unknown=H.tournamentMarketView(H.tournamentMarketCoverage(groups,[],{sport:'football',date:'2026-11-27',archiveStatus:'unavailable'},now),'live');
 assert.equal(row(unknown).total,1);assert.equal(row(unknown).coverage,null);assert(!H.tournamentMarketBars([row(unknown)]).includes('0.00%'));
 assert(H.tournamentMarketSheets(played)[2].rows.some(r=>r[0]==='ตัวหาร'&&r[1].includes('Live หรือจบแล้ว')));
 console.log('PASS: status-specific denominators, source time-basis isolation, chart coverage, gap export and unknown archive states.');
}
checkTournamentCoverageScope();

async function checkTournamentHistory(){
 const now=Date.parse('2026-11-27T04:00:00Z'),dates=['2026-11-25','2026-11-26','2026-11-27'],target={title:'Cup',country:'TH',watchLevel:'ITF'};
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const fixtures=(n)=>Array.from({length:n},(_,i)=>sport==='tennis'?['m'+i,'','e','a','b','completed']:{id:'m'+i,competition:'Cup',country:'TH',status:'completed'});
  const docs=(n)=>({matches:fixtures(n),...(sport==='tennis'?{events:{e:{title:'Cup',country:'TH',level:'ITF'}}}:{})});
  const r=(id,selection)=>({...base,matchId:id,market:'moneyline',unit:'winner',line:'',phase:'opening',selection});
  const get=async path=>{if(path.includes('registry'))return {};const date=dates.find(d=>path.includes(d));if(path.startsWith('odds-history/')){if(date===dates[2])throw Error('404');return {records:date===dates[0]?[r('m0','A'),r('m0','B'),r('m1','A')]:[]}}return docs(date===dates[0]?2:date===dates[1]?1:3)};
  const h=await H.loadTournamentHistory(get,sport,[target],dates[0],dates[2],()=>{},()=>true,now);
  const opts={key:'',phase:'pre',market:'moneyline',status:'all'},daily=H.tournamentHistoryPeriods(h,{...opts,period:'day'}),week=H.tournamentHistoryPeriods(h,{...opts,period:'week'});
  assert.equal(daily.length,3);assert.equal(daily[0].coverage,100);assert.equal(daily[0].completePct,50);assert.equal(daily[1].coverage,0);assert.equal(daily[2].coverage,null);assert.equal(daily[2].knownWithoutArchive,3);assert.equal(week[0].coverage,66.67);assert.equal(week[0].completePct,33.33);assert(week[0].partial);
  assert.equal(H.tournamentHistoryPeriods(h,{...opts,status:'live'})[0].coverage,null);assert.equal(H.tournamentHistoryPeriods(h,{...opts,market:'correctScore'})[0].completePct,null);
  const sheets=H.tournamentHistorySheets(h,opts);assert.equal(sheets.length,14);assert.equal(sheets.filter(s=>s.chart).length,8);
  const missing=await H.loadTournamentHistory(async path=>{if(path.startsWith('odds-history/'))return {records:[]};if(path.includes('registry'))return {};throw Error('404')},sport,[target],dates[0],dates[0],()=>{},()=>true,now);
  assert.equal(H.tournamentHistoryPeriods(missing,opts)[0].unknownFixtures,1);
  assert.equal(await H.loadTournamentHistory(get,sport,[target],dates[0],dates[0],()=>{},()=>false,now),null);
 }
 assert.equal(H.tournamentHistoryKey({title:' CUP ',country:'TH',level:'ITF'},'tennis'),H.tournamentHistoryKey(target,'tennis'));
 assert(H.tournamentHistoryKey(target,'football')!==H.tournamentHistoryKey(target,'tennis'));
 console.log('PASS: five-sport tournament coverage history, exact identity, daily/weekly/monthly weighted ratios, missing fixture/archive separation, zero denominator, cancellation and native chart sheets.');
}
checkTournamentHistory().catch(e=>{console.error(e);process.exitCode=1});

function checkTournamentHistoryAnalysis(){
 const now=Date.parse('2026-11-27T04:00:00Z'),a={key:'a',title:'Cup A',country:'TH',fixtures:[{id:'a1',status:'completed'},{id:'a2',status:'completed'}]},b={key:'b',title:'Cup B',country:'JP',fixtures:[{id:'b1',status:'completed'}]};
 const row=(id,selection,market='moneyline')=>({...base,matchId:id,market,selection,phase:'opening',unit:'winner',line:''});
 const model=H.tournamentMarketCoverage([a,b],[row('a1','A'),row('a1','B'),row('b1','A')],{sport:'football',date:'2026-11-27',archiveStatus:'loaded'},now);
 const history={sport:'football',start:'2026-11-26',end:'2026-11-27',targets:[a,b],reports:[{date:'2026-11-26',model:null},{date:'2026-11-27',model}]},opts={key:'',market:'moneyline',phase:'pre',status:'all',period:'day'};
 const rank=H.tournamentHistoryRanking(history,opts);assert.equal(rank[0].key,'b');assert.equal(rank[0].coverage,100);assert.equal(rank[1].coverage,50);assert(rank[0].partial);assert.equal(rank[1].completePct,50);
 const cmp=H.tournamentHistoryComparison(history,opts,['a','b'],'coverage');assert.equal(cmp.points[0].v0,null);assert.equal(cmp.points[1].v0,50);assert.equal(cmp.points[1].v1,100);
 const yearly=H.tournamentHistoryPeriods(history,{...opts,period:'year'});assert.equal(yearly[0].date,'2026-01-01');assert.equal(yearly[0].coverage,66.67);assert.equal(yearly[0].expected,2);
 const heat=H.tournamentHistoryHeatmap(history,opts);assert.equal(heat.length,9);assert.equal(heat.find(r=>r.market==='setHandicap').applicability,'na');assert(H.tournamentHistoryHeatmapHTML(heat).includes('N/A'));assert(H.tournamentHistoryHeatmapHTML(heat).includes('66.67%'));
 assert.equal(H.tournamentMarketApplicability('football','setHandicap',1),'observed');assert.equal(H.tournamentMarketApplicability('tennis','1x2',0),'optional');
 const sheets=H.tournamentHistoryAnalysisSheets(history,opts,['a','b'],'coverage');assert.equal(sheets.length,6);assert.equal(sheets.filter(s=>s.chart).length,1);assert.equal(sheets[1].rows.find(r=>r[1]==='ไม่เกี่ยวข้องโดยทั่วไป')[2],'N/A');
 assert.equal(H.tournamentMarketSheets(model)[1].rows.find(r=>r.at(-1)==='ไม่เกี่ยวข้องโดยทั่วไป')[7],'N/A');
 console.log('PASS: annual selected-range aggregation, tournament ranking, multi-series comparison, heatmap, evidence-overrides-market-guidance and editable analysis workbook.');
}
checkTournamentHistoryAnalysis();


{
 const now=Date.parse('2026-11-28T03:00:00Z');
 const doc={generatedAt:'2026-11-28T02:00:00Z',targetPctEachMarket:80,coverage:{
  football:{matches:11,marketCoverage:{'1x2':{recordedFullMatchCount:8,freshFullMatchCount:4},correctScore:{recordedFullMatchCount:9,freshFullMatchCount:2}},providerFullMatchContributions:{'<Example>':{'1x2':{completeOrPresenceMatches:5,freshCompleteOrPresenceMatches:2,exclusiveMatchesAmongNamedProviders:3}}}},
  tennis:{matches:10,marketCoverage:{moneyline:{recordedFullMatchCount:9,freshFullMatchCount:9}}},
  basketball:{matches:0,marketCoverage:{moneyline:{recordedFullMatchCount:0,freshFullMatchCount:0}}},
  volleyball:{matches:10,marketCoverage:{moneyline:{recordedFullMatchCount:11,freshFullMatchCount:12}}}
 },recoveryPlanning:{status:'ok',sports:{football:{marketGaps:{'1x2':{missing:3,recoverableMissing:1,terminalMissing:1,unconfirmedStatusMissing:1,maxIfActiveGapsRecovered:9}}}}}};
 const m=H.coverageTargetModel(doc,now);
 assert.equal(m.summary.length,5);assert.equal(m.ageMinutes,60);
 const football=m.summary.find(x=>x.sport==='football');assert.equal(football.mainPct,72.73);assert.equal(football.mainGap,1);assert.equal(football.allMet,false);assert.equal(football.known,2);assert.equal(football.total,7);
 const r=m.markets.find(x=>x.sport==='football'&&x.market==='1x2');assert.equal(r.target,9);assert.equal(r.freshPct,36.36);assert.equal(r.freshGap,5);assert.equal(r.ceilingPct,81.82);assert.equal(r.afterRecovery,0);
 assert.equal(m.summary.find(x=>x.sport==='tennis').allMet,null);
 assert.equal(m.summary.find(x=>x.sport==='basketball').mainPct,null);
 assert.equal(m.summary.find(x=>x.sport==='volleyball').mainPct,null);
 assert.equal(m.summary.find(x=>x.sport==='badminton').n,null);
 assert.equal(m.markets.find(x=>x.sport==='football'&&x.market==='correctScore').measurement,'พบราคาเท่านั้น');
 assert.equal(m.providers[0].exclusive,3);assert.equal(m.providers[0].pct,45.45);
 assert.equal(H.coverageTargetSheets(m,'football','1x2')[1].rows.length,2);
 assert.equal(H.coverageTargetSheets(m,'tennis','all')[1].rows.length,7);
 assert.equal(H.coverageTargetSheets(m,'football','1x2').length,4);
 assert.throws(()=>H.coverageTargetModel({...doc,generatedAt:'2026-11-28T04:00:00Z'},now));
 assert.throws(()=>H.coverageTargetModel({...doc,targetPctEachMarket:70},now));
 assert.equal(H.coverageTargetModel({...doc,recoveryPlanning:null},now).markets[0].ceilingPct,null);
 console.log('PASS: 80% complete-set target, integer gaps, missing markets, fresh coverage, active recovery ceiling, provider overlap and filtered Excel data.');
}


async function checkExplicitQuoteEvidence(){
 const now=Date.parse('2026-11-27T04:00:00Z'),r={...base,market:'moneyline',unit:'winner',line:'',selection:'A',checkedAt:'2026-11-27T03:55:00Z',phase:'source_display'};
 for(const sport of ['football','tennis','basketball','volleyball','badminton']){
  const live=[{...r,sport,stage:'in-play'},{...r,sport,inPlay:true},{...r,sport,phase:' LIVE '}];
  const rejected=[{...r,sport,stage:'live',inPlay:false},{...r,sport,phase:'prematch',stage:'live'},{...r,sport,phase:'opening',inPlay:true},{...r,sport,phase:'live',stage:'final'},{...r,sport,status:'live'}];
  assert.equal(H.inplayRows([...live,...rejected],'m1',now).rows.length,3);
  assert.equal(H.inplayRows([...live,...rejected],'m1',now).rejected.phase,5);
  const q={price:1.8,stage:'in-play',inPlay:true,observationBasis:'market_polled_at',opening:{price:1.7}};
  const fallback=sport==='tennis'?H.tennisMatchRows({checkedAt:r.checkedAt,markets:{moneyline:[{period:'match',unit:'winner',line:'',bookmakers:[{name:'Book A',selections:{A:q}}]}]}},'m1'):H.sportsMatchRows({id:'m1',priceQuotes:[{...q,market:'match_winner',checkedAt:r.checkedAt,sides:[{price:1.8,bookmaker:'Book A'}]}]},'m1');
  assert.equal(H.explicitQuoteStage(fallback[0]),'live');
  assert.equal(fallback[0].observationBasis,'market_polled_at');
  if(sport==='tennis')assert.equal(H.explicitQuoteStage(fallback[1]),'unknown');
  const merged=await H.matchHistory(async()=>({records:[r,{...r,stage:'live'}]}),sport,'2026-11-27','m1',[]);
  assert.equal(merged.rows.length,2);
  assert.equal(H.inplayRows(merged.rows,'m1',now).rows.length,1);
 }
 console.log('PASS: explicit quote stage, conflicting evidence, fallback and archive separation for five sports.');
}
checkExplicitQuoteEvidence().catch(e=>{console.error(e);process.exitCode=1});


function checkHourlyInplayCoverage(){
 const now=Date.parse('2026-11-28T05:00:00Z'),entry=(n,covered,archivePresent=true)=>({inplay:{freshLiveFixtureMatches:n,freshLiveFixturesWithInplayOdds:covered,archivePresent}});
 const doc={generatedAt:'2026-11-28T04:00:00Z',targetIntervalMinutes:60,sports:{football:entry(11,8),tennis:entry(10,8),basketball:entry(0,0),volleyball:entry(5,0,false),badminton:entry(4,5)}};
 const model=H.hourlyInplayCoverage(doc,now),rows=Object.fromEntries(model.rows.map(r=>[r.sport,r]));
 assert.equal(model.rows.length,5);assert.equal(model.stale,false);
 assert.equal(rows.football.pct,72.73);assert.equal(rows.football.target,9);assert.equal(rows.football.gap,1);assert.equal(rows.football.status,'below_target');
 assert.equal(rows.tennis.pct,80);assert.equal(rows.tennis.status,'met');assert.equal(rows.tennis.gap,0);
 assert.equal(rows.basketball.pct,null);assert.equal(rows.basketball.status,'no_live_fixtures');
 assert.equal(rows.volleyball.covered,null);assert.equal(rows.volleyball.pct,null);assert.equal(rows.volleyball.status,'archive_unavailable');
 assert.equal(rows.badminton.status,'invalid_counts');assert.equal(rows.badminton.pct,null);
 assert.equal(H.hourlyInplayCoverage(doc,now+1).stale,true);
 const old=H.hourlyInplayCoverage({...doc,sports:{football:{matches:100}}},now);assert(old.rows.every(r=>r.pct===null&&r.status==='not_reported'));
 assert.throws(()=>H.hourlyInplayCoverage({...doc,generatedAt:'2026-11-28T05:00:01Z'},now));
 assert.throws(()=>H.hourlyInplayCoverage({...doc,targetIntervalMinutes:120},now));
 const sheets=H.hourlyInplaySheets(model);assert.equal(sheets.length,2);assert.equal(sheets[0].rows.length,6);assert.equal(sheets[0].rows[3][3],'');
 console.log('PASS: hourly In-Play coverage, exact 80% gap, stale report, missing archive, invalid counts and Excel rows.');
}
checkHourlyInplayCoverage();


function checkHourlyRecoveryHistory(){
 const now=Date.parse('2026-11-28T05:30:00Z'),ip={archivePresent:true,freshLiveFixtureMatches:10,freshLiveFixturesWithInplayOdds:8},r={observedAt:'2026-11-28T04:55:00Z',sports:{football:{missingToFresh:3,staleToFresh:2,freshToGap:1}}};
 const points=[{observedAt:'2026-11-28T03:00:00Z',sports:{}},{observedAt:'2026-11-28T05:00:00Z',sports:{football:{inplay:ip}},fallbackRecovery:r},{observedAt:'2026-11-28T05:20:00Z',sports:{football:{inplay:{...ip,archivePresent:false}}},fallbackRecovery:r},{observedAt:'2026-11-28T06:00:00Z',sports:{football:{inplay:ip}}}];
 const rows=H.hourlyRecoveryRows({points},'football',now);
 assert.equal(rows.length,3);assert.equal(rows[0].coverage,null);assert.equal(rows[1].coverage,80);assert.equal(rows[1].missingRecovered,3);assert.equal(rows[1].staleRecovered,2);assert.equal(rows[2].coverage,null);assert.equal(rows[2].missingRecovered,null);
 assert(H.hourlyRecoveryRows({points},'tennis',now).every(r=>r.coverage===null&&r.missingRecovered===null));
 assert.equal(H.hourlyRecoverySheets(rows,'football')[0].rows[1][4],'');
 assert.equal(H.hourlyRecoverySheets(rows,'football')[0].rows[2][5],3);
 console.log('PASS: hourly recovery history, legacy unknown points, no duplicated recovery attempt, no future points and Excel rows.');
}
checkHourlyRecoveryHistory();


function checkMappingDiagnosticSheets(){
 const doc={lastAttempt:{attemptedAt:'2026-11-28T09:00:00Z',sports:{
 football:{status:'ok',todayMapping:{date:'2026-11-28',distinctSourceIds:100,sameDayMatchedSourceIds:10,eligibleCanonicalMatches:40,matchedCanonicalMatches:10},mappingDiagnostics:{kickoff_review_required:7},todayMappingDiagnostics:{kickoff_review_required:2}},
 tennis:{status:'ok',todayMapping:{date:'2026-11-28',distinctSourceIds:0,sameDayMatchedSourceIds:0,eligibleCanonicalMatches:0,matchedCanonicalMatches:0}},
 basketball:{status:'failed',todayMapping:{distinctSourceIds:100,sameDayMatchedSourceIds:50}}}}};
 const sheets=H.mappingDiagnosticSheets(doc,'all');
 assert.equal(sheets.length,3);assert.equal(sheets[0].rows.length,6);
 const f=sheets[0].rows[1];assert.equal(f[4],10);assert.equal(f[7],25);
 assert.equal(sheets[0].rows[2][4],'');assert.equal(sheets[0].rows[3][2],'');
 assert(sheets[1].rows.some(r=>r[2]===2&&r[3]===7));
 assert.equal(H.mappingDiagnosticSheets(doc,'tennis')[0].rows.length,2);
 assert(H.mappingDiagnosticSheets(doc,'tennis')[1].rows.slice(1).every(r=>r[2]===''&&r[3]===''));
 assert(H.mappingDiagnosticSheets({},'all')[0].rows.slice(1).every(r=>r[4]===''));
 console.log('PASS: mapping diagnostics dashboard, old reports, failed boards, zero denominator and filtered Excel sheets.');
}
checkMappingDiagnosticSheets();

;{
 const input=[{...base,phase:'live'},{...base,stage:'prematch'},{...base,phase:'live',inPlay:false},{...base,phase:'opening',stage:'inplay'},{...base,status:'live'},{...base,stage:'in_play'}];
 assert.deepEqual(json(H.historyStageCounts(input)),{inplay:2,prematch:1,unknown:3});
 assert.equal(H.historyStageRows(input,'all').length,6);
 assert.equal(H.historyStageRows(input,'inplay').length,2);
 assert.equal(H.historyStageRows(input,'prematch').length,1);
 assert.equal(H.historyStageRows(input,'unknown').length,3);
 assert(H.historyStageRows(input,'inplay').every(r=>H.explicitQuoteStage(r)==='live'));
 const code=fs.readFileSync('dist/odds-history.js','utf8');
 for(const anchor of ['const filtered=stageRecords.filter','mountOverviewDashboard(dashboard,stageRecords','trendPanel(key,stageRecords','attachTrend(root,stageRecords','stage.onchange=draw'])assert(code.includes(anchor),anchor);
 console.log('PASS: stage filters distinguish explicit evidence and scope all main odds graphs and exports.');
}


function checkPrimaryStatus(){
 const stamp='2026-11-30T14:00:00Z',clock=Date.parse(stamp)+60000;
 const count=(n,c)=>({matches:n,completeFreshMatches:c,targetPct:80});
 const sports=Object.fromEntries(['football','tennis','basketball','volleyball','badminton'].map(s=>{
  const market=s==='football'?'1x2':'moneyline',zero=s==='badminton',all=zero?count(0,0):count(10,5),active=zero?count(0,0):count(6,2);
  return [s,{matches:all.matches,markets:{[market]:{matchesWithCompleteFreshPrices:all.completeFreshMatches}},primaryCoverageAudit:{market,allFixtures:all,activeFixtures:active,byStatus:zero?{}:{scheduled:count(4,2),live:count(2,0),completed:count(4,3)}}}];
 }));
 const doc={generatedAt:stamp,targetIntervalMinutes:60,sports};
 const m=H.primaryStatusModel(doc,clock);
 assert.equal(m.sports.length,5);assert.equal(m.stale,false);assert(m.sports.every(s=>s.valid));
 for(const s of m.sports){
  const zero=s.sport==='badminton';
  const target=s.sport==='tennis'?90:80;
  assert.equal(s.target,target);assert.equal(s.rows[0].pct,zero?null:50);assert.equal(s.rows[0].gap,zero?null:target/10-5);
  assert.equal(s.rows[1].pct,zero?null:33.33);
  const bars=H.primaryStatusBars(s);
  assert(bars.includes('left:'+target+'%')&&!bars.includes('NaN')&&!bars.includes('undefined'));
  if(zero){assert(!bars.includes('>0.00%<'));assert(bars.includes('>—<'))}
  else assert(bars.includes('50.00%')&&bars.includes('0.00%'));
 }
 assert.equal(H.primaryStatusSheets(m,'tennis')[0].rows.length,6);
 assert.equal(H.primaryStatusSheets(m,'tennis')[0].rows[1][7],90);
 assert.equal(H.primaryStatusSheets(m,'tennis')[0].rows[1][8],4);
 assert.equal(H.primaryStatusSheets(m,'football')[0].rows[1][7],80);
 assert.equal(H.primaryStatusSheets(m,'badminton')[0].rows[1][8],'');
 assert.equal(H.primaryStatusSheets(m,'badminton')[0].rows[1][6],'');
 assert.equal(H.primaryStatusModel(doc,clock+3600000).stale,true);
 assert.throws(()=>H.primaryStatusModel(doc,Date.parse(stamp)-1));
 for(const change of [
  a=>({...a,activeFixtures:count(7,2)}),
  a=>({...a,allFixtures:count(10,6)}),
  a=>({...a,byStatus:{...a.byStatus,live:count(2,3)}}),
  a=>({...a,byStatus:{...a.byStatus,unexpected:count(0,0)}}),
  a=>({...a,allFixtures:{...a.allFixtures,targetPct:90}})
 ]){
  const invalid={...doc,sports:{...sports,football:{...sports.football,primaryCoverageAudit:change(sports.football.primaryCoverageAudit)}}};
  const s=H.primaryStatusModel(invalid,clock).sports.find(s=>s.sport==='football');
  assert.equal(s.valid,false);assert(H.primaryStatusBars(s).includes('ยังไม่มีข้อมูล'));
 }
 const unavailable={...doc,sports:{...sports,tennis:{...sports.tennis,primaryCoverageGoal:{targetPct:90,market:'moneyline',fixturePresent:true,archivePresent:false}}}};
 assert.equal(H.primaryStatusModel(unavailable,clock).sports.find(s=>s.sport==='tennis').valid,false);
 const available={...doc,sports:{...sports,tennis:{...sports.tennis,primaryCoverageGoal:{targetPct:90,market:'moneyline',fixturePresent:true,archivePresent:true}}}};
 assert.equal(H.primaryStatusModel(available,clock).sports.find(s=>s.sport==='tennis').rows[0].gap,4);
 const legacy={...doc,sports:{football:{matches:10}}};
 assert(H.primaryStatusModel(legacy,clock).sports.every(s=>!s.valid));
 console.log('PASS: five-sport primary status charts, 90% tennis / 80% other goals, exact aggregate reconciliation, stale reports, zero vs unknown and Excel export.');
}
checkPrimaryStatus();
