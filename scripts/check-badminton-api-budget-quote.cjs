const assert=require('node:assert/strict'),P=require('../dist/badminton-api-budget-policy.json'),{simulate,scenarios,compareActual}=require('../dist/badminton-api-budget-quote.js');
const quote={budget:50000,fixed:10000,unit:1000,providerLimit:100,requested:100};
const a=simulate(P,quote);assert.equal(a.cap,40);assert.equal(a.total,50000);assert.equal(a.rankingSlots,5);assert.equal(a.allocations.ranking_retry,5);assert.equal(Object.values(a.allocations).reduce((s,n)=>s+n,0),40);
const b=simulate(P,{...quote,providerLimit:3});assert.equal(b.cap,3);assert.equal(b.rankingSlots,3);assert.equal(b.allocations.player_profile,0);
const c=simulate(P,{...quote,fixed:50001,unit:0});assert.equal(c.cap,0);assert.equal(c.withinBudget,false);
const d=simulate(P,{...quote,unit:0});assert.equal(d.cap,100);assert.equal(d.total,10000);
assert.equal(simulate(P,{...quote,requested:0}).cap,0);
for(const bad of [{unit:null},{providerLimit:-1},{requested:101},{fixed:1.5}])assert.throws(()=>simulate(P,{...quote,...bad}));
console.log('PASS: quote limits, ranking-first allocation, zero marginal cost, unknown/invalid values');

const options=scenarios(P,quote);assert.deepEqual(options.map(x=>x.requested),[5,10,40,100]);assert.deepEqual(options.map(x=>x.feasible),[true,true,true,false]);assert.equal(options[0].monthlySatang,15000);assert.equal(options[0].annualSatang,180000);assert.equal(options[3].affordable,40);assert.equal(scenarios(P,{...quote,providerLimit:3})[0].feasible,false);assert.equal(scenarios(P,{...quote,unit:0})[0].monthlySatang,10000);assert.equal(compareActual({requests:5,cost:15000,budget:50000},{requests:null,cost:0}),null);assert.deepEqual(compareActual({requests:5,cost:15000,budget:50000},{requests:0,cost:10000}),{requestVariance:-5,costVariance:-5000,budgetRemaining:40000,withinBudget:true,requestUtilizationPct:0});assert.equal(compareActual({requests:0,cost:10000,budget:50000},{requests:1,cost:60000}).requestUtilizationPct,null);assert.equal(compareActual({requests:5,cost:15000,budget:50000},{requests:5,cost:60000}).withinBudget,false);console.log('PASS: quote scenarios, annual projection, unknown actuals and plan variance');
