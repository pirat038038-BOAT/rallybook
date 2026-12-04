/* V8.4.60–63 research diagnostics; descriptive snapshots, heldout prequential calibration. */
(function(root){
'use strict';
const dimensions=['date','competition','provider','country'];
const price=v=>typeof v==='number'&&Number.isFinite(v)&&v>1;
const text=v=>typeof v==='string'&&v.trim()?v.trim():'(unknown)';
function oddsSummary(rows,dimension){
 if(!dimensions.includes(dimension)||!Array.isArray(rows))throw Error('Invalid odds scope');
 const groups=new Map();
 for(const r of rows){
  const key=dimension==='competition'?JSON.stringify([text(r.country),text(r.competition),text(r.gender),text(r.discipline)]):text(r[dimension]);
  const label=dimension==='competition'?JSON.parse(key).join(' / '):key;
  const g=groups.get(key)||{key,label,n:0,complete:0,partial:0,missing:0,unknown:0,sumA:0,sumB:0,minA:null,maxA:null,minB:null,maxB:null};
  g.n++;const p=r.prices;
  if(r.conflict||r.priceState==='unknown'||!Array.isArray(p)||p.length!==2){g.unknown++}
  else if(price(p[0])&&price(p[1])&&r.priceState==='complete'){g.complete++;g.sumA+=p[0];g.sumB+=p[1];g.minA=g.minA===null?p[0]:Math.min(g.minA,p[0]);g.maxA=g.maxA===null?p[0]:Math.max(g.maxA,p[0]);g.minB=g.minB===null?p[1]:Math.min(g.minB,p[1]);g.maxB=g.maxB===null?p[1]:Math.max(g.maxB,p[1])}
  else if((price(p[0])!==price(p[1]))&&r.priceState==='partial')g.partial++;
  else if(!price(p[0])&&!price(p[1])&&r.priceState==='missing')g.missing++;
  else g.unknown++;
  groups.set(key,g);
 }
 return [...groups.values()].map(g=>({...g,coverage:g.unknown?null:100*g.complete/g.n,meanA:g.complete?g.sumA/g.complete:null,meanB:g.complete?g.sumB/g.complete:null})).sort((a,b)=>dimension==='date'?a.key.localeCompare(b.key):b.n-a.n||a.key.localeCompare(b.key));
}
function valid(r){return r&&typeof r.id==='string'&&r.id&&typeof r.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.date)&&Number.isFinite(Date.parse(r.date+'T00:00:00Z'))&&new Date(r.date+'T00:00:00Z').toISOString().slice(0,10)===r.date&&typeof r.p==='number'&&Number.isFinite(r.p)&&r.p>=0&&r.p<=1&&[0,1].includes(r.y)}
function metric(rows){
 const n=rows.length;if(!n)return {n:0,brier:null,logloss:null,accuracy:null,mean:null,observed:null};
 let sq=0,ll=0,c=0,p=0,y=0;for(const r of rows){sq+=(r.p-r.y)**2;ll-=Math.log(Math.max(1e-15,r.y?r.p:1-r.p));c+=r.p===.5?.5:Number((r.p>.5)===(r.y===1));p+=r.p;y+=r.y}
 return {n,brier:sq/n,logloss:ll/n,accuracy:c/n,mean:p/n,observed:y/n};
}
function diagnostics(models,split,to){
 if(!Array.isArray(models)||!models.length)return [];
 const canonical=new Map(),names=new Set();
 return models.map((m,i)=>{
  if(!m||typeof m.model!=='string'||names.has(m.model)||!Array.isArray(m.rows))throw Error('Invalid model');
  names.add(m.model);const seen=new Set();
  for(const r of m.rows){if(!valid(r)||r.date<split||r.date>to||seen.has(r.id))throw Error('Invalid or duplicate heldout row');seen.add(r.id);if(i===0)canonical.set(r.id,[r.date,r.y]);else{const c=canonical.get(r.id);if(!c||c[0]!==r.date||c[1]!==r.y)throw Error('Model samples differ')}}
  if(i&&seen.size!==canonical.size)throw Error('Model sample size differs');
  const bins=Array.from({length:10},()=>[]),weeks=new Map();
  for(const r of m.rows){bins[Math.min(9,Math.floor(r.p*10))].push(r);const t=Date.parse(r.date+'T00:00:00Z'),d=new Date(t),week=new Date(t-((d.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10);if(!weeks.has(week))weeks.set(week,[]);weeks.get(week).push(r)}
  const reliability=bins.map((rs,j)=>({bin:j,lower:j/10,upper:(j+1)/10,...metric(rs),sparse:rs.length<5}));
  const overall=metric(m.rows),ece=overall.n?reliability.reduce((s,r)=>s+(r.n?r.n*Math.abs(r.mean-r.observed):0),0)/overall.n:null;
  return {model:m.model,overall,ece,reliability,weeks:[...weeks].sort(([a],[b])=>a.localeCompare(b)).map(([week,rs])=>({week,...metric(rs),sparse:rs.length<5}))};
 });
}
function csv(fields,rows){
 const cell=v=>{let s=v==null?'':String(v);if(typeof v==='string'&&/^[\s\uFEFF]*[=+\-@]|^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 return '\uFEFF'+fields.join(',')+'\r\n'+rows.map(r=>fields.map(k=>cell(r[k])).join(',')).join('\r\n')+'\r\n';
}
const api={oddsSummary,diagnostics,csv};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchDiagnostics=api;
})(typeof globalThis!=='undefined'?globalThis:this);
