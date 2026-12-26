// Offline tests for the public archive and per-sport SQLite overlays. Node 22+.
import assert from 'node:assert/strict'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {SportCenter,mergeUpdates} from '../worker/center/database.mjs'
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
   const ctx={storage:{transactionSync:fn=>fn(),sql:{exec(query,...args){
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
 assert(hits>0&&hits<=12)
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
}finally{
 Date.now=now;globalThis.fetch=network
 for(const o of objects.values())o.sql.close()
}
