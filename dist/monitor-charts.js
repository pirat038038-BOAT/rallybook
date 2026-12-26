/* Shared monitoring charts. No dependencies, no external data requests. */
(function(global){
'use strict';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* Freshness concerns active fixture observations, not historical result age. */
function freshnessModel(rows,now=Date.now(),priceSupported=true,fixtureCheckedAt=r=>r.checkedAt){
 const fixtures={fresh:0,stale:0,unknown:0},prices={fresh:0,stale:0,unknown:0,incomplete:0},active=(rows||[]).filter(r=>r&&['scheduled','live'].includes(r.status));
 const age=t=>{
  if(typeof t!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(t)||!Number.isFinite(now))return 'unknown';
  const n=Date.parse(t);
  return !Number.isFinite(n)||n>now?'unknown':now-n<=3600000?'fresh':'stale';
 };
 for(const r of active){
  fixtures[age(fixtureCheckedAt(r))]++;
  if(priceSupported){
   const p=r.prices,complete=Array.isArray(p)&&p.length===2&&p.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1);
   if(!complete)prices.incomplete++;
   else prices[age(r.priceInfo?.checkedAt)]++;
  }
 }
 return {total:active.length,excluded:(rows||[]).length-active.length,fixtures,prices,priceSupported,now:Number.isFinite(now)?new Date(now).toISOString():null};
}
function freshnessHtml(m){
 const head='<h4>Monitoring · ความสดของข้อมูล 1 ชั่วโมง</h4>';
 if(!m.total)return head+'<p>ไม่มีแมตช์รอแข่งหรือกำลังแข่งในข้อมูลที่กรอง จึงไม่ประเมินความสดเป็น 0% หรือ 100%</p>';
 const labels=(obj,includeIncomplete=false)=>[['fresh','ตรวจภายใน 1 ชั่วโมง','#1767c5'],['stale','เกิน 1 ชั่วโมง','#c53030'],['unknown','เวลาไม่ยืนยัน','#8b9199'],...(includeIncomplete?[['incomplete','ราคา A/B ไม่ครบ','#b98219']]:[])].map(([key,label,color])=>({label,color,value:obj[key]}));
 return head+'<p>ประเมิน '+esc(m.now||'—')+' · รอแข่ง/กำลังแข่ง '+m.total+' นัด · ไม่นับสถานะอื่น '+m.excluded+' นัด · เวลาอนาคตหรือไม่ระบุเขตเวลาเป็นไม่ยืนยัน</p>'+bars('เวลาตรวจข้อมูลแมตช์หลัก',labels(m.fixtures),m.total)+(m.priceSupported?bars('เวลาตรวจราคาคู่ A/B ที่บันทึก',labels(m.prices,true),m.total)+'<p>เวลา priceInfo เป็นเวลาตรวจชุดราคา ไม่รับรองเวลาต้นทางของแต่ละราคา หรือครบทุกตลาด/Bookmaker · ไม่ใช่เปอร์เซ็นต์ครอบคลุมการแข่งขันทั่วโลก</p>':'<p>ยังไม่รองรับการวัดความสดราคาในกีฬานี้</p>');
}


/* Operational target for the loaded active rows only, not worldwide or all-market coverage. */
function freshnessGroups(rows,options={}){
 const now=options.now??Date.now(),active=(rows||[]).filter(r=>r&&['scheduled','live'].includes(r.status));
 const summarize=(label,rs)=>{
  const m=freshnessModel(rs,now,true,options.fixtureCheckedAt),p=m.prices;
  const target=Math.ceil(m.total*0.8);
  return {label,total:m.total,...p,target,gap:Math.max(0,target-p.fresh),rate:m.total?100*p.fresh/m.total:null};
 };
 const group=(labelFn,keyFn)=>{
  const map=new Map();
  for(const r of active){
   const label=String(labelFn(r)||'ไม่ระบุ'),key=String(keyFn(r)||label);
   if(!map.has(key))map.set(key,{label,rows:[]});
   map.get(key).rows.push(r);
  }
  return [...map.values()].map(g=>summarize(g.label,g.rows)).sort((a,b)=>b.gap-a.gap||b.total-a.total||a.label.localeCompare(b.label));
 };
 return {overall:summarize('ทั้งหมด',active),tournaments:group(options.groupLabel||(()=>null),options.groupKey||options.groupLabel||(()=>null)),providers:group(options.providerLabel||(()=>null),options.providerLabel||(()=>null))};
}
function freshnessGroupsHtml(m){
 const head='<h4>เป้าหมายความครอบคลุมราคา A/B ที่ตรวจภายใน 1 ชั่วโมง · 80%</h4>';
 if(!m.overall.total)return head+'<p>ไม่มีแมตช์ในขอบเขตที่ประเมิน —</p>';
 const pct=r=>r.rate===null?'—':r.rate.toFixed(2)+'%';
 const graph=rs=>rs.slice(0,12).map(r=>'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.label)+'</span><b>'+pct(r)+' · '+r.fresh+'/'+r.total+'</b></div><svg role="img" aria-label="'+esc(r.label+' '+pct(r)+' เป้าหมาย 80%')+'" viewBox="0 0 300 12" preserveAspectRatio="none" style="width:100%;height:12px;display:block"><rect width="300" height="12" fill="currentColor" opacity=".12"/><rect width="'+3*r.rate+'" height="12" fill="'+(r.gap?'#c53030':'#1767c5')+'"/><line x1="240" x2="240" y1="0" y2="12" stroke="currentColor" stroke-width="2"/></svg></div>').join('');
 const table=rs=>'<div style="overflow-x:auto"><table><thead><tr>'+['กลุ่ม','แมตช์','ใหม่ ≤1ชม.','เก่า','เวลาไม่ยืนยัน','A/B ไม่ครบ','%','เป้าหมาย (นัด)','ขาดอีก (นัด)'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rs.map(r=>'<tr>'+[r.label,r.total,r.fresh,r.stale,r.unknown,r.incomplete,pct(r),r.target,r.gap].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const section=(label,rs)=>'<details><summary>'+esc(label)+' · '+rs.length+' กลุ่ม</summary>'+graph(rs)+'<p>กราฟแสดงสูงสุด 12 กลุ่มตามจำนวนที่ยังขาดเป้าหมาย · ตารางแสดงทุกกลุ่ม</p>'+table(rs)+'</details>';
 return head+graph([m.overall])+'<p>ต้องเพิ่มอีก '+m.overall.gap+' นัด จากเป้าหมาย '+m.overall.target+' / '+m.overall.total+' นัด · เส้นแนวตั้ง = 80% · นับเฉพาะแมตช์รอแข่ง/กำลังแข่งตามตัวกรอง มีราคา A/B ครบและเวลาตรวจราคาไม่เกิน 1 ชั่วโมง · ไม่ใช่ความครอบคลุมทั่วโลก ทุกตลาด หรือทุกเจ้าราคา</p>'+section('แยกตามรายการแข่งขัน',m.tournaments)+section('แยกตามแหล่งข้อมูลหลักของแมตช์ (ไม่ใช่แหล่งราคา)',m.providers);
}


/* Gap observations and last recorded check status are separate dimensions, not inferred causes. */
function priceGapModel(rows,now=Date.now()){
 const reasons={missing:0,partial:0,invalidPair:0,noTimestamp:0,invalidTimestamp:0,futureTimestamp:0,stale:0};
 const checks={failed:0,deferred:0,missing_response:0,no_price:0,ambiguous_identity:0,conflicting_response:0,invalid_identity_or_market:0,ok:0,other:0,unrecorded:0};
 let total=0,fresh=0;
 for(const r of rows||[]){
  if(!r||!['scheduled','live'].includes(r.status))continue;
  total++;
  const p=r.prices,valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>1;
  const count=Array.isArray(p)?p.slice(0,2).filter(valid).length:0;
  const t=r.priceInfo?.checkedAt;
  let reason;
  if(!count)reason='missing';
  else if(count===1)reason='partial';
  else if(p.length!==2)reason='invalidPair';
  else if(t==null||t==='')reason='noTimestamp';
  else if(typeof t!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(t)||!Number.isFinite(Date.parse(t))||!Number.isFinite(now))reason='invalidTimestamp';
  else if(Date.parse(t)>now)reason='futureTimestamp';
  else if(now-Date.parse(t)>3600000)reason='stale';
  else {fresh++;continue}
  reasons[reason]++;
  const status=r.priceCheck?.status;
  checks[typeof status!=='string'||!status.trim()?'unrecorded':Object.hasOwn(checks,status)&&!['other','unrecorded'].includes(status)?status:'other']++;
 }
 return {total,fresh,gap:total-fresh,reasons,checks};
}
function priceGapHtml(m){
 const head='<h4>วิเคราะห์ช่องว่างราคา A/B · Price Gap Diagnostics</h4>';
 if(!m.total)return head+'<p>ไม่มีแมตช์ในขอบเขตที่ประเมิน</p>';
 if(!m.gap)return head+'<p>ราคา A/B ทั้ง '+m.total+' นัดมีเวลาตรวจภายใน 1 ชั่วโมงตามเกณฑ์นี้</p>';
 const labels=(obj,defs)=>defs.map(([key,label])=>({label,value:obj[key],color:'#b98219'})).sort((a,b)=>b.value-a.value);
 const gaps=labels(m.reasons,[['missing','ไม่พบราคาที่ใช้ได้ทั้งสองฝ่าย'],['partial','มีราคาที่ใช้ได้ฝ่ายเดียว'],['invalidPair','รูปแบบคู่ราคาไม่ถูกต้อง'],['noTimestamp','ไม่มีเวลาตรวจราคา'],['invalidTimestamp','เวลาตรวจไม่ถูกต้อง / ไม่ระบุเขตเวลา'],['futureTimestamp','เวลาตรวจอยู่ในอนาคต'],['stale','ตรวจราคาเกิน 1 ชั่วโมง']]);
 const checks=labels(m.checks,[['failed','ดึงต้นทางไม่สำเร็จ'],['deferred','เลื่อนการตรวจ'],['missing_response','ต้นทางไม่ส่งแมตช์กลับ'],['no_price','ต้นทางยังไม่มีราคาครบ'],['ambiguous_identity','ระบุตัวแมตช์ไม่ชัดเจน'],['conflicting_response','ข้อมูลต้นทางขัดแย้ง'],['invalid_identity_or_market','แมตช์หรือตลาดยังไม่ยืนยัน'],['ok','บันทึกสถานะ ok'],['other','สถานะอื่น'],['unrecorded','ไม่มีบันทึกสถานะการตรวจ']]);
 return head+'<p>ยังไม่ผ่านเกณฑ์ความสด A/B '+m.gap+' / '+m.total+' นัด · แต่ละแมตช์นับหนึ่งครั้งในแต่ละกราฟ · สองกราฟใช้ฐานเดียวกัน ห้ามนำยอดมาบวกกัน</p>'+bars('ลักษณะช่องว่างที่สังเกตได้',gaps,m.gap)+bars('สถานะ priceCheck ที่บันทึกในแมตช์ที่ยังไม่ผ่าน',checks,m.gap)+'<p>สถานะการตรวจเป็นหลักฐานที่บันทึกไว้ ไม่รับรองว่าเป็นสาเหตุล่าสุดของช่องว่าง · ไม่อนุมานว่า API หมดโควตา หรือแหล่งข้อมูลล่ม หากไม่มีหลักฐาน · ไม่ใช่จำนวน API requests</p>';
}

function dailyModel(rows,options={}){
 const counts={scheduled:0,live:0,completed:0,other:0},outcomes={a:0,b:0,draw:0,unconfirmed:0},prices={priced:0,partial:0,missing:0,priceUnknown:0},groups=new Map();
 const supported=options.priceSupported!==false;
 const now=options.now??Date.now();
 for(const r of rows){
  const state=['scheduled','live','completed'].includes(r.status)?r.status:'other';counts[state]++;
  if(state==='completed'){
   const conflict=Array.isArray(r.sourceConflicts)?r.sourceConflicts.length>0:!!r.sourceConflicts;
   const winner=r.winner;
   outcomes[conflict?'unconfirmed':winner===1?'a':winner===2?'b':winner==='draw'?'draw':'unconfirmed']++;
  }
  const price=typeof options.priceState==='function'?options.priceState(r):'priceUnknown';
  prices[supported&&Object.hasOwn(prices,price)?price:'priceUnknown']++;
  const name=String(options.groupLabel?.(r)||'ไม่ระบุรายการ'),key=String(options.groupKey?.(r)||name);
  const item=groups.get(key)||{label:name,value:0};item.value++;groups.set(key,item);
 }
 const sorted=[...groups.values()].sort((a,b)=>b.value-a.value||a.label.localeCompare(b.label));
 const top=sorted.slice(0,12);if(sorted.length>12)top.push({label:'รายการอื่น '+(sorted.length-12)+' รายการ',value:sorted.slice(12).reduce((n,r)=>n+r.value,0)});
 return {...(options.sport==='basketball'?{sport:options.sport}:{}),total:rows.length,counts,outcomes,prices,tournaments:top,tournamentCount:sorted.length,priceSupported:supported,freshness:options.freshness===true?freshnessModel(rows,now,supported,options.fixtureCheckedAt):null,priceTarget:options.freshness===true&&supported?freshnessGroups(rows,{...options,now}):null,priceGap:options.freshness===true&&supported?priceGapModel(rows,now):null};
}
function bars(title,items,denominator,unit='แมตช์'){
 const max=Math.max(1,Number.isFinite(denominator)?denominator:0,...items.map(r=>r.value));
 return '<section style="margin:12px 0;min-width:0"><h4>'+esc(title)+'</h4>'+items.map(r=>'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.label)+'</span><strong>'+r.value.toLocaleString('th-TH')+' '+esc(unit)+(denominator>0?' · '+(100*r.value/denominator).toFixed(1)+'%':'')+'</strong></div><svg role="img" aria-label="'+esc(r.label+' '+r.value+' '+unit)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px;display:block"><rect width="300" height="10" fill="currentColor" opacity=".10" rx="2"/><rect width="'+300*r.value/max+'" height="10" fill="'+(r.color||'#3973b6')+'" rx="2"/></svg></div>').join('')+'</section>';
}
function dailyHtml(model,date){
 if(!model.total)return '<h3>กราฟติดตามการแข่งขัน</h3><p>ยังไม่มีรายการในชุดข้อมูลตามตัวกรองนี้ ไม่ได้หมายความว่าไม่มีการแข่งขันจริง</p>';
 const labels=(obj,keys)=>keys.map(([k,label,color])=>({label,value:obj[k],color}));
 const status=bars('สถานะการแข่งขัน',labels(model.counts,[['scheduled','รอแข่งขัน','#7b8794'],['live','กำลังแข่ง ณ เวลาตรวจ','#b98219'],['completed','จบการแข่งขัน','#3973b6'],['other','อื่น ๆ / รอตรวจสอบ','#a4a4a4']]),model.total);
 const result=bars('ผลการแข่งขันที่จบแล้ว',labels(model.outcomes,[['a','ฝ่าย A ชนะ','#1767c5'],['b','ฝ่าย B ชนะ','#c53030'],...(model.sport==='basketball'?[]:[['draw','เสมอ','#8b9199']]),['unconfirmed','ผลยังไม่ยืนยัน','#b98219']]),model.counts.completed);
 const price=model.priceSupported?bars('ความครบถ้วนราคา A/B ที่บันทึกได้',labels(model.prices,[['priced','มีราคาทั้งสองฝ่าย','#3973b6'],['partial','มีราคาฝ่ายเดียว','#b98219'],['missing','ไม่พบราคา','#c53030'],['priceUnknown','ไม่ทราบ / ไม่ยืนยัน','#8b9199']]),model.total)+'<p>จำนวนราคา A/B ไม่ใช่การยืนยันว่าครบทุกตลาด ทุก Bookmaker หรือราคาใหม่ภายในหนึ่งชั่วโมง</p>':'<p>กีฬานี้ยังไม่รองรับข้อมูลราคา จึงไม่แสดงเป็นราคา 0%</p>';
 return '<h3>กราฟติดตามการแข่งขัน · '+esc(date||'')+'</h3><p>ตามตัวกรองตารางเดียวกัน · '+model.total+' แมตช์ · '+model.tournamentCount+' รายการ · ข้อมูลเฉพาะที่โหลดได้</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px">'+status+result+'</div>'+price+(model.freshness?freshnessHtml(model.freshness):'')+(model.priceTarget?freshnessGroupsHtml(model.priceTarget):'')+(model.priceGap?priceGapHtml(model.priceGap):'')+bars('จำนวนแมตช์แยกตามรายการ (12 รายการแรกตามจำนวน)',model.tournaments,model.total);
}
// Shared team history model: a selected identity, never team-name matching.
// Score units are explicit; compare only a sport's own final-score scale.

/* A/B ordering alone does not establish home/away. Only bound football evidence is supported. */
function verifiedVenue(r,side,sport){
 if(sport!=='football'||(side!==0&&side!==1))return 'unknown';
 const m=r?.matchMetadata,known=v=>typeof v==='string'&&/^\d+$/.test(v)&&!/^0+$/.test(v);
 if(!m||r.provider!=='ESPN'||m.provider!=='ESPN'||r.id!=='espn-football-'+m.eventId||typeof r.start!=='string'||!r.start||m.start!==r.start||m.homeAwayVerified!==true||!Array.isArray(m.teamIds)||m.teamIds.length!==2||!m.teamIds.every(known)||m.teamIds[0]===m.teamIds[1]||m.teamIds[0]!==String(r.aId)||m.teamIds[1]!==String(r.bId))return 'unknown';
 return m.neutralSite===true?'neutral':m.neutralSite===false?(side===0?'home':'away'):'unknown';
}
function venueFormModel(points,unit){
 const groups=[['home','เหย้า'],['away','เยือน'],['neutral','สนามกลาง'],['unknown','ยังไม่ยืนยันสนาม']].map(([key,label])=>{
  const ps=(points||[]).filter(p=>['win','draw','loss'].includes(p?.outcome)&&(key==='unknown'?!['home','away','neutral'].includes(p.venue):p.venue===key));
  const counts={win:0,draw:0,loss:0};ps.forEach(p=>counts[p.outcome]++);
  const scored=ps.filter(p=>Number.isSafeInteger(p.scored)&&p.scored>=0&&Number.isSafeInteger(p.allowed)&&p.allowed>=0);
  return {key,label,played:ps.length,...counts,winRate:ps.length?100*counts.win/ps.length:null,scored:scored.length,avgFor:scored.length?scored.reduce((n,p)=>n+p.scored,0)/scored.length:null,avgAgainst:scored.length?scored.reduce((n,p)=>n+p.allowed,0)/scored.length:null};
 });
 const total=groups.reduce((n,g)=>n+g.played,0),unknown=groups[3].played;
 return {groups,unit,total,verified:total-unknown,unknown};
}
function venueFormHtml(m){
 const head='<h4>เปรียบเทียบฟอร์มเหย้า / เยือน / สนามกลาง</h4>';
 if(!m.total)return head+'<p>ยังไม่มีผลยืนยันตามตัวกรอง</p>';
 const fmt=v=>v===null?'—':v.toFixed(2),pct=v=>v===null?'—':fmt(v)+'%';
 const table='<div class="scroll"><table><thead><tr>'+['สนาม','แข่ง','ชนะ','เสมอ','แพ้','Win Rate %',...(m.unit?['มีคู่สกอร์','ได้เฉลี่ย','เสียเฉลี่ย']:[])].map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+m.groups.map(g=>'<tr>'+[g.label,g.played,g.win,g.draw,g.loss,pct(g.winRate),...(m.unit?[g.scored,fmt(g.avgFor),fmt(g.avgAgainst)]:[])].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const rows=m.groups.slice(0,3),chart=rows.map(g=>{
  if(!g.played)return '<p>'+esc(g.label)+' · ไม่มีข้อมูลยืนยัน (—)</p>';
  return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between"><span>'+esc(g.label)+' ('+g.played+' นัด)</span><strong>'+pct(g.winRate)+'</strong></div><svg role="img" aria-label="'+esc(g.label+' Win Rate '+pct(g.winRate))+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px"><rect width="300" height="10" fill="currentColor" opacity=".12"/><rect width="'+3*g.winRate+'" height="10" fill="#1767c5"/></svg></div>';
 }).join('');
 return head+'<p>ยืนยันประเภทสนาม '+m.verified+' / '+m.total+' นัด ('+(100*m.verified/m.total).toFixed(2)+'%) · ไม่ยืนยัน '+m.unknown+' นัด · ใช้รหัสทีมและแมตช์ตรงกับ ESPN พร้อมสถานะสนามกลางที่ระบุชัดเจน · อัตราชนะหารด้วยผลยืนยันในแต่ละกลุ่ม รวมเสมอ · ไม่ถือฝ่าย A เป็นเหย้าโดยอัตโนมัติ</p>'+(m.verified?chart+scoreAverageHtml(rows.map(g=>({...g,key:g.label})),m.unit):'<p>ยังไม่มีหลักฐานสนามเพียงพอสำหรับกราฟเปรียบเทียบ</p>')+table;
}


// Strict 21-point best-of-three sample; other formats remain unclassified.
function badmintonGameModel(rows,key){
 const games=[0,1,2].map(()=>({played:0,win:0,for:0,against:0}));
 const results={'2:0':0,'2:1':0,'0:2':0,'1:2':0}, seen=new Map(), conflicts=new Set();
 let eligible=0,valid=0,comeback=0,comebackWins=0,deuce=0,deuceWins=0; const situations={firstGameWon:{played:0,win:0},straight:{played:0,win:0},deciding:{played:0,win:0},closeGame:{played:0,win:0}}; const excluded={conflict:0,nonRegular:0,missing:0,invalid:0,mismatch:0}; const points=[];
 const n=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:typeof v==='string'&&/^\d+$/.test(v)&&Number.isSafeInteger(Number(v))?Number(v):null;
 for(const r of rows||[]){
  if(!key||!r?.id||!(r.aKey===key||r.bKey===key))continue;
  const fingerprint=JSON.stringify([r.aKey,r.bKey,r.status,r.statusDetail,r.winner,r.score,r.periodScores,r.sourceConflicts,r.periodScoreConflict,r.date,r.start,r.competition,r.discipline]);
  if(seen.has(r.id)&&seen.get(r.id).fingerprint!==fingerprint)conflicts.add(r.id);
  else seen.set(r.id,{r,fingerprint});
 }
 for(const [id,{r}] of seen){
  if(r.status!=='completed')continue;
  eligible++;
  if(conflicts.has(id)||r.periodScoreConflict||r.aKey===r.bKey||(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:!!r.sourceConflicts)){excluded.conflict++;continue} if(/retir|walkover|walk.over|withdraw|abandon|cancel|awarded|default/i.test(r.statusDetail||'')){excluded.nonRegular++;continue}
  const side=r.aKey===key?0:1,p=r.periodScores;
  if(!Array.isArray(p)||p.length!==2||!p.every(Array.isArray)||p[0].length!==p[1].length||![2,3].includes(p[0].length)){excluded.missing++;continue}
  const pairs=p[side].map((v,i)=>[n(v),n(p[1-side][i])]);
  if(!pairs.every(([a,b])=>{if(a===null||b===null)return false;const hi=Math.max(a,b),lo=Math.min(a,b);return hi<=30&&((hi===21&&lo<=19)||(hi>21&&hi<30&&hi-lo===2)||(hi===30&&[28,29].includes(lo))) })){excluded.invalid++;continue}
  let w=0,l=0,ok=true;
  pairs.forEach(([a,b],i)=>{if(w===2||l===2)ok=false;if(a>b)w++;else l++});
  if(!ok||!(w===2||l===2)||!Array.isArray(r.score)||r.score.length!==2||n(r.score[side])!==w||n(r.score[1-side])!==l||r.winner!==(w===2?side+1:2-side)){excluded.mismatch++;continue}
  valid++;results[w+':'+l]++;points.push({id,date:r.date,start:r.start,for:pairs.reduce((t,p)=>t+p[0],0),against:pairs.reduce((t,p)=>t+p[1],0),outcome:w===2?'win':'loss',competition:r.competition||'',discipline:r.discipline||'',games:pairs.length,firstWin:pairs[0][0]>pairs[0][1]});
  const matchGroup=pairs.length===2?situations.straight:situations.deciding;matchGroup.played++;matchGroup.win+=Number(w===2);
  if(pairs[0][0]>pairs[0][1]){situations.firstGameWon.played++;situations.firstGameWon.win+=Number(w===2)}
  if(pairs[0][0]<pairs[0][1]){comeback++;if(w===2)comebackWins++}
  pairs.forEach(([a,b],i)=>{const g=games[i];g.played++;g.win+=Number(a>b);g.for+=a;g.against+=b;if(Math.abs(a-b)<=3){situations.closeGame.played++;situations.closeGame.win+=Number(a>b)}if(Math.min(a,b)>=20){deuce++;deuceWins+=Number(a>b)}});
 }
 points.sort((a,b)=>(Date.parse(a.start)||0)-(Date.parse(b.start)||0)||String(a.id).localeCompare(String(b.id))); return {eligible,valid,excluded,points,results,games:games.map(g=>({...g,winRate:g.played?100*g.win/g.played:null,avgFor:g.played?g.for/g.played:null,avgAgainst:g.played?g.against/g.played:null})),comeback,comebackWins,deuce,deuceWins,situations};
}

function badmintonPointsHtml(m){
 const e=m.excluded,p=m.points.slice(-25),fmt=v=>v.toFixed(2);
 const note='<p>สกอร์ไม่ครบ '+e.missing+' · ผิดรูปแบบ '+e.invalid+' · ผลไม่ตรงคะแนน '+e.mismatch+' · ขัดแย้ง '+e.conflict+' · ผลไม่ปกติ '+e.nonRegular+'</p>';
 if(!p.length)return note;
 const avg=k=>m.points.reduce((t,r)=>t+r[k],0)/m.valid;
 const w=Math.max(360,p.length*76+50),h=110,top=25,left=35,max=Math.max(1,...p.flatMap(r=>[r.for,r.against])),y=v=>top+h-h*v/max;
 let svg='<svg role="img" aria-label="คะแนนรวมรายแมตช์" viewBox="0 0 '+w+' 175" style="width:100%;min-width:'+w+'px">';
 p.forEach((r,i)=>{const x=left+(i+.5)*(w-left-10)/p.length;[[r.for,-22,'#1767c5'],[r.against,2,'#c53030']].forEach(([v,dx,c])=>{svg+='<rect x="'+(x+dx)+'" y="'+y(v)+'" width="20" height="'+(h*v/max)+'" fill="'+c+'"/><text x="'+(x+dx+10)+'" y="'+(y(v)-4)+'" font-size="10" text-anchor="middle" fill="currentColor">'+v+'</text>'});svg+='<text x="'+x+'" y="153" font-size="10" text-anchor="middle" fill="currentColor">'+esc(String(r.date||'').slice(5))+'</text>'});
 return note+'<h5>คะแนนรวมต่อแมตช์ · ล่าสุด '+p.length+' นัด</h5><p>น้ำเงิน = ได้ · แดง = เสีย · เฉลี่ย '+fmt(avg('for'))+' / '+fmt(avg('against'))+' · ผลต่าง '+fmt(avg('for')-avg('against'))+'</p><div style="overflow-x:auto">'+svg+'</svg></div>';
}



 // Classify only explicit level labels; event names alone are insufficient evidence.
function badmintonLevel(name){
 const t=String(name||'').normalize('NFKC').toLowerCase();
 const superLevel=t.match(/\bsuper\s*[- ]?\s*(1000|750|500|300|100)\b/);
 if(superLevel)return 'Super '+superLevel[1];
 if(/\bworld tour finals\b/.test(t))return 'World Tour Finals';
 if(/\bworld junior championships?\b/.test(t))return 'World Junior Championships';
 if(/\bworld championships?\b/.test(t))return 'World Championships';
 if(/\bolympic games\b/.test(t))return 'Olympic Games';
 for(const [pattern,label] of [[/\bthomas cup\b/,'Thomas Cup'],[/\buber cup\b/,'Uber Cup'],[/\bsudirman cup\b/,'Sudirman Cup'],[/\binternational challenge\b/,'International Challenge'],[/\binternational series\b/,'International Series'],[/\bfuture series\b/,'Future Series']])if(pattern.test(t))return label;
 return 'ไม่ยืนยันระดับ';
}

function badmintonGroups(m,field){
 const groups=new Map();
 for(const p of m.points){
  const label=field==='level'?badmintonLevel(p.competition):String(p[field]||'ไม่ระบุ');
  if(!groups.has(label))groups.set(label,{label,played:0,win:0,for:0,against:0});
  const g=groups.get(label);g.played++;g.win+=Number(p.outcome==='win');g.for+=p.for;g.against+=p.against;
 }
 return [...groups.values()].sort((a,b)=>b.played-a.played||a.label.localeCompare(b.label));
}


function badmintonRateChart(title,rows){
 return '<h5>'+esc(title)+'</h5>'+rows.map(r=>{
  const rate=r.played?100*r.win/r.played:null;
  return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.label)+'</span><strong>'+(rate===null?'—':rate.toFixed(2)+'% ('+r.win+'/'+r.played+')')+'</strong></div><svg role="img" aria-label="'+esc(r.label+' '+(rate===null?'ไม่มีข้อมูล':rate.toFixed(2)+'%'))+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px"><rect width="300" height="10" fill="currentColor" opacity=".1"/>'+(rate===null?'':'<rect width="'+3*rate+'" height="10" fill="#1767c5"/>')+'</svg></div>';
 }).join('')+'<p>สเกลคงที่ 0–100% · — ไม่มีตัวอย่าง</p>';
}
function badmintonDifferenceChart(groups){
 if(!groups.length)return '';
 const data=groups.map(g=>({label:g.label,value:(g.for-g.against)/g.played}));
 const max=Math.max(1,...data.map(r=>Math.abs(r.value)));
 return '<h5>ผลต่างคะแนนเฉลี่ยตามระดับ</h5><p>แดง = ติดลบ · น้ำเงิน = บวก · เส้นกลาง = 0</p>'+data.map(r=>{
  const width=150*Math.abs(r.value)/max,x=r.value<0?150-width:150;
  return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.label)+'</span><strong>'+(r.value>0?'+':'')+r.value.toFixed(2)+'</strong></div><svg role="img" aria-label="'+esc(r.label+' '+r.value.toFixed(2))+'" viewBox="0 0 300 12" preserveAspectRatio="none" style="width:100%;height:12px"><rect width="300" height="12" fill="currentColor" opacity=".1"/><rect x="'+x+'" width="'+width+'" height="12" fill="'+(r.value<0?'#c53030':'#1767c5')+'"/><line x1="150" x2="150" y1="0" y2="12" stroke="currentColor"/></svg></div>';
 }).join('')+'<p>ช่วงสเกลสมมาตร ±'+max.toFixed(2)+' คะแนน</p>';
}

function badmintonLevelCharts(m){
 const groups=badmintonGroups(m,'level');
 if(!groups.length)return '';
 const counts=groups.map(g=>({label:g.label,value:g.played,color:'#3973b6'}));
 const averages=groups.map(g=>({key:g.label,played:g.played,scored:g.played,avgFor:g.for/g.played,avgAgainst:g.against/g.played}));
 return bars('จำนวนแมตช์ตามระดับการแข่งขัน',counts,m.valid)+badmintonRateChart('อัตราชนะตามระดับการแข่งขัน',groups)+scoreAverageHtml(averages,'คะแนน')+badmintonDifferenceChart(groups);
}

function badmintonGroupsHtml(m){
 if(!m.valid)return '';
 const table=(field,title)=>'<h5>'+title+'</h5><div style="overflow-x:auto"><table><thead><tr><th>รายการ</th><th>แข่ง</th><th>ชนะ</th><th>ชนะ %</th><th>คะแนนได้เฉลี่ย</th><th>คะแนนเสียเฉลี่ย</th></tr></thead><tbody>'+badmintonGroups(m,field).map(g=>'<tr><td>'+esc(g.label)+'</td><td>'+g.played+'</td><td>'+g.win+'</td><td>'+(100*g.win/g.played).toFixed(2)+'</td><td>'+(g.for/g.played).toFixed(2)+'</td><td>'+(g.against/g.played).toFixed(2)+'</td></tr>').join('')+'</tbody></table></div>';
 const windows=[5,10,15,20,25,50].map(n=>({label:String(n),rows:m.points.slice(-n)}));windows.push({label:'ทั้งหมด',rows:m.points});
 const rows=windows.map(({label,rows})=>{const wins=rows.filter(p=>p.outcome==='win').length;return '<tr><td>'+label+'</td><td>'+rows.length+'</td><td>'+wins+'</td><td>'+(100*wins/rows.length).toFixed(2)+'</td><td>'+(rows.reduce((a,p)=>a+p.for,0)/rows.length).toFixed(2)+'</td><td>'+(rows.reduce((a,p)=>a+p.against,0)/rows.length).toFixed(2)+'</td></tr>'});
 return '<h5>ฟอร์มย้อนหลัง · เฉพาะแมตช์ที่สกอร์รายเกมครบ</h5><table><thead><tr><th>ย้อนหลัง</th><th>ตัวอย่างจริง</th><th>ชนะ</th><th>ชนะ %</th><th>คะแนนได้เฉลี่ย</th><th>คะแนนเสียเฉลี่ย</th></tr></thead><tbody>'+rows.join('')+'</tbody></table>'+table('competition','ผลงานแยกตามทัวร์นาเมนต์')+table('discipline','ผลงานแยกตามประเภทการแข่งขัน')+table('level','ผลงานแยกตามระดับที่ระบุชัดเจน')+'<p>ระดับที่ไม่ระบุในชื่อรายการจะไม่ถูกคาดเดา</p>'+badmintonLevelCharts(m);
}

function badmintonGameHtml(m){
 const rate=(w,t)=>t?(100*w/t).toFixed(2)+'% ('+w+'/'+t+')':'—';
 return '<h4>แบดมินตัน · วิเคราะห์รายเกม (21 คะแนน)</h4><p>แมตช์ที่ตรวจสอบสกอร์ครบ '+m.valid+' / '+m.eligible+' · ไม่รวมสกอร์ที่ไม่สอดคล้องกับรูปแบบนี้</p>'+
 (m.valid?bars('ผลการแข่งขันแยกสกอร์',Object.entries(m.results).map(([label,value])=>({label,value,color:label.startsWith('2')?'#1767c5':'#c53030'})),m.valid):'')+
 '<table><thead><tr><th>เกม</th><th>ชนะ</th><th>คะแนนได้เฉลี่ย</th><th>คะแนนเสียเฉลี่ย</th></tr></thead><tbody>'+m.games.map((g,i)=>'<tr><td>'+(i+1)+'</td><td>'+rate(g.win,g.played)+'</td><td>'+(g.avgFor?.toFixed(2)??'—')+'</td><td>'+(g.avgAgainst?.toFixed(2)??'—')+'</td></tr>').join('')+'</tbody></table>'+badmintonRateChart('อัตราชนะรายเกม',m.games.map((g,i)=>({...g,label:'Game '+(i+1)})))+badmintonRateChart('อัตราชนะในสถานการณ์เฉพาะ',[{label:'Comeback',played:m.comeback,win:m.comebackWins},{label:'Deuce',played:m.deuce,win:m.deuceWins}])+
 '<p>พลิกชนะหลังแพ้เกมแรก: '+rate(m.comebackWins,m.comeback)+' · ชนะเกมดิวซ์: '+rate(m.deuceWins,m.deuce)+'</p>'+badmintonRateChart('ประสิทธิภาพตามรูปแบบการแข่งขัน',[{label:'ชนะทั้งแมตช์หลังชนะเกมแรก',...m.situations.firstGameWon},{label:'ชนะในแมตช์จบ 2 เกม',...m.situations.straight},{label:'ชนะในแมตช์ตัดสินเกม 3',...m.situations.deciding},{label:'ชนะเกมสูสี (ต่างไม่เกิน 3 คะแนน)',...m.situations.closeGame}])+'<p>สามตัวแรกใช้จำนวนแมตช์เป็นฐาน ส่วนเกมสูสีใช้จำนวนเกม · กลุ่มอาจทับซ้อนกัน</p>'+badmintonPointsHtml(m)+badmintonGroupsHtml(m);
}


 // An archive participant can be a singles athlete or a doubles pair.
function badmintonProfile(rows,key,cutoff){
 const at=Date.parse(cutoff),names=new Set(),disciplines=new Set(),sources=new Set(),seen=new Set();
 const scope=(rows||[]).filter(r=>key&&r?.aKey!==r?.bKey&&(r.aKey===key||r.bKey===key)&&Number.isFinite(at)&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<at);
 for(const r of scope){
  const side=r.aKey===key?0:1,name=side===0?r.a:r.b;
  if(name)names.add(String(name));if(r.discipline)disciplines.add(String(r.discipline));if(r.provider)sources.add(String(r.provider));if(r.id)seen.add(r.id);
 }
 const h=historyModel(scope,key,'badminton'),g=h.badminton;
 return {known:!!key,aliases:[...names].sort(),disciplines:[...disciplines].sort(),sources:[...sources].sort(),records:seen.size,played:h.total,wins:h.counts.win,losses:h.counts.loss,gameSamples:g.valid,first:h.points[0]?.date||null,last:h.points.at(-1)?.date||null,winRate:h.total?100*h.counts.win/h.total:null};
}
function badmintonProfileHtml(p,name,ranking=null){
 const cell=(label,v)=>'<tr><th>'+esc(label)+'</th><td>'+esc(v??'—')+'</td></tr>';
 return '<h4>'+esc(name||'ไม่ระบุ')+'</h4><table><tbody>'+cell('ชื่อที่พบในคลัง',p.aliases.join(' / ')||null)+cell('ประเภทการแข่งขัน',p.disciplines.join(' / ')||null)+cell('แหล่งข้อมูล',p.sources.join(' / ')||null)+cell('รายการในคลังก่อนวันเวลาแข่งขัน',p.records)+cell('ชนะ / แพ้ (ผลยืนยัน)',p.wins+' / '+p.losses)+cell('อัตราชนะ',p.winRate===null?null:p.winRate.toFixed(2)+'%')+cell('แมตช์ที่มีคะแนนรายเกมครบ',p.gameSamples)+cell('ช่วงผลที่พบ',p.first?p.first+' – '+p.last:null)+cell('อันดับ BWF ณ วันแข่ง',ranking?ranking.rank+' · '+ranking.points+' คะแนน · เผยแพร่ '+ranking.publishedDate:null)+cell('วันเกิด / สัญชาติ / ส่วนสูง',null)+'</tbody></table><p>ข้อมูลนี้มาจากคลังแมตช์ ไม่ใช่ประวัติอาชีพทั้งหมด · ประเภทคู่แสดงตามหน่วยคู่แข่งขัน ไม่อนุมานสมาชิกหรืออันดับจากชื่อ</p>';
}
function badmintonProfileComparison(rows,aKey,bKey,a,b,cutoff,ranks=[]){
 return '<h3>โปรไฟล์จากคลังการแข่งขัน · A/B</h3><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px"><section>'+badmintonProfileHtml(badmintonProfile(rows,aKey,cutoff),a,ranks?.[0])+'</section><section>'+badmintonProfileHtml(badmintonProfile(rows,bKey,cutoff),b,ranks?.[1])+'</section></div>';
}


function badmintonRankHistory(rows,key){
 const byId=new Map(),conflicts=new Set();
 const valid=(r,day)=>{
  const diff=(Date.parse(day+'T00:00:00Z')-Date.parse(r?.publishedDate+'T00:00:00Z'))/86400000;
  return r&&Number.isSafeInteger(r.rank)&&r.rank>0&&Number.isSafeInteger(r.points)&&r.points>=0&&Number.isInteger(diff)&&diff>0&&diff<=14&&r.ageDays===diff;
 };
 for(const row of rows||[]){
  if(!row?.id||!key||row.aKey===row.bKey||![row.aKey,row.bKey].includes(key)||row.status!=='completed')continue;
  if(Array.isArray(row.sourceConflicts)?row.sourceConflicts.length:!!row.sourceConflicts){conflicts.add(row.id);continue}
  if(![1,2].includes(row.winner))continue;
  const side=row.aKey===key?0:1,a=row.bwfRanks?.[side],b=row.bwfRanks?.[1-side],av=valid(a,row.date),bv=valid(b,row.date);
  const p={id:row.id,date:row.date,start:row.start,own:av?a.rank:null,opponent:bv?b.rank:null,ownPoints:av?a.points:null,opponentPoints:bv?b.points:null,outcome:row.winner===side+1?'win':'loss'};
  const fingerprint=JSON.stringify([p,side===0?row.bKey:row.aKey]);
  if(byId.has(row.id)&&byId.get(row.id).fingerprint!==fingerprint)conflicts.add(row.id);
  else byId.set(row.id,{p,fingerprint});
 }
 return [...byId].filter(([id])=>!conflicts.has(id)).map(([,v])=>v.p).sort((a,b)=>(Date.parse(a.start)||0)-(Date.parse(b.start)||0)||String(a.id).localeCompare(String(b.id)));
}
function badmintonRankBuckets(rows,field='opponent'){
 const ranges=[[1,10],[11,25],[26,50],[51,100],[101,200],[201,500],[501,Infinity]];
 const groups=ranges.map(([min,max])=>({label:max===Infinity?'501+':min+'–'+max,min,max,played:0,win:0}));
 const unknown={label:'ไม่ทราบอันดับ',played:0,win:0};
 for(const p of rows){const g=groups.find(x=>p[field]>=x.min&&p[field]<=x.max)||unknown;g.played++;g.win+=Number(p.outcome==='win')}
 return [...groups,unknown];
}
function badmintonRankPerformanceHtml(rows){
 const known=rows.filter(r=>r.own!==null&&r.opponent!==null),groups=[{label:'คู่แข่งอันดับดีกว่า',played:0,win:0},{label:'อันดับเท่ากัน',played:0,win:0},{label:'คู่แข่งอันดับต่ำกว่า',played:0,win:0}];
 for(const r of known){const g=groups[r.opponent<r.own?0:r.opponent===r.own?1:2];g.played++;g.win+=Number(r.outcome==='win')}
 return badmintonRateChart('อัตราชนะตามช่วงอันดับคู่แข่ง',badmintonRankBuckets(rows))+badmintonRateChart('อัตราชนะตามช่วงอันดับตัวเอง',badmintonRankBuckets(rows,'own'))+badmintonRateChart('ผลงานเทียบอันดับตัวเองกับคู่แข่ง',groups)+'<p>คู่ที่ยืนยันอันดับทั้งสองฝ่าย '+known.length+' / '+rows.length+' นัด</p>';
}
function badmintonRankingPointsHtml(rows){
 const p=rows.slice(-25),head='<h4>คะแนนสะสม BWF ณ วันแข่ง</h4>';
 if(!p.some(r=>r.ownPoints!==null||r.opponentPoints!==null))return head+'<p>ยังไม่มีคะแนนสะสมที่ยืนยันได้</p>';
 const w=Math.max(360,p.length*90+55),max=Math.max(1,...p.flatMap(r=>[r.ownPoints??0,r.opponentPoints??0])),y=v=>25+120*(1-v/max),x=i=>40+(i+.5)*(w-50)/p.length;
 let svg='<svg role="img" aria-label="คะแนนสะสม BWF ย้อนหลัง" viewBox="0 0 '+w+' 190" style="width:100%;min-width:'+w+'px">';
 for(const [k,color] of [['ownPoints','#1767c5'],['opponentPoints','#c53030']]){
  let prev=null;
  p.forEach((r,i)=>{const v=r[k];if(v===null){prev=null;return}const px=x(i),py=y(v);if(prev)svg+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'"/>';svg+='<circle cx="'+px+'" cy="'+py+'" r="3" fill="'+color+'"/><text x="'+px+'" y="'+(py+(k==='ownPoints'?-6:13))+'" fill="'+color+'" font-size="10" text-anchor="middle">'+v+'</text>';prev={x:px,y:py}});
 }
 p.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="170" font-size="10" fill="currentColor" text-anchor="middle">'+esc(String(r.date||'').slice(5))+'</text>'});
 return head+'<p>น้ำเงิน = ตัวเอง · แดง = คู่แข่ง · ล่าสุด '+p.length+' นัด · ไม่เชื่อมเส้นข้ามข้อมูลที่ขาด</p><div style="overflow-x:auto">'+svg+'</svg></div>';
}
function badmintonRankHistoryHtml(rows){
 const paired=rows.filter(r=>r.own!==null&&r.opponent!==null).length,p=rows.slice(-25);
 const head='<h4>อันดับ BWF ณ วันแข่งขัน · ตัวเอง / คู่แข่ง</h4><p>อันดับที่มีข้อมูลทั้งสองฝ่าย '+paired+' / '+rows.length+' นัด · ใช้เฉพาะประกาศก่อนวันแข่ง อายุไม่เกิน 14 วัน</p>';
 if(!p.some(r=>r.own!==null||r.opponent!==null))return head+'<p>ยังไม่มีอันดับย้อนหลังที่ยืนยันได้ในช่วงนี้</p>';
 const w=Math.max(360,p.length*70+50),max=Math.max(2,...p.flatMap(r=>[r.own||0,r.opponent||0])),y=v=>25+120*(v-1)/(max-1),x=i=>40+(i+.5)*(w-50)/p.length;
 let svg='<svg role="img" aria-label="อันดับ BWF ย้อนหลัง" viewBox="0 0 '+w+' 190" style="width:100%;min-width:'+w+'px">';
 for(const [k,color] of [['own','#1767c5'],['opponent','#c53030']]){
  let prev=null;
  p.forEach((r,i)=>{const v=r[k];if(v===null){prev=null;return}const px=x(i),py=y(v);if(prev)svg+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'"/>';svg+='<circle cx="'+px+'" cy="'+py+'" r="3" fill="'+color+'"/><text x="'+px+'" y="'+(py+(k==='own'?-5:12))+'" fill="'+color+'" font-size="10" text-anchor="middle">'+v+'</text>';prev={x:px,y:py}});
 }
 p.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="170" font-size="10" fill="currentColor" text-anchor="middle">'+esc(String(r.date||'').slice(5))+'</text>'});
 return head+'<p>น้ำเงิน = ตัวเอง · แดง = คู่แข่ง · อันดับ 1 อยู่ด้านบน · ล่าสุด '+p.length+' นัด</p><div style="overflow-x:auto">'+svg+'</svg></div>';
}

function historyModel(rows,key,sport){
 const units={football:'ประตู',basketball:'คะแนน',volleyball:'เซต',badminton:'เกม',tennis:'เซต'};
 const unit=units[sport]||null,counts={win:0,draw:0,loss:0},points=[];
 const score=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:typeof v==='string'&&/^\d+$/.test(v)&&Number.isSafeInteger(Number(v))?Number(v):null;
 const byId=new Map(),ambiguous=new Set();
 for(const r of rows||[]){
  if(!key||!r||r.status!=='completed'||!r.id)continue;
  const side=r.aKey===key&&r.bKey!==key?0:r.bKey===key&&r.aKey!==key?1:-1;
  if(side<0)continue;
  if((Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:!!r.sourceConflicts)){ambiguous.add(r.id);continue}
  if(![1,2,'draw'].includes(r.winner))continue;
  const outcome=r.winner==='draw'?'draw':r.winner===side+1?'win':'loss';
  const scores=Array.isArray(r.score)&&r.score.length===2?r.score.map(score):[null,null];
  const valid=unit&&scores.every(v=>v!==null);
  const p={id:r.id,date:r.date,start:r.start,venue:verifiedVenue(r,side,sport),opponent:side===0?r.b:r.a,outcome,scored:valid?scores[side]:null,allowed:valid?scores[1-side]:null};
  const identity=side===0?r.bKey:r.aKey;
  const fingerprint=JSON.stringify([identity,p.date,p.start,p.venue,p.outcome,p.scored,p.allowed]);
  const prev=byId.get(r.id);
  if(prev&&prev.fingerprint!==fingerprint)ambiguous.add(r.id);
  else if(!prev)byId.set(r.id,{p,fingerprint});
 }
 for(const [id,{p}] of byId){if(!ambiguous.has(id)){points.push(p);counts[p.outcome]++}}
 points.sort((a,b)=>(Date.parse(a.start)||0)-(Date.parse(b.start)||0)||String(a.id).localeCompare(String(b.id)));
 const valid=points.filter(p=>p.scored!==null);
 return {sport,unit,counts,badminton:sport==='badminton'?badmintonGameModel(rows,key):null,badmintonRanks:sport==='badminton'?badmintonRankHistory(rows,key):null,total:points.length,ambiguous:ambiguous.size,scoredMatches:valid.length,avgFor:valid.length?valid.reduce((n,p)=>n+p.scored,0)/valid.length:null,avgAgainst:valid.length?valid.reduce((n,p)=>n+p.allowed,0)/valid.length:null,points};
}
// Calendar groups use the archived match date, not the browser's local timezone.
function performancePeriods(points,scope='month'){
 const groups=new Map();let undated=0;
 for(const p of points||[]){
  if(!['win','draw','loss'].includes(p?.outcome))continue;
  const date=p.date,n=typeof date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(date)?Date.parse(date+'T00:00:00Z'):NaN;
  if(!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==date){undated++;continue}
  const day=new Date(n),weekday=day.getUTCDay()||7;
  day.setUTCDate(day.getUTCDate()+4-weekday);
  const wy=day.getUTCFullYear(),first=new Date(0);first.setUTCFullYear(wy,0,1);first.setUTCHours(0,0,0,0);
  const week=Math.ceil(((day-first)/86400000+1)/7);
  const key=scope==='day'?date:scope==='week'?String(wy).padStart(4,'0')+'-W'+String(week).padStart(2,'0'):date.slice(0,scope==='year'?4:7);
  if(!groups.has(key))groups.set(key,{key,played:0,win:0,draw:0,loss:0,scored:0,for:0,against:0});
  const g=groups.get(key);g.played++;g[p.outcome]++;
  if(Number.isSafeInteger(p.scored)&&p.scored>=0&&Number.isSafeInteger(p.allowed)&&p.allowed>=0){g.scored++;g.for+=p.scored;g.against+=p.allowed}
 }
 const rows=[...groups.values()].sort((a,b)=>a.key.localeCompare(b.key)).map(g=>({...g,winRate:100*g.win/g.played,avgFor:g.scored?g.for/g.scored:null,avgAgainst:g.scored?g.against/g.scored:null}));
 return {scope:['day','week','month','year'].includes(scope)?scope:'month',rows,undated};
}
// Paired means share one scale; an absent score sample is not zero.
function scoreAverageHtml(rows,unit){
 if(!unit||!rows.length)return '';
 const valid=rows.filter(r=>r.scored>0&&Number.isFinite(r.avgFor)&&r.avgFor>=0&&Number.isFinite(r.avgAgainst)&&r.avgAgainst>=0);
 const head='<h5>เปรียบเทียบสกอร์เฉลี่ยได้ / เสีย ('+esc(unit)+')</h5>';
 if(!valid.length)return head+'<p>ไม่มีคู่สกอร์ที่ใช้คำนวณค่าเฉลี่ยได้</p>';
 const max=Math.max(1,...valid.flatMap(r=>[r.avgFor,r.avgAgainst]));
 const w=Math.max(360,rows.length*86+52),left=42,top=35,h=112,step=(w-left-12)/rows.length,y=v=>top+h-h*v/max;
 let svg='<svg role="img" aria-label="สกอร์เฉลี่ยได้และเสีย" viewBox="0 0 '+w+' 200" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const t of [0,max/2,max])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(t)+'" y2="'+y(t)+'" stroke="currentColor" opacity=".15"/><text x="36" y="'+(y(t)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+t.toFixed(2)+'</text>';
 rows.forEach((r,i)=>{
  const x=left+(i+.5)*step,label=r.key??(r.requested+' นัด'),n=r.played??r.available;
  if(!valid.includes(r))svg+='<text x="'+x+'" y="125" text-anchor="middle" fill="currentColor">—</text>';
  else [[r.avgFor,-25,'#1767c5','ได้'],[r.avgAgainst,2,'#c53030','เสีย']].forEach(([v,dx,color,name])=>{
   svg+='<rect x="'+(x+dx)+'" y="'+y(v)+'" width="23" height="'+(h*v/max)+'" fill="'+color+'"><title>'+esc(label+' · '+name+' '+v.toFixed(2)+' '+unit+' · '+r.scored+'/'+n+' นัด')+'</title></rect><text x="'+(x+dx+11.5)+'" y="'+(y(v)-5)+'" text-anchor="middle" font-size="10" fill="currentColor">'+v.toFixed(2)+'</text>';
  });
  svg+='<text x="'+x+'" y="168" text-anchor="middle" font-size="10" fill="currentColor">'+esc(label)+'</text><text x="'+x+'" y="184" text-anchor="middle" font-size="10" fill="currentColor">'+esc(r.scored+'/'+n)+'</text>';
 });
 return head+'<p>น้ำเงิน = ได้ · แดง = เสีย · ตัวเลขใต้ชื่อช่วง = จำนวนแมตช์มีคู่สกอร์ / ผลยืนยัน · — ไม่มีข้อมูล ไม่ใช่ 0</p><div style="overflow-x:auto">'+svg+'</svg></div>';
}
function performancePeriodHtml(model,unit,sport){
 const showDraw=sport!=='basketball';
 const label=({day:'รายวัน',week:'รายสัปดาห์',month:'รายเดือน',year:'รายปี'})[model.scope]||'รายเดือน';
 const head='<h4>แนวโน้มผลงาน'+label+'</h4>';
 if(!model.rows.length)return head+'<p>ยังไม่มีผลที่ยืนยันพร้อมวันที่สำหรับสร้างกราฟ'+(model.undated?' · ไม่ระบุวันที่ '+model.undated+' นัด':'')+'</p>';
 const rs=model.rows.slice(-24),w=Math.max(360,rs.length*76+52),left=40,h=130,top=32,step=(w-left-12)/rs.length,x=i=>left+(i+.5)*step;
 const start='<svg viewBox="0 0 '+w+' 205" style="width:100%;min-width:'+w+'px;height:auto" role="img" aria-label="';
 const axis=(max,percent=false)=>[...new Set([0,percent?25:Math.round(max/2),...(percent?[50,75]:[]),max])].map(v=>{const y=top+h-h*v/max;return '<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y+'" y2="'+y+'" stroke="currentColor" opacity=".15"/><text x="34" y="'+(y+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+v+(percent?'%':'')+'</text>'}).join('');
 const labels=rs.map((g,i)=>'<text x="'+x(i)+'" y="189" text-anchor="middle" font-size="10" fill="currentColor">'+esc(g.key)+'</text>').join('');
 const max=Math.max(1,...rs.map(g=>g.played));
 let count=start+(showDraw?'จำนวนชนะ เสมอ แพ้ ':'จำนวนชนะ แพ้ ')+label+'">'+axis(max);
 let rate=start+'อัตราชนะ '+label+'">'+axis(100,true);
 rs.forEach((g,i)=>{
  let y=top+h;
  for(const [key,color] of [['win','#1767c5'],...(showDraw?[['draw','#8b9199']]:[]),['loss','#c53030']]){
   const v=g[key],bh=h*v/max;y-=bh;
   count+='<rect x="'+(x(i)-18)+'" y="'+y+'" width="36" height="'+bh+'" fill="'+color+'"><title>'+esc(g.key+' · '+key+' '+v)+'</title></rect>';
   if(bh>=15)count+='<text x="'+x(i)+'" y="'+(y+bh/2+4)+'" font-size="10" fill="#fff" text-anchor="middle">'+v+'</text>';
  }
  count+='<text x="'+x(i)+'" y="'+(y-5)+'" font-size="11" text-anchor="middle" fill="currentColor">'+g.played+'</text>';
  const ry=top+h-h*g.winRate/100;
  rate+='<rect x="'+(x(i)-15)+'" y="'+ry+'" width="30" height="'+h*g.winRate/100+'" fill="#1767c5"><title>'+esc(g.key+' · '+g.win+' / '+g.played+' นัด')+'</title></rect><text x="'+x(i)+'" y="'+(ry-5)+'" font-size="11" text-anchor="middle" fill="currentColor">'+g.winRate.toFixed(1)+'%</text>';
 });
 count+=labels+'</svg>';rate+=labels+'</svg>';
 const headers=['ช่วงเวลา','แข่ง','ชนะ',...(showDraw?['เสมอ']:[]),'แพ้','Win Rate %',...(unit?['มีสกอร์','ได้เฉลี่ย','เสียเฉลี่ย']:[])];
 const table='<details><summary>ตารางสถิติ'+label+'ทั้งหมด '+model.rows.length+' ช่วง</summary><div class="scroll"><table><thead><tr>'+headers.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+model.rows.map(g=>'<tr>'+[g.key,g.played,g.win,...(showDraw?[g.draw]:[]),g.loss,g.winRate.toFixed(2)+'%',...(unit?[g.scored,g.avgFor===null?'—':g.avgFor.toFixed(2),g.avgAgainst===null?'—':g.avgAgainst.toFixed(2)]:[])].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
 return head+'<p>ชนะสีน้ำเงิน · '+(showDraw?'เสมอสีเทา · ':'')+'แพ้สีแดง · Win Rate = ชนะ / ผลจบที่ยืนยันทั้งหมดในช่วงนั้น'+(showDraw?' (รวมเสมอ)':'')+' · กราฟแสดงล่าสุด '+rs.length+' ช่วงที่มีข้อมูล ไม่ใส่ 0 ในช่วงที่ไม่พบแมตช์'+(model.undated?' · ไม่รวม '+model.undated+' นัดที่วันที่ไม่ถูกต้อง':'')+'</p><div style="overflow-x:auto">'+count+'</div><h5>Win Rate % '+label+'</h5><div style="overflow-x:auto">'+rate+'</div>'+scoreAverageHtml(rs,unit)+table;
}
function formWindows(points){
 const valid=(points||[]).filter(p=>['win','draw','loss'].includes(p?.outcome)&&typeof p.start==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(p.start)&&Number.isFinite(Date.parse(p.start)));
 const ordered=[...valid].sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||String(a.id).localeCompare(String(b.id)));
 return [5,10,15,20,25].map(requested=>{
  const rs=ordered.slice(0,requested),counts={win:0,draw:0,loss:0};
  rs.forEach(p=>counts[p.outcome]++);
  const scored=rs.filter(p=>Number.isSafeInteger(p.scored)&&p.scored>=0&&Number.isSafeInteger(p.allowed)&&p.allowed>=0);
  return {requested,available:rs.length,...counts,winRate:rs.length?100*counts.win/rs.length:null,scored:scored.length,avgFor:scored.length?scored.reduce((n,p)=>n+p.scored,0)/scored.length:null,avgAgainst:scored.length?scored.reduce((n,p)=>n+p.allowed,0)/scored.length:null};
 });
}

/* Rolling rates end at each match. Require a full window and a known kickoff. */

/* Direct encounters only: canonical identity, side orientation and confirmed outcomes. */
function h2hModel(rows,aKey,bKey,sport){
 const units={football:'ประตู',basketball:'คะแนน',volleyball:'เซต',badminton:'เกม',tennis:'เซต'};
 const unit=units[sport]||null,byId=new Map(),ambiguous=new Set();
 const score=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:typeof v==='string'&&/^\d+$/.test(v)&&Number.isSafeInteger(Number(v))?Number(v):null;
 if(aKey&&bKey&&aKey!==bKey)for(const r of rows||[]){
  if(!r||!r.id||r.status!=='completed'||(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:!!r.sourceConflicts)||![1,2,'draw'].includes(r.winner))continue;
  const direct=r.aKey===aKey&&r.bKey===bKey,reverse=r.aKey===bKey&&r.bKey===aKey;
  if(!direct&&!reverse)continue;
  const aSide=direct?1:2,win=r.winner==='draw'?'draw':r.winner===aSide?'a':'b';
  const scores=Array.isArray(r.score)&&r.score.length===2?r.score.map(score):[null,null],paired=unit&&scores.every(v=>v!==null);
  const p={id:r.id,start:r.start,win,a:paired?scores[aSide-1]:null,b:paired?scores[2-aSide]:null};
  const prev=byId.get(r.id);
  if(prev&&JSON.stringify(prev)!==JSON.stringify(p))ambiguous.add(r.id);
  else if(!prev)byId.set(r.id,p);
 }
 const all=[...byId.values()].filter(p=>!ambiguous.has(p.id));
 const dated=all.filter(p=>typeof p.start==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(p.start)&&Number.isFinite(Date.parse(p.start))).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||String(a.id).localeCompare(String(b.id)));
 const summarize=(key,requested,ps)=>{
  const counts={a:0,b:0,draw:0};ps.forEach(p=>counts[p.win]++);
  const scored=ps.filter(p=>p.a!==null&&p.b!==null);
  return {key,requested,total:ps.length,...counts,scored:scored.length,avgA:scored.length?scored.reduce((n,p)=>n+p.a,0)/scored.length:null,avgB:scored.length?scored.reduce((n,p)=>n+p.b,0)/scored.length:null};
 };
 return {...(sport==='basketball'?{sport}:{}),unit,total:all.length,undated:all.length-dated.length,ambiguous:ambiguous.size,windows:[...[5,10,15,20,25].map(n=>summarize(String(n)+' นัด',n,dated.slice(0,n))),summarize('ทั้งหมด',null,all)]};
}
function h2hHtml(m,aName,bName){
 const showDraw=m.sport!=='basketball';
 const head='<h3>H2H · เปรียบเทียบผลการพบกันโดยตรง</h3>';
 if(!m.total)return head+'<p>ยังไม่มีผลพบกันโดยตรงที่ยืนยันได้ตามตัวกรอง ไม่ได้หมายความว่าไม่เคยพบกัน'+(m.ambiguous?' · รหัสผลขัดแย้ง '+m.ambiguous+' นัด':'')+'</p>';
 const a=String(aName||'ฝ่าย A'),b=String(bName||'ฝ่าย B'),fmt=v=>v===null?'—':v.toFixed(2);
 const rows=m.windows,headers=['ช่วง','จำนวนจริง',a+' ชนะ',...(showDraw?['เสมอ']:[]),b+' ชนะ',a+' Win %',b+' Win %',...(m.unit?['มีคู่สกอร์',a+' เฉลี่ย',b+' เฉลี่ย']:[])];
 const table='<div class="scroll"><table><thead><tr>'+headers.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.key,r.requested===null?r.total:r.total+'/'+r.requested,r.a,...(showDraw?[r.draw]:[]),r.b,r.total?fmt(100*r.a/r.total)+'%':'—',r.total?fmt(100*r.b/r.total)+'%':'—',...(m.unit?[r.scored,fmt(r.avgA),fmt(r.avgB)]:[])].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const charts=rows.map(r=>{
  if(!r.total)return '<p>'+esc(r.key)+' · ยังไม่มีผลพร้อมเวลา</p>';
  let pos=0;const segments=[[r.a,'#1767c5',a],...(showDraw?[[r.draw,'#8b9199','เสมอ']]:[]),[r.b,'#c53030',b]].map(([v,color,label])=>{const width=300*v/r.total,rect='<rect x="'+pos+'" width="'+width+'" height="14" fill="'+color+'"><title>'+esc(label+' '+v+' / '+r.total)+'</title></rect>';pos+=width;return rect}).join('');
  return '<div style="margin:12px 0"><strong>'+esc(r.key)+' · '+r.total+(r.requested===null?'':'/'+r.requested)+' นัด</strong><div>'+esc(a)+' '+fmt(100*r.a/r.total)+'% · '+(showDraw?'เสมอ '+fmt(100*r.draw/r.total)+'% · ':'')+esc(b)+' '+fmt(100*r.b/r.total)+'%</div><svg role="img" aria-label="'+esc(r.key+' H2H')+'" viewBox="0 0 300 14" preserveAspectRatio="none" style="width:100%;height:14px">'+segments+'</svg></div>';
 }).join('');
 return head+'<p>น้ำเงิน = '+esc(a)+' · '+(showDraw?'เทา = เสมอ · ':'')+'แดง = '+esc(b)+' · อัตราชนะหารด้วยผลยืนยันทั้งหมดในแต่ละช่วง'+(showDraw?' (รวมเสมอ)':'')+' · เฉพาะคู่เดิมตามตัวกรอง ไม่ใช่ฟอร์มกับคู่แข่งอื่น'+(m.undated?' · '+m.undated+' นัดไม่ทราบเวลา ใช้เฉพาะยอดทั้งหมด':'')+(m.ambiguous?' · ตัดรหัสขัดแย้ง '+m.ambiguous+' นัด':'')+'</p>'+charts+(m.unit?'<p>สกอร์เฉลี่ย '+esc(m.unit)+' · น้ำเงิน = '+esc(a)+' · แดง = '+esc(b)+'</p>'+scoreAverageHtml(rows.map(r=>({key:r.key,played:r.total,scored:r.scored,avgFor:r.avgA,avgAgainst:r.avgB})),m.unit):'')+table;
}

function rollingForm(points){
 const valid=(points||[]).filter(p=>['win','draw','loss'].includes(p?.outcome)&&typeof p.start==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(p.start)&&Number.isFinite(Date.parse(p.start)));
 const ordered=[...valid].sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||String(a.id).localeCompare(String(b.id)));
 const prefix=[0];ordered.forEach(p=>prefix.push(prefix[prefix.length-1]+(p.outcome==='win'?1:0)));
 const rate=(i,n)=>i+1<n?null:100*(prefix[i+1]-prefix[i+1-n])/n;
 return {total:ordered.length,excluded:(points||[]).length-ordered.length,rows:ordered.map((p,i)=>({id:p.id,start:p.start,date:p.date,opponent:p.opponent,outcome:p.outcome,rate5:rate(i,5),rate10:rate(i,10)}))};
}
function rollingFormHtml(points,sport){
 const showDraw=sport!=='basketball';
 const m=rollingForm(points),head='<h4>แนวโน้ม Win Rate ต่อเนื่อง 5 / 10 นัด</h4>';
 if(m.total<5)return head+'<p>ต้องมีอย่างน้อย 5 ผลยืนยันพร้อมเวลาเริ่มแข่งที่ใช้ได้ · มี '+m.total+' นัด</p>';
 const rows=m.rows.slice(-25),w=Math.max(360,rows.length*72+55),left=40,top=30,h=125,step=(w-left-12)/rows.length,x=i=>left+(i+.5)*step,y=v=>top+h-h*v/100;
 let svg='<svg role="img" aria-label="Rolling Win Rate 5 and 10 matches" viewBox="0 0 '+w+' 208" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [0,25,50,75,100])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="34" y="'+(y(tick)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+tick+'%</text>';
 for(const [key,color,label,offset] of [['rate5','#1767c5','5 นัด',-8],['rate10','#b98219','10 นัด',14]]){
  let previous=null;
  rows.forEach((r,i)=>{
   const v=r[key];if(v===null){previous=null;return}
   const cx=x(i),cy=y(v);
   if(previous)svg+='<line x1="'+previous[0]+'" y1="'+previous[1]+'" x2="'+cx+'" y2="'+cy+'" stroke="'+color+'" stroke-width="2"/>';
   svg+='<circle cx="'+cx+'" cy="'+cy+'" r="3" fill="'+color+'"><title>'+esc(r.start+' · '+(r.opponent||'')+' · '+label+' '+v.toFixed(1)+'%')+'</title></circle><text x="'+cx+'" y="'+(cy+offset)+'" text-anchor="middle" font-size="10" fill="currentColor">'+v.toFixed(0)+'%</text>';
   previous=[cx,cy];
  });
 }
 rows.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="181" text-anchor="middle" font-size="10" fill="currentColor">'+esc(String(r.date||r.start).slice(5,10))+'</text><text x="'+x(i)+'" y="196" text-anchor="middle" font-size="10" fill="currentColor">'+esc(({win:'W',draw:'D',loss:'L'})[r.outcome])+'</text>'});
 const table='<details><summary>ข้อมูลแนวโน้มล่าสุด '+rows.length+' นัด</summary><div class="scroll"><table><thead><tr><th>เวลาเริ่ม</th><th>คู่แข่ง</th><th>ผล</th><th>5 นัด</th><th>10 นัด</th></tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.start,r.opponent||'—',r.outcome,r.rate5===null?'—':r.rate5.toFixed(1)+'%',r.rate10===null?'—':r.rate10.toFixed(1)+'%'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></details>';
 return head+'<p><span style="color:#1767c5">● 5 นัด</span> · <span style="color:#b98219">● 10 นัด</span> · ชนะ / จำนวนผลยืนยันในหน้าต่างเต็ม'+(showDraw?' (รวมเสมอ)':'')+' · เรียงตามเวลาเริ่มและ ID เมื่อเวลาเท่ากัน · — ข้อมูลไม่พอ · แสดงล่าสุด '+rows.length+' นัดจาก '+m.total+' นัดตามตัวกรอง'+(m.excluded?' · ตัดออก '+m.excluded+' นัดที่เวลา/ผลไม่ยืนยัน':'')+'</p><div style="overflow-x:auto">'+svg+'</svg></div>'+table;
}

function formWindowsHtml(points,unit,sport){
 const showDraw=sport!=='basketball';
 const rows=formWindows(points),valid=rows.filter(r=>r.available),head='<h4>เปรียบเทียบฟอร์มล่าสุด 5 / 10 / 15 / 20 / 25 นัด</h4>';
 if(!valid.length)return head+'<p>ยังไม่มีผลที่ยืนยันพร้อมเวลาเริ่มแข่งที่ใช้จัดลำดับได้</p>';
 const fmt=v=>v===null?'—':v.toFixed(2),table='<div class="scroll"><table><thead><tr>'+['ขอบเขต','มีผลยืนยัน','ชนะ',...(showDraw?['เสมอ']:[]),'แพ้','Win Rate %',...(unit?['มีสกอร์','ได้เฉลี่ย','เสียเฉลี่ย']:[])].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.requested,r.available,r.win,...(showDraw?[r.draw]:[]),r.loss,r.winRate===null?'—':fmt(r.winRate)+'%',...(unit?[r.scored,fmt(r.avgFor),fmt(r.avgAgainst)]:[])].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 return head+'<p>เฉพาะผลที่ผ่านตัวกรองเดิมและมีเวลาเริ่มแข่งพร้อมเขตเวลา · แสดงจำนวนจริง · ชุดย้อนหลังซ้อนกัน ไม่ใช่ตัวอย่างอิสระ</p>'+valid.map(r=>'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between"><span>'+r.requested+' นัด ('+r.available+'/'+r.requested+')</span><strong>'+r.winRate.toFixed(2)+'%</strong></div><svg viewBox="0 0 300 10" role="img" aria-label="Win rate '+r.requested+' matches" preserveAspectRatio="none" style="width:100%;height:10px"><rect width="300" height="10" opacity=".12" fill="currentColor"/><rect width="'+3*r.winRate+'" height="10" fill="#1767c5"/></svg></div>').join('')+scoreAverageHtml(rows,unit)+table;
}
function historyHtml(m){
 const conflictNote=m.ambiguous>0?'<p>ตัดรหัสแมตช์ที่มีข้อมูลขัดแย้ง '+m.ambiguous+' รายการออกจากสถิติ</p>':'';
 if(!m.total)return '<h3>กราฟฟอร์มการแข่งขัน</h3><p>ยังไม่มีผลที่ยืนยันได้ตามตัวกรอง</p>'+conflictNote;
 const showDraw=m.sport!=='basketball';
 const result=bars(showDraw?'ผลชนะ / เสมอ / แพ้':'ผลชนะ / แพ้',[{label:'ชนะ',value:m.counts.win,color:'#1767c5'},...(showDraw?[{label:'เสมอ',value:m.counts.draw,color:'#8b9199'}]:[]),{label:'แพ้',value:m.counts.loss,color:'#c53030'}],m.total);
 const p=m.points.slice(-25);
 let chart='';
 if(m.unit&&p.some(x=>x.scored!==null)){
  const w=Math.max(360,p.length*76+55),left=38,h=120,top=30,max=Math.max(1,...p.flatMap(x=>[x.scored??0,x.allowed??0])),step=(w-left-12)/p.length,y=v=>top+h-h*v/max;
  chart='<h4>สกอร์สุดท้าย '+esc(m.unit)+' · ล่าสุด '+p.length+' นัดในผลที่กรอง</h4><p><span style="color:#1767c5">■ ฝ่ายที่เลือก</span> · <span style="color:#c53030">■ คู่แข่ง</span> · — ไม่มีสกอร์ที่ใช้คำนวณได้</p><div style="overflow-x:auto"><svg role="img" aria-label="เปรียบเทียบสกอร์ฝ่ายที่เลือกและคู่แข่ง" viewBox="0 0 '+w+' 190" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const tick of [...new Set([0,Math.round(max/2),max])])chart+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="32" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
  p.forEach((row,i)=>{const x=left+(i+.5)*step;
   if(row.scored===null)chart+='<text x="'+x+'" y="140" text-anchor="middle" fill="currentColor">—</text>';
   else [[row.scored,'#1767c5',-24],[row.allowed,'#c53030',2]].forEach(([v,color,offset])=>{chart+='<rect x="'+(x+offset)+'" y="'+y(v)+'" width="22" height="'+(h*v/max)+'" fill="'+color+'"><title>'+esc(row.date+' · '+row.opponent+' · '+v+' '+m.unit)+'</title></rect><text x="'+(x+offset+11)+'" y="'+(y(v)-5)+'" text-anchor="middle" font-size="10" fill="currentColor">'+v+'</text>'});
   chart+='<text x="'+x+'" y="170" text-anchor="middle" font-size="10" fill="currentColor">'+esc(String(row.date||'').slice(5))+'</text>';
  });
  chart+='</svg></div>';
 }else chart='<p>ยังไม่มีสกอร์ที่ยืนยันได้และมีหน่วยสอดคล้องสำหรับสร้างกราฟ</p>';
 return '<h3>กราฟฟอร์มการแข่งขัน · ตามตัวกรองประวัติ</h3>'+conflictNote+result+'<p>สกอร์ที่ใช้คำนวณได้ '+m.scoredMatches+' / '+m.total+' นัด'+(m.scoredMatches?' · เฉลี่ยฝ่ายที่เลือก '+m.avgFor.toFixed(2)+' / คู่แข่ง '+m.avgAgainst.toFixed(2)+' '+esc(m.unit):'')+'</p>'+chart+(m.badminton?badmintonGameHtml(m.badminton)+badmintonRankHistoryHtml(m.badmintonRanks)+badmintonRankingPointsHtml(m.badmintonRanks)+badmintonRankPerformanceHtml(m.badmintonRanks):'')+formWindowsHtml(m.points,m.unit,m.sport)+rollingFormHtml(m.points,m.sport)+(m.sport==='football'?venueFormHtml(venueFormModel(m.points,m.unit)):'')+performancePeriodHtml(performancePeriods(m.points,'day'),m.unit,m.sport)+performancePeriodHtml(performancePeriods(m.points,'week'),m.unit,m.sport)+performancePeriodHtml(performancePeriods(m.points,'month'),m.unit,m.sport)+performancePeriodHtml(performancePeriods(m.points,'year'),m.unit,m.sport)+'<p>ยอดรวมตามผลที่กรองทั้งหมด กราฟรายนัดแสดงล่าสุดไม่เกิน 25 นัด · ไม่ใช่สถิติครบทุกแมตช์ในโลก</p>';
}
// Standings are a snapshot, not a ranking history. Keep groups and scopes separate.
function standingsModel(table,options={}){
 const split=['overall','home','away'].includes(options.split)?options.split:'overall',groups=new Map();
 const fields=['rank','played','wins','draws','losses','points','for','against','difference'];
 const num=(v,k)=>{const n=typeof v==='number'?v:typeof v==='string'&&/^-?\d+(?:\.\d+)?$/.test(v)?Number(v):NaN;return Number.isFinite(n)&&(k==='difference'||k==='points'||n>=0)&&(k!=='rank'||Number.isInteger(n)&&n>0)?n:null};
 for(const r of table?.rows||[]){
  if(options.group&&r.scope!==options.group)continue;
  const scope=r.scope||'',season=r.season||'',key=JSON.stringify([scope,season]),view=r.views?.[split]||(split==='overall'?r:{});
  if(!groups.has(key))groups.set(key,{scope,season,rows:[]});
  groups.get(key).rows.push({name:r.name||'ไม่ระบุ',key:r.teamKey,values:Object.fromEntries(fields.map(k=>[k,num(view[k],k)]))});
 }
 return {split,league:table?.leagueName||'',checkedAt:table?.checkedAt||null,groups:[...groups.values()].map(g=>({...g,rows:g.rows.sort((a,b)=>(a.values.rank??Infinity)-(b.values.rank??Infinity)||a.name.localeCompare(b.name))}))};
}
function standingsHtml(model,metric='points'){
 const names={rank:'อันดับ',played:'แข่ง',wins:'ชนะ',draws:'เสมอ',losses:'แพ้',points:'คะแนนตาราง',for:'ได้',against:'เสีย',difference:'ผลต่าง'};
 if(!Object.hasOwn(names,metric))metric='points';
 const head='<h3>กราฟตารางลีก · '+esc(model.league)+'</h3>';
 if(!model.groups.length)return head+'<p>ยังไม่มีตารางที่ยืนยันได้</p>';
 return head+'<p>'+esc(model.split)+' · ตรวจ '+esc(model.checkedAt||'—')+' · '+esc(names[metric])+' · แยกกลุ่มและฤดูกาล · — ไม่มีข้อมูล ไม่ใช่ 0'+(metric==='rank'?' · อันดับน้อยดีกว่า (เรียงอันดับ 1 ก่อน)':'')+'</p>'+model.groups.map(g=>{
  const valid=g.rows.filter(r=>r.values[metric]!==null),max=Math.max(1,...valid.map(r=>Math.abs(r.values[metric]))),signed=valid.some(r=>r.values[metric]<0);
  return '<h4>'+esc(g.scope||'ไม่ระบุกลุ่ม')+' · '+esc(g.season||'ไม่ระบุฤดูกาล')+'</h4><p>มีค่า '+valid.length+' / '+g.rows.length+' ทีม</p><div style="max-height:520px;overflow:auto">'+g.rows.map(r=>{
   const v=r.values[metric],width=v===null?0:Math.abs(v)/max*(signed?150:300),x=signed?(v<0?150-width:150):0;
   return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>'+esc(r.name)+'</span><strong>'+esc(v??'—')+'</strong></div>'+(v===null?'':'<svg role="img" aria-label="'+esc(r.name+' '+names[metric]+' '+v)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px;display:block"><rect width="300" height="10" fill="currentColor" opacity=".10"/>'+(signed?'<line x1="150" x2="150" y1="0" y2="10" stroke="currentColor"/>':'')+'<rect x="'+x+'" width="'+width+'" height="10" fill="'+(v<0?'#c53030':metric==='losses'?'#c53030':metric==='draws'?'#8b9199':'#1767c5')+'"/></svg>')+'</div>';
  }).join('')+'</div>';
 }).join('');
}
// Count records with each unresolved field, not global coverage percentages.
// One record may have several missing fields; deduplicate repeated field keys.
function coverageModel(rows,labels={}){
 const fields=new Map(),genders={men:0,women:0,mixed:0,unknown:0};
 let noFieldList=0;
 for(const r of rows||[]){
  const gender=['men','women','mixed'].includes(r?.gender)?r.gender:'unknown';genders[gender]++;
  const keys=Array.isArray(r?.missingFields)?[...new Set(r.missingFields.filter(k=>typeof k==='string'&&k.trim()))]:[];
  if(!keys.length)noFieldList++;
  for(const key of keys)fields.set(key,(fields.get(key)||0)+1);
 }
 const ranked=[...fields].map(([key,value])=>({key,label:Object.hasOwn(labels,key)?String(labels[key]):key,value,color:'#c53030'})).sort((a,b)=>b.value-a.value||a.key.localeCompare(b.key));
 return {total:(rows||[]).length,fields:ranked,genders,noFieldList};
}
function coverageHtml(m,kind,checkedAt){
 const head='<h3>กราฟติดตามช่องข้อมูลที่รอตรวจสอบ</h3><p>'+esc(kind||'')+' · ตรวจล่าสุด '+esc(checkedAt||'—')+' · ตามตัวกรองเดียวกับตาราง</p>';
 if(!m.total)return head+'<p>ไม่พบรายการที่ต้องตรวจสอบในชุดข้อมูลตามตัวกรอง ไม่ใช่หลักฐานว่าฐานข้อมูลทั้งหมดครบถ้วน</p>';
 const genderItems=[['men','ชาย'],['women','หญิง'],['mixed','คู่ผสม'],['unknown','ไม่ระบุ']].map(([key,label])=>({label,value:m.genders[key]}));
 return head+'<p>ฐานคำนวณ '+m.total+' รายการที่ต้องตรวจสอบ (ไม่ใช่จำนวนรายการทั้งหมดในฐานข้อมูล) · หนึ่งรายการอาจขาดหลายช่อง จึงไม่รวมเปอร์เซ็นต์เป็น 100%</p>'+(m.fields.length?bars('ช่องข้อมูลที่รอตรวจสอบ แยกตามประเภท',m.fields,m.total,'รายการ'):'<p>ไม่มีรายการช่องข้อมูลที่ระบุไว้</p>')+bars('จำนวนรายการรอตรวจสอบ แยกตามเพศ',genderItems,m.total,'รายการ')+(m.noFieldList?'<p>ไม่ระบุช่องที่ขาด '+m.noFieldList+' รายการ · ต้องตรวจสอบเพิ่มเติม</p>':'');
}
// periodScores is two side-aligned arrays in source order. It does not
// preserve period IDs, so missing indices and quarter/half rules cannot be inferred.
function periodModel(row,sport){
 const units={basketball:['ช่วง','คะแนน'],volleyball:['เซต','คะแนน'],badminton:['เกม','คะแนน'],football:['ช่วง','ประตู'],tennis:['เซต','เกม']},rule=units[sport]||null;
 const data=row?.periodScores,conflict=Array.isArray(row?.sourceConflicts)?row.sourceConflicts.length>0:!!row?.sourceConflicts;
 const model={sport,unit:rule?.[1]||null,period:rule?.[0]||'ช่วง',a:row?.a||'A',b:row?.b||'B',provider:row?.provider||null,checkedAt:row?.checkedAt||null,status:row?.status||null,rows:[],paired:0,conflict};
 if(!rule||conflict||!['completed','live'].includes(model.status)||!Array.isArray(data)||data.length!==2||!data.every(Array.isArray))return model;
 const num=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?v:typeof v==='string'&&/^\d+$/.test(v)&&Number.isSafeInteger(Number(v))?Number(v):null;
 const n=Math.max(data[0].length,data[1].length);
 for(let i=0;i<n;i++){
  const a=num(data[0][i]),b=num(data[1][i]);
  model.rows.push({index:i+1,a,b});if(a!==null&&b!==null)model.paired++;
 }
 return model;
}
// This is the sum of the reported period observations, not a reconstruction
// of point-by-point play. Do not continue cumulative values across gaps.
function periodMomentum(m){
 let a=0,b=0,complete=true,lastLead=null,changes=0;
 const rows=(m.rows||[]).map(r=>{
  const paired=Number.isSafeInteger(r.a)&&r.a>=0&&Number.isSafeInteger(r.b)&&r.b>=0;
  const delta=paired?r.a-r.b:null;
  if(!paired||!Number.isSafeInteger(a+r.a)||!Number.isSafeInteger(b+r.b))complete=false;
  if(complete){a+=r.a;b+=r.b}
  const cumulativeA=complete?a:null,cumulativeB=complete?b:null,gap=complete?a-b:null;
  const lead=gap===null?null:gap>0?'A':gap<0?'B':'tie';
  if(lead==='A'||lead==='B'){if(lastLead&&lastLead!==lead)changes++;lastLead=lead}
  return {...r,delta,cumulativeA,cumulativeB,gap,lead};
 });
 return {rows,changes,complete:rows.length>0&&complete,paired:rows.filter(r=>r.delta!==null).length,cumulativeCount:rows.filter(r=>r.gap!==null).length};
}
function periodMomentumHtml(m){
 const model=periodMomentum(m),rows=model.rows;
 if(!model.paired)return '<p>ยังไม่มีคะแนนคู่สำหรับกราฟผลต่างและคะแนนสะสม</p>';
 const w=Math.max(360,rows.length*88+52),left=40,step=(w-left-14)/rows.length,x=i=>left+(i+.5)*step,top=30,h=126,base=top+h/2;
 const fmt=v=>v===null?'—':(v>0?'+':'')+v;
 const names=[['cumulativeA',m.a,'#1767c5',-12],['cumulativeB',m.b,'#c53030',12]];
 const max=Math.max(1,...rows.flatMap(r=>[r.cumulativeA??0,r.cumulativeB??0])),y=v=>top+h-h*v/max;
 let cum='<svg role="img" aria-label="ผลรวมสะสมของคะแนนรายช่วงที่รายงาน" viewBox="0 0 '+w+' 196" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,Math.round(max/2),max])])cum+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="34" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
 for(const [key,name,color,offset] of names){
  let prev=null;
  rows.forEach((r,i)=>{const value=r[key];if(value===null){prev=null;return}const px=x(i),py=y(value);
   if(prev)cum+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'" stroke-width="2"/>';
   cum+='<circle cx="'+px+'" cy="'+py+'" r="4" fill="'+color+'"><title>'+esc(name+' · '+m.period+' '+r.index+' · '+value)+'</title></circle><text x="'+(px+offset)+'" y="'+(py-8)+'" font-size="11" text-anchor="middle" fill="currentColor">'+value+'</text>';prev={x:px,y:py};
  });
 }
 rows.forEach((r,i)=>{if(r.gap===null)cum+='<text x="'+x(i)+'" y="145" text-anchor="middle" fill="currentColor">—</text>';cum+='<text x="'+x(i)+'" y="180" font-size="11" text-anchor="middle" fill="currentColor">'+esc(m.period+' '+r.index)+'</text>'});
 cum+='</svg>';
 const abs=Math.max(1,...rows.flatMap(r=>[Math.abs(r.delta??0),Math.abs(r.gap??0)])),dy=v=>base-v*h/2/abs;
 let diff='<svg role="img" aria-label="ผลต่างคะแนน A ลบ B รายช่วงและสะสม" viewBox="0 0 '+w+' 196" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [-abs,0,abs])diff+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+dy(tick)+'" y2="'+dy(tick)+'" stroke="currentColor" opacity="'+(tick===0?.5:.15)+'"/><text x="34" y="'+(dy(tick)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+fmt(tick)+'</text>';
 let prev=null;
 rows.forEach((r,i)=>{
  const px=x(i);
  if(r.delta===null)diff+='<text x="'+(px-11)+'" y="'+(base-7)+'" text-anchor="middle" fill="currentColor">—</text>';
  else{const py=dy(r.delta),bh=Math.abs(py-base);diff+='<rect x="'+(px-22)+'" y="'+Math.min(py,base)+'" width="20" height="'+bh+'" fill="'+(r.delta<0?'#c53030':r.delta>0?'#1767c5':'#8b9199')+'"/><text x="'+(px-12)+'" y="'+(r.delta<0?py+12:py-5)+'" font-size="10" text-anchor="middle" fill="currentColor">'+fmt(r.delta)+'</text>'}
  if(r.gap===null)prev=null;
  else{const xx=px+13,yy=dy(r.gap);if(prev)diff+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+xx+'" y2="'+yy+'" stroke="#9467bd" stroke-width="2"/>';diff+='<circle cx="'+xx+'" cy="'+yy+'" r="4" fill="#9467bd"/><text x="'+xx+'" y="'+(yy-6)+'" text-anchor="middle" font-size="10" fill="currentColor">'+fmt(r.gap)+'</text>';prev={x:xx,y:yy}}
  diff+='<text x="'+px+'" y="180" text-anchor="middle" font-size="11" fill="currentColor">'+esc(m.period+' '+r.index)+'</text>';
 });
 diff+='</svg>';
 const table='<div class="scroll"><table><thead><tr><th>ช่วงตามต้นทาง</th><th>ผลต่าง A−B</th><th>สะสม A</th><th>สะสม B</th><th>ผลต่างสะสม</th><th>ฝ่ายนำสะสม</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(m.period+' '+r.index)+'</td><td>'+fmt(r.delta)+'</td><td>'+esc(r.cumulativeA??'—')+'</td><td>'+esc(r.cumulativeB??'—')+'</td><td>'+fmt(r.gap)+'</td><td>'+esc(r.lead==='A'?m.a:r.lead==='B'?m.b:r.lead==='tie'?'เสมอ':'—')+'</td></tr>').join('')+'</tbody></table></div>';
 return '<h3>กราฟคะแนนสะสมและผลต่างรายช่วง (Momentum)</h3><p>ผลรวมจากช่วงที่ต้นทางรายงานตามลำดับเท่านั้น · ไม่ใช่สกอร์ทางการสะสมหรือเหตุการณ์รายแต้ม · อาจมีช่วงที่ต้นทางไม่ส่งมา · '+esc(m.unit)+'</p><p>ข้อมูลคู่ '+model.paired+' / '+rows.length+' ช่วง · คำนวณสะสมต่อเนื่องได้ '+model.cumulativeCount+' ช่วง · เปลี่ยนฝ่ายนำสะสมที่สังเกตได้ '+model.changes+' ครั้ง (ไม่นับเสมอเป็นฝ่ายนำ)</p>'+(!model.complete?'<p>หยุดคำนวณสะสมตั้งแต่ช่วงแรกที่ข้อมูลไม่ครบ โดยยังแสดงผลต่างรายช่วงที่มีข้อมูลคู่</p>':'')+'<h4>ผลรวมคะแนนรายช่วงสะสม</h4><p><span style="color:#1767c5">■ '+esc(m.a)+'</span> · <span style="color:#c53030">■ '+esc(m.b)+'</span></p><div style="overflow-x:auto">'+cum+'</div><h4>ผลต่าง A−B รายช่วงและสะสม</h4><p>แท่ง = ผลต่างรายช่วง · เส้นสีม่วง = ผลต่างสะสม · บวก A นำ / ลบ B นำ</p><div style="overflow-x:auto">'+diff+'</div>'+table;
}
function periodHtml(m){
 const head='<h3>กราฟคะแนนแต่ละช่วงการแข่งขัน</h3>';
 if(m.conflict)return head+'<p>แหล่งข้อมูลขัดแย้ง ยังไม่แสดงกราฟคะแนนรายช่วง</p>';
 if(!m.rows.some(r=>r.a!==null||r.b!==null))return head+'<p>ยังไม่มีคะแนนรายช่วงที่ใช้สร้างกราฟได้ ไม่ใช่คะแนน 0</p>';
 const rows=m.rows,w=Math.max(360,rows.length*84+48),left=36,top=32,h=130,max=Math.max(1,...rows.flatMap(r=>[r.a??0,r.b??0])),step=(w-left-12)/rows.length,y=v=>top+h-h*v/max;
 let svg='<svg role="img" aria-label="คะแนนรายช่วง '+esc(m.a)+' และ '+esc(m.b)+'" viewBox="0 0 '+w+' 200" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="30" y="'+(y(tick)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+tick+'</text>';
 rows.forEach((r,i)=>{
  const cx=left+(i+.5)*step;
  [[r.a,'#1767c5',-24,m.a],[r.b,'#c53030',2,m.b]].forEach(([v,color,offset,name])=>{
   const x=cx+offset;
   if(v===null){svg+='<text x="'+(x+11)+'" y="150" text-anchor="middle" fill="currentColor">—</text>';return}
   svg+='<rect x="'+x+'" y="'+y(v)+'" width="22" height="'+h*v/max+'" fill="'+color+'"><title>'+esc(name+' · '+m.period+' '+r.index+' · '+v+' '+m.unit)+'</title></rect><text x="'+(x+11)+'" y="'+(y(v)-5)+'" font-size="11" text-anchor="middle" fill="currentColor">'+v+'</text>';
  });
  svg+='<text x="'+cx+'" y="182" font-size="11" text-anchor="middle" fill="currentColor">'+esc(m.period+' '+r.index)+'</text>';
 });
 const table='<div class="scroll"><table><thead><tr><th>ลำดับข้อมูลต้นทาง</th><th>'+esc(m.a)+'</th><th>'+esc(m.b)+'</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(m.period+' '+r.index)+'</td><td>'+esc(r.a??'—')+'</td><td>'+esc(r.b??'—')+'</td></tr>').join('')+'</tbody></table></div>';
 return head+'<p>'+esc(m.unit)+' · แหล่ง '+esc(m.provider||'—')+' · ตรวจ '+esc(m.checkedAt||'—')+' · '+m.paired+' / '+rows.length+' ช่วงมีข้อมูลทั้งสองฝ่าย'+(m.status==='live'?' · คะแนนระหว่างแข่ง ณ เวลาตรวจ':'')+'</p><p><span style="color:#1767c5">■ '+esc(m.a)+'</span> · <span style="color:#c53030">■ '+esc(m.b)+'</span> · — ไม่ทราบ · ลำดับตามข้อมูลต้นทาง ไม่ยืนยันเลขช่วงจริงหรือจำนวนช่วงที่ครบถ้วน (บาสเกตบอลอาจเป็นครึ่งหรือควอเตอร์)</p><div style="overflow-x:auto">'+svg+'</svg></div>'+table+periodMomentumHtml(m);
}
global.RallybookMonitorCharts=Object.freeze({dailyModel,dailyHtml,bars,badmintonGameModel,badmintonGameHtml,badmintonGroups,badmintonLevel,badmintonProfile,badmintonProfileComparison,badmintonRankHistory,badmintonRankBuckets,historyModel,historyHtml,standingsModel,standingsHtml,coverageModel,coverageHtml,periodModel,periodHtml,periodMomentum,periodMomentumHtml,performancePeriods,performancePeriodHtml,formWindows,formWindowsHtml,scoreAverageHtml,rollingForm,rollingFormHtml,h2hModel,h2hHtml,verifiedVenue,venueFormModel,venueFormHtml,freshnessModel,freshnessHtml,freshnessGroups,freshnessGroupsHtml,priceGapModel,priceGapHtml});
if(typeof module!=='undefined'&&module.exports)module.exports=global.RallybookMonitorCharts;
})(typeof window!=='undefined'?window:globalThis);
