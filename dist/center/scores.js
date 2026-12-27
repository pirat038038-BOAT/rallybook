'use strict'
const $=s=>document.querySelector(s)
const esc=x=>String(x??'').replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]))
const sports={FB:'ฟุตบอล',BB:'บาสเกตบอล',VB:'วอลเลย์บอล',BV:'วอลเลย์บอลชายหาด',BS:'เบสบอล',IH:'ฮอกกี้น้ำแข็ง',AF:'อเมริกันฟุตบอล',TT:'เทเบิลเทนนิส'}
const labels=['ทั้งหมด','กำลังแข่ง','ยังไม่แข่ง','จบแล้ว','รอผล','เลื่อนแข่ง','ยกเลิก','รอยืนยัน']
const now=()=>new Date(Date.now()+25200000).toISOString().slice(0,10)
const shift=(d,k)=>new Date(Date.parse(d)+86400000*k).toISOString().slice(0,10)
const fmt=(d,opt)=>new Date(d).toLocaleString('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',...opt})
const time=d=>d?fmt(d,{hour:'2-digit',minute:'2-digit'}):'รอเวลา'
const digits=s=>s?.map(Number).join(' – ')||'VS'
const equipment={
 BV:'M2 13C4 9 7 5 13 3M4 17c4-4 10-7 16-7M9 21c1-3 5-6 11-7M4 6c6 1 11 7 12 15',
 BS:'M5 5c6 3 6 11 0 14M19 5c-6 3-6 11 0 14M7 9l3-1M7 14l3 1M14 8l3 1M14 15l3-1',
 IH:'M2 12c0-5 20-5 20 0s-20 5-20 0m0 0v4c0 5 20 5 20 0v-4M7 6l2-3h6l2 3',
 AF:'M3 21C1 8 8 1 21 3c2 13-5 20-18 18ZM8 16l8-8M13 7l4 4m-7-1 4 4m-7-1 4 4',
 TT:'M6 5a8 8 0 1 1 11 11c-3 3-6 1-8 3l-3 3-4-4 4-4c1-2-3-5 0-9Zm0 7 6 6M2 4a2 2 0 1 0 4 0 2 2 0 1 0-4 0'
}
const ball=(s)=>equipment[s]?`<svg viewBox="0 0 24 24" aria-hidden="true">${['BS','BV'].includes(s)?'<circle cx="12" cy="12" r="10"/>':''}<path d="${equipment[s]}"/></svg>`:`<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="${s==='FB'?'M12 7 7 10l2 5h6l2-5zM12 7V3M7 10 3 9m6 6-2 5m8-5 2 5m0-10 4-1':s==='BB'?'M3 9q9-2 11-7M10 22q2-6 11-7M5 19 19 5M5 5l14 14':'M12 12Q8 8 7 4M12 12q7-2 10-1M12 12q-1 5-6 8M3.5 7q1 5 5 8m7-4q1 5-5 11M9 8q5-3 11-2'}"/></svg>`
const country={England:'อังกฤษ',Italy:'อิตาลี',Germany:'เยอรมนี',Spain:'สเปน',France:'ฝรั่งเศส',USA:'สหรัฐฯ','United States':'สหรัฐฯ',Thailand:'ไทย','Multi-country':'นานาชาติ',Australia:'ออสเตรเลีย',Japan:'ญี่ปุ่น',Brazil:'บราซิล'}
const initial=new URLSearchParams(location.search)
let sport=Object.hasOwn(sports,initial.get('sport'))?initial.get('sport'):'FB',day=initial.get('day')||now()
if(!/^(?:19|20)\d\d-\d\d-\d\d$/.test(day)||!Number.isFinite(Date.parse(day)))day=now()
const sourceCredits=$('#sourceCredits')
if(sourceCredits&&sport==='AF')sourceCredits.innerHTML='<a href="https://github.com/nflverse/nflverse-data" rel="noreferrer">nflverse</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · แปลงเป็นเวลาไทยและราคาทศนิยม · ราคาย้อนหลังที่ไม่มีเวลาบันทึกจะแสดงโดยไม่ระบุเวลา'
if(sourceCredits&&sport==='BV')sourceCredits.innerHTML='ผลเก่าบางรายการจาก <a href="https://en.wikipedia.org/wiki/Beach_volleyball_at_the_Commonwealth_Games">Wikipedia</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a> · จัดรูปแบบรายชื่อและแปลงเวลาไทย'
window.rbPeriod=(s,i)=>{
 if(s==='BS')return 'อินนิง '+(i+1)
 if(s==='IH')return i<3?'ช่วง '+(i+1):'ช่วงพิเศษ '+(i-2)
 if(s==='TT')return 'เกม '+(i+1)
 if(s==='AF'||s==='BB')return i<4?'Q'+(i+1):'OT'+(i-3)
 return 'เซต '+(i+1)
}
let todayBook
function upcomingCalendar(book){
 if(book?.sport!=='BV'||!Array.isArray(book.calendar))return ''
 const items=book.calendar.filter(t=>/^[a-z0-9-]+\/[a-z0-9-]+$/.test(t.slug)&&t.last>=now()).sort((a,b)=>a.first.localeCompare(b.first)).slice(0,4)
 const date=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
 return items.length?`<section class="rb-events"><strong>ปฏิทินจาก Volleyball World</strong>${items.map(t=>`<a rel="noreferrer" href="https://www.volleyballworld.com/beachvolleyball/competitions/${t.slug}/schedule">${esc(t.name)} · ${date(t.first)} – ${date(t.last)} ↗</a>`).join('')}<small>วันที่จัดรายการตามผู้จัด · ระบบจะแสดงคู่แข่งขันเมื่อมีชื่อทั้งสองฝั่งและเวลาแข่ง</small></section>`:''
}
function nearby(){
 const dates=Object.keys(todayBook.days).sort()
 const options=[dates.filter(d=>d<day).pop(),dates.find(d=>d>day)].filter(Boolean)
 const code=todayBook.defaultCode,league=todayBook.leagues[code]
 return `<div class="empty rb-nearby"><b>ยังไม่มีรายการในคลังสำหรับวันที่เลือก</b><p>ข้อมูลที่จัดเก็บอาจยังไม่ครอบคลุมทุกการแข่งขัน</p>${upcomingCalendar(todayBook)}
 <div>${options.map(d=>btn('day',d,(d<day?'‹ ':'')+fmt(d,{day:'numeric',month:'short',year:'numeric'})+' · '+todayBook.days[d].total+' นัด'+(d>day?' ›':''))).join('')}</div>
 <div>${league?`<a href="#league/${code}">${esc(league.name)}</a>`:''}<a href="#catalog?sport=${sport}">ประเทศและลีก</a><a href="#archive">ผลย้อนหลัง</a></div></div>`
}
// The tournament directory groups unresolved fixtures under “other”.
const dailyStatus=['','live','scheduled','completed','awaiting','postponed','cancelled','unconfirmed','other']
$('#q').value=initial.get('q')||''
let filter=Math.max(0,dailyStatus.indexOf(initial.get('status'))),rows=[],leagues={},serial=0,pending=initial.get('game'),modal=$('dialog'),timer
const classify=m=>m.ft?3:m.live?1:m.sourceStatus==='postponed'?5:m.sourceStatus==='cancelled'?6:m.sourceStatus==='unconfirmed'?7:m.utc?Date.parse(m.utc)<Date.now()?4:2:(m.date||day)<now()?4:2
function link(id,d=day){
 const params=new URLSearchParams({sport,day:d})
 if(id)params.set('game',id)
 else{
  if($('#q').value.trim())params.set('q',$('#q').value.trim())
  if(filter)params.set('status',dailyStatus[filter])
 }
 return location.origin+'/sports-center.html?'+params
}
function applyDailyFilters(){
 history.replaceState(history.state,'',link()+location.hash)
 render()
}
const btn=(a,v,title,on)=>`<button data-${a}="${esc(v)}" class="${on?'active':''}" aria-pressed="${!!on}">${title}</button>`
function locateGame(data,id){
 const mapped=data.sourceIds?.[id]||id
 return data.rows.find(r=>r.id===mapped||r.nativeId===id)
}
const teamPath=(m,team)=>'#'+['team',m.code,m.season,team].map(encodeURIComponent).join('/')
function controls(){
 $('#sectionLink').href='#overview'
 $('#sectionLink').textContent=sports[sport]
 $('.eyebrow').innerHTML=ball(sport)+' '+sports[sport]+' · RALLYBOOK'
 $('.menutop b').textContent='เมนู'+sports[sport]
 window.rbWorkspace?.paths('ผลรายวัน')
 $('h1').textContent='ผล'+sports[sport]+'รายวัน'
 $('#sub').textContent=fmt(day,{weekday:'long',month:'long',day:'numeric',year:'numeric'})+' · เวลาไทย'
 $('#month').textContent=fmt(day,{month:'long',year:'numeric'})
 $('#date').value=day
 $('#cal').innerHTML=Array.from({length:7},(_,i)=>shift(day,i-3)).map(d=>btn('day',d,(d===now()?'วันนี้':fmt(d,{weekday:'short'}))+'<b>'+Number(d.slice(8))+'</b>',day===d)).join('')
 document.title=sports[sport]+' '+day+' | Rallybook'
 history.replaceState(null,'',link()+location.hash)
}
let filteredGames=[]
function render(){
 const n=f=>rows.filter(r=>classify(r)===f).length
 $('#summary').innerHTML=[[rows.length,'ทั้งหมด'],[n(1),'กำลังแข่ง'],[n(3),'จบแล้ว']].map(([v,t])=>`<div><strong>${v}</strong><small>${t}</small></div>`).join('')
 $('#filters').innerHTML=labels.map((l,i)=>i>=4&&!n(i)&&filter!==i?'':btn('filter',i,l,filter===i)).join('')+
  (dailyStatus[filter]==='other'?btn('filter',filter,'สถานะอื่น ๆ',true):'')
 const q=$('#q').value.trim().toLowerCase(),groups=new Map()
 let total=0
 for(const m of rows){
  const l=leagues[m.code]
  if(!l||filter&&(dailyStatus[filter]==='other'?classify(m)<4:classify(m)!==filter)||![l.name,l.country,country[l.country],m.home,m.away,m.code,window.rbNameAlias?.(m.home),window.rbNameAlias?.(m.away),window.rbNameAlias?.(l.name)].join(' ').toLowerCase().includes(q))continue
  const key=m.code+'/'+(m.season||m.id.split('/')[1]||'latest')
  if(!groups.has(key))groups.set(key,[])
  groups.get(key).push(m);total++
 }
 const places=new Map()
 for(const [key,g] of groups){
  const c=leagues[g[0].code].country||'Unknown'
  if(!places.has(c))places.set(c,[])
  places.get(c).push([key,g])
 }
 filteredGames=[...places.values()].flatMap(items=>items.flatMap(([,g])=>g))
 $('#count').textContent=total+' นัด · '+groups.size+' รายการ · '+places.size+' ประเทศ/เขต'
 const closed=new Set(Array.from(document.querySelectorAll('#board details:not([open])')).map(d=>d.dataset.group))
 const leaguePanel=([key,g])=>{
  const k=g[0].code,l=leagues[k]
  return `<details class="group" data-group="${esc(key)}" ${closed.has(key)?'':'open'}><summary>${ball(sport)} ${esc(l.name)}${l.gender==='Women'?' · หญิง':''}<small>${g.length} นัด</small><a class="openleague" href="#competition/${encodeURIComponent(k)}/${encodeURIComponent(g[0].season||g[0].id.split('/')[1]||'latest')}">ดูรายการ</a></summary>${g.map(m=>{
   const st=classify(m)
   return `<article class="match ${st===1?'live':''}" data-id="${esc(m.id)}">
    <span class="when">${time(m.utc)}</span>
    <a class="team home" href="${esc(teamPath(m,m.home))}"><span>${esc(m.home)}</span>${center.badge(m.home,m.code)}</a>
    <button type="button" class="score ${st>=2&&st!==3?'scheduled':''}" data-id="${esc(m.id)}" aria-label="ดูรายละเอียด ${esc(m.home)} พบ ${esc(m.away)}">${digits(m.ft||m.live)}</button>
    <a class="team away" href="${esc(teamPath(m,m.away))}">${center.badge(m.away,m.code)}<span>${esc(m.away)}</span></a>
    <span class="status">${st===1?'<i class="dot"></i>'+esc(m.clock||'สด'):labels[st]}</span>
   </article>`
  }).join('')}</details>`
 }
 $('#board').innerHTML=[...places].map(([c,items])=>
  `<div class="ct-day-title"><a href="#catalog/${encodeURIComponent(c)}?sport=${sport}">${esc(country[c]||c)} ›</a><small>${items.length} รายการ · ${items.reduce((n,[,g])=>n+g.length,0)} นัด</small></div>`+
  items.map(leaguePanel).join('')
 ).join('')||(!rows.length&&todayBook?.primary?nearby():`<div class="empty"><b>${rows.length?'ไม่พบคู่ที่ตรงกับตัวกรอง':'ยังไม่มีข้อมูลการแข่งขันวันนี้'}</b><p>ลองเปลี่ยนวันที่หรือเลือกกีฬาอื่น</p>${rows.length?'<button id="clear">ล้างตัวกรอง</button>':btn('day',shift(day,-1),'วันก่อนหน้า')+btn('day',shift(day,1),'วันถัดไป')}</div>`)
}
function details(id){
 const m=rows.find(r=>r.id===id);if(m)showGame(m,leagues[m.code])
}
function showGame(m,l){
 window.rbMatch.open(m,l)
}
async function load(refresh=false){
 const v=++serial
 if(!refresh){controls();$('#board').innerHTML='<div class="empty">กำลังโหลดคะแนน…</div>';$('#summary').innerHTML='';$('#count').textContent=''}
 $('#sync').textContent='กำลังตรวจข้อมูล…'
 try{
  const [data,cat]=await Promise.all([rbArchive.daily(sport,day),rbArchive.catalog(sport).catch(()=>null)])
  if(v!==serial)return
  Object.assign(country,cat?.countryLabels)
  todayBook=cat;rows=data.rows;leagues=data.leagues;render()
  $('#sync').textContent=(data.checked?'ตรวจล่าสุด ':'ชุดข้อมูล ')+fmt(data.checked||data.asOf,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})+' น.'
  if(data.feedReport?.received)$('#sync').textContent+=' · ได้รับข้อมูลจากแหล่งสด '+time(data.feedReport.at)+' น.'
  else if(data.feedReport?.status==='feed_unavailable'||data.feedReport?.status==='archive_unavailable')$('#sync').textContent+=' · ใช้ข้อมูลที่บันทึกล่าสุด'
  else if(data.pollTime&&!data.feedReport)$('#sync').textContent+=' · อยู่ระหว่างตรวจแหล่งสด'
  const review=data.review||{},notice=$('#reviewDaily')
  if(notice){
   notice.hidden=!Object.keys(review).length
   notice.innerHTML=notice.hidden?'':`<summary>รอยืนยันชื่อทีม · ${Object.keys(review).length} รายการ</summary>${Object.values(review).map(r=>`<p>${esc(r.competition)} · ${esc(r.a||'—')} / ${esc(r.b||'—')} · ${esc(r.provider)}</p>`).join('')}`
  }
  if(pending){
   const key=pending
   let game=locateGame(data,cat?.matchAliases?.[key]||key),side=initial.get('side')
   if(!game&&!review[key]){
    const ref=data.moved?.[key]||await rbArchive.resolveGame(sport,key).catch(()=>null)
    if(v!==serial)return
    if(ref&&ref[0]!==day&&initial.get('resolved')!==day){
     initial.set('resolved',ref[0]);day=ref[0];return load()
    }
    if(ref)game=locateGame(data,ref[1])
   }
   if(cat?.reversedAliases?.includes(key))side=side==='a'?'b':side==='b'?'a':side
   pending=''
   if(game&&['a','b'].includes(side))location.hash=teamPath(game,side==='a'?game.home:game.away)
   else if(game)details(game.id)
   else if(review[key]&&notice){notice.open=true;notice.scrollIntoView({block:'center'})}
   else{
    $('#toast').textContent='ไม่พบคู่นี้ในวันที่เลือก'
    setTimeout(()=>{$('#toast').textContent=''},3000)
   }
  }else if(modal.open)window.rbMatch.refresh(rows)
 }catch{if(v===serial){$('#sync').textContent='โหลดข้อมูลไม่สำเร็จ';if(!refresh)$('#board').innerHTML='<div class="empty"><button id="retry">ลองใหม่</button></div>'}}
}
async function share(id){
 const url=id?link(id,modal.dataset.day):location.href
 try{await navigator.clipboard.writeText(url);$('#toast').textContent='คัดลอกลิงก์แล้ว';clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',2600)}catch{prompt('คัดลอกลิงก์นี้',url)}
}
document.addEventListener('click',e=>{
 const card=e.target.closest('#board .match')
 if(card&&!e.target.closest('button,a'))return details(card.dataset.id)
 const b=e.target.closest('button');if(!b)return
 const d=b.dataset
 if(d.dayfile)return window.saveRows('Rallybook-'+sport+'-'+day,[['กีฬา','ประเทศ / เขต','รายการ','ฤดูกาล','วันที่ (ไทย)','เวลา','ทีมแรก','ทีมที่สอง','สถานะ','สกอร์ทีมแรก','สกอร์ทีมที่สอง','อันดับ 1','อันดับ 2','รอบ','คะแนนรายช่วง'],...filteredGames.map(m=>[sports[sport],leagues[m.code].country,leagues[m.code].name,m.season||m.id.split('/')[1],m.date||day,time(m.utc),m.home,m.away,labels[classify(m)],(m.ft||m.live)?.[0],(m.ft||m.live)?.[1],m.rank?.[0],m.rank?.[1],m.stage,m.periods?.map(p=>p.join('-')).join(' / ')||m.ht?.join('-')])],d.dayfile)
 if(b.id==='share'||b.classList.contains('copy'))return share(b.id==='share'?'':modal.dataset.id)
 if(b.classList.contains('close'))return modal.close()
 if(d.id)return details(d.id)
 if(d.filter!=null){filter=+d.filter;return applyDailyFilters()}
 if(b.id==='refresh'||b.id==='retry')return load(b.id==='refresh')
 if(b.id==='clear'){filter=0;$('#q').value='';return applyDailyFilters()}
 if(d.day)day=d.day
 else if(b.id==='today')day=now()
 else if(['prev','next'].includes(b.id))day=shift(day,b.id==='prev'?-7:7)
 else return
 filter=0;$('#q').value='';load()
})
$('#date').onchange=e=>{if(e.target.value){day=e.target.value;filter=0;load()}}
$('#q').oninput=applyDailyFilters
setInterval(()=>{if(!location.hash&&!document.hidden&&day===now())load(true)},60000)
if(location.hash)controls();else load()
