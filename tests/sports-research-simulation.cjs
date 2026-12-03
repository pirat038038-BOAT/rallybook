const assert=require('node:assert/strict'),S=require('../dist/sports-research-simulation.js');
const q={sport:'football',a:1.5,b:1.1,trials:10000,seed:42},r=S.simulate(q),near=(a,b)=>Math.abs(a-b)<1e-9;
assert.ok(near(r.outcomes.a+r.outcomes.b+r.outcomes.draw,1));
assert.ok(near(r.meanA,1.5));assert.ok(near(r.meanB,1.1));
assert.equal(r.sample.a+r.sample.b+r.sample.draw,10000);
assert.equal(JSON.stringify(r.sample),JSON.stringify(S.simulate(q).sample));
assert.ok(near(r.rows.find(v=>v.a===0&&v.b===0).p,Math.exp(-2.6)));
assert.equal(S.simulate({...q,a:0,b:0}).outcomes.draw,1);
const b=S.simulate({...q,sport:'basketball',a:200,b:200});
assert.ok(near(b.meanA,200));assert.ok(near(b.outcomes.a,b.outcomes.b));assert.ok(b.outcomes.draw>0);
const t={sport:'tennis',p:.6,bestOf:3,trials:1000,seed:1},v=S.simulate(t);
assert.ok(near(v.outcomes.a,.648));assert.equal(v.outcomes.draw,0);assert.equal(v.rows.length,4);
assert.equal(S.simulate({...t,p:1}).outcomes.a,1);assert.equal(S.simulate({...t,p:0}).outcomes.b,1);
assert.equal(S.simulate({...t,sport:'volleyball',bestOf:5}).rows.length,6);
assert.equal(S.simulate({...t,sport:'badminton'}).rows.length,4);
assert.throws(()=>S.simulate({...t,sport:'badminton',bestOf:5}));
assert.throws(()=>S.simulate({...q,a:NaN}));assert.throws(()=>S.simulate({...q,trials:100001}));
assert.throws(()=>S.simulate({...t,p:-.1}));assert.throws(()=>S.simulate({...q,seed:-1}));
const n=S.notebook(r);n.summary.outcomes.a=999;
assert.ok(near(S.restore(n).outcomes.a,r.outcomes.a));assert.throws(()=>S.restore({...n,version:'old'}));
const sheets=S.workbookSheets(r);assert.equal(sheets.length,4);assert.equal(sheets[2].rows.length,r.rows.length+1);assert.equal(sheets[3].chart.series.length,2);
console.log('27 score simulation assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),vm=require('node:vm');const c={window:{},TextEncoder,Uint8Array,DataView,ArrayBuffer,Date,Math,Number,JSON};
 vm.runInNewContext(fs.readFileSync('dist/excel-export.js','utf8'),c);
 const bytes=c.window.RallybookExcel.workbook(sheets);
 assert.ok(bytes.length>1000);assert.equal(bytes[0],80);assert.equal(bytes[1],75);
 console.log('Native XLSX generated',bytes.length);
}
