/* Rev37 schema adapter; no network or persistent storage. */
(function(root,factory){const api=factory();if(typeof module==="object"&&module.exports)module.exports=api;else root.BettingStudioCore=api;})(typeof globalThis!=="undefined"?globalThis:this,function(){
"use strict";
const schemas={
 "MATCH DB":{headers:"Match ID|วันที่แข่งขัน|เวลาแข่งขัน|กีฬา|ประเทศ|ลีก / ทัวร์นาเมนต์|ดิวิชั่น / ถ้วย / รอบ|ชาย/หญิง/ผสม|เงินรางวัลรวม|สกุลเงินรางวัล|ทีม/ผู้เล่น A|ทีม/ผู้เล่น B|สถานะ Match|นาที LIVE|ช่วง LIVE|สกอร์ LIVE A|สกอร์ LIVE B|รายละเอียด Match / หมายเหตุ|สาเหตุผลจริง|หมายเหตุผลจริง|วันที่อัปเดต|เวลาอัปเดต|แหล่งข้อมูล|ตรวจสอบ Match|ช่วงผลจริงที่ต้องดู|คะแนนจริง A (ยืนยัน)|คะแนนจริง B (ยืนยัน)|สถานะผลจริง".split("|"),derived:[25,26,27],required:[0,3,10,11],key:r=>r[0]},
 "SCORE DB":{headers:["Match|Period Key","Match ID","ช่วงตัดสิน","คะแนนจริง A","คะแนนจริง B","สถานะผล","วันที่ผล","เวลาผล","สรุป/เหตุผลผลจริง","พร้อมตัดสิน","QA ผลจริง"],derived:[0,10],required:[1,2,5,9],key:r=>r[1]+"|"+r[2]},
 "BET DB":{headers:"Bet ID|Match ID|Web ID|กีฬา (อัตโนมัติ)|วันที่เดิมพัน|เวลาเดิมพัน|PRE / LIVE|นาทีที่เดิมพัน|ช่วงขณะเดิมพัน|สกอร์ A ขณะเดิมพัน|สกอร์ B ขณะเดิมพัน|บันทึกสถานการณ์ LIVE|ช่วงตัดสิน|ประเภทเดิมพัน|ตัวเลือกเดิมพัน|แฮนดิแคป / ไลน์|รูปแบบราคา|ราคาที่กรอก|ราคา Decimal|เงินเดิมพัน|สกุลเงิน|วิธีนับผล|สถานะบิล|คะแนนจริง A|คะแนนจริง B|คะแนนจำลอง A|คะแนนจำลอง B|กำไรจริง|กำไรจำลอง|ผลจริงสี|Bank ID (อัตโนมัติ)|หมายเหตุบิล|QA|สถานะผลจริง (สูตร)|ผลต่างกำไรจริง-จำลอง|ผลต่างคะแนนจริง|รวมคะแนนจริง|ผลต่างคะแนนจำลอง|รวมคะแนนจำลอง|Asian quarter split|จริง ครึ่งที่ 1|จริง ครึ่งที่ 2|จำลอง ครึ่งที่ 1|จำลอง ครึ่งที่ 2|ผล 1X2/DC จริง|ผล 1X2/DC จำลอง".split("|"),derived:[23,24,27,28,29,33,34,35,36,37,38,39,40,41,42,43,44,45],required:[0,1,12,13,14,18,19,20,21,22],key:r=>r[0]}
};
for(const [name,[headers,derived,required,refs]] of Object.entries({"BANK DB":["Bank ID|ธนาคาร|ชื่อเจ้าของบัญชี|เลขบัญชีปกปิด|ประเภทบัญชี|สกุลเงิน|สาขา|ที่อยู่สาขา|โทรศัพท์ธนาคาร|อีเมลธนาคาร|แอปธนาคาร|เว็บไซต์ธนาคาร|วันที่เปิดบัญชี|อีเมลผูกบัญชี|มือถือผูกบัญชี|Username ธนาคาร|Vault Ref: Password / PIN|KYC|ค่าธรรมเนียมรายปี|ยอดเริ่มต้น|เงินเข้า|เงินออก|ยอดคงเหลือ|หมายเหตุ",[20,21,22],[0],[]],"ATM DB":["Card ID|Bank ID|ประเภทบัตร|เลขท้ายบัตร 4 หลัก|วันที่สมัคร|หมดอายุ|ค่าธรรมเนียมรายปี|สกุลเงิน|สถานะบัตร|Vault Ref: PIN/CVV|หมายเหตุ|ตรวจ Bank ID",[11],[0,1],[[1,"BANK DB"]]],"CONTACT DB":["Contact ID|ชื่อผู้ติดต่อ|ชื่อในโทรศัพท์|เบอร์โทรศัพท์|บริษัท|ประเภทธุรกิจ|กลุ่มผู้ติดต่อ|รายละเอียด|E-mail|LINE|Facebook|WeChat|WhatsApp|TikTok|Instagram|YouTube|ที่อยู่|หมายเหตุ",[],[0],[]],"WEB DB":["Web ID|ชื่อเว็บไซต์|Website URL|ประเทศ|ประเภทเว็บไซต์|กลุ่มเว็บไซต์|รายละเอียดเว็บไซต์|ข้อดี|ข้อด้อย|Username|Vault Ref: Password|อีเมลสมัคร|มือถือสมัคร|สถานะ KYC|รองรับมือถือ/คอม|ค่าบริการรายเดือน|สกุลเงิน|เริ่มสมัคร|สิ้นสุดสมาชิก|ค่าสมาชิก|วิธีชำระเงิน|Contact ID|ช่องทางติดต่อ|Bank ID ผูก|ชื่อธนาคารอัตโนมัติ|ชื่อบัญชีอัตโนมัติ|เลขบัญชีปกปิดอัตโนมัติ|สาขาอัตโนมัติ|การตั้งค่า 2FA|Vault Ref: Recovery / 2FA|ลิงก์ความปลอดภัย|สถานะบัญชี|เงินเริ่มต้น|เงินเข้า|เงินออก|กำไรเดิมพันที่ตัดสิน|ยอดบัญชี|เงินบิลค้าง|ยอดพร้อมใช้งาน|หมายเหตุ",[24,25,26,27,33,34,35,36,37,38],[0],[[21,"CONTACT DB"],[23,"BANK DB"]]],"MEMBER DB":["Member ID|Web ID|เว็บไซต์ (เชื่อม)|ประเทศ|กลุ่มเว็บไซต์|รายละเอียดสมาชิก|วันที่สมัคร|Username|Vault Ref: Password|อีเมลสมัคร|อีเมลสำรอง|โทรศัพท์|ฟรี/เสียเงิน|ค่าสมาชิก|สกุลเงิน|เริ่มคิดเงิน|หมดอายุ|รอบสมาชิก|สถานะ Google 2FA|Vault Ref: 2FA/กู้คืน|Security Link|สถานะ KYC|ช่องทางฝาก|Bank ID|ชื่อบัญชีธนาคาร|เลขบัญชีปกปิด|สถานะสมาชิก|หมายเหตุ",[2,24,25],[0,1],[[1,"WEB DB"],[23,"BANK DB"]]],"FINANCE TX":["TX ID|วันที่ธุรกรรม|เวลาธุรกรรม|ประเภท|From Account ID|To Account ID|จำนวนเงิน|สกุลเงิน|ค่าธรรมเนียม|สถานะ|อ้างอิง|หมายเหตุ|ผลต่อบัญชีต้นทาง|ผลต่อบัญชีปลายทาง|QA",[12,13,14],[0,3,6,7,9],[]],"CRYPTO ACCOUNTS":["Crypto Account ID|Web ID|เว็บไซต์ / Exchange|ชื่อแอป|Username|Vault Ref: Password|Email|Phone|วันที่สมัคร|KYC|สถานะ Google 2FA|Vault Ref: 2FA / Recovery|Bank ID|ชื่อบัญชีธนาคาร|เลขบัญชีปกปิด|หมายเหตุ",[13,14],[0],[[1,"WEB DB"],[12,"BANK DB"]]],"CRYPTO WALLET":["Wallet ID|Crypto Account ID|Exchange|เหรียญ|เครือข่าย|Wallet Address (Public)|ยอดเริ่มต้น|ยอดฝาก/รับ|ยอดถอน/ส่งรวม Fee|ยอดคงเหลือเหรียญ|ราคาต่อเหรียญสมมติ|มูลค่าประมาณ|สกุลเงินอ้างอิง|หมายเหตุ",[2,7,8,9,11],[0,1,3],[[1,"CRYPTO ACCOUNTS"]]],"CRYPTO TX":["Crypto TX ID|วันที่|เวลา|Wallet ID|ประเภท|จำนวนเหรียญ|ค่าธรรมเนียมเหรียญ|สถานะ|TX Hash (ตัวอย่าง)|หมายเหตุ|ผลสุทธิเป็นเหรียญ",[10],[0,3,4,5,7],[[3,"CRYPTO WALLET"]]],"SIM SCORE":["Scenario ID|Match ID|ช่วงตัดสิน|จำลอง A|จำลอง B|รวมจำลองไหม?|รายละเอียดสมมติ|วันที่ปรับ|เวลา|QA",[9],[0,1,2,3,4],[[1,"MATCH DB"]]]})){schemas[name]={headers:headers.split("|"),derived,required,refs,key:r=>r[0]};}
const norm=x=>String(x??"").replace(/^\uFEFF/,"").trim().replace(/\s+/g," ").toLowerCase();
const val=x=>String(x??"").trim(), present=x=>val(x)!=="", num=x=>present(x)&&Number.isFinite(Number(x)), score=x=>num(x)&&Number.isSafeInteger(Number(x))&&Number(x)>=0, same=(a,b)=>norm(a)===norm(b);
function empty(){return Object.fromEntries(Object.keys(schemas).map(k=>[k,[]]));}
function parseCSV(input){let rows=[],row=[],field="",quoted=false,closed=false;const s=input.replace(/^\uFEFF/,"");for(let i=0;i<s.length;i++){const c=s[i];if(quoted){if(c==='"'){if(s[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}if(c==='"'&&!field&&!closed){quoted=true;continue;}if(c===","||c==="\n"||c==="\r"){row.push(field);field="";closed=false;if(c!==","){rows.push(row);row=[];if(c==="\r"&&s[i+1]==="\n")i++;}continue;}if(closed||c==='"')throw Error("Malformed CSV quotes");field+=c;}if(quoted)throw Error("Unclosed CSV quotes");if(field||row.length||closed){row.push(field);rows.push(row);}return rows;}
function csv(rows){return "\uFEFF"+rows.map(r=>r.map(v=>{let s=String(v??"");if(/^\s*[=+@-]/.test(s)&&!/^[-+]?\d+(?:\.\d+)?$/.test(s.trim()))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}).join(",")).join("\r\n")+"\r\n";}
function headerMap(table,rows){const sc=schemas[table];if(!sc)throw Error("Unknown table");for(let i=0;i<Math.min(rows.length,30);i++){const h=rows[i].map(norm),map=sc.headers.map(x=>h.indexOf(norm(x)));if(sc.required.every(j=>map[j]>=0)){if(h.filter(Boolean).length!==new Set(h.filter(Boolean)).size)throw Error("Duplicate column headers");return {i,map};}}throw Error("ไม่พบหัวคอลัมน์ที่จำเป็นใน 30 แถวแรก — ใช้ Template หรือเลือกชีตให้ตรง");}
function preview(table,rows,db){const sc=schemas[table],{i,map}=headerMap(table,rows);if(rows.length-i-1>10000)throw Error("เกิน 10,000 แถวต่อไฟล์");const keys=new Set(db[table].map(r=>norm(sc.key(r)))),matches=new Set(db["MATCH DB"].map(r=>norm(r[0])));let output=[];for(let n=i+1;n<rows.length;n++){const src=rows[n];if(!src.some(present))continue;const r=map.map((j,k)=>sc.derived.includes(k)||j<0?"":val(src[j]));if(!r.some(present))continue;if(table==="MATCH DB"&&!present(r[0])&&r.every((v,j)=>!present(v)||(j===24&&same(v,"FT"))))continue;let reason="",status="READY",key=sc.key(r);
if(sc.required.some(j=>!present(r[j])))reason="Required field missing";
else if(table==="MATCH DB"&&(r[0].includes("|")||[r[15],r[16]].some(v=>present(v)&&!score(v))))reason="Invalid Match ID";
else if(["SCORE DB","BET DB"].includes(table)&&!matches.has(norm(r[1])))reason="Unknown Match ID — import MATCH DB first";
else if(table==="SCORE DB"&&(r[2].includes("|")||[r[3],r[4]].some(v=>present(v)&&!score(v))||(same(r[5],"FINAL")&&same(r[9],"OK")&&(!score(r[3])||!score(r[4])))))reason="Invalid period / score";
else if(table==="BET DB"&&(!num(r[18])||Number(r[18])<=1||!num(r[19])||Number(r[19])<=0||!["full","remaining"].includes(norm(r[21]))||[r[9],r[10],r[25],r[26]].some(v=>present(v)&&!score(v))))reason="Invalid Decimal odds / stake / score / scoring rule";
else if((sc.refs||[]).some(([i,t])=>present(r[i])&&!db[t].some(x=>same(x[0],r[i]))))reason="Unknown referenced ID — import parent first";
else if(table==="SIM SCORE"&&(!score(r[3])||!score(r[4])))reason="Invalid scenario score";
else if(table==="FINANCE TX"&&(!num(r[6])||Number(r[6])<=0||present(r[8])&&(!num(r[8])||Number(r[8])<0)))reason="Invalid amount/fee";
else if(table==="CRYPTO TX"&&(!num(r[5])||Number(r[5])<=0||present(r[6])&&(!num(r[6])||Number(r[6])<0)))reason="Invalid quantity/fee";
if(reason)status="ERROR";else if(keys.has(norm(key))){status="DUPLICATE";reason="Append only — existing ID retained";}else keys.add(norm(key));output.push({row:n+1,key,status,reason,data:r});}return output;}
function append(table,rows,db){const next={...db,[table]:db[table].slice()},sc=schemas[table],keys=new Set(next[table].map(r=>norm(sc.key(r))));for(const x of rows)if(x.status==="READY"){const k=norm(sc.key(x.data));if(!keys.has(k)){next[table].push(x.data.slice());keys.add(k);}}return next;}
function finalScore(db,id,period){const rows=db["SCORE DB"].filter(r=>same(r[1],id)&&same(r[2],period));if(rows.length!==1)return {status:rows.length?"DUPLICATE":"WAITING"};const r=rows[0];if(!same(r[5],"FINAL")||!same(r[9],"OK"))return {status:"WAITING"};if(!score(r[3])||!score(r[4]))return {status:"CHECK"};return {status:"FINAL",a:Number(r[3]),b:Number(r[4])};}
function profit(r,a,b){if(!score(a)||!score(b)||!num(r[18])||Number(r[18])<=1||!num(r[19])||Number(r[19])<=0||!["full","remaining"].includes(norm(r[21]))||!same(r[22],"ACTIVE")&&!same(r[22],"SETTLED"))return null;let d=Number(a)-Number(b),t=Number(a)+Number(b);if(same(r[21],"REMAINING")){if(!score(r[9])||!score(r[10])||Number(a)<Number(r[9])||Number(b)<Number(r[10]))return null;d-=Number(r[9])-Number(r[10]);t-=Number(r[9])+Number(r[10]);}
const market=val(r[13]).toUpperCase(),pick=({O:"OVER",U:"UNDER"}[val(r[14]).toUpperCase()]||val(r[14]).toUpperCase()),stake=Number(r[19]),win=stake*(Number(r[18])-1),grade=x=>x>0?win:x<0?-stake:0;
if(market==="1X2"){if(!["A","B","1","2","X"].includes(pick))return null;return ((["A","1"].includes(pick)&&d>0)||(["B","2"].includes(pick)&&d<0)||(pick==="X"&&d===0))?win:-stake;}
if(["DC","1X","X2","12"].includes(market)){const p=market==="DC"?pick:market;if(!["1X","X2","12"].includes(p))return null;return (p==="1X"&&d>=0||p==="X2"&&d<=0||p==="12"&&d!==0)?win:-stake;}
if(!["AH","OU"].includes(market)||!num(r[15])||!Number.isInteger(Number(r[15])*4))return null;const l=Number(r[15]),q=Math.abs(l*4)%2===1?.25:0;let v;if(market==="AH"){if(!["A","B","1","2"].includes(pick))return null;v=(["A","1"].includes(pick)?d:-d)+l;}else{if(!["OVER","UNDER"].includes(pick))return null;v=pick==="OVER"?t-l:l-t;}return (grade(v-q)+grade(v+q))/2;}
function ledger(db,r){const f=finalScore(db,r[1],r[12]);return {status:f.status,actual:f.status==="FINAL"?profit(r,f.a,f.b):null,sim:profit(r,r[25],r[26]),a:f.a,b:f.b};}

function grade(r,a,b){const p=profit(r,a,b);if(p===null||!Number.isFinite(p))return "";const unit=r.slice();unit[18]="2";unit[19]="1";return ({"1":"WIN","-1":"LOSE","0":"PUSH","0.5":"HALF WIN","-0.5":"HALF LOSE"})[String(profit(unit,a,b))]||"CHECK";}
function scoreReview(db,id,period){
 const matches=db["MATCH DB"].filter(m=>same(m[0],id));if(matches.length!==1)throw Error("Select unique Match ID");
 const m=matches[0],f=finalScore(db,id,period),sr=db["SCORE DB"].filter(r=>same(r[1],id)&&same(r[2],period));
 const live=sr.length===1&&same(sr[0][5],"LIVE")&&score(sr[0][3])&&score(sr[0][4])?{a:Number(sr[0][3]),b:Number(sr[0][4]),source:"SCORE DB"}:sr.length===0&&same(m[12],"LIVE")&&same(m[14],period)&&score(m[15])&&score(m[16])?{a:Number(m[15]),b:Number(m[16]),source:"MATCH DB"}:null;
 return {match:m,final:f,live,rows:db["BET DB"].filter(r=>same(r[1],id)&&same(r[12],period)).map(r=>{const x=ledger(db,r);return {id:r[0],web:r[2],market:r[13],pick:r[14],line:r[15],rule:r[21],startA:r[9],startB:r[10],status:r[22],currency:r[20],a:x.a??null,b:x.b??null,actual:x.actual,actualGrade:x.actual===null?"":grade(r,x.a,x.b),simA:r[25],simB:r[26],sim:x.sim,simGrade:x.sim===null?"":grade(r,r[25],r[26]),liveIfEnd:live&&same(m[12],"LIVE")?profit(r,live.a,live.b):null,difference:x.actual===null||x.sim===null?null:x.actual-x.sim};})};
}
function scoreUpdate(db,{id,period,mode,a,b,date="",time="",minute="",correction=false,reason=""}){
 const state=scoreReview(db,id,period),m=state.match,p=val(period).toUpperCase(),note=val(reason);
 if(!p||p.length>80||p.includes("|")||!["live","sim","final"].includes(mode)||![a,b].every(v=>/^\d{1,7}$/.test(val(v))&&score(v))||note.length>500||val(minute).length>80)throw Error("Invalid mode, period or integer score");
 a=String(Number(a));b=String(Number(b));
 const current=db["SCORE DB"].filter(r=>same(r[1],id)&&same(r[2],p));
 if(current.length>1)throw Error("Duplicate SCORE DB period; resolve before updating");
 const old=current[0],done=old&&same(old[5],"FINAL")&&same(old[9],"OK"),terminal=["CANCELLED","WALKOVER","WITHDRAWN","RETIRED","ABANDONED"].some(s=>same(m[12],s));
 if(mode!=="sim"&&terminal)throw Error("Exceptional match status; review manually");
 if(mode==="live"&&(old&&same(old[5],"FINAL")||same(m[12],"FINAL")))throw Error("Confirmed score cannot be replaced by LIVE");
 if(mode==="final"&&done&&(!correction||!note))throw Error("Confirmed result correction requires explicit confirmation and reason");
 if(mode!=="sim"&&state.live&&(Number(a)<state.live.a||Number(b)<state.live.b)&&(!correction||!note))throw Error("Score below current LIVE requires correction and reason");
 if(mode==="sim"&&state.live&&!same(m[12],"FINAL")&&(Number(a)<state.live.a||Number(b)<state.live.b))throw Error("Projected score must not be below current score of the same period");
 let next={...db},changed=0;
 if(mode==="sim"){
  next["BET DB"]=db["BET DB"].map(r=>{if(!same(r[1],id)||!same(r[12],p))return r;if(!["ACTIVE","SETTLED","PENDING"].some(s=>same(r[22],s)))return r;const v=r.slice();v[25]=a;v[26]=b;if(v[25]!==r[25]||v[26]!==r[26])changed++;return v;});
  if(!changed)throw Error("No eligible changed BET DB scores");
 }else{
  if(!old&&db["SCORE DB"].length>=10000)throw Error("SCORE DB capacity");
  const r=old?old.slice():Array(schemas["SCORE DB"].headers.length).fill("");
  Object.assign(r,{1:m[0],2:old?old[2]:p,3:a,4:b,5:mode==="final"?"FINAL":"LIVE",6:val(date),7:val(time),8:note||"Manual "+mode,9:mode==="final"?"OK":"PENDING"});
  next["SCORE DB"]=old?db["SCORE DB"].map(x=>x===old?r:x):[...db["SCORE DB"],r];
  if(mode==="live"||p==="FT"){
   const v=m.slice();if(mode==="live")Object.assign(v,{12:"LIVE",13:val(minute),14:p,15:a,16:b,20:val(date),21:val(time)});else Object.assign(v,{12:"FINAL",20:val(date),21:val(time)});
   next["MATCH DB"]=db["MATCH DB"].map(x=>x===m?v:x);
  }
  changed=1;
 }
 return {next,changed,before:state,after:scoreReview(next,m[0],p),description:mode+" "+m[0]+" | "+p+" | "+(old?old[3]+":"+old[4]+" "+old[5]+" → ":"")+a+":"+b+(note?" | "+note:"")};
}


/* Explicit score scenarios: same match and period, independent rows, no write. */
function databaseScenarios(db,id,period,values){
 const s=scoreReview(db,id,period);
 if(!Array.isArray(values)||![15,30].includes(values.length)||!values.every(x=>Array.isArray(x)&&x.length===2&&x.every(v=>/^\d{1,7}$/.test(val(v))&&score(v))))throw Error("Use 15 or 30 integer A:B scores");
 const linked=db["BET DB"].filter(r=>same(r[1],id)&&same(r[12],period)),groups=new Map();
 for(const r of linked){const currency=val(r[20]).toUpperCase();if(!/^[A-Z]{3}$/.test(currency))continue;const g=groups.get(currency)||[];g.push(r);groups.set(currency,g);}
 return values.flatMap(([a,b],i)=>[...groups].map(([currency,rows])=>{
  const belowLive=!!s.live&&same(s.match[12],"LIVE")&&(Number(a)<s.live.a||Number(b)<s.live.b),eligible=rows.filter(r=>["ACTIVE","SETTLED"].some(v=>same(r[22],v)));
  let sim=0,actual=0,delta=0,simReady=0,actualReady=0,paired=0;
  for(const r of eligible){const x=belowLive?null:profit(r,a,b),y=s.final.status==="FINAL"?profit(r,s.final.a,s.final.b):null,okX=x!==null&&Number.isFinite(x),okY=y!==null&&Number.isFinite(y);if(okX){sim+=x;simReady++;}if(okY){actual+=y;actualReady++;}if(okX&&okY){delta+=y-x;paired++;}}
  return {scenario:i+1,a:Number(a),b:Number(b),currency,count:eligible.length,excluded:rows.length-eligible.length,simReady,actualReady,paired,sim:simReady?sim:null,actual:actualReady?actual:null,delta:paired?delta:null,status:belowLive?"BELOW LIVE":!eligible.length?"NO ELIGIBLE":simReady===eligible.length?"READY":"PARTIAL"};
 }));
}


/* Point-in-time score observations. Retain computed totals as recorded, not
 * recalculated using later bills, odds or score corrections. */
function scoreEvent(update,choice){
 const s=update.after,groups=new Map();
 for(const r of s.rows){
  const currency=val(r.currency).toUpperCase();if(!/^[A-Z]{3}$/.test(currency)||!["ACTIVE","SETTLED"].some(v=>same(r.status,v)))continue;
  const g=groups.get(currency)||{currency,count:0,simN:0,liveN:0,actualN:0,sim:0,live:0,actual:0};g.count++;
  for(const [k,v] of [["sim",r.sim],["live",r.liveIfEnd],["actual",r.actual]])if(Number.isFinite(v)){g[k]+=v;g[k+"N"]++;}
  groups.set(currency,g);
 }
 const totals=[...groups.values()].map(g=>{for(const k of ["sim","live","actual"])if(!g[k+"N"]||!Number.isFinite(g[k]))g[k]=null;return g;});
 return {v:1,matchStatus:val(s.match[12]).toUpperCase(),id:s.match[0],period:val(choice.period).toUpperCase(),mode:choice.mode,source:choice.source||"MANUAL",a:Number(choice.a),b:Number(choice.b),minute:val(choice.minute),reason:val(choice.reason),correction:choice.correction===true,changed:update.changed,live:s.live&&same(s.match[12],"LIVE")?[s.live.a,s.live.b]:null,final:s.final.status==="FINAL"?[s.final.a,s.final.b]:null,totals};
}
function scoreHistory(log,id,period){
 const out=[],pair=v=>v===null||Array.isArray(v)&&v.length===2&&v.every(n=>typeof n==="number"&&score(n)),count=n=>Number.isInteger(n)&&n>=0&&n<=10000;
 for(const r of log){
  if(!Array.isArray(r)||r[1]!=="DB SCORE EVENT"||typeof r[2]!=="string"||r[2].length>2000000||typeof r[0]!=="string"||!Number.isFinite(Date.parse(r[0])))continue;
  try{const e=JSON.parse(r[2]);if(e.v!==1||typeof e.id!=="string"||typeof e.period!=="string"||(id!==null&&!same(e.id,id))||(period!==null&&!same(e.period,period))||!["live","sim","final","pending"].includes(e.mode)||!pair([e.a,e.b])||!pair(e.live)||!pair(e.final)||typeof e.minute!=="string"||e.minute.length>80||typeof e.reason!=="string"||e.reason.length>500||typeof e.correction!=="boolean"||!count(e.changed)||!Array.isArray(e.totals)||e.totals.length>10000)continue;
   const seen=new Set();if(e.totals.some(g=>!g||!/^[A-Z]{3}$/.test(g.currency)||seen.has(g.currency)||!seen.add(g.currency)||!count(g.count)||!g.count||["sim","live","actual"].some(k=>!count(g[k+"N"])||g[k+"N"]>g.count||!(g[k]===null||typeof g[k]==="number"&&Number.isFinite(g[k]))||g[k+"N"]===0&&g[k]!==null)))continue;
   out.push({...e,utc:new Date(r[0]).toISOString()});
  }catch{}
 }
 return out.reverse();
}


/* Read-only indexed database monitoring; one currency per report. */

/* Historical manual simulation entries, not reconstructed from current BET DB.
 * Status at recording is local evidence only, never proof of official kickoff. */
function simulationVersions(db,log,id,period){
 return simulationVersionsFromEvents(db,scoreHistory(log,id,period),id,period);
}
function simulationVersionsFromEvents(db,events,id,period){
 const m=db["MATCH DB"].filter(r=>same(r[0],id));
 const exceptional=["CANCELLED","CANCELED","RETIRED","WALKOVER","WITHDRAWN","ABANDONED","POSTPONED"];
 const result=m.length===1&&!exceptional.some(x=>same(m[0][12],x))?finalScore(db,id,period):{status:"CHECK"};
 const actual=result.status==="FINAL"?[result.a,result.b]:null;
 // Any retained observed result (including unconfirmed source result) is
 // a conservative barrier against calling a later entry pre/live-result.
 const evidence=events.filter(e=>e.mode==="final"||e.mode==="pending"||e.final!==null).map(e=>e.utc).sort()[0]||null;
 const liveEvidence=events.filter(e=>e.mode==="live"||e.live!==null).map(e=>e.utc).sort()[0]||null;
 const rows=[];let previous=null;
 for(const e of events){
  if(e.mode!=="sim")continue;
  const status=typeof e.matchStatus==="string"?e.matchStatus:"";
  let phase="UNKNOWN";
  if(e.final!==null||status==="FINAL"||evidence&&e.utc>evidence)phase="RESULT KNOWN";
  else if(evidence&&e.utc===evidence)phase="UNKNOWN";
  else if(exceptional.includes(status))phase="EXCEPTION";
  else if(status==="LIVE"||e.live!==null)phase="LIVE STATUS";
  else if(["UPCOMING","CONFIRMED"].includes(status)&&(!liveEvidence||e.utc<liveEvidence))phase="PRE STATUS";
  const sim=[e.a,e.b],errorA=actual?actual[0]-sim[0]:null,errorB=actual?actual[1]-sim[1]:null;
  rows.push({version:rows.length+1,utc:e.utc,phase,recordedStatus:status||"LEGACY / UNKNOWN",minute:e.minute,sim,live:e.live,actual,changeA:previous?sim[0]-previous[0]:null,changeB:previous?sim[1]-previous[1]:null,errorA,errorB,absoluteError:actual?Math.abs(errorA)+Math.abs(errorB):null,exact:actual?errorA===0&&errorB===0:null});
  previous=sim;
 }
 const summary=["PRE STATUS","LIVE STATUS","RESULT KNOWN","UNKNOWN","EXCEPTION"].map(phase=>{
  const group=rows.filter(r=>r.phase===phase),ready=group.filter(r=>r.actual!==null),exact=ready.filter(r=>r.exact).length;
  return {phase,versions:group.length,compared:ready.length,exact,exactPct:ready.length?100*exact/ready.length:null,mae:ready.length?ready.reduce((n,r)=>n+r.absoluteError,0)/ready.length:null};
 });
 return {rows,summary,actual,actualStatus:result.status};
}


/* Historical descriptive QA across matches. One observation per match/period/
 * phase; no mixing of sports, leagues or periods in error aggregates. */
function simulationHistoryReport(db,log,filters={}){
 const {by="month",pick="first",sport="",league="",period="",phase="",from="",to=""}=filters;
 const phases=["PRE STATUS","LIVE STATUS","RESULT KNOWN","UNKNOWN","EXCEPTION"];
 const validDate=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 if(!["day","week","month","year"].includes(by)||!["first","latest"].includes(pick)||phase&&!phases.includes(phase)||from&&!validDate(from)||to&&!validDate(to)||from&&to&&from>to)throw Error("Invalid history filters");
 const bucket=d=>{if(!validDate(d))return "UNKNOWN DATE";if(by==="day")return d;if(by==="month")return d.slice(0,7);if(by==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);};
 const key=(id,p)=>JSON.stringify([norm(id),norm(p)]),matches=new Map(),scores=new Map(),events=new Map();
 for(const m of db["MATCH DB"]){const k=norm(m[0]);matches.set(k,matches.has(k)?null:m);}
 for(const r of db["SCORE DB"]){const k=key(r[1],r[2]),g=scores.get(k)||[];g.push(r);scores.set(k,g);}
 for(const e of scoreHistory(log,null,null)){const k=key(e.id,e.period),g=events.get(k)||[];g.push(e);events.set(k,g);}
 const rows=[],groups=new Map();let excludedIdentity=0;
 for(const [k,es] of events){
  if(!es.some(e=>e.mode==="sim"))continue;
  const m=matches.get(norm(es[0].id));if(!m){excludedIdentity++;continue;}
  const p=val(es[0].period).toUpperCase(),d=val(m[1]);if(!p||sport&&!same(m[3],sport)||league&&!same(m[5],league)||period&&!same(p,period)||from&&(!validDate(d)||d<from)||to&&(!validDate(d)||d>to))continue;
  const v=simulationVersionsFromEvents({"MATCH DB":[m],"SCORE DB":scores.get(k)||[]},es,m[0],p);
  const selected=new Map(),counts=new Map();
  for(const r of v.rows){if(phase&&r.phase!==phase)continue;counts.set(r.phase,(counts.get(r.phase)||0)+1);const old=selected.get(r.phase);if(!old||(pick==="first"?r.utc<old.utc:r.utc>=old.utc))selected.set(r.phase,r);}
  for(const [ph,r] of selected){
   const row={...r,id:m[0],date:validDate(d)?d:"UNKNOWN DATE",sport:val(m[3])||"UNKNOWN SPORT",league:val(m[5])||"UNKNOWN LEAGUE",period:p,bucket:bucket(d),versions:counts.get(ph)};
   rows.push(row);const gk=JSON.stringify([row.bucket,norm(row.sport),norm(row.league),norm(p),ph]),g=groups.get(gk)||{bucket:row.bucket,sport:row.sport,league:row.league,period:p,phase:ph,observations:0,versions:0,compared:0,exact:0,absA:0,absB:0,biasA:0,biasB:0};
   g.observations++;g.versions+=row.versions;if(r.actual!==null){g.compared++;g.exact+=Number(r.exact);g.absA+=Math.abs(r.errorA);g.absB+=Math.abs(r.errorB);g.biasA+=r.errorA;g.biasB+=r.errorB;}groups.set(gk,g);
  }
 }
 const cmp=(a,b)=>a.bucket.localeCompare(b.bucket)||a.sport.localeCompare(b.sport)||a.league.localeCompare(b.league)||a.period.localeCompare(b.period)||a.phase.localeCompare(b.phase);
 const summary=[...groups.values()].map(g=>({...g,coverage:100*g.compared/g.observations,exactPct:g.compared?100*g.exact/g.compared:null,maeA:g.compared?g.absA/g.compared:null,maeB:g.compared?g.absB/g.compared:null,maeSum:g.compared?(g.absA+g.absB)/g.compared:null,meanErrorA:g.compared?g.biasA/g.compared:null,meanErrorB:g.compared?g.biasB/g.compared:null})).sort(cmp);
 return {by,pick,rows:rows.sort((a,b)=>cmp(a,b)||a.id.localeCompare(b.id)),summary,excludedIdentity};
}

function databaseMonitor(db,filters={}){
 const {currency="THB",sport="",league="",web="",status="",period="",from="",to="",query=""}=filters,cur=val(currency).toUpperCase();
 const dateOK=d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 if(!/^[A-Z]{3}$/.test(cur)||from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to)throw Error("Invalid currency or match date range");
 const matches=new Map(),scores=new Map(),bets=new Map(),periods=new Map();
 const key=(id,p)=>JSON.stringify([norm(id),norm(p)]);
 const addPeriod=(id,p)=>{if(!val(p))return;const k=norm(id),ps=periods.get(k)||new Map();ps.set(norm(p),val(p).toUpperCase());periods.set(k,ps);};
 for(const m of db["MATCH DB"]){const k=norm(m[0]);matches.set(k,matches.has(k)?null:m);}
 for(const r of db["SCORE DB"]){const k=key(r[1],r[2]);scores.set(k,scores.has(k)?null:r);addPeriod(r[1],r[2]);}
 for(const r of db["BET DB"]){if(!same(r[20],cur)||web&&!same(r[2],web))continue;const k=key(r[1],r[12]),g=bets.get(k)||[];g.push(r);bets.set(k,g);addPeriod(r[1],r[12]);}
 const rows=[],matchIds=new Set(),statusCounts=Object.create(null),days=new Map();
 const fresh=()=>({bills:0,eligible:0,excluded:0,simReady:0,actualReady:0,liveReady:0,staleSim:0,paired:0,sim:0,actual:0,live:0,pairedSim:0,pairedActual:0});
 const total=fresh();
 const add=(g,k,v)=>{if(Number.isFinite(v)){g[k]+=v;g[k+"Ready"]++;}};
 const finish=g=>({...g,sim:g.simReady?g.sim:null,actual:g.actualReady?g.actual:null,live:g.liveReady?g.live:null,pairedSim:g.paired?g.pairedSim:null,pairedActual:g.paired?g.pairedActual:null,delta:g.paired?g.pairedActual-g.pairedSim:null});
 const accumulate=(target,g)=>{for(const k of Object.keys(target))target[k]+=g[k];};
 for(const [id,m] of matches){
  if(!m||sport&&!same(m[3],sport)||league&&!same(m[5],league)||status&&!same(m[12],status)||from&&(!dateOK(m[1])||m[1]<from)||to&&(!dateOK(m[1])||m[1]>to)||query&&![m[0],m[10],m[11],m[5]].some(v=>norm(v).includes(norm(query))))continue;
  const ps=period?[[norm(period),val(period).toUpperCase()]]:[...(periods.get(id)||new Map([[norm(m[24]||"FT"),val(m[24]||"FT").toUpperCase()]]))];
  for(const [p,display] of ps){
   const k=key(id,p),rs=bets.get(k)||[];if(web&&!rs.length)continue;
   const sr=scores.get(k),confirmed=sr&&same(sr[5],"FINAL")&&same(sr[9],"OK")&&score(sr[3])&&score(sr[4]);
   const live=same(m[12],"LIVE")&&(sr&&same(sr[5],"LIVE")&&score(sr[3])&&score(sr[4])?[Number(sr[3]),Number(sr[4])]:!scores.has(k)&&same(m[14],p)&&score(m[15])&&score(m[16])?[Number(m[15]),Number(m[16])]:null);
   const actual=confirmed?[Number(sr[3]),Number(sr[4])]:null,g=fresh(),projections=new Map();let missingProjection=0;g.bills=rs.length;
   for(const r of rs){if(!["ACTIVE","SETTLED"].some(v=>same(r[22],v))){g.excluded++;continue;}g.eligible++;if(score(r[25])&&score(r[26])){const pair=[Number(r[25]),Number(r[26])];projections.set(JSON.stringify(pair),pair);}else missingProjection++;
    const stale=live&&score(r[25])&&score(r[26])&&(Number(r[25])<live[0]||Number(r[26])<live[1]);if(stale)g.staleSim++;
    const x=stale?null:profit(r,r[25],r[26]),y=actual?profit(r,...actual):null,z=live?profit(r,...live):null;
    add(g,"sim",x);add(g,"actual",y);add(g,"live",z);if(Number.isFinite(x)&&Number.isFinite(y)){g.paired++;g.pairedSim+=x;g.pairedActual+=y;}
   }
   const qa=scores.has(k)&&!sr?"DUPLICATE SCORE":actual?"FINAL + OK":sr&&same(sr[5],"FINAL")?"FINAL PENDING":live?"LIVE":"WAITING";
   rows.push({id:m[0],date:m[1],time:m[2],sport:m[3],league:m[5],a:m[10],b:m[11],status:val(m[12]).toUpperCase()||"UNKNOWN",period:display,liveScore:live,final:actual,qa,projection:projections.size===1?[...projections.values()][0]:null,projectionCount:projections.size,missingProjection,...finish(g)});
   if(!matchIds.has(id)){matchIds.add(id);const st=val(m[12]).toUpperCase()||"UNKNOWN";statusCounts[st]=(statusCounts[st]||0)+1;}
   accumulate(total,g);const d=dateOK(m[1])?m[1]:"UNKNOWN DATE",dg=days.get(d)||fresh();accumulate(dg,g);days.set(d,dg);
  }
 }
 rows.sort((a,b)=>a.date.localeCompare(b.date)||a.time.localeCompare(b.time)||a.id.localeCompare(b.id)||a.period.localeCompare(b.period));
 return {currency:cur,rows,matches:matchIds.size,statusCounts,total:finish(total),days:[...days].sort(([a],[b])=>a.localeCompare(b)).map(([date,g])=>({date,...finish(g)}))};
}


/* Record accepted source score rows, including corrections, never promote QA. */
function sourceScoreEvents(before,after){
 const key=r=>JSON.stringify([norm(r[1]),norm(r[2])]),old=new Map(before["SCORE DB"].map(r=>[key(r),r])),matches=new Map(after["MATCH DB"].map(m=>[norm(m[0]),m])),bets=new Map();
 for(const r of after["BET DB"]){const k=JSON.stringify([norm(r[1]),norm(r[12])]),g=bets.get(k)||[];g.push(r);bets.set(k,g);}
 const events=[];
 for(const r of after["SCORE DB"]){
  const k=key(r),prev=old.get(k),m=matches.get(norm(r[1]));
  if(!m||!/^RB:/.test(m[0])||!/^Rallybook:/.test(m[22])||!norm(r[8]).startsWith(norm(m[22])+" ·")||!same(r[5],"FINAL")||!same(r[9],"PENDING")||!score(r[3])||!score(r[4])||prev&&[3,4,5,9].every(i=>same(prev[i],r[i])))continue;
  const scoped={"MATCH DB":[m],"SCORE DB":[r],"BET DB":bets.get(k)||[]},s=scoreReview(scoped,m[0],r[2]);
  events.push(scoreEvent({after:s,changed:1},{period:r[2],mode:"pending",source:"RALLYBOOK SOURCE",a:r[3],b:r[4],reason:"Source result pending manual QA",correction:!!prev}));
 }
 return events;
}


/* Aggregate the same filtered monitor rows without re-counting match periods as matches.
 * Paired results are calculated only on the common ready cohort. */
function monitorGroups(report,by="month"){
 if(!["day","week","month","year","sport","league"].includes(by)||!report||!Array.isArray(report.rows))throw Error("Invalid monitoring group");
 const dateOK=d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 function periodKey(d){if(!dateOK(d))return "UNKNOWN DATE";if(by==="day")return d;if(by==="month")return d.slice(0,7);if(by==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);}
 const groups=new Map(),counts=["bills","eligible","excluded","simReady","actualReady","liveReady","staleSim","paired"],money=["sim","actual","live","pairedSim","pairedActual"];
 for(const r of report.rows){
  const label=by==="sport"?r.sport||"(unknown sport)":by==="league"?(r.sport||"(unknown sport)")+" / "+(r.league||"(unknown league)"):periodKey(r.date),k=by==="league"?JSON.stringify([norm(r.sport),norm(r.league)]):norm(label);
  let g=groups.get(k);if(!g){g={label,ids:new Set(),finals:new Set(),liveMatches:new Set(),upcoming:new Set(),periods:0,...Object.fromEntries([...counts,...money].map(k=>[k,0]))};groups.set(k,g);}
  const id=norm(r.id);g.ids.add(id);if(r.status==="FINAL")g.finals.add(id);if(r.status==="LIVE")g.liveMatches.add(id);if(r.status==="UPCOMING")g.upcoming.add(id);g.periods++;
  for(const k of counts)g[k]+=r[k];for(const k of money)if(Number.isFinite(r[k]))g[k]+=r[k];
 }
 const chronological=["day","week","month","year"].includes(by),rows=[...groups.values()].sort((a,b)=>a.label.localeCompare(b.label)),out=[];let cumSim=0,cumActual=0,cumPaired=0;
 for(const g of rows){
  const {ids,finals,liveMatches,upcoming,...v}=g;
  const pairedSim=g.paired?g.pairedSim:null,pairedActual=g.paired?g.pairedActual:null;
  const dated=chronological&&g.label!=="UNKNOWN DATE";
  if(dated&&g.paired){cumSim+=g.pairedSim;cumActual+=g.pairedActual;cumPaired+=g.paired;}
  out.push({...v,matches:ids.size,finalMatches:finals.size,liveMatches:liveMatches.size,upcomingMatches:upcoming.size,sim:g.simReady?g.sim:null,actual:g.actualReady?g.actual:null,live:g.liveReady?g.live:null,pairedSim,pairedActual,delta:g.paired?pairedActual-pairedSim:null,simCoverage:g.eligible?100*g.simReady/g.eligible:null,actualCoverage:g.eligible?100*g.actualReady/g.eligible:null,pairedCoverage:g.eligible?100*g.paired/g.eligible:null,cumulativePaired:dated?cumPaired:null,cumulativeSim:dated&&cumPaired?cumSim:null,cumulativeActual:dated&&cumPaired?cumActual:null,cumulativeDelta:dated&&cumPaired?cumActual-cumSim:null});
 }
 return {by,currency:report.currency,rows:out};
}


/* Descriptive QA of current stored scores; not a prospective forecast evaluation.
 * One observation per match/period, and never aggregate unlike sports/periods. */
function scoreQuality(report,by="sport"){
 if(!report||!Array.isArray(report.rows)||!["sport","league"].includes(by))throw Error("Invalid score quality report");
 const groups=new Map(),rows=[];
 for(const r of report.rows){
  const status=!r.eligible?"NO ELIGIBLE":r.qa==="DUPLICATE SCORE"?"DUPLICATE FINAL":!r.final?"WAITING FINAL":r.staleSim?"STALE SIM":r.projectionCount>1?"MULTIPLE SIM":r.missingProjection||!r.projection?"MISSING SIM":"READY";
  const ready=status==="READY",a=ready?r.final[0]-r.projection[0]:null,b=ready?r.final[1]-r.projection[1]:null;
  const row={id:r.id,date:r.date,sport:r.sport,league:r.league,period:r.period,eligible:r.eligible,missing:r.missingProjection,distinct:r.projectionCount,sim:r.projection,final:r.final,status,errorA:a,errorB:b,totalError:ready?a+b:null,marginError:ready?a-b:null,exact:ready?a===0&&b===0:null};
  rows.push(row);
  const k=JSON.stringify([norm(r.sport),by==="league"?norm(r.league):"",norm(r.period)]),g=groups.get(k)||{sport:r.sport||"(unknown sport)",league:by==="league"?r.league||"(unknown league)":"",period:r.period,count:0,ready:0,exact:0,absA:0,absB:0,absTotal:0,absMargin:0,biasA:0,biasB:0};
  g.count++;if(ready){g.ready++;g.exact+=Number(row.exact);g.absA+=Math.abs(a);g.absB+=Math.abs(b);g.absTotal+=Math.abs(a+b);g.absMargin+=Math.abs(a-b);g.biasA+=a;g.biasB+=b;}groups.set(k,g);
 }
 const summary=[...groups.values()].map(g=>({...g,coverage:g.count?100*g.ready/g.count:null,exactPct:g.ready?100*g.exact/g.ready:null,maeA:g.ready?g.absA/g.ready:null,maeB:g.ready?g.absB/g.ready:null,maeTotal:g.ready?g.absTotal/g.ready:null,maeMargin:g.ready?g.absMargin/g.ready:null,meanErrorA:g.ready?g.biasA/g.ready:null,meanErrorB:g.ready?g.biasB/g.ready:null})).sort((a,b)=>a.sport.localeCompare(b.sport)||a.league.localeCompare(b.league)||a.period.localeCompare(b.period));
 return {rows,summary,currency:report.currency};
}


/* Read-only structural QA. No credential values or row contents in findings. */

/* Read-only cross-period score QA. Never infer missing periods or change a result.
 * FT/period units and competition rules are not explicitly stored in Rev37:
 * all cross-period findings are advisory, not settlement decisions. */
function periodQuality(db){
 const out=[],matches=new Map(),periods=new Map(),sportMap={
  football:"football","ฟุตบอล":"football",basketball:"basketball","บาสเกตบอล":"basketball","บาสเก็ตบอล":"basketball",
  tennis:"tennis","เทนนิส":"tennis",volleyball:"volleyball","วอลเลย์บอล":"volleyball",
  badminton:"badminton","แบดมินตัน":"badminton","แบตมินตัน":"badminton"};
 for(const m of db["MATCH DB"]){if(!Array.isArray(m)||m.length!==schemas["MATCH DB"].headers.length)continue;const k=norm(m[0]);if(k)matches.set(k,matches.has(k)?null:m);}
 for(const [i,r] of db["SCORE DB"].entries()){
  if(!Array.isArray(r)||r.length!==schemas["SCORE DB"].headers.length)continue;
  const k=norm(r[1]),p=val(r[2]).toUpperCase();if(!matches.get(k)||!p)continue;
  if(!periods.has(k))periods.set(k,new Map());const group=periods.get(k);
  group.set(p,group.has(p)?null:{r,i});
 }
 const pair=e=>e&&same(e.r[5],"FINAL")&&same(e.r[9],"OK")&&score(e.r[3])&&score(e.r[4])?[Number(e.r[3]),Number(e.r[4])]:null;
 const differs=(a,b)=>a[0]!==b[0]||a[1]!==b[1],below=(a,b)=>a[0]<b[0]||a[1]<b[1],sum=ps=>ps.reduce((s,p)=>[s[0]+p[0],s[1]+p[1]],[0,0]);
 const flag=(e,code,field)=>out.push({row:e.i,code,field});
 for(const [id,g] of periods){
  const m=matches.get(id),sport=sportMap[norm(m[3])];
  if(!sport||["CANCELLED","CANCELED","WALKOVER","WITHDRAWN","RETIRED","ABANDONED","POSTPONED"].some(x=>same(m[12],x)))continue;
  const ft=g.get("FT"),f=pair(ft);
  if(sport==="football"){
   const ht=pair(g.get("HT")),h1=pair(g.get("1H")),h2=pair(g.get("2H"));
   if(ht&&h1&&differs(ht,h1))flag(g.get("1H"),"HT / 1H CONFLICT","HT / 1H");
   if(f){
    const first=ht&&h1&&differs(ht,h1)?null:ht||h1;
    if(first&&below(f,first)||h2&&below(f,h2))flag(ft,"FT BELOW HALF SCORE","FT / HT / 1H / 2H");
    else if(first&&h2&&differs(f,sum([first,h2])))flag(ft,"FOOTBALL PERIOD SUM REVIEW","FT / 1H / 2H");
   }
  }else if(sport==="basketball"&&f){
   const qs=["Q1","Q2","Q3","Q4"].map(p=>pair(g.get(p)));
   if(qs.every(Boolean)){
    const reg=sum(qs),ot=pair(g.get("OT"));
    if(below(f,reg))flag(ft,"FT BELOW QUARTER SUM","FT / Q1–Q4");
    else if(ot&&differs(f,sum([reg,ot])))flag(ft,"BASKETBALL OT SUM REVIEW","FT / Q1–Q4 / OT");
    else if(!ot&&differs(f,reg))flag(ft,"BASKETBALL EXTRA SCORE REVIEW","FT / Q1–Q4 / OT");
   }
  }else if(["tennis","volleyball","badminton"].includes(sport)){
   const limit=sport==="badminton"?3:5,sets=[];
   for(let n=1;n<=limit;n++){const e=g.get("SET"+n),p=pair(e);if(p){sets.push({n,p});if(p[0]===p[1])flag(e,"FINAL SET TIED REVIEW","SET"+n);}}
   // Only inspect a plausible set-count FT, never treat game/point totals as sets.
   if(f&&f[0]+f[1]>0&&f[0]+f[1]<=limit&&sets.length===f[0]+f[1]&&sets.every((s,i)=>s.n===i+1&&s.p[0]!==s.p[1])){
    const tally=sum(sets.map(s=>s.p[0]>s.p[1]?[1,0]:[0,1]));
    if(differs(f,tally))flag(ft,"SET TALLY REVIEW","FT / SET1–SET"+limit);
   }
  }
 }
 return out;
}


/* Read-only cross-table score readiness; exact match/period, no inferred results. */
function scoreLinkQuality(db){
 const out=[],matches=new Map(),scores=new Map();
 const key=(id,p)=>JSON.stringify([norm(id),norm(p)]);
 const valid=(t,r)=>Array.isArray(r)&&r.length===schemas[t].headers.length;
 const add=(t,i,code,field)=>out.push({table:t,row:i,code,field});
 const unique=(map,k,v)=>map.set(k,map.has(k)?null:v);
 const pair=(r,a,b)=>score(r[a])&&score(r[b])?[Number(r[a]),Number(r[b])]:null;
 const below=(a,b)=>a[0]<b[0]||a[1]<b[1];
 for(const r of db["MATCH DB"])if(valid("MATCH DB",r)&&present(r[0]))unique(matches,norm(r[0]),r);
 for(const r of db["SCORE DB"])if(valid("SCORE DB",r)&&present(r[1])&&present(r[2]))unique(scores,key(r[1],r[2]),r);
 const final=r=>r&&same(r[5],"FINAL")&&same(r[9],"OK")&&pair(r,3,4);
 const current=(m,p)=>{
  if(!same(m[12],"LIVE"))return null;
  const k=key(m[0],p),r=scores.get(k);
  if(scores.has(k))return r&&same(r[5],"LIVE")?pair(r,3,4):null;
  return same(m[14],p)?pair(m,15,16):null;
 };
 db["MATCH DB"].forEach((m,i)=>{
  if(!valid("MATCH DB",m)||matches.get(norm(m[0]))!==m)return;
  if(same(m[12],"FINAL")&&present(m[24])){
   const k=key(m[0],m[24]),r=scores.get(k);
   if(!scores.has(k))add("MATCH DB",i,"EXPECTED FINAL PERIOD MISSING","Expected result period");
   else if(!r)add("MATCH DB",i,"EXPECTED FINAL PERIOD AMBIGUOUS","Expected result period");
   else if(!final(r))add("MATCH DB",i,"EXPECTED FINAL NOT CONFIRMED","Expected result period");
  }
  if(same(m[12],"LIVE")&&present(m[14])){
   const k=key(m[0],m[14]),r=scores.get(k),a=pair(m,15,16),b=r&&same(r[5],"LIVE")?pair(r,3,4):null;
   if(a&&b&&(a[0]!==b[0]||a[1]!==b[1]))add("MATCH DB",i,"LIVE SOURCES DIFFER","LIVE period / score");
   if(r&&same(r[5],"FINAL"))add("MATCH DB",i,"LIVE PERIOD ALREADY FINAL REVIEW","LIVE period / score");
  }
 });
 db["BET DB"].forEach((r,i)=>{
  if(!valid("BET DB",r)||!["ACTIVE","SETTLED"].some(s=>same(r[22],s)))return;
  const m=matches.get(norm(r[1]));if(!m||!present(r[12]))return;
  const p=pair(r,25,26),live=current(m,r[12]);
  if(present(r[25])!==present(r[26]))add("BET DB",i,"SIM SCORE PAIR INCOMPLETE","Simulated A / B");
  if(p&&live&&below(p,live))add("BET DB",i,"STORED SIM BELOW LIVE REVIEW","Simulated A / B");
 });
 db["SIM SCORE"].forEach((r,i)=>{
  if(!valid("SIM SCORE",r)||!present(r[2]))return;
  const m=matches.get(norm(r[1]));if(!m)return;
  const p=pair(r,3,4),live=current(m,r[2]);
  if(p&&live&&below(p,live))add("SIM SCORE",i,"SCENARIO BELOW LIVE REVIEW","Simulated A / B");
 });
 return out;
}

function databaseQuality(db){
 const names=Object.keys(schemas),indexes=new Map(),findings=[],summary=[],bad=new Map();
 for(const t of names){
  const sc=schemas[t],rows=db[t];if(!Array.isArray(rows))throw Error("Missing database table "+t);
  const keys=new Map();for(const r of rows){if(!Array.isArray(r)||r.length!==sc.headers.length)continue;const k=norm(sc.key(r));if(k)keys.set(k,(keys.get(k)||0)+1);}indexes.set(t,keys);bad.set(t,new Set());
 }
 const add=(t,i,code,severity,field)=>{findings.push({table:t,row:i+1,code,severity,field});bad.get(t).add(i);};
 const refs=(t,id)=>indexes.get(t).get(norm(id))||0;
 const currency=v=>/^[A-Z]{3}$/.test(val(v).toUpperCase());
 const nonnegative=v=>num(v)&&Number(v)>=0;
 const positive=v=>num(v)&&Number(v)>0;
 const dateOK=v=>{const d=val(v);return /^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;};
 const accountCount=id=>refs("BANK DB",id)+refs("WEB DB",id);
 const scoreLinks=scoreLinkQuality(db);
 for(const t of names){const sc=schemas[t];db[t].forEach((r,i)=>{
  const mark=(code,field,severity="ERROR")=>add(t,i,code,severity,field);
  if(!Array.isArray(r)||r.length!==sc.headers.length){mark("ROW WIDTH","Row");return;}
  for(const j of sc.required)if(!present(r[j]))mark("REQUIRED MISSING",sc.headers[j]);
  if(indexes.get(t).get(norm(sc.key(r)))>1)mark("DUPLICATE KEY","ID / period");
  const link=(j,target,required=false)=>{if(!present(r[j])){if(required)mark("REFERENCE MISSING",sc.headers[j]);return;}const n=refs(target,r[j]);if(n!==1)mark(n?"REFERENCE AMBIGUOUS":"REFERENCE NOT FOUND",sc.headers[j]);};
  for(const [j,target] of sc.refs||[])link(j,target);
  if(t==="SCORE DB"||t==="BET DB")link(1,"MATCH DB",true);
  if(t==="BET DB")link(2,"WEB DB");
  if(t==="MATCH DB"){if(present(r[1])&&!dateOK(r[1]))mark("INVALID ISO DATE",sc.headers[1],"WARN");if(r[0].includes("|"))mark("INVALID KEY",sc.headers[0]);for(const j of [15,16])if(present(r[j])&&!score(r[j]))mark("INVALID SCORE",sc.headers[j]);if(same(r[12],"LIVE")&&(!present(r[14])||!score(r[15])||!score(r[16])))mark("LIVE SNAPSHOT INCOMPLETE","LIVE period / score","WARN");}
  if(t==="SCORE DB"){if(val(r[2]).includes("|"))mark("INVALID PERIOD",sc.headers[2]);for(const j of [3,4])if(present(r[j])&&!score(r[j]))mark("INVALID SCORE",sc.headers[j]);if(same(r[5],"FINAL")&&same(r[9],"OK")&&(!score(r[3])||!score(r[4])))mark("CONFIRMED SCORE INCOMPLETE","Final score");if(same(r[5],"FINAL")&&!same(r[9],"OK"))mark("FINAL AWAITING QA","QA","WARN");}
  if(t==="BET DB"){if(!positive(r[18])||Number(r[18])<=1)mark("INVALID DECIMAL",sc.headers[18]);if(!positive(r[19]))mark("INVALID STAKE",sc.headers[19]);if(!currency(r[20]))mark("INVALID CURRENCY",sc.headers[20]);if(!["full","remaining"].includes(norm(r[21])))mark("INVALID SCORING RULE",sc.headers[21]);for(const j of [9,10,25,26])if(present(r[j])&&!score(r[j]))mark("INVALID SCORE",sc.headers[j]);if(same(r[21],"REMAINING")&&(!score(r[9])||!score(r[10])))mark("START SCORE MISSING","Start score");}
  if(t==="BANK DB"||t==="WEB DB"){const j=t==="BANK DB"?5:16,k=t==="BANK DB"?19:32;if(!currency(r[j]))mark("INVALID CURRENCY",sc.headers[j]);if(!nonnegative(r[k]))mark("OPENING BALANCE INVALID",sc.headers[k]);if(same(r[0],"EXT")||accountCount(r[0])>1)mark("ACCOUNT ID CONFLICT",sc.headers[0]);}
  if(t==="FINANCE TX"){for(const j of [4,5])if(!same(r[j],"EXT")&&accountCount(r[j])!==1)mark("ACCOUNT REFERENCE INVALID",sc.headers[j]);if(same(r[4],r[5]))mark("SAME ACCOUNT","From / To");if(!positive(r[6]))mark("INVALID AMOUNT",sc.headers[6]);if(present(r[8])&&!nonnegative(r[8]))mark("INVALID FEE",sc.headers[8]);if(!currency(r[7]))mark("INVALID CURRENCY",sc.headers[7]);}
  if(t==="CRYPTO WALLET"&&!nonnegative(r[6]))mark("INVALID OPENING QUANTITY",sc.headers[6]);
  if(t==="CRYPTO TX"){if(!positive(r[5]))mark("INVALID QUANTITY",sc.headers[5]);if(present(r[6])&&!nonnegative(r[6]))mark("INVALID FEE",sc.headers[6]);}
  if(t==="SIM SCORE")for(const j of [3,4])if(!score(r[j]))mark("INVALID SCORE",sc.headers[j]);
 });if(t==="SCORE DB")for(const x of periodQuality(db))add(t,x.row,x.code,"WARN",x.field);for(const x of scoreLinks)if(x.table===t)add(t,x.row,x.code,"WARN",x.field);const list=findings.filter(x=>x.table===t),n=db[t].length;summary.push({table:t,rows:n,flagged:bad.get(t).size,clean:n-bad.get(t).size,errors:list.filter(x=>x.severity==="ERROR").length,warnings:list.filter(x=>x.severity==="WARN").length,cleanPct:n?100*(n-bad.get(t).size)/n:null});}
 return {summary,findings,totalRows:summary.reduce((n,r)=>n+r.rows,0),flagged:summary.reduce((n,r)=>n+r.flagged,0)};
}


/* Aggregate-only QA checkpoints, retained in the existing encrypted audit log. */
function qualityCheckpoint(report,source="MANUAL"){
 if(!["MANUAL","IMPORT"].includes(source)||!report||!Array.isArray(report.summary))throw Error("Invalid QA checkpoint");
 const tables=report.summary.map(r=>[r.table,r.rows,r.flagged,r.errors,r.warnings]);
 const event={v:1,source,tables};
 if(!validQualityCheckpoint(event))throw Error("Invalid QA counts");
 return event;
}
function validQualityCheckpoint(e){
 const names=Object.keys(schemas),count=n=>Number.isSafeInteger(n)&&n>=0&&n<=1000000;
 return !!e&&e.v===1&&["MANUAL","IMPORT"].includes(e.source)&&Array.isArray(e.tables)&&e.tables.length===names.length&&e.tables.every((r,i)=>Array.isArray(r)&&r.length===5&&r[0]===names[i]&&r.slice(1).every(count)&&r[1]<=10000&&r[2]<=r[1]&&r[3]+r[4]>=r[2]&&(r[2]>0||r[3]+r[4]===0));
}
function qualityHistory(log,{table="ALL",period="day",from="",to=""}={}){
 if(!["ALL",...Object.keys(schemas)].includes(table)||!["day","week","month","year"].includes(period))throw Error("Invalid QA history scope");
 const dateOK=d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 if(from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to)throw Error("Invalid date range");
 const bucket=d=>{if(period==="day")return d;if(period==="month")return d.slice(0,7);if(period==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);};
 const groups=new Map();let accepted=0;
 for(const r of log){
  if(!Array.isArray(r)||r[1]!=="DB QUALITY CHECKPOINT"||typeof r[2]!=="string"||r[2].length>10000||!Number.isFinite(Date.parse(r[0])))continue;
  try{const e=JSON.parse(r[2]);if(!validQualityCheckpoint(e))continue;const utc=new Date(r[0]).toISOString(),d=new Date(Date.parse(utc)+7*3600000).toISOString().slice(0,10);if(from&&d<from||to&&d>to)continue;accepted++;
   const k=bucket(d),old=groups.get(k),tot=e.tables.filter(t=>table==="ALL"||t[0]===table).reduce((a,t)=>a.map((n,i)=>n+t[i+1]),[0,0,0,0]);
   const [rows,flagged,errors,warnings]=tot,g={period:k,date:d,utc,source:e.source,rows,flagged,errors,warnings,clean:rows-flagged,cleanPct:rows?100*(rows-flagged)/rows:null,scans:(old?.scans||0)+1};
   if(!old||utc>old.utc)groups.set(k,g);else old.scans++;
  }catch{}
 }
 const rows=[...groups.values()].sort((a,b)=>a.period.localeCompare(b.period));return {table,period,accepted,rows:rows.map((r,i)=>({...r,flaggedChange:i?r.flagged-rows[i-1].flagged:null,qualityChange:i&&r.cleanPct!==null&&rows[i-1].cleanPct!==null?r.cleanPct-rows[i-1].cleanPct:null}))};
}


/* Explicit issue lifecycle. Row numbers are not identities; ambiguous keys are
 * intentionally untrackable until resolved. No raw cell values in history. */
function issueIdentity(db,issue){
 const sc=schemas[issue.table],rows=db[issue.table];if(!sc||!Array.isArray(rows))return null;
 const r=rows[issue.row-1];if(!Array.isArray(r)||r.length!==sc.headers.length)return null;
 const k=norm(sc.key(r));if(!k||k.length>2000||sc.required.some(j=>!present(r[j])&&(j===0||issue.table==="SCORE DB"&&[1,2].includes(j))))return null;
 return rows.filter(x=>Array.isArray(x)&&x.length===sc.headers.length&&norm(sc.key(x))===k).length===1?k:null;
}
function validateIssues(input){
 if(input===undefined)return [];
 if(!Array.isArray(input)||input.length>2000)throw Error("Invalid QA issue capacity");
 const ids=new Set(),keys=new Set(),s=(v,n)=>typeof v==="string"&&v.length<=n,utc=v=>s(v,30)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
 return input.map(x=>{
  if(!x||!s(x.id,90)||!/^QA-[A-Za-z0-9-]+$/.test(x.id)||ids.has(x.id)||!Object.hasOwn(schemas,x.table)||!s(x.key,2000)||!x.key||norm(x.key)!==x.key||!s(x.code,100)||!x.code||!s(x.field,200)||!x.field||!["ERROR","WARN"].includes(x.severity)||!Array.isArray(x.events)||!x.events.length||x.events.length>100)throw Error("Invalid QA issue");
  const k=JSON.stringify([x.table,x.key,x.code,x.field]);if(keys.has(k))throw Error("Duplicate QA issue");keys.add(k);ids.add(x.id);
  let previous="",status="";
  const events=x.events.map(e=>{if(!e||!utc(e.utc)||e.utc<previous||!s(e.cause,500)||!s(e.action,500)||!e.cause.trim()||!e.action.trim()||!["OPEN","CLOSED"].includes(e.status)||e.status===status||!status&&e.status!=="OPEN")throw Error("Invalid QA issue history");previous=e.utc;status=e.status;return {utc:e.utc,status:e.status,cause:e.cause,action:e.action};});
  return {id:x.id,table:x.table,key:x.key,code:x.code,field:x.field,severity:x.severity,events,...(x.capa===undefined?{}:{capa:validateCapa(x.capa,events)})};
 });
}
function issueReview(db,input,report=databaseQuality(db)){
 const issues=validateIssues(input),maps=new Map(),findings=new Map();
 for(const t of Object.keys(schemas)){const sc=schemas[t],m=new Map();db[t].forEach((r,i)=>{if(Array.isArray(r)&&r.length===sc.headers.length){const k=norm(sc.key(r));if(k)m.set(k,m.has(k)?null:i+1);}});maps.set(t,m);}
 for(const f of report.findings){const k=JSON.stringify([f.table,f.row,f.code,f.field]);findings.set(k,true);}
 return issues.map(x=>{const row=maps.get(x.table).get(x.key),present=Number.isInteger(row),detected=present&&findings.has(JSON.stringify([x.table,row,x.code,x.field]));return {...x,status:x.events.at(-1).status,row:present?row:null,verification:!present?"IDENTITY UNRESOLVED":detected?"DETECTED":"NOT DETECTED"};});
}
function registerIssue(db,input,finding,{id,utc,cause,action}){
 const report=databaseQuality(db),f=report.findings.find(x=>x.table===finding.table&&x.row===finding.row&&x.code===finding.code&&x.field===finding.field&&x.severity===finding.severity);
 if(!f)throw Error("Finding changed; scan again");
 const key=issueIdentity(db,f);if(!key)throw Error("Issue requires unique stable row key");
 return validateIssues([...validateIssues(input),{id,table:f.table,key,code:f.code,field:f.field,severity:f.severity,events:[{utc,status:"OPEN",cause,action}]}]);
}
function transitionIssue(db,input,id,status,{utc,cause,action}){
 const rows=issueReview(db,input),r=rows.find(x=>x.id===id);
 if(!r||status===r.status||status==="CLOSED"&&r.verification!=="NOT DETECTED"||status==="OPEN"&&r.verification!=="DETECTED"||!["OPEN","CLOSED"].includes(status))throw Error("QA verification does not permit this transition");
 return validateIssues(rows.map(x=>x.id===id?{...x,events:[...x.events,{utc,status,cause,action}]}:x));
}


/* Local website account directory. Never accepts or returns website passwords.
 * PM: references are opaque labels for a separate password manager. */
const webAccountFields={"WEB DB":{user:9,ref:10,email:11,phone:12,bank:23,kyc:13,active:31,mfa:28},"MEMBER DB":{user:7,ref:8,email:9,backup:10,phone:11,bank:23,kyc:21,active:26,mfa:18}};
const verifyChannels=["EMAIL","RECOVERY EMAIL","PHONE","IDENTITY","BANK","MFA"];
const verifyStatuses=["UNKNOWN","NOT VERIFIED","PENDING","VERIFIED","FAILED","EXPIRED","NOT REQUIRED"];
const webIdOK=x=>typeof x==="string"&&/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(x);
const pmRefOK=x=>typeof x==="string"&&/^PM:[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(x);
function webAccountUpdate(db,input){
 const {table,id,webId="",name="",username="",reference="",email="",backupEmail="",phone="",bankId="",clearReference=false}=input||{},f=webAccountFields[table];
 if(!f||!webIdOK(id)||typeof clearReference!=="boolean"||![[name,100],[username,200],[email,254],[backupEmail,254],[phone,40],[bankId,80],[reference,83]].every(([x,n])=>typeof x==="string"&&x.length<=n))throw Error("Invalid account metadata");
 if(reference&&!pmRefOK(reference)||reference&&clearReference)throw Error("Use an opaque PM: item reference, not a password");
 const emailOK=x=>!x||/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(x),phoneOK=x=>!x||/^\+?[0-9 ()-]{5,40}$/.test(x)&&x.replace(/\D/g,"").length>=5&&x.replace(/\D/g,"").length<=15;
 if(!emailOK(email)||!emailOK(backupEmail)||!phoneOK(phone)||table==="WEB DB"&&backupEmail)throw Error("Invalid email / phone");
 const rows=db[table],found=rows.filter(r=>same(r[0],id));if(found.length>1)throw Error("Ambiguous account ID");
 const old=found[0],r=old?old.slice():Array(schemas[table].headers.length).fill("");
 if(!old&&rows.length>=10000)throw Error("Account capacity exceeded");
 if(table==="MEMBER DB"){
  if(!webIdOK(webId)||db["WEB DB"].filter(x=>same(x[0],webId)).length!==1)throw Error("Select unique parent website");
  if(old&&!same(old[1],webId))throw Error("Existing website association cannot be changed here");
  r[1]=db["WEB DB"].find(x=>same(x[0],webId))[0];
 }else{
  if(!name.trim())throw Error("Website name required");r[1]=name.trim();
 }
 if(bankId&&(!webIdOK(bankId)||db["BANK DB"].filter(x=>same(x[0],bankId)).length!==1))throw Error("Select unique bank account");
 r[0]=old?old[0]:id;r[f.user]=username.trim();r[f.email]=email.trim();r[f.phone]=phone.trim();r[f.bank]=bankId?db["BANK DB"].find(x=>same(x[0],bankId))[0]:"";
 if(f.backup!==undefined)r[f.backup]=backupEmail.trim();
 if(reference||clearReference)r[f.ref]=reference;
 return {...db,[table]:old?rows.map(x=>x===old?r:x):[...rows,r]};
}
function webVerificationHistory(log){
 const out=[];
 for(const r of log){
  if(!Array.isArray(r)||r[1]!=="WEB ACCOUNT VERIFICATION"||typeof r[2]!=="string"||r[2].length>1000||typeof r[0]!=="string"||!Number.isFinite(Date.parse(r[0])))continue;
  try{const e=JSON.parse(r[2]);if(e.v!==1||!Object.hasOwn(webAccountFields,e.table)||!webIdOK(e.id))continue;
   if(e.channel==="ALL"&&e.status==="RESET"||verifyChannels.includes(e.channel)&&verifyStatuses.includes(e.status))out.push({table:e.table,id:e.id,channel:e.channel,status:e.status,utc:new Date(r[0]).toISOString()});
  }catch{}
 }
 return out; // existing audit order is newest first
}
function websiteDirectory(db,log=[]){
 const histories=new Map(),resets=new Map(),key=(t,id)=>JSON.stringify([t,norm(id)]),counts=new Map(),webs=new Map(),banks=new Map();
 const count=(m,k,r)=>m.set(k,m.has(k)?null:r);
 for(const r of db["WEB DB"])count(webs,norm(r[0]),r);
 for(const r of db["BANK DB"])count(banks,norm(r[0]),r);
 for(const t of Object.keys(webAccountFields))for(const r of db[t]){const k=key(t,r[0]);counts.set(k,(counts.get(k)||0)+1);}
 for(const e of webVerificationHistory(log)){
  const k=key(e.table,e.id);if(resets.has(k))continue;
  if(e.channel==="ALL"){resets.set(k,e.utc);continue;}
  const m=histories.get(k)||new Map();if(!m.has(e.channel))m.set(e.channel,e);histories.set(k,m);
 }
 const masked=v=>!present(v)?"—":"••••••",rows=[];
 for(const [table,f] of Object.entries(webAccountFields))for(const r of db[table]){
  const k=key(table,r[0]),w=table==="WEB DB"?r:webs.get(norm(r[1])),bank=present(r[f.bank])?banks.get(norm(r[f.bank])):null;
  const valid=webIdOK(r[0])&&counts.get(k)===1&&!!w&&(table!=="WEB DB"||webs.get(norm(r[0]))===r);
  const linked={"EMAIL":present(r[f.email]),"RECOVERY EMAIL":f.backup!==undefined&&present(r[f.backup]),"PHONE":present(r[f.phone]),"IDENTITY":true,"BANK":!!bank,"MFA":true};
  const channels=verifyChannels.filter(x=>x!=="RECOVERY EMAIL"||f.backup!==undefined).map(channel=>{
   const e=valid?histories.get(k)?.get(channel):null;
   return {channel,linked:linked[channel],status:!valid?"UNKNOWN":e?.status==="VERIFIED"&&!linked[channel]?"LINK REVIEW":e?.status||"UNKNOWN",utc:e?.utc||null};
  });
  rows.push({table,id:r[0],webId:table==="WEB DB"?r[0]:r[1],website:w?val(w[1]):"UNKNOWN / AMBIGUOUS",valid,username:masked(r[f.user]),email:masked(r[f.email]),backupEmail:f.backup===undefined?"—":masked(r[f.backup]),phone:masked(r[f.phone]),bankId:bank?bank[0]:"—",bankLink:present(r[f.bank])?(bank?"LINKED":"REVIEW"):"NOT LINKED",passwordRef:pmRefOK(r[f.ref])?"PM LINKED":present(r[f.ref])?"LEGACY REF / REVIEW":"NOT LINKED",channels,resetUTC:resets.get(k)||null});
 }
 return rows;
}
function websiteVerificationEvent(db,log,{table,id,channel,status}){
 const r=websiteDirectory(db,log).find(x=>x.table===table&&same(x.id,id)),c=r?.channels.find(x=>x.channel===channel);
 if(!r?.valid||!c||!verifyStatuses.includes(status)||status==="VERIFIED"&&!c.linked)throw Error("Account / verification link requires review");
 return {v:1,table,id:r.id,channel,status};
}


/* Issue lifecycle reporting uses retained events and Thai calendar dates.
 * Backlog is reconstructed, not inferred from current row verification. */
function issueMonitoring(input,{table="ALL",severity="ALL",period="day",from="",to="",asOf}={}){
 const issues=validateIssues(input),dateOK=d=>typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;
 if(!["ALL",...Object.keys(schemas)].includes(table)||!["ALL","ERROR","WARN"].includes(severity)||!["day","week","month","year"].includes(period)||!dateOK(asOf)||from&&!dateOK(from)||to&&!dateOK(to)||from&&to&&from>to||to&&to>asOf||from&&from>asOf)throw Error("Invalid issue monitoring scope");
 const end=to||asOf,thai=utc=>new Date(Date.parse(utc)+7*3600000).toISOString().slice(0,10),days=(a,b)=>Math.round((Date.parse(b+"T00:00:00Z")-Date.parse(a+"T00:00:00Z"))/86400000);
 function key(d){if(period==="day")return d;if(period==="month")return d.slice(0,7);if(period==="year")return d.slice(0,4);const x=new Date(d+"T00:00:00Z");x.setUTCDate(x.getUTCDate()-(x.getUTCDay()+6)%7);return x.toISOString().slice(0,10);}
 const groups=new Map(),rows=[],pareto=new Map();let opening=0;
 for(const x of issues){
  if(table!=="ALL"&&x.table!==table||severity!=="ALL"&&x.severity!==severity)continue;
  const events=x.events.map(e=>({...e,date:thai(e.utc)})).filter(e=>e.date<=end);if(!events.length)continue;
  for(const [i,e] of events.entries()){
   const action=e.status==="CLOSED"?"closed":i===0?"opened":"reopened",delta=action==="closed"?-1:1;
   if(from&&e.date<from){opening+=delta;continue;}
   const k=key(e.date),g=groups.get(k)||{period:k,opened:0,closed:0,reopened:0};g[action]++;groups.set(k,g);
  }
  const last=events.at(-1),start=events.filter(e=>e.status==="OPEN").at(-1);
  const age=days(start.date,last.status==="OPEN"?end:last.date);
  const row={id:x.id,table:x.table,code:x.code,field:x.field,severity:x.severity,status:last.status,created:events[0].date,cycleStart:start.date,lastEvent:last.date,age,reopens:events.filter(e=>e.status==="OPEN").length-1};rows.push(row);
  if(last.status==="OPEN"){const k=JSON.stringify([x.table,x.code]),g=pareto.get(k)||{table:x.table,code:x.code,count:0};g.count++;pareto.set(k,g);}
 }
 let balance=opening;const trend=[...groups.values()].sort((a,b)=>a.period.localeCompare(b.period)).map(g=>{const start=balance;balance+=g.opened+g.reopened-g.closed;return {...g,opening:start,backlog:balance};});
 const open=rows.filter(r=>r.status==="OPEN"),closed=rows.length-open.length,avg=open.length?open.reduce((n,r)=>n+r.age,0)/open.length:null;
 const bands=[{label:"0–7",min:0,max:7,count:0},{label:"8–14",min:8,max:14,count:0},{label:"15–30",min:15,max:30,count:0},{label:"31+",min:31,max:Infinity,count:0}];for(const r of open)bands.find(b=>r.age>=b.min&&r.age<=b.max).count++;
 let cum=0;const p=[...pareto.values()].sort((a,b)=>b.count-a.count||a.table.localeCompare(b.table)||a.code.localeCompare(b.code)).map(g=>{cum+=g.count;return {...g,pct:100*g.count/open.length,cumulativePct:100*cum/open.length};});
 return {table,severity,period,from,end,opening,open:open.length,closed,avgOpenAge:avg,oldestOpenAge:open.length?Math.max(...open.map(r=>r.age)):null,rows:rows.sort((a,b)=>(a.status==="OPEN"?0:1)-(b.status==="OPEN"?0:1)||b.age-a.age||a.id.localeCompare(b.id)),trend,pareto:p,bands:bands.map(({label,count})=>({label,count}))};
}


/* CAPA records are independent from issue closure. A recurrence starts a new
 * cycle and must not inherit a previous cycle's verified completion. */
const capaDay=utc=>new Date(Date.parse(utc)+7*3600000).toISOString().slice(0,10);
function capaDateOK(d){return typeof d==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+"T00:00:00Z"))&&new Date(d+"T00:00:00Z").toISOString().slice(0,10)===d;}
function validateCapa(input,events){
 if(!Array.isArray(input)||input.length>100)throw Error("Invalid CAPA revision capacity");
 let prior="",lastCycle=-1,lastStage=-1;
 return input.map(r=>{
  const text=(v,n)=>typeof v==="string"&&v.trim().length>0&&v.length<=n,utc=r?.utc;
  if(!r||typeof utc!=="string"||!Number.isFinite(Date.parse(utc))||new Date(utc).toISOString()!==utc||utc<prior||!Number.isInteger(r.cycle)||r.cycle<lastCycle||events[r.cycle]?.status!=="OPEN"||utc<events[r.cycle].utc||!text(r.owner,100)||!capaDateOK(r.target)||r.target<capaDay(events[r.cycle].utc)||!text(r.preventive,500)||!Number.isInteger(r.stage)||r.stage<0||r.stage>4||typeof r.evidence!=="string"||r.evidence.length>500||r.stage===4&&!r.evidence.trim())throw Error("Invalid CAPA revision");
  const nextOpen=events.slice(r.cycle+1).find(e=>e.status==="OPEN");
  if(nextOpen&&utc>nextOpen.utc)throw Error("CAPA revision outside its issue cycle");
  if(r.stage===4&&(lastCycle!==r.cycle||lastStage<3))throw Error("CAPA completion requires prior preventive action revision");
  prior=utc;lastCycle=r.cycle;lastStage=r.stage;return {utc,cycle:r.cycle,owner:r.owner,target:r.target,preventive:r.preventive,stage:r.stage,evidence:r.evidence};
 });
}
function updateCapa(db,input,id,{utc,owner,target,preventive,stage,evidence=""}){
 const rows=issueReview(db,input),x=rows.find(r=>r.id===id);
 if(!x)throw Error("Select QA issue");
 const cycle=x.events.findLastIndex(e=>e.status==="OPEN"),revs=x.capa||[],prev=revs.filter(r=>r.cycle===cycle).at(-1);
 if(typeof utc!=="string"||utc<x.events.at(-1).utc)throw Error("CAPA timestamp precedes current issue event");
 if(stage===4&&x.verification!=="NOT DETECTED")throw Error("Effectiveness requires a fresh QA check: original issue not detected");
 if(stage===4&&(!prev||prev.stage<3))throw Error("Record preventive action completion before effectiveness verification");
 const next={utc,cycle,owner,target,preventive,stage,evidence};
 return validateIssues(rows.map(r=>r.id===id?{...r,capa:[...revs,next]}:r));
}
function capaReport(db,input,asOf){
 if(!capaDateOK(asOf))throw Error("Invalid CAPA report date");
 const rows=issueReview(db,input).map(x=>{
  const cycle=x.events.findLastIndex(e=>e.status==="OPEN"),r=(x.capa||[]).filter(v=>v.cycle===cycle).at(-1),complete=r?.stage===4,actual=complete?capaDay(r.utc):null,overdue=!!r&&!complete&&asOf>r.target,late=!!actual&&actual>r.target;
  const status=!r?"UNPLANNED":complete&&x.verification!=="NOT DETECTED"?"REVIEW EFFECTIVENESS":complete?late?"COMPLETED LATE":"COMPLETED":overdue?"OVERDUE":"IN PROGRESS";
  return {id:x.id,table:x.table,code:x.code,issueStatus:x.status,verification:x.verification,cycle:cycle/2+1,owner:r?.owner||"",target:r?.target||"",actual,stage:r?.stage??null,progress:r?r.stage*25:null,status,overdue,late,history:x.capa||[]};
 });
 return {asOf,rows,planned:rows.filter(r=>r.stage!==null).length,unplanned:rows.filter(r=>r.stage===null).length,overdue:rows.filter(r=>r.overdue).length,completed:rows.filter(r=>["COMPLETED","COMPLETED LATE"].includes(r.status)).length,review:rows.filter(r=>r.status==="REVIEW EFFECTIVENESS").length};
}

return {updateCapa,capaReport,issueMonitoring,webAccountUpdate,websiteDirectory,websiteVerificationEvent,webVerificationHistory,schemas,empty,parseCSV,csv,preview,append,finalScore,profit,ledger,grade,scoreReview,scoreUpdate,databaseScenarios,scoreEvent,scoreHistory,simulationVersions,simulationHistoryReport,databaseMonitor,sourceScoreEvents,monitorGroups,scoreQuality,databaseQuality,qualityCheckpoint,qualityHistory,issueIdentity,validateIssues,issueReview,registerIssue,transitionIssue};
});