import test from 'node:test';
import assert from 'node:assert/strict';
import worker, {heartbeat} from '../worker/tennis-heartbeat.mjs';

const now = Date.parse('2026-12-17T14:03:00Z');
const token = {GITHUB_TENNIS_ACTIONS_TOKEN: 'fixture-only'};
const origin = 'https://rallybook-sports.pirat038038.workers.dev';
const sidecar = (date, stamp) => ({provider: 'LiveTennisAPI', date, checkedAt: stamp,
  path: 'live-tennis-daily/tennis/' + date + '.json.gz', scope: {endpoint:'/fixtures'}, matches: 1});
const release = (today, tomorrow) => ({status:'served', engine:'github-actions',
  repository:'pirat038038-BOAT/rallybook', branch:'main', site:origin, commit:'a'.repeat(40),
  buildCreatedAt:'2026-12-17T14:02:55Z', tennisLiveSupplement:today, tennisLiveNextDaySupplement:tomorrow});
function setup(opts={}) {
  const calls = [];
  const stale = sidecar('2026-12-17','2026-12-17T12:48:17Z');
  const fresh = sidecar('2026-12-17','2026-12-17T13:40:00Z');
  async function fetcher(url, request) {
    calls.push({url,request});
    if (url === origin + '/api/updates/status') {
      assert.equal(request.headers.Authorization,undefined);
      if (opts.siteResponse) return opts.siteResponse();
      const data = opts.side ? opts.side(url, calls.length) : release(opts.fresh ? fresh : stale);
      return Response.json(data);
    }
    assert.equal(new URL(url).host,'api.github.com');
    assert.equal(request.headers.Authorization,'Bearer fixture-only');
    assert.equal(request.redirect,'error');
    if (url.includes('/runs?')) return Response.json({workflow_runs:opts.runs??[]},{status:opts.historyStatus??200});
    assert(url.endsWith('/live-tennis-free.yml/dispatches'));
    assert.equal(request.method,'POST');
    assert.deepEqual(JSON.parse(request.body),{ref:'main',inputs:{confirm_free_request:true,sample_history:false}});
    if (opts.timeout) throw new Error('timeout');
    return new Response(null,{status:opts.dispatchStatus??204});
  }
  return {calls,fetcher};
}

test('fresh or missing secret never talks to the GitHub API',async()=>{
  for(const [opts,env,result] of [[{fresh:true},token,'fresh'],[{}, {},'stale_observe_only']]) {
    const {calls,fetcher}=setup(opts);
    assert.equal(await heartbeat(env,{now,fetcher}),result);
    assert.equal(calls.length,1);
  }
});
test('old data wakes only the fixed quota-gated workflow, once',async()=>{
  for(const [opts,result] of [[{},'dispatch_accepted'],[{dispatchStatus:403},'github_dispatch_http_403'],[{timeout:true},'github_check_or_dispatch_unverified']]) {
    const {calls,fetcher}=setup(opts);
    assert.equal(await heartbeat(token,{now,fetcher}),result);
    assert.equal(calls.length,4);
  }
});
test('an active or recently finished run prevents dispatch',async()=>{
  const row={head_branch:'main',event:'workflow_dispatch',status:'completed',created_at:'2026-12-17T13:15:00Z',updated_at:'2026-12-17T13:59:00Z'};
  for(const [opts,result] of [[{runs:[row]},'cooldown'],[{runs:[{...row,status:'queued'}]},'collector_active'],
                              [{runs:[{...row,head_branch:'untrusted'}]},'github_check_or_dispatch_unverified'],
                              [{historyStatus:403},'github_history_unavailable']]) {
    const {calls,fetcher}=setup(opts);
    assert.equal(await heartbeat(token,{now,fetcher}),result);
    assert.equal(calls.length,2);
  }
  const skippedFallback=setup({runs:[{...row,event:'workflow_run'}]});
  assert.equal(await heartbeat(token,{now,fetcher:skippedFallback.fetcher}),'dispatch_accepted');
});
test('invalid, future, and fully missing public data fail closed',async()=>{
  for (const side of [()=>null, ()=>release(),
      ()=>release({...sidecar('2026-12-17','2026-12-17T12:00:00Z'),provider:'other'}),
      ()=>release(sidecar('2026-12-17','2026-12-17T15:00:00Z')),
      ()=>({...release(sidecar('2026-12-17','2026-12-17T12:00:00Z')), repository:'other/repo'})]) {
    const {calls,fetcher}=setup({side});
    assert.match(await heartbeat(token,{now,fetcher}),/^public_data_unverified:/);
    assert(calls.every(c=>c.url === origin + '/api/updates/status'));
  }
});
test('recheck avoids a duplicate; Bangkok rollover tolerates missing today with verified yesterday',async()=>{
  const {calls,fetcher}=setup({side:(_,n)=>release(sidecar('2026-12-17',n===1?'2026-12-17T12:48:17Z':'2026-12-17T13:59:00Z'))});
  assert.equal(await heartbeat(token,{now,fetcher}),'fresh_after_recheck');
  assert.equal(calls.length,3);
  const prior=sidecar('2026-12-17','2026-12-17T16:30:00Z');
  const next=sidecar('2026-12-18','2026-12-17T16:30:00Z');
  for(const tr of [release(prior),release(prior,next)]) {
    const roll=setup({side:()=>tr});
    assert.equal(await heartbeat(token,{now:Date.parse('2026-12-17T17:03:00Z'),fetcher:roll.fetcher}),'dispatch_accepted');
  }
  assert.equal(await worker.fetch().status,404);
});

test('the internal binding reads both stale checks; GitHub remains an external request', async()=>{
 const {fetcher,calls}=setup();
 const inside=[];
 const mock={fetch(req){inside.push(req.url);return fetcher(req.url,{headers:{},redirect:'error'});}};
 const outside=[];
 const external=(url,init)=>{outside.push(url);return fetcher(url,init);};
 assert.equal(await heartbeat({...token,RALLYBOOK_SITE:mock},{now,fetcher:external}),'dispatch_accepted');
 assert.equal(inside.length,2);
 assert(inside.every(u=>u === origin + '/api/updates/status'));
 assert.equal(outside.length,2);
 assert(outside.every(u=>u.includes('api.github.com/')));
 assert.equal(calls.length,4);
});
test('a failed binding stays closed and emits a safe reason instead of fallback requests',async()=>{
 let outside=0;
 let f={fetch:async()=>new Response('body unavailable',{status:502})};
 assert.equal(await heartbeat({...token,RALLYBOOK_SITE:f},{now,fetcher:async()=>{outside++;return new Response();}}),'public_data_unverified:release_http');
 assert.equal(outside,0);
});

test('binding rejection, non-JSON, or malformed release fail closed with distinct diagnostics',async()=>{
 for (const [binding,suffix] of [
  [{fetch:async()=>{throw new Error('internal message must not be logged');}},'site_binding_fetch_failed'],
  [{fetch:async()=>new Response('<html>')},'release_content_type'],
  [{fetch:async()=>new Response('{',{headers:{'content-type':'application/json; charset=utf-8'}})},'release_json_invalid']
 ]) {
  const external=()=>assert.fail('must not contact GitHub');
  assert.equal(await heartbeat({...token,RALLYBOOK_SITE:binding},{now,fetcher:external}),'public_data_unverified:'+suffix);
 }
});
