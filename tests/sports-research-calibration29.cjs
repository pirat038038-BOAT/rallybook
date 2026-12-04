const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js'),L=require('../dist/sports-research-scopes.js'),P=require('../dist/sports-research-performance.js'),G=require('../dist/sports-research-glicko.js');
const near=(a,b)=>Math.abs(a-b)<1e-10,scope={split:'2026-01-01',to:'2026-01-20'};
const base=Array.from({length:20},(_,i)=>({id:'m'+i,date:'2026-01-'+String(i+1).padStart(2,'0'),aKey:'A',bKey:'B',y:i%2,p:[.5,.5]}));
const other=base.map(r=>({...r,p:r.y?[.2,.8]:[.8,.2]}));
const r={classes:['A','B'],scope,testN:20,models:[{name:'Historical form',rows:base},{name:'Test',rows:other}]};
const c=M.calibration(r,true);
assert.equal(c.length,2);assert.equal(c[0].meanClassECE,0);assert.ok(near(c[1].meanClassECE,.2));assert.ok(near(c[1].deltaBrier,-.21));assert.equal(c[1].betterDays,20);assert.equal(c[0].tieDays,20);assert.equal(c[1].classes[0].bins.length,10);assert.equal(c[1].classes[0].sparseN,0);assert.equal(c[1].classes[0].bins.reduce((n,v)=>n+v.n,0),20);assert.equal(M.calibration(r)[1].classes[0].bins,undefined);
assert.throws(()=>M.calibration({...r,models:[r.models[0],{name:'bad',rows:other.slice(1)}]}));assert.throws(()=>M.calibration({...r,models:[r.models[0],{name:'bad',rows:other.map((v,i)=>i===0?{...v,y:1}:v)}]}));assert.throws(()=>M.calibration({...r,models:[r.models[0],{name:'bad',rows:other.map((v,i)=>i===0?{...v,id:'m1'}:v)}]}));
assert.throws(()=>M.calibration({...r,models:[r.models[0],{name:'bad',rows:other.map((v,i)=>i===0?{...v,aKey:'B'}:v)}]}));
assert.equal(M.calibration({...r,models:[]}).length,0);
const q={sport:'football',scope:JSON.stringify(['X','men','teams']),from:'2026-01-01',split:'2026-02-10',to:'2026-03-01',recent:10,bayesian:true,logistic:true,calibration:true};
const rows=Array.from({length:60},(_,i)=>({id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',competition:'League',winner:i%3===0?'draw':i%3===1?1:2}));
const a=M.compare(rows,q),s=M.calibration(a,true);
assert.equal(s.length,a.models.length);assert.equal(s[0].classes.length,3);assert.ok(s.every(v=>v.classes.every(c=>c.bins.reduce((n,b)=>n+b.n,0)===a.testN)));assert.ok(M.sheets(a).some(v=>v.name==='Calibration bins'));
const report=L.build(rows,'football',q,P,M,G);assert.equal(report.scopes[0].calibration.length,8);assert.ok(report.scopes[0].calibration.every(v=>v.n===20));
assert.equal(L.build(rows,'football',{...q,to:'2026-02-15'},P,M,G).scopes[0].calibration.length,0);
console.log('22 calibration regression assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const r=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z')),out=[];
 for(const s of r.sports)for(const v of s.breakdown?.scopes||[]){assert.ok(Array.isArray(v.calibration));assert.equal(v.calibration.length,v.status==='ready'?v.models.length+Number(!!v.bayesian)+Number(!!v.logistic?.metric):0);
  for(const c of v.calibration){assert.equal(c.n,v.testN);assert.equal(c.days,c.betterDays+c.worseDays+c.tieDays);assert.ok(c.meanClassECE>=0&&c.meanClassECE<=1);assert.equal(c.classes.length,s.sport==='football'?3:2);assert.ok(c.classes.every(x=>x.n===v.testN&&x.sparseN<=x.n));out.push({sport:s.sport,scope:v.scope,model:c.model,n:c.n,ece:c.meanClassECE,delta:c.deltaBrier,days:c.days,better:c.betterDays,worse:c.worseDays})}}
 assert.ok(out.length>0);assert.ok(Buffer.byteLength(JSON.stringify(r))<350000);
 console.log('RC29 actual calibration',JSON.stringify(out));
}
