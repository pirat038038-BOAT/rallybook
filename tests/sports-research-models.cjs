const assert=require('node:assert/strict'),M=require('../dist/sports-research-models.js');
const scope=JSON.stringify(['X','men','teams']),q={sport:'football',scope,from:'2026-11-01',split:'2026-11-06',to:'2026-11-30',recent:5,surface:''};
const rows=Array.from({length:30},(_,i)=>({id:'m'+i,date:'2026-11-'+String(i+1).padStart(2,'0'),provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',winner:i%3===0?'draw':i%3===1?1:2}));
const r=M.compare(rows,q),rep=M.report(r);
assert.equal(r.count,30);assert.equal(r.trainRows,5);assert.equal(r.testN,25);assert.equal(r.models.length,5);assert.equal(r.classes.length,3);assert.equal(r.h2hKnown,25);
assert.ok(r.models.every(m=>m.rows.every(v=>Math.abs(v.p.reduce((s,n)=>s+n,0)-1)<1e-10)));
assert.ok(r.models.every(m=>m.rows.every((v,i)=>v.id===r.models[0].rows[i].id&&v.y===r.models[0].rows[i].y)));
assert.ok(Math.abs(rep[0].brier-2/9)<1e-12);assert.ok(Math.abs(rep[0].accuracy-1/3)<1e-12);
const changed=rows.map(v=>v.date>=q.split?{...v,winner:1}:v);
assert.equal(JSON.stringify(M.compare(changed,q).models.map(m=>m.rows[0].p)),JSON.stringify(r.models.map(m=>m.rows[0].p)));
const sameDay=[...rows,{...rows[5],id:'extra',winner:1}],s=M.compare(sameDay,q);
assert.equal(JSON.stringify(s.models[3].rows[0].p),JSON.stringify(s.models[3].rows[1].p));
assert.equal(s.models[3].rows[1].priorA,5);
const reverseRows=rows.map(v=>({...v,aKey:v.bKey,bKey:v.aKey,winner:v.winner==='draw'?'draw':3-v.winner}));
const rr=M.compare(reverseRows,q);
assert.equal(JSON.stringify(rr.models[3].rows[0].p),JSON.stringify([...r.models[3].rows[0].p].reverse()));
assert.equal(M.compare(rows,{...q,to:'2026-11-10'}).models.length,0);
assert.throws(()=>M.compare([...rows,rows[0]],q));
assert.throws(()=>M.compare(rows,{...q,recent:3}));
const binary=rows.map(v=>({...v,winner:v.winner==='draw'?1:v.winner}));
const b=M.compare(binary,{...q,sport:'basketball'});
assert.equal(b.classes.length,2);assert.equal(b.models.length,5);assert.equal(M.report(b)[0].brier,.25);
assert.throws(()=>M.compare(rows,{...q,sport:'basketball'}));
assert.equal(M.sheets(r).length,5);assert.equal(M.sheets(r)[3].rows.length,126);
assert.throws(()=>M.metrics([{p:[.5,.6],y:1}],2));
assert.equal(M.compare([...rows,...rows.map(v=>({...v,provider:'Y'}))],q).count,30);
console.log('25 multi-sport model assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib'),vm=require('node:vm'),P=require('../dist/sports-research-performance.js');
 for(const sport of ['football','basketball','volleyball','badminton']){
 const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz'))),p=P.fromSports(doc,sport),scope=P.scopes(p.rows)[0].key,dates=p.rows.filter(x=>JSON.stringify([x.provider,x.gender,x.discipline])===scope).map(x=>x.date).sort(),from=dates[0],to=dates.at(-1),split=dates[Math.floor(dates.length*.6)];
 if(from<split&&split<=to){const result=M.compare(p.rows,{sport,scope,from,split,to,recent:10,surface:''});assert.ok(result.count>0);console.log(sport,'scope',result.count,'test eligible',result.testN)}
 }
 const c={window:{},document:{addEventListener(){},readyState:'loading'},TextEncoder,Uint8Array,DataView,ArrayBuffer,Date,Math,Number,JSON};
 vm.runInNewContext(fs.readFileSync('dist/excel-export.js','utf8'),c);const bytes=c.window.RallybookExcel.workbook(M.sheets(r));assert.ok(Buffer.from(bytes).includes(Buffer.from('xl/charts/chart5.xml')));console.log('Multi-model XLSX bytes',bytes.length);
}
