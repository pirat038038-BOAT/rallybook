// Private offline recovery journal report. No network requests or state changes.
import {opendir,open,writeFile} from 'node:fs/promises';
import {constants} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {buildRecoveryJournalRecord} from './external-recovery-journal.mjs';
const MAX_FILES=30000,MAX_BYTES=8192,MAX_DISPLAY=1000;
const pattern=/^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-\d{3}Z-[a-f0-9-]{36}\.json$/;
const outcomes=['FAILURE_TRACKED','RECOVERY_PENDING','DELIVERY_FAILED','RECEIVER_ACCEPTED','ACCEPTED_CLEAR_FAILED','PENDING_SUPERSEDED'];
const validTime=s=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString()===s;
export function parseJournalRecord(raw,name){
 if(typeof raw!=='string'||raw.length>MAX_BYTES||!pattern.test(name))throw Error('INVALID_JOURNAL_RECORD');
 const d=JSON.parse(raw);
 if(!d||d.schema!=='rallybook-external-recovery-journal-v1'||!validTime(d.recordedAt)||!name.startsWith(d.recordedAt.replace(/[:.]/g,'-')+'-'))throw Error('INVALID_JOURNAL_RECORD');
 const record=buildRecoveryJournalRecord({...d,phase:d.outcome==='FAILURE_TRACKED'?'FAILED':'PENDING'},d.outcome,Date.parse(d.recordedAt));
 if(Object.keys(record).some(k=>record[k]!==d[k]))throw Error('INVALID_JOURNAL_RECORD');
 return record;
}
async function* scanDir(dir){
 const handle=await opendir(dir);
 for await(const entry of handle)yield {name:entry.name,regular:entry.isFile()};
}
async function readBounded(path){
 const file=await open(path,constants.O_RDONLY|(constants.O_NOFOLLOW??0)|(constants.O_NONBLOCK??0));
 try{
  const st=await file.stat();if(!st.isFile()||st.size<1||st.size>MAX_BYTES)throw Error('INVALID_JOURNAL_SIZE');
  const buf=Buffer.alloc(MAX_BYTES+1);let n=0;
  while(n<buf.length){const {bytesRead}=await file.read(buf,n,buf.length-n,null);if(!bytesRead)break;n+=bytesRead}
  if(n>MAX_BYTES)throw Error('INVALID_JOURNAL_SIZE');
  return new TextDecoder('utf-8',{fatal:true}).decode(buf.subarray(0,n));
 }finally{await file.close()}
}
export async function loadIncidentJournal(dir,{scan=scanDir,read=readBounded,joinPath=join}={}){
 if(typeof dir!=='string'||!dir.trim()||dir.length>4096)throw Error('INCIDENT_REPORT_CONFIG_INVALID');
 const records=[];let scanned=0,ignored=0,invalid=0;
 for await(const entry of scan(dir)){
  if(++scanned>MAX_FILES)throw Error('INCIDENT_REPORT_SCAN_LIMIT');
  if(!entry?.regular||typeof entry.name!=='string'||!pattern.test(entry.name)){ignored++;continue}
  try{records.push(parseJournalRecord(await read(joinPath(dir,entry.name)),entry.name))}catch{invalid++}
 }
 return {records,scanned,ignored,invalid};
}
export function summarizeIncidentJournal(history,days=30,now=Date.now()){
 if(![7,30,90,365].includes(days)||!Number.isFinite(now)||!Array.isArray(history?.records)||history.records.length>MAX_FILES)throw Error('INCIDENT_REPORT_CONFIG_INVALID');
 const from=now-days*86400000,groups=new Map(),daily=new Map(),counts=Object.fromEntries(outcomes.map(k=>[k,0]));
 let future=0,outsideWindow=0,total=0;
 for(const r of history.records){
  const at=Date.parse(r.recordedAt);
  if(!Number.isFinite(at)||!outcomes.includes(r.outcome)||typeof r.incidentKey!=='string')throw Error('INVALID_JOURNAL_RECORD');
  if(at>now){future++;continue}
  const inWindow=at>=from;
  if(!inWindow)outsideWindow++;
  else{
   total++;counts[r.outcome]++;
   const date=new Date(at+7*3600000).toISOString().slice(0,10);
   if(!daily.has(date))daily.set(date,{date,counts:Object.fromEntries(outcomes.map(k=>[k,0]))});
   daily.get(date).counts[r.outcome]++;
  }
  if(!groups.has(r.incidentKey))groups.set(r.incidentKey,{incidentKey:r.incidentKey,firstFailedAt:r.firstFailedAt,lastFailedAt:r.lastFailedAt,lastRecordedAt:r.recordedAt,events:[],windowEvents:0});
  const g=groups.get(r.incidentKey);g.events.push(r);if(inWindow)g.windowEvents++;
  if(r.lastFailedAt>g.lastFailedAt)g.lastFailedAt=r.lastFailedAt;
  if(r.recordedAt>g.lastRecordedAt)g.lastRecordedAt=r.recordedAt;
 }
 const summaryStates=['FAILURE_OBSERVED','PENDING_OR_INCOMPLETE','DELIVERY_FAILURE_OBSERVED','ACCEPTED_CLEAR_FAILURE_OBSERVED','RECEIVER_ACCEPTANCE_OBSERVED','SUPERSEDED_OBSERVED','CONFLICTING_EVIDENCE'];
 const groupCounts=Object.fromEntries(summaryStates.map(k=>[k,0])),incidents=[];
 for(const g of groups.values()){
  if(!g.windowEvents)continue;
  const eventKeys=new Set(g.events.map(r=>r.eventKey).filter(Boolean));
  const recoveries=g.events.filter(r=>r.eventKey);
  const variants=new Set(recoveries.map(r=>JSON.stringify([r.lastFailedAt,r.recoveredAt,r.responseStatus,r.classification])));
  const accepted=g.events.filter(r=>r.outcome==='RECEIVER_ACCEPTED');
  const clearFailed=g.events.filter(r=>r.outcome==='ACCEPTED_CLEAR_FAILED');
  const superseded=g.events.some(r=>r.outcome==='PENDING_SUPERSEDED');
  const deliveryFailed=g.events.filter(r=>r.outcome==='DELIVERY_FAILED');
  // Do not invent an ordering for equal timestamps or contradictory terminal evidence.
  const conflict=eventKeys.size>1||variants.size>1||(accepted.length>0&&superseded)||recoveries.some(r=>r.lastFailedAt!==g.lastFailedAt);
  let status;
  if(conflict)status='CONFLICTING_EVIDENCE';
  else if(superseded)status='SUPERSEDED_OBSERVED';
  else if(accepted.length)status='RECEIVER_ACCEPTANCE_OBSERVED';
  else if(clearFailed.length)status='ACCEPTED_CLEAR_FAILURE_OBSERVED';
  else if(deliveryFailed.length)status='DELIVERY_FAILURE_OBSERVED';
  else if(recoveries.length)status='PENDING_OR_INCOMPLETE';
  else status='FAILURE_OBSERVED';
  groupCounts[status]++;
  const recovery=conflict?null:recoveries[0]??null;
  incidents.push({incidentKey:g.incidentKey,firstFailedAt:g.firstFailedAt,lastFailedAt:g.lastFailedAt,lastRecordedAt:g.lastRecordedAt,recoveredAt:recovery?.recoveredAt??null,responseStatus:recovery?.responseStatus??null,classification:recovery?.classification??null,status,events:g.events.length,windowEvents:g.windowEvents,pendingRecords:g.events.filter(r=>r.outcome==='RECOVERY_PENDING').length,deliveryFailureRecords:deliveryFailed.length,acceptedRecords:accepted.length+clearFailed.length});
 }
 incidents.sort((a,b)=>b.lastRecordedAt.localeCompare(a.lastRecordedAt)||a.incidentKey.localeCompare(b.incidentKey));
 return {schema:'rallybook-external-incident-report-v1',asOf:new Date(now).toISOString(),from:new Date(from).toISOString(),days,scanned:history.scanned,ignored:history.ignored,invalid:history.invalid,future,outsideWindow,total,counts,groupCounts,incidentTotal:incidents.length,displayed:Math.min(incidents.length,MAX_DISPLAY),incidents:incidents.slice(0,MAX_DISPLAY),daily:[...daily.values()].sort((a,b)=>b.date.localeCompare(a.date))};
}
const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thai=x=>x?new Date(Date.parse(x)+7*3600000).toISOString().replace('T',' ').slice(0,19):'—';
function table(headers,rows){return '<div class="scroll"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
export function renderIncidentDashboard(s){
 const totals=table(['เหตุการณ์ที่บันทึก','จำนวน'],outcomes.map(k=>[k,s.counts[k]]));
 const groups=table(['หลักฐานที่พบต่อกลุ่ม','จำนวน'],Object.entries(s.groupCounts));
 const daily=table(['วันที่ไทย',...outcomes],s.daily.map(d=>[d.date,...outcomes.map(k=>d.counts[k])]));
 const detail=table(['เริ่มพบ (ไทย)','ล้มเหลวล่าสุด (ไทย)','พบรายงานอีกครั้ง (ไทย)','หลักฐาน','Response','Classification','เหตุการณ์ในช่วง','เหตุการณ์ทั้งหมดที่พบ','Pending records','Delivery failure records','Acceptance records'],s.incidents.map(r=>[thai(r.firstFailedAt),thai(r.lastFailedAt),thai(r.recoveredAt),r.status,r.responseStatus,r.classification,r.windowEvents,r.events,r.pendingRecords,r.deliveryFailureRecords,r.acceptedRecords]));
 return '<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Rallybook | Private Incident Journal</title><style>body{font-family:system-ui,sans-serif;background:#edf2f7;color:#14243a;margin:0}main{max-width:1280px;margin:auto;padding:24px}section{background:#fff;padding:20px;margin:18px 0;border:1px solid #dbe3ed;border-radius:10px}p{line-height:1.6}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;border-bottom:1px solid #e2e8f0;text-align:left;white-space:nowrap}th{background:#e8eef7}tbody tr:nth-child(even){background:#f8fafc}</style></head><body><main><h1>Rallybook Sports Research Online</h1><h2>Private Incident &amp; Recovery Journal</h2><p>รายงานออฟไลน์ '+esc(s.days)+' วัน · '+esc(thai(s.from))+' ถึง '+esc(thai(s.asOf))+' (ไทย) · เหตุการณ์ในช่วง '+esc(s.total)+' · กลุ่มที่มีเหตุการณ์ในช่วง '+esc(s.incidentTotal)+'</p><p>สแกน '+esc(s.scanned)+' · ข้าม '+esc(s.ignored)+' · ไม่ผ่าน '+esc(s.invalid)+' · ก่อนช่วง '+esc(s.outsideWindow)+' · เวลาในอนาคต '+esc(s.future)+'</p><section><h2>Event counts</h2>'+totals+'</section><section><h2>Incident evidence summary</h2><p>สรุปจากหลักฐานที่บันทึกทั้งหมดของกลุ่มที่มีเหตุการณ์ในช่วง ไม่ใช่สถานะสด · ไม่มีรายการยืนยันไม่ได้แปลว่าไม่เกิดเหตุการณ์ · ปลายทางตอบรับไม่ได้ยืนยันการอ่าน</p>'+groups+'</section><section><h2>Daily event trend</h2>'+daily+'</section><section><h2>Incident details '+esc(s.displayed)+' / '+esc(s.incidentTotal)+'</h2>'+detail+'<p>จำนวน record ไม่ใช่จำนวนการส่งจริงที่ยืนยันแล้ว · ไม่ใช่ Downtime หรือ Uptime ต่อเนื่อง · ห้ามเผยแพร่รายงานบน public repository</p></section></main></body></html>';
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{
  const dir=process.env.RESEARCH_EXTERNAL_RECOVERY_DIR,path=process.env.RESEARCH_EXTERNAL_INCIDENT_REPORT_PATH,days=Number(process.env.RESEARCH_EXTERNAL_INCIDENT_REPORT_DAYS??'30');
  if(typeof dir!=='string'||!dir.trim()||typeof path!=='string'||!path.trim()||path.length>4096||!path.toLowerCase().endsWith('.html')||![7,30,90,365].includes(days))throw Error('INCIDENT_REPORT_CONFIG_INVALID');
  const s=summarizeIncidentJournal(await loadIncidentJournal(join(dir,'incident-journal')),days);
  await writeFile(path,renderIncidentDashboard(s),{encoding:'utf8',flag:'wx',mode:0o600});
  console.log(JSON.stringify({status:'REPORT_CREATED',events:s.total,incidents:s.incidentTotal,invalid:s.invalid}));
 }catch{console.error('EXTERNAL_INCIDENT_DASHBOARD_FAILED');process.exitCode=2}
}
