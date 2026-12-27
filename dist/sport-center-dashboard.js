(()=>{'use strict';
const core=new Set(['football','basketball','volleyball','badminton']),extra=new Set(['baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']);
const pathFor=id=>id==='tennis'?'daily/index.json':core.has(id)?'sports-daily/index.json':extra.has(id)?'sports-extra/index.json':null;
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const validDay=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
// Use one board per Bangkok day. Never sum two providers for the same day.
function tennisIndex(root){
 if(!root?.dates||!root.tennisProfiles?.liveDays)return root;
 const dates={...root.dates};
 for(const [day,r] of Object.entries(root.tennisProfiles.liveDays)){
  if(validDay(day)&&count(r?.matches)>0&&Number.isFinite(Date.parse(r.checkedAt))&&(!dates[day]||day>root.asOf||r.netCount>0))
   dates[day]={...r,liveTennis:true};
 }
 return {...root,dates};
}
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
function detailSummary(doc,id){
 if(!Array.isArray(doc?.matches))throw Error('รูปแบบข้อมูลการแข่งขันไม่ถูกต้อง');
 const tennis=id==='tennis',seen=new Set(),participants=new Set(),events=new Set();
 const out={rows:doc.matches.length,scheduled:0,live:0,completed:0,other:0,duplicateIds:0,missingIds:0,missingSides:0,missingEvents:0};
 const clean=v=>typeof v==='string'?v.trim():typeof v==='number'&&Number.isFinite(v)?String(v):'';
 for(const m of doc.matches){
  if(tennis?(!Array.isArray(m)||m.length<6):(!m||typeof m!=='object'||Array.isArray(m)))throw Error('พบแถวการแข่งขันที่ไม่ถูกต้อง');
  const key=clean(tennis?m[0]:m.id),state=tennis?m[5]:m.status;
  if(!key)out.missingIds++;else if(seen.has(key))out.duplicateIds++;else seen.add(key);
  out[['scheduled','live','completed'].includes(state)?state:'other']++;
  const sides=tennis?[m[3],m[4]]:[m.a,m.b];let absent=false;
  for(const v of sides){const name=clean(v);if(!name||name==='ไม่ระบุชื่อ')absent=true;else participants.add(name)}
  if(absent)out.missingSides++;
  const event=tennis?clean(m[2]):clean(m.competition);
  if(event)events.add(tennis?event:JSON.stringify([clean(m.country),event]));else out.missingEvents++;
 }
 return {...out,participantKeys:participants.size,eventKeys:events.size};
}
function detailPath(id,day){if(!validDay(day)||!pathFor(id))return null;return id==='tennis'?'daily/dates/'+day+'.json.gz':(core.has(id)?'sports-daily':'sports-extra')+'/'+id+'/'+day+'.json.gz'}
// Session-local bounded cache; only validated summaries are retained, never raw match arrays.
function makeSummaryCache(limit=8,ttl=120000,clock=Date.now){
 const items=new Map(),pending=new Map();
 return {get(key,loader,force=false){
  const now=clock(),item=items.get(key);
  if(pending.has(key))return pending.get(key);
  if(!force&&item&&now>=item.at&&now-item.at<ttl){items.delete(key);items.set(key,item);return Promise.resolve({value:item.value,cached:true,at:item.at})}
  const request=Promise.resolve().then(loader).then(value=>{
   const at=clock();items.delete(key);items.set(key,{value,at});while(items.size>limit)items.delete(items.keys().next().value);
   return {value,cached:false,at};
  }).finally(()=>{if(pending.get(key)===request)pending.delete(key)});
  pending.set(key,request);return request;
 }};
}
if(typeof module!=='undefined'&&module.exports){module.exports={tennisIndex,summarize,pathFor,aggregate,detailSummary,detailPath,makeSummaryCache};return}
const query=new URLSearchParams(location.search),id=query.get('sport'),section=document.getElementById(id||'');if(!section?.classList.contains('center')||['football','basketball','volleyball','beachvolleyball','baseball','hockey','americanfootball','tabletennis'].includes(id))return;
const path=pathFor(id),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
let selectedDay=validDay(query.get('date'))?query.get('date'):today;
const panel=document.createElement('section');panel.className='sc-dashboard';panel.setAttribute('aria-label','Dashboard ภาพรวมกีฬา');panel.innerHTML='<h2>Dashboard · ภาพรวมข้อมูล</h2><p role="status"></p><div class="sc-metrics"></div><p class="sc-note">ยอดตามดัชนีหลักที่บันทึกไว้ ไม่รวมข้อมูลเสริม MoviOdds และไม่ใช่จำนวนทั่วโลก · — คือไม่ทราบ</p>';
section.querySelector('.intro').after(panel);
const status=panel.querySelector('[role=status]'),metrics=panel.querySelector('.sc-metrics');
if(!path){status.textContent='ยังไม่มีดัชนีการแข่งขันสำหรับกีฬานี้';return}
const daily=d=>id==='tennis'?'index.html?section=daily&day='+d:'sports.html?sport='+id+'&date='+d;
const overview=d=>'daily-overview.html?sports='+id+'&date='+d;
const fmt=v=>v==null?'—':v.toLocaleString('th-TH');
function card(label,value,url){const n=document.createElement(url?'a':'div');if(url)n.href=url;const small=document.createElement('small'),strong=document.createElement('strong');small.textContent=label;strong.textContent=value;n.append(small,strong);metrics.append(n)}
function chart(root){
 const old=panel.querySelector('.sc-chart');if(old)old.remove();
 const box=document.createElement('section');box.className='sc-chart';
 box.innerHTML='<h2>แนวโน้มการแข่งขันตามช่วงเวลา</h2><div class="sc-chart-controls"><label>เริ่ม <input type="date" data-from></label><label>สิ้นสุด <input type="date" data-to></label><label>ช่วง <select data-period><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option><option value="year">รายปี</option></select></label><label>ตัวชี้วัด <select data-metric><option value="matches">จำนวนแมตช์</option><option value="tournaments">จำนวนรายการ-วัน</option></select></label><button type="button" data-apply>แสดงกราฟ</button></div><p class="sc-note">จำนวนรายการ-วันคือผลรวมจำนวนรายการในแต่ละวัน ไม่ใช่จำนวนทัวร์นาเมนต์ที่ไม่ซ้ำ · ช่วงที่ข้อมูลขาดแสดง —</p><p role="status"></p><div class="sc-bars"></div>';
 panel.append(box);
 const q=sel=>box.querySelector(sel),d=new Date(selectedDay+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-29);
 q('[data-from]').value=d.toISOString().slice(0,10);q('[data-to]').value=selectedDay;
 function render(){
  const bars=q('.sc-bars'),notice=q('[role=status]');bars.replaceChildren();
  try{const rows=aggregate(root,id,q('[data-from]').value,q('[data-to]').value,q('[data-period]').value,q('[data-metric]').value);
  if(!rows.length){notice.textContent='กรุณาเลือกช่วงวันที่ถูกต้อง';return}
  if(rows.length>366){notice.textContent='ช่วงกราฟยาวเกินไป กรุณาเลือกช่วงรายสัปดาห์ เดือน หรือปี';return}
  const max=Math.max(1,...rows.map(g=>g.value??0));notice.textContent='แสดง '+rows.length+' ช่วง · วันที่มีข้อมูล '+rows.reduce((n,g)=>n+g.known,0)+' / '+rows.reduce((n,g)=>n+g.days,0);
  const fragment=document.createDocumentFragment();for(const g of rows){const row=document.createElement('div');row.className='sc-bar-row';const a=document.createElement('a');a.href=g.first===g.last?daily(g.first):'daily-overview.html?sports='+id+'&date='+g.first;a.textContent=g.key;const track=document.createElement('div');track.className='sc-bar-track';const bar=document.createElement('span');bar.className='sc-bar-fill';bar.style.width=(100*(g.value??0)/max)+'%';track.append(bar);const val=document.createElement('strong');val.textContent=fmt(g.value)+(g.known<g.days?' *':'');val.title=g.known+' / '+g.days+' วันที่มีข้อมูล';row.append(a,track,val);fragment.append(row)}bars.append(fragment);
  }catch(e){notice.textContent=e.message}
 }
 q('[data-apply]').onclick=render;render();
}
const detailCache=makeSummaryCache();
function detailPanel(root){
 const box=document.createElement('section');box.className='sc-chart';
 box.innerHTML='<h2>ตรวจฐานข้อมูลการแข่งขันรายวัน</h2><div class="sc-chart-controls"><label>วันที่ <input type="date" data-detail-day></label><button type="button" data-detail-load>โหลดรายละเอียด</button><button type="button" data-detail-force>โหลดใหม่จากแหล่งข้อมูล</button></div><p role="status">เลือกวันที่แล้วกดโหลด เพื่อตรวจจำนวนจริงจากไฟล์รายละเอียด</p><div class="sc-metrics"></div><p class="sc-note">นับแถว snapshot หลัก รวมแถวซ้ำถ้ามี · จำนวนฝ่ายแข่งขันคือรหัสหรือชื่อที่ไม่ซ้ำในวันเดียว ไม่ใช่จำนวนผู้เล่นรายบุคคลหรือทะเบียนทีมทั้งหมด · ไม่รวม MoviOdds</p><a data-detail-link>เปิดตารางการแข่งขัน</a><div data-quality-breakdown></div>';
 panel.append(box);const q=sel=>box.querySelector(sel),date=q('[data-detail-day]'),button=q('[data-detail-load]'),status=q('[role=status]'),grid=q('.sc-metrics'),link=q('[data-detail-link]');date.value=selectedDay;link.href=daily(selectedDay);
 let epoch=0;const force=q('[data-detail-force]'),breakdown=q('[data-quality-breakdown]');
 date.onchange=()=>{epoch++;button.disabled=force.disabled=false;grid.replaceChildren();breakdown.replaceChildren();status.textContent='กดโหลดรายละเอียดของวันที่เลือก';if(validDay(date.value)){link.href=daily(date.value);link.hidden=false}else link.hidden=true};
 async function readDetail(forceRefresh=false){const day=date.value,isLive=id==='tennis'&&validDay(day)&&root.dates[day]?.liveTennis,path=isLive?(root.dates[day].netCount?'tennis-net/':'live-tennis-daily/tennis/')+day+'.json.gz':detailPath(id,day);if(!path){status.textContent='วันที่ไม่ถูกต้อง';return}const n=++epoch;button.disabled=force.disabled=true;grid.replaceChildren();breakdown.replaceChildren();status.textContent='กำลังโหลดรายละเอียด…';
 try{const entry=await detailCache.get(path,async()=>{const response=await fetch(path,{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);const bytes=await response.arrayBuffer(),head=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));const doc=head[0]===31&&head[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));
 if(doc.date&&doc.date!==day)throw Error('วันที่ snapshot ไม่ตรง');if(doc.sport&&doc.sport!==id)throw Error('ชนิดกีฬาไม่ตรง');
 if(isLive){
  if(doc.provider==='TennisExplorer.net'&&doc.date===day&&Array.isArray(doc.summary))return detailSummary({matches:doc.summary},id);
  if(doc.provider!=='LiveTennisAPI'||doc.date!==day||doc.sport!=='tennis'||!Array.isArray(doc.matches))throw Error('ไม่พบข้อมูลตามวันที่เลือก');
  return detailSummary({matches:doc.matches.map(r=>[r.id,r.time,r.competition,r.a,r.b,r.status])},id);
 }
 return {...detailSummary(doc,id),quality:window.RallybookDashboardQuality?.summarize(doc,id)}},forceRefresh);if(n!==epoch)return;const m=entry.value,indexed=count((id==='tennis'?root:root?.sports?.[id])?.dates?.[day]?.matches);
 for(const [label,value] of [['แถวการแข่งขัน',m.rows],['รอแข่งขัน',m.scheduled],['กำลังแข่ง ณ snapshot',m.live],['จบการแข่งขัน',m.completed],['สถานะอื่น',m.other],['ฝ่ายแข่งขันไม่ซ้ำ',m.participantKeys],['รหัส/ชื่อรายการไม่ซ้ำ',m.eventKeys],['ID ซ้ำ',m.duplicateIds],['ไม่มี ID',m.missingIds],['ขาดฝ่ายแข่งขัน',m.missingSides],['ขาดรายการ',m.missingEvents],['ผลต่างจากดัชนี',indexed===null?null:m.rows-indexed]]){const card=document.createElement('div'),small=document.createElement('small'),strong=document.createElement('strong');small.textContent=label;strong.textContent=fmt(value);card.append(small,strong);grid.append(card)}
 if(m.quality){const a=m.quality;
 const title=document.createElement('h3');title.textContent='วิเคราะห์รายละเอียด · เพศ ประเทศ ลีก และราคา';breakdown.append(title);
 const note=document.createElement('p');note.className='sc-note';note.textContent='ราคา A/B จาก snapshot หลัก · ไม่รวม MoviOdds และตลาดอื่น · ราคาไม่ยืนยันอยู่ในตัวหาร · ข้อมูลเพศ/ประเทศ/รายการไม่ระบุแสดงแยก';breakdown.append(note);
 const table=(caption,items)=>{const h=document.createElement('h4');h.textContent=caption;const wrap=document.createElement('div');wrap.style.overflowX='auto';const t=document.createElement('table');t.style.width='100%';const b=document.createElement('tbody');for(const [name,value] of items){const row=document.createElement('tr'),th=document.createElement('th'),td=document.createElement('td');th.scope='row';th.textContent=name;td.textContent=String(value);row.append(th,td);b.append(row)}t.append(b);wrap.append(t);breakdown.append(h,wrap)};
 table('Coverage ราคา A/B',[['Coverage',a.coverage===null?'—':a.coverage.toFixed(2)+'%'],['มีราคาครบ 2 ฝ่าย',a.prices.both],['มีบางส่วน',a.prices.partial],['ไม่มีราคา',a.prices.none],['ราคาไม่ยืนยัน',a.prices.unverified],['ไม่รองรับ',a.prices.unsupported]]);
 const pct=v=>v==null?'—':v.toFixed(2)+'%';if(a.results&&a.resultMetrics){const r=a.results,v=a.resultMetrics;table('ผลการแข่งขันจากต้นทาง (แมตช์จบแล้ว)',[['A ชนะ',r.a],['B ชนะ',r.b],['เสมอ',r.draw],['ไม่ยืนยันผล',r.unknown],['ข้อมูลขัดแย้ง',r.conflict],['Coverage ผล',pct(v.coverage)],['A ชนะ / B ชนะ / เสมอ (%)',[v.aPct,v.bPct,v.drawPct].map(pct).join(' / ')]]);const n=document.createElement('p');n.className='sc-note';n.textContent='สัดส่วน A/B/เสมอ คำนวณจากแมตช์จบแล้วที่ระบุผลได้ ไม่อนุมานจากสกอร์ และไม่ใช่อัตราชนะของทีม/ผู้เล่นรายบุคคล';breakdown.append(n)}
 if(a.priceRanges){const p=a.priceRanges,api=window.RallybookDashboardQuality;table('การกระจายข้อมูลราคา A/B ตามช่วง',api.rangeRows(p).map(g=>[g.label,'A: '+(p.a.valid?g.a:'—')+' ('+pct(g.aPct)+') · B: '+(p.b.valid?g.b:'—')+' ('+pct(g.bPct)+')']));table('ตรวจสอบจำนวนข้อมูลราคาแยกฝ่าย',[['ราคาที่ผ่านเกณฑ์','A: '+p.a.valid+' · B: '+p.b.valid],['ไม่มี / ไม่ถูกต้อง','A: '+p.a.missing+' · B: '+p.b.missing],['ไม่ยืนยัน','A: '+p.a.unverified+' · B: '+p.b.unverified],['ไม่รองรับ','A: '+p.a.unsupported+' · B: '+p.b.unsupported]]);const n=document.createElement('p');n.className='sc-note';n.textContent='เปอร์เซ็นต์คิดจากจำนวนราคาที่ผ่านเกณฑ์ของฝ่ายนั้น ไม่ใช่โอกาสชนะหรือผลตอบแทน';breakdown.append(n)}
 table('เพศ',[['ชาย',a.gender.men],['หญิง',a.gender.women],['ผสม',a.gender.mixed],['ไม่ระบุ',a.gender.unknown]]);
 table('ประเทศ · 20 อันดับแรกตามจำนวนแถว',a.countries.slice(0,20));table('ลีก / รายการ · 20 อันดับแรกตามจำนวนแถว',a.events.slice(0,20));
 }
 status.textContent='โหลด snapshot '+day+' สำเร็จ · '+(entry.cached?'ใช้ผลตรวจในหน้านี้เมื่อ '+new Date(entry.at).toLocaleTimeString('th-TH',{timeZone:'Asia/Bangkok'})+' · ':'')+(indexed===null?'ไม่มีจำนวนดัชนีสำหรับเปรียบเทียบ':indexed===m.rows?'จำนวนตรงกับดัชนี':'จำนวนไม่ตรงกับดัชนี');
 }catch(e){if(n===epoch)status.textContent='ยังตรวจรายละเอียดไม่ได้ · '+e.message}finally{if(n===epoch)button.disabled=force.disabled=false}}
 button.onclick=()=>readDetail(false);force.onclick=()=>readDetail(true);
}
let rootData=null;
const controls=document.createElement('div');controls.className='sc-chart-controls';controls.innerHTML='<label>วันที่ Dashboard <input type="date" data-dashboard-date></label><button type="button" data-dashboard-refresh>โหลดดัชนีใหม่</button><a data-all-dashboard>กลับ Dashboard รวมทุกกีฬา</a>';status.before(controls);
const dashboardDate=controls.querySelector('input'),refreshButton=controls.querySelector('button'),allLink=controls.querySelector('a');dashboardDate.value=selectedDay;
function renderDashboard(){
 if(!rootData)return;metrics.replaceChildren();
 for(const old of panel.querySelectorAll('.sc-chart'))old.remove();
 const m=summarize(rootData,id,selectedDay);allLink.href='sports-home.html?date='+selectedDay+'#home-dashboard';
 card('แมตช์วันที่เลือก',fmt(m.matches),daily(selectedDay));card('รายการวันที่เลือก',fmt(m.tournaments),overview(selectedDay));card('แมตช์ก่อนวันที่เลือก',fmt(m.previous.matches),overview(selectedDay));card('แมตช์หลังวันที่เลือก',fmt(m.future.matches),overview(selectedDay));card('วันก่อนหน้าที่มีจำนวน',fmt(m.previous.days));card('วันถัดไปที่มีจำนวน',fmt(m.future.days));
 const stamp=Number.isFinite(Date.parse(m.stamp||''))?new Date(m.stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ระบุ';
 status.textContent='วันที่ '+selectedDay+' · ตรวจข้อมูลล่าสุด '+stamp+(m.stale?' · เวลาเกิน 1 ชม. / ไม่ยืนยัน':'')+(m.status==='partial'?' · ข้อมูลบางส่วน':m.status==='unavailable'?' · แหล่งข้อมูลไม่พร้อม':'')+(m.matches===null?' · ยังไม่ทราบจำนวนวันที่เลือก':'')+' · ช่วงดัชนี '+(m.first||'—')+' ถึง '+(m.last||'—');
 if(id==='tennis'){
  for(const a of section.querySelectorAll('.grid a[href^="index.html?section=daily"]'))a.href=daily(selectedDay);
  const saved=rootData.dates[selectedDay];
  if(saved?.liveTennis){
   card('เชื่อมผู้เล่นครบทั้งสองฝั่ง',fmt(saved.linked)+' / '+fmt(saved.matches),daily(selectedDay));
   status.textContent+=(saved.netCount?' · TennisExplorer.net '+fmt(saved.netCount)+' แมตช์ · ตรวจร่วมกับ LiveTennisAPI':' · LiveTennisAPI')+' · ไม่รวมแมตช์เสริมจาก MoviOdds';
  }
 }
 chart(rootData);detailPanel(rootData);
}
dashboardDate.onchange=()=>{if(!validDay(dashboardDate.value))return;selectedDay=dashboardDate.value;const u=new URL(location.href);u.searchParams.set('date',selectedDay);history.replaceState(null,'',u);renderDashboard()};
allLink.href='sports-home.html?date='+selectedDay+'#home-dashboard';
async function load(){refreshButton.disabled=true;status.textContent='กำลังโหลดดัชนี…';try{const response=await fetch(path,{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);const raw=await response.json(),root=id==='tennis'?tennisIndex(raw):raw;summarize(root,id,selectedDay);rootData=root;renderDashboard()}catch(e){rootData=null;metrics.replaceChildren();for(const old of panel.querySelectorAll('.sc-chart'))old.remove();status.textContent='โหลดดัชนีไม่สำเร็จ · '+e.message}finally{refreshButton.disabled=false}}
refreshButton.onclick=load;
load();
})();