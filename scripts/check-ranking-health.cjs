'use strict';
const fs=require('node:fs'),vm=require('node:vm'),z=require('node:zlib'),assert=require('node:assert/strict');
const env={window:{},Intl,Date};
vm.runInNewContext(fs.readFileSync('dist/rank-history-charts.js','utf8'),env);
const R=env.window.RallybookRankHistory;
const doc={today:'2026-12-14',calendarVerified:true,expected:['2026-12-07'],publications:[['2026-12-07','',true]],players:{}};
const cal={checkedAt:'2026-12-14T10:00:00Z',publications:{'men-singles':['2026-12-07','2026-12-14']}};
const same=R.rankUpdateHealth(doc,'men-singles',cal,'2026-12-14T12:00:00Z','2026-12-14');
assert.equal(same.dueState,'missing');assert(same.flags.includes('publication_pending'));
const late=R.rankUpdateHealth(doc,'men-singles',cal,'2026-12-16T12:00:00Z','2026-12-16');
assert.equal(late.status,'attention');assert(late.flags.includes('publication_gap'));assert(late.flags.includes('archive_stale'));assert(late.flags.includes('calendar_stale'));
assert(R.rankUpdateHealth(doc,'men-singles',null,'2026-12-14T12:00:00Z','2026-12-14').flags.includes('calendar_unverified'));
const calendar=JSON.parse(fs.readFileSync('dist/daily/rankings/index.json','utf8')),now=new Date(),day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(now);
for(const key of ['men-singles','women-singles','men-doubles','women-doubles']){
 const archive=JSON.parse(z.gunzipSync(fs.readFileSync('dist/rank-chart-history/'+key+'.json.gz')));
 const report=R.rankUpdateHealth(archive,key,calendar,now.toISOString(),day);
 console.log('RANK_HEALTH '+JSON.stringify(report));
}
console.log('PASS ranking health checks');
