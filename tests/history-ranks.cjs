'use strict'
const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const source=require('node:fs').readFileSync(require.resolve('../dist/center/history-ranks.js'),'utf8')
function ranks(files={}){
 const window={}
 async function fetch(path){
  const doc=files[path]
  if(!doc)throw Error('offline')
  return new Response(JSON.stringify(doc))
 }
 vm.runInNewContext(source,{window,AbortSignal,Response,fetch})
 return window.rbHistoryRanks
}
function index(code){
 return {code,teams:['First Player','Second Player','Third Player'],keys:['x','y','z'],native:{},
  editions:[['one',code+'-demo','Test','League One','2026',[],'men'],['two',code+'-two','Test','League Two','2026',[],'men']],
  events:{
   '2026-01-01':[[0,1,0,0,1],[1,2,1,0,1]],
   '2026-01-02':[[1,0,0,1,1],[2,1,0,2,1]],
   '2026-01-03':[[0,2,0,3,2],[0,2,0,4,2]],
   '2026-01-04':[[2,1,0,5,2]]
  }}
}
const row=(day,fields={})=>({edition:'one',league:'League One',status:'completed',date:'2026-01-0'+day,
 a:'First Player',b:'Second Player',aKey:'x',bKey:'y',positions:[[300],[700]],...fields})
