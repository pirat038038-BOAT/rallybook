// Generate a private, standalone HTML dashboard without contacting the monitored Worker.
import {opendir,open,writeFile} from 'node:fs/promises';
import {constants} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {buildExternalHealthRecord} from './external-health-history.mjs';
const MAX_FILES=12000,MAX_BYTES=16384,MAX_DISPLAY=2000;
const namePattern=/^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d{3}Z-[a-f0-9-]{36}\.json$/;
const statuses=['NO_REVIEW_FLAGS','AWAITING_COMPLETION','REVIEW_REQUIRED','CHECK_FAILED'];
const notifications=['ACCEPTED','FAILED','DISABLED','NOT_REQUIRED'];
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export function parseExternalHistoryRecord(raw,name){
 if(typeof raw!=='string'||raw.length>MAX_BYTES||!namePattern.test(name))throw Error('INVALID_HISTORY_RECORD');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-external-health-record-v1'||!validTime(d.startedAt)||!validTime(d.finishedAt)||!name.startsWith(d.startedAt.replace(/[:.]/g,'-')+'-'))throw Error('INVALID_HISTORY_RECORD');
 const row=buildExternalHealthRecord(d,d.notification,Date.parse(d.startedAt),Date.parse(d.finishedAt));
 if(d.durationMs!==row.durationMs||d.errorCode!==row.errorCode||d.httpStatus!==row.httpStatus||d.dayUTC!==row.dayUTC||!Array.isArray(d.rows)||!Array.isArray(d.review)||d.rows.length!==row.rows.length||d.review.length!==row.review.length||d.notification.errorCode!==row.notification.errorCode)throw Error('INVALID_HISTORY_RECORD');
 return row;
}
async function* scanDirectory(dir){
 const handle=await opendir(dir);
 for await(const entry of handle)yield {name:entry.name,regular:entry.isFile()};
}
async function readBoundedRecord(path){
 const file=await open(path,constants.O_RDONLY|(constants.O_NOFOLLOW??0));
 try{
  const st=await file.stat();if(!st.isFile()||st.size<1||st.size>MAX_BYTES)throw Error('INVALID_HISTORY_SIZE');
  const buf=Buffer.alloc(MAX_BYTES+1);let offset=0;
  while(offset<buf.length){const {bytesRead}=await file.read(buf,offset,buf.length-offset,null);if(!bytesRead)break;offset+=bytesRead}
  if(offset>MAX_BYTES)throw Error('INVALID_HISTORY_SIZE');
  return new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,offset));
 }finally{await file.close()}
}
export async function loadExternalHistory(dir,{scan=scanDirectory,read=readBoundedRecord,joinPath=join}={}){
 if(typeof dir!=='string'||!dir.trim()||dir.length>4096)throw Error('DASHBOARD_CONFIG_INVALID');
 const records=[];let scanned=0,ignored=0,invalid=0;
 for await(const entry of scan(dir)){
  if(++scanned>MAX_FILES)throw Error('DASHBOARD_SCAN_LIMIT');
  if(!entry?.regular||typeof entry.name!=='string'||!namePattern.test(entry.name)){ignored++;continue}
  try{records.push(parseExternalHistoryRecord(await read(joinPath(dir,entry.name)),entry.name))}catch{invalid++}
 }
 records.sort((a,b)=>b.startedAt.localeCompare(a.startedAt)||b.finishedAt.localeCompare(a.finishedAt));
 return {records,scanned,ignored,invalid};
}

// Scheduled observation coverage, not continuous uptime. Only matured hourly slots
// are counted; delayed runs outside the 15-minute matching window stay unmatched.

