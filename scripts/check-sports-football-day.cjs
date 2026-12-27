// Replay the actual center scripts with a controlled Bangkok clock and no network.
'use strict'
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const source=name=>fs.readFileSync(__dirname+'/../dist/center/'+name+'.js','utf8')
const base='https://rallybook.test/sports-center.html'
function start(search){
 let time=Date.parse('2026-12-31T16:59:59.000Z')
 const handlers={},nodes={},calls=[],timers=[]
 const listen=(k,f)=>{handlers[k]=f}
 const el=()=>({value:'',hidden:false,addEventListener:listen,querySelector:()=>null,
  setAttribute(){},insertAdjacentHTML(){},append(){},prepend(a){this.first=a}})
 const get=k=>nodes[k]??=el()
 const document={addEventListener:listen,querySelector:get,createElement:el,querySelectorAll:()=>[],hidden:false}
 const location=new URL(base+search)
 const ctx=vm.createContext({
  location,history:{replaceState(_a,_b,url){location.href=url}},document,
  Date:class extends Date{static now(){return time}},URLSearchParams,URL,
  addEventListener:listen,setTimeout(fn,delay){timers.push({fn,delay})},setInterval(){},
  rbArchive:{catalog:async()=>null, daily:async(s,d)=>{calls.push(d);return {asOf:d,rows:[],leagues:{}}}}
 })
 ctx.window=ctx;ctx.parent=ctx
 vm.runInContext(source('scores'),ctx)
 document.boardClick=handlers.click
 vm.runInContext(source('workspace'),ctx)
 const run=js=>vm.runInContext(js,ctx)
 return {location,document,handlers,get,calls,timers,run,
  midnight(){time+=1200;timers.shift().fn()},
  button(id){
   const btn={id,dataset:{},classList:{contains:()=>false}}
   document.boardClick({target:{closest:q=>q==='button'?btn:null}})
  },
  table(){run('rbWorkspace.paths("ผลรายวัน")');return get('#sectionPaths').first?.href}}
}
async function test(){
 const live=start('?sport=FB&q=Paris')
 assert.deepEqual(live.calls,['2026-12-31'])
 assert.equal(live.timers[0].delay,1050)
 assert.equal(live.table(),'/sports.html?sport=football&layout=table')
 live.run('rows=[{id:"old"}];filteredGames=rows')
 live.midnight()
 assert.equal(live.calls[1],'2027-01-01')
 assert.equal(live.get('#date').value,'2027-01-01')
 assert.equal(live.run('rows.length+filteredGames.length'),0)
 assert.equal(live.location.searchParams.get('q'),'Paris')
 assert(!live.location.searchParams.has('day'))
 const pinned=start('?sport=FB&day=2026-12-31')
 pinned.midnight()
 assert.equal(pinned.calls.length,1)
 assert.equal(pinned.table(),'/sports.html?sport=football&layout=table&date=2026-12-31')
 pinned.button('today')
 assert.equal(pinned.calls.at(-1),'2027-01-01')
 assert(!pinned.location.searchParams.has('day'))
 const manual=start('?sport=FB')
 manual.get('#date').onchange({target:{value:'2027-01-03'}})
 manual.midnight()
 assert.equal(manual.calls.at(-1),'2027-01-03')
 assert.equal(manual.location.searchParams.get('day'),'2027-01-03')
 const sleeping=start('?sport=FB')
 sleeping.document.hidden=true
 sleeping.midnight()
 assert.equal(sleeping.calls.length,1)
 sleeping.document.hidden=false
 sleeping.handlers.visibilitychange()
 sleeping.handlers.pageshow()
 assert.equal(sleeping.calls.length,2)
 const match=start('?sport=FB')
 match.get('dialog').open=true
 match.midnight()
 assert.equal(match.calls.length,1)
 match.get('dialog').open=false
 match.handlers.close()
 assert.equal(match.calls.at(-1),'2027-01-01')
 const basketball=start('?sport=BB')
 basketball.midnight()
 assert.equal(basketball.calls.at(-1),'2027-01-01')
 assert.equal(basketball.table(),undefined)
 const other=start('?sport=IH')
 assert.equal(other.timers.length,0)
 assert.equal(other.table(),undefined)
 await new Promise(resolve=>setImmediate(resolve))
 assert.equal(live.get('#count').textContent,'0 นัด · 0 รายการ · 0 ประเทศ/เขต')
 console.log('PASS football center rollover, fixed dates, today, filters, paused tabs, match dialog and table link')
}
test().catch(error=>{console.error(error);process.exitCode=1})
