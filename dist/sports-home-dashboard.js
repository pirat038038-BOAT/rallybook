(()=>{'use strict';
const sports=[['football','ฟุตบอล','core'],['tennis','เทนนิส','tennis'],['basketball','บาสเกตบอล','core'],['volleyball','วอลเลย์บอล','core'],['badminton','แบดมินตัน','core'],['beachvolleyball','วอลเลย์บอลชายหาด','extra'],['futsal','ฟุตซอล','extra'],['baseball','เบสบอล','extra'],['hockey','ฮอกกี้น้ำแข็ง','extra'],['americanfootball','อเมริกันฟุตบอล','extra'],['snooker','สนุกเกอร์','extra'],['tabletennis','เทเบิลเทนนิส','extra'],['chess','หมากรุก','extra'],['mma','MMA','extra'],['boxing','มวยสากล','extra'],['muaythai','มวยไทย','extra'],['handball','แฮนด์บอล','extra'],['rugby','รักบี้','extra'],['cricket','คริกเก็ต','extra']];
const secondary={"futsal": "FS", "snooker": "SN", "chess": "CH", "mma": "MMA", "boxing": "BOX", "muaythai": "MT", "handball": "HB", "rugby": "RG", "cricket": "CR"};
const centers={football:'FB',basketball:'BB',volleyball:'VB',beachvolleyball:'BV',baseball:'BS',hockey:'IH',americanfootball:'AF',tabletennis:'TT'};
// Feed storage and menu groups are independent. The five new sports retain
// their original sports-extra archive while joining the main sport filters.
const mainSport=id=>Object.hasOwn(centers,id)||id==='tennis'||id==='badminton';
const inScope=(id,scope)=>scope==='all'||(scope==='main'?mainSport(id):scope==='extra'?!mainSport(id):id===scope);
sports.sort(([a],[b])=>Number(mainSport(b))-Number(mainSport(a)));
const paths={tennis:'daily/index.json',core:'sports-daily/index.json',extra:'sports-extra/index.json',supplement:'center/data/supplement.json'};
const count=x=>Number.isSafeInteger(x)&&x>=0?x:null;
const validDay=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
function withLiveTennis(index,release,now=Date.now()){
 let merged=index;
 for(const row of [release?.tennisLiveSupplement,release?.tennisLiveNextDaySupplement]){
  if(row?.provider!=='LiveTennisAPI'||!validDay(row.date)||row.path!=='live-tennis-daily/tennis/'+row.date+'.json.gz'||!(count(row.matches)>0))continue;
  const stamp=Date.parse(row.checkedAt),old=index?.dates?.[row.date];
  if(!Number.isFinite(stamp)||stamp>now||(old&&Date.parse(old.checkedAt||index.lastSuccessAt)>=stamp))continue;
  merged={...merged,dates:{...merged?.dates,[row.date]:{...row,connectionStatus:'partial'}}};
 }
 return merged;
}
function rows(feeds,date,now=Date.now()){
 return sports.map(([id,name,kind])=>{
 const root=feeds[kind],meta=kind==='tennis'?root:root?.sports?.[id],day=meta?.dates?.[date],matches=count(day?.matches),tournaments=count(day?.tournaments);
 const stamp=day?.checkedAt||(kind==='tennis'&&day?meta?.lastSuccessAt:null),age=now-Date.parse(stamp||''),stale=!Number.isFinite(age)||age<0||age>3600000,status=day?.connectionStatus||meta?.connectionStatus;
 const state=!kind?'planned':!root?'error':!meta?'unavailable':!day?'missing':status==='unavailable'?'unavailable':matches===null?'invalid':status==='partial'?'partial':matches===0?'zero':'available';
 return {id,name,kind,matches,tournaments,stamp,stale,state};
 });
}
function totals(rows){const supported=rows.filter(r=>r.kind),known=supported.filter(r=>r.matches!==null),t=supported.filter(r=>r.tournaments!==null);return {matches:known.length?known.reduce((n,r)=>n+r.matches,0):null,tournaments:t.length?t.reduce((n,r)=>n+r.tournaments,0):null,known:known.length,tournamentKnown:t.length,supported:supported.length,attention:supported.filter(r=>r.stale||!['available','zero'].includes(r.state)).length}}
// The club archive also contains dates beyond the daily snapshot window.
// Use its counts for visual comparisons without changing the raw quality audit.
function withCatalogDays(feeds,bySport){
 const extra=feeds.extra||{},sports={...extra.sports};
 for(const [id,days] of Object.entries(bySport)){
  const dates={};
  for(const [date,summary] of Object.entries(days||{})){
   if(!validDay(date)||count(summary?.total)===null)continue;
   dates[date]={matches:summary.total,tournaments:count(summary.competitions),checkedAt:summary.checked};
  }
  sports[id]={...sports[id],dates};
 }
 return {...feeds,extra:{...extra,sports}};
}
function trend(feeds,start,end,period,metric,scope='all'){
 if(!validDay(start)||!validDay(end)||start>end||!['day','week','month','year'].includes(period)||!['matches','tournaments'].includes(metric))return [];
 const groups=new Map();let cursor=new Date(start+'T00:00:00Z'),n=0;
 while(cursor.toISOString().slice(0,10)<=end&&n++<3660){
  const date=cursor.toISOString().slice(0,10),mon=new Date(cursor);mon.setUTCDate(mon.getUTCDate()-((mon.getUTCDay()+6)%7));
  const key=period==='day'?date:period==='week'?mon.toISOString().slice(0,10):period==='month'?date.slice(0,7):date.slice(0,4);
  if(!groups.has(key))groups.set(key,{key,first:date,last:date,sum:0,known:0,expected:0});
  const g=groups.get(key);g.last=date;
  for(const row of rows(feeds,date)){if(!row.kind||!inScope(row.id,scope))continue;g.expected++;if(row[metric]!==null){g.known++;g.sum+=row[metric]}}
  cursor.setUTCDate(cursor.getUTCDate()+1);
 }
 if(cursor.toISOString().slice(0,10)<=end)throw Error('ช่วงวันที่เกิน 3,660 วัน');
 return [...groups.values()].map(g=>({...g,value:g.known?g.sum:null,coverage:g.expected?100*g.known/g.expected:null}));
}
function compareSports(feeds,start,end,metric,scope='all'){
 if(!validDay(start)||!validDay(end)||start>end||!['matches','tournaments'].includes(metric)||!['all','main','extra'].includes(scope))return [];
 const days=Math.round((Date.parse(end+'T00:00:00Z')-Date.parse(start+'T00:00:00Z'))/86400000)+1;
 if(days>3660)throw Error('ช่วงวันที่เกิน 3,660 วัน');
 const result=sports.filter(([id,,kind])=>kind&&inScope(id,scope)).map(([id,name,kind])=>{
  const root=feeds[kind],dates=(kind==='tennis'?root:root?.sports?.[id])?.dates;let known=0,sum=0;
  for(const [date,row] of Object.entries(dates||{})){if(!validDay(date)||date<start||date>end)continue;const n=count(row?.[metric]);if(n!==null){known++;sum+=n}}
  return {id,name,known,days,value:known?sum:null,coverage:100*known/days};
 });
 const total=result.reduce((n,r)=>n+(r.value??0),0);
 return result.map(r=>({...r,share:r.value!==null&&total>0?100*r.value/total:null})).sort((a,b)=>(b.value??-1)-(a.value??-1)||a.name.localeCompare(b.name,'th'));
}
const historicalRankSports=['football','basketball','volleyball'];
const historicalRankMetrics=['rankA','rankB','both','comparableRanks','preOddsAB','chartReady'];
function historicalRankSummary(doc,id){
 if(!historicalRankSports.includes(id)||doc?.version!==1||doc.sport!==id)throw Error('รายงานไม่ตรงกีฬา');
 const c=doc.coverage,n=count(c?.completed);
 if(n===null||historicalRankMetrics.some(k=>count(c[k])===null||c[k]>n)||c.both>Math.min(c.rankA,c.rankB)||c.comparableRanks>c.both||c.chartReady>Math.min(c.comparableRanks,c.preOddsAB))throw Error('ยอด Coverage ไม่สอดคล้อง');
 const latest=Array.isArray(doc.coverageTrend)?doc.coverageTrend.at(-1):null;
 const day=validDay(latest?.day)&&latest.completed===n&&historicalRankMetrics.every(k=>latest[k]===c[k])?latest.day:null;
 return {id,day,completed:n,...Object.fromEntries(historicalRankMetrics.map(k=>[k,c[k]])),missingBothTarget:Math.max(0,Math.ceil(n*9/10)-c.both),missingChartTarget:Math.max(0,Math.ceil(n*9/10)-c.chartReady)};
}
function historicalRankCombined(items){
 const valid=items.filter(x=>x?.value).map(x=>x.value);
 if(!valid.length)return null;
 const completed=valid.reduce((n,r)=>n+r.completed,0);
 return {loaded:valid.length,completed,day:valid.every(r=>r.day&&r.day===valid[0].day)?valid[0].day:null,...Object.fromEntries(historicalRankMetrics.map(k=>[k,valid.reduce((n,r)=>n+r[k],0)])),missingBothTarget:valid.reduce((n,r)=>n+r.missingBothTarget,0),missingChartTarget:valid.reduce((n,r)=>n+r.missingChartTarget,0)};
}
if(typeof module!=='undefined'&&module.exports){module.exports={withCatalogDays,withLiveTennis,rows,totals,validDay,trend,compareSports,historicalRankSummary,historicalRankCombined};return}
const panel=document.getElementById('home-dashboard');if(!panel)return;
const q=s=>panel.querySelector(s),date=q('input'),refresh=q('button'),status=q('[role=status]'),body=q('tbody'),metrics=q('.home-metrics'),today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const query=new URLSearchParams(location.search);
const initialDay=[query.get('date'),query.get('day')].find(validDay);
date.value=initialDay||today();
let feeds={},loaded=false,epoch=0,followToday=!initialDay,rolling=false,releaseId='',timer;
date.dataset.followToday=String(followToday);
const fmt=v=>v===null?'—':v.toLocaleString('th-TH'),labels={planned:'ยังไม่เชื่อมฐานข้อมูล',error:'โหลดดัชนีไม่สำเร็จ',unavailable:'แหล่งข้อมูลไม่พร้อม',missing:'ยังไม่มีรายการในคลังวันนี้',invalid:'จำนวนไม่ยืนยัน',partial:'ข้อมูลบางส่วน',zero:'ดัชนีรายงาน 0',available:'มีข้อมูล'};
function el(tag,value){const n=document.createElement(tag);n.textContent=value;return n}
const sportLink=(id,d,tab='overview')=>{
 const code=centers[id]||secondary[id];
 return code?'sports-center.html?sport='+code+'&day='+d+(tab?'#'+tab:''):
  tab?'sport-center.html?sport='+id+'&date='+d:id==='tennis'?'index.html?section=daily&day='+d:'sports.html?sport='+id+'&date='+d;
};
let revision=0,chartFeeds={};
async function draw(){
 if(!loaded||!validDay(date.value))return;
 const day=date.value,current=++revision,data=rows(feeds,day),archives={};
 if(window.rbArchive?.daily&&window.RallybookHomeGames){
  await Promise.all(data.filter(r=>centers[r.id]).map(async r=>{
   try{
    const catalog=r.kind==='extra'?await window.rbArchive.catalog(centers[r.id]).catch(()=>null):null;
    if(catalog?.days)archives[r.id]=catalog.days;
    const snapshot=catalog?.days?.[day];
    if(snapshot&&count(snapshot.total)!==null){
     const stamp=snapshot.checked,age=Date.now()-Date.parse(stamp||'');
     Object.assign(r,{matches:snapshot.total,tournaments:count(snapshot.competitions),
      state:snapshot.total?'available':'zero',stamp,stale:!Number.isFinite(age)||age<0||age>3600000});
     return;
    }
    const board=await window.RallybookHomeGames.read(r.id,day);
    const n=board.matches.length,stamp=board.checkedAt;
    if(!n&&board.nearest)r.nearest=board.nearest;
    const age=Date.now()-Date.parse(stamp);
    Object.assign(r,{matches:n||null,tournaments:n?new Set(board.matches.map(m=>m.code||m.competition)).size:null,
     state:!n?'missing':board.partial?'partial':'available',stamp,stale:!Number.isFinite(age)||age<0||age>3600000});
   }catch{Object.assign(r,{matches:null,tournaments:null,state:'error',stamp:null,stale:true})}
  }));
 }
 if(current!==revision||day!==date.value)return;
 chartFeeds=withCatalogDays(feeds,archives);
 const t=totals(data);metrics.replaceChildren();body.replaceChildren();
 for(const [label,value] of [['แมตช์ที่มีข้อมูล',fmt(t.matches)],['รายการที่มีข้อมูล',fmt(t.tournaments)],['กีฬาที่ทราบจำนวนแมตช์',t.known+' / '+t.supported],['กีฬาที่ทราบจำนวนรายการ',t.tournamentKnown+' / '+t.supported],['กีฬาที่ต้องตรวจสอบ',t.attention+' / '+t.supported]]){const box=el('div','');box.append(el('small',label),el('strong',value));metrics.append(box)}
 for(const r of data){const tr=el('tr',''),name=el('th',r.name);name.scope='row';
 const league=document.querySelector('#main-sports [data-league="'+r.id+'"]');
 if(league||secondary[r.id]||r.id==="badminton"||r.id==="tennis"){
  const quick=el('a',r.name+' →');
  quick.href=followToday&&['BB','VB'].includes(centers[r.id])?'sports-center.html?sport='+centers[r.id]:sportLink(r.id,date.value,'');
  quick.className='league-row-link';
  quick.insertAdjacentHTML('afterbegin',`<svg class="rb-icon" aria-hidden="true" viewBox="0 0 32 32"><use href="/center/sport-icons.svg#${r.id}"/></svg>`);
  quick.setAttribute('aria-label','เปิด'+r.name+' ดูผลและโปรแกรม');
  name.replaceChildren(quick);
 }
 const state=el('td',labels[r.state]+(feeds.tennis?.dates?.[date.value]?.provider==='LiveTennisAPI'&&r.id==='tennis'?' · LiveTennisAPI':'')+(r.kind&&r.stale&&r.matches!==null?' · เวลาเกิน 1 ชม. / ไม่ยืนยัน':''));state.className=['available','zero'].includes(r.state)&&!r.stale?'hd-ok':'hd-warn';const stamp=Number.isFinite(Date.parse(r.stamp||''))?new Date(r.stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'—';const cell=el('td',''),a=el('a',league?'ประเทศและลีก':'รายละเอียดกีฬา');a.href=sportLink(r.id,date.value,league?'catalog?sport='+centers[r.id]:'overview');cell.append(a);if(r.kind){const b=el('a',league?'ภาพรวมลีก':'รายวัน');b.href=sportLink(r.id,date.value,league?'overview':'');cell.append(b)}
 const sportCode=centers[r.id]||secondary[r.id]||({tennis:'TN',badminton:'BD'})[r.id];
 const more=el('details','')
 more.className='hd-sections'
 more.append(el('summary','ทุกหัวข้อ'))
 if(sportCode)for(const [hub,label] of [['overview','ศูนย์กีฬา'],['timeline','ไทม์ไลน์'],['watch','ติดตาม'],['world','อันดับโลก'],['athletes','นักกีฬา'],['duel','H2H'],['seasons','รายฤดูกาล'],['fixtures','โปรแกรมล่วงหน้า'],['odds','ราคา A/B']]){
  const target=el('a',label);target.href='sports-center.html?hub='+hub+'&sport='+sportCode+(['timeline','overview','watch'].includes(hub)?'&day='+date.value:'')
  if(hub==='overview')cell.append(target)
  else more.append(target)
 }
 if(secondary[r.id]){
  for(const [tab,label] of [['standings','ตารางคะแนน'],['odds','ประวัติราคา']]){
   const target=el('a',label);target.href=sportLink(r.id,date.value,tab);more.append(target)
  }
 }
 if(sportCode)cell.append(more)
 if(secondary[r.id]&&!r.matches){
  const days=Object.keys(feeds.extra?.sports?.[r.id]?.dates||{}).sort()
  r.nearest=days.find(d=>d>day)||days.filter(d=>d<day).pop()
 }
 if(r.nearest){
  const link=el('a','ดูวันที่ '+new Date(r.nearest).toLocaleDateString('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'}));
  link.href=sportLink(r.id,r.nearest,'');cell.append(link);
 }
 tr.append(name,el('td',fmt(r.matches)),el('td',fmt(r.tournaments)),state,el('td',stamp),cell);body.append(tr)}
 q('[data-overview]').href='daily-overview.html?date='+date.value;drawTrend();
}
const trendBox=document.createElement('section');trendBox.className='hd-trend';trendBox.innerHTML='<h3>แนวโน้มการแข่งขัน · ทุกกีฬา / แยกกีฬา</h3><div class="home-controls"><label>กลุ่มกีฬา <select data-scope><option value="all">รวมทุกกีฬา</option><option value="main">10 กีฬาหลัก</option><option value="extra">9 กีฬาเสริม</option></select></label><label>ย้อนหลัง <select data-days><option value="7">7 วัน</option><option value="30" selected>30 วัน</option><option value="90">90 วัน</option><option value="365">365 วัน</option><option value="1095">3 ปี</option></select></label><label>ช่วง <select data-period><option value="day">รายวัน</option><option value="week" selected>รายสัปดาห์</option><option value="month">รายเดือน</option><option value="year">รายปี</option></select></label><label>ตัวชี้วัด <select data-metric><option value="matches">แมตช์</option><option value="tournaments">รายการ-วัน</option></select></label></div><p data-trend-note></p><div data-bars class="hd-bars"></div><p><small>Coverage = จำนวนคู่กีฬา-วันที่มีตัวเลข / จำนวนคู่กีฬา-วันที่คาดหวัง ไม่ใช่ความครบถ้วนของแมตช์ทั่วโลก · รายการ-วันอาจนับรายการเดิมหลายวัน</small></p>';
panel.append(trendBox);
const tq=s=>trendBox.querySelector(s);
for(const [id,name,kind] of sports)if(kind){const o=el('option',name);o.value=id;tq('[data-scope]').append(o)}
for(const sel of trendBox.querySelectorAll('select'))sel.addEventListener('change',drawTrend);
function drawTrend(){if(!loaded||!validDay(date.value))return;const end=date.value,d=new Date(end+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-Number(tq('[data-days]').value)+1);const scope=tq('[data-scope]').value,period=tq('[data-period]').value,metric=tq('[data-metric]').value,barBox=tq('[data-bars]'),note=tq('[data-trend-note]');barBox.replaceChildren();drawComparison();
 const data=trend(chartFeeds,d.toISOString().slice(0,10),end,period,metric,scope);
 if(data.length>366){note.textContent='เลือกช่วงรายสัปดาห์ เดือน หรือปี เพื่อลดจำนวนจุด';return}
 const known=data.reduce((n,g)=>n+g.known,0),expected=data.reduce((n,g)=>n+g.expected,0),sum=data.reduce((n,g)=>n+g.sum,0),max=Math.max(1,...data.map(g=>g.value??0));note.textContent='ยอดในช่วง '+fmt(known?sum:null)+' · Coverage '+(expected?(100*known/expected).toFixed(2)+'%':'—')+' ('+known+'/'+expected+')';
 const fragment=document.createDocumentFragment();
 for(const g of data){const row=el('div','');row.className='hd-bar-row';const a=el('a',g.key);a.href=(centers[scope]||secondary[scope])?sportLink(scope,g.first,''):'daily-overview.html?date='+g.first+(scope==='all'||scope==='main'||scope==='extra'?'&sports='+sports.filter(([id,,kind])=>kind&&inScope(id,scope)).map(([id])=>id).join(','):'&sports='+scope);const track=el('div','');track.className='hd-bar-track';const fill=el('span','');fill.style.width=100*(g.value??0)/max+'%';track.append(fill);const val=el('strong',fmt(g.value)),coverage=el('small',g.coverage===null?'—':g.coverage.toFixed(1)+'%');row.append(a,track,val,coverage);fragment.append(row)}barBox.append(fragment);
}
const compareBox=document.createElement('section');compareBox.className='hd-trend';compareBox.innerHTML='<h3>เปรียบเทียบจำนวนการแข่งขันระหว่างกีฬา</h3><div class="home-controls"><label>กลุ่มเปรียบเทียบ <select data-compare-scope><option value="all">ทุกกีฬาที่เชื่อมข้อมูล</option><option value="main">10 กีฬาหลัก</option><option value="extra">9 กีฬาเสริม</option></select></label></div><p data-compare-note></p><div class="home-table"><table><thead><tr><th scope="col">กีฬา</th><th scope="col">จำนวน</th><th scope="col">สัดส่วนยอดที่ทราบ</th><th scope="col">วันที่มีข้อมูล</th><th scope="col">Coverage วัน</th></tr></thead><tbody data-compare-rows></tbody></table></div><p><small>ใช้วันสิ้นสุด ช่วงย้อนหลัง และตัวชี้วัดเดียวกับกราฟด้านบน · สัดส่วนคำนวณจากยอดที่ทราบเท่านั้น · — คือไม่ทราบ ไม่ใช่ 0</small></p>';
panel.append(compareBox);
compareBox.querySelector('select').addEventListener('change',drawComparison);
function drawComparison(){
 if(!loaded||!validDay(date.value))return;
 const end=date.value,d=new Date(end+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-Number(tq('[data-days]').value)+1);
 const start=d.toISOString().slice(0,10),metric=tq('[data-metric]').value,scope=compareBox.querySelector('select').value;
 const data=compareSports(chartFeeds,start,end,metric,scope),tbody=compareBox.querySelector('tbody');tbody.replaceChildren();
 const sum=data.reduce((n,r)=>n+(r.value??0),0),known=data.filter(r=>r.value!==null).length;
 compareBox.querySelector('[data-compare-note]').textContent=start+' ถึง '+end+' · '+(metric==='matches'?'จำนวนแมตช์':'จำนวนรายการ-วัน')+' ที่ทราบ '+fmt(known?sum:null)+' · '+known+'/'+data.length+' กีฬา';
 const frag=document.createDocumentFragment();
 for(const r of data){const row=el('tr',''),name=el('th',''),a=el('a',r.name);name.scope='row';a.href=sportLink(r.id,end,centers[r.id]?'':'overview');name.append(a);
 const cell=el('td',''),track=el('div',''),fill=el('span','');track.className='hd-bar-track';fill.style.width=(r.share??0)+'%';track.append(fill);cell.append(el('strong',r.share===null?'—':r.share.toFixed(2)+'%'),track);
 row.append(name,el('td',fmt(r.value)),cell,el('td',r.known+'/'+r.days),el('td',r.coverage.toFixed(2)+'%'));frag.append(row)}
 tbody.append(frag);
}
function mountQuality(){
 const api=window.RallybookDashboardQuality;if(!api)return;
 const box=document.createElement('section');box.className='hd-trend';box.innerHTML='<h3>รายละเอียดการแข่งขันและ Coverage ราคา</h3><div class="home-controls"><button type="button" data-quality-core>โหลด 10 กีฬาหลัก</button><button type="button" data-quality-load>โหลดรายละเอียดทุกกีฬาในวันที่เลือก</button><a data-quality-link>ตรวจสอบคุณภาพข้อมูลเพิ่มเติม →</a></div><p data-quality-status role="status">โหลดเมื่อกดปุ่มเท่านั้น</p><div class="home-metrics" data-quality-metrics></div><div class="home-table"><table><thead><tr><th>กีฬา</th><th>แมตช์</th><th>รอแข่ง</th><th>กำลังแข่ง</th><th>จบแล้ว</th><th>ราคา A/B ครบ</th><th>Coverage</th><th>สถานะโหลด</th></tr></thead><tbody data-quality-rows></tbody></table></div><p><small>จำนวนแถว snapshot หลัก ไม่ใช่ Live Score · Coverage ราคาเฉพาะ 10 กีฬาหลัก = ราคา A/B ครบ / แถวที่รองรับการตรวจราคา · ไม่รวม MoviOdds · กีฬาที่โหลดไม่สำเร็จไม่รวมในยอด</small></p>';
 panel.append(box);
 const k=s=>box.querySelector(s),button=k('[data-quality-load]'),coreButton=k('[data-quality-core]'),message=k('[data-quality-status]'),body=k('[data-quality-rows]'),grid=k('[data-quality-metrics]'),link=k('[data-quality-link]');let generation=0;
 function reset(){generation++;button.disabled=coreButton.disabled=false;grid.replaceChildren();body.replaceChildren();message.textContent='กดโหลดรายละเอียดของวันที่เลือก';link.href='daily-overview.html?date='+date.value+'#quality-panel'}
 date.addEventListener('change',reset);reset();
 const breakdownBox=document.createElement('section');breakdownBox.className='hd-trend';breakdownBox.innerHTML='<h3>วิเคราะห์ลีกและประเทศ · วันที่เลือก</h3><div class="home-controls"><label>มุมมอง <select data-b-mode><option value="league">ลีก / รายการ</option><option value="country">ประเทศ</option></select></label><label>กีฬา <select data-b-sport><option value="">ทุกกีฬาที่โหลดสำเร็จ</option></select></label><label>ประเทศ <select data-b-country><option value="">ทุกประเทศ</option></select></label><label>ค้นหา <input type="search" data-b-query placeholder="ลีก / ประเทศ"></label><label>แสดง <select data-b-limit><option value="20">20 รายการ</option><option value="50">50 รายการ</option><option value="100">100 รายการ</option><option value="all">ทั้งหมด</option></select></label></div><p data-b-status role="status"></p><div class="home-table"><table><thead><tr><th scope="col">ประเทศ</th><th scope="col">ลีก / รายการ</th><th scope="col">กีฬา</th><th scope="col">แมตช์</th><th scope="col">สัดส่วนในผลกรอง</th></tr></thead><tbody data-b-rows></tbody></table></div><p><small>ใช้ข้อมูล snapshot ที่โหลดแล้ว ไม่เรียก API เพิ่ม · ชื่อประเทศตามข้อมูลต้นทาง ไม่รวมชื่อสะกดต่างกันอัตโนมัติ · ลีกชื่อเดียวกันต่างกีฬาหรือประเทศแยกกัน · ไม่ระบุคงไว้ · ไม่รวมกีฬาที่โหลดไม่สำเร็จ</small></p>';
 box.append(breakdownBox);
 const bk=sel=>breakdownBox.querySelector(sel),sportSelect=bk('[data-b-sport]'),countrySelect=bk('[data-b-country]'),brows=bk('[data-b-rows]'),bstatus=bk('[data-b-status]');let bitems=[],bday='';
 const sportName=id=>sports.find(x=>x[0]===id)?.[1]||id;
 function optionList(select,first,values){const prev=select.value;select.replaceChildren(new Option(first,''),...values.map(([value,label])=>new Option(label,value)));if(values.some(([v])=>v===prev))select.value=prev}
 function clearBreakdown(){bitems=[];bday='';optionList(sportSelect,'ทุกกีฬาที่โหลดสำเร็จ',[]);optionList(countrySelect,'ทุกประเทศ',[]);brows.replaceChildren();bstatus.textContent='กรุณาโหลดรายละเอียดในวันที่เลือกก่อน'}
 function drawBreakdown(){brows.replaceChildren();if(!bday){bstatus.textContent='กรุณาโหลดรายละเอียดในวันที่เลือกก่อน';return}
 const mode=bk('[data-b-mode]').value,sport=sportSelect.value,country=countrySelect.value,query=bk('[data-b-query]').value,limit=bk('[data-b-limit]').value;
 const data=api.breakdown(bitems,{mode,sport,country,query}),total=data.reduce((n,g)=>n+g.matches,0),shown=limit==='all'?data:data.slice(0,Number(limit));
 bstatus.textContent=bday+' · '+data.length+' กลุ่ม · '+fmt(total)+' แมตช์ตามผลกรอง · แสดง '+shown.length+' กลุ่ม · โหลดสำเร็จ '+bitems.filter(x=>x.value).length+'/'+bitems.length+' กีฬา';
 const frag=document.createDocumentFragment();for(const g of shown){const row=el('tr',''),cell=el('td','');for(const id of g.sports){const a=el('a',sportName(id));a.href=sportLink(id,bday,centers[id]?'catalog?sport='+centers[id]+'&q='+encodeURIComponent(g.title||g.country):'overview');cell.append(a)}const share=total?100*g.matches/total:null;row.append(el('td',g.country),el('td',g.title||'—'),cell,el('td',fmt(g.matches)),el('td',share===null?'—':share.toFixed(2)+'%'));frag.append(row)}brows.append(frag);
 }
 function setBreakdown(results,day){bitems=results;bday=day;optionList(sportSelect,'ทุกกีฬาที่โหลดสำเร็จ',results.filter(x=>x.value).map(x=>[x.id,sportName(x.id)]));const countries=[...new Set(api.breakdown(results,{mode:'country'}).map(x=>x.country))].sort((a,b)=>a.localeCompare(b,'th'));optionList(countrySelect,'ทุกประเทศ',countries.map(c=>[c,c]));drawBreakdown()}
 for(const select of breakdownBox.querySelectorAll('select'))select.addEventListener('change',drawBreakdown);bk('[data-b-query]').addEventListener('input',drawBreakdown);
 date.addEventListener('change',clearBreakdown);clearBreakdown();

 const resultBox=document.createElement('section');resultBox.className='hd-trend';resultBox.innerHTML='<h3>ผลการแข่งขัน A ชนะ / B ชนะ / เสมอ</h3><p data-result-note role="status">โหลดรายละเอียดของวันที่เลือกก่อน</p><div class="home-table"><table><thead><tr><th>กีฬา</th><th>จบแล้ว</th><th>A ชนะ</th><th>B ชนะ</th><th>เสมอ</th><th>ไม่ยืนยัน</th><th>ขัดแย้ง</th><th>Coverage ผล</th><th>A / B / เสมอ (%)</th></tr></thead><tbody data-result-rows></tbody></table></div><p><small>นับเฉพาะสถานะ completed ที่ระบุผู้ชนะจากต้นทาง · ไม่อนุมานจากสกอร์ · A/B คือฝ่ายในรายการ ไม่ใช่ทีมเดียวกันทุกแมตช์ · ไม่ใช่อัตราชนะของผู้เล่นหรือทีม</small></p>';box.append(resultBox);
 const pct=v=>v==null?'—':v.toFixed(2)+'%';
 function drawResults(items){const tbody=resultBox.querySelector('tbody');tbody.replaceChildren();const good=items.filter(x=>x.value),total=api.combine(good.map(x=>x.value));resultBox.querySelector('[data-result-note]').textContent=good.length?('ผลที่ระบุได้ '+total.resultMetrics.confirmed+'/'+total.resultMetrics.completed+' แมตช์จบแล้ว · โหลด '+good.length+'/'+items.length+' กีฬา'):'ไม่มี snapshot ที่โหลดสำเร็จ';for(const x of [...items,{id:'รวมเฉพาะที่โหลดได้',value:good.length?total:null}]){const tr=el('tr',''),m=x.value,r=m?.results,v=m?.resultMetrics;tr.append(el('th',sportName(x.id)),el('td',fmt(v?.completed??null)),el('td',fmt(r?.a??null)),el('td',fmt(r?.b??null)),el('td',fmt(r?.draw??null)),el('td',fmt(r?.unknown??null)),el('td',fmt(r?.conflict??null)),el('td',pct(v?.coverage)),el('td',[v?.aPct,v?.bPct,v?.drawPct].map(pct).join(' / ')));tbody.append(tr)}}
 function clearResults(){resultBox.querySelector('tbody').replaceChildren();resultBox.querySelector('[data-result-note]').textContent='โหลดรายละเอียดของวันที่เลือกก่อน'}
 date.addEventListener('change',clearResults);
 const priceBox=document.createElement('section');priceBox.className='hd-trend';priceBox.innerHTML='<h3>การกระจายข้อมูลราคา A/B ตามช่วง</h3><div class="home-controls"><label>กีฬา <select data-price-sport><option value="">รวมกีฬาที่โหลดสำเร็จ</option></select></label></div><p data-price-note role="status">โหลดรายละเอียดของวันที่เลือกก่อน</p><div class="home-table"><table><thead><tr><th scope="col">ช่วงราคา</th><th scope="col">จำนวน A</th><th scope="col">สัดส่วน A</th><th scope="col">จำนวน B</th><th scope="col">สัดส่วน B</th></tr></thead><tbody></tbody></table></div><p><small>สถิติการกระจายข้อมูลที่จัดเก็บเท่านั้น · สัดส่วนแยกตัวหาร A/B ตามจำนวนราคาที่ผ่านเกณฑ์ · ไม่รวม MoviOdds · ไม่แสดงผลตอบแทนหรือคำแนะนำเดิมพัน</small></p>';box.append(priceBox);
 const priceSelect=priceBox.querySelector('select'),priceBody=priceBox.querySelector('tbody'),priceNote=priceBox.querySelector('[data-price-note]');let priceItems=[];
 function clearPrices(){priceItems=[];priceBody.replaceChildren();priceSelect.replaceChildren(new Option('รวมกีฬาที่โหลดสำเร็จ',''));priceNote.textContent='โหลดรายละเอียดของวันที่เลือกก่อน'}
 function drawPrices(){priceBody.replaceChildren();const items=priceItems.filter(x=>x.value&&(!priceSelect.value||x.id===priceSelect.value));if(!items.length){priceNote.textContent='ไม่มีข้อมูลที่โหลดสำเร็จในขอบเขตนี้';return}
 const p=api.combine(items.map(x=>x.value)).priceRanges;
 priceNote.textContent='ราคา A ที่ผ่านเกณฑ์ '+p.a.valid+' · B '+p.b.valid+' · โหลด '+items.length+' กีฬา';
 for(const g of api.rangeRows(p)){const tr=el('tr','');tr.append(el('th',g.label),el('td',p.a.valid?fmt(g.a):'—'),el('td',pct(g.aPct)),el('td',p.b.valid?fmt(g.b):'—'),el('td',pct(g.bPct)));priceBody.append(tr)}
 for(const [label,key] of [['ไม่มี / ไม่ถูกต้อง','missing'],['ราคาไม่ยืนยัน','unverified'],['ไม่รองรับ','unsupported']]){const tr=el('tr','');tr.append(el('th',label),el('td',fmt(p.a[key])),el('td','—'),el('td',fmt(p.b[key])),el('td','—'));priceBody.append(tr)}
 }
 function setPrices(items){priceItems=items;priceSelect.replaceChildren(new Option('รวมกีฬาที่โหลดสำเร็จ',''),...items.filter(x=>x.value).map(x=>new Option(sportName(x.id),x.id)));drawPrices()}
 priceSelect.addEventListener('change',drawPrices);date.addEventListener('change',clearPrices);
 const targetBox=document.getElementById('five-sport-coverage')||document.createElement('section');targetBox.className='hd-trend';targetBox.id='five-sport-coverage';targetBox.innerHTML='<h3>ความครบถ้วนของข้อมูล 10 กีฬาหลัก · เป้าหมาย 90%</h3><p data-target-note role="status">โหลดรายละเอียดของวันที่เลือกก่อน</p><div class="home-table"><table><thead><tr><th scope="col">กีฬา</th><th scope="col">แมตช์ในดัชนี</th><th scope="col">แถวที่โหลด</th><th scope="col">ราคา A/B ครบ</th><th scope="col">Coverage ราคา</th><th scope="col">ขาดถึง 90%</th><th scope="col">ผลยืนยัน / จบแล้ว</th><th scope="col">Coverage ผล</th><th scope="col">ขาดผลถึง 90%</th><th scope="col">ID ขาด / ซ้ำ</th><th scope="col">สถานะตรวจสอบ</th></tr></thead><tbody></tbody></table></div><p><small>เป้าหมายคิดจากจำนวนแมตช์ที่จัดเก็บในวันที่เลือก ไม่ใช่จำนวนแมตช์ทั่วโลก · ราคาใช้คู่ A/B ที่ผ่านเกณฑ์เดิม · ผลใช้แมตช์ completed · จำนวนขาด = ปัดขึ้น 90% ของตัวหาร ลบจำนวนที่ครบ · ตรวจจำนวนกับดัชนี ณ ตอนเริ่มโหลด ไม่ใช่การยืนยัน ID ตรงกันทั้งหมด · ไม่ใช้ข้อมูล 0 หรือโหลดไม่สำเร็จเป็น 100% · ไม่เรียก Provider เพิ่ม</small></p>';box.append(targetBox);
 const targetBody=targetBox.querySelector('tbody'),targetNote=targetBox.querySelector('[data-target-note]');
 const targetLabels={load_failed:'โหลดไม่ได้',invalid_snapshot:'snapshot ไม่สอดคล้อง',index_unknown:'ไม่ทราบยอดดัชนี',count_mismatch:'จำนวนไม่ตรงดัชนี',identity_issue:'ID ขาด / ซ้ำ',empty:'ไม่มีแถว · ไม่ประเมิน',checked:'ตรวจจำนวนและ ID ภายในแล้ว'};
 function clearTargets(){targetBody.replaceChildren();targetNote.textContent='โหลดรายละเอียดของวันที่เลือกก่อน'}
 function drawTargets(items,indexRows,day){
  targetBody.replaceChildren();const targets=api.coverageTargets(items,indexRows);
  const eligible=targets.filter(r=>r.oddsGap!==null),resultEligible=targets.filter(r=>r.resultGap!==null);
  targetNote.textContent=day+' · ราคาเข้าเป้า '+eligible.filter(r=>r.oddsTarget==='met').length+'/'+eligible.length+' กีฬาที่ประเมินได้ · ผลเข้าเป้า '+resultEligible.filter(r=>r.resultTarget==='met').length+'/'+resultEligible.length+' · ประเมินราคาได้ '+eligible.length+'/'+targets.length+' กีฬา';
  for(const r of targets){const tr=el('tr',''),th=el('th',sportName(r.id));th.scope='row';
   const odds=el('td',pct(r.oddsPct)),result=el('td',pct(r.resultPct)),og=el('td',fmt(r.oddsGap)),rg=el('td',fmt(r.resultGap));
   odds.className=og.className=r.oddsTarget==='met'?'hd-ok':'hd-warn';result.className=rg.className=r.resultTarget==='met'?'hd-ok':'hd-warn';
   const state=el('td',targetLabels[r.state]);state.className=r.state==='checked'?'hd-ok':'hd-warn';
   tr.append(th,el('td',fmt(r.indexed)),el('td',fmt(r.rows)),el('td',fmt(r.both)),odds,og,el('td',fmt(r.confirmed)+' / '+fmt(r.completed)),result,rg,el('td',fmt(r.missingIds)+' / '+fmt(r.duplicateIds)),state);targetBody.append(tr);
  }
 }
 date.addEventListener('change',clearTargets);
 const show=(results,day)=>{grid.replaceChildren();body.replaceChildren();const good=results.filter(x=>x.value),t=api.combine(good.map(x=>x.value));for(const [label,value] of [['กีฬาที่โหลดสำเร็จ',good.length+' / '+results.length],['แมตช์ที่โหลดได้',fmt(good.length?t.rows:null)],['รอแข่งขัน',fmt(good.length?t.states.scheduled:null)],['จบการแข่งขัน',fmt(good.length?t.states.completed:null)],['Coverage ราคา A/B',t.coverage===null?'—':t.coverage.toFixed(2)+'%']]){const card=el('div','');card.append(el('small',label),el('strong',value));grid.append(card)}
 for(const x of results){const tr=el('tr',''),th=el('th','');th.scope='row';const a=el('a',sports.find(y=>y[0]===x.id)?.[1]||x.id);a.href=sportLink(x.id,day,centers[x.id]?'':'overview');th.append(a);const m=x.value;tr.append(th,el('td',fmt(m?.rows??null)),el('td',fmt(m?.states.scheduled??null)),el('td',fmt(m?.states.live??null)),el('td',fmt(m?.states.completed??null)),el('td',fmt(m?.eligible?m.prices.both:null)),el('td',m?.coverage!=null?m.coverage.toFixed(2)+'%':'—'),el('td',m?(x.id==='badminton'?'โหลดสำเร็จ · รอยืนยันผล '+fmt(x.pending)+' · เฉพาะไฟล์หลัก':'โหลดสำเร็จ'):x.error||'กำลังโหลด'));body.append(tr)}};
 async function loadQuality(coreOnly){const day=date.value;if(!validDay(day))return;const gen=++generation,indexRows=rows(feeds,day);button.disabled=coreButton.disabled=true;clearBreakdown();clearResults();clearPrices();clearTargets();grid.replaceChildren();body.replaceChildren();const results=(coreOnly?api.supported.filter(mainSport):api.supported).map(id=>({id}));let cursor=0,finished=0;message.textContent='กำลังโหลด 0 / '+results.length;
 async function worker(){while(gen===generation&&cursor<results.length){const x=results[cursor++];try{
   if(x.id==='badminton'){
    const board=await window.RallybookHomeGames.badmintonPrimary(day);
    x.value=api.summarize(board,x.id);
    x.pending=board.matches.filter(m=>m.status==='unconfirmed').length;
   }else x.value=await api.readSnapshot(x.id,day);
  }catch(e){x.error='โหลดไม่ได้: '+e.message}if(gen!==generation)return;finished++;message.textContent='กำลังโหลด '+finished+' / '+results.length}}
 await Promise.all(Array.from({length:3},worker));if(gen!==generation)return;show(results,day);setBreakdown(results,day);drawResults(results);setPrices(results);drawTargets(results,indexRows,day);message.textContent='วันที่ '+day+' · โหลดสำเร็จ '+results.filter(x=>x.value).length+' / '+results.length+' กีฬา'+(coreOnly?' · เฉพาะ 10 กีฬาหลัก':'');button.disabled=coreButton.disabled=false}
 button.onclick=()=>loadQuality(false);coreButton.onclick=()=>loadQuality(true);
}
function mountHistoricalRankQuality(){
 const box=document.createElement('section');box.className='hd-trend';box.innerHTML='<h3>Historical Ranking Quality · ฟุตบอล / บาส / วอลเลย์บอล</h3><div class="home-controls"><button type="button">โหลด Coverage ทั้ง 3 กีฬา</button></div><p role="status">กดโหลดรายงานล่าสุดจากคลัง · ไม่ขึ้นกับวันที่เลือกใน Dashboard รายวัน</p><div class="home-table"><table><thead><tr><th>กีฬา</th><th>วันที่บันทึก</th><th>แมตช์จบ</th><th>อันดับ A</th><th>อันดับ B</th><th>ครบ A/B</th><th>เปรียบเทียบได้</th><th>ราคาก่อนแข่ง</th><th>พร้อมสร้างกราฟ</th><th>ขาดอันดับถึง 90%</th><th>ขาดกราฟถึง 90%</th></tr></thead><tbody></tbody></table></div><p><small>เปอร์เซ็นต์จากแมตช์จบในคลังที่ตรวจสอบแล้ว ไม่ใช่การแข่งขันทั้งหมดทั่วโลก · รวมถ่วงน้ำหนักด้วยจำนวนแมตช์ · จำนวนขาดรวมเป็นผลรวมเป้าหมายของแต่ละกีฬา · — ไม่ใช่ 0%</small></p>';panel.append(box);
 const button=box.querySelector('button'),message=box.querySelector('[role=status]'),body=box.querySelector('tbody');
 const pc=(r,k)=>r?.completed?((100*r[k]/r.completed).toFixed(2)+'%'):'—';
 button.onclick=async()=>{button.disabled=true;message.textContent='กำลังโหลดรายงานจากคลัง…';body.replaceChildren();try{
  const items=await Promise.all(historicalRankSports.map(async id=>{try{
   const response=await fetch('sports-detail/'+id+'/historical-ranks.json.gz',{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);
   const bytes=await response.arrayBuffer(),head=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
   const doc=head[0]===31&&head[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));
   return {id,value:historicalRankSummary(doc,id)};
  }catch(e){return {id,error:String(e.message||e)}}}));
  const total=historicalRankCombined(items);
  for(const item of [...items,{id:'รวมเฉพาะที่โหลดได้',value:total}]){
   const r=item.value,tr=el('tr','');tr.append(el('th',sports.find(x=>x[0]===item.id)?.[1]||item.id),el('td',r?.day??(item.error?'โหลดไม่สำเร็จ':'—')),el('td',fmt(r?.completed??null)),...historicalRankMetrics.map(k=>el('td',pc(r,k))),el('td',fmt(r?.missingBothTarget??null)),el('td',fmt(r?.missingChartTarget??null)));body.append(tr);
  }
  message.textContent='โหลด '+(total?.loaded??0)+'/3 กีฬา · '+(total?.day?'วันที่บันทึกตรงกัน '+total.day:'วันที่บันทึกอาจต่างกันหรือไม่ทราบ')+(items.some(x=>x.error)?' · มีรายงานที่โหลดไม่ได้':'');
 }finally{button.disabled=false}};
}
// Use a single clock for the dashboard and the selected sport. A new release
// can add fixtures to an already cached month, even on the same Bangkok day.
function schedule(){
 clearTimeout(timer);
 if(document.hidden)return;
 const midnight=Date.parse(today()+'T00:00:00+07:00')+86400000;
 const delay=followToday?Math.min(600000,Math.max(100,midnight-Date.now()+50)):600000;
 timer=setTimeout(refreshVisible,delay);
}
async function load(manual=false){
 const n=++epoch;
 refresh.disabled=true;
 status.textContent='กำลังโหลดดัชนี 4 ชุด…';
 const result=await Promise.allSettled(Object.entries({...paths,release:'release-status.json'}).map(async([key,path])=>{
  const r=await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(12000)});
  if(!r.ok)throw Error('HTTP '+r.status);
  const data=await r.json();
  if(key==='release')return [key,data];
  const obj=key==='tennis'?data?.dates:data?.sports;
  if(!obj||typeof obj!=='object'||Array.isArray(obj))throw Error('invalid index');
  return [key,data];
 }));
 if(n!==epoch)return;
 feeds=Object.fromEntries(result.filter(r=>r.status==='fulfilled').map(r=>r.value));
 const release=feeds.release;delete feeds.release;
 const loadedCount=Object.keys(feeds).length;
 if(feeds.supplement)feeds.extra={...feeds.extra,sports:{...feeds.extra?.sports,...feeds.supplement.sports}};
 feeds.tennis=withLiveTennis(feeds.tennis,release);
 const day=today(),rollover=followToday&&date.value!==day;
 const previous=loaded,next=release?.commit||'';
 if(manual||rollover||previous&&(!next||next!==releaseId))window.RallybookHomeGames?.invalidate?.();
 releaseId=next;loaded=true;refresh.disabled=false;
 status.textContent='โหลดดัชนี '+loadedCount+'/4 ชุด · ตรวจเมื่อ '+new Date().toLocaleString('th-TH',{timeZone:'Asia/Bangkok'});
 if(rollover){
  // Trigger the existing date change handlers, including detail resets, without
  // pinning the new date in the URL. User changes still pin the selected day.
  date.value=day;rolling=true;
  try{date.dispatchEvent(new Event('change',{bubbles:true}))}finally{rolling=false}
 }else{
  draw();
  if(previous)date.dispatchEvent(new Event('rb-daily-refresh'));
 }
 schedule();
}
date.addEventListener('change',()=>{
 if(!validDay(date.value))return;
 if(!rolling){
  followToday=false;date.dataset.followToday='false';
  const u=new URL(location.href);u.searchParams.set('date',date.value);u.searchParams.delete('day');
  history.replaceState(null,'',u);
 }
 draw();
});
refresh.onclick=()=>load(true);
function refreshVisible(){
 clearTimeout(timer);
 if(!document.hidden&&!refresh.disabled)load();
}
document.addEventListener('visibilitychange',refreshVisible);
mountQuality();mountHistoricalRankQuality();load();
})();