const assert=require('node:assert/strict'),A=require('../dist/sports-research-auto.js');
const now=Date.parse('2026-12-03T14:20:00Z'),w=A.windowFor(now);
assert.equal(w.today,'2026-12-03');assert.equal(w.from,'2026-09-04');assert.equal(w.split,'2026-11-12');assert.equal(w.to,'2026-12-02');
const R={rowsFor:()=>[],summarize:()=>({matches:10,priced:8,coverage:80}),freshPrimary:()=>({market:'moneyline',matches:10,complete:7,coverage:70})};
const scope={key:'k',provider:'X',gender:'men',discipline:'singles'},row={date:'2026-10-01'};
const P={fromTennis:()=>({rows:[row],excluded:2,duplicates:0}),fromSports:()=>({rows:[row],excluded:0,duplicates:0}),scopes:rs=>rs.length?[scope]:[]};
const M={compare:(_rows,q)=>({count:1,trainRows:1,testCandidates:0,testN:0,ratings:[],weightN:0,models:[],scope:q}),report:()=>[]};
const E={adapt:()=>({rows:[]})},F={adapt:()=>({counts:{base:1},reasons:{missing_metadata:1}})};
const lib={R,P,M,E,F,G:{}},io={json:()=>({updatedAt:'2026-12-03T14:10:00Z',generatedAt:'2026-12-03T14:10:00Z',oddsFreshness:{generatedAt:'2026-12-03T14:10:00Z'}}),gz:()=>({generatedAt:'2026-12-03T14:10:00Z'})};
const r=A.validate(A.build(io,lib,now));
assert.equal(r.sports.length,5);assert.ok(r.sports.every(s=>s.status==='insufficient_test'));assert.equal(r.sports[1].footballEvidence.reasons.missing_metadata,1);
assert.equal(A.freshness(r,now),'current');assert.equal(A.freshness(r,now+3600001),'stale');assert.equal(A.freshness(r,now-60001),'clock_mismatch');assert.equal(A.freshOdds(r,now),true);assert.equal(A.freshOdds(r,now+3600001),false);
const missing=A.build({...io,gz:p=>{if(p.includes('2026-09-04'))throw Error('missing');return io.gz()}},lib,now);
assert.equal(missing.sports[0].status,'incomplete_archive');assert.equal(missing.sports[0].missingDays.length,1);assert.equal(missing.sports[0].testN,null);
assert.equal(missing.sports[1].status,'insufficient_test');
assert.throws(()=>A.validate({...r,sports:r.sports.slice(1)}));assert.throws(()=>A.validate({...r,window:{...w,split:w.to}}));
assert.throws(()=>A.validate({...r,sports:r.sports.map(s=>({...s,testN:-1}))}));
const bad=A.build({...io,json:()=>{throw Error('unavailable')}},lib,now);assert.equal(bad.errors.length,4);
assert.equal(A.windowFor(Date.parse('2026-12-03T17:01:00Z')).today,'2026-12-04');
console.log('21 auto-analysis assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const result=require('../scripts/build-research-auto-analysis.cjs').generate(now);assert.equal(result.sports.length,5);assert.equal(result.sports[0].missingDays.length,0);
 assert.ok(result.sports[0].testN>=20);assert.ok(result.sports.every(s=>s.status!=='analysis_error'));
 console.log('Actual auto-analysis',JSON.stringify(result.sports.map(s=>({sport:s.sport,status:s.status,accepted:s.accepted,testN:s.testN,models:s.models.length}))));
}
