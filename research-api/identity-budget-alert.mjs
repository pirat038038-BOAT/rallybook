// Optional scheduled advisory alerts for recorded batch operations only.
import {readIdentityOperationUsage} from './identity-operation-usage.mjs';
export const IDENTITY_BUDGET_CRON='50 * * * *';
export function readBudgetAlertPolicy(env){
 const keys=['RESEARCH_BUDGET_DAILY_LIST','RESEARCH_BUDGET_DAILY_READ','RESEARCH_BUDGET_MONTHLY_LIST','RESEARCH_BUDGET_MONTHLY_READ'];
 const limits=keys.map(k=>{
  const v=env[k];if(v===undefined||v==='')return null;
  if(typeof v!=='string'||!/^[1-9]\d{0,9}$/.test(v)||Number(v)>1000000000)throw Error('BUDGET_ALERT_CONFIG_INVALID');
  return Number(v);
 });
 const threshold=Number(env.RESEARCH_BUDGET_WARNING_THRESHOLD??'80');
 if(![70,80,90].includes(threshold)||limits.every(v=>v===null))throw Error('BUDGET_ALERT_CONFIG_INVALID');
 return {threshold,limits};
}
export function buildBudgetNotices(report,policy,scheduledAt){
 if(!report||report.days!==90||!Array.isArray(report.rows)||typeof scheduledAt!=='string'||!Number.isFinite(Date.parse(scheduledAt))||new Date(scheduledAt).toISOString()!==scheduledAt)throw Error('BUDGET_ALERT_REPORT_INVALID');
 const day=scheduledAt.slice(0,10),month=day.slice(0,7);
 if(report.toUTC!==day||report.fromUTC>month+'-01')throw Error('BUDGET_ALERT_REPORT_INVALID');
 const notices=[];
 for(const [i,period] of ['DAILY','MONTH_TO_DATE'].entries()){
  const periodKey=i===0?day:month,rows=report.rows.filter(r=>i===0?r.dayUTC===day:r.dayUTC>=month+'-01'&&r.dayUTC<=day);
  if(!rows.length)continue;
  for(const [j,operation] of ['LIST','READ'].entries()){
   const budget=policy.limits[i*2+j];if(budget===null)continue;
   const recorded=rows.reduce((n,r)=>n+r[j===0?'listAttempts':'readAttempts'],0);
   if(!Number.isSafeInteger(recorded)||recorded<0)throw Error('BUDGET_ALERT_REPORT_INVALID');
   if(recorded*100<budget*policy.threshold)continue;
   const severity=recorded>=budget?'BUDGET_REACHED':'WARNING';
   const eventKey=['research-budget',period,periodKey,operation,severity,budget,policy.threshold].join(':');
   notices.push({schema:'rallybook-operation-budget-alert-v1',service:'sports-research',mode:'ADVISORY_RECORDED_USAGE',period,periodKey,operation,severity,recorded,budget,threshold:policy.threshold,scheduledAt,eventKey});
  }
 }
 return notices;
}
export async function sendBudgetNotice(notice,env,{fetcher=fetch,timeoutSignal=()=>AbortSignal.timeout(5000)}={}){
 let url;try{url=new URL(env.RESEARCH_BUDGET_ALERT_URL)}catch{throw Error('BUDGET_ALERT_CONFIG_INVALID')}
 const token=env.RESEARCH_BUDGET_ALERT_TOKEN;
 if(url.protocol!=='https:'||!url.hostname||url.username||url.password||url.search||url.hash||typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token)||[env.RESEARCH_API_TOKEN,env.RESEARCH_IDENTITY_MONITOR_TOKEN,env.RESEARCH_IDENTITY_ALERT_TOKEN,env.RESEARCH_BACKUP_ALERT_TOKEN].includes(token))throw Error('BUDGET_ALERT_CONFIG_INVALID');
 const {period,periodKey,operation,severity,recorded,budget,threshold,scheduledAt}=notice??{};
 if(!['DAILY','MONTH_TO_DATE'].includes(period)||!['LIST','READ'].includes(operation)||!['WARNING','BUDGET_REACHED'].includes(severity)||!Number.isSafeInteger(recorded)||recorded<0||!Number.isSafeInteger(budget)||budget<1||budget>1000000000||![70,80,90].includes(threshold)||recorded*100<budget*threshold||(recorded>=budget?'BUDGET_REACHED':'WARNING')!==severity||typeof scheduledAt!=='string'||!Number.isFinite(Date.parse(scheduledAt))||new Date(scheduledAt).toISOString()!==scheduledAt||periodKey!==scheduledAt.slice(0,period==='DAILY'?10:7))throw Error('BUDGET_ALERT_REPORT_INVALID');
 const eventKey=['research-budget',period,periodKey,operation,severity,budget,threshold].join(':');
 const body={schema:'rallybook-operation-budget-alert-v1',service:'sports-research',mode:'ADVISORY_RECORDED_USAGE',period,periodKey,operation,severity,recorded,budget,threshold,scheduledAt,eventKey};
 let response;try{response=await fetcher(url.toString(),{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token,'Idempotency-Key':eventKey},body:JSON.stringify(body),redirect:'error',signal:timeoutSignal()})}catch{throw Error('BUDGET_ALERT_DELIVERY_FAILED')}
 if(!response.ok)throw Error('BUDGET_ALERT_DELIVERY_FAILED');
 return {status:'ACCEPTED'};
}
export async function runScheduledBudgetAlerts(event,env,{read=readIdentityOperationUsage,send=sendBudgetNotice,clock=Date.now,log=code=>console.error(code)}={}){
 if(event?.cron!==IDENTITY_BUDGET_CRON)return {status:'IGNORED_CRON'};
 if(['RESEARCH_API_ENABLED','RESEARCH_IDENTITY_ENABLED','RESEARCH_IDENTITY_BACKUP_ENABLED','RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED','RESEARCH_BUDGET_ALERT_ENABLED'].some(k=>env[k]!=='1'))return {status:'DISABLED'};
 const now=clock(),scheduled=event.scheduledTime;
 if(!Number.isFinite(now)||!Number.isFinite(scheduled)||scheduled>now||now-scheduled>3600000||new Date(now).toISOString().slice(0,10)!==new Date(scheduled).toISOString().slice(0,10))return {status:'STALE_SLOT'};
 if(!env.RESEARCH_DB)throw Error('BUDGET_ALERT_STORAGE_REQUIRED');
 const policy=readBudgetAlertPolicy(env),report=await read(env.RESEARCH_DB,90,now),notices=buildBudgetNotices(report,policy,new Date(scheduled).toISOString());
 let accepted=0,failed=0,skipped=0;
 for(const notice of notices){
  try{const result=await send(notice,env);if(result?.status==='SKIPPED_CLAIM')skipped++;else if(result?.status==='ACCEPTED')accepted++;else throw Error('BUDGET_ALERT_DELIVERY_FAILED')}
  catch{failed++;log('RESEARCH_BUDGET_ALERT_DELIVERY_FAILED')}
 }
 if(failed)throw Error('BUDGET_ALERT_DELIVERY_FAILED');
 return {status:accepted?'ACCEPTED':skipped?'SKIPPED_CLAIMS':'NO_WARNING_RECORDED',accepted,failed,skipped};
}
