const assert=require('node:assert/strict'),R=require('../dist/sports-research-recovery.js'),X=require('../dist/sports-research-extended.js');
const today='2026-12-03',sports=['tennis','football','basketball','volleyball','badminton'],w=X.windows(today)[2];
function input(){return {schema:'rallybook.research.extended.v1',today,rows:sports.flatMap(sport=>X.windows(today).map(v=>({...v,sport,calendar:v.days!==365?undefined:X.calendar(v).map(date=>({date,indexStatus:'indexed',archiveStatus:sport==='tennis'?'read':'consolidated',matches:10,rawCount:sport==='tennis'?10:null,accepted:5}))})))}}
const ext=input(),t=ext.rows[2].calendar,f=ext.rows[5].calendar;
t[364].rawCount=9;t[363].archiveStatus='not_read';t[363].indexStatus='not_indexed';t[363].accepted=null;
f[363].indexStatus=f[364].indexStatus='not_indexed';f[363].accepted=0;f[364].accepted=4;f[0].indexStatus='missing_price_evidence';
const r=R.build(ext),s=r.summary[0];
assert.equal(s.affectedDays,2);assert.equal(s.counts.archive_count_mismatch,1);assert.equal(s.counts.archive_unread,1);assert.equal(s.counts.index_missing_unknown,1);
assert.equal(r.summary[1].affectedDays,3);assert.equal(r.summary[1].counts.index_missing_with_results,1);assert.equal(r.summary[1].counts.index_missing_unknown,1);assert.equal(R.select(r,{sport:'football',phase:'test'}).length,2);
assert.equal(R.select(r,{code:'archive_unread'})[0].accepted,null);assert.equal(r.mode,'read_only_review');
const a=input();a.rows[2].calendar[343].indexStatus=a.rows[2].calendar[344].indexStatus='missing_price_evidence';
assert.equal(R.select(R.build(a),{sport:'tennis',code:'price_evidence_missing'}).length,2);
const b=input();b.rows[2].calendar[363].indexStatus=b.rows[2].calendar[364].indexStatus='missing_price_evidence';
assert.equal(R.select(R.build(b),{sport:'tennis'})[0].days,2);
assert.equal(R.build(input()).rows.length,0);assert.throws(()=>R.build({...ext,rows:[]}));assert.equal(R.classify({archiveStatus:'consolidated',indexStatus:'indexed',accepted:0},'football').length,0);
assert.equal(R.classify({archiveStatus:'read',rawCount:null,matches:10,indexStatus:'indexed'},'tennis').length,0);
console.log('16 historical recovery review assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const e=require('../scripts/build-research-auto-analysis.cjs').generateExtended(Date.parse('2026-12-03T14:20:00Z')),r=R.build(e);assert.equal(r.summary.length,5);assert.ok(r.summary.every(v=>v.affectedDays<=365));assert.ok(r.rows.every(v=>v.days>0&&v.from<=v.to));console.log('Actual historical review queue',JSON.stringify(r.summary));}
