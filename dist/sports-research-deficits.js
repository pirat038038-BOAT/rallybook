/* RC16: bounded source-identity history deficit audit. Never schedules provider calls. */
(function(root){
'use strict';
const n=x=>Number.isSafeInteger(x)&&x>=0,validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
function collect(report){
 const summary=[],rows=[];
 for(const s of report.sports)for(const v of s.breakdown?.scopes||[]){
  const a=v.deficitAudit,e=v.eligibility;if(!a)continue;
  if(!e||![a.unique,a.affectedSides,a.slots,a.shown].every(n)||a.shown!==Math.min(30,a.unique)||!Array.isArray(a.rows)||a.rows.length!==a.shown||a.affectedSides!==e.aOnlyMissing+e.bOnlyMissing+2*e.bothMissing||a.slots!==e.priorSlotsMissing||a.unique>a.affectedSides)throw Error('Invalid deficit summary');
  const base={sport:s.sport,...v.scope},seen=new Set();let sides=0,slots=0;
  for(const [i,r] of a.rows.entries()){
   if(typeof r.id!=='string'||!r.id||seen.has(r.id)||typeof r.name!=='string'||r.name.length>160||![r.affected,r.maxMissing,r.slots,r.minPrior].every(n)||r.affected<1||r.maxMissing<1||r.maxMissing>5||r.minPrior!==5-r.maxMissing||r.slots<r.maxMissing||r.slots<r.affected||r.slots>5*r.affected||!validDate(r.first)||!validDate(r.last)||r.first>r.last||r.first<report.window.split||r.last>report.window.to)throw Error('Invalid deficit row');
   seen.add(r.id);sides+=r.affected;slots+=r.slots;rows.push({...base,rank:i+1,...r});
  }
  if(sides>a.affectedSides||slots>a.slots||a.unique===a.shown&&(sides!==a.affectedSides||slots!==a.slots))throw Error('Invalid deficit totals');
  summary.push({...base,unique:a.unique,shown:a.shown,affectedSides:a.affectedSides,slots:a.slots,testCandidates:v.testCandidates,testN:v.testN,shownAffectedSides:sides,shownSlots:slots});
 }
 return {summary,rows};
}
function select(rows,q){const text=String(q.search||'').trim().toLowerCase();return rows.filter(r=>(!q.sport||r.sport===q.sport)&&(!q.scope||JSON.stringify([r.provider,r.gender,r.discipline])===q.scope)&&(!text||[r.id,r.name].some(v=>String(v).toLowerCase().includes(text))))}
const api={collect,select};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchDeficits=api;
})(typeof globalThis!=='undefined'?globalThis:this);
