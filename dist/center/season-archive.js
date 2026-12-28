// Filter the small season index first. Only download match packets for a selected season.
;(()=>{
'use strict'
const basis={source:'ฤดูกาลจากต้นทาง',catalog:'ฤดูกาลตามทะเบียนลีก',year:'ปีแข่งขัน'}
const genders={men:'ชาย',women:'หญิง',male:'ชาย',female:'หญิง',mixed:'ผสม'}
const describe=r=>genders[(r.gender||'').toLowerCase()]||(!r.gender||r.gender==='Unknown'?'':r.gender)
const label=r=>(r.basis==='year'?'ปี ':'')+r.season
const tableTypes={provider:'ตารางจากต้นทาง',computed:'ตารางคำนวณ',summary:'สรุปผลงาน'}
const matchBasis=r=>r.dateBasis==='source'?'วันที่ตามต้นทาง':r.start?'เวลาไทย':'ไม่ระบุเวลาเริ่ม'
const validSource=v=>typeof v==='string'&&/^https:\/\/[\w.-]+(?:[/?#]|$)/.test(v)
const tableOnly=m=>!!m&&m.total===0&&!!m.tableKind
const methods={table:'พบเฉพาะตารางจากต้นทาง',alias:'จับคู่กับชื่อเดิม',source:'พบผลจากแหล่งข้อมูล',native:'เชื่อมกับข้อมูลลีกโดยตรง'}
function standings({table,m,banner,matches,e,select,num,$,country,sports,stamp,built,open,entry}){
 const groups=(table?.groups||[]).map(g=>({title:g.title||'',rows:g.rows.filter(r=>matches(g.title,r[1]))})).filter(g=>g.rows.length)
 const type=table?.type||m.tableKind
 const typeName=tableTypes[type]||'ตารางคะแนน'
 const n=groups.reduce((total,g)=>total+g.rows.length,0)
 const provider=table?.provider||'Rallybook'
 const source=validSource(table?.source)?table.source:''
 const checked=table?.checkedAt&&Number.isFinite(Date.parse(table.checkedAt))?stamp(table.checkedAt):''
 const who=source?`<a href="${e(source)}" target="_blank" rel="noopener noreferrer">${e(provider)} ↗</a>`:e(provider)
 const note=m.partial==='podium'?'มีเฉพาะแชมป์และรองแชมป์ตามที่ต้นทางเผยแพร่':tableOnly(m)?'มีเฉพาะตารางที่ต้นทางเผยแพร่ ยังไม่มีข้อมูลผลการแข่งขันรายนัดสำหรับฤดูกาลนี้':type==='provider'?'ลำดับและคะแนนตามตารางของต้นทาง อาจต่างจากผลรายนัดในคลัง':
  type==='computed'?'คำนวณจากผลที่มีในคลัง ข้อมูลอาจไม่ครบหรือใช้เกณฑ์ตัดสินต่างจากผู้จัด จึงไม่ใช่ตารางทางการ':
  'สรุปเฉพาะผลที่มีในคลัง อาจไม่ครบทุกรอบและไม่ใช่อันดับทางการ'
 const heads=[type==='summary'?'ลำดับ':'อันดับ','ทีม / ผู้แข่งขัน','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','คะแนน','ชนะ %']
 const sourceLine=`<div class="sn-legend"><div><b>${typeName}</b> · ${who}${checked?' · ตรวจเมื่อ '+e(checked)+' น. ไทย':''}</div><span>${note}</span></div>`
 const line=r=>tableOnly(m)?e(r):select({...open(m),q:r},e(r))
 const fmt=(value,i)=>value==null||value===''?'—':i===9&&Number.isFinite(value)?value.toLocaleString('th-TH',{maximumFractionDigits:2})+'%':e(value)
 const markup=g=>{
  const indices=heads.map((_,i)=>i).filter(i=>i===1||g.rows.some(r=>r[i]!=null&&r[i]!==''))
  const heading=g.title||typeName
  return `<section class="box sn-group"><div class="sn-group-top"><h3>${e(heading)}</h3><small>${num(g.rows.length)} ทีม / ผู้แข่งขัน</small></div>
    <div class="sn-scroll" tabindex="0" role="region" aria-label="${e(heading)}">
    <table aria-label="${e(heading)}"><thead><tr>${indices.map(i=>`<th scope="col" class="sc-${i}">${heads[i]}</th>`).join('')}</tr></thead>
    <tbody>${g.rows.map(r=>'<tr>'+indices.map(i=>i===1?`<th scope="row" class="sc-1">${line(r[1])}</th>`:`<td class="sc-${i}">${fmt(r[i],i)}</td>`).join('')+'</tr>').join('')}</tbody></table></div></section>`
 }
 $('total').innerHTML=select(entry(m),'← ทุกฤดูกาลของลีกนี้')+' · '+typeName+' · '+num(n)+' แถว'
 $('results').innerHTML=banner+(table?sourceLine:'')+(n?
   `<p class="sn-note">${tableOnly(m)?'':'เลือกชื่อเพื่อดูรายนัดของทีมหรือผู้แข่งขัน · '}ขีดหมายถึงไม่มีข้อมูล</p>`+groups.map(markup).join(''):
   `<div class="empty">${table?'ไม่พบทีมตามคำค้น':'ยังไม่มีตารางสำหรับฤดูกาลนี้'}${select(open(m),tableOnly(m)?'แสดงตารางทั้งหมด':'ดูผลรายนัด')}</div>`)
 if(!n)return []
 return ()=>[['กีฬา','ประเทศ','ลีก / รายการ','ประเภท','ฤดูกาล / ปี','กลุ่ม',...heads,'ประเภทตาราง','แหล่งข้อมูล','ลิงก์ต้นทาง','ตรวจตาราง (ไทย)','หมายเหตุ','ข้อมูล ณ เวลาไทย'],
  ...groups.flatMap(g=>g.rows.map(row=>[sports[m.code][1],country(m),m.league,describe(m),m.season,g.title,...heads.map((_,i)=>row[i]??''),typeName,provider,source,checked,note,stamp(built)]))]
}
const cache=new Map()
let directory
function clear(){directory=null;cache.clear()}
async function load(p,fetchData,bust){
 const list=directory||await fetchData('seasons',bust)
 directory=list
 // Resolve only a unique league or edition. Do not guess across divisions.
 if(p.get('league')&&!p.get('division')&&!p.has('edition')){
  const matches=list.seasons.filter(m=>(!p.get('sport')||m.code===p.get('sport'))&&m.league===p.get('league')&&(!p.get('country')||m.country===p.get('country')))
  if(new Set(matches.map(m=>m.division)).size===1){
   p.set('division',matches[0].division)
   const day=p.get('carryDay'),onDay=day&&matches.filter(m=>m.first<=day&&day<=m.last)
   if(onDay?.length===1)p.set('edition',onDay[0].id)
  }else if(!p.has('q'))p.set('q',p.get('league'))
  p.delete('league')
  if(p.toString()&&new URLSearchParams(location.search).get('league')===matches[0]?.league&&new URLSearchParams(location.search).get('hub')==='seasons')history.replaceState(history.state,'',location.pathname+'?'+p)
 }
 const id=p.get('edition')
 const active=id&&list.seasons.find(x=>x.id===id&&(!p.get('sport')||p.get('sport')===x.code)&&(!p.get('division')||p.get('division')===x.division))
 if(!active)return {...list,active:null}
 const chunks=await Promise.all(active.parts.map(async file=>{
  if(!/^sn-[A-Z]{2,3}-[0-9]{3,}$/.test(file))throw Error('Season packet name')
  if(!cache.has(file)){
   const pack=await fetchData(file,bust)
   if(cache.size>4)cache.delete(cache.keys().next().value)
   cache.set(file,pack)
  }
  return cache.get(file)
 }))
 const rows=chunks.flatMap(pack=>pack[id]||[])
 const table=chunks[0]?._tables?.[id]||null
 if(rows.length!==active.total||rows.some(r=>!r?.id)||new Set(rows.map(r=>r.id)).size!==rows.length){
  clear()
  throw Error('Season index changed')
 }
 return {...list,active,rows,table}
}
function choose(value){
 const p=new URLSearchParams(location.search)
 const current=p.get('range')
 const selected=value&&p.has('division')&&directory?.seasons.find(s=>s.id===value)
 const range=tableOnly(selected)?'table':['history','timed'].includes(current)&&(!selected||selected[current])?current:null
 return {day:null,range,q:null,season:p.has('division')?null:value,edition:p.has('division')?value:null}
}
function draw({p,code,$,num,escape:e,sports,select,fixture,date,time,stamp,state,states,phase,reset,country,options,icon,path,priceHistory}){
 const {seasons,rows,active,empty=[],linked=[],recovery={},table,built}=window.rbYears.index
 const area=p.get('country')||'',division=p.get('division')||'',year=p.get('season')||''
 const q=(p.get('q')||'').toLowerCase().trim(),day=p.get('day')||'',range=tableOnly(active)||p.get('range')==='standings'?'table':p.get('range')||''
 const eligible=r=>!code||r.code===code
 const inCountry=r=>eligible(r)&&(!area||country(r)===area)
 const specific=r=>inCountry(r)&&(!division||r.division===division)
 const inScope=seasons.filter(specific)
 const labelDiv=r=>[r.league,describe(r),!area&&country(r),!code&&sports[r.code][1]].filter(Boolean).join(' · ')
 const entry=r=>({...reset,sport:r.code,country:country(r),division:r.division})
 const priceView=range==='history'||range==='timed'
 const open=r=>({...entry(r),edition:r.id,range:tableOnly(r)?'table':priceView&&r[range]?range:null})
 const tablePath=r=>({...open(r),range:'table'})
 const tableLink=r=>select(tablePath(r),r.tableKind==='summary'?'สรุปผลงาน →':'ตารางคะแนน →')
 const link=(r,title)=>select(open(r),title)
 const title=r=>[sports[r.code][1],country(r),describe(r)].filter(Boolean).join(' · ')
 const byName=(a,b)=>a[1].localeCompare(b[1],'th')
 const optionList=(id,pairs,value,placeholder)=>{
  const key=[built,code,area,id==='season'?division:'',id].join('/')
  if($(id).dataset.scope!==key||!$(id).options.length){
   $(id).innerHTML=`<option value="">${placeholder}</option>`+pairs.map(([v,t])=>`<option value="${e(v)}">${e(t)}</option>`).join('')
   $(id).dataset.scope=key
  }
  $(id).value=value
 }
 const sportRows=seasons.filter(eligible)
 options('country',sportRows.concat(empty.filter(eligible),linked.filter(eligible)).map(country),area,'ทุกประเทศ')
 const divisions=new Map()
 for(const r of sportRows)if(inCountry(r))divisions.set(r.division,labelDiv(r))
 optionList('league',[...divisions].sort(byName),division,'ทุกลีกและรายการ')
 const years=division?inScope.map(r=>[r.id,label(r)]):[...new Set(inScope.map(r=>r.season))].sort((a,b)=>b.localeCompare(a,'th',{numeric:true})).map(y=>[y,y])
 optionList('season',years,division?p.get('edition')||'':year,'ทุกฤดูกาล')
 $('day').parentNode.hidden=!active||range==='table'
 $('day').value=day
 $('q').placeholder=active&&range==='table'?'ค้นหาทีม ผู้แข่งขัน หรือกลุ่ม':active?'ทีม นักกีฬา รอบ แหล่งข้อมูล':'ค้นหาลีก ประเทศ หรือฤดูกาล'
 $('strip').innerHTML=''
 $('pages').innerHTML=''
 const paginate=(list,size)=>{
  const max=Math.max(1,Math.ceil(list.length/size))
  const page=Math.min(max,Math.max(1,parseInt(p.get('page'))||1))
  if(max>1)$('pages').innerHTML=(page>1?select({page:1},'หน้าแรก')+select({page:page-1},'← ก่อนหน้า'):'')+`<span>หน้า ${num(page)} / ${num(max)}</span>`+(page<max?select({page:page+1},'ถัดไป →')+select({page:max},'หน้าสุดท้าย'):'')
  return list.slice((page-1)*size,page*size)
 }
 const filters=items=>Object.entries(items).map(([k,t])=>select({range:k||null,...(k==='table'||range==='table'?{day:null,q:null}:{})},t,k===range)).join('')
 const noData=()=>`<div class="empty">ไม่พบข้อมูลตามตัวกรอง${select(reset,'กลับไปดูทุกฤดูกาล')}</div>`
 const matches=(...args)=>!q||args.join(' ').toLowerCase().includes(q)
 if(p.get('edition')&&!active){
  $('range').innerHTML=$('total').innerHTML=''
  $('results').innerHTML=noData()
  return []
 }
 if(active){
  const m=active
  $('strip').innerHTML=inScope.map(r=>select(range==='table'&&r.tableKind?tablePath(r):open(r),e(label(r))+`<b>${tableOnly(r)?'เฉพาะตาราง':num(r.total)+' นัด'}</b>`,r.id===m.id)).join('')
  const selected=$('strip').querySelector('.selected')
  if(selected)$('strip').scrollLeft=selected.offsetLeft-$('strip').offsetLeft-12
  const filtered=range==='table'?rows:rows.filter(r=>(!day||day===r.date)&&matches(r.a,r.b,r.round,r.stage,r.venue,r.referee,r.provider,r.book,r.history?.book,r.history?.provider,r.id,r.date))
  const status=(r,k)=>!k||(k==='history'?priceHistory.complete(r):k==='timed'?priceHistory.timed(r):k==='priced'?priceHistory.priced(r):k==='missing'?!priceHistory.priced(r):k==='review'?['unconfirmed','postponed','cancelled'].includes(state(r)):state(r)===k)
  const counts={'':'ทั้งหมด',completed:'จบแล้ว',scheduled:'ล่วงหน้า',live:'สด',review:'รอตรวจ / ยกเลิก',priced:'มีราคา',history:'ราคาเปิด–ปิด',timed:'มีเวลาเปิด–ปิดครบ',missing:'ไม่มีราคา'}
  const tabs=tableOnly(m)?{}:Object.fromEntries(Object.entries(counts).map(([k,t])=>[k,t+' '+num(filtered.filter(r=>status(r,k)).length)]))
  if(m.tableKind||table||range==='table')tabs.table=m.tableKind==='summary'?'สรุปผลงาน':'ตารางคะแนน'
  $('range').innerHTML=filters(tabs)
  const view=filtered.filter(r=>status(r,range))
  if(!['scheduled','live'].includes(range))view.reverse()
  const native=!tableOnly(m)&&!m.imported&&m.competition&&/^\d{4}$/.test(m.ref)?`<a href="/sports-center.html?sport=${m.code}#league/${encodeURIComponent(m.competition)}/${encodeURIComponent(m.ref)}">รายละเอียดลีก →</a>`:''
  $('total').innerHTML=select(entry(m),'← ทุกฤดูกาลของลีกนี้')+' · '+e(basis[m.basis])+' · '+num(view.length)+' จาก '+num(m.total)+' นัด'
  const seasonDetails=m.partial==='podium'?'เฉพาะแชมป์และรองแชมป์':tableOnly(m)?'ตารางจากต้นทาง · ไม่มีผลรายนัดในคลัง':`${date(m.first)} – ${date(m.last)} · ${num(m.teams)} ทีม / ผู้แข่งขัน · มีสกอร์จบ ${num(m.scored)} จาก ${num(m.finished)} นัดที่จบแล้ว`
  const banner=`<div class="season-head"><div><small>${e(title(m))}</small><h2>${e(m.league)} · ${e(label(m))}</h2><small>${seasonDetails}</small></div><div class="sn-actions">${tableOnly(m)?'':range==='table'?select(open(m),'ดูรายนัด →'):m.tableKind||table?tableLink(m):''}${native}</div></div>`
  if(range==='table')return standings({table,m,banner,matches,e,select,num,$,country,sports,stamp,built,open,entry})
  const sourceDay=view.some(r=>r.dateBasis==='source')
  const priceHint=view.some(r=>r.history)?'<p class="sn-note">ราคาเปิดและปิดมาจากเจ้ามือเดียวกันในแต่ละคู่ ซึ่งอาจต่างจากราคาหลัก · เวลาอัปเดตล่าสุดอาจต่างจากเวลาปิด</p>':''
  const note=sourceDay?'<p class="sn-note">วันที่ตามต้นทางใช้วันปฏิทินที่ผู้ให้ข้อมูลระบุ เมื่อไม่มีเวลาเริ่มจึงยังแปลงเป็นเวลาไทยไม่ได้</p>':''
  const matchLink=r=>m.imported||r.imported?'':r.url||''
  $('results').innerHTML=banner+note+priceHint+(view.length?`<section class="box">${paginate(view,30).map(r=>{
   const tags=[r.dateBasis==='source'?'วันที่ตามต้นทาง':'',r.round,r.stage!==r.round?r.stage:'',r.venue,r.referee?'กรรมการ '+r.referee:'',r.rankA||r.rankB?'อันดับก่อนแข่ง A '+(r.rankA?'#'+r.rankA:'—')+' · B '+(r.rankB?'#'+r.rankB:'—'):'',r.rankSource,r.matchProvider||r.provider]
   return `<div class="season-match"><div class="season-round">${e(tags.filter(Boolean).join(' · '))}</div>${fixture({...r,code:m.code,country:m.country,league:m.league,url:matchLink(r),start:r.dateBasis==='source'?null:r.start})}</div>`
  }).join('')}</section>`:`<div class="empty">ไม่มีนัดตามตัวกรอง${select({...open(m),range:null},'แสดงทุกนัดในฤดูกาลนี้')}</div>`)
  if(!view.length)return []
  return ()=>[['กีฬา','ประเทศ','ลีก','ประเภท','ฤดูกาล / ปี','เกณฑ์','วันที่แข่งขัน','เกณฑ์วันที่','เวลาไทย','รอบ','A','B','อันดับก่อนแข่ง A','อันดับก่อนแข่ง B','ที่มาอันดับ','สนาม','กรรมการ','สถานะ','สกอร์','ราคา A','X','ราคา B','เจ้ามือ','ช่วงราคา','ประกาศ (ไทย)','เปลี่ยน (ไทย)','ตรวจราคา (ไทย)','ตรวจผล (ไทย)','ที่มา','รหัสการแข่งขัน','ลิงก์','ข้อมูล ณ เวลาไทย',...priceHistory.fields],...view.map(r=>[sports[m.code][1],country(m),m.league,describe(m),m.season,basis[m.basis],r.date,matchBasis(r),r.dateBasis!=='source'&&r.start?time(r.start):'',r.round||'',r.a,r.b,r.rankA||'',r.rankB||'',r.rankSource||'',r.venue||'',r.referee||'',states[state(r)],r.score||'',r.prices?.[0]??'',r.prices?.length===3?r.prices[1]:'',r.prices?.at(-1)??'',r.book||'',phase[r.phase]||'',priceHistory.stamp(r.at),priceHistory.stamp(r.tickAt),r.prices?priceHistory.stamp(r.checkedAt):'',stamp(r.matchCheckedAt),r.provider||'',r.id,matchLink(r)?location.origin+matchLink(r):r.source||'',stamp(built),...priceHistory.cells(r)])]
 }

 const find=r=>matches(r.league,country(r),sports[r.code][1],r.season,describe(r),r.kind,r.competition,r.ref)
 const unlinked=empty.filter(r=>inCountry(r)&&find(r)&&!division&&!year)
 const divisionSeasons=new Map()
 for(const m of sportRows){
  if(!divisionSeasons.has(m.division))divisionSeasons.set(m.division,[])
  divisionSeasons.get(m.division).push(m)
 }
 const allLinked=linked.filter(r=>inCountry(r)&&!division&&!year&&
  (find(r)||matches(r.division,r.note,methods[r.method],divisionSeasons.get(r.division)?.[0]?.league)))
 const expanded=allLinked.filter(r=>r.collection==='international')
 const linkedRows=range==='expanded'?expanded:allLinked
 const visible=inScope.filter(r=>find(r)&&(!year||year===r.season))
 const tags={'':'ทุกฤดูกาล',known:'มีข้อมูลฤดูกาล',year:'ตามปีแข่งขัน',review:'รอตรวจผล'}
 for(const [key,title] of [['history','ราคาเปิด–ปิด'],['timed','มีเวลาเปิด–ปิดครบ']]){
  const count=visible.filter(r=>r[key]>0).length
  if(count||range===key||visible.some(r=>r.history>0))tags[key]=title+' '+num(count)+' ฤดูกาล'
 }
 if(visible.some(r=>r.tableKind)||range==='table')tags.table='มีตาราง / สรุป'
 if(!division&&!year){
  if(linked.length||range==='linked')tags.linked='เชื่อมแล้ว '+num(allLinked.length)
  if(linked.some(r=>r.collection==='international')||range==='expanded')tags.expanded='เชื่อมใหม่ '+num(expanded.length)
  tags.empty='มีแต่ทะเบียน '+num(unlinked.length)
 }
 $('range').innerHTML=filters(tags)
 if(range==='linked'||range==='expanded'){
  const more=range==='expanded'
  const resolve=r=>{
   const editions=divisionSeasons.get(r.division)||[]
   const latest=editions.find(v=>v.tableKind)
   return {r,editions,latest,dest:editions[0]}
  }
  const report=more?linkedRows.map(r=>[r.code,r]):Object.entries(recovery).filter(([c])=>!code||c===code)
  const sum=key=>num(report.reduce((n,[,r])=>n+(Number(r?.[key])||0),0))
  const scope=code?sports[code][1]:'ทุกกีฬา'
  $('q').placeholder='ชื่อลีก ชื่อเดิม หรือรหัสทะเบียน'
  $('total').textContent=(more?'เชื่อมทะเบียนใหม่จากแหล่งข้อมูลเพิ่มเติม ':'เชื่อมทะเบียนแล้ว ')+num(linkedRows.length)+' ลีก / รายการ'
  const summary=report.length&&!area&&!q?`<div class="sn-recovery"><div><small>ข้อมูลที่เพิ่ม · ${e(scope)}</small><strong>${sum('added')} นัด</strong></div><div><small>ราคาที่เพิ่ม</small><strong>${sum('quotes')} รายการ</strong></div>${more?`<div><small>มีเฉพาะตาราง</small><strong>${num(linkedRows.filter(r=>r.method==='table').length)} รายการ</strong></div>`:''}</div>`:''
  const note=more?'<p class="sn-note">เฉพาะรายการที่เชื่อมเพิ่มจากแหล่งข้อมูลเพิ่มเติม เลือกชื่อลีกเพื่อดูฤดูกาล บางรายการมีเฉพาะตารางคะแนน</p>':'<p class="sn-note">เลือกชื่อลีกเพื่อดูทุกฤดูกาล · ลีกที่ใช้ชื่ออื่นอาจมีผลอยู่ในคลังแล้ว จำนวนที่เพิ่มจึงเป็นศูนย์ได้</p>'
  const display=paginate(linkedRows,25).map(resolve)
  $('results').innerHTML=summary+note+(display.length?display.map(({r,editions,latest,dest})=>{
   const different=dest&&dest.league!==r.league
   return `<article class="period sn-linked"><div class="sn-league">${icon(r.code)}<div><b>${dest?select(tableOnly(dest)&&editions.length===1?tablePath(dest):entry(dest),e(r.league)):e(r.league)}</b>
    <span>${e(title(r))} · ${e(r.ref)}</span>
    <span>${e(methods[r.method]||'เชื่อมกับฤดูกาลแล้ว')}${different?' · '+e(dest.league):''}</span>
    ${r.note?'<details><summary>หลักฐานการเชื่อมโยง</summary><small>'+e(r.note)+'</small></details>':''}</div></div>
    <div class="sn-added">${r.partial==='podium'?'<b>แชมป์และรองแชมป์</b><span>ตารางบางส่วน</span>':r.method==='table'?'<b>มีเฉพาะตาราง</b><span>ยังไม่มีผลรายนัด</span>':`<b>เพิ่ม ${num(r.added)} นัด</b><span>เพิ่มราคา ${num(r.quotes)} รายการ</span>`}</div>
    <div class="sn-actions">${dest&&(!tableOnly(dest)||editions.length>1)?select(entry(dest),num(editions.length)+' ฤดูกาล →'):''}${latest?select(tablePath(latest),(latest.tableKind==='summary'?'สรุป ':'ตาราง ')+e(label(latest))+' →'):''}</div></article>`
  }).join(''):noData())
  return linkedRows.length?()=>[['กีฬา','ประเทศ','ชื่อในทะเบียน','ประเภท','รหัสทะเบียน','วิธีเชื่อม','ชื่อในคลัง','ฤดูกาล','นัดที่เพิ่ม','ราคาที่เพิ่ม','หลักฐาน','ลิงก์ฤดูกาล','ลิงก์ตารางล่าสุด','ข้อมูล ณ เวลาไทย'],...linkedRows.map(r=>{
   const {dest,editions,latest}=resolve(r)
   return [sports[r.code][1],country(r),r.league,describe(r),r.ref,methods[r.method]||'',dest?.league||'',editions.length,r.added??0,r.quotes??0,r.note||'',dest?location.origin+path(entry(dest)):'',latest?location.origin+path(tablePath(latest)):'',stamp(built)]
  })]:[]
 }
 if(range==='empty'){
  $('total').textContent='พบชื่อในทะเบียน '+num(unlinked.length)+' ลีกที่ยังไม่มีนัดเชื่อมโยง · ไม่นับรวมในยอดแข่ง'
  $('results').innerHTML=unlinked.length?paginate(unlinked,25).map(r=>`<article class="period"><div><b>${e(r.league)}</b><span>${e(title(r))} · ${e(r.ref)}</span></div><small>รอข้อมูลฤดูกาล</small></article>`).join(''):noData()
  return unlinked.length?()=>[['กีฬา','ประเทศ','ลีก','ประเภท','รหัสทะเบียน','สถานะ'],...unlinked.map(r=>[sports[r.code][1],country(r),r.league,describe(r),r.ref,'รอข้อมูลฤดูกาล'])]:[]
 }
 const shown=visible.filter(r=>priceView?r[range]>0:range==='table'?!!r.tableKind:range==='known'?r.basis!=='year':range==='year'?r.basis==='year':range==='review'?r.pending||r.finished>r.scored:true)
 const nLeagues=new Set(shown.map(r=>r.division)).size
 const sum=field=>num(shown.reduce((n,x)=>n+(x[field]||0),0))
 if(division)shown.sort((a,b)=>b.first.localeCompare(a.first))
 else shown.sort((a,b)=>b.total-a.total||b.last.localeCompare(a.last)||a.league.localeCompare(b.league,'th'))
 $('total').innerHTML=`${num(nLeagues)} ลีก / รายการ · ${num(shown.length)} ฤดูกาลและปีแข่งขัน · ${sum('total')} นัด · จบแล้ว ${sum('finished')} นัด · มีราคา ${sum('priced')} นัด · ราคาเปิด–ปิด ${sum('history')} นัด · มีเวลาเปิด–ปิดครบ ${sum('timed')} นัด`
 if(!shown.length){
  $('results').innerHTML=range==='timed'&&visible.some(r=>r.history)?`<div class="empty">ไม่มีนัดที่ระบุทั้งเวลาเปิดและเวลาปิดในช่วงนี้ · เวลาอัปเดตล่าสุดใช้อ้างอิงการเปลี่ยนราคาเท่านั้น${select({range:'history'},'ดูราคาเปิดและปิดทั้งหมด')}</div>`:noData()
  return []
 }
 const directoryLink=r=>select({...entry(r),range:priceView?range:null},e(r.league))
 const badge=r=>`<span class="sn-basis sb-${r.basis}">${basis[r.basis]}</span>`
 const description=division?`<div class="season-head"><div><small>${e(title(shown[0]))}</small><h2>${e(shown[0].league)}</h2></div>${select({...reset,country:area},'ทุกลีกในประเทศ →')}</div>`:''
 const headings=['กีฬา / ลีก','ฤดูกาล','ช่วงวันที่ในคลัง','นัด','จบแล้ว','ล่วงหน้า','สด','รอผล','ยกเลิก','มีราคา A/B']
 const list=paginate(shown,24)
 const lines=list.map(r=>{
  const count=(k,i)=>`<td data-title="${headings[i]}">${tableOnly(r)?'—':num(r[k])}</td>`
  return `<tr><td><div class="sn-league">${icon(r.code)}<div>${directoryLink(r)}<small>${e(title(r))}</small></div></div></td>
    <td>${tableOnly(r)?e(label(r)):link(r,e(label(r))+' →')}${badge(r)}${r.tableKind?'<div class="sn-to-table">'+tableLink(r)+'</div>':''}</td>
    <td><small>${r.partial==='podium'?'เฉพาะแชมป์และรองแชมป์':tableOnly(r)?'เฉพาะตารางคะแนน':`${date(r.first)} <br>ถึง ${date(r.last)}`}</small></td>
    <td data-title="นัด">${tableOnly(r)?'—':link(r,num(r.total))}</td>
    ${count('finished',4)}${count('upcoming',5)}${count('live',6)}${count('pending',7)}${count('cancelled',8)}
    <td data-title="ราคา A/B">${tableOnly(r)?'—':`<b>${num(r.priced)}</b><meter value="${r.priced}" max="${r.total}" aria-label="นัดที่มีราคา"></meter>`}
    ${r.history?`<small class="sn-history">${select({...open(r),range:'history'},'เปิด–ปิด '+num(r.history))}${r.timed?select({...open(r),range:'timed'},'มีเวลาครบ '+num(r.timed)):''}</small>`:''}</td></tr>`
 }).join('')
 $('results').innerHTML=description+`<div class="sn-note">เลือกชื่อลีกเพื่อเทียบฤดูกาล หรือเลือกฤดูกาลเพื่อดูรายนัด · “ปีแข่งขัน” ใช้ปีของวันแข่งเมื่อไม่พบชื่อฤดูกาล</div><div class="box sn-table"><table><thead><tr>${headings.map(v=>'<th scope="col">'+v+'</th>').join('')}</tr></thead><tbody>${lines}</tbody></table></div><small>รวมเฉพาะนัดที่พบในคลัง ข้อมูลบางฤดูกาลอาจยังไม่ครบ · รอผลรวมรายการเลื่อนแข่ง</small>`
 return ()=>[['กีฬา','ประเทศ','ลีก / รายการ','ประเภท','ฤดูกาล / ปี','เกณฑ์','ตั้งแต่','ถึง','ทีม / ผู้แข่งขัน','นัด','จบแล้ว','ล่วงหน้า','สด','รอผล / เลื่อน','ยกเลิก','มีสกอร์จบ','มีราคา A/B','มีราคาเปิด–ปิด','มีเวลาเปิด–ปิดครบ','รายละเอียด','ประเภทตาราง','ตาราง','ข้อมูล ณ เวลาไทย'],...shown.map(r=>[sports[r.code][1],country(r),r.league,describe(r),r.season,basis[r.basis],r.first,r.last,r.teams,r.total,r.finished,r.upcoming,r.live,r.pending,r.cancelled,r.scored,r.priced,r.history||0,r.timed||0,location.origin+path(open(r)),tableTypes[r.tableKind]||'',r.tableKind?location.origin+path(tablePath(r)):'',stamp(built)])]
}
window.rbYears={load,draw,clear,choose}
})()
