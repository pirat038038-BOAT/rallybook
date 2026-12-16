/* Read-only league readiness report. Reuse browser league validation; no provider calls. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const ROOT=path.resolve(__dirname,'..'),DIST=path.join(ROOT,'dist');
const A=require('./basketball-center-readiness-core.cjs');
function read(file){const bytes=fs.readFileSync(file);return JSON.parse(file.endsWith('.gz')?zlib.gunzipSync(bytes,{maxOutputLength:64*1024*1024}).toString('utf8'):bytes.toString('utf8'))}
function dates(folder){try{return fs.readdirSync(folder).filter(n=>/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(n)).map(n=>n.slice(0,-8)).filter(A.dateOk).sort()}catch(e){if(e.code==='ENOENT')return [];throw e}}
const {build:buildQueue}=require('./basketball-recovery-queue.cjs');
const {compare}=require('./basketball-recovery-comparison.cjs');

function recoveryInventory(report,prepareDir,compareDir){
 const candidates=buildQueue(report);
 const counts={};
 for(const task of candidates.queue)counts[task.provider]=(counts[task.provider]||0)+1;
 report.recoveryQueue={sourceCheckedAt:candidates.sourceCheckedAt,byProvider:counts,
  taskCount:candidates.taskCount,duplicateIdentitiesExcluded:candidates.duplicateIdentitiesExcluded,
  basis:candidates.basis};
 if(prepareDir){
  // Only pass this run's private snapshots to the selector. Never reuse an old file if generation fails.
  const options={flag:'wx',mode:0o600};
  fs.writeFileSync(path.join(prepareDir,'summary-before.json'),JSON.stringify(report),options);
  fs.writeFileSync(path.join(prepareDir,'summary-hints.json'),JSON.stringify(candidates),options);
 }else if(compareDir){
  const baseline=fs.readFileSync(path.join(compareDir,'summary-before.json'));
  const result=compare(JSON.parse(baseline),report);
  result.before.sha256=require('node:crypto').createHash('sha256').update(baseline).digest('hex');
  report.recoveryComparison={...result,recovered:result.recovered.length,unexpectedLosses:result.unexpectedLosses.length,
   unverifiedPriorEvidence:result.unverifiedPriorEvidence.length,missingPriorFixtures:result.missingPriorFixtures.length};
  console.log('BASKETBALL_SUMMARY_CHANGES',JSON.stringify({shared:result.sharedFixtures,
   recoveredFields:result.recovered.length,unexpectedLosses:result.unexpectedLosses.length,
   unverifiedPriorEvidence:result.unverifiedPriorEvidence.length,missingPriorFixtures:result.missingPriorFixtures.length,
   publicationBlocked:result.publicationBlocked,changes:result.changes}));
  if(result.publicationBlocked){
   console.error('Basketball publication blocked: previously verified detail or in-window fixture identity is no longer verifiable');
   process.exit(3);
  }
 }
 console.log('BASKETBALL_SUMMARY_INVENTORY',JSON.stringify(report.recoveryQueue));
}

function main(){
 const {values}=require('node:util').parseArgs({options:{
  'prepare-summary':{type:'string'},'compare-summary':{type:'string'}
 }});
 const prepareDir=values['prepare-summary'],compareDir=values['compare-summary'];
 if(prepareDir&&compareDir)throw Error('Choose one summary phase');
 const before=read(path.join(DIST,'basketball-api','league-master-priority-a.json'));
 const folders={canonical:path.join(DIST,'sports-daily','basketball'),api:path.join(DIST,'basketball-api'),boxscore:path.join(DIST,'sports-detail','basketball','boxscores')};
 const archiveDates={canonical:dates(folders.canonical),api:dates(folders.api)};
 const report=A.build(before,archiveDates,(kind,date,mid)=>{
  if(kind==='apiPlayer'){
   if(!A.dateOk(date)||typeof mid!=='string'||!/^[1-9][0-9]{0,11}$/.test(mid))throw Error('invalid player scope');
   return read(path.join(DIST,'basketball-api','player-stats',date,mid+'.json.gz'));
  }
  return read(path.join(folders[kind],date+'.json.gz'));
 });
 recoveryInventory(report,prepareDir,compareDir);
 if(prepareDir)return;
 const readOptional=name=>{try{return read(path.join(ROOT,'data',name))}catch{return null}};
 report.fixtureRecovery=A.fixtureRecovery(report,readOptional('api-sports-extra-probe-report.json')?.sports?.basketball,readOptional('api-basketball-reservation-status.json'),readOptional('api-basketball-games-date-cooldown.json'),Date.parse(report.checkedAt));
 const browser=require('../dist/basketball-center.js'),now=Date.parse(report.checkedAt);
 report.standingsInventory=before.leagues.filter(l=>browser.sourceScope(l)?.provider==='API-Basketball').map(l=>{
  const folder=path.join(DIST,'basketball-api','standings',l.binding.leagueId);
  let files=[];try{files=fs.readdirSync(folder).filter(f=>/^20\d\d(?:-20\d\d)?\.json\.gz$/.test(f))}catch(e){if(e.code!=='ENOENT')throw e;}
  const seasons=files.sort().reverse().map(f=>{
   const season=f.slice(0,-8);let doc=null;try{doc=read(path.join(folder,f))}catch{}
   const v=browser.standingsEvidence(doc,l.binding,season,now);
   return {season,status:v.status,checkedAt:v.checkedAt,attemptedAt:v.attemptedAt,stale:v.stale,tables:v.tables.length,rows:v.tables.reduce((n,t)=>n+t.rows.length,0),rejectedTables:v.rejectedTables};
  });
  return {id:l.id,leagueId:l.binding.leagueId,seasons};
 });
 report.teamInventory=before.leagues.filter(l=>browser.sourceScope(l)?.provider==='API-Basketball').map(l=>{
  const folder=path.join(DIST,'basketball-api','teams',l.binding.leagueId);
  let files=[];try{files=fs.readdirSync(folder).filter(f=>/^20\d\d(?:-20\d\d)?\.json\.gz$/.test(f))}catch(e){if(e.code!=='ENOENT')throw e;}
  return {id:l.id,leagueId:l.binding.leagueId,seasons:files.sort().reverse().map(f=>{
   const season=f.slice(0,-8);let doc=null;try{doc=read(path.join(folder,f))}catch{}
   const v=browser.teamEvidence(doc,l.binding,season,now);
   return {season,status:v.status,checkedAt:v.checkedAt,attemptedAt:v.attemptedAt,teams:v.teams.length,rejected:v.rejected};
  })};
 });
 // V19: separate 30-day future inventory; uses existing hourly audit only.
 const U=require('./basketball-upcoming-coverage.cjs');
 const upcoming=U.buildUpcoming(before,archiveDates,(kind,date)=>read(path.join(folders[kind],date+'.json.gz')),now);
 const futureOut=path.join(DIST,'basketball-api','upcoming-coverage.json');
 fs.writeFileSync(futureOut+'.tmp',JSON.stringify(upcoming));fs.renameSync(futureOut+'.tmp',futureOut);
 // V20: independent advisory audit, do not block existing readiness on failure.
 try{
  const P=require('./basketball-priority-column-plan.cjs'),D=require('./basketball-daily-column-audit.cjs');
  const plan=P.buildPlan(before,(kind,date)=>read(path.join(kind==='form'?path.join(DIST,'sports-detail','basketball','form'):folders[kind],date+'.json.gz')),D.audit,now);
  const planOut=path.join(DIST,'basketball-api','priority-column-plan.json');
  fs.writeFileSync(planOut+'.tmp',JSON.stringify(plan));fs.renameSync(planOut+'.tmp',planOut);
 }catch(e){console.error('Priority column plan unavailable:',e.name);}
 // V28: independent read-only integrity audit. Preserve the normal report
 // even if an optional audit cannot be completed.
 try{
  const I=require('./basketball-database-integrity.cjs');
  const integrity=I.audit(before,archiveDates,(kind,date,mid)=>{
   if(kind==='apiPlayer'){
    if(!A.dateOk(date)||typeof mid!=='string'||!/^[1-9][0-9]{0,11}$/.test(mid))throw Error('invalid player scope');
    return read(path.join(DIST,'basketball-api','player-stats',date,mid+'.json.gz'));
   }
   return read(path.join(folders[kind],date+'.json.gz'));
  },now);
  const target=path.join(DIST,'basketball-api','database-integrity.json');
  fs.writeFileSync(target+'.tmp',JSON.stringify(integrity));fs.renameSync(target+'.tmp',target);
 }catch(e){console.error('Basketball integrity audit unavailable:',e.name);}
 // V8.12: independent health monitor, no extra collection or quota use.
 try{
  const H=require('./basketball-hourly-health.cjs');
  let plan=null,integrity=null;
  try{plan=read(path.join(DIST,'basketball-api','priority-column-plan.json'))}catch{}
  try{integrity=read(path.join(DIST,'basketball-api','refresh-integrity.json'))}catch{}
  const health=H.build(read(path.join(DIST,'sports-daily','index.json')),readOptional('github-readback.json'),integrity,now,{master:before,plan,fieldGoals:browser.leagueDailyFieldGoals});
  const outHealth=path.join(DIST,'basketball-api','hourly-health.json');
  fs.writeFileSync(outHealth+'.tmp',JSON.stringify(health));fs.renameSync(outHealth+'.tmp',outHealth);
  if(health.warnings.length)console.warn('BASKETBALL_HOURLY_HEALTH '+JSON.stringify(health.warnings));
 }catch(e){console.error('Basketball hourly health unavailable:',e.name);}
 // V8.14: review alternate source evidence from the same 30-day retained
 // archive, including mapped leagues without observed fixtures. No auto-binding.
 try{
  const M=require('./basketball-multisource-recovery.cjs');
  const dates=archiveDates.canonical.filter(d=>d>=report.from&&d<=report.to);
  const boards=(function*(){for(const d of dates){try{yield read(path.join(folders.canonical,d+'.json.gz'))}catch{}}})();
  const review=M.discover(before,boards,now,report);
  review.archiveScope={from:report.from,to:report.to,listedDates:dates.length};
  const target=path.join(DIST,'basketball-api','multisource-recovery.json');
  fs.writeFileSync(target+'.tmp',JSON.stringify(review));fs.renameSync(target+'.tmp',target);
 }catch(e){console.error('Basketball multi-source review unavailable:',e.name);}
 const out=path.join(DIST,'basketball-api','league-readiness.json');
 fs.writeFileSync(out+'.tmp',JSON.stringify(report));fs.renameSync(out+'.tmp',out);
 console.log('BASKETBALL_LEAGUE_READINESS '+JSON.stringify(report.summary));
}
if(require.main===module){if(process.argv[2]==='--self-test')A.selfTest(assert);else main()}
