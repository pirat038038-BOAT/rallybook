'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx={window:{},Intl,Date,Set,URL,URLSearchParams};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('dist/hub-core.js','utf8'),ctx);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),ctx);
const S=ctx.window.RallybookSports,now=Date.parse('2026-12-14T05:00:00Z');
const r={id:'espn-football-123',provider:'ESPN',aId:'1',bId:'2',start:'2026-12-14T15:00:00Z',date:'2026-12-14',status:'scheduled',a:'A',b:'B',prices:[1.8,4.1],priceInfo:{market:'match_winner',period:'match',draw:3.2,drawBookmaker:'Example',sides:[{price:1.8,bookmaker:'Example'},{price:4.1,bookmaker:'Example'}],checkedAt:'2026-12-14T04:30:00Z',source:'https://www.espn.com/soccer/match/_/gameId/123',phase:'current',stage:'prematch',identityVerified:true}};
assert.equal(S.footballVerifiedDaily1x2(r,now).fresh,true);
assert.equal(S.footballVerifiedDaily1x2({...r,priceInfo:{...r.priceInfo,checkedAt:'2026-12-14T02:30:00Z'}},now).fresh,false);
for(const change of [{drawBookmaker:'Different'},{checkedAt:'2026-12-14T06:00:00Z'},{stage:'inplay'},{phase:'opening'},{identityVerified:false},{rowBinding:{id:'other'}},{sameBookmaker:false},{draw:null}]){
 assert.equal(S.footballVerifiedDaily1x2({...r,priceInfo:{...r.priceInfo,...change}},now),null);
}
assert.equal(S.footballVerifiedDaily1x2({...r,sourceConflicts:true},now),null);
assert.equal(S.footballVerifiedDaily1x2({...r,prices:[2,4.1]},now),null);
assert.equal(S.footballVerifiedDaily1x2({...r,status:'completed'},now),null);
const missing=S.dailyMissingColumns([r,{...r,priceInfo:{...r.priceInfo,drawBookmaker:'Other'}}],'football',now);
assert.equal(missing.find(f=>f.name==='1X2 ครบชุดที่ตรวจสอบได้').eligible,2);
assert.equal(missing.find(f=>f.name==='1X2 ครบชุดที่ตรวจสอบได้').missing,1);
assert.equal(missing.find(f=>f.name==='1X2 ครบชุด ตรวจภายใน 1 ชม.').missing,1);
assert.equal(S.dailyMissingColumns([r],'basketball',now).some(f=>f.name.startsWith('1X2')),false);
console.log('PASS: football displayed prices separated from verified complete and recent 1X2 observations');
