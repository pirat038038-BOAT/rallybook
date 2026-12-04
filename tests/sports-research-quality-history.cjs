const assert=require('node:assert/strict'),H=require('../dist/sports-research-quality-history.js');
const sports=['tennis','football','basketball','volleyball','badminton'];
function report(at){return {generatedAt:at,window:{today:new Date(Date.parse(at)+7*3600000).toISOString().slice(0,10)},sports:sports.map((sport,i)=>({sport,archiveQuality:i?[{raw:100,accepted:20,excluded:80,duplicates:0,reasons:{scope:70}}]:null,breakdown:{scopes:[{status:'ready',testCandidates:40,testN:20}]}}))}}
const r=report('2026-12-03T12:00:00Z'),h=H.append(null,r);
assert.equal(h.daily.length,1);assert.equal(H.rows(h,'football')[0].acceptancePct,20);assert.equal(H.rows(h,'football')[0].scopeRejectedPct,70);assert.equal(H.rows(h,'tennis')[0].acceptancePct,null);assert.equal(H.rows(h,'tennis')[0].eligibilityPct,50);
const r2=report('2026-12-03T14:00:00Z');r2.sports[1].breakdown.scopes[0].testN=30;const h2=H.append(h,r2);assert.equal(h2.daily.length,1);assert.equal(H.rows(h2,'football')[0].eligibilityPct,75);
const h3=H.append(h2,report('2026-12-03T17:00:00Z'));assert.equal(h3.daily.length,2);assert.equal(h3.daily[1].day,'2026-12-04');
assert.throws(()=>H.append(h3,r));assert.throws(()=>H.rows(h,'unknown'));
const bad=report('2026-12-03T14:00:00Z');bad.sports[1].archiveQuality[0].raw=99;bad.sports[1].breakdown.scopes[0].status='analysis_error';
const b=H.rows(H.append(null,bad),'football')[0];assert.equal(b.raw,null);assert.equal(b.eligibilityPct,null);
assert.throws(()=>H.validate({...h,daily:[h.daily[0],h.daily[0]]}));
let long=null;for(let i=0;i<100;i++)long=H.append(long,report(new Date(Date.UTC(2026,0,i+1,12)).toISOString()));assert.equal(long.daily.length,90);assert.equal(long.daily[0].day,'2026-01-11');
assert.equal(H.append(h,report('2027-03-10T12:00:00Z')).daily.length,1);
console.log('17 quality history assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const B=require('../scripts/build-research-auto-analysis.cjs'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),A=require('../dist/sports-research-auto.js');
 const now=Date.parse('2026-12-03T14:20:00Z'),r=B.assemble(now);assert.ok(r.qualityHistory);assert.ok(r.extended);assert.ok(r.recovery);assert.ok(r.metadata);assert.ok(r.route);
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-report-'));try{const target=path.join(temp,'auto-analysis.json');B.writeReport(target,r);const read=A.validate(JSON.parse(fs.readFileSync(target,'utf8')));assert.equal(read.generatedAt,r.generatedAt);assert.equal(fs.existsSync(target+'.tmp'),false);
 const r2=B.assemble(now+60000,read);assert.equal(r2.qualityHistory.daily.length,1);B.writeReport(target,r2);assert.ok(fs.statSync(target).size<=900001);assert.equal(JSON.parse(fs.readFileSync(target,'utf8')).generatedAt,r2.generatedAt);
 console.log('Actual assembled report readback',JSON.stringify({bytes:fs.statSync(target).size,sections:Object.keys(r2),errors:r2.errors,qualityDays:r2.qualityHistory.daily.length}));
 }finally{fs.rmSync(temp,{recursive:true,force:true})}
}
