// Offline tests for the public archive and per-sport SQLite overlays. Node 22+.
import assert from 'node:assert/strict'
import hourly from '../dist/center/hourly.js'
import {runInNewContext} from 'node:vm'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {SportCenter,mergeUpdates} from '../worker/center/database.mjs'
import {plan,historicalDay,combineFacts,mergeScore} from '../worker/center/jobs.mjs'
import worker from '../worker/independent.mjs'
const dataRoot=new URL('../dist/center/data/',import.meta.url)
const read=path=>readFileSync(new URL(path,dataRoot))
const date='2026-12-26'
const original=JSON.parse(gunzipSync(read('months/2026-12.json.gz')))[date]
const scheduled=original.FB.rows.find(x=>x.code==='E0'&&x.eventRef&&!x.ft)
assert(scheduled)
const objects=new Map(),tasks=[]
const env={
 ASSETS:{async fetch(req){
  const key=new URL(req.url).pathname.split('/center/data/')[1]
  try{return new Response(read(key))}catch{return new Response(null,{status:404})}
 }},
 SPORT_CENTER:{idFromName:n=>n,get(name){
  if(!objects.has(name)){
   const sql=new DatabaseSync(':memory:')
   const ctx={storage:{transactionSync(fn){
    sql.exec('BEGIN')
    try{const result=fn();sql.exec('COMMIT');return result}
    catch(error){sql.exec('ROLLBACK');throw error}
   },sql:{exec(query,...args){
    const statement=sql.prepare(query)
    if(query.startsWith('SELECT'))return {toArray:()=>statement.all(...args)}
    return statement.run(...args)
   }}},waitUntil:task=>tasks.push(task)}
   const obj=new SportCenter(ctx,env)
   objects.set(name,{sql,fetch:(path,init)=>obj.fetch(new Request(path,init))})
  }
  return objects.get(name)
 }}
}
const call=(path,method='GET')=>worker.fetch(new Request('https://example.test/api/'+path,{method}),env)
const get=async path=>{const r=await call(path);assert.equal(r.status,200,path);return r.json()}
const now=Date.now,network=globalThis.fetch
try{
 Date.now=()=>Date.parse(date+'T16:55:00Z')
 let hits=0
 globalThis.fetch=async url=>{
  hits++
  assert.equal(new URL(url).host,'site.api.espn.com')
  const event={id:scheduled.eventRef.split(':')[1],uid:'s:600~l:700~e:1',date:scheduled.utc,season:{type:2},
   competitions:[{competitors:[scheduled.home,scheduled.away].map((name,i)=>({homeAway:['home','away'][i],team:{id:'99999'+i,displayName:name},score:String(1-i)})),
    status:{type:{name:'STATUS_FULL_TIME',completed:true}}}]}
  return Response.json({events:[event]})
 }
 for(const [s,k,y] of [['FB','G0021','2026'],['BB','NBA','2026'],['VB','VBM','2026']]){
  const cat=await get('catalog/'+s),league=await get('league/'+k+'/'+y),details=await get('details/'+k+'/'+y)
  assert.equal(league.rows.length,cat.leagues[k].seasons[y].total)
  assert(Object.keys(details.games).length)
  assert.equal((await get('center-state/'+s+'/'+k+'/'+y)).rows.length,0)
 }
 assert.equal((await call('center-state/FB/2026-02-31')).status,404)
 assert.equal((await call('day/FB/'+date,'POST')).status,405)
 assert.equal((await call('center-state/BB/E0/2627')).status,404)
 const key='center-state/FB/'+date
 const started=await worker.fetch(new Request('https://example.test/api/'+key),env,{waitUntil:t=>tasks.push(t)})
 assert.equal(started.status,200)
 assert.equal(tasks.length,1)
 await Promise.all(tasks)
 const delta=await get(key)
 assert.equal(delta.rows.length,1)
 assert.equal(delta.check.status,'updated')
 assert.equal(delta.check.updated,1)
 assert.equal(delta.check.received,hits)
 assert.equal((await call(key,'POST')).status,405)
 assert.equal(delta.rows[0].id,scheduled.id)
 assert(hits>0&&hits<=15) // scoreboard plus up to three individual summaries
 const first=hits
 const next=await get('day/FB/'+date)
 assert.deepEqual(next.rows.find(r=>r.id===scheduled.id).ft,[1,0])
 assert.equal((await get('center-state/FB/E0/2627')).rows.length,1)
 assert.equal((await get('center-state/VB/VBM/2026')).rows.length,0)
 assert.equal(first,hits)
 const protectedRow={...scheduled,ft:[2,1],rank:[4,1]}
 const base={rows:[protectedRow]}
 assert.deepEqual(mergeUpdates(base,delta.rows,{}).rows[0].ft,[2,1])
 assert.deepEqual(mergeUpdates({rows:[scheduled]},[{...delta.rows[0],home:'Wrong'}],{}).rows[0],scheduled)
 console.log('PASS 3 sports, catalog, leagues, match details, dates, SQL records, throttle and score protection')
 for(const o of objects.values())o.sql.close()
 objects.clear()
 checkMerges()
 await checkSchedule()
 await checkIdentity()
}finally{
 Date.now=now;globalThis.fetch=network
 for(const o of objects.values())o.sql.close()
}

