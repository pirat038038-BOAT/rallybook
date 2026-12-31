// Club, stadium and referee views share the exact game rows selected by the report filters.
;(()=>{
'use strict'
const sum=a=>a.reduce((s,v)=>s+v,0)
const ratio=(a,b)=>b?(a*100/b).toFixed(1)+'%':'—'
const avg=a=>a.length?(sum(a)/a.length).toFixed(2):'—'
const sides=({g,i})=>[g.score[i],g.score[1-i]]
const result=([a,b])=>a>b?0:a===b?1:2
const form=rows=>rows.reduce((v,row)=>{v[result(sides(row))]++;return v},[0,0,0])
const group=(rows,fn)=>{
 const groups=new Map()
 for(const row of rows){
  const key=fn(row)
  if(!key)continue
  if(!groups.has(key))groups.set(key,[])
  groups.get(key).push(row)
 }
 return [...groups].sort((a,b)=>b[1].length-a[1].length)
}
const start=g=>Date.parse(g.start||g.day+'T12:00:00Z')
const dayGap=(a,b)=>Math.round((Date.parse(a.day)-Date.parse(b.day))/86400000)
function distance(a,b){
 if(![a?.lat,a?.lon,b?.lat,b?.lon].every(Number.isFinite))return null
 const rad=Math.PI/180
 const z=Math.sin((a.lat-b.lat)*rad/2)**2+Math.cos(a.lat*rad)*Math.cos(b.lat*rad)*Math.sin((a.lon-b.lon)*rad/2)**2
 return Math.round(12742*Math.asin(Math.sqrt(Math.min(1,z))))
}
function periods(rows){
 const times=Array.from({length:7},()=>[0,0])
 let count=0
 for(const {g,i} of rows){
  if(!g.timed&&sum(g.score)>0)continue
  count++
  for(const side of [0,1])for(const [m]of g.timed?.[side]||[])times[Math.min(6,Math.ceil(m/15)-1)][side===i?0:1]++
 }
 return {times,count}
}
function split(rows){
 return rows.flatMap(({g,i})=>{
  const h=g.ht||((g.timed||!sum(g.score))?(g.timed||[[],[]]).map(goals=>goals.filter(([m])=>m<=45).length):null)
  if(!h||g.timed?.flat().some(([m])=>m>90)||g.score.some((x,j)=>x<h[j]))return []
  const first=[h[i],h[1-i]],second=sides({g,i}).map((v,k)=>v-first[k])
  return [{first,second,won:first[0]<first[1]&&result(sides({g,i}))===0}]
 })
}
function mount(host,ctx){
 if(!host)return
 const {ix,p,type,link,esc,n,day,clubName,feeds,loadPlayer}=ctx
 const club=type==='fixtures',ref=type==='ref'
 const title=club?'วิเคราะห์ทีม':ref?'สถิติผู้ตัดสิน':'สถิติสนาม'
 const id=club?(ctx.all[0]?.g[ctx.all[0]?.i?'bId':'aId']||p.get('fcClub')):null
 const previous=host.querySelector('.ft-main')
 const control=k=>host.querySelector('[data-ft="'+k+'"]')
 const before=k=>control(k)?.value||''
 const last=before('count'),venue=before('venue'),person=before('person')
 const expanded=previous?.open??true
 if(!ctx.rows.length){host.replaceChildren();return}
 const opts=(pairs,wanted)=>pairs.map(([k,t])=>`<option value="${esc(k)}"${String(k)===wanted?' selected':''}>${esc(t)}</option>`).join('')
 const table=(head,body)=>`<div class="ft-scroll"><table><thead><tr>${head.map(v=>'<th>'+esc(v)+'</th>').join('')}</tr></thead><tbody>${body.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
 const note=t=>`<p class="ft-note">${t}</p>`
 const box=(name,content,open=false)=>`<details class="ft-sub"${open?' open':''}><summary>${name}</summary>${content}</details>`
 const cards=list=>`<div class="ft-kpis">${list.map(([k,v,b])=>`<div><span>${k}</span><b>${v}</b><small>${b}</small></div>`).join('')}</div>`
 const wl=(arr,labels=club?['ชนะ','เสมอ','แพ้']:['เหย้าชนะ','เสมอ','เยือนชนะ'])=>{
  const w=form(arr)
  return `<div class="ft-balance">${w.map((v,j)=>`<span style="width:${arr.length?v*100/arr.length:0}%"></span>`).join('')}</div><div class="ft-record">${w.map((v,j)=>`<span>${labels[j]} <b>${n(v)}</b> (${ratio(v,arr.length)})</span>`).join('')}</div>`
 }
 const all=[...ctx.all].sort((a,b)=>start(b.g)-start(a.g))
 const prior=new Map(all.map(({g},idx)=>[g.id,all[idx+1]?.g]))
 const source=[...ctx.rows].sort((a,b)=>start(b.g)-start(a.g))
 host.innerHTML=`<details class="ft-main"${expanded?' open':''}><summary>${title} · <span data-ft-num></span></summary>
  <div class="ft-tools"><label>ช่วงวิเคราะห์<select data-ft="count">${opts([['','ทั้งหมด'],...[5,10,15,20,25].map(x=>[x,x+' นัดล่าสุด'])],last)}</select></label>
  ${club?'<label>สนาม<select data-ft="venue">'+opts([['','ทุกสนาม'],['0','เหย้า'],['1','เยือน'],['neutral','สนามกลาง']],venue)+'</select></label>':''}
  <small>ใช้ฤดูกาลและรายการที่เลือกด้านบน · ตัวเลือกนี้มีผลเฉพาะบทวิเคราะห์</small></div>
  <div data-ft-body></div></details>`
 const body=host.querySelector('[data-ft-body]')
 function history(rows){
  const sets=group(rows,r=>r.competition)
  if(!sets.length)return ''
  return box('แนวโน้มอันดับและ Elo รายแมตช์',`<select aria-label="รายการสำหรับกราฟ" data-ft="graph">${opts(sets.map(([k,v])=>[k,(feeds[k]||v[0].g.league||k)+' · '+v.length+' นัด']),sets[0][0])}</select><div data-chart></div>`,true)
 }
 function plot(rows){
  const points=rows.filter(x=>x.competition===before('graph')).reverse()
  const hostChart=body.querySelector('[data-chart]')
  if(!hostChart)return
  const chart=(key,caption)=>{
   const vals=points.map(({g,i})=>g[key]?.[i])
   const known=vals.filter(Number.isFinite)
   if(!known.length)return note(caption+' · ยังไม่มีข้อมูลที่ยืนยันได้')
   const low=Math.min(...known),high=Math.max(...known),width=Math.max(610,hostChart.clientWidth,points.length*92+25)
   const inc=(width-22)/points.length
   let prev='',lastBasis=''
   const lines=[],dots=[]
   points.forEach(({g,i},j)=>{
    const x=11+inc*(j+.5),value=vals[j],opp=g[i?'a':'b']
    const y=high===low?66:28+80*(key!=='elo'?value-low:high-value)/(high-low)
    if(Number.isFinite(value)){
     const basis=key==='priorRank'?g.priorBasis:g.rankKind
     if(prev&&basis===lastBasis)lines.push(`<line ${prev} x2="${x}" y2="${y}"/>`)
     lastBasis=basis
     prev=`x1="${x}" y1="${y}"`
     dots.push(`<circle cx="${x}" cy="${y}" r="4"/><text x="${x}" y="${y-10}">${key!=='elo'?'#':''}${value}</text>`)
    }else prev=''
    const limit=Math.max(9,Math.floor((inc-15)/8))
    const label=opp.length>limit?opp.slice(0,limit-1)+'…':opp
    dots.push(`<a href="${esc('/sports-center.html?hub=athletes&sport=FB&fcMatch='+encodeURIComponent(g.id))}"><title>${esc(day(g.day)+' · '+opp+' · '+sides({g,i}).join('–')+' · '+(value??'—')+(key==='priorRank'&&g.priorDate?' · '+(g.priorBasis==='round'?'หลังจบรอบ':'คำนวณ')+' ถึง '+day(g.priorDate):''))}</title><text x="${x}" y="137">${esc(label)}</text><text x="${x}" y="155">${g.day.slice(8)}/${g.day.slice(5,7)}</text><rect x="${x-inc/2}" y="0" width="${inc}" height="160" fill="transparent"/></a>`)
   })
   return `<div class="ft-caption">${caption} · ${n(known.length)}/${n(points.length)} นัด</div><div class="ft-scroll" data-end><svg style="width:${width}px;height:164px" width="${width}" height="164" viewBox="0 0 ${width} 164" role="img" aria-label="${caption}"><g stroke="#137862" stroke-width="2.5">${lines.join('')}</g>${dots.join('')}</svg></div>`
  }
  hostChart.innerHTML=chart('rank','อันดับก่อนแข่งที่บันทึกได้')+(points.some(x=>x.g.priorRank)?chart('priorRank','อันดับอ้างอิงจากรอบก่อนหรือคำนวณถึงวันก่อนแข่ง'):'')+chart('elo','Elo ก่อนแข่ง · Rallybook')+note('เก่า → ล่าสุด · กดวันที่เพื่อดูรายงาน · Elo คำนวณจากผลที่มีในคลังแยกรายการ เริ่ม 1,500 และ K = 20 อัปเดตเมื่อสิ้นวัน ไม่ใช่อันดับทางการ')
  hostChart.querySelectorAll('[data-end]').forEach(el=>{el.scrollLeft=el.scrollWidth})
 }
 function timing(rows){
  const {times,count}=periods(rows),halves=split(rows),max=Math.max(1,...times.flat())
  const half=key=>[sum(halves.map(x=>x[key][0])),sum(halves.map(x=>x[key][1]))]
  const comeback=halves.filter(x=>x.first[0]<x.first[1])
  return box('ประตูทุก 15 นาทีและผลงานรายครึ่ง',(!count?note('ยังไม่มีนัดที่ยืนยันเวลาทุกประตูได้'):`<div class="ft-caption">${club?'ยิงได้ / เสีย':'ทีมเหย้า / ทีมเยือน'} · ${n(count)} นัดที่ทราบเวลาครบ</div><div class="ft-times">${times.map(([a,b],j)=>`<div><span>${a}</span><i style="width:${100*a/max}%"></i><b>${['1–15','16–30','31–45+','46–60','61–75','76–90+','ต่อเวลา'][j]}</b><i style="width:${100*b/max}%"></i><span>${b}</span></div>`).join('')}</div>`)+
    (halves.length?cards([['ครึ่งแรก',half('first').join(' – '),'ประตูรวม '+n(halves.length)+' นัด'],['ครึ่งหลัง',half('second').join(' – '),'ประตูรวม'],['ตามครึ่งแรกแล้วชนะ',ratio(comeback.filter(x=>x.won).length,comeback.length),'ตามอยู่ '+n(comeback.length)+' นัด']]):'')+
    note('ทดเวลารวมกับช่วงท้ายของครึ่งนั้น · เทียบครึ่งหลังเฉพาะที่มีสกอร์พักครึ่งหรือเวลาทุกประตูและไม่พบประตูช่วงต่อเวลา'))
 }
 function officials(rows){
  const sideStats=(key,label)=>{
   const v=rows.flatMap(({g})=>g.stats?.every(t=>Number.isFinite(t[key]))&&g.stats.length===2?[g.stats[0][key]+g.stats[1][key]]:[])
   return [label,avg(v),n(v.length)+' นัดที่มีข้อมูลครบ']
  }
  const neutral=rows.filter(x=>!x.g.neutral)
  const perTeam=group(rows.flatMap(({g})=>[0,1].map(i=>({g,i}))),r=>r.g[r.i?'bId':'aId'])
  const att=rows.map(r=>r.g.attendance).filter(Number.isFinite)
  return wl(neutral)+note('นับผลเหย้าและเยือน '+n(neutral.length)+' นัดที่ไม่ระบุว่าเป็นสนามกลาง')+cards(ref?[sideStats('yellow','ใบเหลือง / นัด'),sideStats('red','ใบแดง / นัด'),sideStats('pens','จุดโทษที่ยิง / นัด')]:
   [['ผู้ชมเฉลี่ย',att.length?n(Math.round(sum(att)/att.length)):'—',n(att.length)+' นัด'],['ผู้ชมสูงสุด',att.length?n(Math.max(...att)):'—','คน'],['ประตูต่อเกม',avg(rows.map(x=>sum(x.g.score))),n(rows.length)+' นัด']])+
   box('ผลงานของแต่ละทีม',table(['ทีม','นัด','ชนะ','เสมอ','แพ้','ชนะ %','ได้ – เสีย'],perTeam.map(([tid,list])=>[link({fcClub:tid,fcView:'fixtures'},esc(clubName(ix,tid))),n(list.length),...form(list),ratio(form(list)[0],list.length),[0,1].map(j=>sum(list.map(x=>sides(x)[j]))).join(' – ')])),true)
 }
 function schedule(rows){
  const breaks=rows.flatMap(({g})=>prior.get(g.id)?[Math.max(0,dayGap(g,prior.get(g.id))-1)]:[])
  const base=ix.teams[id]?.club?.stadium
  const data=rows.slice(0,30).map(({g,i})=>{
   const other=ix.teams[g.aId]?.club?.stadium
   const km=i&&!g.neutral&&other?.name===g.venue?distance(base,other):null
   const gap=prior.get(g.id)?Math.max(0,dayGap(g,prior.get(g.id))-1):null
   return [link({fcMatch:g.id},day(g.day)),esc(g[i?'a':'b']),g.neutral?'กลาง':i?'เยือน':'เหย้า',n(gap),n(km),g.weather?n(g.weather.temp)+' °C':'—']
  })
  return box('วันพัก การเดินทาง และสภาพอากาศ',cards([['วันพักเฉลี่ย',avg(breaks),breaks.length+' ช่วง'],['พักไม่เกิน 2 วัน',n(breaks.filter(v=>v<=2).length),'ช่วง'],['แข่งใน 14 วัน',n(all.filter(x=>dayGap(rows[0].g,x.g)>=0&&dayGap(rows[0].g,x.g)<14).length),'นับถึงนัดล่าสุดที่เลือก']])+
    table(['วันที่','คู่แข่ง','สนาม','วันพัก','ระยะตรง (กม.)','อุณหภูมิ'],data)+note('แสดงสูงสุด 30 นัดล่าสุด · วันเต็มที่คั่นระหว่างเกมในคลังทุกการแข่งขัน · ระยะเส้นตรงจากสนามเหย้าปัจจุบันเมื่อยืนยันชื่อสนามเยือนได้ · อากาศโดยประมาณใกล้เวลาแข่งจาก <a href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo</a>'))
 }
 function people(rows){
  const players=Object.entries(ix.people).flatMap(([pid,r])=>r.teams.includes(id)&&r.played?[[pid,r.name]]:[]).sort((a,b)=>a[1].localeCompare(b[1]))
  const staff=group(rows,x=>x.g.manager?.[x.i])
  const forms=group(rows,x=>x.g.formation?.[x.i])
  const units=['ผู้รักษาประตู','กองหลัง','กองกลาง','กองหน้า'].map((label,k)=>{
   const u=rows.flatMap(x=>x.g.units?.[x.i]?.[k]?[x.g.units[x.i][k]]:[])
   const total=j=>sum(u.map(x=>x[j]))
   return [label,n(total(0)),...[1,3,5].map(j=>total(j+1)?(total(j)*100/total(j+1)).toFixed(1):'—')]
  })
  const head=['ชื่อ / แผน','ช่วงที่พบ','นัด','ชนะ','เสมอ','แพ้','% ชนะ']
  const summarize=grouped=>grouped.map(([v,list])=>[esc(v),day(list.at(-1).g.day)+' – '+day(list[0].g.day),list.length,...form(list),ratio(form(list)[0],list.length)])
  return box('มีและไม่มีนักเตะในสนาม · ผลงานตามตำแหน่ง',`<label>นักเตะของทีม<select data-ft="person">${opts([['','เลือกนักเตะ'],...players],person)}</select></label><div data-impact></div>`+table(['ตำแหน่ง','ลงเล่น','ประตู / 100','แอสซิสต์ / 100','ยิง / 100'],units)+note('คำนวณต่อการลงเล่น 100 ครั้งเฉพาะสถิติที่บันทึกได้ในตำแหน่งนั้น · ไม่อนุมานสาเหตุจากผลแพ้ชนะ'))+
   box('ผู้จัดการทีมและแผนการเล่น',staff.length||forms.length?table(head,[...summarize(staff),...summarize(forms)])+note('แยกตามชื่อและแผนที่พบในรายงาน · ช่วงวันที่คือแมตช์แรกถึงล่าสุดที่พบในตัวกรอง · แหล่งข้อมูล ESPN และ <a href="https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679" target="_blank" rel="noopener">Player Scores</a>'):note('ยังไม่มีชื่อผู้จัดการทีมหรือแผนที่ยืนยันได้'))
 }
 async function impact(rows){
  const pid=before('person'),target=host.querySelector('[data-impact]')
  target.textContent=pid?'กำลังตรวจใบรายชื่อ…':''
  if(!pid)return
  try{
   const data=await loadPlayer(pid)
   if(!target.isConnected||before('person')!==pid)return
   const played=new Map(data.filter(x=>x.tid===id).map(x=>[x.g.id,x.s.role]))
   const yes=rows.filter(x=>['starter','sub','played'].includes(played.get(x.g.id)))
   const no=rows.filter(x=>played.get(x.g.id)==='unused')
   target.innerHTML=`<h4>ลงสนาม ${yes.length} นัด</h4>${wl(yes)}<h4>มีชื่อแต่ยืนยันว่าไม่ได้ลง ${no.length} นัด</h4>${wl(no)}`+note('แยกออก '+n(rows.length-yes.length-no.length)+' นัดที่ไม่มีหลักฐานพอ · '+link({athlete:pid,fcClub:id,fcTab:'analysis',fcTeam:id},'ดูกราฟนักเตะ ›'))
  }catch{target.textContent='โหลดใบรายชื่อไม่สำเร็จ กรุณาลองอีกครั้ง'}
 }
 function draw(){
  let rows=source.filter(({g,i})=>!before('venue')||(g.neutral?'neutral':String(i))===before('venue')).slice(0,Number(before('count'))||source.length)
  host.querySelector('[data-ft-num]').textContent=n(rows.length)+' นัด'
  if(!rows.length){body.innerHTML=note('ไม่มีนัดที่ตรงกับตัวเลือกนี้');return}
  const clean=rows.filter(x=>sides(x)[1]===0).length,btts=rows.filter(x=>Math.min(...x.g.score)>0).length
  const info=cards([['ยิง / นัด',avg(rows.map(x=>sides(x)[0])),'เสีย '+avg(rows.map(x=>sides(x)[1]))+' / นัด'],['คลีนชีต',ratio(clean,rows.length),n(clean)+' นัด'],['ทั้งสองทีมทำประตู',ratio(btts,rows.length),n(btts)+' นัด']])
  body.innerHTML=club?wl(rows)+info+history(rows)+timing(rows)+people(rows)+schedule(rows):officials(rows)+timing(rows)
  if(club){
   if(control('graph'))control('graph').onchange=()=>plot(rows)
   plot(rows)
   control('person').onchange=()=>impact(rows)
   impact(rows)
  }
 }
 control('count').onchange=draw
 if(club)control('venue').onchange=draw
 draw()
}
window.rbTeams={mount,form,periods,split,distance}
})()
