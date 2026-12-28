// Common opponents use exact identities within one provider and discipline.
// No result, price or name is used to decide which of two fixtures is later.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const P=node?require('./research-player-core'):root.ResearchPlayer;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const mean=xs=>xs.length?xs.reduce((a,x)=>a+x,0)/xs.length:null;
function summarize(list){
 const s=P.stats(list);
 return {n:s.n,w:s.w,d:s.d,l:s.l,points:s.points,avg:s.avg,conceded:s.conceded,total:s.total,
  prices:s.prices,win:s.n?100*s.w/s.n:null,draw:s.n?100*s.d/s.n:null,loss:s.n?100*s.l/s.n:null};
}
function gap(a,b){return Math.abs(Date.parse(a.r.date)-Date.parse(b.r.date))/86400000}
function last(items){
 const date=items.reduce((d,e)=>d>e.r.date?d:e.r.date,'');
 const top=items.filter(e=>e.r.date===date);
 if(top.length===1)return top[0];
 // A calendar date cannot resolve repeat matches on its own.
 const times=top.map(e=>typeof e.r.start==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(e.r.start)?Date.parse(e.r.start):NaN);
 if(!times.every(Number.isFinite))return null;
 const max=Math.max(...times);
 return times.indexOf(max)===times.lastIndexOf(max)?top[times.indexOf(max)]:null;
}
function groups(items){
 const map=new Map();
 for(const e of items){
  if(!e.otherId||!e.r.provider||!C.validDay(e.r.date))continue;
  const id=JSON.stringify([e.r.provider,e.r.discipline||'unknown',e.otherId]);
  if(!map.has(id))map.set(id,[]);
  map.get(id).push(e);
 }
 return map;
}
function equal(groups,i){
 const scores=groups.map(g=>g.stats[i]);
 const field=k=>mean(scores.map(s=>s[k]).filter(Number.isFinite));
 return {win:field('win'),draw:field('draw'),loss:field('loss'),avg:field('avg'),conceded:field('conceded'),total:field('total'),
  n:scores.length,scored:scores.filter(s=>s.points).length};
}
function compare(A,B,opts={}){
 const balanced=opts.weight==='equal';
 const limit=balanced?0:Number(opts.days||0);
 if(!Number.isSafeInteger(limit)||limit<0)throw Error('ระยะห่างไม่ถูกต้อง');
 const maps=[groups(A),groups(B)],paired=[],excluded=[];
 const duels=opts.peer?[A.filter(e=>e.otherId===opts.peer),B.filter(e=>e.otherId===opts.actor)]:[[],[]];
 const full=[summarize(A),summarize(B)];
 const out={full,paired,excluded,balanced,limit,duels,overlap:0,tooFar:0,ambiguous:0};
 for(const [key,a]of maps[0]){
  const b=maps[1].get(key);
  if(!b)continue;
  const first=a[0];
  if(opts.peer&&(first.otherId===opts.peer||first.otherId===opts.actor))continue;
  out.overlap++;
  const group={key,id:first.otherId,name:first.other,discipline:first.r.discipline||'unknown'};
  let items=[a,b],days=null;
  if(!balanced){
   const x=last(a),y=last(b);
   if(!x||!y){out.ambiguous++;excluded.push({...group,reason:'เวลาไม่พอระบุนัดล่าสุด'});continue}
   days=gap(x,y);
   if(limit&&days>limit){out.tooFar++;excluded.push({...group,days,reason:'นัดล่าสุดห่างเกินเกณฑ์'});continue}
   items=[[x],[y]];
  }
  paired.push({...group,days,items,stats:items.map(summarize)});
 }
 out.raw=[0,1].map(i=>summarize(paired.flatMap(g=>g.items[i])));
 out.equal=[0,1].map(i=>equal(paired,i));
 out.shared=balanced?out.equal:out.raw;
 return out;
}
function opener(sport){
 if(['football','futsal','handball','rugby','basketball','americanfootball'].includes(sport))return ['h1','ครึ่งแรก'];
 if(sport==='baseball')return ['f5','5 อินนิงแรก'];
 if(C.sets(sport))return ['p1',['badminton','tabletennis'].includes(sport)?'เกมแรก':'เซตแรก'];
 if(sport==='snooker')return ['p1','เฟรมแรก'];
 if(sport==='hockey')return ['p1','พีเรียดแรก'];
 return null;
}
function dates(items){
 const days=[...new Set(items.map(e=>e.r.date))].sort();
 if(days.length<2)return null;
 const mid=Math.floor(days.length/2);
 return [days[0],days[mid-1],days[mid],days.at(-1)];
}
function split(items,{mode,sport,actor,left,right,bounds,last:count},peer=[]){
 const sets=[[],[]];
 let ignored=0;
 if(mode==='dates'){
  if(!Array.isArray(bounds)||bounds.length!==4||!bounds.every(C.validDay)||bounds[0]>bounds[1]||bounds[2]>bounds[3]||
    !(bounds[1]<bounds[2]||bounds[3]<bounds[0]))throw Error('กรุณาเลือกช่วงวัน A และ B ให้ครบ เรียงวันให้ถูกต้องและไม่ทับกัน');
 }else if(mode==='start'){
  if(!opener(sport))throw Error('ไม่มีคะแนนช่วงแรกในกีฬานี้');
 }else if(mode==='profiles'){
  if(!Array.isArray(peer))throw Error('เลือกผู้แข่งขันอีกคนในแหล่งเดียวกัน');
 }else if(!['venue','surface','color'].includes(mode)||!left||!right||left===right){
  throw Error('กรุณาเลือกเงื่อนไข A และ B ต่างกัน');
 }
 if(mode==='profiles'){sets[0]=items;sets[1]=peer}
 else for(const e of items){
  let i=-1;
  if(mode==='dates'){
   const d=e.r.date;
   if(bounds[0]<=d&&d<=bounds[1])i=0;
   else if(bounds[2]<=d&&d<=bounds[3])i=1;
  }else if(mode==='start'){
   const s=P.orient(e.r,actor,sport,opener(sport)[0]);
   if(s)i=s.result==='w'?0:s.result==='l'?1:-1;
  }else{
   const type=mode==='surface'?e.r.surface:e.role;
   i=type===left?0:type===right?1:-1;
  }
  if(i>=0)sets[i].push(e);else ignored++;
 }
 const rows=sets.map(arr=>+count>0?arr.slice(0,+count):arr);
 return {rows,ignored,available:sets.map(x=>x.length)};
}
const api={summarize,last,compare,opener,dates,split};
if(node)module.exports=api;else root.ResearchCommonCore=api;
})(globalThis);
