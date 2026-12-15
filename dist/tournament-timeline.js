/* Tournament start-time timeline; consumes the existing validated daily groups. */
(function(root){
'use strict';
const SPORTS={tennis:'เทนนิส',football:'ฟุตบอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
const COLORS={ms:'#2563eb',ws:'#7c3aed',md:'#15803d',wd:'#b45309',xd:'#a16207',football:'#15803d',basketball:'#c2410c',volleyball:'#2563eb',badminton:'#7c3aed',unknown:'#64748b'};
const LABELS={ms:'MS ชายเดี่ยว',ws:'WS หญิงเดี่ยว',md:'MD ชายคู่',wd:'WD หญิงคู่',xd:'XD คู่ผสม',unknown:'ประเภทไม่ยืนยัน / ผสมหลายประเภท'};
function minute(t){return typeof t==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t)?Number(t.slice(0,2))*60+Number(t.slice(3)):null;}
function hhmm(n){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}
function range(g){const first=minute(g.firstTime),last=minute(g.lastTime);return first!==null&&last!==null&&last>=first?{first,last}:null;}
function visibleRange(r,lo,hi){if(!r||r.last<lo||r.first>=hi)return null;return {first:Math.max(lo,r.first),last:Math.min(hi,r.last)};}
function category(g,sport){if(sport!=='tennis')return sport;const types=Object.keys(g.types||{}).filter(k=>g.types[k]>0);return types.length===1&&Object.hasOwn(LABELS,types[0])?types[0]:'unknown';}
function bangkok(now=new Date()){const p=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(now).map(x=>[x.type,x.value]));return {date:p.year+'-'+p.month+'-'+p.day,minute:Number(p.hour)*60+Number(p.minute)};}
// Only verified scheduled start times, already screened by the daily boards.
function kickoffPoints(g,lo=0,hi=1440){
 return Object.entries(g.kickoffTimes||{}).map(([time,count])=>({time,minute:minute(time),count:Number(count)})).filter(x=>x.minute!==null&&x.minute>=lo&&x.minute<hi&&Number.isSafeInteger(x.count)&&x.count>0).sort((a,b)=>a.minute-b.minute);
}
function kickoffBuckets(entries,lo,hi,step){
 if(!Number.isInteger(step)||step<=0||!Number.isInteger(lo)||!Number.isInteger(hi)||lo<0||hi>1440||hi<=lo)return [];
 const bins=Array.from({length:Math.ceil((hi-lo)/step)},(_,i)=>({start:lo+i*step,end:Math.min(hi,lo+(i+1)*step),count:0}));
 for(const e of entries)for(const p of kickoffPoints(e.g,lo,hi))bins[Math.floor((p.minute-lo)/step)].count+=p.count;
 return bins;
}
function csvCell(value){let s=String(value??'');if(/^\s*[=+\-@]/.test(s)||/^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}
function timelineCSV(entries,sport,date,lo,hi){
 const heads=['วันที่ (ไทย)','กีฬา','ประเทศ','ลีก / ทัวร์นาเมนต์','ประเภท / ระดับ','Match ทั้งหมด','Live ณ เวลาตรวจ','เริ่มคู่แรก','เริ่มคู่สุดท้าย','ทราบเวลา','จำนวนที่ควรมีเวลา','เริ่มแข่งในช่วงที่เลือก','เวลาที่ทราบในช่วง (จำนวน)'];
 const data=entries.filter(e=>!range(e.g)||visibleRange(range(e.g),lo,hi)).map(e=>{const g=e.g,d=e.desc||{},points=kickoffPoints(g,lo,hi);return [date,SPORTS[sport]||sport,d.countryLabel||g.country,g.title,d.typeLabel||d.category||g.level,g.matches,g.live||0,g.firstTime,g.lastTime,g.timedMatches||0,g.timeEligible||0,points.reduce((n,p)=>n+p.count,0),points.map(p=>p.time+' ('+p.count+')').join(' | ')];});
 return '\uFEFF'+[heads,...data].map(r=>r.map(csvCell).join(',')).join('\r\n');
}
const states=new WeakMap();
function mount(panel,options){
 if(!panel||!SPORTS[options.sport])return;
 const doc=panel.ownerDocument;
 let state=states.get(panel);
 const el=(tag,text,cls)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 if(!state){
  const wrap=el('details',undefined,'rb-timeline');wrap.open=true;wrap.style.cssText='flex-basis:100%;min-width:0;width:100%;border:1px solid #b7c9be;border-radius:8px;padding:10px;box-sizing:border-box';
  const css=el('style');css.textContent='.rb-timeline summary{cursor:pointer;font-weight:700}.rb-timeline .rb-tl-row{display:grid;grid-template-columns:200px minmax(var(--tl-width),1fr);min-width:calc(200px + var(--tl-width));border-bottom:1px solid #dbe3dd}.rb-timeline .rb-tl-name{position:sticky;left:0;z-index:2;background:#f5f8f6;color:#123f31;padding:8px;overflow-wrap:anywhere;display:flex;flex-direction:column;justify-content:center;min-width:0}.rb-timeline .rb-tl-track{position:relative;min-height:58px;background:repeating-linear-gradient(to right,#b7c9be55 0px,#b7c9be55 1px,transparent 1px,transparent var(--tl-step))}.rb-timeline .rb-tl-axis{min-height:32px}.rb-timeline .rb-tl-tick{position:absolute;top:7px;transform:translateX(-50%);white-space:nowrap;font-size:11px}.rb-timeline .rb-tl-bar{position:absolute;top:28px;height:17px;min-width:10px;max-width:100%;padding:0;border:0;border-radius:4px;cursor:pointer;box-sizing:border-box}.rb-timeline .rb-tl-bar:focus-visible{outline:3px solid #111;outline-offset:3px}.rb-timeline .rb-tl-indicator{position:absolute;top:4px;white-space:nowrap;font-size:12px;font-weight:600;transform:translateX(-50%);pointer-events:none;color:inherit}.rb-timeline .rb-tl-now{position:absolute;top:0;bottom:0;border-left:2px dashed #dc2626;pointer-events:none;z-index:1}.rb-timeline .rb-tl-scroll{overflow-x:auto;max-width:100%;border:1px solid #dbe3dd;border-radius:6px}.rb-timeline .rb-tl-controls{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:10px 0}.rb-timeline .rb-tl-name small{font-weight:400}.rb-timeline .rb-tl-name button{padding:0;background:none;border:0;color:inherit;text-align:left;text-decoration:underline;cursor:pointer;font-weight:600}.rb-timeline .rb-tl-note{font-size:13px;line-height:1.5;margin:8px 0}.rb-timeline .rb-tl-legend{display:flex;gap:10px;flex-wrap:wrap;font-size:12px;margin:8px 0}.rb-timeline .rb-tl-legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:4px;vertical-align:middle}@media(max-width:600px){.rb-timeline .rb-tl-row{grid-template-columns:145px minmax(var(--tl-width),1fr);min-width:calc(145px + var(--tl-width))}}';
  const title=el('summary','Tournament Time Timeline · เวลาไทย (UTC+7)');
  const note=el('p','แท่ง = เวลาเริ่มคู่แรกถึงเวลาเริ่มคู่สุดท้ายที่ทราบ ไม่ใช่เวลาแข่งขันต่อเนื่องหรือเวลาจบ · คลิกแท่งหรือชื่อรายการเพื่อดู Match','rb-tl-note');
  const controls=el('div',undefined,'rb-tl-controls');
  const windowLabel=el('label','ช่วงเวลา '),windowSelect=el('select');
  for(const [v,t] of [['0,1440','00:00–24:00'],['0,360','00:00–06:00'],['360,720','06:00–12:00'],['720,1080','12:00–18:00'],['1080,1440','18:00–24:00']]){const o=el('option',t);o.value=v;windowSelect.append(o);}windowLabel.append(windowSelect);
  const tickLabel=el('label','ระยะเส้นเวลา '),tickSelect=el('select');
  for(const v of [60,30,15]){const o=el('option',v+' นาที');o.value=String(v);tickSelect.append(o);}tickLabel.append(tickSelect);
  const selectedLabel=el('label'),selectedOnly=el('input');selectedOnly.type='checkbox';selectedOnly.checked=true;selectedLabel.append(selectedOnly,doc.createTextNode(' เฉพาะรายการที่ติ๊กเลือก'));
  const pointsLabel=el('label'),pointsOn=el('input');pointsOn.type='checkbox';pointsOn.checked=true;pointsLabel.append(pointsOn,doc.createTextNode(' แสดงจุดเวลาเริ่มแต่ละคู่'));
  const exportBtn=el('button','Export Timeline CSV'),full=el('button','ขยายเต็มหน้าจอ');exportBtn.type=full.type='button';
  full.hidden=typeof wrap.requestFullscreen!=='function'||!doc.fullscreenEnabled;
  controls.append(windowLabel,tickLabel,selectedLabel,pointsLabel,exportBtn,full);
  const legend=el('div',undefined,'rb-tl-legend'),status=el('p',undefined,'rb-tl-note');status.setAttribute('role','status');
  const scroll=el('div',undefined,'rb-tl-scroll'),unknown=el('div',undefined,'rb-tl-note');
  const density=el('div',undefined,'rb-tl-note');density.setAttribute('aria-live','polite');
  css.textContent+=' .rb-timeline .rb-tl-point{position:absolute;top:47px;width:9px;height:9px;border-radius:50%;border:1px solid white;transform:translateX(-50%);padding:0;z-index:2;cursor:pointer}.rb-timeline .rb-tl-point:focus-visible{outline:2px solid #111;outline-offset:2px}.rb-timeline .rb-tl-track:not(.rb-tl-axis){min-height:72px}.rb-timeline:fullscreen{background:#fff;color:#123f31;overflow:auto;padding:20px}.rb-timeline .rb-tl-density{display:flex;align-items:end;gap:2px;height:50px;margin:6px 0}.rb-timeline .rb-tl-density span{flex:1;min-width:0;background:#4d806c;min-height:1px}.rb-timeline .rb-tl-density span[data-peak]{background:#b45309}';
  wrap.append(title,css,note,controls,legend,status,density,scroll,unknown);panel.append(wrap);
  state={wrap,windowSelect,tickSelect,selectedOnly,pointsOn,legend,status,density,scroll,unknown,options};
  states.set(panel,state);
  for(const c of [windowSelect,tickSelect,selectedOnly,pointsOn])c.addEventListener('change',()=>render(state));
  wrap.addEventListener('toggle',()=>{if(wrap.open)updateClock(state);});
  exportBtn.onclick=()=>{const o=state.options,[lo,hi]=state.windowSelect.value.split(',').map(Number),entries=o.entries.filter(e=>!selectedOnly.checked||e.checked);
   const url=root.URL.createObjectURL(new Blob([timelineCSV(entries,o.sport,o.date,lo,hi)],{type:'text/csv;charset=utf-8'})),a=el('a');a.href=url;a.download='Rallybook-timeline-'+o.sport+'-'+o.date+'.csv';a.click();root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);};
  full.onclick=async()=>{try{if(doc.fullscreenElement===wrap)await doc.exitFullscreen();else await wrap.requestFullscreen();}catch{state.status.textContent+=' · เบราว์เซอร์ไม่อนุญาตโหมดเต็มหน้าจอ';}};
  wrap.addEventListener('fullscreenchange',()=>{full.textContent=doc.fullscreenElement===wrap?'ออกจากเต็มหน้าจอ':'ขยายเต็มหน้าจอ';});
  state.timer=root.setInterval(()=>{if(!wrap.isConnected){root.clearInterval(state.timer);states.delete(panel);return;}if(wrap.open)updateClock(state);},60000);
 }
 state.options=options;render(state);
 function updateClock(s){
  const now=bangkok(),[lo,hi]=s.windowSelect.value.split(',').map(Number);
  const show=now.date===s.options.date&&now.minute>=lo&&now.minute<hi;
  for(const line of s.scroll.querySelectorAll('.rb-tl-now')){line.hidden=!show;if(show)line.style.left=(100*(now.minute-lo)/(hi-lo))+'%';}
  if(s.clock)s.clock.textContent=show?'เวลาปัจจุบัน '+hhmm(now.minute)+' น.':'';
 }
 function render(s){
  const o=s.options,[lo,hi]=s.windowSelect.value.split(',').map(Number),step=Number(s.tickSelect.value),pct=n=>100*(n-lo)/(hi-lo);
  const all=o.entries.filter(e=>!s.selectedOnly.checked||e.checked);
  const rows=all.map(e=>({...e,r:range(e.g),kind:category(e.g,o.sport)}));
  const timed=rows.filter(e=>visibleRange(e.r,lo,hi)),missing=rows.filter(e=>!e.r);
  s.legend.replaceChildren();
  const keys=o.sport==='tennis'?Object.keys(LABELS):[o.sport];
  for(const k of keys){const label=el('span'),dot=el('i');dot.style.background=COLORS[k];label.append(dot,doc.createTextNode(LABELS[k]||SPORTS[k]));s.legend.append(label);}
  const nowLabel=el('span','เส้นประแดง = เวลาปัจจุบัน');nowLabel.style.color='#b91c1c';s.legend.append(nowLabel);
  s.status.textContent='วันที่ '+o.date+' · '+timed.length+' รายการในช่วงที่เลือก · ไม่ทราบเวลา '+missing.length+' รายการ · นอกช่วง '+(rows.length-timed.length-missing.length)+' รายการ';
  s.clock=el('span');s.status.append(doc.createTextNode(' · '),s.clock);
  const bins=kickoffBuckets(all,lo,hi,step),peak=Math.max(0,...bins.map(b=>b.count)),total=bins.reduce((n,b)=>n+b.count,0);
  s.density.replaceChildren(el('strong','จำนวนคู่ตามเวลาเริ่มจริงที่ทราบ (ไม่ใช่จำนวน Live)'));
  if(total){const peakText=bins.filter(b=>b.count===peak).map(b=>hhmm(b.start)+'–'+hhmm(b.end)).join(', ');s.density.append(el('p','เริ่มแข่งในช่วง '+total+' คู่ · สูงสุด '+peak+' คู่ / '+step+' นาที · '+peakText));
   const chart=el('div',undefined,'rb-tl-density');chart.setAttribute('aria-label','กราฟจำนวนคู่ที่เริ่มในแต่ละช่วงเวลา');for(const b of bins){const col=el('span');col.style.height=(100*b.count/peak)+'%';col.title=hhmm(b.start)+'–'+hhmm(b.end)+' : '+b.count+' Match';if(b.count===peak)col.dataset.peak='';chart.append(col);}s.density.append(chart);
  }else s.density.append(el('p','ไม่มีเวลาเริ่มที่ยืนยันได้ในช่วงนี้'));
  const left=s.scroll.scrollLeft;s.scroll.replaceChildren();
  s.scroll.style.setProperty('--tl-width',Math.max(720,(hi-lo)/step*44)+'px');s.scroll.style.setProperty('--tl-step',pct(lo+step)+'%');
  const makeRow=()=>{const row=el('div',undefined,'rb-tl-row'),name=el('div',undefined,'rb-tl-name'),track=el('div',undefined,'rb-tl-track');row.append(name,track);s.scroll.append(row);return {name,track};};
  const line=track=>{const n=el('span',undefined,'rb-tl-now');n.hidden=true;n.setAttribute('aria-hidden','true');track.append(n);};
  const axis=makeRow();axis.name.textContent='ลีก / ทัวร์นาเมนต์';axis.track.classList.add('rb-tl-axis');
  for(let t=lo;t<=hi;t+=step){const tick=el('span',hhmm(t),'rb-tl-tick');tick.style.left=pct(t)+'%';if(t===lo)tick.style.transform='none';if(t===hi)tick.style.transform='translateX(-100%)';axis.track.append(tick);}line(axis.track);
  const labelFor=e=>[e.g.title,e.desc.countryLabel||e.g.country,e.desc.typeLabel||e.desc.category||e.g.level].filter(Boolean).join(' · ');
  const counts=e=>e.g.matches+' Match · Live '+(e.g.live||0)+' · ทราบเวลา '+(e.g.timedMatches||0)+'/'+(e.g.timeEligible||0);
  const open=e=>{if(typeof e.open==='function')e.open();};
  for(const e of timed){const rr=visibleRange(e.r,lo,hi),{name,track}=makeRow(),btn=el('button',e.g.title);btn.type='button';btn.onclick=()=>open(e);name.append(btn,el('small',[e.desc.countryLabel||e.g.country,e.desc.typeLabel||e.desc.category||e.g.level].filter(Boolean).join(' · ')),el('small',counts(e)));
   const label=hhmm(e.r.first)+'–'+hhmm(e.r.last)+' · '+e.g.matches+' Match',indicator=el('span',label,'rb-tl-indicator');const middle=pct((rr.first+rr.last)/2);indicator.style.left=middle+'%';if(middle<15){indicator.style.transform='none';indicator.style.left='0';}else if(middle>85){indicator.style.transform='translateX(-100%)';indicator.style.left='100%';}
   const bar=el('button',undefined,'rb-tl-bar');bar.type='button';bar.style.left=pct(rr.first)+'%';bar.style.width=(pct(rr.last)-pct(rr.first))+'%';bar.style.background=COLORS[e.kind];if(rr.first===rr.last)bar.style.transform='translateX(-50%)';bar.title=labelFor(e)+' | '+label+' | '+counts(e);bar.setAttribute('aria-label',bar.title);bar.onclick=()=>open(e);track.append(indicator,bar);
   if(s.pointsOn.checked)for(const point of kickoffPoints(e.g,lo,hi)){const dot=el('button',undefined,'rb-tl-point');dot.type='button';dot.style.left=pct(point.minute)+'%';dot.style.background=COLORS[e.kind];dot.title=point.time+' · '+point.count+' Match';dot.setAttribute('aria-label',e.g.title+' '+dot.title);dot.onclick=()=>open(e);track.append(dot);}
   line(track);
  }
  if(!timed.length)s.scroll.append(el('p','ไม่มีรายการที่ทราบเวลาในช่วงที่เลือก','rb-tl-note'));
  s.unknown.replaceChildren();
  if(missing.length){s.unknown.append(el('strong','TBD / ยังไม่ทราบเวลา ('+missing.length+' รายการ)'));for(const e of missing){const p=el('p'),b=el('button',labelFor(e)+' · '+counts(e));b.type='button';b.onclick=()=>open(e);p.append(b);s.unknown.append(p);}}
  s.scroll.scrollLeft=left;updateClock(s);
 }
}
const api={minute,hhmm,range,visibleRange,category,bangkok,kickoffPoints,kickoffBuckets,timelineCSV,mount};
if(typeof module==='object'&&module.exports)module.exports=api;
else root.RallybookTournamentTimeline=api;
})(typeof window!=='undefined'?window:globalThis);
