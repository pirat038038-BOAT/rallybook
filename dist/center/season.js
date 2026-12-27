// One competition and season. The same in-memory rows feed all totals, tables and exports.
;(()=>{
 'use strict'
 const path=(...parts)=>'#'+parts.map(encodeURIComponent).join('/')
 const number=n=>n.toLocaleString('en')
 const labels={all:'ทุกนัด',done:'จบแล้ว',next:'โปรแกรมถัดไป',live:'กำลังแข่ง',pending:'รอตรวจสอบ'}
 const titles={live:'กำลังแข่งขัน',done:'ผลการแข่งขันล่าสุด',next:'โปรแกรมถัดไป',pending:'รอผลหรือยืนยันเวลา'}
 const thai=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
 const checked=d=>d&&Number.isFinite(new Date(d).getTime())?thai(d)+' · '+time(d):''
 const rank=(m,i)=>m.rank?.[i]?'#'+Number(m.rank[i]):''
 const matchStatus=m=>m.ft?'done':m.live?'live':classify(m)===2?'next':'pending'
 const round=m=>[m.stage||m.round,m.group?'กลุ่ม '+m.group:'',m.neutral?'สนามกลาง':''].filter(Boolean).join(' · ')
 function provider(m,sport){
  if(m.provider)return m.provider
  if(!m.eventRef?.startsWith(m.code+':')||!/^\d+$/.test(m.eventRef.split(':')[1]))return 'คลังลีก'
  if(sport==='VB'){
   if(['VBM','VX0003','VX0005','VX0355','VX0357'].includes(m.code))return 'Lega Volley'
   if(['VBW','VX0004','VX0356','VX0358'].includes(m.code))return 'LVF'
   return 'คลังลีก'
  }
  return 'ESPN'
 }
 function unique(games,code,year){
  const rows=[],seen=new Map()
  for(const m of games){
   if(!m?.id||m.code!==code||String(m.season)!==String(year)||!m.date||!m.home||!m.away)continue
   const ids=['id','eventRef','nativeId'].filter(k=>m[k]).map(k=>JSON.stringify([k,m[k],m.date,m.home,m.away]))
   const index=ids.map(k=>seen.get(k)).find(i=>i!=null)??rows.length
   const old=rows[index]
   if(!old||!old.ft&&(m.ft||!old.live&&m.live))rows[index]=m
   for(const id of ids)seen.set(id,index)
  }
  return rows.sort((a,b)=>a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~')||a.id.localeCompare(b.id))
 }
 function render(root,{sport,code,year,league,data}){
  const seasons=Object.entries(league.seasons||{}).sort((a,b)=>b[1].first.localeCompare(a[1].first))
  const games=unique(data?.rows||[],code,year)
  const teams=[...new Set(games.flatMap(m=>[m.home,m.away]))].sort((a,b)=>a.localeCompare(b,'th'))
  const options=new URLSearchParams(location.hash.split('?')[1])
  let chosen=teams.includes(options.get('team'))?options.get('team'):''
  let mode=Object.hasOwn(labels,options.get('status'))?options.get('status'):'all'
  const expanded=new Set()
  const hasTable=games.some(m=>!m.dailyOnly&&!m.knockout&&(m.group||league.kind==='League'||league.primary))
  const links=[...(hasTable?[['league','ตารางคะแนน']]:[]),['team','รายทีม'],['h2h','H2H'],['players','ผู้เล่น'],['odds','อัตราต่อรอง'],['research','วิเคราะห์ย้อนหลัง'],['quality','ความครบถ้วน']]
  const nav=links.map(([key,label])=>{
   const href=path(key,code,year)
   if([...document.querySelectorAll('#views a,#sectionPaths a')].some(a=>a.hash===href||a.hash.startsWith(href+"/")))return ''
   return `<a href="${esc(href)}">${label}</a>`
  }).join('')
  const dateStamp=checked(data?.checked),snapshot=checked(data?.asOf)
  const note=[league.partial||data?.partial?'มีข้อมูลบางนัดในฤดูกาลนี้':'เฉพาะนัดที่บันทึกในฤดูกาลนี้',
   'เวลาไทย',dateStamp?'ตรวจชุดรายวัน '+dateStamp:snapshot?'จัดทำคลัง '+snapshot:''].filter(Boolean).join(' · ')
  root.innerHTML=`<section class="rs-season" aria-label="การแข่งขันในฤดูกาล">
   <div class="rs-tools card">
    <label>ฤดูกาล<select id="rsYear">${seasons.map(([k,s])=>`<option value="${esc(k)}" ${String(year)===k?'selected':''}>${esc(s.label||k)}</option>`).join('')}</select></label>
    <label>ทีม<select id="rsTeam"><option value="">ทุกทีม (${teams.length})</option>${teams.map(t=>`<option value="${esc(t)}" ${t===chosen?'selected':''}>${esc(t)}</option>`).join('')}</select></label>
    <div class="rs-links">${nav}</div>
   </div>
   <div class="rs-counts" role="group" aria-label="กรองตามสถานะ"></div>
   <div class="rs-scope"><span>${esc(note)}</span><div class="exports">
    <button type="button" data-rs-file="csv">CSV</button><button type="button" data-rs-file="xlsx">Excel</button></div></div>
   <div class="rs-panels" aria-live="polite"></div>
  </section>`
  const panel=root.querySelector('.rs-season'),counts=panel.querySelector('.rs-counts'),lists=panel.querySelector('.rs-panels')
  const anchor=t=>`<a href="${esc(path('team',code,year,t))}">${center.badge(t,code)}<span>${esc(t)}</span></a>`
  const stamp=m=>checked(m.checkedAt||m.observed?.checkedAt||m.updatedAt)
  const details=m=>m.ft?'จบแล้ว':m.live?m.clock||'สด':({postponed:'เลื่อนแข่ง',cancelled:'ยกเลิก',unconfirmed:'รอยืนยัน'})[m.sourceStatus]||(matchStatus(m)==='next'?'รอแข่ง':'รอผล')
  const row=({m,i})=>{
   const value=m.ft||m.live
   const vs=path('h2h',code,year,m.home,m.away)
   const reference=stamp(m)
   return `<tr data-rs-id="${esc(m.id)}">
    <td class="rs-time"><time datetime="${esc(m.date)}">${esc(thai(m.date))}</time><small>${esc(time(m.utc))}</small></td>
    <td class="rs-round">${esc(round(m)||'—')}</td>
    <td class="rs-home">${anchor(m.home)}</td>
    <td class="rs-score"><button type="button" data-rs-game="${i}" aria-label="รายละเอียด ${esc(m.home)} พบ ${esc(m.away)}">${value?esc(digits(value)):'VS'}</button></td>
    <td class="rs-away">${anchor(m.away)}</td>
    <td class="rs-status">${esc(details(m))}</td>
    <td class="rs-source">${esc(provider(m,sport))}${reference?`<small>ตรวจ ${esc(reference)}</small>`:''}</td>
    <td class="rs-pair"><a href="${esc(vs)}">H2H</a></td>
   </tr>`
  }
  const groups={}
  const filtered=()=>Object.keys(titles).filter(k=>mode==='all'||mode===k)
  function draw(){
   for(const k in titles)groups[k]=[]
   games.forEach((m,i)=>{
    if(!chosen||m.home===chosen||m.away===chosen)groups[matchStatus(m)].push({m,i})
   })
   groups.done.reverse()
   groups.pending.reverse()
   const total=Object.keys(titles).reduce((n,k)=>n+groups[k].length,0)
   counts.innerHTML=Object.entries(labels).map(([k,label])=>`<button type="button" data-rs-status="${k}" aria-pressed="${mode===k}"><span>${label}</span><b>${number(k==='all'?total:groups[k].length)}</b></button>`).join('')
   lists.innerHTML=filtered().map(k=>{
    const set=groups[k],size=expanded.has(k)?set.length:5
    if(!set.length)return ''
    return `<section class="rs-list card" data-rs-list="${k}">
     <div class="rs-heading"><h3>${titles[k]}</h3><span>${number(Math.min(size,set.length))} / ${number(set.length)} นัด</span></div>
     <table aria-label="${titles[k]}"><thead><tr><th>วัน / เวลาไทย</th><th>รอบ</th><th>ทีม A</th><th>สกอร์</th><th>ทีม B</th><th>สถานะ</th><th>แหล่งข้อมูล</th><th>พบกัน</th></tr></thead>
     <tbody>${set.slice(0,size).map(row).join('')}</tbody></table>
     ${set.length>5?`<button type="button" data-rs-more="${k}" aria-expanded="${expanded.has(k)}">${expanded.has(k)?'ย่อรายการ':'ดูทั้งหมด '+number(set.length)+' นัด'}</button>`:''}
    </section>`
   }).join('')||`<div class="empty">${total?'ไม่มีนัดในสถานะนี้':'ยังไม่มีข้อมูลการแข่งขันในฤดูกาลนี้'}</div>`
   for(const b of panel.querySelectorAll('[data-rs-file]'))b.disabled=!filtered().some(k=>groups[k].length)
  }
  function update(){
   const q=new URLSearchParams()
   if(mode!=='all')q.set('status',mode)
   if(chosen)q.set('team',chosen)
   history.replaceState(null,'',path('competition',code,year)+(q.size?'?'+q:''))
   expanded.clear()
   draw()
  }
  panel.querySelector('#rsYear').onchange=e=>{location.hash=path('competition',code,e.target.value)}
  panel.querySelector('#rsTeam').onchange=e=>{chosen=e.target.value;update()}
  panel.addEventListener('click',e=>{
   const button=e.target.closest('button')
   if(!button)return
   const {rsStatus,rsGame,rsMore,rsFile}=button.dataset
   if(rsGame!=null)return showGame(games[Number(rsGame)],league)
   if(rsStatus){mode=rsStatus;update();counts.querySelector('[aria-pressed="true"]').focus({preventScroll:true})}
   if(rsMore){
    const collapse=expanded.has(rsMore)
    if(collapse)expanded.delete(rsMore)
    else expanded.add(rsMore)
    draw()
    const list=lists.querySelector('[data-rs-list="'+rsMore+'"]')
    if(collapse)list.scrollIntoView({block:'start'})
    else list.querySelectorAll('[data-rs-game]')[5]?.focus({preventScroll:true})
   }
   if(rsFile){
    const headers=['กีฬา','รายการ','ฤดูกาล','วันที่','เวลาไทย','รอบ','ทีม A','อันดับ A','สกอร์ A','สกอร์ B','ทีม B','อันดับ B','สถานะ','แหล่งข้อมูล','เวลาตรวจนัด (ไทย)']
    const output=filtered().flatMap(k=>groups[k].map(({m})=>[sport,league.name,league.seasons[year]?.label||year,m.date,time(m.utc),round(m),m.home,rank(m,0),...(m.ft||m.live||['','']),m.away,rank(m,1),details(m),provider(m,sport),stamp(m)]))
    window.saveRows(['Rallybook',sport,code,year,mode].join('-'),[headers,...output],rsFile)
   }
  })
  draw()
 }
 window.rbSeason={render}
})()
