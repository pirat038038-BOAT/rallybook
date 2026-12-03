/* RC4 focused Glicko history, same daily rating periods and validated source scope. */
(function(root){
'use strict';
const dayOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
function history(G,rows,q,id){
 if(!q||!['tennis','basketball','volleyball','badminton'].includes(q.sport)||!dayOk(q.from)||!dayOk(q.to)||q.from>q.to||!q.scope||typeof id!=='string'||!id||!Array.isArray(rows)||rows.length>100000)throw Error('Invalid rating scope');
 const scoped=rows.filter(r=>JSON.stringify([r.provider,r.gender,r.discipline])===q.scope&&r.date>=q.from&&r.date<=q.to&&(!q.surface||r.surface===q.surface)).sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id));
 const seen=new Set(),points=[],matches=[],engine=G.create(v=>{if(v.id===id)points.push(v)});
 for(const r of scoped){
  if(!dayOk(r.date)||typeof r.id!=='string'||!r.id||seen.has(r.id)||typeof r.aKey!=='string'||!r.aKey||typeof r.bKey!=='string'||!r.bKey||r.aKey===r.bKey||![1,2].includes(r.winner))throw Error('Invalid/duplicate rating result');
  seen.add(r.id);engine.begin(r.date);
  if(r.aKey===id||r.bKey===id){const a=r.aKey===id,other=a?r.bKey:r.aKey,own=engine.snapshot(id),opp=engine.snapshot(other),p=engine.predict(id,other);
   matches.push({id:r.id,date:r.date,opponent:a?r.b:r.a,opponentId:other,ownRating:own.rating,ownRD:own.rd,ownN:own.n,opponentRating:opp.rating,opponentRD:opp.rd,opponentN:opp.n,p,result:r.winner===(a?1:2)?'W':'L'});
  }
  engine.record(r.aKey,r.bKey,r.winner);
 }
 engine.finish();return {id,points,matches,scope:{...q}};
}
function buckets(matches){const bands=[{label:'<1300',min:-Infinity,max:1300},{label:'1300–1499',min:1300,max:1500},{label:'1500–1699',min:1500,max:1700},{label:'≥1700',min:1700,max:Infinity}].map(v=>({...v,n:0,w:0,l:0})),unknown={label:'Prior N<5',n:0,w:0,l:0};for(const m of matches){const b=m.opponentN<5?unknown:bands.find(v=>m.opponentRating>=v.min&&m.opponentRating<v.max);if(!b)throw Error('Invalid rating');b.n++;b[m.result==='W'?'w':'l']++}return [...bands,unknown].map(v=>({label:v.label,n:v.n,w:v.w,l:v.l,winPct:v.n?v.w/v.n:null}))}
function sheets(r){const m=r.matches,p=r.points,b=buckets(m);return [{name:'Scope',rows:[['Field','Value'],['Source ID',r.id],...Object.entries(r.scope),['Method','Daily Glicko-2, before-day opponent ratings, end-of-active-day history; retrospective archive.']]},{name:'Rating history',rows:[['Date','Rating','RD','Volatility','Matches'],...p.map(v=>[v.date,v.rating,v.rd,v.volatility,v.n])]},{name:'Match history',rows:[['Date','Match ID','Opponent','Opponent ID','Own rating','Own RD','Own prior N','Opponent rating','Opponent RD','Opponent prior N','Model P','W/L'],...m.map(v=>[v.date,v.id,v.opponent,v.opponentId,v.ownRating,v.ownRD,v.ownN,v.opponentRating,v.opponentRD,v.opponentN,v.p,v.result])]},{name:'Opponent bands',rows:[['Band','N','W','L','Win fraction'],...b.map(v=>[v.label,v.n,v.w,v.l,v.winPct??''])]},...['rating','rd'].map((key,i)=>({name:i?'RD chart':'Rating chart',rows:[['Calendar date serial',key],...p.map(v=>[Date.parse(v.date+'T00:00:00Z')/86400000+25569,v[key]])],filter:false,chart:{title:i?'Rating deviation':'Rating history',yTitle:key,series:[{name:key,xCol:0,yCol:1,count:p.length}]}}))]}
const api={history,buckets,sheets};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchRatingHistory=api;
})(typeof globalThis!=='undefined'?globalThis:this);
