// Each chart uses the same filtered match list, sorted from oldest to latest.
;(()=>{
 'use strict'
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
 // Match columns and grid rows are shared. Rank 1 belongs at the top,
 // whereas higher decimal odds belong at the top on the other scale.
 function scale(values,prices,top,bottom,steps){
  const nums=values.filter(Number.isFinite)
  if(!nums.length)return null
  const min=Math.min(...nums),max=Math.max(...nums)
  let lo,step
  if(prices){
   const span=Math.max(max-min,.2)
   const unit=span<=.8 ? .05 : span<=4 ? .1 : span<=10 ? .25 : span<=20 ? .5 : 10**Math.floor(Math.log10(span/10))
   lo=Math.max(1,Math.floor((min-Math.max(0,.2-max+min)/2)/unit+1e-8)*unit)
   step=Math.max(1,Math.ceil(Math.max(max-lo,.2)/steps/unit-1e-8))*unit
  }else{
   step=Math.max(1,Math.ceil((max-min)/steps))
   lo=Math.max(1,min-Math.floor((step*steps-max+min)/2))
  }
  const hi=lo+steps*step
  const y=v=>+(top+(prices?hi-v:v-lo)/(steps*step)*(bottom-top)).toFixed(2)
  const ticks=Array.from({length:steps+1},(_,i)=>{
   const value=prices?hi-i*step:lo+i*step
   return {y:y(value),label:prices?format(value):'#'+value}
  })
  return {y,ticks}
 }
 function priceInfo(r){
  const p=r.price
  if(!p)return 'ไม่มีราคาคู่ที่ตรงเงื่อนไข'
  return [p.label,phase[p.phase],p.market==='ah'?'แต้มต่อทีม '+signed(p.line*(r.i?-1:1)):'',stamp(p.at)].filter(Boolean).join(' · ')
 }
 const proof=(r,i)=>r.g.rankSource?.[i]?'บันทึกก่อนแข่ง':'คำนวณจากผลที่มี'
 function readout(r,type,loaded){
  const own=type==='team',n=own?r.own:r.other
  const rank=(own?r.team:r.opp)+' · '+(n?'อันดับ '+n+' · '+proof(r,own?r.i:1-r.i):'ไม่มีอันดับก่อนแข่ง')
  if(own)return [rank]
  const prices=r.price?r.team+' '+format(r.price.self)+' / '+r.opp+' '+format(r.price.rival)+' · ':''
  return [rank,loaded?prices+priceInfo(r):'กำลังตรวจราคา…']
 }
 function heading(type,team){
  return type==='team'?'อันดับก่อนแข่ง · '+team:'อันดับคู่แข่งก่อนแข่งและอัตราต่อรอง'
 }
 function axis(el,title,scale,top,bottom){
  el.innerHTML=scale?`<b>${title}</b><i style="top:${top}px;height:${bottom-top}px"></i>`+
   scale.ticks.map(t=>`<span style="top:${t.y}px">${t.label}</span>`).join(''):''
 }
 // Maintain exact Y coordinates. Stagger nearby indicators within their
 // own column, moving each point and its line endpoint together.
 function separate(points,cell){
  const near=points.filter(p=>points.some(q=>p!==q&&Math.abs(p.cy-q.cy)<34))
  if(near.length<2)return
  const order=['self','rank','rival']
  if(near.length===3)near.sort((a,b)=>order.indexOf(a.key)-order.indexOf(b.key))
  const lane=Math.min(near.length===3?41:46,cell/near.length)
  near.forEach((p,j)=>{
   p.cx+=lane*(j-(near.length-1)/2)
   p.maxWidth=lane-4
  })
 }
 function graph(el,rows,type,width,loaded,unavailable,colors){
  const combined=type==='combined',top=combined?53:40,bottom=combined?257:154
  const ranks=rows.map(r=>combined?r.other:r.own)
  const count=ranks.filter(Number.isFinite).length,priced=rows.filter(r=>r.price).length
  const steps=combined?4:2
  const rank=scale(ranks,false,top,bottom,steps)
  const odds=combined&&scale(rows.flatMap(r=>r.price?[r.price.self,r.price.rival]:[]),true,top,bottom,steps)
  const tally=n=>n+' / '+rows.length+' นัด'
  el.querySelector('.rt-count').textContent=combined?'อันดับ '+tally(count)+' · '+(loaded?'ราคา '+tally(priced):'กำลังตรวจราคา…'):tally(count)
  const view=el.querySelector('.rt-viewport'),info=el.querySelector('.rt-info'),hint=el.querySelector('.rt-note')
  const missing=[]
  if(!rank)missing.push('ยังไม่มีข้อมูลอันดับก่อนแข่งขันในช่วงที่เลือก')
  if(combined&&!loaded)missing.push('กำลังตรวจสอบราคาที่มีทั้งสองฝั่ง…')
  if(combined&&loaded&&!odds)missing.push(unavailable?'โหลดข้อมูลราคาไม่ครบ กรุณาลองอีกครั้ง':'ยังไม่มีราคาครบสองฝั่งจากผู้ให้บริการเดียวกันตามเงื่อนไขนี้')
  hint.textContent=missing.join(' · ')
  hint.hidden=!missing.length
  axis(el.querySelector('.rt-axis-left'),'อันดับ',rank,top,bottom)
  axis(el.querySelector('.rt-axis-right'),'ราคา',odds,top,bottom)
  info.hidden=!rank&&!odds
  if(combined){
   el.querySelector('.rt-key').hidden=info.hidden
   for(const key of el.querySelectorAll('[data-key]'))key.hidden=key.dataset.key==='rank'?!rank:!odds
  }
  if(info.hidden){view.replaceChildren();return}
  const visible=Math.min(rows.length,Math.max(1,Math.floor(width/92)))
  const w=Math.round(width*rows.length/visible),cell=w/rows.length
  const grid=(rank||odds).ticks.map(t=>`<path class="rt-grid" d="M0 ${t.y} H${w}"/>`).join('')
  const keys=combined?['rank','self','rival']:['rank']
  const lines=new Map(keys.map(key=>[key,{d:'',last:-2}]))
  let points='',gaps=''
  const buttons=rows.map((r,i)=>{
   const cx=cell*(i+.5),values=[]
   if(ranks[i]!=null)values.push({key:'rank',cx,cy:rank.y(ranks[i]),label:'#'+ranks[i]})
   if(combined&&r.price)for(const key of ['self','rival']){
    const v=r.price[key]
    values.push({key,cx,cy:odds.y(v),label:format(v)})
   }
   separate(values,cell)
   if(!values.length)gaps+=`<text x="${cx}" y="${(top+bottom)/2}" class="rt-gap" text-anchor="middle">—</text>`
   for(const p of values){
    const x=+p.cx.toFixed(2),y=p.cy,line=lines.get(p.key)
    line.d+=(line.last===i-1?'L':'M')+x+' '+y
    line.last=i
    const limit=Math.min(p.maxWidth||cell-8,56)
    const fit=p.label.length*9-4>limit?`textLength="${limit}" lengthAdjust="spacingAndGlyphs"`:''
    const side=p.key==='rank'?'':` data-side="${p.key==='self'?0:1}"`
    points+=`<g class="rt-point" data-series="${p.key}" data-order="${i}" data-result="${r.res}"${side}>
     <circle cx="${x}" cy="${y}" r="5.7" stroke="#fff" stroke-width="2" fill="${colors[r.res]}"/>
     ${p.key==='rival'&&r.res!=='D'?`<circle cx="${x}" cy="${y}" r="2.2" fill="#fff"/>`:''}
     <text ${fit} x="${x}" y="${y-12}" fill="${colors[r.res]}" text-anchor="middle">${p.label}</text></g>`
   }
   const desc=[dateTag(r.g),scoreLine(r),...readout(r,type,loaded)].join(' · ')
   const book=r.price?r.price.label+(r.price.market==='ah'?' '+signed(r.price.line*(r.i?-1:1)):''):odds?'ราคา —':''
   const notes=[combined&&rank&&!r.other?'อันดับ —':'',book].filter(Boolean).join(' · ')
   return `<button type="button" class="rt-hit" data-order="${i}" data-date="${r.g.date}" data-game="${esc(r.g.id)}" aria-label="${esc(desc)}" title="${esc(desc)}">
    <time datetime="${r.g.date}">${esc(dayLabel(r.g.date))}</time>
    ${combined?`<span class="rt-name rt-opponent" title="${esc(r.opp)}">${esc(r.opp)}</span>`:''}
    ${combined&&notes?`<span class="rt-book">${esc(notes)}</span>`:''}
    </button>`
  }).join('')
  const paths=[...lines].filter(([,p])=>p.d).map(([key,p])=>`<path d="${p.d}" class="rt-line rt-series-${key}" data-series="${key}"/>`).join('')
  view.innerHTML=`<div class="rt-canvas" style="width:${w}px;--rt-height:${bottom+18}px">
   <svg class="rt-plot" aria-hidden="true" width="${w}" height="${bottom+18}">${grid}${paths}${gaps}${points}</svg>
   <div class="rt-track">${buttons}</div></div>`
 }
 function mount(root,ms,team,league,s){
  if(!root||!ms.length)return
  // Match the sports with a draw column in the standings. Preserve the
  // existing palette for sports decided by wins and losses only.
  const colors={W:'#1659c7',L:'#cf303d',D:['FB','IH','BS','AF'].includes(s)?'#000000':'#966307'}
  const full=ms.map(m=>rowOf(m,team)).reverse()
  const types=['team','combined']
  const span=60
  let end=full.length,start,rows,market,book='',mode='best',selected,width=0,generation=0,loaded=false,unavailable=false
  const all=q=>Array.from(root.querySelectorAll(q))
  const one=q=>root.querySelector(q)
  const view=type=>one('[data-chart="'+type+'"]')
  const windows=()=>all('.rt-viewport')
  root.innerHTML=`<div class="rt-tools"><div class="rt-legend"><b>ผลของ ${esc(team)}</b>
    ${['W','D','L'].map(k=>`<span style="color:${colors[k]}">● ${outcome[k]}</span>`).join('')}</div>
    <div class="rt-pan"><button type="button" data-rt-pan="-1" aria-label="ดูนัดก่อนหน้า">‹</button><span></span><button type="button" data-rt-pan="1" aria-label="ดูนัดถัดไป">›</button></div></div>
   ${types.map((type,i)=>`<section class="card rt-chart" data-chart="${type}" aria-label="${esc(heading(type,team))}">
    <div class="rt-title"><h3>${esc(heading(type,team))}</h3><small class="rt-count"></small></div>
    ${i===1?`<div class="rt-controls"></div>
     <div class="rt-key"><span data-key="rank">อันดับคู่แข่ง · แกนซ้าย</span>
      <span data-key="self">ราคา ${esc(team)} · แกนขวา</span><span data-key="rival">ราคาคู่แข่ง · แกนขวา</span></div>`:''}
    <div class="rt-frame"><div class="rt-axis rt-axis-left" aria-hidden="true"></div>
     <div class="rt-viewport"></div><div class="rt-axis rt-axis-right" aria-hidden="true"></div></div>
    <div class="rt-note" hidden></div><div class="rt-info"></div>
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
    chart.querySelector('.rt-hit[data-order="'+index+'"]')?.classList.add('rt-current')
    const info=chart.querySelector('.rt-info')
    if(info.hidden)continue
    info.innerHTML=`<span><time>${esc(dayLabel(r.g.date))}</time> <b style="color:${colors[r.res]}">${esc(scoreLine(r))}</b></span><span class="rt-details">${readout(r,type,loaded).map(t=>`<span>${esc(t)}</span>`).join('')}</span>`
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
   for(const r of rows){
    const p=market&&window.markets.pairAt(r.quotes,market,book,mode)
    r.price=p?{...p,self:r.i?p.away:p.home,rival:r.i?p.home:p.away}:null
   }
  }
  // A delayed scroll event from the other chart must not undo a newer swipe.
  const mirrored=new WeakMap()
  function atScroll(pos){
   for(const el of windows())if(el.firstElementChild?.classList.contains('rt-canvas')&&Math.abs(el.scrollLeft-pos)>1){
    el.scrollLeft=pos
    mirrored.set(el,el.scrollLeft)
   }
   const max=Math.max(0,...windows().map(el=>el.scrollWidth-el.clientWidth))
   one('[data-rt-pan="-1"]').disabled=!start&&pos<=1
   one('[data-rt-pan="1"]').disabled=end>=full.length&&pos>=max-1
  }
  function current(){return Math.max(0,...windows().map(el=>el.scrollLeft))}
  function paint(what,position){
   width=windows()[0].clientWidth
   if(!width)return
   for(const k of what)graph(view(k),rows,k,width,loaded,unavailable,colors)
   focus(selected)
   const max=Math.max(0,...windows().map(el=>el.scrollWidth-el.clientWidth))
   atScroll(Math.min(max,position))
  }
  async function load(last=true){
   const id=++generation
   start=Math.max(0,end-span)
   rows=full.slice(start,end)
   selected=last?rows.length-1:0
   loaded=false;unavailable=false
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
   unavailable=[...results.values()].some(d=>!d)
   paint(['combined'],current())
   view('combined').querySelector('.rt-count').title=unavailable?'ข้อมูลราคาบางส่วนไม่พร้อมใช้งาน':''
  }
  for(const el of windows())el.addEventListener('scroll',()=>{
   const previous=mirrored.get(el)
   mirrored.delete(el)
   if(previous===el.scrollLeft)return
   if(el.scrollWidth>el.clientWidth)atScroll(el.scrollLeft)
  },{passive:true})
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
   paint(['combined'],pos)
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
