// Exercise the public match route offline with the same packet shape as the worker.
const {readFileSync}=require('node:fs')
const {join}=require('node:path')
const {runInNewContext}=require('node:vm')
const assert=require('node:assert/strict')
const code=readFileSync(join(__dirname,'../dist/center/football-career.js'),'utf8')
const fixture={id:'FAC/2025/12',day:'2025-12-01',aId:'7',bId:'9',a:'North',b:'South',league:'Cup',score:[1,1],season:'2025/26'}
const packets={
 index:{teams:{7:{name:'North'},9:{name:'South'}},people:{a:{name:'Kick <test>'},b:{name:'Bench'},c:{name:'Away'}}},
 games:{games:[{...fixture,id:'other'},fixture],logs:{
  a:[[1,0,{role:'starter',goals:1,events:[{type:'penalty',minute:"45'+1"}],exit:72}]],
  b:[[1,0,{role:'sub',enter:72,events:[{type:'own',minute:'90+2'}]}]],
  c:[[1,1,{role:'unused'}]]
 }}
}
const context={window:{},document:{},URLSearchParams,TextDecoder,fetch:async path=>{
 const key=path.match(/football-(\w+)\.json/)[1]
 return {ok:true,arrayBuffer:async()=>Buffer.from(JSON.stringify(packets[key]))}
}}
runInNewContext(code,context)
async function main(){
 const host={isConnected:true,classList:{add(){}},addEventListener(){},querySelectorAll(){return []}}
 const run=key=>context.window.rbFootballCareer.mount(host,new URLSearchParams({fcMatch:key,fcFocus:'a'}))
 const sheet=await run(fixture.id)
 const html=host.innerHTML
 assert.match(html,/fc-pick chosen/)
 assert.match(html,/Kick &lt;test&gt;/)
 assert(!html.includes('Kick <test>'))
 assert.match(html,/สำรองไม่ได้ลง/)
 assert.match(html,/ประตูของ South/)
 assert(!html.includes('ไม่ครบตามสกอร์'))
 assert(html.includes('45+1′')&&html.indexOf('45+1′')<html.indexOf('72′')&&html.indexOf('72′')<html.indexOf('90+2′'))
 assert.equal(sheet().length,7)
 assert.equal(sheet()[6][0],'South')
 const missing=await run('bad-id')
 assert.match(host.innerHTML,/ไม่พบแมตช์/)
 assert.equal(missing().length,0)
 console.log('PASS football match report, minutes, player roles, own goal, missing ID and export')
}
main().catch(e=>{console.error(e);process.exitCode=1})
