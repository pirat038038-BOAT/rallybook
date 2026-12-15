// Bounded recovery of stale published tennis Daily data via the existing hourly workflow.
// Never calls sports providers directly or modifies data.
'use strict';
const fs=require('node:fs');
const assert=require('node:assert/strict');
const ORIGIN='https://rallybook-wta-th.primebead25.chatgpt.site';
const WORKFLOW='hourly-tennis-data.yml';
const COOLDOWN=60*60000;
const day=now=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?Date.parse(v):null;
function validSaved(index,attempt,report,now){
 const s=index?.lastSuccessAt,t=stamp(s),today=day(now);
 return t!==null&&t<=now&&now-t<45*60000&&day(t)===today&&index?.verifiedThrough===today&&
   attempt?.startedAt===s&&attempt?.status==='updated'&&report?.startedAt===s&&
   Number.isSafeInteger(report?.freshMatches)&&report.freshMatches>0&&attempt?.freshMatches===report.freshMatches&&
   Array.isArray(report.sourcePages)&&report.sourcePages.some(p=>p?.sourceDate===today&&!p.error&&Number.isSafeInteger(p.matches)&&p.matches>0);
}
function decision(publicIndex,index,attempt,report,runs,now){
 // Fail closed for network failures or malformed public evidence; do not interpret outage as stale collection.
 const t=stamp(publicIndex?.lastSuccessAt);
 if(t===null||t>now)return {action:'skip',reason:'public_timestamp_unverified'};
 if(now-t<=60*60000&&publicIndex?.verifiedThrough===day(now)&&day(t)===day(now))
   return {action:'skip',reason:'public_source_recent'};
 if(!Array.isArray(runs)||runs.some(r=>!r||typeof r.status!=='string'||stamp(r.created_at)===null))
   return {action:'skip',reason:'workflow_status_unverified'};
 if(runs.some(r=>r.status!=='completed'))return {action:'skip',reason:'hourly_run_already_active'};
 if(runs.some(r=>now-stamp(r.created_at)<COOLDOWN))return {action:'skip',reason:'hourly_run_cooldown'};
 if(validSaved(index,attempt,report,now)&&stamp(index.lastSuccessAt)>t)
   return {action:'dispatch',scope:'publish_only',reason:'newer_verified_saved_snapshot'};
 return {action:'dispatch',scope:'hourly',reason:'stale_public_source'};
}
function selfTest(){
 const now=Date.parse('2026-12-15T08:45:00+07:00'),today=day(now),s='2026-12-15T08:15:00+07:00';
 const old={lastSuccessAt:'2026-12-15T07:30:00+07:00',verifiedThrough:today};
 const fresh={lastSuccessAt:s,verifiedThrough:today};
 const attempt={startedAt:s,status:'updated',freshMatches:10};
 const report={startedAt:s,freshMatches:10,sourcePages:[{sourceDate:today,matches:10}]};
 const run=(status,age)=>({status,created_at:new Date(now-age*60000).toISOString()});
 assert.deepEqual(decision(old,fresh,attempt,report,[],now),{action:'dispatch',scope:'publish_only',reason:'newer_verified_saved_snapshot'});
 assert.equal(decision(old,null,null,null,[],now).scope,'hourly');
 assert.equal(decision(old,fresh,attempt,{...report,sourcePages:[]},[],now).scope,'hourly');
 assert.equal(decision(old,fresh,attempt,report,[run('in_progress',90)],now).reason,'hourly_run_already_active');
 assert.equal(decision(old,fresh,attempt,report,[run('completed',59)],now).reason,'hourly_run_cooldown');
 assert.equal(decision(old,fresh,attempt,report,[run('completed',60)],now).scope,'publish_only');
 assert.equal(decision(old,fresh,attempt,report,null,now).reason,'workflow_status_unverified');
 assert.equal(decision(fresh,fresh,attempt,report,[],now).reason,'public_source_recent');
 assert.equal(decision(null,fresh,attempt,report,[],now).reason,'public_timestamp_unverified');
 assert.equal(decision({...old,lastSuccessAt:'2026-12-15T09:00:00+07:00'},fresh,attempt,report,[],now).reason,'public_timestamp_unverified');
 assert.equal(decision({...old,lastSuccessAt:'2026-12-15T07:45:00+07:00'},fresh,attempt,report,[],now).reason,'public_source_recent');
 assert.equal(decision(old,fresh,{...attempt,freshMatches:9},report,[],now).scope,'hourly');
 console.log('PASS recovery: fresh/stale, active run, cooldown, saved source and outage guards');
}
function read(p){try{return JSON.parse(fs.readFileSync(p,'utf8'))}catch{return null}}
function summary(result){
 console.log(JSON.stringify(result));
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Tennis recovery decision\n\n'+JSON.stringify(result)+'\n');
}
async function main(){
 if(process.argv.includes('--self-test')){selfTest();return}
 if(process.env.GITHUB_EVENT_NAME!=='schedule'||process.env.GITHUB_REF!=='refs/heads/main'){summary({action:'skip',reason:'schedule_main_only'});return}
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
 const response=await fetch(url+'/runs?branch=main&per_page=30',{...opts,signal:AbortSignal.timeout(25000),headers});
 if(!response.ok)throw Error('Cannot inspect hourly workflow runs: HTTP '+response.status);
 const runs=(await response.json()).workflow_runs;
 const result=decision(publicIndex,read('dist/daily/index.json'),read('dist/daily/last-attempt.json'),read('dist/daily/reconciliation-report.json'),runs,Date.now());
 if(result.action!=='dispatch'){summary(result);return}
 const dispatched=await fetch(url+'/dispatches',{...opts,signal:AbortSignal.timeout(25000),method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{scope:result.scope}})});
 if(dispatched.status!==204)throw Error('Hourly recovery dispatch failed: HTTP '+dispatched.status);
 summary({...result,accepted:true});
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
