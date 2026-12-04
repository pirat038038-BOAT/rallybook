const assert=require('node:assert/strict'),V=require('../dist/sports-research-review.js');
const rows=[{line:2,id:'0001',provider:'ESPN',sport:'football',status:'outcome_conflict'},{line:3,id:'0002',status:'agrees_with_loaded_sample'}],empty=new Map();
assert.equal(V.select(rows,{},empty).length,2);assert.equal(V.select(rows,{status:'outcome_conflict'},empty).length,1);assert.equal(V.select(rows,{search:'espn'},empty).length,1);
const n=V.annotate(rows,empty,2,'exclude_from_manual_sandbox',' check ');
assert.equal(empty.size,0);assert.equal(V.select(rows,{decision:'exclude_from_manual_sandbox'},n)[0].note,'check');assert.equal(V.sandbox(rows,n).length,1);assert.equal(V.sandbox(rows,n)[0].line,3);
assert.equal(V.summary(rows,n).decision.pending,1);assert.equal(V.summary(rows,n).status.outcome_conflict,1);assert.equal(V.annotate(rows,n,2,'pending','').size,0);
assert.throws(()=>V.annotate(rows,n,1,'reviewed',''));assert.throws(()=>V.annotate(rows,n,2,'approved_api',''));assert.throws(()=>V.annotate(rows,n,2,'reviewed','a'.repeat(501)));
assert.equal(rows[0].status,'outcome_conflict');console.log('14 local review assertions passed');