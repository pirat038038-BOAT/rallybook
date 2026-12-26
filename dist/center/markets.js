;(() => {
 'use strict'
 // Receives only the public match model. No requests, tracking or price generation.
 const escape=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 const attr=v=>escape(JSON.stringify(v))
 const books=new Map(Object.entries({B365:'Bet365','1XB':'1xBet',Avg:'เฉลี่ยตลาด',Max:'สูงสุดในตลาด',PS:'Pinnacle',BFE:'Betfair Exchange',BW:'Bwin',BF:'Betfair',BFD:'Betfred',BV:'BetVictor',BMGM:'BetMGM',CL:'Coral',LB:'Ladbrokes',PP:'Paddy Power',SKB:'Sky Bet',IW:'Interwetten',WH:'William Hill',VC:'BetVictor',SO:'Sporting Odds',SJ:'Stan James',DK:'DraftKings',ESPN:'ESPN BET'}))
 const book=k=>books.get(k)||k
 const phases={'0':'ราคาแรกที่มี','1':'ราคาปิด',pre:'ก่อนแข่ง',now:'ราคาขณะตรวจ',live:'ราคาสด'}
 const kinds={'1x2':'1X2',dc:'Double Chance',ha:'ผู้ชนะ',ah:'แฮนดิแคป',ou:'สูง / ต่ำ'}
 const titles=(k,s)=>k==='ha'&&s==='FB'?'H/A · เสมอคืนทุน':kinds[k]
 const heads=(k,g)=>{
   const sides=g.neutral?['A','B']:['เหย้า','เยือน']
   if(k==='1x2')return ['1','X','2']
   if(k==='dc')return ['1X','12','X2']
   return k==='ou'?['สูง','ต่ำ']:sides
 }
 const note=(k,g)=>({
   '1x2':'1 ทีมแรกชนะ · X เสมอ · 2 ทีมที่สองชนะ ใน 90 นาทีรวมทดเวลา',
   dc:'1X ทีมแรกไม่แพ้ · 12 มีผู้ชนะ · X2 ทีมที่สองไม่แพ้ ในเวลาปกติ',
   ha:g.sport==='FB'?'ใช้เฉพาะแฮนดิแคป 0 ที่มีราคาจริง เสมอคืนทุน':g.sport==='BB'?'ผู้ชนะรวมช่วงต่อเวลา':'ผู้ชนะตามจำนวนเซต',
   ah:'แต้มต่อของทีมแรก บวกกับผลต่างสกอร์'+(g.sport==='VB'?'เป็นเซต':''),
   ou:'เทียบผลรวม'+({FB:'ประตูใน 90 นาที',BB:'แต้มรวมต่อเวลา',VB:'เซต'})[g.sport]+' กับเส้นสูง / ต่ำ'
 })[k]
 const dateFormat=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'})
 const timeFormat=new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
 const stamp=t=>typeof t==='string'&&t.includes('T')&&Number.isFinite(Date.parse(t))?Date.parse(t):null
 const date=t=>t&&Number.isFinite(Date.parse(t))?dateFormat.format(new Date(t)):'—'
 const moment=t=>stamp(t)==null?'ไม่มีเวลาบันทึก':date(t)+' · '+timeFormat.format(new Date(t))
 const price=v=>Number.isFinite(v)&&v>1
 const decimal=v=>v.toFixed(4).replace(/(\.\d\d\d?)0$/,'$1').replace(/(\.\d\d)0$/,'$1')
 const signed=v=>v>0?'+'+v:String(v)
 const markets=s=>s==='FB'?['1x2','dc','ha','ah','ou']:['ha','ah','ou']
 const activeSport=()=>typeof sport==='string'?sport:new URLSearchParams(location.search).get('sport')||'FB'
 const sportOf=g=>g.sport||(/^(?:W?NBA|BX)/.test(g.code)?'BB':/^(VB|VX)/.test(g.code)?'VB':activeSport())
 const publicGame=m=>({
   sport:sportOf(m),id:m.id,code:m.code,season:m.season,date:m.date,utc:m.utc,
   home:m.home,away:m.away,neutral:!!m.neutral,ft:m.ft,live:m.live
 })
 const single=(g,details)=>{
   const d=details||g,records=[]
   function add(p,at,quotes,past=false) {
     p=String(p)
     if(!Object.hasOwn(phases,p)||p==='1'&&!g.ft)return
     for(const [b,v] of Object.entries(quotes||{})){
       if(Array.isArray(v)||Array.isArray(v?.dc))records.push({p,at:stamp(at)==null?null:at,b,v,past})
     }
   }
   const data={'0':d.odds?.[0],'1':d.odds?.[1],now:!g.ft&&d.currentOdds,pre:d.markets?.pre,live:d.markets?.live}
   for(const [phase,sheet] of Object.entries(data))add(phase,d.priceTimes?.[phase],sheet)
   for(const r of d.priceTrail||[])add(r.phase,r.at,r.quotes,true)
   const seen=new Set()
   return {g:publicGame(g),records:records.filter(r=>{
    const key=JSON.stringify([r.p,stamp(r.at),r.b,r.v])
    if(seen.has(key))return false
    seen.add(key);return true
   })}
 }

 // A missing side or line stays missing. No synthetic draw-no-bet or double chance.
 function values(r,k,s) {
   const a=r.v
   if(k==='dc')return a?.dc?.length===3&&a.dc.every(price)?{v:a.dc}:null
   if(!Array.isArray(a))return null
   let v,line
   switch(k){
     case '1x2': v=[a[0],a[1],a[2]];break
     case 'ha':
       if(s==='FB'&&a[3]!==0)return null
       v=s==='FB'?[a[4],a[5]]:[a[0],a[2]];break
     case 'ah':line=a[3];v=[a[4],a[5]];break
     case 'ou':line=a[8];v=[a[6],a[7]];break
     default:return null
   }
   if((k==='ah'||k==='ou')&&!Number.isFinite(line))return null
   return v.some(price)?{v:v.map(n=>price(n)?n:null),line}:null
 }
 const available=d=>markets(d.g.sport).filter(k=>d.records.some(r=>values(r,k,d.g.sport)))
 const phaseRank=(p,done)=>(done?['1','pre','0','now','live']:['live','now','pre','0']).indexOf(p)
 function pick(d,k,b='',phase=''){
   let chosen=null
   for(const r of d.records){
     if((b&&b!==r.b)||(phase&&phase!==r.p)||!values(r,k,d.g.sport))continue
     if(!chosen){chosen=r;continue}
     const seq=phaseRank(r.p,d.g.ft)-phaseRank(chosen.p,d.g.ft)
     if(seq<0||seq===0&&(stamp(r.at)||0)>(stamp(chosen.at)||0))chosen=r
   }
   return chosen
 }
 const keyOf=(g,k,r)=>JSON.stringify([g.sport,g.code,g.season,g.date,g.home,g.away,k,r.b,r.p,r.at,values(r,k,g.sport)])
 const result=n=>n==null?'':n===0?'คืนทุน':n===.25?'ได้ครึ่ง':n===-.25?'เสียครึ่ง':n>0?'ชนะราคา':'แพ้ราคา'
 function grades(g,k,line) {
   if(g.ft?.length!==2||!g.ft.every(Number.isFinite))return []
   const [x,y]=g.ft
   if(k==='1x2')return [x>y,x===y,x<y].map(v=>v?1:-1)
   if(k==='dc')return [x>=y,x!==y,y>=x].map(v=>v?1:-1)
   const diff=k==='ha'?x-y:k==='ah'?x-y+line:x+y-line
   return [diff,-diff]
 }
 function chips(g,k,r,focus){
   const {v,line}=values(r,k,g.sport),labels=heads(k,g),delta=grades(g,k,line)
   return '<span class="rm-chips">'+v.map((n,i)=>{
     const score=n==null?null:delta[i],status=result(score)
     const cls=status?(score===.25?'rm-win rm-half':score===-.25?'rm-lose rm-half':score>0?'rm-win':score<0?'rm-lose':'rm-push'):''
     const marker=focus&&k!=='ou'&&k!=='dc'&&focus===(i===0?g.home:i===v.length-1?g.away:'')?' rm-focus':''
     const mid=i===1&&line!=null?'<span class="rm-line">'+(k==='ah'?signed(line):line)+'</span>':''
     return mid+'<span class="rm-quote '+cls+marker+'" title="'+status+'"><span>'+labels[i]+'</span>'+(n==null?'—':decimal(n))+(Math.abs(score)===.25?'½':'')+'<span class="rm-sr">'+status+'</span></span>'
   }).join('')+'</span>'
 }
 const legend='<div class="rm-legend"><span class="rm-win">ชนะราคา</span><span class="rm-lose">แพ้ราคา</span><span class="rm-push">เสมอ / คืนทุน</span><span>½ ได้หรือเสียครึ่ง</span></div>'
 const storageKey='rallybook.public.odds.v1'
 function read(){
   try{
     const raw=JSON.parse(localStorage.getItem(storageKey)||'[]')
     if(Array.isArray(raw))return raw.filter(p=>p?.g?.id&&p.r?.b&&Object.hasOwn(phases,p.r.p)&&markets(p.g.sport).includes(p.k)&&values(p.r,p.k,p.g.sport))
   }catch{}
   return []
 }
 let saved=read()
 const marked=key=>saved.some(p=>keyOf(p.g,p.k,p.r)===key)
 function pin(g,k,r){
   const key=keyOf(g,k,r),on=marked(key),title=on?'ยกเลิกการบันทึกราคา':'บันทึกราคาในอุปกรณ์นี้'
   return `<button class="rm-pin" type="button" data-rm-pin="${attr({g,k,r})}" aria-label="${title}" title="${title}" aria-pressed="${on}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4Z"/></svg></button>`
 }
 const button=(a,label)=>`<button type="button" data-rm-do="${a}">${label}</button>`
 const exportsUI=()=>typeof window.saveRows==='function'?button('csv','CSV')+button('xlsx','Excel'):''
 function select(key,title,pairs,value=''){
   return `<label>${title}<select data-rm-field="${key}">${pairs.map(([k,t])=>`<option value="${escape(k)}" ${k===value?'selected':''}>${escape(t)}</option>`).join('')}</select></label>`
 }
 const bookList=rs=>[['','ทุกแหล่งราคา'],...[...new Set(rs.map(r=>r.b))].map(b=>[b,book(b)])]
 const stageList=[['','ทุกช่วงราคา'],...['0','pre','now','live','1'].map(p=>[p,phases[p]])]
 const sortByTime=(a,b)=>(stamp(a.at)??Infinity)-(stamp(b.at)??Infinity)||['0','pre','now','live','1'].indexOf(a.p)-['0','pre','now','live','1'].indexOf(b.p)
 function chart(g,rows,k){
   const dated=rows.filter(r=>r.at)
   if(!dated.length)return '<p class="rm-muted">ไม่มีเวลาบันทึกสำหรับสร้างกราฟ</p>'
   const series=dated.map(r=>values(r,k,g.sport)),labels=heads(k,g)
   const prices=series.flatMap(d=>d.v).filter(price)
   const lo=Math.min(...prices),hi=Math.max(...prices)
   const x=i=>dated.length===1?235:10+450*i/(dated.length-1)
   const y=n=>hi===lo?56:9+94*(hi-n)/(hi-lo)
   const traces=labels.map((label,j)=>{
     let path='',dots=''
     series.forEach(({v,line},i)=>{
       const n=v[j]
       if(n==null)return
       const link=i>0&&series[i-1].v[j]!=null&&series[i-1].line===line&&stamp(dated[i-1].at)!==stamp(dated[i].at)
       path+=(link?'L':'M')+x(i)+' '+y(n)+' '
       dots+=`<circle cx="${x(i)}" cy="${y(n)}" r="3.5"><title>${escape(moment(dated[i].at))} · ${label} ${decimal(n)}</title></circle>`
     })
     return `<g class="rm-c${j}"><path d="${path}"/>${dots}</g>`
   }).join('')
   const simultaneous=dated.every(r=>stamp(r.at)===stamp(dated[0].at))
   const caption=dated.length===1?'มีเวลาบันทึกชุดเดียว':simultaneous?'บันทึกพร้อมกัน · แยกตามช่วงราคา':'เรียงตามเวลาบันทึก · ระยะห่างแต่ละชุดเท่ากัน'
   return `<figure class="rm-chart"><figcaption>กราฟราคา · ${escape(book(dated[0].b))}</figcaption>
     <div>${labels.map((l,i)=>`<span class="rm-c${i}">● ${l}</span>`).join('')}<span>${decimal(lo)} – ${decimal(hi)}</span></div>
     <svg viewBox="0 0 470 112" role="img" aria-label="กราฟราคาแบบทศนิยม อ่านตัวเลขแต่ละชุดในตาราง"><path d="M8 9H462 M8 56H462 M8 103H462"/>${traces}</svg>
     <div>${[...new Set([dated[0],dated.at(-1)])].map(r=>'<span>'+escape(simultaneous?phases[r.p]:moment(r.at))+'</span>').join('')}</div>
     <p class="rm-muted">${caption}</p></figure>`
 }
 // Compare only like-for-like lines, with explicit observation times.
 function movements(g,k,rows){
   const lines=new Map()
   for(const r of rows){
    if(stamp(r.at)==null)continue
    const {line,v}=values(r,k,g.sport)
    const id=line??'–'
    if(!lines.has(id))lines.set(id,[])
    lines.get(id).push({v,at:r.at})
   }
   if(!lines.size)return ''
   const data=[]
   for(const [line,quotes] of lines){
    for(const [i,label] of heads(k,g).entries()){
     const points=quotes.filter(x=>price(x.v[i]))
     if(!points.length)continue
     const nums=points.map(x=>x.v[i]),first=nums[0],last=nums.at(-1)
     const delta=Number((last-first).toFixed(4))
     const direction=delta>0?'↑ +':delta<0?'↓ ':''
     const count=new Set(points.map(x=>stamp(x.at))).size
     data.push(`<tr><th>${label}${line==='–'?'':' '+signed(line)}</th><td>${decimal(first)}</td><td>${decimal(Math.min(...nums))}</td><td>${decimal(Math.max(...nums))}</td><td>${decimal(last)}</td><td>${count<2?'—':direction+delta.toFixed(2)}</td></tr>`)
    }
   }
   if(!data.length)return ''
   const timed=rows.filter(r=>r.at)
   return `<div class="rm-range"><small>${moment(timed[0].at)}${timed.length>1?' ถึง '+moment(timed.at(-1).at):''}</small>
    <div><table><thead><tr><th>ฝั่ง / เส้น</th><th>แรก</th><th>ต่ำสุด</th><th>สูงสุด</th><th>ล่าสุด</th><th>เปลี่ยน</th></tr></thead>
    <tbody>${data.join('')}</tbody></table></div></div>`
 }

 const panelModels=new WeakMap()
 function detail(d,k,b=''){
   const options=available(d)
   if(!options.length)return ''
   if(!options.includes(k))k=options[0]
   const {g,records}=d
   const pool=records.filter(r=>values(r,k,g.sport))
   const keys=bookList(pool)
   if(!keys.some(([v])=>v===b))b=''
   const groups=new Map()
   for(const r of pool.sort(sortByTime)){
     if(b&&r.b!==b)continue
     if(!groups.has(r.b))groups.set(r.b,[])
     groups.get(r.b).push(r)
   }
   const grouped=[...groups.values()].sort((x,y)=>y.filter(r=>r.at).length-x.filter(r=>r.at).length)
   return `<div class="rm-controls">${select('market','ตลาด',options.map(m=>[m,titles(m,g.sport)]),k)}${select('book','แหล่งราคา',keys,b)}</div>
     <p class="rm-muted">${note(k,g)}</p>${legend}
     ${chart(g,grouped[0],k)}
     <div class="rm-tools"><span>เวลาที่ระบบบันทึก (ไทย)</span>${exportsUI()}</div>
     ${grouped.map(rs=>`<section class="rm-group"><h4>${escape(book(rs[0].b))} <small>${rs.length} ชุด</small></h4>
       ${movements(g,k,rs)}
       ${rs.map(r=>`<div class="rm-row"><div>${phases[r.p]}${r.past?' · เก็บย้อนหลัง':''}<small>${moment(r.at)}</small></div>${chips(g,k,r)}${pin(g,k,r)}</div>`).join('')}</section>`).join('')}
     <p class="rm-muted">ราคาแรกที่มีอาจต่างจากราคาเปิดจริง เวลาบันทึกอาจต่างจากเวลาที่แหล่งราคาเผยแพร่</p><span class="rm-status" role="status"></span>`
 }
 function panel(d,k,b=''){
   const content=detail(d,k,b)
   return content?`<section class="rm rm-panel" data-rm-model="${attr(d)}"><h3>อัตราต่อรอง</h3><div class="rm-content">${content}</div></section>`:''
 }
 function preview(d,k,r,focus){
   const g=d.g
   return `<div class="rm rm-preview"><div class="rm-strip"><div><strong>${titles(k,g.sport)} · ${escape(book(r.b))}</strong>
     <small>${phases[r.p]} · ${moment(r.at)}</small></div>${chips(g,k,r,focus)}${pin(g,k,r)}
     <button type="button" data-rm-open="${attr([d,k,r.b])}" aria-expanded="false">เทียบราคา</button></div><span class="rm-status" role="status"></span><div class="rm-inset"></div></div>`
 }
 function history(g,details,focusTeam){
   const d=single(g,details),k=available(d)[0]
   return k?preview(d,k,pick(d,k),focusTeam):''
 }

 function download(items,format){
   const rows=[['กีฬา','รายการ','ฤดูกาล','วันที่แข่ง (ไทย)','ทีมแรก','ทีมที่สอง','ผลทีมแรก','ผลทีมที่สอง','ตลาด','แหล่งราคา','ช่วงราคา','เวลาบันทึก (ไทย)','เส้นราคา','ตัวเลือก','ราคาทศนิยม','ผลตามราคา','บันทึกในอุปกรณ์ (ไทย)']]
   for(const {g,k,r,when} of items){
     const {v,line}=values(r,k,g.sport),statuses=grades(g,k,line)
     v.forEach((price,i)=>{
       if(price==null)return
       rows.push([g.sport,g.code,g.season,g.date,g.home,g.away,g.ft?.[0],g.ft?.[1],titles(k,g.sport),book(r.b),
         phases[r.p],moment(r.at),line,heads(k,g)[i],price,result(statuses[i]),when?moment(when):''])
     })
   }
   if(rows.length>1)window.saveRows('Rallybook-prices-'+items[0].g.sport,rows,format)
 }
 const pages=new WeakMap()
 const gameURL=g=>'/sports-center.html?'+new URLSearchParams({sport:g.sport,day:g.date,game:g.id})
 const listing=(g,inner)=>{
   const value=(g.ft||g.live)?.join(' – ')||'VS'
   return `<article class="rm-card"><div class="rm-name"><div>${date(g.date)} · ${g.ft?'จบแล้ว':g.live?'สด':stamp(g.utc)!=null?timeFormat.format(new Date(g.utc)).slice(0,5)+' น.':'รอเวลา'}</div>
     <a href="${escape(gameURL(g))}">${escape(g.home)} <b>${escape(value)}</b> ${escape(g.away)}</a>
     <a class="rm-jump" href="${escape(gameURL(g))}">ดูการแข่งขัน ›</a></div>${inner}</article>`
 }
 function savedItem(p,match){
   const {g,k,r,when}=p
   const current=match&&match.g.home===g.home&&match.g.away===g.away&&match.g.date===g.date?match:null
   const updated=current&&pick(current,k,r.b)
   const changed=updated&&keyOf(g,k,r)!==keyOf(g,k,updated)
   const info=g.ft?g:current?.g||g
   return listing(info,`<div class="rm-strip"><div><strong>${titles(k,g.sport)} · ${escape(book(r.b))}</strong>
       <small>${phases[r.p]} · ${moment(r.at)}</small><small>เก็บไว้เมื่อ ${moment(when)}</small></div>
       ${chips(info,k,r)}${pin(g,k,r)}</div>
     ${changed?`<div class="rm-strip"><div>ราคาล่าสุดในชุดข้อมูล<small>${phases[updated.p]} · ${moment(updated.at)}</small></div>${chips(info,k,updated)}</div>`:''}
     ${updated?`<details class="rm-saved-expand"><summary>ดูประวัติราคานัดนี้</summary>${panel(current,k,r.b)}</details>`:''}`)
 }
 function page(container,games=[],detailsMap={},mode=''){
   const favorites=mode==='saved',s=games?.[0]?sportOf(games[0]):activeSport()
   const list=(games||[]).map(g=>single(g,detailsMap?.get?.(g.id)||detailsMap?.[g.id])).filter(d=>d.records.length)
   const lookup=new Map(list.map(d=>[d.g.id,d]))
   const cache=()=>saved.filter(p=>p.g.sport===s)
   const included=favorites?cache().map(p=>p.r):list.flatMap(m=>m.records)
   const allowed=markets(s).filter(k=>favorites?cache().some(p=>p.k===k):included.some(r=>values(r,k,s)))
   const options=allowed.map(k=>[k,titles(k,s)])
   if(favorites)options.unshift(['','ทุกตลาด'])
   const title=favorites?'ราคาที่บันทึกไว้':'ศูนย์อัตราต่อรอง'
   const subtitle=favorites?'จัดเก็บในเบราว์เซอร์นี้เท่านั้น · เลือกไอคอนที่คั่นเพื่อยกเลิกการบันทึก':'แสดงหนึ่งชุดราคาต่อนัด · เลือกแหล่งราคาและช่วงเวลาหรือกดเทียบราคาเพื่อดูทุกชุด'
   const filters=allowed.length?`<div class="rm-controls">
     ${select('market','ตลาด',options,options[0][0])}${select('book','แหล่งราคา',bookList(included))}
     ${select('phase','ช่วงราคา',stageList)}
     ${favorites?'':select('volume','ประวัติราคา',[['','ทั้งหมด'],['dated','มีวันเวลาบันทึก'],['moves','มีมากกว่าหนึ่งเวลา']])}
     ${favorites?'':select('status','การแข่งขัน',[['','ทั้งหมด'],['future','ยังไม่จบ'],['live','กำลังแข่ง'],['done','จบแล้ว']])}
     <label>ค้นหาทีม<input type="search" data-rm-field="team" placeholder="ชื่อทีม"></label>
     <label>วันแข่ง (ไทย)<input type="date" data-rm-field="day"></label></div>`:''
   container.innerHTML=`<section class="rm rm-page"><div class="rm-center"><h2>${title}</h2><p class="rm-muted">${subtitle}</p>
     ${filters}${allowed.length?legend:''}<span class="rm-status" role="status"></span></div><div class="rm-results"></div></section>`
   const el=container.querySelector('.rm-page'),out=el.querySelector('.rm-results')
   let limit=24,exported=[],allData=()=>[]
   const field=k=>el.querySelector('.rm-center [data-rm-field="'+k+'"]')?.value||''
   function render(reset=false){
     if(reset)limit=24
     const k=field('market'),b=field('book'),phase=field('phase'),state=field('status'),day=field('day'),team=field('team').trim().toLowerCase()
     const fits=g=>(!day||g.date===day)&&(!team||(g.home+' '+g.away).toLowerCase().includes(team))&&
       (!state||(state==='done'?g.ft:state==='live'?g.live:!g.ft))
     let found,content
     if(favorites){
       found=cache().filter(p=>(!k||k===p.k)&&(!b||b===p.r.b)&&(!phase||phase===p.r.p)&&fits(p.g))
       exported=found
       content=found.slice(0,limit).map(p=>savedItem(p,lookup.get(p.g.id))).join('')
     }else{
       found=k?list.filter(d=>fits(d.g)).map(d=>({d,r:pick(d,k,b,phase)})).filter(x=>x.r):[]
       const status=g=>g.live?0:g.ft?2:1
       found.sort(({d:{g:a}},{d:{g:b}})=>status(a)-status(b)||(a.ft?-1:1)*String(a.utc||a.date).localeCompare(String(b.utc||b.date)))
       const observations=d=>d.records.filter(r=>(!b||r.b===b)&&(!phase||r.p===phase)&&values(r,k,d.g.sport))
       if(field('volume'))found=found.filter(({d})=>{
         const byBook=new Map()
         for(const r of observations(d)){
           if(!r.at)continue
           if(!byBook.has(r.b))byBook.set(r.b,new Set())
           byBook.get(r.b).add(stamp(r.at))
         }
         return [...byBook.values()].some(group=>group.size>=(field('volume')==='moves'?2:1))
       })
       exported=found.map(({d,r})=>({g:d.g,k,r}))
       allData=()=>found.flatMap(({d})=>observations(d).map(r=>({g:d.g,k,r})))
       content=found.slice(0,limit).map(({d,r})=>listing(d.g,preview(d,k,r))).join('')
     }
     const empty=favorites&&!cache().length?'ยังไม่มีราคาที่บันทึกสำหรับกีฬานี้':!allowed.length?'ยังไม่มีราคาจากแหล่งข้อมูลฟรีในฤดูกาลนี้':'ไม่พบราคาตามตัวกรองที่เลือก'
     out.innerHTML=`<div class="rm-tools"><span aria-live="polite">${found.length} ${favorites?'ชุดราคา':'นัด'} · ราคาทศนิยม</span>${found.length?exportsUI()+(!favorites?button('timeline','CSV ทุกเวลา'):''):''}</div>
       ${content||'<div class="rm-empty">'+empty+'</div>'}
       ${found.length>limit?button('more','แสดงเพิ่ม · เหลือ '+(found.length-limit)+' รายการ'):''}`
   }
   pages.set(el,{render,more:()=>{limit+=24;render()},exported:()=>exported,allData:()=>allData(),favorites})
   render()
 }
 const stateOf=box=>{
   if(!panelModels.has(box))panelModels.set(box,JSON.parse(box.dataset.rmModel))
   return panelModels.get(box)
 }
 function controlsChanged(e){
   const input=e.target
   if(!input.matches?.('[data-rm-field]'))return
   if(input.type==='search'?e.type!=='input':e.type!=='change')return
   const box=input.closest('.rm-panel')
   if(!box)return pages.get(input.closest('.rm-page'))?.render(true)
   const d=stateOf(box),k=box.querySelector('[data-rm-field="market"]').value
   const b=box.querySelector('[data-rm-field="book"]').value
   box.querySelector('.rm-content').innerHTML=detail(d,k,b)
   box.querySelector('[data-rm-field="'+input.dataset.rmField+'"]').focus({preventScroll:true})
 }
 function message(button,text){
   const el=button.closest('.rm-panel,.rm-page,.rm-preview')?.querySelector('.rm-status')
   if(el){el.textContent=text;setTimeout(()=>{if(el.textContent===text)el.textContent=''},2600)}
 }
 function refreshPins(){
   for(const btn of document.querySelectorAll('[data-rm-pin]')){
     const {g,k,r}=JSON.parse(btn.dataset.rmPin),pressed=marked(keyOf(g,k,r))
     btn.setAttribute('aria-pressed',String(pressed))
     btn.title=pressed?'ยกเลิกการบันทึกราคา':'บันทึกราคาในอุปกรณ์นี้'
     btn.setAttribute('aria-label',btn.title)
   }
   for(const el of document.querySelectorAll('.rm-page')){
     const controller=pages.get(el)
     if(controller?.favorites)controller.render()
   }
 }
 function toggle(btn){
   const p=JSON.parse(btn.dataset.rmPin),key=keyOf(p.g,p.k,p.r)
   saved=read()
   const on=marked(key)
   const next=on?saved.filter(x=>keyOf(x.g,x.k,x.r)!==key):[{...p,when:new Date().toISOString()},...saved]
   try{localStorage.setItem(storageKey,JSON.stringify(next))}
   catch{return message(btn,'บันทึกไม่ได้ โปรดตรวจพื้นที่เก็บข้อมูลของเบราว์เซอร์')}
   saved=next
   message(btn,on?'ยกเลิกการบันทึกแล้ว':'บันทึกในอุปกรณ์นี้แล้ว')
   refreshPins()
 }
 document.addEventListener('change',controlsChanged)
 document.addEventListener('input',controlsChanged)
 document.addEventListener('click',event=>{
   const btn=event.target.closest('[data-rm-do],[data-rm-open],[data-rm-pin]')
   if(!btn)return
   if(btn.dataset.rmPin)return toggle(btn)
   if(btn.dataset.rmOpen){
     const [d,k,b]=JSON.parse(btn.dataset.rmOpen)
     const inset=btn.closest('.rm-preview').querySelector('.rm-inset')
     const opened=btn.getAttribute('aria-expanded')==='true'
     btn.setAttribute('aria-expanded',String(!opened))
     btn.textContent=opened?'เทียบราคา':'ซ่อนราคา'
     inset.innerHTML=opened?'':panel(d,k,b)
     return
   }
   const action=btn.dataset.rmDo,controller=pages.get(btn.closest('.rm-page'))
   if(action==='more')return controller?.more()
   if(action==='timeline'){
    try{return download(controller.allData(),'csv')}catch{return message(btn,'ส่งออกไม่ได้ โปรดลองเลือกช่วงหรือทีมที่ต้องการ')}
   }
   if(action!=='csv'&&action!=='xlsx')return
   const box=btn.closest('.rm-panel')
   try{
     if(!box)return download(controller.exported(),action)
     const {g,records}=stateOf(box),k=box.querySelector('[data-rm-field="market"]').value
     const b=box.querySelector('[data-rm-field="book"]').value
     const list=records.filter(r=>(!b||r.b===b)&&values(r,k,g.sport)).sort(sortByTime)
     download(list.map(r=>({g,k,r})),action)
   }catch{message(btn,'สร้างไฟล์ไม่สำเร็จ กรุณาลองใหม่')}
 })
 window.addEventListener('storage',e=>{if(e.key===storageKey||e.key===null){saved=read();refreshPins()}})
 window.markets={
   history,match:(g,d)=>panel(single(g,d)),page,
   books:labels=>{for(const [k,v] of Object.entries(labels||{}))if(typeof v==='string')books.set(k,v)}
 }
})()
