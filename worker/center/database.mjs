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
  this.db.exec('CREATE TABLE IF NOT EXISTS refresh(day TEXT PRIMARY KEY, attempted INTEGER NOT NULL, changed INTEGER)')
  this.db.exec('CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, day TEXT NOT NULL, code TEXT NOT NULL, season TEXT NOT NULL, updated INTEGER NOT NULL, payload TEXT NOT NULL)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_date ON observations(day)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_season ON observations(code,season)')
 }
 rows(where,...args){
  return this.db.exec('SELECT payload,updated FROM observations WHERE '+where,...args).toArray().map(r=>({...JSON.parse(r.payload),updatedAt:r.updated}))
 }
 async sync(sport,date,previous,stamp){
  const [cat,base]=await Promise.all([catalog(this.env,sport),daily(this.env,sport,date)])
  const delta=await latest(mergeUpdates(base,previous,cat).rows,date,sport,cat)
  if(!delta.length)return
  this.ctx.storage.transactionSync(()=>{
   for(const row of delta){
    this.db.exec('INSERT INTO observations(id,day,code,season,updated,payload) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET updated=excluded.updated,payload=excluded.payload WHERE observations.day=excluded.day AND observations.updated<excluded.updated',row.id,date,row.code,row.season,stamp,JSON.stringify(row))
   }
   this.db.exec('UPDATE refresh SET changed=? WHERE day=? AND attempted=?',stamp,date,stamp)
  })
 }
 async fetch(req){
  const [sport,key,y]=new URL(req.url).pathname.slice(1).split('/')
  if(!sports.includes(sport))return absent()
  if(y&&/^[A-Z0-9]{1,12}$/.test(key)&&/^\d{4}$/.test(y))return json({rows:this.rows('code=? AND season=?',key,y)})
  if(!dateValid(key))return absent()
  const stamp=Date.now(),days=(Date.parse(key)-Date.parse(dateOf(stamp)))/dayMs
  const interval=days===0?120000:3600000
  let info=this.db.exec('SELECT attempted,changed FROM refresh WHERE day=?',key).toArray()[0]
  let rows=this.rows('day=?',key)
  if(days>=-3&&days<=7&&stamp-(info?.attempted||0)>=interval){
   this.db.exec('INSERT INTO refresh(day,attempted) VALUES (?,?) ON CONFLICT(day) DO UPDATE SET attempted=excluded.attempted',key,stamp)
   const task=this.sync(sport,key,rows,stamp).catch(()=>{})
   if(req.method==='POST'){
    await task
    rows=this.rows('day=?',key)
   }else this.ctx.waitUntil(task)
   info=this.db.exec('SELECT attempted,changed FROM refresh WHERE day=?',key).toArray()[0]
  }
  return json({rows,attempted:info?.attempted||null,changed:info?.changed||null})
 }
}
export async function refreshSports(env){
 const date=dateOf(Date.now())
 return Promise.allSettled(sports.map(s=>getStub(env,s).fetch('https://center/'+s+'/'+date,{method:'POST'}).then(r=>r.json())))
}
async function changes(env,s,key){
 try{
  if(env.SPORT_CENTER){
   const r=await getStub(env,s).fetch('https://center/'+s+'/'+key)
   if(r.ok)return await r.json()
  }
 }catch{}
 return {rows:[],offline:true}
}
export async function sportAPI(request,env){
 const path=new URL(request.url).pathname
 const updates=path.match(/^\/api\/center-state\/(FB|BB|VB)\/(20\d\d-\d\d-\d\d|[A-Z0-9]{1,12}\/\d{4})$/)
 if(updates){
  const [,s,key]=updates
  if(key.includes('/')?!(await catalog(env,s)).leagues[key.split('/')[0]]?.seasons?.[key.split('/')[1]]:!dateValid(key))return absent()
  return json(await changes(env,s,key))
 }
 const index=path.match(/^\/api\/catalog\/(FB|BB|VB)$/)
 if(index)return json(await catalog(env,index[1]))
 const day=path.match(/^\/api\/day\/(FB|BB|VB)\/(20\d\d-\d\d-\d\d)$/)
 if(day&&dateValid(day[2])){
  const [,s,d]=day
  const [base,cat,patch]=await Promise.all([daily(env,s,d),catalog(env,s),changes(env,s,d)])
  return json({...mergeUpdates(base,patch.rows,cat),attempted:patch.attempted,changed:patch.changed})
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
