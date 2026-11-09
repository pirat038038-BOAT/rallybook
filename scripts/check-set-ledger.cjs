const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');const c={window:{}};vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/set-stats.js'),'utf8'),c);c.RallybookSets=c.window.RallybookSets;
vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/set-ledger.js'),'utf8'),c);const {playedPeriods}=c.window.RallybookSetLedger;
function row(score){const r=[];r[7]=1;r[8]=score;return r}
const stats={periods:{1:{aces:[{n:0},{n:0}]},2:{aces:[{n:1},null]},3:{},4:{aces:[{n:2},{n:3}]},5:{aces:[{n:3},{n:0}]}}};
assert.equal(playedPeriods(row('6-4 6-3'),[stats]).map(p=>p.period).join(','),'1,2');
assert.equal(playedPeriods(row('6-4 3-6 6-2'),[stats]).map(p=>p.period).join(','),'1,2','An absent stats period must not create a row');
assert.equal(playedPeriods(row('6-4 3-6 6-2'),[{periods:{1:{aces:[{n:0},null]},3:{aces:[{n:3},{n:0}]}}}]).map(p=>p.period).join(','),'1,3');
assert.equal(playedPeriods(row('6-4 3-6 6-2 2-6 6-3'),[stats]).map(p=>p.period).join(','),'1,2,4,5');
assert.equal(playedPeriods(row('6-4 0-0'),[stats]).map(p=>p.period).join(','),'1','An unplayed 0-0 set must not create a row');
assert.equal(playedPeriods(row('6-4 6-3'),[]).length,0);console.log('Ledger actual-set, missing-period and real-zero checks passed');
