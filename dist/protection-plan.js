(function(root){'use strict';
const horizons=[['วันนี้',1],['7 วัน',7],['14 วัน',14],['30 วัน',30],['90 วัน',90],['180 วัน',180],['1 ปี',365],['2 ปี',730],['3 ปี',1095],['5 ปี',1825],['10 ปี',3650],['20 ปี',7300]];
function dateOffset(start,days){if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!Number.isInteger(days)||days<0)return null;const d=new Date(start+'T12:00:00Z');if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==start)return null;d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)}
function metrics(target,actual){if(!Number.isFinite(target)||target<=0||!Number.isFinite(actual)||actual<0)return null;return {percent:Math.round(actual/target*10000)/100,remaining:Math.max(0,target-actual),variance:actual-target}}
const api={horizons,dateOffset,metrics};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionPlan=api;
})(globalThis);
