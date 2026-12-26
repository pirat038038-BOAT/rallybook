const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const c={window:{},Intl,Date,Set,URL,URLSearchParams};
vm.createContext(c);
for(const f of ['hub-core','sports-daily','sports-country-codes']){
 vm.runInContext(fs.readFileSync('dist/'+f+'.js','utf8'),c);
}
const S=c.window.RallybookSports,now=Date.parse('2026-12-26T02:00:00Z');
const original=Object.freeze({date:'2026-12-26',time:'00:00',start:'2026-12-26T00:00:00+07:00',
 a:'USM Alger',b:'MC Alger',country:'Algeria',competition:'Algeria. Ligue 1',provider:'Betapilive',
 id:'betapilive-football-1234',aId:'a1',bId:'b2',status:'scheduled',score:[null,null],
 checkedAt:'2026-12-25T15:00:00Z',source:'https://stats.betapilive.com/football/match/1234',prices:[2,3]});
const final={...original,start:'2026-12-25T17:00:00.000Z',b:'Alger',competition:'Ligue 1',provider:'Scores24',
 id:'scores24-football-345',checkedAt:'2026-12-25T20:00:00Z',status:'completed',winner:1,score:[2,0],prices:[null,null]};
const [a,b]=S.footballBoardView([original,final],now);
assert.equal(a.status,'unconfirmed');
assert.equal(original.status,'scheduled');
assert.equal(b.status,'completed');
assert.equal(a.score[0],null);assert.equal(b.prices[0],null);
assert.equal(a.reviewPeer.provider,'Scores24');assert.equal(b.reviewPeer.provider,'Betapilive');
assert.match(S.footballSourceSummary([a,b]),/พบ 1 คู่/);
assert.match(S.rowCells(a,'football')[5],/รอยืนยันผล.*เลยเวลาเริ่ม.*scores24-football-345/);
assert.equal(S.rowCells(b,'football').length,25);
for(const change of [{start:'2026-12-25T17:01:00Z'},{date:'2026-12-25'},{country:'Egypt'},
 {competition:'League Cup'},{a:'Alger',b:'USM Alger'},{kickoffConfirmed:false},{sourceConflicts:[{}]},
 {gender:'women'},{provider:original.provider},{b:'USM Alger'}]){
 assert(!S.footballBoardView([{...original,gender:'men'},{...final,...change}],now).some(r=>r.reviewPeer));
}
assert(!S.footballBoardView([original,final,{...final,id:'other'}],now).some(r=>r.reviewPeer));
const [live,old,late,postponed,cancelled,future]=S.footballBoardView([
 {...original,status:'live',checkedAt:'2026-12-26T01:00:00Z'},
 {...original,status:'live',checkedAt:'2026-12-26T00:59:59Z',score:['0','1']},
 {...original,status:'live',checkedAt:'2026-12-26T02:00:01Z'},
 {...original,status:'postponed'}, {...original,status:'cancelled'},
 {...original,start:'2026-12-26T02:00:10Z'}],now);
assert.equal(live.status,'live');assert.equal(old.status,'unconfirmed');assert.equal(late.status,'unconfirmed');
assert.match(S.rowCells(old,'football')[6],/0 – 1.*ครั้งล่าสุด/);
assert.equal(postponed.status,'postponed');assert.equal(cancelled.status,'cancelled');assert.equal(future.status,'scheduled');
const rows=[a,b,live,old,late,postponed,cancelled,future],counts=S.metrics(rows,'football');
for(const status of ['scheduled','unconfirmed','live','other','completed']){
 assert.equal(counts[status],S.filter(rows,{sport:'football',status}).length);
}
assert.equal(counts.unconfirmed,3);assert.equal(counts.other,2);
assert.equal(S.metrics(rows,'volleyball').other,5);
const strip=S.dateStrip({dates:{'2026-12-26':{matches:8},'2027-01-02':{matches:46},'2027-01-03':{matches:17}}},original.date,'football');
assert.match(strip,/2027-01-02/);assert.doesNotMatch(strip,/2027-01-03/);
console.log('PASS: football peer review, no field transfers, Bangkok week rollover, stale states and filters');
const receipt={state:'recovered',updated:2,added:1,retained:5,observedAt:original.checkedAt};
const doc={matches:rows,attemptedAt:original.checkedAt,hourlyRecovery:receipt};
assert.match(S.footballUpdateText(doc),/อัปเดต 2 · เพิ่ม 1 · คงข้อมูลเดิม 5/);
assert.doesNotMatch(S.footballUpdateText({...doc,matches:[a]}),/อัปเดต/);
assert.doesNotMatch(S.footballUpdateText({...doc,attemptedAt:final.checkedAt}),/อัปเดต/);
