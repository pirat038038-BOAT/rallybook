// Offline assertions by default. Pass --real to check retained ESPN events with curl.
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {espnDetail} from '../worker/center/espndetail.mjs'

const game={code:'E0',eventRef:'E0:101',date:'2025-10-02',utc:'2025-10-01T20:00:00Z',ft:[1,0],home:'North',away:'South'}
const team=(id,displayName)=>({id,displayName})
const home=team('11','North'),away=team('12','South')
const stat=(team,displayValue)=>({team,statistics:[{name:'totalShots',displayValue},{name:'bad',displayValue:1}]})
const comp={id:'101',date:game.utc,status:{type:{name:'STATUS_FULL_TIME',completed:true,state:'post'}},competitors:[
 {team:away,homeAway:'away',score:'0',linescores:[{displayValue:'0'},{displayValue:'0'}]},
 {team:home,homeAway:'home',score:'1',linescores:[{displayValue:'0'},{displayValue:'1'}]}]}
const goal={id:'1001',scoringPlay:true,period:{number:2},team:home,clock:{displayValue:"90'+3'"},participants:[{athlete:team('801','Sample')} ]}
const sample={header:{id:'101',uid:'s:600~l:700~e:101',league:{id:'700'},competitions:[comp]},
 gameInfo:{venue:{fullName:'Test stadium',capacity:11000},attendance:9200,officials:[{displayName:'<bad>',order:1}]},
 boxscore:{teams:[stat(away,'6'),stat(home,'9')]},keyEvents:[goal,goal,{...goal,id:'1002',shootout:true}]}
const read=async (m=game,data=sample)=>espnDetail(m,'FB',async (url,max,accept)=>{
 assert.match(url,/^https:\/\/site\.api\.espn\.com\/apis\/site\/v2\/sports\/soccer\/all\/summary\?event=\d+$/)
 assert.equal(accept,'application/json')
 assert.ok(max<=2500000)
 return JSON.stringify(data)
})
const good=await read()
assert.deepEqual(good.stats,{shots:[9,6]})
assert.equal(good.stadium,'Test stadium')
assert.equal(good.attendance,9200)
assert.equal(good.capacity,11000)
assert.equal(good.ref,undefined)
assert.equal(good.ft,undefined)
assert.deepEqual(good.events,[{name:'Sample',type:'goal',minute:90,time:'90+3',side:0}])
assert.deepEqual(good.teamInfo,[{fullName:'North'},{fullName:'South'}])
const profile=structuredClone(sample)
const src='https://a.espncdn.com/i/teamlogos/soccer/500/11.png'
Object.assign(profile.header.competitions[0].competitors[1].team,{
 fullName:'North FC',city:'North City',founded:1904,
 homeVenue:{fullName:'North Park',capacity:24000,address:{streetAddress:'1 Main St',city:'North City'}},
 logos:[{href:src,rel:['default']}]
})
Object.assign(profile.header.competitions[0].competitors[0].team,{location:'South Coast'})
const enriched=await read(game,profile)
assert.deepEqual(enriched.teamInfo,[{fullName:'North FC',city:'North City',founded:1904,stadium:'North Park',
 capacity:24000,venueAddress:'1 Main St, North City',logo:src},{fullName:'South'}])
assert.equal(enriched.stadium,'Test stadium')
for(const badURL of [src+'?x=2',src+'#id',src.replace('.com/','.com.invalid/'),src.replace('500/','../'),src.replace('https','http'),'javascript:alert(1)']){
 profile.header.competitions[0].competitors[1].team.logos[0].href=badURL
 assert.equal((await read(game,profile)).teamInfo[0].logo,undefined)
}
for(const patch of [{date:'2025-10-01'},{utc:'2025-10-01T21:30Z'},{home:game.away,away:game.home},
 {eventRef:'E0:999'},{ft:[0,1]},{code:'SP1',eventRef:'SP1:101'},{sourceId:'999'}]){
 assert.equal(await read({...game,...patch}),null)
}
const boxOnly=structuredClone(sample)
boxOnly.boxscore.teams[1].team={...home,logo:src}
boxOnly.boxscore.teams[0].team={...away,id:'987',logo:src}
assert.ok((await read(game,boxOnly)).teamInfo.every(x=>!x.logo))
boxOnly.boxscore.teams[0].team=away
assert.equal((await read(game,boxOnly)).teamInfo[0].logo,src)
assert.equal((await read(game,boxOnly)).teamInfo[1].logo,undefined)
const bad=structuredClone(sample)
bad.boxscore.teams[0].team=team('99','Other')
assert.equal((await read(game,bad)).stats,undefined)
const aet=structuredClone(sample),final=aet.header.competitions[0]
final.status.type.name='STATUS_FINAL_AET'
final.competitors[1].score='2'
final.competitors[0].linescores.push({displayValue:'0'},{displayValue:'0'})
final.competitors[1].linescores.push({displayValue:'1'},{displayValue:'0'})
const extra=await read(game,aet)
assert.deepEqual(extra.et,[2,0])
assert.deepEqual(extra.extraStats,{shots:[9,6]})
assert.equal(extra.stats,undefined)
assert.equal(await read({...game,ft:[2,0]},aet),null)
let requests=0
for(const eventRef of ['E0:1&event=2','E0:../','other:101',null]){
 assert.equal(await espnDetail({...game,eventRef},'FB',()=>{requests++}),null)
}
assert.equal(requests,0)
for(const request of [async()=>'{',async()=>null,async()=>{throw Error('temporary')}])assert.equal(await espnDetail(game,'FB',request),null)
console.log('PASS ESPN detail binding, Bangkok date, score, ET, ordering, sanitization and transport errors')

if(process.argv.includes('--real')){
 let calls=0
 const request=async (url,max)=>{calls++;return execFileSync('curl',['-fsS','--max-time','12',url],{encoding:'utf8',maxBuffer:max})}
 for(const [code,id,date,home,away,ft] of [
  ['EURO','703933','2024-06-30','England','Slovakia',[1,1]],
  ['G0021','401879789','2026-12-06','Krasnodar','Rubin Kazan',[1,0]],
  ['NBA','401909101','2026-12-26','Golden State Warriors','Denver Nuggets',[108,116]]
 ]){
  const bb=code==='NBA'
  const before=calls
  const data=await espnDetail({code,eventRef:code+':'+id,date,home,away,ft},bb?'BB':'FB',request)
  assert.equal(calls,before+1)
  assert.deepEqual(data?.teamInfo?.map(t=>t.fullName),[home,away])
  assert.ok(data.teamInfo.every(t=>t.logo?.startsWith('https://a.espncdn.com/i/teamlogos/')))
  assert.ok(data?.lineups?.every(s=>s.filter(p=>p.starter).length===(bb?5:11)))
  if(code==='EURO'){
   assert.deepEqual(data.et,[2,1])
   assert.ok(!data.stats&&data.extraStats.shots)
   assert.ok(data.events.some(e=>e.time==='90+5'))
  }else assert.ok(data.stats)
  console.log('PASS',code,home,away,data.stadium)
 }
}
