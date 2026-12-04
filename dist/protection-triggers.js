(function(root){'use strict';
const measures=[
['notification','ปิดการแจ้งเตือนโปรโมชั่นและผลการแข่งขัน'],
['groups','ออกจากกลุ่มที่ชวนเดิมพัน'],
['access','ใช้เครื่องมือปิดกั้นเว็บไซต์หรือขอระงับบัญชี'],
['money','แยกเงินจำเป็นออกจากเงินที่เข้าถึงง่าย'],
['support','ติดต่อบุคคลที่ไว้ใจ'],
['activity','เลือกกิจกรรมทดแทนที่ไม่เดิมพัน'],
['time','จัดช่วงเวลาพักจากหน้าจอ'],
['review','ทบทวนมาตรการกับคนที่ไว้ใจ']
];
function evaluate(urge,control,essential,critical){
 if(!Number.isInteger(urge)||urge<0||urge>10||![control,essential].every(x=>['yes','no','unknown'].includes(x))||typeof critical!=='boolean')return null;
 return critical||urge>=8||control!=='yes'||essential!=='yes'?{status:'stop',hours:24}:{status:'pause',hours:1};
}
function summarize(items){const done=items.filter(x=>x.done===true).length;return {total:items.length,done,pending:items.length-done,percent:items.length?100*done/items.length:null};}
const api={measures,evaluate,summarize};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionTriggers=api;
})(globalThis);
