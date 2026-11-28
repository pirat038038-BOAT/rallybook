// Read-only publication freshness audit. No network requests or writes.
// Usage: node scripts/audit-publication-freshness.cjs [--strict|--self-test]
// --strict exits 2 on data attention; pending native HTML is reported separately.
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
 if(receipt?.dataPublicationVerified!==true||typeof receipt?.revision!=="string"||!receipt.revision.trim())problems.push("unverified_receipt");
 if(published!==null&&verified!==null&&published>verified)problems.push("readback_before_source");
 const sourceAge=minutes(clock,source), publishedAge=minutes(clock,published), readbackAge=minutes(clock,verified), lag=minutes(source,published);
 if(source!==null&&clock-source>limit*60000)problems.push("source_stale");
 if(published!==null&&clock-published>limit*60000)problems.push("published_source_stale");
 if(verified!==null&&clock-verified>limit*60000)problems.push("readback_stale");
 if(source!==null&&published!==null&&source>published)problems.push("newer_source_not_verified");
 return {checkedAt:now,limitMinutes:limit,sourceAgeMinutes:sourceAge,publishedSourceAgeMinutes:publishedAge,readbackAgeMinutes:readbackAge,sourceToPublishedLagMinutes:lag,dataStatus:problems.length?"attention":"verified_fresh",nativeHtmlStatus:!Array.isArray(pending)||problems.includes("invalid_native_html_status")?"unknown":pending.length?"pending":"clear",pendingNativeHtml:Array.isArray(pending)?pending:[],problems};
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
   if(process.argv.includes('--strict')&&result.dataStatus!=='verified_fresh')process.exitCode=2;
  } catch(error) { console.error('Publication audit failed: '+error.message);process.exitCode=2; }
 }
}
module.exports={audit,selfTest};
