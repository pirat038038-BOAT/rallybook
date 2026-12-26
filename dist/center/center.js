;(()=>{
'use strict'
const q=s=>document.querySelector(s)
const symbols={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 day:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M8 15h2m4 0h2',
 cup:'M7 4h10v6a5 5 0 0 1-10 0ZM7 6H3q0 6 5 6m9-6h4q0 6-5 6M12 16v4m-4 1h8',
 rank:'M4 20h16M5 16v-4h3v4m3 0V4h3v12m3 0V8h3v8',
 team:'M4 4l8-2 8 2v7q0 6-8 11-8-5-8-11ZM8 10h8',
 player:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a8 6 0 0 1 16 0v2',
 h2h:'M3 3h6v18H3z M15 3h6v18h-6z M9 12h6',
 trend:'M3 19h18M4 14l5-6 5 4 6-9', clock:'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9ZM12 7v5l4 2',
 saved:'M6 3h12v18l-6-4-6 4Z',check:'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9ZM8 12l3 3 5-6',
 stats:'M3 3v18h18M8 17V9m5 8V5m5 12v-6'
}
const icon=k=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${symbols[k]}"/></svg>`
const sections=[
 ['การแข่งขัน',[['overview','ภาพรวม','grid'],['day','ผลรายวัน / สด','day'],['all','รายวันทุกลีก','stats'],['upcoming','โปรแกรมล่วงหน้า','clock'],['results','ผลย้อนหลัง','stats']]],
 ['ลีกและสถิติ',[['catalog','ลีกและทัวร์นาเมนต์','cup'],['league','ตารางคะแนน','rank'],['team','ทีมและสโมสร','team'],['players','ผู้เล่น','player'],['h2h','เปรียบเทียบ H2H','h2h']]],
 ['วิเคราะห์',[['odds','อัตราต่อรอง','trend'],['saved','ราคาที่บันทึก','saved'],['quality','ตรวจสอบข้อมูล','check']]]
]
function toggle(active){
 document.body.classList.toggle('drawer',active)
 q('#veil').hidden=!active
 q('#menuTrigger').setAttribute('aria-expanded',String(active))
 if(active)q('#navQuery').focus()
}
q('#menuTrigger').onclick=()=>toggle(true)
q('#veil').onclick=q('#dismiss').onclick=()=>toggle(false)
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.body.classList.contains('drawer'))toggle(false)})
q('#rail').onclick=e=>{if(e.target.closest('a'))toggle(false)}
function filter(){
 const v=q('#navQuery').value.trim().toLowerCase()
 for(const el of document.querySelectorAll('#destinations section')){
  const links=el.querySelectorAll('a')
  links.forEach(a=>a.hidden=!(a.textContent+' '+a.dataset.view).toLowerCase().includes(v))
  el.hidden=!Array.from(links).some(a=>!a.hidden)
 }
}
q('#navQuery').oninput=filter
function nav(route,code,season,a,b,round){
 const base=code?'/'+encodeURIComponent(code)+'/'+encodeURIComponent(season):''
 const href=view=>{
  if(view==='all')return '#tool/all'
  if(view==='day')return '#'
  if(['overview','catalog','saved'].includes(view))return '#'+view
  if(['results','upcoming'].includes(view))return '#league'+base+'?view='+(view==='results'?'past':'next')
  let extra=''
  if(['team','h2h'].includes(view)&&a)extra='/'+encodeURIComponent(a)+(view==='h2h'&&b?'/'+encodeURIComponent(b):'')
  return '#'+view+base+extra
 }
 const current=location.hash==='#tool/all'?'all':route==='league'&&round!=='table'?(round==='past'?'results':'upcoming'):route
 q('#destinations').innerHTML=sections.map(([name,items])=>`<section><h3>${name}</h3>${items.map(([key,label,art])=>`<a data-view="${key}" href="${href(key)}" ${key===current?'aria-current="page"':''}>${icon(art)}${label}</a>`).join('')}</section>`).join('')
 filter()
}
let media={badges:{},photos:{}}
let loaded
const loadMedia=()=>loaded??=fetch('/api/data/center/media.json?v=2601').then(r=>r.json()).then(v=>{media=v;paint(document)}).catch(()=>{})
const visible=new IntersectionObserver(entries=>{
 for(const {isIntersecting,target:img} of entries){
  if(!isIntersecting)continue
  visible.unobserve(img)
  rbArchive.pictures(img.dataset.file,media.packs[img.dataset.file]).then(src=>{
   if(src&&img.isConnected)img.src=src
   else img.hidden=true
  }).catch(()=>img.hidden=true)
 }
},{rootMargin:'160px'})
function paint(scope){
 if(!media.packs)return
 for(const img of scope.querySelectorAll('img[data-mark]:not([data-file])')){
  const map=media.badges[sport]||{},key=img.dataset.mark
  const name=map[img.dataset.code+'|'+key]||map[key]
  if(!media.packs[name])continue
  img.dataset.file=name;img.hidden=false;visible.observe(img)
 }
}
function badge(t,k){
 return `<img alt="" class="clubmark" data-mark="${esc(t)}" data-code="${esc(k)}" hidden>`
}
const observer=new MutationObserver(entries=>{
 for(const entry of entries)for(const el of entry.addedNodes){
  if(el.nodeType===1&&el.querySelector('img[data-mark]'))paint(el)
 }
})
observer.observe(document.body,{subtree:true,childList:true})

