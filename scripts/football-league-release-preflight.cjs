'use strict';
// Separate release readiness from successful execution of the audit itself.
function assess(r){
 if(r?.schema!==1||r.mode!=='hourlyReadOnlyReview'||r.networkRequests!==0||r.canonicalWrites!==0||r.publicationAuthorized!==false)throw Error('Invalid review contract');
 const checks=[];
 const add=(id,status,detail)=>checks.push({id,status,detail});
 add('retainedHistory',Number.isInteger(r.rawHistory)&&r.rawHistory>0?'pass':'blocked',r.rawHistory??null);
 add('dailyBoards',r.loadedDays===14&&r.expectedDays===14?'pass':'blocked',r.loadedDays??null);
 const a=r.cohorts?.All;
 const h=a?.history;
 add('priorityALeaguePresence',!h||h.known!==300?'unknown':h.found===300?'pass':'blocked',h??null);
 for(const k of ['lineups','teamStats','playerStats']){
 const t=r.targets?.All?.[k];
 const valid=Number.isSafeInteger(t?.known)&&Number.isSafeInteger(t?.eligible)&&t.eligible>0&&t.known>=0&&t.known<=t.eligible;
 add(k,!valid?'unknown':100*t.known/t.eligible>=90?'pass':'blocked',t??null);
 }
 const f=r.freshness;
 const freshValid=Number.isSafeInteger(f?.eligible)&&f.eligible>0&&Number.isSafeInteger(f?.fresh)&&f.fresh>=0&&f.fresh<=f.eligible;
 add('freshness',!freshValid?'unknown':100*f.fresh/f.eligible>=90?'pass':'blocked',f??null);
 add('lineupBinding',!r.lineupStage||!Number.isSafeInteger(r.lineupStage.cacheMatches)||r.lineupStage.cacheMatches<=0?'unknown':r.lineupStage.rejectedMatches||r.lineupStage.conflictMatches?'blocked':'pass',r.lineupStage?.bindingGaps??null);
 // These cannot be inferred from offline coverage. Require separate verified evidence.
 for(const k of ['upstreamFixtureCoverage','dailyColumnCoverage','globalRegression','browserSmoke','publicReadback','deploymentApproval'])add(k,'unknown',null);
 return {schema:1,checkedAt:r.checkedAt,releaseReady:false,publicationAuthorized:false,checks,blocked:checks.filter(x=>x.status==='blocked').map(x=>x.id),unknown:checks.filter(x=>x.status==='unknown').map(x=>x.id),note:'Offline release preflight only. A passing audit does not authorize merge or publication.'};
}
module.exports={assess};
if(require.main===module){const fs=require('node:fs');if(process.argv.length!==3)throw Error('Usage: node scripts/football-league-release-preflight.cjs REVIEW.json');console.log(JSON.stringify(assess(JSON.parse(fs.readFileSync(process.argv[2],'utf8'))),null,2))}
