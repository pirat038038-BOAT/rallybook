'use strict';
// End-to-end offline check: Python packager -> actual browser loader.
// No API calls, no writes to dist, no changes to the original gzip.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const {createHash,webcrypto}=require('node:crypto'),{gzipSync}=require('node:zlib');
const sha=b=>createHash('sha256').update(b).digest('hex');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-archive-e2e-'));
function packageArchive(source,target){
 const p=spawnSync('python',['scripts/prepare-odds-archive-parts.py',source,target],{encoding:'utf8',timeout:120000});
 if(p.error)throw p.error;
 assert.equal(p.status,0,'Python packaging failed: '+p.stderr);
 return JSON.parse(fs.readFileSync(path.join(target,'manifest.json'),'utf8'));
}
async function check(source,sport,date,label){
 const original=fs.readFileSync(source),before=sha(original);
 const target=path.join(tmp,label);
 const manifest=packageArchive(source,target);
 assert.equal(manifest.archiveSha256,before);
 assert.equal(manifest.archiveBytes,original.length);
 const legacy='odds-history/'+sport+'/'+date+'.json.gz';
 const folder='odds-history/'+sport+'/'+date+'.parts/';
 const calls=[];
 const origin='https://rallybook-wta-th.primebead25.chatgpt.site';
 const {default:worker}=await import('../worker/index.mjs');
 const files={},objects=new Map();
 function put(key,raw){const digest=sha(raw);files[key]={sha256:digest,size:raw.length};objects.set('rallybook-v1/blobs/'+digest,raw)}
 for(const name of ['manifest.json',...manifest.parts.map(p=>p.file)]){
  assert(/^(manifest\.json|part-\d{6}-[a-f0-9]{64}\.json)$/.test(name));
  put(folder+name,fs.readFileSync(path.join(target,name)));
 }
 const env={BUCKET:{get:async key=>{
  if(key==='rallybook-v1/current.json')return {json:async()=>({revision:'offline-test'})};
  if(key==='rallybook-v1/manifests/offline-test.json')return {json:async()=>({files})};
  const raw=objects.get(key);
  return raw===undefined?null:{body:new Uint8Array(raw)};
 }},ASSETS:{fetch:async request=>new URL(request.url).pathname==='/'+legacy?new Response(original):new Response(null,{status:404})}};
 const window={location:{href:origin+'/odds-history.html',origin},fetch:async input=>{
  const request=input instanceof Request?input:new Request(input);
  const url=new URL(request.url);assert.equal(url.origin,origin);
  assert(url.pathname.startsWith('/api/data/'),'runtime bridge did not rewrite the route');
  calls.push(url.pathname);
  return worker.fetch(request,env);
 }};
 const context={window,Intl,Date,TextEncoder,TextDecoder,Uint8Array,Response,Request,URL,Blob,DecompressionStream,atob,crypto:webcrypto,fetch:(...args)=>window.fetch(...args)};
 vm.runInNewContext(fs.readFileSync('dist/runtime-data.js','utf8'),context);
 vm.runInNewContext(fs.readFileSync('dist/hub-core.js','utf8'),context);
 const get=context.window.RallybookHubCore.get;
 const result=await get(legacy);
 assert.equal(result.sport,sport);assert.equal(result.date,date);
 assert.equal(result.records.length,manifest.recordCount);
 assert.equal(calls.length,manifest.parts.length+1);
 assert(!calls.includes('/api/data/'+legacy),'unexpected legacy fallback');
 if(label==='synthetic'){
  const manifestKey=folder+'manifest.json',saved=files[manifestKey];
  delete files[manifestKey];calls.length=0;
  assert.equal((await get(legacy)).records.length,manifest.recordCount);
  assert.deepEqual(calls,['/api/data/'+manifestKey,'/api/data/'+legacy]);
  files[manifestKey]=saved;calls.length=0;
  objects.delete('rallybook-v1/blobs/'+files[folder+manifest.parts[0].file].sha256);
  await assert.rejects(()=>get(legacy));
  assert(!calls.includes('/api/data/'+legacy),'missing published part must not silently fall back');
  console.log('PASS runtime bridge + Worker: missing manifest 404 fallback; missing published blob 503 fails closed');
 }
 assert.equal(sha(fs.readFileSync(source)),before,'original archive was altered');
 console.log('PASS '+label+': '+manifest.parts.length+' parts, '+manifest.recordCount+' records, original SHA-256 unchanged');
}
(async()=>{
 try{
  const small=path.join(tmp,'small.json.gz');
  fs.writeFileSync(small,gzipSync(JSON.stringify({sport:'tennis',date:'2026-11-27',records:[{name:'ไทย',price:1.8},{name:'B',price:2.1}]})));
  await check(small,'tennis','2026-11-27','synthetic');
  const actual='dist/odds-history/tennis/2026-11-27.json.gz';
  assert(fs.existsSync(actual),'required historical archive is missing');
  assert(fs.statSync(actual).size>6*1024*1024,'expected oversized historical archive');
  await check(actual,'tennis','2026-11-27','repository-history');
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
