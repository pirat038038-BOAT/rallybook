// Scope every figure to the shared day selection, before pagination.
;(()=>{
'use strict'
const categories=[
 ['scheduled','รอแข่งขัน','gray'],['live','กำลังแข่งขัน','green'],
 ['completed','จบการแข่งขัน','blue'],['other','อื่น ๆ / รอตรวจสอบ','amber']
]
const outcomes=[['a','ฝ่าย A ชนะ','blue'],['b','ฝ่าย B ชนะ','purple'],['draw','เสมอ','gray'],['unknown','ผลยังไม่ยืนยัน','amber']]
const prices=[['both','มีราคาทั้งสองฝ่าย','green'],['one','มีราคาฝ่ายเดียว','amber'],['none','ไม่พบราคา','red'],['invalid','รูปแบบราคาไม่ยืนยัน','gray']]
const freshness=[['fresh','ตรวจภายใน 1 ชั่วโมง','blue'],['stale','เกิน 1 ชั่วโมง','red'],['unknown','เวลาไม่ยืนยัน','gray']]
const reasons=[
 ['stale','ตรวจราคาเกิน 1 ชั่วโมง'],['none','ไม่พบราคา A/B'],['one','มีราคาที่ใช้ได้ฝ่ายเดียว'],
 ['invalid','รูปแบบราคาไม่ถูกต้อง'],['noTime','ไม่มีเวลาตรวจราคา'],['badTime','เวลาไม่ถูกต้องหรือไม่ระบุเขตเวลา'],['future','เวลาตรวจอยู่ในอนาคต']
]
const checks=[
 ['unrecorded','ไม่มีบันทึกสถานะการตรวจ'],['failed','ดึงข้อมูลไม่สำเร็จ'],['deferred','เลื่อนการตรวจ'],
 ['missing_response','ต้นทางไม่ส่งคู่แข่งขันกลับ'],['no_price','ต้นทางยังไม่มีราคาครบ'],['ambiguous_identity','ระบุตัวแมตช์ไม่ชัดเจน'],
 ['conflicting_response','ข้อมูลต้นทางขัดแย้ง'],['invalid_identity_or_market','แมตช์หรือตลาดยังไม่ยืนยัน'],
 ['ok','ตรวจสำเร็จ'],['retained_prematch','เก็บราคาก่อนแข่งไว้'],['other','สถานะอื่น']
]
const labelKey=(items,value)=>items.some(([k])=>k===value)?value:'other'
const percent=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—'
function timestamp(s){
 return typeof s==='string'&&/T\d\d:\d\d.*(?:Z|[+-]\d\d:?\d\d)$/i.test(s)?Date.parse(s):NaN
}
function age(s,now){
 if(s==null||s==='')return 'noTime'
 const t=timestamp(s)
 return !Number.isFinite(t)?'badTime':t>now?'future':now-t>3600000?'stale':'fresh'
}
const freshnessKey=k=>k==='fresh'||k==='stale'?k:'unknown'
function facts(r,{api,price}){
 const status=api.state(r)
 // A price feed can replace provider/checkedAt. Never use its timestamp for the fixture.
 const seen=r.matchCheckedAt||(!r.prices?r.checkedAt:null)
 const source=r.matchProvider||(!r.prices?r.provider:null)
 const quote=r.priceInfo?.checkedAt||(r.prices?r.checkedAt:r.history?.checkedAt)
 const vendor=r.prices?r.provider:r.history?.provider
 const odds=price(r)
 const reason=odds==='both'?age(quote,api.now):odds
 const check=r.priceCheck?.status
 return {r,status,odds,seen,source,quote,vendor,reason,
  active:status==='scheduled'||status==='live',
  outcome:['a','b','draw'].includes(r.winner)?r.winner:'unknown',
  matchAge:freshnessKey(age(seen,api.now)),
  priceAge:odds==='both'?freshnessKey(reason):'incomplete',
  check:typeof check==='string'&&check.trim()?labelKey(checks,check):'unrecorded'}
}
function mount(host,ctx){
 const {api,day,groups,rows,mode,focus}=ctx
 const {escape:e,num}=api
 const data=rows.map(r=>facts(r,ctx)),total=data.length
 const active=data.filter(x=>x.active),finished=data.filter(x=>x.status==='completed')
 const quoted=data.filter(x=>x.odds==='both'||x.odds==='one')
 const gaps=active.filter(x=>x.reason!=='fresh')
 const title=mode==='graphs'?'กราฟติดตามการแข่งขัน':'ตรวจสอบคุณภาพข้อมูล'
 const lead='<div class="dq-lead"><h3>'+title+'</h3><span>'+e(api.date(day))+' · '+num(total)+' นัด · '+num(groups.length)+' รายการ</span></div>'
 const card=(title,content,wide=false)=>'<section class="dq-card'+(wide?' dq-wide':'')+'"><h4>'+title+'</h4>'+content+'</section>'
 const note=text=>'<p class="dq-note">'+text+'</p>'
 function bar(label,count,outOf,color){
  const width=outOf?100*count/outOf:0
  return '<div class="dq-bar"><div class="dq-stat"><span>'+label+'</span><b>'+num(count)+' นัด · '+percent(count,outOf)+'</b></div>'+
   '<div class="dq-track" aria-hidden="true"><div class="dq-'+color+'" style="width:'+width+'%"></div></div></div>'
 }
 function distribution(records,items,key,sort=false){
  if(!records.length)return note('ไม่มีนัดที่เข้าเกณฑ์ในชุดที่เลือก')
  const counts=new Map()
  for(const row of records){
   const k=key(row);counts.set(k,(counts.get(k)||0)+1)
  }
  const list=items.map(([k,label,color])=>[label,counts.get(k)||0,color||'amber'])
  if(sort)list.sort((a,b)=>b[1]-a[1])
  return list.map(([label,n,color])=>bar(label,n,records.length,color)).join('')
 }
 function graphs(){
  const ordered=groups.map((g,i)=>({...g,i})).filter(g=>g.rows.length).sort((a,b)=>b.rows.length-a.rows.length)
  const leaders=ordered.slice(0,12),rest=ordered.slice(12)
  let list=leaders.map(g=>{
   const name=[api.sports[g.code]?.[1],g.country,g.type].filter(Boolean).join(' · ')
   return bar('<button type="button" data-dq-group="'+g.i+'">'+e(g.label)+'</button> <small>'+e(name)+'</small>',g.rows.length,total,'blue')
  }).join('')
  if(rest.length)list+=bar('อีก '+num(rest.length)+' รายการ',rest.reduce((s,g)=>s+g.rows.length,0),total,'gray')
  return card('สถานะการแข่งขัน',distribution(data,categories,x=>labelKey(categories,x.status)))+
   card('ผลการแข่งขันที่จบแล้ว · '+num(finished.length)+' นัด',distribution(finished,outcomes,x=>x.outcome)+
    note('A และ B เรียงตามรายชื่อในตาราง นับผลจากฝ่ายชนะหรือผลเสมอที่ยืนยันแล้ว'))+
   card('ความครบถ้วนของราคา A/B',distribution(data,prices,x=>x.odds)+
    note('นับราคา A และ B ที่บันทึกไว้ในตลาดสองทางหรือ 1X2 ของแต่ละนัด รวมราคาปิดจากคลังเมื่อมีข้อมูล'),true)+
   card('จำนวนแมตช์แยกตามรายการ'+(rest.length?' · 12 อันดับแรก':''),note('กดชื่อรายการเพื่อดูคู่แข่งขัน')+list,true)
 }
 function quality(){
  const valid=t=>Number.isFinite(timestamp(t))&&timestamp(t)<=api.now
  const table=(headers,body)=>'<div class="dq-scroll" role="region" aria-label="'+headers[0]+'" tabindex="0"><table><thead><tr>'+
   headers.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>'
  const tr=cells=>'<tr>'+cells.map((value,i)=>i?'<td>'+value+'</td>':'<th scope="row">'+value+'</th>').join('')+'</tr>'
  const field=(name,key,base=data)=>{
   const n=base.filter(key).length
   return tr([name,num(n)+' / '+num(base.length),num(base.length-n),percent(n,base.length)])
  }
  const present=s=>s!=null&&String(s).trim()!==''&&s!=='—'&&!/^(TBD|TBA|unknown)( home| away)?$/i.test(s)
  const known=(x,i)=>Number.isInteger(x.r.positions?.[i]?.[0])&&x.r.positions[i][0]>0
  const columns=table(['ข้อมูลที่ตรวจ','มีข้อมูล / ฐาน','ขาด','สัดส่วน'],[
   field('กีฬาและรหัสแมตช์',x=>x.r.code&&x.r.id),field('ประเทศ / เขต',x=>present(x.r.country)),field('ลีก / รายการ',x=>present(x.r.league)),
   field('วันที่แข่งขัน',x=>x.r.date===day),field('เวลาเริ่มของคู่แข่งขัน',x=>Number.isFinite(timestamp(x.r.start))&&!['round','event'].includes(x.r.timeBasis)),
   field('ฝ่าย A',x=>present(x.r.a)),field('ฝ่าย B',x=>present(x.r.b)),field('สถานะที่ยืนยัน',x=>x.status&&x.status!=='unconfirmed'),
   field('อันดับ A รวม RB',x=>known(x,0)),field('อันดับ B รวม RB',x=>known(x,1)),
   field('สกอร์เฉพาะนัดจบ',x=>present(x.r.score),finished),field('ผลแพ้ชนะ / เสมอเฉพาะนัดจบ',x=>x.outcome!=='unknown',finished),
   field('แหล่งข้อมูลแมตช์',x=>x.source),field('เวลาตรวจแมตช์',x=>valid(x.seen)),field('ราคา A',x=>x.odds==='both'||x.odds==='one'&&side(x,0)),
   field('ราคา B',x=>x.odds==='both'||x.odds==='one'&&side(x,-1)),field('ราคา A/B ครบ',x=>x.odds==='both'),
   field('ผู้ให้ราคา',x=>x.r.book||x.r.history?.book,quoted),field('เวลาตรวจราคา',x=>valid(x.quote),quoted),
   field('เวลาออกราคา / อัปเดตจากต้นทาง',x=>[x.r.at,x.r.tickAt,x.r.history?.lastAt,x.r.history?.closeAt].some(valid),quoted)
  ].join(''))
  function side(x,i){
   const v=(x.r.prices||x.r.history?.closing)?.at?.(i)
   return Number.isFinite(v)&&v>0
  }
  function providers(items,isQuote){
   const by=new Map()
   for(const x of items){
    const provider=(isQuote?x.vendor:x.source)||'ไม่ระบุแหล่ง'
    if(!by.has(provider))by.set(provider,[])
    by.get(provider).push(x)
   }
   if(!by.size)return note('ยังไม่มีราคาที่ใช้ตรวจสอบได้ในรายการที่เลือก')
   return table([isQuote?'แหล่งราคา':'แหล่งแมตช์','นัด','มีเวลาตรวจ','ตรวจล่าสุด (ไทย)','ราคา A/B ครบ','รอ / สด','ตรวจ ≤ 1 ชม.'],[...by.entries()].sort((a,b)=>b[1].length-a[1].length).map(([provider,xs])=>{
    const times=xs.map(x=>isQuote?x.quote:x.seen).filter(valid).sort((a,b)=>timestamp(b)-timestamp(a))
    const current=xs.filter(x=>x.active)
    const fresh=current.filter(x=>(isQuote?x.priceAge:x.matchAge)==='fresh').length
    const src=xs.map(x=>isQuote?(x.r.prices?x.r.source:x.r.history?.source):x.r.matchSource||(!x.r.prices&&x.r.source)).find(s=>typeof s==='string'&&/^https:\/\/[^/]/i.test(s))
    const label=src?'<a target="_blank" rel="noopener noreferrer" href="'+e(src)+'" title="เปิดตัวอย่างข้อมูลต้นทาง">'+e(provider)+' ↗</a>':e(provider)
    return tr([label,num(xs.length),num(times.length),times.length?e(api.stamp(times[0])):'—',num(xs.filter(x=>x.odds==='both').length),num(current.length),current.length?num(fresh)+' / '+num(current.length):'—'])
   }).join(''))
  }
  let html='<div class="dq-wide"><b>ความสดของข้อมูลใน 1 ชั่วโมง</b>'+note('ประเมินเมื่อ '+e(api.stamp(new Date(api.now).toISOString()))+' น. ตามเวลาไทย · รอแข่งหรือกำลังแข่ง '+num(active.length)+' นัด · ตัดสถานะอื่นออก '+num(total-active.length)+' นัด')+'</div>'
  if(active.length){
   html+=card('เวลาตรวจข้อมูลแมตช์หลัก',distribution(active,freshness,x=>x.matchAge))+
    card('เวลาตรวจราคาคู่ A/B',distribution(active,[...freshness,['incomplete','ราคา A/B ไม่ครบ','amber']],x=>x.priceAge))+
    '<div class="dq-wide">'+note('เวลาตรวจราคาเป็นเวลาที่ระบบตรวจชุดข้อมูล แยกจากเวลาที่เจ้ามือออกราคา เวลาที่อยู่ในอนาคตหรือไม่มีเขตเวลาถือว่ายังไม่ยืนยัน')+'</div>'
   if(gaps.length){
    html+=card('ลักษณะช่องว่างราคา A/B · '+num(gaps.length)+' นัด',distribution(gaps,reasons,x=>x.reason,true))+
     card('สถานะการตรวจราคาที่บันทึกไว้',gaps.some(x=>x.check!=='unrecorded')?distribution(gaps,checks,x=>x.check,true):
      bar('ไม่มีบันทึกสถานะการตรวจ',gaps.length,gaps.length,'gray')+note('ยังไม่มีข้อมูล priceCheck ของนัดเหล่านี้'))+
      '<div class="dq-wide">'+note('ทั้งสองกราฟใช้ฐานเดียวกัน เฉพาะนัดที่ราคาไม่ครบหรือยังยืนยันการตรวจในหนึ่งชั่วโมงไม่ได้ สถานะการตรวจแสดงตามหลักฐานที่บันทึกไว้')+'</div>'
   }else html+=card('ผลตรวจราคา A/B',note('ทุกนัดในขอบเขตมีราคาครบและตรวจภายใน 1 ชั่วโมง'),true)
  }else html+=card('ความสดใน 1 ชั่วโมง',note('ไม่มีคู่ที่รอแข่งหรือกำลังแข่ง จึงยังไม่คำนวณเปอร์เซ็นต์ความสด'),true)
  return html+'<details class="dq-wide dq-card" open><summary>หลักฐานแยกตามแหล่งข้อมูล</summary>'+
   note('ดูตัวอย่างจากต้นทางได้ที่ชื่อแหล่งข้อมูล คอลัมน์สุดท้ายนับเฉพาะนัดรอแข่งหรือกำลังแข่ง')+providers(data,false)+
   '<h4>แหล่งข้อมูลราคา</h4>'+providers(quoted,true)+'</details>'+
   '<details class="dq-wide dq-card"><summary>ความครบถ้วนแยกตามคอลัมน์</summary>'+
   note('นับตามตัวกรอง ผู้ให้ราคาและเวลาราคานับเฉพาะนัดที่มีราคาอย่างน้อยหนึ่งฝ่าย เวลาเริ่มรายคู่แยกจากเวลาเริ่มรอบหรือรายการ')+columns+'</details>'
 }
 host.innerHTML='<div class="dq-wrap">'+lead+(total?'<div class="dq-grid">'+(mode==='graphs'?graphs():quality())+'</div>':note('ไม่มีการแข่งขันที่ตรงกับตัวกรองในวันนี้'))+'</div>'
 for(const b of host.querySelectorAll('[data-dq-group]'))b.onclick=()=>focus(groups[Number(b.dataset.dqGroup)].id)
}
window.rbDailyQuality={mount}
})()
