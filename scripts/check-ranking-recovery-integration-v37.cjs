/* V37: downstream verification for historical recovery previews.
 * No live writes or provider requests. CLI without --preview uses synthetic fixtures.
 */
'use strict';
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..'),keys=['men-singles','women-singles','men-doubles','women-doubles'];
const read=p=>JSON.parse(z.gunzipSync(fs.readFileSync(p))),sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const env={window:{addEventListener(){}},Intl,Date,URLSearchParams,Response,Blob,TextDecoder,Uint8Array,DecompressionStream,setInterval(){},location:{search:''},fetch:async()=>{throw Error('Offline')}};
vm.createContext(env);
for(const file of ['rank-history-charts.js','career-high-resolver.js','ranking-history-master.js'])vm.runInContext(fs.readFileSync(path.join(root,'dist',file),'utf8'),env);
env.document={hidden:false,getElementById:()=>null};
const daily=fs.readFileSync(path.join(root,'dist/daily.js'),'utf8'),marker="window.addEventListener('rallybook:view'";
assert(daily.includes(marker),'Daily integration hook missing');
vm.runInContext(daily.replace(marker,"window.recoveryDailyTest={rank,dailyCareerHigh,dailyCareerHighCoverage};"+marker),env);
const R=env.window.RallybookRankHistory,H=env.window.RallybookCareerHigh,D=env.window.recoveryDailyTest,M=env.window.RallybookHistoricalMaster;
// Normalize VM arrays/objects for cross-realm assertions.
const plain=o=>JSON.parse(JSON.stringify(o));
function publication(doc,date){
 const items=R.rankArchiveIndex(doc).publications.byDate.get(date)||[];
 assert.equal(items.length,1,'Expected one publication '+date);
 const result={meta:items[0].p,ranks:{}};
 for(const u of Object.keys(doc.players)){
  const ob=R.rankPublicationObservation(items,R.rankPlayerIndex(doc,u));
  assert.notEqual(ob.state,'invalid','Invalid rank '+u);
  if(ob.state==='ranked')result.ranks[u]=ob.rank;
 }
 return plain(result);
}
function compare(before,after,key,approved){
 assert.equal(before.calendarVerified,true);assert.equal(after.calendarVerified,true);
 assert.deepEqual(after.expected,before.expected);
 // Archive timestamp may advance during rebuild; compare same calendar cutoff.
 const fixed={...after,today:before.today};
 const dates=before.publications.map(p=>p[0]);
 const nextDates=after.publications.map(p=>p[0]);
 assert.equal(new Set(nextDates).size,nextDates.length);
 assert.deepEqual(nextDates.filter(d=>!dates.includes(d)).sort(),[...approved].sort());
 assert(dates.every(d=>nextDates.includes(d)));
 const cb=R.rankArchiveCoverage(before,key),ca=R.rankArchiveCoverage(fixed,key);
 assert.equal(ca.expected,cb.expected);
 assert.equal(ca.complete-cb.complete,approved.length);
 const last=R.rankLatestMovers(before,key),next=R.rankLatestMovers(fixed,key);
 // If an approved date belongs to the last two due publications, changed
 // movement is expected; do not report an invariant for that case.
 const latestAffected=approved.some(d=>[last.previousDate,last.date].includes(d));
 if(!latestAffected)assert.deepEqual(plain(next),plain(last),'Latest movement unexpectedly changed');
 const recent=dates.slice().sort().slice(-2);
 for(const d of recent)assert.deepEqual(publication(fixed,d),publication(before,d),'Latest existing ranks changed');
 // Inspect every restored positive rank through the same observation
 // logic used by the chart and exact publication audit.
 let restoredRanks=0;
 for(const d of approved){
  const p=publication(fixed,d);assert.equal(p.meta[2],true);
  for(const [u,v] of Object.entries(p.ranks)){
   const audit=R.rankCoverageAudit(fixed,u,d,d);
   assert.equal(audit.rows.find(x=>x.date===d)?.rank,v);
   restoredRanks++;
  }
 }
 return {key,before:cb.coverage,preview:ca.coverage,restoredDates:approved.length,restoredRanks,latestMovementUnchanged:!latestAffected,existingLatestPublicationsChecked:recent.length};
}
function fixture(){
 const u='https://www.tennisexplorer.com/player/v37-fixture/',p={url:u,name:'Fixture Player',gender:'women'};
 const d=['2024-01-01','2024-01-08','2026-12-07','2026-12-14'];
 const before={today:'2026-12-14',calendarVerified:true,expected:d,publications:d.slice(1).map(x=>[x,'https://example.test/'+x,true]),players:{[u]:[[0,30],[1,20],[2,18]]}};
 const after={...before,publications:[ [d[0],'https://example.test/old',true],...before.publications],players:{[u]:[[0,5],[1,30],[2,20],[3,18]]}};
 const result=compare(before,after,'women-singles',[d[0]]);
 assert.equal(result.before,75);assert.equal(result.preview,100);assert.equal(result.restoredRanks,1);
 const series=R.series(after,u,'2024','week');
 assert.equal(series.find(x=>x.publication===d[0]).value,5);
 assert(R.combinedChart(p,series).includes('<svg'));
 const sheets=R.rankExportSheets([p],[series],{kind:'singles',period:'week',year:'2024',nativeCharts:true});
 assert(sheets[0].rows.some(row=>row[8]===5&&row[13]===d[0]));
 assert.equal(R.annualBestEvidence(after,u,d[0],d[1])[0].best,5);
 assert.equal(R.rankMovementAlerts(after,u,d[0],d[1]).rows[0].rank,5);
 const saved={players:{'women:123':{provider:'WTA',source:'https://www.wtatennis.com/players/123/fixture/stats',explorerUrl:u,name:p.name,records:{singles:{rank:12,date:'2025-01-06'}}}}};
 const original=H.resolve(p,'singles',saved);
 const review=R.rankCareerArchiveCheck(p,after,'singles',saved,H);
 assert.equal(original.rank,12);assert.equal(review.profileRank,12);assert.equal(review.historyRank,5);assert.equal(review.needsReview,true);
 const enriched={...saved,archiveBestPlayers:{[u]:{source:u,tour:'women',name:p.name,records:{singles:{rank:5,date:d[0]}}}}};
 const resolved=D.dailyCareerHigh(p,'singles',enriched,H.buildCareerHighWtaIndex(enriched));
 assert.equal(resolved.rank,12);assert.equal(resolved.needsReview,true);
 const oldCurrent=publication(before,d[3]).ranks[u],newCurrent=publication(after,d[3]).ranks[u];
 const dailyBefore=D.rank({...p,rank:oldCurrent,rankDate:d[3]},d[3],oldCurrent);
 assert.equal(D.rank({...p,rank:newCurrent,rankDate:d[3]},d[3],newCurrent),dailyBefore);
 assert(dailyBefore.includes('#18'));assert(D.rank(p,d[0],null).includes('ไม่ระบุ'));
 const profile=rank=>H.buildProfileRanks(null,{tour:'women',rankDate:d[3],players:[{...p,rank}]},null);
 assert.equal(H.profileRank(p,'singles',profile(oldCurrent)).rank,18);
 assert.deepEqual(plain(H.profileRank(p,'singles',profile(newCurrent))),plain(H.profileRank(p,'singles',profile(oldCurrent))));
 const master=M.analyze(after,'women-singles',null,'2026-12-15T00:00:00Z','2026-12-15',R);
 assert.equal(master.coverage.complete,4);
 assert.equal(master.years.reduce((n,x)=>n+x.complete,0),4);
 assert(M.render([master],R).includes('100.00%'));
 const broken={...after,players:{[u]:[[0,5],[1,30],[2,20],[3,99]]}};
 assert.throws(()=>compare(before,broken,'women-singles',[d[0]]));
 console.log('PASS V37 historical chart and export, exact-date rank, official career-high conflict review, daily/current rank fixture and master coverage');
}
function verifyPreview(dir){
 const report=JSON.parse(fs.readFileSync(path.join(dir,'report.json'),'utf8'));
 assert.equal(report.published,false);
 const results=[];
 for(const k of keys){
  const name=k+'.json.gz',bp=path.join(dir,'backup',name),ap=path.join(dir,'preview',name);
  assert.equal(sha(bp),report.backupSha256[name]);assert.equal(sha(ap),report.previewSha256[name]);
  const live=path.join(root,'dist/rank-chart-history',name);
  assert.equal(sha(live),sha(bp),'Live archive changed since preview: '+k);
  results.push(compare(read(bp),read(ap),k,report.categories[k].approvedDates));
 }
 const cal=path.join(dir,'backup/calendar.json');
 assert.equal(sha(cal),report.backupSha256['calendar.json']);
 assert.equal(sha(cal),sha(path.join(root,'dist/daily/rankings/index.json')),'Live calendar changed');
 console.log('V37_PREVIEW '+JSON.stringify(results));
}
fixture();
if(process.argv.length>2){assert.equal(process.argv[2],'--preview');assert.equal(process.argv.length,4);verifyPreview(path.resolve(process.argv[3]));}
