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
 const context={window:{},Intl,Date,TextEncoder,TextDecoder,Uint8Array,Response,Blob,DecompressionStream,atob,crypto:webcrypto,
  fetch:async key=>{
   calls.push(key);
   if(!key.startsWith(folder))return new Response(null,{status:404});
   const name=key.slice(folder.length);
   assert(/^(manifest\.json|part-\d{6}-[a-f0-9]{64}\.json)$/.test(name));
   const f=path.join(target,name);
   return fs.existsSync(f)?new Response(fs.readFileSync(f)):new Response(null,{status:404});
  }};
 vm.runInNewContext(fs.readFileSync('dist/hub-core.js','utf8'),context);
 const result=await context.window.RallybookHubCore.get(legacy);
 assert.equal(result.sport,sport);assert.equal(result.date,date);
 assert.equal(result.records.length,manifest.recordCount);
 assert.equal(calls.length,manifest.parts.length+1);
 assert(!calls.includes(legacy),'unexpected legacy fallback');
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
