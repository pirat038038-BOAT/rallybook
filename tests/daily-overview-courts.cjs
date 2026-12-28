// Offline comparison with the actual home-page reader, including an unavailable archive.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const file=name=>fs.readFileSync(path.join(__dirname,'../dist',name),'utf8')
const html=file('daily-overview.html')
const script=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('</script>'))
function part(from,to){
 const a=script.indexOf(from),b=script.indexOf(to,a)
 assert(a>=0&&b>a,from)
 return script.slice(a,b)
}
const window={}
new Function('window',file('sports-home-games.js'))(window)
const api=new Function('window',part('const SPORTS=','const $=id')+
 part('const courtSports=','let courts;')+part('function snapshotPriceState','function matchFilter')+
 part('function directoryGroups','function directoryFilter')+part('function inspectFixtureQuality','function qualitySummary')+
 'return {courtBoard,courtSummary,readCourt,getRows,directoryGroups,qualityRows}')(window)
const day='2026-12-28',checkedAt=day+'T01:00:00Z',now=Date.parse(day+'T03:00:00Z')
const entry={checkedAt,matches:2,tournaments:2,connectionStatus:'partial'}
const feeds={core:{data:{sports:Object.fromEntries(['football','basketball','volleyball'].map(s=>[s,{dates:{[day]:entry}}]))}}}
async function check(sport,code,ft){
 const game={id:code+'/2026/1',date:day,utc:'2026-12-27T17:00:00Z',code,home:'A',away:'B',ft}
 const board={rows:[game],leagues:{[code]:{name:'League',country:'Italy',gender:'Women'}}}
 window.rbArchive={daily:async(k,d)=>{assert.equal(k,code);assert.equal(d,day);return board},catalog:async()=>({leagues:{}})}
 const home=await window.RallybookHomeGames.read(sport,day)
 const projection=await api.readCourt(sport,day)
 const groups=api.directoryGroups(sport,projection),row=groups[0].fixtures[0]
 assert.equal(row.time,'00:00')
 assert.equal(row.id,home.matches[0].id)
 assert.equal(row.status,home.matches[0].state)
 assert.equal(row.score.replace(' : ',' – '),home.matches[0].score)
 assert.equal(row.gender,'women')
 const base=api.getRows(feeds,day,now),raw=base.find(r=>r.id===sport)
 const summary=api.courtSummary(base,{[sport]:projection,football:projection})
 assert.deepEqual(summary.find(r=>r.id===sport),{...raw,matches:home.matches.length,tournaments:1})
 assert.equal(summary.find(r=>r.id==='football').matches,2)
 assert.equal(raw.stamp,checkedAt)
 assert.equal(raw.state,'partial')
 assert.equal(raw.stale,true)
 const rawGroups=api.directoryGroups(sport,{matches:['first','alias'].map(id=>({
  id,a:'A',b:'B',competition:'League',status:'scheduled',prices:[1.6,2.1],priceInfo:{provider:'book'}
 }))})
 const [audit]=api.qualityRows([raw],new Map([[sport,{groups,rawGroups}]]),now)
 assert.equal(audit.delta,0)
 assert.equal(audit.prices.both,2)
 assert.equal(audit.age,120)
 assert.equal(api.qualityRows([raw],new Map([[sport,{groups,rawGroups:undefined}]]),now)[0].actual,null)
 const retained=api.courtBoard(sport,day,{...board,rows:[{...game,ft:null}]},now)
 assert.equal(retained.matches[0].status,'unconfirmed')
 for(const rows of [[],[game,game],[{...game,date:'2026-12-27'}],[{...game,utc:day+'T18:00Z'}],[{...game,ft:[1,null]}]]){
  assert.equal(api.courtBoard(sport,day,{...board,rows}),null)
 }
 window.rbArchive.daily=async()=>{throw Error('Offline')}
 assert.equal(await api.readCourt(sport,day),null)
 assert.deepEqual(api.courtSummary(base,{[sport]:null}),base)
}
;(async()=>{
 await check('volleyball','VB',[3,0])
 await check('basketball','BB',[103,90])
 assert.equal(await api.readCourt('football',day),null)
 console.log('PASS: Daily Overview matches Center for BB/VB, retains source receipts and odds, rejects invalid and unavailable boards.')
})().catch(e=>{console.error(e);process.exitCode=1})
