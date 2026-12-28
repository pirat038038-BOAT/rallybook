// Scope selected competitions to the day and active match filters, before pagination.
;(()=>{
'use strict'
const store='rallybook:competition-stars:1'
const category={MS:'ชายเดี่ยว',WS:'หญิงเดี่ยว',MD:'ชายคู่',WD:'หญิงคู่',XD:'คู่ผสม'}
const pct=(x,y)=>y?(100*x/y).toFixed(2)+'%':'—'
const identity=g=>JSON.stringify([g.code,g.country,g.label,g.rows[0]?.division||'',g.type,g.level])
const stars=()=>{
 try{
  const items=JSON.parse(localStorage.getItem(store))
  if(Array.isArray(items))return new Set(items.filter(x=>typeof x==='string'))
 }catch{}
 return new Set()
}
function summarize(g,api,price,day){
 const data={g,label:g.label||'ไม่ระบุชื่อ',sport:api.sports[g.code]?.[1]||g.code,
  level:g.level||'ไม่ระบุระดับ',type:category[g.type]||g.type||'ไม่ระบุประเภท',
  total:g.rows.length,scheduled:0,live:0,completed:0,other:0,both:0,one:0,none:0,invalid:0}
 let start=Infinity,end=-Infinity
 for(const r of g.rows){
  const state=api.state(r)
  data[['scheduled','live','completed'].includes(state)?state:'other']++
  data[price(r)]++
  if(['postponed','cancelled','canceled','abandoned'].includes(state))continue
  if(typeof r.start!=='string'||!/T\d\d:\d\d.*(?:Z|[+-]\d\d:?\d\d)$/i.test(r.start))continue
  const t=Date.parse(r.start)
  if(!Number.isFinite(t)||api.iso(t)!==day)continue
  start=Math.min(start,t);end=Math.max(end,t)
 }
 data.start=Number.isFinite(start)?api.time(start):''
 data.end=Number.isFinite(end)?api.time(end):''
 data.span=data.start?(start===end?data.start:data.start+' – '+data.end):'—'
 return data
}
const sum=(s,k)=>s.reduce((n,x)=>n+x[k],0)
function by(list,fn){
 const groups=new Map()
 for(const row of list){
  const key=fn(row)
  if(!groups.has(key))groups.set(key,[])
  groups.get(key).push(row)
 }
 return [...groups].sort((a,b)=>sum(b[1],'total')-sum(a[1],'total')||a[0].localeCompare(b[0],'th'))
}
let saved
function mount(host,{api,all,groups,rows,day,code,focus,price}){
 const {escape:e,num}=api
 const selected=new Set(groups.map(g=>g.id))
 const favorites=stars()
 const records=all.map(g=>summarize(g,api,price,day))
 const chosen=records.filter(r=>selected.has(r.g.id))
 const fields=['scheduled','live','completed','other','both','one','none','invalid']
 const headers=['รอแข่ง','สด ณ เวลาตรวจ','จบแล้ว','อื่น ๆ','A/B ครบ','มีฝ่ายเดียว','ไม่พบราคา','ราคาไม่ถูกต้อง']
 const count=list=>{
  const n=sum(list,'total'),ab=sum(list,'both')
  return num(list.length)+' รายการ · '+num(n)+' นัด · A/B '+num(ab)+'/'+num(n)+' ('+pct(ab,n)+')'
 }
 const drill=(list,text)=>`<button type="button" class="dlg-link" data-dlg-focus="${e(list.map(x=>x.g.id).join('.'))}">${e(text)}</button>`
 function branch(level,list){
  const types=by(list,x=>x.type)
  return `<details class="dlg-branch"><summary><b>${e(level)}</b> · ${count(list)}</summary>
    <div class="dlg-inner">${drill(list,'ดูทุกคู่ในกลุ่มนี้ →')}
    ${types.map(([type,part])=>`<details><summary><b>${e(type)}</b> · ${count(part)}</summary>
      <div class="dlg-inner">${drill(part,'ดูทุกคู่ในประเภทนี้ →')}${part.map(x=>`<div class="dlg-line">${drill([x],x.label)}<span>${e(x.g.country||'—')} · ${num(x.total)} นัด · A/B ${num(x.both)}/${num(x.total)} (${pct(x.both,x.total)})</span></div>`).join('')}</div>
    </details>`).join('')}</div></details>`
 }
 const tree=by(chosen,x=>(code?'':x.sport+' · ')+x.level)
 function row(x){
  const {g,label}=x,checked=selected.has(g.id),star=favorites.has(identity(g))
  const title=e([x.sport,g.country,label,x.type].filter(Boolean).join(' · '))
  return `<tr data-dlg-row="${e(g.id)}" class="${checked?'dlg-selected':''}">
    <td><input type="checkbox" data-dlg-check="${e(g.id)}" aria-label="เลือก ${title}" ${checked?'checked':''}></td>
    <td class="dlg-name"><button type="button" data-dlg-star="${e(g.id)}" aria-label="รายการโปรด ${title}" aria-pressed="${star}" title="รายการโปรด">${star?'★':'☆'}</button>
     <div><span>${e((code?'':x.sport+' · ')+(g.country||'ไม่ระบุประเทศ'))}</span>
      ${drill([x],label)} <span>${e(x.level)} · ${e(x.type)}</span></div></td>
    <td><strong>${num(x.total)}</strong></td><td>${x.span}</td>
    ${fields.map(f=>'<td>'+num(x[f])+'</td>').join('')}
    <td>${pct(x.both,x.total)}</td><td>${drill([x],'ดูคู่ →')}</td></tr>`
 }
 const box=document.createElement('div')
 box.className='dlg'
 host.replaceChildren(box)
 box.innerHTML=`<div class="dlg-head">
  <div><strong>ลีกและทัวร์นาเมนต์</strong> <span>· ${e(api.date(day))}</span>
  <div>เลือก ${num(chosen.length)} จาก ${num(all.length)} รายการ · ${num(rows.length)} นัด</div></div>
  <button type="button" data-dlg-only ${all.some(g=>favorites.has(identity(g)))?'':'disabled'}>★ เลือกรายการโปรด</button>
  <button type="button" data-dlg-export ${chosen.length?'':'disabled'}>Excel รายการ</button></div>
  <p>เลือกได้หลายรายการเพื่อกรองตารางและกราฟ กดชื่อรายการเพื่อดูคู่แข่งขัน เวลาไทยแสดงเวลาเริ่มคู่แรกถึงคู่สุดท้ายที่ทราบ ยกเว้นคู่เลื่อนและยกเลิก</p>
  <div class="dlg-message" role="status"></div>
  ${all.length?`<div class="dlg-scroll" role="region" aria-label="ตารางเลือกลีกและทัวร์นาเมนต์" tabindex="0"><table>
   <thead><tr><th><input type="checkbox" data-dlg-all aria-label="เลือกทุกรายการ" title="เลือกทุกรายการ"></th>
   <th>ประเทศ · ลีก / ทัวร์นาเมนต์</th><th>ทุกนัด</th><th>เวลาเริ่ม (ไทย)</th>${headers.map(h=>'<th>'+h+'</th>').join('')}<th>% A/B ครบ</th><th>คู่แข่งขัน</th></tr></thead>
   <tbody>${records.map(row).join('')}</tbody>
   <tfoot><tr><td></td><td>รวมที่เลือก</td><td>${num(rows.length)}</td><td></td>${fields.map(k=>'<td>'+num(sum(chosen,k))+'</td>').join('')}<td>${pct(sum(chosen,'both'),rows.length)}</td><td></td></tr></tfoot>
  </table></div>`:'<p>ไม่มีรายการตรงกับวันที่และตัวกรอง</p>'}
  <div class="dlg-tree"><strong>แมตช์และราคา A/B แยกตามกลุ่มและประเภท</strong>
   <p>นับเฉพาะรายการที่เลือกในวันนี้ เปอร์เซ็นต์คิดจากนัดที่มีราคาทั้งสองฝ่ายในชุดข้อมูล</p>
   ${tree.length?tree.map(([title,part])=>branch(title,part)).join(''):'เลือกรายการในตารางเพื่อดูรายละเอียด'}</div>`
 const main=box.querySelector('[data-dlg-all]')
 if(!main)return
 main.indeterminate=selected.size>0&&selected.size<all.length
 main.checked=selected.size===all.length
 const area=box.querySelector('.dlg-scroll'),message=box.querySelector('.dlg-message')
 const only=box.querySelector('[data-dlg-only]')
 const inputs=[...box.querySelectorAll('[data-dlg-check]')]
 if(saved&&saved.day===day&&saved.code===code){
  const pos=saved
  saved=null
  area.scrollTop=pos.top
  area.scrollLeft=pos.left
  const target=inputs.find(t=>t.dataset.dlgCheck===pos.id)||main
  target.focus({preventScroll:true})
  window.scrollTo({top:pos.y,behavior:'instant'})
 }
 function update(ids,id){
  saved={day,code,id,top:area.scrollTop,left:area.scrollLeft,y:window.scrollY}
  api.navigate(api.path({clubset:ids.length===all.length?null:ids.join('.')||'none'}))
 }
 box.onchange=ev=>{
  if(ev.target===main)update(main.checked?all.map(g=>g.id):[])
  else if(ev.target.hasAttribute('data-dlg-check'))update(inputs.filter(t=>t.checked).map(t=>t.dataset.dlgCheck),ev.target.dataset.dlgCheck)
 }
 box.onclick=ev=>{
  const b=ev.target.closest('button')
  if(!b)return
  const {dlgFocus,dlgStar}=b.dataset
  if(dlgFocus)return focus(dlgFocus)
  if(b===only)return update(all.filter(g=>favorites.has(identity(g))).map(g=>g.id))
  if(dlgStar){
   const key=identity(all.find(g=>g.id===dlgStar))
   favorites.has(key)?favorites.delete(key):favorites.add(key)
   b.textContent=favorites.has(key)?'★':'☆'
   b.setAttribute('aria-pressed',String(favorites.has(key)))
   only.disabled=!all.some(g=>favorites.has(identity(g)))
   try{localStorage.setItem(store,JSON.stringify([...favorites]))}
   catch{message.textContent='บันทึกรายการโปรดในเครื่องนี้ไม่ได้'}
  }
  if(b.hasAttribute('data-dlg-export')){
   const out=[['วันที่ไทย','กีฬา','ประเทศ','รายการ','กลุ่ม','ประเภท','ทุกนัด','เวลาเริ่มแรก','เวลาเริ่มสุดท้าย',...headers,'% A/B ครบ']]
   for(const x of chosen)out.push([day,x.sport,x.g.country||'',x.label,x.level,x.type,x.total,x.start,x.end,...fields.map(k=>x[k]),pct(x.both,x.total)])
   try{window.saveRows('Rallybook-'+(code||'all')+'-leagues-'+day,out,'xlsx')}
   catch{message.textContent='ส่งออกตารางไม่สำเร็จ กรุณาลองอีกครั้ง'}
  }
 }
}
window.rbLeagues={mount}
})()
