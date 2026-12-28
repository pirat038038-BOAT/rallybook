// Public aggregate counts and in-memory file imports are kept separate.
(function(root){
'use strict';
const $=id=>document.getElementById(id),set=(id,text)=>$(id).textContent=text;
const fmt=n=>n.toLocaleString('en-US');
const share=(k,n)=>n?fmt(k)+' · '+(100*k/n).toFixed(1)+'%':'—';
function items(id,choices){
 $(id).replaceChildren(...Object.entries(choices).map(([key,title])=>new Option(title,key)));
}
function anchor(host,url,title){
 const a=document.createElement('a');a.href=url;a.textContent=title;a.target='_blank';a.rel='noopener noreferrer';host.append(a);
 return a;
}
function tile(host,k,v){
 const cell=document.createElement('div'),label=document.createElement('span'),number=document.createElement('b');
 label.textContent=k;number.textContent=v;cell.append(label,number);host.append(cell);
}
function bind({sport,archive,table,init={},activate,remove,onToggle,signal}){
 const soccer=sport==='football',stats=root.ResearchImportStats;
 const files=$('arcFiles'),summary=$('arcPreview'),panel=$('archivePanel'),apply=$('arcApply');
 const cancel=$('arcCancel'),active=$('arcActive'),links=$('archiveLinks'),metric=$('arcMetric'),phase=$('arcPhase');
 let version=0,prepared=null,installed=null;
 function reset(){
  version++;prepared=null;files.value='';apply.disabled=true;cancel.hidden=true;summary.replaceChildren();
 }
 reset();active.hidden=true;
 const generic=!soccer&&sport!=='mma';
 $('supplement').hidden=false;
 $('staticArchive').hidden=generic;
 $('genericImport').hidden=!generic;
 panel.ontoggle=null;panel.open=false;
 if($('supplement').hidden||!stats){$('supplement').hidden=true;return}
 panel.ontoggle=()=>{if(!signal.aborted)onToggle()};
 if(generic){
  set('archiveTitle','นำเข้าผลและราคาจาก CSV');
  set('fileInstructions','รหัสกีฬาในไฟล์ · '+sport+' · ต้องตรงกับกีฬาที่เลือก');
  panel.open=init.archive==='1';
  $('templateCsv').onclick=()=>{
   const link=document.createElement('a');
   link.href=URL.createObjectURL(new Blob(['\ufeff',root.ResearchImportUniversal.headers.join(','),'\r\n'],{type:'text/csv;charset=utf-8'}));
   link.download='rallybook-'+sport+'-template.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
  };
 }else{
 set('archiveTitle',soccer?'สถิติ 12 ลีก · ดูผลและนำเข้า CSV':'วิธีจบไฟต์ UFC · สถิติรายปีและนำเข้า CSV');
 set('archiveHeading',soccer?'ผลและราคา Bet365 · ฤดูกาล 2025/26':'วิธีจบไฟต์ UFC แยกตามปี');
 set('archiveDescription',soccer?'12 ลีกยุโรปจาก Football-Data.co.uk · แยกจากทีมที่เลือกด้านล่าง':'เฉพาะไฟต์ที่จับคู่กับ ESPN ได้ · แยกจากสถิติรายบุคคลด้านล่าง');
 set('fileInstructions',soccer?'ดาวน์โหลด CSV จากชื่อแต่ละลีกในตาราง เลือกไฟล์ที่ต้องการพร้อมกันเพื่อเทียบทีมและวิเคราะห์ช่วงราคา รองรับ 12 ลีกนี้รวมหลายฤดูกาล':'เลือกไฟล์ ufc_event_details.csv และ ufc_fight_results.csv พร้อมกัน ระบบจะเลือกเฉพาะไฟต์ UFC ที่ยังขาดวิธีตัดสินและจับคู่ได้หนึ่งต่อหนึ่ง');
 set('arcWhat',soccer?'มุมมอง':'ตั้งแต่ปี ค.ศ.');set('arcHow',soccer?'ชุดราคา':'ถึงปี ค.ศ.');
 const scoreTypes={ft:'เต็มเวลา',h1:'ครึ่งแรก',h2:'ครึ่งหลัง'};
 const doubles={dc:'ft',dc1:'h1',dc2:'h2'};
 const options={...scoreTypes,dc:'Double Chance · เต็มเวลา',dc1:'Double Chance · ครึ่งแรก',dc2:'Double Chance · ครึ่งหลัง',home:'1X2 · เหย้า',draw:'1X2 · เสมอ',away:'1X2 · เยือน',over:'O/U · สูง 2.5',under:'O/U · ต่ำ 2.5',ahHome:'A/H · เหย้า',ahAway:'A/H · เยือน'};
 const years=Object.keys(stats.ufc).sort();
 const yearsMap=Object.fromEntries(years.map(y=>[y,y]));
 items('arcMetric',soccer?options:yearsMap);
 items('arcPhase',soccer?{archive:'ชุดแรกในไฟล์',archiveClose:'ราคาปิดตามคอลัมน์ C'}:yearsMap);
 if(!soccer)phase.value=years.at(-1);
 if(init.archive==='1'){
  for(const control of [metric,phase]){
   const selected=init[control.id];
   if([...control.options].some(o=>o.value===selected))control.value=selected;
  }
  if(!soccer&&phase.value<metric.value)phase.value=metric.value;
  panel.open=true;
 }
 links.replaceChildren();
 if(soccer){
  anchor(links,'https://www.football-data.co.uk/data.php','Football-Data.co.uk');
  anchor(links,'https://www.football-data.co.uk/notes.txt','คำอธิบายคอลัมน์');
 }else{
  for(const file of ['ufc_event_details','ufc_fight_results'])anchor(links,'https://raw.githubusercontent.com/Greco1899/scrape_ufc_stats/main/'+file+'.csv',file+'.csv');
  anchor(links,'https://github.com/Greco1899/scrape_ufc_stats','ที่มา Greco1899 · UFCStats');
 }
 function draw(){
  const key=metric.value,dc=soccer&&Object.hasOwn(doubles,key),price=soccer&&!dc&&!Object.hasOwn(scoreTypes,key);
  const label=metric.selectedOptions[0].textContent;
  const name=soccer?'2025/26 · '+label+(price?' · '+phase.selectedOptions[0].textContent:''):'UFC '+key+'–'+phase.value;
  const valid=!soccer?years.filter(y=>y>=key&&y<=phase.value).reverse():null;
  $('arcSecond').hidden=soccer&&!price;
  const entries=soccer?Object.entries(stats.football).map(([id,row])=>{
   let v=price?row[phase.value][key]:row[key];
   if(dc){
    const [n,h,d,a]=row[doubles[key]];
    v=[n,h+d,h+a,d+a];
   }
   return {id,title:row.name,v};
  }):
   valid.map(y=>({title:y,v:stats.ufc[y]}));
  const total=entries.reduce((a,e)=>a.map((v,i)=>v+e.v[i]),Array(dc?4:soccer?6:7).fill(0));
  const [n,a,b,c,d]=total,host=$('archiveFigures');host.replaceChildren();
  tile(host,soccer?'นัดที่ใช้':'ไฟต์ที่จับคู่ได้',fmt(n));
  if(dc){
   tile(host,'1X · เหย้าหรือเสมอ',share(a,n));tile(host,'12 · มีผู้ชนะ',share(b,n));tile(host,'X2 · เสมอหรือเยือน',share(c,n));
  }else if(soccer&&!price){
   tile(host,'เหย้าชนะ',share(a,n));tile(host,'เสมอ',share(b,n));tile(host,'เยือนชนะ',share(c,n));
  }else if(price){
   tile(host,'ได้เต็ม',share(a,n));tile(host,'คืนทุน',share(c,n));tile(host,'เสียเต็ม',share(total[5],n));
  }else{
   tile(host,'KO / TKO',share(a,n));tile(host,'ซับมิชชัน',share(b,n));tile(host,'ชนะคะแนน',share(c+d,n));
  }
  const heads=!soccer?['ปี ค.ศ.','ไฟต์','KO / TKO','ซับมิชชัน','เอกฉันท์','คะแนนอื่น','ตัดสิทธิ์','จบยกแรก']:
   dc?['ลีก · CSV','นัด','1X · เหย้าหรือเสมอ','12 · มีผู้ชนะ','X2 · เสมอหรือเยือน']:
   price?['ลีก · CSV','มีราคา','ได้เต็ม','ได้ครึ่ง','คืนทุน','เสียครึ่ง','เสียเต็ม']:
    ['ลีก · CSV','นัด','เหย้าชนะ','เสมอ','เยือนชนะ','ประตูเฉลี่ย','ยิงทั้งคู่'];
  const note=soccer?'กดชื่อลีกเพื่อดาวน์โหลด CSV · '+(dc?'คำนวณจากผลในช่วงที่เลือก แต่ละนัดเข้าได้สองเงื่อนไข จึงรวมได้ 200% · ไม่มีราคา Double Chance ในไฟล์':price?'นับเฉพาะนัดที่มีราคาครบทุกฝั่งและมีเส้นเมื่อจำเป็น ไม่มีเวลาบันทึก ชุดแรกในไฟล์อาจไม่ใช่ราคาเปิด':'สัดส่วนใช้จำนวนนัดของแต่ละลีก ประตูเฉลี่ยและยิงทั้งคู่คำนวณในช่วงที่เลือก'):
   'จาก '+fmt(stats.checked)+' แถวในชุดสรุปที่บันทึกไว้ ฐาน ESPN ล่าสุดอาจมีวิธีตัดสินเพิ่มและทำให้จำนวนที่นำเข้าได้เปลี่ยนไป · จับคู่ตามรายการ คู่ชก ผู้ชนะ ยกและวันตรงหรือวันถัดไปตามเขตเวลา ตัดคู่ซ้ำและไฟต์ที่มีวิธีตัดสินแล้ว จบยกแรกนับซ้อนกับวิธีชนะได้';
  set('archiveNote',note);
  const all=[{title:'รวม',v:total},...entries];
  table('archiveTable',heads,all,e=>{
   const title=e.id?anchor(document.createDocumentFragment(),'https://www.football-data.co.uk/mmz4281/2526/'+e.id+'.csv',e.title):e.title;
   return [title,fmt(e.v[0]),...e.v.slice(1).map((k,i)=>soccer&&!price&&i===3?(e.v[0]?(k/e.v[0]).toFixed(2):'—'):share(k,e.v[0]))];
  },14);
  $('archiveExport').onclick=()=>{
   const head=['ขอบเขต',...heads.slice(0,2),...heads.slice(2).flatMap((h,i)=>soccer&&!price&&i===3?[h]:[h,h+' (%)'])];
   const lines=all.map(e=>[name,e.title,e.v[0],...e.v.slice(1).flatMap((k,i)=>soccer&&!price&&i===3?[e.v[0]?(k/e.v[0]).toFixed(3):'']:[k,e.v[0]?(100*k/e.v[0]).toFixed(2):''])]);
   const body=[head,...lines].map(line=>line.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(',')).join('\r\n');
   const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(['\ufeff',body],{type:'text/csv;charset=utf-8'}));
   link.download='rallybook-'+sport+'-archive.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
  };
 }
 metric.onchange=()=>{if(!soccer&&phase.value<metric.value)phase.value=metric.value;draw();onToggle()};
 phase.onchange=()=>{if(!soccer&&metric.value>phase.value)metric.value=phase.value;draw();onToggle()};
 draw();
 }
 files.onchange=async()=>{
  const token=++version;
  prepared=null;apply.disabled=true;summary.replaceChildren();
  if(!files.files.length){reset();return}
  cancel.hidden=false;
  set('arcPreview','กำลังตรวจชื่อ สกอร์ และรายการซ้ำ…');
  try{
   const batch=await root.ResearchImportCsv.read(files.files,sport);
   if(token!==version||signal.aborted)return;
   const module=soccer?root.ResearchImportFootball:root.ResearchImportMma;
   const result=generic?root.ResearchImportUniversal.build(sport,batch):module.build(archive.rows,batch);
   const explain=document.createElement('b');
   explain.textContent='ใช้ได้ '+fmt(result.accepted??result.rows.length)+' จาก '+fmt(result.read)+' แถว · ข้าม '+fmt(result.rejected)+' แถว';
   summary.replaceChildren(explain);
   const grid=document.createElement('div');grid.className='arcTiles';
   for(const [label,k] of result.summary)tile(grid,label,fmt(k));
   summary.append(grid);
   if(!result.rows.length){summary.append('ไม่มีนัดที่ตรงเกณฑ์ โปรดตรวจไฟล์และหัวตาราง');return}
   prepared=result;apply.disabled=false;
   summary.append('เมื่อยืนยัน จะเปิดแหล่งแยกสำหรับไฟล์ชุดนี้'+(installed?'แทนชุดนำเข้าเดิม':'')+' โดยไม่แก้ฐานหลัก');
  }catch(e){
   if(token!==version||signal.aborted)return;
   set('arcPreview','ใช้ไฟล์นี้ไม่ได้ · '+e.message);
   files.value='';
  }
 };
 cancel.onclick=reset;
 apply.onclick=()=>{
  if(!prepared||signal.aborted)return;
  installed=prepared;reset();active.hidden=false;
  set('localStatus',installed.provider+' · '+fmt(installed.rows.length)+' นัด · ข้อมูลเฉพาะแท็บนี้');
  panel.open=false;
  activate(installed);
 };
 $('arcRemove').onclick=()=>{
  reset();installed=null;active.hidden=true;
  remove();
 };
 signal.addEventListener('abort',()=>{
  reset();installed=null;
  files.onchange=cancel.onclick=apply.onclick=$('arcRemove').onclick=panel.ontoggle=null;
 },{once:true});
}
root.ResearchImportPanel={bind};
})(window);
