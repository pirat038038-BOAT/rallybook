const assert=require('node:assert/strict'),C=require('../dist/sports-research-manual.js'),P=require('../dist/sports-research-pricing.js'),M=require('../dist/sports-research-models.js'),G=require('../dist/sports-research-glicko.js');
const today='2026-12-04',raw=['basketball','ESPN','men','teams','m1','2026-12-01','A','B','Alpha','Beta','1'],p=rows=>C.preview([C.fields,...rows],today);
const v=p([raw]);assert.equal(v.rows.length,1);assert.equal(v.rows[0].winner,1);assert.equal(v.issues.length,0);
assert.equal(p([raw,raw]).rows.length,0);assert.equal(p([raw,raw]).issues.length,2);
const bad=raw.slice();bad[10]='?';assert.equal(p([raw,bad]).rows.length,0);
const future=raw.slice();future[5]=today;assert.equal(p([future]).issues[0].reason,'invalid_or_nonhistorical_date');
const draw=raw.slice();draw[10]='draw';assert.equal(p([draw]).rows.length,0);draw[0]='football';assert.equal(p([draw]).rows[0].winner,'draw');
assert.throws(()=>C.preview([['sport'],raw],today));
assert.equal(C.preview(P.parse(C.fields.join(',')+'\n'+raw.join(',')),today).rows.length,1);
const r=v.rows[0],auto={sport:r.sport,rows:[r]},audit=x=>C.compare([x],auto)[0];
assert.equal(audit(r).status,'agrees_with_loaded_sample');assert.equal(audit({...r,aKey:'B',bKey:'A',winner:2}).status,'agrees_with_loaded_sample');
assert.equal(audit({...r,aKey:'B',bKey:'A',winner:1}).status,'outcome_conflict');assert.equal(audit({...r,winner:2}).status,'outcome_conflict');
assert.equal(audit({...r,date:'2026-12-02'}).status,'scope_or_date_conflict');assert.equal(audit({...r,aKey:'C'}).status,'participant_conflict');
assert.equal(audit({...r,id:'m2'}).status,'not_in_loaded_sample');assert.equal(audit({...r,sport:'tennis'}).status,'different_sport');assert.equal(C.compare([r],{...auto,rows:[r,r]})[0].status,'ambiguous_auto_identity');
assert.throws(()=>C.compare([r],null));
const sample=Array.from({length:60},(_,i)=>({...r,id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),winner:i%2?1:2}));
const result=C.run(sample,{sport:r.sport,scope:C.scope(r),from:'2026-01-01',split:'2026-02-10',to:'2026-03-01'},M,G);assert.equal(result.testN,20);assert.equal(result.models.length,7);
console.log('23 manual reconciliation assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const fs=require('node:fs'),zlib=require('node:zlib'),F=require('../dist/sports-research-performance.js');for(const sport of ['football','basketball','volleyball','badminton']){const a=F.fromSports(JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz'))),sport),rows=a.rows.slice(0,20).map(v=>({...v,sport})),parsed=C.preview([C.fields,...rows.map(v=>C.fields.map(k=>v[k]))],'2026-12-04');assert.ok(parsed.rows.length>0);assert.ok(C.compare(parsed.rows,{sport,rows:a.rows}).every(v=>v.status==='agrees_with_loaded_sample'));console.log('Manual audit actual archive',sport,parsed.rows.length)}}
