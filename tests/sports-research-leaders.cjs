const assert=require('node:assert/strict'),K=require('../dist/sports-research-leaders.js'),L=require('../dist/sports-research-scopes.js'),M=require('../dist/sports-research-models.js'),P=require('../dist/sports-research-performance.js'),G=require('../dist/sports-research-glicko.js'),T=require('../dist/sports-research-trends.js'),Q=require('../dist/sports-research-monitor.js');
const to='2026-03-01',rows=[{id:'m1',date:'2026-02-01',aKey:'A',bKey:'B',a:'Alpha',b:'Beta'},{id:'m2',date:'2026-03-01',aKey:'C',bKey:'B',a:'Gamma',b:'Beta'}],rating=(id,r,rd,n,last=to)=>({id,rating:r,rd,volatility:.06,n,last});
const a=K.leaders([rating('A',1800,300,5,'2026-02-01'),rating('B',1700,100,10),rating('C',2000,50,4)],rows,to);
assert.equal(a.rated,3);assert.equal(a.eligible,2);assert.equal(a.shown,2);assert.equal(a.rows[0].id,'B');assert.equal(a.rows[1].name,'Alpha');assert.equal(a.rows[1].idle,28);assert.ok(a.rows[1].rd>300);assert.equal(a.rows[0].rd,100);assert.equal(a.rows[0].conservative,1500);
assert.throws(()=>K.leaders([rating('A',1700,100,5),rating('A',1600,100,5)],rows,to));assert.throws(()=>K.leaders([rating('D',1700,100,5)],rows,to));assert.throws(()=>K.leaders([rating('A',1700,100,5,'2026-03-02')],rows,to));
const many=Array.from({length:40},(_,i)=>rating('P'+i,1500+i,100,5)),manyRows=many.map((v,i)=>({id:'m'+i,date:to,aKey:v.id,bKey:'X',a:v.id,b:'X'}));assert.equal(K.leaders(many,manyRows,to).shown,30);
const w={today:'2026-03-02',from:'2026-01-01',split:'2026-02-10',to},base={provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',competition:'League',country:'Country'};
const sample=Array.from({length:60},(_,i)=>({...base,id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),winner:i%2?1:2}));
const b=L.build(sample,'basketball',w,P,M,G,K);assert.equal(b.scopes[0].leaders.rated,2);assert.equal(b.scopes[0].leaders.eligible,2);
assert.equal(L.build(sample,'football',w,P,M,G,K).scopes[0].leaders,undefined);
const rep={generatedAt:'2026-03-02T00:00:00Z',window:w,errors:[],sports:[{sport:'basketball',breakdown:b,models:[],status:'ready',snapshot:{matches:10,priced:5,coverage:50}}]};
assert.equal(K.flat(rep).length,2);assert.equal(K.sheets(rep,T,L,Q).length,7);assert.equal(K.sheets(rep,T,L,Q)[5].rows.length,3);
console.log('19 automatic rating/report assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),vm=require('node:vm'),r=require('../scripts/build-research-auto-analysis.cjs').generate(Date.parse('2026-12-03T14:20:00Z'));r.trends=T.append(null,r);
 const rows=K.flat(r);assert.ok(rows.length>0);assert.ok(rows.every(v=>v.n>=5&&v.rank<=30&&v.asOf===r.window.to));assert.ok(!rows.some(v=>v.sport==='football'));
 const sheets=K.sheets(r,T,L,Q);assert.equal(sheets.length,12);
 const c={window:{},document:{addEventListener(){},readyState:'loading'},TextEncoder,Uint8Array,DataView,ArrayBuffer,Date,Math,Number,JSON};vm.runInNewContext(fs.readFileSync('dist/excel-export.js','utf8'),c);const bytes=c.window.RallybookExcel.workbook(sheets);assert.ok(Buffer.from(bytes).includes(Buffer.from('xl/charts/chart7.xml')));assert.ok(Buffer.byteLength(JSON.stringify(r))<900000);
 console.log('Automatic rating leaders',JSON.stringify(r.sports.map(s=>({sport:s.sport,rated:s.breakdown?.scopes.reduce((n,v)=>n+(v.leaders?.rated||0),0),eligible:s.breakdown?.scopes.reduce((n,v)=>n+(v.leaders?.eligible||0),0),shown:rows.filter(v=>v.sport===s.sport).length}))),'XLSX bytes',bytes.length,'report bytes',Buffer.byteLength(JSON.stringify(r)));
}
