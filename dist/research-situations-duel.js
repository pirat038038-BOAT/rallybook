// Full matches from ResearchPlayer.study. A missing observation must not become a miss.
(function(root){
'use strict';
const sports=Object.freeze(['chess','boxing','muaythai','mma','cricket']);
const won=e=>e.result==='w';
const held=e=>e.result!=='l';
const drawn=e=>e.result==='d';
function rule(id,title,basis,detail,test){
 return Object.freeze({id,title,basis,detail,evaluate(e){
  if(!e?.r||!['w','d','l'].includes(e.result))return null;
  return test(e);
 }});
}
function pair(e,key,min,max){
 const p=e.r.stats?.[key];
 if(typeof e.x?.flip!=='boolean'||!Array.isArray(p)||p.length!==2||
    ![p[0],p[1]].every(v=>Number.isSafeInteger(v)&&v>=min&&v<=max))return null;
 return e.x.flip?[p[1],p[0]]:p;
}
function elo(id,title,basis,detail,eligible,hit){
 return rule('chess-'+id,title,basis,detail,e=>{
  const p=pair(e,'Elo',100,4000);
  return p&&eligible(p[0],p[1])?hit(e):null;
 });
}
const chess=[
 rule('chess-nonloss','ชนะหรือเสมอ','ทุกเกมที่มีผลยืนยัน','ชนะและเสมอนับเป็นไม่แพ้ เกมละหนึ่งครั้ง',held),
 rule('chess-white-win','ชนะเมื่อเดินหมากขาว','เกมที่ถือหมากขาว','นับเฉพาะชัยชนะ เสมอได้ครึ่งแต้มแต่ไม่ใช่ชัยชนะ',e=>e.role==='white'?won(e):null),
 rule('chess-black-hold','ไม่แพ้เมื่อเดินหมากดำ','เกมที่ถือหมากดำ','นับทั้งชนะและเสมอเมื่อเล่นฝ่ายดำ',e=>e.role==='black'?held(e):null),
 elo('upset','ชนะคู่แข่ง Elo สูงกว่า','เกมที่คู่แข่งมี Elo สูงกว่า','เทียบ Elo ของทั้งสองฝ่ายจากบันทึกเกมเดียวกัน',(a,b)=>b>a,won),
 elo('gap-hold','ไม่แพ้เมื่อตามอย่างน้อย 100 Elo','เกมที่คู่แข่งมี Elo สูงกว่าอย่างน้อย 100','ชนะหรือเสมอเมื่อเป็นรองด้านเรตติ้งตั้งแต่ 100 คะแนนขึ้นไป',(a,b)=>b-a>=100,held),
 elo('gap-win','ชนะเมื่อนำอย่างน้อย 100 Elo','เกมที่ผู้เล่นมี Elo สูงกว่าคู่แข่งอย่างน้อย 100','นับเฉพาะชัยชนะ ใช้เรตติ้งที่บันทึกไว้ในเกมนั้น',(a,b)=>a-b>=100,won),
 elo('close-draw','เสมอเมื่อ Elo ใกล้กัน','เกมที่ Elo ต่างกันไม่เกิน 50','รวมคู่ที่เรตติ้งเท่ากันและคู่ที่ห่างกันพอดี 50 คะแนน',(a,b)=>Math.abs(a-b)<=50,drawn),
 elo('elite-hold','ไม่แพ้คู่แข่ง Elo 2500 ขึ้นไป','เกมที่มีเรตติ้งครบและคู่แข่งมี Elo อย่างน้อย 2500','นับชนะหรือเสมอจากเรตติ้งในเกม โดยไม่ตีความเป็นตำแหน่งทางการ',(_,b)=>b>=2500,held)
];

// Boxing feeds may store e.g. "2 (10), 1:43". Only 2 is the ending round.
// Never infer a decision, a stoppage or the scheduled duration from that number.
function round(e){
 const match=/^([1-9]\d?)(?:\s*\((\d{1,2}|\?)\))?(?:(?:,\s*|\s+)\d{1,2}:[0-5]\d)?$/.exec(String(e.r.round??'').trim());
 if(!match||match[2]&&match[2]!=='?'&&+match[2]<+match[1])return null;
 return +match[1];
}
function method(e){
 const m=String(e.r.method||'').split('·')[0].trim().toUpperCase();
 if(/^(?:KO|KNOCKOUT|TKO|TECHNICAL KNOCKOUT|KO\/TKO|TKO - DOCTOR'S STOPPAGE)$/.test(m))return 'ko';
 if(/^(?:UD|UNANIMOUS DECISION(?: \(R\))?|DECISION - UNANIMOUS)$/.test(m))return 'ud';
 if(/^(?:SD|MD|(?:SPLIT|MAJORITY) DECISION|DECISION - (?:SPLIT|MAJORITY))$/.test(m))return 'split';
 if(/^(?:PTS|TD|DECISION|TECHNICAL DECISION|WON ON POINTS(?:,.*)?)$/.test(m))return 'points';
 if(/^(?:SUB|SUBMISSION|TECHNICAL SUBMISSION)$/.test(m))return 'sub';
 if(/^(?:DQ|DISQUALIFICATION|RTD|DRAW)$/.test(m))return 'other';
 return null;
}
const decision=m=>['ud','split','points'].includes(m);
function roundRule(s,id,title,basis,include,hit=won){
 return rule(s+'-'+id,title,basis,'ใช้ยกที่จบการชกตามแหล่งข้อมูล ยกที่จบไม่ได้บอกวิธีตัดสิน',e=>{
  const n=round(e);
  return n!==null&&include(n)?hit(e):null;
 });
}
function koWin(s){
 return rule(s+'-ko-win','ชนะด้วย KO หรือ TKO','ทุกไฟต์ที่จำแนกวิธีตัดสินได้','นับเฉพาะชัยชนะด้วย KO หรือ TKO ตามประกาศ การถอนตัวและการตัดสิทธิ์ไม่นับเป็นการน็อก',e=>{
  const m=method(e);
  return m?won(e)&&m==='ko':null;
 });
}
function striking(s){
 const boxing=s==='boxing';
 return [
  koWin(s),
  rule(s+'-decision-win','ชนะเมื่อตัดสินด้วยคะแนน','ไฟต์ที่ระบุว่าตัดสินด้วยคะแนน','ใช้ผลคะแนนตามประกาศ รวมการตัดสินทางเทคนิคที่ระบุ TD หากเสมอจะไม่นับเป็นชนะ',e=>decision(method(e))?won(e):null),
  rule(s+'-unanimous','ชนะคะแนนเอกฉันท์','ไฟต์ที่ชนะด้วยคะแนนและระบุรูปแบบคำตัดสิน','นับเอกฉันท์จากผลที่ระบุ UD, SD หรือ MD รวมชื่อเต็มของคำตัดสิน',e=>{
   const m=method(e);
   return won(e)&&['ud','split'].includes(m)?m==='ud':null;
  }),
  rule(s+'-split-win','ชนะคะแนนแบบไม่เอกฉันท์','ไฟต์ที่ระบุ SD หรือ MD','นับชัยชนะในกลุ่มที่กรรมการให้คะแนนแบบแยกเสียงหรือเสียงข้างมาก',e=>method(e)==='split'?won(e):null),
  roundRule(s,'early-win',boxing?'ชนะเมื่อจบใน 3 ยกแรก':'ชนะเมื่อจบใน 2 ยกแรก',
   boxing?'ไฟต์ที่จบในยก 1–3':'ไฟต์ที่จบในยก 1–2',n=>n<=(boxing?3:2)),
  roundRule(s,'late-win',boxing?'ชนะเมื่อถึงยก 7':'ชนะเมื่อถึงยก 3',
   boxing?'ไฟต์ที่จบตั้งแต่ยก 7 ขึ้นไป':'ไฟต์ที่จบตั้งแต่ยก 3 ขึ้นไป',n=>n>=(boxing?7:3)),
  rule(s+'-ko-loss','แพ้ด้วย KO หรือ TKO','ไฟต์ที่แพ้และจำแนกวิธีตัดสินได้','พิจารณาเฉพาะการแพ้ที่ระบุวิธีได้ ไม่รวมผลเสมอ',e=>{
   const m=method(e);
   return e.result==='l'&&m?m==='ko':null;
  }),
  rule(s+'-opening-ko','ชนะน็อกยกแรก','ไฟต์ที่ชนะด้วย KO หรือ TKO และทราบยกที่จบ','นับเฉพาะชัยชนะด้วยการน็อกหรือเทคนิคน็อกที่เกิดในยกแรก',e=>{
   const n=round(e);
   return won(e)&&method(e)==='ko'&&n!==null?n===1:null;
  })
 ];
}

function localFight(e,own){
 const country=v=>{
  if(typeof v!=='string'||!v.trim()||/^(?:unknown|world|default|n\/a|-)$/i.test(v.trim())||v.includes('/'))return '';
  return /^(?:US|USA|United States)$/i.test(v.trim())?'usa':v.trim().toLowerCase();
 };
 const site=country(e.r.country),a=country(e.r.aCountry),b=country(e.r.bCountry);
 if(!site||!a||!b||a===b||typeof e.x?.flip!=='boolean')return null;
 const selected=e.x.flip?b:a,opponent=e.x.flip?a:b;
 return (own?selected:opponent)===site?won(e):null;
}
const mma=[
 roundRule('mma','opening','จบในยกแรก','ไฟต์ที่ทราบยกที่จบ',()=>true,e=>round(e)===1),
 roundRule('mma','opening-win','ชนะเมื่อจบในยกแรก','ไฟต์ที่จบในยก 1',n=>n===1),
 roundRule('mma','second-win','ชนะเมื่อจบในยกสอง','ไฟต์ที่จบในยก 2',n=>n===2),
 roundRule('mma','late-win','ชนะเมื่อถึงยกสาม','ไฟต์ที่จบตั้งแต่ยก 3 ขึ้นไป',n=>n>=3),
 rule('mma-local','ชนะเมื่อชกในประเทศตน','ไฟต์ที่ประเทศของผู้ชกตรงกับประเทศที่จัด แต่คู่ชกมาจากอีกประเทศ','เทียบประเทศที่แหล่งข้อมูลระบุครบทั้งสามช่อง ไม่ถือว่าเป็นสถานะเจ้าบ้าน',e=>localFight(e,true)),
 rule('mma-visitor','ชนะในประเทศของคู่ชก','ไฟต์ที่ประเทศคู่ชกตรงกับประเทศที่จัด แต่ผู้ชกมาจากอีกประเทศ','เทียบประเทศที่ระบุของผู้ชก คู่ชก และสถานที่จัด ข้ามข้อมูลที่ไม่ชัดเจน',e=>localFight(e,false)),
 koWin('mma'),
 rule('mma-submission','ชนะด้วยการซับมิชชัน','ไฟต์ที่ชนะและจำแนกวิธีตัดสินได้','นับเฉพาะผลที่ระบุ Submission หรือ Technical Submission ไม่สรุปจากยกที่จบ',e=>{
  const m=method(e);
  return won(e)&&m?m==='sub':null;
 })
];

function cricketPair(id,title,basis,detail,key,match){
 return rule('cricket-'+id,title,basis,detail,e=>{
  const p=pair(e,key,0,key==='Wickets lost'?10:10000);
  return p&&match(p[0],p[1])?won(e):null;
 });
}
function margin(e){
 if(e.result==='d')return null;
 const m=/^(?:(?:D\/L|DLS|VJD)\s*·\s*)?([1-9]\d*)\s+(run|wicket)s?$/i.exec(String(e.r.method||'').trim());
 if(!m)return null;
 const runs=m[2].toLowerCase()==='run',value=+m[1];
 return value<=(runs?10000:10)?{runs,value}:null;
}
const official='ใช้ผลตัดสินตามประกาศ รวมเกมที่ปรับเป้าหมาย ไม่ตัดสินผู้ชนะจากยอดรันรวม';
const cricket=[
 rule('cricket-150','ทำได้อย่างน้อย 150 รัน','ทุกเกมที่ยืนยันยอดรันทั้งสองทีม','ใช้ยอดรันของทีมที่เลือกโดยตรง เกณฑ์เดียวกันทุกประเภทการแข่งขัน ควรเปรียบเทียบภายในประเภทเดียวกัน',e=>{
  const score=e.sc;
  if(!Array.isArray(score)||score.length!==2||![score[0],score[1]].every(n=>Number.isSafeInteger(n)&&n>=0))return null;
  return score[0]>=150;
 }),
 cricketPair('sixes','ชนะเมื่อตีหกรันได้มากกว่า','เกมที่ตีหกรันได้มากกว่าคู่แข่ง','เทียบจำนวนครั้งที่ตีได้หกรันของทั้งสองทีม ข้ามเกมที่เท่ากันหรือข้อมูลไม่ครบ','Sixes',(a,b)=>a>b),
 cricketPair('fours','ชนะเมื่อตีสี่รันได้มากกว่า','เกมที่ตีสี่รันได้มากกว่าคู่แข่ง','เทียบจำนวนครั้งที่ตีได้สี่รัน ไม่รวมจำนวนครั้งที่ตีได้หกรัน','Fours',(a,b)=>a>b),
 cricketPair('wickets','ชนะเมื่อเสียวิกเก็ตน้อยกว่า','เกมที่ทีมเสียวิกเก็ตน้อยกว่าคู่แข่ง','ใช้จำนวนวิกเก็ตที่แต่ละทีมเสียจริง แยกจากส่วนต่างวิกเก็ตที่ประกาศในผลตัดสิน','Wickets lost',(a,b)=>a<b),
 cricketPair('ten','ชนะเมื่อคู่แข่งเสีย 10 วิกเก็ต','เกมที่บันทึกว่าคู่แข่งเสียครบ 10 วิกเก็ต','ใช้สถิติวิกเก็ตที่เสียของทีมคู่แข่งเท่านั้น ไม่ประมาณจากยอดรัน','Wickets lost',(_,b)=>b===10),
 rule('cricket-runs-win','ชนะในเกมที่ตัดสินด้วยรัน','เกมที่ระบุส่วนต่างเป็นจำนวนรัน',official,e=>{
  const m=margin(e);
  return m?.runs?won(e):null;
 }),
 rule('cricket-wickets-win','ชนะในเกมที่ตัดสินด้วยวิกเก็ต','เกมที่ระบุส่วนต่างเป็นจำนวนวิกเก็ต',official,e=>{
  const m=margin(e);
  return m&&!m.runs?won(e):null;
 }),
 rule('cricket-close','ชนะเกมที่ผลสูสี','เกมที่ตัดสินด้วยส่วนต่างไม่เกิน 10 รัน หรือ 2 วิกเก็ต','ใช้หน่วยส่วนต่างตามประกาศ ไม่รวมผลเสมอหรือ Super Over ที่ไม่มีส่วนต่างในสองหน่วยนี้',e=>{
  const m=margin(e);
  return m&&m.value<=(m.runs?10:2)?won(e):null;
 })
];
const catalog={chess,boxing:striking('boxing'),muaythai:striking('muaythai'),mma,cricket};
const api=Object.freeze({sports,rules:s=>sports.includes(s)?catalog[s].slice():[]});
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchSituationsDuel=api;
})(typeof window!=='undefined'?window:globalThis);
