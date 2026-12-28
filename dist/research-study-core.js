// Analysis on an oriented, single-provider sample.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const P=node?require('./research-player-core'):root.ResearchPlayer;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const S=node?require('./research-situations'):root.ResearchSituations;
const windows=[5,10,15,20,25];
const mean=a=>a.length?a.reduce((sum,x)=>sum+x,0)/a.length:null;
function describe(items){
 const t=P.stats(items);
 const scores=items.filter(e=>e.measure).map(e=>e.measure[0]-e.measure[1]);
 const margin=mean(scores);
 const volatility=scores.length>1?Math.sqrt(scores.reduce((v,x)=>v+(x-margin)**2,0)/(scores.length-1)):null;
 return {...t,margin,volatility,rate:t.n?100*t.w/t.n:null,interval:S.interval(t.w,t.n)?.map(x=>x*100)??null,
  dates:t.n?[items.at(-1).r.date,items[0].r.date]:null};
}
function pair(A,B){
 const ids=new Set(A.map(e=>e.r)),a=describe(A),b=describe(B);
 return {A,B,a,b,overlap:B.filter(e=>ids.has(e.r)).length,difference:a.n&&b.n?a.rate-b.rate:null};
}
function compare(mode,person,sport,q,data,n,pinned){
 if(!windows.includes(n))throw Error('จำนวนย้อนหลังไม่ถูกต้อง');
 const rows=x=>P.study(person,sport,{...q,...x}).selected;
 switch(mode){
 case 'recent':return pair(data.all.slice(0,n),data.all.slice(n,2*n));
 case 'venue':return pair(rows({role:'home'}),rows({role:'away'}));
 case 'color':return pair(rows({role:'white'}),rows({role:'black'}));
 case 'halves':
  {const a=[],b=[];
   for(const e of data.selected){
    const first=P.orient(e.r,person.id,sport,'h1'),second=P.orient(e.r,person.id,sport,'h2');
    if(first&&second){
     for(const side of [first,second]){
      const [made,conceded]=side.measure;
      side.value=q.metric==='for'?made:q.metric==='against'?conceded:made+conceded;
      if(Number.isFinite(q.cut))side.band=side.value>q.cut?'over':side.value===q.cut?'equal':'under';
     }
     a.push(first);b.push(second);
    }
   }
   return pair(a,b)}
 case 'pin':return pair(pinned||[],data.selected);
 default:throw Error('ไม่พบรูปแบบเปรียบเทียบ');
 }
}
function priorIndex(rows,date){
 let lo=0,hi=rows.length;
 while(lo<hi){
  const j=(lo+hi)>>1;
  if(rows[j].date>=date)lo=j+1;else hi=j;
 }
 return lo;
}
function priorForm(p,s,date){
 if(!p)return null;
 const i=priorIndex(p.rows,date);
 const days=p.rows.slice(i,i+20).map(r=>P.orient(r,p.id,s)).filter(Boolean);
 if(days.length<5)return null;
 return days.filter(e=>e.result==='w').length/days.length;
}
function firstKey(s){
 if(['football','futsal','handball','rugby','americanfootball','basketball'].includes(s))return 'h1';
 if(s==='baseball')return 'f5';
 if(C.sets(s)||['snooker','hockey'].includes(s))return 'p1';
 return '';
}
function context(person,bank,s,items){
 const first=firstKey(s);
 const rest=[[],[],[],[]],strength=[[],[],[],[]],recovery=[],hold=[],evidence=[];
 const dayCounts=new Map();
 for(const r of person.rows)dayCounts.set(r.date,(dayCounts.get(r.date)||0)+1);
 for(const e of items){
  const r=e.r,idx=priorIndex(person.rows,r.date);
  const last=person.rows[idx];
  const gap=dayCounts.get(r.date)===1&&last?(Date.parse(r.date)-Date.parse(last.date))/86400000:null;
  rest[gap==null?3:gap<=2?0:gap<=6?1:2].push(e);
  const ratio=priorForm(bank.players.get(e.otherId),s,r.date);
  strength[ratio==null?3:ratio<.4?0:ratio<.6?1:2].push(e);
  const ft=P.orient(r,person.id,s);
  const opener=first&&P.orient(r,person.id,s,first);
  if(opener?.result==='l')recovery.push(ft);
  if(opener?.result==='w')hold.push(ft);
  evidence.push({date:r.date,id:r.id,opponent:e.other,gap,ratio,first:opener?.result||null,final:ft.result});
 }
 return {first,rest:rest.map(describe),strength:strength.map(describe),recovery:describe(recovery),hold:describe(hold),evidence};
}
// Rolling binary win vs draw/loss. No same-day rows or prices are used.
function validate(items){
 const days=new Map();
 for(const e of items){
  if(!days.has(e.r.date))days.set(e.r.date,[]);
  days.get(e.r.date).push(e);
 }
 const past=[],records=[],bins=Array.from({length:5},()=>[]);
 let wins=0;
 for(const date of [...days.keys()].sort()){
  const batch=days.get(date);
  if(past.length>=20){
   const baseline=(wins+1)/(past.length+2);
   const recent=(past.slice(-10).reduce((a,x)=>a+x,0)+1)/12;
   const prediction=(recent+baseline)/2;
   for(const e of batch){
    const actual=+(e.result==='w');
    const record={date,id:e.r.id,opponent:e.other,n:past.length,actual,prediction,baseline,
     error:(prediction-actual)**2,control:(baseline-actual)**2};
    records.push(record);bins[Math.floor(prediction*5)].push(record);
   }
  }
  for(const e of batch){const w=+(e.result==='w');past.push(w);wins+=w}
 }
 const loss=mean(records.map(r=>r.error)),control=mean(records.map(r=>r.control));
 const calibration=bins.map((rows,i)=>({range:(20*i)+'–'+(20*i+20)+'%',n:rows.length,
  expected:mean(rows.map(e=>100*e.prediction)),observed:mean(rows.map(e=>100*e.actual))}));
 return {records,loss,control,calibration,change:records.length>=20?mean(records.slice(-10).map(e=>e.error))-mean(records.slice(-20,-10).map(e=>e.error)):null};
}
function evaluate(rule,t){
 const v={wins:t.rate,n:t.n,prices:t.prices,average:t.total}[rule.metric];
 if(!Number.isFinite(v)||!Number.isFinite(rule.limit)||!t.n)return null;
 return rule.direction==='under'?v<=rule.limit:v>=rule.limit;
}
const api={windows,describe,pair,compare,context,priorIndex,priorForm,validate,evaluate};
if(node)module.exports=api;else root.ResearchStudyCore=api;
})(globalThis);
