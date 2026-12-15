// Read-only verification of the actual published tennis Daily index.
// No collection providers, secrets, deployment, or mutation.
'use strict';
const fs=require('node:fs');
const zlib=require('node:zlib');
const assert=require('node:assert/strict');
const LIMIT=60;
const ORIGIN='https://rallybook-wta-th.primebead25.chatgpt.site';
const bangkokDay=now=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
function stamp(value){
  return typeof value==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(value)&&Number.isFinite(Date.parse(value))?Date.parse(value):null;
}
function audit(index,local,receipt,now){
  const day=bangkokDay(now),problems=[];
  const publicTime=stamp(index?.lastSuccessAt),localTime=stamp(local?.lastSuccessAt);
  const age=publicTime===null?null:Math.round((now-publicTime)/600)/100;
  const today=index?.dates?.[day],matches=today?.matches,priced=today?.priced;
  if(publicTime===null||publicTime>now)problems.push('invalid_public_source_timestamp');
  else{
    if(bangkokDay(publicTime)!==day||index?.verifiedThrough!==day)problems.push('public_source_not_today');
    if(now-publicTime>LIMIT*60000)problems.push('public_source_older_than_60_minutes');
  }
  if(!Number.isSafeInteger(matches)||matches<=0)problems.push('no_verified_today_fixtures');
  if(localTime!==null&&localTime<=now&&publicTime!==null&&localTime>publicTime){
    // A newer saved snapshot may be in flight. Flag it separately from the public SLA.
    problems.push('newer_saved_source_not_public');
  }
  const verified=receipt?.site===ORIGIN&&receipt?.currentDayPublicationVerified===true&&
    receipt?.verifiedThrough===day&&stamp(receipt?.sourceUpdatedAt)===publicTime&&publicTime!==null;
  const critical=problems.filter(x=>x!=='newer_saved_source_not_public');
  return {checkedAt:new Date(now).toISOString(),site:ORIGIN,date:day,status:critical.length?'attention':'fresh',
    sourceUpdatedAt:index?.lastSuccessAt??null,ageMinutes:age,limitMinutes:LIMIT,
    fixtureCount:Number.isSafeInteger(matches)&&matches>0?matches:null,
    pricedCount:Number.isSafeInteger(priced)&&priced>=0&&priced<=matches?priced:null,
    coveragePct:Number.isSafeInteger(priced)&&priced>=0&&Number.isSafeInteger(matches)&&matches>0&&priced<=matches?Math.round(10000*priced/matches)/100:null,
    localSourceUpdatedAt:local?.lastSuccessAt??null,matchingPublicationReceipt:verified,problems};
}
function snapshotIssues(index,snapshot,day){
 if(!snapshot||snapshot.date!==day)return ['snapshot_date_mismatch'];
 const {matches,events,players}=snapshot,expected=index?.dates?.[day];
 if(!Array.isArray(matches)||!events||typeof events!=='object'||Array.isArray(events)||!players||typeof players!=='object'||Array.isArray(players))return ['snapshot_schema_invalid'];
 const issues=[];
 if(matches.length!==expected?.matches)issues.push('snapshot_match_count_mismatch');
 const valid=matches.every(r=>Array.isArray(r)&&r.length>=9&&typeof r[0]==='string'&&r[0]&&typeof r[2]==='string'&&Object.hasOwn(events,r[2])&&typeof r[3]==='string'&&Object.hasOwn(players,r[3])&&typeof r[4]==='string'&&Object.hasOwn(players,r[4]));
 if(!valid)issues.push('snapshot_row_reference_invalid');
 else{
  if(new Set(matches.map(r=>r[0])).size!==matches.length)issues.push('snapshot_duplicate_match_id');
  if(new Set(matches.map(r=>r[2])).size!==expected?.tournaments)issues.push('snapshot_tournament_count_mismatch');
 }
 return issues;
}
const MAX_BYTES=32*1024*1024;
function decodeSnapshot(bytes){
 // Fetch can transparently decode Content-Encoding. Accept JSON or actual gzip.
 const raw=bytes[0]===31&&bytes[1]===139?zlib.gunzipSync(bytes,{maxOutputLength:MAX_BYTES}):bytes;
 if(raw.length>MAX_BYTES)throw Error('snapshot_size_limit');
 return JSON.parse(raw.toString('utf8'));
}
async function fetchAsset(path){
 const response=await fetch(ORIGIN+'/api/data/'+path+'?hourly_verify='+Date.now(),{headers:{'Cache-Control':'no-cache','Accept':'*/*'},redirect:'error',signal:AbortSignal.timeout(25000)});
 if(!response.ok)throw Error('HTTP '+response.status+' '+path);
 const reader=response.body.getReader(),chunks=[];let size=0;
 try{
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>MAX_BYTES){await reader.cancel();throw Error('asset_size_limit')}chunks.push(Buffer.from(value))}
 }finally{reader.releaseLock()}
 return Buffer.concat(chunks,size);
}
async function checkSnapshot(){
 const index=JSON.parse((await fetchAsset('daily/index.json')).toString('utf8'));
 const day=bangkokDay(Date.now());
 const base=audit(index,null,null,Date.now());
 if(base.status!=='fresh')throw Error('public_index_not_fresh');
 const snapshot=decodeSnapshot(await fetchAsset('daily/dates/'+day+'.json.gz'));
 const latest=JSON.parse((await fetchAsset('daily/index.json')).toString('utf8'));
 const issues=snapshotIssues(index,snapshot,day);
 if(JSON.stringify([index.lastSuccessAt,index.updatedAt,index.dates[day]])!==JSON.stringify([latest.lastSuccessAt,latest.updatedAt,latest.dates?.[day]])||day!==bangkokDay(Date.now()))issues.push('publication_changed_during_snapshot_check');
 const report={snapshotStatus:issues.length?'attention':'verified',date:day,sourceUpdatedAt:index.lastSuccessAt,snapshotMatches:Array.isArray(snapshot?.matches)?snapshot.matches.length:null,issues};
 console.log(JSON.stringify(report));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'\n## Published match snapshot: '+report.snapshotStatus+'\n\nMatches: '+report.snapshotMatches+'; issues: '+(issues.join(', ')||'none')+'\n');
 if(issues.length)process.exitCode=1;
}
function auditOdds(index,odds,receipt,now){
 const day=bangkokDay(now),issues=[],warnings=[];
 const generated=stamp(odds?.generatedAt),row=odds?.sports?.tennis,m=row?.markets?.moneyline;
 const observed=stamp(m?.latestObservedAt),count=row?.matches,complete=m?.matchesWithCompleteFreshPrices;
 const valid=Number.isSafeInteger(count)&&count>0&&Number.isSafeInteger(complete)&&complete>=0&&complete<=count;
 if(odds?.date!==day)issues.push('odds_report_not_today');
 if(generated===null||generated>now)issues.push('odds_report_time_invalid');
 else if(now-generated>LIMIT*60000)issues.push('odds_report_stale');
 if(!valid)issues.push('odds_counts_invalid');
 if(count!==index?.dates?.[day]?.matches)issues.push('odds_fixture_count_mismatch');
 if(valid&&complete>0){
  if(observed===null||generated===null||observed>generated||generated-observed>LIMIT*60000)issues.push('odds_observation_evidence_invalid');
  else if(now-observed>LIMIT*60000)issues.push('latest_odds_observation_stale');
 }
 const published=receipt?.oddsFreshness,pm=published?.sports?.tennis?.markets?.moneyline;
 const matchingReceipt=receipt?.site===ORIGIN&&receipt?.currentDayOddsReadbackVerified===true&&published?.date===day&&generated!==null&&stamp(published?.generatedAt)===generated&&published?.sports?.tennis?.matches===count&&pm?.matchesWithCompleteFreshPrices===complete&&pm?.latestObservedAt===m?.latestObservedAt;
 if(!matchingReceipt)warnings.push('matching_odds_receipt_not_available');
 const pct=valid?Math.round(10000*complete/count)/100:null;
 if(valid&&complete<Math.ceil(count*.9))warnings.push('coverage_below_90_percent');
 return {status:issues.length?'attention':'recent_report',date:day,generatedAt:odds?.generatedAt??null,reportAgeMinutes:generated!==null&&generated<=now?Math.round((now-generated)/600)/100:null,latestObservedAt:m?.latestObservedAt??null,latestObservationAgeMinutes:observed!==null&&observed<=now?Math.round((now-observed)/600)/100:null,fixtureCount:valid?count:null,completeAtReport:valid?complete:null,coverageAtReportPct:pct,targetPct:90,shortfallAtReport:valid?Math.max(0,Math.ceil(count*.9)-complete):null,matchingReceipt,issues,warnings,coverageBasis:'Counts as of report generation, not recalculated at check time'};
}
async function checkOdds(){
 const index=JSON.parse((await fetchAsset('daily/index.json')).toString('utf8'));
 const odds=JSON.parse((await fetchAsset('odds-history/update-health.json')).toString('utf8'));
 const report=auditOdds(index,odds,read('data/github-readback.json'),Date.now());
 console.log(JSON.stringify(report,null,2));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'\n## Tennis odds freshness (separate from fixtures)\n\n| Metric | Value |\n|---|---|\n'+Object.entries(report).filter(([k])=>!['issues','warnings'].includes(k)).map(([k,v])=>'| '+k+' | '+(v??'unknown')+' |').join('\n')+'\n\nIssues: '+(report.issues.join(', ')||'none')+'; warnings: '+(report.warnings.join(', ')||'none')+'\n');
 if(report.issues.length){console.error('::error::'+report.issues.join(', '));process.exitCode=1}
 else if(report.warnings.length)console.warn('::warning::'+report.warnings.join(', '));
}
function selfTest(){
  const now=Date.parse('2026-12-15T08:45:00+07:00');
  const idx={verifiedThrough:'2026-12-15',lastSuccessAt:'2026-12-15T07:45:00+07:00',dates:{'2026-12-15':{matches:10,priced:9}}};
  const receipt={site:ORIGIN,verifiedThrough:idx.verifiedThrough,sourceUpdatedAt:idx.lastSuccessAt,currentDayPublicationVerified:true};
  assert.equal(audit(idx,idx,receipt,now).status,'fresh');
  assert.equal(audit(idx,idx,receipt,now).coveragePct,90);
  assert.equal(audit(idx,idx,receipt,now).matchingPublicationReceipt,true);
  assert.equal(audit(idx,idx,receipt,now+1).status,'attention');
  assert.equal(audit({...idx,lastSuccessAt:'2026-12-15T09:00:00+07:00'},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,lastSuccessAt:undefined,updatedAt:idx.lastSuccessAt},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,verifiedThrough:'2026-12-14'},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,dates:{}},idx,receipt,now).status,'attention');
  assert.equal(audit(idx,{...idx,lastSuccessAt:'2026-12-15T08:30:00+07:00'},receipt,now).status,'fresh');
  assert(audit(idx,{...idx,lastSuccessAt:'2026-12-15T08:30:00+07:00'},receipt,now).problems.includes('newer_saved_source_not_public'));
  assert.equal(audit(idx,idx,{...receipt,currentDayPublicationVerified:false},now).matchingPublicationReceipt,false);
  const sampleIndex={dates:{'2026-12-15':{matches:1,tournaments:1}}};
  const sample={date:'2026-12-15',matches:[['id','12:00','e','a','b',null,null,null,[2,2]]],events:{e:{}},players:{a:{},b:{}}};
  assert.deepEqual(snapshotIssues(sampleIndex,sample,'2026-12-15'),[]);
  assert.deepEqual(decodeSnapshot(zlib.gzipSync(JSON.stringify(sample))),sample);
  assert.deepEqual(decodeSnapshot(Buffer.from(JSON.stringify(sample))),sample);
  assert.throws(()=>decodeSnapshot(Buffer.from([31,139,0])));
  assert(snapshotIssues(sampleIndex,{...sample,players:{}},'2026-12-15').includes('snapshot_row_reference_invalid'));
  assert(snapshotIssues(sampleIndex,{...sample,matches:[sample.matches[0],sample.matches[0]]},'2026-12-15').includes('snapshot_duplicate_match_id'));
  assert(snapshotIssues(sampleIndex,{...sample,date:'2026-12-14'},'2026-12-15').includes('snapshot_date_mismatch'));
  const market={matchesWithCompleteFreshPrices:8,latestObservedAt:'2026-12-15T08:00:00+07:00'};
  const odds={date:'2026-12-15',generatedAt:'2026-12-15T08:10:00+07:00',sports:{tennis:{matches:10,markets:{moneyline:market}}}};
  const oddsReceipt={site:ORIGIN,currentDayOddsReadbackVerified:true,oddsFreshness:odds};
  const a=auditOdds(idx,odds,oddsReceipt,now);
  assert.equal(a.status,'recent_report');assert.equal(a.coverageAtReportPct,80);assert.equal(a.shortfallAtReport,1);assert.equal(a.matchingReceipt,true);
  assert(auditOdds(idx,odds,oddsReceipt,now+16*60000).issues.includes('latest_odds_observation_stale'));
  assert(auditOdds(idx,odds,oddsReceipt,now+26*60000).issues.includes('odds_report_stale'));
  assert(auditOdds(idx,{...odds,date:'2026-12-14'},oddsReceipt,now).issues.includes('odds_report_not_today'));
  assert(auditOdds(idx,{...odds,generatedAt:'2026-12-15T09:00:00+07:00'},oddsReceipt,now).issues.includes('odds_report_time_invalid'));
  assert.equal(auditOdds(idx,odds,null,now).matchingReceipt,false);
  assert(auditOdds({...idx,dates:{'2026-12-15':{matches:11}}},odds,oddsReceipt,now).issues.includes('odds_fixture_count_mismatch'));
  assert.equal(auditOdds(idx,null,null,now).coverageAtReportPct,null);
  console.log('PASS public tennis freshness, compressed snapshot integrity and independent odds report audit');
}
function read(path){try{return JSON.parse(fs.readFileSync(path,'utf8'))}catch{return null}}
async function main(){
  if(process.argv.includes('--self-test')){selfTest();return}
  if(process.argv.includes('--verify-snapshot')){await checkSnapshot();return}
  if(process.argv.includes('--verify-odds')){await checkOdds();return}
  let index=null,networkProblem=null;
  try{
    const response=await fetch(ORIGIN+'/api/data/daily/index.json?hourly_verify='+Date.now(),{headers:{'Cache-Control':'no-cache','Accept':'application/json'},redirect:'error',signal:AbortSignal.timeout(25000)});
    if(!response.ok)throw Error('HTTP '+response.status);
    index=await response.json();
  }catch(e){networkProblem=String(e.message).slice(0,180)}
  const report=audit(index,read('dist/daily/index.json'),read('data/github-readback.json'),Date.now());
  if(networkProblem){report.status='attention';report.problems.unshift('public_index_unreachable');report.networkError=networkProblem}
  console.log(JSON.stringify(report,null,2));
  if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Tennis Daily public freshness: '+report.status+'\n\n'+
    '| Metric | Value |\n|---|---|\n'+Object.entries(report).filter(([k])=>!['networkError','problems'].includes(k)).map(([k,v])=>'| '+k+' | '+(v??'unknown')+' |').join('\n')+
    '\n\nIssues: '+(report.problems.join(', ')||'none')+'\n');
  if(report.status!=='fresh'){console.error('::error::Tennis Daily public freshness failed: '+report.problems.join(', '));process.exitCode=1}
  else if(report.problems.length)console.warn('::warning::'+report.problems.join(', '));
}
main().catch(e=>{console.error(e);process.exitCode=1});
