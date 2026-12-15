(()=>{'use strict';
const categories=['men-singles','women-singles','men-doubles','women-doubles'];
const names={'men-singles':'ชายเดี่ยว · MS','women-singles':'หญิงเดี่ยว · WS','men-doubles':'ชายคู่ · MD','women-doubles':'หญิงคู่ · WD'};
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const validDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d;
function annualCoverage(doc){
 const dates=new Map(),expected=new Set();
 for(const d of doc.expected||[])if(validDate(d)&&d<=doc.today)expected.add(d);
 for(const p of doc.publications||[]){const d=p?.[0];if(!validDate(d)||d>doc.today)continue;if(!dates.has(d))dates.set(d,[]);dates.get(d).push(p)}
 const years=new Map();
 const group=d=>{const y=d.slice(0,4);if(!years.has(y))years.set(y,{year:y,expected:0,complete:0,partial:0,missing:0,conflict:0,unexpected:0});return years.get(y)};
 for(const d of expected){const g=group(d),items=dates.get(d)||[];g.expected++;g[items.length===0?'missing':items.length!==1?'conflict':items[0][2]===true?'complete':'partial']++}
 for(const d of dates.keys())if(!expected.has(d))group(d).unexpected++;
 return [...years.values()].sort((a,b)=>b.year.localeCompare(a.year)).map(g=>({...g,coverage:g.expected?100*g.complete/g.expected:null,needed:g.expected&&doc.calendarVerified===true?Math.max(0,Math.ceil(.9*g.expected)-g.complete):null}));
}
function analyze(doc,key,calendar,now,day,R=window.RallybookRankHistory){
 if(!categories.includes(key)||!validDate(doc?.today)||!Array.isArray(doc.expected)||!Array.isArray(doc.publications)||!doc.players||typeof doc.players!=='object'||Array.isArray(doc.players))throw Error('Invalid archive');
 return {key,coverage:R.rankArchiveCoverage(doc,key),quality:R.rankDatabaseQuality(doc),health:R.rankUpdateHealth(doc,key,calendar,now,day),movers:R.rankLatestMovers(doc,key),years:annualCoverage(doc)};
}
// V27: one date across categories, most affected dates first.
function gapMatrix(reports){
 const dates=new Map();
 for(const r of reports){if(r.error)continue;for(const q of r.coverage.queue){
  if(!dates.has(q.date))dates.set(q.date,{date:q.date,items:{}});
  dates.get(q.date).items[r.key]={state:q.state,action:q.action};
 }}
 return [...dates.values()].sort((a,b)=>Object.keys(b.items).length-Object.keys(a.items).length||b.date.localeCompare(a.date));
}
function gapMatrixSheet(reports){
 const keys=categories.filter(k=>reports.some(r=>r.key===k)),labels={missing:'ขาด',partial:'ไม่ครบ',conflict:'ซ้ำ',verify_calendar:'ยืนยันปฏิทิน',review_conflict:'ตรวจข้อขัดแย้ง',find_complete_snapshot:'ค้นประกาศครบ'};
 const rows=[['วันที่','ปี','จำนวนประเภทที่ต้องตรวจ',...keys.map(k=>names[k])]];
 for(const row of gapMatrix(reports))rows.push([row.date,row.date.slice(0,4),Object.keys(row.items).length,...keys.map(k=>{const q=row.items[k],report=reports.find(r=>r.key===k);return q?labels[q.state]+' · '+labels[q.action]:report?.error?'โหลดไม่ได้':'ไม่มีในคิว'})]);
 return {name:'Gap date matrix',rows};
}

function sheets(reports,R=window.RallybookRankHistory){
 const overview=[['ประเภท','คลังข้อมูลถึง','โปรไฟล์ในคลัง','รายการอันดับ','ผ่านโครงสร้าง (%)','เหตุผิดปกติ','วันคาดไว้','ประกาศครบ','Coverage (%)','ขาดอีกถึง 90%','ปฏิทินยืนยัน','สถานะอัปเดต','ประกาศล่าสุดที่คาดไว้','ประกาศครบล่าสุด','สถานะการเปรียบเทียบ']];
 const annual=[['ประเภท','ปี','วันคาดไว้','ครบ','ไม่ครบ','ขาด','ซ้ำ','นอกปฏิทิน','Coverage (%)','ขาดอีกถึง 90%']];
 const issues=[['ประเภท','ชนิดปัญหา','ตำแหน่ง','รายละเอียด']];
 const health=[['ประเภท','ตรวจเมื่อ','ตรวจปฏิทินล่าสุด','อายุปฏิทิน (ชม.)','อายุคลัง (วัน)','ประกาศล่าสุดที่คาดไว้','ประกาศครบล่าสุด','สถานะ','สัญญาณเตือน']];
 for(const r of reports){
  if(r.error){overview.push([r.key,null,null,null,null,null,null,null,null,null,null,'load_failed: '+r.error]);continue}
  const {coverage:c,quality:q,health:h,movers:m}=r;
  overview.push([r.key,c.asOf,q.profiles,q.records,q.recordQuality,q.issueCount,c.expected,c.complete,c.coverage,c.needed,c.calendarVerified?'yes':'no',h.status,h.latestDue,h.latestComplete,m.status]);
  for(const y of r.years)annual.push([r.key,y.year,y.expected,y.complete,y.partial,y.missing,y.conflict,y.unexpected,y.coverage,y.needed]);
  for(const x of q.issues)issues.push([r.key,x.type,x.where,x.detail]);
  health.push([r.key,h.observedAt,h.calendarCheckedAt,h.calendarAgeHours,h.archiveAgeDays,h.latestDue,h.latestComplete,h.status,h.flags.join(', ')]);
 }
 const good=reports.filter(r=>!r.error);
 return [{name:'Historical master',rows:overview},{name:'Annual publication coverage',rows:annual},{name:'Quality issues sample',rows:issues},{name:'Update monitoring',rows:health},...R.rankCoverage21Sheets(good.map(r=>r.coverage)),...R.rankLatestMoversSheets(good.map(r=>r.movers)),gapMatrixSheet(reports)];
}
function table(sheet,percentCols=[]){
 return '<div class="scroll"><table class="ranktable"><thead><tr>'+sheet.rows[0].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+sheet.rows.slice(1).map(row=>'<tr>'+row.map((x,i)=>'<td>'+esc(percentCols.includes(i)&&typeof x==='number'?x.toFixed(2)+'%':x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
function render(reports,R=window.RallybookRankHistory){
 const rows=sheets(reports,R),good=reports.filter(r=>!r.error);
 const expected=good.reduce((n,r)=>n+r.coverage.expected,0),complete=good.reduce((n,r)=>n+r.coverage.complete,0);
 const cards=[['คลังที่โหลดสำเร็จ',good.length+' / '+reports.length],['วันประกาศ × ประเภท',expected],['ประกาศครบ',complete],['Coverage ตามคลังที่โหลด',expected?(100*complete/expected).toFixed(2)+'%':'—']];
 return '<div class="rh-master-grid">'+cards.map(([k,v])=>'<article><small>'+esc(k)+'</small><strong>'+esc(v)+'</strong></article>').join('')+'</div><p class="hint">ไม่ใช่จำนวนนักกีฬาไม่ซ้ำข้ามประเภท และไม่นับคลังที่โหลดไม่ได้ในตัวหาร · ปฏิทินที่ยังไม่ยืนยันไม่ตัดสินเป้าหมาย 90%</p><h3>ภาพรวมทั้งคลัง</h3>'+table(rows[0],[4,8])+'<h3>Coverage แยกปี</h3>'+table(rows[1],[8])+'<details><summary>คุณภาพโครงสร้างและตัวอย่างปัญหา</summary>'+R.rankQualityHtml(good.map(r=>({key:r.key,...r.quality})))+'</details><details><summary>สถานะอัปเดตและวันประกาศล่าสุด</summary>'+R.rankHealthHtml(good.map(r=>r.health))+'</details><h3>V27 · วันที่ประกาศที่ต้องตรวจสอบ</h3><p class="hint">รวมวันเดียวกันทุกประเภท · เรียงวันที่ที่มีหลายประเภทต้องตรวจเป็นอันดับแรก · ไม่มีในคิว ไม่ได้หมายความว่ามีประกาศครบหากวันนั้นไม่อยู่ในปฏิทิน · ยังไม่ยืนยันว่ามีไฟล์ทดแทน</p>'+table(rows.at(-1))+'<details><summary>คิวกู้คืนประกาศที่ขาด</summary>'+R.rankCoverage21Html(good.map(r=>r.coverage))+'</details><details><summary>การเปลี่ยนแปลงอันดับล่าสุด</summary>'+R.rankLatestMoversHtml(good.map(r=>r.movers))+'</details>';
}
async function mount(){
 const host=document.getElementById('historical-master-result'),status=document.getElementById('historical-master-status'),filter=document.getElementById('historical-master-filter'),refresh=document.getElementById('historical-master-refresh'),exportButton=document.getElementById('historical-master-export');
 if(!host||!status||!filter||!refresh||!exportButton)return;
 const R=window.RallybookRankHistory,H=window.RallybookHubCore;let reports=[],seq=0;
 const selected=()=>reports.filter(r=>filter.value==='all'||r.key===filter.value);
 const draw=()=>{host.innerHTML=render(selected(),R);exportButton.disabled=!selected().some(r=>!r.error)};
 async function load(){
  const ticket=++seq;refresh.disabled=true;exportButton.disabled=true;status.textContent='กำลังตรวจคลังทั้ง 4 ประเภท…';
  try{
   let calendar=null;try{calendar=await H.get('daily/rankings/index.json')}catch{}
   const now=new Date(),day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(now);
   const next=await Promise.all(categories.map(async key=>{try{return analyze(await H.get('rank-chart-history/'+key+'.json.gz'),key,calendar,now.toISOString(),day,R)}catch(e){return {key,error:String(e.message||e)}}}));
   if(ticket!==seq)return;reports=next;draw();status.textContent='ตรวจเมื่อ '+now.toLocaleString('th-TH',{timeZone:'Asia/Bangkok'})+' · โหลด '+reports.filter(r=>!r.error).length+'/4'+(!calendar?' · โหลดปฏิทินไม่สำเร็จ':'');
  }catch(e){if(ticket===seq){reports=[];host.textContent='';status.textContent='ตรวจไม่สำเร็จ: '+e.message}}
  finally{if(ticket===seq)refresh.disabled=false}
 }
 refresh.onclick=load;filter.onchange=()=>{if(!refresh.disabled)draw()};exportButton.onclick=()=>{if(refresh.disabled)return;try{const bytes=window.RallybookExcel.workbook(sheets(selected(),R)),url=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=document.createElement('a');a.href=url;a.download='Rallybook-historical-master-'+filter.value+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){status.textContent='ส่งออกไม่สำเร็จ: '+e.message}};
 await load();
}
window.RallybookHistoricalMaster={annualCoverage,analyze,sheets,render,mount,categories,names,gapMatrix,gapMatrixSheet};
if(typeof document!=='undefined')mount();
})();
