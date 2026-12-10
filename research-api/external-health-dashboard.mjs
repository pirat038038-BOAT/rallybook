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
 return {schema:'rallybook-external-health-dashboard-v1',asOf:new Date(now).toISOString(),from:new Date(cutoff).toISOString(),days,scanned:history.scanned,ignored:history.ignored,invalid:history.invalid,outsideWindow,future,total:rows.length,counts,noticeCounts,daily:[...byDay].map(([date,counts])=>({date,counts})).sort((a,b)=>b.date.localeCompare(a.date)),displayed:Math.min(rows.length,MAX_DISPLAY),rows:rows.slice(0,MAX_DISPLAY)};
}
const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thaiTime=x=>new Date(Date.parse(x)+7*3600000).toISOString().replace('T',' ').slice(0,19);
function table(headers,rows){return '<div class="scroll"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
export function renderExternalHistoryDashboard(s){
 const cards=statuses.map(k=>'<div class="card"><span>'+esc(k)+'</span><strong>'+esc(s.counts[k])+'</strong></div>').join('');
 const daily=table(['วันที่ไทย','No review flags','Awaiting','Review','Check failed'],s.daily.map(d=>[d.date,...statuses.map(k=>d.counts[k])]));
 const detail=table(['เริ่ม (ไทย)','เสร็จ (ไทย)','ระยะเวลา ms','สถานะ','HTTP','Error','Backup','Integrity','Notification','Notification error'],s.rows.map(r=>[thaiTime(r.startedAt),thaiTime(r.finishedAt),r.durationMs,r.status,r.httpStatus,r.errorCode,r.rows[0]?.status,r.rows[1]?.status,r.notification.status,r.notification.errorCode]));
 return '<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Rallybook | External Health History</title><style>body{font-family:system-ui,sans-serif;background:#f1f5f9;color:#14243a;margin:0}main{max-width:1280px;margin:auto;padding:24px}h1{margin-bottom:8px}p{line-height:1.6}section{background:#fff;padding:20px;margin:20px 0;border-radius:12px;border:1px solid #dbe3ed}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.card{border:1px solid #cbd5e1;border-radius:8px;padding:16px;background:#fff}.card span{font-size:12px;overflow-wrap:anywhere}.card strong{display:block;font-size:28px;margin-top:8px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;text-align:left;border-bottom:1px solid #e2e8f0;white-space:nowrap}th{background:#eef2f7}tbody tr:nth-child(even){background:#f8fafc}small{color:#475569}</style></head><body><main><h1>Rallybook Sports Research Online</h1><h2>External Monitoring History</h2><p>รายงานส่วนตัวแบบออฟไลน์ · '+esc(s.days)+' วัน · '+esc(thaiTime(s.from))+' ถึง '+esc(thaiTime(s.asOf))+' (ไทย)</p><p>จำนวนครั้งที่บันทึกในช่วง: <b>'+esc(s.total)+'</b> · ไม่ใช่ Uptime ต่อเนื่อง · รอบที่ไม่ถูกบันทึกไม่รวมในจำนวนนี้</p><div class="cards">'+cards+'</div><section><h2>คุณภาพข้อมูลนำเข้า</h2><p>สแกน '+esc(s.scanned)+' · ข้ามชื่อ/ชนิดไฟล์ '+esc(s.ignored)+' · อ่านหรือ validate ไม่ผ่าน '+esc(s.invalid)+' · นอกช่วง '+esc(s.outsideWindow)+' · เวลาในอนาคต '+esc(s.future)+'</p></section><section><h2>สรุปการแจ้งเตือน</h2>'+table(['สถานะ','จำนวน'],notifications.map(k=>[k,s.noticeCounts[k]]))+'<small>ACCEPTED คือปลายทางตอบรับ ไม่ยืนยันการอ่านของผู้รับ</small></section><section><h2>ประวัติรายวัน (เฉพาะวันที่มีข้อมูล)</h2>'+daily+'</section><section><h2>รายการตรวจล่าสุด '+esc(s.displayed)+' / '+esc(s.total)+'</h2>'+detail+'<small>ระยะเวลารวมการตรวจและแจ้งเตือน ไม่ใช่ HTTP response latency · เก็บข้อมูลส่วนตัว ห้ามเผยแพร่สู่ public repository</small></section></main></body></html>';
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
