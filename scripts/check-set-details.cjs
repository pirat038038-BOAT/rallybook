const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const c={window:{addEventListener(){},dispatchEvent(){}},document:{addEventListener(){},getElementById(){return null},hidden:false},setInterval(){return 0},structuredClone};vm.createContext(c);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/set-stats.js'),'utf8'),c);
c.RallybookSets=c.window.RallybookSets;vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/set-details.js'),'utf8'),c);
const {combine,matches,orient}=c.window.RallybookSetDetails;
const sums=combine([{firstWon:[{n:3,d:5},{n:5,d:10}],aces:[{n:2},null],firstIn:[{pct:80},{pct:20}]},{firstWon:[{n:8,d:10},{n:7,d:10}],aces:[{n:1},{n:4}],firstIn:[{pct:40},{pct:60}]}]);
assert.equal(sums.firstWon[0].n,11);assert.equal(sums.firstWon[0].d,15);assert.equal(sums.aces[1].n,4);assert.equal(sums.aces[1].coverage,1);assert(!sums.firstIn,'Rounded percentages must never be averaged');
const record={names:['Opponent One','Player One'],ids:[2,1],date:'2026-11-02',score:[[6,3],[7,6]],periods:{1:{aces:[{n:3},{n:0}],bpWon:[{n:2,d:3},{n:1,d:2}],pointsWon:[{n:34},{n:26}]}}};
const own=orient(record,1,'1');assert.equal(own.aces[0].n,0);assert.equal(own.bpSaved[0].n,1);assert.equal(own.bpSaved[0].d,3);assert.equal(own.pointsWon[0].n,26);assert.equal(own.pointsWon[0].d,60);assert.equal(own.gamesWon[0].n,3);
const row=[];row[0]='2026-11-02';row[5]='Opponent One';row[7]=0;row[8]='6-3 7-6';row[10]=2;row[16]='2026-11-02';assert.equal(matches(record,{id:1,name:'Player One'},row),1);assert.equal(matches({...record,date:'2026-09-01'},{id:1,name:'Player One'},row),-1);assert.equal(matches({...record,score:[[6,0],[6,0]]},{id:1,name:'Player One'},row),-1);
console.log('Detail orientation, exact matching, weighted totals and missing-value checks passed');

assert.equal(matches({...record,discipline:'doubles'},{id:1,name:'Player One'},row),-1,'Team metrics must not appear in singles history');
