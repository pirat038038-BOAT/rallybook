// Aggregations over ResearchDeep.orient() results. Never reorient a selected team.
(function(root){
'use strict';
const commonJS=typeof module!=='undefined'&&module.exports;
const C=commonJS?require('./research-deep-core.js'):root.ResearchDeep;
const venues={home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุ'};
const formats={men:'ชาย',women:'หญิง',mixed:'ผสม',singles:'เดี่ยว',doubles:'คู่',teams:'ทีม'};
const collator=new Intl.Collator('th',{numeric:true});
const validPair=p=>p?.length===2&&Number.isFinite(p[0])&&Number.isFinite(p[1]);

function summarize(matches,sport,period='ft',threshold=null,mode='total',unit=null){
 const result={n:0,w:0,d:0,l:0,a:null,b:null,avg:null,min:null,max:null,over:0,equal:0,under:0};
 if(!C.sports.includes(sport)||!['total','for','against'].includes(mode))return result;
 // Use the same supported periods as the selector (including extra innings / overtime).
 if(period!=='ft'){
  const rows=matches.filter(x=>Array.isArray(x?.r?.periods)).map(x=>x.r);
  if(!C.periods(sport,rows).some(([id])=>id===period))return result;
 }
 const compare=Number.isFinite(threshold)&&threshold>=0&&threshold<=100000;
 let a=0,b=0;
 for(const x of matches){
  if(!x?.r||((period!=='ft'||unit)&&!Array.isArray(x.r.periods)))continue;
  const basic=C.value(x,sport,period);
  if(!validPair(basic))continue;
  const scores=unit?C.value(x,sport,period,unit):basic;
  if(!validPair(scores))continue;
  // The winner in sets can have fewer games or points. Keep one common sample.
  if(basic[0]>basic[1])result.w++;
  else if(basic[0]<basic[1])result.l++;
  else result.d++;
  result.n++;
  a+=scores[0];b+=scores[1];
  const v=mode==='for'?scores[0]:mode==='against'?scores[1]:scores[0]+scores[1];
  if(result.min===null||v<result.min)result.min=v;
  if(result.max===null||v>result.max)result.max=v;
  if(compare){
   if(v>threshold)result.over++;
   else if(v<threshold)result.under++;
   else result.equal++;
  }
 }
 if(result.n){
  result.a=a/result.n;result.b=b/result.n;
  result.avg=(mode==='for'?a:mode==='against'?b:a+b)/result.n;
 }
 return result;
}

const field=v=>v==null||v==='unknown'?'':String(v).trim();
const competition=r=>[r.country,r.league,formats[r.gender],formats[r.discipline]].filter(Boolean).join(' · ')||'ไม่ระบุ';
function group(matches,dimension='all'){
 const groups=new Map();
 for(const x of matches){
  if(!x?.r)continue;
  const r=x.r;
  let key;
  switch(dimension){
   case 'all':key='all';break;
   case 'league':key=r.group||'';break;
   case 'round':key=JSON.stringify([r.group||'',field(r.round)]);break;
   case 'season':key=field(r.season);break;
   case 'year':case 'month':key=(r.date||'').slice(0,dimension==='year'?4:7);break;
   case 'venue':key=Object.hasOwn(venues,x.side)?x.side:'unknown';break;
   default:return [];
  }
  if(!groups.has(key)){
   let label=key||'ไม่ระบุ';
   if(dimension==='all')label='ทั้งหมด';
   if(dimension==='venue')label=venues[key];
   if(dimension==='league')label=competition(r);
   if(dimension==='round')label=competition(r)+' · '+(field(r.round)||'ไม่ระบุ');
   groups.set(key,{key,label,matches:[]});
  }
  groups.get(key).matches.push(x);
 }
 const dates=['season','year','month'].includes(dimension);
 return [...groups.values()].sort((a,b)=>dates?collator.compare(b.key,a.key):
  b.matches.length-a.matches.length||collator.compare(a.label,b.label));
}
const api={summarize,group};
if(commonJS)module.exports=api;
else root.ResearchBreakdown=api;
})(globalThis);
