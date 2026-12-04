const assert=require('node:assert/strict'),P=require('../dist/sports-research-performance.js');
const date='2026-12-01',base={id:'a',date,start:'2026-12-01T10:00:00+07:00',provider:'ESPN',gender:'men',aKey:'A',bKey:'B',a:'A',b:'B',status:'completed',score:[2,0],winner:1};
const doc={sport:'football',matches:[base,{...base,id:'b',aKey:'B',bKey:'A',score:[1,1],winner:'draw'},{...base,id:'c',provider:'Other'},{...base,id:'d',winner:2},{...base,id:'e',status:'retired'}]};
const p=P.fromSports(doc,'football');assert.equal(p.rows.length,3);assert.equal(p.excluded,2);
const key=P.scopes(p.rows)[0].key;assert.equal(P.participants(p.rows,key).length,2);
const q={scope:key,a:'A',b:'B',before:'2026-12-02',n:0};
const r=P.analyze(p.rows,q);assert.equal(r.a.w,1);assert.equal(r.a.d,1);assert.equal(r.b.l,1);assert.equal(r.h2hA.n,2);
assert.equal(P.analyze(p.rows,{...q,before:date}).a.n,0);assert.equal(P.analyze(p.rows,{...q,before:date}).a.winPct,null);
assert.equal(P.fromSports({...doc,matches:[base,{...base,status:'scheduled'}]},'football').rows.length,0);
assert.throws(()=>P.analyze(p.rows,{...q,a:'B'}));
const tennis={date,availableDay:date,aKey:'A',bKey:'B',a:'A',b:'B',winner:1,gender:'women',discipline:'singles',surface:'clay'};
const day={rows:Array.from({length:6},(_,i)=>({...tennis,id:'te-'+i})),inputCount:6,rawIds:Array.from({length:6},(_,i)=>'te-'+i)};
const t=P.fromTennis([day]);const tq={...q,scope:P.scopes(t.rows)[0].key,n:5};
assert.equal(P.analyze(t.rows,tq).a.n,6);assert.equal(P.analyze(t.rows,{...tq,surface:'grass'}).a.n,0);assert.equal(P.fromTennis([day,day]).duplicates,12);
assert.equal(P.fromSports({sport:'basketball',matches:[{...base,score:[1,1],winner:'draw'}]},'basketball').rows.length,0);
console.log('15 performance/H2H assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib');
 for(const sport of ['football','basketball','volleyball','badminton']){
 const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz')));
 const r=P.fromSports(doc,sport);assert.equal(r.rows.length+r.duplicates+r.excluded,doc.matches.length);console.log(sport,r.rows.length,r.excluded,r.duplicates);assert.ok(r.rows.length>0,sport+' no valid history')}
}
