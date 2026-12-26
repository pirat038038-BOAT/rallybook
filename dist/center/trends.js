// Each chart uses the same filtered match list, sorted from oldest to latest.
;(()=>{
 'use strict'
 const colors={W:'#1659c7',L:'#cf303d',D:'#966307'}
 const outcome={W:'ชนะ',L:'แพ้',D:'เสมอ'}
 const names={'1x2':'1X2 · ชนะในเวลา',ha:'H/A · ผู้ชนะ',ah:'แฮนดิแคป'}
 const phase={'0':'ครั้งแรกที่มี','1':'ปิด','pre':'ก่อนแข่ง','now':'ขณะตรวจ'}
 const dayLabel=d=>fmt(d,{day:'numeric',month:'short',year:'numeric'})
 const format=v=>v.toFixed(4).replace(/(\.\d\d)(\d*?)0+$/,'$1$2')
 const stamp=d=>d?dayLabel(d)+' '+time(d)+' น.':'ไม่ระบุเวลาบันทึก'
 const dateTag=g=>dayLabel(g.date)+' · '+(g.utc?time(g.utc)+' น.':'ไม่ระบุเวลา')
 const signed=n=>(n>0?'+':'')+n
 const selector=(field,label,values,selected)=>`<label>${label}<select data-rt-${field}>${values.map(([id,title])=>`<option value="${esc(id)}" ${id===selected?'selected':''}>${esc(title)}</option>`).join('')}</select></label>`
 function rowOf(g,team){
  const i=g.home===team?0:1
  const [scored,allowed]=[g.ft[i],g.ft[1-i]]
  const rank=j=>Number(g.rank?.[j])>0?Number(g.rank[j]):null
  return {g,i,team,opp:i?g.home:g.away,own:rank(i),other:rank(1-i),
    res:scored===allowed?'D':scored>allowed?'W':'L',scored,allowed,quotes:[],price:null}
 }
 const scoreLine=r=>[r.team,r.scored+' – '+r.allowed,r.opp].join(' ')
 function series(rows,type){
  const odds=type==='odds'
  const data=rows.map(r=>odds?(r.price?[r.price.self,r.price.rival]:[null,null]):[type==='team'?r.own:r.other])
  const measured=data.flat().filter(Number.isFinite)
  if(!measured.length)return {data,count:0}
  let lo=Math.min(...measured),hi=Math.max(...measured)
  if(odds){
   if(hi===lo){lo=Math.max(1,lo-.5);hi+=.5}
  }else{
   lo=Math.max(1,lo-1)
   if(hi===lo)hi++
  }
  const range=hi-lo
  const y=v=>+(43+(odds?hi-v:v-lo)/range*111).toFixed(2)
  const ticks=odds?[lo,(hi+lo)/2,hi]:[...new Set([lo,Math.round((hi+lo)/2),hi])]
  return {data,y,ticks,count:data.filter(row=>row[0]!=null).length}
 }
 function priceInfo(r){
  const p=r.price
  if(!p)return 'ไม่มีราคาคู่ที่ตรงเงื่อนไข'
  return [p.label,phase[p.phase],p.market==='ah'?'แต้มต่อทีม '+signed(p.line*(r.i?-1:1)):'',stamp(p.at)].filter(Boolean).join(' · ')
 }
 const proof=(r,i)=>r.g.rankSource?.[i]?'บันทึกก่อนแข่ง':'คำนวณจากผลที่มี'
 function readout(r,type){
  if(type==='odds')return r.price?format(r.price.self)+' / '+format(r.price.rival)+' · '+priceInfo(r):priceInfo(r)
  const own=type==='team',n=own?r.own:r.other
  return (own?r.team:r.opp)+' · '+(n?'อันดับ '+n+' · '+proof(r,own?r.i:1-r.i):'ไม่มีอันดับก่อนแข่ง')
 }
 function heading(type,team){
  return type==='odds'?'อัตราต่อรอง · '+team+' และคู่แข่ง':type==='team'?'อันดับก่อนแข่ง · '+team:'อันดับคู่แข่งก่อนแข่ง'
 }
 function graph(el,rows,type,width,loaded){
  const {data,y,ticks,count}=series(rows,type),odds=type==='odds',rival=type==='opponent'
  el.querySelector('.rt-count').textContent=odds&&!loaded?'กำลังตรวจราคา…':count+' / '+rows.length+' นัด'
  const view=el.querySelector('.rt-viewport')
  if(!count){
   view.innerHTML=`<div class="rt-empty">${odds?!loaded?'กำลังตรวจสอบราคาที่มีทั้งสองฝั่ง…':'ยังไม่มีราคาครบสองฝั่งจากผู้ให้บริการเดียวกันตามเงื่อนไขนี้':'ยังไม่มีข้อมูลอันดับก่อนแข่งขันในช่วงที่เลือก'}</div>`
   el.querySelector('.rt-info').hidden=true
   return
  }
  el.querySelector('.rt-info').hidden=false
  const visible=Math.min(rows.length,Math.max(1,Math.floor(width/92)))
  const w=Math.round(width*rows.length/visible)
  const x=i=>+(w*(i+.5)/rows.length).toFixed(2)
  const lines=odds?2:1
  const offset=(i,j)=>odds&&data[i][0]!=null&&Math.abs(y(data[i][0])-y(data[i][1]))<31?(j===0?-21:21):0
  const grid=ticks.map(v=>`<path class="rt-grid" d="M${x(0)} ${y(v)} H${x(rows.length-1)}"/>`).join('')
  let paths='',points=''
  for(let j=0;j<lines;j++){
   let d='',join=false
   data.forEach((pair,i)=>{
    if(pair[j]==null){join=false;return}
    const cx=x(i)+offset(i,j),cy=y(pair[j]),r=rows[i]
    d+=(join?'L':'M')+cx+' '+cy
    join=true
    const label=odds?format(pair[j]):'#'+pair[j]
    points+=`<g class="rt-point" data-result="${r.res}" data-side="${j}" fill="${colors[r.res]}">
     <circle cx="${cx}" cy="${cy}" r="5.5" stroke="#fff" stroke-width="2" fill="${colors[r.res]}"/>
     ${j?`<circle cx="${cx}" cy="${cy}" r="2.1" fill="#fff"/>`:''}
     <text ${label.length>4?'textLength="36" lengthAdjust="spacingAndGlyphs"':''} x="${cx}" y="${cy-12}" fill="${colors[r.res]}" text-anchor="middle">${label}</text></g>`
   })
   paths+=`<path d="${d}" class="rt-line rt-series-${j}"/>`
  }
  const gaps=data.map((v,i)=>v[0]==null?`<text x="${x(i)}" y="100" class="rt-gap" text-anchor="middle">—</text>`:'').join('')
  const buttons=rows.map((r,i)=>{
   const desc=dateTag(r.g)+' · '+scoreLine(r)+' · '+readout(r,type)
   return `<button type="button" class="rt-hit" data-order="${i}" data-date="${r.g.date}" data-game="${esc(r.g.id)}" aria-label="${esc(desc)}" title="${esc(desc)}">
    <time datetime="${r.g.date}">${esc(dayLabel(r.g.date))}</time>
    ${rival?`<span class="rt-name" title="${esc(r.opp)}">${esc(r.opp)}</span>`:''}
    ${odds?`<span class="rt-opponent">${esc(r.opp)}</span>`:''}
    ${odds&&r.price?`<span class="rt-book">${esc(r.price.label)}${r.price.market==='ah'?' '+signed(r.price.line*(r.i?-1:1)):''}</span>`:''}
    </button>`
  }).join('')
  view.innerHTML=`<div class="rt-canvas" style="width:${w}px">
   <svg class="rt-plot" aria-hidden="true" width="${w}" height="171">${grid}${paths}${gaps}${points}</svg>
   <div class="rt-track">${buttons}</div></div>`
 }
 function mount(root,ms,team,league,s){
  if(!root||!ms.length)return
  const full=ms.map(m=>rowOf(m,team)).reverse()
  const types=['team','opponent','odds']
  const span=60
  let end=full.length,start,rows,market,book='',mode='best',selected,width=0,generation=0,loaded=false
  const all=q=>Array.from(root.querySelectorAll(q))
  const one=q=>root.querySelector(q)
  const view=type=>one('[data-chart="'+type+'"]')
  const windows=()=>all('.rt-viewport')
  root.innerHTML=`<div class="rt-tools"><div class="rt-legend"><b>ผลของ ${esc(team)}</b>
    ${['W','D','L'].map(k=>`<span style="color:${colors[k]}">● ${outcome[k]}</span>`).join('')}</div>
    <div class="rt-pan"><button type="button" data-rt-pan="-1" aria-label="ดูนัดก่อนหน้า">‹</button><span></span><button type="button" data-rt-pan="1" aria-label="ดูนัดถัดไป">›</button></div></div>
   ${types.map((type,i)=>`<section class="card rt-chart" data-chart="${type}" aria-label="${esc(heading(type,team))}">
    <div class="rt-title"><h3>${esc(heading(type,team))}</h3><small class="rt-count"></small></div>
    ${i===2?`<div class="rt-controls"></div>
     <div class="rt-key"><span>${esc(team)}</span><span>คู่แข่ง</span></div>`:''}
    <div class="rt-viewport"></div><div class="rt-info"></div>
   </section>`).join('')}
   <div class="rt-help"><span>เรียงจากเก่าไปใหม่ · กดที่จุดเพื่อดูรายละเอียดนัด · ช่องว่างคือไม่มีข้อมูลยืนยัน</span>
    <div><button type="button" data-rt-save="csv">CSV</button> <button type="button" data-rt-save="xlsx">Excel</button></div></div>`
  const header=one('.rt-pan span')
  function focus(index){
   selected=index
   const r=rows[index]
   if(!r)return
   for(const type of types){
    const chart=view(type)
    chart.querySelector('.rt-current')?.classList.remove('rt-current')
    chart.querySelector('[data-order="'+index+'"]')?.classList.add('rt-current')
    const info=chart.querySelector('.rt-info')
    if(info.hidden)continue
    info.innerHTML=`<span><time>${esc(dayLabel(r.g.date))}</time> <b style="color:${colors[r.res]}">${esc(scoreLine(r))}</b></span><span>${esc(readout(r,type))}</span>`
   }
  }
  function choosePrices(){
   const options=[...new Set(rows.flatMap(r=>r.quotes.map(q=>q.market)))]
   if(!options.includes(market))market=['1x2','ha','ah'].find(k=>options.includes(k))
   const sources=new Map()
   for(const r of rows)for(const q of r.quotes)if(q.market===market)sources.set(q.book,q.label)
   if(!sources.has(book))book=''
   const modeOptions=[['best','ปิด / ล่าสุดที่มี'],['first','ราคาแรกที่มี'],['close','เฉพาะราคาปิด'],['timed','มีเวลาบันทึกก่อนแข่ง']]
   one('.rt-controls').innerHTML=market?
    selector('market','ตลาด',options.map(k=>[k,k==='ha'&&s==='FB'?'H/A · เสมอคืนทุน':names[k]]),market)+
    selector('book','ผู้ให้ราคา',[['','อัตโนมัติรายนัด'],...[...sources].sort((a,b)=>a[1].localeCompare(b[1]))],book)+
    selector('mode','เลือกราคา',modeOptions,mode):''
   one('.rt-key').hidden=!market
   for(const r of rows){
    const p=market&&window.markets.pairAt(r.quotes,market,book,mode)
    r.price=p?{...p,self:r.i?p.away:p.home,rival:r.i?p.home:p.away}:null
   }
  }
  function atScroll(pos){
   for(const el of windows())if(el.firstElementChild?.classList.contains('rt-canvas')&&Math.abs(el.scrollLeft-pos)>1)el.scrollLeft=pos
   const max=Math.max(0,...windows().map(el=>el.scrollWidth-el.clientWidth))
   one('[data-rt-pan="-1"]').disabled=!start&&pos<=1
   one('[data-rt-pan="1"]').disabled=end>=full.length&&pos>=max-1
  }
  function current(){return Math.max(0,...windows().map(el=>el.scrollLeft))}
  function paint(what,position){
   width=windows()[0].clientWidth
   if(!width)return
   for(const k of what)graph(view(k),rows,k,width,loaded)
   focus(selected)
   const max=Math.max(0,...windows().map(el=>el.scrollWidth-el.clientWidth))
   atScroll(Math.min(max,position))
  }
  async function load(last=true){
   const id=++generation
   start=Math.max(0,end-span)
   rows=full.slice(start,end)
   selected=last?rows.length-1:0
   loaded=false
   header.textContent=(full.length>rows.length?(start+1)+'–'+end+' จาก ':'')+full.length+' นัด'
   one('.rt-key').hidden=true
   one('.rt-controls').replaceChildren()
   paint(types,last?Infinity:0)
   const seasons=new Map()
   for(const r of rows){
    const id=r.g.code+'/'+r.g.season
    if(!seasons.has(id))seasons.set(id,center.archive(r.g.code,r.g.season))
   }
   const results=new Map(await Promise.all([...seasons].map(async([k,p])=>[k,await p])))
   if(id!==generation||!root.isConnected)return
   for(const r of rows){
    const g=r.g,details=results.get(g.code+'/'+g.season)
    const joined=center.join(g,details?.[g.id])
    r.quotes=joined?window.markets.pairs(g,joined):[]
   }
   choosePrices()
   loaded=true
   paint(['odds'],current())
   if([...results.values()].some(d=>!d))view('odds').querySelector('.rt-count')?.setAttribute('title','ข้อมูลราคาบางส่วนไม่พร้อมใช้งาน')
   if(!market&&[...results.values()].some(d=>!d))view('odds').querySelector('.rt-empty').textContent='โหลดข้อมูลราคาไม่ครบ กรุณาลองอีกครั้ง'
  }
  for(const el of windows())el.addEventListener('scroll',()=>{if(el.scrollWidth>el.clientWidth)atScroll(el.scrollLeft)},{passive:true})
  for(const name of ['pointerover','focusin'])root.addEventListener(name,e=>{
   const b=e.target.closest('.rt-hit')
   if(b&&Number(b.dataset.order)!==selected)focus(Number(b.dataset.order))
  })
  root.addEventListener('change',e=>{
   if(e.target.hasAttribute('data-rt-market')){market=e.target.value;book=''}
   else if(e.target.hasAttribute('data-rt-book'))book=e.target.value
   else if(e.target.hasAttribute('data-rt-mode'))mode=e.target.value
   else return
   const pos=current()
   choosePrices()
   paint(['odds'],pos)
  })
  root.addEventListener('click',e=>{
   const b=e.target.closest('button')
   if(!b)return
   const ds=b.dataset
   if(ds.order!=null)return showGame(rows[Number(ds.order)].g,league)
   if(ds.rtPan){
    const dir=Number(ds.rtPan),left=current(),max=Math.max(0,...windows().map(el=>el.scrollWidth-el.clientWidth))
    if(dir<0&&left<2&&start>0){end=start;return load()}
    if(dir>0&&left>=max-1&&end<full.length){end=Math.min(full.length,end+span);return load(false)}
    return atScroll(Math.max(0,Math.min(max,left+dir*width)))
   }
   if(ds.rtSave){
    const records=[['วันที่ไทย','เวลาไทย','ทีม','อันดับทีม','ที่มาอันดับทีม','คู่แข่ง','อันดับคู่แข่ง','ที่มาอันดับคู่แข่ง','สนาม','ได้','เสีย','ผล','ตลาด','ผู้ให้ราคา','ช่วงราคา','เวลาบันทึก (UTC)','แต้มต่อทีม','ราคาทีม','ราคาคู่แข่ง']]
    for(const r of rows)records.push([r.g.date,time(r.g.utc),r.team,r.own,r.own&&proof(r,r.i),r.opp,r.other,r.other&&proof(r,1-r.i),r.g.neutral?'กลาง':r.i?'เยือน':'เหย้า',r.scored,r.allowed,outcome[r.res],r.price?.market,r.price?.label,phase[r.price?.phase],r.price?.at,r.price?.market==='ah'?r.price.line*(r.i?-1:1):'',r.price?.self,r.price?.rival])
    window.saveRows('Rallybook-'+s+'-team-trends',records,ds.rtSave)
   }
  })
  const watch=new ResizeObserver(()=>{
   if(!root.isConnected)return watch.disconnect()
   const next=windows()[0].clientWidth
   if(rows&&next&&Math.abs(width-next)>1)paint(types,width?current():Infinity)
  })
  watch.observe(root)
  load()
 }
 window.rbTrends={mount}
})()
