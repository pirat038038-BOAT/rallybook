(function(root){
'use strict';
const K=root.ResearchSpecificCore;
const labels={w:'ชนะ',d:'เสมอ',l:'แพ้'};
const fmt=n=>Number.isFinite(n)?n.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const rate=(n,d)=>d?fmt(n)+' · '+(100*n/d).toFixed(1)+'%':'—';
function add(p,t,txt,cls){
 const el=document.createElement(t);if(txt!=null)el.textContent=txt;
 if(cls)el.className=cls;p.append(el);return el;
}
function action(p,label,onclick){
 const b=add(p,'button',label,'ghost');b.type='button';b.onclick=onclick;return b;
}
let pack;
async function database(){
 const r=await fetch('/api/data/research-specific-evidence.json.gz?v=1',{cache:'no-cache'});
 if(!r.ok)throw Error('HTTP '+r.status);
 const bytes=new Uint8Array(await r.arrayBuffer());
 const payload=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes;
 const data=await new Response(payload).json();
 if(!data.football||!data.tennis)throw Error('ไม่พบชุดข้อมูลเสริม');
 return data;
}
function attribution(p,s){
 const a=s==='football';
 const line=add(p,'p',a?'นาทีประตูจาก martj42 · ใช้วันและชื่อทั้งสองทีมตรงกัน จำนวนประตูตรงสกอร์ครบทั้งคู่ นับเฉพาะข้อมูลใน 1–90 นาที รวม 0–0 ตามผลจบ · ':
 'สถิติเสิร์ฟ ATP ปี 2022 จาก serve-and-volley · จับคู่กับคลังตามชื่อย่อทั้งคู่ วันในกรอบรายการ พื้นสนาม และสกอร์ทุกเซต · แปลงเป็นผลรวมรายฝ่าย · ','hint');
 for(const [title,url]of a?[
  ['ทีมชาย CC0','https://github.com/martj42/international_results'],['ทีมหญิง Unlicense','https://github.com/martj42/womens-international-results']]:
  [['ต้นทาง','https://github.com/serve-and-volley/atp-world-tour-tennis-data'],['CC BY 4.0','https://creativecommons.org/licenses/by/4.0/']]){
  const b=add(line,'a',title);b.href=url;b.target='_blank';b.rel='noreferrer noopener';line.append(' ');
 }
}
function squad(host,c){
 const rugby=c.sport==='rugby',prefix=c.sport;
 const players=new Map();
 for(const e of c.series)for(const [id,name,...v]of e.r.players?.[+e.x.flip]||[]){
  if(v.length!==7||!id||!v.some(Number.isFinite)||v.some(x=>!Number.isFinite(x)&&!(rugby&&x==null)))continue;
  if(!players.has(id))players.set(id,{name,id,rows:[],total:v.map(()=>null),counts:v.map(()=>0)});
  const p=players.get(id);
  p.rows.push([e.r.date,e.other,...v,e.r.id]);v.forEach((val,i)=>{if(Number.isFinite(val)){p.total[i]=(p.total[i]??0)+val;p.counts[i]++}})
 }
 if(!players.size)return;
 const list=[...players.values()].sort((a,b)=>b.rows.length-a.rows.length||b.total[0]-a.total[0]);
 const h=add(host,'details');h.id=prefix+'Players';
 add(h,'summary',(rugby?'นักรักบี้รายคน · ':'ผู้ตีและผู้ขว้างของทีม · ')+fmt(list.length)+' คน');
 add(h,'p',rugby?'เฉพาะนัดที่ระบุรหัสได้ ใช้จำนวนนัดที่มีข้อมูลแต่ละค่าเป็นตัวหาร ขีดหมายถึงไม่มีข้อมูล':'เฉพาะลูกที่ระบุรหัสผู้เล่นได้ ไม่รวมซูเปอร์โอเวอร์ นับเฉพาะนัดที่มีสถิติตีหรือขว้าง','hint');
 const selector=add(add(h,'label','เลือกผู้เล่น'),'select');
 selector.id=prefix+'Person';
 for(const p of list)selector.append(new Option(p.name+' · '+p.rows.length+' นัด · '+p.id,p.id));
 if(players.has(c.options.squadId)){selector.value=c.options.squadId;h.open=true}
 const box=add(h,'div'),head=rugby?['วันที่','คู่แข่ง','ทรัย','แต้ม','แท็กเกิล','วิ่งพาบอล','ระยะ (เมตร)','ส่งให้ทำทรัย','พลาดแท็กเกิล','รหัสนัด']:['วันที่','คู่แข่ง','รัน','ลูกที่ตี','4 รัน','6 รัน','ลูกขว้างถูกกติกา','รันที่เสีย','วิกเก็ต','รหัสนัด'];
 const calc=(n,d)=>d?fmt(n/d):'—';
 function show(){
  const p=players.get(selector.value),v=p.total;
  box.replaceChildren();
  if(rugby){
   add(box,'p',p.name+' · มีข้อมูล '+fmt(p.rows.length)+' นัด');
   add(box,'div').id='rugbyTotals';
   c.table('rugbyTotals',['สถิติ','นัดที่มีข้อมูล','รวม','เฉลี่ยต่อนัด'],head.slice(2,-1).map((label,i)=>[label,fmt(p.counts[i]),fmt(v[i]),calc(v[i],p.counts[i])]),row=>row,7)
  }else add(box,'p',p.name+' · '+p.rows.length+' นัด · '+v[0]+' รันจาก '+v[1]+' ลูก · Strike rate '+calc(v[0]*100,v[1])+' · '+v[6]+' วิกเก็ต · รันเสียต่อหกลูก '+calc(6*v[5],v[4]));
  add(box,'div').id=prefix+'Proof';
  c.table(prefix+'Proof',head,p.rows,row=>row.map(x=>x??'—'),8);
  action(box,'CSV รายบุคคล',()=>c.csv(prefix+'-person',['รหัสผู้เล่น','ชื่อ',...head],p.rows.map(row=>[p.id,p.name,...row])));
 }
 selector.onchange=()=>{c.options.squadId=selector.value;show();c.sync()};show();
 action(h,'CSV ทั้งทีม',()=>c.csv(prefix+'-players',['รหัสผู้เล่น','ชื่อ','นัด',...head.slice(2,-1),...head.slice(2,-1).map(k=>'นัดที่มีข้อมูล '+k)],list.map(p=>[p.id,p.name,p.rows.length,...p.total,...p.counts])));
 c.report[prefix+'Players']=list.map(({id,name,total,counts,rows})=>({id,name,total,counts,games:rows.length,columns:head.slice(2,-1)}))
}

function display(host,c,db,warn){
 const {sport,table,csv}=c;
 const a=K.analyze(sport,c.data.selected,e=>c.context(e)?.extra,db);
 c.report.specific=a;
 host.replaceChildren();
 const h=add(host,'div',null,'row');
 add(h,'h3','รายละเอียดเฉพาะกีฬา · '+c.person.name);
 const columns=['ตัวชี้วัด','นัดที่ใช้','ตัวตั้ง','ตัวหาร','ค่า','หน่วย','ฐานคำนวณ'];
 action(h,'CSV ตัวชี้วัด',()=>csv('specific-metrics',columns,a.metrics.map(m=>[m.label,m.count,m.count?m.n:null,m.d,m.value,m.unit,m.note])));
 add(host,'p','ผลจบของ '+fmt(a.total)+' นัดที่ผ่านตัวกรองหลัก · ใช้ผลจบและช่วงของนัดเหล่านี้แม้เลือกวิเคราะห์บางช่วง · ขีดหมายถึงข้อมูลไม่พอหรือไม่มีเหตุการณ์เข้าเกณฑ์','hint');
 if(sport==='cricket'||sport==='rugby')squad(host,c);
 if(warn){
  const error=add(host,'div','ยังโหลดข้อมูลเสริมไม่ได้ แสดงเฉพาะข้อมูลที่ตรวจได้ · '+warn+' ','hint');
  action(error,'ลองใหม่',()=>render(host.parentElement,c));
 }
 if(db){
  add(host,'p','พบข้อมูลเสริมตรงเงื่อนไข '+fmt(a.supplemented)+' นัด'+(a.issues?' · มีข้อขัดแย้ง '+fmt(a.issues)+' นัด ดูในหลักฐาน':''));
  attribution(host,sport);
 }
 if(sport==='football')add(host,'p','นัดที่ทีมหนึ่งไม่เสียประตูระบุฝ่ายยิงก่อนได้จากสกอร์ ส่วนเกมที่ยิงได้ทั้งคู่ต้องทราบผู้ยิงลูกแรกหรือมีเวลาประตูที่แยกลำดับได้ เกมที่มีเวลารายประตูอาจเป็นเพียงบางรายการ','hint');
 if(sport==='tennis')add(host,'p','สกอร์ 7–6 ใช้บอกผลเซตเท่านั้น สถิติเอซ เกมเสิร์ฟ และเบรกต้องมีบันทึกรายการเหล่านั้น · ข้อมูลเพิ่มเติมมีในคลัง ATP 2022 หรือ Cito API บางนัด','hint');
 const observed=a.metrics.filter(m=>m.count),missing=a.metrics.filter(m=>!m.count);
 const chosen=add(host,'div');chosen.style.cssText='display:grid;grid-template-columns:minmax(0,1fr);gap:8px;min-width:0;margin:10px 0';
 const menu=add(chosen,'label','ตัวชี้วัดที่มีข้อมูล'),select=add(menu,'select');select.id='specificMetric';
 const spot=add(chosen,'div');spot.style.cssText='border-radius:10px;background:#edf6f1;padding:14px;overflow-wrap:anywhere';
 const chosenAction=add(chosen,'div',null,'actions');
 const proof=add(chosen,'div');proof.id='specificProof';
 const tableEl=add(host,'div');tableEl.id='specificTable';
 function view(index){
  const metric=observed[index];
  select.value=String(index);spot.replaceChildren();chosenAction.replaceChildren();
  const value=fmt(metric.value)+(metric.unit==='%'?'%':' '+metric.unit);
  add(spot,'b',metric.label+' · '+value).style.cssText='font-size:19px;color:#134943';
  add(spot,'div','ตัวตั้ง '+fmt(metric.n)+' / ตัวหาร '+fmt(metric.d)+' · '+fmt(metric.count)+' จาก '+fmt(a.total)+' นัด');
  if(metric.note)add(spot,'small',metric.note);
  const head=['วันที่','รายการ','คู่แข่ง','ผลจบ','สกอร์','ตัวตั้ง','ตัวหาร','ชุดเสริม','หมายเหตุ','รหัสนัด'];
  const lines=metric.rows.map(([i,n,d])=>{
   const r=a.proof[i];
   return [r.date,r.league,r.opponent,labels[r.result],r.score?.join('–'),n,d,r.supplemented?'มี':'',r.issue,r.id];
  });
  table(proof.id,head,lines,t=>t,5);
  action(chosenAction,'CSV รายการที่ใช้',()=>csv('specific-proof',['ตัวชี้วัด',...head],lines.map(l=>[metric.label,...l])));
 }
 if(observed.length){
  select.replaceChildren(...observed.map((m,i)=>new Option(m.label,i)));
  select.onchange=()=>view(Number(select.value));
  view(0);
  table(tableEl.id,columns,observed,m=>{
   const btn=action(document.createDocumentFragment(),m.label,()=>{
    view(observed.indexOf(m));chosen.scrollIntoView({block:'nearest'});
   });
   return [btn,fmt(m.count),fmt(m.n),fmt(m.d),fmt(m.value),m.unit,m.note||'—'];
  },10);
 }else{chosen.hidden=true;add(host,'p','ยังไม่มีค่าครบสำหรับตัวชี้วัดเฉพาะในเงื่อนไขนี้')}
 if(a.groups.length){
  add(host,'h3','ผลงานแยกตามเงื่อนไข');
  const field=add(host,'label','เลือกมิติที่มีข้อมูล'),g=add(field,'select');g.id='specificDimension';
  g.replaceChildren(...a.groups.map((v,i)=>new Option(v.label,i)));
  const box=add(host,'div');box.id='specificGroupTable';
  const act=add(host,'div',null,'actions');
  function show(){
   const group=a.groups[Number(g.value)];
   table(box.id,[group.label,'นัด','ชนะ','เสมอ','แพ้'],group.bins,r=>[r.title,r.n,rate(r.w,r.n),rate(r.d,r.n),rate(r.l,r.n)],10);
   act.replaceChildren();
   action(act,'CSV ผลแยกกลุ่ม',()=>csv('specific-groups',[group.label,'นัด','ชนะ','เสมอ','แพ้','ชนะ (%)','เสมอ (%)','แพ้ (%)'],group.bins.map(r=>[r.title,r.n,r.w,r.d,r.l,100*r.w/r.n,100*r.d/r.n,100*r.l/r.n])));
  }
  g.onchange=show;show();
 }
 const info=add(host,'details');
 add(info,'summary','ตัวชี้วัดที่ยังไม่มีฐาน '+missing.length+' รายการ และช่องข้อมูลเสริม');
 if(missing.length)add(info,'p',missing.map(m=>m.label).join(' · '),'hint');
 add(info,'p','เพิ่มคอลัมน์เหล่านี้ในแบบข้อมูลเสริมของโปรไฟล์จากมุมมองผู้แข่งขันที่เลือก ช่องว่างหมายถึงไม่ทราบ จำนวนศูนย์หมายถึงทราบว่าไม่มี');
 const columnsEl=add(info,'div');columnsEl.id='specificFields';
 table(columnsEl.id,['ช่องข้อมูล','ความหมาย'],Object.entries(K.fields(sport)),r=>r,30);
}
function render(host,c){
 host.replaceChildren();
 const shell=add(host,'div');shell.style.minWidth='0';
 const eligible=!c.privateMode&&!c.bank.local&&(c.sport==='football'&&c.bank.name.startsWith('martj42 · ')||
  c.sport==='tennis'&&c.bank.name==='dissfya · ATP'&&c.data.selected.some(e=>e.r.date.startsWith('2022-')));
 if(!eligible){display(shell,c,null);return}
 add(shell,'p','กำลังตรวจหลักฐานรายนัด…','hint');
 pack??=database().catch(err=>{pack=null;throw err});
 const current=()=>shell.isConnected&&shell.parentNode===host;
 return pack.then(db=>{if(current())display(shell,c,db)},err=>{if(current())display(shell,c,null,err.message)});
}
root.ResearchSpecific={render};
})(globalThis);
