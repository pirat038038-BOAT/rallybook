'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {range,historical}=require('../dist/research-scopes.js');
const list=[{date:'2023-12-10',season:'2023-24'},{date:'2024-02-29',season:''},{date:'2024-03-05',season:'2023-24'},{date:'2024-04-02',season:'2024'}];
const until='2024-03-31';
test('source seasons can cross years, never infer missing season labels',()=>{
 const x=range({mode:'season',season:'2023-24'},list,until);
 assert.deepEqual(x.rows,[list[0],list[2]]);
 assert.deepEqual(x.query,{season:'2023-24'});
 assert.throws(()=>range({mode:'season',season:'2023/24'},list,until));
 assert.throws(()=>range({mode:'season',season:''},list,until));
});
test('calendar windows include leap day, clip to last closed date, permit multi-year samples',()=>{
 const x=range({mode:'year',yearStart:'2023',yearEnd:'2024'},list,until);
 assert.deepEqual(x.rows,list.slice(0,3));
 assert.equal(x.to,until);
 assert.deepEqual(x.query,{yearStart:'2023',yearEnd:'2024'});
 assert.throws(()=>range({mode:'year',yearStart:'2024',yearEnd:'2023'},list,until));
});
test('date bounds are inclusive, validated and never silently widened',()=>{
 const dates=(from,to)=>range({mode:'date',from,to},list,until);
 assert.deepEqual(dates('2024-02-29','2024-02-29').rows,[list[1]]);
 assert.deepEqual(dates('2024-03-01','2024-03-02').rows,[]);
 assert.throws(()=>dates('2024-02-30','2024-03-01'));
 assert.throws(()=>dates('2024-03-31','2024-04-01'));
});
test('all 53 modules distinguish historical samples from live, audit, import and storage tasks',()=>{
 for(let n=1;n<=53;n++)assert.equal(historical('research-module-'+n),n<=14||n===16||n===18||(n>=24&&n<=36));
 assert.equal(historical('research-explorer-v35'),true);
 assert.equal(historical('research-all-v37'),false);
});
