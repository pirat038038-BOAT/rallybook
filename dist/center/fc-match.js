/* Football reports. Match IDs and team IDs are stable, the sheet index is release-specific. */
;(()=>{
'use strict'
const played=s=>['starter','sub','played'].includes(s.role)
const valid=x=>Number.isFinite(x)&&x>=0
const count=x=>Number.isSafeInteger(x)&&x>=0
const formula='6 + ประตู × 1 + แอสซิสต์ × 0.6 + ยิงเข้ากรอบ × 0.1 + เซฟที่บันทึก × 0.15 − ใบเหลือง × 0.25 − ใบแดง × 0.75 − เข้าประตูตัวเอง × 1 · จำกัด 0–10 คะแนน'
function score(s){
 if(!s||!played(s)||!['goals','assists','onTarget','yellow','red','own'].every(k=>count(s[k])))return null
 if((/^(G|GK|Goalkeeper)$/i.test(s.position)||s.saves!=null)&&!count(s.saves))return null
 const v=6+s.goals+s.assists*.6+s.onTarget*.1+(s.saves??0)*.15-s.yellow*.25-s.red*.75-s.own
 return Math.max(0,Math.min(10,Math.round(v*10)/10))
}
const positions=[
 ['G','GK','GOALKEEPER'],
 ['LB','LWB','CD-L','LCB','D','DEFENDER','CD','CB','SW','CD-R','RCB','RWB','RB'],
 ['DM-L','DM','CDM','DM-R'],
 ['LM','CM-L','LCM','M','MIDFIELDER','CM','CM-R','RCM','RM'],
 ['AM-L','AM','CAM','AM-R'],
 ['LW','LF','CF-L','LCF','CF','F','FW','ST','FORWARD','CF-R','RCF','RF','RW']
]
function shape(team){
 const starters=team.filter(x=>x.s.role==='starter')
 const rows=positions.map(()=>[])
 if(starters.length!==11)return null
 for(const player of starters){
  const key=String(player.s.position||'').toUpperCase()
  const line=positions.findIndex(group=>group.includes(key))
  if(line===-1)return null
  rows[line].push({player,order:positions[line].indexOf(key)})
 }
 if(rows[0].length!==1||rows.some(line=>line.length>6))return null
 return rows.filter(line=>line.length).map(line=>line.sort((a,b)=>a.order-b.order).map(entry=>entry.player))
}
function stat(g,i,team,key){
 const reported=g.stats?.[i]?.[key]
 if(valid(reported)&&(key!=='poss'||reported<=100))return reported
 if(key==='xga'&&valid(g.stats?.[1-i]?.xg))return g.stats[1-i].xg
 if(!['shots','onTarget','saves','assists','yellow','red'].includes(key))return null
 if(team.filter(p=>p.s.role==='starter').length!==11||team.some(p=>!played(p.s)&&p.s.role!=='unused'))return null
 const values=team.filter(p=>played(p.s)&&(key!=='saves'||/^(G|GK|Goalkeeper)$/i.test(p.s.position)||p.s.saves!=null)).map(p=>p.s[key])
 // Do not silently add up a partial player sheet as if missing cells were zeroes.
 if(!values.length||!values.every(count))return null
 if(key==='saves'&&team.some(p=>p.s.role==='starter'&&p.s.exit!=null&&/^(G|GK|Goalkeeper)$/i.test(p.s.position))
     &&team.some(p=>p.s.role==='sub'&&!p.s.position&&p.s.saves==null))return null
 return values.reduce((sum,x)=>sum+x,0)
}
const validTeamPair=(g,q)=>q.aId===g.aId&&q.bId===g.bId||q.aId===g.bId&&q.bId===g.aId
function prior(g,games){
 if(!g.aId||!g.bId||g.aId===g.bId)return []
 const before=other=>g.start&&other.start?Date.parse(other.start)<Date.parse(g.start):other.day<g.day
 return games.filter(m=>m.id!==g.id&&validTeamPair(g,m)&&m.day&&before(m)&&
   Array.isArray(m.score)&&m.score.length===2&&m.score.every(count))
  .sort((a,b)=>b.day.localeCompare(a.day)||(Date.parse(b.start)-Date.parse(a.start)||0))
}
function external(url){
 try{
  const value=new URL(url)
  if(value.protocol==='https:'&&!value.username&&!value.password&&!value.port)return value
 }catch{}
 return null
}
function highlights(g){
 return (Array.isArray(g.highlights)?g.highlights:[]).filter(item=>{
  const url=external(item?.url)
  if(!url||item.licensed!==true)return false
  if(/(^|\.)(espn\.com|premierleague\.com|fifa\.com|uefa\.com|bundesliga\.com|laliga\.com|mlssoccer\.com|thefa\.com|espn\.co\.uk|ligue1\.com|legaseriea\.it)$/.test(url.hostname))
   return /\/(video|videos|highlights|watch|clip|clips|video-clips)\//i.test(url.pathname)
  return /^(www\.)?youtube\.com$/.test(url.hostname)&&url.pathname==='/watch'&&/^[\w-]{11}$/.test(url.searchParams.get('v')||'')
 })
}

function mount(host,ctx){
 if(!host)return
 const {g,ix,gi,data,esc,n,day,link,role,focus}=ctx
 const sides=[0,1],names=[g.a,g.b],ids=[g.aId,g.bId]
 const teams=ctx.players||[[],[]]
 if(!ctx.players){
  for(const [pid,logs] of Object.entries(data.logs||{})){
   const entry=logs.find(([index])=>index===gi)
   if(!entry||!ix.people[pid])continue
   const [,i,s]=entry
   teams[i].push({pid,i,s,person:ix.people[pid]})
  }
 }
 const title=i=>link({fcClub:ids[i]},esc(names[i]))
 const player=(p,text,cl='')=>link({athlete:p.pid,fcClub:ids[p.i],fcTab:'overview'},text||esc(p.person.name),cl)
 const columns=(fn,cls='')=>`<div class="mc-columns ${cls}">${sides.map(i=>`<div class="mc-team mc-side-${i}">${fn(i)}</div>`).join('')}</div>`
 const note=s=>`<p class="mc-note">${s}</p>`
 const empty=s=>`<div class="mc-empty">${s}</div>`
 const label=i=>`<span class="mc-label">${g.neutral?'ทีม '+(i?'B':'A'):i?'เยือน':'เหย้า'}</span>`
 const heading=i=>`<div class="mc-heading">${label(i)}${title(i)}</div>`
 const stats=sides.map(i=>Object.fromEntries(['shots','onTarget','poss','corners','fouls','saves','assists','passes','accuratePasses','tackles','offsides','pens','yellow','red','xg','xga','xa','ppda'].map(k=>[k,stat(g,i,teams[i],k)])))
 const compare=(key,caption,unit='')=>{
  const [a,b]=stats.map(o=>o[key])
  const format=v=>valid(v)?n(v)+unit:'—'
  const total=valid(a)&&valid(b)?a+b:0
  const track=x=>`<div class="mc-track"><i style="width:${total?100*x/total:0}%"></i></div>`
  return `<div class="mc-compare"><strong>${format(a)}</strong><span>${caption}</span><strong>${format(b)}</strong>${track(a)}${track(b)}</div>`
 }
 const headers=()=>`<div class="mc-headers">${sides.map(i=>heading(i)).join('')}</div>`
 function credit(){
  const labels={xg:'xG',xa:'xA',ppda:'PPDA',shots:'ยิง',onTarget:'เข้ากรอบ',corners:'เตะมุม',fouls:'ฟาวล์',yellow:'ใบเหลือง',red:'ใบแดง',poss:'ครองบอล',offsides:'ล้ำหน้า'}
  const extras=(g.statsSources||[]).map(([name,raw,keys])=>{
   const url=external(raw)
   if(!url)return ''
   return note(`<a class="fc-out" href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(name)} ›</a> · ${esc(keys.map(k=>labels[k]||k).join(' · '))}`)
  }).join('')
  if(!count(g.sb)||!g.sb)return extras
  return extras+'<details class="mc-details mc-source"><summary><img src="/center/statsbomb.svg" height="18" width="18" alt=""> Hudl StatsBomb Open Data · xG, xGA, xA และ PPDA</summary>'+
   note('xG รวมโอกาสทำประตูจากลูกยิง · xGA คือ xG ของคู่แข่ง · xA รวมค่า xG ของลูกยิงที่เชื่อมกับการจ่ายบอล')+
   note('PPDA ในหน้านี้คำนวณจากจำนวนการจ่ายบอลของคู่แข่งใน 60% แรกของสนามจากฝั่งคู่แข่ง หารด้วยจำนวนการเข้าสกัด ตัดบอล และทำฟาวล์ในเขตเพรสซิงเดียวกัน ยิ่งต่ำมักแสดงถึงการกดดันที่ถี่ขึ้น')+
   '<a class="fc-out" href="https://github.com/statsbomb/open-data/blob/master/data/events/'+g.sb+'.json" target="_blank" rel="noopener noreferrer">ข้อมูลเหตุการณ์จาก Hudl StatsBomb Open Data ›</a></details>'
 }
 function weather(){
  const w=g.weather
  if(!w)return ''
  const labels=[Number.isFinite(w.temp)?n(w.temp)+' °C':'',valid(w.rain)?'ฝน '+n(w.rain)+' มม.':'',valid(w.wind)?'ลม '+n(w.wind)+' กม./ชม.':''].filter(Boolean)
  return labels.length?'<div class="mc-weather"><b>อากาศ ณ สนาม</b> '+labels.join(' · ')+' <span>ประมาณการย้อนหลัง ณ ชั่วโมงใกล้เวลาแข่งที่สุด · <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a></span></div>':''
 }
 function overview(){
  const goals=[[],[]]
  for(const team of teams)for(const p of team){
   for(const own of [false,true]){
    const events=(p.s.events||[]).filter(x=>own?x.type==='own':['penalty','goal'].includes(x.type))
    const count=Math.max(events.length,p.s[own?'own':'goals']||0)
    if(!count)continue
    const mins=events.filter(x=>x.minute!=null&&x.minute!=='').map(x=>esc(String(x.minute).replace(/['′\s]/g,''))+'′'+(x.type==='penalty'?' (จุดโทษ)':''))
    goals[own?1-p.i:p.i].push({p,count,text:(own?'เข้าประตูตัวเอง · ':'')+(mins.length===count?mins.join(', '):n(count)+' ประตู')})
   }
  }
  const summary=columns(i=>{
   const rank=g.rank?.[i],coach=g.manager?.[i],elo=g.elo?.[i],total=goals[i].reduce((s,e)=>s+e.count,0)
   return heading(i)+`<div class="mc-info"><span>${g.rankKind==='FIFA'?'อันดับ FIFA ก่อนแข่ง':'อันดับก่อนแข่ง'} <b>${count(rank)&&rank>0?'#'+n(rank):'—'}</b></span>${count(g.priorRank?.[i])&&g.priorRank[i]>0?'<span>'+(g.priorBasis==='round'?'อันดับหลังจบรอบก่อน':'อันดับคำนวณย้อนหลัง')+' <b>#'+n(g.priorRank[i])+'</b></span>':''}${valid(elo)?'<span>Elo ก่อนแข่ง <b>'+n(elo)+'</b></span>':''}<span>ผู้จัดการทีม <b>${esc(coach||'—')}</b></span></div>`+
    `<div class="mc-scorers">${goals[i].map(({p,text})=>`<div>${player(p)} <small>${text}</small></div>`).join('')}${!g.score[i]&&!total?note('ทำประตูไม่ได้'):total!==g.score[i]?note('ข้อมูลผู้ทำประตูยังไม่ครบตามสกอร์'):''}</div>`
  },'mc-summary')
  const top=[['poss','ครองบอล','%'],['shots','ยิงทั้งหมด'],['xg','xG'],['onTarget','เข้ากรอบ'],['corners','เตะมุม'],['assists','แอสซิสต์'],['yellow','ใบเหลือง']]
   .filter(([k])=>stats.some(team=>valid(team[k]))).slice(0,3)
  const ht=Array.isArray(g.ht)&&g.ht.length===2&&g.ht.every(count)?'<b>ผลครึ่งแรก '+g.ht.join(' – ')+'</b>':''
  const rankSource=external(g.rankSource)
  const reference=rankSource&&g.rankChecked?'<a target="_blank" rel="noopener noreferrer" href="'+esc(rankSource.href)+'">ที่มาอันดับ · ตรวจ '+day(g.rankChecked)+'</a>':''
  const priorURL=external(g.priorSource)?.href||(/^\/sports-center\.html\?/.test(g.priorSource||'')?g.priorSource:'')
  const priorReference=g.priorRank&&g.priorDate?[
   (g.priorBasis==='round'?'ตารางหลังจบรอบ':'คำนวณจากผลแข่งก่อนนัดนี้ตามแต้ม 3/1/0 ผลต่างประตู และประตูได้ โดยไม่รวมการตัดแต้ม')+
    (g.priorRound?' · รอบ '+n(g.priorRound):'')+' · ถึง '+day(g.priorDate)+' · เป็นข้อมูลอ้างอิง อาจต่างจากอันดับจริงวันแข่ง',
   priorURL?'<a class="fc-out" target="_blank" rel="noopener noreferrer" href="'+esc(priorURL)+'">ที่มาอันดับอ้างอิง ›</a>':''
  ].filter(Boolean).join(' · '):''
  const ratings=g.elo?'Elo ประเมินจากผลแข่งในรายการเดียวกันที่บันทึกไว้ก่อนวันแข่ง':''
  return summary+note([ht,reference,priorReference,ratings].filter(Boolean).join(' · '))+weather()+top.map(r=>compare(...r)).join('')+(top.some(([k])=>k==='xg')?credit():'')+(!top.length?note('ยังไม่มีสถิติทีมที่ยืนยันได้'):note('ดูรายละเอียดและที่มาของยอดรวมในเมนูสถิติ'))
 }
 function lineups(){
  const view=columns(i=>{
   const rows=shape(teams[i]),formation=g.formation?.[i]
   const recorded=typeof formation==='string'&&/^[1-6](-[1-6]){2,4}$/.test(formation)&&formation.split('-').reduce((s,v)=>s+Number(v),0)===10
   const header=heading(i)+`<div class="mc-meta">${recorded?'แผนที่รายงาน <b>'+esc(formation)+'</b>':rows?'กลุ่มตำแหน่ง <b>'+rows.slice(1).map(group=>group.length).join('–')+'</b>':'ยังไม่มีแผนยืนยัน'}</div>`
   const starters=teams[i].filter(x=>x.s.role==='starter')
   if(!rows)return header+empty('ยืนยันตัวจริง '+n(starters.length)+' คน · ข้อมูลตำแหน่งยังไม่พอวาดแผนสนาม')+
    starters.map(p=>`<div class="mc-list">${player(p)} <span>${esc(p.s.position||'—')}</span></div>`).join('')
   const token=p=>{
    const detail=esc(p.person.name)+' · '+esc(p.s.position)
    const exact=p.pid===focus?' mc-selected':''
    return player(p,`<span title="${detail}"><b>${esc(p.s.jersey??'–')}</b><span>${esc(p.person.name)}</span><small>${esc(p.s.position)}</small></span>`,'mc-player'+exact)
   }
   return header+`<div class="mc-pitch"><div class="mc-marks" aria-hidden="true"><i></i><i></i></div>${rows.slice().reverse().map(line=>`<div class="mc-line">${line.map(token).join('')}</div>`).join('')}</div>`
  },'mc-fields')
  return view+note('จัดกลุ่มตัวจริงตามตำแหน่งในใบรายชื่อ ผู้รักษาประตูอยู่ล่างสุด · เลือกชื่อเพื่อเปิดโปรไฟล์ · ตัวเลขกลุ่มอาจต่างจากแผนแท็กติกที่ทีมใช้จริง')
 }
 function statistics(){
  const gap=key=>stats.every(s=>!valid(s[key]))
  const main=[['poss','ครองบอล','%'],['shots','ยิงทั้งหมด'],['onTarget','ยิงเข้ากรอบ'],['assists','แอสซิสต์'],['corners','เตะมุม'],['saves','เซฟ'],['fouls','ฟาวล์'],['yellow','ใบเหลือง'],['red','ใบแดง']]
  const extra=[['passes','จ่ายบอล'],['accuratePasses','จ่ายบอลสำเร็จ'],['tackles','เข้าสกัด'],['offsides','ล้ำหน้า'],['pens','ยิงจุดโทษ']].filter(([k])=>!gap(k))
  const advanced=[['xg','xG · ประตูคาดหวัง'],['xga','xGA · xG ของคู่แข่ง'],['xa','xA · แอสซิสต์คาดหวัง'],['ppda','PPDA · การกดดัน']]
  const statsGroup=metrics=>metrics.map(m=>compare(...m)).join('')
  const meta=external(g.statsSource||g.stats?.source)
  return headers()+statsGroup(main)+statsGroup(extra)+`<h4>สถิติขั้นสูง</h4>`+statsGroup(advanced)+credit()+
   (advanced.every(([key])=>gap(key))?note('ยังไม่มีข้อมูลเหตุการณ์เชิงลึกที่ยืนยันได้สำหรับนัดนี้'):'')+
   note('แสดงค่าทีมจากรายงานนัดนี้ก่อน หากไม่มี จะรวมเฉพาะสถิติที่มีตัวเลขครบของผู้ลงเล่นในใบรายชื่อที่มีตัวจริง 11 คน · — คือไม่มีข้อมูลยืนยัน · ความยาวแท่งเทียบสัดส่วนระหว่างสองทีม'+(meta?' · <a target="_blank" rel="noopener noreferrer" href="'+esc(meta.href)+'">แหล่งสถิติทีม ›</a>':''))
 }
 function ratings(){
  const rows=columns(i=>{
   const data=teams[i].filter(p=>played(p.s)).map(p=>({p,r:score(p.s)}))
    .sort((a,b)=>(b.r??-1)-(a.r??-1)||a.p.person.name.localeCompare(b.p.person.name))
   return heading(i)+(data.length?`<div class="mc-rating mc-rating-head"><span>ผู้เล่น</span><span>ต้นทาง</span><span>Rallybook</span></div>`+
    data.map(({p,r})=>{
     const reported=p.s.rating
     return `<div class="mc-rating${p.pid===focus?' mc-current':''}"><div>${player(p)}<small>${esc(role[p.s.role])}${count(p.s.minutes)?' · '+n(p.s.minutes)+' นาที':''}</small></div><span>${valid(reported)&&reported<=10?n(reported):'—'}</span><b>${r===null?'—':r.toFixed(1)}</b></div>`
    }).join(''):empty('ยังไม่มีผู้ลงสนามที่ยืนยันได้'))
  })
  return note('คะแนน Rallybook คำนวณจากสถิติที่บันทึกไว้ มีน้ำหนักด้านเกมรุกและไม่ครอบคลุมผลงานทุกตำแหน่ง · คะแนนต้นทางแสดงแยกเมื่อมีข้อมูล')+
   `<details class="mc-details"><summary>วิธีคำนวณคะแนน</summary>${note(formula)}${note('ต้องมีตัวเลขครบทุกช่องในสูตร ยกเว้นเซฟของผู้เล่นที่ไม่ได้ระบุว่าเป็นผู้รักษาประตู · — คือไม่มีข้อมูลเพียงพอ')}</details>`+rows
 }


 const h2hPrefs={limit:'10',venue:'',year:''}
 let meetings
 function h2h(){
  meetings??=prior(g,data.games)
  const season=m=>String(m.season||m.day.slice(0,4)).replace('-','/')
  const years=Array.from(new Set(meetings.map(season)))
  const settings=(key,caption,values)=>`<label>${caption}<select data-mc-filter="${key}">${values.map(([v,t])=>`<option value="${esc(v)}"${h2hPrefs[key]===v?' selected':''}>${esc(t)}</option>`).join('')}</select></label>`
  const rows=meetings.filter(m=>(!h2hPrefs.year||h2hPrefs.year===season(m))&&(!h2hPrefs.venue||!m.neutral&&m[h2hPrefs.venue]===ids[0]))
   .slice(0,+h2hPrefs.limit||meetings.length)
  const controls=`<div class="mc-controls">${settings('limit','จำนวนล่าสุด',[5,10,15,20,25].map(k=>[String(k),k+' นัด']).concat([['','ทั้งหมด']]))}${settings('venue','สนามของ '+esc(names[0]),[['','ทุกสนาม'],['aId','เหย้า'],['bId','เยือน']])}${settings('year','ฤดูกาล',[['','ทุกฤดูกาล'],...years.map(y=>[y,y])])}</div>`
  if(!rows.length)return controls+empty('ไม่พบการเผชิญหน้าก่อนนัดนี้ที่ตรงกับตัวกรอง')
  const results=columns(i=>{
   const form=rows.map(m=>{
    const side=m.aId===ids[i]?0:1
    return m.score[side]===m.score[1-side]?'D':m.score[side]>m.score[1-side]?'W':'L'
   })
   const streak=form.map((outcome,j)=>link({fcMatch:rows[j].id},outcome,'mc-chip mc-'+outcome)).reverse().join('')
   const totals=[['W','ชนะ'],['D','เสมอ'],['L','แพ้']].map(([letter,caption])=>{
    const x=form.filter(v=>v===letter).length
    return `<span class="mc-${letter}">${caption} <b>${x}</b> · ${(100*x/rows.length).toFixed(1)}%</span>`
   }).join('')
   return heading(i)+`<div class="mc-form">${streak}</div><div class="mc-wdl">${totals}</div>`
  },'mc-summary')
  return controls+note('พบกันก่อนแมตช์นี้ '+n(rows.length)+' นัดในคลัง · คิดตามสกอร์ที่บันทึก · สัญลักษณ์เรียงจากเก่าไปใหม่ กดเพื่อดูรายงาน')+
   results+rows.map(m=>link({fcMatch:m.id},`<small>${day(m.day)} · ${esc(m.league)}</small><span>${esc(m.a)}</span><b>${m.score.join(' – ')}</b><span>${esc(m.b)}</span>`,'mc-history')).join('')
 }
 function odds(){
  const {open,close,source,book}=g.price||{}
  const market=x=>[0,1,2].map(idx=>Array.isArray(x)&&x.length===3&&valid(x[idx])&&x[idx]>1?x[idx]:null)
  const opening=market(open),closing=market(close)
  const url=external(source)
  if(![...opening,...closing].some(valid))return empty('ไม่มีราคาย้อนหลัง 1X2 ที่ยืนยันได้สำหรับนัดนี้')
  const cell=(a,b)=>{
   const v=b==null||a==null?null:Math.round((b-a)*100)
   return v===null?'—':v===0?'คงเดิม':(v>0?'↑ ':'↓ ')+(Math.abs(v)/100).toFixed(2)
  }
  const fmt=x=>valid(x)?x.toFixed(2):'—'
  const sides=[names[0],'เสมอ',names[1]]
  return `<div class="mc-market"><div><b>ผลการแข่งขัน</b><b>แรกที่พบ</b><b>ปิด</b><b>เปลี่ยน</b></div>${sides.map((team,i)=>`<div><span>${esc(team)}</span><b>${fmt(opening[i])}</b><b>${fmt(closing[i])}</b><span>${cell(opening[i],closing[i])}</span></div>`).join('')}</div>`+
   note('ราคาแบบทศนิยม 1X2'+(book?' · '+esc(book==='Avg'?'ราคาเฉลี่ย':book):'')+' · การเปลี่ยนแปลงคำนวณจากราคาปิดลบราคาแรกที่พบ · — หมายถึงไม่มีราคาที่ยืนยันได้')+
   (url?`<a class="fc-out" href="${esc(url.href)}" rel="noopener noreferrer" target="_blank">ที่มาราคาย้อนหลัง · ${esc(url.hostname)}</a>`:/^\/sports-center\.html\?sport=FB&day=/.test(source||'')?'<a class="fc-out" href="'+esc(source)+'" target="_blank" rel="noopener noreferrer">ดูราคาต้นทางในรายงานประจำวัน ›</a>':'')
 }
 function videos(){
  const items=highlights(g)
  return items.length?items.map(({url,title})=>`<a class="mc-video" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title||'ไฮไลต์การแข่งขัน')} · ${esc(external(url).hostname)} ›</a>`).join(''):
    empty('ยังไม่มีลิงก์วิดีโอจากผู้เผยแพร่ที่มีสิทธิ์สำหรับนัดนี้')
 }
 const views={overview:['ภาพรวม',overview],lineups:['แผนสนาม',lineups],stats:['สถิติ',statistics],ratings:['คะแนนผู้เล่น',ratings],
  h2h:['H2H',h2h],odds:['ราคาย้อนหลัง',odds],videos:['ไฮไลต์',videos]}
 const timeline=host.parentElement?.querySelector('.fc-moments')?.closest('.fc-card')
 const sheets=host.parentElement?.querySelector('.fc-sheets')
 const button=(id,t)=>`<button type="button" data-mc="${id}" aria-pressed="${id==='overview'}">${t}</button>`
 const jump=(id,t)=>`<button type="button" data-mc-jump="${id}">${t} ↓</button>`
 host.innerHTML=`<section class="mc-box" aria-label="ศูนย์การแข่งขัน">
  <div class="mc-nav" role="group" aria-label="รายละเอียดแมตช์">${Object.entries(views).map(([id,[caption]])=>button(id,caption)).join('')}</div>
  <div class="mc-body" data-mc-body>${overview()}</div>
  ${timeline||sheets?`<div class="mc-jumps">${timeline?jump('timeline','เหตุการณ์ในเกม'):''}${sheets?jump('sheets','ใบรายชื่อและตัวสำรอง'):''}</div>`:''}
 </section>`
 const panel=host.querySelector('[data-mc-body]')
 function draw(key){
  panel.innerHTML=views[key][1]()
  for(const select of panel.querySelectorAll('[data-mc-filter]'))select.onchange=()=>{
   const id=select.dataset.mcFilter
   h2hPrefs[id]=select.value
   draw('h2h')
   panel.querySelector('[data-mc-filter="'+id+'"]').focus({preventScroll:true})
  }
 }
 for(const btn of host.querySelectorAll('[data-mc]'))btn.onclick=()=>{
  for(const other of host.querySelectorAll('[data-mc]'))other.setAttribute('aria-pressed',String(other===btn))
  draw(btn.dataset.mc)
 }
 for(const btn of host.querySelectorAll('[data-mc-jump]'))btn.onclick=()=>{
  const node=btn.dataset.mcJump==='timeline'?timeline:sheets
  node.setAttribute('tabindex','-1')
  node.focus({preventScroll:true})
  node.scrollIntoView({block:'start'})
 }
}
window.rbMatch={mount,score,formula}
})()
