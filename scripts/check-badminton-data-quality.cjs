const assert=require('node:assert/strict'),Q=require('../dist/badminton-data-quality.js');
const stat={records:4,confirmed:1,eligibleOdds:2,priced:1,validGames:1,rankedBoth:0,unconfirmed:1};
const doc={daily:stat,archive:stat};
const html=Q.qualityHtml(doc);assert(html.includes('50.00% (1/2)'));assert(html.includes('ต่ำกว่าเป้าหมาย'));assert(html.includes('0.00% (0/1)'));assert(html.includes('ไม่มีฐานจำนวนแมตช์จริงทั่วโลก'));
const zero=Object.fromEntries(Object.keys(stat).map(k=>[k,0]));assert(!Q.qualityHtml({daily:zero,archive:zero}).includes('NaN'));
const events=[{name:'<Open>',country:'THA',providers:['test'],dates:[{date:'2026-12-01',counts:{scheduled:2}},{date:'2027-01-01',counts:{cancelled:1}}]}];
const found=Q.selectEvents(events,'2026-11-30',7,'tha');assert.equal(found[0].dates.length,1);assert.equal(Q.selectEvents(events,'2026-11-30',0).at(0).dates.length,2);assert(Q.calendarHtml(found).includes('&lt;Open&gt;'));assert(Q.calendarHtml(found).includes('2 แมตช์'));assert(Q.dailyHtml([{date:'2026-11-30',...stat}]).includes('50.00%'));
console.log('PASS: quality percentages, safe calendar rendering, date windows and empty values');
