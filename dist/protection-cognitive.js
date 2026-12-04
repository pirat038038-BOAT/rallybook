(function(root){'use strict';
const biases=[
['chasing','การไล่ตามเงินที่เสีย','รู้สึกว่าต้องเดิมพันเพื่อเอาเงินคืน','การเล่นต่อไม่รับประกันว่าจะได้เงินคืน','หยุดเติมเงินและปกป้องเงินจำเป็น',true],
['fallacy','Gambler’s Fallacy','คิดว่าผลครั้งก่อนบังคับผลครั้งต่อไป','ผลที่ผ่านมาไม่ได้บังคับผลครั้งต่อไป','ออกจากหน้าผลการแข่งขัน',false],
['sunk','Sunk Cost','คิดว่าต้องเล่นต่อเพราะเสียเงินหรือเวลาไปมาก','ต้นทุนเดิมไม่ใช่เหตุผลให้เพิ่มความเสียหาย','ยอมรับต้นทุนเดิมและหยุด',false],
['confidence','Overconfidence','คิดว่าความรู้หรือการชนะทำให้ไม่มีโอกาสเสีย','ความรู้ไม่ได้กำจัดความไม่แน่นอน','งดเดิมพันและทบทวนข้อจำกัด',false],
['confirmation','Confirmation Bias','เลือกเชื่อเฉพาะข้อมูลที่ตรงใจ','ข้อมูลที่ขัดแย้งก็มีความสำคัญ','ทบทวนข้อเท็จจริงโดยไม่ใช้เพื่อเลือกเดิมพัน',false],
['fomo','FOMO','รู้สึกว่าถ้าไม่เดิมพันตอนนี้จะเสียโอกาส','การไม่เดิมพันไม่ใช่การสูญเสียกำไรจริง','ปิดแจ้งเตือนและทำกิจกรรมอื่น',false],
['control','Illusion of Control','เชื่อว่าควบคุมผลการแข่งขันได้','ผลการแข่งขันมีปัจจัยที่ควบคุมไม่ได้','หยุดพยายามควบคุมผลด้วยเงิน',false],
['near','Near Miss','คิดว่าเกือบชนะจึงควรเล่นต่อ','เกือบชนะไม่รับประกันผลครั้งหน้า','ออกจากหน้าที่กระตุ้น',false],
['availability','Availability Bias','นึกถึงเฉพาะเรื่องราวผู้ชนะ','ตัวอย่างที่จำง่ายไม่แทนผลทั้งหมด','หลีกเลี่ยงสื่อชักชวน',false],
['urgency','Urgency Bias','รู้สึกว่าต้องรีบตัดสินใจ','ไม่จำเป็นต้องตอบสนองต่อแรงเร่งเร้า','พักและเลื่อนการตัดสินใจ',false],
['house','House Money Effect','คิดว่าเงินที่เคยชนะมีค่าน้อยกว่าเงินที่หาเอง','เงินที่มีอยู่เป็นทรัพย์สินเหมือนกัน','เก็บเงินไว้สำหรับชีวิตจริง',false],
['rules','Rule Breaking','หาเหตุผลเพื่อฝ่าฝืนข้อตกลงหรือเพิ่มวงเงิน','ข้อตกลงมีไว้ปกป้องชีวิต','หยุดและขอแรงสนับสนุน',true]
];
function evaluate(answers,urge,essential,control){
 const allowed=['yes','no','unknown'];
 if(!Array.isArray(answers)||answers.length!==biases.length||answers.some(x=>!allowed.includes(x))||!Number.isInteger(urge)||urge<0||urge>10||!allowed.includes(essential)||!allowed.includes(control))return null;
 const detected=biases.filter((b,i)=>answers[i]!=='no').map(b=>b[0]);
 const critical=essential!=='yes'||control!=='yes'||urge>=8||biases.some((b,i)=>b[5]&&answers[i]!=='no');
 return {status:critical?'stop':detected.length||urge>=4?'pause':'review',hours:critical?24:detected.length||urge>=4?1:0,detected};
}
function summarize(rows){const counts=biases.map(b=>({id:b[0],name:b[1],count:rows.filter(r=>r.detected.includes(b[0])).length})).filter(b=>b.count).sort((a,b)=>b.count-a.count);const total=counts.reduce((s,b)=>s+b.count,0);let sum=0;return counts.map(b=>({...b,cumulative:100*(sum+=b.count)/total}));}
const api={biases,evaluate,summarize};if(typeof module==='object'&&module.exports)module.exports=api;else root.ProtectionCognitive=api;
})(globalThis);
