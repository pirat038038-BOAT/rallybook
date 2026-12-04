/* Expanding-window tennis Elo walk-forward; reconstructed archive, no production prediction. */
(function(root){
'use strict';
function walk(E,days,q,step=7){
 if(![3,7,14].includes(step)||!E.dateOk(q.from)||!E.dateOk(q.to)||!E.dateOk(q.split)||(Date.parse(q.to)-Date.parse(q.from))/86400000>=31)throw Error('Invalid walk-forward period');
 const {rows,duplicates}=E.prepare(days,q),ks=[16,24,32,48,64],folds=[],predictions=[],baseline=[],neutral=[],start=Date.parse(q.split),end=Date.parse(q.to);
 const date=t=>new Date(t).toISOString().slice(0,10);
 for(let t=start;t<=end;t+=step*86400000){
  const split=date(t),to=date(Math.min(end,t+(step-1)*86400000)),prefix=rows.filter(r=>r.availableDay<=to),scope={...q,split,to};
  // Training metrics depend exclusively on days before fold start.
  const runs=ks.map(k=>({k,...E.replay(prefix,scope,k,'fixed','',true)})),base=runs[2],eligible=base.train.n>=30;
  const chosen=eligible?[...runs].sort((a,b)=>a.train.brier-b.train.brier||Math.abs(a.k-32)-Math.abs(b.k-32)||a.k-b.k)[0]:base;
  const n=chosen.predictions.length;
  if(n!==base.predictions.length||chosen.predictions.some((p,i)=>p.id!==base.predictions[i].id||p.date!==base.predictions[i].date||p.y!==base.predictions[i].y))throw Error('Fold sample mismatch');
  folds.push({trainFrom:q.from,trainTo:date(t-86400000),from:split,to,k:chosen.k,selected:eligible,trainN:chosen.train.n,testN:n,brier:n?chosen.test.brier:null,baselineBrier:n?base.test.brier:null});
  predictions.push(...chosen.predictions);baseline.push(...base.predictions);neutral.push(...base.predictions.map(r=>({...r,p:.5})));
 }
 return {folds,count:rows.length,duplicates,testN:predictions.length,models:predictions.length>=20?[{model:'Walk-forward Elo',rows:predictions},{model:'Fixed K=32',rows:baseline},{model:'Neutral 0.5',rows:neutral}]:[]};
}
const api={walk};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchWalk=api;
})(typeof globalThis!=='undefined'?globalThis:this);
