(function(root){'use strict';
function summarize(rows){const counts={stop:0,pause:0,review:0};for(const r of rows)if(Object.hasOwn(counts,r.status))counts[r.status]++;return {total:rows.length,...counts,average:rows.length?rows.reduce((s,r)=>s+r.urge,0)/rows.length:null};}
function pareto(rows){const counts=new Map();for(const r of rows)counts.set(r.name,(counts.get(r.name)||0)+1);let sum=0;return [...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([name,count])=>({name,count,cumulative:100*(sum+=count)/rows.length}));}
function dailySeries(rows){const unique=new Map();for(const r of rows)if(r&&typeof r.date==='string'&&Number.isFinite(r.saved)&&r.saved>=0&&Number.isFinite(r.progress)&&r.progress>=0&&r.progress<=100&&['yes','no','unknown'].includes(r.free))unique.set(r.date,r);let saved=0,free=0;return [...unique.values()].sort((a,b)=>a.date.localeCompare(b.date)).map(r=>({date:r.date,saved:r.saved,cumulativeSaved:Math.round((saved+=r.saved)*100)/100,progress:r.progress,freeDays:free+=r.free==='yes'?1:0}));}
const api={summarize,pareto,dailySeries};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionAnalytics=api;
})(globalThis);
