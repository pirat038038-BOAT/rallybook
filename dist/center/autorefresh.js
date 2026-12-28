// Poll small read-only status documents. Redraw only when a revision changes.
// The host owns cache invalidation and rendering, including any route cancellation.
;(()=>{
 'use strict'
 const scripts={FB:['ฟุตบอล','football'],BB:['บาสเกตบอล','basketball'],VB:['วอลเลย์บอล','volleyball'],BV:['วอลเลย์บอลชายหาด','beachvolleyball'],BS:['เบสบอล','baseball'],IH:['ฮอกกี้น้ำแข็ง','hockey'],AF:['อเมริกันฟุตบอล','americanfootball'],TT:['เทเบิลเทนนิส','tabletennis']}
 const labels={updated:'พบข้อมูลใหม่',no_changes:'ไม่พบการเปลี่ยนแปลง',no_eligible_events:'ไม่มีนัดเข้าเกณฑ์',archive_unavailable:'คลังไม่พร้อม',feed_unavailable:'รับข้อมูลไม่ได้',partial:'ได้ข้อมูลบางส่วน',failed:'ตรวจไม่สำเร็จ'}
 const h=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 const number=v=>Number.isFinite(v)?v.toLocaleString('en'):'—'
 const stamp=v=>{
  const t=typeof v==='number'?v:typeof v==='string'?Date.parse(v):0
  return t>0&&t<8640000000000000?t:0
 }
 const format=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'Asia/Bangkok'})
 const when=t=>stamp(t)?format.format(stamp(t))+' น.':'ยังไม่มีเวลา'
 function age(t,now){
  if(!stamp(t))return 'ยังไม่มีเวลา'
  const minutes=Math.floor((now-stamp(t))/60000)
  if(minutes<0)return when(t)
  if(minutes<1)return 'เมื่อสักครู่'
  if(minutes<60)return minutes+' นาทีที่แล้ว'
  return minutes<1440?Math.floor(minutes/60)+' ชม. ที่แล้ว':Math.floor(minutes/1440)+' วันที่แล้ว'
 }
 const query=s=>document.querySelector(s)
 const all=s=>Array.from(document.querySelectorAll(s))
 const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))

 // Never replay navigation, save, export or match actions. A route's own
 // controls (competition, season and teams) already live in its URL.
 const controls=[
  '#q','#find','#nation','#gender','#kind','#has','#region','#continent','#venue','#last','#pool',
  '.directory select','[data-ct-year]','.rl-filters [name]','.ri-page [data-ri]','.rm-center [data-rm-field]',
  '.rah [data-k]','#teamTrends [data-rt-market]','#teamTrends [data-rt-book]','#teamTrends [data-rt-mode]'
 ].join(',')
 const views='#explore'
 const scope=s=>views+' '+s
 const css=s=>window.CSS?.escape?window.CSS.escape(s):String(s).replace(/[^\w-]/g,c=>'\\'+c.codePointAt(0).toString(16)+' ')
 const attr=e=>Array.from(e.attributes).find(a=>a.name.startsWith('data-')&&a.name!=='data-file')
 function selector(el){
  if(el.id)return '#'+css(el.id)
  const field=attr(el)
  if(field)return scope(el.localName+'['+field.name+'="'+css(field.value)+'"]')
  if(el.name)return scope(el.localName+'[name="'+css(el.name)+'"]')
  if(el.localName==='a')return scope('a[href="'+css(el.getAttribute('href')||'')+'"]')
  return scope(el.localName+(el.classList.length?'.'+css(el.classList[0]):''))
 }
 function key(el){
  const sel=selector(el)
  return {sel,i:el.id?0:all(sel).indexOf(el)}
 }
 const find=k=>k&&all(k.sel)[k.i]
 const expandable='#board details,#explore details'
 const paging=[['#more','#result .game,#found .entry,#found .ct-place,#found .rb-index>article'],['[data-rl-next]','.rl-games tbody tr'],['[data-ri="more"]','.ri-page tbody tr'],['[data-rm-do="more"]','.rm-page .rm-results .rm-card']]
 function remember(){
  const focus=document.activeElement
  const active=focus?.closest('#explore,#daily')?key(focus):null
  const range=active&&focus.selectionStart!=null?[focus.selectionStart,focus.selectionEnd]:null
  const fields=all(controls).filter(e=>e.matches('input,select,textarea')).map(e=>({key:key(e),value:e.value}))
  const panels=all(expandable).map(d=>[key(d),d.open])
  const scroll=all('#views,#board div,#explore div,#explore section,#explore nav,#explore article').filter(e=>e.scrollLeft||e.scrollTop).map(e=>[key(e),e.scrollLeft,e.scrollTop])
  const opened=all('button[data-rs-more][aria-expanded="true"]').map(key)
  const counts=paging.map(([button,rows])=>[button,rows,all(rows).length]).filter(r=>r[2]>0)
  const href=location.href,left=window.scrollX,top=window.scrollY
  return async(isCurrent)=>{
   const safe=()=>location.href===href&&isCurrent()&&!query('dialog[open]')
   if(!safe())return
   // The market selector depends on the season detail archive loaded
   // asynchronously by the trend chart. All other fields are synchronous.
   let deferred=[]
   function apply({key:k,value}){
    const el=find(k)
    if(!el)return false
    if(el.value===value)return true
    if(el.tagName==='SELECT'&& !Array.from(el.options).some(o=>o.value===value))return true
    el.value=value
    const input=el.tagName==='INPUT'&&(el.type==='search'||el.type==='range'||el.closest('.rah')||el.id==='find')
    el.dispatchEvent(new Event(input?'input':'change',{bubbles:true}))
    return true
   }
   for(const field of fields){
    if(!safe())return
    if(!apply(field)&&field.key.sel.includes('data-rt-'))deferred.push(field)
   }
   for(const k of opened){
    const el=find(k)
    if(safe()&&el?.getAttribute('aria-expanded')==='false')el.click()
   }
   for(const [button,rows,count] of counts){
    let size=all(rows).length
    while(size<count&&safe()&&query(button)){
     query(button).click()
     const next=all(rows).length
     if(next<=size)break
     size=next
    }
   }
   for(const [k,open] of panels){
    const panel=find(k)
    if(panel&&panel.open!==open)panel.open=open
   }
   function position(){
    if(!safe())return
    for(const [k,x,y] of scroll){
     const el=find(k)
     if(el){el.scrollLeft=x;el.scrollTop=y}
    }
    if(active&&(!document.activeElement||document.activeElement===document.body||document.activeElement===focus)){
     const el=find(active)
     el?.focus({preventScroll:true})
     if(range)el?.setSelectionRange?.(...range)
    }
    window.scrollTo({left,top,behavior:'instant'})
   }
   position()
   for(let i=0;deferred.length&&i<16&&safe();i++){
    await sleep(100)
    if(!safe())return
    deferred=deferred.filter(f=>!apply(f))
   }
   if(safe())requestAnimationFrame(position)
  }
 }
 function inventory(catalog){
  if(!catalog?.leagues)return ''
  const coverage=catalog.coverage||{}
  const seasons=Object.values(catalog.leagues).flatMap(l=>Object.values(l.seasons||{}))
  const count=k=>seasons.some(row=>Number.isFinite(row[k]))?seasons.reduce((a,row)=>a+(Number.isFinite(row[k])?row[k]:0),0):null
  const metrics=[
   ['รายการ',coverage.leagues??Object.keys(catalog.leagues).length,''],
   ['ฤดูกาล',coverage.seasons??seasons.length,''],['นัดทั้งหมด',coverage.matches??count('total'),''],
   ['จบแล้ว',coverage.finished??count('played'),'played'],['อันดับทั้งคู่',count('ranked'),'ranked'],
   ['รายชื่อผู้เล่น',count('rosters'),'rosters'],['สถิติ',count('stats'),'stats'],['เหตุการณ์',count('timelines'),'timelines'],
   ['อัตราต่อรอง',count('priced'),'priced'],['ราคามีเวลา',coverage.timedMatches??count('timed'),'timed']
  ]
  return `<h4>ข้อมูลแต่ละหัวข้อ · คลัง ณ ${when(catalog.asOf)}</h4>
   <div class="ra-counts">${metrics.map(([label,n,k])=>`<a href="#database${k?'?has='+k:''}">${label}<b>${number(n)}</b></a>`).join('')}</div>
   <p>จำนวนเป็นนัด ยกเว้นรายการและฤดูกาล นัดเดียวมีหลายหัวข้อได้ · — หมายถึงไม่มียอดยืนยัน เวลาอ้างอิงเป็นรอบจัดทำคลัง แต่ละนัดอาจมีข้อมูลไม่ครบหรืออัปเดตต่างเวลากัน</p>`
 }
 async function request(path,signal){
  const response=await fetch(path,{cache:'no-store',credentials:'same-origin',signal})
  if(!response.ok)throw Error(String(response.status))
  return response.json()
 }
 let running
 function start({sport,refresh,catalog,onStatus}){
  if(!Object.hasOwn(scripts,sport)||typeof refresh!=='function')return
  running?.stop()
  const [name,id]=scripts[sport],path='/api/center-status/'+sport,release='/api/updates/status'
  const root=document.createElement('section')
  root.id='rbAuto'
  root.setAttribute('aria-label','สถานะข้อมูล'+name)
  root.innerHTML=`<div class="ra-head">
   <button type="button" class="ra-toggle" aria-controls="ra-body" aria-expanded="false"><span>สถานะข้อมูล</span><small role="status">กำลังตรวจสอบ…</small></button>
   <button type="button" class="ra-check">ตรวจอีกครั้ง</button></div>
   <div id="ra-body" hidden><div class="ra-facts"></div><div class="ra-topics"></div>
    <div class="ra-links"><span>ตรวจอัตโนมัติทุก 1 นาทีเมื่อเปิดหน้านี้ · เวลาไทย</span>
    <a href="${path}" target="_blank" rel="noopener">สถานะ${name} JSON</a><a href="${release}" target="_blank" rel="noopener">สถานะชุดข้อมูล JSON</a></div></div>`
  if(query('#views'))query('#views').after(root)
  else (query('main')||document.body).prepend(root)
  const el=s=>root.querySelector(s)
  const toggle=el('.ra-toggle'),button=el('.ra-check'),body=el('#ra-body')
  let stopped=false,pending=null,timer,controller,anchor=0,clockOffset=0
  let status=null,build=null,checked=0,offline=[],failure=false,waiting=false,checking=false
  let activeCatalog=null,topicTicket=0,topicReady=false
  let commit=null,revision=null,hasPolled=false,lastInput=0,interactions=0
  function render(){
   if(stopped)return
   const now=Date.now()+clockOffset
   const live=['FB','BB','VB'].includes(sport)
   const today=new Date(now+25200000).toISOString().slice(0,10)
   const health=status?.health
   const current=status?.today===today?health?.current:null
   const last=live?current?.lastSuccess:status?.lastSuccess
   const stale=stamp(last)>0&&now-stamp(last)>(live?15:60)*60000
   const fresh=build?.sportFreshness?.[id]
   const attempts=(Array.isArray(status?.checks)?status.checks:[]).filter(x=>x?.day).slice().sort((a,b)=>stamp(b.attempted)-stamp(a.attempted))
   const recent=current?.status
   const incomplete=live&&['failed','interrupted'].includes(recent)
   let text=last?(live?'ฟีดวันนี้ผ่านการตรวจ ':'ชุดรายชั่วโมงอัปเดต ')+age(last,now):live?'ยังไม่ยืนยันฟีดวันนี้':'ยังไม่มีเวลารับข้อมูล'
   if(live&&recent==='pending')text='รอผลตรวจฟีดวันนี้'
   if(live&&recent==='no_eligible_events')text='วันนี้ไม่มีนัดเข้าเกณฑ์ตรวจสด'
   if(incomplete)text='ยังไม่ยืนยันฟีดวันนี้'+(current?.misses?' · '+number(current.misses)+' รอบติดต่อกัน':'')
   else if(stale)text=(live?'ฟีดวันนี้เก่า · ':'ชุดข้อมูลเก่า · ')+age(last,now)
   if(checking)text='กำลังตรวจสอบ…'
   else if(failure)text='โหลดข้อมูลใหม่ไม่สำเร็จ'
   else if(offline.length)text=offline.length>1?'ตรวจสถานะไม่ได้':'ตรวจสถานะได้บางส่วน'
   else if(waiting)text='มีข้อมูลใหม่ รออัปเดตหน้านี้'
   root.classList.toggle('ra-warn',!!(failure||offline.length||incomplete||stale||live&&!last&&recent!=='no_eligible_events'))
   el('.ra-toggle small').textContent=text
   button.setAttribute('aria-disabled',String(checking))
   if(body.hidden)return
   const times=[['เบราว์เซอร์ตรวจสถานะ',checked],[live?'ตรวจฟีดวันนี้':'ระบบตรวจแหล่งข้อมูล',live?current?.lastAttempt:status?.lastAttempt],
    [live?'ฟีดวันนี้ผ่านการตรวจ':'รับข้อมูลสำเร็จ',last],[live?'ฟีดวันนี้เปลี่ยนแปลง':'พบการเปลี่ยนแปลง',live?current?.lastChange:status?.lastChange],['จัดทำชุดเผยแพร่',build?.buildCreatedAt],['ตรวจแหล่งข้อมูลรายวัน',fresh?.checkedAt]]
   const alerts=[]
   if(offline.length)alerts.push('เชื่อมต่อไม่ได้ · '+offline.join(' และ ')+' · แสดงข้อมูลล่าสุดที่มี')
   if(failure)alerts.push('อัปเดตหน้าปัจจุบันไม่สำเร็จ โปรดลองตรวจอีกครั้ง')
   if(stale)alerts.push(live?'ฟีดวันนี้ไม่ได้รับการยืนยันเกิน 15 นาที':'รับข้อมูลสำเร็จครั้งสุดท้ายนานกว่า 1 ชั่วโมง')
   if(incomplete)alerts.push('การตรวจฟีดวันนี้ไม่สำเร็จ · ยังแสดงผลล่าสุดที่ตรวจสอบได้')
   const lanes=live&&health?[['current','สกอร์วันนี้'],['calendar','ย้อนหลังใกล้วันนี้ / ล่วงหน้า'],['archive','คลังย้อนหลัง'],['details','รายละเอียดทุกวัน']].map(([key,label])=>{
    const lane=key==='current'?current:health[key]
    if(!lane?.lastAttempt)return ''
    return `<div><b>${label} · ผ่าน ${number(lane.validated)} / ${number(lane.requests)}</b><span>ลองตรวจ ${when(lane.lastAttempt)} · ไม่ผ่านติดกัน ${number(lane.misses)} รอบ</span><span>สำเร็จ ${when(lane.lastSuccess)} · เปลี่ยน ${when(lane.lastChange)}</span></div>`
   }).join(''):''
   if(fresh?.stale)alerts.push('การตรวจแหล่งข้อมูลรายวันยังไม่ยืนยันข้อมูลล่าสุด')
   const sources=fresh?.datedSources
   const topicReports=[['fixtures','โปรแกรม'],['clubs','ข้อมูลทีม'],['events','เหตุการณ์'],['scores','สกอร์'],['prices','ราคา'],['details','รายละเอียด'],['players','รายชื่อผู้เล่น'],['stats','สถิติ'],['venues','สนามหรือกรรมการ']].map(([k,label])=>{
    const found=attempts.filter(r=>!r.check?.failed&&r.check?.[k]>0&&stamp(r.check.at)).sort((a,b)=>stamp(b.check.at)-stamp(a.check.at))[0]
    return found?`<div><dt>${label} · ${number(found.check[k])} นัด</dt><dd>${when(found.check.at)} · วันแข่ง ${h(found.day)}</dd></div>`:''
   }).join('')
   el('.ra-facts').innerHTML=`<h4>${name} · รอบตรวจสอบ</h4>
    ${alerts.map(a=>'<p class="ra-alert">'+h(a)+'</p>').join('')}
    <dl>${times.map(([label,t])=>`<div><dt>${label}</dt><dd>${when(t)}${stamp(t)?' · '+age(t,now):''}</dd></div>`).join('')}</dl>
    ${lanes?`<h4>แยกตามประเภทข้อมูล</h4><div class="ra-history">${lanes}</div><p>การรับรายละเอียดหรือผลย้อนหลังไม่ยืนยันสกอร์วันนี้ ตัวเลขผ่านแสดงจำนวนคำตอบที่ตรวจสอบได้ในรอบล่าสุด</p>`:''}
    ${sources?`<p>แหล่งข้อมูลในชุดรายวัน · สำเร็จ ${number(sources.ok)} · บางส่วน ${number(sources.partial)} · ไม่สำเร็จ ${number(sources.failed)}</p>`:''}
    ${['FB','BB','VB'].includes(sport)?`    <p>ระบบสลับตรวจ 3 กีฬา โดยแต่ละกีฬาตรวจวันนี้ประมาณทุก 6 นาที ย้อนหลัง 3 วันและล่วงหน้า 7 วันตามรอบชั่วโมง และทยอยเติมประวัติเก่าเฉพาะนัดที่ยืนยันรหัสได้ ผล ราคา และรายละเอียดขึ้นกับแหล่งข้อมูล</p>`:'<p>ระบบตรวจแหล่งข้อมูลตามรอบรายชั่วโมง เวลาเผยแพร่ขึ้นกับผู้ให้ข้อมูล รายการที่ยังไม่ยืนยันอาจไม่ครบทุกลีก</p>'}
    ${topicReports?`<h4>รอบล่าสุดที่พบข้อมูลแต่ละหัวข้อ</h4><dl>${topicReports}</dl><p>นับเฉพาะรอบและวันแข่งที่ระบุ จากประวัติการตรวจที่ระบบส่งมา</p>`:''}
    ${attempts.length?`<h4>รอบตรวจแยกตามวันแข่ง</h4><div class="ra-history">${attempts.map(r=>{
     const c=r.check||{}
     const task=({current:'วันนี้',calendar:'ตามปฏิทิน',archive:'คลังย้อนหลัง',visitor:'เมื่อเปิดดู'})[c.task]||''
     const state=c.failed?'ตรวจไม่สำเร็จ':Object.hasOwn(labels,c.status)?labels[c.status]:'ยังไม่มีผลตรวจ'
     const outstanding=stamp(r.attempted)>stamp(c.at)?' · รอผลรอบ '+when(r.attempted):''
     return `<div><b>${h(r.day)} · ${task}</b><span>${state} · ${when(c.at)}${outstanding}</span><span>ผ่าน ${number(c.validated)} / ขอ ${number(c.requests)} · อัปเดต ${number(c.updated)} นัด · รายละเอียด ${number(c.details)}</span></div>`
    }).join('')}</div>`:''}`
  }
  async function topics(){
   const tick=++topicTicket
   const target=el('.ra-topics')
   if(!topicReady)target.textContent='กำลังตรวจข้อมูลแต่ละหัวข้อ…'
   try{
    const info=(await catalog?.())||await window.rbArchive?.catalog?.(sport)
    if(stopped||tick!==topicTicket)return
    if(!info?.leagues)throw Error()
    if(activeCatalog!==info||!topicReady)target.innerHTML=inventory(info)
    activeCatalog=info;topicReady=true
   }catch{
    if(!stopped&&tick===topicTicket){topicReady=false;target.textContent='ยังโหลดจำนวนข้อมูลแต่ละหัวข้อไม่ได้'}
   }
  }
  function schedule(ms){
   clearTimeout(timer)
   if(stopped||document.hidden)return
   timer=setTimeout(()=>{
    if(waiting&&defer()){schedule(3000);return}
    check(false)
   },ms)
  }
  function defer(){
   const doc=query('#explore iframe')?.contentDocument
   return document.hidden||!!query('dialog[open]')||Date.now()-lastInput<2000||
    !!doc?.querySelector('dialog[open],input:focus,textarea:focus,select:focus,tbody input[type=checkbox]:checked')
  }
  async function poll(manual){
   checking=true
   render()
   controller=new AbortController()
   const cutoff=setTimeout(()=>controller.abort(),9000)
   const [current,publication]=await Promise.allSettled([request(path,controller.signal),request(release,controller.signal)])
   clearTimeout(cutoff)
   if(stopped)return
   const next=current.value,releaseInfo=publication.value
   offline=[]
   if(next?.sport===sport&&Number.isFinite(next.revision)&&next.revision>=0){
    status=next
    if(stamp(next.now))clockOffset=stamp(next.now)-Date.now()
   }else offline.push('สถานะ'+name)
   if(typeof releaseInfo?.commit==='string'&&releaseInfo.commit)build=releaseInfo
   else offline.push('ชุดเผยแพร่')
   if(offline.length<2)checked=Date.now()+clockOffset
   const key=build?[build.commit,build.buildCreatedAt||build.runId||''].join('/'):null
   const buildRecovered=hasPolled&&commit===null&&key!==null
   const recovered=hasPolled&&revision===null&&!!status
   hasPolled=true
   if(commit===null)commit=key
   if(revision===null&&status)revision=status.revision
   const buildChanged=buildRecovered||key!==commit
   const changed=recovered||buildChanged||!!status&&revision!==status.revision
   if(manual||changed||failure||waiting){
    if(document.hidden||query('dialog[open]')||!manual&&defer()){
     waiting=true
     return
    }
    const input=interactions,restore=remember()
    waiting=false
    try{
     const ok=await refresh({manual,buildChanged,revision:status?.revision,status,build})
     if(stopped)return
     if(ok===false)throw Error('Refresh failed')
     commit=key;revision=status?.revision??null
     failure=false
     if(buildChanged)topicReady=false
    }catch{failure=true}
    await restore(()=>!stopped&&interactions===input)
   }
   if(!body.hidden)topics()
   if(typeof onStatus==='function')onStatus({status,build,checked,offline:[...offline],failure})
  }
  function check(manual=true){
   if(stopped||document.hidden&&!manual)return Promise.resolve()
   if(pending)return pending
   clearTimeout(timer)
   anchor=Date.now()
   pending=poll(manual).catch(()=>{failure=true}).finally(()=>{
    checking=false
    pending=null
    render()
    if(!waiting||!query('dialog[open]'))schedule(waiting?3000:60000)
   })
   return pending
  }
  const observers=new AbortController()
  function listen(target,type,handler,capture=false){
   target.addEventListener(type,handler,{capture,passive:true,signal:observers.signal})
  }
  const interact=e=>{
   if(!e.isTrusted||root.contains(e.target))return
   interactions++
   lastInput=Date.now()
  }
  for(const type of ['pointerdown','keydown','input','wheel','touchmove'])listen(document,type,interact,true)
  listen(document,'visibilitychange',()=>{
   if(document.hidden)clearTimeout(timer)
   else if(waiting||Date.now()-anchor>15000)check(false)
   else schedule(Math.max(500,60000-(Date.now()-anchor)))
  })
  listen(window,'online',()=>check(false))
  listen(window,'pageshow',e=>{if(e.persisted)check(false)})
  listen(document,'close',()=>{if(waiting)schedule(300)},true)
  toggle.onclick=()=>{
   body.hidden=!body.hidden
   toggle.setAttribute('aria-expanded',String(!body.hidden))
   if(!body.hidden){render();topics()}
  }
  button.onclick=()=>check(true)
  function stop(){
   stopped=true;clearTimeout(timer)
   controller?.abort()
   observers.abort()
   root.remove()
  }
  running={stop,check}
  check(false)
  return running
 }
 window.rbAuto={start,check:()=>running?.check(true),stop:()=>running?.stop()}
})()
