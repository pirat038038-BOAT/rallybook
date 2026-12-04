(function(root){'use strict';
const labels=['ความเครียด','ความโลภ','ความกลัว','ความโกรธ','ความเสียดาย','ความอยากเอาคืน','ความมั่นใจเกินไป','กลัวพลาดโอกาส','ความเบื่อ','ความเหงา','ความเหนื่อยล้า','ความกดดันทางการเงิน','ความเร่งรีบ','ต้องการหลบหนีปัญหา','ความอยากเดิมพัน'];
function evaluate(scores,essential,control){
 if(!Array.isArray(scores)||scores.length!==labels.length||scores.some(n=>!Number.isInteger(n)||n<0||n>10)||![essential,control].every(x=>['yes','no','unknown'].includes(x)))return null;
 const stop=essential!=='yes'||control!=='yes'||scores[5]>=8||scores[14]>=8;
 return {status:stop?'stop':scores.some(n=>n>=4)?'pause':'review',high:scores.map((n,i)=>({label:labels[i],value:n})).filter(x=>x.value>=7).sort((a,b)=>b.value-a.value)};
}
function warnings(rows){
 const sorted=[...rows].sort((a,b)=>a.at-b.at),recent=sorted.slice(-3),out=[];
 if(recent.length===3&&recent[0].scores[14]<recent[1].scores[14]&&recent[1].scores[14]<recent[2].scores[14])out.push('ระดับความอยากเพิ่มขึ้นในการบันทึก 3 ครั้งล่าสุด ควรออกจากสิ่งกระตุ้นและขอแรงสนับสนุน');
 if(recent.filter(r=>r.status==='stop').length>=2)out.push('พบสัญญาณหยุดซ้ำ ควรพิจารณาหยุดระยะยาวและติดต่อผู้เชี่ยวชาญ');
 return out;
}
const api={labels,evaluate,warnings};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionEmotion=api;
})(globalThis);
