(function(root){
'use strict';
const groups={
emotion:['ความโลภ','ความโกรธ','ความเครียด','ความเหงา','ความเบื่อ','ความผิดหวัง','ความตื่นเต้นเกินไป','ความเสียดาย'],
thinking:['คิดว่าครั้งต่อไปต้องชนะ','เชื่อว่าควบคุมผลได้','เลือกเชื่อเฉพาะข้อมูลที่ตรงใจ','มั่นใจจากการชนะครั้งก่อน','เสียดายเงินที่เสียแล้ว','กลัวพลาดโอกาส','คิดว่าเกือบชนะจึงควรเล่นต่อ','มองเงินที่ชนะว่าไม่มีค่าเท่าเงินอื่น'],
money:['ต้องการเอาคืน','ต้องการเงินด่วน','เงินกู้','เงินฉุกเฉิน','เงินค่าใช้จ่ายจำเป็น','เงินโครงการ','เติมเงินซ้ำ','ปกปิดการสูญเสีย'],
trigger:['โบนัส','ข้อความโปรโมชั่น','การนับถอยหลัง','ภาพผู้ชนะ','กลุ่มชวนเดิมพัน','ราคาเปลี่ยนเร็ว','การแจ้งเตือนการแข่งขัน','การอ้างกำไรแน่นอน'],
life:['อดนอน','เหนื่อยล้า','แอลกอฮอล์','กระทบงาน','กระทบครอบครัว','เล่นเกินเวลา','หยุดไม่ได้','หลีกเลี่ยงกฎ']};
const actions={emotion:'ออกจากสิ่งกระตุ้นและเลือกกิจกรรมพักผ่อน',thinking:'เขียนข้อเท็จจริงที่ขัดกับความคิด และเลือกไม่เดิมพัน',money:'หยุดการเติมเงิน ปกป้องเงินจำเป็น และขอความช่วยเหลือ',trigger:'ปิดแจ้งเตือนและออกจากหน้าที่กระตุ้น',life:'หยุดกิจกรรมและดูแลสุขภาพ งาน และครอบครัว'};
const factors=Object.entries(groups).flatMap(([group,names])=>names.map((name,i)=>({id:group+'-'+(i+1),group,name,action:actions[group]})));
function assess(answers,urge,custom=[]){
if(!Array.isArray(answers)||answers.length<4||!Array.isArray(custom)||[...answers,...custom].some(x=>!['yes','no','unknown'].includes(x))||!Number.isInteger(urge)||urge<0||urge>10)return {status:'incomplete',hours:0};
if(answers.slice(0,4).some(x=>x!=='no')||urge>=8)return {status:'stop',hours:24};
if([...answers,...custom].some(x=>x!=='no')||urge>=4)return {status:'pause',hours:1};
return {status:'review',hours:0};
}
const api={factors,assess};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionRules=api;
})(globalThis);
