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
const seriesKey=(r,basis)=>JSON.stringify([r.bookmaker||'ไม่ระบุ Bookmaker',r.provider||'',r.selection||'',basis==='observed'?(r.phase||'source_display'):'']);
function trendSeries(rows,basis='observed',selection='',books=null){
 const map=new Map();let excluded=0,unknownBooks=0;
 for(const r of rows){
  if(selection&&r.selection!==selection)continue;
  const book=r.bookmaker||'ไม่ระบุ Bookmaker';
  if(books&&!books.has(book))continue;
  if(!Number.isFinite(r.price)||r.price<=1)continue;
  if(!r.bookmaker||r.bookmaker==='ไม่ระบุ Bookmaker'){unknownBooks++;continue}
  const phase=r.phase||'source_display';
  // Opening/previous historical labels are not new current observations.
  const t=basis==='quoted'?exactTime(r.quotedAt):['opening','previous'].includes(phase)?null:exactTime(r.checkedAt);
  if(t===null){excluded++;continue}
  const key=seriesKey(r,basis);
  if(!map.has(key))map.set(key,{key,book,provider:r.provider||'',selection:r.selection||'',phase:basis==='observed'?phase:'',points:new Map()});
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
function colorSeries(series){return series.map((s,i)=>({...s,color:i<trendPalette.length?trendPalette[i]:'hsl('+Math.round((i*137.508)%360)+' 68% 38%)'}))}
const phaseLabel=p=>({source_display:'ราคาที่พบ',open:'ราคาเปิด',close:'ราคาปิด',opening:'ราคาเปิด',previous:'ราคาก่อนหน้า'}[p]||p);
const seriesLabel=s=>[s.book,s.selection,s.provider,s.phase?phaseLabel(s.phase):''].filter(Boolean).join(' · ');
const trendStamp=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(new Date(t));
const fmtPrice=v=>Number(v).toFixed(2);
function trendStats(s){
 const p=s.points.filter(p=>!p.conflict),first=p[0],last=p[p.length-1];
 return {count:p.length,first,last,delta:p.length>1?last.price-first.price:null,conflicts:s.points.length-p.length};
}
function trendSVG(series){
 const pts=series.flatMap(s=>s.points.filter(p=>!p.conflict));
 if(!pts.length)return '<p>ยังไม่มีจุดราคาที่มีเวลายืนยันในตัวกรองนี้</p>';
 const w=760,h=330,l=62,r=30,top=42,bottom=74,ww=w-l-r,hh=h-top-bottom;
 let t0=Infinity,t1=-Infinity,v0=Infinity,v1=-Infinity;
 for(const p of pts){t0=Math.min(t0,p.t);t1=Math.max(t1,p.t);v0=Math.min(v0,p.price);v1=Math.max(v1,p.price)}
 const pad=Math.max(.05,(v1-v0)*.12);v0=Math.max(1,v0-pad);v1+=pad;
 const x=t=>t0===t1?l+ww/2:l+(t-t0)/(t1-t0)*ww,y=v=>top+(v1-v)/(v1-v0)*hh;
 const n=v=>Number(v.toFixed(2));
 let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="กราฟประวัติราคาแยก Bookmaker ตามเวลาไทย" style="display:block;width:100%;min-width:360px;height:auto;font-size:12px;color:#163e35">';
 for(let i=0;i<=4;i++){const v=v0+(v1-v0)*i/4,yy=n(y(v));svg+='<line x1="'+l+'" x2="'+(w-r)+'" y1="'+yy+'" y2="'+yy+'" stroke="#cbd7d0"/><text x="'+(l-8)+'" y="'+(yy+4)+'" text-anchor="end" fill="currentColor">'+fmtPrice(v)+'</text>'}
 for(let i=0;i<=(t0===t1?0:4);i++){const t=t0+(t1-t0)*i/4,xx=n(x(t)),label=trendStamp(t);svg+='<line x1="'+xx+'" x2="'+xx+'" y1="'+top+'" y2="'+(top+hh)+'" stroke="#dbe4de"/><text x="'+xx+'" y="'+(top+hh+20)+'" text-anchor="'+(t0===t1?'middle':i===0?'start':i===4?'end':'middle')+'" fill="currentColor">'+esc(label.slice(0,10))+'</text><text x="'+xx+'" y="'+(top+hh+36)+'" text-anchor="'+(t0===t1?'middle':i===0?'start':i===4?'end':'middle')+'" fill="currentColor">'+esc(label.slice(11,16))+'</text>'}
 svg+='<text x="4" y="13" fill="currentColor">ราคา</text><text x="'+(l+ww/2)+'" y="'+(h-9)+'" text-anchor="middle" fill="currentColor">เวลาไทย (UTC+7)</text>';
 const labels=[];
 for(const [i,s] of series.entries()){const color=trendColor(s,i);let path='',start=true;
  for(const p of s.points){if(p.conflict){start=true;continue}path+=(start?'M':'L')+n(x(p.t))+' '+n(y(p.price))+' ';start=false}
  if(path)svg+='<path d="'+path+'" fill="none" stroke="'+color+'" stroke-width="2" stroke-dasharray="'+(s.phase==='open'?'6 4':s.phase==='close'?'2 3':'none')+'"/>';
  for(const p of s.points){if(p.conflict)continue;svg+='<circle cx="'+n(x(p.t))+'" cy="'+n(y(p.price))+'" r="3.5" fill="'+color+'" stroke="white" stroke-width=".7"><title>'+esc(seriesLabel(s)+' | '+trendStamp(p.t)+' | '+fmtPrice(p.price))+'</title></circle>';labels.push({x:n(x(p.t)),y:n(y(p.price)),price:fmtPrice(p.price),color})}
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
 return '<div data-trend-market="'+esc(market)+'" style="border-top:1px solid #b8c9bf;margin:12px 0;padding:12px 0"><h3>กราฟแนวโน้มราคา</h3><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px"><label>ช่วง / หน่วย / เส้น<select data-trend="group">'+groups.map((g,i)=>'<option value="'+i+'">'+esc([g.period,g.unit,g.line||'ไม่ระบุเส้น'].join(' · '))+'</option>').join('')+'</select></label><label>ตัวเลือก<select data-trend="selection"></select></label><label>แกนเวลา<select data-trend="basis"><option value="observed">เวลาตรวจพบราคา</option><option value="quoted">เวลาราคาต้นทางที่ยืนยัน</option></select></label></div><details><summary>เลือก Bookmaker</summary><div data-trend="books" style="display:flex;flex-wrap:wrap;gap:10px"></div></details><div data-trend="plot" style="overflow-x:auto"></div><div data-trend="legend" style="display:flex;flex-wrap:wrap;gap:8px"></div><p data-trend="note" style="font-size:13px"></p><details open><summary>สรุปแนวโน้มตาม Bookmaker</summary><div data-trend="stats" style="overflow:auto"></div></details><details><summary>ประวัติจุดราคาที่ใช้ในกราฟ</summary><div data-trend="detail" style="overflow:auto;max-height:420px"></div></details></div>';
}
function attachTrend(root,rows,matchId,market,state){
 const groups=trendGroups(rows.filter(r=>r.matchId===matchId&&r.market===market));if(!groups.length)return;
 const q=k=>root.querySelector('[data-trend="'+k+'"]'),group=q('group'),selection=q('selection'),basis=q('basis'),books=q('books');
 if(!group||!selection||!basis||!books)return;
 const old=state[market]||{};
 group.value=String(Math.max(0,groups.findIndex(g=>g.key===old.group)));basis.value=old.basis==='quoted'?'quoted':'observed';
 function options(preserve=true){
  const g=groups[Number(group.value)]||groups[0],sels=[...new Set(g.rows.map(r=>r.selection).filter(Boolean))].sort(),names=[...new Set(g.rows.map(r=>r.bookmaker||'ไม่ระบุ Bookmaker'))].sort();
  const chosen=preserve?old.selection:undefined;
  selection.innerHTML='<option value="">ทุกตัวเลือก (แยกเส้น)</option>'+sels.map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join('');
  selection.value=chosen===''?'':sels.includes(chosen)?chosen:sels[0]||'';
  const saved=preserve&&Array.isArray(old.books)?new Set(old.books):null;
  books.innerHTML=names.map(v=>'<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" value="'+esc(v)+'" '+(!saved||saved.has(v)?'checked':'')+'>'+esc(v)+'</label>').join('');
 }
 function render(){
  const g=groups[Number(group.value)]||groups[0],selected=new Set([...books.querySelectorAll('input:checked')].map(e=>e.value)),model=trendSeries(g.rows,basis.value,selection.value,selected);
  state[market]={group:g.key,selection:selection.value,basis:basis.value,books:[...selected]};
  model.series=colorSeries(model.series);
  q('plot').innerHTML=trendSVG(model.series);
  q('legend').innerHTML=model.series.map((s,i)=>'<span style="font-size:12px"><span aria-hidden="true" style="color:'+trendColor(s,i)+'">●</span> '+esc(seriesLabel(s))+'</span>').join('');
  const stats=model.series.map(s=>[s,trendStats(s)]),conflicts=stats.reduce((n,[s,t])=>n+t.conflicts,0);
  q('note').textContent=(basis.value==='observed'?'แกนเวลาเป็นเวลาที่ระบบตรวจพบ ไม่ใช่เวลาที่ราคาขยับจริง; ราคาเปิด/ปิดแยกเส้น':'แสดงเฉพาะเวลาราคาต้นทางแบบเต็มที่ระบุเขตเวลาชัดเจน')+' · '+model.excluded+' บันทึกไม่มีเวลาที่ใช้ได้ในโหมดนี้ · '+model.unknownBooks+' บันทึกไม่ทราบ Bookmaker (ไม่เชื่อมเป็นเส้น) · '+conflicts+' จุดขัดแย้งไม่วาด · เส้นเชื่อมจุดที่สังเกตได้ ไม่ใช่การคาดการณ์';
  q('stats').innerHTML=stats.length?'<table><thead><tr><th>Bookmaker / ตัวเลือก / แหล่ง</th><th>ราคาแรกที่พบ</th><th>ราคาล่าสุดที่พบ</th><th>เปลี่ยนแปลง</th><th>จำนวนจุด</th></tr></thead><tbody>'+stats.map(([s,t])=>'<tr><td>'+esc(seriesLabel(s))+'</td><td>'+ (t.first?fmtPrice(t.first.price):'—')+'</td><td>'+(t.last?fmtPrice(t.last.price):'—')+'</td><td>'+(t.delta==null?'—':(t.delta>0?'↑ +':t.delta<0?'↓ ':'→ ')+t.delta.toFixed(2))+'</td><td>'+t.count+'</td></tr>').join('')+'</tbody></table>':'<p>ยังไม่มีข้อมูลในตัวกรองนี้</p>';
  const points=model.series.flatMap(s=>s.points.filter(p=>!p.conflict).map(p=>({s,p}))).sort((a,b)=>b.p.t-a.p.t);
  q('detail').innerHTML=points.length?'<table><thead><tr><th>เวลาไทย</th><th>Bookmaker / ตัวเลือก / แหล่ง</th><th>ราคา</th><th>เวลาต้นทาง</th></tr></thead><tbody>'+points.map(({s,p})=>'<tr><td>'+esc(trendStamp(p.t))+'</td><td>'+esc(seriesLabel(s))+'</td><td>'+fmtPrice(p.price)+'</td><td>'+esc(p.record.quotedAt||'ไม่ระบุ')+'</td></tr>').join('')+'</tbody></table>':'<p>ไม่มีจุดที่วาดได้</p>';
 }
 options();
 group.onchange=()=>{options(false);render()};selection.onchange=render;basis.onchange=render;books.onchange=render;render();
}


// Reusable match-page charts: do not initialise the standalone history page
// when this script is loaded by the individual match views.
function tennisMatchRows(data,id){
 const result=[];
 for(const [market,groups] of Object.entries(data?.markets||{})){
  const checkedAt=data.retainedMarkets?.[market]?.checkedAt||data.checkedAt;
  for(const g of groups||[])for(const b of g.bookmakers||[])for(const [selection,q] of Object.entries(b.selections||{})){
   const base={matchId:id,market,period:g.period,unit:g.unit,line:g.line,bookmaker:b.name,selection,provider:data.provider,source:data.source,checkedAt};
   if(q?.price>1)result.push({...base,price:q.price,quotedAt:q.time,phase:'source_display'});
   for(const phase of ['opening','previous'])if(q?.[phase]?.price>1)result.push({...base,price:q[phase].price,quotedAt:q[phase].time,phase});
  }
 }
 return result;
}
function sportsMatchRows(row,id){
 if(!row||row.id!==id)return [];
 const result=[];
 for(const q of row.priceQuotes?.length?row.priceQuotes:row.priceInfo?[row.priceInfo]:[]){
  if(q.market!=='match_winner')continue;
  const base={matchId:id,market:q.draw>1?'1x2':'moneyline',period:'match',unit:'winner',line:'',provider:q.provider,source:q.source,checkedAt:q.checkedAt,quotedAt:q.quotedAt,phase:q.phase||'source_display'};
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
  const key=JSON.stringify([market,r.period,r.unit,lineKey(r.line),r.bookmaker,r.provider,r.selection,r.price,r.phase,r.checkedAt,r.quotedAt]);
  if(!merged.has(key))merged.set(key,row);
 }
 return {rows:[...merged.values()],archiveError};
}
function mountMatchMarket(root,market,rows,id,state={},archiveError=false){
 root.innerHTML=trendPanel(market,rows,id)+(archiveError?'<p style="font-size:13px">คลังประวัติยังโหลดไม่ได้ · ใช้เฉพาะราคาที่ตรวจพบในหน้าแมตช์นี้ (ถ้ามี)</p>':'');
 const panel=root.querySelector('[data-trend-market]');
 if(panel)attachTrend(panel,rows,id,market,state);
}
function mountMatchGrid(root,rows,id,state={},archiveError=false){
 root.innerHTML='<h2>กราฟประวัติอัตราต่อรองของแมตช์นี้</h2><p>เลือกตลาด เส้นต่อรอง ตัวเลือก และ Bookmaker · แสดงตัวเลขราคาบนทุกจุดตามเวลาที่ตรวจยืนยันได้</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,540px),1fr));gap:16px">'+Object.entries(types).map(([market,label])=>'<section style="min-width:0;border:1px solid #b8c9bf;border-radius:12px;padding:14px"><h3>'+esc(label)+'</h3><div data-match-trend="'+esc(market)+'"></div></section>').join('')+'</div>';
 for(const box of root.querySelectorAll('[data-match-trend]'))mountMatchMarket(box,box.dataset.matchTrend,rows,id,state,archiveError);
}

window.RallybookOddsHistory={latest,csv,values,trendGroups,trendSeries,trendStats,trendSVG,trendPanel,exactTime,tennisMatchRows,sportsMatchRows,matchHistory,mountMatchMarket,mountMatchGrid};if(typeof document==='undefined'||!document.getElementById('cards')||!document.getElementById('match')||!document.getElementById('sport'))return;const $=id=>document.getElementById(id),q=new URLSearchParams(location.search);let records=[],shown=[],epoch=0,trendState={},trendMatch='';$('sport').value=['tennis','football','basketball','volleyball','badminton'].includes(q.get('sport'))?q.get('sport'):'tennis';$('date').value=q.get('date')||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
function table(rows){return '<table><thead><tr>'+head.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+values(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'}
function draw(){const selectedMatch=$('match').value;if(trendMatch!==selectedMatch){trendState={};trendMatch=selectedMatch}const filtered=records.filter(r=>(!$('match').value||r.matchId===$('match').value)&&r.bookmaker.toLowerCase().includes($('book').value.toLowerCase()));shown=($('mode').value==='latest'?latest(filtered):filtered).sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt));$('history').innerHTML=table(shown);$('status').textContent=shown.length+' รายการราคา · '+filtered.length+' บันทึกตามตัวกรอง · ไม่รวมราคาที่แหล่งไม่ส่งหรือยังยืนยันตัวตนคู่ไม่ได้';$('cards').innerHTML=Object.entries(types).map(([key,name])=>{const rows=latest(filtered.filter(r=>r.market===key));return '<section class="odds-card" style="flex:1 0 min(760px,100%);min-width:0;box-sizing:border-box"><h2>'+name+'</h2><p>'+rows.length+' ตัวเลือกที่มีหลักฐาน</p>'+trendPanel(key,filtered,selectedMatch)+(rows.length?'<table><thead><tr><th>Bookmaker</th><th>ช่วง / เส้น</th><th>ตัวเลือก</th><th>ราคา</th><th>เวลาตรวจ</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.bookmaker)+'</td><td>'+esc([r.period,r.unit,r.line].join(' · '))+'</td><td>'+esc(r.selection)+'</td><td><b>'+Number(r.price).toFixed(2)+'</b><small>'+esc(r.phase)+'</small></td><td>'+esc(stamp(r.checkedAt))+'<small>เวลาราคาต้นทาง '+esc(r.quotedAt||'ไม่ระบุ')+'</small><a href="'+esc(r.source)+'" target="_blank" rel="noopener">'+esc(r.provider)+'</a></td></tr>').join('')+'</tbody></table>':'<p>ไม่พบข้อมูลยืนยันจากแหล่งที่เชื่อมต่อ · จะตรวจใหม่ตามรอบงาน</p>')+'</section>'}).join('');for(const root of $('cards').querySelectorAll('[data-trend-market]'))attachTrend(root,filtered,selectedMatch,root.dataset.trendMarket,trendState)}
async function load(){const n=++epoch;trendState={};trendMatch='';$('status').textContent='กำลังโหลดประวัติราคา…';try{const d=await window.RallybookHubCore.get('odds-history/'+$('sport').value+'/'+$('date').value+'.json.gz');if(n!==epoch)return;records=d.records;if($('sport').value==='tennis'){try{const reg=await window.RallybookHubCore.get('daily/upcoming-registry.json');const names=Object.fromEntries(Object.values(reg.players||{}).map(p=>[p.url,p.name]));records=records.map(r=>({...r,a:r.a.split(' / ').map(u=>names[u]||u).join(' / '),b:r.b.split(' / ').map(u=>names[u]||u).join(' / ')}))}catch{}}const ids=new Map(records.map(r=>[r.matchId,r.a+' – '+r.b]));$('match').innerHTML='<option value="">ทุกคู่ของวันที่เลือก</option>'+[...ids].map(([id,label])=>'<option value="'+esc(id)+'">'+esc(label)+'</option>').join('');if(q.get('id')){if(!ids.has(q.get('id'))){$('match').innerHTML+='<option value="'+esc(q.get('id'))+'">คู่นี้ยังไม่มีราคาที่บันทึก</option>'}$('match').value=q.get('id')}draw()}catch(e){if(n!==epoch)return;records=[];draw();$('status').textContent='ยังไม่มีไฟล์ประวัติราคาของวันนี้ หรือโหลดไม่สำเร็จ · '+e.message}}
for(const id of ['sport','date'])$(id).onchange=load;for(const id of ['match','mode','book'])$(id).oninput=draw;$('reload').onclick=load;$('csv').onclick=()=>{const u=URL.createObjectURL(new Blob([csv(shown)],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download='rallybook-odds-'+$('sport').value+'-'+$('date').value+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};load();})();
