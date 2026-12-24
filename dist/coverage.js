(()=>{'use strict';
const $=id=>document.getElementById('coverage-'+id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fields={heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',countryVerification:'ประเทศของรายการนี้ยังรอยืนยัน',verifiedProfileLink:'โปรไฟล์อ้างอิงสำหรับอันดับย้อนหลังยังจับคู่ไม่ยืนยัน',verifiedResult:'ผลแข่งที่มีหลักฐานยืนยัน',priceSnapshot:'ราคาที่ต่างกันระหว่างประวัติและรายวัน',birthDate:'วันเกิด / อายุ',country:'ประเทศ',matchDateRank:'อันดับ ณ วันแข่ง',doublesRank:'อันดับประเภทคู่',startDate:'วันเริ่มแข่งจริง',endDate:'วันจบ',hostName:'ประเทศจัด',surface:'พื้นสนาม',venue:'ในร่ม/กลางแจ้ง',prize:'เงินรางวัล',currency:'สกุลเงิน',gender:'ชาย/หญิง'};
let data,page=0,sourceFilter=(window.rallybookArchiveKey?.(new URLSearchParams(location.search).get('source'))||new URLSearchParams(location.search).get('source'))||'';const canonical=s=>String(s||'').split('?')[0].replace(/\/$/,'');$('search').value=new URLSearchParams(location.search).get('search')||'';
const recoveryLabels={review_conflicting_evidence:'หลักฐานขัดแย้ง',inspect_verified_archive_gap:'ตรวจช่องว่างในคลังราคา',review_source_identity:'ตรวจตัวตนผู้เล่นจากต้นทาง',review_fixture_start:'ยืนยันเวลาแข่งขัน / รายการซ้ำ',respect_provider_backoff:'อยู่ในช่วงพักตามข้อจำกัดต้นทาง',review_alternate_source_identity:'ตรวจการเชื่อมโยงแหล่งสำรอง',normal_source_retry:'ตรวจซ้ำตามรอบปกติ',review_source_parser:'ตรวจตัวอ่านข้อมูลต้นทาง',review_remaining_gap:'ตรวจสาเหตุอื่น'};
function recoveryPanel(report,now=Date.now()){
 const t=report?.sports?.tennis,q=t?.combinedGapQueue,g=t?.primaryCoverageGoal?.allFixtures;
 const observed=Date.parse(report?.generatedAt),age=now-observed;
 if(!Number.isFinite(age)||age<0||age>3600000)return {status:'รายงานไม่อยู่ในช่วง 60 นาทีล่าสุด · ไม่แสดงเป็นข้อมูลปัจจุบัน',html:''};
 const status='รายงาน '+new Date(observed).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' · เวลาไทย · '+String(report.date||'—');
 if(!g||!q||!Number.isSafeInteger(g.matches)||!Number.isSafeInteger(g.completeFreshMatches)||g.completeFreshMatches<0||g.completeFreshMatches>g.matches||!Number.isSafeInteger(q.missingMatches)||q.missingMatches!==g.matches-g.completeFreshMatches||!q.lanes||typeof q.lanes!=='object')return {status:status+' · ยังไม่มีคิวที่ยืนยันได้',html:''};
 const missing=t?.winnerAudit?.recoveryMatchIds;
 if(!Array.isArray(missing)||new Set(missing).size!==q.missingMatches||missing.length!==q.missingMatches)return {status:status+' · จำนวนรายการไม่สอดคล้อง',html:''};
 const expected=new Set(missing),seen=new Set(),lanes=[];
 for(const [key,entry] of Object.entries(q.lanes)){
  if(!Array.isArray(entry?.matchIds)||entry.matches!==entry.matchIds.length)return {status:status+' · คิวไม่สมบูรณ์',html:''};
  for(const id of entry.matchIds){
   if(typeof id!=='string'||!/^te-\d+$/.test(id)||!expected.has(id)||seen.has(id))return {status:status+' · พบข้อมูลซ้ำหรือไม่ตรงกัน',html:''};
   seen.add(id);
  }
  lanes.push({key,count:entry.matches,ids:entry.matchIds});
 }
 if(seen.size!==q.missingMatches)return {status:status+' · จำนวนรายการไม่สอดคล้อง',html:''};
 lanes.sort((a,b)=>b.count-a.count||a.key.localeCompare(b.key));
 const pct=g.matches?((100*g.completeFreshMatches/g.matches).toFixed(2)+'%'):'—';
 return {status,html:'<p><strong>ราคาครบ '+g.completeFreshMatches+' / '+g.matches+' ('+pct+')</strong> · ยังขาด '+q.missingMatches+' แมตช์</p><p>แต่ละ Match ID อยู่เพียงหนึ่งคิว คิวเป็นผลวิเคราะห์ ไม่ใช่การยืนยันว่าต้นทางมีราคา</p>'+ (lanes.length?'<div class="scroll"><table><thead><tr><th>ขั้นตอนตรวจสอบ</th><th>จำนวน</th><th>Match ID / ต้นทาง</th></tr></thead><tbody>'+lanes.map(l=>'<tr><td>'+esc(recoveryLabels[l.key]||l.key)+'</td><td>'+l.count+'</td><td><details><summary>ดู '+l.count+' แมตช์</summary>'+l.ids.map(id=>'<a target="_blank" rel="noopener noreferrer" href="https://www.tennisexplorer.com/match-detail/?id='+id.slice(3)+'">'+esc(id)+'</a>').join(' · ')+'</details></td></tr>').join('')+'</tbody></table></div>':'<p>ไม่มีรายการในคิวตามรายงานนี้</p>')};
}
async function loadRecovery(){
 const host=$('recovery-results'),status=$('recovery-status'),button=$('recovery-refresh');
 if(!host||!status||!button)return;
 button.disabled=true;host.innerHTML='';status.textContent='กำลังโหลดรายงาน…';
 try{
  const res=await fetch('odds-history/update-health.json',{cache:'no-store'});
  if(!res.ok)throw Error('report');
  const panel=recoveryPanel(await res.json());status.textContent=panel.status;host.innerHTML=panel.html;
 }catch{status.textContent='โหลดรายงานราคาไม่สำเร็จ · รายงานข้อมูลอื่นยังใช้งานได้'}
 finally{button.disabled=false}
}
if($('recovery-refresh')){$('recovery-refresh').onclick=loadRecovery;loadRecovery()}
let monitorPromise=null,monitorSeq=0;
function drawCoverageMonitor(rows,kind){
 const seq=++monitorSeq,anchor=$('count');
 if(!anchor?.insertAdjacentElement||typeof document==='undefined')return;
 let host=$('monitor');
 if(!host){host=document.createElement('section');host.id='coverage-monitor';host.className='box';host.setAttribute('aria-live','polite');anchor.insertAdjacentElement('afterend',host)}
 const draw=api=>{if(seq===monitorSeq)host.innerHTML=api.coverageHtml(api.coverageModel(rows,fields),kind,data?.checkedAt)};
 if(window.RallybookMonitorCharts?.coverageModel){draw(window.RallybookMonitorCharts);return}
 host.textContent='กำลังโหลดกราฟตรวจสอบข้อมูล…';
 if(!monitorPromise)monitorPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/monitor-charts.js';script.onload=()=>window.RallybookMonitorCharts?.coverageModel?resolve(window.RallybookMonitorCharts):reject(Error('missing coverage chart'));script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script)}).catch(e=>{monitorPromise=null;throw e});
 monitorPromise.then(draw).catch(()=>{if(seq===monitorSeq)host.textContent='โหลดกราฟไม่สำเร็จ · ตารางข้อมูลยังใช้งานได้'});
}
function render(){const kind=$('kind').value,g=$('gender').value,q=$('search').value.trim().toLocaleLowerCase(),limit=Number($('limit').value),all=(data[kind]||[]).filter(r=>(!g||r.gender===g)&&(sourceFilter?canonical(r.source)===canonical(sourceFilter):(!q||q.split(/\s+/).every(word=>(r.name||r.title||'').toLocaleLowerCase().includes(word)))));page=Math.max(0,Math.min(page,Math.ceil(all.length/limit)-1));drawCoverageMonitor(all,$('kind').selectedOptions?.[0]?.textContent||kind);const rows=all.slice(page*limit,(page+1)*limit);$('count').textContent=all.length.toLocaleString('th-TH')+' รายการที่ต้องตรวจสอบเพิ่มเติม · หน้า '+(page+1);$('prev').disabled=page===0;$('next').disabled=(page+1)*limit>=all.length;$('results').innerHTML=rows.length?'<div class="scroll"><table><thead><tr><th>ผู้เล่น / ทัวร์นาเมนต์</th><th>ชาย / หญิง</th><th>ช่องที่ยังขาด</th><th>ช่วงวันที่ / บันทึกที่เกี่ยวข้อง</th><th>แหล่งตรวจสอบ</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.name||r.title)+(r.note?'<small>'+esc(r.note)+'</small>':'')+'</td><td>'+esc(r.gender==='men'?'ชาย':r.gender==='women'?'หญิง':r.gender==='mixed'?'คู่ผสม':'ยังไม่ระบุ')+'</td><td>'+r.missingFields.map(k=>esc(fields[k]||k)).join('<br>')+'</td><td>'+esc(r.date||r.firstDate+' ถึง '+r.lastDate)+(r.affectedAppearances?'<small>เกี่ยวข้อง '+r.affectedAppearances.toLocaleString('th-TH')+' ครั้งในคลัง</small>':'')+'</td><td>'+(/^https:\/\//.test(r.source||'')?'<a href="'+esc(r.source)+'" target="_blank" rel="noopener">เปิดต้นทาง ↗</a>':'ยังไม่มีลิงก์ยืนยัน')+'</td></tr>').join('')+'</tbody></table></div>':'<p>ไม่พบรายการรอยืนยันตามตัวกรองนี้</p>'}
for(const id of ['kind','gender','limit'])$(id).onchange=()=>{page=0;if(data)render()};$('search').oninput=()=>{sourceFilter='';page=0;if(data)render()};$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};
fetch('daily/coverage-report.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('report');return r.json()}).then(report=>{data=report;$('updated').textContent='ตรวจล่าสุด '+new Date(report.checkedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' · เวลาไทย';const kpis=[['วันในคลัง',report.archiveDays],['แมตช์ที่ตรวจ',report.archiveMatches],['ผลยังรอยืนยัน',report.counts.status_unconfirmed||0],['โปรไฟล์ที่มีช่องรอยืนยัน',(report.profiles||[]).length]];$('kpis').innerHTML=kpis.map(([label,n])=>'<div><b>'+Number(n).toLocaleString('th-TH')+'</b>'+esc(label)+'</div>').join('');render()}).catch(()=>{$('updated').textContent='โหลดรายงานไม่สำเร็จ โปรดลองโหลดหน้านี้ใหม่'});
})();
