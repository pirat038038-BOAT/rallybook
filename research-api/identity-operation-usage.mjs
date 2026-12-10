// Completed owner batch requests only. Application counters, not Cloudflare billing.
import {identitySports} from './identity.mjs';
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
const day=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&validTime(s+'T00:00:00.000Z');
export async function runMeteredIdentityBatch(bucket,db,sport,run,{clock=Date.now,log=code=>console.error(code)}={}){
 if(!identitySports.includes(sport)||!db)throw Error('OPERATION_USAGE_STORAGE_REQUIRED');
 const started=clock();
 if(!Number.isFinite(started))throw Error('OPERATION_USAGE_INVALID');
 const counts={list:0,read:0};
 const metered={list:async(...args)=>{counts.list++;return bucket.list(...args)},get:async(...args)=>{counts.read++;return bucket.get(...args)}};
 let result,error,failed=false;
 try{result=await run(metered)}catch(e){error=e;failed=true}
 let recorded=false;
 try{
  const stamp=new Date(clock()).toISOString(),date=new Date(started).toISOString().slice(0,10);
  if(stamp<new Date(started).toISOString()||counts.list>20||counts.read>10)throw Error('OPERATION_USAGE_INVALID');
  const q=await db.prepare('INSERT INTO research_identity_operation_daily(day_utc,sport,requests,successful_requests,list_attempts,read_attempts,updated_at) VALUES(?,?,1,?,?,?,?) ON CONFLICT(day_utc,sport) DO UPDATE SET requests=requests+1,successful_requests=successful_requests+excluded.successful_requests,list_attempts=list_attempts+excluded.list_attempts,read_attempts=read_attempts+excluded.read_attempts,updated_at=MAX(updated_at,excluded.updated_at)').bind(date,sport,failed?0:1,counts.list,counts.read,stamp).run();
  if(q?.meta?.changes!==1)throw Error('OPERATION_USAGE_WRITE_FAILED');
  recorded=true;
 }catch{log('RESEARCH_IDENTITY_OPERATION_USAGE_WRITE_FAILED')}
 if(failed)throw error;
 return {...result,usageHistory:recorded?'RECORDED':'WRITE_FAILED'};
}
export async function readIdentityOperationUsage(db,days=30,now=Date.now()){
 if(!db||![7,30,90].includes(days)||!Number.isFinite(now))throw Error('INVALID_OPERATION_USAGE_SCOPE');
 const today=new Date(now).toISOString().slice(0,10),from=new Date(Date.parse(today+'T00:00:00Z')-(days-1)*86400000).toISOString().slice(0,10);
 const q=await db.prepare('SELECT day_utc,sport,requests,successful_requests,list_attempts,read_attempts,updated_at FROM research_identity_operation_daily WHERE day_utc>=? AND day_utc<=? ORDER BY day_utc DESC,sport').bind(from,today).all();
 if(!Array.isArray(q?.results)||q.results.length>days*5)throw Error('OPERATION_USAGE_READ_FAILED');
 const keys=new Set(),rows=[],totals={requests:0,successfulRequests:0,listAttempts:0,readAttempts:0};
 for(const r of q.results){
  if(!r||!day(r.day_utc)||r.day_utc<from||r.day_utc>today||!identitySports.includes(r.sport)||!validTime(r.updated_at)||r.updated_at.slice(0,10)<r.day_utc||![r.requests,r.successful_requests,r.list_attempts,r.read_attempts].every(n=>Number.isSafeInteger(n)&&n>=0)||r.requests<1||r.successful_requests>r.requests||r.list_attempts/20>r.requests||r.read_attempts/10>r.requests)throw Error('OPERATION_USAGE_READ_FAILED');
  const k=r.day_utc+'/'+r.sport;if(keys.has(k))throw Error('OPERATION_USAGE_READ_FAILED');keys.add(k);
  const row={dayUTC:r.day_utc,sport:r.sport,requests:r.requests,successfulRequests:r.successful_requests,listAttempts:r.list_attempts,readAttempts:r.read_attempts,updatedAt:r.updated_at};
  for(const k of Object.keys(totals)){totals[k]+=row[k];if(!Number.isSafeInteger(totals[k]))throw Error('OPERATION_USAGE_READ_FAILED')}
  rows.push(row);
 }
 return {schema:'rallybook-identity-operation-usage-v1',mode:'RECORDED_BATCH_ATTEMPTS',days,fromUTC:from,toUTC:today,asOf:new Date(now).toISOString(),totals,rows};
}
