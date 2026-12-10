// Run outside the research Worker, with a dedicated read-only health token.
// Node.js 22+. No dependency on D1 or Cloudflare bindings.
import {pathToFileURL} from 'node:url';
import {runExternalHealthNotice} from './external-health-alert.mjs';
import {runExternalHistorySave} from './external-health-history.mjs';
import {runExternalRecovery} from './external-health-recovery.mjs';
const kinds=['backup','integrity'],times={backup:'20:30',integrity:'21:00'};
const states=['VERIFIED','NO_MAPPING','REVIEW_REQUIRED','FAILED','AWAITING_COMPLETION','NO_COMPLETION_RECORDED','DISABLED'];
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export function monitorConfig(env){
 let url;try{url=new URL(env.RESEARCH_MONITOR_ORIGIN)}catch{throw Error('MONITOR_CONFIG_INVALID')}
 if(url.protocol!=='https:'||url.username||url.password||url.search||url.hash||url.pathname!=='/'||!url.hostname)throw Error('MONITOR_CONFIG_INVALID');
 const token=env.RESEARCH_IDENTITY_MONITOR_TOKEN;
 if(typeof token!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(token))throw Error('MONITOR_CONFIG_INVALID');
 if(!['0','1',undefined].includes(env.RESEARCH_MONITOR_EXPECT_INTEGRITY))throw Error('MONITOR_CONFIG_INVALID');
 return {url:url.origin+'/api/research/identity-backups/health?days=1',token,expectIntegrity:env.RESEARCH_MONITOR_EXPECT_INTEGRITY!=='0'};
}
export function evaluateHealth(d,now,{expectIntegrity=true}={}){
 if(!Number.isFinite(now)||!d||d.schema!=='rallybook-identity-completion-health-v1'||d.days!==1||d.graceMinutes!==30||!validTime(d.asOf)||Math.abs(now-Date.parse(d.asOf))>300000||!Array.isArray(d.rows)||d.rows.length!==2||!d.counts)throw Error('MONITOR_INVALID_OR_STALE_REPORT');
 const at=Date.parse(d.asOf),today=d.asOf.slice(0,10),dayUTC=new Date(Date.parse(today+'T00:00:00Z')-(at<Date.parse(today+'T20:30:00Z')?86400000:0)).toISOString().slice(0,10);
 const counts=Object.fromEntries(states.map(s=>[s,0])),review=[],rows=[];
 for(const [i,r] of d.rows.entries()){
  const kind=kinds[i],scheduledAt=dayUTC+'T'+times[kind]+':00.000Z',deadlineAt=new Date(Date.parse(scheduledAt)+30*60000).toISOString();
  if(!r||r.kind!==kind||r.dayUTC!==dayUTC||r.scheduledAt!==scheduledAt||r.deadlineAt!==deadlineAt||!states.includes(r.status))throw Error('MONITOR_INVALID_OR_STALE_REPORT');
  if(r.status==='DISABLED'){if(r.attempts!==null||r.finishedAt!==null)throw Error('MONITOR_INVALID_OR_STALE_REPORT')}
  else if(['AWAITING_COMPLETION','NO_COMPLETION_RECORDED'].includes(r.status)){
   if(r.attempts!==0||r.finishedAt!==null||r.status!==(at<Date.parse(deadlineAt)?'AWAITING_COMPLETION':'NO_COMPLETION_RECORDED'))throw Error('MONITOR_INVALID_OR_STALE_REPORT');
  }else{
   const allowed=kind==='backup'?['VERIFIED','NO_MAPPING','FAILED']:['VERIFIED','REVIEW_REQUIRED','FAILED'];
   if(!allowed.includes(r.status)||!Number.isSafeInteger(r.attempts)||r.attempts<1||!validTime(r.finishedAt)||Date.parse(r.finishedAt)<Date.parse(scheduledAt)||Date.parse(r.finishedAt)>at+300000)throw Error('MONITOR_INVALID_OR_STALE_REPORT');
  }
  counts[r.status]++;
  if((kind==='backup'||expectIntegrity)&&['FAILED','REVIEW_REQUIRED','NO_COMPLETION_RECORDED','DISABLED'].includes(r.status))review.push({kind,status:r.status});
  rows.push({kind,status:r.status,attempts:r.attempts});
 }
 if(states.some(s=>counts[s]!==d.counts[s]))throw Error('MONITOR_INVALID_OR_STALE_REPORT');
 const pending=rows.some(r=>(r.kind==='backup'||expectIntegrity)&&r.status==='AWAITING_COMPLETION');
 return {status:review.length?'REVIEW_REQUIRED':pending?'AWAITING_COMPLETION':'NO_REVIEW_FLAGS',dayUTC,review,rows};
}
async function boundedJSON(res){
 const length=res.headers.get('content-length');
 if(length!==null&&(!/^\d+$/.test(length)||Number(length)>65536))throw Error('MONITOR_RESPONSE_TOO_LARGE');
 if(!res.body)throw Error('MONITOR_INVALID_OR_STALE_REPORT');
 const reader=res.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});let bytes=0,raw='';
 try{
  for(;;){const {done,value}=await reader.read();if(done)break;bytes+=value.byteLength;if(bytes>65536){await reader.cancel();throw Error('MONITOR_RESPONSE_TOO_LARGE')}raw+=decoder.decode(value,{stream:true})}
  raw+=decoder.decode();
 }finally{reader.releaseLock()}
 try{return JSON.parse(raw)}catch{throw Error('MONITOR_INVALID_OR_STALE_REPORT')}
}
export async function runExternalMonitor(env,{fetcher=fetch,clock=Date.now,timeout=()=>AbortSignal.timeout(15000),read=boundedJSON}={}){
 let config;try{config=monitorConfig(env)}catch{return {status:'CHECK_FAILED',errorCode:'MONITOR_CONFIG_INVALID'}}
 let response;
 try{response=await fetcher(config.url,{method:'GET',headers:{Authorization:'Bearer '+config.token,Accept:'application/json'},redirect:'error',cache:'no-store',signal:timeout()})}catch{return {status:'CHECK_FAILED',errorCode:'MONITOR_NETWORK_OR_TIMEOUT'}}
 if(!response.ok)return {status:'CHECK_FAILED',errorCode:'MONITOR_HTTP_FAILURE',httpStatus:response.status};
 try{return evaluateHealth(await read(response),clock(),config)}catch(e){return {status:'CHECK_FAILED',errorCode:e.message==='MONITOR_RESPONSE_TOO_LARGE'?e.message:'MONITOR_INVALID_OR_STALE_REPORT'}}
}
export async function runMonitorAndAlert(env,{monitor=runExternalMonitor,notify=runExternalHealthNotice,saveHistory=runExternalHistorySave,recover=runExternalRecovery,clock=Date.now}={}){
 const started=clock();
 let result;
 try{result=await monitor(env)}catch{result={status:'CHECK_FAILED',errorCode:'MONITOR_UNEXPECTED_FAILURE'}}
 let notice;
 try{notice=await notify(result,env)}catch{notice={status:'FAILED',errorCode:'ALERT_DELIVERY_FAILED'}}
 let recovery;
 try{recovery=await recover(result,env)}catch{recovery={status:'FAILED',errorCode:'RECOVERY_OPERATION_FAILED'}}
 let history;
 try{history=await saveHistory(env,result,notice,started,clock())}catch{history={status:'FAILED',errorCode:'HISTORY_WRITE_FAILED'}}
 // Preserve existing check/review exit codes; flag lost history on otherwise normal checks.
 const exitCode=result.status==='CHECK_FAILED'?2:result.status==='REVIEW_REQUIRED'?1:(history.status==='FAILED'||recovery.status==='FAILED'||recovery.journalStatus==='FAILED')?2:0;
 return {result,notice,recovery,history,exitCode};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{
  const {result,notice,recovery,history,exitCode}=await runMonitorAndAlert(process.env);
  console.log(JSON.stringify({result,notice,recovery,history}));
  process.exitCode=exitCode;
 }catch{console.error('MONITOR_UNEXPECTED_FAILURE');process.exitCode=2}
}
