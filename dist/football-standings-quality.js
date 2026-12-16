'use strict';
(function(){
 const cols={rank:'อันดับ',played:'แข่ง',wins:'ชนะ',draws:'เสมอ',losses:'แพ้',for:'ประตูได้',against:'ประตูเสีย',difference:'ผลต่าง',points:'คะแนน'};
 const metrics={fields:'ช่องสถิติรวม',identity:'รหัสทีมยืนยัน',history:'ประวัติเทียบจำนวนแข่ง',half:'สกอร์สองครึ่ง',rank:'อันดับก่อนแข่ง',venue:'สนามยืนยัน'};
 const statuses={pass:'ผ่าน',below:'ต่ำกว่าเป้าหมาย',review:'ต้องตรวจสอบ',unknown:'ไม่ทราบ',missing:'ไม่มีตาราง',conflict:'Snapshot ขัดแย้ง'};
 const integer=n=>Number.isSafeInteger(n)&&n>=0;
 const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v)?Date.parse(v):NaN;
 function count(n,d){
  if(!integer(n)||!integer(d)||n>d||d===0)return {n:null,d:integer(d)?d:null,pct:null,need:null,status:'unknown'};
  return {n,d,pct:100*n/d,need:Math.max(0,Math.ceil(d*0.9)-n),status:n*10>=d*9?'pass':'below'};
 }
 function validate(d,now=Date.now()){
  if(d?.schema!==1||d.sport!=='football'||d.basis!=='retained_public_source_observations'||d.target!==90||!Number.isFinite(stamp(d.generatedAt))||stamp(d.generatedAt)>now||d.canonicalWrites!==0||d.networkRequests!==0||!Array.isArray(d.snapshots)||!Array.isArray(d.directory)||d.audited!==d.snapshots.length||!integer(d.historyRows)||!integer(d.excluded))throw Error('รูปแบบรายงานไม่ถูกต้อง');
  const ids=new Set();
  for(const s of d.snapshots){
   if(typeof s.id!=='string'||ids.has(s.id)||!integer(s.teamRows)||!s.teamRows||!Number.isFinite(stamp(s.checkedAt))||stamp(s.checkedAt)>stamp(d.generatedAt)||!['country','league','season','provider'].every(k=>typeof s[k]==='string'))throw Error('Snapshot ไม่ถูกต้อง');
   ids.add(s.id);
   for(const v of ['overall','home','away']){
    for(const k of Object.keys(cols)){const c=s.views?.[v]?.[k];if(!c||!integer(c.n)||c.d!==s.teamRows||c.n>c.d)throw Error('ตัวหารคอลัมน์ไม่ถูกต้อง')}
    const a=s.metrics?.[v];if(!Array.isArray(a)||a.length!==Object.keys(metrics).length||new Set(a.map(x=>x.id)).size!==a.length||a.some(x=>!Object.hasOwn(metrics,x.id)||!['pass','below','review','unknown'].includes(x.status)||x.n!==null&&!integer(x.n)||x.d!==null&&!integer(x.d)||x.n!==null&&x.d!==null&&x.n>x.d||x.pct!==null&&(!Number.isFinite(x.pct)||x.pct<0||x.pct>100)||x.need!==null&&!integer(x.need)))throw Error('ตัวชี้วัดไม่ถูกต้อง');
   }
  }
  const keys=new Set();for(const r of d.directory){if(typeof r.key!=='string'||keys.has(r.key)||!['fresh','stale','missing','unknown','conflict'].includes(r.state)||!['country','league','season','provider'].every(k=>typeof r[k]==='string'))throw Error('League directory ไม่ถูกต้อง');keys.add(r.key)}
  return d;
 }
 function filter(rows,f){
  const q=String(f.query||'').trim().toLocaleLowerCase();
  return rows.filter(r=>['country','league','season','provider'].every(k=>!f[k]||r[k]===f[k])&&(!q||[r.country,r.league,r.season,r.tableKey,r.key].some(x=>String(x??'').toLocaleLowerCase().includes(q))));
 }
 function columnSummary(rows,view){
  return Object.keys(cols).map(k=>({key:k,...count(rows.reduce((n,r)=>n+r.views[view][k].n,0),rows.reduce((n,r)=>n+r.views[view][k].d,0))}));
 }
 function selectedMetric(s,view,key){
  if(key.startsWith('column:')){const c=s.views[view][key.slice(7)];return count(c.n,c.d)}
  return s.metrics[view].find(x=>x.id===key.slice(6));
 }
 function queue(rows,view,key,state){
  const order={review:0,below:1,unknown:2,pass:3};
  return rows.map(s=>({s,m:selectedMetric(s,view,key)})).filter(r=>state==='all'||r.m.status===state).sort((a,b)=>order[a.m.status]-order[b.m.status]||(b.m.need??-1)-(a.m.need??-1)||a.s.country.localeCompare(b.s.country)||a.s.league.localeCompare(b.s.league));
 }
 function csv(v){let s=String(v??'');if(/^[\s\u0000-\u001f\ufeff]*[=+@\t\r\n-]/.test(s)&&!/^[-+]?\d+(?:\.\d+)?$/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'}
 function exportRows(rows,view,key,generatedAt){return '\ufeff'+[['reportGeneratedAt','country','league','season','provider','tableKey','view','metric','teamRows','n','d','pct','need','status','sourceCheckedAt'],...rows.map(({s,m})=>[generatedAt,s.country,s.league,s.season,s.provider,s.tableKey,view,key,s.teamRows,m.n,m.d,m.pct===null?null:m.pct.toFixed(2),m.need,m.status,s.checkedAt])].map(r=>r.map(csv).join(',')).join('\r\n')}
 const api={count,validate,filter,columnSummary,selectedMetric,queue,exportRows};
 if(typeof module!=='undefined'&&module.exports){module.exports=api;return}
 const $=id=>document.getElementById(id),fmt=v=>v===null?'—':v.toFixed(2)+'%',local=v=>Number.isFinite(stamp(v))?new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'short'}).format(new Date(v)):'—';
 let doc=null,page=0,busy=false,shown=[],lastError='';
 function cell(tr,v,cls){const t=document.createElement('td');t.textContent=v??'—';if(cls)t.className=cls;tr.append(t);return t}
 function opt(el,v,label){const o=document.createElement('option');o.value=v;o.textContent=label;el.append(o)}
 function card(label,value){const el=document.createElement('div');el.className='card';el.textContent=label;const b=document.createElement('strong');b.textContent=value;el.append(b);$('cards').append(el)}
 function coverage(tr,m){const c=cell(tr,fmt(m.pct),m.status);if(m.pct!==null){const b=document.createElement('div'),i=document.createElement('i');b.className='bar';i.style.width=m.pct+'%';b.append(i);c.append(b)}}
 function filters(){return Object.fromEntries(['country','league','season','provider','query'].map(k=>[k,$(k).value]))}
 function choices(){
  const all=[...doc.snapshots,...doc.directory],f=filters();
  for(const k of ['country','league','season','provider']){
   const el=$(k),old=el.value,values=[...new Set(filter(all,{...f,[k]:'',query:''}).map(r=>r[k]))].sort((a,b)=>a.localeCompare(b));
   el.replaceChildren();opt(el,'','ทั้งหมด');for(const v of values)opt(el,v,v);
   if(old&&!values.includes(old))opt(el,old,old+' (ไม่มีข้อมูลในตัวกรอง)');el.value=old;
  }
 }
 function render(){
  if(!doc)return;
  const f=filters(),view=$('view').value,key=$('metric').value,rows=filter(doc.snapshots,f),directory=filter(doc.directory,f),summary=columnSummary(rows,view),missing=directory.filter(r=>['missing','unknown','conflict'].includes(r.state));
  $('cards').replaceChildren();card('ชุดตารางที่ตรวจได้',rows.length);card('แถวทีม',rows.reduce((n,r)=>n+r.teamRows,0));card('คอลัมน์ต่ำกว่า 90%',summary.filter(r=>r.status==='below').length);card('ลีก-ฤดูกาลที่ต้องตรวจ',missing.length);card('ประวัติทั้งหมด (ไม่กรอง)',doc.historyRows);card('Snapshot ที่ถูกตัดออก (ไม่กรอง)',doc.excluded);
  $('columns').replaceChildren();
  for(const m of summary){const tr=document.createElement('tr');cell(tr,cols[m.key]);cell(tr,m.n);cell(tr,m.d);coverage(tr,m);cell(tr,m.need);cell(tr,statuses[m.status],m.status);$('columns').append(tr)}
  shown=queue(rows,view,key,$('filter').value);page=Math.max(0,Math.min(page,Math.ceil(shown.length/50)-1));
  $('rows').replaceChildren();
  for(const {s,m} of shown.slice(page*50,page*50+50)){
   const tr=document.createElement('tr');for(const v of [s.country,s.league,s.season,s.provider,s.teamRows,m.n,m.d])cell(tr,v);coverage(tr,m);cell(tr,m.need);cell(tr,statuses[m.status],m.status);cell(tr,local(s.checkedAt));const td=cell(tr,m.action??'ตรวจคอลัมน์ต้นทาง');td.title=s.tableKey??'';$('rows').append(tr)
  }
  $('metric-note').textContent=key.startsWith('column:')?'ตัวหาร = แถวทีมของ Snapshot':'ตัวหารตามตัวชี้วัด: แถวทีม / ช่องสถิติ / การสังเกตทีม-แมตช์ ไม่รวมเปอร์เซ็นต์ต่างหน่วย; สถานะต้องตรวจสอบอาจเกิดแม้ Coverage สูง';
  $('page').textContent=shown.length?(page*50+1)+'–'+Math.min(shown.length,page*50+50)+' / '+shown.length:'ไม่มีรายการ';
  $('prev').disabled=page===0;$('next').disabled=(page+1)*50>=shown.length;$('export').disabled=!shown.length;
  $('missing').replaceChildren();for(const r of missing.slice(0,500)){const tr=document.createElement('tr');for(const v of [r.country,r.league,r.season,r.provider,statuses[r.state],r.fixtures,r.key])cell(tr,v);$('missing').append(tr)}
  $('missing-note').textContent='แสดง '+Math.min(missing.length,500)+' / '+missing.length+' รายการ';
 }
 async function load(){
  if(busy)return;busy=true;$('reload').disabled=true;$('status').textContent='กำลังโหลดรายงาน…';
  try{const next=validate(await RallybookHubCore.get('sports-detail/football/standings-quality.json.gz'));doc=next;lastError='';choices();render()}
  catch(e){lastError='โหลดไม่ได้: '+e.message}
  finally{busy=false;$('reload').disabled=false;const age=doc?(Date.now()-stamp(doc.generatedAt))/60000:null;$('status').textContent=(doc?'สร้างรายงาน '+local(doc.generatedAt)+(age>60?' · เก่ากว่า 60 นาที':' · ภายใน 60 นาที'):'ยังไม่มีรายงาน')+(lastError?' · '+lastError+(doc?' · แสดงรายงานเดิม':''):'')}
 }
 for(const [k,v] of Object.entries(cols))opt($('metric'),'column:'+k,v);
 for(const [k,v] of Object.entries(metrics))opt($('metric'),'audit:'+k,v);
 $('metric').value='audit:fields';
 for(const k of ['country','league','season','provider','view','metric','filter'])$(k).addEventListener('change',()=>{page=0;if(doc){choices();render()}});
 $('query').addEventListener('input',()=>{page=0;render()});
 $('prev').addEventListener('click',()=>{page--;render()});$('next').addEventListener('click',()=>{page++;render()});$('reload').addEventListener('click',load);
 $('export').addEventListener('click',()=>{if(!doc||!shown.length)return;const u=URL.createObjectURL(new Blob([exportRows(shown,$('view').value,$('metric').value,doc.generatedAt)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='football-standings-quality.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)});
 setInterval(()=>{if(!document.hidden)load()},3600000);load();
})();