// Reconstruct observed check-failure episodes from mature scheduled slots.
// A valid report after an unknown slot is not a confirmed adjacent recovery.
export function analyzeObservedIncidents(slots){
 if(!Array.isArray(slots)||slots.length>8760)throw Error('INVALID_INCIDENT_SCOPE');
 const episodes=[];let active=null,previous=null;
 for(const s of slots){
  if(!s||!Number.isFinite(s.slot)||!['MISSING','AMBIGUOUS','CHECK_FAILED','VALID_RESPONSE'].includes(s.status)||(previous!==null&&s.slot!==previous+3600000))throw Error('INVALID_INCIDENT_SCOPE');
  previous=s.slot;
  if(s.status==='CHECK_FAILED'){
   if(!active)active={firstFailedAt:new Date(s.slot).toISOString(),lastFailedAt:null,failedSlots:0,unknownSlots:0,recoveredAt:null,classification:'OPEN_OBSERVED_FAILURE'};
   active.lastFailedAt=new Date(s.slot).toISOString();active.failedSlots++;
  }else if(active){
   if(s.status==='VALID_RESPONSE'){
    active.recoveredAt=new Date(s.slot).toISOString();
    active.classification=active.unknownSlots?'RESPONSE_AFTER_GAP':'ADJACENT_RESPONSE_RECOVERY';
    episodes.push(active);active=null;
   }else active.unknownSlots++;
  }
 }
 if(active){
  active.classification=active.unknownSlots?'UNRESOLVED_WITH_GAP':'OPEN_OBSERVED_FAILURE';
  episodes.push(active);
 }
 const counts={ADJACENT_RESPONSE_RECOVERY:0,RESPONSE_AFTER_GAP:0,OPEN_OBSERVED_FAILURE:0,UNRESOLVED_WITH_GAP:0};
 let maxFailedSlots=0;
 for(const e of episodes){counts[e.classification]++;maxFailedSlots=Math.max(maxFailedSlots,e.failedSlots)}
 return {total:episodes.length,counts,maxFailedSlots,displayed:Math.min(episodes.length,500),episodes:episodes.slice(-500).reverse()};
}

export function summarizeAvailability(records,days,now){
 if(!Array.isArray(records)||records.length>MAX_FILES||![7,30,90,365].includes(days)||!Number.isFinite(now))throw Error('DASHBOARD_CONFIG_INVALID');
 const HOUR=3600000,OFFSET=45*60000,GRACE=15*60000,from=now-days*86400000;
 const first=Math.ceil((from-OFFSET)/HOUR)*HOUR+OFFSET,last=Math.floor((now-GRACE-OFFSET)/HOUR)*HOUR+OFFSET;
 const slots=new Map();
 for(let t=first;t<=last;t+=HOUR)slots.set(t,[]);
 let unmatched=0,pending=0;
 for(const r of records){
  const start=Date.parse(r.startedAt);
  if(!Number.isFinite(start)||!statuses.includes(r.status))throw Error('INVALID_HISTORY_RECORD');
  if(start<from||start>now)continue;
  const slot=Math.floor((start-OFFSET)/HOUR)*HOUR+OFFSET;
  if(slot<from||start>=slot+GRACE){unmatched++;continue}
  if(slot>last){pending++;continue}
  if(!slots.has(slot)){unmatched++;continue}
  slots.get(slot).push(r);
 }
 const counts={observed:0,missing:0,ambiguous:0,validResponse:0,checkFailed:0,noReview:0,awaiting:0,reviewRequired:0};
 const daily=new Map(),incidentSlots=[];
 let duplicateAttempts=0,longestMissingRun=0,missingRun=0,longestFailedRun=0,failedRun=0;
 for(const [slot,attempts] of slots){
  const date=new Date(slot+7*HOUR).toISOString().slice(0,10);
  if(!daily.has(date))daily.set(date,{date,expected:0,observed:0,missing:0,ambiguous:0,validResponse:0,checkFailed:0});
  const day=daily.get(date);day.expected++;
  if(!attempts.length){incidentSlots.push({slot,status:'MISSING'});counts.missing++;day.missing++;missingRun++;failedRun=0;longestMissingRun=Math.max(longestMissingRun,missingRun);continue}
  missingRun=0;counts.observed++;day.observed++;
  // Multiple attempts cannot reliably be assigned to the scheduler rather than manual runs.
  if(attempts.length!==1){incidentSlots.push({slot,status:'AMBIGUOUS'});duplicateAttempts+=attempts.length-1;counts.ambiguous++;day.ambiguous++;failedRun=0;continue}
  const status=attempts[0].status;
  incidentSlots.push({slot,status:status==='CHECK_FAILED'?'CHECK_FAILED':'VALID_RESPONSE'});
  if(status==='CHECK_FAILED'){counts.checkFailed++;day.checkFailed++;failedRun++;longestFailedRun=Math.max(longestFailedRun,failedRun)}
  else{
   counts.validResponse++;day.validResponse++;failedRun=0;
   if(status==='NO_REVIEW_FLAGS')counts.noReview++;
   else if(status==='AWAITING_COMPLETION')counts.awaiting++;
   else counts.reviewRequired++;
  }
 }
 const expected=slots.size,classified=counts.validResponse+counts.checkFailed,pct=(a,b)=>b?100*a/b:null;
 return {expected,...counts,classified,duplicateAttempts,unmatched,pending,longestMissingRun,longestFailedRun,coveragePct:pct(counts.observed,expected),validResponsePct:pct(counts.validResponse,classified),noReviewPct:pct(counts.noReview,classified),daily:[...daily.values()].reverse(),matchingWindowMinutes:15,incidents:analyzeObservedIncidents(incidentSlots)};
}

