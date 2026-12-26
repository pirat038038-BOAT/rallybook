// Local validation on immutable public matches. No requests unless --online.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {vbDetail} from '../worker/center/vbdetail.mjs'

const get=name=>JSON.parse(gunzipSync(readFileSync(new URL('../dist/center/data/'+name+'.json.gz',import.meta.url))))
const clubs=['VBM','VBW','VX0003','VX0004','VX0005','VX0355','VX0356','VX0357','VX0358']
const game=get('league/VBM/2026').rows[0]
let hits=0
const none=async()=>{hits++;return null}
for(const fixture of [{...game,eventRef:'VBM:2?bad=3'},{...game,eventRef:'VBW:747983'},{...game,code:'Z'},null]){
 assert.equal(await vbDetail(fixture,'VB',none),null)
}
assert.equal(await vbDetail(game,'BB',none),null)
assert.equal(hits,0)
assert.equal(await vbDetail(game,'VB',none),null)
assert.equal(hits,1)
assert.equal(await vbDetail(game,'VB',async()=>'<div>Unavailable</div>'),null)
console.log('Verified host, sport, ID and empty-response guards')
if(process.argv.includes('--online')){
 for(const code of clubs){
  const year=code==='VX0355'?'2025':'2026',key=code+'/'+year
  const local=get('league/'+key).rows[0],expected=get('details/'+key).games[local.id]
  let doc
  const data=await vbDetail(local,'VB',async(url,max,accept)=>{
   if(!/^https:\/\/(?:ww2\.legavolley\.it|ww5\.legavolleyfemminile\.it)\/TabellinoGara_i\.asp\?IdGara=\d+(?:&HT=1)?$/.test(url))throw Error()
   const r=await fetch(url,{headers:{accept},redirect:'error',signal:AbortSignal.timeout(12000)})
   if(!r.ok)throw Error()
   const bytes=await r.arrayBuffer()
   if(bytes.byteLength>max)throw Error()
   doc=new TextDecoder(/(?:iso-8859-1|windows-1252)/i.test(r.headers.get('content-type'))?'windows-1252':'utf-8').decode(bytes)
   return doc
  })
  assert.ok(doc,'No provider document '+key)
  assert.ok(data?.lineups,'Missing complete lineups '+key)
  assert.deepEqual(data.lineups,expected.lineups)
  assert.deepEqual(data.periods,expected.periods)
  assert.deepEqual(data.setMinutes,expected.setMinutes)
  assert.deepEqual(data.stats,expected.stats)
  assert.equal(data.attendance,expected.attendance)
  assert.equal(data.ref,expected.ref)
  assert.doesNotMatch(JSON.stringify(data),/https?:|www\.|<|>/i)
  const wrong=[{date:'2000-01-01'},{eventRef:code+':111'},{ft:[0,0]},{home:local.away,away:local.home},{home:'Unknown team'}, {periods:[[0,0]]}]
  for(const patch of wrong)assert.equal(await vbDetail({...local,...patch},'VB',async()=>doc),null)
  console.log(local.id,data.lineups.map(t=>t.length),data.stadium,Object.keys(data.stats).length)
 }
}
