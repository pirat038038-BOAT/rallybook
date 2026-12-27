// Situations use the selected team's final score (e.sc) and declared result.
// The period arrays alone remain in the provider's original A/B order.
(function(root){
'use strict';
const sports=Object.freeze(['football','futsal','handball','basketball','americanfootball','hockey','rugby','baseball']);
const pair=p=>Array.isArray(p)&&p.length===2&&[p[0],p[1]].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=10000);
const all='ทุกนัดที่มีสกอร์จบ';
const halves='นัดที่มีสกอร์ครบสองครึ่ง';
const quarters='นัดที่มีสกอร์ครบสี่ควอเตอร์';
const thirds='นัดที่มีสกอร์ครบสามพีเรียด';
const innings='นัดที่มีสกอร์อย่างน้อยห้าอินนิง';
const delta=([a,b])=>a-b;
const margin=(parts,n)=>parts.slice(0,n).reduce((m,p)=>m+delta(p),0);

// A missing or inconsistent timeline must never become a negative observation.
// In particular, never reconstruct an absent half-inning from the final score.
function timeline(e,sport){
 const raw=e.r?.periods,flip=e.x?.flip;
 if(!Array.isArray(raw)||typeof flip!=='boolean')return null;
 const n=raw.length;
 let end;
 switch(sport){
  case 'basketball':end=n===2?2:4;break;
  case 'americanfootball':end=4;break;
  case 'hockey':end=3;break;
  case 'baseball':if(n<5||n>30)return null;end=9;break;
  default:if(n!==2)return null;end=2;
 }
 if(n>40||(n<end&&sport!=='baseball'))return null;
 let a=0,b=0;
 const parts=[];
 for(const p of raw){
  if(!pair(p)||(parts.length>=end&&a!==b))return null;
  const q=flip?[p[1],p[0]]:p;
  a+=q[0];b+=q[1];parts.push(q);
 }
 return a===e.sc[0]&&b===e.sc[1]?parts:null;
}

function rules(sport){
 if(!sports.includes(sport))return [];
 const list=[];
 function add(id,title,basis,detail,check){
  list.push(Object.freeze({id:sport+'-'+id,title,basis,detail,evaluate(e){
   if(!pair(e?.sc)||!['w','d','l'].includes(e.result))return null;
   const gap=delta(e.sc);
   const scoreResult=gap>0?'w':gap<0?'l':'d';
   const shootoutPossible=sport==='futsal'&&gap===0;
   if(!shootoutPossible&&scoreResult!==e.result)return null;
   return check(e.sc,e);
  }}));
 }
 function timed(id,title,basis,detail,check){
  add(id,title,basis,detail,(_,e)=>{
   const p=timeline(e,sport);
   return p?check(p,e):null;
  });
 }
 // The recorded result takes precedence over arithmetic, e.g. a shootout.
 const won=(e,eligible)=>eligible?e.result==='w':null;
 function scoreAtLeast(n,unit){
  add('scored-'+n,'ทำได้อย่างน้อย '+n+' '+unit,all,
   'นับนัดที่ทีมนี้ทำได้ตั้งแต่ '+n+' '+unit+' ตามสกอร์จบ ไม่จำกัดผลแพ้ชนะ',
   ([a])=>a>=n);
 }
 function limitOpponent(n,unit){
  add('allowed-'+n,'เสียไม่เกิน '+n+' '+unit,all,
   'ดูเฉพาะสกอร์จบของคู่แข่ง ตั้งแต่ศูนย์ถึง '+n+' '+unit,
   ([,b])=>b<=n);
 }
 function shutout(unit){
  add('shutout','ไม่เสีย'+unit,all,
   'สกอร์จบของคู่แข่งเป็นศูนย์ รวมผลเสมอ 0–0 หากมี',
   ([,b])=>b===0);
 }
 function close(n,unit){
  const span=(n===1?'1':'1–'+n)+' '+unit;
  add('close-win','ชนะเกมที่ห่าง '+span,'นัดที่สกอร์จบต่างกัน '+span,
   'นับชัยชนะเฉพาะเกมที่ผลต่างอยู่ในช่วงนี้ ตัดสกอร์เสมอออกแม้มีผู้ชนะตามคำตัดสิน',
   (p,e)=>won(e,Math.abs(delta(p))>=1&&Math.abs(delta(p))<=n));
 }
 function despite(n,unit){
  add('win-despite-'+n,'ยังชนะเมื่อเสีย '+n+' '+unit+' ขึ้นไป','นัดที่คู่แข่งทำได้ตั้งแต่ '+n+' '+unit,
   'ดูผลชนะตามคำตัดสินจากต้นทางในกลุ่มที่เสียถึงเกณฑ์',
   ([,b],e)=>won(e,b>=n));
 }
 function after(slug,at,basis,detail,getMargin){
  for(const [id,title,condition,sign] of [
   ['hold','ชนะเมื่อนำ','นำ',1],['comeback','พลิกชนะจากที่ตาม','ตาม',-1]
  ]){
   timed(id+'-'+slug,title+at,basis+'และ'+condition+at,
    detail+' แล้วดูว่าทีมนี้ชนะเมื่อจบเกมหรือไม่ ไม่รวมกรณีเสมอ ณ จุดนั้น',
    (p,e)=>won(e,sign*getMargin(p)>0));
  }
 }
 function atHalf(){
  const basketball=sport==='basketball',gridiron=sport==='americanfootball';
  after('half','ตอนพักครึ่ง',basketball?'นัดที่มีสกอร์สองครึ่งหรือครบสี่ควอเตอร์':gridiron?quarters:halves,
   basketball?'ใช้สกอร์ครึ่งแรกหรือผลรวมสองควอเตอร์แรก':gridiron?'รวมแต้มสองควอเตอร์แรก':'เปรียบเทียบสกอร์เมื่อจบครึ่งแรก',
   p=>margin(p,p.length===2?1:2));
 }
 function bothHalves(){
  timed('both-halves','ทำประตูได้ทั้งสองครึ่ง',halves,
   'ทีมนี้ทำได้อย่างน้อยครึ่งละหนึ่งประตู ไม่จำกัดผลแพ้ชนะ',
   p=>p[0][0]>0&&p[1][0]>0);
 }
 function secondHalf(unit){
  timed('second-half','ชนะเฉพาะครึ่งหลัง',halves,
   'เปรียบเทียบ'+unit+'ที่ทั้งสองฝ่ายทำได้เฉพาะครึ่งหลัง ถ้าเท่ากันถือว่าไม่ชนะช่วงนี้',
   p=>delta(p[1])>0);
 }
 function fourth(){
  timed('fourth','ทำแต้มมากกว่าในควอเตอร์ 4',quarters,
   'เปรียบเทียบเฉพาะแต้มในควอเตอร์สุดท้ายของเวลาปกติ ตัดแต้มต่อเวลาออก',
   p=>p.length<4?null:delta(p[3])>0);
 }
 switch(sport){
  case 'football':
   shutout('ประตู');
   add('both-score','ทั้งสองทีมทำประตูได้',all,'ทั้งสองฝ่ายต้องมีอย่างน้อยฝ่ายละหนึ่งประตูตามสกอร์จบ',([a,b])=>a>0&&b>0);
   add('three-total','รวมอย่างน้อย 3 ประตู',all,'รวมประตูของทั้งสองฝ่ายเมื่อจบเกม',([a,b])=>a+b>=3);
   close(1,'ประตู');
   atHalf();bothHalves();
   timed('score-after-blank','ยิงได้หลังพักครึ่ง 0–0','นัดที่มีสกอร์ครบและจบครึ่งแรก 0–0',
    'นับนัดที่ทีมนี้ทำได้อย่างน้อยหนึ่งประตูในครึ่งหลัง',
    ([first,second])=>first[0]===0&&first[1]===0?second[0]>0:null);
   break;
  case 'futsal':
   scoreAtLeast(3,'ประตู');limitOpponent(2,'ประตู');
   add('seven-total','รวมอย่างน้อย 7 ประตู',all,'ใช้สกอร์จบของทั้งสองฝ่ายรวมกัน ไม่บวกประตูจากการตัดสินเอง',([a,b])=>a+b>=7);
   close(1,'ประตู');despite(3,'ประตู');
   atHalf();bothHalves();
   break;
  case 'handball':
   scoreAtLeast(30,'ประตู');limitOpponent(25,'ประตู');
   close(2,'ประตู');despite(30,'ประตู');
   atHalf();secondHalf('ประตู');
   timed('stronger-second','ครึ่งหลังยิงเพิ่มอย่างน้อย 3 ประตู',halves,
    'เทียบกับผลงานของทีมนี้ในครึ่งแรก นับเมื่อประตูครึ่งหลังมากกว่าอย่างน้อยสามประตู',
    ([first,second])=>second[0]-first[0]>=3);
   break;
  case 'basketball':
   add('double-digit','ชนะห่างอย่างน้อย 10 แต้ม',all,
    'ใช้สกอร์จบรวมช่วงต่อเวลาที่ต้นทางบันทึก ทีมนี้ต้องได้มากกว่าคู่แข่งอย่างน้อยสิบแต้ม',
    p=>delta(p)>=10);
   close(5,'แต้ม');atHalf();
   after('third','ก่อนควอเตอร์ 4',quarters,'รวมแต้มสามควอเตอร์แรก ไม่ใช้เกมที่บันทึกเพียงสองครึ่ง',
    p=>p.length>=4?margin(p,3):0);
   fourth();
   timed('three-quarters','ชนะอย่างน้อย 3 ควอเตอร์',quarters,
    'นับเฉพาะสี่ควอเตอร์แรกที่ทีมนี้ทำแต้มได้มากกว่าอีกฝ่าย ไม่นับควอเตอร์ที่เสมอหรือต่อเวลา',
    p=>p.length<4?null:p.slice(0,4).filter(q=>delta(q)>0).length>=3);
   break;
  case 'americanfootball':
   scoreAtLeast(24,'แต้ม');limitOpponent(17,'แต้ม');close(8,'แต้ม');
   atHalf();fourth();
   timed('comeback-eight','พลิกชนะจากที่ตาม 1–8 แต้ม','นัดที่ตาม 1–8 แต้มหลังจบควอเตอร์ 3',
    'รวมสามควอเตอร์แรก แล้วดูผลชนะเมื่อจบเกม รวมช่วงต่อเวลาหากมี',
    (p,e)=>{const gap=-margin(p,3);return won(e,gap>=1&&gap<=8)});
   timed('opening-shutout','ไม่เสียแต้มในควอเตอร์แรก',quarters,
    'ดูเฉพาะแต้มคู่แข่งในควอเตอร์แรก รวมควอเตอร์ที่เสมอ 0–0',p=>p[0][1]===0);
   break;
  case 'hockey':
   scoreAtLeast(3,'ประตู');shutout('ประตู');close(1,'ประตู');
   timed('opening-goal','ยิงได้ในพีเรียดแรก',thirds,'ดูว่าทีมนี้ทำได้อย่างน้อยหนึ่งประตูในพีเรียดแรก',p=>p[0][0]>0);
   after('second','หลังพีเรียด 2',thirds,'รวมประตูของสองพีเรียดแรก',p=>margin(p,2));
   timed('third','ชนะเฉพาะพีเรียด 3',thirds,
    'เปรียบเทียบประตูในพีเรียดที่สาม ไม่รวมช่วงต่อเวลา',p=>delta(p[2])>0);
   timed('tied-second','ชนะจากที่เสมอหลังพีเรียด 2','นัดที่สกอร์รวมสองพีเรียดแรกเท่ากัน',
    'นับชัยชนะตามผลจบที่บันทึกไว้ รวมช่วงต่อเวลาหากมี',(p,e)=>won(e,margin(p,2)===0));
   break;
  case 'rugby':
   scoreAtLeast(20,'แต้ม');limitOpponent(14,'แต้ม');close(7,'แต้ม');despite(20,'แต้ม');
   atHalf();secondHalf('แต้ม');
   timed('both-halves','ทำแต้มได้ทั้งสองครึ่ง',halves,
    'ทีมนี้มีแต้มในแต่ละครึ่ง ไม่อนุมานจำนวนครั้งที่ทำทรัยจากคะแนน',p=>p[0][0]>0&&p[1][0]>0);
   break;
  case 'baseball':
   scoreAtLeast(5,'รัน');close(1,'รัน');shutout('รัน');
   timed('opening-run','ทำรันได้ในอินนิงแรก',innings,'ทีมนี้ทำอย่างน้อยหนึ่งรันในอินนิงแรก',p=>p[0][0]>0);
   timed('blank-first','อินนิงแรกไม่มีรัน',innings,'ทั้งสองฝ่ายต้องจบอินนิงแรกด้วยสกอร์ 0–0',p=>p[0][0]===0&&p[0][1]===0);
   after('five','หลัง 5 อินนิง','นัดที่มีสกอร์ตั้งแต่ 6 อินนิง','รวมรันในอินนิงแรกถึงอินนิงที่ห้า',
    p=>p.length>=6?margin(p,5):0);
   timed('late-runs','ทำรันได้ช่วงอินนิง 7–9','นัดที่มีสกอร์อย่างน้อยเก้าอินนิง',
    'ทีมนี้ทำได้อย่างน้อยหนึ่งรันในอินนิง 7–9 ไม่นับอินนิงพิเศษหรือเติมศูนย์ให้ช่วงที่ขาด',
    p=>p.length<9?null:p.slice(6,9).some(q=>q[0]>0));
   break;
 }
 return list;
}
const api={sports,rules};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchSituationsField=api;
})(globalThis);
