// The comparison index only stores references. Scores always come from season packets.
;(()=>{
'use strict'
const bookKey='rallybook:observed:1',cache=new Map()
function saved(){try{return JSON.parse(localStorage.getItem(bookKey)||'[]')}catch{return []}}
function actions(r,{path,escape:e,reset}){
 const next=(hub,opts)=>e(path({...reset,hub,sport:r.code,...opts}))
 const compare=`<a data-nav href="${next('duel',{a:r.a,b:r.b})}">H2H</a>`
 const line=r.prices||r.history?.closing
 let save=''
 if(line){
  const row={code:r.code,id:r.id,a:r.a,b:r.b,date:r.date,league:r.league,start:r.start,prices:line,provider:r.provider||r.history?.provider,book:r.prices?r.book:r.history.book,at:r.prices?r.at:r.history.closeAt,tickAt:r.tickAt,checkedAt:r.checkedAt,phase:r.prices?r.phase:'close'}
  save=`<button type="button" data-save-price="${e(JSON.stringify(row))}">☆ บันทึกราคา</button>`
 }
 return `<div class="px-links">${compare}${save}</div>`
}
document.addEventListener('click',event=>{
 const btn=event.target.closest('[data-save-price]')
 if(!btn)return
 try{
  const x=JSON.parse(btn.dataset.savePrice),list=saved()
  list.unshift({...x,savedAt:new Date().toISOString()})
  localStorage.setItem(bookKey,JSON.stringify(list))
  btn.textContent='✓ บันทึกในเครื่องแล้ว'
  btn.disabled=true
 }catch{btn.textContent='พื้นที่บันทึกไม่พร้อม'}
})
const safeDay=d=>/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d).toISOString().startsWith(d)
async function file(k,api){
 if(!cache.has(k)){
  if(cache.size>=7)cache.delete(cache.keys().next().value)
  cache.set(k,api.data(k,api.force?'?v='+Date.now():'').catch(err=>{cache.delete(k);throw err}))
 }
 return cache.get(k)
}
function pager(rows,api,size=30){
 const {select,p,num}=api,last=Math.ceil(rows.length/size)||1
 const page=Math.max(1,Math.min(last,parseInt(p.get('page'))||1))
 const nav=last>1?`<nav class="px-pages">${page>1?select({page:page-1},'‹ ก่อนหน้า'):''}<span>หน้า ${num(page)} / ${num(last)}</span>${page<last?select({page:page+1},'ถัดไป ›'):''}</nav>`:''
 return [rows.slice((page-1)*size,page*size),nav]
}
function summary(root,api,pairs){
 if(!root.isConnected)return
 document.getElementById('metrics').innerHTML=pairs.map(([n,t])=>`<div><b>${api.num(n)}</b>${t}</div>`).join('')
}
function bind(root,api){
 root.onchange=e=>{
  const t=e.target
  if(t.matches('[data-choose]'))api.navigate(api.path({[t.name]:t.value,match:null,...(t.name==='country'?{league:null}:{})}))
 }
 root.onsubmit=e=>{
  e.preventDefault()
  api.navigate(api.path({...Object.fromEntries(new FormData(e.target)),match:null}))
 }
}
const opts=(options,k,e)=>options.map(([v,t])=>`<option value="${e(v)}"${k===v?' selected':''}>${e(t)}</option>`).join('')
const title=r=>[r.country,r.league].filter(Boolean).join(' · ')
function report(rows,api){
 return rows.length?[['กีฬา','ประเทศ','ลีก','วันที่','เวลาไทย','A','Elo A','B','Elo B','ผล','สถานะ','ชนะ','อันดับก่อนแข่ง A','อันดับก่อนแข่ง B','อันดับล่าสุด A','อันดับล่าสุด B','ราคา A','X','ราคา B','เจ้ามือ','ออก (ไทย)','อัปเดต (ไทย)','ตรวจ (ไทย)','เปิด (ไทย)','ปิด (ไทย)','ที่มา'],...rows.map(r=>[api.sports[r.code][1],r.country,r.league,r.date,r.start?api.time(r.start):'',r.a,r.elo?.[0],r.b,r.elo?.[1],r.score,api.states[api.state(r)],r.winner==='draw'?'เสมอ':r.winner==='a'||r.winner==='b'?r[r.winner]:'',r.rankA,r.rankB,r.positions?.[0]?.[0],r.positions?.[1]?.[0],r.prices?.[0],r.prices?.length===3?r.prices[1]:'',r.prices?.at(-1),r.book,api.quoteTime(r.at),api.quoteTime(r.tickAt),api.quoteTime(r.checkedAt),api.quoteTime(r.history?.openAt),api.quoteTime(r.history?.closeAt),r.source])]:[]
}
async function hydrate(items,index,api){
 const requests=new Map(),rows=new Array(items.length)
 for(const [i,[day,entry]] of items.entries()){
  const m=index.editions[entry[2]],part=m[5][Math.floor(entry[3]/index.block)]
  if(!/^sn-[A-Z]{2,3}-\d+$/.test(part))throw Error('Archive key')
  if(!requests.has(part))requests.set(part,[])
  requests.get(part).push([i,day,entry,m])
 }
 const tasks=[...requests.entries()]
 async function pull(){
  while(tasks.length){
   const [part,batch]=tasks.shift(),pack=await file(part,api)
   for(const [i,day,[a,b,,pos],[id,division,country,league,season]] of batch){
    const r=pack[id]?.[pos%index.block]
    if(!r||r.a!==index.teams[a]||r.b!==index.teams[b]||r.date!==day){cache.clear();throw Error('Season changed')}
    rows[i]={...r,code:index.code,country,league,season,url:api.path({...api.reset,hub:'seasons',sport:index.code,edition:id,division,q:r.id})}
   }
  }
 }
 await Promise.all(Array.from({length:Math.min(4,tasks.length)},pull))
 return rows
}
const unique=items=>[...new Set(items.filter(Boolean))].sort((a,b)=>a.localeCompare(b,'th'))


async function timeline(root,c,api){
 const {p,today,escape:e,iso,select,num,fixture,state,sports}=api
 const day=safeDay(p.get('day'))?p.get('day'):today,shift=n=>iso(Date.parse(day)+86400000*n)
 const meta=await file('index',api),old=day<meta.fromDay
 const dayLabel=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{weekday:'short',day:'numeric',month:'short',timeZone:'Asia/Bangkok'})
 const dates=`<div class="px-days">${select({day:shift(-7)},'‹ 7 วัน') + Array.from({length:7},(_,i)=>shift(i-3)).map(d=>select({day:d},d===today?'วันนี้':dayLabel.format(new Date(d)),day===d)).join('') +select({day:shift(7)},'7 วัน ›')}</div>`
 let list=[]
 if(old&&c){
  const idx=await file('meet-'+c,api)
  list=await hydrate((idx.events[day]||[]).map(r=>[day,r]),idx,api)
  await window.rbPositions?.load(c,api.force)
  for(const r of list)r.positions=[0,1].map(i=>window.rbPositions?.lookup(c,r,i))
 }else if(!old){
  const schedule=await file('schedule',api)
  list=schedule.rows.filter(r=>(!c||r.code===c)&&r.date===day)
 }
 const area=p.get('country')||'',league=p.get('league')||'',k=p.get('range')||'',q=p.get('q')||''
 const countries=unique([area,...list.map(r=>r.country)])
 const leagues=unique([league,...list.filter(r=>!area||area===r.country).map(r=>r.league)])
 const rows=list.filter(r=>(!area||area===r.country)&&(!league||league===r.league)&&[r.a,r.b,r.country,r.league].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
 const filter=[['','ทั้งหมด'],['live','กำลังแข่ง'],['scheduled','ยังไม่แข่ง'],['completed','จบแล้ว'],['review','รอผล'],['priced','มีราคา']]
 const fits=(r,v)=>!v||v==='priced'&&r.prices||v==='review'&&['unconfirmed','postponed'].includes(state(r))||state(r)===v
 const filters=filter.map(([v,t])=>select({range:v},t+' '+num(rows.filter(r=>fits(r,v)).length),v===k)).join('')
 const byTime=p.get('sort')==='time'
 const results=rows.filter(r=>fits(r,k)).sort((a,b)=>(byTime?0:title(a).localeCompare(title(b),'th'))||((Date.parse(a.start)||Infinity)-(Date.parse(b.start)||Infinity))||title(a).localeCompare(title(b),'th'))
 const [page,nav]=pager(results,api)
 const picks=`<form class="px-filters">
 <label>วันที่แข่งขัน<input name="day" type="date" value="${day}" data-choose></label>
 <label>ประเทศ<select name="country" data-choose><option value="">ทุกประเทศ</option>${opts(countries.map(t=>[t,t]),area,e)}</select></label>
 <label>ลีก / ทัวร์นาเมนต์<select name="league" data-choose><option value="">ทุกลีก</option>${opts(leagues.map(t=>[t,t]),league,e)}</select></label>
 <label>ค้นหาคู่แข่งขัน<input name="q" value="${e(q)}" placeholder="ชื่อทีม หรือนักกีฬา"></label><button>ค้นหา</button>${select({country:null,league:null,q:null,range:null,day:null},'วันนี้')}</form>`
 const sections=[]
 for(const row of page){
  const group=sections.at(-1)
  if(group&&group[0].code===row.code&&title(group[0])===title(row))group.push(row)
  else sections.push([row])
 }
 const head=list=>`<div class="card-h">${select({league:list[0].league,sport:list[0].code,country:list[0].country},e(title(list[0])))}<small>${sports[list[0].code][1]}</small></div>`
 const empty=old&&!c?'เลือกกีฬาเพื่อดูวันย้อนหลังจากคลังรายฤดูกาล':'ไม่มีคู่แข่งขันที่ตรงกับตัวกรองในวันนี้'
 root.innerHTML=picks+dates+`<nav class="px-options">${filters}</nav>
 <div class="rb-pos-guide">${window.rbPositions?.legend||''}</div><div class="px-caption"><b>${api.date(day)} · ${num(results.length)} นัด</b><span>${select({sort:null},'แยกลีก',!byTime)} ${select({sort:'time'},'เรียงเวลา',byTime)}</span></div>
 ${sections.map(g=>`<section class="box px-day">${head(g)}${g.map(fixture).join('')}</section>`).join('')||`<p class="empty">${empty}</p>`}${nav}`
 const el=root.querySelector('.px-days .selected')
 if(el)el.parentNode.scrollLeft=el.offsetLeft-el.parentNode.offsetLeft-el.parentNode.clientWidth/2+el.clientWidth/2
 summary(root,api,[[rows.length,'ทั้งหมด'],[rows.filter(r=>state(r)==='live').length,'กำลังแข่ง'],[rows.filter(r=>state(r)==='completed').length,'จบแล้ว']])
 return results.length?()=>report(results,api):[]
}


async function duel(root,c,api){
 const {p,escape:e,num,select,fixture,reset}=api
 const idx=await file('meet-'+c,api),{teams,events,editions}=idx
 const a=p.get('a')||'',b=p.get('b')||'',A=teams.indexOf(a),B=teams.indexOf(b)
 const n=['5','10','15','20','25','0'].includes(p.get('n'))?p.get('n'):'10'
 const scope=p.get('division')||'',venue=p.get('venue')||''
 const opponents=new Map(),games=[],next=[],formsA=[],formsB=[],leagues=new Map(),popular=new Map()
 const dates=Object.keys(events).sort().reverse()
 const perspective=(r,id)=>r[4]===3?'D':r[4]<1?'':(r[4]===1?r[0]:r[1])===id?'W':'L'
 const qty=Number(n)||Infinity
 for(const day of dates)for(const r of events[day]){
  const [x,y,m,,st,loc]=r
  if(A===-1){
   if(popular.size<1500)for(const id of [x,y])popular.set(id,(popular.get(id)||0)+1)
   continue
  }
  if(x!==A&&y!==A&&x!==B&&y!==B)continue
  const ed=editions[m]
  if(x===A||y===A){
   const other=x===A?y:x
   opponents.set(other,(opponents.get(other)||0)+1)
   if(!b||other===B)leagues.set(ed[1],[ed[2],ed[3],ed[6]!=='Unknown'?ed[6]:''].filter(Boolean).join(' · '))
  }
  if(scope&&scope!==ed[1])continue
  const court=id=>loc===2?'neutral':loc===1?x===id?'home':'away':'unknown'
  for(const [id,f] of [[A,formsA],[B,formsB]])if(st>0&&(x===id||y===id)&&(!venue||court(id)===venue)&&f.length<Math.min(qty,25))f.push(perspective(r,id))
  if((x!==A&&y!==A)||A===B||b&&(x!==B&&y!==B)||venue&&court(A)!==venue)continue
  if(st<0){if(day>=api.today)next.push([day,r]);continue}
  if(games.length<qty)games.push([day,r])
 }
 const [batch,nav]=pager(games,api,25)
 const rows=await hydrate(batch,idx,api)
 const upcoming=(await hydrate(next.slice(-3).reverse(),idx,api)).filter(r=>api.state(r)==='scheduled')
 const form=(t,f)=>`<div class="px-form"><b>${e(t)}</b><span>${f.map(x=>`<i class="px-${x}">${x}</i>`).join('')||'—'}</span></div>`
 const selectors=(A>=0&&A===B?'<p class="px-note">กรุณาเลือกคู่แข่งที่ต่างจากฝ่าย A</p>':'')+`<form class="px-filters">
 <label>ฝ่าย A<input required name="a" value="${e(a)}" list="px-a" placeholder="ทีม / นักกีฬา" autocomplete="off"><datalist id="px-a"></datalist></label>
 <a data-nav href="${e(api.path({...reset,a:b,b:a,n}))}" aria-label="สลับฝ่าย A และ B" ${!b?'hidden':''}>⇄</a>
 <label>ฝ่าย B<input name="b" value="${e(b)}" list="px-b" placeholder="เลือกคู่แข่ง" autocomplete="off"><datalist id="px-b"></datalist></label>
 <input type="hidden" name="division" value=""><input type="hidden" name="venue" value="">
 <button type="submit">เปรียบเทียบ</button>${select(reset,'ล้างค่า')}</form>`
 const filters=`<div class="px-filters"><label>รายการ<select name="division" data-choose><option value="">ทุกรายการ</option>${opts([...leagues],scope,e)}</select></label>
 <label>สนามของ A<select name="venue" data-choose>${opts([['','รวมทุกสนาม'],['home','เหย้า'],['away','เยือน'],['neutral','กลาง']],venue,e)}</select></label>
 <label>นัดล่าสุด<select name="n" data-choose>${opts(['5','10','15','20','25','0'].map(t=>[t,t==='0'?'ทั้งหมด':t+' นัด']),n,e)}</select></label></div>`
 const list=(A<0?popular:opponents)
 const sorted=[...list].sort((x,y)=>y[1]-x[1]).slice(0,18)
 const suggest=`<section class="box px-panel"><h3>${A<0?'เลือกทีม / นักกีฬา':'คู่แข่งที่พบ'}</h3><div class="px-grid">${sorted.map(([id,count])=>select({...reset,a:A<0?teams[id]:a,b:A<0?null:teams[id],n},e(teams[id])+(A<0?'':' · '+count))).join('')}</div></section>`
 const codes=games.map(([,r])=>perspective(r,A))
 const [w,d,l]=['W','D','L'].map(k=>codes.filter(v=>v===k).length)
 const rate=w+d+l?(100*w/(w+d+l)).toFixed(1)+'%':'—'
 const cards=rows.map((r,i)=>`<section class="box"><div class="card-h"><b>${e(title(r))} · ${e(r.season)}</b><span>${r.rankA||r.rankB?'#'+(r.rankA||'—')+' / #'+(r.rankB||'—')+' · ':''}${({W:'A ชนะ',D:'เสมอ',L:'A แพ้'})[perspective(batch[i][1],A)]||'ไม่ทราบผล'}</span></div>${fixture(r)}</section>`).join('')
 root.innerHTML=selectors+(A<0?(a?'<p class="empty">ไม่พบชื่อฝ่าย A ตรงกัน กรุณาเลือกจากรายชื่อ</p>':'')+suggest:
  filters+`<section class="box px-panel"><div class="px-caption"><b>${e(a)}${b?' พบ '+e(b):''}</b><b>อัตราชนะ A · ${rate}</b></div>
  <div class="px-split">${[[w,'W'],[d,'D'],[l,'L']].map(([v,k])=>`<span class="px-${k}" style="flex:${v}"></span>`).join('')}</div>
  <p>ผลยืนยัน ${num(w+d+l)} จาก ${num(games.length)} นัด · ฟอร์มแยกฝ่าย นัดล่าสุดอยู่ซ้ายสุด</p>
  ${form(a,formsA)}${b?form(b,formsB):''}
  <small>จับคู่จากชื่อเดียวกันในกีฬาเดียวกัน โปรดเลือกลีกเมื่อมีชื่อซ้ำ · ตัวกรองสนามใช้เฉพาะที่ทราบเหย้าและเยือน</small></section>
  ${upcoming.length?'<h3>นัดถัดไป</h3><section class="box">'+upcoming.map(fixture).join('')+'</section>':''}
  ${!b?suggest:''}<h3>${b?'ผลการพบกัน':'ประวัติการแข่งขัน'} · ${num(games.length)} นัด</h3>
  ${cards||'<p class="empty">ไม่พบผลตรงกับคู่และตัวกรองนี้</p>'}${nav}`)
 const sources=[teams,opponents.size?[...opponents.keys()].map(i=>teams[i]):teams]
 for(const [id,source] of [['a',sources[0]],['b',sources[1]]]){
  const input=root.querySelector('input[name='+id+']')
  const fill=()=>{
   const text=input.value.toLowerCase().trim(),out=[]
   for(const name of source)if(name.toLowerCase().includes(text)){out.push(name);if(out.length===65)break}
   root.querySelector('#px-'+id).innerHTML=out.map(name=>`<option value="${e(name)}"></option>`).join('')
  }
  input.oninput=fill;input.onfocus=fill
 }
 summary(root,api,A<0?[[teams.length,'ชื่อในคลัง'],[editions.length,'ฤดูกาล / ปี']]:[[w,'ชนะ'],[d,'เสมอ'],[l,'แพ้']])
 return rows.length?async()=>report(games.length>rows.length?await hydrate(games,idx,api):rows,api):[]
}


async function tracked(root,c,api){
 const {escape:e,select,p,quoteTime:t,num,phase,sports}=api
 const index=await file('observed',api),mine=p.get('mode')==='mine'
 const key=index.find(a=>a[0]===p.get('month'))?.[0]||index[0]?.[0]
 const sets=mine?saved().map(r=>({meta:r,quotes:[r]})):key?await file('observed-'+key,api):[]
 const query=p.get('q')||'',book=p.get('book')||''
 const source=sets.filter(r=>Object.hasOwn(sports,r.meta.code)&&(!c||c===r.meta.code))
 const books=unique(source.map(r=>r.meta.book))
 const all=source.filter(({meta:m})=>(!book||book===m.book)&&[m.a,m.b,m.league,m.book].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
 all.sort((a,b)=>b.quotes.at(-1).savedAt.localeCompare(a.quotes.at(-1).savedAt))
 const [page,nav]=pager(all,api,22)
 const heading=['บันทึก (ไทย)','ตรวจจากฟีด','ออกราคา','ปรับราคาล่าสุด','ช่วง','A','X','B']
 const cells=q=>[t(q.savedAt),t(q.checkedAt),t(q.at),t(q.tickAt),phase[q.phase]||'',q.prices[0],q.prices.length===3?q.prices[1]:'',q.prices.at(-1)]
 const rows=page.map(({meta:m,quotes})=>`<section class="box"><div class="card-h"><div><small>${e(m.league)} · ${e(m.date)}</small><br>${select({...api.reset,hub:'duel',sport:m.code,a:m.a,b:m.b},e(m.a)+' – '+e(m.b))}</div><b>${e(m.book)} · ${m.prices?.length===3||quotes[0].prices.length===3?'1X2':'A/B'}</b></div>
 <div class="px-scroll"><table><thead><tr>${heading.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${quotes.slice().reverse().map(q=>`<tr>${cells(q).map((v,i)=>`<td>${v===''?'—':e(i>=5?Number(v).toFixed(2):v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`)
 root.innerHTML=`<nav class="px-options">${select({mode:null,book:null},'ระบบเก็บล่วงหน้า',!mine)}${select({mode:'mine',book:null},'ที่บันทึกในเครื่อง',mine)}${select({...api.reset,hub:'fixtures',range:'priced'},'ดูราคาก่อนแข่ง →')}</nav>
 <form class="px-filters">${mine?'':`<label>เดือนที่บันทึก<select name="month" data-choose>${opts(index.map(r=>[r[0],r[0]]),key,e)}</select></label>`}
 <label>เจ้ามือ<select name="book" data-choose><option value="">ทั้งหมด</option>${opts(books.map(v=>[v,v]),book,e)}</select></label><label>ค้นหาทีมหรือรายการ<input name="q" value="${e(query)}"></label><button>ค้นหา</button></form>
 <p class="px-note">${mine?'บันทึกส่วนตัวเก็บในเบราว์เซอร์เครื่องนี้ กด ☆ ที่ราคาเพื่อเก็บพร้อมเวลา':'เก็บเฉพาะราคาก่อนเริ่มที่ฟีดให้มาเมื่อพบครั้งแรกหรือราคาเปลี่ยน'} · เวลาบันทึกเป็นคนละค่ากับเวลาเปิดและปิดตลาด · เวลาไทย UTC+7</p>
 ${rows.join('')||'<div class="empty">ยังไม่มีราคาที่บันทึกในตัวกรองนี้</div>'}${nav}`
 summary(root,api,[[all.length,'ชุดราคา'],[all.reduce((n,r)=>n+r.quotes.length,0),'บันทึก'],[new Set(all.map(r=>r.meta.book)).size,'เจ้ามือ']])
 return all.length?()=>[['กีฬา','รายการ','วันที่แข่ง','A','B','เจ้ามือ','ผู้ให้ข้อมูล',...heading],...all.flatMap(({meta:m,quotes})=>quotes.map(q=>[sports[m.code][1],m.league,m.date,m.a,m.b,m.book,m.provider,...cells(q)]))]:[]
}
async function mount(root,c,api){
 bind(root,api)
 return ({timeline,duel,tracked})[api.hub](root,c,api)
}
window.rbPulse={mount,actions,clear:()=>cache.clear()}
})()
