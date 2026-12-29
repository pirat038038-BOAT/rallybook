// Offline drill-down from season totals to player sheets, including incomplete evidence.
const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {join}=require('node:path')
const {runInNewContext}=require('node:vm')
const code=readFileSync(join(__dirname,'../dist/center/football-career.js'),'utf8')
const game={aId:'1',bId:'2',a:'North',b:'South',score:[2,1],day:'2025-09-14',league:'Premier League',season:'2025/26'}
const packets={
 index:{coverage:{matchesWithSheets:8,confirmed:6,playersWithPlayed:1,profiles:1,teamsWithSheets:2,
  competitionsWithSheets:3,covered:3,expected:6,coverage:50,gap:3,excess:0},teams:{1:{name:'North',feeds:['eng.1']},2:{name:'South',feeds:['eng.1']}},people:{7:{name:'Test Player',teams:['1','2'],sheets:[['1','2023/24',1],['2','2023/24',3]]}},
  totals:{7:[['1','2025-26','eng.1',8,'M',{apps:4,subs:1},'','2025'],['1','2024-25','eng.1',8,'M',{apps:2},'','2024']]}},
 transfers:{players:{}},
 games:{games:[
  {...game,id:'1',feed:'eng.1',league:'English Premier League',season:'2025',archiveIds:['E0/2526/1']},
  {...game,id:'E0/2526/2'}, {...game,id:'FAC/2526/3',league:'Cup'},
  {...game,id:'4',feed:'eng.1'}, {...game,id:'5',feed:'eng.1'},
  {...game,id:'6',feed:'eng.1'}, {...game,id:'7',feed:'uefa.champions',season:'2024/25'},
  {...game,id:'8',feed:'eng.1',season:'2023/24'}],
  logs:{7:['starter','sub','starter','starter','unused','played','starter','listed'].map((role,i)=>[i,Number(i===3),{role}])}}
}
const context={window:{},document:{},URLSearchParams,TextDecoder,fetch:async path=>{
 const key=path.match(/football-(\w+)\.json/)[1]
 return {ok:true,arrayBuffer:async()=>Buffer.from(JSON.stringify(packets[key]))}
}}
runInNewContext(code,context)
const fields={},nodes={}
const host={
 isConnected:true,classList:{add(){}},addEventListener(){},querySelectorAll(){return []},
 insertAdjacentHTML(_,text){
  this.innerHTML+=text
  for(const [,key,options] of text.matchAll(/<select data-fc="(\w+)">([\s\S]*?)<\/select>/g))
   fields[key]={value:options.match(/value="([^"]*)" selected/)?.[1]||''}
 },
 querySelector(selector){
  const key=selector.match(/data-fc="(\w+)"/)?.[1]
  return key?fields[key]:nodes[selector]??={}
 }
}
const open=q=>context.window.rbFootballCareer.mount(host,new URLSearchParams(q))
const href=tag=>new URL(tag.match(/href="([^"]+)"/)[1].replaceAll('&amp;','&'),'https://example.test').searchParams
async function test(){
 packets.days={'2025-09-14':['1','E0/2526/1']}
 const ref={code:'FB',date:'2025-09-14',id:'espn-football-1'}
 const rows=[ref,{...ref,id:'E0/2526/1'},{...ref,id:'1'},{...ref,date:'2025-09-15'},{...ref,code:'BB'}]
 await context.window.rbFootballCareer.addReports(rows)
 assert.deepEqual(rows.map(x=>x.fcReport),['1','E0/2526/1',undefined,undefined,undefined])
 const totals=await open({athlete:'7',fcClub:'1',fcTab:'seasons'})
 assert.equal(totals()[1][3],4)
 assert.match(host.innerHTML,/ดูแมตช์ 3/)
 assert.match(host.innerHTML,/ยอดสรุป 4 นัด/)
 assert.match(host.innerHTML,/player\/matches\/_\/id\/7\/season\/2024/)
 assert.match(host.innerHTML,/fcLeague=eng.fa/)
 const links=[...host.innerHTML.matchAll(/<a data-nav class="fc-(?:watch|count)" [^>]*>/g)].map(([tag])=>href(tag))
 const scope=links[0]
 assert.equal(scope.get('fcTeam'),'1')
 assert.equal(scope.get('fcLeague'),'eng.1')
 assert.equal(scope.get('fcYear'),'2025/26')
 const all=await open(scope)
 assert.equal(all().length,4) // header + starter, sub, played with unknown role
 assert(all().slice(1).every(r=>r[3]==='North'&&r[1]==='2025/26'))
 assert(!nodes['[data-rows]'].innerHTML.includes('สำรองไม่ได้ลง'))
 for(const status of ['starter','sub']){
  const csv=await open(links.find(l=>l.get('fcRole')===status))
  assert.equal(csv().length,2)
  assert.equal(csv()[1][7],status==='sub'?'สำรองลงสนาม':'ตัวจริง')
 }
 const empty=await open({...Object.fromEntries(scope),fcYear:'2024/25'})
 assert.equal(empty().length,1)
 assert.match(nodes['[data-rows]'].innerHTML,/ยังไม่มีนัด/)
 const sheet=await open({fcMatch:'E0/2526/1',fcFocus:'7',fcYear:'2025/26',fcTeam:'1',fcLeague:'eng.1',fcRole:'starter'})
 assert(sheet().length>0)
 assert.match(host.innerHTML,/fc-pick chosen/)
 assert.match(host.innerHTML,/fcLeague=eng.1&amp;fcRole=starter/)
 Object.assign(fields,{q:{value:''},club:{value:''},year:{value:'2023/24'},pos:{value:''},data:{value:'matches'}})
 await open({fcClub:'1',fcYear:'2023/24'})
 const cards=nodes['[data-rows]'].innerHTML
 assert.match(cards,/Test Player/)
 assert.match(cards,/ดูแมตช์ที่ลงเล่น 1 นัด/)
 assert.match(cards,/fcYear=2023%2F24&amp;fcTeam=1&amp;fcRole=playing/)
 fields.year.value=''
 fields.data.value='unconfirmed'
 await open({fcData:'unconfirmed'})
 assert.match(host.innerHTML,/เทียบยอดฤดูกาลได้ 3 จาก 6 ครั้ง \(50.00%\)/)
 assert.doesNotMatch(nodes['[data-rows]'].innerHTML,/Test Player/)
 console.log('PASS player-season drill-down, competition, side, role, missing data, legacy fixture ID and return route')
}
test().catch(e=>{console.error(e);process.exitCode=1})