function checkMerges(){
 const at=Date.parse(date+'T06:00Z')
 const quote=n=>({phase:'live',at:new Date(at+n*60000).toISOString(),quotes:{DK:[2,3,4]}})
 const old={stats:{shots:[4,2],corners:[1,1]},lineups:[[{name:'Home'}],[{name:'Away'}]],
  quotes:[quote(0),quote(2)],stadium:'Original',ref:'Original official',attendance:90}
 const patch={stats:{shots:[5,3]},lineups:[[],[{name:'Away revised'}]],stadium:null,
  quotes:[quote(1),quote(2),{at:'invalid'}],capacity:100,unrecognized:'ignore'}
 const merged=combineFacts(old,patch)
 assert.deepEqual(merged,{...old,quotes:[quote(0),quote(1),quote(2)],capacity:100,
  stats:{shots:[5,3],corners:[1,1]},lineups:[old.lineups[0],patch.lineups[1]]})
 assert.deepEqual(combineFacts(merged,patch),merged)
 assert.deepEqual(old.stats.shots,[4,2])
 assert.equal(old.quotes.length,2)
 const trail=combineFacts(old,{quotes:Array.from({length:300},(_,i)=>quote(i))}).quotes
 assert.equal(trail.length,256)
 assert.deepEqual(trail[0],quote(0))
 assert.deepEqual(trail.at(-1),quote(299))
 const final={...scheduled,ft:[2,1],observed:old,rank:[1,4],rankSource:[null,{provider:'Test'}]}
 const incoming={...scheduled,ft:null,live:[0,0],clock:'2',rank:[2,6],observed:patch}
 const saved=mergeScore(final,incoming)
 assert.deepEqual(saved.ft,final.ft)
 assert.deepEqual(saved.rank,final.rank)
 assert.deepEqual(saved.rankSource,final.rankSource)
 assert.equal(saved.live,null)
 assert.equal(saved.clock,undefined)
 assert.deepEqual(saved.observed,merged)
 const wrong={...incoming,home:'Unrelated'}
 assert.deepEqual(mergeScore(final,wrong),wrong)
 assert.deepEqual(mergeUpdates({rows:[final]},[wrong],{}).rows,[final])
 const alias={...scheduled,id:scheduled.code+'/'+scheduled.season+'/e99999'}
 assert.equal(mergeUpdates({rows:[scheduled]},[alias],{leagues:{[alias.code]:{seasons:{[alias.season]:{}}}}}).rows.length,1)
 console.log('PASS rank, final score, bench, statistics, quote ordering, deduplication, retention and fixture isolation')
}

