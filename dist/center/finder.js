// Find teams and competitions in the selected sport without leaving the view.
;(()=>{
 'use strict'
 const shell=document.createElement('div')
 shell.className='rb-finder'
 shell.innerHTML=`<div class="rb-findbox"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
 <input type="search" autocomplete="off" aria-label="ค้นหาทีม ลีก หรือประเทศ" placeholder="ค้นหาทีม ลีก หรือประเทศใน${sports[sport]}" aria-controls="rb-matches" aria-expanded="false">
 <button type="button" id="rb-stars" aria-pressed="false" title="ทีมและลีกที่บันทึกในอุปกรณ์นี้">☆ รายการโปรด</button></div>
 <div id="rb-matches" hidden></div>`
 $('#sectionPaths').before(shell)
 const input=shell.querySelector('input'),panel=$('#rb-matches'),star=$('#rb-stars')
 const key='rallybook.favorites.v1.'+sport
 const norm=x=>String(x||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f.\s'’-]/gu,'')
 const aliases={
  premierleague:'พรีเมียร์ลีก epl',laliga:'ลาลีกา',seriea:'เซเรียอา กัลโช่',bundesliga:'บุนเดสลีกา',ligue1:'ลีกเอิง',
  nba:'เอ็นบีเอ',wnba:'ดับเบิลยูเอ็นบีเอ',superlega:'ซูเปอร์ลีกา',vnl:'เนชันส์ลีก',ncaa:'เอ็นซีเอเอ',
  manunited:'แมนยู แมนเชสเตอร์ยูไนเต็ด Manchester United MUFC',mancity:'แมนซิตี้ แมนเชสเตอร์ซิตี้ Manchester City',
  liverpool:'ลิเวอร์พูล',arsenal:'อาร์เซนอล อาร์เซน่อล',chelsea:'เชลซี',realmadrid:'เรอัลมาดริด',barcelona:'บาร์เซโลนา บาร์เซโลน่า',tottenham:'สเปอร์ส',
  losangeleslakers:'แอลเอเลเกอร์ส LA Lakers',goldenstatewarriors:'โกลเดนสเตต วอร์ริเออร์ส',bostonceltics:'บอสตันเซลติกส์',
  sirperugia:'เปรูจา',allianzmilano:'มิลาน',modenavolley:'โมเดนา',thailand:'ไทย ทีมชาติไทย'
 }
 window.rbNameAlias=value=>aliases[norm(value)]||''
 function older(){
  try{const list=JSON.parse(localStorage.getItem(key)||'[]');if(Array.isArray(list))return list.filter(x=>typeof x==='string')}catch{}
  return []
 }
 let favorites=new Set(older()),only=false,choices=null,seq=0,visible=[]
 const make=(name,context,href,kind,code)=>{
  const id=JSON.stringify([code,kind,kind==='team'?name:''])
  const n=norm(name)
  return {name,context,href,kind,id,search:norm([n,aliases[n],aliases[norm(code)],context,code].filter(Boolean).join(' '))}
 }
 async function load(){
  if(choices)return choices
  const cat=await rbArchive.catalog(sport),out=[]
  Object.assign(country,cat.countryLabels)
  for(const r of cat.registry){
   if(r.code)continue
   const cn=country[r.country]||r.country
   const href='#catalog/'+encodeURIComponent(r.country)+'?ref='+encodeURIComponent(sport+'-'+r.id)
   out.push(make(r.name,[cn,r.federation,r.gender==='Women'?'หญิง':r.gender==='Men'?'ชาย':'','เฉพาะทะเบียน',r.country!==cn?r.country:''].filter(Boolean).join(' · '),href,'league',r.id))
  }
  for(const [code,l] of Object.entries(cat.leagues)){
   const cn=country[l.country]||l.country
   const label=[cn,l.federation,l.gender==='Women'?'หญิง':l.gender==='Men'?'ชาย':'',l.country!==cn?l.country:''].filter(Boolean).join(' · ')
   out.push(make(l.name,label,'#competition/'+code,'league',code))
   const seen=new Set()
   const seasons=Object.entries(l.seasons).sort((a,b)=>b[1].first.localeCompare(a[1].first))
   for(const [y,st] of seasons)for(const t of st.teams){
    if(seen.has(t))continue
    seen.add(t)
    out.push(make(t,l.name+' · '+label,'#team/'+code+'/'+y+'/'+encodeURIComponent(t),'team',code))
   }
  }
  return choices=out
 }
 window.addEventListener('rb-data-update',()=>{choices=null;seq++})
 function close(){seq++;input.setAttribute('aria-expanded','false');panel.hidden=true;only=false;star.setAttribute('aria-pressed','false')}
 async function draw(){
  const turn=++seq
  panel.hidden=false
  star.setAttribute('aria-pressed',String(only));input.setAttribute('aria-expanded','true')
  if(!choices)panel.textContent='กำลังค้นหา…'
  try{
   const list=await load()
   if(turn!==seq)return
   const q=norm(input.value)
   const result=list.filter(m=>(!only||favorites.has(m.id))&&(!q||m.search.includes(q)))
   const weight=m=>favorites.has(m.id)*10+Number(q&&m.search.startsWith(q)||false)*4+Number(m.kind==='league')
   visible=result.sort((a,b)=>weight(b)-weight(a)).slice(0,only?120:12)
   panel.innerHTML=`<div class="rb-find-title"><b>${only?'รายการโปรดในอุปกรณ์นี้':sports[sport]+' · ทีมและรายการแข่งขัน'}</b><button type="button" aria-label="ปิดผลค้นหา" data-hide>×</button></div>`+
    visible.map((m,i)=>`<div class="rb-find-item"><a href="${esc(m.href)}"><strong>${esc(m.name)}</strong><small>${m.kind==='team'?'ทีม':'รายการ'} · ${esc(m.context)}</small></a><button type="button" data-star="${i}" aria-label="${favorites.has(m.id)?'นำออกจากรายการโปรด':'เพิ่มในรายการโปรด'} ${esc(m.name)}" aria-pressed="${favorites.has(m.id)}">${favorites.has(m.id)?'★':'☆'}</button></div>`).join('')+
    (result.length?'':only?'กด ☆ ข้างชื่อทีม หรือลีกในผลค้นหาเพื่อเก็บไว้ที่นี่':'ไม่พบทีม หรือลีกที่ตรงกับคำค้น')+
    '<a href="#catalog" class="rb-browse">เลือกจากประเทศ ลีก และถ้วยทั้งหมด ›</a>'
  }catch{if(turn===seq)panel.textContent='ยังโหลดข้อมูลไม่ได้ ลองค้นหาอีกครั้ง'}
 }
 input.addEventListener('focus',()=>{only=false;draw()})
 input.addEventListener('input',()=>{only=false;draw()})
 star.onclick=()=>{if(only&&!panel.hidden)return close();only=true;input.value='';draw()}
 shell.addEventListener('keydown',e=>{
  if(e.key==='Escape')close()
  if(e.key==='ArrowDown'&&e.target===input){e.preventDefault();panel.querySelector('a')?.focus()}
  if(e.key==='Enter'&&e.target===input&&!panel.hidden){e.preventDefault();panel.querySelector('.rb-find-item a')?.click()}
 })
 panel.onclick=e=>{
  const pin=e.target.closest('[data-star]')
  if(!pin){if(e.target.closest('a,[data-hide]'))close();return}
  const m=visible[Number(pin.dataset.star)]
  if(!m)return
  const next=new Set(older())
  if(next.has(m.id))next.delete(m.id);else next.add(m.id)
  try{localStorage.setItem(key,JSON.stringify([...next]));favorites=next;window.dispatchEvent(new Event('rb-favorites'));draw()}catch{panel.textContent='บันทึกรายการโปรดไม่ได้ โปรดตรวจสิทธิ์พื้นที่เก็บข้อมูล'}
 }
 document.addEventListener('pointerdown',e=>{if(!shell.contains(e.target))close()})
 shell.addEventListener('focusout',e=>{if(e.relatedTarget&&!shell.contains(e.relatedTarget))close()})
 window.addEventListener('hashchange',close)
 window.addEventListener('rb-favorites',()=>{favorites=new Set(older())})
})()
