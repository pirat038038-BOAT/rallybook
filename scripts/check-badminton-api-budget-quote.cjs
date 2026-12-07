const assert=require('node:assert/strict'),P=require('../dist/badminton-api-budget-policy.json'),{simulate}=require('../dist/badminton-api-budget-quote.js');
const quote={budget:50000,fixed:10000,unit:1000,providerLimit:100,requested:100};
const a=simulate(P,quote);assert.equal(a.cap,40);assert.equal(a.total,50000);assert.equal(a.rankingSlots,5);assert.equal(a.allocations.ranking_retry,5);assert.equal(Object.values(a.allocations).reduce((s,n)=>s+n,0),40);
const b=simulate(P,{...quote,providerLimit:3});assert.equal(b.cap,3);assert.equal(b.rankingSlots,3);assert.equal(b.allocations.player_profile,0);
const c=simulate(P,{...quote,fixed:50001,unit:0});assert.equal(c.cap,0);assert.equal(c.withinBudget,false);
const d=simulate(P,{...quote,unit:0});assert.equal(d.cap,100);assert.equal(d.total,10000);
assert.equal(simulate(P,{...quote,requested:0}).cap,0);
for(const bad of [{unit:null},{providerLimit:-1},{requested:101},{fixed:1.5}])assert.throws(()=>simulate(P,{...quote,...bad}));
console.log('PASS: quote limits, ranking-first allocation, zero marginal cost, unknown/invalid values');
