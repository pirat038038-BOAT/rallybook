// Football player analysis. Operates on the same ID-bound player logs as match history.
;(()=>{
'use strict'
const limits=['5','10','15','20','25','all']
const venues={home:'เหย้า',away:'เยือน',neutral:'สนามกลาง'}
const labels={W:'ชนะ',D:'เสมอ',L:'แพ้'}
const metrics={
 cumulative:{label:'ประตูและแอสซิสต์สะสม',lines:['ประตู','แอสซิสต์'],keys:['goalTotal','assistTotal']},
 shots:{label:'การยิง',lines:['ยิงทั้งหมด','เข้ากรอบ'],keys:['shots','onTarget'],bars:true},
 minutes:{label:'เวลาลงเล่น',lines:['นาที'],keys:['minutes'],bars:true},
 scoring:{label:'อัตราทำประตู',lines:['ประตูเฉลี่ยต่อนัดสะสม'],keys:['average']},
 contribution:{label:'มีส่วนร่วมทำประตู',lines:['ประตู + แอสซิสต์'],keys:['ga'],bars:true},
 rating:{label:'คะแนนรายนัด',lines:['Rallybook คำนวณ','จากแหล่งข้อมูล'],keys:['calculated','rating'],max:10},
 expected:{label:'โอกาสทำประตูและแอสซิสต์',lines:['xG','xA'],keys:['xg','xa']},
 prior:{label:'อันดับอ้างอิง',lines:['จบรอบก่อน','คำนวณย้อนหลัง'],keys:['afterRound','computed'],invert:true},
 rank:{label:'อันดับทีม',lines:['อันดับ ณ นัดนั้น'],keys:['rank'],invert:true}
}
const norm=text=>String(text||'').normalize('NFKD').toLowerCase().replace(/[\u0300-\u036f]/g,'').replace(/[^\p{L}\p{N}]/gu,'')
const number=x=>Number.isFinite(x)&&x>=0?x:null
const show=x=>x==null?'—':x.toLocaleString('en-US',{maximumFractionDigits:2})
const pct=(a,b)=>b?(100*a/b).toFixed(1)+'%':'—'
const fixed=x=>x==null?'—':x.toFixed(2)
const played=({s})=>['starter','sub','played'].includes(s.role)
const venue=({g,i})=>g.neutral?'neutral':i?'away':'home'
const outcome=({g,i})=>g.score[i]===g.score[1-i]?'D':g.score[i]>g.score[1-i]?'W':'L'
const shortDate=day=>day.slice(8,10)+'/'+day.slice(5,7)
const matchLabel=({g,i})=>(i?g.b:g.a)+' '+g.score[i]+' – '+g.score[1-i]+' '+(i?g.a:g.b)
const isRank=x=>Number.isInteger(x)&&x>0
const ratio=(num,d)=>d?num/d:null
const any=(choices,x,fallback='')=>choices.includes(x)?x:fallback

// Filter before slicing, and pair opponents before applying the last-N limit.
function select(players,state){
 const relevant=players.map(({items},j)=>items.filter(row=>
  played(row)&&(!state.year||row.year===state.year)&&(!state.from||row.g.day>=state.from)&&
  (!state.to||row.g.day<=state.to)&&(!state.league||row.competition===state.league)&&
  (j||!state.team||row.tid===state.team)))
 if(state.scope==='h2h'&&players.length===2){
  const second=new Map(relevant[1].map(x=>[x.g.id,x]))
  // Venue and role refer to the first player in a duel. The other player must
  // be on the opposite side in the same fixture, not merely the same day.
  const first=recent(relevant[0].filter(x=>second.get(x.g.id)?.i===1-x.i),state)
  return [first,first.map(x=>second.get(x.g.id))]
 }
 return relevant.map(rows=>recent(rows,state))
}
function recent(rows,state){
 const data=rows.filter(x=>(!state.venue||venue(x)===state.venue)&&(!state.use||x.s.role===state.use))
 data.sort((a,b)=>a.g.day.localeCompare(b.g.day)||(a.g.start||'').localeCompare(b.g.start||'')||String(a.g.id).localeCompare(String(b.g.id)))
 return state.last==='all'?data:data.slice(-Number(state.last))
}

function summarize(rows){
 let goals=0,assists=0,goalsKnown=0,assistsKnown=0,minutes=0,minutesKnown=0
 const per90={goals:[0,0],assists:[0,0],ga:[0,0],shots:[0,0]}
 let shots=0,scored=0,shootingKnown=0,points=0,assessed=0
 const results={W:0,D:0,L:0}
 const timeline=rows.map(row=>{
  const {g,s,i}=row
  const line={row,result:outcome(row)}
  results[line.result]++
  line.results={...results}
  for(const field of ['goals','assists','minutes','shots','onTarget','rating','xg','xa'])line[field]=number(s[field])
  if(line.minutes==null)line.minutes=number(s.asaMinutes)
  if(isRank(g.priorRank?.[i]))line[g.priorBasis==='round'?'afterRound':'computed']=g.priorRank[i]
  if(line.goals!=null){
   goals+=line.goals
   goalsKnown++
   line.goalTotal=goals
   line.average=goals/goalsKnown
  }
  if(line.assists!=null){
   assists+=line.assists
   assistsKnown++
   line.assistTotal=assists
  }
  if(line.goals!=null&&line.assists!=null)line.ga=line.goals+line.assists
  if(line.shots!=null&&line.goals!=null){
   shots+=line.shots
   scored+=line.goals
   shootingKnown++
  }
  if(line.minutes!=null){
   minutes+=line.minutes
   minutesKnown++
   for(const [name,pair] of Object.entries(per90)){
    if(line.minutes>0&&line[name]!=null){
     pair[0]+=90*line[name]
     pair[1]+=line.minutes
    }
   }
  }
  line.rank=isRank(g.rank?.[i])?g.rank[i]:null
  line.calculated=number(window.rbMatch?.score?.(s))
  if(line.calculated!=null){points+=line.calculated;assessed++}
  return line
 })
 return {timeline,results,goals:goalsKnown?goals:null,assists:assistsKnown?assists:null,
  minutes:minutesKnown?minutes:null,goalsKnown,assistsKnown,minutesKnown,per90,
  shots,scored,shootingKnown,assessed,points:ratio(points,assessed)}
}
function breakdown(items,ctx){
 const {n}=ctx
 const groups=[['เหย้า',r=>venue(r)==='home'],['เยือน',r=>venue(r)==='away'],
  ['สนามกลาง',r=>venue(r)==='neutral'],['ตัวจริง',r=>r.s.role==='starter'],
  ['สำรองลงเล่น',r=>r.s.role==='sub'],['ไม่ระบุบทบาท',r=>r.s.role==='played']]
 const lines=groups.map(([name,accept])=>{
  const subset=items.filter(x=>accept(x.row))
  if(!subset.length)return ''
  const total=k=>subset.some(x=>x[k]!=null)?n(subset.reduce((a,x)=>a+(x[k]??0),0)):'—'
  const w=subset.filter(x=>x.result==='W').length
  return `<tr><th scope="row">${name}</th><td>${n(subset.length)}</td><td>${total('goals')}</td><td>${total('assists')}</td><td>${pct(w,subset.length)}</td></tr>`
 })
 return `<div class="ap-scroll" tabindex="0"><table><caption>ผลงานตามสนามและบทบาท</caption><thead><tr><th>เงื่อนไข</th><th>ลงเล่น</th><th>ประตู</th><th>แอสซิสต์</th><th>ทีมชนะ</th></tr></thead><tbody>${lines.join('')}</tbody></table></div>`
}
function chart(data,metric,high,ctx){
 const {day,esc,role}=ctx
 const count=data.length
 const {keys,lines,bars,invert}=metric
 const y=value=>invert?6+(value-1)*88/Math.max(high-1,1):94-value*88/high
 const xs=i=>100*(i+.5)/count
 const paths=bars?'':keys.map((key,k)=>{
  const commands=data.map((d,j)=>{
   if(d[key]==null)return ''
   const prev=data[j-1]
   const joint=prev?.[key]!=null&&(!invert||(prev.row.competition===d.row.competition&&prev.row.tid===d.row.tid&&prev.row.year===d.row.year))
   return (joint?'L':'M')+xs(j)+' '+y(d[key])
  }).join(' ')
  return `<path vector-effect="non-scaling-stroke" d="${commands}" class="fl-c${k}"/>`
 }).join('')
 const buttons=data.map((d,j)=>{
  const {g,s}=d.row
  const x=keys.map((k,i)=>{
   const v=d[k]
   if(v==null)return ''
   return bars?`<i class="fl-bar fl-c${i}" style="height:${94-y(v)}%"></i>`:
    `<i class="fl-dot fl-c${i}" style="top:${y(v)}%"></i>`
  }).join('')
  const text=keys.map((key,k)=>lines[k]+' '+show(d[key])).join(' · ')
  const title=day(g.day)+' · '+matchLabel(d.row)+' · '+role[s.role]+' · '+text
  return `<button type="button" data-fl-point="${j}" aria-label="${esc(title)}" aria-pressed="${j===count-1}"><span class="fl-values">${keys.map((key,k)=>'<b class="fl-c'+k+'">'+show(d[key])+'</b>').join(' ')}</span><span class="fl-track">${x}</span><span class="fl-axis">นัด ${j+1}<br><strong>${shortDate(g.day)}</strong></span><span class="fl-chip fl-${d.result}">${d.result}</span></button>`
 }).join('')
 const legend=lines.map((line,k)=>`<span class="fl-c${k}"><i></i>${line} · ${data.filter(d=>d[keys[k]]!=null).length}/${count} นัด</span>`).join('')
 return `<div class="fl-legend">${legend}</div>
 <div class="fl-stage">
 <div class="fl-scale" aria-hidden="true"><span>${invert?1:show(high)}</span><span>${invert?show(high):0}</span></div>
 <div class="fl-pan" tabindex="0" aria-label="กราฟรายนัด เลื่อนซ้ายขวาเพื่อดูนัดอื่น">
 <div class="fl-plot" style="min-width:${count*(keys.length===1?46:keys.includes('xg')||keys.includes('calculated')?84:56)}px">
 <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${paths}</svg>
 ${buttons}</div></div></div>`
}
function snapshot(data,index,pid,ctx){
 const {day,esc,link,role}=ctx
 const d=data[index],{row:{g,s,i,year}}=d
 const times=[s.enter!=null?'เข้า '+esc(s.enter)+'′':'',s.exit!=null?'ออก '+esc(s.exit)+'′':''].filter(Boolean)
 const result=Object.entries(d.results).map(([k,v])=>`<span class="fl-chip fl-${k}">${labels[k]} ${v} · ${pct(v,index+1)}</span>`).join('')
 return `<div class="fl-date">${day(g.day)}${g.sourceDay?' ตามแหล่งข้อมูล':''} · ${esc(g.league)} · ${esc(year)}</div>
 <div class="fl-title">${link({fcMatch:g.id,fcFocus:pid,fcYear:year},esc(matchLabel(d.row))+' ›')}<span>${venues[venue(d.row)]} · ${esc(role[s.role])}</span></div>
 <div>${d.minutes!=null?show(d.minutes)+' นาที'+(s.minutes==null?' (ASA รวมทดเวลา)':''):'ไม่ระบุนาที'}${times.length?' ('+times.join(', ')+')':''} · ประตู ${show(d.goals)} · แอสซิสต์ ${show(d.assists)} · ยิง ${show(d.shots)} · เข้ากรอบ ${show(d.onTarget)}${d.rank?' · อันดับทีม #'+d.rank:''}${d.afterRound||d.computed?' · '+(d.afterRound?'อันดับจบรอบก่อน':'อันดับคำนวณ')+' #'+(d.afterRound||d.computed)+' ณ '+day(g.priorDate):''}${d.xg!=null||d.xa!=null?' · xG '+show(d.xg)+' · xA '+show(d.xa)+' (ASA)':''}</div>
 <div class="fl-result">สะสมถึงนัดนี้ ${result}</div>`
}
function panel(player,data,metric,high,ctx){
 const {ix,link,esc,n,day}=ctx
 const {timeline,goals,assists,goalsKnown,assistsKnown,minutes,minutesKnown,results,per90,assessed,points}=data
 const size=timeline.length
 const name=link({athlete:player.id,fcTab:'matches'},esc(ix.people[player.id].name)+' ›')
 if(!size)return `<section class="fc-card fl-panel"><h3>${name}</h3><p class="fc-note">ยังไม่พบนัดที่ยืนยันการลงเล่นตามเงื่อนไข</p></section>`
 const fact=(label,value,info)=>`<div><dt>${label}</dt><dd>${value}</dd><small>${info}</small></div>`
 const evidence=c=>n(c)+'/'+n(size)+' นัด'
 const per=(label,key)=>fact(label,fixed(ratio(...per90[key])),n(per90[key][1])+' นาทีที่ใช้')
 const chips=Object.entries(results).map(([k,v])=>`<span class="fl-chip fl-${k}">${labels[k]} ${n(v)} (${pct(v,size)})</span>`).join('')
 return `<section class="fc-card fl-panel"><div class="fl-title"><h3>${name}</h3><span>${n(size)} นัด · ${day(timeline[0].row.g.day)} – ${day(timeline[size-1].row.g.day)}</span></div>
 <dl class="fl-counts">${fact('ประตู',show(goals),evidence(goalsKnown))}${fact('แอสซิสต์',show(assists),evidence(assistsKnown))}${fact('ลงเล่น (นาที)',show(minutes),evidence(minutesKnown))}${fact('ประตู / นัด',fixed(ratio(goals,goalsKnown)),evidence(goalsKnown))}</dl>
 <div class="fl-result">ผลทีม ${chips}</div>
 ${chart(timeline,metric,high,ctx)}
 <div class="fl-note" data-fl-detail>${snapshot(timeline,size-1,player.id,ctx)}</div>
 <h4>ผลงานต่อ 90 นาที</h4>
 <dl class="fl-counts fl-per">${per('ประตู','goals')}${per('แอสซิสต์','assists')}${per('รวมทั้งสอง','ga')}${per('ยิง','shots')}</dl>
 <p class="fc-note">ประตูต่อการยิง ${pct(data.scored,data.shots)} · ${evidence(data.shootingKnown)} ที่มีข้อมูลทั้งคู่<br>คะแนน Rallybook เฉลี่ย ${fixed(points)} · ${evidence(assessed)}</p>
 ${breakdown(timeline,ctx)}</section>`
}
function exportRows(players,stats,ctx){
 const {ix,role}=ctx
 const csv=[['รหัสนักเตะ','นักเตะ','รหัสแมตช์','วันที่','ฤดูกาล','รายการ','ทีม','คู่แข่ง','สนาม','บทบาท','ผลทีม','ประตูทีม','เสียประตูทีม','นาที','ประตู','แอสซิสต์','ยิง','เข้ากรอบ','ประตูสะสมที่พบ','แอสซิสต์สะสมที่พบ','อันดับทีม','คะแนน Rallybook','คะแนนจากแหล่งข้อมูล','อันดับหลังจบรอบ','อันดับคำนวณ','วันที่อ้างอิง','xG (ASA)','xA (ASA)','นาทีรวมทดเวลา (ASA)']]
 stats.forEach(({timeline},i)=>{
  const pid=players[i].id
  for(const d of timeline){
   const {g,s,i:side,year}=d.row
   csv.push([pid,ix.people[pid].name,g.id,g.day,year,g.league,side?g.b:g.a,side?g.a:g.b,venues[venue(d.row)],role[s.role],d.result,g.score[side],g.score[1-side],d.minutes,d.goals,d.assists,d.shots,d.onTarget,d.goalTotal,d.assistTotal,d.rank,d.calculated,d.rating,d.afterRound,d.computed,g.priorDate,d.xg,d.xa,s.asaMinutes])
  }
 })
 return csv
}

const params={year:'fcYear',last:'fcLast',team:'fcTeam',venue:'fcVenue',league:'fcLeague',from:'fcFrom',to:'fcTo',use:'fcUse',metric:'fcMetric',scope:'fcScope',compare:'fcCompare'}
const defaults={year:'',last:'10',team:'',venue:'',league:'',from:'',to:'',use:'',metric:'cumulative',scope:'',compare:''}
function mount(host,ctx){
 const {ix,id,p,items,loadPlayer,esc,clubName}=ctx
 const first={id,items}
 let players=[first],stats=[],state={...defaults},searchIndex,sequence=0
 const validPlayer=pid=>pid&&pid!==id&&Object.hasOwn(ix.people,pid)
 for(const [field,key] of Object.entries(params))state[field]=p.get(key)||state[field]
 state.metric=any(Object.keys(metrics),state.metric,'cumulative')
 state.last=any(limits,state.last,'10')
 state.scope=any(['h2h'],state.scope)
 state.venue=any(Object.keys(venues),state.venue)
 state.use=any(['starter','sub','played'],state.use)
 if(state.year==='all')state.year=''
 for(const key of ['from','to'])if(!/^\d{4}-\d{2}-\d{2}$/.test(state[key]))state[key]=''
 if(!validPlayer(state.compare)){state.compare='';state.scope=''}
 function sync(){
  if(!host.isConnected||typeof history==='undefined')return
  const url=new URL(location.href)
  for(const [field,key] of Object.entries(params)){
   const v=state[field]
   if(v&&v!==defaults[field])url.searchParams.set(key,v)
   else url.searchParams.delete(key)
  }
  history.replaceState(history.state,'',url)
 }
 const query=s=>host.querySelector(s)
 const options=(key,choices,empty='')=>{
  const list=empty?[['',empty],...choices]:choices
  return list.map(([v,title])=>`<option value="${esc(v)}"${state[key]===v?' selected':''}>${esc(title)}</option>`).join('')
 }
 const dropdown=(title,key,choices,empty)=>`<label>${title}<select data-fl="${key}">${options(key,choices,empty)}</select></label>`
 const dateInput=(title,key)=>`<label>${title}<input type="date" data-fl="${key}" value="${esc(state[key])}"></label>`
 host.innerHTML=`<div class="fl-lab">
 <section class="fc-card fl-controls">
 <div class="fl-title"><h3>วิเคราะห์รายนัด</h3><button type="button" data-fl-clear>ล้างตัวกรอง</button></div>
 <div class="fl-filters">
 ${dropdown('ฤดูกาล','year',[],'ทุกฤดูกาล')}
 ${dropdown('ช่วงผลงาน','last',limits.map(k=>[k,k==='all'?'ทุกนัด':k+' นัดล่าสุด']))}
 ${dropdown('สนาม','venue',Object.entries(venues),'ทุกสนาม')}
 ${dropdown('บทบาท','use',[['starter','ตัวจริง'],['sub','สำรองลงเล่น'],['played','ไม่ระบุบทบาท']],'ทุกบทบาท')}
 ${dateInput('ตั้งแต่','from')}${dateInput('ถึงวันที่','to')}
 ${dropdown('รายการ','league',[],'ทุกรายการ')}
 ${dropdown('ทีมของคนแรก','team',[],'ทุกทีม')}
 </div>
 <div class="fl-search"><div><label>เปรียบเทียบกับนักเตะคนอื่น<input type="search" data-fl-search placeholder="ค้นหาชื่อหรือรหัสนักเตะ" autocomplete="off"></label>
 <div data-fl-suggestions></div></div>
 <div data-fl-pair></div></div>
 <div role="status" data-fl-status></div></section>
 <div class="fl-choice">${dropdown('กราฟ','metric',Object.entries(metrics).map(([k,x])=>[k,x.label]))}
 <span>เก่า → ใหม่ · ชี้หรือแตะที่นัดเพื่อดูรายละเอียด</span></div>
 <div data-fl-instruction></div>
 <div class="fl-grid" data-fl-panels></div>
 <details class="fc-card fl-method"><summary>การอ่านข้อมูลและวิธีคำนวณ</summary>
 <p>ใช้เฉพาะนัดที่มีหลักฐานลงสนามของนักเตะ เรียงตามวันแข่งขันแล้วเลือกนัดล่าสุดหลังกรอง ผลชนะ เสมอ แพ้เป็นผลของทีมเมื่อจบเกม</p>
 <p>— คือยังไม่มีข้อมูลยืนยัน สัดส่วนใต้ตัวเลขสถิติคือจำนวนนัดที่มีข้อมูลเทียบกับนัดที่เลือก ค่าสะสมเริ่มจากนัดแรกในช่วงและนับเฉพาะที่พบ จึงอาจต่ำกว่ายอดฤดูกาล</p>
 <p>ประตูต่อนัดใช้เฉพาะเกมที่มีจำนวนประตู ประตูต่อการยิงคิดจากนัดที่มีทั้งสองค่า แต่ละค่าต่อ 90 นาทีคำนวณจากผลรวมสถิติ × 90 หารด้วยผลรวมนาทีในนัดที่มีสถิตินั้นและทราบเวลาลงสนามมากกว่าศูนย์ ไม่ประมาณเวลาจากการเปลี่ยนตัว</p>
 <p>อันดับอ้างอิงตามรายการของแต่ละนัด อันดับ 1 อยู่ด้านบน ไม่เชื่อมเส้นข้ามทีม รายการ หรือฤดูกาล</p>
 <p>คะแนน Rallybook เป็นค่าคำนวณเพื่อเปรียบเทียบ แยกจากคะแนนที่บันทึกโดยแหล่งข้อมูล</p>
 <p>${esc(window.rbMatch?.formula||'ยังไม่มีสูตรคะแนนในหน้านี้')}</p>
 <p>แถวสนามและบทบาทในตารางอาจนับแมตช์เดียวกัน เลือกดูตามแต่ละเงื่อนไขแยกกัน</p>
 </details></div>`
 const target=query('[data-fl-panels]'),status=query('[data-fl-status]')
 const pair=query('[data-fl-pair]'),search=query('[data-fl-search]'),suggestions=query('[data-fl-suggestions]')
 function setChoices(){
  const all=players.flatMap(x=>x.items).filter(played)
  const teams=[...new Set(items.filter(played).map(x=>x.tid))].map(tid=>[tid,clubName(ix,tid)])
  const leagues=[...new Map(all.filter(x=>x.competition).map(x=>[x.competition,x.g.league||x.competition]))].sort((a,b)=>a[1].localeCompare(b[1]))
  const years=[...new Set(all.map(x=>x.year).filter(Boolean))].sort().reverse().map(y=>[y,y])
  for(const [key,values,label] of [['team',teams,'ทุกทีม'],['league',leagues,'ทุกรายการ'],['year',years,'ทุกฤดูกาล']]){
   if(state[key]&&!values.some(([v])=>v===state[key]))values.unshift([state[key],state[key]+' · ไม่มีนัด'])
   query('[data-fl="'+key+'"]').innerHTML=options(key,values,label)
  }
  pair.innerHTML=players.length===2?`<button type="button" data-fl-remove aria-label="ยกเลิกการเปรียบเทียบ">${esc(ix.people[state.compare].name)} ×</button>
   ${dropdown('เปรียบเทียบ','scope',[['h2h','เฉพาะที่ลงเจอกัน']],'ผลงานแต่ละคน')}`:''
  if(players.length===2)pair.querySelector('button').onclick=()=>{
   sequence++
   players=[first];state.scope=state.compare=''
   search.value='';suggestions.innerHTML='';status.textContent=''
   setChoices();render();sync()
  }
 }
 function render(){
  const together=players.length===2&&state.scope==='h2h'
  const description=[]
  if(together)description.push('เฉพาะเกมที่ทั้งคู่ลงเล่นคนละทีม · สนามและบทบาทอ้างอิงคนแรก')
  else if(players.length===2)description.push('แยกเลือกนัดล่าสุดของแต่ละคน · ใช้สเกลเดียวกันทั้งสองกราฟ')
  if(state.metric==='expected')description.push('xG และ xA รายคนจาก American Soccer Analysis สำหรับ MLS · ช่องว่างคือไม่มีข้อมูลยืนยัน')
  if(state.metric==='prior')description.push('ข้อมูลรอบก่อนและอันดับคำนวณอาจต่างจากตารางวันแข่ง · อันดับ 1 อยู่บนสุด')
  if(state.metric==='rank')description.push('อันดับ 1 อยู่บนสุด · แยกเส้นตามทีม รายการ และฤดูกาล')
  if(state.metric==='rating')description.push('คะแนน Rallybook คำนวณจากสถิติที่บันทึก ดูสูตรด้านล่าง')
  query('[data-fl-instruction]').textContent=description.join(' · ')
  if(state.from&&state.to&&state.from>state.to){
   target.innerHTML='<p class="fc-card" role="alert">กรุณาเลือกวันเริ่มต้นก่อนหรือเท่ากับวันสิ้นสุด</p>'
   stats=[]
   return
  }
  const metric=metrics[state.metric]
  stats=select(players,state).map(summarize)
  let high=metric.max||1
  for(const {timeline} of stats)for(const point of timeline)for(const key of metric.keys)high=Math.max(high,point[key]??0)
  target.classList.toggle('fl-two',players.length===2)
  target.innerHTML=players.map((player,j)=>panel(player,stats[j],metric,high,ctx)).join('')
  const panels=[...target.querySelectorAll('.fl-panel')]
  const highlight=(j,index)=>{
   const container=panels[j]
   const points=container.querySelectorAll('[data-fl-point]')
   if(!points[index]||points[index].getAttribute('aria-pressed')==='true')return
   container.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed','false')
   points[index].setAttribute('aria-pressed','true')
   container.querySelector('[data-fl-detail]').innerHTML=snapshot(stats[j].timeline,index,players[j].id,ctx)
  }
  panels.forEach((pane,j)=>{
   const scroller=pane.querySelector('.fl-pan')
   if(!scroller)return
   scroller.scrollLeft=scroller.scrollWidth
   const choose=e=>{
    const hit=e.target.closest('[data-fl-point]')
    if(!hit)return
    const index=Number(hit.dataset.flPoint)
    highlight(j,index)
    if(together)highlight(1-j,index)
   }
   scroller.onpointermove=e=>{if(e.pointerType==='mouse'&&(e.movementX||e.movementY))choose(e)}
   scroller.addEventListener('focusin',choose)
   scroller.onclick=choose
   scroller.onkeydown=e=>{
    if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return
    const points=scroller.querySelectorAll('[data-fl-point]')
    const current=Number(e.target.dataset.flPoint??scroller.querySelector('[aria-pressed="true"]').dataset.flPoint)
    const next=e.key==='Home'?0:e.key==='End'?points.length-1:current+(e.key==='ArrowRight'?1:-1)
    e.preventDefault()
    points[next]?.focus()
   }
  })
 }
 host.onchange=e=>{
  const key=e.target.dataset.fl
  if(!key||!Object.hasOwn(defaults,key))return
  state[key]=e.target.value
  render();sync()
 }
 query('[data-fl-clear]').onclick=()=>{
  state={...defaults,compare:state.compare}
  setChoices()
  for(const field of host.querySelectorAll('[data-fl]'))field.value=state[field.dataset.fl]
  search.value='';suggestions.innerHTML='';status.textContent=''
  render();sync()
 }
 async function compare(pid){
  const token=++sequence
  suggestions.innerHTML=''
  status.textContent='กำลังเปิดประวัติ '+ix.people[pid].name+'…'
  let other
  try{other=await loadPlayer(pid)}
  catch{
   if(sequence===token){
    if(players.length===1){state.compare=state.scope='';sync()}
    status.textContent='โหลดประวัติคู่เปรียบเทียบไม่สำเร็จ โปรดเลือกใหม่อีกครั้ง'
   }
   return
  }
  if(token!==sequence||!host.isConnected)return
  players=[first,{id:pid,items:other}]
  state.compare=pid
  search.value=''
  status.textContent=''
  setChoices();render();sync()
 }
 search.oninput=()=>{
  const q=norm(search.value)
  suggestions.innerHTML=''
  if(q.length<2){status.textContent=q?'พิมพ์อย่างน้อย 2 ตัวอักษร':'';return}
  if(!searchIndex)searchIndex=Object.entries(ix.people).filter(([pid,r])=>pid!==id&&r.played>0).map(([pid,r])=>[pid,norm(r.name)])
  const found=searchIndex.filter(([pid,name])=>norm(pid)===q||name.includes(q))
  found.sort(([a,u],[b,v])=>Number(norm(b)===q)-Number(norm(a)===q)||Number(v===q)-Number(u===q)||ix.people[b].played-ix.people[a].played)
  status.textContent=found.length?'พบนักเตะที่ยืนยันลงเล่น '+ctx.n(found.length)+' คน · เลือกจากรายชื่อ':'ไม่พบนักเตะที่มีนัดลงเล่น ลองใช้ชื่อหรือรหัสอื่น'
  suggestions.innerHTML=found.slice(0,12).map(([pid])=>{
   const player=ix.people[pid],tid=player.teams?.[0]
   const hint=[tid&&clubName(ix,tid),player.nation,player.dob,'ID '+pid].filter(Boolean).join(' · ')
   return `<button type="button" data-fl-pick="${esc(pid)}"><b>${esc(player.name)}</b><small>${esc(hint)}</small></button>`
  }).join('')
 }
 search.onkeydown=e=>{
  if(e.key==='Escape'){suggestions.innerHTML='';status.textContent=''}
  if(e.key==='Enter'){e.preventDefault();suggestions.querySelector('button')?.click()}
 }
 suggestions.onclick=e=>{
  const pid=e.target.closest('[data-fl-pick]')?.dataset.flPick
  if(validPlayer(pid))compare(pid)
 }
 setChoices();render()
 if(state.compare)compare(state.compare)
 return ()=>exportRows(players,stats,ctx)
}
window.rbPlayerLab={mount}
})()
