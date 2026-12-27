/* Search the same match IDs as the calendar, with additional licensed research sources. */
;(()=>{
'use strict'
const sports={FB:'football',BB:'basketball',VB:'volleyball',BV:'beachvolleyball',BS:'baseball',IH:'hockey',AF:'americanfootball',TT:'tabletennis'}
const pageSize=25,base='/api/data/research-data/'
const fmt=n=>n.toLocaleString('en-US')
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const clean=x=>String(x??'').toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim()
const date=s=>s?s.split('-').reverse().join('/'): '—'
const uniq=a=>[...new Set(a.filter(Boolean))].sort((a,b)=>a.localeCompare(b))
const option=(v,label=v)=>`<option value="${esc(v)}">${esc(label)}</option>`
const link=(url,label)=>/^https:\/\/(?:github\.com|creativecommons\.org|www\.openligadb\.de|www\.wikidata\.org)\//.test(url)?
 `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:esc(label)
// The team code remains authoritative. Never roll up relocated franchises.
const nba={
 ATL:'Atlanta Hawks',BOS:'Boston Celtics',BRK:'Brooklyn Nets',BUF:'Buffalo Braves',CHA:'Charlotte Bobcats',
 CHH:'Charlotte Hornets',CHO:'Charlotte Hornets',CHI:'Chicago Bulls',CIN:'Cincinnati Royals',
 CLE:'Cleveland Cavaliers',DAL:'Dallas Mavericks',DEN:'Denver Nuggets',DET:'Detroit Pistons',
 FTW:'Fort Wayne Pistons',GSW:'Golden State Warriors',HOU:'Houston Rockets',IND:'Indiana Pacers',
 KCK:'Kansas City Kings',KCO:'Kansas City-Omaha Kings',LAC:'Los Angeles Clippers',LAL:'Los Angeles Lakers',
 MEM:'Memphis Grizzlies',MIA:'Miami Heat',MIL:'Milwaukee Bucks',MIN:'Minnesota Timberwolves',
 MLH:'Milwaukee Hawks',MNL:'Minneapolis Lakers',NJN:'New Jersey Nets',NOH:'New Orleans Hornets',
 NOJ:'New Orleans Jazz',NOK:'New Orleans/Oklahoma City Hornets',NOP:'New Orleans Pelicans',
 NYK:'New York Knicks',OKC:'Oklahoma City Thunder',ORL:'Orlando Magic',PHI:'Philadelphia 76ers',
 PHO:'Phoenix Suns',PHW:'Philadelphia Warriors',POR:'Portland Trail Blazers',ROC:'Rochester Royals',
 SAC:'Sacramento Kings',SAS:'San Antonio Spurs',SDC:'San Diego Clippers',SDR:'San Diego Rockets',
 SEA:'Seattle SuperSonics',SFW:'San Francisco Warriors',STL:'St. Louis Hawks',SYR:'Syracuse Nationals',
 TOR:'Toronto Raptors',TRH:'Toronto Huskies',UTA:'Utah Jazz',VAN:'Vancouver Grizzlies',WAS:'Washington Wizards',
 WSB:'Washington Bullets'
}
async function read(path){
 const r=await fetch(path,{cache:'no-cache',credentials:'same-origin'})
 if(!r.ok)throw Error('archive unavailable')
 const b=new Uint8Array(await r.arrayBuffer())
 if(b[0]===31&&b[1]===139)return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).json()
 return JSON.parse(new TextDecoder().decode(b))
}
function sets(sport,index){
 const options=[{id:'sets',name:'ผลย้อนหลังและ H2H',items:[]}]
 const add=(id,name,re)=>{
  const items=index.sources.filter(r=>r.sport===sports[sport]&&r.state==='ready'&&r.count>0&&re.test(r.id))
  if(items.length)options.push({id,name,items})
 }
 if(sport==='FB'){
  add('wc','ฟุตบอลโลก',/^fjelstul-worldcup$/)
  add('clubs','สโมสร · OpenFootball',/^openfootball-\d{4}-[a-z]+-\d+$/)
  add('liga','สโมสร · OpenLigaDB',/^openligadb-[a-z0-9]+$/)
 }
 if(sport==='BB')add('nba','NBA Elo',/^nba-elo$/)
 add('events','ปฏิทินและทำเนียบแชมป์',/^wikidata-(football|basketball|volleyball)$/)
 return options
}
async function fetchSet(set,sport){
 if(set.id==='sets'){
  const doc=await read('/api/data/center/data/history/'+sport+'.json.gz')
  if(doc.sport!==sport||!Array.isArray(doc.rows))throw Error()
  return [{provider:'Rallybook',scope:'เลือกชื่อทีมเพื่อดูประวัติ กดสกอร์เพื่อเปิดรายละเอียดนัด หรือเลือก H2H เพื่อเปรียบเทียบสองทีมในลีก',
   license:'สิทธิ์ตามเงื่อนไขของแต่ละแหล่ง',attribution:'Rallybook',rows:doc.rows}]
 }
 const loaded=await Promise.allSettled(set.items.map(async r=>{
  const d=await read(base+r.id+'.json.gz')
  if(d.sport!==sports[sport]||d.id!==r.id||d.kind!==(set.id==='events'?'events':'scores')||!Array.isArray(d.rows))throw Error()
  return d
 }))
 return loaded.filter(x=>x.status==='fulfilled').map(x=>x.value)
}
function display(box,set,docs,sport){
 const mode=set.id,events=mode==='events',wc=mode==='wc',shared=mode==='sets',bb=mode==='nba'
 const basis=mode==='liga'||shared?'วันไทย (UTC+7)':'วันที่ตามต้นทาง'
 const rows=docs.flatMap(d=>d.rows.map(r=>({r,d}))).sort((a,b)=>b.r[0].localeCompare(a.r[0]))
 const sample=docs[0],description=sample.scope
 const unit=events?'รายการ':'นัด'
 const years=uniq(rows.map(({r})=>r[0].slice(0,4)))
 const names=uniq(rows.flatMap(({r})=>events?[r[4]]:[r[1],r[2]]))
 const label=n=>bb&&Object.hasOwn(nba,n)?n+' · '+nba[n]:n
 const search=new Map(names.map(n=>[n,clean(label(n))]))
 const comps=uniq(rows.map(({r})=>events?r[3]:r[8].split(' · ')[0]))
 const feeds=uniq(rows.map(({r})=>r[9]))
 const opts=arr=>arr.map(v=>option(v)).join('')
 const first=years[0],last=years.at(-1)
 const flag=events?'วันเริ่มตามต้นทาง':basis
 const license=link(sample.terms,sample.license)
 const note=wc?'เลือกชายหรือหญิงแยกกัน สกอร์รวมช่วงต่อเวลาและนับเสมอก่อนดวลจุดโทษ':
   bb?'ค้นด้วยรหัสหรือชื่อทีมภาษาอังกฤษ สถิติแยกตามรหัสทีมในช่วงนั้น ตัดเกมสนามกลางและเกมที่ตรวจคู่แข่งไม่ได้':
   events?'ค้นจากรายการหรือชื่อผู้ชนะ ช่องว่างหมายถึงต้นทางยังไม่ระบุผู้ชนะ ปฏิทินอาจมีรายการล่วงหน้า':description
 box.innerHTML=`<div class="rah-note"><span>${esc(flag)} · ค.ศ. ${first}–${last}</span>
 <span>${fmt(rows.length)} ${shared?'บันทึกจากทุกแหล่ง':unit+'ในชุดข้อมูล'}</span></div>
 <p class="rah-explain">${esc(note)}</p>
 ${docs.length<set.items.length?`<p role="alert">โหลดได้ ${docs.length} จาก ${set.items.length} ไฟล์ ลองเลือกชุดข้อมูลนี้อีกครั้งเพื่อโหลดส่วนที่เหลือ</p>`:''}
 <div class="rah-controls">
 ${wc?'<label>ประเภท<select data-k="sex"><option value="M">ทีมชาติชาย</option><option value="W">ทีมชาติหญิง</option></select></label>':''}
 ${shared?`<label>แหล่งผลการแข่งขัน<select data-k="feed"><option value="">ทุกแหล่ง</option>${opts(feeds)}</select></label>`:''}
 ${comps.length>1?`<label class="rah-wide">การแข่งขัน<select data-k="comp"></select></label>`:''}
 <label>ตั้งแต่ปี<select data-k="from">${option('','เก่าสุด')}${opts(years)}</select></label>
 <label>ถึงปี<select data-k="to">${option('','ล่าสุด')}${opts([...years].reverse())}</select></label>
 </div>
 <div class="rah-controls">
 <label class="rah-wide">${events?'ชื่อรายการหรือผู้ชนะ':'ทีมที่สนใจ'}<input type="search" data-k="team" list="rah-names" placeholder="${events?'เช่น World Cup หรือ Japan':bb?'เช่น Lakers หรือ LAL':wc?'เช่น Brazil':'พิมพ์ชื่อทีม'}" autocomplete="off"></label>
 <datalist id="rah-names">${names.slice(0,500).map(n=>option(label(n))).join('')}</datalist>
 ${events?'<label>ข้อมูลแชมป์<select data-k="champion"><option value="">ทุกรายการ</option><option value="yes">ระบุผู้ชนะแล้ว</option></select></label>':
 '<button type="button" data-k="swap" aria-label="สลับทีม" title="สลับทีม">⇄</button><label class="rah-wide">คู่แข่ง · H2H<input type="search" data-k="opp" list="rah-names" placeholder="ทุกคู่แข่ง" autocomplete="off"></label>'}
 <button type="button" data-k="clear" aria-label="ล้างตัวกรอง">ล้าง</button></div>
 <div class="rah-report" aria-live="polite"></div>
 <div class="rah-bar"><span data-k="size"></span>
 <select data-k="order" aria-label="เรียงวันที่"><option value="new">ใหม่ไปเก่า</option><option value="old">เก่าไปใหม่</option></select>
 <button class="rah-export" data-k="csv" type="button">ดาวน์โหลด CSV</button></div>
 <div data-k="results"></div>
 <div class="rah-pages"><button type="button" data-k="prev">ก่อนหน้า</button><span data-k="page"></span><button type="button" data-k="next">ถัดไป</button></div>
 <div class="rah-credit">${esc(sample.attribution)} · ${license}
 ${mode==='wc'?' · ข้อมูลดัดแปลงเผยแพร่ภายใต้ CC BY-SA 4.0 เช่นเดียวกับต้นฉบับ':''}
 <details><summary>แหล่งข้อมูลและวิธีจัดเตรียม</summary><p>${esc(description)} · ${esc(basis)}</p>
 <p>คัดเลือกคอลัมน์ ตรวจสอบวันที่และรายการซ้ำ จัดเรียงใหม่ และคำนวณสถิติจากผลที่กรอง</p>
 ${docs.map(d=>d.link?link(d.link,d.rows[0]?.[8]&&docs.length>1?d.rows[0][8]:d.provider):'').join(' · ')}</details></div>`
 const el=k=>box.querySelector('[data-k="'+k+'"]')
 const value=k=>el(k)?.value||''
 function scope(r){
  return (!wc||r[8].includes(value('sex')==='W'?"Women's":"Men's"))&&(!shared||!value('feed')||r[9]===value('feed'))
 }
 function competitions(){
  if(!el('comp'))return
  const items=wc||shared?uniq(rows.filter(({r})=>scope(r)).map(({r})=>r[8].split(' · ')[0])):comps
  el('comp').innerHTML=option('','ทุกรายการ')+opts(items)
 }
 competitions()
 if(shared){
  const criteria=new URLSearchParams(location.hash.split('?')[1])
  for(const k of ['team','opp'])if(criteria.has(k))el(k).value=criteria.get(k).slice(0,220)
 }
 let page=0,filtered=[],timer
 function pattern(text){
  const q=clean(text)
  if(!q)return ()=>true
  const exact=names.find(n=>clean(n)===q||search.get(n)===q)
  return exact?n=>n===exact:n=>(search.get(n)||'').includes(q)
 }
 function update(){
  clearTimeout(timer)
  page=0
  const from=value('from'),to=value('to'),comp=value('comp'),a=value('team'),b=value('opp'),q=clean(a),champ=value('champion')
  const isA=pattern(a),isB=pattern(b)
  let summary=''
  const low=from||first,high=to||last
  filtered=rows.filter(({r})=>{
   if(r[0]<low+'-01-01'||r[0]>high+'-12-31')return false
   if(events)return (!comp||r[3]===comp)&&(!champ||r[4])&&(!q||clean([r[2],r[3],r[4]].join(' ')).includes(q))
   return scope(r)&&(!comp||r[8].split(' · ')[0]===comp)&&
    (isA(r[1])&&isB(r[2])||isA(r[2])&&isB(r[1]))
  })
  if(value('order')==='old')filtered.reverse()
  if(low>high)summary='ปีเริ่มต้นต้องไม่เกินปีสิ้นสุด'
  else if(events&&filtered.length)summary=`มีผู้ชนะระบุไว้ ${fmt(filtered.filter(({r})=>r[4]).length)} รายการ`
  else if(filtered.length&&(a||b)){
   const left=new Set(),right=new Set()
   let wins=0,draws=0
   for(const {r} of filtered){
    const forward=isA(r[1])&&isB(r[2])
    const i=forward?1:2,j=3-i
    left.add(r[i]);right.add(r[j])
    if(r[i+2]===r[j+2])draws++
    else if(r[i+2]>r[j+2])wins++
    if(isA(r[j])&&isB(r[i])){left.add(r[j]);right.add(r[i])}
   }
   if(left.size===1&&(!b||right.size===1)){
    summary=`<strong>${b?'H2H · ':''}${esc(label([...left][0]))}${b?' พบ '+esc(label([...right][0])):''}</strong>
     <span>ชนะ ${fmt(wins)}</span>${bb||shared&&!['FB','AF','BS','IH'].includes(sport)?'':`<span>เสมอ ${fmt(draws)}</span>`}<span>แพ้ ${fmt(filtered.length-wins-draws)}</span>`
   }else summary='เลือกชื่อทีมให้เจาะจงเพื่อดูสถิติชนะและแพ้'
  }else if(filtered.length&&!events)summary='เลือกชื่อทีมในตารางเพื่อดูผลงาน หรือกด H2H เพื่อเปรียบเทียบคู่นั้น'
  box.querySelector('.rah-report').innerHTML=summary
  el('size').textContent=fmt(filtered.length)+' '+unit
  el('csv').disabled=!filtered.length
  paint()
 }
 function paint(){
  const start=page*pageSize,limit=Math.max(1,Math.ceil(filtered.length/pageSize))
  const body=filtered.slice(start,start+pageSize).map(({r},offset)=>{
   const i=start+offset
   if(events)return `<div class="rah-event"><span>${date(r[0])}${r[1]?`<small>ถึง ${date(r[1])}</small>`:''}</span>
    <div><b>${esc(r[2])}</b><small>${esc(r[3])}</small></div>
    <div>${r[4]?`<button type="button" data-winner="${i}">${esc(r[4])}</button>`:'—'}</div>
    ${/^Q\d+$/.test(r[5])?link('https://www.wikidata.org/wiki/'+r[5],r[5]):''}</div>`
   if(shared){
    const [k,y]=r[7].split('/'),to=(...a)=>'#'+a.map(encodeURIComponent).join('/')
    const score='/sports-center.html?'+new URLSearchParams({sport,day:r[0],game:r[7]})
    return `<div class="rah-game"><div class="rah-match"><time>${date(r[0])}</time><small><a href="${to('competition',k,y)}">${esc(r[8])}</a> · ${esc(r[9])}</small></div>
     <a href="${to('team',k,y,r[1])}">${esc(r[1])}</a>
     <a href="${esc(score)}" aria-label="รายละเอียด ${esc(r[1])} พบ ${esc(r[2])}"><strong>${esc(r[3])} – ${esc(r[4])}</strong></a>
     <a href="${to('team',k,y,r[2])}">${esc(r[2])}</a>
     <a class="rah-pair" href="${to('h2h',k,y,r[1],r[2])}">H2H</a></div>`
   }
   const team=j=>`<button type="button" data-pick="${i}" data-side="${j}" class="${r[j+2]>r[5-j]?'rah-won':''}">${esc(label(r[j]))}</button>`
   return `<div class="rah-game"><div class="rah-match"><time>${date(r[0])}</time><small>${esc(r[8])}</small></div>
    ${team(1)}<strong>${r[3]} – ${r[4]}${Number.isInteger(r[5])?`<small>ครึ่งแรก ${r[5]}–${r[6]}</small>`:''}</strong>${team(2)}
    <button type="button" data-pair="${i}" aria-label="H2H ${esc(r[1])} พบ ${esc(r[2])}">H2H</button></div>`
  }).join('')
  el('results').innerHTML=body?(events?'<div class="rah-event rah-head"><span>วันเริ่ม</span><span>การแข่งขัน</span><span>ผู้ชนะ</span><span>อ้างอิง</span></div>':'')+body:'<p class="rah-empty">ไม่พบข้อมูลที่ตรงกัน ลองเปลี่ยนช่วงปีหรือคำค้น</p>'
  el('prev').disabled=!page
  el('next').disabled=page>=limit-1
  el('page').textContent='หน้า '+fmt(page+1)+' / '+fmt(limit)
 }
 function top(){box.querySelector('.rah-report').scrollIntoView({block:'nearest'})}
 el('results').onclick=e=>{
  const btn=e.target.closest('button')
  if(!btn)return
  const {pick,side,pair,winner}=btn.dataset
  if(winner!==undefined)el('team').value=filtered[winner].r[4]
  else{
   const r=filtered[pair??pick].r
   el('team').value=label(r[side||1]);el('opp').value=pair!==undefined?label(r[2]):''
  }
  update();top()
 }
 el('prev').onclick=()=>{if(page){page--;paint();top()}}
 el('next').onclick=()=>{if((page+1)*pageSize<filtered.length){page++;paint();top()}}
 if(el('swap'))el('swap').onclick=()=>{
  const a=value('team');el('team').value=value('opp');el('opp').value=a;update()
 }
 el('clear').onclick=()=>{
  box.querySelectorAll('input').forEach(i=>i.value='')
  box.querySelectorAll('select').forEach(i=>i.selectedIndex=0)
  competitions();update()
 }
 box.querySelectorAll('select').forEach(i=>i.onchange=()=>{
  if(['feed','sex'].includes(i.dataset.k))competitions()
  update()
 })
 box.querySelectorAll('input').forEach(i=>i.oninput=()=>{clearTimeout(timer);timer=setTimeout(update,130)})
 if(names.length>500)for(const key of ['team','opp']){
  el(key)?.addEventListener('input',e=>{
   const match=clean(e.target.value)
   box.querySelector('#rah-names').innerHTML=names.filter(n=>search.get(n).includes(match)).slice(0,150).map(n=>option(label(n))).join('')
  })
 }
 el('csv').onclick=()=>{
  update()
  if(!filtered.length)return
  const heads=events?['วันเริ่ม','วันสุดท้าย','รายการ','ชุดการแข่งขัน','ผู้ชนะ','Wikidata']:
    ['วันแข่ง','ทีม A','ทีม B','ผล A','ผล B','ครึ่งแรก A','ครึ่งแรก B','รหัสนัด','รายการ']
  const data=[[...heads,'ปฏิทิน','ผู้ให้ข้อมูล','เครดิต','ที่มา','สัญญาอนุญาต','เงื่อนไข','การจัดเตรียม']]
  for(const {r,d} of filtered)data.push([...r.slice(0,heads.length),basis,shared?r[9]:d.provider,d.attribution,d.link||'',d.license,d.terms||'',d.modifications||'Filtered results'])
  window.saveRows('Rallybook-history-'+mode,data,'csv')
 }
 update()
}
async function render(target,sport){
 if(!Object.hasOwn(sports,sport))throw Error('Invalid sport')
 const root=document.createElement('section')
 root.className='rah'
 target.replaceChildren(root)
 root.innerHTML='<p>กำลังเปิดคลังประวัติ…</p>'
 try{
  const index=await read(base+'sources.json').catch(()=>({sources:[]}))
  const list=sets(sport,index)
  if(!list.length)throw Error()
  root.innerHTML=`<div class="rah-intro"><h2>คลังประวัติทั่วโลก</h2><span>รายนัด · ลีก · ทีม</span></div>
   <div class="rah-tabs">${list.map((x,i)=>`<button type="button" data-set="${i}">${esc(x.name)}</button>`).join('')}</div>
   <div class="rah-box"></div>`
  const body=root.querySelector('.rah-box')
  let ticket=0
  async function show(index){
   const task=++ticket
   root.querySelectorAll('[data-set]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.set===index)))
   body.innerHTML='<p>กำลังโหลดข้อมูล…</p>'
   try{
    const docs=await fetchSet(list[index],sport)
    if(task!==ticket)return
    if(!docs.some(d=>d.rows.length)){
     body.innerHTML='<p>ยังไม่มีผลจบการแข่งขันที่ยืนยันแล้วในชุดนี้</p>'
     return
    }
    const panel=document.createElement("div")
    body.replaceChildren(panel)
    display(panel,list[index],docs,sport)
   }catch{
    if(task===ticket)body.innerHTML='<p role="alert">โหลดชุดข้อมูลไม่ได้ กรุณาเลือกหัวข้ออีกครั้ง</p>'
   }
  }
  root.querySelectorAll('[data-set]').forEach(b=>b.onclick=()=>show(+b.dataset.set))
  await show(0)
 }catch{
  root.innerHTML='<p role="alert">เปิดคลังประวัติไม่ได้ <button type="button">ลองอีกครั้ง</button></p>'
  root.querySelector('button').onclick=()=>render(target,sport)
 }
}
window.rbHistory={render}
})()
