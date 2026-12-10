(()=>{'use strict';
const core=new Set(['football','basketball','volleyball','badminton']),extra=new Set(['baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']);
const pathFor=id=>id==='tennis'?'daily/index.json':core.has(id)?'sports-daily/index.json':extra.has(id)?'sports-extra/index.json':null;
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const validDay=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
function summarize(root,id,day,now=Date.now()){
 const meta=id==='tennis'?root:root?.sports?.[id];
 if(!meta||!meta.dates||typeof meta.dates!=='object'||Array.isArray(meta.dates))throw Error('ไม่พบดัชนีของกีฬานี้');
 const rows=Object.entries(meta.dates).filter(([d])=>validDay(d)).sort(([a],[b])=>a.localeCompare(b));
 const snapshot=meta.dates[day],stamp=snapshot?.checkedAt||(id==='tennis'&&snapshot?meta.lastSuccessAt:null),age=now-Date.parse(stamp||'');
 const total=predicate=>{const values=rows.filter(([d])=>predicate(d)).map(([,v])=>count(v?.matches)).filter(v=>v!==null);return {days:values.length,matches:values.length?values.reduce((a,b)=>a+b,0):null}};
 return {matches:count(snapshot?.matches),tournaments:count(snapshot?.tournaments),stamp,stale:!Number.isFinite(age)||age<0||age>3600000,status:snapshot?.connectionStatus||meta.connectionStatus||null,previous:total(d=>d<day),future:total(d=>d>day),first:rows[0]?.[0],last:rows.at(-1)?.[0]};
}
function aggregate(root,id,start,end,period,metric){
 const dates=(id==='tennis'?root:root?.sports?.[id])?.dates;
 if(!dates||!validDay(start)||!validDay(end)||start>end||!['day','week','month','year'].includes(period)||!['matches','tournaments'].includes(metric))return [];
 const groups=new Map(),limit=3660;let cursor=new Date(start+'T00:00:00Z'),n=0;
 while(cursor.toISOString().slice(0,10)<=end&&n++<limit){
  const d=cursor.toISOString().slice(0,10),monday=new Date(cursor);monday.setUTCDate(monday.getUTCDate()-((monday.getUTCDay()+6)%7));
  const key=period==='year'?d.slice(0,4):period==='month'?d.slice(0,7):period==='week'?monday.toISOString().slice(0,10):d;
  if(!groups.has(key))groups.set(key,{key,first:d,last:d,known:0,days:0,sum:0});
  const g=groups.get(key),v=count(dates[d]?.[metric]);g.last=d;g.days++;if(v!==null){g.known++;g.sum+=v}cursor.setUTCDate(cursor.getUTCDate()+1);
 }
 if(cursor.toISOString().slice(0,10)<=end)throw Error('เลือกช่วงไม่เกิน 3,660 วัน');
 return [...groups.values()].map(g=>({...g,value:g.known?g.sum:null}));
}
if(typeof module!=='undefined'&&module.exports){module.exports={summarize,pathFor,aggregate};return}
const id=new URLSearchParams(location.search).get('sport'),section=document.getElementById(id||'');if(!section?.classList.contains('center'))return;
const path=pathFor(id),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const panel=document.createElement('section');panel.className='sc-dashboard';panel.setAttribute('aria-label','Dashboard ภาพรวมกีฬา');panel.innerHTML='<h2>Dashboard · ภาพรวมข้อมูล</h2><p role="status"></p><div class="sc-metrics"></div><p class="sc-note">ยอดตามดัชนีหลักที่บันทึกไว้ ไม่รวมข้อมูลเสริม MoviOdds และไม่ใช่จำนวนทั่วโลก · — คือไม่ทราบ</p>';
section.querySelector('.intro').after(panel);
const status=panel.querySelector('[role=status]'),metrics=panel.querySelector('.sc-metrics');
if(!path){status.textContent='ยังไม่มีดัชนีการแข่งขันสำหรับกีฬานี้';return}
const daily=d=>id==='tennis'?'index.html?section=daily&day='+d:'sports.html?sport='+id+'&date='+d;
const overview='daily-overview.html?sports='+id+'&date='+today;
const fmt=v=>v==null?'—':v.toLocaleString('th-TH');
function card(label,value,url){const n=document.createElement(url?'a':'div');if(url)n.href=url;const small=document.createElement('small'),strong=document.createElement('strong');small.textContent=label;strong.textContent=value;n.append(small,strong);metrics.append(n)}
function chart(root){
 const old=panel.querySelector('.sc-chart');if(old)old.remove();
 const box=document.createElement('section');box.className='sc-chart';
 box.innerHTML='<h2>แนวโน้มการแข่งขันตามช่วงเวลา</h2><div class="sc-chart-controls"><label>เริ่ม <input type="date" data-from></label><label>สิ้นสุด <input type="date" data-to></label><label>ช่วง <select data-period><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option><option value="year">รายปี</option></select></label><label>ตัวชี้วัด <select data-metric><option value="matches">จำนวนแมตช์</option><option value="tournaments">จำนวนรายการ-วัน</option></select></label><button type="button" data-apply>แสดงกราฟ</button></div><p class="sc-note">จำนวนรายการ-วันคือผลรวมจำนวนรายการในแต่ละวัน ไม่ใช่จำนวนทัวร์นาเมนต์ที่ไม่ซ้ำ · ช่วงที่ข้อมูลขาดแสดง —</p><p role="status"></p><div class="sc-bars"></div>';
 panel.append(box);
 const q=sel=>box.querySelector(sel),d=new Date(today+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-29);
 q('[data-from]').value=d.toISOString().slice(0,10);q('[data-to]').value=today;
 function render(){
  const bars=q('.sc-bars'),notice=q('[role=status]');bars.replaceChildren();
  try{const rows=aggregate(root,id,q('[data-from]').value,q('[data-to]').value,q('[data-period]').value,q('[data-metric]').value);
  if(!rows.length){notice.textContent='กรุณาเลือกช่วงวันที่ถูกต้อง';return}
  if(rows.length>366){notice.textContent='ช่วงกราฟยาวเกินไป กรุณาเลือกช่วงรายสัปดาห์ เดือน หรือปี';return}
  const max=Math.max(1,...rows.map(g=>g.value??0));notice.textContent='แสดง '+rows.length+' ช่วง · วันที่มีข้อมูล '+rows.reduce((n,g)=>n+g.known,0)+' / '+rows.reduce((n,g)=>n+g.days,0);
  for(const g of rows){const row=document.createElement('div');row.className='sc-bar-row';const a=document.createElement('a');a.href=g.first===g.last?daily(g.first):'daily-overview.html?sports='+id+'&date='+g.first;a.textContent=g.key;const track=document.createElement('div');track.className='sc-bar-track';const bar=document.createElement('span');bar.className='sc-bar-fill';bar.style.width=(100*(g.value??0)/max)+'%';track.append(bar);const val=document.createElement('strong');val.textContent=fmt(g.value)+(g.known<g.days?' *':'');val.title=g.known+' / '+g.days+' วันที่มีข้อมูล';row.append(a,track,val);bars.append(row)}
  }catch(e){notice.textContent=e.message}
 }
 q('[data-apply]').onclick=render;render();
}
async function load(){status.textContent='กำลังโหลดดัชนี…';metrics.replaceChildren();try{const response=await fetch(path,{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);const root=await response.json(),m=summarize(root,id,today);
card('แมตช์วันนี้',fmt(m.matches),daily(today));card('รายการวันนี้',fmt(m.tournaments),overview);card('แมตช์ย้อนหลังในดัชนี',fmt(m.previous.matches),overview);card('แมตช์ล่วงหน้าในดัชนี',fmt(m.future.matches),overview);card('วันที่ย้อนหลังที่มีจำนวน',fmt(m.previous.days));card('วันที่ล่วงหน้าที่มีจำนวน',fmt(m.future.days));
const stamp=Number.isFinite(Date.parse(m.stamp||''))?new Date(m.stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ระบุ';
status.textContent='วันที่ '+today+' · ตรวจข้อมูลล่าสุด '+stamp+(m.stale?' · เวลาเกิน 1 ชม. / ไม่ยืนยัน':'')+(m.status==='partial'?' · ข้อมูลบางส่วน':m.status==='unavailable'?' · แหล่งข้อมูลไม่พร้อม':'')+(m.matches===null?' · ยังไม่ทราบจำนวนวันนี้':'')+' · ช่วงดัชนี '+(m.first||'—')+' ถึง '+(m.last||'—');
chart(root);
}catch(e){status.textContent='โหลดดัชนีไม่สำเร็จ · '+e.message;const retry=document.createElement('button');retry.textContent='ลองใหม่';retry.type='button';retry.onclick=load;metrics.append(retry)}}
load();
})();