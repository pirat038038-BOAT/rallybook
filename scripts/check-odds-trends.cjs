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
