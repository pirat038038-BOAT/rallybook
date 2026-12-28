import assert from 'node:assert/strict';
import worker,{assetPath,freshnessStatus} from '../worker/independent.mjs';
const origin='https://rallybook-sports.test.workers.dev',commit='a'.repeat(40);
const env={ASSETS:{fetch:async req=>{const p=new URL(req.url).pathname;if(p==='/release-status.json')return Response.json({engine:'github-actions',commit,sourceUpdatedAt:'2026-11-27T00:00:00Z'});return new Response(req.method==='HEAD'?null:p,{status:p==='/missing.html'?404:200})}}};
const call=(p,method='GET')=>worker.fetch(new Request(origin+p,{method}),env);
assert.equal(assetPath('/'),'/index.html');assert.equal(assetPath('/season-2025/'),'/season-2025/index.html');assert.equal(assetPath('/sports'),'/sports.html');
for(const p of ['/../secret.json','/.env.json','/api/a.json','/server/a.js','/a/%2e%2e/b.json','/x%5cy.json','//x.json'])assert.equal(assetPath(p),null);
assert.equal(await (await call('/api/data/daily/index.json?x=1')).text(),'/daily/index.json');
assert.equal((await call('/api/data/daily/dates/2026-11-27.json.gz')).headers.get('content-type'),'application/gzip');
assert.equal((await call('/sports?sport=football')).headers.get('location'),origin+'/sports-center.html?sport=FB#day');
assert.equal((await call('/missing')).status,404);assert.equal((await call('/api/updates/start','POST')).status,405);assert.equal((await call('/api/updates/manifest')).status,404);
const status=await (await call('/api/updates/status')).json();assert.equal(status.commit,commit);assert.equal(status.workRequired,false);assert.equal(status.status,'served');assert.equal(await (await call('/api/updates/status','HEAD')).text(),'');
console.log('PASS independent read-only routes, gzip, release identity, missing files and path protection.');

const now=Date.parse('2026-12-17T05:00:00Z');
const fresh={checkedAt:'2026-12-17T04:00:00Z',state:'recent_check_with_ok_source',matches:8,sourceVerified:true};
const report={sportFreshnessDate:'2026-12-17',sportFreshness:{
 football:fresh,basketball:{...fresh,checkedAt:'2026-12-17T03:59:59Z'},
 volleyball:{...fresh,checkedAt:'2026-12-17T05:00:01Z'},
 tennis:{...fresh,state:'recent_success_timestamp'}
}};
const health=freshnessStatus(report,now);
assert.equal(health.sportFreshness.football.stale,false);
assert.equal(health.sportFreshness.basketball.state,'stale');
assert.equal(health.sportFreshness.volleyball.state,'unverified');
assert.equal(health.sportFreshness.badminton.state,'missing');
assert.equal(health.sportFreshness.tennis.stale,false);
assert.equal(health.stale,true);
assert.equal(freshnessStatus(report,Date.parse('2026-12-17T17:00:00Z')).sportFreshness.football.state,'missing');
console.log('PASS independent per-sport freshness, 60-minute cutoff and Bangkok rollover.');

const {withLiveTennis,rows}= (await import('../dist/sports-home-dashboard.js')).default;
const live={provider:'LiveTennisAPI',date:'2026-12-17',matches:6,tournaments:3,checkedAt:new Date(now-60000).toISOString(),path:'live-tennis-daily/tennis/2026-12-17.json.gz'};
const legacy={dates:{'2026-12-16':{matches:100}}};
const combined=withLiveTennis(legacy,{tennisLiveSupplement:live},now);
const trow=rows({tennis:combined},live.date,now).find(r=>r.id==='tennis');
assert.deepEqual([trow.matches,trow.tournaments,trow.state,trow.stale],[6,3,'partial',false]);
assert.equal(legacy.dates[live.date],undefined);
assert.equal(withLiveTennis(combined,{tennisLiveSupplement:{...live,matches:77,checkedAt:new Date(now-80000).toISOString()}},now),combined);
assert.equal(withLiveTennis(legacy,{tennisLiveNextDaySupplement:{...live,date:'2026-12-18'}},now),legacy);
assert.equal(withLiveTennis(legacy,{tennisLiveSupplement:{...live,checkedAt:new Date(now+30000).toISOString()}},now),legacy);
console.log('PASS LiveTennisAPI dashboard counts, partial scope, date binding and archive preservation');

// Verify the same packaged assets through both legacy and /api/data routes.
await import('./check-set-archive.mjs')

for (const sport of 'FB TN BB VB BD BV BS IH AF TT FS SN CH MMA BOX MT HB RG CR'.split(' ')){
 for(const hub of ['overview','timeline','seasons','athletes','duel','odds','world','tracked','watch','calendar','results','live','pending','fixtures']){
  const res=await call('/sports-center.html?sport='+sport+'&hub='+hub)
  assert.equal(await res.text(),'/center/program.html',sport+' '+hub)
 }
}
console.log('PASS all 266 center entry points')
await import('./check-center-freshness.mjs')
