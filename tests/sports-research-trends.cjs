const assert=require('node:assert/strict'),T=require('../dist/sports-research-trends.js'),A=require('../dist/sports-research-auto.js');
function report(t,n=10,c=5){const now=Date.parse(t);return {generatedAt:t,window:A.windowFor(now),oddsAt:t,sports:A.sports.map(sport=>({sport,status:'insufficient_test',snapshot:{matches:n,priced:c},fresh:{matches:n,complete:c},trainN:30,testN:4,models:[]}))}}
const r=report('2026-12-03T12:01:00Z'),a=T.append(null,r);
assert.equal(a.hourly.length,1);assert.equal(a.daily.length,1);
let b=T.append(a,report('2026-12-03T12:40:00Z',10,6));assert.equal(b.hourly.length,1);assert.equal(b.daily[0].sports[0].priced,6);
b=T.append(b,report('2026-12-03T13:00:00Z',20,10));assert.equal(b.hourly.length,2);assert.equal(b.daily.length,1);
b=T.append(b,report('2026-12-03T17:00:00Z',10,8));assert.equal(b.daily.length,2);assert.equal(b.daily[1].day,'2026-12-04');
const w=T.summarize(b,'tennis','week')[0];assert.equal(w.observed,2);assert.equal(w.matches,30);assert.equal(w.coverage,60);
const unknown=report('2026-12-04T17:01:00Z',null,null);b=T.append(b,unknown);assert.equal(T.summarize(b,'tennis','week')[0].coverage,null);
assert.throws(()=>T.append(b,r));assert.throws(()=>T.validate({...b,daily:[b.daily[0],b.daily[0]]}));
let h=null;for(let i=0;i<100;i++)h=T.append(h,report(new Date(Date.UTC(2026,0,i+1)).toISOString()));assert.equal(h.daily.length,90);assert.equal(h.hourly.length,7);
const stale=report('2026-12-03T13:00:00Z');stale.oddsAt='2026-12-03T11:59:00Z';assert.equal(T.append(null,stale).daily[0].sports[0].freshMatches,null);
assert.equal(T.rank(r).length,0);
const rank=report('2026-12-03T13:00:00Z');rank.sports[0].models=[{name:'A',brier:.2,logloss:.5},{name:'B',brier:.1,logloss:.4}];assert.equal(T.rank(rank)[0].name,'B');
console.log('19 research history assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const actual=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z')),h=T.append(null,actual);assert.equal(h.daily[0].sports.length,5);assert.ok(T.rank(actual).length>0);console.log('Actual history observation bytes',Buffer.byteLength(JSON.stringify(h)));}
