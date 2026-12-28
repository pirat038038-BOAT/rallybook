(() => {
'use strict';
const L=window.ResearchLedger,P=window.ResearchPlayer,Csv=window.ResearchImportCsv;
const $=id=>document.getElementById(id),put=(id,v)=>$(id).textContent=v;
const value=id=>$(id).value;
const number=n=>n.toLocaleString('en-US'),share=(k,n)=>n?number(k)+' จาก '+number(n)+' · '+(k*100/n).toFixed(1)+'%':'—';
const decimal=n=>n==null?'—':String(+n.toFixed(5));
const marketNames={'1x2':'1X2',ml:'Moneyline',ah:'A/H',ou:'O/U',dc:'Double Chance'};
const phaseNames={open:'เปิด',archiveOpen:'เปิด',close:'ปิด',archiveClose:'ปิด',snapshot:'ระหว่างทาง',archiveSnapshot:'ไม่ระบุเวลา'};
const gradeNames={W:'ได้เต็ม',HW:'ได้ครึ่ง',P:'คืนทุน',HL:'เสียครึ่ง',L:'เสียเต็ม'};
const outNames={w:'A ชนะ',d:'เสมอ',l:'B ชนะ'};
const part=p=>({ft:'เต็มเวลา',h1:'ครึ่งแรก',h2:'ครึ่งหลัง',f5:'5 อินนิงแรก',l4:'อินนิง 6–9'})[p]||'ช่วง '+p.slice(1);
function create(parent,tag,text,cls){
 const el=document.createElement(tag);
 if(text!=null)el.textContent=text;
 if(cls)el.className=cls;
 parent.append(el);return el;
}
function options(id,list,first,keep=''){
 const all=list.map(([k,v])=>new Option(v,k));
 if(first)all.unshift(new Option(first,''));
 $(id).replaceChildren(...all);
 if([...$(id).options].some(o=>o.value===keep))$(id).value=keep;
}
function table(id,heads,list,cells,n=20){
 const host=$(id);
 host.replaceChildren();
 if(!list.length){create(host,'p','ไม่มีรายการตามเงื่อนไข','hint');return}
 const box=create(host,'div',null,'scroll'),grid=create(box,'table');
 const heading=grid.createTHead().insertRow();
 for(const h of heads)create(heading,'th',h);
 const body=grid.createTBody(),nav=create(host,'div',null,'pager');
 const prev=create(nav,'button','ย้อนกลับ'),status=create(nav,'span'),next=create(nav,'button','ถัดไป');
 let page=0;
 function show(){
  body.replaceChildren();
  for(const row of list.slice(n*page,n*(page+1))){
   const tr=body.insertRow();
   for(const item of cells(row)){
    const td=tr.insertCell();
    if(item instanceof Node)td.append(item);
    else td.textContent=item==null||item===''?'—':item;
   }
  }
  status.textContent=number(n*page+1)+'–'+number(Math.min(n*(page+1),list.length))+' จาก '+number(list.length);
  prev.disabled=!page;next.disabled=n*(page+1)>=list.length;
  nav.hidden=list.length<=n;
  box.scrollTop=0;
 }
 prev.onclick=()=>{page--;show()};
 next.onclick=()=>{page++;show()};
 show();
}
function save(name,header,records){
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([L.csv(header,records)],{type:'text/csv;charset=utf-8'}));
 a.download='rallybook-'+sport+'-'+name+'.csv';a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),1500);
}
const initial=new URLSearchParams(location.search).get('sport');
let sport=P.sports.includes(initial)?initial:'football';
let files=null,data=null,decisions=new Map(),historyStack=[],sample=false,request=0,busy=false;
const selects=['league','home','source','book','market','pick','period','unit','phase'];
const numeric=['min','max','lineMin','lineMax'];
function message(note,error=false){
 put('notice',note);$('notice').dataset.error=String(error);
}
function loading(active){
 busy=active;
 for(const id of ['sample','choose','sport'])$(id).disabled=active;
 $('clear').disabled=!files&&!active;
}
function clear(){
 request++;files=data=null;decisions.clear();historyStack=[];sample=false;
 $('workspace').hidden=true;
 for(const id of ['figures','review','references','badRows','series','games','metrics','quality','counts','results','grades','origin','badLabel','message'])$(id).replaceChildren();
 for(const id of ['search','from','to',...numeric])$(id).value='';
 for(const id of ['market','pick','book','league','source','period','unit'])$(id).replaceChildren();
 for(const id of ['getResult','getPeriod','getOdds','export','audit'])$(id).onclick=null;
 $('files').value='';
 loading(false);
 message('เลือกไฟล์ CSV หรือเปิดตัวอย่างจริงจากคลัง');
}
function setSport(){
 put('code',sport);
 const param='?sport='+sport;
 $('hub').href=$('brand').href='research-hub.html'+param;
 $('profiles').href='research-player.html'+param;
 $('coverage').href='research-coverage.html'+param;
 if(location.search!==param)history.replaceState(null,'',param);
}
options('sport',P.sports.map(s=>[s,P.profiles[s][0]]),null,sport);
setSport();
$('sport').onchange=()=>{clear();sport=value('sport');setSport()};
$('clear').onclick=clear;
$('choose').onclick=()=>$('files').click();
for(const [name,header] of Object.entries(L.fields)){
 $(name+'Template').onclick=()=>save(name+'-template',header,[]);
}
async function preview(){
 const response=await fetch('/api/data/'+L.samplePath(sport),{cache:'no-cache'});
 if(!response.ok)throw Error('เปิดคลังไม่ได้ กรุณาลองอีกครั้ง');
 const bytes=new Uint8Array(await response.arrayBuffer());
 const bytesOrStream=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes;
 return L.preview(await new Response(bytesOrStream).json(),sport);
}
async function load(fromSample){
 if(busy)return;
 loading(true);
 const ticket=++request;
 message(fromSample?'กำลังเปิดคลังของกีฬาที่เลือก…':'กำลังตรวจไฟล์ในแท็บนี้…');
 try{
  const next=fromSample?await preview():await Csv.read($('files').files,sport);
  if(request!==ticket)return;
  const candidate=L.build(sport,next);
  files=next;data=candidate;sample=fromSample;decisions=new Map();historyStack=[];
  $('errors').open=!!data.reviews.length;
  render(true);
 }catch(error){
  if(request===ticket)message(error.message+(files?' · ยังคงชุดเดิม':''),true);
 }finally{
  if(request===ticket){$('files').value='';loading(false)}
 }
}
$('files').onchange=()=>{if($('files').files.length)load(false)};
$('sample').onclick=()=>load(true);
function tile(id,title,value){
 const el=create($(id),'div');
 create(el,'small',title);create(el,'strong',value);
}
function review(){
 const box=$('review');
 box.replaceChildren();
 let offset=0;
 const more=document.createElement('button');
 more.className='ghost';more.textContent='ดูกรณีต่อไป';
 function append(){
  more.remove();
  for(const v of data.reviews.slice(offset,offset+20)){
   const t=v.options[0],label=create(box,'label',t.row.id+' · '+v.why,'issue');
   const sel=create(label,'select');
   sel.add(new Option('พักรายการที่ขัดแย้งไว้ก่อน',''));
   for(const rec of v.options){
    const x=rec.row;
    const text=rec.q?[x.book,x.market,x.period,x.phase,x.at,x.line,x.prices]:[x.date,x.startAt,x.league,x.a,x.b,x.scoreA,x.scoreB,x.outcome,x.round,x.method];
    sel.add(new Option('ไฟล์/ระเบียน '+rec.ref+' · '+x.id+' · '+x.source+' · '+text.filter(Boolean).join(' · '),rec.ref));
   }
   if(v.allowBoth)sel.add(new Option('ยืนยันว่าเป็นคนละนัดทั้งหมด','both'));
   sel.value=v.choice;
   sel.onchange=()=>{
    historyStack.push([v.code,decisions.get(v.code)]);
    decisions.set(v.code,sel.value);
    reconcile();
   };
  }
  offset+=20;
  if(offset<data.reviews.length)box.append(more);
 }
 more.onclick=append;append();
 $('undo').disabled=!historyStack.length;$('unpick').disabled=!decisions.size;
 put('badLabel','ต้องตรวจ '+number(data.bad.length)+' แถว · รอตัดสินใจ '+number(data.reviews.filter(v=>!v.choice).length)+' กลุ่ม');
 table('badRows',['รหัสกลาง','ไฟล์','ระเบียน','แหล่ง','เหตุผล'],data.bad,
  t=>[t.row.id,t.file,t.line,t.row.source,t.reason],10);
 $('audit').disabled=!data.bad.length;
 $('audit').onclick=()=>{
  const keys=[...new Set(Object.values(L.fields).flat())];
  save('audit',['file','record','type','reason',...keys],data.bad.map(t=>[t.file,t.line,t.type,t.reason,...keys.map(k=>t.row[k])]));
 };
 for(const [type,fields] of Object.entries(L.fields)){
  const rows=data.raw.filter(t=>!t.reason&&t.type===type);
  const button=$('get'+type[0].toUpperCase()+type.slice(1));
  button.disabled=!rows.length;
  button.onclick=()=>save(type,fields,rows.map(t=>fields.map(k=>t.row[k])));
 }
}
function reconcile(){data=L.build(sport,files,decisions);render(false)}
$('undo').onclick=()=>{
 const [code,old]=historyStack.pop();
 if(old===undefined)decisions.delete(code);else decisions.set(code,old);
 reconcile();
};
$('unpick').onclick=()=>{decisions.clear();historyStack=[];reconcile()};
function render(reset){
 $('workspace').hidden=false;
 put('origin',(sample?'ตัวอย่างผลจริงจากคลัง · ':'CSV ในแท็บนี้ · ')+P.profiles[sport][0]);
 message('ผ่าน '+number(data.accepted)+' จาก '+number(data.raw.length)+' แถว · แยกไว้ตรวจ '+number(data.bad.length)+' แถว · '+(sample?'ตัวอย่างสูงสุด 30 นัดจาก '+L.samplePath(sport):'ข้อมูลส่วนตัวยังคงอยู่ในแท็บนี้'));
 $('references').replaceChildren();
 $('credits').hidden=!sample;
 if(sample){
  create($('references'),'p','ตัวอย่างคัดจากคลังและปรับเป็นรูปแบบ CSV วันที่แข่งขันในตัวอย่างตรงกับเขตเวลาที่ระบุใน startAt เมื่อมีเวลาเริ่ม'+(files.generatedAt?' · รุ่น '+files.generatedAt:''));
  for(const src of files.sources||[]){
   const line=create($('references'),'p');
   if(typeof src.url==='string'&&(/^https:\/\//i.test(src.url)||src.url.startsWith('/api/data/'))){
    const a=create(line,'a',src.name||src.url);a.href=src.url;a.target='_blank';a.rel='noopener noreferrer';
   }else create(line,'b',src.name||'แหล่งที่มา');
   if(src.note)create(line,'span',' · '+src.note);
  }
 }
 $('figures').replaceChildren();
 for(const [label,n] of [
  ['แถวผลจากทุกแหล่ง',data.rows.reduce((a,e)=>a+e.evidence.length,0)],['นัดไม่ซ้ำ',data.rows.length],
  ['นัดมีรายช่วง',data.rows.filter(e=>e.r.periods.length).length],['นัดมีราคา',new Set(data.series.map(e=>e.r.id)).size],
  ['ชุดราคา',data.series.length],['คู่เปิด–ปิด',data.series.filter(e=>e.paired).length]
 ])tile('figures',label,number(n));
 put('quality','คู่เปิด–ปิดที่ระบุเวลาก่อนแข่ง '+number(data.series.filter(e=>e.paired&&e.verified).length)+' ชุด · คู่ย้อนหลังไม่มีเวลา '+number(data.series.filter(e=>e.paired&&!e.verified).length)+' ชุด');
 review();
 const pick=value('pick');
 function fill(id,values,describe=v=>v){
  const entries=[...new Set(values.filter(Boolean))].sort().map(v=>[v,describe(v)]);
  options(id,entries,'ทั้งหมด',reset?'':value(id));
 }
 fill('league',data.rows.map(e=>e.r.league));
 fill('book',data.series.map(e=>e.q.book));
 fill('market',data.series.map(e=>e.q.market),v=>marketNames[v]);
 fill('period',data.series.map(e=>e.q.period),part);
 fill('source',data.series.map(e=>e.source));
 fill('unit',data.series.map(e=>e.q.unit));
 if(reset)resetFilters();
 else{picks(pick);analyze()}
}
function picks(previous=''){
 const m=value('market');
 options('pick',m?L.labels[m].map((name,i)=>[i,name]):[[0,'ฝั่งแรก']],null,previous);
}
function resetFilters(){
 for(const id of ['search','from','to',...selects,...numeric])$(id).value='';
 $('verified').checked=$('paired').checked=false;
 picks();analyze();
}
$('reset').onclick=resetFilters;
for(const id of ['search','from','to','verified','paired',...selects,...numeric]){
 $(id).oninput=()=>{if(id==='market')picks();analyze()};
}
function timeline(item,i){
 const host=document.createElement('details');
 create(host,'summary',item.samples.length+' จุด · '+(item.verified?'ก่อนแข่ง':'ไม่มีเวลา'));
 for(const q of item.samples){
  const el=create(host,'div');
  create(el,'b',phaseNames[q.phase]+' · '+q.prices[i]);if(q.at)create(el,'small',q.at);
 }
 return host;
}
function analyze(){
 if(!data)return;
 const filters={paired:$('paired').checked,verified:$('verified').checked};
 for(const id of ['from','to','search',...selects])filters[id]=value(id);
 filters.pick=Number(filters.pick);
 for(const id of numeric)filters[id]=value(id)===''?null:$(id).valueAsNumber;
 const invalid=numeric.some(k=>!$(k).validity.valid)||[['min','max'],['lineMin','lineMax'],['from','to']].some(([a,b])=>value(a)&&value(b)&&filters[a]>filters[b]);
 $('output').hidden=invalid;
 put('message',invalid?'ตรวจช่วงวันที่ ราคา และเส้นอีกครั้ง ค่าเริ่มไม่ควรมากกว่าค่าสุดท้าย เส้นต้องเป็นขั้นละ 0.25':'');
 if(invalid)return;
 const a=L.study(data,filters);
 put('counts',number(a.list.length)+' ชุด จาก '+number(a.unique)+' นัด · เปิด–ปิดตรงกัน '+number(a.moved)+' ชุด จาก '+number(a.paired)+' นัด');
 $('metrics').replaceChildren();
 for(const [label,n] of [['ลดลง',a.down],['เท่ากัน',a.equal],['เพิ่มขึ้น',a.up]])tile('metrics',label,a.moved?number(n)+' · '+(100*n/a.moved).toFixed(1)+'%':'—');
 tile('metrics','เฉลี่ยราคาปิดลบราคาเปิด',decimal(a.avg));
 put('results','ผลการแข่งขัน · '+Object.keys(outNames).map(k=>outNames[k]+' '+share(a.results[k],a.known)).join('  /  '));
 put('grades','ผลตามราคาที่เลือก · '+Object.keys(gradeNames).map(k=>gradeNames[k]+' '+share(a.grades[k],a.graded)).join('  /  ')+' · ไม่ตัดสิน '+number(a.list.length-a.graded)+' ชุด');
 const heads=['คู่แข่งขัน','วันที่','แหล่ง','เจ้ามือ','ช่วง','ตลาด','หน่วย','เส้นของ A หรือสูงต่ำ','ฝั่ง','ราคาเปิด','ราคาปิด','ผลต่าง','ราคาที่เลือก','ผลแข่ง','ผลตามราคา'];
 function cells({item,i,price,diff,result,grade}){
  const {r,q}=item;
  return [r.a+' – '+r.b,r.date,item.source,q.book,part(q.period),marketNames[q.market],q.unit,q.line,L.labels[q.market][i],item.open?.prices[i],item.close?.prices[i],diff,price,outNames[result],gradeNames[grade]||'ไม่ตัดสิน'];
 }
 table('series',[...heads,'เส้นทางราคา'],a.list,v=>[...cells(v),timeline(v.item,v.i)]);
 $('export').disabled=!a.list.length;
 $('export').onclick=()=>save('markets',['รหัสนัด','กีฬา','รหัสแหล่งผล','ลีก','เวลาเริ่ม',...heads,'ช่วงราคาที่เลือก','เวลาเก็บราคา','มีเวลาเก็บก่อนแข่ง','เส้นทางราคา'],a.list.map(v=>{
  const {r,samples,verified}=v.item;
  return [r.id,sport,r.provider,r.league,r.start,...cells(v),phaseNames[v.sample.phase],v.sample.at,verified?'มี':'ไม่มี',samples.map(q=>[q.phase,q.at||'',q.prices[v.i]].join(' ')).join(' | ')];
 }));
 table('games',['รหัสกลาง','วันที่','ลีก','A','B','สกอร์','ผล','รายช่วง','แหล่งและรหัสต้นทาง'],a.events,
  ({r,evidence})=>[r.id,r.date,r.league,r.a,r.b,r.score?.join(' – '),outNames[r.outcome],r.periods.map(p=>p.join(':')).join(' | '),evidence.map(t=>t.row.source+(t.row.sourceId?' · '+t.row.sourceId:'')).join(' / ')]);
}
})();
