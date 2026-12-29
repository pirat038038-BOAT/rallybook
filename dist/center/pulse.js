// The comparison index only stores references. Scores always come from season packets.
;(()=>{
'use strict'
const bookKey='rallybook:observed:1',cache=new Map()
function saved(){try{return JSON.parse(localStorage.getItem(bookKey)||'[]')}catch{return []}}
function actions(r,{path,escape:e,reset}){
 const next=(hub,opts)=>e(path({...reset,hub,sport:r.code,...opts}))
 const compare=`<a data-nav href="${next('duel',{a:r.a,b:r.b,aid:r.aKey||r.aId,bid:r.bKey||r.bId,...(r.aKey&&r.bKey?{}:{country:r.country,league:r.league})})}">H2H</a>`
 const line=r.prices||r.history?.closing
 let save=''
 if(line){
  const row={code:r.code,id:r.id,a:r.a,b:r.b,aKey:r.aKey,bKey:r.bKey,date:r.date,league:r.league,start:r.start,prices:line,provider:r.prices?r.provider:r.history.provider,book:r.prices?r.book:r.history.book,at:r.prices?r.at:r.history.closeAt,tickAt:r.prices?r.tickAt:r.history.lastAt,checkedAt:r.prices?r.checkedAt:null,phase:r.prices?r.phase:'close'}
  save=`<button type="button" data-save-price="${e(JSON.stringify(row))}">☆ บันทึกราคา</button>`
 }
 const report=r.code==='FB'&&r.fcReport?`<a data-nav href="${next('athletes',{fcMatch:r.fcReport})}">รายงานแมตช์</a>`:''
 return `<div class="px-links">${report}${compare}${save}</div>`
}
document.addEventListener('click',event=>{
 const btn=event.composedPath().find(el=>el.dataset?.savePrice)
 if(!btn)return
 try{
  const x=JSON.parse(btn.dataset.savePrice),list=saved()
  list.unshift({...x,savedAt:new Date().toISOString()})
  localStorage.setItem(bookKey,JSON.stringify(list))
  btn.textContent='✓ บันทึกในเครื่องแล้ว'
  btn.disabled=true
 }catch{btn.textContent='พื้นที่บันทึกไม่พร้อม'}
})
const safeDay=d=>/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().startsWith(d)
async function file(k,api){
 if(!cache.has(k)){
  if(cache.size>=7)cache.delete(cache.keys().next().value)
  cache.set(k,api.data(k,api.force?'?v='+Date.now():'').catch(err=>{cache.delete(k);throw err}))
 }
 return cache.get(k)
}
function pager(rows,api,size=30){
 const {select,p,num}=api,last=Math.ceil(rows.length/size)||1
 const page=Math.max(1,Math.min(last,parseInt(p.get('page'))||1))
 const nav=last>1?`<nav class="px-pages">${page>1?select({page:page-1},'‹ ก่อนหน้า'):''}<span>หน้า ${num(page)} / ${num(last)}</span>${page<last?select({page:page+1},'ถัดไป ›'):''}</nav>`:''
 return [rows.slice((page-1)*size,page*size),nav]
}
function summary(root,api,pairs){
 if(!root.isConnected)return
 document.getElementById('metrics').innerHTML=pairs.map(([n,t])=>`<div><b>${api.num(n)}</b>${t}</div>`).join('')
}
function bind(root,api){
 root.onchange=e=>{
  const t=e.target
  if(t.matches('[data-choose]'))api.navigate(api.path({[t.name]:t.value,match:null,...(api.hub==='timeline'&&['country','day','league'].includes(t.name)?{clubset:null}:{}),...(t.name==='country'?{league:null}:{})}))
 }
 root.onsubmit=e=>{
  e.preventDefault()
  api.navigate(api.path({...Object.fromEntries(new FormData(e.target)),match:null}))
 }
}
const opts=(options,k,e)=>options.map(([v,t])=>`<option value="${e(v)}"${k===v?' selected':''}>${e(t)}</option>`).join('')
const title=r=>[r.country,r.league].filter(Boolean).join(' · ')
function report(rows,api){
 return rows.length?[['กีฬา','ประเทศ','ลีก','วันที่','เวลาไทย','A','Elo A','B','Elo B','ผล','สถานะ','ชนะ','อันดับก่อนแข่ง A','อันดับก่อนแข่ง B','อันดับล่าสุด A','อันดับล่าสุด B','ราคา A','X','ราคา B','เจ้ามือ','ออก (ไทย)','อัปเดต (ไทย)','ตรวจ (ไทย)','ที่มาราคาหลัก',...api.priceHistory.fields,'รหัสนัด','รหัส A','รหัส B','สกอร์รายช่วง','ที่มาอันดับก่อนแข่ง','ตลาดราคาหลัก','แหล่งราคาหลัก','ที่มาอันดับ A','ที่มาอันดับ B'],...rows.map(r=>[api.sports[r.code][1],r.country,r.league,r.date,r.start?api.time(r.start):'',r.a,r.elo?.[0],r.b,r.elo?.[1],r.score,api.states[api.state(r)],r.winner==='draw'?'เสมอ':r.winner==='a'||r.winner==='b'?r[r.winner]:'',r.rankA,r.rankB,r.positions?.[0]?.[0],r.positions?.[1]?.[0],r.prices?.[0],r.prices?.length===3?r.prices[1]:'',r.prices?.at(-1),r.book,api.quoteTime(r.at),api.quoteTime(r.tickAt),api.quoteTime(r.checkedAt),r.source,...api.priceHistory.cells(r),r.id,r.aKey,r.bKey,r.periods?.map(p=>p.join('-')).join(' / '),r.rankSource,r.prices?(r.prices.length===3?'1X2':'A/B'):'',r.prices?r.provider:'',...[0,1].map(i=>r.positions?window.rbPositions?.describe(r.positions[i]):'')])]:[]
}
async function hydrate(items,index,api,options={}){
 const requests=new Map(),rows=new Array(items.length)
 for(const [i,[day,entry]] of items.entries()){
  const m=index.editions[entry[2]],part=m[5][Math.floor(entry[3]/index.block)]
  if(!/^sn-[A-Z]{2,3}-\d+$/.test(part))throw Error('Archive key')
  if(!requests.has(part))requests.set(part,[])
  requests.get(part).push([i,day,entry,m])
 }
 const tasks=[...requests.entries()]
 async function pull(){
  while(tasks.length){
   if(options.root&&!options.root.isConnected)return
   const [part,batch]=tasks.shift()
   let pack
   try{pack=await file(part,api)}catch(error){
    if(!options.onMissing)throw error
    options.onMissing(batch.length)
    continue
   }
   for(const [i,day,[a,b,,pos,,location],[id,division,country,league,season]] of batch){
    const r=pack[id]?.[pos%index.block]
    const valid=(side,key)=>r[side+'Key']&&index.keys?index.keys[key]===r[side+'Key']:index.teams[key]===r[side]||index.aliases?.[key]?.includes(r[side])
    if(!r||r.date!==day||!valid('a',a)||!valid('b',b)){cache.clear();throw Error('Season changed')}
    rows[i]={...r,aKey:index.keys?.[a]??String(a),bKey:index.keys?.[b]??String(b),
     court:location===1?'home':location===2?'neutral':r.court,
     tournamentUrl:api.path({...api.reset,hub:'seasons',sport:index.code,division,edition:id,range:'completed'}),edition:id,division,code:index.code,country,league,season,url:api.path({...api.reset,hub:'seasons',sport:index.code,edition:id,division,q:r.id})}
   }
  }
 }
 await Promise.all(Array.from({length:Math.min(4,tasks.length)},pull))
 return rows.filter(Boolean)
}
const unique=items=>[...new Set(items.filter(Boolean))].sort((a,b)=>a.localeCompare(b,'th'))

// The on-page previews are deliberately separate from the timeline, totals and exports.
const previewSources=[
 {id:'rb-upcoming',provider:'OddsPapi',hours:8,limit:3},
 {id:'rb-the-odds-events',provider:'The Odds API',hours:3,limit:20}
]
// Only reviewed club aliases. A short label alone (e.g. St) is ambiguous.
// Alias matches require both sides, the sport and the same kickoff minute.
const previewAliases={
 FB:new Map([
  ['csmaritimo','maritimo'],['spbraga','braga'],['fcporto','porto'],
  ['wellingtonphoenixfc','wellingtonphoenix']
 ]),
 BB:new Map([
  ['gardnerwebbrunninbulldogs','gardnerwebbbulldogs'],['jacksonsttigers','jacksonstatetigers'],
  ['mississippistbulldogs','mississippistatebulldogs'],['missvalleystdeltadevils','mississippivalleystatedeltadevils'],
  ['washingtonstcougars','washingtonstatecougars']
 ]),
 IH:new Map([
  ['kiekkoespoo','kespoo'],['tapparatampere','tappara'],['lukkorauma','lukko'],['kalpahockey','kalpa'],
  ['karpatoulu','karpat'],['saipalappeenranta','saipa'],['lahtipelicans','pelicans'],
  ['djurgardensif','djurgardenhockey'],['farjestadkarlstad','farjestadbk'],['linkopinghc','linkopinghockey'],
  ['luleahf','luleahockey'],['timraaik','timraik'],['tpsturku','tps']
 ])
}
let previewTimer
function upcoming(root,c,day,list,{p,sports,iso,time,stamp},open){
 clearTimeout(previewTimer)
 if(p.get('page')&&p.get('page')!=='1')return
 if((p.get('sport')||'')!==c||p.has('day')&&p.get('day')!==day)return
 for(const [k,v] of p)if(v&&!['hub','sport','day','page','sort'].includes(k))return
 const now=Date.now()
 if(day!==iso(now)&&day!==iso(now+86400000))return
 const instant=t=>/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(Z|[+-]\d\d:\d\d)$/.test(t)&&safeDay(t.slice(0,10))?Date.parse(t):NaN
 const name=(code,s)=>{
  let value=String(s||'')
  if(['TN','TT','BD','CH','SN','MMA','BOX','MT'].includes(code))value=value.replace(/^([^,]+),\s*([^,]+)$/,'$2 $1')
  return value.normalize('NFKD').toLowerCase().replace(/[\u0300-\u036f]|[^\p{L}\p{N}\p{M}]/gu,'')
 }
 const key=(code,a,b)=>code+':'+[name(code,a),name(code,b)].sort().join('|')
 const seen=new Set(list.map(r=>key(r.code,r.a,r.b)))
 const timedPair=(code,start,a,b)=>{
  const aliases=previewAliases[code]
  if(!aliases||!Number.isFinite(start))return null
  const sides=[name(code,a),name(code,b)].map(x=>aliases.get(x)||x).sort()
  return code+':'+Math.floor(start/60000)+':'+sides.join('|')
 }
 const timedSeen=new Set(list.map(r=>timedPair(r.code,instant(r.start),r.a,r.b)).filter(Boolean))
 const candidates=[]
 let next=Infinity
 for(const source of previewSources){
  const template=document.getElementById(source.id)
  if(!template?.content)continue
  const checked=template.dataset.checked,at=instant(checked),expiry=at+source.hours*3600000
  if(!(at<=now&&now<expiry))continue
  next=Math.min(next,expiry)
  for(const row of template.content.querySelectorAll('p[data-sport]')){
   const code=row.dataset.sport,start=instant(row.querySelector('time')?.dateTime)
   if(!Object.hasOwn(sports,code)||c&&c!==code||!Number.isFinite(start)||iso(start)!==day)continue
   if(/\b(?:srl|simulated|simulation|virtual|cyber\w*|e[- ]?sports?|e[- ]?cricket|e[- ]?boxing)\b/i.test(row.textContent))continue
   const sides=row.querySelector('b')?.textContent.trim().split(' – '),league=row.querySelector('small')?.textContent.trim()
   if(!league||sides?.length!==2)continue
   const a=name(code,sides[0]),b=name(code,sides[1])
   if(!a||!b||a===b)continue
   const id=key(code,...sides),timed=timedPair(code,start,...sides)
   if(start<=now){seen.add(id);if(timed)timedSeen.add(timed);continue}
   candidates.push({id,timed,code,start,sides,league,source,checked})
  }
 }
 // Show one next match per sport on the overview. A sport view includes both sources' full previews.
 const shown=[],counts=new Map(),providers=new Map()
 for(const match of candidates.sort((a,b)=>a.start-b.start)){
  const {id,timed,code,start,source,checked}=match
  const group=c?source.provider:code,n=counts.get(group)||0
  if(seen.has(id)||timedSeen.has(timed)||n>=(c?source.limit:1))continue
  seen.add(id)
  if(timed)timedSeen.add(timed)
  counts.set(group,n+1)
  providers.set(source.provider,checked)
  next=Math.min(next,start)
  shown.push(match)
 }
 if(!shown.length)return
 const box=document.createElement('details')
 box.className='box px-upcoming'
 box.open=open??(shown.length<=3&&(!!c||!list.length))
 const add=(parent,tag,label)=>{
  const node=document.createElement(tag)
  node.textContent=label
  parent.append(node)
  return node
 }
 const heading=add(box,'summary','ตารางเสริมจาก '+[...providers.keys()].join(' และ ')+' · '+shown.length+' คู่ · เวลาไทย')
 add(heading,'small','แสดงเฉพาะบนเว็บ ไม่นับรวมและไม่ส่งออก')
 for(const [provider,checked] of providers)add(heading,'small',provider+' ตรวจเมื่อ '+stamp(checked)+' น.')
 for(const {code,start,sides,league,source} of shown){
  const match=add(box,'p','')
  match.dataset.provider=source.provider
  match.dataset.sport=code
  add(match,'time',time(start)).dateTime=new Date(start).toISOString()
  add(match,'b',sides.join(' – '))
  add(match,'small',[sports[code][1],league,source.provider].join(' · '))
 }
 root.querySelector('.px-caption').after(box)
 const empty=root.querySelector('.empty')
 if(empty)empty.textContent='ตารางหลักยังไม่มีรายการสำหรับวันที่เลือก'
 previewTimer=setTimeout(()=>{
  if(!box.isConnected)return
  box.remove()
  upcoming(root,c,day,list,{p,sports,iso,time,stamp},box.open)
 },Math.max(0,next-Date.now()))
}

async function timeline(root,c,api){
 const {p,today,escape:e,iso,select,num,fixture,state,sports}=api
 const day=safeDay(p.get('day'))?p.get('day'):today,shift=n=>iso(Date.parse(day)+86400000*n)
 const meta=await file('index',api),old=day<meta.fromDay
 const dayLabel=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{weekday:'short',day:'numeric',month:'short',timeZone:'Asia/Bangkok'})
 const dateLink=d=>({day:d,league:null,clubset:null})
 const dates=`<div class="px-days">${select(dateLink(shift(-7)),'‹ 7 วัน') + Array.from({length:7},(_,i)=>shift(i-3)).map(d=>select(dateLink(d),d===today?'วันนี้':dayLabel.format(new Date(d)),day===d)).join('') +select(dateLink(shift(7)),'7 วัน ›')}</div>`
 let list=[]
 if(old&&c){
  const idx=await file('meet-'+c,api)
  list=await hydrate((idx.events[day]||[]).map(r=>[day,r]),idx,api)
  await window.rbPositions?.load(c,api.force)
  for(const r of list)r.positions=[0,1].map(i=>window.rbPositions?.lookup(c,r,i))
 }else if(!old){
  list=await window.rbDesk.dayRows(meta,day,c,k=>file(k,api))
 }
 if(!c||c==='FB')await window.rbFootballCareer?.addReports?.(list,api.force)
 const area=p.get('country')||'',league=p.get('league')||'',k=p.get('range')||'',q=p.get('q')||''
 const rankTypes=[['','อันดับทุกประเภท'],['verified-both','✓ ยืนยันทั้ง A และ B'],['verified','✓ ยืนยันอย่างน้อย 1 ฝ่าย'],['pending','ยังยืนยันไม่ครบ 2 ฝ่าย'],['feed','อันดับจากต้นทาง / ทีมวาง'],['calc','คำนวณจากตาราง / FIDE'],['rb','ประเมิน RB'],['ref','อ้างอิงลีกอื่น'],['missing','ยังไม่มีอันดับ']]
 const ranking=rankTypes.some(([v])=>v===p.get('ranking'))?p.get('ranking'):''
 const classOf=v=>!v?'missing':v[1]==='rb'?'rb':v[1]==='reference'?'ref':['calc','standard'].includes(v[1])?'calc':'feed'
 const confirmed=r=>(r.positions||[]).filter(v=>window.rbPositions?.verified(v)).length
 const eligible=r=>{
  if(ranking==='verified-both')return confirmed(r)===2
  if(ranking==='verified')return confirmed(r)>0
  if(ranking==='pending')return confirmed(r)<2
  return !ranking||(r.positions||[null,null]).some(v=>classOf(v)===ranking)
 }
 const countries=unique([area,...list.map(r=>r.country)])
 const leagues=unique([league,...list.filter(r=>!area||area===r.country).map(r=>r.league)])
 const rows=list.filter(r=>eligible(r)&&(!area||area===r.country)&&(!league||league===r.league)&&[r.a,r.b,r.country,r.league].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
 // Pass a division only when every visible match belongs to that exact competition.
 if(league&&c&&rows.length&&root.isConnected){
  const divisions=unique(rows.map(r=>r.division||r.positions?.find(v=>v?.[7])?.[7]||(/^[A-Z0-9]+\/\d{4}\//.test(r.id)?c+'-'+r.id.split('/')[0]:'')))
  const ids=unique(rows.map(r=>r.edition||r.positions?.find(v=>v?.[6])?.[6]))
  const link=document.querySelector('#tabs a[href*="hub=seasons"]')
  if(link&&divisions.length===1&&rows.every(r=>r.division||r.positions?.some(v=>v?.[7])||r.id.includes('/'))){
   const url=new URL(link.href)
   url.searchParams.set('division',divisions[0]);url.searchParams.delete('league')
   if(ids.length===1)url.searchParams.set('edition',ids[0])
   link.href=url.pathname+url.search
  }
 }
 const filter=[['','ทั้งหมด'],['live','กำลังแข่ง'],['scheduled','ยังไม่แข่ง'],['completed','จบแล้ว'],['review','รอผล'],['priced','มีราคา']]
 const fits=(r,v)=>!v||v==='priced'&&r.prices||v==='review'&&['unconfirmed','postponed'].includes(state(r))||state(r)===v
 const picked=window.rbDayStudio.resolve(rows,api).rows
 const filters=filter.map(([v,t])=>select({range:v},t+' '+num(picked.filter(r=>fits(r,v)).length),v===k)).join('')
 const byTime=p.get('sort')==='time'
 const scope=window.rbDayStudio.resolve(rows.filter(r=>fits(r,k)),api)
 const results=scope.rows.sort((a,b)=>(byTime?0:title(a).localeCompare(title(b),'th'))||((Date.parse(a.start)||Infinity)-(Date.parse(b.start)||Infinity))||title(a).localeCompare(title(b),'th'))
 const [page,nav]=pager(results,api)
 const verifiedSides=results.reduce((n,r)=>n+confirmed(r),0)
 const checked=results.length?'<b class="rb-confirmed">ยืนยันอันดับ '+num(verifiedSides)+' / '+num(results.length*2)+' ฝ่าย · ครบสองฝ่าย '+num(results.filter(r=>confirmed(r)===2).length)+' นัด</b>':''
 const tennis=c==='TN'?'<a href="/index.html?section=daily&amp;day='+day+'">เปิดหน้าเทนนิสเดิม · '+day+' ↗</a> · ':''
 const picks=`<form class="px-filters">
 <label>วันที่แข่งขัน<input name="day" type="date" value="${day}" data-choose></label>
 <label>ประเทศ<select name="country" data-choose><option value="">ทุกประเทศ</option>${opts(countries.map(t=>[t,t]),area,e)}</select></label>
 <label>ลีก / ทัวร์นาเมนต์<select name="league" data-choose><option value="">ทุกลีก</option>${opts(leagues.map(t=>[t,t]),league,e)}</select></label>
 <label>สถานะอันดับ<select name="ranking" data-choose>${opts(rankTypes,ranking,e)}</select></label>
 <label>ค้นหาคู่แข่งขัน<input name="q" value="${e(q)}" placeholder="ชื่อทีม หรือนักกีฬา"></label><button>ค้นหา</button>${select({country:null,league:null,q:null,range:null,day:null,clubset:null,ranking:null},'ล้างตัวกรอง')}</form>`
 const sections=[]
 for(const row of page){
  const group=sections.at(-1)
  if(group&&group[0].code===row.code&&group[0].division===row.division&&title(group[0])===title(row))group.push(row)
  else sections.push([row])
 }
 const head=([r])=>`<div class="card-h">${select({league:r.league,sport:r.code,country:r.country,clubset:null},e(title(r)))}<small>${r.edition?select({...api.reset,hub:'seasons',sport:r.code,country:r.country,division:r.division,edition:r.edition,carryDay:day},'ดูฤดูกาล →'):sports[r.code][1]}</small></div>`
 const empty=old&&!c?'เลือกกีฬาเพื่อดูวันย้อนหลังจากคลังรายฤดูกาล':'ไม่มีคู่แข่งขันที่ตรงกับตัวกรองในวันนี้'
 root.innerHTML=picks+'<div data-dcal></div>'+dates+`<nav class="px-options">${filters}</nav><div class="ds-studio"></div>
 <div class="rb-pos-guide">${checked}${tennis}${window.rbPositions?.legend||''}</div><div class="px-caption"><b>${api.date(day)} · ${num(results.length)} นัด</b><span>${select({sort:null},'แยกลีก',!byTime)} ${select({sort:'time'},'เรียงเวลา',byTime)}</span></div>
 ${sections.map(g=>`<section class="box px-day">${head(g)}${g.map(fixture).join('')}</section>`).join('')||`<p class="empty">${empty}</p>`}${nav}`
 if(!root.isConnected)return []
 if(!old)upcoming(root,c,day,list,api)
 window.rbDailyCal.mount(root.querySelector('[data-dcal]'),{api,day,code:c,meta,file:k=>file(k,api)})
 window.rbDayStudio.mount(root.querySelector('.ds-studio'),{api,day,code:c,...scope})
 const el=root.querySelector('.px-days .selected')
 if(el)el.parentNode.scrollLeft=el.offsetLeft-el.parentNode.offsetLeft-el.parentNode.clientWidth/2+el.clientWidth/2
 summary(root,api,[[picked.length,'ทั้งหมด'],[picked.filter(r=>state(r)==='live').length,'กำลังแข่ง'],[picked.filter(r=>state(r)==='completed').length,'จบแล้ว']])
 return results.length?()=>report(results,api):[]
}


async function duel(root,c,api){
 const {p,escape:e,num,select,fixture,reset}=api
 const idx=await file('meet-'+c,api),{teams,events,editions}=idx
 const {keys=[],labels=[],aliases={},native={}}=idx
 const normal=v=>String(v||'').normalize('NFKC').toLowerCase().trim().replace(/\s+/g,' ')
 const shown=i=>{
  const ed=editions[labels[i]],id=keys[i]||''
  if(id.startsWith('fide-'))return teams[i]+' · FIDE '+id.slice(5)
  if(!ed)return teams[i]
  const sex=({men:'ชาย',women:'หญิง',m:'ชาย',w:'หญิง',male:'ชาย',female:'หญิง',mixed:'ผสม'})[normal(ed[6])]
  return [teams[i],ed[2],sex,ed[3]].filter(Boolean).join(' · ')
 }
 const variants=teams.map((name,i)=>[name,...(aliases[i]||[])].map(normal))
 const resolve=side=>{
  const raw=(p.get(side)||'').trim(),query=normal(raw),token=p.get(side+'id')
  if(!query&&!token)return {i:-1,choices:[],raw}
  if(token&&keys.includes(token)){
   const i=keys.indexOf(token)
   return {i,choices:[i],raw:teams[i]}
  }
  let choices=[]
  for(let i=0;i<teams.length;i++)if(variants[i].includes(query))choices.push(i)
  if(token&&keys.length){
   const byId=choices.filter(i=>native[i]===token)
   if(byId.length)choices=byId
   else if(/^(?:p-|fide-)/.test(token))return {i:-1,choices,raw,stale:true}
  }
  // A direct link from a schedule may predate the participant index. Use
  // only exact edition labels and never auto-select a same-name opponent.
  if(choices.length>1&&p.get('league')){
   const scoped=new Set()
   const matches=editions.map(ed=>ed[3]===p.get('league')&&(!p.get('country')||ed[2]===p.get('country')))
   const candidates=new Set(choices)
   for(const rows of Object.values(events))for(const r of rows)if(matches[r[2]]){
    if(candidates.has(r[0]))scoped.add(r[0])
    if(candidates.has(r[1]))scoped.add(r[1])
   }
   if(scoped.size)choices=[...scoped]
  }
  const i=choices.length===1?choices[0]:-1
  return {i,choices,raw:i<0?raw:teams[i]}
 }
 const left=resolve('a'),right=resolve('b'),A=left.i,B=right.i,a=left.raw,b=right.raw
 const pair=(x,y)=>({a:x<0?a:teams[x],b:y<0?b:teams[y],aid:keys[x],bid:keys[y]})
 const picks=(side,choice)=>{
  if(choice.i>=0||!choice.raw&&!choice.stale)return ''
  const caption=choice.stale?'รหัสเดิมไม่ตรงกับข้อมูลปัจจุบัน':choice.choices.length?'พบหลายรายการที่ใช้ชื่อเดียวกัน':'ไม่พบชื่อนี้ในคลัง'
  return `<section class="box px-panel"><h3>ฝ่าย ${side.toUpperCase()} · ${caption}</h3><p>${choice.choices.length?'เลือกทีม หรือนักกีฬาที่ต้องการก่อนรวมสถิติ':'ลองพิมพ์ชื่อบางส่วนแล้วเลือกจากรายการ'}</p><div class="px-grid">${choice.choices.map(i=>select({...reset,...pair(side==='a'?i:A,side==='b'?i:B),n},e(shown(i)))).join('')}</div></section>`
 }
 const n=['5','10','15','20','25','0'].includes(p.get('n'))?p.get('n'):'10'
 const opponents=new Map(),games=[],next=[],popular=new Map()
 const blocked=A<0||A===B||B<0&&(!!b||right.stale)
 for(const day of Object.keys(events).sort().reverse())for(const r of events[day]){
  const [x,y,,,st]=r
  if(A===-1){
   if(popular.size<1500)for(const id of [x,y])popular.set(id,(popular.get(id)||0)+1)
   continue
  }
  const first=x===A||y===A,second=x===B||y===B
  if(first){
   const other=x===A?y:x
   opponents.set(other,(opponents.get(other)||0)+1)
  }
  if(blocked||!first&&!second)continue
  // Load both histories before filtering or paging. H2H is their intersection.
  if(st>0)games.push([day,r])
  else if(st<0&&first&&(!b||second)&&day>=api.today)next.push([day,r])
 }
 const selectors=(A>=0&&A===B?'<p class="px-note">กรุณาเลือกคู่แข่งที่ต่างจากฝ่าย A</p>':'')+`<form class="px-filters">
 <label>ฝ่าย A<input required name="a" value="${e(a)}" list="px-a" placeholder="ทีม / นักกีฬา" autocomplete="off"><datalist id="px-a"></datalist></label>
 <a data-nav href="${e(api.path({...reset,a:b,b:a,aid:keys[B],bid:keys[A],n}))}" aria-label="สลับฝ่าย A และ B" ${!b?'hidden':''}>⇄</a>
 <label>ฝ่าย B<input name="b" value="${e(b)}" list="px-b" placeholder="เลือกคู่แข่ง" autocomplete="off"><datalist id="px-b"></datalist></label>
 <input type="hidden" name="division" value=""><input type="hidden" name="venue" value="">
 <button type="submit">เปรียบเทียบ</button>${select(reset,'ล้างค่า')}</form>`
 const list=(A<0?popular:opponents)
 const sorted=[...list].sort((x,y)=>y[1]-x[1]).slice(0,18)
 const suggest=`<section class="box px-panel"><h3>${A<0?'เลือกทีม / นักกีฬา':'คู่แข่งที่พบ'}</h3><div class="px-grid">${sorted.map(([id,count])=>select({...reset,a:A<0?teams[id]:a,aid:keys[A<0?id:A],b:A<0?null:teams[id],bid:A<0?null:keys[id],n},e(shown(id))+(A<0?'':' · '+count))).join('')}</div></section>`
 const history=[A,B].filter(id=>id>=0).flatMap(id=>(idx.observed?.[id]||[]).map(([source,name,first,last,clubCountry])=>`<p><b>${id===A?'A':'B'} · ${e(name)}</b> · ${e(clubCountry||'')} ${e(source||'ไม่ระบุแหล่ง')} · ${api.date(first)} – ${api.date(last)}</p>`))
 const namesPanel=history.length?`<details><summary>ชื่อที่พบตามแหล่งข้อมูลและช่วงการแข่งขัน</summary>${history.join('')}<small>ใช้วันที่แข่งขันนัดแรกและนัดสุดท้ายที่พบในคลัง</small></details>`:''
 root.innerHTML=selectors+picks('a',left)+picks('b',right)+(blocked?(!a||A>=0&&!b?suggest:''):
  `<div class="rd-jump">${window.rbDesk.participant(c,keys[A],a,e)}${b?window.rbDesk.participant(c,keys[B],b,e):''}</div>${namesPanel}
  <div class="px-archive"><div class="empty">กำลังอ่านประวัติรายนัดและอันดับก่อนแข่ง…</div></div>
  <div class="px-ahead"></div>${!b?suggest:''}`)
 const controls={}
 for(const [side,current] of [['a',A],['b',B]]){
  const input=root.querySelector('input[name='+side+']'),matches=new Map()
  const fill=()=>{
   const text=normal(input.value)
   matches.clear()
   const collect=i=>{
    if(!variants[i].some(v=>v.includes(text))&&!(keys[i]&&keys[i].includes(text)))return
    let value=shown(i)
    if(matches.has(value))value+=' · '+(native[i]||keys[i]?.slice(-6)||'')
    matches.set(value,i)
   }
   if(side==='b'&&A>=0)for(const i of opponents.keys()){collect(i);if(matches.size===65)break}
   for(let i=0;i<teams.length&&matches.size<65;i++)if(side==='a'||!opponents.has(i))collect(i)
   root.querySelector('#px-'+side).innerHTML=[...matches.keys()].map(name=>`<option value="${e(name)}"></option>`).join('')
  }
  let chosen=current
  input.oninput=()=>{
   if(matches.has(input.value)){chosen=matches.get(input.value);return}
   chosen=-1;fill()
  }
  input.onfocus=fill
  controls[side]=()=>chosen>=0?{[side]:teams[chosen],[side+'id']:keys[chosen]}:{[side]:input.value.trim(),[side+'id']:null}
 }
 root.onsubmit=ev=>{
  ev.preventDefault()
  api.navigate(api.path({...reset,...controls.a(),...controls.b(),n}))
 }
 if(blocked){
  summary(root,api,[[teams.length,'ทีม / นักกีฬาในคลัง'],[editions.length,'ฤดูกาล / ปี']])
  return []
 }
 const host=root.querySelector('.px-archive')
 const competitors=[A,B].filter(i=>i>=0).map(i=>({name:teams[i],id:keys[i]??String(i)}))
 let missing=0,selection
 const rows=await hydrate(games,idx,api,{root,onMissing:n=>{missing+=n}})
 if(c==='FB')await window.rbFootballCareer?.addReports?.(rows,api.force)
 if(!root.isConnected)return []
 const notices=[]
 if(missing)notices.push('โหลดประวัติไม่สำเร็จ '+num(missing)+' นัด สถิติคำนวณเฉพาะข้อมูลที่โหลดได้ โปรดกดรีเฟรชเพื่อลองอีกครั้ง')
 try{await window.rbHistoryRanks.apply(c,idx,rows)}catch{
  notices.push('ตรวจอันดับย้อนหลังไม่สำเร็จในบางรายการ')
 }
 if(!root.isConnected)return []
 if(notices.length)host.before(Object.assign(document.createElement('p'),{className:'px-note',role:'status',textContent:notices.join(' · ')}))
 if(!window.rbHistory){
  host.innerHTML=rows.filter(r=>r.aKey===competitors[0].id||r.bKey===competitors[0].id).filter(r=>B<0||r.aKey===competitors[1].id||r.bKey===competitors[1].id).slice(0,25).map(fixture).join('')+'<p>โปรดรีเฟรชเพื่อโหลดกราฟและตัวกรอง</p>'
  return []
 }
 const update=state=>{
  selection=state
  const matches=state.selection[state.who].games
  const selected=competitors[state.who].id
  const results=matches.map(r=>r.winner==='draw'?'D':r[r.winner+'Key']===selected?'W':'L')
  const labels=[['W','ชนะ'],['D','เสมอ'],['L','แพ้']]
  const items=labels.filter(([k])=>k!=='D'||results.includes('D')||['FB','FS','AF','CH','RG','MMA','BOX','MT','HB','CR'].includes(c))
  summary(root,api,items.map(([k,label])=>{
   const count=results.filter(v=>v===k).length
   return [count,label+(results.length?' '+(count*100/results.length).toFixed(1)+'%':'')+' · '+(state.who?'B':'A')]
  }))
  if(root.isConnected){
   const params={n:String(state.limit),venue:state.venue==='all'?null:state.venue,division:state.division,
    season:state.season,hxLayout:state.layout,hxMode:state.pair?'pair':'personal',hxSide:state.who?'b':null,
    hxDates:state.calendar.kind==='dates'?'1':null,hxFrom:state.calendar.from,hxTo:state.calendar.to}
   window.history.replaceState(window.history.state,'',api.path(params))
  }
 }
 window.rbHistory.mount(host,{code:c,teams:competitors,rows,archiveKeys:true,pair:B>=0&&p.get('hxMode')!=='personal',who:p.get('hxSide')==='b'?1:0,
  season:p.get('season'),division:p.get('division'),limit:n,venue:p.get('venue'),layout:p.get('hxLayout'),
  dates:p.get('hxDates')==='1',from:p.get('hxFrom'),to:p.get('hxTo'),change:update,
  actions:r=>actions(r,api)+window.rbDesk.button(r,e)})
 if(next.length){
  const ahead=root.querySelector('.px-ahead')
  hydrate(next.slice(-12).reverse(),idx,api,{root}).then(items=>{
   if(!ahead.isConnected)return
   const upcoming=items.filter(r=>api.state(r)==='scheduled').sort((x,y)=>x.date.localeCompare(y.date)||(Date.parse(x.start)||Infinity)-(Date.parse(y.start)||Infinity)).slice(0,3)
   if(upcoming.length)ahead.innerHTML='<h3>นัดถัดไป</h3><section class="box">'+upcoming.map(fixture).join('')+'</section>'
  }).catch(()=>{ahead.textContent='โหลดนัดถัดไปไม่สำเร็จ'})
 }
 return ()=>{
  const {pair,layout,who,limit,venue,selection:sets}=selection
  const indices=layout==='split'||pair?sets.map((_,i)=>i):[who]
  const totals=indices.map(i=>{
   const values=sets[i].games.map(r=>r.winner==='draw'?'D':r[r.winner+'Key']===competitors[i].id?'W':'L')
   return ['W','D','L'].map((k,j)=>{
    const count=values.filter(v=>v===k).length
    return [competitors[i].name+' '+['ชนะ','เสมอ','แพ้'][j],count,values.length?+(100*count/values.length).toFixed(2):'']
   })
  }).flat()
  const distinct=[...new Set(indices.flatMap(i=>sets[i].games))].sort((a,b)=>b.date.localeCompare(a.date))
  const base=report(distinct,api)
  const heading=['โหมด','นัดล่าสุด','สนาม','โหลดไม่ครบ (นัด)',...totals.flatMap(([k])=>[k,k+' %'])]
  const values=[pair?'H2H':'รายบุคคล / ทีม',limit||'ทั้งหมด',venue,missing,...totals.flatMap(([,count,rate])=>[count,rate])]
  return base.length?base.map((row,i)=>[...row,...(i?values:heading)]):[heading,values]
 }
}

async function tracked(root,c,api){
 const {escape:e,select,p,quoteTime:t,num,phase,sports}=api
 const index=await file('observed',api),mine=p.get('mode')==='mine'
 const key=index.find(a=>a[0]===p.get('month'))?.[0]||index[0]?.[0]
 const sets=mine?saved().map(r=>({meta:r,quotes:[r]})):key?await file('observed-'+key,api):[]
 const query=p.get('q')||'',book=p.get('book')||''
 const source=sets.filter(r=>Object.hasOwn(sports,r.meta.code)&&(!c||c===r.meta.code))
 const books=unique(source.map(r=>r.meta.book))
 const all=source.filter(({meta:m})=>(!book||book===m.book)&&[m.a,m.b,m.league,m.book].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
 all.sort((a,b)=>b.quotes.at(-1).savedAt.localeCompare(a.quotes.at(-1).savedAt))
 const [page,nav]=pager(all,api,22)
 const heading=['บันทึก (ไทย)','ตรวจจากฟีด','ออกราคา','ปรับราคาล่าสุด','ช่วง','A','X','B']
 const cells=q=>[t(q.savedAt),t(q.checkedAt),t(q.at),t(q.tickAt),phase[q.phase]||'',q.prices[0],q.prices.length===3?q.prices[1]:'',q.prices.at(-1)]
 const rows=page.map(({meta:m,quotes})=>`<section class="box"><div class="card-h"><div><small>${e(m.league)} · ${e(m.date)}</small><br>${select({...api.reset,hub:'duel',sport:m.code,a:m.a,b:m.b,aid:m.aKey,bid:m.bKey,league:m.league,country:m.country},e(m.a)+' – '+e(m.b))}</div><b>${e(m.book)} · ${m.prices?.length===3||quotes[0].prices.length===3?'1X2':'A/B'}</b></div>
 <div class="px-scroll"><table><thead><tr>${heading.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${quotes.slice().reverse().map(q=>`<tr>${cells(q).map((v,i)=>`<td>${v===''?'—':e(i>=5?Number(v).toFixed(2):v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`)
 root.innerHTML=`<nav class="px-options">${select({mode:null,book:null},'ระบบเก็บล่วงหน้า',!mine)}${select({mode:'mine',book:null},'ที่บันทึกในเครื่อง',mine)}${select({...api.reset,hub:'fixtures',range:'priced'},'ดูราคาก่อนแข่ง →')}</nav>
 <form class="px-filters">${mine?'':`<label>เดือนที่บันทึก<select name="month" data-choose>${opts(index.map(r=>[r[0],r[0]]),key,e)}</select></label>`}
 <label>เจ้ามือ<select name="book" data-choose><option value="">ทั้งหมด</option>${opts(books.map(v=>[v,v]),book,e)}</select></label><label>ค้นหาทีมหรือรายการ<input name="q" value="${e(query)}"></label><button>ค้นหา</button></form>
 <p class="px-note">${mine?'บันทึกส่วนตัวเก็บในเบราว์เซอร์เครื่องนี้ กด ☆ ที่ราคาเพื่อเก็บพร้อมเวลา':'เก็บเฉพาะราคาก่อนเริ่มที่ฟีดให้มาเมื่อพบครั้งแรกหรือราคาเปลี่ยน'} · เวลาบันทึกเป็นคนละค่ากับเวลาเปิดและปิดตลาด · เวลาไทย UTC+7</p>
 ${rows.join('')||'<div class="empty">ยังไม่มีราคาที่บันทึกในตัวกรองนี้</div>'}${nav}`
 summary(root,api,[[all.length,'ชุดราคา'],[all.reduce((n,r)=>n+r.quotes.length,0),'บันทึก'],[new Set(all.map(r=>r.meta.book)).size,'เจ้ามือ']])
 return all.length?()=>[['กีฬา','รายการ','วันที่แข่ง','A','B','เจ้ามือ','ผู้ให้ข้อมูล','รหัสนัด','ตลาด',...heading],...all.flatMap(({meta:m,quotes})=>quotes.map(q=>[sports[m.code][1],m.league,m.date,m.a,m.b,m.book,m.provider,m.id,q.prices.length===3?'1X2':'A/B',...cells(q)]))]:[]
}
async function mount(root,c,api){
 bind(root,api)
 return ({timeline,duel,tracked})[api.hub](root,c,api)
}
window.rbPulse={mount,actions,clear:()=>cache.clear()}
})()
