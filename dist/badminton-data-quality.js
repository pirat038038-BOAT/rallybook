(()=>{'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(n,d)=>d? (100*n/d).toFixed(2)+'% ('+n+'/'+d+')':'— (0 ตัวอย่าง)';
const statuses={scheduled:'รอแข่ง',live:'กำลังแข่ง ณ เวลาตรวจ',postponed:'เลื่อน',cancelled:'ยกเลิก',unconfirmed:'รอตรวจสอบ'};
function selectEvents(events,from,days,query=''){
 const q=query.trim().toLowerCase(),end=new Date(from+'T00:00:00Z');end.setUTCDate(end.getUTCDate()+days-1);const to=days?end.toISOString().slice(0,10):null;
 return events.filter(e=>!q||[e.name,e.country].join(' ').toLowerCase().includes(q)).map(e=>({...e,dates:e.dates.filter(d=>d.date>=from&&(!to||d.date<=to))})).filter(e=>e.dates.length).sort((a,b)=>a.dates[0].date.localeCompare(b.dates[0].date)||a.name.localeCompare(b.name));
}
function qualityHtml(doc){
 const metrics=[['ราคา A/B มีหลักฐาน','priced','eligibleOdds',80],['คะแนนรายเกมถูกต้อง (21 คะแนน)','validGames','confirmed',null],['อันดับ BWF ครบ A/B','rankedBoth','confirmed',null]];
 const panel=(s,title)=>'<h4>'+esc(title)+'</h4><p>แมตช์ในคลัง '+s.records+' · ผลยืนยัน '+s.confirmed+' · ผลรอตรวจสอบ/ขัดแย้ง '+s.unconfirmed+'</p>'+metrics.map(([name,n,d,target])=>{const rate=s[d]?100*s[n]/s[d]:null;return '<p>'+esc(name)+' · <strong>'+fmt(s[n],s[d])+'</strong>'+(target&&rate!==null?' · '+(rate>=target?'ถึงเป้าหมาย':'ต่ำกว่าเป้าหมาย')+' '+target+'%':'')+'<svg role="img" aria-label="'+esc(name+' '+fmt(s[n],s[d]))+'" viewBox="0 0 300 12" preserveAspectRatio="none" style="display:block;width:100%;height:12px"><rect width="300" height="12" fill="currentColor" opacity=".12"/>'+(rate===null?'':'<rect width="'+3*rate+'" height="12" fill="'+(target&&rate<target?'#c53030':'#1767c5')+'"/>')+(target?'<line x1="'+3*target+'" x2="'+3*target+'" y1="0" y2="12" stroke="currentColor"/>':'')+'</svg></p>'}).join('');
 return panel(doc.daily,'การแข่งขันจากคลังรายวัน')+panel(doc.archive,'ประวัติทั้งหมดในคลัง')+'<p>ราคา A/B เท่านั้น ไม่ใช่ความครอบคลุมทุกตลาดหรือทุก Bookmaker · ไม่มีฐานจำนวนแมตช์จริงทั่วโลกสำหรับคำนวณ Match Coverage 95%</p>';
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

function dailyHtml(days){
 return '<h4>แนวโน้มความครบถ้วนรายวัน · ล่าสุด '+days.length+' วันในคลัง</h4><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่</th><th>แมตช์</th><th>ราคา A/B</th><th>คะแนนรายเกม</th><th>อันดับ A/B</th></tr></thead><tbody>'+days.map(d=>'<tr><td>'+esc(d.date)+'</td><td>'+d.records+'</td><td>'+fmt(d.priced,d.eligibleOdds)+'</td><td>'+fmt(d.validGames,d.confirmed)+'</td><td>'+fmt(d.rankedBoth,d.confirmed)+'</td></tr>').join('')+'</tbody></table></div>';
}
function calendarHtml(events){
 if(!events.length)return '<p>ไม่พบรายการล่วงหน้าตามตัวกรองในคลัง ไม่ได้หมายความว่าไม่มีการแข่งขันจริง</p>';
 return events.map(e=>'<details><summary>'+esc(e.name)+' · '+esc(e.country||'ไม่ระบุประเทศ')+' · '+e.dates.length+' วัน · '+e.dates.reduce((n,d)=>n+Object.values(d.counts).reduce((a,b)=>a+b,0),0)+' แมตช์</summary><p>แหล่งข้อมูล '+esc(e.providers.join(', '))+'</p>'+e.dates.map(d=>'<p><a href="sports.html?sport=badminton&amp;date='+encodeURIComponent(d.date)+'">'+esc(d.date)+'</a> · '+Object.entries(d.counts).map(([k,n])=>esc(statuses[k]||k)+' '+n).join(' · ')+'</p>').join('')+'</details>').join('');
}
function mount(anchor,get){
 if(!anchor||typeof document==='undefined')return;
 const host=document.createElement('details');host.className='box';host.id='badminton-quality';host.innerHTML='<summary>🏸 ปฏิทินทัวร์นาเมนต์ / Data Quality</summary><p data-k="status" role="status">เปิดเพื่อโหลดข้อมูลคลัง</p><button data-k="retry" type="button">โหลดใหม่</button><div data-k="quality"></div><label>ช่วงตรวจราคาสด<select data-k="fresh-scope"><option value="today">วันนี้</option><option value="all">ตั้งแต่วันนี้เป็นต้นไป</option></select></label><div data-k="freshness"></div><details><summary>รายการราคาที่ต้องตรวจสอบ</summary><label>สาเหตุ<select data-k="reason"><option value="">ทั้งหมด</option><option value="missing">ไม่มีราคา</option><option value="stale">ราคาเก่า</option><option value="unverified">หลักฐานไม่ครบ</option></select></label><label>ค้นหา<input type="search" data-k="gap-query"></label><button type="button" data-k="gap-export" disabled>Export CSV</button><div data-k="gaps"></div></details><div data-k="daily"></div><h4>ทัวร์นาเมนต์ที่พบแมตช์ล่วงหน้า</h4><p>วันตามแมตช์ที่พบ ไม่ใช่วันเริ่มและสิ้นสุดทางการ</p><label>ช่วงวัน<select data-k="range"><option value="7">7 วัน</option><option value="30" selected>30 วัน</option><option value="90">90 วัน</option><option value="0">ทั้งหมด</option></select></label><label>ค้นหา<input type="search" data-k="query" placeholder="ชื่อรายการ / ประเทศ"></label><div data-k="calendar"></div>';anchor.insertAdjacentElement('afterend',host);
 const q=k=>host.querySelector('[data-k="'+k+'"]');let doc=null,seq=0;
 const currentFresh=()=>q('fresh-scope').value==='today'?doc?.freshnessToday:doc?.freshness;
 const selectedGaps=()=>gapRows(currentFresh(),q('reason').value,q('gap-query').value);
 const drawGaps=()=>{const f=currentFresh();q('gaps').innerHTML=f?gapHtml(selectedGaps()):'<p>ยังไม่มีข้อมูล</p>';q('gap-export').disabled=!f};
 q('gap-export').onclick=()=>{if(!currentFresh())return;const url=URL.createObjectURL(new Blob([gapCSV(selectedGaps())],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='rallybook-badminton-odds-gaps-'+q('fresh-scope').value+'.csv';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 const drawFresh=()=>{const notice=reportNotice(doc);q('freshness').innerHTML=(notice?'<p role="status">'+esc(notice)+'</p>':'')+freshnessHtml(currentFresh(),q('fresh-scope').value==='today'?'วันนี้':'ตั้งแต่วันนี้เป็นต้นไป');drawGaps()};
 const draw=()=>{if(!doc)return;const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());q('calendar').innerHTML=calendarHtml(selectEvents(doc.events,today,Number(q('range').value),q('query').value));};
 async function load(){const n=++seq;doc=null;q('gap-export').disabled=true;q('quality').innerHTML=q('freshness').innerHTML=q('gaps').innerHTML=q('daily').innerHTML=q('calendar').innerHTML='';q('status').textContent='กำลังโหลด…';try{const v=await get('sports-detail/badminton/data-quality.json.gz');if(n!==seq)return;if(v.schema!==1||!v.daily||!v.archive||!Array.isArray(v.days)||!Array.isArray(v.events))throw Error('รูปแบบข้อมูลไม่ถูกต้อง');doc=v;q('status').textContent='ข้อมูล ณ '+v.generatedAt+' · อ้างอิงเฉพาะแมตช์ในคลัง';q('quality').innerHTML=qualityHtml(v);drawFresh();q('daily').innerHTML=dailyHtml(v.days.slice(-30));draw()}catch(e){if(n===seq)q('status').textContent='ยังไม่มีรายงานที่เผยแพร่ หรือโหลดไม่สำเร็จ · '+e.message}}
 host.addEventListener('toggle',()=>{if(host.open&&!doc)load()});q('retry').onclick=load;q('range').onchange=draw;q('query').oninput=draw;q('fresh-scope').onchange=drawFresh;q('reason').onchange=drawGaps;q('gap-query').oninput=drawGaps;
}
const api={selectEvents,qualityHtml,dailyHtml,calendarHtml,freshnessHtml,gapRows,gapHtml,gapCSV,reportNotice,mount};if(typeof module!=='undefined'&&module.exports)module.exports=api;else window.RallybookBadmintonQuality=api;
})();
