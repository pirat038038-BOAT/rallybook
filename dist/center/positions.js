// Latest position in an edition, never a historical pre-match rank.
;(()=>{
'use strict'
const cache=new Map()
const norm=s=>String(s||'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ')
const esc=s=>String(s).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:null
const legend='✓ ยืนยันจากตารางหรือประกาศที่ระบุ · แตะป้ายเพื่อดูวันที่และที่มา · Seed ทีมวาง · SC ลำดับเรตติ้ง · ≈ คำนวณจากผล · RB ประเมินด้วย Elo · รอยืนยัน เมื่อยังจับคู่อันดับไม่ได้'
const basis={source:'อันดับจากตารางของรายการ',calc:'อันดับลีกคำนวณจากผลที่มี',world:'อันดับโลกตามประเภท',national:'อันดับประเทศ',series:'ลำดับในตารางเรตติ้งของรายการ',reference:'อันดับอ้างอิงจากอีกลีก',standard:'อันดับตาม Elo แบบมาตรฐานของผู้เล่นที่ยังแข่งขัน',seed:'ลำดับทีมวางของสาย',rb:'อันดับประเมินโดย Rallybook'}
const clean=v=>Array.isArray(v)&&Object.hasOwn(basis,v[1])&&Number.isInteger(v[0])&&v[0]>0?v:null
const verified=v=>Boolean(clean(v)&&v[16]===true)
const localTennis=v=>v?.[1]==='world'&&['TN-MS','TN-WS'].includes(v[2])&&v[4]?.startsWith('Rallybook Tennis · ')&&verified(v)
const usable=(code,v)=>code==='TN'&&!localTennis(v)?null:clean(v)
async function data(type,code){
 if(!/^[A-Z]{2,3}$/.test(code))throw Error('Sport')
 const res=await fetch('/api/data/center/data/tour/'+type+'-'+code+'.json.gz',{cache:'no-cache',signal:AbortSignal.timeout(12000)})
 if(!res.ok)throw Error('Unavailable')
 const buf=new Uint8Array(await res.arrayBuffer())
 return buf[0]===31&&buf[1]===139?new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(buf))
}
async function load(code,force=false){
 if(!force&&cache.has(code))return
 try{
  const pack=await data('positions',code)
  if(pack.code===code)cache.set(code,pack)
 }catch{/* Preserve scores when standings are offline. */}
}
function candidate(code,m,i){
 if(m.positions)return m.positions[i]
 const pack=cache.get(code)
 if(!pack)return
 const side=i?'b':'a',name=m[side]??m[i?'away':'home']
 const game=own(pack.games,m.id)
 if(game)return game[i]===name?game[i+2]:null
 if(code==='TN'){
  if(m.sourceConflicts||m.contestKind==='team'||m.draw&&m.draw!=='singles'||/[/&+]/.test(name)||/doubles/i.test(m.league||''))return
  const pid=m[side+'Id'],v=pid?own(pack.racket,pid):own(pack.world,norm(name))
  if(['men','women'].includes(norm(m.gender))&&v?.[2]?.[3]!==norm(m.gender)[0].toUpperCase())return
  return v
 }
 const [competition,season]=String(m.id).split('/')
 const id=(m.home?m.code:competition)+'/'+(m.home&&m.season||season)
 return own(own(pack.native,id),norm(name))||own(pack.world,code==='CH'?m[side+'Id']:norm(name))
}
const lookup=(code,m,i)=>usable(code,candidate(code,m,i))
function badgeLabel(code,v){
 if(!v)return 'รอยืนยัน'
 const [rank,type,group]=v
 if(type==='source'&&/\bseed\b/i.test(group))return 'Seed #'+rank
 if(type==='source')return (code==='CH'?'รายการ #':'ลีก #')+rank
 const tags={rb:'RB',reference:'อ้างอิง PL',standard:'Elo',national:v[4]?.includes('คะแนนสะสม')?'CZ pts':'CZ',series:'SC',seed:'Seed'}
 if(tags[type])return tags[type]+' #'+rank
 if(type==='calc')return '≈'+rank
 const labels={TN:group==='TN-MS'?'ATP':'WTA',BD:'BWF',TT:'ITTF',CH:'FIDE'}
 return (labels[code]||'โลก')+' #'+rank
}
function describe(v){
 if(!v)return 'ยังไม่มีอันดับที่ยืนยันได้'
 const [n,t,group,date,provider,season]=v
 return [verified(v)?'✓ ยืนยันแล้ว':'ข้อมูลอ้างอิง',basis[t]+' #'+n,group,season,provider,date?String(date).slice(0,10):'',v[10]?'Elo '+v[10]:'',t==='rb'?(v[12]+v[13]+v[14])+' นัด':''].filter(Boolean).join(' · ')
}
function badge(code,m,i,league){
 const r=candidate(code,m,i),v=usable(code,r),form=m.formPositions?.[i]||(r?.[1]==='pct'?r:null)
 const text=esc(describe(v))
 const kind=v?.[1]||'none'
  const data=esc(JSON.stringify({code,name:m[i?'b':'a']||m[i?'away':'home'],league:league||m.league||m.competition||'',value:v,form}))
 return `<small class="rb-pos rb-pos-${esc(kind)}" role="button" tabindex="0" aria-haspopup="dialog" data-verified="${verified(v)}" data-position="${data}" title="${text}" aria-label="ดูที่มา · ${text}">${verified(v)?'✓ ':''}${esc(badgeLabel(code,v))}</small>`
}
function show(ev){
 const trigger=ev.target.closest?.('[data-position]')
 if(!trigger||ev.type==='keydown'&&!['Enter',' '].includes(ev.key))return
 ev.preventDefault();ev.stopPropagation()
 const {code,name,league,value:v,form}=JSON.parse(trigger.dataset.position)
 const [n,kind,group,date,provider,season,edition,division,pid,source,elo,total,w,d,l,last]=v||[]
 const world=kind==='world'||!v&&['TT','TN','CH','BV','SN','MMA','BOX','MT','BD'].includes(code)
 const orgLink=source&&/^https:\/\/(?:www\.challengerseries\.net|tabletennis\.guide|www\.worldtabletennis\.com|tabletennis\.setkacup\.com|registr\.ping-pong\.cz|superliga\.com\.pl|ratings\.fide\.com|statsapi\.mlb\.com|site\.api\.espn\.com|www\.eurobasket\.com|scores24\.live|(?:www\.)?aiscore\.com|(?:www\.)?rugbypass\.com|www\.fiba\.basketball|www\.snooker\.org|en\.volleyballworld\.com|www\.ufc\.com|www\.wbaboxing\.com|www\.wbcmuaythai\.com|www\.americanfootball\.sport|wtt-web-frontdoor-cthahjeqhbh6aqe3\.a01\.azurefd\.net)\//.test(source)?`<a href="${esc(source)}" target="_blank" rel="noopener noreferrer">ตรวจจากต้นทาง ↗</a>`:''
 const params=new URLSearchParams({hub:world?'world':'seasons',sport:code})
 if(world){
  if(group)params.set('group',group.slice(code.length+1))
  if(date)params.set('week2',date)
  if(pid)params.set('player',pid)
 }
 else if(edition&&division){
  params.set('division',division);params.set('edition',edition);if(kind!=='rb'&&!orgLink)params.set('range','table')
 }else if(league)params.set('q',league)
 const dialog=document.createElement('dialog')
 dialog.className='rb-position-info';dialog.setAttribute('aria-labelledby','rb-source-title')
 const entry=(title,v)=>`<dt>${title}</dt><dd>${esc(v||'—')}</dd>`
 const explanations={
  rb:'อันดับประเมินจากผลที่ยืนยันในรายการและฤดูกาลนี้ อาจต่างจากอันดับโลกหรือตารางผู้จัด'+(w+d+l<5?' · มีผลน้อยกว่า 5 นัด อันดับอาจเปลี่ยนเร็ว':''),
  national:provider?.includes('คะแนนสะสม')?'อันดับคะแนนสะสมของสมาคมเช็กตามฤดูกาลที่ระบุ แยกจากอันดับประเทศประจำปี':'อันดับในประเทศเช็กตามบัญชีของ ČAST',
  reference:'อ้างอิงอันดับรายบุคคลจาก Polska Superliga สำหรับชื่อเต็มที่ตรงกัน อาจเป็นคนละคนกับผู้แข่งใน TT Elite Series',
  standard:'จัดเรียงตามคะแนน Standard ของ FIDE เฉพาะผู้เล่นที่สถานะยังแข่งขันทั่วโลก คะแนนเท่ากันได้อันดับร่วม',
  series:'ตำแหน่งในตารางที่ Setka Cup เผยแพร่ เรียงตามเรตติ้ง SC',
  seed:'ลำดับทีมวางภายในสายตาม ESPN ณ วันที่ตรวจสอบ',
  world:code==='TN'?'ใช้ประกาศเดี่ยวที่เก็บในฐาน Rallybook Tennis ตามรหัสผู้เล่นหรือชื่อเต็มที่จับคู่ได้ชัดเจน':'อันดับโลกตามประเภทและฉบับที่ระบุ',
  source:verified(v)?'ใช้ลำดับตามตารางที่เผยแพร่ ณ วันที่ระบุ':'ข้อมูลตารางที่เก็บไว้ ยังไม่ยืนยันเป็นอันดับปัจจุบัน',
  calc:'คำนวณจากผลในคลัง อาจต่างจากตารางทางการ'
 }
 dialog.innerHTML=`<form method="dialog"><button aria-label="ปิด" autofocus>×</button></form>
 <h2 id="rb-source-title">${esc(name||'ผู้แข่งขัน')}</h2>
 <strong>${v?(verified(v)?'✓ ยืนยันแล้ว · ':'ข้อมูลอ้างอิง · ')+'#'+n+' · '+esc(basis[kind]):'ยังไม่มีอันดับยืนยัน'}</strong>
 <dl>${entry('รายการ',league)}${group&&group!==league?entry('กลุ่ม',group):''}${season?entry('ฤดูกาล',provider==='Eurobasket'&&/^\d{4}$/.test(season)?season+'–'+(+season+1):season):''}${entry('แหล่งข้อมูล',provider)}${entry(kind==='calc'||kind==='rb'?'ผลถึงวันที่':['reference','seed','source'].includes(kind)?'วันที่ตรวจสอบ':'วันที่อ้างอิง',date?.includes('T')&&Number.isFinite(Date.parse(date))?new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'short'}).format(new Date(date))+' น. ไทย':String(date||'').slice(0,10))}${elo?entry('คะแนน Elo',elo)+entry('จำนวนผู้แข่งขัน',total.toLocaleString('en')):''}
 ${kind==='rb'?entry('นัดที่ใช้',w+d+l)+entry('ชนะ / เสมอ / แพ้',w+' / '+d+' / '+l)+entry('ผลนัดล่าสุด',last):''}</dl>
 <p>${explanations[kind]||(code==='TN'?'ยังจับคู่กับอันดับเดี่ยวในฐาน Rallybook Tennis ฉบับล่าสุดไม่ได้ จะแสดงเมื่อยืนยันผู้เล่นและอันดับได้':'ยังไม่มีตารางที่จับคู่ผู้แข่งขันกับรายการและประเภทนี้ได้ชัดเจน')} · อันดับก่อนแข่งแสดงแยกในประวัติ</p>
 ${kind==='rb'?'<details class="rb-method"><summary>วิธีคิดอันดับ RB</summary>เริ่มฤดูกาลที่ 1,500 คะแนน ใช้คะแนนก่อนเริ่มวันคำนวณผลที่คาดตาม Elo (ฐาน 10 ช่วง 400) ให้ชนะ 1 เสมอ 0.5 แพ้ 0 ปรับคะแนนวันละ 24 เท่าของผลต่างรวม หารด้วยรากที่สองของจำนวนนัดในวันนั้น จัดอันดับร่วมเมื่อคะแนนเท่ากันที่ทศนิยม 1 ตำแหน่ง</details><details class="rb-board"><summary>ดูตารางอันดับ RB ทั้งรายการ</summary><div></div></details>':''}
 ${form?`<p>สถิติแยก · ลำดับตามอัตราชนะในคลัง ${esc(form[0])} ของรายการนี้ ไม่ใช่อันดับจากผู้จัด</p>`:''}
 ${orgLink}<a href="/sports-center.html?${esc(params)}" data-nav>${world?'ดูอันดับโลก':edition&&kind!=='rb'&&!orgLink?'เปิดตารางเต็ม':'ดูคลังรายฤดูกาล'} →</a>`
 document.body.append(dialog)
 dialog.addEventListener('close',()=>dialog.remove(),{once:true})
 dialog.querySelector('[data-nav]').onclick=()=>dialog.close()
 const board=dialog.querySelector('.rb-board')
 if(board)board.ontoggle=async()=>{
  if(!board.open||board.dataset.ready)return
  board.dataset.ready='1'
  const host=board.querySelector('div')
  host.textContent='กำลังโหลดอันดับ…'
  try{
   const doc=own(await data('rating',code),edition)
   const me=own(doc?.rows,pid)
   if(!me||me[0]!==n||me[2]!==elo||doc.date!==date)throw Error('Updated')
   const rows=Object.entries(doc.rows).sort((a,b)=>a[1][0]-b[1][0])
   host.innerHTML='<input type="search" aria-label="ค้นหาในตาราง RB" placeholder="ค้นหาชื่อ"><div class="rb-scroll"></div>'
   const list=host.querySelector('.rb-scroll')
   const draw=q=>{
    list.innerHTML=rows.filter(([,r])=>norm(r[1]).includes(norm(q))).map(([id,[place,person,points]])=>`<div class="rb-line" ${pid===id?'aria-current="true"':''}><b>#${place}</b><span>${esc(person)}</span><b>${points.toFixed(1)}</b></div>`).join('')||'ไม่พบชื่อที่ค้นหา'
    const self=list.querySelector('[aria-current]')
    list.scrollTop=!q&&self?self.offsetTop-list.clientHeight/2:0
   }
   draw('');host.querySelector('input').oninput=e=>draw(e.target.value)
  }catch{host.textContent='โหลดตารางฉบับนี้ไม่สำเร็จ ลองรีเฟรชหน้ารายวัน';delete board.dataset.ready}
 }
 dialog.showModal()
}
document.addEventListener('click',show,true)
document.addEventListener('keydown',show,true)
window.rbPositions={load,lookup,badge,describe,legend,verified}
})()
