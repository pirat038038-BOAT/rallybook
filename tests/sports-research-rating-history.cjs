const assert=require('node:assert/strict'),G=require('../dist/sports-research-glicko.js'),R=require('../dist/sports-research-rating-history.js'),F=require('../dist/sports-research-football.js'),P=require('../dist/sports-research-performance.js');
const scope=JSON.stringify(['X','men','teams']),q={sport:'basketball',scope,from:'2026-11-01',to:'2026-11-30',surface:''};
const row={id:'m1',date:'2026-11-01',provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',winner:1};
const rows=[row,{...row,id:'m2',winner:2},{...row,id:'m3',date:'2026-11-10'}],r=R.history(G,rows,q,'A');
assert.equal(r.points.length,2);assert.equal(r.matches.length,3);assert.equal(r.matches[0].ownRating,1500);assert.equal(r.matches[1].ownRating,1500);assert.equal(r.matches[1].opponentN,0);assert.equal(r.matches[2].ownN,2);assert.equal(r.points[1].n,3);assert.ok(r.matches[2].ownRD>r.points[0].rd);assert.equal(R.buckets(r.matches).at(-1).n,3);assert.equal(R.buckets(r.matches).at(-1).w,2);
assert.equal(R.history(G,rows,q,'B').matches[0].result,'L');assert.equal(R.sheets(r).length,6);assert.throws(()=>R.history(G,[...rows,row],q,'A'));assert.throws(()=>R.history(G,rows,{...q,sport:'football'},'A'));
const fb={...row,id:'espn-football-42',provider:'ESPN',aId:'11',bId:'12',date:'2026-11-01',start:'2026-11-01T12:00:00Z',status:'completed',score:[1,0]};
const f=F.adapt({sport:'football',matches:[fb,{...fb,id:'other',provider:'Other'}]},P);
assert.equal(f.counts.base,2);assert.equal(f.reasons.missing_metadata,1);assert.equal(f.reasons.non_ESPN,1);assert.equal(f.rows.length,0);
console.log('18 rating history and evidence assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib'),E=require('../dist/sports-research-tennis-elo.js'),M=require('../dist/sports-research-models.js'),vm=require('node:vm');
 const days=[];for(let i=89;i>=0;i--){const date=new Date(Date.UTC(2026,11,2)-i*86400000).toISOString().slice(0,10);days.push(E.adapt(JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/daily/dates/'+date+'.json.gz'))),date))}
 const p=P.fromTennis(days);assert.ok(p.rows.length>0);console.log('Tennis 90 days accepted',p.rows.length,'excluded',p.excluded,'duplicates',p.duplicates);
 for(const s of P.scopes(p.rows).slice(0,4)){const q={sport:'tennis',scope:s.key,from:days.length?'2026-09-04':'',split:'2026-11-12',to:'2026-12-02',recent:10,surface:'',advanced:true},a=M.compare(p.rows,q,G);console.log(s.key,'test eligible',a.testN,'rating IDs',a.ratings.length);if(a.ratings.length){const h=R.history(G,p.rows,q,a.ratings[0].id);assert.ok(h.points.length>0);assert.ok(Math.abs(h.points.at(-1).rating-a.ratings[0].rating)<1e-8)}}
 const fbDoc=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/football/history.json.gz'))),audit=F.adapt(fbDoc,P);console.log('Football evidence rejection',JSON.stringify(audit.reasons));
 const c={window:{},document:{addEventListener(){},readyState:'loading'},TextEncoder,Uint8Array,DataView,ArrayBuffer,Date,Math,Number,JSON};vm.runInNewContext(fs.readFileSync('dist/excel-export.js','utf8'),c);const bytes=c.window.RallybookExcel.workbook(R.sheets(r));assert.ok(Buffer.from(bytes).includes(Buffer.from('xl/charts/chart6.xml')));console.log('Rating XLSX bytes',bytes.length);
}
