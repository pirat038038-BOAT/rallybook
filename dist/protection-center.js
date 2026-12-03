'use strict';
const $=id=>document.getElementById(id);
const common=['ต้องการเอาเงินที่เสียไปคืนหรือไม่','กำลังใช้เงินกู้ เงินฉุกเฉิน หรือเงินจำเป็นหรือไม่','รู้สึกว่าหยุดไม่ได้หรือไม่','กำลังคิดเพิ่มวงเงินหรือฝ่าฝืนข้อจำกัดหรือไม่'];
const phases={'ก่อน':['ถูกกระตุ้นด้วยโปรโมชั่นหรือกลัวพลาดโอกาสหรือไม่','มีความเครียด เหนื่อยล้า หรือดื่มแอลกอฮอล์หรือไม่'],'ระหว่าง':['กำลังเล่นเกินเวลาที่กำหนดหรือไม่','กำลังตัดสินใจอย่างเร่งรีบหรือไม่'],'หลัง':['อยากเล่นต่อหลังชนะหรือแพ้หรือไม่','กิจกรรมส่งผลกระทบต่อเงิน งาน หรือการพักผ่อนหรือไม่'],'ไม่ได้เดิมพัน':['กำลังได้รับสิ่งกระตุ้นหรือไม่','รู้สึกกดดันที่จะกลับไปเดิมพันหรือไม่']};
const storageKey='rallybook.protection.cooldown.v1';
let until=0, assessed=false, storageFailed=false;
function readCooldown(){try{const raw=localStorage.getItem(storageKey);if(raw===null)return 0;const n=Number(raw);if(!Number.isSafeInteger(n)||n<0)throw Error('invalid');return n;}catch{storageFailed=true;return 0;}}
function syncCooldown(){until=Math.max(until,readCooldown());}
function persistCooldown(){try{syncCooldown();localStorage.setItem(storageKey,String(until));}catch{storageFailed=true;}}
syncCooldown();
window.addEventListener('storage',e=>{if(e.key===storageKey||e.key===null){syncCooldown();if(until>Date.now())persistCooldown();renderStatus();}});

function renderQuestions(){const root=$('questions');root.replaceChildren();[...common,...phases[$('phase').value]].forEach((q,i)=>{const l=document.createElement('label');l.textContent=q+' ';const s=document.createElement('select');s.id='q'+i;s.required=true;[['','เลือกคำตอบ'],['yes','ใช่'],['no','ไม่'],['unknown','ไม่แน่ใจ']].forEach(([v,t])=>{const o=document.createElement('option');o.value=v;o.textContent=t;s.append(o)});l.append(s);root.append(l)});}
function renderStatus(){syncCooldown();const left=Math.max(0,until-Date.now());$('status').textContent=left?'อยู่ระหว่างพัก / หยุดกิจกรรม':assessed?'ทบทวนแล้ว — ไม่ใช่การอนุญาตให้เดิมพัน':'ยังไม่ได้ประเมิน';if(storageFailed)$('status').textContent+=' — ไม่สามารถยืนยันการบันทึกเวลาพักได้';$('remaining').textContent=left?'เวลาพักคงเหลือ '+Math.ceil(left/60000).toLocaleString('th-TH')+' นาที':until?'ครบเวลาพักแล้ว — สามารถขยายเวลาหยุดได้ ไม่จำเป็นต้องกลับไปเดิมพัน':'';}
function lock(hours,extend=false){syncCooldown();const now=Date.now();until=extend?Math.max(now,until)+hours*3600000:Math.max(until,now+hours*3600000);persistCooldown();renderStatus();}
$('stop').onclick=()=>lock(24);$('extend').onclick=()=>lock(24,true);
$('phase').onchange=()=>{assessed=false;renderQuestions();$('advice').textContent='';renderStatus()};
$('assessment').onsubmit=e=>{e.preventDefault();const a=Array.from($('questions').querySelectorAll('select'),s=>s.value);const urge=$('urge').valueAsNumber;if(a.some(x=>!x)||!Number.isInteger(urge)||urge<0||urge>10)return;assessed=true;if(a.slice(0,4).some(x=>x!=='no')||urge>=8){lock(24);$('advice').textContent='พบสัญญาณสำคัญ: หยุด ไม่เติมเงิน และติดต่อคนที่ไว้ใจ';}else if(a.some(x=>x!=='no')||urge>=4){lock(1);$('advice').textContent='พบความเสี่ยงหรือความไม่แน่ใจ: ออกจากสิ่งกระตุ้นและพัก';}else{$('advice').textContent='ยังไม่พบสัญญาณจากคำตอบที่ให้ไว้ แต่ไม่ได้หมายความว่าปลอดภัย เลือกไม่เดิมพันได้เสมอ';}renderStatus();};
function project(){const n=$('saving').valueAsNumber;const root=$('projection');root.replaceChildren();if(!Number.isFinite(n)||n<0||n>100000000)return;for(const [name,days] of [['1 วัน',1],['7 วัน',7],['14 วัน',14],['30 วัน',30],['90 วัน',90],['180 วัน',180],['1 ปี',365],['3 ปี',1095],['5 ปี',1825],['10 ปี',3650],['20 ปี',7300]]){const p=document.createElement('p');p.textContent=name+' : '+(n*days).toLocaleString('th-TH',{maximumFractionDigits:2})+' บาท';root.append(p)}}
$('saving').oninput=project;$('reset').onclick=()=>{for(const id of ['short','long','journal','urge'])$(id).value='';$('advice').textContent='';assessed=false;renderQuestions();renderStatus()};renderQuestions();renderStatus();project();setInterval(renderStatus,1000);
