const assert=require('node:assert/strict'),X=require('../dist/sports-research-extended.js'),R=require('../dist/sports-research-core.js'),P=require('../dist/sports-research-performance.js'),M=require('../dist/sports-research-models.js'),G=require('../dist/sports-research-glicko.js');
const today='2026-12-03',ws=X.windows(today);assert.equal(ws[0].from,'2026-09-04');assert.equal(ws[1].from,'2026-06-06');assert.equal(ws[2].from,'2025-12-03');assert.equal(ws[2].split,'2026-11-12');assert.equal(X.calendar(ws[2]).length,365);
assert.throws(()=>X.windows('2026-02-30'));
const dates={'2026-12-01':{matches:10,priced:8},'2026-12-02':{matches:5,priced:4}},docs={tennis:{dates}};
const a=X.audit('tennis',ws[0],docs,[{date:'2026-12-01'}],new Set(['2026-12-01','2026-12-02']),R);
assert.equal(a.indexedDays,2);assert.equal(a.missingIndexDays,88);assert.equal(a.indexedCoverage,80);assert.equal(a.fullCalendarCoverage,null);assert.equal(a.acceptedDays,1);assert.equal(a.days[0].accepted,null);assert.equal(a.days.at(-1).accepted,0);
assert.equal(X.audit('football',ws[0],{},null,new Set(),R).missingIndexDays,null);
const E={adapt:(_,d)=>({rows:[],inputCount:0,rawIds:[]})},empty={rows:[],excluded:0,duplicates:0};
const io={json:p=>p==='daily/index.json'?docs.tennis:{},gz:p=>{if(p.includes('2025-12-03'))throw Error('missing');return {}}},lib={R,E,P:{...P,fromSports:()=>empty},M,G};
const r=X.build(io,lib,today);assert.equal(r.rows.length,15);assert.equal(r.rows[0].archiveReadDays,90);assert.equal(r.rows[2].archiveReadDays,364);assert.equal(r.rows[2].status,'incomplete_archive');assert.equal(r.rows[0].status,'insufficient_training');assert.equal(r.rows[3].archiveBasis,'consolidated_partial_unknown');assert.equal(r.rows[3].archiveReadDays,null);assert.equal(X.flat(r).length,15);
console.log('22 extended history assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const r=require('../scripts/build-research-auto-analysis.cjs').generateExtended(Date.parse('2026-12-03T14:20:00Z'));assert.equal(r.rows.length,15);assert.equal(r.rows[0].archiveReadDays,90);assert.equal(r.rows[0].status,'ready');assert.ok(r.rows.every(v=>v.status!=='analysis_error'));assert.ok(Buffer.byteLength(JSON.stringify(r))<450000);
 console.log('Extended archive actual',JSON.stringify(r.rows.map(({sport,days,indexedDays,archiveReadDays,accepted,status,testN})=>({sport,days,indexedDays,archiveReadDays,accepted,status,testN}))));
}