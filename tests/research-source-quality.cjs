'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const {calendar,identityTracker,summary,render}=require('../scripts/build-research-archives.cjs');

test('calendar retains empty days between observed results without inventing fixture coverage',()=>{
 const days=['2026-12-28','2026-12-22','2026-12-23','2026-12-28'].map(date=>({date}));
 assert.deepEqual(calendar(days),{start:'2026-12-22',end:'2026-12-28',days:3,absent:4,gap:4,before:'2026-12-23',after:'2026-12-28'});
});

function game(provider,changes={}){
 return {provider,id:'unique-'+provider,date:'2025-06-02',start:'2025-06-02T12:00:00Z',time:'19:00',a:'Alpha',b:'Beta',ak:'a',bk:'b',league:'League 1',gender:'men',home:'a',discipline:'teams',score:[1,2],periods:[],quotes:[],...changes};
}
function join(...rows){
 const model=identityTracker('football');
 for(const r of rows)model.add(r,'main');
 return model.finish();
}

test('three matching observations count as one, reverse orientation and keep both same-day meetings',()=>{
 const one=game('X'),two=game('Y',{a:'Beta',b:'Alpha',home:'b',score:[2,1],start:'2025-06-02T14:00:00+02:00'});
 const three=game('Z'),later=game('X',{id:'2',start:'2025-06-02T14:00:00Z'});
 const report=join(one,two,three,later);
 assert.deepEqual(report.totals,{links:1,overlap:2,review:0});
 assert.equal(report.evidence[0].rows.length,3);
 assert.equal(report.evidence[0].key,join(three,two,one).evidence[0].key);
});

test('conflicting score, team, provider or gender never silently merges',()=>{
 for(const fields of [{score:[1,1]},{home:'b'},{gender:'women'},{provider:'X'}]){
  assert.deepEqual(join(game('X'),game('Y',fields)).totals,{links:0,overlap:0,review:1});
 }
 for(const fields of [{league:'Other'},{b:'Similar Beta'},{start:''},{discipline:'unknown'},{date:'2025-06-01'}]){
  assert.equal(join(game('X'),game('Y',fields)).evidence.length,0);
 }
});

test('paired link binds a gradeable price on the exact line, not the default unrelated market',()=>{
 const q={market:'ah',phase:'archiveOpen',line:-1,at:null,prices:[1.65,2.15],book:'Test',period:'ft',unit:null};
 const other={...q,market:'ml',line:null};
 const row=game('X',{historical:true,quotes:[other,q,{...q,phase:'archiveClose',line:-1.5}]});
 const read=()=>summary({rows:[row]},'football','main')[0];
 assert.equal(read().paired,0);
 row.quotes[2].line=-1;
 const r=read();
 assert.equal(r.paired,1);
 assert.equal(r.pairedExample.market,'ah');
 assert.equal(r.pairedExample.phase,'archiveOpen');
 assert.equal(r.pairedCount,1);
});

test('a version changes with an input even when aggregate counts are identical',()=>{
 const line=(input,day)=>render({},{},{input},day).split('\n')[2];
 assert.equal(line('1','2025-12-01'),line('1','2025-12-02'));
 assert.notEqual(line('1','2025-12-01'),line('2','2025-12-01'));
});

test('shipped index, evidence and display counts are one version for all 19 sports',()=>{
 const root=path.resolve(__dirname,'../dist');
 const vm=require('node:vm'),w={};
 vm.runInNewContext(fs.readFileSync(path.join(root,'research-archive-index.js'),'utf8'),{window:w});
 const proof=JSON.parse(z.gunzipSync(fs.readFileSync(path.join(root,'research-quality-evidence.json.gz'))));
 assert.equal(proof.version,w.ResearchArchiveVersion);
 assert.equal(Object.keys(w.ResearchArchiveIndex).length,19);
 for(const [s,list] of Object.entries(w.ResearchArchiveIndex)){
  const q=w.ResearchArchiveQuality[s],rows=proof.evidence.filter(r=>r.sport===s);
  assert.equal(q.overlap,rows.filter(r=>!r.review).reduce((a,r)=>a+r.rows.length-1,0));
  assert.equal(q.review,rows.filter(r=>r.review).length);
  assert.equal(q.packs.reduce((n,p)=>n+p.n,0),list.reduce((n,b)=>n+b.n,0));
  for(const b of list)if(b.paired)assert(b.pairedCount>0&&b.pairedExample.market);
 }
});
