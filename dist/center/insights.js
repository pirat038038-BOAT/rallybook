;(() => {
'use strict'
const enc=encodeURIComponent
const h=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const num=x=>x!=null&&/^-?\d+(?:\.\d+)?$/.test(String(x))?Number(x):null
const fmt=x=>num(x)==null?'—':Number(x).toLocaleString('en',{maximumFractionDigits:2})
const pair=x=>Array.isArray(x)&&x.length===2&&x.every(n=>num(n)!=null)
const score=x=>pair(x)?x.map(fmt).join(' – '):'—'
const gameSport=m=>m.sport||(typeof sport!=='undefined'?sport:new URLSearchParams(location.search).get('sport'))||'FB'
const season=m=>m.season||String(m.id||'').split('/')[1]||''
const teams=m=>[m.home,m.away]
const date=d=>/^\d{4}-\d\d-\d\d/.test(d)?new Date(d.slice(0,10)+'T12:00:00Z').toLocaleDateString('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'}):d
const note=text=>`<p class="ri-note">${h(text)}</p>`
const block=(title,body,open=false)=>body?`<details class="ri-block"${open?' open':''}><summary>${h(title)}</summary><div class="ri-section">${body}</div></details>`:''
const names={
 hits:'ฮิต',homeRuns:'โฮมรัน',RBIs:'ตีให้ทำรัน',passingYards:'ระยะขว้าง (หลา)',rushingYards:'ระยะวิ่ง (หลา)',receivingYards:'ระยะรับบอล (หลา)',totalYards:'ระยะรวม (หลา)',errors:'ผิดพลาด',gamesWon:'เกมที่ชนะ',setsWon:'เซตที่ชนะ',
 possession:'ครองบอล',xg:'ประตูที่คาดหวัง (xG)',shots:'โอกาสยิง',sot:'ยิงตรงกรอบ',blockedShots:'ยิงติดบล็อก',woodwork:'ชนเสาหรือคาน',corners:'เตะมุม',saves:'เซฟ',offsides:'ล้ำหน้า',fouls:'ฟาวล์',yellow:'ใบเหลือง',red:'ใบแดง',passes:'จ่ายบอล',accuratePasses:'จ่ายบอลสำเร็จ',tackles:'เข้าสกัด',interceptions:'ตัดบอล',goals:'ประตู',
 fieldGoalsMade:'ชู้ตลง',fieldGoalPct:'ชู้ตลง',threePointFieldGoalsMade:'ยิงสามแต้มลง',threePointPct:'สามแต้มลง',freeThrowsMade:'ลูกโทษลง',freeThrowPct:'ลูกโทษลง',rebounds:'รีบาวด์',offensiveRebounds:'รีบาวด์เกมรุก',defensiveRebounds:'รีบาวด์เกมรับ',assists:'แอสซิสต์',steals:'แย่งบอล',blocks:'บล็อก',turnovers:'เสียการครองบอล',fastBreakPoints:'แต้มจากเกมเร็ว',pointsInPaint:'แต้มในเขตโทษ',largestLead:'นำสูงสุด',fgPct:'ชู้ตลง',threePct:'สามแต้มลง',ftPct:'ลูกโทษลง',
 points:'แต้ม',breakPoints:'เบรกพอยต์',serves:'เสิร์ฟ',aces:'เสิร์ฟเอซ',serveErrors:'เสิร์ฟเสีย',receptions:'รับเสิร์ฟ',receptionErrors:'รับเสิร์ฟพลาด',positiveReception:'รับบอลดี',attacks:'บุก',kills:'ตบทำแต้ม',attackPct:'บุกสำเร็จ',attackErrors:'บุกเสีย',errors:'ผิดพลาด'
}
const eventTitle={goal:'ประตู',penalty:'จุดโทษเข้า',own:'เข้าประตูตัวเอง',yellow:'ใบเหลือง',red:'ใบแดง',sub:'เปลี่ยนตัว'}
const goals=['goal','own','penalty']
const events=m=>Array.isArray(m.events)?m.events:[]
function metadata(m){
 const rows=[['สนามแข่งขัน',m.stadium],['สถานที่',m.venueAddress],['ประเภทสนาม',m.neutral?'สนามกลาง':m.neutral===false?'สนามเหย้า · '+m.home:''],
 ['ความจุ',num(m.capacity)>0?fmt(m.capacity)+' ที่นั่ง':''],['ผู้ชม',num(m.attendance)!=null?fmt(m.attendance)+' คน':''],['ผู้ตัดสิน',m.ref],['ควอเตอร์แบ็กตัวจริง · ทีม A / B',m.startingQBs?.join(' / ')]].filter(([,v])=>v)
 const attribution=/^https:\/\/en\.wikipedia\.org\/wiki\//.test(m.source||'')?`<p class="ri-note"><a href="${h(m.source)}" rel="noreferrer">ผลและรายชื่อจาก Wikipedia</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a> · จัดรูปแบบใหม่ใน Rallybook</p>`:''
 if(!rows.length)return attribution
 return attribution+`<dl class="ri-meta">${rows.map(([k,v])=>`<div><dt>${k}</dt><dd>${h(v)}</dd></div>`).join('')}</dl>`+
 (m.groundEstimate?note('ใช้สนามเหย้าประจำฤดูกาล ยังไม่ยืนยันสนามของนัดนี้'):'')
}
function stats(m,values){
 const rows=Object.keys(names).filter(k=>pair(values?.[k]))
 if(!rows.length)return ''
 return `<div class="ri-sides"><b>${h(m.home)}</b><b>${h(m.away)}</b></div>`+rows.map(k=>{
  const [a,b]=values[k].map(Number),unit=(k==='possession'||k==='positiveReception'||k.endsWith('Pct'))?'%':''
  const w=a+b>0?Math.max(0,Math.min(100,a*100/(a+b))):0
  return `<div class="ri-stat"><b>${fmt(a)}${unit}</b><span>${names[k]}</span><b>${fmt(b)}${unit}</b>
  <svg aria-hidden="true" viewBox="0 0 100 4" preserveAspectRatio="none"><rect width="${w}" height="4"/><rect x="${w}" width="${a+b>0?100-w:0}" height="4"/></svg></div>`
 }).join('')
}
function split(m,s){
 if(s==='FB'){
  const text=[pair(m.et)?'หลังต่อเวลา '+score(m.et):'',pair(m.pen)?'ดวลจุดโทษ '+score(m.pen):''].filter(Boolean)
  return text.length?`<p class="ri-split">${text.join(' · ')}</p>`:''
 }
 const ps=m.periods
 if(!ps?.length||!ps.every(pair))return ''
 const tally=[0,0]
 const body=ps.map((p,i)=>{
  const label=window.rbPeriod(s,i)
  for(const j of [0,1])tally[j]+=!['VB','BV','TT'].includes(s)?+p[j]:Number(+p[j]>+p[1-j])
  const extra=s==='VB'&&num(m.setMinutes?.[i])>0?' · '+fmt(m.setMinutes[i])+' นาที':''
  return `<li><small>${label}${extra}</small><b>${score(tally)}</b></li>`
 }).join('')
 return block(s==='TT'?'จำนวนเกมที่ชนะสะสม':['VB','BV'].includes(s)?'จำนวนเซตที่ชนะสะสม':'คะแนนสะสมเมื่อจบแต่ละช่วง',`<ol class="ri-phases">${body}</ol>`)
}
function timeline(m){
 const list=events(m).filter(e=>Object.hasOwn(eventTitle,e.type)&&[0,1].includes(e.side))
 if(!list.length)return ''
 const tally=[0,0]
 const final=m.et||m.ft
 const reliable=pair(final)&&[0,1].every(i=>list.filter(e=>e.side===i&&goals.includes(e.type)).length===Number(final[i]))
 const rows=list.map(e=>{
  const scoring=goals.includes(e.type)
  if(scoring)tally[e.side]++
  const item=e.type==='sub'?'เข้า '+e.name+(e.other?' · ออก '+e.other:''):e.name
  const t=e.time??e.minute
  const extra=e.type==='goal'&&e.other?' · แอสซิสต์ '+e.other:''
  return `<li><time>${t!=null?h(t)+'′':''}</time><div><strong>${h(item)}</strong><small>${e.type==='own'?'ประตูของ ':''}${h(teams(m)[e.side]+extra)}</small></div>
   <span class="ri-ev ri-${e.type}">${eventTitle[e.type]}${scoring&&reliable?' · '+score(tally):''}</span></li>`
 }).join('')
 return block('เหตุการณ์ในเกม · '+list.length,`<ol class="ri-timeline">${rows}</ol>`)
}
const played=p=>!p.dnp&&!!(p.starter||p.appeared||p.subIn||p.in!=null||p.dnp===false||p.rotation?.some(Boolean)||num(p.minutes)>0||num(p.points)>0)
const role=p=>p.dnp?'ไม่ได้ลงเล่น':p.starter?'ตัวจริง':played(p)?'สำรองลงเล่น':p.starter===false?'มีชื่อสำรอง':'มีชื่อในทีม'
const position=p=>['SUB','ลงเล่น'].includes(p.pos)?'':p.pos||''
const statKeys={FB:['goals','assists','yellow','red'],BB:['points','rebounds','assists','minutes'],VB:['points','sets'],BS:['hits','homeRuns','RBIs'],AF:['passingYards','rushingYards','receivingYards'],IH:['goals','assists','shots'],BV:['setsWon','points'],TT:['gamesWon','points']}
const label={...names,minutes:'นาที',sets:'เซตที่ลงเล่น'}
function playerStats(m,p,i,s){
 const values={}
 if(s==='FB'&&Array.isArray(m.events)){
  const es=events(m).filter(e=>e.side===i)
  const scored=es.filter(e=>goals.includes(e.type))
  const target=m.et||m.ft
  const complete=pair(target)&&scored.length===Number(target[i])
  const goalsFor=scored.filter(e=>e.type!=='own'&&e.name===p.name).length
  const assisted=scored.filter(e=>e.type==='goal'&&e.other===p.name).length
  if(complete||goalsFor)values.goals=goalsFor
  if(complete||assisted)values.assists=assisted
  for(const k of ['yellow','red'])values[k]=es.filter(e=>e.type===k&&e.name===p.name).length
 }else if(played(p)){
  for(const k of statKeys[s]||[])if(num(p[k])!=null)values[k]=num(p[k])
  if(s==='VB'&&p.rotation?.length)values.sets=p.rotation.filter(Boolean).length
 }
 return values
}
function performance(p,values,s){
 const items=[]
 if(s==='FB'){
  if(p.in!=null||p.subIn)items.push('เข้า'+(p.in!=null?' '+p.in+'′':''))
  if(p.out!=null||p.subOut)items.push('ออก'+(p.out!=null?' '+p.out+'′':''))
 }
 for(const key of statKeys[s]||[]){
  const n=values[key]
  if(n!=null&&(s!=='FB'||n))items.push(fmt(n)+' '+label[key])
 }
 return items.join(' · ')
}
function athleteURL(s,name,team,code='',year=''){
 const extra=s==='FB'?{fcCode:code,fcYear:year}:{}
 return h('/sports-center.html?'+new URLSearchParams({hub:'athletes',sport:s,player:name,team:team||'',...extra}))
}
function lineup(m,i,s){
 const people=m.lineups?.[i],club=teams(m)[i]
 if(!people?.length)return ''
 const prefix='#players/'+[m.code,season(m),club].map(enc).join('/')+'?player='
 const players=p=>{
  const result=performance(p,playerStats(m,p,i,s),s)
  const text=[position(p),p.dnp?'ไม่ได้ลงเล่น':p.starter===false&&played(p)&&s!=='FB'?'ลงเล่น':'',result].filter(Boolean)
  const link=m.ft&&s!=='FB'?`<a href="${prefix+enc(p.name)}">${h(p.name)}</a>`:`<a href="${athleteURL(s,p.name,club,m.code,seasonLabel({code:m.code,year:season(m)}))}">${h(p.name)}</a>`
  return `<li><b>${h(p.number??'–')}</b><div>${link}${text.length?' <small>'+h(text.join(' · '))+'</small>':''}</div></li>`
 }
 const boxes=[[true,'ตัวจริง'],[false,'ตัวสำรอง'],[null,'มีชื่อในทีม']].map(([key,t])=>{
  const group=people.filter(p=>(p.starter??null)===key)
  return group.length?`<h5>${t} · ${group.length}</h5><ul>${group.map(players).join('')}</ul>`:''
 }).join('')
 return `<article><h4>${h(club)} ${h(m.formation?.[i])}</h4>${boxes}</article>`
}
function match(game,details){
 const m={...details,...game},s=gameSport(m)
 const title=m.live?'สถิติระหว่างแข่ง':s==='FB'?'สถิติในเวลา 90 นาที':s==='TT'?'สถิติรวมทุกเกม':['VB','BV'].includes(s)?'สถิติรวมทุกเซต':'สถิติรวมทุกช่วง'
 const players=[0,1].map(i=>lineup(m,i,s)).join('')
 const body=split(m,s)+metadata(m)+block(title,stats(m,m.stats),true)+
 block('สถิติรวมช่วงต่อเวลา',stats(m,m.extraStats))+
 block('ผู้เล่นตัวจริงและตัวสำรอง',players?`<div class="ri-lineups">${players}</div>`+
 (s==='VB'?note('ตัวจริงอิงจากโรเตชันแรกของเซตแรก'):''):'')+timeline(m)
 return body?`<section class="ri ri-match" aria-label="รายละเอียดการแข่งขัน">${body}</section>`:''
}

const text=x=>String(x).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()
const seasonLabel=p=>{
 const y=String(p.year),split=/^(E[0-3C]|SP[12]|I[12]|D[12]|F[12]|P1|N1|B1|T1|SC[01]|G1)$/.test(p.code)
 return split&&/^\d{4}$/.test(y)?'20'+y.slice(0,2)+'/'+y.slice(2):y
}
const place=r=>r.m.unverifiedSides?'ไม่ระบุฝั่ง':r.m.neutral?'สนามกลาง':r.side?'เยือน':'เหย้า'
const sum=xs=>xs.length?xs.reduce((a,b)=>a+b,0):null
function totals(rows,s){
 const out={listed:rows.length,apps:rows.filter(r=>played(r.p)).length,
 starts:rows.filter(r=>r.p.starter).length,bench:rows.filter(r=>r.p.starter===false).length}
 for(const k of statKeys[s]){
  const known=rows.filter(r=>played(r.p)&&r.values[k]!=null).map(r=>r.values[k])
  out[k]=sum(known)
  out[k+'Avg']=known.length?out[k]/known.length:null
  out[k+'Count']=known.length
 }
 return out
}
function compile(games,map,s){
 const people=new Map(),seen=new Set()
 const ordered=games.filter(g=>pair(g.ft)).sort((a,b)=>(b.utc||b.date||'').localeCompare(a.utc||a.date||''))
 let covered=0
 for(const g of ordered){
  if(g.id&&seen.has(g.id))continue
  seen.add(g.id)
  const detail=typeof map?.get==='function'?map.get(g.id):map?.[g.id]
  const m={...detail,...g,...g.observed}
  if(!m.lineups?.some(row=>row?.length))continue
  covered++
  for(const [side,club] of teams(m).entries()){
   for(const p of m.lineups[side]||[]){
    if(!p?.name)continue
    const key=JSON.stringify([m.code,season(m),club,p.name])
    if(!people.has(key))people.set(key,{name:p.name,club,code:m.code,year:season(m),number:p.number,pos:position(p),rows:[]})
    const person=people.get(key)
    if(!person.pos&&position(p))person.pos=position(p)
    if(person.number==null&&p.number!=null)person.number=p.number
    person.rows.push({m,p,side,values:playerStats(m,p,side,s)})
   }
  }
 }
 const all=[...people.values()].map((p,index)=>({...p,index,...totals(p.rows,s),search:text([p.name,p.club,p.number,p.pos].join(' '))}))
 return {all,covered,finished:ordered.length}
}
const pick=(id,title,opts,value='')=>`<label>${title}<select data-ri="${id}">${opts.map(([key,name])=>`<option value="${h(key)}"${String(key)===String(value)?' selected':''}>${h(name)}</option>`).join('')}</select></label>`
const save=()=>typeof window.saveRows==='function'?'<div class="ri-save"><button data-ri-file="csv">CSV</button><button data-ri-file="xlsx">Excel</button></div>':''
const linkPlayer=p=>'#players/'+[p.code,p.year,p.club].map(enc).join('/')+'?player='+enc(p.name)
const detailUrl=(m,s)=>'/sports-center.html?'+new URLSearchParams({sport:s,day:m.date,game:m.id})
// The match snapshot is the only source of pregame rank. The opponent
// is on the opposite side even at a neutral site or in a reversed game log.
const rankTime=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
function opponentRank(r){
 const side=1-r.side,n=num(r.m.rank?.[side]),proof=r.m.rankSource?.[side]
 const missing={n:null,kind:'ไม่มีข้อมูล',proof:null}
 if(!Number.isInteger(n)||n<1)return missing
 if(!proof)return {n,kind:'คำนวณจากผลที่มี',proof:null}
 if(proof.checkedAt){
  const at=Date.parse(proof.checkedAt),kick=Date.parse(r.m.utc)
  if(!Number.isFinite(at)||Number.isFinite(kick)&&at>=kick)return missing
 }
 return {n,kind:'บันทึกก่อนแข่ง',proof}
}
function rankTag(r){
 const {n,kind,proof}=opponentRank(r)
 const source=[proof?.provider,proof?.scope,proof?.checkedAt?rankTime.format(new Date(proof.checkedAt))+' น. ไทย':''].filter(Boolean).join(' · ')
 return '<small class="ri-opponent">อันดับคู่แข่งก่อนแข่ง <span class="'+(proof?'ri-observed':'ri-estimate')+'">'+(n?'#'+n+' · ':'')+kind+'</span>'+(source?' · '+h(source):'')+'</small>'
}
function rankFields(r){
 const {n,kind,proof}=opponentRank(r)
 return [n,kind,proof?.provider||'',proof?.scope||'',proof?.checkedAt||'']
}
const xAt=(i,count)=>600*(i+.5)/count
function performanceChart(points,key){
 const nums=points.map(p=>p.value).filter(Number.isFinite)
 const total=points.length
 if(!nums.length)return note('ยังไม่มีข้อมูล'+label[key]+'จากนัดที่ลงเล่นในช่วงนี้')
 const avg=sum(nums)/nums.length,max=Math.max(...nums,1)
 const y=n=>84-77*n/max
 const width=Math.min(39,415/total)
 const bars=points.map(({value,desc},i)=>{
  const x=xAt(i,total)
  const shape=value==null?'<path class="ri-gap" d="M'+(x-3)+' 77l6 6m-6 0l6 -6"/>':
   value===0?'<rect class="ri-zero" x="'+(x-width/2)+'" y="81" width="'+width+'" height="3" rx="1"/>':
   '<rect x="'+(x-width/2)+'" y="'+y(value)+'" width="'+width+'" height="'+(84-y(value))+'" rx="2"/>'
  return '<g><title>'+h(desc)+'</title>'+shape+'</g>'
 }).join('')
 const caption=label[key]+'รายนัด · เฉลี่ย '+fmt(avg)+' · สูงสุด '+fmt(Math.max(...nums))
 const selected=points[total-1]
 return '<figure class="ri-trend"><figcaption><strong>'+caption+'</strong> <small>มีสถิติ '+nums.length+' จาก '+total+' นัดที่มีชื่อ</small></figcaption>'+
  '<svg role="img" aria-label="'+h(caption)+' เรียงจากนัดเก่าไปใหม่" viewBox="0 0 600 90" preserveAspectRatio="none">'+
  '<path class="ri-base" d="M0 84H600 M0 45H600 M0 7H600"/>'+bars+
  '<path class="ri-avg" d="M0 '+y(avg)+'H600"/><line class="ri-cursor" x1="'+xAt(total-1,total)+'" x2="'+xAt(total-1,total)+'" y1="0" y2="89"/></svg>'+
  (total>1?'<input data-ri="scrub" aria-label="เลื่อนดู'+label[key]+'รายนัด จากเก่าไปใหม่" aria-valuetext="'+h(selected.desc)+'" type="range" min="0" max="'+(total-1)+'" step="1" value="'+(total-1)+'">':'')+
  '<div class="ri-axis"><small>'+h(date(points[0].day))+'</small><small>เส้นประ = ค่าเฉลี่ย'+(total>nums.length?' · × ไม่มีสถิติหรือไม่ได้ลง':'')+'</small>'+(total>1?'<small>'+h(date(selected.day))+'</small>':'')+'</div>'+
  '<output data-ri="reading">'+h(selected.desc)+'</output></figure>'
}
function page(container,games,detailsMap,focusTeam,local=null){
 const s=gameSport(games[0]||{}),{all,covered,finished}=compile(games,detailsMap,s)
 const top=statKeys[s][0]
 const cols={apps:'ลงเล่น',starts:'ตัวจริง',bench:'สำรอง',...Object.fromEntries(statKeys[s].map(k=>[k,label[k]])),[top+'Avg']:label[top]+' / นัด'}
 const columns=Object.keys(cols)
 const original=location.hash.split('?')[0]
 const requested=local?local.name:new URLSearchParams(location.hash.split('?').slice(1).join('?')).get('player')
 const teamsList=[...new Set(all.map(p=>p.club))].sort((a,b)=>a.localeCompare(b,'th'))
 const base=focusTeam||''
 const box=document.createElement('div')
 box.className='ri ri-page'
 container.replaceChildren(box)
 let q='',sort=top,club=base,limit=30,roster=[],exportRows=[],profile=null,trend=[]
 const get=key=>box.querySelector(`[data-ri="${key}"]`)
 const msg=s==='FB'?'นับประตูและแอสซิสต์ตามเหตุการณ์ที่บันทึก รวมต่อเวลา ไม่รวมการดวลจุดโทษ':'ค่าเฉลี่ยคิดเฉพาะนัดที่ลงเล่นและมีสถิติ'
 const title=()=>`<div class="ri-head"><span aria-live="polite">${fmt(roster.length)} รายชื่อ</span>${roster.length?save():''}</div>`
 function table(){
  const target=get('directory')
  roster=all.filter(p=>(!club||p.club===club)&&p.search.includes(text(q)))
  roster.sort((a,b)=>(sort==='name'?0:(b[sort]??-1)-(a[sort]??-1)||b.apps-a.apps)||a.name.localeCompare(b.name,'th'))
  exportRows=[['รายการ','ฤดูกาล','ทีม','เบอร์','ชื่อ','ตำแหน่ง','มีชื่อ',...Object.values(cols)],...roster.map(p=>[p.code,seasonLabel(p),p.club,p.number,p.name,p.pos,p.listed,...columns.map(k=>p[k])])]
  target.innerHTML=title()+(roster.length?`<div class="ri-wrap" tabindex="0" role="region" aria-label="สถิติผู้เล่น">
   <table><thead><tr><th scope="col">ผู้เล่น / ทีม</th><th scope="col">ตำแหน่ง</th>${Object.entries(cols).map(([k,t])=>`<th scope="col"${sort===k?' aria-sort="descending"':''}>${t}</th>`).join('')}</tr></thead>
   <tbody>${roster.slice(0,limit).map(p=>`<tr><td><a ${s==='FB'?'class="fc-open"':'data-person="'+p.index+'"'} href="${s==='FB'?athleteURL(s,p.name,p.club,p.code,seasonLabel(p)):linkPlayer(p)}"><b>${h(p.number??'–')}</b><span>${h(p.name)}<small>${h(p.club)}</small></span></a></td>
    <td>${h(p.pos||'—')}${s==='FB'?'<small><a data-person="'+p.index+'" href="'+linkPlayer(p)+'">สถิติในรายการ</a></small>':''}</td>${columns.map(k=>`<td${k===sort?' class="ri-sort"':''}>${fmt(p[k])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
   ${roster.length>limit?`<button class="ri-more" data-ri="more">แสดงเพิ่ม · เหลือ ${fmt(roster.length-limit)} คน</button>`:''}
   ${note('เลือกชื่อเพื่อดูประวัติรายนัด · สำรองรวมผู้มีชื่อที่ไม่ได้ลงเล่น · '+msg)}`:note('ไม่พบผู้เล่นที่ตรงกับเงื่อนไข'))
 }
 function directory(){
  profile=null
  box.innerHTML=`<section class="ri-box"><div class="ri-tools">
    <label>ค้นหาผู้เล่น<input type="search" data-ri="search" placeholder="ชื่อ ทีม เบอร์ หรือตำแหน่ง" value="${h(q)}"></label>
    ${!base?pick('club','ทีม',[['','ทุกทีม'],...teamsList.map(t=>[t,t])],club):''}
    ${pick('sort','เรียงตาม',[...Object.entries(cols),['name','ชื่อผู้เล่น']],sort)}
   </div>${note('มีรายชื่อผู้เล่น '+fmt(covered)+' จาก '+fmt(finished)+' นัดที่จบแล้วในฤดูกาลนี้')}</section><div data-ri="directory"></div>`
  table()
 }
 function inspectPoint(i){
  if(!trend[i]||!get('reading'))return
  const x=xAt(i,trend.length),cursor=box.querySelector('.ri-cursor')
  cursor.setAttribute('x1',x)
  cursor.setAttribute('x2',x)
  get('reading').textContent=trend[i].desc
  if(get('scrub')){
   get('scrub').value=i
   get('scrub').setAttribute('aria-valuetext',trend[i].desc)
  }
 }
 function profileData(){
  const p=profile,venue=get('place').value,n=+get('count').value
  const chosen=p.rows.filter(r=>!venue||place(r)===venue).slice(0,n||undefined)
  const agg=totals(chosen,s)
  const tiles=[['มีชื่อ',chosen.length],['ตัวจริง',agg.starts],['สำรอง',agg.bench],['ลงเล่น',agg.apps],...[...statKeys[s],top+'Avg'].map(k=>[cols[k],agg[k]])]
  const opp=r=>teams(r.m)[1-r.side]
  const metric=get('metric').value
  trend=chosen.slice().reverse().map(r=>{
   const metricValue=num(r.values[metric])
   const value=played(r.p)&&Number.isFinite(metricValue)&&metricValue>=0?metricValue:null
   const detail=value==null?(played(r.p)?'ไม่มีสถิติ':role(r.p)):fmt(value)
   return {value,day:r.m.date,desc:[date(r.m.date),place(r)+' · '+opp(r),label[metric]+' '+detail].join(' · ')}
  })
  const result=r=>r.side?[...r.m.ft].reverse():r.m.ft
  exportRows=[['รายการ','ฤดูกาล','ทีม','ผู้เล่น','เบอร์','วันที่ไทย','คู่แข่ง','อันดับคู่แข่งก่อนแข่ง','ที่มาอันดับ','ผู้ให้ข้อมูลอันดับ','ขอบเขตอันดับ','เวลาบันทึกอันดับ ISO','สนาม','ผลทีมผู้เล่น','ผลคู่แข่ง','สถานะ','เข้า (นาที)','ออก (นาที)',...statKeys[s].map(k=>cols[k])],
   ...chosen.map(r=>[p.code,seasonLabel(p),p.club,p.name,r.p.number,r.m.date,opp(r),...rankFields(r),place(r),...result(r),role(r.p),r.p.in,r.p.out,...statKeys[s].map(k=>played(r.p)?r.values[k]:null)])]
  get('log').innerHTML=chosen.length?`<dl class="ri-tiles">${tiles.map(([t,v])=>`<div><dt>${t}</dt><dd>${fmt(v)}</dd></div>`).join('')}</dl>
   ${performanceChart(trend,metric)}
   ${note('มีข้อมูล'+label[metric]+' '+agg[metric+'Count']+' จาก '+agg.apps+' นัดที่ลงเล่น · '+msg)}
   <div class="ri-head"><span>สกอร์ทีมผู้เล่นขึ้นก่อน${s==='FB'?' · 90 นาที':''}</span>${save()}</div>
   <div class="ri-log">${chosen.map(r=>{
    const line=[role(r.p),played(r.p)?performance(r.p,r.values,s):''].filter(Boolean).join(' · ')
    const [a,b]=result(r)
    return `<a href="${h(detailUrl(r.m,s))}"><span>${h(date(r.m.date))}<small>${place(r)}</small></span>
     <span><strong>${h(opp(r))}</strong>${rankTag(r)}<small>${h(line)}</small></span>
     <b class="ri-${a>b?'win':a<b?'loss':'draw'}">${score([a,b])}</b></a>`
   }).join('')}</div>`:note('ไม่พบนัดที่มีรายชื่อตามตัวกรองนี้')
 }
 function open(p){
  profile=p
  box.innerHTML=`<button data-ri="back">‹ กลับไปรายชื่อผู้เล่น</button><section class="ri-box">
   <div class="ri-person"><b>${h(p.number??'–')}</b><div><h3 tabindex="-1"><a href="${athleteURL(s,p.name,p.club,p.code,seasonLabel(p))}">${h(p.name)} · โปรไฟล์และสถิติรายปี →</a></h3><small>${h([p.club,p.pos,seasonLabel(p)].filter(Boolean).join(' · '))}</small></div></div>
   <div class="ri-tools">${pick('place','สนาม',[['','ทุกสนาม'],['เหย้า','เหย้า'],['เยือน','เยือน'],['สนามกลาง','สนามกลาง']])}
   ${pick('count','นัดที่มีชื่อ',[5,10,15,20,25,0].map(n=>[n,n?n+' นัดล่าสุด':'ทุกนัด']),10)}
   ${pick('metric','กราฟผลงาน',statKeys[s].map(k=>[k,label[k]]),top)}</div>
   <div data-ri="log" aria-live="polite"></div></section>`
  profileData()
 }
 box.addEventListener('input',e=>{if(e.target.dataset.ri==='scrub')return inspectPoint(+e.target.value)
  if(e.target.dataset.ri==='search'){q=e.target.value;limit=30;table()}})
 box.addEventListener('change',e=>{
  const key=e.target.dataset.ri
  if(key==='scrub')return inspectPoint(+e.target.value)
  if(profile){profileData();return}
  if(key==='club')club=e.target.value
  if(key==='sort')sort=e.target.value
  limit=30;table()
 })
 box.addEventListener('click',e=>{
  const chart=e.target.closest('.ri-trend svg')
  if(chart&&trend.length){
   const rect=chart.getBoundingClientRect()
   if(rect.width)inspectPoint(Math.max(0,Math.min(trend.length-1,Math.floor((e.clientX-rect.left)*trend.length/rect.width))))
   return
  }
  const b=e.target.closest('button,[data-person]')
  if(!b)return
  if(b.dataset.riFile)return window.saveRows(['Rallybook',s,games[0]?.code,season(games[0]||{}),profile?.name||'players'].join('-'),exportRows,b.dataset.riFile)
  if(b.dataset.ri==='more'){
   const old=limit;limit+=30;table()
   box.querySelectorAll('[data-person]')[old]?.focus()
  }
  if(b.dataset.ri==='back'){
   const before=profile
   if(!local)history.replaceState(null,'',original||'#players')
   directory()
   const row=box.querySelector(`[data-person="${before.index}"]`)
   ;(row||get('search')).focus()
  }
  if(b.dataset.person!=null&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){
   e.preventDefault()
   const p=all[+b.dataset.person]
   if(!local)history.replaceState(null,'',linkPlayer(p))
   open(p)
   box.querySelector('h3').focus()
  }
 })
 if(!all.length){
  box.innerHTML=`<div class="ri-box">${note('ยังไม่มีรายชื่อผู้เล่นจากนัดที่จบแล้วในฤดูกาลนี้')}</div>`
  return
 }
 const person=requested&&all.find(p=>p.name===requested&&(!club||p.club===club))
 if(person)open(person)
 else directory()
}
function sections(m,s){
 const people=[0,1].map(i=>lineup(m,i,s)).join('')
 const data=stats(m,m.stats)
 const extra=stats(m,m.extraStats)
 return {
  venue:metadata(m),
  stats:data+(extra?block('สถิติรวมช่วงต่อเวลา',extra):''),
  timeline:timeline(m)+split(m,s),
  people:people?'<div class="ri-lineups">'+people+'</div>'+(s==='VB'?note('ตัวจริงอิงจากโรเตชันแรกของเซตแรก'):''):''
 }
}
window.insights={match,page,sections,compile}
})()
