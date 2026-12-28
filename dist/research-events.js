(()=>{
'use strict';
const E=window.ResearchEvents,$=id=>document.getElementById(id);
const archive=['football','tennis','chess','americanfootball','cricket','basketball','baseball','mma','hockey'];
const unit=()=>s==='mma'&&!local?'รายการ UFC':'นัด';
const controls=['subject','competition','from','to','where','is','last','group'];
const initial=Object.fromEntries(new URLSearchParams(location.search));
let s,d,version=0,upload=0,records=[],local=false,source='',preview=null;
const fmt=n=>Number(n).toLocaleString('en-US');
const set=(id,text)=>$(id).textContent=text;
const val=id=>$(id).value;
function el(host,type,text){
 const e=document.createElement(type);
 if(text!=null)e.textContent=text;
 host.append(e);return e;
}
function button(host,title,fn){
 const e=el(host,'button',title);e.className='ghost';e.onclick=fn;return e;
}
function options(id,list,selected,label='ทั้งหมด'){
 const select=$(id);
 select.replaceChildren();
 if(label)select.add(new Option(label,''));
 const nodes=document.createDocumentFragment();
 for(const [k,v]of list)nodes.append(new Option(v,k));
 select.append(nodes);
 if(selected&&list.some(([k])=>String(k)===String(selected)))select.value=selected;
}
function save(name,rows){
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob([E.csv(rows)],{type:'text/csv;charset=utf-8'}));
 link.download='rallybook-events-'+s+'-'+name+'.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1500);
}
function labels(k){
 const f=d.fields[k];
 if(!Array.isArray(f))return f||E.common[k];
 return f[0]+' · '+(Array.isArray(f[1])?f[1].join(' / '):f[1]+' ถึง '+fmt(f[2]));
}
function table(id,header,rows,render){
 const host=$(id);host.replaceChildren();
 const box=el(host,'div');box.className='scroll';box.tabIndex=0;
 const t=el(box,'table'),head=t.createTHead().insertRow(),body=t.createTBody();
 for(const k of header)el(head,'th',k);
 const pager=el(host,'div');pager.className='pager';
 const pageSize=12;
 function display(i){
  body.replaceChildren();pager.replaceChildren();
  for(const x of rows.slice(i,i+pageSize))render(body.insertRow(),x);
  box.scrollLeft=0;
  if(rows.length<=pageSize)return;
  button(pager,'ก่อนหน้า',()=>display(i-pageSize)).disabled=!i;
  el(pager,'span',fmt(i+1)+'–'+fmt(Math.min(rows.length,i+pageSize))+' / '+fmt(rows.length));
  button(pager,'ถัดไป',()=>display(i+pageSize)).disabled=i+pageSize>=rows.length;
 }
 display(0);
}
function push(q={}){
 const params=new URLSearchParams({sport:s});
 if(!local)for(const [k,v]of Object.entries(q))if(v)params.set(k,v);
 history.replaceState(null,'','?'+params);
}
function unique(k){
 return [...new Set(records.map(r=>E.groupValue(r,k)))].sort((a,b)=>a.localeCompare(b,'th',{numeric:true})).map(v=>[v,v]);
}
function choices(value){
 const k=val('where');
 options('is',k?unique(k):[],value);
 $('is').disabled=!k;
}
function setup(init={}){
 const dims=Object.entries({...d.groups,subject:'ผู้แข่งขัน',competition:'รายการ',opponent:'คู่แข่ง',year:'ปี ค.ศ.'});
 $('app').hidden=!records.length;
 $('share').disabled=local;
 set('share',local?'ไฟล์ในเครื่อง · ไม่แชร์':'คัดลอกลิงก์');
 if(!records.length)return;
 set('dataset',source+' · '+fmt(records.length)+' หน่วย · '+records.at(-1).r.date+' ถึง '+records[0].r.date+' · ย้อนหลังนับรหัสหลังกรอง วันเดียวกันเรียงตามรหัส');
 for(const k of ['from','to'])$(k).value=E.day(init[k])?init[k]:'';
 for(const k of ['subject','competition'])options(k,unique(k),init[k]);
 options('where',dims,init.where,'ไม่เพิ่มเงื่อนไข');
 choices(init.is);
 options('group',dims,init.group,null);
 options('last',[5,10,15,20,25,50,100].map(v=>[v,v+' '+unit()]),init.last);
 update();
 const dropped=controls.filter(k=>init[k]&&init[k]!==val(k));
 if(dropped.length)$('notice').textContent+=' · ไม่มีเงื่อนไขในรุ่นนี้ '+dropped.join(', ');
}
function formula(m){
 return fmt(m.num)+' / '+fmt(m.den);
}
const display=m=>m.rate===null?'—':m.rate.toFixed(2)+(m.unit==='%'?'%':' '+m.unit);
function update(){
 const q=Object.fromEntries(controls.map(k=>[k,val(k)]));
 push(q);
 $('report').hidden=true;
 set('share',local?'ไฟล์ในเครื่อง · ไม่แชร์':'คัดลอกลิงก์');
 if(q.from&&q.to&&q.to<q.from){set('notice','วันเริ่มต้องไม่เกินวันสิ้นสุด');return}
 const {total,groups}=E.analyze(s,records,q);
 if(!total.n){set('notice','ไม่พบหน่วยตามเงื่อนไข ลองล้างตัวกรองหรือเปลี่ยนช่วง');return}
 $('report').hidden=false;
 set('notice','เลือก '+fmt(total.n)+' หน่วยจาก '+fmt(records.length)+' หน่วย · '+fmt(total.matches)+' '+unit()+(total.matches<5?' · ตัวอย่างน้อยกว่า 5 '+unit():''));
 const host=$('figures');host.replaceChildren();
 function tile(name,value,note){
  const p=el(host,'div');p.className='card';
  el(p,'span',name);el(p,'strong',value);el(p,'small',note);
 }
 tile(unit()+'ที่ใช้',fmt(total.matches),fmt(total.n)+' หน่วย');
 for(const m of total.values)tile(m.label,display(m),formula(m));
 const all=[total,...groups],group=$('group').selectedOptions[0].textContent;
 const header=[group,unit(),'หน่วย',...d.metrics.map(m=>m[0])];
 function evidence(g){
  set('evidenceTitle','เหตุการณ์ · '+g.name);
  set('evidenceNote',fmt(g.n)+' หน่วย · เลื่อนตารางแนวนอนเพื่อดูค่าต้นทางและรหัส');
  $('all').disabled=g===total;
  const keys=['date','subject','opponent','competition',...Object.keys(d.fields),'matchId','unitId'];
  table('details',keys,g.items,(tr,x)=>{for(const k of keys)tr.insertCell().textContent=x.r[k]});
  $('rows').onclick=()=>save('details',[d.columns,...g.items.map(x=>d.columns.map(k=>x.r[k]))]);
 }
 table('splits',header,all,(tr,x)=>{
  button(tr.insertCell(),x.name,()=>{evidence(x);$('evidence').scrollIntoView()}).className='link';
  tr.insertCell().textContent=fmt(x.matches);
  tr.insertCell().textContent=fmt(x.n);
  for(const m of x.values){const td=tr.insertCell();td.textContent=display(m);el(td,'small',formula(m))}
 });
 $('all').onclick=()=>evidence(total);evidence(total);
 $('download').onclick=()=>save('summary',[
  ['กีฬา','แหล่ง','ตัวกรอง','ประเภทแถว',...header.slice(0,3),...d.metrics.flatMap(([name,unit])=>[name+' ('+unit+')','ตัวตั้ง '+name,'ฐาน '+name])],
  ...all.map(g=>[d.name,source,local?JSON.stringify(q):location.href,g===total?'รวม':'กลุ่ม',g.name,g.matches,g.n,...g.values.flatMap(m=>[m.rate===null?'':m.rate.toFixed(4),m.num,m.den])])
 ]);
}
function clearPreview(){
 preview=null;$('apply').hidden=$('issues').hidden=true;
 $('apply').onclick=$('issues').onclick=null;
}
function blank(){
 $('app').hidden=true;records=[];source='';
 for(const id of ['splits','figures','details','subject','competition','is'])$(id).replaceChildren();
 for(const id of ['rows','download','all'])$(id).onclick=null;
 set('dataset','');set('evidenceTitle','');set('evidenceNote','');set('notice','');
}
async function load(id,init={}){
 const stamp=++version;upload++;
 s=id;d=E.defs[id];local=false;blank();clearPreview();push();
 $('sport').value=id;
 $('brand').href=$('hub').href='research-hub.html?sport='+id;
 $('profile').href='research-player.html?sport='+id;
 set('question',d.title);set('basis',d.scope);set('csvScope',d.scope);
 $('importPanel').open=!archive.includes(id);$('file').value='';$('remove').hidden=true;
 set('feedback','');set('columns','');set('origin','');set('samples','');
 for(const k of d.columns){const f=el($('columns'),'div');el(f,'b',k);el(f,'span',labels(k))}
 for(const k of archive){
  const b=button($('samples'),E.defs[k].name,()=>load(k));b.setAttribute('aria-current',String(k===s));
 }
 if(!archive.includes(id)){
  set('status','ใช้ข้อมูลจาก CSV ของคุณ');
  set('origin','ยังไม่มีข้อมูลระดับเหตุการณ์ที่ยืนยันสำหรับกีฬานี้ ใช้แบบฟอร์มด้านล่าง หรือเลือกกีฬาที่มีตัวอย่างเพื่อเปลี่ยนหน้า');
  return;
 }
 set('status','กำลังตรวจชุดข้อมูล…');
 try{
  const res=await fetch('/api/data/research-data/events-'+id+'.json.gz');
  if(!res.ok)throw Error();
  const bytes=new Uint8Array(await res.arrayBuffer());
  const raw=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes;
  const file=await new Response(raw).json();
  if(stamp!==version)return;
  if(file.sport!==s||JSON.stringify(file.columns)!==JSON.stringify(d.columns)||file.data.length>30000)throw Error();
  const b=E.build(s,file.data.map(values=>Object.fromEntries(file.columns.map((k,i)=>[k,values[i]]))));
  if(!b.valid.length||b.invalid.length||b.duplicates)throw Error();
  source=file.name;records=b.valid;
  set('status','ข้อมูลจริงจากคลังตัวอย่าง · '+source);
  if(s==='mma')set('basis','ตัวอย่างแสดงยอดรวมของผู้ชนะและผู้แพ้ในแต่ละยกต่อรายการ UFC ไม่ใช่รายนักชก รวมทุกน้ำหนัก เฉพาะยกที่มีอย่างน้อย 3 ไฟต์ ใช้ CSV เพื่อวิเคราะห์รายคน');
  set('origin',file.note+' · ');
  for(const [label,url]of [['ต้นทาง',file.url],['สัญญาอนุญาต',file.license]])if(/^https:\/\//.test(url)){
   const link=el($('origin'),'a',label);link.href=url;link.target='_blank';link.rel='noopener noreferrer';$('origin').append(' ');
  }
  setup(init);
 }catch{
  if(stamp!==version)return;
  blank();set('status','โหลดชุดข้อมูลไม่สำเร็จ กดชื่อกีฬาด้านล่างเพื่อลองใหม่');$('importPanel').open=true;
 }
}
$('file').onchange=async()=>{
 const request=++upload;
 clearPreview();set('feedback','');
 if(!$('file').files.length)return;
 try{
  const [f]=await window.ResearchImportCsv.read($('file').files,s);
  if(request!==upload)return;
  const missing=d.columns.filter(k=>!f.headers.includes(k));
  if(missing.length)throw Error('ขาดคอลัมน์ '+missing.join(', '));
  const b=E.build(s,f.rows);
  set('feedback','ผ่าน '+fmt(b.valid.length)+' จาก '+fmt(b.count)+' แถว · ซ้ำ '+fmt(b.duplicates)+' · ผิดพลาด '+fmt(b.invalid.length)+(b.invalid.length?' · '+b.invalid[0][1]:''));
  if(b.invalid.length){
   $('issues').hidden=false;
   $('issues').onclick=()=>save('issues',[['แถวข้อมูล','เหตุผล',...f.headers],...b.invalid.map(([line,why])=>[line,why,...f.headers.map(k=>f.rows[line-2][k])])]);
  }
  if(b.valid.length){
   preview=b.valid;$('apply').hidden=false;
   $('apply').onclick=()=>{
    version++;blank();local=true;set('basis',d.scope);records=preview;source='CSV · ในแท็บนี้';
    set('status','วิเคราะห์ไฟล์ของคุณ · ไม่ส่งไฟล์ขึ้นเซิร์ฟเวอร์');
    set('origin','นำข้อมูลในแท็บนี้ออกด้วยปุ่มล้างไฟล์หรือเปลี่ยนกีฬา');$('remove').hidden=false;
    $('apply').hidden=true;$('apply').onclick=null;preview=null;setup();
   };
  }
 }catch(err){if(upload===request)set('feedback',err.message)}
};
$('remove').onclick=()=>load(s);
$('template').onclick=()=>save('template',[d.columns]);
for(const k of controls)$(k).onchange=()=>{if(k==='where')choices();update()};
$('reset').onclick=()=>setup();
$('share').onclick=async()=>{
 if(local)return;
 try{await navigator.clipboard.writeText(location.href);set('share','คัดลอกแล้ว')}
 catch{prompt('คัดลอกลิงก์',location.href)}
};
options('sport',Object.entries(E.defs).map(([k,v])=>[k,v.name]),null,null);
$('sport').onchange=()=>load(val('sport'));
load(Object.hasOwn(E.defs,initial.sport)?initial.sport:'football',initial);
})();
