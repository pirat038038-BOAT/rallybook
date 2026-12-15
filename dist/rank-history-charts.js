(()=>{'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const canonical=u=>String(u||'').split('?')[0].replace(/\/?$/,'/'),memo=new Map();
const iso=d=>d.toISOString().slice(0,10),shift=(s,n)=>{const d=new Date(s+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return iso(d)};
async function get(path){if(!memo.has(path)){const request=window.RallybookHubCore?.get?window.RallybookHubCore.get(path):fetch(path).then(async r=>{if(!r.ok)throw Error('HTTP '+r.status);const b=await r.arrayBuffer();return JSON.parse(new TextDecoder().decode(new Uint8Array(b)[0]===31?await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer():b))});memo.set(path,request.catch(e=>{memo.delete(path);throw e}))}return memo.get(path)}
function periods(year,period,today){const result=[];if(period==='month'){for(let m=1;m<=12;m++){const start=year+'-'+String(m).padStart(2,'0')+'-01';if(start>today)break;const next=new Date(start+'T00:00:00Z');next.setUTCMonth(next.getUTCMonth()+1);result.push({start,end:iso(next)>today?today:shift(iso(next),-1),label:String(m).padStart(2,'0')+'/'+year})}}else{let start=year+'-01-01';const d=new Date(start+'T00:00:00Z');start=shift(start,-(d.getUTCDay()+6)%7);while(start<=today&&start<=year+'-12-31'){const end=shift(start,6);result.push({start,end:end>today?today:end,label:start.slice(8)+'/'+start.slice(5,7)});start=shift(start,7)}}return result}
// Index each immutable archive array once; shared by every player and year.
const publicationIndexes=new WeakMap(),expectedIndexes=new WeakMap();
function rankDateBound(dates,value,inclusive=false){
 let lo=0,hi=dates.length;
 while(lo<hi){const mid=(lo+hi)>>>1;if(dates[mid]<value||(inclusive&&dates[mid]===value))lo=mid+1;else hi=mid}
 return lo;
}
function rankArchiveIndex(doc){
 const publications=doc.publications||[],expected=doc.expected||[];
 let p=publicationIndexes.get(publications);
 if(!p){const byDate=new Map();
  publications.forEach((pub,i)=>{const d=pub[0];if(!byDate.has(d))byDate.set(d,[]);byDate.get(d).push({p:pub,i})});
  const dates=[...byDate.keys()].sort();p={byDate,dates,validDates:dates.filter(rankDateValid)};publicationIndexes.set(publications,p);
 }
 let e=expectedIndexes.get(expected);
 if(!e){const dates=[...new Set(expected)].sort();e={dates,set:new Set(dates)};expectedIndexes.set(expected,e)}
 return {publications:p,expected:e};
}
// V26: one strict interpretation for every player/publication observation.
function rankPlayerIndex(doc,url){
 const raw=doc.players?.[canonical(url)],ranks=new Map(),duplicates=new Set();
 let malformed=raw!==undefined&&!Array.isArray(raw);
 for(const item of Array.isArray(raw)?raw:[]){
  if(!Array.isArray(item)||item.length!==2||!Number.isSafeInteger(item[0])||item[0]<0||item[0]>=(doc.publications||[]).length){malformed=true;continue}
  const [i,v]=item;if(ranks.has(i))duplicates.add(i);ranks.set(i,v);
 }
 return {ranks,duplicates,malformed};
}
function rankPublicationObservation(items,index){
 if(!items?.length)return {state:'missing',rank:null};
 if(items.length!==1)return {state:'duplicate',rank:null};
 const {i,p}=items[0],{ranks,duplicates,malformed}=index;
 if(malformed||duplicates.has(i))return {state:'invalid',rank:null};
 if(ranks.has(i)){const rank=ranks.get(i);return Number.isSafeInteger(rank)&&rank>0?{state:'ranked',rank}:{state:'invalid',rank:null}}
 return {state:p[2]===true?'unranked':'incomplete',rank:null};
}
function sampleRankPeriods(doc,url,slots){
 const index=rankPlayerIndex(doc,url),idx=rankArchiveIndex(doc),dates=idx.publications.validDates,expected=idx.expected.dates.filter(rankDateValid);
 return slots.map(p=>{const wanted=expected[rankDateBound(expected,p.end,true)-1],day=dates[rankDateBound(dates,p.end,true)-1],items=idx.publications.byDate.get(day),item=items?.[0],pub=item?.p,verified=items?.length===1&&!!pub&&day===wanted&&(day>=p.start||doc.calendarVerified===true),obs=verified?rankPublicationObservation(items,index):null,value=obs?.state==='ranked'?obs.rank:obs?.state==='unranked'?0:null;return {...p,value,publication:verified?day:null,source:verified&&typeof pub[1]==='string'&&/^https?:\/\//i.test(pub[1])?pub[1]:null,held:verified&&day<p.start,status:value>0?'ranked':value===0?'unranked':'unknown'}});
}
function series(doc,url,year,period){return sampleRankPeriods(doc,url,periods(year,period,doc.today))}

// Multi-year periods preserve the original publication rules and deduplicate
// the Monday-start week which overlaps two calendar years.
function multiYearSeries(doc,url,first,lastYear,period){
 const a=Number(first),b=Number(lastYear);
 if(!Number.isInteger(a)||!Number.isInteger(b)||a<1900||b>9999||b<a||b-a>4)throw Error('เลือกได้สูงสุด 5 ปีต่อครั้ง');
 if(a===b)return series(doc,url,String(a),period);
 const end=String(b)+'-12-31',limited={...doc,today:doc.today<end?doc.today:end},slots=new Map();
 for(let y=a;y<=b;y++)for(const p of periods(String(y),period,limited.today)){
  if(!slots.has(p.start))slots.set(p.start,{...p,label:period==='week'?p.label+'/'+p.start.slice(0,4):p.label});
 }
 return sampleRankPeriods(limited,url,[...slots.values()].sort((x,y)=>x.start.localeCompare(y.start)));
}
function yearEndChoices(year,available){
 const n=Number(year);
 return Array.from({length:5},(_,i)=>String(n+i)).filter(v=>Number(v)<=Math.max(n,...available.map(Number)));
}
// Best observed rank from all archived publications, not just period-end samples.
// Read-only audit of expected publication dates, distinct from sampled chart coverage.
// V19: structural quality for the whole loaded archive. Cache only immutable archive objects.
const rankQualityCache=new WeakMap();
function rankDatabaseQuality(doc){
 if(rankQualityCache.has(doc))return rankQualityCache.get(doc);
 const pubs=doc.publications||[],expected=doc.expected||[],profiles=Object.entries(doc.players||{}),counts={profiles:profiles.length,records:0,validRecords:0,invalidRank:0,badReference:0,duplicateReference:0,malformedRecord:0,invalidProfile:0,duplicateProfileKey:0,invalidPublicationDate:0,duplicatePublicationDate:0,invalidExpectedDate:0,duplicateExpectedDate:0,missingPublication:0,unexpectedPublication:0,incompletePublication:0},issues=[],limit=200;
 const issue=(type,where,detail)=>{counts[type]++;if(issues.length<limit)issues.push({type,where:String(where),detail:String(detail)})};
 const dates=new Set(),calendar=new Set(),keys=new Set();
 for(const date of expected){if(!rankDateValid(date)){issue('invalidExpectedDate',date,'รูปแบบวันที่ไม่ถูกต้อง');continue}if(calendar.has(date))issue('duplicateExpectedDate',date,'วันคาดไว้ซ้ำ');calendar.add(date)}
 pubs.forEach((p,i)=>{const d=p?.[0];if(!rankDateValid(d))issue('invalidPublicationDate',i,'วันที่ประกาศไม่ถูกต้อง');else{if(dates.has(d))issue('duplicatePublicationDate',d,'วันประกาศซ้ำ');dates.add(d)}if(p?.[2]!==true)issue('incompletePublication',d||i,'ยังไม่ยืนยันว่าประกาศครบ')});
 for(const d of calendar)if(d<=doc.today&&!dates.has(d))issue('missingPublication',d,'ไม่พบประกาศตามปฏิทิน');
 for(const d of dates)if(!calendar.has(d))issue('unexpectedPublication',d,'ประกาศนอกปฏิทิน');
 for(const [url,records] of profiles){
  const key=canonical(url);if(keys.has(key))issue('duplicateProfileKey',url,'รหัส URL หลัง normalize ซ้ำ');keys.add(key);
  if(!Array.isArray(records)){issue('invalidProfile',url,'ประวัติไม่ใช่ array');continue}
  const refs=new Set();
  for(const record of records){
   counts.records++;
   if(!Array.isArray(record)||record.length!==2){issue('malformedRecord',url,'โครงสร้างรายการอันดับไม่ถูกต้อง');continue}
   const [index,rank]=record;let valid=true;
   if(!Number.isSafeInteger(index)||index<0||index>=pubs.length){issue('badReference',url,'อ้างอิงประกาศ '+index+' ไม่ถูกต้อง');valid=false}
   else if(refs.has(index)){issue('duplicateReference',url,'อ้างอิงประกาศ '+index+' ซ้ำ');valid=false}
   if(Number.isSafeInteger(index)&&index>=0&&index<pubs.length)refs.add(index);
   if(!Number.isSafeInteger(rank)||rank<=0){issue('invalidRank',url,'ค่าอันดับไม่ใช่จำนวนเต็มบวก');valid=false}
   if(valid)counts.validRecords++;
  }
 }
 const issueCount=Object.entries(counts).filter(([k])=>!['profiles','records','validRecords'].includes(k)).reduce((sum,[,v])=>sum+v,0);
 const result={...counts,issueCount,issues,omitted:Math.max(0,issueCount-issues.length),today:doc.today||'',calendarVerified:doc.calendarVerified===true,publications:pubs.length,expectedDates:calendar.size,recordQuality:counts.records?100*counts.validRecords/counts.records:null};
 rankQualityCache.set(doc,result);return result;
}
const rankQualityLabels={invalidRank:'ค่าอันดับไม่ถูกต้อง',badReference:'อ้างอิงประกาศผิด',duplicateReference:'อันดับอ้างอิงประกาศซ้ำ',malformedRecord:'รายการอันดับผิดโครงสร้าง',invalidProfile:'โปรไฟล์ผิดโครงสร้าง',duplicateProfileKey:'รหัสโปรไฟล์ซ้ำ',invalidPublicationDate:'วันที่ประกาศผิด',duplicatePublicationDate:'วันประกาศซ้ำ',invalidExpectedDate:'วันคาดไว้ผิด',duplicateExpectedDate:'วันคาดไว้ซ้ำ',missingPublication:'ประกาศขาด',unexpectedPublication:'ประกาศนอกปฏิทิน',incompletePublication:'ประกาศไม่ยืนยันว่าครบ'};
function rankQualityArchives(players,docs,kind){
 const seen=new Set(),out=[];
 docs.forEach((doc,i)=>{const key=(players[i]?.gender||'unknown')+'-'+kind;if(seen.has(key))return;seen.add(key);out.push({key,...rankDatabaseQuality(doc)})});return out;
}
function rankQualityHtml(archives){
 return '<section data-rh-quality><h3>Ranking Database Quality Center</h3><p class="hint">ตรวจทั้งคลังอันดับที่โหลดตามประเภทชาย/หญิงและเดี่ยว/คู่ ไม่จำกัดช่วงวันที่หรือนักกีฬาที่เลือก · คุณภาพรายการอันดับเป็นการตรวจโครงสร้าง ไม่ใช่การยืนยันความถูกต้องจากต้นทาง · แสดงรายละเอียดสูงสุด 200 รายการต่อคลัง แต่ยอดรวมไม่ถูกตัด</p>'+archives.map(a=>'<article><h4>'+esc(a.key)+'</h4><p>ข้อมูลถึง '+esc(a.today||'—')+' · โปรไฟล์ '+a.profiles+' · ประกาศ '+a.publications+' · รายการอันดับ '+a.records+' · ผ่านการตรวจโครงสร้าง '+a.validRecords+' / '+a.records+' ('+(a.recordQuality==null?'—':a.recordQuality.toFixed(2)+'%')+')</p><p>ปฏิทิน: '+(a.calendarVerified?'ยืนยัน':'ยังไม่ยืนยัน')+' · จำนวนเหตุผิดปกติ '+a.issueCount+' (รายการเดียวอาจมีหลายปัญหา)</p><div class="scroll"><table class="ranktable"><thead><tr><th>รายการตรวจสอบ</th><th>จำนวน</th></tr></thead><tbody>'+Object.entries(rankQualityLabels).map(([k,label])=>'<tr><th>'+esc(label)+'</th><td>'+a[k]+'</td></tr>').join('')+'</tbody></table></div><details><summary>รายละเอียดปัญหา '+a.issues.length+' รายการ'+(a.omitted?' · ยังไม่แสดง '+a.omitted:'')+'</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ปัญหา</th><th>ตำแหน่ง</th><th>รายละเอียด</th></tr></thead><tbody>'+a.issues.map(x=>'<tr><td>'+esc(rankQualityLabels[x.type])+'</td><td>'+esc(x.where)+'</td><td>'+esc(x.detail)+'</td></tr>').join('')+'</tbody></table></div></details></article>').join('')+'</section>';
}

// V21: measure unique expected publication dates, independently of individual players.
const rankCoverageCategories=['men-singles','women-singles','men-doubles','women-doubles'];
function rankArchiveCoverage(doc,key,target=90){
 if(!rankCoverageCategories.includes(key)||!rankDateValid(doc.today))throw Error('Invalid ranking archive');
 const idx=rankArchiveIndex(doc),expected=idx.expected.dates.filter(d=>rankDateValid(d)&&d<=doc.today);
 const result={key,asOf:doc.today,calendarVerified:doc.calendarVerified===true,target,expected:expected.length,complete:0,partial:0,missing:0,conflict:0,coverage:null,needed:null,queue:[]};
 for(const date of expected){
  const items=idx.publications.byDate.get(date)||[];
  const state=items.length===0?'missing':items.length!==1?'conflict':items[0].p[2]===true?'complete':'partial';
  result[state]++;
  if(state!=='complete')result.queue.push({date,state,action:!result.calendarVerified?'verify_calendar':state==='conflict'?'review_conflict':'find_complete_snapshot'});
 }
 if(result.expected){result.coverage=100*result.complete/result.expected;if(result.calendarVerified)result.needed=Math.max(0,Math.ceil(target*result.expected/100)-result.complete)}
 // Resolve recoverable dates first, newest first within each action. Conflicts require manual review.
 const order={find_complete_snapshot:0,review_conflict:1,verify_calendar:2};
 result.queue.sort((a,b)=>order[a.action]-order[b.action]||b.date.localeCompare(a.date));
 return result;
}
function rankCoverage21Sheets(reports){
 const summary=[['ประเภท','ข้อมูลถึง','ปฏิทินยืนยัน','วันประกาศที่คาดไว้','ประกาศครบ','ประกาศไม่ครบ','ประกาศขาด','ประกาศซ้ำ','Coverage (%)','เป้าหมาย (%)','ขาดอีกถึงเป้าหมาย','สถานะ']];
 const queue=[['ประเภท','ลำดับตรวจสอบ','วันที่','สถานะ','ขั้นตอนถัดไป']];
 for(const a of reports){
  if(a.error){summary.push([a.key,'','',null,null,null,null,null,null,90,null,'โหลดไม่ได้: '+a.error]);continue}
  summary.push([a.key,a.asOf,a.calendarVerified?'ใช่':'ไม่ใช่',a.expected,a.complete,a.partial,a.missing,a.conflict,a.coverage,a.target,a.needed,a.needed==null?'ยังประเมินไม่ได้':a.needed===0?'ถึงเป้าหมาย':'ต่ำกว่าเป้าหมาย']);
  a.queue.forEach((q,i)=>queue.push([a.key,i+1,q.date,q.state,q.action]));
 }
 return [{name:'Archive coverage 90',rows:summary},{name:'Recovery priorities',rows:queue}];
}
function rankCoverage21Html(reports){
 const sheets=rankCoverage21Sheets(reports),fmt=v=>v==null?'—':String(v);
 return '<div class="scroll"><table class="ranktable"><thead><tr>'+sheets[0].rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+sheets[0].rows.slice(1).map(row=>'<tr>'+row.map((v,i)=>'<td>'+esc(i===8&&v!=null?v.toFixed(2)+'%':fmt(v))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+reports.filter(a=>!a.error).map(a=>'<details><summary>'+esc(a.key)+' · คิวตรวจสอบ '+a.queue.length+' วัน</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ลำดับ</th><th>วันที่</th><th>สถานะ</th><th>ขั้นตอนถัดไป</th></tr></thead><tbody>'+a.queue.map((q,i)=>'<tr><td>'+(i+1)+'</td><td>'+esc(q.date)+'</td><td>'+esc({missing:'ไม่พบประกาศ',partial:'ประกาศไม่ครบ',conflict:'ประกาศซ้ำ'}[q.state])+'</td><td>'+esc({verify_calendar:'ยืนยันปฏิทิน',review_conflict:'ตรวจข้อขัดแย้ง',find_complete_snapshot:'ค้นประกาศฉบับครบ'}[q.action])+'</td></tr>').join('')+'</tbody></table></div></details>').join('');
}
function rankCoverage21Section(reports){
 return '<section data-rh-coverage21><h3>Archive Coverage 90% · ทั้ง 4 ประเภท</h3><p class="hint">วัดจำนวนวันที่มีประกาศฉบับครบและไม่ซ้ำ เทียบวันประกาศที่คาดไว้จนถึงวันที่ของคลัง ไม่ใช่ Coverage รายบุคคลหรือการยืนยันอันดับจากผู้ให้บริการ · หากปฏิทินยังไม่ยืนยัน จะไม่ตัดสินว่าถึงเป้าหมาย · คิวนี้เป็นลำดับตรวจสอบ ไม่ใช่ข้อมูลที่กู้คืนแล้ว</p><div class="chart-controls"><button type="button" data-rh-coverage21-load>ตรวจทั้ง 4 ประเภท</button><button type="button" data-rh-coverage21-export>Export Coverage Excel</button><span data-rh-coverage21-status role="status">แสดงคลังที่โหลดในหน้านี้ก่อน</span></div><div data-rh-coverage21-result>'+rankCoverage21Html(reports)+'</div></section>';
}

// V22: publication cadence is not an hourly update cadence. Compare against the
// independent source calendar; never flag a new publication merely because a week passed.
function rankUpdateHealth(doc,key,calendar,nowIso,localDay){
 if(!rankDateValid(localDay)||!Number.isFinite(Date.parse(nowIso)))throw Error('Invalid observation time');
 const idx=rankArchiveIndex(doc),report=rankArchiveCoverage(doc,key),checked=calendar?.checkedAt;
 const calendarAge=typeof checked==='string'&&Number.isFinite(Date.parse(checked))?(Date.parse(nowIso)-Date.parse(checked))/3600000:null;
 const listed=calendar?.publications?.[key],hasCalendar=Array.isArray(listed)&&listed.some(rankDateValid);
 const due=hasCalendar?[...new Set(listed.filter(d=>rankDateValid(d)&&d<=localDay))].sort():[];
 const latestDue=due.at(-1)||null;
 const latestComplete=idx.publications.validDates.filter(d=>d<=localDay&&idx.publications.byDate.get(d).length===1&&idx.publications.byDate.get(d)[0].p[2]===true).at(-1)||null;
 const items=latestDue?idx.publications.byDate.get(latestDue)||[]:[];
 const dueState=!latestDue?'unknown':items.length===0?'missing':items.length>1?'conflict':items[0].p[2]===true?'complete':'partial';
 const archiveAge=(Date.parse(localDay)-Date.parse(doc.today))/86400000;
 const flags=[];
 if(calendarAge===null||calendarAge<0||!hasCalendar||!doc.calendarVerified)flags.push('calendar_unverified');
 else if(calendarAge>24)flags.push('calendar_stale');
 if(archiveAge<0)flags.push('archive_future');
 else if(archiveAge>1)flags.push('archive_stale');
 if(latestDue&&dueState!=='complete')flags.push(latestDue===localDay&&dueState!=='conflict'?'publication_pending':'publication_gap');
 if(!latestDue)flags.push('no_due_date');
 return {key,asOf:doc.today,observedAt:nowIso,calendarCheckedAt:checked||null,calendarAgeHours:calendarAge,archiveAgeDays:archiveAge,latestDue,latestComplete,dueState,flags,status:flags.includes('archive_future')||flags.includes('publication_gap')?'attention':flags.length?'review':'current',coverage:report.coverage,historicalGaps:report.expected-report.complete};
}
const rankHealthLabels={calendar_unverified:'ปฏิทินยังไม่ยืนยัน',calendar_stale:'ปฏิทินเกิน 24 ชม.',archive_future:'วันที่คลังอยู่ในอนาคต',archive_stale:'คลังเกิน 1 วัน',publication_pending:'รอประกาศของวันนี้',publication_gap:'ประกาศล่าสุดขาด/ไม่ครบ/ซ้ำ',no_due_date:'ไม่พบวันประกาศที่คาดไว้'};
function rankHealthHtml(reports){
 return '<div class="scroll"><table class="ranktable"><thead><tr><th>ประเภท</th><th>สถานะ</th><th>ข้อมูลคลังถึง</th><th>ตรวจปฏิทินล่าสุด</th><th>วันประกาศล่าสุดที่คาดไว้</th><th>ประกาศครบล่าสุด</th><th>ผลประกาศล่าสุด</th><th>ช่องว่างย้อนหลัง</th><th>รายละเอียด</th></tr></thead><tbody>'+reports.map(a=>'<tr>'+[a.key,a.error?'โหลดไม่ได้':({current:'ปัจจุบัน',review:'ตรวจสอบ',attention:'ต้องแก้ไข'}[a.status]),a.asOf,a.calendarCheckedAt,a.latestDue,a.latestComplete,a.dueState,a.historicalGaps,a.error||a.flags?.map(x=>rankHealthLabels[x]).join(' · ')||'ไม่พบสัญญาณเตือน'].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function rankHealthSection(){
 return '<section data-rh-health><h3>Ranking Update Monitoring · V22</h3><p class="hint">ตรวจจากปฏิทินต้นทางและคลังทั้ง 4 ประเภท · ปฏิทินเกิน 24 ชม. หรือคลังเกิน 1 วันจะถูกแจ้งให้ตรวจสอบ · ประกาศของวันนี้ยังอาจรออัปเดตได้ · ไม่ใช่การยืนยันว่าผู้ให้บริการอัปเดตทุกชั่วโมง</p><div class="chart-controls"><button type="button" data-rh-health-check>ตรวจสถานะล่าสุด</button><span data-rh-health-status role="status">ยังไม่ได้ตรวจ</span></div><div data-rh-health-result></div></section>';
}

// V24: exact consecutive expected publications, not sampled chart periods.
// V24 extension: compare the latest two consecutive expected publications across
// every profile. Require complete, unique snapshots for population-level claims.
function rankLatestMovers(doc,key){
 const result={key,previousDate:null,date:null,status:'unverified_calendar',counts:{up:0,down:0,same:0,entry:0,drop:0,invalid:0},rows:[]};
 if(doc.calendarVerified!==true||!rankDateValid(doc.today))return result;
 const idx=rankArchiveIndex(doc),days=idx.expected.dates.filter(d=>rankDateValid(d)&&d<=doc.today);
 if(days.length<2){result.status='insufficient_dates';return result}
 const [before,after]=days.slice(-2);result.previousDate=before;result.date=after;
 const a=idx.publications.byDate.get(before)||[],b=idx.publications.byDate.get(after)||[];
 if(a.length!==1||b.length!==1||a[0].p[2]!==true||b[0].p[2]!==true){result.status='incomplete_pair';return result}
 const prev=a[0].i,next=b[0].i,profiles=Object.entries(doc.players||{}),keys=new Map();
 for(const [url] of profiles){const k=canonical(url);keys.set(k,(keys.get(k)||0)+1)}
 for(const [url,records] of profiles){
  if(!Array.isArray(records)||keys.get(canonical(url))!==1){result.counts.invalid++;continue}
  let old=null,current=null,seenOld=false,seenNew=false,invalid=false;
  for(const record of records){
   if(!Array.isArray(record)||record.length!==2){invalid=true;break}
   const [i,v]=record;if(i!==prev&&i!==next)continue;
   if(!Number.isSafeInteger(v)||v<1||(i===prev?seenOld:seenNew)){invalid=true;break}
   if(i===prev){old=v;seenOld=true}else{current=v;seenNew=true}
  }
  if(invalid){result.counts.invalid++;continue}
  if(old===null&&current===null)continue;
  const delta=old!==null&&current!==null?old-current:null,event=delta!==null?(delta>0?'up':delta<0?'down':'same'):old===null?'entry':'drop';
  result.counts[event]++;
  if(event!=='same')result.rows.push({url,old,current,delta,event});
 }
 result.rows.sort((a,b)=>Math.abs(b.delta??0)-Math.abs(a.delta??0)||(a.current??a.old)-(b.current??b.old)||a.url.localeCompare(b.url));
 result.status='ready';return result;
}
const rankMoverLabels={up:'อันดับดีขึ้น',down:'อันดับลดลง',entry:'เข้าอันดับระหว่างสองประกาศ',drop:'หลุดอันดับระหว่างสองประกาศ'};
function rankLatestMoversSheets(reports){
 const summary=[['ประเภท','ประกาศก่อนหน้า','ประกาศล่าสุด','สถานะ','ดีขึ้น','ลดลง','เท่าเดิม','เข้าอันดับ','หลุดอันดับ','รายการไม่ถูกต้อง']];
 const details=[['ประเภท','ประกาศก่อนหน้า','ประกาศล่าสุด','URL นักกีฬา','อันดับก่อนหน้า','อันดับล่าสุด','ความต่าง','เหตุการณ์']];
 for(const r of reports){
  const c=r.status==='ready'?r.counts:{};summary.push([r.key,r.previousDate??null,r.date??null,r.error?'load_failed':r.status,c.up??null,c.down??null,c.same??null,c.entry??null,c.drop??null,c.invalid??null]);
  for(const x of r.rows||[])details.push([r.key,r.previousDate,r.date,x.url,x.old,x.current,x.delta,rankMoverLabels[x.event]]);
 }
 return [{name:'Latest movement summary',rows:summary},{name:'Latest movers',rows:details}];
}
function rankLatestMoversHtml(reports,event='all'){
 const statusLabels={ready:'พร้อมเปรียบเทียบ',unverified_calendar:'ปฏิทินยังไม่ยืนยัน',insufficient_dates:'วันประกาศไม่พอ',incomplete_pair:'ประกาศคู่ล่าสุดขาด/ไม่ครบ/ซ้ำ'};
 return reports.map(r=>{
  if(r.error)return '<p>'+esc(r.key)+' · โหลดไม่ได้: '+esc(r.error)+'</p>';
  const c=r.counts,rows=r.rows.filter(x=>event==='all'||x.event===event);
  const profile=x=>/^https:\/\/www\.tennisexplorer\.com\/player\/[^/?#]+\/?$/.test(x.url)?'<a href="player.html?tour='+esc(r.key.startsWith('men')?'men':'women')+'&amp;source='+esc(encodeURIComponent(x.url))+'">'+esc(x.url.split('/').filter(Boolean).at(-1))+'</a>':esc(x.url);
  return '<article><h4>'+esc(r.key)+' · '+esc(statusLabels[r.status])+'</h4><p>'+esc(r.previousDate||'—')+' → '+esc(r.date||'—')+'</p>'+(r.status==='ready'?'<p>ดีขึ้น '+c.up+' · ลดลง '+c.down+' · เท่าเดิม '+c.same+' · เข้าอันดับ '+c.entry+' · หลุดอันดับ '+c.drop+' · ข้อมูลผิดปกติ '+c.invalid+'</p><p>แสดง '+Math.min(100,rows.length)+' / '+rows.length+' รายการ · Excel ครบทั้งหมด</p><div class="scroll"><table class="ranktable"><thead><tr><th>รหัสโปรไฟล์</th><th>ก่อนหน้า</th><th>ล่าสุด</th><th>ความต่าง</th><th>เหตุการณ์</th></tr></thead><tbody>'+rows.slice(0,100).map(x=>'<tr><td>'+profile(x)+'</td><td>'+esc(x.old??'—')+'</td><td>'+esc(x.current??'—')+'</td><td>'+esc(x.delta??'—')+'</td><td>'+esc(rankMoverLabels[x.event])+'</td></tr>').join('')+'</tbody></table></div>':'')+'</article>';
 }).join('');
}
function rankLatestMoversSection(){
 return '<section data-rh-movers><h3>Latest Ranking Movers · ทั้งคลัง 4 ประเภท</h3><p class="hint">เปรียบเทียบสองวันประกาศล่าสุดตามปฏิทิน ต้องมีฉบับครบและไม่ซ้ำทั้งสองวัน · เข้าอันดับหมายถึงไม่อยู่ในประกาศก่อนหน้า ไม่ได้ยืนยันว่าเป็นครั้งแรกตลอดอาชีพ · ชื่อแสดงเป็นรหัสโปรไฟล์จากคลัง</p><div class="chart-controls"><button type="button" data-rh-movers-load>ตรวจทั้ง 4 ประเภท</button><label>เหตุการณ์ <select data-rh-movers-filter><option value="all">ทั้งหมด</option><option value="up">ดีขึ้น</option><option value="down">ลดลง</option><option value="entry">เข้าอันดับ</option><option value="drop">หลุดอันดับ</option></select></label><button type="button" data-rh-movers-export disabled>Export Excel ทั้งหมด</button><span data-rh-movers-status role="status">ยังไม่ได้ตรวจ</span></div><div data-rh-movers-result></div></section>';
}

function rankMovementAlerts(doc,url,from,to){
 const empty={calendarVerified:doc.calendarVerified===true,rows:[],counts:{up:0,down:0,same:0,entry:0,returning:0,drop:0,unranked:0,unknown:0,baseline:0,newBest:0},latest:null};
 if(!rankDateValid(from)||!rankDateValid(to)||!rankDateValid(doc.today)||from>to)return empty;
 const cutoff=to<doc.today?to:doc.today,idx=rankArchiveIndex(doc),index=rankPlayerIndex(doc,url);
 const dates=idx.expected.dates.filter(d=>rankDateValid(d)&&d<=cutoff);
 let previous=null,best=null,everRanked=false;
 for(const date of dates){
  const items=idx.publications.byDate.get(date)||[],item=items[0];let rank=null,state='unknown',source='';
  const obs=rankPublicationObservation(items,index);
  if(obs.state==='ranked'||obs.state==='unranked'){rank=obs.rank;state=obs.state}
  if(items.length===1&&typeof item.p[1]==='string'&&/^https?:\/\//i.test(item.p[1]))source=item.p[1];
  let event='unknown',delta=null;
  if(empty.calendarVerified&&previous&&state!=='unknown'&&previous.state!=='unknown'){
   if(state==='ranked'&&previous.state==='ranked'){delta=previous.rank-rank;event=delta>0?'up':delta<0?'down':'same'}
   else if(state==='ranked')event=everRanked?'returning':'entry';
   else if(previous.state==='ranked')event='drop';
   else event='unranked';
  }else if(empty.calendarVerified&&!previous&&state!=='unknown')event='baseline';
  const newBest=state==='ranked'&&best!==null&&rank<best;
  if(state==='ranked'){everRanked=true;best=best===null?rank:Math.min(best,rank)}
  const row={date,previousDate:previous?.date??null,previousRank:previous?.rank??null,previousState:previous?.state??'unknown',rank,state,event,delta,newBest,bestObserved:best,source};
  if(date>=from){empty.rows.push(row);empty.counts[event]++;if(newBest)empty.counts.newBest++;empty.latest=row}
  previous={date,rank,state};
 }
 return empty;
}
const rankAlertLabels={up:'อันดับดีขึ้น',down:'อันดับลดลง',same:'อันดับเท่าเดิม',entry:'เข้าอันดับ (ครั้งแรกที่สังเกตได้)',returning:'กลับเข้าอันดับ',drop:'หลุดอันดับ',unranked:'ไม่มีอันดับต่อเนื่อง',unknown:'เปรียบเทียบไม่ได้',baseline:'จุดเริ่มต้น'};
function rankAlertSheets(players,reports){
 const summary=[['นักเทนนิส','ปฏิทินยืนยัน','ประกาศล่าสุดในช่วง','อันดับล่าสุด','ดีขึ้น','ลดลง','เท่าเดิม','เข้าอันดับที่สังเกตได้','กลับเข้าอันดับ','หลุดอันดับ','ไม่มีอันดับต่อเนื่อง','เปรียบเทียบไม่ได้','จุดเริ่มต้น','สถิติอันดับดีที่สุดใหม่ในคลัง']];
 const detail=[['นักเทนนิส','วันประกาศก่อนหน้า','วันประกาศปัจจุบัน','สถานะก่อนหน้า','สถานะปัจจุบัน','อันดับก่อนหน้า','อันดับปัจจุบัน','ความต่าง','เหตุการณ์','ดีที่สุดใหม่ในคลัง','ดีที่สุดที่พบถึงวันนั้น','หลักฐาน']];
 players.forEach((p,i)=>{const a=reports[i];if(!a)return;const c=a.counts;summary.push([p.name,a.calendarVerified?'ใช่':'ไม่ใช่',a.latest?.date??null,a.latest?.rank??null,c.up,c.down,c.same,c.entry,c.returning,c.drop,c.unranked,c.unknown,c.baseline,c.newBest]);a.rows.forEach(r=>detail.push([p.name,r.previousDate,r.date,r.previousState,r.state,r.previousRank,r.rank,r.delta,rankAlertLabels[r.event],r.newBest?'ใช่':'ไม่ใช่',r.bestObserved,r.source]))});
 return [{name:'Movement alerts summary',rows:summary},{name:'Movement alerts detail',rows:detail}];
}
function rankAlertsHtml(players,reports){
 const summary=rankAlertSheets(players,reports)[0],fmt=v=>v==null?'—':String(v),stateNames={ranked:'มีอันดับ',unranked:'ไม่มีอันดับยืนยัน',unknown:'ยังไม่ยืนยัน'};
 return '<section data-rh-alerts><h3>Ranking Movement Alerts · V24</h3><p class="hint">เปรียบเทียบวันประกาศที่คาดไว้ติดต่อกันจริง รวมฐานก่อนช่วงที่เลือกถ้ามี · ไม่ข้ามประกาศขาดหรือซ้ำ · ไม่มีอันดับต้องมาจากประกาศครบ · ปฏิทินไม่ยืนยันจะไม่สรุปการเข้า/หลุดอันดับ · สถิติใหม่ในคลังไม่ใช่ Career High ตลอดอาชีพ</p><div class="scroll"><table class="ranktable"><thead><tr>'+summary.rows[0].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+summary.rows.slice(1).map(row=>'<tr>'+row.map(x=>'<td>'+esc(fmt(x))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+reports.map((a,i)=>'<details><summary>'+esc(players[i]?.name||'')+' · '+a.rows.length+' วันประกาศ</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ประกาศก่อนหน้า</th><th>ประกาศปัจจุบัน</th><th>อันดับก่อนหน้า</th><th>อันดับปัจจุบัน</th><th>ความต่าง</th><th>เหตุการณ์</th><th>สถิติใหม่ในคลัง</th><th>หลักฐาน</th></tr></thead><tbody>'+a.rows.slice().reverse().map(r=>'<tr><td>'+esc(fmt(r.previousDate))+'</td><td>'+esc(r.date)+'</td><td>'+esc(r.previousRank??stateNames[r.previousState])+'</td><td>'+esc(r.rank??stateNames[r.state])+'</td><td style="color:'+(r.delta>0?'#1767c5':r.delta<0?'#c53030':'inherit')+'">'+esc(r.delta==null?'—':(r.delta>0?'+':'')+r.delta)+'</td><td>'+esc(rankAlertLabels[r.event])+'</td><td>'+(r.newBest?'#'+r.rank:'—')+'</td><td>'+(r.source?'<a href="'+esc(r.source)+'" target="_blank" rel="noopener noreferrer">ประกาศ</a>':'—')+'</td></tr>').join('')+'</tbody></table></div></details>').join('')+'</section>';
}

function rankCoverageAudit(doc,url,from,to,target=90){
 const empty={rows:[],expected:0,ranked:0,unranked:0,missing:0,duplicate:0,incomplete:0,invalid:0,unexpected:0,verified:0,coverage:null,additional:null,target,calendarVerified:doc.calendarVerified===true};
 if(!rankDateValid(from)||!rankDateValid(to)||!rankDateValid(doc.today)||from>to)return empty;
 const cutoff=doc.today<to?doc.today:to;if(from>cutoff)return empty;
 const idx=rankArchiveIndex(doc),index=rankPlayerIndex(doc,url),expected=idx.expected.dates.filter(d=>rankDateValid(d)&&d>=from&&d<=cutoff),dates=idx.publications.validDates.filter(d=>d>=from&&d<=cutoff),result={...empty,rows:[],expected:expected.length};
 const expectedSet=new Set(expected);
 for(const date of [...new Set([...expected,...dates])].sort()){
  const items=idx.publications.byDate.get(date)||[],isExpected=expectedSet.has(date),item=items[0],{state,rank}=rankPublicationObservation(items,index);
  if(isExpected)result[state]++;else result.unexpected++;
  const source=items.length===1&&typeof item.p[1]==='string'&&/^https?:\/\//i.test(item.p[1])?item.p[1]:'';
  result.rows.push({date,expected:isExpected,state,rank,source,records:items.length});
 }
 result.verified=result.ranked+result.unranked;
 result.coverage=result.expected?100*result.verified/result.expected:null;
 result.additional=result.expected?Math.max(0,Math.ceil(target*result.expected/100)-result.verified):null;
 return result;
}
const rankAuditNames={ranked:'มีอันดับยืนยัน',unranked:'ไม่มีอันดับในประกาศครบ',missing:'ไม่พบประกาศ',duplicate:'ประกาศซ้ำ/กำกวม',incomplete:'ประกาศไม่ครบ',invalid:'ค่าอันดับไม่ถูกต้อง'};
function rankCoverageHtml(players,audits){
 const fmt=v=>v==null?'—':v.toFixed(2)+'%';
 return '<section data-rh-coverage><h3>ตรวจสอบความครบถ้วนประวัติอันดับ</h3><p class="hint">เป้าหมาย 90% ของวันประกาศที่คาดไว้ในคลัง (มีอันดับหรือยืนยันว่าไม่มีอันดับ) · ไม่รวมวันประกาศนอกปฏิทินในตัวหาร · ไม่ใช่ Coverage นักกีฬาทั่วโลก · ไม่มีการสร้างอันดับแทนข้อมูลขาด</p><div class="scroll"><table class="ranktable"><thead><tr><th>นักเทนนิส</th><th>วันคาดไว้</th><th>มีอันดับ</th><th>ไม่มีอันดับ</th><th>ไม่พบประกาศ</th><th>ประกาศซ้ำ</th><th>ประกาศไม่ครบ</th><th>ค่าไม่ถูกต้อง</th><th>นอกปฏิทิน</th><th>Coverage</th><th>ขาดอีกถึง 90%</th><th>ปฏิทินยืนยัน</th></tr></thead><tbody>'+audits.map((a,i)=>'<tr><th>'+esc(players[i]?.name||'')+'</th>'+[a.expected,a.ranked,a.unranked,a.missing,a.duplicate,a.incomplete,a.invalid,a.unexpected,fmt(a.coverage),a.additional??'—',a.calendarVerified?'ยืนยัน':'ยังไม่ยืนยัน'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+audits.map((a,i)=>{const gaps=a.rows.filter(r=>!r.expected||!['ranked','unranked'].includes(r.state));return '<details><summary>'+esc(players[i]?.name||'')+' · รายการตรวจสอบ '+gaps.length+' วัน</summary><div class="scroll"><table class="ranktable"><thead><tr><th>วันที่ประกาศ</th><th>ตามปฏิทิน</th><th>สถานะ</th><th>อันดับ</th><th>จำนวนรายการ</th><th>แหล่งข้อมูล</th></tr></thead><tbody>'+gaps.map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+(r.expected?'ใช่':'ไม่ใช่')+'</td><td>'+esc(rankAuditNames[r.state])+'</td><td>'+(r.rank??'—')+'</td><td>'+r.records+'</td><td>'+(r.source?'<a href="'+esc(r.source)+'" target="_blank" rel="noopener noreferrer">หลักฐาน</a>':'—')+'</td></tr>').join('')+'</tbody></table></div></details>'}).join('')+'</section>';
}

function annualBestEvidence(doc,url,from,to){
 if(!rankDateValid(from)||!rankDateValid(to)||from>to)return [];
 const cutoff=doc.today<to?doc.today:to,index=rankPlayerIndex(doc,url),groups=new Map();
 for(let y=Number(from.slice(0,4));y<=Number(cutoff.slice(0,4));y++)groups.set(String(y),{year:String(y),best:null,firstDate:null,lastDate:null,source:null,bestCount:0,ranked:0,unranked:0,unknown:0,expected:0,observed:0});
 const idx=rankArchiveIndex(doc),expected=idx.expected.dates,dates=idx.publications.validDates,byDate=idx.publications.byDate,covered=new Map();
 for(let k=rankDateBound(expected,from),limit=rankDateBound(expected,cutoff,true);k<limit;k++){const d=expected[k],g=groups.get(d.slice(0,4));if(g)g.expected++}
 const limit=rankDateBound(dates,cutoff,true);
 for(let k=rankDateBound(dates,from);k<limit;k++){
  const d=dates[k],items=byDate.get(d);
  if(items.length===1&&idx.expected.set.has(d))covered.set(d.slice(0,4),(covered.get(d.slice(0,4))||0)+1);
  const g=groups.get(d.slice(0,4));if(!g)continue;g.observed++;
  if(items.length!==1){g.unknown++;continue}
  const {p}=items[0],{state,rank}=rankPublicationObservation(items,index);
  if(state!=='ranked'){if(state==='unranked')g.unranked++;else g.unknown++;continue}
  g.ranked++;
  if(g.best===null||rank<g.best){g.best=rank;g.firstDate=d;g.lastDate=d;g.source=typeof p[1]==='string'&&/^https?:\/\//i.test(p[1])?p[1]:null;g.bestCount=1}
  else if(rank===g.best){g.lastDate=d;g.bestCount++}
 }
 return [...groups.values()].map(g=>({...g,coverage:g.expected?100*(covered.get(g.year)||0)/g.expected:null}));
}
// Dashboard uses the same filtered rows and archived publication evidence as exports.
// Master summary: weighted publication coverage across selected player/date pairs.
function rankMasterSummary(players,rows,audits){
 const totals={players:players.length,rankedPlayers:0,expected:0,verified:0,missing:0,duplicate:0,incomplete:0,invalid:0,unexpected:0,belowTarget:0,unknownTarget:0,unverifiedCalendars:0};
 players.forEach((p,i)=>{
  const a=audits[i],row=rows[i]||[];
  if(row.some(v=>v.status==='ranked'&&Number.isSafeInteger(v.value)&&v.value>0))totals.rankedPlayers++;
  if(!a){totals.unknownTarget++;totals.unverifiedCalendars++;return}
  for(const key of ['expected','verified','missing','duplicate','incomplete','invalid','unexpected'])totals[key]+=a[key];
  if(!a.calendarVerified)totals.unverifiedCalendars++;
  if(a.coverage==null||!a.calendarVerified)totals.unknownTarget++;else if(a.coverage<a.target)totals.belowTarget++;
 });
 return {...totals,coverage:totals.expected?100*totals.verified/totals.expected:null};
}
function rankMasterHtml(players,rows,audits,scope={}){
 const t=rankMasterSummary(players,rows,audits),pct=v=>v==null?'—':v.toFixed(2)+'%';
 const kpis=[['นักกีฬาที่เลือก',t.players],['พบอันดับในกราฟ',t.rankedPlayers],['วันประกาศ × นักกีฬา',t.expected],['สถานะยืนยันได้',t.verified],['Coverage ถ่วงน้ำหนัก',pct(t.coverage)],['ต่ำกว่าเป้าหมาย 90% (ปฏิทินยืนยัน)',t.belowTarget],['ยังประเมินเป้าหมายไม่ได้',t.unknownTarget],['ปฏิทินยังไม่ยืนยัน',t.unverifiedCalendars]];
 return '<section data-rh-master><h3>Ranking Analysis Master Dashboard</h3><p>ช่วงตรวจสอบประกาศ '+esc(scope.auditFrom||'—')+' ถึง '+esc(scope.auditTo||'—')+' · ข้อมูลตามตัวกรองเดียวกับกราฟและ Excel</p><div class="rh-master-grid">'+kpis.map(([label,value])=>'<article><small>'+esc(label)+'</small><strong>'+esc(value)+'</strong></article>').join('')+'</div><p class="hint">Coverage รวม = ผลรวมสถานะที่ยืนยันได้ / ผลรวมวันประกาศที่คาดไว้ของนักกีฬาแต่ละคน ไม่ใช่ค่าเฉลี่ยเปอร์เซ็นต์รายบุคคลหรือ Coverage ของนักกีฬาทั้งโลก · ปฏิทินยังไม่ยืนยันจะไม่ถูกตัดสินว่าผ่าน/ไม่ผ่านเป้าหมาย</p><div class="chart-controls"><button type="button" data-rh-jump="coverage">ตรวจสอบข้อมูลที่ขาด ('+Math.max(0,t.expected-t.verified)+')</button>'+(players.length>1?'<button type="button" data-rh-jump="comparison">เปรียบเทียบนักกีฬา</button>':'')+(String(scope.year||'').includes('–')?'<button type="button" data-rh-jump="annual">สรุปแยกปี</button>':'')+'<button type="button" data-rh-jump="export">ส่งออก Master Excel</button><button type="button" data-rh-jump="quality">Database Quality</button></div></section>';
}

// V23: compare saved profile evidence with the entire currently loaded history,
 // not just the chart's date filter. No provider calls or automatic corrections.
function rankCareerArchiveCheck(player,doc,kind,profileData,resolver){
 const dates=rankArchiveIndex(doc).publications.validDates;
 const best=dates.length?annualBestEvidence(doc,player.url,dates[0],doc.today).filter(g=>g.best!=null).sort((a,b)=>a.best-b.best||a.firstDate.localeCompare(b.firstDate))[0]:null;
 const saved=resolver?.resolve(player,kind,profileData)||null;
 const comparison=!saved?'profile_missing':!best?'history_missing':!saved.confirmed?'archive_only':best.best<saved.rank?'history_better':best.best===saved.rank?'matches':'profile_better';
 return {name:player.name,profileRank:saved?.rank??null,profileSource:saved?.source??null,profileConfirmed:saved?.confirmed??false,historyRank:best?.best??null,historyDate:best?.firstDate??null,comparison,needsReview:!!saved?.needsReview||comparison==='history_better'};
}
function rankCareerCheckHtml(rows){
 const labels={profile_missing:'ยังไม่พบอันดับในโปรไฟล์',history_missing:'ยังไม่พบอันดับในประวัติ',archive_only:'โปรไฟล์มีหลักฐานคลังเท่านั้น',history_better:'ประวัติดีกว่าค่าโปรไฟล์',matches:'ตรงกัน',profile_better:'โปรไฟล์ดีกว่าช่วงข้อมูลในคลัง'};
 return '<div class="scroll"><table class="ranktable"><thead><tr><th>นักกีฬา</th><th>อันดับจากโปรไฟล์</th><th>แหล่งข้อมูล</th><th>ดีที่สุดในคลังทั้งหมด</th><th>วันที่พบในคลัง</th><th>ผลเปรียบเทียบ</th></tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.name,r.profileRank,r.profileSource?(r.profileSource+(r.profileConfirmed?'':' (คลังเท่านั้น)')):null,r.historyRank,r.historyDate,(r.needsReview?'รอตรวจ · ':'')+labels[r.comparison]].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}

function rankDashboardOverview(players,rows,evidence,scope={}){
 const fmt=v=>v==null?'—':String(v),signed=v=>v==null?'—':(v>0?'+':'')+v,pct=v=>v==null?'—':v.toFixed(2)+'%';
 const cards=players.map((p,i)=>{
  const row=rows[i]||[],st=combinedStats(row),t=rankTrend(row),best=(evidence[i]||[]).filter(g=>Number.isSafeInteger(g.best)&&g.best>0).sort((a,b)=>a.best-b.best||String(a.firstDate).localeCompare(String(b.firstDate)))[0];
  const fields=[['อันดับล่าสุดที่พบในกราฟ',st.latest?'#'+st.latest.value:'—'],['อันดับดีที่สุดในกราฟ',fmt(st.best)],['ดีที่สุดจากทุกประกาศในช่วง',fmt(best?.best)],['วันที่พบอันดับดีที่สุด',fmt(best?.firstDate)],['ความต่างต้น–ปลาย',signed(t.endpointChange)],['ผลรวมความต่างที่ยืนยันได้',signed(t.observedNet)],['Coverage สถานะ',pct(t.coverage)],['Coverage การเปรียบเทียบ',pct(t.comparisonCoverage)]];
  return '<article style="border:1px solid #dbe3dd;border-radius:8px;padding:12px;min-width:0"><h4 style="margin:0 0 8px">'+esc(p.name||'')+'</h4><dl style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:0">'+fields.map(([label,value])=>'<div><dt style="font-size:12px">'+esc(label)+'</dt><dd style="margin:3px 0 0;font-size:18px;font-weight:700">'+esc(value)+'</dd></div>').join('')+'</dl></article>';
 }).join('');
 return '<section data-rh-dashboard><h3>Ranking Analysis Dashboard</h3><p>ประเภท '+esc(scope.kind==='doubles'?'คู่รายบุคคล':'เดี่ยว')+' · '+esc(scope.period==='week'?'รายสัปดาห์':'รายเดือน')+' · ปี '+esc(scope.year||'—')+' · '+esc(rows[0]?.[0]?.start||'—')+' ถึง '+esc(rows[0]?.at(-1)?.end||'—')+' (ช่วงกราฟ)</p><nav aria-label="เมนูวิเคราะห์อันดับ" class="chart-controls">'+[['chart','กราฟสองแกน'],['trend','แนวโน้ม'],['alerts','แจ้งเตือนอันดับ'],['best','อันดับดีที่สุดรายปี'],['table','ประวัติอันดับ'],['export','Export']].map(([key,label])=>'<button type="button" data-rh-jump="'+key+'">'+label+'</button>').join('')+'</nav><div style="display:grid;gap:8px">'+cards+'</div><p class="hint">อันดับในกราฟใช้ค่ารายสัปดาห์/เดือน ส่วนอันดับดีที่สุดจากทุกประกาศใช้หลักฐานในช่วงที่เลือก ไม่ใช่ Career High ตลอดอาชีพ</p></section>';
}
function annualBestChart(player,evidence){
 const byYear=new Map(evidence.map(g=>[g.year,g])),years=[...byYear.keys()].sort(),valid=years.map(y=>byYear.get(y)).filter(g=>Number.isSafeInteger(g.best)&&g.best>0);
 if(!valid.length)return '<p class="hint">'+esc(player.name||'')+' · ไม่มีอันดับดีที่สุดที่ยืนยันได้ในช่วงนี้</p>';
 const width=Math.max(540,years.length*110+100),left=60,right=width-30,top=35,bottom=190,low=Math.max(1,Math.min(...valid.map(g=>g.best))-1),high=Math.max(low+1,Math.max(...valid.map(g=>g.best))+1),x=i=>left+(i+.5)*(right-left)/years.length,y=v=>top+(bottom-top)*(v-low)/(high-low);
 let path='',points='',previous=null;
 const ticks=[...new Set([low,Math.round((low+high)/2),high])];
 const grid=ticks.map(v=>'<line x1="'+left+'" x2="'+right+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#d7dfcf"/><text x="'+(left-8)+'" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
 years.forEach((year,i)=>{const g=byYear.get(year),px=x(i);points+='<text x="'+px+'" y="216" text-anchor="middle">'+esc(year)+'</text>';
  if(!Number.isSafeInteger(g.best)||g.best<1){previous=null;points+='<text x="'+px+'" y="114" text-anchor="middle" fill="#667085">—</text>';return}
  const py=y(g.best);path+=(previous!==null&&Number(year)===Number(previous)+1?'L':'M')+px+' '+py+' ';previous=year;
  const tip=esc((player.name||'')+' · '+year+' · #'+g.best+' · '+(g.firstDate||'—'));
  points+='<circle data-rh-annual-point tabindex="0" role="button" aria-label="'+tip+'" cx="'+px+'" cy="'+py+'" r="5" fill="#16644f"><title>'+tip+'</title></circle><text x="'+px+'" y="'+(py-12)+'" text-anchor="middle" font-weight="700" fill="#16644f">'+g.best+'</text>';
 });
 return '<h4>'+esc(player.name||'')+' · อันดับดีที่สุดที่พบรายปี</h4><div class="scroll" tabindex="0"><svg data-rh-annual-chart role="img" aria-label="'+esc(player.name||'')+' อันดับดีที่สุดรายปี" viewBox="0 0 '+width+' 230" style="width:100%;min-width:'+width+'px;height:auto" font-size="12">'+grid+'<path data-rh-annual-line d="'+path+'" stroke="#16644f" stroke-width="2.5" fill="none"/>'+points+'</svg></div>';
}

function annualBestHtml(players,evidence){
 const val=v=>v??'—',fmt=v=>v==null?'—':v.toFixed(2)+'%';
 return '<section data-rh-annual-best><h3>อันดับดีที่สุดที่พบจากประกาศในแต่ละปี</h3><p class="hint">ตรวจทุกประกาศในคลังภายในช่วงที่เลือก ไม่จำกัดเฉพาะอันดับสิ้นเดือน/สัปดาห์ · ไม่ใช่การยืนยัน Career High ตลอดอาชีพ · จำนวนครั้งที่พบอันดับดีที่สุดนับวันประกาศไม่ซ้ำ · Coverage เทียบวันประกาศที่คาดไว้ในคลัง ไม่รับรองความครบถ้วนของแหล่งต้นทาง</p>'+evidence.map((rows,i)=>annualBestChart(players[i]||{},rows)).join('')+'<div class="scroll"><table class="ranktable"><thead><tr><th>นักเทนนิส</th><th>ปีประกาศ</th><th>อันดับดีที่สุดที่พบ</th><th>พบครั้งแรก</th><th>พบครั้งล่าสุด</th><th>จำนวนประกาศที่อันดับดีที่สุด</th><th>มีอันดับ</th><th>ไม่มีอันดับ</th><th>ไม่ยืนยัน</th><th>ประกาศที่พบ / คาดไว้</th><th>Coverage ประกาศ</th><th>หลักฐานครั้งแรก</th></tr></thead><tbody>'+evidence.map((rows,i)=>rows.map(g=>'<tr><th>'+esc(players[i]?.name||'')+'</th><td>'+esc(g.year)+'</td><td><b style="color:#16644f">'+esc(val(g.best))+'</b></td><td>'+esc(val(g.firstDate))+'</td><td>'+esc(val(g.lastDate))+'</td><td>'+g.bestCount+'</td><td>'+g.ranked+'</td><td>'+g.unranked+'</td><td>'+g.unknown+'</td><td>'+g.observed+' / '+g.expected+'</td><td>'+fmt(g.coverage)+'</td><td>'+(g.source?'<a href="'+esc(g.source)+'" target="_blank" rel="noopener noreferrer">ประกาศอันดับ</a>':'—')+'</td></tr>').join('')).join('')+'</tbody></table></div></section>';
}

function annualRankRows(row){
 const groups=new Map();
 // Attribute weekly observations to the year of their period end.
 for(const p of row){const y=p.end.slice(0,4);if(!groups.has(y))groups.set(y,[]);groups.get(y).push(p)}
 return [...groups].map(([year,items])=>({year,...combinedStats(items),periods:items.length}));
}
function annualRankHtml(players,rows){
 return '<section data-rh-annual-summary><h3>เปรียบเทียบอันดับแยกตามปี</h3><p class="hint">ปีอิงวันสิ้นสุดช่วง · การเปลี่ยนแปลงคำนวณภายในแต่ละปีที่แสดง · ปีที่ไม่มีอันดับแสดง —</p><div class="scroll"><table class="ranktable"><thead><tr><th>นักเทนนิส</th><th>ปี</th><th>อันดับล่าสุดที่พบ</th><th>ดีที่สุด</th><th>ต่ำที่สุด</th><th>ดีขึ้น</th><th>ลดลง</th><th>เท่าเดิม</th><th>ช่วงเปรียบเทียบได้</th></tr></thead><tbody>'+rows.map((row,i)=>annualRankRows(row).map(a=>'<tr><td>'+esc(players[i]?.name||'')+'</td><td>'+a.year+'</td><td>'+(a.latest?.value??'—')+'</td><td>'+(a.best??'—')+'</td><td>'+(a.worst??'—')+'</td><td>'+a.up+'</td><td>'+a.down+'</td><td>'+a.same+'</td><td>'+a.comparable+' / '+Math.max(0,a.periods-1)+'</td></tr>').join('')).join('')+'</tbody></table></div></section>';
}
/* Calendar alignment: one slot per period, no interpolation across source gaps. */
function alignSeries(rows){
 const slots=new Map();
 for(const row of rows)for(const p of row)if(!slots.has(p.start)||p.end>slots.get(p.start).end)slots.set(p.start,{start:p.start,end:p.end,label:p.label});
 const ordered=[...slots.values()].sort((a,b)=>a.start.localeCompare(b.start));
 return rows.map(row=>{const byStart=new Map(row.map(p=>[p.start,p]));return ordered.map(p=>byStart.get(p.start)||{...p,value:null,publication:null,source:null,held:false,status:'unknown'})});
}
function movementSeries(row){
 const ranked=p=>p?.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0&&typeof p.publication==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(p.publication)&&Number.isFinite(Date.parse(p.publication))&&p.publication<=p.end;
 return row.map((p,i)=>{
  const prev=row[i-1];let delta=null,kind='unknown';
  if(ranked(prev)&&ranked(p)&&p.publication>=prev.publication){
   if(p.publication>prev.publication){delta=prev.value-p.value;kind=delta>0?'up':delta<0?'down':'same'}
   else if(p.value===prev.value){kind='held'}
  }
  return {...p,delta,kind,previousPublication:prev?.publication||null};
 });
}
function movementHtml(players,rows){
 return '<section><h3>การเปลี่ยนแปลงอันดับแต่ละช่วง</h3><p class="hint">ค่าบวก = อันดับดีขึ้น · ค่าลบ = อันดับลดลง · 0 = อันดับเท่าเดิมในประกาศใหม่ · คงประกาศเดิมไม่ใช่การเปลี่ยนแปลงใหม่ · ไม่คำนวณข้ามช่วงที่ไม่มีอันดับหรือข้อมูลไม่ยืนยัน</p>'+rows.map((row,k)=>{
  const data=movementSeries(row),valid=data.filter(p=>p.delta!==null),name=players[k]?.name||'';
  const head='<h4>'+esc(name)+'</h4>';
  const table='<details><summary>ตารางการเปลี่ยนแปลงอันดับ</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ช่วง</th><th>อันดับ</th><th>เปลี่ยนแปลง</th><th>ประกาศก่อนหน้า / ปัจจุบัน</th></tr></thead><tbody>'+data.map(p=>'<tr><td>'+esc(p.label)+'</td><td>'+esc(p.status==='ranked'?'#'+p.value:p.status==='unranked'?'ไม่มีอันดับ':'—')+'</td><td>'+esc(p.delta===null?(p.kind==='held'?'คงประกาศเดิม':'—'):(p.delta>0?'+':'')+p.delta)+'</td><td>'+esc((p.previousPublication||'—')+' / '+(p.publication||'—'))+'</td></tr>').join('')+'</tbody></table></div></details>';
  if(!valid.length)return head+'<p>ยังไม่มีคู่ประกาศใหม่ที่ใช้เปรียบเทียบได้</p>'+table;
  const width=Math.max(360,data.length*74+60),left=44,mid=110,half=75,max=Math.max(1,...valid.map(p=>Math.abs(p.delta))),step=(width-left-12)/data.length;
  let svg='<svg role="img" aria-label="'+esc(name+' การเปลี่ยนแปลงอันดับ')+'" viewBox="0 0 '+width+' 218" style="min-width:'+width+'px;width:100%;height:auto">';
  for(const v of [-max,0,max]){const y=mid-half*v/max;svg+='<line x1="'+left+'" x2="'+(width-8)+'" y1="'+y+'" y2="'+y+'" stroke="currentColor" opacity=".2"/><text x="38" y="'+(y+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+v+'</text>'}
  data.forEach((p,i)=>{const x=left+(i+.5)*step,v=p.delta;
   if(v===null)svg+='<text x="'+x+'" y="'+(mid+4)+'" text-anchor="middle" font-size="10" fill="currentColor">'+(p.kind==='held'?'คงเดิม':'—')+'</text>';
   else{const y=mid-half*v/max,color=v>0?'#1767c5':v<0?'#c53030':'#8b9199',label=(v>0?'+':'')+v;svg+='<rect x="'+(x-14)+'" y="'+Math.min(y,mid)+'" width="28" height="'+Math.abs(y-mid)+'" fill="'+color+'"><title>'+esc(p.label+' · '+label+' · '+p.publication)+'</title></rect><text x="'+x+'" y="'+(y+(v<0?14:-5))+'" text-anchor="middle" font-size="10" fill="currentColor">'+label+'</text>'}
   svg+='<text x="'+x+'" y="205" text-anchor="middle" font-size="10" fill="currentColor">'+esc(p.label)+'</text>';
  });
  return head+'<p>เปรียบเทียบได้ '+valid.length+' / '+Math.max(0,data.length-1)+' ช่วงต่อเนื่อง</p><div class="scroll">'+svg+'</svg></div>'+table;
 }).join('')+'</section>';
}

// One shared calendar axis, independent scales. A lower rank is better.
function rankAxisStep(span){
 const raw=Math.max(1,span/4),power=10**Math.floor(Math.log10(raw));
 return Math.max(1,([1,2,2.5,5,10].find(n=>n*power>=raw)||10)*power);
}
function rankRangeOptions(period){
 return (period==='week'?[['all','ทั้งปี'],['last4','4 สัปดาห์ล่าสุด'],['last12','12 สัปดาห์ล่าสุด'],['last26','26 สัปดาห์ล่าสุด']]:[['all','ทั้งปี'],['last3','3 เดือนล่าสุด'],['last6','6 เดือนล่าสุด']]).concat([['custom','กำหนดวันที่เอง']]);
}
function selectRankRange(rows,range='all',period='month'){
 const sizes={last4:4,last12:12,last26:26,last3:3,last6:6};
 if(range==='all'||range==='custom'||!rankRangeOptions(period).some(([key])=>key===range))return rows;
 return rows.map(row=>row.slice(-sizes[range]));
}
function rankDateValid(v){return typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v}
function selectRankDates(rows,from,to){
 if(!rankDateValid(from)||!rankDateValid(to)||from>to)throw Error('กรุณาเลือกช่วงวันที่ที่ถูกต้อง');
 // Use period end, not overlap: never display a period-end observation after the selected end.
 return rows.map(row=>row.filter(p=>p.end>=from&&p.end<=to));
}
// One editable combo chart per player; use original period slots and signed deltas.
function rankNativeChartSheets(players,rows,scope={}){
 return players.flatMap((p,i)=>{
  const data=movementSeries(rows[i]||[]),valid=v=>v.status==='ranked'&&Number.isSafeInteger(v.value)&&v.value>0;
  if(!data.some(valid))return [];
  const values=[['ช่วงเวลา','อันดับดีขึ้น (+)','อันดับลดลง (-)','อันดับเท่าเดิม (0)','อันดับจริง'],...data.map(v=>[v.label||v.end||'',v.delta>0?v.delta:null,v.delta<0?v.delta:null,v.delta===0?0:null,valid(v)?v.value:null])];
  return [{name:'Chart '+(i+1)+' '+(p.name||''),rows:values,filter:false,chart:{kind:'rankingCombo',title:(p.name||'นักเทนนิส')+' · '+(scope.kind==='doubles'?'คู่รายบุคคล':'เดี่ยว')+' · '+(scope.period==='week'?'รายสัปดาห์':'รายเดือน')+' · '+(data[0]?.start||'')+' ถึง '+(data.at(-1)?.end||'')}}];
 });
}

function rankExportSheets(players,rows,scope={}){
 const details=[['นักเทนนิส','ประเภทชาย/หญิง','ประเภทอันดับ','ปี','ความถี่','ช่วง','วันที่เริ่มช่วง','วันที่สิ้นสุดช่วง','อันดับ','ความต่างอันดับ','สถานะอันดับ','สถานะเปลี่ยนแปลง','ประกาศก่อนหน้า','ประกาศปัจจุบัน','แหล่งข้อมูล','URL นักกีฬา']];
 const summary=[['นักเทนนิส','ประเภทชาย/หญิง','ประเภทอันดับ','ปี','ความถี่','วันเริ่มช่วงแรก','วันสิ้นสุดช่วงสุดท้าย','อันดับล่าสุดที่พบ','ดีที่สุดในช่วง','ต่ำที่สุดในช่วง','ดีขึ้น','ลดลง','เท่าเดิม','คงประกาศเดิม','ช่วงเปรียบเทียบได้','จำนวนช่วง','จำนวนช่วงที่มีอันดับ','จำนวนช่วงไม่มีอันดับ','จำนวนช่วงไม่ยืนยัน','ความต่างต้น–ปลาย','ผลรวมความต่างที่ยืนยันได้','ดีขึ้นมากที่สุด','ลดลงมากที่สุด','ดีขึ้นต่อเนื่อง','ลดลงต่อเนื่อง','Coverage สถานะ (%)','Coverage การเปรียบเทียบ (%)']];
 const category=scope.kind==='doubles'?'คู่รายบุคคล':'เดี่ยว',frequency=scope.period==='week'?'รายสัปดาห์':'รายเดือน',year=String(scope.year||'');
 const states={ranked:'มีอันดับ',unranked:'ไม่มีอันดับ',unknown:'ยังไม่ยืนยัน'},movement={up:'ดีขึ้น',down:'ลดลง',same:'เท่าเดิม',held:'คงประกาศเดิม',unknown:'เปรียบเทียบไม่ได้'};
 players.forEach((p,i)=>{
  const row=rows[i]||[],st=combinedStats(row),t=rankTrend(row),gender=p.gender==='men'?'ชาย':p.gender==='women'?'หญิง':'ไม่ระบุ';
  for(const v of movementSeries(row))details.push([p.name||'',gender,category,year,frequency,v.label||'',v.start||'',v.end||'',v.status==='ranked'&&Number.isSafeInteger(v.value)&&v.value>0?v.value:null,v.delta??null,states[v.status]||states.unknown,movement[v.kind]||movement.unknown,v.previousPublication||'',v.publication||'',v.source||'',p.url||'']);
  summary.push([p.name||'',gender,category,year,frequency,row[0]?.start||'',row.at(-1)?.end||'',st.latest?.value??null,st.best,st.worst,st.up,st.down,st.same,st.held,st.comparable,row.length,row.filter(v=>v.status==='ranked').length,row.filter(v=>v.status==='unranked').length,row.filter(v=>!['ranked','unranked'].includes(v.status)).length,t.endpointChange,t.observedNet,t.biggestUp,t.biggestDown,t.longestUp,t.longestDown,t.coverage,t.comparisonCoverage]);
 });
 const sheets=[{name:'Ranking detail',rows:details},{name:'Ranking summary',rows:summary}];
 if(year.includes('–')){
  const annual=[['นักเทนนิส','ประเภทอันดับ','ความถี่','ปี (วันสิ้นสุดช่วง)','อันดับล่าสุดที่พบ','ดีที่สุดในปี','ต่ำที่สุดในปี','ดีขึ้น','ลดลง','เท่าเดิม','คงประกาศเดิม','ช่วงเปรียบเทียบได้','จำนวนช่วง']];
  players.forEach((p,i)=>annualRankRows(rows[i]||[]).forEach(a=>annual.push([p.name||'',category,frequency,a.year,a.latest?.value??null,a.best,a.worst,a.up,a.down,a.same,a.held,a.comparable,a.periods])));
  sheets.push({name:'Annual comparison',rows:annual});
 }
 if(Array.isArray(scope.annualEvidence)){
  const best=[['นักเทนนิส','ประเภทอันดับ','ปีประกาศ','อันดับดีที่สุดที่พบ','พบครั้งแรก','พบครั้งล่าสุด','จำนวนประกาศที่อันดับดีที่สุด','มีอันดับ','ไม่มีอันดับ','ไม่ยืนยัน','ประกาศที่พบ','ประกาศที่คาดไว้','Coverage ประกาศ (%)','หลักฐานครั้งแรก']];
  players.forEach((p,i)=>(scope.annualEvidence[i]||[]).forEach(g=>best.push([p.name||'',category,g.year,g.best,g.firstDate,g.lastDate,g.bestCount,g.ranked,g.unranked,g.unknown,g.observed,g.expected,g.coverage,g.source||''])));
  sheets.push({name:'Annual best evidence',rows:best});
 }
 if(Array.isArray(scope.coverageAudits)){
  const audit=[['นักเทนนิส','ประเภทอันดับ','วันที่ประกาศ','ตามปฏิทิน','สถานะ','อันดับ','จำนวนรายการ','แหล่งข้อมูล']],totals=[['นักเทนนิส','ประเภทอันดับ','คาดไว้','มีอันดับ','ไม่มีอันดับ','ไม่พบประกาศ','ประกาศซ้ำ','ประกาศไม่ครบ','ค่าไม่ถูกต้อง','นอกปฏิทิน','ยืนยันได้','Coverage (%)','เป้าหมาย (%)','ขาดอีก','ปฏิทินยืนยัน']];
  players.forEach((p,i)=>{const a=scope.coverageAudits[i];if(!a)return;totals.push([p.name||'',category,a.expected,a.ranked,a.unranked,a.missing,a.duplicate,a.incomplete,a.invalid,a.unexpected,a.verified,a.coverage,a.target,a.additional,a.calendarVerified?'ใช่':'ไม่ใช่']);a.rows.forEach(r=>audit.push([p.name||'',category,r.date,r.expected?'ใช่':'ไม่ใช่',rankAuditNames[r.state],r.rank,r.records,r.source]))});
  sheets.push({name:'Coverage summary',rows:totals},{name:'Publication audit',rows:audit});
 }
 if(scope.master&&Array.isArray(scope.coverageAudits)){
  const t=rankMasterSummary(players,rows,scope.coverageAudits),manifest=[['รายการ','ข้อมูล'],['ประเภทอันดับ',category],['ความถี่',frequency],['ปี',year],['ช่วงตรวจสอบเริ่ม',scope.auditFrom||''],['ช่วงตรวจสอบสิ้นสุด',scope.auditTo||''],['นักกีฬาที่เลือก',t.players],['นักกีฬาที่พบอันดับในกราฟ',t.rankedPlayers],['วันประกาศ × นักกีฬา',t.expected],['ยืนยันได้',t.verified],['Coverage ถ่วงน้ำหนัก (%)',t.coverage],['ต่ำกว่าเป้าหมาย (ปฏิทินยืนยัน)',t.belowTarget],['ยังประเมินไม่ได้',t.unknownTarget],['ปฏิทินยังไม่ยืนยัน',t.unverifiedCalendars],['ไม่พบประกาศ',t.missing],['ประกาศซ้ำ',t.duplicate],['ประกาศไม่ครบ',t.incomplete],['ค่าอันดับไม่ถูกต้อง',t.invalid],['นอกปฏิทิน',t.unexpected],['ขอบเขต','ข้อมูลตามตัวกรองทั้งหมด ไม่ขึ้นกับการซูมหรือซ่อนเส้นกราฟ']];
  sheets.push({name:'Master overview',rows:manifest,filter:false});
  if(players.length>1){const pairs=[['นักกีฬา A','นักกีฬา B','ประเภทเดียวกัน','จำนวนประกาศเทียบได้','A อันดับดีกว่า','B อันดับดีกว่า','เท่ากัน','ประกาศร่วมล่าสุด','อันดับ A','อันดับ B','ความต่าง B − A']];
   rankComparisonPairs(players,rows).forEach(p=>pairs.push([players[p.a].name||'',players[p.b].name||'',p.sameList?'ใช่':'ไม่ใช่',p.sameList?p.comparable:null,p.sameList?p.aheadA:null,p.sameList?p.aheadB:null,p.sameList?p.ties:null,p.latest?.date||'',p.latest?.a??null,p.latest?.b??null,p.latest?.gap??null]));
   sheets.push({name:'Player comparison',rows:pairs});
  }
 }
 if(Array.isArray(scope.qualityArchives)){
  const keys=Object.keys(rankQualityLabels),summary=[['คลังอันดับ','ข้อมูลถึง','โปรไฟล์','ประกาศ','รายการอันดับ','ผ่านโครงสร้าง','คุณภาพโครงสร้าง (%)','ปฏิทินยืนยัน','เหตุผิดปกติรวม','รายละเอียดที่ไม่แสดง',...keys.map(k=>rankQualityLabels[k])]],issues=[['คลังอันดับ','ปัญหา','ตำแหน่ง','รายละเอียด']];
  for(const a of scope.qualityArchives){summary.push([a.key,a.today,a.profiles,a.publications,a.records,a.validRecords,a.recordQuality,a.calendarVerified?'ใช่':'ไม่ใช่',a.issueCount,a.omitted,...keys.map(k=>a[k])]);a.issues.forEach(x=>issues.push([a.key,rankQualityLabels[x.type],x.where,x.detail]))}
  sheets.push({name:'Database quality',rows:summary},{name:'Quality issues sample',rows:issues});
 }
 if(Array.isArray(scope.movementAlerts))sheets.push(...rankAlertSheets(players,scope.movementAlerts));
 if(scope.nativeCharts)sheets.push(...rankNativeChartSheets(players,rows,scope));
 return sheets;
}
// Preserve numeric negative deltas while neutralizing spreadsheet formulas in string fields.
function rankCSV(sheet){
 const quote=v=>{let t=String(v??'');if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"'};
 return '\uFEFF'+sheet.rows.map(row=>row.map(quote).join(',')).join('\r\n');
}
// Descriptive trends only: no interpolation, forecast, or invented ranks.
function rankTrend(row){
 const data=movementSeries(row),known=data.filter(p=>p.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0),changes=data.filter(p=>p.delta!==null),first=known[0]||null,last=known.at(-1)||null;
 const unranked=data.filter(p=>p.status==='unranked').length,unknown=data.length-known.length-unranked;
 let upRun=0,downRun=0,longestUp=0,longestDown=0;
 for(const p of data){
  if(p.delta>0){upRun++;downRun=0}else if(p.delta<0){downRun++;upRun=0}else if(p.kind!=='held'){upRun=0;downRun=0}
  longestUp=Math.max(longestUp,upRun);longestDown=Math.max(longestDown,downRun);
 }
 const bands=[{label:'1–10',max:10},{label:'11–50',max:50},{label:'51–100',max:100},{label:'101–250',max:250},{label:'251–500',max:500},{label:'501–1000',max:1000},{label:'1001+',max:Infinity}].map(b=>({...b,count:0}));
 for(const p of known)bands.find(b=>p.value<=b.max).count++;
 return {first,last,endpointChange:first&&last&&first.publication&&last.publication>first.publication?first.value-last.value:null,observedNet:changes.length?changes.reduce((n,p)=>n+p.delta,0):null,biggestUp:changes.some(p=>p.delta>0)?Math.max(...changes.map(p=>p.delta)):null,biggestDown:changes.some(p=>p.delta<0)?Math.min(...changes.map(p=>p.delta)):null,ranked:known.length,unranked,unknown,periods:data.length,coverage:data.length?100*(known.length+unranked)/data.length:null,comparisonCoverage:data.length>1?100*changes.length/(data.length-1):null,longestUp,longestDown,bands};
}
function rankTrendHtml(players,rows){
 const n=v=>v==null?'—':String(v),signed=v=>v==null?'—':(v>0?'+':'')+v,pct=v=>v==null?'—':v.toFixed(2)+'%';
 return '<section data-rh-trend><h3>วิเคราะห์แนวโน้มอันดับระยะยาว</h3><p class="hint">ความต่างต้น–ปลายเทียบประกาศที่พบครั้งแรกกับครั้งสุดท้าย ไม่ได้ยืนยันความต่อเนื่องระหว่างทาง · ผลรวมความต่างใช้เฉพาะคู่ประกาศต่อเนื่องที่เปรียบเทียบได้ · Coverage คือสัดส่วนช่วงที่ทราบสถานะอันดับหรือไม่มีอันดับ ไม่ใช่ความครบถ้วนทั่วโลก · คงประกาศเดิมไม่นับเพิ่มในสถิติต่อเนื่อง</p><div class="scroll"><table class="ranktable"><thead><tr><th>นักเทนนิส</th><th>อันดับแรกที่พบ</th><th>อันดับสุดท้ายที่พบ</th><th>ความต่างต้น–ปลาย</th><th>ผลรวมความต่างที่ยืนยันได้</th><th>ดีขึ้นมากที่สุด</th><th>ลดลงมากที่สุด</th><th>ดีขึ้นต่อเนื่อง (ครั้ง)</th><th>ลดลงต่อเนื่อง (ครั้ง)</th><th>Coverage สถานะ</th><th>Coverage การเปรียบเทียบ</th></tr></thead><tbody>'+rows.map((row,i)=>{const t=rankTrend(row);return '<tr><th>'+esc(players[i]?.name||'')+'</th><td>'+n(t.first?.value)+(t.first?'<small> · '+esc(t.first.publication||'—')+'</small>':'')+'</td><td>'+n(t.last?.value)+(t.last?'<small> · '+esc(t.last.publication||'—')+'</small>':'')+'</td>'+[signed(t.endpointChange),signed(t.observedNet),signed(t.biggestUp),signed(t.biggestDown),t.longestUp,t.longestDown,pct(t.coverage),pct(t.comparisonCoverage)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></div>'+rows.map((row,i)=>{const t=rankTrend(row);return '<h4>'+esc(players[i]?.name||'')+' · การกระจายอันดับ</h4><p>มีอันดับ '+t.ranked+' · ไม่มีอันดับ '+t.unranked+' · ยังไม่ยืนยัน '+t.unknown+' / '+t.periods+' ช่วง</p><div class="scroll"><table class="ranktable"><thead><tr><th>ช่วงอันดับ</th><th>จำนวนช่วง</th><th>สัดส่วนจากช่วงที่มีอันดับ</th></tr></thead><tbody>'+t.bands.map(b=>'<tr><th>'+b.label+'</th><td>'+b.count+'</td><td>'+(t.ranked?'<progress value="'+b.count+'" max="'+t.ranked+'" aria-label="'+b.label+'"></progress> '+pct(100*b.count/t.ranked):'—')+'</td></tr>').join('')+'</tbody></table></div>'}).join('')+'</section>';
}

function combinedStats(row){
 const data=movementSeries(row),ranks=data.filter(p=>p.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0),valid=data.filter(p=>p.delta!==null);
 return {latest:ranks.at(-1)||null,best:ranks.length?Math.min(...ranks.map(p=>p.value)):null,worst:ranks.length?Math.max(...ranks.map(p=>p.value)):null,up:valid.filter(p=>p.delta>0).length,down:valid.filter(p=>p.delta<0).length,same:valid.filter(p=>p.delta===0).length,held:data.filter(p=>p.kind==='held').length,comparable:valid.length};
}
// Viewport changes only the displayed slots, never the filtered analytical rows.
function rankViewport(total,view={}){
 total=Math.max(0,Math.trunc(Number(total)||0));
 const count=Math.max(0,Math.min(total,Math.trunc(Number(view.count)||total)));
 const start=Math.max(0,Math.min(total-count,Math.trunc(Number(view.start)||0)));
 return {start,count};
}
function rankViewAction(total,view,action){
 const {start,count}=rankViewport(total,view),min=Math.min(4,total),step=Math.max(1,Math.floor(count/2));
 if(action==='reset')return rankViewport(total);
 if(action==='left'||action==='right')return rankViewport(total,{start:start+(action==='left'?-step:step),count});
 if(action==='first'||action==='last')return rankViewport(total,{start:action==='first'?0:total-count,count});
 if(action==='in'||action==='out'){
  const next=action==='in'?Math.max(min,Math.ceil(count/2)):Math.min(total,count*2);
  // On first zoom show recent history, then keep the current center.
  const offset=count===total&&action==='in'?total-next:Math.round(start+(count-next)/2);
  return rankViewport(total,{start:offset,count:next});
 }
 return {start,count};
}
function rankInitialView(total,compact=false){
 return {...rankViewport(total,compact?{start:Math.max(0,total-4),count:Math.min(4,total)}:{}),compact:!!compact};
}
function rankViewDisabled(total,view,action){
 const {start,count}=rankViewport(total,view);
 if(action==='in')return count<=Math.min(4,total);
 if(action==='left'||action==='first')return start===0;
 if(action==='right'||action==='last')return start+count>=total;
 return count===total;
}
function rankViewControls(total,view=rankInitialView(total)){
 const buttons=[['first','แรกสุด'],['left','◀ ก่อนหน้า'],['in','+ ซูมเข้า'],['out','− ซูมออก'],['right','ถัดไป ▶'],['last','ล่าสุด'],['reset','แสดงทั้งหมด']];
 return '<div class="chart-controls" aria-label="มุมมองกราฟ">'+buttons.map(([key,label])=>'<button type="button" data-rh-view-action="'+key+'"'+(rankViewDisabled(total,view,key)?' disabled':'')+'>'+label+'</button>').join('')+'<span data-rh-view-status role="status">'+(view.count===total?'แสดงทั้งหมด '+total+' ช่วง':'แสดงช่วง '+(view.start+1)+'–'+(view.start+view.count)+' / '+total)+'</span></div><p class="hint">ซูม/เลื่อนเฉพาะมุมมอง · สถิติ ตาราง และ Export ยังคงใช้ช่วงตัวกรองทั้งหมด</p>';
}

function combinedChart(player,row,labels=true,view=null){
 const full=movementSeries(row),vp=rankViewport(full.length,view||{}),data=full.slice(vp.start,vp.start+vp.count),ranked=p=>p.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0;
 const ranks=full.filter(ranked).map(p=>p.value),valid=full.filter(p=>p.delta!==null),name=player?.name||'';
 if(!ranks.length)return '<p class="hint">ยังไม่มีอันดับที่ยืนยันในช่วงนี้</p>';
 const compact=view?.compact===true,padding=compact?56:76,width=compact?Math.max(380,data.length*72+112):Math.max(984,data.length*100+140),left=padding,right=width-padding,top=52,bottom=308,mid=(top+bottom)/2,half=(bottom-top)/2;
 const maxDelta=Math.max(1,...valid.map(p=>Math.abs(p.delta))),unit=Math.ceil(rankAxisStep(maxDelta*2)),max=2*unit*Math.max(1,Math.ceil(maxDelta/(2*unit)));
 const minRank=Math.min(...ranks),maxRank=Math.max(...ranks),rankStep=Math.ceil(rankAxisStep(Math.max(4,maxRank-minRank))),low=Math.max(1,Math.floor((minRank-1)/rankStep)*rankStep),high=Math.max(low+rankStep,Math.ceil((maxRank+1)/rankStep)*rankStep),step=(right-left)/Math.max(1,data.length),x=i=>left+(i+.5)*step,dy=v=>mid-half*v/max,ry=v=>top+(bottom-top)*(v-low)/(high-low);
 const text=(x,y,v,anchor='middle',attrs='')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" '+attrs+'>'+esc(v)+'</text>';
 const grid=[-max,-max/2,0,max/2,max].map(v=>'<line x1="'+left+'" x2="'+right+'" y1="'+dy(v)+'" y2="'+dy(v)+'" stroke="'+(v===0?'#89968f':'#d7dfcf')+'" stroke-width="'+(v===0?1.5:1)+'"/>'+text(left-10,dy(v)+4,v>0?'+'+v:v,'end')).join('');
 const tickValues=[low];for(let v=Math.ceil((low+1)/rankStep)*rankStep;v<high;v+=rankStep){if(ry(v)-ry(tickValues.at(-1))>=22&&ry(high)-ry(v)>=22)tickValues.push(v)}tickValues.push(high);
 const rankTicks=tickValues.map(v=>'<line x1="'+right+'" x2="'+(right+6)+'" y1="'+ry(v)+'" y2="'+ry(v)+'" stroke="#16644f"/>'+text(right+10,ry(v)+4,v,'start','fill="#16644f"')).join('');
 let bars='',points='',line='',barLabels='',rankLabels='',prev=false;
 data.forEach((p,i)=>{
  const px=x(i),v=p.delta;let barCenter=null;
  if(v!==null){const y=dy(v),color=v>0?'#1767c5':v<0?'#c53030':'#8b9199',label=(v>0?'+':'')+v,bw=Math.min(36,step*.48),h=Math.abs(y-mid),cy=v===0?mid:(y+mid)/2;
   barCenter=cy;
   bars+='<rect tabindex="0" role="button" data-rh-bar="'+i+'" x="'+(px-bw/2)+'" y="'+(v===0?mid-1:Math.min(y,mid))+'" width="'+bw+'" height="'+(v===0?2:h)+'" fill="'+color+'"><title>'+esc(name+' · '+p.label+' · เปลี่ยนแปลง '+label+' · #'+p.value+' · ประกาศ '+p.publication)+'</title></rect>';
   // Tiny bars still get a legible centered label with a contrasting backing.
   barLabels+='<g data-rh-bar-label="'+i+'"><title>'+esc(name+' · '+p.label+' · เปลี่ยนแปลง '+label+' · #'+p.value+' · ประกาศ '+p.publication)+'</title><rect x="'+(px-Math.max(13,label.length*4+4))+'" y="'+(cy-9)+'" width="'+(2*Math.max(13,label.length*4+4))+'" height="18" rx="3" fill="'+color+'"/>'+text(px,cy+4,label,'middle','fill="#fff" font-size="11" font-weight="700"')+'</g>';
  }else{barLabels+=text(px,mid+4,p.kind==='held'?'คงเดิม':'—','middle','font-size="10" fill="#667085"')}
  if(!ranked(p)){prev=false;return}
  const py=ry(p.value);line+=(prev?'L':'M')+px+' '+py+' ';prev=true;
  const tip=esc(name+' · '+p.label+' · #'+p.value+' · ประกาศ '+(p.publication||'—'));
  points+='<circle tabindex="0" role="button" aria-label="'+tip+'" cx="'+px+'" cy="'+py+'" r="5" fill="#16644f" stroke="#fff" stroke-width="1"><title>'+tip+'</title></circle>';
  if(labels){let labelY=py-11;if(barCenter!==null&&Math.abs(labelY-barCenter)<20)labelY=Math.min(labelY,barCenter-22);rankLabels+=text(px,labelY,p.value,'middle','data-rh-rank-label="'+i+'" fill="#16644f" font-size="12" font-weight="700" stroke="white" stroke-width="3" paint-order="stroke"');}
 });
 const svg='<svg data-rh-combined role="img" aria-label="'+esc(name+' อันดับและการเปลี่ยนแปลงอันดับ แกนคู่')+'" viewBox="0 0 '+width+' 356" style="min-width:'+width+'px;width:100%;height:auto" font-size="12">'+
 text(left,20,'Δ อันดับ (ซ้าย)','start','font-weight="700"')+text(right,20,'อันดับ (ขวา)','end','font-weight="700" fill="#16644f"')+
 grid+'<line x1="'+left+'" x2="'+left+'" y1="'+top+'" y2="'+bottom+'" stroke="#89968f"/><line x1="'+right+'" x2="'+right+'" y1="'+top+'" y2="'+bottom+'" stroke="#16644f"/>'+rankTicks+bars+
 '<path data-rh-rank-line d="'+line+'" fill="none" stroke="#16644f" stroke-width="2.5"/>'+barLabels+points+rankLabels+data.map((p,i)=>text(x(i),337,p.label)).join('')+'</svg>';
 const st=combinedStats(row),summary='<p data-rh-summary><b>อันดับล่าสุดที่พบ:</b> '+(st.latest?'#'+st.latest.value+' ('+esc(st.latest.label)+')':'—')+' · <b>ดีที่สุดในช่วง:</b> #'+st.best+' · <b>ต่ำสุดในช่วง:</b> #'+st.worst+' · <span style="color:#1767c5">ดีขึ้น '+st.up+'</span> / <span style="color:#c53030">ลดลง '+st.down+'</span> / เท่าเดิม '+st.same+' · คงประกาศเดิม '+st.held+' ช่วง</p>';
 return '<h4>'+esc(name)+'</h4>'+summary+'<p>เปรียบเทียบได้ '+valid.length+' / '+Math.max(0,full.length-1)+' ช่วงต่อเนื่อง (ตามตัวกรองทั้งหมด)</p><div class="scroll" tabindex="0" aria-label="เลื่อนแนวนอนเพื่อดูทุกช่วงเวลา">'+svg+'</div>';
}
// Export the complete chart, including off-screen periods, without external assets.
function rankImageSVG(player,row,labels=true,scope={}){
 const html=combinedChart(player,row,labels),m=html.match(/<svg data-rh-combined[^>]*viewBox="0 0 (\d+) (\d+)"[^>]*>([\s\S]*?)<\/svg>/);
 if(!m)throw Error('ไม่มีกราฟอันดับที่ยืนยันให้ส่งออก');
 const width=Number(m[1]),height=Number(m[2])+110,st=combinedStats(row),category=scope.kind==='doubles'?'คู่รายบุคคล':'เดี่ยว',frequency=scope.period==='week'?'รายสัปดาห์':'รายเดือน';
 const title=esc(player?.name||'นักเทนนิส'),span=esc((row[0]?.start||'—')+' ถึง '+(row.at(-1)?.end||'—'));
 return '<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'" font-family="Tahoma, Arial, sans-serif" font-size="12" color="#172b26" fill="#172b26" role="img" aria-label="'+title+' · กราฟอันดับสองแกน">'+
 '<rect width="'+width+'" height="'+height+'" fill="#ffffff"/><text x="76" y="25" font-size="18" font-weight="700">'+title+' · อันดับนักเทนนิส</text>'+
 '<text x="76" y="46">'+esc(category+' · '+frequency)+' · '+span+'</text>'+
 '<text x="76" y="66">ล่าสุดที่พบ #'+st.latest.value+' · ดีที่สุด #'+st.best+' · ต่ำที่สุด #'+st.worst+'</text>'+
 '<g transform="translate(0 78)">'+m[3]+'</g><g transform="translate(76 '+(height-15)+')"><rect y="-10" width="12" height="12" fill="#1767c5"/><text x="18">อันดับดีขึ้น</text><rect x="145" y="-10" width="12" height="12" fill="#c53030"/><text x="163">อันดับลดลง</text><rect x="290" y="-10" width="12" height="12" fill="#8b9199"/><text x="308">เท่าเดิม</text><path d="M410 -4H434" stroke="#16644f" stroke-width="3"/><text x="442">อันดับจริง</text></g></svg>';
}
function rankImageSize(width,height){
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<=0||height<=0)throw Error('ขนาดกราฟไม่ถูกต้อง');
 const scale=Math.min(2,8192/Math.max(width,height),Math.sqrt(16000000/(width*height)));
 return {width:Math.max(1,Math.floor(width*scale)),height:Math.max(1,Math.floor(height*scale))};
}
async function rankPNG(svg){
 const source=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml;charset=utf-8'}));
 try{
  const img=new Image();await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('แปลงภาพไม่สำเร็จ'));img.src=source});
  const size=rankImageSize(img.naturalWidth,img.naturalHeight),canvas=document.createElement('canvas');canvas.width=size.width;canvas.height=size.height;
  const ctx=canvas.getContext('2d');if(!ctx)throw Error('เบราว์เซอร์ไม่รองรับ Canvas');ctx.fillStyle='#ffffff';ctx.fillRect(0,0,size.width,size.height);ctx.drawImage(img,0,0,size.width,size.height);
  return await new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(Error('สร้าง PNG ไม่สำเร็จ')),'image/png'));
 }finally{URL.revokeObjectURL(source)}
}

function combinedHtml(players,rows,labels=true,compact=false){
 return '<section data-rh-main-chart><h3>อันดับและการเปลี่ยนแปลงอันดับ · กราฟแกนคู่</h3><p><b style="color:#1767c5">■ อันดับดีขึ้น</b> · <b style="color:#c53030">■ อันดับลดลง</b> · <b style="color:#16644f">━ อันดับนักเทนนิส</b></p><p class="hint">แกนซ้าย = ความต่างอันดับ (+ ดีขึ้น / − ลดลง) · แกนขวา = อันดับจริง (อันดับดีอยู่ด้านบน) · 0 คือประกาศใหม่อันดับเท่าเดิม · คงประกาศเดิมและข้อมูลไม่ยืนยันไม่สร้างแท่ง · ไม่คำนวณข้ามช่วงที่ขาดข้อมูล</p>'+rows.map((row,k)=>{const data=movementSeries(row);const hasRank=data.some(p=>p.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0),view=rankInitialView(row.length,compact);return '<div data-rh-view-panel="'+k+'">'+(hasRank?rankViewControls(row.length,view):'')+'<div data-rh-view-chart>'+combinedChart(players[k],row,labels,view)+'</div>'+(hasRank?'<output data-rh-local-detail aria-live="polite">แตะจุดหรือแท่งเพื่อดูรายละเอียด</output>':'')+'</div>'+(hasRank?'<div class="chart-controls"><button type="button" data-rh-image="png" data-rh-player="'+k+'">Export PNG</button><button type="button" data-rh-image="svg" data-rh-player="'+k+'">Export SVG</button></div>':'')+'<details><summary>ตารางการเปลี่ยนแปลงอันดับ</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ช่วง</th><th>อันดับ</th><th>เปลี่ยนแปลง</th><th>ประกาศก่อนหน้า / ปัจจุบัน</th></tr></thead><tbody>'+data.map(p=>'<tr><td>'+esc(p.label)+'</td><td>'+esc(p.status==='ranked'?'#'+p.value:p.status==='unranked'?'ไม่มีอันดับ':'—')+'</td><td>'+esc(p.delta===null?(p.kind==='held'?'คงประกาศเดิม':'—'):(p.delta>0?'+':'')+p.delta)+'</td><td>'+esc((p.previousPublication||'—')+' / '+(p.publication||'—'))+'</td></tr>').join('')+'</tbody></table></div></details>'}).join('')+'</section>';
}

let serial=0;const configs=new Map();
function placeholder(players,options={}){const id=String(++serial);configs.set(id,{players:players.map(p=>({name:p.name,url:canonical(p.url||p.explorerUrl),gender:p.gender||options.gender})),...options});return '<section class="box rank-history-widget" data-rank-history="'+id+'"><p role="status">กำลังโหลดกราฟอันดับรายสัปดาห์ / รายเดือน…</p></section>'}
const colors=['#16644f','#a0471e','#2563eb','#8a348c'];
function chart(players,rows,labels=true){const values=rows.flat().map(p=>p.value).filter(v=>v>0);if(!values.length)return '<p class="hint">ยังไม่มีอันดับที่ยืนยันในช่วงนี้ ดูสถานะและวันประกาศในตารางด้านล่าง</p>';const width=Math.max(984,rows[0].length*(players.length>2?150:104)+100),low=Math.max(1,Math.min(...values)-1),high=Math.max(...values)+1,x=i=>70+i*(width-110)/Math.max(1,rows[0].length-1),y=v=>90+160*(v-low)/(high-low),annotations=[],segments=[];
const grid=[...new Set([low,Math.round((low+high)/2),high])].map(v=>'<path d="M50 '+y(v)+'H'+(width-20)+'" stroke="#d7dfcf"/><text x="44" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
const lines=rows.map((row,k)=>{let path='',prev=null;const points=row.map((p,i)=>{if(!(p.value>0)){prev=null;return ''}const px=x(i),py=y(p.value);if(prev)segments.push([prev.x,prev.y,px,py]);path+=(prev?'L':'M')+px+' '+py+' ';prev={x:px,y:py};annotations.push({x:px,y:py,value:p.value,color:colors[k%4],lane:k});return '<circle tabindex="0" role="button" aria-label="'+esc(players[k].name+' · '+p.label+' · #'+p.value+' · ประกาศ '+p.publication)+'" cx="'+px+'" cy="'+py+'" r="5" fill="'+colors[k%4]+'"><title>'+esc(players[k].name+' · '+p.label+' · #'+p.value+' · ประกาศ '+p.publication)+'</title></circle>'}).join('');return '<path d="'+path+'" fill="none" stroke="'+colors[k%4]+'" stroke-width="2.5" '+(k%2?'stroke-dasharray="6 3"':'')+'/>'+points}).join('');
return '<div class="scroll" tabindex="0" aria-label="เลื่อนแนวนอนเพื่อดูทุกช่วงเวลา"><svg style="min-width:'+width+'px" viewBox="0 0 '+width+' 306" role="img" aria-label="กราฟอันดับ · อันดับดีอยู่ด้านบน">'+grid+rows[0].map((p,i)=>'<text x="'+x(i)+'" y="286" text-anchor="middle">'+esc(p.label)+'</text>').join('')+lines+(labels?rankPointLabels(annotations,segments,width):'')+'</svg></div>'}
// Compare only confirmed positive ranks on the same ranking list and publication date.
function rankComparisonPairs(players,rows){
 const result=[],known=p=>p?.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0&&rankDateValid(p.publication)&&p.publication<=p.end;
 for(let a=0;a<players.length;a++)for(let b=a+1;b<players.length;b++){
  const right=new Map((rows[b]||[]).map(p=>[p.start,p])),sameList=['men','women'].includes(players[a].gender)&&players[a].gender===players[b].gender;
  let aheadA=0,aheadB=0,ties=0,comparable=0,latest=null;const seen=new Set();
  for(const p of rows[a]||[]){const q=right.get(p.start);if(!sameList||!known(p)||!known(q)||p.publication!==q.publication||seen.has(p.publication))continue;
   seen.add(p.publication);comparable++;const gap=q.value-p.value;
   if(gap>0)aheadA++;else if(gap<0)aheadB++;else ties++;
   if(!latest||p.publication>latest.date)latest={date:p.publication,a:p.value,b:q.value,gap};
  }
  result.push({a,b,sameList,aheadA,aheadB,ties,comparable,latest});
 }
 return result;
}
function rankComparisonChart(players,rows,labels=true,selected=null){
 const slots=alignSeries(rows),indices=players.map((_,i)=>i).filter(i=>!selected||selected.includes(i)),valid=p=>p?.status==='ranked'&&Number.isSafeInteger(p.value)&&p.value>0;
 const values=slots.flatMap((row,i)=>indices.includes(i)?row.filter(valid).map(p=>p.value):[]);
 if(!values.length)return '<p class="hint">ไม่มีอันดับที่ยืนยันในชุดที่เลือก</p>';
 const periods=slots[0]||[],width=Math.max(984,periods.length*105+140),left=65,right=width-45,top=85,bottom=290,low=Math.max(1,Math.min(...values)-1),high=Math.max(low+1,Math.max(...values)+1),x=i=>left+(i+.5)*(right-left)/Math.max(1,periods.length),y=v=>top+(bottom-top)*(v-low)/(high-low),palette=['#16644f','#2563eb','#a0471e','#8a348c','#ad2460','#65721d'];
 const ticks=[...new Set([low,Math.round(low+(high-low)/4),Math.round((low+high)/2),Math.round(high-(high-low)/4),high])];
 const grid=ticks.map(v=>'<line x1="'+left+'" x2="'+right+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#d7dfcf"/><text x="'+(left-9)+'" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
 const annotations=[],segments=[];
 const lines=indices.map(k=>{const color=palette[k%palette.length];let path='',points='',prev=null;
  slots[k].forEach((p,i)=>{if(!valid(p)){prev=null;return}const px=x(i),py=y(p.value);if(prev)segments.push([prev.x,prev.y,px,py]);path+=(prev?'L':'M')+px+' '+py+' ';prev={x:px,y:py};annotations.push({x:px,y:py,value:p.value,color,lane:k});
   const tip=esc(players[k].name+' · '+p.label+' · #'+p.value+' · '+(p.publication||'—'));
   points+='<circle data-rh-compare-point="'+k+'" tabindex="0" role="button" aria-label="'+tip+'" cx="'+px+'" cy="'+py+'" r="5" fill="'+color+'" stroke="#fff"><title>'+tip+'</title></circle>';
  });return '<path data-rh-compare-line="'+k+'" d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2.5" '+(k%2?'stroke-dasharray="6 3"':'')+'/>'+points;
 }).join('');
 const annotationsHtml=labels?(typeof rankPointLabels==='function'?rankPointLabels(annotations,segments,width):annotations.map(p=>'<text x="'+p.x+'" y="'+(p.y-10-p.lane*12)+'" text-anchor="middle" font-weight="700" fill="'+p.color+'">'+p.value+'</text>').join('')):'';
 const legend=indices.map(i=>'<span style="color:'+palette[i%palette.length]+';font-weight:700">━ '+esc(players[i].name)+'</span>').join(' · ');
 return '<p>'+legend+'</p><div class="scroll" tabindex="0" aria-label="เลื่อนกราฟเปรียบเทียบอันดับ"><svg data-rh-compare-chart role="img" aria-label="กราฟเปรียบเทียบอันดับร่วมกัน อันดับดีอยู่ด้านบน" viewBox="0 0 '+width+' 326" style="min-width:'+width+'px;width:100%;height:auto" font-size="12">'+grid+lines+annotationsHtml+periods.map((p,i)=>'<text x="'+x(i)+'" y="314" text-anchor="middle">'+esc(p.label)+'</text>').join('')+'</svg></div>';
}
function rankComparisonHtml(players,rows,labels=true){
 if(players.length<2)return '';
 const pairs=rankComparisonPairs(players,rows);
 return '<section data-rh-comparison><h3>เปรียบเทียบอันดับนักเทนนิสหลายคน</h3><p class="hint">ใช้แกนอันดับและช่วงเวลาเดียวกัน · ข้อมูลขาดไม่ลากเส้นเชื่อม · ตารางเปรียบเทียบเฉพาะประกาศวันเดียวกันในประเภทชาย/หญิงเดียวกัน ไม่นับประกาศเดิมซ้ำ · อันดับดีกว่าไม่ใช่ผลชนะการแข่งขัน</p><div class="chart-controls" aria-label="เลือกเส้นกราฟ">'+players.map((p,i)=>'<button type="button" data-rh-compare-toggle="'+i+'" aria-pressed="true">'+esc(p.name)+'</button>').join('')+'</div><div data-rh-compare-body>'+rankComparisonChart(players,rows,labels)+'</div><div class="scroll"><table class="ranktable"><thead><tr><th>นักกีฬา A</th><th>นักกีฬา B</th><th>จำนวนประกาศเทียบได้</th><th>A อันดับดีกว่า</th><th>B อันดับดีกว่า</th><th>เท่ากัน</th><th>ประกาศร่วมล่าสุด</th><th>อันดับ A / B</th><th>ความต่าง B − A</th></tr></thead><tbody>'+pairs.map(p=>'<tr><th>'+esc(players[p.a].name)+'</th><th>'+esc(players[p.b].name)+'</th>'+(!p.sameList?'<td colspan="7">คนละประเภทหรือยังไม่ยืนยันประเภท</td>':[p.comparable,p.aheadA,p.aheadB,p.ties,p.latest?.date??'—',p.latest?p.latest.a+' / '+p.latest.b:'—',p.latest?(p.latest.gap>0?'+':'')+p.latest.gap:'—'].map(v=>'<td>'+esc(v)+'</td>').join(''))+'</tr>').join('')+'</tbody></table></div></section>';
}

async function mount(root){const config=configs.get(root.dataset.rankHistory);if(!config||root.dataset.mounted)return;root.dataset.mounted='yes';let seq=0;const now=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date()),initialYear=String(config.year||now.slice(0,4));
root.innerHTML='<h2>กราฟอันดับนักเทนนิส</h2><div class="chart-controls"><label>ประเภทอันดับ <select data-rh-kind><option value="singles">เดี่ยว</option><option value="doubles">คู่รายบุคคล</option></select></label><label>แสดงเป็น <select data-rh-period><option value="month">รายเดือน</option><option value="week">รายสัปดาห์</option></select></label><label>ปีเริ่มต้น <select data-rh-year></select></label><label>ปีสิ้นสุด <select data-rh-end-year><option value="">ปีเดียวกัน</option></select></label><label>ช่วงที่แสดง <select data-rh-range><option value="all">ทั้งปี</option></select></label><label data-rh-custom hidden>วันที่เริ่มต้น <input type="date" data-rh-from></label><label data-rh-custom hidden>วันที่สิ้นสุด <input type="date" data-rh-to></label><label><input type="checkbox" data-rh-labels checked> แสดงตัวเลขอันดับทุกจุด</label></div><p class="hint">อันดับดีอยู่ด้านบน · รายเดือนใช้ประกาศล่าสุดที่ยืนยันถึงสิ้นเดือน (เดือนปัจจุบันถึงวันข้อมูลล่าสุด) · รายสัปดาห์ใช้ประกาศถึงสิ้นสัปดาห์ · ช่องว่าง = ข้อมูลยังไม่ยืนยัน ไม่ใช่อันดับ 0 · คู่เป็นอันดับรายบุคคล</p><div class="chart-controls" data-rh-export-area><button type="button" data-rh-export="xlsx" disabled>Export Excel + กราฟ</button><button type="button" data-rh-export="csv" disabled>Export CSV</button><span data-rh-export-status role="status"></span></div><div data-rh-body role="status"></div><output data-rh-detail aria-live="polite">แตะจุด หรือใช้ Tab แล้ว Enter เพื่อดูอันดับและวันประกาศ</output>';
const kind=root.querySelector('[data-rh-kind]'),period=root.querySelector('[data-rh-period]'),year=root.querySelector('[data-rh-year]'),endYear=root.querySelector('[data-rh-end-year]'),labels=root.querySelector('[data-rh-labels]'),range=root.querySelector('[data-rh-range]'),from=root.querySelector('[data-rh-from]'),to=root.querySelector('[data-rh-to]'),body=root.querySelector('[data-rh-body]');kind.value=config.discipline||'singles';
const exports=[...root.querySelectorAll('[data-rh-export]')],exportStatus=root.querySelector('[data-rh-export-status]');let exportModel=null,imageModel=null;const chartViews=new Map();let comparisonSelection=null,compact=false,coverage21Reports=[],careerCheckDocs=[];
root.addEventListener('click',e=>{const b=e.target.closest('[data-rh-compare-toggle]');if(!b||!imageModel)return;const i=Number(b.dataset.rhCompareToggle),section=b.closest('[data-rh-comparison]');if(!Number.isSafeInteger(i)||!section||i<0||i>=config.players.length)return;const chosen=new Set(comparisonSelection||config.players.map((_,j)=>j));if(chosen.has(i)){if(chosen.size===1)return;chosen.delete(i)}else chosen.add(i);comparisonSelection=[...chosen];const chart=section.querySelector('[data-rh-compare-body]');if(chart)chart.innerHTML=rankComparisonChart(config.players,imageModel.rows,imageModel.labels,comparisonSelection);for(const control of section.querySelectorAll('[data-rh-compare-toggle]')){const selected=chosen.has(Number(control.dataset.rhCompareToggle));control.setAttribute('aria-pressed',String(selected));control.style.opacity=selected?'1':'.55'}});
root.addEventListener('click',e=>{const b=e.target.closest('[data-rh-view-action]');if(!b||b.disabled||!imageModel)return;const panel=b.closest('[data-rh-view-panel]'),i=Number(panel?.dataset.rhViewPanel),row=imageModel.rows[i];if(!panel||!row)return;const view={...rankViewAction(row.length,chartViews.get(i)||rankInitialView(row.length,compact),b.dataset.rhViewAction),compact};chartViews.set(i,view);const chart=panel.querySelector('[data-rh-view-chart]'),status=panel.querySelector('[data-rh-view-status]');if(!chart||!status)return;chart.innerHTML=combinedChart(config.players[i],row,imageModel.labels,view);status.textContent='แสดงช่วง '+(view.start+1)+'–'+(view.start+view.count)+' / '+row.length;for(const control of panel.querySelectorAll('[data-rh-view-action]')){const action=control.dataset.rhViewAction;control.disabled=rankViewDisabled(row.length,view,action)}});
root.addEventListener('click',async e=>{const b=e.target.closest('[data-rh-image]');if(!b||!imageModel||b.disabled)return;const model=imageModel,i=Number(b.dataset.rhPlayer),format=b.dataset.rhImage;if(!Number.isSafeInteger(i)||!model.rows[i]||!['png','svg'].includes(format))return;b.disabled=true;try{const svg=rankImageSVG(config.players[i],model.rows[i],model.labels,model.scope),blob=format==='png'?await rankPNG(svg):new Blob([svg],{type:'image/svg+xml;charset=utf-8'});if(imageModel!==model||!root.isConnected)return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=model.filename+'-player-'+(i+1)+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);exportStatus.textContent='สร้างภาพ '+format.toUpperCase()+' แล้ว'}catch(err){if(imageModel===model)exportStatus.textContent='ส่งออกภาพไม่สำเร็จ: '+err.message}finally{if(b.isConnected)b.disabled=false}});
function resetExport(){careerCheckDocs=[];coverage21Reports=[];exportModel=null;imageModel=null;chartViews.clear();comparisonSelection=null;for(const b of exports)b.disabled=true;exportStatus.textContent=''}
for(const b of exports)b.onclick=()=>{if(!exportModel)return;try{const xlsx=b.dataset.rhExport==='xlsx',X=window.RallybookExcel;if(xlsx&&!X?.workbook)throw Error('ระบบ Excel ยังไม่พร้อม');const {sheets,filename}=exportModel,bytes=xlsx?X.workbook(sheets):rankCSV(sheets[0]),url=URL.createObjectURL(new Blob([bytes],{type:xlsx?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=filename+(xlsx?'.xlsx':'.csv');a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);exportStatus.textContent='สร้างไฟล์แล้ว · '+(sheets[0].rows.length-1)+' แถว'}catch(e){exportStatus.textContent='ส่งออกไม่สำเร็จ: '+e.message}};
async function draw(){const request=++seq;resetExport();body.textContent='กำลังโหลดอันดับ…';try{const docs=await Promise.all(config.players.map(p=>{if(!['men','women'].includes(p.gender))throw Error('ยังไม่ยืนยันประเภทชาย/หญิง');return get('rank-chart-history/'+p.gender+'-'+kind.value+'.json.gz')}));if(request!==seq||!root.isConnected)return;const years=[...new Set(docs.flatMap(d=>d.publications.map(p=>p[0].slice(0,4))).concat(initialYear))].sort().reverse(),wanted=year.value||initialYear;year.innerHTML=years.map(y=>'<option value="'+y+'">'+y+'</option>').join('');year.value=years.includes(wanted)?wanted:years[0];const endChoices=yearEndChoices(year.value,years),previousEnd=endYear.value;endYear.innerHTML=endChoices.map(y=>'<option value="'+y+'">'+y+(y===year.value?' (ปีเดียวกัน)':'')+'</option>').join('');endYear.value=endChoices.includes(previousEnd)?previousEnd:year.value;const yearScope=year.value===endYear.value?year.value:year.value+'–'+endYear.value;const choices=rankRangeOptions(period.value).map(([key,label])=>[key,key==='all'&&year.value!==endYear.value?'ทุกปีที่เลือก':label]),selectedRange=range.value;range.innerHTML=choices.map(([key,label])=>'<option value="'+key+'">'+esc(label)+'</option>').join('');range.value=choices.some(([key])=>key===selectedRange)?selectedRange:'all';const aligned=alignSeries(docs.map((d,i)=>multiYearSeries(d,config.players[i].url,year.value,endYear.value,period.value))),custom=range.value==='custom';for(const el of root.querySelectorAll('[data-rh-custom]'))el.hidden=!custom;const min=year.value+'-01-01',max=aligned[0]?.at(-1)?.end||endYear.value+'-12-31';if(from.min!==min||to.max!==max){from.min=to.min=min;from.max=to.max=max;from.value=min;to.value=max}let rows=selectRankRange(aligned,range.value,period.value);if(custom){rows=selectRankDates(aligned,from.value,to.value);if(!rows[0]?.length){body.textContent='ไม่มีจุดสิ้นสุดสัปดาห์หรือเดือนในช่วงที่เลือก · กรุณาขยายช่วงวันที่';return}}const firstPeriod=rows[0]?.[0],lastPeriod=rows[0]?.at(-1),evidenceFrom=custom?from.value:firstPeriod?.start,evidenceTo=custom?to.value:lastPeriod?.end,lower=year.value+'-01-01',upper=endYear.value+'-12-31';const auditFrom=evidenceFrom&&evidenceFrom>lower?evidenceFrom:lower,auditTo=evidenceTo&&evidenceTo<upper?evidenceTo:upper;const annualEvidence=docs.map((doc,i)=>annualBestEvidence(doc,config.players[i].url,auditFrom,auditTo)),coverageAudits=docs.map((doc,i)=>rankCoverageAudit(doc,config.players[i].url,auditFrom,auditTo)),qualityArchives=rankQualityArchives(config.players,docs,kind.value),movementAlerts=docs.map((doc,i)=>rankMovementAlerts(doc,config.players[i].url,auditFrom,auditTo));careerCheckDocs=docs;coverage21Reports=[...new Map(docs.map((doc,i)=>{const key=config.players[i].gender+'-'+kind.value;return [key,rankArchiveCoverage(doc,key)]})).values()];compact=typeof window.matchMedia==='function'&&window.matchMedia('(max-width: 600px)').matches;const sheets=rankExportSheets(config.players,rows,{kind:kind.value,period:period.value,year:yearScope,annualEvidence,coverageAudits,qualityArchives,movementAlerts,nativeCharts:true,master:true,auditFrom,auditTo});body.innerHTML=rankMasterHtml(config.players,rows,coverageAudits,{year:yearScope,auditFrom,auditTo})+rankDashboardOverview(config.players,rows,annualEvidence,{kind:kind.value,period:period.value,year:yearScope})+ '<section data-rh-career-check><h3>Career High · ตรวจเทียบประวัติอันดับ</h3><p class="hint">ตรวจจากฐานโปรไฟล์เดียวกับหน้า Daily และคลังอันดับทั้งหมดของประเภทที่เลือก ไม่จำกัดช่วงวันที่กราฟ · ไม่เขียนทับข้อมูล</p><button type="button" data-rh-career-check-button>ตรวจเทียบ Career High</button><div data-rh-career-check-result role="status"></div></section>'+rankComparisonHtml(config.players,rows,labels.checked)+combinedHtml(config.players,rows,labels.checked,compact)+(year.value!==endYear.value?annualRankHtml(config.players,rows):'') +annualBestHtml(config.players,annualEvidence)+rankTrendHtml(config.players,rows)+rankAlertsHtml(config.players,movementAlerts)+rankLatestMoversSection()+rankCoverageHtml(config.players,coverageAudits)+rankQualityHtml(qualityArchives)+rankCoverage21Section(coverage21Reports)+rankHealthSection()+'<p>กราฟ'+(period.value==='week'?'รายสัปดาห์':'รายเดือน')+' · ปี '+esc(yearScope)+' · '+esc(choices.find(([key])=>key===range.value)?.[1]||'ทั้งปี')+(custom?' ('+esc(from.value)+' ถึง '+esc(to.value)+') · ใช้วันสิ้นสุดของแต่ละช่วง ไม่ใช้ข้อมูลหลังวันสิ้นสุดที่เลือก':'')+' · คำนวณความต่างเฉพาะช่วงที่แสดง จุดแรกไม่มีฐานเปรียบเทียบ · เลื่อนแนวนอนเพื่อดูครบทุกจุด</p><details open data-rh-history-table><summary>อันดับและวันประกาศทุกช่วงเวลา</summary><div class="scroll"><table class="ranktable"><thead><tr><th>ช่วงเวลา</th>'+config.players.map(p=>'<th>'+esc(p.name)+'</th>').join('')+'</tr></thead><tbody>'+rows[0].map((p,i)=>'<tr><th>'+esc(period.value==='week'?p.start+' ถึง '+p.end:p.label)+'</th>'+rows.map(r=>{const v=r[i];return '<td>'+(v.value>0?'<b>#'+v.value+'</b>':v.value===0?'ไม่มีอันดับในประกาศ':'ยังไม่ยืนยัน')+(v.publication?'<br><a href="'+esc(v.source)+'" target="_blank" rel="noopener">ประกาศ '+esc(v.publication)+'</a>'+(v.held?'<small> · ไม่มีประกาศใหม่ตามปฏิทินต้นทาง</small>':''):'')+'</td>'}).join('')+'</tr>').join('')+'</tbody></table></div></details>';if(sheets[0].rows.length>1){exportModel={sheets,filename:'Rallybook-rank-history-'+kind.value+'-'+period.value+'-'+yearScope+'-'+range.value+(custom?'-'+from.value+'-'+to.value:'')};imageModel={rows,labels:labels.checked,scope:{kind:kind.value,period:period.value},filename:exportModel.filename};for(const b of exports)b.disabled=false}}catch(e){if(request===seq)body.textContent='โหลดกราฟไม่สำเร็จ: '+e.message+' · เปลี่ยนตัวเลือกเพื่อลองอีกครั้ง'}}
root.addEventListener('click',e=>{const b=e.target.closest('[data-rh-jump]');if(!b)return;const selectors={alerts:'[data-rh-alerts]',quality:'[data-rh-quality]',coverage:'[data-rh-coverage]',comparison:'[data-rh-comparison]',annual:'[data-rh-annual-summary]',chart:'[data-rh-main-chart]',trend:'[data-rh-trend]',best:'[data-rh-annual-best]',table:'[data-rh-history-table]',export:'[data-rh-export-area]'},selector=selectors[b.dataset.rhJump];if(!selector)return;const target=root.querySelector(selector);if(target?.tagName==='DETAILS')target.open=true;target?.scrollIntoView?.({block:'start',behavior:'smooth'})});

root.addEventListener('click',async e=>{
 const load=e.target.closest('[data-rh-coverage21-load]'),exportButton=e.target.closest('[data-rh-coverage21-export]'),button=load||exportButton;if(!button||button.disabled)return;
 const section=button.closest('[data-rh-coverage21]'),status=section?.querySelector('[data-rh-coverage21-status]');if(!section||!status)return;
 if(load){
  const request=seq;load.disabled=true;status.textContent='กำลังตรวจคลังทั้ง 4 ประเภท…';
  try{const reports=await Promise.all(rankCoverageCategories.map(async key=>{try{return rankArchiveCoverage(await get('rank-chart-history/'+key+'.json.gz'),key)}catch(err){return {key,error:String(err.message||err)}}}));
   if(request!==seq||!root.isConnected||!section.isConnected)return;
   coverage21Reports=reports;section.querySelector('[data-rh-coverage21-result]').innerHTML=rankCoverage21Html(reports);status.textContent='โหลดสำเร็จ '+reports.filter(a=>!a.error).length+' / 4 ประเภท';
  }finally{if(load.isConnected)load.disabled=false}
 }else{
  try{const X=window.RallybookExcel;if(!X?.workbook)throw Error('ระบบ Excel ยังไม่พร้อม');if(!coverage21Reports.length)throw Error('ยังไม่มีผลตรวจสอบ');const bytes=X.workbook(rankCoverage21Sheets(coverage21Reports)),url=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=document.createElement('a');a.href=url;a.download='Rallybook-archive-coverage.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='สร้างรายงาน Excel แล้ว'}catch(err){status.textContent='ส่งออกไม่สำเร็จ: '+err.message}
 }
});

root.addEventListener('click',async e=>{
 const button=e.target.closest('[data-rh-health-check]');if(!button||button.disabled)return;
 const section=button.closest('[data-rh-health]'),status=section?.querySelector('[data-rh-health-status]');if(!section||!status)return;
 const request=seq;button.disabled=true;status.textContent='กำลังตรวจสถานะจากไฟล์ล่าสุด…';
 try{
  const read=async path=>{if(window.RallybookHubCore?.get)return window.RallybookHubCore.get(path);const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);if(!path.endsWith('.gz'))return r.json();const b=await r.arrayBuffer();return JSON.parse(new TextDecoder().decode(new Uint8Array(b)[0]===31?await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer():b))};
  let calendar=null,calendarError='';try{calendar=await read('daily/rankings/index.json')}catch(err){calendarError=String(err.message||err)}
  const now=new Date(),day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(now);
  const reports=await Promise.all(rankCoverageCategories.map(async key=>{try{return rankUpdateHealth(await read('rank-chart-history/'+key+'.json.gz'),key,calendar,now.toISOString(),day)}catch(err){return {key,error:String(err.message||err)}}}));
  if(request!==seq||!root.isConnected||!section.isConnected)return;
  section.querySelector('[data-rh-health-result]').innerHTML=rankHealthHtml(reports);
  status.textContent='ตรวจเมื่อ '+now.toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' · โหลดคลัง '+reports.filter(a=>!a.error).length+'/4'+(calendarError?' · โหลดปฏิทินไม่สำเร็จ: '+calendarError:'');
 }catch(err){if(request===seq&&section.isConnected)status.textContent='ตรวจไม่สำเร็จ: '+err.message}
 finally{if(button.isConnected)button.disabled=false}
});
root.addEventListener('click',async e=>{
 const b=e.target.closest('[data-rh-career-check-button]');if(!b||b.disabled||!careerCheckDocs.length)return;
 const section=b.closest('[data-rh-career-check]'),out=section?.querySelector('[data-rh-career-check-result]');if(!out)return;
 const request=seq,docs=careerCheckDocs,discipline=kind.value;b.disabled=true;out.textContent='กำลังตรวจเทียบ…';
 try{
  const resolver=window.RallybookCareerHigh;if(!resolver?.readProfileData||!window.RallybookHubCore?.get)throw Error('ระบบโปรไฟล์ยังไม่พร้อม');
  const data=await resolver.readProfileData(p=>window.RallybookHubCore.get(p));
  if(request!==seq||!section.isConnected)return;
  out.innerHTML=rankCareerCheckHtml(config.players.map((p,i)=>rankCareerArchiveCheck(p,docs[i],discipline,data,resolver)));
 }catch(err){if(request===seq&&section.isConnected)out.textContent='ตรวจเทียบไม่สำเร็จ: '+err.message}
 finally{if(b.isConnected)b.disabled=false}
});

// Keep the whole-archive results local to their mounted section; changing the
// chart filters invalidates old sections and never changes the main export.
const moverResults=new WeakMap();
root.addEventListener('click',async e=>{
 const load=e.target.closest('[data-rh-movers-load]'),exportButton=e.target.closest('[data-rh-movers-export]'),button=load||exportButton;if(!button||button.disabled)return;
 const section=button.closest('[data-rh-movers]'),status=section?.querySelector('[data-rh-movers-status]');if(!section||!status)return;
 if(load){
  const request=seq;load.disabled=true;section.querySelector('[data-rh-movers-export]').disabled=true;status.textContent='กำลังตรวจคลังทั้ง 4 ประเภท…';
  try{
   const reports=await Promise.all(rankCoverageCategories.map(async key=>{try{return rankLatestMovers(await get('rank-chart-history/'+key+'.json.gz'),key)}catch(err){return {key,error:String(err.message||err)}}}));
   if(request!==seq||!section.isConnected)return;
   moverResults.set(section,reports);
   section.querySelector('[data-rh-movers-result]').innerHTML=rankLatestMoversHtml(reports,section.querySelector('[data-rh-movers-filter]').value);
   section.querySelector('[data-rh-movers-export]').disabled=false;
   status.textContent='เปรียบเทียบได้ '+reports.filter(r=>r.status==='ready').length+' / 4 ประเภท';
  }catch(err){if(request===seq&&section.isConnected)status.textContent='ตรวจไม่สำเร็จ: '+err.message}
  finally{if(load.isConnected)load.disabled=false}
 }else{
  try{const reports=moverResults.get(section),X=window.RallybookExcel;if(!reports||!X?.workbook)throw Error('ระบบรายงานยังไม่พร้อม');
   const bytes=X.workbook(rankLatestMoversSheets(reports)),url=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=document.createElement('a');a.href=url;a.download='Rallybook-latest-ranking-movers.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='สร้างรายงานแล้ว';
  }catch(err){status.textContent='ส่งออกไม่สำเร็จ: '+err.message}
 }
});
root.addEventListener('change',e=>{
 const filter=e?.target?.closest?.('[data-rh-movers-filter]');
 if(!filter)return draw();
 const section=filter.closest('[data-rh-movers]'),reports=moverResults.get(section);
 if(reports)section.querySelector('[data-rh-movers-result]').innerHTML=rankLatestMoversHtml(reports,filter.value);
});for(const event of ['click','focusin','keydown'])root.addEventListener(event,e=>{if(event==='keydown'&&!['Enter',' '].includes(e.key))return;const point=e.target.closest('circle, [data-rh-bar], [data-rh-bar-label]');if(point?.querySelector('title')){if(event==='keydown')e.preventDefault();const detail=point.querySelector('title').textContent;root.querySelector('[data-rh-detail]').textContent=detail;const local=point.closest('[data-rh-view-panel]')?.querySelector('[data-rh-local-detail]');if(local)local.textContent=detail}});await draw()}
function scan(){document.querySelectorAll('[data-rank-history]:not([data-mounted])').forEach(mount)}
window.RallybookRankHistory={placeholder,series,periods,chart,mount,alignSeries,movementSeries,movementHtml,combinedChart,combinedHtml,combinedStats,rankAxisStep,rankRangeOptions,selectRankRange,selectRankDates,rankExportSheets,rankCSV,rankImageSVG,rankImageSize,multiYearSeries,yearEndChoices,annualRankRows,annualRankHtml,rankTrend,rankTrendHtml,annualBestEvidence,annualBestHtml,annualBestChart,rankDashboardOverview,rankDateBound,rankArchiveIndex,rankViewport,rankViewAction,rankComparisonPairs,rankComparisonChart,rankComparisonHtml,rankNativeChartSheets,rankCoverageAudit,rankCoverageHtml,rankInitialView,rankViewDisabled,rankMasterSummary,rankMasterHtml,rankDatabaseQuality,rankQualityArchives,rankQualityHtml,rankArchiveCoverage,rankCoverage21Sheets,rankCoverage21Html,rankUpdateHealth,rankHealthHtml,rankCareerArchiveCheck,rankCareerCheckHtml,rankMovementAlerts,rankAlertSheets,rankAlertsHtml,rankLatestMovers,rankLatestMoversSheets,rankLatestMoversHtml,rankPlayerIndex,rankPublicationObservation};if(typeof document!=='undefined'){new MutationObserver(scan).observe(document.documentElement,{childList:true,subtree:true});document.addEventListener('DOMContentLoaded',scan);scan()}
})();
