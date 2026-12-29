// Current-season summary for the team page. Details are loaded on first expansion.
;(()=>{
 'use strict'
 const h=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
 const route=(...parts)=>'#'+parts.map(encodeURIComponent).join('/')
 const labels={FB:'ฟุตบอล',BB:'บาสเกตบอล',VB:'วอลเลย์บอล',BV:'วอลเลย์บอลชายหาด',BS:'เบสบอล',IH:'ฮอกกี้น้ำแข็ง',AF:'อเมริกันฟุตบอล',TT:'เทเบิลเทนนิส'}
 const venueNames={all:'ทั้งหมด',home:'เหย้า',away:'เยือน',neutral:'กลาง',unknown:'ไม่ระบุฝั่ง'}
 const done=m=>window.rbCompare.complete(m)
 const day=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'})
 const clock=new Intl.DateTimeFormat('th-TH',{hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'Asia/Bangkok'})
 const date=m=>Number.isFinite(Date.parse(m.date))?day.format(new Date(m.date)):'รอวันแข่ง'
 const venue=(m,t)=>m.unverifiedSides?'unknown':m.neutral?'neutral':m.home===t?'home':'away'
 const opponent=(m,t)=>m.home===t?m.away:m.home
 const side=(m,t)=>m.home===t?0:1
 function performance(games,team,sport,cap=0){
  const unit={FB:'ประตูในเวลา',BB:'แต้มรวมต่อเวลา',VB:'เซต',BV:'เซต',BS:'รัน',IH:'ประตู',AF:'แต้ม',TT:'เกม'}[sport]
  const lines=Object.entries(venueNames).map(([v,label])=>{
   let w=0,d=0,l=0,gf=0,ga=0
   for(let index=games.length-1;index>=0&&(!cap||w+d+l<cap);index--){
    const m=games[index]
    if(v!=='all'&&venue(m,team)!==v)continue
    const i=side(m,team),a=m.ft[i],b=m.ft[1-i]
    gf+=a;ga+=b
    if(a===b)d++;else if(a>b)w++;else l++
   }
   const n=w+d+l,rate=v=>n?(100*v/n).toFixed(1).replace(/\.0$/,'')+'%':'—'
   return `<tr><th scope="row">${label}</th><td>${n}</td><td>${n?[w,d,l].join(' / '):'—'}</td><td>${n?gf+' / '+ga:'—'}</td><td>${rate(w)}</td><td>${rate(d)}</td><td>${rate(l)}</td></tr>`
  }).join('')
  return `<section><h4>ผลงานตามสนาม</h4>
   <label>นัดล่าสุดแยกตามสนาม <select data-rc-venue-count>${[5,10,15,20,25,0].map(n=>`<option value="${n}" ${n===cap?'selected':''}>${n?n+' นัด':'ทั้งหมด'}</option>`).join('')}</select></label> <small>${unit} · เฉพาะนัดที่จบแล้วในฤดูกาลนี้</small>
   <div class="rc-scroll"><table aria-label="ผลงานตามสนาม"><thead><tr>${['สนาม','นัด','ชนะ / เสมอ / แพ้','ได้ / เสีย','ชนะ %','เสมอ %','แพ้ %'].map(k=>'<th scope="col">'+k+'</th>').join('')}</tr></thead><tbody>${lines}</tbody></table></div></section>`
 }
 function leaders(games,team,sport,players){
  const appearances=games.filter(m=>m.lineups?.[side(m,team)]?.length)
  const {all}=window.insights.compile(appearances,{},sport)
  const top=all.filter(p=>p.club===team&&p.apps>0).sort((x,y)=>y.apps-x.apps||x.name.localeCompare(y.name,'th')).slice(0,5)
  const [stat,unit]=({FB:['goals','ประตู'],IH:['goals','ประตู'],AF:['passingYards','หลาขว้าง'],BS:['hits','ฮิต'],BV:['setsWon','เซตที่ชนะ'],TT:['gamesWon','เกมที่ชนะ']})[sport]||['points','แต้ม']
  return `<h4>ผู้เล่นที่ลงสนามมากที่สุด</h4><small>มีรายชื่อทีมนี้ ${appearances.length} จาก ${games.length} นัด · นับเฉพาะที่ทราบว่าลงเล่น</small>
   ${top.length?top.map(p=>{
    const amount=p[stat],known=p[stat+'Count']
    const performance=known&&amount!=null?amount.toLocaleString('th-TH')+' '+unit+(known<p.apps?' ใน '+known+' นัด':''):''
    return `<a class="rc-player" href="${h(sport==='FB'?'/sports-center.html?'+new URLSearchParams({hub:'athletes',sport:'FB',team,player:p.name,fcCode:p.code}):players+'?player='+encodeURIComponent(p.name))}"><span>${h(p.name)}${performance?'<small>'+h(performance)+'</small>':''}</span><b>${p.apps} นัด ›</b></a>`
   }).join(''):'<p>ยังไม่มีข้อมูลยืนยันการลงสนามของผู้เล่น</p>'}`
 }
 function insert(beforeElement,{sport,code,year,league,rows,team,clubs}){
  if(!beforeElement||!team||!league)return
  const panel=document.createElement('details')
  panel.className='card rc-season'
  const season=league.seasons?.[year]?.label||year
  const profile=!!(clubs&&Object.hasOwn(clubs,team)&&clubs[team])
  const locationName=(typeof country!=='undefined'&&country[league.country])||league.country
  const info=profile?'ฤดูกาล '+season:[labels[sport],locationName,league.name,season].filter(Boolean).join(' · ')
  const seen=new Set()
  const ordered=rows.filter(m=>{
   if(m.home!==team&&m.away!==team||m.code&&m.code!==code||m.season&&String(m.season)!==String(year))return false
   const keys=[m.id&&'id:'+m.id,m.eventRef&&'ref:'+m.eventRef].filter(Boolean)
   if(keys.some(k=>seen.has(k)))return false
   keys.forEach(k=>seen.add(k))
   return true
  }).sort((a,b)=>String(a.date).localeCompare(String(b.date))||(Date.parse(a.utc)||0)-(Date.parse(b.utc)||0))
  const past=ordered.filter(done)
  const last=past.at(-1),live=ordered.find(m=>!m.ft&&m.live)
  const now=Date.now(),today=new Date(now+25200000).toISOString().slice(0,10)
  const next=ordered.find(m=>!m.ft&&!m.live&&(Number.isFinite(Date.parse(m.utc))?Date.parse(m.utc)>now:m.date>today))
  const rival=live||next||last
  const players=route('players',code,year,team)
  const links=[[route('research',code,year,team),'วิเคราะห์ย้อนหลัง'],[players,'สถิติผู้เล่น'],
   [route('league',code,year),league.kind==='League'||rows.some(m=>m.group&&!m.knockout)?'ตารางคะแนน':'รายการแข่งขัน']]
  if(rival)links.push([route('h2h',code,year,team,opponent(rival,team)),'H2H · '+opponent(rival,team)])
  const quick=[['นัดล่าสุด',last],...(live?[['กำลังแข่ง',live]]:[]),['นัดถัดไป',next]]
  panel.innerHTML=`<summary><span class="rc-club">${profile?'':window.center.badge(team,code)}
   <span><strong>${profile?'สรุปผลงาน':'สรุปผลงาน · '+h(team)}</strong><small>${h(info)}</small></span></span>
   <span class="rc-toggle">${past.length} นัดจบแล้ว</span></summary>
   <div class="rc-body"><div class="rc-quick">${quick.map(([label,m],i)=>{
    if(!m)return `<div><small>${label}</small>ยังไม่มีข้อมูล</div>`
    const score=m.ft||m.live
    const pair=Array.isArray(score)?[score[side(m,team)],score[1-side(m,team)]].join(' – '):''
    const at=Number.isFinite(Date.parse(m.utc))?clock.format(new Date(m.utc))+' น.':'รอเวลา'
    return `<button type="button" data-rc-game="${i}"><span><small>${label} · ${date(m)} · ${venueNames[venue(m,team)]}</small>
    <strong>พบ ${h(opponent(m,team))}</strong></span><b>${h(pair||at)} ›</b></button>`
   }).join('')}</div><small>สกอร์ของ ${h(team)} อยู่ด้านหน้า · เวลาไทย</small>
   <div class="rc-columns"><div class="rc-results">${performance(past,team,sport)}</div>
    <section class="rc-leaders" aria-live="polite">กำลังโหลดข้อมูลผู้เล่น…</section></div>
   <div class="rc-links">${links.map(([href,label])=>`<a href="${h(href)}">${h(label)} ›</a>`).join('')}</div></div>`
  if(beforeElement.previousElementSibling?.matches('.rc-season'))beforeElement.previousElementSibling.remove()
  beforeElement.before(panel)
  const leadersNode=panel.querySelector('.rc-leaders'),resultsNode=panel.querySelector('.rc-results')
  let loaded=false,busy=false,ground,played=past,cap=0
  resultsNode.addEventListener('change',e=>{
   if(!e.target.matches('[data-rc-venue-count]'))return
   cap=Number(e.target.value)
   resultsNode.querySelector('section').outerHTML=performance(played,team,sport,cap)
   resultsNode.querySelector('[data-rc-venue-count]').focus({preventScroll:true})
  })
  async function load(){
   if(!panel.open||loaded||busy)return
   busy=true
   leadersNode.textContent='กำลังโหลดข้อมูลผู้เล่น…'
   try{
    const data=await window.center.archive(code,year)
    if(!panel.isConnected)return
    const list=past.map(m=>window.center.join(m,data?.[m.id])||m)
    ground=!profile&&list.slice().reverse().find(m=>venue(m,team)==='home'&&m.stadium&&!m.groundEstimate)
    played=list
    resultsNode.innerHTML=performance(list,team,sport,cap)+(ground?
     `<button type="button" data-rc-venue><small>สนามที่บันทึกในนัดเหย้า · ${date(ground)}</small>
       ${h(ground.stadium)}${Number.isInteger(ground.capacity)&&ground.capacity>0?' · '+ground.capacity.toLocaleString('th-TH')+' ที่นั่ง':''} ›</button>`:'')
    leadersNode.innerHTML=leaders(list,team,sport,players)
    loaded=!!data
   }catch{leadersNode.textContent='โหลดข้อมูลเพิ่มเติมไม่สำเร็จ'}
   finally{
    busy=false
    if(!loaded&&panel.isConnected)leadersNode.insertAdjacentHTML('beforeend','<button type="button" data-rc-retry>ลองโหลดรายละเอียดอีกครั้ง</button>')
   }
  }
  panel.addEventListener('toggle',load)
  panel.addEventListener('click',e=>{
   const button=e.target.closest('button')
   if(!button)return
   if(button.hasAttribute('data-rc-retry')){load();return}
   const m=button.hasAttribute('data-rc-venue')?ground:quick[Number(button.dataset.rcGame)]?.[1]
   if(m)showGame(m,league)
  })
  return panel
 }
 window.rbClub={insert}
})()
