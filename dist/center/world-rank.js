// Compare published rankings by source ID.
;(()=>{
'use strict'
const titles={open:'โอเพน',men:'ชาย',women:'หญิง',juniors:'เยาวชนโอเพน',boys:'เยาวชนชาย',girls:'เยาวชนหญิง',MS:'ชายเดี่ยว',WS:'หญิงเดี่ยว',MD:'ชายคู่',WD:'หญิงคู่',XD:'คู่ผสม','Youth-MS':'เยาวชนชายเดี่ยว','Youth-WS':'เยาวชนหญิงเดี่ยว'}
const tour={AF:'IFAF · แฟลกฟุตบอลทีมชาติ',BOX:'WBA · อันดับผู้ท้าชิง',MT:'WBC MuayThai · อันดับผู้ท้าชิง',SN:'สนุกเกอร์ · วันที่จัดทำบัญชี snooker.org',MMA:'UFC · คะแนนโหวตสื่อ · ปอนด์ต่อปอนด์',CH:'FIDE · Standard',BB:'FIBA',FB:'FIFA',FS:'FIFA Futsal',VB:'FIVB',BV:'วอลเลย์บอลชายหาด',BS:'WBSC',CR:'ICC · ODI',BD:'BWF',TT:'ITTF',RG:'World Rugby',IH:'IIHF',TN:'ATP / WTA'}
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
  return []
 }
 const doc=await load(code,ctx.force)
 if(!root.isConnected)return []
 const keys=Object.keys(doc).sort((a,b)=>Object.keys(titles).indexOf(cat(a))-Object.keys(titles).indexOf(cat(b)))
 const combat=['MT','BOX'].includes(code),chess=code==='CH',monthly=chess||code==='IH',unit=chess?'Elo':code==='CR'?'Rating':code==='SN'?'เงินรางวัล (£)':'คะแนน'
 let player=params.get('player')||'',q='',period=params.get('month')==='1'?'month':'week'
 let group=code+'-'+params.get('group')
 if(!keys.includes(group))group=(player&&keys.find(k=>Object.values(doc[k]).some(s=>s.rows.some(r=>r[1]===player))))||keys[0]
 let d1=params.get('week1'),d2=params.get('week2'),summary=[]
 let book,dates,refs,maps
 function pick(key){
  group=key;book=doc[group];dates=Object.keys(book).sort()
  maps=new Map(dates.map(d=>[d,new Map(book[d].rows.map(row=>[String(row[1]),row]))]))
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
  if(!player)player=String(book[refs.get(d2)].rows[0][1])
 }
 pick(group)
 function store(){
  if(!root.isConnected)return
  const url=new URL(location.href)
  for(const [k,v] of Object.entries({sport:code,week1:d1,week2:d2,group:cat(group),player,month:period==='month'?'1':''}))v?url.searchParams.set(k,v):url.searchParams.delete(k)
  history.replaceState(history.state,'',url)
 }
 function render(){
  const options=[...refs.keys()].reverse().map(d=>[d,fmt(d)])
  const a=book[refs.get(d1)],b=book[refs.get(d2)],note=code==='AF'?'วันที่เริ่มใช้ของ IFAF · อันดับประจำปีสำหรับแฟลกฟุตบอลเท่านั้น':code==='MT'?'วันที่ตัดผลของ WBC MuayThai · ข้ามชื่อที่ซ้ำและมีอันดับขัดแย้งกัน · เทียบตามชื่อและประเทศในรุ่นเดียวกัน':code==='BOX'?'วันที่จัดอันดับของ WBA · เฉพาะผู้ท้าชิงที่มีรหัสนักชก · เว้นอันดับที่ไม่มีผู้ครอง':monthly?'อันดับรายเดือน · สัปดาห์อ้างอิงใช้ค่าจากฉบับเดือนนั้น':'แสดงเฉพาะวันประกาศที่มีในคลัง'
  const source=s=>`<a href="${esc(s.source)}" target="_blank" rel="noopener noreferrer">${fmt(s.date,monthly)} · ${({guide:'TableTennis.Guide',archive:'คลัง Wikipedia',official:'ประกาศทางการ',derived:'คำนวณจากไฟล์ FIDE',tour:'คลังทัวร์',wiki:'Wikipedia',month:'Wikipedia'})[s.mode]||'ต้นทาง'}</a>`
  root.innerHTML=`<section class="box wr-box"><div class="wr-head"><h2>${tour[code]} · ${label(group)}</h2><span>${dates.length} ฉบับ · ${fmt(dates[0],monthly)} – ${fmt(dates.at(-1),monthly)}</span></div>
   ${combat?`<div class="wr-picks"><label>เพศและรุ่นน้ำหนัก<select data-wr-division>${opt(keys.map(k=>[k,label(k)]),group)}</select></label></div>`:`<div class="wr-tabs">${keys.map(k=>`<button data-wr-group="${k}" aria-pressed="${k===group}">${label(k)}</button>`).join('')}</div>`}
   <div class="wr-picks"><label>สัปดาห์อ้างอิง #1<select data-wr-first>${opt(options,d1)}</select></label><button data-wr-swap aria-label="สลับสัปดาห์">⇄</button><label>สัปดาห์อ้างอิง #2<select data-wr-second>${opt(options,d2)}</select></label><label>ค้นหา<input type="search" placeholder="ชื่อ หรือประเทศ" data-wr-find value="${esc(q)}"></label></div>
   <p>${[a,b].map((s,i)=>`#${i+1} มี ${s.rows.length} ${code==='BV'?'คู่':'รายการ'} ถึงอันดับ ${Math.max(...s.rows.map(r=>r[0]))}${s.collectedAt?' · เก็บ '+esc(new Date(s.collectedAt).toLocaleString('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok'}))+' น.':''}`).join('　|　')}<br>เทียบเฉพาะ${code==='BV'?'คู่เดิม':'รหัสที่ตรงกัน'}ทั้งสองฉบับ · นอกขอบเขตตารางไม่ถือว่าอันดับตก</p>
   <p>${note} · การเปลี่ยนแปลง = อันดับเดิม (#1) ลบอันดับใหม่ (#2)</p>
   <div class="wr-head"><span>#1 ${source(a)}　#2 ${source(b)}</span><span class="wr-total"></span></div>
   ${dates.length===1?'<p>พบเพียงฉบับเดียว ยังเปรียบเทียบการเปลี่ยนแปลงไม่ได้</p>':a.date===b.date?'<p>ทั้งสองช่วงอ้างอิงฉบับเดียวกัน</p>':''}
   <div class="wr-missing" role="status"></div><div class="wr-list" tabindex="0"></div><p>เลือกชื่อเพื่อดูกราฟ · — ไม่พบในฉบับที่เทียบ หรือยังไม่มีข้อมูลยืนยัน</p></section>
   <section class="box wr-box wr-card"></section>
   <div class="wr-about">${chess?'อันดับคำนวณใช้ผู้เล่น Active ตามไฟล์ FIDE Standard และให้อันดับร่วมเมื่อ Elo เท่ากัน จึงอาจต่างจากลำดับใน Top 100 ทางการ · เยาวชนใช้ปีเกิดที่อายุไม่เกิน 20 ปีในปีนั้น · โอเพนรวมทุกเพศ':''}
   ${['wiki','archive','month'].includes(a.mode)||['wiki','archive','month'].includes(b.mode)?'รวบรวมและจัดรูปแบบจากผู้เขียน Wikipedia · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a> · ขอบเขตจำกัดตามตารางที่เผยแพร่':''}
   ${code==='TN'?'อันดับในคลัง ATP / WTA เฉพาะผู้เล่นที่มีรหัสและอันดับ 1–500 ในแต่ละฉบับ':''}</div>`
  table()
  detail()
 }


 function table(){
  const a=maps.get(refs.get(d1)),b=maps.get(refs.get(d2)),same=refs.get(d1)===refs.get(d2)
  const names=[...new Set([...b.keys(),...a.keys()])].filter(id=>[id,...(b.get(id)||a.get(id)).slice(2,5)].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
  const heads=['อันดับ #2','ชื่อ / ทีม','อันดับ #1','เปลี่ยน',unit+' #1',unit+' #2','ผลต่าง']
  summary=[[...heads,'ประเทศ / สหพันธ์','วันที่อ้างอิง #1','วันที่อ้างอิง #2','ฉบับ #1','ฉบับ #2','แหล่ง #1','แหล่ง #2','รายการ','ประเภท','เก็บฉบับ #1 (UTC)','เก็บฉบับ #2 (UTC)','รหัส']]
  const body=names.map(id=>{
   const x=a.get(id),y=b.get(id),r=y||x,delta=!same&&x&&y?x[0]-y[0]:null
   const diff=!same&&Number.isFinite(y?.[3])&&Number.isFinite(x?.[3])?+(y[3]-x[3]).toFixed(3):null
   summary.push([y?.[0],r[2],x?.[0],delta,x?.[3],y?.[3],diff,r[4],d1,d2,monthly?refs.get(d1).slice(0,7):refs.get(d1),monthly?refs.get(d2).slice(0,7):refs.get(d2),book[refs.get(d1)].source,book[refs.get(d2)].source,tour[code],label(group),book[refs.get(d1)].collectedAt,book[refs.get(d2)].collectedAt,id])
   return `<tr class="${player===id?'wr-on':''}"><td>${num(y?.[0])}</td><td><button data-wr-person="${esc(id)}">${esc(r[2])}</button> <small>${esc(r[4])}</small></td><td>${num(x?.[0])}</td><td>${move(delta)}</td><td>${num(x?.[3])}</td><td><b>${num(y?.[3])}</b></td><td>${move(diff)}</td></tr>`
  }).join('')
  root.querySelector('.wr-total').textContent=names.length+' รายการ'
  root.querySelector('.wr-list').innerHTML=body?`<table><thead><tr>${heads.map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead><tbody>${body}</tbody></table>`:'<p>ไม่พบข้อมูลตามคำค้น</p>'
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
  const link=chess||combat||['SN','MMA'].includes(code)||['TN','TT','BD'].includes(code)&&['MS','WS'].includes(cat(group))?`<a href="${esc(href)}" data-nav>ดูประวัตินักกีฬา</a>`:''
  const records=new Map()
  for(const [day,v] of refs){
   const month=period==='month'
   const key=month?day.slice(0,7):plus(day,-((new Date(day).getUTCDay()+6)%7))
   records.set(key,{tick:fmt(day,month),row:maps.get(v).get(player)})
  }
  const list=[...records.values()]
  const steps=list.map(({tick,row},i)=>{
   const prev=list[i-1]?.row
   const delta=row&&prev?prev[0]-row[0]:null
   const gap=Number.isFinite(row?.[3])&&Number.isFinite(prev?.[3])?+(row[3]-prev[3]).toFixed(3):null
   return `<tr><td>${esc(tick)}</td><td>${num(row?.[0])}</td><td>${move(delta)}</td><td>${num(row?.[3])}</td><td>${move(gap)}</td></tr>`
  }).reverse().join('')
  box.innerHTML=`<div class="wr-head"><h2>${esc(who[2])} <small>${esc(who[4])} ${who[5]?'· เกิด ค.ศ. '+esc(who[5]):''}</small></h2><span>${link}　${profile}</span></div>
   <div class="wr-tabs"><button data-period="week" aria-pressed="${period==='week'}">รายสัปดาห์</button><button data-period="month" aria-pressed="${period==='month'}">รายเดือน</button></div>
   <p>${monthly&&period==='week'?'จุดรายสัปดาห์อ้างอิงฉบับเดือนเดียวกัน ไม่มีการประกาศใหม่รายสัปดาห์':'ใช้ฉบับสุดท้ายที่มีในแต่ละช่วง'} · เรียงจากเก่าไปใหม่</p>
   <div class="wr-graphs" tabindex="0">${graph(list,0,'อันดับโลก',true)}${graph(list,3,unit,false)}</div>
   <h3>การเปลี่ยนแปลง${period==='month'?'รายเดือน':'รายสัปดาห์'}</h3>
   <p>เทียบกับแถวก่อนหน้าตามลำดับเวลาในคลัง · บางช่วงไม่มีการเผยแพร่หรือยังไม่มีข้อมูล</p>
   <div class="wr-list wr-history" tabindex="0"><table><thead><tr><th>ฉบับอ้างอิง</th><th>อันดับ</th><th>เปลี่ยน</th><th>${unit}</th><th>ผลต่าง</th></tr></thead><tbody>${steps}</tbody></table></div>`
  if(code==='BV'){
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
 root.addEventListener('change',ev=>{
  if(ev.target.matches('[data-wr-division]')){player='';q='';pick(ev.target.value)}
  else if(ev.target.matches('[data-wr-first]'))d1=ev.target.value
  else if(ev.target.matches('[data-wr-second]'))d2=ev.target.value
  else return
  render();store()
 })
 root.addEventListener('input',ev=>{if(ev.target.matches('[data-wr-find]')){q=ev.target.value;table()}})
 root.addEventListener('click',ev=>{
  const el=ev.target.closest('button')
  if(!el)return
  const data=el.dataset
  if(data.wrPerson){
   player=data.wrPerson
   root.querySelector('.wr-on')?.classList.remove('wr-on')
   el.closest('tr').classList.add('wr-on')
   detail();root.querySelector('.wr-card').scrollIntoView({block:'nearest'})
  }else if(data.period){period=data.period;detail()}
  else if(data.wrGroup){player='';q='';pick(data.wrGroup);render()}
  else if(el.hasAttribute('data-wr-swap')){[d1,d2]=[d2,d1];render()}
  else return
  store()
 })
 render()
 return ()=>summary
}
window.rbWorld={mount}
})()
