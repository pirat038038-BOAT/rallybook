// Football is loaded only inside the football athlete view. Keep evidence
// for each season, event and transfer separate even under one player ID.
;(()=>{
'use strict'
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const norm=v=>String(v||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}\p{M}]+/gu,'')
const n=v=>Number.isFinite(v)?v.toLocaleString('en-US'):'—'
const fmt=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'})
const day=v=>v&&Number.isFinite(Date.parse(v))?fmt.format(new Date(v)):'—'
const season=x=>String(x||'').replace(/^(\d{4})-(\d{2})$/,'$1/$2')
const sortYears=xs=>[...new Set(xs.filter(Boolean))].sort().reverse()
const role={starter:'ตัวจริง',sub:'สำรองลงสนาม',played:'ลงสนาม · ไม่ระบุบทบาท',unused:'สำรองไม่ได้ลง',bench:'สำรอง · รอยืนยัน',listed:'มีชื่อในทีม'}
const pos={G:'ผู้รักษาประตู',GK:'ผู้รักษาประตู',Goalkeeper:'ผู้รักษาประตู',D:'กองหลัง',Defender:'กองหลัง',M:'กองกลาง',Midfielder:'กองกลาง',F:'กองหน้า',Forward:'กองหน้า','Centre-Back':'เซ็นเตอร์แบ็ก','Left-Back':'แบ็กซ้าย','Right-Back':'แบ็กขวา','Defensive Midfield':'กองกลางตัวรับ','Central Midfield':'กองกลางตัวกลาง','Attacking Midfield':'กองกลางตัวรุก','Left Winger':'ปีกซ้าย','Right Winger':'ปีกขวา','Centre-Forward':'กองหน้าตัวเป้า','Second Striker':'หน้าต่ำ'}
const feeds={
 'eng.fa':'เอฟเอ คัพ อังกฤษ','eng.w.fa':'เอฟเอ คัพหญิง อังกฤษ',
 'aus.1':'เอลีก ออสเตรเลีย','aus.w.1':'เอลีกหญิง ออสเตรเลีย','jpn.1':'เจลีก ญี่ปุ่น','nor.1':'เอลีเตเซเรียน นอร์เวย์','aut.1':'บุนเดสลีกา ออสเตรีย',
 'col.1':'ลีกโคลอมเบีย','bol.1':'ลีกโบลิเวีย','bra.2':'เซเรีย บี บราซิล','ksa.1':'โปรลีก ซาอุดีอาระเบีย','den.1':'ซูเปอร์ลีก เดนมาร์ก',
 'ned.2':'เอียร์สเตอดีวีซี เนเธอร์แลนด์','ind.1':'ซูเปอร์ลีก อินเดีย','arg.2':'พรีเมรา นาซิอองนาล อาร์เจนตินา','sco.2':'แชมเปียนชิป สกอตแลนด์',
 'mex.1':'ลีกา เอ็มเอ็กซ์ เม็กซิโก','per.1':'ลีกเปรู','ecu.1':'ลีกเอกวาดอร์','ven.1':'ลีกเวเนซุเอลา','rsa.1':'พรีเมียร์ชิป แอฟริกาใต้',
 'uefa.europa':'ยูฟ่า ยูโรปาลีก','uefa.europa.conf':'ยูฟ่า คอนเฟอเรนซ์ลีก','concacaf.central.american.cup':'คอนคาเคฟ เซ็นทรัล อเมริกัน คัพ',
 'afc.cup':'เอเอฟซี แชมเปียนส์ลีก ทู','eng.2':'แชมเปียนชิป อังกฤษ','eng.3':'ลีกวัน อังกฤษ','eng.4':'ลีกทู อังกฤษ','eng.5':'เนชันนัลลีก อังกฤษ',
 'bel.1':'โปรลีก เบลเยียม','ger.2':'บุนเดสลีกา 2 เยอรมนี','fra.2':'ลีกเดอซ์ ฝรั่งเศส','esp.2':'เซกุนดา สเปน','ned.1':'เอเรดิวิซี เนเธอร์แลนด์',
 'ita.2':'เซเรีย บี อิตาลี','gre.1':'ซูเปอร์ลีก กรีซ','sco.1':'พรีเมียร์ชิป สกอตแลนด์','por.1':'ปรีไมราลีกา โปรตุเกส','tur.1':'ซูเปอร์ลีก ตุรกี',
 'eng.1':'พรีเมียร์ลีก อังกฤษ','eng.w.1':'ซูเปอร์ลีกหญิง อังกฤษ','esp.1':'ลาลีกา สเปน','ita.1':'เซเรีย อา อิตาลี','ger.1':'บุนเดสลีกา เยอรมนี','fra.1':'ลีกเอิง ฝรั่งเศส','usa.1':'เมเจอร์ลีก สหรัฐฯ','arg.1':'ลีกอาร์เจนตินา','bra.1':'ลีกบราซิล','uefa.champions':'ยูฟ่า แชมเปียนส์ลีก','afc.champions':'เอเอฟซี แชมเปียนส์ลีก'}
