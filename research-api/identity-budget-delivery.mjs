// Persistent claims for currently applicable budget alerts. Not a general retry queue.
import {normalizeBudgetNotice,sendAuditedBudgetNotice} from './identity-budget-notice-history.mjs';
import {sendBudgetNotice} from './identity-budget-alert.mjs';
const LEASE=120000,RETRY=3600000;
export async function sendClaimedBudgetNotice(notice,env,{send=env.RESEARCH_BUDGET_NOTICE_HISTORY_ENABLED==='1'?sendAuditedBudgetNotice:sendBudgetNotice,clock=Date.now,uuid=()=>crypto.randomUUID(),log=code=>console.error(code)}={}){
 const n=normalizeBudgetNotice(notice),db=env.RESEARCH_DB;
 if(!db)throw Error('BUDGET_DELIVERY_STORAGE_REQUIRED');
 const key=['research-budget',n.period,n.periodKey,n.operation,n.severity,n.budget,n.threshold].join(':');
 const now=clock(),claim=uuid();
 if(!Number.isSafeInteger(now)||now<0||typeof claim!=='string'||!/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(claim))throw Error('BUDGET_DELIVERY_CLAIM_FAILED');
 // Single SQL statement claims a new event or eligible failed/expired event.
 const q=await db.prepare("INSERT INTO research_budget_delivery_state(event_key,status,attempts,claim_id,lease_until,next_attempt_at,updated_at) VALUES(?,'IN_FLIGHT',1,?,?,0,?) ON CONFLICT(event_key) DO UPDATE SET status='IN_FLIGHT',attempts=attempts+1,claim_id=excluded.claim_id,lease_until=excluded.lease_until,next_attempt_at=0,updated_at=excluded.updated_at WHERE attempts<3 AND ((status='FAILED' AND next_attempt_at<=excluded.updated_at) OR (status='IN_FLIGHT' AND lease_until<=excluded.updated_at))").bind(key,claim,now+LEASE,now).run();
 if(q?.meta?.changes===0)return {status:'SKIPPED_CLAIM'};
 if(q?.meta?.changes!==1)throw Error('BUDGET_DELIVERY_CLAIM_FAILED');
 let accepted=false;
 try{accepted=(await send(n,env))?.status==='ACCEPTED'}catch{}
 const finished=clock();
 try{
  if(!Number.isSafeInteger(finished)||finished<now)throw Error('BUDGET_DELIVERY_STATE_FAILED');
  const update=await db.prepare("UPDATE research_budget_delivery_state SET status=?,lease_until=0,next_attempt_at=?,updated_at=? WHERE event_key=? AND claim_id=? AND status='IN_FLIGHT'").bind(accepted?'ACCEPTED':'FAILED',accepted?0:finished+RETRY,finished,key,claim).run();
  if(update?.meta?.changes!==1)throw Error('BUDGET_DELIVERY_STATE_FAILED');
 }catch{log('RESEARCH_BUDGET_DELIVERY_STATE_FAILED');throw Error('BUDGET_DELIVERY_STATE_FAILED')}
 if(!accepted)throw Error('BUDGET_ALERT_DELIVERY_FAILED');
 return {status:'ACCEPTED'};
}

export function summarizeBudgetDelivery(rows,now){
 if(!Array.isArray(rows)||rows.length>500||!Number.isSafeInteger(now)||now<0)throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const counts={ACCEPTED:0,IN_FLIGHT:0,LEASE_EXPIRED:0,RETRY_COOLDOWN:0,RETRY_ELIGIBLE:0,EXHAUSTED:0,PERIOD_CLOSED:0},seen=new Set();
 const day=new Date(now).toISOString().slice(0,10),month=day.slice(0,7);
 const result=rows.map(r=>{
  const m=typeof r?.event_key==='string'&&r.event_key.match(/^research-budget:(DAILY|MONTH_TO_DATE):(\d{4}-\d{2}(?:-\d{2})?):(LIST|READ):(WARNING|BUDGET_REACHED):([1-9]\d{0,9}):(70|80|90)$/);
  if(!m||seen.has(r.event_key)||!['IN_FLIGHT','FAILED','ACCEPTED'].includes(r.status)||!Number.isInteger(r.attempts)||r.attempts<1||r.attempts>3||![r.lease_until,r.next_attempt_at,r.updated_at].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=8640000000000000)||r.updated_at>now||Number(m[5])>1000000000)throw Error('BUDGET_DELIVERY_REPORT_INVALID');
  const period=m[1],periodKey=m[2],date=period==='DAILY'?periodKey:periodKey+'-01';
  if(periodKey.length!==(period==='DAILY'?10:7)||!Number.isFinite(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date||periodKey>(period==='DAILY'?day:month))throw Error('BUDGET_DELIVERY_REPORT_INVALID');
  if(r.status==='ACCEPTED'?(r.lease_until!==0||r.next_attempt_at!==0):r.status==='FAILED'?(r.lease_until!==0||r.next_attempt_at!==r.updated_at+RETRY):(r.next_attempt_at!==0||r.lease_until!==r.updated_at+LEASE))throw Error('BUDGET_DELIVERY_REPORT_INVALID');
  seen.add(r.event_key);
  const state=r.status==='ACCEPTED'?'ACCEPTED':periodKey!==(period==='DAILY'?day:month)?'PERIOD_CLOSED':r.status==='IN_FLIGHT'&&r.lease_until>now?'IN_FLIGHT':r.attempts>=3?'EXHAUSTED':r.status==='IN_FLIGHT'?'LEASE_EXPIRED':r.next_attempt_at>now?'RETRY_COOLDOWN':'RETRY_ELIGIBLE';
  counts[state]++;
  return {period,periodKey,operation:m[3],severity:m[4],budget:Number(m[5]),threshold:Number(m[6]),status:r.status,state,attempts:r.attempts,updatedAt:new Date(r.updated_at).toISOString(),leaseUntil:r.lease_until?new Date(r.lease_until).toISOString():null,nextAttemptAt:r.next_attempt_at?new Date(r.next_attempt_at).toISOString():null};
 });
 return {schema:'rallybook-budget-delivery-review-v1',mode:'READ_ONLY_REVIEW',asOf:new Date(now).toISOString(),counts,rows:result};
}
export async function readBudgetDeliveryReview(db,limit=100,now=Date.now()){
 if(!db||![30,100,500].includes(limit))throw Error('INVALID_BUDGET_DELIVERY_LIMIT');
 const q=await db.prepare('SELECT event_key,status,attempts,lease_until,next_attempt_at,updated_at FROM research_budget_delivery_state ORDER BY updated_at DESC,event_key LIMIT ?').bind(limit).all();
 if(!Array.isArray(q?.results)||q.results.length>limit)throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 return {...summarizeBudgetDelivery(q.results,now),limit};
}