test('Elo only uses earlier dates and the same edition; a debut and current positions supply no rank',async()=>{
 for(const code of ['FB','VB','BB','BS','AF','IH','FS','HB','CR','RG','TT']){
  const idx=index(code),rows=[row(1),row(2,{aKey:'y',bKey:'x'}),row(2,{aKey:'z',bKey:'y'}),row(3,{bKey:'z'}),row(2,{edition:'two'}),row(4,{status:'scheduled'})]
  const r=ranks()
  assert.equal(await r.apply(code,idx,rows),rows)
  assert.deepEqual(rows.map(m=>[m.rankA,m.rankB]),[[undefined,undefined],[2,1],[undefined,2],[2,1],[undefined,1],[undefined,undefined]],code)
  assert.equal(rows[1].rbRank,true)
  assert.match(rows[1].rankLabels[0],/2026-01-01/)
  assert.notEqual(rows[1].rankScopes[0],rows[4].rankScopes[1])
  const copy=JSON.stringify(rows)
  await r.apply(code,idx,rows)
  assert.deepEqual(JSON.parse(JSON.stringify(rows)),JSON.parse(copy))
 }
})
test('Stage-seasons historical evidence is preserved, missing side is not filled with another metric',async()=>{
 const idx=index('TT'),rows=[row(2,{rankA:33,rankSource:'คำนวณจากผลก่อนแข่ง'}),row(3)]
 await ranks().apply('TT',idx,rows)
 assert.equal(rows[0].rankA,33)
 assert.equal(rows[0].rbRank,true)
 assert.equal(rows[0].rankB,undefined)
 assert.equal(rows[1].rankA,undefined)
})
const tennisPlayers={x:[[0,4],[1,9]],y:[[0,7]],z:[[0,1],[1,5]]}
function chart(players=tennisPlayers){
 return {calendarVerified:true,expected:['2026-01-01','2026-01-03'],publications:[['2026-01-01','',true],['2026-01-03','',true]],
  players:Object.fromEntries(Object.entries(players).map(([k,v])=>['https://www.tennisexplorer.com/player/'+k+'/',v]))}
}
test('Tennis uses the last *prior* private release only, never carries an absent rank forward',async()=>{
 const idx=index('TN')
 idx.native={0:'player/x',1:'player/y'}
 const rows=[row(1,{rankA:700}),row(3),row(4),row(4,{start:'2026-01-04T01:00:00+07:00'}),row(4,{aId:'player/conflicted'}),row(4,{date:'2026-06-01'})]
 await ranks({'/api/data/rank-chart-history/men-singles.json.gz':chart()}).apply('TN',idx,rows)
 assert.deepEqual(rows.map(m=>[m.rankA,m.rankB]),[[undefined,undefined],[4,7],[9,undefined],[4,7],[undefined,undefined],[undefined,undefined]])
 assert.match(rows[1].rankSource,/Rallybook Tennis/)
 assert.equal(rows[2].rbRank,false)
})
test('Doubles use a mean only with two IDs, two ranks and one publication date',async()=>{
 const idx=index('TN')
 idx.native={0:'doubles-team/x/y',1:'doubles-team/z/w'}
 const rows=[row(2),row(4)]
 await ranks({'/api/data/rank-chart-history/men-doubles.json.gz':chart()}).apply('TN',idx,rows)
 assert.deepEqual(rows.map(m=>[m.rankA,m.rankB]),[[5.5,undefined],[undefined,undefined]])
 assert.match(rows[0].rankSource,/เฉลี่ยคู่/)
})
test('Other individual sports never receive team Elo, even if rank files are offline',async()=>{
 for(const code of ['CH','SN','BD','BV','BOX','MMA','MT','TN']){
  const rows=[row(2)]
  await ranks().apply(code,index(code),rows)
  assert.equal(rows[0].rankA,undefined)
  assert.equal(rows[0].rankB,undefined)
 }
})
test('Match Elo is separate from FIDE position, and dated FIDE rows require an exact ID',async()=>{
 const idx=index('CH'),key='CH-open',date='2026-01-02'
 const rows=[row(2,{aId:'fide-123'}),row(3,{aId:'fide-123',elo:[2222,2288]}),row(3,{aId:'fide-987'})]
 const doc={[key]:{[date]:{date,key,rows:[[1,'fide-123','First Player']]}}}
 await ranks({'/api/data/center/data/world/CH.json.gz':doc}).apply('CH',idx,rows)
 assert.deepEqual(rows.map(m=>m.rankA),[undefined,1,undefined])
 assert.deepEqual(rows[1].elo,[2222,2288])
})
test('Missing expected tennis issues and duplicate ranking rows cannot supply observations',async()=>{
 const idx=index('TN'),doc=chart({x:[[0,3],[0,4]],y:[[0,7]]})
 idx.native={0:'player/x',1:'player/y'}
 doc.expected.push('2026-01-02')
 const rows=[row(2),row(3)]
 await ranks({'/api/data/rank-chart-history/men-singles.json.gz':doc}).apply('TN',idx,rows)
 assert.deepEqual(rows.map(m=>[m.rankA,m.rankB]),[[undefined,7],[undefined,undefined]])
})
test('No look-ahead when UTC date is earlier, no current position substituted for combat sports',async()=>{
 const key='BOX-men_HEAVYWEIGHT',date='2026-01-02'
 const rows=[row(3,{start:'2026-01-03T01:00:00+07:00'}),row(3),row(3,{date:'2026-07-01'})]
 const doc={[key]:{[date]:{date,key,rows:[[12,'wba-123','First Player']]}}}
 const api=ranks({'/api/data/center/data/world/BOX.json.gz':doc})
 await api.apply('BOX',index('BOX'),rows)
 assert.deepEqual(rows.map(m=>m.rankA),[undefined,12,undefined])
 assert.equal(rows[1].rankScopes[0],key)
 await api.apply('BOX',index('BOX'),rows)
 assert.equal(rows[1].rankScopes[0],key)
})

test('Rank proof overlays a single side, preserves the other RB estimate and is idempotent',async()=>{
 const api=ranks(),idx={...index('TT'),historyProof:1}
 const entry=[3,'TT-ETTUWS','ETTU','2026-01-02','https://www.ettu.org/','regional','ettu-3']
 const game=row(3,{rankA:14,rankB:7,rankSource:'คำนวณ',historyRanks:[entry,null]})
 for(let n=0;n<2;n++){
  await api.apply('TT',idx,[game])
  assert.deepEqual([game.rankA,game.rankB],[3,7])
  assert.deepEqual([...game.rankKinds],['regional','rb'])
  assert.deepEqual([...game.rankLinks],['https://www.ettu.org/',''])
 }
})
test('Dated proof is rejected on the match day, across disciplines or for private tennis',async()=>{
 for(const code of ['TT','TN','BD']){
  const proof=[3,'TT-MS','ITTF','2026-01-02','https://www.ittf.com/','official','ittf-1']
  const game=row(code==='TT'?2:3,{historyRanks:[proof,null]})
  await ranks().apply(code,{...index(code),historyProof:1,events:{}},[game])
  assert.equal(game.rankA,undefined)
 }
})
