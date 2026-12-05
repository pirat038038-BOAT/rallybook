'use strict';
const assert=require('node:assert/strict');
const m=require('./update-public-crypto-prices.cjs'),view=require('./report-public-crypto-monitor.cjs');
const now='2026-12-03T12:00:00Z',clock=()=>now,empty={version:1,source:'CoinGecko',prices:[]},ts=Date.parse(now)/1000;
async function run(){
const s=m.newStatus();assert.equal(m.quotaLimit(),800);assert.throws(()=>m.quotaLimit('0'));assert.equal(m.budgetState(s,now,2).remaining,2);
m.charge(s,now);assert.equal(m.budgetState(s,now,2).used,1);assert.equal(m.budgetState(s,'2027-01-01T00:00:00Z',2).used,0);
assert.equal(m.retryAfter('120',now),'2026-12-03T12:02:00Z');assert.equal(m.retryAfter('bad',now),'2026-12-03T13:00:00Z');assert.equal(m.retryAfter('172800',now),'2026-12-05T12:00:00Z');
const b=m.merge(empty,m.normalize({bitcoin:{usd:100,last_updated_at:ts-3601},ethereum:{thb:10,last_updated_at:ts-3600},solana:{eur:20,last_updated_at:ts}},now),now),f=m.freshness(b,now);assert.equal(f.fresh,2);assert.equal(f.stale,1);assert.equal(f.missing,27);assert.equal(f.expected,30);
const fake=async (responses,limit=5,key='synthetic')=>{const state=m.newStatus(),saved=[],writes=[];let calls=0;const result=await m.collect({s:state,prior:empty,limit,apiKey:key,clock,save:x=>saved.push(JSON.parse(JSON.stringify(x))),write:x=>writes.push(x),fetcher:async()=>{const r=responses[calls++];if(r instanceof Error)throw r;return r},wait:async()=>{}});return {state,saved,writes,calls,result}};
const response=(status,payload={},retry=null)=>({status,ok:status>=200&&status<300,headers:{get:()=>retry},json:async()=>payload});
let a=await fake([response(503),response(200,{bitcoin:{usd:100,last_updated_at:ts}})]);assert.equal(a.calls,2);assert.equal(a.result.result,'partial');assert.equal(a.state.monthly['2026-12'],2);assert.equal(a.saved[0].monthly['2026-12'],1);assert.equal(a.writes.length,1);assert.equal(a.state.lastSuccess,now);
a=await fake([response(503)],1);assert.equal(a.calls,1);assert.equal(a.result.result,'budget');assert.equal(a.writes.length,0);
a=await fake([response(429,{},'180')]);assert.equal(a.calls,1);assert.equal(a.state.cooldownUntil,'2026-12-03T12:03:00Z');assert.equal(m.canRequest(a.state,now,5),'cooldown');assert.equal(m.canRequest(a.state,'2026-12-03T12:03:00Z',5),null);
a=await fake([response(401)]);assert.equal(a.result.result,'http_other');assert.equal(a.calls,1);
a=await fake([new Error('synthetic'),new Error('synthetic')]);assert.equal(a.result.result,'network');assert.equal(a.calls,2);
a=await fake([response(200,{})]);assert.equal(a.result.result,'invalid_payload');assert.equal(a.writes.length,0);
a=await fake([],5,'');assert.equal(a.result.result,'missing_key');assert.equal(a.calls,0);
for(let i=0;i<205;i++)m.record(s,now,'budget',0);assert.equal(s.history.length,200);assert.equal(m.validateStatus(s),s);assert.throws(()=>m.validateStatus({...s,monthly:{'2026-12':-1}}));
const r=view.report(s,b,now,800),h=view.html(r);assert.equal(r.fresh,2);assert.equal(r.nextHourlyEstimate,'2026-12-03T13:00:00Z');assert.ok(h.includes('27'));assert.ok(h.includes('ไม่ใช่เครดิตคงเหลือ'));assert.ok(!h.includes('synthetic'));assert.ok(h.includes("default-src 'none'"));
console.log('Public crypto monitor synthetic tests passed');
}
run().catch(e=>{console.error(e);process.exitCode=1});
