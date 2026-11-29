import assert from 'node:assert/strict';
import worker,{validPath} from '../worker/index.mjs';
import {webcrypto} from 'node:crypto';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
const origin='https://rallybook-wta-th.primebead25.chatgpt.site';
const pair=await crypto.subtle.generateKey({name:'RSASSA-PKCS1-v1_5',modulusLength:2048,publicExponent:new Uint8Array([1,0,1]),hash:'SHA-256'},true,['sign','verify']);
const jwk={...await crypto.subtle.exportKey('jwk',pair.publicKey),kid:'test'};
globalThis.fetch=async u=>{assert.equal(String(u),'https://token.actions.githubusercontent.com/.well-known/jwks');return Response.json({keys:[jwk]});};
const encode=o=>Buffer.from(JSON.stringify(o)).toString('base64url');
async function token(extra={}) {const now=Math.floor(Date.now()/1000),h=encode({alg:'RS256',kid:'test'}),p=encode({iss:'https://token.actions.githubusercontent.com',aud:origin,repository:'pirat038038-BOAT/rallybook',repository_id:'1447144751',repository_owner_id:'352953036',ref:'refs/heads/main',workflow_ref:'pirat038038-BOAT/rallybook/.github/workflows/hourly-tennis-data.yml@refs/heads/main',event_name:'workflow_dispatch',run_id:'100',run_attempt:'1',exp:now+300,nbf:now-1,iat:now,...extra});return h+'.'+p+'.'+Buffer.from(await crypto.subtle.sign('RSASSA-PKCS1-v1_5',pair.privateKey,Buffer.from(h+'.'+p))).toString('base64url');}
class Bucket {constructor(){this.map=new Map();this.n=0;}async get(k){const v=this.map.get(k);if(!v)return null;return {etag:v.etag,json:async()=>JSON.parse(v.bytes),body:new Uint8Array(v.bytes)};}async put(k,b,o={}){const old=this.map.get(k);if(o.onlyIf?.etagMatches&&old?.etag!==o.onlyIf.etagMatches)return null;if(o.onlyIf?.etagDoesNotMatch==='*'&&old)return null;const v={bytes:Buffer.from(b),etag:String(++this.n)};this.map.set(k,v);return v;}}
const bucket=new Bucket(),env={BUCKET:bucket,ASSETS:{fetch:async r=>new Response('original:'+new URL(r.url).pathname)}};
let auth=await token();
async function call(path,data,status=200,t=auth){const r=await worker.fetch(new Request(origin+'/api/updates/'+path,{method:data?'POST':'GET',headers:data?{'authorization':'Bearer '+t,'content-type':'application/json'}:{},body:data?JSON.stringify(data):undefined}),env);const b=await r.json();assert.equal(r.status,status,JSON.stringify(b));return b;}
assert.equal((await worker.fetch(new Request(origin+'/sports?sport=football'),env)).status,200);
assert.equal(await (await worker.fetch(new Request(origin+'/sports?sport=football'),env)).text(),'original:/sports.html');
for(const p of ['../x.json','/x.json','.env.json','data/../x.json','api/x.json','x//y.json'])assert(!validPath(p));
assert(validPath('daily/dates/2026-11-26.json.gz'));
assert.equal((await call('status')).status,'awaiting-first-sync');
await call('start',{commit:'a'.repeat(40),parent:null},401,'');
for(const extra of [{ref:'refs/heads/other'},{aud:'https://other.test'},{repository_id:'3'},{workflow_ref:'pirat038038-BOAT/rallybook/.github/workflows/other.yml@refs/heads/main'},{exp:0},{event_name:'pull_request'}])await call('start',{commit:'a'.repeat(40),parent:null},403,await token(extra));
const start=await call('start',{commit:'a'.repeat(40),parent:null});
const proof={verifiedThrough:'2026-11-26',sourceUpdatedAt:'2026-11-26T10:00:00Z'};
await call('activate',{revision:start.revision,batches:1,fileCount:1,proof},409);
let file={path:'daily/index.json',base64:Buffer.from('{"updatedAt":"2026-11-26"}').toString('base64'),sha256:'0'.repeat(64)};
await call('batch',{revision:start.revision,index:0,files:[file]},400);
assert.equal((await call('status')).status,'awaiting-first-sync');
file.sha256=Buffer.from(await crypto.subtle.digest('SHA-256',Buffer.from(file.base64,'base64'))).toString('hex');
await call('batch',{revision:start.revision,index:0,files:[file]});
await call('activate',{revision:start.revision,batches:1,fileCount:2,proof},409);
const active=await call('activate',{revision:start.revision,batches:1,fileCount:1,proof});
assert.equal(active.revision,start.revision);
const response=await worker.fetch(new Request(origin+'/daily/index.json'),env);assert.equal(await response.text(),Buffer.from(file.base64,'base64').toString());
assert.equal(response.headers.get('content-type'),'application/json; charset=utf-8');
assert.equal(await(await worker.fetch(new Request(origin+'/career.html'),env)).text(),'original:/career.html');
await call('start',{commit:'b'.repeat(40),parent:null},409);
const next=await call('start',{commit:'b'.repeat(40),parent:active.revision});
await call('activate',{revision:next.revision,batches:0,fileCount:0,proof:{...proof,verifiedThrough:'2026-11-20'}},409);
await call('activate',{revision:next.revision,batches:0,fileCount:0,proof});
assert.equal((await call('manifest')).files['daily/index.json'].sha256,file.sha256);
console.log('Passed: OIDC repository/ref/audience/workflow checks, invalid signatures/claims, atomic upload, checksum, incomplete upload, monotonic dates, concurrency, preserved history/static routes.');


 // Multipart archive through the real authenticated Worker transaction.
 // Synthetic signing key and in-memory bucket only; no live Site calls.
 const {gzipSync,gunzipSync}=await import('node:zlib');
 const {createHash}=await import('node:crypto');
 const sha=raw=>createHash('sha256').update(raw).digest('hex');
 const logical='odds-history/tennis/2026-11-27.json.gz',folder=logical.slice(0,-8)+'.parts/';
 const raw=gzipSync(JSON.stringify({sport:'tennis',date:'2026-11-27',records:[{price:1.8},{price:2.1}]}));
 const oldRaw=gzipSync(JSON.stringify({sport:'tennis',date:'2026-11-27',records:[{price:1.5}]}));
 const asFile=(path,bytes)=>({path,sha256:sha(bytes),base64:bytes.toString('base64')});
 const parts=[],assets=[];
 for(let i=0,offset=0;offset<raw.length;i++,offset+=32){
  const chunk=raw.subarray(offset,offset+32),envelope=Buffer.from(JSON.stringify({base64:chunk.toString('base64')}));
  const hash=sha(envelope),name='part-'+String(i).padStart(6,'0')+'-'+hash+'.json';
  parts.push({file:name,bytes:envelope.length,sha256:hash,rawBytes:chunk.length});
  assets.push(asFile(folder+name,envelope));
 }
 const manifest={schema:1,encoding:'base64-gzip-byte-parts',sport:'tennis',date:'2026-11-27',recordCount:2,archiveBytes:raw.length,archiveSha256:sha(raw),parts};
 assets.push(asFile(folder+'manifest.json',Buffer.from(JSON.stringify(manifest))));
 const oldSession=await call('start',{commit:'c'.repeat(40),parent:next.revision});
 await call('batch',{revision:oldSession.revision,index:0,files:[asFile(logical,oldRaw)]});
 await call('activate',{revision:oldSession.revision,batches:1,fileCount:1,proof});
 const readPublic=async path=>worker.fetch(new Request(origin+'/api/data/'+path),env);
 const oldResponse=await readPublic(logical);
 assert.deepEqual(Buffer.from(await oldResponse.arrayBuffer()),oldRaw);
 const multipart=await call('start',{commit:'d'.repeat(40),parent:oldSession.revision});
 // Send the manifest separately, then verify an incomplete session cannot activate.
 await call('batch',{revision:multipart.revision,index:0,files:[assets.at(-1)]});
 await call('activate',{revision:multipart.revision,batches:2,fileCount:assets.length,proof},409);
 assert.equal((await call('status')).revision,oldSession.revision);
 assert(!(folder+'manifest.json' in (await call('manifest')).files));
 const bad={...assets[0],sha256:'0'.repeat(64)};
 await call('batch',{revision:multipart.revision,index:1,files:[bad]},400);
 assert.equal((await call('status')).revision,oldSession.revision);
 await call('batch',{revision:multipart.revision,index:1,files:assets.slice(0,-1)});
 await call('activate',{revision:multipart.revision,batches:2,fileCount:assets.length,proof});
 assert.equal((await call('status')).revision,multipart.revision);
 const manifestResponse=await readPublic(folder+'manifest.json');
 assert.equal(manifestResponse.status,200);
 assert.equal(manifestResponse.headers.get('x-rallybook-revision'),multipart.revision);
 const published=await manifestResponse.json(),restored=[];
 for(const part of published.parts){
  const response=await readPublic(folder+part.file);
  assert.equal(response.status,200);
  assert.equal(response.headers.get('x-rallybook-revision'),multipart.revision);
  const envelope=Buffer.from(await response.arrayBuffer());
  assert.equal(sha(envelope),part.sha256);
  assert.equal(envelope.length,part.bytes);
  const chunk=Buffer.from(JSON.parse(envelope).base64,'base64');
  assert.equal(chunk.length,part.rawBytes);
  restored.push(chunk);
 }
 const reconstructed=Buffer.concat(restored);
 assert.deepEqual(reconstructed,raw);
 assert.equal(sha(reconstructed),published.archiveSha256);
 assert.equal(JSON.parse(gunzipSync(reconstructed)).records.length,published.recordCount);
 assert.deepEqual(Buffer.from(await (await readPublic(logical)).arrayBuffer()),oldRaw);
 console.log('PASS: authenticated multipart Worker activation, incomplete/corrupt upload rejection, revision-bound readback, byte-exact reconstruction, retained legacy gzip.');
