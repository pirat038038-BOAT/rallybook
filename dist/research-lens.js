(function(root){
'use strict';
const L=root.ResearchLensCore,A=root.ResearchStudyCore,P=root.ResearchPlayer,F=root.ResearchSpecificCore,R=root.ResearchPrematch;
const $=id=>document.getElementById('lx'+id);
const add=(host,tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;host.append(n);return n};
const btn=(h,label,fn,cls='ghost')=>{const b=add(h,'button',label,cls);b.type='button';b.onclick=fn;return b};
const hint=(h,t)=>add(h,'p',t,'hint');
const fmt=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:2}):'—';
const pct=v=>Number.isFinite(v)?v.toFixed(1)+'%':'—';
const rate=(k,n)=>n?fmt(k)+' · '+pct(100*k/n):'—';
const diff=(a,b)=>a==null||b==null?'—':(a>b?'+':'')+fmt(a-b)+' จุดเปอร์เซ็นต์';
const views={smart:'จุดแข็งและจุดอ่อน',form:'แนวโน้มฟอร์ม',common:'คู่แข่งร่วม',strength:'ระดับคู่แข่ง',matrix:'ตารางสี',competition:'ลีกและรายการ',momentum:'ผลต่อเนื่อง',fatigue:'วันพักและภาระ',odds:'เจาะราคา',consistency:'ความสม่ำเสมอ',scenario:'ตั้งเงื่อนไข',report:'รายงานและทดสอบ',specific:'สถิติเฉพาะกีฬา'};
const describe={rank:'อันดับคู่แข่ง',gap:'ห่างจากนัดก่อน (วัน)',recent:'แข่งใน 7 วันก่อน (นัด)',strength:'คู่แข่งชนะก่อนพบ (%)',km:'เดินทางก่อนแข่ง (กม.)',minutes:'เวลาแข่ง 7 วันก่อน (นาที)',elo:'Elo คู่แข่ง',sets:'จำนวนช่วงที่เล่น 7 วันก่อน',streak:'ผลแบบเดิมติดต่อกัน (นัด)'};
const detail={tableHalf:'อันดับในลีกก่อนแข่ง',prevDay:'วันแข่งนัดก่อน',prevWeek:'ช่วงสัปดาห์นัดก่อน',prev:'ผลจบนัดก่อน',prevLeague:'รายการนัดก่อน',prevType:'ประเภทนัดก่อน',switchLeague:'เปลี่ยนรายการ',relative:'ระดับเทียบกัน',using:'ฐานวัดระดับ',first:'ผลช่วงแรกของนัดนี้',indoor:'สถานที่',hand:'มือถนัด',oppHand:'มือคู่แข่ง',style:'สไตล์',oppStyle:'สไตล์คู่แข่ง',venue:'สนาม',competitionType:'ประเภทรายการ',move:'ราคาเปิดถึงปิด',rankEvidence:'ที่มาอันดับ'};
const choices={prevDay:['mon','tue','wed','thu','fri','sat','sun'],relative:['strong','even','weak'],using:['rank','elo','form'],prev:['w','d','l'],first:['w','d','l'],switchLeague:['same','other'],move:['down','flat','up'],rankEvidence:['any','weekly','estimated','source','csv'],...L.categories};
function fieldName(key){return detail[key]||describe[key.replace(/(Min|Max)$/,'')]+(key.endsWith('Min')?' ตั้งแต่':' ถึง')}
const display=(k,v)=>k==='rankEvidence'?({any:'ต้องมีอันดับ',weekly:'ประกาศก่อนวันแข่ง',estimated:'ประมาณการจากผลลีก',source:'ตามบันทึกการแข่งขัน',csv:'CSV'})[v]||v:L.label(v);
const extras=new Set([...Object.keys(L.filters),...L.exact]);
const isOption=k=>/^co[A-Z][A-Za-z0-9]{0,24}$/.test(k)||['axisX','axisY','heat','group','windowN','floor','rankBy','variation','priceBy','momentBy','loadBy','compareBy','squadId'].includes(k);
const savedKey='rallybook.profile.saved.v1';
let ctx,origin,view='smart',visible=false,options=Object.create(null),filters={},uploaded=new Map(),preview=null,badInput='',fileRun=0,initial=true;
const version=()=>root.ResearchArchiveVersion||root.ResearchArchiveDate;
function privateMode(){return !!ctx?.bank.local||uploaded.size>0}
function saveBlob(filename,data,type){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type}));a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function rawCSV(name,rows){
 const encode=x=>'"'+L.safeCell(x).replaceAll('"','""')+'"';
 saveBlob('rallybook-'+ctx.sport+'-'+name+'.csv','\uFEFF'+rows.map(r=>r.map(encode).join(',')).join('\r\n'),'text/csv;charset=utf-8')
}
function bookmarks(){
 try{return JSON.parse(localStorage.getItem(savedKey)||'[]').filter(x=>typeof x?.label==='string'&&typeof x?.query==='string'&&typeof x?.id==='string').slice(0,40)}catch{return []}
}
function showFav(){
 const h=$('Saved');h.replaceChildren();const all=bookmarks();
 const items=all.filter(a=>new URLSearchParams(a.query).get('sport')===ctx.sport);
 h.hidden=!items.length;
 if(items.length)add(h,'b','โปรไฟล์ที่บันทึก');
 for(const item of items){
  const line=add(h,'div',null,'lx-fav');
  const a=add(line,'a',item.label);a.href='research-player.html?'+new URLSearchParams(item.query);
  const remove=btn(line,'ลบ',()=>{
   try{localStorage.setItem(savedKey,JSON.stringify(bookmarks().filter(v=>v.id!==item.id)));showFav()}
   catch{$('Message').textContent='ลบรายการไม่ได้'}
  });remove.setAttribute('aria-label','ลบ '+item.label);
 }
 $('Fav').disabled=privateMode()||!!ctx.error||!!badInput;
}
$('Fav').onclick=()=>{
 if(privateMode())return;
 visible=true;ctx.sync();
 const p=new URLSearchParams(location.search);
 p.delete('revision');p.delete('lxRev');const id=p.toString();
 p.set('lxRev',version());
 const label=ctx.person.name+' · '+views[view]+' · '+fmt(ctx.stats.n)+' นัด';
 const all=[{label,id,query:p.toString()},...bookmarks().filter(x=>x.id!==id)];
 if(all.length>40){$('Message').textContent='เต็ม 40 รายการ ลบรายการเก่าก่อน';return}
 try{localStorage.setItem(savedKey,JSON.stringify(all));showFav();$('Message').textContent='บันทึกเงื่อนไขในเครื่องนี้แล้ว · เปิดซ้ำเพื่อคำนวณจากรุ่นล่าสุด'}
 catch{$('Message').textContent='เบราว์เซอร์ไม่อนุญาตให้บันทึก'}
};
function params(q){
 if(!visible||privateMode())return;
 q.set('lens',view);
 for(const [k,v] of Object.entries(filters))q.set('lx_'+k,v);
 for(const [k,v] of Object.entries(options))if(isOption(k)&&v!=null&&v!=='')q.set('lx_'+k,v);
 q.set('lxRev',version())
}
function init(){
 const query=new URLSearchParams(location.search),v=query.get('lens'),raw={};
 if(Object.hasOwn(views,v)){view=v;visible=true}
 for(const [name,value]of query)if(name.startsWith('lx_')){
  const k=name.slice(3);if(extras.has(k))raw[k]=value;
  if(isOption(k)&&value.length<=600)options[k]=value
 }
 try{filters=L.sanitize(raw)}catch(e){badInput=e.message}
}
function select(h,label,key,entries,def){
 const box=add(h,'label',label),x=add(box,'select');x.id='lx-'+key;
 for(const [value,title]of entries)x.append(new Option(title,value));
 const v=String(options[key]??def);
 if([...x.options].some(e=>e.value===v))x.value=v;
 options[key]=x.value;
 x.onchange=()=>{options[key]=x.value;go(view,false)};
 return x.value
}
function titleLine(h,label,value){const box=add(h,'div',null,'lx-stat');add(box,'small',label);add(box,'strong',value);return box}
function clear(){filters={};options=Object.create(null);badInput='';preview=null}
function removeFile(){
 fileRun++;uploaded=new Map();preview=null;$('Upload').value='';$('ApplyFile').disabled=true;
 $('Errors').onclick=null;$('Errors').hidden=$('ClearFile').hidden=true;$('Audit').textContent='';
}
function render(c){
 if(initial){if(!c.bank.local)init();initial=false}
 if(origin&&(origin.person!==c.person||origin.bank!==c.bank)){
  const changed=origin.sport!==c.sport;clear();removeFile();
  if(changed){view='smart';visible=false}
 }
 origin=c;rebuild()
}
function rebuild(){
 const {person,bank,sport,q,prematch}=origin;
 const getFor=p=>L.timeline(p,bank,sport,e=>R.lookup(prematch,e,sport,bank),p===person?uploaded:undefined);
 const context=getFor(person);
 const recompute=(p,query)=>L.apply(P.study(p,sport,query),query,filters,p===person?context:getFor(p),sport);
 const data=L.apply(origin.data,q,filters,context,sport);
 if(badInput){data.all=[];data.selected=[]}
 const series=data.selected;
 const normal=P.study(person,sport,{discipline:q.discipline,gender:q.gender,year:q.year,yearEnd:q.yearEnd,season:q.season,from:q.from,to:q.to,period:q.period,unit:q.unit,metric:q.metric,cut:q.cut});
 ctx={...origin,data,stats:A.describe(series),normal:A.describe(normal.all),context,recompute,options,filters,report:{},series};
 ctx.bin=(e,k)=>L.bucket(e,k,context,sport,q);
 ctx.group=(k,items=series)=>L.groups(items,e=>ctx.bin(e,k));
 ctx.view=view;ctx.evidence=evidence;ctx.privateMode=privateMode();
 const share=document.getElementById('share');
 share.disabled=ctx.privateMode;share.textContent=ctx.privateMode?'ข้อมูลเฉพาะเครื่อง':'คัดลอกลิงก์';
 const changed=new URLSearchParams(location.search).get('lxRev');
 $('Actor').textContent=person.name+' · '+origin.period;
 $('Message').textContent=[privateMode()?'ข้อมูลส่วนตัวในแท็บนี้ ปิดการบันทึกโปรไฟล์และแชร์':changed&&changed!==version()?'รุ่นข้อมูลเปลี่ยนแล้ว คำนวณจาก '+version():'',
  sport==='tennis'&&!prematch&&['main','extended'].includes(origin.pack)&&!bank.local?'ไม่พบชุดอันดับเสริม โปรดลองโหลดใหม่':'',badInput].filter(Boolean).join(' · ');
 $('Base').textContent='ตามตัวกรองหลัก '+fmt(origin.data.all.length)+' นัด → ผ่านเงื่อนไขเพิ่ม '+fmt(data.all.length)+' → ใช้ '+fmt(series.length)+' นัด · '+(q.last?'ล่าสุด '+q.last+' นัด':'ทั้งหมด')+' · ชนะ '+pct(ctx.stats.rate);
 $('Chips').replaceChildren();
 for(const [k,v]of Object.entries(filters)){
  btn($('Chips'),fieldName(k)+' '+display(k,v)+' ×',()=>{delete filters[k];apply()});
 }
 $('Reset').hidden=!badInput&&!Object.keys(filters).length;
 $('ClearFile').hidden=!uploaded.size;
 $('Schema').replaceChildren();
 const fields={...L.fields,...F.fields(sport)};
 const dl=add($('Schema'),'dl');
 for(const [k,t] of Object.entries(fields)){
  add(dl,'dt',k);add(dl,'dd',t+(L.categories[k]?' · '+L.categories[k].join(' / '):''));
 }
 showFav();draw()
}
function apply(){badInput='';visible=true;rebuild();ctx.sync()}
function go(id,scroll=true){
 view=id;visible=true;ctx.view=id;draw();ctx.sync();
 if(scroll&&$('Actor').getBoundingClientRect().top<0)$('Actor').scrollIntoView({block:'start'});
}
function proofRow(e){
 const m=ctx.context(e),x=m.extra,q=e.quote;
 const move=q&&ctx.q.odds?root.ResearchArchive.movement(e,ctx.sport,ctx.q.odds):null;
 return [e.r.date,e.other,L.label(e.result),e.sc?.join('–'),L.label(e.role),e.r.league,x.oppRank,x.rank,m.gap,L.label(m.prev),m.n7,m.minutes7,m.segments7,x.travelKm,
  Number.isFinite(m.strength)?+(100*m.strength).toFixed(2):null,L.label(m.relative),L.label(m.using),x.oppElo,x.oppHand,x.indoor,q?.price,q?.q?.book,q?.q?.market,q?.q?.line,q?.grade,move?.[0],move?.[1],e.r.id,x.originLabel||x.origin,x.rankDate,x.rankTeams,L.label(m.tableHalf),L.label(m.prevDay),x.added?'CSV':'',root.ResearchArchive.archived[q?.q?.phase]||root.ResearchArchive.times[q?.q?.phase],q?.q?.observedAt||q?.q?.at]
}
const columns=['วันที่','คู่แข่ง','ผล','คะแนน','สนาม','รายการ','อันดับคู่แข่ง','อันดับตน','วันห่าง','นัดก่อน','แข่งใน 7 วัน','นาทีใน 7 วัน','ช่วงใน 7 วัน','กม.','คู่แข่งชนะก่อนพบ (%)','ระดับ','จาก','Elo คู่แข่ง','ถนัด','สนามในร่ม/กลางแจ้ง','ราคา','เจ้ามือ','ตลาด','เส้น','ผลตามราคา','เปิดหรือชุดแรก','ปิดหรือชุดสุดท้าย','รหัสนัด','ที่มาอันดับและสถิติเสริม','วันที่อ้างอิงอันดับ','ทีมสะสมในตาราง','ครึ่งตาราง','วันแข่งนัดก่อน','ข้อมูลนำเข้า','ชนิดราคา','เวลาที่บันทึก'];
function evidence(rows=ctx.series,title='นัดที่ใช้',scroll=true){
 const h=$('Evidence');h.hidden=false;h.replaceChildren();
 const bar=add(h,'div',null,'row');
 add(bar,'h3',title+' · '+fmt(rows.length)+' นัด');
 btn(bar,'ส่งออกชุดนี้',()=>ctx.csv('lens-proof',columns,rows.map(proofRow))).disabled=!rows.length;
 btn(bar,'ปิด',()=>{h.hidden=true});
 const table=add(h,'div');table.id='lxProofRows';ctx.table(table.id,columns,rows,proofRow,12);
 if(scroll)h.scrollIntoView({block:'nearest'})
}
function draw(){
 const h=$('Body');h.replaceChildren();$('Evidence').hidden=true;$('Evidence').replaceChildren();
 $('View').value=view;
 for(const b of $('Nav').children)b.setAttribute('aria-pressed',String(b.dataset.lens===view));
 const header=$('Heading');header.replaceChildren();add(header,'h3',views[view]);
 const n=ctx.series.length;
 add(header,'span',n?'ชนะ '+rate(ctx.stats.w,n)+' · เสมอ '+rate(ctx.stats.d,n)+' · แพ้ '+rate(ctx.stats.l,n):'ไม่มีตัวอย่างตรงเงื่อนไข','hint');
 $('CSV').disabled=$('Proof').disabled=!n;$('Json').disabled=!!ctx.error||!!badInput;
 const host=add(h,'div');
 if(ctx.error){hint(host,ctx.error);return}
 if(badInput){hint(host,'เงื่อนไขไม่ถูกต้อง โปรดล้างเงื่อนไขเพิ่ม');return}
 if(view==='scenario')builder(host);
 else if(view==='common')root.ResearchCommon.render(host,ctx);
 else if(view==='report')root.ResearchLensAnalysis.report(host,ctx);
 else if(!n)hint(host,'ลองผ่อนเงื่อนไขหรือเลือกแหล่งที่มีข้อมูล ระบบไม่เติมผลที่ขาดเป็นศูนย์');
 else if(view==='specific')root.ResearchSpecific.render(host,ctx);
 else root.ResearchLensAnalysis.show(host,ctx)
}
function builder(h){
 const form=add(h,'form'),grid=add(form,'div',null,'lx-builder'),inputs={};
 hint(h,'กรองในโปรไฟล์เชิงลึกทั้ง 12 มุมและสถิติเฉพาะกีฬา ใช้เงื่อนไขร่วมกันก่อนนับนัดล่าสุด ตัวกรองเดิมด้านบนและส่วนเทียบ A/B ยังคงเดิม');
 function number(box,k){
  const node=add(box,'input');inputs[k]=node;
  const [,min,max]=L.filters[k];
  node.type='number';node.min=min;node.max=max;node.step=/km|strength|minutes|elo/i.test(k)?'any':'1';
  node.id='lx-'+k;node.value=filters[k]??'';node.placeholder=k.endsWith('Min')?'ต่ำสุด':'สูงสุด';node.setAttribute('aria-label',fieldName(k))
 }
 for(const [k,title]of Object.entries(describe)){
  const box=add(grid,'div');add(box,'b',title);const pair=add(box,'div',null,'lx-pair');number(pair,k+'Min');if(k+'Max' in L.filters)number(pair,k+'Max')
 }
 const records=ctx.person.rows.map(r=>P.orient(r,ctx.person.id,ctx.sport)).filter(Boolean);
 for(const k of L.exact){
  const values=choices[k]||[...new Set(records.map(e=>{
   const m=ctx.context(e);return m[k]??m.extra[k]
  }).filter(v=>v&&v!=='unknown'))].sort();
  if(!values.length&&!filters[k])continue;
  const box=add(grid,'label',detail[k]),node=add(box,'select');
  inputs[k]=node;node.id='lx-'+k;
  node.append(new Option('ทั้งหมด',''));
  for(const key of new Set([...values,filters[k]].filter(Boolean)))node.append(new Option(display(k,key),key));
  node.value=filters[k]||'';
 }
 const bar=add(form,'div',null,'actions');
 const submit=add(bar,'button','ใช้เงื่อนไข');submit.type='submit';btn(bar,'ล้างค่าในฟอร์ม',()=>Object.values(inputs).forEach(x=>x.value=''));
 const error=add(form,'p');error.setAttribute('role','alert');
 form.onsubmit=event=>{
  event.preventDefault();try{filters=L.sanitize(Object.fromEntries(Object.entries(inputs).map(([k,x])=>[k,x.value])))}catch(e){error.textContent=e.message;return}
  apply();$('Base').scrollIntoView({block:'start'})
 };
 hint(h,'นัดก่อนและช่วง 7 วันคำนวณในแหล่งเดียวกัน ครึ่งบนและล่างใช้อันดับประมาณการจากทีมที่มีผลสะสม ครึ่งบนปัดจำนวนทีมขึ้น ถ้าไม่ทราบค่า จะไม่ผ่านตัวกรองนั้น ใช้ปุ่มตัวกรองหลักเพื่อเลือกรายการ พื้นสนาม ช่วงเวลา ตลาด ราคา และเส้นต่อรอง');
 const trace=add(h,'div',null,'lx-trace');
 for(const [k,count] of ctx.data.trace)add(trace,'span',({main:'ก่อนกรองเพิ่ม',last:'หลังจำกัดจำนวน'}[k]||fieldName(k))+' · '+fmt(count));
 btn(h,'ดูสถิติที่ผ่านเงื่อนไข',()=>go('smart'));
 btn(h,'ดูรายงานและทดสอบ',()=>go('report'))
}
function exportStudy(){
 const {sport,bank,person,q,series,stats,normal,report,context}=ctx;
 const result=root.ResearchLensAnalysis.assess(ctx);
 const summary={
  sequence:L.sequence(series),prices:L.priceStats(series),
  recent:[5,10,15,20,25].filter(n=>series.length>=n).map(n=>A.describe(series.slice(0,n))),
  groups:Object.fromEntries(['role','year','level','surface','rank','gap','prev','price'].map(k=>[k,ctx.group(k).map(g=>({key:g.key,...A.describe(g.items)}))]))
 };
 const file={schema:'rallybook-profile-v1',created:new Date().toISOString(),version:version(),sport,provider:bank.name,id:person.id,actor:person.name,
  scope:{q,filters,options,view,period:ctx.period,unit:ctx.unit},url:privateMode()?'':location.href,stats,normal,
  trace:ctx.data.trace,summary,report,validation:result,columns,records:series.map(e=>({row:proofRow(e),context:context(e),quote:e.quote||null,periods:e.r.periods,flip:e.x.flip}))};
 saveBlob('rallybook-'+sport+'-profile.json',JSON.stringify(file,null,2),'application/json')
}
$('Proof').onclick=()=>evidence();
$('CSV').onclick=()=>ctx.csv('profile',columns,ctx.series.map(proofRow));
$('Json').onclick=exportStudy;
$('Builder').onclick=()=>go('scenario');
$('Report').onclick=()=>go('report');
$('Reset').onclick=()=>{filters={};apply()};
$('Main').onclick=()=>{
 document.querySelector('aside').classList.add('expanded');
 document.getElementById('toggle').setAttribute('aria-expanded','true');document.getElementById('toggle').textContent='ย่อตัวกรอง';
 document.getElementById('filters').scrollIntoView({block:'start'})
};
$('Template').onclick=()=>{
 const {person,sport,bank}=ctx,keys=[...Object.keys(L.fields),...Object.keys(F.fields(sport))];
 rawCSV('profile-supplement',[[...L.identity,...keys],...person.rows.map(r=>[sport,bank.name,person.id,r.id,r.date,P.orient(r,person.id,sport)?.other,...keys.map(()=>'')])]);
};
$('Upload').onchange=async()=>{
 const token=++fileRun;preview=null;$('ApplyFile').disabled=true;$('Errors').hidden=true;
 const host=$('Audit');host.textContent='กำลังตรวจ…';
 try{
  const [file]=await root.ResearchImportCsv.read($('Upload').files,ctx.sport);if(token!==fileRun)return;
  const result=L.parseExtra(file,ctx.person,ctx.sport,ctx.bank.name,F);
  preview=result;host.textContent='ผ่าน '+result.accepted.size+' จาก '+result.total+' · ไม่ได้เติมช่อง '+result.empty+' · ไม่ผ่าน '+result.reject.length;
  if(result.reject.length){
   add(host,'div','ตัวอย่าง · แถวข้อมูล '+result.reject[0][0]+' '+result.reject[0][2]);
   $('Errors').hidden=false;$('Errors').onclick=()=>rawCSV('profile-errors',[['แถว','รหัส','เหตุผล'],...result.reject]);
  }
  $('ApplyFile').disabled=!result.accepted.size;
 }catch(e){if(token===fileRun)host.textContent=e.message}
};
$('ApplyFile').onclick=()=>{
 if(!preview)return;
 uploaded=preview.accepted;$('ApplyFile').disabled=true;$('Audit').textContent+=' · ใช้ไฟล์นี้ในแท็บแล้ว โดยเติมเฉพาะช่องที่คลังหลักยังไม่มี';
 filters={};options=Object.create(null);rebuild();ctx.sync()
};
$('ClearFile').onclick=()=>{removeFile();clear();apply()};
Object.entries(views).forEach(([k,v],i)=>{
 const n=i===12?'＋':String(i+1).padStart(2,'0');
 const b=btn($('Nav'),'',()=>go(k));b.dataset.lens=k;add(b,'small',n);add(b,'span',v);
 $('View').append(new Option(n+' · '+v,k));
});
$('View').onchange=()=>go($('View').value);
root.ResearchLens={render,params,clear,go,privateMode,ui:{add,btn,hint,fmt,pct,rate,diff,select,titleLine}};
})(globalThis);
