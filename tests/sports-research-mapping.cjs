const assert=require('node:assert/strict'),F=require('../dist/sports-research-mapping.js'),C=require('../dist/sports-research-manual.js'),W=require('../dist/sports-research-workbook.js');
const row=['basketball','ESPN','men','teams','0001','2026-12-01','A','B','Alpha','Beta','1'],map=F.fields.map((_,i)=>i);
assert.deepEqual(F.guess(F.fields),map);assert.equal(F.guess(['Sport','กีฬา'])[0],-1);assert.equal(F.guess(['Match ID'])[4],0);
const rev=F.fields.slice().reverse(),x=F.remap([['title'],rev,row.slice().reverse()],1,F.guess(rev));assert.deepEqual(x.rows[1],row);assert.equal(x.lineNumbers[0],3);
assert.throws(()=>F.remap([F.fields,row],0,Array(11).fill(0)));
assert.equal(C.preview(x.rows,'2026-12-04').rows[0].id,'0001');
const d=row.slice();d[5]={number:'46023'};assert.equal(F.remap([F.fields,d],0,map).rows[1][5],'2026-01-01');
d[5]={number:'0'};assert.equal(F.remap([F.fields,d],0,map,true).rows[1][5],'1904-01-01');
d[5]={number:'60'};assert.equal(F.remap([F.fields,d],0,map).rows[1][5],'[INVALID CELL TYPE]');
const n=row.slice();n[4]={number:'1'};assert.equal(C.preview(F.remap([F.fields,n],0,map).rows,'2026-12-04').rows.length,0);
n[4]='[FORMULA NOT IMPORTED]';assert.equal(C.preview(F.remap([F.fields,n],0,map).rows,'2026-12-04').rows.length,0);
const w=row.slice();w[10]={number:'2'};assert.equal(C.preview(F.remap([F.fields,w],0,map).rows,'2026-12-04').rows[0].winner,2);
assert.throws(()=>W.open(new ArrayBuffer(10)));
assert.throws(()=>F.remap([F.fields,...Array.from({length:5001},()=>row)],0,map));
assert.equal(F.remap([F.fields,[],row],0,map).lineNumbers[0],3);
console.log('16 mapping/validation assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),vm=require('node:vm');const c={window:{},document:{addEventListener(){},readyState:'loading'},TextEncoder,Uint8Array,DataView,ArrayBuffer,Date,Math,Number,JSON};vm.runInNewContext(fs.readFileSync('dist/excel-export.js','utf8'),c);
 const bytes=c.window.RallybookExcel.workbook([{name:'Research Manual',rows:[F.fields,row]}]);
 (async()=>{const z=W.open(bytes.buffer);assert.ok((await z.read('xl/workbook.xml')).includes('Research Manual'));assert.ok((await z.read('xl/worksheets/sheet1.xml')).includes('0001'));const broken=bytes.slice(),marker=Buffer.from(broken).indexOf(Buffer.from('0001'));assert.ok(marker>=0);broken[marker]=65;await assert.rejects(()=>W.open(broken.buffer).read('xl/worksheets/sheet1.xml'));console.log('XLSX ZIP roundtrip and checksum rejection passed',bytes.length)})().catch(e=>{console.error(e);process.exitCode=1})
}
