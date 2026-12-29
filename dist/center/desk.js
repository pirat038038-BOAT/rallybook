// Missing source times remain unknown. No outbound notification service.
;(()=>{
'use strict'
const el=id=>document.getElementById(id)
async function dayRows(meta,day,code,read){
 const fits=r=>r.date===day&&(!code||r.code===code)
 if(meta.timeline){
  const board=meta.timeline[day]||{}
  const files=[...new Set(code?board[code]||[]:Object.values(board).flat())]
  try{
   if(files.some(n=>!/^day-[\da-f]{16}$/.test(n)))throw Error('Timeline index')
   const pieces=await Promise.all(files.map(read))
   return pieces.flatMap(s=>s.rows.filter(fits))
  }catch{/* Release changed while previous index was in memory. */}
 }
 return (await read('schedule')).rows.filter(fits)
}
const storageKey='rallybook:following:1'
const read=()=>{try{
 const x=JSON.parse(localStorage.getItem(storageKey))
 if(x&&Array.isArray(x.items)&&Array.isArray(x.alerts))return x
}catch{}
 return {items:[],alerts:[],active:true}}
function write(x){
 try{localStorage.setItem(storageKey,JSON.stringify(x));return true}
 catch{el('notice').textContent='เบราว์เซอร์ไม่อนุญาตให้บันทึก หรือพื้นที่ไม่พอ';return false}
}
const ident=r=>r.code+'/'+r.id
const match=r=>Object.fromEntries('code id aKey bKey date a b start league country status score book prices phase at tickAt checkedAt'.split(' ').map(k=>[k,r[k]]))
const key=x=>(x.team?'t/':'m/')+ident(x)
function follow(x,e){
 const saved=read().items.some(y=>key(x)===key(y))
 return `<button type="button" class="rd-follow" data-follow="${e(JSON.stringify(x))}" aria-pressed="${saved}">${saved?'✓ ติดตามแล้ว':'＋ ติดตาม'}${x.team?' '+e(x.team):''}</button>`
}
const button=(r,e)=>r.id&&r.code?follow(match(r),e):''
const participant=(code,id,team,e)=>id&&team?follow({code,id,team},e):''
let repaint,checking=false,last=0
document.addEventListener('click',ev=>{
 const t=ev.composedPath().find(el=>el.matches?.('[data-follow],[data-rd-action]'))
 if(!t)return
 const saved=read()
 if(t.hasAttribute('data-follow')){
  const x=JSON.parse(t.dataset.follow),i=saved.items.findIndex(y=>key(y)===key(x))
  if(i<0)saved.items.unshift(x)
  else saved.items.splice(i,1)
  if(!write(saved))return
  for(const btn of [...document.querySelectorAll('[data-follow]'),...document.querySelector('rb-history-view')?.shadowRoot.querySelectorAll('[data-follow]')||[]]){
   if(key(JSON.parse(btn.dataset.follow))!==key(x))continue
   btn.setAttribute('aria-pressed',String(i<0))
   btn.textContent=(i<0?'✓ ติดตามแล้ว':'＋ ติดตาม')+(x.team?' '+x.team:'')
  }
 }else{
  if(t.dataset.rdAction==='clear')saved.alerts=[]
  if(t.dataset.rdAction==='mute')saved.active=!saved.active
  if(!write(saved))return
 }
 last=0
 if(document.body.dataset.hub==='watch')repaint?.()
})
function notify(api,count){
 let area=el('rd-toast')
 if(!area){
  area=document.createElement('div');area.id='rd-toast';area.setAttribute('role','status')
  el('results').before(area)
 }
 area.innerHTML=api.select({...api.reset,hub:'watch',sport:null},'รายการติดตามมีการเปลี่ยนแปลง '+count+' รายการ · เปิดดู')
}
async function monitor(api){
 const saved=read()
 if(!saved.items.length||!saved.active||checking||document.hidden||Date.now()-last<100000)return
 checking=true
 const {data,today,iso}=api
 try{
  const meta=await data('index')
  const days=[-1,0,1].map(i=>iso(Date.parse(today)+86400000*i))
  const keys=new Map(),pull=name=>{
   if(!keys.has(name))keys.set(name,data(name))
   return keys.get(name)
  }
  const rows=(await Promise.all(days.map(d=>dayRows(meta,d,'',pull)))).flat()
  const state=read()
  if(!state.active)return
  const matches=new Map(state.items.filter(x=>!x.team).map(x=>[ident(x),x]))
  const teams=new Set(state.items.filter(x=>x.team).map(ident))
  const next={},stamp=new Date().toISOString()
  let added=0
  for(const r of rows){
   const id=ident(r)
   if(!matches.has(id)&&!['a','b'].some(k=>teams.has(r.code+'/'+r[k+'Key'])))continue
   const prev=state.known?.[id]||matches.get(id),x=match(r),notes=[]
   next[id]=x
   if(prev&&prev.a===x.a&&prev.b===x.b){
    if(prev.start!==x.start&&x.start)notes.push('เวลาแข่งใหม่ '+api.stamp(x.start))
    if(prev.status!==x.status)notes.push(api.states[x.status])
    if(x.score&&prev.score!==x.score)notes.push('สกอร์ '+x.score)
    if(x.prices&&prev.prices&&x.book&&prev.book===x.book&&prev.prices.length===x.prices.length&&String(x.prices)!==String(prev.prices)){
     notes.push(x.book+' '+prev.prices.join(' / ')+' → '+x.prices.join(' / '))
    }
   }
   const left=Date.parse(x.start)-Date.now()
   if(x.status==='scheduled'&&left>0&&left<=900000){
    if(prev?.reminded!==x.start)notes.push('เริ่มใน '+Math.ceil(left/60000)+' นาที')
    x.reminded=x.start
   }
   if(notes.length){
    state.alerts.unshift({...x,stamp,note:notes.join(' · ')})
    added++
   }
  }
  state.known=next;state.alerts=state.alerts.slice(0,80);state.last=stamp
  if(write(state)){
   last=Date.now()
   if(document.body.dataset.hub==='watch')repaint?.()
   else if(added)notify(api,added)
  }
 }catch{
  if(document.body.dataset.hub==='watch')el('notice').textContent='ตรวจรายการติดตามไม่สำเร็จ แสดงข้อมูลเดิมในเครื่อง'
 }finally{checking=false}
}
function watch(root,c,api){
 const {escape:e,sports,select,reset,stamp,date,states}=api
 const x=read(),fits=r=>(!c||r.code===c)&&Object.hasOwn(sports,r.code)
 const notices=x.alerts.filter(fits),items=x.items.filter(fits)
 const teams=items.filter(r=>r.team),ids=new Set(items.filter(r=>!r.team).map(ident))
 const games=items.filter(r=>!r.team).map(r=>x.known?.[ident(r)]||r)
 for(const r of Object.values(x.known||{})){
  if(fits(r)&&!ids.has(ident(r))&&teams.some(t=>t.code===r.code&&[r.aKey,r.bKey].includes(t.id)))games.push(r)
 }
 const link=(r,label)=>select({...reset,hub:'timeline',sport:r.code,day:r.date,league:r.league,country:r.country,q:r.a},label)
 const list=(rows,render,empty)=>rows.map(r=>`<div class="rd-entry">${render(r)}</div>`).join('')||`<p>${empty}</p>`
 const savedIds=items.filter(r=>!r.team).map(r=>[r.code,r.a,r.b,r.date])
 el('rd-toast')?.remove()
 el('time').textContent='บันทึกเฉพาะเบราว์เซอร์นี้ · ตรวจครั้งล่าสุด '+(stamp(x.last)||'ยังไม่มีข้อมูล')
 root.innerHTML=`<section class="box rd-panel"><div class="rd-head"><h2>ติดตามและแจ้งเตือน</h2><button data-rd-action="mute">${x.active?'พักการแจ้งเตือน':'เปิดการแจ้งเตือน'}</button></div>
 <p>ตรวจทุก 2 นาทีขณะเปิดหน้ารายวันหรือหน้าติดตาม แจ้งก่อนแข่ง 15 นาที เมื่อสกอร์หรือราคาจากเจ้ามือเดิมเปลี่ยน ครอบคลุมชุดข้อมูลเมื่อวาน วันนี้ และพรุ่งนี้ เวลาที่แจ้งคือเวลาที่ตรวจพบ</p>
 <div class="rd-jump">${select({...reset,hub:'timeline'},'เลือกแมตช์รายวัน')}${select({...reset,hub:'duel'},'เพิ่มทีม / นักกีฬา')}${select({...reset,hub:'tracked',mode:'mine'},'ราคาที่บันทึกไว้')}</div></section>
 <section class="box rd-panel"><div class="rd-head"><h2>การเปลี่ยนแปลง · ${notices.length}</h2>${x.alerts.length?'<button data-rd-action="clear">ล้างแจ้งเตือนทุกกีฬา</button>':''}</div>
 ${list(notices,r=>`<div>${link(r,e(r.a+' – '+r.b))}<br>${e(r.note)}</div><small>${stamp(r.stamp)}</small>`,'ยังไม่มีการเปลี่ยนแปลงที่ตรวจพบ')}</section>
 <section class="box rd-panel"><h2>ทีมและนักกีฬา · ${teams.length}</h2>${list(teams,r=>select({...reset,hub:'duel',sport:r.code,a:r.team,aid:r.id},sports[r.code][1]+' · '+e(r.team))+follow(r,e),'เลือกติดตามที่หน้าวิเคราะห์ H2H')}</section>
 <section class="box rd-panel"><h2>การแข่งขัน · ${games.length}</h2>${list(games,r=>`<div>${link(r,e(r.a+' – '+r.b))}<br><small>${stamp(r.start)||date(r.date)} · ${e(r.league)} · ${states[r.status]||'—'} ${e(r.score)}</small></div>${button(r,e)}`,'กด ＋ ติดตามที่คู่แข่งขันเพื่อรวมรายการไว้ที่นี่')}</section>`
 return items.length?[['กีฬา','ทีม / ฝ่าย A','ฝ่าย B','วันที่'],...teams.map(t=>[t.code,t.team,'','']),...savedIds]:[]
}
async function overview(root,c,api){
 const {num,stamp,escape:e,select,reset,icon,sports,date}=api
 const report=await api.data('health',api.force?'?v='+Date.now():'')
 if(!root.isConnected)return []
 const rows=Object.entries(report.sports).filter(([code])=>!c||code===c)
 const total=k=>num(rows.reduce((n,[,s])=>n+(s[k]||0),0))
 const metrics=[['dayCount','นัดรายวัน'],['leagues','ลีก / รายการ'],['seasons','ฤดูกาลและปี']]
 el('metrics').innerHTML=metrics.map(([k,t])=>`<div><b>${total(k)}</b>${t}</div>`).join('')
 el('time').textContent='รายการวันที่ '+date(report.day)+' · จัดทำชุดข้อมูล '+stamp(report.built)+' น. ไทย'
 const card=([code,r])=>{
  const goto=(hub,text,opts={})=>select({...reset,sport:code,hub,...opts},text)
  const day=(text,opts={})=>goto('timeline',text,{day:report.day,...opts})
  const timed=goto('seasons','มีเวลาเปิด–ปิด '+num(r.timed),{range:'timed'})
  const rank=Object.values(r.world)
  const dated=r.checked===r.dayCount&&r.dayCount>0
  const latest=r.lastCheck&&stamp(r.lastCheck)
  const text=!r.dayCount?'ไม่พบคู่ในชุดรายวัน':!latest?'ไม่ระบุเวลาตรวจผล':(dated?'มีเวลาตรวจทุกคู่':'มีเวลาตรวจบางคู่')+' · ล่าสุด '+latest
  const line=(name,n,all)=>`<div class="rd-meter"><span>${name}</span><b>${num(n)} / ${num(all)}</b><progress max="${all||1}" value="${n}" aria-label="${name}"></progress></div>`
  const fields=[['นัดทั้งหมดในคลัง',r.total],['เชื่อมรหัสฤดูกาลวันนี้',r.linkedToday],['จบแล้ว',r.finished],['รอยืนยัน / เลื่อน',r.pending],['มีเฉพาะตาราง',r.tableOnly],['เฉพาะแชมป์และรองแชมป์',r.podium],['รวมรหัสแมตช์ซ้ำ',r.merged],['ตรวจผลได้ตามเวลาที่ระบุ',r.checked],['มีอันดับฝ่ายเดียว',r.one],['ขาดอันดับทั้งสองฝ่าย',r.none],['มีราคาในคลัง',r.priced],['มีราคาเปิด',r.history]]
  return `<section class="box rd-card">
   <div class="rd-head"><h2>${icon(code)}${goto('overview',sports[code][1])}</h2>${day(num(r.dayCount)+' นัด')}</div>
   <p class="rd-clock">${e(text)}</p>
   <div class="rd-nums">${goto('seasons','<strong>'+num(r.leagues)+'</strong>ลีกและถ้วย')}\n${goto('fixtures','<strong>'+num(r.next)+'</strong>ล่วงหน้า')}${goto('athletes','<strong>'+num(r.people)+'</strong>ระเบียนผู้เล่น')}</div>
   ${r.verifiedBoth!=null?line('ยืนยันอันดับครบสองฝ่าย',r.verifiedBoth,r.dayCount):''}
   ${line('มีอันดับสองฝ่าย รวม RB',r.both,r.dayCount)}
   ${r.rankKinds&&r.dayCount?`<div class="rd-jump">${[['verified','✓ ยืนยันแล้ว',r.rankVerified],['feed','ต้นทาง',r.rankSource],['calc','คำนวณจากตาราง / Elo',r.rankCalc],['rb','ประเมิน RB',r.rankRb],['ref','อ้างอิงลีกอื่น',r.rankRef],['missing','ยังไม่มี',r.rankGap]].filter(a=>a[2]).map(([ranking,label,n])=>day(label+' '+num(n),{ranking})).join('')}</div><small>นับแยกแต่ละฝ่าย · ยืนยันแล้วเป็นส่วนหนึ่งของต้นทาง</small>`:''}
   ${line('มีราคาล่วงหน้า',r.nextPrices,r.next)}
   <div class="rd-jump">${goto('seasons','รอเชื่อม '+num(r.empty),{range:'empty'})}${timed}${rank.length?goto('world','อันดับโลก '+rank.length+' กลุ่ม'):''}</div>
   <details><summary>ตรวจความครบถ้วนและแหล่งข้อมูล</summary>
   <dl>${fields.map(([name,n])=>`<dt>${name}</dt><dd>${num(n)}</dd>`).join('')}</dl>
   <p>แหล่งผลประจำวัน · จำนวนคู่ที่ระบุเวลาตรวจ / ทั้งหมด</p>
   ${r.sources.map(s=>`<div class="rd-entry"><b>${e(s.name)}</b><span>${s.dated} / ${s.total} · ${stamp(s.last)||'—'}</span></div>`).join('')||'—'}
   ${rank.length?'<p>อันดับโลก · วันประกาศล่าสุดในคลัง</p>':''}
   ${Object.entries(r.world).map(([group,s])=>`<div class="rd-entry">${goto('world',e(group),{group:group.slice(code.length+1)})}<span>${num(s.lists)} ฉบับ · ${date(s.end)}</span></div>`).join('')}
   </details></section>`
 }
 root.innerHTML=`<div class="rd-intro"><b>ตรวจข้อมูลรายกีฬา</b><p>ตัวเลขนี้นับจากข้อมูลในคลัง อันดับรวมตารางต้นทาง การคำนวณ และอันดับโลก เวลาตรวจล่าสุดของบางคู่ไม่ได้ยืนยันความสดของทุกนัด</p>
 <div class="rd-jump">${c?select({...reset,hub:'overview',sport:null},'ทุกกีฬา'):''}${select({...reset,hub:'timeline',day:report.day},'ดูรายวัน')}${select({...reset,hub:'watch'},'รายการติดตาม')}${select({...reset,hub:'seasons',range:'empty'},'ยังไม่เชื่อม '+total('empty')+' รายการ')}</div></div>
 <div class="rd-grid">${rows.map(card).join('')}</div>`
 const fields={leagues:'ลีก',seasons:'ฤดูกาล',empty:'รอเชื่อม',total:'แมตช์ในคลัง',dayCount:'นัดรายวัน',linkedToday:'เชื่อมฤดูกาล',both:'อันดับสองฝ่าย',one:'อันดับฝ่ายเดียว',none:'ไม่มีอันดับ',rankVerified:'ฝ่ายที่ยืนยันอันดับ',verifiedBoth:'นัดที่ยืนยันครบสองฝ่าย',rankSource:'ฝ่ายที่มีอันดับต้นทาง',rankCalc:'ฝ่ายที่คำนวณจากตารางหรือ FIDE',rankRb:'ฝ่ายที่ประเมินด้วย RB',rankRef:'ฝ่ายอ้างอิงลีกอื่น',rankGap:'ฝ่ายที่ยังไม่มีอันดับ',next:'ล่วงหน้า',nextPrices:'ล่วงหน้ามีราคา',priced:'มีราคา',timed:'มีเวลาเปิดปิด',checked:'ระบุเวลาตรวจ',lastCheck:'ตรวจล่าสุด UTC/ISO'}
 return [['กีฬา','วันที่ไทย',...Object.values(fields)],...rows.map(([code,r])=>[sports[code][1],report.day,...Object.keys(fields).map(k=>r[k])])]
}
function mount(root,c,api){
 repaint=null
 if(api.hub==='overview')return overview(root,c,api)
 repaint=()=>watch(root,c,api)
 return repaint()
}
window.rbDesk={mount,dayRows,monitor,button,participant}
})()
