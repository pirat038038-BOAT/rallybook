import test from 'node:test';
import assert from 'node:assert/strict';
import {createIdentityInventoryCache} from './identity-inventory-cache.mjs';
import {summarizeCacheBatch,recordCachePerformance,readCachePerformance} from './identity-cache-performance.mjs';
const now=Date.parse('2026-12-10T08:00:00Z'),stamp=new Date(now).toISOString();
const rows=Array.from({length:40},()=>({sport:'tennis'}));
const batch={sport:'tennis',asOf:stamp,offset:10,nextOffset:20,rows:Array.from({length:10},()=>({})),operations:{inventorySource:'CACHE',inventoryAsOf:new Date(now-1000).toISOString(),listCalls:0,objectReadAttempts:10}};
test('cache first/final refresh, expiry and binding isolation',async()=>{
 const cache=createIdentityInventoryCache(),scope={},other={};let calls=0;
 const preview=async(_,days,at)=>({rows,asOf:new Date(at).toISOString(),listCalls:++calls});
 assert.equal((await cache(scope,{},'tennis',90,0,now,preview)).inventorySource,'FRESH');
 assert.equal((await cache(scope,{},'tennis',90,10,now+1000,preview)).listCalls,0);
 assert.equal((await cache(scope,{},'tennis',90,30,now+2000,preview)).inventorySource,'FRESH');
 assert.equal((await cache(scope,{},'tennis',90,10,now+32000,preview)).inventorySource,'FRESH');
 assert.equal((await cache(other,{},'tennis',90,10,now+33000,preview)).inventorySource,'FRESH');
 assert.equal(calls,4);
});
test('cache telemetry rejects stale or final cached batch',()=>{
 assert.equal(summarizeCacheBatch(batch,'tennis').cachedRows,10);
 assert.throws(()=>summarizeCacheBatch({...batch,nextOffset:null},'tennis'));
 assert.throws(()=>summarizeCacheBatch({...batch,operations:{...batch.operations,inventoryAsOf:new Date(now-30000).toISOString()}},'tennis'));
 assert.throws(()=>summarizeCacheBatch({...batch,operations:{...batch.operations,listCalls:1}},'tennis'));
});
test('telemetry records only allowlisted aggregate counts; write errors preserve batch',async()=>{
 let args,logs=[];
 const db={prepare:()=>({bind:(...a)=>{args=a;return {run:async()=>({meta:{changes:1}})}}})};
 const deps={clock:()=>now,log:x=>logs.push(x)};
 const env={RESEARCH_IDENTITY_CACHE_PERFORMANCE_ENABLED:'1',RESEARCH_DB:db};
 const result=await recordCachePerformance({...batch,secret:'not persisted'},env,'tennis',deps);
 assert.equal(result.cachePerformance,'RECORDED');
 assert.deepEqual(args,['2026-12-10','tennis',0,1,0,10,stamp]);
 assert.equal((await recordCachePerformance(batch,{...env,RESEARCH_DB:{prepare:()=>{throw Error('private')}}},'tennis',deps)).cachePerformance,'WRITE_FAILED');
 assert.deepEqual(logs,['RESEARCH_CACHE_PERFORMANCE_WRITE_FAILED']);
 assert.equal((await recordCachePerformance(batch,{},'tennis',deps)).cachePerformance,'DISABLED');
});
test('daily report validates totals, rejects duplicate rows',async()=>{
 const row={day_utc:'2026-12-10',sport:'tennis',fresh_batches:2,cached_batches:3,fresh_list_calls:10,cached_rows:30,updated_at:stamp};
 const db=rows=>({prepare:()=>({bind:()=>({all:async()=>({results:rows})})})});
 const report=await readCachePerformance(db([row]),7,now);
 assert.equal(report.fromUTC,'2026-12-04');
 assert.deepEqual(report.totals,{freshBatches:2,cachedBatches:3,freshListCalls:10,cachedRows:30});
 await assert.rejects(()=>readCachePerformance(db([row,row]),7,now));
 await assert.rejects(()=>readCachePerformance(db([{...row,fresh_list_calls:41}]),7,now));
});

test('cache metrics reject a snapshot crossing UTC midnight or impossible offsets',()=>{
 const b={...batch,asOf:'2026-12-10T00:00:10.000Z',operations:{...batch.operations,inventoryAsOf:'2026-12-09T23:59:59.000Z'}};
 assert.throws(()=>summarizeCacheBatch(b,'tennis'));
 for(const invalid of [{...batch,offset:-10},{...batch,offset:11,nextOffset:21},{...batch,nextOffset:30}])assert.throws(()=>summarizeCacheBatch(invalid,'tennis'));
});
test('daily cache aggregate rejects a partial cached batch count',async()=>{
 const row={day_utc:'2026-12-10',sport:'tennis',fresh_batches:1,cached_batches:1,fresh_list_calls:1,cached_rows:9,updated_at:stamp};
 const db={prepare:()=>({bind:()=>({all:async()=>({results:[row]})})})};
 await assert.rejects(()=>readCachePerformance(db,7,now));
});
