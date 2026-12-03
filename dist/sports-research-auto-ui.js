(()=>{'use strict';
const A=window.RallybookResearchAuto,$=id=>document.getElementById('auto-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n},fmt=v=>v==null?'—':typeof v==='number'?String(v):String(v),pct=v=>v==null?'—':v.toFixed(2)+'%',metric=v=>v==null?'—':v.toFixed(4),thai=v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?new Date(v).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'—';
let report=null,epoch=0,ctrl=null;
function table(host,heads,rows){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rows){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
function render(){
 if(!report)return;const now=Date.now(),state=A.freshness(report,now),fresh=A.freshOdds(report,now);
 $('status').textContent=(state==='current'?'รายงานคำนวณภายใน 60 นาที':state==='stale'?'รายงานเกิน 60 นาที — ข้อมูลเก่า':'เวลาไม่สอดคล้อง')+' · Generated '+thai(report.generatedAt)+' · Tennis index '+thai(report.indexAt)+' · Sports index '+thai(report.sportsIndexAt)+' · Health '+thai(report.healthAt)+' · Odds report '+thai(report.oddsAt);
 $('window').textContent='Training '+report.window.from+' ถึงก่อน '+report.window.split+' · Test '+report.window.split+' ถึง '+report.window.to+' · 90 วัน · เลือก scope จาก Training เท่านั้น';
 table($('sports'),['Sport','Analysis status','Archive generated/source','Provider / gender / discipline','Accepted in window','Train','Test candidates','Test eligible','Ratings','Snapshot Match','Snapshot priced','Snapshot %','Fresh primary %','Missing archive days'],report.sports.map(s=>[s.sport,s.status,thai(s.archiveAt),s.scope?Object.values(s.scope).join(' / '):'—',fmt(s.accepted),fmt(s.trainN),fmt(s.testCandidates),fmt(s.testN),fmt(s.ratings),fmt(s.snapshot?.matches),fmt(s.snapshot?.priced),pct(s.snapshot?.coverage),fresh?pct(s.fresh?.coverage):'—',s.missingDays.length]));
 table($('models'),['Sport','Model','N','Mean class Brier','Log loss','Accuracy %'],report.sports.flatMap(s=>s.models.map(m=>[s.sport,m.name,m.n,metric(m.brier),metric(m.logloss),pct(100*m.accuracy)])));
 $('errors').textContent='ข้อจำกัด: '+(report.errors.join(', ')||'ไม่มีข้อผิดพลาดในการอ่านที่รายงาน')+' · '+report.sports.filter(s=>s.status!=='ready').map(s=>s.sport+': '+s.status).join(', ');
 $('export').disabled=false;
}
async function load(){
 const token=++epoch;ctrl?.abort();ctrl=new AbortController();const active=ctrl;report=null;$('export').disabled=true;for(const k of ['sports','models','errors','window'])$(k).replaceChildren();$('status').textContent='กำลังอ่านรายงานจากคลังที่เผยแพร่แล้ว';const timer=setTimeout(()=>active.abort(),20000);
 try{const res=await fetch('/api/data/research/auto-analysis.json',{cache:'no-store',credentials:'omit',redirect:'error',signal:active.signal});if(!res.ok)throw Error('HTTP '+res.status);const raw=await res.text();if(raw.length>1000000)throw Error('Report too large');const value=A.validate(JSON.parse(raw));if(token!==epoch)return;report=value;render()}catch(e){if(token===epoch)$('status').textContent='ยังอ่านรายงานไม่ได้: '+e.message+' · ไม่แสดงผลสมมติ'}finally{clearTimeout(timer)}
}
$('reload').onclick=load;$('export').onclick=()=>{if(!report)return;const u=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'})),a=el('a',undefined,document.body);a.href=u;a.download='research-auto-analysis.json';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};
load();setInterval(()=>{if(document.visibilityState==='visible')load()},300000);setInterval(()=>{if(report)render()},30000);
})();