const feedCodes={E0:'eng.1',WSL:'eng.w.1',FAC:'eng.1',WFAC:'eng.w.1',SP1:'esp.1',I1:'ita.1',D1:'ger.1',F1:'fra.1'}
const route=q=>'/sports-center.html?'+new URLSearchParams(Object.entries({hub:'athletes',sport:'FB',...q}).filter(([,v])=>v!==''&&v!=null))
const link=(q,s,c='')=>`<a data-nav class="${c}" href="${esc(route(q))}">${s}</a>`
const source=(u,s)=>typeof u==='string'&&/^(https:\/\/|\/sports-center\.html\?)/.test(u)?`<a class="fc-out" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(s)} </a>`:''
const map=(query,s='เปิดแผนที่')=>query?source('https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(query),s):''
const tel=(id,year)=>({fcClub:id,fcYear:year})
const profile=(id,club,tab,year)=>({athlete:id,fcClub:club,fcTab:tab,fcYear:year})
const table=(head,rows)=>rows.length?`<div class="ap-scroll" tabindex="0"><table><thead><tr>${head.map(t=>`<th scope="col">${esc(t)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(v=>`<td>${v}</td>`).join('')+'</tr>').join('')}</tbody></table></div>`:'<p class="fc-note">ยังไม่มีข้อมูลที่ตรงกับเงื่อนไขนี้</p>'
const card=(title,content,note='')=>`<section class="fc-card"><h3>${title}</h3>${note?`<p class="fc-note">${note}</p>`:''}${content}</section>`
const facts=items=>`<dl class="fc-facts">${items.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${v||'—'}</dd></div>`).join('')}</dl>`
const tabs=(list,selected)=>`<nav class="fc-tabs" aria-label="ข้อมูลฟุตบอล">${list.map(([k,t,q])=>link(q,t,k===selected?'active':'')).join('')}</nav>`
const opt=(v,t,selected)=>`<option value="${esc(v)}"${v===selected?' selected':''}>${esc(t)}</option>`
const select=(key,title,values,val,all='ทั้งหมด')=>`<label>${title}<select data-fc="${key}">${opt('',all,val)}${values.map(x=>Array.isArray(x)?opt(x[0],x[1],val):opt(x,x,val)).join('')}</select></label>`
const input=(v,placeholder)=>`<label>ค้นหา<input data-fc="q" type="search" placeholder="${placeholder}" value="${esc(v)}"></label>`
const tag=(text,cl='')=>`<span class="fc-tag ${cl}">${esc(text)}</span>`
const initials=name=>esc(name.split(/\s+/).filter(Boolean).slice(0,2).map(a=>Array.from(a)[0]).join('').toUpperCase())
const imgUrl=x=>/^https:\/\/(?:a\.espncdn\.com\/i\/(?:headshots|teamlogos)\/soccer\/|img\.a\.transfermarkt\.technology\/portrait\/)/.test(x||'')
const photo=(p,large=false)=>{
 const urls=[p.photo,p.portrait].filter(imgUrl)
 return `<span class="fc-photo${large?' fc-big':''}"><span aria-hidden="true">${initials(p.name)}</span>${urls.length?`<img ${large?'':'loading="lazy"'} src="${esc(urls[0])}" alt="${esc(p.name)}" referrerpolicy="no-referrer" data-spare="${esc(urls[1])}">`:''}</span>`
}
const crest=(t,id)=>photo({name:t.name,photo:/^\d+$/.test(id)?`https://a.espncdn.com/i/teamlogos/soccer/500/${id}.png`:''})
const files=new Map()
async function get(k){
 if(files.has(k))return files.get(k)
 const task=(async()=>{
  const r=await fetch('/api/data/center/data/athletes/football-'+k+'.json.gz',{cache:'no-cache'})
  if(!r.ok)throw Error('Unavailable '+k)
  const bytes=new Uint8Array(await r.arrayBuffer())
  return bytes[0]===31&&bytes[1]===139?new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
 })()
 if(/^(player|sheet)-/.test(k)){
  const parts=[...files.keys()].filter(x=>/^(player|sheet)-/.test(x))
  if(parts.length>=5)files.delete(parts[0])
 }
 files.set(k,task)
 try{return await task}catch(e){files.delete(k);throw e}
}
async function reports(ix,pid,match){
 const parts=ix.packets
 if(!parts)return get('games')
 const count=parts.count
 async function load(key){
  const block=await get(key)
  if(block.generation!==parts.generation){
   files.delete(key)
   throw Error('ข้อมูลรายนัดกำลังอัปเดต กรุณาโหลดใหม่')
  }
  return block
 }
 const fixtures=load('fixtures')
 if(pid&&match===null){
  // Must match player_bucket in stage-football-career.py.
  let bucket=0
  for(const c of pid)bucket=(bucket*31+c.codePointAt(0))%count
  const [{games},{logs}]=await Promise.all([fixtures,load('player-'+bucket)])
  return {games,logs}
 }
 const {games}=await fixtures
 const logs={}
 if(match!==null){
  const gi=games.findIndex(g=>g.id===match||g.archiveIds?.includes(match))
  if(gi>=0){
   const {sheets}=await load('sheet-'+(gi%count))
   for(const [id,i,stats] of sheets[gi]||[])logs[id]=[[gi,i,stats]]
  }
 }
 return {games,logs}
}
function clubInfo(t,id){
 const c=t.club||{},s=c.stadium||{}
 const address=typeof c.address==='string'?c.address:''
 const registered=c.addressKind==='registered'
 const place=[t.name,s.city,s.country].filter(Boolean).join(', ')
 const coords=Number.isFinite(s.lat)&&Number.isFinite(s.lon)
 const dest=coords?[s.lat,s.lon].join(','):s.address||[s.name,s.city,s.country].filter(Boolean).join(', ')
 return `<div class="fc-grid">${card('ข้อมูลสโมสร',`<strong>${esc(c.fullName||t.name)}</strong>
  ${registered?'<p><b>ที่อยู่จดทะเบียนนิติบุคคล</b><br>'+esc(c.legalName)+'</p>':''}
  <p>${address?esc(address):'ยังไม่มีที่อยู่สโมสรที่ยืนยันได้'}</p>
  ${c.founded?`<p>ก่อตั้งปี ${esc(c.founded)}</p>`:''}
  <div class="fc-actions">${link({fcClub:id,fcView:'fixtures'},'วิเคราะห์ทีมและผู้จัดการ ›')}${map(address||place,address?(registered?'แผนที่จดทะเบียน':'แผนที่สโมสร'):'ค้นหาชื่อสโมสรบนแผนที่')}${source(c.website,'เว็บไซต์สโมสร')}${source(c.source,'ที่มา')}</div>`)}
 ${card(s.observed?'สนามที่พบในนัดเหย้า':'สนามเหย้า',s.name?`<strong>${link({fcGround:s.name},esc(s.name))}</strong>
 <p>${esc(s.address||[s.city,s.country].filter(Boolean).join(' · ')||'ยังไม่มีที่อยู่ยืนยัน')}</p>
 <p>${s.capacity?'ความจุ '+n(s.capacity)+' ที่นั่ง':''}${s.opened?' · เปิดปี '+esc(s.opened):''}</p>
 ${s.details?.surface?'<p>พื้นสนาม · '+esc(s.details.surface)+'</p>':''}
 <div class="fc-actions">${source(s.details?.photo,'ภาพสนามและเครดิต')}${map(dest,coords?'พิกัดสนาม':'แผนที่สนาม')}${source(s.source,'ข้อมูลสนาม')}${s.capacitySource&&s.capacitySource!==s.source?source(s.capacitySource,'ความจุ'):''}${s.coordSource?source(s.coordSource,'พิกัด'):''}</div>`:'<p class="fc-note">ยังไม่พบสนามเหย้าที่ระบุโดยสโมสรหรือแหล่งอ้างอิง</p>')}</div>`
}
const versus=(g,side)=>[side?g.b:g.a,side?g.a:g.b]
const result=(g,i=0)=>{
 const [a,b]=i?[...g.score].reverse():g.score
 return tag(a+' – '+b,a===b?'draw':a>b?'win':'loss')
}
const ledgerLink=(g,title)=>source(g.source,title)
const asaLink=g=>g.asa?source('https://app.americansocceranalysis.com/api/v1/mls/players/xgoals?game_id='+encodeURIComponent(g.asa)+'&split_by_games=true','นาทีและสถิติ · American Soccer Analysis'):''
const lineupLink=g=>g.appearanceSource?source(g.appearanceSource,'ใบรายชื่อ · Transfermarkt'):ledgerLink(g,'ที่มา')
const dateNote=g=>g.sourceDay?' · วันที่ตามแหล่งข้อมูล':''
const refLink=g=>g.referee?link({fcRef:g.referee},esc(g.referee)):'—'
const venueLink=g=>g.venue?link({fcGround:g.venue},esc(g.venue)):'—'
const isPlayed=p=>['starter','sub','played'].includes(p.role)
const goalLabel={penalty:'จุดโทษ',goal:'ประตู',own:'เข้าประตูตัวเอง'}
const minutes=p=>[p.minutes!=null?n(p.minutes)+' นาที':p.asaMinutes!=null?n(p.asaMinutes)+' นาที (ASA รวมทดเวลา)':'',p.subEvidence==='event'?'ยืนยันจากบันทึกเปลี่ยนตัว':'',p.enter!=null?'เข้า '+timeText(p.enter)+'′':'',p.exit!=null?'ออก '+timeText(p.exit)+'′':''].filter(Boolean).join(' · ')
const stamp=p=>(p.events||[]).map(x=>`<b class="fc-event">${esc(goalLabel[x.type]||x.type)} ${esc(timeText(x.minute)||'—')}′</b>`).join(' ')
const ago=dob=>{
 if(!dob||!/^\d{4}-\d\d-\d\d$/.test(dob))return ''
 const today=new Date(Date.now()+7*3600000).toISOString().slice(0,10)
 const age=Number(today.slice(0,4))-Number(dob.slice(0,4))-(dob.slice(5)>today.slice(5))
 return age>0&&age<110?' · '+age+' ปี':''
}
function paginate(host,items,render,limit=30){
 let page=0
 function draw(){
  host.innerHTML=render(items.slice(page*limit,(page+1)*limit))+(items.length>limit?`<div class="fc-pager"><button data-page="-1" ${page?'':'disabled'}>← ก่อนหน้า</button> หน้า ${page+1} / ${n(Math.ceil(items.length/limit))} <button data-page="1" ${(page+1)*limit>=items.length?'disabled':''}>ถัดไป →</button></div>`:'')
 }
 host.onclick=e=>{
  const b=e.target.closest('button[data-page]')
  if(!b)return
  page+=Number(b.dataset.page);draw();host.scrollIntoView({block:'start'})
 }
 draw()
}
function remember(host,q){
 if(!host.isConnected)return
 const url=new URL(location.href)
 for(const [k,v] of Object.entries(q))v?url.searchParams.set(k,v):url.searchParams.delete(k)
 history.replaceState(history.state,'',url)
}
function picker(host,fn){
 for(const el of host.querySelectorAll('[data-fc]'))el[el.tagName==='INPUT'?'oninput':'onchange']=fn
}
function rosterUrl(tid,row){
 return 'https://site.api.espn.com/apis/site/v2/sports/soccer/'+row[2]+'/teams/'+tid+'/roster'+(row[7]?'?season='+row[7]:'')
}
const clubLabel=t=>[...new Set(t.feeds.map(f=>feeds[f]||f))].slice(0,2).join(' · ')||t.club?.stadium?.country||'คลังผลการแข่งขัน'
const clubName=(ix,id)=>ix.teams[id]?.name||'—'
const teamLink=(ix,id)=>link(tel(id),esc(clubName(ix,id)))
const titleOf=(v,subtitle)=>`<div class="fc-title"><h2>${esc(v)}</h2><small>${esc(subtitle)}</small></div>`
const position=v=>v==='SUB'||v==='Substitute'?'—':pos[v]||v||'—'
function coverageInfo(c){
 if(!c)return ''
 const percentage=Number.isFinite(c.coverage)?c.coverage.toFixed(2)+'%':'—'
 return '<details class="fc-coverage"><summary>ประวัติลงสนามในคลัง · '+n(c.matchesWithSheets)+' นัดที่มีใบรายชื่อ</summary>'+
  facts([['นักเตะที่ยืนยันลงเล่น',n(c.playersWithPlayed)+' / '+n(c.profiles)],['ทีมที่มีใบรายชื่อ',n(c.teamsWithSheets)],
   ['รายการที่มีใบรายชื่อ',n(c.competitionsWithSheets)],['ลงสนามยืนยันรวม',n(c.confirmed)+' ครั้ง']])+
  '<p>เทียบยอดฤดูกาลได้ '+n(c.covered)+' จาก '+n(c.expected)+' ครั้ง ('+percentage+') · ยังขาดหลักฐานเทียบยอด '+n(c.gap)+' ครั้ง · สูงกว่ายอดสรุป '+n(c.excess)+' แถว</p>'+
  '<p class="fc-note">สรุปทั้งคลังเมื่อเผยแพร่ล่าสุด · นับนักเตะหนึ่งคนต่อหนึ่งนัดที่ได้เล่น เทียบเฉพาะแถวที่มีสถิติอ้างอิง แยกทีม รายการ และฤดูกาล จำกัดตามยอดของแต่ละแถว การย้ายทีมและวิธีนับของแต่ละแหล่งอาจทำให้ยอดต่างกัน</p>'+
  '<p class="fc-note">ระบบทยอยตรวจรายงาน ESPN ทั้งปัจจุบันและย้อนหลัง ร่วมกับใบรายชื่อในคลังและข้อมูลย้อนหลังจาก '+
  '<a href="https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679" target="_blank" rel="noopener noreferrer">Player Scores รุ่น 679</a> · ดูที่มาแยกในแต่ละนัด</p></details>'
}
function directory(host,ix,p,club){
 const t=club&&ix.teams[club]
 const list=Object.entries(ix.people).filter(([,r])=>!t||r.teams.includes(club))
 const seasons=t?sortYears(list.flatMap(([id,r])=>[...(ix.totals[id]||[]),...(r.sheets||[])].filter(x=>x[0]===club).map(x=>season(x[1])))):[]
 const year=p.has('fcYear')?p.get('fcYear'):seasons[0]||''
 if(t&&year&&year!=='all'&&!seasons.includes(year))seasons.unshift(year)
 const view=t?'players':p.get('fcView')==='clubs'?'clubs':'players'
 const lead=t?`<div class="fc-teamhead">${crest(t,club)}${titleOf(t.name,clubLabel(t))}${link({fcView:'fixtures',fcClub:club},'วิเคราะห์ทีมและประวัติการแข่งขัน ›')}${link({fcView:'clubs'},'เปลี่ยนทีม ›')}</div>${clubInfo(t,club)}`:''
 const choice=t?'':tabs([['players','นักเตะ',{}],['clubs','สโมสรและสนาม',{fcView:'clubs'}],['refs','ผู้ตัดสินและสนาม',{fcView:'refs'}],['quality','คุณภาพข้อมูล',{fcView:'quality'}]],view)
 const query=p.get('fcQ')||p.get('apq')||p.get('player')||''
 const teamFilter=!t&&(p.get('team')||p.get('apt'))||''
 const positions=['ผู้รักษาประตู','กองหลัง','กองกลาง','กองหน้า']
 const showPlayers=view==='players'
 const seasonOpt=seasons.length?select('year','ฤดูกาลของรายชื่อ',seasons,year,'ทุกฤดูกาลในคลัง'):''
 host.innerHTML=choice+lead+(!t&&showPlayers?coverageInfo(ix.coverage):'')+card(t?'รายชื่อนักเตะ':showPlayers?'ค้นหานักเตะ':'ค้นหาสโมสรและสนาม',`<div class="fc-filters">${input(query,showPlayers?'ชื่อหรือหมายเลขเสื้อ':'ชื่อสโมสร เมือง หรือสนาม')}${showPlayers&&!t?`<label>ทีม / สโมสร<input type="search" data-fc="club" value="${esc(teamFilter)}" placeholder="เช่น Liverpool"></label>`:''}
 ${showPlayers?select('pos','ตำแหน่ง',positions,p.get('fcPos'))+seasonOpt+select('data','ข้อมูล',[['transfer','มีประวัติย้ายทีม'],['matches','มีนัดที่ลงเล่น'],['unconfirmed','ยังไม่มีนัดยืนยันลงเล่น'],['photo','มีรูปภาพ']],p.get('fcData')):''}
 <button type="button" data-clear>ล้าง</button></div><p class="fc-note" data-count role="status"></p><div data-rows></div>`)+`<div class="fc-actions">${link({fcClassic:1,team:t?.name},'ดูรายชื่อในคลังเดิม ›')}</div>`
 const control=k=>host.querySelector(`[data-fc="${k}"]`)
 const field=k=>control(k)?.value||''
 let rows=[]
 const teams=Object.entries(ix.teams).filter(([,v])=>v.club||v.feeds.length)
 function draw(change){
  const q=norm(field('q')),c=norm(field('club')),y=field('year'),cat=field('data')
  const filtered=showPlayers?list.flatMap(([id,r])=>{
   const rr=ix.totals[id]||[]
   const matching=c?r.teams.filter(k=>[ix.teams[k].name,...ix.teams[k].aliases,ix.teams[k].club?.fullName].some(v=>norm(v).includes(c))):null
   if(matching&&!matching.length)return []
   const row=rr.find(x=>(!t||x[0]===club)&&(!y||season(x[1])===y)&&(!matching||matching.includes(x[0])))
   const matches=(r.sheets||[]).filter(([tid,year])=>(!t||tid===club)&&(!y||year===y)&&(!matching||matching.includes(tid)))
   const apps=r.sheets?matches.reduce((sum,x)=>sum+x[2],0):r.played
   if(t&&y&&!row&&!matches.length||cat==='transfer'&&!r.moves||cat==='photo'&&!r.portrait&&!r.photo||cat==='matches'&&!apps||cat==='unconfirmed'&&apps)return []
   if(q&&!norm(r.name).includes(q)&&String(row?.[3]||'')!==q)return []
   if(field('pos')&&field('pos')!==position(row?.[4]||r.pos))return []
   const tid=club||row?.[0]||matching?.[0]||r.teams[0]
   return [{id,r,tid,row:tid===row?.[0]?row:null,apps}]
  }).sort((a,b)=>t?(Number(a.row?.[3]||999)-Number(b.row?.[3]||999)||a.r.name.localeCompare(b.r.name)):(b.r.played||0)-(a.r.played||0)||a.r.name.localeCompare(b.r.name)):
  teams.filter(([,v])=>!q||norm([v.name,...v.aliases,v.club?.fullName,v.club?.stadium?.name,v.club?.stadium?.city].join(' ')).includes(q)).sort((a,b)=>Number(!!b[1].club)-Number(!!a[1].club)||a[1].name.localeCompare(b[1].name))
  host.querySelector('[data-count]').textContent=`พบ ${n(filtered.length)} ${showPlayers?'คน':'ทีม'}`+(showPlayers?' · เลือกชื่อเพื่อดูประวัติส่วนตัวและสถิติรายนัด':' · เลือกสโมสรเพื่อเปิดรายชื่อนักเตะและแผนที่')+(t&&!y?' · รวมผู้เล่นในอดีต':t?' · รวมผู้เล่นที่พบในใบรายชื่อของฤดูกาลนี้':'')
  paginate(host.querySelector('[data-rows]'),filtered,page=>page.length?`<div class="fc-cards">${page.map(item=>{
   if(!showPlayers){
    const [id,v]=item
    return link(tel(id),crest(v,id)+`<span><b>${esc(v.name)}</b><small>${esc(clubLabel(v))}</small><small>${esc(v.club?.stadium?.name)}</small></span>`,'fc-person')
   }
   const {id,r,row,tid,apps}=item
   const line=row?.[5]||{}
   const player=link(profile(id,tid,'',y),photo(r)+`<span><b>${esc(r.name)}</b><small>${esc([!t&&clubName(ix,tid),position(row?.[4]||r.pos),r.nation].filter(Boolean).join(' · '))}</small><small>${line.apps!=null&&t&&y?n(line.apps)+' นัด · '+n(line.goals)+' ประตู':apps?n(apps)+' นัดในคลัง':r.moves?n(r.moves)+' รายการย้ายทีม':'เปิดโปรไฟล์'}</small></span>${row?.[3]?tag('#'+row[3]):''}`,'fc-person')
   if(!t||!apps)return player
   const url={...profile(id,tid,'matches',y),fcTeam:tid,fcRole:'playing'}
   return '<div class="fc-team-player">'+player+link(url,'ดูแมตช์ที่ลงเล่น '+n(apps)+' นัด · ทุกรายการ ›')+'</div>'
  }).join('')}</div>`:'<p>ลองล้างตัวกรองหรือค้นหาด้วยชื่อบางส่วน</p>',36)
  rows=showPlayers?[['ชื่อ','ทีม','ตำแหน่ง','เบอร์','วันเกิด','สัญชาติ','ฤดูกาล','ลงเล่น','ประตู'],...filtered.map(({r,tid,row})=>[r.name,clubName(ix,tid),position(row?.[4]||r.pos),row?.[3],r.dob,r.nation,row?.[1],row?.[5]?.apps,row?.[5]?.goals])]:[['สโมสร','ประเภทที่อยู่','ที่อยู่','สนาม','ความจุ'],...filtered.map(([,v])=>[v.name,v.club?.address?(v.club.addressKind==='registered'?'จดทะเบียน':'ติดต่อ'):'',v.club?.address,v.club?.stadium?.name,v.club?.stadium?.capacity])]
  if(change)remember(host,{fcQ:field('q'),fcPos:field('pos'),fcData:field('data'),fcYear:t?(y||'all'):'',apt:field('club'),team:'',fcClub:club,player:'',apq:''})
 }
 if(year==='all'&&control('year'))control('year').value=''
 host.querySelector('[data-clear]').onclick=()=>{for(const el of host.querySelectorAll('[data-fc]'))el.value='';draw(true)}
 picker(host,()=>draw(true));draw(false)
 return ()=>rows
}

// Each player's logs reference a game by array position. Only expose the stable
// source ID in public URLs, since a refresh can reorder the game packet.
const timeText=x=>String(x??'').replace(/['′\s]/g,'')
const timeOrder=x=>{
 const parts=/^(\d{1,3})(?:\+(\d{1,2}))?$/.exec(timeText(x))
 return parts?Number(parts[1])*100+Number(parts[2]||0):Infinity
}
// Club lookups may use a team's domestic league. Match filters must keep cups separate.
const competitionCodes={...feedCodes,FAC:'eng.fa',WFAC:'eng.w.fa'}
const gameYear=g=>season(g.season)||g.day.slice(0,4)
const espnMatches=(id,year)=>/^\d+$/.test(id)?'https://www.espn.com/soccer/player/matches/_/id/'+id+(/^\d{4}/.test(year)?'/season/'+year.slice(0,4):''):''
function playerLogs(history,id,rows){
 return (history?.logs[id]||[]).map(([gi,i,s])=>{
  const g=history.games[gi],tid=g[i?'bId':'aId']
  const competition=g.feed||competitionCodes[String(g.id).split('/')[0]]||g.league
  const year=gameYear(g)
  // A summary can carry only the starting year. Prefer the player's roster label.
  const r=rows.find(([team,label,feed])=>team===tid&&feed===competition&&label&&
   (season(label)===year||(/^\d{4}$/.test(year)||/^\d{4}$/.test(label))&&String(label).slice(0,4)===year.slice(0,4)))
  return {g,i,s,tid,competition,year:season(r?.[1])||year}
 }).sort((a,b)=>(b.g.start||b.g.day).localeCompare(a.g.start||a.g.day))
}
const seasonRoute=(id,[tid,label,feed],status='playing')=>({
 ...profile(id,tid,'matches',season(label)),fcTeam:tid,fcLeague:feed,fcRole:status
})
const playerFilters=p=>({fcTeam:p.get('fcTeam'),fcLeague:p.get('fcLeague'),fcRole:p.get('fcRole'),fcQ:p.get('fcQ')})
const matchReport=(g,back)=>link({fcMatch:g.id,...back},'ดูรายงานการแข่งขัน ›','fc-report-link')
const loadPlayer=ix=>async pid=>playerLogs(await reports(ix,pid,null),pid,ix.totals[pid]||[])
function matchView(host,ix,p,data){
 const key=p.get('fcMatch')
 const gi=data.games.findIndex(g=>g.id===key||g.archiveIds?.includes(key)),g=data.games[gi]
 if(!g){
  host.innerHTML=card('ไม่พบแมตช์นี้ในคลัง',link({fcView:'clubs'},'กลับไปค้นหาสโมสร'))
  return ()=>[]
 }
 const focus=p.get('fcFocus'),ids=[g.aId,g.bId],players=[[],[]],events=[]
 const name=i=>i?g.b:g.a
 const team=i=>link(tel(ids[i]),esc(name(i)))
 const history=i=>link({fcView:'fixtures',fcClub:ids[i]},'สถิติและประวัติทีม ›')
 for(const [pid,logs] of Object.entries(data.logs)){
  const item=logs.find(x=>x[0]===gi)
  if(!item||!ix.people[pid])continue
  const [,i,s]=item,person=ix.people[pid]
  const url=profile(pid,ids[i],'overview',season(g.season))
  const row={pid,i,s,person,player:link(url,esc(person.name))}
  players[i].push(row)
  for(const e of s.events||[])events.push({row,time:e.minute,type:e.type})
  if(s.exit!=null)events.push({row,time:s.exit,type:'out'})
  if(s.enter!=null)events.push({row,time:s.enter,type:'in'})
 }
 const lineup=players.flat(),selected=lineup.find(x=>x.pid===focus)
 const time=g.start&&Number.isFinite(Date.parse(g.start))?new Intl.DateTimeFormat('th-TH',{hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'Asia/Bangkok'}).format(new Date(g.start))+' น. (ไทย)':''
 const labels={...goalLabel,in:'ลงสนาม',out:'ออกจากสนาม'}
 const header=i=>`<div class="fc-side">${crest(ix.teams[ids[i]],ids[i])}<strong>${team(i)}</strong>${history(i)}</div>`
 const top=`<nav class="fc-crumb">${link({fcView:'clubs'},'สโมสรและสนาม')}${selected?' <i>›</i> '+link({...profile(selected.pid,ids[selected.i],p.get('fcTab')==='goals'?'goals':'matches',p.get('fcYear')),...playerFilters(p)},'‹ กลับไปดูประวัติ '+esc(selected.person.name)) :''} <i>›</i> รายงานการแข่งขัน</nav>
 <section class="fc-identity fc-scoreboard"><div class="fc-overline">${esc(g.league)} · ${esc(g.season)} </div>
 <div class="fc-scoreline">${header(0)}<div><b>${g.score.map(n).join(' – ')}</b><small>จบการแข่งขัน</small></div>${header(1)}</div>
 <div>${day(g.day)}${dateNote(g)} ${esc(time)}</div></section>
 <div class="fc-card fc-officials">${facts([['สนาม',venueLink(g)],['ผู้ตัดสิน',refLink(g)],['ผู้ชม',n(g.attendance)],['ที่มา',ledgerLink(g,'ต้นฉบับแมตช์')+asaLink(g)+(g.appearanceSource&&g.appearanceSource!==g.source?' '+lineupLink(g):'')+(g.refereeSource?' '+source(g.refereeSource,'ผู้ตัดสิน'):'')]])}</div>`
 const scorer=e=>e.type==='own'?1-e.row.i:e.row.i
 const hasGoal=e=>Object.hasOwn(goalLabel,e.type)
 const complete=[0,1].every(i=>events.filter(e=>hasGoal(e)&&scorer(e)===i).length===g.score[i])
 const timeLine=events.sort((a,b)=>timeOrder(a.time)-timeOrder(b.time)||Number(a.type==='in')-Number(b.type==='in')).map(e=>{
  const {row,time,type}=e
  const item=`<div class="fc-play">${row.player} ${tag(esc(labels[type]||type),type==='out'?'loss':type==='in'?'on':'win')}
  ${type==='own'?'<small>ประตูของ '+esc(name(scorer(e)))+'</small>':''}</div>`
  return `<li class="fc-moment" data-type="${hasGoal(e)?'goal':'sub'}">${row.i?'<div></div>':item}<time>${timeText(time)?esc(timeText(time))+'′':'—'}</time>${row.i?item:'<div></div>'}</li>`
 }).join('')
 const note=(g.appearanceSource?'รายชื่อที่จับคู่ได้จากคลัง Transfermarkt · อาจมีผู้เล่นที่ยังจับคู่ไม่ได้ · ':'')+(!complete?'บันทึกผู้ทำประตูไม่ครบตามสกอร์ · ':'')+'แสดงเฉพาะเหตุการณ์ที่มีบันทึก แยกตามทีมของนักเตะ'
 const timeline=events.length?card('เหตุการณ์ในเกม',`<div class="fc-event-tabs" role="group" aria-label="เลือกเหตุการณ์"><button type="button" data-event="all" aria-pressed="true">ทั้งหมด</button><button type="button" data-event="goal" aria-pressed="false">ประตู</button><button type="button" data-event="sub" aria-pressed="false">เปลี่ยนตัว</button></div>
 <div class="fc-moment fc-moment-head"><strong>${team(0)}</strong><small>นาที</small><strong>${team(1)}</strong></div>
 <ol class="fc-moments">${timeLine}</ol><p hidden data-none>ไม่มีบันทึกเหตุการณ์ประเภทนี้</p>`,note):''
 const squad=i=>{
  const groups=Object.keys(role).map(k=>{
   const entries=players[i].filter(r=>r.s.role===k).sort((a,b)=>(Number(a.s.jersey)||999)-(Number(b.s.jersey)||999))
   if(!entries.length)return ''
   return `<h4>${role[k]} · ${n(entries.length)}</h4>`+entries.map(({pid,s,player})=>{
    const details=[minutes(s),s.xg!=null?'xG '+n(s.xg):'',s.xa!=null?'xA '+n(s.xa):'',s.goals>0?n(s.goals)+' ประตู':'',s.assists>0?n(s.assists)+' แอสซิสต์':'',s.own||s.events?.some(e=>e.type==='own')?'เข้าประตูตัวเอง':'',s.yellow?'ใบเหลือง '+n(s.yellow):'',s.red?'ใบแดง '+n(s.red):''].filter(Boolean)
    return `<div class="fc-pick${pid===focus?' chosen':''}"><span>${esc(s.jersey??'–')}</span><div>${player}${details.length?'<small>'+esc(details.join(' · '))+'</small>':''}</div></div>`
   }).join('')
  }).join('')
  const starters=players[i].filter(row=>row.s.role==='starter').length
  const warning=players[i].length&&starters!==11?'รายชื่อตัวจริงไม่ครบ · ยืนยันได้ '+n(starters)+' คน':''
  return card(team(i),groups||'<p class="fc-note">ยังไม่มีรายชื่อนักเตะของทีมนี้</p>',warning)
 }
 document.title=name(0)+' – '+name(1)+' · '+g.day+' | Rallybook'
 host.innerHTML=top+'<div data-fc-center></div>'+timeline+(lineup.length?`<div class="fc-sheets">${squad(0)}${squad(1)}</div>`:card('รายชื่อผู้เล่น','<p>ยังไม่มีใบรายชื่อที่ยืนยันได้สำหรับนัดนี้</p>'))
 window.rbMatch?.mount(host.querySelector('[data-fc-center]'),{g,ix,data,gi,link,esc,n,day,clubName,role,players,focus,loadPlayer:loadPlayer(ix)})
 for(const btn of host.querySelectorAll('[data-event]'))btn.onclick=()=>{
  const type=btn.dataset.event
  for(const b of host.querySelectorAll('[data-event]'))b.setAttribute('aria-pressed',String(btn===b))
  let count=0
  for(const li of host.querySelectorAll('[data-type]')){
   li.hidden=type!=='all'&&li.dataset.type!==type
   if(!li.hidden)count++
  }
  host.querySelector('[data-none]').hidden=count>0
 }
 return ()=>[['วันแข่งขัน','รายการ','ทีม A','ทีม B','ผล','สนาม','ผู้ตัดสิน','ที่มา'],[g.day,g.league,g.a,g.b,g.score.join(' – '),g.venue,g.referee,g.source],[],
 ['ทีม','ผู้เล่น','เบอร์','สถานะ','เข้า','ออก','ประตู','แอสซิสต์','ใบเหลือง','ใบแดง','เหตุการณ์','นาทีที่ลงเล่น'],...lineup.map(({person,i,s})=>[name(i),person.name,s.jersey,role[s.role],s.enter,s.exit,s.goals,s.assists,s.yellow,s.red,(s.events||[]).map(e=>goalLabel[e.type]+' '+timeText(e.minute)).join(' / '),s.minutes])]
}

function formSummary(items,back){
 if(!items.length)return ''
 const form=items.map(({g,i})=>g.score[i]===g.score[1-i]?'D':g.score[i]>g.score[1-i]?'W':'L')
 const labels={W:['ชนะ','win'],D:['เสมอ','draw'],L:['แพ้','loss']}
 const chips=form.slice(0,10).reverse().map((v,j)=>{
  const {g}=items[Math.min(10,form.length)-j-1]
  const title=day(g.day)+' · '+g.a+' '+g.score.join(' – ')+' '+g.b
  return `<a data-nav class="fc-tag ${labels[v][1]}" title="${esc(title)}" aria-label="${esc(title+' · '+labels[v][0])}" href="${esc(route({fcMatch:g.id,...back}))}">${v}</a>`
 }).join('')
 return `<div class="fc-form"><span>ผลงาน ${Math.min(form.length,10)} นัดล่าสุด · เก่า → ใหม่</span><div>${chips}</div>
 <div>${Object.entries(labels).map(([k,[title,cl]])=>{
  const count=form.filter(x=>x===k).length
  return tag(title+' '+n(count)+' ('+(100*count/form.length).toFixed(1)+'%)',cl)
 }).join(' ')}</div><small>คำนวณจากสกอร์ที่บันทึกไว้ ${n(form.length)} นัดตามตัวกรอง</small></div>`
}
function clubFixtures(host,ix,p,id,data){
 const team=ix.teams[id]
 const items=data.games.flatMap(g=>g.aId===id||g.bId===id?[{g,i:Number(g.bId===id),competition:g.feed||competitionCodes[g.id.split('/')[0]]||g.league}]:[]).sort((a,b)=>b.g.day.localeCompare(a.g.day))
 document.title=team.name+' · ประวัติทีม | Rallybook'
 host.innerHTML=`<div class="fc-teamhead">${crest(team,id)}${titleOf(team.name,clubLabel(team))}${link(tel(id),'รายชื่อนักเตะและสนาม ›')}</div>`
 return logView(host,ix,p,items,'fixtures')
}

function logView(host,ix,p,items,type,pid){
 const years=sortYears(items.map(x=>x.year||gameYear(x.g)))
 const goals=type==='goals',official=type==='ref',ground=type==='ground',fixtures=type==='fixtures',general=ground||official||fixtures
 const ref=p.get('fcRef'),place=p.get('fcGround')
 const title=fixtures?'ประวัติการแข่งขันของทีม':goals?'ประวัติการทำประตู':official?'นัดที่ตัดสิน':ground?'นัดที่สนามนี้':'ประวัติการแข่งขัน'
 const year=p.get('fcYear')&&p.get('fcYear')!=='all'?p.get('fcYear'):''
 if(year&&!years.includes(year))years.unshift(year)
 const note=fixtures?'เลือกดูรายงานการแข่งขันเพื่อเปิดรายชื่อนักเตะและเหตุการณ์ที่บันทึกได้ในแต่ละนัด':general?'เรียงตามวันแข่งขันในเวลาไทย · รวมเฉพาะชื่อที่บันทึกตรงกันในคลัง':goals?'แสดงนาทีเมื่อมีบันทึก แยกประตูเข้าประตูตัวเองออกจากยอดทำประตู':'สกอร์ทีมของนักเตะขึ้นก่อน · มีชื่อสำรองอย่างเดียวจะไม่ถูกนับเป็นการลงสนาม'
 const teams=[...new Set(items.map(x=>x.tid).filter(Boolean))]
 if(!general&&p.has('fcTeam')&&Object.hasOwn(ix.teams,p.get('fcTeam'))&&!teams.includes(p.get('fcTeam')))teams.unshift(p.get('fcTeam'))
 const leagues=new Map()
 for(const {g,competition} of items){
  const key=competition||g.league
  if(key&&!leagues.has(key))leagues.set(key,feeds[competition]||g.league||key)
 }
 let selectedLeague=p.get('fcLeague')
 if(selectedLeague&&!leagues.has(selectedLeague)){
  // Support old bookmarks with an exact league name, without dropping a missing filter.
  const old=items.find(x=>x.g.league===selectedLeague)
  if(old?.competition)selectedLeague=old.competition
  else leagues.set(selectedLeague,Object.hasOwn(feeds,selectedLeague)?feeds[selectedLeague]:selectedLeague)
 }
 const returnLink=pid?link(profile(pid,p.get('fcClub'),'seasons'),'‹ สถิติแต่ละฤดูกาล','fc-return'):''
 host.insertAdjacentHTML('beforeend',card(title+returnLink,`<div class="fc-filters fc-log-filters">${select('year','ฤดูกาล',years,year,'ทุกฤดูกาล')}
 ${teams.length>1||p.has('fcTeam')?select('team','ทีม',teams.map(v=>[v,clubName(ix,v)]),p.get('fcTeam')):''}
 ${leagues.size>1||selectedLeague?select('league','รายการ',[...leagues].sort((a,b)=>a[1].localeCompare(b[1],'th')),selectedLeague):''}
 ${general||goals?'':select('role','สถานะ',[['playing','ลงสนาม'],...Object.entries(role)],p.get('fcRole')||'')}
 ${input(p.get('fcQ')||'',general?'ทีม รายการ หรือสนาม':'คู่แข่ง รายการ หรือสนาม')}
 <button type="button" data-clear>ล้าง</button></div>
 <div data-summary aria-live="polite"></div>${general?'<div data-fc-trends></div>':''}<div data-rows></div>`,note))
 const field=k=>host.querySelector(`[data-fc="${k}"]`)?.value||''
 let csv=[]
 function draw(change){
  const q=norm(field('q')),y=field('year'),status=field('role'),club=field('team'),league=field('league')
  const filters={fcYear:y,fcQ:field('q'),fcRole:status,fcLeague:league,fcTeam:club}
  const back=pid?{fcFocus:pid,fcTab:type,...filters}:{}
  const filtered=items.filter(({g,s,tid,year,competition})=>
   (!y||(year||gameYear(g))===y)&&(!club||club===tid)&&(!league||(competition||g.league)===league)&&
   (!q||norm([g.a,g.b,g.venue,g.league,feeds[competition],g.referee].join(' ')).includes(q))&&
   (!status||(status==='playing'?isPlayed(s):s.role===status))&&
   (!goals||s.goals>0||s.events?.length))
  const played=filtered.filter(x=>!general&&isPlayed(x.s))
  const count=key=>filtered.filter(x=>x.s?.role===key).length
  const stat=key=>{
   const known=played.filter(x=>x.s[key]!=null)
   return known.length?n(known.reduce((a,x)=>a+x.s[key],0)):'—'
  }
  const scored=filtered.reduce((a,x)=>a+x.g.score[0]+x.g.score[1],0)
  const blocks=general?[['นัด',n(filtered.length)],['ประตูรวม',n(scored)],['ประตู / นัด',filtered.length?(scored/filtered.length).toFixed(2):'—'],['รายการ',n(new Set(filtered.map(x=>x.g.league)).size)]]:
   goals?[['นัดที่พบ',n(filtered.length)],['ทำประตู',stat('goals')],['จุดโทษที่ระบุ',n(played.reduce((a,x)=>a+(x.s.events||[]).filter(e=>e.type==='penalty').length,0))],['เข้าประตูตัวเอง',n(played.reduce((a,x)=>a+(x.s.events||[]).filter(e=>e.type==='own').length,0))]]:
   [['ลงเล่น',n(played.length)],['ตัวจริง',n(count('starter'))],['สำรองลงสนาม',n(count('sub'))],...(count('played')?[['ลงสนามไม่ระบุบทบาท',n(count('played'))]]:[]),['สำรองไม่ได้ลง',n(count('unused'))],['ประตูที่พบ',stat('goals')],['แอสซิสต์ที่พบ',stat('assists')]]
  const fallback=pid&&!filtered.length?source(espnMatches(pid,y),'ตรวจรายนัดที่ ESPN'):''
  host.querySelector('[data-summary]').innerHTML=facts(blocks)+(fixtures||type==='matches'?formSummary(fixtures?filtered:played,back):'')+`<p class="fc-note">พบ ${n(filtered.length)} นัด · นับตามข้อมูลที่มีในประวัติรายนัดเท่านั้น</p>`
  if(general&&window.rbTeams)window.rbTeams.mount(host.querySelector('[data-fc-trends]'),{
   ix,p,all:items,rows:filtered,type,link,esc,n,day,clubName,loadPlayer:loadPlayer(ix),feeds
  })
  paginate(host.querySelector('[data-rows]'),filtered,rows=>rows.length?rows.map(({g,i,s,year})=>{
   const [team,opp]=versus(g,i)
   const flags=[]
   if(!general&&s.yellow)flags.push(tag('ใบเหลือง '+s.yellow,'draw'))
   if(!general&&s.red)flags.push(tag('ใบแดง '+s.red,'loss'))
   const stats=general?'':[['xG',s.xg],['xA',s.xa],['ยิง',s.shots],['เข้ากรอบ',s.onTarget],['เซฟ',s.saves],['เสียประตู',s.conceded]].filter(([,v])=>v!=null).map(([t,v])=>t+' '+n(v)).join(' · ')
   const referee=official?esc(ref):refLink(g),venue=ground?esc(place):venueLink(g)
   return `<article class="fc-row"><div class="fc-date"><b>${day(g.day)}</b><small>${esc(g.league)} · ${esc(year||g.season)}${dateNote(g)}</small></div>
   <div class="fc-fixture"><div>${general&&!fixtures?esc(team):teamLink(ix,g[i?'bId':'aId'])} ${general&&!fixtures?tag(g.score.join(' – ')):result(g,i)} ${link(tel(g[i?'aId':'bId']),esc(opp))}</div>
   ${general?'':`<small>${tag(role[s.role]||'รอยืนยัน',isPlayed(s)?'on':'')} ${esc(minutes(s))} ${flags.join(' ')}</small>
   <div>${stamp(s)}${!s.events?.length&&s.goals?tag(n(s.goals)+' ประตู','on'):''}</div>
   ${isPlayed(s)?`<small>ประตู ${n(s.goals)} · แอสซิสต์ ${n(s.assists)}${stats?' · '+stats:''}</small>`:''}`}</div>
   <div class="fc-gameinfo"><span>สนาม · ${venue}</span><span>ผู้ตัดสิน · ${referee}</span>
   <div>${matchReport(g,back)} ${general?ledgerLink(g,'ที่มา'):lineupLink(g)} ${!general&&s?.asaMinutes?asaLink(g):''} ${g.refereeSource?source(g.refereeSource,'ที่มาผู้ตัดสิน'):''}</div></div></article>`
  }).join(''):`<p class="fc-note">ยังไม่มีนัดที่ตรงกับตัวกรอง${pid?' · นับเฉพาะใบรายชื่อที่ยืนยันได้ ลองล้างตัวกรองเพื่อดูทุกนัดที่มีชื่อ':''} ${fallback}</p>`,20)
  csv=[['วันที่','ฤดูกาล','รายการ','ทีม','คู่แข่ง','สกอร์ทีม','สกอร์คู่แข่ง','สถานะ','เข้า','ออก','ประตู','แอสซิสต์','เหตุการณ์','ผู้ตัดสิน','สนาม','ที่มา','นาทีที่ลงเล่น','วันที่อ้างอิง','ที่มาใบรายชื่อ','นาทีรวมทดเวลา (ASA)','xG (ASA)','xA (ASA)','อันดับก่อนแข่ง','อันดับอ้างอิง','วิธีอ้างอิง','วันที่อ้างอิง'],
    ...filtered.map(({g,i,s,year})=>[g.day,year||g.season,g.league,...versus(g,i),g.score[i],g.score[1-i],role[s?.role],s?.enter,s?.exit,s?.goals,s?.assists,(s?.events||[]).map(x=>goalLabel[x.type]+' '+x.minute).join(' / '),g.referee,g.venue,g.source,s?.minutes,g.sourceDay?'ต้นทาง':'ไทย',g.appearanceSource||g.source,s?.asaMinutes,s?.xg,s?.xa,g.rank?.[i],g.priorRank?.[i],g.priorBasis,g.priorDate])]
  if(change)remember(host,filters)
 }
 host.querySelector('[data-clear]').onclick=()=>{for(const el of host.querySelectorAll('[data-fc]'))el.value='';draw(true)}
 picker(host,()=>draw(true));draw(false)
 return ()=>csv
}
function officials(host,ix,p,data){
 const ref=p.get('fcRef'),ground=p.get('fcGround')
 const all=link({fcView:'refs'},'ผู้ตัดสินและสนามทั้งหมด')
 if(ref||ground){
  const games=data.games.filter(g=>ref?g.referee===ref:g.venue===ground).sort((a,b)=>b.day.localeCompare(a.day))
  const title=ref?'ผู้ตัดสิน':'สนามแข่งขัน'
  host.innerHTML=`<div class="fc-actions">${all}</div>${titleOf(ref||ground,title+' · แยกตามชื่อที่รายงาน อาจพบชื่อซ้ำได้')}`
  if(ground){
   const related=Object.entries(ix.teams).filter(([,t])=>t.club?.stadium?.name===ground)
   host.insertAdjacentHTML('beforeend',related.length?related.map(([id,t])=>teamLink(ix,id)+clubInfo(t,id)).join(''):map([ground,games.find(g=>g.city)?.city].filter(Boolean).join(', '),'ค้นหาสนามบนแผนที่'))
  }else{
   const leagues=[...new Set(games.map(g=>g.league))].filter(Boolean)
   const sourceGame=games.find(g=>g.refereeSource||g.source)
   host.insertAdjacentHTML('beforeend',card('ข้อมูลการทำหน้าที่',facts([['นัดแรกที่พบ',day(games.at(-1)?.day)],['นัดล่าสุด',day(games[0]?.day)],['สนามที่พบ',n(new Set(games.map(g=>g.venue).filter(Boolean)).size)]])+`<p>${esc(leagues.slice(0,8).join(' · '))}</p>${source(sourceGame?.refereeSource||sourceGame?.source,'ที่มานัดล่าสุด')}`))
  }
  return logView(host,ix,p,games.map(g=>({g,i:0,competition:g.feed||competitionCodes[g.id.split('/')[0]]||g.league})),ref?'ref':'ground')
 }
 host.innerHTML=tabs([['players','นักเตะ',{}],['clubs','สโมสรและสนาม',{fcView:'clubs'}],['refs','ผู้ตัดสินและสนาม',{fcView:'refs'}],['quality','คุณภาพข้อมูล',{fcView:'quality'}]],'refs')+
 card('ค้นหาผู้ตัดสินและสนาม',`<div class="fc-filters">${input(p.get('fcQ')||'','พิมพ์ชื่อผู้ตัดสินหรือสนาม')}${select('category','แสดง',[['referee','ผู้ตัดสิน'],['venue','สนาม']],'')}</div><p class="fc-note" data-count></p><div data-rows></div>`)
 const db=new Map()
 for(const g of data.games)for(const field of ['referee','venue']){
  const key=g[field]
  if(!key)continue
  const id=field+':'+key
  const v=db.get(id)||{field,key,count:0,last:''}
  v.count++
  if(v.last<g.day)v.last=g.day
  db.set(id,v)
 }
 const sorted=[...db.values()].sort((a,b)=>b.count-a.count)
 const records=[]
 function draw(){
  const search=host.querySelector('[data-fc="q"]').value,q=norm(search),cat=host.querySelector('[data-fc="category"]').value
  const list=sorted.filter(r=>(!cat||r.field===cat)&&norm(r.key).includes(q))
  host.querySelector('[data-count]').textContent='พบ '+n(list.length)+' ชื่อ · นับจากรายงานการแข่งขันที่มีการระบุชื่อ'
  const heads=['ชื่อ','ประเภท','จำนวนแมตช์','นัดล่าสุด']
  paginate(host.querySelector('[data-rows]'),list,rows=>table(heads,rows.map(r=>[link(r.field==='venue'?{fcGround:r.key}:{fcRef:r.key},esc(r.key)),r.field==='venue'?'สนาม':'ผู้ตัดสิน',n(r.count),day(r.last)])))
  records.length=0;records.push(heads,...list.map(r=>[r.key,r.field==='venue'?'สนาม':'ผู้ตัดสิน',r.count,r.last]))
  remember(host,{fcQ:search})
 }
 picker(host,draw);draw()
 return ()=>records
}
function transfers(host,r,b,tm){
 const list=b?.transfers||[]
 const money=v=>Number.isFinite(v)&&v>0?'€'+n(v):v===0?'€0 ตามแหล่งข้อมูล':'ไม่ระบุค่าตัว'
 const title=['วันที่ย้าย','จาก','ไป','ค่าตัวที่รายงาน']
 const body=list.length?`<div class="fc-timeline">${list.map(v=>`<div><time>${day(v.date)}</time><div><b>${esc(v.from)}</b><span> → </span><b>${esc(v.to)}</b></div><strong class="${v.feeEur>0?'':'fc-unset'}">${money(v.feeEur)}</strong></div>`).join('')}</div>`:'<p>ยังไม่มีรายการย้ายทีมที่จับคู่กับรหัสนักเตะนี้ได้</p>'
 host.insertAdjacentHTML('beforeend',card('ประวัติการย้ายทีม',body+`<div class="fc-actions">${source(b?.url,'โปรไฟล์ Transfermarkt')}${source(tm.source,'คลังการย้ายทีม')}</div>`,
  `${n(list.length)} รายการ · คลังข้อมูลถึง ${day(tm.asOf)} · จำนวนเงินเป็นยูโรตามที่รายงาน อาจเป็นค่าประมาณหรือค่ายืมตัว ยอด €0 อาจรวมการกลับจากการยืมตัว`))
 return ()=>[title,...list.map(v=>[v.date,v.from,v.to,v.feeEur])]
}
// Group only actual player sheets. Season totals are a separate source, never synthetic fixtures.
function seasonGroups(items){
 const groups=new Map()
 for(const {tid,year,competition,g,s} of items){
  const key=JSON.stringify([tid,year,competition])
  if(!groups.has(key))groups.set(key,{row:[tid,year,competition],name:feeds[competition]||g.league,playing:0,starter:0,sub:0,listed:0})
  const group=groups.get(key)
  group.listed++
  if(isPlayed(s))group.playing++
  if(s.role==='starter'||s.role==='sub')group[s.role]++
 }
 return groups
}
function seasonsView(host,ix,id,b,tm,items){
 const groups=seasonGroups(items||[])
 const rows=ix.totals[id]||[]
 const clubSeasons=b?.seasons||[]
 const titles=['ปีเริ่มฤดูกาล','สโมสร','ลงสนาม','ประตู','แอสซิสต์','นาที','ใบเหลือง','ใบแดง']
 const title=['ฤดูกาล','สโมสร','รายการ','ลงสนาม','ตัวจริง','สำรองลงเล่น','ประตู','แอสซิสต์','ยิง','เข้ากรอบ','ใบเหลือง','ใบแดง','ที่มา']
 const counts=r=>{
  const {apps,subs,goals,assists,shots,onTarget,yellow,red}=r[5]
  return [apps,Number.isInteger(subs)&&Number.isInteger(apps)?apps-subs:null,subs,goals,assists,shots,onTarget,yellow,red]
 }
 const rowCells=(row,group,figures)=>{
  const [tid,label,feed]=row,year=season(label),available=group?.playing||0
  const name=group?.name||feeds[feed]||feed
  const url=seasonRoute(id,row,group&&!available?'':'playing')
  const context=esc([year,clubName(ix,tid),name].join(' · '))
  const yearLink=year&&(group||!items)?link(url,esc(year)):esc(year||'ไม่ระบุ')
  const summary=figures[0]
  const mismatch=Number.isInteger(summary)&&summary!==available
  const info=mismatch?`<small>ยอดสรุป ${n(summary)} นัด</small>`:''
  const outside=items&&(!group||mismatch)?source(espnMatches(id,year),'แมตช์ที่ ESPN'):''
  const action=group||!items?
   link(url,`<span aria-label="ดูแมตช์ ${context}">${!items?'ดูแมตช์':available?'ดูแมตช์ '+n(available):'มีชื่อ '+n(group.listed)} ›</span>`,'fc-watch')+(items&&mismatch?info:''):
   '<span class="fc-missing">ยังไม่มีรายนัด</span>'
  const numbers=figures.map((value,j)=>{
   const status=['playing','starter','sub'][j]
   if(!status||!group?.[status]||!Number.isInteger(value)||value<=0)return n(value)
   const text=esc(title[j+3]+' · เปิดดูได้ '+n(group[status])+' นัด')
   return link(seasonRoute(id,row,status),`<span title="${text}" aria-label="${text} · ${context}">${n(value)}</span>`,'fc-count')
  })
  return [yearLink,`<div class="fc-season-link">${action}${outside}</div>`,teamLink(ix,tid),esc(name),...numbers]
 }
 const nav=rows.map(row=>{
  const key=JSON.stringify([row[0],season(row[1]),row[2]])
  const group=groups.get(key)
  groups.delete(key)
  return [...rowCells(row,group,counts(row)),source(rosterUrl(row[0],row),'ESPN')]
 })
 const extra=[...groups.values()].map(g=>[...rowCells(g.row,g,[g.playing,g.starter,g.sub]),n(g.listed)])
 const headings=['ฤดูกาล','รายนัด',...title.slice(1)]
 const all=link({...profile(id,null,'matches'),fcRole:items?.some(x=>isPlayed(x.s))?'playing':''},'ดูแมตช์ทุกฤดูกาล ›','fc-return')
 const note='กดดูแมตช์เพื่อเปิดนัดที่ลงเล่น หรือกดตัวเลขในคอลัมน์ตัวจริงและสำรองเพื่อแยกตามบทบาท'
 const audit='ปุ่มแสดงจำนวนที่พบในรายงานของสโมสรนี้ · ยอด ESPN อาจรวมหลายสโมสรในฤดูกาลเดียวกัน · ตัวจริงเท่ากับลงสนามหักสำรองลงเล่น · — คือไม่ทราบ'
 const sources=items?.some(x=>x.g.appearanceSource)?'<p class="fc-note">รวมใบรายชื่อจากคลัง Transfermarkt ที่จับคู่ได้ · วันที่ที่ไม่ทราบเวลาเริ่มแข่งใช้วันที่ของแหล่งข้อมูล</p>':''
 const main=nav.length?table(headings,nav)+`<p class="fc-note">${audit}</p>`:'<p class="fc-note">ยังไม่มียอดสรุปรายฤดูกาลจาก ESPN</p>'
 const other=extra.length?card('รายนัดเพิ่มเติมในคลัง',table([...headings.slice(0,7),'มีชื่อทั้งหมด'],extra),'รายการที่ยังไม่มียอดสรุปฤดูกาล · นับเฉพาะรายงานที่พบ ยอดมีชื่อทั้งหมดรวมสำรองที่ไม่ได้ลง'):''
 host.insertAdjacentHTML('beforeend',card('สถิติแต่ละฤดูกาล'+all,main+sources,items?note:'โหลดรายงานรายนัดไม่สำเร็จ กดดูแมตช์เพื่อลองอีกครั้ง')+other+
  (tm?card('เส้นทางค้าแข้งในระดับสโมสร',table(titles,clubSeasons.map(([y,c,...values])=>[esc(y),esc(c),...values.map(n)]))+source(tm.source,'ที่มาสถิติรายสโมสร'),`รวมการแข่งขันสโมสรที่บันทึกในคลัง Transfermarkt ถึง ${day(tm.asOf)} · มีรายการซ้ำกับตาราง ESPN จึงแสดงแยกกัน`):'<p class="fc-note">โหลดข้อมูลสโมสรจาก Transfermarkt ไม่สำเร็จ</p>'))
 return ()=>[title,...rows.map(row=>[season(row[1]),clubName(ix,row[0]),feeds[row[2]]||row[2],...counts(row),rosterUrl(row[0],row)]),[],titles,...clubSeasons]
}

function playerView(host,ix,id,p,club,tm,history){
 const r=ix.people[id],b=tm?.players[id]
 const rows=ix.totals[id]||[]
 const tid=club&&r.teams.includes(club)?club:rows[0]?.[0]||r.teams[0]
 const t=ix.teams[tid]
 const year=p.get('fcYear')||''
 const context=year&&year!=='all'?rows.find(x=>x[0]===tid&&season(x[1])===year):rows.find(x=>x[0]===tid)
 const stats=context?.[5]
 const items=playerLogs(history,id,rows)
 const list=[['overview','ประวัติส่วนตัว'],['seasons','เส้นทางค้าแข้ง'],['moves','การย้ายทีม'],['goals','ประวัติประตู'],['matches','ประวัติรายนัด'],['analysis','กราฟและเปรียบเทียบ'],['club','สโมสรและสนาม']]
 const tab=list.some(x=>x[0]===p.get('fcTab'))?p.get('fcTab'):'overview'
 const meta=[position(b?.position||r.detail||context?.[4]||r.pos),r.nation,context?.[1]&&'ฤดูกาล '+season(context[1])].filter(Boolean)
 const cross=profile(id,tid,'overview',year)
 const nav=list.map(([k,v])=>[k,v,{...profile(id,tid,k,year),...(['matches','goals','analysis'].includes(k)?playerFilters(p):{})}])
 const espn=/^\d+$/.test(id)?'https://www.espn.com/soccer/player/_/id/'+id:''
 const bio=[['วันเกิด',esc(day(r.dob)+ago(r.dob))],['สัญชาติ',esc(r.nation)],['สถานที่เกิด',esc([b?.cityOfBirth,b?.countryOfBirth||r.country].filter(Boolean).join(', '))],['ตำแหน่ง',esc(position(b?.position||r.pos))],
   ['ส่วนสูง',r.height||b?.heightCm?n(r.height||b.heightCm)+' ซม.':''],['น้ำหนัก',r.weight?n(r.weight)+' กก.':''],['เท้าถนัด',({left:'ซ้าย',right:'ขวา',both:'ทั้งสองเท้า'})[b?.foot]],['หมายเลขในทีม',esc(context?.[3])]]
 const labels=[['ลงสนาม','apps'],['ตัวจริง','starts'],['สำรองลงเล่น','subs'],['ประตู','goals'],['แอสซิสต์','assists']]
 const value=(obj,key)=>key==='starts'?(Number.isInteger(obj.apps)&&Number.isInteger(obj.subs)?obj.apps-obj.subs:null):obj[key]
 document.title=r.name+' · ประวัตินักฟุตบอล | Rallybook'
 host.innerHTML=`<nav class="fc-crumb">${link({},'นักเตะทั้งหมด')}<i>›</i>${link(tel(tid,year),esc(t.name))}<i>›</i><b>${esc(r.name)}</b></nav>
 <section class="fc-identity">${photo(r,true)}
 <div class="fc-bio"><div class="fc-overline">FOOTBALL &nbsp; / &nbsp; PLAYER PROFILE</div><h2>${esc(r.name)} ${context?.[3]?`<span>#${esc(context[3])}</span>`:''}</h2>
 <div>${link(tel(tid,year),esc(t.name))} · ${esc(meta.join(' · '))}</div>
 ${r.teams.length>1?`<label>ดูข้อมูลในทีม <select data-context>${r.teams.map(k=>opt(k,clubName(ix,k),tid)).join('')}</select></label>`:''}</div>
 <div class="fc-linkset">${link(tel(tid,year),'รายชื่อทีม ›')}${source(espn,'ESPN')}</div></section>
 ${tabs(nav,tab)}`
 const selectTeam=host.querySelector('[data-context]')
 if(selectTeam)selectTeam.onchange=()=>{
  const a=document.createElement('a')
  a.href=route({...profile(id,selectTeam.value,tab),fcTeam:['goals','matches','analysis'].includes(tab)?selectTeam.value:null})
  a.dataset.nav='';host.append(a);a.click();a.remove()
 }
 if(tab==='analysis'&&window.rbPlayerLab){
  host.insertAdjacentHTML('beforeend','<div data-fc-analysis></div>')
  return window.rbPlayerLab.mount(host.querySelector('[data-fc-analysis]'),{ix,p,id,items,loadPlayer:loadPlayer(ix),link,esc,n,day,clubName,role})
 }
 if(tab==='matches'||tab==='goals')return logView(host,ix,p,items,tab,id)
 if(tab==='moves')return transfers(host,r,b,tm)
 if(tab==='seasons')return seasonsView(host,ix,id,b,tm,history?items:null)
 if(tab==='club'){
  host.insertAdjacentHTML('beforeend',clubInfo(t,tid))
  return ()=>[['ทีม','ประเภทที่อยู่','ที่อยู่','สนาม','ความจุ','ละติจูด','ลองจิจูด'],[t.name,t.club?.address?(t.club.addressKind==='registered'?'จดทะเบียน':'ติดต่อ'):'',t.club?.address,t.club?.stadium?.name,t.club?.stadium?.capacity,t.club?.stadium?.lat,t.club?.stadium?.lon]]
 }
 const figures=rows.filter(x=>Number.isInteger(x[5].apps))
 const latest=b?.transfers?.[0]
 const career=b?.seasons||[]
 const statText=stats?.apps!=null?`<section class="fc-card fc-current"><div class="fc-heading"><h3>ผลงานในรายการ</h3><span>${esc(feeds[context[2]]||context[2])} · ${esc(season(context[1]))}</span></div>${facts(labels.map(([t,k])=>[t,n(value(stats,k))]))}
 <div class="fc-tail">${source(rosterUrl(tid,context),'ESPN · ตรวจข้อมูล '+day(context[6]))}${link(seasonRoute(id,context),'ดูแมตช์ ›','fc-watch')}${link(profile(id,tid,'seasons',year),'ดูทุกฤดูกาล →')}</div></section>`:''
 const chart=figures.filter(x=>x[0]===tid).slice(0,6).reverse()
 const field=position(context?.[4]||r.pos)==='ผู้รักษาประตู'?'saves':'goals'
 const max=Math.max(1,...chart.map(x=>x[5][field]||0))
 const trend=chart.length?card(field==='goals'?'ประตูรายฤดูกาล':'เซฟรายฤดูกาล',`<div class="fc-chart">${chart.map(x=>`<div><span>${esc(season(x[1]))}</span><div><i style="width:${(x[5][field]||0)*100/max}%"></i></div><b>${n(x[5][field])}</b></div>`).join('')}</div>${link(profile(id,tid,'goals'),'ประวัติการทำประตู →')}`,esc(t.name)+' · '+esc(feeds[chart[0][2]]||chart[0][2])):''
 const cap=b?.caps!=null||b?.internationalGoals!=null?`<p class="fc-note">ทีมชาติ · ลงเล่น ${n(b.caps)} นัด · ทำ ${n(b.internationalGoals)} ประตู · คลังถึง ${day(tm.asOf)}</p>`:''
 const move=latest?card('ย้ายทีมล่าสุดที่พบ',`<div class="fc-transfer"><small>${day(latest.date)}</small><strong>${esc(latest.from)} → ${esc(latest.to)}</strong>
 <b>${latest.feeEur>0?'€'+n(latest.feeEur):latest.feeEur===0?'€0 ตามแหล่งข้อมูล':'ไม่ระบุค่าตัว'}</b></div>${link(profile(id,tid,'moves',year),'ดูการย้ายทีม '+n(b.transfers.length)+' รายการ →')}`,'ค่าตัวตามรายงาน · คลังถึง '+day(tm.asOf)):''
 host.insertAdjacentHTML('beforeend',statText+card('ประวัติส่วนตัว',facts(bio)+cap+`<div class="fc-actions">${source(espn,'ESPN')}${source(b?.url,'Transfermarkt')}${b?source(tm.source,'ข้อมูลอ้างอิง'):''}</div>`)+
  `<div data-fc-bio></div><div class="fc-grid">${trend}${move}</div>`+
  (career.length?card('ผลงานสโมสรล่าสุดในคลัง',table(['ปีเริ่มฤดูกาล','ทีม','ลงสนาม','ประตู','แอสซิสต์','นาที'],career.slice(0,4).map(([y,c,...v])=>[esc(y),esc(c),...v.slice(0,4).map(n)]))+link(profile(id,tid,'seasons',year),'เปิดเส้นทางค้าแข้งทั้งหมด →'),'รวมรายการสโมสรที่ตรวจสอบได้ · คลังถึง '+day(tm.asOf)):'')+
  `<div class="fc-actions">${link({fcClassic:1,player:r.name,team:t.name,athlete:espn?id:''},'ประวัติและกราฟจากคลังเดิม ›')}${link({...cross,fcTab:'club'},'สนามและที่อยู่สโมสร ›')}</div>`)
 window.rbBio?.mount(host.querySelector('[data-fc-bio]'),{id,ix,profile:b,link,esc,n,day,clubName})
 return ()=>[['ชื่อ','ทีม',...bio.map(x=>x[0]),'ฤดูกาล',...labels.map(([t])=>t)],[r.name,t.name,day(r.dob),r.nation,[b?.cityOfBirth,b?.countryOfBirth||r.country].filter(Boolean).join(', '),position(b?.position||r.pos),r.height||b?.heightCm,r.weight,b?.foot,context?.[3],context?.[1],...labels.map(([,k])=>value(stats||{},k))]]
}
function identifyClub(ix,p){
 const id=p.get('fcClub'),q=norm(p.get('team')),code=p.get('fcCode')
 if(id&&Object.hasOwn(ix.teams,id))return id
 if(!q)return ''
 const candidates=Object.keys(ix.teams).filter(k=>{
  const t=ix.teams[k]
  return [t.name,...t.aliases,t.club?.archiveName].some(t=>norm(t)===q)
 })
 const relevant=candidates.filter(k=>code&&(ix.teams[k].club?.league===code||ix.teams[k].feeds.includes(feedCodes[code])))
 if(relevant.length===1)return relevant[0]
 return candidates.length===1?candidates[0]:''
}
async function mount(host,p,force){
 if(force)files.clear()
 const ix=await get('index')
 if(!host.isConnected)return []
 const view=p.get('fcView'),tab=p.get('fcTab')
 const officialsPage=view==='refs'||p.get('fcRef')||p.get('fcGround')
 let club=identifyClub(ix,p),id=p.get('athlete'),name=p.get('player')
 if(id&&!Object.hasOwn(ix.people,id))throw Error('Use historical football directory')
 if(!id&&name){
  const matches=Object.entries(ix.people).filter(([,r])=>norm(r.name)===norm(name)&&(!club||r.teams.includes(club))&&(!p.get('team')||club||r.teams.some(t=>norm(ix.teams[t].name)===norm(p.get('team')))))
  if(matches.length===1)id=matches[0][0]
  else if(!matches.length)throw Error('Use legacy season record')
 }
 const sheet=p.has('fcMatch'),fixtures=club&&view==='fixtures'
 const needGames=sheet||fixtures||officialsPage||id&&['goals','matches','analysis'].includes(tab)
 const [packet,archive]=await Promise.all([
  needGames?reports(ix,id,p.get('fcMatch')):id&&tab==='seasons'?reports(ix,id,null).catch(()=>null):null,
  id&&!needGames&&tab!=='club'?get('transfers').catch(e=>{if(tab!=='seasons')throw e;return null}):null
 ])
 if(!host.isConnected)return []
 host.classList.add('rb-ath','fc')
 host.addEventListener('error',ev=>{
  const im=ev.target
  if(im.tagName!=='IMG')return
  if(imgUrl(im.dataset.spare)){im.src=im.dataset.spare;delete im.dataset.spare}
  else im.remove()
 },true)
 if(view==='quality'&&window.rbQuality){
  host.innerHTML=tabs([['players','นักเตะ',{}],['clubs','สโมสรและสนาม',{fcView:'clubs'}],['refs','ผู้ตัดสินและสนาม',{fcView:'refs'}],['quality','คุณภาพข้อมูล',{fcView:'quality'}]],view)+'<div data-quality></div>'
  return window.rbQuality.mount(host.querySelector('[data-quality]'),{ix,p,link,esc,n,day,clubName,feeds,loadQuality:()=>get('quality')})
 }
 if(sheet)return matchView(host,ix,p,packet)
 if(fixtures)return clubFixtures(host,ix,p,club,packet)
 if(officialsPage)return officials(host,ix,p,packet)
 if(id)return playerView(host,ix,id,p,club,archive,packet)
 return directory(host,ix,p,club)
}
async function addReports(rows,force){
 const football=rows.filter(r=>r.code==='FB'&&r.date&&r.id)
 if(!football.length)return
 if(force)files.delete('days')
 let days
 try{days=await get('days')}catch{return}
 for(const row of football){
  const id=String(row.id).replace(/^espn-football-/,'')
  if((id.includes('/')||/^espn-football-\d+$/.test(row.id)||row.provider==='ESPN')&&days[row.date]?.includes(id)){
   row.fcReport=id
  }
 }
}
window.rbFootballCareer={mount,addReports}
})()
