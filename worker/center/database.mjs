// Historical snapshots are versioned with the site. Each sport has an isolated
// SQLite object for recent scores, observations and registration of refreshes.
import fixtures from '../../dist/center-data.js'
import {latest} from './live.mjs'
import {combineFacts,enrich,plan,historicalDay} from './jobs.mjs'
const {fixtureIndex,temporary,resolveSeason}=fixtures
const sports=['FB','BB','VB'], dayMs=86400000
const dateOf=stamp=>new Date(stamp+25200000).toISOString().slice(0,10)
const dateValid=s=>/^(?:19|20)\d\d-\d\d-\d\d$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s
const json=(x,status=200)=>Response.json(x,{status,headers:{'cache-control':'no-store','x-content-type-options':'nosniff'}})
const absent=()=>json({error:'Not found'},404)
const extensions=['BV','BS','IH','AF','TT']
const catalogs=new Map()
async function read(env,path,optional=false){
 const res=await env.ASSETS.fetch(new Request('https://rallybook-sports.pirat038038.workers.dev/center/data/'+path+'.json.gz'))
 if(optional&&res.status===404)return null
 if(!res.ok)throw Error('Archive not available')
 const data=new Uint8Array(await res.arrayBuffer())
 if(data[0]===31&&data[1]===139)return new Response(new Response(data).body.pipeThrough(new DecompressionStream('gzip'))).json()
 return JSON.parse(new TextDecoder().decode(data))
}
export async function catalog(env,s){
 const prev=catalogs.get(s)
 if(prev&&Date.now()-prev.at<600000)return prev.value
 const value=await read(env,'catalog/'+s)
 catalogs.set(s,{at:Date.now(),value})
 return value
}
async function daily(env,s,d,batch=new Map()){
 const key=(extensions.includes(s)?'dates/'+s:'months/')+d.slice(0,['BV','AF'].includes(s)?4:7)
 if(!batch.has(key))batch.set(key,read(env,key,true))
 const raw=await batch.get(key)
 return raw?.[d]?.[s]||{asOf:(await catalog(env,s)).asOf,rows:[],leagues:{},checked:null}
}
function getStub(env,sport){
 return env.SPORT_CENTER.get(env.SPORT_CENTER.idFromName('scores-'+sport))
}
const matches=(a,b)=>a.code===b.code&&a.season===b.season&&a.date===b.date&&a.home===b.home&&a.away===b.away
export function mergeUpdates(base,patches,cat){
 const index=fixtureIndex(base.rows,combineFacts)
 const leagues=base.leagues&&{...base.leagues}
 for(const change of patches.slice().sort((a,b)=>(a.updatedAt||0)-(b.updatedAt||0))){
  const prev=index.lookup(change)
  if(prev===false)continue
  if(!prev&&(!cat.leagues?.[change.code]?.seasons?.[change.season]||!temporary(change)||index.known(change)))continue
  const {updatedAt,...record}=change
  if(prev)record.id=prev.id
  if(record.live&&Date.now()-updatedAt>600000){record.live=null;delete record.clock}
  const merged=prev?.ft?{...prev}:{...prev,...record}
  if(prev?.observed||record.observed)merged.observed=combineFacts(prev?.observed,record.observed)
  if(prev?.rank){merged.rank=prev.rank;merged.rankSource=prev.rankSource}
  if(merged.ft){merged.live=null;delete merged.clock}
  for(const field of ['ht','periods','pen','et','setMinutes','neutral'])if(merged[field]==null&&merged.observed?.[field]!=null)merged[field]=merged.observed[field]
  index.save(merged)
  if(leagues&&!leagues[record.code]){
   const {seasons,...meta}=cat.leagues[record.code]
   leagues[record.code]=meta
  }
 }
 return {...base,...(leagues?{leagues}:{}),rows:[...index.rows.values()].sort((a,b)=>a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~'))}
}
const channel=(day,at)=>day===dateOf(at)?'current':Date.parse(day)<Date.parse(dateOf(at))-3*dayMs?'archive':'calendar'
const emptyHealth=()=>({lastAttempt:0,lastSuccess:0,lastChange:0,misses:0})
export class SportCenter {
 constructor(ctx,env){
  this.ctx=ctx;this.env=env;this.db=ctx.storage.sql
  this.db.exec('CREATE TABLE IF NOT EXISTS feed_health(lane TEXT PRIMARY KEY, summary TEXT NOT NULL)')
  this.db.exec('CREATE TABLE IF NOT EXISTS checks(day TEXT PRIMARY KEY, summary TEXT NOT NULL)')
  this.db.exec('CREATE TABLE IF NOT EXISTS refresh(day TEXT PRIMARY KEY, attempted INTEGER NOT NULL, changed INTEGER)')
  this.db.exec('CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY, day TEXT NOT NULL, code TEXT NOT NULL, season TEXT NOT NULL, updated INTEGER NOT NULL, payload TEXT NOT NULL)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_date ON observations(day)')
  this.db.exec('CREATE INDEX IF NOT EXISTS by_season ON observations(code,season)')
 }
 rows(where,...args){
  const rows=this.db.exec('SELECT payload,updated FROM observations WHERE '+where,...args).toArray().map(r=>({...JSON.parse(r.payload),updatedAt:r.updated}))
  return [...fixtureIndex(rows,combineFacts).rows.values()]
 }
 health(lane,day){
  const item=this.db.exec('SELECT summary FROM feed_health WHERE lane=?',lane).toArray()[0]
  const value=item?JSON.parse(item.summary):null
  return value&&(lane!=='current'||value.day===day)?value:emptyHealth()
 }
 record(lane,day,report,changed){
  const {at,failed}=report
  const details=lane==='archive'||lane==='details'
  const count=Number(details?report.details:report.validBoards)||0
  const requests=Number(details?report.detailRequests:report.boardRequests)||0
  if(lane==='details'&&!requests)return
  // A refresh finishing after Bangkok midnight cannot replace today's lane.
  if(lane==='current'&&day!==dateOf(Date.now()))return
  const old=this.health(lane,day)
  const ok=count>0&&requests>=count&&!failed
  const missed=!ok&&(requests>0||failed||!details&&report.boardError)
  const lastSuccess=ok?Math.max(at,old.lastSuccess):old.lastSuccess
  const lastChange=ok&&changed?Math.max(at,old.lastChange):old.lastChange
  const state=old.lastAttempt>at||old.lastAttempt===at&&(!ok||old.lastSuccess===at)?{...old,lastSuccess,lastChange}:{
   day,lastAttempt:at,lastSuccess,lastChange,requests,validated:count,
   misses:ok?0:old.misses+(missed?1:0),
   status:ok?(changed?'updated':'no_changes'):missed?'failed':'no_eligible_events'
  }
  this.db.exec('INSERT INTO feed_health(lane,summary) VALUES(?,?) ON CONFLICT(lane) DO UPDATE SET summary=excluded.summary',lane,JSON.stringify(state))
 }
 async fetch(req){
  const [sport,key,y]=new URL(req.url).pathname.slice(1).split('/')
  if(!sports.includes(sport))return absent()
  if(key==='status'){
   const checks=this.db.exec('SELECT r.day,r.attempted,r.changed,c.summary FROM refresh r LEFT JOIN checks c ON r.day=c.day ORDER BY r.attempted DESC LIMIT 36').toArray().map(({day,attempted,changed,summary})=>({day,attempted,changed,check:summary?JSON.parse(summary):null}))
   const revision=this.db.exec('SELECT MAX(changed) AS stamp FROM refresh').toArray()[0]?.stamp||0
   const now=Date.now(),today=dateOf(now)
   const health=Object.fromEntries(['current','calendar','archive','details'].map(k=>[k,this.health(k,today)]))
   const current=health.current
   const attempt=this.db.exec('SELECT attempted FROM refresh WHERE day=?',today).toArray()[0]?.attempted
   if(attempt>current.lastAttempt&&dateOf(attempt)===today){
    current.lastAttempt=attempt
    current.requests=null;current.validated=null
    current.status=now-attempt>90000?'interrupted':'pending'
    if(current.status==='interrupted')current.misses++
   }
   const sqliteBytes=Number.isFinite(this.db.databaseSize)?this.db.databaseSize:null
   return json({sport,now,today,revision,sqliteBytes,health,lastAttempt:current.lastAttempt,
    lastSuccess:current.lastSuccess,lastChange:current.lastChange,checks})
  }
  if(y&&/^[A-Z0-9]{1,12}$/.test(key)&&/^\d{4}$/.test(y))return json({rows:this.rows('code=? AND season=?',key,y)})
  if(!dateValid(key))return absent()
  // The object binding is internal. This method is never exposed by the
  // public read-only Worker. A late result cannot overwrite a newer poll.
  if(req.method==='POST'){
   const {stamp,rows,report}=await req.json()
   const active=this.db.exec('SELECT attempted FROM refresh WHERE day=?',key).toArray()[0]
   if(stamp!==active?.attempted||!Array.isArray(rows)||rows.some(row=>row.date!==key))return json({ok:false},409)
   if(!report||report.at!==stamp)return json({ok:false},409)
   this.ctx.storage.transactionSync(()=>{
    let changed=0
    for(const row of rows){
     const saved=this.db.exec('INSERT INTO observations(id,day,code,season,updated,payload) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET updated=excluded.updated,payload=excluded.payload WHERE observations.day=excluded.day AND observations.updated<excluded.updated AND observations.payload<>excluded.payload',row.id,key,row.code,row.season,stamp,JSON.stringify(row))
     if((saved.rowsWritten??saved.changes??0)>0)changed++
    }
    if(changed)this.db.exec('UPDATE refresh SET changed=? WHERE day=? AND attempted=?',stamp,key,stamp)
    report.updated=changed
    if(!changed&&report.status==='updated')report.status='no_changes'
    const lane=channel(key,stamp)
    this.record(lane,key,report,changed&&(lane==='archive'?report.detailUpdates:report.boardUpdates))
    this.record('details',key,report,changed&&report.detailUpdates)
    this.db.exec('INSERT INTO checks(day,summary) VALUES(?,?) ON CONFLICT(day) DO UPDATE SET summary=excluded.summary',key,JSON.stringify(report))
   })
   return json({ok:true})
  }
  const stamp=Date.now(),days=(Date.parse(key)-Date.parse(dateOf(stamp)))/dayMs
  const archive=new URL(req.url).searchParams.get('archive')==='1'&&days< -3
  const interval=days===0?120000:58*60000
  const info=this.db.exec('SELECT attempted,changed FROM refresh WHERE day=?',key).toArray()[0]
  const check=this.db.exec('SELECT summary FROM checks WHERE day=?',key).toArray()[0]
  const checkInfo=check?JSON.parse(check.summary):null
  const incomplete=info?.attempted&&info.attempted!==checkInfo?.at
  const due=(archive||days>=-3&&days<=7)&&stamp-(info?.attempted||0)>=(incomplete?90000:interval)
  if(due&&incomplete)this.record(channel(key,info.attempted),key,{at:info.attempted,failed:true},false)
  if(due)this.db.exec('INSERT INTO refresh(day,attempted) VALUES (?,?) ON CONFLICT(day) DO UPDATE SET attempted=excluded.attempted',key,stamp)
  return json({rows:this.rows('day=?',key),due,attempted:due?stamp:info?.attempted||null,changed:info?.changed||null,check:checkInfo})
 }
}
// Only the parent Worker owns static assets. Provider requests and writes
// belong to its execution context, independent of a visitor closing the tab.
async function sync(env,s,date,previous,stamp,prior,task,batch){
 const report={at:stamp,status:'archive_unavailable',requests:0,received:0,task}
 let rows=[]
 try{
  const [cat,base]=await Promise.all([catalog(env,s),daily(env,s,date,batch)])
  report.scheduled=base.rows.length
  report.status='feed_unavailable'
  const existing=mergeUpdates(base,previous,cat).rows
  const scoreChanges=task==='archive'?[]:await latest(existing,date,s,cat,report)
  const budget=task==='archive'?3:task==='calendar'?2:3
  rows=await enrich(existing,scoreChanges,s,report,prior,budget)
  if(report.validBoards||report.details)report.status=rows.length?'updated':'no_changes'
  else if(!report.requests)report.status='no_eligible_events'
 }catch{report.failed=true}
 // Legacy field counts downloaded response bodies only. Freshness requires
 // successful adapter validation, separately for scoreboards and details.
 report.received=report.downloaded||0
 report.validated=(report.validBoards||0)+(report.details||0)
 report.updated=rows.length
 const saved=await getStub(env,s).fetch('https://center/'+s+'/'+date,{method:'POST',body:JSON.stringify({stamp,rows,report})})
 if(!saved.ok)throw Error('Sports snapshot failed')
}
// The Worker has one cron for the public centers. Three runs cover every sport.
// On each run 1x today + 1x previous/upcoming + 1x historical page. The worst
// case incl. internal requests stays within 50 subrequests on a free Worker.
export async function refreshSports(env,stamp=Date.now()){
 const {sport:s,today,secondary,cycle}=plan(stamp)
 const cat=await catalog(env,s).catch(()=>null)
 const older=cat&&historicalDay(cat,today,cycle)
 const work=[[today,'current'],[secondary,'calendar']]
 if(older&&dateValid(older))work.push([older,'archive'])
 const batch=new Map()
 const results=await Promise.allSettled(work.map(([d,task])=>changes(env,s,d,null,task,batch)))
 if(!cat||results.some(r=>r.status==='rejected'||r.value?.offline))throw Error('One or more sports refreshes failed')
}
async function changes(env,s,key,ctx,task='visitor',batch){
 if(extensions.includes(s))return {rows:[]}
 try{
  if(env.SPORT_CENTER){
   const r=await getStub(env,s).fetch('https://center/'+s+'/'+key+(task==='archive'?'?archive=1':''))
   if(r.ok){
    const {due,...data}=await r.json()
    if(due){
     const job=sync(env,s,key,data.rows,data.attempted,data.check,task,batch)
     if(ctx?.waitUntil)ctx.waitUntil(job)
     else await job
    }
    return data
   }
  }
 }catch{}
 return {rows:[],offline:true}
}
export async function sportAPI(request,env,ctx){
 const path=new URL(request.url).pathname
 const status=path.match(/^\/api\/center-status\/(FB|BB|VB|BS|IH|AF|TT|BV)$/)
 if(status){
  if(extensions.includes(status[1])){
   const cat=await catalog(env,status[1])
   return json({sport:status[1],revision:Date.parse(cat.asOf),lastAttempt:cat.checked,lastSuccess:cat.lastSuccess,
    source:'hourly',coverage:cat.coverage,checks:[]})
  }
  if(!env.SPORT_CENTER)return json({offline:true},503)
  return getStub(env,status[1]).fetch('https://center/'+status[1]+'/status')
 }
 const updates=path.match(/^\/api\/center-state\/(FB|BB|VB|BS|IH|AF|TT|BV)\/((?:19|20)\d\d-\d\d-\d\d|[A-Z0-9]{1,12}\/\d{4})$/)
 if(updates){
  const s=updates[1]
  let key=updates[2]
  if(key.includes('/')){
   const cat=await catalog(env,s),[code,y]=resolveSeason(cat,...key.split('/'))
   if(!cat.leagues[code]?.seasons?.[y])return absent()
   key=code+'/'+y
  }else if(!dateValid(key))return absent()
  return json(await changes(env,s,key,ctx))
 }
 const index=path.match(/^\/api\/catalog\/(FB|BB|VB|BS|IH|AF|TT|BV)$/)
 if(index)return json(await catalog(env,index[1]))
 const day=path.match(/^\/api\/day\/(FB|BB|VB|BS|IH|AF|TT|BV)\/((?:19|20)\d\d-\d\d-\d\d)$/)
 if(day&&dateValid(day[2])){
  const [,s,d]=day
  const [base,cat,patch]=await Promise.all([daily(env,s,d),catalog(env,s),changes(env,s,d,ctx)])
  return json({...mergeUpdates(base,patch.rows,cat),attempted:patch.attempted,changed:patch.changed,check:patch.check})
 }
 const season=path.match(/^\/api\/(league|details)\/([A-Z0-9]{1,12})\/(\d{4})$/)
 if(season){
  const [,type,k,year]=season
  const prefix=k.slice(0,2)
  for(const s of extensions.includes(prefix)?[prefix]:sports){
   const cat=await catalog(env,s),[code,y]=resolveSeason(cat,k,year),key=code+'/'+y,meta=cat.leagues[code]
   if(!meta?.seasons?.[y])continue
   const pack=meta.seasons[y].pack||meta.pack
   const packet=pack?(await read(env,'pack/'+pack))[key]:null
   const data=pack?packet?.[type]:await read(env,type+'/'+key)
   if(!data)return absent()
   const patch=await changes(env,s,key)
   if(type==='details'){
    if(!patch.rows.length)return json(data)
    const games={...data.games}
    const seasonData=packet?.league||await read(env,'league/'+key)
    for(const m of mergeUpdates(seasonData,patch.rows,cat).rows){
     const d=games[m.id]
     if(!m.observed||d&&!matches({...d,id:m.id,code,season:y},m))continue
     const {quotes,...facts}=m.observed
     games[m.id]={...(d||{id:m.id,home:m.home,away:m.away,code,season:y,date:m.date}),...facts,
      ...(d?.stats||facts.stats?{stats:{...d?.stats,...facts.stats}}:{}),
      ...(quotes?.length?{priceTrail:[...(d?.priceTrail||[]),...quotes]}:{})}
    }
    return json({...data,games})
   }
   return json(mergeUpdates(data,patch.rows,cat))
  }
 }
 return absent()
}
