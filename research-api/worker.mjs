import {recordCachePerformance,readCachePerformance} from './identity-cache-performance.mjs';
import {readBudgetDeliveryMonitor} from './identity-budget-delivery-monitor.mjs';
import {sendClaimedBudgetNotice} from './identity-budget-delivery.mjs';
import {sendAuditedBudgetNotice,readBudgetNoticeRuns} from './identity-budget-notice-history.mjs';
import {IDENTITY_BUDGET_CRON,runScheduledBudgetAlerts} from './identity-budget-alert.mjs';
import {getCachedIdentityInventory} from './identity-inventory-cache.mjs';
import {runMeteredIdentityBatch,readIdentityOperationUsage} from './identity-operation-usage.mjs';
import {verifyIdentityBatch} from './identity-integrity-batch.mjs';
import {reviewIdentityRetentionIntegrity} from './identity-retention-check.mjs';
import {previewIdentityRetention} from './identity-retention.mjs';
import {runAuditedIdentityHealth,readIdentityHealthRuns} from './identity-health-history.mjs';
import {IDENTITY_HEALTH_CRON,readIdentityCompletionHealth} from './identity-health.mjs';
import {sendAuditedIdentityNotice,readIdentityNoticeRuns} from './identity-notice-history.mjs';
import {runAuditedIdentityJob,readIdentityJobRuns} from './identity-job-history.mjs';
import {runIdentityWithNotice} from './identity-alert.mjs';
import {IDENTITY_BACKUP_CRON,runScheduledIdentityBackup,loadIdentityBackup,listIdentityBackups,IDENTITY_INTEGRITY_CRON,runScheduledIdentityIntegrity,auditIdentityBackups} from './identity-backup.mjs';
import {handleIdentityRequest} from './identity.mjs';
import {runBackupWithFailureNotice} from './backup-alert.mjs';
import {runAuditedBackup,readBackupRuns,listResearchBackups,loadResearchBackup,reviewBackupCoverage,previewBackupRetention,auditBackupIntegrity,INTEGRITY_CRON,runScheduledIntegrityAudit,readIntegrityRuns} from './backup.mjs';
import {consoleHTML,consoleJS} from './console.mjs';
import {consoleCSS} from './console-style.mjs';
// Independent research-only API prototype. Not mounted in the existing public website.
// Single-owner bearer authentication; never embed the token in static HTML.
// D1 binding RESEARCH_DB and secret RESEARCH_API_TOKEN required.
const statisticalMethodVersion='ridge-walk-forward-v1.1',registryMaxBytes=512000,unifiedMaxSize=1000000;
function validDate(v){return typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;}
function validateWorkspace(doc){
 if(!doc||doc.schema!==1||doc.kind!=='rallybook-sports-research'||!Array.isArray(doc.rows)||doc.rows.length>100)throw Error('รูปแบบไฟล์ไม่ถูกต้อง');
 return doc.rows.map(row=>{if(!Array.isArray(row)||row.length!==15||!row.slice(0,10).every(v=>typeof v==='string'&&v.length<=2000)||!['football','tennis','basketball','volleyball','badminton'].includes(row[0])||!['A','B'].includes(row[8])||!['5','10','15','20','25','all'].includes(row[7]))throw Error('ข้อมูลรายงานไม่ถูกต้อง');
 const [n,w,d,l,p]=row.slice(10);if(![n,w,d,l].every(v=>Number.isSafeInteger(v)&&v>=0)||w+d+l!==n||(n===0?p!==null:!Number.isFinite(p)||Math.abs(p-100*w/n)>1e-8))throw Error('สถิติรายงานไม่สอดคล้อง');return row.slice()});
}
function validateRegistryBackup(raw){
 if(typeof raw!=='string'||raw.length>registryMaxBytes)throw Error('ไฟล์ใหญ่เกินขีดจำกัด');
 const doc=JSON.parse(raw);
 if(!doc||doc.schema!=='rallybook-model-experiments-v1'||!Array.isArray(doc.records)||doc.records.length>50)throw Error('รูปแบบประวัติไม่ถูกต้อง');
 const str=v=>typeof v==='string'&&v.length<=500,finite=v=>typeof v==='number'&&Number.isFinite(v),date=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&validDate(v),count=v=>Number.isSafeInteger(v)&&v>=0&&v<=365;
 const metricsLabels=['Selected Ridge','Training mean','Previous day'],featureLabels=['Previous day mean','Previous 3-day mean','Previous 7-day mean'];
 return doc.records.map(r=>{
  if(!r||r.version!==statisticalMethodVersion||typeof r.stamp!=='string'||r.stamp.length>40||!Number.isFinite(Date.parse(r.stamp))||!Array.isArray(r.context)||r.context.length!==12||!Array.isArray(r.range)||r.range.length!==2||!r.range.every(date)||r.range[0]>r.range[1]||!date(r.holdoutLast)||![r.n,r.validationN,r.holdoutN].every(count)||r.validationN<10||r.holdoutN<10)throw Error('ข้อมูลการทดลองไม่ถูกต้อง');
  const c=r.context;
  if(!['football','tennis','basketball','volleyball','badminton'].includes(c[0])||![c[1],c[2],c[3],c[5]].every(str)||!Number.isInteger(c[4])||c[4]<1||c[4]>20||!['a','b','total','margin'].includes(c[6])||![30,45,60].includes(c[7])||!['mae','rmse'].includes(c[8])||![.1,1,10].includes(c[9])||!date(c[10])||!date(c[11])||c[10]>=c[11]||c[11]>r.holdoutLast||r.range[0]>c[10]||r.holdoutLast>r.range[1]||c[7]+r.validationN+r.holdoutN!==r.n)throw Error('ขอบเขตการทดลองไม่ถูกต้อง');
  if(!Array.isArray(r.metrics)||r.metrics.length!==3||!r.metrics.every((m,i)=>m&&m.label===metricsLabels[i]&&m.n===r.holdoutN&&[m.mae,m.rmse,m.bias].every(finite)&&m.mae>=0&&m.rmse>=0))throw Error('ค่าประเมินโมเดลไม่ถูกต้อง');
  if(!Array.isArray(r.features)||r.features.length!==3||!r.features.every((v,i)=>v&&v.label===featureLabels[i]&&[v.meanAbs,v.meanSigned].every(finite)&&v.meanAbs>=0&&Math.abs(v.meanSigned)<=v.meanAbs+1e-8))throw Error('ข้อมูลตัวแปรไม่ถูกต้อง');
  const lower=r.metrics.slice(1).filter(m=>r.metrics[0][c[8]]<m[c[8]]).length,review=lower===2?'LOWER_THAN_BOTH':lower===1?'LOWER_THAN_ONE':'NOT_LOWER_THAN_BASELINES';
  if(r.review!==review)throw Error('สถานะเปรียบเทียบไม่ตรงกับข้อมูล');
  return {version:r.version,stamp:r.stamp,context:c.slice(),range:r.range.slice(),holdoutLast:r.holdoutLast,n:r.n,validationN:r.validationN,holdoutN:r.holdoutN,metrics:r.metrics.map(m=>({label:m.label,n:m.n,mae:m.mae,rmse:m.rmse,bias:m.bias})),features:r.features.map(v=>({label:v.label,meanAbs:v.meanAbs,meanSigned:v.meanSigned})),review};
 });
}
function decodeUnifiedWorkspace(raw){
 if(typeof raw!=='string'||raw.length>unifiedMaxSize)throw Error('ข้อมูลเกิน 3 MB');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-unified-research-v1'||typeof d.savedAt!=='string'||d.savedAt.length>40||!Number.isFinite(Date.parse(d.savedAt)))throw Error('รูปแบบ Workspace ไม่ถูกต้อง');
 const reports=validateWorkspace(d.reports),experiments=validateRegistryBackup(JSON.stringify(d.experiments));
 return {savedAt:d.savedAt,reports,experiments};
}

