// A single daily selection shared by the charts, league table and full exports.
;(()=>{
'use strict'
const views={games:'คู่แข่งขัน',leagues:'เลือกลีกและรายการ',time:'ไทม์ไลน์',graphs:'กราฟติดตาม',quality:'ตรวจสอบข้อมูล'}
function price(r){
 const line=r.prices??r.history?.closing
 if(line==null||Array.isArray(line)&&!line.length)return 'none'
 if(!Array.isArray(line)||![2,3].includes(line.length))return 'invalid'
 const values=[line[0],line.at(-1)]
 if(values.some(v=>v!=null&&(!Number.isFinite(v)||v<=0)))return 'invalid'
 return ['none','one','both'][values.filter(v=>v!=null).length]
}
function category(r){
 const name=r.league||'',sport=r.code,gender=r.gender||''
 const woman=/^(w|female|women)$/i.test(gender)||/\b(women'?s?|ladies|ws|wd)\b|หญิง/i.test(name)
 const man=/^(m|male|men)$/i.test(gender)||/\b(men'?s?|ms|md)\b|ชาย/i.test(name)
 const junior=/\b(juniors?|youth|u-?\d{2})\b|เยาวชน/i.test(name)
 const cup=/\b(cup|trophy)\b|ถ้วย/i.test(name)
 let level=({league:'ลีก',cup:'ถ้วย',tournament:'ทัวร์นาเมนต์',division:'ดิวิชัน'})[String(r.kind||'').toLowerCase()]||'ไม่ระบุระดับ'
 let type=woman?'หญิง':man?'ชาย':'ไม่ระบุประเภท'
 if(['TN','TT','BD'].includes(sport)){
  const discipline=(r.discipline||'')+' '+name
  const doubles=/\b(doubles|[mw]d)\b|ชายคู่|หญิงคู่/i.test(discipline)||/\s\/\s/.test(r.a)&&/\s\/\s/.test(r.b)
  const singles=/\b(singles|[mw]s)\b|เดี่ยว/i.test(discipline)
  const itf=sport==='TN'&&/^(M|W)\d+\b/i.test(name)
  if(/\b(XD|mixed doubles)\b|คู่ผสม/i.test(discipline))type='XD'
  else if(/\bteams?\b/i.test(discipline))type='ทีม'
  else if(woman||man||itf){
   const side=woman||itf&&/^W/i.test(name)?'W':'M'
   if(doubles||singles||itf&&!/[/&]/.test(r.a+r.b))type=side+(doubles?'D':'S')
  }
  if(sport==='TN')level=itf||/\bITF\b/i.test(name)?'ITF':/\bUTR\b/i.test(name)?'UTR Series':/\bWTA\b/i.test(name)?'WTA':/\bChallenger\b/i.test(name)?'Challenger':/\bATP\b/i.test(name)?'ATP':/exhibition|six kings slam/i.test(name)?'Exhibition':'ไม่ระบุระดับ'
 }
 if(cup&&sport!=='TN')level='ถ้วย'
 if(junior)level='เยาวชน · '+level
 return {level,type}
}
function token(str){
 let n=2166136261
 for(let i=0;i<str.length;i++)n=Math.imul(n^str.charCodeAt(i),16777619)
 return (n>>>0).toString(36)
}
function groupRows(rows){
 const map=new Map(),ids=new Set()
 for(const r of rows){
  const label=r.league||'ไม่ระบุรายการ',country=r.country||'ไม่ระบุประเทศ',code=r.code
  const {level,type}=category(r)
  const key=JSON.stringify([code,country,label,r.division||'',level,type])
  if(!map.has(key)){
   let id=token(key)
   while(ids.has(id))id+='x'
   ids.add(id)
   map.set(key,{id,label,country,code,type,level,rows:[]})
  }
  map.get(key).rows.push(r)
 }
 return [...map.values()].sort((a,b)=>b.rows.length-a.rows.length||a.label.localeCompare(b.label,'th'))
}
function resolve(rows,api){
 const all=groupRows(rows),raw=api.p.get('clubset'),chosen=new Set((raw||'').split('.'))
 const groups=raw?all.filter(g=>chosen.has(g.id)):all
 const enabled=new Set(groups.flatMap(g=>g.rows))
 const mode=api.p.get('daily')
 return {mode:Object.hasOwn(views,mode)?mode:'games',all,groups,rows:raw?rows.filter(r=>enabled.has(r)):rows}
}
let jump=false
function mount(host,ctx){
 const {api,mode,groups,rows}=ctx
 const {num,p,select,navigate,path}=api
 const focus=id=>{
  jump=true
  navigate(path({clubset:id,daily:null}))
 }
 const options={...ctx,focus,price}
 const count=rows.filter(r=>price(r)==='both').length
 host.innerHTML=`<nav class="ds-nav" aria-label="รายละเอียดรายวัน">${Object.entries(views).map(([k,t])=>select({daily:k==='games'?null:k},t,k===mode)).join('')}</nav>
 <div class="ds-summary"><span><strong>${num(rows.length)}</strong> นัด · <strong>${num(groups.length)}</strong> รายการ</span><span>ราคา A/B ครบ <b>${num(count)} / ${num(rows.length)}</b></span>${p.has('clubset')?select({clubset:null},'ล้างการเลือกลีก ×'):''}</div>
 <div class="ds-pane"></div>`
 const pane=host.querySelector('.ds-pane')
 if(mode==='leagues')window.rbLeagues.mount(pane,options)
 if(mode==='time')window.rbDailyTime.mount(pane,options)
 if(mode==='graphs'||mode==='quality')window.rbDailyQuality.mount(pane,options)
 if(jump){
  jump=false
  requestAnimationFrame(()=>host.querySelector('.ds-nav')?.scrollIntoView({block:'start'}))
 }
}
window.rbDayStudio={resolve,mount,price}
})()
