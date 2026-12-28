(function(root){
'use strict';
const P=root.ResearchPlayer,L=root.ResearchLensCore,A=root.ResearchStudyCore;
const dims={prevType:'ประเภทรายการนัดก่อน',prevDay:'วันลงแข่งนัดก่อน',prevWeek:'ช่วงสัปดาห์นัดก่อน',tableHalf:'ครึ่งตารางลีก',role:'สนาม / สีหมาก',surface:'พื้นสนาม',league:'รายการ',level:'ระดับ',round:'รอบ',type:'ประเภทรายการ',season:'ฤดูกาล',year:'ปี',month:'เดือน',country:'ประเทศ',gender:'เพศ',discipline:'รูปแบบ',category:'กลุ่ม / รุ่น',method:'วิธีตัดสิน',opponent:'คู่แข่ง',rank:'อันดับคู่แข่ง',strength:'ฟอร์มคู่แข่ง',relative:'ระดับเทียบกัน',using:'เกณฑ์วัด',oppHand:'มือคู่แข่ง',oppStyle:'สไตล์คู่แข่ง',indoor:'ในร่ม / กลางแจ้ง',venue:'สนามแข่ง',gap:'วันห่าง',load:'นัดใน 7 วันก่อน',prev:'ผลนัดก่อน',run:'ผลต่อเนื่องก่อนพบ',first:'ผลช่วงแรก',prevLeague:'รายการก่อน',switchLeague:'การเปลี่ยนรายการ',price:'ช่วงราคา',line:'เส้น',oddsRole:'ต่อรอง',move:'ทิศทางราคา'};
const available=(ctx,keys)=>keys.filter(k=>ctx.series.some(e=>ctx.bin(e,k)!=='ไม่ทราบ'));
const vals=keys=>keys.map(k=>[k,dims[k]]);
const volume=a=>a?.length||0;
function ui(){return root.ResearchLens.ui}
function tilebox(h,items){
 const {add,titleLine}=ui(),box=add(h,'div',null,'lx-tiles');
 for(const [k,v]of items)titleLine(box,k,v)
}
function summary(h,c,rows,id='lxGroups',heading='เงื่อนไข',extra=false){
 const {add,btn,fmt,pct,rate}=ui();
 const host=add(h,'div');host.id=id;
 const list=rows.map(g=>({...g,t:A.describe(g.items)}));
 const cols=[heading,'นัด','ชนะ','เสมอ','แพ้','ได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย','ช่วงชนะ 95%',...(extra?['SD ผลต่าง','ผลต่างเฉลี่ย']:[])];
 c.table(id,cols,list,({key,items,t})=>{
  const cell=document.createElement('span');btn(cell,key,()=>c.evidence(items,key),'link');
  return [cell,fmt(t.n),rate(t.w,t.n),rate(t.d,t.n),rate(t.l,t.n),fmt(t.avg),fmt(t.conceded),fmt(t.total),t.interval?.map(pct).join(' – '),...(extra?[fmt(t.volatility),fmt(t.margin)]:[])];
 },10);
 c.report[c.view]??={};
 c.report[c.view][id]=list.map(({key,t})=>({key,...t}));
 if(list.length)btn(h,'CSV · '+heading,()=>c.csv('profile-'+c.view,['กลุ่ม','นัด','ชนะ','เสมอ','แพ้','ชนะ (%)','เสมอ (%)','แพ้ (%)','ฐานคะแนน','ทำได้เฉลี่ย','เสียเฉลี่ย','รวมเฉลี่ย','ช่วงชนะ 95% ต่ำ','ช่วงชนะ 95% สูง','SD','ผลต่างเฉลี่ย'],list.map(({key,t})=>[key,t.n,t.w,t.d,t.l,t.rate,t.n?100*t.d/t.n:null,t.n?100*t.l/t.n:null,t.points,t.avg,t.conceded,t.total,...(t.interval||[null,null]),t.volatility,t.margin])));
 return list
}
function selectDim(h,c,key,keys,def){
 const {select,add}=ui(),valid=available(c,keys.split(' '));
 if(!valid.length)return null;
 return select(add(h,'div',null,'actions'),'แยกตาม',key,vals(valid),def||valid[0])
}
function smart(h,c){
 const {add,btn,select,hint,fmt,pct,diff}=ui(),{stats:t,normal:b}=c;
 tilebox(h,[['อัตราชนะ',pct(t.rate)],['ฐานปกติ · '+fmt(b.n)+' นัด',pct(b.rate)],['ผลต่างจากฐาน',diff(t.rate,b.rate)],['Wilson 95%',t.interval?.map(v=>Math.round(v)+'%').join(' – ')||'—']]);
 hint(h,'ฐานปกติใช้ช่วงวันที่ ปี ฤดูกาล เพศ ประเภท และช่วงการแข่งเดียวกัน รวมทุกสนาม คู่แข่งและรายการในแหล่งนี้ก่อนจำกัดจำนวนนัด');
 const keys=available(c,'role surface level round league year strength gap prev rank relative price oppHand indoor'.split(' '));
 const box=add(h,'div',null,'actions');
 const key=select(box,'มิติที่สนใจ','compareBy',vals(keys),keys.find(k=>c.group(k).filter(g=>g.key!=='ไม่ทราบ'&&g.items.length>=5).length>=2));
 const floor=+select(box,'ขั้นต่ำต่อกลุ่ม','floor',[3,5,10,20,30].map(x=>[x,x+' นัด']),5);
 const groups=c.group(key),usable=groups.filter(g=>g.key!=='ไม่ทราบ'&&g.items.length>=floor).map(g=>({...g,t:A.describe(g.items)})).sort((a,b)=>b.t.rate-a.t.rate);
 if(usable.length>1&&usable[0].t.rate!==usable.at(-1).t.rate){
  const row=add(h,'div',null,'lx-pair');
  for(const [name,g]of [['อัตราชนะสูงสุด',usable[0]],['อัตราชนะต่ำสุด',usable.at(-1)]]){
   const b=btn(row,'',()=>c.evidence(g.items,g.key),'lx-band');
   add(b,'small',name);add(b,'b',g.key);add(b,'span',fmt(g.t.w)+'/'+fmt(g.t.n)+' · '+pct(g.t.rate));
  }
 }else hint(h,'ยังแยกจุดเด่นและจุดอ่อนไม่ได้ ต้องมีอย่างน้อยสองกลุ่มที่ผ่านขั้นต่ำและอัตราต่างกัน');
 hint(h,'เลือกชื่อกลุ่มเพื่อดูรายนัด · ช่องที่ขาดข้อมูลไม่ใช้จัดอันดับ · ผลย้อนหลังขึ้นกับคู่แข่งและขนาดตัวอย่าง');
 summary(h,c,groups,'lxGroups',dims[key]);
 const n=c.series.filter(e=>Number.isFinite(c.context(e).extra.oppRank)).length;
 hint(h,'มีอันดับคู่แข่ง '+n+'/'+t.n+' นัด · มีราคาในตลาดที่เลือก '+t.prices+'/'+t.n+' · มีหน่วยคะแนน '+t.points+'/'+t.n);
 btn(h,'เทียบเมื่อเจอคู่แข่งเดิม',()=>root.ResearchLens.go('common'))
}
function form(h,c){
 const {hint,select,add,diff,btn}=ui();
 const n=+select(add(h,'div',null,'actions'),'นัดต่อช่วง','windowN',[5,10,15,20,25].map(n=>[n,n+' นัด']),10);
 const rows=c.series,sets=[];
 for(let i=0;i<rows.length;i+=n){
  const items=rows.slice(i,i+n);
  sets.push({key:items.at(-1).r.date+' ถึง '+items[0].r.date,items});
 }
 const now=A.describe(sets[0].items),old=sets[1]&&A.describe(sets[1].items);
 tilebox(h,[['ชนะช่วงล่าสุด',now.w+'/'+now.n],['ชนะช่วงก่อน',old?old.w+'/'+old.n:'—'],['ผลต่าง',old?.n===n?diff(now.rate,old.rate):'ฐานไม่ครบ']]);
 const chart=add(h,'div',null,'lx-formplot');
 for(const group of sets.slice(0,10).reverse()){
  const a=A.describe(group.items),bar=btn(chart,'',()=>c.evidence(group.items,group.key),'lx-bar');
  add(bar,'small',a.w+'/'+a.n);const fill=add(bar,'i');fill.style.height=(a.rate*.8)+'px';
  add(bar,'small',group.items[0].r.date.slice(5));bar.setAttribute('aria-label',group.key+' ชนะ '+a.w+' จาก '+a.n)
 }
 hint(h,'สูงตามอัตราชนะ · แสดงไม่เกิน 10 ช่วงจากเก่าไปใหม่ · ป้ายวันจบช่วง เดือน–วัน ช่วงสุดท้ายในตารางอาจมีไม่ครบ '+n+' นัด');
 summary(h,c,sets,'lxGroups','ช่วงเวลา',true);
}
function strength(h,c){
 const {hint,btn}=ui(),all=c.series,m=e=>c.context(e);
 const ranks=all.filter(e=>Number.isFinite(m(e).extra.oppRank)),form=all.filter(e=>Number.isFinite(m(e).strength));
 tilebox(h,[['มีอันดับคู่แข่ง',ranks.length+'/'+all.length],['มีฟอร์มก่อนพบ',form.length+'/'+all.length],['เทียบระดับได้',all.filter(e=>m(e).relative).length+'/'+all.length]]);
 const k=selectDim(h,c,'rankBy','rank tableHalf relative strength using oppHand oppStyle opponent');
 if(k)summary(h,c,c.group(k),'lxGroups',dims[k]);
 hint(h,'ระดับเทียบกันใช้อันดับทั้งสองฝ่ายก่อน ต่างไม่เกิน 10% ของอันดับตนถือว่าใกล้เคียง หากไม่มี ใช้ Elo ต่างไม่เกิน 50 หรืออัตราชนะ 5–20 นัดก่อนวันแข่งต่างไม่เกิน 10 จุดเปอร์เซ็นต์');
 for(const code of new Set(ranks.map(e=>m(e).extra.origin||'csv')))hint(h,({estimated:'อันดับลีกประมาณจากผลก่อนวันแข่ง เรียงตามคะแนน ผลต่าง และประตู อาจต่างตารางทางการ',weekly:'อันดับ TennisExplorer ก่อนแข่ง อายุไม่เกิน 21 วัน',source:'อันดับจากไฟล์การแข่งขัน ไม่ระบุวันประกาศ',csv:'อันดับเสริมตาม CSV ที่นำเข้า'})[code]||code);
 if(!ranks.length)hint(h,'ยังไม่มีอันดับที่ยืนยันได้ในกลุ่มนี้ ใช้ฟอร์มคู่แข่ง หรือนำเข้าคอลัมน์ oppRank');
 btn(h,'เลือกช่วงอันดับและระดับ',()=>root.ResearchLens.go('scenario'));
 if(ranks.length)btn(h,'ตรวจที่มาอันดับ',()=>c.evidence(ranks,'นัดที่มีอันดับคู่แข่ง'))
}
function competition(h,c){
 const {hint,fmt,add}=ui();
 const k=selectDim(h,c,'group','league season type level round year country category surface indoor discipline venue gender method opponent');
 if(k){
  summary(h,c,c.group(k),'lxGroups',dims[k]);
  hint(h,'นับในรายการและเงื่อนไขที่เลือกเท่านั้น · ค่าเฉลี่ยตามหน่วย '+c.unit+' · ช่องว่างไม่แทนด้วยศูนย์')
 }
 if(!P.teams.includes(c.sport)||!c.series.some(e=>e.measure))return;
 const key=r=>[r.league,r.season,r.discipline,r.gender].join(' · ');
 const memo=new Map(L.groups(c.series.filter(e=>e.measure),e=>key(e.r)).map(g=>[g.key,{g,n:0,total:0}]));
 for(const r of c.bank.rows){
  const m=memo.get(key(r));if(!m)continue;
  if(c.q.from&&r.date<c.q.from||c.q.to&&r.date>c.q.to||c.q.year&&r.date.slice(0,4)<c.q.year||c.q.year&&r.date.slice(0,4)>(c.q.yearEnd||c.q.year))continue;
  const x=P.orient(r,r.ak,c.sport,c.q.period||'ft',c.q.unit);
  if(!x?.measure)continue;
  m.n++;m.total+=x.measure[0]+x.measure[1]
 }
 const compare=[...memo.values()].map(({g,n,total})=>{
  const t=A.describe(g.items);
  return {key:g.key,n,avg:n?total/(2*n):null,for:t.avg,against:t.conceded,size:t.points}
 });
 c.report.competition={...c.report.competition,comparison:compare};
 add(h,'h3','เทียบการทำคะแนนกับค่าเฉลี่ยต่อทีม');
 hint(h,'ฐานใช้ทุกคู่ของรายการ ฤดูกาล เพศและประเภทเดียวกันในช่วงวันที่และปีที่เลือก อาจไม่ครบทั้งลีก');
 add(h,'div').id='lxLeague';
 c.table('lxLeague',['รายการ','ทีมนี้ (นัด)','ได้','เสีย','ฐาน (นัด)','เฉลี่ยต่อทีม','ได้ลบฐาน','เสียลบฐาน'],compare,x=>[x.key,x.size,fmt(x.for),fmt(x.against),x.n,fmt(x.avg),x.n?fmt(x.for-x.avg):'—',x.n?fmt(x.against-x.avg):'—'],8);
}
function momentum(h,c){
 const {hint}=ui(),s=L.sequence(c.series);
 tilebox(h,[['ล่าสุดในกลุ่ม',s.current?L.label(s.current.result)+' '+s.current.n:'—'],['ชนะต่อเนื่องสูงสุด',s.peak.w],['แพ้ต่อเนื่องสูงสุด',s.peak.l]]);
 hint(h,'สถิติต่อเนื่องนับเฉพาะชุดที่เลือก ข้ามและตัดช่วงเมื่อมีหลายเกมวันเดียวกัน '+s.excluded+' นัด · ผลนัดก่อนในตารางใช้ประวัติทั้งหมดก่อนวันแข่งในแหล่งเดียวกัน');
 const k=selectDim(h,c,'momentBy','prev run first prevWeek prevDay switchLeague prevLeague prevType');
 if(k)summary(h,c,c.group(k),'lxGroups',dims[k]);
 else hint(h,'ไม่พบนัดก่อนหน้าหรือผลช่วงแรกที่ใช้ได้');
 c.report.momentum={...c.report.momentum,sequence:s}
}
function fatigue(h,c){
 const {fmt,hint,btn}=ui();
 const rows=c.series.map(c.context),avg=values=>values.length?fmt(values.reduce((a,b)=>a+b,0)/values.length)+' · '+values.length+' นัด':'—';
 const take=key=>rows.map(m=>m[key]??m.extra[key]).filter(Number.isFinite);
 tilebox(h,[['วันห่างเฉลี่ย',avg(take('gap'))],['เกมเฉลี่ยใน 7 วันก่อน',avg(take('n7'))],['เกมเฉลี่ยใน 14 วันก่อน',avg(take('n14'))],['ระยะทางเฉลี่ย (กม.)',avg(take('travelKm'))],['นาทีเฉลี่ยใน 7 วันก่อน',avg(take('minutes7'))],['ช่วงเฉลี่ยใน 7 วันก่อน',avg(take('segments7'))]]);
 hint(h,'วันห่างคือจำนวนวันระหว่างวันที่แข่งขัน ไม่ใช่จำนวนวันพักเต็ม นับเฉพาะนัดที่พบในคลังเดียวกัน หลายนัดวันเดียวจัดเป็นไม่ทราบ เวลาหรือจำนวนช่วงต้องมีครบทุกนัดที่พบใน 7 วันก่อน ไม่มีการเดาสภาพร่างกาย');
 const k=selectDim(h,c,'loadBy','gap load prevWeek prevDay switchLeague prevLeague venue');
 if(k)summary(h,c,c.group(k),'lxGroups',dims[k]);
 btn(h,'เพิ่มระยะเดินทางและนาทีที่เล่น',()=>{const node=document.getElementById('lxSupplement');node.open=true;node.scrollIntoView({block:'nearest'})})
}
function consistency(h,c){
 const {fmt,pct,hint}=ui(),s=c.stats;
 const margins=c.series.filter(e=>e.measure).map(e=>e.measure[0]-e.measure[1]).sort((a,b)=>a-b);
 const quant=p=>{const j=p*(margins.length-1),i=Math.floor(j);return margins.length?margins[i]+(j-i)*(margins[Math.ceil(j)]-margins[i]):null};
 tilebox(h,[['SD ผลต่าง',fmt(s.volatility)],['มัธยฐานผลต่าง',fmt(quant(.5))],['ช่วงกลาง 50%',fmt(quant(.25))+' ถึง '+fmt(quant(.75))],['ช่วงชนะ 95%',s.interval?.map(pct).join(' – ')||'—']]);
 const k=selectDim(h,c,'variation','season year month role surface gap rank price league');
 if(k)summary(h,c,c.group(k),'lxGroups',dims[k],true);
 hint(h,'ผลต่าง = ทำได้ลบเสีย จาก '+margins.length+' นัดที่มีคะแนนในหน่วย '+c.unit+' · SD ตัวอย่างใช้ตั้งแต่ 2 นัด ค่าต่ำหมายถึงกระจายน้อย แม้แพ้ต่อเนื่องก็อาจต่ำได้');
 c.report.consistency={...c.report.consistency,q1:quant(.25),median:quant(.5),q3:quant(.75)}
}
function odds(h,c){
 const {fmt,add,hint,pct,rate,btn}=ui();
 const all=c.series.filter(e=>e.quote),s=L.priceStats(all);
 const tracked=root.ResearchArchive.observed(c.q.odds?.phase);
 const linked=all.filter(e=>L.direction(e,c.sport,c.q));
 tilebox(h,[['มีราคาฝั่งที่เลือก',all.length+'/'+c.series.length],['ตัดสินได้',s.graded],[tracked?'คู่ที่สังเกตได้':'จับคู่เปิด–ปิด',linked.length],['ราคาเฉลี่ย',fmt(s.average)]]);
 if(!all.length){
  hint(h,'ไม่พบราคาตรงเงื่อนไข · เปลี่ยนตลาดและช่วงเวลาที่ตัวกรองหลัก หรือเลือกคลังที่มีราคาตรงกัน');
  add(h,'a','ดูแหล่งที่มีคู่ราคา').href='research-coverage.html?sport='+c.sport+'&need=paired';return
 }
 if(c.sport==='rugby'&&all.some(e=>e.quote.q.ungraded))hint(h,'ตลาดรักบี้อาจตัดสินใน 80 นาที แต่สกอร์รวมอาจมีการต่อเวลา จึงแสดงราคาและผลจบแยกกัน โดยงดคำนวณได้เสียตามราคา');
 const option=id=>document.getElementById(id).selectedOptions[0]?.textContent;
 hint(h,[option('market'),option('pick'),option('phase'),option('book')].join(' · ')+' · ผลตามราคาคิดเฉพาะที่ตัดสินได้ แยกจากผลชนะจริงของทีม/ผู้เล่น');
 const k=selectDim(h,c,'priceBy','price move line oddsRole rank role surface year');
 const sets=c.group(k||'price',all);
 summary(h,c,sets,'lxGroups','ผลจริงตาม'+(dims[k]||'ราคา'));
 const totals=[{key:'รวม',items:all},...sets].map(g=>({...g,t:L.priceStats(g.items)}));
 add(h,'div').id='lxPriceTable';
 c.table('lxPriceTable',['กลุ่ม','ตัดสินได้','ได้เต็ม','ได้ครึ่ง','คืน','เสียครึ่ง','เสียเต็ม','อัตราได้ถ่วงครึ่ง'],totals,({key,t})=>[key,t.graded,...['W','HW','P','HL','L'].map(x=>rate(t[x],t.graded)),t.rate==null?'—':pct(t.rate*100)]);
 hint(h,'อัตราได้ถ่วงครึ่งนับได้ครึ่งและเสียครึ่งเป็นครึ่งหน่วย ไม่นับคืนทุนและราคาที่ตัดสินไม่ได้');
 c.report.odds.grades=totals.map(g=>({key:g.key,...g.t}));
 if(linked.length){
  hint(h,tracked?'ใช้เฉพาะเวลาครั้งแรกและสุดท้ายที่พบก่อนเริ่มแข่ง แยกตามเจ้ามือ ตลาดและเส้น ไม่ระบุเป็นราคาเปิดหรือปิด':'ราคาเปิดหรือชุดแรกกับปิดต้องเป็นเจ้ามือ ตลาด ฝั่ง ช่วง หน่วย และเส้นเดียวกัน · ไฟล์ย้อนหลังบางชุดไม่มีเวลาเก็บราคา');
  summary(h,c,c.group('move',linked),'lxPrices','ทิศทางราคา');
  btn(h,'ดูคู่ราคาและรายนัด',()=>c.evidence(linked,tracked?'ราคาครั้งแรกและสุดท้ายที่พบ':'คู่ราคาเปิดและปิด'))
 }
}
function matrix(h,c){
 const {add,btn,hint,select,pct,fmt}=ui();
 const keys=available(c,'role surface level rank tableHalf gap prev prevWeek strength load relative year month season round league method opponent price line oddsRole move first oppHand indoor category'.split(' '));
 if(keys.length<2){hint(h,'มีข้อมูลแยกกลุ่มไม่ถึงสองมิติ');return}
 const controls=add(h,'div',null,'actions');
 const distinct=k=>c.group(k).length>1;
 const x=select(controls,'คอลัมน์','axisX',vals(keys),keys.find(distinct));
 const rest=keys.filter(k=>k!==x);
 const y=select(controls,'แถว','axisY',vals(rest),rest.find(distinct));
 const measure=select(controls,'แสดง','heat',[['rate','ชนะ'],['over','สูงกว่าเส้น'],['avg','ทำได้เฉลี่ย'],['odds','ผลตามราคาแบบถ่วงครึ่ง']],'rate');
 const cols=c.group(x),rows=c.group(y),cells=[],map=new Map();
 const value=(t,items)=>measure==='rate'?t.rate:measure==='over'?(t.points&&Number.isFinite(c.q.cut)?100*t.over/t.points:null):measure==='avg'?t.avg:(L.priceStats(items).rate??NaN)*100;
 let max=0;
 for(const row of rows)for(const cell of c.group(x,row.items)){
  const t=A.describe(cell.items),v=value(t,cell.items);
  const data={x:cell.key,y:row.key,n:t.n,value:Number.isFinite(v)?v:null,stats:t};
  cells.push(data);map.set(JSON.stringify([row.key,cell.key]),{data,items:cell.items});
  if(Number.isFinite(v)&&v>max)max=v;
 }
 const box=add(h,'div',null,'scroll lx-matrix'),table=add(box,'table');
 const head=table.createTHead().insertRow();add(head,'th',dims[y]+' / '+dims[x]);
 for(const col of cols.slice(0,12))add(head,'th',col.key);
 const body=table.createTBody();
 for(const row of rows.slice(0,20)){
  const line=body.insertRow();add(line,'th',row.key);
  for(const col of cols.slice(0,12)){
   const td=line.insertCell(),hit=map.get(JSON.stringify([row.key,col.key]));
   if(!hit){td.textContent='—';continue}
   const {data:d,items}=hit;
   const b=btn(td,measure==='avg'?fmt(d.value):pct(d.value),()=>c.evidence(items,row.key+' · '+col.key),'lx-cell');
   const v=d.value/(measure==='avg'?max:100);
   if(Number.isFinite(v)){b.style.backgroundColor='hsl(166 51% '+(96-68*v)+'%)';b.style.color=v>.63?'white':'#102e30'}
   const t=d.stats;
   add(b,'small',measure==='rate'?t.w+'/'+t.n:measure==='over'?t.over+'/'+t.points:measure==='avg'?t.points+' นัด':t.graded+' ตัดสิน');
  }
 }
 hint(h,'สีเข้มคือค่าสูง · เลือกช่องเพื่อดูรายนัด · แสดงสูงสุด 20 แถว × 12 คอลัมน์ เรียงตามจำนวนนัด CSV มีทุกกลุ่มที่มีผล'+(measure==='over'?' · เส้น '+fmt(c.q.cut)+' '+c.unit:''));
 c.report.matrix={x,y,measure,cells};
 btn(h,'ส่งออกตารางสี CSV',()=>c.csv('matrix',[dims[y],dims[x],measure,'นัด','ชนะ','เสมอ','แพ้','ตัดสินราคา','มีคะแนน'],cells.map(d=>[d.y,d.x,d.value,d.n,d.stats.w,d.stats.d,d.stats.l,d.stats.graded,d.stats.points])))
}
function assess(c){
 const {q,filters:f}=c;
 const blocked=c.privateMode&&Object.keys(f).length>0||q.priced||q.method||q.round&&P.fights.includes(c.sport)||f.move||f.first||
  ((f.rankMin||f.rankMax||f.rankEvidence||f.using||f.relative)&&c.series.some(e=>{
   const x=c.context(e).extra;
   return x.origin==='source'||x.added
  }));
 if(blocked)return {note:'ปิดการทดสอบเมื่อกรองเพิ่มร่วมกับไฟล์ส่วนตัว หรือคัดด้วยผลช่วงแรก วิธีจบ ยกจบ ราคาที่บังคับ หรือข้อมูลอันดับที่ไม่ยืนยันวันประกาศ โปรดล้างเงื่อนไขเหล่านี้'};
 const model=A.validate(c.series);
 return {...model,note:model.records.length?'ใช้ข้อมูลก่อนวันแข่งขันเท่านั้น แบ่งทดสอบทีละวันหลังมีประวัติ 20 นัด ใช้โอกาสชนะจากฟอร์ม 10 นัดล่าสุดเฉลี่ยกับฐานสะสม เปรียบเทียบผลชนะกับผลอื่น Brier ต่ำกว่าดีกว่า':'ประวัติไม่พอ ต้องมีอย่างน้อย 20 นัดก่อนวันแรกที่ทดสอบ'};
}
function report(h,c){
 const {hint,add,fmt,pct,diff,btn}=ui(),s=c.stats;
 const scores=number=>Number.isFinite(number)?number.toFixed(4):'—';
 const model=assess(c);
 const scope=[c.person.name,c.bank.name,c.period,c.unit,...c.labels].filter(Boolean);
 add(h,'p',scope.join(' · '));
 hint(h,'รุ่น '+(c.bank.local?'CSV':root.ResearchArchiveVersion)+' · เงื่อนไขเพิ่มเติม '+Object.keys(c.filters).length+' รายการ · วันที่ในชุด '+(s.dates?.join(' ถึง ')||'—'));
 tilebox(h,[['ชนะ',s.w+'/'+s.n+' · '+pct(s.rate)],['ต่างจากฐานปกติ',diff(s.rate,c.normal.rate)],['ทำได้ / เสีย',fmt(s.avg)+' / '+fmt(s.conceded)],['ช่วงชนะ 95%',s.interval?.map(x=>Math.round(x)+'%').join(' – ')||'—']]);
 const known=c.series.filter(e=>Number.isFinite(c.context(e).extra.oppRank)).length;
 const note='มีคะแนน '+s.points+' นัด · อันดับคู่แข่ง '+known+' นัด · มีราคา '+s.prices+' นัด · ตัดสินตามราคา '+s.graded+' นัด';
 hint(h,note);if(s.n<10)hint(h,'ตัวอย่างน้อย ควรขยายช่วงก่อนสรุป');
 const k=selectDim(h,c,'group','league role season year surface level rank gap prev opponent');
 if(k)summary(h,c,c.group(k),'lxGroups',dims[k]);
 add(h,'h3','ทดสอบย้อนหลังตามวัน');hint(h,model.note);
 if(model.records?.length){
  tilebox(h,[['ทดสอบจริง',model.records.length+' นัด'],['Brier ฟอร์มผสม',scores(model.loss)],['Brier ฐาน',scores(model.control)],['10 นัดล่าสุดลบ 10 ก่อน',scores(model.change)]]);
  const key=add(h,'div');key.id='lxCalibration';
  c.table(key.id,['ช่วงโอกาส','นัด','คาดเฉลี่ย','ชนะจริง'],model.calibration.filter(x=>x.n),x=>[x.range,x.n,pct(x.expected),pct(x.observed)]);
  btn(h,'ผลทดสอบรายนัด CSV',()=>c.csv('validation',['วันที่','รหัสนัด','คู่แข่ง','ฐานก่อนแข่ง','โอกาสชนะ','ฐานสะสม','ผลจริง','ความคลาดเคลื่อน','เทียบฐาน'],model.records.map(r=>[r.date,r.id,r.opponent,r.n,r.prediction,r.baseline,r.actual,r.error,r.control])));
 }
 hint(h,'การเลือกกลุ่มย้อนหลังมีผลต่อการประเมิน ไม่ใช่การรับรองผลครั้งถัดไป · CSV เก็บรายนัด JSON เก็บเงื่อนไข สรุปฟอร์มแยกกลุ่ม รายงานที่เปิด และข้อมูลประกอบ');
 btn(h,'พิมพ์รายงาน / PDF',()=>{
  const doc=document.body;doc.classList.add('lx-print');
  const cleanup=()=>doc.classList.remove('lx-print');root.addEventListener('afterprint',cleanup,{once:true});
  try{root.print()}finally{cleanup()}
 })
}
const tabs={smart,form,strength,matrix,competition,momentum,fatigue,odds,consistency};
function show(h,c){tabs[c.view](h,c)}
root.ResearchLensAnalysis={show,report,assess};
})(globalThis);
