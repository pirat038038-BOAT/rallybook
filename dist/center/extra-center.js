// A fixture keeps the provider's two sides. Only verified home/away matches use venue filters.
;(()=>{
'use strict'
const sports=[["futsal","FS","ฟุตซอล","Futsal"],["snooker","SN","สนุกเกอร์","Snooker"],["chess","CH","หมากรุก","Chess"],["mma","MMA","MMA","Mixed Martial Arts"],["boxing","BOX","มวยสากล","Boxing"],["muaythai","MT","มวยไทย","Muay Thai"],["handball","HB","แฮนด์บอล","Handball"],["rugby","RG","รักบี้","Rugby"],["cricket","CR","คริกเก็ต","Cricket"]]
const $=id=>document.getElementById(id)
const esc=t=>String(t??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const norm=t=>String(t??'').normalize('NFKC').toLowerCase().trim()
const amount=n=>Number(n).toLocaleString('en')
const valid=s=>/^(?:19|20)\d\d-\d\d-\d\d$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s
const today=()=>new Date(Date.now()+25200000).toISOString().slice(0,10)
const shift=(d,n)=>new Date(Date.parse(d)+86400000*n).toISOString().slice(0,10)
const formatter=o=>new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',...o})
const df=formatter({day:'numeric',month:'short',year:'numeric'}),tf=formatter({hour:'2-digit',minute:'2-digit'}),wf=formatter({weekday:'short'})
const when=t=>t?df.format(new Date(t))+' '+tf.format(new Date(t))+' น.':'—'
const icon=s=>`<svg viewBox="0 0 32 32" aria-hidden="true"><use href="/center/sport-icons.svg#${s}"/></svg>`
const params=new URLSearchParams(location.search)
const [sport,code,title]=sports.find(([s,c])=>[s,norm(c)].includes(norm(params.get('sport'))))||sports[0]
$('research-player-link').href='/research-player.html?sport='+sport
$('research-player-link').title='วิจัยนักกีฬาและทีม · '+title
const combat=['MMA','BOX','MT'].includes(code),teamSport=['FS','RG','HB','CR'].includes(code)
const noun=teamSport?'ทีม':combat?'นักสู้':'ผู้เล่น'
const labels={day:'รายวัน',overview:'ภาพรวม',catalog:'ลีกและรายการ',next:'ล่วงหน้า',archive:'ย้อนหลัง',standings:'ตารางคะแนน',league:'ฟอร์ม',team:teamSport?'ทีม':'ประวัติ',players:'นักกีฬา',h2h:'H2H',odds:'ราคา',saved:'ติดตาม',quality:'ข้อมูล'}
const status={completed:'จบแล้ว',scheduled:'รอแข่ง',live:'กำลังแข่ง ณ เวลาตรวจ',unconfirmed:'รอยืนยัน',cancelled:'ยกเลิก',postponed:'เลื่อนแข่ง'}
const genders={men:'ชาย',women:'หญิง',mixed:'ผสม',male:'ชาย',female:'หญิง'}
const role=m=>genders[norm(m.gender)]||''
const active=b=>b?' aria-current="page"':''
const year=m=>String(m.season||m.date.slice(0,4))
const country=m=>m.country||'World'
const league=m=>JSON.stringify([country(m),m.competition])
const stamp=m=>m.start?Date.parse(m.start):Date.parse(m.date+'T12:00:00+07:00')
const ended=m=>m.status==='completed'
const upcoming=m=>m.status==='scheduled'&&(m.start?stamp(m)>Date.now():m.date>=today())
const state=m=>m.status==='scheduled'&&!upcoming(m)||m.status==='live'&&Date.now()-Date.parse(m.checkedAt)>4*3600000?'unconfirmed':m.status
const eligible=m=>ended(m)&&['a','b','draw'].includes(m.winner)
const people=rows=>[...new Set(rows.flatMap(m=>[m.a,m.b]))].sort()
const group=(rows,fn)=>{const map=new Map();for(const m of rows){const k=fn(m);if(!map.has(k))map.set(k,[]);map.get(k).push(m)}return map}
const count=(rows,fn)=>rows.filter(fn).length
const storage='rb.follow.'+code
let saved=new Set()
try{saved=new Set(JSON.parse(localStorage.getItem(storage)||'[]'))}catch{}
let rows=[],games=new Map(),leagues=new Map(),view='day',day=today(),opt={},exportRows=[],page=1,loaded=false
function path(tab,changes={}){
 const p=new URLSearchParams()
 for(const k of ['c','l','y','g','q','a','b','n','venue','status','game','book','bucket','market','stage','from','to','club','who','table','ab']){
  const v=Object.hasOwn(changes,k)?changes[k]:['c','l','y','g','q'].includes(k)||(['a','b','n','venue'].includes(k)&&['team','h2h','league'].includes(tab))||k==='status'&&tab==='day'||k==='ab'&&tab===view||(tab===view&&({players:['club','who'],odds:['book','market','bucket','stage','from','to'],standings:['table']})[tab]?.includes(k))?opt[k]:''
  if(v)p.set(k,v)
 }
 return '#'+tab+(p.size?'?'+p:'')
}
const link=(tab,changes,label,cls='')=>`<a href="${esc(path(tab,changes))}" class="${cls}">${esc(label)}</a>`
const sportUrl=(c,d)=>'/sports-center.html?sport='+c+'&day='+d
const dayUrl=d=>sportUrl(code,d)+path('day',{status:''})
const teamLink=(name,winner=false)=>link('team',{a:name,b:'',q:'',venue:''},name,winner?'winner':'')
const duel=m=>link('h2h',{a:m.a,b:m.b,q:'',venue:''},'H2H')
const leagueLink=m=>link('overview',{l:league(m),c:country(m),q:'',a:'',b:''},m.competition)
function move(tab,values,replace=false){
 const hash=path(tab,values)
 history[replace?'replaceState':'pushState'](null,'',hash)
 render()
}
function chooseDate(s){
 if(!valid(s))return
 history.pushState(null,'',dayUrl(s))
 render()
}
function filterText(m){return norm([m.a,m.b,m.competition,country(m),m.stage,m.round,m.division,m.venue,m.provider,m.lineups?.flat().join(' '),m.substitutes?.flat().join(' ')].join(' '))}
function filtered(ignoreSearch=false){
 const words=norm(opt.q).split(/\s+/).filter(Boolean)
 return rows.filter(m=>(!opt.c||opt.c===country(m))&&(!opt.l||opt.l===league(m))&&(!opt.y||opt.y===year(m))&&(!opt.g||opt.g===role(m))&&(ignoreSearch||!words.length||words.every(t=>m.text.includes(t))))
}
function tree(){
 const q=norm($('lookup').value),byCountry=new Map()
 for(const [key,ms] of leagues){
  const m=ms[0],c=country(m)
  if(q&&!norm(c+' '+m.competition).includes(q))continue
  if(!byCountry.has(c))byCountry.set(c,[])
  byCountry.get(c).push([key,m.competition,ms.length])
 }
 const clear={q:'',g:'',y:'',l:'',a:'',b:'',status:''}
 const other=['day','next','archive','league','catalog','quality','odds','standings','players'].includes(view)?view:'overview'
 $('tree').innerHTML=`<a href="${path(other,{...clear,c:''})}"${active(!opt.c)}>ทุกรายการ <small>${amount(leagues.size)}</small></a>`+
 [...byCountry].sort(([a],[b])=>a.localeCompare(b)).map(([c,items])=>
 `<details ${q||opt.c===c||byCountry.size===1?'open':''}><summary>${esc(c)} <small>${items.length}</small></summary>
 ${link(other,{...clear,c},'ทั้งหมดใน '+c)}
 ${items.sort((a,b)=>a[1].localeCompare(b[1])).map(([key,label,n])=>`<a href="${esc(path(['standings','players','odds'].includes(view)?view:'overview',{...clear,c,l:key,who:'',club:'',table:''}))}"${active(opt.l===key)}>${esc(label)} <small>${amount(n)}</small></a>`).join('')}</details>`).join('')+
 (!byCountry.size?'<small>ไม่พบรายการ</small>':'')
}
function options(values,current){return values.map(v=>{const [k,l]=Array.isArray(v)?v:[v,v];return `<option value="${esc(k)}"${String(k)===current?' selected':''}>${esc(l)}</option>`}).join('')}
function seasonFilters(){
 const ms=rows.filter(m=>(!opt.c||country(m)===opt.c)&&(!opt.l||league(m)===opt.l))
 const seasons=[...new Set(ms.map(year))].sort().reverse()
 const gs=[...new Set(ms.map(role).filter(Boolean))]
 $('season').innerHTML=options([['','ทุกฤดูกาล / ปี'],...seasons],opt.y)
 $('gender').innerHTML=options([['','ทุกประเภท'],...gs],opt.g)
 $('gender').hidden=!gs.length
 const tags=[opt.c&&link(view,{c:'',l:'',g:'',y:''},opt.c+' ×','chip'),opt.l&&link(view,{l:'',y:'',g:''},(leagues.get(opt.l)?.[0].competition||'รายการ')+' ×','chip')]
 $('chips').innerHTML=tags.filter(Boolean).join('')
}
function focusTab(id){
 const bar=$(id),item=bar.querySelector('[aria-current]')
 if(item)bar.scrollLeft+=item.getBoundingClientRect().left-bar.getBoundingClientRect().left-(bar.clientWidth-item.offsetWidth)/2
}
function header(ms){
 document.title=title+' · '+labels[view]+' | Rallybook'
 $('switch').innerHTML=sports.map(([s,c,label])=>`<a href="${sportUrl(c,day)}#day"${active(c===code)}>${icon(s)}${label}</a>`).join('')
 $('title').innerHTML=icon(sport)+title+' · '+labels[view]
 $('scope').textContent=[opt.c,leagues.get(opt.l)?.[0].competition,opt.y,opt.g].filter(Boolean).join(' · ')||'ทุกรายการในคลัง · เวลาไทย'
 $('metrics').innerHTML=[['catalog',group(ms,league).size,'รายการ'],['archive',count(ms,ended),'ผลจบ'],['next',count(ms,upcoming),'ล่วงหน้า']].map(([k,n,t])=>`<a href="${esc(path(k))}"><strong>${amount(n)}</strong>${t}</a>`).join('')
 $('tabs').innerHTML=Object.entries(labels).map(([k,t])=>`<a href="${esc(path(k))}"${active(k===view)}>${t}</a>`).join('')
 window.rbNavigator?.update({sport:code,view,day})
 focusTab('switch');focusTab('tabs')
}
function calendar(ms){
 const days=group(ms,m=>m.date)
 const strip=Array.from({length:7},(_,i)=>{
  const d=shift(day,i-3)
  return `<a data-date="${d}" href="${esc(dayUrl(d))}"${active(d===day)}>${d===today()?'วันนี้':wf.format(new Date(d))}<b>${Number(d.slice(-2))}</b><small>${days.get(d)?.length||'–'}</small></a>`
 }).join('')
 return `<section id="cal"><div class="time-row"><button data-date="${shift(day,-7)}" aria-label="สัปดาห์ก่อน">‹</button><input aria-label="เลือกวันที่" id="pick" type="date" value="${day}"><button data-date="${today()}">วันนี้</button><button data-date="${shift(day,7)}" aria-label="สัปดาห์ถัดไป">›</button></div><div class="week">${strip}</div></section>
 <div class="line">${[['','ทั้งหมด'],['live','กำลังแข่ง'],['scheduled','ยังไม่แข่ง'],['completed','จบแล้ว'],['other','อื่น ๆ']].map(([k,v])=>link('day',{status:k},v,(opt.status||'')===k?'active':'')).join('')}</div>`
}
function nearest(ms){
 const ds=[...new Set(ms.map(m=>m.date))].sort(),p=ds.filter(d=>d<day).pop(),n=ds.find(d=>d>day)
 return `<div class="hint"><b>ยังไม่มีข้อมูลตรงกับวันที่หรือตัวกรองนี้</b><div class="line">${[p,n].filter(Boolean).map(d=>`<a data-date="${d}" href="${esc(dayUrl(d))}">${d<day?'‹ ':''}${df.format(new Date(d))}${d>day?' ›':''}</a>`).join('')}</div>${link('archive',{},'ดูผลย้อนหลัง')} · ${link('next',{},'ดูโปรแกรมล่วงหน้า')}</div>`
}


const resultName=m=>m.winner==='a'?m.a:m.winner==='b'?m.b:m.winner==='draw'?'เสมอ':m.winner==='nc'?'ไม่มีผลตัดสิน':'ยังไม่ระบุ'
const point=v=>code==='CH'&&Number(v)===.5?'½':String(v)
const clock=m=>m.start?(m.timeBasis==='event'?'เริ่มรายการ ':code==='CH'?'เริ่มรอบ ':'')+tf.format(new Date(m.start)):'วันตามผู้จัด'
const score=m=>Array.isArray(m.score)&&m.score.every(x=>x!=null&&x!=='')?m.score.map(point).join(' – '):
 ended(m)?({a:'A ชนะ',b:'B ชนะ',draw:'เสมอ',nc:'NC'})[m.winner]||'จบแล้ว':'VS'
const badge=v=>v?`<span class="badge ${v}">${v}</span>`:''
const outcome=(m,a)=>!eligible(m)?'':m.winner==='draw'?'D':m[m.winner]===a?'W':'L'
function eloBadge(m,k){
 const value=Number(m.stats?.Elo?.[k==='a'?0:1])
 return code==='CH'&&Number.isInteger(value)&&value>100?` <small>Elo ${value}</small>`:''
}
function profileLink(player,team=''){
 const query=new URLSearchParams({hub:'athletes',sport:code,player})
 if(team)query.set('team',team)
 return `<a href="/sports-center.html?${esc(query)}">โปรไฟล์และสถิติรายปี · ${esc(player)} →</a>`
}
const sideLink=(m,k)=>`<a href="${esc(path('team',{a:m[k],b:'',q:'',venue:''}))}" class="${m.winner===k?'winner':''}"><span class="side">${k.toUpperCase()}</span> ${['day','next','overview'].includes(view)?window.rbPositions?.badge(code,m,k==='a'?0:1)||'':''}${esc(m[k])}${eloBadge(m,k)}</a>`
const pair=(m,button=true)=>`<div class="pair">${sideLink(m,'a')}
 <${button?'button':'div'} class="score" data-open="${esc(m.id)}">${esc(score(m))}<small>${esc(combat?m.method||m.division:code==='SN'?'เฟรม':code==='CH'?'ขาว – ดำ':code==='CR'?'รัน':m.round)}</small></${button?'button':'div'}>
 ${sideLink(m,'b')}</div>`
const pin=m=>`<button data-pin="${esc(m.id)}" class="${saved.has(m.id)?'saved':''}" aria-pressed="${saved.has(m.id)}" aria-label="ติดตามการแข่งขัน">${saved.has(m.id)?'★':'☆'}</button>`
function game(m,perspective,prices=true){
 return `<article class="game"><time>${df.format(new Date(m.date))}<small>${clock(m)} · ${status[state(m)]}</small></time>
 ${pair(m)}<div class="actions">${perspective?badge(outcome(m,perspective)):''}${duel(m)}${pin(m)}</div></article>${prices?preview(m):''}`
}
function blocks(ms,a){
 let previous='',str=''
 for(const m of ms){
  const k=league(m)+(combat?m.stage:'')
  if(k!==previous){
   str+=(previous?'</section>':'')+`<section class="group"><h3><span>${leagueLink(m)}${combat&&m.stage?' · '+esc(m.stage):''}</span><small>${esc(country(m))}</small></h3>`
   previous=k
  }
  str+=game(m,a)
 }
 return str+(str?'</section>':'')
}
function sheet(headers,body){
 return `<section class="sheet scroll"><table><thead><tr>${headers.map(h=>'<th>'+esc(h)+'</th>').join('')}</tr></thead><tbody>${body.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></section>`
}
const exportsFor=ms=>[['กีฬา','วันที่','เวลาไทย / ประเภทเวลา','ประเทศ','รายการ','ฤดูกาล','รอบ','ฝ่าย A','ฝ่าย B','สกอร์','สถานะ','ผู้ชนะ / ผล','วิธี','สถานที่','ผู้ให้ข้อมูล','เวลาตรวจ','แหล่งข้อมูล','ID','ตลาดราคา A/B','ราคา A','ราคาเสมอ (X)','ราคา B','ผู้ให้ราคา','ช่วงราคา','เวลาเปิดจริง UTC','เวลาปิดจริง UTC','เวลาเปลี่ยนราคา UTC','ตรวจพบราคา UTC','ที่มาราคา','อันดับล่าสุด A','อันดับล่าสุด B','ที่มาอันดับ A','ที่มาอันดับ B'],
 ...ms.map(m=>[title,m.date,clock(m),country(m),m.competition,year(m),m.round,m.a,m.b,score(m),status[state(m)],ended(m)?resultName(m):'',m.method,m.venue,m.provider,m.checkedAt,m.source,m.id,...abExport(m),...[0,1].map(i=>window.rbPositions?.lookup(code,m,i)?.[0]),...[0,1].map(i=>window.rbPositions?.describe(window.rbPositions.lookup(code,m,i)))])]
function statBoxes(items){
 return '<div class="summary">'+items.map(([t,v])=>`<div>${t}<b>${esc(v)}</b></div>`).join('')+'</div>'
}
const selector=(k,label,values,current,wide=false)=>`<label class="${wide?'grow':''}">${label}<select data-filter="${k}">${options(values,current)}</select></label>`
const lengthOptions=[['5','5 นัด'],['10','10 นัด'],['15','15 นัด'],['20','20 นัด'],['25','25 นัด'],['0','ทั้งหมด']]
function choose(ms,peopleMode=false){
 const n=lengthOptions.some(([v])=>v===opt.n)?opt.n:'10'
 const venue=teamSport&&ms.some(m=>m.homeAwayVerified)?selector('venue','สนาม',[['','รวม'],['home','เหย้า'],['away','เยือน']],opt.venue):''
 const names=peopleMode?people(ms):[],a=names.includes(opt.a)?opt.a:''
 let picks='',b=''
 if(peopleMode){
  const pick=(k,label,items,val)=>items.length<800?selector(k,label,[['','เลือก'+noun],...items],val,true):
   `<label class="grow">${label} · ค้นหาใน ${amount(items.length)} ชื่อ<input data-lookup="${k}" list="suggest-${k}" type="search" placeholder="พิมพ์ชื่อเพื่อค้นหา" value="${esc(val)}"><datalist id="suggest-${k}"></datalist></label>`
  picks=pick('a',noun+' A',names,a)
  if(view==='h2h'){
   const rivals=people(ms.filter(m=>!a||[m.a,m.b].includes(a))).filter(k=>k!==a)
   b=rivals.includes(opt.b)?opt.b:''
   picks+=pick('b',noun+' B',rivals,b)
  }
 }
 $('tools').innerHTML=`<div class="choose">${picks}${selector('n','ฟอร์มย้อนหลัง',lengthOptions,n)}${venue}</div>`
 for(const input of $('tools').querySelectorAll('[data-lookup]')){
  const key=input.dataset.lookup,choices=key==='a'||!a?names:people(ms.filter(m=>[m.a,m.b].includes(a))).filter(n=>n!==a)
  const suggest=()=>input.list.innerHTML=options(choices.filter(n=>norm(n).includes(norm(input.value))).slice(0,60),'')
  input.oninput=suggest;input.onfocus=suggest
  input.onchange=()=>{if(!input.value||choices.includes(input.value)){page=1;move(view,{[key]:input.value,...(key==='a'?{b:''}:{})})}else toast('เลือกชื่อจากรายการ')}
 }
 const matches=ms.filter(m=>(!a||m.a===a||m.b===a)&&(!b||m.a===b||m.b===b))
 const fits=(m,t)=>!venue||!opt.venue||m.homeAwayVerified&&m[opt.venue==='home'?'a':'b']===t
 const limit=Number(n)||Infinity
 return {a,b,matches,fits,limit}
}
const asRate=(v,n)=>n?(100*v/n).toFixed(1).replace(/\.0$/,'')+'%':'—'
function participantTable(ms,fits,limit){
 const byName=new Map()
 for(const m of ms){
  for(const t of [m.a,m.b]){
   if(!byName.has(t))byName.set(t,[])
   if(eligible(m)&&fits(m,t))byName.get(t).push(m)
  }
 }
 const heading=[noun,'นัด','ชนะ','เสมอ','แพ้','ชนะ %','เสมอ %','แพ้ %','ฟอร์ม · ใหม่ → เก่า']
 const lines=[...byName].map(([name,all])=>{
  const form=all.slice(0,limit).map(m=>outcome(m,name))
  const w=count(form,k=>k==='W'),d=count(form,k=>k==='D'),n=form.length
  return [name,n,w,d,n-w-d,...[w,d,n-w-d].map(v=>asRate(v,n)),form]
 }).sort((a,b)=>b[2]-a[2]||b[1]-a[1]||a[0].localeCompare(b[0]))
 exportRows=[heading,...lines.map(r=>[...r.slice(0,8),r[8].join(' ')])]
 return tablePage(lines,heading,r=>[teamLink(r[0]),...r.slice(1,8),r[8].slice(0,25).map(badge).join('')+(r[8].length>25?' …':'')],noun)
}
const batch=32
function pageOf(arr,label='นัด'){
 const last=Math.ceil(arr.length/batch)
 page=Math.min(page,last||1)
 const start=(page-1)*batch
 $('count').textContent=arr.length?`${amount(start+1)}–${amount(Math.min(arr.length,start+batch))} จาก ${amount(arr.length)} ${label}`:'ไม่มีข้อมูลตามตัวกรอง'
 const controls=last>1?`<div class="line"><button data-page="-1" ${page===1?'disabled':''}>‹ ก่อนหน้า</button><span>${page} / ${last}</span><button data-page="1" ${page===last?'disabled':''}>ถัดไป ›</button></div>`:''
 return [arr.slice(start,start+batch),controls]
}
function tablePage(arr,headers,fn,unit){
 const [shown,controls]=pageOf(arr,unit)
 return (shown.length?sheet(headers,shown.map(fn)):nearest([]))+controls
}
const statNote='<p class="note">สรุปจากผลที่มีผู้ชนะหรือผลเสมอในคลัง เรียงตามจำนวนชนะ ไม่ใช่อันดับทางการ · W ชนะ · D เสมอ · L แพ้</p>'
// Retain the source-specific details, exports and exceptional results below the analytical view.
let attachHistory
function historyView(ms){
 const {a,b,matches,fits,limit}=choose(ms,true)
 if(!a||view==='h2h'&&!b){
  const choices=a?ms.filter(m=>[m.a,m.b].includes(a)):ms
  if(a&&view==='h2h'){
   const lines=people(choices).filter(t=>t!==a).map(t=>[t,count(choices,m=>m.a===t||m.b===t)])
   exportRows=[['คู่แข่ง','นัด'],...lines]
   return tablePage(lines,['เลือกคู่แข่งของ '+a,'นัดในคลัง'],([name,n])=>[link('h2h',{b:name},name),n],'คู่แข่ง')
  }
  return (view==='h2h'?'<p>เลือกทั้งสองฝ่ายเพื่อดูประวัติการพบกัน</p>':'')+statNote+participantTable(choices,fits,limit)
 }
 const participants=[a,b].filter(Boolean)
 const items=ms.filter(m=>eligible(m)&&(participants.includes(m.a)||participants.includes(m.b)))
 if(items.length&&window.rbHistory?.mount){
  attachHistory=node=>{
   const archive=items.map(m=>{
    const q=primary(m)
    return {...m,score:score(m),league:m.competition,division:league(m),edition:null,
     season:year(m),category:role(m),court:m.homeAwayVerified?'home':m.neutral?'neutral':'unknown',
     elo:m.stats?.Elo,prices:q?.prices,book:q?.book,phase:q?.phase,
     tournamentUrl:path('overview',{l:league(m),c:country(m),y:year(m),q:'',a:'',b:''}),url:path(view,{game:m.id})}
   })
   const teams=participants.map(name=>({name}))
   const show=()=>{
    if(node.isConnected)window.rbHistory.mount(node,{code,teams,rows:archive,pair:!!b,limit:limit===Infinity?0:limit,venue:opt.venue})
   }
   node.textContent='กำลังตรวจประวัติรายนัด…'
   if(window.rbHistoryRanks?.enrich)window.rbHistoryRanks.enrich(code,archive,node).then(show,show)
   else show()
  }
 }
 const past=matches.filter(m=>ended(m)&&fits(m,a))
 const known=past.filter(eligible).slice(0,limit),wins=count(known,m=>outcome(m,a)==='W'),draws=count(known,m=>m.winner==='draw')
 const labels=['ชนะ','เสมอ','แพ้'],losses=known.length-wins-draws
 const groups=[[a,[wins,draws,losses]]]
 if(b)groups.push([b,[losses,draws,wins]])
 const records=groups.map(([name,values])=>`<section class="panel record"><b>${esc(name)} · ${amount(known.length)} นัด</b><div>${values.map((value,i)=>`<span>${labels[i]} ${value} <strong>${known.length?'('+asRate(value,known.length)+')':'—'}</strong></span>`).join('')}</div></section>`).join('')
 const playing=matches.filter(m=>state(m)==='live'&&fits(m,a))
 const gamesAhead=matches.filter(m=>upcoming(m)&&fits(m,a)).reverse()
 const list=limit===Infinity?past:known
 const [shown,controls]=pageOf(list)
 exportRows=exportsFor(list).map((row,i)=>[...row,...groups.flatMap(([name,values],j)=>i?[name,known.length,...values,...values.map(v=>asRate(v,known.length))]:['ผู้แข่งขัน','นัดยืนยัน',...labels,...labels.map(v=>v+' %')].map(t=>t+(j?' B':' A')))])
 return `<section class="panel"><h2>${esc(a)}${b?' × '+esc(b):''}</h2>${['CH','SN','MMA','BOX','MT'].includes(code)?[a,b].filter(Boolean).map(n=>profileLink(n)).join(' · '):''}<p class="note">มุมมองของ ${esc(a)} · นับจากผลที่ยืนยันแล้ว ${known.length} นัด · มีประวัติตามตัวกรองสนาม ${past.length} นัด</p>
 <div class="line">${view==='h2h'?link('team',{a,b:''},'ประวัติ A')+link('team',{a:b,b:''},'ประวัติ B')+link('h2h',{a:b,b:a},'สลับ A / B'):link('h2h',{a,b:''},'เปรียบเทียบ H2H')}${teamSport?link('players',{club:a,q:''},'รายชื่อนักกีฬา'):''}${link('odds',{q:a,market:'ab'},'ดูราคา A/B')}</div></section>`+
 (attachHistory?'<div data-sport-history></div><details class="panel"><summary>รายละเอียดจากต้นทางและการส่งออก</summary>':'')+records+
 (playing.length?'<h3>กำลังแข่ง ณ เวลาตรวจ</h3>'+blocks(playing):'')+
 (gamesAhead.length?'<h3>นัดถัดไป</h3>'+blocks(gamesAhead.slice(0,1)):'')+
 '<h3>ประวัติการแข่งขัน</h3>'+(blocks(shown,a)||'<p class="hint">ยังไม่มีผลย้อนหลังที่ตรงกับเงื่อนไข</p>')+controls+(attachHistory?'</details>':'')
}
function directory(ms){
 const tableCounts=group(scopeTables(ms),league)
 const lines=[...group(ms,league)].map(([key,g])=>{
  const m=g[0]
  return [m.competition,country(m),g.length,count(g,ended),count(g,upcoming),people(g).length,tableCounts.get(key)?.length||0,count(g,hasQuotes),m]
 }).sort((a,b)=>b[2]-a[2])
 const h=['รายการ','ประเทศ / เขต','ทั้งหมด','จบแล้ว','ล่วงหน้า',noun,'ตาราง','นัดมีราคา']
 exportRows=[h,...lines.map(r=>r.slice(0,-1))]
 return tablePage(lines,h,r=>[leagueLink(r[8]),esc(r[1]),r[2],...['archive','next','league','standings','odds'].map((v,i)=>link(v,{l:league(r[8]),c:r[1]},r[3+i]))],'รายการ')
}
function quality(ms){
 const h=['แหล่งข้อมูล','รายการ','นัด','จบแล้ว','ระบุผล','สถิติ','รายชื่อรายนัด','นัดมีราคา','ตรวจล่าสุด (ไทย)']
 const data=[...group(ms,m=>m.provider)].map(([name,g])=>[name,group(g,league).size,g.length,count(g,ended),count(g,m=>!!m.winner),count(g,m=>m.stats||m.periods?.length),count(g,m=>m.lineups?.length),count(g,hasQuotes),when(Math.max(...g.map(m=>Date.parse(m.checkedAt))))])
 exportRows=[h,...data]
 $('count').textContent='แหล่งข้อมูล '+data.length+' แหล่ง'
 const qs=ms.flatMap(m=>m.quotes||[])
 return statBoxes([['ตารางจากต้นทาง',scopeTables(ms).length],['นัดมีราคา',count(ms,hasQuotes)],['บันทึกราคา',amount(qs.length)],['มีเวลาออกจริง',count(qs,q=>q.at)]])+
 (qs.length?sheet(['แหล่งราคา','บันทึก','ตรวจครั้งล่าสุด (ไทย)'],[...group(qs,q=>q.provider)].map(([k,v])=>[esc(k),amount(v.length),recorded(Math.max(...v.map(q=>Date.parse(q.checkedAt))))])):'')+
 sheet(h,data.map(r=>r.map(esc)))+'<div class="panel">ระบบตรวจแหล่งข้อมูลเป็นรอบรายชั่วโมง บางรายการหมุนเวียนตามรอบของผู้จัด เมื่อแหล่งข้อมูลจำกัดการเข้าถึงจะเก็บผลเดิมไว้ เวลาในตารางคือเวลาตรวจข้อมูลล่าสุดของแต่ละแหล่ง ข้อมูลรายนัดอาจมาจากรอบก่อนหน้า</div>'
}



let tables=[],rosters=[]
const sourceLink=r=>`<a href="${esc(r.source)}" rel="noreferrer">${esc(r.provider)} ↗</a>`
const tableKey=t=>JSON.stringify([t.country,t.competition,String(t.season)])
function scopeTables(ms){
 const keys=new Set(ms.map(league))
 return tables.filter(t=>keys.has(league(t))&&(!opt.y||String(t.season)===opt.y||t.provider==='Scores24'&&String(t.season).split('/').includes(opt.y.slice(-2))))
}
function standings(ms){
 const choices=scopeTables(ms)
 const t=choices.find(t=>tableKey(t)===opt.table)||choices[0]
 if(!t){
  const text=combat?'รายการชกหลายรายการตัดสินเป็นรายคู่ ไม่มีตารางคะแนนลีก':code==='SN'?'หลายรายการแข่งแบบแพ้คัดออก ดูผลแยกตามรอบได้ในประวัติ':'ยังไม่มีตารางอันดับจากต้นทางสำหรับตัวกรองนี้'
  return `<section class="panel"><h2>${text}</h2><div class="line">${link('archive',{},'ผลการแข่งขัน') }${link('league',{},'สถิติและฟอร์ม')}</div></section>`+statNote+participantTable(ms,()=>true,Infinity)
 }
 $('tools').innerHTML=`<div class="choose">${selector('table','ตารางจากต้นทาง · '+choices.length+' ชุด',choices.map(t=>[tableKey(t),[t.country,t.competition,t.season].join(' · ')]),tableKey(t),true)}</div>`
 const keys=[['played','แข่ง'],['w','ชนะ'],['draws','เสมอ'],['l','แพ้'],['noResult','ไม่มีผล'],['scored','ได้'],['allowed','เสีย'],['bonus','โบนัส'],['netRunRate','NRR'],['rating','เรตติ้ง'],['points','คะแนน']]
 const all=t.groups.flatMap(g=>g.rows)
 const columns=keys.filter(([key])=>all.some(r=>r[key]!=null))
 const h=[noun,'อันดับ',...columns.map(c=>c[1])]
 const entry=r=>[r.team,r.seed,...columns.map(([k])=>r[k]??'—')]
 const member=r=>link('team',{l:league(t),c:t.country,a:r.team,b:'',q:'',venue:''},r.team)
 $('count').textContent=amount(all.length)+' '+noun+' · '+t.groups.length+' กลุ่ม'
 exportRows=[['ประเทศ','รายการ','ฤดูกาล','กลุ่ม',...h,'เวลาตรวจ UTC','แหล่งข้อมูล'],...t.groups.flatMap(g=>g.rows.map(r=>[t.country,t.competition,t.season,g.division,...entry(r),t.checkedAt,t.source]))]
 return `<section class="panel"><h2>${leagueLink(t)} · ${esc(t.season)}</h2><p class="note">${sourceLink(t)} · ตรวจเมื่อ ${when(t.checkedAt)} เวลาไทย · ตารางตามที่ต้นทางเผยแพร่</p></section>`+
 t.groups.map(g=>`<h3>${esc(g.division)}</h3>`+sheet(h,g.rows.map(r=>[member(r),...entry(r).slice(1).map(esc)]))).join('')
}


const markets={ab:'ราคา A/B ทุกตลาดผู้ชนะ','1x2':'1X2',dc:'Double Chance',ha:'A/B สองทาง',ou:'สูง / ต่ำ',ah:'แฮนดิแคป'}
const phases={open:'เปิด',pre:'ก่อนแข่ง',live:'ระหว่างแข่ง',close:'ปิด',archive:'ย้อนหลัง'}
const hasQuotes=m=>Boolean(m.quotes?.length)
const qtime=formatter({day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'})
const recorded=t=>qtime.format(new Date(t))+' น.'
const quoteLabels=q=>q.market==='1x2'?['A (1)','X','B (2)']:q.market==='dc'?['1X','12','X2']:q.market==='ou'?['สูง','ต่ำ']:['A','B']
const marketLabel=q=>markets[q.market]+(q.line!=null?' '+q.line:'')
const quoteStamp=q=>q.at?'เวลาต้นทาง '+recorded(q.at):q.tickAt?'เปลี่ยนราคา '+recorded(q.tickAt):
 (['open','close'].includes(q.phase)?'ไม่ระบุเวลา'+phases[q.phase]+' · ':'')+'ตรวจพบ '+recorded(q.checkedAt)
const byRecent=(a,b)=>Date.parse(b.at||b.tickAt||b.checkedAt)-Date.parse(a.at||a.tickAt||a.checkedAt)||Number(a.phase==='open')-Number(b.phase==='open')
// Always take both prices from the same market. Keep the 1X2 draw independent.
const isAB=q=>q.market==='ha'||q.market==='1x2'
const phaseOrder={close:0,archive:1,pre:2,open:3,live:4}
function primary(m,history=m.quotes??[]){
 const priority=q=>!ended(m)&&q.phase==='live'?-1:phaseOrder[q.phase]??5
 return history.filter(isAB).sort((a,b)=>priority(a)-priority(b)||byRecent(a,b))[0]
}
function abExport(m){
 const q=primary(m)
 return q?[markets[q.market],q.prices[0],q.market==='1x2'?q.prices[1]:'',q.prices.at(-1),q.book,phases[q.phase],
  q.phase==='open'?q.at||'':'',q.phase==='close'?q.at||'':'',q.tickAt||'',q.checkedAt,q.source]:Array(11).fill('')
}
function preview(m){
 const q=primary(m)
 return q?priceLine(m,q):`<div class="ab-none"><span>A —</span><span>B —</span> ยังไม่มีราคาผู้ชนะจากต้นทาง${hasQuotes(m)?`<button data-open="${esc(m.id)}">ตลาดอื่น</button>`:''}</div>`
}
function abFilters(ms){
 const n=count(ms,m=>m.quotes?.some(isAB))
 return `<div class="ab-filters"><span>ราคา A/B <b>${amount(n)} / ${amount(ms.length)}</b> นัด</span>
 ${link(view,{ab:opt.ab==='1'?'':'1'},opt.ab==='1'?'แสดงทุกนัด':'เฉพาะนัดมีราคา',opt.ab==='1'?'active':'')}
 ${link('odds',{market:'ab'},'ราคาทุกวัน ›')}</div>`
}
function chips(m,q){
 const keys=q.market==='1x2'?['a','draw','b']:['a','b']
 const graded=eligible(m)&&['ha','1x2','dc'].includes(q.market)&&q.phase!=='live'
 return `<div class="quotes">${q.prices.map((p,i)=>{
  const result=!graded?'':q.market==='dc'?(['a draw','a b','draw b'][i].split(' ').includes(m.winner)?'W':'L'):m.winner==='draw'&&q.market==='ha'?'D':m.winner===keys[i]?'W':'L'
  const name=isAB(q)?(keys[i]==='draw'?'เสมอ':m[keys[i]]):quoteLabels(q)[i]
  return `<span class="${result}" title="${esc(name)}"><small>${quoteLabels(q)[i]}</small> ${Number(p).toFixed(3).replace(/0$/,'')}</span>`
 }).join('')}</div>`
}
function priceLine(m,q,details=false){
 if(!q)return ''
 return `<div class="quote"><div><b>${esc(marketLabel(q))} · ${esc(q.book)}</b> <small>${phases[q.phase]}</small>
 <small class="stamp">${quoteStamp(q)}${details&&(q.at||q.tickAt)?' · ตรวจพบ '+recorded(q.checkedAt):''}</small></div>
 ${chips(m,q)}${details?sourceLink(q):`<button data-open="${esc(m.id)}">ดูราคา${m.quotes.length>1?' ('+m.quotes.length+')':''}</button>`}</div>`
}
const quoteNote='<p class="note odds-note">A คือฝั่งซ้าย · B คือฝั่งขวา · X คือเสมอในตลาด 1X2 · เวลาไทย (UTC+7) · เวลาเปิดและปิดจะแสดงเมื่อต้นทางระบุเท่านั้น เวลาเก็บข้อมูลและเวลาเปลี่ยนราคาจะแสดงแยกกัน · สีฟ้าชนะ ชมพูแพ้ เหลืองเสมอในตลาดสองทาง</p>'
const marketKey=q=>JSON.stringify([q.provider,q.book,q.market,q.line??null,q.marketId??null])
function boundaryPairs(history){
 const sets=group(history.filter(q=>['open','close'].includes(q.phase)),marketKey),pairs=[]
 for(const entries of sets.values()){
  const pick=phase=>entries.filter(q=>q.phase===phase).sort((a,b)=>Number(!!b.at)-Number(!!a.at)||byRecent(a,b))[0]
  const start=pick('open'),end=pick('close')
  if(start&&end)pairs.push([start,end])
 }
 return pairs
}
function comparison(m,pair){
 const [first,last]=pair
 const row=q=>`<div class="price-end"><b>${q.phase==='open'?'ราคาเปิด':'ราคาปิด'}</b>${chips(m,q)}
 <small>${q.at?recorded(q.at):'ต้นทางไม่ระบุเวลา'+phases[q.phase]}</small>
 <small>เก็บข้อมูล ${recorded(q.checkedAt)}</small></div>`
 return `<section class="price-comparison">
 <div class="compare-title"><b>${esc(first.book)} · ${esc(marketLabel(first))}</b>${sourceLink(first)}</div>
 <div class="price-pair">${row(first)}${row(last)}</div>
 <div class="price-delta">เปลี่ยนจากราคาเปิด ${first.prices.map((v,i)=>{
  const delta=last.prices[i]-v
  return `<span>${quoteLabels(first)[i]} <b>${delta>0?'+':''}${delta.toFixed(3).replace(/0$/,'')}</b></span>`
 }).join('')}</div></section>`
}
function priceHistory(m,h,summary=false){
 const pairs=boundaryPairs(h).sort(([a],[b])=>Number(isAB(b))-Number(isAB(a)))
 const seen=new Set(pairs.flat())
 const rest=h.filter(q=>!seen.has(q))
 const ab=primary(m,rest)
 if(ab)rest.unshift(...rest.splice(rest.indexOf(ab),1))
 const top=pairs.length&&(isAB(pairs[0][0])||!ab)?comparison(m,pairs.shift()):priceLine(m,rest.shift(),true)
 const n=rest.length+2*pairs.length
 const content=pairs.map(p=>comparison(m,p)).join('')+rest.map(q=>priceLine(m,q,true)).join('')
 return top+(summary&&n?`<details class="older"><summary>เปรียบเทียบและดูประวัติ · อีก ${n} บันทึก</summary>${content}</details>`:content)
}

function forecasts(m){
 if(!m.predictionMarkets?.length)return ''
 const h=['เวลาเก็บตัวอย่าง (ไทย)','ผลที่เลือก','ราคา Yes','ช่วงเก็บตัวอย่าง']
 const data=m.predictionMarkets.flatMap(p=>p.observations.map(v=>[v.at,p.selection==='draw'?'เสมอ':m[p.selection],v.price,v.resolutionSeconds]))
 data.sort((a,b)=>Date.parse(b[0])-Date.parse(a[0]))
 return `<section class="panel forecast"><h2>ตลาดคาดการณ์ · ${sourceLink(m.predictionMarkets[0])}</h2>
 <p class="note">ราคา Yes ระหว่าง 0 ถึง 1 ของสัญญาผลการแข่งขัน แยกจากอัตราต่อรองเจ้ามือและเวลาเปิดหรือปิดราคา</p>
 <details><summary>ประวัติ ${data.length} จุด</summary>${sheet(h,data.map(r=>[recorded(r[0]),esc(r[1]),esc(r[2]),esc(r[3]/3600)+' ชม.']))}</details></section>`
}
function forecastView(ms){
 const [shown,controls]=pageOf(ms)
 exportRows=[['วันที่แข่ง','ฝ่าย A','ฝ่าย B','ผลที่เลือก','ราคา Yes','เวลาตัวอย่าง UTC','ช่วงเวลา (วินาที)','เก็บข้อมูล UTC','แหล่งที่มา'],
  ...ms.flatMap(m=>m.predictionMarkets.flatMap(p=>p.observations.map(v=>[m.date,m.a,m.b,p.selection,v.price,v.at,v.resolutionSeconds,p.checkedAt,p.source])))]
 return shown.map(m=>`<section class="group"><h3>${leagueLink(m)}</h3>${game(m,'',false)}${forecasts(m)}</section>`).join('')+controls
}
function priceView(ms){
 const predictions=ms.filter(m=>m.predictionMarkets?.length)
 const toggle=predictions.length?`<div class="line">${link('odds',{stage:''},'ราคาต่อรอง',opt.stage!=='contracts'?'active':'')}${link('odds',{stage:'contracts'},'ตลาดคาดการณ์ · '+predictions.length+' เกม',opt.stage==='contracts'?'active':'')}</div>`:''
 if(opt.stage==='contracts'&&predictions.length){
  $('tools').innerHTML=toggle
  return forecastView(predictions)
 }
 const from=valid(opt.from)?opt.from:'',to=valid(opt.to)?opt.to:''
 const all=ms.filter(hasQuotes),qs=all.flatMap(m=>m.quotes)
 const books=[...new Set(qs.map(q=>q.book))].sort(),types=['ab',...new Set(qs.map(q=>q.market))]
 const book=books.includes(opt.book)?opt.book:'',type=types.includes(opt.market)?opt.market:''
 const bucket=['pre','past','pinned'].includes(opt.bucket)?opt.bucket:''
 const stages=[['','ทุกบันทึก'],['paired','มีราคาเปิดและปิด'],['timed','ยืนยันเวลาเปิดและปิด'],['open','ราคาเปิด'],['close','ราคาปิด'],['changes','เวลาเปลี่ยนจากต้นทาง'],['archive','ราคาย้อนหลังทั่วไป']]
 const stage=stages.some(([v])=>v===opt.stage)?opt.stage:''
 $('tools').innerHTML=toggle+`<div class="choose odds-filters">${selector('market','ตลาด',[['','ทุกตลาด'],...types.map(k=>[k,markets[k]])],type)}
 ${selector('book','ผู้ให้ราคา / แหล่งรวม',[['','ทั้งหมด'],...books],book,true)}
 ${selector('stage','ประวัติราคา',stages,stage)}
 ${selector('bucket','นัดที่มีราคา',[['','ทุกช่วง'],['pre','ล่วงหน้า'],['past','จบแล้ว'],['pinned','ติดตาม ☆']],bucket)}
 <label>วันแข่งตั้งแต่<input data-filter="from" type="date" value="${from}"></label>
 <label>ถึงวันที่<input data-filter="to" type="date" value="${to}"></label></div>`
 const matches=[]
 for(const m of all){
  if(from&&m.date<from||to&&m.date>to||bucket==='pre'&&!upcoming(m)||bucket==='past'&&!ended(m)||bucket==='pinned'&&!saved.has(m.id))continue
  let history=m.quotes.filter(q=>(!book||q.book===book)&&(!type||q.market===type||type==='ab'&&isAB(q))).sort(byRecent)
  if(stage==='paired'||stage==='timed')history=boundaryPairs(history).filter(([a,b])=>stage==='paired'||a.at&&b.at).flat()
  else if(stage)history=history.filter(q=>stage==='changes'?q.tickAt:q.phase===stage)
  if(history.length)matches.push([m,history])
 }
 matches.sort((a,b)=>bucket==='pre'?a[0].timeKey-b[0].timeKey:bucket==='past'?b[0].timeKey-a[0].timeKey:byRecent(a[1][0],b[1][0]))
 const [shown,controls]=pageOf(matches)
 exportRows=[['วันที่แข่ง','เวลาไทย','รายการ','A','B','สกอร์','ผู้ให้ราคา','ตลาด','เส้น','ประเภท','ฝั่ง','ราคา','เวลาเปิดจริง UTC','เวลาปิดจริง UTC','เวลาเปลี่ยนรายฝั่ง UTC','เวลาเก็บ UTC','แหล่ง','ID','ผู้รวบรวม','ข้อมูลบางจุด'],
 ...matches.flatMap(([m,history])=>history.flatMap(q=>q.prices.map((p,i)=>[m.date,clock(m),m.competition,m.a,m.b,score(m),q.book,markets[q.market],q.line,phases[q.phase],quoteLabels(q)[i],p,q.phase==='open'?q.at||'':'',q.phase==='close'?q.at||'':'',q.sideTimes?.[i]||q.tickAt||'',q.checkedAt,q.source,m.id,q.provider,q.sampled?'ใช่':''])))]
 const pairs=matches.flatMap(([,history])=>boundaryPairs(history))
 const summary=statBoxes([['นัดมีราคา',amount(matches.length)],['คู่ราคาเปิด–ปิด',amount(pairs.length)],['ยืนยันเวลาทั้งคู่',amount(count(pairs,([a,b])=>a.at&&b.at))]])
 if(!shown.length)return `<div class="hint">${from&&to&&from>to?'วันที่เริ่มต้นต้องมาก่อนหรือเท่ากับวันสิ้นสุด':stage==='timed'?'ยังไม่มีต้นทางยืนยันเวลาเปิดและปิดครบทั้งสองจุดตามตัวกรองนี้':qs.length?'ไม่พบราคาตามตัวกรองนี้':'ยังไม่มีราคาที่ตรวจสอบได้สำหรับรายการนี้'}<div class="line">${link('odds',{stage:'',bucket:'',market:'',book:'',from:'',to:''},'ดูราคาทุกช่วง') }${link('quality',{},'ตรวจสอบข้อมูล')}</div></div>`
 return summary+quoteNote+shown.map(([m,h])=>`<section class="group"><h3>${leagueLink(m)}<small>${h.length} บันทึก</small></h3>${game(m,'',false)}${priceHistory(m,h,true)}</section>`).join('')+controls
}

const playerLink=(name,club)=>link('players',{who:name,club,q:''},name)
const playerKeys=[['runs','รัน'],['balls','ลูกที่ตี'],['fours','โฟร์'],['sixes','ซิกซ์'],['wickets','วิกเก็ต'],['ballsBowled','ลูกที่โยน'],['runsConceded','เสียรัน'],['catches','รับลูก']]
const arrays=m=>[m.lineups||[],m.substitutes||[]]
function squadDetail(m){
 if(!teamSport)return ''
 const parts=[m.a,m.b].map((team,i)=>{
  const [players,subs]=arrays(m).map(t=>t[i]||[])
  if(!players.length&&!subs.length)return ''
  const list=names=>names.map(n=>playerLink(n,team)).join(' · ')
  const stats=m.playerStats?.[i]||[]
  const table=stats.length?sheet(['ผู้เล่น',...playerKeys.map(k=>k[1])],stats.map(r=>[playerLink(r.name,team),...playerKeys.map(([k])=>esc(r[k]??'—'))])):''
  return `<h3>${esc(team)}</h3><p><b>${subs.length?'ตัวจริง':'รายชื่อ'} · </b>${list(players)}</p>${subs.length?`<p><b>สำรอง · </b>${list(subs)}</p>`:''}${table}`
 }).join('')
 const matchSquads=!parts?rosters.filter(t=>league(t)===league(m)&&String(t.season)===year(m)&&[m.a,m.b].includes(t.team)):[]
 if(matchSquads.length)return `<section class="panel squad"><h2>รายชื่อประจำทัวร์นาเมนต์</h2><p class="note">ยังไม่มีรายชื่อยืนยันรายนัด</p>${matchSquads.map(t=>`<h3>${esc(t.team)}</h3>${t.players.map(n=>playerLink(n,t.team)).join(' · ')} <p>${sourceLink(t)}</p>`).join('')}</section>`
 return parts?`<section class="panel squad"><h2>รายชื่อผู้เล่นในนัดนี้</h2>${parts}
 ${m.lineupsSource?`<small><a href="${esc(m.lineupsSource)}" rel="noreferrer">ที่มารายชื่อ ↗</a> · ${when(m.lineupsCheckedAt)}</small>`:''}</section>`:''
}
function players(ms){
 if(!teamSport){
  const info=new Map()
  for(const m of ms)for(const side of ['a','b']){
   const n=m[side],r=info.get(n)||[n,0,0,0,0,'',null,'',m.date]
   r[1]++;const result=outcome(m,n)
   if(result)r[{W:2,D:3,L:4}[result]]++
   r[5] ||= m[side+'Country']||''
   r[6] ??= m.stats?.Elo?.[side==='a'?0:1]
   r[7] ||= m[side+'Record']||''
   info.set(n,r)
  }
  const lines=[...info.values()].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))
  const h=[noun,'นัดในคลัง','ชนะ','เสมอ','แพ้','ประเทศ',code==='CH'?'Elo ที่พบ':'สถิติต้นทาง','วันแข่งล่าสุดในคลัง']
  const data=lines.map(r=>[...r.slice(0,6),code==='CH'?r[6]:r[7],r[8]])
  for(const i of [6,5])if(!data.some(r=>r[i])){h.splice(i,1);for(const r of data)r.splice(i,1)}
  exportRows=[h,...data]
  return '<p class="note">เลือกชื่อเพื่อดูประวัติ ฟอร์ม และคู่แข่ง · สรุปตามนัดที่มีข้อมูลในคลัง</p>'+tablePage(data,h,r=>[teamLink(r[0]),...r.slice(1).map(v=>esc(v||v===0?v:'—'))],noun)
 }
 const leagueSet=new Set((opt.q?filtered(true):ms).map(league))
 const squads=rosters.filter(t=>leagueSet.has(league(t))&&(!opt.y||opt.y===String(t.season)))
 const clubs=[...new Set([...people(ms.filter(m=>m.lineups?.length)),...squads.map(t=>t.team)])].sort()
 const club=opt.club||''
 if(club&&!clubs.includes(club))clubs.unshift(club)
 $('tools').innerHTML=`<div class="choose">${selector('club','เลือกทีม',[['','ทุกทีมที่มีรายชื่อ'],...clubs],club,true)}</div>`
 const directory=new Map(),games=[]
 function player(n,t){
  const k=JSON.stringify([t,n])
  if(!directory.has(k))directory.set(k,{name:n,team:t,listed:0,bench:0,star:0,totals:{},last:'',squads:[]})
  return directory.get(k)
 }
 for(const t of squads)if(!club||t.team===club)for(const n of t.players)player(n,t.team).squads.push(t)
 for(const m of ms){
  if(!m.lineups?.length)continue
  for(const [i,t] of [m.a,m.b].entries()){
   if(club&&t!==club)continue
   const stats=m.playerStats?.[i]
   for(const [j,group] of arrays(m).entries())for(const n of group[i]||[]){
    if(opt.who&&opt.who!==n)continue
    const row=player(n,t),s=stats?.find(x=>x.name===n)
    row.listed++;row.bench+=j;row.last ||= m.date
    if(m.playerOfMatch?.includes(n))row.star++
    if(s)for(const [k] of playerKeys)row.totals[k]=(row.totals[k]||0)+(s[k]??0)
    if(opt.who)games.push([m,t,j?'สำรอง':m.substitutes?.[i]?.length?'ตัวจริง':'มีรายชื่อ',s])
   }
  }
 }
 const terms=norm(opt.q).split(/\s+/).filter(Boolean)
 const list=[...directory.values()].filter(r=>(!opt.who||r.name===opt.who)&&terms.every(w=>norm(r.team+' '+r.name+' '+r.squads.map(s=>s.competition+' '+s.country).join(' ')).includes(w))).sort((a,b)=>b.listed-a.listed||b.squads.length-a.squads.length||a.name.localeCompare(b.name))
 const keys=code==='CR'?playerKeys:[]
 if(opt.who){
  const head=['วันที่','ทีม','คู่แข่งขัน','บทบาท','สกอร์',...keys.map(k=>k[1])]
  const cols=([m,t,role,s])=>[m.date,t,t===m.a?m.b:m.a,role,score(m),...keys.map(([k])=>s?.[k]??'—')]
  const r=list[0]
  $('count').textContent=(r?.squads.length||0)+' รายการที่มีชื่อในทีม'
  exportRows=games.length?[['ผู้เล่น',...head,'แหล่งข้อมูล'],...games.map(row=>[opt.who,...cols(row),row[0].lineupsSource||row[0].source])]:
   [['ชื่อ','ทีม','รายการ','ฤดูกาล','แหล่งข้อมูล'],...(r?.squads||[]).map(t=>[opt.who,t.team,t.competition,t.season,t.source])]
  return `<section class="panel"><h2>${esc(opt.who)}</h2>${profileLink(opt.who,club)} · ${club?teamLink(club):''} · ${link('players',{who:''},'กลับไปรายชื่อ')}
  ${(r?.squads||[]).map(t=>`<p>${leagueLink(t)} · ${esc(t.season)} · ${sourceLink(t)} · ${when(t.checkedAt)}</p>`).join('')}</section>`+
  (games.length?statBoxes([['มีรายชื่อ',games.length],...(keys.length?[['รัน',r?.totals.runs??'—'],['วิกเก็ต',r?.totals.wickets??'—'],['ผู้เล่นยอดเยี่ยม',r?.star]]:[['สำรอง',r?.bench]])])+
  tablePage(games,head,row=>cols(row).map((v,i)=>i===0?link('players',{game:row[0].id},v):i===1||i===2?teamLink(v):esc(v)),'นัด'):'<p class="hint">ยังไม่มีรายชื่อรายนัดสำหรับคนนี้ในช่วงที่เลือก</p>')
 }
 const h=['ผู้เล่น','ทีม',...(squads.length?['ชุดทีม','ฤดูกาลล่าสุด']:['มีรายชื่อ (นัด)','สำรอง','วันที่ล่าสุด']),...keys.map(k=>k[1])]
 const lines=list.map(r=>[r.name,r.team,...(squads.length?[r.squads.length,r.squads.map(t=>t.season).sort().at(-1)]:[r.listed,r.bench,r.last||'—']),...keys.map(([k])=>r.totals[k]??'—')])
 exportRows=[h,...lines]
 if(!lines.length){
  $('count').textContent='ยังไม่มีรายชื่อผู้เล่นตามตัวกรอง'
  return `<div class="hint">ยังไม่พบรายชื่อนักกีฬาสำหรับรายการที่เลือก<div class="line">${link('team',{},'ดูรายชื่อทีม') }${link('quality',{},'ตรวจสอบข้อมูล')}</div></div>`
 }
 return '<p class="note">'+(squads.length?'รายชื่อประจำทัวร์นาเมนต์ · เลือกชื่อเพื่อดูฤดูกาลและที่มา':'เลือกชื่อเพื่อดูประวัติรายนัด · รวมตัวสำรองที่อาจไม่ได้ลงสนาม')+'</p>'+tablePage(lines,h,r=>[playerLink(r[0],r[1]),teamLink(r[1]),...r.slice(2).map(esc)],'รายชื่อ')
}

function showDetail(m){
 const dialog=$('detail'),gameTitle=m.a+' × '+m.b
 const meta=[['วันที่',df.format(new Date(m.date))+' · '+clock(m)+(m.start?' น. เวลาไทย':'')],['สถานะ',status[state(m)]],['ผลจากต้นทาง',ended(m)?resultName(m):''],['ประเทศ / เขต',country(m)],['ฤดูกาล',year(m)],['ประเภท',role(m)],['รายการ',m.stage],['รอบ / ยก',m.round],['รุ่น / ดิวิชัน',m.division],['สนาม',m.venue],['ผู้ชม',m.attendance],['ผู้ตัดสิน',m.officials?.join?.(' · ')],['ผู้เล่นยอดเยี่ยม',m.playerOfMatch?.join?.(' · ')],['ฝ่าย A',[m.aCountry,m.aRecord].filter(Boolean).join(' · ')],['ฝ่าย B',[m.bCountry,m.bRecord].filter(Boolean).join(' · ')],['วิธี / รูปแบบ',m.method],['รายละเอียด',m.detail],['ตรวจข้อมูล',when(m.checkedAt)]]
 const extra=Object.entries(m.stats||{}).filter(([,v])=>Array.isArray(v)&&v.length===2).map(([k,v])=>[k,...v])
 const periods=(Array.isArray(m.periods)?m.periods:[]).filter(p=>Array.isArray(p)&&p.length===2).map((p,i)=>[(code==='SN'?'เฟรม ':'ช่วง ')+(i+1),...p])
 const matrix=[...extra,...periods]
 dialog.setAttribute('aria-label',gameTitle)
 dialog.innerHTML=`<div class="dlg-top"><b>${leagueLink(m)}</b><button id="dismiss" aria-label="ปิดรายละเอียด">ปิด ×</button></div>
 <div class="dlg-body">${pair(m,false)}<div class="line">${pin(m)}${duel(m)}${link('team',{a:m.a,b:'',q:''},'ประวัติ A') }${link('team',{a:m.b,b:'',q:''},'ประวัติ B')}<button id="copy">แชร์นัดนี้</button></div>
 <dl>${meta.filter(([,v])=>v!=null&&v!=='').map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
 ${matrix.length?sheet(['สถิติ','A','B'],matrix.map(r=>r.map(esc))):''}
 ${primary(m)?'':'<p class="note">ราคา A — · ราคา B — · ยังไม่มีราคาผู้ชนะจากต้นทาง</p>'}
 ${hasQuotes(m)?`<h3>ประวัติราคา · ${m.quotes.length} บันทึก</h3>${quoteNote}${priceHistory(m,[...m.quotes].sort(byRecent))}`:''}
 ${forecasts(m)}${squadDetail(m)}
 ${m.credit?`<p class="note">${esc(m.credit)}</p>`:''}
 <a href="${esc(m.source)}" rel="noreferrer">แหล่งข้อมูล · ${esc(m.provider)} →</a></div>`
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
function render(){
 if(!loaded)return
 const [tab,q]=location.hash.slice(1).split('?')
 view=Object.hasOwn(labels,tab)?tab:'day'
 opt=Object.fromEntries(new URLSearchParams(q))
 const url=new URL(location.href)
 day=valid(url.searchParams.get('day'))?url.searchParams.get('day'):today()
 if(view==='day')opt.status=opt.status||''
 if(!leagues.has(opt.l))delete opt.l
 if(opt.l)opt.c=country(leagues.get(opt.l)[0])
 $('query').value=opt.q||''
 $('tools').replaceChildren()
 exportRows=[]
 const ms=filtered()
 header(ms);tree();seasonFilters()
 let html=''
 attachHistory=null
 if(view==='team'||view==='h2h')html=historyView(ms)
 else if(view==='catalog')html=directory(ms)
 else if(view==='quality')html=quality(ms)
 else if(view==='odds')html=priceView(ms)
 else if(view==='standings')html=standings(ms)
 else if(view==='players')html=players(ms)
 else if(view==='league'){
  const {limit,fits}=choose(ms)
  html=statNote+participantTable(ms,fits,limit)
 }else if(view==='overview'){
  const completed=ms.filter(ended),next=ms.filter(upcoming).reverse()
  const obs=ms.filter(m=>state(m)==='live')
  $('count').textContent=amount(ms.length)+' นัดในคลัง · '+amount(people(ms).length)+' '+noun
  exportRows=exportsFor(ms)
  html=`<section class="panel"><h2>${esc(opt.l?leagues.get(opt.l)[0].competition:title+' · ทุกรายการ')}</h2>
  <div class="line">${link('catalog',{},'เลือกรายการ') }${link('standings',{},'ตารางคะแนน · '+scopeTables(ms).length) }${link('players',{},'รายชื่อนักกีฬา') }${link('odds',{},'ราคา · '+count(ms,hasQuotes)+' นัด') }${link('league',{},'สถิติฟอร์ม') }${link('team',{},'ประวัติ'+noun)}${link('h2h',{},'เปรียบเทียบ H2H')}</div></section>`+
  (obs.length?'<h3>กำลังแข่ง ณ เวลาตรวจ</h3>'+blocks(obs.slice(0,5)):'')+
  '<div class="line"><h2>โปรแกรมถัดไป</h2>'+link('next',{},'ดูทั้งหมด ›')+'</div>'+(blocks(next.slice(0,5))||'<p class="note">ยังไม่มีคู่แข่งขันล่วงหน้าที่ประกาศในคลัง</p>')+
  '<div class="line"><h2>ผลล่าสุด</h2>'+link('archive',{},'ดูทั้งหมด ›')+'</div>'+(blocks(completed.slice(0,6))||nearest(ms))
 }else{
  let list=ms
  if(view==='day'){
   $('tools').innerHTML=calendar(ms)
   list=ms.filter(m=>m.date===day&&(!opt.status||state(m)===opt.status||opt.status==='other'&&!['live','scheduled','completed'].includes(state(m)))).reverse()
  }else if(view==='next')list=ms.filter(upcoming).reverse()
  else if(view==='archive')list=ms.filter(ended)
  else if(view==='saved'){
   list=ms.filter(m=>saved.has(m.id))
   $('tools').innerHTML='<p class="note">กด ☆ ที่คู่แข่งขันเพื่อเก็บไว้ในเบราว์เซอร์เครื่องนี้</p>'
  }
  if(['day','next','archive','saved'].includes(view)){
   $('tools').insertAdjacentHTML('beforeend',abFilters(list))
   if(opt.ab==='1')list=list.filter(m=>m.quotes?.some(isAB))
  }
  exportRows=exportsFor(list)
  const [shown,controls]=pageOf(list)
  html=(blocks(shown)||(opt.ab==='1'?`<div class="hint">ยังไม่มีราคา A/B ตรงตามช่วงที่เลือก<div class="line">${link(view,{ab:''},'ดูทุกนัด') }${link('odds',{market:'ab'},'ดูราคาทุกวัน')}</div></div>`:view==='day'?nearest(ms):`<div class="hint">${view==='next'?'ยังไม่มีโปรแกรมที่ประกาศคู่แข่งขันในคลัง':view==='saved'?'ยังไม่มีคู่ที่ติดตามตามตัวกรอง':'ยังไม่มีผลที่ตรงกับตัวกรอง'}<div class="line">${link('overview',{},'ภาพรวม') }${link('catalog',{},'เลือกรายการ')}</div></div>`))+controls
 }
 $('exports').hidden=exportRows.length<2
 $('results').innerHTML=(['day','next','overview'].includes(view)&&window.rbPositions?`<div class="rb-pos-guide">${window.rbPositions.legend}</div>`:'')+html
 if(attachHistory)attachHistory($('results').querySelector('[data-sport-history]'))
 if(opt.game&&games.has(opt.game))showDetail(games.get(opt.game))
 else{
  if($('detail').open)$('detail').close()
  if(opt.game)toast('ยังไม่พบรหัสนัดนี้ในคลัง')
 }
}
let timer
function toast(text){
 $('notice').textContent=text;$('notice').hidden=false
 clearTimeout(timer);timer=setTimeout(()=>$('notice').hidden=true,3000)
}
async function share(){
 try{await navigator.clipboard.writeText(location.href);toast('คัดลอกลิงก์แล้ว')}
 catch{window.prompt('คัดลอกลิงก์',location.href)}
}
function readLink(){
 const u=new URL(location.href),q=u.searchParams
 const game=q.get('game'),side=q.get('side')
 if(game||q.has('q')||q.has('status')||q.has('date')){
  const current=new URLSearchParams(u.hash.split('?')[1])
  let tab=u.hash.slice(1).split('?')[0]||'day'
  if(valid(q.get('date'))&&!q.has('day'))q.set('day',q.get('date'))
  if(q.has('q'))current.set('q',q.get('q'))
  if(Object.hasOwn(status,q.get('status')))current.set('status',q.get('status'))
  if(game){
   const m=games.get(game)
   if(m&&['a','b'].includes(side)){tab='team';current.set('a',m[side])}
   else current.set('game',game)
  }
  for(const k of ['game','side','date','status','q'])q.delete(k)
  u.hash=tab+'?'+current
  history.replaceState({},'',u)
 }
}
async function load(){
 if($('reload').disabled)return
 $('reload').disabled=true
 try{
  const ranks=window.rbPositions?.load(code,true)
  const r=await fetch('/api/data/center-feeds/EX-'+sport+'.json.gz',{cache:'no-store',signal:AbortSignal.timeout(25000)})
  if(!r.ok)throw Error('Feed unavailable')
  const bytes=new Uint8Array(await r.arrayBuffer())
  const doc=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
  if(doc.sport!==sport||!doc.matches?.length)throw Error('Wrong archive')
  tables=(doc.tables||[]).sort((a,b)=>String(b.season).localeCompare(String(a.season))||a.competition.localeCompare(b.competition))
  rosters=doc.rosters||[]
  for(const m of doc.matches){
   if(m.lineupStarters&&m.lineups&&!m.substitutes){
    m.substitutes=m.lineups.map((v,i)=>v.slice(m.lineupStarters[i]))
    m.lineups=m.lineups.map((v,i)=>v.slice(0,m.lineupStarters[i]))
   }
   m.text=filterText(m)
   m.timeKey=stamp(m)
  }
  rows=doc.matches.sort((a,b)=>b.timeKey-a.timeKey)
  games=new Map(rows.map(m=>[m.id,m]))
  leagues=group(rows,league)
  $('sync').textContent='ตรวจข้อมูลล่าสุด '+when(doc.checkedAt)+' เวลาไทย · เลือกสกอร์เพื่อดูรายละเอียด · บางรายการมีข้อมูลเพียงบางช่วง'
  const extra=code==='CR'?'<br>ข้อมูลบางส่วนดัดแปลงจาก <a href="https://cricsheet.org/">Cricsheet</a> · <a href="https://opendatacommons.org/licenses/by/1-0/">ODC-By 1.0</a>':''
  $('credit').innerHTML=[...new Set(rows.map(m=>esc(m.provider)))].join(' · ')+extra+
   (doc.tvEvents?'<br>ข้อมูลผลและราคาปิดรวมจาก <a href="https://tvevents.org/sports-api.php">TVEvents.org / Live2Sport LLC</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · คัดกรองและจัดรูปแบบใหม่':'')+
   (rosters.length||rows.some(m=>m.credit)?'<br>ข้อมูลบางส่วนจาก Wikipedia contributors · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a> · ปรับรูปแบบและเชื่อมโยงรายชื่อ':'')
  await ranks
  loaded=true;readLink();render()
 }catch(err){
  console.error(err)
  if(!loaded)$('count').textContent='เปิดข้อมูลไม่ได้ในขณะนี้ กรุณากดรีเฟรช'
  else toast('อัปเดตไม่สำเร็จ เก็บข้อมูลเดิมไว้')
 }finally{$('reload').disabled=false}
}
function change(){page=1;render()}
const compact=matchMedia('(max-width:880px)')
$('drawer').open=!compact.matches
compact.addEventListener('change',()=>{$('drawer').open=!compact.matches})
$('lookup').oninput=tree
$('query').oninput=e=>{page=1;move(view,{q:e.target.value,who:''},true)}
$('reset').onclick=()=>{page=1;$('lookup').value='';history.pushState({},'','#'+view);render()}
$('share').onclick=share
$('reload').onclick=load
$('detail').onclose=()=>{if(opt.game&&!$('detail').open)move(view,{},true)}
document.addEventListener('change',e=>{
 const t=e.target
 page=1
 if(t.id==='pick')chooseDate(t.value)
 if(t.id==='season'||t.id==='gender')move(view,{[t.id==='season'?'y':'g']:t.value,a:'',b:'',who:'',club:'',table:''})
 if(t.dataset.filter)move(view,{[t.dataset.filter]:t.value,...(t.dataset.filter==='a'?{b:''}:t.dataset.filter==='club'?{who:''}:{})})
})
document.addEventListener('click',e=>{
 const t=e.target.closest('button,a')
 if(!t||e.ctrlKey||e.metaKey||e.shiftKey)return
 const d=t.dataset
 if(t.id==='dismiss')$('detail').close()
 else if(t.id==='copy')share()
 else if(d.date){e.preventDefault();page=1;chooseDate(d.date)}
 else if(d.open)move(view,{game:d.open})
 else if(d.pin){
  saved.has(d.pin)?saved.delete(d.pin):saved.add(d.pin)
  try{localStorage.setItem(storage,JSON.stringify([...saved]))}catch{toast('บันทึกได้เฉพาะหน้านี้')}
  render()
 }else if(d.page){page+=Number(d.page);render();$('count').scrollIntoView({block:'center'})}
 else if(d.export)window.saveRows('Rallybook-'+code+'-'+view+'-'+day,exportRows,d.export)
 else if(t.tagName==='A'&&t.getAttribute('href')?.startsWith('#')){
  e.preventDefault()
  if(compact.matches)$('drawer').open=false
  history.pushState({},'',t.getAttribute('href'))
  change()
  if(!t.closest('#cal')&&window.scrollY>$('tabs').offsetTop)$('tabs').scrollIntoView()
 }
})
window.addEventListener('popstate',change)
window.addEventListener('hashchange',change)
setInterval(()=>{if(!document.hidden&&!$('detail').open)load()},600000)
load()
})()
