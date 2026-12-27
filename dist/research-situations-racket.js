// These questions count matches, not sets, points, games or frames.
// A final score can answer a margin question even when the sequence is missing.
(function(root){
'use strict';
const sports=Object.freeze(['tennis','badminton','tabletennis','volleyball','beachvolleyball','snooker']);
const targets={tennis:[2,3],badminton:[2],tabletennis:[2,3,4],volleyball:[2,3],beachvolleyball:[2]};
const pair=v=>Array.isArray(v)&&v.length===2&&[v[0],v[1]].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=10000)&&v[0]!==v[1];
const won=p=>p[0]>p[1];
const high=p=>Math.max(p[0],p[1]);
const low=p=>Math.min(p[0],p[1]);
const margin=p=>high(p)-low(p);
const indoorTarget=(i,target)=>i===target*2-2?15:25;
const rally=(p,n)=>high(p)===n?low(p)<=n-2:high(p)>n&&margin(p)===2;
function complete(sport,p,i,n,target){
 switch(sport){
  case 'tennis':
   // Some deciding match tie-breaks are recorded as the third set.
   return high(p)===6&&low(p)<=4||high(p)===7&&(low(p)===5||low(p)===6)||
    high(p)>=8&&margin(p)===2||i===2&&n===3&&high(p)===10&&low(p)<=8;
  case 'badminton':return high(p)<=30&&rally(p,21)||high(p)===30&&low(p)===29;
  case 'tabletennis':return rally(p,11);
  case 'volleyball':return rally(p,indoorTarget(i,target));
  case 'beachvolleyball':return rally(p,i===2?15:21);
  case 'snooker':return true;
 }
}
function final(s,e){
 const p=e?.sc;
 if(!e?.r||!pair(p)||e.result!==(won(p)?'w':'l'))return null;
 const raw=e.r.score;
 if(raw!==undefined&&(!pair(raw)||raw[e.x?.flip?1:0]!==p[0]||raw[e.x?.flip?0:1]!==p[1]))return null;
 const target=high(p),n=p[0]+p[1];
 if(s==='snooker'?n>50:!targets[s].includes(target))return null;
 return {win:won(p),n,target,gap:margin(p),lost:p[1]};
}
function sequence(s,e,f){
 const raw=e.r.periods;
 if(!Array.isArray(raw)||raw.length!==f.n||typeof e.x?.flip!=='boolean')return null;
 const list=[];
 let wins=0;
 for(let i=0;i<raw.length;i++){
  const p=raw[i];
  if(!pair(p)||!complete(s,p,i,raw.length,f.target))return null;
  const side=e.x.flip?[p[1],p[0]]:p;
  if(won(side))wins++;
  list.push(side);
 }
 // A set count alone cannot prove that the final period belongs to the winner.
 if(wins!==e.sc[0]||won(list.at(-1))!==f.win)return null;
 return list;
}
function rules(sport){
 if(!sports.includes(sport))return [];
 const list=[];
 function add(id,title,basis,detail,fn,ordered=false){
  list.push({id:sport+'-'+id,title,basis,detail,evaluate(e){
   const f=final(sport,e);
   if(!f)return null;
   const ps=ordered?sequence(sport,e,f):null;
   if(ordered&&!ps)return null;
   return fn(f,ps);
  }});
 }
 const parts=(...params)=>add(...params,true);
 const unit=['badminton','tabletennis'].includes(sport)?'เกม':sport==='snooker'?'เฟรม':'เซต';
 const full='ทุกนัดที่ทราบจำนวน'+unit+'ที่แต่ละฝ่ายชนะ';
 const known='นัดที่มีคะแนนครบทุก'+unit;
 const afterLoss=()=>parts('comeback','พลิกชนะหลังเสีย'+unit+'แรก',known+'และแพ้'+unit+'แรก',
   'ดูผลทั้งนัดของฝ่ายที่เลือกหลังตาม 0–1',({win},p)=>!won(p[0])?win:null);
 const closeStart=()=>parts('close-opening','ชนะเมื่อ'+unit+'แรกห่าง 2 แต้ม',known+'และ'+unit+'แรกห่าง 2 แต้ม',
   'นับผลชนะทั้งนัด ไม่ว่าฝ่ายใดจะได้'+unit+'แรก',({win},p)=>margin(p[0])===2?win:null);
 const leadSweep=()=>parts('hold-lead','นำแล้วชนะรวด',known+'และชนะ'+unit+'แรก',
   'หลังชนะ'+unit+'แรก ฝ่ายที่เลือกชนะทุก'+unit+'ที่เหลือ',({lost},p)=>won(p[0])?lost===0:null);
 const fullThree=()=>add('three','เล่นครบสาม'+unit,full,'รวมผล 2–1 และ 1–2 ของฝ่ายที่เลือก',({n})=>n===3);
 const closeFinish=()=>add('narrow-win','ชนะนัดที่ห่างหนึ่ง'+unit,'นัดที่ทั้งสองฝ่ายได้'+unit+'และผลต่างเท่ากับ 1',
   'นับชัยชนะของฝ่ายที่เลือกจากผลรวม'+unit+'เมื่อจบการแข่งขัน',({win,gap,n})=>gap===1&&n>=3?win:null);
 const firstTight=(threshold,label)=>{
  parts('first-tight','ชนะ'+unit+'ดิวซ์แรก',known+'และมี'+unit+'ที่'+label,
   'ดูเฉพาะ'+unit+'แรกที่'+label+' นับครั้งเดียวต่อแมตช์',({target},p)=>{
    const found=p.find((v,i)=>low(v)>=threshold(i,target));
    return found?won(found):null;
   });
 };
 const lowTotal=()=>parts('lower-total','ชนะทั้งที่ได้แต้มรวมน้อยกว่า','นัดที่ชนะและมีคะแนนครบทุก'+unit,
   'รวมแต้มจากทุก'+unit+'ของทั้งสองฝ่าย กรณีแต้มรวมเท่ากันไม่นับว่าได้น้อยกว่า',
   ({win},p)=>win?p.reduce((d,[a,b])=>d+a-b,0)<0:null);
 if(sport==='tennis'){
  add('split','ทั้งสองฝ่ายได้เซต',full,'ตรวจว่าทั้งสองฝ่ายได้อย่างน้อยหนึ่งเซต รวมรูปแบบชนะ 2 หรือ 3 เซต',
    ({n,target})=>n>target);
  closeFinish();
  afterLoss();
  leadSweep();
  const sevenSix=p=>high(p)===7&&low(p)===6;
  parts('seven-six','มีเซตจบ 7–6',known,'มีอย่างน้อยหนึ่งเซตที่จบ 7–6 หรือ 6–7 นับนัดละหนึ่งครั้ง',
    (_,p)=>p.some(sevenSix));
  parts('first-seven-six','ชนะเซตแรกที่จบ 7–6',known+'และมีเซตจบ 7–6 หรือ 6–7',
    'ดูว่าใครได้ 7 เกมในเซตแรกที่เข้าเกณฑ์ ไม่รวมแมตช์ไทเบรกที่บันทึกเป็นแต้ม',(_,p)=>{
     const t=p.find(sevenSix);
     return t?won(t):null;
    });
  parts('bagel','ชนะเซต 6–0',known,'ฝ่ายที่เลือกชนะอย่างน้อยหนึ่งเซตด้วยสกอร์ 6–0',
    (_,p)=>p.some(([a,b])=>a===6&&b===0));
  parts('fewer-games','ชนะทั้งที่ได้เกมรวมน้อยกว่า','นัดชนะที่ทุกเซตจบด้วย 6 หรือ 7 เกมของผู้ชนะเซต',
    'รวมเกมทั้งสองฝ่ายจากสกอร์รายเซต ตัดนัดที่มีเซตยาวหรือแมตช์ไทเบรกออกทั้งนัด',
    ({win},p)=>win&&p.every(v=>high(v)<=7)?p.reduce((d,[a,b])=>d+a-b,0)<0:null);
 }else if(sport==='badminton'){
  fullThree();
  closeFinish();
  afterLoss();
  leadSweep();
  closeStart();
  parts('twenty-all','มีเกมที่ทั้งคู่ถึง 20 แต้ม',known,'มีอย่างน้อยหนึ่งเกมที่ทั้งสองฝ่ายได้ตั้งแต่ 20 แต้ม รวมเกมที่จบ 30–29',
    (_,p)=>p.some(v=>low(v)>=20));
  firstTight(()=>20,'ทั้งคู่ถึง 20 แต้ม');
  lowTotal();
 }else if(sport==='tabletennis'){
  add('narrow','ผลต่างหนึ่งเกม',full,'นับผลต่างหนึ่งเกม เช่น 3–2 หรือ 2–3 โดยไม่กำหนดจำนวนเกมล่วงหน้า',
    ({gap})=>gap===1);
  closeFinish();
  afterLoss();
  parts('down-two','พลิกชนะหลังตาม 0–2','นัดที่มีคะแนนครบ ฝ่ายชนะได้ 3 หรือ 4 เกม และฝ่ายที่เลือกแพ้สองเกมแรก',
    'ดูผลทั้งนัดหลังเสียสองเกมแรก รวมแมตช์ที่ชนะด้วย 3 หรือ 4 เกม',
    ({win,target},p)=>target>=3&&!won(p[0])&&!won(p[1])?win:null);
  closeStart();
  parts('ten-all','มีเกมที่ทั้งคู่ถึง 10 แต้ม',known,'มีอย่างน้อยหนึ่งเกมที่ทั้งสองฝ่ายได้ตั้งแต่ 10 แต้ม',
    (_,p)=>p.some(v=>low(v)>=10));
  firstTight(()=>10,'ทั้งคู่ถึง 10 แต้ม');
  parts('three-straight','ชนะสามเกมติด','นัดที่มีคะแนนครบและเล่นอย่างน้อย 3 เกม',
    'สามเกมติดต่อกันช่วงใดก็ได้ รวมกรณีชนะมากกว่าสามเกมติด',
    ({n},p)=>n>=3?p.some((v,i)=>i>=2&&won(v)&&won(p[i-1])&&won(p[i-2])):null);
 }else if(sport==='volleyball'){
  add('five','เล่นถึงเซตที่ห้า','นัดที่ฝ่ายชนะได้ 3 เซต','นับผล 3–2 และ 2–3 ตัดนัดที่จบเมื่อชนะเพียง 2 เซตออก',
    ({target,n})=>target===3?n===5:null);
  add('fifth-win','ชนะนัดที่เล่นห้าเซต','นัดที่จบ 3–2 หรือ 2–3','ฝ่ายที่เลือกชนะ 3–2 จากผลรวมเซต',
    ({n,win})=>n===5?win:null);
  parts('reverse-sweep','พลิกชนะหลังตาม 0–2','นัดที่ฝ่ายชนะได้ 3 เซต มีคะแนนครบและฝ่ายที่เลือกแพ้สองเซตแรก',
    'ฝ่ายที่เลือกชนะสามเซตถัดมาและจบ 3–2',
    ({win,target},p)=>target===3&&!won(p[0])&&!won(p[1])?win:null);
  parts('sweep-lead','ปิดนัด 3–0 เมื่อนำ 2–0','นัดที่ฝ่ายชนะได้ 3 เซต มีคะแนนครบและฝ่ายที่เลือกชนะสองเซตแรก',
    'ตรวจว่าปิดการแข่งขันได้ในเซตที่สาม',({target,n},p)=>target===3&&won(p[0])&&won(p[1])?n===3:null);
  parts('one-all','ชนะหลังเสมอ 1–1',known+'และแบ่งกันได้คนละเซตในสองเซตแรก',
    'ดูผลชนะทั้งนัดหลังจบสองเซตแรกที่เสมอกัน',({win},p)=>won(p[0])!==won(p[1])?win:null);
  closeStart();
  firstTight((i,target)=>indoorTarget(i,target)-1,'ถึง 24–24 หรือ 14–14 ในเซตตัดสิน');
  lowTotal();
 }else if(sport==='beachvolleyball'){
  fullThree();
  closeFinish();
  afterLoss();
  leadSweep();
  closeStart();
  parts('tight-third','ชนะเซตสามที่ห่าง 2 แต้ม','นัดที่มีคะแนนครบและเซตสามจบห่าง 2 แต้ม',
    'ตรวจว่าฝ่ายที่เลือกชนะเซตสาม รวมกรณีแข่งต่อเกิน 15 แต้ม',
    ({n},p)=>n===3&&margin(p[2])===2?won(p[2]):null);
  firstTight(i=>i===2?14:20,'ถึง 20–20 หรือ 14–14 ในเซตสาม');
  lowTotal();
 }else{
  add('narrow','จบห่างเฟรมเดียว','นัดที่เล่นมากกว่าหนึ่งเฟรม','นับผลต่างหนึ่งเฟรม เช่น 4–3 หรือ 3–4 ตัดนัดที่จบ 1–0 และ 0–1 ออก',
    ({gap,n})=>n>1?gap===1:null);
  closeFinish();
  add('whitewash','ชนะโดยไม่เสียเฟรม','นัดที่เล่นมากกว่าหนึ่งเฟรม','ฝ่ายที่เลือกได้ทุกเฟรมของนัดนั้น ตัดการแข่งขันเฟรมเดียวออก',
    ({n,lost})=>n>1?lost===0:null);
  add('long-win','ชนะนัดที่เล่นตั้งแต่ 9 เฟรม','นัดที่ผลรวมเฟรมทั้งสองฝ่ายตั้งแต่ 9 เฟรม',
    'วัดจากจำนวนเฟรมที่เล่นจริง เช่น 5–4 หรือ 6–3',({n,win})=>n>=9?win:null);
  parts('comeback','พลิกชนะหลังเสียเฟรมแรก','นัดหลายเฟรมที่มีคะแนนครบและแพ้เฟรมแรก',
    'ดูผลทั้งนัดของฝ่ายที่เลือกหลังตาม 0–1',({n,win},p)=>n>1&&!won(p[0])?win:null);
  parts('first-close','ชนะเฟรมแรกที่ห่างไม่เกิน 7 แต้ม',known+'และมีเฟรมที่จบห่าง 1–7 แต้ม',
    'ใช้เฟรมแรกที่เข้าเกณฑ์ของแต่ละนัด รวมการแข่งขันเฟรมเดียว',(_,p)=>{
     const t=p.find(v=>margin(v)<=7);
     return t?won(t):null;
    });
  parts('hundred','ทำอย่างน้อย 100 แต้มในเฟรมเดียว',known,'ฝ่ายที่เลือกทำคะแนนรวมในเฟรมใดเฟรมหนึ่งตั้งแต่ 100 แต้มขึ้นไป สกอร์เฟรมใช้ยืนยันเซ็นจูรีเบรกไม่ได้',
    (_,p)=>p.some(([a])=>a>=100));
  add('one-frame','ชนะนัดเฟรมเดียว','นัดที่จบ 1–0 หรือ 0–1',
    'ดูผลนัดที่ลงแข่งเพียงเฟรมเดียว รวมทุกประเภทการแข่งขัน',({n,win})=>n===1?win:null);
 }
 return list;
}
const api=Object.freeze({sports,rules});
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ResearchSituationsRacket=api;
})(globalThis);
