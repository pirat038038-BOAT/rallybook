'use strict';
const assert=require('node:assert/strict');
const {fixtureScheduleSummary:sum,fixtureScheduleCsv:csv}=require('../dist/basketball-center.js');
const now=Date.parse('2026-12-16T06:00:00Z');
const r=(id,start,date,status='scheduled',extra={})=>({id,start,date,status,...extra});
const rows=[
 r('1','2026-12-15T18:00:00Z','2026-12-16','completed',{score:[100,90],winner:1}),
 r('2','2026-12-16T16:30:00Z','2026-12-16'),
 r('3','2026-12-16T05:00:00Z','2026-12-16','live'),
 r('4','2026-12-16T17:00:00Z','2026-12-16'),
 r('5','2026-12-16T17:00:00Z','2026-12-17'),
 r('dup','2026-12-16T05:00:00Z','2026-12-16'),
 r('dup','2026-12-16T05:00:00Z','2026-12-16'),
 r('6','2026-12-16T12:00:00','2026-12-16'),
 r('7','2026-12-16T06:00:00Z','2026-12-16','scheduled',{sourceConflicts:true}),
 r('8','2026-12-16T17:00:00Z','2026-12-17','scheduled',{kickoffConfirmed:false})
];
const result=sum(rows,now);
assert.deepEqual(result,[
 {date:'2026-12-16',matches:3,completed:1,upcoming:1,other:1,first:'01:00',last:'23:30'},
 {date:'2026-12-17',matches:1,completed:0,upcoming:1,other:0,first:'00:00',last:'00:00'}
]);
assert.deepEqual(sum([],now),[]);
assert.deepEqual(sum([r('x','2026-12-16T05:00:00Z','2026-12-16','completed',{score:[90,100],winner:1})],now),[{date:'2026-12-16',matches:1,completed:0,upcoming:0,other:1,first:'12:00',last:'12:00'}]);
const output=csv(result,{id:'BB0001',name:'=TEST',binding:{provider:'ESPN'}});
assert.ok(output.startsWith('\ufeff'));
assert.ok(output.includes("\"'=TEST\""));
assert.equal(output.split('\r\n').length,3);
console.log('Basketball schedule summary tests passed');
