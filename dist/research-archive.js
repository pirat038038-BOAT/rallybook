// Keep historical columns distinct from timestamped pre-match observations.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const M=node?require('./research-markets'):root.ResearchMarkets;
const O=node?require('./research-team-odds'):root.ResearchTeamOdds;
const observed=p=>p==='archiveFirst'||p==='archiveLast';
const archived={archiveFirst:'ครั้งแรกที่พบก่อนแข่ง',archiveLast:'ครั้งสุดท้ายที่พบก่อนแข่ง',archiveOpen:'ราคาเปิดตามแหล่ง',archive:'ชุดแรกในไฟล์',archiveClose:'ราคาปิดตามแหล่ง',archiveSnapshot:'ย้อนหลัง · ไม่ระบุช่วง'};
const times={open:'ราคาเปิด',snapshot:'ขณะเก็บข้อมูล',close:'ราคาปิด'};
const lengths={'1x2':3,ml:2,ah:2,ou:2,dc:3};
const isFight=s=>['mma','boxing','muaythai'].includes(s);
const clean=v=>typeof v==='string'&&v.length<=500&&v.trim()!==''&&!/[\u0000-\u001f]/.test(v);
const pair=p=>Array.isArray(p)&&p.length===2&&p.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=10000);
const line=m=>m==='ah'||m==='ou';
const range=(n,a,b)=>(a==null||Number.isFinite(a)&&n>=a)&&(b==null||Number.isFinite(b)&&n<=b);
const cmp=(a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id);
function validQuote(q){
 return q&&Object.hasOwn(lengths,q.market)&&q.at===null&&Object.hasOwn(archived,q.phase)&&(!observed(q.phase)||Number.isFinite(Date.parse(q.observedAt)))&&clean(q.book)&&
  /^(ft|h[12]|p[1-9]\d?|f5|l4)$/.test(q.period)&&[null,'SETS','GAMES','POINTS'].includes(q.unit??null)&&
  (line(q.market)?Number.isFinite(q.line)&&Number.isSafeInteger(q.line*4)&&(q.market!=='ou'||q.line>=0):q.line==null)&&
  Array.isArray(q.prices)&&q.prices.length===lengths[q.market]&&q.prices.every(n=>Number.isFinite(n)&&n>1&&n<100000);
}
function unambiguous(quotes){
 const seen=new Map();
 for(const q of quotes){
  if(!validQuote(q))continue;
  const key=JSON.stringify([q.book,q.market,q.phase,q.period,q.unit??null,q.line??null]);
  if(!seen.has(key))seen.set(key,q);
  else if(JSON.stringify(seen.get(key)?.prices)!==JSON.stringify(q.prices))seen.set(key,null);
 }
 return [...seen.values()].filter(Boolean);
}
function enrich(doc,raw){
 const evidence=new Map(raw.matches.map(m=>[String(m.id),m]));
 const references=new Map();
 for(const r of doc.rows){
  const m=evidence.get(r.id);
  if(!m||m.provider!==r.provider||m.date!==r.date||m.a.trim()!==r.a||m.b.trim()!==r.b||!Array.isArray(m.quotes))continue;
  const quotes=[];
  for(const v of m.quotes){
   const phase=v?.phase==='pre'&&Date.parse(v.checkedAt)<Date.parse(r.start)?'archiveSnapshot':
    ({open:'archiveOpen',close:'archiveClose',archive:'archiveSnapshot'})[v?.phase];
   if(!phase||v.at!==null||!/^https:\/\/[^/]/.test(v.source)||!clean(v.provider)||
      !(Date.parse(v.checkedAt)<=Date.parse(raw.checkedAt)))continue;
   const q={...v,market:v.market==='ha'?'ml':v.market,phase,period:'ft',unit:null,line:v.line??null};
   if(!validQuote(q))continue;
   quotes.push(q);
   if(!references.has(q.provider))references.set(q.provider,q.source);
  }
  r.quotes=unambiguous(quotes);
  if(r.quotes.length)r.historical=true;
 }
 for(const [name,url] of references){
  const credit=name.includes('TVEvents')?' · CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ · คัดเลือกและจัดรูปแบบใหม่':'';
  doc.sources.push({name:'ราคา · '+name,url,note:'อ้างอิงคอลัมน์ที่ต้นทางระบุ ไม่มีเวลาบันทึกราคา'+credit});
 }
 return doc;
}
function scoreOK(s,r){
 if(isFight(s))return r.score==null&&['w','l','d'].includes(r.outcome)&&!/^(no contest|n\.?c\.?|no decision)$/i.test(r.method||'');
 if(s==='chess')return Array.isArray(r.score)&&r.score.length===2&&[0,.5,1].includes(r.score[0])&&r.score[1]===1-r.score[0]&&(!r.outcome||r.outcome===({0:'l',0.5:'d',1:'w'})[r.score[0]]);
 if(!pair(r.score)||C.sets(s)&&r.score[0]===r.score[1])return false;
 if(s==='cricket')return ['w','d','l'].includes(r.outcome);
 if(s==='snooker'&&r.score[0]+r.score[1]===0)return false;
 const [a,b]=r.score;
 return !r.outcome||r.outcome===(a>b?'w':a<b?'l':'d');
}
function validPeriods(s,r){
 const p=r.periods;
 if(!Array.isArray(p)||!p.length||p.length>50||!p.every(pair)||!r.score||['chess','cricket'].includes(s))return [];
 const [a,b]=r.score;
 if(C.sets(s)||s==='snooker'){
  const first=p.filter(([x,y])=>x>y).length;
  if(first!==a||p.length-first!==b||p.some(([x,y])=>x===y))return [];
  if(s!=='snooker'&&(p.at(-1)[0]>p.at(-1)[1])!==(a>b))return [];
 }else{
  const n=p.length;
  if(['football','futsal','handball','rugby'].includes(s)&&n!==2||s==='hockey'&&n<3||
     s==='basketball'&&n!==2&&n<4||s==='americanfootball'&&n<4)return [];
  if(r.score.some((v,i)=>v!==p.reduce((t,z)=>t+z[i],0)))return [];
 }
 return p;
}
function normalize(raw,s){
 if(raw?.sport!==s||!Array.isArray(raw.rows)||raw.rows.length>210000||!Array.isArray(raw.sources))throw Error('คลังไม่ตรงกับกีฬา');
 const rows=[],seen=new Set(),dupes=new Set(),today=new Date(Date.now()+25200000).toISOString().slice(0,10);
 let invalid=0,badQuotes=0,badPeriods=0;
 for(const r of raw.rows){
  if(!r||![r.id,r.ak,r.bk,r.a,r.b,r.provider,r.league].every(clean)||r.ak===r.bk||r.a===r.b||
    !C.validDay(r.date)||r.date>today||!scoreOK(s,r)){invalid++;continue}
  const key=JSON.stringify([r.provider,r.id]);
  if(seen.has(key))dupes.add(key);
  seen.add(key);
  const p=validPeriods(s,r);
  if(!p.length&&r.periods?.length)badPeriods++;
  r.periods=p;
  const cutoff=Number.isFinite(Date.parse(r.start))?Date.parse(r.start):Date.parse(r.date+'T00:00:00+14:00');
  const list=unambiguous(Array.isArray(r.quotes)?r.quotes:[]).filter(q=>!observed(q.phase)||Date.parse(q.observedAt)<cutoff);
  badQuotes+=(r.quotes?.length||0)-list.length;
  r.quotes=list;r.historical=true;
  r.time=r.time||'';r.country=r.country||'';r.home=['a','b','neutral'].includes(r.home)?r.home:'unknown';
  for(const k of ['round','season','surface','level','category','method','discipline','gender'])r[k]=String(r[k]||'');
  if(s==='chess'){r.sideA='white';r.sideB='black'}
  r.group=JSON.stringify([r.country,r.league,r.gender,r.discipline]);rows.push(r);
 }
 const unique=dupes.size?rows.filter(r=>!dupes.has(JSON.stringify([r.provider,r.id]))):rows;
 if(!unique.length)throw Error('ไม่มีผลจบที่ผ่านการตรวจ');
 return {rows:unique.sort(cmp),sources:raw.sources,generatedAt:raw.generatedAt,invalid,badPeriods,badQuotes,duplicates:rows.length-unique.length};
}
function select(e,s,o){
 const r=e.r;
 if(!r.historical||!Object.hasOwn(lengths,o?.market)||!Object.hasOwn(archived,o.phase)||
    !Number.isInteger(o.index)||o.index<0||o.index>=lengths[o.market])return null;
 if(!line(o.market)&&(o.lineMin!=null||o.lineMax!=null))return null;
 const choices=C.quotes(e.x).filter(q=>q.market===o.market&&q.period===o.period&&q.phase===o.phase&&
  (!o.book||q.book===o.book)&&(q.unit??null)===(o.unit??null)&&range(q.line,o.lineMin,o.lineMax)&&validQuote(q));
 const q=choices.sort((a,b)=>a.book.localeCompare(b.book)||a.line-b.line)[0];
 if(!q)return null;
 const price=q.prices[o.index];
 const diff=q.market==='ah'?q.line:['ml','1x2'].includes(q.market)?q.prices[0]-q.prices.at(-1):null;
 const role=diff===null?'':diff<0?'fav':diff>0?'dog':'even';
 if(!range(price,o.minPrice,o.maxPrice)||o.role&&o.role!==role)return null;
 const score=C.sports.includes(s)?C.value(e.x,s,o.period,o.unit):e.sc;
 let grade=null;
 if(q.ungraded===true)return {price,q,role,score,grade};
 // Cricket chases and combat decisions cannot be settled by comparing runs or rounds.
 if(!line(q.market)){
  const index={w:0,d:1,l:2}[e.result];
  if(q.market==='dc')grade=index===2-o.index?'L':'W';
  else if(q.market!=='ml'||index!==1)grade=index===(q.market==='ml'?2*o.index:o.index)?'W':'L';
 }else if(score&&!isFight(s)&&s!=='cricket'&&s!=='chess')grade=M.grade(q.market,o.index,score,q.line);
 return {price,q,role,score,grade};
}
function movement(e,s,options){
 if(!e.quote)return null;
 const {q}=e.quote;
 const archive=q.at===null;
 const pick=phase=>{
  const o={market:q.market,book:q.book,period:q.period,unit:q.unit??null,index:options.index,phase};
  if(q.line!=null)o.lineMin=o.lineMax=q.line;
  if(archive)return e.r.localArchive?O.selectLocal(e.x,s,o):select(e,s,o);
  return O.describe(e.x,s,o);
 };
 if(observed(q.phase)){
  const a=pick('archiveFirst'),b=pick('archiveLast');
  return a&&b&&Date.parse(a.q.observedAt)<Date.parse(b.q.observedAt)?[a.price,b.price]:null;
 }
 const first=archive?(pick('archiveOpen')||pick('archive')):pick('open'),last=pick(archive?'archiveClose':'close');
 if(!first||!last||!archive&&Date.parse(first.q.at)>=Date.parse(last.q.at))return null;
 return [first.price,last.price];
}
const api={observed,normalize,scoreOK,validPeriods,validQuote,enrich,select,movement,archived,times,lengths,unambiguous};
if(node)module.exports=api;else root.ResearchArchive=api;
})(globalThis);
