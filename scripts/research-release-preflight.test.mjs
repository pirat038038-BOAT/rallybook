import test from 'node:test';
import assert from 'node:assert/strict';
import {evaluate,compareVersions,run} from './research-release-preflight.mjs';
const dbId='11111111-1111-4111-8111-111111111111',active='22222222-2222-4222-8222-222222222222',candidate='33333333-3333-4333-8333-333333333333';
const login={status:302,location:'https://dawn-star-d2ce.cloudflareaccess.com/cdn-cgi/access/login/test'};
function fixture(){return {dbId,version:{id:active,resources:{script_runtime:{compatibility_date:'2026-12-09'},bindings:[...['RESEARCH_API_ENABLED','RESEARCH_CONSOLE_ENABLED','RESEARCH_BACKUP_ENABLED','RESEARCH_INTEGRITY_AUDIT_ENABLED'].map(name=>({name,type:'plain_text',text:'1'})),{name:'RESEARCH_DB',type:'d1',database_id:dbId},{name:'RESEARCH_BACKUP_BUCKET',type:'r2_bucket',bucket_name:'rallybook-research-backups'},{name:'RESEARCH_API_TOKEN',type:'secret_text'}]}},subdomain:{enabled:true,previews_enabled:false},schedules:{schedules:[{cron:'15 20 * * *'},{cron:'45 20 * * *'}]},access:{console:{...login},api:{...login}}}}
const ok=c=>c.every(x=>x.ok);
for(const [name,change,expected] of [
 ['correct baseline',()=>{},true],
 ['API disabled',f=>f.version.resources.bindings[0].text='0',false],
 ['missing D1',f=>f.version.resources.bindings.splice(4,1),false],
 ['wrong R2',f=>f.version.resources.bindings[5].bucket_name='wrong',false],
 ['plaintext token',f=>f.version.resources.bindings[6].type='plain_text',false],
 ['preview exposed',f=>f.subdomain.previews_enabled=true,false],
 ['production disabled',f=>f.subdomain.enabled=false,false],
 ['missing cron',f=>f.schedules.schedules.pop(),false],
 ['extra cron',f=>f.schedules.schedules.push({cron:'* * * * *'}),false],
 ['anonymous console success',f=>f.access.console.status=200,false],
 ['anonymous API success',f=>f.access.api.status=200,false],
 ['wrong login domain',f=>f.access.console.location='https://dawn-star-d2ce.cloudflareaccess.com.evil.test/cdn-cgi/access/login/test',false],
 ['duplicate binding',f=>f.version.resources.bindings.push(f.version.resources.bindings[0]),false],
 ['invalid binding shape',f=>f.version.resources.bindings.push(null),false]
])test(name,()=>{const f=fixture();change(f);assert.equal(ok(evaluate(f)),expected)});
for(const [name,change,expected] of [
 ['identical settings despite binding order',v=>v.resources.bindings.reverse(),true],
 ['candidate flag drift',v=>v.resources.bindings[0].text='0',false],
 ['candidate removes secret',v=>v.resources.bindings.pop(),false],
 ['candidate changes database',v=>v.resources.bindings[4].database_id=candidate,false],
 ['candidate adds binding',v=>v.resources.bindings.push({name:'UNEXPECTED',type:'plain_text',text:'1'}),false],
 ['candidate runtime drift',v=>v.resources.script_runtime.compatibility_date='2026-01-01',false],
 ['candidate missing runtime',v=>delete v.resources.script_runtime,false]
])test(name,()=>{const f=fixture();const next=structuredClone(f.version);next.id=candidate;change(next);assert.equal(ok(compareVersions(f.version,next)),expected)});
const env={CLOUDFLARE_ACCOUNT_ID:'a'.repeat(32),CLOUDFLARE_API_TOKEN:'synthetic-test-token',RESEARCH_D1_DATABASE_ID:dbId};
function mock({race=false,routeRace=false,split=false,candidateDrift=false}={}){
 const f=fixture();let reads=0,routes=0;return async(url,opts)=>{
  assert.equal(opts.method,'GET');
  if(url.startsWith('https://api.cloudflare.com/')){
   assert.equal(opts.redirect,'error');assert.equal(opts.headers.Authorization,'Bearer '+env.CLOUDFLARE_API_TOKEN);
   let result;if(url.endsWith('/deployments')){reads++;result={deployments:[{versions:split?[{percentage:50,version_id:active},{percentage:50,version_id:candidate}]:[{percentage:100,version_id:race&&reads>1?candidate:active}]}]}}
   else if(url.endsWith('/versions/'+active))result=f.version;
   else if(url.endsWith('/versions/'+candidate)){result=structuredClone(f.version);result.id=candidate;if(candidateDrift)result.resources.bindings[0].text='0'}
   else if(url.endsWith('/subdomain')){routes++;result={...f.subdomain,enabled:!(routeRace&&routes>1)}}
   else if(url.endsWith('/schedules'))result=f.schedules;else throw Error('unexpected API path');
   return Response.json({success:true,result});
  }
  assert.ok(url.startsWith('https://rallybook-research-workspace.pirat038038.workers.dev/'));assert.equal(opts.headers,undefined);assert.equal(opts.redirect,'manual');assert.equal(opts.credentials,'omit');
  return new Response(null,{status:302,headers:{location:login.location}});
 };
}
test('baseline network guard uses GET only and never returns credentials',async()=>{const r=await run(env,mock());assert.equal(r.ok,true);assert.ok(!JSON.stringify(r).includes(env.CLOUDFLARE_API_TOKEN))});
test('candidate matching settings pass',async()=>assert.equal((await run({...env,RESEARCH_CANDIDATE_VERSION_ID:candidate},mock())).ok,true));
test('candidate drift blocks',async()=>assert.equal((await run({...env,RESEARCH_CANDIDATE_VERSION_ID:candidate},mock({candidateDrift:true}))).ok,false));
test('concurrent deployment blocks',async()=>assert.equal((await run(env,mock({race:true}))).ok,false));
test('concurrent route changes block',async()=>assert.equal((await run(env,mock({routeRace:true}))).ok,false));
test('split traffic rejected',async()=>await assert.rejects(run(env,mock({split:true})),/Single active/));
test('invalid configuration fails before requests',async()=>await assert.rejects(run({},()=>{throw Error('unexpected request')}),/Invalid configuration/));
