// Compare published rankings by source ID.
;(()=>{
'use strict'
const titles={open:'โอเพน',men:'ชาย',women:'หญิง',juniors:'เยาวชนโอเพน',boys:'เยาวชนชาย',girls:'เยาวชนหญิง',MS:'ชายเดี่ยว',WS:'หญิงเดี่ยว',MD:'ชายคู่',WD:'หญิงคู่',XD:'คู่ผสม','Youth-MS':'เยาวชนชายเดี่ยว','Youth-WS':'เยาวชนหญิงเดี่ยว','Youth-MD':'เยาวชนชายคู่','Youth-WD':'เยาวชนหญิงคู่','Youth-XD':'เยาวชนคู่ผสม'}
const tour={HB:'แฮนด์บอล',AF:'IFAF · แฟลกฟุตบอลทีมชาติ',BOX:'WBA · อันดับผู้ท้าชิง',MT:'WBC MuayThai · อันดับผู้ท้าชิง',SN:'สนุกเกอร์ · วันที่จัดทำบัญชี snooker.org',MMA:'UFC · คะแนนโหวตสื่อ · ปอนด์ต่อปอนด์',CH:'FIDE · Standard',BB:'FIBA',FB:'FIFA',FS:'FIFA Futsal',VB:'FIVB',BV:'วอลเลย์บอลชายหาด',BS:'WBSC',CR:'ICC · ODI',BD:'BWF',TT:'ITTF',RG:'World Rugby',IH:'IIHF',TN:'ATP / WTA'}
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const num=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:3}):'—'
const formatter=month=>new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'UTC',day:month?undefined:'numeric',month:'short',year:'numeric'})
const full=formatter(false),short=formatter(true)
const fmt=(s,month=false)=>(month?short:full).format(Date.parse(s))
const move=n=>n==null?'—':n===0?'– 0':`<span class="${n>0?'wr-rise':'wr-fall'}" aria-label="${n>0?'ขึ้น':'ลง'} ${num(Math.abs(n))}">${n>0?'↑':'↓'} ${num(Math.abs(n))}</span>`
const cat=k=>k.slice(k.indexOf('-')+1),label=k=>{
 const [sex,...weight]=cat(k).split('_')
 return [titles[sex],weight.join(' ').toLowerCase().replace(/\b[a-z]/g,c=>c.toUpperCase())].filter(Boolean).join(' · ')
}
const opt=(items,d)=>items.map(([k,t])=>`<option value="${esc(k)}" ${k===d?'selected':''}>${esc(t)}</option>`).join('')
const plus=(s,n)=>new Date(Date.parse(s)+n*86400000).toISOString().slice(0,10)
const mem=new Map()
async function load(file,force){
 if(mem.has(file)&&!force)return mem.get(file)
 const response=await fetch('/api/data/center/data/world/'+file+'.json.gz',{cache:'no-cache'})
 if(!response.ok)throw Error('World ranking packet unavailable')
 const bytes=new Uint8Array(await response.arrayBuffer())
 const data=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
 mem.set(file,data)
 return data
}
function graph(records,field,title,isRank){
 const values=records.map(x=>x.row?.[field]).filter(Number.isFinite)
 if(!values.length)return ''
 const min=Math.min(...values),max=Math.max(...values)
 const y=v=>max===min?70:28+85*(isRank?v-min:max-v)/(max-min)
 const w=records.length*84+8,stroke=isRank?'#175494':'#087564'
 let path='',marks='',ok=false
 records.forEach(({row,tick},i)=>{
  const v=row?.[field],px=46+i*84
  if(Number.isFinite(v)){
   const py=y(v)
   path+=(ok?'L':'M')+px+' '+py
   marks+=`<g><title>${esc(tick)} · ${title} ${num(v)}</title><circle cx="${px}" cy="${py}" r="5" fill="${stroke}" stroke="white"/><text x="${px}" y="${py-10}" fill="${stroke}" font-weight="700">${isRank?'#':''}${num(v)}</text></g>`
   ok=true
  }else{ok=false;marks+=`<text x="${px}" y="71">—</text>`}
  marks+=`<text x="${px}" y="139">${esc(tick)}</text>`
 })
 return `<div class="wr-plot"><strong>${title}</strong><svg class="wr-svg" style="width:${w}px" viewBox="0 0 ${w} 148" role="img" aria-label="${title} เรียงจากเก่าไปใหม่"><path d="M0 28H${w} M0 70H${w} M0 113H${w}" stroke="#e0edea"/><path stroke="${stroke}" stroke-width="2.2" d="${path}"/>${marks}</svg></div>`
}


