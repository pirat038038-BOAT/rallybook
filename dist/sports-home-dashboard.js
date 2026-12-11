(()=>{'use strict';
const sports=[['football','ฟุตบอล','core'],['tennis','เทนนิส','tennis'],['basketball','บาสเกตบอล','core'],['volleyball','วอลเลย์บอล','core'],['badminton','แบดมินตัน','core'],['beachvolleyball','วอลเลย์บอลชายหาด','extra'],['futsal','ฟุตซอล','extra'],['baseball','เบสบอล','extra'],['hockey','ฮอกกี้น้ำแข็ง','extra'],['americanfootball','อเมริกันฟุตบอล','extra'],['snooker','สนุกเกอร์','extra'],['tabletennis','เทเบิลเทนนิส','extra'],['chess','หมากรุก',null]];
const paths={tennis:'daily/index.json',core:'sports-daily/index.json',extra:'sports-extra/index.json'};
const count=x=>Number.isSafeInteger(x)&&x>=0?x:null;
const validDay=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
function rows(feeds,date,now=Date.now()){
 return sports.map(([id,name,kind])=>{
 const root=feeds[kind],meta=kind==='tennis'?root:root?.sports?.[id],day=meta?.dates?.[date],matches=count(day?.matches),tournaments=count(day?.tournaments);
 const stamp=day?.checkedAt||(kind==='tennis'&&day?meta?.lastSuccessAt:null),age=now-Date.parse(stamp||''),stale=!Number.isFinite(age)||age<0||age>3600000,status=day?.connectionStatus||meta?.connectionStatus;
 const state=!kind?'planned':!root?'error':!meta?'unavailable':!day?'missing':status==='unavailable'?'unavailable':matches===null?'invalid':status==='partial'?'partial':matches===0?'zero':'available';
 return {id,name,kind,matches,tournaments,stamp,stale,state};
 });
}
function totals(rows){const supported=rows.filter(r=>r.kind),known=supported.filter(r=>r.matches!==null),t=supported.filter(r=>r.tournaments!==null);return {matches:known.length?known.reduce((n,r)=>n+r.matches,0):null,tournaments:t.length?t.reduce((n,r)=>n+r.tournaments,0):null,known:known.length,tournamentKnown:t.length,supported:supported.length,attention:supported.filter(r=>r.stale||!['available','zero'].includes(r.state)).length}}
if(typeof module!=='undefined'&&module.exports){module.exports={rows,totals,validDay};return}
const panel=document.getElementById('home-dashboard');if(!panel)return;
const q=s=>panel.querySelector(s),date=q('input'),refresh=q('button'),status=q('[role=status]'),body=q('tbody'),metrics=q('.home-metrics'),today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
date.value=today();let feeds={},loaded=false,epoch=0;
const fmt=v=>v===null?'—':v.toLocaleString('th-TH'),labels={planned:'ยังไม่เชื่อมฐานข้อมูล',error:'โหลดดัชนีไม่สำเร็จ',unavailable:'แหล่งข้อมูลไม่พร้อม',missing:'ไม่มี snapshot',invalid:'จำนวนไม่ยืนยัน',partial:'ข้อมูลบางส่วน',zero:'ดัชนีรายงาน 0',available:'มีข้อมูล'};
function el(tag,value){const n=document.createElement(tag);n.textContent=value;return n}
function draw(){if(!loaded||!validDay(date.value))return;const data=rows(feeds,date.value),t=totals(data);metrics.replaceChildren();body.replaceChildren();
 for(const [label,value] of [['แมตช์ตามดัชนี',fmt(t.matches)],['รายการตามดัชนี',fmt(t.tournaments)],['กีฬาที่ทราบจำนวนแมตช์',t.known+' / '+t.supported],['กีฬาที่ทราบจำนวนรายการ',t.tournamentKnown+' / '+t.supported],['กีฬาที่ต้องตรวจสอบ',t.attention+' / '+t.supported]]){const box=el('div','');box.append(el('small',label),el('strong',value));metrics.append(box)}
 for(const r of data){const tr=el('tr',''),name=el('th',r.name);name.scope='row';const state=el('td',labels[r.state]+(r.kind&&r.stale&&r.matches!==null?' · เวลาเกิน 1 ชม. / ไม่ยืนยัน':''));state.className=['available','zero'].includes(r.state)&&!r.stale?'hd-ok':'hd-warn';const stamp=Number.isFinite(Date.parse(r.stamp||''))?new Date(r.stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'—';const cell=el('td',''),a=el('a','เปิดศูนย์กีฬา');a.href='sport-center.html?sport='+r.id;cell.append(a);if(r.kind){const b=el('a','รายวัน');b.href=r.id==='tennis'?'index.html?section=daily&day='+date.value:'sports.html?sport='+r.id+'&date='+date.value;cell.append(b)}tr.append(name,el('td',fmt(r.matches)),el('td',fmt(r.tournaments)),state,el('td',stamp),cell);body.append(tr)}
 q('[data-overview]').href='daily-overview.html?date='+date.value;
}
async function load(){const n=++epoch;refresh.disabled=true;status.textContent='กำลังโหลดดัชนี 3 ชุด…';const result=await Promise.allSettled(Object.entries(paths).map(async([key,path])=>{const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);const data=await r.json();const obj=key==='tennis'?data?.dates:data?.sports;if(!obj||typeof obj!=='object'||Array.isArray(obj))throw Error('invalid index');return [key,data]}));if(n!==epoch)return;feeds=Object.fromEntries(result.filter(r=>r.status==='fulfilled').map(r=>r.value));loaded=true;refresh.disabled=false;status.textContent='โหลดดัชนี '+Object.keys(feeds).length+'/3 ชุด · ตรวจเมื่อ '+new Date().toLocaleString('th-TH',{timeZone:'Asia/Bangkok'});draw()}
date.addEventListener('change',draw);refresh.onclick=load;load();
})();