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
 return {close:()=>db.close(),prepare(sql){function statement(args){return {first:async()=>db.prepare(sql).get(...args)??null,all:async()=>({results:db.prepare(sql).all(...args)}),run:async()=>({meta:{changes:Number(db.prepare(sql).run(...args).changes)}}),bind:(...next)=>statement(next)}}return statement([])}};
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

test('automatic revision archive, bounded retention and restore as new revision',async()=>{
 const db=localDb(),env={RESEARCH_DB:db,RESEARCH_API_TOKEN:token,RESEARCH_API_ENABLED:'1'};
 const get=async(path,auth=token)=>worker.fetch(request('GET',null,raw,auth,path),env);
 const base='/api/research/workspace/history';
 const body=i=>JSON.stringify({...JSON.parse(raw),savedAt:new Date(Date.UTC(2026,0,i)).toISOString()});
 try{
 assert.equal((await worker.fetch(request('PUT',0,body(1)),env)).status,201);
 for(let i=1;i<15;i++)assert.equal((await worker.fetch(request('PUT',i,body(i+1)),env)).status,200);
 const listing=await (await get(base)).json();assert.deepEqual(listing.history.map(r=>r.revision),[14,13,12,11,10,9,8,7,6,5]);assert.ok(listing.history.every(r=>!('payload' in r)));
 assert.equal((await get(base,'bad')).status,401);
 assert.equal((await get(base+'/4')).status,404);
 const snapshot=await (await get(base+'/5')).json();assert.deepEqual(snapshot.workspace,JSON.parse(body(5)));
 assert.equal((await worker.fetch(request('PUT',10,body(16)),env)).status,409);
 assert.equal((await worker.fetch(request('PUT',15,JSON.stringify(snapshot.workspace)),env)).status,200);
 const current=await (await get('/api/research/workspace')).json();assert.equal(current.revision,16);assert.deepEqual(current.workspace,snapshot.workspace);
 assert.equal((await get(base+'/5')).status,404);assert.equal((await get(base+'/15')).status,200);
 }finally{db.close()}
});
