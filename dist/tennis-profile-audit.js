(()=>{'use strict';
const types={'men-singles':'ชายเดี่ยว','women-singles':'หญิงเดี่ยว','men-doubles':'ชายคู่','women-doubles':'หญิงคู่',mixed:'คู่ผสม'};
const fields={photo:'รูปภาพในคลัง',birthDate:'วันเกิด',country:'ประเทศ',heightCm:'ส่วนสูง',weightKg:'น้ำหนัก',hand:'มือถนัด',careerHigh:'อันดับสูงสุดยืนยัน',history:'พบทะเบียนประวัติการแข่งขัน'};
const sources=new Set(['verified TennisExplorer profile','retained profile catalog','retained URL-bound physical profile','verified WTA profile','retained WTA ranking feed','matched Wikidata CC0','retained doubles player index','reviewed ATP profile','verified ATP online profile']);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const name=s=>String(s||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.sort().join(' ')||'';
const ranked=p=>Number.isSafeInteger(p?.rank)&&p.rank>0;
const shift=(d,n)=>{const x=new Date(d+'T00:00:00Z');x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)};
function valid(k,v,today){
 if(k==='birthDate')return typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&v>='1900-01-01'&&v<=today&&Number.isFinite(Date.parse(v))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
 if(k==='country')return typeof v==='string'&&/^[A-Z]{2,3}$/.test(v);
 if(k==='heightCm')return typeof v==='number'&&v>=100&&v<=250;
 if(k==='weightKg')return typeof v==='number'&&v>=25&&v<=200;
 if(k==='hand')return ['left','right'].includes(v);
 if(k==='photo')return typeof v==='string'&&/^portraits\/[a-zA-Z0-9_./%-]+\.(?:jpg|jpeg|png|webp|avif)$/i.test(v)&&!/(?:unknown|placeholder|\.\.)/i.test(v);
 return false;
}
function profileStatus(p,url,type,highs,career,today,resolve){
 const item=highs?.profileFieldSupplement?.[url],match=item?.source===url&&name(p.name)&&name(item.name)===name(p.name);
 const result={},resolved={...p};
 for(const k of ['birthDate','country','heightCm','weightKg','hand']){
  const e=match?item.fields?.[k]:null;if(!valid(k,resolved[k],today)&&sources.has(e?.source)&&valid(k,e.value,today))resolved[k]=e.value;result[k]=valid(k,resolved[k],today)?true:highs?false:null;
 }
 result.photo=valid('photo',p.photo,today);
 const high=highs&&resolve?resolve({...resolved,url,gender:p.tour},type.endsWith('singles')?'singles':'doubles',highs):null;
 result.careerHigh=highs&&resolve?!!high?.confirmed:null;
 const archive=highs?.archiveBestPlayers?.[url],kind=type.endsWith('singles')?'singles':'doubles',observed=archive?.records?.[kind];
 const archiveBest=highs?!!(archive?.source===url&&archive.tour===p.tour&&name(archive.name)===name(p.name)&&ranked(observed)&&(!resolved.birthDate||!archive.birthDate||resolved.birthDate===archive.birthDate)):null;
 const h=career?.get(url);result.history=career?!!(h&&Array.isArray(h.years)&&h.years.length&&(!h.name||name(h.name)===name(p.name))):null;
 return Object.assign(result,{archiveBest});
}
function aggregate(rows,known=true){
 const n=rows.length,report={total:known?n:null,fields:{},complete:known?rows.filter(r=>Object.keys(fields).every(k=>r.status[k]===true)).length:null};
 for(const k of Object.keys(fields)){
  const available=rows.filter(r=>r.status[k]===true).length,unknown=rows.filter(r=>r.status[k]==null).length,missing=n-available-unknown;
  report.fields[k]={available:known?available:null,missing:known?missing:null,unknown:known?unknown:null,pct:known&&n?Math.floor(10000*available/n)/100:null,to90:known&&n?Math.max(0,Math.ceil(n*9/10)-available):null,met90:known&&n?available*10>=n*9:null};
 }
 const archive=rows.filter(r=>r.status.archiveBest===true).length;report.archiveBest={available:known?archive:null,unknown:known?rows.filter(r=>r.status.archiveBest==null).length:null,pct:known&&n?Math.floor(10000*archive/n)/100:null};
 return report;
}
async function audit(get,week,resolve){
 const [m,bios,highs,ci]=await Promise.all([get('ranking-history.json'),get('ranking-bios.json.gz'),Promise.resolve().then(()=>get('career-high.json.gz')).catch(()=>get('career-high.json')).catch(()=>null),Promise.resolve().then(()=>get('careers/index.json.gz')).catch(()=>null)]);
 if(!m.weeks.includes(week))week=m.weeks.at(-1);
 const end=[shift(week,6),m.today].sort()[0],priorEnd=shift(week,-1),priorStart=shift(week,-7),mixed=new Set(m.mixedPlayers||[]),snap=new Map();
 const career=ci?.players?new Map(Object.values(ci.players).filter(p=>p.url).map(p=>[p.url,p])):null;
 async function at(key,start,finish){
  const info=m.types[key],date=info.expected.filter(d=>d<=finish).sort().at(-1),e=info.publications[date];
  if(!date||!e||e.positiveOnly||date<start&&!info.calendarVerified)return null;
  const d=await Promise.resolve().then(()=>get(e.path)).catch(()=>null);
  if(!d||d.complete!==true||d.positiveOnly||d.date!==date||!d.players||Array.isArray(d.players)||typeof d.players!=='object'||Number.isInteger(e.count)&&Object.keys(d.players).length!==e.count||e.provider&&d.provider&&e.provider!==d.provider)return null;
  return {provider:d.provider||e.provider||'TennisExplorer',rows:d.players};
 }
 await Promise.all(Object.keys(types).filter(k=>k!=='mixed').map(async k=>{const [now,prior]=await Promise.all([at(k,week,end),at(k,priorStart,priorEnd)]);snap.set(k,{now,prior})}));
 const result={week,today:m.today,types:{},highsLoaded:!!highs,historyLoaded:!!career,coverageHistory:highs?{total:highs.profileCoverageHistory||[],groups:highs.profileCoverageGroupHistory||{},sources:highs.profileFieldCoverage?.bySource||{},delta:highs.profileRefreshAudit||null}:null,queue:highs?.profileRecoveryQueue?.rankingExceptionPriority||null,wikidata:highs?.wikidataPhysical?{status:highs.wikidataPhysical.lastStatus||null,lastAttempt:highs.wikidataPhysical.lastAttempt||null,batch:highs.wikidataPhysical.rankingExceptionBatch||null}:null};
 for(const type of Object.keys(types)){
  const keys=type==='mixed'?['men-doubles','women-doubles']:[type],groups={unranked:new Map(),dropouts:new Map()},covered={unranked:0,dropouts:0};
  for(const key of keys){
   const {now,prior}=snap.get(key),info=m.types[key],gender=key.split('-')[0];if(!now)continue;covered.unranked++;const comparable=!!prior&&prior.provider===now.provider;if(comparable)covered.dropouts++;
   const candidates=type==='mixed'?[...mixed].filter(u=>bios[u]?.tour===gender):info.exceptionPlayers||info.players;
   const urls=new Set([...candidates,...(comparable?Object.keys(prior.rows).filter(u=>type!=='mixed'||mixed.has(u)):[])]);
   for(const url of urls){
    if(ranked(now.rows[url]))continue;
    const p=bios[url]||{name:prior?.rows[url]?.name||url,tour:gender};
    if(p.tour&&p.tour!==gender)continue;
    const row={url,name:p.name||url,tour:gender,prior:ranked(prior?.rows[url])?prior.rows[url].rank:null,status:profileStatus(p,url,type,highs,career,m.today,resolve)};
    groups.unranked.set(url,row);if(comparable&&ranked(prior.rows[url]))groups.dropouts.set(url,row);
   }
  }
  result.types[type]={};
  for(const k of Object.keys(groups)){const rows=[...groups[k].values()];result.types[type][k]={rows,quality:covered[k]===keys.length?'complete':covered[k]?'partial':'unknown',...aggregate(rows,covered[k]>0)}}
 }
 return result;
}
function csv(rows){return '\uFEFF'+rows.map(r=>r.map(v=>{let s=String(v??'');if(typeof v==='string'&&/^\s*[=+\-@\t\r]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'}).join(',')).join('\r\n')}
function download(rows,name){const u=URL.createObjectURL(new Blob([csv(rows)],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}
const quality=q=>({complete:'ครบ',partial:'บางส่วน',unknown:'ยังยืนยันไม่ได้'})[q];
const text=v=>v==null?'—':String(v);
function table(head,rows){return '<div class="scroll"><table class="players-table"><thead><tr>'+head.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(text(v))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
const historyFields=['birthDate','country','heightCm','weightKg','hand'];
const historyGroups={all:'ทุกโปรไฟล์',men:'นักกีฬาชาย',women:'นักกีฬาหญิง',unconfirmed:'ยังไม่ยืนยันประเภท',grandSlam:'Grand Slam',atpTour:'ATP Tour',wtaTour:'WTA Tour',challenger:'Challenger',wta125:'WTA 125',itfMen:'ITF ชาย',itfWomen:'ITF หญิง',itfUnspecified:'ITF ไม่ระบุประเภท',utr:'UTR',noConfirmedLevel:'ไม่พบระดับที่ยืนยัน'};
function normalizeHistory(raw){
 const days=new Map();
 for(const r of Array.isArray(raw)?raw:[]){
  if(!r||typeof r.checkedAt!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/.test(r.checkedAt))continue;
  const stamp=Date.parse(r.checkedAt);if(!Number.isFinite(stamp))continue;
  const day=new Date(stamp).toISOString().slice(0,10),n=r.profiles;
  if(r.day!==day||!Number.isSafeInteger(n)||n<0||!Number.isSafeInteger(r.allFiveAvailable)||r.allFiveAvailable<0||r.allFiveAvailable>n||!historyFields.every(k=>Number.isSafeInteger(r.available?.[k])&&r.available[k]>=0&&r.available[k]<=n))continue;
  if(r.allFiveAvailable>Math.min(...historyFields.map(k=>r.available[k])))continue;
  if(!days.has(day)||stamp>days.get(day).stamp)days.set(day,{day,stamp,profiles:n,allFiveAvailable:r.allFiveAvailable,available:Object.fromEntries(historyFields.map(k=>[k,r.available[k]]))});
 }
 return [...days.values()].sort((a,b)=>a.day.localeCompare(b.day));
}
function historySeries(raw,period='day',limit=30){
 const rows=normalizeHistory(raw),groups=new Map();
 for(const r of rows){
  const key=period==='month'?r.day.slice(0,7):period==='week'?shift(r.day,-((new Date(r.day+'T00:00:00Z').getUTCDay()+6)%7)):r.day;
  groups.set(key,{...r,period:key});
 }
 return [...groups.values()].slice(-Math.max(1,Math.min(366,Number(limit)||30)));
}
function sourceRows(raw,key){
 if(!historyFields.includes(key)||!raw||typeof raw!=='object')return [];
 const out=[];
 for(const [source,doc] of Object.entries(raw)){
  const r=doc?.fields?.[key],ks=['observed','selected','conflicted','alreadyPresent','corroborated'];
  if(!r||!ks.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0)||ks.slice(1).some(k=>r[k]>r.observed))continue;
  out.push({source,...Object.fromEntries(ks.map(k=>[k,r[k]]))});
 }
 return out.sort((a,b)=>b.selected-a.selected||b.observed-a.observed||a.source.localeCompare(b.source));
}
function coveragePct(n,total){return Number.isSafeInteger(n)&&Number.isSafeInteger(total)&&total>0&&n>=0&&n<=total?Math.floor(n*10000/total)/100:null}
function historySVG(rows,key){
 const points=rows.filter(r=>r.profiles>0),w=760,h=235,l=54,r=32,t=20,b=50;
 if(!points.length)return '<p>ยังไม่มีข้อมูลวัดย้อนหลัง</p>';
 const stamps=points.map(p=>p.stamp),start=Math.min(...stamps),end=Math.max(...stamps),x=p=>start===end?(l+w-r)/2:l+(p.stamp-start)/(end-start)*(w-l-r),y=v=>t+(100-v)/100*(h-t-b),val=p=>coveragePct(p.available[key],p.profiles);
 const ticks=[0,25,50,75,90,100],line=points.map(p=>x(p).toFixed(2)+','+y(val(p)).toFixed(2)).join(' ');
 const labelPoints=points.filter((p,i)=>i===0||i===points.length-1||i%Math.max(1,Math.ceil(points.length/6))===0);
 return '<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Coverage จากวันที่มีการวัดจริง" style="width:100%;height:auto;min-width:480px;color:inherit">'+ticks.map(v=>'<line x1="'+l+'" y1="'+y(v)+'" x2="'+(w-r)+'" y2="'+y(v)+'" stroke="'+(v===90?'#25804c':'currentColor')+'" stroke-opacity="'+(v===90?'.85':'.13')+'" stroke-dasharray="'+(v===90?'5 4':'0')+'"/><text x="'+(l-8)+'" y="'+(y(v)+4)+'" font-size="11" text-anchor="end" fill="currentColor">'+v+'%</text>').join('')+'<polyline points="'+line+'" fill="none" stroke="#3178bb" stroke-width="2.5"/>'+points.map(p=>'<circle cx="'+x(p)+'" cy="'+y(val(p))+'" r="3" fill="#3178bb"><title>'+esc(p.day+' · '+val(p).toFixed(2)+'% · '+p.available[key]+'/'+p.profiles)+'</title></circle>').join('')+labelPoints.map(p=>'<text x="'+x(p)+'" y="'+Math.max(12,y(val(p))-8)+'" font-size="10" text-anchor="middle" fill="currentColor">'+val(p).toFixed(2)+'%</text><text x="'+x(p)+'" y="'+(h-b+20)+'" font-size="10" text-anchor="middle" fill="currentColor">'+esc(p.day.slice(5))+'</text>').join('')+'</svg>';
}
function mountHistory(data,el){
 const history=data?.coverageHistory,group=el('history-group'),period=el('history-period'),field=el('history-field'),limit=el('history-limit'),exporter=el('history-export'),chart=el('history-chart'),info=el('history-info'),target=el('history-table'),source=el('history-sources'),delta=el('history-delta');
 if(!group||!history)return;
 function draw(){
  const key=field.value,rows=historySeries(group.value==='all'?history.total:history.groups?.[group.value],period.value,limit.value),last=rows.at(-1),first=rows[0],lastPct=last?coveragePct(last.available[key],last.profiles):null,firstPct=first?coveragePct(first.available[key],first.profiles):null;
  chart.innerHTML=historySVG(rows,key);info.textContent=(last?'วัดล่าสุด '+last.day+' · '+last.profiles+' โปรไฟล์ · '+(lastPct==null?'—':lastPct.toFixed(2)+'%'):'ไม่พบการวัดสำหรับกลุ่มนี้')+(rows.length>1&&lastPct!=null&&firstPct!=null?' · เปลี่ยน '+(lastPct-firstPct>=0?'+':'')+(lastPct-firstPct).toFixed(2)+' จุดเปอร์เซ็นต์ (จำนวนโปรไฟล์อาจเปลี่ยน)':'');
  const values=rows.slice().reverse().map(p=>[p.period,p.day,p.profiles,p.available[key],coveragePct(p.available[key],p.profiles)?.toFixed(2)??null,Math.max(0,Math.ceil(p.profiles*9/10)-p.available[key])]);
  const headers=['ช่วง','วันที่วัด UTC','โปรไฟล์','มีข้อมูล','Coverage %','ต้องเติมถึง 90%'];
  target.innerHTML=table(headers,values);
  exporter.disabled=!rows.length;exporter.onclick=()=>download([['กลุ่ม','ข้อมูล',...headers],...values.map(r=>[group.value,key,...r])],'Rallybook-coverage-'+group.value+'-'+key+'-'+period.value+'.csv');
  source.innerHTML=table(['แหล่งข้อมูล','พบหลักฐาน','เลือกเติม','ขัดแย้ง','มีอยู่แล้ว','สนับสนุนแหล่งอื่น'],sourceRows(history.sources,key).map(r=>[r.source,r.observed,r.selected,r.conflicted,r.alreadyPresent,r.corroborated]));
  const d=history.delta?.fields?.[key],validDelta=d&&['newlyAvailable','newlyMissing','netAvailable'].every(k=>Number.isSafeInteger(d[k]))&&d.newlyAvailable>=0&&d.newlyMissing>=0&&d.netAvailable===d.newlyAvailable-d.newlyMissing;
  delta.textContent=validDelta?'รอบเติมล่าสุด '+(history.delta.checkedAt||'—')+' · เพิ่ม '+d.newlyAvailable+' · ลด '+d.newlyMissing+' · สุทธิ '+d.netAvailable:'ยังไม่มีผลเปรียบเทียบรอบเติมที่ตรวจสอบได้';
 }
 group.innerHTML=Object.entries(historyGroups).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('');
 for(const c of [group,period,field,limit])c.onchange=draw;
 draw();
}
async function mount(){
 const get=window.RallybookHubCore.get,el=id=>document.getElementById(id),status=el('audit-status'),week=el('audit-week'),type=el('audit-type'),group=el('audit-group'),field=el('audit-field'),run=el('audit-run'),exporter=el('audit-export');let data=null,request=0;
 try{const m=await get('ranking-history.json');week.innerHTML=m.weeks.slice().reverse().map(w=>'<option>'+esc(w)+'</option>').join('')}catch(e){status.textContent='โหลดปฏิทินอันดับไม่สำเร็จ';return}
 function draw(){if(!data)return;const g=group.value,key=type.value,d=data.types[key][g];el('audit-overview').innerHTML=table(['ประเภท','จำนวน','ครบทั้ง 8 ช่อง','สถานะประกาศ'],Object.entries(types).map(([k,n])=>{const x=data.types[k][g];return [n,x.total,x.complete,quality(x.quality)]}));
 el('audit-fields').innerHTML=table(['ข้อมูล','มีข้อมูล','ยังขาด','ไม่ทราบ','Coverage ขั้นต่ำ','ต้องเติมเพื่อถึง 90%','สถานะ'],Object.entries(fields).map(([k,n])=>{const f=d.fields[k];return [n,f.available,f.missing,f.unknown,f.pct==null?null:f.pct.toFixed(2)+'%',f.to90,f.met90==null?'—':f.met90?'ถึงเป้าหมาย':'ยังไม่ถึง']}))+'<p>อันดับดีที่สุดในคลัง (ไม่ใช่อันดับสูงสุดอาชีพที่ยืนยัน): '+esc(text(d.archiveBest.available))+' รายชื่อ · '+esc(d.archiveBest.pct==null?'—':d.archiveBest.pct.toFixed(2)+'%')+'</p>';
 const rows=d.rows.filter(r=>field.value==='all'?Object.keys(fields).some(k=>r.status[k]!==true):r.status[field.value]!==true).sort((a,b)=>Object.keys(fields).filter(k=>b.status[k]===false).length-Object.keys(fields).filter(k=>a.status[k]===false).length||a.name.localeCompare(b.name));
 el('audit-list').innerHTML='<p>พบ '+rows.length+' รายชื่อ · แสดง 200 รายชื่อแรก · CSV ส่งออกทั้งหมด</p><div class="scroll"><table class="players-table"><thead><tr><th>ชื่อ</th><th>อันดับก่อน</th><th>ช่องที่ขาด</th><th>ยังตรวจสอบไม่ได้</th></tr></thead><tbody>'+rows.slice(0,200).map(r=>'<tr><td><a href="player.html?'+esc(new URLSearchParams({source:r.url,tour:r.tour,type:key,week:data.week}))+'">'+esc(r.name)+'</a></td><td>'+esc(text(r.prior))+'</td><td>'+esc(Object.keys(fields).filter(k=>r.status[k]===false).map(k=>fields[k]).join(', ')||'—')+'</td><td>'+esc(Object.keys(fields).filter(k=>r.status[k]===null).map(k=>fields[k]).join(', ')||'—')+'</td></tr>').join('')+'</tbody></table></div>';
 exporter.disabled=d.quality==='unknown';exporter.onclick=()=>download([['ชื่อ','URL','อันดับก่อน',...Object.values(fields),'อันดับดีที่สุดในคลัง (ไม่ใช่อันดับสูงสุดยืนยัน)'],...rows.map(r=>[r.name,r.url,r.prior,...Object.keys(fields).map(k=>r.status[k]===true?'มี':r.status[k]===false?'ขาด':'ไม่ทราบ'),r.status.archiveBest===true?'มี':r.status.archiveBest===false?'ไม่พบ':'ไม่ทราบ'])],'Rallybook-profile-gaps-'+key+'-'+g+'-'+data.week+'.csv');
 const wd=data.wikidata,b=wd?.batch,w=b?.byDiscipline?.[key],gains=w?.newlyAvailableFields;el('audit-wikidata').textContent=w?'Wikidata รอบ '+(b.day||'—')+' · สถานะ '+(wd.status||'—')+' · กลุ่มที่พบช่องขาด '+w.eligibleProfiles+' · เลือก '+w.selectedProfiles+' · มีหลักฐานส่วนสูง/น้ำหนัก '+text(w.acceptedMeasurementProfiles)+' · เติมส่วนสูงใหม่ '+text(gains?.heightCm)+' · เติมน้ำหนักใหม่ '+text(gains?.weightKg):'Wikidata: ยังไม่มีรายงานรอบใหม่แยกประเภท';
 const q=data.queue?.byDiscipline?.[key];el('audit-queue').textContent=q?'คิวรอบล่าสุด (สัปดาห์ปัจจุบัน): เข้าเงื่อนไข '+q.eligible+' · เลือก '+q.selected+' · ส่งคำขอ '+q.attempted+' · ยืนยันตัวตน '+q.identityAccepted:'ยังไม่มีรายงานคิวแยกประเภท';
 }
 run.onclick=async()=>{const id=++request;run.disabled=true;week.disabled=true;exporter.disabled=true;status.textContent='กำลังตรวจสอบฐานข้อมูล…';try{const next=await audit(get,week.value,window.RallybookCareerHigh?.resolve);if(id!==request)return;data=next;mountHistory(data,el);status.textContent='สัปดาห์ '+data.week+' · ข้อมูลโปรไฟล์ '+(data.highsLoaded?'โหลดแล้ว':'ยังไม่ยืนยัน')+' · ทะเบียนประวัติ '+(data.historyLoaded?'โหลดแล้ว':'ยังไม่ยืนยัน');draw()}catch(e){data=null;status.textContent='ตรวจสอบไม่สำเร็จ';for(const id of ['audit-overview','audit-fields','audit-list','audit-queue','audit-wikidata'])el(id).textContent='';console.error(e)}finally{run.disabled=false;week.disabled=false}};
 week.onchange=()=>{data=null;exporter.disabled=true;status.textContent='กดตรวจสอบเพื่อโหลดสัปดาห์ที่เลือก';for(const id of ['audit-overview','audit-fields','audit-list','audit-queue','audit-wikidata'])el(id).textContent=''};type.onchange=group.onchange=field.onchange=draw;run.click();
}
window.RallybookProfileAudit={audit,aggregate,profileStatus,valid,csv,normalizeHistory,historySeries,sourceRows,coveragePct,historySVG};if(typeof document!=='undefined')document.addEventListener('DOMContentLoaded',mount);
})();