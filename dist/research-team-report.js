// One row per match. Grading a market must never change the on-field
// result, including when a team wins on sets but scores fewer points.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const C=node?require('./research-deep-core.js'):root.ResearchDeep;
const Odds=node?require('./research-team-odds.js'):root.ResearchTeamOdds;
const history=[5,10,15,20,25,0];
const count=(rows,n)=>n?rows.slice(0,n):rows;
const venues=['','home','away','neutral','unknown'];
const grades=['W','HW','P','HL','L'];
const sides=(rows,v)=>v?rows.filter(e=>e.x.side===v):rows;
function summary(list){
 const n=list.length;
 let made=0,allowed=0,min=Infinity,max=-Infinity,minFor=Infinity,maxFor=-Infinity,priced=0,sum=0;
 const tally={w:0,d:0,l:0,over:0,equal:0,under:0,W:0,HW:0,P:0,HL:0,L:0};
 for(const e of list){
  const {scores:[a,b],points,outcome,band,quote}=e;
  made+=a;allowed+=b;
  minFor=Math.min(minFor,a);maxFor=Math.max(maxFor,a);
  min=Math.min(min,points);max=Math.max(max,points);
  tally[outcome]++;tally[band]++;
  if(quote){
   priced++;sum+=quote.price;
   if(grades.includes(quote.grade))tally[quote.grade]++;
  }
 }
 const graded=grades.reduce((a,g)=>a+tally[g],0);
 return {...tally,n,priced,graded,made,allowed,meanPrice:priced?sum/priced:null,
   min:n?min:null,max:n?max:null,minFor:n?minFor:null,maxFor:n?maxFor:null,
   forAvg:n?made/n:null,againstAvg:n?allowed/n:null,totalAvg:n?(made+allowed)/n:null};
}
function bucket(key,list){return {key,list,stats:summary(list)}}
function study(rows,team,sport,o){
 if(!team||!C.sports.includes(sport)||!venues.includes(o.venue)||!Number.isFinite(o.threshold)||o.threshold<0)
  throw Error('Invalid team study');
 const all=[],period=o.period||'ft',filter=o.priced===true;
 let missing=0;
 // The archive is sorted by date descending, then start time and id.
 for(const r of rows){
  const x=C.orient(r,team);
  if(!x)continue;
  const result=C.value(x,sport,period),scores=o.unit?C.value(x,sport,period,o.unit):result;
  if(!scores||!result){missing++;continue}
  const [a,b]=scores,points=o.metric==='for'?a:o.metric==='against'?b:a+b;
  const outcome=result[0]===result[1]?'d':result[0]>result[1]?'w':'l';
  const band=points>o.threshold?'over':points<o.threshold?'under':'equal';
  const quote=o.odds?Odds.select(x,sport,{...o.odds,period}):null;
  all.push({x,result,scores,points,outcome,band,quote,price:quote?.price??null});
 }
 const accepted=filter?all.filter(r=>r.quote):all;
 const n=Number(o.last)||0;
 const venueGroups=venues.map(v=>bucket(v,count(sides(accepted,v),n)));
 const active=venueGroups.find(g=>g.key===o.venue);
 const available=sides(all,o.venue);
 const matched=available.filter(e=>e.quote).length;
 const within=sides(accepted,o.venue);
 const trends=history.map(limit=>bucket(limit,count(within,limit)));
 return {venueGroups,active,trends,available:available.length,matched,missing,
  priced:active.list.filter(e=>e.quote),total:within.length};
}
function groups(list,by='price',step='standard'){
 const rows=list.filter(e=>e.quote);
 if(by==='price'&&step!=='exact'){
  // Keep the two end intervals open. Only populated buckets are displayed.
  const size=Number(step);
  const edges=[.1,.25,.5,1].includes(size)
   ?[...new Set(rows.flatMap(e=>{
     const start=Math.floor(e.price/size+1e-8);
     return [+(start*size).toFixed(2),+((start+1)*size).toFixed(2)];
    }))].sort((a,b)=>a-b)
   :[1.5,1.75,2,2.25,2.5,3,4,5];
  return Odds.bands(rows,edges).filter(b=>b.entries.length).map(b=>({...bucket(JSON.stringify([b.lo,b.hi]),b.entries),lo:b.lo,hi:b.hi}));
 }
 const map=new Map();
 for(const e of rows){
  const key=by==='line'?e.quote.q.line:by==='role'?e.quote.role:by==='venue'?e.x.side:
   by==='season'?e.x.r.season:by==='league'?e.x.r.group:e.price;
  if(!map.has(key))map.set(key,[]);
  map.get(key).push(e);
 }
 return [...map].map(([key,list])=>bucket(key,list)).sort((a,b)=>
  typeof a.key==='number'&&typeof b.key==='number'?a.key-b.key:b.list.length-a.list.length);
}
const api={study,summary,groups,grades};
if(node)module.exports=api;
else root.ResearchTeamReport=api;
})(globalThis);
