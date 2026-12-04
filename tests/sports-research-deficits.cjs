const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js'),V=require('../dist/sports-research-deficits.js');
const scope={provider:'X',gender:'men',discipline:'teams'},q={sport:'football',scope:JSON.stringify(Object.values(scope)),from:'2026-01-01',split:'2026-01-11',to:'2026-01-20',recent:10,deficitAudit:true};
const base={...scope,aKey:'A',bKey:'B',a:'Alpha',b:'Beta',winner:1};
const rows=Array.from({length:10},(_,i)=>({...base,id:'t'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10)}));
rows.push({...base,id:'x',date:'2026-01-11',aKey:'C',a:'Charlie'},{...base,id:'y',date:'2026-01-11',aKey:'C',a:'Charlie'},{...base,id:'z',date:'2026-01-12',aKey:'C',a:'Charlie',bKey:'D',b:'Delta'});
const r=M.compare(rows,q),a=r.deficitAudit;
assert.equal(a.unique,2);assert.equal(a.affectedSides,4);assert.equal(a.slots,18);assert.equal(a.rows[0].id,'C');assert.equal(a.rows[0].affected,3);assert.equal(a.rows[0].slots,13);assert.equal(a.rows[0].maxMissing,5);assert.equal(a.rows[0].first,'2026-01-11');assert.equal(a.rows[0].last,'2026-01-12');
assert.equal(a.slots,r.eligibility.priorSlotsMissing);assert.equal(M.compare(rows,{...q,deficitAudit:false}).deficitAudit,null);
const report={window:q,sports:[{sport:'football',breakdown:{scopes:[{scope,testCandidates:r.testCandidates,testN:r.testN,eligibility:r.eligibility,deficitAudit:a}]}}]};
const out=V.collect(report);assert.equal(out.summary[0].unique,2);assert.equal(V.select(out.rows,{search:'Charlie'}).length,1);assert.equal(V.select(out.rows,{sport:'tennis'}).length,0);
assert.throws(()=>V.collect({...report,sports:[{sport:'football',breakdown:{scopes:[{...report.sports[0].breakdown.scopes[0],deficitAudit:{...a,slots:0}}]}}]}));
const many=M.compare([...rows,...Array.from({length:35},(_,i)=>({...base,id:'n'+i,date:'2026-01-13',aKey:'new'+i,a:'New'+i}))],q).deficitAudit;
assert.equal(many.shown,30);assert.equal(many.unique,37);
console.log('17 participant deficit assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const r=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z')),o=V.collect(r);assert.ok(o.rows.length>0);assert.ok(o.summary.every(v=>v.shown<=30));assert.ok(Buffer.byteLength(JSON.stringify(r))<350000);console.log('Actual history deficit totals',JSON.stringify(r.sports.map(s=>({sport:s.sport,scopes:o.summary.filter(v=>v.sport===s.sport).length,uniqueScopedIds:o.summary.filter(v=>v.sport===s.sport).reduce((n,v)=>n+v.unique,0),affectedSides:o.summary.filter(v=>v.sport===s.sport).reduce((n,v)=>n+v.affectedSides,0),shown:o.rows.filter(v=>v.sport===s.sport).length}))))}
