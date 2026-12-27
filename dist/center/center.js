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
 ['การแข่งขัน',[['overview','ภาพรวม','grid'],['day','ผลรายวัน / สด','day'],['upcoming','โปรแกรมล่วงหน้า','clock'],['results','ผลย้อนหลัง','stats']]],
 ['ลีกและสถิติ',[['catalog','ประเทศ ลีกและถ้วย','cup'],['competition','ภาพรวมลีก','grid'],['league','ตารางคะแนน','rank'],['team','ทีมและสโมสร','team'],['players','ผู้เล่น','player'],['h2h','เปรียบเทียบ H2H','h2h']]],
 ['วิเคราะห์',[['research','วิเคราะห์ย้อนหลัง','stats'],['archive','คลังประวัติทั่วโลก','clock'],['odds','อัตราต่อรอง','trend'],['saved','ราคาที่บันทึก','saved'],['quality','ตรวจสอบข้อมูล','check']]]
]
function toggle(active){
 document.body.classList.toggle('drawer',active)
 q('#veil').hidden=!active
 q('#menuTrigger').setAttribute('aria-expanded',String(active))
 if(active){(q('#ct-panel')&&!q('#ct-panel').hidden?q('#ct-search'):q('#navQuery')).focus({preventScroll:true});window.rbDirectory?.reveal()}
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
  if(view==='day')return '#'
  if(['overview','catalog','database','saved','archive'].includes(view))return '#'+view
  if(view==='results'&&!code)return '#archive'
  if(['results','upcoming'].includes(view))return '#league'+base+'?view='+(view==='results'?'past':'next')
  let extra=''
  if(['team','h2h','research','players'].includes(view)&&a)extra='/'+encodeURIComponent(a)+(view==='h2h'&&b?'/'+encodeURIComponent(b):'')
  return '#'+view+base+extra
 }
 const current=route==='database'?'catalog':route==='league'&&round!=='table'?(round==='past'?'results':'upcoming'):route
 q('#destinations').innerHTML=sections.map(([name,items])=>`<section><h3>${name}</h3>${items.map(([key,label,art])=>`<a data-view="${key}" href="${href(key)}" ${key===current?'aria-current="page"':''}>${icon(art)}${label}</a>`).join('')}</section>`).join('')
 filter()
}
let media={badges:{},photos:{}}
const extraBadges=new Map()
function registerBadge(s,code,team,logo){
 if(s!==sport||typeof logo!=='string'||logo.length>250||!/^https:\/\/a\.espncdn\.com\/i\/teamlogos\/(?:[A-Za-z0-9_-]+\/){1,6}[A-Za-z0-9_-]+\.(?:png|webp|jpg|jpeg|gif)$/.test(logo))return
 const key=code+'|'+team
 if(!extraBadges.has(key))extraBadges.set(key,logo)
}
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
  if(!media.packs[name]){
   const src=extraBadges.get(img.dataset.code+'|'+key)
   if(src){
    img.dataset.file='provider';img.loading='lazy';img.referrerPolicy='no-referrer'
    img.hidden=false;img.src=src
   }
   continue
  }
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
function coverage(c,k){
 const path="/sports-center.html?sport="+k+"&day="+day
 const n=v=>Number(v||0).toLocaleString('en')
 return `<section class="rb-stats"><a href="${path}#catalog"><small>${sports[k]} · รายการที่มีข้อมูลแข่ง</small><strong>${n(c.leagues)}</strong><span>ค้นหาลีกและประเทศ ›</span></a>
 <a href="${path}#archive"><small>ผลจบการแข่งขัน</small><strong>${n(c.finished)}</strong><span>จาก ${n(c.matches)} นัดในคลัง</span></a>
 <a href="${path}#odds"><small>นัดที่มีเวลาบันทึกราคา</small><strong>${n(c.timedMatches)}</strong><span>ดูประวัติราคา ›</span></a></section>`
}
function overview(container,reports){
 const date=fmt(day,{day:'numeric',month:'long',year:'numeric',weekday:'long'})
 const catalogue=reports.length===1&&reports[0][2]?.primary?reports[0][2]:null
 container.innerHTML=`<div class="today-head"><b>${esc(date)}</b><input id="overviewDate" type="date" aria-label="วันที่ในภาพรวม" value="${esc(day)}"></div>
 <section class="panorama">${reports.map(([k,rep,cat])=>{
 const url='/sports-center.html?sport='+k+'&day='+day
 const list=rep?.rows||[],n=list.filter(m=>m.ft).length,live=list.filter(m=>classify(m)===1).length
 return `<article class="card"><h2>${ball(k)} ${sports[k]}</h2>
 <a class="total-link" href="${url}">ดูผลรายวันและสกอร์รายช่วง · ${rep?list.length:'–'} นัด ›</a>
 <div class="quick-topics">${reports.length>1&&cat?.primary?'<a href="'+url+'#overview">ข้อมูลรายฤดูกาล</a>':''}<a href="${url}#league?view=next">โปรแกรมล่วงหน้า</a>
 <a href="${url}#archive">ผลย้อนหลัง</a><a href="${url}#saved">ราคาที่บันทึก</a>
 <a href="${url}#catalog?sport=${k}&amp;connected=yes">ฐานข้อมูล</a><a href="${url}#research">วิเคราะห์ย้อนหลัง</a></div>
 <small>${rep?(rep.checked?'ตรวจล่าสุด '+fmt(rep.checked,{month:'short',day:'numeric'})+' '+time(rep.checked):'ชุดข้อมูล '+fmt(rep.asOf,{month:'short',day:'numeric'})):'โหลดผลไม่ได้'}</small></article>`
 }).join('')}</section>
 ${reports.map(([k,rep,cat])=>cat?.coverage?coverage(cat.coverage,k):'').join('')}
 ${catalogue&&window.rbSourceTables?.coverage?'<section class="card rb-coverage" aria-label="ข้อมูลลีกและฤดูกาล"></section>':''}
 <h2 class="topic">การแข่งขันรายวัน</h2>
 ${reports.map(([k,r])=>r?.rows?.length?`<section class="card daypick"><h3><a href="/sports-center.html?sport=${k}&day=${day}">${sports[k]} · ดูทั้งหมด ${r.rows.length} นัด</a></h3>${r.rows.slice(0,4).map(m=>`<div class="mini-game"><small>${time(m.utc)}</small><a href="/sports-center.html?sport=${k}&amp;day=${day}${teamPath(m,m.home)}">${esc(m.home)}</a><a href="/sports-center.html?${new URLSearchParams({sport:k,day,game:m.id})}"><b>${digits(m.ft||m.live)}</b></a><a href="/sports-center.html?sport=${k}&amp;day=${day}${teamPath(m,m.away)}">${esc(m.away)}</a></div>`).join('')}</section>`:`<div class=\"empty\">ยังไม่มีคู่แข่งขันสำหรับวันที่เลือก</div>`).join('')}`
 if(catalogue)window.rbSourceTables?.coverage?.(container.querySelector('.rb-coverage'),catalogue,day)
}
function quality(node,games,map,l,info){
 const n=games.length,items=games.map(m=>{
  const d=map?.[m.id]
  if(!d||['date','home','away','code','season'].some(k=>d[k]!=null&&m[k]!=null&&d[k]!==m[k]))return m
  return {...d,...m}
 })
 const fmtN=v=>v.toLocaleString('en')
 const pair=p=>Array.isArray(p)&&p.length===2&&p.every(v=>Number.isSafeInteger(v)&&v>=0)
 const validDay=d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().slice(0,10)===d
 const stamp=s=>typeof s==='string'&&validDay(s.slice(0,10))&&/T.*(?:Z|[+-]\d\d:\d\d)$/.test(s)?Date.parse(s):NaN
 const thai=t=>new Date(t+25200000).toISOString().slice(0,10)
 const latest=Math.max(...[stamp(info.checked),stamp(info.asOf),0].filter(Number.isFinite))
 const issues=[],evidence=[],counts={duplicate:0,score:0,time:0,rank:0},seen=new Set(),sources=new Map()
 const kinds={duplicate:'อาจซ้ำ',score:'สกอร์',time:'ลำดับเวลา',rank:'ที่มาอันดับ'}
 const rankStats={recorded:0,estimate:0,missing:0,rejected:0,both:0,verified:0}
 const norm=v=>String(v??'').normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase()
 let lastDay='',lastTime=0,finished=0
 // Read-only audit. Preserve order to catch misplaced rows and expose possible
 // duplicates rather than silently discarding them from coverage denominators.
 for(const m of items){
  const problems=new Map()
  const warn=(k,msg)=>{if(!problems.has(k))problems.set(k,new Set());problems.get(k).add(msg)}
  const start=stamp(m.utc),known=Number.isFinite(start),dayOK=validDay(m.date)
  const fixture=dayOK&&m.home&&m.away&&[m.date,known?start:null,...[norm(m.home),norm(m.away)].sort()]
  const keys=[m.id&&['id',m.id],m.eventRef&&['ref',m.eventRef],m.nativeId&&['native',m.nativeId],fixture].filter(Boolean).map(x=>JSON.stringify(x))
  if(keys.some(k=>seen.has(k)))warn('duplicate','รหัสซ้ำ หรือคู่ทีมและเวลาแข่งตรงกัน')
  for(const key of keys)seen.add(key)
  if(!dayOK||m.utc&&!known)warn('time','รูปแบบวันหรือเวลาไม่ถูกต้อง')
  if(known&&dayOK&&thai(start)!==m.date)warn('time','วันแข่งไม่ตรงเวลาไทย')
  if(dayOK){
   if(m.date<lastDay||m.date===lastDay&&known&&start<lastTime)warn('time','วันเวลาแข่งย้อนลำดับ')
   if(m.date!==lastDay)lastTime=0
   lastDay=m.date
   if(known)lastTime=start
  }
  if((m.ft!=null||m.live!=null)&&latest&&(known?start>latest:dayOK&&m.date>thai(latest)))warn('time','พบสกอร์ก่อนเวลาแข่งในชุดข้อมูล')
  if(m.ft!=null&&m.live!=null)warn('score','มีทั้งสกอร์สดและผลจบเกม')
  if([m.ft,m.live,m.ht,m.et,m.pen].some(p=>p!=null&&!pair(p)))warn('score','สกอร์ต้องเป็นจำนวนเต็มไม่ติดลบทั้งสองทีม')
  const final=pair(m.ft),ps=m.periods??[]
  if(final){
   ++finished
   if(pair(m.ht)&&m.ht.some((v,i)=>v>m.ft[i]))warn('score','สกอร์ครึ่งแรกเกินผลจบเกม')
   if(sport==='FB'&&pair(m.et)&&m.et.some((v,i)=>v<m.ft[i]))warn('score','สกอร์รวมต่อเวลาต่ำกว่าในเวลา')
   if(sport==='BB'&&m.ft[0]===m.ft[1])warn('score','ผลบาสเกตบอลเสมอ โปรดตรวจรูปแบบรายการ')
   if(sport==='VB'&&(Math.max(...m.ft)!==3||Math.min(...m.ft)>=3))warn('score','ผลเซตต่างจากระบบชนะ 3 เซต')
  }
  if(!Array.isArray(ps)||!ps.every(pair))warn('score','สกอร์รายช่วงไม่สมบูรณ์')
  else if(final&&ps.length){
   const periodSum=[0,1].map(i=>ps.reduce((sum,p)=>sum+(['VB','BV','TT'].includes(sport)?Number(p[i]>p[1-i]):p[i]),0))
   if(sport==='VB'&&ps.some(p=>p[0]===p[1]))warn('score','พบเซตที่จบเสมอ')
   if((sport!=='FB'||ps.length===2)&&periodSum.some((v,i)=>v!==m.ft[i]))warn('score','ผลรายช่วงรวมไม่ตรง หรือบันทึกไม่ครบ')
  }
  const provenance=[0,1].map(i=>{
   const r=m.rank?.[i],proof=m.rankSource?.[i],side=i?'ทีมเยือน':'ทีมเหย้า'
   if(r==null&&!proof)return 'missing'
   if(!Number.isInteger(r)||r<=0||r>=10000){warn('rank',side+' · อันดับไม่ถูกต้อง');return 'rejected'}
   if(!proof)return 'estimate'
   const recorded=stamp(proof.checkedAt)
   if(!known||!Number.isFinite(recorded)||![proof.provider,proof.scope].every(v=>typeof v==='string'&&v.trim())){
    warn('rank',side+' · ข้อมูลแหล่งที่มาหรือเวลาไม่ครบ');return 'rejected'
   }
   if(recorded>=start){warn('rank',side+' · บันทึกอันดับเมื่อเริ่มแข่งหรือหลังจากนั้น');return 'rejected'}
   if(final){
    const label=proof.provider+' · '+proof.scope
    sources.set(label,(sources.get(label)||0)+1)
    evidence.push([label,r,side,m.date,m.home,m.away,m.id,proof.checkedAt,m.utc])
   }
   return 'recorded'
  })
  if(final){
   for(const k of provenance)rankStats[k]++
   if(provenance.every(k=>k==='recorded'||k==='estimate'))rankStats.both++
   if(provenance.every(k=>k==='recorded'))rankStats.verified++
  }
  if(problems.size){
   for(const k of problems.keys())counts[k]++
   issues.push({m,notes:Array.from(problems.values(),v=>[...v].join(' · ')).join(' · ')})
  }
 }
 const odds=x=>!!(x.priceTrail?.length||x.odds?.some(b=>b&&Object.keys(b).length)||x.currentOdds&&Object.keys(x.currentOdds).length||x.markets&&Object.keys(x.markets).length)
 const checks=[['ผลจบการแข่งขัน',m=>pair(m.ft)],['เวลาเริ่มแข่ง',m=>Number.isFinite(stamp(m.utc))],['คะแนนรายช่วง',m=>pair(m.ht)||Array.isArray(m.periods)&&m.periods.some(pair)],['สถิติการแข่งขัน',m=>Object.keys(m.stats||{}).length||Object.keys(m.extraStats||{}).length],['รายชื่อผู้เล่น',m=>m.lineups?.some(arr=>arr?.length)],['เหตุการณ์',m=>m.events?.length],['สนาม',m=>m.stadium],['กรรมการ',m=>m.ref],['อัตราต่อรอง',odds],['เวลาบันทึกราคา',m=>odds(m)&&(m.priceTrail?.length||Object.keys(m.priceTimes||{}).length)]]
 const totals=checks.map(([name,f])=>[name,items.filter(f).length,n,'นัด'])
 const ranks=[['มีอันดับทั้งคู่ รวมค่าประมาณ',rankStats.both,finished,'นัด'],['บันทึกก่อนแข่งทั้งคู่',rankStats.verified,finished,'นัด'],
  ...[['บันทึกก่อนแข่ง',rankStats.recorded],['คำนวณโดยประมาณ',rankStats.estimate],['ไม่มีอันดับ',rankStats.missing],['อันดับที่ยืนยันไม่ได้',rankStats.rejected]].map(([k,v])=>[k,v,finished*2,'ฝั่ง'])]
 const bars=list=>`<section class="card quality">${list.map(([key,value,total,unit])=>`<div><span>${key}</span><progress aria-label="${key}" value="${value}" max="${total||1}"></progress><b>${fmtN(value)} / ${fmtN(total)} ${unit}</b></div>`).join('')}</section>`
 const problems=Object.entries(kinds).map(([k,label])=>[label,counts[k],n,'แถว'])
 const link=m=>'/sports-center.html?'+new URLSearchParams({sport,day:m.date,game:m.id})
 node.innerHTML=`<div class="meta"><strong>ตรวจสอบข้อมูล · ${fmtN(n)} นัดในฤดูกาล</strong><div class="exports"><button data-quality="csv">CSV</button><button data-quality="xlsx">Excel</button></div></div>
 <section class="card aboutdata rb-audit"><h3>${!n?'ยังไม่มีนัดให้ตรวจ':issues.length?'พบ '+fmtN(issues.length)+' แถวที่ควรตรวจสอบ':'ไม่พบข้อสังเกตจากการตรวจอัตโนมัติ'}</h3>
 <div class="qa-totals">${problems.map(([label,v])=>`<div class="${v?'qa-review':''}">${label}<strong>${fmtN(v)}</strong></div>`).join('')}</div>
 <p>ตรวจรหัสหรือคู่ทีมที่เวลาเดียวกัน สกอร์รวมและรายช่วง วันเวลาไทย และเวลาที่บันทึกอันดับ แต่ละแถวอาจพบหลายข้อ ระบบคงข้อมูลต้นฉบับทุกแถว</p>
 ${issues.length?`<details><summary>ดูรายการที่ควรตรวจสอบ${issues.length>30?' 30 แถวแรก · ดาวน์โหลดเพื่อดูทั้งหมด':''}</summary>
 ${issues.slice(0,30).map(({m,notes})=>`<article><b>${esc(m.date)} · ${esc(m.home)} – ${esc(m.away)}</b>${m.id&&validDay(m.date)?` <a href="${esc(link(m))}">ดูนัดนี้ ›</a>`:''}<p>${esc(notes)}</p></article>`).join('')}</details>`:''}</section>
 <h3 class="topic">อันดับก่อนแข่ง · เฉพาะนัดที่จบแล้ว</h3>${bars(ranks)}
 <section class="card aboutdata"><p>หนึ่งนัดมี 2 ฝั่ง นับเป็นอันดับที่บันทึกก่อนแข่งเมื่อมีผู้ให้ข้อมูล ขอบเขตตาราง และเวลาบันทึกก่อนเริ่มแข่งเท่านั้น ส่วนอันดับคำนวณจากผลในคลังอาจต่างจากผู้จัด บางรายการไม่มีตารางอันดับ</p>
 ${evidence.length?'<p>ดาวน์โหลด CSV หรือ Excel เพื่อดูบันทึกอันดับรายทีมและเวลาก่อนแข่ง</p>':''}
 ${[...sources].map(([name,v])=>`<p>${esc(name)} · ${fmtN(v)} ฝั่ง</p>`).join('')}</section>
 <h3 class="topic">ความครบถ้วนทุกนัด</h3>${bars(totals)}
 <section class="card aboutdata"><h3>แหล่งข้อมูลและการอัปเดต</h3><p>ชุดข้อมูลฤดูกาล ณ ${fmt(info.asOf,{year:'numeric',month:'long',day:'numeric'})} เวลา ${time(info.asOf)} น.</p><p>ใช้รอบอัปเดตรายชั่วโมงของ Rallybook บน Cloudflare แสดงเฉพาะข้อมูลที่จับคู่ได้ โปรแกรมและผลจากแหล่งฟรีอาจล่าช้า</p>
 <p>รายชื่อผู้เล่นและประวัติราคาในคลังจัดเก็บแยกตามฤดูกาล ข้อมูลเสริมบางส่วนอาจมีเฉพาะวันที่และรายการที่มีหลักฐานจากแหล่งข้อมูล เวลาเก็บราคาคือเวลาที่ระบบบันทึก ซึ่งอาจต่างจากเวลาที่ผู้ให้ราคาปรับจริง</p></section>`
 node.querySelectorAll('[data-quality]').forEach(b=>b.onclick=()=>window.saveRows('Rallybook-quality',[
  ['รายการ','ฤดูกาล','หัวข้อ','จำนวน','ทั้งหมด','หน่วย','วันที่','ทีมเหย้า','ทีมเยือน','รหัสนัด','เวลาบันทึกอันดับ','เวลาเริ่มแข่ง'],
  ...[...totals,...ranks,...problems,...[...sources].map(([k,v])=>[k,v,finished*2,'ฝั่ง'])].map(row=>[l.name,info.label,...row]),
  ...issues.map(({m,notes})=>[l.name,info.label,notes,'','','',m.date,m.home,m.away,m.id]),
  ...evidence.map(([label,r,side,...fields])=>[l.name,info.label,label,'#'+r,'',side,...fields])
 ],b.dataset.quality))
}
window.center={registerBadge,invalidate(release){
 store.clear()
 if(release){extraBadges.clear();loaded=null;loadMedia()}
},hasMark:k=>typeof media.badges?.[sport]?.[k]==='string',nav,archive,enhance,history,overview,quality,badge,photo,loadMedia,join}
document.addEventListener('error',e=>{if(e.target?.classList?.contains('clubmark'))e.target.hidden=true},true)
document.addEventListener('DOMContentLoaded',loadMedia)
})()
