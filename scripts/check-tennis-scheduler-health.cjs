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
 console.log('PASS: scheduler delivery audit, 60-minute boundary, missing history, trigger identity and observed gaps');
}
async function main(){
 if(process.argv.includes('--self-test')){selfTest();return}
 const repo=process.env.GITHUB_REPOSITORY,token=process.env.GH_TOKEN;
 if(repo!=='pirat038038-BOAT/rallybook'||!token)throw Error('Repository identity or read token unavailable');
 const results={};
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
 console.log(JSON.stringify({checkedAt:new Date().toISOString(),workflows:results},null,2));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'\n## Scheduler delivery audit (not provider freshness)\n\n| Workflow | Status | Last scheduled trigger | Age (min) | Observed runs (24h) | Max observed gap (min) |\n|---|---|---|---:|---:|---:|\n'+
   Object.entries(results).map(([name,r])=>'| '+name+' | '+r.status+' | '+(r.lastScheduledAt??'unknown')+' | '+(r.ageMinutes??'unknown')+' | '+(r.observedScheduledRuns24h??'unknown')+' | '+(r.maxObservedGapMinutes24h??'unknown')+' |').join('\n')+
   '\n\nPush/manual success is not evidence of scheduled delivery. This audit itself cannot run when GitHub delivers no triggers.\n');
 for(const [name,r] of Object.entries(results))if(r.status!=='recent')console.warn('::warning::'+name+': '+r.reason);
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
