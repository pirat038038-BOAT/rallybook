// Season rosters are independent of who actually played in a specific fixture.
window.rbParticipants=function(target,{games,clubs,code,year,team,details,sport}){
 const people=[],seen=new Set(),individual=['TT','BV'].includes(sport)
 for(const m of games)for(const [side,name] of [m.home,m.away].entries()){
  const line=details[m.id]?.lineups?.[side]
  if(m.ft&&line)for(const p of line)seen.add(JSON.stringify([name,p.name]))
 }
 const all=[...new Set(games.flatMap(m=>[m.home,m.away]))].sort((a,b)=>a.localeCompare(b))
 for(const club of all){
  const list=clubs?.[club]?.roster
  if(list?.length){
   for(const player of list)people.push([player.name,club,player.number||'',player.position||''])
  }else if(individual)people.push([club,club,'',''])
 }
 const stats=document.createElement('div')
 target.replaceChildren(stats)
 if(people.length){
  const panel=document.createElement('details')
  panel.className='card rp-people'
  panel.open=!location.hash.includes('player=')
  const title=individual?'ผู้เข้าแข่งขันในรายการ':'รายชื่อประจำฤดูกาล'
  panel.innerHTML=`<summary>${title} · ${people.length.toLocaleString('th')} รายชื่อ</summary>
   <div class="rp-tools"><input type="search" aria-label="ค้นหาผู้เล่นหรือทีม" placeholder="ค้นหาผู้เล่นหรือทีม">
   <select aria-label="กรองรายชื่อทีม"><option value="">ทุกทีม</option>${all.map(n=>`<option value="${esc(n)}">${esc(n)}</option>`).join('')}</select>
   <button data-file="csv">CSV</button><button data-file="xlsx">Excel</button></div>
   <p><small aria-live="polite"></small>${individual?'':' · รายชื่อนี้ไม่ได้ยืนยันการลงเล่นในแต่ละนัด'}</p>
   <div class="rp-list"></div><button class="rp-more">แสดงเพิ่ม</button>`
  target.prepend(panel)
  const input=panel.querySelector('input'),select=panel.querySelector('select'),more=panel.querySelector('.rp-more')
  select.value=team||''
  let rows,limit=24
  function draw(){
   const q=input.value.toLowerCase().trim()
   rows=people.filter(row=>(!select.value||row[1]===select.value)&&row.join(' ').toLowerCase().includes(q))
   panel.querySelector('small').textContent=rows.length.toLocaleString('th')+' รายชื่อ · เลือกเพื่อดูสถิติผู้เล่นหรือประวัติทีม'
   panel.querySelector('.rp-list').innerHTML=rows.slice(0,limit).map(([name,club,num,pos])=>{
    const found=seen.has(JSON.stringify([club,name]))
    const href='#'+(found?'players':'team')+'/'+[code,year,club].map(encodeURIComponent).join('/')+(found?'?player='+encodeURIComponent(name):'?view=past&years=all&n=10')
    return `<a href="${esc(href)}"><span class="rp-num">${esc(num||name.slice(0,1))}</span><span><strong>${esc(name)}</strong><small>${esc([pos,name===club?'':club,found?'สถิติผู้เล่น':'ประวัติการแข่งขัน'].filter(Boolean).join(' · '))} ›</small></span></a>`
   }).join('')
   more.hidden=rows.length<=limit
  }
  input.oninput=select.onchange=()=>{limit=24;draw()}
  more.onclick=()=>{limit+=48;draw()}
  for(const b of panel.querySelectorAll('[data-file]'))b.onclick=()=>window.saveRows('Rallybook-'+code+'-'+year,[['ชื่อ','ทีม','หมายเลข','ตำแหน่ง'],...rows],b.dataset.file)
  draw()
 }
 window.insights.page(stats,games,details,team)
}
