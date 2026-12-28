// Compact, sport-scoped audit. Dates are observed publications, never imputed weeks.
;(()=>{
'use strict'
const n=v=>Number.isFinite(v)?v.toLocaleString('en-US'):'—'
const pct=(v,d)=>d?(100*v/d).toFixed(2)+'%':'—'
const e=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const link=(params,text)=>'<a data-nav href="/sports-center.html?'+e(new URLSearchParams(params))+'">'+e(text)+'</a>'
const table=(head,rows)=>'<div class="ra-table" tabindex="0"><table><thead><tr>'+head.map(t=>'<th scope="col">'+e(t)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const panel=(name,body,open=false)=>'<details class="ra-fold"'+(open?' open':'')+'><summary>'+e(name)+'</summary>'+body+'</details>'
const coverage=(fields,stats,d)=>table(['ข้อมูล','พบข้อมูล','ยังไม่พบ','ความครบถ้วน'],Object.entries(fields).map(([k,t])=>[t,n(stats[k]),n(d-stats[k]),pct(stats[k],d)]))
function report(doc,group){
 const book=doc[group]
 if(!book)return ''
 const sources=new Map(),list=[],summary=[]
 let prev
 for(const date of Object.keys(book).sort()){
  const issue=book[date],rows=issue.rows
  let host='ไม่มีลิงก์'
  try{host=new URL(issue.source).hostname}catch{}
  const key=host+' · '+({official:'ประกาศ',archive:'คลัง',wiki:'คลัง',month:'รายเดือน',guide:'ข้อมูลอ้างอิง'}[issue.mode]||issue.mode||'ไม่ระบุประเภท')
  if(!sources.has(key))sources.set(key,{dates:[],count:0})
  const src=sources.get(key)
  src.dates.push(date);src.count+=rows.length
  const ids=new Set(rows.map(r=>r[1]).filter(Boolean))
  const qty=i=>rows.filter(r=>i===3?Number.isFinite(r[i]):!!r[i]).length
  const score=qty(3),country=qty(4),rate=rows.length?100*score/rows.length:null
  const change=prev!=null&&rate!=null?rate-prev:null
  list.push([date,e(host),n(rows.length),n(ids.size),pct(score,rows.length),pct(country,rows.length),change==null?'—':(change>0?'+':'')+change.toFixed(2)+' pp'])
  prev=rate
 }
 for(const [name,r] of sources)summary.push([e(name),n(r.dates.length),r.dates[0],r.dates.at(-1),n(r.count)])
 return panel('แหล่งข้อมูลอันดับ · '+group,table(['แหล่งข้อมูล','ฉบับ','ครั้งแรก','ล่าสุด','แถวทั้งหมด'],summary)+'<p>นับตามประกาศที่บันทึกไว้ หนึ่งคนอาจอยู่ในหลายฉบับ</p>',true)+panel('ประวัติความครบถ้วนและการเปลี่ยนแปลง',table(['วันที่','ต้นทาง','แถว','รหัสไม่ซ้ำ','มีคะแนน','มีประเทศ','คะแนนที่บันทึกได้ Δ'],list.reverse())+'<p>pp คือผลต่างของสัดส่วนที่มีคะแนนเทียบกับฉบับก่อนหน้า ขนาดประกาศอาจเปลี่ยนไปในแต่ละฉบับ</p>')
}
function divisions(data){
 return (data.tables||[]).map(t=>panel([t.country,t.competition,t.season].filter(Boolean).join(' · '),
 '<p>'+e(t.provider)+' · ตรวจเมื่อ '+e(t.checkedAt)+'</p>'+t.groups.map(g=>'<h4>'+e(g.division)+'</h4>'+table(['อันดับ','ทีม','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','คะแนน'],
 g.rows.map(r=>[n(r.seed),link({hub:'duel',sport:'HB',a:r.team,panel:'teams'},r.team),...[r.played,r.w,r.draws,r.l,r.scored,r.allowed,r.points].map(n)]))).join(''))).join('')
}
async function mount(host,{code,ctx,doc={},group}){
 if(!host)return
 const team=['FB','BB','VB','AF','BS','IH','FS','RG','HB','CR'].includes(code)
 const sport=ctx.sports[code][1]
 host.innerHTML='<div class="ra-report"><h3>ตรวจสอบข้อมูล · '+e(sport)+'</h3><div data-ra-leagues></div>'+report(doc,group)+'<div data-ra-current role="status">กำลังตรวจข้อมูลในคลัง…</div></div>'
 const target=host.querySelector('[data-ra-current]')
 try{
  const [audit,health]=await Promise.all([ctx.data('rank-audit'),ctx.data('health')])
  if(!target.isConnected)return
  const d=audit.sports[code],line=health.sports[code]
  if(audit.built!==health.built||!d||!line)throw Error('Release changed')
  if(code==='HB'&&d.tables?.length){
   host.querySelector('[data-ra-leagues]').innerHTML='<h3>อันดับแฮนด์บอลรายลีก</h3><p>แยกตามประเทศ รายการ และฤดูกาล · เป็นตารางของแต่ละลีก</p>'+divisions(d)
  }
  const nav=[['timeline','ดูรายวัน'],['seasons','ดูฤดูกาล'],['athletes','ดูโปรไฟล์']].map(([hub,t])=>link({hub,sport:code},t)).join(' · ')
  const fields={k:'มีรหัสผู้เล่น',d:'วันเกิด',c:'สัญชาติ',fed:'ประเทศ / สหพันธ์',count:'มีประวัติลงแข่ง'}
  if(team)Object.assign(fields,{t:'ทีมต้นสังกัด',p:'ตำแหน่ง',j:'หมายเลขเสื้อ'})
  if(code==='CH')fields.born='ปีเกิด'
  const total=line.dayCount*2
  const proof=line.rankVerified==null?'':'<p>✓ ยืนยันอันดับ '+n(line.rankVerified)+' / '+n(total)+' ฝ่าย · '+link({hub:'timeline',sport:code,day:audit.day,ranking:'verified-both'},'ครบสองฝ่าย '+n(line.verifiedBoth)+' นัด')+' · '+link({hub:'timeline',sport:code,day:audit.day,ranking:'pending'},'รอยืนยันอย่างน้อยหนึ่งฝ่าย '+n(line.dayCount-line.verifiedBoth)+' นัด')+'</p>'
  const ranks=[['ต้นทาง / ทีมวาง',line.rankSource,'feed'],['คำนวณจากผลหรือคะแนน',line.rankCalc,'calc'],['ประเมินโดย Rallybook',line.rankRb,'rb'],['อ้างอิงลีกอื่น',line.rankRef,'ref'],['ยังไม่มีอันดับ',line.rankGap,'missing']]
  const pending=table(['ประเภทอันดับ','ตำแหน่งหน้าชื่อ','สัดส่วน','ดูคู่ที่เกี่ยวข้อง'],ranks.map(([label,value,key])=>[label,n(value),pct(value,total),value?link({hub:'timeline',sport:code,day:audit.day,ranking:key},'เปิดรายวัน →'):'—']))
  target.innerHTML='<p>ข้อมูลชุดวันที่ '+e(ctx.stamp(audit.built))+' น. เวลาไทย · '+nav+'</p>'+
   panel('คุณภาพอันดับรายวัน · '+n(line.dayCount)+' นัด',proof+pending+'<p>นับทั้งสองฝ่ายทุกนัด รวมคนที่แข่งขันหลายครั้งในวันเดียว</p>',true)+
   panel('ความครบถ้วนของรายการย้อนหลัง · '+n(d.seasons)+' ฤดูกาล',coverage({league:'ชื่อรายการ',country:'ประเทศ / เขต',season:'ฤดูกาล',gender:'ประเภทเพศ',teams:'มีผู้แข่งขัน',first:'มีวันที่เริ่ม',last:'มีวันสุดท้ายในคลัง',scored:'มีผลอย่างน้อยหนึ่งนัด',priced:'มีราคาอย่างน้อยหนึ่งนัด'},d.competition,d.seasons))+
   panel('โปรไฟล์และการตรวจรหัสผู้เล่น · '+n(d.count)+' ระเบียน',coverage(fields,d.fields,d.count)+'<p>พบรหัสไม่ซ้ำ '+n(d.ids)+' รหัส · ระเบียนอาจแยกตามสโมสร รหัสเดียวจึงปรากฏหลายครั้งได้ จำนวนนี้เป็นข้อมูลที่บันทึกไว้ ไม่ใช่จำนวนคำขอ API</p>')+
   (code==='TN'?'<p><a href="/index.html?section=daily">ดูข้อมูลรายวันเฉพาะเทนนิส</a></p>':'')
 }catch{target.textContent='ยังไม่สามารถโหลดรายงานรอบนี้ได้ ลองกดรีเฟรชอีกครั้ง'}
}
window.rbRankAudit={mount}
})()
