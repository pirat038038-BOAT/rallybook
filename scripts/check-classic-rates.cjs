const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict')
let sheet,change,exportData
const context={window:{saveRows:(file,rows,fmt)=>{sheet=rows}},Intl,Date,URLSearchParams,now:()=> '2026-12-28'}
vm.runInNewContext(fs.readFileSync('dist/center/compare.js','utf8'),context)
const compare=context.window.rbCompare
const host={
 querySelectorAll:()=>[{dataset:{rcFile:'csv'},addEventListener:(name,fn)=>exportData=fn}],
 querySelector:()=>({addEventListener:(name,fn)=>change=fn,focus(){}})
}
const game={home:'A',away:'B',date:'2026-12-20'}
const matches=[[1,1],[2,1],[0,2]].map((ft,i)=>({...game,ft,utc:game.date+'T0'+i+':00:00Z'}))
const games=[...matches,...Array.from({length:24},(_,i)=>({...game,away:'C',ft:[1,0],date:'2026-11-'+String(i+1).padStart(2,'0')})),
 ...['live','scheduled','postponed','abandoned'].map(status=>({...game,status,ft:[1,0]})),{...game,ft:[0,1],live:true},{...game,ft:[null,null]}]
assert.equal(compare.teamGames(games,'A','all')[0],matches[2])
assert.equal(compare.teamGames(games,'B','away').length,3)
for(const code of ['FB','BB','VB','BV','TT','IH','BS','AF']){
 compare.render(host,games,code,'A','B')
 for(const n of [5,10,15,20,25,0]){
  change({target:{value:String(n)}})
  exportData()
  const a=sheet.filter(row=>row[1]==='A'&&/^อัตรา/.test(row[5]))
  assert.equal(a.length,3)
  assert.equal(a[0][7],n||27)
  assert.equal(sheet.find(row=>row[1]==='B'&&row[5]==='อัตราแพ้ (%)')[7],3)
  if(n===5)assert.equal(a.map(row=>row[6]).join(','),'60,20,20')
  assert.match(host.innerHTML,/33.3%/)
 }
 compare.render(host,[],code,'A','B')
 assert.doesNotMatch(host.innerHTML,/NaN|Infinity|0%/)
}
console.log('Classic W/D/L, completed match selection, dates, controls and report checks passed.')
const hub=fs.readFileSync('dist/center/hub.js','utf8')
const rateLabel=vm.runInNewContext(hub.match(/^const rateLabel=(.*)$/m)[1])
assert.deepEqual([26,11,19].map(n=>rateLabel(n,56)),['26 (46.4%)','11 (19.6%)','19 (33.9%)'])
