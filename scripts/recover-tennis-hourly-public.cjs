// Bounded recovery of stale published tennis Daily data via the existing hourly workflow.
// Never calls sports providers directly or modifies data.
'use strict';
const fs=require('node:fs');
const assert=require('node:assert/strict');
const LEGACY_ORIGIN='https://rallybook-wta-th.primebead25.chatgpt.site';
const PRODUCTION_ORIGIN='https://rallybook-sports.pirat038038.workers.dev';
const ORIGIN=process.argv.includes('--production')?PRODUCTION_ORIGIN:LEGACY_ORIGIN;
const WORKFLOW='hourly-tennis-data.yml';
const COOLDOWN=60*60000;
// Match the schedule gate's saved-snapshot window; do not republish aging data.
const SAVED_FRESH_MS=40*60000;
// Only authorized main monitor triggers; never chain recovery from workflow_run.
const eligibleTrigger=(event,ref)=>['schedule','push','workflow_dispatch'].includes(event)&&ref==='refs/heads/main';
const day=now=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
function validSaved(index,attempt,report,now){
 const s=index?.lastSuccessAt,t=stamp(s),finished=stamp(attempt?.finishedAt),reconciled=stamp(report?.finishedAt),today=day(now);
 return t!==null&&finished!==null&&reconciled!==null&&t<=reconciled&&reconciled<=finished&&finished<=now&&now-t<SAVED_FRESH_MS&&day(t)===today&&index?.verifiedThrough===today&&
   attempt?.startedAt===s&&attempt?.status==='updated'&&report?.startedAt===s&&
   Number.isSafeInteger(report?.freshMatches)&&report.freshMatches>0&&attempt?.freshMatches===report.freshMatches&&
   Array.isArray(report.sourceFailures)&&Number.isSafeInteger(attempt.sourceFailures)&&attempt.sourceFailures===report.sourceFailures.length&&Array.isArray(report.sourcePages)&&report.sourcePages.some(p=>p?.sourceDate===today&&!p.error&&Number.isSafeInteger(p.matches)&&p.matches>0);
}
function isVerifiedGateOnly(r){
 // Unknown jobs, failures, cancellations and explicit recovery dispatches
 // remain subject to the existing cooldown.
 return r.event==='schedule'&&r.status==='completed'&&r.conclusion==='success'&&r.gateOnlyVerified===true;
}
function verifiedUnstartedCancellation(r){
 // A superseded push that never acquired a job did not contact providers.
 // Never exempt manual dispatches, reruns or cancellations with any job.
 return r.event==='push'&&r.status==='completed'&&r.conclusion==='cancelled'&&
   r.run_attempt===1&&r.noJobsVerified===true;
}
function gateOnlyJobs(jobs){
 if(!Array.isArray(jobs))return false;
 const gates=jobs.filter(j=>j?.name==='schedule_gate');
 const refreshes=jobs.filter(j=>j?.name==='refresh');
 return jobs.length===2&&gates.length===1&&refreshes.length===1&&
   gates[0].status==='completed'&&gates[0].conclusion==='success'&&
   refreshes[0].status==='completed'&&refreshes[0].conclusion==='skipped';
}
function decision(publicIndex,index,attempt,report,runs,now){
 // Fail closed for network failures or malformed public evidence; do not interpret outage as stale collection.
 const t=stamp(publicIndex?.lastSuccessAt);
 if(t===null||t>now)return {action:'skip',reason:'public_timestamp_unverified'};
 if(now-t<=60*60000&&publicIndex?.verifiedThrough===day(now)&&day(t)===day(now))
   return {action:'skip',reason:'public_source_recent'};
 if(!Array.isArray(runs)||runs.some(r=>!r||typeof r.status!=='string'||stamp(r.created_at)===null))
   return {action:'skip',reason:'workflow_status_unverified'};
 const active=runs.filter(r=>r.status!=='completed');
 if(active.length){
   // A successful recovery job can mean a safe skip, not an actual refresh.
   // Record only non-sensitive run metadata to distinguish queued and running work.
   const blockingRuns=active.map(r=>({id:Number.isSafeInteger(r.id)?r.id:null,status:r.status,
     event:typeof r.event==='string'?r.event:null,createdAt:r.created_at,
     ageMinutes:Math.round((now-stamp(r.created_at))/600)/100}))
     .sort((a,b)=>b.ageMinutes-a.ageMinutes);
   return {action:'skip',reason:'hourly_run_already_active',blockingRuns,
     oldestActiveAgeMinutes:blockingRuns[0].ageMinutes,
     warning:blockingRuns[0].ageMinutes>60?'active_hourly_run_older_than_60_minutes':null};
 }
 const recent=runs.filter(r=>now-stamp(r.created_at)<COOLDOWN&&!isVerifiedGateOnly(r)&&!verifiedUnstartedCancellation(r));
 // Publication-only retries do not call sports providers. Permit a retry
 // after a completed collection, while still blocking recent manual/recovery
 // dispatches, cancellations and unknown evidence.
 if(validSaved(index,attempt,report,now)&&stamp(index.lastSuccessAt)>t){
   if(recent.some(r=>!['push','schedule'].includes(r.event)||!['success','failure'].includes(r.conclusion)))
     return {action:'skip',reason:'hourly_run_cooldown'};
   return {action:'dispatch',scope:'publish_only',reason:'newer_verified_saved_snapshot'};
 }
 // Real collection keeps the full provider cooldown.
 if(recent.length)return {action:'skip',reason:'hourly_run_cooldown'};
 return {action:'dispatch',scope:'hourly',reason:'stale_public_source'};
}
function selfTest(){
 assert.equal(ORIGIN,process.argv.includes('--production')?PRODUCTION_ORIGIN:LEGACY_ORIGIN);
 for(const event of ['schedule','push','workflow_dispatch'])assert.equal(eligibleTrigger(event,'refs/heads/main'),true);
 for(const event of ['workflow_run','pull_request','pull_request_target',''])assert.equal(eligibleTrigger(event,'refs/heads/main'),false);
 assert.equal(eligibleTrigger('push','refs/heads/other'),false);
 const now=Date.parse('2026-12-15T08:45:00+07:00'),today=day(now),s='2026-12-15T08:15:00+07:00';
 const old={lastSuccessAt:'2026-12-15T07:30:00+07:00',verifiedThrough:today};
 const fresh={lastSuccessAt:s,verifiedThrough:today};
 const attempt={startedAt:s,finishedAt:'2026-12-15T08:16:00+07:00',status:'updated',freshMatches:10,sourceFailures:0};
 const report={startedAt:s,finishedAt:'2026-12-15T08:15:30+07:00',freshMatches:10,sourceFailures:[],sourcePages:[{sourceDate:today,matches:10}]};
 const run=(status,age)=>({status,created_at:new Date(now-age*60000).toISOString()});
 assert.deepEqual(decision(old,fresh,attempt,report,[],now),{action:'dispatch',scope:'publish_only',reason:'newer_verified_saved_snapshot'});
 assert.equal(decision(old,null,null,null,[],now).scope,'hourly');
 assert.equal(validSaved(fresh,attempt,report,now+10*60000-1),true);
 assert.equal(validSaved(fresh,attempt,report,now+10*60000),false);
 for(const finishedAt of [null,'2026-12-15T08:14:59+07:00','2026-12-15T08:46:00+07:00','2026-12-15T08:16:00']){
   assert.equal(validSaved(fresh,{...attempt,finishedAt},report,now),false);
   assert.equal(decision(old,fresh,{...attempt,finishedAt},report,[],now).scope,'hourly');
 }
 assert.equal(validSaved(fresh,attempt,{...report,sourceFailures:null},now),false);
 for(const finishedAt of [null,'2026-12-15T08:14:59+07:00','2026-12-15T08:16:01+07:00','2026-12-15T08:15:30']){
   assert.equal(validSaved(fresh,attempt,{...report,finishedAt},now),false);
   assert.equal(decision(old,fresh,attempt,{...report,finishedAt},[],now).scope,'hourly');
 }
 for(const sourceFailures of [null,true,-1,1,'0']){
   assert.equal(validSaved(fresh,{...attempt,sourceFailures},report,now),false);
 }
 const partial={...report,sourceFailures:[{error:'source unavailable'}]};
 assert.equal(validSaved(fresh,attempt,partial,now),false);
 assert.equal(validSaved(fresh,{...attempt,sourceFailures:1},partial,now),true);
 assert.equal(decision(old,fresh,attempt,report,[],now+10*60000).scope,'hourly');
 assert.equal(decision(old,fresh,attempt,{...report,sourcePages:[]},[],now).scope,'hourly');
 const blocked=decision(old,fresh,attempt,report,[{...run('in_progress',90),id:123,event:'schedule'},{...run('queued',5),id:124,event:'push'}],now);
 assert.equal(blocked.reason,'hourly_run_already_active');
 assert.equal(blocked.oldestActiveAgeMinutes,90);
 assert.equal(blocked.blockingRuns[0].id,123);
 assert.equal(blocked.blockingRuns[1].status,'queued');
 assert.equal(blocked.warning,'active_hourly_run_older_than_60_minutes');
 assert.equal(decision(old,fresh,attempt,report,[run('queued',60)],now).warning,null);
 assert.equal(decision(old,fresh,attempt,report,[run('completed',59)],now).reason,'hourly_run_cooldown');
 assert.equal(decision(old,fresh,attempt,report,[run('completed',60)],now).scope,'publish_only');
 const gateOnly={...run('completed',5),event:'schedule',conclusion:'success',gateOnlyVerified:true};
 assert.equal(decision(old,fresh,attempt,report,[gateOnly],now).scope,'publish_only');
 assert.equal(decision(old,null,null,null,[gateOnly],now).scope,'hourly');
 for(const changed of [{event:'workflow_dispatch'},{conclusion:'cancelled'},{conclusion:null}]){
   assert.equal(decision(old,fresh,attempt,report,[{...gateOnly,...changed}],now).reason,'hourly_run_cooldown');
 }
 for(const event of ['push','schedule'])for(const conclusion of ['success','failure']){
   const completed={...run('completed',5),event,conclusion};
   assert.equal(decision(old,fresh,attempt,report,[completed],now).scope,'publish_only');
   assert.equal(decision(old,null,null,null,[completed],now).reason,'hourly_run_cooldown');
   assert.equal(decision(old,fresh,attempt,report,[completed,{...completed,event:'workflow_dispatch'}],now).reason,'hourly_run_cooldown');
 }
 assert.equal(decision(old,null,null,null,[{...gateOnly,gateOnlyVerified:false}],now).reason,'hourly_run_cooldown');
 assert.equal(decision(old,fresh,attempt,report,[gateOnly,run('in_progress',1)],now).reason,'hourly_run_already_active');
 assert.equal(decision(old,fresh,attempt,report,[gateOnly,run('completed',20)],now).reason,'hourly_run_cooldown');
 const unstarted={...run('completed',5),event:'push',conclusion:'cancelled',run_attempt:1,noJobsVerified:true};
 assert.equal(decision(old,null,null,null,[unstarted],now).scope,'hourly');
 assert.equal(decision(old,fresh,attempt,report,[unstarted],now).scope,'publish_only');
 for(const patch of [{noJobsVerified:false},{run_attempt:2},{event:'workflow_dispatch'},{event:'schedule'},{conclusion:'failure'}]){
   assert.equal(decision(old,null,null,null,[{...unstarted,...patch}],now).reason,'hourly_run_cooldown');
 }
 const jobs=[{name:'schedule_gate',status:'completed',conclusion:'success'},{name:'refresh',status:'completed',conclusion:'skipped'}];
 assert.equal(gateOnlyJobs(jobs),true);
 assert.equal(gateOnlyJobs([jobs[0]]),false);
 assert.equal(gateOnlyJobs([jobs[0],{...jobs[1],conclusion:'success'}]),false);
 assert.equal(gateOnlyJobs([...jobs,jobs[1]]),false);
 assert.equal(decision(old,fresh,attempt,report,null,now).reason,'workflow_status_unverified');
 assert.equal(decision(fresh,fresh,attempt,report,[],now).reason,'public_source_recent');
 assert.equal(decision(null,fresh,attempt,report,[],now).reason,'public_timestamp_unverified');
 assert.equal(decision({...old,lastSuccessAt:'2026-12-15T09:00:00+07:00'},fresh,attempt,report,[],now).reason,'public_timestamp_unverified');
 assert.equal(decision({...old,lastSuccessAt:'2026-12-15T07:45:00+07:00'},fresh,attempt,report,[],now).reason,'public_source_recent');
 assert.equal(decision(old,fresh,{...attempt,freshMatches:9},report,[],now).scope,'hourly');
 console.log('PASS recovery: fresh/stale, active run, separate publication/provider cooldowns, saved source chronology, failure counts and outage guards');
}
function read(p){try{return JSON.parse(fs.readFileSync(p,'utf8'))}catch{return null}}
function summary(result){
 result={site:ORIGIN,...result};
 console.log(JSON.stringify(result));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Tennis recovery decision\n\n'+JSON.stringify(result)+'\n');
}
async function main(){
 if(process.argv.includes('--self-test')){selfTest();return}
 if(!eligibleTrigger(process.env.GITHUB_EVENT_NAME,process.env.GITHUB_REF)){summary({action:'skip',reason:'authorized_main_monitor_trigger_only'});return}
 const repo=process.env.GITHUB_REPOSITORY,token=process.env.GH_TOKEN;
 if(repo!=='pirat038038-BOAT/rallybook'||!token)throw Error('Recovery credentials or repository identity unavailable');
 const opts={redirect:'error',signal:AbortSignal.timeout(25000)};
 let publicIndex;
 try{
   const response=await fetch(ORIGIN+'/api/data/daily/index.json?recovery_check='+Date.now(),{...opts,headers:{'Cache-Control':'no-cache','Accept':'application/json'}});
   if(!response.ok)throw Error('HTTP '+response.status);
   publicIndex=await response.json();
 }catch{summary({action:'skip',reason:'public_index_unreachable'});return}
 const url='https://api.github.com/repos/'+repo+'/actions/workflows/'+WORKFLOW;
 const headers={Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'};
 const response=await fetch(url+'/runs?branch=main&per_page=100',{...opts,signal:AbortSignal.timeout(25000),headers});
 if(!response.ok)throw Error('Cannot inspect hourly workflow runs: HTTP '+response.status);
 const payload=await response.json(),runs=payload.workflow_runs;
 const now=Date.now();
 // If the latest page cannot cover the cooldown window, do not dispatch.
 if(!Array.isArray(runs)||(runs.length===100&&runs.every(r=>stamp(r?.created_at)!==null&&now-stamp(r.created_at)<COOLDOWN))){
   summary({action:'skip',reason:'workflow_history_incomplete'});return;
 }
 // Inspect recent gate-only schedules and superseded push runs. Unknown evidence blocks.
 if(!runs.some(r=>r?.status!=='completed')){
   const candidates=runs.filter(r=>((r.event==='schedule'&&r.conclusion==='success')||(r.event==='push'&&r.conclusion==='cancelled'&&r.run_attempt===1))&&stamp(r.created_at)!==null&&now-stamp(r.created_at)<COOLDOWN);
   // Bound GitHub metadata queries as well as sports-provider usage.
   for(const run of candidates.slice(0,12)){
     if(!Number.isSafeInteger(run.id)||run.id<=0)continue;
     try{
       const jobs=await fetch('https://api.github.com/repos/'+repo+'/actions/runs/'+run.id+'/jobs?per_page=30',{...opts,signal:AbortSignal.timeout(12000),headers});
       if(jobs.ok){const data=await jobs.json();
         if(run.event==='schedule')run.gateOnlyVerified=data.total_count===2&&gateOnlyJobs(data.jobs);
         else run.noJobsVerified=data.total_count===0&&Array.isArray(data.jobs)&&data.jobs.length===0;
       }
     }catch{/* An unverified run still blocks recovery. */}
   }
 }
 const result=decision(publicIndex,read('dist/daily/index.json'),read('dist/daily/last-attempt.json'),read('dist/daily/reconciliation-report.json'),runs,Date.now());
 if(result.action!=='dispatch'){summary(result);return}
 const dispatched=await fetch(url+'/dispatches',{...opts,signal:AbortSignal.timeout(25000),method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{scope:result.scope}})});
 if(![200,204].includes(dispatched.status))throw Error('Hourly recovery dispatch failed: HTTP '+dispatched.status);
 summary({...result,accepted:true});
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
