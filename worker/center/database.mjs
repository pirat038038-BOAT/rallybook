// Historical snapshots are versioned with the site. Each sport has an isolated
// SQLite object for recent scores, observations and registration of refreshes.
import {latest} from './live.mjs'
const sports=['FB','BB','VB'], dayMs=86400000
const dateOf=stamp=>new Date(stamp+25200000).toISOString().slice(0,10)
const dateValid=s=>/^20\d\d-\d\d-\d\d$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s
const json=(x,status=200)=>Response.json(x,{status,headers:{'cache-control':'no-store','x-content-type-options':'nosniff'}})
const absent=()=>json({error:'Not found'},404)
const catalogs=new Map()
async function read(env,path,optional=false){
 const res=await env.ASSETS.fetch(new Request('https://rallybook-sports.pirat038038.workers.dev/center/data/'+path+'.json.gz'))
 if(optional&&res.status===404)return null
 if(!res.ok)throw Error('Archive not available')
 const data=new Uint8Array(await res.arrayBuffer())
 if(data[0]===31&&data[1]===139)return new Response(new Response(data).body.pipeThrough(new DecompressionStream('gzip'))).json()
 return JSON.parse(new TextDecoder().decode(data))
}
async function catalog(env,s){
 const prev=catalogs.get(s)
 if(prev&&Date.now()-prev.at<600000)return prev.value
 const value=await read(env,'catalog/'+s)
 catalogs.set(s,{at:Date.now(),value})
 return value
}
async function daily(env,s,d){
 const raw=await read(env,'months/'+d.slice(0,7),true)
 return raw?.[d]?.[s]||{asOf:(await catalog(env,s)).asOf,rows:[],leagues:{},checked:null}
}
function getStub(env,sport){
 return env.SPORT_CENTER.get(env.SPORT_CENTER.idFromName('scores-'+sport))
}
const matches=(a,b)=>a.code===b.code&&a.season===b.season&&a.date===b.date&&a.home===b.home&&a.away===b.away
export function mergeUpdates(base,patches,cat){
 const rows=new Map(base.rows.map(row=>[row.id,row]))
 const leagues=base.leagues&&{...base.leagues}
 for(const change of patches){
  const prev=rows.get(change.id)
  if(prev&&!matches(prev,change))continue
  if(!prev&&(!cat.leagues[change.code]?.seasons?.[change.season]||!/^([A-Z0-9]+)\/\d{4}\/e\d+$/.test(change.id)||
   [...rows.values()].some(m=>m.code===change.code&&(change.eventRef&&change.eventRef===m.eventRef||matches(m,change)))))continue
  const {updatedAt,...record}=change
  if(record.live&&Date.now()-updatedAt>600000){record.live=null;delete record.clock}
  const merged=prev?.ft?{...prev,observed:{...record.observed,...prev.observed}}:{...prev,...record}
  if(prev?.rank){merged.rank=prev.rank;merged.rankSource=prev.rankSource}
  if(merged.ft)merged.live=null
  rows.set(record.id,merged)
  if(leagues&&!leagues[record.code]){
   const {seasons,...meta}=cat.leagues[record.code]
   leagues[record.code]=meta
  }
 }
 return {...base,...(leagues?{leagues}:{}),rows:[...rows.values()].sort((a,b)=>a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~'))}
}
export class SportCenter {
 constructor(ctx,env){
  this.ctx=ctx;this.env=env;this.db=ctx.storage.sql
  this.db.exec('CREATE TABLE IF NOT EXISTS checks(day TEXT PRIMARY KEY, summary TEXT NOT NULL)')
  this.db.exec('CREATE TABLE IF NOT EXISTS refresh(day TEXT PRIMARY KEY, attempted INTEGER NOT NULL, changed INTEGER)')
  this.db.exec('CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, day TEXT NOT NULL, code TEXT NOT NULL, season TEXT NOT NULL, updated INTEGER NOT NULL, payload TEXT NOT NULL)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_date ON observations(day)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_season ON observations(code,season)')
 }
 rows(where,...args){
  return this.db.exec('SELECT payload,updated FROM observations WHERE '+where,...args).toArray().map(r=>({...JSON.parse(r.payload),updatedAt:r.updated}))
 }
 async fetch(req){
  const [sport,key,y]=new URL(req.url).pathname.slice(1).split('/')
  if(!sports.includes(sport))return absent()
  if(y&&/^[A-Z0-9]{1,12}$/.test(key)&&/^\d{4}$/.test(y))return json({rows:this.rows('code=? AND season=?',key,y)})
  if(!dateValid(key))return absent()
  // The object binding is internal. This method is never exposed by the
  // public read-only Worker. A late result cannot overwrite a newer poll.
  if(req.method==='POST'){
   const {stamp,rows,report}=await req.json()
   const active=this.db.exec('SELECT attempted FROM refresh WHERE day=?',key).toArray()[0]
   if(stamp!==active?.attempted||!Array.isArray(rows)||rows.some(row=>row.date!==key))return json({ok:false},409)
   this.ctx.storage.transactionSync(()=>{
    for(const row of rows){
     this.db.exec('INSERT INTO observations(id,day,code,season,updated,payload) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET updated=excluded.updated,payload=excluded.payload WHERE observations.day=excluded.day AND observations.updated<excluded.updated',row.id,key,row.code,row.season,stamp,JSON.stringify(row))
    }
    if(rows.length)this.db.exec('UPDATE refresh SET changed=? WHERE day=? AND attempted=?',stamp,key,stamp)
    this.db.exec('INSERT INTO checks(day,summary) VALUES(?,?) ON CONFLICT(day) DO UPDATE SET summary=excluded.summary',key,JSON.stringify(report))
   })
   return json({ok:true})
  }
  const stamp=Date.now(),days=(Date.parse(key)-Date.parse(dateOf(stamp)))/dayMs
  const interval=days===0?120000:3600000
  const info=this.db.exec('SELECT attempted,changed FROM refresh WHERE day=?',key).toArray()[0]
  const check=this.db.exec('SELECT summary FROM checks WHERE day=?',key).toArray()[0]
  const due=days>=-3&&days<=7&&stamp-(info?.attempted||0)>=interval
  if(due)this.db.exec('INSERT INTO refresh(day,attempted) VALUES (?,?) ON CONFLICT(day) DO UPDATE SET attempted=excluded.attempted',key,stamp)
  return json({rows:this.rows('day=?',key),due,attempted:due?stamp:info?.attempted||null,changed:info?.changed||null,check:check?JSON.parse(check.summary):null})
 }
}
// Only the parent Worker owns static assets. Provider requests and writes
// belong to its execution context, independent of a visitor closing the tab.
async function sync(env,s,date,previous,stamp){
 const report={at:stamp,status:'archive_unavailable',requests:0,received:0}
 let rows=[]
 try{
  const [cat,base]=await Promise.all([catalog(env,s),daily(env,s,date)])
  report.scheduled=base.rows.length
  report.status='feed_unavailable'
  rows=await latest(mergeUpdates(base,previous,cat).rows,date,s,cat,report)
  if(report.received)report.status=rows.length?'updated':'no_changes'
  else if(!report.requests)report.status='no_eligible_events'
 }catch{}
 report.updated=rows.length
 const saved=await getStub(env,s).fetch('https://center/'+s+'/'+date,{method:'POST',body:JSON.stringify({stamp,rows,report})})
 if(!saved.ok)throw Error('Sports snapshot failed')
}
export async function refreshSports(env){
 const date=dateOf(Date.now())
 return Promise.allSettled(sports.map(s=>changes(env,s,date)))
}
async function changes(env,s,key,ctx){
 try{
  if(env.SPORT_CENTER){
   const r=await getStub(env,s).fetch('https://center/'+s+'/'+key)
   if(r.ok){
    const {due,...data}=await r.json()
    if(due){
     const task=sync(env,s,key,data.rows,data.attempted)
     if(ctx?.waitUntil)ctx.waitUntil(task)
     else await task
    }
    return data
   }
  }
 }catch{}
 return {rows:[],offline:true}
}
export async function sportAPI(request,env,ctx){
 const path=new URL(request.url).pathname
 const updates=path.match(/^\/api\/center-state\/(FB|BB|VB)\/(20\d\d-\d\d-\d\d|[A-Z0-9]{1,12}\/\d{4})$/)
 if(updates){
  const [,s,key]=updates
  if(key.includes('/')?!(await catalog(env,s)).leagues[key.split('/')[0]]?.seasons?.[key.split('/')[1]]:!dateValid(key))return absent()
  return json(await changes(env,s,key,ctx))
 }
 const index=path.match(/^\/api\/catalog\/(FB|BB|VB)$/)
 if(index)return json(await catalog(env,index[1]))
 const day=path.match(/^\/api\/day\/(FB|BB|VB)\/(20\d\d-\d\d-\d\d)$/)
 if(day&&dateValid(day[2])){
  const [,s,d]=day
  const [base,cat,patch]=await Promise.all([daily(env,s,d),catalog(env,s),changes(env,s,d,ctx)])
  return json({...mergeUpdates(base,patch.rows,cat),attempted:patch.attempted,changed:patch.changed,check:patch.check})
 }
 const season=path.match(/^\/api\/(league|details)\/([A-Z0-9]{1,12})\/(\d{4})$/)
 if(season){
  const [,type,code,y]=season,key=code+'/'+y
  for(const s of sports){
   const cat=await catalog(env,s),meta=cat.leagues[code]
   if(!meta?.seasons?.[y])continue
   const data=meta.pack?(await read(env,'pack/'+meta.pack))[key]?.[type]:await read(env,type+'/'+key)
   if(!data)return absent()
   if(type==='details')return json(data)
   const patch=await changes(env,s,key)
   return json(mergeUpdates(data,patch.rows,cat))
  }
 }
 return absent()
}
