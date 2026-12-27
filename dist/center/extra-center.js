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
const labels={day:'รายวัน',overview:'ภาพรวม',catalog:'ลีกและรายการ',next:'ล่วงหน้า',archive:'ย้อนหลัง',league:'สถิติ',team:noun,h2h:'H2H',saved:'ติดตาม',quality:'ข้อมูล'}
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
const state=m=>m.status==='scheduled'&&!upcoming(m)?'unconfirmed':m.status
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
 for(const k of ['c','l','y','g','q','a','b','n','venue','status','game']){
  const v=Object.hasOwn(changes,k)?changes[k]:['c','l','y','g','q'].includes(k)||(['a','b','n','venue'].includes(k)&&['team','h2h','league'].includes(tab))||k==='status'&&tab==='day'?opt[k]:''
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
function filterText(m){return norm([m.a,m.b,m.competition,country(m),m.stage,m.round,m.division,m.venue,m.provider,m.lineups?.flat().join(' ')].join(' '))}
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
 const other=['day','next','archive','league','catalog','quality'].includes(view)?view:'overview'
 $('tree').innerHTML=`<a href="${path(other,{...clear,c:''})}"${active(!opt.c)}>ทุกรายการ <small>${amount(leagues.size)}</small></a>`+
 [...byCountry].sort(([a],[b])=>a.localeCompare(b)).map(([c,items])=>
 `<details ${q||opt.c===c||byCountry.size===1?'open':''}><summary>${esc(c)} <small>${items.length}</small></summary>
 ${link(other,{...clear,c},'ทั้งหมดใน '+c)}
 ${items.sort((a,b)=>a[1].localeCompare(b[1])).map(([key,label,n])=>`<a href="${esc(path('overview',{...clear,c,l:key}))}"${active(opt.l===key)}>${esc(label)} <small>${amount(n)}</small></a>`).join('')}</details>`).join('')+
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
const pair=(m,button=true)=>`<div class="pair">${teamLink(m.a,m.winner==='a')}
 <${button?'button':'div'} class="score" data-open="${esc(m.id)}">${esc(score(m))}<small>${esc(combat?m.method||m.division:code==='SN'?'เฟรม':code==='CH'?'ขาว – ดำ':code==='CR'?'รัน':m.round)}</small></${button?'button':'div'}>
 ${teamLink(m.b,m.winner==='b')}</div>`
const pin=m=>`<button data-pin="${esc(m.id)}" class="${saved.has(m.id)?'saved':''}" aria-pressed="${saved.has(m.id)}" aria-label="ติดตามการแข่งขัน">${saved.has(m.id)?'★':'☆'}</button>`
function game(m,perspective){
 return `<article class="game"><time>${df.format(new Date(m.date))}<small>${clock(m)} · ${status[state(m)]}</small></time>
 ${pair(m)}<div class="actions">${perspective?badge(outcome(m,perspective)):''}${duel(m)}${pin(m)}</div></article>`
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
const exportsFor=ms=>[['กีฬา','วันที่','เวลาไทย / ประเภทเวลา','ประเทศ','รายการ','ฤดูกาล','รอบ','ฝ่าย A','ฝ่าย B','สกอร์','สถานะ','ผู้ชนะ / ผล','วิธี','สถานที่','ผู้ให้ข้อมูล','เวลาตรวจ','แหล่งข้อมูล','ID'],
 ...ms.map(m=>[title,m.date,clock(m),country(m),m.competition,year(m),m.round,m.a,m.b,score(m),status[state(m)],ended(m)?resultName(m):'',m.method,m.venue,m.provider,m.checkedAt,m.source,m.id])]
function statBoxes(items){
 return '<div class="summary">'+items.map(([t,v])=>`<div>${t}<b>${esc(v)}</b></div>`).join('')+'</div>'
}
const selector=(k,label,values,current,wide=false)=>`<label class="${wide?'grow':''}">${label}<select data-filter="${k}">${options(values,current)}</select></label>`
const lengthOptions=[['5','5 นัด'],['10','10 นัด'],['15','15 นัด'],['20','20 นัด'],['25','25 นัด'],['0','ทั้งหมด']]
function choose(ms,peopleMode=false){
 const n=lengthOptions.some(([v])=>v===opt.n)?opt.n:'10'
 const venue=teamSport&&ms.some(m=>m.homeAwayVerified)?selector('venue','สนาม',[['','รวม'],['home','เหย้า'],['away','เยือน']],opt.venue):''
 const names=people(ms),a=names.includes(opt.a)?opt.a:''
 let picks='',b=''
 if(peopleMode){
  picks=selector('a',noun+' A',[['','เลือก'+noun],...names],a,true)
  if(view==='h2h'){
   const rivals=people(ms.filter(m=>!a||[m.a,m.b].includes(a))).filter(k=>k!==a)
   b=rivals.includes(opt.b)?opt.b:''
   picks+=selector('b',noun+' B',[['','เลือกคู่แข่ง'],...rivals],b,true)
  }
 }
 $('tools').innerHTML=`<div class="choose">${picks}${selector('n','ฟอร์มย้อนหลัง',lengthOptions,n)}${venue}</div>`
 const matches=ms.filter(m=>(!a||m.a===a||m.b===a)&&(!b||m.a===b||m.b===b))
 const fits=(m,t)=>!venue||!opt.venue||m.homeAwayVerified&&m[opt.venue==='home'?'a':'b']===t
 const limit=Number(n)||Infinity
 return {a,b,matches,fits,limit}
}
function participantTable(ms,fits,limit){
 const byName=new Map()
 for(const m of ms){
  for(const t of [m.a,m.b]){
   if(!byName.has(t))byName.set(t,[])
   if(eligible(m)&&fits(m,t))byName.get(t).push(m)
  }
 }
 const heading=[noun,'นัด','ชนะ','เสมอ','แพ้','ชนะ %','ฟอร์ม · ใหม่ → เก่า']
 const lines=[...byName].map(([name,all])=>{
  const form=all.slice(0,limit).map(m=>outcome(m,name))
  const w=count(form,k=>k==='W'),d=count(form,k=>k==='D'),n=form.length
  return [name,n,w,d,n-w-d,n?(100*w/n).toFixed(1):'—',form]
 }).sort((a,b)=>b[2]-a[2]||b[1]-a[1]||a[0].localeCompare(b[0]))
 exportRows=[heading,...lines.map(r=>[...r.slice(0,6),r[6].join(' ')])]
 return tablePage(lines,heading,r=>[teamLink(r[0]),...r.slice(1,6),r[6].slice(0,25).map(badge).join('')+(r[6].length>25?' …':'')],noun)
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
 const past=matches.filter(m=>ended(m)&&fits(m,a)).slice(0,limit)
 const known=past.filter(eligible),wins=count(known,m=>outcome(m,a)==='W'),draws=count(known,m=>m.winner==='draw')
 const playing=matches.filter(m=>m.status==='live'&&fits(m,a))
 const gamesAhead=matches.filter(m=>upcoming(m)&&fits(m,a)).reverse()
 const [shown,controls]=pageOf(past)
 exportRows=exportsFor(past)
 return `<section class="panel"><h2>${esc(a)}${b?' × '+esc(b):''}</h2><p class="note">มุมมองของ ${esc(a)} · นับสถิติจากผลยืนยัน ${known.length} / ${past.length} นัด</p>
 <div class="line">${view==='h2h'?link('team',{a,b:''},'ประวัติ A')+link('team',{a:b,b:''},'ประวัติ B')+link('h2h',{a:b,b:a},'สลับ A / B'):link('h2h',{a,b:''},'เปรียบเทียบ H2H')}</div></section>`+
 statBoxes([['ชนะ',wins],['เสมอ',draws],['แพ้',known.length-wins-draws],['อัตราชนะ',known.length?(100*wins/known.length).toFixed(1)+'%':'—']])+
 (playing.length?'<h3>กำลังแข่ง ณ เวลาตรวจ</h3>'+blocks(playing):'')+
 (gamesAhead.length?'<h3>นัดถัดไป</h3>'+blocks(gamesAhead.slice(0,1)):'')+
 '<h3>ประวัติการแข่งขัน</h3>'+(blocks(shown,a)||'<p class="hint">ยังไม่มีผลย้อนหลังที่ตรงกับเงื่อนไข</p>')+controls
}
function directory(ms){
 const lines=[...group(ms,league)].map(([key,g])=>{
  const m=g[0]
  return [m.competition,country(m),g.length,count(g,ended),count(g,upcoming),people(g).length,m]
 }).sort((a,b)=>b[2]-a[2])
 const h=['รายการ','ประเทศ / เขต','ทั้งหมด','จบแล้ว','ล่วงหน้า',noun]
 exportRows=[h,...lines.map(r=>r.slice(0,-1))]
 return tablePage(lines,h,r=>[leagueLink(r[6]),esc(r[1]),r[2],...['archive','next','league'].map((v,i)=>link(v,{l:league(r[6]),c:r[1]},r[3+i]))],'รายการ')
}
function quality(ms){
 const h=['แหล่งข้อมูล','รายการ','นัด','จบแล้ว','ระบุผล','สถิติ','รายชื่อ','ตรวจล่าสุด (ไทย)']
 const data=[...group(ms,m=>m.provider)].map(([name,g])=>[name,group(g,league).size,g.length,count(g,ended),count(g,m=>!!m.winner),count(g,m=>m.stats||m.periods?.length),count(g,m=>m.lineups?.length),when(Math.max(...g.map(m=>Date.parse(m.checkedAt))))])
 exportRows=[h,...data]
 $('count').textContent='แหล่งข้อมูล '+data.length+' แหล่ง'
 return sheet(h,data.map(r=>r.map(esc)))+'<div class="panel">ระบบตรวจแหล่งข้อมูลเป็นรอบรายชั่วโมง บางรายการหมุนเวียนตามรอบของผู้จัด เมื่อแหล่งข้อมูลจำกัดการเข้าถึงจะเก็บผลเดิมไว้ เวลาในตารางคือเวลาตรวจข้อมูลล่าสุดของแต่ละแหล่ง ข้อมูลรายนัดอาจมาจากรอบก่อนหน้า</div>'
}


function showDetail(m){
 const dialog=$('detail'),gameTitle=m.a+' × '+m.b
 const meta=[['วันที่',df.format(new Date(m.date))+' · '+clock(m)+(m.start?' น. เวลาไทย':'')],['สถานะ',status[state(m)]],['ผลจากต้นทาง',ended(m)?resultName(m):''],['ประเทศ / เขต',country(m)],['ฤดูกาล',year(m)],['ประเภท',role(m)],['รายการ',m.stage],['รอบ / ยก',m.round],['รุ่น / ดิวิชัน',m.division],['สนาม',m.venue],['วิธี / รูปแบบ',m.method],['รายละเอียด',m.detail],['ตรวจข้อมูล',when(m.checkedAt)]]
 const extra=Object.entries(m.stats||{}).filter(([,v])=>Array.isArray(v)&&v.length===2).map(([k,v])=>[k,...v])
 const periods=(Array.isArray(m.periods)?m.periods:[]).filter(p=>Array.isArray(p)&&p.length===2).map((p,i)=>[(code==='SN'?'เฟรม ':'ช่วง ')+(i+1),...p])
 const matrix=[...extra,...periods]
 const players=Array.isArray(m.lineups)?m.lineups:[]
 const roster=players.map((list,i)=>Array.isArray(list)&&list.length?`<h3>${esc(m[i?'b':'a'])}</h3><p>${list.map(esc).join(' · ')}</p>`:'').join('')
 dialog.setAttribute('aria-label',gameTitle)
 dialog.innerHTML=`<div class="dlg-top"><b>${leagueLink(m)}</b><button id="dismiss" aria-label="ปิดรายละเอียด">ปิด ×</button></div>
 <div class="dlg-body">${pair(m,false)}<div class="line">${pin(m)}${duel(m)}${link('team',{a:m.a,b:'',q:''},'ประวัติ A') }${link('team',{a:m.b,b:'',q:''},'ประวัติ B')}<button id="copy">แชร์นัดนี้</button></div>
 <dl>${meta.filter(([,v])=>v!=null&&v!=='').map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
 ${matrix.length?sheet(['สถิติ','A','B'],matrix.map(r=>r.map(esc))):''}
 ${roster?'<section class="panel"><h2>รายชื่อผู้เล่นในนัดนี้</h2>'+roster+'</section>':''}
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
 if(view==='team'||view==='h2h')html=historyView(ms)
 else if(view==='catalog')html=directory(ms)
 else if(view==='quality')html=quality(ms)
 else if(view==='league'){
  const {limit,fits}=choose(ms)
  html=statNote+participantTable(ms,fits,limit)
 }else if(view==='overview'){
  const completed=ms.filter(ended),next=ms.filter(upcoming).reverse()
  const obs=ms.filter(m=>m.status==='live')
  $('count').textContent=amount(ms.length)+' นัดในคลัง · '+amount(people(ms).length)+' '+noun
  exportRows=exportsFor(ms)
  html=`<section class="panel"><h2>${esc(opt.l?leagues.get(opt.l)[0].competition:title+' · ทุกรายการ')}</h2>
  <div class="line">${link('catalog',{},'เลือกรายการ') }${link('league',{},'ตารางสถิติ') }${link('team',{},'ประวัติ'+noun)}${link('h2h',{},'เปรียบเทียบ H2H')}</div></section>`+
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
  exportRows=exportsFor(list)
  const [shown,controls]=pageOf(list)
  html=(blocks(shown)||(view==='day'?nearest(ms):`<div class="hint">${view==='next'?'ยังไม่มีโปรแกรมที่ประกาศคู่แข่งขันในคลัง':view==='saved'?'ยังไม่มีคู่ที่ติดตามตามตัวกรอง':'ยังไม่มีผลที่ตรงกับตัวกรอง'}<div class="line">${link('overview',{},'ภาพรวม') }${link('catalog',{},'เลือกรายการ')}</div></div>`))+controls
 }
 $('exports').hidden=exportRows.length<2
 $('results').innerHTML=html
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
  const r=await fetch('/api/data/center-feeds/EX-'+sport+'.json.gz',{cache:'no-store',signal:AbortSignal.timeout(25000)})
  if(!r.ok)throw Error('Feed unavailable')
  const bytes=new Uint8Array(await r.arrayBuffer())
  const doc=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
  if(doc.sport!==sport||!doc.matches?.length)throw Error('Wrong archive')
  rows=doc.matches.sort((a,b)=>stamp(b)-stamp(a))
  for(const m of rows)m.text=filterText(m)
  games=new Map(rows.map(m=>[m.id,m]))
  leagues=group(rows,league)
  $('sync').textContent='ตรวจข้อมูลล่าสุด '+when(doc.checkedAt)+' เวลาไทย · เลือกสกอร์เพื่อดูรายละเอียด · บางรายการมีข้อมูลเพียงบางช่วง'
  const extra=code==='CR'?'<br>ข้อมูลบางส่วนดัดแปลงจาก <a href="https://cricsheet.org/">Cricsheet</a> · <a href="https://opendatacommons.org/licenses/by/1-0/">ODC-By 1.0</a>':''
  $('credit').innerHTML=[...new Set(rows.map(m=>esc(m.provider)))].join(' · ')+extra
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
$('query').oninput=e=>{page=1;move(view,{q:e.target.value},true)}
$('reset').onclick=()=>{page=1;$('lookup').value='';history.pushState({},'','#'+view);render()}
$('share').onclick=share
$('reload').onclick=load
$('detail').onclose=()=>{if(opt.game&&!$('detail').open)move(view,{},true)}
document.addEventListener('change',e=>{
 const t=e.target
 page=1
 if(t.id==='pick')chooseDate(t.value)
 if(t.id==='season'||t.id==='gender')move(view,{[t.id==='season'?'y':'g']:t.value,a:'',b:''})
 if(t.dataset.filter)move(view,{[t.dataset.filter]:t.value,...(t.dataset.filter==='a'?{b:''}:{})})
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