async function mount(root,code,ctx={}){
 const params=new URLSearchParams(location.search),index=await load('index',ctx.force)
 if(!root.isConnected)return []
 if(!Object.hasOwn(index,code)){
  const links=Object.keys(index).sort().map(c=>`<a data-nav href="/sports-center.html?hub=world&amp;sport=${esc(c)}">${esc(ctx.sports?.[c]?.[1]||tour[c]||c)}</a>`)
  root.innerHTML=`<section class="box wr-box"><h2>ยังไม่มีอันดับโลกที่ตรวจสอบได้ในกีฬานี้</h2><p>ดูตารางแต่ละลีกใน <a data-nav href="/sports-center.html?hub=seasons&amp;sport=${esc(code)}">คลังรายฤดูกาล</a></p><h3>กีฬาที่มีอันดับโลก</h3><div class="wr-tabs">${links.join('')}</div></section>`
  const empty=document.createElement('div');root.appendChild(empty)
  window.rbRankAudit?.mount(empty,{code,ctx,doc:{}})
  return []
 }
 const doc=await load(code,ctx.force)
 if(!root.isConnected)return []
 const keys=Object.keys(doc).sort((a,b)=>Object.keys(titles).indexOf(cat(a))-Object.keys(titles).indexOf(cat(b)))
 const combat=['MT','BOX'].includes(code),chess=code==='CH',monthly=chess||code==='IH',unit=chess?'Elo':code==='CR'?'Rating':code==='SN'?'เงินรางวัล (£)':'คะแนน'

 const identity=id=>code==='TT'?String(id).replace(/^ttg-(\d+)$/,'ittf-$1'):String(id)
 const weeks=d=>plus(d,-((new Date(d).getUTCDay()+6)%7))
 const tabs={list:'ประวัติอันดับ',missing:'ไม่พบในฉบับ #2',dropped:'หลุดจากตารางรายสัปดาห์',groups:'สรุปทุกประเภท',master:'คลังประกาศย้อนหลัง',audit:'ตรวจสอบประวัติ'}
 const sorts={rank:'อันดับ #2',name:'ชื่อ / ทีม',first:'อันดับ #1',delta:'เปลี่ยน',points:unit+' #2',old:unit+' #1',diff:'ผลต่าง',country:'ประเทศ',best:'ดีที่สุดในคลัง',seen:'พบล่าสุด',total:'จำนวนฉบับ',birth:'ปีเกิด'}
 const states={both:'พบทั้งสองฉบับ',new:'พบเฉพาะ #2',out:'พบเฉพาะ #1',past:'พบในฉบับอื่น',only:'พบในฉบับนี้'}
 const directions={up:'↑ อันดับขึ้น',down:'↓ อันดับลง',flat:'อันดับคงที่',unknown:'ยังเทียบไม่ได้'}
 const blank={q:'',country:'',status:'',direction:'',lo:'',hi:'',order:'rank',second:'name',desc:false,reverse:false,page:1,size:50}
 const fields={...blank}
 const panel=params.get('wrTab')||params.get('panel')
 let tab=Object.hasOwn(tabs,panel)?panel:'list'
 for(const k in blank){
  const v=params.get('wr_'+k)
  if(!v)continue
  if(k==='size'&&[25,50,100,200,500].includes(+v))fields[k]=+v
  if(k==='page'&&/^[1-9]\d{0,6}$/.test(v))fields[k]=+v
  if(['desc','reverse'].includes(k))fields[k]=v==='1'
  if(k==='q'||k==='country'||(['lo','hi'].includes(k)&&/^\d{1,7}$/.test(v)))fields[k]=v
  if(Object.hasOwn(({order:sorts,second:sorts,direction:directions,status:states})[k]||{},v))fields[k]=v
 }
 let player=identity(params.get('player')||''),period=params.get('month')==='1'?'month':'week'
 let group=code+'-'+params.get('group')
 if(!keys.includes(group))group=(player&&keys.find(k=>Object.values(doc[k]).some(s=>s.rows.some(r=>identity(r[1])===player))))||keys[0]
 let d1=params.get('week1'),d2=params.get('week2'),summary=[]
 let book,dates,refs,maps,people,countries,prior,comparable
 const source=s=>`<a href="${esc(s.source)}" target="_blank" rel="noopener noreferrer">${fmt(s.date,monthly)} · ${({guide:'TableTennis.Guide',archive:'คลัง Wikipedia',official:'ประกาศทางการ',derived:'คำนวณจากไฟล์ FIDE',tour:'คลังทัวร์',wiki:'Wikipedia',month:'Wikipedia'})[s.mode]||'ต้นทาง'}</a>`
 const norm=v=>String(v??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()
 const collator=new Intl.Collator('th',{numeric:true,sensitivity:'base'})
 const profileYear=r=>/^(?:18|19|20)\d{2}$/.test(String(r?.[5]||''))?String(r[5]):''
 const playerLabel=r=>chess?r[2].split(', ').reverse().join(' '):r[2]
 const fixtures=r=>'/sports-center.html?'+new URLSearchParams({hub:'timeline',sport:code,q:playerLabel(r)})
 function pick(key){
  group=key;book=doc[group];dates=Object.keys(book).sort()
  maps=new Map(dates.map(d=>[d,new Map(book[d].rows.map(row=>[identity(row[1]),row]))]))
  refs=new Map()
  if(monthly){
   for(const d of dates){
    for(let day=d;day.slice(0,7)===d.slice(0,7)&&day<=(ctx.today||new Date().toISOString().slice(0,10));day=plus(day,1)){
     if(day===d||new Date(day).getUTCDay()===1)refs.set(day,d)
    }
   }
  }else for(const d of dates)refs.set(d,d)
  if(!refs.has(d2))d2=dates.at(-1)
  if(!refs.has(d1))d1=dates.filter(d=>d<refs.get(d2)).at(-1)||dates[0]
  if(period==='month')selectMonths()
  if(!player)player=identity(book[refs.get(d2)].rows[0][1])
 }
 function selectMonths(){
  const latest=d=>dates.filter(day=>day.slice(0,7)===d.slice(0,7)).at(-1)
  d1=latest(d1);d2=latest(d2)
  if(d1===d2)d1=dates.filter(day=>day.slice(0,7)<d2.slice(0,7)).at(-1)||d1
 }
 function indexPeople(){
  const first=refs.get(d1),second=refs.get(d2),same=first===second
  const a=maps.get(first),b=maps.get(second),known=new Map()
  for(const [date,m] of maps)for(const [id,r] of m){
   let v=known.get(id)
   if(!v){
    v={id,best:r[0],bestAt:date,total:0,initial:date,aliases:new Set()}
    known.set(id,v)
   }
   v.latest=r;v.seen=date;v.total++
   if(date<=second)v.lastBefore=r[0]
   if(r[0]<=v.best){v.best=r[0];v.bestAt=date}
   v.birth=profileYear(r)||v.birth||''
   v.aliases.add(r[2])
   if(r[4])v.federation=r[4]
  }
  prior=dates.filter(d=>weeks(d)===plus(weeks(second),-7)).at(-1)
  comparable=!!prior&&book[prior].mode===book[second].mode&&[...maps.get(prior).keys()].some(id=>b.has(id))
  const depth=book[second].rows.at(-1)[0]
  people=[...known.values()].map(v=>{
   const {id}=v,x=a.get(id),y=b.get(id),r=y||x||v.latest
   const delta=!same&&x&&y?x[0]-y[0]:null
   const prev=comparable?maps.get(prior).get(id):null
   const status=y?same?'only':x?'both':'new':x?'out':'past'
   return {...v,r,name:r[2],country:r[4]||v.federation||'',rank:y?.[0],first:x?.[0],old:x?.[3],points:y?.[3],delta,status,
    direction:delta===null?'unknown':delta>0?'up':delta<0?'down':'flat',
    diff:!same&&Number.isFinite(x?.[3])&&Number.isFinite(y?.[3])?+(y[3]-x[3]).toFixed(3):null,
    lookup:norm([...v.aliases,id,r[4],v.federation].join(' ')),
    dropped:!y&&prev&&prev[0]<=depth?prev[0]:null}
  })
  countries=[...new Set(people.map(v=>v.country).filter(Boolean))].sort(collator.compare)
  if(fields.country&&!countries.includes(fields.country))fields.country=''
 }
 pick(group)
 function store(){
  if(!root.isConnected)return
  const url=new URL(location.href)
  const state={sport:code,week1:d1,week2:d2,group:cat(group),player,month:period==='month'?'1':'',wrTab:tab==='list'?'':tab}
  for(const k in blank)state['wr_'+k]=fields[k]===blank[k]?'':fields[k]===true?'1':String(fields[k])
  for(const [k,v] of Object.entries(state))v?url.searchParams.set(k,v):url.searchParams.delete(k)
  history.replaceState(history.state,'',url)
 }
 const select=(k,title,items,all='')=>`<label>${title}<select data-wr-field="${k}">${all?'<option value="">'+all+'</option>':''}${opt(items,String(fields[k]))}</select></label>`
 function pickOrder(k,title,direction){
  return `<div>${select(k,title,Object.entries(sorts))}<button data-wr-order="${direction}" aria-label="${title} · ${fields[direction]?'มากไปน้อย':'น้อยไปมาก'}" title="สลับทิศทาง">${fields[direction]?'↓':'↑'}</button></div>`
 }

 function render(){
  const useMonths=period==='month'
  const byMonth=new Map()
  for(const d of dates)byMonth.set(d.slice(0,7),d)
  const options=useMonths?[...byMonth.values()].reverse().map(d=>[d,fmt(d,true)]):[...refs.keys()].reverse().map(d=>[d,fmt(d)])
  const periodLabel=useMonths?'เดือน':'สัปดาห์'
  const a=book[refs.get(d1)],b=book[refs.get(d2)],note=code==='AF'?'อันดับประจำปีสำหรับแฟลกฟุตบอลเท่านั้น':code==='MT'?'วันที่ตัดผล WBC MuayThai · เทียบชื่อและประเทศในรุ่นเดียวกัน':code==='BOX'?'อันดับ WBA เฉพาะผู้ท้าชิงที่มีรหัส':monthly?'สัปดาห์อ้างอิงใช้ฉบับของเดือนนั้น':code==='TN'&&cat(group).endsWith('D')?'อันดับคู่รายบุคคล':'อ้างอิงฉบับที่มีในคลัง'
  indexPeople()
  const stats=[['รหัสในคลัง',people.length],['พบในฉบับ #2',b.rows.length],['อันดับขึ้น',people.filter(v=>v.delta>0).length],['อันดับลง',people.filter(v=>v.delta<0).length],['ไม่พบใน #2',people.filter(v=>!v.rank&&v.initial<=b.date).length]]
  const list=['list','missing','dropped'].includes(tab)
  root.innerHTML=`<section class="box wr-box wr-main"><div class="wr-head wr-banner"><h2>${esc(tour[code]||ctx.sports?.[code]?.[1]||code)} · ${esc(label(group))}</h2><span>${dates.length} ฉบับ · ${fmt(dates[0],monthly)} – ${fmt(dates.at(-1),monthly)}</span></div>
   ${combat?`<div class="wr-picks"><label>เพศและรุ่นน้ำหนัก<select data-wr-division>${opt(keys.map(k=>[k,label(k)]),group)}</select></label></div>`:`<div class="wr-tabs">${keys.map(k=>`<button data-wr-group="${esc(k)}" aria-pressed="${k===group}">${esc(label(k))}</button>`).join('')}</div>`}
   <nav class="wr-nav" aria-label="ข้อมูลอันดับ">${Object.entries(tabs).map(([k,title])=>`<button data-wr-tab="${k}" aria-pressed="${k===tab}">${title}</button>`).join('')}</nav>
   ${tab==='groups'?'':`<div class="wr-tabs wr-interval"><button data-wr-period="week" aria-pressed="${period==='week'}">รายสัปดาห์</button><button data-wr-period="month" aria-pressed="${period==='month'}">รายเดือน</button><small>${useMonths?'ใช้ประกาศสุดท้ายที่มีในเดือน':'เลือกวันอ้างอิงจากฉบับที่มี'}</small></div><div class="wr-picks wr-ref">
    <label>${periodLabel}อ้างอิง #1<select data-wr-first>${opt(options,d1)}</select></label><button data-wr-swap aria-label="สลับ${periodLabel}">⇄</button>
    <label>${periodLabel}อ้างอิง #2<select data-wr-second>${opt(options,d2)}</select></label>
    ${list?`<label>ค้นหาชื่อ ประเทศ หรือรหัส<input type="search" placeholder="ชื่อทีม / นักกีฬา" data-wr-find value="${esc(fields.q)}"></label>`:''}</div>
    <div class="wr-head wr-sources">${[a,b].map((s,i)=>`<span>#${i+1} ${source(s)} · ${num(s.rows.length)} รายการ${s.collectedAt?' · เก็บ '+esc(new Date(s.collectedAt).toLocaleString('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok'}))+' น.':''}</span>`).join('')}</div>
    <div class="wr-metrics">${stats.map(([title,n],i)=>`<div>${title}<b class="${i===2?'wr-rise':i===3?'wr-fall':''}">${(i===2||i===3)&&(a.date===b.date||!people.some(v=>v.delta!==null))?'—':num(n)}</b></div>`).join('')}</div>
    <p>${note} · ${dates.length===1?'พบเพียงฉบับเดียว ยังเปรียบเทียบการเปลี่ยนแปลงไม่ได้':a.date===b.date?'ทั้งสองช่วงอ้างอิงฉบับเดียวกัน':'เปลี่ยนอันดับ = อันดับ #1 ลบอันดับ #2 · เทียบเฉพาะรหัสเดียวกัน'}</p>`}
   ${list?`
   <div class="wr-picks wr-filters">
    ${select('country','ประเทศ / สหพันธ์',countries.map(t=>[t,t]),'ทั้งหมด')}
    ${tab==='list'?select('status','สถานะ',Object.entries(states),'ทุกสถานะ'):''}
    ${tab==='list'?select('direction','ทิศทาง',Object.entries(directions),'ทั้งหมด'):''}
    ${['lo','hi'].map((k,i)=>`<label>${i?'ถึงอันดับ':'ตั้งแต่อันดับ'}<input data-wr-field="${k}" type="number" min="1" placeholder="${i?'ทั้งหมด':'1'}" value="${esc(fields[k])}"></label>`).join('')}
   </div>
   <div class="wr-picks wr-sorting">${pickOrder('order','เรียงหลัก','desc')}${pickOrder('second','เรียงรอง','reverse')}
    ${select('size','แถวต่อหน้า',[25,50,100,200,500].map(n=>[String(n),String(n)]))}
    <button type="button" data-wr-clear>ล้างตัวกรอง</button>
   </div>
   <p>${tab==='dropped'?(comparable?'พบในสัปดาห์ก่อน ('+fmt(prior)+') ภายในช่วงอันดับของฉบับ #2 แต่ไม่พบรหัสใน #2':'ยังไม่มีฉบับก่อนหน้าต่างกันหนึ่งสัปดาห์ที่เทียบรหัสและแหล่งข้อมูลได้'):tab==='missing'?'เคยพบถึงวันที่ #2 แต่ไม่พบรหัสในฉบับ #2':'หนึ่งแถวต่อรหัสจากทุกฉบับในประเภทนี้ · เลือกชื่อเพื่อดูกราฟ'} · ช่วงอันดับใช้${tab==='list'?' #2':tab==='dropped'?'ฉบับสัปดาห์ก่อน':'อันดับล่าสุดที่มีถึง #2'}</p>
   <p>— หมายถึงข้อมูลขาดหรือเทียบไม่ได้ การไม่พบรหัสในตารางที่เก็บไว้ไม่ได้ยืนยันว่าหลุดจากอันดับโลก</p>
   <div class="wr-missing" role="status"></div>
   <div class="wr-head wr-pages"></div><div class="wr-list wr-names" tabindex="0"></div>`:'<div class="wr-extra"></div>'}</section>
   ${list?'<section class="box wr-box wr-card"></section>':''}
   <div class="wr-about">${chess?'อันดับคำนวณใช้ผู้เล่น Active ตามไฟล์ FIDE Standard และให้อันดับร่วมเมื่อ Elo เท่ากัน จึงอาจต่างจากลำดับใน Top 100 ทางการ · เยาวชนใช้ปีเกิดที่อายุไม่เกิน 20 ปีในปีนั้น · โอเพนรวมทุกเพศ':''}
   ${keys.some(k=>Object.values(doc[k]).some(s=>['wiki','archive','month'].includes(s.mode)))?'รวบรวมและจัดรูปแบบจากผู้เขียน Wikipedia · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a> · ขอบเขตจำกัดตามตารางที่เผยแพร่':''}</div>`
  if(list){table();detail()}else extras()
 }

 function compare(a,b,key,flip){
  if(key==='rank'&&tab!=='list')key=tab==='missing'?'lastBefore':'dropped'
  const x=a[key],y=b[key],noX=x==null||x==='',noY=y==null||y===''
  if(noX||noY)return Number(noX)-Number(noY)
  return (flip?-1:1)*(typeof x==='number'?x-y:collator.compare(x,y))
 }
 function table(){
  const f=fields,terms=norm(f.q).split(/\s+/),showBirth=people.some(v=>v.birth)
  const rows=people.filter(v=>{
   if(tab==='missing'&&(v.rank||!v.lastBefore)||tab==='dropped'&&!v.dropped)return false
   if(f.country&&f.country!==v.country||tab==='list'&&(f.status&&f.status!==v.status||f.direction&&f.direction!==v.direction))return false
   const rank=tab==='list'?v.rank:tab==='dropped'?v.dropped:v.lastBefore
   if((f.lo||f.hi)&&(!rank||rank<+f.lo||f.hi&&rank>+f.hi))return false
   return terms.every(t=>v.lookup.includes(t))
  }).sort((a,b)=>compare(a,b,f.order,f.desc)||compare(a,b,f.second,f.reverse)||collator.compare(a.id,b.id))
  const total=rows.length,pages=Math.max(1,Math.ceil(total/f.size))
  f.page=Math.max(1,Math.min(f.page,pages))
  const begin=(f.page-1)*f.size
  const button=(pg,label)=>`<button data-wr-page="${pg}" ${pg<1||pg>pages||pg===f.page?'disabled':''}>${label}</button>`
  root.querySelector('.wr-pages').innerHTML=`<span class="wr-total" role="status">${total?num(begin+1)+'–'+num(Math.min(total,begin+f.size))+' จาก ':''}${num(total)} รายการ</span><div>${button(1,'«')}${button(f.page-1,'‹ ก่อนหน้า')} หน้า ${num(f.page)} / ${num(pages)} ${button(f.page+1,'ถัดไป ›')}${button(pages,'»')}</div>`
  const current=tab==='dropped'?'สัปดาห์ก่อน':tab==='missing'?'ล่าสุดถึง #2':'อันดับ #2'
  const columns=['rank','name','first','delta','old','points','diff','status','country',...(showBirth?['birth']:[]),'best','seen','total','matches']
  const titles={...sorts,rank:current,status:'สถานะ',matches:'ค้นหา'}
  const field=v=>tab==='dropped'?v.dropped:tab==='missing'?v.lastBefore:v.rank
  const header=columns.map(k=>{
   const name=titles[k]
   if(!Object.hasOwn(sorts,k))return '<th>'+name+'</th>'
   const arrow=k===f.order?(f.desc?' ↓':' ↑'):k===f.second?(f.reverse?' ↓₂':' ↑₂'):''
   return `<th scope="col" ${k===f.order?'aria-sort="'+(f.desc?'descending':'ascending')+'"':''}><button data-wr-sort="${k}">${name}${arrow}</button></th>`
  }).join('')
  const body=rows.slice(begin,begin+f.size).map(v=>{
   const name=`<button data-wr-person="${esc(v.id)}">${esc(v.name)}</button> <small>${esc(v.country)}</small>`
   const cells=[num(field(v)),name,num(v.first),move(v.delta),num(v.old),'<b>'+num(v.points)+'</b>',move(v.diff),states[v.status],esc(v.country)||'—',...(showBirth?[esc(v.birth)||'—']:[]),num(v.best),fmt(v.seen),num(v.total),`<a data-nav href="${esc(fixtures(v.r))}">ดู Match</a>`]
   return `<tr class="${player===v.id?'wr-on':''}">${cells.map(c=>'<td>'+c+'</td>').join('')}</tr>`
  }).join('')
  const box=root.querySelector('.wr-names')
  box.innerHTML=body?`<table><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table>`:'<p>ไม่พบข้อมูลตามตัวกรอง</p>'
  box.scrollTop=0
  summary=()=>[[...columns.map(k=>titles[k]),...(tab==='list'?[]:['อันดับ #2']),'วันที่อ้างอิง #1','วันที่อ้างอิง #2','ฉบับ #1','ฉบับ #2','แหล่ง #1','แหล่ง #2','รายการ','ประเภท','เก็บฉบับ #1 (UTC)','เก็บฉบับ #2 (UTC)','รหัส','พบครั้งแรก','วันที่อันดับดีสุด','สัปดาห์ก่อน #2'],
    ...rows.map(v=>[field(v),v.name,v.first,v.delta,v.old,v.points,v.diff,states[v.status],v.country,...(showBirth?[v.birth]:[]),v.best,v.seen,v.total,fixtures(v.r),...(tab==='list'?[]:[v.rank]),d1,d2,refs.get(d1),refs.get(d2),book[refs.get(d1)].source,book[refs.get(d2)].source,tour[code],label(group),book[refs.get(d1)].collectedAt,book[refs.get(d2)].collectedAt,v.id,v.initial,v.bestAt,prior])]
 }
 function extras(){
  const host=root.querySelector('.wr-extra')
  const grouped=tab==='groups'
  const items=grouped?keys.map(k=>[k,Object.keys(doc[k]).sort().at(-1)]):[...dates].reverse().map(d=>[group,d])
  const heads=grouped?['ประเภท','ฉบับล่าสุด','ทั้งหมด (ฉบับ)','เริ่มเก็บ','รหัสไม่ซ้ำ','แถวล่าสุด','ถึงอันดับ','มีคะแนน']:['วันที่ประกาศ','อันดับหนึ่ง','จำนวนแถว','ถึงอันดับ','มีคะแนน','มีประเทศ','มีปีเกิด','แหล่งข้อมูล']
  const rows=items.map(([k,d])=>{
   const s=doc[k][d],r=s.rows,withScore=r.filter(x=>Number.isFinite(x[3])).length,depth=r.at(-1)[0]
   if(grouped){
    const ds=Object.keys(doc[k]).sort(),ids=new Set()
    for(const date of ds)for(const x of doc[k][date].rows)ids.add(identity(x[1]))
    return [label(k),d,ds.length,ds[0],ids.size,r.length,depth,withScore]
   }
   return [d,r.filter(x=>x[0]===1).map(x=>x[2]).join(' / ')||'—',r.length,depth,withScore,r.filter(x=>x[4]).length,r.filter(profileYear).length,s.source]
  })
  summary=[heads,...rows]
  if(tab==='audit'&&window.rbRankAudit?.mount){
   const scope={code,ctx,doc,group,d1,d2}
   window.rbRankAudit.mount(host,scope)
   return
  }
  const lines=rows.map((values,i)=>{
   const [k,d]=items[i]
   return '<tr>'+values.map((v,j)=>{
    let text=typeof v==='number'?num(v):esc(v)
    if(!j)text=`<button data-wr-open="${esc(k)}" data-wr-date="${d}">${grouped?esc(v):fmt(v,monthly)}</button>`
    if(!grouped&&j===7)text=source(doc[k][d])
    return '<td>'+text+'</td>'
   }).join('')+'</tr>'
  })
  host.innerHTML=`<p>${grouped?'เลือกประเภทเพื่อเปิดฉบับล่าสุดของแต่ละกลุ่ม':'เลือกวันที่เพื่อใช้เป็นฉบับ #2 และเทียบกับฉบับก่อนหน้าในคลัง'}</p>
    <div class="wr-list" tabindex="0"><table><thead><tr>${heads.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${lines.join('')}</tbody></table></div>`
 }
 function detail(){
  const box=root.querySelector('.wr-card')
  const who=[...maps.values()].reverse().map(m=>m.get(player)).find(Boolean)
  const profile=code==='BOX'&&/^wba-\d+$/.test(player)?`<a href="https://www.wbaboxing.com/wba-boxer-profile/?id=${player.slice(4)}" target="_blank" rel="noopener">โปรไฟล์ WBA</a>`:chess&&/^fide-\d+$/.test(player)?`<a href="https://ratings.fide.com/profile/${player.slice(5)}" target="_blank" rel="noopener">โปรไฟล์ FIDE</a>`:''
  const unavailable=root.querySelector('.wr-missing')
  unavailable.innerHTML=who?'':'<p>ไม่พบผู้เล่นในอันดับที่มีในคลัง · '+profile+'</p>'
  box.hidden=!who
  if(!who)return
  const playerName=chess?who[2].split(', ').reverse().join(' '):who[2]
  const href='/sports-center.html?'+new URLSearchParams({hub:'athletes',sport:code,player:playerName,...(chess?{athlete:player}:{})})
  const link=chess||combat||['SN','MMA'].includes(code)||['TN','TT','BD'].includes(code)&&(code==='TN'||['MS','WS','Youth-MS','Youth-WS'].includes(cat(group)))?`<a href="${esc(href)}" data-nav>ดูประวัตินักกีฬา</a>`:''
  const records=new Map()
  for(const [day,v] of refs){
   const month=period==='month'
   const key=month?day.slice(0,7):plus(day,-((new Date(day).getUTCDay()+6)%7))
   records.set(key,{tick:fmt(day,month),edition:v,row:maps.get(v).get(player)})
  }
  const list=[...records.values()]
  const steps=list.map(({tick,row},i)=>{
   const prev=list[i-1]?.edition===list[i].edition?null:list[i-1]?.row
   const delta=row&&prev?prev[0]-row[0]:null
   const gap=Number.isFinite(row?.[3])&&Number.isFinite(prev?.[3])?+(row[3]-prev[3]).toFixed(3):null
   return `<tr><td>${esc(tick)}</td><td>${num(row?.[0])}</td><td>${move(delta)}</td><td>${num(row?.[3])}</td><td>${move(gap)}</td></tr>`
  }).reverse().join('')
  box.innerHTML=`<div class="wr-head"><h2>${esc(who[2])} <small>${esc(who[4])} ${profileYear(who)?'· เกิด ค.ศ. '+esc(profileYear(who)):''}</small></h2><span>${link}　${profile}　<a data-nav href="${esc(fixtures(who))}">ค้นหาการแข่งขัน</a></span></div>
   <div class="wr-tabs"><button data-period="week" aria-pressed="${period==='week'}">รายสัปดาห์</button><button data-period="month" aria-pressed="${period==='month'}">รายเดือน</button></div>
   <p>${monthly&&period==='week'?'จุดรายสัปดาห์อ้างอิงฉบับเดือนเดียวกัน ไม่มีการประกาศใหม่รายสัปดาห์':'ใช้ฉบับสุดท้ายที่มีในแต่ละช่วง'} · เรียงจากเก่าไปใหม่</p>
   <div class="wr-graphs" tabindex="0">${graph(list,0,'อันดับโลก',true)}${graph(list,3,unit,false)}</div>
   <h3>การเปลี่ยนแปลง${period==='month'?'รายเดือน':'รายสัปดาห์'}</h3>
   <p>เทียบกับแถวก่อนหน้าตามลำดับเวลาในคลัง · บางช่วงไม่มีการเผยแพร่หรือยังไม่มีข้อมูล</p>
   <div class="wr-list wr-history" tabindex="0"><table><thead><tr><th>ฉบับอ้างอิง</th><th>อันดับ</th><th>เปลี่ยน</th><th>${unit}</th><th>ผลต่าง</th></tr></thead><tbody>${steps}</tbody></table></div>`
  if(code==='BV'&&window.rbAthletes?.beachPair){
   const names=who[2].split(' / ')
   if(names.length===2){
    const target=document.createElement('div')
    target.className='wr-tabs'
    box.querySelector('.wr-head').after(target)
    const profiles=team=>{
     const buttons=names.map(n=>`<a data-nav href="${esc(window.rbAthletes.url(code,n,team))}">${esc(n)} ↗</a>`)
     if(team)buttons.push(`<a data-nav href="${esc('/sports-center.html?'+new URLSearchParams({hub:'duel',sport:code,a:team}))}">ผลรายคู่และ H2H</a>`)
     target.innerHTML=buttons.join('')
    }
    profiles('')
    window.rbAthletes.beachPair(names).then(team=>{if(team&&target.isConnected)profiles(team)}).catch(()=>{})
   }
  }
  const scroll=box.querySelector('.wr-graphs')
  scroll.scrollLeft=scroll.scrollWidth
 }

 function switchGroup(key,date){
  Object.assign(fields,blank)
  if(date)period='week'
  player='';d1=null;d2=date||null
  pick(key)
 }
 root.addEventListener('change',ev=>{
  const t=ev.target,k=t.dataset.wrField
  if(t.matches('[data-wr-division]'))switchGroup(t.value)
  else if(t.matches('[data-wr-first]'))d1=t.value
  else if(t.matches('[data-wr-second]'))d2=t.value
  else if(k&&Object.hasOwn(blank,k)){
   fields[k]=k==='size'?+t.value:t.value;fields.page=1
   table();store();return
  }else return
  fields.page=1;render();store()
 })
 root.addEventListener('input',ev=>{
  const t=ev.target
  if(t.matches('[data-wr-find]'))fields.q=t.value
  else if(t.matches('input[data-wr-field]'))fields[t.dataset.wrField]=t.value
  else return
  fields.page=1;table();store()
 })
 root.addEventListener('click',ev=>{
  const el=ev.target.closest('button')
  if(!el||el.closest('.wr-extra')&&tab==='audit')return
  const data=el.dataset
  if(data.wrPerson){
   player=data.wrPerson
   root.querySelector('.wr-on')?.classList.remove('wr-on')
   el.closest('tr').classList.add('wr-on')
   detail();root.querySelector('.wr-card').scrollIntoView({block:'nearest'})
  }else if(data.period||data.wrPeriod){
   period=data.period||data.wrPeriod
   if(period==='month')selectMonths()
   fields.page=1;render()
   if(data.period)root.querySelector('.wr-card')?.scrollIntoView({block:'nearest'})
  }
  else if(data.wrGroup){switchGroup(data.wrGroup);render()}
  else if(data.wrOpen){switchGroup(data.wrOpen,data.wrDate);tab='list';render()}
  else if(data.wrTab){tab=data.wrTab;fields.page=1;render()}
  else if(data.wrPage){fields.page=+data.wrPage;table()}
  else if(data.wrOrder){fields[data.wrOrder]=!fields[data.wrOrder];fields.page=1;render()}
  else if(data.wrSort){
   if(fields.order===data.wrSort)fields.desc=!fields.desc
   else{fields.second=fields.order;fields.reverse=fields.desc;fields.order=data.wrSort;fields.desc=false}
   fields.page=1;render()
  }
  else if(el.hasAttribute('data-wr-clear')){Object.assign(fields,blank);render()}
  else if(el.hasAttribute('data-wr-swap')){[d1,d2]=[d2,d1];fields.page=1;render()}
  else return
  store()
 })
 render()
 return ()=>typeof summary==='function'?summary():summary
}
window.rbWorld={mount}
})()
