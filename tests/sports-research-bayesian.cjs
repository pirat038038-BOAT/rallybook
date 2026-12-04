const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js'),L=require('../dist/sports-research-scopes.js'),P=require('../dist/sports-research-performance.js'),G=require('../dist/sports-research-glicko.js');
const near=(a,b)=>Math.abs(a-b)<1e-12,eq=(a,b)=>a.length===b.length&&a.every((v,i)=>near(v,b[i]));
assert.ok(eq(M.bayesian([5,0],[0,5],[5,0]),[10/15,5/15]));
assert.ok(eq(M.bayesian([0,0,0],[0,0,0],[0,0,0]),[1/3,1/3,1/3]));
assert.ok(eq(M.bayesian([8,2],[2,8],[0,0]),[.75,.25]));
assert.ok(eq(M.bayesian([10,3,4],[5,3,9],[2,1,1]),M.bayesian([5,3,9],[10,3,4],[1,1,2]).reverse()));
assert.throws(()=>M.bayesian([1,0],[0,1],[2,0]));
assert.throws(()=>M.bayesian([1,0],[0,1],[.1,0]));
const scope=JSON.stringify(['X','men','teams']),q={sport:'football',scope,from:'2026-01-01',split:'2026-02-10',to:'2026-03-01',recent:10,bayesian:true};
const rows=Array.from({length:60},(_,i)=>({id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',competition:'League',winner:i%3===0?'draw':i%3===1?1:2}));
const result=M.compare(rows,q),b=result.models.find(m=>m.name===M.bayesianName);
assert.equal(result.models.length,6);assert.equal(b.rows.length,20);
assert.ok(b.rows.every((v,i)=>v.id===result.models[0].rows[i].id&&v.y===result.models[0].rows[i].y));
assert.ok(b.rows.every(v=>near(v.p.reduce((s,n)=>s+n,0),1)&&v.p.every(x=>x>0&&x<1)));
const changed=M.compare(rows.map(v=>v.date>=q.split?{...v,winner:1}:v),q).models.at(-1);
assert.ok(eq(changed.rows[0].p,b.rows[0].p));
const same=M.compare([...rows,{...rows[40],id:'zz',winner:2}],q).models.at(-1);
assert.ok(eq(same.rows[0].p,same.rows[1].p));
const reversed=M.compare(rows.map(v=>({...v,aKey:v.bKey,bKey:v.aKey,winner:v.winner==='draw'?'draw':3-v.winner})),q).models.at(-1);
assert.ok(eq(reversed.rows[0].p,b.rows[0].p.slice().reverse()));
assert.equal(M.compare(rows,{...q,bayesian:false}).models.length,5);
assert.equal(M.compare(rows,{...q,to:'2026-02-15'}).models.length,0);
const binary=rows.map(v=>({...v,winner:v.winner==='draw'?1:v.winner}));
const r=M.compare(binary,{...q,sport:'basketball',advanced:true},G);
assert.equal(r.models.length,8);assert.equal(r.models.at(-1).rows[0].p.length,2);
assert.ok(M.report(r).at(-1).logloss>0);
const s=L.build(binary,'basketball',q,P,M,G);
assert.equal(s.scopes[0].models.length,7);assert.equal(s.competitions[0].models.length,7);assert.equal(s.scopes[0].bayesian.n,s.scopes[0].testN);
assert.equal(L.build(binary,'basketball',{...q,to:'2026-02-15'},P,M,G).scopes[0].bayesian,null);
console.log('22 Bayesian regression assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const B=require('../scripts/build-research-auto-analysis.cjs'),r=B.generate(Date.parse('2026-12-03T14:20:00Z'));
 let ready=0;const rows=[];
 for(const s of r.sports)for(const v of s.breakdown?.scopes||[]){assert.ok(Object.hasOwn(v,'bayesian'));if(v.status==='ready'){assert.equal(v.bayesian.n,v.testN);assert.ok(v.bayesian.brier>=0&&v.bayesian.brier<=1);ready++;rows.push({sport:s.sport,scope:v.scope,n:v.testN,bayesian:v.bayesian.brier,historical:v.models.find(m=>m.name==='Historical form').brier,h2h:v.models.find(m=>m.name==='H2H').brier,logloss:v.bayesian.logloss,accuracy:v.bayesian.accuracy})}else assert.equal(v.bayesian,null)}
 assert.ok(ready>0);assert.ok(Buffer.byteLength(JSON.stringify(r))<350000);
 console.log('RC27 actual Bayesian same-sample metrics',JSON.stringify(rows));
}
