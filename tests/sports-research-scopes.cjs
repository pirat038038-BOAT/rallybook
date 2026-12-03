const assert=require('node:assert/strict'),L=require('../dist/sports-research-scopes.js'),P=require('../dist/sports-research-performance.js'),M=require('../dist/sports-research-models.js'),G=require('../dist/sports-research-glicko.js');
const w={from:'2026-01-01',split:'2026-02-10',to:'2026-03-01'},base={provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',competition:'League 1',country:'Country',level:''};
const rows=Array.from({length:60},(_,i)=>({...base,id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),winner:i%3?1:2}));
const r=L.build(rows,'basketball',w,P,M,G);
assert.equal(r.totalScopes,1);assert.equal(r.scopes[0].testN,20);assert.equal(r.scopes[0].models.length,7);assert.equal(r.competitions[0].testN,20);assert.equal(r.competitions[0].models.length,7);assert.equal(L.flat(r,'competitions').length,7);
const mixed=[...rows,...rows.map(v=>({...v,provider:'Y',gender:'women'}))],m=L.build(mixed,'basketball',w,P,M,G);
assert.equal(m.totalScopes,2);assert.equal(m.competitions.length,2);assert.equal(m.scopes.every(v=>v.testN===20),true);
const late=rows.filter(v=>v.date>=w.split).map(v=>({...v,provider:'Z',competition:'Test only'})),a=L.build([...mixed,...late],'basketball',w,P,M,G);
assert.equal(a.testOnlyScopes,1);assert.equal(a.scopes.length,2);assert.equal(a.totalCompetitions,3);assert.equal(a.omittedCompetitionGroups,1);
const missing=L.build(rows.map(v=>({...v,competition:''})),'basketball',w,P,M,G);assert.equal(missing.unknownCompetition,60);assert.equal(missing.competitions.length,0);
const small=L.build(rows.map((v,i)=>({...v,competition:i%2?'A':'B'})),'basketball',w,P,M,G);assert.equal(small.competitions.length,2);assert.equal(small.competitions.every(v=>v.testN===10&&v.models.length===0),true);
const many=L.build(Array.from({length:13},(_,i)=>({...rows[0],provider:'P'+i})),'basketball',w,P,M,G);assert.equal(many.scopes.length,12);assert.equal(many.omittedTrainingScopes,1);
assert.equal(L.flat(many,'scopes').length,12);
const noTrain=L.build(late,'basketball',w,P,M,G);assert.equal(noTrain.scopes.length,0);
console.log('21 multi-scope assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const actual=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z'));for(const s of actual.sports){assert.ok(s.breakdown,s.sport);const b=s.breakdown;assert.ok(b.scopes.length<=12&&b.competitions.length<=20);assert.equal(b.scopes.length+b.omittedTrainingScopes+b.testOnlyScopes,b.totalScopes);console.log('Multi-scope',s.sport,JSON.stringify({total:b.totalScopes,selected:b.scopes.length,ready:b.scopes.filter(v=>v.status==='ready').length,competitionGroups:b.totalCompetitions,competitionReady:b.competitions.filter(v=>v.status==='ready').length,unknownCompetition:b.unknownCompetition,testN:b.scopes.reduce((n,v)=>n+(v.testN||0),0)}))}}
