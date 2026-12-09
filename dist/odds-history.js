(()=>{'use strict';const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),types={'1x2':'1X2',doubleChance:'Double Chance',moneyline:'Home/Away · A/B',setHandicap:'Set Handicap',gameHandicap:'Game Handicap',handicap:'Asian Handicap',totals:'Over/Under',correctScore:'Correct Score',oddEven:'Odd/Even'},head=['Match ID','ฝ่าย A','ฝ่าย B','ตลาด','ช่วง','หน่วย','เส้น','Bookmaker','ตัวเลือก','ราคา','ประเภท snapshot','เวลาราคาต้นทาง','เขตเวลาต้นทาง','เวลาตรวจ (Asia/Bangkok)','Provider','URL ต้นทาง'],stamp=s=>s?new Date(s).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ไม่ระบุ',values=r=>[r.matchId,r.a,r.b,types[r.market]||r.market,r.period,r.unit,r.line,r.bookmaker,r.selection,r.price,r.phase,r.quotedAt||'ไม่ระบุ',r.timezone,stamp(r.checkedAt),r.provider,r.source];
function latest(records){const map=new Map();for(const r of records){const key=[r.matchId,r.market,r.period,r.unit,r.line,r.bookmaker,r.selection,r.provider,r.phase].join('|'),old=map.get(key);if(!old||Date.parse(r.checkedAt)>Date.parse(old.checkedAt))map.set(key,r)}return [...map.values()]}
function csv(rows){return '\uFEFF'+[head,...rows.map(values)].map(row=>row.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n')}

// Trend data is scoped to exactly one match, market, period, unit and line.
// An observed snapshot is not a timestamped bookmaker price change.
const lineKey=v=>{const s=String(v??'').trim();return /^[+-]?\d+(?:\.\d+)?$/.test(s)?String(Number(s)):s};
const groupKey=r=>JSON.stringify([r.period||'',r.unit||'',lineKey(r.line)]);
function trendGroups(rows){
 const groups=new Map();
 for(const r of rows){
  if(!Number.isFinite(r.price)||r.price<=1)continue;
  const key=groupKey(r);
  if(!groups.has(key))groups.set(key,{key,period:r.period||'',unit:r.unit||'',line:lineKey(r.line),rows:[]});
  groups.get(key).rows.push(r);
 }
 return [...groups.values()].sort((a,b)=>a.period.localeCompare(b.period)||a.unit.localeCompare(b.unit)||(a.line!==''&&b.line!==''&&Number.isFinite(Number(a.line))&&Number.isFinite(Number(b.line))?Number(a.line)-Number(b.line):a.line.localeCompare(b.line)));
}
function exactTime(value){
 // DD.MM. HH:MM and unknown source timezone cannot be put on an absolute time axis.
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})$/i.test(value))return null;
 const t=Date.parse(value);return Number.isFinite(t)?t:null;
}
// Keep historical price labels and explicit stage on both time axes.
const chartPhase=r=>({open:'opening',close:'closing'}[quotePhaseToken(r.phase)]||quotePhaseToken(r.phase)||'source_display');
const historicalChartRow=r=>[chartPhase(r),quotePhaseToken(r.stage)].some(p=>['opening','open','previous','closing','close','final'].includes(p));
const seriesKey=r=>JSON.stringify([r.bookmaker||'ไม่ระบุ Bookmaker',r.provider||'',r.selection||'',chartPhase(r),explicitQuoteStage(r)]);
function trendSeries(rows,basis='observed',selection='',books=null){
 const map=new Map();let excluded=0,unknownBooks=0;
 for(const r of rows){
  if(selection&&r.selection!==selection)continue;
  const book=r.bookmaker||'ไม่ระบุ Bookmaker';
  if(books&&!books.has(book))continue;
  if(!Number.isFinite(r.price)||r.price<=1)continue;
  if(!r.bookmaker||r.bookmaker==='ไม่ระบุ Bookmaker'){unknownBooks++;continue}
  const phase=chartPhase(r),stage=explicitQuoteStage(r);
  // Historical prices are not contemporaneous observations. They can
  // appear separately only with an explicit source price timestamp.
  const t=basis==='quoted'?exactTime(r.quotedAt):historicalChartRow(r)?null:exactTime(r.checkedAt);
  if(t===null){excluded++;continue}
  const key=seriesKey(r);
  if(!map.has(key))map.set(key,{key,book,provider:r.provider||'',selection:r.selection||'',phase,stage,points:new Map()});
  const points=map.get(key).points,old=points.get(t);
  if(old&&old.price!==r.price){
   // Conflicting quotes at an identical instant are not resolved by row order.
   points.set(t,{t,conflict:true,price:null});continue;
  }
  if(!old)points.set(t,{t,price:r.price,record:r});
 }
 const series=[...map.values()].map(s=>({...s,points:[...s.points.values()].sort((a,b)=>a.t-b.t)})).sort((a,b)=>a.key.localeCompare(b.key));
 return {series,excluded,unknownBooks};
}
const trendPalette=['#136f63','#b84d2f','#315eb5','#8754a2','#997019','#c03971','#247da3','#597033','#a25b21','#51546c','#007d98','#8b4a63'];
function trendColor(series,index){return series.color||trendPalette[index%trendPalette.length]||'#136f63'}
function colorSeries(series){
 const keys=new Map();return series.map(s=>{
  const key=s.key.startsWith('overview:')?s.key:JSON.stringify([s.book,s.provider,s.phase,s.stage]);
  if(!keys.has(key))keys.set(key,keys.size);
  const i=keys.get(key);return {...s,color:s.color||(i<trendPalette.length?trendPalette[i]:'hsl('+Math.round((i*137.508)%360)+' 68% 38%)')};
 });
}
const phaseLabel=p=>({source_display:'ราคาที่พบ',open:'ราคาเปิด',close:'ราคาปิด',opening:'ราคาเปิด',previous:'ราคาก่อนหน้า'}[p]||p);
const seriesLabel=s=>[s.book,s.selection,s.provider,s.phase?phaseLabel(s.phase):'',({pre:'ก่อนแข่ง',live:'In-Play'})[s.stage]||''].filter(Boolean).join(' · ');
const trendStamp=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(new Date(t));
const fmtPrice=v=>Number(v).toFixed(2);
function trendStats(s){
 const p=s.points.filter(p=>!p.conflict),first=p[0],last=p[p.length-1];
 let min=null,max=null;for(const point of p){if(!min||point.price<min.price)min=point;if(!max||point.price>max.price)max=point}
 const delta=p.length>1?last.price-first.price:null;
 return {count:p.length,first,last,min,max,delta,deltaPct:delta!==null&&first.price>0?delta/first.price*100:null,conflicts:s.points.length-p.length};
}

