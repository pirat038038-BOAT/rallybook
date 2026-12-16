import assert from 'node:assert/strict';
import worker,{assetPath} from '../worker/independent.mjs';
const origin='https://rallybook-sports.test.workers.dev',commit='a'.repeat(40);
const env={ASSETS:{fetch:async req=>{const p=new URL(req.url).pathname;if(p==='/release-status.json')return Response.json({engine:'github-actions',commit,sourceUpdatedAt:'2026-11-27T00:00:00Z'});return new Response(req.method==='HEAD'?null:p,{status:p==='/missing.html'?404:200})}}};
const call=(p,method='GET')=>worker.fetch(new Request(origin+p,{method}),env);
assert.equal(assetPath('/'),'/index.html');assert.equal(assetPath('/season-2025/'),'/season-2025/index.html');assert.equal(assetPath('/sports'),'/sports.html');
for(const p of ['/../secret.json','/.env.json','/api/a.json','/server/a.js','/a/%2e%2e/b.json','/x%5cy.json','//x.json'])assert.equal(assetPath(p),null);
assert.equal(await (await call('/api/data/daily/index.json?x=1')).text(),'/daily/index.json');
assert.equal((await call('/api/data/daily/dates/2026-11-27.json.gz')).headers.get('content-type'),'application/gzip');
assert.equal(await (await call('/sports?sport=football')).text(),'/sports.html');
assert.equal((await call('/missing')).status,404);assert.equal((await call('/api/updates/start','POST')).status,405);assert.equal((await call('/api/updates/manifest')).status,404);
const status=await (await call('/api/updates/status')).json();assert.equal(status.commit,commit);assert.equal(status.workRequired,false);assert.equal(status.status,'served');assert.equal(await (await call('/api/updates/status','HEAD')).text(),'');
// Basketball Center must resolve consistently through the Worker and data alias.
for(const asset of ['basketball-center.html','basketball-center.js']){
 assert.equal(assetPath('/'+asset),'/'+asset);
 for(const prefix of ['/','/api/data/']){
  const response=await call(prefix+asset+'?release=123');
  assert.equal(response.status,200);
  assert.equal(await response.text(),'/'+asset);
  assert.equal((await call(prefix+asset,'HEAD')).status,200);
 }
}
assert.equal(assetPath('/basketball-center'),'/basketball-center.html');
assert.equal(await (await call('/basketball-center')).text(),'/basketball-center.html');
console.log('PASS independent read-only routes, gzip, release identity, missing files and path protection.');
