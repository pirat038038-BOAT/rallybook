// Read-only publication freshness audit. No network requests or writes.
// Usage: node scripts/audit-publication-freshness.cjs [--strict|--self-test]
// --strict exits 2 unless the full publication is fresh; --strict-current checks current-day data only.
// Pending historical archives and native HTML are reported separately.
'use strict';
function audit(health,receipt,now,limit=60){
 const stamp=x=>typeof x==="string"&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
 const minutes=(a,b)=>a===null||b===null?null:Math.round((a-b)/60000*100)/100;
 const source=stamp(health?.sourceUpdatedAt), published=stamp(receipt?.sourceUpdatedAt), verified=stamp(receipt?.readbackAt), clock=stamp(now);
 const problems=[];
 if(!Number.isFinite(limit)||limit<=0||clock===null)throw Error("Invalid clock or freshness limit");
 const pending=receipt?.pendingNativeHtml;
 if(!Array.isArray(pending)||pending.some(x=>typeof x!=="string"||!x.endsWith(".html")))problems.push("invalid_native_html_status");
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
 const currentDayStatus=problems.length?"attention":"verified_fresh";
 if(partialVerified)problems.push("historical_assets_pending");
 return {checkedAt:now,limitMinutes:limit,sourceAgeMinutes:sourceAge,publishedSourceAgeMinutes:publishedAge,readbackAgeMinutes:readbackAge,sourceToPublishedLagMinutes:lag,dataStatus:problems.length?"attention":"verified_fresh",currentDayStatus,historicalStatus:historyStatus,pendingHistoricalAssets:validHistory?historical:[],nativeHtmlStatus:!Array.isArray(pending)||problems.includes("invalid_native_html_status")?"unknown":pending.length?"pending":"clear",pendingNativeHtml:Array.isArray(pending)?pending:[],problems};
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
 return count;
}
if (require.main === module) {
 const fs=require('node:fs'),path=require('node:path');
 if(process.argv.includes('--self-test'))console.log('Passed '+selfTest()+' publication audit checks');
 else {
  try {
   const root=path.resolve(__dirname,'..');
   const load=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
   const result=audit(load('dist/daily/update-health.json'),load('data/github-readback.json'),new Date().toISOString());
   console.log(JSON.stringify(result,null,2));
   if((process.argv.includes('--strict')&&result.dataStatus!=='verified_fresh')||(process.argv.includes('--strict-current')&&result.currentDayStatus!=='verified_fresh'))process.exitCode=2;
  } catch(error) { console.error('Publication audit failed: '+error.message);process.exitCode=2; }
 }
}
module.exports={audit,selfTest};
