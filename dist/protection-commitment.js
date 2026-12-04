(function(root){'use strict';
const actions=['ไม่เดิมพันและไม่เติมเงิน','ปกป้องเงินจำเป็นและเงินสำรอง','ปิดข้อความและกลุ่มที่ชักชวน','ทำกิจกรรมทดแทน','ติดต่อคนที่ไว้ใจเมื่อมีความอยาก','ทบทวนแผนชีวิตและพักผ่อน'];
function summarize(items){if(!Array.isArray(items)||items.some(x=>typeof x!=='boolean'))return null;const done=items.filter(Boolean).length;return {done,total:items.length,percent:items.length?100*done/items.length:null};}
function emergency(answers){if(!Array.isArray(answers)||answers.length!==4||answers.some(x=>!['yes','no','unknown'].includes(x)))return null;return {hours:answers.some(x=>x!=='no')?24:1,status:answers.some(x=>x!=='no')?'stop':'pause'};}
const api={actions,summarize,emergency};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionCommitment=api;
})(globalThis);
