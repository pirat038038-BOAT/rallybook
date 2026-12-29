;(()=>{
'use strict'
const root=$('#explore'), menu=$('#views'), links={day:'ผลรายวัน',catalog:'ประเทศและลีก',competition:'ภาพรวมลีก',league:'ตารางคะแนน',team:'รายทีม',h2h:'H2H',overview:'ภาพรวม',players:'ผู้เล่น',odds:'อัตราต่อรอง',saved:'ราคาที่บันทึก',quality:'ตรวจสอบข้อมูล',research:'วิเคราะห์ย้อนหลัง',archive:'คลังประวัติทั่วโลก',database:'ฐานข้อมูล'}
const kinds={League:'ลีก',Cup:'ถ้วย',Tournament:'ทัวร์นาเมนต์',Friendly:'กระชับมิตร'}, genders={Men:'ชาย',Women:'หญิง',Unknown:'ไม่ระบุ',Mixed:'ผสม'}
const regions={Unknown:'ไม่ระบุ',Europe:'ยุโรป',Asia:'เอเชีย','North America':'อเมริกาเหนือ','South America':'อเมริกาใต้',Oceania:'โอเชียเนีย',Africa:'แอฟริกา',World:'โลก',Americas:'อเมริกา',ASEAN:'อาเซียน','Europe / Asia':'ยุโรป / เอเชีย'}
Object.assign(country,{Unknown:'ไม่ระบุประเทศ','USA / Canada':'สหรัฐฯ / แคนาดา',Canada:'แคนาดา',Mexico:'เม็กซิโก',Netherlands:'เนเธอร์แลนด์',China:'จีน',Portugal:'โปรตุเกส',Korea:'เกาหลี',Argentina:'อาร์เจนตินา',Belgium:'เบลเยียม',Turkey:'ตุรกี',Scotland:'สกอตแลนด์',Indonesia:'อินโดนีเซีย',Vietnam:'เวียดนาม','South Korea':'เกาหลีใต้',World:'นานาชาติ',Malaysia:'มาเลเซีย'})
const venueNames={all:'รวมทุกสนาม',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุเหย้าเยือน'}
const uniq=a=>[...new Set(a.filter(Boolean))]
const encode=x=>encodeURIComponent(x), decode=x=>{try{return decodeURIComponent(x)}catch{return ''}}
const url=(...args)=>'#'+args.map(encode).join('/')
const loc=l=>country[l.country]||l.country, info=l=>[loc(l),l.federation,kinds[l.kind],genders[l.gender],l.kind==='League'&&l.level&&l.level!=='-'?'ระดับ '+l.level:''].filter(Boolean).join(' · ')
const years=l=>Object.keys(l.seasons).sort((a,b)=>l.seasons[b].first.localeCompare(l.seasons[a].first))
const dayLabel=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
const opt=(pairs,v)=>pairs.map(([k,t])=>`<option value="${esc(k)}" ${String(k)===String(v)?'selected':''}>${esc(t)}</option>`).join('')
const pick=(id,title,pairs,v)=>`<label>${title}<select id="${id}">${opt(pairs,v)}</select></label>`
function competitionPick(){
 const groups=new Map()
 for(const [k,l] of Object.entries(book.leagues)){
  const title=loc(l)+(loc(l)!==l.country?' · '+l.country:'')
  if(!groups.has(title))groups.set(title,[])
  groups.get(title).push([k,[l.name,l.federation,genders[l.gender]||'ไม่ระบุ'].filter(Boolean).join(' · ')])
 }
 const sorted=([,a],[,b])=>a.localeCompare(b,'th',{numeric:true})
 const list=[...groups].sort(([a],[b])=>a.localeCompare(b,'th')).map(([name,items])=>
  `<optgroup label="${esc(name)}">${opt(items.sort(sorted),code)}</optgroup>`).join('')
 return `<label>รายการแข่งขัน<select id="comp">${list}</select></label>`
}
const search=hint=>`<input type="search" id="find" placeholder="${hint}" aria-label="${hint}">`
const lookup=s=>String(s).trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
const pretty=n=>n.toLocaleString('en')
const empty=t=>`<div class="empty">${t}</div>`
const allKeys={FB:'E0',BB:'NBA',VB:'VBM'}
const dataCache=new Map()
async function get(path){
 if(!dataCache.has(path)||Date.now()-dataCache.get(path).ts>120000){
  const p=rbArchive.query(path,sport).catch(e=>{dataCache.delete(path);throw e})
  dataCache.set(path,{p,ts:Date.now()})
  if(dataCache.size>24)dataCache.delete(dataCache.keys().next().value)
 }
 return dataCache.get(path).p
}
const formState=new Map()
let turn=0,saved=[],route,book,code='',year='',a='',b='',round='table',where='all',limit='10',group='',page=0
function hero(title,description,stats){
 $('h1').textContent=title
 $('#sub').textContent=description
 document.title=title+' | Rallybook'
 $('#summary').innerHTML=stats.map(([n,label])=>`<div><strong>${pretty(n)}</strong><small>${label}</small></div>`).join('')
}
function nav(){
 center.nav(route,code,year,a,b,round)
 rbWorkspace.paths(links[route])
 const quality=$('#sectionPaths [href^="#quality"]')
 if(quality&&code)quality.href=url('quality',code,year)
 menu.innerHTML=Object.entries(links).filter(([k])=>!['overview','quality','saved','archive','database'].includes(k)&&(k!=='competition'||!!code)).map(([k,t])=>`<a href="${k==='day'?'#':['catalog','database'].includes(k)?url(k):url(k,...(code?[code,year,...(!['team','h2h','players','research'].includes(k)||!a?[]:[a,...(k==='h2h'&&b?[b]:[])])]:[]))}" ${route===k?'aria-current="page"':''}>${k==='league'&&code&&book?.leagues[code]?.kind!=='League'&&!book?.leagues[code]?.primary?'ผล / รอบแข่ง':t}</a>`).join('')
 const active=menu.querySelector('[aria-current]')
 if(active)menu.scrollLeft=Math.max(0,active.offsetLeft-menu.offsetLeft-(menu.clientWidth-active.offsetWidth)/2)
}
const downloads=()=>'<div class="exports"><button data-out="csv">CSV</button><button data-out="xlsx">Excel</button></div>'
const more=(n,size=30)=>n>(page+1)*size?`<button id="more">แสดงเพิ่ม · เหลือ ${pretty(n-(page+1)*size)} รายการ</button>`:''

const form=xs=>`<span class="form">${xs.map(x=>`<i class="${x}" title="${({W:'ชนะ',L:'แพ้',D:'เสมอ'})[x]}">${x}</i>`).join('')}</span>`
const teamLink=(t,y=year)=>`<a class="tname" href="${url('team',code,y,t)}">${center.badge(t,code)}<span>${esc(t)}</span></a>`
const tallyLabel={FB:'ประตู',BB:'แต้ม',VB:'เซต',BV:'เซต',BS:'รัน',IH:'ประตู',AF:'แต้ม',TT:'เกม'}[sport]
const counts=['5','10','15','20','25','0']
const countLabel=n=>n==='0'?'ทุกนัด':n+' นัดล่าสุด'
const countPick=(id,title,value)=>pick(id,title,counts.map(n=>[n,n==='0'?'ทั้งหมด':n+' นัด']),value)
const grounds=[['all','รวมทุกสนาม'],['home','เหย้าเท่านั้น'],['away','เยือนเท่านั้น']]
const venuePick=()=>pick('venue','สนาม',route==='team'?Object.entries(venueNames):grounds,where)
function ladder(sorted,l,q){
 const fields=[['rank','#'],['t','ทีม'],['p','แข่ง'],['w','ชนะ'],...(['FB','IH','BS','AF'].includes(sport)?[['d','เสมอ']]:[]),['l','แพ้'],['gf',tallyLabel+'ได้'],['ga',tallyLabel+'เสีย'],['gd','ต่าง'],!['FB','VB'].includes(sport)?['pct',sport==='BB'?'ชนะ %':'ผลงาน %']:['pts','คะแนน'],['last',countLabel(limit)]]
 const table=sorted.filter(x=>lookup(x.t).includes(q))
 const value=(x,k)=>k==='last'?x.last.join(' '):k==='pct'?(x.pct*100).toFixed(1):x[k]
 saved=[['รายการ','ฤดูกาล','กลุ่ม','สนาม',...fields.map(p=>p[1])],...table.map(x=>[l.name,l.seasons[year].label,group,venueNames[where],...fields.map(([k])=>value(x,k))])]
 return `<div class="meta"><span>${table.length} ทีม · แตะฟอร์มเพื่อดูประวัติท้ายตาราง</span>${downloads()}</div>
 <div class="card scroller"><table class="ladder"><thead><tr>${fields.map(([,t])=>`<th>${t}</th>`).join('')}</tr></thead>
 <tbody>${table.map(x=>`<tr>${fields.map(([k])=>`<td class="f-${k}">${k==='last'?`<button class="form-link" data-form-team="${esc(x.t)}" aria-label="ดูประวัติ ${esc(x.t)}">${x.last.length?form(x.last):'–'}</button>`:k==='t'?teamLink(x.t):value(x,k)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
 ${!table.length?empty('ไม่พบทีม'):''}
 <p class="hint">คำนวณจากนัดที่จบแล้วในชุดข้อมูลนี้ ไม่รวมรอบน็อกเอาต์ เกณฑ์ตัดสินคะแนนเท่ากันและการหักคะแนนอาจต่างจากตารางทางการ · ฟอร์มเรียงจากเก่าไปใหม่ · จำนวนที่เลือกมีผลเฉพาะคอลัมน์ฟอร์ม</p>`
}
const side=(m,t=a)=>m.home===t?0:1
function result(m,t=a){
 const i=side(m,t)
 return m.ft[i]===m.ft[1-i]?'D':m.ft[i]>m.ft[1-i]?'W':'L'
}
const venue=(m,t=a)=>m.unverifiedSides?'unknown':m.neutral?'neutral':side(m,t)?'away':'home'
const rank=(m,i)=>{
 const proof=m.rankSource?.[i]
 if(!proof)return Number(m.rank?.[i])||'–'
 return '<span class="rb-witness" title="'+esc([proof.provider,proof.scope,dayLabel(proof.checkedAt),time(proof.checkedAt)].filter(Boolean).join(' · '))+'">'+Number(m.rank[i])+' ✓</span>'
}
const rateLabel=(n,total)=>total?n+' ('+(100*n/total).toFixed(1).replace(/\.0$/,'')+'%)':'—'
function historyStats(ms){
 if(!ms.length)return ''
 const forms=ms.map(m=>result(m)),w=forms.filter(x=>x==='W').length,d=forms.filter(x=>x==='D').length
 const total=i=>ms.reduce((n,m)=>n+m.ft[(side(m)+i)%2],0)
 return `<div class="metrics">${[[rateLabel(w,ms.length),'ชนะ'],[rateLabel(d,ms.length),'เสมอ'],[rateLabel(ms.length-w-d,ms.length),'แพ้'],[ms.length,'นัดที่จบแล้ว'],[total(0)+' / '+total(1),tallyLabel+'ได้ / เสีย']].map(([v,t])=>`<div><small>${t}</small><strong>${v}</strong></div>`).join('')}</div><div id="teamTrends"></div>`
}

function matchCards(ms,team){
 return `<div class="card matchlist">${ms.map((m,i)=>{
 const y=m.season||year
 return `<article class="game">
 <div class="stamp">${dayLabel(m.date)}<small>${time(m.utc)} · ${m.live?esc(m.clock)||'สด':labels[classify(m)]}</small></div>
 <div class="host"><small>${m.rank?.[0]?'#'+rank(m,0):''}</small> ${teamLink(m.home,y)}</div>
 <button data-match="${i}" aria-label="ดูรายละเอียด ${esc(m.home)} พบ ${esc(m.away)}">${digits(m.ft||m.live)}<small>${m.ht?'HT '+digits(m.ht):'รายละเอียด'}</small></button>
 <div class="visitor">${teamLink(m.away,y)} <small>${m.rank?.[1]?'#'+rank(m,1):''}</small></div>
 <div class="tag">${team?(m.ft?form([result(m,team)]):'')+' '+venueNames[venue(m,team)]:m.neutral?'สนามกลาง':''}<a href="${url('h2h',code,y,m.home,m.away)}">H2H</a></div>
 ${m.stage||m.group?`<div class="stage">${esc([m.stage,m.group&&'กลุ่ม '+m.group].filter(Boolean).join(' · '))}</div>`:''}
 <div class="price-slot" data-summary="${i}"></div></article>`
 }).join('')}</div>`
}
function bindCards(scope,ms,l,team){
 for(const button of scope.querySelectorAll('button[data-match]')){
  button.onclick=()=>showGame(ms[Number(button.dataset.match)],l)
 }
 center.history(scope,ms,team)
}

function matches(ms,l,focus,review){
 saved=[['รายการ','ฤดูกาล','วันที่','เวลาไทย','รอบ','กลุ่ม','สนามกลางที่ยืนยัน','ทีมแรก','อันดับก่อนแข่ง','ทีมที่สอง','อันดับก่อนแข่ง','สถานะ','ผลทีมแรก','ผลทีมที่สอง','ครึ่งแรก','สกอร์รายช่วง','ฝั่งที่เลือก','สนาม','ผลทีมที่เลือก'],
 ...ms.map(m=>[l.name,l.seasons[m.season]?.label,m.date,time(m.utc),m.stage,m.group,m.neutral?'ใช่':'',m.home,m.rank?.[0],m.away,m.rank?.[1],labels[classify(m)],m.ft?.[0],m.ft?.[1],m.ht?.join('-'),m.periods?.map(p=>p.join('-')).join(' / '),focus?a:'',focus?venueNames[venue(m)]:'',focus&&m.ft?result(m):''])]
 const detailsCount=ms.filter(m=>m.rank?.every(Boolean)).length
 return `${focus&&review?historyStats(ms):''}
 <div class="meta"><span>${ms.length} นัด${review?' · มีอันดับทั้งสองทีม '+detailsCount+' นัด':''}</span>${downloads()}</div>
 ${!ms.length?empty('ไม่พบนัดที่ตรงกับเงื่อนไข ลองเปลี่ยนฤดูกาลหรือสนาม'):`${matchCards(ms.slice(0,(page+1)*30),focus?a:'')}${more(ms.length)}`}
 <p class="hint">เวลาไทย · แตะสกอร์เพื่อดูรายละเอียด · # คืออันดับก่อนแข่ง · เครื่องหมาย ✓ ระบุอันดับที่มีการบันทึกก่อนเริ่มแข่ง ส่วนอันดับอื่นคำนวณจากผลที่มีหรือวันที่จัดทำข้อมูลสำหรับนัดล่วงหน้า อาจต่างจากอันดับทางการ ช่องว่างหมายถึงไม่มีข้อมูล</p>`
}
// The same selector drives the team page and the A/B panel. Keep season IDs
// separate from calendar years, even for a season that spans New Year.
function historyPeriods(select,games,l,team,value){
 const played=window.rbCompare.teamGames(games,team,'all')
 const ids=new Set(played.map(m=>String(m.season)))
 const seasons=years(l).filter(id=>ids.has(id)).map(id=>['season:'+id,'ฤดูกาล '+(l.seasons[id].label||id)])
 const calendar=uniq(played.map(m=>m.date?.slice(0,4))).sort().reverse().map(y=>[y,'ปี '+y])
 select.innerHTML=opt([['all','ทุกปี']],value)+
  `<optgroup label="ฤดูกาลแข่งขัน">${opt(seasons,value)}</optgroup>`+
  `<optgroup label="ปีปฏิทิน (ค.ศ.)">${opt(calendar,value)}</optgroup>`
 return select.value
}

// A separate list keeps the direct encounters, their exports and their odds intact.
function mountHistory(box,games,l,choices,state,sync){
 const fixed=route==='h2h'
 const pair=fixed?[a,b]:[state.teamA,state.teamB]
 if(!pair[0])return
 const panel=document.createElement('section')
 panel.id='teamHistory'
 panel.setAttribute('aria-labelledby','historyTitle')
 const options=choices.map(t=>[t,t])
 panel.innerHTML=`<div class="card config">
  <h2 id="historyTitle">ประวัติการแข่งขันรายทีม</h2>
  <p>ทุกคู่แข่งใน ${esc(l.name)} · เลือกฤดูกาลหรือปีปฏิทิน · เรียงจากใหม่ไปเก่า</p>
  <div class="selectors">
   ${fixed?'':pick('historyA','ทีม A',options,pair[0])+(pair[1]?pick('historyB','ทีม B',options,pair[1]):'')}
   ${pick('historyYear','ฤดูกาล / ปีปฏิทิน',[],state.year)}
   ${countPick('historyCount','ดูย้อนหลัง',state.count)}
   ${pick('historyVenue','สนามของทีมที่เลือก',grounds,state.venue||where)}
  </div>
  <div class="tabs" role="group" aria-label="เลือกทีมเพื่อดูประวัติ">
   ${pair.map((t,i)=>t?`<button type="button" data-side="${i}"></button>`:'').join('')}
  </div>
 </div><div class="history-list" aria-live="polite"></div>`
 box.append(panel)
 const list=panel.querySelector('.history-list')
 const count=panel.querySelector('#historyCount'),ground=panel.querySelector('#historyVenue')
 const periodPick=panel.querySelector('#historyYear')
 const switches=panel.querySelectorAll('[data-side]')
 const picks=panel.querySelectorAll('#historyA,#historyB')
 function render(){
  const index=state.side==='B'&&pair[1]?1:0,team=pair[index]
  switches.forEach((button,i)=>{
   button.classList.toggle('active',i===index)
   button.setAttribute('aria-pressed',String(i===index))
   button.textContent='ทีม '+(i?'B':'A')+' · '+pair[i]
  })
  picks.forEach((select,i)=>select.value=pair[i])
  const choice=historyPeriods(periodPick,games,l,team,state.year)
  if(choice!==state.year){state.year=choice;sync()}
  const results=window.rbCompare.teamGames(games,team,ground.value,state.year)
  const selected=+count.value?results.slice(0,+count.value):results
  const wins=selected.filter(m=>result(m,team)==='W').length
  const draws=selected.filter(m=>result(m,team)==='D').length
  list.innerHTML=`<p class="scope"><b>${esc(team)}</b> · ${esc(periodPick.selectedOptions[0].textContent)} · ${venueNames[ground.value]} · ${selected.length} นัด · ชนะ ${rateLabel(wins,selected.length)} · เสมอ ${rateLabel(draws,selected.length)} · แพ้ ${rateLabel(selected.length-wins-draws,selected.length)}</p>`
  if(!selected.length){
   list.insertAdjacentHTML('beforeend',empty('ไม่พบผลการแข่งขันในสนามและช่วงที่เลือก'))
   return
  }
  // Keep long multi-season histories responsive without truncating the sample.
  let shown=0
  function append(){
   const batch=selected.slice(shown,shown+100)
   list.insertAdjacentHTML('beforeend',matchCards(batch,team))
   bindCards(list.lastElementChild,batch,l,team)
   shown+=batch.length
   if(shown<selected.length){
    list.insertAdjacentHTML('beforeend',`<button type="button" class="history-more">แสดงเพิ่ม · เหลือ ${selected.length-shown} นัด</button>`)
    list.lastElementChild.onclick=e=>{e.currentTarget.remove();append()}
   }
  }
  append()
 }
 function selectTeam(i,t){
  if(t===pair[1-i])pair[1-i]=pair[i]
  pair[i]=t
  if(!fixed)[state.teamA,state.teamB]=pair
  state.side=i?'B':'A'
  sync()
  render()
 }
 switches.forEach((button,i)=>button.onclick=()=>selectTeam(i,pair[i]))
 picks.forEach((select,i)=>select.onchange=()=>selectTeam(i,select.value))
 periodPick.onchange=()=>{state.year=periodPick.value;sync();render()}
 count.onchange=()=>{state.count=count.value;sync();render()}
 ground.onchange=()=>{state.venue=ground.value;sync();render()}
 for(const button of box.querySelectorAll('[data-form-team]')){
  button.onclick=()=>{
   const team=button.dataset.formTeam
   ground.value=state.venue=where
   selectTeam(team===pair[1]?1:0,team)
   panel.scrollIntoView({block:'start'})
   panel.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  }
 }
 render()
}

function configure(l,ys,teams,hasTable,groups){
 const focus=route!=='league',vs=route==='h2h'
 const playerOpts=teams.map(t=>[t,t])
 const sourced=window.rbSourceTables?.provider(code,l.seasons[year])
 const tabs=focus?[['past','ผลย้อนหลัง'],['next','โปรแกรมแข่ง']]:[...(hasTable?[['table',groups.length?'ตารางกลุ่ม':sourced?'ตารางคำนวณ':'ตารางคะแนน']]:[]),...(sourced?[['source','ตาราง '+sourced]]:[]),['past','ผลย้อนหลัง'],['next','โปรแกรมแข่ง']]
 return `<section class="card config"><div class="selectors">
 ${competitionPick()}
 ${pick('season','ฤดูกาล',ys.map(y=>[y,l.seasons[y].label]),year)}
 ${focus?pick('first',vs?'ทีม A':'ทีม',playerOpts,a):''}
 ${vs?'<button id="swap" aria-label="สลับทีม">⇄</button>'+pick('second','ทีม B',playerOpts.filter(([t])=>t!==a),b):''}
 ${route==='team'&&round==='past'&&b&&window.rbHistory?.mount?pick('historyOpponent','เทียบกับ',playerOpts.filter(([t])=>t!==a),b):''}
 ${route==='team'?`<a class="compare" href="${url('h2h',code,year,a,...(b?[b]:[]))}">เปรียบเทียบ H2H</a>`:''}
 </div><div class="tabs">${tabs.map(([k,t])=>btn('round',k,t,k===round)).join('')}</div>
 <div class="selectors fine">
 ${round==='table'&&groups.length?pick('pool','กลุ่ม',groups.map(g=>[g,'กลุ่ม '+g]),group):''}
 ${round==='table'||focus?venuePick():''}
 ${round==='table'?countPick('last','ฟอร์มล่าสุด',limit):''}
 ${focus&&round==='past'?countPick('last','ดูย้อนหลัง',limit)+(!vs||ys.length>1?pick('range',vs?'ขอบเขต H2H':'ฤดูกาล / ปีปฏิทิน',[],''):''):''}
 ${!vs?search(round==='source'?'ค้นหาทีมหรือดิวิชัน':round==='table'?'ค้นหาทีม':'ค้นหาทีมหรือรอบแข่ง'):''}
 </div></section><section id="result" aria-live="polite"></section>`
}

function footballClub(team,code,year){
 const season=book.leagues[code]?.seasons?.[year]?.label||''
 const url='/sports-center.html?'+new URLSearchParams({hub:'athletes',sport:'FB',team,fcCode:code,fcYear:season})
 return `<a class="roster-link" href="${esc(url)}">รายชื่อนักเตะ · โปรไฟล์ ค่าตัว และแผนที่สโมสร ›</a>`
}
function club(facts,l){
 if(!facts)return ''
 const f=facts,c=f.country||l.country
 if(l.primary&&['BV','TT'].includes(sport)){
  const label=sport==='BV'?'ข้อมูลคู่แข่งขัน':'ข้อมูลผู้เข้าแข่งขัน'
  const fields=[['รายการ',l.name],['ฤดูกาล',l.seasons[year]?.label||year],['ประเทศที่เป็นตัวแทน',f.country],['ผู้เล่น',f.roster?.map(p=>p.name).join(' · ')]]
  return `<details class="card profile" open><summary><span>${center.badge(a,code)} <b>${esc(f.fullName||a)}</b></span><span>${label}</span></summary>
   <div class="profile-body"><dl>${fields.filter(([,v])=>v).map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl></div>
   <a class="roster-link" href="${url('players',code,year,a)}">ผู้เข้าแข่งขันและสถิติในรายการ ›</a></details>`
 }
 return `<details class="card profile" open><summary><span>${center.badge(a,code)} <b>${esc(f.fullName||a)}</b></span><span>ข้อมูลสโมสร</span></summary>
 <div class="profile-body">${center.photo(a)}<dl>${[['เมือง / ประเทศ',[f.city,country[c]||c].filter(Boolean).join(' · ')],['ก่อตั้ง',f.founded],['สนามเหย้า',f.stadium],['ความจุสนาม',f.capacity?pretty(f.capacity)+' ที่นั่ง':''],['ที่อยู่สโมสร',f.clubAddress],['ที่อยู่สนาม',f.venueAddress]].filter(x=>x[1]).map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}${sport==='FB'&&['ที่อยู่สโมสร','ที่อยู่สนาม'].includes(k)?' · <a target="_blank" rel="noopener noreferrer" href="https://www.google.com/maps/search/?api=1&amp;query='+encodeURIComponent(v)+'">เปิดแผนที่</a>':''}</dd></div>`).join('')}</dl></div>
 <a class="roster-link" href="${url('players',code,year,a)}">รายชื่อและสถิติผู้เล่น</a><p class="hint">ข้อมูลสโมสร${f.season?' ฤดูกาล '+esc(f.season):'จากชุดข้อมูลล่าสุด'} · สนามของแต่ละนัดอาจแตกต่างจากสนามเหย้า</p></details>`
}

// Share the complete league archive with the chart. The classic report retains
// independent filters, exports, detailed markets and the rolling H2H window.
async function leagueHistory(games,l,vs,range,ticket,incomplete){
 if(!window.rbHistory?.mount||!a)return
 const box=$('#result'),host=document.createElement('section')
 const sides=[a,b].filter(Boolean),league=code
 const pool=games.filter(m=>window.rbCompare.complete(m)&&sides.some(t=>t===m.home||t===m.away))
 if(!pool.length)return
 host.innerHTML=empty('กำลังเตรียมกราฟประวัติและราคาย้อนหลัง…')
 box.before(host)
 const packets=new Map()
 for(const m of pool){
  if(!packets.has(m.season))packets.set(m.season,[])
  packets.get(m.season).push(m)
 }
 const pending=[...packets],records=[]
 let missing=false
 async function collect(){
  while(pending.length&&ticket===turn&&host.isConnected){
   const [id,items]=pending.shift()
   const details=await center.archive(league,id)
   if(!details)missing=true
   for(const m of items){
    const joined=center.join(m,details?.[m.id])
    const prices=window.markets.pairs(m,joined||m)
    const quote=window.markets.pairAt(prices,sport==='FB'?'1x2':'ha')
    const proof=[0,1].map(i=>{
     const n=m.rank?.[i],p=m.rankSource?.[i]
     if(!Number.isSafeInteger(n)||n<=0)return
     if(!p)return {n,label:'คำนวณจากผลก่อนแข่งขันในรายการ'}
     if(Date.parse(p.checkedAt)<Date.parse(m.utc))return {n,label:[p.provider,p.checkedAt].filter(Boolean).join(' · ')}
    })
    const result=m.ft[0]===m.ft[1]?'draw':m.ft[0]>m.ft[1]?'a':'b'
    records.push({fixtureIndex:records.length,id:m.id,game:m,a:m.home,b:m.away,date:m.date,start:m.utc,
     winner:result,score:digits(m.ft),periods:m.periods,round:m.stage,season:String(l.seasons[id]?.label||id),
     league:l.name,country:loc(l),division:league,tournamentUrl:url('competition',league,id),
     court:m.unverifiedSides?'unknown':m.neutral?'neutral':'home',
     rankA:proof[0]?.n,rankB:proof[1]?.n,rankLabels:proof.map(p=>p?.label||''),
     rankScopes:[0,1].map(()=>[league,id,m.group||''].join('/')),
     rbRank:!!l.primary&&!m.rankSource?.some(Boolean),
     prices:quote?[quote.home,quote.away]:[],book:quote?.label,
     phase:quote?.phase==='1'?'close':quote?.phase==='0'?'archive':'pre'})
   }
  }
 }
 try{
  await Promise.all(Array.from({length:Math.min(3,pending.length)},collect))
  if(ticket!==turn||!host.isConnected)return
  if(window.rbHistoryRanks?.enrich){
   await window.rbHistoryRanks.enrich(sport,records,host).catch(()=>{missing=true})
   if(ticket!==turn||!host.isConnected)return
  }
  const selected=range==='one'?year:range.startsWith('season:')?range.slice(7):''
  const calendar=/^\d{4}$/.test(range)
  window.rbHistory.mount(host,{code:sport,teams:sides.map(name=>({name})),rows:records,pair:vs,
   limit:+limit,venue:where,season:selected?String(l.seasons[selected]?.label||selected):'',
   dates:calendar,from:calendar?range+'-01-01':'',to:calendar?range+'-12-31':'',
   actions:r=>'<button type="button" data-league-game="'+r.fixtureIndex+'">รายละเอียดนัด</button>'})
  host.addEventListener('click',ev=>{
   const target=ev.composedPath().find(el=>el.dataset?.leagueGame!==undefined)
   if(target)showGame(records[Number(target.dataset.leagueGame)].game,l)
  })
  if(incomplete||missing)host.insertAdjacentHTML('afterbegin','<p class="hint" role="status">โหลดข้อมูลบางฤดูกาลไม่สำเร็จ ประวัติหรือราคาอาจไม่ครบ</p>')
  const report=document.createElement('details')
  report.className='card config'
  report.innerHTML='<summary>สถิติเพิ่มเติม ตลาดราคา และส่งออกรายงานแบบเดิม</summary>'
  const selectors=root.querySelector('.config .selectors.fine')
  box.before(report)
  if(selectors)report.append(selectors)
  report.append(box)
 }catch{
  // The original controls and all match cards stay accessible offline.
  host.remove()
 }
}

const fetchYear=(k,y)=>get('/api/league/'+encode(k)+'/'+encode(y)).then(d=>{window.refreshRanks(d.rows,sport,d.asOf,book.leagues[k]?.kind);return d})
async function view(){
 const ticket=++turn
 if(modal.open)modal.close()
 let [parts,params]=location.hash.slice(1).split('?'),[tab,k,y,t,u]=parts.split('/').map(decode)
 if(tab==='tool'){
  tab=({tables:'league',leagues:'catalog',base:'overview'})[k]||'day';k=''
  history.replaceState(history.state,'',url(tab)+(params?'?'+params:''))
 }
 const options=new URLSearchParams(params)
 if(tab==='league'&&!k&&options.get('view')==='past'){tab='archive';history.replaceState(history.state,'','#archive')}
 route=Object.hasOwn(links,tab)?tab:'day'
 page=0
 if(!k||['catalog','database','overview','archive','day'].includes(route))rbDirectory.current()
 if(['catalog','database','overview','archive','day'].includes(route)){code='';year='';a='';b=''}
 nav()
 root.hidden=route==='day';$('#daily').hidden=!root.hidden
 if(route==='day'){if(location.hash)history.replaceState(null,'',link());if(ticket>1||!rows.length&&serial===0)load();return}
 serial++
 root.innerHTML=empty('กำลังโหลด'+links[route]+'…')
 $('#summary').innerHTML='';$('h1').textContent=links[route];$('#sub').textContent=sports[sport]
 try{
  if(route==='archive'){
   hero('คลังประวัติทั่วโลก','ผลและรายการย้อนหลัง · '+sports[sport],[])
   root.innerHTML='<div id="archiveContent"></div>'
   await window.rbHistory.render($('#archiveContent'),sport)
   return
  }
  if(route==='overview'){
   const combined=options.get('scope')==='all'
   const reports=await Promise.all((combined?[sport,...Object.keys(sports).filter(k=>k!==sport)]:[sport]).map(k=>Promise.all([k,get('/api/day/'+k+'/'+day).catch(()=>null),get('/api/catalog/'+k).catch(()=>null)])))
   if(ticket!==turn)return
   const all=reports.flatMap(([,r])=>r?.rows||[])
   hero(combined?'ภาพรวมทั้ง 8 กีฬา':'ภาพรวม'+sports[sport],'เฉพาะรายการในศูนย์ลีก · เวลาไทย',[[all.length,'ทั้งหมด'],[all.filter(m=>classify(m)===1).length,'กำลังแข่ง'],[all.filter(m=>m.ft).length,'จบแล้ว']])
   center.overview(root,reports)
   root.querySelector('.today-head').insertAdjacentHTML('beforeend',combined?'<a class="compare" href="#overview">เฉพาะ'+sports[sport]+'</a>':'<a class="compare" href="#overview?scope=all">ภาพรวมทั้ง 8 กีฬา</a>')
   $('#overviewDate').onchange=e=>{if(e.target.value)rbWorkspace.changeDate(e.target.value)}
   return
  }
  const [catalog]=await Promise.all([get('/api/catalog/'+sport),center.loadMedia()])
  if(ticket!==turn)return
  book=catalog
  if(ticket!==turn)return
  if(route==='catalog'||route==='database'){
   await rbDirectory.load()
   if(ticket!==turn)return
   rbDirectory.directory(root,hero,k,options,route==='database')
   rbSnapshots.mount(root.querySelector('.ct-filter'),{sport:$('#ct-game').value==='all'?sport:$('#ct-game').value})
   return
  }
  const alias=k&&Object.hasOwn(book.leagueAliases||{},k)?book.leagueAliases[k]:null
  if(alias){
   k=alias.code
   y=alias.seasons?.[y]||y
   const team=name=>Object.hasOwn(alias.teams||{},name)?alias.teams[name]:name
   t=team(t);u=team(u)
   history.replaceState(history.state,'',url(...[route,k,y,t,u].filter(Boolean))+(params?'?'+params:''))
  }
  if(k&&!Object.hasOwn(book.leagues,k)){root.innerHTML=empty('ไม่พบรายการนี้ในกีฬาที่เลือก · <a href="#catalog">ค้นหารายการ</a>');return}
  code=k||book.defaultCode||allKeys[sport]
  if(!code||!book.leagues[code]){
   root.innerHTML=empty('คลังของกีฬานี้ยังไม่มีนัดที่ยืนยันได้ · <a href="#catalog?sport='+sport+'">ตรวจรายการ</a>')
   return
  }
  const l=book.leagues[code],ys=years(l)
  year=ys.includes(y)?y:ys.find(id=>l.seasons[id].first<=day&&l.seasons[id].last>=day)||ys.find(id=>l.seasons[id].first<=day)||ys[0]
  const data=await fetchYear(code,year)
  if(ticket!==turn)return
  rbDirectory.current(code,l,year)
  const games=data.rows,teams=uniq(games.flatMap(m=>[m.home,m.away])).sort((x,y)=>x.localeCompare(y))
  if(route==='competition'){
   a='';b='';nav()
   hero(l.name,[sports[sport],info(l),l.seasons[year].label].join(' · '),[[teams.length,'ทีม'],[ys.length,'ฤดูกาล']])
   rbSeason.render(root,{sport,code,year,league:l,data,day})
   rbSnapshots.mount(root.querySelector('.rs-tools'),{sport,code,year,league:l,teams})
   return
  }
  if(['players','odds','saved','quality','research'].includes(route)){
   const played=games.filter(m=>m.ft).length
   hero(links[route]+' · '+sports[sport],route==='saved'?'รายการส่วนตัวในเบราว์เซอร์นี้':l.name+' · '+l.seasons[year].label,route==='saved'?[]:[[teams.length,'ทีม'],[games.length,'นัด'],[played,'จบแล้ว']])
   a=teams.includes(t)?t:'';b='';nav()
   const form=route==='saved'?'':`<section class="card config"><div class="selectors">
    ${competitionPick()}
    ${pick('season','ฤดูกาล',ys.map(y=>[y,l.seasons[y].label]),year)}</div></section>`
   root.innerHTML=form+'<section id="result">'+empty('กำลังโหลดข้อมูล…')+'</section>'
   if($('#comp'))$('#comp').onchange=e=>location.hash=url(route,e.target.value)
   if($('#season'))$('#season').onchange=e=>location.hash=url(route,code,e.target.value)
   if(['players','quality','research'].includes(route)){
    const mode=route==='players'?'rosters':'stats'
    const sets=Object.entries(book.leagues).flatMap(([id,lg])=>Object.entries(lg.seasons).filter(([,st])=>st[mode]>0).map(([yr,st])=>[url(route,id,yr),lg.name+' · '+loc(lg)+' '+st.label+' · '+st[mode]+' นัด',st.last,st[mode]]))
    sets.sort((x,y)=>y[2].localeCompare(x[2])||y[3]-x[3])
    if(sets.length){
     root.querySelector('.config .selectors').insertAdjacentHTML('beforeend',pick('withFacts',mode==='rosters'?'รายการที่มีรายชื่อผู้เล่น':'รายการที่มีสถิตินัด',[['','เลือกจาก '+sets.length+' ชุดข้อมูล'],...sets],url(route,code,year)))
     $('#withFacts').onchange=e=>{if(e.target.value)location.hash=e.target.value}
    }
   }
   if(route==='odds'){
    const weeks=Object.entries(book.leagues).flatMap(([id,lg])=>Object.entries(lg.seasons).filter(([,st])=>st.timed>0).map(([yr,st])=>[url('odds',id,yr),lg.name+' · '+loc(lg)+' '+st.label+' · '+st.timed+' นัด',st.last,st.timed]))
    weeks.sort((a,b)=>b[2].localeCompare(a[2])||b[3]-a[3])
    if(weeks.length){
     root.querySelector('.config .selectors').insertAdjacentHTML('beforeend',pick('withOdds','ลีกที่มีวันเวลาราคา',[['','เลือกจาก '+weeks.length+' ชุดข้อมูล'],...weeks],url('odds',code,year)))
     $('#withOdds').onchange=e=>{if(e.target.value)location.hash=e.target.value}
    }
   }
   const target=$('#result'), records=await center.archive(code,year)
   if(ticket!==turn)return
   if(!records&&route!=='saved'){target.innerHTML=empty('โหลดรายละเอียดไม่ได้ <button id="tryDetails">ลองใหม่</button>');$('#tryDetails').onclick=view;return}
   const map=Object.fromEntries(games.map(m=>[m.id,center.join(m,records?.[m.id])]).filter(([,d])=>d))
   if(route==='quality')return center.quality(target,games,map,l,data)
   if(route==='research'){
    return window.rbLab.render(target,{sport,code,year,league:l,rows:games,details:map,team:a})
   }
   if(route==='players'&&sport==='FB'){
    const directory='/sports-center.html?hub=athletes&amp;sport=FB'
    target.insertAdjacentHTML('beforebegin','<div class="card fc-entry">'+(a?footballClub(a,code,year):'<a href="'+directory+'&amp;fcView=clubs">รายชื่อนักเตะแยกตามสโมสร ›</a>')+'<a href="'+directory+'">ค้นหานักเตะ</a><a href="'+directory+'&amp;fcView=refs">ผู้ตัดสินและสนาม</a></div>')
   }
   if(route==='players'&&l.primary)return window.rbParticipants(target,{games,clubs:data.clubs,sport,code,year,team:a,details:map})
   if(route==='players')return window.insights.page(target,games,map,a)
   return window.markets.page(target,games,map,route)
  }
  const focus=route!=='league',vs=route==='h2h',groups=uniq(games.filter(m=>!m.knockout).map(m=>m.group).filter(Boolean)).sort()
  const hasTable=!!(groups.length||(l.kind==='League'||l.primary)&&games.some(m=>!m.knockout&&!m.dailyOnly))
  a=teams.includes(t)?t:teams[0]
  const last=games.filter(m=>m.ft&&(m.home===a||m.away===a)).at(-1)
  if(!vs&&focus)u=options.get('opponent')||u
  b=teams.includes(u)&&u!==a?u:last?(last.home===a?last.away:last.home):teams.find(v=>v!==a)
  round=options.get('view')==='next'?'next':!focus&&hasTable&&options.get('view')!=='past'?'table':games.some(m=>m.ft&&(!focus||[m.home,m.away].includes(a)&&(!vs||[m.home,m.away].includes(b))))||options.get('view')==='past'?'past':'next'
  if(!focus&&options.get('view')==='source'&&window.rbSourceTables?.provider(code,l.seasons[year]))round='source'
  group=groups.includes(options.get('group'))?options.get('group'):groups[0]||''
  const stored=formState.get(code)||{}
  limit=counts.includes(options.get('n'))?options.get('n'):route==='team'?'0':stored.n||(focus?'10':'5')
  where=options.get('venue')||stored.venue||'all'
  if(!Object.hasOwn(venueNames,where)||route!=='team'&&!grounds.some(([v])=>v===where))where='all'
  const period=window.rbCompare.h2hPeriod()
  let range=options.get('years')||'all'
  const n=games.filter(m=>m.ft).length
  hero(vs?'H2H · '+sports[sport]:focus?a:l.name,[focus?l.name:'',info(l),l.seasons[year].label].filter(Boolean).join(' · '),[[teams.length,'ทีมในรายการ'],[n,'จบแล้ว'],[games.length-n,'ยังไม่จบ']])
  nav()
  root.innerHTML=configure(l,ys,teams,hasTable,groups)
  if(route==='league')rbSnapshots.mount(root.querySelector('.config'),{sport,code,year,league:l,teams})
  if(round==='source')saved=[]
  else if(l.primary)$('#result').insertAdjacentHTML('beforebegin','<p class="scope cover-note">ผลงานจากนัดที่บันทึกได้ · คิดเปอร์เซ็นต์จากนัดชนะและครึ่งหนึ่งของนัดเสมอ อันดับก่อนแข่งใช้ผลถึงวันก่อนหน้าในลีกนี้ ไม่ใช่อันดับทางการ · คู่ที่ไม่ยืนยันเหย้าเยือนแสดงในตัวกรองรวม</p>')
  else if(l.partial||l.seasons[year].dailyAdded)$('#result').insertAdjacentHTML('beforebegin','<p class="scope cover-note">ข้อมูลจากรายการรายวัน · ครอบคลุมเฉพาะนัดที่บันทึกได้ อันดับคำนวณจากผลในลีกที่ยืนยันแล้ว ไม่นำนัดเพิ่มเติมที่รอตรวจสอบมาคิดคะแนน</p>')
  if(focus&&l.primary){
   const find=new URLSearchParams({team:a})
   if(vs)find.set('opp',b)
   $('#result').insertAdjacentHTML('beforebegin',`<p class="scope"><a href="#archive?${esc(find.toString())}">ดู${vs?'การพบกัน':'ผลของ '+esc(a)}ทุกรายการในคลัง ›</a> · ค้นจากชื่อที่ตรงกันข้ามฤดูกาล</p>`)
  }
  if(route==='team'&&sport==='FB')$('#result').insertAdjacentHTML('beforebegin','<div class="card fc-entry">'+footballClub(a,code,year)+'</div>')
  if(route==='team'&&Object.hasOwn(data.clubs||{},a))$('#result').insertAdjacentHTML('beforebegin',club(data.clubs[a],l))
  if(route==='team')window.rbClub.insert($('#result'),{sport,code,year,league:l,rows:games,team:a,clubs:data.clubs})
  const recent={
   teamA:options.get('teamA'),teamB:options.get('teamB'),
   side:options.get('side')==='B'?'B':null,
   year:options.get('historyYear')||'all',
   count:counts.includes(options.get('count'))?options.get('count'):'0',
   venue:grounds.some(([v])=>v===options.get('ground'))?options.get('ground'):null
  }
  function toHash(){
   formState.set(code,{n:limit,venue:where})
   const p=new URLSearchParams({view:round})
   if(focus)p.set('years',range)
   if(focus&&!vs&&b&&b!==a&&round==='past')p.set('opponent',b)
   if(focus||round==='table')p.set('n',limit)
   if(where!=='all')p.set('venue',where)
   if(group&&round==='table')p.set('group',group)
   if(vs||round==='table'){
    if(!vs&&recent.teamA)p.set('teamA',recent.teamA)
    if(!vs&&recent.teamB)p.set('teamB',recent.teamB)
    if(recent.side==='B')p.set('side','B')
    if(recent.year!=='all')p.set('historyYear',recent.year)
    if(recent.count!=='0')p.set('count',recent.count)
    if(recent.venue)p.set('ground',recent.venue)
   }
   return url(route,code,year,...(focus?[a,...(vs?[b]:[])]:[]))+'?'+p
  }
  history.replaceState(null,'',toHash())
  $('#comp').onchange=e=>location.hash=url(route,e.target.value)
  $('#season').onchange=e=>{
   const next=e.target.value
   const params=round==='source'?'?view=source':route==='team'&&round==='past'?'?view=past&years=season:'+encode(next)+'&n='+limit+'&venue='+where:''
   location.hash=url(route,code,next,...(focus?[a,...(vs?[b]:[])]:[]))+params
  }
  if(focus)$('#first').onchange=e=>{a=e.target.value;location.hash=toHash()}
  if($('#historyOpponent'))$('#historyOpponent').onchange=e=>{b=e.target.value;location.hash=toHash()}
  if(vs){
   $('#second').onchange=e=>{b=e.target.value;location.hash=toHash()}
   $('#swap').onclick=()=>{[a,b]=[b,a];location.hash=toHash()}
  }
  root.querySelectorAll('[data-round]').forEach(el=>el.onclick=()=>{round=el.dataset.round;location.hash=toHash()})
  if(round==='source')return window.rbSourceTables.mount($('#result'),{
   code,year,label:l.seasons[year].label,years:ys,teams,clubs:data.clubs,league:l,table:data.table,
   lookup,teamLink,downloads,save:rows=>{saved=rows},search:$('#find')
  })
  // Share the full league archive between the A/B panel and team view.
  // Selecting a calendar year can span two different seasons.
  let archive=games,incomplete=false,loading=false,pendingTeam=''
  function setRange(){
   if(!focus||round!=='past')return
   const select=$('#range')
   if(!select){range='all';return}
   if(vs){
    select.innerHTML=opt([['all','ข้ามฤดูกาลในรอบ 1 ปี'],['one','ฤดูกาลที่เลือก']],range)
    range=select.value
   }else{
    range=historyPeriods(select,archive,l,a,range==='one'?'season:'+year:range)
   }
  }
  function update(){
   if(loading&&round!=='table')return
   const q=lookup($('#find')?.value||''),check=m=>!q||lookup([m.home,m.away,m.stage].join(' ')).includes(q)
   const box=$('#result')
   const sync=()=>history.replaceState(null,'',toHash())
   if(round==='table'){
    const pool=games.filter(m=>!m.dailyOnly&&!m.knockout&&(!group||m.group===group))
    const standings=window.leagueTable(pool,sport,where,+limit)
    box.innerHTML=ladder(standings,l,q)
    const choices=standings.map(x=>x.t)
    if(!choices.includes(recent.teamA))recent.teamA=choices[0]
    if(!choices.includes(recent.teamB)||recent.teamB===recent.teamA)recent.teamB=choices.find(t=>t!==recent.teamA)
    if(loading){
     box.insertAdjacentHTML('beforeend',empty('กำลังรวมประวัติรายทีม…'))
     for(const button of box.querySelectorAll('[data-form-team]')){
      button.onclick=()=>{pendingTeam=button.dataset.formTeam;box.querySelector('.empty')?.scrollIntoView({block:'nearest'})}
     }
    }else if(standings.some(x=>lookup(x.t).includes(q))){
     mountHistory(box,archive,l,choices.sort((x,y)=>x.localeCompare(y)),recent,sync)
     if(pendingTeam){
      box.querySelector('[data-form-team="'+CSS.escape(pendingTeam)+'"]')?.click()
      pendingTeam=''
     }
    }
   }else{
    const past=round==='past'
    const source=!past||range==='one'?games:archive
    const inScope=m=>!past||!focus||(vs?period.contains(m):window.rbCompare.inPeriod(m,range))
    let ms=source.filter(m=>(past?window.rbCompare.complete(m):!m.ft)&&inScope(m)&&check(m)&&(!focus||((m.home===a||m.away===a)&&(!vs||m.home===b||m.away===b)&&(where==='all'||where===venue(m)))))
    ms.sort(past?window.rbCompare.newest:(x,y)=>x.date.localeCompare(y.date)||(x.utc||'~').localeCompare(y.utc||'~'))
    if(focus&&past&&+limit)ms=ms.slice(0,+limit)
    const scope=range==='one'?esc(l.seasons[year].label):range==='all'?(vs?'ข้ามฤดูกาล':'ทุกปีในรายการ'):esc($('#range')?.selectedOptions[0]?.textContent)
    box.innerHTML=(focus&&past?`<p class="scope">ผลจากมุมมองของ <b>${esc(a)}</b> · ${scope}${vs?` · H2H ย้อนหลังไม่เกิน 1 ปี · ${dayLabel(period.from)} – ${dayLabel(period.through)} (เวลาไทย)`:''}</p>`:'')+matches(ms,l,focus,past)
    if(vs&&past){
     const holder=document.createElement('div')
     box.prepend(holder)
     window.rbCompare.render(holder,source,sport,a,b,{n:limit,venue:where,period,onLimit:n=>{
      const selector=$('#last')
      selector.value=n
      selector.dispatchEvent(new Event('change'))
      box.querySelector('[data-rc-limit]')?.focus({preventScroll:true})
     }})
    }
    if(focus&&past&&ms.length)window.rbTrends.mount(box.querySelector('#teamTrends'),ms,a,l,sport)
    bindCards(box,ms,l,focus?a:'')
    if(vs)mountHistory(box,archive,l,[],recent,sync)
   }
   if(incomplete)box.insertAdjacentHTML('afterbegin','<p class="hint" role="status">โหลดบางฤดูกาลไม่สำเร็จ ประวัติอาจไม่ครบ</p>')
   box.insertAdjacentHTML('beforeend',`<p class="hint">ชุดข้อมูล ${dayLabel(data.asOf)}${data.checked?' · ตรวจการเปลี่ยนแปลงล่าสุด '+dayLabel(data.checked)+' '+time(data.checked):''} · บางรายการอาจมีผลไม่ครบ</p>`)
   if($('#more'))$('#more').onclick=()=>{page++;update()}
  }
  for(const id of ['venue','last','pool','range']){
   const el=$('#'+id);if(!el)continue
   el.onchange=()=>{
    if(id==='venue'){where=el.value;recent.venue=null}
    if(id==='last')limit=el.value
    if(id==='pool')group=el.value
    if(id==='range')range=el.value
    page=0;history.replaceState(null,'',toHash());update()
   }
  }
  if($('#find'))$('#find').oninput=()=>{page=0;update()}
  if(ys.length>1&&(round==='table'||vs||focus&&round==='past')){
   loading=true
   if(round==='table')update()
   else $('#result').innerHTML=empty('กำลังรวมประวัติการแข่งขันในรายการนี้…')
   const list=await Promise.allSettled(ys.map(y=>y===year?data:fetchYear(code,y)))
   if(ticket!==turn)return
   loading=false
   incomplete=list.some(r=>r.status==='rejected')
   archive=list.flatMap(r=>r.value?.rows||[])
  }
  setRange()
  history.replaceState(null,'',toHash())
  update()
  if(focus&&round==='past')leagueHistory(archive,l,vs,range,ticket,incomplete)
 }catch(err){
  if(ticket!==turn)return
  console.error(err)
  root.innerHTML=empty('โหลดข้อมูลไม่ได้ <button id="again">ลองอีกครั้ง</button> <a href="#catalog">เลือกลีก</a>')
  $('#again').onclick=()=>{dataCache.clear();view()}
 }
}
root.addEventListener('click',e=>{
 const el=e.target.closest('button');if(!el)return
 if(el.dataset.out)window.saveRows(['Rallybook',sport,route,...(route==='catalog'?[]:[code,year,round])].join('-'),saved,el.dataset.out)
})
modal.addEventListener('click',e=>{if(!e.defaultPrevented&&e.target.closest('a'))modal.close()})
window.addEventListener('hashchange',()=>{view();window.scrollTo(0,0)})
view()
window.rbAuto.start({sport,catalog:()=>book||rbArchive.catalog(sport),async refresh({manual,buildChanged}){
 if(modal.open)return
 const release=manual||buildChanged
 dataCache.clear()
 if(release){
  rbArchive.invalidate()
  window.hourly?.invalidate()
  window.dispatchEvent(new CustomEvent('rb-data-update'))
  book=null
 }
 center.invalidate(release)
 if(route==='day')return load(true)
 await view()
 return !root.querySelector('#again,#tryDetails')
}})
})()