export function summarizeExternalHistory(history,days=30,now=Date.now()){
 if(![7,30,90,365].includes(days)||!Number.isFinite(now)||!Array.isArray(history?.records)||history.records.length>MAX_FILES)throw Error('DASHBOARD_CONFIG_INVALID');
 const cutoff=now-days*86400000;
 const counts=Object.fromEntries(statuses.map(s=>[s,0])),noticeCounts=Object.fromEntries(notifications.map(s=>[s,0])),byDay=new Map(),rows=[];
 let outsideWindow=0,future=0;
 for(const r of history.records){
  const at=Date.parse(r.startedAt);
  if(!Number.isFinite(at)||!statuses.includes(r.status)||!notifications.includes(r.notification?.status))throw Error('INVALID_HISTORY_RECORD');
  if(at>now){future++;continue}
  if(at<cutoff){outsideWindow++;continue}
  counts[r.status]++;noticeCounts[r.notification.status]++;rows.push(r);
  const day=new Date(at+7*3600000).toISOString().slice(0,10);
  if(!byDay.has(day))byDay.set(day,Object.fromEntries(statuses.map(s=>[s,0])));
  byDay.get(day)[r.status]++;
 }
 rows.sort((a,b)=>b.startedAt.localeCompare(a.startedAt)||b.finishedAt.localeCompare(a.finishedAt));
 return {schema:'rallybook-external-health-dashboard-v1',asOf:new Date(now).toISOString(),from:new Date(cutoff).toISOString(),days,scanned:history.scanned,ignored:history.ignored,invalid:history.invalid,outsideWindow,future,total:rows.length,counts,noticeCounts,daily:[...byDay].map(([date,counts])=>({date,counts})).sort((a,b)=>b.date.localeCompare(a.date)),availability:summarizeAvailability(history.records,days,now),displayed:Math.min(rows.length,MAX_DISPLAY),rows:rows.slice(0,MAX_DISPLAY)};
}
const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thaiTime=x=>new Date(Date.parse(x)+7*3600000).toISOString().replace('T',' ').slice(0,19);
function table(headers,rows){return '<div class="scroll"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
export function renderExternalHistoryDashboard(s){
 const a=s.availability,pct=v=>v===null?'—':v.toFixed(2)+'%';
 const availability=table(['ตัวชี้วัด','ผล'],[
  ['รอบตามแผนที่พ้นเวลารอ',a.expected],['รอบที่พบข้อมูล',a.observed],['Coverage',pct(a.coveragePct)],['ไม่พบข้อมูล',a.missing],['รอบซ้ำ/กำกวม',a.ambiguous],['รอบที่จำแนกได้',a.classified],['ตอบรายงานที่ผ่านการตรวจสอบ',a.validResponse],['สัดส่วนรายงานผ่านการตรวจสอบ / รอบที่จำแนกได้',pct(a.validResponsePct)],['ตรวจไม่สำเร็จ',a.checkFailed],['No review flags / รอบที่จำแนกได้',pct(a.noReviewPct)],['ข้อมูลไม่ตรงรอบ',a.unmatched],['รอบปัจจุบันยังไม่ครบเวลารอ',a.pending],['จำนวนรายการซ้ำเพิ่มเติม',a.duplicateAttempts],['รอบไม่พบข้อมูลติดต่อกันสูงสุด',a.longestMissingRun],['รอบตรวจไม่สำเร็จติดต่อกันสูงสุด',a.longestFailedRun]]);
 const coverageDaily=table(['วันที่ไทย','คาดหวัง','พบ','ขาด','กำกวม','รายงานผ่าน','ตรวจไม่สำเร็จ'],a.daily.map(d=>[d.date,d.expected,d.observed,d.missing,d.ambiguous,d.validResponse,d.checkFailed]));
 const i=a.incidents;
 const incidentSummary=table(['ตัวชี้วัด','จำนวน'],[['กลุ่มผลตรวจไม่สำเร็จ',i.total],['พบรายงานในรอบถัดไปโดยไม่ขาดข้อมูล',i.counts.ADJACENT_RESPONSE_RECOVERY],['พบรายงานหลังช่วงข้อมูลขาด/กำกวม',i.counts.RESPONSE_AFTER_GAP],['ยังไม่มีรายงานผ่านในช่วงที่วิเคราะห์',i.counts.OPEN_OBSERVED_FAILURE],['ยังสรุปไม่ได้และมีช่วงข้อมูลขาด',i.counts.UNRESOLVED_WITH_GAP],['จำนวนรอบล้มเหลวสูงสุดต่อกลุ่ม',i.maxFailedSlots]]);
 const incidentDetail=table(['รอบแรกไม่สำเร็จ (ไทย)','รอบสุดท้ายไม่สำเร็จ (ไทย)','จำนวนรอบไม่สำเร็จ','รอบไม่ทราบผล','รอบพบรายงานอีกครั้ง (ไทย)','สถานะ'],i.episodes.map(e=>[thaiTime(e.firstFailedAt),thaiTime(e.lastFailedAt),e.failedSlots,e.unknownSlots,e.recoveredAt?thaiTime(e.recoveredAt):'—',e.classification]));
 const cards=statuses.map(k=>'<div class="card"><span>'+esc(k)+'</span><strong>'+esc(s.counts[k])+'</strong></div>').join('');
 const daily=table(['วันที่ไทย','No review flags','Awaiting','Review','Check failed'],s.daily.map(d=>[d.date,...statuses.map(k=>d.counts[k])]));
 const detail=table(['เริ่ม (ไทย)','เสร็จ (ไทย)','ระยะเวลา ms','สถานะ','HTTP','Error','Backup','Integrity','Notification','Notification error'],s.rows.map(r=>[thaiTime(r.startedAt),thaiTime(r.finishedAt),r.durationMs,r.status,r.httpStatus,r.errorCode,r.rows[0]?.status,r.rows[1]?.status,r.notification.status,r.notification.errorCode]));
 return '<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Rallybook | External Health History</title><style>body{font-family:system-ui,sans-serif;background:#f1f5f9;color:#14243a;margin:0}main{max-width:1280px;margin:auto;padding:24px}h1{margin-bottom:8px}p{line-height:1.6}section{background:#fff;padding:20px;margin:20px 0;border-radius:12px;border:1px solid #dbe3ed}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.card{border:1px solid #cbd5e1;border-radius:8px;padding:16px;background:#fff}.card span{font-size:12px;overflow-wrap:anywhere}.card strong{display:block;font-size:28px;margin-top:8px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;text-align:left;border-bottom:1px solid #e2e8f0;white-space:nowrap}th{background:#eef2f7}tbody tr:nth-child(even){background:#f8fafc}small{color:#475569}</style></head><body><main><h1>Rallybook Sports Research Online</h1><h2>External Monitoring History</h2><p>รายงานส่วนตัวแบบออฟไลน์ · '+esc(s.days)+' วัน · '+esc(thaiTime(s.from))+' ถึง '+esc(thaiTime(s.asOf))+' (ไทย)</p><p>จำนวนครั้งที่บันทึกในช่วง: <b>'+esc(s.total)+'</b> · ไม่ใช่ Uptime ต่อเนื่อง · รอบที่ไม่ถูกบันทึกไม่รวมในจำนวนนี้</p><div class="cards">'+cards+'</div><section><h2>Scheduled Monitoring Coverage &amp; Observed Availability</h2><p>ประเมินรอบนาทีที่ 45 ทุกชั่วโมง โดยจับคู่เวลาเริ่มภายใน 15 นาที และนับเฉพาะรอบที่ครบเวลารอแล้ว · ไม่พบประวัติไม่ได้แปลว่าเว็บไซต์ล่ม · รอบซ้ำไม่ใช้คำนวณอัตราการตอบรายงาน · อัตรานี้ไม่ใช่ Uptime ต่อเนื่องหรือ SLA · การรันแบบ Manual ที่ตรงช่วงเวลาอาจถูกนับเป็นรอบตามแผน</p>'+availability+'<h3>Coverage รายวัน รวมวันที่ไม่มีข้อมูล</h3>'+coverageDaily+'</section><section><h2>Observed Incident &amp; Recovery Analysis</h2><p>ตรวจจับกลุ่ม CHECK_FAILED และการพบรายงานที่ผ่านการตรวจสอบอีกครั้ง · การตอบรายงานไม่รับรองว่า Integrity ผ่านหรือเว็บไซต์ทุกหน้ากลับมาปกติ · ช่วงที่ข้อมูลหายหรือกำกวมแยกเป็นสถานะไม่แน่นอน · ไม่ใช่เวลาเริ่มหรือสิ้นสุด Downtime จริง · แสดงล่าสุด '+esc(i.displayed)+' / '+esc(i.total)+' กลุ่ม</p>'+incidentSummary+incidentDetail+'</section><section><h2>คุณภาพข้อมูลนำเข้า</h2><p>สแกน '+esc(s.scanned)+' · ข้ามชื่อ/ชนิดไฟล์ '+esc(s.ignored)+' · อ่านหรือ validate ไม่ผ่าน '+esc(s.invalid)+' · นอกช่วง '+esc(s.outsideWindow)+' · เวลาในอนาคต '+esc(s.future)+'</p></section><section><h2>สรุปการแจ้งเตือน</h2>'+table(['สถานะ','จำนวน'],notifications.map(k=>[k,s.noticeCounts[k]]))+'<small>ACCEPTED คือปลายทางตอบรับ ไม่ยืนยันการอ่านของผู้รับ</small></section><section><h2>ประวัติรายวัน (เฉพาะวันที่มีข้อมูล)</h2>'+daily+'</section><section><h2>รายการตรวจล่าสุด '+esc(s.displayed)+' / '+esc(s.total)+'</h2>'+detail+'<small>ระยะเวลารวมการตรวจและแจ้งเตือน ไม่ใช่ HTTP response latency · เก็บข้อมูลส่วนตัว ห้ามเผยแพร่สู่ public repository</small></section></main></body></html>';
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{
  const dir=process.env.RESEARCH_EXTERNAL_HISTORY_DIR,path=process.env.RESEARCH_EXTERNAL_DASHBOARD_PATH,days=Number(process.env.RESEARCH_EXTERNAL_DASHBOARD_DAYS??'30');
  if(typeof path!=='string'||!path.trim()||path.length>4096||!path.toLowerCase().endsWith('.html')||![7,30,90,365].includes(days))throw Error('DASHBOARD_CONFIG_INVALID');
  const s=summarizeExternalHistory(await loadExternalHistory(dir),days);
  await writeFile(path,renderExternalHistoryDashboard(s),{encoding:'utf8',flag:'wx',mode:0o600});
  console.log(JSON.stringify({status:'REPORT_CREATED',records:s.total,invalid:s.invalid,displayed:s.displayed}));
 }catch{console.error('EXTERNAL_HEALTH_DASHBOARD_FAILED');process.exitCode=2}
}
