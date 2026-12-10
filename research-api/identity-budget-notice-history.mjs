// Bounded attempt history. Never persist webhook credentials, raw errors or response bodies.
import {sendBudgetNotice} from './identity-budget-alert.mjs';
const codes=['BUDGET_ALERT_CONFIG_INVALID','BUDGET_ALERT_REPORT_INVALID','BUDGET_ALERT_DELIVERY_FAILED'];
const time=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export function normalizeBudgetNotice(n){
 const {period,periodKey,operation,severity,recorded,budget,threshold,scheduledAt}=n??{};
 if(!['DAILY','MONTH_TO_DATE'].includes(period)||!time(scheduledAt)||periodKey!==scheduledAt.slice(0,period==='DAILY'?10:7)||!['LIST','READ'].includes(operation)||!Number.isSafeInteger(recorded)||recorded<0||!Number.isSafeInteger(budget)||budget<1||budget>1000000000||![70,80,90].includes(threshold)||recorded*100<budget*threshold||severity!==(recorded>=budget?'BUDGET_REACHED':'WARNING'))throw Error('BUDGET_ALERT_REPORT_INVALID');
 return {period,periodKey,operation,severity,recorded,budget,threshold,scheduledAt};
}
export async function sendAuditedBudgetNotice(notice,env,{send=sendBudgetNotice,clock=Date.now,log=code=>console.error(code)}={}){
 const n=normalizeBudgetNotice(notice);
 const attemptedAt=new Date(clock()).toISOString();
 let status='FAILED',errorCode='BUDGET_ALERT_DELIVERY_FAILED';
 try{const result=await send(n,env);if(result?.status==='ACCEPTED'){status='ACCEPTED';errorCode=null}}
 catch(e){if(codes.includes(e?.message))errorCode=e.message}
 let history='WRITE_FAILED';
 try{
  const finishedAt=new Date(clock()).toISOString();
  if(finishedAt<attemptedAt||attemptedAt<n.scheduledAt||!env.RESEARCH_DB)throw Error('BUDGET_NOTICE_HISTORY_WRITE_FAILED');
  const q=await env.RESEARCH_DB.prepare('INSERT INTO research_budget_notice_runs(period,period_key,operation,severity,recorded,budget,threshold,scheduled_at,attempted_at,finished_at,status,error_code) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)').bind(n.period,n.periodKey,n.operation,n.severity,n.recorded,n.budget,n.threshold,n.scheduledAt,attemptedAt,finishedAt,status,errorCode).run();
  if(q?.meta?.changes!==1)throw Error('BUDGET_NOTICE_HISTORY_WRITE_FAILED');
  history='RECORDED';
 }catch{log('RESEARCH_BUDGET_NOTICE_HISTORY_WRITE_FAILED')}
 if(status==='FAILED')throw Error(errorCode);
 return {status,history};
}
export async function readBudgetNoticeRuns(db,limit=30){
 if(!db||![10,30,100,500].includes(limit))throw Error('INVALID_BUDGET_NOTICE_LIMIT');
 const q=await db.prepare('SELECT id,period,period_key,operation,severity,recorded,budget,threshold,scheduled_at,attempted_at,finished_at,status,error_code FROM research_budget_notice_runs ORDER BY id DESC LIMIT ?').bind(limit).all();
 if(!Array.isArray(q?.results)||q.results.length>limit)throw Error('BUDGET_NOTICE_HISTORY_READ_FAILED');
 let previous=Infinity;
 const rows=q.results.map(r=>{
  if(!r||!Number.isSafeInteger(r.id)||r.id<1||r.id>=previous||!time(r.attempted_at)||!time(r.finished_at)||r.attempted_at<r.scheduled_at||r.finished_at<r.attempted_at||!['ACCEPTED','FAILED'].includes(r.status)||(r.status==='ACCEPTED'?r.error_code!==null:!codes.includes(r.error_code)))throw Error('BUDGET_NOTICE_HISTORY_READ_FAILED');
  previous=r.id;
  return {id:r.id,...normalizeBudgetNotice({period:r.period,periodKey:r.period_key,operation:r.operation,severity:r.severity,recorded:r.recorded,budget:r.budget,threshold:r.threshold,scheduledAt:r.scheduled_at}),attemptedAt:r.attempted_at,finishedAt:r.finished_at,status:r.status,errorCode:r.error_code};
 });
 return {schema:'rallybook-budget-notice-history-v1',limit,retention:500,rows};
}
