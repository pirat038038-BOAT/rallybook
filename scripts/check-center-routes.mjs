import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import worker from '../worker/independent.mjs'
const origin='https://sports.test.workers.dev'
const asset=path=>new URL('../dist'+path,import.meta.url)
const env={ASSETS:{fetch:async req=>{
 const path=new URL(req.url).pathname
 return new Response(readFileSync(asset(path)))
}}}
const call=(p,method='GET')=>worker.fetch(new Request(origin+p,{method}),env)
async function check(path,target,method='GET'){
 const res=await call(path,method)
 assert.equal(res.status,302,path)
 assert.equal(res.headers.get('location'),origin+'/sports-center.html?'+target,path)
 assert.equal(res.headers.get('cache-control'),'no-store')
}
const config=JSON.parse(readFileSync(new URL('../wrangler.independent.json',import.meta.url)))
for(const page of ['football-leagues','football-standings','football','basketball-center','volleyball-league-center','sports','sports-match','sport-center']){
 assert(config.assets.run_worker_first.includes('/'+page+'.html'),page)
}
for(const [name,s] of [['football','FB'],['basketball','BB'],['volleyball','VB'],['beachvolleyball','BV'],['baseball','BS'],['hockey','IH'],['americanfootball','AF'],['tabletennis','TT']]){
 await check('/sport-center.html?sport='+name,'sport='+s+'#overview')
 await check('/sports.html?sport='+name+'&date=2026-12-26','sport='+s+'&day=2026-12-26#day','HEAD')
 await check('/sports-match.html?sport='+name+'&date=2026-12-26&id=ABC-123&side=a','sport='+s+'&day=2026-12-26&game=ABC-123&side=a#day')
}
for(const [name,s] of Object.entries({"futsal": "FS", "snooker": "SN", "chess": "CH", "mma": "MMA", "boxing": "BOX", "muaythai": "MT", "handball": "HB", "rugby": "RG", "cricket": "CR"})){
 await check('/sport-center.html?sport='+name,'sport='+s+'#overview')
 await check('/sports-match.html?sport='+name+'&date=2026-12-26&id=abc','sport='+s+'&day=2026-12-26&game=abc#day')
 for(const k of [s,name]){
  const page=await call('/sports-center.html?sport='+k)
  assert.equal(page.status,200)
  assert.match(await page.text(),/extra-center\.js/)
 }
}
await check('/football-leagues.html','sport=FB#catalog?sport=FB')
await check('/football-standings.html','sport=FB#catalog?sport=FB&has=ranked')
const key=encodeURIComponent(JSON.stringify(['England','senior','Premier League']))
await check('/football-leagues.html?league='+key+'&season=2026&tab=standings','sport=FB#league/E0/2627')
await check('/football-leagues.html?league='+key+'&season=2026&tab=teams&team=Arsenal','sport=FB#team/E0/2627/Arsenal')
await check('/football-leagues.html?league='+key+'&season=2026&tab=teams&team=Missing','sport=FB#competition/E0/2627')
await check('/football-leagues.html?league=FAKE&season=2026&tab=teams&team=Arsenal','sport=FB#catalog?sport=FB&q=FAKE')
await check('/basketball-center.html?league=BB0001&view=upcoming&season=2026','sport=BB#league/NBA/2026?view=next')
await check('/volleyball-league-center.html?league=VB_ITA_M_01&view=standings&season=2026','sport=VB#league/VBM/2026')
await check('/sports.html?sport=football&date=2026-02-30&url=https://other.test','sport=FB#day')
await check('/sports.html?sport=basketball&layout=table','sport=BB#day')
await check('/sports.html?sport=football&layout=other','sport=FB#day')
for(const page of ['/sports.html?sport=football&layout=table','/sports.html?sport=football&layout=table&date=2027-01-01','/sports-center.html?sport=FB','/sports.html?sport=badminton','/sport-center.html?sport=tennis','/api/data/football-leagues.html']){
 const response=await call(page)
 assert.equal(response.status,200,page)
 assert.equal(response.headers.has('location'),false)
}
assert.equal((await call('/football-leagues.html','POST')).status,405)
console.log('PASS legacy sport, daily, match, V13, NBA and volleyball routes, API and unrelated sports preserved')
