// Offline tests of score, detail and archival freshness boundaries. Node >=22.
import assert from 'node:assert/strict'
import {DatabaseSync} from 'node:sqlite'
import {SportCenter} from '../worker/center/database.mjs'
import {latest} from '../worker/center/live.mjs'
const db=new DatabaseSync(':memory:')
const sql={databaseSize:7168,exec(query,...params){
 const st=db.prepare(query)
 if(query.startsWith('SELECT'))return {toArray:()=>st.all(...params)}
 const out=st.run(...params)
 return {rowsWritten:out.changes}
}}
const object=new SportCenter({storage:{sql,transactionSync:f=>f()}},{})
const get=async (key,body)=>{
 const response=await object.fetch(new Request('https://center/FB/'+key,body?{method:'POST',body:JSON.stringify(body)}:{}))
 assert.equal(response.status,200)
 return response.json()
}
const origin=Date.now,network=globalThis.fetch
const today='2026-12-26',slot=Date.parse(today+'T14:00:00Z')
let stamp=slot
async function submit(day,fields,rows=[]){
 const started=await get(day+(fields.task==='archive'?'?archive=1':''))
 assert.equal(started.due,true)
 assert.equal(started.attempted,stamp)
 const report={at:stamp,task:'current',status:'no_changes',boardRequests:1,validBoards:0,...fields}
 await get(day,{stamp,rows,report})
 return get('status')
}
try{
 Date.now=()=>stamp
 const game={id:'E0/2627/1',code:'E0',season:'2627',date:today,home:'A',away:'B',ft:[2,0]}
 let status=await submit(today,{validBoards:1,boardUpdates:1},[game])
 assert.equal(status.lastSuccess,slot)
 assert.equal(status.lastChange,slot)
 assert.equal(status.sqliteBytes,7168)
 stamp+=120000
 status=await submit(today,{validBoards:1,boardUpdates:1},[game])
 assert.equal(status.lastSuccess,stamp)
 assert.equal(status.lastChange,slot,'unchanged payload must not change revision')
 const confirmed=stamp
 for(let i=1;i<=2;i++){
  stamp+=120000
  status=await submit(today,{received:2,detailRequests:1,details:1})
  assert.equal(status.health.current.misses,i)
  assert.equal(status.lastSuccess,confirmed,'a valid detail alone must not renew the scoreboard')
  assert.equal(status.health.details.lastSuccess,stamp)
 }
 const failed=stamp
 stamp+=1000
 status=await submit('2026-12-25',{task:'calendar',validBoards:1})
 assert.equal(status.health.calendar.lastSuccess,stamp)
 stamp+=1000
 status=await submit('2026-01-01',{task:'archive',boardRequests:0,details:1,detailRequests:1,detailUpdates:1},
   [{...game,id:'E0/2627/2',date:'2026-01-01'}])
 assert.equal(status.health.archive.lastSuccess,stamp)
 assert.equal(status.lastAttempt,failed)
 assert.equal(status.lastSuccess,confirmed)
 assert.equal(status.lastChange,slot)
 assert.equal(status.revision,stamp)
 stamp+=120000
 status=await submit(today,{validBoards:1})
 assert.equal(status.health.current.misses,0)
 stamp=Date.parse(today+'T17:00:00Z')
 status=await get('status')
 assert.equal(status.today,'2026-12-27')
 assert.equal(status.lastSuccess,0)
 assert.equal(status.lastAttempt,0)
 const tomorrow='2026-12-27'
 assert((await get(tomorrow)).due)
 stamp+=91000
 assert.equal((await get('status')).health.current.misses,1)
 assert((await get(tomorrow)).due)
 stamp+=91000
 assert.equal((await get('status')).health.current.misses,2)
 await submit(tomorrow,{validBoards:1})
 assert.equal((await get('status')).health.current.misses,0)
 const league={sport:'FB',seasons:{2627:{first:today,last:today}}}
 const body={id:'42',uid:'s:600~l:700~e:42',date:today+'T03:00:00Z',competitions:[{id:'42',
   competitors:['home','away'].map((homeAway,i)=>({homeAway,team:{displayName:['Arsenal','Liverpool'][i]},score:'1'})),
   status:{type:{name:'STATUS_FINAL',completed:true}}}]}
 for(const [payload,valid] of [['Bad Gateway',false],['{}',false],['{"events":[]}',false],
   [JSON.stringify({events:[{...body,competitions:[]}]}),false],
   [JSON.stringify({events:[{...body,date:'2026-12-25T00:00:00Z'}]}),false],
   [JSON.stringify({events:[body]}),true]]){
  globalThis.fetch=async()=>new Response(payload)
  const report={}
  await latest([],today,'FB',{leagues:{E0:league}},report)
  assert(report.downloaded>0)
  assert.equal(report.validBoards>0,valid,payload)
 }
 console.log('PASS score validation, last confirmed day, interrupted updates, repeated misses, separate detail/archival revisions, Bangkok midnight')
}finally{
 Date.now=origin;globalThis.fetch=network;db.close()
}
