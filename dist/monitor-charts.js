/* Shared monitoring charts. No dependencies, no external data requests. */
(function(global){
'use strict';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function dailyModel(rows,options={}){
 const counts={scheduled:0,live:0,completed:0,other:0},outcomes={a:0,b:0,draw:0,unconfirmed:0},prices={priced:0,partial:0,missing:0,priceUnknown:0},groups=new Map();
 const supported=options.priceSupported!==false;
 for(const r of rows){
  const state=['scheduled','live','completed'].includes(r.status)?r.status:'other';counts[state]++;
  if(state==='completed'){
   const conflict=Array.isArray(r.sourceConflicts)?r.sourceConflicts.length>0:!!r.sourceConflicts;
   const winner=r.winner;
   outcomes[conflict?'unconfirmed':winner===1?'a':winner===2?'b':winner==='draw'?'draw':'unconfirmed']++;
  }
  const price=typeof options.priceState==='function'?options.priceState(r):'priceUnknown';
  prices[supported&&Object.hasOwn(prices,price)?price:'priceUnknown']++;
  const name=String(options.groupLabel?.(r)||'ไม่ระบุรายการ'),key=String(options.groupKey?.(r)||name);
  const item=groups.get(key)||{label:name,value:0};item.value++;groups.set(key,item);
 }
 const sorted=[...groups.values()].sort((a,b)=>b.value-a.value||a.label.localeCompare(b.label));
 const top=sorted.slice(0,12);if(sorted.length>12)top.push({label:'รายการอื่น '+(sorted.length-12)+' รายการ',value:sorted.slice(12).reduce((n,r)=>n+r.value,0)});
 return {total:rows.length,counts,outcomes,prices,tournaments:top,tournamentCount:sorted.length,priceSupported:supported};
}
function bars(title,items,denominator,unit='แมตช์'){
 const max=Math.max(1,Number.isFinite(denominator)?denominator:0,...items.map(r=>r.value));
 return '<section style="margin:12px 0;min-width:0"><h4>'+esc(title)+'</h4>'+items.map(r=>'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.label)+'</span><strong>'+r.value.toLocaleString('th-TH')+' '+esc(unit)+(denominator>0?' · '+(100*r.value/denominator).toFixed(1)+'%':'')+'</strong></div><svg role="img" aria-label="'+esc(r.label+' '+r.value+' '+unit)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px;display:block"><rect width="300" height="10" fill="currentColor" opacity=".10" rx="2"/><rect width="'+300*r.value/max+'" height="10" fill="'+(r.color||'#3973b6')+'" rx="2"/></svg></div>').join('')+'</section>';
}
function dailyHtml(model,date){
 if(!model.total)return '<h3>กราฟติดตามการแข่งขัน</h3><p>ยังไม่มีรายการในชุดข้อมูลตามตัวกรองนี้ ไม่ได้หมายความว่าไม่มีการแข่งขันจริง</p>';
 const labels=(obj,keys)=>keys.map(([k,label,color])=>({label,value:obj[k],color}));
 const status=bars('สถานะการแข่งขัน',labels(model.counts,[['scheduled','รอแข่งขัน','#7b8794'],['live','กำลังแข่ง ณ เวลาตรวจ','#b98219'],['completed','จบการแข่งขัน','#3973b6'],['other','อื่น ๆ / รอตรวจสอบ','#a4a4a4']]),model.total);
 const result=bars('ผลการแข่งขันที่จบแล้ว',labels(model.outcomes,[['a','ฝ่าย A ชนะ','#1767c5'],['b','ฝ่าย B ชนะ','#c53030'],['draw','เสมอ','#8b9199'],['unconfirmed','ผลยังไม่ยืนยัน','#b98219']]),model.counts.completed);
 const price=model.priceSupported?bars('ความครบถ้วนราคา A/B ที่บันทึกได้',labels(model.prices,[['priced','มีราคาทั้งสองฝ่าย','#3973b6'],['partial','มีราคาฝ่ายเดียว','#b98219'],['missing','ไม่พบราคา','#c53030'],['priceUnknown','ไม่ทราบ / ไม่ยืนยัน','#8b9199']]),model.total)+'<p>จำนวนราคา A/B ไม่ใช่การยืนยันว่าครบทุกตลาด ทุก Bookmaker หรือราคาใหม่ภายในหนึ่งชั่วโมง</p>':'<p>กีฬานี้ยังไม่รองรับข้อมูลราคา จึงไม่แสดงเป็นราคา 0%</p>';
 return '<h3>กราฟติดตามการแข่งขัน · '+esc(date||'')+'</h3><p>ตามตัวกรองตารางเดียวกัน · '+model.total+' แมตช์ · '+model.tournamentCount+' รายการ · ข้อมูลเฉพาะที่โหลดได้</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px">'+status+result+'</div>'+price+bars('จำนวนแมตช์แยกตามรายการ (12 รายการแรกตามจำนวน)',model.tournaments,model.total);
}
// Shared team history model: a selected identity, never team-name matching.
// Score units are explicit; compare only a sport's own final-score scale.
function historyModel(rows,key,sport){
 const units={football:'ประตู',basketball:'คะแนน',volleyball:'เซต',badminton:'เกม',tennis:'เซต'};
 const unit=units[sport]||null,counts={win:0,draw:0,loss:0},points=[];
 const score=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:typeof v==='string'&&/^\d+$/.test(v)&&Number.isSafeInteger(Number(v))?Number(v):null;
 const seen=new Set();
 for(const r of rows||[]){
  if(!key||!r||r.status!=='completed'||(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:!!r.sourceConflicts)||![1,2,'draw'].includes(r.winner))continue;
  const side=r.aKey===key&&r.bKey!==key?0:r.bKey===key&&r.aKey!==key?1:-1;
  if(side<0||!r.id||seen.has(r.id))continue;
  seen.add(r.id);
  const outcome=r.winner==='draw'?'draw':r.winner===side+1?'win':'loss';
  counts[outcome]++;
  const scores=Array.isArray(r.score)&&r.score.length===2?r.score.map(score):[null,null];
  const valid=unit&&scores.every(v=>v!==null);
  points.push({id:r.id,date:r.date,start:r.start,opponent:side===0?r.b:r.a,outcome,scored:valid?scores[side]:null,allowed:valid?scores[1-side]:null});
 }
 points.sort((a,b)=>(Date.parse(a.start)||0)-(Date.parse(b.start)||0)||String(a.id).localeCompare(String(b.id)));
 const valid=points.filter(p=>p.scored!==null);
 return {unit,counts,total:points.length,scoredMatches:valid.length,avgFor:valid.length?valid.reduce((n,p)=>n+p.scored,0)/valid.length:null,avgAgainst:valid.length?valid.reduce((n,p)=>n+p.allowed,0)/valid.length:null,points};
}
function historyHtml(m){
 if(!m.total)return '<h3>กราฟฟอร์มการแข่งขัน</h3><p>ยังไม่มีผลที่ยืนยันได้ตามตัวกรอง</p>';
 const result=bars('ผลชนะ / เสมอ / แพ้',[{label:'ชนะ',value:m.counts.win,color:'#1767c5'},{label:'เสมอ',value:m.counts.draw,color:'#8b9199'},{label:'แพ้',value:m.counts.loss,color:'#c53030'}],m.total);
 const p=m.points.slice(-25);
 let chart='';
 if(m.unit&&p.some(x=>x.scored!==null)){
  const w=Math.max(360,p.length*76+55),left=38,h=120,top=30,max=Math.max(1,...p.flatMap(x=>[x.scored??0,x.allowed??0])),step=(w-left-12)/p.length,y=v=>top+h-h*v/max;
  chart='<h4>สกอร์สุดท้าย '+esc(m.unit)+' · ล่าสุด '+p.length+' นัดในผลที่กรอง</h4><p><span style="color:#1767c5">■ ฝ่ายที่เลือก</span> · <span style="color:#c53030">■ คู่แข่ง</span> · — ไม่มีสกอร์ที่ใช้คำนวณได้</p><div style="overflow-x:auto"><svg role="img" aria-label="เปรียบเทียบสกอร์ฝ่ายที่เลือกและคู่แข่ง" viewBox="0 0 '+w+' 190" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const tick of [...new Set([0,Math.round(max/2),max])])chart+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="32" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
  p.forEach((row,i)=>{const x=left+(i+.5)*step;
   if(row.scored===null)chart+='<text x="'+x+'" y="140" text-anchor="middle" fill="currentColor">—</text>';
   else [[row.scored,'#1767c5',-24],[row.allowed,'#c53030',2]].forEach(([v,color,offset])=>{chart+='<rect x="'+(x+offset)+'" y="'+y(v)+'" width="22" height="'+(h*v/max)+'" fill="'+color+'"><title>'+esc(row.date+' · '+row.opponent+' · '+v+' '+m.unit)+'</title></rect><text x="'+(x+offset+11)+'" y="'+(y(v)-5)+'" text-anchor="middle" font-size="10" fill="currentColor">'+v+'</text>'});
   chart+='<text x="'+x+'" y="170" text-anchor="middle" font-size="10" fill="currentColor">'+esc(String(row.date||'').slice(5))+'</text>';
  });
  chart+='</svg></div>';
 }else chart='<p>ยังไม่มีสกอร์ที่ยืนยันได้และมีหน่วยสอดคล้องสำหรับสร้างกราฟ</p>';
 return '<h3>กราฟฟอร์มการแข่งขัน · ตามตัวกรองประวัติ</h3>'+result+'<p>สกอร์ที่ใช้คำนวณได้ '+m.scoredMatches+' / '+m.total+' นัด'+(m.scoredMatches?' · เฉลี่ยฝ่ายที่เลือก '+m.avgFor.toFixed(2)+' / คู่แข่ง '+m.avgAgainst.toFixed(2)+' '+esc(m.unit):'')+'</p>'+chart+'<p>ยอดรวมตามผลที่กรองทั้งหมด กราฟรายนัดแสดงล่าสุดไม่เกิน 25 นัด · ไม่ใช่สถิติครบทุกแมตช์ในโลก</p>';
}
// Standings are a snapshot, not a ranking history. Keep groups and scopes separate.
function standingsModel(table,options={}){
 const split=['overall','home','away'].includes(options.split)?options.split:'overall',groups=new Map();
 const fields=['rank','played','wins','draws','losses','points','for','against','difference'];
 const num=(v,k)=>{const n=typeof v==='number'?v:typeof v==='string'&&/^-?\d+(?:\.\d+)?$/.test(v)?Number(v):NaN;return Number.isFinite(n)&&(k==='difference'||k==='points'||n>=0)&&(k!=='rank'||Number.isInteger(n)&&n>0)?n:null};
 for(const r of table?.rows||[]){
  if(options.group&&r.scope!==options.group)continue;
  const scope=r.scope||'',season=r.season||'',key=JSON.stringify([scope,season]),view=r.views?.[split]||(split==='overall'?r:{});
  if(!groups.has(key))groups.set(key,{scope,season,rows:[]});
  groups.get(key).rows.push({name:r.name||'ไม่ระบุ',key:r.teamKey,values:Object.fromEntries(fields.map(k=>[k,num(view[k],k)]))});
 }
 return {split,league:table?.leagueName||'',checkedAt:table?.checkedAt||null,groups:[...groups.values()].map(g=>({...g,rows:g.rows.sort((a,b)=>(a.values.rank??Infinity)-(b.values.rank??Infinity)||a.name.localeCompare(b.name))}))};
}
function standingsHtml(model,metric='points'){
 const names={rank:'อันดับ',played:'แข่ง',wins:'ชนะ',draws:'เสมอ',losses:'แพ้',points:'คะแนนตาราง',for:'ได้',against:'เสีย',difference:'ผลต่าง'};
 if(!Object.hasOwn(names,metric))metric='points';
 const head='<h3>กราฟตารางลีก · '+esc(model.league)+'</h3>';
 if(!model.groups.length)return head+'<p>ยังไม่มีตารางที่ยืนยันได้</p>';
 return head+'<p>'+esc(model.split)+' · ตรวจ '+esc(model.checkedAt||'—')+' · '+esc(names[metric])+' · แยกกลุ่มและฤดูกาล · — ไม่มีข้อมูล ไม่ใช่ 0'+(metric==='rank'?' · อันดับน้อยดีกว่า (เรียงอันดับ 1 ก่อน)':'')+'</p>'+model.groups.map(g=>{
  const valid=g.rows.filter(r=>r.values[metric]!==null),max=Math.max(1,...valid.map(r=>Math.abs(r.values[metric]))),signed=valid.some(r=>r.values[metric]<0);
  return '<h4>'+esc(g.scope||'ไม่ระบุกลุ่ม')+' · '+esc(g.season||'ไม่ระบุฤดูกาล')+'</h4><p>มีค่า '+valid.length+' / '+g.rows.length+' ทีม</p><div style="max-height:520px;overflow:auto">'+g.rows.map(r=>{
   const v=r.values[metric],width=v===null?0:Math.abs(v)/max*(signed?150:300),x=signed?(v<0?150-width:150):0;
   return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.name)+'</span><strong>'+esc(v??'—')+'</strong></div>'+(v===null?'':'<svg role="img" aria-label="'+esc(r.name+' '+names[metric]+' '+v)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px;display:block"><rect width="300" height="10" fill="currentColor" opacity=".10"/>'+(signed?'<line x1="150" x2="150" y1="0" y2="10" stroke="currentColor"/>':'')+'<rect x="'+x+'" width="'+width+'" height="10" fill="'+(v<0?'#c53030':metric==='losses'?'#c53030':metric==='draws'?'#8b9199':'#1767c5')+'"/></svg>')+'</div>';
  }).join('')+'</div>';
 }).join('');
}
// Count records with each unresolved field, not global coverage percentages.
// One record may have several missing fields; deduplicate repeated field keys.
function coverageModel(rows,labels={}){
 const fields=new Map(),genders={men:0,women:0,mixed:0,unknown:0};
 let noFieldList=0;
 for(const r of rows||[]){
  const gender=['men','women','mixed'].includes(r?.gender)?r.gender:'unknown';genders[gender]++;
  const keys=Array.isArray(r?.missingFields)?[...new Set(r.missingFields.filter(k=>typeof k==='string'&&k.trim()))]:[];
  if(!keys.length)noFieldList++;
  for(const key of keys)fields.set(key,(fields.get(key)||0)+1);
 }
 const ranked=[...fields].map(([key,value])=>({key,label:Object.hasOwn(labels,key)?String(labels[key]):key,value,color:'#c53030'})).sort((a,b)=>b.value-a.value||a.key.localeCompare(b.key));
 return {total:(rows||[]).length,fields:ranked,genders,noFieldList};
}
function coverageHtml(m,kind,checkedAt){
 const head='<h3>กราฟติดตามช่องข้อมูลที่รอตรวจสอบ</h3><p>'+esc(kind||'')+' · ตรวจล่าสุด '+esc(checkedAt||'—')+' · ตามตัวกรองเดียวกับตาราง</p>';
 if(!m.total)return head+'<p>ไม่พบรายการที่ต้องตรวจสอบในชุดข้อมูลตามตัวกรอง ไม่ใช่หลักฐานว่าฐานข้อมูลทั้งหมดครบถ้วน</p>';
 const genderItems=[['men','ชาย'],['women','หญิง'],['mixed','คู่ผสม'],['unknown','ไม่ระบุ']].map(([key,label])=>({label,value:m.genders[key]}));
 return head+'<p>ฐานคำนวณ '+m.total+' รายการที่ต้องตรวจสอบ (ไม่ใช่จำนวนรายการทั้งหมดในฐานข้อมูล) · หนึ่งรายการอาจขาดหลายช่อง จึงไม่รวมเปอร์เซ็นต์เป็น 100%</p>'+(m.fields.length?bars('ช่องข้อมูลที่รอตรวจสอบ แยกตามประเภท',m.fields,m.total,'รายการ'):'<p>ไม่มีรายการช่องข้อมูลที่ระบุไว้</p>')+bars('จำนวนรายการรอตรวจสอบ แยกตามเพศ',genderItems,m.total,'รายการ')+(m.noFieldList?'<p>ไม่ระบุช่องที่ขาด '+m.noFieldList+' รายการ · ต้องตรวจสอบเพิ่มเติม</p>':'');
}
global.RallybookMonitorCharts=Object.freeze({dailyModel,dailyHtml,bars,historyModel,historyHtml,standingsModel,standingsHtml,coverageModel,coverageHtml});
if(typeof module!=='undefined'&&module.exports)module.exports=global.RallybookMonitorCharts;
})(typeof window!=='undefined'?window:globalThis);
