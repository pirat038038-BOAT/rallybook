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
   const sides=g.neutral||g.unverifiedSides?['A','B']:['เหย้า','เยือน']
   if(k==='1x2')return ['1','X','2']
   if(k==='dc')return ['1X','12','X2']
   return k==='ou'?['สูง','ต่ำ']:sides
 }
 const note=(k,g)=>({
   '1x2':'1 ทีมแรกชนะ · X เสมอ · 2 ทีมที่สองชนะ ใน 90 นาทีรวมทดเวลา',
   dc:'1X ทีมแรกไม่แพ้ · 12 มีผู้ชนะ · X2 ทีมที่สองไม่แพ้ ในเวลาปกติ',
   ha:g.sport==='FB'?'ใช้เฉพาะแฮนดิแคป 0 ที่มีราคาจริง เสมอคืนทุน':['VB','BV'].includes(g.sport)?'ผู้ชนะตามจำนวนเซต':g.sport==='TT'?'ผู้ชนะตามจำนวนเกม':'ผู้ชนะเมื่อจบการแข่งขัน',
   ah:'แต้มต่อของทีมแรก บวกกับผลต่างสกอร์'+(['BV','VB'].includes(g.sport)?'เป็นเซต':''),
   ou:'เทียบผลรวม'+({FB:'ประตูใน 90 นาที',BB:'แต้มรวมต่อเวลา',VB:'เซต',BV:'เซต',TT:'เกม',BS:'รัน',IH:'ประตู',AF:'แต้ม'})[g.sport]+' กับเส้นสูง / ต่ำ'
 })[k]
 const dateFormat=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'})
 const timeFormat=new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
 const stamp=t=>{
   if(typeof t!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/.test(t))return null
   if(+t.slice(8,10)>28&&new Date(t.slice(0,10)+'T00:00Z').getUTCDate()!==+t.slice(8,10))return null
   const ms=Date.parse(t)
   if(!Number.isFinite(ms))return null
   // A source may supply microseconds. Do not round a later quote down to a cutoff.
   const tail=/\.\d{3}(\d+)/.exec(t)?.[1]
   return tail&&/[1-9]/.test(tail)?ms+Math.max(.00025,Math.min(.99975,Number('0.'+tail))):ms
 }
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
   home:m.home,away:m.away,neutral:!!m.neutral,unverifiedSides:!!m.unverifiedSides,ft:m.ft,live:m.live
 })
 const single=(g,details)=>{
   const d=details||g,records=[]
   function add(p,at,quotes,past=false) {
     p=String(p)
     if(!Object.hasOwn(phases,p)||p==='1'&&!g.ft||stamp(at)>Date.now())return
     for(const [b,v] of Object.entries(quotes||{})){
       if(Array.isArray(v)||Array.isArray(v?.dc))records.push({p,at:stamp(at)==null?null:at,b,v,past})
     }
   }
   const data={'0':d.odds?.[0],'1':d.odds?.[1],now:!g.ft&&d.currentOdds,pre:d.markets?.pre,live:d.markets?.live}
   for(const [phase,sheet] of Object.entries(data))add(phase,d.priceTimes?.[phase],sheet)
   for(const r of d.priceTrail||[])add(r.phase,r.at,r.quotes,true)
   const seen=new Set()
   return {g:publicGame(!g.sport&&d.sport?{...g,sport:d.sport}:g),records:records.filter(r=>{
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
 // Keep observed pairs in fixture order. The chart can reverse them for an
 // away team. A market aggregate or two separate snapshots are never a pair.
 const pregamePairs=new WeakSet()
 function pairs(game,joinedDetails){
   if(!game)return []
   const d=joinedDetails||game
   if(['id','home','away','date','sport'].some(k=>game[k]!=null&&d[k]!=null&&game[k]!==d[k]))return []
   const s=game.sport||d.sport||sportOf(game),kick=stamp(game.utc||d.utc),now=Date.now()
   if(!['FB','BB','VB','BV','BS','IH','AF','TT'].includes(s))return []
   const unique=new Map()
   function collect(phase,at,quotes){
     phase=String(phase)
     if(!['0','1','pre','now'].includes(phase)||!quotes||phase==='1'&&!(game.ft||d.ft))return
     const t=stamp(at),before=t!=null&&kick!=null&&t<kick
     if(t!=null&&t>now)return
     // Official opening and closing sheets may be retrieved after the event.
     // Their retrieval time is retained but never passed off as a pregame check.
     if((phase==='now'||phase==='pre')&&!before)return
     for(const [b,v] of Object.entries(quotes)){
       if(!Array.isArray(v)||!b.trim()||/^(?:avg|average|max|min|unknown|null|none|undefined|n\/a|ไม่ระบุ.*)$/i.test(b.trim()))continue
       function add(market,home,away,line=null){
         if(!price(home)||!price(away))return
         const key=JSON.stringify([b,phase,t,market,line])
         if(unique.has(key)){
           const old=unique.get(key)
           if(old&&(old.home!==home||old.away!==away))unique.set(key,null)
           return
         }
         const row={market,book:b,label:book(b),phase,at:t==null?null:at,line,home,away}
         if(before)pregamePairs.add(row)
         unique.set(key,row)
       }
       if(s==='FB'){
         if(price(v[1]))add('1x2',v[0],v[2])
         if(v[3]===0)add('ha',v[4],v[5],0)
       }else if(v[1]==null)add('ha',v[0],v[2])
       if(Number.isFinite(v[3]))add('ah',v[4],v[5],v[3])
     }
   }
   for(const phase of ['0','1'])collect(phase,d.priceTimes?.[phase],d.odds?.[phase])
   collect('now',d.priceTimes?.now,d.currentOdds)
   collect('pre',d.priceTimes?.pre,d.markets?.pre)
   if(Array.isArray(d.priceTrail))for(const q of d.priceTrail){
     if(q&&q.sameBookmaker!==false&&q.identityVerified!==false&&!q.conflict&&q.stage!=='inplay'&&
        !q.inPlay&&(!q.period||q.period==='match'))collect(q.phase,q.at,q.quotes)
   }
   return [...unique.values()].filter(Boolean)
 }
 const preferredBooks=['B365','DK','PS','1XB','BFE']
 function compareBooks(a,b){
   const i=preferredBooks.indexOf(a),j=preferredBooks.indexOf(b)
   return (i<0?100:i)-(j<0?100:j)||(a<b?-1:a>b?1:0)
 }
 // Pick the requested phase first. Resolve ties deterministically across games,
 // including alternative handicaps offered at the very same check.
 function pairAt(rows,market,book='',mode='best'){
   if(!Array.isArray(rows)||!['best','first','close','timed'].includes(mode))return null
   let selected=null,priority=Infinity,when=Infinity
   for(const row of rows){
     if(!row||row.market!==market||book&&row.book!==book)continue
     const phase=row.phase
     if(mode==='close'&&phase!=='1'||mode==='timed'&&!pregamePairs.has(row))continue
     const rank=mode==='timed'?0:mode==='first'?(phase==='0'?0:phase==='1'?2:1):(phase==='1'?0:phase==='0'?2:1)
     if(rank>priority)continue
     const t=stamp(row.at)
     const time=t==null?Infinity:mode==='first'||phase==='0'&&mode!=='timed'?t:-t
     if(selected&&rank===priority){
       const order=compareBooks(row.book,selected.book)
       const gap=Math.abs(row.home-row.away)-Math.abs(selected.home-selected.away)
       const tie=order||gap||Math.abs(row.line)-Math.abs(selected.line)||row.line-selected.line
       if(time>when||time===when&&tie>=0)continue
     }
     priority=rank;when=time;selected=row
   }
   return selected
 }
 const available=d=>markets(d.g.sport).filter(k=>d.records.some(r=>values(r,k,d.g.sport)))
 const phaseRank=(p,done)=>(done?['1','pre','0','now','live']:['live','now','pre','0']).indexOf(p)
 function pick(d,k,b='',phase='',wantedLine){
   let chosen=null
   for(const r of d.records){
     if((b&&b!==r.b)||(phase&&phase!==r.p)||!values(r,k,d.g.sport))continue
     if(wantedLine!=null&&values(r,k,d.g.sport).line!==wantedLine)continue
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
     const mid=i===1&&k==='ou'&&line!=null?'<span class="rm-line">'+(line)+'</span>':''
     return mid+'<span class="rm-quote '+cls+marker+'" title="'+status+'"><span>'+labels[i]+(k==='ah'?' '+signed(i?-line:line):'')+'</span>'+(n==null?'—':decimal(n))+(Math.abs(score)===.25?'½':'')+'<span class="rm-sr">'+status+'</span></span>'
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
     data.push(`<tr><th>${label}${line==='–'?'':' '+(k==='ah'?signed(i?-line:line):line)}</th><td>${decimal(first)}</td><td>${decimal(Math.min(...nums))}</td><td>${decimal(Math.max(...nums))}</td><td>${decimal(last)}</td><td>${count<2?'—':direction+decimal(delta)}</td></tr>`)
    }
   }
   if(!data.length)return ''
   const timed=rows.filter(r=>r.at)
   return `<div class="rm-range"><small>${moment(timed[0].at)}${timed.length>1?' ถึง '+moment(timed.at(-1).at):''}</small>
    <div><table><thead><tr><th>ฝั่ง / เส้น</th><th>แรก</th><th>ต่ำสุด</th><th>สูงสุด</th><th>ล่าสุด</th><th>เปลี่ยน</th></tr></thead>
    <tbody>${data.join('')}</tbody></table></div></div>`
 }


 const panelModels=new WeakMap()
 const cutoffs=[[10080,'7 วัน'],[4320,'72 ชม.'],[2880,'48 ชม.'],[1440,'24 ชม.'],[720,'12 ชม.'],[360,'6 ชม.'],[60,'1 ชม.'],[30,'30 นาที'],[5,'5 นาที'],[0,'เริ่มแข่ง']]
 const lineFor=(line,k,i)=>k==='ah'&&i===1?-line:line
 const lineName=(k,line,g)=>k==='ah'?heads(k,g).map((h,i)=>h+' '+signed(lineFor(line,k,i))).join(' / '):String(line)
 const lineKey=(r,k,g)=>String(values(r,k,g.sport).line??'')
 const asISO=t=>new Date(Math.floor(t)).toISOString()
 const duration=ms=>{
   const m=Math.floor(ms/60000)
   if(ms===0)return 'ตรงเวลา'
   if(m===0)return ms<1000?'< 1 วินาที':Math.floor(ms/1000)+' วินาที'
   return (m>=1440?Math.floor(m/1440)+' วัน ':'')+(m>=60?Math.floor(m%1440/60)+' ชม. ':'')+(m%60?m%60+' นาที':'')
 }
 const signedDelta=n=>n===0?'0.00':(n>0?'↑ +':'↓ ')+decimal(n)
 const timedPre=(r,kick,now)=>r.p!=='live'&&kick!=null&&r.at!=null&&stamp(r.at)!=null&&stamp(r.at)<=Math.min(kick,now)
 // Never merge different providers, lines, market periods or observation times.
 function selection(d,k,b='',line=''){
   const {g,records}=d,options=available(d)
   if(!options.includes(k))k=options[0]
   const kick=stamp(g.utc),now=Date.now(),groups=new Map()
   for(const r of records){
     if(!values(r,k,g.sport))continue
     if(!groups.has(r.b))groups.set(r.b,new Map())
     const byLine=groups.get(r.b),id=lineKey(r,k,g)
     if(!byLine.has(id))byLine.set(id,{b:r.b,line:id,rows:[],times:new Set(),dated:0})
     const item=byLine.get(id)
     item.rows.push(r)
     if(timedPre(r,kick,now))item.times.add(stamp(r.at))
     if(r.at)item.dated++
   }
   const compare=(a,b)=>b.times.size-a.times.size||b.dated-a.dated||b.rows.length-a.rows.length
   const choices=[...groups.values()].flatMap(x=>[...x.values()]).sort(compare)
   if(!choices.length)return
   if(!groups.has(b))b=choices[0].b
   const lines=choices.filter(c=>c.b===b)
   const selected=lines.find(c=>c.line===line)||lines[0]
   const rows=selected.rows.sort(sortByTime)
   const books=[...groups.keys()].map(id=>[id,book(id)])
   return {g,k,b,options,books,lines,line:selected.line,rows,kick,now}
 }
 function timeline(rows,k,g){
   const observed=[]
   for(const r of rows){
     const at=stamp(r.at),prev=observed.at(-1),v=values(r,k,g.sport).v
     if(prev?.at===at){
       if(v.some((n,i)=>n!==prev.v[i]))prev.conflict=true
     }else observed.push({r,at,v})
   }
   return observed
 }
 function checkpoints({g,k,rows,kick,now}){
   if(kick==null)return []
   const observed=timeline(rows.filter(r=>timedPre(r,kick,now)),k,g)
   let index=0,prior
   return cutoffs.map(([minutes,label])=>{
     const target=kick-minutes*60000
     if(target>now)return {target,label,reason:'ยังไม่ถึงเวลา'}
     while(index<observed.length&&observed[index].at<=target)index++
     const src=observed[index-1]
     if(!src||src.conflict){
       prior=null
       return {target,label,reason:src?'ข้อมูลขัดแย้ง':'ไม่มีราคาก่อนเวลานี้'}
     }
     const delta=src.v.map((v,i)=>price(v)&&price(prior?.v[i])?Number((v-prior.v[i]).toFixed(4)):null)
     const same=src===prior
     prior=src
     return {label,target,...src,age:target-src.at,same,delta}
   })
 }
 function checkpointTable(ctx){
   const {g,k,kick,line}=ctx
   if(kick==null)return '<p class="rm-empty">ยังไม่มีเวลาเริ่มแข่งที่ยืนยันได้ จึงเทียบราคาตามช่วงเวลาไม่ได้</p>'
   const labels=heads(k,g),ticks=checkpoints(ctx),graded=grades(g,k,line===''?undefined:Number(line))
   const header=labels.map((l,i)=>'<th scope="col">'+l+(k==='ah'?' '+signed(lineFor(Number(line),k,i)):'')+'</th>').join('')
   const rows=ticks.map(t=>{
     const start='<tr><th scope="row">'+t.label+'<small>'+moment(asISO(t.target))+'</small></th>'
     if(t.reason)return start+'<td colspan="'+(labels.length+1)+'" class="rm-absent">'+t.reason+'</td></tr>'
     const cells=t.v.map((n,i)=>{
       const delta=t.delta[i]
       const score=price(n)?graded[i]:null,status=result(score)
       const cls=status?score>0?'rm-win':score<0?'rm-lose':'rm-push':''
       const amount=price(n)?'<span class="rm-point '+cls+'" title="'+status+'">'+decimal(n)+(Math.abs(score)===.25?'½':'')+'<span class="rm-sr">'+status+'</span></span>':'—'
       return '<td>'+amount+(delta==null||t.same?'':'<small class="'+(delta>0?'rm-up':delta<0?'rm-down':'')+'">'+signedDelta(delta)+'</small>')+'</td>'
     }).join('')
     return start+cells+'<td><time datetime="'+escape(t.r.at)+'">'+moment(t.r.at)+'</time><small class="'+(t.age>=3600000?'rm-stale':'')+'">'+(t.same?'ชุดเดิม · ':'')+(t.age>0?'ก่อนจุดเทียบ ':'')+escape(duration(t.age))+'</small></td></tr>'
   }).join('')
   return '<p class="rm-muted">เวลาไทย · ใช้ราคาล่าสุดที่บันทึกไว้ไม่เกินแต่ละจุดเทียบ ลูกศรแสดงส่วนต่างจากแถวก่อนหน้า</p>'+
     '<div class="rm-scroll" role="region" tabindex="0" aria-label="ตารางเปรียบเทียบราคาก่อนแข่ง"><table class="rm-checks"><thead><tr><th scope="col">ก่อนแข่ง</th>'+header+'<th scope="col">บันทึกจริง · เวลาไทย</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
     '<p class="rm-muted">ชุดเดิมใช้บันทึกเดียวกับแถวก่อนหน้า ราคาจริงอาจเปลี่ยนไปแล้ว · สีส้มหมายถึงบันทึกก่อนจุดเทียบอย่างน้อย 1 ชั่วโมง</p>'
 }
 function checkpointFile(ctx,format){
   const {g,k,b,line}=ctx
   const data=[['กีฬา','รายการ','ฤดูกาล','ทีมแรก','ทีมที่สอง','เริ่มแข่ง ISO','ตลาด','แหล่งราคา','ก่อนเริ่มแข่ง','จุดเทียบ (ไทย)','จุดเทียบ ISO','ช่วงราคา','บันทึก (ไทย)','เวลาบันทึก ISO','อายุราคา (วินาที)','ตัวเลือก','เส้นของตัวเลือก','ราคา','ส่วนต่างจากจุดก่อนหน้า','หมายเหตุ']]
   for(const t of checkpoints(ctx)){
     heads(k,g).forEach((label,i)=>{
       const n=t.v?.[i]
       data.push([g.sport,g.code,g.season,g.home,g.away,g.utc,titles(k,g.sport),book(b),t.label,moment(asISO(t.target)),asISO(t.target),t.r?phases[t.r.p]:'',t.r?moment(t.r.at):'',t.r?.at||'',t.age==null?'':Number((t.age/1000).toFixed(6)),label,line===''?'':lineFor(Number(line),k,i),n??'',t.same?'':t.delta?.[i]??'',t.reason||(!price(n)?'ไม่มีราคาฝั่งนี้':t.same?'ชุดเดิม':'')])
     })
   }
   if(data.length>1)window.saveRows('Rallybook-before-'+g.sport,data,format)
 }
 function detail(d,k,b='',line='',mode='',page=0){
   const ctx=selection(d,k,b,line)
   if(!ctx)return ''
   const {g,options,books,lines,rows,kick}=ctx
   ;({k,b,line}=ctx)
   const timed=rows.filter(r=>r.at&&stamp(r.at)<=ctx.now)
   const before=timed.filter(r=>timedPre(r,kick,ctx.now))
   const live=timed.filter(r=>r.p==='live'&&(kick==null||stamp(r.at)>=kick))
   const views=[['check','เทียบก่อนแข่ง'],['graph','กราฟก่อนแข่ง'],...(live.length?[['inplay','ราคาสด']]:[]),['history','ประวัติราคา']]
   if(!views.some(([key])=>key===mode))mode=before.length?'check':'history'
   const controls=select('market','ตลาด',options.map(m=>[m,titles(m,g.sport)]),k)+select('book','แหล่งราคา',books,b)+
     (line!==''?select('line','เส้นราคา',lines.map(l=>[l.line,lineName(k,Number(l.line),g)]),line):'')
   const tabs=views.map(([key,name])=>'<button type="button" data-rm-do="view" data-rm-view="'+key+'" aria-pressed="'+(key===mode)+'">'+name+'</button>').join('')
   let content='',info='',files=exportsUI()
   if(mode==='check'){
     content=checkpointTable(ctx)
     info=kick==null?'ไม่มีเวลาเริ่มแข่ง':'เริ่มแข่ง '+moment(g.utc)+' น.'
     if(kick==null)files=''
   }else if(mode==='history'){
     const ordered=[...timed].reverse().concat(rows.filter(r=>!r.at)),size=20
     const pages=Math.max(1,Math.ceil(ordered.length/size))
     page=Math.max(0,Math.min(page,pages-1))
     info=ordered.length+' ชุด · ล่าสุดก่อน · เวลาไทย'
     const pager=pages===1?'':'<div class="rm-nav">'+(page?button('prev','ก่อนหน้า'):'')+'<span>หน้า '+(page+1)+' / '+pages+'</span>'+(page+1<pages?button('next','ถัดไป'):'')+'</div>'
     content='<section class="rm-group"><h4>'+escape(book(b))+' <small>'+titles(k,g.sport)+'</small></h4>'+
       ordered.slice(page*size,(page+1)*size).map(r=>'<div class="rm-row"><div>'+phases[r.p]+'<small>'+moment(r.at)+'</small></div>'+chips(g,k,r)+pin(g,k,r)+'</div>').join('')+'</section>'+pager
   }else{
     const points=timeline(mode==='graph'?before:live,k,g).filter(t=>!t.conflict).map(t=>t.r)
     info=points.length+' ชุด · เวลาไทย'
     content=points.length?chart(g,points,k)+movements(g,k,points):'<p class="rm-empty">ยังไม่มีบันทึกพร้อมเวลาในช่วงนี้</p>'
     if(!points.length)files=''
   }
   const latest=mode==='history'?null:timeline(mode==='inplay'?live:before,k,g).at(-1)
   const highlight=latest&&!latest.conflict?'<div class="rm-row rm-latest"><div>'+(mode==='inplay'?'ล่าสุดระหว่างแข่ง':'ล่าสุดก่อนแข่ง')+'<small>'+moment(latest.r.at)+'</small></div>'+chips(g,k,latest.r)+pin(g,k,latest.r)+'</div>':''
   return '<div class="rm-controls">'+controls+'</div><p class="rm-muted">'+note(k,g)+'</p>'+
     '<div class="rm-tabs" role="group" aria-label="มุมมองราคา" data-rm-index="'+page+'">'+tabs+'</div>'+highlight+
     '<div class="rm-tools"><span>'+info+'</span>'+files+'</div>'+content+(g.ft?legend:'')+
     '<p class="rm-muted">เวลาเป็นเวลาที่ตรวจพบราคา ราคาแรกที่บันทึกได้อาจต่างจากราคาเปิดจริง</p><span class="rm-status" role="status"></span>'
 }
 function panel(d,k,b='',line=''){
   const content=detail(d,k,b,line)
   return content?`<section class="rm rm-panel" data-rm-model="${attr(d)}"><h3>อัตราต่อรอง</h3><div class="rm-content">${content}</div></section>`:''
 }
 function preview(d,k,r,focus){
   const g=d.g
   return `<div class="rm rm-preview"><div class="rm-strip"><div><strong>${titles(k,g.sport)} · ${escape(book(r.b))}</strong>
     <small>${phases[r.p]} · ${moment(r.at)}</small></div>${chips(g,k,r,focus)}${pin(g,k,r)}
     <button type="button" data-rm-open="${attr([d,k,r.b,lineKey(r,k,g)])}" aria-expanded="false">เทียบราคา</button></div><span class="rm-status" role="status"></span><div class="rm-inset"></div></div>`
 }
 function history(g,details,focusTeam){
   const d=single(g,details),k=available(d)[0]
   return k?preview(d,k,pick(d,k),focusTeam):''
 }

 function download(items,format){
   const rows=[['กีฬา','รายการ','ฤดูกาล','วันที่แข่ง (ไทย)','ทีมแรก','ทีมที่สอง','ผลทีมแรก','ผลทีมที่สอง','ตลาด','แหล่งราคา','ช่วงราคา','เวลาบันทึก (ไทย)','เส้นราคา','ตัวเลือก','ราคาทศนิยม','ผลตามราคา','บันทึกในอุปกรณ์ (ไทย)','เริ่มแข่ง ISO','เวลาบันทึก ISO','บันทึกในอุปกรณ์ ISO']]
   for(const {g,k,r,when} of items){
     const {v,line}=values(r,k,g.sport),statuses=grades(g,k,line)
     v.forEach((price,i)=>{
       if(price==null)return
       rows.push([g.sport,g.code,g.season,g.date,g.home,g.away,g.ft?.[0],g.ft?.[1],titles(k,g.sport),book(r.b),
         phases[r.p],r.at?moment(r.at):'',lineFor(line,k,i),heads(k,g)[i],price,result(statuses[i]),when?moment(when):'',g.utc||'',r.at||'',when||''])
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
   const updated=current&&pick(current,k,r.b,'',values(r,k,g.sport).line)
   const changed=updated&&keyOf(g,k,r)!==keyOf(g,k,updated)
   const info=g.ft?g:current?.g||g
   return listing(info,`<div class="rm-strip"><div><strong>${titles(k,g.sport)} · ${escape(book(r.b))}</strong>
       <small>${phases[r.p]} · ${moment(r.at)}</small><small>เก็บไว้เมื่อ ${moment(when)}</small></div>
       ${chips(info,k,r)}${pin(g,k,r)}</div>
     ${changed?`<div class="rm-strip"><div>ราคาล่าสุดในชุดข้อมูล<small>${phases[updated.p]} · ${moment(updated.at)}</small></div>${chips(info,k,updated)}</div>`:''}
     ${updated?`<details class="rm-saved-expand"><summary>ดูประวัติราคานัดนี้</summary>${panel(current,k,r.b,lineKey(r,k,g))}</details>`:''}`)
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
           const series=JSON.stringify([r.b,lineKey(r,k,d.g),r.p==='live'])
           if(!byBook.has(series))byBook.set(series,new Set())
           byBook.get(series).add(stamp(r.at))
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

 const panelField=(box,k)=>box.querySelector('[data-rm-field="'+k+'"]')?.value||''
 const panelMode=box=>box.querySelector('[data-rm-view][aria-pressed="true"]')?.dataset.rmView
 function redraw(box,mode,page=0,field=''){
   const k=panelField(box,'market'),b=panelField(box,'book'),line=field==='market'?'':panelField(box,'line')
   box.querySelector('.rm-content').innerHTML=detail(stateOf(box),k,b,line,mode,page)
   const next=field?'[data-rm-field="'+field+'"]':'[data-rm-view][aria-pressed="true"]'
   box.querySelector(next)?.focus({preventScroll:true})
 }
 function controlsChanged(e){
   const input=e.target
   if(!input.matches?.('[data-rm-field]'))return
   if(input.type==='search'?e.type!=='input':e.type!=='change')return
   const box=input.closest('.rm-panel')
   if(!box)return pages.get(input.closest('.rm-page'))?.render(true)
   redraw(box,panelMode(box),0,input.dataset.rmField)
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
     const [d,k,b,line]=JSON.parse(btn.dataset.rmOpen)
     const inset=btn.closest('.rm-preview').querySelector('.rm-inset')
     const opened=btn.getAttribute('aria-expanded')==='true'
     btn.setAttribute('aria-expanded',String(!opened))
     btn.textContent=opened?'เทียบราคา':'ซ่อนราคา'
     inset.innerHTML=opened?'':panel(d,k,b,line)
     return
   }
   const action=btn.dataset.rmDo,controller=pages.get(btn.closest('.rm-page'))
   if(action==='more')return controller?.more()
   if(action==='timeline'){
    try{return download(controller.allData(),'csv')}catch{return message(btn,'ส่งออกไม่ได้ โปรดลองเลือกช่วงหรือทีมที่ต้องการ')}
   }
   const box=btn.closest('.rm-panel')
   if(action==='view')return redraw(box,btn.dataset.rmView)
   if(action==='prev'||action==='next'){
     const page=Number(box.querySelector('.rm-tabs').dataset.rmIndex)
     redraw(box,panelMode(box),page+(action==='next'?1:-1))
     box.querySelector('.rm-tools')?.scrollIntoView?.({block:'nearest'})
     return
   }
   if(action!=='csv'&&action!=='xlsx')return
   try{
     if(!box)return download(controller.exported(),action)
     const mode=panelMode(box),ctx=selection(stateOf(box),panelField(box,'market'),panelField(box,'book'),panelField(box,'line'))
     if(mode==='check')return checkpointFile(ctx,action)
     const {g,k,rows,kick,now}=ctx
     const list=mode==='history'?rows:timeline(rows.filter(r=>mode==='inplay'?r.at&&r.p==='live'&&(kick==null||stamp(r.at)>=kick):timedPre(r,kick,now)),k,g).filter(t=>!t.conflict).map(t=>t.r)
     download(list.map(r=>({g,k,r})),action)
   }catch{message(btn,'สร้างไฟล์ไม่สำเร็จ กรุณาลองใหม่')}
 })
 window.addEventListener('storage',e=>{if(e.key===storageKey||e.key===null){saved=read();refreshPins()}})
 window.markets={
   pairs,pairAt,history,match:(g,d)=>panel(single(g,d)),page,
   books:labels=>{for(const [k,v] of Object.entries(labels||{}))if(typeof v==='string')books.set(k,v)}
 }
})()
