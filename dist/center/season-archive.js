// Filter the small season index first. Only download match packets for a selected season.
;(()=>{
'use strict'
const basis={source:'ฤดูกาลจากต้นทาง',catalog:'ฤดูกาลตามทะเบียนลีก',year:'ปีแข่งขัน'}
const genders={men:'ชาย',women:'หญิง',male:'ชาย',female:'หญิง',mixed:'ผสม'}
const describe=r=>genders[(r.gender||'').toLowerCase()]||(!r.gender||r.gender==='Unknown'?'':r.gender)
const label=r=>(r.basis==='year'?'ปี ':'')+r.season
const cache=new Map()
let directory
function clear(){directory=null;cache.clear()}
async function load(p,fetchData,bust){
 const list=directory||await fetchData('seasons',bust)
 directory=list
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
  return cache.get(file)[id]
 }))
 const rows=chunks.flat()
 if(rows.length!==active.total||rows.some(r=>!r?.id)||new Set(rows.map(r=>r.id)).size!==rows.length){
  clear()
  throw Error('Season index changed')
 }
 return {...list,active,rows}
}
function choose(value){
 const p=new URLSearchParams(location.search)
 return {day:null,range:null,q:null,season:p.has('division')?null:value,edition:p.has('division')?value:null}
}
function draw({p,code,$,num,escape:e,sports,select,fixture,date,time,stamp,state,states,phase,reset,country,options,icon,path}){
 const {seasons,rows,active,empty,built}=window.rbYears.index
 const area=p.get('country')||'',division=p.get('division')||'',year=p.get('season')||''
 const q=(p.get('q')||'').toLowerCase().trim(),day=p.get('day')||'',range=p.get('range')||''
 const eligible=r=>!code||r.code===code
 const inCountry=r=>eligible(r)&&(!area||country(r)===area)
 const specific=r=>inCountry(r)&&(!division||r.division===division)
 const inScope=seasons.filter(specific)
 const labelDiv=r=>[r.league,describe(r),!area&&country(r),!code&&sports[r.code][1]].filter(Boolean).join(' · ')
 const entry=r=>({...reset,sport:r.code,country:country(r),division:r.division})
 const open=r=>({...entry(r),edition:r.id})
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
 options('country',sportRows.concat(empty.filter(eligible)).map(country),area,'ทุกประเทศ')
 const divisions=new Map()
 for(const r of sportRows)if(inCountry(r))divisions.set(r.division,labelDiv(r))
 optionList('league',[...divisions].sort(byName),division,'ทุกลีกและรายการ')
 const years=division?inScope.map(r=>[r.id,label(r)]):[...new Set(inScope.map(r=>r.season))].sort((a,b)=>b.localeCompare(a,'th',{numeric:true})).map(y=>[y,y])
 optionList('season',years,division?p.get('edition')||'':year,'ทุกฤดูกาล')
 $('day').parentNode.hidden=!active
 $('day').value=day
 $('q').placeholder=active?'ทีม นักกีฬา รอบ แหล่งข้อมูล':'ค้นหาลีก ประเทศ หรือฤดูกาล'
 $('strip').innerHTML=''
 $('pages').innerHTML=''
 const paginate=(list,size)=>{
  const max=Math.max(1,Math.ceil(list.length/size))
  const page=Math.min(max,Math.max(1,parseInt(p.get('page'))||1))
  if(max>1)$('pages').innerHTML=(page>1?select({page:1},'หน้าแรก')+select({page:page-1},'← ก่อนหน้า'):'')+`<span>หน้า ${num(page)} / ${num(max)}</span>`+(page<max?select({page:page+1},'ถัดไป →')+select({page:max},'หน้าสุดท้าย'):'')
  return list.slice((page-1)*size,page*size)
 }
 const filters=items=>Object.entries(items).map(([k,t])=>select({range:k||null},t,k===range)).join('')
 const noData=()=>`<div class="empty">ไม่พบข้อมูลตามตัวกรอง${select(reset,'กลับไปดูทุกฤดูกาล')}</div>`
 const matches=(...args)=>!q||args.join(' ').toLowerCase().includes(q)
 if(p.get('edition')&&!active){
  $('range').innerHTML=$('total').innerHTML=''
  $('results').innerHTML=noData()
  return []
 }
 if(active){
  const m=active
  $('strip').innerHTML=inScope.map(r=>select(open(r),e(label(r))+`<b>${num(r.total)} นัด</b>`,r.id===m.id)).join('')
  const selected=$('strip').querySelector('.selected')
  if(selected)$('strip').scrollLeft=selected.offsetLeft-$('strip').offsetLeft-12
  const filtered=rows.filter(r=>(!day||day===r.date)&&matches(r.a,r.b,r.round,r.provider,r.book,r.id,r.date))
  const status=(r,k)=>!k||(k==='priced'?!!r.prices:k==='missing'?!r.prices:k==='review'?['unconfirmed','postponed','cancelled'].includes(state(r)):state(r)===k)
  const counts={'':'ทั้งหมด',completed:'จบแล้ว',scheduled:'ล่วงหน้า',live:'สด',review:'รอตรวจ / ยกเลิก',priced:'มีราคา',missing:'ไม่มีราคา'}
  $('range').innerHTML=filters(Object.fromEntries(Object.entries(counts).map(([k,t])=>[k,t+' '+num(filtered.filter(r=>status(r,k)).length)])))
  const view=filtered.filter(r=>status(r,range))
  if(!['scheduled','live'].includes(range))view.reverse()
  const native=m.competition&&/^\d{4}$/.test(m.ref)?`<a href="/sports-center.html?sport=${m.code}#league/${encodeURIComponent(m.competition)}/${encodeURIComponent(m.ref)}">รายละเอียดลีกและตารางคะแนน →</a>`:''
  $('total').innerHTML=select(entry(m),'← ทุกฤดูกาลของลีกนี้')+' · '+e(basis[m.basis])+' · '+num(view.length)+' จาก '+num(m.total)+' นัด'
  const banner=`<div class="season-head"><div><small>${e(title(m))}</small><h2>${e(m.league)} · ${e(label(m))}</h2><small>${date(m.first)} – ${date(m.last)} · ${num(m.teams)} ทีม / ผู้แข่งขัน · มีสกอร์จบ ${num(m.scored)} จาก ${num(m.finished)} นัดที่จบแล้ว</small></div>${native}</div>`
  $('results').innerHTML=banner+(view.length?`<section class="box">${paginate(view,30).map(r=>{
   const tags=[r.round,r.rankA||r.rankB?'อันดับก่อนแข่ง A '+(r.rankA?'#'+r.rankA:'—')+' · B '+(r.rankB?'#'+r.rankB:'—'):'',r.rankSource,r.matchProvider||r.provider]
   return `<div class="season-match"><div class="season-round">${e(tags.filter(Boolean).join(' · '))}</div>${fixture(r)}</div>`
  }).join('')}</section>`:`<div class="empty">ไม่มีนัดตามตัวกรอง${select(open(m),'แสดงทุกนัดในฤดูกาลนี้')}</div>`)
  if(!view.length)return []
  return ()=>[['กีฬา','ประเทศ','ลีก','ประเภท','ฤดูกาล / ปี','เกณฑ์','วันที่ไทย','เวลาไทย','รอบ','A','B','อันดับก่อนแข่ง A','อันดับก่อนแข่ง B','ที่มาอันดับ','สนาม','กรรมการ','สถานะ','สกอร์','ราคา A','X','ราคา B','เจ้ามือ','ช่วงราคา','ประกาศ (ไทย)','เปลี่ยน (ไทย)','ตรวจราคา (ไทย)','ตรวจผล (ไทย)','ที่มา','รหัสการแข่งขัน','ลิงก์','ข้อมูล ณ เวลาไทย'],...view.map(r=>[sports[m.code][1],country(m),m.league,describe(m),m.season,basis[m.basis],r.date,r.start?time(r.start):'',r.round||'',r.a,r.b,r.rankA||'',r.rankB||'',r.rankSource||'',r.venue||'',r.referee||'',states[state(r)],r.score||'',r.prices?.[0]??'',r.prices?.length===3?r.prices[1]:'',r.prices?.at(-1)??'',r.book||'',phase[r.phase]||'',stamp(r.at),stamp(r.tickAt),r.prices?stamp(r.checkedAt):'',stamp(r.matchCheckedAt),r.provider||'',r.id,r.url?location.origin+r.url:r.source||'',stamp(built)])]
 }

 const find=r=>matches(r.league,country(r),sports[r.code][1],r.season,describe(r),r.kind,r.competition)
 const unlinked=empty.filter(r=>inCountry(r)&&find(r)&&!division&&!year)
 const visible=inScope.filter(r=>find(r)&&(!year||year===r.season))
 const tags={'':'ทุกฤดูกาล',known:'มีข้อมูลฤดูกาล',year:'ตามปีแข่งขัน',review:'รอตรวจผล'}
 if(!division&&!year)tags.empty='มีแต่ทะเบียน '+num(unlinked.length)
 $('range').innerHTML=filters(tags)
 if(range==='empty'){
  $('total').textContent='พบชื่อในทะเบียน '+num(unlinked.length)+' ลีกที่ยังไม่มีนัดเชื่อมโยง · ไม่นับรวมในยอดแข่ง'
  $('results').innerHTML=unlinked.length?paginate(unlinked,25).map(r=>`<article class="period"><div><b>${e(r.league)}</b><span>${e(title(r))} · ${e(r.ref)}</span></div><small>รอข้อมูลฤดูกาล</small></article>`).join(''):noData()
  return unlinked.length?()=>[['กีฬา','ประเทศ','ลีก','ประเภท','รหัสทะเบียน','สถานะ'],...unlinked.map(r=>[sports[r.code][1],country(r),r.league,describe(r),r.ref,'รอข้อมูลฤดูกาล'])]:[]
 }
 const shown=visible.filter(r=>range==='known'?r.basis!=='year':range==='year'?r.basis==='year':range==='review'?r.pending||r.finished>r.scored:true)
 const nLeagues=new Set(shown.map(r=>r.division)).size
 const sum=field=>num(shown.reduce((n,x)=>n+x[field],0))
 if(division)shown.sort((a,b)=>b.first.localeCompare(a.first))
 else shown.sort((a,b)=>b.total-a.total||b.last.localeCompare(a.last)||a.league.localeCompare(b.league,'th'))
 $('total').innerHTML=`${num(nLeagues)} ลีก / รายการ · ${num(shown.length)} ฤดูกาลและปีแข่งขัน · ${sum('total')} นัด · จบแล้ว ${sum('finished')} นัด · มีราคา ${sum('priced')} นัด`
 if(!shown.length){$('results').innerHTML=noData();return []}
 const directoryLink=r=>select(entry(r),e(r.league))
 const badge=r=>`<span class="sn-basis sb-${r.basis}">${basis[r.basis]}</span>`
 const description=division?`<div class="season-head"><div><small>${e(title(shown[0]))}</small><h2>${e(shown[0].league)}</h2></div>${select({...reset,country:area},'ทุกลีกในประเทศ →')}</div>`:''
 const headings=['กีฬา / ลีก','ฤดูกาล','ช่วงวันที่ในคลัง','นัด','จบแล้ว','ล่วงหน้า','สด','รอผล','ยกเลิก','มีราคา A/B']
 const list=paginate(shown,24)
 const lines=list.map(r=>{
  const count=(k,i)=>`<td data-title="${headings[i]}">${num(r[k])}</td>`
  return `<tr><td><div class="sn-league">${icon(r.code)}<div>${directoryLink(r)}<small>${e(title(r))}</small></div></div></td>
    <td>${link(r,e(label(r))+' →')}${badge(r)}</td>
    <td><small>${date(r.first)} <br>ถึง ${date(r.last)}</small></td>
    <td data-title="นัด">${link(r,num(r.total))}</td>
    ${count('finished',4)}${count('upcoming',5)}${count('live',6)}${count('pending',7)}${count('cancelled',8)}
    <td data-title="ราคา A/B"><b>${num(r.priced)}</b><meter value="${r.priced}" max="${r.total}" aria-label="นัดที่มีราคา"></meter></td></tr>`
 }).join('')
 $('results').innerHTML=description+`<div class="sn-note">เลือกชื่อลีกเพื่อเทียบฤดูกาล หรือเลือกฤดูกาลเพื่อดูรายนัด · “ปีแข่งขัน” ใช้ปีของวันแข่งตามเวลาไทย เมื่อไม่พบฤดูกาลจากต้นทาง</div><div class="box sn-table"><table><thead><tr>${headings.map(v=>'<th scope="col">'+v+'</th>').join('')}</tr></thead><tbody>${lines}</tbody></table></div><small>รวมเฉพาะนัดที่พบในคลัง ข้อมูลบางฤดูกาลอาจยังไม่ครบ · รอผลรวมรายการเลื่อนแข่ง</small>`
 return ()=>[['กีฬา','ประเทศ','ลีก / รายการ','ประเภท','ฤดูกาล / ปี','เกณฑ์','ตั้งแต่','ถึง','ทีม / ผู้แข่งขัน','นัด','จบแล้ว','ล่วงหน้า','สด','รอผล / เลื่อน','ยกเลิก','มีสกอร์จบ','มีราคา A/B','รายละเอียด','ข้อมูล ณ เวลาไทย'],...shown.map(r=>[sports[r.code][1],country(r),r.league,describe(r),r.season,basis[r.basis],r.first,r.last,r.teams,r.total,r.finished,r.upcoming,r.live,r.pending,r.cancelled,r.scored,r.priced,location.origin+path(open(r)),stamp(built)])]
}
window.rbYears={load,draw,clear,choose}
})()
