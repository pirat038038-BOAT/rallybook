// Node 22+ integration harness: native HTTP objects and local SQLite, not live D1.
import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import worker from './worker.mjs';
const token='a'.repeat(43); // synthetic test token
const schema=readFileSync(new URL('./schema.sql',import.meta.url),'utf8');
const raw=JSON.stringify({schema:'rallybook-unified-research-v1',savedAt:'2026-12-09T11:00:00Z',reports:{schema:1,kind:'rallybook-sports-research',rows:[]},experiments:{schema:'rallybook-model-experiments-v1',records:[]}});
function localDb(){
 const db=new DatabaseSync(':memory:');db.exec(schema);
 return {close:()=>db.close(),prepare(sql){return {first:async()=>db.prepare(sql).get()??null,bind(...args){return {run:async()=>({meta:{changes:Number(db.prepare(sql).run(...args).changes)}})}}}}};
}
function request(method='GET',rev=null,body=raw,auth=token,path='/api/research/workspace',scheme='https'){
 const headers={Authorization:'Bearer '+auth};if(method==='PUT'){headers['Content-Type']='application/json';if(rev!==null)headers['X-Research-Revision']=String(rev)}
 return new Request(scheme+'://example.test'+path,{method,headers,...(method==='PUT'?{body}:{})});
}
test('default off, authentication, HTTPS, console and revision conflict',async()=>{
 const db=localDb(),env={RESEARCH_DB:db,RESEARCH_API_TOKEN:token,RESEARCH_API_ENABLED:'1'};
 try{
 assert.equal((await worker.fetch(request(),{...env,RESEARCH_API_ENABLED:'0'})).status,404);
 assert.equal((await worker.fetch(request('GET',null,raw,'wrong'),env)).status,401);
 assert.equal((await worker.fetch(request('GET',null,raw,token,'/api/research/workspace','http'),env)).status,403);
 assert.deepEqual(await (await worker.fetch(request(),env)).json(),{revision:0,workspace:null});
 assert.equal((await worker.fetch(request('PUT',null),env)).status,428);
 assert.equal((await worker.fetch(request('PUT',0,'{}'),env)).status,400);
 assert.equal((await worker.fetch(request('PUT',0),env)).status,201);
 const pair=await Promise.all([worker.fetch(request('PUT',1),env),worker.fetch(request('PUT',1),env)]);
 assert.deepEqual(pair.map(r=>r.status).sort(),[200,409]);
 const saved=await (await worker.fetch(request(),env)).json();assert.equal(saved.revision,2);assert.deepEqual(saved.workspace,JSON.parse(raw));
 assert.equal((await worker.fetch(request('PUT',2,'ก'.repeat(333334)),env)).status,413);
 assert.equal((await worker.fetch(request('PUT',2,new Uint8Array([255,254])),env)).status,400);
 assert.equal((await worker.fetch(request('GET',null,raw,token,'/research-workspace'),env)).status,404);
 const page=await worker.fetch(request('GET',null,raw,token,'/research-workspace'),{...env,RESEARCH_CONSOLE_ENABLED:'1'});
 assert.equal(page.status,200);assert.match(page.headers.get('Content-Security-Policy'),/frame-ancestors 'none'/);assert.match(await page.text(),/id="token"/);
 }finally{db.close()}
});
