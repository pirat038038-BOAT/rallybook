// Edition for the independent Cloudflare Worker. Only same-origin, read-only
// public assets. A missing hourly update leaves the last verified archive intact.
;(()=>{
 'use strict'
 // The browser and Worker resolve identity in exactly the same way. An ID
 // assigned by the season archive wins over a previous temporary /e<id>.
 function temporary(m){
  const ref=/\/e(\d+)$/.exec(m.id)?.[1]
  return !!ref&&m.id===m.code+'/'+m.season+'/e'+ref&&m.eventRef===m.code+':'+ref
 }
 function eventKey(m){
  const id=m.eventRef?.startsWith(m.code+':')?m.eventRef.slice(m.code.length+1):''
  const native=/^espn-(?:football|basketball)-(\d+)$/.exec(m.nativeId||'')?.[1]
  const ref=id||native
  if(!ref&&!m.nativeId)return
  return JSON.stringify([m.code,m.season,ref?'event:'+ref:'native:'+m.nativeId])
 }
 function compatible(a,b){
  if(['home','away','date','code','season'].some(k=>a[k]!==b[k]))return false
  if(a.eventRef&&b.eventRef&&a.eventRef!==b.eventRef||a.nativeId&&b.nativeId&&a.nativeId!==b.nativeId)return false
  if(a.ft&&b.ft&&(a.ft[0]!==b.ft[0]||a.ft[1]!==b.ft[1]))return false
  const x=eventKey(a),y=eventKey(b)
  return !x||!y||x===y
 }
 function fixtureIndex(base,mergeFacts){
  const rows=new Map(),byEvent=new Map(),scheduled=new Set()
  const pairing=m=>JSON.stringify([m.code,m.season,m.date,m.home,m.away])
  function lookup(m){
   if(m.eventRef&&!m.nativeId&&/\/e\d+$/.test(m.id)&&!temporary(m))return false
   const key=eventKey(m),known=key&&byEvent.get(key)
   if(known&&rows.has(m.id)&&known!==m.id)return false
   const prev=rows.get(known||m.id)
   if(!prev)return
   if(!compatible(prev,m))return false
   return prev
  }
  function save(m){
   rows.set(m.id,m)
   scheduled.add(pairing(m))
   const key=eventKey(m)
   if(key)byEvent.set(key,m.id)
  }
  for(const m of base.slice().sort((a,b)=>Number(temporary(a))-Number(temporary(b))||Number(!!b.ft)-Number(!!a.ft))){
   const prev=lookup(m)
   if(prev===false)continue
   if(!prev){save(m);continue}
   const canonical={...m,...prev}
   if(!prev.ft&&m.ft){canonical.ft=m.ft;canonical.live=null;delete canonical.clock}
   if(m.observed||prev.observed){
    const newer=(m.updatedAt||0)>(prev.updatedAt||0)
    canonical.observed=newer?mergeFacts(prev.observed,m.observed):mergeFacts(m.observed,prev.observed)
    if(newer)canonical.updatedAt=m.updatedAt
   }
   save(canonical)
  }
  return {rows,lookup,save,known:m=>scheduled.has(pairing(m))}
 }
 function resolveSeason(cat,k,y){
  const alias=cat.leagueAliases?.[k]
  if(!cat.leagues[k]?.seasons?.[y]&&alias&&cat.leagues[alias.code]?.seasons?.[alias.seasons?.[y]])return [alias.code,alias.seasons[y]]
  return [k,y]
 }
 if(typeof module!=='undefined'&&module.exports)module.exports={fixtureIndex,temporary,resolveSeason}
 if(typeof window==='undefined')return
 const extensions=['BV','BS','IH','AF','TT']
 const months=new Map(), indexes=new Map(), packets=new Map(), bundles=new Map()
 const prefix='/api/data/center/'
 async function read(key,optional=false){
  const res=await fetch(prefix+key+'.json.gz',{cache:'no-cache'})
  if(optional&&res.status===404)return null
  if(!res.ok)throw Error('ไม่พบข้อมูล '+key)
  const data=new Uint8Array(await res.arrayBuffer())
  if(data[0]===31&&data[1]===139){
   const body=new Response(data).body.pipeThrough(new DecompressionStream('gzip'))
   return new Response(body).json()
  }
  return JSON.parse(new TextDecoder().decode(data))
 }
 function cached(map,k,load,limit){
  if(!map.has(k)){
   map.set(k,load().catch(err=>{map.delete(k);throw err}))
   if(map.size>limit)map.delete(map.keys().next().value)
  }
  return map.get(k)
 }
 async function thaiJSON(path){
  const res=await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(6000)})
  if(!res.ok)throw Error('VTL unavailable')
  return res.json()
 }
 const catalog=s=>cached(indexes,s,async()=>{
  if(s==='VB'){
   try{
    const current=await thaiJSON('/api/catalog/VB')
    if(current?.leagues&&Array.isArray(current.registry))return current
   }catch{}
  }
  return read('data/catalog/'+s)
 },8)
 const valid=(code,y)=>/^[A-Z0-9]{1,12}$/.test(code)&&/^\d{4}$/.test(y)
 async function dataset(kind,k,y,s){
  const cat=await catalog(s)
  ;[k,y]=resolveSeason(cat,k,y)
  const l=cat.leagues[k]
  if(!valid(k,y)||!l?.seasons?.[y])throw Error('Invalid season')
  if(s==='VB'&&['VBTM','VBTW'].includes(k))return thaiJSON('/api/'+kind+'/'+k+'/'+y)
  const pack=l.seasons[y].pack||l.pack
  if(!pack)return read('data/'+kind+'/'+k+'/'+y)
  if(extensions.includes(s)?pack!==k+'Y'+y:!/^(FB|BB|VB)[a-f0-9]$/.test(pack)||!pack.startsWith(s))throw Error('Invalid sport')
  const packet=await cached(packets,pack,()=>read('data/pack/'+pack),8)
  const entry=packet[k+'/'+y]
  if(!entry||entry.league.code!==k||entry.league.season!==y)throw Error('Unknown season')
  return entry[kind]
 }
 async function changes(s,key){
  if(extensions.includes(s))return null
  try{
   const res=await fetch('/api/center-state/'+s+'/'+key,{cache:'no-store',signal:AbortSignal.timeout(4500)})
   if(res.ok)return await res.json()
  }catch{}
  return null
 }
 function mergeFacts(old={},fresh={}){
  const facts={...old,...fresh}
  if(old.stats||fresh.stats)facts.stats={...old.stats,...fresh.stats}
  if(old.quotes||fresh.quotes)facts.quotes=[...new Map([...(old.quotes||[]),...(fresh.quotes||[])].map(q=>[
   JSON.stringify([q.phase,Date.parse(q.at),q.quotes]),q])).values()].sort((a,b)=>Date.parse(a.at)-Date.parse(b.at))
  if(old.lineups&&fresh.lineups)facts.lineups=[0,1].map(i=>fresh.lineups[i]?.length?fresh.lineups[i]:old.lineups[i]||[])
  return facts
 }
 async function overlay(s,base,update){
  const index=fixtureIndex(base.rows,mergeFacts),leagues=base.leagues?{...base.leagues}:null
  const patches=!update?.offline&&Array.isArray(update?.rows)?update.rows:[]
  for(const patch of patches.slice().sort((a,b)=>(a.updatedAt||0)-(b.updatedAt||0))){
   const {updatedAt,...row}=patch
   if(base.code&&base.code!==row.code||base.season&&base.season!==row.season)continue
   const prev=index.lookup(row)
   if(prev===false)continue
   if(prev)row.id=prev.id
   else{
    if(!temporary(row)||index.known(row))continue
    const meta=(await catalog(s)).leagues[row.code]
    if(!meta?.seasons?.[row.season])continue
    if(leagues&&!leagues[row.code])leagues[row.code]=meta
   }
   const next={...prev}
   if(row.live&&Date.now()-updatedAt>600000){row.live=null;delete row.clock}
   if(!prev||!prev.ft&&(row.ft||!prev.live||row.live&&updatedAt>=Date.parse(base.checked||base.asOf)))Object.assign(next,row)
   if(prev?.rank){next.rank=prev.rank;next.rankSource=prev.rankSource}
   if(next.ft){next.live=null;delete next.clock}
   if(row.observed)next.observed=prev?.ft?mergeFacts(row.observed,prev.observed):mergeFacts(prev?.observed,row.observed)
   for(const field of ['ht','periods','pen','et','setMinutes','neutral'])if(next[field]==null&&next.observed?.[field]!=null)next[field]=next.observed[field]
   index.save(next)
  }
  const rows=[...index.rows.values()]
  rows.sort((a,b)=>Number(!!b.live)-Number(!!a.live)||a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~'))
  return {...base,rows,...(leagues?{leagues}:{}),pollTime:update?.attempted,changed:update?.changed,feedReport:update?.check}
 }
 function profiles(s,base){
  const clubs=Object.assign(Object.create(null),base.clubs)
  for(const [name,info] of Object.entries(clubs))if(info?.logo)window.center?.registerBadge?.(s,base.code,name,info.logo)
  for(const row of base.rows.slice().reverse()){
   const teams=row.observed?.teamInfo||row.teamInfo
   if(!Array.isArray(teams))continue
   for(const i of [0,1]){
    const f=teams[i],name=i?row.away:row.home
    if(!f||!name)continue
    window.center?.registerBadge?.(s,row.code,name,f.logo)
    if(!base.code)continue
    const c={...clubs[name]}
    for(const k of ['fullName','founded','city','clubAddress','stadium','venueAddress','capacity']){
     if((k==='venueAddress'||k==='capacity')&&(!f.stadium||f.stadium!==c.stadium))continue
     if(!c[k]&&f[k])c[k]=f[k]
    }
    if(Object.keys(c).length)clubs[name]=c
   }
  }
  return base.code?{...base,clubs}:base
 }
 async function seasonal(k,y,currentSport){
  if(!valid(k,y))throw Error('Invalid competition')
  const cat=await catalog(currentSport)
  ;[k,y]=resolveSeason(cat,k,y)
  const l=cat.leagues[k]
  if(!l?.seasons?.[y])throw Error('Invalid season')
  const update=l.partial?null:changes(currentSport,k+'/'+y)
  let data=await dataset('league',k,y,currentSport)
  if(extensions.includes(currentSport))return profiles(currentSport,data)
  if(window.hourly?.league){
   try{data=await window.hourly.league(k,y,structuredClone(data),l)||data}catch{/* offline */}
  }
  return profiles(currentSport,await overlay(currentSport,data,await update))
 }
 async function daily(s,d){
  if(!/^(FB|BB|VB|BS|IH|AF|TT|BV)$/.test(s)||!/^(?:19|20)\d\d-\d\d-\d\d$/.test(d))throw Error('Invalid date')
  const update=changes(s,d)
  const key=(extensions.includes(s)?'dates/'+s:'months/')+d.slice(0,['BV','AF'].includes(s)?4:7)
  const month=await cached(months,key,()=>read('data/'+key,true),5)
  let data=month?.[d]?.[s]||{asOf:(await catalog(s)).asOf,leagues:{},rows:[],checked:null}
  if(extensions.includes(s)){
   if(!data.rows.length){
    const cat=await catalog(s)
    return {...data,checked:cat.checked,availableDays:cat.days}
   }
   return profiles(s,data)
  }
  if(window.hourly?.day){
   try{data=await window.hourly.day(s,d,structuredClone(data))||data}catch{/* offline */}
  }
  const state=await update
  if(s==='VB'&&Array.isArray(state?.vtl?.rows)){
   const vtl=state.vtl
   const ids=new Set(data.rows.map(m=>m.id))
   const domestic=vtl.rows.filter(m=>m.date===d&&['VBTM','VBTW'].includes(m.code)&&vtl.leagues[m.code]&&!ids.has(m.id))
   data={...data,rows:[...data.rows,...domestic],leagues:{...data.leagues,...vtl.leagues},vtl}
  }
  return profiles(s,await overlay(s,data,state))
 }
 const pictures=async(name,pack)=>{
  if(!/^m\d{3,5}$/.test(pack))throw Error('Unknown logo')
  const set=await cached(bundles,pack,()=>read('marks/'+pack),20)
  return set[name]
 }
 async function query(path,s){
  const [,,kind,a,b]=path.split('/')
  if(kind==='catalog'&&['FB','BB','VB',...extensions].includes(a))return catalog(a)
  if(kind==='day')return daily(a,b)
  if(kind==='league')return seasonal(a,b,s)
  if(kind==='details'&&valid(a,b))return dataset('details',a,b,s)
  throw Error('Unknown sports dataset')
 }
 async function resolveGame(s,id){
  if(!/^(FB|BB|VB|BS|IH|AF|TT|BV)$/.test(s)||!id)return
  if(s==='VB'&&/^VBT[MW]\/\d{4}\/\d+$/.test(id)){
   const [code,y]=id.split('/')
   const match=(await dataset('league',code,y,s)).rows.find(m=>m.id===id)
   return match?[match.date,match.id]:null
  }
  const refs=await cached(bundles,'refs/'+s,()=>read('data/refs/'+s),20)
  return Object.hasOwn(refs,id)?refs[id]:null
 }
 window.rbArchive={daily,catalog,pictures,query,resolveGame,invalidate(){
  for(const map of [months,indexes,packets,bundles])map.clear()
 }}
})()
