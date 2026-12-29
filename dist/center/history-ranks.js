// Pre-match evidence belongs to the selected fixture, not today's position badge.
// All inputs are hydrated season rows. Never mutate a cached packet or index.
;(() => {
 'use strict'
 const dayMs=86400000, sides=['a','b'], fields=['rankA','rankB']
 const positive=x=>Number.isSafeInteger(x)&&x>0
 const validDay=x=>typeof x==='string'&&/^\d{4}-\d\d-\d\d$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().startsWith(x)
 const packets=new Map()
 async function load(path){
  const last=packets.get(path)
  if(last&&Date.now()-last.at<300000)return last.task
  const task=(async()=>{
   const res=await fetch('/api/data/'+path+'.json.gz',{cache:'no-cache',signal:AbortSignal.timeout(9000)})
   if(!res.ok)throw Error('Archive unavailable')
   const bytes=new Uint8Array(await res.arrayBuffer())
   const stream=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes
   return new Response(stream).json()
  })().catch(()=>{packets.delete(path);return null})
  packets.set(path,{at:Date.now(),task})
  return task
 }
 // Publication timestamps have day precision. Require a strictly earlier date
 // in both Bangkok and UTC, as in research-prematch.js.
 function cutoff(r){
  const t=Date.parse(r.start)
  return Number.isFinite(t)?new Date(Math.min(t,Date.parse(r.date))).toISOString().slice(0,10):r.date
 }
 function assign(r,entries){
  r.rankLabels=entries.map(v=>v?.label||'')
  r.rankScopes=entries.map(v=>v?.scope||'')
  r.rankSource=[...new Set(r.rankLabels.filter(Boolean))].join(' · ')
  fields.forEach((k,i)=>{if(entries[i])r[k]=entries[i].value;else delete r[k]})
 }
 const norm=v=>String(v||'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ')
 const complete=v=>v.split(' ').length>1&&!v.split(' ').some(w=>w.length<=1||w.endsWith('.'))
 function unique(map,name,value){
  if(name)map.set(name,map.has(name)&&map.get(name)!==value?null:value)
 }
 function playerId(id){
  const raw=String(id||'')
  const single=raw.match(/^(?:https:\/\/www\.tennisexplorer\.com\/)?player\/([a-z0-9_-]+)\/?$/i)
  if(single)return [single[1]]
  const pair=raw.match(/^doubles-team\/([a-z0-9_-]+)\/([a-z0-9_-]+)$/i)
  return pair&&pair[1]!==pair[2]?pair.slice(1):null
 }
 // Only one dated publication may supply a given player's rank. Do not
 // skip an issue if the player has no row, including positive-only issues.
 function tennisRank(doc,id,day){
  if(doc?.calendarVerified!==true||!Array.isArray(doc.publications)||!Array.isArray(doc.expected))return
  const latest=doc.publications.findLastIndex(p=>p[0]<day)
  const date=doc.publications[latest]?.[0]
  if(!validDay(date)||Date.parse(day)-Date.parse(date)>21*dayMs||
    doc.publications[latest-1]?.[0]===date||doc.expected.some(d=>d>date&&d<day))return
  // Native URLs are opaque keys in the private Rallybook archive, never fetched.
  const series=doc.players?.['https://www.tennisexplorer.com/player/'+id+'/']
  if(!Array.isArray(series))return
  const hit=series.filter(v=>v[0]===latest)
  if(hit.length===1&&positive(hit[0][1]))return {value:hit[0][1],date}
 }
 async function tennis(rows,index,byKey,edition){
  const names=new Map(),requests=new Map()
  for(const [i,raw] of Object.entries(index.native||{})){
   if(!playerId(raw))continue
   for(const s of [index.teams[i],...(index.aliases?.[i]||[])]){
    const name=norm(s)
    if(complete(name))unique(names,name,raw)
   }
  }
  const tasks=[]
  for(const r of rows){
   const ed=edition.get(r.edition)
   const gender=norm(r.gender||ed?.[6])
   const tours=['men','women'].includes(gender)?[gender]:['men','women']
   const pair=sides.map(side=>{
    const key=byKey.get(r[side+'Key'])
    const native=index.native?.[key]
    const supplied=r[side+'Id']
    if(native&&supplied&&String(native)!==String(supplied))return null
    return playerId(supplied||native||names.get(norm(r[side])))
   })
   const ids=pair.flatMap(p=>p||[])
   const size=pair.find(Boolean)?.length
   if(!size||new Set(ids).size!==ids.length||pair.some(p=>p&&p.length!==size))continue
   const doubles=size===2
   if(!doubles&&(/doubles/i.test(r.league)||/[/&+]/.test(r.a+r.b)||gender==='mixed'))continue
   const keys=tours.map(t=>t+(doubles?'-doubles':'-singles'))
   keys.forEach(k=>{if(!requests.has(k))requests.set(k,load('rank-chart-history/'+k))})
   tasks.push({r,pair,keys,doubles,mixed:gender==='mixed'})
  }
  const files=new Map(await Promise.all([...requests].map(async([k,v])=>[k,await v])))
  for(const {r,pair,keys,doubles,mixed} of tasks){
   const day=cutoff(r)
   const entries=pair.map(ids=>{
    if(!ids)return
    const ranks=ids.map(id=>keys.map(k=>{
     const rank=tennisRank(files.get(k),id,day)
     return rank&&{...rank,key:k,tour:k.startsWith('men-')?'ATP':'WTA'}
    }).filter(Boolean))
    if(!ranks.every(v=>v.length===1))return
    const info=ranks.flat()
    if(!info.every(v=>v.date===info[0].date))return
    if(doubles&&mixed!==(info[0].key!==info[1].key))return
    const tour=mixed?'ATP/WTA':info[0].tour
    const label='Rallybook Tennis · '+tour+(doubles?' เฉลี่ยคู่ ':' เดี่ยว ')+info[0].date
    return {value:info.reduce((n,v)=>n+v.value,0)/info.length,label,scope:'TN-'+(mixed?'mixed':info[0].key)}
   })
   if(!entries[0]||!entries[1]||entries[0].scope===entries[1].scope)assign(r,entries)
  }
 }
 const bodies={CH:'FIDE Standard',SN:'Snooker.org',BOX:'WBA',MT:'WBC MuayThai',MMA:'UFC P4P',BD:'BWF',BV:'Volleyball World',TT:'ITTF'}
 function fullName(name){
  const parts=norm(name).split(/\s*\/\s*/)
  return parts.length<=2&&parts.every(complete)?parts.sort().join(' / '):''
 }
 async function published(code,rows,index,byKey,edition){
  const book=await load('center/data/world/'+code)
  if(!book)return
  const issues=new Map(),byName=new Map()
  index.teams.forEach((name,i)=>unique(byName,fullName(name),i))
  for(const [key,versions] of Object.entries(book)){
   if(!key.startsWith(code+'-'))continue
   for(const [date,doc] of Object.entries(versions)){
    if(!validDay(date)||doc?.date!==date||doc.key!==key||!Array.isArray(doc.rows))continue
    if(!issues.has(date))issues.set(date,[])
    for(const entry of doc.rows){
     if(!Array.isArray(entry))continue
     const [value,id,label]=entry
     if(!positive(value)||!id||!label)continue
     issues.get(date).push({value,id,name:fullName(label),scope:key,label:bodies[code]+' · '+key.slice(code.length+1)+' '+date})
    }
   }
  }
  const dates=[...issues.keys()].sort().reverse()
  const maxAge=['CH','BOX','MT'].includes(code)?45:14
  for(const r of rows){
   const day=cutoff(r),date=dates.find(d=>d<day)
   if(!date||Date.parse(day)-Date.parse(date)>maxAge*dayMs)continue
   if(code==='MMA'&&!/\bufc\b/i.test(r.league))continue
   const gender=norm(r.gender||edition.get(r.edition)?.[6])
   const entries=sides.map(side=>{
    const i=byKey.get(r[side+'Key']),name=fullName(r[side])
    let raw=String(r[side+'Id']||index.native?.[i]||'')
    if(code==='CH'){
     const pid=raw||r[side+'Key']
     if(!/^fide-[1-9]\d+$/.test(pid))return
     const group=/\bgirls?\b/i.test(r.league)?'girls':gender==='women'||/\b(women|female)\b/i.test(r.league)?'women':
       /\b(junior|youth|u20|u18|u16)\b/i.test(r.league)?'juniors':'open'
     const matches=issues.get(date).filter(v=>v.id===pid&&v.scope==='CH-'+group)
     return matches.length===1?matches[0]:null
    }
    if(code==='SN'&&/^\d+$/.test(raw)&&/snooker\.org/i.test(r.matchProvider||r.provider))raw='snooker-'+raw
    const exact=/^(snooker-|wba-|ufc-|wbcmt-|pair-|ittf-)/.test(raw)
    if(!exact&&(!name||byName.get(name)===null))return
    const choices=issues.get(date).filter(v=>{
     if(exact?v.id!==raw:v.name!==name)return false
     const group=v.scope.slice(code.length+1)
     if(gender==='women'&&/^(men|M[DS])/.test(group)||gender==='men'&&/^(women|W[DS])/.test(group))return false
     if(['BD','TT'].includes(code)){
      if(!/^(MS|WS|MD|WD|XD)$/.test(group)||group.endsWith('D')!==name.includes('/'))return false
      if(gender==='mixed'&&group!=='XD')return false
     }
     return true
    })
    if(choices.length===1)return choices[0]
   })
   if(entries[0]&&entries[0].id===entries[1]?.id)continue
   assign(r,entries)
  }
 }

 // Same method as scripts/form-positions.py, but take an observation before
 // processing any results on the Bangkok day. A debut has no prior rating.
 function estimate(rows,index,byKey){
  const targets=new Map(),names=new Map()
  if(!index.keys?.length)index.teams.forEach((t,i)=>unique(names,t,i))
  const valid=index.teams.map(t=>t&&t.trim()&&!/^(?:unknown|winner|loser|bye|vacant|tbd|tba|to be (?:announced|determined)|qualifier|placeholder)(?:\b|$)|^[-?—]+$/i.test(t.trim()))
  for(const r of rows){
   const pair=sides.map(s=>index.keys?.length?byKey.get(r[s+'Key']):names.get(r[s]))
   if(pair[0]===pair[1]||!pair.every(i=>valid[i]))continue
   if(!targets.has(r.edition))targets.set(r.edition,{days:new Map(),table:new Map()})
   const {days}=targets.get(r.edition)
   if(!days.has(r.date))days.set(r.date,[])
   days.get(r.date).push({r,pair})
  }
  if(!targets.size)return
  const groups=index.editions.map(ed=>targets.get(ed[0]))
  const days=new Map()
  for(const g of targets.values())for(const [day,list] of g.days){
   if(!days.has(day))days.set(day,[])
   days.get(day).push({list,group:g})
  }
  for(const day of Object.keys(index.events).sort()){
   for(const {list,group} of days.get(day)||[]){
    const {table}=group
    const scores=Array.from(table.values(),v=>Math.round(v.elo*10))
    for(const {r,pair} of list){
     const entries=pair.map(id=>{
      const info=table.get(id)
      if(!info)return
      const score=Math.round(info.elo*10)
      const value=1+scores.reduce((n,s)=>n+(s>score),0)
      return {value,scope:'rb:'+r.edition,label:'RB · Elo จากผลในรายการถึง '+group.last}
     })
     assign(r,entries)
     r.rbRank=entries.some(Boolean)
    }
   }
   const changed=new Set()
   for(const [a,b,ed,,result] of index.events[day]){
    const group=groups[ed]
    if(!group||a===b||!valid[a]||!valid[b]||![1,2,3].includes(result))continue
    group.last=day
    const {table}=group
    for(const pid of [a,b])if(!table.has(pid))table.set(pid,{elo:1500,n:0,delta:0})
    const x=table.get(a),y=table.get(b)
    const delta=24*((result===1?1:result===2?0:.5)-1/(1+10**((y.elo-x.elo)/400)))
    x.delta+=delta;y.delta-=delta;x.n++;y.n++
    changed.add(x);changed.add(y)
   }
   for(const v of changed){
    v.elo+=v.delta/Math.sqrt(v.n)
    v.n=v.delta=0
   }
  }
 }
 // Resolve on the server when constructing each season. The browser can
 // still read an older packet while a release is being published.
 const baselines=new WeakMap()
 function verified(code,r){
  if(code==='TN'||r.status!=='completed'||!validDay(r.date)||!Array.isArray(r.historyRanks))return
  const notes=r.historyRanks.map(v=>{
   if(!Array.isArray(v))return null
   const [value,scope,name,day,source,kind,id]=v
   if(!positive(value)||!scope?.startsWith(code+'-')||!id||!name||!/^https:\/\//i.test(source))return null
   if(kind==='entry'){
    if(code!=='TT'||!/^TT-event-[MW]S$/.test(scope)||day!=='')return null
   }else if(!validDay(day)||day>=cutoff(r))return null
   const tag={division:'อันดับรุ่นจากคลัง',poll:'ผลโหวตจัดอันดับ',points:'อันดับคะแนนสะสม',regional:'อันดับยุโรป',entry:'อันดับในรายการ',official:'อันดับประกาศ',board:'ลำดับในตารางเรตติ้ง',national:'อันดับประเทศ',league:'อันดับรายการ',tour:'อันดับทัวร์'}[kind]
   if(!tag)return null
   return {value,scope,source,kind,label:[tag,name,day].filter(Boolean).join(' · ')}
  })
  if(notes.length!==2||!notes.some(Boolean))return
  const entries=notes.map((v,i)=>v||(r[fields[i]]?{value:r[fields[i]],scope:r.rankScopes[i],label:r.rankLabels[i]}:null))
  r.rankKinds=notes.map((v,i)=>v?.kind||(entries[i]&&r.rbRank?'rb':''))
  r.rankLinks=notes.map(v=>v?.source||'')
  assign(r,entries)
  r.rbRank=r.rankKinds.includes('rb')
 }
 const teamCodes=['FB','VB','BB','BS','AF','IH','FS','HB','CR','RG','TT']
 async function apply(code,index,rows){
  if(!rows.length||index.code!==code)return rows
  const byKey=new Map((index.keys||[]).map((key,i)=>[key,i]))
  const edition=new Map(index.editions.map(ed=>[ed[0],ed]))
  const archived=new Set()
  for(const r of rows){
   // stage-seasons.py preserves only pre-match proof or the historical
   // standings captured at the fixture; current .positions are never read.
   if(baselines.has(r))Object.assign(r,baselines.get(r))
   else baselines.set(r,{rankA:r.rankA,rankB:r.rankB,rankSource:r.rankSource,rankScopes:r.rankScopes})
   delete r.rankKinds
   delete r.rankLinks
   const source=r.rankSource||'อันดับก่อนแข่งขันในคลัง'
   const keep=code!=='TN'&&r.status==='completed'&&validDay(r.date)&&
    (!r.rankScopes||r.rankScopes.some(v=>v==='archive:'+r.edition))
   const entries=fields.map(k=>keep&&positive(r[k])?{value:r[k],label:source,scope:'archive:'+r.edition}:null)
   assign(r,entries)
   r.rbRank=entries.some(Boolean)&&source.includes('คำนวณ')
   if(entries.some(Boolean))archived.add(r.edition)
  }
  const missing=rows.filter(r=>r.status==='completed'&&validDay(r.date)&&edition.has(r.edition)&&!archived.has(r.edition))
  if(code==='TN'){
   if(missing.length)await tennis(missing,index,byKey,edition)
  }
  else {
   if(!index.historyProof&&bodies[code]&&missing.length)await published(code,missing,index,byKey,edition)
   if(teamCodes.includes(code)){
    const resolved=new Set(missing.filter(r=>r.rankA||r.rankB).map(r=>r.edition))
    const eligible=missing.filter(r=>!resolved.has(r.edition)&&r.league&&!/^(?:unknown|other|various|mixed|miscellaneous|worldwide)$/i.test(r.league))
    estimate(eligible,index,byKey)
   }
   for(const r of rows)verified(code,r)
  }
  return rows
 }
 // Profile logs and the supplementary league pages keep compact results.
 // Join only an unambiguous date + edition + ordered participants back to a season packet.
 async function enrich(code,rows,host){
  if(!rows.length)return
  const index=await load('center/data/tour/meet-'+code)
  if(!index||index.code!==code||!host.isConnected)return
  const byPart=new Map()
  const named=(id,name)=>index.teams[id]===name||index.aliases?.[id]?.includes(name)
  for(const row of rows){
   const hits=(index.events[row.date]||[]).filter(([a,b,ed,,result])=>{
    const m=index.editions[ed]
    if(result!==({a:1,b:2,draw:3})[row.winner])return false
    if(row.edition&&row.edition!==m[0])return false
    if(!row.edition&&!row.id&&(row.league!==m[3]||String(row.season)!==String(m[4])))return false
    if(row.id&&!row.edition&&row.league&&row.league!==m[3]&&!row.game)return false
    return named(a,row.a)&&named(b,row.b)
   })
   if(hits.length!==1)continue
   const [a,b,ed,pos,,loc]=hits[0],meta=index.editions[ed],part=meta[5][Math.floor(pos/index.block)]
   if(!/^sn-[A-Z]{2,3}-\d+$/.test(part))continue
   if(!byPart.has(part))byPart.set(part,[])
   byPart.get(part).push({row,a,b,meta,pos,loc})
  }
  const tasks=[...byPart],verified=[]
  async function read(){
   while(tasks.length&&host.isConnected){
    const [part,batch]=tasks.shift()
    const pack=await load('center/data/tour/'+part)
    // Season packets are large and not needed after the join.
    packets.delete('center/data/tour/'+part)
    for(const {row,a,b,meta,pos,loc} of batch){
     const src=pack?.[meta[0]]?.[pos%index.block]
     if(!src||src.date!==row.date||src.winner!==row.winner||!named(a,src.a)||!named(b,src.b))continue
     if(row.id&&src.id&&row.id!==src.id)continue
     verified.push({row,item:{...src,code,edition:meta[0],league:meta[3],aKey:index.keys?.[a],bKey:index.keys?.[b],court:loc===1?'home':loc===2?'neutral':row.court}})
    }
   }
  }
  await Promise.all(Array.from({length:Math.min(4,tasks.length)},read))
  if(!host.isConnected)return
  await apply(code,index,verified.map(v=>v.item))
  for(const {row,item} of verified){
   for(const k of ['rankA','rankB','rankScopes','rankLabels','rankSource','rankLinks','rankKinds','rbRank','start','court','elo','periods','ht','round']){
    if(item[k]!=null)row[k]=item[k]
   }
   if(!row.prices?.length&&(item.prices||item.history?.closing)){
    for(const k of ['prices','book','phase','source','provider','observedPrice','quoteKind','checkedAt','history','addedPrice']){
     if(item[k]!=null)row[k]=item[k]
    }
   }
   row.archiveIds={a:item.aKey,b:item.bKey}
   row.tournamentUrl='/sports-center.html?'+new URLSearchParams({hub:'seasons',sport:code,edition:item.edition})
  }
 }
 window.rbHistoryRanks={apply,enrich}
})()
