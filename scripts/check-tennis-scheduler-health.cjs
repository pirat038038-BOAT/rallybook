// Read-only scheduler audit; distinguish schedule delivery from push/manual refresh.
'use strict';
const fs=require('node:fs');
const assert=require('node:assert/strict');
const WORKFLOWS=['hourly-tennis-data.yml','tennis-hourly-public-monitor.yml'];
const LIMIT=60*60000;
const stamp=x=>typeof x==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(x)&&Number.isFinite(Date.parse(x))?Date.parse(x):null;
function audit(runs,now){
 if(!Array.isArray(runs)||runs.some(r=>!r||r.event!=='schedule'||stamp(r.created_at)===null||stamp(r.created_at)>now))
   return {status:'unknown',reason:'unverified_schedule_history',lastScheduledAt:null,ageMinutes:null};
 const ordered=[...runs].sort((a,b)=>stamp(b.created_at)-stamp(a.created_at));
 const latest=ordered[0];
 if(!latest)return {status:'attention',reason:'no_scheduled_run_observed',lastScheduledAt:null,ageMinutes:null};
 const age=now-stamp(latest.created_at),recent=ordered.filter(r=>now-stamp(r.created_at)<=24*LIMIT);
 const gaps=recent.slice(1).map((r,i)=>(stamp(recent[i].created_at)-stamp(r.created_at))/60000);
 return {status:age>LIMIT?'attention':'recent',reason:age>LIMIT?'schedule_gap_over_60_minutes':'recent_schedule_trigger',
   lastScheduledAt:latest.created_at,ageMinutes:Math.round(age/600)/100,lastRunId:latest.id??null,
   lastRunStatus:latest.status??null,lastRunConclusion:latest.conclusion??null,
   observedScheduledRuns24h:recent.length,maxObservedGapMinutes24h:gaps.length?Math.round(Math.max(...gaps)*100)/100:null};
}
// Audit all trigger types separately from the schedule-only delivery audit.
function performance24h(payload,now){
 const start=now-24*LIMIT;
 const unknown=reason=>({status:'unknown',reason,windowHours:24});
 if(!payload||!Array.isArray(payload.workflow_runs)||!Number.isSafeInteger(payload.total_count)||payload.total_count<0)return unknown('invalid_history');
 const rows=payload.workflow_runs;
 if(rows.length>payload.total_count||rows.some(r=>!r||!Number.isSafeInteger(r.id)||stamp(r.created_at)===null||stamp(r.created_at)>now||typeof r.status!=='string'||typeof r.event!=='string')||new Set(rows.map(r=>r.id)).size!==rows.length)return unknown('invalid_run_evidence');
 const counts={observed:0,active:0,success:0,failure:0,cancelled:0,skipped:0,otherCompleted:0};
 const triggers={schedule:0,push:0,workflow_dispatch:0,other:0};
 for(const r of rows){
   if(stamp(r.created_at)<start)continue;
   counts.observed++;
   const key=Object.hasOwn(triggers,r.event)?r.event:'other';triggers[key]++;
   if(r.status!=='completed')counts.active++;
   else if(['success','failure','cancelled','skipped'].includes(r.conclusion))counts[r.conclusion]++;
   else counts.otherCompleted++;
 }
 const complete=rows.length===payload.total_count;
 const concluded=counts.observed-counts.active;
 return {status:complete?'complete':'partial',reason:complete?'all_returned_runs_observed':'history_page_truncated',
   windowHours:24,counts,triggers,observedCompletedSuccessPct:concluded?Math.round(10000*counts.success/concluded)/100:null,
   publicationVerified:false};
}
function selfTest(){
 const now=Date.parse('2026-12-15T02:00:00Z');
 const run=(minutes,more={})=>({id:1,event:'schedule',created_at:new Date(now-minutes*60000).toISOString(),status:'completed',conclusion:'success',...more});
 assert.equal(audit([run(60)],now).status,'recent');
 assert.equal(audit([run(60)],now+1).status,'attention');
 assert.equal(audit([],now).reason,'no_scheduled_run_observed');
 assert.equal(audit(null,now).status,'unknown');
 assert.equal(audit([run(-1)],now).status,'unknown');
 assert.equal(audit([run(5,{event:'push'})],now).status,'unknown');
 assert.equal(audit([run(55),run(5),run(125)],now).maxObservedGapMinutes24h,70);
 assert.equal(audit([run(5),run(1500)],now).observedScheduledRuns24h,1);
 assert.equal(audit([run(5,{conclusion:'failure'})],now).lastRunConclusion,'failure');
 const records=[run(5,{id:1,event:'push',conclusion:'cancelled'}),run(10,{id:2,event:'workflow_dispatch',conclusion:'failure'}),run(15,{id:3}),run(20,{id:4,status:'queued',conclusion:null})];
 const full=performance24h({total_count:4,workflow_runs:records},now);
 assert.equal(full.status,'complete');
 assert.deepEqual(full.counts,{observed:4,active:1,success:1,failure:1,cancelled:1,skipped:0,otherCompleted:0});
 assert.equal(full.observedCompletedSuccessPct,33.33);
 assert.equal(full.publicationVerified,false);
 assert.equal(performance24h({total_count:99,workflow_runs:records},now).status,'partial');
 assert.equal(performance24h({total_count:2,workflow_runs:[records[0],records[0]]},now).status,'unknown');
 assert.equal(performance24h({total_count:0,workflow_runs:[]},now).observedCompletedSuccessPct,null);
 assert.equal(performance24h({total_count:1,workflow_runs:[run(1441)]},now).counts.observed,0);
 assert.equal(performance24h({total_count:1,workflow_runs:[run(-1)]},now).status,'unknown');
 console.log('PASS: scheduler delivery audit, 60-minute boundary, missing history, trigger identity, observed gaps and 24h run outcomes');
}
async function main(){
 if(process.argv.includes('--self-test')){selfTest();return}
 const repo=process.env.GITHUB_REPOSITORY,token=process.env.GH_TOKEN;
 if(repo!=='pirat038038-BOAT/rallybook'||!token)throw Error('Repository identity or read token unavailable');
 const results={},performance={};
 const checkedAt=Date.now();
 const since=new Date(checkedAt-24*LIMIT).toISOString();
 for(const name of WORKFLOWS){
   try{
     const response=await fetch('https://api.github.com/repos/'+repo+'/actions/workflows/'+name+'/runs?event=schedule&branch=main&per_page=100',{
       headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},
       redirect:'error',signal:AbortSignal.timeout(20000)});
     if(!response.ok)throw Error('HTTP '+response.status);
     const payload=await response.json();
     results[name]=audit(payload.workflow_runs,Date.now());
   }catch(e){results[name]={status:'unknown',reason:'schedule_read_failed',error:String(e.message).slice(0,160)}}
 }
 // One bounded metadata request per workflow. Never dispatch or write data.
 for(const name of WORKFLOWS){
   try{
     const response=await fetch('https://api.github.com/repos/'+repo+'/actions/workflows/'+name+'/runs?branch=main&per_page=100&created='+encodeURIComponent('>='+since),{
       headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},
       redirect:'error',signal:AbortSignal.timeout(20000)});
     if(!response.ok)throw Error('HTTP '+response.status);
     performance[name]=performance24h(await response.json(),Date.now());
   }catch(e){performance[name]={status:'unknown',reason:'run_history_read_failed'}}
 }
 console.log(JSON.stringify({checkedAt:new Date(checkedAt).toISOString(),workflows:results,performance24h:performance},null,2));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'\n## Scheduler delivery audit (not provider freshness)\n\n| Workflow | Status | Last scheduled trigger | Age (min) | Observed runs (24h) | Max observed gap (min) |\n|---|---|---|---:|---:|---:|\n'+
   Object.entries(results).map(([name,r])=>'| '+name+' | '+r.status+' | '+(r.lastScheduledAt??'unknown')+' | '+(r.ageMinutes??'unknown')+' | '+(r.observedScheduledRuns24h??'unknown')+' | '+(r.maxObservedGapMinutes24h??'unknown')+' |').join('\n')+
   '\n\nPush/manual success is not evidence of scheduled delivery. This audit itself cannot run when GitHub delivers no triggers.\n');
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'\n## Last 24h workflow outcomes (observed runs only)\n\n| Workflow | History | Observed | Active | Success | Failure | Cancelled | Skipped | Other | Success / completed |\n|---|---|---:|---:|---:|---:|---:|---:|---:|---:|\n'+
   Object.entries(performance).map(([name,r])=>[name,r.status,r.counts?.observed,r.counts?.active,r.counts?.success,r.counts?.failure,r.counts?.cancelled,r.counts?.skipped,r.counts?.otherCompleted,r.observedCompletedSuccessPct==null?null:r.observedCompletedSuccessPct+'%'].map(x=>x??'unknown').join(' | ')).map(row=>'| '+row+' |').join('\n')+
   '\n\nPartial history must not be read as a complete 24-hour count. Workflow success can be a gate-only skip, not verified publication.\n');
 for(const [name,r] of Object.entries(results))if(r.status!=='recent')console.warn('::warning::'+name+': '+r.reason);
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
