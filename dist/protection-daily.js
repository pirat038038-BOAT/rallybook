(function(root){'use strict';
const choices=['yes','no','unknown'];
function evaluate(row){
 if(!row||!Number.isInteger(row.urge)||row.urge<0||row.urge>10||![row.free,row.money,row.triggers,row.activity,row.review,row.control].every(x=>choices.includes(x))||!Number.isFinite(row.saved)||row.saved<0||row.saved>1e8)return null;
 const status=row.urge>=8||row.money!=='yes'||row.control!=='yes'?'stop':row.urge>=4||[row.free,row.triggers,row.activity,row.review].some(x=>x!=='yes')?'pause':'review';
 return {status,progress:100*[row.free,row.money,row.triggers,row.activity,row.review,row.control].filter(x=>x==='yes').length/6};
}
function summary(rows){return {days:rows.length,free:rows.filter(r=>r.free==='yes').length,saved:rows.reduce((s,r)=>s+r.saved,0),stop:rows.filter(r=>evaluate(r).status==='stop').length,average:rows.length?rows.reduce((s,r)=>s+r.urge,0)/rows.length:null,progress:rows.length?rows.reduce((s,r)=>s+evaluate(r).progress,0)/rows.length:null};}
function range(date,period){const d=new Date(date+'T12:00:00Z');if(!Number.isFinite(+d)||d.toISOString().slice(0,10)!==date)return null;const a=new Date(d),b=new Date(d);if(period==='week'){a.setUTCDate(a.getUTCDate()-(a.getUTCDay()+6)%7);b.setTime(+a);b.setUTCDate(b.getUTCDate()+6);}else if(period==='month'){a.setUTCDate(1);b.setUTCMonth(b.getUTCMonth()+1,0);}else if(period==='year'){a.setUTCMonth(0,1);b.setUTCMonth(11,31);}else if(period!=='day')return null;return [a,b].map(x=>x.toISOString().slice(0,10));}
const api={evaluate,summary,range};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionDaily=api;
})(globalThis);
