'use strict';
// Production validation is a release gate, not an authorization or deployment.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),zlib=require('node:zlib'),{isDeepStrictEqual:eq}=require('node:util');
const int=v=>Number.isSafeInteger(v)&&v>=0;
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const sorted=x=>[...x].sort();
function safe(r,name){if(!r||r.networkRequests!==0||r.canonicalWrites!==0||r.publicationAuthorized!==false)throw Error('Unsafe report '+name)}
function measure(known,eligible){if(!int(known)||!int(eligible)||known>eligible)throw Error('Invalid counts');return {known,eligible,pct:eligible?100*known/eligible:null,status:!eligible?'unknown':known*100>=eligible*90?'pass':'blocked'}}
function assess({rc,daily,hourly,sourceHistory,sourceRanks,mapping,fixtures,teamPlan},now=Date.now()){
 for(const [k,r] of Object.entries({rc,daily,hourly,sourceHistory,sourceRanks,mapping,fixtures,teamPlan}))safe(r,k);
 for(const [k,r] of Object.entries({rc,daily,hourly,teamPlan})){const t=Date.parse(r.checkedAt);if(!Number.isFinite(t)||t>now||now-t>3600000)throw Error('Invalid report clock '+k)}
 if(rc.mode!=='isolatedReleaseCandidate'||rc.releaseReady!==false||hourly.mode!=='combinedReadOnlyStagingReview'||hourly.releaseReady!==false)throw Error('Wrong release contract');
 if(!int(rc.historyRows)||rc.historyRows<=0||rc.restoredContexts!==hourly.stageResults.restoredContexts||rc.historyAdded!==hourly.stageResults.historyAdded||!eq(rc.coverageGaps,hourly.gaps))throw Error('Candidate report mismatch');
 const dates=sorted(rc.days.map(d=>d.date)),missing=sorted(daily.missingDates);
 if(dates.length!==new Set(dates).size||dates.length+missing.length!==14||missing.some(d=>dates.includes(d))||!eq(missing,sorted(hourly.missingDates))||!eq(dates,sorted(daily.days.map(d=>d.date))))throw Error('Daily scope mismatch');
 const checks=[],add=(id,status,detail)=>checks.push({id,status,detail});
 add('candidateAssembly','pass',{historyRows:rc.historyRows,dailyDays:dates.length});
 add('dailyBoards',dates.length===14?'pass':'blocked',{loaded:dates.length,expected:14,missing});
 if(!daily.totals||!Object.keys(daily.totals).length)throw Error('Missing Daily metrics');
 const columns=Object.entries(daily.totals).map(([id,v])=>{const m=measure(v.after,v.eligible);if(!int(v.before)||v.before>v.after||v.filled!==v.after-v.before)throw Error('Daily count mismatch '+id);return {id,...m}});
 const gaps=columns.filter(c=>c.status!=='pass');
 if(!eq(sorted(gaps.filter(c=>c.status==='blocked').map(c=>c.id)),sorted(daily.belowTarget))||!eq(sorted(gaps.filter(c=>c.status==='unknown').map(c=>c.id)),sorted(daily.unknown)))throw Error('Daily gate mismatch');
 add('dailyColumns',gaps.length?'blocked':'pass',{total:columns.length,passed:columns.length-gaps.length,blocked:daily.belowTarget.length,unknown:daily.unknown.length});
 for(const id of ['priorityAHistory','startingXI','playerHistory','teamFullStats','fixtureFreshness','odds.freshComplete']){
  const ms=hourly.metrics.filter(m=>m.id===id);if(ms.length!==1)throw Error('Missing or repeated metric '+id);
  const m=measure(ms[0].known,ms[0].eligible);add(id,m.status,m);
 }
 if(sourceHistory.cutoffExclusive!==sourceRanks.cutoffExclusive||!int(sourceHistory.totalRows)||!int(sourceRanks.completed)||sourceRanks.completed>sourceHistory.totalRows||!int(sourceRanks.rankSnapshots)||sourceRanks.rankSnapshots>sourceRanks.completed)throw Error('Inconsistent source history or standings');
 const rank=measure(sourceRanks.knownRankPairs,sourceHistory.totalRows);
 add('calculatedSourceRankPairs',rank.status,{...rank,scope:'isolated OpenFootball; not official rankings'});
 if(!int(mapping.sourceRows)||!mapping.states||Object.values(mapping.states).some(v=>!int(v))||Object.values(mapping.states).reduce((a,b)=>a+b,0)!==mapping.sourceRows)throw Error('Mapping report mismatch');
 add('sourceIdentityMapping','blocked',{sourceRows:mapping.sourceRows,states:mapping.states,reason:'No canonical binding authorization; candidates remain separate'});
 if(!int(fixtures.totalRows)||fixtures.confirmedBangkokFixtures!==0)throw Error('Unexpected source fixture confirmation');
 add('sourceFixtureConfirmation',fixtures.totalRows?'blocked':'unknown',{sourceRows:fixtures.totalRows,confirmedBangkokFixtures:0});
 if(!Array.isArray(teamPlan.jobs)||teamPlan.jobs.length>8||teamPlan.jobs.some(j=>j.providerRequestAuthorized!==false||j.canonicalWriteAllowed!==false))throw Error('Unsafe summary plan');
 add('teamSummaryPlan','pass',{ready:teamPlan.totals.ready,planned:teamPlan.jobs.length,executed:0});
 for(const id of ['upstreamFixtureCoverage','officialHistoricalRanks','globalRegression','browserSmoke','publicReadback','deploymentApproval'])add(id,'unknown',null);
 return {schema:1,checkedAt:new Date(now).toISOString(),mode:'productionReadOnlyValidation',checks,columns,blocked:checks.filter(c=>c.status==='blocked').map(c=>c.id),unknown:checks.filter(c=>c.status==='unknown').map(c=>c.id),releaseReady:false,publicationAuthorized:false,networkRequests:0,canonicalWrites:0,note:'Source and canonical candidate remain separate. Successful validation is not permission to publish.'};
}
function verifyCandidate(rc){
 const dir=rc.candidateDirectory;
 if(typeof dir!=='string'||!path.basename(dir).startsWith('rallybook-football-rc-')||!Array.isArray(rc.manifest))throw Error('Invalid candidate directory');
 const expected=['history.json.gz',...rc.days.map(d=>{if(!/^\d{4}-\d{2}-\d{2}$/.test(d.date))throw Error('Invalid date');return 'daily/'+d.date+'.json.gz'})];
 if(!eq(sorted(rc.manifest.map(f=>f.path)),sorted(expected)))throw Error('Candidate manifest mismatch');
 let rows=0;
 for(const f of rc.manifest){
  const b=fs.readFileSync(path.join(dir,f.path));
  if(b.length!==f.bytes||sha(b)!==f.sha256)throw Error('Candidate hash mismatch '+f.path);
  const doc=JSON.parse(zlib.gunzipSync(b));
  if(doc.sport!=='football'||!Array.isArray(doc.matches))throw Error('Candidate document mismatch');
  if(f.path==='history.json.gz'){if(doc.matches.length!==rc.historyRows)throw Error('History row mismatch')}
  else {const d=rc.days.find(v=>f.path==='daily/'+v.date+'.json.gz');if(doc.date!==d.date||doc.matches.length!==d.rows)throw Error('Daily row mismatch');rows+=d.rows}
 }
 return {filesVerified:rc.manifest.length,dailyRows:rows,historyRows:rc.historyRows};
}
function verifySources(history,ranks,hDoc,rDoc){
 if(hDoc.mode!=='dateOnlyHistoricalSource'||rDoc.mode!=='calculatedSourceStandings'||hDoc.provider!=='OpenFootball'||rDoc.provider!=='OpenFootball'||hDoc.publicationAuthorized!==false||rDoc.publicationAuthorized!==false||hDoc.cutoffExclusive!==history.cutoffExclusive||rDoc.cutoffExclusive!==ranks.cutoffExclusive)throw Error('Invalid isolated source archives');
 if(hDoc.matches.length!==history.totalRows||rDoc.rankSnapshots.length!==ranks.rankSnapshots||rDoc.tables.length!==ranks.leagueSeasons)throw Error('Source row count mismatch');
 const ids=new Map();
 for(const r of hDoc.matches){if(ids.has(r.id)||r.start!==null||r.canonicalBinding!==null||r.status!=='completed'||r.sourceDate>=history.cutoffExclusive)throw Error('Invalid historical source row');ids.set(r.id,r)}
 const seen=new Set();let known=0;
 for(const r of rDoc.rankSnapshots){const h=ids.get(r.sourceMatchId);if(!h||seen.has(r.sourceMatchId)||r.officialRank!==false||r.sourceDate!==h.sourceDate||r.leagueId!==h.leagueId||r.season!==h.season||r.teamA!==h.a||r.teamB!==h.b)throw Error('Rank snapshot identity mismatch');seen.add(r.sourceMatchId);
  if(r.rankA===null&&r.rankB===null){if(r.rankDifference!==null)throw Error('Invalid missing rank difference');continue}
  if(!int(r.rankA)||!int(r.rankB)||r.rankA<1||r.rankB<1||r.rankDifference!==r.rankB-r.rankA)throw Error('Invalid rank pair');known++;
 }
 if(known!==ranks.knownRankPairs||rDoc.tables.some(t=>t.official!==false))throw Error('Rank report mismatch');
 return {historyRows:ids.size,rankRows:seen.size,knownRankPairs:known,leagueSeasons:rDoc.tables.length};
}
module.exports={assess,verifyCandidate,verifySources};
if(require.main===module){
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-v111-production-validation.cjs REPORT_DIR');
 const dir=process.argv[2],hashes={},names={rc:'football-release-candidate-stage',daily:'football-daily-all-column-review',hourly:'football-hourly-stage-validation',sourceHistory:'football-openfootball-history',sourceRanks:'football-openfootball-standings',mapping:'football-openfootball-mapping',fixtures:'football-openfootball-fixtures',teamPlan:'football-team-summary-plan'};
 const inputs={};for(const [k,n] of Object.entries(names)){const b=fs.readFileSync(path.join(dir,n+'.json'));hashes[k]=sha(b);inputs[k]=JSON.parse(b)}
 const r=assess(inputs),candidate=verifyCandidate(inputs.rc);
 function source(report,prefix,file){const p=report.stagedFile;if(typeof p!=='string'||path.basename(p)!==file||!path.basename(path.dirname(p)).startsWith(prefix))throw Error('Invalid source stage path');const b=fs.readFileSync(p);if(sha(b)!==report.sha256)throw Error('Source hash mismatch');return JSON.parse(zlib.gunzipSync(b))}
 const isolatedSources=verifySources(inputs.sourceHistory,inputs.sourceRanks,source(inputs.sourceHistory,'rallybook-openfootball-history-','matches.json.gz'),source(inputs.sourceRanks,'rallybook-openfootball-standings-','standings.json.gz'));
 for(const [k,n] of Object.entries(names))if(sha(fs.readFileSync(path.join(dir,n+'.json')))!==hashes[k])throw Error('Report changed '+k);
 console.log(JSON.stringify({...r,candidate,isolatedSources,reportHashes:hashes},null,2));
}
