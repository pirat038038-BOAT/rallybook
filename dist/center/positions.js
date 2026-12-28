// Latest position in an edition, never a historical pre-match rank.
;(()=>{
'use strict'
const cache=new Map()
const norm=s=>String(s||'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ')
const esc=s=>String(s).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:null
const legend='อันดับล่าสุดของฤดูกาล · # ต้นทาง · ≈ คำนวณจากผลที่มี · % เรียงตามอัตราชนะ · โลก อันดับตามองค์กร · — ไม่มีอันดับยืนยัน'
async function load(code,force=false){
 if(!force&&cache.has(code))return
 if(!/^[A-Z]{2,3}$/.test(code))return
 try{
  const res=await fetch('/api/data/center/data/tour/positions-'+code+'.json.gz',{cache:'no-cache',signal:AbortSignal.timeout(6000)})
  if(!res.ok)return
  const buf=new Uint8Array(await res.arrayBuffer())
  const pack=buf[0]===31&&buf[1]===139?await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(buf))
  if(pack.code===code)cache.set(code,pack)
 }catch{/* Preserve scores when standings are offline. */}
}
function lookup(code,m,i){
 if(m.positions)return m.positions[i]
 const pack=cache.get(code)
 if(!pack)return
 const side=i?'b':'a',name=m[side]??m[i?'away':'home']
 const game=own(pack.games,m.id)
 if(game?.[i]===name&&game[i+2])return game[i+2]
 const [competition,season]=String(m.id).split('/')
 const id=(m.home?m.code:competition)+'/'+(m.home&&m.season||season)
 return own(own(pack.native,id),norm(name))||own(pack.world,code==='CH'?m[side+'Id']:norm(name))
}
const basis={source:'ตารางจากต้นทาง',calc:'คำนวณจากผลที่มี',pct:'ลำดับตามอัตราชนะในคลัง',world:'อันดับโลกตามองค์กร'}
function describe(v){
 if(!v)return 'ยังไม่มีอันดับที่ยืนยันได้'
 const [n,t,group,date,provider,season]=v
 return [basis[t]+' #'+n,group,season,provider,date?String(date).slice(0,10):''].filter(Boolean).join(' · ')
}
function badge(code,m,i){
 const r=lookup(code,m,i),v=Array.isArray(r)&&Number.isInteger(r[0])&&r[0]>0?r:null
 const text=esc(describe(v))
 const kind=v?.[1]||'none',prefix=({calc:'≈',pct:'%',source:'#',world:'โลก '})[kind]||''
  const data=esc(JSON.stringify({code,name:m[i?'b':'a']||m[i?'away':'home'],league:m.league||'',value:v}))
 return `<small class="rb-pos rb-pos-${esc(kind)}" role="button" tabindex="0" aria-haspopup="dialog" data-position="${data}" title="${text}" aria-label="ดูที่มา · ${text}">${v?prefix+v[0]:'—'}</small>`
}
function show(ev){
 const trigger=ev.target.closest?.('[data-position]')
 if(!trigger||ev.type==='keydown'&&!['Enter',' '].includes(ev.key))return
 ev.preventDefault();ev.stopPropagation()
 const {code,name,league,value:v}=JSON.parse(trigger.dataset.position)
 const [n,kind,group,date,provider,season,edition,division]=v||[]
 const world=kind==='world'
 const params=new URLSearchParams({hub:world?'world':'seasons',sport:code})
 if(world)params.set('group',group.slice(code.length+1))
 else if(edition&&division){
  params.set('division',division);params.set('edition',edition);params.set('range','table')
 }else if(league)params.set('q',league)
 const dialog=document.createElement('dialog')
 dialog.className='rb-position-info';dialog.setAttribute('aria-labelledby','rb-source-title')
 const entry=(title,v)=>`<dt>${title}</dt><dd>${esc(v||'—')}</dd>`
 dialog.innerHTML=`<form method="dialog"><button aria-label="ปิด" autofocus>×</button></form>
 <h2 id="rb-source-title">${esc(name||'ผู้แข่งขัน')}</h2>
 <strong>${v?'#'+n+' · '+esc(basis[kind]):'ยังไม่มีอันดับยืนยัน'}</strong>
 <dl>${entry('รายการ',league)}${entry('กลุ่ม',group)}${entry('ฤดูกาล',season)}${entry('แหล่งข้อมูล',provider)}${entry(kind==='calc'||kind==='pct'?'ผลถึงวันที่':'วันที่อ้างอิง',String(date||'').slice(0,10))}</dl>
 <p>${world?'อันดับฉบับล่าสุดที่เก็บได้จากองค์กร':kind==='source'?'อันดับล่าสุดในตารางที่เก็บได้ของฤดูกาลนี้':v?'ใช้ผลที่มีในคลัง ลำดับอาจต่างจากตารางทางการ':'ไม่มีตัวเลขในชุดนี้'} · อันดับก่อนแข่งแสดงแยกในประวัติ</p>
 <a href="/sports-center.html?${esc(params)}" data-nav>${world?'ดูอันดับโลก':edition?'เปิดตารางเต็ม':'ดูคลังรายฤดูกาล'} →</a>`
 document.body.append(dialog)
 dialog.addEventListener('close',()=>dialog.remove(),{once:true})
 dialog.querySelector('a').onclick=()=>dialog.close()
 dialog.showModal()
}
document.addEventListener('click',show,true)
document.addEventListener('keydown',show,true)
window.rbPositions={load,lookup,badge,describe,legend}
})()
