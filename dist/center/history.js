// Match history is shared by the cross-sport archive, league pages and the tennis reader.
// Keep events, selectors and theme local to each instance.
;(()=>{
'use strict'
if (window.rbHistory?.mount) return
const spec={
 FB:['ทีม','ประตู',true],BB:['ทีม','แต้ม'],VB:['ทีม','เซต'],BV:['คู่','เซต'],
 AF:['ทีม','แต้ม',true],BS:['ทีม','รัน'],IH:['ทีม','ประตู'],FS:['ทีม','ประตู',true],
 HB:['ทีม','ประตู',true],RG:['ทีม','แต้ม',true],CR:['ทีม','รัน',true],
 TN:['นักกีฬา / คู่','ผลการแข่งขัน'],BD:['นักกีฬา / คู่','เกม'],TT:['นักกีฬา','เกม'],
 SN:['นักสนุกเกอร์','เฟรม'],CH:['นักหมากรุก','ผลกระดาน',true],
 MMA:['นักสู้','ผลการตัดสิน',true],BOX:['นักมวย','ผลการตัดสิน',true],MT:['นักมวย','ผลการตัดสิน',true]
}
class HistoryView extends HTMLElement {
 disconnectedCallback(){this.cleanup?.()}
}
customElements.define('rb-history-view',HistoryView)
function safeLink(url){
 if(!url)return ''
 try{const u=new URL(url,location.href);return u.origin===location.origin&&/^https?:$/.test(u.protocol)?u.href:''}catch{return ''}
}
function mount(host,config){
 const {code:sport,teams,rows}=config
 if(!Array.isArray(rows)||!teams?.length||!Object.hasOwn(spec,sport))return ()=>{}
 const root=document.createElement('rb-history-view')
 const shadow=root.attachShadow({mode:'open'})
 const css=document.createElement('link')
 css.rel='stylesheet'
 css.href='/center/history.css?v=4322'
 const view=document.createElement('div')
 view.className='history-content'
 shadow.append(css,view)
 view.insertAdjacentHTML('beforebegin',`<svg width="0" height="0" aria-hidden="true" style="position:absolute;width:0;height:0">
<symbol id="people" viewBox="0 0 24 24"><circle cx="9" cy="7" r="3.5"/><path d="M2 21v-2a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v2M16 4a3.5 3.5 0 0 1 0 7m2 3a6 6 0 0 1 4 6v1"/></symbol>
<symbol id="compare" viewBox="0 0 24 24"><path d="M3 7h17l-4-4m5 14H4l4 4"/></symbol>
<symbol id="clock" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/></symbol>
<symbol id="info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/></symbol>
<symbol id="win" viewBox="0 0 20 20"><path d="m3.5 10 4 4 9-9"/></symbol>
<symbol id="loss" viewBox="0 0 20 20"><path d="M4.5 4.5l11 11M15.5 4.5l-11 11"/></symbol>
<symbol id="draw" viewBox="0 0 20 20"><path d="M4 7.5h12M4 12.5h12"/></symbol>
<symbol id="right" viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></symbol>
<symbol id="cup" viewBox="0 0 24 24"><path d="M6 4h12v5a6 6 0 0 1-12 0zM6 6H2v1a5 5 0 0 0 5 5m11-6h4v1a5 5 0 0 1-5 5M12 15v5m-5 1h10"/></symbol>
</svg>
`)
 host.replaceChildren(root)
 const $=s=>shadow.querySelector(s)
 const [noun,unit,allowsDraw]=spec[sport]
 const teamSport=noun==='ทีม'
 const clubs=teams.slice(0,2).map((t,i)=>teams.some((u,j)=>i!==j&&t.name===u.name)?t.name+' ('+(i?'B':'A')+')':String(t.name))
 const both=clubs.length===2
 let pair=both&&config.pair!==false,who=config.who===1&&both?1:0
 const time=r=>Date.parse(r.start)||0
 const validDate=x=>/^\d{4}-\d\d-\d\d$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x
 // Prefer identity keys. A name alone must never override conflicting provider IDs.
 function participant(row,key){
  const id=row[key+'Key']
  return teams.findIndex(t=>id!=null&&t.id!=null?String(t.id)===String(id):t.name===row[key])
 }
 function normalise(r){
  const a=participant(r,'a'),b=participant(r,'b')
  if((a<0&&b<0)||a===b||!validDate(r.date)||!['a','b','draw'].includes(r.winner))return null
  if(r.status&&/^(?:postponed|abandoned|cancelled|canceled|live|scheduled|unconfirmed)$/i.test(r.status))return null
  const saved=r.history?.closing
  const closing=!r.prices?.length&&saved?.length
  const market=closing?saved:r.prices
  const prices=[2,3].includes(market?.length)&&Array.isArray(market)&&market.some(validOdd)?market.map(x=>validOdd(x)?x:null):null
  return {...r,players:[a,b],a:clubs[a]??r.a,b:clubs[b]??r.b,
   season:String(r.season||r.date.slice(0,4)),start:time(r)?r.start:null,
   score:String(r.score|| (r.winner==='draw'?'เสมอ':r.winner.toUpperCase()+' ชนะ')),
   prices,book:closing?r.history.book:r.book,phase:closing?'close':r.phase,
   rankA:validRank(r.rankA)?r.rankA:null,rankB:validRank(r.rankB)?r.rankB:null}
 }
 function validOdd(x){return Number.isFinite(x)&&x>1}
 function validRank(x){return Number.isFinite(x)&&x>0&&(sport==='TN'?Number.isSafeInteger(x*2):Number.isSafeInteger(x))}
 const games=rows.map(normalise).filter(Boolean).sort((a,b)=>b.date.localeCompare(a.date)||time(b)-time(a))
 const d={clubs,rows:games}
 const seasons=[...new Set(games.map(r=>r.season))].sort((a,b)=>b.localeCompare(a,'en',{numeric:true}))
 const categories=[...new Set(games.map(r=>r.category).filter(Boolean))]
 const divisions=new Map()
 for(const g of games)if(g.division)divisions.set(g.division,[g.country,g.league,g.category].filter(Boolean).join(' · '))
 const hasDraw=allowsDraw||games.some(r=>r.winner==='draw')
 const kinds=hasDraw?['win','draw','loss']:['win','loss']
 const confirmedVenue=teamSport&&games.some(r=>r.court==='home'||r.court==='neutral')
 const court=(r,index)=>confirmedVenue?r.court==='home'?(r.players[0]===index?'home':'away'):r.court==='neutral'?'neutral':'unknown':r.players[0]===index?'a':'b'
 const placeNames=confirmedVenue?{all:'ทั้งหมด',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุ'}:{all:'ทั้งหมด',a:'ฝั่ง A',b:'ฝั่ง B'}
 const venues=Object.keys(placeNames).filter(k=>!['neutral','unknown'].includes(k)||games.some(r=>court(r,0)===k))
 let venue=venues.includes(config.venue)?config.venue:'all'
 const limits=[5,10,15,20,25,0]
 let limit=limits.includes(+config.limit)?+config.limit:10,historyPage=0
 let category='',division=divisions.has(config.division)?config.division:''
 let season=seasons.includes(config.season)?config.season:''
 function selectedSeason(){return season}
 const tally=n=>n.toLocaleString('en-US')
 const esc=v=>String(v??'').replace(/[<>&"']/g,x=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[x]))
 const labels={win:'ชนะ',draw:'เสมอ',loss:'แพ้'}
 const letters={win:'W',draw:'D',loss:'L'}
 const PAGE_SIZE=25
 const fmt=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',year:'numeric'})
 const hours=new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
 const button=(key,id,label,on)=>'<button type="button" data-'+key+'="'+esc(id)+'" aria-pressed="'+on+'">'+label+'</button>'
 const icon=k=>'<svg aria-hidden="true"><use href="#'+k+'"/></svg>'
 function isA(r,name){return r.players[0]===clubs.indexOf(name)}
 function outcome(r,name){return r.winner==='draw'?'draw':(r.winner==='a')===isA(r,name)?'win':'loss'}
 function categoryMatch(r){return (!division||r.division===division)&&(!category||r.category===category)}
 function meeting(r){return both&&r.players.every(i=>i>=0)}
 function pool(i){
  return games.filter(r=>categoryMatch(r)&&r.players.includes(i)&&(!pair||meeting(r))&&(venue==='all'||court(r,pair?who:i)===venue))
 }
 function subsets(){
  return clubs.map((team,i)=>{
   const eligible=pool(i).filter(inPeriod)
   const games=limit===0?eligible:eligible.slice(0,limit)
   const other={home:'away',away:'home',a:'b',b:'a'}
   return {games,total:eligible.length,side:pair&&i!==who?(other[venue]||venue):venue}
  })
 }
 function titledSelect(id,title,choices,current){
  return '<select id="'+id+'" aria-label="'+title+'">'+choices.map(([key,label])=>'<option value="'+esc(key)+'"'+(key===current?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select>'
 }
 function seasonSelect(){
  const counts=new Map(),available=pool(who)
  for(const r of available)counts.set(r.season,(counts.get(r.season)||0)+1)
  return titledSelect('history-season','เลือกฤดูกาล',[['','ทุกฤดูกาล · '+tally(available.length)+' นัด'],...seasons.map(s=>[s,s+' · '+tally(counts.get(s)||0)+' นัด'])],season)
 }
 function filters(){
  const options=(title,key,items,active)=>'<div class="control-group"><span>'+title+'</span><div class="options '+(key==='limit'?'count':'place')+'" role="group" aria-label="'+title+'">'+items.map(([k,v])=>button(key,k,v,k===active)).join('')+'</div></div>'
  const counts=options('จำนวนนัด','limit',limits.map(n=>[n,n||'ทั้งหมด']),limit)
  const places=options(confirmedVenue?'สนาม':'ฝั่งในตาราง','venue',venues.map(k=>[k,placeNames[k]]),venue)
  const note=(confirmedVenue?'':'A/B คือลำดับในตารางแข่งขัน · ')+(pair?'กรองจากมุมของ '+esc(clubs[who]):'กรองแต่ละฝ่ายก่อนเลือกนัดล่าสุด')
  const types=categories.length>1?titledSelect('history-category','ประเภท',[['','ทุกประเภท'],...categories.map(c=>[c,c])],category):''
  const comps=divisions.size>1?titledSelect('history-division','ลีกและทัวร์นาเมนต์',[['','ทุกรายการ'],...[...divisions].sort((a,b)=>a[1].localeCompare(b[1]))],division):''
  return '<div class="controls">'+counts+places+'<div class="filter-note">'+icon('info')+'<span>'+note+'</span></div></div>'+timeControls(d)+(comps||types?'<div class="competitions">'+types+comps+'</div>':'')
 }
 function teamLine(d,i,set){
  const caption=[tally(set.games.length)+' นัด',set.side==='all'?'':placeNames[set.side]].filter(Boolean).join(' · ')
  return '<div class="participant">'+button('team',i,esc(clubs[i]),who===i)+'<span>'+caption+'</span></div>'
 }
 function rankScope(r,name){
  return r.rankScopes?.[isA(r,name)?0:1]||[r.division||r.league,r.category,r.rankSource].join('|')
 }
 function rankBadge(r,k){
  const rank=k==='a'?r.rankA:r.rankB
  const info=r.rankLabels?.[k==='a'?0:1]||r.rankSource||''
  const i=k==='a'?0:1,kind=r.rankKinds?.[i]??(r.rbRank?'rb':'')
  const prefix={division:'รุ่น ',poll:'โพล ',points:'แต้ม ',regional:'ยุโรป ',rb:'RB ',entry:'WTT ',national:'ชาติ ',board:'SC ',league:'ลีก ',tour:'ทัวร์ ',official:''}[kind]??''
  const label=rank?prefix+'#'+rank:'—'
  const title=esc(rank?'อันดับก่อนแข่ง '+rank+' · '+info:'ไม่มีอันดับก่อนแข่งที่ยืนยันได้')
  const url=rank&&r.rankLinks?.[i]
  if(url&&/^https:\/\//i.test(url))return '<a class="rank proof" target="_blank" rel="noopener noreferrer" href="'+esc(url)+'" title="'+title+'" aria-label="'+title+'">'+label+'</a>'
  return '<span class="rank'+(rank?'':' miss')+'" title="'+title+'">'+label+'</span>'
 }
 function link(href,label,cls){
  const target=safeLink(href)
  return target?'<a class="'+cls+'" href="'+esc(target)+'">'+label+'</a>':'<span class="'+cls+'">'+label+'</span>'
 }
 function tournament(r){
  const caption=[r.country,r.league||'การแข่งขัน',r.category,r.season].filter(Boolean).join(' · ')
  return link(r.tournamentUrl,icon('cup')+'<span class="caption">'+esc(caption)+'</span>'+(r.tournamentUrl?icon('right'):''),'link')
 }
 function participantName(r,k){
  const i=k==='a'?0:1,elo=r.elo?.[i]
  return '<span class="letter">'+k.toUpperCase()+'</span>'+rankBadge(r,k)+'<span class="team"><span class="name">'+esc(r.sideNames?.[i]||r[k])+'</span>'+(sport==='CH'&&Number(elo)>0?' <small>Elo '+esc(elo)+'</small>':'')+'</span>'
 }
 function priceCaption(r){
  if(!r.prices?.some(validOdd))return 'ยังไม่มีราคา A/B'
  const caption=esc([r.book||r.provider,({pre:'ก่อนแข่ง',close:'ราคาปิด',open:'ราคาเปิด',archive:'ราคาย้อนหลัง',live:'ระหว่างแข่ง'})[r.phase]||'ราคาที่บันทึก'].filter(Boolean).join(' · '))
  if(r.observedPrice)return caption+' · บันทึก '+esc(fmt.format(new Date(r.checkedAt)))+' '+hours.format(new Date(r.checkedAt))+' น.'
  if(r.addedPrice&&/^https:\/\//i.test(r.source||''))return '<a class="price-source" target="_blank" rel="noopener noreferrer" title="เปิดแหล่งราคาย้อนหลัง" href="'+esc(r.source)+'">'+caption+' ↗</a>'
  return caption
 }
 function proofDetails(r){
  if(!r.rankLinks?.some(Boolean))return ''
  const links=['a','b'].map((k,i)=>{
   const url=r.rankLinks[i]
   if(!/^https:\/\//i.test(url||''))return ''
   return '<div><b>'+esc(r.sideNames?.[i]||r[k])+'</b> · <a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(r.rankLabels[i])+'</a></div>'
  }).join('')
  return '<details class="match-evidence"><summary>ที่มาและวันที่อ้างอิงอันดับ</summary>'+links+'</details>'
 }
 function stamp(r){return fmt.format(new Date(r.date))+(r.start?' · '+hours.format(new Date(r.start))+' น.':'')}
 function fixture(r,team,index=-1,half=false){
  const self=isA(r,team)?'a':'b',other=self==='a'?'b':'a',result=outcome(r,team)
  const status='<span class="res">'+icon(result)+labels[result]+'</span>'
  const markets=r.prices?.length===3?['a','x','b']:['a','b']
  const side=k=>'<div class="side '+k+(self===k?' main':'')+'">'+participantName(r,k)+'</div>'
  const meta='<div class="match-meta">'+[r.round,r.method,r.ht&&'ครึ่งแรก '+r.ht.join('–'),r.et&&'ต่อเวลา '+r.et.join('–'),r.pen&&'จุดโทษ '+r.pen.join('–'),confirmedVenue?placeNames[court(r,clubs.indexOf(team))]:'',r.periods?.length?r.periods.map(p=>Array.isArray(p)?p.join('–'):'').filter(Boolean).join(' / '):''].filter(Boolean).map(esc).join(' · ')+'</div>'
  const actions='<div class="more-match">'+link(r.url,'รายละเอียดนัด','match-ref')+(config.actions?.(r)||'')+'</div>'
  const attrs=' data-index="'+index+'" tabindex="-1"'
  if(half){
   const scores=r.score.match(/^([\d½.]+)\s*[-–:]\s*([\d½.]+)$/)
   const line=k=>{
    const odd=r.prices?.[markets.indexOf(k)]
    return '<div class="half-side '+(k===self?'mine':'')+'"><div class="rival">'+participantName(r,k)+'</div><b class="per-score">'+(scores?scores[k==='a'?1:2]:'')+'</b><span class="half-odd'+(validOdd(odd)?'':' gap')+'">'+numberOdd(odd)+'</span></div>'
   }
   return '<article class="match half-match '+result+'"'+attrs+'><div class="match-strip"><time>'+stamp(r)+'</time>'+status+'</div>'+line(self)+line(other)+
    '<div class="half-book">'+(!scores?esc(r.score)+' · ':'')+priceCaption(r)+(markets.length===3?' · X '+numberOdd(r.prices[1]):'')+'</div>'+meta+proofDetails(r)+actions+'</article>'
  }
  const prices='<div class="odds">'+(r.prices||[]).map((p,i)=>'<span class="odd'+(markets[i]===self?' main':'')+'"><i>'+markets[i].toUpperCase()+'</i>'+numberOdd(p)+'</span>').join('')+'</div>'
  return '<article class="match '+result+'"'+attrs+'><time>'+stamp(r)+meta+'</time><div class="pair">'+side('a')+'<div class="score">'+esc(r.score)+'<small>'+(r.score.endsWith(' ชนะ')?'ผลการแข่งขัน':unit)+'</small></div>'+side('b')+'</div>'+status+
   '<div class="market">'+prices+'<small class="book">'+priceCaption(r)+'</small>'+proofDetails(r)+actions+'</div></article>'
 }


function histPager(total){
 if(total<=PAGE_SIZE)return ''
 const pages=Math.ceil(total/PAGE_SIZE)
 const end=Math.min(total,(historyPage+1)*PAGE_SIZE)
 return '<div class="history-pager"><small>นัดที่ '+tally(historyPage*PAGE_SIZE+1)+'–'+tally(end)+' จาก '+tally(total)+' นัด</small><div><button data-hist="-1" aria-label="หน้าก่อนหน้า" '+(!historyPage?'disabled':'')+'>‹</button><select aria-label="เลือกหน้าประวัติ" class="history-choose">'+Array.from({length:pages},(_,i)=>'<option value="'+i+'" '+(i===historyPage?'selected':'')+'>หน้า '+(i+1)+' / '+pages+'</option>').join('')+'</select><button data-hist="1" aria-label="หน้าถัดไป" '+(historyPage+1>=pages?'disabled':'')+'>›</button></div></div>'
}
function chooseHistoryPage(n){
 historyPage=n
 render()
 $('.history-pager')?.scrollIntoView({block:'start'})
}
const calendars=new Map()
function calendar(){
 if(!calendars.has(sport))calendars.set(sport,{kind:'season',from:'',to:'',draft:null})
 return calendars.get(sport)
}
if(config.dates){
 const from=validDate(config.from)?config.from:'',to=validDate(config.to)?config.to:''
 if(!from||!to||from<=to)Object.assign(calendar(),{kind:'dates',from,to})
}
function inPeriod(r){
 const {kind,from,to}=calendar()
 if(kind==='season')return !selectedSeason()||r.season===selectedSeason()
 // Archive dates are already in Bangkok calendar days.
 return (!from||r.date>=from)&&(!to||r.date<=to)
}
function dateLabel(value){
 return value?fmt.format(new Date(value)):'เลือกวันที่'
}
function timeControls(d){
 const {kind,from,to,draft}=calendar(),byDate=kind==='dates'
 const tabs='<div role="group" aria-label="รูปแบบช่วงเวลา" class="options periods">'+button('period','season','ฤดูกาล',!byDate)+button('period','dates','ช่วงวันที่',byDate)+'</div>'
 const group='<div class="control-group"><span>ช่วงเวลา</span>'+tabs+'</div>'
 const summary=byDate?((from||to)?(from?'ตั้งแต่ '+fmt.format(new Date(from)):'')+(to?' ถึง '+fmt.format(new Date(to)):'')+' · เวลาไทย':'ทุกวันที่มีข้อมูล · เวลาไทย'):'จำนวนนัดในเมนูอิงจาก '+esc(d.clubs[who])+' ก่อนจำกัดนัดล่าสุด'
 const fields=['from','to'].map((k,i)=>{
  const value=(draft||calendar())[k]
  return '<label>'+(i?'ถึง':'ตั้งแต่')+'<span class="calendar-field"><input id="date-'+k+'" name="'+k+'" type="date" min="0001-01-01" max="9999-12-31" value="'+esc(value)+'"><span class="thai-date" aria-hidden="true">'+dateLabel(value)+'</span></span></label>'
 }).join('')
 const form='<form id="dates" novalidate>'+fields+'<button class="apply-dates" type="submit">ใช้ช่วงวันที่</button><button type="button" data-clear-dates>ล้างวันที่</button><span class="date-error" role="alert"></span></form>'
 return '<div class="period-bar'+(byDate?' by-date':'')+'">'+group+(byDate?form:seasonSelect(d))+'<small class="period-note">'+summary+'</small></div>'
}
shadow.addEventListener('input',ev=>{
 if(ev.target.form?.id!=='dates')return
 calendar().draft=Object.fromEntries(new FormData(ev.target.form))
 ev.target.nextElementSibling.textContent=dateLabel(ev.target.value)
 $('.date-error').textContent=''
})
shadow.addEventListener('submit',ev=>{
 if(ev.target.id!=='dates')return
 ev.preventDefault()
 const {from,to}=Object.fromEntries(new FormData(ev.target))
 if(!ev.target.checkValidity()||(from&&to&&from>to)){
  $('.date-error').textContent=from&&to&&from>to?'วันสิ้นสุดต้องตรงกับหรือหลังวันเริ่มต้น':'โปรดระบุวันที่ให้ครบถ้วน'
  return
 }
 Object.assign(calendar(),{from,to,draft:null})
 historyPage=0
 render()
 $('.apply-dates').focus({preventScroll:true})
})
function formPanel(d,selection){
 const sets=selection.map(s=>s.games)

 const heading=kinds.map(k=>'<span class="'+k+'"><i>'+letters[k]+'</i> '+labels[k]+'</span>').join('')
 const prompt=pair?'เลือกมุมมอง H2H':'เลือก'+noun
 const head='<div class="form-row form-hd"><span>'+prompt+'</span><div class="form-direction">'+(pair?'ผลที่พบกัน':'ผลงาน')+' <small>เก่า → ล่าสุด</small></div><div class="form-counts">'+heading+'</div></div>'
 const rows=sets.map((all,i)=>{
  const team=d.clubs[i],counts={win:0,draw:0,loss:0}
  const strip=all.map((r,j)=>{
   const k=outcome(r,team)
   if(!k)return '<span title="ยังไม่ยืนยันผล">—</span>'
   ++counts[k]
   const hint=team+' '+labels[k]+' · '+fmt.format(new Date(r.date))+' · '+r.a+' '+r.score+' '+r.b
   return '<button type="button" data-match="'+j+'" data-owner="'+i+'" class="wdl '+k+'" title="'+esc(hint)+'" aria-label="ดูนัดที่ '+esc(hint)+'">'+letters[k]+'</button>'
  }).reverse().join('')
  const total=counts.win+counts.draw+counts.loss
  const stats=kinds.map(k=>'<span><span class="mobile-key">'+labels[k]+'</span><b>'+counts[k]+'</b> <small>'+(total?'('+Number((100*counts[k]/total).toFixed(1))+'%)':'—')+'</small></span>').join('')
  return '<div class="form-row form-data'+(who===i?' chosen':'')+'">'+teamLine(d,i,selection[i])+'<div class="form-run" role="group" aria-label="ผลจากเก่าไปใหม่ของ '+esc(team)+'">'+(strip||'<small>ไม่พบนัดที่ตรงกัน</small>')+'</div><div class="form-counts" aria-label="'+kinds.map(k=>labels[k]+' '+counts[k]).join(' ')+'">'+stats+'</div></div>'
 }).join('')
 const size=Math.max(...sets.map(a=>a.length))
 return '<section class="form-panel'+(size>5?' expanded':'')+(size>10?' dense':'')+(size>25?' scrollable':'')+'" aria-label="กดสัญลักษณ์เพื่อดูการแข่งขัน">'+filters(d)+head+rows+'</section>'
}


// One perspective per graph. Indices always refer to the pre-pagination filtered list.
const graphOptions={view:'both',range:0,values:true}
let compareLayout=config.layout
if(!compareLayout)try{compareLayout=localStorage.getItem('rallybook:history-layout')}catch{}
if(compareLayout!=='single')compareLayout='split'
const doublePane=()=>both&&compareLayout==='split'
function layoutPicker(){
 if(!both&&!games.length)return ''
 const glyph=(isSplit)=>'<svg viewBox="0 0 22 18" aria-hidden="true"><rect x="1" y="1" width="20" height="16" rx="3"/>'+(isSplit?'<path d="M11 2v14"/>':'')+'</svg>'
 return '<div class="layout-picker" role="group" aria-label="รูปแบบหน้าประวัติ">'+button('layout','split',glyph(true)+'แบ่งครึ่งหน้า',doublePane())+button('layout','single',glyph(false)+'หน้าเดียว',!doublePane())+'</div>'
}
const percent=(a,n)=>n?(a*100/n).toFixed(2)+'%':'—'

const numberOdd=n=>validOdd(n)?n.toFixed(2):'—'
const rankText=x=>x?'#'+x:'—'
const chartColors={win:'#095bc9',loss:'#cf2537',draw:'#111111',unknown:'#89939d'}
const flip={win:'loss',loss:'win',draw:'draw',unknown:'unknown'}
const keyColor={own:'#006d5a',opp:'#ce6600',rank:'#556d87'}
const keyLabel={own:'ราคาฝ่ายที่ดู',opp:'ราคาคู่แข่ง',rank:'อันดับคู่แข่งก่อนแข่ง'}
function chartRecord(r,team,index){
 const self=isA(r,team), other=self?'b':'a', own=self?'a':'b'
 const quotes=r.prices||[]
 const paired=[2,3].includes(quotes.length)&&validOdd(quotes[0])&&validOdd(quotes.at(-1))
 const number=r[self?'rankB':'rankA']
 return {r,team,index,date:r.date,other:r[other],result:outcome(r,team)||'unknown',
  own:paired?(self?quotes[0]:quotes.at(-1)):null,opp:paired?(self?quotes.at(-1):quotes[0]):null,
  rank:validRank(number)?number:null,scope:r.rankScopes?.[self?1:0],slot:own.toUpperCase()}
}
function graphSet(d,sel,i){
 const team=d.clubs[i],all=sel[i].games
 const span=graphOptions.range||all.length
 const points=all.slice(0,span).map((r,j)=>chartRecord(r,team,j)).reverse()
 const count=key=>points.reduce((n,p)=>n+Number(p.result===key),0)
 const won=count('win'),drew=count('draw'),lost=count('loss'),played=won+drew+lost
 return {team,i,points,all:all.length,n:points.length,won,drew,lost,played,
  priced:points.filter(p=>p.own!==null).length,ranked:points.filter(p=>p.rank!==null).length}
}
function graphTools(){
 const {view,range,values}=graphOptions
 function picker(id,items,selected){
  return '<select id="'+id+'">'+items.map(([v,name])=>'<option value="'+v+'" '+(v===selected?'selected':'')+'>'+name+'</option>').join('')+'</select>'
 }
 const rangeList=[0,5,10,15,20,25,30,50,100].map(n=>[n,n?n+' นัดล่าสุด':'ทุกนัดที่กรอง'])
 const types=[['both','ราคาและอันดับ'],['prices','เฉพาะราคา'],['rank','เฉพาะอันดับ']]
 return '<div class="graph-tools"><div class="graph-selects"><label>กราฟ '+picker('graph-view',types,view)+'</label><label>ช่วงกราฟ '+picker('graph-range',rangeList,range)+'</label><label class="number-check"><input id="show-values" type="checkbox" '+(values?'checked':'')+'> แสดงตัวเลข</label></div>'+
  '<div class="points-key">'+['win',...(hasDraw?['draw']:[]), 'loss','unknown'].map(k=>'<span><i style="background:'+chartColors[k]+'"></i>'+(labels[k]||'ไม่ยืนยัน')+'</span>').join('')+(view==='prices'?'':'<span><i class="square"></i>อันดับเมื่อแพ้</span>')+'</div></div>'
}
function resultsText(g){
 return ['win','draw','loss','unknown'].map((k,j)=>{
  const n=[g.won,g.drew,g.lost,g.n-g.played][j]
  if(!n&&(k==='unknown'||(k==='draw'&&!hasDraw)))return ''
  return '<span style="color:'+chartColors[k]+'">'+(labels[k]||'อื่น ๆ')+' '+n+'</span>'
 }).join('')
}
function graphCard(g){
 const {i,n,team,points}=g
 const scope=doublePane()?'ราคาและอันดับ':pair?'ราคาและอันดับ H2H':'ประวัติราคาและอันดับ'
 const view=graphOptions.view
 const list=['own','opp','rank'].filter(k=>k==='rank'?view!=='prices':view!=='rank')
 const series=list.map(k=>'<span class="legend-'+k+'" style="--series:'+keyColor[k]+'"><i></i>'+(k==='own'?'ราคา '+esc(team):keyLabel[k])+'</span>').join('')
 const stats=[['มีคู่ราคา',g.priced],['มีอันดับคู่แข่ง',g.ranked]].map(([label,value])=>'<div><span>'+label+' <b>'+tally(value)+'/'+tally(n)+'</b></span><strong>'+percent(value,n)+'</strong><small>ขาด '+tally(n-value)+' นัด</small></div>').join('')
 const noData=!(view!=='prices'&&g.ranked||view!=='rank'&&g.priced)
 const empty=!n?'ไม่มีการแข่งขันในช่วงนี้':view==='rank'?'ไม่มีอันดับคู่แข่งก่อนแข่งในช่วงนี้':view==='prices'?'ไม่มีคู่ราคาในช่วงนี้':'ไม่พบคู่ราคาหรืออันดับก่อนแข่งในช่วงนี้'
 const period=n?[...new Set([points[0].date,points[n-1].date])].map(x=>fmt.format(new Date(x))).join(' – '):''
 const head='<div class="graph-title"><div><b>'+scope+'</b> · '+tally(n)+' / '+tally(g.all)+' นัด</div>'+(doublePane()&&n===g.all?'<div class="shown-range">'+period+'</div>':'<div class="out-count">'+resultsText(g)+'</div>')+'</div>'
 const metrics='<div class="metrics"><div><span>อัตราชนะ</span><strong>'+percent(g.won,g.played)+'</strong><small>จาก '+tally(g.played)+' นัดที่รู้ผล</small></div>'+stats+'</div>'
 const chart='<div class="chart-body"><div class="series-key">'+series+'</div><div class="axis-captions"><span>'+(view==='rank'?'':'ราคา Decimal')+'</span><span>'+(view==='prices'?'':'อันดับ')+'</span></div>'+
 '<div class="plot-grid '+view+'"><div class="left-scale"></div><div class="plot-scroll" tabindex="0" role="group" aria-label="กราฟของ '+esc(team)+' ใช้ลูกศรซ้ายขวาเพื่อเลือกนัด กด Enter เพื่อดูประวัติ"><div class="plot-track"><div class="plot-visible"></div></div></div><div class="right-scale"></div></div>'+
 '<div class="chart-detail" aria-live="polite"></div></div>'
 return '<section class="graph-card" data-graph="'+i+'" aria-label="ราคาและอันดับของ '+esc(team)+'">'+head+metrics+(noData?'<div class="graph-empty">'+empty+'</div>':chart)+'</section>'
}
function graphNote(){
 const rank='อันดับคู่แข่งก่อนแข่ง · RB คืออันดับคำนวณจากผลที่บันทึกไว้'+(sport==='TT'?' · WTT คืออันดับที่ใช้ในรายการนั้น · SC คือลำดับในตารางเรตติ้ง Setka Cup':'')
 return '<div class="graph-note">'+icon('info')+'<span>เรียงเก่า → ใหม่ · จุดราคาแสดงผลของเจ้าของราคาแต่ละฝ่าย · '+rank+' · เว้นช่วงเมื่อไม่มีข้อมูล · กดจุดเพื่อดูนัดนั้น</span></div>'
}
function halfSummary(d,sel,i){
 const team=d.clubs[i], games=sel[i].games
 const strip=games.map((r,j)=>{
  const result=outcome(r,team)
  const hint=fmt.format(new Date(r.date))+' · '+r.a+' '+r.score+' '+r.b+' · '+labels[result]
  return '<button class="wdl '+result+'" type="button" data-owner="'+i+'" data-match="'+j+'" title="'+esc(hint)+'" aria-label="'+esc(hint)+'">'+(letters[result]||'—')+'</button>'
 }).reverse().join('')
 const wdl=['win','draw','loss'].map(k=>{
  const n=games.filter(r=>outcome(r,team)===k).length
  if(!n&&k==='draw'&&!hasDraw)return ''
  return '<span>'+labels[k]+' <b>'+tally(n)+'</b> '+(games.length?'('+Number((n*100/games.length).toFixed(1))+'%)':'')+'</span>'
 }).join('')
 return '<header class="half-summary"><div class="half-person">'+teamLine(d,i,sel[i])+'</div><div class="half-form"><small>เก่า → ล่าสุด</small><div class="form-run">'+(strip||'—')+'</div></div><div class="overall-wdl">'+wdl+'</div></header>'
}

let currentGraphs=[]
// Both timelines use the original Bangkok fixture date, without a UTC conversion.
function matchTick(row,number,x,y,selected,unit){
 const date=row.date.slice(8,10)+'/'+row.date.slice(5,7)
 const label='นัดที่ '+number
 const detail=label+' · '+date+' · '+row.a+' '+row.score+' '+row.b
 return '<g class="match-tick'+(selected?' is-current':'')+(unit<60?' compact-tick':'')+'" data-number="'+number+'" aria-label="'+esc(detail)+'" transform="translate('+x+','+y+')">'+
  '<text class="tick-number" text-anchor="middle" dominant-baseline="middle">'+label+'</text>'+
  '<text class="tick-date" y="18" text-anchor="middle" dominant-baseline="middle">'+date+'</text></g>'
}
function tickWidth(count,narrow){
 return narrow?(count>999?57:count>99?51:45):(count>999?73:count>99?67:61)
}
let graphCleanup=()=>{}
let graphCursor=null
function drawPrices(frames){
 if(!frames.length)return
 const {view,values}=graphOptions,colors=chartColors
 const data=frames.flatMap(f=>f.g.points), count=frames[0].g.n
 const showPrices=view!=='rank'&&data.some(p=>p.own!==null),showRank=view!=='prices'&&data.some(p=>p.rank!==null)
 const names=[...(showRank?['rank']:[]),...(showPrices?['own','opp']:[])]
 const top=36,bottom=241,H=304
 const highest=Math.max(1.1,...data.map(p=>Math.max(p.own||0,p.opp||0)))
 const rankMax=Math.max(5,...data.map(p=>p.rank||0))
 const step=(v,choices)=>choices.find(c=>v<=c)||Math.ceil(v/100)*100
 const pStep=step((highest-1)/4,[.05,.1,.2,.25,.5,.75,1,1.25,1.5,2,2.5,3,4,5,6,8,10,12.5,15,20,25,50]),pMax=1+pStep*4
 const rMax=4*step(rankMax/4,[2,3,4,5,6,8,10,12.5,15,20,25,30,40,50,60,75,100,125,150,200,250,300,400,500,750,1000,1250,1500,2000])
 const py=(value)=>bottom-(value-1)/(pMax-1)*(bottom-top),ry=value=>top+(value-1)/(rMax-1)*(bottom-top)
 const tick=(y,txt)=>'<span style="top:'+y+'px">'+txt+'</span>'
 const ticks=[0,1,2,3,4]
 const grid=ticks.map(j=>top+j*(bottom-top)/4)
 for(const f of frames){
  f.card.querySelector('.left-scale').innerHTML=showPrices?ticks.map(i=>tick(grid[i],(pMax-i*pStep).toFixed(2))).join(''):''
  f.card.querySelector('.right-scale').innerHTML=showRank?ticks.map(i=>tick(ry(Math.max(1,Math.round(i*rMax/4))),'#'+Math.max(1,Math.round(i*rMax/4)))).join(''):''
  f.card.querySelector('.plot-grid').classList.toggle('no-rank',!showRank)
  f.card.querySelector('.plot-grid').classList.toggle('no-price',!showPrices)
  if(!showRank)f.card.querySelector('.axis-captions span:last-child').textContent=''
  if(!showPrices)f.card.querySelector('.axis-captions span:first-child').textContent=''
 }
 const remembered=frames[0].g.points.findIndex(p=>p.r===graphCursor)
 let active=remembered<0?count-1:remembered,unit=0,extent=0,raf=0
 const selected=(f)=>f.g.points[active]
 const xcoord=(i,offset)=>(i+.5)*unit-offset
 const labelVal=(k,v)=>k==='rank'?'#'+v:v.toFixed(2)
 function draw(f){
  const width=f.el.clientWidth, offset=f.el.scrollLeft,mini=width<210
  const lo=Math.max(0,Math.floor(offset/unit)-1),hi=Math.min(count,Math.ceil((offset+width)/unit)+1)
  const center=xcoord(active,offset)
  const backdrop='<rect class="active-band" x="'+(center-unit*.44)+'" width="'+unit*.88+'" y="6" height="244" rx="8" fill="#edf7f3"/>'
  const lines=grid.map(y=>'<path d="M0 '+y+'H'+width+'" stroke="#d9e5e1" stroke-width="1"/>').join('')
  let paths='',marks='',captions='',dates=''
  for(const key of names){
   const scale=key==='rank'?ry:py
   let path='',connected=false
   for(let i=lo;i<hi;i++){
    const p=f.g.points[i], val=p[key]
    if(val===null){connected=false;continue}
    if(key==='rank'&&p.scope!==f.g.points[i-1]?.scope)connected=false
    const x=xcoord(i,offset),y=scale(val)
    path+=(connected?'L':'M')+x.toFixed(2)+' '+y.toFixed(2)+' '
    connected=true
    const result=key==='opp'?flip[p.result]:p.result
    const fill=colors[result],common=' data-key="'+key+'" data-outcome="'+result+'" data-at="'+i+'"'
    const same=key==='opp'&&p.own===p.opp
    if(key==='rank'&&result==='loss')marks+='<rect'+common+' x="'+(x-5)+'" y="'+(y-5)+'" width="10" height="10" rx="1" fill="'+fill+'" stroke="white" stroke-width="1.4"/>'
    else marks+='<circle'+common+' cx="'+x+'" cy="'+y+'" r="'+(same?7.3:5.2)+'" fill="'+(same?'none':fill)+'" stroke="'+(same?fill:'#fff')+'" stroke-width="'+(same?2:1.4)+'"/>'
   }
   if(path)paths+='<path data-line="'+key+'" d="'+path+'" stroke="'+keyColor[key]+'" stroke-width="'+(key==='rank'?2:2.4)+'" '+(key==='rank'?'stroke-dasharray="2.5 5"':'')+' fill="none"/>'
  }
  for(let i=lo;i<hi;i++){
   const p=f.g.points[i],x=xcoord(i,offset)
   const info=names.filter(k=>p[k]!==null).map(k=>({k,y:(k==='rank'?ry:py)(p[k])})).sort((a,b)=>a.y-b.y)
   const used=[]
   if(values&&(!mini||i===active))for(const {k,y} of info){
    const candidates=[-14,16,-30,32,-46,48,-62,64,-78,80].map(dy=>y+dy)
    const ty=candidates.find(v=>v>8&&v<247&&used.every(b=>Math.abs(b-v)>=15)&&info.every(q=>Math.abs(q.y-v)>11))
    if(ty===undefined)continue
    used.push(ty)
    captions+='<text x="'+x+'" y="'+ty+'" class="numeric" fill="'+keyColor[k]+'" text-anchor="middle" dominant-baseline="middle">'+labelVal(k,p[k])+'</text>'
   }
   dates+=matchTick(p.r,f.g.all-p.index,x,268,active===i,unit)
  }
  f.svg.innerHTML='<svg aria-hidden="true" viewBox="0 0 '+width+' '+H+'" width="'+width+'" height="'+H+'">'+backdrop+lines+paths+marks+captions+dates+'</svg>'
  const p=selected(f)
  const text='นัดที่ '+(f.g.all-p.index)+' · '+fmt.format(new Date(p.date))+' · '+p.r.a+' '+p.r.score+' '+p.r.b
  f.el.setAttribute('aria-label','กราฟ '+p.team+' · '+text+' · ใช้ลูกศรซ้ายขวาเลือกนัด และ Enter เพื่อดูประวัติ')
  if(f.detail.dataset.i!==String(active)){
   f.detail.dataset.i=String(active)
   f.detail.innerHTML='<div><div class="detail-match"><span class="res '+p.result+'">'+(labels[p.result]||'—')+'</span><strong>'+esc(text)+'</strong></div><small>ราคา '+esc(p.team)+' '+numberOdd(p.own)+' · คู่แข่ง '+numberOdd(p.opp)+' · อันดับคู่แข่ง '+rankText(p.rank)+(p.r.book?' · '+esc(p.r.book):'')+'</small></div><button type="button" class="jump" data-owner="'+f.g.i+'" data-match="'+p.index+'">ดูนัดนี้ ↓</button>'
  }
 }
 function paint(){raf=0;for(const f of frames)draw(f)}
 function invalidate(){if(!raf)raf=requestAnimationFrame(paint)}
 function go(i,pan){
  active=Math.min(count-1,Math.max(0,i))
  graphCursor=selected(frames[0]).r
  if(pan)for(const f of frames)f.el.scrollLeft=(active+.5)*unit-f.el.clientWidth/2
  invalidate()
 }
 function measure(){
  const width=Math.min(...frames.map(f=>f.el.clientWidth))
  if(width<1)return
  const min=Math.max(tickWidth(frames[0].g.all,width<210),width<210?0:width<400?68:values?76:64)
  const cols=Math.min(count,Math.max(1,Math.floor(width/min)))
  unit=width/cols
  extent=Math.round(unit*count)
  for(const f of frames){
   f.track.style.width=extent+'px'
   f.svg.style.width=f.el.clientWidth+'px'
  }
  go(active,true)
  paint()
 }
 const ro=new ResizeObserver(measure)
 for (const f of frames){
  const idx=e=>Math.min(count-1,Math.max(0,Math.floor((e.clientX-f.el.getBoundingClientRect().left+f.el.scrollLeft)/unit)))
  f.el.onpointermove=e=>{if(e.pointerType==='mouse'&&idx(e)!==active)go(idx(e),false)}
  f.el.onclick=e=>{
   if(e.clientY-f.el.getBoundingClientRect().top>=H)return
   go(idx(e),false)
   paint()
   f.detail.querySelector('.jump').click()
  }
  f.el.onkeydown=e=>{
   const k=e.key
   if(k==='Enter'){e.preventDefault();paint();f.detail.querySelector('.jump').click();return}
   if(['ArrowLeft','ArrowRight','End','Home'].includes(k)){
    e.preventDefault()
    go(k==='Home'?0:k==='End'?count-1:active+(k==='ArrowLeft'?-1:1),true)
   }
  }
  f.el.onscroll=()=>{
   for(const g of frames)if(g!==f&&Math.abs(g.el.scrollLeft-f.el.scrollLeft)>.9)g.el.scrollLeft=f.el.scrollLeft
   const left=f.el.scrollLeft, right=left+f.el.clientWidth
   if((active+.5)*unit<left||(active+.5)*unit>right)active=Math.min(count-1,Math.floor((left+right)/2/unit))
   graphCursor=selected(f).r
   invalidate()
  }
  ro.observe(f.el)
 }
 measure()
 return ()=>{ro.disconnect();cancelAnimationFrame(raf);for(const f of frames)f.el.onscroll=null}
}
function graphDraw(){
 graphCleanup()
 const frames=Array.from(shadow.querySelectorAll('.graph-card .plot-scroll')).map(el=>{
  const card=el.closest('.graph-card'),g=currentGraphs[Number(card.dataset.graph)]
  return {el,g,card,track:el.firstElementChild,svg:el.firstElementChild.firstElementChild,detail:card.querySelector('.chart-detail')}
 })
 const groups=pair?[frames]:frames.map(f=>[f])
 const clean=groups.filter(g=>g.length).map(drawPrices)
 graphCleanup=()=>clean.forEach(fn=>fn())
}
shadow.addEventListener('change',e=>{
 const id=e.target.id
 if(id==='graph-view')graphOptions.view=e.target.value
 else if(id==='graph-range')graphOptions.range=Number(e.target.value)
 else if(id==='show-values')graphOptions.values=e.target.checked
 else return
 render()
 $('#'+id).focus({preventScroll:true})
})


const rankPeriods=new Map()
let matchupsOnly=false
let rankPanels=[],endMovement=()=>{}
function rankPeriod(){return rankPeriods.get(sport)||'follow'}
function rankControl(d){
 const options=[['follow','ตามช่วงเวลาด้านบน'],['all','ทุกฤดูกาล'],...seasons.map(id=>[id,id])]
 const years=options.map(([id,label])=>'<option value="'+esc(id)+'" '+(rankPeriod()===id?'selected':'')+'>'+esc(label)+'</option>').join('')
 const type=pair?'<select id="rank-opponents" aria-label="คู่แข่งในกราฟอันดับ"><option value="all">ทุกคู่แข่ง</option><option value="pair" '+(matchupsOnly?'selected':'')+'>เฉพาะที่พบกัน</option></select>':''
 return '<div class="rank-controls"><div class="rank-fields"><label for="rank-season">ฤดูกาลของกราฟอันดับ</label><select id="rank-season">'+years+'</select>'+type+'</div><small>กราฟอันดับรวมทุกนัดในช่วงที่เลือก โดยไม่จำกัดจำนวนหรือฝั่ง</small></div>'
}
function rankSeries(d,i){
 const name=d.clubs[i],p=rankPeriod()
 const games=d.rows.filter(r=>{
  if(!r.players.includes(i)||!categoryMatch(r))return false
  if(pair&&matchupsOnly&&!meeting(r))return false
  if(p==='follow')return inPeriod(r)
  return p==='all'||p===r.season
 }).reverse()
 const m={name,i,events:[],up:0,down:0,same:0,n:games.length,ranked:0,best:null,worst:null,latest:null}
 const tallyWdl={win:0,draw:0,loss:0}
 games.forEach((r,index)=>{
  const self=isA(r,name)
  const place=r[self?'rankA':'rankB']
  const rank=validRank(place)?place:null
  const prev=m.events[index-1]
  const delta=rank&&prev?.rank&&prev.r.season===r.season&&rankScope(prev.r,name)===rankScope(r,name)?prev.rank-rank:null
  const result=outcome(r,name)
  if(result)tallyWdl[result]++
  const item={r,index,rank,delta,opponent:self?r.b:r.a,prev:delta===null?null:prev.rank,record:{...tallyWdl},result}
  if(rank){
   m.ranked++
   m.latest=item
  }
  if(delta!==null)m[delta>0?'up':delta<0?'down':'same']++
  m.events.push(item)
 })
 if(m.latest){
  const scope=rankScope(m.latest.r,name)
  for(const item of m.events)if(item.rank){
   if(rankScope(item.r,name)!==scope){m.mixed=true;continue}
   m.best=m.best===null?item.rank:Math.min(m.best,item.rank)
   m.worst=m.worst===null?item.rank:Math.max(m.worst,item.rank)
  }
 }
 m.compared=m.up+m.down+m.same
 return m
}
const rankDelta=d=>d===null?'—':d>0?'+'+d:String(d)
const abbrRank=x=>x?'#'+x:'—'
const rkind=v=>v===null?'missing':v>0?'positive':v<0?'negative':'flat'
function movementCard(m){
 const h='<div class="movement-head"><h2>อันดับก่อนแข่งรายนัด</h2><span>'+esc(m.name)+' · '+tally(m.n)+' นัด</span></div>'
 const basis=config.rankDescription||(sport==='TN'?'อันดับจากคลัง Rallybook · ประเภทคู่ใช้ค่าเฉลี่ยเมื่อยืนยันได้ครบทั้งสองคน':m.events.some(x=>x.rank&&(x.r.rankKinds?x.r.rankKinds[isA(x.r,m.name)?0:1]==='rb':x.r.rbRank))?'RB คำนวณจากผลก่อนแข่ง · เทียบเฉพาะชุดอันดับเดียวกัน':'เทียบเฉพาะอันดับก่อนแข่งในชุดและฤดูกาลเดียวกัน')
 const groups={division:'อันดับรุ่นจากคลัง',poll:'อันดับจากโพล',points:'อันดับคะแนนสะสม',regional:'อันดับยุโรป',official:'อันดับประกาศ',entry:'อันดับในรายการ WTT',national:'อันดับประเทศ',league:'อันดับลีก',board:'ตารางเรตติ้ง',tour:'อันดับทัวร์',rb:'RB'}
 const counts={}
 for(const item of m.events){
  if(!item.rank)continue
  const k=item.r.rankKinds?.[isA(item.r,m.name)?0:1]??(item.r.rbRank?'rb':'')
  if(groups[k])counts[k]=(counts[k]||0)+1
 }
 const breakdown=Object.keys(groups).filter(k=>counts[k]).map(k=>groups[k]+' '+tally(counts[k])).join(' · ')
 const stamp=m.latest?.r.rankLabels?.[isA(m.latest?.r||{},m.name)?0:1]||''
 const note=m.mixed?'<div>อันดับดีที่สุดและต่ำสุดอิงชุดล่าสุด · '+esc(stamp)+'</div>':''
 const source='<div class="rank-source">'+esc(basis)+' · พบอันดับ '+tally(m.ranked)+' / '+tally(m.n)+' นัด'+(Object.keys(counts).some(k=>k!=='rb')?'<div class="proof-summary">'+esc(breakdown)+' · กดเลขอันดับในประวัติเพื่อดูแหล่งข้อมูล</div>':'')+note+'</div>'
 const latest=m.latest?fmt.format(new Date(m.latest.r.date)):''
 const vals='<div class="rank-values"><div><span>ล่าสุดที่พบ</span><b>'+abbrRank(m.latest?.rank)+'</b><small>'+latest+'</small></div><div><span>ดีที่สุด</span><b>'+abbrRank(m.best)+'</b></div><div><span>ต่ำสุด</span><b>'+abbrRank(m.worst)+'</b></div></div>'
 const meta='<div class="r-deltas"><span class="positive">↑ ดีขึ้น '+tally(m.up)+'</span><span class="negative">↓ ลดลง '+tally(m.down)+'</span><span>คงเดิม '+tally(m.same)+'</span><small>เทียบได้ '+tally(m.compared)+' / '+tally(Math.max(0,m.n-1))+' ช่วง</small></div>'
 const plot='<div class="movement-labels">'+(m.ranked?'<b>Δ อันดับ</b><span><i></i>อันดับก่อนแข่ง</span>':'<b>ผลรายนัด · ยังไม่มีอันดับก่อนแข่ง</b>')+'</div>'+
 '<div class="movement-area"><div class="r-ticks"></div><div class="r-window" tabindex="0" role="group" aria-label="อันดับรายนัด '+esc(m.name)+' ใช้ลูกศรเพื่อเปลี่ยนนัด"><div class="r-band"><div class="r-view"></div></div></div><div class="r-axis"></div></div>'+
 '<div class="r-inspect"><div class="r-detail" aria-live="polite"></div><div class="r-jumps"><button data-step="-1" aria-label="นัดก่อนหน้า">‹</button><button data-inspect>ดูนัดนี้</button><button data-step="1" aria-label="นัดถัดไป">›</button></div></div>'
 return '<section class="movement" data-rank-panel="'+m.i+'">'+h+source+(m.n?vals+meta+plot+(m.ranked?'':'<div class="no-places">ไม่มีบันทึกอันดับก่อนแข่งในช่วงนี้ เลือกวันเพื่อดูผลการแข่งขันได้</div>'):'<div class="graph-empty">ไม่พบนัดในช่วงนี้</div>')+'</section>'
}
function movementDetails(m,i){
 const pt=m.events[i],r=pt.r,old=m.events[i-1],rec=pt.record
 const total=rec.win+rec.draw+rec.loss
 const stamp=r=>fmt.format(new Date(r.date))+(r.start?' '+hours.format(new Date(r.start))+' น.':'')
 const span=fmt.format(new Date(m.events[0].r.date))+' – '+fmt.format(new Date(r.date))
 const outcomeLabel=labels[pt.result]||'ยังไม่ยืนยัน'
 const resultText=kinds.map(k=>'<div class="hover-count '+k+'">'+labels[k]+' <b>'+rec[k]+'</b> <small>'+percent(rec[k],total)+'</small></div>').join('')
 return '<div class="hover-data"><b>'+esc(m.name)+' · นัดที่ '+tally(i+1)+'</b><div>'+esc(r.a)+' <strong>'+esc(r.score)+'</strong> '+esc(r.b)+' · '+outcomeLabel+'</div><div class="hover-dates">'+esc(r.league||'')+'</div><div class="hover-dates">'+(old&&pt.delta!==null?'เทียบ '+stamp(old.r)+' → ':'')+stamp(r)+'</div><div class="rank-line">'+(pt.delta===null?'อันดับ '+rankText(pt.rank)+' · ไม่มีผลต่างที่เทียบได้':abbrRank(pt.prev)+' → '+abbrRank(pt.rank)+' <b class="'+rkind(pt.delta)+'">('+rankDelta(pt.delta)+')</b>')+'</div>'+(pt.rank?'<div class="hover-dates">'+esc(r.rankLabels?.[isA(r,m.name)?0:1]||r.rankSource||'')+'</div>':'')+'<div class="cumulative">ผลงานสะสม '+total+' นัด · '+span+'</div><div class="hover-results">'+resultText+'</div></div>'
}
function inspectRank(m,i){
 const point=m.events[i],r=point.r
 const pop=document.createElement('dialog')
 pop.className='match-dialog'
 pop.innerHTML='<div><b>'+esc(m.name)+' · นัดที่ '+tally(i+1)+' / '+tally(m.n)+'</b><button type="button" aria-label="ปิดหน้าต่าง">ปิด ×</button></div>'+
 '<p>'+tournament(r)+'</p>'+fixture(r,m.name)+movementDetails(m,i)
 shadow.appendChild(pop)
 pop.addEventListener('close',()=>pop.remove())
 pop.querySelector('button').onclick=()=>pop.close()
 pop.showModal()
}
let rankMemory=new Map()
function mountMovement(){
 endMovement()
 endMovement=()=>{}
 const panels=Array.from(shadow.querySelectorAll('.movement[data-rank-panel]')).map(parent=>{
  const m=rankPanels[Number(parent.dataset.rankPanel)],el=parent.querySelector('.r-window')
  const saved=m.events.findIndex(pt=>rankMemory.get(m.name)===pt.r)
  return {parent,m,el,view:parent.querySelector('.r-view'),idx:saved<0?m.n-1:saved,unit:0,detail:parent.querySelector('.r-detail')}
 }).filter(f=>f.el)
 if(!panels.length)return
 const pts=panels.flatMap(f=>f.m.events)
 const places=pts.map(p=>p.rank).filter(Boolean)
 const pretty=n=>[1,2,3,4,5,6,8,10,15,20,25,30,40,50,60,75,100,125,150,200,250,500,1000].find(v=>v>=n)||Math.ceil(n/500)*500
 const high=places.length?Math.max(...places):5,low=places.length?Math.min(...places):1
 const unitRank=pretty((high-low)/4),r0=Math.max(1,Math.round((low+high)/2-2*unitRank))
 const amplitude=2*pretty(Math.max(1,...pts.map(p=>Math.abs(p.delta||0)))/2)
 const center=127,deltaSpan=94,ht=286
 const yRank=n=>center-deltaSpan+(n-r0)*deltaSpan/(2*unitRank)
 const yBar=n=>center-deltaSpan*n/amplitude
 const colorDelta=n=>n>0?'#1565c5':n<0?'#ca303a':'#879894'
 const paired=pair&&matchupsOnly&&panels.length===2
 let raf=0
 function inspect(f){
  const point=f.m.events[f.idx]
  const x=point.r
  f.detail.innerHTML='<div><b>'+fmt.format(new Date(x.date))+'</b> · '+esc(point.opponent)+'</div><div><span>'+tally(f.idx+1)+' / '+tally(f.m.n)+'</span> · '+(point.prev?'#'+point.prev+' → ':'')+rankText(point.rank)+(point.delta===null?'':' <strong class="'+rkind(point.delta)+'">('+rankDelta(point.delta)+')</strong>')+'</div>'
  const label=x.rankLabels?.[isA(x,f.m.name)?0:1]
  if(label&&x.rankLinks?.some(Boolean))f.detail.innerHTML+='<small>'+esc(label)+'</small>'
  f.parent.querySelector('[data-step="-1"]').disabled=f.idx===0
  f.parent.querySelector('[data-step="1"]').disabled=f.idx===f.m.n-1
 }
 function draw(f){
  const width=f.el.clientWidth, left=f.el.scrollLeft, unit=f.unit, mini=width<190
  if(!unit||width<1)return
  const x=j=>(j+.5)*unit-left
  const min=Math.max(0,Math.floor(left/unit)-1),max=Math.min(f.m.n,Math.ceil((left+width)/unit)+1)
  const barWidth=Math.min(41,unit*.55)
  const band='<rect fill="#eff8f5" rx="7" y="6" x="'+(x(f.idx)-unit*.44)+'" width="'+unit*.88+'" height="223"/>'
  let bars='',line='',points='',stamps='',connected=false
  for(let i=min;i<max;i++){
   const item=f.m.events[i],n=item.rank,delta=item.delta,cx=x(i)
   const sy=n?yRank(n):0,bar=delta===null?center:yBar(delta)
   const label=String(rankDelta(delta))
   let ly=null
   if(delta!==null){
    const color=colorDelta(delta),height=Math.max(2,Math.abs(center-bar))
    bars+='<rect data-delta="'+delta+'" x="'+(cx-barWidth/2)+'" y="'+Math.min(center,bar)+'" fill="'+color+'" width="'+barWidth+'" height="'+height+'" rx="1.5"/>'
    if(!mini||i===f.idx){
     const sign=delta<0?1:-1
     ly=center+sign*(height<23?10:Math.max(12,height*.54))
     if(n&&Math.abs(sy-ly)<15)ly=sy+sign*18
     const box=Math.max(21,label.length*7+8)
     stamps+='<rect x="'+(cx-box/2)+'" y="'+(ly-9)+'" width="'+box+'" height="18" fill="'+color+'" rx="4"/><text x="'+cx+'" y="'+ly+'" fill="#fff" class="delta-label">'+label+'</text>'
    }
   }else{
    bars+='<path stroke="#94a6a2" stroke-width="1.8" d="M'+(cx-4)+' '+center+'h8"/>'
   }
   if(!f.m.ranked){
    const fill={win:'#d8edff',loss:'#ffdfeb',draw:'#ffe875'}[item.result]
    points+='<rect x="'+(cx-14)+'" y="'+(center-14)+'" width="28" height="28" rx="7" fill="'+fill+'"/><text x="'+cx+'" y="'+(center+4)+'" fill="'+chartColors[item.result]+'" class="rank-value">'+letters[item.result]+'</text>'
   }
   if(n){
    line+=(connected&&delta!==null?'L':'M')+cx.toFixed(2)+' '+sy.toFixed(2)+' '
    connected=true
    points+='<circle cx="'+cx+'" cy="'+sy+'" r="'+(mini?3.7:5.1)+'" fill="#087057" stroke="white" stroke-width="1.5" data-rank="'+n+'"/>'
    if(!mini||i===f.idx){
     const textY=[sy-15,sy+15,sy-26,sy+26].find(y=>y>=9&&y<=228&&(ly===null||Math.abs(y-ly)>17))
     if(textY!==undefined)stamps+='<text class="rank-value" fill="#065744" x="'+cx+'" y="'+textY+'">'+n+'</text>'
    }
   }else connected=false
   stamps+=matchTick(item.r,item.index+1,cx,249,i===f.idx,unit)
  }
  const grid=[-2,-1,0,1,2].map(j=>'<path d="M0 '+(center+j*deltaSpan/2)+'H'+width+'" stroke="'+(j===0?'#899f97':'#dbe6e1')+'" stroke-width="'+(j===0?1.3:1)+'"/>').join('')
  f.view.innerHTML='<svg viewBox="0 0 '+width+' '+ht+'" aria-hidden="true">'+band+grid+bars+'<path d="'+line+'" stroke="#087057" stroke-width="2.4" fill="none"/>'+points+stamps+'</svg>'
  inspect(f)
 }
 function paint(){raf=0;for(const f of panels)draw(f)}
 function invalidate(){if(!raf)raf=requestAnimationFrame(paint)}
 function move(f,i,centerIt){
  const next=Math.max(0,Math.min(f.m.n-1,i))
  for(const panel of (paired?panels:[f])){
   panel.idx=next
   rankMemory.set(panel.m.name,panel.m.events[next].r)
   if(centerIt)panel.el.scrollLeft=(next+.5)*panel.unit-panel.el.clientWidth/2
  }
  invalidate()
 }
 function measure(){
  for(const f of panels){
   const width=f.el.clientWidth
   if(!width)continue
   const narrow=width<190
   const min=Math.max(tickWidth(f.m.n,narrow),narrow?0:64)
   const num=Math.max(1,Math.min(f.m.n,Math.floor(width/min)))
   f.unit=width/num
   f.el.firstElementChild.style.width=Math.round(f.unit*f.m.n)+'px'
   f.view.style.width=width+'px'
   f.el.scrollLeft=(f.idx+.5)*f.unit-width/2
  }
  invalidate()
 }
 const observer=new ResizeObserver(measure)
 for(const f of panels){
  const tick=(j,text)=>'<span style="top:'+(center+(j-2)*deltaSpan/2)+'px">'+text+'</span>'
  f.parent.querySelector('.r-ticks').innerHTML=(!f.m.ranked?[]:[0,1,2,3,4]).map(j=>tick(j,rankDelta(amplitude*(2-j)/2))).join('')
  f.parent.querySelector('.r-axis').innerHTML=f.m.ranked?[0,1,2,3,4].map(j=>tick(j,'#'+(r0+j*unitRank))).join(''):''
  const index=e=>Math.max(0,Math.min(f.m.n-1,Math.floor((e.clientX-f.el.getBoundingClientRect().left+f.el.scrollLeft)/f.unit)))
  const tip=document.createElement('div')
  tip.className='rank-tip'
  tip.role='tooltip'
  tip.hidden=true
  f.parent.append(tip)
  function showTip(){
   tip.innerHTML=movementDetails(f.m,f.idx)
   tip.hidden=false
   const parent=f.parent.getBoundingClientRect(),plot=f.el.getBoundingClientRect()
   const pos=plot.left-parent.left+(f.idx+.5)*f.unit-f.el.scrollLeft
   const left=pos<parent.width/2?pos+17:pos-tip.offsetWidth-17
   tip.style.left=Math.max(5,Math.min(parent.width-tip.offsetWidth-5,left))+'px'
   tip.style.top=(plot.top-parent.top+8)+'px'
  }
  f.el.onpointermove=e=>{if(e.pointerType==='mouse'&&(index(e)!==f.idx||tip.hidden)){move(f,index(e),false);showTip()}}
  f.el.onpointerleave=()=>{tip.hidden=true}
  f.el.onblur=()=>{tip.hidden=true}
  f.el.onclick=e=>{if(e.clientY-f.el.getBoundingClientRect().top<ht){move(f,index(e),false);inspectRank(f.m,f.idx)}}
  f.el.onkeydown=e=>{
   const k=e.key
   if(k==='Escape'){tip.hidden=true;return}
   if(!['ArrowLeft','ArrowRight','Enter','Home','End'].includes(k))return
   e.preventDefault()
   if(k==='Enter')inspectRank(f.m,f.idx)
   else {move(f,k==='Home'?0:k==='End'?f.m.n-1:f.idx+(k==='ArrowLeft'?-1:1),true);showTip()}
  }
  f.el.onscroll=()=>{
   tip.hidden=true
   const left=f.el.scrollLeft
   if(paired)for(const other of panels)if(f!==other&&Math.abs(other.el.scrollLeft-left)>1)other.el.scrollLeft=left
   if((f.idx+.5)*f.unit<left||(f.idx+.5)*f.unit>left+f.el.clientWidth)move(f,Math.floor((left+f.el.clientWidth/2)/f.unit),false)
   invalidate()
  }
  for(const b of f.parent.querySelectorAll('[data-step]'))b.onclick=()=>move(f,f.idx+Number(b.dataset.step),true)
  f.parent.querySelector('[data-inspect]').onclick=()=>inspectRank(f.m,f.idx)
  observer.observe(f.el)
 }
 measure()
 paint()
 endMovement=()=>{cancelAnimationFrame(raf);observer.disconnect();for(const f of panels)f.el.onscroll=null}
}
shadow.addEventListener('change',e=>{
 if(e.target.id==='rank-season')rankPeriods.set(sport,e.target.value)
 else if(e.target.id==='rank-opponents')matchupsOnly=e.target.value==='pair'
 else return
 rankMemory.clear()
 render()
 $('#'+e.target.id).focus({preventScroll:true})
})

// A single profile has no second set of results. Let the reader choose an
// actual opponent, then resolve both identities in the all-sports archive.
function chooseOpponent(){
 const pop=document.createElement('dialog')
 pop.className='match-dialog select-opponent'
 const choices=new Map()
 for(const row of games){
  const side=row.players[0]===0?'b':'a'
  const key=config.archiveKeys?row[side+'Key']:row.archiveIds?.[side]
  const owner=config.archiveKeys?teams[0].id:row.archiveIds?.[side==='a'?'b':'a']
  const name=row[side]
  const id=key?JSON.stringify([owner,key]):name
  if(!name)continue
  if(!choices.has(id))choices.set(id,{key,owner,name,league:row.league,count:0})
  choices.get(id).count++
 }
 const list=[...choices.values()].sort((a,b)=>b.count-a.count)
 const intro=config.comparisonName||clubs[0]
 pop.innerHTML='<div><b>เลือกคู่เปรียบเทียบของ '+esc(intro)+'</b><button type="button">ปิด ×</button></div>'+
  '<p>เปิดประวัติของทั้งสองฝ่ายในหน้ากีฬา '+(config.comparisonName?'โดยใช้ผลงานของทีม':'')+'</p>'+
  '<label>คู่แข่ง <input type="search" placeholder="ค้นหาชื่อ"></label><nav></nav>'
 shadow.append(pop)
 const nav=pop.querySelector('nav')
 const search=pop.querySelector('input')
 const draw=()=>{
  const query=search.value.toLowerCase().trim()
  nav.innerHTML=list.filter(r=>r.name.toLowerCase().includes(query)).map(r=>{
   const p=new URLSearchParams({hub:'duel',sport,a:intro,b:r.name,hxLayout:'split',hxMode:'personal',n:String(limit)})
   if(r.owner&&r.key){p.set('aid',r.owner);p.set('bid',r.key)}
   else if(r.league)p.set('league',r.league)
   if(season)p.set('season',season)
   if(calendar().kind==='dates'){
    p.set('hxDates','1')
    if(calendar().from)p.set('hxFrom',calendar().from)
    if(calendar().to)p.set('hxTo',calendar().to)
   }
   return '<a href="/sports-center.html?'+esc(p)+'"><b>'+esc(r.name)+'</b><small>'+esc(r.league)+' · '+tally(r.count)+' นัด</small></a>'
  }).join('')||'<p>ไม่พบคู่แข่งที่ตรงกับชื่อ</p>'
 }
 search.oninput=draw
 pop.querySelector('button').onclick=()=>pop.close()
 pop.onclose=()=>pop.remove()
 draw()
 pop.showModal()
 search.focus()
}
function historyCards(list,i,half){
 const start=historyPage*PAGE_SIZE
 const rows=list.slice(start,start+PAGE_SIZE)
 if(!rows.length)return '<p class="blank">ไม่มีผลการแข่งขันในหน้านี้</p>'
 const groups=[]
 for(const [j,r] of rows.entries()){
  const header=tournament(r)
  if(groups.at(-1)?.header!==header)groups.push({header,items:[]})
  groups.at(-1).items.push(fixture(r,clubs[i],start+j,half))
 }
 return groups.map(({header,items})=>half?'<div class="group-header">'+header+'</div>'+items.join(''):
  '<section class="card"><div class="head">'+header+'<span class="clock">'+icon('clock')+' เวลาไทย</span></div>'+items.join('')+'</section>').join('')
}
function splitGames(selection){
 const halves=clubs.map((team,i)=>{
  const body=historyCards(selection[i].games,i,true)
  return '<section data-half="'+i+'" class="half" aria-label="'+esc(team)+'">'+halfSummary(d,selection,i)+movementCard(rankPanels[i])+graphCard(currentGraphs[i])+
    '<div class="half-history">ประวัติของ '+esc(team)+'</div>'+(pair?body:'<div class="independent">'+body+'</div>')+'</section>'
 }).join('')
 const first=selection[0].games.slice(historyPage*PAGE_SIZE,(historyPage+1)*PAGE_SIZE)
 const groups=first.filter((r,j)=>!j||tournament(first[j-1])!==tournament(r)).length
 return '<div class="duo" style="--tracks:'+(pair?4+first.length+(groups||1):5)+'">'+halves+'</div>'
}
function render(){
 graphCleanup()
 endMovement()
 const selection=subsets()
 const current=selection[who]
 const total=doublePane()?Math.max(...selection.map(s=>s.games.length)):current.games.length
 historyPage=Math.min(Math.max(0,historyPage),Math.max(0,Math.ceil(total/PAGE_SIZE)-1))
 rankPanels=clubs.map((_,i)=>rankSeries(d,i))
 currentGraphs=selection.map((_,i)=>graphSet(d,selection,i))
 const controls=rankControl(d),tools=graphTools(),pager=histPager(total)
 const modes=both?'<div class="tabs">'+button('mode',0,icon('people')+(teamSport?'รายทีม':'รายบุคคล'),!pair)+button('mode',1,icon('compare')+'พบกัน H2H',pair)+'</div>':''
 const caption=pair?'ผลการพบกัน H2H':teamSport?'ประวัติรายทีม':'ประวัติการแข่งขัน'
 const heading='<div class="bar"><h2>'+caption+'</h2><div class="view-controls">'+layoutPicker()+modes+'</div></div>'
 const blank='<div class="blank">ไม่พบผลการแข่งขันที่ตรงกับตัวกรอง <button type="button" data-reset>ล้างตัวกรอง</button></div>'
 const body=doublePane()?'<div class="form-panel compare-filter">'+filters()+controls+tools+'</div>'+pager+splitGames(selection)+graphNote()+(total?'':blank)+pager:
 formPanel(d,selection)+'<div class="single-graph">'+controls+movementCard(rankPanels[who])+tools+graphCard(currentGraphs[who])+graphNote()+'</div>'+pager+(total?historyCards(current.games,who,false):blank)+pager
 view.innerHTML=heading+body
 graphDraw()
 mountMovement()
 for(const row of shadow.querySelectorAll('.form-run'))row.scrollTop=row.scrollHeight
 config.change?.({pair,who,limit,venue,division,season,category,calendar:calendar(),layout:compareLayout,selection})
}
shadow.addEventListener('change',e=>{
 const t=e.target
 if(t.matches('.history-choose'))return chooseHistoryPage(+t.value)
 if(t.id==='history-season')season=t.value
 else if(t.id==='history-category')category=t.value
 else if(t.id==='history-division')division=t.value
 else return
 historyPage=0
 rankPeriods.clear()
 rankMemory.clear()
 graphCursor=null
 render()
 $('#'+t.id)?.focus({preventScroll:true})
})
shadow.addEventListener('click',ev=>{
 const t=ev.target.closest('button')
 if(!t||ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.altKey)return
 const k=t.dataset
 if(k.match!==undefined){
  const i=+k.owner,j=+k.match
  if(!doublePane())who=i
  historyPage=Math.floor(j/PAGE_SIZE)
  render()
  const selector='[data-index="'+j+'"]'
  const target=$(doublePane()?'[data-half="'+i+'"] '+selector:selector)
  if(pair&&doublePane())$('[data-half="'+(1-i)+'"] '+selector)?.classList.add('paired-focus')
  target?.focus({preventScroll:true})
  target?.scrollIntoView({block:'center'})
  return
 }
 if(k.hist!==undefined)return chooseHistoryPage(historyPage+Number(k.hist))
 if(k.layout){
  if(!both&&k.layout==='split')return chooseOpponent()
  compareLayout=k.layout
  try{localStorage.setItem('rallybook:history-layout',compareLayout)}catch{}
 }else if(k.mode!==undefined)pair=k.mode==='1'
 else if(k.team!==undefined)who=+k.team
 else if(k.limit!==undefined)limit=+k.limit
 else if(k.venue)venue=k.venue
 else if(k.period){calendar().kind=k.period;rankPeriods.clear()}
 else if(k.clearDates!==undefined)Object.assign(calendar(),{from:'',to:'',draft:null})
 else if(k.reset!==undefined){
  calendars.clear()
  season=division=category=''
  venue='all'
  limit=10
  rankPeriods.clear()
 }else return
 if(!k.layout){historyPage=0;graphCursor=null}
 render()
 const key=Object.keys(k)[0]
 if(/^(layout|mode|team|limit|venue|period)$/.test(key))$('[data-'+key+'="'+k[key]+'"]')?.focus({preventScroll:true})
})
root.cleanup=()=>{graphCleanup();endMovement()}
render()
return ()=>root.remove()
}
window.rbHistory=Object.freeze({...window.rbHistory,mount})
})()
