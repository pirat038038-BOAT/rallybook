const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),{gzipSync}=require('node:zlib'),{createHash,webcrypto}=require('node:crypto');
const sha=b=>createHash('sha256').update(b).digest('hex');
const doc={sport:'tennis',date:'2026-11-27',records:[{a:'ไทย',price:1.8},{b:'B',price:2.1}]};
const raw=gzipSync(JSON.stringify(doc));
const path='odds-history/tennis/2026-11-27.json.gz',folder='odds-history/tennis/2026-11-27.parts/';
const parts=[],files=new Map();
for(let start=0;start<raw.length;start+=17){
 const piece=raw.subarray(start,start+17),body=Buffer.from(JSON.stringify({base64:piece.toString('base64')})),hash=sha(body),file='part-'+String(parts.length).padStart(6,'0')+'-'+hash+'.json';
 parts.push({file,bytes:body.length,sha256:hash,rawBytes:piece.length});files.set(folder+file,body);
}
const manifest={schema:1,encoding:'base64-gzip-byte-parts',sport:doc.sport,date:doc.date,recordCount:doc.records.length,archiveBytes:raw.length,archiveSha256:sha(raw),parts};
const mp=folder+'manifest.json';
files.set(mp,Buffer.from(JSON.stringify(manifest)));files.set(path,raw);files.set('daily/index.json',Buffer.from('{"ok":true}'));
const original=new Map(files),calls=[];
const context={window:{},Intl,Date,TextEncoder,TextDecoder,Uint8Array,Response,Blob,DecompressionStream,atob,crypto:webcrypto,fetch:async(p)=>{calls.push(p);const b=files.get(p);return b===undefined?new Response(null,{status:404}):typeof b==='number'?new Response(null,{status:b}):new Response(b)}};
vm.runInNewContext(fs.readFileSync('dist/hub-core.js','utf8'),context);
const get=context.window.RallybookHubCore.get;
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));
function reset(){files.clear();for(const [k,v] of original)files.set(k,v);calls.length=0}
function change(fn){const m=JSON.parse(files.get(mp));fn(m);files.set(mp,Buffer.from(JSON.stringify(m)))}
async function fail(fn){reset();fn();await assert.rejects(()=>get(path));assert(!calls.includes(path),'must not mask a damaged parts archive with legacy data')}
(async()=>{
 same(await get(path),doc);assert(!calls.includes(path));assert.equal(calls.length,parts.length+1);
 reset();files.delete(mp);same(await get(path),doc);assert.deepEqual(calls,[mp,path]);
 reset();same(await get('daily/index.json'),{ok:true});assert.deepEqual(calls,['daily/index.json']);
 await fail(()=>files.set(mp,503));
 await fail(()=>files.delete(folder+parts[0].file));
 await fail(()=>files.set(folder+parts[0].file,Buffer.from('tampered')));
 await fail(()=>change(m=>m.parts.reverse()));
 await fail(()=>change(m=>m.parts[0].file='../secret.json'));
 await fail(()=>change(m=>m.archiveSha256='0'.repeat(64)));
 await fail(()=>change(m=>m.sport='football'));
 await fail(()=>change(m=>m.recordCount++));
 await fail(()=>change(m=>m.archiveBytes++));
 await fail(()=>change(m=>m.archiveBytes=129*1024*1024));
 await fail(()=>change(m=>m.parts[0].bytes=4*1024*1024+1));
 await fail(()=>change(m=>m.parts[0].rawBytes=3*1024*1024));
 await fail(()=>files.set(mp,Buffer.alloc(4*1024*1024+1)));
 console.log('PASS: verified multipart archive, legacy 404 fallback, ordinary JSON, missing/corrupt parts, invalid identity, size guards, no silent stale fallback (16 cases).');
})().catch(e=>{console.error(e);process.exitCode=1});
