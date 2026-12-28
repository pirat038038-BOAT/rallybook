// One non-overlapping observation per match + participant + unit. Ratios pool counts, never percentages.
(function(root){
'use strict';
const common={sport:'รหัสกีฬา',matchId:'รหัสนัดไม่ซ้ำในไฟล์',date:'วันที่ ค.ศ. YYYY-MM-DD',competition:'รายการ',subject:'ทีม นักกีฬา หรือคู่ที่วิเคราะห์',opponent:'คู่แข่ง',unitId:'รหัสหน่วยในนัด ห้ามซ้ำต่อผู้แข่งขัน'};
const defs={};
const count=(label,max=1e6,min=0)=>[label,min,max], yes=label=>count(label+' (1 ใช่ 0 ไม่ใช่)',1);
const choice=(label,values)=>[label,values.split('/')];
const rate=(name,unit='%',scale=100)=>[name,unit,scale];
const round=count('ยก',30,1),set=count('เซตหรือเกม',9,1),period='ช่วงแข่งขัน',venue=choice('สนาม','home/away/neutral/unknown');
const positive=label=>count(label,1e6,1);
const won=yes('ได้แต้ม'),result=choice('ผลของผู้แข่งขันที่เลือก','W/D/L');
function define(id,name,title,scope,fields,groups,metrics,measure){
 defs[id]={id,name,title,scope,fields,groups,metrics,measure,columns:[...Object.keys(common),...Object.keys(fields)]};
}
function ensure(ok,reason='จำนวนไม่สัมพันธ์กัน'){if(!ok)throw Error(reason)}
function bin(a,b){ensure(a<=b);return [a,b]}
function obs(values,tags={}){return {values,tags}}
const one=(num,den,tags)=>obs([bin(num,den)],tags);
define('football','ฟุตบอล','รักษาความได้เปรียบหลังพักครึ่ง','หนึ่งแถวต่อทีมที่นำเมื่อจบครึ่งแรก นับการชนะในเวลา 90 นาที รวมทดเวลา ตัดต่อเวลาและดวลจุดโทษ แบ่งตามการไล่ออกของทั้งสองทีม',{
 htFor:count('ประตูครึ่งแรกของทีม',99),htAgainst:count('ประตูครึ่งแรกคู่แข่ง',99),ftFor:count('ประตูจบเกมของทีม',99),ftAgainst:count('ประตูจบเกมคู่แข่ง',99),redFor:count('จำนวนผู้เล่นทีมนี้ที่โดนไล่ออก',4),redAgainst:count('ผู้เล่นคู่แข่งที่โดนไล่ออก',4),firstRed:count('นาทีใบแดงแรกของทั้งสองฝั่ง ใช้ 0 ถ้าไม่มี',130)
},{advantage:'จำนวนไล่ออกเทียบคู่แข่ง',redTime:'ช่วงใบแดงแรก',redFor:'ไล่ออกฝั่งทีม',redAgainst:'ไล่ออกฝั่งคู่แข่ง',firstRed:'นาทีใบแดงแรก'},[rate('ชนะเมื่อขึ้นนำ'),rate('เสมอ'),rate('แพ้')],r=>{
 ensure(r.htFor>r.htAgainst&&r.ftFor>=r.htFor&&r.ftAgainst>=r.htAgainst,'ต้องนำครึ่งแรกและมีสกอร์เต็มเวลาถูกต้อง');
 ensure((r.firstRed>0)===(r.redFor+r.redAgainst>0),'นาทีและจำนวนใบแดงไม่ตรงกัน');
 const d=r.ftFor-r.ftAgainst;
 return obs([[+(d>0),1],[+(d===0),1],[+(d<0),1]],{advantage:r.redFor<r.redAgainst?'ทีมน้อยกว่า':r.redFor>r.redAgainst?'ทีมมากกว่า':'เท่ากัน',redTime:!r.firstRed?'ไม่มี':r.firstRed<=45?'1–45':r.firstRed<=75?'46–75':'76 ขึ้นไป'});
});
define('tennis','เทนนิส','เซฟเบรกพอยต์เมื่อเสิร์ฟ','หนึ่งแถวต่อผู้เสิร์ฟต่อเซต หรือสรุปทั้งแมตช์โดยใช้ setNo = 0 เลือกเพียงระดับเดียวต่อนัด ตัวหารคือเบรกพอยต์ที่ต้องป้องกันทั้งหมด',{
 surface:choice('พื้นสนาม','Hard/Clay/Grass/Carpet/Other'),level:'ระดับทัวร์',setNo:count('เซต 1–5 หรือ 0 ทั้งแมตช์',5),saved:count('เบรกพอยต์ที่เซฟได้'),faced:count('เบรกพอยต์ที่เผชิญ')
},{surface:'สนาม',level:'ระดับ',setLabel:'เซต'},[rate('เซฟเบรกพอยต์')],r=>one(r.saved,r.faced,{setLabel:r.setNo||'ทั้งแมตช์'}));
define('badminton','แบดมินตัน','การรับลูกหลัง 18–18','หนึ่งแถวต่อแรลลีที่เป็นฝ่ายรับหลังทั้งสองฝ่ายถึง 18–18 แล้ว บันทึกคะแนนก่อนเล่น คิดแต้มชนะต่อจำนวนแรลลีที่รับ',{
 format:choice('ประเภท','singles/doubles/mixed'),set,scoreA:count('แต้มก่อนรับ',29,18),scoreB:count('แต้มคู่แข่งก่อนรับ',29,18),won
},{format:'ประเภท',set:'เกม',phase:'สถานการณ์'},[rate('รับแล้วได้แต้ม')],r=>{
 ensure(Math.max(r.scoreA,r.scoreB)<21||Math.abs(r.scoreA-r.scoreB)<2,'เกมจบไปแล้ว');
 return one(r.won,1,{phase:r.scoreA===r.scoreB?'เสมอ':r.scoreA>r.scoreB?'นำ':'ตาม'});
});
define('tabletennis','เทเบิลเทนนิส','แต้มเสิร์ฟก่อนและหลังดิวซ์','หนึ่งแถวต่อแต้มที่เป็นผู้เสิร์ฟ ใช้กติกาเกมละ 11 แต้มเท่านั้น ดิวซ์เริ่มเมื่อทั้งสองฝ่ายถึง 10 คะแนน',{
 set,scoreA:count('แต้มก่อนเสิร์ฟ',300),scoreB:count('แต้มคู่แข่งก่อนเสิร์ฟ',300),won
},{phase:'ช่วง',set:'เกม'},[rate('เสิร์ฟได้แต้ม')],r=>{
 ensure(Math.max(r.scoreA,r.scoreB)<11||Math.abs(r.scoreA-r.scoreB)<2,'เกมจบไปแล้ว');
 return one(r.won,1,{phase:Math.min(r.scoreA,r.scoreB)>=10?'ตั้งแต่ 10–10':'ก่อนดิวซ์'});
});
define('snooker','สนุกเกอร์','ปิดเฟรมจากเบรก 50+ ครั้งแรก','หนึ่งแถวต่อเฟรมที่มีเบรกถึง 50 แต้ม ใช้ผู้ที่ทำเบรกดังกล่าวเป็นคนแรก นับเฉพาะปิดเฟรมได้ในการเข้าโต๊ะครั้งนั้น',{
 frame:positive('เฟรม'),firstBreak:count('เบรกแรกตั้งแต่ 50',155,50),closed:yes('เก็บเฟรมได้ในการเข้าโต๊ะครั้งนั้น')
},{band:'ขนาดเบรก',frame:'เฟรม'},[rate('ปิดเฟรมทันที')],r=>one(r.closed,1,{band:r.firstBreak>=100?'100+':r.firstBreak>=75?'75–99':'50–74'}));
define('chess','หมากรุก','เวลาเหลือหลังเดินครบ 30 ตา','หนึ่งแถวต่อผู้เล่นเมื่อทั้งสองฝ่ายเดินครบตา 30 แล้ว บันทึกเวลาเป็นวินาทีและผลสุดท้าย ชนะ 1 เสมอ 0.5 แพ้ 0 คะแนน',{
 side:choice('สี','white/black'),clock:'กติกาเวลา',elo:count('เรตติ้งผู้เล่น',4000,100),seconds:count('เวลาตนเอง',86400),otherSeconds:count('เวลาคู่แข่ง',86400),result
},{timeStatus:'เวลาคงเหลือเทียบคู่แข่ง',side:'สี',clock:'กติกาเวลา',rating:'ช่วงเรตติ้ง'},[rate('คะแนนต่อเกม','คะแนน',1),rate('ชนะ')],r=>obs([[{W:1,D:.5,L:0}[r.result],1],[+(r.result==='W'),1]],{timeStatus:r.seconds>r.otherSeconds?'มากกว่า':r.seconds===r.otherSeconds?'เท่ากัน':'น้อยกว่า',rating:Math.floor(r.elo/200)*200+'–'+(Math.floor(r.elo/200)*200+199)}));
define('mma','MMA','เทกดาวน์และเวลาคุมเกม','หนึ่งแถวต่อนักกีฬาต่อยก ใช้เวลาที่ชกจริง รวมจำนวนเทกดาวน์ต่อความพยายามและวินาทีที่คุมเกมต่อหนึ่งนาที',{
 round,weight:'รุ่นน้ำหนัก',success:count('เทกดาวน์สำเร็จ'),attempts:count('จำนวนครั้งที่ลอง'),control:count('วินาทีที่คุมเกม'),duration:positive('วินาทีที่ชกจริง')
},{round:'ยก',weight:'รุ่นน้ำหนัก'},[rate('เทกดาวน์สำเร็จ'),rate('เวลาคุมเกมต่อนาที','วินาที',60)],r=>obs([bin(r.success,r.attempts),bin(r.control,r.duration)]));
define('boxing','มวยสากล','ชนะยกจากเสียงกรรมการครบทุกคน','หนึ่งแถวต่อยกที่มีใบคะแนนครบ ระบุจำนวนกรรมการที่ให้ชนะหลังหักแต้ม แยกไฟต์ที่ชกครบกับไฟต์ที่จบก่อนกำหนด',{
 round,judges:count('กรรมการที่ลงคะแนนครบ',5,3),votes:count('เสียงที่ให้ชนะ',5),stopped:yes('ไฟต์ยุติก่อนครบกำหนด')
},{finish:'การจบไฟต์',round:'ยก',judges:'จำนวนกรรมการ'},[rate('ยกที่ได้เสียงครบ')],r=>{
 ensure([3,5].includes(r.judges)&&r.votes<=r.judges);
 return one(+(r.votes===r.judges),1,{finish:r.stopped?'จบก่อนกำหนด':'ครบกำหนด'});
});
define('muaythai','มวยไทย','พลิกกลับมาชนะหลังโดนนับก่อน','หนึ่งแถวต่อไฟต์สำหรับฝ่ายที่โดนนับเป็นคนแรกเท่านั้น แบ่งตามเวที รุ่นน้ำหนัก และจำนวนยกที่กำหนด',{
 venue:'เวที',weight:'รุ่นน้ำหนัก',scheduled:choice('กำหนดยก','3/5'),firstRound:count('ยกที่โดนนับก่อน',5,1),result
},{venue:'เวที',weight:'รุ่น',scheduled:'กำหนดยก',firstRound:'ยกที่โดนนับก่อน'},[rate('กลับมาชนะ'),rate('เสมอ')],r=>{ensure(r.firstRound<=+r.scheduled);return obs([[+(r.result==='W'),1],[+(r.result==='D'),1]])});
define('futsal','ฟุตซอล','ผู้รักษาประตูบิน','หนึ่งแถวต่อช่วงการเล่นต่อเนื่องแบบเดียวกัน เปรียบเทียบประตูได้และเสียต่อนาทีเมื่อใช้ผู้รักษาประตูบินกับการเล่นปกติ',{
 mode:choice('แผน','flying/normal'),period,duration:positive('เวลาที่เล่นเป็นวินาที'),scored:count('ประตูได้'),allowed:count('ประตูเสีย')
},{mode:'แผน',period},[rate('ยิงต่อนาที','ประตู',60),rate('เสียต่อนาที','ประตู',60)],r=>obs([[r.scored,r.duration],[r.allowed,r.duration]]));
define('basketball','บาสเกตบอล','ประสิทธิภาพต่อ 100 การครองบอล','หนึ่งแถวต่อช่วงที่ใช้ผู้เล่นชุดเดิม ระบุจำนวนการครองบอลจริงในเกมรุกและรับแยกกัน ไม่ประมาณจากจำนวนครั้งที่ยิง',{
 lineup:'ชุดผู้เล่น',period,scored:count('แต้มได้'),allowed:count('แต้มเสีย'),possessions:count('จำนวนครองบอล'),otherPossessions:count('จำนวนครองบอลคู่แข่ง')
},{period,lineup:'ชุดผู้เล่น'},[rate('เกมรุกต่อ 100 ครั้ง','แต้ม',100),rate('เกมรับเสียต่อ 100 ครั้ง','แต้ม',100)],r=>{
 ensure((r.possessions||r.otherPossessions)&&(!r.scored||r.possessions)&&(!r.allowed||r.otherPossessions));
 return obs([[r.scored,r.possessions],[r.allowed,r.otherPossessions]]);
});
define('volleyball','วอลเลย์บอล','แต้มจากการรับเสิร์ฟ','หนึ่งแถวต่อทีมต่อเซตและตำแหน่งหมุน นับแรลลีที่ได้คะแนนเมื่อเป็นทีมรับเสิร์ฟ',{
 set,rotation:count('ตำแหน่งหมุน',6,1),wins:count('แต้มที่ได้เมื่อเป็นฝ่ายรับ'),received:positive('แรลลีที่รับ')
},{rotation:'ตำแหน่งหมุน',set:'เซต'},[rate('ได้แต้มเมื่อรับเสิร์ฟ')],r=>one(r.wins,r.received));
define('beachvolleyball','วอลเลย์บอลชายหาด','เปรียบเทียบเมื่อเปลี่ยนคู่','หนึ่งแถวต่อผู้รับเสิร์ฟต่อเซต ใช้ชื่อหรือรหัสผู้เล่นเดียวกันข้ามรายการ เลือกผู้เล่นคนเดียวเพื่อเทียบคู่เล่น',{
 partner:'ผู้เล่นร่วมทีม',level:'ระดับรายการ',set,wins:count('ทีมได้แต้มเมื่อผู้เล่นรับ'),received:positive('แรลลีที่ผู้เล่นรับ')
},{partner:'ผู้เล่นร่วมทีม',level:'ระดับ',set:'เซต'},[rate('รับแล้วทีมได้แต้ม')],r=>{ensure(r.partner!==r.subject);return one(r.wins,r.received)});
define('baseball','เบสบอล','รันที่เสียต่อ 9 อินนิง','หนึ่งแถวต่อพิชเชอร์ต่อเกม คิดรันทั้งหมดที่ผู้ขว้างรับผิดชอบต่อ 27 เอาต์ รวมคนที่ทำไม่ได้สักเอาต์ในผลรวม ห้ามใส่อินนิงแบบทศนิยม',{
 role:choice('บทบาท','starter/reliever'),team:'ทีม',runs:count('รันที่เสียรวมทั้งรันที่ไม่คิดเป็น earned runs'),outs:count('จำนวนเอาต์จริง')
},{role:'บทบาท',team:'ทีม'},[rate('เสียต่อ 9 อินนิง','รัน',27)],r=>obs([[r.runs,r.outs]]));
define('hockey','ฮอกกี้น้ำแข็ง','อัตราทำประตูตามกำลังผู้เล่น','หนึ่งแถวต่อสถานการณ์ที่เวลาไม่ซ้อนกัน แยกความได้เปรียบ เสียเปรียบ 5 ต่อ 5 และกรณีถอดผู้รักษาประตูเป็นหมวดเฉพาะ',{
 strength:choice('รูปแบบ','powerPlay/shortHanded/5v5/emptyNetFor/emptyNetAgainst'),period,duration:positive('เวลาบนน้ำแข็งเป็นวินาที'),scored:count('ประตูได้'),allowed:count('ประตูเสีย')
},{strength:'จำนวนผู้เล่น',period},[rate('ยิงต่อ 60 นาที','ประตู',3600),rate('เสียต่อ 60 นาที','ประตู',3600)],r=>obs([[r.scored,r.duration],[r.allowed,r.duration]]));
define('americanfootball','อเมริกันฟุตบอล','เปลี่ยนโอกาสในเรดโซนเป็นทัชดาวน์','หนึ่งแถวต่อชุดบุกที่เริ่มเล่นอย่างน้อยหนึ่งเพลย์ภายใน 20 หลาของฝั่งตรงข้าม ไม่นับทัชดาวน์จากระยะไกลที่ไม่ได้เริ่มเพลย์ในเขตนี้',{
 venue,touchdown:yes('ทำทัชดาวน์ในชุดบุกนี้')
},{venue:'สนาม'},[rate('ทัชดาวน์ต่อชุดบุก')],r=>one(r.touchdown,1));
define('handball','แฮนด์บอล','ผลช่วงพักผู้เล่นสองนาที','หนึ่งแถวต่อช่วงที่มีกำลังผู้เล่นเท่าเดิม เทียบประตูต่อการครองบอลระหว่างถูกพักผู้เล่นสองนาทีกับช่วงปกติ',{
 strength:choice('จำนวนผู้เล่น','more/equal/fewer'),period,scored:count('ประตูได้'),possessions:positive('การครองบอล')
},{strength:'จำนวนผู้เล่น',period},[rate('ยิงต่อ 100 การครองบอล','ประตู',100)],r=>one(r.scored,r.possessions));
define('rugby','รักบี้','ผลเมื่อบุกเข้าเขต 22 เมตร','เฉพาะรักบี้ยูเนียน หนึ่งแถวต่อทีมต่อช่วง นับคะแนนจากการบุกที่เข้าเขต 22 เมตรของคู่แข่ง รวมเตะเปลี่ยนคะแนนจากทรายในชุดนั้น',{
 code:choice('ประเภท','union'),period,venue,points:count('คะแนนจากการบุกในเขต'),entries:positive('จำนวนครั้งที่เข้าเขต')
},{venue:'สนาม',period},[rate('คะแนนต่อการเข้าเขต','คะแนน',1)],r=>obs([[r.points,r.entries]]));
define('cricket','คริกเก็ต','รันและวิกเก็ตช่วงท้ายอินนิง','หนึ่งแถวต่อทีมต่ออินนิงและช่วง ใช้ห้าโอเวอร์ท้ายตามกำหนดสำหรับ T20 และสิบโอเวอร์ท้ายสำหรับ ODI บันทึกรันรวม แต่นับเฉพาะลูกที่ถูกกติกา คิดอัตราต่อหกลูก',{
 format:choice('รูปแบบ','T20/ODI'),shortened:yes('ลดโอเวอร์'),innings:count('อินนิง',2,1),phase:choice('ช่วง','early/late'),runs:count('รันทั้งหมด'),balls:count('ลูกที่ถูกกติกา',300),wickets:count('วิกเก็ต',10)
},{phase:'ช่วง',format:'รูปแบบ',shortLabel:'จำนวนโอเวอร์',innings:'อินนิง'},[rate('รันต่อโอเวอร์','รัน',6),rate('วิกเก็ตต่อโอเวอร์','วิกเก็ต',6)],r=>{

 ensure(r.balls<=(r.phase==='late'?r.format==='T20'?30:60:r.format==='T20'?90:240));
 return obs([[r.runs,r.balls],[r.wickets,r.balls]],{shortLabel:r.shortened?'ลดโอเวอร์':'ปกติ'});
});


function day(x){
 return /^\d{4}-\d\d-\d\d$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
}
function build(s,rows){
 ensure(Object.hasOwn(defs,s)&&Array.isArray(rows)&&rows.length<=30000,'ตรวจรหัสกีฬาและจำนวนข้อมูลไม่เกิน 30,000 แถว');
 const d=defs[s],seen=new Map(),invalid=[],conflict=new Set(),details=new Map();
 let duplicates=0;
 const today=new Date(Date.now()+25200000).toISOString().slice(0,10);
 rows.forEach((row,i)=>{
  try{
   const r={};
   for(const k of d.columns){
    const field=d.fields[k],v=String(row[k]??'').trim();
    ensure(v.length&&v.length<=200&&!/[\r\n\t]/.test(v),'ตรวจช่อง '+k);
    if(!Array.isArray(field))r[k]=v;
    else if(Array.isArray(field[1])){
     ensure(field[1].includes(v),'ตัวเลือกผิดใน '+k);r[k]=v;
    }else{
     ensure(/^\d+$/.test(v)&&+v>=field[1]&&+v<=field[2],'จำนวนผิดใน '+k);r[k]=+v;
    }
   }
   ensure(r.sport===s,'รหัสกีฬาไม่ตรง');
   ensure(day(r.date)&&r.date<=today,'วันที่ผิดหรือยังมาไม่ถึง');
   ensure(r.subject!==r.opponent,'ผู้แข่งขันซ้ำกัน');
   const value=d.measure(r),id=JSON.stringify([r.matchId,r.subject]);
   const identity=JSON.stringify([r.date,r.competition,r.opponent,s==='tennis'&&r.setNo===0]);
   if(details.has(id)&&details.get(id)!==identity)conflict.add(id);
   details.set(id,identity);
   const semantic=({tennis:r.setNo,football:'FT',chess:30,muaythai:'FT',boxing:r.round,mma:r.round,snooker:r.frame,cricket:r.innings+'-'+r.phase})[s]??r.unitId;
   const key=JSON.stringify([id,semantic]),old=seen.get(key);
   if(old){
    if(JSON.stringify(old.r)===JSON.stringify(r))duplicates++;
    else{conflict.add(id);invalid.push([i+2,'ข้อมูลขัดแย้งในนัดและหน่วยเดียวกัน'])}
   }else seen.set(key,{r,...value,id,line:i+2});
  }catch(err){invalid.push([i+2,err.message])}
 });
 const valid=[];
 for(const x of seen.values()){
  if(conflict.has(x.id))invalid.push([x.line,'ข้อมูลผู้แข่งขันในนัดขัดแย้งกัน']);
  else valid.push(x);
 }
 valid.sort((a,b)=>b.r.date.localeCompare(a.r.date)||b.r.matchId.localeCompare(a.r.matchId));
 return {valid,invalid,duplicates,count:rows.length};
}
function groupValue(x,field){
 return field==='year'?x.r.date.slice(0,4):String(x.tags[field]??x.r[field]??'');
}
function analyze(s,valid,q={}){
 const def=defs[s],group=q.group||Object.keys(def.groups)[0];
 const filtered=[],buckets=new Map(),ids=new Set();
 for(const x of valid){
  const r=x.r;
  if((q.from&&r.date<q.from)||(q.to&&r.date>q.to)||(q.subject&&q.subject!==r.subject)||
     (q.competition&&r.competition!==q.competition)||(q.where&&q.is&&groupValue(x,q.where)!==q.is))continue;
  if(q.last&&ids.size>=+q.last&&!ids.has(r.matchId))continue;
  ids.add(r.matchId);
  filtered.push(x);
  const value=groupValue(x,group);
  if(!buckets.has(value))buckets.set(value,[]);
  buckets.get(value).push(x);
 }
 function calc(name,items){
  const values=def.metrics.map(([label,unit,scale],i)=>{
   let num=0,den=0;
   for(const x of items){num+=x.values[i][0];den+=x.values[i][1]}
   return {label,unit,num,den,rate:den?num*scale/den:null};
  });
  return {name,items,values,n:items.length,matches:new Set(items.map(x=>x.r.matchId)).size};
 }
 return {total:calc('ทุกกลุ่ม',filtered),groups:Array.from(buckets,([name,list])=>calc(name,list)).sort((a,b)=>b.n-a.n||a.name.localeCompare(b.name,'th',{numeric:true}))};
}
function csv(rows){return '\uFEFF'+rows.map(line=>line.map(x=>'"'+String(x??'').replace(/^[\s\uFEFF]*[=+@-]/,"'$&").replaceAll('"','""')+'"').join(',')).join('\r\n')}
const api={defs,common,day,build,analyze,csv,groupValue};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchEvents=api;
})(globalThis);
