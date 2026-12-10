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

