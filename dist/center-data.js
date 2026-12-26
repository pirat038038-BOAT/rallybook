// Edition for the independent Cloudflare Worker. Only same-origin, read-only
// public assets. A missing hourly update leaves the last verified archive intact.
;(()=>{
 'use strict'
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
 const catalog=s=>cached(indexes,s,()=>read('data/catalog/'+s),3)
 const valid=(code,y)=>/^[A-Z0-9]{1,12}$/.test(code)&&/^\d{4}$/.test(y)
 async function dataset(kind,k,y,s){
  const cat=await catalog(s),l=cat.leagues[k]
  if(!valid(k,y)||!l?.seasons?.[y])throw Error('Invalid season')
  if(!l.pack)return read('data/'+kind+'/'+k+'/'+y)
  if(!/^(FB|BB|VB)[a-f0-9]$/.test(l.pack)||!l.pack.startsWith(s))throw Error('Invalid sport')
  const packet=await cached(packets,l.pack,()=>read('data/pack/'+l.pack),8)
  const entry=packet[k+'/'+y]
  if(!entry||entry.league.code!==k||entry.league.season!==y)throw Error('Unknown season')
  return entry[kind]
 }
 async function changes(s,key){
  try{
   const res=await fetch('/api/center-state/'+s+'/'+key,{cache:'no-store',signal:AbortSignal.timeout(4500)})
   if(res.ok)return await res.json()
  }catch{}
  return null
 }
 async function overlay(s,base,update){
  if(!Array.isArray(update?.rows)||update.offline)return base
  const byId=new Map(base.rows.map(m=>[m.id,m])),leagues=base.leagues?{...base.leagues}:null
  for(const patch of update.rows){
   const {updatedAt,...row}=patch
   const prev=byId.get(row.id)
   if(prev){
    if(['home','away','date','code','season'].some(field=>row[field]!==prev[field]))continue
   }else{
    if(base.code&&base.code!==row.code||base.season&&base.season!==row.season)continue
    if([...byId.values()].some(m=>m.code===row.code&&(row.eventRef&&m.eventRef===row.eventRef||m.date===row.date&&m.home===row.home&&m.away===row.away)))continue
    const meta=(await catalog(s)).leagues[row.code]
    if(!meta?.seasons?.[row.season])continue
    if(leagues&&!leagues[row.code])leagues[row.code]=meta
   }
   const next={...prev}
   if(row.live&&Date.now()-updatedAt>600000){row.live=null;delete row.clock}
   if(!prev||!prev.ft&&(row.ft||!prev.live||row.live&&updatedAt>=Date.parse(base.checked||base.asOf)))Object.assign(next,row)
   if(prev?.rank){next.rank=prev.rank;next.rankSource=prev.rankSource}
   if(next.ft){next.live=null;delete next.clock}
   if(row.observed){
    const old=prev?.observed||{},fresh=row.observed
    const quotes=[...new Map([...(old.quotes||[]),...(fresh.quotes||[])].map(q=>[JSON.stringify(q),q])).values()]
    next.observed=prev?.ft?{...fresh,...old,quotes}:{...old,...fresh,quotes}
    if(fresh.stats||old.stats)next.observed.stats=prev?.ft?{...fresh.stats,...old.stats}:{...old.stats,...fresh.stats}
   }
   for(const field of ['ht','periods','pen','et','setMinutes','neutral'])if(next[field]==null&&next.observed?.[field]!=null)next[field]=next.observed[field]
   byId.set(row.id,next)
  }
  const rows=[...byId.values()]
  rows.sort((a,b)=>Number(!!b.live)-Number(!!a.live)||a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~'))
  return {...base,rows,...(leagues?{leagues}:{}),pollTime:update.attempted,changed:update.changed,feedReport:update.check}
 }
 function profiles(s,base){
  const clubs=Object.assign(Object.create(null),base.clubs)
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
  const cat=await catalog(currentSport),l=cat.leagues[k]
  if(!l?.seasons?.[y])throw Error('Invalid season')
  const update=l.partial?null:changes(currentSport,k+'/'+y)
  let data=await dataset('league',k,y,currentSport)
  if(window.hourly?.league){
   try{data=await window.hourly.league(k,y,structuredClone(data),l)||data}catch{/* offline */}
  }
  return profiles(currentSport,await overlay(currentSport,data,await update))
 }
 async function daily(s,d){
  if(!/^(FB|BB|VB)$/.test(s)||!/^20\d\d-\d\d-\d\d$/.test(d))throw Error('Invalid date')
  const update=changes(s,d)
  const key=d.slice(0,7)
  const month=await cached(months,key,()=>read('data/months/'+key,true),2)
  let data=month?.[d]?.[s]||{asOf:(await catalog(s)).asOf,leagues:{},rows:[],checked:null}
  if(window.hourly?.day){
   try{data=await window.hourly.day(s,d,structuredClone(data))||data}catch{/* offline */}
  }
  return profiles(s,await overlay(s,data,await update))
 }
 const pictures=async(name,pack)=>{
  if(!/^m\d{3,5}$/.test(pack))throw Error('Unknown logo')
  const set=await cached(bundles,pack,()=>read('marks/'+pack),20)
  return set[name]
 }
 async function query(path,s){
  const [,,kind,a,b]=path.split('/')
  if(kind==='catalog'&&['FB','BB','VB'].includes(a))return catalog(a)
  if(kind==='day')return daily(a,b)
  if(kind==='league')return seasonal(a,b,s)
  if(kind==='details'&&valid(a,b))return dataset('details',a,b,s)
  throw Error('Unknown sports dataset')
 }
 window.rbArchive={daily,catalog,pictures,query,invalidate(){
  for(const map of [months,indexes,packets,bundles])map.clear()
 }}
})()
