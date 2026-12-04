const assert=require('node:assert/strict'),P=require('../dist/sports-research-performance.js'),X=require('../dist/sports-research-scope-root.js');
const b={provider:'Scores24',id:'m1',gender:'men',aKey:'A',bKey:'B',a:'A',b:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',status:'completed',score:[2,1],winner:1,competition:'League',country:'Country'};
const missing={...b,id:'m2',gender:''},rows=[b,missing,{...missing,id:'m3',gender:'invalid',winner:2},{...missing,id:'m4',status:'scheduled'},{...missing,id:'m5'},{...missing,id:'m5'},{...missing,id:'m6',provider:'AiScore',competition:'Other'}];
assert.equal(P.inspect(missing,'football').reason,'scope');assert.equal(P.inspect(missing,'football',true).reason,null);assert.equal(P.fromSports({sport:'football',matches:[missing]},'football').rows.length,0);
const doc={sport:'football',matches:rows},r=X.audit(doc,'football',P);
assert.equal(r.raw,7);assert.equal(r.missing,6);assert.equal(r.scopeOnly,2);assert.equal(r.otherBlocker,4);assert.equal(r.genderBlank,5);assert.equal(r.genderInvalid,1);assert.equal(r.otherReasons.duplicate_identity,2);assert.equal(r.otherReasons.winner_mismatch,1);assert.equal(r.otherReasons.not_completed,1);assert.equal(r.providers.length,2);assert.equal(r.competitions.length,2);assert.equal(P.fromSports(doc,'football').rows.length,1);assert.equal(missing.gender,'');
const bd=X.audit({sport:'badminton',matches:[{...missing,discipline:''},{...b,id:'x',discipline:'unknown'}]},'badminton',P);assert.equal(bd.bothMissing,1);assert.equal(bd.disciplineBlank,2);assert.equal(bd.scopeOnly,2);
assert.equal(X.flat({rows:[r]},'providers').length,2);
const many=X.audit({sport:'football',matches:Array.from({length:35},(_,i)=>({...missing,id:'k'+i,competition:'L'+i}))},'football',P);assert.equal(many.competitions.length,30);assert.equal(many.omittedScopeOnly,5);assert.equal(many.competitionGroups,35);
console.log('23 scope root-cause assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const r=require('../scripts/build-research-auto-analysis.cjs').generateScopeRoot(Date.parse('2026-12-03T14:20:00Z'));
 assert.equal(r.rows.length,4);assert.ok(r.rows.every(v=>v.missing===v.scopeOnly+v.otherBlocker));assert.ok(Buffer.byteLength(JSON.stringify(r))<150000);
 console.log('Actual scope root cause',JSON.stringify(r.rows.map(({sport,raw,missing,scopeOnly,otherBlocker,providers,competitions,otherReasons})=>({sport,raw,missing,scopeOnly,otherBlocker,otherReasons,providers:providers.map(({provider,missing,scopeOnly})=>({provider,missing,scopeOnly})),topCompetitions:competitions.slice(0,3).map(({provider,competition,scopeOnly})=>({provider,competition,scopeOnly}))}))));
}
