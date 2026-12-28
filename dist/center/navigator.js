// Shared navigation, with one lazy sport-specific search index at a time.
;(()=>{
'use strict'
const sports={FB:'ฟุตบอล',TN:'เทนนิส',BB:'บาสเกตบอล',VB:'วอลเลย์บอล',BD:'แบดมินตัน',BV:'วอลเลย์บอลชายหาด',BS:'เบสบอล',IH:'ฮอกกี้น้ำแข็ง',AF:'อเมริกันฟุตบอล',TT:'เทเบิลเทนนิส',FS:'ฟุตซอล',SN:'สนุกเกอร์',CH:'หมากรุก',MMA:'MMA',BOX:'มวยสากล',MT:'มวยไทย',HB:'แฮนด์บอล',RG:'รักบี้',CR:'คริกเก็ต'}
const categories=[
 ['overview','ภาพรวม','M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'],
 ['timeline','รายวัน','M3 6h18v15H3z M7 3v5m10-5v5M3 11h18M8 15h2m4 0h2'],
 ['seasons','ลีกและถ้วย','M7 3h10v6a5 5 0 0 1-10 0z M7 5H3v2a5 5 0 0 0 5 5m9-7h4v2a5 5 0 0 1-5 5m-4 2v5m-5 2h10'],
 ['teams','ทีม','M10 11a4 4 0 1 0 0-8 4 4 0 1 0 0 8M2 21a8 7 0 0 1 16 0m-1-17a4 4 0 0 1 0 7m1 4q4 1 4 6'],
 ['athletes','นักกีฬา','M12 11a4 4 0 1 0 0-8 4 4 0 1 0 0 8M4 21a8 7 0 1 1 16 0'],
 ['duel','วิเคราะห์ H2H','M3 3v18h18M7 15l4-6 4 4 6-9'],
 ['world','อันดับโลก','M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M2 12h20M12 2q-8 10 0 20 8-10 0-20'],
 ['odds','ราคา','M5 19L19 5M6 10a3 3 0 1 0 0-6 3 3 0 1 0 0 6M18 20a3 3 0 1 0 0-6 3 3 0 1 0 0 6']
]
const topics={overview:['overview','watch'],timeline:['timeline','fixtures','live','results','pending'],seasons:['seasons','calendar'],teams:[],athletes:['athletes'],duel:['duel'],world:['world'],odds:['odds','tracked']}
const other={watch:'ติดตาม',fixtures:'โปรแกรมล่วงหน้า',calendar:'ปฏิทินทัวร์นาเมนต์',live:'กำลังแข่ง',results:'ผลล่าสุด',pending:'รอยืนยัน',tracked:'บันทึกราคา'}
const legacy={overview:'overview',quality:'overview',database:'seasons',day:'timeline',next:'timeline',archive:'timeline',catalog:'seasons',competition:'seasons',standings:'seasons',league:'seasons',team:'teams',players:'athletes',research:'duel',h2h:'duel',odds:'odds',saved:'odds'}
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const fold=v=>String(v||'').normalize('NFD').toLowerCase().replace(/[\u0300-\u036f]/gu,'').replace(/[^\p{L}\p{N}\p{M}]/gu,'')
const path=(hub,code,params={})=>'/sports-center.html?'+new URLSearchParams(Object.entries({hub,sport:code,...params}).filter(([,v])=>v!=null&&v!==''))
const icon=d=>`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`
const $=s=>document.getElementById(s)
const portal=$('rb-navigator')
if(!portal)return
const shared=portal.dataset.shell==='program',extra=portal.dataset.shell==='extra',ajax=shared?' data-nav':''
const menu=categories.map(([k,v])=>[k,v]).concat(Object.entries(other))
portal.innerHTML=`<div class="rn-query">
  <select id="rn-sport" aria-label="เลือกกีฬาสำหรับค้นหา">${Object.entries(sports).map(([k,title])=>`<option value="${k}">${title}</option>`).join('')}</select>
  ${icon('M10 18a8 8 0 1 0 0-16 8 8 0 1 0 0 16m6-2 6 6')}
  <input type="search" id="rn-search" aria-label="ค้นหาข้ามหัวข้อในกีฬา" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="rn-found" autocomplete="off" maxlength="110" placeholder="ค้นหาประเทศ ลีก ทีม นักกีฬา หรือเมนู">
  <button id="rn-close" hidden type="button" aria-label="ปิดผลค้นหา">×</button>
  <div id="rn-panel" hidden><p id="rn-status" role="status"></p><div id="rn-found" role="listbox" aria-label="ผลค้นหา"></div></div>
</div><nav class="rn-main" aria-label="หมวดหลักของกีฬา"></nav>`
const input=$('rn-search'),scope=$('rn-sport'),panel=$('rn-panel'),results=$('rn-found'),status=$('rn-status'),close=$('rn-close')
let context='',day='',timer,serial=0,highlight=-1,currentPage='',entryCache=null

function update(options={}){
 const p=new URLSearchParams(location.search)
 const hub=p.get('hub')||document.body.dataset.hub||'fixtures'
 const raw=options.sport||p.get('sport')||(shared&&hub==='world'?'CH':shared&&['athletes','duel'].includes(hub)?'FB':'')
 const code=Object.hasOwn(sports,raw)?raw:''
 const next=location.pathname+location.search+location.hash
 if(context!==code||next!==currentPage){
  if(context!==code||!currentPage)scope.value=code||'FB'
  currentPage=next;context=code;hide(true)
 }
 day=options.day||p.get('day')||p.get('carryDay')||''
 const active=shared?(hub==='duel'&&(p.get('panel')==='teams'||p.has('a')&&p.get('panel')!=='analysis')&&!p.has('b')?'teams':Object.keys(topics).find(k=>topics[k].includes(hub))):legacy[options.view||location.hash.slice(1).split(/[/?]/)[0]||'day']
 const links={}
 const tabs=$('tabs')
 if(shared&&tabs){
  // Keep the application's hrefs with date, competition and other context intact.
  for(const a of tabs.querySelectorAll('a')){
   if(a.hasAttribute('data-rn-compare'))continue
   const key=new URL(a.href).searchParams.get('hub')
   if(key)links[key]=a.getAttribute('href')
   a.hidden=!!key&&(!topics[active]?.includes(key)||topics[active].length===1)
   if(key==='timeline')a.textContent='ไทม์ไลน์'
   if(!key&&a.textContent.includes('ศูนย์กีฬา'))a.textContent='รายละเอียดเฉพาะกีฬา'
  }
  tabs.classList.add('rn-sub')
 }else if(extra&&tabs){
  for(const a of tabs.querySelectorAll('a')){
   const key=a.hash.slice(1).split('?')[0]
   if(key==='players')a.textContent='รายชื่อประจำทีม'
   else if(key==='overview')a.textContent='สรุปรายการ'
   else if(key==='team')a.textContent='ประวัติรายทีม / รายบุคคล'
   else if(key==='odds')a.textContent='ตลาดราคา'
  }
  tabs.classList.add('rn-sub')
 }
 function dest(k){
  const key=k==='teams'?'duel':k
  if(shared&&links[key]){
   const u=new URL(links[key],location.href)
   if(k==='teams'){
    u.searchParams.set('panel','teams')
    for(const field of ['b','bid','page'])u.searchParams.delete(field)
   }else if(k==='duel')u.searchParams.set('panel','analysis')
   else u.searchParams.delete('panel')
   return u.pathname+u.search
  }
  return path(key,code,{day:['timeline','overview'].includes(key)?day:'',panel:k==='teams'?'teams':''})
 }
 if(shared&&active==='teams'&&$('heading')){
  const title='ผลงานทีม / ผู้แข่งขัน · '+sports[code]
  const form=document.querySelector('#results form.px-filters')
  if(form&&form.querySelector('[name=b]')){
   $('heading').textContent=title
   document.title=title+' · Rallybook'
   $('time').textContent='เลือกชื่อเพื่อดูโปรแกรมและผลย้อนหลัง'
   form.querySelector('[name=b]').closest('label').hidden=true
   form.querySelector('[name=a]').closest('label').firstChild.textContent='ทีม / ผู้แข่งขัน'
   form.querySelector('[type=submit]').textContent='ดูผลงาน'
   for(const a of document.querySelectorAll('#results .px-grid a, #sports a, #results form a')){
    const u=new URL(a.href)
    if(u.searchParams.get('hub')==='duel'&&!u.searchParams.get('b')){u.searchParams.set('panel','teams');a.href=u.href}
   }
  }
 }
 if(shared&&active==='teams'&&$('tabs')&&!$('tabs').querySelector('[data-rn-compare]')){
  $('tabs').insertAdjacentHTML('afterbegin','<a data-nav data-rn-compare href="'+esc(dest('duel'))+'">เลือกคู่แข่งเพื่อเทียบ H2H →</a>')
 }
 const html=categories.map(([k,v,d])=>`<a${ajax} href="${esc(dest(k))}"${k===active?' aria-current="page"':''}>${icon(d)}<span>${k==='teams'&&['TN','BD','SN','CH','TT','BOX','MT','MMA'].includes(code)?'ผู้แข่งขัน':v}</span></a>`).join('')
 if(!shared){
  let detail=portal.querySelector('.rn-daily')
  if(!detail){detail=document.createElement('nav');detail.className='rn-daily';detail.setAttribute('aria-label','วิเคราะห์รายวัน');portal.append(detail)}
  detail.hidden=active!=='timeline'||!code
  if(!detail.hidden){
   detail.innerHTML=[['cal','ปฏิทิน'],['leagues','เลือกหลายลีก'],['time','ไทม์ไลน์'],['graphs','กราฟติดตาม'],['quality','ตรวจข้อมูล']].map(([k,title])=>`<a href="${esc(path('timeline',code,{day,...(k==='cal'?{cal:'1'}:{daily:k})}))}">${title}</a>`).join('')
  }
 }
 const nav=portal.querySelector('.rn-main')
 if(nav.dataset.markup!==html){nav.innerHTML=html;nav.dataset.markup=html}
}
function hide(clear){
 serial++;clearTimeout(timer);panel.hidden=close.hidden=true
 input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant')
 results.replaceChildren();highlight=-1
 if(clear)input.value=''
}
async function packet(url,signal){
 const res=await fetch('/api/data/center/data/'+url+'.json.gz',{signal,cache:'no-cache'})
 if(!res.ok)throw Error('Data unavailable')
 const bytes=new Uint8Array(await res.arrayBuffer())
 return bytes[0]===31&&bytes[1]===139?new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
}
const indexed=(type,title,detail,params,alias='')=>({type,title,detail,params,key:fold(title),alias:fold(alias)})
async function index(code,kind,signal){
 if(kind==='players'){
  const {people}=await packet('athletes/'+code,signal)
  return people.map(r=>indexed('นักกีฬา',r.n,r.t||r.fed||r.c||r.k,{player:r.n,team:r.t,athlete:r.k},r.alias))
 }
 const {teams,editions,keys=[],aliases={},labels=[]}=await packet('tour/meet-'+code,signal)
 const leagues=new Map(),countries=new Set()
 for(const [,division,country,name,,,gender] of editions){
  if(country)countries.add(country)
  const group=({men:'ชาย',women:'หญิง',mixed:'ผสม',male:'ชาย',female:'หญิง'})[String(gender).toLowerCase()]||''
  if(!leagues.has(division))leagues.set(division,indexed('ลีก / ถ้วย',name,[country,group].filter(Boolean).join(' · '),{division},country+' '+name))
 }
 return [...Array.from(countries,c=>indexed('ประเทศ',c,'ลีกและฤดูกาล',{country:c})),...leagues.values(),...teams.map((a,i)=>{
  const ed=editions[labels[i]]
  const detail=keys[i]?.startsWith('fide-')?'FIDE '+keys[i].slice(5):ed?[ed[2],ed[3]].filter(Boolean).join(' · '):'ผลงานและสถิติ'
  return indexed('ทีม / ผู้แข่งขัน',a,detail,{a,aid:keys[i],panel:'teams'},(aliases[i]||[]).join(' '))
 })]
}
function collect(code){
 if(entryCache?.code===code)return entryCache
 entryCache?.controller.abort()
 const controller=new AbortController()
 const cache={code,controller,parts:[],failed:0}
 cache.jobs=['teams','players'].map(kind=>index(code,kind,controller.signal).then(rows=>{cache.parts.push(rows)},()=>{cache.failed++}))
 return entryCache=cache
}
function render(list,message){
 const active=results.children[highlight]?.getAttribute('href')
 results.innerHTML=list.map(({type,title,detail,url},i)=>`<a${ajax} href="${esc(url)}" id="rn-option-${i}" role="option" aria-selected="false" tabindex="-1"><small>${esc(type)}</small><b>${esc(title)}</b><span>${esc(detail)}</span></a>`).join('')
 status.textContent=message
 highlight=-1;input.removeAttribute('aria-activedescendant')
 if(active)setActive([...results.children].findIndex(a=>a.getAttribute('href')===active))
}
function setActive(i){
 if(highlight>=0)results.children[highlight]?.setAttribute('aria-selected','false')
 const link=results.children[i]
 if(!link)return
 highlight=i;link.setAttribute('aria-selected','true')
 input.setAttribute('aria-activedescendant',link.id)
 link.scrollIntoView({block:'nearest'})
}

function search(){
 const request=++serial
 clearTimeout(timer)
 const code=scope.value,term=input.value.trim(),query=fold(term)
 if(!Object.hasOwn(sports,code))return hide()
 panel.hidden=close.hidden=false
 input.setAttribute('aria-expanded','true')
 const shortcuts=menu.filter(([k,v])=>fold(k+v).includes(query)).map(([k,title])=>({type:'เมนู',title,detail:sports[code],url:path(k==='teams'?'duel':k,code,{day:['timeline','overview'].includes(k)?day:'',panel:k==='teams'?'teams':''})}))
 if(query.length<2){
  render(shortcuts,'ค้นหาใน'+sports[code]+' · พิมพ์อย่างน้อย 2 ตัวอักษรเพื่อค้นข้อมูล')
  return
 }
 const local=['timeline','odds'].map((k,i)=>({type:i?'ราคา':'รายวัน',title:term,detail:'กรองใน'+sports[code],url:path(k,code,{day:i?'':day,q:term})}))
 render(shortcuts.concat(local),'กำลังค้นหาใน'+sports[code]+'…')
 timer=setTimeout(()=>{
  const cache=collect(code)
  let remaining=cache.jobs.length
  function draw(){
   if(request!==serial)return
   const matches=new Map()
   let total=0
   for(const part of cache.parts)for(const r of part){
    const score=r.key===query?0:r.key.startsWith(query)?1:r.key.includes(query)?2:r.alias.includes(query)?3:4
    if(score===4)continue
    total++
    if(!matches.has(r.type))matches.set(r.type,[])
    const group=matches.get(r.type)
    if(group.length>=6&&score>=group.at(-1).score)continue
    const hub=r.params.a?'duel':r.params.player?'athletes':'seasons'
    group.push({...r,score,url:path(hub,code,r.params)})
    group.sort((a,b)=>a.score-b.score)
    if(group.length>6)group.pop()
   }
   const top=[...matches.values()].flat().sort((a,b)=>a.score-b.score)
   const label=remaining?' · กำลังค้นหาเพิ่มเติม…':cache.failed?' · โหลดข้อมูลบางส่วนไม่สำเร็จ':''
   render(top.concat(shortcuts,local),sports[code]+' · '+(total?'แสดง '+top.length+' จาก '+total.toLocaleString('th-TH')+' รายการ':'ไม่พบข้อมูลตรงชื่อ')+label)
  }
  cache.jobs.forEach(job=>job.then(()=>{remaining--;draw();if(!remaining&&cache.failed&&entryCache===cache)entryCache=null}))
 },260)
}
input.addEventListener('focus',search)
input.addEventListener('click',()=>{if(panel.hidden)search()})
input.addEventListener('input',search)
scope.addEventListener('change',()=>{input.focus();search()})
close.addEventListener('click',()=>{input.focus();hide(true)})
input.addEventListener('keydown',event=>{
 if(event.isComposing)return
 const count=results.children.length
 if(event.key==='Escape'){event.preventDefault();hide();return}
 if(event.key==='Enter'&&count){event.preventDefault();results.children[Math.max(0,highlight)].click();return}
 if(!['ArrowUp','ArrowDown'].includes(event.key))return
 event.preventDefault()
 if(panel.hidden)search()
 const n=results.children.length
 if(n)setActive(highlight<0?(event.key==='ArrowDown'?0:n-1):(highlight+(event.key==='ArrowDown'?1:-1)+n)%n)
})
document.addEventListener('pointerdown',event=>{if(!panel.hidden&&!portal.contains(event.target))hide()})
document.addEventListener('focusin',event=>{if(!panel.hidden&&!portal.querySelector('.rn-query').contains(event.target))hide()})
portal.addEventListener('click',event=>{if(event.target.closest('a'))hide(true)})
if(!shared&&!extra)document.addEventListener('DOMContentLoaded',()=>{
 const classic=document.querySelector('.rb-finder')
 if(!classic)return
 const tools=document.createElement('details')
 tools.className='rn-classic'
 tools.innerHTML='<summary>รายการโปรดและค้นหาในศูนย์กีฬา</summary>'
 classic.before(tools)
 tools.append(classic)
})
window.rbNavigator={update}
update()
})()
