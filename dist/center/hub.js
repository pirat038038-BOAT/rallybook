;(()=>{
'use strict'
const root=$('#explore'), menu=$('#views'), links={day:'ผลรายวัน',catalog:'ลีกและถ้วย',league:'ตารางคะแนน',team:'รายทีม',h2h:'H2H',overview:'ภาพรวม',players:'ผู้เล่น',odds:'อัตราต่อรอง',saved:'ราคาที่บันทึก',quality:'ตรวจสอบข้อมูล',research:'วิเคราะห์ย้อนหลัง',archive:'คลังประวัติทั่วโลก',database:'ฐานข้อมูล'}
const kinds={League:'ลีก',Cup:'ถ้วย',Tournament:'ทัวร์นาเมนต์',Friendly:'กระชับมิตร'}, genders={Men:'ชาย',Women:'หญิง',Unknown:'ไม่ระบุ',Mixed:'ผสม'}
const regions={Unknown:'ไม่ระบุ',Europe:'ยุโรป',Asia:'เอเชีย','North America':'อเมริกาเหนือ','South America':'อเมริกาใต้',Oceania:'โอเชียเนีย',Africa:'แอฟริกา',World:'โลก',Americas:'อเมริกา',ASEAN:'อาเซียน','Europe / Asia':'ยุโรป / เอเชีย'}
Object.assign(country,{Unknown:'ไม่ระบุประเทศ','USA / Canada':'สหรัฐฯ / แคนาดา',Canada:'แคนาดา',Mexico:'เม็กซิโก',Netherlands:'เนเธอร์แลนด์',China:'จีน',Portugal:'โปรตุเกส',Korea:'เกาหลี',Argentina:'อาร์เจนตินา',Belgium:'เบลเยียม',Turkey:'ตุรกี',Scotland:'สกอตแลนด์',Indonesia:'อินโดนีเซีย',Vietnam:'เวียดนาม','South Korea':'เกาหลีใต้',World:'นานาชาติ',Malaysia:'มาเลเซีย'})
const venueNames={all:'ทุกสนาม',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง'}
const uniq=a=>[...new Set(a.filter(Boolean))]
const encode=x=>encodeURIComponent(x), decode=x=>{try{return decodeURIComponent(x)}catch{return ''}}
const url=(...args)=>'#'+args.map(encode).join('/')
const loc=l=>country[l.country]||l.country, info=l=>[loc(l),kinds[l.kind],genders[l.gender],l.kind==='League'&&l.level&&l.level!=='-'?'ระดับ '+l.level:''].filter(Boolean).join(' · ')
const years=l=>Object.keys(l.seasons).sort((a,b)=>l.seasons[b].first.localeCompare(l.seasons[a].first))
const dayLabel=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
const opt=(pairs,v)=>pairs.map(([k,t])=>`<option value="${esc(k)}" ${String(k)===String(v)?'selected':''}>${esc(t)}</option>`).join('')
const pick=(id,title,pairs,v)=>`<label>${title}<select id="${id}">${opt(pairs,v)}</select></label>`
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
 menu.innerHTML=Object.entries(links).filter(([k])=>!['overview','quality','saved','archive'].includes(k)).map(([k,t])=>`<a href="${k==='day'?'#':['catalog','database'].includes(k)?url(k):url(k,...(code?[code,year,...(!['team','h2h','players','research'].includes(k)||!a?[]:[a,...(k==='h2h'&&b?[b]:[])])]:[]))}" ${route===k?'aria-current="page"':''}>${t}</a>`).join('')
 const active=menu.querySelector('[aria-current]')
 if(active)menu.scrollLeft=Math.max(0,active.offsetLeft-menu.offsetLeft-(menu.clientWidth-active.offsetWidth)/2)
}
const downloads=()=>'<div class="exports"><button data-out="csv">CSV</button><button data-out="xlsx">Excel</button></div>'
const more=(n,size=30)=>n>(page+1)*size?`<button id="more">แสดงเพิ่ม · เหลือ ${pretty(n-(page+1)*size)} รายการ</button>`:''

function inventory(){
 const entries=Object.entries(book.leagues).flatMap(([id,l])=>years(l).map(y=>{
  const row=l.seasons[y]
  return {id,l,y,row,key:lookup([l.name,id,row.label,loc(l),l.country,...row.teams].join(' '))}
 }))
 entries.sort((a,b)=>Number(!!a.l.partial)-Number(!!b.l.partial)||b.row.last.localeCompare(a.row.last)||a.l.name.localeCompare(b.l.name))
 const countries=uniq(entries.map(x=>x.l.country)).map(v=>[v,country[v]||v]).sort((a,b)=>a[1].localeCompare(b[1],'th'))
 const fields=[['total','ทุกนัด','league'],['played','ผลจบ','league'],['ranked','มีอันดับทั้งคู่','league'],['rosters','รายชื่อผู้เล่น','players'],['stats','สถิติ','research'],['timelines','เหตุการณ์','league'],['priced','ราคา','odds'],['timed','ราคาแบบมีเวลา','odds']]
 const params=new URLSearchParams(location.hash.split('?')[1])
 hero('ฐานข้อมูล'+sports[sport],'เลือกชื่อรายการเพื่อดูตารางคะแนน หรือเลือกจำนวนเพื่อเปิดหัวข้อที่เกี่ยวข้อง',[[countries.length,'ประเทศ / เขต'],[Object.keys(book.leagues).length,'รายการ'],[entries.length,'ฤดูกาล']])
 root.innerHTML=`<section class="card directory"><div class="selectors">
 ${search('ค้นหาทีม รายการ หรือฤดูกาล')}
 ${pick('nation','ประเทศ / เขต',[['','ทุกประเทศ'],...countries],params.get('nation'))}
 ${pick('gender','ทีม',[['','ทุกประเภท'],...Object.entries(genders)],params.get('gender'))}
 ${pick('kind','ประเภท',[['','ทุกรายการ'],...Object.entries(kinds)],params.get('kind'))}
 ${pick('has','หัวข้อที่มีข้อมูล',[['','ทั้งหมด'],...fields.slice(1).map(([id,title])=>[id,title])],params.get('has'))}
 </div></section><div id="found"></div>`
 $('#find').value=params.get('q')||''
 function draw(){
  const p=new URLSearchParams(),q=lookup($('#find').value)
  for(const id of ['nation','gender','kind','has'])if($('#'+id).value)p.set(id,$('#'+id).value)
  if(q)p.set('q',$('#find').value)
  history.replaceState(history.state,'','#database'+(p.size?'?'+p:''))
  const list=entries.filter(({key,l,row})=>(!q||key.includes(q))&&(!p.has('nation')||p.get('nation')===l.country)&&(!p.has('gender')||p.get('gender')===l.gender)&&(!p.has('kind')||p.get('kind')===l.kind)&&(!p.has('has')||row[p.get('has')]>0))
  saved=[['รหัส','ประเทศ','รายการ','ทีม','ฤดูกาล',...fields.map(x=>x[1])],...list.map(({id,l,row})=>[id,loc(l),l.name,genders[l.gender],row.label,...fields.map(([f])=>row[f])])]
  $('#found').innerHTML=`<div class="meta"><span>${pretty(list.length)} ชุดข้อมูล · ${pretty(list.reduce((n,x)=>n+x.row.total,0))} นัด</span>${downloads()}</div>
  <p class="hint">ยอดตามรอบจัดทำฐานข้อมูล · หน่วยเป็นนัด · นัดเดียวอาจมีข้อมูลหลายหัวข้อ · เครื่องหมาย — หมายถึงยังไม่มีข้อมูลยืนยัน</p>
  <div class="rb-index">${list.slice(0,(page+1)*30).map(({id,l,y,row})=>{
   const team=q&&row.teams.find(t=>lookup(t).includes(q))
   return `<article class="card">
    <div><small>${esc([info(l),row.label,l.partial?'ข้อมูลบางส่วน':''].filter(Boolean).join(' · '))}</small>
    <h3><a href="${url('league',id,y)}">${center.badge(id,id)}${esc(l.name)} ›</a></h3>
    <div class="rb-tree"><a href="${url('team',id,y,...(team?[team]:[]))}">${team?esc(team):row.teams.length+' ทีม'}</a><a href="${url('league',id,y)}?view=next">โปรแกรม</a><a href="${url('h2h',id,y)}">H2H</a><a href="${url('quality',id,y)}">ตรวจข้อมูล</a></div></div>
    <div class="rb-counts">${fields.map(([field,title,view])=>{
     const n=row[field]
     return n?`<a href="${url(view,id,y)}${view==='league'?'?view=past':''}"><small>${title}</small><b>${pretty(n)}</b></a>`:`<span><small>${title}</small><b>—</b></span>`
    }).join('')}</div></article>`
  }).join('')}</div>${list.length?more(list.length):empty('ไม่พบรายการ ลองเลือกประเทศหรือหัวข้ออื่น')}`
  if($('#more'))$('#more').onclick=()=>{page++;draw()}
 }
 $('#find').oninput=()=>{page=0;draw()}
 for(const el of root.querySelectorAll('select'))el.onchange=()=>{page=0;draw()}
 draw()
}

function directory(){
 const active=Object.values(book.leagues)
 const index=book.registry.map(r=>{
  const l=book.leagues[r.code],teams=l?uniq(Object.values(l.seasons).flatMap(s=>s.teams)):[]
  return {...r,teams,key:lookup([r.name,r.id,r.code,r.country,loc(r),regions[r.continent],...teams].join(' '))}
 })
 hero('ลีกและถ้วย'+sports[sport],'เลือกประเทศ รายการแข่งขัน หรือค้นหาชื่อทีม',[[index.length,'ในทำเนียบ'],[active.length,'มีข้อมูลแข่ง'],[active.reduce((n,l)=>n+years(l).length,0),'ฤดูกาล']])
 root.innerHTML=`<section class="card directory">
 <div class="selectors">${search('ค้นหาลีก ประเทศ ทีม หรือรหัส')}
 ${pick('connected','ข้อมูล',[['yes','มีข้อมูลแข่ง'],['extra','รายการจากข้อมูลรายวัน'],['linked','เชื่อมทะเบียนเดิมแล้ว'],['all','ทั้งหมดในทำเนียบ'],['no','ยังไม่มีผลแข่ง']])}
 ${pick('region','ภูมิภาค',[['','ทุกภูมิภาค'],...uniq(index.map(r=>r.continent)).map(k=>[k,regions[k]||k])])}
 ${pick('nation','ประเทศ / เขต',[['','ทุกประเทศ']])}
 ${pick('type','ประเภท',[['','ทุกประเภท'],...Object.entries(kinds)])}
 ${pick('gender','ทีม',[['','ทั้งหมด'],...Object.entries(genders)])}</div>
 </section><div id="found"></div>`
 const prior=window.history.state?.directory||{}
 for(const id of ['region','connected','type','gender','find'])if(prior[id])$('#'+id).value=prior[id]
 let nation=prior.nation
 function update(){
  const v=id=>$('#'+id).value
  const region=v('region'),status=v('connected'),inRegion=index.filter(r=>(!region||region===r.continent)&&(status==='extra'?!!book.leagues[r.code]?.partial:status==='linked'?!!r.code&&r.id!==r.code:status==='all'||!!r.code===(status==='yes')))
  const countries=uniq(inRegion.map(r=>r.country)).map(k=>[k,country[k]||k]).sort((x,y)=>x[1].localeCompare(y[1],'th'))
  $('#nation').innerHTML=opt([['','ทุกประเทศ'],...countries],nation||v('nation'))
  nation=''
  history.replaceState({...history.state,directory:Object.fromEntries(['region','connected','type','gender','find','nation'].map(id=>[id,v(id)]))},'',location.href)
  const q=lookup(v('find')),list=inRegion.filter(r=>(!q||r.key.includes(q))&&(!v('nation')||v('nation')===r.country)&&(!v('type')||r.kind===v('type'))&&(!v('gender')||r.gender===v('gender')))
  saved=[['รหัส','รายการ','ภูมิภาค','ประเทศ','ประเภท','ทีม','ระดับ','มีข้อมูลแข่ง'],...list.map(r=>[r.id,r.name,r.continent,loc(r),kinds[r.kind],genders[r.gender],r.level,r.code?'มี':'ยังไม่มี'])]
  $('#found').innerHTML=`<div class="meta"><span>${pretty(list.length)} รายการ · ${list.filter(r=>r.code).length} เปิดดูผลได้</span>${downloads()}</div>
  <div class="leaguegrid">${list.slice(0,(page+1)*30).map(r=>{
   const l=book.leagues[r.code],t=l&&q&&r.teams.find(t=>lookup(t).includes(q)),y=t&&years(l).find(y=>l.seasons[y].teams.includes(t))
   const tag=l?'a':'div'
   return `<${tag} class="card entry" ${l?'href="'+(t?url('team',r.code,y,t):url('league',r.code))+'"':''}><span class="glyph">${r.code&&center.hasMark(r.code)?center.badge(r.code,r.code):ball(sport)}</span><div><small>${esc(info(r))}</small><strong>${esc(r.name)}</strong><span>${l?(t?'ดูทีม '+esc(t):(l.partial?'รายวัน · ข้อมูลบางส่วน · ':years(l).length+' ฤดูกาล · ')+esc(l.seasons[years(l)[0]].label)):'เฉพาะรายชื่อ · ยังไม่มีข้อมูลแข่ง'}</span></div>${l?'<b>›</b>':''}</${tag}>`
  }).join('')}</div>${list.length?more(list.length):empty('ไม่พบรายการ ลองเปลี่ยนตัวกรองหรือเลือกทั้งหมดในทำเนียบ')}`
  if($('#more'))$('#more').onclick=()=>{page++;update()}
 }
 $('#find').oninput=()=>{page=0;update()}
 root.querySelectorAll('select').forEach(el=>el.onchange=()=>{page=0;update()})
 update()
}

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
const venue=m=>m.neutral?'neutral':side(m)?'away':'home'
const rank=(m,i)=>{
 const proof=m.rankSource?.[i]
 if(!proof)return Number(m.rank?.[i])||'–'
 return '<span class="rb-witness" title="'+esc([proof.provider,proof.scope,dayLabel(proof.checkedAt),time(proof.checkedAt)].filter(Boolean).join(' · '))+'">'+Number(m.rank[i])+' ✓</span>'
}
function historyStats(ms){
 if(!ms.length)return ''
 const forms=ms.map(result),w=forms.filter(x=>x==='W').length,d=forms.filter(x=>x==='D').length
 const total=i=>ms.reduce((n,m)=>n+m.ft[(side(m)+i)%2],0)
 const ranks=ms.filter(m=>m.rank?.[side(m)]).reverse()
 let chart=''
 if(ranks.length>1){
  const v=ranks.map(m=>m.rank[side(m)]),max=Math.max(...v,2)
  const pts=v.map((n,i)=>[8+i*584/(v.length-1),10+(n-1)*72/(max-1)])
  chart=`<div class="card chart"><div class="meta"><strong>อันดับก่อนแข่ง · ${esc(a)}</strong><span>${v.length} นัดที่มีอันดับ</span></div>
  <svg role="img" aria-label="อันดับก่อนแข่งจากเก่าไปใหม่ อันดับหนึ่งอยู่บนสุด" viewBox="0 0 600 92" preserveAspectRatio="none"><path d="M8 10 H592 M8 46 H592 M8 82 H592"/><polyline points="${pts.join(' ')}"/>${pts.map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="${v.length>60?1:3}"><title>${esc(dayLabel(ranks[i].date))} · #${v[i]}</title></circle>`).join('')}</svg>
  <div class="meta"><span>${dayLabel(ranks[0].date)} · #${v[0]}</span><span>${dayLabel(ranks.at(-1).date)} · #${v.at(-1)}</span></div></div>`
 }
 return `<div class="metrics">${[[w,'ชนะ'],[d,'เสมอ'],[ms.length-w-d,'แพ้'],[(w/ms.length*100).toFixed(1)+'%','อัตราชนะ'],[total(0)+' / '+total(1),tallyLabel+'ได้ / เสีย']].map(([v,t])=>`<div><small>${t}</small><strong>${v}</strong></div>`).join('')}</div>${chart}`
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
 ${pick('comp','รายการแข่งขัน',Object.entries(book.leagues).map(([k,r])=>[k,r.name+' · '+loc(r)+' · '+(genders[r.gender]||'ไม่ระบุ')]),code)}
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
 const [parts,params]=location.hash.slice(1).split('?'),[tab,k,y,t,u]=parts.split('/').map(decode)
 const options=new URLSearchParams(params)
 route=tab==='tool'?'tool':Object.hasOwn(links,tab)?tab:'day'
 page=0
 nav()
 root.hidden=route==='day';$('#daily').hidden=!root.hidden
 if(route==='day'){if(location.hash)history.replaceState(null,'',link());if(ticket>1||!rows.length&&serial===0)load();return}
 serial++
 root.innerHTML=empty('กำลังโหลด'+links[route]+'…')
 $('#summary').innerHTML='';$('h1').textContent=links[route];$('#sub').textContent=sports[sport]
 try{
  if(route==='tool')return rbWorkspace.drawTool(k)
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
   showDailyTotal(reports[0][1])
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
  if(route==='catalog')return directory()
  if(route==='database')return inventory()
  if(k&&!Object.hasOwn(book.leagues,k)){root.innerHTML=empty('ไม่พบรายการนี้ในกีฬาที่เลือก · <a href="#catalog">ค้นหารายการ</a>');return}
  code=k||allKeys[sport]
  const l=book.leagues[code],ys=years(l)
  year=ys.includes(y)?y:ys.find(id=>l.seasons[id].first<=day&&l.seasons[id].last>=day)||ys.find(id=>l.seasons[id].first<=day)||ys[0]
  const data=await fetchYear(code,year)
  if(ticket!==turn)return
  const games=data.rows,teams=uniq(games.flatMap(m=>[m.home,m.away])).sort((x,y)=>x.localeCompare(y))
  if(['players','odds','saved','quality','research'].includes(route)){
   const played=games.filter(m=>m.ft).length
   hero(links[route]+' · '+sports[sport],route==='saved'?'รายการส่วนตัวในเบราว์เซอร์นี้':l.name+' · '+l.seasons[year].label,route==='saved'?[]:[[teams.length,'ทีม'],[games.length,'นัด'],[played,'จบแล้ว']])
   a=teams.includes(t)?t:'';b='';nav()
   const form=route==='saved'?'':`<section class="card config"><div class="selectors">
    ${pick('comp','รายการแข่งขัน',Object.entries(book.leagues).map(([k,r])=>[k,r.name+' · '+loc(r)+' · '+(genders[r.gender]||'ไม่ระบุ')]),code)}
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
  const hasTable=!!(groups.length||l.kind==='League'&&games.some(m=>!m.knockout))
  a=teams.includes(t)?t:teams[0]
  const last=games.filter(m=>m.ft&&(m.home===a||m.away===a)).at(-1)
  b=teams.includes(u)&&u!==a?u:last?(last.home===a?last.away:last.home):teams.find(v=>v!==a)
  round=options.get('view')==='next'?'next':!focus&&hasTable&&options.get('view')!=='past'?'table':games.some(m=>m.ft)||options.get('view')==='past'?'past':'next'
  group=groups.includes(options.get('group'))?options.get('group'):groups[0]||''
  const stored=formState.get(code)||{}
  limit=['0','5','10','15','20','25'].includes(options.get('n'))?options.get('n'):stored.n||'10'
  where=Object.hasOwn(venueNames,options.get('venue'))?options.get('venue'):stored.venue||'all'
  full=focus&&ys.length>1&&(options.get('years')==='all'||vs&&!options.has('years'))
  const n=games.filter(m=>m.ft).length
  hero(vs?'H2H · '+sports[sport]:focus?a:l.name,[focus?l.name:'',info(l),l.seasons[year].label].filter(Boolean).join(' · '),[[teams.length,'ทีมในรายการ'],[n,'จบแล้ว'],[games.length-n,'ยังไม่จบ']])
  nav()
  root.innerHTML=configure(l,ys,teams,hasTable,groups)
  if(l.partial)$('#result').insertAdjacentHTML('beforebegin','<p class="scope cover-note">ข้อมูลจากรายการรายวัน · ครอบคลุมเฉพาะนัดที่บันทึกได้ อันดับและสถิติเป็นค่าคำนวณจากนัดเหล่านี้</p>')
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
})()
