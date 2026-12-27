// Offline test. A pinned match or date must never jump to tomorrow.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const source=fs.readFileSync(__dirname+'/../dist/center/scores.js','utf8')
function board(search){
 const nodes={},events={},calls=[]
 const el=k=>nodes[k]??={value:'',dataset:{},addEventListener:(k,fn)=>events[k]=fn}
 const dom={hidden:false,querySelector:el,querySelectorAll:()=>[],addEventListener:(k,fn)=>events[k]=fn}
 let timer,t=Date.parse('2026-12-31T16:59:40Z')
 const context=vm.createContext({
  location:{search,origin:'https://rallybook.test',hash:'#day'},
  history:{replaceState(){}},document:dom,window:{addEventListener:dom.addEventListener},
  Date:class extends Date {static now(){return t}},URLSearchParams,
  setInterval:fn=>{timer=fn},setTimeout:(fn,ms)=>{if(!ms)fn()},
  rbArchive:{daily:(s,d)=>{calls.push(d);return new Promise(()=>{})},catalog:async()=>null}
 })
 vm.runInContext(source,context)
 return {calls,el,dom,events,tick(){timer()},advance(){t+=60000}}
}
const view=board('?sport=VB&q=Thailand&status=scheduled')
view.tick()
assert.deepEqual(view.calls,[])
view.advance()
view.tick()
view.tick()
assert.deepEqual(view.calls,['2027-01-01'])
assert.equal(view.el('#date').value,'2027-01-01')
assert.equal(view.el('#q').value,'Thailand')
for(const q of ['?sport=VB&day=2026-12-31','?sport=VB&game=VBM/2026/68','?sport=FB&day=2026-12-31','?sport=BB&day=2026-12-31','?sport=IH']){
 const pinned=board(q)
 pinned.advance();pinned.tick()
 assert.deepEqual(pinned.calls,[])
}
const basketball=board('?sport=BB')
basketball.advance();basketball.tick()
assert.deepEqual(basketball.calls,['2027-01-01'])
const football=board('?sport=FB')
football.advance();football.tick()
assert.deepEqual(football.calls,['2027-01-01'])
const suspended=board('?sport=VB')
suspended.dom.hidden=true
suspended.advance();suspended.tick()
assert.deepEqual(suspended.calls,[])
suspended.dom.hidden=false
suspended.el('dialog').open=true
suspended.events.visibilitychange()
assert.deepEqual(suspended.calls,[])
suspended.el('dialog').open=false
suspended.events.close()
assert.deepEqual(suspended.calls,['2027-01-01'])
const selected=board('?sport=VB')
selected.el('#date').onchange({target:{value:'2027-01-05'}})
selected.advance();selected.tick()
assert.deepEqual(selected.calls,['2027-01-05'])
console.log('PASS volleyball day clock, Bangkok New Year, visibility, selection and open detail protection')