function normalizePayload(raw){
 const d=decodeUnifiedWorkspace(raw);
 return JSON.stringify({schema:'rallybook-unified-research-v1',savedAt:d.savedAt,reports:{schema:1,kind:'rallybook-sports-research',rows:d.reports},experiments:{schema:'rallybook-model-experiments-v1',records:d.experiments}});
}
function authorized(header,secret){
 if(typeof secret!=='string'||!/^[A-Za-z0-9_-]{43,128}$/.test(secret))return false;
 if(typeof header!=='string'||!header.startsWith('Bearer '))return false;
 const v=header.slice(7);if(v.length!==secret.length)return false;
 let diff=0;for(let i=0;i<secret.length;i++)diff|=v.charCodeAt(i)^secret.charCodeAt(i);return diff===0;
}
function expectedRevision(value){if(typeof value!=='string'||!/^(0|[1-9]\d{0,14})$/.test(value))return null;return Number(value)}
async function readBoundedBody(req){
 const rawLength=req.headers.get('Content-Length');
 if(rawLength!==null&&(!/^\d+$/.test(rawLength)||Number(rawLength)>unifiedMaxSize))throw Error('BODY_TOO_LARGE');
 if(!req.body)throw Error('EMPTY_BODY');
 const reader=req.body.getReader(),parts=[];let n=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>unifiedMaxSize){await reader.cancel();throw Error('BODY_TOO_LARGE')}parts.push(value)}}finally{reader.releaseLock()}
 const bytes=new Uint8Array(n);let offset=0;for(const part of parts){bytes.set(part,offset);offset+=part.byteLength}return new TextDecoder('utf-8',{fatal:true}).decode(bytes);
}
const reply=(status,data,extra={})=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...extra}});
async function handleResearchRequest(req,env,readBody=readBoundedBody){
 const path=new URL(req.url).pathname;
 const cachePerformancePath=path==='/api/research/identity-backups/cache-performance';
 const budgetDeliveryMonitorPath=path==='/api/research/identity-backups/budget-delivery-state';
 const budgetNoticeRunsPath=path==='/api/research/identity-backups/budget-notice-runs';
 const identityOperationUsagePath=path==='/api/research/identity-backups/operation-usage';
 const identityIntegrityBatchPath=path==='/api/research/identity-backups/integrity-batch';
 const identityRetentionCheckPath=path==='/api/research/identity-backups/retention-check';
 const identityRetentionPath=path==='/api/research/identity-backups/retention';
 const identityHealthRunsPath=path==='/api/research/identity-backups/health-runs';
 const identityHealthPath=path==='/api/research/identity-backups/health';
 const identityNoticeRunsPath=path==='/api/research/identity-backups/notice-runs';
 const identityJobRunsPath=path==='/api/research/identity-backups/job-runs';
 const identityIntegrityPath=path==='/api/research/identity-backups/integrity';
 const identityBackupMatch=path.match(/^\/api\/research\/identity-backups\/(football|tennis|basketball|volleyball|badminton)\/(\d{4}-\d{2}-\d{2})(?:\/([1-9]\d{0,14}))?$/);
 const identityMatch=path.match(/^\/api\/research\/identity-mapping\/(football|tennis|basketball|volleyball|badminton)(?:\/(history)(?:\/([1-9]\d{0,14}))?)?$/);
 const historyPath=path==='/api/research/workspace/history',historyMatch=path.match(/^\/api\/research\/workspace\/history\/([1-9]\d{0,14})$/);
 const backupMatch=path.match(/^\/api\/research\/backups\/(\d{4}-\d{2}-\d{2})(?:\/([1-9]\d{0,14}))?$/);
 const backupReview=path==='/api/research/backups/review',backupRuns=path==='/api/research/backups/runs',backupRetention=path==='/api/research/backups/retention',backupIntegrity=path==='/api/research/backups/integrity',integrityRuns=path==='/api/research/backups/integrity-runs';
 if(path!=='/api/research/workspace'&&!identityMatch&&!identityBackupMatch&&!identityIntegrityPath&&!identityJobRunsPath&&!identityNoticeRunsPath&&!identityHealthPath&&!identityHealthRunsPath&&!identityRetentionPath&&!identityRetentionCheckPath&&!identityIntegrityBatchPath&&!identityOperationUsagePath&&!budgetNoticeRunsPath&&!budgetDeliveryMonitorPath&&!cachePerformancePath&&!historyPath&&!historyMatch&&!backupMatch&&!backupReview&&!backupRuns&&!backupRetention&&!backupIntegrity&&!integrityRuns)return reply(404,{error:'NOT_FOUND'});
 if(env.RESEARCH_API_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
 if(new URL(req.url).protocol!=='https:')return reply(403,{error:'HTTPS_REQUIRED'});
 const authHeader=req.headers.get('Authorization');
 // Optional dedicated read-only monitor credential. Never grant access to other routes.
 const monitorAuthorized=identityHealthPath&&req.method==='GET'&&env.RESEARCH_IDENTITY_MONITOR_TOKEN!==env.RESEARCH_API_TOKEN&&authorized(authHeader,env.RESEARCH_IDENTITY_MONITOR_TOKEN);
 if(!authorized(authHeader,env.RESEARCH_API_TOKEN)&&!monitorAuthorized)return reply(401,{error:'UNAUTHORIZED'},{'WWW-Authenticate':'Bearer'});
 if(cachePerformancePath){
  if(['RESEARCH_IDENTITY_ENABLED','RESEARCH_IDENTITY_BACKUP_ENABLED','RESEARCH_IDENTITY_CACHE_PERFORMANCE_ENABLED'].some(k=>env[k]!=='1'))return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const days=new URL(req.url).searchParams.get('days')??'30';
  if(!['7','30','90'].includes(days))return reply(400,{error:'INVALID_CACHE_PERFORMANCE_SCOPE'});
  if(!env.RESEARCH_DB)return reply(503,{error:'CACHE_PERFORMANCE_READ_FAILED'});
  try{return reply(200,await readCachePerformance(env.RESEARCH_DB,Number(days)))}catch{return reply(503,{error:'CACHE_PERFORMANCE_READ_FAILED'})}
 }
 if(budgetDeliveryMonitorPath){
  if(['RESEARCH_IDENTITY_ENABLED','RESEARCH_IDENTITY_BACKUP_ENABLED','RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED','RESEARCH_BUDGET_DELIVERY_STATE_ENABLED'].some(k=>env[k]!=='1'))return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const limit=new URL(req.url).searchParams.get('limit')??'100';
  if(!['30','100','500'].includes(limit))return reply(400,{error:'INVALID_BUDGET_DELIVERY_SCOPE'});
  if(!env.RESEARCH_DB)return reply(503,{error:'BUDGET_DELIVERY_REPORT_INVALID'});
  try{return reply(200,await readBudgetDeliveryMonitor(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'BUDGET_DELIVERY_REPORT_INVALID'})}
 }
 if(budgetNoticeRunsPath){
  if(['RESEARCH_IDENTITY_ENABLED','RESEARCH_IDENTITY_BACKUP_ENABLED','RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED','RESEARCH_BUDGET_NOTICE_HISTORY_ENABLED'].some(k=>env[k]!=='1'))return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const limit=new URL(req.url).searchParams.get('limit')??'30';
  if(!['10','30','100','500'].includes(limit))return reply(400,{error:'INVALID_BUDGET_NOTICE_LIMIT'});
  if(!env.RESEARCH_DB)return reply(503,{error:'BUDGET_NOTICE_HISTORY_READ_FAILED'});
  try{return reply(200,await readBudgetNoticeRuns(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'BUDGET_NOTICE_HISTORY_READ_FAILED'})}
 }
 if(identityOperationUsagePath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||env.RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const days=new URL(req.url).searchParams.get('days')??'30';
  if(!['7','30','90'].includes(days))return reply(400,{error:'INVALID_OPERATION_USAGE_SCOPE'});
  if(!env.RESEARCH_DB)return reply(503,{error:'OPERATION_USAGE_STORAGE_REQUIRED'});
  try{return reply(200,await readIdentityOperationUsage(env.RESEARCH_DB,Number(days)))}catch{return reply(503,{error:'OPERATION_USAGE_READ_FAILED'})}
 }
 if(identityIntegrityBatchPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const params=new URL(req.url).searchParams,sport=params.get('sport'),days=params.get('keepDays')??'90',offset=params.get('offset')??'0',inventoryId=params.get('inventoryId'),cache=params.get('cache')??'0';
  if(!['0','1'].includes(cache)||!['football','tennis','basketball','volleyball','badminton'].includes(sport)||!['30','60','90','180','365'].includes(days)||!/^(0|[1-9][0-9]{0,3})$/.test(offset)||Number(offset)>5000||Number(offset)%10!==0||(offset==='0'?inventoryId!==null:!inventoryId||!/^[a-f0-9]{64}$/.test(inventoryId)))return reply(400,{error:'INVALID_INTEGRITY_BATCH_SCOPE'});
  if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)return reply(503,{error:'IDENTITY_BACKUP_BINDINGS_REQUIRED'});
  if(env.RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED==='1'&&!env.RESEARCH_DB)return reply(503,{error:'OPERATION_USAGE_STORAGE_REQUIRED'});
  try{
   const useCache=cache==='1'&&env.RESEARCH_IDENTITY_INVENTORY_CACHE_ENABLED==='1';
   const run=bucket=>verifyIdentityBatch(bucket,sport,Number(days),Number(offset),inventoryId,Date.now(),useCache?{preview:(binding,keepDays,now)=>getCachedIdentityInventory(env.RESEARCH_IDENTITY_BACKUP_BUCKET,binding,sport,keepDays,Number(offset),now,previewIdentityRetention)}:{});
   const result=env.RESEARCH_IDENTITY_OPERATION_USAGE_ENABLED==='1'?await runMeteredIdentityBatch(env.RESEARCH_IDENTITY_BACKUP_BUCKET,env.RESEARCH_DB,sport,run):{...await run(env.RESEARCH_IDENTITY_BACKUP_BUCKET),usageHistory:'DISABLED'};
   return reply(200,await recordCachePerformance(result,env,sport));
  }catch(e){
   if(e?.message==='INVENTORY_CHANGED')return reply(409,{error:'INVENTORY_CHANGED'});
   if(e?.message==='INVALID_INTEGRITY_BATCH_SCOPE')return reply(400,{error:'INVALID_INTEGRITY_BATCH_SCOPE'});
   return reply(503,{error:['IDENTITY_RETENTION_SCAN_LIMIT','IDENTITY_RETENTION_LIST_BUDGET'].includes(e?.message)?e.message:'INTEGRITY_BATCH_FAILED'});
  }
 }
 if(identityRetentionCheckPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const params=new URL(req.url).searchParams,sport=params.get('sport'),days=params.get('keepDays')??'90';
  if(!['football','tennis','basketball','volleyball','badminton'].includes(sport)||!['30','60','90','180','365'].includes(days))return reply(400,{error:'INVALID_RETENTION_CHECK_SCOPE'});
  if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)return reply(503,{error:'IDENTITY_BACKUP_BINDINGS_REQUIRED'});
  try{return reply(200,await reviewIdentityRetentionIntegrity(env.RESEARCH_IDENTITY_BACKUP_BUCKET,sport,Number(days)))}catch(e){return reply(503,{error:['IDENTITY_RETENTION_SCAN_LIMIT','IDENTITY_RETENTION_LIST_BUDGET'].includes(e?.message)?e.message:'IDENTITY_RETENTION_CHECK_FAILED'})}
 }
 if(identityRetentionPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const days=new URL(req.url).searchParams.get('keepDays')??'90';
  if(!['30','60','90','180','365'].includes(days))return reply(400,{error:'INVALID_IDENTITY_RETENTION_POLICY'});
  if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)return reply(503,{error:'IDENTITY_BACKUP_BINDINGS_REQUIRED'});
  try{return reply(200,await previewIdentityRetention(env.RESEARCH_IDENTITY_BACKUP_BUCKET,Number(days)))}catch(e){return reply(503,{error:['IDENTITY_RETENTION_SCAN_LIMIT','IDENTITY_RETENTION_LIST_BUDGET'].includes(e?.message)?e.message:'IDENTITY_RETENTION_LIST_FAILED'})}
 }
 if(identityHealthRunsPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||env.RESEARCH_IDENTITY_HEALTH_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const limit=new URL(req.url).searchParams.get('limit')??'30';
  if(!['10','30','100'].includes(limit))return reply(400,{error:'INVALID_HEALTH_HISTORY_QUERY'});
  if(!env.RESEARCH_DB)return reply(503,{error:'HEALTH_STORAGE_UNAVAILABLE'});
  try{return reply(200,await readIdentityHealthRuns(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'HEALTH_STORAGE_UNAVAILABLE'})}
 }
 if(identityHealthPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||env.RESEARCH_IDENTITY_HEALTH_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const days=new URL(req.url).searchParams.get('days')??'3';
  if(!['1','3','7'].includes(days))return reply(400,{error:'INVALID_HEALTH_WINDOW'});
  if(!env.RESEARCH_DB)return reply(503,{error:'HEALTH_STORAGE_UNAVAILABLE'});
  try{return reply(200,await readIdentityCompletionHealth(env.RESEARCH_DB,env,Number(days)))}catch{return reply(503,{error:'HEALTH_STORAGE_UNAVAILABLE'})}
 }
 if(identityNoticeRunsPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const limit=new URL(req.url).searchParams.get('limit')??'30';
  if(!['10','30','100'].includes(limit))return reply(400,{error:'INVALID_NOTICE_HISTORY_QUERY'});
  if(!env.RESEARCH_DB)return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'});
  try{return reply(200,await readIdentityNoticeRuns(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'})}
 }
 if(identityJobRunsPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const params=new URL(req.url).searchParams,kind=params.get('kind')??'backup',limit=params.get('limit')??'30';
  if(!['backup','integrity'].includes(kind)||!['10','30','100'].includes(limit))return reply(400,{error:'INVALID_JOB_HISTORY_QUERY'});
  if(kind==='integrity'&&env.RESEARCH_IDENTITY_INTEGRITY_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(!env.RESEARCH_DB)return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'});
  try{return reply(200,await readIdentityJobRuns(env.RESEARCH_DB,kind,Number(limit)))}catch{return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'})}
 }
 if(identityIntegrityPath){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1'||env.RESEARCH_IDENTITY_INTEGRITY_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  const days=new URL(req.url).searchParams.get('days')??'3';
  if(!['1','3','7'].includes(days))return reply(400,{error:'INVALID_AUDIT_WINDOW'});
  if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)return reply(503,{error:'BACKUP_STORAGE_UNAVAILABLE'});
  try{return reply(200,await auditIdentityBackups(env.RESEARCH_IDENTITY_BACKUP_BUCKET,Number(days)))}catch{return reply(503,{error:'AUDIT_UNAVAILABLE'})}
 }
 if(identityBackupMatch){
  if(env.RESEARCH_IDENTITY_ENABLED!=='1'||env.RESEARCH_IDENTITY_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  if(!validDate(identityBackupMatch[2]))return reply(400,{error:'INVALID_BACKUP_DATE'});
  if(!env.RESEARCH_IDENTITY_BACKUP_BUCKET)return reply(503,{error:'BACKUP_STORAGE_UNAVAILABLE'});
  try{
   if(!identityBackupMatch[3])return reply(200,await listIdentityBackups(env.RESEARCH_IDENTITY_BACKUP_BUCKET,identityBackupMatch[1],identityBackupMatch[2]));
   const data=await loadIdentityBackup(env.RESEARCH_IDENTITY_BACKUP_BUCKET,identityBackupMatch[1],identityBackupMatch[2],Number(identityBackupMatch[3]));
   return data?reply(200,data):reply(404,{error:'BACKUP_NOT_FOUND'});
  }catch{return reply(503,{error:'BACKUP_UNAVAILABLE_OR_INVALID'})}
 }
 if(identityMatch)return handleIdentityRequest(req,env,identityMatch[1],{reply,readBody,expectedRevision},identityMatch[2]?(identityMatch[3]??'list'):null);
 if(integrityRuns){
  if(env.RESEARCH_BACKUP_ENABLED!=='1'||env.RESEARCH_INTEGRITY_AUDIT_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  if(!env.RESEARCH_DB)return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'});
  const limit=new URL(req.url).searchParams.get('limit')??'30';
  if(!['10','30','60'].includes(limit))return reply(400,{error:'INVALID_INTEGRITY_LIMIT'});
  try{return reply(200,await readIntegrityRuns(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'})}
 }
 if(backupRuns){
  if(env.RESEARCH_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  if(!env.RESEARCH_DB)return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'});
  const limit=new URL(req.url).searchParams.get('limit')??'30';
  if(!['10','30','100'].includes(limit))return reply(400,{error:'INVALID_RUN_LIMIT'});
  try{return reply(200,await readBackupRuns(env.RESEARCH_DB,Number(limit)))}catch{return reply(503,{error:'AUDIT_STORAGE_UNAVAILABLE'})}
 }
 if(backupMatch||backupReview||backupRetention||backupIntegrity){
  if(env.RESEARCH_BACKUP_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
  if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
  if(backupMatch&&!validDate(backupMatch[1]))return reply(400,{error:'INVALID_BACKUP_DATE'});
  if(!env.RESEARCH_BACKUP_BUCKET)return reply(503,{error:'BACKUP_STORAGE_UNAVAILABLE'});
  try{
   if(backupIntegrity){const days=new URL(req.url).searchParams.get('days')??'3';if(!['1','3','7'].includes(days))return reply(400,{error:'INVALID_INTEGRITY_WINDOW'});return reply(200,await auditBackupIntegrity(env.RESEARCH_BACKUP_BUCKET,Number(days),normalizePayload))}
   if(backupRetention){const days=new URL(req.url).searchParams.get('days')??'90';if(!['30','60','90','180'].includes(days))return reply(400,{error:'INVALID_RETENTION_POLICY'});return reply(200,await previewBackupRetention(env.RESEARCH_BACKUP_BUCKET,Number(days)))}
   if(backupReview){const days=new URL(req.url).searchParams.get('days')??'7';if(!['7','14','30'].includes(days))return reply(400,{error:'INVALID_REVIEW_WINDOW'});return reply(200,await reviewBackupCoverage(env.RESEARCH_BACKUP_BUCKET,Number(days)))}
   if(!backupMatch[2])return reply(200,{dayUTC:backupMatch[1],backups:await listResearchBackups(env.RESEARCH_BACKUP_BUCKET,backupMatch[1])});
   const item=await loadResearchBackup(env.RESEARCH_BACKUP_BUCKET,backupMatch[1],Number(backupMatch[2]),normalizePayload);
   return item?reply(200,item):reply(404,{error:'BACKUP_NOT_FOUND'});
  }catch{return reply(503,{error:'BACKUP_UNAVAILABLE_OR_INVALID'})}
 }
 if(!env.RESEARCH_DB)return reply(503,{error:'STORAGE_UNAVAILABLE'});
 // No CORS headers; authenticated same-origin or direct API clients only.
 try{
  const db=env.RESEARCH_DB;
  if(historyPath||historyMatch){
   if(req.method!=='GET')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET'});
   if(historyPath){
    const res=await db.prepare('SELECT revision, updated_at, archived_at FROM research_workspace_history ORDER BY revision DESC LIMIT 10').all();
    if(!Array.isArray(res?.results))return reply(503,{error:'STORAGE_UNAVAILABLE'});
    return reply(200,{history:res.results.map(r=>({revision:r.revision,updatedAt:r.updated_at,archivedAt:r.archived_at})),retention:10});
   }
   const row=await db.prepare('SELECT revision, payload, updated_at, archived_at FROM research_workspace_history WHERE revision = ?').bind(Number(historyMatch[1])).first();
   if(!row)return reply(404,{error:'REVISION_NOT_FOUND'});
   return reply(200,{revision:row.revision,updatedAt:row.updated_at,archivedAt:row.archived_at,workspace:JSON.parse(normalizePayload(row.payload))});
  }

  if(req.method==='GET'){
   const row=await db.prepare('SELECT revision, payload, updated_at FROM research_workspace WHERE id = 1').first();
   if(!row)return reply(200,{revision:0,workspace:null});
   return reply(200,{revision:row.revision,updatedAt:row.updated_at,workspace:JSON.parse(normalizePayload(row.payload))});
  }
  if(req.method!=='PUT')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET, PUT'});
  if(!/^application\/json(?:\s*;|$)/i.test(req.headers.get('Content-Type')||''))return reply(415,{error:'JSON_REQUIRED'});
  const expected=expectedRevision(req.headers.get('X-Research-Revision'));if(expected===null)return reply(428,{error:'REVISION_REQUIRED'});
  let payload;
  try{payload=normalizePayload(await readBody(req))}catch(e){return reply(e.message==='BODY_TOO_LARGE'?413:400,{error:e.message==='BODY_TOO_LARGE'?'BODY_TOO_LARGE':'INVALID_WORKSPACE'})}
  if(new TextEncoder().encode(payload).length>unifiedMaxSize)return reply(413,{error:'BODY_TOO_LARGE'});
  const stamp=new Date().toISOString();
  const result=expected===0?
   await db.prepare('INSERT INTO research_workspace (id,revision,payload,updated_at) VALUES (1,1,?,?) ON CONFLICT(id) DO NOTHING').bind(payload,stamp).run():
   await db.prepare('UPDATE research_workspace SET revision=revision+1,payload=?,updated_at=? WHERE id=1 AND revision=?').bind(payload,stamp,expected).run();
  if(result?.meta?.changes===0)return reply(409,{error:'REVISION_CONFLICT',action:'reload before retry'});
  if(result?.meta?.changes!==1)return reply(503,{error:'STORAGE_UNAVAILABLE'});
  return reply(expected===0?201:200,{revision:expected+1,updatedAt:stamp});
 }catch{return reply(503,{error:'STORAGE_UNAVAILABLE'})}
}

function serveResearchConsole(req,env){
 const url=new URL(req.url),path=url.pathname;
 if(!['/research-workspace','/research-workspace/client.js','/research-workspace/style.css'].includes(path))return null;
 if(env.RESEARCH_API_ENABLED!=='1'||env.RESEARCH_CONSOLE_ENABLED!=='1')return reply(404,{error:'NOT_FOUND'});
 if(url.protocol!=='https:')return reply(403,{error:'HTTPS_REQUIRED'});
 if(req.method!=='GET'&&req.method!=='HEAD')return reply(405,{error:'METHOD_NOT_ALLOWED'},{Allow:'GET, HEAD'});
 const script=path.endsWith('/client.js'),style=path.endsWith('/style.css'),body=script?consoleJS:style?consoleCSS:consoleHTML;
 return new Response(req.method==='HEAD'?null:body,{status:200,headers:{
 'Content-Type':script?'application/javascript; charset=utf-8':style?'text/css; charset=utf-8':'text/html; charset=utf-8',
 'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
 'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
 'X-Frame-Options':'DENY','Permissions-Policy':'camera=(), microphone=(), geolocation=()'
 }});
}
export default {fetch(request,env){return serveResearchConsole(request,env)||handleResearchRequest(request,env)},async scheduled(event,env){if(event.cron===IDENTITY_BUDGET_CRON){await runScheduledBudgetAlerts(event,env,env.RESEARCH_BUDGET_DELIVERY_STATE_ENABLED==='1'?{send:sendClaimedBudgetNotice}:env.RESEARCH_BUDGET_NOTICE_HISTORY_ENABLED==='1'?{send:sendAuditedBudgetNotice}:{});return}if(event.cron===IDENTITY_HEALTH_CRON){await runAuditedIdentityHealth(event,env);return}if(event.cron===IDENTITY_INTEGRITY_CRON){await runIdentityWithNotice(event,env,'integrity',{run:(e,v)=>runAuditedIdentityJob(e,v,'integrity',{run:runScheduledIdentityIntegrity}),notify:sendAuditedIdentityNotice});return}if(event.cron===IDENTITY_BACKUP_CRON){await runIdentityWithNotice(event,env,'backup',{run:(e,v)=>runAuditedIdentityJob(e,v,'backup',{run:runScheduledIdentityBackup}),notify:sendAuditedIdentityNotice});return}if(event.cron===INTEGRITY_CRON){await runScheduledIntegrityAudit(event,env,normalizePayload);return}await runBackupWithFailureNotice(event,env,normalizePayload,{run:runAuditedBackup})}};

