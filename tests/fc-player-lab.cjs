// Exercise player-level evidence and chart rendering without external data or a browser.
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const script=fs.readFileSync(path.join(__dirname,'../dist/center/fc-player-lab.js'),'utf8')
const context={window:{rbMatch:{score:s=>s.score??null}}}
vm.runInNewContext(script.replace('window.rbPlayerLab={mount}','window.rbPlayerLab={mount,select,summarize,exportRows,metrics,panel,defaults}'),context)
const {select,summarize,exportRows,metrics,panel,defaults}=context.window.rbPlayerLab
const entry=(id,side,s={},fields={})=>({
 g:{id:String(id),day:'2025-04-'+String(id).padStart(2,'0'),a:'North',b:'South',score:[3,1],...fields},
 tid:String(side+1),i:side,s:{role:'starter',...s},year:'2024/25',competition:'eng.1'
})
const roster=[
 entry(1,0,{goals:1,assists:0,shots:4,onTarget:1,minutes:45,score:7.2},{rank:[2,4]}),
 entry(2,1,{goals:2,shots:3,role:'sub',enter:'61'}),
 entry(3,0,{role:'unused'}),
 entry(4,0,{goals:0,minutes:90},{neutral:true}),
 entry(5,0,{role:'bench'}),entry(6,1,{role:'listed'}),
 entry(7,0,{role:'played',assists:1,minutes:30},{score:[1,1],rank:[0,4]}),
 ...Array.from({length:6},(_,i)=>entry(i+8,1,{goals:1,assists:2,minutes:5}))
].reverse()
const players=[{id:'100',items:roster},{id:'200',items:[
 entry(1,1,{role:'sub'}),entry(2,0),entry(3,1),entry(4,0),entry(5,1),entry(7,1,{role:'bench'}),entry(11,0)]}]
const rows=state=>select(players,{...defaults,last:'all',...state})
const ids=a=>a.map(x=>x.g.id).join(',')
assert.equal(ids(rows({})[0]),'1,2,4,7,8,9,10,11,12,13')
assert.equal(ids(rows({last:'5'})[0]),'9,10,11,12,13')
assert.equal(ids(rows({use:'sub'})[0]),'2')
assert.equal(ids(rows({venue:'neutral'})[0]),'4')
assert.equal(ids(rows({venue:'home'})[0]),'1,7')
assert.equal(ids(rows({league:'cup'})[0]),'')
assert.equal(ids(rows({year:'2023/24'})[0]),'')
assert.equal(ids(rows({team:'1'})[0]),'1,4,7')
assert.equal(ids(rows({from:'2025-04-02',to:'2025-04-07'})[0]),'2,4,7')
for(const data of rows({scope:'h2h'}))assert.equal(ids(data),'1,2,11')
for(const data of rows({scope:'h2h',venue:'home'}))assert.equal(ids(data),'1')
for(const data of rows({scope:'h2h',last:'1'}))assert.equal(ids(data),'11')
const stats=rows({to:'2025-04-07'}).map(summarize)
const a=stats[0]
assert.equal(a.goals,3)
assert.equal(a.goalsKnown,3)
assert.equal(a.assists,1)
assert.equal(a.assistsKnown,2)
assert.equal(a.minutes,165)
assert.equal(a.minutesKnown,3)
assert.equal(a.per90.ga.join(','),'90,45')
assert.equal(a.per90.goals.join(','),'90,135')
assert.equal(a.per90.shots.join(','),'360,45')
assert.equal(a.shots,7)
assert.equal(a.scored,3)
assert.equal(a.points,7.2)
assert.equal(a.assessed,1)
assert.equal(a.timeline[0].rank,2)
assert.equal(a.timeline[1].minutes,null)
assert.equal(a.timeline[2].average,1)
assert.equal(a.timeline[3].rank,null)
assert.equal(a.timeline[3].goalTotal,undefined)
assert.equal(a.timeline[3].assistTotal,1)
assert.equal(a.timeline[3].results.W,2)
assert.equal(a.timeline[3].results.D,1)
assert.equal(a.timeline[3].results.L,1)
assert.equal(summarize([]).points,null)
assert.equal(summarize([entry(1,0)]).minutes,null)
assert.equal(summarize([entry(2,0,{minutes:0,goals:1})]).per90.goals[1],0)
const env={ix:{people:{100:{name:'<test>'},200:{name:'South'}}},day:String,role:{starter:'Start',sub:'Sub',played:'Played'},
 link:(q,s)=>s,esc:s=>String(s??'').replaceAll('<','&lt;'),n:String}
for(const metric of Object.values(metrics)){
 const html=panel(players[0],a,metric,10,env)
 assert(!/NaN|Infinity|<test>|undefined/.test(html),metric.label)
 assert.equal(html.match(/data-fl-point=/g).length,4)
 assert.match(html,/นัด 4/)
}
const csv=exportRows(players,stats,env)
assert(csv.every(row=>row.length===csv[0].length))
assert.equal(csv.length,stats[0].timeline.length+stats[1].timeline.length+1)
assert.equal(csv[2][12],3)
assert.equal(csv[2][13],null)
const supplement=summarize([entry(1,1,{asaMinutes:95,xa:0,xg:.067},{priorBasis:'round',priorRank:[4,8]})]).timeline[0]
assert.equal(supplement.rank,null)
assert.equal(supplement.afterRound,8)
assert.equal(supplement.minutes,95)
assert.equal(supplement.xa,0)
assert.equal(supplement.xg,.067)
console.log('PASS football analysis filters, opposite sides, partial coverage, per 90 denominators, chart metrics and CSV')
