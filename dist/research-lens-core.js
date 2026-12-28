// Per-identity, single-source analysis. Historical features stop before the current calendar day.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const P=node?require('./research-player-core'):root.ResearchPlayer;
const A=node?require('./research-study-core'):root.ResearchStudyCore;
const Q=node?require('./research-archive'):root.ResearchArchive;
const day=86400000,own=(v,k)=>Object.prototype.hasOwnProperty.call(v,k),num=Number.isFinite;
const fields={rank:'อันดับก่อนแข่ง',oppRank:'อันดับคู่แข่งก่อนแข่ง',elo:'Elo ก่อนแข่ง',oppElo:'Elo คู่แข่ง',minutes:'นาทีที่ลงเล่นในนัดนี้',travelKm:'ระยะทางก่อนแข่ง (กม.)',indoor:'ในร่มหรือกลางแจ้ง',hand:'ถนัดมือ',oppHand:'มือคู่แข่ง',style:'สไตล์',oppStyle:'สไตล์คู่แข่ง',reachCm:'ช่วงแขน (ซม.)',oppReachCm:'ช่วงแขนคู่แข่ง (ซม.)',venue:'ชื่อสนาม',competitionType:'ประเภทรายการ'};
const categories={hand:['left','right','both'],oppHand:['left','right','both'],indoor:['indoor','outdoor']};
const ranges={rank:[1,1000000],oppRank:[1,1000000],minutes:[0,10080],travelKm:[0,50000],elo:[0,9999],oppElo:[0,9999],reachCm:[30,350],oppReachCm:[30,350]};
const identity=['sport','source','actorId','matchId','date','opponent'];
function normalizeField(k,v){
 if(own(categories,k)&&!categories[k].includes(v))throw Error(k+' รับ '+categories[k].join(' / '));
 if(own(ranges,k)){
  const [lo,hi]=ranges[k],n=Number(v);
  if(!/^\d+(?:\.\d+)?$/.test(v)||!num(n)||n<lo||n>hi||/rank/i.test(k)&&!Number.isInteger(n))throw Error(k+' เกินช่วงหรือไม่ใช่ตัวเลข');
  return n;
 }
 if(v.length>128||/^[=+@-]|[\u0000-\u001f]/.test(v))throw Error('รูปแบบข้อความไม่ถูกต้อง');
 return v
}
const safeCell=v=>String(v??'').trim().replace(/^([=+@-])/,"'$1");
function parseExtra(file,actor,sport,source,specific){
 const keys=Object.keys({...fields,...specific.fields(sport)});
 if(!identity.every(k=>file.headers.includes(k))||file.headers.some(k=>!identity.includes(k)&&!keys.includes(k)))throw Error('ใช้หัวตารางจากปุ่มดาวน์โหลดแบบของกีฬานี้');
 const ids=new Map(),counts=new Map(),accepted=new Map(),reject=[];
 for(const r of actor.rows){
  const id=safeCell(r.id);
  ids.set(id,ids.has(id)?null:r);
 }
 for(const line of file.rows)counts.set(line.matchId,1+(counts.get(line.matchId)||0));
 let empty=0;
 for(const [i,line] of file.rows.entries()){
  try{
   const id=line.matchId,r=ids.get(id);
   if(!r||line.actorId!==safeCell(actor.id)||line.sport!==sport||line.source!==safeCell(source)||line.date!==r.date)throw Error('รหัสหรือแหล่งไม่ตรงโปรไฟล์');
   if(counts.get(id)!==1)throw Error('รหัสซ้ำ ไม่นำเข้าทุกแถวที่ซ้ำ');
   const e=P.orient(r,actor.id,sport);
   if(!e||safeCell(e.other)!==line.opponent)throw Error('คู่แข่งไม่ตรง');
   const obj={},custom={};
   for(const k of keys)if(line[k]){
    if(own(fields,k))obj[k]=normalizeField(k,line[k]);else custom[k]=line[k];
   }
   if(!Object.keys(obj).length&&!Object.keys(custom).length){empty++;continue}
   const details=Object.keys(custom).length?specific.validate(sport,custom,e):{};
   if(!Object.keys(details).length&&!Object.keys(obj).length)throw Error('ขาดข้อมูลสำหรับคำนวณ');
   accepted.set(r,{...obj,...details});
  }catch(error){reject.push([i+1,line.matchId,error.message])}
 }
 return {accepted,reject,empty,total:file.rows.length}
}
function timeline(person,bank,sport,lookup=()=>({}),uploaded=new Map()){
 const dayCounts=new Map(),cache=new Map(),attributes=new Map(),rows=person.rows;
 for(const r of rows)dayCounts.set(r.date,(dayCounts.get(r.date)||0)+1);
 function extra(e){
  if(attributes.has(e.r))return attributes.get(e.r);
  const d={...(lookup(e)||{})},local=uploaded.get(e.r);
  if(local){
   for(const k of Object.keys(local))if(d[k]==null||d[k]==='')d[k]=local[k];
   d.added=true;
  }
  attributes.set(e.r,d);return d
 }
 return function context(e){
  const r=e.r;if(cache.has(r))return cache.get(r);
  const x=extra(e),stamp=Date.parse(r.date);
  const i=A.priorIndex(rows,r.date),last=rows[i],unique=dayCounts.get(r.date)===1;
  const previous=unique&&last&&dayCounts.get(last.date)===1?P.orient(last,person.id,sport):null;
  const gap=unique&&last?(stamp-Date.parse(last.date))/day:null;
  let streak=0;
  if(previous)for(const t of rows.slice(i,i+20)){
   if(dayCounts.get(t.date)!==1||P.orient(t,person.id,sport)?.result!==previous.result)break;
   streak++;
  }
  let n7=0,n14=0,minutes=0,minutesN=0,segments=0,segmentN=0;
  for(let j=i;j<rows.length;j++){
   const diff=(stamp-Date.parse(rows[j].date))/day;
   if(diff>14)break;
   n14++;
   if(diff>7)continue;
   n7++;
   const a=P.orient(rows[j],person.id,sport);
   if(!a)continue;
   const v=extra(a);
   if(num(v.minutes)){minutes+=v.minutes;minutesN++}
   if(rows[j].periods?.length){segments+=rows[j].periods.length;segmentN++}
  }
  const strength=A.priorForm(bank.players.get(e.otherId),sport,r.date),self=A.priorForm(person,sport,r.date);
  let relative=null,using='';
  if(num(x.rank)&&num(x.oppRank)){
   const d=(x.rank-x.oppRank)/Math.max(1,x.rank);
   relative=d>.1?'strong':d<-.1?'weak':'even';using='rank'
  }else if(num(x.elo)&&num(x.oppElo)){
   const d=x.oppElo-x.elo;relative=d>50?'strong':d< -50?'weak':'even';using='elo'
  }else if(num(strength)&&num(self)){
   const d=strength-self;relative=d>.10000001?'strong':d<-.10000001?'weak':'even';using='form'
  }
  const final=P.orient(r,person.id,sport);
  const start=['football','futsal','rugby','handball','americanfootball','basketball'].includes(sport)?'h1':sport==='baseball'?'f5':'p1';
  const first=P.orient(r,person.id,sport,start);
  const m={extra:x,self,strength,relative,using,prev:previous?.result||null,prevId:previous?.r.id,
   prevDay:previous?['sun','mon','tue','wed','thu','fri','sat'][new Date(last.date).getUTCDay()]:null,
   prevWeek:previous?([2,3,4].includes(new Date(last.date).getUTCDay())?'midweek':'otherDays'):null,
   tableHalf:num(x.oppRank)&&x.rankTeams>1&&x.origin==='estimated'?(x.oppRank<=Math.ceil(x.rankTeams/2)?'upper':'lower'):null,
   prevLeague:previous?.r.league||'',prevType:previous?(extra(previous).competitionType||previous.r.kind||''):'',
   switchLeague:previous&&r.league&&previous.r.league?(previous.r.league===r.league?'same':'other'):null,
   gap,streak:previous?streak:null,final:final?.result,first:first?.result||null,
   n7:unique?n7:null,n14:unique?n14:null,minutes7:unique&&n7&&minutesN===n7?minutes:null,
   segments7:unique&&n7&&segmentN===n7?segments:null};
  cache.set(r,m);return m
 }
}
const filters={
 rankMin:['oppRank',1,1000000],rankMax:['oppRank',1,1000000],gapMin:['gap',1,10000],gapMax:['gap',1,10000],
 recentMin:['n7',0,500],recentMax:['n7',0,500],kmMin:['travelKm',0,50000],kmMax:['travelKm',0,50000],
 strengthMin:['strength',0,100],strengthMax:['strength',0,100],streakMin:['streak',1,20],
 minutesMin:['minutes7',0,10080],minutesMax:['minutes7',0,10080],eloMin:['oppElo',0,9999],eloMax:['oppElo',0,9999],
 setsMin:['segments7',0,10000],setsMax:['segments7',0,10000]
};
const exact=['tableHalf','prevWeek','prevDay','prev','prevLeague','prevType','switchLeague','relative','using','first','indoor','hand','oppHand','style','oppStyle','venue','competitionType','move','rankEvidence'];
function sanitize(raw){
 const f={};
 for(const k of [...Object.keys(filters),...exact]){
  const v=raw[k];
  if(v==null||v==='')continue;
  if(own(filters,k)){
   const [,lo,hi]=filters[k],x=Number(v);
   if(!num(x)||x<lo||x>hi||(!/km|strength|minutes|elo/i.test(k)&&!Number.isInteger(x)))throw Error('ตรวจช่วงของ '+k+' ('+lo+'–'+hi+')');
   f[k]=x;
  }else{
   if(typeof v!=='string'||v.length>600)throw Error('ค่าของ '+k+' ไม่ถูกต้อง');
   f[k]=v;
  }
 }
 for(const k of Object.keys(filters))if(k.endsWith('Min')&&f[k]>f[k.replace('Min','Max')])throw Error('ค่าต่ำสุดต้องไม่เกินค่าสูงสุด');
 return f
}
function direction(e,sport,q){
 const pair=e.quote&&q.odds&&Q.movement(e,sport,q.odds);
 return !pair?null:pair[1]<pair[0]?'down':pair[1]>pair[0]?'up':'flat';
}
function apply(data,q,f,context,sport){
 let list=data.all;
 const trace=[['main',list.length]];
 for(const [key,want]of Object.entries(f)){
  list=list.filter(e=>{
   const m=context(e);
   if(own(filters,key)){
    const field=filters[key][0],raw=m[field]??m.extra[field];
    if(!num(raw))return false;
    const v=field==='strength'?100*raw:raw;
    return key.endsWith('Min')?v>=want:v<=want;
   }
   if(key==='move')return direction(e,sport,q)===want;
   if(key==='rankEvidence')return num(m.extra.oppRank)&&(want==='any'||(m.extra.origin||'csv')===want);
   return (m[key]??m.extra[key])===want;
  });
  trace.push([key,list.length])
 }
 const selected=+q.last?list.slice(0,+q.last):list;
 return {...data,all:list,selected,trace:[...trace,['last',selected.length]]}
}
const labels={upper:'ครึ่งบน',lower:'ครึ่งล่าง',midweek:'กลางสัปดาห์ (อ.–พฤ.)',otherDays:'วันอื่น (ศ.–จ.)',
 sun:'อาทิตย์',mon:'จันทร์',tue:'อังคาร',wed:'พุธ',thu:'พฤหัสบดี',fri:'ศุกร์',sat:'เสาร์',w:'ชนะ',d:'เสมอ',l:'แพ้',strong:'คู่แข่งเหนือกว่า',weak:'คู่แข่งเป็นรอง',even:'ใกล้เคียง',rank:'อันดับ',form:'ฟอร์มก่อนแข่ง',elo:'Elo',
 left:'ซ้าย',right:'ขวา',both:'สองมือ',indoor:'ในร่ม',outdoor:'กลางแจ้ง',same:'รายการเดิม',other:'เปลี่ยนรายการ',
 up:'ราคาสูงขึ้น',down:'ราคาลดลง',flat:'ราคาเท่าเดิม',fav:'เป็นต่อ',dog:'เป็นรอง',none:'ไม่มี',league:'ลีก',cup:'ถ้วย'};
