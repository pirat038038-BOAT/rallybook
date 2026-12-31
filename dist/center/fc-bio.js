// Profile evidence is lazy and does not block the main player record.
;(()=>{
'use strict'
const files=new Map()
async function packet(key){
 if(files.has(key))return files.get(key)
 const pending=(async()=>{
  const response=await fetch('/api/data/center/data/athletes/football-bio-'+key+'.json.gz',{cache:'no-cache'})
  if(!response.ok)throw Error('Profile supplement unavailable')
  const bytes=new Uint8Array(await response.arrayBuffer())
  const info=bytes[0]===31&&bytes[1]===139?
   await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():
   JSON.parse(new TextDecoder().decode(bytes))
  if(info.schema!==1)throw Error('Unexpected profile supplement')
  return info
 })()
 if(files.size>=4)files.delete(files.keys().next().value)
 files.set(key,pending)
 try{return await pending}catch(e){files.delete(key);throw e}
}
const urls={
 values:'https://www.kaggle.com/datasets/davidcariboo/player-scores/versions/679',
 history:'https://www.kaggle.com/datasets/xfkzujqjvx97n/football-datasets/versions/2',
 teams:'https://www.kaggle.com/datasets/marwanmahmoud42/more-football-data/versions/7',
 ti:'https://www.kaggle.com/datasets/irrazional/transfermarkt-injuries/versions/1',
 license:'https://creativecommons.org/licenses/by/4.0/',
 pl:'https://www.premierleague.com/en/latest-player-injuries',
 mls:'https://www.mlssoccer.com/league-reports/player-availability-report/',
 fpl:'https://fantasy.premierleague.com/player-news',
}
const source=(url,title)=>'<a target="_blank" rel="noopener noreferrer" href="'+url+'">'+title+' ›</a>'
const status={i:'บาดเจ็บ',s:'ติดโทษแบน',d:'รอประเมินความพร้อม'}
const reasons={'unknown injury':'บาดเจ็บ ไม่ระบุตำแหน่ง','hamstring injury':'เจ็บกล้ามเนื้อต้นขาด้านหลัง','muscle injury':'บาดเจ็บกล้ามเนื้อ','knee injury':'เจ็บเข่า','ankle injury':'เจ็บข้อเท้า','muscular problems':'มีปัญหากล้ามเนื้อ','corona virus':'โควิด-19','ill':'ป่วย','knock':'ฟกช้ำจากการปะทะ','fitness':'ยังไม่ฟิต','thigh problems':'มีปัญหาต้นขา','calf injury':'เจ็บน่อง','knee problems':'มีปัญหาเข่า','shoulder injury':'เจ็บหัวไหล่','cruciate ligament tear':'เอ็นไขว้เข่าฉีก','rest':'พัก','back problems':'มีปัญหาหลัง'}
function chart(host,rows,{esc,n,day}){
 const result=host.querySelector('[data-bio-value]')
 const field=host.querySelector('[data-bio-span]')
 function draw(){
  // Elapsed calendar time controls point spacing. The chart never fills gaps
  // with interpolated records. The exact numbers are available in the table.
  const latest=rows.at(-1),end=Date.parse(latest[0])
  const cutoff=new Date(end)
  if(field.value)cutoff.setUTCFullYear(cutoff.getUTCFullYear()-Number(field.value))
  const points=field.value?rows.filter(v=>Date.parse(v[0])>=+cutoff):rows
  const start=Date.parse(points[0][0])
  const high=Math.max(...points.map(v=>v[1]))
  const w=Math.max(620,Math.min(1800,points.length*18))
  const label=v=>esc(day(v[0])+' · €'+n(v[1]))
  const xy=points.map(v=>[points.length===1?w/2:76+(Date.parse(v[0])-start)/(end-start)*(w-105),179-152*v[1]/high])
  const pins=xy.map(([x,y],i)=>`<circle tabindex="0" role="img" data-point="${i}" aria-label="${label(points[i])}" cx="${x}" cy="${y}" r="4"><title>${label(points[i])}</title></circle>`).join('')
  const unit=high>=1e6?1e6:1000
  const grid=[0,1,2,3,4].map(i=>{
   const amount=+(high*i/(4*unit)).toFixed(3)
   return `<path d="M76 ${179-38*i}H${w-29}"/><text x="67" y="${183-38*i}" text-anchor="end">${n(amount)}</text>`
  }).join('')
  const years=[]
  for(let year=Number(points[0][0].slice(0,4));year<=Number(latest[0].slice(0,4));year++){
   const x=76+(Math.max(start,Date.UTC(year,0,1))-start)/Math.max(1,end-start)*(w-105)
   if(!years.length||x-years.at(-1).x>55)years.push({year,x})
  }
  const delta=latest[1]-points[0][1]
  result.innerHTML=`<div class="fbv-row"><span>${unit===1e6?'ล้านยูโร':'พันยูโร'} · ${n(points.length)} จุดประเมิน</span>
   <b>${points.length>1?'เปลี่ยนแปลง '+(delta>0?'+':delta<0?'−':'')+'€'+n(Math.abs(delta)):'มีจุดประเมินเดียว'}</b></div>
   <div class="fbv-scroll" tabindex="0" aria-label="กราฟมูลค่าตลาด เลื่อนดูตามเวลา">
    <svg role="group" aria-label="มูลค่าตลาดตามวันประเมิน" viewBox="0 0 ${w} 210" style="min-width:${w}px">
     <g>${grid}</g>
     ${years.map(v=>`<text x="${v.x}" y="202" text-anchor="middle">${v.year}</text>`).join('')}
     <polyline points="${xy.map(pair=>pair.join(',')).join(' ')}"/>${pins}
    </svg>
   </div><output aria-live="polite">${label(latest)}</output>`
  const plot=result.querySelector('svg')
  function focus(e){
   const v=points[Number(e.target.dataset.point)]
   if(v)result.querySelector('output').textContent=day(v[0])+' · €'+n(v[1])
  }
  for(const type of ['pointerover','focusin','click'])plot.addEventListener(type,focus)
  const scroll=result.querySelector('.fbv-scroll')
  scroll.scrollLeft=scroll.scrollWidth
 }
 field.onchange=draw
 draw()
}
function render(host,ctx,record,data){
 const {esc,day,n}=ctx
 const values=record.values||[],last=values.at(-1),highest=values.length?Math.max(...values.map(x=>x[1])):null
 const when=d=>esc(day(d))
 const out=(k,v,extra)=>`<div><span>${k}</span><b>${v}</b><small>${extra}</small></div>`
 function table(title,labels,rows,info,opened=false){
  if(!rows?.length)return ''
  return `<details ${opened?'open':''}><summary>${title} <small>· ${n(rows.length)} รายการ</small></summary>
    <p>${info}</p><div class="fbv-scroll" tabindex="0" aria-label="${title}"><table>
     <thead><tr>${labels.map(t=>'<th scope="col">'+t+'</th>').join('')}</tr></thead>
     <tbody>${rows.map(row=>'<tr>'+row.map(item=>'<td>'+item+'</td>').join('')+'</tr>').join('')}</tbody>
    </table></div></details>`
 }
 const contract=record.contract
 const reports=record.reports||[]
 const reportNow=reports[0]?.[3]===data.checked&&reports.length>0
 const listed={listed:'มีชื่อในรายงานบาดเจ็บ',OUT:'ไม่พร้อมลงเล่น',QUESTIONABLE:'รอประเมิน'}
 const legacy=record.absence?.some(x=>x[4]!=='ti'),extra=record.absence?.some(x=>x[4]==='ti')
 const archiveInfo=[legacy&&source(urls.history,'Football Datasets')+' · ถึง 15 ก.ย. 2025',
   extra&&source(urls.ti,'Transfermarkt Injuries โดย Irrazional')+' · 16 พ.ค. 2025 · '+source(urls.license,'CC BY 4.0')+' · คัดกรอง จับคู่ผู้เล่นและแปลคำอธิบายบางส่วน']
   .filter(Boolean).join('<br>')
 const note=record.tm?`<p>สัญญาและมูลค่าตลาดจาก ${source(urls.values,'Player Scores')} · คลังถึง 6 ก.ค. 2026 · มูลค่าประเมินแยกจากค่าตัวย้ายทีม สัญญาอาจมีการเปลี่ยนแปลงหลังวันที่เก็บข้อมูล</p>`:''
 const active=reportNow?`<div class="fbv-alert"><b>${esc(status[reports[0][1]])}</b> · ${esc(reports[0][0])} · ตามรายงานพรีเมียร์ลีกที่ตรวจเมื่อ ${when(data.checked)}</div>`:''
 const figures=(last?out('มูลค่าล่าสุดที่พบ','€'+n(last[1]),when(last[0]))+
  out('สูงสุดในประวัติ','€'+n(highest),when(values.find(v=>v[1]===highest)[0])):'')+
  (contract?out('วันสิ้นสุดสัญญาที่บันทึก',when(contract[1]),esc(contract[0])):'')
 const trend=last?`<div class="fbv-row"><h4>มูลค่าตลาดย้อนหลัง</h4><label>ช่วงก่อนประเมินล่าสุด
   <select data-bio-span><option value="">ทั้งหมด</option><option value="1">1 ปี</option><option value="3">3 ปี</option><option value="5">5 ปี</option></select>
   </label></div><div data-bio-value></div>`:''
 const blocks=[
  table('ประวัติการประเมินมูลค่า',['วันที่ประเมิน','มูลค่า','เปลี่ยนจากครั้งก่อน'],values.map(([d,v],i)=>{
   const diff=i?v-values[i-1][1]:0
   return [when(d),'€'+n(v),i?(diff>0?'+':diff<0?'−':'')+'€'+n(Math.abs(diff)):'—']
  }).reverse(),'ทุกจุดประเมินในคลัง เรียงจากใหม่ไปเก่า'),
  table('ความพร้อมและโทษแบน',['ประกาศเมื่อ','สโมสร','สถานะ','พบล่าสุด'],reports.map(([club,key,news,seen])=>
    [when(news),esc(club),esc(status[key]),when(seen)]),
    source(urls.fpl,'Fantasy Premier League')+' · เฉพาะสถานะที่บันทึกได้ วันที่พบล่าสุดเป็นวันตรวจข้อมูล ผู้เล่นอาจกลับมาลงสนามภายหลัง'),
  table('รายงานความพร้อมจากลีก',['แหล่งข่าว','สโมสร','สถานะในรายงาน','รายละเอียดที่ระบุ','แก้ไขล่าสุด / รอบ','ตรวจพบล่าสุด'],
   record.bulletins?.map(([key,club,kind,reason,ref,checked])=>[
    key==='mls'?source(urls.mls,'MLS'):source(urls.pl,'Premier League'),esc(club),esc(listed[kind]||kind),
    reason==='-'?'—':esc(reasons[reason.toLowerCase()]||reason),key==='pl'?when(ref):esc(ref),when(checked)]),
   'บันทึกของลีกตามรอบที่ตรวจพบ รายงานอาจตรงกับ FPL วันแก้ไขข่าวและวันตรวจข้อมูลไม่ใช่วันเริ่มบาดเจ็บหรือวันกลับมาลงสนาม'),
  table('ประวัติบาดเจ็บและพักการแข่งขัน',['ตั้งแต่','ถึง','สาเหตุที่รายงาน','พลาดลงสนาม','แหล่งข้อมูล'],record.absence?.map(([a,b,why,games,key])=>
    [when(a),when(b),esc(reasons[why.toLowerCase()]||why),n(games),key==='ti'?'Transfermarkt Injuries':'Football Datasets']),
    archiveInfo+'<br>รวมช่วงพักตามรายงานย้อนหลัง ช่วงเวลาอาจซ้อนกัน หลีกเลี่ยงการบวกจำนวนนัดข้ามแหล่ง'),
  table('ทีมชาติในคลังย้อนหลัง',['ทีม','ลงสนาม','ประตู'],record.national?.map(([t,m,g])=>[esc(t),n(m),n(g)]),
    source(urls.history,'Football Datasets')+' · ยอดที่บันทึกเมื่อ 15 ก.ย. 2025 แยกจากยอดทีมชาติในประวัติส่วนตัว ห้ามรวมสองยอด'),
  table('แชมป์ของทีมที่ลงเล่น',['ฤดูกาล','สโมสร','รายการ','ลงเล่นที่พบ'],record.champions?.map(([year,club,title,count])=>
    [year+'/'+String(year+1).slice(2),esc(club),esc(title),n(count)]),
    source(urls.teams,'More Football Data')+' · ยืนยันว่าลงเล่นในรายการและฤดูกาลที่สโมสรได้แชมป์ จำนวนที่พบอาจไม่ครบ และยังไม่ยืนยันการรับเหรียญส่วนตัว'),
  table('รางวัลและเกียรติประวัติ',['ปี','รางวัล','ที่มา'],record.awards?.map(([y,title,q,pid])=>
    [esc(y||'—'),esc(title),/^Q[1-9]\d*$/.test(pid)?source('https://www.wikidata.org/wiki/'+pid+'#P166','Wikidata'):'—']),
    'รายการที่ Wikidata บันทึกไว้ ณ '+when(data.awardsAsOf)+' · ปีที่ไม่มีหลักฐานแสดงเป็น —')
 ].join('')
 host.innerHTML=`<section class="fc-card fbv"><h3>ข้อมูลเพิ่มเติมของนักเตะ</h3>${active}
  ${figures?'<div class="fbv-metrics">'+figures+'</div>':''}${note}${trend}${blocks}
  <p>แสดงเฉพาะข้อมูลที่จับคู่ตัวตนได้ รายการที่ขาดยังสรุปเป็นศูนย์ไม่ได้</p></section>`
 if(last)chart(host,values,ctx)
}
async function mount(host,ctx){
 const uid=String(ctx.id)
 if(!/^[1-9]\d{0,11}$/.test(uid))return
 try{
  const data=await packet(Number(uid)%16)
  if(!host.isConnected)return
  const record=data.players[uid],person=ctx.ix.people[uid]
  if(!record||record.dob!==person?.dob)return
  if(record.tm&&record.tm!==ctx.profile?.tmId)return
  render(host,ctx,record,data)
 }catch{
  if(host.isConnected)host.textContent='ยังเปิดข้อมูลมูลค่าและเกียรติประวัติไม่ได้'
 }
}
window.rbBio={mount}
})()
