// Provider standings are a regular-season snapshot, never a pre-match rank.
;(()=>{
 'use strict'
 const paths={BSMLB:'baseball/mlb',IHNHL:'hockey/nhl',AFNFL:'football/nfl'}
 const provider=(code,season)=>Object.hasOwn(paths,code)&&season?.sourceTable==='ESPN'?'ESPN':code.startsWith('IH')&&season?.sourceTable==='AiScore'?'AiScore':''
 const stamp=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'})
 const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 async function read(){
  const response=await fetch('/api/data/center-feeds/tables.json.gz',{cache:'no-cache',signal:AbortSignal.timeout(10000)})
  if(!response.ok)throw Error('Standings unavailable')
  const raw=new Uint8Array(await response.arrayBuffer())
  const result=raw[0]===31&&raw[1]===139?await new Response(new Response(raw).body.pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(raw))
  if(result?.version!==1||!result.tables)throw Error('Invalid archive')
  return result.tables
 }
 function columns(code){
  const nhl=code==='IHNHL',mlb=code==='BSMLB'
  const score=nhl?'ประตู':mlb?'รัน':'แต้ม'
  return [['seed','Seed'],['team','ทีม'],['played','แข่ง'],['w','ชนะ'],['l','แพ้'],
   ...(nhl?[['otl','แพ้ OT'],['points','คะแนน']]:[...(mlb?[]:[['ties','เสมอ']]),['pct','PCT']]),
   ['scored',score+'ได้'],['allowed',score+'เสีย'],['Home','เหย้า'],['Road','เยือน'],['streak','ต่อเนื่อง']]
 }
 function international(box,{code,year,label,league,table,teams,lookup,teamLink,downloads,save,search}){
  const back='<a href="#league/'+code+'/'+year+'?view=table">ดูตารางคำนวณจากผลในคลัง</a>'
  const valid=n=>Number.isSafeInteger(n)&&n>=0
  const exact=new Set(teams)
  const matches=table?.provider==='AiScore'&&String(table.season)===year&&table.competition===league.name&&
   (table.country===league.country||table.country==='International'&&league.country==='World')&&table.gender===league.gender&&
   /^https:\/\/www\.aiscore\.com\/ice-hockey\/[A-Za-z0-9_/-]+$/.test(table.source)&&
   Number.isFinite(Date.parse(table.checkedAt))&&Array.isArray(table.groups)&&table.groups.length&&
   table.groups.every(g=>g.division&&Array.isArray(g.rows)&&g.rows.length&&
    new Set(g.rows.map(r=>r.team)).size===g.rows.length&&g.rows.every(r=>exact.has(r.team)&&r.id&&
     [r.seed,r.played,r.w,r.l,r.scored,r.allowed,r.points].every(valid)&&r.seed>0&&r.w+r.l===r.played))
  if(!matches){
   box.innerHTML='<div class="empty">ยังยืนยันตาราง AiScore และทีมในฤดูกาลนี้ไม่ได้<p>'+back+'</p></div>'
   return
  }
  const checked=Date.parse(table.checkedAt),stale=Date.now()-checked>3*3600000
  box.innerHTML=`<section class="card rb-src">
   <div class="rb-src-title"><strong>${escape(league.name)} · ${escape(label)}</strong><span class="${stale?'rb-src-old':''}">${stale?'ข้อมูลเกิน 3 ชั่วโมง':'เวลาที่บันทึก'} · ${stamp.format(checked)} น. เวลาไทย</span></div>
   <p>อันดับในกลุ่มจาก <a href="${escape(table.source)}" rel="noopener" target="_blank">AiScore</a> · ผลชนะและแพ้รวมช่วงต่อเวลา</p>
   <p>อันดับก่อนแข่งในประวัติทีมคำนวณจากผลย้อนหลัง</p>
   <div class="rb-src-controls"><select aria-label="เลือกกลุ่ม"><option value="">ทุกกลุ่ม</option>${table.groups.map(g=>'<option>'+escape(g.division)+'</option>').join('')}</select>${downloads()}</div>
  </section><div class="rb-src-list"></div>`
  const select=box.querySelector('select')
  const fields=[['seed','อันดับ'],['team','ทีม'],['played','แข่ง'],['w','ชนะ'],['l','แพ้'],['scored','ประตูได้'],['allowed','ประตูเสีย'],['points','คะแนน']]
  function draw(){
   const text=lookup(search.value)
   const out=[['รายการ','ฤดูกาล','กลุ่ม',...fields.map(([,s])=>s),'ผู้ให้ข้อมูล','เวลาที่บันทึก UTC','ที่มา']]
   box.querySelector('.rb-src-list').innerHTML=table.groups.map(g=>{
    if(select.value&&select.value!==g.division)return ''
    const rows=g.rows.filter(r=>!text||lookup(r.team+' '+g.division).includes(text)).sort((a,b)=>a.seed-b.seed)
    if(!rows.length)return ''
    const content=rows.map(r=>{
     out.push([league.name,label,g.division,...fields.map(([k])=>r[k]),'AiScore',table.checkedAt,table.source])
     return '<tr>'+fields.map(([k])=>'<td class="f-'+(k==='points'?'pts':k)+'">'+(k==='team'?teamLink(r.team,year):escape(r[k]))+'</td>').join('')+'</tr>'
    }).join('')
    return `<section class="card rb-src-group"><h3>${escape(g.division)} <small>${rows.length} ทีม</small></h3>
     <div class="scroller" tabindex="0" role="region" aria-label="${escape(g.division)}"><table class="ladder"><thead><tr>${fields.map(([,t])=>'<th scope="col">'+escape(t)+'</th>').join('')}</tr></thead><tbody>${content}</tbody></table></div></section>`
   }).join('')||'<div class="empty">ไม่พบทีมในกลุ่มที่เลือก</div>'
   box.querySelectorAll('[data-out]').forEach(b=>b.disabled=out.length<2)
   save(out)
  }
  search.oninput=select.onchange=draw
  draw()
 }
 async function mount(box,settings){
  const {code,year,label,years,teams,clubs,lookup,teamLink,downloads,save,search}=settings
  if(provider(code,settings.league.seasons[year])==='AiScore')return international(box,settings)
  const mlb=code==='BSMLB',nhl=code==='IHNHL'
  const conference=mlb?'ลีก':'คอนเฟอเรนซ์'
  box.innerHTML='<p class="scope" role="status">กำลังโหลดตารางคะแนนจาก ESPN…</p>'
  const back='<a href="#league/'+code+'/'+year+'?view=table">ดูตารางคำนวณจากผลในคลัง</a>'
  try{
   const archive=(await read())[code]
   if(!box.isConnected)return
   const table=archive?.[year]
   if(!table){
    const links=years.filter(y=>archive?.[y]).map(y=>'<a href="#league/'+code+'/'+y+'?view=source">ฤดูกาล '+escape(y)+'</a>')
    box.innerHTML='<div class="empty">ยังไม่มีตาราง ESPN สำหรับฤดูกาล '+escape(label)+'<p>'+[...links,back].join(' · ')+'</p></div>'
    return
   }
   const source='https://site.api.espn.com/apis/v2/sports/'+paths[code]+'/standings?season='+(+year+Number(nhl))+'&seasontype=2&level=3'
   if(table.code!==code||table.season!==year||table.source!==source||table.provider!=='ESPN'||!table.groups.length)throw Error('Unexpected standings')
   const rows=table.groups.flatMap(g=>g.rows.map(row=>({...row,conference:g.conference,division:g.division})))
   if(new Set(rows.map(r=>r.id)).size!==(mlb?30:32))throw Error('Incomplete standings')
   const conferences=[...new Set(rows.map(row=>row.conference))]
   const checked=Date.parse(table.checkedAt),archived=Date.parse(table.endDate)<checked
   const stale=!archived&&Date.now()-checked>3*3600000
   const head=mlb?'ในลีก':'ในคอนเฟอเรนซ์'
   const units=nhl?'แพ้ OT รวมการแพ้ช่วงต่อเวลาและการยิงชี้ขาด':'PCT คือสัดส่วนชัยชนะตาม ESPN'
   box.innerHTML=`<section class="card rb-src">
    <div class="rb-src-title"><strong>ฤดูกาลปกติ · ${escape(label)}</strong><span class="${stale?'rb-src-old':''}">${archived?'ข้อมูลหลังจบฤดูกาล':stale?'ข้อมูลเกิน 3 ชั่วโมง':'เวลาที่บันทึก'} · ${stamp.format(checked)} น. เวลาไทย</span></div>
    <p>เรียงตาม Seed ${head}ที่ <a href="${escape(source)}" rel="noopener" target="_blank">ESPN</a> ระบุสำหรับเพลย์ออฟ · ${units}</p>
    <p>ตารางนี้แสดงข้อมูล ณ เวลาที่บันทึก ส่วนอันดับก่อนแข่งในประวัติทีมคำนวณจากผลย้อนหลัง</p>
    <div class="rb-src-controls">
     <div role="group" aria-label="การจัดตาราง"><button data-scope="division" aria-pressed="true">แยกดิวิชัน</button><button data-scope="conference" aria-pressed="false">รวมตาม${conference}</button></div>
     <select aria-label="เลือก${conference}"><option value="">ทุก${conference}</option>${conferences.map(c=>'<option>'+escape(c)+'</option>').join('')}</select>
     ${downloads()}
    </div></section><div class="rb-src-list"></div>`
   const list=box.querySelector('.rb-src-list'),select=box.querySelector('select')
   const toggles=box.querySelectorAll('[data-scope]'),fields=columns(code)
   let mode='division'
   function draw(){
    const text=lookup(search.value)
    const groups=new Map(),out=[['รายการ','ฤดูกาล',conference,'ดิวิชัน',...fields.map(([,label])=>label),'ผู้ให้ข้อมูล','เวลาที่บันทึก UTC','ที่มา']]
    for(const row of rows){
     if(select.value&&select.value!==row.conference)continue
     if(text&&!lookup([row.team,row.division,row.conference].join(' ')).includes(text))continue
     const key=mode==='conference'?row.conference:row.division
     if(!groups.has(key))groups.set(key,[])
     groups.get(key).push(row)
    }
    list.innerHTML=[...groups].map(([key,group])=>{
     const heading=mode==='conference'?key:group[0].conference+' · '+key
     const content=group.sort((a,b)=>a.seed-b.seed).map(row=>{
      out.push([code.slice(2),label,row.conference,row.division,...fields.map(([k])=>row[k]??''),'ESPN',table.checkedAt,source])
      const linked=teams.includes(row.team)&&String(clubs?.[row.team]?.id)===row.id
      const name=linked?teamLink(row.team,year):escape(row.team)
      return '<tr>'+fields.map(([k])=>{
       const value=k==='team'?name+(mode==='conference'?'<small>'+escape(row.division)+'</small>':''):escape(row[k]??'–')
       return '<td class="f-'+(k==='points'?'pts':k)+'">'+value+'</td>'
      }).join('')+'</tr>'
     }).join('')
     return `<section class="card rb-src-group"><h3>${escape(heading)} <small>${group.length} ทีม</small></h3>
       <div class="scroller" tabindex="0" role="region" aria-label="${escape(heading)}"><table class="ladder"><thead><tr>${fields.map(([,t])=>'<th scope="col">'+escape(t)+'</th>').join('')}</tr></thead><tbody>${content}</tbody></table></div></section>`
    }).join('')||'<div class="empty">ไม่พบทีมในกลุ่มที่เลือก</div>'
    box.querySelectorAll('[data-out]').forEach(button=>button.disabled=out.length<2)
    save(out)
   }
   search.oninput=select.onchange=draw
   for(const button of toggles)button.onclick=()=>{
    mode=button.dataset.scope
    for(const item of toggles)item.setAttribute('aria-pressed',String(item===button))
    draw()
   }
   draw()
  }catch{
   if(box.isConnected)box.innerHTML='<div class="empty">โหลดตาราง ESPN ไม่สำเร็จ <button type="button" id="again">ลองอีกครั้ง</button><p>'+back+'</p></div>'
   const retry=box.querySelector('#again')
   if(retry)retry.onclick=()=>mount(box,settings)
  }
 }
 // Read only the season index. No requests for the underlying match packs.
 function coverage(root,cat,day){
  const pair=cat.sport==='BV',individual=cat.sport==='TT'
  const membership=pair?'คู่':individual?'ผู้เข้าแข่งขัน':'ทีม'
  const summary=Object.entries(cat.leagues||{}).flatMap(([code,league])=>
   Object.entries(league.seasons||{}).map(([year,s])=>({
    ...s,code,year,name:league.name,season:s.label||year,country:league.country,
    location:cat.countryLabels?.[league.country]||league.country,
    gender:({Men:'ชาย',Women:'หญิง',Mixed:'ผสม'})[league.gender]||'',
    participants:s.participants??(Array.isArray(s.teams)?new Set(s.teams).size:null),
    source:Array.isArray(s.sources)?s.sources.join(' · '):''
   })))
  const known=n=>Number.isSafeInteger(n)&&n>=0
  const amount=n=>known(n)?n.toLocaleString('en'):'–'
  const normalize=s=>String(s).trim().toLowerCase().normalize('NFKC')
  const rank=r=>r.first<=day&&day<=r.last?0:r.first<=day?1:2
  summary.sort((a,b)=>Number(b.code===cat.defaultCode)-Number(a.code===cat.defaultCode)||rank(a)-rank(b)||
   b.last.localeCompare(a.last)||b.total-a.total||a.name.localeCompare(b.name))
  const options=list=>list.map(([key,label])=>'<option value="'+escape(key)+'">'+escape(label)+'</option>').join('')
  const sorted=items=>[...new Map(items)].sort((a,b)=>a[1].localeCompare(b[1],'th',{numeric:true}))
  const flags=[
   ['played','มีผลจบเกม'],['upcoming','มีนัดล่วงหน้า'],['registered','มีผู้เล่นขึ้นทะเบียน'],
   ['rosters','มีรายชื่อวันแข่ง'],['stats','มีสถิติการแข่งขัน'],['priced','มีอัตราต่อรอง'],
   ['timed','มีวันเวลาราคา'],['sourceTable','มีตารางจากผู้ให้ข้อมูล']
  ]
  const date=Date.parse(cat.checked||cat.asOf)
  root.innerHTML=`<div class="cv-head"><h2>ข้อมูลแยกตามลีกและฤดูกาล</h2>
   <small>${Number.isFinite(date)?'ตรวจเมื่อ '+stamp.format(date)+' น. เวลาไทย':''}</small></div>
   <div class="cv-filters">
    <input type="search" aria-label="ค้นหาข้อมูลฤดูกาล" placeholder="ค้นหาประเทศ ลีก ปี หรือแหล่งข้อมูล">
    <select data-country aria-label="ประเทศหรือเขต"><option value="">ทุกประเทศ / เขต</option>${options(sorted(summary.map(r=>[r.country,r.location])))}</select>
    <select data-league aria-label="ลีกหรือทัวร์นาเมนต์"></select>
    <select data-field aria-label="ข้อมูลที่มี"><option value="">ข้อมูลทุกประเภท</option>${options(flags)}</select>
    <button type="button" data-reset>ล้างตัวกรอง</button>
   </div>
   <div class="cv-results"></div>
   <div class="cv-foot"><span aria-live="polite"></span>
    <div><button type="button" data-back aria-label="หน้าก่อน">‹</button>
     <select data-page aria-label="หน้าที่แสดง"></select>
     <button type="button" data-next aria-label="หน้าถัดไป">›</button></div></div>
   <p>นับเฉพาะนัดในคลังทุกช่วงเวลา · ผู้เล่น = จำนวนผู้เล่นขึ้นทะเบียนในฤดูกาล · รายชื่อ = นัดที่มีรายชื่อวันแข่ง · ขีดหมายถึงไม่มีตัวเลขยืนยัน</p>`
  const q=selector=>root.querySelector(selector)
  const find=q('input'),country=q('[data-country]'),league=q('[data-league]'),field=q('[data-field]')
  const page=q('[data-page]'),back=q('[data-back]'),next=q('[data-next]')
  const available=()=>summary.filter(r=>!country.value||r.country===country.value)
  function setLeague(){
   const entries=available().map(r=>[r.code,[r.name,r.gender,!country.value?r.location:''].filter(Boolean).join(' · ')])
   league.innerHTML='<option value="">ทุกลีก / ทัวร์นาเมนต์</option>'+options(sorted(entries))
  }
  const cols=[['played','จบ / ทั้งหมด','league','past'],['upcoming','ล่วงหน้า','league','next'],
   ['registered','ผู้เล่น','players'],['rosters','รายชื่อ','players'],['stats','สถิติ','research'],
   ['priced','ราคา','odds'],['timed','มีเวลาราคา','odds']]
  function row(r){
   const path=(key,view='')=>'#'+key+'/'+encodeURIComponent(r.code)+'/'+encodeURIComponent(r.year)+(view?'?view='+view:'')
   const title=escape(r.name)+' · '+escape(r.season)
   const check=known(r.participants)?amount(r.participants)+' '+membership:''
   const detail=escape([r.location,r.gender,check,r.source].filter(Boolean).join(' · '))
   const meters=cols.map(([k,label,route,view])=>{
    const value=k==='played'?amount(r.played)+' / '+amount(r.total):amount(r[k])
    return `<td data-label="${label}"><a href="${path(route,view)}" aria-label="${title} · ${label} ${value}" class="${r[k]>0?'cv-ready':''}">${value}</a></td>`
   }).join('')
   return `<tr><th scope="row"><a href="${path('competition')}">${title} ›</a>
     <small>${detail}</small><div><a href="${path('league','table')}">ตารางคะแนน</a>
     ${provider(r.code,r)&&r.played>0?'<a href="'+path('league','source')+'">ตาราง '+provider(r.code,r)+'</a>':''}
     <a href="${path('quality')}">ตรวจข้อมูล</a></div></th>${meters}</tr>`
  }
  function draw(at=0){
   const text=normalize(find.value)
   const filtered=available().filter(r=>(!league.value||r.code===league.value)&&(!field.value||(field.value==='sourceTable'?provider(r.code,r)&&r.played>0:r[field.value]>0))&&
    (!text||normalize([r.name,r.code,r.season,r.year,r.country,r.location,r.gender,r.source].join(' ')).includes(text)))
   const size=matchMedia('(max-width:1060px)').matches?2:3
   const count=Math.ceil(filtered.length/size),index=Math.max(0,Math.min(at,count-1)),start=size*index
   page.innerHTML=options(Array.from({length:count},(_,i)=>[i,(i+1)+' / '+count]))
   page.value=String(index)
   back.disabled=!index;next.disabled=index>=count-1;page.parentElement.hidden=count<=1
   q('.cv-foot span').textContent=filtered.length?(start+1)+'–'+Math.min(filtered.length,start+size)+' จาก '+amount(filtered.length)+' ฤดูกาล · '+new Set(filtered.map(r=>r.code)).size+' รายการ':'0 รายการ'
   q('.cv-results').innerHTML=!filtered.length?'<div class="empty">ไม่พบรายการที่ตรงกับตัวกรอง</div>':
    `<table aria-label="จำนวนข้อมูลแยกฤดูกาล"><thead><tr><th scope="col">รายการ · ฤดูกาล</th>${cols.map(([,label])=>'<th scope="col">'+label+'</th>').join('')}</tr></thead>
    <tbody>${filtered.slice(start,start+size).map(row).join('')}</tbody></table>`
  }
  country.onchange=()=>{setLeague();draw()}
  find.oninput=league.onchange=field.onchange=()=>draw()
  q('[data-reset]').onclick=()=>{find.value=country.value=field.value='';setLeague();draw()}
  back.onclick=()=>draw(Number(page.value)-1)
  next.onclick=()=>draw(Number(page.value)+1)
  page.onchange=()=>draw(Number(page.value))
  setLeague()
  draw()
 }
 window.rbSourceTables={provider,mount,coverage}
})()
