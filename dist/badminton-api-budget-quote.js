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
const api={simulate};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.RallybookBudgetQuote=api;
})(typeof window!=='undefined'?window:globalThis);
