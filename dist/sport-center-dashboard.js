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
if(typeof module!=='undefined'&&module.exports){module.exports={summarize,pathFor};return}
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
async function load(){status.textContent='กำลังโหลดดัชนี…';metrics.replaceChildren();try{const response=await fetch(path,{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);const m=summarize(await response.json(),id,today);
card('แมตช์วันนี้',fmt(m.matches),daily(today));card('รายการวันนี้',fmt(m.tournaments),overview);card('แมตช์ย้อนหลังในดัชนี',fmt(m.previous.matches),overview);card('แมตช์ล่วงหน้าในดัชนี',fmt(m.future.matches),overview);card('วันที่ย้อนหลังที่มีจำนวน',fmt(m.previous.days));card('วันที่ล่วงหน้าที่มีจำนวน',fmt(m.future.days));
const stamp=Number.isFinite(Date.parse(m.stamp||''))?new Date(m.stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ระบุ';
status.textContent='วันที่ '+today+' · ตรวจข้อมูลล่าสุด '+stamp+(m.stale?' · เวลาเกิน 1 ชม. / ไม่ยืนยัน':'')+(m.status==='partial'?' · ข้อมูลบางส่วน':m.status==='unavailable'?' · แหล่งข้อมูลไม่พร้อม':'')+(m.matches===null?' · ยังไม่ทราบจำนวนวันนี้':'')+' · ช่วงดัชนี '+(m.first||'—')+' ถึง '+(m.last||'—');
}catch(e){status.textContent='โหลดดัชนีไม่สำเร็จ · '+e.message;const retry=document.createElement('button');retry.textContent='ลองใหม่';retry.type='button';retry.onclick=load;metrics.append(retry)}}
load();
})();