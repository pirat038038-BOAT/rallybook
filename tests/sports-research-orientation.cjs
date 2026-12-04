const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js'),G=require('../dist/sports-research-glicko.js'),E=require('../dist/sports-research-tennis-elo.js'),P=require('../dist/sports-research-performance.js');
const scope=JSON.stringify(['X','men','singles']),q={sport:'tennis',scope,gender:'men',discipline:'singles',from:'2026-01-01',split:'2026-02-10',to:'2026-03-01',recent:10,advanced:true,bayesian:true,logistic:true,calibration:true};
const rows=Array.from({length:60},(_,i)=>({id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'X',gender:'men',discipline:'singles',aKey:'A',bKey:'B',a:'Alpha',b:'Beta',winner:i%3?1:2}));
const flip=r=>({...r,aKey:r.bKey,bKey:r.aKey,a:r.b,b:r.a,winner:3-r.winner});
const winnerFirst=rows.map(r=>r.winner===2?flip(r):r),before=JSON.stringify(winnerFirst),a=M.compare(rows,q,G),b=M.compare(winnerFirst,q,G);
assert.equal(b.orientationAudit.basis,'lexical_participant_key');assert.equal(JSON.stringify(b.orientationAudit.sourceOutcomeCounts),'[60,0]');assert.equal(JSON.stringify(b.orientationAudit.orientedOutcomeCounts),'[40,20]');assert.equal(b.orientationAudit.flippedRows,20);
assert.equal(b.logistic.status,'fitted');assert.equal(JSON.stringify(a.logistic),JSON.stringify(b.logistic));assert.equal(JSON.stringify(a.models),JSON.stringify(b.models));assert.equal(JSON.stringify(a.ratings),JSON.stringify(b.ratings));assert.equal(JSON.stringify(winnerFirst),before);assert.equal(JSON.stringify(M.calibration(a,true)),JSON.stringify(M.calibration(b,true)));
assert.equal(JSON.stringify(M.compare(rows.map(flip),q,G).models),JSON.stringify(a.models));
const basketball=M.compare(winnerFirst,{...q,sport:'basketball'},G);assert.equal(basketball.orientationAudit.basis,'source_order');assert.equal(basketball.orientationAudit.flippedRows,0);assert.equal(basketball.logistic.status,'insufficient_classes');
const e=rs=>E.replay(rs.map(r=>({...r,availableDay:r.date})),q,32,'fixed','A',true);
assert.equal(JSON.stringify(e(rows)),JSON.stringify(e(winnerFirst)));assert.ok(e(winnerFirst).predictions.some(x=>x.y===0)&&e(winnerFirst).predictions.some(x=>x.y===1));
assert.ok(M.sheets(b)[0].rows.some(r=>r[0]==='Side orientation'&&r[1]==='lexical_participant_key'));
const noLeak=M.compare(winnerFirst.map(r=>r.date>=q.split?{...r,winner:3-r.winner}:r),q,G);assert.equal(JSON.stringify(noLeak.logistic.coefficients),JSON.stringify(b.logistic.coefficients));assert.equal(JSON.stringify(noLeak.models.map(m=>m.rows[0].p)),JSON.stringify(b.models.map(m=>m.rows[0].p)));
console.log('19 orientation regression assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const B=require('../scripts/build-research-auto-analysis.cjs'),r=B.assemble(Date.parse('2026-12-03T14:20:00Z')),s=r.sports.find(v=>v.sport==='tennis'),out=[];
 assert.equal(r.modelOrientation,'tennis_lexical_participant_key_v1');
 for(const v of s.breakdown.scopes){
  const o=v.orientationAudit;assert.equal(o.basis,'lexical_participant_key');assert.equal(o.sourceOutcomeCounts.reduce((a,b)=>a+b,0),v.train+v.testCandidates);assert.equal(o.orientedOutcomeCounts.reduce((a,b)=>a+b,0),v.train+v.testCandidates);
  assert.equal(v.logistic.classCounts.reduce((a,b)=>a+b,0),v.logistic.trainN);
  assert.ok(v.calibration.every(c=>c.n===v.testN));
  out.push({scope:v.scope,orientation:o,fit:v.logistic.status,fitN:v.logistic.trainN,fitClasses:v.logistic.classCounts,testN:v.testN,logistic:v.logistic.metric,neutralECE:v.calibration.find(c=>c.model==='Neutral')?.meanClassECE??null});
 }
 assert.ok(out.length>0);assert.ok(Buffer.byteLength(JSON.stringify(r))<=900000);assert.ok(r.qualityHistory&&r.extended&&r.recovery&&r.metadata&&r.route&&r.scopeRoot);
 console.log('RC30 actual tennis orientation and model release check',JSON.stringify(out));
}
