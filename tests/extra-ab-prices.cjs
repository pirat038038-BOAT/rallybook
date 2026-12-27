// Exercise the public UI's exact selection and export functions on all nine feeds.
const fs = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const zlib = require('node:zlib')
const js = fs.readFileSync('dist/center/extra-center.js','utf8')
const body = js.slice(js.indexOf('const markets='),js.indexOf('function preview('))
const {primary,abExport} = vm.runInNewContext(body+'\n;({primary,abExport})',{
  formatter: () => null, ended: m => m.status === 'completed',
})
const q = (market,prices,phase='pre') => ({market,prices,phase,checkedAt:'2026-01-03T13:45:00Z'})
const sample = (...quotes) => ({quotes,status:'completed'})
const x=q('1x2',[1.85,3.5,2.15])
const h=q('ha',[1.78,2.30],'close')
const other=[q('dc',[1.5,1.6,1.7]),q('ah',[1.86,2.17]),q('ou',[1.95,1.95])]
assert.deepEqual([...abExport(sample(...other))],Array(11).fill(''))
assert.deepEqual([...abExport(sample(...other,x))].slice(1,4),x.prices)
assert.deepEqual([...abExport(sample(x,h,...other))].slice(1,4),[1.78,'',2.3])
assert.equal(primary(sample(q('ha',[3,2],'open'),h)),h)
const inPlay=q('ha',[2.15,1.55],'live')
assert.equal(primary({quotes:[x,inPlay],status:'live'}),inPlay)
for(const id of ['futsal','snooker','chess','mma','boxing','muaythai','handball','rugby','cricket']){
 const {matches}=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/center-feeds/EX-'+id+'.json.gz')))
 let hits=0
 for(const m of matches){
  const output=abExport(m), pick=primary(m)
  assert.equal(output.length,11)
  if(!pick){
   assert(!m.quotes?.some(q=>['ha','1x2'].includes(q.market)))
   assert(output.every(v=>v===''))
   continue
  }
  assert(m.quotes.includes(pick))
  assert(['ha','1x2'].includes(pick.market))
  assert.equal(output[1],pick.prices[0])
  assert.equal(output[2],pick.market==='1x2'?pick.prices[1]:'')
  assert.equal(output[3],pick.prices.at(-1))
  assert.equal(output[4],pick.book)
  assert.equal(output[9],pick.checkedAt)
  assert.equal(output[10],pick.source)
  hits++
 }
 assert(hits>0)
 console.log('PASS',id,hits,'of',matches.length)
}
