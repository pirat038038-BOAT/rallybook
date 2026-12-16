'use strict';
const assert=require('node:assert/strict');
const {auditColumnRows}=require('../dist/football-coverage-center.js');
const fields={rankA:{eligible:11,available:9,targetPct:90,state:'met'},date:{eligible:11,available:11,targetPct:100},
  score:{eligible:0,available:0,targetPct:99},aiAnalysis:{state:'unmeasured',targetPct:90},bad:{eligible:2,available:3,targetPct:90}};
const all=auditColumnRows(fields,['rankA','date','score','aiAnalysis','winner']);
const get=k=>all.find(x=>x.key===k);
assert.equal(get('rankA').state,'below_target');
assert.equal(get('rankA').deficit,1);
assert.equal(get('date').state,'met');
assert.equal(get('score').state,'not_applicable');
assert.equal(get('winner').state,'not_applicable');
assert.equal(get('aiAnalysis').state,'unmeasured');
assert.equal(get('bad').state,'invalid');
assert.deepEqual(auditColumnRows(fields,[],'',true).map(r=>r.key),['rankA']);
assert.deepEqual(auditColumnRows(fields,[],'วันที่').map(r=>r.key),['date']);
assert.equal(auditColumnRows({},['rankA'],'',false,false)[0].state,'no_data');
console.log('PASS canonical column dashboard: integer targets, unavailable fields and search');
