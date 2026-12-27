// A separate, optional study window for each historical panel. The default
// archive is kept intact. Only one sport's full deep archive is held in memory.
(function(root){
'use strict';
const dayMs=86400000,day=t=>new Date(t).toISOString().slice(0,10);
const historical=k=>k==='research-explorer-v35'||/^research-module-(?:[1-9]|1[0-46]|18|2[4-9]|3[0-6])$/.test(k);
const byGroup=r=>JSON.stringify([r.provider,r.gender,r.discipline]);
function range(q,list,until){
 let from=q.from,to=q.to,season='',query={from,to},label='';
 if(q.mode==='season'){
  season=q.season;
  const matches=season&&list.filter(r=>r.season===season);
  if(!matches?.length)throw Error('ไม่มีป้ายฤดูกาลจากต้นทางในช่วงนี้ เลือกปีหรือวันที่แทน');
  from=matches[0].date;to=matches.at(-1).date;query={season};label='ฤดูกาล '+season+' · ';
 }else if(q.mode==='year'){
  const {yearStart,yearEnd}=q;
  from=yearStart+'-01-01';to=yearEnd+'-12-31';query={yearStart,yearEnd};
  if(to>until&&yearEnd===until.slice(0,4))to=until;
  label='ปี '+yearStart+(yearStart===yearEnd?'':'–'+yearEnd)+' · ';
 }
 if(![from,to].every(d=>/^\d{4}-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))&&day(Date.parse(d))===d)||from>to||to>until)throw Error('ตรวจวันเริ่มและวันสิ้นสุดอีกครั้ง เลือกได้ถึง '+until);
 return {from,to,query,label:label+from+' ถึง '+to,rows:list.filter(r=>r.date>=from&&r.date<=to&&(!season||r.season===season))};
}
// Scope IDs identify a participant only inside the same provider. Never
// translate source order (A/B) into a venue, or forward unrelated form data.
function clubTarget(sport,candidate,archive){
 const out={sport,view:'club'};
 if(!candidate||candidate.sport!==sport)return out;
 const {provider,key,name,from,to,query,last,gender,discipline}=candidate;
 if(!name)return out;
 const fallback={...out,find:name};
 if(!key||!provider||archive?.sport!==sport||!from||!to||from>to)return fallback;
 const found=archive.rows.some(r=>r.provider===provider&&r.date>=from&&r.date<=to&&
  (!query?.season||query.season===r.season)&&r.gender===gender&&r.discipline===discipline&&
  ((r.ak===key&&r.a===name)||(r.bk===key&&r.b===name)));
 if(!found)return fallback;
 const dates=query?.season?{season:query.season}:query?.yearStart&&query.yearEnd?
  {yearStart:query.yearStart,yearEnd:query.yearEnd}:{from,to};
 return {...out,provider,team:key,...dates,last:['5','10','15','20','25','50','100'].includes(last)?last:''};
}
function init(api){
 const $=id=>document.getElementById(id),ui=id=>$('mr-'+id);
 const until=day(Date.parse(api.today)-dayMs),saved=new Map(),details=$('module-range');
 let key='',base=null,active='',archive=null,draft=null,revision=0;
 let pending=null,clubEpoch=0;
 function deepArchive(sport){
  if(archive?.sport===sport)return Promise.resolve(archive);
  if(pending?.sport===sport)return pending.promise;
  const job={sport};
  job.promise=api.get('research-data/deep-'+sport+'.json.gz').then(doc=>{
   if(pending!==job)return null;
   const data=root.ResearchDeep.adapter(doc,sport,'1970-01-01',until);
   if(!data.rows.length)throw Error('ยังไม่มีผลย้อนหลังในคลังเชิงลึก');
   for(const r of data.rows)r.modulePeriods=r.periods;
   archive=data;return archive;
  }).finally(()=>{if(pending===job)pending=null});
  pending=job;return job.promise;
 }
 function syncClub(clear=false){
  const sport=$('sport').value,epoch=++clubEpoch;
  $('research-club-link').href='research-deep.html?'+new URLSearchParams(clubTarget(sport));
  const selected=clear?null:api.selection(),box=$('research-club-selection');
  box.hidden=!selected;
  function show(data){
   if(epoch!==clubEpoch)return;
   for(const side of ['a','b']){
    const item=selected?.[side],link=$('research-club-'+side);
    link.hidden=!item;
    if(!item){link.removeAttribute('href');link.textContent='';continue}
    const target=clubTarget(sport,item,data);
    link.href='research-deep.html?'+new URLSearchParams(target);
    link.textContent=(target.team?'วิเคราะห์ ':'ค้นชื่อ ')+side.toUpperCase()+' · '+item.name;
    link.title=target.team?'เปิดช่วงที่เลือกจาก '+target.provider+' · '+(target.last?target.last+' นัดล่าสุด':'ทุกนัด'):'ยังยืนยันรหัสในคลังเชิงลึกไม่ได้ เลือกทีมจากผลค้นหาก่อนดูสถิติ';
   }
  }
  show(selected?.deep||archive);
  if(selected&&!selected.deep&&archive?.sport!==sport){
   // Keep the name-only suggestion usable even if the optional lookup fails.
   deepArchive(sport).then(show).catch(()=>{});
  }
 }
 root.ResearchScopes.syncClub=syncClub;
 document.addEventListener('DOMContentLoaded',()=>syncClub(),{once:true});
 const fields=['mode','from','to','yearStart','yearEnd','season','group','pair'];
 const read=()=>Object.fromEntries(fields.map(id=>[id,ui(id).value]));
 const id=()=>[$('sport').value,key].join(':');
 function options(name,pairs,value){
  const s=ui(name);
  s.replaceChildren(...pairs.map(([v,l])=>new Option(l,v)));
  if(pairs.some(([k])=>k===value))s.value=value;
 }
 function refresh(){
  const q=read(),local=historical(key),n=+key.split('-').pop();
  const scores=n>=26&&n<=36;
  const showPair=local&&(!n||[1,2,3,4,5,8,10,12,16,18,24,25].includes(n));
  for(const field of ['from','to','yearStart','yearEnd','season','group','pair']){
   const kind=field.startsWith('year')?'year':field==='season'?'season':'date';
   ui(field).parentElement.hidden=field==='pair'?!showPair:field==='group'?!local:q.mode!==kind;
  }
  ui('apply').hidden=!local;ui('apply').disabled=true;ui('compare').hidden=true;draft=null;
  if(!archive)return;
  if(!local){
   ui('note').textContent='เลือกช่วงเพื่อเปิดประวัติในหน้าแยกเท่านั้น';
  }
  try{
   const selection=range(q,archive.rows,until);
   const {rows,query}=selection;
   ui('compare').href='research-deep.html?'+new URLSearchParams({sport:archive.sport,view:n===15?'markets':'compare',...query});
   ui('compare').textContent=n===15?'ดูราคาย้อนหลังในช่วงนี้ ↗':'เปรียบเทียบลีกในช่วงนี้ ↗';
   const groups=new Map();
   for(const r of rows){
    const k=byGroup(r);
    if(!groups.has(k))groups.set(k,{list:[],periods:0});
    const g=groups.get(k);g.list.push(r);if(r.periods.length)g.periods++;
   }
   const sorted=[...groups].sort((a,b)=>(scores?b[1].periods-a[1].periods:0)||b[1].list.length-a[1].list.length);
   options('group',sorted.map(([k,g])=>[k,JSON.parse(k).filter(Boolean).join(' / ')+' · '+g.list.length+(scores?' (รายช่วง '+g.periods+')':'')]),q.group);
   const g=groups.get(ui('group').value);
   if(!g){options('pair',[]);throw Error('ไม่มีผลที่ยืนยันแล้วในช่วงนี้ ลองเปลี่ยนวัน ปี หรือฤดูกาล')}
   if(local){
    const r=g.list[0];
    ui('compare').href='research-deep.html?'+new URLSearchParams({sport:archive.sport,view:'compare',...query,provider:r.provider,gender:r.gender,discipline:r.discipline});
   }
   ui('compare').hidden=false;
   const matches=new Map();
   if(showPair)for(let i=g.list.length-1;i>=0;i--){
    const r=g.list[i],p=JSON.stringify([r.aKey,r.bKey]);
    if(!matches.has(p)&&(matches.size<100||p===q.pair))matches.set(p,r.a+' / '+r.b);
   }
   options('pair',[...matches],q.pair);
   const pair=ui('pair').value?JSON.parse(ui('pair').value):[];
   const note=local?g.list.length+' ผล · พบจริง '+g.list[0].date+' ถึง '+g.list.at(-1).date+(scores?' · มีคะแนนรายช่วง '+g.periods:'')+(showPair?' · ตัวเลือกคู่จาก 100 คู่ล่าสุด':''):'เปิดการเปรียบเทียบย้อนหลังในหน้าแยกเท่านั้น ข้อมูลในโมดูลนี้ไม่เปลี่ยน';
   ui('note').textContent=note+' · คลังเชิงลึกอาจมีข้อมูลไม่ครบทุกวัน';
   if(scores&&!g.periods)ui('note').textContent+=' · เลือกกลุ่มที่มีคะแนนรายช่วงเพื่อวิเคราะห์';
   if(!local||scores&&!g.periods)return;
   draft={...selection,rows:g.list,q:read(),pair,sport:archive.sport,generatedAt:archive.generatedAt};
   ui('apply').disabled=false;
  }catch(err){ui('note').textContent=err.message}
 }
 function populate(){
  const q=saved.get(id())?.q||{};
  const years=[...new Set(archive.rows.map(r=>r.date.slice(0,4)))].reverse();
  const seasons=[...new Set(archive.rows.map(r=>r.season).filter(Boolean))].sort().reverse();
  for(const field of ['yearStart','yearEnd'])options(field,years.map(y=>[y,y]),q[field]);
  options('season',seasons.map(s=>[s,s]),q.season);
  ui('mode').querySelector('[value="season"]').disabled=!seasons.length;
  ui('limits').textContent='คลังเชิงลึก · '+archive.rows[0].date+' ถึง '+archive.rows.at(-1).date+(!seasons.length?' · ไม่มีป้ายฤดูกาลจากต้นทาง':'');
  ui('mode').value=q.mode||'year';
  for(const field of ['from','to']){
   ui(field).max=until;
   ui(field).value=q[field]||($(field).value>until?until:$(field).value);
  }
  options('group',[]);options('pair',[]);refresh();
  if(q.group){ui('group').value=q.group;refresh();if(q.pair){ui('pair').value=q.pair;refresh()}}
 }
 async function prepare(){
  const sport=$('sport').value,token=++revision;
  if(archive?.sport===sport){populate();return}
  archive=draft=null;refresh();ui('limits').textContent='';
  ui('note').textContent='กำลังตรวจช่วงข้อมูลในคลังเชิงลึก…';
  try{
   const data=await deepArchive(sport);
   if(!data||token!==revision)return;
   populate();
  }catch(e){if(token===revision)ui('note').textContent=e.message+' · ปิดแล้วเปิดตัวเลือกเพื่อลองอีกครั้ง'}
 }
 function paint(){
  ui('reset').hidden=!active;
  ui('title').textContent=active?'ช่วงเฉพาะโมดูล · '+saved.get(active).label+' · '+saved.get(active).rows.length+' ผล · '+saved.get(active).rows[0].provider:
   historical(key)?'กำหนดช่วงเฉพาะโมดูล · วันที่ ปี หรือฤดูกาล':'ดูประวัติแยกตามวันที่ ปี หรือฤดูกาล';
 }
 function change(next){
  if(!next&&!active)return;
  if(next&&!base)base=api.capture();
  if(next){
   saved.set(id(),next);active=id();
   api.apply(next,key);
  }else{
   active='';api.restore(base);base=null;
  }
  paint();
 }
 function route(k){
  if(key===k)return;
  revision++;key=k;details.open=false;
  details.hidden=!/^research-module-\d+$/.test(k)&&k!=='research-explorer-v35';
  change(api.ready()?saved.get(id()):null);paint();
 }
 $('sport').addEventListener('change',()=>{
  revision++;details.open=false;
  if(base){
   for(const field of ['from','to','venue','n'])$(field).value=base.f[field];
   api.unlock();
  }
  pending=archive=base=draft=null;syncClub(true);active='';saved.clear();paint();
 },true);
 details.addEventListener('toggle',()=>{if(details.open)prepare()});
 for(const field of fields)ui(field).addEventListener('change',()=>{
  if(field==='yearStart'&&ui('yearStart').value>ui('yearEnd').value)ui('yearEnd').value=ui('yearStart').value;
  refresh();
 });
 ui('apply').onclick=()=>{
  if(!draft||archive?.sport!==$('sport').value)return;
  if(!api.ready()){ui('note').textContent='โปรดรอให้โหลดข้อมูลเสร็จก่อน';return}
  change(draft);details.open=false;
 };
 ui('reset').onclick=()=>{saved.delete(id());change(null);details.open=false};
 root.ResearchScopes.route=route;
}
const api={init,range,historical,clubTarget};
if(typeof module!=='undefined')module.exports=api;
else root.ResearchScopes=api;
})(globalThis);
