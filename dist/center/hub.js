;(()=>{
'use strict'
const root=$('#explore'), menu=$('#views'), links={day:'ผลรายวัน',catalog:'ประเทศและลีก',competition:'ภาพรวมลีก',league:'ตารางคะแนน',team:'รายทีม',h2h:'H2H',overview:'ภาพรวม',players:'ผู้เล่น',odds:'อัตราต่อรอง',saved:'ราคาที่บันทึก',quality:'ตรวจสอบข้อมูล',research:'วิเคราะห์ย้อนหลัง',archive:'คลังประวัติทั่วโลก',database:'ฐานข้อมูล'}
const kinds={League:'ลีก',Cup:'ถ้วย',Tournament:'ทัวร์นาเมนต์',Friendly:'กระชับมิตร'}, genders={Men:'ชาย',Women:'หญิง',Unknown:'ไม่ระบุ',Mixed:'ผสม'}
const regions={Unknown:'ไม่ระบุ',Europe:'ยุโรป',Asia:'เอเชีย','North America':'อเมริกาเหนือ','South America':'อเมริกาใต้',Oceania:'โอเชียเนีย',Africa:'แอฟริกา',World:'โลก',Americas:'อเมริกา',ASEAN:'อาเซียน','Europe / Asia':'ยุโรป / เอเชีย'}
Object.assign(country,{Unknown:'ไม่ระบุประเทศ','USA / Canada':'สหรัฐฯ / แคนาดา',Canada:'แคนาดา',Mexico:'เม็กซิโก',Netherlands:'เนเธอร์แลนด์',China:'จีน',Portugal:'โปรตุเกส',Korea:'เกาหลี',Argentina:'อาร์เจนตินา',Belgium:'เบลเยียม',Turkey:'ตุรกี',Scotland:'สกอตแลนด์',Indonesia:'อินโดนีเซีย',Vietnam:'เวียดนาม','South Korea':'เกาหลีใต้',World:'นานาชาติ',Malaysia:'มาเลเซีย'})
const venueNames={all:'ทุกสนาม',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ระบุเหย้าเยือน'}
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
let turn=0,saved=[],visible=[],route,book,code='',year='',a='',b='',round='table',where='all',limit='10',full=false,group='',page=0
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
 menu.innerHTML=Object.entries(links).filter(([k])=>!['overview','quality','saved','archive','database'].includes(k)&&(k!=='competition'||!!code)).map(([k,t])=>`<a href="${k==='day'?'#':['catalog','database'].includes(k)?url(k):url(k,...(code?[code,year,...(!['team','h2h','players','research'].includes(k)||!a?[]:[a,...(k==='h2h'&&b?[b]:[])])]:[]))}" ${route===k?'aria-current="page"':''}>${k==='league'&&code&&book?.leagues[code]?.kind!=='League'?'ผล / รอบแข่ง':t}</a>`).join('')
 const active=menu.querySelector('[aria-current]')
 if(active)menu.scrollLeft=Math.max(0,active.offsetLeft-menu.offsetLeft-(menu.clientWidth-active.offsetWidth)/2)
}
const downloads=()=>'<div class="exports"><button data-out="csv">CSV</button><button data-out="xlsx">Excel</button></div>'
const more=(n,size=30)=>n>(page+1)*size?`<button id="more">แสดงเพิ่ม · เหลือ ${pretty(n-(page+1)*size)} รายการ</button>`:''

const form=xs=>`<span class="form">${xs.map(x=>`<i class="${x}" title="${({W:'ชนะ',L:'แพ้',D:'เสมอ'})[x]}">${x}</i>`).join('')}</span>`
const teamLink=(t,y=year)=>`<a class="tname" href="${url('team',code,y,t)}">${center.badge(t,code)}<span>${esc(t)}</span></a>`
const tallyLabel={FB:'ประตู',BB:'แต้ม',VB:'เซต'}[sport]
const venuePick=()=>pick('venue','สนาม',Object.entries(venueNames),where)
function ladder(games,l,q){
 const sorted=window.leagueTable(games,sport,where)
 const fields=[['rank','#'],['t','ทีม'],['p','แข่ง'],['w','ชนะ'],...(sport==='FB'?[['d','เสมอ']]:[]),['l','แพ้'],['gf',tallyLabel+'ได้'],['ga',tallyLabel+'เสีย'],['gd','ต่าง'],sport==='BB'?['pct','ชนะ %']:['pts','คะแนน'],['last','5 นัดล่าสุด']]
 const table=sorted.filter(x=>lookup(x.t).includes(q))
 const value=(x,k)=>k==='last'?x.last.join(' '):k==='pct'?(x.pct*100).toFixed(1):x[k]
 saved=[['รายการ','ฤดูกาล','กลุ่ม','สนาม',...fields.map(p=>p[1])],...table.map(x=>[l.name,l.seasons[year].label,group,venueNames[where],...fields.map(([k])=>value(x,k))])]
 return `<div class="meta"><span>${table.length} ทีม · เลือกชื่อทีมเพื่อดูประวัติ</span>${downloads()}</div>
 <div class="card scroller"><table class="ladder"><thead><tr>${fields.map(([,t])=>`<th>${t}</th>`).join('')}</tr></thead>
 <tbody>${table.map(x=>`<tr>${fields.map(([k])=>`<td class="f-${k}">${k==='last'?form(x.last):k==='t'?teamLink(x.t):value(x,k)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
 ${!table.length?empty('ไม่พบทีม'):''}
 <p class="hint">คำนวณจากนัดที่จบแล้วในชุดข้อมูลนี้ ไม่รวมรอบน็อกเอาต์ เกณฑ์ตัดสินคะแนนเท่ากันและการหักคะแนนอาจต่างจากตารางทางการ · ฟอร์มเรียงซ้ายไปขวาจากเก่าไปใหม่</p>`
}
const side=(m,t=a)=>m.home===t?0:1
const result=m=>m.ft[side(m)]===m.ft[1-side(m)]?'D':m.ft[side(m)]>m.ft[1-side(m)]?'W':'L'
const venue=m=>m.unverifiedSides?'unknown':m.neutral?'neutral':side(m)?'away':'home'
const rank=(m,i)=>{
 const proof=m.rankSource?.[i]
 if(!proof)return Number(m.rank?.[i])||'–'
 return '<span class="rb-witness" title="'+esc([proof.provider,proof.scope,dayLabel(proof.checkedAt),time(proof.checkedAt)].filter(Boolean).join(' · '))+'">'+Number(m.rank[i])+' ✓</span>'
}
function historyStats(ms){
 if(!ms.length)return ''
 const forms=ms.map(result),w=forms.filter(x=>x==='W').length,d=forms.filter(x=>x==='D').length
 const total=i=>ms.reduce((n,m)=>n+m.ft[(side(m)+i)%2],0)
 return `<div class="metrics">${[[w,'ชนะ'],[d,'เสมอ'],[ms.length-w-d,'แพ้'],[(w/ms.length*100).toFixed(1)+'%','อัตราชนะ'],[total(0)+' / '+total(1),tallyLabel+'ได้ / เสีย']].map(([v,t])=>`<div><small>${t}</small><strong>${v}</strong></div>`).join('')}</div><div id="teamTrends"></div>`
}

function matches(ms,l,focus,review){
 visible=ms
 saved=[['รายการ','ฤดูกาล','วันที่','เวลาไทย','รอบ','กลุ่ม','สนามกลางที่ยืนยัน','ทีมแรก','อันดับก่อนแข่ง','ทีมที่สอง','อันดับก่อนแข่ง','สถานะ','ผลทีมแรก','ผลทีมที่สอง','ครึ่งแรก','สกอร์รายช่วง','ฝั่งที่เลือก','สนาม','ผลทีมที่เลือก'],
 ...ms.map(m=>[l.name,l.seasons[m.season]?.label,m.date,time(m.utc),m.stage,m.group,m.neutral?'ใช่':'',m.home,m.rank?.[0],m.away,m.rank?.[1],labels[classify(m)],m.ft?.[0],m.ft?.[1],m.ht?.join('-'),m.periods?.map(p=>p.join('-')).join(' / '),focus?a:'',focus?venueNames[venue(m)]:'',focus&&m.ft?result(m):''])]
 const detailsCount=ms.filter(m=>m.rank?.every(Boolean)).length
 return `${focus&&review?historyStats(ms):''}
 <div class="meta"><span>${ms.length} นัด${review?' · มีอันดับทั้งสองทีม '+detailsCount+' นัด':''}</span>${downloads()}</div>
 ${!ms.length?empty('ไม่พบนัดที่ตรงกับเงื่อนไข ลองเปลี่ยนฤดูกาลหรือสนาม'):`<div class="card matchlist">${ms.slice(0,(page+1)*30).map((m,i)=>{
 const y=m.season||year
 return `<article class="game">
 <div class="stamp">${dayLabel(m.date)}<small>${time(m.utc)} · ${m.live?esc(m.clock)||'สด':labels[classify(m)]}</small></div>
 <div class="host"><small>${m.rank?.[0]?'#'+rank(m,0):''}</small> ${teamLink(m.home,y)}</div>
 <button data-match="${i}" aria-label="ดูรายละเอียด ${esc(m.home)} พบ ${esc(m.away)}">${digits(m.ft||m.live)}<small>${m.ht?'HT '+digits(m.ht):'รายละเอียด'}</small></button>
 <div class="visitor">${teamLink(m.away,y)} <small>${m.rank?.[1]?'#'+rank(m,1):''}</small></div>
 <div class="tag">${focus?(m.ft?form([result(m)]):'')+' '+venueNames[venue(m)]:m.neutral?'สนามกลาง':''}<a href="${url('h2h',code,y,m.home,m.away)}">H2H</a></div>
 ${m.stage||m.group?`<div class="stage">${esc([m.stage,m.group&&'กลุ่ม '+m.group].filter(Boolean).join(' · '))}</div>`:''}
 <div class="price-slot" data-summary="${i}"></div></article>`
 }).join('')}</div>${more(ms.length)}`}
 <p class="hint">เวลาไทย · แตะสกอร์เพื่อดูรายละเอียด · # คืออันดับก่อนแข่ง · เครื่องหมาย ✓ ระบุอันดับที่มีการบันทึกก่อนเริ่มแข่ง ส่วนอันดับอื่นคำนวณจากผลที่มีหรือวันที่จัดทำข้อมูลสำหรับนัดล่วงหน้า อาจต่างจากอันดับทางการ ช่องว่างหมายถึงไม่มีข้อมูล</p>`
}
function configure(l,ys,teams,hasTable,groups){
 const focus=route!=='league',vs=route==='h2h'
 const playerOpts=teams.map(t=>[t,t])
 const tabs=focus?[['past','ผลย้อนหลัง'],['next','โปรแกรมแข่ง']]:[...(hasTable?[['table',groups.length?'ตารางกลุ่ม':'ตารางคะแนน']]:[]),['past','ผลย้อนหลัง'],['next','โปรแกรมแข่ง']]
 return `<section class="card config"><div class="selectors">
 ${competitionPick()}
 ${pick('season','ฤดูกาล',ys.map(y=>[y,l.seasons[y].label]),year)}
 ${focus?pick('first',vs?'ทีมแรก':'ทีม',playerOpts,a):''}
 ${vs?'<button id="swap" aria-label="สลับทีม">⇄</button>'+pick('second','คู่แข่ง',playerOpts.filter(([t])=>t!==a),b):''}
 ${route==='team'?`<a class="compare" href="${url('h2h',code,year,a)}">เปรียบเทียบ H2H</a>`:''}
 </div><div class="tabs">${tabs.map(([k,t])=>btn('round',k,t,k===round)).join('')}</div>
 <div class="selectors fine">
 ${round==='table'&&groups.length?pick('pool','กลุ่ม',groups.map(g=>[g,'กลุ่ม '+g]),group):''}
 ${round==='table'||focus?venuePick():''}
 ${focus&&round==='past'?pick('last','ดูย้อนหลัง',[5,10,15,20,25,0].map(n=>[n,n?n+' นัด':'ทุกนัด']),limit)+(ys.length>1?pick('range','ขอบเขต',[['one','ฤดูกาลที่เลือก'],['all','ทุกฤดูกาลในรายการ']],full?'all':'one'):''):''}
 ${!vs?search(round==='table'?'ค้นหาทีม':'ค้นหาทีมหรือรอบแข่ง'):''}
 </div></section><section id="result" aria-live="polite"></section>`
}

function club(facts,l){
 if(!facts)return ''
 const f=facts,c=f.country||l.country
 return `<details class="card profile" open><summary><span>${center.badge(a,code)} <b>${esc(f.fullName||a)}</b></span><span>ข้อมูลสโมสร</span></summary>
 <div class="profile-body">${center.photo(a)}<dl>${[['เมือง / ประเทศ',[f.city,country[c]||c].filter(Boolean).join(' · ')],['ก่อตั้ง',f.founded],['สนามเหย้า',f.stadium],['ความจุสนาม',f.capacity?pretty(f.capacity)+' ที่นั่ง':''],['ที่อยู่สโมสร',f.clubAddress],['ที่อยู่สนาม',f.venueAddress]].filter(x=>x[1]).map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl></div>
 <a class="roster-link" href="${url('players',code,year,a)}">รายชื่อและสถิติผู้เล่น</a><p class="hint">ข้อมูลสโมสร${f.season?' ฤดูกาล '+esc(f.season):'จากชุดข้อมูลล่าสุด'} · สนามของแต่ละนัดอาจแตกต่างจากสนามเหย้า</p></details>`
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
   hero(combined?'ภาพรวมทั้ง 3 กีฬา':'ภาพรวม'+sports[sport],'เฉพาะรายการในศูนย์ลีก · เวลาไทย',[[all.length,'ทั้งหมด'],[all.filter(m=>classify(m)===1).length,'กำลังแข่ง'],[all.filter(m=>m.ft).length,'จบแล้ว']])
   center.overview(root,reports)
   root.querySelector('.today-head').insertAdjacentHTML('beforeend',combined?'<a class="compare" href="#overview">เฉพาะ'+sports[sport]+'</a>':'<a class="compare" href="#overview?scope=all">ภาพรวมทั้ง 3 กีฬา</a>')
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
  code=k||allKeys[sport]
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
   if(route==='players')return window.insights.page(target,games,map,a)
   return window.markets.page(target,games,map,route)
  }
  const focus=route!=='league',vs=route==='h2h',groups=uniq(games.filter(m=>!m.knockout).map(m=>m.group).filter(Boolean)).sort()
  const hasTable=!!(groups.length||l.kind==='League'&&games.some(m=>!m.knockout&&!m.dailyOnly))
  a=teams.includes(t)?t:teams[0]
  const last=games.filter(m=>m.ft&&(m.home===a||m.away===a)).at(-1)
  b=teams.includes(u)&&u!==a?u:last?(last.home===a?last.away:last.home):teams.find(v=>v!==a)
  round=options.get('view')==='next'?'next':!focus&&hasTable&&options.get('view')!=='past'?'table':games.some(m=>m.ft&&(!focus||[m.home,m.away].includes(a)&&(!vs||[m.home,m.away].includes(b))))||options.get('view')==='past'?'past':'next'
  group=groups.includes(options.get('group'))?options.get('group'):groups[0]||''
  const stored=formState.get(code)||{}
  limit=['0','5','10','15','20','25'].includes(options.get('n'))?options.get('n'):stored.n||'10'
  where=Object.hasOwn(venueNames,options.get('venue'))?options.get('venue'):stored.venue||'all'
  full=focus&&ys.length>1&&(options.get('years')==='all'||vs&&!options.has('years'))
  const n=games.filter(m=>m.ft).length
  hero(vs?'H2H · '+sports[sport]:focus?a:l.name,[focus?l.name:'',info(l),l.seasons[year].label].filter(Boolean).join(' · '),[[teams.length,'ทีมในรายการ'],[n,'จบแล้ว'],[games.length-n,'ยังไม่จบ']])
  nav()
  root.innerHTML=configure(l,ys,teams,hasTable,groups)
  if(route==='league')rbSnapshots.mount(root.querySelector('.config'),{sport,code,year,league:l,teams})
  if(l.partial||l.seasons[year].dailyAdded)$('#result').insertAdjacentHTML('beforebegin','<p class="scope cover-note">ข้อมูลจากรายการรายวัน · ครอบคลุมเฉพาะนัดที่บันทึกได้ อันดับคำนวณจากผลในลีกที่ยืนยันแล้ว ไม่นำนัดเพิ่มเติมที่รอตรวจสอบมาคิดคะแนน</p>')
  if(route==='team'&&Object.hasOwn(data.clubs||{},a))$('#result').insertAdjacentHTML('beforebegin',club(data.clubs[a],l))
  if(route==='team')window.rbClub.insert($('#result'),{sport,code,year,league:l,rows:games,team:a,clubs:data.clubs})
  function toHash(){
   formState.set(code,{n:limit,venue:where})
   const p=new URLSearchParams({view:round})
   if(focus&&ys.length>1)p.set('years',full?'all':'one')
   if(focus)p.set('n',limit)
   if(where!=='all')p.set('venue',where)
   if(group&&round==='table')p.set('group',group)
   return url(route,code,year,...(focus?[a,...(vs?[b]:[])]:[]))+'?'+p
  }
  history.replaceState(null,'',toHash())
  $('#comp').onchange=e=>location.hash=url(route,e.target.value)
  $('#season').onchange=e=>location.hash=url(route,code,e.target.value,...(focus?[a,...(vs?[b]:[])]:[]))
  if(focus)$('#first').onchange=e=>{a=e.target.value;location.hash=toHash()}
  if(vs){
   $('#second').onchange=e=>{b=e.target.value;location.hash=toHash()}
   $('#swap').onclick=()=>{[a,b]=[b,a];location.hash=toHash()}
  }
  root.querySelectorAll('[data-round]').forEach(el=>el.onclick=()=>{round=el.dataset.round;location.hash=toHash()})
  let source=games
  function update(){
   const q=lookup($('#find')?.value||''),check=m=>!q||lookup([m.home,m.away,m.stage].join(' ')).includes(q)
   const box=$('#result')
   if(round==='table'){
    box.innerHTML=ladder(games.filter(m=>!m.knockout&&(!group||m.group===group)),l,q)
   }else{
    const past=round==='past'
    let ms=source.filter(m=>!!m.ft===past&&check(m)&&(!focus||((m.home===a||m.away===a)&&(!vs||m.home===b||m.away===b)&&(where==='all'||where===venue(m)))))
    ms.sort((x,y)=>x.date.localeCompare(y.date)||(x.utc||'~').localeCompare(y.utc||'~'))
    if(past)ms.reverse()
    if(focus&&past&&+limit)ms=ms.slice(0,+limit)
    box.innerHTML=(focus&&past?`<p class="scope">ผลจากมุมมองของ <b>${esc(a)}</b> · ${full?'ทุกฤดูกาลที่มีข้อมูลในรายการนี้':esc(l.seasons[year].label)}</p>`:'')+matches(ms,l,focus,past)
    if(vs&&past){
     const holder=document.createElement('div')
     box.prepend(holder)
     window.rbCompare.render(holder,source,sport,a,b,{n:limit,venue:where})
    }
    if(focus&&past&&ms.length)window.rbTrends.mount(box.querySelector('#teamTrends'),ms,a,l,sport)
    center.history(box,ms,focus?a:'')
   }
   box.insertAdjacentHTML('beforeend',`<p class="hint">ชุดข้อมูล ${dayLabel(data.asOf)}${data.checked?' · ตรวจการเปลี่ยนแปลงล่าสุด '+dayLabel(data.checked)+' '+time(data.checked):''} · บางรายการอาจมีผลไม่ครบ</p>`)
   if($('#more'))$('#more').onclick=()=>{page++;update()}
  }
  for(const id of ['venue','last','pool','range']){
   const el=$('#'+id);if(!el)continue
   el.onchange=()=>{
    if(id==='venue')where=el.value
    if(id==='last')limit=el.value
    if(id==='pool')group=el.value
    if(id==='range'){full=el.value==='all';location.hash=toHash();return}
    page=0;history.replaceState(null,'',toHash());update()
   }
  }
  if($('#find'))$('#find').oninput=()=>{page=0;update()}
  if(full&&round==='past'){
   $('#result').innerHTML=empty('กำลังรวมผลจากทุกฤดูกาลในรายการนี้…')
   const list=await Promise.all(ys.map(y=>fetchYear(code,y)))
   if(ticket!==turn)return
   source=list.flatMap(r=>r.rows)
  }
  update()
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
 if(el.dataset.match!=null)showGame(visible[Number(el.dataset.match)],book.leagues[code])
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
