(()=>{'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(n,d)=>d? (100*n/d).toFixed(2)+'% ('+n+'/'+d+')':'— (0 ตัวอย่าง)';
const statuses={scheduled:'รอแข่ง',live:'กำลังแข่ง ณ เวลาตรวจ',postponed:'เลื่อน',cancelled:'ยกเลิก',unconfirmed:'รอตรวจสอบ'};
function selectEvents(events,from,days,query=''){
 const q=query.trim().toLowerCase(),end=new Date(from+'T00:00:00Z');end.setUTCDate(end.getUTCDate()+days-1);const to=days?end.toISOString().slice(0,10):null;
 return events.filter(e=>!q||[e.name,e.country].join(' ').toLowerCase().includes(q)).map(e=>({...e,dates:e.dates.filter(d=>d.date>=from&&(!to||d.date<=to))})).filter(e=>e.dates.length).sort((a,b)=>a.dates[0].date.localeCompare(b.dates[0].date)||a.name.localeCompare(b.name));
}
function dailyRankCoverageHtml(report){
 if(report?.basis!=='exact_daily_rank_projection'||!report.days||typeof report.days!=='object')return '';
 const keys=['rankA','pointsA','rankB','pointsB','both'];
 const valid=r=>r&&Number.isSafeInteger(r.eligible)&&r.eligible>=0&&keys.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0&&r[k]<=r.eligible)&&Number.isSafeInteger(r.conflictingIds)&&r.conflictingIds>=0;
 const rows=Object.entries(report.days).filter(([day,r])=>/^\d{4}-\d{2}-\d{2}$/.test(day)&&valid(r)).sort((a,b)=>b[0].localeCompare(a[0])).slice(0,30);
 const t=valid(report.today)?report.today:null;
 return '<details open><summary>อันดับโลก / คะแนนสะสม A/B บนหน้ารายวันจริง</summary>'+(t?'<p>วันนี้ · อันดับครบทั้งสองฝ่าย '+fmt(t.both,t.eligible)+' · ID ขัดแย้ง '+t.conflictingIds+'</p>':'')+'<div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่</th><th>คู่เข้าเกณฑ์</th><th>อันดับ A</th><th>คะแนน A</th><th>อันดับ B</th><th>คะแนน B</th><th>ครบ A/B</th><th>ID ขัดแย้ง</th></tr></thead><tbody>'+rows.map(([day,r])=>'<tr><td>'+esc(day)+'</td><td>'+r.eligible+'</td>'+keys.map(k=>'<td>'+fmt(r[k],r.eligible)+'</td>').join('')+'<td>'+r.conflictingIds+'</td></tr>').join('')+'</tbody></table></div><p>ตรวจจากข้อมูลอันดับที่ผูกกับ ID และเวลาแข่งขันบนหน้ารายวัน ไม่ใช่อันดับย้อนหลังในคลัง หรือจำนวนคู่ทั่วโลก · ไม่รวมคู่เสริมและ ID ขัดแย้ง</p></details>';
}
function qualityHtml(doc){
 const metrics=[['ราคา A/B มีหลักฐาน','priced','eligibleOdds',80],['คะแนนรายเกมถูกต้อง (21 คะแนน)','validGames','eligibleGames',null],['อันดับ BWF ครบ A/B','rankedBoth','confirmed',null]];
 const panel=(s,title)=>'<h4>'+esc(title)+'</h4><p>แมตช์ในคลัง '+s.records+' · ผลยืนยัน '+s.confirmed+' · ผลรอตรวจสอบ/ขัดแย้ง '+s.unconfirmed+'</p>'+metrics.map(([name,n,d,target])=>{const denominator=d==='eligibleGames'?(s.eligibleGames??s.confirmed):s[d];const rate=denominator?100*s[n]/denominator:null;return '<p>'+esc(name)+' · <strong>'+fmt(s[n],denominator)+'</strong>'+(target&&rate!==null?' · '+(rate>=target?'ถึงเป้าหมาย':'ต่ำกว่าเป้าหมาย')+' '+target+'%':'')+'<svg role="img" aria-label="'+esc(name+' '+fmt(s[n],denominator))+'" viewBox="0 0 300 12" preserveAspectRatio="none" style="display:block;width:100%;height:12px"><rect width="300" height="12" fill="currentColor" opacity=".12"/>'+(rate===null?'':'<rect width="'+3*rate+'" height="12" fill="'+(target&&rate<target?'#c53030':'#1767c5')+'"/>')+(target?'<line x1="'+3*target+'" x2="'+3*target+'" y1="0" y2="12" stroke="currentColor"/>':'')+'</svg></p>'}).join('');
 return dailyRankCoverageHtml(doc.dailyRankCoverage)+panel(doc.daily,'การแข่งขันจากคลังรายวัน')+panel(doc.archive,'ประวัติทั้งหมดในคลัง')+'<p>ราคา A/B เท่านั้น ไม่ใช่ความครอบคลุมทุกตลาดหรือทุก Bookmaker · ไม่มีฐานจำนวนแมตช์จริงทั่วโลกสำหรับคำนวณ Match Coverage 95%</p>';
}

const gapLabels={fresh:'สด ≤ 1 ชั่วโมง',stale:'เก่าเกิน 1 ชั่วโมง',missing:'ไม่มีราคาคู่',unverified:'หลักฐานไม่ครบ / ไม่ใช่ราคาปัจจุบัน'};
function freshnessHtml(f,scope='ตั้งแต่วันนี้'){
 if(!f)return '<p>ยังไม่มีรายงานความสดของราคาในคลังรุ่นนี้</p>';
 const rate=f.eligible?100*f.fresh/f.eligible:null;
 const groups=['fresh','stale','missing','unverified'];
 return '<h4>ความสดราคา Match Winner · A/B จาก Bookmaker เดียวกัน</h4><p>เฉพาะแมตช์รอแข่ง/กำลังแข่ง · '+esc(scope)+' · <strong>'+fmt(f.fresh,f.eligible)+'</strong>'+(rate===null?'':' · '+(rate>=80?'ถึง':'ต่ำกว่า')+'เป้าหมาย 80%')+'</p>'+groups.map(k=>'<p>'+gapLabels[k]+' · '+fmt(f[k],f.eligible)+'<svg role="img" aria-label="'+esc(gapLabels[k]+' '+fmt(f[k],f.eligible))+'" viewBox="0 0 300 12" preserveAspectRatio="none" style="width:100%;height:12px;display:block"><rect width="300" height="12" fill="currentColor" opacity=".1"/><rect width="'+(f.eligible?300*f[k]/f.eligible:0)+'" height="12" fill="'+(k==='fresh'?'#1767c5':'#c53030')+'"/></svg></p>').join('')+'<h4>แยกตามผู้ให้ข้อมูลแมตช์หลัก (ไม่ใช่ผู้ให้ราคา)</h4><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>Provider</th><th>แมตช์</th><th>สด</th><th>เก่า</th><th>ไม่มี</th><th>หลักฐานไม่ครบ</th></tr></thead><tbody>'+f.providers.map(p=>'<tr><td>'+esc(p.provider)+'</td><td>'+p.eligible+'</td><td>'+fmt(p.fresh,p.eligible)+'</td><td>'+p.stale+'</td><td>'+p.missing+'</td><td>'+p.unverified+'</td></tr>').join('')+'</tbody></table></div><p>ตรวจใบเสนอราคา Match Winner ที่เก็บในคลังรายวันและผูกกับแมตช์ได้ ณ เวลาสร้างรายงาน ไม่ได้ตรวจราคาทั้งหมดในตลาด</p>';
}
function gapRows(f,reason='',query=''){
 const q=query.trim().toLowerCase();return (f?.gaps||[]).filter(r=>(!reason||r.reason===reason)&&(!q||[r.a,r.b,r.competition,r.provider].join(' ').toLowerCase().includes(q)));
}
function gapCSV(rows){
 const header=['Date','Time','Match ID','A','B','Competition','Fixture provider','Reason'];
 const cell=v=>'"'+String(typeof v==='string'&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(v)?"'"+v:v??'').replace(/"/g,'""')+'"';
 return '\uFEFF'+[header,...rows.map(r=>[r.date,r.time,r.id,r.a,r.b,r.competition,r.provider,r.reason])].map(row=>row.map(cell).join(',')).join('\r\n');
}
function reportNotice(doc,now=new Date()){
 const t=Date.parse(doc?.generatedAt),n=Number(now);
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(now);
 if(!Number.isFinite(t)||t>n||doc?.asOf!==today)return 'คำเตือน: วันที่รายงานไม่ตรงกับวันนี้หรือเวลาไม่ถูกต้อง';
 if(n-t>3600000)return 'คำเตือน: รายงานเกิน 1 ชั่วโมง ไม่ใช่สถานะราคาปัจจุบัน';
 return '';
}
function gapHtml(rows){
 return '<p>พบ '+rows.length+' แมตช์ · แสดงสูงสุด 100 รายการ</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่ / เวลา</th><th>คู่แข่งขัน</th><th>รายการ</th><th>Provider</th><th>สาเหตุ</th></tr></thead><tbody>'+rows.slice(0,100).map(r=>'<tr><td><a href="sports-match.html?sport=badminton&amp;date='+encodeURIComponent(r.date)+'&amp;id='+encodeURIComponent(r.id)+'">'+esc(r.date)+' '+esc(r.time)+'</a></td><td>'+esc(r.a)+' – '+esc(r.b)+'</td><td>'+esc(r.competition)+'</td><td>'+esc(r.provider)+'</td><td>'+esc(gapLabels[r.reason]||r.reason)+'</td></tr>').join('')+'</tbody></table></div>';
}

const columnLabels={tournamentLevel:'ระดับทัวร์นาเมนต์',tournamentSeries:'ซีรีส์ทัวร์นาเมนต์',date:'วันที่แข่งขัน',verifiedKickoff:'วันและเวลาเริ่มตรงหลักฐาน',sourceEvidence:'แหล่งข้อมูล',observedAt:'เวลาตรวจข้อมูล',winner:'ผู้ชนะ (ผลปกติ)',game1:'Game 1',game2:'Game 2',game3:'Game 3 (เฉพาะผล 2:1)',tournamentCalendarId:'รหัสทัวร์นาเมนต์ที่ยืนยัน',hostCountryCode:'รหัสประเทศเจ้าภาพ',hostCity:'เมืองเจ้าภาพ',venue:'สนามแข่งขัน',prizeMoneyAmount:'จำนวนเงินรางวัล',prizeMoneyWithCurrency:'เงินรางวัลพร้อมสกุลเงิน',time:'เวลา',competition:'ทัวร์นาเมนต์',country:'ประเทศ',round:'รอบ',category:'ประเภท',participantA:'ผู้แข่งขัน A',participantB:'ผู้แข่งขัน B',status:'สถานะ',score:'ผลการแข่งขัน',gameScores:'คะแนนรายเกม',rankA:'อันดับโลก A',rankB:'อันดับโลก B',rankPointsA:'คะแนนสะสม A',rankPointsB:'คะแนนสะสม B',priceA:'ราคา A',priceB:'ราคา B',freshVerifiedWinner:'ราคา A/B ที่เลือก · ตรวจ ≤ 1 ชม.'};
function columnRows(doc,scope='today',onlyMissing=false){
 const raw=scope==='upcoming'?doc?.columnGapsUpcoming:scope==='today'?doc?.columnGapsToday:doc?.days?.find(d=>d.date===scope)?.columnGaps;
 if(!Array.isArray(raw))return null;
 return raw.filter(r=>r&&Object.hasOwn(columnLabels,r.column)&&Number.isSafeInteger(r.eligible)&&r.eligible>=0&&Number.isSafeInteger(r.missing)&&r.missing>=0&&r.missing<=r.eligible&&(!onlyMissing||r.missing>0)).map(r=>({...r,label:columnLabels[r.column],sources:Array.isArray(r.sources)?r.sources.filter(s=>typeof s==='string'):[]})).sort((a,b)=>b.missing-a.missing||a.label.localeCompare(b.label));
}
function columnHtml(rows){
 if(rows===null)return '<p>ยังไม่มีรายงานคอลัมน์ในช่วงที่เลือก</p>';
 if(!rows.length)return '<p>ไม่พบคอลัมน์ตามตัวกรอง</p>';
 return '<div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>คอลัมน์</th><th>ครบ / เข้าเกณฑ์</th><th>ขาด</th><th>% ครบ</th><th>กราฟ</th><th>แหล่งข้อมูลเป้าหมาย</th></tr></thead><tbody>'+rows.map(r=>{const n=r.eligible-r.missing,rate=r.eligible?100*n/r.eligible:null;return '<tr><td>'+esc(r.label)+'</td><td>'+n+' / '+r.eligible+'</td><td>'+r.missing+'</td><td>'+esc(rate===null?'—':rate.toFixed(2)+'%')+'</td><td>'+(rate===null?'—':'<svg role="img" aria-label="'+esc(r.label+' '+rate.toFixed(2)+'%')+'" viewBox="0 0 100 10" style="width:100px;height:10px"><rect width="100" height="10" fill="currentColor" opacity=".15"/><rect width="'+rate+'" height="10" fill="#1767c5"/></svg>')+'</td><td>'+esc(r.sources.join(' / '))+'</td></tr>'}).join('')+'</tbody></table></div><p>แต่ละคอลัมน์มีฐานต่างกัน · ไม่มีตัวอย่างไม่ใช่ 0% · แหล่งข้อมูลเป็นเป้าหมายค้นหา ไม่ใช่การรับรองว่ามีข้อมูลจริง</p>';
}
function columnCSV(rows,scope,generatedAt){
 const cell=v=>'"'+String(typeof v==='string'&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(v)?"'"+v:v??'').replace(/"/g,'""')+'"';
 return '\uFEFF'+[['Scope','Report generated','Column','Eligible','Available','Missing','Coverage %','Potential sources'],...(rows||[]).map(r=>[scope,generatedAt,r.column,r.eligible,r.eligible-r.missing,r.missing,r.eligible?(100*(r.eligible-r.missing)/r.eligible).toFixed(2):'',r.sources.join(' / ')])].map(r=>r.map(cell).join(',')).join('\r\n');
}

function columnTrendHtml(doc,column){
 if(!Object.hasOwn(columnLabels,column))return '';
 const days=(doc?.days||[]).slice(-30);
 const series=days.map(d=>({date:d.date,row:columnRows(doc,d.date)?.find(r=>r.column===column)}));
 const valid=series.filter(d=>d.row?.eligible>0);
 if(!valid.length)return '<p>ยังไม่มีตัวอย่างที่ใช้วัด '+esc(columnLabels[column])+' ใน 30 วันที่มีบันทึก</p>';
 return '<h4>แนวโน้มความครบถ้วน · '+esc(columnLabels[column])+'</h4><p>ล่าสุดไม่เกิน 30 วันที่มี snapshot · วันที่ไม่มีฐานตัวอย่างจะแสดง — ไม่ใช่ 0%</p>'+series.map(({date,row})=>{const rate=row?.eligible?100*(row.eligible-row.missing)/row.eligible:null;return '<div style="margin:6px 0"><small>'+esc(date)+' · '+(rate===null?'—':fmt(row.eligible-row.missing,row.eligible))+'</small><svg role="img" aria-label="'+esc(date+' '+(rate===null?'ไม่มีตัวอย่าง':rate.toFixed(2)+'%'))+'" viewBox="0 0 100 6" preserveAspectRatio="none" style="display:block;width:100%;height:6px"><rect width="100" height="6" fill="currentColor" opacity=".12"/>'+(rate===null?'':'<rect width="'+rate+'" height="6" fill="#1767c5"/>')+'</svg></div>'}).join('');
}
const gameReasons={missing_games:'ไม่มีคะแนนรายเกม',incomplete_games:'คะแนนรายเกมไม่ครบ',conflicting_games:'คะแนนขัดแย้ง',unknown_winner:'ไม่ยืนยันผู้ชนะ',invalid_shape:'รูปแบบคะแนนผิด',invalid_games_or_result:'คะแนนไม่สอดคล้องกติกา 21 คะแนนหรือผลการแข่งขัน'};
function gameQualityHtml(g){
 if(!g||!Array.isArray(g.categories)||!Array.isArray(g.providers)||!Array.isArray(g.gaps))return '<p>ยังไม่มีรายงานตรวจสอบคะแนนรายเกม</p>';
 const valid=r=>r&&Number.isSafeInteger(r.eligible)&&Number.isSafeInteger(r.valid)&&Number.isSafeInteger(r.missing)&&r.eligible>=0&&r.valid>=0&&r.missing>=0&&r.valid+r.missing===r.eligible;
 if(!valid(g)||!g.categories.every(valid)||!g.providers.every(valid)||g.categories.reduce((n,r)=>n+r.eligible,0)!==g.eligible||g.providers.reduce((n,r)=>n+r.eligible,0)!==g.eligible||g.gapCount!==g.missing||g.gaps.length>g.gapCount)return '<p>รายงานคะแนนไม่สอดคล้องกัน · ต้องตรวจสอบ</p>';
 const table=(rows,key,label)=>'<h5>'+esc(label)+'</h5><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>กลุ่ม</th><th>ครบ</th><th>ต้องตรวจ</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r[key])+'</td><td>'+fmt(r.valid,r.eligible)+'</td><td>'+r.missing+'</td></tr>').join('')+'</tbody></table></div>';
 return '<h4>ตรวจคะแนนรายเกม (21 คะแนน) · ประวัติในคลัง</h4><p>คะแนนถูกต้อง '+fmt(g.valid,g.eligible)+' · ต้องตรวจ '+g.missing+' แมตช์</p>'+table(g.categories,'category','แยกประเภทการแข่งขัน')+table(g.providers,'provider','แยกผู้ให้ข้อมูลแมตช์หลัก')+'<p>'+Object.entries(g.reasons||{}).map(([k,n])=>esc(gameReasons[k]||k)+' '+esc(n)).join(' · ')+'</p><details><summary>รายการที่ต้องตรวจ ('+g.gaps.length+' จาก '+g.gapCount+' แมตช์ ล่าสุด)</summary><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่</th><th>คู่แข่งขัน</th><th>ประเภท</th><th>Provider</th><th>สาเหตุ</th></tr></thead><tbody>'+g.gaps.map(r=>'<tr><td><a href="sports-match.html?sport=badminton&amp;date='+encodeURIComponent(r.date)+'&amp;id='+encodeURIComponent(r.id)+'">'+esc(r.date)+'</a></td><td>'+esc(r.a)+' – '+esc(r.b)+'</td><td>'+esc(r.category)+'</td><td>'+esc(r.provider)+'</td><td>'+esc(gameReasons[r.reason]||r.reason)+'</td></tr>').join('')+'</tbody></table></div></details><p>ไม่นับแมตช์ยุติกลางคัน ยกเลิก หรือผลขัดแย้งในฐานการตรวจคะแนนปกติ · ไม่ใช่ความครอบคลุมของการแข่งขันทั้งหมดทั่วโลก</p>';
}
function periodRows(doc,kind){
 const rows=doc?.periodCoverage?.[kind];
 if(!Array.isArray(rows))return null;
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 if(!rows.every(r=>r&&/^\d{4}-\d{2}-\d{2}$/.test(r.start)&&/^\d{4}-\d{2}-\d{2}$/.test(r.end)&&r.start<=r.end&&typeof r.partial==='boolean'&&['records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','observedDays'].every(k=>count(r[k]))&&r.confirmed<=r.records&&r.eligibleOdds<=r.records&&r.eligibleGames<=r.records&&r.priced<=r.eligibleOdds&&r.validGames<=r.eligibleGames&&r.rankedBoth<=r.confirmed))return null;
 return rows;
}
function periodHtml(rows){
 if(rows===null)return '<p>ยังไม่มีรายงานช่วงเวลาหรือข้อมูลไม่สอดคล้องกัน</p>';
 if(!rows.length)return '<p>ยังไม่มีแมตช์ในคลังสำหรับช่วงเวลานี้</p>';
 return '<p>แสดงล่าสุดสูงสุด 100 ช่วงเวลา · นับจากวันที่แข่ง ไม่ใช่ประวัติความสดของข้อมูลในแต่ละวัน · สัปดาห์เริ่มวันจันทร์ · ช่วงปัจจุบันยังไม่สิ้นสุด · วันที่ไม่มีแมตช์ในคลังไม่ถูกตีความว่าไม่มีการแข่งขันจริง</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>ช่วงวันที่</th><th>วันที่พบข้อมูล</th><th>แมตช์</th><th>ผลยืนยัน</th><th>ราคา A/B มีหลักฐาน</th><th>คะแนนรายเกม</th><th>อันดับ BWF A/B</th></tr></thead><tbody>'+rows.slice(0,100).map(r=>'<tr><td>'+esc(r.start)+(r.end===r.start?'':' – '+esc(r.end))+(r.partial?' · ยังไม่สิ้นสุด':'')+'</td><td>'+r.observedDays+'</td><td>'+r.records+'</td><td>'+fmt(r.confirmed,r.records)+'</td><td>'+fmt(r.priced,r.eligibleOdds)+'</td><td>'+fmt(r.validGames,r.eligibleGames)+'</td><td>'+fmt(r.rankedBoth,r.confirmed)+'</td></tr>').join('')+'</tbody></table></div>';
}
function periodCSV(rows,kind,generatedAt){
 const cell=v=>'"'+String(typeof v==='string'&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(v)?"'"+v:v??'').replace(/"/g,'""')+'"';
 const pct=(n,d)=>d?(100*n/d).toFixed(2):'';
 return '\uFEFF'+[['Period','Generated at','Start','End','Ongoing','Observed dates','Matches','Confirmed','Result %','Odds eligible','Priced','Odds %','Games eligible','Valid games','Game %','Ranked both','Rank %'],...(rows||[]).map(r=>[kind,generatedAt,r.start,r.end,r.partial,r.observedDays,r.records,r.confirmed,pct(r.confirmed,r.records),r.eligibleOdds,r.priced,pct(r.priced,r.eligibleOdds),r.eligibleGames,r.validGames,pct(r.validGames,r.eligibleGames),r.rankedBoth,pct(r.rankedBoth,r.confirmed)])].map(r=>r.map(cell).join(',')).join('\r\n');
}
const groupFields=['records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','unconfirmed'];
function groupRows(doc,scope,kind,query=''){
 if(!['provider','category','tournament'].includes(kind))return null;
 const report=doc?.coverageGroups?.[scope],rows=report?.[kind],total=report?.total;
 const valid=r=>r&&groupFields.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0)&&r.confirmed<=r.records&&r.eligibleOdds<=r.records&&r.eligibleGames<=r.records&&r.priced<=r.eligibleOdds&&r.validGames<=r.eligibleGames&&r.rankedBoth<=r.confirmed&&r.unconfirmed<=r.records;
 if(!Array.isArray(rows)||!valid(total)||!rows.every(r=>valid(r)&&typeof r.label==='string'&&typeof r.country==='string')||!groupFields.every(k=>rows.reduce((n,r)=>n+r[k],0)===total[k]))return null;
 const q=query.trim().toLowerCase();
 return rows.filter(r=>!q||[r.label,r.country].join(' ').toLowerCase().includes(q));
}
function groupHtml(rows,kind){
 if(rows===null)return '<p>ยังไม่มีรายงานแยกกลุ่มหรือข้อมูลไม่สอดคล้องกัน</p>';
 if(!rows.length)return '<p>ไม่พบข้อมูลตามตัวกรอง</p>';
 const meter=(n,d)=>fmt(n,d)+(d?'<svg role="img" aria-label="'+esc(fmt(n,d))+'" viewBox="0 0 100 8" style="width:100px;height:8px;display:block"><rect width="100" height="8" fill="currentColor" opacity=".12"/><rect width="'+100*n/d+'" height="8" fill="#1767c5"/></svg>':'');
 return '<p>พบ '+rows.length+' กลุ่ม · แสดงสูงสุด 100 กลุ่ม · '+(kind==='provider'?'ผู้ให้ข้อมูลแมตช์หลัก ไม่ใช่สถิติการเรียก API':kind==='tournament'?'ชื่อรายการและประเทศตามคลัง ไม่ใช่การยืนยันรหัสรายการหรือรุ่นการแข่งขัน':'แยกประเภท MS / WS / MD / WD / XD และไม่ระบุ')+'</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>กลุ่ม</th><th>แมตช์</th><th>ผลยืนยัน</th><th>ราคา A/B มีหลักฐาน</th><th>คะแนนรายเกม</th><th>อันดับ BWF A/B</th><th>ผลรอตรวจ</th></tr></thead><tbody>'+rows.slice(0,100).map(r=>'<tr><td>'+esc(r.label)+(r.country?' · '+esc(r.country):'')+'</td><td>'+r.records+'</td><td>'+meter(r.confirmed,r.records)+'</td><td>'+meter(r.priced,r.eligibleOdds)+'</td><td>'+meter(r.validGames,r.eligibleGames)+'</td><td>'+meter(r.rankedBoth,r.confirmed)+'</td><td>'+r.unconfirmed+'</td></tr>').join('')+'</tbody></table></div><p>ความครบถ้วนในคลังเท่านั้น · ไม่มีฐานตัวอย่างแสดง — · ราคาไม่ใช่การรับรองความสดปัจจุบัน</p>';
}
function groupCSV(rows,scope,kind,generatedAt){
 const cell=v=>'"'+String(typeof v==='string'&&/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(v)?"'"+v:v??'').replace(/"/g,'""')+'"';
 const pct=(n,d)=>d?(100*n/d).toFixed(2):'';
 return '\uFEFF'+[['Scope','Dimension','Generated at','Group','Country','Matches','Confirmed','Result %','Odds eligible','Priced','Odds %','Games eligible','Valid games','Game %','Ranked both','Rank %','Unconfirmed'],...(rows||[]).map(r=>[scope,kind,generatedAt,r.label,r.country,r.records,r.confirmed,pct(r.confirmed,r.records),r.eligibleOdds,r.priced,pct(r.priced,r.eligibleOdds),r.eligibleGames,r.validGames,pct(r.validGames,r.eligibleGames),r.rankedBoth,pct(r.rankedBoth,r.confirmed),r.unconfirmed])].map(r=>r.map(cell).join(',')).join('\r\n');
}
const trendMetrics={results:['confirmed','records','ผลยืนยัน'],odds:['priced','eligibleOdds','ราคา A/B มีหลักฐาน'],games:['validGames','eligibleGames','คะแนนรายเกม'],ranks:['rankedBoth','confirmed','อันดับ BWF A/B']};
function trendRows(doc,metric){
 if(!Object.hasOwn(trendMetrics,metric)||!Array.isArray(doc?.coverageTrend))return null;
 const [n,d]=trendMetrics[metric],now=Date.parse(doc.generatedAt);
 if(!Number.isFinite(now))return null;
 const seen=new Map();
 for(const r of doc.coverageTrend.slice(-168)){
  const t=Date.parse(r?.generatedAt);
  if(!Number.isFinite(t)||t>now||now-t>=604800000||!groupFields.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0)||r[n]>r[d]||r.confirmed>r.records||r.eligibleOdds>r.records||r.eligibleGames>r.records||r.priced>r.eligibleOdds||r.validGames>r.eligibleGames||r.rankedBoth>r.confirmed)continue;
  const hour=Math.floor(t/3600000),old=seen.get(hour);
  if(!old||t>=old.t)seen.set(hour,{t,stamp:r.generatedAt,n:r[n],d:r[d],rate:r[d]?100*r[n]/r[d]:null});
 }
 return [...seen.values()].sort((a,b)=>a.t-b.t);
}
function trendSnapshotHtml(rows,metric){
 if(rows===null)return '<p>ยังไม่มีประวัติการตรวจวัดรายชั่วโมง</p>';
 if(!rows.length)return '<p>ยังไม่มีตัวอย่างที่ตรวจสอบได้</p>';
 const label=trendMetrics[metric][2],first=rows[0],last=rows[rows.length-1];
 const delta=rows.length>1&&first.rate!==null&&last.rate!==null?last.rate-first.rate:null;
 const start=first.t,end=last.t,span=Math.max(3600000,end-start);
 const x=r=>40+880*(r.t-start)/span,y=r=>120-0.85*r.rate;
 const points=rows.filter(r=>r.rate!==null);
 const timeLabel=r=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',dateStyle:'short',timeStyle:'short'}).format(new Date(r.t));
 let lines='';
 for(let i=1;i<rows.length;i++)if(rows[i-1].rate!==null&&rows[i].rate!==null&&Math.floor(rows[i].t/3600000)-Math.floor(rows[i-1].t/3600000)===1)lines+='<line x1="'+x(rows[i-1])+'" y1="'+y(rows[i-1])+'" x2="'+x(rows[i])+'" y2="'+y(rows[i])+'" stroke="#1767c5" stroke-width="2"/>';
 return '<h4>'+esc(label)+' · ประวัติการวัดจริง</h4><p>ล่าสุด '+fmt(last.n,last.d)+' · '+esc(timeLabel(last))+' · '+rows.length+' รอบที่มีรายงาน'+(delta===null?' · ยังไม่มีฐานเปรียบเทียบ':' · เปลี่ยนแปลง '+(delta>=0?'+':'')+delta.toFixed(2)+' จุดเปอร์เซ็นต์')+'</p><div style="overflow-x:auto"><svg role="img" aria-label="'+esc(label)+'" viewBox="0 0 960 150" style="min-width:480px;width:100%">'+[0,25,50,75,100].map(v=>'<line x1="40" x2="920" y1="'+(120-.85*v)+'" y2="'+(120-.85*v)+'" stroke="currentColor" opacity=".15"/><text x="4" y="'+(124-.85*v)+'" font-size="10" fill="currentColor">'+v+'%</text>').join('')+lines+points.map(r=>'<circle cx="'+x(r)+'" cy="'+y(r)+'" r="3" fill="#1767c5"><title>'+esc(timeLabel(r)+' · '+fmt(r.n,r.d))+'</title></circle>').join('')+points.slice(-8).map(r=>'<text x="'+x(r)+'" y="'+(y(r)-7)+'" font-size="9" text-anchor="middle" fill="currentColor">'+r.rate.toFixed(1)+'%</text>').join('')+'</svg></div><p>'+esc(timeLabel(first))+' – '+esc(timeLabel(last))+' (เวลาไทย) · เวลาที่ไม่มีรายงานไม่เติมจุดหรือเชื่อมเส้น · การเปลี่ยนแปลงอาจเกิดจากจำนวนแมตช์หรือข้อมูลที่เปลี่ยน ไม่ใช่จำนวนที่กู้คืนโดยตรง</p><details><summary>รายละเอียดแต่ละรอบ</summary><table class="detail-table"><thead><tr><th>เวลารายงาน</th><th>ครบ / เข้าเกณฑ์</th></tr></thead><tbody>'+[...rows].reverse().map(r=>'<tr><td>'+esc(timeLabel(r))+'</td><td>'+fmt(r.n,r.d)+'</td></tr>').join('')+'</tbody></table></details>';
}
function editionEvidenceHtml(a){
 const p=a?.editionEvidenceReview,keys=['disputedRows','uniqueOfficialCandidates','ambiguousOfficialCandidates','noOfficialCandidate','insufficientFixtureEvidence','automaticCorrections'];
 if(!p)return '<p>ยังไม่มีผลตรวจหลักฐาน BWF รอบใหม่ (รายงานรุ่นเดิม)</p>';
 if(!keys.every(k=>Number.isSafeInteger(p[k])&&p[k]>=0)||p.automaticCorrections!==0||p.disputedRows!==a.editionYearConflict||keys.slice(1,5).reduce((sum,k)=>sum+p[k],0)!==p.disputedRows||!Array.isArray(p.examples))return '<p>รายงานหลักฐานปีแข่งขันไม่สอดคล้องกัน · ยังไม่นำไปใช้</p>';
 const links=p.examples.slice(0,50).filter(e=>e&&typeof e.fixtureId==='string'&&typeof e.officialFixtureId==='string'&&typeof e.calendarId==='string'&&typeof e.date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(e.date)&&e.basis==='exact_full_names_kickoff_category_review_only');
 const matchLink=(id,date)=>'<a href="sports-match.html?sport=badminton&amp;date='+encodeURIComponent(date)+'&amp;id='+encodeURIComponent(id)+'">'+esc(id)+'</a>';
 const labels=[['พบหลักฐาน BWF ตรงเพียงหนึ่งรายการ','uniqueOfficialCandidates'],['พบหลายรายการ ต้องตรวจเพิ่ม','ambiguousOfficialCandidates'],['ไม่พบหลักฐาน BWF','noOfficialCandidate'],['ข้อมูลคู่แข่งขันไม่พอสำหรับตรวจ','insufficientFixtureEvidence']];
 return '<h4>ตรวจหลักฐาน BWF สำหรับปีแข่งขันที่ขัดแย้ง</h4><p>จำนวนคู่ที่ต้องตรวจ '+p.disputedRows+' · แก้ไขอัตโนมัติ 0 คู่</p><table class="detail-table"><thead><tr><th>ผลตรวจ</th><th>จำนวน</th><th>สัดส่วน</th></tr></thead><tbody>'+labels.map(([label,k])=>'<tr><td>'+esc(label)+'</td><td>'+p[k]+'</td><td>'+fmt(p[k],p.disputedRows)+'</td></tr>').join('')+'</tbody></table><p>เป็นหลักฐานเพื่อทบทวนเท่านั้น ไม่ใช่การยืนยันแก้ปีหรือรวมคู่แข่งขัน</p>'+(links.length?'<details><summary>ตัวอย่างคู่ที่พบหลักฐานตรง '+links.length+' รายการ</summary><table class="detail-table"><thead><tr><th>วัน</th><th>คู่ที่ขัดแย้ง</th><th>คู่ BWF</th><th>รหัสปฏิทิน</th></tr></thead><tbody>'+links.map(e=>'<tr><td>'+esc(e.date)+'</td><td>'+matchLink(e.fixtureId,e.date)+'</td><td>'+matchLink(e.officialFixtureId,e.date)+'</td><td>'+esc(e.calendarId)+'</td></tr>').join('')+'</tbody></table></details>':'');
}
function historicalCalendarHtml(r,now=Date.now()){
 const unavailable='<p>ยังไม่มีรายงานหลักฐานทัวร์นาเมนต์ย้อนหลัง</p>';
 if(r?.status==='archive_unavailable_or_invalid')return '<p>อ่านคลังทัวร์นาเมนต์ย้อนหลังไม่สำเร็จ</p>';
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 const checked=Date.parse(r?.checkedAt);
 if(r?.status!=='historical_calendar_evidence_coverage'||r.historicalEvidenceNotCurrentFreshness!==true||r.productionWrites!==0||r.requestsAttempted!==0||r.publicationEnabled!==false||!Number.isFinite(checked)||checked>now||!count(r.requestedDates)||r.requestedDates<1||r.requestedDates>30||!count(r.observedDates)||!Array.isArray(r.missingDates)||r.observedDates+r.missingDates.length!==r.requestedDates||!count(r.retainedFixtureOccurrences))return unavailable;
 const fields=['tournamentCalendarId','hostCountryCode','hostCity','tournamentLevel','tournamentSeries','venue','prizeMoneyAmount','prizeMoneyWithCurrency'];
 const metric=m=>m&&count(m.available)&&count(m.eligible)&&m.available<=m.eligible;
 const rows=fields.map(k=>[k,r.columns?.[k]]);
 if(r.retainedFixtureOccurrences&&!rows.every(([k,m])=>m&&metric(m.currentFresh)&&metric(m.validAtBoardAttempt)&&count(m.retainedOnlyAvailable)&&m.currentFresh.eligible===r.retainedFixtureOccurrences&&m.validAtBoardAttempt.eligible<=r.retainedFixtureOccurrences&&m.retainedOnlyAvailable<=m.validAtBoardAttempt.available))return unavailable;
 return '<h4>หลักฐานทัวร์นาเมนต์ย้อนหลัง / Historical Calendar Evidence</h4><p>ตรวจ '+r.observedDates+'/'+r.requestedDates+' วัน · '+r.retainedFixtureOccurrences+' รายการ · ณ '+esc(r.checkedAt)+(now-checked>3600000?' · รายงานเกิน 1 ชั่วโมง':'')+'</p><p>หลักฐานที่ใช้ได้ ณ รอบบันทึกเดิม ไม่ใช่ข้อมูลสดปัจจุบัน และไม่ใช่การเติมข้อมูลใหม่</p>'+(r.retainedFixtureOccurrences?'<table class="detail-table"><thead><tr><th>Column</th><th>ใช้ได้ ณ รอบเดิม</th><th>ยังสด ณ รอบตรวจ</th><th>ใช้ได้เฉพาะรอบเดิม</th></tr></thead><tbody>'+rows.map(([k,m])=>'<tr><td>'+esc(columnLabels[k]||k)+'</td><td>'+fmt(m.validAtBoardAttempt.available,m.validAtBoardAttempt.eligible)+'</td><td>'+fmt(m.currentFresh.available,m.currentFresh.eligible)+'</td><td>'+m.retainedOnlyAvailable+'</td></tr>').join('')+'</tbody></table>':'<p>ไม่มีรายการที่เข้าเงื่อนไข</p>');
}
function calendarAuditHtml(a){
 if(!a||!Array.isArray(a.editionReview))return '<p>ยังไม่มีรายงานตรวจสอบปีทัวร์นาเมนต์</p>';
 const n=v=>Number.isSafeInteger(v)&&v>=0?v:0;
 const groups=a.editionReview.slice(0,50);
 return editionEvidenceHtml(a)+'<h4>ตรวจสอบข้อมูลทัวร์นาเมนต์ / Edition Review</h4><p>เชื่อมโยงได้ '+n(a.matched)+' · ไม่ตรง '+n(a.unmatched)+' · ปีขัดแย้ง '+n(a.editionYearConflict)+' · ชื่อกำกวม '+n(a.ambiguous)+' · รหัสตรงช่วยแยก '+n(a.nativeIdDisambiguated)+'</p><p>สนาม '+n(a.venue)+' · จำนวนเงินรางวัล (ยังไม่ยืนยันสกุลเงิน) '+n(a.prizeMoney)+' · ประเทศเจ้าภาพ '+n(a.hostCountry)+'</p><p>แสดง '+groups.length+' จาก '+n(a.editionReviewGroupCount)+' กลุ่มที่ปีขัดแย้ง · ข้อมูลฝั่งปฏิทินเป็นตัวเลือกตรวจสอบ ไม่ใช่การเชื่อมโยงที่ยืนยันแล้ว</p>'+groups.map(g=>'<details><summary>'+esc(g.fixtureLabel)+' · '+esc(g.provider)+' · '+n(g.matches)+' แมตช์</summary><p>ปีตามแหล่งเดิม '+esc(g.fixtureYear)+' · วันที่แมตช์ '+esc(g.firstDate)+' – '+esc(g.lastDate)+'</p><p>รายการในปฏิทินที่ต้องตรวจสอบ</p><ul>'+ (Array.isArray(g.candidates)?g.candidates:[]).map(e=>'<li>'+esc(e.name)+' · '+esc(e.id)+' · '+esc(e.from)+' – '+esc(e.to)+'</li>').join('')+'</ul><p>ตัวอย่างแมตช์ (สูงสุด 5)</p>'+ (Array.isArray(g.sampleMatchIds)?g.sampleMatchIds:[]).slice(0,5).map(r=>'<p><a href="sports-match.html?sport=badminton&amp;date='+encodeURIComponent(r.date)+'&amp;id='+encodeURIComponent(r.id)+'">'+esc(r.date)+' · '+esc(r.id)+'</a></p>').join('')+'</details>').join('');
}
function providerBoardHealthHtml(r,now=Date.now()){
 const missing='<p>ยังไม่มีรายงานสุขภาพบอร์ดรายวันจากแหล่งข้อมูล</p>';
 const checked=Date.parse(r?.checkedAt);
 if(r?.status!=='exact_day_provider_board_health'||r.scope!=='exact_bangkok_day_dated_board_only'||r.requestsAttempted!==0||r.fixtureFreshnessVerified!==false||!Number.isFinite(checked)||checked>now||!Array.isArray(r.providers)||r.providers.length!==2)return missing;
 const states={no_exact_day_evidence:'ไม่มีหลักฐานตรงวัน',invalid_attempt_evidence:'หลักฐานการตรวจไม่ถูกต้อง',no_usable_observation:'ไม่มีข้อมูลที่ใช้ได้',stale_observation:'ข้อมูลเดิมเกิน 1 ชม.',recent_full_observation:'ตรวจบอร์ดสำเร็จภายใน 1 ชม.',recent_partial_observation:'ข้อมูลบางส่วนภายใน 1 ชม.'};
 const names=['Scores24','Betapilive'];
 if(!names.every((n,i)=>r.providers[i]?.provider===n&&Object.hasOwn(states,r.providers[i].state)))return missing;
 const age=p=>Number.isSafeInteger(p.ageSeconds)&&p.ageSeconds>=0?Math.floor((p.ageSeconds+(now-checked)/1000)/60)+' นาที':'—';
 const count=p=>Number.isSafeInteger(p.lastUsableRows)&&p.lastUsableRows>=0?p.lastUsableRows:'—';
 return '<h4>สุขภาพบอร์ดประจำวัน / Provider Board Health</h4><p>วันที่ '+esc(r.date)+' · ตรวจเมื่อ '+esc(r.checkedAt)+(now-checked>3600000?' · รายงานเกิน 1 ชั่วโมง':'')+'</p><p>Source index: '+esc(r.sourceIndexAt||'ไม่มีหลักฐาน')+(r.sourceIndexStale===true?' · เกิน 1 ชั่วโมง':'')+'</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>Provider</th><th>ผลตรวจล่าสุด</th><th>สถานะข้อมูลที่ใช้ได้ ณ รอบตรวจ</th><th>เวลาข้อมูลล่าสุด</th><th>อายุข้อมูล</th><th>จำนวนรายการ</th></tr></thead><tbody>'+r.providers.map(p=>'<tr><td>'+esc(p.provider)+'</td><td>'+esc(p.attemptStatus||'—')+'</td><td>'+esc(states[p.state])+'</td><td>'+esc(p.lastUsableAt||'—')+'</td><td>'+age(p)+'</td><td>'+count(p)+'</td></tr>').join('')+'</tbody></table></div><p>ตรวจเฉพาะบอร์ดที่มีวันที่ตรงกัน ไม่ใช่ความสดของทุกคู่แข่งขัน ไม่ใช่การยืนยันว่าดึงข้อมูลครบทุกลีก และไม่ใช่จำนวนคำขอ HTTP</p>';
}
function sourcePerformanceHtml(p,scope='latest'){
 const raw=p?.[scope],keys=['ok','partial','failed','deferred','not_configured','retained'];
 if(!['latest','totals'].includes(scope)||p?.basis!=='reported_scopes_not_http_requests'||!raw||typeof raw!=='object'||Array.isArray(raw))return '<p>ยังไม่มีรายงานประสิทธิภาพแหล่งข้อมูล</p>';
 const rows=Object.entries(raw).filter(([name,c])=>c&&keys.every(k=>Number.isSafeInteger(c[k])&&c[k]>=0));
 if(!rows.length)return '<p>ยังไม่มีผลตรวจแหล่งข้อมูลในช่วงนี้</p>';
 return '<p>เวลารายงานแหล่งข้อมูลล่าสุด '+esc(p.latestAt||'ไม่พบรายงานรอบปัจจุบัน')+' · '+(scope==='totals'?'รวมผลตรวจจริง '+(Array.isArray(p.history)?p.history.length:0)+' รอบใน 7 วัน':'ผลตรวจรอบล่าสุด')+'</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>Provider</th><th>สำเร็จ</th><th>บางส่วน</th><th>ล้มเหลว</th><th>เลื่อนตรวจ</th><th>ยังไม่ตั้งค่า</th><th>ข้อมูลเดิม</th><th>อัตราสำเร็จ</th></tr></thead><tbody>'+rows.map(([name,c])=>{const d=c.ok+c.partial+c.failed;return '<tr><td>'+esc(name)+'</td>'+keys.map(k=>'<td>'+c[k]+'</td>').join('')+'<td>'+fmt(c.ok,d)+(d?'<svg role="img" aria-label="'+esc(fmt(c.ok,d))+'" viewBox="0 0 100 8" style="width:100px;height:8px;display:block"><rect width="100" height="8" fill="currentColor" opacity=".12"/><rect width="'+100*c.ok/d+'" height="8" fill="#1767c5"/></svg>':'')+'</td></tr>'}).join('')+'</tbody></table></div><p>นับขอบเขตที่รายงาน (วัน/บอร์ด/รายละเอียด) ไม่ใช่จำนวน HTTP Request · อัตราสำเร็จ = OK ÷ (OK + Partial + Failed) · ไม่นับรอบเลื่อนตรวจ ไม่ได้ตั้งค่า หรือข้อมูลเดิมในฐาน · OK ที่ไม่มีแมตช์เป็นการตรวจสำเร็จ ไม่ใช่การได้ข้อมูลใหม่</p>';
}
const marketReviewLabels={ambiguous_identity:'รหัสแมตช์กำกวม',no_markets:'ไม่พบตลาดราคา',bookmaker_not_disclosed:'ไม่ระบุเจ้ามือ',not_targeted:'ไม่มีเป้าหมาย Exact Market ในรอบนี้',stage_mismatch:'สถานะไม่ตรงกัน',named_same_bookmaker_pair:'พบคู่ราคาจากเจ้ามือเดียวกัน',missing_response:'ไม่พบคำตอบ',source_backoff:'พักการเรียกข้อมูล',time_budget:'หมดเวลาตรวจ',multiple_binding_outcomes:'ผลตรวจหลายแบบ'};
function marketReviewHtml(review,day){
 if(!review||review.basis!=='source_attempt_audit_not_current_price_coverage')return '<p>ยังไม่มีรายงาน Exact Market</p>';
 const rows=review.days?.[day]||{},q=review.quarantine,n=v=>Number.isSafeInteger(v)&&v>=0?v:0;
 const statusLabels={scheduled:'รอแข่งขัน',live:'กำลังแข่งขัน',other:'สถานะอื่น'};
 const summary='<p>รายงานเมื่อ '+esc(review.checkedAt)+(review.stale?' · <strong>รายงานเก่ากว่า 1 ชั่วโมง</strong>':'')+' · ผลตรวจจากแหล่งข้อมูล ไม่ใช่ Coverage ราคาปัจจุบัน</p>';
 const groups=Object.entries(rows).filter(([k,v])=>Object.hasOwn(statusLabels,k)&&v&&v.reasonCounts&&typeof v.reasonCounts==='object').map(([k,v])=>'<h4>'+statusLabels[k]+' · '+n(v.fixtures)+' แมตช์</h4><p>มีผลตรวจหรือการกักเป้าหมาย '+n(v.withExactTarget)+' / '+n(v.fixtures)+'</p><table class="detail-table"><thead><tr><th>ผลตรวจ</th><th>จำนวน</th><th>สัดส่วน</th></tr></thead><tbody>'+Object.entries(v.reasonCounts).map(([reason,count])=>'<tr><td>'+esc(marketReviewLabels[reason]||reason)+'</td><td>'+n(count)+'</td><td>'+fmt(n(count),n(v.fixtures))+'</td></tr>').join('')+'</tbody></table>').join('');
 const quarantine=q&&Array.isArray(q.details)?'<h4>รหัสกำกวมที่แยกออกจากคิว · ทุกวันที่ตรวจ</h4><p>'+n(q.blockedSlugs)+' เป้าหมาย · '+n(q.affectedFixtures)+' แมตช์/วัน (ไม่ได้ส่งคำขอในรอบนี้)</p>'+q.details.slice(0,50).map(d=>'<details><summary>'+esc(d.slug)+' · '+n(d.fixtureCount)+' แมตช์/วัน</summary>'+ (Array.isArray(d.fixtures)?d.fixtures:[]).slice(0,10).map(r=>'<p><a href="sports-match.html?sport=badminton&amp;date='+encodeURIComponent(r.date)+'&amp;id='+encodeURIComponent(r.id)+'">'+esc(r.date)+' · '+esc(r.id)+'</a></p>').join('')+'</details>').join(''):'<p>รายงานนี้ยังไม่มีข้อมูลการกักเป้าหมาย</p>';
 return summary+(groups||'<p>ยังไม่มีผลตรวจสำหรับวันที่เลือก</p>')+quarantine;
}
function dailyHtml(days){
 return '<h4>แนวโน้มความครบถ้วนรายวัน · ล่าสุด '+days.length+' วันในคลัง</h4><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่</th><th>แมตช์</th><th>ราคา A/B</th><th>คะแนนรายเกม</th><th>อันดับ A/B</th></tr></thead><tbody>'+days.map(d=>'<tr><td>'+esc(d.date)+'</td><td>'+d.records+'</td><td>'+fmt(d.priced,d.eligibleOdds)+'</td><td>'+fmt(d.validGames,d.eligibleGames??d.confirmed)+'</td><td>'+fmt(d.rankedBoth,d.confirmed)+'</td></tr>').join('')+'</tbody></table></div>';
}
function calendarHtml(events){
 if(!events.length)return '<p>ไม่พบรายการล่วงหน้าตามตัวกรองในคลัง ไม่ได้หมายความว่าไม่มีการแข่งขันจริง</p>';
 return events.map(e=>'<details><summary>'+esc(e.name)+' · '+esc(e.country||'ไม่ระบุประเทศ')+' · '+e.dates.length+' วัน · '+e.dates.reduce((n,d)=>n+Object.values(d.counts).reduce((a,b)=>a+b,0),0)+' แมตช์</summary><p>แหล่งข้อมูล '+esc(e.providers.join(', '))+'</p>'+e.dates.map(d=>'<p><a href="sports.html?sport=badminton&amp;date='+encodeURIComponent(d.date)+'">'+esc(d.date)+'</a> · '+Object.entries(d.counts).map(([k,n])=>esc(statuses[k]||k)+' '+n).join(' · ')+'</p>').join('')+'</details>').join('');
}
function crossDateReviewHtml(r,now=Date.now()){
 const fail='<p>ยังไม่มีรายงานตรวจรายการซ้ำข้ามวันที่ยืนยันได้</p>';
 if(r?.schema!==1||r.requestsAttempted!==0||r.automaticCorrections!==0)return fail;
 const at=typeof r.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(r.checkedAt)?Date.parse(r.checkedAt):NaN;
 if(!Number.isFinite(at)||at>now)return fail;
 if(r.status==='archive_unavailable_or_invalid')return '<p role="status">อ่านคลังข้อมูลข้ามวันไม่สำเร็จ · ไม่ใช่ผลตรวจว่าไม่มีรายการซ้ำ</p>';
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
 const entries=(v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.entries(v):null;
 const valid=(v,total)=>{const e=entries(v);return e&&e.every(([k,x])=>n(x))&&e.reduce((s,[k,x])=>s+x,0)===total};
 if(!['observed','partial_archive'].includes(r.status)||r.scope!=='stored_cross_date_source_id_review_only'||!day(r.asOf)||r.asOf!==new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(at))||!['requestedDays','observedDays','storedRows','crossDateSourceIdGroups','affectedStoredRows','groupsWithCompletedRow','cancellationScopeGroups'].every(k=>n(r[k]))||r.requestedDays<2||r.requestedDays>14||r.observedDays>r.requestedDays||r.affectedStoredRows>r.storedRows||r.groupsWithCompletedRow>r.crossDateSourceIdGroups||r.cancellationScopeGroups>r.crossDateSourceIdGroups||!Array.isArray(r.missingDates)||!r.missingDates.every(day)||new Set(r.missingDates).size!==r.missingDates.length||r.missingDates.length!==r.requestedDays-r.observedDays||(r.status==='observed')!==(r.observedDays===r.requestedDays)||!valid(r.groupsByProvider,r.crossDateSourceIdGroups)||!valid(r.affectedRowsByDate,r.affectedStoredRows)||!valid(r.reviewActionCounts,r.crossDateSourceIdGroups)||!valid(r.cancellationEvidenceCounts,r.cancellationScopeGroups))return fail;
 const dates=Object.entries(r.affectedRowsByDate);
 if(!dates.every(([d,total])=>day(d)&&d<=r.asOf&&!r.missingDates.includes(d)&&valid(r.affectedStatusByDate?.[d],total)))return fail;
 const labels={hold_status_review:'รอตรวจสถานะ',hold_evidence_review:'หลักฐานไม่ครบ',preserve_completed:'รักษาผลการแข่งขัน',review_schedule_change:'ตรวจการเลื่อนโปรแกรม',cancellation_observed_after_schedule:'พบข้อมูลยกเลิกหลังข้อมูลโปรแกรม',scheduled_observed_after_cancellation:'พบข้อมูลโปรแกรมหลังข้อมูลยกเลิก',observation_order_unconfirmed:'ลำดับเวลาไม่ยืนยัน',identity_unconfirmed:'ตัวตนไม่ยืนยัน',kickoff_unconfirmed:'เวลาแข่งไม่ยืนยัน',cancellation_detail_unconfirmed:'หลักฐานยกเลิกไม่ครบ',ambiguous_date_or_alias:'หลายวันหรือรหัสอ้างอิงกำกวม',existing_conflict:'ข้อมูลขัดแย้ง'};
 const lines=o=>Object.entries(o).map(([k,v])=>esc(labels[k]||k)+' '+v).join(' · ')||'—';
 return '<details open><summary>ตรวจข้อมูลแข่งขันซ้ำข้ามวัน / Cross-Date Review</summary><p>ตรวจเมื่อ '+esc(r.checkedAt)+' · มีคลัง '+r.observedDays+' / '+r.requestedDays+' วัน'+(now-at>3600000?' · รายงานเกิน 1 ชั่วโมง':'')+(r.status==='partial_archive'?' · ขาดไฟล์ '+esc(r.missingDates.join(', ')):'')+'</p><p>รหัสแหล่งข้อมูลซ้ำข้ามวัน <strong>'+r.crossDateSourceIdGroups+' กลุ่ม</strong> · แถวที่ได้รับผลกระทบ '+fmt(r.affectedStoredRows,r.storedRows)+' · กลุ่มที่มีผลจบแล้ว '+r.groupsWithCompletedRow+'</p><p>แหล่งข้อมูล '+lines(r.groupsByProvider)+' · แนวทางตรวจสอบ '+lines(r.reviewActionCounts)+'</p><p>หลักฐานการยกเลิก '+lines(r.cancellationEvidenceCounts)+'</p><table class="detail-table"><thead><tr><th>วันที่</th><th>แถวที่ได้รับผลกระทบ</th><th>สถานะที่บันทึก</th></tr></thead><tbody>'+dates.sort((a,b)=>b[0].localeCompare(a[0])).map(([d,v])=>'<tr><td>'+esc(d)+'</td><td>'+v+'</td><td>'+lines(r.affectedStatusByDate[d])+'</td></tr>').join('')+'</tbody></table><p>ผลตรวจจากแถวในคลังเท่านั้น ไม่ใช่จำนวนการแข่งขันจริงทั่วโลก · ไม่ยืนยันวันหรือสถานะที่ถูกต้อง · แก้ไขอัตโนมัติ 0 · API Requests เพิ่ม 0</p></details>';
}
function crossDateTrendHtml(values,now=Date.now()){
 const fields=['storedRows','crossDateSourceIdGroups','affectedStoredRows','groupsWithCompletedRow','cancellationScopeGroups'];
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const points=new Map();
 for(const p of Array.isArray(values)?values.slice(-168):[]){
  if(p?.schema!==1||p.status!=='observed'||p.scope!=='stored_cross_date_source_id_review_only'||p.requestedDays!==7||p.observedDays!==7||!Array.isArray(p.missingDates)||p.missingDates.length||p.requestsAttempted!==0||p.automaticCorrections!==0||!fields.every(k=>n(p[k]))||p.affectedStoredRows>p.storedRows||p.groupsWithCompletedRow>p.crossDateSourceIdGroups||p.cancellationScopeGroups>p.crossDateSourceIdGroups)continue;
  const at=typeof p.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(p.checkedAt)?Date.parse(p.checkedAt):NaN;
  if(!Number.isFinite(at)||at>now||now-at>=7*86400000||p.asOf!==new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(at)))continue;
  const hour=Math.floor(at/3600000),old=points.get(hour);
  if(!old||at>=old.at)points.set(hour,{at,p});
 }
 const rows=[...points.values()].sort((a,b)=>a.at-b.at);
 if(!rows.length)return '<p>ยังไม่มีประวัติผลตรวจข้ามวันที่ครบ 7 วัน</p>';
 const first=rows[0].p,last=rows[rows.length-1].p;
 const delta=last.crossDateSourceIdGroups-first.crossDateSourceIdGroups;
 return '<details><summary>แนวโน้มข้อมูลซ้ำข้ามวัน / Cross-Date Trend</summary><p>ผลตรวจจริง '+rows.length+' รอบ · เก็บล่าสุดหนึ่งรอบต่อชั่วโมง · '+(rows.length>1?'จำนวนกลุ่มเปลี่ยนแปลง '+(delta>0?'+':'')+delta+' กลุ่ม':'ยังไม่มีรอบก่อนหน้าเพื่อเปรียบเทียบ')+'</p><p>ช่วงคลังย้อนหลัง 7 วันเปลี่ยนตามวันที่ตรวจ · การลดลงไม่ใช่หลักฐานว่าแก้ไขข้อมูลแล้ว · ไม่นับคลังไม่ครบเป็นศูนย์</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>เวลาตรวจ</th><th>แถวในคลัง</th><th>กลุ่มซ้ำข้ามวัน</th><th>แถวที่ได้รับผลกระทบ</th><th>กลุ่ม Scheduled / Cancelled</th></tr></thead><tbody>'+rows.slice(-24).reverse().map(({p})=>'<tr><td>'+esc(p.checkedAt)+'</td><td>'+p.storedRows+'</td><td>'+p.crossDateSourceIdGroups+'</td><td>'+fmt(p.affectedStoredRows,p.storedRows)+'</td><td>'+p.cancellationScopeGroups+'</td></tr>').join('')+'</tbody></table></div><p>แสดงล่าสุด '+Math.min(rows.length,24)+' / '+rows.length+' รอบ</p></details>';
}
function historyRetentionHtml(r,now=Date.now()){
 const fail='<p>ยังไม่มีรายงานตรวจประวัติการแข่งขันที่ยืนยันได้</p>';
 if(r?.scope!=='same_source_id_history_projection'||r.canonicalInputsChanged!==false||r.requestsAttempted!==0)return fail;
 const t=typeof r.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(r.checkedAt)?Date.parse(r.checkedAt):NaN;
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const entries=v=>v&&typeof v==='object'&&!Array.isArray(v)?Object.entries(v):null;
 const labels={cross_date_identity_conflict:'วันแข่งขันขัดแย้ง',same_id_identity_conflict:'ตัวตนหรือหลักฐานขัดแย้งในรหัสเดียวกัน',contradictory_final:'ผลจบขัดแย้ง',retained_final_over_newer_observation:'รักษาผลจบเดิม',provider:'ผู้ให้ข้อมูล',source:'แหล่งอ้างอิง',date:'วันที่',start:'เวลาแข่งขัน',aId:'รหัส A',bId:'รหัส B',gender:'เพศ',discipline:'ประเภท',existingConflict:'ข้อขัดแย้งเดิม'};
 const d=r.conflictDiagnostics,cs=entries(r.counts),fs=entries(d?.fieldCounts),ps=entries(d?.fieldPatterns);
 const keys=['provider','source','date','start','aId','bId','gender','discipline','existingConflict'];
 if(!Number.isFinite(t)||t>now||!d||!cs||!fs||!ps||!['groups','groupsWithCompletedObservation','groupsWithValidFinal'].every(k=>n(d[k]))||d.groupsWithCompletedObservation>d.groups||d.groupsWithValidFinal>d.groupsWithCompletedObservation||!cs.every(([k,v])=>['cross_date_identity_conflict','same_id_identity_conflict','contradictory_final','retained_final_over_newer_observation'].includes(k)&&n(v))||!fs.every(([k,v])=>keys.includes(k)&&n(v)&&v<=d.groups)||!ps.every(([k,v])=>n(v)&&k.split('+').every(x=>keys.includes(x))&&new Set(k.split('+')).size===k.split('+').length)||ps.reduce((s,[k,v])=>s+v,0)!==d.groups||(r.counts.cross_date_identity_conflict||0)+(r.counts.same_id_identity_conflict||0)!==d.groups||!keys.every(k=>ps.filter(([p])=>p.split('+').includes(k)).reduce((s,[p,v])=>s+v,0)===(d.fieldCounts[k]||0)))return fail;
 return '<details open><summary>ประวัติการแข่งขันที่ต้องตรวจสอบ / History Retention</summary><p>ตรวจเมื่อ '+esc(r.checkedAt)+(now-t>3600000?' · รายงานเกิน 1 ชั่วโมง':'')+'</p><p>กลุ่มรหัสที่หลักฐานขัดแย้ง '+d.groups+' · มีข้อมูลสถานะจบแล้ว '+d.groupsWithCompletedObservation+' · มีผลจบที่ผ่านเงื่อนไข '+d.groupsWithValidFinal+'</p><p>'+cs.map(([k,v])=>esc(labels[k])+' '+v).join(' · ')+'</p><table class="detail-table"><thead><tr><th>ฟิลด์ที่ขัดแย้ง</th><th>จำนวนกลุ่ม</th></tr></thead><tbody>'+fs.sort((a,b)=>b[1]-a[1]).map(([k,v])=>'<tr><td>'+esc(labels[k])+'</td><td>'+v+'</td></tr>').join('')+'</tbody></table><p>หนึ่งกลุ่มอาจขัดแย้งหลายฟิลด์ · ระงับการยืนยันผล/อันดับ/ราคาในประวัติที่ขัดแย้ง · ไม่แก้ไขคลังรายวันต้นฉบับ · API เพิ่ม 0</p></details>';
}
function resultRecoveryHtml(report){
 const r=report?.resultRecoveryReview,p=report?.resultPreviewCounts;
 const fail='<p>ยังไม่มีรายงานตัวอย่างกู้คืนผลการแข่งขันที่ยืนยันได้</p>';
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const counts=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.entries(v).every(([k,x])=>keys.includes(k)&&n(x));
 const keys=['no_valid_final','additional_identity_conflict','identity_unconfirmed','existing_conflict','contradictory_final','unvalidated_completed_observation','terminal_status_conflict','same_day_consistent_final_candidate','cross_day_consistent_final_candidate'];
 const gameKeys=['no_valid_game_series','conflicting_valid_game_series','consistent_valid_game_series_candidate'];
 const sum=v=>Object.values(v).reduce((s,x)=>s+x,0);
 if(report?.scope!=='same_source_id_history_projection'||report.canonicalInputsChanged!==false||report.requestsAttempted!==0||!r||r.automaticCorrections!==0||r.publicationEnabled!==false||!n(r.groups)||!n(r.groupsWithValidFinal)||!counts(r.reasons,keys)||!counts(r.candidateGameEvidence,gameKeys)||sum(r.reasons)!==r.groups||r.groups-(r.reasons.no_valid_final||0)!==r.groupsWithValidFinal||!p||!['eligible','attached','excludedByCanonicalBinding','confirmedResultsAdded'].every(k=>n(p[k]))||p.confirmedResultsAdded!==0||p.eligible!==p.attached+p.excludedByCanonicalBinding)return fail;
 const same=r.reasons.same_day_consistent_final_candidate||0,cross=r.reasons.cross_day_consistent_final_candidate||0,games=r.candidateGameEvidence.consistent_valid_game_series_candidate||0;
 if(sum(r.candidateGameEvidence)!==same+cross||p.eligible>Math.min(same,games))return fail;
 return '<details open><summary>หลักฐานกู้คืนผลและคะแนนรายเกม / Result Recovery Review</summary><p>กลุ่มตรวจสอบ '+r.groups+' · ผลจบผ่านเงื่อนไข '+r.groupsWithValidFinal+' · วันเดียวกัน '+same+' · ข้ามวัน '+cross+' · คะแนนรายเกมสอดคล้อง '+games+'</p><p>ตัวอย่างหลักฐานวันเดียวกันที่แนบกับประวัติ '+p.attached+' / '+p.eligible+' · ไม่ผ่านการผูกระเบียน '+p.excludedByCanonicalBinding+' · ผลยืนยันที่เพิ่ม 0</p><p>ตัวอย่างเป็นหลักฐานประกอบการตรวจสอบเท่านั้น ไม่ยืนยันเวลาแข่งขัน ไม่คืนอันดับ ราคา หรือผลยืนยันเข้าสถิติ และไม่แก้คลังรายวัน</p></details>';
}
function mount(anchor,get){
 if(!anchor||typeof document==='undefined')return;
 const host=document.createElement('details');host.className='box';host.id='badminton-quality';host.innerHTML='<summary>🏸 ปฏิทินทัวร์นาเมนต์ / Data Quality</summary><p data-k="status" role="status">เปิดเพื่อโหลดข้อมูลคลัง</p><button data-k="retry" type="button">โหลดใหม่</button><div data-k="quality"></div><label>ช่วงตรวจราคาสด<select data-k="fresh-scope"><option value="today">วันนี้</option><option value="all">ตั้งแต่วันนี้เป็นต้นไป</option></select></label><div data-k="freshness"></div><details><summary>รายการราคาที่ต้องตรวจสอบ</summary><label>สาเหตุ<select data-k="reason"><option value="">ทั้งหมด</option><option value="missing">ไม่มีราคา</option><option value="stale">ราคาเก่า</option><option value="unverified">หลักฐานไม่ครบ</option></select></label><label>ค้นหา<input type="search" data-k="gap-query"></label><button type="button" data-k="gap-export" disabled>Export CSV</button><div data-k="gaps"></div></details><details><summary>ความครบถ้วนรายคอลัมน์ / Missing Data Monitor</summary><label>ช่วงข้อมูล <select data-k="column-scope"><option value="today">วันนี้ตามรายงาน</option><option value="upcoming">ตั้งแต่วันนี้ตามรายงาน</option></select></label><label><input type="checkbox" data-k="column-missing">เฉพาะคอลัมน์ที่ขาด</label><button type="button" data-k="column-export" disabled>Export CSV สรุป</button><div data-k="columns"></div><label>แนวโน้มรายคอลัมน์<select data-k="trend-column">'+Object.entries(columnLabels).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label><div data-k="column-trend"></div></details><details><summary>Coverage ตามช่วงเวลา / ประวัติการแข่งขัน</summary><label>ช่วงเวลา <select data-k="period-kind"><option value="daily">รายวัน</option><option value="weekly" selected>รายสัปดาห์</option><option value="monthly">รายเดือน</option><option value="yearly">รายปี</option></select></label><button type="button" data-k="period-export" disabled>Export CSV ทั้งช่วงที่เลือก</button><div data-k="period"></div></details><details><summary>Coverage แยกกลุ่ม / Provider · Category · Tournament</summary><label>ช่วงข้อมูล <select data-k="group-scope"><option value="archive">ย้อนหลังทั้งหมดถึงวันนี้</option><option value="today">วันนี้</option><option value="last7">7 วันรวมวันนี้</option><option value="last30" selected>30 วันรวมวันนี้</option><option value="upcoming">รอแข่ง/กำลังแข่ง ตั้งแต่วันนี้</option></select></label><label>แยกตาม <select data-k="group-kind"><option value="provider">ผู้ให้ข้อมูลแมตช์หลัก</option><option value="category">ประเภทการแข่งขัน</option><option value="tournament">ชื่อรายการและประเทศ</option></select></label><label>ค้นหากลุ่ม <input type="search" data-k="group-query"></label><button type="button" data-k="group-export" disabled>Export CSV ตามตัวกรอง</button><div data-k="groups"></div></details><details><summary>Coverage Trend / ประวัติการวัดจริง 7 วัน</summary><label>ตัวชี้วัด <select data-k="snapshot-metric"><option value="games">คะแนนรายเกม</option><option value="odds">ราคา A/B</option><option value="results">ผลยืนยัน</option><option value="ranks">อันดับ BWF</option></select></label><div data-k="snapshot-trend"></div></details><details><summary>Source Performance / ประสิทธิภาพแหล่งข้อมูล</summary><label>ช่วงรายงาน <select data-k="source-perf-scope"><option value="latest">ล่าสุด</option><option value="totals">ย้อนหลัง 7 วัน</option></select></label><div data-k="source-perf"></div></details><details><summary>Exact Market Review / ตรวจสอบสาเหตุราคา A/B</summary><label>วันที่ <select data-k="market-day"></select></label><div data-k="market-review"></div></details><div data-k="daily"></div><h4>ทัวร์นาเมนต์ที่พบแมตช์ล่วงหน้า</h4><p>วันตามแมตช์ที่พบ ไม่ใช่วันเริ่มและสิ้นสุดทางการ</p><label>ช่วงวัน<select data-k="range"><option value="7">7 วัน</option><option value="30" selected>30 วัน</option><option value="90">90 วัน</option><option value="0">ทั้งหมด</option></select></label><label>ค้นหา<input type="search" data-k="query" placeholder="ชื่อรายการ / ประเทศ"></label><div data-k="calendar"></div>';anchor.insertAdjacentElement('afterend',host);
 const q=k=>host.querySelector('[data-k="'+k+'"]');let doc=null,seq=0;
 const currentFresh=()=>q('fresh-scope').value==='today'?doc?.freshnessToday:doc?.freshness;
 const selectedGaps=()=>gapRows(currentFresh(),q('reason').value,q('gap-query').value);
 const drawGaps=()=>{const f=currentFresh();q('gaps').innerHTML=f?gapHtml(selectedGaps()):'<p>ยังไม่มีข้อมูล</p>';q('gap-export').disabled=!f};
 q('gap-export').onclick=()=>{if(!currentFresh())return;const url=URL.createObjectURL(new Blob([gapCSV(selectedGaps())],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-badminton-odds-gaps-'+q('fresh-scope').value+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 const drawFresh=()=>{const notice=reportNotice(doc);q('freshness').innerHTML=(notice?'<p role="status">'+esc(notice)+'</p>':'')+freshnessHtml(currentFresh(),q('fresh-scope').value==='today'?'วันนี้':'ตั้งแต่วันนี้เป็นต้นไป');drawGaps()};
 const currentColumns=()=>columnRows(doc,q('column-scope').value,q('column-missing').checked);
 const drawColumns=()=>{const rows=currentColumns(),notice=reportNotice(doc);q('columns').innerHTML=(notice?'<p>'+esc(notice)+'</p>':'')+columnHtml(rows);q('column-export').disabled=rows===null||!rows.length;q('column-trend').innerHTML=columnTrendHtml(doc,q('trend-column').value)};
 q('column-export').onclick=()=>{const rows=currentColumns();if(!rows?.length)return;const url=URL.createObjectURL(new Blob([columnCSV(rows,q('column-scope').value,doc.generatedAt)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-badminton-column-quality.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 const drawPeriod=()=>{const rows=periodRows(doc,q('period-kind').value);q('period').innerHTML=periodHtml(rows);q('period-export').disabled=!rows?.length};
 q('period-kind').onchange=drawPeriod;
 q('period-export').onclick=()=>{const rows=periodRows(doc,q('period-kind').value);if(!rows?.length)return;const url=URL.createObjectURL(new Blob([periodCSV(rows,q('period-kind').value,doc.generatedAt)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-badminton-coverage-'+q('period-kind').value+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 const currentGroups=()=>groupRows(doc,q('group-scope').value,q('group-kind').value,q('group-query').value);
 const drawGroups=()=>{const rows=currentGroups();q('groups').innerHTML=groupHtml(rows,q('group-kind').value);q('group-export').disabled=!rows?.length};
 q('group-scope').onchange=drawGroups;q('group-kind').onchange=drawGroups;q('group-query').oninput=drawGroups;
 q('group-export').onclick=()=>{const rows=currentGroups();if(!rows?.length)return;const url=URL.createObjectURL(new Blob([groupCSV(rows,q('group-scope').value,q('group-kind').value,doc.generatedAt)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-badminton-group-coverage.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 const drawSnapshot=()=>{const metric=q('snapshot-metric').value;q('snapshot-trend').innerHTML=trendSnapshotHtml(trendRows(doc,metric),metric)};
 q('snapshot-metric').onchange=drawSnapshot;
 const drawSourcePerf=()=>{q('source-perf').innerHTML=providerBoardHealthHtml(doc?.providerBoardHealth)+sourcePerformanceHtml(doc?.sourcePerformance,q('source-perf-scope').value)};
 q('source-perf-scope').onchange=drawSourcePerf;
 const drawMarketReview=()=>{q('market-review').innerHTML=marketReviewHtml(doc?.marketReview,q('market-day').value)};
 q('market-day').onchange=drawMarketReview;
 const draw=()=>{if(!doc)return;const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());q('calendar').innerHTML=calendarHtml(selectEvents(doc.events,today,Number(q('range').value),q('query').value));};
 async function load(){const n=++seq;doc=null;q('market-review').innerHTML='';q('market-day').replaceChildren();q('source-perf').innerHTML='';q('snapshot-trend').innerHTML='';q('group-export').disabled=true;q('groups').innerHTML='';q('period-export').disabled=true;q('period').innerHTML='';q('gap-export').disabled=true;q('column-export').disabled=true;q('columns').innerHTML=q('column-trend').innerHTML='';q('quality').innerHTML=q('freshness').innerHTML=q('gaps').innerHTML=q('daily').innerHTML=q('calendar').innerHTML='';q('status').textContent='กำลังโหลด…';try{const v=await get('sports-detail/badminton/data-quality.json.gz');if(n!==seq)return;if(v.schema!==1||!v.daily||!v.archive||!Array.isArray(v.days)||!Array.isArray(v.events))throw Error('รูปแบบข้อมูลไม่ถูกต้อง');doc=v;q('status').textContent='ข้อมูล ณ '+v.generatedAt+' · อ้างอิงเฉพาะแมตช์ในคลัง';q('quality').innerHTML=qualityHtml(v)+gameQualityHtml(v.gameQuality)+calendarAuditHtml(v.calendarAudit)+historicalCalendarHtml(v.historicalCalendarEvidence)+crossDateReviewHtml(v.crossDateReview)+crossDateTrendHtml(v.crossDateTrend)+historyRetentionHtml(v.historyRetentionReview)+resultRecoveryHtml(v.historyRetentionReview);drawFresh();const select=q('column-scope');while(select.options.length>2)select.remove(2);for(const d of v.days.slice(-90).reverse())if(/^\d{4}-\d{2}-\d{2}$/.test(d.date))select.add(new Option(d.date,d.date));drawColumns();drawPeriod();drawGroups();drawSnapshot();drawSourcePerf();for(const day of Object.keys(v.marketReview?.days||{}).sort())q('market-day').add(new Option(day,day));drawMarketReview();q('daily').innerHTML=dailyHtml(v.days.slice(-30));draw()}catch(e){if(n===seq)q('status').textContent='ยังไม่มีรายงานที่เผยแพร่ หรือโหลดไม่สำเร็จ · '+e.message}}
 host.addEventListener('toggle',()=>{if(host.open&&!doc)load()});q('retry').onclick=load;q('range').onchange=draw;q('query').oninput=draw;q('fresh-scope').onchange=drawFresh;q('reason').onchange=drawGaps;q('gap-query').oninput=drawGaps;q('column-scope').onchange=drawColumns;q('column-missing').onchange=drawColumns;q('trend-column').onchange=drawColumns;
}
const api={selectEvents,qualityHtml,gameQualityHtml,marketReviewHtml,sourcePerformanceHtml,providerBoardHealthHtml,calendarAuditHtml,historicalCalendarHtml,trendRows,trendSnapshotHtml,groupRows,groupHtml,groupCSV,periodRows,periodHtml,periodCSV,dailyHtml,calendarHtml,freshnessHtml,gapRows,gapHtml,gapCSV,reportNotice,columnRows,columnHtml,columnCSV,columnTrendHtml,crossDateReviewHtml,crossDateTrendHtml,historyRetentionHtml,resultRecoveryHtml,mount};if(typeof module!=='undefined'&&module.exports)module.exports=api;else window.RallybookBadmintonQuality=api;
})();
