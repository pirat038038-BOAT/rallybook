'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),M=require('../dist/monitor-charts.js');
const rows=[{status:'completed',winner:1,competition:'A',prices:[1.8,2]},{status:'completed',winner:2,sourceConflicts:[{}],competition:'A',prices:[1.9,null]},{status:'completed',winner:'draw',competition:'B'},{status:'live',competition:'B'},{status:'scheduled',competition:'<C>'},{status:'postponed',competition:'D'}];
const m=M.dailyModel(rows,{groupLabel:r=>r.competition,priceState:r=>r.prices?.every(x=>x>1)?'priced':r.prices?.some(x=>x>1)?'partial':'missing'});
assert.equal(m.total,6);assert.deepEqual(m.counts,{scheduled:1,live:1,completed:3,other:1});assert.deepEqual(m.outcomes,{a:1,b:0,draw:1,unconfirmed:1});assert.deepEqual(m.prices,{priced:1,partial:1,missing:4,priceUnknown:0});
assert(M.dailyHtml(m,'2026-11-29').includes('&lt;C&gt;'));assert(M.dailyHtml(m,'2026-11-29').includes('16.7%'));
const extra=M.dailyModel(rows,{priceSupported:false});assert.equal(extra.prices.priceUnknown,6);assert(M.dailyHtml(extra,'').includes('ยังไม่รองรับข้อมูลราคา'));
assert(M.dailyHtml(M.dailyModel([]),'').includes('ยังไม่มีรายการ'));
const many=M.dailyModel(Array.from({length:15},(_,i)=>({competition:String(i)})),{groupLabel:r=>r.competition});assert.equal(many.tournaments.length,13);assert.equal(many.tournaments.reduce((n,r)=>n+r.value,0),15);
for(const path of ['dist/daily.js','dist/sports-daily.js']){const s=fs.readFileSync(path,'utf8');assert(s.includes('/api/data/monitor-charts.js'));assert(s.includes('shown,{date:'));assert(s.includes('dailyMonitor('))}
console.log('PASS: shared filtered daily charts, confirmed results, unknown coverage, extra sports, escaping and grouped totals');
