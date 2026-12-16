'use strict';
// Offline candidate inventory; collector must revalidate identity, quota and cooldown.
function build(report){
 if(report?.basis!=='retained_native_fixture_observations_not_worldwide_coverage'||!Number.isFinite(Date.parse(report.checkedAt))||!Array.isArray(report.leagues))throw Error('invalid readiness');
 const tasks=[],seen=new Set(),duplicates=new Set(),unmeasured=[];
 for(const l of report.leagues){
  const inv=l.detailCoverage?.matchStatisticsInventory;
  if(!inv||inv.basis!=='observed_final_match_statistics_and_explicit_source_scope'||!Array.isArray(inv.rows)||inv.rows.length!==l.completed){unmeasured.push(l.id);continue;}
  for(const r of inv.rows){
   if(typeof r.id!=='string'||!r.id||!/^\d{4}-\d{2}-\d{2}$/.test(r.date))continue;
   const key=JSON.stringify([l.provider,r.id]);
   if(seen.has(key)){duplicates.add(key);continue;}seen.add(key);
   const fields=(l.provider==='ESPN'?['teamBox','playerBox','shooting','playerShooting','ratings','events']:l.provider==='API-Basketball'?['playerBox']:[]).filter(k=>r[k]===false);
   if(!fields.length)continue;
   tasks.push({key,leagueId:l.id,provider:l.provider,matchId:r.id,date:r.date,season:r.season,missingFields:fields,priority:fields.length,status:'manual_review',route:l.detailCoverage.detailRoute});
  }
 }
 const queue=tasks.filter(t=>!duplicates.has(t.key)).sort((a,b)=>b.priority-a.priority||b.date.localeCompare(a.date)||a.key.localeCompare(b.key));
 return {schema:1,basis:'offline_recovery_candidates_not_request_authorization',sourceCheckedAt:report.checkedAt,requestsAttempted:0,duplicateIdentitiesExcluded:duplicates.size,unmeasuredLeagues:unmeasured,taskCount:queue.length,queue};
}
function main(){
 const fs=require('node:fs'),path=require('node:path'),folder=path.resolve(__dirname,'../dist/basketball-api');
 const report=build(JSON.parse(fs.readFileSync(path.join(folder,'league-readiness.json'),'utf8')));
 const out=path.join(folder,'recovery-queue.json');fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);
 console.log('BASKETBALL_RECOVERY_QUEUE '+report.taskCount);
}
if(require.main===module)main();
module.exports={build};
