'use strict'
const $=s=>document.querySelector(s)
const esc=x=>String(x??'').replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]))
const sports={FB:'ฟุตบอล',BB:'บาสเกตบอล',VB:'วอลเลย์บอล'}
const labels=['ทั้งหมด','กำลังแข่ง','ยังไม่แข่ง','จบแล้ว','รอผล']
const now=()=>new Date(Date.now()+25200000).toISOString().slice(0,10)
const shift=(d,k)=>new Date(Date.parse(d)+86400000*k).toISOString().slice(0,10)
const fmt=(d,opt)=>new Date(d).toLocaleString('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',...opt})
const time=d=>d?fmt(d,{hour:'2-digit',minute:'2-digit'}):'รอเวลา'
const digits=s=>s?.map(Number).join(' – ')||'VS'
const ball=(s)=>`<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="${s==='FB'?'M12 7 7 10l2 5h6l2-5zM12 7V3M7 10 3 9m6 6-2 5m8-5 2 5m0-10 4-1':s==='BB'?'M3 9q9-2 11-7M10 22q2-6 11-7M5 19 19 5M5 5l14 14':'M12 12Q8 8 7 4M12 12q7-2 10-1M12 12q-1 5-6 8M3.5 7q1 5 5 8m7-4q1 5-5 11M9 8q5-3 11-2'}"/></svg>`
const country={England:'อังกฤษ',Italy:'อิตาลี',Germany:'เยอรมนี',Spain:'สเปน',France:'ฝรั่งเศส',USA:'สหรัฐฯ','United States':'สหรัฐฯ',Thailand:'ไทย','Multi-country':'นานาชาติ',Australia:'ออสเตรเลีย',Japan:'ญี่ปุ่น',Brazil:'บราซิล'}
const initial=new URLSearchParams(location.search)
let sport=Object.hasOwn(sports,initial.get('sport'))?initial.get('sport'):'FB',day=initial.get('day')||now()
if(!/^20\d\d-\d\d-\d\d$/.test(day)||!Number.isFinite(Date.parse(day)))day=now()
let filter=0,rows=[],leagues={},serial=0,pending=initial.get('game'),modal=$('dialog'),timer
const classify=m=>m.ft?3:m.live?1:m.utc?Date.parse(m.utc)<Date.now()?4:2:(m.date||day)<now()?4:2
const link=(id,d=day)=>location.origin+'/sports-center.html?'+new URLSearchParams({sport,day:d,...(id?{game:id}:{})})
const btn=(a,v,title,on)=>`<button data-${a}="${esc(v)}" class="${on?'active':''}" aria-pressed="${!!on}">${title}</button>`
const fullSchedule=()=>'/sports.html?'+new URLSearchParams({sport:({FB:'football',BB:'basketball',VB:'volleyball'})[sport],date:day})
function showDailyTotal(data){
 const link=$('#sectionPaths a')
 link.href=fullSchedule()
 link.textContent='รายวันทุกลีก'+(Number.isInteger(data?.dailyCount)?' · '+data.dailyCount.toLocaleString('th-TH')+' นัด':'')+' ↗'
}
function controls(){
 const type={FB:'football',BB:'basketball',VB:'volleyball'}[sport]
 const home=sport==='BB'?'basketball-center.html':'sport-center.html?sport='+type
 $('#sectionLink').href=home
 $('#sectionLink').textContent=sports[sport]
 $('.eyebrow').innerHTML=ball(sport)+' '+sports[sport]+' · RALLYBOOK'
 $('.menutop b').textContent='เมนู'+sports[sport]
 const paths={FB:[['football-leagues.html','ศูนย์ลีก'],['football-standings.html','อันดับรายลีก']],BB:[['basketball-center.html','ศูนย์บาสเกตบอล']],VB:[['volleyball-league-center.html','ศูนย์ลีกวอลเลย์บอล']]}
 $('#sectionPaths').innerHTML=[[fullSchedule(),'รายวันทุกลีก ↗'],...paths[sport],['#overview','ภาพรวม'+sports[sport]],['#quality','ตรวจสอบข้อมูล']].map(([href,t])=>`<a href="${href}">${t}</a>`).join('')
 $('h1').textContent='ผล'+sports[sport]+'ในศูนย์ลีก'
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
 $('#filters').innerHTML=labels.map((l,i)=>i===4&&!n(4)&&filter!==4?'':btn('filter',i,l,filter===i)).join('')
 const q=$('#q').value.trim().toLowerCase(),groups=new Map()
 let total=0
 for(const m of rows){
  const l=leagues[m.code]
  if(!l||filter&&classify(m)!==filter||![l.name,l.country,country[l.country],m.home,m.away,m.code].join(' ').toLowerCase().includes(q))continue
  if(!groups.has(m.code))groups.set(m.code,[])
  groups.get(m.code).push(m);total++
 }
 filteredGames=[...groups.values()].flat()
 $('#count').textContent=total+' นัด · '+groups.size+' รายการ'
 const closed=new Set(Array.from(document.querySelectorAll('details:not([open])')).map(d=>d.dataset.group))
 $('#board').innerHTML=[...groups].map(([k,g])=>{
  const l=leagues[k]
  return `<details class="group" data-group="${esc(k)}" ${closed.has(k)?'':'open'}><summary>${ball(sport)} ${esc(l.name)}${l.gender==='Women'?' · หญิง':''}<small>${esc(country[l.country]||l.country)} · ${g.length} นัด</small><a class="openleague" href="#league/${esc(k)}/${encodeURIComponent(g[0].season||g[0].id.split('/')[1]||'latest')}">ดูรายการ</a></summary>${g.map(m=>{
   const st=classify(m)
   return `<button class="match ${st===1?'live':''}" data-id="${esc(m.id)}"><span class="when">${time(m.utc)}</span><span class="team home"><span>${esc(m.home)}</span>${center.badge(m.home,m.code)}</span><span class="score ${st===2||st===4?'scheduled':''}">${digits(m.ft||m.live)}</span><span class="team away">${center.badge(m.away,m.code)}<span>${esc(m.away)}</span></span><span class="status">${st===1?'<i class="dot"></i>'+esc(m.clock||'สด'):labels[st]}</span></button>`
  }).join('')}</details>`
 }).join('')||`<div class="empty"><b>${rows.length?'ไม่พบคู่ที่ตรงกับตัวกรอง':'ยังไม่มีข้อมูลการแข่งขันวันนี้'}</b><p>ลองเปลี่ยนวันที่หรือเลือกกีฬาอื่น</p>${rows.length?'<button id="clear">ล้างตัวกรอง</button>':btn('day',shift(day,-1),'วันก่อนหน้า')+btn('day',shift(day,1),'วันถัดไป')}</div>`
}
function details(id){
 const m=rows.find(r=>r.id===id);if(m)showGame(m,leagues[m.code])
}
function showGame(m,l){
 const k=encodeURIComponent(m.code),s=encodeURIComponent(m.season||m.id.split('/')[1]||'latest'),a=encodeURIComponent(m.home),b=encodeURIComponent(m.away)
 let ps=m.periods||[]
 if(sport==='FB'&&m.ht&&m.ft&&m.ht.every((v,i)=>v<=m.ft[i]))ps=[m.ht,m.ft.map((n,i)=>n-m.ht[i])]
 const name=i=>sport==='VB'?'เซต '+(i+1):sport==='FB'?['ครึ่งแรก','ครึ่งหลัง'][i]||'ต่อเวลา':i<4?'Q'+(i+1):'OT'+(i-3)
 modal.innerHTML=`<button class="close" aria-label="ปิด">×</button><h2>${esc(l.name)}</h2><p>${fmt(m.date||day,{month:'long',year:'numeric',day:'numeric'})} · ${time(m.utc)} · ${labels[classify(m)]} ${esc(m.clock)}</p><div class="duel"><span>${center.badge(m.home,m.code)}${esc(m.home)}</span><span class="score">${digits(m.ft||m.live)}</span><span>${center.badge(m.away,m.code)}${esc(m.away)}</span></div>
 ${ps.length?`<table><tr><th>ช่วง</th><th>ฝั่งแรก</th><th>ฝั่งที่สอง</th></tr>${ps.map((p,i)=>`<tr><td>${name(i)}</td><td>${esc(p[0])}</td><td>${esc(p[1])}</td></tr>`).join('')}</table>`:m.ht&&sport==='FB'?'<p>ครึ่งแรก '+digits(m.ht)+'</p>':''}
 <p>${sport==='FB'?'ผลในเวลาปกติเมื่อมีข้อมูล':sport==='BB'?'ผลรวมช่วงต่อเวลา':'ผลรวมเป็นจำนวนเซตที่ชนะ'}</p><p class="context">${esc([m.stage,m.group&&'กลุ่ม '+m.group,m.neutral&&'สนามกลาง'].filter(Boolean).join(' · '))}</p>
 ${m.rank?.some(Boolean)?`<p>${m.ft?'อันดับก่อนแข่งโดยประมาณ':'อันดับจากผลที่มี'} &nbsp; ${m.rank.map(v=>Number(v)||'–').join(' / ')}</p>`:''}
 <div class="jump"><a href="#league/${k}/${s}">ดูรายการ</a><a href="#h2h/${k}/${s}/${a}/${b}">H2H</a><a href="#team/${k}/${s}/${a}">${esc(m.home)}</a><a href="#team/${k}/${s}/${b}">${esc(m.away)}</a></div>
 <button class="copy">แชร์คู่นี้</button><div id="advancedMatch"><p>กำลังโหลดข้อมูลการแข่งขัน…</p></div>`
 if(!modal.open){modal.showModal();modal.scrollTop=0}
 center.enhance(m,modal.querySelector("#advancedMatch"))
 modal.dataset.id=m.id;modal.dataset.day=m.date||day
}
async function load(refresh=false){
 const v=++serial
 if(!refresh){controls();$('#board').innerHTML='<div class="empty">กำลังโหลดคะแนน…</div>';$('#summary').innerHTML='';$('#count').textContent=''}
 $('#sync').textContent='กำลังตรวจข้อมูล…'
 try{
  const data=await rbArchive.daily(sport,day)
  if(v!==serial)return
  showDailyTotal(data);rows=data.rows;leagues=data.leagues;render()
  $('#sync').textContent=(data.checked?'ตรวจล่าสุด ':'ชุดข้อมูล ')+fmt(data.checked||data.asOf,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})+' น.'
  if(pending){details(pending);pending=''}else if(modal.open&&modal.scrollTop===0&&!modal.querySelector('details[open]'))details(modal.dataset.id)
 }catch{if(v===serial){$('#sync').textContent='โหลดข้อมูลไม่สำเร็จ';if(!refresh)$('#board').innerHTML='<div class="empty"><button id="retry">ลองใหม่</button></div>'}}
}
async function share(id){
 const url=id?link(id,modal.dataset.day):location.href
 try{await navigator.clipboard.writeText(url);$('#toast').textContent='คัดลอกลิงก์แล้ว';clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',2600)}catch{prompt('คัดลอกลิงก์นี้',url)}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return
 const d=b.dataset
 if(d.dayfile)return window.saveRows('Rallybook-'+sport+'-'+day,[['กีฬา','รายการ','วันที่ (ไทย)','เวลา','ทีมแรก','ทีมที่สอง','สถานะ','สกอร์ทีมแรก','สกอร์ทีมที่สอง','อันดับ 1','อันดับ 2','รอบ','คะแนนรายช่วง'],...filteredGames.map(m=>[sports[sport],leagues[m.code].name,m.date||day,time(m.utc),m.home,m.away,labels[classify(m)],(m.ft||m.live)?.[0],(m.ft||m.live)?.[1],m.rank?.[0],m.rank?.[1],m.stage,m.periods?.map(p=>p.join('-')).join(' / ')||m.ht?.join('-')])],d.dayfile)
 if(b.id==='share'||b.classList.contains('copy'))return share(b.id==='share'?'':modal.dataset.id)
 if(b.classList.contains('close'))return modal.close()
 if(d.id)return details(d.id)
 if(d.filter!=null){filter=+d.filter;return render()}
 if(b.id==='refresh'||b.id==='retry')return load(b.id==='refresh')
 if(b.id==='clear'){filter=0;$('#q').value='';return render()}
 if(d.day)day=d.day
 else if(b.id==='today')day=now()
 else if(['prev','next'].includes(b.id))day=shift(day,b.id==='prev'?-7:7)
 else return
 filter=0;$('#q').value='';load()
})
$('#date').onchange=e=>{if(e.target.value){day=e.target.value;filter=0;load()}}
$('#q').oninput=render
setInterval(()=>{if(!location.hash&&!document.hidden&&day===now())load(true)},60000)
if(location.hash)controls();else load()
