// One route for the tournament calendar, scheduled matches, results and A/B archive.
;(()=>{
'use strict'
const sports={FB:['football','ฟุตบอล'],TN:['tennis','เทนนิส'],BB:['basketball','บาสเกตบอล'],VB:['volleyball','วอลเลย์บอล'],BD:['badminton','แบดมินตัน'],BV:['beachvolleyball','วอลเลย์บอลชายหาด'],BS:['baseball','เบสบอล'],IH:['hockey','ฮอกกี้น้ำแข็ง'],AF:['americanfootball','อเมริกันฟุตบอล'],TT:['tabletennis','เทเบิลเทนนิส'],FS:['futsal','ฟุตซอล'],SN:['snooker','สนุกเกอร์'],CH:['chess','หมากรุก'],MMA:['mma','MMA'],BOX:['boxing','มวยสากล'],MT:['muaythai','มวยไทย'],HB:['handball','แฮนด์บอล'],RG:['rugby','รักบี้'],CR:['cricket','คริกเก็ต']}
const views={overview:'ภาพรวม',watch:'ติดตาม',timeline:'รายวัน',duel:'H2H',world:'อันดับโลก',athletes:'นักกีฬา',fixtures:'โปรแกรมล่วงหน้า',calendar:'ปฏิทินทัวร์นาเมนต์',seasons:'คลังรายฤดูกาล',live:'กำลังแข่ง',pending:'รอยืนยัน / เลื่อน',results:'ผลล่าสุด',odds:'ราคา A/B',tracked:'บันทึกราคา'}
const states={cancelled:'ยกเลิก',scheduled:'ยังไม่แข่ง',completed:'จบแล้ว',live:'กำลังแข่ง',unconfirmed:'รอยืนยัน',postponed:'เลื่อนแข่ง'}
const phase={close:'ราคาปิด',pre:'ก่อนแข่ง',open:'ราคาเปิด',live:'ระหว่างแข่ง',archive:'ย้อนหลัง',unknown:'ไม่ระบุช่วง'}
const $=s=>document.getElementById(s), codes=Object.keys(sports), num=n=>(n||0).toLocaleString('en-US')
const escape=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const icon=c=>`<svg aria-hidden="true"><use href="/center/sport-icons.svg#${sports[c][0]}"/></svg>`
const fmt=options=>new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',...options})
const dateFmt=fmt({day:'numeric',month:'short',year:'numeric'}),timeFmt=fmt({hour:'2-digit',minute:'2-digit'}),dayFmt=fmt({weekday:'short',day:'numeric',month:'short'})
const secondFmt=fmt({hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
const date=d=>d&&Number.isFinite(Date.parse(d))?dateFmt.format(new Date(d)):''
const time=d=>timeFmt.format(new Date(d)),stamp=d=>d&&date(d)?date(d)+' '+time(d):''
const explicit=d=>typeof d==='string'&&/T\d\d:\d\d.*(?:Z|[+-]\d\d:?\d\d)$/i.test(d)&&Number.isFinite(Date.parse(d))
const quoteTime=d=>explicit(d)?date(d)+' '+secondFmt.format(new Date(d)):''
const iso=t=>new Date(t+25200000).toISOString().slice(0,10)
const country=r=>r.country||'ไม่ระบุภูมิภาค'
const ext=(url,label)=>/^https:\/\/[^/]/.test(url||'')?`<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(label)} →</a>`:escape(label)
function path(changes={}){
 const params=new URLSearchParams(location.search)
 for(const [k,v] of Object.entries({page:null,...changes})) v?params.set(k,v):params.delete(k)
 return '/sports-center.html?'+params
}
const select=(v,label,active=false)=>`<a data-nav href="${escape(path(v))}"${active?' class="selected" aria-current="page"':''}>${label}</a>`
// A sport change clears rank criteria from the previous federation.
const rankingReset=Object.fromEntries('q country status direction lo hi order second desc reverse page size'.split(' ').map(k=>['wr_'+k,null]))
const reset={...rankingReset,fqFeed:null,fqYear:null,fqType:null,fqQ:null,fqSort:null,fcCompare:null,fcLast:null,fcFrom:null,fcTo:null,fcVenue:null,fcUse:null,fcMetric:null,fcScope:null,fcView:null,fcClub:null,fcRef:null,fcTab:null,fcYear:null,fcCode:null,fcClassic:null,fcGround:null,fcQ:null,fcRole:null,fcMatch:null,fcFocus:null,fcPos:null,fcData:null,fcTeam:null,fcLeague:null,hxSide:null,hxMode:null,hxLayout:null,hxDates:null,hxFrom:null,hxTo:null,wrTab:null,daily:null,clubset:null,cal:null,slot:null,ranking:null,panel:null,carryDay:null,carryLeague:null,carryCountry:null,carryDivision:null,carryEdition:null,aid:null,bid:null,apq:null,apt:null,apfilter:null,aplimit:null,apyear:null,apopp:null,aprole:null,apsize:null,a:null,b:null,group:null,player:null,team:null,athlete:null,n:null,venue:null,month:null,sort:null,week1:null,week2:null,ref1:null,ref2:null,from:null,to:null,at:null,mode:null,book:null,match:null,block:null,division:null,season:null,edition:null,day:null,q:null,country:null,league:null,range:null}
const groupParams=r=>({sport:r.code,country:country(r),league:r.league})
let index,schedule,archive,generation=0,exportRows=[],now,today,revision
const participant=v=>/^(?:TBD|TBA|Unknown)(?: Home| Away)?$/i.test(v.trim())?'รอประกาศคู่แข่ง':v
async function data(file,bust=''){
 const url='/api/data/center/data/tour/'+file+'.json.gz'
 let res=await fetch(url+bust,{cache:'no-store'})
 if(!res.ok&&[404,502,503,504].includes(res.status)){
  await new Promise(resolve=>setTimeout(resolve,1200))
  res=await fetch(url+'?retry='+Date.now(),{cache:'no-store'})
 }
 if(!res.ok)throw Error('โหลดข้อมูลไม่สำเร็จ')
 const raw=new Uint8Array(await res.arrayBuffer())
 if(raw[0]===31&&raw[1]===139)return new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).json()
 return JSON.parse(new TextDecoder().decode(raw))
}
function state(r){
 if(r.status==='scheduled'&&(r.start?Date.parse(r.start)<=now:r.date<today))return 'unconfirmed'
 const seen=r.matchCheckedAt||r.checkedAt
 if(r.status==='live'&&(seen?now-Date.parse(seen)>14400000:!r.start||now-Date.parse(r.start)>28800000))return 'unconfirmed'
 return r.status
}
function chipList(prices,winner){
 const keys=prices.length===3?['a','draw','b']:['a','b']
 return '<div class="chips">'+prices.map((v,i)=>{
  const result=winner?(winner===keys[i]?'win':winner==='draw'&&keys.length===2?'draw':'lose'):''
  return `<span class="${result}"><i>${keys[i]==='draw'?'X':keys[i].toUpperCase()}</i> ${v.toFixed(2)}</span>`
 }).join('')+'</div>'
}
const hasLine=values=>Array.isArray(values)&&[2,3].includes(values.length)&&values.every(v=>Number.isFinite(v)&&v>0)
const historyComplete=r=>hasLine(r.history?.opening)&&hasLine(r.history.closing)&&r.history.opening.length===r.history.closing.length
const historyTimed=r=>historyComplete(r)&&explicit(r.history.openAt)&&explicit(r.history.closeAt)&&Date.parse(r.history.openAt)<=Date.parse(r.history.closeAt)
const hasPrices=r=>!!r.prices||hasLine(r.history?.closing)
const splitLine=line=>hasLine(line)?[line[0],line.length===3?line[1]:'',line.at(-1)]:['','','']
const historyFields=['เจ้ามือในประวัติ','ราคาเปิด A','ราคาเปิด X','ราคาเปิด B','เวลาเปิด (UTC+7)','ราคาปิด A','ราคาปิด X','ราคาปิด B','เวลาปิด (UTC+7)','อัปเดตราคาล่าสุด (UTC+7)','แหล่งประวัติราคา','ลิงก์ประวัติราคา']
function historyCells(r){
 const h=r.history||{}
 return [h.book||'',...splitLine(h.opening),quoteTime(h.openAt),...splitLine(h.closing),quoteTime(h.closeAt),quoteTime(h.lastAt),h.provider||'',h.source||'']
}
const priceHistory={complete:historyComplete,timed:historyTimed,priced:hasPrices,fields:historyFields,cells:historyCells,stamp:quoteTime}
function quotePanel(r){
 const h=r.history
 if(!h||!hasLine(h.closing))return ''
 const row=(label,prices,at)=>{
  const valid=hasLine(prices)
  const clock=quoteTime(at)
  const value=valid?chipList(prices,r.winner):'<span class="quote-none">ไม่พบราคาเปิด</span>'
  return `<div class="quote-step"><div><b>ราคา${label}</b>${value}</div><small>${clock?`<time datetime="${escape(at)}">${clock}</time> น.`:valid?'ไม่ระบุเวลา'+label:'—'}</small></div>`
 }
 const last=quoteTime(h.lastAt)
 const book=escape(h.book||'ไม่ระบุเจ้ามือ')
 const change=last?`<small class="quote-last">อัปเดตราคาล่าสุด ${last} น. · ใช้เวลาปิดเฉพาะที่ต้นทางยืนยัน</small>`:''
 return `<section class="quote-history" aria-label="ประวัติราคาเปิดและปิด">
   <div class="quote-source"><b>${book}</b><small>${ext(h.source,h.provider||'ดูต้นทาง')} · เวลาไทย</small></div>
   ${row('เปิด',h.opening,h.openAt)}${row('ปิด',h.closing,h.closeAt)}${change}
 </section>`
}
function chips(r){
 if(!r.prices)return hasPrices(r)?'':'<span class="missing">ยังไม่มีราคา A/B จากแหล่งข้อมูล</span>'
 const at=quoteTime(r.at),tick=quoteTime(r.tickAt),checked=quoteTime(r.checkedAt)
 const timing=at?'ออกราคา '+at:tick?'อัปเดตราคาล่าสุด '+tick:'ไม่ระบุเวลาออกราคา'
 return chipList(r.prices,r.winner)+`<div class="stamp">${ext(r.source,r.book)} · ${phase[r.phase]||phase.unknown} · ${timing}${checked?' · ตรวจ '+checked:''}</div>`
}
function otherBooks(r){
 if(!r.otherBooks?.length)return ''
 return `<details class="quote-more"><summary>เปรียบเทียบอีก ${num(r.otherBooks.length)} เจ้ามือ</summary>${r.otherBooks.map(history=>quotePanel({history,winner:r.winner})).join('')}</details>`
}
function fixture(r){
 const s=state(r),kind=r.timeBasis==='event'?'เริ่มรายการ ':r.timeBasis==='round'?'เริ่มรอบ ':''
 const score=['live','completed'].includes(s)&&r.score?r.score:r.winner?({a:'A ชนะ',b:'B ชนะ',draw:'เสมอ'})[r.winner]:'VS'
 const side=k=>{
  const name=participant(r[k]),label=escape(name),c=r.code
  const solo=['CH','TN','BD','SN','MMA','BOX','MT','TT'].includes(c)
  const route=solo?window.rbAthletes.url(c,r[k],'',r[k+'Id']||''):path({...reset,hub:'duel',sport:c,a:r[k],aid:r[k+'Key']||r[k+'Id'],country:r.country,league:r.league})
  const rating=c==='CH'&&r.elo?.[k==='a'?0:1],id=r[k+'Id']
  const mark=rating?`<small class="elo-note">Elo ${Number(rating)}</small>`:''
  return `<b class="${r.winner===k?'win':''}"><i>${k.toUpperCase()}</i> ${r.positions?window.rbPositions?.badge(c,r,k==='a'?0:1)||'':''}${c&&name===r[k]?`<a data-nav href="${escape(route)}">${label}</a>`:label} ${mark&&id?`<a data-nav href="${escape(path({...reset,hub:'world',sport:'CH',player:id}))}">${mark}</a>`:mark}</b>`
 }
 const stages=[r.ht&&'HT '+r.ht.join('–'),r.et&&'ET '+r.et.join('–'),r.pen&&'จุดโทษ '+r.pen.join('–'),r.periods?.map(pair=>pair.join('–')).join(' / ')].filter(Boolean)
 const result=`${escape(score)}<small>${states[s]}</small>${stages.length?'<small>'+escape(stages.join(' · '))+'</small>':''}`
 const pair=`<div class="versus">${side('a')}<strong>${r.url?`<a href="${escape(r.url)}">${result}</a>`:result}</strong>${side('b')}</div>`
 const links=r.code?window.rbPulse.actions(r,{path,escape,reset})+window.rbDesk.button(r,escape):''

 return `<article class="fixture"><time>${date(r.date)}<small>${r.start?kind+time(r.start)+' น.':r.dateBasis==='source'?'วันที่ตามต้นทาง':'ยังไม่ระบุเวลา'}</small>${r.matchSource?'<small>'+ext(r.matchSource,r.matchProvider)+'</small>':!r.prices&&r.provider?'<small>'+ext(r.source,r.provider)+'</small>':''}</time>${pair}<div class="price">${chips(r)}${links}</div>${quotePanel(r)}${otherBooks(r)}</article>`
}
function groups(rows){
 const map=new Map()
 for(const r of rows){
  const key=JSON.stringify([r.code,country(r),r.league])
  if(!map.has(key))map.set(key,[])
  map.get(key).push(r)
 }
 return [...map.values()]
}
function card(list,preview=false){
 const r=list[0],params=groupParams(r)
 const label=escape(r.league),subtitle=escape(sports[r.code][1]+' · '+country(r))
 return `<section class="box"><div class="card-h">${select(params,label)}<small>${subtitle}${preview?' · '+num(list.length)+' นัด':''}</small></div>${(preview?list.slice(0,3):list).map(fixture).join('')}${preview&&list.length>3?select(params,'ดูทั้งหมด '+num(list.length)+' นัด →').replace('data-nav','class="more" data-nav'):''}</section>`
}
function period(r){
 const link=r.count?select({...groupParams(r),hub:'fixtures'},num(r.count)+' นัด →'):ext(r.source,r.provider||'ดูต้นทาง')
 return `<article class="period"><div><b>${escape(r.league)}</b><span>${sports[r.code][1]} · ${escape(country(r))} · ${date(r.date)}${r.end!==r.date?' – '+date(r.end):''}${r.count?' · ช่วงนัดที่พบ':' · ปฏิทินผู้จัด'}</span></div>${link}</article>`
}
function options(id,values,selected,label){
 const set=new Set(values)
 if(selected)set.add(selected)
 $(id).innerHTML=`<option value="">${label}</option>`+[...set].sort((a,b)=>a.localeCompare(b,'th')).map(v=>`<option value="${escape(v)}">${escape(v)}</option>`).join('')
 $(id).value=selected
}

// The URL carries context even through tabs that do not use league filters.
function tabTarget(hub,c,p){
 const current=p.get('hub'),seasonal=current==='seasons'
 if(current===hub)return {hub,sport:c}
 const filtered=['timeline','fixtures','results','live','pending','odds','calendar'].includes(current)
 const edition=seasonal?window.rbYears.index?.active:null
 const division=seasonal?p.get('division'):filtered?null:p.get('carryDivision')
 const divisionMeta=edition||(division&&window.rbYears.index?.seasons?.find(m=>m.division===division))
 const area=seasonal||filtered?p.get('country'):p.get('carryCountry')
 const league=seasonal?divisionMeta?.league:filtered?p.get('league'):p.get('carryLeague')
 const day=p.get('day')||p.get('carryDay')
 const keep={carryDay:day,carryLeague:league,carryCountry:area,carryDivision:division,carryEdition:edition?.id||(!filtered&&!seasonal?p.get('carryEdition'):null)}
 const base={...reset,...keep,hub,sport:c}
 if(hub==='seasons')return {...base,country:area,division,edition:keep.carryEdition,league}
 if(['timeline','fixtures','results','live','pending','odds'].includes(hub))return {...base,country:area,league,day:hub==='timeline'?day:null}
 if(hub==='duel')return {...base,country:area,league}
 return base
}
function render(p,hub,code){
 now=Date.now();today=iso(now)
 const isOdds=hub==='odds',catalog=isOdds&&!code,calendar=hub==='calendar'
 // Kickoffs can pass between two publications. Recount without claiming a final.
 const countsNow={}
 if(!isOdds&&hub!=='seasons'){
  for(const c of codes)countsNow[c]={upcoming:0,pricedNext:0,live:0,tournaments:0,events:0,leagues:new Set()}
  for(const r of schedule.rows){
   const st=state(r),n=countsNow[r.code]
   if(st==='live')n.live++
   if(st!=='scheduled')continue
   n.upcoming++
   if(r.prices)n.pricedNext++
   n.leagues.add(country(r)+'|'+r.league)
  }
  for(const c of codes)countsNow[c].events=countsNow[c].tournaments=countsNow[c].leagues.size
  for(const r of schedule.events)if(r.end>=today)countsNow[r.code].events++
 }
 const lookup=(c,key)=>hub==='seasons'?(window.rbYears.index.sports[c]?.[key]??0):countsNow[c]?.[key]??index.sports[c][key],sum=key=>(code?[code]:codes).reduce((n,c)=>n+lookup(c,key),0)
 const counts={seasons:'leagues',fixtures:'upcoming',live:'live',results:'finished',odds:'priced',calendar:'events'}
 const q=p.get('q')||'',area=p.get('country')||'',league=p.get('league')||'',day=p.get('day')||'',range=p.get('range')||''
 const matchTerm=s=>s.toLowerCase().includes(q.trim().toLowerCase())
 const titles=hub==='seasons'?['ลีก / รายการ','ฤดูกาล / ปี','นัดในคลัง']:isOdds?['ราคา A/B','ล่วงหน้ามีราคา','นัดล่วงหน้า']:['นัดล่วงหน้า','ลีก / รายการ','มีราคา A/B']
 const metrics=hub==='seasons'?['leagues','seasons','total']:isOdds?['priced','pricedNext','upcoming']:['upcoming','tournaments','pricedNext']
 $('metrics').innerHTML=metrics.map((k,i)=>`<div><b>${num(sum(k))}</b>${titles[i]}</div>`).join('')
 $('heading').textContent=views[hub]+(code?' · '+sports[code][1]:' · ทุกกีฬา')
 document.title=$('heading').textContent+' · Rallybook'
 $('time').textContent='ข้อมูล ณ '+stamp(hub==='seasons'?window.rbYears.index.built:index.built)+' น. · เวลาไทย'
 const stay=(hub==='seasons'&&['linked','expanded','history','timed'].includes(range))||(isOdds&&['history','timed'].includes(range))
 const viewSport=c=>select({...reset,sport:c,range:stay?range:null},(c?icon(c)+sports[c][1]:'รวมทุกกีฬา')+`<small>${counts[hub]?num(c?lookup(c,counts[hub]):codes.reduce((total,k)=>total+lookup(k,counts[hub]),0)):''}</small>`,c===code)
 $('sports').innerHTML=['',...codes].map(viewSport).join('')
 $('tabs').innerHTML=Object.entries(views).map(([k,v])=>select(tabTarget(k,code,p),v,k===hub)).join('')
 if(code){
  const target=code==='TN'?'/sport-center.html?sport=tennis':code==='BD'?'/sport-center.html?sport=badminton':'/sports-center.html?sport='+code
  $('tabs').insertAdjacentHTML('beforeend',`<a href="${target}">ศูนย์กีฬา →</a>`)
 }
 for(const id of ['country','league','day'])$(id).parentNode.hidden=catalog
 if($('q').value!==q)$('q').value=q
 $('season').parentNode.hidden=hub!=='seasons'
 $('railInfo').textContent=hub==='seasons'?'จำนวนลีก':'19 กีฬา'
 if(hub==='seasons'){
  exportRows=window.rbYears.draw({p,code,$,num,escape,sports,select,fixture,date,time,stamp,state,states,phase,reset,country,options,icon,path,priceHistory})
  return
 }
 delete $('league').dataset.scope
 $('q').placeholder=catalog?'ค้นหาชนิดกีฬา':'ทีม นักกีฬา ลีก ทัวร์นาเมนต์'
 $('day').value=day
 const ranges=isOdds?{next:'ล่วงหน้า',past:'จบแล้ว',two:'A/B',three:'1X2',history:'มีราคาเปิด–ปิด',timed:'มีเวลาเปิด–ปิดครบ'}:hub==='fixtures'||calendar?{'7':'7 วัน','30':'30 วัน','90':'90 วัน'}:{}
 if(hub==='fixtures')ranges.priced='มีราคา A/B'
 $('range').innerHTML=catalog?'':select({range:null,day:null},'ทั้งหมด',!range&&!day)+Object.entries(ranges).map(([key,label])=>select({range:key,day:null},label,range===key)).join('')
 $('strip').innerHTML=hub==='fixtures'||hub==='results'?Array.from({length:7},(_,i)=>{
  const t=now+(hub==='results'?i-6:i)*86400000,d=iso(t)
  return select({day:d,range:null},d===today?'วันนี้ · '+dayFmt.format(t):dayFmt.format(t),d===day)
 }).join(''):''
 if(isOdds&&code&&index.sports[code].blocks){
  $('strip').innerHTML=index.sports[code].blocks.map(b=>select({block:String(b.first),day:null,range:range==='next'?null:range},
    b.first+'–'+b.last+'<b>'+num(b.total)+' นัด</b>',b.file===archive.file)).join('')
 }
 const output=$('results')
 $('pages').innerHTML=''
 if(catalog){
  const list=codes.filter(c=>matchTerm(c+' '+sports[c].join(' ')))
  $('total').textContent='เลือกกีฬาเพื่อดูคู่แข่งขันและราคา · เลือกช่วงปีเพื่อดูราคาเปิด–ปิดและเวลาที่ต้นทางระบุ'
  output.innerHTML=`<div class="catalog">${list.map(c=>select({...reset,sport:c,range:stay?range:null},icon(c)+sports[c][1]+`<span>${num(lookup(c,'priced'))} นัด · ล่วงหน้ามีราคา ${num(lookup(c,'pricedNext'))} นัด →</span>`)).join('')||'<div class="empty">ไม่พบกีฬา</div>'}</div>`
  exportRows=[['กีฬา','ราคา A/B รวม','ล่วงหน้ามีราคา','โปรแกรมล่วงหน้า','เวลาไทย'],...list.map(c=>[sports[c][1],lookup(c,'priced'),lookup(c,'pricedNext'),lookup(c,'upcoming'),stamp(hub==='seasons'?window.rbYears.index.built:index.built)])]
  return
 }
 const eligible=r=>!code||r.code===code
 let rows
 if(isOdds)rows=archive.rows
 else{
  const wanted={fixtures:['scheduled'],calendar:['scheduled'],live:['live'],pending:['unconfirmed','postponed'],results:['completed']}[hub]
  rows=schedule.rows.filter(r=>eligible(r)&&wanted.includes(state(r)))
  if(hub==='results'||hub==='pending')rows.reverse()
 }
 const events=isOdds?[]:schedule.events.filter(r=>eligible(r)&&r.end>=today)
 const all=calendar||hub==='fixtures'?rows.concat(events):rows
 options('country',all.map(country),area,'ทุกประเทศ')
 options('league',all.filter(r=>!area||area===country(r)).map(r=>r.league),league,'ทุกลีกและรายการ')
 const until=/^(7|30|90)$/.test(range)?iso(now+(Number(range)-1)*86400000):''
 function filter(r){
  return (!area||area===country(r))&&(!league||league===r.league)&&(!day||r.date<=day&&(r.end||r.date)>=day)
   &&(!until||r.date<=until)&&(!q||matchTerm([sports[r.code][1],r.a,r.b,r.league,country(r),r.book,r.provider,r.history?.book,r.history?.provider].join(' ')))
 }
 rows=rows.filter(filter)
 if(hub==='fixtures'&&range==='priced')rows=rows.filter(hasPrices)
 if(isOdds&&range)rows=rows.filter(r=>range==='next'?state(r)==='scheduled':range==='past'?state(r)==='completed':range==='two'?(r.prices||r.history?.closing)?.length===2:range==='three'?(r.prices||r.history?.closing)?.length===3:range==='history'?historyComplete(r):range==='timed'?historyTimed(r):true)
 if(range==='next'&&isOdds)rows.reverse()
 const periods=range==='priced'?[]:events.filter(filter),lists=groups(rows)
 let note=`${num(rows.length)} นัด · ${num(lists.length)} ลีก / รายการ · มีราคา A/B ${num(rows.filter(hasPrices).length)} นัด`
 if(isOdds)note+=' · มีราคาเปิด–ปิด '+num(rows.filter(historyComplete).length)+' นัด · มีเวลาเปิด–ปิดครบ '+num(rows.filter(historyTimed).length)+' นัด'
 if(league&&code&&['fixtures','results','pending','live'].includes(hub)){
  note+=' · '+select({day:null,range:null,q:null,hub:hub==='fixtures'?'results':'fixtures'},hub==='fixtures'?'ผลล่าสุดของรายการนี้ →':'โปรแกรมถัดไปของรายการนี้ →')
 }
 if(league&&code)note+=' · '+select({...reset,hub:'seasons',country:area,q:league},'ทุกฤดูกาล →')
 if(hub==='results')note+=' · ตั้งแต่ '+date(index.fromDay)
 if(hub==='pending')note+=' · ยังไม่มีผลยืนยันจากต้นทาง'
 if(hub==='fixtures'&&periods.length)note+=' · '+select({hub:'calendar'},'ปฏิทินผู้จัด '+num(periods.length)+' รายการ →')
 const preview=hub==='fixtures'&&lists.length>1
 if(calendar){
  const linked=lists.map(list=>({...groupParams(list[0]),code:list[0].code,date:list[0].date,end:list.at(-1).date,count:list.length}))
  rows=[...periods,...linked].sort((a,b)=>a.date.localeCompare(b.date))
  note=`ปฏิทินผู้จัด ${num(periods.length)} รายการ · ลีกที่มีคู่แข่ง ${num(linked.length)} รายการ · วันในปฏิทินเป็นวันที่ผู้จัดระบุ`
 }
 $('total').innerHTML=note
 const items=preview?lists:rows,size=preview?10:32,last=Math.max(1,Math.ceil(items.length/size)),page=Math.min(last,Math.max(1,parseInt(p.get('page'))||1))
 const visible=items.slice((page-1)*size,page*size)
 if(!visible.length){
  output.innerHTML=`<div class="empty">${periods.length&&hub==='fixtures'?'ยังไม่พบคู่แข่งที่ประกาศในช่วงนี้':'ยังไม่พบข้อมูลตามตัวกรอง'}${select(reset,'ล้างตัวกรอง')}${hub!=='calendar'&&events.length?select({...reset,hub:'calendar'},'ดูปฏิทินทัวร์นาเมนต์ →'):''}</div>`+(hub==='fixtures'?periods.slice(0,5).map(period).join(''):'')
 }else if(calendar)output.innerHTML=visible.map(period).join('')
 else if(preview)output.innerHTML=visible.map(list=>card(list,true)).join('')
 else{
  const sections=[]
  for(const row of visible){
   const r=sections.at(-1)?.[0]
   if(!r||r.code!==row.code||country(r)!==country(row)||r.league!==row.league)sections.push([])
   sections.at(-1).push(row)
  }
  output.innerHTML=sections.map(list=>card(list)).join('')
 }
 if(last>1)$('pages').innerHTML=(page>1?select({page:page-1},'← ก่อนหน้า'):'')+`<span>หน้า ${num(page)} / ${num(last)}</span>`+(page<last?select({page:page+1},'ถัดไป →'):'')
 exportRows=()=>calendar?[['กีฬา','ประเทศ','รายการ','วันเริ่ม','วันสิ้นสุด','นัดที่พบ','ที่มา'],...rows.map(r=>[sports[r.code][1],country(r),r.league,r.date,r.end,r.count||'',r.source||'Rallybook'])]:
 [['กีฬา','ประเทศ','รายการ','วันที่แข่งขัน','เวลาไทย','ประเภทเวลา','A','B','สถานะ','สกอร์','ผู้ชนะ','ราคา A','X','ราคา B','เจ้ามือ','ช่วง','ออกราคา (UTC+7)','เปลี่ยน (UTC+7)','ตรวจ (UTC+7)','ที่มา','ลิงก์',...historyFields],...rows.map(r=>[sports[r.code][1],country(r),r.league,r.date,r.start?time(r.start):'',r.dateBasis==='source'?'วันที่ตามต้นทาง':r.timeBasis||'',r.a,r.b,states[state(r)],r.score||'',r.winner||'',r.prices?.[0]??'',r.prices?.length===3?r.prices[1]:'',r.prices?.at(-1)??'',r.book||'',phase[r.phase]||'',quoteTime(r.at),quoteTime(r.tickAt),quoteTime(r.checkedAt||r.matchCheckedAt),r.provider||'',r.source||'',...historyCells(r)])]
 if(!rows.length)exportRows=[]
}

async function refresh(force=false,scroll=false){
 const id=++generation,p=new URLSearchParams(location.search)
 const code=codes.includes(p.get('sport'))?p.get('sport'):'',hub=Object.hasOwn(views,p.get('hub'))?p.get('hub'):'fixtures'
 const suffix=force?'?t='+Date.now():''
 $('results').setAttribute('aria-busy','true')
 if(force){window.rbYears?.clear();window.rbPulse.clear()}
 const extended=['overview','watch','world','athletes','timeline','duel','tracked'].includes(hub)
 document.body.dataset.hub=hub
 document.body.classList.toggle('p-view',extended)
 now=Date.now();today=iso(now)

 $('notice').textContent=''
 $('csv').disabled=$('xlsx').disabled=true
 $('update').textContent='กำลังโหลด…'
 try{
  if(extended){
   exportRows=[]
   const c=code||(hub==='duel'||hub==='athletes'?'FB':hub==='world'?'CH':'')
   $('railInfo').textContent='19 กีฬา'
   $('sports').innerHTML=(['timeline','tracked','overview','watch'].includes(hub)?['',...codes]:codes).map(k=>select({...reset,sport:k,day:hub==='timeline'?p.get('day'):null,daily:hub==='timeline'?p.get('daily'):null,cal:hub==='timeline'?p.get('cal'):null},k?icon(k)+sports[k][1]:'รวมทุกกีฬา',k===c)).join('')
   $('tabs').innerHTML=Object.entries(views).map(([key,t])=>select(tabTarget(key,c,p),t,key===hub)).join('')+(c?`<a href="${c==='TN'||c==='BD'?'/sport-center.html?sport='+sports[c][0]:'/sports-center.html?sport='+c}">ศูนย์กีฬา →</a>`:'')
   $('heading').textContent=views[hub]+(c?' · '+sports[c][1]:' · รวมทุกกีฬา')
   document.title=$('heading').textContent+' · Rallybook'
   $('time').textContent=({world:'เปรียบเทียบสองสัปดาห์อ้างอิงตามวันที่ประกาศ',athletes:'ประวัติ · ฤดูกาล · รายการแข่งขัน',duel:'เลือกคู่แข่งเพื่อดูสถิติการพบกัน',timeline:'ไทม์ไลน์การแข่งขัน · เวลาไทย UTC+7',tracked:'เวลาประกาศและเวลาที่บันทึก · เวลาไทย UTC+7'})[hub]
   for(const key of ['metrics','range','strip','total','pages'])$(key).replaceChildren()
   const root=document.createElement('div')
   root.className='p-root'
   $('results').replaceChildren(root)
   root.innerHTML='<div class="empty">กำลังโหลดข้อมูล…</div>'
   const app=['overview','watch'].includes(hub)?window.rbDesk:hub==='world'?window.rbWorld:hub==='athletes'?window.rbAthletes:window.rbPulse
   const rows=await app.mount(root,c,{hub,p,now,today,iso,escape,sports,num,icon,data,fixture,card,date,time,stamp,quoteTime,phase,states,state,path,select,reset,navigate,force,priceHistory})
   if(id!==generation)return
   exportRows=rows||[]
  }else{
  const prices=hub==='odds'&&code
  if(hub==='seasons'){
   const frame=await window.rbYears.load(p,data,suffix)
   if(id!==generation)return
   window.rbYears.index=frame
   if(force||index?.built!==frame.built){schedule=null;archive=null}
   index=null
  }else{
  const idx=!force&&index||await data('index',suffix)
  if(id!==generation)return
  const blocks=prices&&idx.sports[code].blocks
  const year=Number(p.get('day')?.slice(0,4)||p.get('block'))
  const file=(blocks&&p.get('range')!=='next'&&blocks.find(b=>year>=b.first&&year<=b.last)?.file)||code
  const body=prices?(!force&&idx.built===index?.built&&archive?.file===file?archive:{...await data(file,suffix),file}):hub!=='odds'?(!force&&idx.built===index?.built&&schedule||await data('schedule',suffix)):null
  if(id!==generation)return
  if(force||idx.built!==index?.built){schedule=null;archive=null}
  index=idx
  if(prices)archive=body
  else if(body)schedule=body
  }
  render(p,hub,code)
  }
  $('csv').disabled=$('xlsx').disabled=Array.isArray(exportRows)&&exportRows.length<2
  window.rbNavigator?.update()
  window.rbDesk.monitor({data,iso,today,stamp,states,state,escape,path,reset,select})
  if(scroll)$(extended?'tabs':'total').scrollIntoView({block:'start'})
  for(const parent of ['sports','tabs']){
   const nav=$(parent),item=nav.querySelector('.selected')
   if(item)nav.scrollLeft=item.offsetLeft-nav.offsetLeft-20
  }
 }catch(err){
  if(id!==generation)return
  $('notice').textContent='โหลดข้อมูลไม่สำเร็จ กรุณากดรีเฟรชอีกครั้ง'
  $('results').innerHTML='<div class="empty">ยังไม่สามารถแสดงรายการได้</div>'
  $('pages').innerHTML=$('total').innerHTML=''
  console.error(err)
 }finally{
  if(id===generation){
   $('results').setAttribute('aria-busy','false')
   $('update').textContent='↻ รีเฟรช'
  }
 }
}
let debounce
function navigate(href,replace=false,scroll=false){
 clearTimeout(debounce)
 history[replace?'replaceState':'pushState'](null,'',href)
 refresh(false,scroll)
}
document.addEventListener('click',e=>{
 const a=e.target.closest('a[data-nav]')
 if(!a||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button!==0)return
 e.preventDefault()
 navigate(a.href,false,!!a.closest('#pages,#results'))
})
window.addEventListener('popstate',()=>refresh())
$('clear').onclick=()=>navigate(path(reset))
$('update').onclick=()=>refresh(true)
$('q').oninput=()=>{clearTimeout(debounce);debounce=setTimeout(()=>navigate(path({q:$('q').value}),true),210)}
const preserveRange=(allowLinked=false)=>{
 const key=new URLSearchParams(location.search).get('range')
 return ['history','timed'].includes(key)||allowLinked&&['linked','expanded'].includes(key)?key:null
}
const seasonal=()=>new URLSearchParams(location.search).get('hub')==='seasons'
$('country').onchange=()=>navigate(path(seasonal()?{...reset,country:$('country').value,range:preserveRange(true)}:{country:$('country').value,league:null}))
$('league').onchange=()=>navigate(path(seasonal()?{division:$('league').value,league:null,season:null,edition:null,day:null,range:preserveRange(),q:null}:{league:$('league').value}))
$('season').onchange=()=>navigate(path(window.rbYears.choose($('season').value)))
$('day').onchange=()=>navigate(path({day:$('day').value,range:null}))
$('share').onclick=async()=>{
 try{await navigator.clipboard.writeText(location.href);$('share').textContent='คัดลอกแล้ว';setTimeout(()=>$('share').textContent='แชร์ลิงก์',1800)}
 catch{prompt('คัดลอกลิงก์นี้',location.href)}
}
for(const format of ['csv','xlsx'])$(format).onclick=async()=>{
 const id=generation
 $('csv').disabled=$('xlsx').disabled=true
 try{
 const p=new URLSearchParams(location.search)
 window.saveRows('Rallybook-'+(p.get('sport')||'all')+'-'+p.get('hub')+(seasonal()?'-'+(p.get('division')||'all')+'-'+(p.get('season')||p.get('edition')||'all'):''),typeof exportRows==='function'?await exportRows():exportRows,format)
 }catch{
  if(id===generation)$('notice').textContent='ส่งออกไม่สำเร็จ กรุณารีเฟรชแล้วลองอีกครั้ง'
 }finally{
  if(id===generation)$('csv').disabled=$('xlsx').disabled=false
 }
}
async function poll(){
 if(['athletes','world','duel'].includes(document.body.dataset.hub)||document.activeElement.matches('input,select')||document.hidden||$('results').getAttribute('aria-busy')==='true')return
 try{
  const res=await fetch('/api/updates/status',{cache:'no-store'})
  const next=(await res.json()).commit
  if(!next)throw Error()
  const changed=revision!==next
  revision=next
  await refresh(changed)
 }catch{await refresh(true)}
}
refresh()
setInterval(poll,120000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&Date.now()-now>120000)poll()})
})()
