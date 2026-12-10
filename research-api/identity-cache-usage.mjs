// Successful returned batch computations only. This is not account billing or a savings estimate.
import {identitySports} from './identity.mjs';
const iso=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
const day=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&iso(s+'T00:00:00.000Z');
export async function recordIdentityCacheUsage(db,result,{clock=Date.now,log=code=>console.error(code)}={}){
 try{
  const o=result?.operations,sport=result?.sport,asOf=result?.asOf,stamp=new Date(clock()).toISOString();
  if(!db||!identitySports.includes(sport)||!iso(asOf)||stamp<asOf||!o||!['FRESH','CACHE'].includes(o.inventorySource)||!Number.isSafeInteger(o.listCalls)||!Number.isSafeInteger(o.objectReadAttempts)||o.objectReadAttempts<0||o.objectReadAttempts>10||(o.inventorySource==='FRESH'?o.listCalls<1||o.listCalls>20:o.listCalls!==0||o.objectReadAttempts!==10))throw Error('CACHE_USAGE_INVALID');
  const fresh=o.inventorySource==='FRESH'?1:0;
  const q=await db.prepare('INSERT INTO research_identity_cache_daily(day_utc,sport,fresh_batches,cached_batches,fresh_list_calls,cached_rows,updated_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(day_utc,sport) DO UPDATE SET fresh_batches=fresh_batches+excluded.fresh_batches,cached_batches=cached_batches+excluded.cached_batches,fresh_list_calls=fresh_list_calls+excluded.fresh_list_calls,cached_rows=cached_rows+excluded.cached_rows,updated_at=MAX(updated_at,excluded.updated_at)').bind(asOf.slice(0,10),sport,fresh,1-fresh,o.listCalls,fresh?0:o.objectReadAttempts,stamp).run();
  if(q?.meta?.changes!==1)throw Error('CACHE_USAGE_WRITE_FAILED');
  return 'RECORDED';
 }catch{log('RESEARCH_IDENTITY_CACHE_USAGE_WRITE_FAILED');return 'WRITE_FAILED'}
}
export async function readIdentityCacheUsage(db,days=30,now=Date.now()){
 if(!db||![7,30,90].includes(days)||!Number.isFinite(now))throw Error('INVALID_CACHE_USAGE_SCOPE');
 const asOf=new Date(now).toISOString(),toUTC=asOf.slice(0,10),fromUTC=new Date(Date.parse(toUTC+'T00:00:00Z')-(days-1)*86400000).toISOString().slice(0,10);
 const q=await db.prepare('SELECT day_utc,sport,fresh_batches,cached_batches,fresh_list_calls,cached_rows,updated_at FROM research_identity_cache_daily WHERE day_utc>=? AND day_utc<=? ORDER BY day_utc DESC,sport').bind(fromUTC,toUTC).all();
 if(!Array.isArray(q?.results)||q.results.length>days*5)throw Error('CACHE_USAGE_READ_FAILED');
 const totals={freshBatches:0,cachedBatches:0,freshListCalls:0,cachedRows:0},rows=[],seen=new Set();
 for(const r of q.results){
  if(!r||!day(r.day_utc)||r.day_utc<fromUTC||r.day_utc>toUTC||!identitySports.includes(r.sport)||!iso(r.updated_at)||r.updated_at.slice(0,10)<r.day_utc||![r.fresh_batches,r.cached_batches,r.fresh_list_calls,r.cached_rows].every(n=>Number.isSafeInteger(n)&&n>=0)||r.fresh_batches+r.cached_batches<1||r.fresh_list_calls<r.fresh_batches||r.fresh_list_calls/20>r.fresh_batches||r.cached_rows/10!==r.cached_batches)throw Error('CACHE_USAGE_READ_FAILED');
  const key=r.day_utc+'/'+r.sport;if(seen.has(key))throw Error('CACHE_USAGE_READ_FAILED');seen.add(key);
  const row={dayUTC:r.day_utc,sport:r.sport,freshBatches:r.fresh_batches,cachedBatches:r.cached_batches,freshListCalls:r.fresh_list_calls,cachedRows:r.cached_rows,updatedAt:r.updated_at};
  for(const k of Object.keys(totals)){totals[k]+=row[k];if(!Number.isSafeInteger(totals[k]))throw Error('CACHE_USAGE_READ_FAILED')}
  rows.push(row);
 }
 return {schema:'rallybook-identity-cache-usage-v1',mode:'RECORDED_SUCCESSFUL_BATCHES',days,fromUTC,toUTC,asOf,totals,rows};
}
