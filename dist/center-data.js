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
 async function seasonal(k,y,currentSport){
  if(!valid(k,y))throw Error('Invalid competition')
  const cat=await catalog(currentSport),l=cat.leagues[k]
  if(!l?.seasons?.[y])throw Error('Invalid season')
  const data=await dataset('league',k,y,currentSport)
  if(window.hourly?.league){
   try{return await window.hourly.league(k,y,structuredClone(data),l)||data}catch{/* offline */}
  }
  return data
 }
 async function daily(s,d){
  if(!/^(FB|BB|VB)$/.test(s)||!/^20\d\d-\d\d-\d\d$/.test(d))throw Error('Invalid date')
  const key=d.slice(0,7)
  const month=await cached(months,key,()=>read('data/months/'+key,true),2)
  const data=month?.[d]?.[s]||{asOf:(await catalog(s)).asOf,leagues:{},rows:[],checked:null}
  if(window.hourly?.day){
   try{return await window.hourly.day(s,d,structuredClone(data))||data}catch{/* offline */}
  }
  return data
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
 window.rbArchive={daily,catalog,pictures,query}
})()
