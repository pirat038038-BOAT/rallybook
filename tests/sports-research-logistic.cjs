const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js'),L=require('../dist/sports-research-scopes.js'),P=require('../dist/sports-research-performance.js'),G=require('../dist/sports-research-glicko.js');
const near=(a,b)=>Math.abs(a-b)<1e-10,eq=(a,b)=>a.length===b.length&&a.every((v,i)=>near(v,b[i]));
const train=Array.from({length:60},(_,i)=>({x:i%2?[1,1,1]:[-1,-1,-1],y:i%2?0:1}));
const f=M.logisticFit(train,2);assert.equal(f.status,'fitted');assert.equal(f.trainN,60);assert.ok(f.coefficients.every(x=>x>0));
assert.ok(M.logisticPredict([1,1,1],f.coefficients,2)[0]>.5);
assert.ok(eq(M.logisticPredict([1,1,1],f.coefficients,2),M.logisticPredict([-1,-1,-1],f.coefficients,2).reverse()));
assert.equal(M.logisticFit(train.slice(0,29),2).status,'insufficient_training');
assert.equal(M.logisticFit(train.map(v=>({...v,y:0})),2).status,'insufficient_classes');
assert.throws(()=>M.logisticFit([{x:[0,NaN,0],y:0}],2));
assert.throws(()=>M.logisticFeatures([[.5,.5],[0,1],[.5,.5]]));
const scope=JSON.stringify(['X','men','teams']),q={sport:'football',scope,from:'2026-01-01',split:'2026-02-10',to:'2026-03-01',recent:10,bayesian:true,logistic:true};
const rows=Array.from({length:60},(_,i)=>({id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',competition:'League',winner:i%3===0?'draw':i%3===1?1:2}));
const r=M.compare(rows,q),m=r.models.at(-1);assert.equal(r.logistic.trainN,35);assert.equal(r.logistic.status,'fitted');assert.equal(m.name,M.logisticName);assert.equal(m.rows.length,20);
assert.ok(m.rows.every((v,i)=>v.id===r.models[0].rows[i].id&&v.y===r.models[0].rows[i].y&&near(v.p.reduce((a,b)=>a+b,0),1)&&v.p.every(x=>x>0&&x<1)));
const changed=M.compare(rows.map(v=>v.date>=q.split?{...v,winner:1}:v),q);assert.ok(eq(changed.logistic.coefficients,r.logistic.coefficients));assert.ok(eq(changed.models.at(-1).rows[0].p,m.rows[0].p));
const same=M.compare([...rows,{...rows[40],id:'zz',winner:2}],q).models.at(-1);assert.ok(eq(same.rows[0].p,same.rows[1].p));
const rev=M.compare(rows.map(v=>({...v,aKey:v.bKey,bKey:v.aKey,winner:v.winner==='draw'?'draw':3-v.winner})),q);assert.ok(eq(rev.logistic.coefficients,r.logistic.coefficients));assert.ok(eq(rev.models.at(-1).rows[0].p,m.rows[0].p.slice().reverse()));
const early=M.compare(rows,{...q,split:'2026-01-15'});assert.equal(early.logistic.status,'insufficient_training');assert.ok(!early.models.some(v=>v.name===M.logisticName));
assert.equal(M.compare(rows,{...q,logistic:false}).logistic,null);
const binary=rows.map(v=>({...v,winner:v.winner==='draw'?1:v.winner}));
const b=M.compare(binary,{...q,sport:'basketball',advanced:true},G);assert.equal(b.models.length,9);assert.equal(b.models.at(-1).rows[0].p.length,2);
const s=L.build(binary,'basketball',q,P,M,G);assert.equal(s.scopes[0].models.length,7);assert.equal(s.competitions[0].models.length,7);assert.equal(s.scopes[0].logistic.metric.n,20);
assert.equal(L.build(binary,'basketball',{...q,to:'2026-02-15'},P,M,G).scopes[0].logistic.metric,null);
console.log('28 logistic regression assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const r=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z')),out=[];
 for(const s of r.sports)for(const v of s.breakdown?.scopes||[]){const f=v.logistic;assert.ok(f);assert.ok(f.trainN<=v.train);if(f.metric){assert.equal(f.metric.n,v.testN);assert.equal(f.status,'fitted');assert.ok(f.metric.brier>=0&&f.metric.brier<=1)}out.push({sport:s.sport,scope:v.scope,fitN:f.trainN,fitStatus:f.status,testN:v.testN,metric:f.metric,historical:v.models.find(m=>m.name==='Historical form')?.brier??null,bayesian:v.bayesian?.brier??null})}
 // Actual archive availability is not a fixed invariant. Assert the exact
 // fit gate and score eligibility instead of requiring a ready model.
 for(const s of r.sports)for(const v of s.breakdown?.scopes||[]){
  const f=v.logistic,expected=f.trainN<30?'insufficient_training':f.classCounts.some(n=>n<5)?'insufficient_classes':'fitted';
  assert.equal(f.classCounts.reduce((a,b)=>a+b,0),f.trainN);
  assert.equal(f.status,expected);
  assert.equal(Boolean(f.metric),expected==='fitted'&&v.status==='ready');
  assert.equal(f.coefficients!==null,expected==='fitted');
 }
 assert.ok(Buffer.byteLength(JSON.stringify(r))<350000);
 console.log('RC28 actual logistic fit gates',JSON.stringify(r.sports.flatMap(s=>(s.breakdown?.scopes||[]).map(v=>({sport:s.sport,scope:v.scope,trainN:v.logistic.trainN,classes:v.logistic.classCounts,fit:v.logistic.status,testN:v.testN})))));
 // Separate historical replay with a predeclared 60% chronological split
 // and largest archived scope, no selection by model performance.
 const fs=require('node:fs'),z=require('node:zlib'),checks=[];
 for(const sport of ['football','basketball','volleyball','badminton']){
  const doc=JSON.parse(z.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz'))),p=P.fromSports(doc,sport),scope=P.scopes(p.rows)[0]?.key;
  if(!scope)continue;
  const dates=p.rows.filter(x=>JSON.stringify([x.provider,x.gender,x.discipline])===scope&&x.date<'2026-12-03').map(x=>x.date).sort();
  if(dates.length<2)continue;
  const from=dates[0],split=dates[Math.floor(dates.length*.6)],to=dates.at(-1);
  if(from>=split||split>to)continue;
  const a=M.compare(p.rows,{sport,scope,from,split,to,recent:10,logistic:true,advanced:true},G),f=a.logistic,m=a.models.find(x=>x.name===M.logisticName);
  const expected=f.trainN<30?'insufficient_training':f.classCounts.some(n=>n<5)?'insufficient_classes':'fitted';
  assert.equal(f.status,expected);assert.equal(Boolean(m),expected==='fitted'&&a.testN>=20);
  if(m){assert.equal(m.rows.length,a.testN);assert.ok(m.rows.every((x,i)=>x.id===a.models[0].rows[i].id&&x.y===a.models[0].rows[i].y));M.metrics(m.rows,a.classes.length)}
  checks.push({sport,scope,from,split,to,fit:f.status,trainN:f.trainN,classCounts:f.classCounts,testN:a.testN,metric:m?M.metrics(m.rows,a.classes.length):null});
 }
 assert.ok(checks.length>0);
 console.log('RC29 separate chronological logistic replay',JSON.stringify(checks));
 console.log('RC28 actual logistic same-sample metrics',JSON.stringify(out));
}
