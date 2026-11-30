/* Read-only view of the existing hourly canonical odds report. */
(function(root){
"use strict";
const markets=["moneyline","handicap","totals","correctScore","oddEven"];
const labels={moneyline:"Moneyline A/B",handicap:"Handicap",totals:"Over / Under",correctScore:"Correct Score (presence only)",oddEven:"Odd / Even"};
function count(n){return Number.isSafeInteger(n)&&n>=0?n:null}
function pct(n){return typeof n==="number"&&Number.isFinite(n)&&n>=0&&n<=100?n:null}
function parse(report,now=Date.now()){
 const b=report?.coverage?.basketball;
 if(!b||count(b.matches)===null||!b.marketCoverage)throw Error("Basketball coverage unavailable");
 const stamp=Date.parse(report.generatedAt);
 if(!Number.isFinite(stamp))throw Error("Invalid report timestamp");
 const age=(now-stamp)/60000;
 const target=pct(b.targetPctEachMarket??report.targetPctEachMarket);
 const rows=markets.map(key=>{
   const v=b.marketCoverage[key],g=report.recoveryPlanning?.sports?.basketball?.marketGaps?.[key];
   const n=count(v?.recordedFullMatchCount),fresh=count(v?.freshFullMatchCount);
   const valid=n!==null&&fresh!==null&&fresh<=n&&n<=b.matches;
   const coverage=valid&&b.matches>0?100*n/b.matches:null;
   const freshPct=valid&&b.matches>0?100*fresh/b.matches:null;
   const targetCount=target!==null&&b.matches>0?Math.ceil(b.matches*target/100):null;
   return {key,label:labels[key],measurement:key==="correctScore"?"presence_only":v?.measurement??"unknown",
    recorded:valid?n:null,fresh:valid?fresh:null,coverage,freshPct,
    gap:valid&&targetCount!==null?Math.max(0,targetCount-n):null,
    freshGap:valid&&targetCount!==null?Math.max(0,targetCount-fresh):null,
    unconfirmed:count(g?.unconfirmedStatusMissing),terminal:count(g?.terminalMissing),active:count(g?.recoverableMissing),
    ceiling:pct(g?.activeOnlyCeilingPct),remaining:count(g?.gapAfterAllActiveRecovery)};
 });
 return {generatedAt:new Date(stamp).toISOString(),ageMinutes:Math.round(age),freshness:age< -5?"future":age>60?"stale":"recent",matches:b.matches,target,rows,
 providers:Object.entries(b.providerFullMatchContributions||{}).flatMap(([provider,ms])=>markets.filter(k=>ms[k]).map(k=>({provider,market:labels[k],recorded:count(ms[k].completeOrPresenceMatches),fresh:count(ms[k].freshCompleteOrPresenceMatches),exclusive:count(ms[k].exclusiveMatchesAmongNamedProviders)})))};
}
const api={parse};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.BasketballCoverage=api;
})(globalThis);