function statsTable(series,label='Bookmaker / ตัวเลือก / แหล่ง'){
 if(!series.length)return '<p>ยังไม่มีข้อมูลในตัวกรองนี้</p>';
 const price=p=>p?fmtPrice(p.price):'—',signed=(v,suffix='')=>v==null?'—':(v>0?'+':'')+v.toFixed(2)+suffix;
 return '<table><thead><tr><th>'+esc(label)+'</th><th>ราคาแรกที่พบ</th><th>ราคาล่าสุดที่พบ</th><th>ต่ำสุด</th><th>สูงสุด</th><th>เปลี่ยนแปลง</th><th>เปลี่ยนแปลง %</th><th>จำนวนจุด</th></tr></thead><tbody>'+series.map(s=>{const t=trendStats(s);return '<tr><td>'+esc(seriesLabel(s))+'</td><td>'+price(t.first)+'</td><td>'+price(t.last)+'</td><td>'+price(t.min)+'</td><td>'+price(t.max)+'</td><td>'+signed(t.delta)+'</td><td>'+signed(t.deltaPct,'%')+'</td><td>'+t.count+'</td></tr>'}).join('')+'</tbody></table>';
}
const lineMarkets=new Set(['handicap','setHandicap','gameHandicap','totals']);
const hasLineMarket=(market,g)=>lineMarkets.has(market)||(market==='moneyline'&&g.line!==''&&Number.isFinite(Number(g.line)));
function outcomeKey(market,v){
 v=String(v??'').trim();const u=v.toUpperCase();
 if(market==='1x2')return ({A:'1',HOME:'1',B:'2',AWAY:'2',DRAW:'X'})[u]||u;
 if(market==='doubleChance')return ({AX:'1X',AB:'12',XB:'X2',X1:'1X','2X':'X2','21':'12'})[u]||u;
 if(['moneyline','handicap','setHandicap','gameHandicap'].includes(market))return ({'1':'A','2':'B',HOME:'A',AWAY:'B'})[u]||u;
 if(market==='totals')return ({OVER:'Over',UNDER:'Under',O:'Over',U:'Under'})[u]||v;
 if(market==='oddEven')return ({ODD:'Odd',EVEN:'Even'})[u]||v;
 return v;
}
function outcomesFor(market,rows){
 const expected=({'1x2':['1','X','2'],doubleChance:['1X','12','X2'],moneyline:['A','B'],handicap:['A','B'],setHandicap:['A','B'],gameHandicap:['A','B'],totals:['Over','Under'],oddEven:['Odd','Even']})[market]||[];
 return [...new Set([...expected,...rows.map(r=>outcomeKey(market,r.selection)).filter(Boolean).sort()])];
}
function overviewSeries(rows,market,group,basis='observed',mode='fixed',bucketMinutes=60){
 const bucketMs=([1,5,15,60].includes(Number(bucketMinutes))?Number(bucketMinutes):60)*60000;
 const outcomes=outcomesFor(market,group.rows),moving=mode==='moving'&&hasLineMarket(market,group);
 const slices=new Map();
 for(const r of rows){
  if(r.market!==market||(r.period||'')!==group.period||(r.unit||'')!==group.unit||(!moving&&lineKey(r.line)!==group.line))continue;
  if(!Number.isFinite(r.price)||r.price<=1||!r.bookmaker||r.bookmaker==='ไม่ระบุ Bookmaker')continue;
  if(historicalChartRow(r)||!['source_display','current','live','prematch','inplay','in_play'].includes(chartPhase(r)))continue;
  const t=exactTime(basis==='quoted'?r.quotedAt:r.checkedAt);if(t===null)continue;
  const sel=outcomeKey(market,r.selection),line=lineKey(r.line),book=String(r.bookmaker).trim().toLowerCase();
  if(!outcomes.includes(sel)||(moving&&(line===''||!Number.isFinite(Number(line)))))continue;
  const key=JSON.stringify([t,line,book,r.provider||'',chartPhase(r),explicitQuoteStage(r),r.sourceMatchId??'',r.source??'']);
  if(!slices.has(key))slices.set(key,{t,line,book,prices:new Map()});
  const snap=slices.get(key),old=snap.prices.get(sel);
  if(old!==undefined&&old!==r.price)snap.prices.set(sel,null);else if(old===undefined)snap.prices.set(sel,r.price);
 }
 const buckets=new Map(),complete=market!=='correctScore';
 for(const snap of slices.values()){
  if(complete&&!outcomes.every(o=>Number.isFinite(snap.prices.get(o))))continue;
  const hour=Math.floor(snap.t/bucketMs)*bucketMs;
  if(!buckets.has(hour))buckets.set(hour,new Map());
  const lines=buckets.get(hour);if(!lines.has(snap.line))lines.set(snap.line,new Map());
  const books=lines.get(snap.line),old=books.get(snap.book);
  if(!old||snap.t>old.t)books.set(snap.book,snap);
  else if(snap.t===old.t){
   const merged=new Map(old.prices);
   for(const [k,v] of snap.prices){if(merged.has(k)&&merged.get(k)!==v)merged.set(k,null);else if(!merged.has(k))merged.set(k,v)}
   books.set(snap.book,{...old,prices:merged});
  }
 }
 const data=[],series=[];
 for(const [t,lines] of [...buckets].sort((a,b)=>a[0]-b[0])){
  const ranked=[...lines].map(([line,books])=>({line,books:[...books.values()].filter(b=>!complete||outcomes.every(o=>Number.isFinite(b.prices.get(o))))})).filter(v=>v.books.length);
  ranked.sort((a,b)=>b.books.length-a.books.length||(a.line!==''&&b.line!==''&&Number.isFinite(Number(a.line))&&Number.isFinite(Number(b.line))?Number(a.line)-Number(b.line):a.line.localeCompare(b.line)));
  if(!ranked.length)continue;
  const selected=ranked[0],prices={};
  for(const o of outcomes){const values=selected.books.map(b=>b.prices.get(o)).filter(Number.isFinite);if(values.length)prices[o]={price:values.reduce((a,b)=>a+b,0)/values.length,count:values.length}}
  data.push({t,line:selected.line,prices,bookCount:selected.books.length});
 }
 for(const o of outcomes){
  const points=data.map(d=>d.prices[o]?{t:d.t,price:d.prices[o].price,record:{quotedAt:null},count:d.prices[o].count,line:d.line}:{t:d.t,conflict:true,price:null});
  if(points.some(p=>!p.conflict))series.push({key:'overview:'+o,book:'ราคาเฉลี่ย',selection:o,points});
 }
 if(hasLineMarket(market,group)){
  const points=data.map(d=>d.line!==''&&Number.isFinite(Number(d.line))?{t:d.t,price:Number(d.line),record:{quotedAt:null},count:d.bookCount}:{t:d.t,conflict:true,price:null});
  if(points.some(p=>!p.conflict))series.push({key:'overview:line',book:'เส้นต่อรอง',selection:'',axis:'line',color:'#8754a2',points});
 }
 return {series,data,outcomes};
}
// Time windows are relative to the last verified point, not the current clock.
const windowHours=['all','6','12','24','48','72','168','custom'];
const normalizeWindow=v=>windowHours.includes(String(v))?String(v):'all';
const timeWindowOptions=()=>windowHours.map(h=>'<option value="'+h+'">'+(h==='all'?'ทั้งหมด':h==='custom'?'กำหนดวันและเวลาเอง':h+' ชั่วโมงล่าสุดที่มีข้อมูล')+'</option>').join('');
function thaiMinute(value){
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value))return null;
 const t=Date.parse(value+':00+07:00');
 return Number.isFinite(t)&&new Date(t+7*3600000).toISOString().slice(0,16)===value?t:null;
}
function customWindowFields(attr){
 return '<label hidden>เริ่มต้น (เวลาไทย)<input type="datetime-local" '+attr+'="start" step="60" disabled></label><label hidden>สิ้นสุด (เวลาไทย)<input type="datetime-local" '+attr+'="end" step="60" disabled></label>';
}
function rangeInputs(q,old){
 const range=q('window'),start=q('start'),end=q('end');
 if(range)range.value=normalizeWindow(old.hours);
 if(start)start.value=old.start||'';if(end)end.value=old.end||'';
 return {range,start,end,read(){
  const hours=normalizeWindow(range?.value),custom=hours==='custom';
  for(const field of [start,end])if(field){field.disabled=!custom;if(field.parentElement)field.parentElement.hidden=!custom}
  return {hours,start:start?.value||'',end:end?.value||''};
 },bind(render){for(const field of [range,start,end])if(field)field.onchange=render}};
}
function windowBounds(points,setting){
 const h=normalizeWindow(typeof setting==='object'?setting?.hours:setting);if(h==='all')return null;
 if(h==='custom'){
  const start=thaiMinute(setting?.start),end=thaiMinute(setting?.end);
  return start===null||end===null||end<start?{invalid:true}:{start,end:end+59999,custom:true};
 }
 let end=-Infinity;for(const p of points)if(!p.conflict&&Number.isFinite(p.t))end=Math.max(end,p.t);
 return Number.isFinite(end)?{start:end-Number(h)*3600000,end}:null;
}
function withinWindow(p,bounds){return !bounds||(!bounds.invalid&&(bounds.custom?p.t>=bounds.start:p.t>bounds.start)&&p.t<=bounds.end)}
function windowTrend(model,reference,hours){
 const bounds=windowBounds(reference.series.flatMap(s=>s.points),hours);
 return {...model,series:model.series.map(s=>({...s,points:s.points.filter(p=>withinWindow(p,bounds))})).filter(s=>s.points.length),bounds};
}
function windowOverview(model,hours){
 const bounds=windowBounds(model.data,hours);
 return {...model,data:model.data.filter(p=>withinWindow(p,bounds)),series:model.series.map(s=>({...s,points:s.points.filter(p=>withinWindow(p,bounds))})).filter(s=>s.points.some(p=>!p.conflict)),bounds};
}
function windowNote(bounds){return bounds?(bounds.invalid?' · กรุณาระบุวันและเวลาเริ่มต้น–สิ้นสุดให้ถูกต้อง':' · ช่วงเวลาไทย'+(bounds.custom?'ตั้งแต่ ':'หลัง ')+trendStamp(bounds.start)+' ถึง '+trendStamp(bounds.end)):''}
// Visual-only viewport: zoom and hide lines without changing the statistics,
// archive, bookmaker average, or selected date range.
function chartDomain(series){
 let lo=Infinity,hi=-Infinity;for(const s of series)for(const p of s.points)if(!p.conflict&&Number.isFinite(p.t)){lo=Math.min(lo,p.t);hi=Math.max(hi,p.t)}
 return Number.isFinite(lo)?[lo,hi]:null;
}
function viewportModel(series,zoom=1,position=100,hidden=[],reference=null){
 const full=reference||chartDomain(series),z=[1,2,4,8,16].includes(Number(zoom))?Number(zoom):1,pos=Math.max(0,Math.min(100,Number.isFinite(Number(position))?Number(position):100)),omit=new Set(hidden);
 const span=full?(full[1]-full[0])/z:0,start=full?full[0]+(full[1]-full[0]-span)*pos/100:0,domain=full?[start,start+span]:null;
 const visible=series.filter(s=>!omit.has(s.key)).map(s=>({...s,points:s.points.filter(p=>!domain||(p.t>=domain[0]&&p.t<=domain[1]))}));
 return {series:visible,domain,full,zoom:z,position:pos};
}
const chartExportHead=['Match ID','กีฬา','ฝ่าย A','ฝ่าย B','ตลาด','ช่วง','หน่วย','เส้นต่อรอง','ประเภทกราฟ','แกนเวลา','เวลาไทย UTC+7','เวลา UTC','Bookmaker / กลุ่ม','ตัวเลือก','Provider','Snapshot','ราคา / เส้น','จำนวน Bookmaker','เวลาราคาต้นทาง','URL ต้นทาง'];
function chartExportRows(series,context={}){
 const rows=[];
 for(const s of series)for(const p of s.points){
  if(p.conflict||!Number.isFinite(p.price)||!Number.isFinite(p.t))continue;
  const r=p.record||{},aggregate=context.kind==='overview';
  rows.push([context.id||r.matchId||'',context.sport||r.sport||'',context.a||r.a||'',context.b||r.b||'',types[context.market]||context.market||'',context.period||r.period||'',context.unit||r.unit||'',p.line??context.line??r.line??'',aggregate?'ค่าเฉลี่ยรายชั่วโมง':'แยก Bookmaker',context.basis==='quoted'?'เวลาราคาต้นทาง':'เวลาตรวจพบราคา',trendStamp(p.t),new Date(p.t).toISOString(),s.book||'',s.axis==='line'?'เส้นต่อรอง':s.selection||'',s.provider||'',s.phase||r.phase||'',p.price,aggregate?(p.count??''):'',r.quotedAt||'',r.source||'']);
 }
 return rows.sort((a,b)=>a[11].localeCompare(b[11])||String(a[12]).localeCompare(String(b[12]))||String(a[13]).localeCompare(String(b[13])));
}
function chartExportCSV(rows,headers=chartExportHead){
 return '\uFEFF'+[headers,...rows].map(row=>row.map(v=>'"'+String(typeof v==='string'&&/^[\s]*[=+@-]/.test(v)?"'"+v:v??'').replace(/"/g,'""')+'"').join(',')).join('\r\n');
}
function chartExportSheets(rows,context,scope,domain){
 return [{name:'ข้อมูลราคา',rows:[chartExportHead,...rows]},{name:'รายละเอียด',filter:false,rows:[['รายการ','ค่า'],['Match ID',context.id||''],['กีฬา',context.sport||''],['ฝ่าย A',context.a||''],['ฝ่าย B',context.b||''],['ตลาด',types[context.market]||context.market||''],['ช่วง / หน่วย',[(context.period||''),(context.unit||'')].join(' / ')],['เส้นต่อรอง',context.mode==='moving'?'เปลี่ยนตามชั่วโมง':context.line??''],['ประเภทกราฟ',context.kind==='overview'?'ค่าเฉลี่ยรายชั่วโมง':'แยก Bookmaker'],['ขอบเขต',scope==='view'?'เฉพาะจุดที่เห็นบนกราฟ':'ทุกจุดตามตัวกรองเวลาและ Bookmaker'],['เริ่มต้น (ไทย)',domain?trendStamp(domain[0]):''],['สิ้นสุด (ไทย)',domain?trendStamp(domain[1]):''],['จำนวนจุด',rows.length],['หมายเหตุ','ไม่รวมจุดขัดแย้งหรือจุดที่ไม่มีเวลายืนยัน; ไม่มีการเติมราคา']]}];
}
// Native Excel XY charts retain each series' exact observation times.
function chartWorkbookSheets(rows,context,scope,domain,series){
 const sheets=chartExportSheets(rows,context,scope,domain),valid=series.filter(s=>s.points.some(p=>!p.conflict&&Number.isFinite(p.price)&&Number.isFinite(p.t)));
 const odds=valid.filter(s=>s.axis!=='line'),lines=valid.filter(s=>s.axis==='line');
 const groups=context.kind==='overview'?[['ภาพรวมราคา',odds],['เส้นต่อรอง',lines]]:[...new Set(odds.map(s=>s.selection))].map(o=>['กราฟ '+o,odds.filter(s=>s.selection===o)]);
 for(const [label,ss] of groups){
  if(!ss.length)continue;
  for(let offset=0;offset<ss.length;offset+=100){
   const chunk=ss.slice(offset,offset+100),points=chunk.map(s=>s.points.filter(p=>Number.isFinite(p.t)&&(p.conflict||Number.isFinite(p.price))).sort((a,b)=>a.t-b.t));
   const count=Math.max(...points.map(p=>p.length)),name=label+(ss.length>100?' '+(Math.floor(offset/100)+1):'');
   const grid=[chunk.flatMap(s=>['เวลาไทย · '+seriesLabel(s),seriesLabel(s)])];
   for(let i=0;i<count;i++)grid.push(points.flatMap(ps=>{const p=ps[i];return p?[{value:p.t/86400000+25569+7/24,style:10},p.conflict?'':{value:p.price,style:3}]:['','']}));
   sheets.push({name,rows:grid,filter:false,chart:{title:[label,context.market,context.period,context.unit,context.mode==='moving'?'เส้นเปลี่ยนตามชั่วโมง':context.line].filter(Boolean).join(' · '),yTitle:chunk[0].axis==='line'?'เส้นต่อรอง':'ราคา',series:chunk.map((s,i)=>({name:seriesLabel(s),xCol:i*2,yCol:i*2+1,count:points[i].length}))}});
  }
 }
 return sheets;
}
function exportContext(rows,market,g,basis,kind,mode){
 const r=g.rows[0]||rows[0]||{};
 return {id:r.matchId||'',sport:r.sport||'',a:r.a||'',b:r.b||'',market,period:g.period,unit:g.unit,line:g.line,basis,kind,mode};
}
// Batch exports never join matches, periods, units or handicap lines.
function batchExport(records,options={},withCharts=false){
 const ids=new Set(options.ids||[]),markets=new Set(options.markets||[]),books=options.books==null?null:new Set(options.books),kind=options.kind||'bookmaker',basis=options.basis==='quoted'?'quoted':'observed',settings=options.settings||'all';
 if(!ids.size||!markets.size)throw Error('กรุณาเลือกคู่แข่งขันและตลาดอย่างน้อยหนึ่งรายการ');
 if(ids.size>500)throw Error('เลือกได้สูงสุด 500 คู่ต่อไฟล์');
 if(!['bookmaker','overview','both'].includes(kind))throw Error('ประเภทกราฟไม่ถูกต้อง');
 if(windowBounds([],settings)?.invalid)throw Error('กรุณาระบุวันและเวลาเริ่มต้น–สิ้นสุดให้ถูกต้อง');
 const buckets=new Map();
 for(const r of records){if(!ids.has(r.matchId)||(options.sport&&r.sport&&r.sport!==options.sport))continue;if(!buckets.has(r.matchId))buckets.set(r.matchId,[]);buckets.get(r.matchId).push(r)}
 const data=[],index=[['Match ID','ฝ่าย A','ฝ่าย B','ตลาด','ช่วง','หน่วย','เส้นต่อรอง','ประเภท','จำนวนจุด','Sheet กราฟ','สถานะ']],chartSheets=[];
 const kinds=kind==='both'?['bookmaker','overview']:[kind];
 for(const id of ids){
  const all=overviewMarketRows(buckets.get(id)||[],id),sample=all[0]||{};
  for(const market of markets){
   const subset=all.filter(r=>r.market===market),groups=trendGroups(subset);
   if(!groups.length){index.push([id,sample.a||'',sample.b||'',types[market]||market,'','','','','0','','ไม่มีราคาตลาดนี้']);continue}
   for(const g of groups)for(const type of kinds){
    const context={...exportContext(subset,market,g,basis,type,'fixed'),sport:options.sport||sample.sport||'',id};
    let series;
    if(type==='overview')series=windowOverview(overviewSeries(subset,market,g,basis,'fixed'),settings).series;
    else{
     const normalized=g.rows.map(r=>({...r,selection:outcomeKey(market,r.selection)})),reference=trendSeries(normalized,basis),selected=trendSeries(normalized,basis,'',books);
     series=windowTrend(selected,reference,settings).series;
    }
    const rows=chartExportRows(series,context);
    if(data.length+rows.length>100000)throw Error('เกิน 100,000 จุดต่อไฟล์ กรุณาลดจำนวนคู่ ตลาด หรือช่วงเวลา');
    for(const row of rows)data.push(row);const names=[];
    if(withCharts&&rows.length){
     const groupSheets=chartWorkbookSheets(rows,context,'filtered',chartDomain(series),series).slice(2);
     if(chartSheets.length+groupSheets.length>150)throw Error('เกิน 150 Sheet กราฟ กรุณาลดตัวกรองหรือเลือก Excel เฉพาะข้อมูล');
     for(const sh of groupSheets){
      const name='G'+String(chartSheets.length+1).padStart(3,'0')+' '+market+' '+sh.name;
      sh.name=name.slice(0,31);sh.chart={...sh.chart,title:[id,context.a+' – '+context.b,sh.chart.title,type==='overview'?'ภาพรวม':'Bookmaker'].join(' · ')};
      names.push(sh.name);chartSheets.push(sh);
     }
    }
    index.push([id,context.a,context.b,types[market]||market,g.period,g.unit,g.line,type==='overview'?'ภาพรวม':'Bookmaker',rows.length,names.join(' / '),rows.length?'มีข้อมูล':'ไม่มีจุดราคาที่ใช้ได้']);
   }
  }
 }
 if(!data.length)throw Error('ไม่มีจุดราคาที่ใช้ได้ตามตัวกรอง');
 const summary=[['รายการ','ค่า'],['กีฬา',options.sport||''],['วันแข่ง',options.date||''],['จำนวนคู่ที่เลือก',ids.size],['จำนวนตลาดที่เลือก',markets.size],['ประเภทกราฟ',kind],['แกนเวลา',basis],['ช่วงเวลา',typeof settings==='object'?JSON.stringify(settings):settings],['Bookmaker',books?[...books].join(', '):'ทั้งหมด'],['จำนวนจุด',data.length],['หมายเหตุ','กราฟภาพรวมไม่ใช้ตัวกรอง Bookmaker; ทุกเส้นต่อรองแยกกัน; ไม่มีราคาสมมติ']];
 return {rows:data,sheets:[{name:'ข้อมูลราคา',rows:[chartExportHead,...data]},{name:'สารบัญ',rows:index},{name:'รายละเอียด',rows:summary,filter:false},...chartSheets]};
}
const archiveSports=['football','tennis','basketball','volleyball','badminton'];
const archiveKey=(sport,date,id)=>JSON.stringify([sport,date,id]);
function archivePlan(sports,start,end){
 const selected=[...new Set(sports||[])];
 if(!selected.length||selected.some(s=>!archiveSports.includes(s)))throw Error('กรุณาเลือกกีฬาให้ถูกต้อง');
 const a=thaiMinute(start+'T00:00'),b=thaiMinute(end+'T00:00');
 if(a===null||b===null||a>b)throw Error('กรุณาเลือกช่วงวันแข่งให้ถูกต้อง');
 const count=(b-a)/86400000+1;
 if(count>31||count*selected.length>35)throw Error('สูงสุด 31 วัน และรวมไม่เกิน 35 ชุดกีฬา/วันต่อครั้ง');
 const plan=[];
 for(let time=a;time<=b;time+=86400000){const date=new Date(time+7*3600000).toISOString().slice(0,10);for(const sport of selected)plan.push({sport,date})}
 return plan;
}
async function loadArchives(get,plan,progress=()=>{},active=()=>true){
 const records=[],report=[];
 for(const item of plan){
  if(!active())return null;
  const {sport,date}=item;
  try{
   const d=await get('odds-history/'+sport+'/'+date+'.json.gz');
   if(!active())return null;
   if(!Array.isArray(d?.records))throw Error('รูปแบบคลังราคาไม่ถูกต้อง');
   const rows=d.records.filter(r=>typeof r?.matchId==='string'&&r.matchId&&(!r.sport||r.sport===sport));
   if(rows.length!==d.records.length)throw Error('ข้อมูลกีฬาหรือ Match ID ไม่ตรงกับคลัง');
   if(records.length+rows.length>250000)throw Error('ข้อมูลดิบเกิน 250,000 รายการ กรุณาลดช่วงวัน');
   for(const r of rows)records.push({...r,sport,archiveDate:date,originalId:r.matchId,matchId:archiveKey(sport,date,r.matchId)});
   report.push({sport,date,status:rows.length?'loaded':'empty',count:rows.length,message:rows.length?'โหลดแล้ว':'ไฟล์ไม่มีรายการราคา'});
  }catch(e){
   if(!active())return null;
   if(String(e.message).includes('250,000'))throw e;
   report.push({sport,date,status:'unavailable',count:0,message:String(e.message||e)});
  }
  progress(report.length,plan.length);
 }
 return {records,report};
}
function multiBatchExport(records,options={},withCharts=false,report=[]){
 const selected=new Set(options.ids||[]),meta=new Map();
 for(const r of records)if(selected.has(r.matchId)&&!meta.has(r.matchId))meta.set(r.matchId,{id:r.originalId,sport:r.sport,date:r.archiveDate});
 const result=batchExport(records,{...options,sport:'',date:''},withCharts);
 const dataHead=[...chartExportHead,'วันแข่ง (คลังราคา)'];
 const data=result.rows.map(r=>{const m=meta.get(r[0]);if(!m)throw Error('ไม่พบข้อมูลอ้างอิง Match');return [m.id,...r.slice(1),m.date]});
 const index=result.sheets[1].rows.map((r,i)=>i===0?[...r,'กีฬา','วันแข่ง (คลังราคา)']:[meta.get(r[0])?.id||r[0],...r.slice(1),meta.get(r[0])?.sport||'',meta.get(r[0])?.date||'']);
 const summary=result.sheets[2].rows.map(r=>r[0]==='กีฬา'?['กีฬา',[...new Set([...meta.values()].map(m=>m.sport))].join(', ')]:r[0]==='วันแข่ง'?['วันแข่ง',[...new Set([...meta.values()].map(m=>m.date))].sort().join(', ')]:r);
 const chartSheets=result.sheets.slice(3).map(sh=>{
  const title=sh.chart.title,marker=title.indexOf(' · '),key=title.slice(0,marker),m=meta.get(key);
  return {...sh,chart:{...sh.chart,title:m?[m.sport,m.date,m.id,title.slice(marker+3)].join(' · '):title}};
 });
 const coverage={name:'สถานะคลังราคา',rows:[['กีฬา','วันแข่ง','สถานะ','จำนวนรายการดิบ','รายละเอียด'],...report.map(r=>[r.sport,r.date,r.status,r.count,r.message])]};
 return {rows:data,headers:dataHead,sheets:[{name:'ข้อมูลราคา',rows:[dataHead,...data]},{name:'สารบัญ',rows:index},{name:'รายละเอียด',rows:summary,filter:false},coverage,...chartSheets],chartCount:chartSheets.length};
}
// Data quality is an audit of stored archives against the canonical daily
// fixture snapshot, never an estimate of global or bookmaker market coverage.
const qualityOutcomes={'1x2':['1','X','2'],doubleChance:['1X','12','X2'],moneyline:['A','B'],handicap:['A','B'],setHandicap:['A','B'],gameHandicap:['A','B'],totals:['Over','Under'],oddEven:['Odd','Even']};
const qualityPct=(n,d)=>n===null||d===null||!d?null:Number((100*n/d).toFixed(2));
function qualityFixtures(doc,sport){
 if(!Array.isArray(doc?.matches))throw Error('รูปแบบรายการแข่งไม่ถูกต้อง');
 const map=new Map();
 for(const r of doc.matches){
  let row;
  if(sport==='tennis'){
   if(!Array.isArray(r)||typeof r[0]!=='string'||!r[0])throw Error('Match ID ไม่ถูกต้อง');
   const event=doc.events?.[r[2]]||{};
   row={id:r[0],a:doc.players?.[r[3]]?.name||r[3]||'',b:doc.players?.[r[4]]?.name||r[4]||'',league:event.title||'ไม่ระบุรายการ',country:event.country||event.hostName||'ไม่ระบุประเทศ',status:r[5]||'unconfirmed'};
  }else{
   if(typeof r?.id!=='string'||!r.id)throw Error('Match ID ไม่ถูกต้อง');
   row={id:r.id,a:r.a||'',b:r.b||'',league:r.competition||'ไม่ระบุรายการ',country:r.country||'ไม่ระบุประเทศ',status:r.status||'unconfirmed'};
  }
  if(!map.has(row.id))map.set(row.id,row);
 }
 return [...map.values()];
}
function qualityAudit(records,fixtures,scope,now=Date.now(),minutes=60,movementThreshold=20){
 const threshold=[10,20,30,50].includes(Number(movementThreshold))?Number(movementThreshold):20;
 const {sport,date,archiveStatus,fixtureStatus}=scope,available=['loaded','empty'].includes(archiveStatus),known=fixtureStatus==='loaded'||fixtureStatus==='empty',today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),currentDay=date===today;
 const fixtureMap=new Map((fixtures||[]).map(r=>[r.id,r])),state=new Map(),unique=new Map(),snapshots=new Map(),markets=new Map(Object.keys(types).map(m=>[m,{seen:new Set(),complete:new Set(),fresh:new Set(),books:new Set()}])),books=new Map(),providers=new Map();
 const anomalies={invalidPrice:0,invalidTime:0,futureTime:0,unknownMarket:0,unknownBook:0,missingProvider:0,duplicate:0,conflict:0,orphan:0,unexpectedSelection:0,missingLine:0};
 const matchState=id=>{if(!state.has(id))state.set(id,{any:false,named:false,complete:false,currentAt:null,latestAt:null,markets:new Set(),books:new Set(),providers:new Set(),providerMarkets:new Map(),completeProviders:new Map()});return state.get(id)};
 const current=r=>['source_display','current','live'].includes(r.phase||'source_display');
 const named=r=>typeof r.bookmaker==='string'&&!!r.bookmaker.trim()&&r.bookmaker.trim()!=='ไม่ระบุ Bookmaker';
 const dimension=(map,key,id,at,isFixture)=>{if(!map.has(key))map.set(key,{matches:new Set(),latestAt:null,records:0});const x=map.get(key);x.records++;if(isFixture)x.matches.add(id);x.latestAt=Math.max(x.latestAt??-Infinity,at)};
 for(const r of available?records:[]){
  const id=r.originalId||r.matchId,market=r.market==='handicap'&&r.unit==='sets'?'setHandicap':r.market==='handicap'&&r.unit==='games'?'gameHandicap':r.market,at=exactTime(r.checkedAt),book=named(r)?r.bookmaker.trim().toLowerCase():'',provider=String(r.provider||'').trim(),sel=outcomeKey(market,r.selection),line=lineKey(r.line);
  if(known&&!fixtureMap.has(id))anomalies.orphan++;
  if(!book)anomalies.unknownBook++;
  if(!provider)anomalies.missingProvider++;
  if(!Number.isFinite(r.price)||r.price<=1||r.price>=100000){anomalies.invalidPrice++;continue}
  if(at===null){anomalies.invalidTime++;continue}
  if(at>now){anomalies.futureTime++;continue}
  if(!markets.has(market)){anomalies.unknownMarket++;continue}
  if(!sel||(qualityOutcomes[market]&&!qualityOutcomes[market].includes(sel))){anomalies.unexpectedSelection++;continue}
  if(lineMarkets.has(market)&&(!line||!Number.isFinite(Number(line))||!r.period||!r.unit)){anomalies.missingLine++;continue}
  const snap=JSON.stringify([id,market,r.period||'',r.unit||'',line,book,provider,r.phase||'source_display',r.observationBasis||'',at]),key=JSON.stringify([snap,sel]),old=unique.get(key);
  if(old){if(old.prices.has(r.price))anomalies.duplicate++;else old.prices.add(r.price);continue}
  unique.set(key,{r,id,market,at,book,provider,sel,snap,prices:new Set([r.price])});
 }
 const movementSeries=new Map(),moves=[];
 for(const v of unique.values()){
  const {r:raw,id:mid,market:mk,at:instant,book:bk,provider:pv,sel:choice}=v;
  if(bk&&pv&&current(raw)&&fixtureMap.has(mid)){
   const key=JSON.stringify([mid,mk,raw.period||'',raw.unit||'',lineKey(raw.line),bk,pv,raw.phase||'source_display',choice]);
   if(!movementSeries.has(key))movementSeries.set(key,[]);movementSeries.get(key).push(v);
  }
  if(v.prices.size>1){anomalies.conflict++;continue}
  const {r,id,market,at,book,provider,sel,snap}=v;
  if(book)dimension(books,book,id,at,fixtureMap.has(id));if(provider)dimension(providers,provider,id,at,fixtureMap.has(id));
  if(!fixtureMap.has(id))continue;
  const x=matchState(id),m=markets.get(market);
  x.any=true;x.latestAt=Math.max(x.latestAt??-Infinity,at);x.markets.add(market);m.seen.add(id);
  if(book){x.named=true;x.books.add(book);m.books.add(book)}
  if(provider)x.providers.add(provider);
  if(!x.providerMarkets.has(market))x.providerMarkets.set(market,new Set());x.providerMarkets.get(market).add(provider);
  if(current(r)){x.currentAt=Math.max(x.currentAt??-Infinity,at);if(currentDay&&now-at<=minutes*60000)m.fresh.add(id)}
  if(book&&provider&&qualityOutcomes[market]){
   if(!snapshots.has(snap))snapshots.set(snap,{id,market,provider,sel:new Set()});snapshots.get(snap).sel.add(sel);
  }
 }
 for(const series of movementSeries.values()){
  series.sort((a,b)=>a.at-b.at);let last=null;
  for(const v of series){
   if(v.prices.size!==1){last=null;continue}
   const price=v.r.price,gap=last?(v.at-last.at)/60000:0;
   if(last&&gap>0&&gap<=360){
    const pct=(price-last.r.price)/last.r.price*100;
    if(Math.abs(pct)+1e-9>=threshold)moves.push({id:v.id,market:v.market,period:v.r.period||'',unit:v.r.unit||'',line:lineKey(v.r.line),book:v.book,provider:v.provider,selection:v.sel,phase:v.r.phase||'source_display',from:last.at,to:v.at,before:last.r.price,after:price,pct:Number(pct.toFixed(2)),gap:Number(gap.toFixed(2))});
   }
   last=v;
  }
 }
 moves.sort((a,b)=>Math.abs(b.pct)-Math.abs(a.pct)||b.to-a.to);
 for(const v of snapshots.values())if(qualityOutcomes[v.market].every(sel=>v.sel.has(sel))){const x=matchState(v.id);x.complete=true;markets.get(v.market).complete.add(v.id);if(!x.completeProviders.has(v.market))x.completeProviders.set(v.market,new Set());x.completeProviders.get(v.market).add(v.provider)}
 const matchRows=[],leagues=new Map();let any=0,namedCount=0,complete=0,fresh=0,stale=0,activeNoCurrent=0,activeTotal=0;
 for(const r of fixtureMap.values()){
  const x=matchState(r.id),active=currentDay&&['scheduled','live'].includes(r.status),isFresh=active&&x.currentAt!==null&&now-x.currentAt<=minutes*60000;
  let status=!available?'ไม่ทราบ (คลังโหลดไม่ได้)':!x.any?'ไม่มีราคาที่ตรวจยืนยัน':!active?'มีราคา (ไม่ประเมินความสดย้อนหลัง/สถานะอื่น)':isFresh?'ราคาภายใน '+minutes+' นาที':x.currentAt===null?'ไม่มีราคาปัจจุบัน':'ราคาปัจจุบันเก่ากว่า '+minutes+' นาที';
  if(x.any)any++;if(x.named)namedCount++;if(x.complete)complete++;
  if(active){activeTotal++;if(isFresh)fresh++;else if(x.currentAt!==null)stale++;else activeNoCurrent++}
  const lk=JSON.stringify([r.country,r.league]);if(!leagues.has(lk))leagues.set(lk,{country:r.country,league:r.league,total:0,any:0,named:0,complete:0});
  const l=leagues.get(lk);l.total++;if(x.any)l.any++;if(x.named)l.named++;if(x.complete)l.complete++;
  matchRows.push({...r,any:available?x.any:null,named:available?x.named:null,complete:available?x.complete:null,latestAt:available?x.latestAt:null,currentAt:available?x.currentAt:null,bookCount:available?x.books.size:null,providerCount:available?x.providers.size:null,marketCount:available?x.markets.size:null,active,fixtureStatus:r.status,status,providerMarkets:available?[...x.providerMarkets].map(([market,names])=>[market,[...names].sort()]):null,completeProviders:available?[...x.completeProviders].map(([market,names])=>[market,[...names].sort()]):null});
 }
 const comparable=available&&known,total=known?fixtureMap.size:null,metric=n=>comparable?n:null;
 return {sport,date,archiveStatus,fixtureStatus,total,raw:available?records.length:null,any:metric(any),missing:metric(total-any),named:metric(namedCount),complete:metric(complete),coverage:qualityPct(metric(any),total),active:known&&currentDay?activeTotal:null,fresh:currentDay?metric(fresh):null,stale:currentDay?metric(stale):null,activeNoCurrent:currentDay?metric(activeNoCurrent):null,minutes,movementThreshold:threshold,moves,anomalies:available?anomalies:null,
  markets:[...markets].map(([market,m])=>({market,any:metric(m.seen.size),complete:qualityOutcomes[market]?metric(m.complete.size):null,coverage:qualityPct(metric(m.seen.size),total),books:metric(m.books.size),recent:currentDay?metric(m.fresh.size):null})),
  leagues:[...leagues.values()].map(l=>({...l,any:metric(l.any),named:metric(l.named),complete:metric(l.complete),coverage:qualityPct(metric(l.any),l.total)})),
  books:[...books].map(([name,x])=>({name,matches:known?x.matches.size:null,records:x.records,latestAt:x.latestAt,coverage:qualityPct(known?x.matches.size:null,total)})).sort((a,b)=>(b.matches??0)-(a.matches??0)||a.name.localeCompare(b.name)),
  providers:[...providers].map(([name,x])=>({name,matches:known?x.matches.size:null,records:x.records,latestAt:x.latestAt,coverage:qualityPct(known?x.matches.size:null,total)})).sort((a,b)=>(b.matches??0)-(a.matches??0)||a.name.localeCompare(b.name)),matches:matchRows};
}
async function auditArchives(get,archive,progress=()=>{},active=()=>true,now=Date.now(),minutes=60,movementThreshold=20){
 const byScope=new Map();
 for(const r of archive.records){const k=JSON.stringify([r.sport,r.archiveDate]);if(!byScope.has(k))byScope.set(k,[]);byScope.get(k).push(r)}
 const reports=[];
 for(const item of archive.report){
  if(!active())return null;
  const {sport,date}=item;let fixtures=[],fixtureStatus='unavailable',fixtureMessage='';
  try{
   const doc=await get(sport==='tennis'?'daily/dates/'+date+'.json.gz':'sports-daily/'+sport+'/'+date+'.json.gz');
   if(!active())return null;fixtures=qualityFixtures(doc,sport);fixtureStatus=fixtures.length?'loaded':'empty';
  }catch(e){if(!active())return null;fixtureMessage=String(e.message||e)}
  const result=qualityAudit(byScope.get(JSON.stringify([sport,date]))||[],fixtures,{sport,date,archiveStatus:item.status,fixtureStatus},now,minutes,movementThreshold);
  reports.push({...result,fixtureMessage});progress(reports.length,archive.report.length);
 }
 return reports;
}
const qualityStamp=t=>t===null||t===undefined?'':trendStamp(t);
// Daily directory market coverage: historical evidence only. Never infer
// pre-match from a generic display/current quote or live from fixture status.
const tournamentMarketPhases={pre:'Pre-Match',live:'In-Play',unknown:'ไม่ยืนยันช่วงราคา / ราคาปิด'};
function tournamentMarketPhase(r){
 const phase=String(r.phase||'').toLowerCase();
 if(['live','inplay','in_play','in-play'].includes(phase))return 'live';
 if(['prematch','pre_match','pre-match','opening','open'].includes(phase))return 'pre';
 // This explicit MoviOdds adapter emits source_display only for pre-match.
 if(phase==='source_display'&&r.provider==='MoviOdds'&&r.period==='match')return 'pre';
 return 'unknown';
}
function tournamentMarketCoverage(groups,records,scope,now=Date.now()){
 const {sport,date,archiveStatus}=scope,available=['loaded','empty'].includes(archiveStatus);
 const fixtures=[],byId=new Map(),chosen=[];
 for(const g of groups){
  const ids=[];
  for(const m of g.fixtures||[]){
   if(typeof m.id!=='string'||!m.id||byId.has(m.id))continue;
   const x={id:m.id,a:m.a||'',b:m.b||'',status:m.status||'',country:g.country||'',league:g.title||''};byId.set(x.id,x);fixtures.push(x);ids.push(x.id);
  }
  chosen.push({key:g.key,title:g.title,country:g.country,ids});
 }
 if(fixtures.length>20000||records.length>250000)throw Error('ข้อมูลเกินขอบเขตรายงาน (20,000 คู่ / 250,000 บันทึก)');
 const evidence={pre:new Map(),live:new Map(),unknown:new Map()};
 if(available){
  const split={pre:[],live:[],unknown:[]};
  for(const r of records)if(byId.has(r.matchId)&&(!r.sport||r.sport===sport))split[tournamentMarketPhase(r)].push(r);
  for(const phase of Object.keys(split)){
   const a=qualityAudit(split[phase],fixtures,{sport,date,archiveStatus,fixtureStatus:fixtures.length?'loaded':'empty'},now);
   for(const m of a.matches)evidence[phase].set(m.id,{any:new Set((m.providerMarkets||[]).map(([k])=>k)),complete:new Set((m.completeProviders||[]).map(([k])=>k))});
  }
 }
 return tournamentMarketView({sport,date,archiveStatus,groups:chosen,fixtures:byId,evidence,available});
}
const tournamentCoverageStatuses={all:'ทุก Match',scheduled:'รอแข่ง',live:'รายงาน Live',completed:'จบแล้ว',played:'Live หรือจบแล้ว',other:'สถานะอื่น'};
function tournamentMarketView(model,status='all'){
 if(!Object.hasOwn(tournamentCoverageStatuses,status))throw Error('สถานะไม่ถูกต้อง');
 const {sport,date,archiveStatus,fixtures:byId,evidence,available}=model,sourceGroups=model.sourceGroups||model.groups;
 const matchStatus=id=>{const state=byId.get(id)?.status;return status==='all'||(status==='played'?['live','completed'].includes(state):status==='other'?!['scheduled','live','completed'].includes(state):state===status)};
 const chosen=sourceGroups.map(g=>({...g,ids:g.ids.filter(matchStatus)}));
 function summarize(g,phase,market){
  const total=g.ids.length,completeSupported=!!qualityOutcomes[market];
  if(!available)return {key:g.key,title:g.title,country:g.country,phase,market,total,any:null,complete:null,missing:null,coverage:null,completeCoverage:null};
  let any=0,complete=0;
  for(const id of g.ids){
   const x=evidence[phase].get(id);
   if(x?.any.has(market))any++;if(x?.complete.has(market))complete++;
  }
  return {key:g.key,title:g.title,country:g.country,phase,market,total,any,complete:completeSupported?complete:null,missing:total-any,coverage:qualityPct(any,total),completeCoverage:completeSupported?qualityPct(complete,total):null};
 }
 const rows=[];
 for(const g of chosen)for(const phase of Object.keys(evidence))for(const market of Object.keys(types))rows.push(summarize(g,phase,market));
 return {sport,date,archiveStatus,sourceGroups,groups:chosen,rows,fixtures:byId,evidence,available,status};
}
function tournamentMarketGaps(model,key,phase,market,mode='missing'){
 if(!model.available||!Object.hasOwn(tournamentMarketPhases,phase)||!Object.hasOwn(types,market)||mode==='incomplete'&&!qualityOutcomes[market])return [];
 const ids=key===''?model.groups.flatMap(g=>g.ids):model.groups.find(g=>g.key===key)?.ids||[];
 return ids.filter(id=>{const x=model.evidence[phase].get(id);return mode==='incomplete'?!x?.complete.has(market):!x?.any.has(market)}).map(id=>model.fixtures.get(id));
}
function tournamentMarketRollup(rows){
 const map=new Map();
 for(const r of rows){
  const key=JSON.stringify([r.phase,r.market]);if(!map.has(key))map.set(key,{phase:r.phase,market:r.market,total:0,any:r.any===null?null:0,complete:r.complete===null?null:0,missing:r.missing===null?null:0});
  const g=map.get(key);g.total+=r.total;
  for(const k of ['any','complete','missing'])g[k]=g[k]===null||r[k]===null?null:g[k]+r[k];
 }
 return [...map.values()].map(r=>({...r,coverage:qualityPct(r.any,r.total),completeCoverage:qualityPct(r.complete,r.total)}));
}
function tournamentMarketGapSheets(model,key,phase,market,mode){
 const matches=tournamentMarketGaps(model,key,phase,market,mode),title=model.groups.find(g=>g.key===key)?.title||'รวมรายการที่เลือก';
 return [{name:'Match ที่ควรตรวจ',rows:[['กีฬา','วันแข่ง','Match ID','ฝ่าย A','ฝ่าย B','ประเทศ','ทัวร์นาเมนต์','สถานะตามคลัง','ช่วงราคา','ตลาด','เหตุผล','ประวัติราคา'],...matches.map(m=>[model.sport,model.date,m.id,m.a,m.b,m.country,m.league,m.status,tournamentMarketPhases[phase],types[market],mode==='missing'?'ไม่พบราคา':'ยังไม่มีชุดราคาครบ','odds-history.html?sport='+encodeURIComponent(model.sport)+'&date='+encodeURIComponent(model.date)+'&id='+encodeURIComponent(m.id)])]},{name:'เงื่อนไข',rows:[['รายการ','ค่า'],['ทัวร์นาเมนต์',title],['ตัวหาร',tournamentCoverageStatuses[model.status]],['ช่วงราคา',tournamentMarketPhases[phase]],['ตลาด',types[market]],['จำนวนที่ควรตรวจ',matches.length],['ข้อจำกัด','หลักฐานในคลังเท่านั้น ไม่ยืนยันว่าต้นทางไม่มีราคา']]}];
}
function tournamentMarketBars(rows){
 const bar=(value,color,label)=>value===null||value===undefined?'<small>'+esc(label)+' —</small>':'<div style="display:flex;align-items:center;gap:8px"><div style="flex:1;min-width:40px;background:#e5e7eb;height:11px;border-radius:4px;overflow:hidden"><div style="background:'+color+';height:100%;width:'+Math.max(0,Math.min(100,value))+'%"></div></div><small style="min-width:115px">'+esc(label)+' '+value.toFixed(2)+'%</small></div>';
 return '<div style="display:grid;gap:8px;min-width:0">'+rows.map(r=>'<div style="display:grid;grid-template-columns:minmax(100px,1fr) minmax(160px,3fr);gap:8px;align-items:center"><b>'+esc(types[r.market])+'</b><div>'+bar(r.coverage,'#176a91','พบ')+bar(r.completeCoverage,'#27764a','ชุดครบ')+'</div></div>').join('')+'</div>';
}
function tournamentMarketSheets(model){
 const head=['กีฬา','วันแข่ง','ประเทศ','รายการ','ช่วงราคา','ตลาด','Match ทั้งหมด','พบราคา','ชุดครบ','ไม่พบ','Coverage %','Complete %','สถานะคลัง','ประเภทตลาด'],row=r=>{const app=tournamentMarketApplicability(model.sport,r.market,r.any??0);return [model.sport,model.date,r.country||'',r.title||'รวมที่เลือก',tournamentMarketPhases[r.phase],types[r.market],r.total,...(app==='na'?['N/A','N/A','N/A','N/A','N/A']:[r.any,r.complete,r.missing,r.coverage,r.completeCoverage]),model.archiveStatus,tournamentApplicabilityLabels[app]].map(v=>v??'')};
 return [{name:'สรุปตามตลาด',rows:[head,...tournamentMarketRollup(model.rows).map(row)]},{name:'รายทัวร์นาเมนต์',rows:[head,...model.rows.map(row)]},{name:'นิยาม',rows:[['รายการ','ความหมาย'],['ขอบเขต','Match ID จากรายการประจำวันที่เลือก ไม่ใช่คู่ทั้งหมดทั่วโลก'],['ตัวหาร',tournamentCoverageStatuses[model.status]+' · อ้างอิงสถานะการแข่งขันใน snapshot ไม่ใช่ประวัติสถานะตามเวลา'],['หมายเหตุ In-Play','เลือก Live หรือ Live/จบแล้ว เพื่อตัดคู่รอแข่งออกจากตัวหารได้; สถานะจบไม่รับประกันว่าต้นทางเปิดราคา'],['Pre-Match','เปิดราคา / ระบุ pre-match โดยตรง / MoviOdds source_display ตามสัญญา adapter'],['In-Play','phase live/inplay ชัดเจนเท่านั้น'],['ไม่ยืนยันช่วง','ราคา source_display ที่ไม่ทราบช่วง / current / close / previous; ไม่ปะปนกับ pre/live'],['ชุดครบ','ครบตัวเลือกของตลาด ณ ช่วง หน่วย เส้น Bookmaker Provider ฐานเวลาและเวลาเดียวกัน; ไม่ประเมิน Correct Score'],['ข้อจำกัด','พบราคาในประวัติ ไม่ยืนยันว่าราคายังเปิดอยู่หรือทุกตลาดมีให้บริการ; คลังโหลดไม่ได้ไม่ใช่ 0%']]}];
}
// Reconstruct coverage from each dated base fixture and odds snapshot.
 // This is not an audit log of what the website knew on that historical day.
const historyNorm=v=>String(v||'').normalize('NFKC').trim().toLowerCase();
function tournamentHistoryKey(g,sport){
 const title=historyNorm(g.title);
 if(!title||['ไม่ระบุรายการ','ยังไม่ระบุรายการ'].includes(title))return '';
 return JSON.stringify([sport,historyNorm(g.country),title,sport==='tennis'?historyNorm(g.watchLevel??g.level):'']);
}
function tournamentHistoryGroups(doc,sport,registry={}){
 if(!Array.isArray(doc?.matches))throw Error('รูปแบบรายการแข่งไม่ถูกต้อง');
 const groups=new Map(),seen=new Set();
 for(const r of doc.matches){
  let m,g;
  if(sport==='tennis'){
   if(!Array.isArray(r)||typeof r[0]!=='string'||!r[0])throw Error('Match ID ไม่ถูกต้อง');
   const e=doc.events?.[r[2]]||registry.events?.[r[2]];
   if(!e?.title)throw Error('ข้อมูลทัวร์นาเมนต์เทนนิสไม่ครบ');
   g={title:e.title,country:e.country||e.hostName||'',level:e.level||''};
   m={id:r[0],a:doc.players?.[r[3]]?.name||registry.players?.[r[3]]?.name||r[3],b:doc.players?.[r[4]]?.name||registry.players?.[r[4]]?.name||r[4],status:r[5]||'unconfirmed'};
  }else{
   if(typeof r?.id!=='string'||!r.id||!r.competition)throw Error('ข้อมูล Match หรือรายการไม่ครบ');
   g={title:r.competition,country:r.country||''};m={id:r.id,a:r.a,b:r.b,status:r.status||'unconfirmed'};
  }
  const key=tournamentHistoryKey(g,sport);if(!key)throw Error('ไม่ทราบชื่อรายการ');
  if(seen.has(m.id))continue;seen.add(m.id);
  if(!groups.has(key))groups.set(key,{...g,key,fixtures:[]});
  groups.get(key).fixtures.push(m);
 }
 return [...groups.values()];
}
async function loadTournamentHistory(get,sport,selected,start,end,progress=()=>{},active=()=>true,now=Date.now()){
 const plan=archivePlan([sport],start,end),targets=new Map();
 for(const g of selected){const key=tournamentHistoryKey(g,sport);if(key&&!targets.has(key))targets.set(key,{key,title:g.title,country:g.country||'',level:g.watchLevel??g.level??''})}
 if(!targets.size)throw Error('ไม่มีรายการที่ระบุชื่อได้สำหรับตรวจย้อนหลัง');
 if(targets.size>100)throw Error('เลือกได้สูงสุด 100 รายการต่อการตรวจย้อนหลัง');
 let registry={},rawCount=0;const reports=[];
 if(sport==='tennis'){
  try{registry=await get('daily/upcoming-registry.json')}catch{}
  if(!active())return null;
 }
 for(const {date} of plan){
  if(!active())return null;
  const [daily,archive]=await Promise.allSettled([get(sport==='tennis'?'daily/dates/'+date+'.json.gz':'sports-daily/'+sport+'/'+date+'.json.gz'),get('odds-history/'+sport+'/'+date+'.json.gz')]);
  if(!active())return null;
  let fixtureStatus='unavailable',archiveStatus='unavailable',groups=[],records=[];
  if(daily.status==='fulfilled')try{groups=tournamentHistoryGroups(daily.value,sport,registry);fixtureStatus=groups.length?'loaded':'empty'}catch{}
  if(archive.status==='fulfilled'&&Array.isArray(archive.value?.records)&&archive.value.records.every(r=>r&&typeof r.matchId==='string'&&(!r.sport||r.sport===sport))){
   records=archive.value.records;archiveStatus=records.length?'loaded':'empty';rawCount+=records.length;
  }
  if(rawCount>250000)throw Error('ข้อมูลดิบเกิน 250,000 รายการ กรุณาลดช่วงวัน');
  const found=new Map(groups.map(g=>[g.key,g])),matched=[...targets.values()].map(g=>({...g,fixtures:found.get(g.key)?.fixtures||[]}));
  const model=fixtureStatus==='unavailable'?null:tournamentMarketCoverage(matched,records,{sport,date,archiveStatus},now);
  reports.push({date,sport,fixtureStatus,archiveStatus,model});progress(reports.length,plan.length);
 }
 return {sport,start,end,targets:[...targets.values()],reports};
}
const tournamentMarketGuidance={
 football:{core:['1x2','doubleChance','handicap','totals','correctScore','oddEven'],na:['setHandicap','gameHandicap']},
 tennis:{core:['moneyline','setHandicap','gameHandicap','totals','correctScore'],na:[]},
 basketball:{core:['moneyline','handicap','totals','oddEven'],na:['setHandicap','gameHandicap']},
 volleyball:{core:['moneyline','setHandicap','handicap','totals','correctScore'],na:[]},
 badminton:{core:['moneyline','gameHandicap','handicap','totals','correctScore'],na:[]}
};
function tournamentMarketApplicability(sport,market,observed=0){
 const guide=tournamentMarketGuidance[sport];if(observed>0)return 'observed';if(!guide)return 'unknown';
 return guide.na.includes(market)?'na':guide.core.includes(market)?'core':'optional';
}
const tournamentApplicabilityLabels={observed:'พบหลักฐานราคา',core:'ตลาดหลักที่คาดว่ามีได้',optional:'ขึ้นกับรูปแบบรายการ / Provider',na:'ไม่เกี่ยวข้องโดยทั่วไป',unknown:'ยังไม่รองรับการประเมิน'};
function tournamentHistoryPeriods(history,{key='',phase='pre',market='moneyline',status='all',period='day'}={}){
 if(!Object.hasOwn(tournamentMarketPhases,phase)||!Object.hasOwn(types,market)||!Object.hasOwn(tournamentCoverageStatuses,status)||!['day','week','month','year'].includes(period))throw Error('ตัวกรองรายงานไม่ถูกต้อง');
 if(key&&!history.targets.some(g=>g.key===key))throw Error('ไม่พบรายการที่เลือก');
 const groups=new Map();
 for(const report of history.reports){
  const date=period==='year'?report.date.slice(0,4)+'-01-01':qualityPeriodKey(report.date,period);
  if(!groups.has(date))groups.set(date,{date,expected:0,available:0,unknownFixtures:0,knownWithoutArchive:0,noMatches:0,total:0,any:0,complete:0,missing:0});
  const x=groups.get(date);x.expected++;
  if(!report.model){x.unknownFixtures++;continue}
  const view=tournamentMarketView(report.model,status),rows=view.rows.filter(r=>(!key||r.key===key)&&r.market===market&&r.phase===phase),r=tournamentMarketRollup(rows)[0];
  if(!r){x.unknownFixtures++;continue}
  if(r.total===0)x.noMatches++;
  if(!report.model.available){x.knownWithoutArchive+=r.total;continue}
  x.available++;x.total+=r.total;x.any+=r.any;x.missing+=r.missing;x.complete+=r.complete??0;
 }
 return [...groups.values()].sort((a,b)=>a.date.localeCompare(b.date)).map(x=>{
  const total=x.available?x.total:null,any=x.available?x.any:null,complete=x.available&&qualityOutcomes[market]?x.complete:null;
  return {...x,total,any,complete,missing:x.available?x.missing:null,coverage:qualityPct(any,total),completePct:qualityPct(complete,total),partial:x.available<x.expected};
 });
}
const tournamentHistoryDefs={
 coverage:{title:'Coverage รายช่วง (%)',keys:[['coverage','พบราคา','#176a91'],['completePct','ชุดครบ','#27764a']],pct:true},
 counts:{title:'จำนวน Match-day ที่เปรียบเทียบได้',keys:[['total','ทั้งหมด','#176a91'],['any','พบราคา','#27764a'],['missing','ไม่พบราคา','#bd4545']],pct:false}
};
// Comparison and heatmap are computed from the same loaded history; no new
// provider calls. Cap comparisons to five visible series for readability.
function tournamentHistoryRanking(history,opts={}){
 const rows=[];
 for(const g of history.targets){
  const points=tournamentHistoryPeriods(history,{...opts,key:g.key,period:'year'});
  const total=points.reduce((n,p)=>n+(p.total??0),0),any=points.reduce((n,p)=>n+(p.any??0),0),complete=points.reduce((n,p)=>n+(p.complete??0),0),available=points.reduce((n,p)=>n+p.available,0),expected=points.reduce((n,p)=>n+p.expected,0);
  const coverage=available?qualityPct(any,total):null,completePct=available&&qualityOutcomes[opts.market||'moneyline']?qualityPct(complete,total):null;
  rows.push({...g,total:available?total:null,any:available?any:null,missing:available?total-any:null,complete:available&&qualityOutcomes[opts.market||'moneyline']?complete:null,coverage,completePct,available,expected,partial:available<expected});
 }
 return rows.sort((a,b)=>(b.coverage??-1)-(a.coverage??-1)||(b.total??0)-(a.total??0)||a.title.localeCompare(b.title));
}
function tournamentHistoryComparison(history,opts,keys,metric='coverage'){
 if(!['coverage','completePct','missing'].includes(metric))throw Error('ตัวชี้วัดไม่ถูกต้อง');
 const selected=[...new Set(keys)];if(selected.length>5)throw Error('เปรียบเทียบได้สูงสุด 5 รายการ');
 const chosen=selected.map(k=>history.targets.find(g=>g.key===k));if(chosen.some(g=>!g))throw Error('ไม่พบรายการที่เลือก');
 const colors=['#176a91','#27764a','#8754a2','#bd4545','#b87817'],def={title:metric==='missing'?'จำนวน Match-day ไม่พบราคา':metric==='completePct'?'เปรียบเทียบ Complete Coverage (%)':'เปรียบเทียบ Coverage (%)',pct:metric!=='missing',keys:chosen.map((g,i)=>['v'+i,[g.title,g.country,g.level].filter(Boolean).join(' · '),colors[i]])},map=new Map();
 chosen.forEach((g,i)=>{
  for(const p of tournamentHistoryPeriods(history,{...opts,key:g.key})){
   if(!map.has(p.date))map.set(p.date,{date:p.date,expected:p.expected,available:p.available,partial:false});
   const row=map.get(p.date);row['v'+i]=p[metric];row.partial||=p.partial;row.available=Math.min(row.available,p.available);
  }
 });
 return {points:[...map.values()].sort((a,b)=>a.date.localeCompare(b.date)),def};
}
function tournamentHistoryHeatmap(history,opts={}){
 return Object.keys(types).map(market=>{
  const points=tournamentHistoryPeriods(history,{...opts,market}),observed=points.reduce((n,p)=>n+(p.any??0),0);
  return {market,label:types[market],applicability:tournamentMarketApplicability(history.sport,market,observed),points};
 });
}
function tournamentHistoryHeatmapHTML(rows){
 const dates=rows[0]?.points.map(p=>p.date)||[],cell=p=>{
  const v=p.coverage,background=v===null?'#f1f3f5':v>=90?'#d5efdc':v>=70?'#fff1c8':'#f9d9d9';
  return '<td style="background:'+background+';color:#163e35;text-align:center;white-space:nowrap" title="'+esc(p.date+' · '+(p.any??'—')+'/'+(p.total??'—')+' Match-day · '+p.available+'/'+p.expected+' วัน')+'">'+(v===null?'—':v.toFixed(2)+'%')+(p.partial?' *':'')+'</td>';
 };
 return '<p>เขียว ≥90% · เหลือง 70–&lt;90% · แดง &lt;70% · — ไม่ทราบ / ไม่มีตัวหาร · * ข้อมูลไม่ครบ · N/A คือคำแนะนำประเภทกีฬา ไม่ใช่ผลยืนยันจาก Provider</p><div style="overflow:auto"><table><thead><tr><th>ตลาด</th><th>ประเภทตลาด</th>'+dates.map(d=>'<th>'+esc(d)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr><th>'+esc(r.label)+'</th><td>'+esc(tournamentApplicabilityLabels[r.applicability])+'</td>'+r.points.map(p=>r.applicability==='na'?'<td style="background:#f1f3f5;text-align:center">N/A</td>':cell(p)).join('')+'</tr>').join('')+'</tbody></table></div>';
}
function tournamentHistoryAnalysisSheets(history,opts,keys,metric){
 const rank=tournamentHistoryRanking(history,opts),heat=tournamentHistoryHeatmap(history,opts),cmp=tournamentHistoryComparison(history,opts,keys,metric);
 const out=[{name:'อันดับทัวร์นาเมนต์',rows:[['อันดับ','รายการ','ประเทศ','ระดับ','Match-day','พบ','ไม่พบ','ชุดครบ','Coverage %','Complete %','วันที่เทียบได้','วันที่เลือก','ข้อมูลไม่ครบ'],...rank.map((r,i)=>[i+1,r.title,r.country,r.level,r.total,r.any,r.missing,r.complete,r.coverage,r.completePct,r.available,r.expected,r.partial?'ใช่':'ไม่'].map(v=>v??''))]},{name:'Heatmap',rows:[['ตลาด','ประเภทตลาด',...(heat[0]?.points.map(p=>p.date)||[])],...heat.map(r=>[r.label,tournamentApplicabilityLabels[r.applicability],...r.points.map(p=>r.applicability==='na'?'N/A':p.coverage??'')])]},{name:'Heatmap รายละเอียด',rows:[['ตลาด','เริ่มช่วง','Match-day','พบ','ไม่พบ','Coverage %','วันที่เทียบได้','วันที่เลือก','ประเภทตลาด'],...heat.flatMap(r=>r.points.map(p=>[r.label,p.date,p.total,p.any,p.missing,p.coverage,p.available,p.expected,tournamentApplicabilityLabels[r.applicability]].map(v=>v??'')))]}];
 if(cmp.def.keys.length){
  const rows=[['เริ่มช่วง',...cmp.def.keys.map(([,name])=>name)],...cmp.points.map(p=>[p.date,...cmp.def.keys.map(([key])=>p[key]??'')])];out.push({name:'เปรียบเทียบรายการ',rows});
  const keys=cmp.def.keys.filter(([k])=>cmp.points.some(p=>Number.isFinite(p[k])));
  if(keys.length)out.push({name:'กราฟเปรียบเทียบ',filter:false,rows:[keys.flatMap(([,name])=>['เริ่มช่วง',name]),...cmp.points.map(p=>keys.flatMap(([k])=>[{value:Date.parse(p.date+'T00:00:00Z')/86400000+25569,style:8},Number.isFinite(p[k])?{value:p[k],style:cmp.def.pct?3:0}:'']))],chart:{title:cmp.def.title,yTitle:cmp.def.pct?'%':'Match-day',series:keys.map(([,name],i)=>({name,xCol:i*2,yCol:i*2+1,count:cmp.points.length}))}});
 }
 out.push({name:'เงื่อนไขวิเคราะห์',rows:[['รายการ','ค่า'],['กีฬา',history.sport],['เริ่ม',history.start],['สิ้นสุด',history.end],['ตลาดจัดอันดับ',types[opts.market]],['ช่วงราคา',tournamentMarketPhases[opts.phase]],['สถานะ',tournamentCoverageStatuses[opts.status]],['ช่วง Heatmap / กราฟ',opts.period],['อันดับ','เรียง Coverage ที่พบในคลัง ไม่ใช่คุณภาพทั้งหมดของ Provider; วันข้อมูลไม่ครบระบุแยก'],['N/A','คำแนะนำตลาดตามประเภทกีฬา; ถ้าพบหลักฐานจริงจะแสดงผลแทน N/A'],['ปี','สรุปเฉพาะวันที่โหลดในปี ไม่ใช่ข้อมูลเต็มปี'],['ข้อจำกัด','ใช้คลังหลัก ไม่รวมคู่เสริม MoviOdds; หน่วย Match-day'] ]});
 return out;
}
function tournamentHistorySheets(history,opts){
 const out=[{name:'เงื่อนไข',rows:[['รายการ','ค่า'],['กีฬา',history.sport],['เริ่ม',history.start],['สิ้นสุด',history.end],['รายการ',history.targets.find(g=>g.key===opts.key)?.title||'รวมที่เลือก'],['ช่วงราคา',tournamentMarketPhases[opts.phase]],['ตลาด',types[opts.market]],['สถานะ',tournamentCoverageStatuses[opts.status]],['ขอบเขต','คลังรายการแข่งหลัก ไม่รวม MoviOdds fixture เสริม; ชื่อ/ประเทศและระดับเทนนิสตรงกันแบบ normalized'],['หน่วย','Match-day; คำนวณจากยอดรวมเฉพาะวันที่เปรียบเทียบได้ ไม่ใช่ค่าเฉลี่ย % รายวัน'],['ไม่ทราบ','คลังโหลดไม่ได้หรือไม่ทราบรายการแข่ง ไม่แทนด้วย 0; วันไม่มีคู่ในชุดหลักไม่มีตัวหาร'],['ข้อจำกัด','ใช้ snapshot ที่เก็บอยู่ปัจจุบัน ไม่ใช่สถานะที่บันทึก ณ วันในอดีต; ไม่ยืนยันว่าตลาดเปิดให้ราคา']]} ,{name:'สถานะคลัง',rows:[['วันแข่ง','รายการแข่งหลัก','คลังราคา'],...history.reports.map(r=>[r.date,r.fixtureStatus,r.archiveStatus])]}];
 for(const [period,label] of [['day','วัน'],['week','สัปดาห์'],['month','เดือน'],['year','ปี']]){
  const points=tournamentHistoryPeriods(history,{...opts,period});
  out.push({name:'ราย'+label,rows:[['เริ่มช่วง','วันที่เลือก','วันที่เทียบได้','Match-day','พบราคา','ไม่พบราคา','ชุดครบ','Coverage %','Complete %','วันไม่ทราบรายการแข่ง','คู่ที่คลังราคาโหลดไม่ได้','วันไม่พบคู่ในชุดหลัก'],...points.map(p=>[p.date,p.expected,p.available,p.total,p.any,p.missing,p.complete,p.coverage,p.completePct,p.unknownFixtures,p.knownWithoutArchive,p.noMatches].map(v=>v??''))]});
  for(const [kind,def] of Object.entries(tournamentHistoryDefs)){
   const keys=def.keys.filter(([k])=>points.some(p=>Number.isFinite(p[k])));if(!keys.length)continue;
   const rows=[keys.flatMap(([,name])=>['เริ่มช่วง',name])];
   for(const p of points)rows.push(keys.flatMap(([k])=>[{value:Date.parse(p.date+'T00:00:00Z')/86400000+25569,style:8},Number.isFinite(p[k])?{value:p[k],style:def.pct?3:0}:'']));
   out.push({name:'กราฟ'+(kind==='coverage'?'%':'จำนวน')+label,rows,filter:false,chart:{title:def.title+' · ราย'+label,yTitle:def.pct?'Coverage (%)':'Match-day',series:keys.map(([,name],i)=>({name,xCol:i*2,yCol:i*2+1,count:points.length}))}});
  }
 }
 return out;
}
function mountTournamentHistory(root,get,groups,sport,date){
 if(!root)return;
 if(!archiveSports.includes(sport)){root.innerHTML='<p>กีฬานี้ยังไม่มีคลังราคาที่รองรับรายงานย้อนหลัง</p>';return}
 const startDate=new Date(Date.parse(date+'T00:00:00Z')-6*86400000).toISOString().slice(0,10);
 root.innerHTML='<h3>Coverage History · รายทัวร์นาเมนต์</h3><p>ตรวจย้อนหลังจากคลังหลัก (ไม่รวมคู่เสริม MoviOdds) · จับคู่ชื่อ / ประเทศ และระดับเทนนิสตรงกัน ไม่รวมชื่อที่เปลี่ยน · ไม่เรียก API ราคาเพิ่ม · สูงสุด 31 วัน / 100 รายการ</p><div style="display:flex;gap:8px;flex-wrap:wrap"><label>เริ่ม <input type="date" data-th="start" value="'+esc(startDate)+'"></label><label>สิ้นสุด <input type="date" data-th="end" value="'+esc(date)+'"></label><button type="button" data-th="load">ตรวจย้อนหลัง</button><button type="button" data-th="cancel" disabled>ยกเลิก</button></div><p data-th="status" role="status"></p><div data-th="result"></div>';
 const q=k=>root.querySelector('[data-th="'+k+'"]');let version=0;
 function invalidate(){version++;q('result').innerHTML='';q('load').disabled=false;q('cancel').disabled=true;q('status').textContent='กรุณาตรวจย้อนหลังตามช่วงที่เลือก'}
 q('start').onchange=q('end').onchange=invalidate;q('cancel').onclick=()=>{invalidate();q('status').textContent='ยกเลิกการตรวจแล้ว'};
 q('load').onclick=async()=>{
  const run=++version,active=()=>root.isConnected&&run===version; q('load').disabled=true;q('cancel').disabled=false;q('result').innerHTML='';
  try{
   const h=await loadTournamentHistory(get,sport,groups,q('start').value,q('end').value,(n,total)=>{if(active())q('status').textContent='ตรวจ '+n+' / '+total+' วัน'},active);
   if(!h||!active())return;
   const r=q('result');
   r.innerHTML='<label>รายการ <select data-th-filter="key"><option value="">รวมที่เลือก</option>'+h.targets.map((g,i)=>'<option value="'+(i+1)+'">'+esc([g.title,g.country,g.level].filter(Boolean).join(' · '))+'</option>').join('')+'</select></label> <label>ตลาด <select data-th-filter="market">'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>ช่วงราคา <select data-th-filter="phase">'+Object.entries(tournamentMarketPhases).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>สถานะในคลัง <select data-th-filter="status">'+Object.entries(tournamentCoverageStatuses).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>สรุป <select data-th-filter="period"><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option><option value="year">รายปี (เฉพาะวันที่โหลด)</option></select></label> <button type="button" data-th-filter="export">Export Excel + กราฟ</button><div data-th-filter="charts"></div><div data-th-filter="table"></div><details open><summary>จัดอันดับ / เปรียบเทียบ / Heatmap</summary><h4>จัดอันดับ Tournament</h4><div data-th-filter="ranking"></div><label>เลือกเทียบได้สูงสุด 5 รายการ <select data-th-filter="compare" multiple size="5">'+h.targets.map((g,i)=>'<option value="'+i+'" '+(i<3?'selected':'')+'>'+esc([g.title,g.country,g.level].filter(Boolean).join(' · '))+'</option>').join('')+'</select></label> <label>ตัวชี้วัด <select data-th-filter="metric"><option value="coverage">Coverage %</option><option value="completePct">Complete %</option><option value="missing">จำนวนไม่พบราคา</option></select></label> <button type="button" data-th-filter="analysisExport">Export วิเคราะห์ Excel</button><div data-th-filter="comparison" style="overflow-x:auto"></div><h4>Heatmap ทุกตลาด · รายการตามตัวกรอง</h4><div data-th-filter="heatmap"></div></details>';
   const z=k=>r.querySelector('[data-th-filter="'+k+'"]'),opts=()=>({key:z('key').value?h.targets[Number(z('key').value)-1].key:'',market:z('market').value,phase:z('phase').value,status:z('status').value,period:z('period').value});
   z('market').value='moneyline';
   const comparisonKeys=()=>[...z('compare').selectedOptions].map(o=>h.targets[Number(o.value)].key);
   function drawComparison(){try{const cmp=tournamentHistoryComparison(h,opts(),comparisonKeys(),z('metric').value);z('comparison').innerHTML=qualityTrendSVG(cmp.points,cmp.def);z('analysisExport').disabled=false}catch(e){z('comparison').textContent=e.message;z('analysisExport').disabled=true}}
   function draw(){
    const points=tournamentHistoryPeriods(h,opts()),fmt=v=>v===null?'—':String(v),pct=v=>v===null?'—':v.toFixed(2)+'%';
    z('charts').innerHTML=Object.values(tournamentHistoryDefs).map(def=>'<h4>'+esc(def.title)+'</h4><div style="overflow-x:auto">'+qualityTrendSVG(points,def)+'</div>').join('');
    z('table').innerHTML='<p>ช่วงที่มี * เทียบได้ไม่ครบ · วันไม่พบคู่ในคลังหลักไม่ใช่ยืนยันว่าไม่มีการแข่งขันทั่วโลก</p><div style="overflow:auto"><table><thead><tr>'+['เริ่มช่วง','วันเทียบได้/เลือก','Match-day','พบ','ไม่พบ','ครบ','Coverage','Complete','วันไม่ทราบรายการ','คู่คลังโหลดไม่ได้','วันไม่พบคู่'].map(v=>'<th>'+v+'</th>').join('')+'</tr></thead><tbody>'+points.map(p=>'<tr>'+[p.date+(p.partial?' *':''),p.available+'/'+p.expected,fmt(p.total),fmt(p.any),fmt(p.missing),fmt(p.complete),pct(p.coverage),pct(p.completePct),p.unknownFixtures,p.knownWithoutArchive,p.noMatches].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
   }
   function drawAnalysis(){const o=opts(),rank=tournamentHistoryRanking(h,o),pct=v=>v===null?'—':v.toFixed(2)+'%';z('ranking').innerHTML='<p>อันดับตาม Coverage ของวันที่เทียบได้ · จำนวน Match และวันที่เทียบได้แสดงกำกับ ไม่ใช้เป็นคะแนนคุณภาพรวม</p><div style="overflow:auto;max-height:350px"><table><thead><tr><th>อันดับ</th><th>รายการ</th><th>Match-day</th><th>พบ</th><th>ไม่พบ</th><th>Coverage</th><th>Complete</th><th>วันที่เทียบได้</th></tr></thead><tbody>'+rank.map((g,i)=>'<tr>'+[g.coverage===null?'—':i+1,g.title+' · '+g.country,g.total,g.any,g.missing,pct(g.coverage),pct(g.completePct),g.available+'/'+g.expected+(g.partial?' *':'')].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';z('heatmap').innerHTML=tournamentHistoryHeatmapHTML(tournamentHistoryHeatmap(h,o));drawComparison()}
   for(const k of ['key','market','phase','status','period'])z(k).onchange=()=>{draw();drawAnalysis()};z('compare').onchange=z('metric').onchange=drawComparison;
   z('analysisExport').onclick=async()=>{try{const sheets=tournamentHistoryAnalysisSheets(h,opts(),comparisonKeys(),z('metric').value),X=await chartExcel();if(active())downloadChartFile(new Blob([X.workbook(sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-tournament-analysis-'+sport+'-'+h.start+'_'+h.end+'.xlsx')}catch(e){if(active())q('status').textContent=e.message}};
   z('export').onclick=async()=>{try{const sheets=tournamentHistorySheets(h,opts()),X=await chartExcel();if(active())downloadChartFile(new Blob([X.workbook(sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-tournament-history-'+sport+'-'+h.start+'_'+h.end+'.xlsx')}catch(e){if(active())q('status').textContent=e.message||'ส่งออกไม่สำเร็จ'}};
   q('status').textContent='ตรวจครบ '+h.reports.length+' วัน · '+h.targets.length+' รายการ · ข้อมูลไม่พร้อมจะระบุในตาราง';draw();drawAnalysis();
  }catch(e){if(active())q('status').textContent=e.message||'ตรวจย้อนหลังไม่สำเร็จ'}finally{if(active()){q('load').disabled=false;q('cancel').disabled=true}}
 };
}
async function mountTournamentMarketCoverage(root,get,groups,sport,date){
 if(!root)return;
 const token={};root._marketCoverageToken=token;
 const active=()=>root.isConnected&&root._marketCoverageToken===token;
 root.innerHTML='<p role="status">กำลังตรวจคลังราคา '+esc(sport)+' · '+esc(date)+' …</p>';
 let records=[],archiveStatus='unavailable';
 if(archiveSports.includes(sport))try{
  const d=await get('odds-history/'+sport+'/'+date+'.json.gz');
  if(!Array.isArray(d?.records)||!d.records.every(r=>r&&typeof r.matchId==='string'&&(!r.sport||r.sport===sport)))throw Error('รูปแบบคลังราคาไม่ถูกต้อง');
  records=d.records;archiveStatus=records.length?'loaded':'empty';
 }catch{}
 if(!active())return;
 try{
  const model=tournamentMarketCoverage(groups,records,{sport,date,archiveStatus});
  root.innerHTML='<h3>Odds Coverage ตามตลาด / ช่วงราคา</h3><p>ขอบเขต: '+esc(sport)+' · '+esc(date)+' · '+model.groups.length+' รายการที่เลือกขณะโหลด · คลัง '+esc(archiveStatus)+' · เลือกตัวหารตามสถานะการแข่งขันจากคลังได้ · ไม่ยืนยันว่าทุกตลาดเปิดให้ราคา</p><label>รายการ <select data-tmc="group"><option value="">รวมรายการที่เลือก</option>'+model.groups.map((g,i)=>'<option value="'+(i+1)+'">'+esc(g.title+' · '+(g.country||''))+'</option>').join('')+'</select></label> <label>ช่วง <select data-tmc="phase">'+Object.entries(tournamentMarketPhases).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>ตัวหาร <select data-tmc="denom">'+Object.entries(tournamentCoverageStatuses).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <button type="button" data-tmc="export">Export Coverage Excel</button><p data-tmc="denomnote"></p><div data-tmc="bars" style="max-width:800px"></div><p data-tmc="status" role="status"></p><div data-tmc="table"></div><div data-tmc="gaps"></div><details><summary>ดู Coverage ย้อนหลัง</summary><div data-tmc="history"></div></details>';
  const q=k=>root.querySelector('[data-tmc="'+k+'"]'),group=q('group'),phase=q('phase'),table=q('table'),gaps=q('gaps'),status=q('status');
  const denom=q('denom');let view=model;
  const key=()=>group.value===''?'':model.groups[Number(group.value)-1].key;
  const show=(v,pct=false)=>v===null||v===undefined?'—':pct?v.toFixed(2)+'%':String(v);
  function draw(){
   gaps.innerHTML='';view=tournamentMarketView(model,denom.value);
   const rows=key()===''?tournamentMarketRollup(view.rows):view.rows.filter(r=>r.key===key()),phaseRows=rows.filter(r=>r.phase===phase.value);
   q('denomnote').textContent='ตัวหาร: '+tournamentCoverageStatuses[view.status]+' · '+(phaseRows[0]?.total??0)+' Match · นับจากสถานะในคลังปัจจุบัน ไม่ใช่การย้อนสถานะในอดีต';
   q('bars').innerHTML=tournamentMarketBars(phaseRows.filter(r=>tournamentMarketApplicability(sport,r.market,r.any??0)!=='na'));
   table.innerHTML='<div style="overflow:auto"><table><thead><tr><th>ตลาด</th><th>ประเภทตลาด</th><th>ทั้งหมด</th><th>พบราคา</th><th>ชุดครบ</th><th>ไม่พบ</th><th>Coverage</th><th>Complete %</th><th>ตรวจ Match</th></tr></thead><tbody>'+rows.filter(r=>r.phase===phase.value).map(r=>{const app=tournamentMarketApplicability(sport,r.market,r.any??0);return '<tr>'+[types[r.market],tournamentApplicabilityLabels[app],r.total,r.any,r.complete,r.missing,r.coverage,r.completeCoverage].map((v,i)=>'<td>'+esc(app==='na'&&i>=3?'N/A':show(v,i>=6))+'</td>').join('')+'<td><button type="button" data-gap="'+esc(r.market)+'" '+(!model.available||app==='na'||!r.missing?'disabled':'')+'>ไม่พบ</button> <button type="button" data-incomplete="'+esc(r.market)+'" '+(!model.available||app==='na'||r.complete===null||r.complete===r.total?'disabled':'')+'>ยังไม่ครบ</button></td></tr>'}).join('')+'</tbody></table></div>';
   for(const b of table.querySelectorAll('[data-gap],[data-incomplete]'))b.onclick=()=>{
    const market=b.dataset.gap||b.dataset.incomplete,mode=b.dataset.gap?'missing':'incomplete',rows=tournamentMarketGaps(view,key(),phase.value,market,mode),gapSheets=tournamentMarketGapSheets(view,key(),phase.value,market,mode);
    gaps.innerHTML='<h4>'+esc(types[market])+' · '+(mode==='missing'?'ไม่พบราคา':'ยังไม่มีชุดครบ')+' · '+rows.length+' Match</h4><p>แสดงสูงสุด 200 คู่ · ยังไม่ยืนยันว่าต้นทางไม่มีราคา</p><button type="button" data-tmc-gap-export>Export รายการตรวจ Excel (ทุกคู่)</button><div style="max-height:320px;overflow:auto"><table><thead><tr><th>คู่แข่งขัน</th><th>รายการ</th><th>สถานะ</th></tr></thead><tbody>'+rows.slice(0,200).map(m=>'<tr><td><a href="odds-history.html?sport='+encodeURIComponent(sport)+'&amp;date='+encodeURIComponent(date)+'&amp;id='+encodeURIComponent(m.id)+'">'+esc((m.a||'')+' – '+(m.b||'')||m.id)+'</a></td><td>'+esc(m.league)+'</td><td>'+esc(m.status)+'</td></tr>').join('')+'</tbody></table></div>';
    gaps.querySelector('[data-tmc-gap-export]').onclick=async()=>{try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(gapSheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-market-gaps-'+sport+'-'+date+'.xlsx')}catch(e){status.textContent=e.message||'ส่งออกไม่สำเร็จ'}};
   };
  }
  group.onchange=phase.onchange=denom.onchange=draw;draw();mountTournamentHistory(q('history'),get,groups,sport,date);
  status.textContent=model.available?'อ่านคลังสำเร็จ · ไม่เรียก API เพิ่ม':archiveSports.includes(sport)?'คลังไม่พร้อมใช้งาน · ไม่แสดงค่า 0 แทนข้อมูลไม่ทราบ':'กีฬานี้ยังไม่รองรับคลังราคาแบบรายตลาด';
  q('export').onclick=async()=>{try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(tournamentMarketSheets(view))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-tournament-markets-'+sport+'-'+date+'.xlsx')}catch(e){status.textContent=e.message||'ส่งออกไม่สำเร็จ'}};
 }catch(e){root.textContent=e.message||'ประมวลผลไม่สำเร็จ'}
}
function qualityRollup(reports){
 const map=new Map();
 for(const r of reports){
  if(!map.has(r.sport))map.set(r.sport,{sport:r.sport,days:0,comparable:0,total:0,any:0,named:0,complete:0,missing:0,unknownFixtures:0,knownFixturesWithoutArchive:0});
  const x=map.get(r.sport);x.days++;
  if(r.total===null)x.unknownFixtures++;
  else if(r.any===null)x.knownFixturesWithoutArchive+=r.total;
  else{x.comparable++;x.total+=r.total;x.any+=r.any;x.named+=r.named;x.complete+=r.complete;x.missing+=r.missing}
 }
 return [...map.values()].map(x=>({...x,total:x.comparable?x.total:null,any:x.comparable?x.any:null,named:x.comparable?x.named:null,complete:x.comparable?x.complete:null,missing:x.comparable?x.missing:null,coverage:x.comparable?qualityPct(x.any,x.total):null}));
}
function qualitySheets(reports){
 const rollup=[['กีฬา','ชุดที่ตรวจ','ชุดที่เทียบได้','คู่ในชุดที่เทียบได้','คู่มีราคา','คู่ไม่มีราคา','คู่มีชื่อ Bookmaker','คู่มีชุดราคาครบ','ความครอบคลุม %','ชุดไม่ทราบรายการแข่ง','คู่ที่ทราบแต่คลังราคาโหลดไม่ได้'],...qualityRollup(reports).map(r=>[r.sport,r.days,r.comparable,r.total,r.any,r.missing,r.named,r.complete,r.coverage,r.unknownFixtures,r.knownFixturesWithoutArchive])];
 const movements=[['กีฬา','วันแข่ง','Match ID','ตลาด','ช่วง','หน่วย','เส้น','Bookmaker','Provider','ตัวเลือก','Snapshot','เวลาเดิม (ไทย)','เวลาใหม่ (ไทย)','ราคาเดิม','ราคาใหม่','เปลี่ยนแปลง %','ห่าง (นาที)','เกณฑ์ %']];
 const summary=[['กีฬา','วันแข่ง','คลังราคา','รายการแข่ง','คู่ทั้งหมด','คู่มีราคา','คู่ไม่มีราคา','คู่มีชื่อ Bookmaker','คู่มีชุดราคาครบ','ความครอบคลุม %','คู่รอแข่ง/Live วันนี้','ราคาภายในเกณฑ์','ราคาเก่า','ไม่มีราคาปัจจุบัน','จำนวนบันทึกดิบ','ข้อผิดพลาดการโหลดรายการแข่ง']];
 const market=[['กีฬา','วันแข่ง','ตลาด','คู่มีราคา','คู่มีชุดราคาครบ','% ต่อคู่ทั้งหมด (ไม่ใช่ตลาดที่ต้องมี)','Bookmaker','คู่มีราคาปัจจุบันภายในเกณฑ์ วันนี้']];
 const leagues=[['กีฬา','วันแข่ง','ประเทศ','ลีก/รายการ','คู่ทั้งหมด','คู่มีราคา','คู่มีชื่อ Bookmaker','คู่มีชุดราคาครบ','ความครอบคลุม %']];
 const book=[['กีฬา','วันแข่ง','Bookmaker','คู่ที่พบในรายการแข่ง','จุดราคาไม่ขัดแย้ง','ล่าสุด (ไทย)','ความครอบคลุม %']];
 const provider=[['กีฬา','วันแข่ง','Provider','คู่ที่พบในรายการแข่ง','จุดราคาไม่ขัดแย้ง','ล่าสุด (ไทย)','ความครอบคลุม %']];
 const matches=[['กีฬา','วันแข่ง','Match ID','ฝ่าย A','ฝ่าย B','ประเทศ','ลีก/รายการ','สถานะการแข่งขัน','สถานะราคา','มีราคา','มี Bookmaker','มีชุดราคาครบ','ตลาด','Bookmaker','Provider','ราคาล่าสุด (ไทย)','ราคาปัจจุบันล่าสุด (ไทย)']];
 const anomaly=[['กีฬา','วันแข่ง','ราคาไม่ถูกต้อง','เวลาไม่ถูกต้อง','เวลาอนาคต','ตลาดไม่รู้จัก','ไม่ระบุ Bookmaker','ไม่ระบุ Provider','จุดราคาซ้ำ','จุดขัดแย้ง','รายการราคาไม่ตรง Match ID','ตัวเลือกไม่ถูกต้อง','เส้น/ช่วง/หน่วยไม่ครบ']];
 const cell=v=>v===null?'':typeof v==='boolean'?(v?'ใช่':'ไม่'):v;
 for(const r of reports){const p=[r.sport,r.date];
  summary.push([...p,r.archiveStatus,r.fixtureStatus,r.total,r.any,r.missing,r.named,r.complete,r.coverage,r.active,r.fresh,r.stale,r.activeNoCurrent,r.raw,r.fixtureMessage||'']);
  for(const m of r.markets)market.push([...p,types[m.market],m.any,m.complete,m.coverage,m.books,m.recent]);
  for(const l of r.leagues)leagues.push([...p,l.country,l.league,l.total,l.any,l.named,l.complete,l.coverage]);
  for(const [list,target] of [[r.books,book],[r.providers,provider]])for(const x of list)target.push([...p,x.name,x.matches,x.records,qualityStamp(x.latestAt),x.coverage]);
  for(const x of r.matches)matches.push([...p,x.id,x.a,x.b,x.country,x.league,x.fixtureStatus,x.status,cell(x.any),cell(x.named),cell(x.complete),x.marketCount,x.bookCount,x.providerCount,qualityStamp(x.latestAt),qualityStamp(x.currentAt)]);
  for(const x of r.moves||[])movements.push([...p,x.id,types[x.market],x.period,x.unit,x.line,x.book,x.provider,x.selection,x.phase,qualityStamp(x.from),qualityStamp(x.to),x.before,x.after,x.pct,x.gap,r.movementThreshold]);
  const a=r.anomalies;anomaly.push([...p,...(a?[a.invalidPrice,a.invalidTime,a.futureTime,a.unknownMarket,a.unknownBook,a.missingProvider,a.duplicate,a.conflict,r.fixtureStatus==='unavailable'?null:a.orphan,a.unexpectedSelection,a.missingLine]:Array(11).fill(null))]);
 }
 return [['ภาพรวม',summary],['ตลาด',market],['ลีก',leagues],['Bookmaker',book],['Provider',provider],['Match',matches],['ความผิดปกติ',anomaly],['ราคาเปลี่ยนแรง',movements],['สรุปรายกีฬา',rollup],['นิยาม',[['รายการ','นิยาม'],['ความครอบคลุม','คู่ที่มีราคาตรวจยืนยัน / คู่ในรายการแข่งของชุดเดียวกัน ไม่ใช่ความครอบคลุมทั่วโลก'],['ตลาด','หารด้วยคู่ทั้งหมด ไม่ทราบว่าทุกคู่ควรมีตลาดใด'],['ชุดราคาครบ','ตัวเลือกมาตรฐานครบใน Bookmaker และ Provider เดียวกัน เวลา ช่วง หน่วย เส้นและ phase เดียวกัน; ไม่ประเมิน Correct Score'],['ความสด','ใช้เฉพาะคู่ scheduled/live ของวันปัจจุบันตามเวลาที่ตรวจจริง ไม่ใช้เวลาโหลดไฟล์'],['ช่องว่าง','ไม่ทราบหรือไม่ใช้เกณฑ์ ไม่ใช่ศูนย์'],['ความผิดปกติ','นับจากข้อมูลดิบ; ซ้ำคือราคาเดียวกัน ณ คีย์เวลาเดียวกัน; ขัดแย้งคือคีย์เดียวแต่หลายราคา; ไม่ใช้จุดขัดแย้งคำนวณความครอบคลุม'],['การเปลี่ยนแรง','เปรียบเทียบราคาที่ตรวจพบติดกัน ภายใน 360 นาที ของ Match ตลาด ช่วง หน่วย เส้น Bookmaker Provider phase และตัวเลือกเดียวกัน; ข้ามจุดขัดแย้งไม่ได้; เป็นสัญญาณตรวจสอบ ไม่ใช่หลักฐานว่าราคาผิดหรือมีการทุจริต'],['สรุปรายกีฬา','รวม Match ต่อวันจากชุดที่มีทั้งรายการแข่งและคลังราคา; ไม่รวมชุดที่โหลดไม่ได้ในตัวหาร'],['ขอบเขต','รายการแข่ง canonical ที่เก็บไว้ ไม่รวมคู่เสริมที่ไม่อยู่ในไฟล์รายการแข่ง']]]].map(([name,rows])=>({name,rows:rows.map(row=>row.map(cell))}));
}
// Period coverage is a weighted ratio of comparable fixture counts.
// Unavailable archive days are not zero-coverage days.
function qualityPeriodKey(date,period){
 const d=new Date(date+'T00:00:00Z');
 if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==date)throw Error('วันที่รายงานไม่ถูกต้อง');
 if(period==='month')return date.slice(0,7)+'-01';
 if(period==='week'){d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));return d.toISOString().slice(0,10)}
 return date;
}
function qualityPeriods(reports,period='day',sport='all'){
 if(!['day','week','month'].includes(period))throw Error('ช่วงสรุปไม่ถูกต้อง');
 const groups=new Map();
 for(const r of reports){
  if(sport!=='all'&&r.sport!==sport)continue;
  const date=qualityPeriodKey(r.date,period);
  if(!groups.has(date))groups.set(date,[]);
  groups.get(date).push(r);
 }
 return [...groups].sort(([a],[b])=>a.localeCompare(b)).map(([date,rs])=>{
  const comparable=rs.filter(r=>r.total!==null&&r.any!==null),sum=k=>comparable.length?comparable.reduce((a,r)=>a+r[k],0):null;
  const total=sum('total'),any=sum('any');
  const expected=rs.length,available=comparable.length;
  return {date,period,sport,expected,available,total,any,missing:sum('missing'),named:sum('named'),complete:sum('complete'),coverage:qualityPct(any,total),namedPct:qualityPct(sum('named'),total),completePct:qualityPct(sum('complete'),total),unknownFixtures:rs.filter(r=>r.total===null).length,knownFixturesWithoutArchive:rs.filter(r=>r.total!==null&&r.any===null).reduce((a,r)=>a+r.total,0),partial:available<expected};
 });
}
const qualityTrendDefinitions={
 coverage:{title:'ความครอบคลุมของราคา (%)',keys:[['coverage','มีราคา','#176a91'],['namedPct','มีชื่อ Bookmaker','#27764a'],['completePct','มีชุดราคาครบ','#8754a2']],pct:true},
 counts:{title:'จำนวน Match ในชุดที่เปรียบเทียบได้',keys:[['total','ทั้งหมด','#176a91'],['any','มีราคา','#27764a'],['missing','ไม่มีราคา','#bd4545']],pct:false}
};
function qualityTrendSVG(points,kind){
 const def=typeof kind==='object'?kind:qualityTrendDefinitions[kind],w=900,h=340,left=65,right=35,top=34,bottom=83,ww=w-left-right,hh=h-top-bottom;
 if(!points.length)return '<p>ไม่มีช่วงข้อมูลตามตัวกรอง</p>';
 let max=def.pct?100:1;
 if(!def.pct)for(const p of points)for(const [key] of def.keys)if(Number.isFinite(p[key]))max=Math.max(max,p[key]);
 const x=i=>points.length===1?left+ww/2:left+i*ww/(points.length-1),y=v=>top+hh-hh*v/max,n=v=>Number(v.toFixed(2)),format=v=>def.pct?Number(v.toFixed(2)).toFixed(2)+'%':String(Math.round(v));
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="'+esc(def.title)+'" style="width:100%;min-width:360px;height:auto;font-size:11px;color:#163e35">';
 for(let i=0;i<=4;i++){const value=max*i/4,yy=n(y(value));svg+='<line x1="'+left+'" x2="'+(w-right)+'" y1="'+yy+'" y2="'+yy+'" stroke="#dbe4de"/><text x="'+(left-7)+'" y="'+(yy+4)+'" text-anchor="end" fill="currentColor">'+esc(format(value))+'</text>'}
 points.forEach((p,i)=>{
  const xx=n(x(i)),label=p.date+(p.partial?' *':'');
  svg+='<text x="'+xx+'" y="'+(top+hh+15)+'" transform="rotate(-55 '+xx+' '+(top+hh+15)+')" text-anchor="end" fill="currentColor">'+esc(label)+'</text>';
 });
 const labels=[];
 for(const [key,label,color] of def.keys){
  let path='',start=true;
  points.forEach((p,i)=>{if(!Number.isFinite(p[key])){start=true;return}path+=(start?'M':'L')+n(x(i))+' '+n(y(p[key]))+' ';start=false});
  if(path)svg+='<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2"/>';
  points.forEach((p,i)=>{if(!Number.isFinite(p[key]))return;const xx=n(x(i)),yy=n(y(p[key])),value=format(p[key]);svg+='<circle cx="'+xx+'" cy="'+yy+'" r="3.7" fill="'+color+'" stroke="white"><title>'+esc(p.date+' · '+label+' '+value+' · '+p.available+'/'+p.expected+' ชุด')+'</title></circle>';labels.push({x:xx,y:yy,value,color})});
 }
 const placed=[];
 for(const p of labels.sort((a,b)=>a.y-b.y||a.x-b.x)){
  let yy=p.y-9,half=Math.max(16,p.value.length*3.2);
  while(yy>12&&placed.some(q=>Math.abs(q.x-p.x)<q.half+half+3&&Math.abs(q.y-yy)<12))yy-=12;
  yy=Math.max(12,yy);placed.push({x:p.x,y:yy,half});
  svg+='<text class="quality-point-label" x="'+p.x+'" y="'+yy+'" fill="'+p.color+'" stroke="white" stroke-width="2" paint-order="stroke fill" text-anchor="middle">'+esc(p.value)+'</text>';
 }
 return svg+'</svg><div style="display:flex;gap:14px;flex-wrap:wrap">'+def.keys.map(([,name,color])=>'<span style="color:'+color+'">● '+esc(name)+'</span>').join('')+'</div><p style="font-size:12px">* ช่วงข้อมูลไม่ครบทุกชุดที่เลือก · ช่องว่างไม่ใช่ศูนย์ · สัปดาห์เริ่มวันจันทร์ · เดือนใช้ข้อมูลเฉพาะวันที่โหลด</p>';
}
function qualityTrendSheets(reports){
 const out=[];
 const sports=['all',...new Set(reports.map(r=>r.sport))],periods=[['day','วัน'],['week','สัปดาห์'],['month','เดือน']];
 // Data sheets contain every sport and aggregation; separate native Excel charts
 // use all selected sports combined to avoid hundreds of chart sheets.
 for(const [period,label] of periods){
  const rows=[['กีฬา','เริ่มช่วง','ชุดที่เลือก','ชุดที่เทียบได้','Match ทั้งหมด','มีราคา','ไม่มีราคา','มี Bookmaker','มีชุดราคาครบ','Coverage %','Bookmaker %','ชุดราคาครบ %','ชุดไม่ทราบรายการแข่ง','คู่ที่คลังโหลดไม่ได้']];
  for(const sport of sports)for(const p of qualityPeriods(reports,period,sport))rows.push([sport,p.date,p.expected,p.available,p.total,p.any,p.missing,p.named,p.complete,p.coverage,p.namedPct,p.completePct,p.unknownFixtures,p.knownFixturesWithoutArchive].map(v=>v??''));
  out.push({name:'แนวโน้มราย'+label,rows});
  const points=qualityPeriods(reports,period,'all');
  if(!points.length)continue;
  for(const [kind,def] of Object.entries(qualityTrendDefinitions)){
   if(!points.some(p=>def.keys.some(([key])=>Number.isFinite(p[key]))))continue;
   const grid=[def.keys.flatMap(([,name])=>['เริ่มช่วง (ไทย)',name])];
   for(const p of points)grid.push(def.keys.flatMap(([key])=>[{value:Date.parse(p.date+'T00:00:00Z')/86400000+25569,style:8},Number.isFinite(p[key])?{value:p[key],style:def.pct?3:0}:'']));
   out.push({name:'กราฟ'+(kind==='coverage'?'%':'จำนวน')+label,rows:grid,filter:false,chart:{title:def.title+' · ราย'+label+' · รวมกีฬาที่เลือก',yTitle:def.pct?'Coverage (%)':'จำนวน Match',series:def.keys.map(([,name],i)=>({name,xCol:i*2,yCol:i*2+1,count:points.length}))}});
  }
 }
 return out;
}
// Compare source coverage against all fixtures in comparable archives; league
// and country coverage instead use only fixtures in that league or country.
// A source not present in an otherwise loaded archive has zero observed matches,
// not an assertion that the source should have offered odds for those fixtures.
const qualityDimensions={books:'Bookmaker',providers:'Provider',leagues:'ลีก / รายการ',countries:'ประเทศ'};
function qualityDimensionItems(reports,dimension,sport='all'){
 if(!Object.hasOwn(qualityDimensions,dimension))throw Error('ประเภทข้อมูลไม่ถูกต้อง');
 const map=new Map();
 for(const r of reports){
  if(sport!=='all'&&r.sport!==sport)continue;
  if(dimension==='books'||dimension==='providers'){
   for(const x of r[dimension]||[])map.set(x.name,x.name);
  }else for(const l of r.leagues||[]){
   const key=dimension==='countries'?l.country:JSON.stringify([l.country,l.league]);
   map.set(key,dimension==='countries'?l.country:l.country+' · '+l.league);
  }
 }
 return [...map].sort((a,b)=>a[1].localeCompare(b[1],'th'));
}
function qualityDimensionPeriods(reports,dimension,ids,period='day',sport='all'){
 if(!['day','week','month'].includes(period)||!Object.hasOwn(qualityDimensions,dimension))throw Error('ตัวกรองไม่ถูกต้อง');
 const keys=[...new Set(ids||[])],groups=new Map(),source=dimension==='books'||dimension==='providers';
 if(keys.length>5)throw Error('เลือกเปรียบเทียบได้สูงสุด 5 รายการ');
 for(const r of reports){
  if(sport!=='all'&&r.sport!==sport)continue;
  const date=qualityPeriodKey(r.date,period);
  if(!groups.has(date))groups.set(date,[]);
  groups.get(date).push(r);
 }
 return [...groups].sort(([a],[b])=>a.localeCompare(b)).map(([date,rs])=>{
  const values=keys.map(id=>{
   let total=0,any=0,expected=0,available=0,knownWithoutArchive=0,unknownFixtures=0;
   for(const r of rs){
    if(r.total===null){expected++;unknownFixtures++;continue}
    if(source){
     expected++;
     if(r.any===null){knownWithoutArchive+=r.total;continue}
     available++;total+=r.total;any+=(r[dimension]||[]).find(x=>x.name===id)?.matches??0;
    }else{
     const leagues=(r.leagues||[]).filter(l=>dimension==='countries'?l.country===id:JSON.stringify([l.country,l.league])===id);
     // A known fixture file containing no matches in the selected league
     // contributes neither a denominator nor a misleading 0% point.
     if(!leagues.length)continue;
     const count=leagues.reduce((n,l)=>n+l.total,0);expected++;
     if(r.any===null||leagues.some(l=>l.any===null)){knownWithoutArchive+=count;continue}
     available++;total+=count;any+=leagues.reduce((n,l)=>n+l.any,0);
    }
   }
   return {id,total:available?total:null,any:available?any:null,missing:available?total-any:null,coverage:available?qualityPct(any,total):null,expected,available,knownWithoutArchive,unknownFixtures,partial:available<expected};
  });
  return {date,values,expected:rs.length,available:rs.filter(r=>r.total!==null&&r.any!==null).length,partial:values.some(v=>v.partial)};
 });
}
function qualityDimensionPlot(points,items,metric){
 const colors=['#176a91','#27764a','#8754a2','#bd4545','#9a651f'],pct=metric==='coverage',label=pct?'Coverage (%)':metric==='any'?'จำนวน Match ที่มีราคา':'จำนวน Match ที่ไม่พบราคา';
 const def={title:label,keys:items.map(([,name],i)=>['v'+i,name,colors[i]]),pct};
 const data=points.map(p=>({...p,...Object.fromEntries(p.values.map((v,i)=>['v'+i,v[metric]]))}));
 return {def,data};
}
function qualityDimensionSheets(reports,dimension,items,sport='all'){
 const out=[],title=qualityDimensions[dimension];
 for(const [period,label] of [['day','วัน'],['week','สัปดาห์'],['month','เดือน']]){
  const data=qualityDimensionPeriods(reports,dimension,items.map(([id])=>id),period,sport);
  const rows=[['กีฬา','มิติ','ชื่อ','เริ่มช่วง','ชุดที่เกี่ยวข้อง','ชุดที่เทียบได้','Match ทั้งหมด','มีราคา','ไม่พบราคา','Coverage %','คู่ที่คลังโหลดไม่ได้','ชุดไม่ทราบรายการแข่ง']];
  for(const p of data)p.values.forEach((v,i)=>rows.push([sport,title,items[i][1],p.date,v.expected,v.available,v.total,v.any,v.missing,v.coverage,v.knownWithoutArchive,v.unknownFixtures].map(x=>x??'')));
  out.push({name:'เปรียบเทียบราย'+label,rows});
  for(const metric of ['coverage','any','missing']){
   if(!data.some(p=>p.values.some(v=>Number.isFinite(v[metric]))))continue;
   const {def}=qualityDimensionPlot(data,items,metric),grid=[items.flatMap(([,name])=>['เริ่มช่วง (ไทย)',name])];
   for(const p of data)grid.push(p.values.flatMap(v=>[{value:Date.parse(p.date+'T00:00:00Z')/86400000+25569,style:8},Number.isFinite(v[metric])?{value:v[metric],style:metric==='coverage'?3:0}:'']));
   out.push({name:'กราฟ'+(metric==='coverage'?'%':metric==='any'?'มีราคา':'ไม่พบราคา')+label,rows:grid,filter:false,chart:{title:title+' · '+def.title+' · ราย'+label+' · '+sport,yTitle:def.title,series:items.map(([,name],i)=>({name,xCol:i*2,yCol:i*2+1,count:data.length}))}});
  }
 }
 out.push({name:'นิยามเปรียบเทียบ',filter:false,rows:[['รายการ','นิยาม'],['ขอบเขต',title+' / '+sport],['Bookmaker/Provider','จำนวนคู่ที่พบราคาจากแหล่งนั้น หารด้วยคู่ทั้งหมดในชุดที่เทียบได้; ไม่ใช่สัดส่วนของตลาดที่แหล่งนั้นมีหน้าที่เสนอ'],['ลีก/ประเทศ','จำนวนคู่ที่มีราคาหารด้วยคู่ในลีกหรือประเทศนั้นจากไฟล์รายการแข่งที่เทียบได้'],['ข้อมูลขาด','ไฟล์ที่โหลดไม่ได้ไม่ถูกนับเป็นศูนย์; วันไม่มีคู่ในลีกไม่สร้างตัวหาร'],['ช่วงสรุป','สัปดาห์เริ่มจันทร์; รวมจากวันและกีฬาที่เลือกเท่านั้น']]});
 return out;
}
function bindQualityDimensions(root,reports){
 const q=k=>root.querySelector('[data-quality-dimension="'+k+'"]'),dimension=q('type'),sport=q('sport'),period=q('period'),choice=q('items'),plot=q('plot'),message=q('message'),button=q('export');
 if(!dimension||!sport||!period||!choice||!plot||!message||!button)return;
 let items=[];
 const selected=()=>[...choice.selectedOptions].map(o=>[o.value,items.find(x=>x[0]===o.value)?.[1]||o.value]);
 function draw(){
  const chosen=selected();
  if(chosen.length>5||!chosen.length){plot.innerHTML='';message.textContent=chosen.length?'เลือกได้สูงสุด 5 รายการ':'เลือกรายการเพื่อเปรียบเทียบ';button.disabled=true;return}
  const data=qualityDimensionPeriods(reports,dimension.value,chosen.map(([id])=>id),period.value,sport.value);
  const detail=data.flatMap(p=>p.values.map((v,i)=>'<tr>'+[p.date,chosen[i][1],v.total,v.any,v.missing,v.coverage===null?null:v.coverage.toFixed(2)+'%',v.available+'/'+v.expected].map(x=>'<td>'+esc(x??'—')+'</td>').join('')+'</tr>')).join('');
  plot.innerHTML=['coverage','any','missing'].map(metric=>{const {def,data:series}=qualityDimensionPlot(data,chosen,metric);return '<h4>'+esc(def.title)+'</h4><div style="overflow-x:auto">'+qualityTrendSVG(series,def)+'</div>'}).join('')+'<details><summary>รายละเอียดจำนวนและตัวหาร</summary><div style="overflow:auto;max-height:350px"><table><thead><tr><th>เริ่มช่วง</th><th>รายการ</th><th>ทั้งหมด</th><th>มีราคา</th><th>ไม่พบราคา</th><th>Coverage</th><th>ชุดเทียบได้</th></tr></thead><tbody>'+detail+'</tbody></table></div></details>';
  message.textContent='เลือก '+chosen.length+' รายการ · * มีชุดที่เกี่ยวข้องแต่เทียบไม่ได้';button.disabled=!data.length;
 }
 function refill(){items=qualityDimensionItems(reports,dimension.value,sport.value);choice.innerHTML=items.map(([id,name],i)=>'<option value="'+esc(id)+'" '+(i<Math.min(3,items.length)?'selected':'')+'>'+esc(name)+'</option>').join('');draw()}
 dimension.onchange=refill;sport.onchange=refill;period.onchange=draw;choice.onchange=draw;
 button.onclick=async()=>{const chosen=selected();button.disabled=true;try{const sheets=qualityDimensionSheets(reports,dimension.value,chosen,sport.value),X=await chartExcel();downloadChartFile(new Blob([X.workbook(sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-quality-comparison.xlsx');message.textContent='ส่งออกรายงานเปรียบเทียบแล้ว'}catch(e){message.textContent=e.message||'ส่งออกไม่สำเร็จ'}finally{button.disabled=false}};
 refill();
}
function monitoringRows(doc,sport,market){
 const points=Array.isArray(doc?.points)?doc.points:[],out=[];
 for(const p of points){
  const t=exactTime(p.observedAt),x=p.sports?.[sport],m=x?.markets?.[market];
  if(t===null)continue;
  const count=v=>Number.isInteger(v)&&v>=0?v:null,total=count(x?.matches),fresh=count(m?.fresh),recorded=count(m?.recorded),named=count(m?.namedFresh);
  out.push({t,total,fresh,recorded,named,coverage:qualityPct(fresh,total),namedPct:qualityPct(named,total)});
 }
 return out.sort((a,b)=>a.t-b.t);
}
const monitoringAlertLevels={critical:'วิกฤต',warning:'เฝ้าระวัง',unknown:'ไม่ทราบ'};
function monitoringAlerts(doc,now=Date.now()){
 const alerts=[],add=(level,code,scope,message,value=null)=>alerts.push({level,code,scope,message,value});
 const at=exactTime(doc?.generatedAt),age=at===null?null:(now-at)/60000;
 if(age===null||age<0)add('unknown','report_time','Monitoring','ไม่ทราบเวลารายงานที่ถูกต้อง');
 else if(age>120)add('critical','report_stale','Monitoring','รายงานไม่ได้อัปเดตเกิน 120 นาที',Math.round(age));
 for(const q of doc?.quotas||[]){
  for(const [period,used,cap] of [['วัน',q.reservedUtcDay,q.internalDailyCap],['เดือน',q.reservedUtcMonth,q.internalMonthlyCap]]){
   if(!Number.isFinite(cap)||cap<=0)continue;
   if(!Number.isFinite(used)||used<0){add('unknown','quota_unknown',q.name,'ไม่ทราบยอดจองภายในราย'+period);continue}
   const pct=100*used/cap;
   if(pct>=80)add(pct>=100?'critical':'warning','quota_'+period,q.name,'ยอดจองภายในราย'+period+' '+pct.toFixed(2)+'% · ไม่ใช่โควตาจริงจากผู้ให้บริการ',Number(pct.toFixed(2)));
  }
 }
 const points=(doc?.points||[]).map(p=>({p,t:exactTime(p.observedAt)})).filter(x=>x.t!==null&&x.t<=now).sort((a,b)=>a.t-b.t);
 const last=points.at(-1);
 if(!last){add('unknown','no_observation','Freshness','ยังไม่มีจุดตรวจราคาที่ใช้ได้');return alerts}
 if(now-last.t>120*60000){add('critical','observation_stale','Freshness','ไม่มีจุดตรวจราคาภายใน 120 นาที',Math.round((now-last.t)/60000));return alerts}
 const day=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(t));
 // Only compare nearby observations within the same Bangkok fixture day.
 const prev=points.slice(0,-1).reverse().find(x=>last.t-x.t<=3*3600000&&last.t-x.t>=15*60000&&day(x.t)===day(last.t));
 for(const sport of archiveSports){
  const x=last.p.sports?.[sport],total=x?.matches;
  if(!Number.isInteger(total)||total<0){add('unknown','missing_sport',sport,'ไม่ทราบจำนวนการแข่งขันหรือคลังราคา');continue}
  if(total===0)continue;
  for(const market of Object.keys(types)){
   const m=x.markets?.[market],v=m?.fresh,old=prev?.p.sports?.[sport],n=old?.matches,oldV=old?.markets?.[market]?.fresh;
   if(!Number.isInteger(v)||v<0||v>total)continue;
   if(prev&&total>=10&&Number.isInteger(n)&&n>=10&&Number.isInteger(oldV)&&oldV>=0&&oldV<=n){
    const delta=(v/total-oldV/n)*100;
    if(delta<=-10+1e-9)add('warning','freshness_drop',sport+' · '+types[market],'Freshness ลดลงจาก '+(100*oldV/n).toFixed(2)+'% เป็น '+(100*v/total).toFixed(2)+'% (จุดเปอร์เซ็นต์)',Number(delta.toFixed(2)));
   }
  }
 }
 return alerts;
}
function monitoringEfficiencyRows(doc){
 return [['API','กีฬา','เวลารายงาน (ไทย)','สถานะ','Request ที่รายงาน','คู่จากต้นทาง (ครั้งที่พบ)','คู่จับคู่ได้ (ครั้งที่พบ)','คู่จับคู่ไม่ได้ที่รายงาน','บันทึกราคาใหม่','คู่เสริม','จับคู่ได้ / Request','บันทึกใหม่ / Request','HTTP','ขั้นตอนที่ล้มเหลว','ฐานการนับ'],...(Array.isArray(doc?.efficiency)?doc.efficiency:[]).map(r=>[r.provider,r.sport,exactTime(r.observedAt)===null?'':trendStamp(exactTime(r.observedAt)),r.status,r.requests,r.sourceMatches,r.matched,r.unmatched,r.newRecords,r.supplementalMatches,r.matchedPerRequest,r.newRecordsPerRequest,r.httpStatus,r.failureStage,r.basis])];
}
function monitoringAlertRows(doc,now=Date.now()){
 return [['ระดับ','รหัส','ขอบเขต','รายละเอียด','ค่า'],...monitoringAlerts(doc,now).map(a=>[monitoringAlertLevels[a.level],a.code,a.scope,a.message,a.value])];
}
function monitoringSheets(doc,sport,market,now=Date.now()){
 const quota=[['API','จองวันนี้ UTC','จองเดือนนี้ UTC','เพดานภายใน/วัน','เพดานภายใน/เดือน','เหลือภายใน/วัน','เหลือภายใน/เดือน','สถานะ'],...(doc.quotas||[]).map(q=>[q.name,q.reservedUtcDay,q.reservedUtcMonth,q.internalDailyCap,q.internalMonthlyCap,q.remainingInternalDay,q.remainingInternalMonth,q.status])];
 const data=monitoringRows(doc,sport,market),rows=[['เวลาไทย','เวลา UTC','กีฬา','ตลาด','Match ทั้งหมด','พบราคา','สด 60 นาที','สดและมี Bookmaker','Fresh %','Named fresh %'],...data.map(p=>[trendStamp(p.t),new Date(p.t).toISOString(),sport,types[market]||market,p.total,p.recorded,p.fresh,p.named,p.coverage,p.namedPct])];
 return [{name:'Quota ภายใน',rows:quota},{name:'Freshness รายชั่วโมง',rows},{name:'API Efficiency',rows:monitoringEfficiencyRows(doc)},{name:'Alerts',rows:monitoringAlertRows(doc,now)},{name:'นิยาม',rows:[['รายการ','คำอธิบาย'],['Quota','ยอดจองก่อนเรียก API ไม่ใช่ยอดใช้จริงหรือยอดคงเหลือจากผู้ให้บริการ'],['UTC','วันและเดือนของ Quota ใช้ UTC'],['Freshness','ข้อมูลตรวจพบราคาใน 60 นาทีจาก audit เดิม หารด้วยคู่ทั้งหมด ไม่ใช่เฉพาะคู่ live'],['ช่องว่าง','ไม่ทราบ ไม่เติมย้อนหลัง'],['ประสิทธิภาพ','ใช้รายงาน collector ล่าสุดที่อนุญาตให้เผยแพร่; คู่ที่พบซ้ำในหลายหน้าอาจถูกนับซ้ำ; ไม่ใช่จำนวนคู่ไม่ซ้ำหรือผลสะสมตลอดเดือน'],['Alerts','เกณฑ์ยอดจอง 80%/100%, รายงานเกิน 120 นาที, Freshness ลด ≥10 จุดเปอร์เซ็นต์จากจุดก่อนหน้าวันเดียวกันภายใน 3 ชั่วโมง (อย่างน้อย 10 คู่ทั้งสองจุด)'],['เวลาเก็บข้อมูล',doc.generatedAt||'']]}];
}
const coverageSportLabels={football:'ฟุตบอล',tennis:'เทนนิส',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
function coverageTargetModel(doc,now=Date.now()){
 const observed=exactTime(doc?.generatedAt);
 if(observed===null||observed>now||!doc.coverage||typeof doc.coverage!=='object'||doc.targetPctEachMarket!==80)throw Error('รายงาน Coverage ไม่ถูกต้องหรือเวลายังไม่ยืนยัน');
 const count=(v,max=Infinity)=>Number.isInteger(v)&&v>=0&&v<=max?v:null;
 const pct=(v,n)=>v!==null&&n>0?Math.round(v*10000/n)/100:null;
 const markets=[],providers=[],summary=[];
 for(const [sport,label] of Object.entries(coverageSportLabels)){
  const src=doc.coverage[sport],n=count(src?.matches),rows=[];
  const required={football:['1x2','doubleChance','moneyline','handicap','totals','correctScore','oddEven'],basketball:['moneyline','handicap','totals','correctScore','oddEven'],volleyball:['moneyline','handicap','totals','setHandicap','correctScore','oddEven'],badminton:['moneyline','handicap','totals','setHandicap','gameHandicap','correctScore','oddEven'],tennis:['moneyline','totals','setHandicap','gameHandicap','correctScore','oddEven']};
  for(const market of required[sport]){
   const v=src?.marketCoverage?.[market]||{};
   const full=n===null?null:count(v.recordedFullMatchCount,n),fresh=n===null?null:count(v.freshFullMatchCount,full??n);
   const target=n>0?Math.ceil(n*80/100):null;
   const gap=target!==null&&full!==null?Math.max(0,target-full):null;
   const recovery=doc.recoveryPlanning?.status==='ok'?doc.recoveryPlanning?.sports?.[sport]?.marketGaps?.[market]:null;
   const ceiling=n===null||full===null||recovery?.missing!==n-full?null:count(recovery?.maxIfActiveGapsRecovered,n);
   const row={sport,label,market,n,full,fresh,target,gap,fullPct:pct(full,n),freshPct:pct(fresh,n),freshGap:target!==null&&fresh!==null?Math.max(0,target-fresh):null,
    active:n===null?null:count(recovery?.recoverableMissing,n),terminal:n===null?null:count(recovery?.terminalMissing,n),unknown:n===null?null:count(recovery?.unconfirmedStatusMissing,n),
    ceilingPct:pct(ceiling,n),afterRecovery:target!==null&&ceiling!==null?Math.max(0,target-ceiling):null,measurement:market==='correctScore'?'พบราคาเท่านั้น':'ชุดครบ'};
   rows.push(row);markets.push(row);
  }
  const known=rows.filter(r=>r.gap!==null),main=rows.find(r=>r.market===(sport==='football'?'1x2':'moneyline'));
  summary.push({sport,label,n,mainPct:main?.fullPct??null,freshPct:main?.freshPct??null,mainGap:main?.gap??null,passed:known.filter(r=>r.gap===0).length,known:known.length,total:rows.length,
   allMet:known.some(r=>r.gap>0)?false:known.length===rows.length?true:null});
  for(const [provider,values] of Object.entries(src?.providerFullMatchContributions||{})){
   for(const [market,v] of Object.entries(values||{})){
    if(!Object.hasOwn(types,market)||!v||n===null)continue;
    const complete=count(v.completeOrPresenceMatches,n),fresh=count(v.freshCompleteOrPresenceMatches,complete??n),exclusive=count(v.exclusiveMatchesAmongNamedProviders,complete??n);
    providers.push({sport,label,provider,market,n,complete,fresh,exclusive,pct:pct(complete,n),freshPct:pct(fresh,n)});
   }
  }
 }
 return {observed,ageMinutes:Math.floor((now-observed)/60000),summary,markets,providers};
}
function coverageTargetSheets(model,sport='all',market='all'){
 const filter=r=>(sport==='all'||r.sport===sport)&&(market==='all'||r.market===market),safe=v=>v??'';
 const summary=[['กีฬา','Match ทั้งหมด','ตลาดหลัก %','สด 60 นาที %','ขาดตลาดหลัก','ตลาดผ่าน 80%','ตลาดประเมินได้','ตลาดทั้งหมด','ผ่านทุกตลาดที่วัดได้'],...model.summary.filter(r=>sport==='all'||r.sport===sport).map(r=>[r.label,r.n,r.mainPct,r.freshPct,r.mainGap,r.passed,r.known,r.total,r.allMet===null?'ไม่ทราบ':r.allMet?'ผ่าน':'ไม่ผ่าน'].map(safe))];
 const markets=[['กีฬา','ตลาด','Match ทั้งหมด','ชุดครบ/พบ','สดครบ/พบ','เป้าหมายจำนวน','ขาดอีก','Coverage %','Fresh %','ขาดสดอีก','ขาดที่ active','ขาดที่จบแล้ว','ขาดที่รอยืนยัน','เพดานสมมติ active %','ขาดหลังสมมติกู้ครบ','เกณฑ์'],...model.markets.filter(filter).map(r=>[r.label,types[r.market],r.n,r.full,r.fresh,r.target,r.gap,r.fullPct,r.freshPct,r.freshGap,r.active,r.terminal,r.unknown,r.ceilingPct,r.afterRecovery,r.measurement].map(safe))];
 const providers=[['กีฬา','Provider','ตลาด','Match ทั้งหมด','ชุดครบ/พบ','สดครบ/พบ','เฉพาะ Provider นี้*','Coverage %','Fresh %'],...model.providers.filter(filter).map(r=>[r.label,r.provider,types[r.market],r.n,r.complete,r.fresh,r.exclusive,r.pct,r.freshPct].map(safe))];
 return [{name:'เป้าหมาย 80%',rows:summary},{name:'รายละเอียดตลาด',rows:markets},{name:'Provider',rows:providers},{name:'นิยาม',rows:[['รายการ','คำอธิบาย'],['รายงาน UTC',new Date(model.observed).toISOString()],['ขอบเขต','รายการแข่งขันหลักของรายงานล่าสุด ไม่ใช่ทุกคู่ทั่วโลก'],['เป้าหมาย','80% ต่อกีฬาและต่อตลาด; ราคาเต็ม Match เท่านั้น'],['Correct Score','วัดการพบราคาเท่านั้น ไม่ยืนยันครบทุกผลคะแนน'],['Fresh','ชุดราคาครบใน 60 นาทีก่อนเวลารายงาน ไม่ใช่เวลาปัจจุบัน'],['เพดาน active','สมมติว่ากู้คืนทุกช่องว่าง active ได้ ไม่ใช่การคาดการณ์'],['* Provider','เฉพาะในบรรดา Provider ที่ระบุชื่อ; ห้ามรวมเปอร์เซ็นต์ซ้ำ'],['ช่องว่าง','ไม่ทราบหรือรายงานรุ่นเก่า ไม่แทนด้วย 0']]}];
}
function mappingDiagnosticSheets(doc,sport='all'){
 const attempt=doc?.lastAttempt,at=exactTime(attempt?.attemptedAt),count=v=>Number.isInteger(v)&&v>=0?v:null;
 const summary=[['กีฬา','วันแข่งขัน','รายการ API','จับคู่วันเดียวกัน','Mapping API %','รายการหลัก','จับคู่รายการหลัก','Mapping หลัก %','สถานะ']];
 const detail=[['กีฬา','สาเหตุ','จำนวนในวันแข่งขัน','จำนวนทั้ง Board']];
 const reasons={missing_identity:'ตัวตนไม่ครบ',ambiguous_scoped_identity:'พบหลายคู่',context_conflict:'บริบทขัดแย้ง',kickoff_review_required:'เวลาต่าง ต้องตรวจสอบ',identity_review_required:'ต้องตรวจสอบตัวตน',competition_or_context_mismatch:'รายการหรือบริบทไม่ตรง',kickoff_outside_window:'เวลานอกช่วง',participant_or_competition_unresolved:'ผู้แข่งขันหรือรายการยังไม่ตรง'};
 for(const [key,label] of Object.entries(coverageSportLabels)){
  if(sport!=='all'&&sport!==key)continue;
  const r=attempt?.sports?.[key],m=r?.status==='ok'&&at!==null?r.todayMapping:null;
  const n=count(m?.distinctSourceIds),matched=count(m?.sameDayMatchedSourceIds),canonical=count(m?.eligibleCanonicalMatches),mapped=count(m?.matchedCanonicalMatches);
  const pct=(x,y)=>x!==null&&y>0&&x<=y?Math.round(x*10000/y)/100:null;
  summary.push([label,m?.date,n,matched,pct(matched,n),canonical,mapped,pct(mapped,canonical),m?'ตรวจแล้ว':r?.status==='failed'?'ล้มเหลว':'ไม่ทราบ'].map(v=>v??''));
  for(const [reason,name] of Object.entries(reasons)){
   const total=r?.status==='ok'&&at!==null&&r.mappingDiagnostics&&typeof r.mappingDiagnostics==='object'?count(r.mappingDiagnostics[reason]??0):null;
   const today=r?.status==='ok'&&at!==null&&r.todayMappingDiagnostics&&typeof r.todayMappingDiagnostics==='object'?count(r.todayMappingDiagnostics[reason]??0):null;
   detail.push([label,name,today??'',total??'']);
  }
 }
 return [{name:'Match Mapping',rows:summary},{name:'Mapping Diagnostics',rows:detail},{name:'Mapping นิยาม',rows:[['รายการ','ค่า'],['เวลาเก็บ Board UTC',at===null?'ไม่ทราบ':new Date(at).toISOString()],['Mapping','การยืนยันตัวตน ไม่ใช่ Odds Coverage'],['สาเหตุ','เฉพาะรายการที่ผ่านขั้นตอนวิเคราะห์ตัวตน ไม่รวม ID ซ้ำหรือ approval conflict'],['ช่องว่าง','ไม่ทราบ ไม่ใช่ศูนย์']]}];
}
function mountCoverageTarget(root,get){
 if(!root)return;
 root.innerHTML='<h3>Coverage Target ≥80% · 5 กีฬา</h3><p>ตรวจราคาเต็ม Match และความสดจากรายงาน GitHub ไม่ใช้ราคาเดี่ยวหรือราคาไม่ยืนยันมานับเป็นชุดครบ</p><button type="button" data-ct="load">โหลด Coverage 80%</button><p data-ct="status" role="status"></p><div data-ct="result"></div>';
 const q=k=>root.querySelector('[data-ct="'+k+'"]'),btn=q('load'),status=q('status'),result=q('result');
 const table=rows=>'<div style="overflow:auto"><table><thead><tr>'+rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1).map(r=>'<tr>'+r.map(v=>'<td>'+esc(v===''?'—':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 btn.onclick=async()=>{btn.disabled=true;result.innerHTML='';status.textContent='กำลังโหลด…';try{
  const report=await get('odds-history/free-quota-plan.json'),model=coverageTargetModel(report);
  status.textContent='รายงาน '+trendStamp(model.observed)+' · อายุ '+model.ageMinutes+' นาที'+(model.ageMinutes>60?' · ข้อมูลรายงานเกิน 1 ชั่วโมง':'');
  result.innerHTML='<label>กีฬา <select data-ct="sport"><option value="all">ทั้ง 5 กีฬา</option>'+Object.entries(coverageSportLabels).map(([s,l])=>'<option value="'+s+'">'+esc(l)+'</option>').join('')+'</select></label> <label>ตลาด <select data-ct="market"><option value="all">ทุกตลาด</option>'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <button type="button" data-ct="export">Export Coverage Excel</button><div data-ct="tables"></div><p>Correct Score = พบราคาเท่านั้น · สด 60 นาที ณ เวลารายงาน · เพดาน active เป็นสมมติฐาน ไม่ใช่ผลจริง · ไม่รวม Provider ซ้ำ · ช่อง — คือไม่ทราบ</p>';
  const sport=q('sport'),market=q('market'),area=q('tables'),exportBtn=q('export');
  const sheets=()=>[...coverageTargetSheets(model,sport.value,market.value),...mappingDiagnosticSheets(report,sport.value)];
  const draw=()=>{const data=sheets();area.innerHTML='<h4>สรุปเป้าหมายรายกีฬา</h4>'+table(data[0].rows)+'<h4>ช่องว่างรายตลาด</h4>'+table(data[1].rows)+'<h4>ผลงานราย Provider</h4>'+table(data[2].rows)+'<h4>Match Identity Mapping · MoviOdds</h4><p>การจับคู่ตัวตน ไม่ใช่ Coverage ราคา · เวลา Board: '+esc(data[6].rows[1][1])+'</p>'+table(data[4].rows)+'<h4>สาเหตุที่ต้องตรวจสอบ</h4>'+table(data[5].rows)};
  sport.onchange=draw;market.onchange=draw;draw();
  exportBtn.onclick=async()=>{exportBtn.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(sheets())],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-coverage-80.xlsx')}catch(e){status.textContent='ส่งออกไม่สำเร็จ · '+e.message}finally{exportBtn.disabled=false}};
 }catch(e){status.textContent='ยังโหลดรายงาน Coverage ไม่ได้ · '+e.message}finally{btn.disabled=false}};
}
function hourlyInplayCoverage(doc,now=Date.now()){
 const observed=exactTime(doc?.generatedAt);
 if(observed===null||observed>now||doc?.targetIntervalMinutes!==60||!doc.sports)throw Error('รายงานรายชั่วโมงไม่ถูกต้อง');
 const count=(v,max=Infinity)=>Number.isInteger(v)&&v>=0&&v<=max?v:null;
 const ageMinutes=Math.floor((now-observed)/60000),stale=now-observed>3600000;
 const rows=Object.entries(coverageSportLabels).map(([sport,label])=>{
  const d=doc.sports[sport]?.inplay,n=count(d?.freshLiveFixtureMatches),covered=n===null||d?.archivePresent!==true?null:count(d?.freshLiveFixturesWithInplayOdds,n);
  const pct=n>0&&covered!==null?Math.round(covered*10000/n)/100:null,target=n>0?Math.ceil(n*0.8):null,gap=target!==null&&covered!==null?Math.max(0,target-covered):null;
  const status=!d?'not_reported':d.archivePresent!==true?'archive_unavailable':n===null||covered===null?'invalid_counts':n===0?'no_live_fixtures':gap===0?'met':'below_target';
  return {sport,label,n,covered,pct,target,gap,status};
 });
 return {observed,ageMinutes,stale,rows};
}
const hourlyInplayStatus={not_reported:'ยังไม่มีรายงาน',archive_unavailable:'คลังราคาไม่พร้อม',invalid_counts:'ข้อมูลจำนวนไม่ถูกต้อง',no_live_fixtures:'ไม่มีคู่ Live สดในชุดข้อมูล',met:'ถึงเป้าหมาย',below_target:'ต่ำกว่าเป้าหมาย'};
function hourlyInplaySheets(model){
 return [{name:'In-Play 60 นาที',rows:[['กีฬา','คู่ Live สด','พบราคา In-Play สด','Coverage %','เป้าหมายจำนวน','ขาดอีก','สถานะ'],...model.rows.map(r=>[r.label,r.n,r.covered,r.pct,r.target,r.gap,hourlyInplayStatus[r.status]].map(v=>v??''))]},{name:'นิยาม',rows:[['รายการ','ค่า'],['เวลาออกรายงาน',new Date(model.observed).toISOString()],['อายุรายงาน (นาที)',model.ageMinutes],['เกิน 60 นาที',model.stale?'ใช่':'ไม่'],['ขอบเขต','คู่ที่มีสถานะ Live และตรวจภายใน 60 นาที; มีราคา In-Play อย่างน้อยหนึ่งราคา ไม่ใช่ชุดครบทุกตลาด'],['ช่องว่าง','ไม่ทราบ ไม่ใช่ศูนย์'],['เป้าหมาย','80% ต่อกีฬาในชุดข้อมูลที่ตรวจได้ ไม่ใช่การแข่งขันทั่วโลก']]}];
}
function hourlyRecoveryRows(doc,sport,now=Date.now()){
 const rows=[],seen=new Set(),count=v=>Number.isInteger(v)&&v>=0?v:null;
 for(const p of (Array.isArray(doc?.points)?doc.points:[])){
  const t=exactTime(p.observedAt);if(t===null||t>now)continue;
  const x=p.sports?.[sport]?.inplay,n=count(x?.freshLiveFixtureMatches),covered=x?.archivePresent===true?count(x.freshLiveFixturesWithInplayOdds):null,valid=covered!==null&&n!==null&&covered<=n;
  const r=p.fallbackRecovery,at=exactTime(r?.observedAt),v=r?.sports?.[sport];
  // A retained recovery attempt may appear in adjacent observations. Count once.
  const comparable=at!==null&&at<=t+1800000&&at<=now&&Math.abs(t-at)<=3600000&&v&&!seen.has(at);
  if(comparable)seen.add(at);
  rows.push({t,n,covered:valid?covered:null,coverage:valid&&n>0?Math.round(covered*10000/n)/100:null,missingRecovered:comparable?count(v.missingToFresh):null,staleRecovered:comparable?count(v.staleToFresh):null,newGaps:comparable?count(v.freshToGap):null});
 }
 return rows.sort((a,b)=>a.t-b.t);
}
function hourlyRecoverySheets(rows,sport){
 return [{name:'ประวัติรายชั่วโมง',rows:[['กีฬา','เวลาไทย','คู่ Live สด','มีราคา In-Play','Coverage %','กู้คืนราคาใหม่','กู้คืนราคาค้าง','เกิดช่องว่างใหม่'],...rows.map(r=>[sport,trendStamp(r.t),r.n,r.covered,r.coverage,r.missingRecovered,r.staleRecovered,r.newGaps].map(v=>v??''))]},{name:'นิยาม',rows:[['รายการ','ความหมาย'],['Coverage','พบราคา In-Play อย่างน้อยหนึ่งราคา ต่อคู่ Live สด'],['Recovery','ตลาดผู้ชนะของคู่ active ที่เทียบ Match ID เดียวกัน; ไม่ใช่เฉพาะ In-Play'],['ช่องว่าง','ไม่ทราบหรือไม่มีรายงาน ไม่ใช่ศูนย์'],['ขอบเขต','ข้อมูลรายชั่วโมงที่เก็บจริง ไม่เติมย้อนหลัง']]}];
}
function mountHourlyRecovery(root,get){
 if(!root)return;
 root.innerHTML='<h3>In-Play / Recovery History · 31 วัน</h3><p>แยก Coverage ของคู่ Live จากการกู้คืนตลาดผู้ชนะของคู่ active</p><label>กีฬา <select data-hr="sport">'+Object.entries(coverageSportLabels).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>ช่วง <select data-hr="hours"><option value="24">24 ชั่วโมง</option><option value="168">7 วัน</option><option value="744">31 วัน</option></select></label> <button data-hr="load" type="button">โหลดประวัติ</button> <button data-hr="export" type="button" disabled>Export Excel</button><p data-hr="status" role="status"></p><div data-hr="plot"></div>';
 const q=k=>root.querySelector('[data-hr="'+k+'"]'),sport=q('sport'),hours=q('hours'),load=q('load'),button=q('export'),status=q('status'),plot=q('plot');let doc=null,rows=[];
 const draw=()=>{if(!doc)return;rows=hourlyRecoveryRows(doc,sport.value).filter(r=>r.t>=Date.now()-Number(hours.value)*3600000);const visible=rows.slice(-24).map(r=>({...r,date:trendStamp(r.t).slice(0,16),expected:1,available:r.coverage===null?0:1,partial:r.coverage===null}));const table=hourlyRecoverySheets(rows,sport.value)[0].rows;plot.innerHTML=qualityTrendSVG(visible,{title:'In-Play Coverage (%)',keys:[['coverage','Coverage','#176a91']],pct:true})+'<div style="overflow:auto;max-height:380px"><table><thead><tr>'+table[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+table.slice(1).map(r=>'<tr>'+r.map(v=>'<td>'+esc(v===''?'—':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';status.textContent='พบ '+rows.length+' จุด · กราฟแสดงสูงสุด 24 จุดล่าสุด';button.disabled=!rows.length};
 sport.onchange=hours.onchange=draw;load.onclick=async()=>{load.disabled=true;button.disabled=true;doc=null;plot.innerHTML='';try{const d=await get('odds-history/monitoring.json');if(d?.schema!==1||!Array.isArray(d.points))throw Error('รูปแบบรายงานไม่ถูกต้อง');doc=d;draw()}catch(e){status.textContent='โหลดไม่สำเร็จ · '+e.message}finally{load.disabled=false}};
 button.onclick=async()=>{button.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(hourlyRecoverySheets(rows,sport.value))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-hourly-recovery.xlsx')}catch(e){status.textContent='ส่งออกไม่สำเร็จ · '+e.message}finally{button.disabled=!rows.length}};
}
function mountHourlyInplayCoverage(root,get){
 if(!root)return;
 root.innerHTML='<h3>In-Play Coverage · เป้าหมาย 80%</h3><p>ตรวจเฉพาะคู่ Live ที่ข้อมูลสด และมีหลักฐานราคาช่วง In-Play · ไม่ใช่ราคาเต็มทุกตลาด</p><button type="button" data-hip="load">โหลดรายงาน In-Play</button> <button type="button" data-hip="export" disabled>Export Excel</button><p data-hip="status" role="status"></p><div data-hip="table"></div>';
 const q=k=>root.querySelector('[data-hip="'+k+'"]'),load=q('load'),button=q('export'),status=q('status'),area=q('table');let model=null;
 load.onclick=async()=>{load.disabled=true;button.disabled=true;model=null;area.innerHTML='';try{
  model=hourlyInplayCoverage(await get('odds-history/update-health.json'));
  status.textContent='รายงาน '+trendStamp(model.observed)+' · อายุ '+model.ageMinutes+' นาที'+(model.stale?' · เกิน 60 นาที ไม่ใช่สถานะปัจจุบัน':'');
  const rows=hourlyInplaySheets(model)[0].rows;
  area.innerHTML='<div style="overflow:auto"><table><thead><tr>'+rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1).map(r=>'<tr>'+r.map(v=>'<td>'+esc(v===''?'—':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  button.disabled=false;
 }catch(e){status.textContent='โหลดรายงานไม่สำเร็จ · '+e.message}finally{load.disabled=false}};
 button.onclick=async()=>{if(!model)return;button.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(hourlyInplaySheets(model))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-inplay-coverage.xlsx')}catch(e){status.textContent='ส่งออกไม่สำเร็จ · '+e.message}finally{button.disabled=false}};
}
const primaryStatusLabels={scheduled:'ยังไม่เริ่ม',live:'กำลังแข่งขัน',completed:'จบแล้ว',retired:'ถอนตัว',walkover:'Walkover',cancelled:'ยกเลิก',postponed:'เลื่อน',unconfirmed:'ยังไม่ยืนยัน',conflicting:'สถานะขัดแย้ง',unknown:'ไม่ทราบ'};
function primaryStatusModel(doc,now=Date.now()){
 const observed=exactTime(doc?.generatedAt);
 if(observed===null||observed>now||doc?.targetIntervalMinutes!==60||!doc.sports)throw Error('รายงาน Coverage ไม่ถูกต้อง');
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 const valid=r=>r&&count(r.matches)&&count(r.completeFreshMatches)&&r.completeFreshMatches<=r.matches&&r.targetPct===80;
 const row=(key,label,r,target)=>{const n=r.matches,c=r.completeFreshMatches;return {key,label,n,c,pct:n?Math.round(c*10000/n)/100:null,gap:n?Math.max(0,Math.ceil(n*target/100)-c):null}};
 const sports=Object.entries(coverageSportLabels).map(([sport,label])=>{
  const src=doc.sports[sport],market=sport==='football'?'1x2':'moneyline',a=src?.primaryCoverageAudit,headline=src?.markets?.[market];
  const target=sport==='tennis'?90:80; // User goal; upstream audit keeps its legacy 80% baseline.
  const bad={sport,label,market,target,valid:false,rows:[]};
  const evidence=src?.primaryCoverageGoal;
  if(evidence&&(evidence.targetPct!==target||evidence.market!==market||evidence.fixturePresent!==true||evidence.archivePresent!==true))return bad;
  if(!a||a.market!==market||!valid(a.allFixtures)||!valid(a.activeFixtures)||!a.byStatus||typeof a.byStatus!=='object'||Array.isArray(a.byStatus))return bad;
  const entries=Object.entries(a.byStatus);
  if(entries.some(([k,v])=>!Object.hasOwn(primaryStatusLabels,k)||!valid(v)))return bad;
  const total=a.allFixtures,active=a.activeFixtures,activeRows=entries.filter(([k])=>k==='scheduled'||k==='live');
  const sum=(items,field)=>items.reduce((n,[,v])=>n+v[field],0);
  if(total.matches!==src.matches||total.completeFreshMatches!==headline?.matchesWithCompleteFreshPrices||sum(entries,'matches')!==total.matches||sum(entries,'completeFreshMatches')!==total.completeFreshMatches||sum(activeRows,'matches')!==active.matches||sum(activeRows,'completeFreshMatches')!==active.completeFreshMatches)return bad;
  return {sport,label,market,target,valid:true,rows:[row('all','ทั้งหมด',total,target),row('active','ยังไม่เริ่ม + Live',active,target),...entries.map(([k,v])=>row(k,primaryStatusLabels[k],v,target))]};
 });
 return {observed,stale:now-observed>3600000,ageMinutes:Math.floor((now-observed)/60000),sports};
}
function primaryStatusSheets(model,sport='all'){
 const rows=[['เวลาไทย','กีฬา','ตลาด','สถานะ','แมตช์ทั้งหมด','ราคาสดครบ','Coverage %','เป้าหมาย %','ขาดอีก']];
 for(const s of model.sports.filter(s=>sport==='all'||s.sport===sport)){
  if(!s.valid){rows.push([trendStamp(model.observed),s.label,s.market,'ไม่ทราบ / รายงานไม่ครบ','','','',s.target,'']);continue}
  for(const r of s.rows)rows.push([trendStamp(model.observed),s.label,s.market,r.label,r.n,r.c,r.pct??'',s.target,r.gap??'']);
 }
 return [{name:'Coverage ตามสถานะ',rows},{name:'นิยาม',rows:[['รายการ','คำอธิบาย'],['ฐาน','ทั้งหมดคือทุก Match ID ไม่ซ้ำ; Active และสถานะเป็นกลุ่มวิเคราะห์ ไม่ใช่ยอดที่นำมาบวกกับทั้งหมด'],['สด','ราคาครบชุดใน 60 นาที ณ เวลารายงาน ไม่ใช่การคำนวณสดในเบราว์เซอร์'],['เป้าหมาย','เทนนิส 90% · กีฬาอื่น 80% (เป้าหมายการติดตามตลาดหลัก; audit เดิมใช้ฐาน 80%)'],['ช่องว่าง','ไม่มีแมตช์หรือรายงานไม่ครบ ไม่ใช่ 0%'],['อายุรายงาน',model.ageMinutes]]}];
}
function primaryStatusBars(s){
 if(!s.valid)return '<p>ยังไม่มีข้อมูลสถานะที่ตรวจสอบได้</p>';
 return '<div role="group" aria-label="'+esc(s.label)+' Coverage ตามสถานะ" style="display:grid;gap:8px">'+s.rows.map(r=>'<div style="display:grid;grid-template-columns:minmax(95px,1fr) minmax(120px,3fr) 75px;gap:8px;align-items:center"><span>'+esc(r.label)+'</span><div style="position:relative;background:#e7eeeb;height:18px;border-radius:3px"><div style="position:absolute;left:'+s.target+'%;height:100%;border-left:2px dashed #344d44;z-index:1" title="เป้าหมาย '+s.target+'%"></div>'+(r.pct===null?'':'<div style="height:100%;width:'+r.pct+'%;background:'+(r.n>0&&r.gap===0?'#27764a':'#176a91')+';border-radius:3px"></div>')+'</div><strong>'+ (r.pct===null?'—':r.pct.toFixed(2)+'%')+'</strong></div>').join('')+'</div><p>เส้นประ = '+s.target+'% · — = ไม่มีแมตช์ / ไม่ทราบ · ทั้งหมดและ Active ไม่ใช่กลุ่มที่นำมาบวกกัน</p>';
}
function mountPrimaryStatus(root,get){
 if(!root)return;
 root.innerHTML='<h3>Coverage ตามสถานะการแข่งขัน · 5 กีฬา</h3><p>เป้าหมายตลาดหลัก เทนนิส 90% · กีฬาอื่น 80% · ใช้จำนวนจริงจากรายงานเดิม ไม่ใช่ราคาที่สร้างขึ้น</p><button type="button" data-ps="load">โหลดรายงานสถานะล่าสุด</button> <label>กีฬา <select data-ps="sport">'+Object.entries(coverageSportLabels).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <button type="button" data-ps="export" disabled>Export Excel</button> <button type="button" data-ps="csv" disabled>Export CSV</button><p data-ps="status" role="status"></p><div data-ps="plot"></div>';
 const q=k=>root.querySelector('[data-ps="'+k+'"]'),load=q('load'),sport=q('sport'),button=q('export'),csvButton=q('csv'),status=q('status'),plot=q('plot');let model=null;
 const draw=()=>{if(!model)return;const s=model.sports.find(s=>s.sport===sport.value);const rows=primaryStatusSheets(model,sport.value)[0].rows;plot.innerHTML=primaryStatusBars(s)+'<div style="overflow:auto"><table><thead><tr>'+rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1).map(r=>'<tr>'+r.map(v=>'<td>'+esc(v===''?'—':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'};
 sport.onchange=draw;
 load.onclick=async()=>{load.disabled=true;button.disabled=true;csvButton.disabled=true;model=null;plot.innerHTML='';try{model=primaryStatusModel(await get('odds-history/update-health.json'));status.textContent='รายงาน '+trendStamp(model.observed)+' · อายุ '+model.ageMinutes+' นาที'+(model.stale?' · เกิน 60 นาที ไม่ใช่สถานะปัจจุบัน':'');draw();button.disabled=false;csvButton.disabled=false}catch(e){status.textContent='โหลดไม่สำเร็จ · '+e.message}finally{load.disabled=false}};
 csvButton.onclick=()=>{if(!model)return;try{const [header,...rows]=primaryStatusSheets(model,sport.value)[0].rows;downloadChartFile(new Blob([chartExportCSV(rows,header)],{type:'text/csv;charset=utf-8'}),'rallybook-status-coverage.csv')}catch(e){status.textContent='ส่งออกไม่สำเร็จ · '+e.message}};
 button.onclick=async()=>{if(!model)return;button.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(primaryStatusSheets(model,sport.value))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-status-coverage.xlsx')}catch(e){status.textContent='ส่งออกไม่สำเร็จ · '+e.message}finally{button.disabled=false}};
}
function mountMonitoring(root,get){
 if(!root)return;
 root.innerHTML='<h2>API Quota / Hourly Freshness Monitoring</h2><p>อ่านรายงานจากคลังข้อมูลเท่านั้น ไม่เรียก API ราคาเพิ่ม · ไม่แสดง API Key · ยอดจองภายในอาจมากกว่าการเรียกจริง</p><button type="button" data-monitor="load">โหลดรายงานล่าสุด</button><p data-monitor="status" role="status"></p><div data-monitor="result"></div>';
 const coverageRoot=document.createElement('section');root.appendChild(coverageRoot);mountCoverageTarget(coverageRoot,get);
 const primaryRoot=document.createElement('section');root.appendChild(primaryRoot);mountPrimaryStatus(primaryRoot,get);
 const inplayRoot=document.createElement('section');root.appendChild(inplayRoot);mountHourlyInplayCoverage(inplayRoot,get);
 const recoveryRoot=document.createElement('section');root.appendChild(recoveryRoot);mountHourlyRecovery(recoveryRoot,get);
 const q=k=>root.querySelector('[data-monitor="'+k+'"]'),btn=q('load'),status=q('status'),result=q('result');let doc;
 btn.onclick=async()=>{
  btn.disabled=true;result.innerHTML='';status.textContent='กำลังโหลดรายงาน…';
  try{
   doc=await get('odds-history/monitoring.json');if(doc?.schema!==1||!Array.isArray(doc.points)||!Array.isArray(doc.quotas))throw Error('รูปแบบรายงานไม่ถูกต้อง');
   const cell=v=>'<td>'+esc(v??'—')+'</td>',table=rows=>'<div style="overflow:auto"><table><thead><tr>'+rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1).map(r=>'<tr>'+r.map(cell).join('')+'</tr>').join('')+'</tbody></table></div>';
   status.textContent='รายงานล่าสุด '+(exactTime(doc.generatedAt)===null?'ไม่ระบุ':trendStamp(exactTime(doc.generatedAt)))+' · '+doc.points.length+' จุดรายชั่วโมง';
   result.innerHTML=table(monitoringSheets(doc,'football','moneyline')[0].rows)+'<h3>แจ้งเตือนคุณภาพ / Quota</h3>'+table(monitoringAlertRows(doc))+'<p>แจ้งเตือนใน Dashboard เท่านั้น · ไม่ใช่การยืนยันว่าแหล่งข้อมูลล้มเหลว · เปรียบเทียบ Freshness เฉพาะวันแข่งเดียวกัน</p><h3>API Efficiency · รอบล่าสุดที่มีรายงาน</h3>'+table(monitoringEfficiencyRows(doc))+'<p>จำนวนคู่คือครั้งที่พบจาก Board/Page ไม่ใช่ Match ไม่ซ้ำ · ไม่รวมผล private probe · ข้อมูลไม่ทราบแสดง —</p><p>เพดานภายในไม่ใช่แพ็กเกจจริง · วัน/เดือนใช้ UTC · ไม่ทราบยอดจองจะแสดง —</p><label>กีฬา <select data-monitor="sport">'+archiveSports.map(s=>'<option>'+s+'</option>').join('')+'</select></label> <label>ตลาด <select data-monitor="market">'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <label>ช่วง <select data-monitor="hours"><option value="24">24 ชั่วโมง</option><option value="72">72 ชั่วโมง</option><option value="168">7 วัน</option><option value="744">31 วัน</option></select></label><div data-monitor="plot"></div><button type="button" data-monitor="export">Export Monitoring Excel</button>';
   const sport=q('sport'),market=q('market'),hours=q('hours'),plot=q('plot'),exportBtn=q('export');
   const draw=()=>{
    const cutoff=Date.now()-Number(hours.value)*3600000,rows=monitoringRows(doc,sport.value,market.value).filter(p=>p.t>=cutoff&&p.t<=Date.now());
    // Use 24 recent observation points in the graph for legibility. The table
    // and export retain the full selected range.
    const visible=rows.slice(-24).map(p=>({...p,date:trendStamp(p.t).slice(0,16),expected:1,available:p.total===null||p.fresh===null?0:1,partial:p.total===null||p.fresh===null}));
    const def={title:'Freshness % · 60 นาที',keys:[['coverage','สด','#176a91'],['namedPct','สดและระบุ Bookmaker','#27764a']],pct:true};
    plot.innerHTML='<p>แสดงกราฟ '+visible.length+' จุดล่าสุดจาก '+rows.length+' จุดในช่วงที่เลือก · ไม่เติมชั่วโมงที่ขาด</p>'+qualityTrendSVG(visible,def)+table([['เวลาไทย','Match ทั้งหมด','พบราคา','สด 60 นาที','สดและระบุ Bookmaker','Fresh %'],...rows.map(p=>[trendStamp(p.t),p.total,p.recorded,p.fresh,p.named,p.coverage])]);
   };
   sport.onchange=draw;market.onchange=draw;hours.onchange=draw;draw();
   exportBtn.onclick=async()=>{exportBtn.disabled=true;try{const cutoff=Date.now()-Number(hours.value)*3600000,filtered={...doc,points:doc.points.filter(p=>{const at=exactTime(p.observedAt);return at!==null&&at>=cutoff&&at<=Date.now()})},X=await chartExcel();downloadChartFile(new Blob([X.workbook(monitoringSheets({...filtered,points:filtered.points},sport.value,market.value))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-hourly-monitoring.xlsx');status.textContent='ส่งออกรายงานแล้ว'}catch(e){status.textContent=e.message}finally{exportBtn.disabled=false}};
  }catch(e){status.textContent='ยังไม่มีรายงาน Monitoring ที่เผยแพร่ หรือโหลดไม่สำเร็จ · '+e.message}finally{btn.disabled=false}
 };
}
function qualityDimensionMarkup(reports){
 return '<section style="margin:14px 0;padding:12px;border:1px solid #b8c9bf;border-radius:10px"><h3>เปรียบเทียบ Coverage ตามแหล่งข้อมูล / ลีก / ประเทศ</h3><p>เลือกได้ 1–5 รายการ · Bookmaker/Provider เทียบกับคู่ทั้งหมดในชุดที่โหลดได้ ไม่ได้หมายความว่าทุกแหล่งต้องมีราคาทุกคู่ · ลีก/ประเทศใช้เฉพาะคู่ในกลุ่มนั้น</p><div style="display:flex;flex-wrap:wrap;gap:10px"><label>เปรียบเทียบ<select data-quality-dimension="type">'+Object.entries(qualityDimensions).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label><label>กีฬา<select data-quality-dimension="sport"><option value="all">รวมกีฬาที่เลือก</option>'+[...new Set(reports.map(r=>r.sport))].map(s=>'<option value="'+esc(s)+'">'+esc(s)+'</option>').join('')+'</select></label><label>ช่วง<select data-quality-dimension="period"><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option></select></label><label>รายการ (Ctrl / Shift)<select data-quality-dimension="items" multiple size="6" style="max-width:100%"></select></label></div><button type="button" data-quality-dimension="export">Export Excel เปรียบเทียบ (ทุกช่วง)</button><p data-quality-dimension="message" role="status"></p><div data-quality-dimension="plot"></div></section>';
}
function bindQualityTrends(root,reports){
 const q=k=>root.querySelector('[data-quality-trend="'+k+'"]'),period=q('period'),sport=q('sport'),plot=q('plot');
 if(!period||!sport||!plot)return;
 function draw(){
  const data=qualityPeriods(reports,period.value,sport.value),partial=data.filter(p=>p.partial).length;
  plot.innerHTML='<p>ช่วงที่เปรียบเทียบได้ '+data.filter(p=>p.available>0).length+' / '+data.length+' · ช่วงไม่ครบ '+partial+'</p>'+Object.entries(qualityTrendDefinitions).map(([key,def])=>'<h4>'+esc(def.title)+'</h4><div style="overflow-x:auto">'+qualityTrendSVG(data,key)+'</div>').join('');
 }
 period.onchange=draw;sport.onchange=draw;draw();
}
function providerEvidence(match,market='all',mode='presence'){
 const entries=mode==='complete'?match.completeProviders:match.providerMarkets;
 if(!Array.isArray(entries))return null;
 const names=new Set();for(const [key,providers] of entries)if(market==='all'||key===market)for(const name of providers)names.add(name);
 return names;
}
function overlapProviderItems(reports,sport,market,mode){
 const names=new Set();for(const r of reports)if(sport==='all'||r.sport===sport)for(const m of r.matches||[])for(const name of providerEvidence(m,market,mode)||[])if(name)names.add(name);
 return [...names].sort((a,b)=>a.localeCompare(b));
}
function providerOverlap(reports,{sport='all',market='all',mode='presence',a='',b=''}={}){
 if(!a||!b||a===b)throw Error('เลือก Provider 2 แหล่งที่แตกต่างกัน');
 if(!['presence','complete'].includes(mode)||(market!=='all'&&!Object.hasOwn(types,market))||(mode==='complete'&&market==='correctScore'))throw Error('ตลาดไม่รองรับเกณฑ์นี้');
 const totals={total:0,both:0,onlyA:0,onlyB:0,neither:0,exclusiveA:0,exclusiveB:0,otherOnly:0,unknownOnly:0,uncovered:0,unknown:0,unavailableScopes:0,comparableScopes:0},rows=[];
 for(const r of reports){
  if(sport!=='all'&&r.sport!==sport)continue;
  if(r.total===null||r.any===null){totals.unavailableScopes++;totals.unknown+=r.total??0;continue}
  totals.comparableScopes++;
  for(const m of r.matches){
   const names=providerEvidence(m,market,mode);if(names===null){totals.unknown++;continue}
   const hasA=names.has(a),hasB=names.has(b),named=[...names].filter(Boolean),bucket=hasA&&hasB?'both':hasA?'onlyA':hasB?'onlyB':'neither';
   const exclusiveA=hasA&&names.size===1,exclusiveB=hasB&&names.size===1;
   totals.total++;totals[bucket]++;if(exclusiveA)totals.exclusiveA++;if(exclusiveB)totals.exclusiveB++;
   if(bucket==='neither'){if(named.length)totals.otherOnly++;else if(names.has(''))totals.unknownOnly++;else totals.uncovered++}
   rows.push({sport:r.sport,date:r.date,id:m.id,a:m.a,b:m.b,country:m.country,league:m.league,status:m.fixtureStatus,bucket,providers:named.join(' / '),unknownProvider:names.has(''),exclusiveA,exclusiveB});
  }
 }
 const union=totals.onlyA+totals.onlyB+totals.both;
 return {totals:{...totals,union,coverageA:qualityPct(totals.onlyA+totals.both,totals.total),coverageB:qualityPct(totals.onlyB+totals.both,totals.total),unionPct:qualityPct(union,totals.total),overlapPct:qualityPct(totals.both,union),incrementA:qualityPct(totals.onlyA,totals.total),incrementB:qualityPct(totals.onlyB,totals.total)},rows};
}
const overlapLabels={both:'พบทั้งสอง',onlyA:'พบ A ไม่พบ B',onlyB:'พบ B ไม่พบ A',neither:'ไม่พบทั้งสอง'};
function overlapSummary(x){
 return [['Match-day ที่เทียบได้',x.total],['พบทั้งสอง',x.both],['พบ A ไม่พบ B',x.onlyA],['พบ B ไม่พบ A',x.onlyB],['ไม่พบทั้งสอง',x.neither],['เฉพาะ A ตามเกณฑ์',x.exclusiveA],['เฉพาะ B ตามเกณฑ์',x.exclusiveB],['พบเฉพาะแหล่งอื่น',x.otherOnly],['พบไม่ระบุ Provider เท่านั้น',x.unknownOnly],['ไม่พบจากทุกแหล่งตามเกณฑ์',x.uncovered],['Coverage A %',x.coverageA],['Coverage B %',x.coverageB],['Coverage A+B %',x.unionPct],['Overlap % ของ A∪B',x.overlapPct],['A เพิ่มจาก B (จุดเปอร์เซ็นต์)',x.incrementA],['B เพิ่มจาก A (จุดเปอร์เซ็นต์)',x.incrementB],['Match ที่ทราบแต่ประเมินไม่ได้',x.unknown],['ชุดที่โหลดไม่ได้',x.unavailableScopes],['ชุดที่เทียบได้',x.comparableScopes]];
}
function overlapSheets(result,opts){
 return [{name:'สรุป Provider',rows:[['รายการ','ค่า'],['กีฬา',opts.sport],['ตลาด',opts.market],['เกณฑ์',opts.mode],['Provider A',opts.a],['Provider B',opts.b],...overlapSummary(result.totals)]},{name:'Match Overlap',rows:[['กีฬา','วันแข่ง','Match ID','ฝ่าย A','ฝ่าย B','ประเทศ','ลีก','สถานะ','กลุ่ม','Provider','ไม่ระบุ Provider','เฉพาะ A','เฉพาะ B'],...result.rows.map(r=>[r.sport,r.date,r.id,r.a,r.b,r.country,r.league,r.status,overlapLabels[r.bucket],r.providers,r.unknownProvider?'ใช่':'ไม่',r.exclusiveA?'ใช่':'ไม่',r.exclusiveB?'ใช่':'ไม่'])]},{name:'นิยาม Overlap',rows:[['รายการ','ความหมาย'],['หน่วย','Match ID ต่อกีฬาและวันแข่ง; ไม่รวมชุดที่โหลดไม่ได้'],['Overlap','พบทั้ง A และ B / พบอย่างน้อยหนึ่งใน A/B'],['ส่วนเพิ่ม','เทียบเฉพาะอีกแหล่งที่เลือก ไม่ใช่ผลจากการเรียก API เพิ่ม'],['เฉพาะแหล่งเดียว','เฉพาะแหล่งตามเกณฑ์ที่เลือก; เกณฑ์ชุดราคาครบไม่รวมราคาไม่ครบหรือไม่ระบุ Provider'],['ข้อจำกัด','ตรวจเฉพาะคลังที่บันทึกไว้ ไม่ยืนยันว่าแหล่งต้นทางไม่มีราคา']]}];
}
function recoveryCandidates(reports,sport='all',market='all'){
 const rows=[];
 for(const r of reports){
  if(sport!=='all'&&r.sport!==sport)continue;
  for(const m of r.matches||[]){
   if(!m.active||m.any===null)continue;
   const names=providerEvidence(m,market,'presence'),complete=providerEvidence(m,market,'complete');if(!names||!complete)continue;
   let reason=!names.size?'ไม่พบราคา':market!=='correctScore'&&!complete.size?'ยังไม่มีชุดราคาครบ':null;
   if(!reason&&market==='all'&&m.currentAt===null)reason='ไม่พบราคาปัจจุบัน';
   if(reason)rows.push({...m,sport:r.sport,date:r.date,reason,priority:(m.fixtureStatus==='live'?0:2)+(reason==='ไม่พบราคา'?0:1)});
  }
 }
 return rows.sort((a,b)=>a.priority-b.priority||a.date.localeCompare(b.date)||a.sport.localeCompare(b.sport)||String(a.id).localeCompare(String(b.id)));
}
const recoveryLink=r=>'odds-history.html?sport='+encodeURIComponent(r.sport)+'&date='+encodeURIComponent(r.date)+'&id='+encodeURIComponent(r.id);
function recoverySheets(reports,sport,market){
 return [{name:'รายการตรวจเพิ่มเติม',rows:[['Priority','กีฬา','วันแข่ง','Match ID','ฝ่าย A','ฝ่าย B','ลีก','สถานะ','เหตุผล','ลิงก์'],...recoveryCandidates(reports,sport,market).map(r=>[r.priority,r.sport,r.date,r.id,r.a,r.b,r.league,r.fixtureStatus,r.reason,recoveryLink(r)])]},{name:'นิยาม',rows:[['รายการ','คำอธิบาย'],['ขอบเขต','เฉพาะ scheduled/live วันนี้จากคลังที่เปรียบเทียบได้'],['ลำดับ','Live ก่อน Scheduled; ไม่พบราคาก่อนชุดราคาไม่ครบ'],['ข้อจำกัด','ไม่เรียก API ไม่สรุปว่าต้นทางไม่มีราคา ไม่ประเมินความสดรายตลาด']]}];
}
// Historical source contribution, not a forecast of API yield. Every
// denominator is a comparable canonical match-day; unidentified providers
// cannot establish exclusive coverage.
function providerRanking(reports,{sport='all',market='all',mode='presence',baseline=''}={}){
 if(!['presence','complete'].includes(mode)||(market!=='all'&&!Object.hasOwn(types,market))||(mode==='complete'&&market==='correctScore'))throw Error('ตลาดไม่รองรับเกณฑ์นี้');
 const providers=new Map();let total=0,baselineCount=0,covered=0,unknown=0,unavailableScopes=0,comparableScopes=0;
 for(const r of reports){
  if(sport!=='all'&&sport!==r.sport)continue;
  if(r.total===null||r.any===null){unavailableScopes++;unknown+=r.total??0;continue}
  comparableScopes++;
  for(const m of r.matches||[]){
   const names=providerEvidence(m,market,mode);if(names===null){unknown++;continue}
   total++;const named=[...names].filter(Boolean),hasBase=names.has(baseline)&&!!baseline;
   if(named.length)covered++;if(hasBase)baselineCount++;
   for(const name of named){
    if(!providers.has(name))providers.set(name,{name,matches:0,exclusive:0,shared:0,unknownOverlap:0,added:0});
    const x=providers.get(name);x.matches++;
    if(names.size===1)x.exclusive++;
    if(named.length>1)x.shared++;
    if(names.has(''))x.unknownOverlap++;
    if(baseline&&name!==baseline&&!hasBase)x.added++;
   }
  }
 }
 const rows=[...providers.values()].map(x=>({...x,coverage:qualityPct(x.matches,total),added:baseline?x.added:null,addedPct:baseline?qualityPct(x.added,total):null,combined:baseline?baselineCount+x.added:null,combinedPct:baseline?qualityPct(baselineCount+x.added,total):null}));
 rows.sort((a,b)=>(baseline?(b.added??0)-(a.added??0):0)||b.matches-a.matches||a.name.localeCompare(b.name));
 return {total,baseline,baselineCount:baseline?baselineCount:null,covered,unknown,unavailableScopes,comparableScopes,rows};
}
function providerOverlapPeriods(reports,opts,period='day'){
 if(!['day','week','month'].includes(period))throw Error('ช่วงเวลาไม่ถูกต้อง');
 const groups=new Map();
 for(const r of reports){
  if(opts.sport&&opts.sport!=='all'&&r.sport!==opts.sport)continue;
  const date=qualityPeriodKey(r.date,period);if(!groups.has(date))groups.set(date,[]);groups.get(date).push(r);
 }
 return [...groups].sort(([a],[b])=>a.localeCompare(b)).map(([date,rs])=>{
  const x=providerOverlap(rs,opts).totals;
  return {date,...x,expected:rs.length,available:x.comparableScopes,partial:x.comparableScopes<rs.length||x.unknown>0,
   both:x.total?x.both:null,onlyA:x.total?x.onlyA:null,onlyB:x.total?x.onlyB:null};
 });
}
const overlapTrendDefs={
 coverage:{title:'Coverage A / B / รวม (%)',keys:[['coverageA','A','#176a91'],['coverageB','B','#27764a'],['unionPct','A+B','#8754a2']],pct:true},
 overlap:{title:'Overlap และส่วนเพิ่ม (%) / จุดเปอร์เซ็นต์',keys:[['overlapPct','Overlap ของ A∪B','#176a91'],['incrementA','A เพิ่มจาก B','#27764a'],['incrementB','B เพิ่มจาก A','#bd4545']],pct:true},
 counts:{title:'จำนวน Match-day ที่พบ',keys:[['both','ทั้งสอง','#176a91'],['onlyA','A ไม่พบ B','#27764a'],['onlyB','B ไม่พบ A','#bd4545']],pct:false}
};
function providerStrategySheets(reports,opts){
 const rank=providerRanking(reports,{...opts,baseline:opts.a});
 const out=[{name:'อันดับ Provider',rows:[['อันดับ','Provider','Match-day ที่พบ','Coverage %','เฉพาะแหล่งตามเกณฑ์','ร่วมกับแหล่งระบุชื่ออื่น','ร่วมกับราคาไม่ระบุ Provider','เพิ่มจาก A','เพิ่มจาก A (จุดเปอร์เซ็นต์)','รวมกับ A','Coverage รวมกับ A %'],...rank.rows.map((x,i)=>[i+1,x.name,x.matches,x.coverage,x.exclusive,x.shared,x.unknownOverlap,x.added,x.addedPct,x.combined,x.combinedPct])]},{name:'เงื่อนไขจัดอันดับ',rows:[['รายการ','ค่า'],['กีฬา',opts.sport],['ตลาด',opts.market],['เกณฑ์',opts.mode],['ฐาน A',opts.a],['จำนวนที่เทียบได้',rank.total],['จำนวนพบ A',rank.baselineCount],['พบอย่างน้อยหนึ่งแหล่งที่ระบุชื่อ',rank.covered],['Match ทราบแต่เทียบไม่ได้',rank.unknown],['ชุดโหลดไม่ได้',rank.unavailableScopes],['นิยาม','อันดับเรียงตามจำนวนเพิ่มจาก A แล้วจำนวนคู่ที่พบ; ไม่ใช่คาดการณ์ผลหรือการจัดสรรโควตาจริง'],['หน่วย','Match-day ไม่ใช่จำนวน Match ตลอดช่วงแบบไม่ซ้ำ'],['เกณฑ์เฉพาะแหล่ง','เฉพาะตามหลักฐานและเกณฑ์ที่เลือก; ไม่ยืนยันว่าต้นทางอื่นไม่มีราคา']]}];
 if(!opts.a||!opts.b||opts.a===opts.b)return out;
 for(const [period,label] of [['day','วัน'],['week','สัปดาห์'],['month','เดือน']]){
  const points=providerOverlapPeriods(reports,opts,period);
  out.push({name:'Overlap ราย'+label,rows:[['เริ่มช่วง','ชุดที่เลือก','ชุดเทียบได้','Match-day','ทั้งสอง','A ไม่พบ B','B ไม่พบ A','Coverage A %','Coverage B %','Coverage รวม %','Overlap %','A เพิ่ม (จุดเปอร์เซ็นต์)','B เพิ่ม (จุดเปอร์เซ็นต์)','Match ทราบแต่เทียบไม่ได้'],...points.map(p=>[p.date,p.expected,p.available,p.available?p.total:null,p.both,p.onlyA,p.onlyB,p.coverageA,p.coverageB,p.unionPct,p.overlapPct,p.incrementA,p.incrementB,p.unknown].map(v=>v??''))]});
  for(const [kind,def] of Object.entries(overlapTrendDefs)){
   if(!points.some(p=>def.keys.some(([key])=>Number.isFinite(p[key]))))continue;
   const rows=[def.keys.flatMap(([,name])=>['เริ่มช่วง',name])];
   for(const p of points)rows.push(def.keys.flatMap(([key])=>[{value:Date.parse(p.date+'T00:00:00Z')/86400000+25569,style:8},Number.isFinite(p[key])?{value:p[key],style:def.pct?3:0}:'']));
   out.push({name:'กราฟ '+kind+' '+label,rows,filter:false,chart:{title:def.title+' · '+opts.a+' / '+opts.b+' · '+label,yTitle:def.pct?'% / จุดเปอร์เซ็นต์':'Match-day',series:def.keys.map(([,name],i)=>({name,xCol:i*2,yCol:i*2+1,count:points.length}))}});
  }
 }
 return out;
}
function providerStrategyHTML(reports,opts,period){
 const rank=providerRanking(reports,{...opts,baseline:opts.a}),fmt=v=>v===null?'—':v.toFixed(2)+'%',table=(heads,rows)=>'<div style="overflow:auto;max-height:400px"><table><thead><tr>'+heads.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const alternate=rank.rows.find(r=>r.name!==opts.a&&r.added>0);
 let html='<h4>จัดอันดับ Provider ตามหลักฐาน</h4><p>ฐาน '+esc(opts.a||'ยังไม่เลือก')+' · เทียบได้ '+rank.total+' Match-day · ชุดโหลดไม่ได้ '+rank.unavailableScopes+'</p>'+table(['Provider','พบ','Coverage','เฉพาะตามเกณฑ์','เพิ่มจาก A','เพิ่ม (จุดเปอร์เซ็นต์)','Coverage รวม A'],rank.rows.map(r=>[r.name,r.matches,fmt(r.coverage),r.exclusive,r.added,r.addedPct===null?'—':r.addedPct.toFixed(2),fmt(r.combinedPct)]));
 html+='<p>'+(alternate?'แหล่งที่ควรตรวจเปรียบเทียบเพิ่มเติมจากข้อมูลย้อนหลัง: '+esc(alternate.name)+' · พบเพิ่มจาก A '+alternate.added+' Match-day':'ยังไม่พบแหล่งที่เพิ่ม Coverage จาก A ตามเกณฑ์ที่เลือก')+' · ไม่ใช่คำสั่งเรียก API หรือรับประกันผลในอนาคต</p>';
 if(opts.a&&opts.b&&opts.a!==opts.b){
  const points=providerOverlapPeriods(reports,opts,period);
  html+=Object.values(overlapTrendDefs).map(def=>'<h4>'+esc(def.title)+'</h4><div style="overflow-x:auto">'+qualityTrendSVG(points,def)+'</div>').join('');
 }
 return html;
}
function overlapMarkup(reports){
 const sports='<option value="all">รวมกีฬาที่เลือก</option>'+[...new Set(reports.map(r=>r.sport))].map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join(''),markets='<option value="all">ทุกตลาด</option>'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('');
 return '<section style="margin:14px 0;padding:12px;border:1px solid #b8c9bf;border-radius:10px"><h3>Provider Overlap / Incremental Coverage</h3><p>นับคู่ไม่ซ้ำต่อกีฬาและวัน · เปรียบเทียบการพบราคาหรือชุดราคาครบ · ไม่ใช่ผลจากการเรียก API เพิ่ม</p><div style="display:flex;gap:12px;flex-wrap:wrap"><label>กีฬา <select data-overlap="sport">'+sports+'</select></label><label>ตลาด <select data-overlap="market">'+markets+'</select></label><label>เกณฑ์ <select data-overlap="mode"><option value="presence">พบราคา</option><option value="complete">ชุดราคาครบ</option></select></label><label>Provider A <select data-overlap="a"></select></label><label>Provider B <select data-overlap="b"></select></label></div><button type="button" data-overlap="export">Export Overlap Excel</button><label>ช่วงกราฟ <select data-overlap="period"><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option></select></label> <button type="button" data-overlap="strategyExport">Export อันดับ + กราฟ Excel</button><div data-overlap="strategy"></div><p data-overlap="status" role="status"></p><div data-overlap="result"></div><h3>Match ที่ควรตรวจเพิ่มเติม (Read-only)</h3><p>ใช้กีฬาและตลาดจากตัวกรอง · Live ก่อน Scheduled · ไม่สั่งดึงราคา</p><button type="button" data-overlap="queueExport">Export รายการตรวจ Excel</button><div data-overlap="queue"></div></section>';
}
function bindOverlap(root,reports){
 const q=k=>root.querySelector('[data-overlap="'+k+'"]'),sport=q('sport'),market=q('market'),mode=q('mode'),a=q('a'),b=q('b'),result=q('result'),status=q('status'),button=q('export'),queue=q('queue'),queueExport=q('queueExport'),period=q('period'),strategy=q('strategy'),strategyExport=q('strategyExport');
 if(!period||!strategy||!strategyExport||!sport||!market||!mode||!a||!b||!result||!status||!button||!queue||!queueExport)return;
 let latest=null;
 const opts=()=>({sport:sport.value,market:market.value,mode:mode.value,a:a.value,b:b.value});
 function draw(){
  latest=null;button.disabled=true;result.innerHTML='';strategy.innerHTML='';strategyExport.disabled=true;
  try{strategy.innerHTML=providerStrategyHTML(reports,opts(),period.value);strategyExport.disabled=false}catch(e){strategy.textContent=e.message}
  const recovery=recoveryCandidates(reports,sport.value,market.value);
  queue.innerHTML='<p>'+recovery.length+' คู่ · แสดงสูงสุด 100 คู่แรก</p><div style="overflow:auto;max-height:320px"><table><thead><tr><th>กีฬา / วัน</th><th>Match</th><th>สถานะ</th><th>เหตุผล</th></tr></thead><tbody>'+recovery.slice(0,100).map(r=>'<tr><td>'+esc(r.sport+' · '+r.date)+'</td><td><a href="'+esc(recoveryLink(r))+'">'+esc(r.a+' – '+r.b)+'</a></td><td>'+esc(r.fixtureStatus)+'</td><td>'+esc(r.reason)+'</td></tr>').join('')+'</tbody></table></div>';
  queueExport.disabled=!recovery.length;
  try{latest=providerOverlap(reports,opts());status.textContent='เปรียบเทียบเฉพาะชุดที่มีหลักฐาน · ไม่รวมชุดโหลดไม่ได้';result.innerHTML='<div style="overflow:auto"><table><thead><tr><th>รายการ</th><th>ค่า</th></tr></thead><tbody>'+overlapSummary(latest.totals).map(([k,v])=>'<tr><td>'+esc(k)+'</td><td><b>'+esc(v===null?'—':k.includes('%')||k.includes('เปอร์เซ็นต์')?Number(v).toFixed(2):v)+'</b></td></tr>').join('')+'</tbody></table></div>';button.disabled=false}catch(e){status.textContent=e.message}
 }
 function refill(){const names=overlapProviderItems(reports,sport.value,market.value,mode.value),oldA=a.value,oldB=b.value;a.innerHTML=b.innerHTML='<option value="">เลือก Provider</option>'+names.map(n=>'<option value="'+esc(n)+'">'+esc(n)+'</option>').join('');a.value=names.includes(oldA)?oldA:names[0]||'';b.value=names.includes(oldB)&&oldB!==a.value?oldB:names.find(n=>n!==a.value)||'';draw()}
 for(const field of [sport,market,mode])field.onchange=refill;a.onchange=b.onchange=period.onchange=draw;
 async function download(sheets,name,btn){btn.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook(sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),name);status.textContent='ส่งออกไฟล์แล้ว'}catch(e){status.textContent=e.message||'ส่งออกไม่สำเร็จ'}finally{btn.disabled=false}}
 button.onclick=()=>{if(latest)download(overlapSheets(latest,opts()),'rallybook-provider-overlap.xlsx',button)};
 strategyExport.onclick=()=>download(providerStrategySheets(reports,opts()),'rallybook-provider-strategy.xlsx',strategyExport);
 queueExport.onclick=()=>download(recoverySheets(reports,sport.value,market.value),'rallybook-recovery-review.xlsx',queueExport);
 refill();
}
function renderQuality(root,reports){
 const sheets=qualitySheets(reports),table=rows=>'<div style="overflow:auto;max-height:480px"><table><thead><tr>'+rows[0].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1,501).map(row=>'<tr>'+row.map(v=>'<td>'+esc(v===''?'—':v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'+(rows.length>501?'<p>แสดง 500 รายการแรกจาก '+(rows.length-1)+' รายการ · ส่งออก Excel เพื่อดูทั้งหมด</p>':'');
 root.innerHTML='<h3>Data Quality Dashboard</h3><p>ตรวจเทียบคลังราคากับรายการแข่งที่บันทึกไว้ · ช่องว่าง = ไม่ทราบ/ไม่ใช้เกณฑ์ · ไม่ใช่สถิติความครอบคลุมทั่วโลก · ตรวจราคาปัจจุบันเฉพาะคู่รอแข่ง/Live วันนี้</p><button type="button" data-quality-export>Export รายงานคุณภาพ Excel</button><span data-quality-status role="status"></span><section style="margin:14px 0;padding:12px;border:1px solid #b8c9bf;border-radius:10px"><h3>กราฟแนวโน้มคุณภาพข้อมูล</h3><label>ช่วงสรุป <select data-quality-trend="period"><option value="day">รายวัน</option><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option></select></label> <label>กีฬา <select data-quality-trend="sport"><option value="all">รวมกีฬาที่เลือก</option>'+[...new Set(reports.map(r=>r.sport))].map(s=>'<option value="'+esc(s)+'">'+esc(s)+'</option>').join('')+'</select></label><div data-quality-trend="plot"></div><p>ไฟล์ Excel เพิ่มตารางแนวโน้มทุกกีฬาและกราฟรวมตามช่วงที่โหลด</p></section>'+qualityDimensionMarkup(reports)+overlapMarkup(reports)+sheets.map((sh,i)=>'<details '+(i===0||sh.name==='สรุปรายกีฬา'?'open':'')+'><summary>'+esc(sh.name)+' ('+(sh.rows.length-1)+')</summary>'+table(sh.rows)+'</details>').join('');
 bindQualityTrends(root,reports);bindQualityDimensions(root,reports);bindOverlap(root,reports);
 const btn=root.querySelector('[data-quality-export]'),status=root.querySelector('[data-quality-status]');
 btn.onclick=async()=>{btn.disabled=true;try{const X=await chartExcel();downloadChartFile(new Blob([X.workbook([...sheets,...qualityTrendSheets(reports)])],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-data-quality.xlsx');status.textContent='ส่งออกรายงานแล้ว'}catch(e){status.textContent=e.message}finally{btn.disabled=false}};
}
function mountMultiArchive(root,get,defaultSport,defaultDate){
 if(!root)return;
 root.innerHTML='<h2>Batch Export · หลายวัน / หลายกีฬา</h2><p>เลือกช่วงวันแข่งจากคลังราคาที่บันทึกไว้ ไม่เรียก API ผู้ให้บริการราคาเพิ่ม</p><div style="display:flex;flex-wrap:wrap;gap:12px;align-items:end"><label>กีฬา<select data-archive="sports" multiple size="5">'+archiveSports.map(s=>'<option value="'+s+'" '+(s===defaultSport?'selected':'')+'>'+s+'</option>').join('')+'</select></label><label>วันเริ่ม<input type="date" data-archive="start" value="'+esc(defaultDate)+'"></label><label>วันสิ้นสุด<input type="date" data-archive="end" value="'+esc(defaultDate)+'"></label><button type="button" data-archive="load">โหลดคลังราคา</button></div><p data-archive="status" role="status"></p><div data-archive="report"></div><div data-archive="quality"></div><div data-archive="batch"></div>';
 const q=k=>root.querySelector('[data-archive="'+k+'"]');let version=0;
 const invalidate=()=>{version++;q('load').disabled=false;q('status').textContent='เงื่อนไขเปลี่ยน กรุณาโหลดคลังใหม่';q('report').innerHTML='';q('quality').innerHTML='';q('batch').innerHTML=''};
 for(const k of ['sports','start','end'])q(k).onchange=invalidate;
 q('load').onclick=async()=>{
  const run=++version,active=()=>run===version,btn=q('load');btn.disabled=true;q('batch').innerHTML='';q('report').innerHTML='';q('quality').innerHTML='';
  try{
   const plan=archivePlan([...q('sports').selectedOptions].map(o=>o.value),q('start').value,q('end').value);
   q('status').textContent='กำลังโหลด 0 / '+plan.length;
   const result=await loadArchives(get,plan,(n,total)=>{if(active())q('status').textContent='กำลังโหลด '+n+' / '+total},active);
   if(!active()||!result)return;
   q('report').innerHTML='<details open><summary>สถานะคลังราคาแต่ละวันและกีฬา</summary><div style="overflow:auto"><table><thead><tr><th>กีฬา</th><th>วันแข่ง</th><th>สถานะ</th><th>รายการดิบ</th><th>รายละเอียด</th></tr></thead><tbody>'+result.report.map(r=>'<tr>'+[r.sport,r.date,r.status,r.count,r.message].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
   q('status').textContent='โหลดสำเร็จ '+result.report.filter(r=>r.status==='loaded').length+' / '+plan.length+' ชุด · '+result.records.length+' รายการดิบ · ชุดที่ไม่มีข้อมูลหรือโหลดไม่ได้จะระบุในรายงาน';
   mountBatch(q('batch'),result.records,'multi',q('start').value+'_'+q('end').value,'',result.report);
   const quality=q('quality');quality.innerHTML='<h3>ตรวจสอบคุณภาพข้อมูล</h3><label>เกณฑ์อายุราคา (นาที) <select data-quality-minutes><option>60</option><option>90</option><option>120</option></select></label> <label>แจ้งราคาเปลี่ยนแรง ≥ <select data-quality-movement><option>10</option><option selected>20</option><option>30</option><option>50</option></select>%</label> <button type="button" data-quality-run>ตรวจคุณภาพคลังราคา</button><p data-quality-progress role="status"></p><div data-quality-result></div>';
   const check=quality.querySelector('[data-quality-run]'),prog=quality.querySelector('[data-quality-progress]'),output=quality.querySelector('[data-quality-result]');
   check.onclick=async()=>{check.disabled=true;output.innerHTML='';prog.textContent='กำลังตรวจรายการแข่ง…';try{
    const report=await auditArchives(get,result,(n,total)=>{if(active())prog.textContent='ตรวจ '+n+' / '+total},active,Date.now(),Number(quality.querySelector('[data-quality-minutes]').value),Number(quality.querySelector('[data-quality-movement]').value));
    if(!active()||!report)return;renderQuality(output,report);prog.textContent='ตรวจแล้ว '+report.length+' ชุด';
   }catch(e){if(active())prog.textContent=e.message||'ตรวจไม่สำเร็จ'}finally{if(active())check.disabled=false}};
  }catch(e){if(active())q('status').textContent=e.message||'โหลดไม่สำเร็จ'}finally{if(active())btn.disabled=false}
 };
}
function mountBatch(root,records,sport,date,initialId='',archiveReport=null){
 if(!root)return;
 const ids=new Map(),books=new Set();
 for(const r of records){if(r.matchId&&!ids.has(r.matchId))ids.set(r.matchId,(archiveReport?r.archiveDate+' · '+r.sport+' · ':'')+(r.a||'')+' – '+(r.b||''));if(r.bookmaker&&r.bookmaker!=='ไม่ระบุ Bookmaker')books.add(r.bookmaker)}
 const options=(items,selected)=>items.map(([v,label])=>'<option value="'+esc(v)+'" '+(selected(v)?'selected':'')+'>'+esc(label)+'</option>').join('');
 root.innerHTML='<h2>Batch Export · หลายคู่ / หลายตลาด</h2><p>'+(archiveReport?'ส่งออกจากชุดคลังหลายวันและหลายกีฬาที่โหลดด้านบน':'ส่งออกจากคลังราคาของกีฬาและวันแข่งด้านบนเท่านั้น')+' · เลือกหลายรายการด้วย Ctrl / Shift หรือปุ่มเลือกทั้งหมด · ภาพรวมใช้ทุก Bookmaker เสมอ</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px">'+
 '<div><label>คู่แข่งขัน<select data-batch="matches" multiple size="8" style="width:100%">'+options([...ids],v=>v===initialId)+'</select></label><button type="button" data-batch="matches-all">เลือกทั้งหมด</button> <button type="button" data-batch="matches-none">ล้าง</button></div>'+
 '<div><label>ตลาดราคา<select data-batch="markets" multiple size="8" style="width:100%">'+options(Object.entries(types),()=>true)+'</select></label><button type="button" data-batch="markets-all">เลือกทั้งหมด</button> <button type="button" data-batch="markets-none">ล้าง</button></div>'+
 '<div><label>Bookmaker (กราฟแยก)<select data-batch="books" multiple size="8" style="width:100%">'+options([...books].sort().map(v=>[v,v]),()=>true)+'</select></label><button type="button" data-batch="books-all">เลือกทั้งหมด</button> <button type="button" data-batch="books-none">ล้าง</button></div>'+
 '<div><label>ประเภทข้อมูล<select data-batch="kind"><option value="bookmaker">แยก Bookmaker</option><option value="overview">ภาพรวมทุก Bookmaker</option><option value="both">ทั้งสองแบบ</option></select></label><label>แกนเวลา<select data-batch="basis"><option value="observed">เวลาตรวจพบราคา</option><option value="quoted">เวลาราคาต้นทางที่ยืนยัน</option></select></label><label>ช่วงเวลา<select data-batch="window">'+timeWindowOptions()+'</select></label>'+customWindowFields('data-batch')+'</div></div>'+
 '<div style="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0"><button type="button" data-batch="csv">Batch CSV</button><button type="button" data-batch="xlsx">Batch Excel · ข้อมูล</button><button type="button" data-batch="charts">Batch Excel · พร้อมกราฟ</button></div><p data-batch="status" role="status"></p><p style="font-size:12px">สูงสุด 500 คู่ / 100,000 จุด / 150 Sheet กราฟต่อไฟล์ · ไม่มีการตัดข้อมูลเงียบ ๆ · ช่วงย้อนหลังอ้างอิงจุดล่าสุดของแต่ละตลาด</p>';
 const q=k=>root.querySelector('[data-batch="'+k+'"]'),range=rangeInputs(q,{}),selected=k=>[...q(k).selectedOptions].map(o=>o.value);
 for(const k of ['matches','markets','books'])for(const op of ['all','none'])q(k+'-'+op).onclick=()=>{for(const o of q(k).options)o.selected=op==='all';status()};
 const status=()=>{q('status').textContent='เลือก '+selected('matches').length+' คู่ · '+selected('markets').length+' ตลาด · '+selected('books').length+' Bookmaker';q('books').disabled=q('kind').value==='overview'};
 for(const k of ['matches','markets','books','kind'])q(k).onchange=status;
 range.bind(()=>range.read());range.read();status();
 for(const format of ['csv','xlsx','charts']){
  const btn=q(format);btn.disabled=!ids.size;btn.onclick=async()=>{
   btn.disabled=true;q('status').textContent='กำลังสร้างไฟล์…';
   try{
    const opts={ids:selected('matches'),markets:selected('markets'),books:selected('books'),kind:q('kind').value,basis:q('basis').value,settings:range.read(),sport,date};
    const result=archiveReport?multiBatchExport(records,opts,format==='charts',archiveReport):batchExport(records,opts,format==='charts');
    const name='rallybook-batch-'+sport+'-'+date+(format==='charts'?'-charts':'');
    let blob;
    if(format==='csv')blob=new Blob([chartExportCSV(result.rows,result.headers||chartExportHead)],{type:'text/csv;charset=utf-8'});
    else{const X=await chartExcel();blob=new Blob([X.workbook(result.sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})}
    downloadChartFile(blob,name+(format==='csv'?'.csv':'.xlsx'));q('status').textContent='ส่งออก '+result.rows.length+' จุด · '+(result.chartCount??result.sheets.length-3)+' Sheet กราฟ';
   }catch(e){q('status').textContent=e.message||'ส่งออกไม่สำเร็จ'}finally{btn.disabled=false}
  };
 }
}
function chartImageSVG(series,domain,context={}){
 const valid=series.filter(s=>s.points.some(p=>!p.conflict&&Number.isFinite(p.price)&&Number.isFinite(p.t)));
 if(!valid.length)throw Error('ไม่มีจุดราคาที่เห็นให้ส่งออก');
 const groups=context.kind==='overview'?[['ภาพรวม',valid]]:[...new Set(valid.map(s=>s.selection))].map(o=>['กราฟ '+o,valid.filter(s=>s.selection===o)]);
 const w=1000;let y=104,body='';
 const title=[types[context.market]||context.market||'กราฟราคา',context.period,context.unit,context.mode==='moving'?'เส้นเปลี่ยนตามชั่วโมง':context.line].filter(Boolean).join(' · ');
 const text=(x,yy,str,size=14,color='#163e35')=>'<text x="'+x+'" y="'+yy+'" font-size="'+size+'" fill="'+color+'">'+esc(str)+'</text>';
 body+=text(24,28,'Rallybook · '+title,19)+text(24,51,[context.a,context.b].filter(Boolean).join(' – ')||context.id||'',15)+text(24,73,(context.basis==='quoted'?'เวลาราคาต้นทาง':'เวลาตรวจพบราคา')+' · '+(domain?trendStamp(domain[0])+' – '+trendStamp(domain[1]):'')+' (UTC+7)',14);
 for(const [label,ss] of groups){
  body+=text(24,y,label,17);y+=12;
  const inner=trendSVG(ss,context.kind==='overview',domain).replace(/^<svg [^>]+>/,'<svg x="24" y="'+y+'" width="952" height="414" viewBox="0 0 760 330" style="font-size:12px;color:#163e35">');
  body+=inner;y+=430;
  for(const [i,line] of ss.entries()){body+=text(30,y,'● '+seriesLabel(line),13,trendColor(line,i));y+=19}
  y+=22;
 }
 if(y>10000)throw Error('กราฟยาวเกินไป กรุณาซ่อนบางเส้นหรือเลือกตลาดย่อยก่อนส่งออก');
 return {width:w,height:y,svg:'<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+y+'" viewBox="0 0 '+w+' '+y+'" font-family="Tahoma, Arial, sans-serif"><rect width="100%" height="100%" fill="white"/>'+body+'</svg>'};
}
function downloadChartFile(blob,name){
 const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
let chartExcelPromise;
function chartExcel(){
 if(window.RallybookExcel?.workbook)return Promise.resolve(window.RallybookExcel);
 if(!chartExcelPromise)chartExcelPromise=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/api/data/excel-export.js';
  script.onload=()=>window.RallybookExcel?.workbook?resolve(window.RallybookExcel):reject(Error('ไม่พบโมดูล Excel'));
  script.onerror=()=>reject(Error('โหลดโมดูล Excel ไม่สำเร็จ'));document.head.appendChild(script);
 }).catch(e=>{chartExcelPromise=null;throw e});
 return chartExcelPromise;
}
async function chartPNG(image){
 const url=URL.createObjectURL(new Blob([image.svg],{type:'image/svg+xml;charset=utf-8'}));
 try{
  const img=new Image();await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('แปลงภาพกราฟไม่สำเร็จ'));img.src=url});
  const canvas=document.createElement('canvas'),scale=image.height>5000?1:2;canvas.width=image.width*scale;canvas.height=image.height*scale;
  const ctx=canvas.getContext('2d');if(!ctx)throw Error('เบราว์เซอร์ไม่รองรับการส่งออก PNG');
  ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);
  return await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error('สร้าง PNG ไม่สำเร็จ')),'image/png'));
 }finally{URL.revokeObjectURL(url)}
}
function viewportMarkup(series,initial){
 return '<div data-chart-viewport><div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:8px 0"><label>Zoom <select data-vp="zoom">'+[1,2,4,8,16].map(z=>'<option value="'+z+'">'+z+'×</option>').join('')+'</select></label><button type="button" data-vp="prev">← ก่อนหน้า</button><label>เลื่อนเวลา <input data-vp="position" type="range" min="0" max="100" step="1" value="100" disabled></label><button type="button" data-vp="next">ถัดไป →</button><button type="button" data-vp="reset">คืนค่ากราฟ</button><span data-vp="status" aria-live="polite"></span></div><details><summary>เปิด / ปิดเส้นกราฟ</summary><div style="display:flex;flex-wrap:wrap;gap:8px">'+series.map((s,i)=>'<label style="color:'+trendColor(s,i)+'"><input type="checkbox" data-vp-series="'+esc(s.key)+'" checked> '+esc(seriesLabel(s))+'</label>').join('')+'</div></details><div style="display:flex;flex-wrap:wrap;gap:8px;margin:8px 0"><label>ส่งออกข้อมูล<select data-vp="export-scope"><option value="view">เฉพาะจุดที่เห็นบนกราฟ</option><option value="filtered">ทั้งหมดตามตัวกรองก่อน Zoom</option></select></label><button type="button" data-vp="csv">Export CSV</button><button type="button" data-vp="xlsx">Export Excel</button><button type="button" data-vp="png">Export PNG (กราฟที่เห็น)</button><span data-vp="export-status" role="status"></span></div><p style="font-size:12px">Zoom และการซ่อนเส้นมีผลเฉพาะกราฟ ไม่เปลี่ยนตารางสถิติหรือค่าเฉลี่ย Bookmaker</p><div data-vp="plot">'+initial+'</div></div>';
}
function bindViewport(root,series,draw,reference=null,context={}){
 const host=root?.querySelector?.('[data-chart-viewport]');if(!host)return;
 const q=k=>host.querySelector('[data-vp="'+k+'"]'),zoom=q('zoom'),position=q('position'),prev=q('prev'),next=q('next'),reset=q('reset'),status=q('status'),plot=q('plot');
 if(!zoom||!position||!prev||!next||!reset||!status||!plot)return;
 const checks=[...host.querySelectorAll('[data-vp-series]')],full=reference||chartDomain(series);
 const movable=!!full&&full[1]>full[0];zoom.value='1';position.value='100';zoom.disabled=!movable;
 let current;
 function render(){
  const model=current=viewportModel(series,zoom.value,position.value,checks.filter(c=>!c.checked).map(c=>c.getAttribute('data-vp-series')),full);
  const canPan=movable&&model.zoom>1;position.disabled=!canPan;prev.disabled=!canPan||model.position===0;next.disabled=!canPan||model.position===100;
  status.textContent=model.domain?'เวลาไทย '+trendStamp(model.domain[0])+' – '+trendStamp(model.domain[1]):'ไม่มีข้อมูลเวลา';
  plot.innerHTML=draw(model.series,model.domain);
 }
 zoom.onchange=render;position.oninput=render;for(const c of checks)c.onchange=render;
 prev.onclick=()=>{position.value=String(Math.max(0,Number(position.value)-25));render()};
 next.onclick=()=>{position.value=String(Math.min(100,Number(position.value)+25));render()};
 reset.onclick=()=>{zoom.value='1';position.value='100';for(const c of checks)c.checked=true;render()};
 const scope=q('export-scope'),exportStatus=q('export-status');
 for(const format of ['csv','xlsx','png']){
  const btn=q(format);if(!btn)continue;
  btn.onclick=async()=>{
   btn.disabled=true;if(exportStatus)exportStatus.textContent='กำลังสร้างไฟล์…';
   try{
    const all=format!=='png'&&scope?.value==='filtered',ss=all?series:current.series,d=all?full:current.domain;
    const rows=chartExportRows(ss,context);if(!rows.length)throw Error('ไม่มีจุดราคาตามขอบเขตที่เลือก');
    const safe=v=>String(v||'').replace(/[^a-zA-Z0-9_-]/g,'_').slice(0,80),name=['rallybook',safe(context.id)||'match',safe(context.market)||'odds',context.kind==='overview'?'overview':'bookmaker',all?'filtered':'view'].join('-');
    let blob;
    if(format==='csv')blob=new Blob([chartExportCSV(rows)],{type:'text/csv;charset=utf-8'});
    else if(format==='xlsx'){const X=await chartExcel();blob=new Blob([X.workbook(chartWorkbookSheets(rows,context,all?'filtered':'view',d,ss))],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})}
    else blob=await chartPNG(chartImageSVG(ss,d,context));
    downloadChartFile(blob,name+'.'+format);if(exportStatus)exportStatus.textContent='ส่งออก '+rows.length+' จุด';
   }catch(e){if(exportStatus)exportStatus.textContent=e.message||'ส่งออกไม่สำเร็จ'}finally{btn.disabled=false}
  };
 }
 render();
}
function overviewPlot(series,domain=null){
 return trendSVG(series,true,domain)+'<div style="display:flex;flex-wrap:wrap;gap:10px">'+series.map((s,i)=>'<span style="color:'+trendColor(s,i)+'">● '+esc(seriesLabel(s))+'</span>').join('')+'</div>';
}
function bindOverviewViewport(root,rows,market,g,basis,mode,settings,bucketMinutes=60){
 const series=colorSeries(windowOverview(overviewSeries(rows,market,g,basis,mode,bucketMinutes),settings).series);
 bindViewport(root,series,overviewPlot,null,{...exportContext(rows,market,g,basis,'overview',mode),...(bucketMinutes!==60?{basis:basis+' · bucket '+bucketMinutes+' min'}:{})});
}
function overviewHTML(rows,market,g,basis,mode,hours='all',bucketMinutes=60){
 const bucketLabel=bucketMinutes===60?'ชั่วโมง':bucketMinutes+' นาที',model=windowOverview(overviewSeries(rows,market,g,basis,mode,bucketMinutes),hours),moving=mode==='moving'&&hasLineMarket(market,g),series=colorSeries(model.series);
 return '<h4>กราฟภาพรวม · '+esc(moving?'เส้นที่มีข้อมูลมากที่สุดในช่วง '+bucketLabel:'เส้นที่เลือก '+(g.line||''))+'</h4><p style="font-size:13px">ราคาเฉลี่ยเลขคณิตจาก Bookmaker ที่ระบุชื่อได้ ให้น้ำหนักเท่ากัน · ใช้ชุดราคาครบล่าสุดต่อรายในแต่ละช่วง '+esc(bucketLabel)+' · ไม่ใช้ตัวกรอง Bookmaker · ไม่เติมข้อมูลที่ขาด'+esc(windowNote(model.bounds))+(moving?' · เลือกเส้นที่มี Bookmaker พร้อมราคาครบมากที่สุด; หากเท่ากันเลือกเส้นตัวเลขต่ำกว่า ไม่ใช่เส้นหลักที่ต้นทางยืนยัน':'')+'</p>'+viewportMarkup(series,overviewPlot(series))+(moving?'<p>ไม่สรุปการเปลี่ยนแปลงราคาเมื่อเส้นต่อรองอาจเปลี่ยน ให้เลือกเส้นคงที่เพื่อเปรียบเทียบ</p>':'<details open><summary>สรุปราคาเฉลี่ยในช่วงที่เลือก</summary><div style="overflow:auto">'+statsTable(series.filter(s=>s.axis!=='line'),'ตัวเลือก')+'</div></details>')+'<details><summary>รายละเอียดค่าเฉลี่ยและจำนวน Bookmaker</summary><div style="overflow:auto"><table><thead><tr><th>เวลาไทย (ต้นช่วง '+esc(bucketLabel)+')</th><th>เส้น</th>'+model.outcomes.map(o=>'<th>'+esc(o)+'</th>').join('')+'<th>Bookmaker</th></tr></thead><tbody>'+model.data.map(d=>'<tr><td>'+esc(trendStamp(d.t))+'</td><td>'+esc(d.line||'—')+'</td>'+model.outcomes.map(o=>'<td>'+(d.prices[o]?fmtPrice(d.prices[o].price)+' ('+d.prices[o].count+')':'—')+'</td>').join('')+'<td>'+d.bookCount+'</td></tr>').join('')+'</tbody></table></div></details>';
}
function outcomeCharts(model,market,rows,domain){
 const series=colorSeries(model.series);
 return outcomesFor(market,rows).map(o=>{
  const subset=series.filter(s=>s.selection===o);
  return '<section data-outcome-chart="'+esc(o)+'" style="border:1px solid #cbd7d0;border-radius:10px;padding:10px;margin:10px 0;min-width:0"><h4>กราฟ '+esc(o)+'</h4>'+trendSVG(subset,false,domain)+'<div style="display:flex;flex-wrap:wrap;gap:8px">'+subset.map((s,i)=>'<span style="font-size:12px;color:'+trendColor(s,i)+'">● '+esc(seriesLabel(s))+'</span>').join('')+'</div></section>';
 }).join('');
}

function trendSVG(series,overview=false,domain=null){
 const pts=series.flatMap(s=>s.points.filter(p=>!p.conflict));
 if(!pts.length)return '<p>ยังไม่มีจุดราคาที่มีเวลายืนยันในตัวกรองนี้</p>';
 const hasLine=series.some(s=>s.axis==='line'),w=760,h=330,l=62,r=hasLine?65:30,top=42,bottom=74,ww=w-l-r,hh=h-top-bottom;
 let t0=Infinity,t1=-Infinity,v0=Infinity,v1=-Infinity;
 for(const p of pts){t0=Math.min(t0,p.t);t1=Math.max(t1,p.t)}
 if(domain){t0=domain[0];t1=domain[1]}
 const odds=series.filter(s=>s.axis!=='line').flatMap(s=>s.points.filter(p=>!p.conflict));for(const p of odds){v0=Math.min(v0,p.price);v1=Math.max(v1,p.price)}
 if(!odds.length){v0=1;v1=2}const pad=Math.max(.05,(v1-v0)*.12);v0=Math.max(1,v0-pad);v1+=pad;
 const lp=series.filter(s=>s.axis==='line').flatMap(s=>s.points.filter(p=>!p.conflict));let l0=lp.length?Math.min(...lp.map(p=>p.price)):0,l1=lp.length?Math.max(...lp.map(p=>p.price)):1;const lpad=Math.max(.25,(l1-l0)*.12);l0-=lpad;l1+=lpad;
 const x=t=>t0===t1?l+ww/2:l+(t-t0)/(t1-t0)*ww,y=v=>top+(v1-v)/(v1-v0)*hh;
 const ly=v=>top+(l1-v)/(l1-l0)*hh,yy=(s,v)=>s.axis==='line'?ly(v):y(v);
 const n=v=>Number(v.toFixed(2));
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="'+(overview?'กราฟภาพรวมราคาตามเวลาไทย':'กราฟประวัติราคาแยก Bookmaker ตามเวลาไทย')+'" style="display:block;width:100%;min-width:360px;height:auto;font-size:12px;color:#163e35">';
 for(let i=0;i<=4;i++){const v=v0+(v1-v0)*i/4,yy=n(y(v));svg+='<line x1="'+l+'" x2="'+(w-r)+'" y1="'+yy+'" y2="'+yy+'" stroke="#cbd7d0"/><text x="'+(l-8)+'" y="'+(yy+4)+'" text-anchor="end" fill="currentColor">'+fmtPrice(v)+'</text>'}
 if(hasLine){for(let i=0;i<=4;i++){const v=l0+(l1-l0)*i/4;svg+='<text x="'+(w-r+8)+'" y="'+(n(ly(v))+4)+'" fill="#8754a2">'+fmtPrice(v)+'</text>'}svg+='<text x="'+(w-5)+'" y="13" text-anchor="end" fill="#8754a2">เส้นต่อรอง</text>'}
 for(let i=0;i<=(t0===t1?0:4);i++){const t=t0+(t1-t0)*i/4,xx=n(x(t)),label=trendStamp(t);svg+='<line x1="'+xx+'" x2="'+xx+'" y1="'+top+'" y2="'+(top+hh)+'" stroke="#dbe4de"/><text x="'+xx+'" y="'+(top+hh+20)+'" text-anchor="'+(t0===t1?'middle':i===0?'start':i===4?'end':'middle')+'" fill="currentColor">'+esc(label.slice(0,10))+'</text><text x="'+xx+'" y="'+(top+hh+36)+'" text-anchor="'+(t0===t1?'middle':i===0?'start':i===4?'end':'middle')+'" fill="currentColor">'+esc(label.slice(11,16))+'</text>'}
 svg+='<text x="4" y="13" fill="currentColor">ราคา</text><text x="'+(l+ww/2)+'" y="'+(h-9)+'" text-anchor="middle" fill="currentColor">เวลาไทย (UTC+7)</text>';
 const labels=[];
 for(const [i,s] of series.entries()){const color=trendColor(s,i);let path='',start=true;
  for(const p of s.points){if(p.conflict){start=true;continue}path+=(start?'M':'L')+n(x(p.t))+' '+n(yy(s,p.price))+' ';start=false}
  if(path)svg+='<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2" stroke-dasharray="'+(s.axis==='line'?'6 4':s.phase==='open'?'6 4':s.phase==='close'?'2 3':'none')+'"/>';
  for(const p of s.points){if(p.conflict)continue;svg+='<circle cx="'+n(x(p.t))+'" cy="'+n(yy(s,p.price))+'" r="3.5" fill="'+color+'" stroke="white" stroke-width=".7"><title>'+esc(seriesLabel(s)+' | '+trendStamp(p.t)+' | '+fmtPrice(p.price))+'</title></circle>';labels.push({x:n(x(p.t)),y:n(yy(s,p.price)),price:fmtPrice(p.price),color})}
 }
 // Render the price labels last so lines and markers cannot cover the text.
 // Shift colliding labels upwards; keep the original dot and timestamp fixed.
 const placed=[];let labelMarkup='';
 for(const p of labels.sort((a,b)=>a.y-b.y||a.x-b.x)){
  const width=Math.max(28,p.price.length*6.5),half=width/2;let yy=p.y-9;
  while(yy>14&&placed.some(q=>Math.abs(q.x-p.x)<q.half+half+3&&Math.abs(q.y-yy)<13))yy-=13;
  yy=Math.max(14,yy);placed.push({x:p.x,y:yy,half});
  if(yy<p.y-12)labelMarkup+='<line x1="'+p.x+'" x2="'+p.x+'" y1="'+(yy+3)+'" y2="'+(p.y-5)+'" stroke="'+p.color+'" stroke-width=".7" opacity=".65"/>';
  labelMarkup+='<text class="odds-point-label" x="'+p.x+'" y="'+yy+'" text-anchor="middle" fill="'+p.color+'" font-size="11" font-weight="600" stroke="white" stroke-width="2.5" stroke-linejoin="round" paint-order="stroke fill">'+esc(p.price)+'</text>';
 }
 return svg+'<g aria-label="ราคาที่แต่ละจุด">'+labelMarkup+'</g></svg>';
}
function trendPanel(market,rows,matchId){
 if(!matchId)return '<p class="trend-hint">เลือกคู่แข่งขันด้านบนเพื่อเปรียบเทียบราคาในกราฟ (ไม่รวมหลายคู่ไว้ในเส้นเดียว)</p>';
 const groups=trendGroups(rows.filter(r=>r.matchId===matchId&&r.market===market));
 if(!groups.length)return '<p class="trend-hint">ยังไม่มีข้อมูลราคาตลาดนี้ให้สร้างกราฟ</p>';
 return '<div data-trend-market="'+esc(market)+'" style="border-top:1px solid #b8c9bf;margin:12px 0;padding:12px 0"><h3>กราฟแนวโน้มราคา</h3><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px"><label>ช่วง / หน่วย / เส้น<select data-trend="group">'+groups.map((g,i)=>'<option value="'+i+'">'+esc([g.period,g.unit,g.line||'ไม่ระบุเส้น'].join(' · '))+'</option>').join('')+'</select></label><label>ภาพรวมเส้นต่อรอง<select data-trend="selection"><option value="fixed">เส้นที่เลือก</option><option value="moving">เส้นที่พบมากที่สุดแต่ละชั่วโมง</option></select></label><label>แกนเวลา<select data-trend="basis"><option value="observed">เวลาตรวจพบราคา</option><option value="quoted">เวลาราคาต้นทางที่ยืนยัน</option></select></label><label>ช่วงเวลา<select data-trend="window">'+timeWindowOptions()+'</select></label>'+customWindowFields('data-trend')+'</div><details><summary>เลือก Bookmaker</summary><div data-trend="books" style="display:flex;flex-wrap:wrap;gap:10px"></div></details><div data-trend="plot" style="overflow-x:auto"></div><div data-trend="overview" style="overflow-x:auto;border:1px solid #b8c9bf;border-radius:10px;padding:10px"></div><div data-trend="legend" style="display:flex;flex-wrap:wrap;gap:8px"></div><p data-trend="note" style="font-size:13px"></p><details open><summary>สรุปแนวโน้มตาม Bookmaker</summary><div data-trend="stats" style="overflow:auto"></div></details><details><summary>ประวัติจุดราคาที่ใช้ในกราฟ</summary><div data-trend="detail" style="overflow:auto;max-height:420px"></div></details></div>';
}
function attachTrend(root,rows,matchId,market,state,overviewRows=rows,bookQuery=''){
 const groups=trendGroups(rows.filter(r=>r.matchId===matchId&&r.market===market));if(!groups.length)return;
 const q=k=>root.querySelector('[data-trend="'+k+'"]'),group=q('group'),selection=q('selection'),basis=q('basis'),books=q('books');
 if(!group||!selection||!basis||!books)return;
 const old=state[market]||{};
 group.value=String(Math.max(0,groups.findIndex(g=>g.key===old.group)));basis.value=old.basis==='quoted'?'quoted':'observed';const range=rangeInputs(q,old);
 function options(preserve=true){
  const g=groups[Number(group.value)]||groups[0],sels=[...new Set(g.rows.map(r=>r.selection).filter(Boolean))].sort(),names=[...new Set(g.rows.map(r=>r.bookmaker||'ไม่ระบุ Bookmaker'))].sort();
  selection.disabled=!hasLineMarket(market,g);selection.value=hasLineMarket(market,g)&&(preserve?(old.overviewMode||'moving'):selection.value)==='moving'?'moving':'fixed';
  const saved=preserve&&Array.isArray(old.books)?new Set(old.books):null;
  books.innerHTML=names.map(v=>'<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" value="'+esc(v)+'" '+((!saved||saved.has(v))&&v.toLowerCase().includes(bookQuery.toLowerCase())?'checked':'')+'>'+esc(v)+'</label>').join('');
 }
 function render(){
  const g=groups[Number(group.value)]||groups[0],selected=new Set([...books.querySelectorAll('input:checked')].map(e=>e.value)),normalized=g.rows.map(r=>({...r,selection:outcomeKey(market,r.selection)})),settings=range.read(),reference=trendSeries(normalized,basis.value),raw=trendSeries(normalized,basis.value,'',selected),model=windowTrend({...raw,series:colorSeries(raw.series)},reference,settings);
  state[market]={group:g.key,overviewMode:selection.value,basis:basis.value,books:[...selected],...settings};
  const pointsAll=windowTrend(reference,reference,settings).series.flatMap(s=>s.points.filter(p=>!p.conflict));const domain=pointsAll.length?[Math.min(...pointsAll.map(p=>p.t)),Math.max(...pointsAll.map(p=>p.t))]:null;
  const chart=q('plot'),overview=q('overview'),all=overviewRows.filter(r=>r.matchId===matchId);
  chart.innerHTML=viewportMarkup(model.series,outcomeCharts(model,market,g.rows,domain));
  bindViewport(chart,model.series,(series,view)=>outcomeCharts({series},market,g.rows,view),domain,exportContext(g.rows,market,g,basis,'bookmaker','fixed'));
  overview.innerHTML=overviewHTML(all,market,g,basis.value,selection.value,settings);
  bindOverviewViewport(overview,all,market,g,basis.value,selection.value,settings);
  q('legend').innerHTML='';
  const stats=model.series.map(s=>[s,trendStats(s)]),conflicts=stats.reduce((n,[s,t])=>n+t.conflicts,0);
  q('note').textContent=(basis.value==='observed'?'แกนเวลาเป็นเวลาที่ระบบตรวจพบ ไม่ใช่เวลาที่ราคาขยับจริง; ราคาเปิด/ปิดแยกเส้น':'แสดงเฉพาะเวลาราคาต้นทางแบบเต็มที่ระบุเขตเวลาชัดเจน')+windowNote(model.bounds)+' · '+model.excluded+' บันทึกไม่มีเวลาที่ใช้ได้ในโหมดนี้ · '+model.unknownBooks+' บันทึกไม่ทราบ Bookmaker (ไม่เชื่อมเป็นเส้น) · '+conflicts+' จุดขัดแย้งไม่วาด · เส้นเชื่อมจุดที่สังเกตได้ ไม่ใช่การคาดการณ์';
  q('stats').innerHTML=statsTable(model.series);
  const points=model.series.flatMap(s=>s.points.filter(p=>!p.conflict).map(p=>({s,p}))).sort((a,b)=>b.p.t-a.p.t);
  q('detail').innerHTML=points.length?'<table><thead><tr><th>เวลาไทย</th><th>Bookmaker / ตัวเลือก / แหล่ง</th><th>ราคา</th><th>เวลาต้นทาง</th></tr></thead><tbody>'+points.map(({s,p})=>'<tr><td>'+esc(trendStamp(p.t))+'</td><td>'+esc(seriesLabel(s))+'</td><td>'+fmtPrice(p.price)+'</td><td>'+esc(p.record.quotedAt||'ไม่ระบุ')+'</td></tr>').join('')+'</tbody></table>':'<p>ไม่มีจุดที่วาดได้</p>';
 }
 options();
 group.onchange=()=>{options(false);render()};selection.onchange=render;basis.onchange=render;books.onchange=render;range.bind(render);render();
}


// Reusable match-page charts: do not initialise the standalone history page
// when this script is loaded by the individual match views.
function tennisMatchRows(data,id){
 const result=[];
 for(const [market,groups] of Object.entries(data?.markets||{})){
  const checkedAt=data.retainedMarkets?.[market]?.checkedAt||data.checkedAt;
  for(const g of groups||[])for(const b of g.bookmakers||[])for(const [selection,q] of Object.entries(b.selections||{})){
   const base={matchId:id,market,period:g.period,unit:g.unit,line:g.line,bookmaker:b.name,selection,provider:data.provider,source:data.source,checkedAt};
   if(q?.price>1)result.push({...base,price:q.price,quotedAt:q.time,phase:q.phase||'source_display',...quoteEvidence(q)});
   for(const phase of ['opening','previous'])if(q?.[phase]?.price>1)result.push({...base,price:q[phase].price,quotedAt:q[phase].time,phase});
  }
 }
 return result;
}
function sportsMatchRows(row,id){
 if(!row||row.id!==id)return [];
 const result=[];
 for(const q of row.priceQuotes?.length?row.priceQuotes:row.priceInfo?[row.priceInfo]:[]){
  if(['handicap','totals','setHandicap','gameHandicap'].includes(q.market)){
   if(q.line==null||!q.unit||!q.period)continue;
   const selections=q.market==='totals'?['Over','Under']:['A','B'];
   for(const [i,b] of (q.sides||[]).slice(0,2).entries())if(b.price>1)result.push({matchId:id,market:q.market,period:q.period,unit:q.unit,line:q.line,provider:q.provider,source:q.source,checkedAt:q.checkedAt,quotedAt:q.quotedAt,phase:q.phase||'source_display',...quoteEvidence(q),selection:selections[i],bookmaker:b.bookmaker,price:b.price});
   continue;
  }
  if(q.market!=='match_winner')continue;
  const base={matchId:id,market:q.draw>1?'1x2':'moneyline',period:'match',unit:'winner',line:'',provider:q.provider,source:q.source,checkedAt:q.checkedAt,quotedAt:q.quotedAt,phase:q.phase||'source_display',...quoteEvidence(q)};
  for(const [i,b] of (q.sides||[]).slice(0,2).entries())if(b.price>1)result.push({...base,selection:i?'B':'A',bookmaker:b.bookmaker,price:b.price});
  if(q.draw>1)result.push({...base,selection:'X',bookmaker:q.drawBookmaker,price:q.draw});
 }
 return result;
}
async function matchHistory(get,sport,date,id,fallback=[]){
 let records=[],archiveError=false;
 try{const d=await get('odds-history/'+sport+'/'+date+'.json.gz');records=(d.records||[]).filter(r=>r.matchId===id)}catch{archiveError=true}
 const merged=new Map();
 for(const r of [...records,...fallback.filter(r=>r.matchId===id)]){
  // Tennis retains the existing combined handicap card, but units/lines stay separate.
  const market=sport==='tennis'&&['setHandicap','gameHandicap'].includes(r.market)?'handicap':r.market;
  const row={...r,market};
  const key=JSON.stringify([market,r.period,r.unit,lineKey(r.line),r.bookmaker,r.provider,r.selection,r.price,r.phase,r.checkedAt,r.quotedAt,r.stage??null,r.inPlay??null,r.observationBasis??null]);
  if(!merged.has(key))merged.set(key,row);
 }
 return {rows:[...merged.values()],archiveError};
}

// A dedicated all-market overview, independent from any bookmaker search or
// checkbox on the detailed panels. Market/period/unit/line are never mixed.
function overviewMarketRows(rows,id){
 return rows.filter(r=>r.matchId===id).map(r=>{
  const market=r.market==='handicap'&&r.unit==='sets'?'setHandicap':r.market==='handicap'&&r.unit==='games'?'gameHandicap':r.market;
  return {...r,market};
 });
}
function overviewDashboardMarkup(rows,id,bucketMinutes=60){
 const all=overviewMarketRows(rows,id);
 return '<h2>กราฟภาพรวมทุกประเภทอัตราต่อรอง</h2><p>หนึ่งกราฟต่อตลาด · แยกเส้นตามผลลัพธ์ ไม่แยก Bookmaker · ค่าเฉลี่ยทุก '+esc(bucketMinutes)+' นาทีจากข้อมูลที่ตรวจยืนยัน · ตัวเลขเหนือทุกจุด · เวลาไทย UTC+7</p>'+
 (!id?'<p>เลือกคู่แข่งขันเพื่อดูกราฟภาพรวมของคู่นั้น</p>':'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,570px),1fr));gap:16px">'+Object.entries(types).map(([market,label])=>{
  const groups=trendGroups(all.filter(r=>r.market===market));
  return '<section data-overview-market="'+esc(market)+'" style="min-width:0;border:1px solid #b8c9bf;border-radius:12px;padding:14px;background:var(--surface,transparent)"><h3>'+esc(label)+'</h3>'+
  (groups.length?'<div style="display:flex;flex-wrap:wrap;gap:10px"><label>ช่วง / หน่วย / เส้น<select data-overview-control="group">'+groups.map((g,i)=>'<option value="'+i+'">'+esc([g.period,g.unit,g.line||'ไม่มีเส้นต่อรอง'].join(' · '))+'</option>').join('')+'</select></label><label>เส้นภาพรวม<select data-overview-control="mode"><option value="moving">เส้นที่พบมากที่สุดในช่วงที่เลือก</option><option value="fixed">เส้นที่เลือก</option></select></label><label>เวลา<select data-overview-control="basis"><option value="observed">เวลาตรวจพบราคา</option><option value="quoted">เวลาราคาต้นทางที่ยืนยัน</option></select></label><label>ช่วงเวลา<select data-overview-control="window">'+timeWindowOptions()+'</select></label>'+customWindowFields('data-overview-control')+'</div><div data-overview-plot style="overflow:auto"></div>':'<p>ยังไม่มีข้อมูลราคาที่ตรวจยืนยันสำหรับตลาดนี้</p>')+'</section>';
 }).join('')+'</div>');
}
function mountOverviewDashboard(root,rows,id,state={},archiveError=false,bucketMinutes=60){
 const all=overviewMarketRows(rows,id);
 root.innerHTML=overviewDashboardMarkup(rows,id,bucketMinutes)+(archiveError?'<p>คลังประวัติยังโหลดไม่ได้ · แสดงเฉพาะข้อมูลราคาที่ตรวจพบในแมตช์นี้ (ถ้ามี)</p>':'');
 for(const panel of root.querySelectorAll('[data-overview-market]')){
  const market=panel.dataset.overviewMarket,groups=trendGroups(all.filter(r=>r.market===market));
  if(!groups.length)continue;
  const q=k=>panel.querySelector('[data-overview-control="'+k+'"]'),group=q('group'),mode=q('mode'),basis=q('basis'),plot=panel.querySelector('[data-overview-plot]');
  const old=state[market]||{};
  group.value=String(Math.max(0,groups.findIndex(g=>g.key===old.group)));basis.value=old.basis==='quoted'?'quoted':'observed';mode.value=old.mode==='fixed'?'fixed':'moving';const range=rangeInputs(q,old);
  function render(){
   const g=groups[Number(group.value)]||groups[0];mode.disabled=!hasLineMarket(market,g);
   if(mode.disabled)mode.value='fixed';
   const settings=range.read();state[market]={group:g.key,mode:mode.value,basis:basis.value,...settings};
   plot.innerHTML=overviewHTML(all,market,g,basis.value,mode.value,settings,bucketMinutes);
   bindOverviewViewport(plot,all,market,g,basis.value,mode.value,settings,bucketMinutes);
  }
  group.onchange=render;mode.onchange=render;basis.onchange=render;range.bind(render);render();
 }
}

function mountMatchMarket(root,market,rows,id,state={},archiveError=false){
 root.innerHTML=trendPanel(market,rows,id)+(archiveError?'<p style="font-size:13px">คลังประวัติยังโหลดไม่ได้ · ใช้เฉพาะราคาที่ตรวจพบในหน้าแมตช์นี้ (ถ้ามี)</p>':'');
 const panel=root.querySelector('[data-trend-market]');
 if(panel)attachTrend(panel,rows,id,market,state);
}
const inplaySportLabels={football:'ฟุตบอล',tennis:'เทนนิส',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
const inplayPeriodLabels={football:'ช่วงการแข่งขัน / ครึ่ง / ต่อเวลา ตามต้นทาง',tennis:'เซต / เกม / แต้ม ตามต้นทาง',basketball:'ควอเตอร์ / ครึ่ง / ต่อเวลา ตามต้นทาง',volleyball:'เซต / คะแนนแต่ละเซต ตามต้นทาง',badminton:'เกม / คะแนนแต่ละเกม ตามต้นทาง'};
const inplayScoreValue=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0?String(v):typeof v==='string'&&v.trim()&&v.length<=80?v.trim():null;
function inplayFixtures(doc,sport,date){
 if(!Object.hasOwn(inplaySportLabels,sport)||!Array.isArray(doc?.matches))throw Error('รูปแบบรายการแข่งไม่ถูกต้อง');
 const out=new Map();
 for(const raw of doc.matches){
  let x;
  if(sport==='tennis'){
   if(!Array.isArray(raw)||typeof raw[0]!=='string'||!raw[0])throw Error('Match ID ไม่ถูกต้อง');
   const a=doc.players?.[raw[3]],b=doc.players?.[raw[4]],e=doc.events?.[raw[2]]||{},v=raw[16]||{};
   x={id:raw[0],a:a?.name||raw[3]||'',b:b?.name||raw[4]||'',league:e.title||'ไม่ระบุรายการ',country:e.country||e.hostName||'',time:raw[1]||'',status:raw[5]||'unconfirmed',score:inplayScoreValue(raw[7]),periodScores:[],detail:'',checkedAt:v.checkedAt||null,provider:v.provider||'',conflict:!!v.sourceConflicts?.length};
  }else{
   if(typeof raw?.id!=='string'||!raw.id)throw Error('Match ID ไม่ถูกต้อง');
   const score=Array.isArray(raw.score)&&raw.score.length===2?raw.score.map(inplayScoreValue):[];
   const p=Array.isArray(raw.periodScores)&&raw.periodScores.length===2&&raw.periodScores.every(Array.isArray)?raw.periodScores:[[],[]];
   const periods=Array.from({length:Math.min(20,Math.max(p[0].length,p[1].length))},(_,i)=>[inplayScoreValue(p[0][i]),inplayScoreValue(p[1][i])]);
   x={id:raw.id,a:raw.a||'',b:raw.b||'',league:raw.competition||'ไม่ระบุรายการ',country:raw.country||'',time:raw.time||'',status:raw.status||'unconfirmed',score:score.length===2&&score.every(v=>v!==null)?score.join(' : '):null,periodScores:periods,detail:typeof raw.statusDetail==='string'?raw.statusDetail.slice(0,200):'',checkedAt:raw.checkedAt||null,provider:raw.provider||'',conflict:!!raw.sourceConflicts?.length};
  }
  // Do not replace an ambiguous duplicate with an arbitrarily chosen score.
  if(out.has(x.id)){const old=out.get(x.id);if(old.status!==x.status||old.score!==x.score||old.a!==x.a||old.b!==x.b)out.set(x.id,{...old,conflict:true});continue}
  out.set(x.id,{...x,sport,date});
 }
 return [...out.values()];
}
const quotePhaseToken=v=>String(v??'').trim().toLowerCase().replace(/[- ]/g,'_');
function explicitQuoteStage(r){
 const phase=quotePhaseToken(r.phase),stage=quotePhaseToken(r.stage),live=['live','inplay','in_play'],pre=['prematch','pre_match','pre_game','pregame'];
 if([phase,stage].some(v=>['opening','previous','open','close','closing','final'].includes(v)))return 'unknown';
 const l=live.includes(phase)||live.includes(stage)||r.inPlay===true,p=pre.includes(phase)||pre.includes(stage)||r.inPlay===false;
 return l===p?'unknown':l?'live':'pre';
}
// Stage selection never infers in-play from fixture status or capture time.
function historyStageRows(rows,mode){
 const token=mode==='inplay'?'live':mode==='prematch'?'pre':mode==='unknown'?'unknown':null;
 return token?rows.filter(r=>explicitQuoteStage(r)===token):rows;
}
function historyStageCounts(rows){
 const counts={inplay:0,prematch:0,unknown:0};
 for(const r of rows){const t=explicitQuoteStage(r);counts[t==='live'?'inplay':t==='pre'?'prematch':'unknown']++}
 return counts;
}
function quoteEvidence(q){
 return {...(typeof q.stage==='string'&&q.stage.trim()?{stage:q.stage}:{}),...(typeof q.inPlay==='boolean'?{inPlay:q.inPlay}:{}),...(typeof q.observationBasis==='string'&&q.observationBasis.trim()?{observationBasis:q.observationBasis}:{})};
}
function inplayRows(rows,id,now=Date.now()){
 const valid=[],rejected={phase:0,time:0,price:0,market:0,line:0,selection:0};
 for(const raw of rows||[]){
  if(raw.matchId!==id)continue;
  if(explicitQuoteStage(raw)!=='live'){rejected.phase++;continue}
  const at=exactTime(raw.checkedAt),price=raw.price,market=raw.market==='handicap'&&raw.unit==='sets'?'setHandicap':raw.market==='handicap'&&raw.unit==='games'?'gameHandicap':raw.market,selection=outcomeKey(market,raw.selection);
  if(at===null||at>now){rejected.time++;continue}
  if(!Number.isFinite(price)||price<=1||price>=100000){rejected.price++;continue}
  if(!Object.hasOwn(types,market)){rejected.market++;continue}
  if(!selection||(qualityOutcomes[market]&&!qualityOutcomes[market].includes(selection))){rejected.selection++;continue}
  if(lineMarkets.has(market)&&(!lineKey(raw.line)||!Number.isFinite(Number(lineKey(raw.line)))||!raw.period||!raw.unit)){rejected.line++;continue}
  valid.push({...raw,market,selection,phase:'live'});
 }
 return {rows:valid,rejected};
}
function inplayLatest(rows){
 const series=new Map();
 for(const r of rows){
  const at=exactTime(r.checkedAt);if(at===null)continue;
  const key=JSON.stringify([r.market,r.period||'',r.unit||'',lineKey(r.line),String(r.bookmaker||'').trim().toLowerCase(),r.provider||'',r.selection]),old=series.get(key);
  if(!old||at>old.at)series.set(key,{at,row:r,prices:new Set([r.price])});
  else if(at===old.at)old.prices.add(r.price);
 }
 const latest=[],conflicts=[];
 for(const v of series.values())(v.prices.size===1?latest:conflicts).push(v.row);
 return {latest:latest.sort((a,b)=>a.market.localeCompare(b.market)||String(a.bookmaker||'').localeCompare(String(b.bookmaker||''))||String(a.selection).localeCompare(String(b.selection))),conflicts};
}
function inplayModel(fixture,records,archiveStatus,now=Date.now()){
 const {rows,rejected}=inplayRows(records,fixture.id,now),{latest,conflicts}=inplayLatest(rows),at=exactTime(fixture.checkedAt),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),age=at!==null&&at<=now?Math.floor((now-at)/60000):null;
 const verified=fixture.status==='live'&&fixture.date===today&&!fixture.conflict&&age!==null&&age<=60;
 const status=fixture.conflict?'ข้อมูลสกอร์หรือสถานะขัดแย้ง':fixture.status==='live'?(verified?'กำลังแข่ง ณ เวลาที่ตรวจ (ไม่ใช่ Live feed)':'เคยรายงานว่ากำลังแข่ง · ต้องตรวจสถานะใหม่'):fixture.status==='completed'?'จบการแข่งขัน':fixture.status==='scheduled'?'รอแข่งขัน':fixture.status||'ไม่ทราบ';
 // Last price change is not a verified recent poll. Never relabel it as a
 // fresh current quote, even if the timestamp is less than one hour old.
 const quotes=latest.map(r=>{const t=exactTime(r.checkedAt),a=Math.floor((now-t)/60000),basis=r.observationBasis||'',freshness=basis==='last_price_change'?'เวลาราคาเปลี่ยน · ไม่ยืนยันเวลาตรวจล่าสุด':basis==='market_polled_at'?(a<=60?'ตรวจตลาดภายใน 60 นาที':'ตรวจตลาดเก่ากว่า 60 นาที'):'เวลาในคลัง · ไม่ยืนยันชนิดเวลาตรวจ';return {...r,age:a,freshness}});
 return {fixture,status,verified,age,archiveStatus,rows,quotes,conflicts:conflicts.length,rejected,score:fixture.conflict?null:fixture.score,periodScores:fixture.conflict?[]:fixture.periodScores||[]};
}
async function loadInplayScope(get,sport,date,now=Date.now()){
 const fixturePath=sport==='tennis'?'daily/dates/'+date+'.json.gz':'sports-daily/'+sport+'/'+date+'.json.gz';
 const [daily,archive]=await Promise.allSettled([get(fixturePath),get('odds-history/'+sport+'/'+date+'.json.gz')]);
 let fixtures=[],records=[],fixtureStatus='unavailable',archiveStatus='unavailable';
 if(daily.status==='fulfilled')try{fixtures=inplayFixtures(daily.value,sport,date);fixtureStatus=fixtures.length?'loaded':'empty'}catch{}
 if(archive.status==='fulfilled'&&Array.isArray(archive.value?.records)&&archive.value.records.every(r=>r&&typeof r.matchId==='string'&&(!r.sport||r.sport===sport))){records=archive.value.records;archiveStatus=records.length?'loaded':'empty'}
 const grouped=new Map();
 for(const r of records)if(explicitQuoteStage(r)==='live'){if(!grouped.has(r.matchId))grouped.set(r.matchId,[]);grouped.get(r.matchId).push(r)}
 // Keep reported-live fixtures even if they have no odds. Include historical
 // live evidence separately, never infer a live fixture from price alone.
 const matches=fixtures.filter(x=>x.status==='live'||grouped.has(x.id)).map(x=>inplayModel(x,grouped.get(x.id)||[],archiveStatus,now));
 return {sport,date,fixtureStatus,archiveStatus,matches,unlinked:[...grouped.keys()].filter(id=>!fixtures.some(f=>f.id===id)).length};
}
function inplayQuoteTable(model,market='all'){
 const rows=model.quotes.filter(r=>market==='all'||r.market===market),cell=v=>'<td>'+esc(v??'—')+'</td>';
 return '<div style="overflow:auto"><table><thead><tr>'+['ตลาด','ช่วง / หน่วย / เส้น','Bookmaker','Provider','ตัวเลือก','ราคา','เวลาที่บันทึก (ไทย)','สถานะเวลา'].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+[types[r.market], [r.period,r.unit,lineKey(r.line)].filter(Boolean).join(' · '),r.bookmaker||'ไม่ระบุ',r.provider||'ไม่ระบุ',r.selection,fmtPrice(r.price),trendStamp(exactTime(r.checkedAt)),r.freshness].map(cell).join('')+'</tr>').join('')+'</tbody></table></div>';
}
function inplaySheets(models){
 const summary=[['กีฬา','วันแข่ง','Match ID','ฝ่าย A','ฝ่าย B','ลีก','สถานะตามคลัง','สถานะ In-Play','สกอร์จากต้นทาง','รายละเอียดสถานะ','เวลาสกอร์/สถานะ (ไทย)','อายุข้อมูล (นาที)','สถานะคลังราคา','จำนวนราคาล่าสุดที่ไม่ขัดแย้ง','จุดล่าสุดขัดแย้ง']];
 const prices=[['กีฬา','วันแข่ง','Match ID','ตลาด','ช่วง','หน่วย','เส้น','Bookmaker','Provider','ตัวเลือก','ราคา','เวลาในคลัง (ไทย)','เวลาราคาต้นทาง','ฐานเวลา','สถานะความสด']];
 const periods=[['กีฬา','วันแข่ง','Match ID','ลำดับที่ต้นทางส่ง','คะแนน A','คะแนน B']];
 for(const m of models){
  const f=m.fixture,p=[f.sport,f.date,f.id];
  summary.push([...p,f.a,f.b,f.league,f.status,m.status,m.score,f.detail,exactTime(f.checkedAt)===null?'':trendStamp(exactTime(f.checkedAt)),m.age,m.archiveStatus,m.quotes.length,m.conflicts]);
  for(const r of m.quotes)prices.push([...p,types[r.market],r.period,r.unit,lineKey(r.line),r.bookmaker,r.provider,r.selection,r.price,trendStamp(exactTime(r.checkedAt)),r.quotedAt||'',r.observationBasis||'',r.freshness]);
  m.periodScores.forEach((r,i)=>periods.push([...p,i+1,...r]));
 }
 return [{name:'In-Play Match',rows:summary},{name:'In-Play Odds',rows:prices},{name:'คะแนนรายช่วง',rows:periods},{name:'นิยาม',rows:[['รายการ','ความหมาย'],['ขอบเขต','รายการที่รายงาน live หรือมีหลักฐานราคา live ในคลัง ไม่ใช่ live feed'],['ราคา','phase live/inplay เท่านั้น; ไม่ใช้ราคา pre-match แทน; จุดล่าสุดขัดแย้งถูกแยก'],['เวลาสกอร์','เวลาตรวจจากต้นทางที่มีหลักฐาน; ไม่สร้างนาฬิกาแข่งขันเอง'],['คะแนน','ลำดับช่วงตามต้นทาง ไม่เดาว่าเป็นเซต/ครึ่ง/ควอเตอร์หากไม่ระบุ'],['ความสด','เกณฑ์ 60 นาที; เวลาเปลี่ยนราคาไม่ใช่เวลา poll'],['AI','ยังไม่สร้างความน่าจะเป็นหรือสกอร์คาดการณ์จากข้อมูลที่ไม่ครบ']]}];
}
// Market dashboard: distinguish evidence of a historic quote from a price
// currently tradable. Only same-source, same-time snapshots form a price set.
function inplayMarketSummary(model){
 return Object.entries(types).map(([market,label])=>{
  const rows=model.rows.filter(r=>r.market===market),quotes=model.quotes.filter(r=>r.market===market);
  const times=rows.map(r=>exactTime(r.checkedAt)).filter(t=>t!==null);
  const polled=quotes.filter(r=>r.observationBasis==='market_polled_at');
  return {market,label,groups:trendGroups(rows).length,records:rows.length,quotes:quotes.length,books:new Set(quotes.map(r=>String(r.bookmaker||'').trim().toLowerCase()).filter(v=>v&&v!=='ไม่ระบุ bookmaker')).size,last:times.reduce((n,t)=>Math.max(n??-Infinity,t),null),polled:polled.length,status:model.archiveStatus==='unavailable'?'ไม่ทราบ (คลังโหลดไม่ได้)':rows.length?'มีประวัติ In-Play':'ยังไม่พบราคา In-Play'};
 });
}
function inplaySnapshotSets(model,market,group){
 const map=new Map(),expected=outcomesFor(market,group.rows),fixed=market!=='correctScore';
 for(const r of group.rows){
  const at=exactTime(r.checkedAt),book=String(r.bookmaker||'').trim(),provider=String(r.provider||'').trim();
  if(at===null||!book||book==='ไม่ระบุ Bookmaker'||!provider)continue;
  const basis=r.observationBasis||'unknown',key=JSON.stringify([book.toLowerCase(),provider,basis,at]);
  if(!map.has(key))map.set(key,{book,provider,basis,at,prices:new Map()});
  const snap=map.get(key),old=snap.prices.get(r.selection);
  if(old!==undefined&&old!==r.price)snap.prices.set(r.selection,null);else if(old===undefined)snap.prices.set(r.selection,r.price);
 }
 // Keep the latest snapshot per book/provider/time basis, including incomplete
 // ones. Do not fall back to an old complete snapshot and imply it is current.
 const latest=new Map();
 for(const x of map.values()){const key=JSON.stringify([x.book.toLowerCase(),x.provider,x.basis]),old=latest.get(key);if(!old||x.at>old.at)latest.set(key,x)}
 return {expected,sets:[...latest.values()].map(x=>({...x,complete:fixed?expected.every(o=>Number.isFinite(x.prices.get(o))):null,conflict:[...x.prices.values()].some(v=>v===null)})).sort((a,b)=>b.at-a.at||a.book.localeCompare(b.book))};
}
function inplaySnapshotTable(model,market,group){
 const {expected,sets}=inplaySnapshotSets(model,market,group),cell=v=>'<td>'+esc(v??'—')+'</td>';
 if(!sets.length)return '<p>ไม่มีชุดราคาที่ระบุ Bookmaker และ Provider พร้อมเวลาที่ใช้ได้</p>';
 return '<div style="overflow:auto"><table><thead><tr>'+['Bookmaker','Provider','เวลาไทย','ฐานเวลา',...expected,'ความครบถ้วน'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+sets.map(x=>'<tr>'+[x.book,x.provider,trendStamp(x.at),x.basis,...expected.map(o=>Number.isFinite(x.prices.get(o))?fmtPrice(x.prices.get(o)):x.prices.get(o)===null?'ขัดแย้ง':'—'),x.conflict?'ขัดแย้ง':x.complete===null?'ตรวจเฉพาะผลที่พบ':x.complete?'ครบ':'ไม่ครบ'].map(cell).join('')+'</tr>').join('')+'</tbody></table></div><p>แต่ละแถวคือชุดล่าสุด ณ เวลาเดียวกัน ไม่ยืนยันว่าตลาดยังเปิดรับราคา</p>';
}
function inplayChartModel(model,market,group,basis='observed',bucket=5,mode='fixed',settings='all',books=null){
 // For the independent overview, only explicit market poll evidence may
 // enter the observed-time average. A last-change timestamp is not a poll.
 const detail=group.rows.map(r=>({...r,selection:outcomeKey(market,r.selection)}));
 const ref=trendSeries(detail,basis),raw=trendSeries(detail,basis,'',books),detailModel=windowTrend({...raw,series:colorSeries(raw.series)},ref,settings);
 const overviewRows=model.rows.filter(r=>r.observationBasis==='market_polled_at');
 const overview=windowOverview(overviewSeries(overviewRows,market,group,basis,mode,bucket),settings);
 return {detail:detailModel,overview,overviewRows};
}
function mountInplayMarkets(root,model,state={}){
 if(!root)return;
 const summaries=inplayMarketSummary(model),f=model.fixture;
 root.innerHTML='<h4>In-Play Odds Board · ทุกตลาดที่รองรับ</h4><p>เลือกตลาดและเส้นต่อรองเพื่อดูชุดราคาล่าสุด ณ เวลาเดียวกัน พร้อมกราฟแยก Bookmaker และกราฟภาพรวมอิสระ · ตลาดที่ยังไม่มีหลักฐานแสดงตามจริง</p><div style="overflow:auto"><table><thead><tr><th>ตลาด</th><th>ช่วง/เส้น</th><th>ราคาล่าสุด</th><th>Bookmaker</th><th>ราคาที่มีเวลา poll</th><th>เวลาล่าสุดในคลัง (ไทย)</th><th>สถานะ</th></tr></thead><tbody>'+summaries.map(x=>'<tr><td><button type="button" data-live-pick="'+esc(x.market)+'">'+esc(x.label)+'</button></td>'+[x.groups,x.quotes,x.books,x.polled,x.last===null?'—':trendStamp(x.last),x.status].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div><div style="display:flex;flex-wrap:wrap;gap:10px;margin:12px 0"><label>ตลาด <select data-live="market">'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label><label>ช่วง / หน่วย / เส้น <select data-live="group"></select></label><label>แกนเวลา <select data-live="basis"><option value="observed">เวลาในคลัง (poll หรือ last change)</option><option value="quoted">เวลาราคาต้นทาง</option></select></label><label>ภาพรวมทุก <select data-live="bucket"><option value="1">1 นาที</option><option value="5" selected>5 นาที</option><option value="15">15 นาที</option><option value="60">60 นาที</option></select></label><label>เส้นภาพรวม <select data-live="mode"><option value="fixed">เส้นคงที่</option><option value="moving">เส้นที่มีชุดข้อมูลมากที่สุด</option></select></label><label>ช่วงเวลา <select data-live="window">'+timeWindowOptions()+'</select></label>'+customWindowFields('data-live')+'</div><details><summary>เลือก Bookmaker (เฉพาะกราฟรายเจ้ามือ)</summary><div data-live="books"></div></details><div data-live="snapshot"></div><div data-live="detail"></div><div data-live="overview"></div><details data-live="all"><summary>กราฟภาพรวมทุกตลาด In-Play พร้อมกัน</summary><p>ใช้เฉพาะหลักฐาน market_polled_at และช่วงเฉลี่ยที่เลือกด้านบน · แต่ละตลาดเลือกช่วง / เส้นได้อิสระ</p><div data-live="allplot"></div></details>';
 const q=k=>root.querySelector('[data-live="'+k+'"]'),market=q('market'),group=q('group'),basis=q('basis'),bucket=q('bucket'),mode=q('mode'),books=q('books');
 market.value=Object.hasOwn(types,state.market)?state.market:summaries.find(x=>x.records)?.market||'moneyline';basis.value=state.basis==='quoted'?'quoted':'observed';bucket.value=String([1,5,15,60].includes(Number(state.bucket))?Number(state.bucket):5);mode.value=state.mode==='moving'?'moving':'fixed';
 const range=rangeInputs(q,state);let groups=[];
 function drawAll(){if(q('all').open)mountOverviewDashboard(q('allplot'),model.rows.filter(r=>r.observationBasis==='market_polled_at'),f.id,state.allOverview||(state.allOverview={}),model.archiveStatus==='unavailable',Number(bucket.value));}
 q('all').ontoggle=()=>{state.allOpen=q('all').open;drawAll()};q('all').open=!!state.allOpen;
 function draw(){
  const g=groups[Number(group.value)];state.market=market.value;state.basis=basis.value;state.bucket=Number(bucket.value);state.mode=mode.value;Object.assign(state,range.read());
  if(!g){q('snapshot').innerHTML='<p>'+esc(model.archiveStatus==='unavailable'?'ยังโหลดคลังไม่ได้':'ยังไม่พบราคาตลาดนี้ใน In-Play')+'</p>';q('detail').innerHTML=q('overview').innerHTML='';return}
  const selected=new Set([...books.querySelectorAll('input:checked')].map(v=>v.value)),settings=range.read();state.group=g.key;state.books=[...selected];
  mode.disabled=!hasLineMarket(market.value,g);if(mode.disabled)mode.value='fixed';state.mode=mode.value;
  const chart=inplayChartModel(model,market.value,g,basis.value,Number(bucket.value),mode.value,settings,selected),series=chart.detail.series;
  q('snapshot').innerHTML='<h4>ชุดราคาล่าสุดตามช่วง/เส้น</h4>'+inplaySnapshotTable(model,market.value,g);
  const reference=windowTrend(trendSeries(g.rows,basis.value),trendSeries(g.rows,basis.value),settings).series;
  const domain=chartDomain(reference);
  q('detail').innerHTML='<h4>กราฟราย Bookmaker · แยกผลลัพธ์</h4><p>ตัวเลขเหนือทุกจุด · เวลาในคลังอาจเป็นเวลาราคาเปลี่ยน ไม่ใช่เวลาตรวจตลาด</p>'+viewportMarkup(series,outcomeCharts({series},market.value,g.rows,domain));
  bindViewport(q('detail'),series,(ss,d)=>outcomeCharts({series:ss},market.value,g.rows,d),domain,{...exportContext(g.rows,market.value,g,basis.value,'bookmaker','fixed'),sport:f.sport});
  q('overview').innerHTML='<p>ภาพรวมใช้เฉพาะข้อมูลที่มีหลักฐาน market_polled_at · ไม่เติมจุดที่ไม่มีข้อมูลและไม่ใช้ตัวกรอง Bookmaker</p>'+overviewHTML(chart.overviewRows,market.value,g,basis.value,mode.value,settings,Number(bucket.value));
  bindOverviewViewport(q('overview'),chart.overviewRows,market.value,g,basis.value,mode.value,settings,Number(bucket.value));
 }
 function fillBooks(preserve){const g=groups[Number(group.value)],names=[...new Set((g?.rows||[]).map(r=>r.bookmaker||'ไม่ระบุ Bookmaker'))].sort();books.innerHTML=names.map(n=>'<label style="display:inline-flex;gap:5px;margin:5px"><input type="checkbox" value="'+esc(n)+'" '+(!preserve||!Array.isArray(state.books)||state.books.includes(n)?'checked':'')+'>'+esc(n)+'</label>').join('')}
 function fill(preserve){groups=trendGroups(model.rows.filter(r=>r.market===market.value));group.innerHTML=groups.map((g,i)=>'<option value="'+i+'">'+esc([g.period,g.unit,g.line||'ไม่มีเส้น'].join(' · '))+'</option>').join('');group.disabled=!groups.length;group.value=String(preserve?Math.max(0,groups.findIndex(g=>g.key===state.group)):0);fillBooks(preserve);draw()}
 market.onchange=()=>fill(false);group.onchange=()=>{fillBooks(false);draw()};books.onchange=basis.onchange=mode.onchange=draw;bucket.onchange=()=>{draw();drawAll()};range.bind(draw);
 for(const b of root.querySelectorAll('[data-live-pick]'))b.onclick=()=>{market.value=b.dataset.livePick;fill(false)};
 fill(true);drawAll();
}
function mountInplayMatch(root,model,state={}){
 const f=model.fixture,score=model.score??'—',periodLabel=inplayPeriodLabels[f.sport],available=model.archiveStatus!=='unavailable';
 root.innerHTML='<h3>In-Play · '+esc(inplaySportLabels[f.sport])+'</h3><p style="font-weight:600;color:'+(model.verified?'#176a91':'#9a651f')+'">'+esc(model.status)+'</p><div style="display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px;text-align:center;border:1px solid #b8c9bf;border-radius:12px;padding:14px"><b>'+esc(f.a)+'</b><strong style="font-size:24px;overflow-wrap:anywhere">'+esc(score)+'</strong><b>'+esc(f.b)+'</b></div><p>'+esc(f.league)+' · '+esc(f.date)+' '+esc(f.time||'ไม่ระบุเวลาเริ่ม')+' เวลาไทย · '+esc(f.provider||'ไม่ระบุแหล่งสกอร์')+'</p><p>เวลาตรวจสกอร์/สถานะ: '+esc(exactTime(f.checkedAt)===null?'ไม่ระบุ':trendStamp(exactTime(f.checkedAt)))+' · '+(model.age===null?'ไม่ทราบอายุข้อมูล':model.age+' นาที')+'</p><p>'+esc(periodLabel)+' : '+esc(f.detail||'ต้นทางยังไม่ระบุสถานะช่วงการแข่งขัน')+'</p>'+(model.periodScores.length?'<div style="overflow:auto"><table><thead><tr><th>ลำดับช่วงจากต้นทาง</th><th>A</th><th>B</th></tr></thead><tbody>'+model.periodScores.map((r,i)=>'<tr><td>'+String(i+1)+'</td><td>'+esc(r[0]??'—')+'</td><td>'+esc(r[1]??'—')+'</td></tr>').join('')+'</tbody></table></div>':'<p>ยังไม่มีคะแนนรายช่วงที่ยืนยันได้</p>')+'<p>ราคา In-Play เท่านั้น · '+(available?model.quotes.length+' ราคาล่าสุดที่ไม่ขัดแย้ง · '+model.conflicts+' จุดล่าสุดขัดแย้ง':'คลังราคายังโหลดไม่ได้')+' · ไม่ใช้ราคาเปิดหรือก่อนแข่งแทน</p><label>ตลาด <select data-inplay-market><option value="all">ทุกตลาด</option>'+Object.entries(types).map(([k,v])=>'<option value="'+k+'">'+esc(v)+'</option>').join('')+'</select></label> <button type="button" data-inplay-chart>ไปยังกราฟ In-Play ด้านล่าง</button><div data-inplay-table></div><div data-inplay-plot></div><div data-inplay-board></div><details><summary>ความพร้อมสำหรับการวิเคราะห์ AI</summary><p>สกอร์: '+(model.score===null?'ยังไม่พร้อม':'มีข้อมูลจากต้นทาง')+' · สถานะล่าสุด: '+(model.verified?'มีรายงานภายใน 60 นาที':'ยังไม่ยืนยันล่าสุด')+' · ราคา In-Play: '+(model.quotes.length?'มีหลักฐานในคลัง':'ยังไม่มีหลักฐาน')+'</p><p>ยังไม่คำนวณ AI probability หรือสกอร์คาดการณ์: ต้องมีข้อมูลเหตุการณ์สด กติกาของรายการ และโมเดลที่ผ่านการทดสอบก่อน</p></details>';
 const market=root.querySelector('[data-inplay-market]'),table=root.querySelector('[data-inplay-table]'),chart=root.querySelector('[data-inplay-chart]'),plot=root.querySelector('[data-inplay-plot]');
 function draw(){table.innerHTML=inplayQuoteTable(model,market.value);plot.innerHTML='';chart.disabled=!model.rows.some(r=>market.value==='all'||r.market===market.value)}
 market.onchange=draw;chart.onclick=()=>{const board=root.querySelector('[data-inplay-board]');if(market.value!=='all'){const pick=[...board.querySelectorAll('[data-live-pick]')].find(b=>b.dataset.livePick===market.value);pick?.click()}else{const details=board.querySelector('[data-live="all"]');if(details)details.open=true}board.scrollIntoView?.({behavior:'smooth',block:'start'})};draw();mountInplayMarkets(root.querySelector('[data-inplay-board]'),model,state);
}
function mountInplayHub(root,get,defaultDate,defaultSport='all'){
 if(!root)return;
 root.innerHTML='<h2>In-Play Center · 5 กีฬา</h2><p>รวมคู่ที่รายงานว่ากำลังแข่งและประวัติราคา In-Play · อ่าน snapshot ที่บันทึกไว้ตามรอบงานเดิม ไม่ใช่ฟีดสดแบบวินาทีต่อวินาที · ไม่เรียก API ผู้ให้บริการเพิ่ม</p><div style="display:flex;flex-wrap:wrap;gap:10px"><label>กีฬา <select data-inplay="sport"><option value="all">ทั้ง 5 กีฬา</option>'+Object.entries(inplaySportLabels).map(([k,v])=>'<option value="'+k+'" '+(k===defaultSport?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select></label><label>วันแข่งขัน <input data-inplay="date" type="date" value="'+esc(defaultDate)+'"></label><button type="button" data-inplay="load">โหลด / ตรวจข้อมูลใหม่</button><label>ตรวจคลังอัตโนมัติ <select data-inplay="auto"><option value="0">ปิด</option><option value="5">ทุก 5 นาที</option><option value="15">ทุก 15 นาที</option><option value="60">ทุก 60 นาที</option></select></label><small>อ่านไฟล์เว็บไซต์เท่านั้น ไม่เพิ่มความถี่ต้นทาง</small><label>สถานะ <select data-inplay="view"><option value="live">รายงานว่ากำลังแข่ง</option><option value="all">รวมประวัติ In-Play</option></select></label><label>ค้นหาคู่ / ลีก <input data-inplay="search" type="search"></label></div><p data-inplay="status" role="status"></p><div data-inplay="scopes"></div><div data-inplay="list"></div><button type="button" data-inplay="export" disabled>Export In-Play Excel (ตามตัวกรอง)</button><div data-inplay="detail"></div>';
 const q=k=>root.querySelector('[data-inplay="'+k+'"]');let version=0,scopes=[],models=[],shown=[],selected='',timer=null;const states=new Map();
 function draw(){
  const query=q('search').value.trim().toLowerCase();
  shown=models.filter(m=>(q('view').value==='all'||m.fixture.status==='live')&&(!query||[m.fixture.a,m.fixture.b,m.fixture.league,m.fixture.country].join(' ').toLowerCase().includes(query)));
  const key=m=>JSON.stringify([m.fixture.sport,m.fixture.date,m.fixture.id]);
  if(!shown.some(m=>key(m)===selected))selected=shown.length?key(shown[0]):'';
  q('list').innerHTML='<p>พบ '+shown.length+' คู่ตามตัวกรอง · ยืนยันสถานะภายใน 60 นาที '+shown.filter(m=>m.verified).length+' คู่</p><label>เลือกคู่แข่งขัน <select data-inplay-match style="max-width:100%">'+shown.map(m=>'<option value="'+esc(key(m))+'" '+(key(m)===selected?'selected':'')+'>'+esc(inplaySportLabels[m.fixture.sport]+' · '+m.fixture.a+' – '+m.fixture.b+' · '+m.status)+'</option>').join('')+'</select></label>';
  const select=q('list').querySelector('[data-inplay-match]'),detail=q('detail');
  function pick(){selected=select.value;const m=shown.find(x=>key(x)===selected);if(m){if(!states.has(selected))states.set(selected,{});mountInplayMatch(detail,m,states.get(selected))}else detail.innerHTML='<p>ไม่มีคู่ตามตัวกรองในข้อมูลที่โหลดได้</p>'}
  select.onchange=pick;pick();q('export').disabled=!shown.length;
 }
 function invalidate(){version++;scopes=[];models=[];selected='';states.clear();q('load').disabled=false;q('scopes').innerHTML='';q('status').textContent='เงื่อนไขเปลี่ยน กรุณาโหลดข้อมูลใหม่';draw()}
 q('sport').onchange=q('date').onchange=invalidate;q('view').onchange=q('search').oninput=draw;
 q('load').onclick=async()=>{
  const run=++version,btn=q('load'),date=q('date').value,sports=q('sport').value==='all'?archiveSports:[q('sport').value],nextScopes=[],nextModels=[];btn.disabled=true;
  try{
   if(thaiMinute(date+'T00:00')===null)throw Error('วันแข่งขันไม่ถูกต้อง');
   const now=Date.now();
   for(const sport of sports){q('status').textContent='กำลังโหลด '+inplaySportLabels[sport];const r=await loadInplayScope(get,sport,date,now);if(run!==version)return;nextScopes.push(r);for(const m of r.matches)nextModels.push(m)}
   // Preserve prior successful scopes if a reload fails, visibly mark retained data.
   scopes=nextScopes.map(r=>{const prior=scopes.find(x=>x.sport===r.sport&&x.date===r.date);return prior&&(r.fixtureStatus==='unavailable'||r.archiveStatus==='unavailable')?{...prior,retained:true,fixtureStatus:r.fixtureStatus,archiveStatus:r.archiveStatus}:r});
   models=scopes.flatMap(r=>r.retained?r.matches.map(m=>({...m,verified:false,status:'คง snapshot เดิม · โหลดล่าสุดไม่สำเร็จ',archiveStatus:'unavailable'})):r.matches);
   q('scopes').innerHTML='<div style="overflow:auto"><table><thead><tr><th>กีฬา</th><th>รายการแข่ง</th><th>คลังราคา</th><th>คู่รายงาน Live / มีประวัติ</th><th>ราคา Live ที่ยังไม่เชื่อม Match ID</th></tr></thead><tbody>'+scopes.map(r=>'<tr>'+[inplaySportLabels[r.sport],r.fixtureStatus,r.archiveStatus,r.retained?'คงข้อมูลเดิม: '+r.matches.length:r.matches.length,r.fixtureStatus==='unavailable'?'ไม่ทราบ':r.unlinked].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
   q('status').textContent='ตรวจคลัง '+scopes.length+' กีฬา · ไม่ได้เรียก API ราคาเพิ่ม';draw();
  }catch(e){if(run===version)q('status').textContent=e.message||'โหลดไม่สำเร็จ'}finally{if(run===version)btn.disabled=false}
 };
 q('auto').onchange=()=>{if(timer!==null){clearInterval(timer);timer=null}const minutes=Number(q('auto').value);if(![5,15,60].includes(minutes))return;timer=setInterval(()=>{if(!root.isConnected){clearInterval(timer);timer=null;return}const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());if(!document.hidden&&q('date').value===today&&!q('load').disabled)q('load').click()},minutes*60000)};
 q('export').onclick=async()=>{const b=q('export');b.disabled=true;try{const sheets=inplaySheets(shown),X=await chartExcel();downloadChartFile(new Blob([X.workbook(sheets)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),'rallybook-in-play-'+q('date').value+'.xlsx')}catch(e){q('status').textContent=e.message||'ส่งออกไม่สำเร็จ'}finally{b.disabled=!shown.length}};
}
function mountMatchGrid(root,rows,id,state={},archiveError=false){
 root.innerHTML='<div data-match-overview style="margin-bottom:24px"></div><h2>กราฟประวัติอัตราต่อรองของแมตช์นี้</h2><p>เลือกตลาด เส้นต่อรอง ตัวเลือก และ Bookmaker · แสดงตัวเลขราคาบนทุกจุดตามเวลาที่ตรวจยืนยันได้</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,540px),1fr));gap:16px">'+Object.entries(types).map(([market,label])=>'<section style="min-width:0;border:1px solid #b8c9bf;border-radius:12px;padding:14px"><h3>'+esc(label)+'</h3><div data-match-trend="'+esc(market)+'"></div></section>').join('')+'</div>';
 const overview=root.querySelector?.('[data-match-overview]');if(overview)mountOverviewDashboard(overview,rows,id,state.__overview||(state.__overview={}),archiveError);
 for(const box of root.querySelectorAll('[data-match-trend]'))mountMatchMarket(box,box.dataset.matchTrend,rows,id,state,archiveError);
}

window.RallybookOddsHistory={latest,csv,values,trendGroups,trendSeries,trendStats,trendSVG,trendPanel,exactTime,outcomeKey,outcomesFor,overviewSeries,overviewHTML,windowTrend,windowOverview,windowBounds,thaiMinute,statsTable,viewportModel,viewportMarkup,bindViewport,chartDomain,chartExportRows,chartExportCSV,chartExportSheets,chartWorkbookSheets,batchExport,mountBatch,archivePlan,loadArchives,multiBatchExport,mountMultiArchive,qualityFixtures,qualityAudit,auditArchives,qualitySheets,tournamentMarketPhase,tournamentMarketCoverage,tournamentMarketView,tournamentMarketRollup,tournamentMarketGaps,tournamentMarketSheets,tournamentMarketGapSheets,tournamentMarketBars,mountTournamentMarketCoverage,tournamentHistoryKey,tournamentHistoryGroups,loadTournamentHistory,tournamentHistoryPeriods,tournamentHistorySheets,mountTournamentHistory,tournamentMarketApplicability,tournamentHistoryRanking,tournamentHistoryComparison,tournamentHistoryHeatmap,tournamentHistoryHeatmapHTML,tournamentHistoryAnalysisSheets,qualityRollup,qualityPeriodKey,qualityPeriods,qualityTrendSVG,qualityTrendSheets,bindQualityTrends,qualityDimensionItems,qualityDimensionPeriods,qualityDimensionPlot,qualityDimensionSheets,bindQualityDimensions,monitoringRows,monitoringSheets,monitoringAlerts,monitoringEfficiencyRows,monitoringAlertRows,mountMonitoring,primaryStatusModel,primaryStatusSheets,primaryStatusBars,mountPrimaryStatus,hourlyInplayCoverage,hourlyInplaySheets,hourlyRecoveryRows,hourlyRecoverySheets,coverageTargetModel,coverageTargetSheets,mappingDiagnosticSheets,providerEvidence,providerOverlap,overlapProviderItems,overlapSheets,providerRanking,providerOverlapPeriods,providerStrategySheets,providerStrategyHTML,recoveryCandidates,recoverySheets,chartImageSVG,outcomeCharts,tennisMatchRows,sportsMatchRows,matchHistory,mountMatchMarket,mountMatchGrid,inplayFixtures,explicitQuoteStage,historyStageRows,historyStageCounts,inplayRows,inplayLatest,inplayModel,loadInplayScope,inplaySheets,inplayMarketSummary,inplaySnapshotSets,inplayChartModel,mountInplayMarkets,mountInplayMatch,mountInplayHub,overviewMarketRows,overviewDashboardMarkup,mountOverviewDashboard};if(typeof document==='undefined'||!document.getElementById('cards')||!document.getElementById('match')||!document.getElementById('sport'))return;const $=id=>document.getElementById(id),q=new URLSearchParams(location.search);let records=[],shown=[],epoch=0,trendState={},trendMatch='',trendBookQuery='',overviewState={},lastStage='';let stage=$('stage');if(!stage){const label=document.createElement('label');label.textContent='ช่วงราคา ';stage=document.createElement('select');stage.id='stage';label.append(stage);const host=$('book').parentElement;host.parentElement.insertBefore(label,host)}stage.innerHTML='<option value="all">ทุกช่วงราคา</option><option value="inplay">In-Play ที่ยืนยัน</option><option value="prematch">ก่อนแข่งที่ยืนยัน</option><option value="unknown">ไม่ยืนยันช่วงราคา</option>';stage.value=['inplay','prematch','unknown'].includes(q.get('stage'))?q.get('stage'):'all';const stageNote=document.createElement('p');stageNote.id='history-stage-summary';$('status').parentElement.insertBefore(stageNote,$('status'));$('sport').value=['tennis','football','basketball','volleyball','badminton'].includes(q.get('sport'))?q.get('sport'):'tennis';$('date').value=q.get('date')||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
function table(rows){return '<table><thead><tr>'+head.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+values(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'}
function draw(){const selectedMatch=$('match').value,stageMode=stage.value,stageRecords=historyStageRows(records,stageMode),counts=historyStageCounts(records.filter(r=>!selectedMatch||r.matchId===selectedMatch));if(lastStage!==stageMode){trendState={};overviewState={};lastStage=stageMode}stageNote.textContent='ช่วงราคาของคู่ที่เลือก: In-Play '+counts.inplay+' · ก่อนแข่ง '+counts.prematch+' · ไม่ยืนยัน '+counts.unknown+' รายการ · ตัวกรองมีผลกับตาราง กราฟราย Bookmaker กราฟภาพรวม และ CSV/Excel ตารางด้านล่าง; Batch Export และ In-Play Center มีขอบเขตของตนเอง';if(trendBookQuery!==$('book').value){for(const v of Object.values(trendState))delete v.books;trendBookQuery=$('book').value}if(trendMatch!==selectedMatch){trendState={};overviewState={};trendMatch=selectedMatch}const filtered=stageRecords.filter(r=>(!$('match').value||r.matchId===$('match').value)&&String(r.bookmaker||'').toLowerCase().includes($('book').value.toLowerCase()));shown=($('mode').value==='latest'?latest(filtered):filtered).sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt));$('history').innerHTML=table(shown);$('status').textContent=shown.length+' รายการราคา · '+filtered.length+' บันทึกตามตัวกรอง · ไม่รวมราคาที่แหล่งไม่ส่งหรือยังยืนยันตัวตนคู่ไม่ได้';let dashboard=document.getElementById('all-market-overview');if(!dashboard){dashboard=document.createElement('section');dashboard.id='all-market-overview';dashboard.style.margin='24px 0';$('cards').parentElement.insertBefore(dashboard,$('cards'))}mountOverviewDashboard(dashboard,stageRecords,selectedMatch,overviewState);$('cards').innerHTML=Object.entries(types).map(([key,name])=>{const rows=latest(filtered.filter(r=>r.market===key));return '<section class="odds-card" style="flex:1 0 min(760px,100%);min-width:0;box-sizing:border-box"><h2>'+name+'</h2><p>'+rows.length+' ตัวเลือกที่มีหลักฐาน</p>'+trendPanel(key,stageRecords,selectedMatch)+(rows.length?'<table><thead><tr><th>Bookmaker</th><th>ช่วง / เส้น</th><th>ตัวเลือก</th><th>ราคา</th><th>เวลาตรวจ</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.bookmaker)+'</td><td>'+esc([r.period,r.unit,r.line].join(' · '))+'</td><td>'+esc(r.selection)+'</td><td><b>'+Number(r.price).toFixed(2)+'</b><small>'+esc(r.phase)+'</small></td><td>'+esc(stamp(r.checkedAt))+'<small>เวลาราคาต้นทาง '+esc(r.quotedAt||'ไม่ระบุ')+'</small><a href="'+esc(r.source)+'" target="_blank" rel="noopener">'+esc(r.provider)+'</a></td></tr>').join('')+'</tbody></table>':'<p>ไม่พบข้อมูลยืนยันจากแหล่งที่เชื่อมต่อ · จะตรวจใหม่ตามรอบงาน</p>')+'</section>'}).join('');for(const root of $('cards').querySelectorAll('[data-trend-market]'))attachTrend(root,stageRecords,selectedMatch,root.dataset.trendMarket,trendState,stageRecords,$('book').value)}
async function load(){const n=++epoch;trendState={};overviewState={};trendMatch='';records=[];if($('batch-export'))$('batch-export').innerHTML='<p>กำลังโหลดข้อมูล Batch Export…</p>';$('status').textContent='กำลังโหลดประวัติราคา…';try{const d=await window.RallybookHubCore.get('odds-history/'+$('sport').value+'/'+$('date').value+'.json.gz');if(n!==epoch)return;let loaded=d.records||[];if($('sport').value==='tennis'){try{const reg=await window.RallybookHubCore.get('daily/upcoming-registry.json');const names=Object.fromEntries(Object.values(reg.players||{}).map(p=>[p.url,p.name]));loaded=loaded.map(r=>({...r,a:String(r.a||'').split(' / ').map(u=>names[u]||u).join(' / '),b:String(r.b||'').split(' / ').map(u=>names[u]||u).join(' / ')}))}catch{}}if(n!==epoch)return;records=loaded;const ids=new Map(records.map(r=>[r.matchId,r.a+' – '+r.b]));$('match').innerHTML='<option value="">ทุกคู่ของวันที่เลือก</option>'+[...ids].map(([id,label])=>'<option value="'+esc(id)+'">'+esc(label)+'</option>').join('');if(q.get('id')){if(!ids.has(q.get('id'))){$('match').innerHTML+='<option value="'+esc(q.get('id'))+'">คู่นี้ยังไม่มีราคาที่บันทึก</option>'}$('match').value=q.get('id')}mountBatch($('batch-export'),records,$('sport').value,$('date').value,$('match').value);draw()}catch(e){if(n!==epoch)return;records=[];mountBatch($('batch-export'),[],$('sport').value,$('date').value);draw();$('status').textContent='ยังไม่มีไฟล์ประวัติราคาของวันนี้ หรือโหลดไม่สำเร็จ · '+e.message}}
for(const id of ['sport','date'])$(id).onchange=load;for(const id of ['match','mode','book'])$(id).oninput=draw;stage.onchange=draw;$('reload').onclick=load;for(const id of ['in-play-center','batch-export','multi-archive','odds-monitoring']){if(!$(id)){const section=document.createElement('section');section.id=id;section.style.cssText='border:1px solid #b8c9bf;border-radius:12px;padding:16px;margin:20px 0';$('cards').parentElement.insertBefore(section,$('cards'))}}mountInplayHub($('in-play-center'),window.RallybookHubCore.get,$('date').value,'all');mountMonitoring($('odds-monitoring'),window.RallybookHubCore.get);mountMultiArchive($('multi-archive'),window.RallybookHubCore.get,$('sport').value,$('date').value);$('csv').onclick=()=>{const u=URL.createObjectURL(new Blob([csv(shown)],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download='rallybook-odds-'+$('sport').value+'-'+$('date').value+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};load();})();
