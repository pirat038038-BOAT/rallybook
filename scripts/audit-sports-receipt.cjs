// Read-only daily fixture receipt audit. No network or API quota usage.
// Run: node scripts/audit-sports-receipt.cjs [--strict|--self-test]
// Separate publication freshness from upstream provider coverage.
// Tennis source freshness is covered by audit-publication-freshness.cjs.
'use strict';
function auditSports(health, receipt, now, limit=60) {
 const stamp=x=>typeof x==='string'&&/(Z|[+-]\d\d:\d\d)$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
 const clock=stamp(now); if(clock===null||!Number.isFinite(limit)||limit<=0)throw Error('Invalid audit clock or limit');
 const day=t=>new Date(t+7*3600000).toISOString().slice(0,10);
 const today=day(clock), verified=stamp(receipt?.readbackAt), activated=stamp(receipt?.activatedAt);
 const age=t=>t===null?null:Math.round((clock-t)/60000*100)/100;
 const globalProblems=[];
 if(receipt?.currentDayPublicationVerified!==true)globalProblems.push('current_day_not_verified');
 if(receipt?.verifiedThrough!==today)globalProblems.push('receipt_not_today');
 if(verified===null||activated===null||activated>verified||verified>clock)globalProblems.push('invalid_publication_chronology');
 if(verified!==null&&clock-verified>limit*60000)globalProblems.push('readback_stale');
 const sports={};
 for(const sport of ['football','basketball','volleyball','badminton']){
  const row=receipt?.sportsDaily?.[sport], local=health?.sportsDaily?.[sport], t=stamp(row?.attemptedAt), lt=stamp(local?.attemptedAt), problems=[];
  if(row?.date!==today||t===null||day(t)!==today)problems.push('attempt_not_today');
  if(t!==null&&(t>clock||(activated!==null&&t>activated)))problems.push('invalid_attempt_chronology');
  if(t!==null&&clock-t>limit*60000)problems.push('attempt_stale');
  if(row?.readbackVerified!==true||typeof row?.sha256!=='string'||! /^[a-f0-9]{64}$/.test(row.sha256))problems.push('missing_readback_evidence');
  const validCount=Number.isSafeInteger(row?.matches)&&row.matches>=0;
  if(!validCount)problems.push('invalid_match_count');
  if(lt===null||t===null)problems.push('missing_local_attempt');
  else if(lt!==t)problems.push(lt>t?'newer_local_attempt_not_published':'local_attempt_older_than_receipt');
  else if(local?.matches!==row?.matches||local?.connectionStatus!==row?.connectionStatus)problems.push('local_receipt_mismatch');
  const providerStatus=typeof row?.connectionStatus==='string'&&row.connectionStatus.trim()?row.connectionStatus:'unknown';
  // A recent attempt is not proof of successful upstream retrieval.
  const providerAttention=providerStatus!=='ok';
  sports[sport]={matches:validCount?row.matches:null,attemptedAt:row?.attemptedAt??null,attemptAgeMinutes:age(t),publicationStatus:globalProblems.length||problems.length?'attention':'verified_recent_attempt',providerStatus,providerAttention,problems};
 }
 return {checkedAt:now,date:today,limitMinutes:limit,readbackAgeMinutes:age(verified),publicationStatus:globalProblems.length||Object.values(sports).some(s=>s.problems.length)?'attention':'verified_recent_attempts',providerAttentionSports:Object.keys(sports).filter(s=>sports[s].providerAttention),globalProblems,sports};
}
function selfTest(){
 const now='2026-12-01T13:25:00Z',t='2026-12-01T20:16:00+07:00', sports=['football','basketball','volleyball','badminton'];
 const r={currentDayPublicationVerified:true,verifiedThrough:'2026-12-01',activatedAt:'2026-12-01T13:21:00Z',readbackAt:'2026-12-01T13:22:00Z',sportsDaily:Object.fromEntries(sports.map(s=>[s,{date:'2026-12-01',matches:0,attemptedAt:t,connectionStatus:'partial',sha256:'a'.repeat(64),readbackVerified:true}]))};
 const h={sportsDaily:Object.fromEntries(sports.map(s=>[s,{matches:0,attemptedAt:t,connectionStatus:'partial'}]))};
 let n=0;const check=(ok,msg)=>{if(!ok)throw Error(msg);n++};
 const a=(hh=h,rr=r,time=now)=>auditSports(hh,rr,time);
 const change=(x)=>({...r,sportsDaily:{...r.sportsDaily,football:{...r.sportsDaily.football,...x}}});
 check(a().publicationStatus==='verified_recent_attempts','valid receipt');
 check(a().providerAttentionSports.length===4,'partial providers distinct from publication');
 check(a().sports.football.matches===0,'zero matches not missing');
 check(a(h,change({sha256:'wrong'})).sports.football.problems.includes('missing_readback_evidence'),'bad hash');
 check(a(h,change({readbackVerified:false})).publicationStatus==='attention','unverified');
 check(a(h,change({matches:-1})).sports.football.problems.includes('invalid_match_count'),'negative');
 check(a(h,change({matches:1})).sports.football.problems.includes('local_receipt_mismatch'),'counts');
 check(a(h,change({date:'2026-11-30'})).sports.football.problems.includes('attempt_not_today'),'wrong day');
 check(a(h,r,'2026-12-01T17:01:00Z').globalProblems.includes('receipt_not_today'),'Bangkok rollover');
 check(a(h,r,'2026-12-01T14:16:00Z').sports.football.problems.length===0,'60 minute boundary');
 check(a(h,r,'2026-12-01T14:16:00.001Z').sports.football.problems.includes('attempt_stale'),'over boundary');
 check(a(h,change({attemptedAt:'2026-12-01T13:24:00Z'})).sports.football.problems.includes('invalid_attempt_chronology'),'after activation');
 check(a(h,{...r,readbackAt:'2026-12-01T13:20:00Z'}).globalProblems.includes('invalid_publication_chronology'),'activation after readback');
 check(a({...h,sportsDaily:{...h.sportsDaily,football:{...h.sportsDaily.football,attemptedAt:'2026-12-01T13:17:00Z'}}}).sports.football.problems.includes('newer_local_attempt_not_published'),'new local');
 check(a({},{}).publicationStatus==='attention','missing receipt');
 check(a(h,{...r,currentDayPublicationVerified:false}).publicationStatus==='attention','global verification');
 check(a(h,change({connectionStatus:'ok'})).sports.football.problems.includes('local_receipt_mismatch'),'status discrepancy');
 return n;
}
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path');
 try{
  if(process.argv.includes('--self-test'))console.log('Passed '+selfTest()+' sports receipt checks');
  else{
   const load=p=>JSON.parse(fs.readFileSync(path.resolve(__dirname,'..',p),'utf8'));
   const result=auditSports(load('dist/daily/update-health.json'),load('data/github-readback.json'),new Date().toISOString());
   console.log(JSON.stringify(result,null,2));
   if(process.argv.includes('--strict')&&result.publicationStatus!=='verified_recent_attempts')process.exitCode=2;
  }
 }catch(error){console.error('Sports receipt audit failed: '+error.message);process.exitCode=2;}
}
module.exports={auditSports,selfTest};
