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
function dailyHtml(days){
 return '<h4>แนวโน้มความครบถ้วนรายวัน · ล่าสุด '+days.length+' วันในคลัง</h4><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>วันที่</th><th>แมตช์</th><th>ราคา A/B</th><th>คะแนนรายเกม</th><th>อันดับ A/B</th></tr></thead><tbody>'+days.map(d=>'<tr><td>'+esc(d.date)+'</td><td>'+d.records+'</td><td>'+fmt(d.priced,d.eligibleOdds)+'</td><td>'+fmt(d.validGames,d.confirmed)+'</td><td>'+fmt(d.rankedBoth,d.confirmed)+'</td></tr>').join('')+'</tbody></table></div>';
}
function calendarHtml(events){
 if(!events.length)return '<p>ไม่พบรายการล่วงหน้าตามตัวกรองในคลัง ไม่ได้หมายความว่าไม่มีการแข่งขันจริง</p>';
 return events.map(e=>'<details><summary>'+esc(e.name)+' · '+esc(e.country||'ไม่ระบุประเทศ')+' · '+e.dates.length+' วัน · '+e.dates.reduce((n,d)=>n+Object.values(d.counts).reduce((a,b)=>a+b,0),0)+' แมตช์</summary><p>แหล่งข้อมูล '+esc(e.providers.join(', '))+'</p>'+e.dates.map(d=>'<p><a href="sports.html?sport=badminton&amp;date='+encodeURIComponent(d.date)+'">'+esc(d.date)+'</a> · '+Object.entries(d.counts).map(([k,n])=>esc(statuses[k]||k)+' '+n).join(' · ')+'</p>').join('')+'</details>').join('');
}
function mount(anchor,get){
 if(!anchor||typeof document==='undefined')return;
 const host=document.createElement('details');host.className='box';host.id='badminton-quality';host.innerHTML='<summary>🏸 ปฏิทินทัวร์นาเมนต์ / Data Quality</summary><p data-k="status" role="status">เปิดเพื่อโหลดข้อมูลคลัง</p><button data-k="retry" type="button">โหลดใหม่</button><div data-k="quality"></div><div data-k="daily"></div><h4>ทัวร์นาเมนต์ที่พบแมตช์ล่วงหน้า</h4><p>วันตามแมตช์ที่พบ ไม่ใช่วันเริ่มและสิ้นสุดทางการ</p><label>ช่วงวัน<select data-k="range"><option value="7">7 วัน</option><option value="30" selected>30 วัน</option><option value="90">90 วัน</option><option value="0">ทั้งหมด</option></select></label><label>ค้นหา<input type="search" data-k="query" placeholder="ชื่อรายการ / ประเทศ"></label><div data-k="calendar"></div>';anchor.insertAdjacentElement('afterend',host);
 const q=k=>host.querySelector('[data-k="'+k+'"]');let doc=null,seq=0;
 const draw=()=>{if(!doc)return;const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());q('calendar').innerHTML=calendarHtml(selectEvents(doc.events,today,Number(q('range').value),q('query').value));};
 async function load(){const n=++seq;doc=null;q('quality').innerHTML=q('daily').innerHTML=q('calendar').innerHTML='';q('status').textContent='กำลังโหลด…';try{const v=await get('sports-detail/badminton/data-quality.json.gz');if(n!==seq)return;if(v.schema!==1||!v.daily||!v.archive||!Array.isArray(v.days)||!Array.isArray(v.events))throw Error('รูปแบบข้อมูลไม่ถูกต้อง');doc=v;q('status').textContent='ข้อมูล ณ '+v.generatedAt+' · อ้างอิงเฉพาะแมตช์ในคลัง';q('quality').innerHTML=qualityHtml(v);q('daily').innerHTML=dailyHtml(v.days.slice(-30));draw()}catch(e){if(n===seq)q('status').textContent='ยังไม่มีรายงานที่เผยแพร่ หรือโหลดไม่สำเร็จ · '+e.message}}
 host.addEventListener('toggle',()=>{if(host.open&&!doc)load()});q('retry').onclick=load;q('range').onchange=draw;q('query').oninput=draw;
}
const api={selectEvents,qualityHtml,dailyHtml,calendarHtml,mount};if(typeof module!=='undefined'&&module.exports)module.exports=api;else window.RallybookBadmintonQuality=api;
})();
