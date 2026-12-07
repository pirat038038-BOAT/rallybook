/* Pure quote simulation; no network, subscription or credential handling. */
(function(root){
'use strict';
function simulate(policy,quote){
 const int=v=>Number.isSafeInteger(v)&&v>=0;
 const {budget,fixed,unit,providerLimit,requested}=quote;
 if(![budget,fixed,unit,providerLimit,requested].every(int)||!int(policy.monthlyRequests)||requested>policy.monthlyRequests)throw Error('invalid quote');
 const affordable=fixed>budget?0:unit===0?policy.monthlyRequests:Math.floor((budget-fixed)/unit);
 const cap=Math.min(policy.monthlyRequests,providerLimit,affordable,requested);
 let left=cap;const allocations={};
 for(const k of policy.priority){const n=policy.allocations[k];if(!int(n))throw Error('invalid allocation');const selected=Math.min(left,n);allocations[k]=selected;left-=selected}
 const total=fixed+unit*cap;
 if(!Number.isSafeInteger(total))throw Error('overflow');
 return {cap,total,withinBudget:total<=budget,allocations,rankingSlots:allocations.ranking||0,rankingTarget:policy.allocations.ranking,unusedCapacity:left};
}
function scenarios(policy,quote){
 const targets=[['ranking_only',policy.allocations.ranking],['ranking_retry',policy.allocations.ranking+policy.allocations.ranking_retry],['profile_core',policy.allocations.ranking+policy.allocations.ranking_retry+policy.allocations.player_profile+policy.allocations.pair_profile],['ultra_saver',policy.monthlyRequests]];
 return targets.map(([name,requested])=>{
  const plan=simulate(policy,{...quote,requested});
  const full=quote.fixed+requested*quote.unit;
  if(!Number.isSafeInteger(full)||!Number.isSafeInteger(full*12))throw Error('overflow');
  return {name,requested,affordable:plan.cap,monthlySatang:full,annualSatang:full*12,feasible:plan.withinBudget&&plan.cap===requested,rankingSlots:plan.rankingSlots};
 });
}
function compareActual(plan,actual){
 const valid=v=>Number.isSafeInteger(v)&&v>=0;
 if(!valid(plan.requests)||!valid(plan.cost)||!valid(plan.budget))throw Error('invalid plan');
 if(!actual||!valid(actual.requests)||!valid(actual.cost))return null;
 return {requestVariance:actual.requests-plan.requests,costVariance:actual.cost-plan.cost,budgetRemaining:plan.budget-actual.cost,withinBudget:actual.cost<=plan.budget,requestUtilizationPct:plan.requests?100*actual.requests/plan.requests:null};
}
const api={simulate,scenarios,compareActual};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.RallybookBudgetQuote=api;
})(typeof window!=='undefined'?window:globalThis);