async function checkSchedule(){
 const sports=['FB','BB','VB'],tick=120000,day=86400000,start=Date.parse('2028-01-02T10:00:00Z')
 const today='2028-01-02',archive='2027-12-23',codes={FB:'E0',BB:'NBA',VB:'VBM'}
 const times=Array.from({length:30},(_,i)=>start+i*tick)
 const slots=times.map(plan)
 assert.equal(plan(Date.parse('2028-01-02T16:59:59Z')).today,today)
 assert.equal(plan(Date.parse('2028-01-02T17:00:00Z')).today,'2028-01-03')
 for(const [i,sport] of sports.entries()){
  const first=plan(Date.parse('2026-12-31T17:00:00Z')+i*tick)
  assert.equal(first.sport,sport)
  assert.equal(first.today,'2027-01-01')
  assert.equal(first.secondary,'2027-01-02')
 }
 for(const sport of sports){
  const dates=slots.filter(x=>x.sport===sport).map(x=>(Date.parse(x.secondary)-Date.parse(today))/day)
  assert.equal(dates[0],1)
  assert.deepEqual(dates.sort((a,b)=>a-b),[-3,-2,-1,1,2,3,4,5,6,7])
 }
 const history={detailDays:[archive,'2027-12-29','2027-12-30',today,'2028-01-05']}
 assert.deepEqual([0,1,2].map(i=>historicalDay(history,today,i)),[archive,'2027-12-29',archive])
 assert.equal(historicalDay({},today,0),null)
 // Two synthetic fixtures per sport. The historical fixture is already final.
 // The present-day fixture must be scored through the appropriate network adapter.
 const assets=new Map(),byId=new Map(),months={},boards={}
 const scores={FB:[2,1],BB:[105,101],VB:[3,0]}
 for(const [i,sport] of sports.entries()){
  const code=codes[sport],season='2027',key=code+'/'+season
  const league={name:code,sport,seasons:{[season]:{first:archive,last:today,total:2}}}
  assets.set('catalog/'+sport,{leagues:{[code]:league},detailDays:[archive],leagueAliases:{['OLD'+sport]:{code,seasons:{2026:season}}}})
  const rows=[today,archive].map((d,n)=>{
   const ref=String(80000+10*i+n)
   const m={id:key+'/'+n,code,season,home:'Home Team',away:'Away Team',utc:d+'T07:00:00.000Z',date:d,
    eventRef:code+':'+ref,ft:n?scores[sport]:null,live:null,rank:[3,7]}
   const month=months[d.slice(0,7)]??={}
   const page=month[d]??={}
   page[sport]={rows:[m],leagues:{[code]:{name:code,sport}}}
   byId.set(ref,{m,sport})
   if(!n)boards[sport]=ref
   return m
  })
  assets.set('league/'+key,{rows})
  assets.set('details/'+key,{games:{}})
 }
 for(const [k,v] of Object.entries(months))assets.set('months/'+k,v)
 let requests=[],unrecognized=[],assetsRead=0,internal=0
 env.ASSETS.fetch=async req=>{
  assetsRead++
  const key=new URL(req.url).pathname.split('/center/data/')[1].replace(/\.json\.gz$/,'')
  return assets.has(key)?Response.json(assets.get(key)):new Response(null,{status:404})
 }
 const getStub=env.SPORT_CENTER.get.bind(env.SPORT_CENTER)
 env.SPORT_CENTER.get=name=>{
  const stub=getStub(name)
  return {fetch(...args){internal++;return stub.fetch(...args)}}
 }
 globalThis.fetch=async url=>{
  const {hostname,pathname,searchParams}=new URL(url)
  requests.push(url)
  const board=pathname.endsWith('/scoreboard')
  const sport=pathname.includes('/basketball/')?'BB':'FB'
  const id=board?boards[sport]:searchParams.get('event')||searchParams.get('IdGara')
  const fixture=byId.get(id)
  if(hostname==='ww2.legavolley.it'&&fixture?.sport==='VB'){
   const {m}=fixture
   const tr=(...cells)=>'<tr>'+cells.map(v=>'<td>'+v+'</td>').join('')+'</tr>'
   const result=(name,wins)=>'<tr><td>'+name+'</td><td class="HighCol">'+wins+'</td></tr>'
   const team=name=>tr(name,'SET','PUNTI','BATTUTA')+tr('Totali squadra',...Array(16).fill('1'))
   const local=m.date.split('-').reverse().join('/')
   return new Response('?IdGara='+id+' '+tr('Stagione 2027/2028 - Regular Season SuperLega')+
    result(m.home,3)+result(m.away,0)+tr(local,'08:00','750','')+tr('Impianto','Example Arena')+
    [1,2,3].map(n=>tr(n,'20','','','','25-21')).join('')+team(m.home)+team(m.away))
  }
  if(hostname!=='site.api.espn.com'||fixture?.sport!==sport||!(board||pathname.endsWith('/summary'))){
   unrecognized.push(url);return new Response(null,{status:404})
  }
  if(board&&sport==='BB'&&!pathname.includes('/nba/'))return Response.json({events:[]})
  const {m}=fixture,bb=sport==='BB'
  const competitors=[m.home,m.away].map((displayName,i)=>({
   homeAway:i?'away':'home',team:{id:String(999000+i),displayName},score:String(scores[sport][i])}))
  const event={id,date:m.utc,league:{id:bb?'46':'700'},uid:'s:'+(bb?'40~l:46':'600~l:700')+'~e:'+id,
   season:{type:2},competitions:[{id,date:m.utc,competitors,status:{type:{name:'STATUS_FINAL',completed:true}}}]}
  // Simulate the same game appearing on two provider date pages and twice on one page.
  if(board)return Response.json({events:[event,event]})
  return Response.json({header:event,gameInfo:{venue:{fullName:'Example Arena'},attendance:750}})
 }
 const run=async stamp=>{
  Date.now=()=>stamp
  requests=[];assetsRead=internal=0
  const work=[]
  await worker.scheduled({cron:'*/2 * * * *',scheduledTime:stamp},env,{waitUntil:p=>work.push(p)})
  assert.equal(work.length,1)
  await Promise.all(work)
  assert.deepEqual(unrecognized,[])
  assert(requests.length+assetsRead+internal<=50,'Exceeded free Worker request budget')
 }
 for(const [i,sport] of sports.entries()){
  const stamp=times[i],slot=slots[i],key=codes[sport]+'/2027',status='center-status/'+sport
  assert.equal(slot.sport,sport)
  assert.equal((await get(status)).checks.length,0)
  await run(stamp)
  assert(requests.length>0)
  const first=await get(status)
  assert.equal(first.sport,sport)
  for(const k of ['lastAttempt','lastChange','lastSuccess','revision'])assert.equal(first[k],stamp,k)
  assert.equal(first.checks.length,3)
  const checks=Object.fromEntries(first.checks.map(r=>[r.day,r.check]))
  assert.equal(checks[today].task,'current')
  assert.equal(checks[slot.secondary].task,'calendar')
  assert.equal(checks[archive].task,'archive')
  for(const d of [today,archive]){
   assert.equal(checks[d].status,'updated',JSON.stringify(checks[d]))
   assert.equal(checks[d].details,1)
   assert.equal(checks[d].updated,1)
  }
  const count=()=>objects.get('scores-'+sport).sql.prepare('SELECT COUNT(*) AS n FROM observations').get().n
  assert.equal(count(),2)
  await run(stamp)
  assert.equal(requests.length,0)
  assert.deepEqual(await get(status),first)
  for(const path of [status,'center-state/'+sport+'/'+today,'day/'+sport+'/'+today,'catalog/'+sport,'league/'+key,'details/'+key]){
   assert.equal((await call(path,'POST')).status,405)
  }
  assert.equal(await (await call(status,'HEAD')).text(),'')
  assert.deepEqual(await get(status),first)
  const league=await get('league/'+key),detail=await get('details/'+key)
  assert.equal(league.rows.length,2)
  assert.equal(new Set(league.rows.map(m=>m.id)).size,2)
  for(const m of league.rows){
   assert.deepEqual(m.ft,scores[sport])
   assert.deepEqual(m.rank,[3,7])
   assert.equal(detail.games[m.id].attendance,750)
   assert.equal(detail.games[m.id].stadium,'Example Arena')
   const page=await get('day/'+sport+'/'+m.date)
   assert.equal(page.rows.length,1)
   assert.equal(page.rows[0].id,m.id)
   assert.deepEqual(page.rows[0].ft,m.ft)
  }
  await run(stamp+3*tick)
  assert(requests.length>0)
  const later=await get(status)
  assert.equal(later.lastAttempt,stamp+3*tick)
  assert.equal(later.revision,stamp)
  assert.equal(later.checks.find(c=>c.day===today).check.status,'no_changes')
  assert.equal(count(),2)
  const alias='OLD'+sport+'/2026'
  const original=league.rows.find(m=>m.date===today)
  const other={...original,id:key+'/e'+boards[sport],observed:{capacity:7654}}
  objects.get('scores-'+sport).sql.prepare('INSERT INTO observations VALUES(?,?,?,?,?,?)')
   .run(other.id,today,other.code,other.season,stamp-1,JSON.stringify(other))
  const aliasData=await get('league/'+alias)
  assert.equal(aliasData.rows.length,2)
  const item=aliasData.rows.find(g=>g.id===original.id)
  assert.equal(item.observed.capacity,7654)
  assert.equal(item.observed.attendance,750)
  assert.equal((await get('center-state/'+sport+'/'+alias)).rows.length,2)
  const aliasDetails=await get('details/'+alias)
  assert(!aliasDetails.games[other.id])
  assert.equal(aliasDetails.games[original.id].capacity,7654)
  const stale=await getStub('scores-'+sport).fetch('https://center/'+sport+'/'+today,{
   method:'POST',body:JSON.stringify({stamp,rows:[],report:{status:'late'}})})
  assert.equal(stale.status,409)
  assert.deepEqual(await get(status),later)
 }
 assert.equal((await call('center-status/XX')).status,404)
 console.log('PASS Bangkok calendar, 3-sport cron, mock provider reads and SQLite enrichment, status, read-only API, retries and stale writes')
}
async function checkIdentity(){
 const fixtures=[['FB','E0','football'],['BB','NBA','basketball'],['VB','VBM','volleyball']]
 for(const [sport,code,folder] of fixtures){
  const key=code+'/2026',e=key+'/e1001'
  const catalog={leagues:{[code]:{seasons:{2026:{}}}},leagueAliases:{OLD:{code,seasons:{2025:'2026'}}}}
  const base={code,season:'2026',rows:[{code,id:key+'/175',season:'2026',date,home:'Team A',away:'Team B',eventRef:code+':1001',rank:[7,8],ft:null}]}
  const canonical=base.rows[0],patch={...canonical,id:e,ft:[3,0],rank:[12,13],updatedAt:1000,observed:{attendance:108}}
  const merged=mergeUpdates(base,[patch],catalog).rows
  assert.equal(merged.length,1)
  assert.equal(merged[0].id,canonical.id)
  assert.deepEqual(merged[0].rank,[7,8])
  assert.deepEqual(merged[0].ft,[3,0])
  assert.equal(merged[0].observed.attendance,108)
  for(const bad of [{home:canonical.away,away:canonical.home},{home:'Other team'},{date:'2026-12-27'},{eventRef:code+':1002'},{id:canonical.id,eventRef:code+':1002'}]){
   assert.deepEqual(mergeUpdates(base,[{...patch,...bad}],catalog).rows,base.rows)
  }
  const final={...canonical,ft:[1,3]}
  assert.deepEqual(mergeUpdates({rows:[final]},[patch],catalog).rows,[final])
  const native={...canonical,eventRef:undefined,nativeId:'source-'+folder+'-91',id:key+'/e12345678901'}
  const other={...native,id:key+'/abcd'}
  const unique=mergeUpdates({rows:[native,other]},[],catalog).rows
  assert.equal(unique.length,1)
  assert.equal(unique[0].id,native.id)
  assert.equal(mergeUpdates({rows:[native,{...other,nativeId:'source-'+folder+'-92'}]},[],catalog).rows.length,2)
  if(sport!=='VB'){
   const start=date+'T07:00:00Z'
   const same={...canonical,utc:start}
   const match={date,start,status:'completed',score:[3,0],checkedAt:date+'T10:00:00Z',
    a:canonical.home,b:canonical.away,provider:'ESPN',id:'espn-'+folder+'-1001'}
   const run=matches=>hourly.reconcile(sport,date,[same],{date,sport:folder,matches})
   assert.equal(run([match,match]).length,1)
   assert.equal(run([{...match,a:'Wrong team'}]).length,0)
   assert.equal(run([match,{...match,score:[0,1]}]).length,0)
  }
  const window={}
  const urls={
   ['/api/data/center/data/catalog/'+sport+'.json.gz']:catalog,
   ['/api/data/center/data/league/'+key+'.json.gz']:base,
   ['/api/data/center/data/details/'+key+'.json.gz']:{games:{[canonical.id]:{date}}},
   ['/api/center-state/'+sport+'/'+key]:{rows:[patch]},
   ['/api/center-state/'+sport+'/'+date]:{rows:[patch]},
   ['/api/data/center/data/months/2026-12.json.gz']:{[date]:{[sport]:{rows:base.rows}}}
  }
  const context={window,TextDecoder,AbortSignal,fetch:async path=>Response.json(urls[path]||{},{status:path in urls?200:404})}
  runInNewContext(readFileSync(new URL('../dist/center-data.js',import.meta.url),'utf8'),context)
  const redirected=await window.rbArchive.query('/api/league/OLD/2025',sport)
  const details=await window.rbArchive.query('/api/details/OLD/2025',sport)
  const daily=await window.rbArchive.daily(sport,date)
  assert.equal(details.games[canonical.id].date,date)
  for(const doc of [redirected,daily]){
   assert.equal(doc.rows.length,1)
   assert.equal(doc.rows[0].id,canonical.id)
   assert.equal(doc.rows[0].observed.attendance,108)
   assert.equal(doc.rows[0].ft.join(','),'3,0')
  }
 }
 console.log('PASS 3 sports, canonical IDs, paired identities, doubleheaders, conflicting finals, browser aliases and SQL alias details')
}
