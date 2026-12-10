// Read-only delivery state inspection. Eligibility is not a guarantee of future sending.
const time=n=>Number.isSafeInteger(n)&&n>=0&&n<=8640000000000000;
export function describeBudgetDelivery(row,now){
 if(!row||!time(now)||typeof row.event_key!=='string')throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const m=row.event_key.match(/^research-budget:(DAILY|MONTH_TO_DATE):(\d{4}-\d{2}(?:-\d{2})?):(LIST|READ):(WARNING|BUDGET_REACHED):([1-9]\d{0,9}):(70|80|90)$/);
 if(!m)throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const [,period,periodKey,operation,severity,budgetRaw,thresholdRaw]=m,budget=Number(budgetRaw),threshold=Number(thresholdRaw);
 const day=period==='DAILY'?periodKey:periodKey+'-01';
 if(periodKey.length!==(period==='DAILY'?10:7)||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day||budget>1000000000||!['ACCEPTED','FAILED','IN_FLIGHT'].includes(row.status)||!Number.isSafeInteger(row.attempts)||row.attempts<1||row.attempts>3||![row.lease_until,row.next_attempt_at,row.updated_at].every(time))throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 if(row.status==='ACCEPTED'&&(row.lease_until!==0||row.next_attempt_at!==0)||row.status==='FAILED'&&(row.lease_until!==0||row.next_attempt_at!==row.updated_at+3600000)||row.status==='IN_FLIGHT'&&(row.next_attempt_at!==0||row.lease_until!==row.updated_at+120000))throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const currentKey=new Date(now).toISOString().slice(0,period==='DAILY'?10:7);
 if(periodKey>currentKey||row.updated_at>now||row.updated_at<Date.parse(day+'T00:00:00Z'))throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const current=periodKey===currentKey;
 let eligibility;
 if(row.status==='ACCEPTED')eligibility='ACCEPTED';
 else if(!current)eligibility='PERIOD_CLOSED';
 else if(row.status==='IN_FLIGHT'&&row.lease_until>now)eligibility='LEASE_ACTIVE';
 else if(row.attempts>=3)eligibility='ATTEMPTS_EXHAUSTED';
 else if(row.status==='FAILED'&&row.next_attempt_at>now)eligibility='COOLDOWN';
 else eligibility='ELIGIBLE_IF_APPLICABLE';
 return {period,periodKey,operation,severity,budget,threshold,status:row.status,attempts:row.attempts,maxAttempts:3,eligibility,updatedAt:new Date(row.updated_at).toISOString(),leaseUntil:row.lease_until?new Date(row.lease_until).toISOString():null,nextAttemptAt:row.next_attempt_at?new Date(row.next_attempt_at).toISOString():null};
}
export async function readBudgetDeliveryMonitor(db,limit=100,now=null){
 if(!db||![30,100,500].includes(limit)||(now!==null&&!time(now)))throw Error('INVALID_BUDGET_DELIVERY_SCOPE');
 const q=await db.prepare('SELECT event_key,status,attempts,lease_until,next_attempt_at,updated_at FROM research_budget_delivery_state ORDER BY updated_at DESC,event_key ASC LIMIT ?').bind(limit+1).all();
 if(!Array.isArray(q?.results)||q.results.length>limit+1)throw Error('BUDGET_DELIVERY_REPORT_INVALID');
 const asOf=now??Date.now();
 const seen=new Set(),rows=q.results.slice(0,limit).map(r=>{
  if(seen.has(r?.event_key))throw Error('BUDGET_DELIVERY_REPORT_INVALID');seen.add(r?.event_key);
  return describeBudgetDelivery(r,asOf);
 });
 return {schema:'rallybook-budget-delivery-monitor-v1',mode:'READ_ONLY_LATEST_STATES',asOf:new Date(asOf).toISOString(),limit,truncated:q.results.length>limit,rows};
}
