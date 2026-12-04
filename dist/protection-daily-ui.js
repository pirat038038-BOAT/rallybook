(function(){'use strict';
const get=id=>document.getElementById(id), records=new Map(), fields=['free','money','control','triggers','activity','review'];
const day=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
let busy=false,generation=0,loadedRange=null;
const revisions=new Map(),serverRows=new Map();
const consent=()=>get('dailyServerConsent').checked;
async function api(query,body){
 const opt={credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'}};
 if(body!==undefined){opt.method='POST';opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body);}
 const res=await fetch('/api/protection/daily'+query,opt);
 if(!res.ok){const e=new Error('HTTP '+res.status);e.status=res.status;throw e;}
 if(!(res.headers.get('content-type')||'').includes('application/json'))throw Error('Invalid response');
 return res.json();
}
function clearServer(){generation++;loadedRange=null;revisions.clear();serverRows.clear();get('dailyServerMessage').textContent='ยังไม่ได้โหลดข้อมูลจาก Server';render();}
async function run(fn){if(busy||!consent())return;busy=true;get('dailyServerLoad').disabled=get('dailyServerSave').disabled=true;const token=generation;try{await fn(()=>consent()&&token===generation);}catch(e){if(token===generation&&consent())get('dailyServerMessage').textContent=e.status===409?'ข้อมูลถูกแก้ไขจากอุปกรณ์อื่น โปรดโหลดใหม่ก่อนบันทึก':e.status===401?'ต้อง Login ก่อนเข้าถึงข้อมูล':'เชื่อมต่อหรือบันทึกไม่สำเร็จ ข้อมูลชั่วคราวยังอยู่ในหน้านี้';}finally{busy=false;get('dailyServerLoad').disabled=get('dailyServerSave').disabled=!consent();}}
function validRecord(r){return r&&ProtectionDaily.evaluate(r)&&ProtectionDaily.range(r.date,'day')&&typeof r.note==='string'&&r.note.length<=500&&Number.isInteger(r.revision)&&r.revision>0;}
function formRecord(){const r={date:get('dailyDate').value,urge:get('dailyUrge').valueAsNumber,saved:get('dailySaved').valueAsNumber,note:get('dailyNote').value.trim()};fields.forEach(k=>r[k]=get('daily-'+k).value);return r;}
get('dailyServerConsent').onchange=()=>{clearServer();get('dailyServerLoad').disabled=get('dailyServerSave').disabled=!consent()||busy;};
get('dailyServerLoad').onclick=()=>run(async active=>{
 const range=ProtectionDaily.range(get('dailyAnchor').value,get('dailyPeriod').value);if(!range)throw Error('Invalid range');
 const data=await api('?start='+encodeURIComponent(range[0])+'&end='+encodeURIComponent(range[1]));
 if(!active())return;
 if(!Array.isArray(data.records)||data.records.some(r=>!validRecord(r)||r.date<range[0]||r.date>range[1])||new Set(data.records.map(r=>r.date)).size!==data.records.length)throw Error('Invalid records');
 serverRows.clear();revisions.clear();for(const r of data.records){serverRows.set(r.date,r);revisions.set(r.date,r.revision);}loadedRange=range;
 get('dailyServerMessage').textContent='โหลดแล้ว '+data.records.length+' รายการ | '+range.join(' ถึง ');render();
});
get('dailyServerSave').onclick=()=>run(async active=>{
 const r=formRecord(),v=ProtectionDaily.evaluate(r);
 if(!v||!ProtectionDaily.range(r.date,'day')||r.date>day()||!get('dailyForm').reportValidity()){get('dailyServerMessage').textContent='กรอกข้อมูลให้ครบ';return;}
 if(v.status==='stop')lock(24);else if(v.status==='pause')lock(1);
 if(!loadedRange||r.date<loadedRange[0]||r.date>loadedRange[1]){get('dailyServerMessage').textContent='โหลดช่วงวันที่ของรายการก่อนบันทึก';return;}
 if(!confirm('บันทึกข้อมูลรายวันนี้บน Server หรือไม่?'))return;
 const data=await api('',{record:r,revision:revisions.get(r.date)||0});if(!active())return;
 if(!validRecord(data.record)||data.record.date!==r.date)throw Error('Invalid response');
 if(Number.isFinite(data.remaining_seconds)&&data.remaining_seconds>0){until=Math.max(until,Date.now()+data.remaining_seconds*1000);persistCooldown();renderStatus();}
 serverRows.set(r.date,data.record);revisions.set(r.date,data.record.revision);records.delete(r.date);
 get('dailyServerMessage').textContent='บันทึกบน Server แล้ว | Revision '+data.record.revision;render();
});
const fmt=n=>n===null?'ไม่มีข้อมูล':n.toLocaleString('th-TH',{maximumFractionDigits:2});
function line(root,text){const p=document.createElement('p');p.textContent=text;root.append(p);}
function chart(root,rows){if(!rows.length)return;const ns='http://www.w3.org/2000/svg',width=Math.max(320,rows.length*65+50);function node(tag,attrs,text){const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;return n;}const svg=node('svg',{width,height:210,role:'img','aria-label':'ระดับความอยากรายวันที่บันทึก 0 ถึง 10'});for(const n of [0,2,4,6,8,10]){const y=160-n*13;svg.append(node('line',{x1:30,x2:width-10,y1:y,y2:y,stroke:'#cddbe2'}),node('text',{x:5,y:y+4,'font-size':11},n));}const pts=rows.map((r,i)=>[45+i*65,160-r.urge*13]);svg.append(node('polyline',{points:pts.map(p=>p.join(',')).join(' '),fill:'none',stroke:'#345f7d','stroke-width':2}));pts.forEach(([x,y],i)=>svg.append(node('circle',{cx:x,cy:y,r:4,fill:ProtectionDaily.evaluate(rows[i]).status==='stop'?'#9d2424':'#345f7d'}),node('text',{x,y:y-9,'text-anchor':'middle','font-size':12},rows[i].urge),node('text',{x,y:182,'text-anchor':'middle','font-size':10},rows[i].date.slice(5))));root.append(svg);line(root,'กราฟเฉพาะวันที่มีการบันทึก ช่องว่างระหว่างวันที่ไม่ได้แสดงตามสัดส่วนเวลา');}
window.protectionDailySummary=()=>[...new Map([...serverRows,...records]).values()].map(r=>({date:r.date,saved:r.saved,free:r.free,progress:ProtectionDaily.evaluate(r).progress,source:records.has(r.date)?'local':'server'}));
function render(){window.dispatchEvent(new Event('protection-data'));const summary=get('dailySummary'),trend=get('dailyTrend'),list=get('dailyRows');[summary,trend,list].forEach(x=>x.replaceChildren());const range=ProtectionDaily.range(get('dailyAnchor').value,get('dailyPeriod').value);if(!range){line(summary,'กรุณาเลือกวันที่อ้างอิง');return;}const merged=new Map([...serverRows,...records]);const rows=[...merged.values()].filter(r=>r.date>=range[0]&&r.date<=range[1]).sort((a,b)=>a.date.localeCompare(b.date));const s=ProtectionDaily.summary(rows);line(summary,range.join(' ถึง '));line(summary,'วันที่บันทึก '+s.days+' | วันที่รายงานว่าไม่เดิมพัน '+s.free+' | เงินออมจริง '+fmt(s.saved)+' บาท');line(summary,'ความอยากเฉลี่ย '+fmt(s.average)+' | ปฏิบัติตามมาตรการ '+(s.progress===null?'ไม่มีข้อมูล':fmt(s.progress)+'%')+' | วันที่พบสัญญาณหยุด '+s.stop);chart(trend,rows);if(!rows.length)line(list,'ยังไม่มีข้อมูลในช่วงนี้');for(const r of rows){const box=document.createElement('article');const v=ProtectionDaily.evaluate(r);line(box,r.date+' | '+({stop:'หยุดและขอความช่วยเหลือ',pause:'พักและทบทวน',review:'ทบทวนต่อ — ไม่ใช่การอนุญาตให้เดิมพัน'})[v.status]+' | '+fmt(v.progress)+'% | ออม '+fmt(r.saved)+' บาท');line(box,records.has(r.date)?'ข้อมูลชั่วคราวในหน้านี้':'ข้อมูลจาก Server | Revision '+r.revision);if(r.note)line(box,r.note);for(const [label,fn] of [['แก้ไข',()=>{get('dailyDate').value=r.date;get('dailyUrge').value=r.urge;get('dailySaved').value=r.saved;get('dailyNote').value=r.note;fields.forEach(k=>get('daily-'+k).value=r[k]);get('dailyForm').scrollIntoView();}],['ลบข้อมูลชั่วคราว',()=>{if(!records.has(r.date)){get('dailyMessage').textContent='รายการบน Server ยังไม่รองรับการลบ';return;}if(confirm('ลบข้อมูลรายวันชั่วคราวนี้หรือไม่?')){records.delete(r.date);render();}}]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;box.append(b);}list.append(box);}}
get('dailyDate').value=get('dailyAnchor').value=day();get('dailyDate').max=day();get('dailyForm').onsubmit=e=>{e.preventDefault();const date=get('dailyDate').value,r={date,urge:get('dailyUrge').valueAsNumber,saved:get('dailySaved').valueAsNumber,note:get('dailyNote').value.trim()};fields.forEach(k=>r[k]=get('daily-'+k).value);const v=ProtectionDaily.evaluate(r);if(!v||!ProtectionDaily.range(date,'day')||date>day()){get('dailyMessage').textContent='กรุณาตรวจสอบข้อมูล';return;}if(v.status==='stop')lock(24);else if(v.status==='pause')lock(1);if(records.has(date)&&!confirm('แทนที่ข้อมูลเดิมของวันนี้หรือไม่?'))return;records.set(date,r);get('dailyAnchor').value=date;get('dailyMessage').textContent=v.status==='stop'?'หยุดกิจกรรม ปกป้องเงิน และติดต่อคนที่ไว้ใจ':v.status==='pause'?'พักและออกจากสิ่งกระตุ้น':'บันทึกแล้ว — เลือกไม่เดิมพันได้เสมอ';render();};get('dailyAnchor').onchange=get('dailyPeriod').onchange=render;get('reset').addEventListener('click',()=>{records.clear();get('dailyServerConsent').checked=false;get('dailyServerConsent').onchange();get('dailyForm').reset();get('dailyDate').value=get('dailyAnchor').value=day();get('dailyMessage').textContent='';render()});render();
})();
