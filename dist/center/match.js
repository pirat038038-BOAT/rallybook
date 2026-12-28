// One persistent dialog. The source list and its scroll position remain mounted.
;(()=>{
 'use strict'
 const matches=(r,t)=>r.home===t||r.away===t
 const shortDay=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
 const dates=(a,b)=>Math.round((Date.parse(a)-Date.parse(b))/86400000)
 const rest=(a,b)=>Math.max(0,dates(a,b)-1)
 const side=(r,t)=>r.home===t?0:1
 const index=(r,i)=>r.rank?.[i]?'#'+Number(r.rank[i])+(r.rankSource?.[i]?' ✓':''):'—'
 const body=()=>modal.querySelector('.mc-body')
 const docLink=(m,type,team)=>'#'+[type,m.code,m.season,...(team?[team]:[])].map(encodeURIComponent).join('/')
 const message=txt=>'<p class="mc-note">'+esc(txt)+'</p>'
 const option=(id,text)=>`<button type="button" data-mc="${id}" id="mc-${id}" role="tab" aria-selected="false" aria-controls="advancedMatch">${text}</button>`
 let active
 function scoreline(m){
  let ps=m.periods||[]
  if(sport==='FB'&&m.ht&&m.ft&&m.ht.every((v,i)=>v<=m.ft[i]))ps=[m.ht,m.ft.map((n,i)=>n-m.ht[i])]
  else if(sport==='FB'&&m.ht&&!ps.length)ps=[m.ht]
  const label=i=>sport==='FB'?['ครึ่งแรก','ครึ่งหลัง'][i]||'ต่อเวลา':window.rbPeriod(sport,i)
  const pairs=ps.map((p,i)=>[label(i),p])
  if(sport==='FB'&&m.et)pairs.push(['รวมต่อเวลา',m.et])
  if(sport==='FB'&&m.pen)pairs.push(['จุดโทษ',m.pen])
  return pairs.length?`<div class="mc-periods">${pairs.map(([title,p])=>`<div><small>${title}</small><strong>${esc(digits(p))}</strong></div>`).join('')}</div>`:''
 }
 function heading(ctx){
  const {m,l}=ctx
  const team=i=>`<button class="mc-side" data-mc-team="${i}">${center.badge(i?m.away:m.home,m.code)}<b>${esc(i?m.away:m.home)}</b><small>${m.unverifiedSides?i?'ทีม B':'ทีม A':m.neutral?'สนามกลาง':i?'เยือน':'เหย้า'}${m.rank?.[i]?' · '+index(m,i):''}</small></button>`
  const score=esc(digits(m.ft||m.live))
  const status=labels[classify(m)]
  const bar=modal.querySelector('.mc-score')
  bar.innerHTML=team(0)+`<div class="mc-outcome"><span class="mc-label">${status}${m.live&&m.clock?' · '+esc(m.clock):''}</span><strong>${!m.ft&&!m.live?time(m.utc):score}</strong>
   <small>${m.ft||m.live?(sport==='FB'?'ในเวลา 90 นาที':({BB:'รวมต่อเวลา',AF:'รวมต่อเวลา',BS:'รันรวม',IH:'ประตูรวม',TT:'เกมที่ชนะ'})[sport]||'ผลรวมเซต'):'เวลาไทย'}</small></div>`+team(1)
  modal.setAttribute('aria-label',l.name+' · '+m.home+' พบ '+m.away)
 }
 function rankInfo(m){
  if(!m.rank?.some(Boolean))return ''
  return `<section class="mc-card"><h3>อันดับก่อนแข่งขัน</h3>${[0,1].map(i=>{
   const proof=m.rankSource?.[i]
   const label=proof?[proof.provider,proof.scope,proof.checkedAt&&shortDay(proof.checkedAt),proof.checkedAt&&time(proof.checkedAt)+' น.'].filter(Boolean).join(' · '):m.rank[i]?'คำนวณจากผลที่มี':'ยังไม่มีข้อมูล'
   return `<div class="mc-rank"><span>${esc(i?m.away:m.home)}<small>${esc(label)}</small></span><b>${index(m,i)}</b></div>`
  }).join('')}</section>`
 }
 function rec(card){
  if(!card.length)return '—'
  const nums=[0,0,0]
  for(const x of card)nums[x===0?1:x>0?0:2]++
  return nums.map(n=>n+' ('+(n*100/card.length).toFixed(1).replace(/\.0$/,'')+'%)').join(' / ')
 }
 function restPanel(m,history,n=5){
  return `<section class="mc-card"><h3>ก่อนแข่ง · ${+n?+n+' นัดล่าสุด':'ทั้งหมด'}</h3><div class="mc-sides">${[m.home,m.away].map(t=>{
   const list=history.filter(x=>matches(x,t)).slice(0,+n||Infinity)
   const net=list.map(x=>x.ft[side(x,t)]-x.ft[1-side(x,t)])
   return `<article><strong>${esc(t)}</strong>
     <div class="form">${net.slice().reverse().map(v=>`<i class="${v===0?'D':v>0?'W':'L'}">${v===0?'D':v>0?'W':'L'}</i>`).join('')}</div>
     <small>ชนะ / เสมอ / แพ้</small><b>${rec(net)}</b>
     <small>${list.length?'เว้น '+rest(m.date,list[0].date)+' วันเต็มหลังนัดล่าสุด':'ยังไม่มีผลก่อนหน้า'}</small></article>`
  }).join('')}</div><p class="mc-note">จากผลในรายการและฤดูกาลนี้ก่อนวันแข่งตามเวลาไทย · วันเว้นไม่นับวันแข่ง และอาจมีเกมในรายการอื่น</p></section>`
 }
 function lists(ctx,history){
  const {m}=ctx
  const period=window.rbCompare.h2hPeriod()
  const games=history.filter(g=>period.contains(g)&&matches(g,m.home)&&matches(g,m.away))
  if(!games.length)return message('ไม่มีผลการพบกันก่อนนัดนี้ในข้อมูลที่เลือก')
  const diff=games.map(x=>x.ft[side(x,m.home)]-x.ft[1-side(x,m.home)])
  return `<section class="mc-card"><h3>พบกันก่อนวันแข่ง · ${games.length} นัด</h3>
    <p class="mc-note">${esc(m.home)} ชนะ / เสมอ / แพ้ · ${rec(diff)}</p>
    ${games.slice(0,25).map(x=>`<button data-previous="${esc(x.id)}" class="mc-previous"><small>${shortDay(x.date)}</small><span>${esc(x.home)}</span><b>${esc(digits(x.ft))}</b><span>${esc(x.away)}</span></button>`).join('')}</section>`
 }
 function statusNote(m){
  const info=[m.stage,m.group?'กลุ่ม '+m.group:'',m.neutral?'สนามกลาง':'',m.provider?'ข้อมูลจาก '+m.provider:''].filter(Boolean)
  return info.length?message(info.join(' · ')):''
 }
 function missing(title){
  return message('ยังไม่มีข้อมูล'+title+'ที่ยืนยันได้สำหรับคู่นี้')
 }
 function tabs(){
  return [['overview','ภาพรวม'],['form','ก่อนแข่ง'],['stats','สถิติ'],['events','เหตุการณ์'],['players','ผู้เล่น'],['h2h','H2H'],['odds','ราคา']]
 }
 function choose(ctx,key){
  if(ctx!==active||!modal.open)return
  ctx.tab=key
  for(const tab of modal.querySelectorAll('[data-mc]')){
   const on=tab.dataset.mc===key
   tab.setAttribute('aria-selected',String(on))
   tab.tabIndex=on?0:-1
   if(on){
    const nav=tab.parentNode
    if(tab.offsetLeft+tab.offsetWidth>nav.scrollLeft+nav.clientWidth||tab.offsetLeft<nav.scrollLeft)
     nav.scrollLeft=Math.max(0,tab.offsetLeft-nav.clientWidth/2+tab.offsetWidth/2)
   }
  }
  body().setAttribute('aria-labelledby','mc-'+key)
  render(ctx)
  modal.scrollTop=0
 }

 function render(ctx){
  if(active!==ctx||!modal.open)return
  const {m,d,l,tab,history}=ctx,el=body()
  const parts=window.insights.sections(d,sport)
  const loading=message('กำลังโหลดข้อมูล…')
  const empty=title=>ctx.loading?loading:ctx.failed?message('โหลดข้อมูลบางส่วนไม่ได้ ลองเปิดคู่นี้อีกครั้ง'):missing(title)
  const teamLinks=`<div class="mc-links"><a href="${docLink(m,'competition')}">ดูรายการ</a><a href="${docLink(m,'h2h',m.home)+'/'+encodeURIComponent(m.away)}">H2H</a><a href="${docLink(m,'team',m.home)}">${esc(m.home)}</a><a href="${docLink(m,'team',m.away)}">${esc(m.away)}</a><a href="${docLink(m,'research',m.home)}">วิเคราะห์ย้อนหลัง</a><button data-mc-go="players">รายชื่อผู้เล่น</button><button data-mc-go="odds">เทียบราคา</button></div>`
  if(tab==='overview'){
   el.innerHTML=scoreline(d)+statusNote(d)+teamLinks+
    '<div class="mc-columns">'+rankInfo(d)+'</div>'+
    (window.insights.match(m,d)||'')+(window.markets.match(m,d)||'')+
    (ctx.season?restPanel(m,history):ctx.loading?loading:message('ยังไม่มีประวัติฤดูกาลสำหรับคู่นี้'))+
    (l.partial||ctx.failed?message('ข้อมูลบางส่วนจากรายการที่บันทึกได้'):'' )
  }else if(tab==='stats'){
   const scores=scoreline(d)
   el.innerHTML=scores+'<section class="mc-card ri">'+(parts.stats?'<h3>สถิติการแข่งขัน</h3>'+parts.stats:empty('สถิติเพิ่มเติม'))+'</section>'
  }else if(tab==='events'){
   el.innerHTML='<section class="ri">'+(parts.timeline||scoreline(d)||empty('เหตุการณ์'))+'</section>'
   el.querySelectorAll('details').forEach(b=>b.open=true)
  }else if(tab==='players'){
   if(ctx.player&&ctx.season){
    const {name,team}=ctx.player
    el.innerHTML='<button class="mc-inline-back" data-lineups>‹ กลับไปรายชื่อในนัดนี้</button><div class="mc-person"></div>'
    window.insights.page(el.querySelector('.mc-person'),ctx.season.rows,ctx.records,team,{name})
   }else el.innerHTML='<section class="ri mc-card"><h3>รายชื่อทั้งสองทีม</h3>'+(parts.people||empty('รายชื่อนักกีฬา'))+'</section>'
  }else if(tab==='odds'){
   el.innerHTML=window.markets.match(m,d)||empty('ราคา')
  }else if(tab==='form'){
   el.innerHTML=ctx.season?restPanel(m,history,ctx.formN??10)+'<div class="mc-comparison"></div>':ctx.loading?loading:missing('ฟอร์ม')
   if(ctx.season)window.rbCompare.render(el.querySelector('.mc-comparison'),history,sport,m.home,m.away,{n:ctx.formN??10,venue:'all',onLimit:n=>{
    ctx.formN=n
    render(ctx)
    el.querySelector('[data-rc-limit]')?.focus({preventScroll:true})
   }})
  }else if(tab==='h2h'){
   el.innerHTML=`<div class="mc-choice"><b>สถิติ H2H</b><label>ฤดูกาล <select aria-label="ฤดูกาล H2H" data-mc-scope><option value="one">ฤดูกาลนี้</option><option value="all" ${ctx.all?'selected':''}>ข้ามฤดูกาลในรอบ 1 ปี</option></select></label></div>`+
    (ctx.pending?loading:ctx.season?lists(ctx,ctx.all?ctx.previous:history):ctx.loading?loading:missing('นัดก่อนหน้า'))+
    message('H2H ย้อนหลังไม่เกิน 1 ปีจากวันนี้ตามเวลาไทย เฉพาะนัดที่จบก่อนวันแข่งขันนี้')+
    (ctx.incomplete?message('โหลดบางฤดูกาลไม่สำเร็จ'):'' )
  }
 }
 const prior=(rows,m)=>rows.filter(g=>g.id!==m.id&&window.rbCompare.complete(g)&&g.date<m.date&&(matches(g,m.home)||matches(g,m.away)))
    .sort(window.rbCompare.newest)
 async function allMeetings(ctx){
  if(ctx.previous.length||ctx.pending)return render(ctx)
  ctx.pending=true;render(ctx)
  try{
   const {m}=ctx
   const meta=(await rbArchive.catalog(sport)).leagues[m.code]
   const {from}=window.rbCompare.h2hPeriod()
   const keys=Object.entries(meta.seasons).filter(([y,v])=>(!v.last||v.last>=from)&&v.first<m.date&&v.teams.includes(m.home)&&v.teams.includes(m.away))
   const result=await Promise.allSettled(keys.map(([y])=>y===m.season&&ctx.season?ctx.season:rbArchive.query('/api/league/'+m.code+'/'+y,sport)))
   ctx.incomplete=result.some(r=>r.status==='rejected')
   ctx.previous=prior(result.flatMap(r=>r.value?.rows||[]),m)
  }catch{ctx.incomplete=true}
  ctx.pending=false
  if(ctx.tab==='h2h')render(ctx)
 }
 function open(m,l,stack=[]){
  m={...m,date:m.date||day,season:m.season||m.id.split('/')[1]}
  const ctx=active={m,l,d:m,loading:true,history:[],previous:[],tab:'overview',stack}
  modal.classList.add('mc')
  modal.dataset.id=m.id;modal.dataset.day=m.date
  modal.innerHTML=`<div class="mc-top">${stack.length?'<button data-parent-match aria-label="กลับไปยังคู่ก่อนหน้า">‹ กลับ</button>':''}<div><h2>${esc(l.name)}</h2><small>${shortDay(m.date)} · ${time(m.utc)} · เวลาไทย</small></div>
   <button class="copy" aria-label="คัดลอกลิงก์นัดนี้">แชร์ลิงก์</button><button class="close" aria-label="ปิดรายละเอียด">×</button></div>
   <div class="mc-score"></div>
   <div class="mc-tabs" role="tablist" aria-label="รายละเอียดนัด">${tabs().map(([k,t])=>option(k,t)).join('')}</div>
   <div class="mc-body" id="advancedMatch" role="tabpanel"></div>`
  if(!modal.open)modal.showModal()
  heading(ctx);choose(ctx,'overview')
  center.loadMedia()
  const query=rbArchive.query('/api/league/'+m.code+'/'+m.season,sport)
  Promise.allSettled([query,center.archive(m.code,m.season)]).then(([season,archive])=>{
   if(active!==ctx||!modal.open)return
   ctx.loading=false;ctx.season=season.value;ctx.records=archive.value||{}
   ctx.failed=!ctx.season||!archive.value
   const fresh=ctx.m
   if(ctx.season)window.refreshRanks(ctx.season.rows,sport,ctx.season.asOf,l.kind)
   if(!fresh.rank&&ctx.season){
    const row=ctx.season.rows.find(g=>g.id===fresh.id&&g.home===fresh.home&&g.away===fresh.away)
    if(row?.rank)ctx.m={...fresh,rank:row.rank,rankSource:row.rankSource}
   }
   ctx.d=center.join(ctx.m,ctx.records[m.id])||ctx.m
   heading(ctx)
   ctx.history=prior(ctx.season?.rows||[],m)
   render(ctx)
  })
 }

 const dialog=document.getElementById('dialog')
 dialog.addEventListener('click',e=>{
  const ctx=active,b=e.target.closest('button,a')
  if(!ctx||!b||e.defaultPrevented||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return
  const ds=b.dataset
  if(ds.mc||ds.mcGo)return choose(ctx,ds.mc||ds.mcGo)
  if(ds.mcTeam!=null){
   modal.close()
   location.hash=docLink(ctx.m,'team',ds.mcTeam==='0'?ctx.m.home:ctx.m.away)
   return
  }
  if(ds.lineups!=null){ctx.player=null;return choose(ctx,'players')}
  if(ds.parentMatch!=null){
   const parent=ctx.stack.at(-1)
   if(!parent)return
   open(parent.m,parent.l,parent.stack)
   Object.assign(active,{player:parent.player,all:parent.all,previous:parent.previous,incomplete:parent.incomplete})
   choose(active,parent.tab)
   return
  }
  const href=b.getAttribute('href')
  if(href?.startsWith('#players/')&&ds.person==null&&ctx.season){
   const [path,params]=href.split('?')
   const name=new URLSearchParams(params).get('player')
   if(name){
    e.preventDefault();e.stopPropagation()
    ctx.player={name,team:decodeURIComponent(path.split('/')[3])}
    return choose(ctx,'players')
   }
  }
  const nested=ds.previous||(href?.startsWith('/sports-center.html?')&&new URL(href,location.origin).searchParams.get('game'))
  if(nested){
   const game=ctx.season?.rows.find(r=>r.id===nested)||ctx.previous.find(r=>r.id===nested)
   if(game){
    e.preventDefault();e.stopPropagation()
    if(game.id===ctx.m.id){ctx.player=null;choose(ctx,'overview');return}
    open(game,ctx.l,[...ctx.stack.slice(-7),ctx])
   }
  }
 },true)
 dialog.addEventListener('change',e=>{
  if(!active||!e.target.hasAttribute('data-mc-scope'))return
  active.all=e.target.value==='all'
  if(active.all)allMeetings(active)
  else render(active)
 })
 dialog.addEventListener('keydown',e=>{
  if(!e.target.hasAttribute('data-mc')||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return
  e.preventDefault()
  const keys=tabs().map(x=>x[0]),i=keys.indexOf(active.tab)
  const key=keys[e.key==='Home'?0:e.key==='End'?keys.length-1:(i+keys.length+(e.key==='ArrowRight'?1:-1))%keys.length]
  choose(active,key);dialog.querySelector('#mc-'+key).focus()
 })
 dialog.addEventListener('close',()=>{if(!dialog.open){active=null;dialog.classList.remove('mc');dialog.replaceChildren()}})
 function refresh(rows){
  const ctx=active
  if(!ctx||!modal.open)return
  const m=rows.find(g=>g.id===ctx.m.id&&g.date===ctx.m.date&&g.home===ctx.m.home&&g.away===ctx.m.away)
  if(!m||JSON.stringify(m)===JSON.stringify(ctx.m))return
  ctx.m=m;ctx.d=center.join(m,ctx.records?.[m.id])||m
  heading(ctx)
  if(['stats','events','overview'].includes(ctx.tab)&&!body().contains(document.activeElement)){
   const pos=modal.scrollTop
   const states=Array.from(body().querySelectorAll('details'),el=>el.open)
   render(ctx)
   body().querySelectorAll('details').forEach((el,i)=>{if(i<states.length)el.open=states[i]})
   modal.scrollTop=pos
  }
 }
 window.rbMatch={open,refresh}
})()
