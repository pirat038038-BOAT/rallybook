// Shared by the ten-sport study and the research archive adapter.
(function(root){
'use strict';
const profiles={
 football:['ฟุตบอล','ประตู','ครึ่ง',2,'ทั้งสองทีมทำประตู','⚽'],
 tennis:['เทนนิส','เซต','เซต',5,'ถึงเซต 3 ขึ้นไป','🎾'],
 basketball:['บาสเกตบอล','แต้ม','ควอเตอร์',4,'ตัดสินใน 5 แต้ม','🏀'],
 volleyball:['วอลเลย์บอล','เซต','เซต',5,'ถึงเซต 5','🏐'],
 badminton:['แบดมินตัน','เกม','เกม',3,'ถึงเกม 3','🏸'],
 beachvolleyball:['วอลเลย์บอลชายหาด','เซต','เซต',3,'ถึงเซต 3','🏖'],
 baseball:['เบสบอล','รัน','อินนิง',9,'ตัดสินใน 1 รัน','⚾'],
 hockey:['ฮอกกี้น้ำแข็ง','ประตู','พีเรียด',3,'ตัดสินใน 1 ประตู','🏒'],
 americanfootball:['อเมริกันฟุตบอล','แต้ม','ควอเตอร์',4,'ตัดสินใน 8 แต้ม','🏈'],
 tabletennis:['เทเบิลเทนนิส','เกม','เกม',7,'ถึงเกม 5 ขึ้นไป','🏓']
};
const sports=Object.keys(profiles);
const sets=s=>['tennis','volleyball','beachvolleyball','badminton','tabletennis'].includes(s);
const validDay=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d;
const pair=v=>Array.isArray(v)&&v.length===2&&v.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=10000);
const sum=ps=>ps.reduce(([a,b],[c,d])=>[a+c,b+d],[0,0]);
const swap=(v,flip)=>flip&&v?[v[1],v[0]]:v;
const equal=(a,b)=>a[0]===b[0]&&a[1]===b[1];
const text=v=>typeof v==='string'?v.trim():'';
const key=v=>Number.isSafeInteger(v)?String(v):text(v);
const dayMs=86400000;
const order=(a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id);
const leagueId=r=>JSON.stringify([r.country,r.league,r.gender,r.discipline]);
const validTime=t=>typeof t==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(t);
function verifiedPeriods(s,r){
 const p=r.periods;
 if(!Array.isArray(p)||!p.length||p.length>40||!p.every(pair))return [];
 if(sets(s)){
  if(p.some(x=>x[0]===x[1]))return [];
  const a=p.filter(([x,y])=>x>y).length;
  if(!equal([a,p.length-a],r.score)||(p.at(-1)[0]>p.at(-1)[1])!==(r.score[0]>r.score[1]))return [];
  return p;
 }
 if(!equal(sum(p),r.score))return [];
 if(s==='football'&&p.length!==2)return [];
 if(s==='basketball'&&p.length!==2&&p.length<4)return [];
 if((s==='hockey'&&p.length<3)||(s==='americanfootball'&&p.length<4))return [];
 return p;
}
function normalize(doc,s){
 if(!Object.hasOwn(profiles,s)||doc?.sport!==s||doc.schema!==1||!Array.isArray(doc.rows)||doc.rows.length>200000)
  throw Error('โครงสร้างข้อมูลหรือรหัสกีฬาไม่ตรงกัน');
 const out=[],counts=new Map();
 let badPeriods=0,invalid=0,badQuotes=0;
 for(const x of doc.rows){
  if(!x||!text(x.provider)||!key(x.id))continue;
  const id=JSON.stringify([x.provider.trim(),key(x.id)]);
  counts.set(id,(counts.get(id)||0)+1);
 }
 for(const x of doc.rows){
  if(!x||!validDay(x.date)||!text(x.provider)||!key(x.id)||!key(x.ak)||!key(x.bk)||key(x.ak)===key(x.bk)||
     !text(x.a)||!text(x.b)||text(x.a).toLowerCase()===text(x.b).toLowerCase()||!text(x.league)||!pair(x.score)||
     (sets(s)&&x.score[0]===x.score[1])||(x.status&&x.status!=='completed')||
     counts.get(JSON.stringify([x.provider.trim(),key(x.id)]))!==1){invalid++;continue}
  const periods=verifiedPeriods(s,x);
  if(!periods.length&&x.periods?.length)badPeriods++;
  const start=Date.parse(x.start);
  const quotes=Array.isArray(x.quotes)?x.quotes.filter(q=>
    q&&typeof q==='object'&&Date.parse(q.at)<start&&(!root.ResearchMarkets||root.ResearchMarkets.validQuote(q))):[];
  if(Array.isArray(x.quotes))badQuotes+=x.quotes.length-quotes.length;
  const row={date:x.date,id:key(x.id),periods,score:x.score,ak:key(x.ak),bk:key(x.bk),a:text(x.a),b:text(x.b),
   time:validTime(x.time)?x.time:'',start:text(x.start),provider:x.provider.trim(),league:x.league.trim(),country:text(x.country),
   round:key(x.round),season:key(x.season),kind:['league','cup','tournament'].includes(x.kind)?x.kind:'unknown',
   gender:text(x.gender)||'unknown',discipline:text(x.discipline)||(sets(s)&&s!=='volleyball'?'unknown':'teams'),
   surface:text(x.surface),home:['a','b','neutral'].includes(x.home)?x.home:'unknown',
   quotes};
  row.group=leagueId(row);
  out.push(row);
 }
 return {rows:out.sort(order),invalid,badPeriods,badQuotes,generatedAt:doc.generatedAt||null,sources:Array.isArray(doc.sources)?doc.sources:[]};
}
function adapter(doc,s,from,to){
 const expected=1+Math.round((Date.parse(to)-Date.parse(from))/dayMs);
 if(!validDay(from)||!validDay(to)||expected<1||expected>36525)throw Error('ช่วงวันที่ไม่ถูกต้อง');
 const dayAudit=expected>365?null:Array.from({length:expected},(_,i)=>({date:new Date(Date.parse(from)+i*dayMs).toISOString().slice(0,10),indexed:null,sourceRows:0,rejected:0}));
 const index=new Map(dayAudit?.map(d=>[d.date,d]));
 const data=normalize(doc,s),groups=new Map(),rows=[];
 function feed(provider){
  if(!groups.has(provider))groups.set(provider,{provider,read:0,pending:0,invalid:0,duplicates:0,accepted:0,recovered:0,latest:''});
  return groups.get(provider);
 }
 let sourceRows=0;
 for(const r of doc.rows)if(validDay(r?.date)&&r.date>=from&&r.date<=to){
  sourceRows++;
  const f=feed(text(r.provider)||'ไม่ระบุ');f.read++;f.invalid++;
  const d=index.get(r.date);if(d){d.sourceRows++;d.rejected++}
 }
 for(const r of data.rows){
  if(r.date<from||r.date>to)continue;
  const f=feed(r.provider);f.accepted++;f.invalid--;if(f.latest<r.date)f.latest=r.date;
  const d=index.get(r.date);if(d)d.rejected--;
  const [a,b]=r.score;
  rows.push({...r,aKey:r.ak,bKey:r.bk,scorePair:r.score,score:r.score.join(' : '),
   start:r.start||r.date+' '+r.time,winner:a>b?1:a<b?2:'draw',
   periods:r.periods.map(([a,b],i)=>({period:i+1,a,b}))});
 }
 rows.reverse();
 return {sport:s,from,to,expected,rows,dayAudit,checkedAt:new Date().toISOString(),sourceRows,rejected:sourceRows-rows.length,duplicates:0,
  generatedAt:data.generatedAt,feeds:[...groups.values()],indexDays:null,loadedDays:null,rankArchive:null,dailyRecovery:null};
}

function periods(s,rows=[]){
 const out=[['ft','เต็มแมตช์',profiles[s][1]]];
 if(['football','basketball','americanfootball'].includes(s))out.push(['h1','ครึ่งแรก',profiles[s][1]],['h2','ครึ่งหลัง',profiles[s][1]]);
 if(s==='baseball')out.push(['f5','5 อินนิงแรก','รัน'],['l4','อินนิง 6–9','รัน']);
 if(s==='football')return out;
 const n=rows.reduce((c,r)=>Math.max(c,r.periods.length),profiles[s][3]);
 for(let i=1;i<=n;i++){
  const extra=i>profiles[s][3]&&!sets(s)&&s!=='baseball';
  out.push(['p'+i,extra?'ต่อเวลา '+(i-profiles[s][3]):profiles[s][2]+' '+i,sets(s)?s==='tennis'?'เกม':'แต้ม':profiles[s][1]]);
 }
 return out;
}
// Never subtract a first-half score from a final that may include overtime.
function score(r,s,p='ft',unit=null){
 const a=r.periods;
 if(unit){
  if(p!=='ft'){
   if(unit!==(s==='tennis'?'GAMES':'POINTS'))return null;
  }else if(unit==='SETS')return ['tennis','volleyball','beachvolleyball'].includes(s)?r.score:null;
  else if(unit==='GAMES'&&['badminton','tabletennis'].includes(s))return r.score;
  else if(sets(s)){
   if(!a.length||unit!==(s==='tennis'?'GAMES':'POINTS'))return null;
   // Match tiebreaks can count as a single game. Do not infer the bookmaker rule.
   if(s==='tennis'&&a.some(v=>Math.max(...v)>=10))return null;
   return sum(a);
  }else if(unit!=='POINTS')return null;
 }
 if(p==='ft')return r.score;
 if(!a.length)return null;
 if(p==='h1'||p==='h2'){
  const i=p==='h1'?0:1;
  if(s==='football'||s==='basketball'&&a.length===2)return a[i];
  if((s==='basketball'||s==='americanfootball')&&a.length>=4)return sum(a.slice(i*2,i*2+2));
  return null;
 }
 if(p==='f5')return s==='baseball'&&a.length>=5?sum(a.slice(0,5)):null;
 if(p==='l4')return s==='baseball'&&a.length>=9?sum(a.slice(5,9)):null;
 if(!/^p[1-9]\d?$/.test(p)||s==='basketball'&&a.length===2)return null;
 return a[Number(p.slice(1))-1]||null;
}
function flipQuote(q){
 const [a,x,b]=q.prices;
 return {...q,line:q.market==='ah'?-q.line:q.line,prices:q.market==='ou'?q.prices:q.prices.length===3?[b,x,a]:[x,a]};
}
// Each observation is oriented once. Without a selected team the confirmed
// home team is first. For unmarked venues use a deterministic name order
// independent of score, since some feeds always list the winner first.
function orient(r,team='',venue=''){
 if(team&&team!==r.ak&&team!==r.bk)return null;
 const known=r.home==='a'||r.home==='b';
 const flip=team?r.bk===team:known?(venue==='away'?r.home==='a':r.home==='b'):
  (r.b.toLowerCase()<r.a.toLowerCase());
 const side=known?(flip===(r.home==='b')?'home':'away'):r.home;
 if(venue&&venue!==side)return null;
 return {r,side,flip,a:flip?r.b:r.a,b:flip?r.a:r.b,ak:flip?r.bk:r.ak,bk:flip?r.ak:r.bk};
}
const value=(x,s,p,unit)=>swap(score(x.r,s,p,unit),x.flip);
const quotes=x=>x.flip?x.r.quotes.map(flipQuote):x.r.quotes;
function stats(list,s,p='ft'){
 let n=0,w=0,d=0,a=0,b=0,min=Infinity,max=0,squares=0;
 for(const x of list){
  const pair=value(x,s,p);if(!pair)continue;
  const [l,r]=pair;n++;if(l>r)w++;if(l===r)d++;
  a+=l;b+=r;squares+=(l+r)**2;min=Math.min(min,l+r);max=Math.max(max,l+r);
 }
 const ratio=n?w/n:null,z=1.96,den=1+z*z/n;
 const mid=(ratio+z*z/(2*n))/den,dev=z*Math.sqrt((ratio*(1-ratio)+z*z/(4*n))/n)/den;
 return {n,w,d,l:n-w-d,ratio,lo:n?Math.max(0,mid-dev):null,hi:n?Math.min(1,mid+dev):null,
  a:n?a/n:null,b:n?b/n:null,avg:n?(a+b)/n:null,diff:n?(a-b)/n:null,min:n?min:null,max:n?max:null,
  sd:n>1?Math.sqrt(Math.max(0,(squares-(a+b)**2/n)/(n-1))):null};
}
function special(s,list){
 const p=['football','basketball','americanfootball'].includes(s)?'h1':s==='baseball'?'f5':'p1';
 let special=0,trailed=0,led=0,comeback=0,held=0,even=0,scored=0;
 for(const x of list){
  const [a,b]=value(x,s,'ft'),t=value(x,s,p);
  if(s==='football'?a>0&&b>0:sets(s)?a+b>=({tennis:3,volleyball:5,tabletennis:5}[s]||3):
    a!==b&&Math.abs(a-b)<=({basketball:5,americanfootball:8}[s]||1))special++;
  if(!t)continue;
  scored++;
  if(t[0]>t[1]){led++;if(a>b)held++}
  else if(t[0]<t[1]){trailed++;if(a>b)comeback++}
  else even++;
 }
 return {special,scored,trailed,led,comeback,held,even,p};
}
const api={sports,profiles,sets,normalize,adapter,validDay,periods,score,orient,value,quotes,stats,special};
if(typeof module!=='undefined')module.exports=api;
else root.ResearchDeep=api;
})(globalThis);
