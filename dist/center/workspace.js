// All primary sports, including previous deep links, use one score center.
;(()=>{
 'use strict'
 const embedded=window.parent!==window
 const updateDay=value=>{if(/^(?:19|20)\d\d-\d\d-\d\d$/.test(value||'')&&Number.isFinite(Date.parse(value)))selectBoardDay(value)}
 function paths(active){
  $('#sectionLink').href='#overview'
  $('#sectionTitle').textContent=active||'ศูนย์ข้อมูล'
  const top=$('#sectionPaths')
  top.innerHTML='<a href="#overview">ภาพรวม'+sports[sport]+'</a><a href="#archive">ผลย้อนหลังทุกลีก</a><a href="#quality">ตรวจสอบข้อมูล</a>'+`<a href="/sports-center.html?hub=timeline&amp;sport=${sport}">ไทม์ไลน์รายวัน</a><a href="/sports-center.html?hub=world&amp;sport=${sport}">อันดับโลก</a><a href="/sports-center.html?hub=athletes&amp;sport=${sport}">นักกีฬา</a><a href="/sports-center.html?hub=duel&amp;sport=${sport}">เทียบ H2H</a><a href="/sports-center.html?hub=tracked&amp;sport=${sport}">บันทึกราคา</a><a href="/sports-center.html?hub=seasons&amp;sport=${sport}">รายฤดูกาล</a><a href="/sports-center.html?hub=fixtures&amp;sport=${sport}">โปรแกรมทุกลีก</a><a href="/sports-center.html?hub=odds&amp;sport=${sport}">ราคา A/B</a>`
  if(sport==='FB'&&active==='ผลรายวัน'){
   const table=document.createElement('a')
   table.href=footballTableURL()
   table.textContent='ตาราง 25 คอลัมน์'
   table.title='ดูผลงานชนะ เสมอ แพ้ และอันดับของทั้งสองทีม'
   top.prepend(table)
  }
 }
 function changeDate(value){
  updateDay(value)
  history.replaceState(null,'',link()+location.hash)
  window.dispatchEvent(new HashChangeEvent('hashchange'))
 }
 function top(){
  if(embedded){
   document.body.classList.add('embedded')
   return
  }
  const nav=document.createElement('nav')
  nav.setAttribute('aria-label','เปลี่ยนกีฬา')
  nav.className='rb-code-switch'
  nav.innerHTML=Object.keys(sports).map(s=>`<a href="/sports-center.html?sport=${s}&amp;day=${day}" data-switch="${s}" ${s===sport?'aria-current="page"':''}>${ball(s)} ${sports[s]}</a>`).join('')
  nav.insertAdjacentHTML('beforeend','<a href="/sports-home.html#extra-sports">กีฬาเสริม →</a>')
  $('header').append(nav)
  const active=nav.querySelector('[aria-current]')
  if(active)nav.scrollLeft=active.offsetLeft-(nav.clientWidth-active.offsetWidth)/2
 }
 let serial=0
 async function openGame(id,d){
  const token=++serial,here=location.href,s=sport
  if(!/^(?:19|20)\d\d-\d\d-\d\d$/.test(d))return
  const original=document.activeElement
  try{
   const data=await rbArchive.daily(s,d)
   if(token!==serial||here!==location.href)return
   const mapped=(await rbArchive.catalog(s)).matchAliases?.[id]||id
   if(token!==serial||here!==location.href)return
   const game=locateGame(data,mapped),l=game&&data.leagues[game.code]
   if(!game||!l)throw Error('unavailable')
   showGame(game,l)
   modal.addEventListener('close',()=>{if(original?.isConnected)original.focus({preventScroll:true})},{once:true})
  }catch{
   $('#toast').textContent='ไม่พบข้อมูลคู่นี้ในวันที่เลือก'
   setTimeout(()=>{$('#toast').textContent=''},3000)
  }
 }
 function navigate(to){
  const target=new URL(to,location.href)
  if(target.origin!==location.origin||target.pathname!==location.pathname||target.searchParams.has('hub'))return false
  const s=target.searchParams.get('sport')
  if(s&&s!==sport)return false
  const game=target.searchParams.get('game')
  if(game){if(target.searchParams.has('side'))return false;openGame(game,target.searchParams.get('day')||day);return true}
  if(target.hash===location.hash&&target.search===location.search)return true
  const d=target.searchParams.get('day')
  if(d&&d!==day)updateDay(d)
  location.hash=target.hash||'#day'
  return true
 }
 document.addEventListener('click',e=>{
  const a=e.target.closest('a[href]')
  if(!a||e.defaultPrevented||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button!==0||a.hasAttribute('download')||a.target==='_blank')return
  const u=new URL(a.href,location.href)
  if(u.origin!==location.origin)return
  if(a.hasAttribute('data-switch')){
   u.searchParams.set('day',day);a.href=u.href
   if(u.searchParams.get('sport')!==sport)return
  }
  if(embedded&&u.pathname==='/sports-home.html'){
   e.preventDefault()
   window.parent.postMessage({type:'rb-center-close'},location.origin)
   return
  }
  if(navigate(u.href))e.preventDefault()
 })
 top()
 window.rbWorkspace={paths,changeDate,navigate}
})()
