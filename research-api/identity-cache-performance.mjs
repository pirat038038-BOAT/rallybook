// Observed cache usage for successful batch responses only; not a billing estimate.
import {identitySports} from './identity.mjs';
const iso=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
const day=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&iso(s+'T00:00:00.000Z');
const fields=['freshBatches','cachedBatches','freshListCalls','cachedRows'];
export function summarizeCacheBatch(result,sport){
 const o=result?.operations;
 if(!identitySports.includes(sport)||result?.sport!==sport||!iso(result.asOf)||!Array.isArray(result.rows)||result.rows.length>10||!o||!iso(o.inventoryAsOf)||!['CACHE','FRESH'].includes(o.inventorySource)||!Number.isSafeInteger(o.listCalls)||o.objectReadAttempts!==result.rows.length)throw Error('CACHE_PERFORMANCE_INVALID');
 const age=Date.parse(result.asOf)-Date.parse(o.inventoryAsOf),cached=o.inventorySource==='CACHE';
 if(cached?(age<0||age>=30000||o.listCalls!==0||o.inventoryAsOf.slice(0,10)!==result.asOf.slice(0,10)||!Number.isSafeInteger(result.offset)||result.offset<10||result.offset%10!==0||result.nextOffset!==result.offset+10||result.rows.length!==10):(age!==0||o.listCalls<1||o.listCalls>20))throw Error('CACHE_PERFORMANCE_INVALID');
 return {dayUTC:result.asOf.slice(0,10),sport,freshBatches:cached?0:1,cachedBatches:cached?1:0,freshListCalls:o.listCalls,cachedRows:cached?result.rows.length:0};
}
export async function recordCachePerformance(result,env,sport,{clock=Date.now,log=code=>console.error(code)}={}){
 if(env.RESEARCH_IDENTITY_CACHE_PERFORMANCE_ENABLED!=='1')return {...result,cachePerformance:'DISABLED'};
 try{
  const d=summarizeCacheBatch(result,sport),stamp=new Date(clock()).toISOString();
  if(stamp<result.asOf||!env.RESEARCH_DB)throw Error('CACHE_PERFORMANCE_WRITE_FAILED');
  const q=await env.RESEARCH_DB.prepare('INSERT INTO research_identity_cache_daily(day_utc,sport,fresh_batches,cached_batches,fresh_list_calls,cached_rows,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(day_utc,sport) DO UPDATE SET fresh_batches=fresh_batches+excluded.fresh_batches,cached_batches=cached_batches+excluded.cached_batches,fresh_list_calls=fresh_list_calls+excluded.fresh_list_calls,cached_rows=cached_rows+excluded.cached_rows,updated_at=MAX(updated_at,excluded.updated_at)').bind(d.dayUTC,sport,d.freshBatches,d.cachedBatches,d.freshListCalls,d.cachedRows,stamp).run();
  if(q?.meta?.changes!==1)throw Error('CACHE_PERFORMANCE_WRITE_FAILED');
  return {...result,cachePerformance:'RECORDED'};
 }catch{log('RESEARCH_CACHE_PERFORMANCE_WRITE_FAILED');return {...result,cachePerformance:'WRITE_FAILED'}}
}
export async function readCachePerformance(db,days=30,now=Date.now()){
 if(!db||![7,30,90].includes(days)||!Number.isFinite(now))throw Error('INVALID_CACHE_PERFORMANCE_SCOPE');
 const asOf=new Date(now).toISOString(),toUTC=asOf.slice(0,10),fromUTC=new Date(Date.parse(toUTC+'T00:00:00Z')-(days-1)*86400000).toISOString().slice(0,10);
 const q=await db.prepare('SELECT day_utc,sport,fresh_batches,cached_batches,fresh_list_calls,cached_rows,updated_at FROM research_identity_cache_daily WHERE day_utc>=? AND day_utc<=? ORDER BY day_utc DESC,sport').bind(fromUTC,toUTC).all();
 if(!Array.isArray(q?.results)||q.results.length>days*5)throw Error('CACHE_PERFORMANCE_READ_FAILED');
 const seen=new Set(),totals=Object.fromEntries(fields.map(k=>[k,0]));
 const rows=q.results.map(r=>{
  if(!r||!day(r.day_utc)||r.day_utc<fromUTC||r.day_utc>toUTC||!identitySports.includes(r.sport)||!iso(r.updated_at)||r.updated_at.slice(0,10)<r.day_utc)throw Error('CACHE_PERFORMANCE_READ_FAILED');
  const row={dayUTC:r.day_utc,sport:r.sport,freshBatches:r.fresh_batches,cachedBatches:r.cached_batches,freshListCalls:r.fresh_list_calls,cachedRows:r.cached_rows,updatedAt:r.updated_at};
  if(!fields.every(k=>Number.isSafeInteger(row[k])&&row[k]>=0)||!Number.isSafeInteger(row.freshBatches+row.cachedBatches)||row.freshBatches+row.cachedBatches<1||row.freshListCalls<row.freshBatches||row.freshListCalls/20>row.freshBatches||row.cachedRows!==10*row.cachedBatches)throw Error('CACHE_PERFORMANCE_READ_FAILED');
  const key=row.dayUTC+'/'+row.sport;if(seen.has(key))throw Error('CACHE_PERFORMANCE_READ_FAILED');seen.add(key);
  for(const k of fields){totals[k]+=row[k];if(!Number.isSafeInteger(totals[k]))throw Error('CACHE_PERFORMANCE_READ_FAILED')}
  return row;
 });
 if(!Number.isSafeInteger(totals.freshBatches+totals.cachedBatches))throw Error('CACHE_PERFORMANCE_READ_FAILED');
 return {schema:'rallybook-cache-performance-v1',mode:'RECORDED_SUCCESSFUL_BATCHES',days,asOf,fromUTC,toUTC,totals,rows};
}
