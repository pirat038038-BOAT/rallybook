const vm=require('node:vm')
const assert=require('node:assert/strict')
const context={window:{}}
vm.runInNewContext(require('node:fs').readFileSync(__dirname+'/../dist/center/fc-teams.js','utf8'),context)
const {periods,split,distance,form}=context.window.rbTeams
const rows=[
 {i:1,g:{score:[1,2],timed:[[[45,0]],[[46,1],[90,0]]]}},
 {i:0,g:{score:[0,0]}},
 {i:1,g:{score:[1,0]}},
 {i:0,g:{score:[1,0],timed:[[[117,0]],[]]}}
]
const copy=x=>JSON.parse(JSON.stringify(x))
assert.deepEqual(copy(form(rows)),[2,1,1])
assert.deepEqual(copy(periods(rows)),{times:[[0,0],[0,0],[0,1],[1,0],[0,0],[1,0],[1,0]],count:3})
assert.deepEqual(copy(split(rows)),[{first:[0,1],second:[2,0],won:true},{first:[0,0],second:[0,0],won:false}])
assert.equal(distance({lat:0,lon:0},{lat:0,lon:1}),111)
assert.equal(distance({},{}),null)
assert.equal(distance({lat:0,lon:0},{lat:0,lon:0}),0)
console.log('Team results, halves, extra time, missing data and distance OK')