function photo(t){
 const v=media.photos?.[sport]?.[t]
 if(!v?.file)return ''
 return `<figure class="stadium"><img loading="lazy" src="/center/venues/${encodeURIComponent(v.file)}" alt="สนามเหย้าของ ${esc(t)}"><figcaption><a rel="noopener noreferrer" target="_blank" href="${esc(v.source)}">Wikimedia Commons</a> · <a rel="noopener noreferrer" target="_blank" href="${esc(v.license)}">${esc(v.credit)}</a></figcaption></figure>`
}

const store=new Map()
async function archive(k,y){
 const key=k+'/'+y
 if(!store.has(key)){
  const p=rbArchive.query('/api/details/'+encodeURIComponent(k)+'/'+encodeURIComponent(y),sport)

   .then(json=>{window.markets?.books?.(json.books);return json.games})
   .catch(()=>{store.delete(key);return null})
  store.set(key,p)
  if(store.size>6)store.delete(store.keys().next().value)
 }
 return store.get(key)
}
function join(m,d){
 if(d&&(m.home!==d.home||m.away!==d.away||m.date!==d.date))return null
 if(!d&&!m.observed)return null
 const {quotes=[],...facts}=m.observed??{}
 const row={...d,...m,...facts,sport}
 if(facts.stadium)row.groundEstimate=false
 if(facts.stats)row.stats={...d?.stats,...facts.stats}
 if(quotes.length)row.priceTrail=[...(d?.priceTrail||[]),...quotes]
 return row
}
async function enhance(m,node){
 if(!m.season||!node){if(node)node.textContent='ยังไม่มีรายละเอียดนัดนี้';return}
 const data=await archive(m.code,m.season)
 if(!node.isConnected)return
 const d=join(m,data?.[m.id])
 if(!d){node.textContent=data?'ยังไม่มีข้อมูลเพิ่มเติมสำหรับนัดนี้':'โหลดสถิติเพิ่มเติมไม่ได้';return}
 const roster=window.insights.match(m,d),prices=window.markets.match(m,d)
 node.innerHTML=(roster||'')+(prices||'')||'<p>ยังไม่มีสถิติหรือราคาเพิ่มเติม</p>'
}
async function history(scope,list,focus){
 const nodes=Array.from(scope.querySelectorAll('[data-summary]'))
 const batches=new Map()
 for(const node of nodes){
  const m=list[Number(node.dataset.summary)]
  if(!m?.season)continue
  const key=m.code+'/'+m.season
  if(!batches.has(key))batches.set(key,[])
  batches.get(key).push({node,m})
 }
 for(const [key,items] of batches){
  if(!items[0].node.isConnected)break
  const result=await archive(...key.split('/'))
  for(const {node,m} of items){
   if(!node.isConnected)continue
   const d=join(m,result?.[m.id])
   const odds=d&&window.markets.history(m,d,focus||m.home)
   node.innerHTML=odds||''
   if(!odds)node.hidden=true
  }
 }
}
function coverage(c){
 const n=v=>Number(v||0).toLocaleString('en')
 return `<section class="rb-stats"><a href="#catalog"><small>รายการที่มีข้อมูลแข่ง</small><strong>${n(c.leagues)}</strong><span>ค้นหาลีกและประเทศ ›</span></a>
 <a href="#league?view=past"><small>ผลจบการแข่งขัน</small><strong>${n(c.finished)}</strong><span>จาก ${n(c.matches)} นัดในคลัง</span></a>
 <a href="#odds"><small>นัดที่มีเวลาบันทึกราคา</small><strong>${n(c.timedMatches)}</strong><span>ดูประวัติราคา ›</span></a></section>`
}
function overview(container,reports){
 const date=fmt(day,{day:'numeric',month:'long',year:'numeric',weekday:'long'})
 container.innerHTML=`<div class="today-head"><b>${esc(date)}</b><input id="overviewDate" type="date" aria-label="วันที่ในภาพรวม" value="${esc(day)}"></div>
 <section class="panorama">${reports.map(([k,rep,cat])=>{
 const url='/sports-center.html?sport='+k+'&day='+day
 const list=rep?.rows||[],n=list.filter(m=>m.ft).length,live=list.filter(m=>classify(m)===1).length
 return `<article class="card"><h2>${ball(k)} ${sports[k]}</h2>
 <a class="total-link" href="${url}">ดูผลและสกอร์รายช่วง · ${rep?list.length:'–'} นัด ›</a>
 <div class="quick-topics"><a href="${url}#league?view=next">โปรแกรมล่วงหน้า</a>
 <a href="${url}#league?view=past">ผลย้อนหลัง</a><a href="${url}#saved">ราคาที่บันทึก</a>
 <a href="#tool/all">รายวันทุกลีก${Number.isInteger(rep?.dailyCount)?' · '+rep.dailyCount+' นัด':''}</a></div>
 <small>${rep?(rep.checked?'ตรวจล่าสุด '+fmt(rep.checked,{month:'short',day:'numeric'})+' '+time(rep.checked):'ชุดข้อมูล '+fmt(rep.asOf,{month:'short',day:'numeric'})):'โหลดผลไม่ได้'}</small></article>`
 }).join('')}</section>
 ${reports.map(([k,rep,cat])=>cat?.coverage?coverage(cat.coverage):'').join('')}
 <h2 class="topic">คู่แข่งขันในศูนย์ลีก</h2>
 ${reports.map(([k,r])=>r?.rows?.length?`<section class="card daypick"><h3><a href="/sports-center.html?sport=${k}&day=${day}">${sports[k]} · ดูทั้งหมด ${r.rows.length} นัด</a></h3>${r.rows.slice(0,4).map(m=>`<a class="mini-game" href="/sports-center.html?${new URLSearchParams({sport:k,day,game:m.id})}"><small>${time(m.utc)}</small><span>${esc(m.home)}</span><b>${digits(m.ft||m.live)}</b><span>${esc(m.away)}</span></a>`).join('')}</section>`:`<div class=\"empty\">ยังไม่มีคู่แข่งขันสำหรับวันที่เลือก</div>`).join('')}`
}
function quality(node,games,map,l,info){
 const n=games.length,items=games.map(m=>join(m,map[m.id])||m)
 const odds=x=>!!(x.priceTrail?.length||x.odds?.some(b=>b&&Object.keys(b).length)||x.currentOdds&&Object.keys(x.currentOdds).length||x.markets&&Object.keys(x.markets).length)
 const checks=[['ผลจบการแข่งขัน',m=>m.ft],['เวลาเริ่มแข่ง',m=>m.utc],['อันดับก่อนแข่งทั้งคู่ในนัดที่จบ',m=>m.ft&&m.rank?.every(Boolean)],['คะแนนรายช่วง',m=>m.ht||m.periods?.length],['สถิติการแข่งขัน',m=>Object.keys(m.stats||{}).length||Object.keys(m.extraStats||{}).length],['รายชื่อผู้เล่น',m=>m.lineups?.some(arr=>arr?.length)],['เหตุการณ์',m=>m.events?.length],['สนาม',m=>m.stadium],['กรรมการ',m=>m.ref],['อัตราต่อรอง',odds],['เวลาบันทึกราคา',m=>odds(m)&&(m.priceTrail?.length||Object.keys(m.priceTimes||{}).length)]]
 const totals=checks.map(([name,f])=>[name,items.filter(f).length])
 node.innerHTML=`<div class="meta"><strong>ความครบถ้วน · ${n} นัดในฤดูกาล</strong><div class="exports"><button data-quality="csv">CSV</button><button data-quality="xlsx">Excel</button></div></div><section class="card quality">${totals.map(([key,value])=>`<div><span>${key}</span><progress value="${value}" max="${n||1}"></progress><b>${value.toLocaleString('en')} / ${n.toLocaleString('en')}</b></div>`).join('')}</section>
 <section class="card aboutdata"><h3>แหล่งข้อมูลและการอัปเดต</h3><p>ชุดข้อมูลฤดูกาล ณ ${fmt(info.asOf,{year:'numeric',month:'long',day:'numeric'})} เวลา ${time(info.asOf)} น.</p><p>ใช้รอบอัปเดตรายชั่วโมงของ Rallybook บน Cloudflare แสดงเฉพาะข้อมูลที่จับคู่ได้ โปรแกรมและผลจากแหล่งฟรีอาจล่าช้า</p>
 <p>รายชื่อผู้เล่นและประวัติราคาในคลังจัดเก็บแยกตามฤดูกาล ข้อมูลเสริมบางส่วนอาจมีเฉพาะวันที่และรายการที่มีหลักฐานจากแหล่งข้อมูล เวลาเก็บราคาคือเวลาที่ระบบบันทึก ซึ่งอาจต่างจากเวลาที่ผู้ให้ราคาปรับจริง</p>
 <p>อันดับคำนวณจากผลก่อนเริ่มแข่งที่มีในฐานข้อมูล อาจต่างจากผู้จัด บางรายการใช้กติกาเฉพาะและไม่มีตารางลีก</p></section>`
 node.querySelectorAll('[data-quality]').forEach(b=>b.onclick=()=>window.saveRows('Rallybook-quality',[['รายการ','ฤดูกาล','หัวข้อ','นัดที่มีข้อมูล','นัดทั้งหมด'],...totals.map(([key,v])=>[l.name,info.label,key,v,n])],b.dataset.quality))
}
window.center={hasMark:k=>typeof media.badges?.[sport]?.[k]==='string',nav,archive,enhance,history,overview,quality,badge,photo,loadMedia,join}
document.addEventListener('error',e=>{if(e.target?.classList?.contains('clubmark'))e.target.hidden=true},true)
document.addEventListener('DOMContentLoaded',loadMedia)
})()
