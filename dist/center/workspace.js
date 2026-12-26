// Keep every sports topic in the same workspace, including older specialist pages.
;(()=>{
 'use strict'
 const names={FB:'football',BB:'basketball',VB:'volleyball'}
 const embedded=window.parent!==window
 const tools={
  FB:[['leagues','ทะเบียนลีก','football-leagues.html'],['tables','อันดับรายลีก','football-standings.html']],
  BB:[['base','ศูนย์บาสเกตบอล','basketball-center.html']],
  VB:[['leagues','ศูนย์ลีกวอลเลย์บอล','volleyball-league-center.html']]
 }
 const routes=()=>[['all','รายวันทุกลีก',fullSchedule()],...tools[sport],['base','ศูนย์กีฬา','sport-center.html?sport='+names[sport]]]
 const memory=new Map()
 const root=$('#explore')
 const updateDay=value=>{if(/^20\d\d-\d\d-\d\d$/.test(value||'')&&Number.isFinite(Date.parse(value)))day=value}
 function paths(active){
  $('#sectionLink').href='#overview'
  $('#sectionTitle').textContent=active||'ศูนย์ข้อมูล'
  const top=$('#sectionPaths')
  const before=top.querySelector('[data-special=all]')?.textContent
  top.innerHTML='<a href="#overview">ภาพรวม'+sports[sport]+'</a><a href="#quality">ตรวจสอบข้อมูล</a>'+
   '<a data-special="all" href="#tool/all">ข้อมูลรายวันจากต้นทาง</a>'
  if(before?.includes('นัด'))top.querySelector('[data-special=all]').textContent=before
 }
 function drawTool(key){
  const choice=routes().find(([id])=>key===id)||routes()[0]
  const [id,title,path]=choice
  const u=new URL(path,location.origin)
  u.searchParams.set('date',day)
  $('h1').textContent=title+' · '+sports[sport]
  $('#sub').textContent=fmt(day,{year:'numeric',month:'long',day:'numeric'})
  document.title=$('h1').textContent+' | Rallybook'
  paths(title)
  root.innerHTML='<div class="rb-inline"><div class="rb-bar"><b>กำลังโหลด…</b><button type="button">กลับหัวข้อก่อนหน้า</button></div></div>'
  const box=root.firstChild,f=document.createElement('iframe')
  box.querySelector('button').onclick=()=>{location.hash=memory.get('return')||'#overview'}
  f.title=title+' '+sports[sport]
  f.src=u.href
  f.addEventListener('load',()=>{
   if(!f.isConnected)return
   box.querySelector('b').textContent=title+' · '+sports[sport]
   try{
    const doc=f.contentDocument
    if(!doc)return
    const style=doc.createElement('style')
    style.textContent='#rb-global-nav,#rb-sidebar,body>header{display:none!important}body{display:block!important;padding:0!important;margin:0!important}body>main{width:100%!important;max-width:100%!important;margin:0!important;padding:12px!important}body.rb-has-sidebar>main{margin-left:0!important}'
    doc.head.append(style)
    doc.addEventListener('click',e=>{
     const a=e.target.closest('a[href]')
     if(!a||e.ctrlKey||e.metaKey||e.shiftKey)return
     const u=new URL(a.href)
     if(u.origin!==location.origin)return
     if(u.pathname==='/sports-center.html'||u.pathname==='/sports-home.html'){
      e.preventDefault()
      location.hash=u.pathname==='/sports-home.html'?'#overview':u.hash||'#day'
     }
    },true)
    doc.getElementById('sports-date')?.addEventListener('change',e=>{
     updateDay(e.target.value);history.replaceState(null,'',link()+location.hash)
     $('#sub').textContent=fmt(day,{year:'numeric',month:'long',day:'numeric'})
    })
   }catch{}
  })
  box.append(f)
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
  nav.innerHTML=Object.keys(sports).map(s=>`<a href="/sports-center.html?sport=${s}&amp;day=${day}#overview" data-switch="${s}" ${s===sport?'aria-current="page"':''}>${sports[s]}</a>`).join('')
  $('#share').before(nav)
 }
 let serial=0
 async function openGame(id,d){
  const token=++serial,here=location.href,s=sport
  if(!/^20\d\d-\d\d-\d\d$/.test(d))return
  const original=document.activeElement
  try{
   const data=await rbArchive.daily(s,d)
   if(token!==serial||here!==location.href)return
   const mapped=(await rbArchive.catalog(s)).matchAliases?.[id]||id
   if(token!==serial||here!==location.href)return
   const game=data.rows.find(x=>x.id===mapped),l=game&&data.leagues[game.code]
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
  if(target.origin!==location.origin||target.pathname!==location.pathname)return false
  const s=target.searchParams.get('sport')
  if(s&&s!==sport)return false
  const game=target.searchParams.get('game')
  if(game){openGame(game,target.searchParams.get('day'));return true}
  if(target.hash.startsWith('#tool/')&&!location.hash.startsWith('#tool/'))memory.set('return',location.hash||'#day')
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
 window.rbWorkspace={paths,drawTool,changeDate,navigate}
})()
