(()=>{'use strict';const original=window.compareMatchRankLines;if(!original)return;const store=new Map();let serial=0;
const resultOf=row=>row[7]===true||row[7]===1?'win':row[7]===false||row[7]===0?'loss':'unknown';
const knownDate=row=>{const d=row[16]||row[0];return typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(Date.parse(d)).toISOString().slice(0,10)===d?d:null};
function filteredRecords(d){
 const dates=d.records.flatMap(r=>r.rows.map(knownDate)).filter(Boolean).sort();
 const edge=dates.at(-1);
 let cutoff=null;
 if(edge&&['30','90'].includes(d.range)){const end=new Date(edge+'T00:00:00Z');end.setUTCDate(end.getUTCDate()-Number(d.range));cutoff=end.toISOString().slice(0,10)}
 return d.records.map(r=>({...r,rows:r.rows.filter(row=>{const day=knownDate(row);return day&&(!cutoff||day>=cutoff)&&(d.result==='all'||resultOf(row)===d.result)})}));
}
const accessible=html=>html.replace(/<(circle|rect)([^>]*?)>(<title>)/g,'<$1 tabindex="0" role="button"$2>$3');
window.compareMatchRankLines=function(players,records,esc){if(players.length!==2)return original(players,records,esc);const id=String(++serial);store.set(id,{players,records,esc,range:'all',result:'all'});if(store.size>30)store.delete(store.keys().next().value);return '<section class="chart-comparison" data-chart-id="'+id+'"><div class="chart-controls"><label>ช่วงของกราฟ <select data-chart-range aria-label="เลือกช่วงเวลาในกราฟ"><option value="all">ทั้งฤดูกาล</option><option value="90">3 เดือนล่าสุดในข้อมูล</option><option value="30">1 เดือนล่าสุดในข้อมูล</option></select></label><label>ผลการแข่งขัน <select data-chart-result aria-label="กรองผลการแข่งขันบนกราฟ"><option value="all">ทุกผลการแข่งขัน</option><option value="win">ชนะ · น้ำเงิน</option><option value="loss">แพ้ · แดง</option><option value="unknown">ยังไม่ยืนยัน · เทา</option></select></label><small>ช่วงเวลานับย้อนหลังจากวันแข่งล่าสุดของผู้เล่นที่เลือก · เมื่อกรองผล เส้นและแกนจะแสดงเฉพาะแมตช์ที่ตรงเงื่อนไข</small></div><div data-chart-body>'+accessible(original(players,filteredRecords(store.get(id)),esc))+'</div><output class="chart-point-detail" aria-live="polite">แตะจุด / ใช้ Tab แล้วกด Enter เพื่อดูวัน คู่แข่ง อันดับ และผลการแข่งขัน</output></section>'};
document.addEventListener('change',e=>{
 const target=e.target;
 if(!target.matches('[data-chart-range]')&&!target.matches('[data-chart-result]'))return;
 const root=target.closest('[data-chart-id]'),d=store.get(root?.dataset.chartId);if(!d)return;
 if(target.matches('[data-chart-result]'))d.result=['all','win','loss','unknown'].includes(target.value)?target.value:'all';
 else d.range=['all','30','90'].includes(target.value)?target.value:'all';
 const records=filteredRecords(d);
 root.querySelector('[data-chart-body]').innerHTML=accessible(original(d.players,records,d.esc));
 root.querySelector('output').textContent='อัปเดตตัวกรองกราฟแล้ว แตะจุดเพื่อดูรายละเอียด';
});
function detail(e){if(e.type==='keydown'&&!['Enter',' '].includes(e.key))return;const point=e.target.closest('circle,rect'),root=point?.closest('[data-chart-id]');if(!root)return;const title=point.querySelector('title');if(!title)return;if(e.type==='keydown')e.preventDefault();root.querySelector('output').textContent=title.textContent}
for(const event of ['click','focusin','keydown'])document.addEventListener(event,detail);
})();
