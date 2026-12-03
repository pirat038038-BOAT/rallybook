(function(root){'use strict';
const horizons=[['วันนี้',1],['7 วัน',7],['14 วัน',14],['30 วัน',30],['90 วัน',90],['180 วัน',180],['1 ปี',365],['2 ปี',730],['3 ปี',1095],['5 ปี',1825],['10 ปี',3650],['20 ปี',7300]];
function dateOffset(start,days){if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!Number.isInteger(days)||days<0)return null;const d=new Date(start+'T12:00:00Z');if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==start)return null;d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)}
function metrics(target,actual){if(!Number.isFinite(target)||target<=0||!Number.isFinite(actual)||actual<0)return null;return {percent:Math.round(actual/target*10000)/100,remaining:Math.max(0,target-actual),variance:actual-target}}
function timeline(start,end,today,target,actual){
if(![start,end,today].every(x=>dateOffset(x,0)===x)||end<start||!metrics(target,actual))return null;
const day=x=>Date.parse(x+'T00:00:00Z')/86400000;
const duration=day(end)-day(start)+1;
const elapsed=Math.max(0,Math.min(duration,day(today)-day(start)+1));
const expected=target*elapsed/duration;
return {duration,elapsed,expected,variance:actual-expected,plannedPercent:elapsed/duration*100};
}
function milestones(items){if(!Array.isArray(items)||items.some(x=>!Number.isFinite(x.weight)||x.weight<=0||typeof x.done!=='boolean'))return null;const total=items.reduce((a,x)=>a+x.weight,0);return {total,completed:items.filter(x=>x.done).length,percent:total?items.reduce((a,x)=>a+(x.done?x.weight:0),0)/total*100:0};}
const api={horizons,dateOffset,metrics,timeline,milestones};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionPlan=api;
})(globalThis);
