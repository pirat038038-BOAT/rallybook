// Scheduled starts in Bangkok. A span connects the first and last start, not the end of play.
;(()=>{
'use strict'
const pad=n=>String(n).padStart(2,'0')
const clock=m=>pad(Math.floor(m/60))+':'+pad(m%60)
const quantity=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—'
const palette=['#1665d8','#8553c0','#00806d','#c85409','#956300','#367392','#be416f','#465b9a']
const kinds=['ชายเดี่ยว','หญิงเดี่ยว','ชายคู่','หญิงคู่','คู่ผสม']
function category(g,api){
 const type=String(g.type||'').toUpperCase()
 const n=kinds.findIndex((s,i)=>type.includes(s)||type.split(/[^A-Z]+/).includes(['MS','WS','MD','WD','XD'][i]))
 return n<0?[api.sports[g.code]?.[1]||g.code,palette[(Object.keys(api.sports).indexOf(g.code)+2)%palette.length]]:[kinds[n],palette[n]]
}
function minute(start,day){
 if(typeof start!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d.*(Z|[+-]\d\d:?\d\d)$/i.test(start))return null
 const n=Math.floor((Date.parse(start)-Date.parse(day+'T00:00:00+07:00'))/60000)
 return n>=0&&n<1440?n:null
}
const blocked=r=>['cancelled','canceled','postponed','abandoned'].includes(r.status)
const basis=r=>r.timeBasis==='event'?'เริ่มรายการ':r.timeBasis==='round'?'เริ่มรอบ':'เริ่มคู่'
function chart(groups,day,api,from,to,step,incl){
 const ticks=Array.from({length:(to-from)/step},(_,i)=>from+i*step)
 const bins=ticks.map(()=>0),sports=new Map(),lanes=[],entries=[]
 let total=0,excluded=0,known=0,refs=0,filtered=0
 for(const g of groups){
  const points=new Map(),name=api.sports[g.code]?.[1]||g.code
  if(!sports.has(name))sports.set(name,ticks.map(()=>0))
  let count=0,valid=0,all=0,live=0
  for(const r of g.rows){
   if(blocked(r)){excluded++;continue}
   total++;all++
   const m=minute(r.start,day)
   if(m===null)continue
   if(basis(r)!=='เริ่มคู่'){
    refs++
    if(!incl){filtered++;continue}
   }
   valid++;known++
   if(m<from||m>=to)continue
   const i=Math.floor((m-from)/step)
   bins[i]++;sports.get(name)[i]++;count++
   if(!points.has(m))points.set(m,[])
   points.get(m).push(r)
   if(api.state(r)==='live')live++
   entries.push({r,g,m,i,name})
  }
  const times=[...points.keys()].sort((a,b)=>a-b)
  const [type,color]=category(g,api)
  if(times.length)lanes.push({g,type,color,count,all,live,valid,points,times,first:times[0],last:times.at(-1)})
 }
 lanes.sort((a,b)=>a.first-b.first||b.count-a.count)
 let n=0
 const sums=bins.map(v=>n+=v),max=Math.max(...bins),peak=bins.indexOf(max)
 const heatMax=Math.max(1,...[...sports.values()].flat())
 return {ticks,bins,lanes,sports,entries,total,known,excluded,refs,filtered,sums,max,peak,heatMax,step,from,to}
}
const shade=(v,max)=>v?'hsl(216 76% '+(98-51*v/max)+'%)':'#f3f7f6'
const ink=(v,max)=>v/max>.71?'white':'#173d54'
const between=(t,step)=>clock(t)+'–'+clock(t+step)
function mount(host,{api,day,groups,focus}){
 const {escape:e,num}=api
 const el=document.createElement('section')
 el.className='dtime-wrap'
 host.replaceChildren(el)
 const hours=n=>Array.from({length:24},(_,i)=>'<option value="'+(i+n)*60+'">'+clock((i+n)*60)+'</option>').join('')
 el.innerHTML=`<div class="dtime-top"><div><strong>ไทม์ไลน์การแข่งขัน</strong> · ${e(api.date(day))}<small>เวลาไทย UTC+7</small></div>
 <button type="button" data-op="wide">ขยายเต็มหน้าจอ</button></div>
 <div class="dtime-tools">
 <label>เริ่ม <select name="dt-start">${hours(0)}</select></label>
 <label>ถึง <select name="dt-end">${hours(1)}</select></label>
 <label>ช่วงละ <select name="dt-step"><option value="60">60 นาที</option><option value="30">30 นาที</option><option value="15">15 นาที</option></select></label>
 <button type="button" data-op="reset">เต็มวัน</button>
 <label class="dtime-ref"><input type="checkbox" checked>รวมเวลาเริ่มรอบ / รายการ</label></div>
 <div class="dtime-tools dtime-files"><button type="button" data-op="xlsx">Timeline Excel</button><button type="button" data-op="summary">กราฟสรุป PNG</button><button type="button" data-op="gantt">Gantt PNG</button><small role="status"></small></div>
 <div class="dtime-content"></div>`
 const [start,end,step]=el.querySelectorAll('select'),ref=el.querySelector('input')
 const area=el.querySelector('.dtime-content'),msg=el.querySelector('[role=status]')
 end.value='1440'
 let d
 function draw(){
  d=chart(groups,day,api,+start.value,+end.value,+step.value,ref.checked)
  const {ticks,bins,lanes,sports,entries,total,known,excluded,refs,filtered,sums,max,peak,heatMax}=d
  const count=entries.length,N=ticks.length
  el.querySelector('.dtime-ref').hidden=!refs
  msg.textContent=''
  for(const b of el.querySelectorAll('[data-op=xlsx],[data-op=summary],[data-op=gantt]'))b.disabled=!count
  const peakText=max?between(ticks[peak],d.step):'—'
  area.innerHTML=`<div class="dtime-stat" aria-live="polite">
  <div>เริ่มในช่วงที่เลือก<b>${num(count)} คู่</b>${num(lanes.length)} รายการ</div>
  <div>หนาแน่นที่สุด<b>${peakText}</b>${max?num(max)+' คู่ / '+d.step+' นาที':'ไม่มีเวลาเริ่ม'}</div>
  <div>${filtered?'ทราบเวลาเริ่มคู่':'ทราบเวลาเต็มวัน'}<b>${num(known)} / ${num(total)} คู่</b>${quantity(known,total)} · ขาด ${num(total-known)}</div>
  </div>
  <div class="dtime-note">นับจำนวนคู่ตามเวลาเริ่ม · นอกช่วง ${num(known-count)} · ไม่ระบุเวลา ${num(total-known-filtered)} · เลื่อนหรือยกเลิก ${num(excluded)}${refs?' · '+(filtered?'แยกออก':'รวม')+'เวลาเริ่มรอบหรือรายการ '+num(refs)+' คู่ ซึ่งอาจต่างจากเวลาเริ่มของคู่':''}</div>`
  if(!count){area.insertAdjacentHTML('beforeend','<p>ไม่มีคู่ที่ระบุเวลาเริ่มในช่วงนี้</p>');return}
  const header=ticks.map(t=>'<span>'+clock(t)+'</span>').join('')
  const points=['0,96',...sums.map((v,i)=>((i+1)*1000/N)+','+(96-90*v/count))].join(' ')
  const legend=new Map(lanes.map(l=>[l.type,l.color]))
  area.insertAdjacentHTML('beforeend',`
   <h3>จำนวนคู่ตามเวลาเริ่ม <small>สีส้มคือช่วงสูงสุด</small></h3>
   <div class="dtime-over" tabindex="0" aria-label="จำนวนเริ่มแข่งและยอดสะสม"><div style="min-width:${42*N}px">
   <div class="dtime-bars">${bins.map((v,i)=>`<div title="${between(ticks[i],d.step)} · ${v} คู่"><b>${num(v)}</b><i style="height:${100*v/max}px;background:${v===max?'#c65a0c':'#267b6d'}"></i><span>${clock(ticks[i])}</span></div>`).join('')}</div>
   <div class="dtime-axis"><strong>สะสม · ${num(count)} คู่</strong><span>ถึง ${clock(d.to)} น.</span></div>
   <svg class="dtime-cumulative" viewBox="0 0 1000 100" preserveAspectRatio="none" role="img" aria-label="ยอดสะสมตามช่วงเวลา">
    <polygon points="${points} 1000,100 0,100" fill="#edf4ff" stroke="none"/><polyline points="${points}" fill="none" stroke="#2468cb" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>
   <div class="dtime-axis"><span>${clock(d.from)}</span><span>${clock(d.to)}</span></div>
   </div></div>
   <details><summary>ตารางเวลาเริ่มและจำนวนสะสม</summary><div class="dtime-over"><table><thead><tr><th>เวลาไทย</th><th>เริ่ม</th><th>สะสม</th></tr></thead><tbody>
    ${bins.map((v,i)=>`<tr><td>${between(ticks[i],d.step)}</td><td>${num(v)}</td><td>${num(sums[i])}</td></tr>`).join('')}</tbody></table></div></details>
   <h3>ความหนาแน่นแยกตามกีฬา <small>สีเข้มแสดงจำนวนคู่มาก</small></h3>
   <div class="dtime-over" tabindex="0" aria-label="ความหนาแน่นตามกีฬา"><table class="dtime-heat"><thead><tr><th>กีฬา / เวลาเริ่ม</th>${ticks.map(t=>'<th>'+clock(t)+'</th>').join('')}</tr></thead><tbody>
   ${[...sports].map(([sport,line])=>`<tr><th>${e(sport)}</th>${line.map((v,i)=>`<td title="${e(sport)} · ${between(ticks[i],d.step)}" style="color:${ink(v,heatMax)};background:${shade(v,heatMax)}">${num(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
   <h3>เวลาเริ่มแยกตามลีก <small>เลือกชื่อรายการเพื่อดูคู่แข่งขัน</small></h3>
   <div class="dtime-legend">${[...legend].map(([label,color])=>`<span><i style="background:${color}"></i>${e(label)}</span>`).join('')}<span class="dtime-now"></span></div>
   <div class="dtime-note">แถบแสดงเวลาเริ่มคู่แรกถึงคู่สุดท้ายในช่วงที่เลือก · จุดแสดงเวลาเริ่มที่บันทึกไว้</div>
   <div class="dtime-over dtime-gantt" tabindex="0" aria-label="กราฟ Gantt แยกตามลีก"><div style="min-width:calc(var(--dtime-left) + ${N*50}px);--dtime-step:${100/N}%">
   <div class="dtime-row dtime-head"><strong>ลีก / ทัวร์นาเมนต์</strong><div>${header}</div></div>
   ${lanes.map(({g,type,color,count,live,valid,all,times,first,last,points},i)=>{
    const x=t=>(t-d.from)*100/(d.to-d.from)
    const details=`${clock(first)}–${clock(last)} · ${num(count)} คู่`
    return `<div class="dtime-row"><div><button type="button" data-lane="${i}">${e(g.label)}</button>
    <small>${e([g.country,type].filter(Boolean).join(' · '))}</small><small>สด ${live} · ทราบเวลา ${valid}/${all}</small></div>
    <div class="dtime-track" style="--dtime-color:${color}">
    <span>${details}</span><i style="left:min(${x(first)}%,calc(100% - 10px));width:${x(last)-x(first)}%"></i>
    ${times.map(t=>`<b style="left:clamp(4px,${x(t)}%,calc(100% - 4px))" title="${clock(t)} · ${points.get(t).length} คู่ · ${e(points.get(t).slice(0,4).map(r=>r.a+' – '+r.b).join(' / '))}"></b>`).join('')}</div></div>`
   }).join('')}</div></div>`)
  updateClock()
 }
 function updateClock(){
  const m=minute(new Date().toISOString(),day)
  const visible=m!==null&&m>=d.from&&m<d.to
  el.style.setProperty('--dtime-now',visible?(m-d.from)*100/(d.to-d.from)+'%':'-10px')
  const label=area.querySelector('.dtime-now')
  if(label)label.textContent=visible?'┆ เวลาปัจจุบัน '+clock(m):''
 }
 const timer=setInterval(()=>el.isConnected?updateClock():clearInterval(timer),30000)
 el.onchange=ev=>{
  if(+end.value<=+start.value){
   if(ev.target===start)end.value=+start.value+60
   else start.value=+end.value-60
  }
  draw()
 }
 el.onclick=async ev=>{
  const target=ev.target.closest('button')
  if(!target)return
  const op=target.dataset.op
  if(op==='wide'){
   const full=el.classList.toggle('dtime-wide')
   target.textContent=full?'ย่อหน้าจอ':'ขยายเต็มหน้าจอ'
   target.setAttribute('aria-pressed',String(full))
   target.focus()
  }
  if(op==='reset'){start.value='0';end.value='1440';step.value='60';ref.checked=true;draw()}
  if(target.hasAttribute('data-lane')){focus(d.lanes[+target.dataset.lane].g.id);return}
  const file='Rallybook-'+day+'-'+clock(d.from).replace(':','')+'-'+clock(d.to).replace(':','')
  try{
   if(op==='xlsx'){
    const rows=[['วันที่','เวลาเริ่มไทย','ช่วงเวลา','กีฬา','ประเทศ','ลีก / ทัวร์นาเมนต์','ประเภทเวลา','A','B','สถานะ','สกอร์','คู่ในช่วง','สะสมถึงสิ้นช่วง','แหล่งข้อมูล']]
    for(const {r,g,m,i,name} of [...d.entries].sort((a,b)=>a.m-b.m)){
     rows.push([day,clock(m),between(d.ticks[i],d.step),name,g.country,g.label,basis(r),r.a,r.b,api.states?.[api.state(r)]||api.state(r),r.score,d.bins[i],d.sums[i],r.matchProvider||r.provider])
    }
    window.saveRows(file+'-Timeline',rows,'xlsx')
   }
   if(op==='summary'||op==='gantt'){
    target.disabled=true
    msg.textContent='กำลังสร้างภาพ…'
    await png(d,op,file,day)
    msg.textContent='สร้างไฟล์ PNG แล้ว'
   }
  }catch{msg.textContent='ส่งออกไม่สำเร็จ ลองลดจำนวนรายการหรือช่วงเวลา'}finally{target.disabled=false}
 }
 el.onkeydown=ev=>{if(ev.key==='Escape'&&el.classList.contains('dtime-wide'))el.querySelector('[data-op=wide]').click()}
 draw()
}
async function png(d,mode,file,day){
 await document.fonts?.ready
 const {ticks,bins,sums,sports,max,heatMax,lanes,from,to,entries,step}=d
 const gantt=mode==='gantt',count=entries.length
 const canvas=document.createElement('canvas')
 const left=gantt?315:185
 const width=Math.max(1080,ticks.length*46)
 const W=left+width+40,H=gantt?180+lanes.length*69:550+sports.size*36
 // Constrain memory on busy days, while retaining all rows in the image.
 const scale=Math.min(1.5,15700/H,Math.sqrt(24000000/(W*H)))
 canvas.width=Math.round(W*scale);canvas.height=Math.round(H*scale)
 const c=canvas.getContext('2d')
 c.scale(scale,scale)
 function block(x,y,w,h,color){c.fillStyle=color;c.fillRect(x,y,w,h)}
 function text(s,x,y,size=14,color='#153832',align='left',weight=500,limit=W){
  c.fillStyle=color;c.textAlign=align;c.font=weight+' '+size+'px Inter, Thai, sans-serif';c.fillText(String(s),x,y,limit)
 }
 block(0,0,W,H,'#fff')
 block(0,0,W,76,'#103339')
 text('Rallybook  /  '+(gantt?'เวลาเริ่มแยกตามลีก':'จำนวนคู่และยอดสะสม')+'   ·   '+day+'   ·   '+clock(from)+'–'+clock(to)+' น. เวลาไทย',24,46,22,'#fff','left',700)
 text(count+' คู่  ·  '+lanes.length+' รายการ',W-24,46,20,'#b9eeda','right',600)
 text('นับเวลาเริ่มตามตาราง   ·   ช่วงละ '+step+' นาที   ·   '+(d.refs&&!d.filtered?'รวมเวลาเริ่มรอบหรือรายการ   ·   ':'')+'ทราบเวลา '+d.known+'/'+d.total+' คู่',24,107,15)
 const dx=width/ticks.length,x=t=>left+(t-from)/(to-from)*width
 if(gantt){
  block(0,121,W,34,'#ecf5f1')
  text('ลีก / ทัวร์นาเมนต์',24,143,14,'#153832','left',700)
  ticks.forEach(t=>{
   text(clock(t),x(t)+3,143,12)
   block(x(t),155,1,H-175,'#d8e5df')
  })
  lanes.forEach(({g,first,last,count,color,type,times},i)=>{
   const y=i*69+155
   block(15,y,W-35,1,'#d8e5df')
   text(g.label,24,y+21,14,'#006e60','left',650,left-35)
   text([g.country,type].filter(Boolean).join(' · '),24,y+40,13,'#47665e','left',500,left-35)
   text(clock(first)+'–'+clock(last)+' · '+count+' คู่',24,y+58,12)
   block(x(first),y+20,Math.max(6,x(last)-x(first)),12,color)
   for(const t of times){c.fillStyle=color;c.beginPath();c.arc(x(t),y+43,4,0,Math.PI*2);c.fill()}
  })
  const now=minute(new Date().toISOString(),day)
  if(now!==null&&now>=from&&now<to){
   for(let y=155;y<H-20;y+=10)block(x(now),y,2,6,'#d92545')
   text('ปัจจุบัน '+clock(now),W-25,107,14,'#ba2442','right')
  }
 }else{
  text('เริ่มในแต่ละช่วง',24,211,16,'#006e60','left',650)
  text('สะสมถึงสิ้นช่วง',24,359,16,'#205cb7','left',650)
  text('กีฬา / เวลา',24,495,15,'#153832','left',650)
  block(left,290,width,1,'#c6d8d0');block(left,431,width,1,'#c6d8d0')
  bins.forEach((v,i)=>{
   const h=130*v/max,X=x(ticks[i])
   block(X+3,290-h,dx-6,h,v===max?'#c65a0c':'#267b6d')
   text(v,X+dx/2,283-h,13,'#153832','center',700)
   text(clock(ticks[i]),X+dx/2,311,12,'#48665d','center')
   text(sums[i],X+dx/2,453,12,'#205cb7','center')
   text(clock(ticks[i]),X+dx/2,495,12,'#48665d','center')
  })
  c.strokeStyle='#235ec5';c.lineWidth=2.5;c.beginPath();c.moveTo(left,430)
  sums.forEach((v,i)=>c.lineTo(left+(i+1)*dx,430-v/count*96));c.stroke()
  let y=509
  for(const [sport,values] of sports){
   text(sport,24,y+22,14,'#153832','left',600,left-35)
   values.forEach((v,i)=>{
    const X=x(ticks[i]);block(X,y,dx-1,35,shade(v,heatMax));text(v,X+dx/2,y+22,14,ink(v,heatMax),'center')
   })
   y+=36
  }
 }
 const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'))
 canvas.width=canvas.height=1
 if(!blob)throw new Error('Canvas export failed')
 const a=document.createElement('a')
 a.download=file+'-'+mode+'.png';a.href=URL.createObjectURL(blob)
 document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
window.rbDailyTime={mount}
})()
