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
 const max=Math.max(1,...items.map(r=>r.value));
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
global.RallybookMonitorCharts=Object.freeze({dailyModel,dailyHtml,bars});
if(typeof module!=='undefined'&&module.exports)module.exports=global.RallybookMonitorCharts;
})(typeof window!=='undefined'?window:globalThis);
