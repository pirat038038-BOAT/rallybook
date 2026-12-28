// Day availability comes from the per-sport packet index and the season archive.
// A missing entry says nothing about whether a competition actually took place.
;(()=>{
'use strict'
const monthName=new Intl.DateTimeFormat('th-TH-u-ca-buddhist',{month:'long',year:'numeric',timeZone:'Asia/Bangkok'})
const fullDate=new Intl.DateTimeFormat('th-TH-u-ca-buddhist',{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Bangkok'})
const iso=d=>d.toISOString().slice(0,10)
const shift=(start,n)=>iso(new Date(Date.parse(start)+n*86400000))
const clear={page:null,clubset:null,slot:null,league:null}
function mount(host,{api,day,code,meta,file}){
 const {today,escape:e,select,path}=api
 const open=api.p.get('cal')==='1'
 const first=new Date(day.slice(0,7)+'-01T00:00:00Z')
 const title=code?api.sports[code][1]:'ทุกกีฬา'
 host.innerHTML=`<section class="dcal">
  <nav class="dcal-nav" aria-label="เปลี่ยนวันแข่งขัน"></nav>
  <details${open?' open':''}>
   <summary>ปฏิทินเลือกวันแข่งขัน <span>${fullDate.format(new Date(day))}</span></summary>
   <div class="dcal-body">
    <div class="dcal-month"><button type="button" data-dcal-step="-1" aria-label="เดือนก่อน">‹ <span>เดือนก่อน</span></button><strong aria-live="polite"></strong><button type="button" data-dcal-step="1" aria-label="เดือนถัดไป"><span>เดือนถัดไป</span> ›</button></div>
    <div class="dcal-legend"><span><i></i> มีข้อมูล</span><span><i></i> ยังไม่มีข้อมูล</span> · นับจากคู่แข่งขันที่บันทึกไว้สำหรับ${e(title)} ก่อนกรองรายการ</div>
    <div class="dcal-grid"></div>
    <div class="dcal-note" role="status"></div>
   </div>
  </details>
 </section>`
 const find=s=>host.querySelector(s)
 const details=find('details'),nav=find('.dcal-nav'),grid=find('.dcal-grid'),note=find('.dcal-note')
 const navLinks=()=>{
  const opts={...clear,cal:details.open?'1':null}
  nav.innerHTML=select({...opts,day:shift(day,-1)},'‹ วันก่อน')+
   select({...opts,day:today},'วันนี้',day===today)+select({...opts,day:shift(day,1)},'วันถัดไป ›')+
   (code?select({...api.reset,day,cal:opts.cal,sport:null,hub:'timeline'},'ดูการแข่งขันทุกกีฬา →'):'')
 }
 let archive,loading,failed=false
 function draw(){
  const stamp=iso(first),start=(first.getUTCDay()+6)%7
  const last=new Date(first)
  last.setUTCMonth(first.getUTCMonth()+1,0)
  const end=last.getUTCDate()
  const old=stamp<meta.fromDay
  const name=monthName.format(first)
  find('.dcal-month strong').textContent=name
  find('[data-dcal-step="-1"]').disabled=stamp==='0001-01-01'
  find('[data-dcal-step="1"]').disabled=stamp==='9999-12-01'
  if(old&&code&&!archive&&!loading&&!failed){
   loading=true
   file('meet-'+code).then(doc=>{
    if(!doc.events)throw Error('Archive unavailable')
    archive=doc.events
   }).catch(()=>{failed=true}).finally(()=>{
    loading=false
    if(details.open&&grid.isConnected)draw()
   })
  }
  note.textContent=!old?'':!code?'เลือกชนิดกีฬาเพื่อดูข้อมูลจากคลังฤดูกาลก่อน '+fullDate.format(new Date(meta.fromDay)):
    failed?'อ่านคลังฤดูกาลไม่ได้ โปรดกดรีเฟรชเพื่อลองอีกครั้ง':loading?'กำลังตรวจวันที่จากคลังฤดูกาล…':'วันย้อนหลังอ้างอิงจากคลังรายฤดูกาลของ'+title
  const cells=[]
  for(let n=1-start;n<=Math.ceil((start+end)/7)*7-start;n++){
   if(n<1||n>end){cells.push('<td></td>');continue}
   const date=shift(stamp,n-1),before=date<meta.fromDay,files=meta.timeline?.[date]
   const has=before?archive?.[date]?.length:code?files?.[code]?.length:Object.values(files||{}).some(x=>x.length)
   const other=before&&!code?'เลือกกีฬา':before&&!archive?(failed?'รอตรวจ':'กำลังตรวจ'):!before&&!meta.timeline?'รอตรวจ':''
   const flag=other?'pending':has?'yes':'no',label=other||(has?'มีข้อมูล':'ยังไม่มีข้อมูล')
   const desc=fullDate.format(new Date(date))+' · '+label+(date===today?' · วันนี้':'')
   cells.push(`<td><a data-nav class="dcal-${flag}${date===today?' dcal-today':''}" href="${e(path({...clear,day:date,cal:'1'}))}"${date===day?' aria-current="date"':''} title="${desc}" aria-label="${desc}"><b>${n}</b><span>${label}</span><i></i></a></td>`)
  }
  const rows=[]
  for(let i=0;i<cells.length;i+=7)rows.push('<tr>'+cells.slice(i,i+7).join('')+'</tr>')
  grid.innerHTML=`<table aria-label="${name}"><thead><tr>${['จ.','อ.','พ.','พฤ.','ศ.','ส.','อา.'].map(d=>'<th scope="col">'+d+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`
 }
 for(const btn of host.querySelectorAll('[data-dcal-step]'))btn.onclick=()=>{
  first.setUTCMonth(first.getUTCMonth()+Number(btn.dataset.dcalStep))
  draw()
 }
 details.ontoggle=()=>{
  navLinks()
  if(details.open)draw()
 }
 navLinks()
 if(open)draw()
}
window.rbDailyCal={mount}
})()
