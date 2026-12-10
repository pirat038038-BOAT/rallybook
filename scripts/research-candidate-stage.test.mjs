import test from 'node:test';
import assert from 'node:assert/strict';
import {buildCandidate,stage} from './research-candidate-stage.mjs';
const active='22222222-2222-4222-8222-222222222222',next='33333333-3333-4333-8333-333333333333',sha='a'.repeat(40),source='export default {fetch(){return new Response("ok")}}';
const fixture=()=>({id:active,compatibility_date:'2026-12-09',compatibility_flags:[],bindings:[{name:'RESEARCH_DB',type:'d1'},{name:'RESEARCH_BACKUP_BUCKET',type:'r2_bucket'},{name:'RESEARCH_API_TOKEN',type:'secret_text',text:'secret-not-for-export'},{name:'RESEARCH_API_ENABLED',type:'plain_text',text:'1'}]});
test('candidate pins every binding and is never deployed',()=>{const r=buildCandidate(fixture(),source,sha);assert.equal(r.payload.deploy,false);assert.equal(r.payload.main_module,'worker.mjs');assert.equal(r.bindingCount,4);assert.ok(r.payload.bindings.every(b=>b.type==='inherit'&&b.version_id===active));assert.doesNotMatch(JSON.stringify(r.payload),/secret-not-for-export/);assert.equal(Buffer.from(r.payload.modules[0].content_base64,'base64').toString(),source);assert.equal(r.sha256.length,64)});
for(const [name,mutate] of [['unknown binding',f=>f.bindings.push({name:'X',type:'service'})],['duplicate',f=>f.bindings.push(f.bindings[0])],['missing R2',f=>f.bindings.splice(1,1)],['assets',f=>f.assets={}],['durable object',f=>f.exports={Other:{type:'durable-object'}}],['migrations',f=>f.migrations={}],['missing date',f=>delete f.compatibility_date]])test(name,()=>{const f=fixture();mutate(f);assert.throws(()=>buildCandidate(f,source,sha))});
const env={CLOUDFLARE_ACCOUNT_ID:'a'.repeat(32),CLOUDFLARE_API_TOKEN:'mock-token',GITHUB_SHA:sha};
function mock({blocked=false,race=false,postFail=false}={}){
 let posts=0,reads=0,checks=0;
 return {counts:()=>({posts,reads,checks}),guard:async e=>{checks++;return {ok:!blocked,activeVersion:race&&checks>1?next:active}},fetcher:async (url,o)=>{assert.ok(url.startsWith('https://api.cloudflare.com/'));if(o.method==='POST'){posts++;assert.ok(url.endsWith('/versions'));assert.equal(JSON.parse(o.body).deploy,false);if(postFail)throw Error('network');return Response.json({success:true,result:{id:next}})}reads++;assert.ok(url.endsWith('/versions/'+active));return Response.json({success:true,result:fixture()})}};
}
test('default only reads',async()=>{const m=mock();const r=await stage(env,source,m);assert.equal(r.mode,'PLAN_ONLY');assert.equal(m.counts().posts,0)});
test('opt-in creates inactive candidate once and verifies',async()=>{const m=mock();const r=await stage({...env,RESEARCH_UPLOAD_CANDIDATE:'true'},source,m);assert.equal(r.mode,'STAGED_NOT_DEPLOYED');assert.equal(r.verified,true);assert.equal(m.counts().posts,1);assert.equal(m.counts().checks,3)});
test('blocked baseline cannot upload',async()=>{const m=mock({blocked:true});await assert.rejects(stage({...env,RESEARCH_UPLOAD_CANDIDATE:'true'},source,m));assert.equal(m.counts().posts,0)});
test('active version drift cannot upload',async()=>{const m=mock({race:true});await assert.rejects(stage({...env,RESEARCH_UPLOAD_CANDIDATE:'true'},source,m));assert.equal(m.counts().posts,0)});
test('unknown POST outcome is not retried',async()=>{const m=mock({postFail:true});await assert.rejects(stage({...env,RESEARCH_UPLOAD_CANDIDATE:'true'},source,m));assert.equal(m.counts().posts,1)});
