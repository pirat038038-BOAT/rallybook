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
  controls.append(windowLabel,tickLabel,selectedLabel);
  const legend=el('div',undefined,'rb-tl-legend'),status=el('p',undefined,'rb-tl-note');status.setAttribute('role','status');
  const scroll=el('div',undefined,'rb-tl-scroll'),unknown=el('div',undefined,'rb-tl-note');
  wrap.append(title,css,note,controls,legend,status,scroll,unknown);panel.append(wrap);
  state={wrap,windowSelect,tickSelect,selectedOnly,legend,status,scroll,unknown,options};
  states.set(panel,state);
  for(const c of [windowSelect,tickSelect,selectedOnly])c.addEventListener('change',()=>render(state));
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
   const bar=el('button',undefined,'rb-tl-bar');bar.type='button';bar.style.left=pct(rr.first)+'%';bar.style.width=(pct(rr.last)-pct(rr.first))+'%';bar.style.background=COLORS[e.kind];if(rr.first===rr.last)bar.style.transform='translateX(-50%)';bar.title=labelFor(e)+' | '+label+' | '+counts(e);bar.setAttribute('aria-label',bar.title);bar.onclick=()=>open(e);track.append(indicator,bar);line(track);
  }
  if(!timed.length)s.scroll.append(el('p','ไม่มีรายการที่ทราบเวลาในช่วงที่เลือก','rb-tl-note'));
  s.unknown.replaceChildren();
  if(missing.length){s.unknown.append(el('strong','TBD / ยังไม่ทราบเวลา ('+missing.length+' รายการ)'));for(const e of missing){const p=el('p'),b=el('button',labelFor(e)+' · '+counts(e));b.type='button';b.onclick=()=>open(e);p.append(b);s.unknown.append(p);}}
  s.scroll.scrollLeft=left;updateClock(s);
 }
}
const api={minute,hhmm,range,visibleRange,category,bangkok,mount};
if(typeof module==='object'&&module.exports)module.exports=api;
else root.RallybookTournamentTimeline=api;
})(typeof window!=='undefined'?window:globalThis);
