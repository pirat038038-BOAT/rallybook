// Coverage denominators belong to a player × club × competition × season.
const assert=require('node:assert/strict')
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm')
const code=fs.readFileSync(path.join(__dirname,'../dist/center/fc-quality.js'),'utf8')
const context={window:{}}
vm.runInNewContext(code.replace('window.rbQuality={mount}','window.rbQuality={mount,columns,decode,aggregate,filterRows,sourcesPanel,historyPanel,teamRow,recoveryRows,recoveryPanel}'),context)
const {columns,decode,aggregate,filterRows,sourcesPanel,historyPanel,teamRow,recoveryRows,recoveryPanel}=context.window.rbQuality
const header=Object.values(columns).reverse()
const make=(opts={})=>{
 const row={name:'A FC',feed:'eng.1',team:'1',year:'2025/26',players:11,playing:5,matches:7,confirmed:29,
  expected:10,covered:9,gap:1,partial:1,missing:0,transfer:1,excess:0,unknown:0,extra:0,...opts}
 return Object.keys(columns).map(k=>row[k]).reverse()
}
const rows=decode([header,make(),make({name:'Équipe B',team:'2',expected:100,covered:60,gap:40,transfer:0,missing:3,confirmed:61}),
 make({team:'3',feed:'eng.fa',year:'',name:'None',expected:null,covered:null,gap:null,transfer:0}),
 make({name:'Other',year:'2023/24',expected:5,covered:5,gap:0,excess:1,transfer:0}),
 make({feed:'usa.1',year:'2024',name:'Miami',expected:20,covered:20,gap:0,transfer:0})])
const counts=aggregate(rows)
assert.equal(counts.expected,135)
assert.equal(counts.covered,94)
assert.equal(counts.gap,41)
assert.equal(counts.excess,1)
assert.equal(counts.percent,100*94/135)
assert.equal(counts.priorities[0].join('/'),'eng.1/41')
assert.equal(rows[2].percent,null)
assert.equal(aggregate([]).percent,null)
assert.equal(filterRows(rows,{})[0].name,'Équipe B')
assert.equal(filterRows(rows,{q:'eQuiPe'})[0].team,'2')
assert.equal(filterRows(rows,{feed:'eng.1',year:'2025/26'}).length,2)
assert.equal(filterRows(rows,{year:'?'}).length,1)
assert.equal(filterRows(rows,{type:'full'})[0].feed,'usa.1')
assert.equal(filterRows(rows,{type:'none'})[0].name,'None')
assert.equal(filterRows(rows,{type:'excess'})[0].name,'Other')
assert.equal(filterRows(rows,{type:'transfer'}).length,1)
assert.equal(filterRows(rows,{type:'missing'}).length,1)
assert.equal(filterRows(rows,{type:'gap'}).length,2)
assert.equal(filterRows(rows,{sort:'coverage'}).at(-1).name,'None')
assert.equal(filterRows(rows,{sort:'played'})[0].team,'2')
assert.throws(()=>decode([[],make()]))
assert.throws(()=>decode([header,make({gap:99})]))
assert.throws(()=>decode([header,make({confirmed:-1})]))
const ctx={ix:{teams:{1:{name:'A'}}},esc:x=>String(x).replaceAll('<','&lt;'),day:String,link:(params,text)=>JSON.stringify(params)+' '+text}
assert.match(teamRow(rows[0],String,ctx),/"fcYear":"2025\/26"/)
const panel=sourcesPanel([['<img>','javascript:alert(1)','test','2026-04-20'],['Example','https://example.test/link','note','2026-03-20']],null,ctx)
assert(!/javascript:|<img>/.test(panel))
assert.match(panel,/href="https:\/\/example.test\/link"/)
const old={day:'2026-04-01',confirmed:105,expected:100,covered:90}
const latest={day:'2026-04-02',confirmed:201,expected:200,covered:190}
assert.match(historyPanel([latest,old],ctx),/\+5.00 จุดเปอร์เซ็นต์/)
assert(!/NaN|Infinity/.test(historyPanel([{...old,expected:0,covered:0}],ctx)))
const wctx={...ctx,ix:{teams:ctx.ix.teams,people:{13:{name:'Example'}}}}
const cohort=recoveryRows([['eng.1','2025/26','1','13',18,4,22,2],['ita.1','2022/23','24','9',11,5,8,3],
 ['eng.1','2023/24','1','19',5,2,null,null],['usa.1','2025','3','4',6,4,2,1]],wctx,String)
assert.equal(cohort.find(r=>r.pid==='13').gain,14)
assert.equal(cohort.find(r=>r.pid==='9').left,3)
assert.equal(cohort.find(r=>r.pid==='19').left,3)
assert.equal(cohort.find(r=>r.pid==='4').lost,2)
assert.match(recoveryPanel(cohort),/หาแถวเดิมไม่พบ 1 แถว/)
assert.equal(recoveryPanel([]),'')
console.log('PASS quality filters, coverage denominators, integrity, date ordering, source links and club navigation')
