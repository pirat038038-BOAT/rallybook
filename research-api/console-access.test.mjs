import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {consoleJS} from './console.mjs';
test('all research requests carry same-origin Access cookies and reject redirects',()=>{
 new vm.Script(consoleJS);
 const calls=consoleJS.match(/await fetch(?:er)?\(/g);
 const credentials=consoleJS.match(/credentials:'same-origin'/g);
 assert.ok(calls.length>=23);
 assert.equal(credentials.length,calls.length);
 assert.equal((consoleJS.match(/redirect:'error'/g)||[]).length,calls.length);
 assert.equal((consoleJS.match(/referrerPolicy:'no-referrer'/g)||[]).length,calls.length);
 assert.doesNotMatch(consoleJS,/credentials:'(?:omit|include)'/);
});
test('Cloud Load and Save retain bearer auth and Access session, never follow redirects',async()=>{
 const code=consoleJS.slice(consoleJS.indexOf('const MAX='),consoleJS.indexOf('const $='));
 const requestCloud=vm.runInNewContext(code+'\nrequestCloud',{TextEncoder});
 const token='a'.repeat(43);
 const mock=async(path,opts)=>{
  assert.equal(path,'/api/research/workspace');
  assert.equal(opts.credentials,'same-origin');
  assert.equal(opts.redirect,'error');
  assert.equal(opts.headers.Authorization,'Bearer '+token);
  assert.equal(opts.cache,'no-store');
  if(opts.method==='PUT'){
   assert.equal(opts.headers['X-Research-Revision'],'0');
   return Response.json({revision:1,updatedAt:'2026-12-10T00:00:00Z'});
  }
  return Response.json({revision:0,workspace:null});
 };
 assert.equal((await requestCloud(mock,token,'GET')).revision,0);
 const raw=JSON.stringify({schema:'rallybook-unified-research-v1',reports:{rows:[]},experiments:{records:[]}});
 assert.equal((await requestCloud(mock,token,'PUT',0,raw)).revision,1);
 await assert.rejects(requestCloud(async()=>{throw new TypeError('Failed to fetch')},token,'GET'),/Failed to fetch/);
});
