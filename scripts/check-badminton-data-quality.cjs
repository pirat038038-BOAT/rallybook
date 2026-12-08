const assert=require('node:assert/strict'),Q=require('../dist/badminton-data-quality.js');
const stat={records:4,confirmed:1,eligibleOdds:2,priced:1,validGames:1,rankedBoth:0,unconfirmed:1};
const doc={daily:stat,archive:stat};
const html=Q.qualityHtml(doc);assert(html.includes('50.00% (1/2)'));assert(html.includes('ต่ำกว่าเป้าหมาย'));assert(html.includes('0.00% (0/1)'));assert(html.includes('ไม่มีฐานจำนวนแมตช์จริงทั่วโลก'));
const zero=Object.fromEntries(Object.keys(stat).map(k=>[k,0]));assert(!Q.qualityHtml({daily:zero,archive:zero}).includes('NaN'));
const events=[{name:'<Open>',country:'THA',providers:['test'],dates:[{date:'2026-12-01',counts:{scheduled:2}},{date:'2027-01-01',counts:{cancelled:1}}]}];
const found=Q.selectEvents(events,'2026-11-30',7,'tha');assert.equal(found[0].dates.length,1);assert.equal(Q.selectEvents(events,'2026-11-30',0).at(0).dates.length,2);assert(Q.calendarHtml(found).includes('&lt;Open&gt;'));assert(Q.calendarHtml(found).includes('2 แมตช์'));assert(Q.dailyHtml([{date:'2026-11-30',...stat}]).includes('50.00%'));
console.log('PASS: quality percentages, safe calendar rendering, date windows and empty values');

const fresh={eligible:4,fresh:1,missing:1,stale:1,unverified:1,providers:[{provider:'<API>',eligible:4,fresh:1,missing:1,stale:1,unverified:1}],gaps:[{id:'a',date:'2026-11-30',a:'<A>',b:'B',reason:'missing',provider:'P'},{id:'b',date:'2026-11-30',a:'C',b:'D',reason:'stale',provider:'P'}]};
assert(Q.freshnessHtml(fresh).includes('25.00% (1/4)'));assert(Q.freshnessHtml(fresh).includes('&lt;API&gt;'));
assert.equal(Q.gapRows(fresh,'missing','a').length,1);assert.equal(Q.gapRows(fresh,'stale','a').length,0);
assert(Q.gapHtml(Q.gapRows(fresh,'missing')).includes('&lt;A&gt;'));
assert(!Q.freshnessHtml({eligible:0,fresh:0,missing:0,stale:0,unverified:0,providers:[]}).includes('NaN'));
console.log('PASS: freshness dashboard and searchable gaps');

assert(Q.freshnessHtml(fresh,'วันนี้').includes('· วันนี้ ·'));
assert(Q.freshnessHtml(fresh).includes('ผูกกับแมตช์ได้'));
assert(!Q.freshnessHtml(null,'วันนี้').includes('NaN'));
console.log('PASS: freshness scope and legacy missing report');

const csv=Q.gapCSV(Q.gapRows(fresh,'missing'));assert(csv.includes('"missing"')&&!csv.includes('"stale"'));assert(csv.charCodeAt(0)===0xfeff);assert(Q.gapCSV([{a:'=1+1'}]).includes("'=1+1"));assert(Q.gapCSV([{a:'\tname'}]).includes("'\tname"));
const now=new Date('2026-11-30T05:00:00Z');assert.equal(Q.reportNotice({generatedAt:'2026-11-30T04:00:00Z',asOf:'2026-11-30'},now),'');assert(Q.reportNotice({generatedAt:'2026-11-30T03:59:59Z',asOf:'2026-11-30'},now));assert(Q.reportNotice({generatedAt:'2026-11-30T04:00:00Z',asOf:'2026-11-29'},now));
console.log('PASS: filtered export and stale report warnings');

const cols=[{column:'round',eligible:10,missing:8,sources:['SportsAPI','<BWF>']},{column:'gameScores',eligible:0,missing:0,sources:[]},{column:'rankA',eligible:10,missing:3,sources:['BWF']},{column:'score',eligible:2,missing:3,sources:[]}];
const colDoc={columnGapsToday:cols,columnGapsUpcoming:[cols[2]],days:[{date:'2026-11-30',columnGaps:[cols[0]]}]};
const c=Q.columnRows(colDoc);assert.equal(c.length,3);assert.equal(c[0].column,'round');assert.equal(Q.columnRows(colDoc,'today',true).length,2);assert.equal(Q.columnRows(colDoc,'upcoming').length,1);assert.equal(Q.columnRows(colDoc,'2026-11-30').length,1);assert.equal(Q.columnRows(colDoc,'2027-01-01'),null);
const h=Q.columnHtml(c);assert(h.includes('20.00%')&&h.includes('&lt;BWF&gt;')&&h.includes('—')&&!h.includes('NaN'));
assert(Q.columnHtml(null).includes('ยังไม่มีรายงาน'));
const exported=Q.columnCSV(c,'today','2026-12-01T12:00:00Z');assert(exported.charCodeAt(0)===0xfeff&&exported.includes('"20.00"')&&exported.includes('"gameScores","0","0","0",""'));
assert(Q.columnCSV([{column:'=x',eligible:1,missing:1,sources:[]}],'today','').includes("'=x"));
console.log('PASS: column coverage scopes, zero denominators, filtered aggregate export and escaped rendering');

const revised={...stat,confirmed:4,eligibleGames:2,validGames:1};
assert(Q.qualityHtml({daily:revised,archive:revised}).includes('50.00% (1/2)'));
assert(Q.dailyHtml([{date:'2026-12-01',...revised}]).includes('50.00% (1/2)'));
const trendDoc={days:[{date:'2026-11-29',columnGaps:[{column:'round',eligible:0,missing:0}]},{date:'2026-11-30',columnGaps:[{column:'round',eligible:4,missing:1}]},{date:'2026-12-01',columnGaps:[]}]};
const trend=Q.columnTrendHtml(trendDoc,'round');assert(trend.includes('75.00% (3/4)')&&trend.includes('2026-11-29 · —')&&trend.includes('2026-12-01 · —')&&!trend.includes('NaN'));
assert(Q.columnTrendHtml({days:[]},'round').includes('ยังไม่มีตัวอย่าง'));
console.log('PASS: regular game coverage and daily column trend gaps');
const games={eligible:2,valid:1,missing:1,gapCount:1,gaps:[{id:'m',date:'2026-12-08',a:'<A>',b:'B',category:'MS',provider:'<P>',reason:'missing_games'}],categories:[{category:'MS',eligible:2,valid:1,missing:1}],providers:[{provider:'<P>',eligible:2,valid:1,missing:1}],reasons:{missing_games:1}};
assert(Q.gameQualityHtml(games).includes('50.00% (1/2)'));
assert(Q.gameQualityHtml(games).includes('ไม่มีคะแนนรายเกม'));
assert(Q.gameQualityHtml(games).includes('&lt;A&gt;'));
assert(Q.gameQualityHtml(games).includes('&lt;P&gt;'));
assert(Q.gameQualityHtml({...games,gapCount:9}).includes('รายงานคะแนนไม่สอดคล้องกัน'));
assert(Q.gameQualityHtml(null).includes('ยังไม่มีรายงาน'));
assert(!Q.gameQualityHtml({eligible:0,valid:0,missing:0,gapCount:0,gaps:[],categories:[],providers:[],reasons:{}}).includes('NaN'));
console.log('PASS: game-score gap report, empty and inconsistent counts, escaped match labels');