const label=v=>v==null||v===''||v==='unknown'||v==='~'?'ไม่ทราบ':own(labels,v)?labels[v]:P.label(String(v));
function rankBand(n,sport){
 if(!num(n))return null;
 if(P.teams.includes(sport))return n<=5?'1–5':n<=10?'6–10':n<=15?'11–15':n<=20?'16–20':'21+';
 return n<=10?'1–10':n<=20?'11–20':n<=30?'21–30':n<=50?'31–50':n<=100?'51–100':'101+'
}
function bucket(e,key,ctx,sport,q){
 const m=ctx(e),x=m.extra,r=e.r;
 switch(key){
 case 'role':return label(e.role);
 case 'opponent':return e.other;
 case 'year':return r.date.slice(0,4);
 case 'month':return r.date.slice(0,7);
 case 'rank':return label(rankBand(x.oppRank,sport));
 case 'gap':return !num(m.gap)?'ไม่ทราบ':m.gap<=2?'1–2 วัน':m.gap<=4?'3–4 วัน':m.gap<=7?'5–7 วัน':'8+ วัน';
 case 'load':return !num(m.n7)?'ไม่ทราบ':m.n7===0?'0 นัด':m.n7<3?m.n7+' นัด':'3+ นัด';
 case 'strength':return !num(m.strength)?'ไม่ทราบ':m.strength<.4?'ต่ำกว่า 40%':m.strength<.6?'40 ถึงต่ำกว่า 60%':'60% ขึ้นไป';
 case 'price':{const v=e.quote?.price;return !num(v)?'ไม่ทราบ':v<1.3?'<1.30':v<1.6?'1.30–<1.60':v<2?'1.60–<2':v<3?'2–<3':'3+'}
 case 'line':return num(e.quote?.q?.line)?String(e.quote.q.line):'ไม่ทราบ';
 case 'oddsRole':return label(e.quote?.role);
 case 'move':return label(direction(e,sport,q));
 case 'prev':return m.prev?'หลัง'+label(m.prev):'ไม่ทราบ';
 case 'first':return m.first?'ช่วงแรก'+label(m.first):'ไม่ทราบ';
 case 'type':return label(x.competitionType||r.kind);
 case 'run':return !m.streak?'ไม่ทราบ':label(m.prev)+' '+(m.streak>=3?'3+':m.streak)+' นัด';
 default:return label(m[key]??x[key]??r[key])
 }
}
function groups(rows,fn){
 const map=new Map();
 for(const e of rows){const k=fn(e);if(!map.has(k))map.set(k,[]);map.get(k).push(e)}
 return [...map].map(([key,items])=>({key,items})).sort((a,b)=>b.items.length-a.items.length||String(a.key).localeCompare(String(b.key),'th',{numeric:true}))
}
function sequence(rows){
 const peak={w:0,l:0,d:0},dayCounts=new Map();let max=null,n=0,last=null,excluded=0;
 for(const e of rows)dayCounts.set(e.r.date,(dayCounts.get(e.r.date)||0)+1);
 for(const e of rows){
  if(dayCounts.get(e.r.date)!==1){n=0;last=null;excluded++;continue}
  n=e.result===last?n+1:1;last=e.result;peak[last]=Math.max(peak[last],n);
 }
 if(rows.length&&dayCounts.get(rows[0].r.date)===1){
  max=0;
  for(const e of rows){if(e.result!==rows[0].result||dayCounts.get(e.r.date)!==1)break;max++}
 }
 return {peak,current:max==null?null:{result:rows[0].result,n:max},excluded}
}
function priceStats(items){
 const t=P.stats(items),effective=t.W+.5*t.HW,against=t.L+.5*t.HL,live=effective+against;
 return {n:items.length,prices:t.prices,graded:t.graded,average:t.price,W:t.W,HW:t.HW,P:t.P,HL:t.HL,L:t.L,effective,against,coverage:t.prices?t.graded/t.prices:null,rate:live?effective/live:null};
}
const api={parseExtra,identity,fields,categories,ranges,safeCell,timeline,filters,exact,sanitize,apply,bucket,rankBand,label,groups,sequence,priceStats,direction};
if(node)module.exports=api;else root.ResearchLensCore=api;
})(globalThis);
