(function(root){
'use strict';
const A=root.ResearchStudyCore,P=root.ResearchPlayer,W=root.ResearchWatch;
const $=id=>document.getElementById(id),text=(id,x)=>$(id).textContent=x;
const fmt=n=>Number.isFinite(n)?n.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const pct=n=>Number.isFinite(n)?n.toFixed(1)+'%':'—';
const rate=(n,d)=>d?fmt(n)+' · '+pct(100*n/d):'—';
const results={w:'ชนะ',d:'เสมอ',l:'แพ้'};
const stamp=()=>root.ResearchArchiveVersion||root.ResearchArchiveDate;
const plain=(node,t,v,cls='')=>{const child=document.createElement(t);child.textContent=v;child.className=cls;node.append(child);return child};
const tabs=['form','factors','validate','watch'];
const input=new URLSearchParams(location.search);
let tab=tabs.includes(input.get('study'))?input.get('study'):'form';
let mode=input.get('ab')||'recent',size=Number(input.get('window'))||10;
if(!A.windows.includes(size))size=10;
let pin=null,ctx=null,model=null,detail=null,comparison=null,version=input.get('revision')||'';
const keys=['period','unit','last','from','to','yearEnd','role','opponent','metric','cut','priced','odds',...P.tags];
function parsePin(params,bank){
 try{
  if(!params||params.length>6000)return null;
  const item=JSON.parse(params);
  if(!bank.players.has(item.id)||typeof item.label!=='string'||!item.q||typeof item.q!=='object')return null;
  const q=Object.fromEntries(Object.entries(item.q).filter(([k])=>keys.includes(k)));
  if(Object.entries(q).some(([k,v])=>k!=='odds'&&v!=null&&!['string','boolean','number'].includes(typeof v)))return null;
  if(q.surface&&typeof q.surface!=='string'||q.period&&!/^(ft|h[12]|p[1-9]\d?|f5|l4)$/.test(q.period))return null;
  if(q.odds){
   const o=q.odds;
   if(!['1x2','ah','ou','ml','dc'].includes(o.market)||!Number.isInteger(o.index)||o.index<0||o.index>2)return null;
   if(['unit','phase','book','role'].some(k=>o[k]!=null&&typeof o[k]!=='string'))return null;
   if(['minPrice','maxPrice','lineMin','lineMax'].some(k=>o[k]!=null&&!Number.isFinite(o[k])))return null;
  }
  return {id:item.id,label:item.label.slice(0,500),q};
 }catch{return null}
}
function describeScope(){
 const c=ctx;
 return [c.person.name,c.period,...c.labels].filter(Boolean).join(' · ');
}
function params(q){
 if(!ctx||ctx.bank.local)return;
 q.set('study',tab);
 q.set('ab',mode);q.set('window',size);
 if(pin)q.set('pin',JSON.stringify(pin));
 if(version)q.set('revision',version);
}
function syncLinks(q,local){
 const sport=q.get('sport'),hub=new URLSearchParams({sport});
 if(!local)hub.set('resume',q.toString());
 for(const a of [$('hub'),$('homeLab'),document.querySelector('.brand')])a.href='research-hub.html?'+hub;
 $('eventLab').href='research-events.html?sport='+sport;
 $('quoteLab').href='research-ledger.html?sport='+sport;
}
function activate(id){
 tab=id;
 for(const t of tabs)$('study-'+t).hidden=tab!==t;
 for(const b of $('studyTabs').children)b.setAttribute('aria-pressed',String(b.dataset.study===tab));
 if(tab==='form')drawComparison();
 if(tab==='factors')factors();
 if(tab==='validate')validation();
 if(tab==='watch')watch();
}
function render(c){
 if(!ctx&&!c.bank.local)pin=parsePin(input.get('pin'),c.bank);
 if(ctx&&ctx.bank!==c.bank){pin=null;version=''}
 ctx=c;detail=null;model=null;comparison=null;
 const {bank,data,stats,person,q}=c;
 const scope=A.describe(data.selected);
 c.scope=scope;
 text('flowCounts','ผลในโปรไฟล์ '+fmt(person.rows.length)+' · เข้าเกณฑ์ช่วงและสนาม '+fmt(data.eligible)+' · ตรงราคา '+fmt(data.priced||0)+' · ใช้ '+fmt(scope.n)+' · ตัดสินผลตามราคาได้ '+fmt(scope.graded));
 const modes={recent:'ล่าสุดกับก่อนหน้า'};
 if(person.rows.some(r=>r.home==='a'||r.home==='b'))modes.venue='เหย้ากับเยือน';
 if(c.sport==='chess')modes.color='ขาวกับดำ';
 if(['football','futsal','handball','rugby','basketball','americanfootball'].includes(c.sport)&&person.rows.some(r=>r.periods?.length))modes.halves='ครึ่งแรกกับครึ่งหลัง';
 if(pin)modes.pin='ชุดที่ตรึงกับปัจจุบัน';
 if(!Object.hasOwn(modes,mode))mode='recent';
 $('splitMode').replaceChildren(...Object.entries(modes).map(([k,t])=>new Option(t,k)));
 $('splitMode').value=mode;
 $('windowSize').value=size;
 $('clearSample').hidden=!pin;
 $('watchForm').hidden=bank.local;
 const alerts=bank.local?[]:W.list().filter(v=>v.params===c.filter&&A.evaluate(v,scope));
 text('watchHit',[version&&version!==stamp()?'ชุดข้อมูลเปลี่ยนจาก '+version+' เป็น '+stamp()+' · คำนวณใหม่จากรุ่นปัจจุบัน':'',...alerts.map(x=>W.message(x,true))].filter(Boolean).join(' / '));
 activate(tab);
}
function side(t,title){
 const card=plain($('splitResults'),'div','','rb-side');
 plain(card,'b',title);
 if(!t.n){plain(card,'p','ไม่มีนัดตรงเงื่อนไข');return}
 plain(card,'small',t.dates.join(' ถึง '));
 plain(card,'strong',pct(t.rate));
 plain(card,'small','ชนะจาก '+fmt(t.n)+' นัด');
 const strip=plain(card,'div','','rb-strip');
 const row=(label,v)=>{const line=plain(card,'div','','rb-row');plain(line,'span',label);plain(line,'b',v)};
 for(const [k,v] of Object.entries(results)){
  plain(strip,'i','').style.width=100*t[k]/t.n+'%';
  row(v,rate(t[k],t.n));
 }
 if(t.points){
  row('ทำได้เฉลี่ย',fmt(t.avg));row('เสียเฉลี่ย',fmt(t.conceded));row('รวมเฉลี่ย',fmt(t.total));
  row('SD ผลต่าง',fmt(t.volatility));plain(card,'small','มีคะแนน '+fmt(t.points)+' นัด');
 }
 if(t.prices)row('ราคาเฉลี่ย',fmt(t.price));
 plain(card,'p','ช่วงชนะ 95% · '+t.interval.map(pct).join(' – '),'hint');
}
function drawComparison(){
 const {person,bank,sport,q,data,csv,table}=ctx;
 $('sizeWrap').hidden=mode!=='recent';
 const saved=pin&&P.study(bank.players.get(pin.id),sport,pin.q).selected;
 const r=A.compare(mode,person,sport,q,data,size,saved);
 const labels={recent:['ล่าสุด '+size+' นัด','ก่อนหน้า '+size+' นัด'],venue:['เหย้า','เยือน'],color:['หมากขาว','หมากดำ'],halves:['ครึ่งแรก','ครึ่งหลัง'],pin:['A · '+(pin?.label||''),'B · '+describeScope()]}[mode];
 comparison={mode,labels,first:r.a,second:r.b,overlap:r.overlap};
 const incompatible=mode==='pin'&&((pin.q.period||'ft')!==q.period||(pin.q.unit||'')!==(q.unit||''));
 const note={recent:'ใช้ขนาดช่วงด้านบนแทนจำนวนย้อนหลังหลัก ยังคงตัวกรองอื่น',venue:'ใช้เหย้าและเยือนแทนตัวกรองสนามเดิม นับย้อนหลังแยกฝั่ง',color:'นับย้อนหลังแยกฝั่งตามสีหมาก',halves:'จากชุดที่เลือก นับเฉพาะนัดที่มีสกอร์ครบทั้งสองครึ่ง',pin:'เปลี่ยนตัวกรองหรือผู้แข่งขันในแหล่งเดิมเพื่อกำหนด B เปลี่ยนแหล่งแล้วจะล้างชุด A'}[mode];
 text('splitHint',note+' · '+(incompatible?'ช่วงหรือหน่วยต่างกัน งดเทียบส่วนต่าง':ctx.unit||ctx.period)+' · SD ต่ำหมายถึงผลต่างคะแนนกระจายน้อย');
 $('splitResults').replaceChildren();
 side(r.a,labels[0]);side(r.b,labels[1]);
 const diff=incompatible||r.difference==null?'ยังเปรียบเทียบไม่ได้':'อัตราชนะชุดแรก ลบ ชุดที่สอง '+(r.difference>0?'+':'')+fmt(r.difference)+' จุดเปอร์เซ็นต์';
 text('splitNoteAB',diff+' · นัดร่วม '+fmt(r.overlap)+' · ช่วงความเชื่อมั่น Wilson ของแต่ละชุด'+(Math.min(r.a.n,r.b.n)<10?' · ตัวอย่างน้อย ควรขยายช่วง':''));
 const rows=[...r.A.map(e=>['A',e]),...r.B.map(e=>['B',e])];
 const evidence=([k,e])=>[k,e.r.date,e.r.league,e.other,results[e.result],e.measure?.join(' – '),e.quote?.price,e.r.id];
 const header=['ชุด','วันที่','รายการ','คู่แข่ง','ผล','คะแนน','ราคา','รหัสนัด'];
 table('splitMatches',header,rows,evidence,10);
 $('proofCsv').onclick=()=>csv('comparison-games',header,rows.map(evidence));
 $('splitCsv').onclick=()=>csv('comparison',['ชุด','นัด','ชนะ','เสมอ','แพ้','ชนะ (%)','เสมอ (%)','แพ้ (%)','ช่วง 95% ล่าง','ช่วง 95% บน','ฐานคะแนน','เฉลี่ยได้','เฉลี่ยเสีย','SD ผลต่าง','นัดร่วม','รุ่น'],
 [r.a,r.b].map((t,i)=>[labels[i],t.n,t.w,t.d,t.l,t.rate,t.n?100*t.d/t.n:null,t.n?100*t.l/t.n:null,...(t.interval||[null,null]),t.points,t.avg,t.conceded,t.volatility,r.overlap,bank.local?'CSV':stamp()]));
}

function factors(){
 const {person,bank,sport,data,table,csv}=ctx;
 detail??=A.context(person,bank,sport,data.selected);
 const draw=(id,title,names,stats)=>table(id,[title,'นัด','ชนะ','เสมอ','แพ้'],stats.map((t,i)=>[names[i],t]),([label,t])=>[label,fmt(t.n),rate(t.w,t.n),rate(t.d,t.n),rate(t.l,t.n)]);
 draw('restTable','วันห่าง',['1–2 วัน','3–6 วัน','7 วันขึ้นไป','ไม่ทราบ'],detail.rest);
 draw('oppTable','คู่แข่งชนะ',['ต่ำกว่า 40%','40 ถึงต่ำกว่า 60%','60% ขึ้นไป','ทราบไม่ถึง 5 นัด'],detail.strength);
 $('comePanel').hidden=!detail.first;
 if(detail.first){
  text('comeText','ใช้ผลเมื่อจบเกมของนัดในตัวอย่างที่ทราบสกอร์'+({h1:'ครึ่งแรก',p1:'ช่วงแรก',f5:'ห้าอินนิงแรก'})[detail.first]+' · ไม่นับกรณีเสมอในช่วงแรก');
  draw('comeTable','สถานะก่อนจบ',['ตามหลัง','นำอยู่'],[detail.recovery,detail.hold]);
 }
 $('factorsCsv').onclick=()=>csv('factors',['วันที่','รหัส','คู่แข่ง','วันห่าง','คู่แข่งชนะ (%)','ผลช่วงแรก','จบเกม'],
  detail.evidence.map(r=>[r.date,r.id,r.opponent,r.gap,r.ratio==null?'':r.ratio*100,results[r.first],results[r.final]]));
}
function validation(){
 const {table,csv,q,data}=ctx;
 const stop=q.priced||q.method||q.round&&P.fights.includes(ctx.sport);
 model??=A.validate(stop?[]:data.selected);
 const m=model;
 text('walkText',stop?'ล้างเงื่อนไขราคาที่บังคับ วิธีชนะ หรือยกจบก่อนทดสอบ เพื่อป้องกันการใช้ข้อมูลหลังการแข่งขัน':
  m.records.length?'ทดสอบ '+fmt(m.records.length)+' นัด · Brier score '+m.loss.toFixed(4)+' · ฐานสะสม '+m.control.toFixed(4)+(m.change!==null?' · ค่าคลาดเคลื่อน 10 นัดล่าสุดลบ 10 นัดก่อน '+m.change.toFixed(4):''):'มีข้อมูลไม่พอ เลือกย้อนหลังทั้งหมดและขยายช่วงให้มีวันทดสอบหลัง 20 นัดแรก');
 $('walkCsv').disabled=!m.records.length;
 table('walkBins',['ช่วงโอกาสชนะ','นัด','เฉลี่ยจากโมเดล','ชนะจริง'],m.calibration.filter(b=>b.n),b=>[b.range,fmt(b.n),pct(b.expected),pct(b.observed)]);
 $('walkCsv').onclick=()=>csv('validation',['วันที่','รหัส','คู่แข่ง','จำนวนก่อนวันแข่ง','ผลชนะ','โอกาสชนะ','ฐาน','คลาดเคลื่อนกำลังสอง','ฐานคลาดเคลื่อน'],m.records.map(r=>[r.date,r.id,r.opponent,r.n,r.actual,r.prediction,r.baseline,r.error,r.control]));
}
function watch(){
 const {bank,scope}=ctx;
 text('watchState',bank.local?'ปิดการบันทึกเงื่อนไขจากไฟล์ส่วนตัว ดาวน์โหลดรายงานได้ในเครื่อง':'ใช้ตัวกรองหลัก '+fmt(scope.n)+' นัด · ชนะ '+pct(scope.rate)+' · มีราคา '+fmt(scope.prices)+' นัด');
 text('studyVersion',bank.local?'ข้อมูลไฟล์ในเครื่อง':'รุ่นคลัง '+stamp()+' · สูตรการคำนวณ 1');
}
$('watchSave').onclick=()=>{
 if(ctx.bank.local)return;
 const metric=$('watchMetric').value,limit=$('watchLimit').valueAsNumber,direction=$('watchDirection').value;
 if(!Number.isFinite(limit)||limit<0||metric==='wins'&&limit>100||['n','prices'].includes(metric)&&!Number.isInteger(limit)){
  text('watchState','กรุณาตรวจค่าเกณฑ์ จำนวนต้องเป็นจำนวนเต็ม และร้อยละไม่เกิน 100');return
 }
 const rule={metric,direction,limit,params:ctx.filter,query:ctx.q,id:ctx.filter+'|'+metric,dataset:stamp(),
  label:[ctx.person.name,ctx.bank.name,$('watchMetric').selectedOptions[0].textContent,$('watchDirection').selectedOptions[0].textContent,limit].join(' ')};
 const hit=A.evaluate(rule,ctx.scope);
 rule.last=hit;
 try{W.save(rule);text('watchState','บันทึกแล้ว · '+W.message(rule,hit))}
 catch(e){text('watchState','บันทึกไม่ได้ · '+e.message)}
};
$('exportStudy').onclick=()=>{
 const {bank,filter,scope,person,sport,data,q}=ctx;
 if(!comparison)drawComparison();
 if(!detail)factors();
 if(!model)validation();
 const row=e=>({id:e.r.id,date:e.r.date,competition:e.r.league,opponent:e.other,score:e.measure,result:e.result,quote:e.quote||null});
 const compared=A.compare(mode,person,sport,q,data,size,pin&&P.study(bank.players.get(pin.id),sport,pin.q).selected);
 const pack={schema:'rallybook-study-v1',sport,actor:person.name,source:bank.name,created:new Date().toISOString(),
  version:bank.local?'CSV':stamp(),profile:bank.local?'':location.href,filter:bank.local?null:filter,query:q,summary:scope,
  comparison:{...comparison,size,pin,rowsA:compared.A.map(row),rowsB:compared.B.map(row)},
  model,modelNotes:$('walkText').textContent,factors:detail,rows:data.selected.map(row)};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(pack,null,2)],{type:'application/json'}));
 a.download='rallybook-'+sport+'-study.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
for(const b of $('studyTabs').children)b.onclick=()=>{activate(b.dataset.study);ctx.sync()};
$('windowSize').replaceChildren(...A.windows.map(n=>new Option(n+' นัด',n)));
$('windowSize').onchange=()=>{size=+$('windowSize').value;drawComparison();ctx.sync()};
$('splitMode').onchange=()=>{mode=$('splitMode').value;drawComparison();ctx.sync()};
$('pinSample').onclick=()=>{
 pin={id:ctx.person.id,label:describeScope(),q:ctx.q};mode='pin';render(ctx);ctx.sync();
};
$('clearSample').onclick=()=>{pin=null;mode='recent';render(ctx);ctx.sync()};
root.ResearchStudy={render,params,syncLinks};
})(globalThis);
