// The quality report uses the same group rows as audit-football-appearances.py.
// Never add up distinct fixture counts across clubs, or average group percentages.
;(()=>{
'use strict'
const columns={
 feed:'รายการ',year:'ฤดูกาล',team:'รหัสทีม',name:'ทีม',players:'นักเตะ',
 playing:'นักเตะที่ยืนยันลงเล่น',matches:'นัดที่มีรายชื่อ',confirmed:'ลงเล่นยืนยัน',
 partial:'ยืนยันบางนัด',missing:'ยังไม่มีนัดยืนยันตามยอดสรุป',excess:'เกินยอดสรุป',
 unknown:'ไม่ระบุยอดลงเล่น',extra:'มีรายชื่อรายนัดอย่างเดียว',transfer:'ต่ำกว่ายอดและลงทีมอื่นในฤดูกาลเดียวกัน',
 expected:'ยอดสรุปรวมเฉพาะที่ระบุ',covered:'ยืนยันไม่เกินยอดแต่ละแถว',gap:'ผลต่างเฉพาะแถวที่ต่ำกว่ายอด'
}
const ratio=(v,n)=>n>0&&v!=null?100*v/n:null
const pct=v=>v==null?'—':v.toFixed(2)+'%'
const fmt=v=>v==null?'—':Number(v).toLocaleString('en-US')
const norm=v=>String(v||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()
const meter=x=>x==null?'':`<i class="fq-meter" aria-hidden="true"><i style="width:${Math.min(100,Math.max(0,x))}%"></i></i>`
function decode([header,...rows]){
 const keys=Object.keys(columns)
 const text=keys.slice(0,4)
 const at=keys.map(k=>header.indexOf(columns[k]))
 if(at.some(i=>i<0))throw Error('Unknown football quality schema')
 return rows.map(raw=>{
  const row={raw}
  keys.forEach((key,k)=>{
   const v=raw[at[k]]
   if(text.includes(key))row[key]=String(v??'')
   else if(v==null||v==='')row[key]=null
   else if(Number.isSafeInteger(+v)&&+v>=0)row[key]=+v
   else throw Error('Invalid football volume')
  })
  if(row.covered>row.expected||row.expected>0&&row.expected-row.covered!==row.gap)throw Error('Inconsistent football coverage')
  row.percent=ratio(row.covered,row.expected)
  row.lookup=norm(row.name+' '+row.team)
  return row
 })
}
function filterRows(rows,state){
 const q=norm(state.q)
 const selected=rows.filter(x=>
  (!state.feed||(x.feed||'?')===state.feed)&&(!state.year||(x.year||'?')===state.year)&&
  (!q||x.lookup.includes(q))&&
  (!state.type||(state.type==='gap'&&x.gap>0)||(state.type==='excess'&&x.excess>0)||
   (state.type==='none'&&x.percent==null)||(state.type==='full'&&x.percent===100&&!x.excess)||
   (state.type==='transfer'&&x.transfer>0)||(state.type==='missing'&&x.missing>0)))
 return selected.sort((a,b)=>{
  let order=0
  if(state.sort==='coverage')order=(a.percent??101)-(b.percent??101)
  else if(state.sort==='excess')order=b.excess-a.excess
  else if(state.sort==='team')order=a.name.localeCompare(b.name,'th')
  else if(state.sort==='played')order=b.confirmed-a.confirmed
  else order=(b.gap??-1)-(a.gap??-1)
  return order||b.year.localeCompare(a.year)||a.name.localeCompare(b.name,'th')
 })
}
function aggregate(rows){
 const totals={covered:0,expected:0,gap:0,excess:0,confirmed:0,missing:0,transfer:0}
 const feeds=new Map()
 for(const item of rows){
  for(const k of Object.keys(totals))totals[k]+=item[k]??0
  if(item.gap>0)feeds.set(item.feed,(feeds.get(item.feed)||0)+item.gap)
 }
 return {...totals,percent:ratio(totals.covered,totals.expected),priorities:[...feeds].sort((a,b)=>b[1]-a[1])}
}
const block=(title,body,info='')=>`<section class="fc-card"><h3>${title}</h3>${info?'<p class="fc-note">'+info+'</p>':''}${body}</section>`
const cell=(title,amount,note)=>`<div><dt>${title}</dt><dd>${amount}</dd><small>${note}</small></div>`
const group=content=>`<dl class="fq-counts">${content}</dl>`
const noData='<p class="fc-note">ยังไม่มีหลักฐานในรอบนี้</p>'
const fold=(title,content)=>`<details class="fc-card fq-section"><summary>${title}</summary>${content||noData}</details>`
function summary(c,d,ctx){
 const {day}=ctx
 const percent=ratio(c.covered,c.expected)
 const check=typeof d.checked==='string'&&Number.isFinite(Date.parse(d.checked))?day(d.checked)+' · '+new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(d.checked))+' น.':'—'
 return `<section class="fc-card fq-intro">
 <div class="fq-flex"><h3>คุณภาพข้อมูลฟุตบอล</h3><span>รอบตรวจใบรายชื่อล่าสุด · ${check}</span></div>
 <div class="fq-primary"><div><span>ยืนยันเทียบยอดลงสนาม</span><strong>${pct(percent)}</strong></div>
 <div>${fmt(c.covered)} จาก ${fmt(c.expected)} ครั้ง ${meter(percent)}<small>รวมเฉพาะแถวที่มีตัวเลขอ้างอิง จำกัดตามยอดรายคนในแต่ละทีม รายการ และฤดูกาล</small></div></div>
 ${group(cell('นักเตะที่ได้ลงเล่น',fmt(c.playersWithPlayed),'จาก '+fmt(c.profiles)+' รหัส')+
  cell('นัดที่มีใบรายชื่อ',fmt(c.matchesWithSheets),fmt(c.teamsWithSheets)+' ทีม · '+fmt(c.competitionsWithSheets)+' รายการ')+
  cell('ลงสนามยืนยัน',fmt(c.confirmed),'นับ 1 คนต่อ 1 นัดที่ลงเล่น')+
  cell('ส่วนต่างที่ยังขาด',fmt(c.gap),'แยกจาก '+fmt(c.excess)+' แถวที่เกินยอด'))}
 </section>`
}
function historyPanel(history,ctx){
 if(!history?.length)return block('ประวัติความครบถ้วน',noData)
 const rows=history.slice().sort((a,b)=>a.day.localeCompare(b.day))
 const first=rows[0],last=rows.at(-1)
 const a=ratio(first.covered,first.expected),b=ratio(last.covered,last.expected)
 const change=rows.length>1&&a!=null&&b!=null?`<b class="fq-diff">${b>a?'+':''}${(b-a).toFixed(2)} จุดเปอร์เซ็นต์</b>`:''
 const chart=rows.map(row=>{
  const p=ratio(row.covered,row.expected)
  return `<div><b>${pct(p)}</b><div class="fq-track">${p==null?'':'<i style="height:'+Math.min(100,p)+'%"></i>'}</div>
  <span>${ctx.day(row.day)}</span><small>เทียบได้ ${fmt(row.covered)}<br>จาก ${fmt(row.expected)}<br>ลงเล่นรวม ${fmt(row.confirmed)}</small></div>`
 }).join('')
 return block('ความครบถ้วนย้อนหลัง',`<div class="fq-flex"><span>${ctx.day(first.day)} – ${ctx.day(last.day)}</span>${change}</div>
 <div class="fq-history" aria-label="ความครบถ้วนตามวันที่บันทึก" tabindex="0">${chart}</div>
 <p class="fc-note">แสดงเฉพาะวันที่มีบันทึก ${rows.length===1?'ต้องมีอย่างน้อยสองวันจึงเทียบการเปลี่ยนแปลงได้':'ยอดอ้างอิงและรายชื่อนักเตะอาจเปลี่ยนเมื่อเพิ่มฤดูกาลใหม่'}</p>`)
}
function fieldsPanel(rows,ctx){
 const bars=rows.map(([name,found,total])=>{
  const p=ratio(found,total)
  return `<div class="fq-field"><div class="fq-flex"><b>${ctx.esc(name)}</b><span>${fmt(found)} / ${fmt(total)} · ${pct(p)}</span></div>${meter(p)}</div>`
 }).join('')
 return block('ความครบถ้วนรายช่อง',bars||noData,'จำนวนที่มีข้อมูลเทียบกับฐานของแต่ละช่อง ข้อมูลบางประเภทมีเฉพาะบางลีก')
}
function sourcesPanel(rows,queue,ctx){
 const {esc,day}=ctx
 const jobs=queue?`<p class="fc-note">รอบตรวจรายงาน ESPN · ลงทะเบียน ${fmt(queue.registered)} ชุดทีมและฤดูกาล · รอใบรายชื่อ ${fmt(queue.queued)} นัด · เพิ่มล่าสุด ${fmt(queue.added)} นัด</p>`:''
 const sources=rows.map(([name,url,note,stamp])=>{
  const title=/^https:\/\/[^\s]+$/i.test(url)?`<a class="fc-out" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(name)} ›</a>`:esc(name)
  return `<div class="fq-source"><div class="fq-flex"><b>${title}</b><span>${day(stamp)}</span></div><p>${esc(note)}</p></div>`
 }).join('')
 return fold('แหล่งข้อมูลและรอบอัปเดต',jobs+sources)
}
function recoveryRows(rows,ctx,feedName){
 const {ix}=ctx
 return rows.map(([feed,year,team,pid,target,was,now,other])=>{
  const name=ix.people[pid]?.name||pid,club=ix.teams[team]?.name||team
  const gap=target-was
  const gain=now==null?0:Math.max(0,Math.min(gap,now-was))
  const lost=now==null?0:Math.max(0,was-now)
  return {feed,year,team,pid,name,club,target,was,now,other,gap,gain,lost,left:gap-gain+lost,
   lookup:norm([pid,name,team,club,feed,feedName(feed),year].join(' '))}
 }).sort((a,b)=>b.left-a.left||b.gain-a.gain||a.name.localeCompare(b.name,'th'))
}
function recoveryPanel(rows){
 if(!rows.length)return ''
 const sum=k=>rows.reduce((s,r)=>s+r[k],0)
 const total=sum('gap'),gain=sum('gain'),left=sum('left'),lost=sum('lost')
 const missing=rows.filter(r=>r.now==null).length
 const note='แยกตามนักเตะ ทีม รายการ และฤดูกาลเดิม · ยอดของทีมอื่นแสดงไว้ให้ตรวจสอบการย้ายทีม'
  +(lost?' · ยอดยืนยันลดลง '+fmt(lost)+' ครั้ง':'')+(missing?' · หาแถวเดิมไม่พบ '+fmt(missing)+' แถว จึงคงส่วนต่างเดิมไว้':'')
 const stats=group(cell('ขาดเดิม',fmt(total),'ครั้ง ณ 29 ธ.ค. 2026')+
   cell('ยืนยันเพิ่ม',fmt(gain),pct(ratio(gain,total))+' ของยอดที่ขาด')+
   cell('ยังขาด',fmt(left),'ครั้งเทียบฐานเดิม')+
   cell('ถึงยอดเดิมแล้ว',fmt(rows.filter(x=>!x.left).length),'จาก '+fmt(rows.length)+' แถว'))
 return block('ติดตามยอดลงสนามที่ขาดเมื่อ 29 ธ.ค. 2026',stats+meter(ratio(gain,total))+
  `<details class="fq-leads" data-fq-recovery><summary>ดูรายชื่อนักเตะและประวัติรายนัด</summary>
  <div class="fq-watch"><label>ค้นหานักเตะ ทีม รายการ หรือฤดูกาล<input type="search" data-fq-who placeholder="เช่น Juventus 2022/23"></label>
  <label>สถานะเทียบยอดเดิม<select data-fq-state><option value="all">ทั้งหมด</option><option value="left">ยังขาด</option><option value="gain">ยืนยันเพิ่มได้</option>
   <option value="done">ถึงยอดเดิมแล้ว</option><option value="other">ยังขาดและลงทีมอื่น</option></select></label></div>
  <div class="fq-flex fq-pages"><span data-fq-result role="status"></span><div><button data-fq-back type="button">← ก่อนหน้า</button> <button data-fq-forward type="button">ถัดไป →</button></div></div>
  <div class="ap-scroll" tabindex="0"><table><thead><tr><th>นักเตะ / ทีม</th><th>เติมได้</th><th>ยังขาด</th><th>ยอดฤดูกาลเดิม</th><th>ยืนยันเดิม</th><th>ยืนยันล่าสุด</th><th>ลงทีมอื่น</th></tr></thead><tbody data-fq-players></tbody></table></div>
  <p class="fc-note">กดชื่อนักเตะเพื่อดูรายนัด · นับเพิ่มสูงสุดเท่าส่วนต่างเดิมของแถวนั้น · — หมายถึงยังตรวจสอบไม่ได้</p></details>`,note)
}
function bindRecovery(host,rows,ctx,feedName){
 if(!rows.length)return
 const {ix,link,esc}=ctx
 const get=k=>host.querySelector('[data-fq-'+k+']')
 const q=get('who'),status=get('state'),body=get('players'),back=get('back'),forward=get('forward')
 let page=0
 const size=15
 function draw(){
  const words=norm(q.value).trim().split(/\s+/)
  const subset=rows.filter(r=>({left:r.left,gain:r.gain,other:r.left&&r.other,done:!r.left,all:true})[status.value]&&words.every(w=>r.lookup.includes(w)))
  const total=Math.ceil(subset.length/size)
  const sum=k=>fmt(subset.reduce((n,r)=>n+r[k],0))
  get('result').textContent=fmt(subset.length)+' แถว · เติมได้ '+sum('gain')+' ครั้ง · ยังขาด '+sum('left')+' ครั้ง'+(total?' · หน้า '+fmt(page+1)+' / '+fmt(total):'')
  back.disabled=!page
  forward.disabled=page+1>=total
  body.innerHTML=subset.slice(page*size,page*size+size).map(r=>{
   const name=Object.hasOwn(ix.people,r.pid)?link({athlete:r.pid,fcClub:r.team,fcTeam:r.team,fcTab:'matches',fcYear:r.year,fcLeague:r.feed,fcRole:'playing'},esc(r.name)+' ›'):esc(r.name)
   return `<tr><th scope="row">${name}<small>${esc(r.club)} · ${esc(feedName(r.feed))} · ${esc(r.year)}</small></th>
    <td>${fmt(r.gain)}</td><td><strong class="${r.left?'fq-gap':''}">${fmt(r.left)}</strong></td><td>${fmt(r.target)}</td><td>${fmt(r.was)}</td><td>${fmt(r.now)}</td><td>${fmt(r.other)}</td></tr>`
  }).join('')||'<tr><td colspan="7">ไม่พบรายชื่อที่ตรงกับเงื่อนไข</td></tr>'
  const viewport=body.closest('.ap-scroll')
  viewport.scrollTop=viewport.scrollLeft=0
 }
 q.oninput=status.onchange=()=>{page=0;draw()}
 back.onclick=()=>{page--;draw()}
 forward.onclick=()=>{page++;draw()}
 draw()
}
function bindConflicts(host,rows,ctx){
 const {ix,esc,link,clubName}=ctx
 if(!rows.length)return
 const input=host.querySelector('[data-fq-conflict]')
 const target=host.querySelector('[data-fq-names]')
 let limit=25
 function update(){
  const q=norm(input.value)
  const matches=rows.filter(([pid,tid,name,reason])=>!q||norm([pid,name,ix.teams[tid]?.name,reason].join(' ')).includes(q))
  target.innerHTML=`<p class="fc-note">พบ ${fmt(matches.length)} แถว · ระบบแยกรายชื่อที่ยังยืนยันตัวตนร่วมกันไม่ได้ ตรวจทีม วันเกิด และรหัสเดิมก่อนเชื่อมข้อมูล</p>`+
   matches.slice(0,limit).map(([pid,tid,name,reason])=>{
    const team=Object.hasOwn(ix.teams,tid)?clubName(ix,tid):tid
    const player=esc(name)+(Object.hasOwn(ix.people,pid)?' · '+link({athlete:pid,fcTab:'seasons'},'ดูข้อมูลรหัสเดิม ›'):'')
    return `<div class="fq-identity"><b>${player}</b><span>${esc(team)} · ID ${esc(pid)}</span><span>${esc(reason)}</span></div>`
   }).join('')+(limit<matches.length?'<button type="button">ดูเพิ่ม</button>':'')
  const more=target.querySelector('button')
  if(more)more.onclick=()=>{limit+=25;update()}
 }
 input.oninput=()=>{limit=25;update()}
 update()
}

const filters={feed:'fqFeed',year:'fqYear',q:'fqQ',type:'fqType',sort:'fqSort'}
function priorityList(counts,feedName,ctx){
 if(!counts.priorities.length)return ''
 const rows=counts.priorities.slice(0,5).map(([feed,count])=>{
  const percent=ratio(count,counts.gap)
  return `<button type="button" data-fq-league="${ctx.esc(feed||'?')}"><b>${ctx.esc(feedName(feed))}</b>${meter(percent)}<span>${fmt(count)} · ${pct(percent)}</span></button>`
 })
 return `<details class="fq-leads"><summary>รายการที่มีส่วนต่างสูงสุด · สัดส่วนจากยอดที่ขาดตามตัวกรอง</summary>${rows.join('')}</details>`
}
function teamRow(row,feedName,ctx){
 const {ix,esc,link}=ctx
 const known=Object.hasOwn(ix.teams,row.team)
 const team=known?link({fcClub:row.team,fcYear:row.year||'all'},esc(row.name)+' ›'):esc(row.name)
 const year=esc(row.year||'ไม่ระบุ')
 const detail=row.transfer?`<small>เกี่ยวข้องกับหลายทีม ${fmt(row.transfer)} แถว</small>`:''
 return `<tr><th scope="row">${team}<small>${esc(feedName(row.feed))} · ${year}</small></th>
 <td>${fmt(row.playing)} / ${fmt(row.players)}</td><td>${fmt(row.matches)}</td>
 <td>${fmt(row.confirmed)}</td><td>${fmt(row.covered)} / ${fmt(row.expected)}</td>
 <td><span class="fq-rate">${pct(row.percent)}</span>${meter(row.percent)}</td>
 <td><strong class="${row.gap?'fq-gap':''}">${fmt(row.gap)}</strong>${detail}</td>
 <td>${fmt(row.missing)}</td><td>${fmt(row.excess)}</td></tr>`
}
async function mount(host,ctx){
 const {ix,p,esc,link,feeds={},loadQuality}=ctx
 host.innerHTML='<div class="fc-card" role="status">กำลังตรวจข้อมูลรายทีมและฤดูกาล…</div>'
 let d,rows
 try{
  d=await loadQuality()
  rows=decode(d.clubs)
 }catch{
  if(host.isConnected)host.innerHTML=summary(ix.coverage||{}, {},ctx)+block('ยังเปิดรายละเอียดการตรวจไม่ได้',link({},'กลับไปดูรายชื่อนักเตะ ›'))
  return ()=>[]
 }
 if(!host.isConnected)return ()=>[]
 const state=Object.fromEntries(Object.entries(filters).map(([k,param])=>[k,p.get(param)||'']))
 const feedName=code=>Object.hasOwn(feeds,code)?feeds[code]:code||'ไม่ระบุรายการ'
 const competitionLabels=[...new Set(rows.map(x=>x.feed))].map(code=>[code||'?',feedName(code)+(Object.hasOwn(feeds,code)?' · '+code:'')]).sort((a,b)=>a[1].localeCompare(b[1],'th'))
 const years=[...new Set(rows.map(x=>x.year))].sort().reverse().map(y=>[y||'?',y||'ไม่ระบุฤดูกาล'])
 const choice=(key,label,list)=>{
  if(!list.some(([value])=>state[key]===value))state[key]=list[0][0]
  const options=list.map(([value,text])=>`<option value="${esc(value)}"${value===state[key]?' selected':''}>${esc(text)}</option>`)
  return `<label>${label}<select data-fq="${key}">${options.join('')}</select></label>`
 }
 const recovery=recoveryRows(d.recovery||[],ctx,feedName)
 const conflicts=d.conflicts||[]
 const panel=conflicts.length?`<label>ค้นหาชื่อ ทีม หรือรหัสนักเตะ<input type="search" data-fq-conflict placeholder="ชื่อหรือรหัส"></label><div data-fq-names></div>`:noData
 const controls=`<div class="fq-filters">
  <label>ค้นหาทีม<input type="search" data-fq="q" placeholder="ชื่อหรือรหัสทีม" value="${esc(state.q)}"></label>
  ${choice('feed','รายการ',[['','ทุกรายการ'],...competitionLabels])}
  ${choice('year','ฤดูกาล',[['','ทุกฤดูกาล'],...years])}
  ${choice('type','ผลตรวจ',[['','ทั้งหมด'],['gap','ต่ำกว่ายอด'],['missing','มีผู้เล่นขาดทุกนัด'],['excess','เกินยอด'],['transfer','ต่ำกว่ายอดและเล่นหลายทีม'],['full','ยืนยันครบตามยอด'],['none','ไม่มีฐานเทียบ']])}
  ${choice('sort','เรียงตาม',[['','ขาดมากที่สุด'],['coverage','ร้อยละต่ำสุด'],['excess','เกินยอดมากที่สุด'],['played','ลงเล่นมากที่สุด'],['team','ชื่อทีม']])}
  <button type="button" data-fq-clear>ล้างตัวกรอง</button>
 </div>
 <p class="fc-note" role="status" data-fq-total></p>
 <div data-fq-priorities></div>
 <div class="fq-flex fq-pages"><span data-fq-index></span><div><button type="button" data-fq-prev>← ก่อนหน้า</button> <button type="button" data-fq-next>ถัดไป →</button></div></div>
 <div class="ap-scroll" data-fq-scroll tabindex="0"><table>
 <thead><tr><th>ทีม / รายการ</th><th>ลงเล่น / นักเตะ</th><th>นัดที่มีรายชื่อ</th><th>ลงเล่นยืนยัน</th>
 <th>ยืนยันเทียบยอด</th><th>ร้อยละ</th><th>ส่วนต่างขาด</th><th>ขาดทุกนัด (คน)</th><th>เกินยอด (คน)</th></tr></thead>
 <tbody data-fq-table></tbody></table></div>
 <p class="fc-note">แต่ละแถวแยกตามทีม รายการ และฤดูกาล จำนวนนัดที่มีรายชื่ออาจซ้ำกันระหว่างสองทีม การย้ายทีมหรือวิธีนับที่ต่างกันทำให้ยอดไม่ตรงกันได้ — หมายถึงไม่มีตัวเลขอ้างอิง เลือกชื่อทีมเพื่อเปิดรายชื่อในฤดูกาลนั้น</p>`
 host.innerHTML=`<div class="fq-report">
 <nav class="fc-crumb">${link({},'นักเตะทั้งหมด')}<i>›</i><b>ตรวจข้อมูล</b></nav>
 ${summary(ix.coverage||{},d,ctx)}
 ${recoveryPanel(recovery)}
 ${block('ตรวจรายทีมและฤดูกาล',controls,'เรียงลำดับเพื่อดูจุดที่ยังขาดหลักฐาน ตัวกรองมีผลกับตารางและไฟล์ส่งออก')}
 <div class="fq-duo">${historyPanel(d.history,ctx)}${fieldsPanel(d.fields||[],ctx)}</div>
 ${fold('ตรวจตัวตนนักเตะ · '+fmt(conflicts.length)+' แถว',panel)}
 ${sourcesPanel(d.sources||[],d.queue,ctx)}</div>`
 const get=q=>host.querySelector(q)
 const historyChart=get('.fq-history')
 if(historyChart)historyChart.scrollLeft=historyChart.scrollWidth
 bindRecovery(host,recovery,ctx,feedName)
 bindConflicts(host,conflicts,ctx)
 const prev=get('[data-fq-prev]'),next=get('[data-fq-next]'),priorities=get('[data-fq-priorities]')
 let selected=[],page=0
 const limit=25
 function draw(){
  const total=Math.ceil(selected.length/limit)
  prev.disabled=!page
  next.disabled=page+1>=total
  get('[data-fq-index]').textContent=total?'หน้า '+fmt(page+1)+' / '+fmt(total):'ไม่พบรายการ'
  const table=selected.slice(page*limit,page*limit+limit).map(row=>teamRow(row,feedName,ctx))
  get('[data-fq-table]').innerHTML=table.join('')||'<tr><td colspan="9">ไม่พบข้อมูลที่ตรงกับตัวกรอง ลองเลือกฤดูกาลอื่นหรือล้างตัวกรอง</td></tr>'
  const scroll=get('[data-fq-scroll]')
  scroll.scrollTop=scroll.scrollLeft=0
 }
 function filter(changed=true){
  page=0
  selected=filterRows(rows,state)
  const totals=aggregate(selected)
  const numbers=totals.expected?'เทียบยอดได้ '+fmt(totals.covered)+' / '+fmt(totals.expected)+' ครั้ง ('+pct(totals.percent)+') · ส่วนต่างขาด '+fmt(totals.gap)+' ครั้ง':'ไม่มีฐานเทียบที่มากกว่าศูนย์'
  get('[data-fq-total]').textContent='พบ '+fmt(selected.length)+' แถว · '+numbers+' · เกินยอด '+fmt(totals.excess)+' แถว'
  priorities.innerHTML=!state.feed?priorityList(totals,feedName,ctx):''
  if(changed&&host.isConnected&&typeof history!=='undefined'){
   const url=new URL(location.href)
   for(const [k,param] of Object.entries(filters)){
    if(state[k])url.searchParams.set(param,state[k])
    else url.searchParams.delete(param)
   }
   history.replaceState(history.state,'',url)
  }
  draw()
 }
 prev.onclick=()=>{if(page>0){page--;draw()}}
 next.onclick=()=>{if((page+1)*limit<selected.length){page++;draw()}}
 const fields=[...host.querySelectorAll('[data-fq]')]
 for(const el of fields)el[el.type==='search'?'oninput':'onchange']=()=>{
  state[el.dataset.fq]=el.value
  filter()
 }
 priorities.onclick=e=>{
  const button=e.target.closest('button[data-fq-league]')
  if(!button)return
  state.feed=get('[data-fq="feed"]').value=button.dataset.fqLeague
  filter()
  get('[data-fq="feed"]').focus()
 }
 get('[data-fq-clear]').onclick=()=>{
  for(const el of fields)state[el.dataset.fq]=el.value=''
  filter()
 }
 filter(false)
 return ()=>[d.clubs[0],...selected.map(row=>row.raw)]
}
window.rbQuality={mount}
})()
