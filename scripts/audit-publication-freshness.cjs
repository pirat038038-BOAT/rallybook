// Read-only publication freshness audit. No network requests or writes.
// Usage: node scripts/audit-publication-freshness.cjs [--strict|--self-test]
// --strict exits 2 unless the full publication is fresh; --strict-current checks current-day data only.
// Pending historical archives, native HTML and odds report freshness are reported separately.
// --strict-odds requires a current-day, recent, verified odds report; it is not a coverage target gate.
// --strict-html requires a receipt with no pending native HTML; it does not fetch live HTML.
// --strict-sports requires recent verified fixture attempts for the four additional sports.
'use strict';
const sportsAudit=require('./audit-sports-receipt.cjs');
// Validate evidence structure, not live bytes. The publisher verifies bytes.
function multipartEvidence(receipt){
 if(!receipt||!Object.hasOwn(receipt,'multipartArchives'))return {status:'legacy_or_not_reported',archives:0,readbackPaths:0};
 const entries=receipt.multipartArchives;
 const invalid={status:'invalid',archives:0,readbackPaths:0};
 if(!entries||typeof entries!=='object'||Array.isArray(entries))return invalid;
 const keys=Object.keys(entries);
 if(!keys.length)return {status:'not_used',archives:0,readbackPaths:0};
 const deferred=new Set((Array.isArray(receipt.pendingHistoricalAssets)?receipt.pendingHistoricalAssets:[]).map(x=>x?.path));
 const allPaths=new Set();
 for(const logical of keys){
  const row=entries[logical],m=/^odds-history\/(tennis|football|basketball|volleyball|badminton)\/(\d{4}-\d{2}-\d{2})\.json\.gz$/.exec(logical);
  if(!m||!Number.isFinite(Date.parse(m[2]))||new Date(m[2]).toISOString().slice(0,10)!==m[2]||deferred.has(logical)||!row||typeof row!=='object'||Array.isArray(row))return invalid;
  if(typeof row.archiveSha256!=='string'||! /^[a-f0-9]{64}$/.test(row.archiveSha256)||!Number.isSafeInteger(row.archiveBytes)||row.archiveBytes<=0||row.archiveBytes>128*1024*1024||!Number.isSafeInteger(row.recordCount)||row.recordCount<0)return invalid;
  const folder=logical.slice(0,-8)+'.parts/',count=Math.ceil(row.archiveBytes/(3*1024*1024-1024));
  if(count>64||row.manifestPath!==folder+'manifest.json'||!Array.isArray(row.readbackPaths)||row.readbackPaths.length!==count+1)return invalid;
  for(let i=0;i<count;i++){
   const p=row.readbackPaths[i],prefix=folder+'part-'+String(i).padStart(6,'0')+'-';
   if(typeof p!=='string'||!p.startsWith(prefix)||! /^[a-f0-9]{64}\.json$/.test(p.slice(prefix.length))||allPaths.has(p))return invalid;
   allPaths.add(p);
  }
  if(row.readbackPaths[count]!==row.manifestPath||allPaths.has(row.manifestPath))return invalid;
  allPaths.add(row.manifestPath);
 }
 if(!Number.isSafeInteger(receipt.readbackFiles)||receipt.readbackFiles<allPaths.size)return invalid;
 return {status:'receipt_valid',archives:keys.length,readbackPaths:allPaths.size};
}
function audit(health,receipt,now,limit=60){
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
 const minutes=(a,b)=>a===null||b===null?null:Math.round((a-b)/60000*100)/100;
 const source=stamp(health?.sourceUpdatedAt), published=stamp(receipt?.sourceUpdatedAt), verified=stamp(receipt?.readbackAt), clock=stamp(now);
 const problems=[];
 if(!Number.isFinite(limit)||limit<=0||clock===null)throw Error("Invalid clock or freshness limit");
 const pending=receipt?.pendingNativeHtml;
 if(!Array.isArray(pending)||pending.some(x=>typeof x!=="string"||! /^[a-zA-Z0-9][a-zA-Z0-9_.-]*\.html$/.test(x))||new Set(pending).size!==pending.length)problems.push("invalid_native_html_status");
 if(source===null||published===null||verified===null)problems.push("missing_or_invalid_timestamp");
 if([source,published,verified].some(x=>x!==null&&x>clock))problems.push("future_timestamp");
 const hasHistory=receipt!=null&&Object.prototype.hasOwnProperty.call(receipt,"pendingHistoricalAssets");
 const historical=receipt?.pendingHistoricalAssets;
 const legacy=!hasHistory&&receipt?.dataPublicationVerified===true&&receipt?.currentDayPublicationVerified===undefined;
 const validHistory=Array.isArray(historical)&&historical.every(x=>x&&typeof x.path==="string"&&/^odds-history\/(tennis|football|basketball|volleyball|badminton)\/\d{4}-\d{2}-\d{2}\.json\.gz$/.test(x.path)&&typeof x.localSha256==="string"&&/^[a-f0-9]{64}$/.test(x.localSha256)&&typeof x.retainedSha256==="string"&&/^[a-f0-9]{64}$/.test(x.retainedSha256)&&x.localSha256!==x.retainedSha256&&Number.isSafeInteger(x.localBytes)&&x.localBytes>6*1024*1024&&Number.isSafeInteger(x.retainedBytes)&&x.retainedBytes>0&&x.retainedBytes<=6*1024*1024)&&new Set(historical.map(x=>x.path)).size===historical.length;
 const historyStatus=legacy?"legacy_full":!validHistory?"unknown":historical.length?"pending":"clear";
 const fullVerified=legacy||(validHistory&&!historical.length&&receipt?.dataPublicationVerified===true&&receipt?.currentDayPublicationVerified===true);
 const partialVerified=validHistory&&historical.length>0&&receipt?.dataPublicationVerified===false&&receipt?.currentDayPublicationVerified===true;
 if(!(fullVerified||partialVerified)||typeof receipt?.revision!=="string"||!receipt.revision.trim())problems.push("unverified_receipt");
 if(published!==null&&verified!==null&&published>verified)problems.push("readback_before_source");
 const sourceAge=minutes(clock,source), publishedAge=minutes(clock,published), readbackAge=minutes(clock,verified), lag=minutes(source,published);
 if(source!==null&&clock-source>limit*60000)problems.push("source_stale");
 if(published!==null&&clock-published>limit*60000)problems.push("published_source_stale");
 if(verified!==null&&clock-verified>limit*60000)problems.push("readback_stale");
 if(source!==null&&published!==null&&source>published)problems.push("newer_source_not_verified");
 const multipart=multipartEvidence(receipt);
 if(multipart.status==="invalid")problems.push("invalid_multipart_receipt");
 const currentDayStatus=problems.length?"attention":"verified_fresh";
 if(partialVerified)problems.push("historical_assets_pending");
 return {checkedAt:now,limitMinutes:limit,sourceAgeMinutes:sourceAge,publishedSourceAgeMinutes:publishedAge,readbackAgeMinutes:readbackAge,sourceToPublishedLagMinutes:lag,dataStatus:problems.length?"attention":"verified_fresh",currentDayStatus,historicalStatus:historyStatus,multipartStatus:multipart.status,multipartArchiveCount:multipart.archives,multipartReadbackPathCount:multipart.readbackPaths,pendingHistoricalAssets:validHistory?historical:[],nativeHtmlStatus:!Array.isArray(pending)||problems.includes("invalid_native_html_status")?"unknown":pending.length?"pending":"clear",pendingNativeHtml:Array.isArray(pending)?pending:[],problems};
}
// Coverage counts are frozen at report generation, not a live recomputation.
function auditOdds(local,receipt,now,limit=60){
 const stamp=x=>typeof x==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
 const clock=stamp(now);if(clock===null||!Number.isFinite(limit)||limit<=0)throw Error('Invalid odds audit clock');
 const day=new Date(clock+7*3600000).toISOString().slice(0,10),report=receipt?.oddsFreshness,generated=stamp(report?.generatedAt),verified=stamp(receipt?.readbackAt),localTime=stamp(local?.generatedAt);
 const age=t=>t===null?null:Math.round((clock-t)/60000*100)/100;
 const problems=[];
 if(receipt?.currentDayOddsReadbackVerified!==true)problems.push('odds_readback_not_verified');
 if(!report||generated===null||verified===null||localTime===null)problems.push('missing_odds_timestamp');
 if(report?.date!==day||local?.date!==day)problems.push('odds_report_not_today');
 if([generated,verified,localTime].some(t=>t!==null&&t>clock))problems.push('future_odds_timestamp');
 if(generated!==null&&verified!==null&&generated>verified)problems.push('odds_readback_before_report');
 if(generated!==null&&clock-generated>limit*60000)problems.push('odds_report_stale');
 if(verified!==null&&clock-verified>limit*60000)problems.push('odds_readback_stale');
 if(generated!==null&&localTime!==null&&localTime!==generated)problems.push(localTime>generated?'newer_odds_report_not_verified':'local_odds_report_older');
 const sports={};const int=n=>Number.isSafeInteger(n)&&n>=0;
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const market=sport==='football'?'1x2':'moneyline',row=report?.sports?.[sport],m=row?.markets?.[market],n=row?.matches,c=m?.matchesWithCompleteFreshPrices;
  const target=80,stretch=sport==='tennis'?90:null,valid=int(n)&&int(c)&&c<=n;
  const observed=stamp(m?.latestObservedAt);
  if(!valid)problems.push('invalid_odds_counts:'+sport);
  if(valid&&c>0&&(observed===null||generated===null||observed>generated||generated-observed>limit*60000))problems.push('invalid_fresh_quote_evidence:'+sport);
  const localRow=local?.sports?.[sport],localCount=localRow?.markets?.[market]?.matchesWithCompleteFreshPrices;
  if(valid&&generated!==null&&localTime===generated&&(localRow?.matches!==n||localCount!==c))problems.push('local_published_odds_count_mismatch:'+sport);
  sports[sport]={market,fixtureCount:valid?n:null,completeAtReport:valid?c:null,coverageAtReportPct:valid&&n>0?Math.round(c/n*10000)/100:null,targetPct:target,shortfallAtReport:valid&&n>0?Math.max(0,Math.ceil(n*target/100)-c):null,stretchTargetPct:stretch,stretchShortfallAtReport:valid&&n>0&&stretch!==null?Math.max(0,Math.ceil(n*stretch/100)-c):null,latestObservedAt:m?.latestObservedAt??null,latestObservationAgeMinutes:age(observed),observationStatus:observed===null?'not_verified':observed>clock?'invalid':clock-observed>limit*60000?'stale':'recent'};
 }
 return {status:problems.length?'attention':'verified_recent_report',date:report?.date??null,generatedAt:report?.generatedAt??null,reportAgeMinutes:age(generated),readbackAgeMinutes:age(verified),coverageBasis:'Snapshot counts at generation only; not recalculated at audit time',sports,problems};
}
function selfTest(){
 const now="2026-11-28T15:40:00Z",h={sourceUpdatedAt:"2026-11-28T15:00:00Z"},r={sourceUpdatedAt:h.sourceUpdatedAt,readbackAt:"2026-11-28T15:05:00Z",revision:"test",dataPublicationVerified:true,pendingNativeHtml:[]};
 let count=0;const check=(ok,msg)=>{if(!ok)throw Error(msg);count++};
 check(audit(h,r,now).dataStatus==="verified_fresh","fresh");
 check(audit(h,{...r,pendingNativeHtml:["index.html"]},now).nativeHtmlStatus==="pending","html separate");
 check(audit(h,{...r,pendingNativeHtml:["index.html"]},now).dataStatus==="verified_fresh","html does not mark data stale");
 check(audit(h,{...r,sourceUpdatedAt:"2026-11-28T14:30:00Z"},now).problems.includes("newer_source_not_verified"),"lag");
 check(audit(h,{...r,sourceUpdatedAt:"2026-11-28T14:30:00Z"},now).problems.includes("published_source_stale"),"stale source");
 check(audit(h,{...r,readbackAt:"2026-11-28T14:00:00Z"},now).problems.includes("readback_stale"),"stale readback");
 check(audit(h,{...r,readbackAt:"2026-11-28T14:00:00Z"},now).problems.includes("readback_before_source"),"bad chronology");
 check(audit(h,{...r,dataPublicationVerified:false},now).problems.includes("unverified_receipt"),"unverified");
 check(audit(h,{},now).problems.includes("missing_or_invalid_timestamp"),"missing");
 check(audit({...h,sourceUpdatedAt:"2026-11-28T16:00:00Z"},r,now).problems.includes("future_timestamp"),"future");
 check(audit({...h,sourceUpdatedAt:"2026-11-28T22:00:00+07:00"},r,now).sourceToPublishedLagMinutes===0,"timezone");
 check(audit(h,{...r,pendingNativeHtml:null},now).nativeHtmlStatus==="unknown","missing html status");
 check(audit(h,{...r,pendingNativeHtml:["data.json"]},now).nativeHtmlStatus==="unknown","invalid html path");
 check(audit(h,r,"2026-11-28T16:00:00Z").dataStatus==="verified_fresh","60 minute boundary");
 check(audit(h,r,"2026-11-28T16:00:00.001Z").problems.includes("source_stale"),"over boundary");
 const item={path:"odds-history/tennis/2026-11-27.json.gz",localSha256:"a".repeat(64),retainedSha256:"b".repeat(64),localBytes:6820677,retainedBytes:6000000};
 const partial={...r,dataPublicationVerified:false,currentDayPublicationVerified:true,pendingHistoricalAssets:[item]};
 check(audit(h,partial,now).currentDayStatus==="verified_fresh","current day verified separately");
 check(audit(h,partial,now).dataStatus==="attention","full publication incomplete");
 check(audit(h,partial,now).historicalStatus==="pending","pending history status");
 check(audit(h,partial,now).problems.includes("historical_assets_pending"),"pending history problem");
 check(audit(h,{...partial,dataPublicationVerified:true},now).currentDayStatus==="attention","contradictory receipt");
 check(audit(h,{...partial,pendingHistoricalAssets:[]},now).currentDayStatus==="attention","partial without historical evidence");
 check(audit(h,{...partial,pendingHistoricalAssets:[item,item]},now).historicalStatus==="unknown","duplicate history");
 check(audit(h,{...partial,pendingHistoricalAssets:[{...item,retainedSha256:"invalid"}]},now).currentDayStatus==="attention","invalid history checksum");
 check(audit(h,{...partial,sourceUpdatedAt:"2026-11-28T13:00:00Z"},now).currentDayStatus==="attention","partial still subject to freshness");
 check(audit(h,{...r,currentDayPublicationVerified:true,pendingHistoricalAssets:[]},now).dataStatus==="verified_fresh","new full receipt");
 check(audit(h,r,now).historicalStatus==="legacy_full","legacy compatibility");
 const logical=item.path,folder=logical.slice(0,-8)+'.parts/',manifestPath=folder+'manifest.json';
 const row={archiveSha256:'a'.repeat(64),archiveBytes:7000000,recordCount:42,manifestPath,readbackPaths:[0,1,2].map(i=>folder+'part-'+String(i).padStart(6,'0')+'-'+'b'.repeat(64)+'.json').concat(manifestPath)};
 const mp={...r,currentDayPublicationVerified:true,pendingHistoricalAssets:[],readbackFiles:4,multipartArchives:{[logical]:row}};
 check(audit(h,mp,now).multipartStatus==='receipt_valid','multipart receipt valid');
 check(audit(h,mp,now).dataStatus==='verified_fresh','multipart valid freshness');
 check(audit(h,mp,now).multipartReadbackPathCount===4,'multipart readback count');
 check(audit(h,{...mp,multipartArchives:{}},now).multipartStatus==='not_used','multipart not used');
 check(audit(h,r,now).multipartStatus==='legacy_or_not_reported','legacy receipt preserved');
 for(const broken of [{...row,archiveSha256:'bad'},{...row,recordCount:-1},{...row,archiveBytes:0},{...row,manifestPath:'other.json'},{...row,readbackPaths:row.readbackPaths.slice(1)},{...row,readbackPaths:[row.readbackPaths[0],row.readbackPaths[0],...row.readbackPaths.slice(2)]},{...row,readbackPaths:[...row.readbackPaths].reverse()}]){
  check(audit(h,{...mp,multipartArchives:{[logical]:broken}},now).problems.includes('invalid_multipart_receipt'),'reject broken multipart evidence');
 }
 check(audit(h,{...mp,readbackFiles:3},now).dataStatus==='attention','insufficient readback count');
 check(audit(h,{...mp,multipartArchives:null},now).dataStatus==='attention','invalid multipart container');
 check(audit(h,{...partial,multipartArchives:mp.multipartArchives,readbackFiles:4},now).dataStatus==='attention'&&audit(h,{...partial,multipartArchives:mp.multipartArchives,readbackFiles:4},now).problems.includes('invalid_multipart_receipt'),'deferred archive cannot also be verified');
 check(audit(h,{...mp,multipartArchives:{'odds-history/tennis/2026-11-99.json.gz':row}},now).dataStatus==='attention','invalid logical date');
 const o={date:'2026-11-28',generatedAt:'2026-11-28T15:02:00Z',sports:Object.fromEntries(['tennis','football','basketball','volleyball','badminton'].map(s=>[s,{matches:s==='badminton'?0:10,markets:{[s==='football'?'1x2':'moneyline']:{matchesWithCompleteFreshPrices:s==='badminton'?0:8,latestObservedAt:s==='badminton'?null:'2026-11-28T15:01:00Z'}}}]))};
 const or={...r,currentDayOddsReadbackVerified:true,oddsFreshness:o};
 check(auditOdds(o,or,now).status==='verified_recent_report','recent verified odds');
 check(auditOdds(o,or,now).sports.tennis.shortfallAtReport===0,'tennis minimum target 80');
 check(auditOdds(o,or,now).sports.tennis.stretchShortfallAtReport===1,'tennis stretch target 90');
 check(auditOdds(o,or,now).sports.football.stretchShortfallAtReport===null,'no additional football stretch target');
 check(auditOdds(o,or,now).sports.badminton.coverageAtReportPct===null,'zero fixtures not measured');
 check(auditOdds(o,or,'2026-11-28T16:03:00Z').problems.includes('odds_report_stale'),'old odds report');
 check(auditOdds(o,{...or,currentDayOddsReadbackVerified:false},now).problems.includes('odds_readback_not_verified'),'unverified odds');
 check(auditOdds({...o,generatedAt:'2026-11-28T15:03:00Z'},or,now).problems.includes('newer_odds_report_not_verified'),'newer local report');
 check(auditOdds(o,{...or,readbackAt:'2026-11-28T15:01:00Z'},now).problems.includes('odds_readback_before_report'),'readback chronology');
 check(auditOdds(o,or,'2026-11-28T17:00:00Z').problems.includes('odds_report_not_today'),'Bangkok date rollover');
 check(auditOdds(o,{...or,oddsFreshness:{...o,sports:{...o.sports,tennis:{matches:1,markets:{moneyline:{matchesWithCompleteFreshPrices:2}}}}}},now).problems.includes('invalid_odds_counts:tennis'),'invalid denominator');
 check(auditOdds(o,{...or,oddsFreshness:{...o,sports:{...o.sports,tennis:{matches:10,markets:{moneyline:{matchesWithCompleteFreshPrices:8,latestObservedAt:'2026-11-28T13:00:00Z'}}}}}},now).problems.includes('invalid_fresh_quote_evidence:tennis'),'stale quote cannot support positive count');
 check(audit(h,{...r,pendingNativeHtml:['../index.html']},now).nativeHtmlStatus==='unknown','unsafe native path');
 check(audit(h,{...r,pendingNativeHtml:['index.html','index.html']},now).nativeHtmlStatus==='unknown','duplicate native path');
 check(auditOdds({...o,sports:{...o.sports,football:{...o.sports.football,matches:11}}},or,now).problems.includes('local_published_odds_count_mismatch:football'),'equal timestamps but conflicting counts');
 return count+sportsAudit.selfTest();
}
if (require.main === module) {
 const fs=require('node:fs'),path=require('node:path');
 if(process.argv.includes('--self-test'))console.log('Passed '+selfTest()+' publication audit checks');
 else {
  try {
   const root=path.resolve(__dirname,'..');
   const load=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
   const receipt=load('data/github-readback.json'),now=new Date().toISOString();
   const result=audit(load('dist/daily/update-health.json'),receipt,now);
   result.sportsDaily=sportsAudit.auditSports(load('dist/daily/update-health.json'),receipt,now);
   result.odds=auditOdds(load('dist/odds-history/update-health.json'),receipt,now);
   console.log(JSON.stringify(result,null,2));
   if((process.argv.includes('--strict')&&result.dataStatus!=='verified_fresh')||(process.argv.includes('--strict-current')&&result.currentDayStatus!=='verified_fresh')||(process.argv.includes('--strict-odds')&&result.odds.status!=='verified_recent_report')||(process.argv.includes('--strict-html')&&result.nativeHtmlStatus!=='clear')||(process.argv.includes('--strict-sports')&&result.sportsDaily.publicationStatus!=='verified_recent_attempts'))process.exitCode=2;
  } catch(error) { console.error('Publication audit failed: '+error.message);process.exitCode=2; }
 }
}
module.exports={audit,auditOdds,selfTest};
