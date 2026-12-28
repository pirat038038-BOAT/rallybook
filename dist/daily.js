(()=>{
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const thaiCalendar=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'});
function bangkokDay(now=Date.now()){return thaiCalendar.format(now)}
let TODAY=bangkokDay();
const statusNames={scheduled:'รอแข่งขัน',live:'กำลังแข่งขัน ณ เวลาที่เก็บข้อมูล',completed:'จบการแข่งขัน',retired:'ถอนตัวระหว่างแข่ง',walkover:'ถอนตัวก่อนแข่ง / W/O',cancelled:'ยกเลิกการแข่งขัน',unconfirmed:'รอตรวจสอบข้อมูล',postponed:'เลื่อนการแข่งขัน'};
const surfaceNames={HARD:'ฮาร์ดคอร์ต',CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',CARPET:'คอร์ตพรม',MIXED:'หลายพื้นสนาม (ตามแมตช์)'};
// Reuse formatters rather than constructing hundreds of Intl objects per table render.
const dailyEvidenceTime=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const dailyEvidenceDate=new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',year:'numeric',month:'numeric',day:'numeric',hour:'numeric',minute:'numeric',second:'numeric'});
const dailyPriceFormat=new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:3});
const dailyPrizeFormat=new Intl.NumberFormat('en-US',{maximumFractionDigits:2});
const dailyNumericCollator=new Intl.Collator('th',{numeric:true});
const countries=new Intl.DisplayNames(['th'],{type:'region'});
let countryMap;
function dailyCountryMap(){
 if(countryMap)return countryMap;
 const english=new Intl.DisplayNames(['en'],{type:'region'}),map=new Map();
 for(let a=65;a<=90;a++)for(let b=65;b<=90;b++){const code=String.fromCharCode(a,b);if(new Intl.Locale('und-'+code).region===code)map.set(english.of(code).toLowerCase(),code)}
 for(const [name,code] of Object.entries({'turkey':'TR','czech republic':'CZ','great britain':'GB','korea':'KR','russian federation':'RU','chinese taipei':'TW','ivory coast':'CI'}))map.set(name,code);
 countryMap=map;return map;
}
const ioc={"ABW":"AW","AFG":"AF","AGO":"AO","AIA":"AI","ALA":"AX","ALB":"AL","AND":"AD","ARE":"AE","ARG":"AR","ARM":"AM","ASM":"AS","ATA":"AQ","ATF":"TF","ATG":"AG","AUS":"AU","AUT":"AT","AZE":"AZ","BDI":"BI","BEL":"BE","BEN":"BJ","BES":"BQ","BFA":"BF","BGD":"BD","BGR":"BG","BHR":"BH","BHS":"BS","BIH":"BA","BLM":"BL","BLR":"BY","BLZ":"BZ","BMU":"BM","BOL":"BO","BRA":"BR","BRB":"BB","BRN":"BN","BTN":"BT","BVT":"BV","BWA":"BW","CAF":"CF","CAN":"CA","CCK":"CC","CHE":"CH","CHL":"CL","CHN":"CN","CIV":"CI","CMR":"CM","COD":"CD","COG":"CG","COK":"CK","COL":"CO","COM":"KM","CPV":"CV","CRI":"CR","CUB":"CU","CUW":"CW","CXR":"CX","CYM":"KY","CYP":"CY","CZE":"CZ","DEU":"DE","DJI":"DJ","DMA":"DM","DNK":"DK","DOM":"DO","DZA":"DZ","ECU":"EC","EGY":"EG","ERI":"ER","ESH":"EH","ESP":"ES","EST":"EE","ETH":"ET","FIN":"FI","FJI":"FJ","FLK":"FK","FRA":"FR","FRO":"FO","FSM":"FM","GAB":"GA","GBR":"GB","GEO":"GE","GGY":"GG","GHA":"GH","GIB":"GI","GIN":"GN","GLP":"GP","GMB":"GM","GNB":"GW","GNQ":"GQ","GRC":"GR","GRD":"GD","GRL":"GL","GTM":"GT","GUF":"GF","GUM":"GU","GUY":"GY","HKG":"HK","HMD":"HM","HND":"HN","HRV":"HR","HTI":"HT","HUN":"HU","IDN":"ID","IMN":"IM","IND":"IN","IOT":"IO","IRL":"IE","IRN":"IR","IRQ":"IQ","ISL":"IS","ISR":"IL","ITA":"IT","JAM":"JM","JEY":"JE","JOR":"JO","JPN":"JP","KAZ":"KZ","KEN":"KE","KGZ":"KG","KHM":"KH","KIR":"KI","KNA":"KN","KOR":"KR","KWT":"KW","LAO":"LA","LBN":"LB","LBR":"LR","LBY":"LY","LCA":"LC","LIE":"LI","LKA":"LK","LSO":"LS","LTU":"LT","LUX":"LU","LVA":"LV","MAC":"MO","MAF":"MF","MAR":"MA","MCO":"MC","MDA":"MD","MDG":"MG","MDV":"MV","MEX":"MX","MHL":"MH","MKD":"MK","MLI":"ML","MLT":"MT","MMR":"MM","MNE":"ME","MNG":"MN","MNP":"MP","MOZ":"MZ","MRT":"MR","MSR":"MS","MTQ":"MQ","MUS":"MU","MWI":"MW","MYS":"MY","MYT":"YT","NAM":"NA","NCL":"NC","NER":"NE","NFK":"NF","NGA":"NG","NIC":"NI","NIU":"NU","NLD":"NL","NOR":"NO","NPL":"NP","NRU":"NR","NZL":"NZ","OMN":"OM","PAK":"PK","PAN":"PA","PCN":"PN","PER":"PE","PHL":"PH","PLW":"PW","PNG":"PG","POL":"PL","PRI":"PR","PRK":"KP","PRT":"PT","PRY":"PY","PSE":"PS","PYF":"PF","QAT":"QA","REU":"RE","ROU":"RO","RUS":"RU","RWA":"RW","SAU":"SA","SDN":"SD","SEN":"SN","SGP":"SG","SGS":"GS","SHN":"SH","SJM":"SJ","SLB":"SB","SLE":"SL","SLV":"SV","SMR":"SM","SOM":"SO","SPM":"PM","SRB":"RS","SSD":"SS","STP":"ST","SUR":"SR","SVK":"SK","SVN":"SI","SWE":"SE","SWZ":"SZ","SXM":"SX","SYC":"SC","SYR":"SY","TCA":"TC","TCD":"TD","TGO":"TG","THA":"TH","TJK":"TJ","TKL":"TK","TKM":"TM","TLS":"TL","TON":"TO","TTO":"TT","TUN":"TN","TUR":"TR","TUV":"TV","TWN":"TW","TZA":"TZ","UGA":"UG","UKR":"UA","UMI":"UM","URY":"UY","USA":"US","UZB":"UZ","VAT":"VA","VCT":"VC","VEN":"VE","VGB":"VG","VIR":"VI","VNM":"VN","VUT":"VU","WLF":"WF","WSM":"WS","YEM":"YE","ZAF":"ZA","ZMB":"ZM","ZWE":"ZW","GER":"DE","SUI":"CH","NED":"NL","CRO":"HR","DEN":"DK","GRE":"GR","LAT":"LV","MON":"MC","POR":"PT","RSA":"ZA","SLO":"SI","TPE":"TW","BUL":"BG","CHI":"CL","INA":"ID","PAR":"PY","PHI":"PH","ZIM":"ZW"};
function country(value){if(!value)return 'ไม่ระบุประเทศ';const code=ioc[value]||(/^[A-Z]{2}$/.test(value)?value:dailyCountryMap().get(String(value).toLowerCase()));return code?countries.of(code):value}
let registry,index,upcoming,calendar,ready,registryReady,upcomingReady,calendarReady,careerHighData={},careerHighWtaByURL={},editionSurfaces={};
let highRequest=null,highAttempt=null,highLoaded=false,highState='idle';
function dailyFetchPriority(path){
 if(path==='daily/index.json'||path.startsWith('daily/dates/'))return 'high';
 if(path.startsWith('career-high.')||path==='daily/upcoming.json'||path==='daily/upcoming-registry.json'||path==='daily/tournaments.json')return 'low';
 return 'auto';
}
const get=(path,signal)=>fetch(path.startsWith('daily/dates/')?path+'.gz':path,{cache:'no-store',priority:dailyFetchPriority(path),...(signal?{signal}:{})}).then(async r=>{
 if(!r.ok)throw Error('HTTP '+r.status);
 if(!path.startsWith('daily/dates/')&&!path.endsWith('.gz'))return r.json();
 const bytes=await r.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
 if(header[0]===31&&header[1]===139)return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
 return JSON.parse(new TextDecoder().decode(bytes));
});
// Native HTML may still be from an earlier deployment; this optional module must not block fixtures.
function ensureCareerHighResolver(){
 if(window.RallybookCareerHigh?.resolve&&window.RallybookCareerHigh?.savedRecord)return Promise.resolve(window.RallybookCareerHigh);
 if(window.RallybookCareerHighLoading)return window.RallybookCareerHighLoading;
 const request=new Promise(resolve=>{
  if(!document.head?.appendChild||!document.createElement){resolve(null);return}
  const script=document.createElement('script');script.fetchPriority='low';script.src='/api/data/career-high-resolver.js?v=20261215-r28';
  let timer,finished=false;
  const done=()=>{if(finished)return;finished=true;if(timer)window.clearTimeout?.(timer);resolve(window.RallybookCareerHigh?.resolve&&window.RallybookCareerHigh?.savedRecord?window.RallybookCareerHigh:null)};
  script.onload=done;script.onerror=done;
  timer=window.setTimeout?.(done,10000);
  try{document.head.appendChild(script)}catch{done()}
 }).finally(()=>{if(window.RallybookCareerHighLoading===request)delete window.RallybookCareerHighLoading});
 window.RallybookCareerHighLoading=request;return request;
}
// Use the same API route as the published reader. Each fallback gets its own
// timeout so a failed gzip request cannot abort the legacy JSON request.
async function fetchCareerHighAsset(path){
 const routes=path==='career-high.json.gz'?['/api/data/'+path,'/api/data/career-high-daily.json',path]:['/api/data/'+path,path];
 let error;
 for(const route of routes){
  const controller=typeof AbortController==='function'?new AbortController():null;
  const timer=controller&&window.setTimeout?.(()=>controller.abort(),30000);
  try{
   const response=await fetch(route,{cache:'no-store',priority:'auto',...(controller?{signal:controller.signal}:{})});
   if(!response.ok)throw Error('HTTP '+response.status+' '+route);
   const bytes=await response.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
   const data=header[0]===31&&header[1]===139?
    await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():
    JSON.parse(new TextDecoder().decode(bytes));
   if(!data||typeof data!=='object'||!['players','atpPlayers','explorerPlayers','archiveBestPlayers'].some(k=>data[k]&&typeof data[k]==='object'&&Object.keys(data[k]).length))throw Error('Invalid saved career-high dataset '+route);
   if(route.endsWith('/career-high-daily.json')&&data.transport!=='daily-career-high-v1')throw Error('Invalid Daily rank projection');
   // Never downgrade a successfully loaded snapshot to older or undated data.
   const previous=Date.parse(careerHighData?.combinedCoverage?.checkedAt||'');
   const incoming=Date.parse(data?.combinedCoverage?.checkedAt||'');
   if(highLoaded&&Number.isFinite(previous)&&(!Number.isFinite(incoming)||incoming<previous))throw Error('Older career-high snapshot');
   return data;
  }catch(e){error=e}finally{if(timer)window.clearTimeout?.(timer)}
 }
 throw error||Error('Career high asset unavailable');
}
function refreshCareerHigh(now=Date.now()){
 if(highRequest)return highRequest;
 if(highAttempt!==null&&now>=highAttempt&&now-highAttempt<120000)return Promise.resolve(highLoaded);
 highAttempt=now;highState='loading';
 highRequest=(async()=>{
  try{
   const resolver=await ensureCareerHighResolver();
   if(!resolver)throw Error('career high resolver unavailable');
   const h=await (resolver.readProfileData?resolver.readProfileData(fetchCareerHighAsset):fetchCareerHighAsset('career-high.json'));
   if(!h||typeof h!=='object'||!['players','atpPlayers','explorerPlayers','archiveBestPlayers'].some(k=>h[k]&&typeof h[k]==='object'&&Object.keys(h[k]).length))throw Error('invalid saved career-high dataset');
   const nextIndex=resolver.buildCareerHighWtaIndex(h);
   careerHighData=h;careerHighWtaByURL=nextIndex;highLoaded=true;highState='ready';
  }catch(e){highState=highLoaded?'retained':'unavailable';console.warn('Career high profile load failed',e)}
  return highLoaded;
 })().finally(()=>{
  highRequest=null;
  if(initialized&&lastLoadedDailyDate===value('daily-date')&&value('section-select')==='daily'){
   try{if(!refreshRenderedCareerHigh())drawDaily()}catch(e){console.warn('Career high redraw deferred',e)}
  }
 });
 return highRequest;
}
function ensure(prefetchDate,verifiedIndex){if(!ready){
 // Only archived days have a legacy date file. Start that file as soon as
 // the index resolves, without waiting for surface or profile metadata.
 const indexRequest=verifiedIndex?Promise.resolve(verifiedIndex):get('daily/index.json');
 const indexed=indexRequest.then(i=>{
  if(typeof prefetchDate==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(prefetchDate)&&Object.hasOwn(i?.dates||{},prefetchDate))
   dailyPrimaryRequest(prefetchDate).catch(()=>{});
  return i;
 });
 ready=Promise.all([indexed,get('daily/edition-surfaces.json').catch(()=>({}))]).then(([i,surfaces])=>{
 editionSurfaces=surfaces;index=i;return true}).catch(e=>{ready=null;throw e});
 if(prefetchDate){
  indexed.then(i=>{
   const primary=i?.dates&&Object.prototype.hasOwnProperty.call(i.dates,prefetchDate)?cachedDays.get(prefetchDate):null;
   return primary||null;
  }).catch(()=>null).then(()=>refreshCareerHigh()).catch(()=>{});
 }else refreshCareerHigh();
 }return ready}
// Date shards contain their own players and events. Only player-history future fixtures need the global registry.
function ensureRegistry(){
 if(!registryReady)registryReady=get('daily/upcoming-registry.json').then(data=>{
  if(!data?.events||!data?.players)throw Error('Invalid upcoming registry');
  registry=data;return data;
 }).catch(e=>{registryReady=null;throw e});
 return registryReady;
}
// Large future-player and tournament calendar files are independent of daily fixtures.
function ensureUpcoming(){
 if(!upcomingReady)upcomingReady=get('daily/upcoming.json').then(data=>{if(!data||typeof data!=='object')throw Error('Invalid upcoming data');upcoming=data;return data}).catch(e=>{upcomingReady=null;throw e});
 return Promise.all([ensure(),ensureRegistry(),upcomingReady]);
}
// Retained events keep their own publication clock when a newer list
// drops the current week's draw. Reject partial or future receipts.
function entryClock(list,event){
 const {publishedAt,checkedAt}=event.publishedAt==null&&event.checkedAt==null?list:event;
 return Date.parse(publishedAt)<=Date.parse(checkedAt)&&Date.parse(checkedAt)<=Date.parse(list.checkedAt)?
  {publishedAt,checkedAt}:null;
}
function entryCalendar(items,doc){
 const all=[...items],key=e=>[e.date,e.gender,supplementText(e.title).join(' ')].join('|');
 const known=new Set(items.map(key));
 for(const [gender,tour] of [['men','atp'],['women','wta']]){
  const list=doc?.schema===1&&doc.lists?.[gender];
  if(list?.source!=='https://entries.ticktocktennis.com/'+tour||!Array.isArray(list.events)||
     !(Date.parse(list.publishedAt)<=Date.parse(list.checkedAt)&&Date.parse(list.checkedAt)<=Date.now()))continue;
  for(const entry of list.events){
   const clock=entryClock(list,entry);
   if(!clock||!entry.title||!Array.isArray(entry.players)||supplementWeek(entry.date)!==entry.date)continue;
   const event={title:entry.title,gender,date:entry.date,dateBasis:'week',surface:entry.surface,level:entry.level,
    url:list.source,status:'entry_list',origin:'entry_snapshot',firstRecordedAt:clock.checkedAt};
   const id=key(event);
   if(!known.has(id)){all.push(event);known.add(id)}
  }
 }
 return all;
}
function enrichEntryRanks(rows,doc,date){
 const week=supplementWeek(date);
 const draws=new Map();
 for(const [gender,tour] of [['men','atp'],['women','wta']]){
  const list=doc?.schema===1&&doc.lists?.[gender];
  if(list?.source!=='https://entries.ticktocktennis.com/'+tour||!Array.isArray(list.events)||
     !(Date.parse(list.publishedAt)<=Date.parse(list.checkedAt)&&Date.parse(list.checkedAt)<=Date.now()))continue;
  for(const event of list.events){
   if(event.date!==week||!event.title||!Array.isArray(event.players))continue;
   const id=gender+'|'+supplementText(event.title).join(' ');
   if(draws.has(id)){draws.set(id,null);continue}
   const players=new Map();
   for(const [name,rank] of event.players){
    const key=supplementNameKey(name);
    if(!key)continue;
    players.set(key,players.has(key)?null:{rank,name});
   }
   const clock=entryClock(list,event);
   draws.set(id,clock?{players,list:{source:list.source,...clock},event}:null);
  }
 }
 return rows.map(r=>{
  if(!r.supplemental||r.date!==date||r.discipline!=='singles'||!r.start||r.editionWeek&&r.editionWeek!==week)return r;
  // The fixtures feed appends the host in parentheses. Strip only an actual
  // country on a tiered ITF title. Preserve city, tier and edition number.
  const edition=supplementEdition(r.event.title);
  const title=edition.code&&edition.family==='itf'&&edition.tier?
   r.event.title.replace(/\s+\([^()]+\)\s*$/,''):r.event.title;
  const match=draws.get(r.event.gender+'|'+supplementText(title).join(' '));
  if(!match||!(Date.parse(match.list.publishedAt)<=Date.parse(r.start)))return r;
  const {players,list,event}=match;
  const pair=[r.a,r.b].map(side=>players.get(supplementNameKey(side.name)));
  if(!pair.every(Boolean)||pair[0]===pair[1])return r;
  const attach=(side,i)=>{
   const rank=pair[i].rank;
   if(side.weeklyRank||side.providerRank||!Number.isSafeInteger(rank)||rank<1||rank>10000)return side;
   return {...side,entryRank:{rank,source:list.source,date:list.publishedAt.slice(0,10)}};
  };
  const enriched={...r.event};
  if(!enriched.surface&&event.surface){enriched.surface=event.surface;enriched.entrySource=list.source}
  return {...r,event:enriched,a:attach(r.a,0),b:attach(r.b,1)};
 });
}
function dailyTournamentList(){
 return supplementRead('daily/tournaments.json',async()=>{
  const data=await get('daily/tournaments.json');
  if(!Array.isArray(data?.events))throw Error('Invalid calendar data');
  return data;
 });
}
function dailyEntryLists(){
 return supplementRead('daily/entry-ranks.json.gz',()=>get('daily/entry-ranks.json.gz'));
}
function ensureCalendar(){
 if(!calendarReady)calendarReady=Promise.all([dailyTournamentList(),dailyEntryLists()]).then(([data,entryLists])=>{if(!Array.isArray(data?.events))throw Error('Invalid calendar data');calendar={...data,entryLists,events:entryCalendar(data.events,entryLists)};return calendar}).catch(e=>{calendarReady=null;throw e});
 return calendarReady;
}
// A week of entries is useful before the draw. Never create matches or
// count pairs from it. Read the already cached calendar only on expansion.
function upcomingEntryHTML(doc,today,now=Date.now()){
 const weeks=new Map(),counts={ITF:0,Challenger:0};
 for(const [gender,tour] of [['men','atp'],['women','wta']]){
  const list=doc?.schema===1&&doc.lists?.[gender];
  if(list?.source!=='https://entries.ticktocktennis.com/'+tour||!Array.isArray(list.events)||
     !(Date.parse(list.publishedAt)<=Date.parse(list.checkedAt)&&Date.parse(list.checkedAt)<=now))continue;
  const unique=new Map();
  for(const e of list.events){
   const type=e?.level==='ATP Challenger'&&gender==='men'?'Challenger':
    /^ITF [MW]\d+$/.test(e?.level)&&e.level[4]===(gender==='men'?'M':'W')?'ITF':null;
   if(!type||!e.title||typeof e.title!=='string'||!Array.isArray(e.players)||
      !/^20\d\d-\d\d-\d\d$/.test(e.date)||!Number.isFinite(Date.parse(e.date))||
      e.date!==supplementWeek(e.date)||e.date<supplementWeek(today)||Date.parse(e.date)-Date.parse(today)>30*86400000)continue;
   const id=e.date+'|'+supplementText(e.title).join(' ');
   const clock=entryClock(list,e);
   unique.set(id,unique.has(id)||!clock?null:{e,type,clock});
  }
  for(const item of unique.values()){
   if(!item)continue;
   const {e,type}=item;
   const names=new Map();
   for(const p of e.players){
    if(!Array.isArray(p)||typeof p[0]!=='string')continue;
    const key=supplementNameKey(p[0]);
    if(key)names.set(key,names.has(key)?null:p);
   }
   const ranked=[...names.values()].filter(p=>p&&Number.isSafeInteger(p[1])&&p[1]>0&&p[1]<=10000)
     .sort((a,b)=>a[1]-b[1]||a[0].localeCompare(b[0]));
   if(!ranked.length)continue;
   counts[type]++;
   if(!weeks.has(e.date))weeks.set(e.date,[]);
   const roster=ranked.map(([name,rank])=>'<li><b>#'+rank+'</b> '+esc(name)+'</li>').join('');
   weeks.get(e.date).push('<details class="entry-draw"><summary>'+esc(e.title)+' · '+esc(e.level)+' · '+
    (gender==='men'?'ชาย':'หญิง')+' · มีอันดับตอนสมัคร '+ranked.length+' คน</summary>'+
    '<a href="'+esc(list.source)+'" target="_blank" rel="noopener">TickTock Tennis ↗</a> · ตรวจ '+esc(dailyEvidenceDate.format(new Date(item.clock.checkedAt)))+
    ' เวลาไทย<ul>'+roster+'</ul></details>');
  }
 }
 if(!weeks.size)return '<p>ยังไม่มีรายชื่อพร้อมอันดับที่ตรวจสอบได้ในช่วงนี้</p>';
 return '<p><strong>ITF '+counts.ITF+' รายการ · Challenger '+counts.Challenger+' รายการ</strong></p>'+
  '<p>นับเฉพาะรายการที่มีอันดับตอนสมัคร รวมรายชื่อสำรอง ผู้เล่นอาจเปลี่ยนได้ รอประกาศคู่แข่งและเวลาแข่งก่อนนับเป็นแมตช์</p>'+
  [...weeks.keys()].sort().map(day=>'<h4>สัปดาห์เริ่ม '+day+'</h4>'+weeks.get(day).join('')).join('');
}
function setupEntryPreview(){
 const panel=$('tennis-entry-preview');
 if(!panel||panel.ontoggle)return;
 const host=panel.querySelector('section');
 panel.ontoggle=async()=>{
  if(!panel.open||host.dataset.loaded)return;
  host.textContent='กำลังอ่านรายชื่อ…';
  try{
   const data=await ensureCalendar();
   host.innerHTML=upcomingEntryHTML(data.entryLists,TODAY);
   host.dataset.loaded='1';
  }catch{host.textContent='อ่านรายชื่อไม่สำเร็จ กรุณาเปิดใหม่อีกครั้ง'}
 };
 if(panel.open)panel.ontoggle();
}
async function showCalendar(){
 if(value('section-select')!=='tournaments')return;
 try{
  const data=await ensureCalendar();
  if(value('section-select')!=='tournaments')return;
  addLevelOptions($('calendar-level'),data.events.map(dailyLevel));renderCalendar();
 }catch{
  if(value('section-select')==='tournaments')$('calendar-counts').textContent='โหลดปฏิทินไม่สำเร็จ · เปลี่ยนหน้าแล้วกลับมาเพื่อทดลองใหม่';
 }
}
function dailyPrimaryRequest(date){
 if(!cachedDays.has(date)){
  const request=get('daily/dates/'+date+'.json').catch(e=>{if(cachedDays.get(date)===request)cachedDays.delete(date);throw e});
  cachedDays.set(date,request);
 }
 return cachedDays.get(date);
}
function dailySupplementRequests(date){
 const availability=index?.tennisProfiles?.sources?.[date];
 const paths=[availability&&!availability.odds?null:'moviodds-daily/tennis/'+date+'.json.gz',
  availability&&!availability.live?null:'live-tennis-daily/tennis/'+date+'.json.gz'];
 if(index?.tennisProfiles?.liveDays?.[date]?.netCount)paths.push('tennis-net/'+date+'.json.gz');
 return Promise.all(paths.map(path=>path?Promise.resolve().then(()=>window.RallybookHubCore?.get(path)).catch(()=>null):null));
}
function dailyInputRequests(date,hasPrimary){
 // Reuse the in-flight prefetched shard rather than transferring the same file twice.
 const primary=hasPrimary?dailyPrimaryRequest(date).catch(error=>{
  if(index?.tennisProfiles?.liveDays?.[date])return {matches:[],unavailable:true};
  throw error;
 }):Promise.resolve({matches:[]});
 const overlay=dailySupplementRequests(date);
 return {primary,overlay};
}
function fetchDailyInputs(date,hasPrimary){const {primary,overlay}=dailyInputRequests(date,hasPrimary);return Promise.all([primary,overlay])}
function dailySupplementRows(overlays,date){
 const sources=Array.isArray(overlays)?overlays:[overlays];
 const rows=sources.flatMap(overlay=>overlay?.sport==='tennis'&&overlay.date===date&&Array.isArray(overlay.matches)?overlay.matches.filter(m=>m.date===date&&((overlay.provider!=='LiveTennisAPI'&&m.supplemental===true&&m.provider==='MoviOdds'&&typeof m.id==='string'&&m.id.startsWith('mo-tennis-'))||(overlay.provider==='LiveTennisAPI'&&m.provider==='LiveTennisAPI'&&typeof m.id==='string'&&m.id.startsWith('lta-tennis-')))).map(m=>supplementalTennisRow(m,date,overlay.provider,overlay.scope)):[]);
 const net=sources.find(b=>b?.date===date&&b.provider==='TennisExplorer.net');
 if(!Array.isArray(net?.bindings))return rows;
 for(const m of net.bindings){
  if(m.date!==date||!(m.source?.startsWith('https://tennisexplorer.net/live-match-detail/?')||m.source?.startsWith('https://tennisexplorer.net/match-detail/?id='))||!m.competition)continue;
  let r=rows.find(row=>row.id===m.id);
  if(r&&(r.start!==(m.liveStart||m.start)||r.event.title!==m.competition||r.event.gender!==m.gender||
         r.a.name!==m.a||r.b.name!==m.b||r.discipline!==m.draw))continue;
  // A cached court notice cannot undo a newer provider reschedule.
  if(r?.verification?.timeChange&&m.start!==r.start&&
     !(Date.parse(m.checkedAt)>Date.parse(r.verification.checkedAt)))continue;
  if(!r){
   r=supplementalTennisRow({...m,status:'scheduled',prices:null},date,'TennisExplorer.net');
   r.source=m.source;r.event.url=m.source;r.discipline=m.draw;
   rows.push(r);
  }
  const venue=net.venues?.[m.tournament]||m.retainedVenue;
  const alt=m.alternate;
  if(alt&&alt.date===date&&alt.start===m.liveStart&&alt.gender===m.gender){
   const duplicate=rows.find(x=>x.provider==='LiveTennisAPI'&&x.id===alt.id&&x.id!==r.id&&x.start===alt.start&&
     x.event.title===alt.competition&&x.event.gender===alt.gender&&x.a.name===alt.a&&x.b.name===alt.b&&
     x.discipline==='singles'&&['scheduled','unconfirmed'].includes(x.status)&&!x.finalResult);
   if(duplicate){
    r.round=r.round||duplicate.round;r.alternateId=duplicate.id;
    // Only the builder's exact, ordered singles alias may carry ranks. A
    // later court delay cannot backdate an observation to an earlier start.
    if(r.discipline==='singles'&&r.provider==='LiveTennisAPI'&&m.start===alt.start){
     for(const side of ['a','b']){
      const rank=duplicate[side].providerRank;
      if(!r[side].providerRank&&rank&&Date.parse(rank.checkedAt)<=Date.parse(m.start))
       r[side]={...r[side],providerRank:rank};
     }
    }
    rows.splice(rows.indexOf(duplicate),1);
   }
  }
  if(r.provider==='LiveTennisAPI'){
   r.sourceCheck={liveTime:r.time,netTime:m.sourceTime||(!m.liveStart?m.time:null)};
  }
  r.net=m;
  r.start=m.start;r.time=m.time;
  r.event.country=m.country||r.event.country;
  if(['retired','cancelled','postponed','walkover'].includes(m.notice)&&!r.finalResult){
   r.status=m.notice;r.liveSnapshot=null;
  }
  if(m.liveGames&&['scheduled','live','unconfirmed'].includes(r.status)&&Date.parse(m.checkedAt)<=Date.now()&&Date.parse(m.start)<=Date.parse(m.checkedAt)){
   r.liveSnapshot={at:m.checkedAt,source:'TennisExplorer.net',line:m.liveGames[0].map((n,i)=>n+'–'+m.liveGames[1][i]).join(' ')};
   r.status='live';
  }
  if(venue?.source==='https://tennisexplorer.net'+m.tournament&&m.tournament.startsWith('/live-tournament/?')){
   r.event.surface=r.event.surface||venue.surface;
   r.event.prize=venue.prize;r.event.currency=venue.currency;r.event.metadataSource=venue.source;
  }
  if(m.final&&['scheduled','live','unconfirmed','completed'].includes(r.status)){
   const final=supplementalFinalResult({...m,status:'completed',finalResult:{...m.final,observedAt:m.finalAt||m.checkedAt,version:1}});
   if(final&&r.finalResult&&r.sourceCheck){
    r.sourceCheck.result=final.line===r.finalResult.line&&final.winnerSide===r.finalResult.winnerSide?'same':'conflict';
   }
   if(final){r.finalResult={...final,source:'TennisExplorer.net'};r.status='completed';r.liveSnapshot=null}
  }
  if(r.sourceCheck&&(m.resultConflict||r.sourceCheck.result==='conflict')){
   r.sourceCheck.result='conflict';r.finalResult=null;r.liveSnapshot=null;r.status='unconfirmed';
  }
 }
 return rows.sort((a,b)=>(a.start||'').localeCompare(b.start||''));
}
function mergeArchiveReceipts(archive,rows){
 if(!archive.length||!rows.some(r=>r.net?.archiveId))return [...archive,...rows];
 const indexed=new Map(archive.map(r=>[r.id,r])),seen=new Set();
 for(const row of rows){
  const m=row.net,prior=indexed.get(m?.archiveId);
  if(!prior||prior.discipline!==m.draw||prior.time!==m.archiveTime)continue;
  seen.add(row);
  const flip=m.archiveFlip;
  prior.net=m;
  prior.event.country=prior.event.country||m.country;
  if(prior.status!=='completed'&&row.finalResult){
   prior.status='completed';
   prior.score=row.finalResult.line.replace(/(\d+)–(\d+)/g,flip?'$2–$1':'$1–$2');
   prior.winner=flip?3-row.finalResult.winnerSide:row.finalResult.winnerSide;
  }
  if(m.prices?.every(v=>v>1)&&m.prices.length===2&&!prior.prices?.every(v=>v>1))
   prior.prices=flip?m.prices.slice().reverse():m.prices;
 }
 return [...archive,...rows.filter(r=>!seen.has(r))];
}
async function progressivelyLoadDaily(requests,hasPrimary,publish,isCurrent){
 const data=await requests.primary;
 if(!isCurrent())return;
 const primaryRows=hasPrimary?data.matches:[];
 // A confirmed primary snapshot is useful immediately, even if supplemental transport is slow.
 if(hasPrimary&&primaryRows.length)publish(data,[],false);
 const extra=await requests.overlay;
 if(!isCurrent())return;
 await publish(data,extra,true);
}
function linkPlayer(p,date,draw='singles'){
 if(p.members?.length)return p.members.map(m=>linkPlayer({...m,gender:m.gender||p.gender},date,'doubles')).join('<br>');
 return dailyMemberHTML(p,date,p.gender,draw);
}
function careerHighURL(value){return window.RallybookCareerHigh?.url(value)||''}
function buildCareerHighWtaIndex(data){return window.RallybookCareerHigh?.buildCareerHighWtaIndex(data)||{}}
// Fixtures may abbreviate given names or omit middle names. Use the exact
// saved player URL as the identity anchor; never search for a similar name globally.
function dailyCareerHigh(p,discipline,data=careerHighData,wtaIndex=careerHighWtaByURL){
 const resolver=window.RallybookCareerHigh;
 if(!resolver)return null;
 const exact=resolver.resolve(p,discipline,data,wtaIndex);
 if(exact)return exact;
 const url=[p?.explorerUrl,p?.url,p?.profileUrl].map(careerHighURL).find(Boolean)||'';
 if(!url||!['singles','doubles'].includes(discipline))return null;
 const normalize=s=>String(s||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/['’]/g,'').trim();
 const year=s=>normalize(s).match(/\s*\((\d{4})\)$/)?.[1];
 const tokens=s=>normalize(s).replace(/\s*\(\d{4}\)$/,'').match(/[\p{L}\p{N}]+/gu)||[];
 const key=s=>tokens(s).sort().join(' ');
 // Multiset subtraction preserves repeated names and compound surnames.
 const remaining=(full,part)=>{
  const rest=[...full];
  for(const t of part){const i=rest.indexOf(t);if(i<0)return null;rest.splice(i,1)}
  return rest;
 };
 const wta=wtaIndex?.[url],atp=resolver.savedRecord(data,'atpPlayers',url),te=resolver.savedRecord(data,'explorerPlayers',url),archive=resolver.savedRecord(data,'archiveBestPlayers',url);
 const candidates=[
  wta?.provider==='WTA'&&careerHighURL(wta.explorerUrl)===url?{r:wta,tour:'women'}:null,
  atp?.provider==='ATP'&&careerHighURL(atp.source)===url&&atp.tour==='men'?{r:atp,tour:'men'}:null,
  te?.provider==='TennisExplorer'&&careerHighURL(te.source)===url?{r:te,tour:te.tour}:null,
  careerHighURL(archive?.source)===url?{r:archive,tour:archive.tour}:null
 ].filter(c=>c&&['men','women'].includes(c.tour)&&key(c.r.name));
 if(!candidates.length||new Set(candidates.map(c=>key(c.r.name))).size!==1||new Set(candidates.map(c=>c.tour)).size!==1)return null;
 const {r,tour}=candidates[0],births=new Set(candidates.map(c=>c.r.birthDate).filter(Boolean));
 if((['men','women'].includes(p.gender)&&p.gender!==tour)||births.size>1||(p.birthDate&&births.size&&!births.has(p.birthDate)))return null;
 const years=new Set([year(p.name),...candidates.map(c=>year(c.r.name))].filter(Boolean));
 const dob=p.birthDate||[...births][0];
 if(years.size>1||(years.size&&(!dob||!years.has(String(dob).slice(0,4)))))return null;
 const full=tokens(r.name),fixture=tokens(p.name);
 const alias=normalize(p.name).match(/^(.+?)\s+(\p{L})\.$/u);
 let compatible=false;
 if(alias){
  const surname=tokens(alias[1]),rest=remaining(full,surname);
  compatible=surname.length>0&&!!rest&&rest.some(t=>t.length>1&&t.startsWith(alias[2]));
 }else if(fixture.length>=2&&full.length>=2){
  // Two or more complete tokens, same URL, and no contradictory demographic evidence.
  // For omitted middle names require a known tour and DOB, not just a name overlap.
  compatible=key(p.name)===key(r.name)||(['men','women'].includes(p.gender)&&!!dob&&
   (!!remaining(full,fixture)||!!remaining(fixture,full)));
 }
 if(!compatible)return null;
 // The original resolver remains authoritative for source precedence and archive labels.
 // Different spellings of an otherwise identical saved name may be used by sources;
 // evaluate with the selected canonical name rather than manufacturing rank values.
 return resolver.resolve({...p,url,name:r.name,gender:tour},discipline,data,wtaIndex)||null;
}
function dailyCareerHighCoverage(rows,data=careerHighData,wtaIndex=careerHighWtaByURL){
 const empty=()=>({matches:0,slots:0,confirmed:0,archiveOnly:0,missing:0,unlinked:0,review:0,bothSidesConfirmed:0,bothSidesAvailable:0});
 const total=empty(),byLevel=new Map(),byDiscipline=new Map();
 for(const r of rows){
  const kind=['singles','doubles'].includes(r.discipline)?r.discipline:'unknown';
  const level=r.event?.level||'ยังไม่ยืนยันระดับ';
  if(!byLevel.has(level))byLevel.set(level,empty());
  if(!byDiscipline.has(kind))byDiscipline.set(kind,empty());
  const states=[r.a,r.b].map(p=>{
   // Missing team members still occupy their two expected doubles slots.
   const players=kind==='doubles'?(Array.isArray(p?.members)?p.members.slice(0,2):[]):[p];
   if(kind==='doubles')while(players.length<2)players.push(null);
   return players.map(m=>{
    if(kind==='unknown'||![m?.explorerUrl,m?.url,m?.profileUrl].some(v=>careerHighURL(v)))return 'unlinked';
    const h=dailyCareerHigh({...m,gender:m.gender||r.event?.gender},kind,data,wtaIndex);
    return h?.needsReview?'review':h?.confirmed?'confirmed':h?'archiveOnly':'missing';
   });
  });
  const slots=states.flat();
  for(const t of [total,byLevel.get(level),byDiscipline.get(kind)]){
   t.matches++;t.slots+=slots.length;
   for(const state of slots)t[state]++;
   if(slots.every(s=>s==='confirmed'))t.bothSidesConfirmed++;
   if(slots.every(s=>s==='confirmed'||s==='archiveOnly'||s==='review'))t.bothSidesAvailable++;
  }
 }
 const finish=t=>{const target=t.slots?Math.ceil(t.slots*.9):0;return {...t,confirmedPct:t.slots?100*t.confirmed/t.slots:null,availablePct:t.slots?100*(t.confirmed+t.archiveOnly+t.review)/t.slots:null,targetPct:90,targetSlots:target,confirmedShortfall:Math.max(0,target-t.confirmed),availableShortfall:Math.max(0,target-t.confirmed-t.archiveOnly-t.review)};};
 return {total:finish(total),byLevel:[...byLevel].map(([label,t])=>({label,...finish(t)})),byDiscipline:[...byDiscipline].map(([label,t])=>({label,...finish(t)}))};
}
function dailyCareerHighCoverageHTML(report){
 const t=report.total,pct=n=>n==null?'—':n.toFixed(2)+'%';
 const row=(label,r)=>'<tr><td>'+esc(label)+'</td><td>'+r.matches+'</td><td>'+r.slots+'</td><td>'+r.confirmed+'</td><td>'+r.archiveOnly+'</td><td>'+r.review+'</td><td>'+r.missing+'</td><td>'+r.unlinked+'</td><td>'+pct(r.confirmedPct)+'</td><td>'+pct(r.availablePct)+'</td><td>'+r.bothSidesConfirmed+'</td><td>'+r.targetSlots+'</td><td>'+r.confirmedShortfall+'</td><td>'+r.availableShortfall+'</td></tr>';
 const types={singles:'เดี่ยว',doubles:'คู่',unknown:'ยังไม่ยืนยันประเภท'};
 return '<details class="box" id="daily-career-high-coverage"><summary>Career High Ranking · ยืนยัน '+t.confirmed+'/'+t.slots+' ช่อง ('+pct(t.confirmedPct)+') · A/B ครบ '+t.bothSidesConfirmed+'/'+t.matches+' แมตช์ · ขาดอีก '+t.confirmedShortfall+' ช่องเพื่อถึง 90% ที่ยืนยัน</summary><div class="scroll"><table class="daily-table"><thead><tr><th>กลุ่ม</th><th>แมตช์</th><th>ช่องนักกีฬา</th><th>ยืนยันตลอดอาชีพ</th><th>ดีที่สุดในคลังเท่านั้น</th><th>รอตรวจข้อขัดแย้ง</th><th>ยังขาด</th><th>ยังไม่เชื่อมตัวตน/ประเภท</th><th>Coverage ยืนยัน</th><th>รวมหลักฐานในคลัง</th><th>A/B ยืนยันครบ (แมตช์)</th><th>เป้าหมาย 90% (ช่อง)</th><th>ขาดจากเป้าหมายยืนยัน</th><th>ขาดจากเป้าหมายรวมคลัง</th></tr></thead><tbody>'+row('ทั้งหมด',t)+report.byDiscipline.map(r=>row(types[r.label]||r.label,r)).join('')+report.byLevel.map(r=>row(r.label,r)).join('')+'</tbody></table></div><small>ตามวันที่และตัวกรองที่เลือก · นับช่องนักกีฬาต่อแมตช์ (เดี่ยว 2 คู่ 4) ไม่ใช่จำนวนคนไม่ซ้ำ · รวมคลังย้อนหลังไม่ใช่อันดับสูงสุดตลอดอาชีพที่ยืนยัน · เป้าหมายปัดขึ้นเป็นจำนวนช่องเต็ม</small></details>';
}
function highestRank(p,discipline,gender){
 if(p?.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+highestRank(m,'doubles',gender)+'</span>').join('<br>');
 const prior=dailyCareerHigh({...p,gender:p?.gender||gender},discipline);
 const best=window.RallybookCareerHigh?.withPublication?.(prior,p.localRank)??prior;
 const r=window.RallybookCareerHigh?.withNetProfile?.(best,p.netProfile,discipline)??best;
 if(!r)return '<span class="daily-career-high">สูงสุด: '+(highState==='loading'&&!highLoaded?'กำลังโหลดประวัตินักกีฬา':highState==='unavailable'?'โหลดประวัติไม่สำเร็จ':'ยังไม่มีข้อมูลยืนยัน')+'</span>';
 return '<span class="daily-career-high" style="display:block;color:#1555b6">สูงสุด <strong class="daily-career-high-number" style="color:#1555b6;font-size:18px;font-weight:700;line-height:1.35">#'+esc(r.rank)+'</strong>'+'<small>'+esc(r.confirmed?'ตลอดอาชีพ · ประวัตินักกีฬา · '+r.source:'ดีที่สุดที่พบในคลัง (ไม่ยืนยันตลอดอาชีพ)')+'</small><small>'+esc(r.date?(r.dateObserved?'พบในคลัง ':'')+r.date:'วันที่ยังไม่ยืนยัน')+'</small>'+(r.needsReview?'<small style="color:#a33b16;font-weight:600">รอตรวจข้อขัดแย้ง'+(r.archiveRank!=null?' · คลัง #'+esc(r.archiveRank):'')+'</small>':'')+(r.checkedAt?'<small>ตรวจอันดับล่าสุด '+esc(String(r.checkedAt).slice(0,10))+'</small>':'')+'</span>';
}
function memberCountries(p){return p.members?.length?p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+esc(country(m.country))+'</span>').join('<br>'):esc(country(p.country))}
function surfaceLink(p,date){if(p.members?.length)return p.members.map(m=>surfaceLink(m,date)).join('<br>');if(!/^https:\/\/www\.tennisexplorer\.com\/player\/[^/]+\/?$/.test(p.url||''))return '';return '<small><a href="surface-stats.html?'+esc(new URLSearchParams({source:'rb:'+p.url.split('/')[4],year:String(date).slice(0,4)}).toString())+'">'+esc(p.name)+' · สถิติคอร์ต / ระดับ / ประวัติ</a></small>'}
function age(p,date,fallback){if(p.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+age(m,date)+'</span>').join('<br>');if(p.birthDate){const [y,m,d]=p.birthDate.split('-').map(Number),[yy,mm,dd]=date.split('-').map(Number);return (yy-y-(mm<m||mm===m&&dd<d?1:0))+' ปี<small>ณ วันแข่งขัน</small>'}if(fallback!=null)return esc(fallback)+' ปี<small>อายุอ้างอิงในบันทึก</small>';if(date>=TODAY&&p.snapshotAge!=null)return esc(p.snapshotAge)+' ปี<small>ณ '+esc(p.ageDate)+'</small>';return 'ไม่ระบุ'}
function dailyRankNumber(value){return '<strong class="daily-rank-number" style="font-size:18px;font-weight:700;line-height:1.35">#'+esc(value)+'</strong>'}
function upcomingDoublesRank(m,date){
 if(date<=TODAY||!Number.isInteger(m.currentDoublesRank)||m.currentDoublesRank<=0)return '';
 const monday=value=>{const d=new Date(value+'T00:00:00Z');if(!Number.isFinite(d.getTime()))return '';d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d.toISOString().slice(0,10)};
 const week=monday(TODAY);
 if(!week||monday(date)!==week||m.currentDoublesRankDate!==week)return '';
 const origin=m.currentDoublesRankSource;
 const valid=['atp-men','wta-women'].some(t=>['',week.slice(0,4)+'/'].some(y=>origin==='https://www.tennisexplorer.com/ranking/'+t+'/'+y+'?date='+week+'&t=doubles'));
 return valid?dailyRankNumber(m.currentDoublesRank)+' คู่<small>อันดับปัจจุบัน · ประกาศ '+esc(week)+'</small>':'';
}
function rank(p,date,value){if(p.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+(m.matchRank!=null && m.matchRankDate && m.matchRankDate<=date?(m.matchRank>0?dailyRankNumber(m.matchRank)+' คู่':'ไม่มีอันดับคู่ในประกาศ')+'<small>ประกาศ '+esc(m.matchRankDate)+'</small>':upcomingDoublesRank(m,date)?upcomingDoublesRank(m,date):m.doublesRank && m.doublesRankDate===date?dailyRankNumber(m.doublesRank)+' คู่<small>ล่าสุด ณ '+esc(m.doublesRankDate)+'</small>':'ยังไม่พบอันดับคู่ ณ วันแข่ง')+'</span>').join('<br>');if(value===0)return 'ไม่มีอันดับในประกาศ<small>ช่วงแข่งขัน</small>';if(value>0)return dailyRankNumber(value)+'<small>อันดับช่วงแข่งขัน</small>';if(date>=TODAY&&p.rank>0&&p.rankDate&&p.rankDate<=date)return dailyRankNumber(p.rank)+'<small>ข้อมูล ณ '+esc(p.rankDate)+'</small>';return 'ไม่ระบุ'}
function money(e){
 const known=mensTournamentPrizes[(e.url||'').split('?')[0]];
 if(known)return '<a href="'+esc(known[2])+'" target="_blank" rel="noopener">'+esc(compactPrize(known[0],known[1]))+'</a><small>'+esc(known[3])+'</small>';
 return e.prize>0&&e.currency?((e.prizeSource||e.metadataSource)?'<a href="'+esc(e.prizeSource||e.metadataSource)+'" target="_blank" rel="noopener">'+esc(compactPrize(e.prize,e.currency))+'</a>':esc(compactPrize(e.prize,e.currency))):'ยังไม่พบยอดยืนยัน';
}
// Use an explicit tier first. For 2026 women's events only, these USD amounts
// each map to one tier in the site's historical records. Mark those as estimates.
function itfTier(event){
 const explicit=/(?:^|[^a-z0-9])([WM])[ _-]?(\d{2,3})(?![a-z0-9])/i;
 const match=explicit.exec(event.level||'')||explicit.exec(event.title||'')||explicit.exec((event.surfaceSource||'').replace(/\/en\/tournament\//,' '));
 if(match)return {level:'ITF '+match[1].toUpperCase()+match[2]};
 const tiers={15000:'W15',40000:'W50',60000:'W75',100000:'W100'};
 if(/^ITF/i.test(event.level)&&event.gender==='women'&&event.currency==='USD'&&/\/2026\//.test(event.url)&&tiers[event.prize])
  return {level:'ITF '+tiers[event.prize],estimated:true};
 return {level:'ITF'};
}
function dailyLevel(event){
 // Legacy URLs can be under ATP/WTA even for independent tours.
 const title=String(event.title||''),level=String(event.level||''),url=String(event.url||'');
 const evidence=title+' '+level+' '+url;
 if(/\bUTR\b/i.test(title+' '+level)||/\/utr-/i.test(url))return 'UTR Series';
 if(/\bWorld TeamTennis\b/i.test(title))return 'Team competition';
 const officialWta=String(event.surfaceSource||event.metadataSource||'');
 if(/^https:\/\/www\.wtatennis\.com\/tournaments\/(1118|2056)\//.test(officialWta)&&/\/2026(?:\/|$)/.test(officialWta))return 'WTA 125';
 const tier=/(?:^|\b)(ATP|WTA)\s*[-_ ]?\s*(250|500|1000|125)\b/i.exec(title+' '+level);if(tier&&!(tier[1].toUpperCase()==='ATP'&&tier[2]==='125'))return tier[1].toUpperCase()+' '+tier[2];
 const ch=/\b(?:ATP\s+)?Challenger\s*[-_ ]?\s*(50|75|80|90|100|110|125|175)\b/i.exec(level+' '+title);if(ch&&event.gender!=='women')return 'ATP Challenger '+ch[1];
 if(/\bwheelchair\b/i.test(evidence))return 'Wheelchair';
 const junior=/\bJ(30|60|100|200|300|500)\b/i.exec(evidence);if(junior)return 'Junior J'+junior[1];
 if(/\bjunior(?:s)?\b/i.test(evidence))return 'Junior';
 if(/\bNCAA\b|\bcollege tennis\b|\buniversity tennis\b/i.test(evidence))return 'College';
 if(/\bexhibition\b/i.test(evidence))return 'Exhibition';
 if(/\b(?:Davis Cup|Billie Jean King Cup|Fed Cup|United Cup|Laver Cup|ATP Cup|Hopman Cup)\b/i.test(title.replace(/-/g,' ')))return 'Team competition';
 if(/\b(?:Olympics|Olympic Games)\b/i.test(title))return 'Olympics';
 if(/^Grand Slam$/i.test(level)||/^(?:Australian Open|French Open|Roland Garros|Wimbledon|US Open)(?:\s|$)/i.test(title))return 'Grand Slam';
 if(/^ITF/i.test(level)||/\bITF\b/i.test(title))return itfTier(event).level;
 if((level==='Challenger'||/\bchallenger\b/i.test(title))&&event.gender==='men')return /^ATP Challenger/i.test(level)?level:'ATP Challenger';
 if(/^WTA\s*125\b/i.test(title)||/^WTA\s*125\b/i.test(level))return 'WTA 125';
 return /^(?:unconfirmed|ยังไม่ยืนยันระดับ|ไม่ระบุระดับ)$/i.test(level)||!level?'ยังไม่ยืนยันระดับ':level;
}
function levelMatches(level,category){
 if(!category)return true;
 if(category.startsWith('exact:'))return level===category.slice(6);
 if(category.startsWith('family:'))return tennisLevelFamily(level)===category.slice(7);
 if(category==='UTR Series')return level==='UTR Series';
 const women125=/^WTA (?:125|Challenger)/i.test(level);
 const challenger=women125||/^ATP Challenger/.test(level);
 if(category==='Challenger')return challenger;
 if(category==='WTA Challenger')return women125;
 if(category==='ATP Challenger')return level.startsWith('ATP Challenger');
 if(category==='ATP'||category==='WTA')return level.startsWith(category)&&!challenger;
 if(category==='ITF')return level.startsWith('ITF');
 if(category==='Junior')return level.startsWith('Junior');
 return level===category;
}
function levelLabel(level){if(['ATP','WTA','ATP Challenger'].includes(level))return level+' · ยังไม่ระบุระดับย่อย';if(level==='unconfirmed'||level==='ยังไม่ยืนยันระดับ'||level==='ไม่ระบุระดับ')return 'ยังไม่ยืนยันระดับ';if(/^ITF [WM]\d+$/.test(level))return level.replace(' ','_');if(level==='ITF')return 'ITF · ยังไม่ระบุระดับย่อย';return level==='WTA 125'?'WTA 125 (WTA Challenger)':level}
function searchKey(value){return String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'')}
function isChallenger(event){return /challenger/i.test((event.level||'')+' '+(event.title||''))||/^WTA\s*125\b/i.test(event.level||'')}
function verifiedStatus(status,date,time,checkedAt){if(!time&&date<TODAY&&['scheduled','live','unconfirmed'].includes(status))return 'unconfirmed';const start=Date.parse(date+'T'+(time||'23:59')+':00+07:00');const stale=checkedAt&&Date.now()-Date.parse(checkedAt)>90*60000&&Date.now()-start>90*60000;return ['scheduled','live','unconfirmed'].includes(status)&&(Date.now()-start>6*3600000||stale)?'unconfirmed':status}
function unpack(tuple,date,sourceRegistry=registry){const [id,time,eventKey,a,b,rawStatus,winner,score,prices,round,discipline,basis,sourceDate,ranks,ages,matchGender,verification]=tuple;const archived=sourceRegistry.events[eventKey]||{};
const edition=(archived.url||'').split('?')[0].replace(/\/?$/, '/');
const linked=edition.includes('/utr-')?null:editionSurfaces[edition];
const evidence=verification?.matchFields;
const detail=evidence?.matchId===id && evidence.sourceDate===sourceDate && evidence.discipline===discipline &&
 evidence.participants?.[0]===a && evidence.participants?.[1]===b && /^te-\d+$/.test(id) &&
 evidence.source==='https://www.tennisexplorer.com/match-detail/?id='+id.slice(3) ? evidence : {};
const surface=detail.surface || (archived.venue==='I' && archived.surface==='HARD' && !archived.surfaceSource ? null : archived.surface) || linked?.surface;
const candidate=verification?.catalogueTournament;
const named=candidate && archived.eventIdentity==='unlinked_source_group' && candidate.matchId===id &&
 candidate.participants?.[0]===a && candidate.participants?.[1]===b && candidate.localDate===date &&
 candidate.time===time && candidate.discipline===discipline && candidate.source==='https://moviodds.com/odds?sport=tennis';
const catalogueEvent=named?{title:candidate.title,level:candidate.level,gender:candidate.gender,url:candidate.source,
 groupKey:'moviodds:'+date+':'+candidate.title,catalogueName:true}:{};
const reviewed=verification?.catalogueMetadata;
const official=named && !verification?.catalogueTournamentConflict && reviewed?.matchId===id && reviewed.participants?.[0]===a && reviewed.participants?.[1]===b &&
 reviewed.sourceMatchId===candidate.sourceMatchId && reviewed.title===candidate.title && reviewed.level===candidate.level && reviewed.gender===candidate.gender &&
 reviewed.localDate===date && reviewed.time===time && reviewed.discipline===discipline && reviewed.startDate<=sourceDate && sourceDate<=reviewed.endDate &&
 /^https:\/\/www\.world\.tennis\/en\/tournament\//.test(reviewed.source||'') && (!reviewed.surface||!detail.surface||detail.surface===reviewed.surface) && (!reviewed.venue||!detail.venue||detail.venue===reviewed.venue) ? reviewed : null;
const typeEvidence=discipline==='singles'?verification?.singlesTypeEvidence:verification?.doublesTypeEvidence;
const recoveredGender=['singles','doubles'].includes(discipline) && typeEvidence?.matchId===id && typeEvidence.participants?.[0]===a && typeEvidence.participants?.[1]===b && typeEvidence.localDate===date && typeEvidence.sourceDate===sourceDate && typeEvidence.discipline===discipline && (discipline==='singles'?['men','women']:['men','women','mixed']).includes(typeEvidence.gender) && !['men','women','mixed'].includes(matchGender) ? typeEvidence.gender : null;
const hostCode=official?.hostCountry,hostMatch=official?.source?.match(/^https:\/\/www\.world\.tennis\/en\/tournament\/[^/]+\/([a-z]{3})\//);const host=hostMatch&&ioc[hostMatch[1].toUpperCase()]===hostCode&&official.hostCountrySource===official.source?hostCode:null;
const event={...archived,...catalogueEvent,...(official?{metadataSource:official.source}:{}),...(official&&typeof official.prize==='number'&&Number.isFinite(official.prize)&&official.prize>0&&official.prize<1e9&&['USD','EUR','GBP','AUD','CAD','CHF','JPY','CNY'].includes(official.currency)?{prize:official.prize,currency:official.currency,prizeSource:official.source}:{}),...(!archived.country&&!archived.hostName&&host?{country:host,countrySource:official.source}:{}),surface:surface||official?.surface,venue:detail.venue||archived.venue||official?.venue,surfaceSource:(detail.surface && detail.source)||archived.surfaceSource||(official?.surface?official.surfaceSource||official.source:null) || (surface===linked?.surface ? linked?.source : archived.metadataSource || archived.url)};const status=verifiedStatus(rawStatus,date,time,verification?.checkedAt);return {id,date,time,event:{...event,watchLevel:event.level||'',level:dailyLevel(event),estimatedTier:itfTier(event).estimated,gender:named?candidate.gender:recoveredGender||matchGender||event.gender},a:{...(sourceRegistry.players[a]||{}),url:sourceRegistry.players[a]?.url||'https://www.tennisexplorer.com/'+a+'/'},b:{...(sourceRegistry.players[b]||{}),url:sourceRegistry.players[b]?.url||'https://www.tennisexplorer.com/'+b+'/'},status,winner:status==='unconfirmed'||status==='cancelled'||status==='postponed'?null:winner,score:score||'',prices:prices||[null,null],round:round==='QUAL'?'รอบคัดเลือก':round==='JUNIOR'?'เยาวชน':round||detail.round,discipline,basis,sourceDate,ranks:ranks||[],ages:ages||[],verification}}
function partialOdds(prices,winner,url){return prices.map((n,i)=>typeof n==='number'&&n>1?'<td class="odds'+(winner?(winner===i+1?' odds-won':' odds-lost'):'')+'"><strong>'+dailyPriceFormat.format(n)+'</strong><a href="'+url+'" target="_blank" rel="noopener">ราคาตามต้นทาง ↗</a></td>':'<td class="odds missing">ยังไม่มีราคายืนยัน</td>').join('')}

function supplementalLiveScore(m,now=Date.now()){
 const sc=m.liveSnapshot,t=Date.parse(sc?.at),seen=Date.parse(sc?.observedAt),checked=Date.parse(m.checkedAt);
 const nums=(a,max)=>Array.isArray(a)&&a.every(x=>Number.isInteger(x)&&x>=0&&x<=max);
 if(m.status!=='live'||!Number.isFinite(t)||!Number.isFinite(seen)||!Number.isFinite(checked)||
    t>seen||seen>now||seen-t>120000||seen<checked||seen-checked>600000||
    !nums(sc?.sets,3)||sc.sets.length!==2||!Array.isArray(sc.games)||sc.games.length!==2||
    !sc.games.every(g=>nums(g,99)&&g.length>=1&&g.length<=5)||sc.games[0].length!==sc.games[1].length)return null;
 return {at:sc.at,line:sc.games[0].map((v,i)=>v+'–'+sc.games[1][i]).join(' ')};
}
function supplementalFinalResult(m,now=Date.now()){
 const r=m.finalResult,t=Date.parse(r?.observedAt),start=Date.parse(m.start),seen=Date.parse(m.checkedAt);
 if(m.status!=='completed'||![1,2].includes(r?.winnerSide)||![t,start,seen].every(Number.isFinite)||t>now||t<start||t-seen>600000||
    !Number.isSafeInteger(r.version)||r.version<1||!Array.isArray(r.games)||r.games.length!==2||
    !r.games.every(g=>Array.isArray(g)&&g.length>=2&&g.length<=5&&g.every(n=>Number.isSafeInteger(n)&&n>=0&&n<=99))||
    r.games[0].length!==r.games[1].length)return null;
 const pair=r.games[0].map((v,i)=>[v,r.games[1][i]]),tally=[pair.filter(([a,b])=>a>b).length,pair.filter(([a,b])=>b>a).length];
 if(pair.some(([a,b])=>a===b)||!Array.isArray(r.sets)||r.sets.length!==2||!r.sets.every((v,i)=>v===tally[i])||
    ![2,3].includes(tally[r.winnerSide-1])||tally[r.winnerSide-1]<=tally[2-r.winnerSide])return null;
 return {winnerSide:r.winnerSide,line:pair.map(p=>p.join('–')).join(' '),at:r.observedAt,version:r.version};
}
function verifiedTimeChange(m,date){
 const previous=Date.parse(m.originalStart),start=Date.parse(m.start);
 const seen=Date.parse(m.originalStartCheckedAt),latest=Date.parse(m.checkedAt);
 if(![m.originalStart,m.start,m.originalStartCheckedAt,m.checkedAt].every(v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v)&&Number.isFinite(Date.parse(v)))||
    previous===start||bangkokDay(previous)!==date||bangkokDay(start)!==date||seen>=latest||latest>Date.now())return null;
 return {originalStart:m.originalStart,checkedAt:m.originalStartCheckedAt};
}
const thaiStartClock=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function changedTimeHTML(r){
 const move=r.net?.movedTo;
 if(move&&r.status==='postponed'&&move.source?.startsWith('https://tennisexplorer.net/live-match-detail/?')&&
    /^20\d\d-\d\d-\d\d$/.test(move.date)&&move.date>r.date&&Number.isFinite(Date.parse(move.checkedAt)))
  return '<small data-moved-to><a href="index.html?section=daily&amp;day='+esc(move.date)+'">เลื่อนไป '+esc(move.date)+' เวลา '+esc(move.time)+' น.</a>'+
   ' · <a target="_blank" rel="noopener noreferrer" href="'+esc(move.source)+'">TennisExplorer.net ↗</a> · ตรวจ '+esc(dailyEvidenceDate.format(new Date(move.checkedAt)))+'</small>';
 const change=r.verification?.timeChange;
 if(!change)return '';
 return '<small data-time-change>เลื่อนจาก '+esc(thaiStartClock.format(Date.parse(change.originalStart)))+
  ' น. · เวลาไทย</small>';
}
function supplementalTennisRow(m,date,provider='MoviOdds',scope){
 const source=provider==='LiveTennisAPI'?'https://livetennisapi.com/':'https://moviodds.com/odds?sport=tennis';
 const live=provider==='LiveTennisAPI',rawStart=Date.parse(m.start),status=m.status==='scheduled'&&rawStart>Date.now()?'scheduled':
  live&&['live','completed','retired','walkover','cancelled','postponed'].includes(m.status)?m.status:'unconfirmed';
 const qualifyingByTitle=live&&/\s+-\s+Qualification$/i.test(m.competition||'');
 const round=live?(m.isQualifying===true||qualifyingByTitle?(typeof m.roundLabel==='string'&&m.roundLabel.trim()?m.roundLabel:'รอบคัดเลือก'):
  m.isQualifying===false?({F:'รอบชิงชนะเลิศ',SF:'รอบรองชนะเลิศ',QF:'รอบก่อนรองชนะเลิศ',R16:'รอบ 16',R32:'รอบ 32',R64:'รอบ 64',R128:'รอบ 128',RR:'รอบแบ่งกลุ่ม',BR:'รอบชิงอันดับสาม',ER:'รอบแรกพิเศษ'}[m.roundCode]||''):''):'';
 const tag=!live&&/\s+(MS|WS|MD|WD|XD)$/i.exec(m.competition||'')?.[1]?.toUpperCase();
 const tier=(!live&&/^([MW])\d+\s/i.exec(m.competition||'')?.[1]?.toUpperCase())||'';
 const taggedGender=tag?({M:'men',W:'women',X:'mixed'}[tag[0]]):'';
 const tierGender=tier?({M:'men',W:'women'}[tier]):'';
 const gender=m.gender||((taggedGender&&tierGender&&taggedGender!==tierGender)?'':taggedGender||tierGender);
 const tagDraw=String(tag||'').endsWith('D')?'doubles':String(tag||'').endsWith('S')?'singles':'';
 const lengths=[m.a,m.b].map(n=>typeof n==='string'&&n.trim()?n.split('/').length:0);
 const shape=lengths.every(n=>n===2)?'doubles':lengths.every(n=>n===1)?'singles':'';
 const moviDraw=!live&&gender&&shape&&(!tagDraw||tagDraw===shape)?shape:'';
 const teamTie=live&&m.contestKind==='team';
 const proof=live&&!teamTie&&/^lta-tennis-[1-9][0-9]*$/.test(m.id)&&['singles','doubles'].includes(m.matchFields?.draw)?m.matchFields:null;
 const nextLevel=supplementMatchTier(proof?.tier)||(gender?supplementFeedLevel(m.competition,gender):'ยังไม่ยืนยันระดับ');
 const providerRank=i=>proof?.draw==='singles'&&Number.isSafeInteger(proof.ranks?.[i]?.rank)&&proof.ranks[i].rank>0&&
   proof.ranks[i].rank<=10000&&Date.parse(proof.ranks[i].checkedAt)<=Date.parse(proof.observedAt)&&
   Date.parse(proof.observedAt)-Date.parse(proof.ranks[i].checkedAt)<=7*86400000?proof.ranks[i]:null;
 const signature=m.sourceSignature;
 const verifiedListing=provider==='MoviOdds'&&m.isQualifying==null&&!m.roundLabel&&!m.roundCode&&
  !m.dateBasis&&(!m.discipline||m.discipline===moviDraw)&&(!m.source||m.source===source)&&
  signature?.league===m.competition&&signature.home===m.a&&signature.away===m.b&&signature.kickoffUtc===m.start;
 const qualifierTier=proof?.draw==='singles'&&m.isQualifying===true&&/^Qualifying: round of (?:8|16|32|64|128)$/i.test(m.roundLabel||'')?
  /^itf_([mw]\d+)$/i.exec(proof.tier||'')?.[1].toUpperCase():null;
 // A partial fixtures page can omit an entire qualifying draw. Keep
 // the native, time-bound receipt solely for replay of pre-start prices.
 const seen=Date.parse(proof?.observedAt),checked=Date.parse(m.checkedAt);
 const observedDraw=qualifierTier&&m.matchEndpoint==='upcoming'&&!m.originalStart&&
  /^[a-f0-9]{64}$/.test(proof.binding)&&checked<=seen&&seen-checked<=600000&&seen<rawStart?seen:null;
 // /matches pages carry a known lifecycle at the time of observation.
 // Withheld or expired statuses never become a new live/scheduled claim.
 const priorState=live&&m.retained===true&&m.status==='unconfirmed'&&proof&&
  /^[a-f0-9]{64}$/.test(proof.binding)&&!m.dateBasis&&!m.originalStart&&
  [m.start,m.checkedAt,proof.observedAt].every(v=>/(Z|[+-]\d{2}:\d{2})$/i.test(v||''))&&
  Number.isFinite(rawStart)&&bangkokDay(rawStart)===date&&checked<=seen&&seen-checked<=600000&&
  (m.matchEndpoint==='upcoming'&&seen<rawStart||m.matchEndpoint==='live'&&seen>=rawStart)?
   {state:m.matchEndpoint,at:proof.observedAt}:null;
 return {id:m.id,date,time:m.time,start:m.start,qualifying:live&&m.isQualifying===true,qualifierTier,verifiedListing,observedDraw,priorWinner:verifiedListing?m.priorWinner:null,dateBasis:live&&m.dateBasis==='provider_event_date'?m.dateBasis:null,event:{title:m.competition,url:source+'#'+encodeURIComponent(m.competition),level:dailyLevel({title:m.competition,level:nextLevel}),gender:gender||'',surface:m.surface||(['hard','clay','grass'].includes(proof?.surface)?proof.surface:''),venue:typeof proof?.indoor==='boolean'?(proof.indoor?'I':'O'):null,country:live?supplementEdition(m.competition).code||'':''},
  a:{name:m.a,providerRank:providerRank(0)},b:{name:m.b,providerRank:providerRank(1)},prices:live?[null,null]:m.prices||[null,null],ranks:[],ages:[],teamTie,discipline:teamTie?'':proof?.draw||moviDraw||(live&&(supplementGender.includes(m.gender)||m.gender==='mixed'&&lengths.every(n=>n===2))&&!/\bteams?\b/i.test(m.competition||'')?(typeof m.a==='string'&&typeof m.b==='string'&&[m.a,m.b].every(x=>x.split('/').length===2)?'doubles':typeof m.a==='string'&&typeof m.b==='string'&&![m.a,m.b].some(x=>x.includes('/'))?'singles':''):''),round,score:'',winner:null,status,supplemental:true,source,
  provider,finalResult:live?supplementalFinalResult(m):null,liveSnapshot:live?supplementalLiveScore(m):null,verification:{checkedAt:m.checkedAt,priorState,timeChange:live?verifiedTimeChange(m,date):null,retained:live&&m.retained===true,matchEndpoint:live&&m.matchEndpoint,pagesRead:live&&scope?.pagesRead===2?2:1,overlapRowsSkipped:live&&Number.isSafeInteger(scope?.overlapRowsSkipped)&&scope.overlapRowsSkipped>0?scope.overlapRowsSkipped:0},priceInfo:live?null:m.priceInfo};
}
function compactTennisEvidence(r,source,now=Date.now()){
 const stamp=r.verification?.checkedAt,t=Date.parse(stamp),valid=Number.isFinite(t)&&t<=now;
 const terminal=['completed','cancelled','postponed','abandoned','retired','walkover'].includes(r.status);
 const old=valid&&!terminal&&now-t>3600000;
 const time=valid?dailyEvidenceTime.format(new Date(t)):'ไม่ทราบเวลา';
 const dateText=v=>{const d=Date.parse(v);return Number.isFinite(d)&&d<=now?esc(dailyEvidenceDate.format(new Date(d)))+' เวลาไทย':'ยังไม่ยืนยันเวลา'};
 const provider=r.supplemental?(r.provider||'MoviOdds'):'TennisExplorer';
 const check=r.sourceCheck;
 if(check){
  const clocks=check.liveTime&&check.netTime;
  const match=clocks?(check.liveTime===check.netTime?'เวลาเริ่มตรงกัน':'เวลาเริ่มต่างกัน'):'คู่แข่งขันตรงกัน';
  const result=check.result==='same'?' · ผลและสกอร์ตรงกัน':check.result==='conflict'?' · ผลขัดกัน รอยืนยัน':
   r.finalResult?' · สกอร์จาก '+esc(r.finalResult.source||'LiveTennisAPI')+' เท่านั้น':'';
  const detail=(label,url,clock,at)=>'<small><a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+label+' ↗</a>'+
   (clock?' · เริ่ม '+esc(clock)+' น.':'')+' · ตรวจ '+dateText(at)+'</small>';
  return '<details class="source-evidence-compact" data-tennis-comparison><summary>ตรวจ 2 แหล่ง · '+match+result+
   (old?'<small>LiveTennisAPI เกิน 1 ชม.</small>':'')+'</summary>'+
   detail('LiveTennisAPI',source,check.liveTime,stamp)+detail('TennisExplorer.net',r.net.source,check.netTime,r.net.checkedAt)+
   (r.priceInfo?.checkedAt?'<small>ตรวจราคา '+dateText(r.priceInfo.checkedAt)+'</small>':'')+'</details>';
 }
 return '<details class="source-evidence-compact"><summary style="cursor:pointer;line-height:1.45"><b>ยืนยันข้อมูล (1)</b><br><small style="margin:0;white-space:nowrap">ล่าสุด '+esc(time)+'</small>'+(old?'<small style="margin:0;color:#9b531d">เก่า &gt;1 ชม.</small>':'')+'</summary><div style="margin-top:6px"><small>'+( /^https?:\/\//i.test(source||'')?'<a href="'+esc(source)+'" target="_blank" rel="noopener">'+provider+' · ต้นทาง</a>':provider)+'</small><small>ยืนยันข้อมูลแมตช์: '+dateText(stamp)+'</small>'+(old?'<small style="color:#9b531d">ข้อมูลเดิม · เกิน 1 ชม. · ยังไม่ยืนยันรอบใหม่</small>':'')+(!valid&&r.updatedAt?'<small>เวลาชุดข้อมูล (ไม่ใช่เวลายืนยันแมตช์): '+dateText(r.updatedAt)+'</small>':'')+(r.priceInfo?.checkedAt?'<small>ยืนยันราคา: '+dateText(r.priceInfo.checkedAt)+'</small>':'')+'</div></details>';
}
// Coverage counts matches with recorded metadata, not unique events or independently verified records.
function dailyPrizeCourtCoverage(rows){
 const out={matches:rows.length,prize:0,court:0,venue:0,both:0,mixed:0};
 for(const r of rows){
  const e=r.event||{},known=typeof mensTournamentPrizes==='undefined'?null:mensTournamentPrizes[(e.url||'').split('?')[0]];
  const valid=(p,c)=>typeof p==='number'&&Number.isFinite(p)&&p>0&&typeof c==='string'&&c.length>0;
  const prize=!e.prizeConflict&&(known?valid(known[0],known[1]):valid(e.prize,e.currency));
  const surface=e.surface==='HARD'&&e.venue==='I'&&!e.surfaceSource?null:e.surface;
  const court=['HARD','CLAY','GRASS','CARPET'].includes(String(surface||'').toUpperCase());
  if(prize)out.prize++;
  if(court)out.court++;
  if(surface==='MIXED')out.mixed++;
  if(e.venue==='I'||e.venue==='O')out.venue++;
  if(prize&&court)out.both++;
 }
 return out;
}
function dailyPrizeCourtCoverageHTML(rows){
 const x=dailyPrizeCourtCoverage(rows);
 if(!x.matches)return '';
 const pct=n=>(100*n/x.matches).toFixed(2)+'%';
 const metric=(label,n)=>label+' '+n+'/'+x.matches+' ('+pct(n)+')';
 return '<small id="daily-prize-court-coverage" style="display:block;margin-top:6px;letter-spacing:normal" title="นับจากแมตช์ตามตัวกรอง ไม่ใช่จำนวนรายการไม่ซ้ำ; พื้นสนามหลายชนิดไม่นับเป็นคอร์ตแมตช์ที่ทราบ; ไม่เดาจากในร่ม/กลางแจ้ง">ข้อมูลเงินรางวัล / สนาม · '+[metric('เงินรางวัล',x.prize),metric('ชนิดคอร์ต',x.court),metric('ในร่ม/กลางแจ้ง',x.venue),metric('เงินรางวัลและชนิดคอร์ตครบ',x.both)].join(' · ')+(x.mixed?' · หลายคอร์ต '+x.mixed+' แมตช์':'')+'</small>';
}
function prizeCourtHTML(prize,court){return '<div class="daily-prize-court"><div class="daily-prize-value">'+prize+'</div><div class="daily-court-value">'+court+'</div></div>'}
// Live fixtures and retained records have separate IDs. Scope abbreviated names to
// a unique discipline and edition in the same Bangkok week; never join match results or odds.
const supplementGender=['men','women'];
function supplementMatchTier(tier){
 if(typeof tier!=='string')return '';
 const named={grand_slam:'Grand Slam',atp_finals:'ATP Finals',wta_finals:'WTA Finals',juniors:'Junior',utr:'UTR Series',exhibition:'Exhibition'};
 if(Object.hasOwn(named,tier))return named[tier];
 if(/^(?:atp|wta)_\d+$/.test(tier))return tier.replace('_',' ').toUpperCase();
 if(/^challenger_\d+$/.test(tier))return 'ATP Challenger '+tier.split('_')[1];
 return /^itf_[mw]\d+$/.test(tier)?tier.replace('_',' ').toUpperCase():'';
}
function supplementFeedLevel(title,gender){
 const tier=/^(M15|M25|W15|W25|W35|W50|W60|W75|W80|W100)\s/i.exec(title||'')?.[1].toUpperCase();
 if(tier&&((gender==='men'&&tier[0]==='M')||(gender==='women'&&tier[0]==='W')))return 'ITF '+tier;
 return /\bWorld Tennis League Teams\b/i.test(title||'')?'Team competition':'ยังไม่ยืนยันระดับ';
}
const supplementProfile=/^https:\/\/www\.tennisexplorer\.com\/player\/[a-z0-9-]+\/$/;
const supplementText=s=>String(s||'').normalize('NFD').replace(/\p{M}/gu,'').replace(/[’']/g,'').toLowerCase().match(/[\p{L}\p{N}]+/gu)||[];
const supplementWeek=day=>{const d=new Date(day+'T00:00:00Z');if(!Number.isFinite(d.getTime()))return '';d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d.toISOString().slice(0,10)};
function supplementEdition(title){
 const raw=String(title||'').replace(/\s+-\s+Qualification$/i,'');
 const match=raw.match(/\s+\(([^()]+)\)\s*$/),code=match&&dailyCountryMap().get(match[1].toLowerCase());
 const tier=raw.match(/^([MW]\d+)\s+/i)?.[1]?.toUpperCase()||raw.match(/\((?:CH|WTA)\s+(\d+)\)/i)?.[0]?.slice(1,-1)?.toUpperCase()||'';
 const key=supplementText(raw.replace(/^([MW]\d+)\s+/i,'').replace(/\s+\((?:CH|WTA)\s+\d+\)$/i,'').replace(code? /\s+\([^()]+\)\s*$/:/$^/,'').replace(/\s+(?:challenger|ITF)$/i,'')).join(' ');
 return {key,code,tier,family:/^M\d+$|^W\d+$/.test(tier)||/\sITF$/i.test(raw)?'itf':/^CH /.test(tier)||/\schallenger$/i.test(raw)?'challenger':/^WTA /.test(tier)?'wta':''};
}
// The same bookmaker's pre-match winner pair is an observation, not a live price.
// Never move a price between opponents, draws, editions or rescheduled kickoffs.
// A book may omit gender and use full names where the schedule uses
// initials. Index only unique, independently bound roster IDs. Never expand
// initials from the price feed or infer a tour from the event name.
function tennisBookIdentities(rows,dir){
 const found=new Map(),groups=new Map();
 if(!dir?.byName||!dir?.cards||!dir?.byId)return found;
 const resolve=name=>{
  const key=supplementNameKey(name),id=key&&dir.byName[key];
  return id&&supplementNameKey(dir.cards[id]?.name)===key?id:null;
 };
 for(const r of rows){
  const book=r.provider==='MoviOdds',live=r.provider==='LiveTennisAPI';
  if(!book&&!live||r.dateBasis||r.qualifying||!r.event?.title||!Number.isFinite(Date.parse(r.start)))continue;
  if(book&&(r.event.gender||r.discipline||/\b(?:MS|WS|MD|WD|XD|doubles|mixed|qualification|qualifying|teams?)\b/i.test(r.event.title)))continue;
  if(live&&(r.discipline!=='singles'||!supplementGender.includes(r.event.gender)))continue;
  const saved=live?savedFixture(r,dir):null;
  if(live&&(!saved||saved.book||saved.ids.length!==2))continue;
  const ids=book?[r.a,r.b].map(p=>resolve(p.displayName||p.name)):saved.ids;
  if(!ids.every(id=>id&&dir.byId[id]&&resolve(dir.cards[id]?.name)===id)||ids[0]===ids[1])continue;
  const gender=dir.byId[ids[0]];
  if(!supplementGender.includes(gender)||dir.byId[ids[1]]!==gender||live&&gender!==r.event.gender)continue;
  const key=JSON.stringify([r.date,Date.parse(r.start),r.event.title,gender,[...ids].sort()]);
  if(!groups.has(key))groups.set(key,{live:[],book:[]});
  groups.get(key)[book?'book':'live'].push({r,gender,keys:ids.map(id=>'id:'+id)});
 }
 for(const g of groups.values())if(g.live.length===1&&g.book.length===1){
  for(const item of [g.live[0],g.book[0]])found.set(item.r,item);
 }
 return found;
}
function bindTennisWinnerPrices(rows,now=Date.now(),dir=index?.tennisProfiles){
 const identities=tennisBookIdentities(rows,dir);
 const source='https://moviodds.com/odds?sport=tennis';
 const names=(p,draw)=>{
  const full=[p?.displayName||p?.name].flatMap(x=>String(x||'').split('/'));
  if(full.length!==(draw==='doubles'?2:1))return '';
  const tokens=full.map(supplementText);
  // Singles require full names, not initials or surnames. Doubles may use
  // literal full teams even when each member is given by surname only.
  if(tokens.some(t=>t.length<(draw==='singles'?2:1)||t.some(x=>x.length<2)))return '';
  const keys=tokens.map(t=>t.join(' ')).sort();
  return new Set(keys).size===keys.length?keys.join('/'):'';
 };
 const shape=(r,movi)=>{
  const start=Date.parse(r.start);
  if(!Number.isFinite(start)||r.dateBasis)return null;
  const linked=!movi?savedFixture(r):null;
  const title=linked?.book&&linked.bookCompetition||r.event?.title||'';
  const tag=title.match(/\s+(MS|WS|MD|WD|XD)$/i)?.[1].toUpperCase();
  const matchDraw={MS:['men','singles'],WS:['women','singles'],MD:['men','doubles'],WD:['women','doubles'],XD:['mixed','doubles']}[tag];
  const event=supplementEdition(movi&&tag?title.slice(0,-(tag.length+1)).trim():title);
  const tierGender=/^[MW]\d+$/.test(event.tier)?(event.tier[0]==='M'?'men':'women'):'';
  const draw=movi?(matchDraw?.[1]||([r.a,r.b].every(p=>String(p?.name||'').split('/').length===2)?'doubles':'singles')):r.discipline;
  const identity=identities.get(r);
  const gender=movi?(matchDraw?.[0]||r.event?.gender||tierGender||identity?.gender):r.event?.gender;
  if(movi&&matchDraw&&((r.event.gender&&r.event.gender!==matchDraw[0])||(r.discipline&&r.discipline!==draw)))return null;
  if(!event.key||!['singles','doubles'].includes(draw)||!['men','women','mixed'].includes(gender)||tierGender&&tierGender!==gender)return null;
  const proof=!movi&&draw==='singles'?savedFixture(r):null;
  const keys=identity?identity.keys:proof?.book&&proof.ids.every(Boolean)&&proof.names?.length===2?
   proof.names.map(name=>names({name},draw)):[names(r.a,draw),names(r.b,draw)];
  if(!keys.every(Boolean)||keys[0]===keys[1]||(draw==='doubles'&&new Set(keys.join('/').split('/')).size!==4))return null;
  const qualifier=/\bqualif(?:ication|ying)\b/i.test(title)||r.qualifying===true;
  const scheduled=!movi&&r.net?.firstStart&&r.net.firstStart===proof?.firstStart&&proof?.book?Date.parse(proof.firstStart):start;
  const known=[r.date,scheduled,event.tier,draw,gender,qualifier,...[...keys].sort()];
  const series=event.key.match(/^(.+?) ([1-9]\d{0,2})$/);
  // Some ITF books omit the weekly edition suffix. Accept an omission (not a
  // contradictory number) only for all four literal names, an explicit source
  // draw, an exact instant and one numbered edition in this day's source board.
  const alias=draw==='doubles'&&!qualifier&&/^[MW]\d+$/.test(event.tier)&&(!movi||matchDraw)
    ?{key:JSON.stringify([series?.[1]||event.key,...known]),region:JSON.stringify([r.date,series?.[1]||event.key,event.tier,gender]),number:series?.[2]||null}:null;
  // An ITF bookmaker listing may omit qualification. Never expand initials
  // or translate a different kickoff/edition for this secondary comparison.
  const literal=draw==='singles'&&tierGender&&!identity&&!linked?.book&&[r.a,r.b].every(p=>{
   const key=supplementNameKey(p.name);
   return key&&key===supplementNameKey(p.displayName||p.name);
  });
  const pair=literal?JSON.stringify([event.key,r.date,start,event.tier,gender,...[...keys].sort()]):null;
  return {key:JSON.stringify([event.key,...known]),alias,keys,country:event.code,pair,
   qualifyingDraw:!!(pair&&event.code&&qualifier&&r.qualifierTier===event.tier),
   unmarked:!!(pair&&!qualifier&&r.verifiedListing)};
 };
 const live=new Map(),odds=new Map(),liveAliases=new Map(),oddsAliases=new Map(),editions=new Map();
 const drawPairs=new Map(),listedPairs=new Map();
 const add=(map,r,sh,key=sh?.key)=>{if(!key)return;const set=map.get(key)||[];set.push({r,sh});map.set(key,set);};
 for(const r of rows){
  if(r.provider==='LiveTennisAPI'&&/^lta-tennis-(?:fixture-)?[1-9][0-9]*$/.test(r.id)){
   const event=supplementEdition(r.event?.title), series=event.key.match(/^(.+?) ([1-9]\d{0,2})$/);
   if(!series||!event.tier)continue;
   const k=JSON.stringify([r.date,series[1],event.tier,r.event.gender]);
   const set=editions.get(k)||new Set();set.add(series[2]+'|'+(event.code||r.event.country||''));editions.set(k,set);
  }
 }
 for(const r of rows){
  if(r.provider==='LiveTennisAPI'&&/^lta-tennis-[1-9][0-9]*$/.test(r.id)){
   const sh=shape(r,false);add(live,r,sh);if(sh?.pair)add(drawPairs,r,sh,sh.pair);
   if(sh?.alias?.number)add(liveAliases,r,sh,sh.alias.key);
  }
  if(r.provider==='MoviOdds'&&r.source===source&&/^mo-tennis-/.test(r.id)){
   const sh=shape(r,true);add(odds,r,sh);if(sh?.pair)add(listedPairs,r,sh,sh.pair);
   if(sh?.alias)add(oddsAliases,r,sh,sh.alias.key);
  }
 }
 const applied=new Map(),merged=new Set();
 for(const [key,fixtures] of live){
  if(fixtures.length!==1)continue;
  let providers=odds.get(key)||[];
  const [{r,sh}]=fixtures;
  const listings=listedPairs.get(sh.pair);
  if(listings?.some(x=>x.sh.unmarked)&&drawPairs.get(sh.pair)?.some(x=>x.sh.qualifyingDraw)){
   if(drawPairs.get(sh.pair).length!==1||listings.length!==1)continue;
   if(sh.qualifyingDraw&&!providers.length)providers=listings;
  }
  if(sh.alias?.number&&editions.get(sh.alias.region)?.size===1){
   const variants=(oddsAliases.get(sh.alias.key)||[]).filter(x=>!x.sh.alias.number);
   if(providers.length&&variants.length)continue; // competing source rows
   if(!providers.length&&variants.length===1&&liveAliases.get(sh.alias.key)?.length===1)providers=variants;
  }
  if(providers.length!==1)continue;
  const {r:o,sh:os}=providers[0];
  const proof=savedFixture(r);
  if(merged.has(o)||proof?.book&&proof.book!==o.id)continue;
  if(sh.country&&os.country&&sh.country!==os.country)continue;
  if(sh.qualifyingDraw&&os.unmarked&&(!r.verification?.checkedAt||r.verification.timeChange||
     !(Date.parse(r.verification.checkedAt)<=now)||bangkokDay(Date.parse(r.start))!==r.date||
     r.time!==thaiStartClock.format(Date.parse(r.start))||r.time!==o.time||r.sourceCheck?.result==='conflict'||
     (o.event.country&&country(o.event.country)!==country(sh.country))))continue;
  if(['cancelled','postponed','walkover','retired'].includes(r.status))continue;
  const replay=!!r.verification?.retained;
  if(replay&&!(sh.qualifyingDraw&&os.unmarked&&r.status==='unconfirmed'&&r.observedDraw&&
     r.observedDraw<=now&&!r.net&&!r.finalResult&&!r.liveSnapshot))continue;
  if(r.verification?.timeChange&&(Date.parse(o.start)!==Date.parse(r.start)||
     !(Date.parse(o.priceInfo?.checkedAt)>=Date.parse(r.verification.checkedAt))))continue;
  const archive=sh.qualifyingDraw&&os.unmarked&&o.priorWinner&&
    (!o.priceInfo||Date.parse(o.priceInfo.checkedAt)>=Date.parse(o.start)||
     replay&&Date.parse(o.priceInfo.checkedAt)>Date.parse(r.verification.checkedAt));
  const p=archive?o.priorWinner:o.priceInfo,stamp=Date.parse(p?.checkedAt),board=Date.parse(o.verification?.checkedAt);
  // A later quote cannot be attached to a fixture that has disappeared.
  if(replay&&stamp>Date.parse(r.verification.checkedAt))continue;
  if(archive&&!(Date.parse(p.quotedAt)<=stamp&&stamp<=Date.parse(p.downloadedAt)&&
     Date.parse(p.downloadedAt)<Date.parse(o.start)&&Date.parse(p.downloadedAt)<=now))continue;
  if(p?.provider!=='MoviOdds'||p.source!==source||p.market!=='match_winner'||p.phase!=='source_display'||p.sameBookmaker!==true||
   !Number.isFinite(stamp)||!Number.isFinite(board)||stamp>now||stamp>board||stamp>=Math.min(Date.parse(r.start),Date.parse(o.start))||
   !Array.isArray(p.sides)||p.sides.length!==2||!p.sides.every((v,i)=>v?.bookmaker==='bet365'&&typeof v.price==='number'&&v.price>1&&v.price<1e5&&(archive||v.price===o.prices?.[i])))continue;
  const sides=sh.keys[0]===os.keys[0]?p.sides:[...p.sides].reverse();
  applied.set(r,{...r,prices:sides.map(v=>v.price),priceInfo:{...p,sides,retainedDraw:replay,archivedPrice:!!archive,fixtureSourceId:o.id,origin:{a:o.a.name,b:o.b.name,start:o.start,reversed:sh.keys[0]!==os.keys[0]}}});
  merged.add(o);
 }
 return rows.filter(r=>!merged.has(r)).map(r=>applied.get(r)||r);
}
function supplementNameCompatible(display,p){
 const key=supplementNameKey(display);
 return !!key&&[p.name,p.sourceName].some(name=>supplementNameKey(name)===key);
}
function supplementRoster(shards,week){
 const editions=new Map();
 for(const d of shards){
  if(!d?.date||supplementWeek(d.date)!==week)continue;
  for(const tuple of d.matches||[]){
   const [,,eid,a,b,,,,,,draw]=tuple,e=d.events?.[eid]||{},gender=tuple[15]||e.gender;
   if(!supplementGender.includes(gender)||!['singles','doubles'].includes(draw)||
      !/^https:\/\/www\.tennisexplorer\.com\/[a-z0-9-]+\/\d{4}\/(?:atp-men|wta-women)\/(?:\?type=double)?$/.test(e.url||''))continue;
   const edition=supplementEdition(e.title),url=e.url.split('?')[0],key=gender+'|'+url;
   if(!edition.key)continue;
   if(!editions.has(key))editions.set(key,{...edition,gender,url,metadata:[],singles:new Map(),doubles:new Map()});
   const entry=editions.get(key);
   if(!entry.metadata.includes(e))entry.metadata.push(e);
   for(const id of [a,b]){
    const p=d.players?.[id];if(!p)continue;
    for(const member of draw==='doubles'?(p.members||[]):[p]){
     if(!supplementProfile.test(member.url||'')||(member.gender&&member.gender!==gender))continue;
     entry[draw].set(member.url,{...entry[draw].get(member.url),...member,gender});
    }
   }
  }
 }
 return [...editions.values()];
}
function supplementalProfileSide(side,pool,alternates){
 const names=side.name.split('/').map(n=>n.trim());
 const profiles=names.map(n=>{
  const candidates=new Map();
  for(const p of pool.values())if(supplementNameCompatible(n,p))candidates.set(p.url,p);
  for(const p of alternates.values())if(supplementNameCompatible(n,p)&&!candidates.has(p.url))candidates.set(p.url,p);
  return candidates.size===1?{...candidates.values().next().value,displayName:n}:null;
 });
 return {names,profiles};
}
function supplementNameKey(name){
 const words=supplementText(name);
 // No standalone surnames, initials, seed/placeholder labels or numeric tokens.
 if(words.length<2||words.length>8||!words.every(w=>/^\p{L}{2,}$/u.test(w)))return '';
 return words.map((_,i)=>[...words.slice(i),...words.slice(0,i)].join(' ')).sort()[0];
}
function supplementPublication(doc,week,gender,draw){
 return doc?.complete===true&&doc.date===week&&doc.gender===gender&&doc.discipline===draw&&
  /^https:\/\/www\.tennisexplorer\.com\/ranking\//.test(doc.source||'')&&
  new URLSearchParams((doc.source||'').split('?')[1]).get('date')===week;
}
// Partial official editions can supply a positive rank only after an
// independent profile binding. They must never build the identity directory.
function officialSupplementRank(side,pub,week,date,gender,draw){
 if(side.members)return {...side,members:side.members.map(m=>officialSupplementRank(m,pub,week,date,gender,draw))};
 if(!side.url||side.weeklyRank||gender!=='women'||pub?.provider!=='WTA Official'||pub.gender!==gender||
    pub.discipline!==draw||pub.date!==week||pub.date>date||pub.positiveOnly!==true||pub.complete!==false||
    !['singles','doubles'].includes(draw))return side;
 const source='https://api.wtatennis.com/tennis/players/ranked?page=0&pageSize=100&type=rank'+(draw==='singles'?'Singles':'Doubles')+'&sort=asc&metric='+draw.toUpperCase();
 const p=pub.players?.[side.url];
 if(pub.source!==source||!Number.isSafeInteger(p?.officialId)||p.officialId<=0||!Number.isSafeInteger(p.rank)||p.rank<=0)return side;
 return {...side,weeklyRank:p.rank,weeklyDate:pub.date,weeklySource:pub.source};
}
function supplementDirectory(publications,week){
 const out={};
 for(const gender of supplementGender){
  const pool=new Map();
  // A missing draw catalog could hide a namesake; don't resolve from a partial pool.
  if(!['singles','doubles'].every(draw=>supplementPublication(publications[gender+'-'+draw],week,gender,draw)))continue;
  for(const draw of ['singles','doubles']){
   const pub=publications[gender+'-'+draw];
   for(const [url,p] of Object.entries(pub.players||{})){
    const key=supplementNameKey(p?.name);
    if(!key||!supplementProfile.test(url))continue;
    // A dated ranking flag is not the nationality supplied by the fixture.
    const record={url,publicationCountry:p.country,name:p.name};
    if(!pool.has(key))pool.set(key,new Map());
    pool.get(key).set(url,record);
   }
  }
  out[gender]=pool;
 }
 return out;
}
function supplementDirectorySides(r,profiles,publication,week,draw){
 const existing=new Set();
 const known=s=>s.members||[s];
 for(const s of [r.a,r.b])for(const p of known(s))if(p.url)existing.add(p.url);
 const proposals=[];
 for(const side of [r.a,r.b]){
  const names=side.name?.split('/').map(n=>n.trim())||[];
  if(names.length!==(draw==='doubles'?2:1))return [r.a,r.b];
  const prior=draw==='doubles'?(side.members||[]):[side];
  proposals.push(names.map((n,i)=>{
   if(prior[i]?.url)return prior[i];
   const candidates=profiles?.get(supplementNameKey(n));
   if(candidates?.size!==1)return prior[i]||{displayName:n};
   const p=candidates.values().next().value;
   if(existing.has(p.url))return prior[i]||{displayName:n};
   const saved=publication?.players?.[p.url]?.rank;
   return {...prior[i],...p,displayName:n,weeklyRank:Number.isSafeInteger(saved)&&saved>0?saved:null,
    weeklyDate:Number.isSafeInteger(saved)&&saved>0?week:null,weeklySource:Number.isSafeInteger(saved)&&saved>0?publication.source:null,
    directoryWeek:week};
  }));
 }
 const urls=proposals.flat().map(p=>p.url).filter(Boolean);
 if(new Set(urls).size!==urls.length)return [r.a,r.b];
 return proposals.map((arr,i)=>draw==='doubles'?{...[r.a,r.b][i],members:arr}:{...[r.a,r.b][i],...arr[0]});
}
// A dated prior edition is reference evidence only. Keep it out of match
// ranks, sorting, current coverage and any comparison with the opponent.
function priorEditionSide(side,row,older,week){
 if(!older||side.weeklyRank||side.providerRank||side.weeklyDate||
    Date.parse(week)-Date.parse(older.week)!==7*86400000)return side;
 if(side.members)return {...side,members:side.members.map(m=>priorEditionSide(m,row,older,week))};
 const gender=row.event.gender,draw=row.discipline,doc=older.publications[gender+'-'+draw];
 if(side.directoryWeek!==older.week||!supplementProfile.test(side.url||'')||
    !supplementPublication(doc,older.week,gender,draw)||
    !/(?:Z|[+-]\d{2}:\d{2})$/.test(doc.checkedAt||'')||
    !(Date.parse(doc.checkedAt)>=Date.parse(older.week+'T00:00:00+07:00')&&
      Date.parse(doc.checkedAt)<Date.parse(row.start)&&Date.parse(doc.checkedAt)<=Date.now()))return side;
 const p=doc.players?.[side.url],key=supplementNameKey(side.displayName);
 if(!key||key!==supplementNameKey(p?.name)||!Number.isSafeInteger(p?.rank)||p.rank<1||p.rank>10000)return side;
 return {...side,previousEdition:{rank:p.rank,date:older.week}};
}
// Only explicit same-day ITF host suffixes can fill a bookmaker listing.
// Match information, player identities and prices never travel via this key.
function supplementHosts(rows,date){
 const codes=new Map();
 const key=(r,e)=>JSON.stringify([r.event.gender,e.tier,e.key]);
 for(const r of rows){
  if(r.provider!=='LiveTennisAPI'||r.date!==date||r.dateBasis||!/^lta-tennis-\d+$/.test(r.id))continue;
  const e=supplementEdition(r.event.title);
  if(e.family!=='itf'||!e.tier||!e.key||!e.code)continue;
  const k=key(r,e);
  const code=r.event.country&&country(r.event.country)!==country(e.code)?null:e.code;
  codes.set(k,codes.has(k)&&codes.get(k)!==code?null:code);
 }
 return (r,e)=>r.provider==='MoviOdds'&&r.date===date&&!e.code?codes.get(key(r,e)):null;
}
const organizerNews=url=>/^https:\/\/mslta\.org\/news\/details\/[1-9]\d*$/.test(url||'');
function enrichSupplementRows(rows,shards,calendarItems,publications,date,older){
 if(!rows.some(r=>supplementGender.includes(r.event.gender)))return rows;
 const week=supplementWeek(date),archive=supplementRoster(shards,week),directory=supplementDirectory(publications,week);
 const fallback=older?supplementDirectory(older.publications,older.week):{};
 const boardHost=supplementHosts(rows,date);
 const tomorrow=new Date(Date.parse(date+'T00:00:00Z')+86400000).toISOString().slice(0,10);
 const cc=v=>ioc[v]||(/^[A-Z]{2}$/.test(v||'')?v:dailyCountryMap().get(String(v||'').toLowerCase()));
 return rows.map(r=>{
  if(!supplementGender.includes(r.event.gender))return r;
  const title=supplementEdition(r.provider==='MoviOdds'?r.event.title.replace(/\s+(MS|WS|MD|WD|XD)$/i,''):r.event.title),gender=r.event.gender,draw=r.discipline;
  const host=cc(r.event.country)||title.code||boardHost(r,title);
  const consistent=(x,c)=>x.key===title.key&&(!title.tier||!x.tier||title.tier===x.tier)&&(!title.family||!x.family||title.family===x.family)&&(!host||!c||host===c);
  // The next edition's qualifying draw may open on the day of the
  // previous edition's final at the same venue.
  const opening=title.family==='itf'&&r.qualifying&&supplementWeek(tomorrow)===tomorrow;
  const matches=opening?[]:archive.filter(x=>x.gender===gender&&consistent(x,cc(x.metadata[0]?.country||x.metadata[0]?.hostName)));
  const sourceRows=calendarItems.filter(x=>{
   if(x.gender!==gender||!(x.startDate<=date&&date<=x.endDate)||x.locationBasis!=='official_calendar')return false;
   const ed=supplementEdition(x.title);
   if(!consistent(ed,cc(x.hostName||x.country)))return false;
   if(opening?(x.date!==tomorrow||x.startDate!==date):x.date!==week)return false;
   if(organizerNews(x.metadataSource)){
    return ed.family==='itf'&&ed.tier===title.tier&&x.country==='IND'&&x.hostName==='India'&&
     x.id==='mslta:'+x.metadataSource.split('/').pop()&&(!opening||organizerNews(x.qualifyingSource));
   }
   return /^https:\/\/(?:api\.wtatennis\.com|www\.atptour\.com|www\.itftennis\.com|www\.world\.tennis)\//.test(x.metadataSource||'');
  });
  const sources=new Map(sourceRows.map(x=>[JSON.stringify([x.title,x.startDate,x.endDate,x.country,x.prize,x.currency]),x]));
  const item=sources.size===1?sources.values().next().value:null;
  const entry=matches.length===1?matches[0]:null;
  const derive=field=>{
   if(item?.[field])return item[field];
   if(!entry)return null;
   const values=[...new Set(entry.metadata.map(e=>e[field]).filter(Boolean))];
   return values.length===1?values[0]:null;
  };
  // Keep prize/currency from one source together and require retained prize provenance.
  const awards=sources.size>1?[]:item?[item]:entry?.metadata.filter(x=>x.prizeSource===entry.url)||[];
  const prizes=[...new Set(awards.filter(x=>Number.isFinite(x.prize)&&x.prize>0&&/^[A-Z]{3}$/.test(x.currency)).map(x=>JSON.stringify([x.prize,x.currency])))];
  const [prize,currency]=prizes.length===1?JSON.parse(prizes[0]):[];
  const savedPrize=Number.isFinite(r.event.prize)&&r.event.prize>0&&/^[A-Z]{3}$/.test(r.event.currency);
  const conflict=sources.size>1||savedPrize&&prize&&(r.event.prize!==prize||r.event.currency!==currency);
  if(opening)r={...r,editionWeek:tomorrow};
  const event={...r.event,country:r.event.country||host||derive('country')||derive('hostName')||'',
   prize:savedPrize?r.event.prize:prize,currency:savedPrize?r.event.currency:currency,prizeConflict:!!conflict,
   metadataSource:savedPrize?r.event.metadataSource:item?.metadataSource||entry?.url||r.event.metadataSource,
   level:dailyLevel({...r.event,level:item?.level||(r.event.level!=='ยังไม่ยืนยันระดับ'?r.event.level:derive('level')||r.event.level)}),
   surface:r.event.surface||item?.surface||'',venue:r.event.venue||item?.venue||null};
  if(!['singles','doubles'].includes(draw))return {...r,event};
  const publication=publications[gender+'-'+draw],dated=supplementPublication(publication,week,gender,draw);
  const withDirectory=row=>{
   const [a,b]=supplementDirectorySides(row,directory[gender]||fallback[gender],dated&&directory[gender]?publication:null,directory[gender]?week:older?.week,draw);
   const official=side=>priorEditionSide(officialSupplementRank(side,publication,week,date,gender,draw),row,older,week);
   return {...row,event,a:official(a),b:official(b)};
  };
  if(!entry||r.provider!=='LiveTennisAPI')return withDirectory(r);
  const sides=[r.a,r.b].map(p=>supplementalProfileSide(p,entry[draw],entry[draw==='singles'?'doubles':'singles']));
  const all=sides.flatMap(s=>s.profiles),resolved=all.filter(Boolean);
  // Require independent full-name confirmation of at least
  // one name on each side in the same draw. Reject any repeated profile.
  if(!sides.every(s=>s.profiles.some(Boolean))||new Set(resolved.map(p=>p.url)).size!==resolved.length)return withDirectory(r);
  const profile=(p,displayName)=>{
   if(!p)return {displayName};
   const candidate=dated?publication.players?.[p.url]?.rank:null;
   return {...p,displayName,weeklyRank:Number.isSafeInteger(candidate)&&candidate>0?candidate:null,
    weeklyDate:dated?week:null,weeklySource:dated?publication.source:null};
  };
  const [a,b]=sides.map((s,i)=>draw==='doubles'?{...[r.a,r.b][i],members:s.names.map((n,j)=>profile(s.profiles[j],n))}:{...profile(s.profiles[0],s.names[0]),providerRank:[r.a,r.b][i].providerRank});
  return withDirectory({...r,a:{...r.a,...a},b:{...r.b,...b},profileEvidence:entry.url});
 });
}
// A saved cross-provider binding is scoped to one exact, ordered fixture.
function savedFixture(row,dir=index?.tennisProfiles){
 const rec=dir?.fixtures?.[row.date+'|'+row.id];
 return ['LiveTennisAPI','TennisExplorer.net'].includes(row.provider)&&rec&&rec.date===row.date&&rec.start===row.start&&
  rec.title===row.event.title&&rec.gender===row.event.gender&&rec.a===(row.a.displayName||row.a.name)&&
  rec.b===(row.b.displayName||row.b.name)&&rec.ids?.length===(row.discipline==='doubles'?4:2)?rec:null;
}
const supplementRequests=new Map();
function supplementRead(path,request){
 if(supplementRequests.has(path))return supplementRequests.get(path);
 const result=Promise.resolve().then(request).catch(()=>{supplementRequests.delete(path);return null});
 supplementRequests.set(path,result);return result;
}
async function supplementRankReads(week,date,catalog=index?.tennisProfiles?.rankCatalog){
 const types=supplementGender.flatMap(g=>['singles','doubles'].map(d=>g+'-'+d));
 // Older releases have no catalog. Preserve their direct reads if the
 // catalog is absent or incomplete, including during a rolling deployment.
 const known=types.every(t=>Array.isArray(catalog?.publications?.[t])&&
  (!t.startsWith('women-')||Array.isArray(catalog?.official?.[t])));
 const read=async day=>Object.fromEntries(await Promise.all(types.map(async type=>{
  const path='daily/rankings/'+day+'-'+type+'.json.gz';
  const retained=known&&!catalog.publications[type].includes(day)?null:await supplementRead(path,()=>get(path));
  if(retained||day!==week||!type.startsWith('women-')||
    (known&&!catalog.official[type].includes(day)))return [type,retained];
  const official='official-ranking-history/'+day+'-'+type+'.json.gz';
  return [type,await supplementRead(official,()=>get(official))];
 })));
 const publications=await read(week);
 if(types.every(type=>publications[type]?.complete===true)||date<TODAY)return {publications};
 const idx=known?catalog:await supplementRead('daily/rankings/index.json',()=>get('daily/rankings/index.json'));
 const latest=(idx?.publications?.[types[0]]||[]).filter(d=>/^20[0-9]{2}-[0-9]{2}-[0-9]{2}$/.test(d)&&
  d<week&&Date.parse(week)-Date.parse(d)<=56*86400000&&types.every(t=>idx.publications[t]?.includes(d))).sort().at(-1);
 return {publications,older:latest?{week:latest,publications:await read(latest)}:null};
}
// Keep the verified calendar in the index even when an optional archive
// stalls. Each group is atomic: never build identities from half a roster.
async function boundedSupplementRows(rows,date,events,reads,limit=6500){
 const ready={};
 const all=Promise.all(Object.entries(reads).map(async ([key,read])=>{
  try{ready[key]=await read}catch{ /* retain other independent evidence */ }
 }));
 let timer;
 try{
  await Promise.race([all,new Promise(resolve=>{timer=setTimeout(resolve,limit)})]);
 }finally{clearTimeout(timer)}
 const calendar=[...(ready.calendar?.events||[]),...events];
 const enriched=enrichSupplementRows(rows,ready.archive||[],calendar,ready.ranks?.publications||{},date,ready.ranks?.older);
 return enrichEntryRanks(enriched,ready.entries,date);
}
async function loadSupplementEnrichment(rows,date){
 if(!rows.some(r=>supplementGender.includes(r.event.gender)))return rows;
 const week=supplementWeek(date);
 const days=Object.keys(index?.dates||{}).filter(d=>d<=date&&d>=week).slice(-7);
 return boundedSupplementRows(rows,date,index?.tennisProfiles?.events||[],{
  archive:Promise.all(days.map(day=>supplementRead(day,()=>dailyPrimaryRequest(day)))),
  calendar:dailyTournamentList(),
  entries:dailyEntryLists(),
  ranks:supplementRankReads(week,date)
 });
}
// Resolve all positions together before rendering, including partial pairs.
// Keep profile decisions independent of winner, prices and provider ordering.
// A profile supplies a dated observation, never a weekly publication.
// Require the same validated player URL, draw, tour and pre-match week.
function preMatchProfileRank(row,id,tour,profile,now=Date.now()){
 const draw=row.discipline,rank=profile?.reported?.[draw],at=Date.parse(profile?.checkedAt);
 if(!['singles','doubles'].includes(draw)||!supplementGender.includes(tour)||
    profile?.gender!==tour||profile?.countryConflict||profile?.source!=='https://tennisexplorer.net/player/'+id+'/'||
    !Number.isSafeInteger(rank)||rank<=0||rank>10000||row.dateBasis||
    !/(?:Z|[+-]\d{2}:\d{2})$/i.test(profile.checkedAt)||!Number.isFinite(at)||
    !(at<=now&&at<Date.parse(row.start))||supplementWeek(bangkokDay(at))!==supplementWeek(row.date))return null;
 return {rank,checkedAt:profile.checkedAt,source:profile.source};
}
// Link a quoted player's profile without using the quote to establish a
// fixture, its result, its ranking or its scheduled time.
function sourceMemberRecord(r,dir){
 if(r.provider!=='MoviOdds'||!/^mo-tennis-[1-9][0-9]*-[a-f0-9]+$/.test(r.id)||r.teamTie)return null;
 const rec=dir?.sourceMembers?.[r.date+'|'+r.id];
 return rec&&rec.date===r.date&&rec.start===r.start&&rec.title===r.event?.title&&
  rec.a===(r.a.displayName||r.a.name)&&rec.b===(r.b.displayName||r.b.name)&&
  (!r.event.gender||r.event.gender===rec.gender)&&supplementGender.includes(rec.gender)&&
  (rec.draw===r.discipline||(!r.discipline&&rec.draw==='singles'))&&
  rec.ids?.length===(rec.draw==='doubles'?4:2)?rec:null;
}
// Additional IDs authorize profile navigation only. The original binding is
// still the only input for odds, results and rank calculations.
function reviewedPositions(row,base,dir){
 const receipt=dir?.reviewedMembers?.[row.date+'|'+row.id];
 if(!receipt||receipt.provider!==row.provider||!Array.isArray(receipt.ids))return [];
 const historical=receipt.method==='draw-history';
 if(receipt.method==='wta-qualifying'){
  const slot=receipt.ids.findIndex(Boolean),id=receipt.ids[slot];
  if(!base||!['LiveTennisAPI','MoviOdds'].includes(row.provider)||receipt.gender!=='women'||
     receipt.draw!=='singles'||row.discipline&&row.discipline!=='singles'||receipt.ids.length!==2||
     receipt.ids.filter(Boolean).length!==1||!/^wta-[1-9]\d*$/.test(id)||!dir.cards?.[id]?.birthDate||
     !/^lta-tennis-[1-9]\d*$/.test(receipt.anchor)||!/^https:\/\/mslta\.org\/news\/details\/[1-9]\d*$/.test(receipt.source)||
     receipt.registration!==base['ab'[slot]])return [];
 }else if(historical){
  const prefix={'LiveTennisAPI':/^lta-tennis-(?:fixture-)?[1-9]\d*$/,'TennisExplorer.net':/^net-[1-9]\d*$/,
   MoviOdds:/^mo-tennis-[1-9]\d*-[a-f0-9]+$/}[row.provider];
  const width=receipt.draw==='doubles'?2:receipt.draw==='singles'?1:0;
  if(!prefix?.test(row.id)||!width||!Array.isArray(receipt.evidence)||!receipt.evidence.length||
     !receipt.evidence.every(id=>/^net-[1-9]\d*$/.test(id))||!['men','women'].includes(receipt.gender)||
     row.date!==receipt.date||row.start!==receipt.start||row.event?.title!==receipt.title||
     (row.event.gender&&row.event.gender!==receipt.gender)||row.discipline&&row.discipline!==receipt.draw||
     !['a','b'].every(k=>receipt[k]===(row[k].displayName||row[k].name)&&receipt[k].split('/').length===width))return [];
  if(!base){
   // Some historic source rows have no original identity at all. A failed
   // check of an existing receipt must never fall back to the archive.
   const key=row.date+'|'+row.id;
   if(dir.fixtures?.[key]||dir.sourceMembers?.[key])return [];
   base={...receipt,ids:Array(2*width).fill(null)};
  }
 }else if(!['LiveTennisAPI','MoviOdds'].includes(row.provider)||receipt.draw!==(row.discipline||'singles')||
    !Array.isArray(receipt.priorRounds)||new Set(receipt.priorRounds).size<3||
    ![receipt.sourceId,...receipt.priorRounds].every(s=>/^net-[1-9]\d*$/.test(s))||
    receipt.priorRounds.includes(receipt.sourceId))return [];
 if(!base||!['date','start','title','gender','a','b'].every(k=>receipt[k]===base[k])||
    receipt.ids.length!==base.ids.length||receipt.ids.some((id,i)=>id&&(base.ids[i]||dir.byId?.[id]!==base.gender)))return [];
 const ids=[...base.ids,...receipt.ids].filter(Boolean);
 return new Set(ids).size===ids.length?receipt.ids:[];
}
const explorerOrigin='https://tennisexplorer.net';
function explorerPlayerURL(slug){
 return typeof slug==='string'&&/^[a-z0-9-]{1,100}$/.test(slug)?explorerOrigin+'/player/'+slug+'/':'';
}
function explorerFixtureIds(row){
 const gender=row.event?.gender;
 const m=row.net,ids=m?.orderedPlayerIds;
 // Only the staged binding has been oriented to the displayed fixture.
 // Raw playerIds can be in the opposite order, including on older releases.
 const archive=m?.archiveId===row.id&&m?.archiveTime===row.time&&Array.isArray(m?.archiveSides)&&
  m.archiveSides.length===2&&[row.a,row.b].every((side,i)=>side.url==='https://www.tennisexplorer.com/'+m.archiveSides[i]+'/');
 const current=m&&m.id===row.id&&m.start===row.start&&m.gender===gender&&
  m.competition===row.event.title&&m.draw===row.discipline&&
  m.a===(row.a.displayName||row.a.name)&&m.b===(row.b.displayName||row.b.name);
 const ordered=(current||archive)&&m.date===row.date&&m.draw===row.discipline&&
  /^https:\/\/tennisexplorer\.net\/(?:live-)?match-detail\/\?/.test(m.source)&&
  Array.isArray(ids)&&ids.length===(row.discipline==='doubles'?4:2);
 if(!ordered||!['singles','doubles'].includes(row.discipline))return [];
 const matchId=new URLSearchParams(m.source.split('?')[1]).getAll('id');
 if(matchId.length!==1||!/^\d+$/.test(matchId[0])||m.originId&&m.originId!=='net-'+matchId[0])return [];
 const offset=archive&&m.archiveFlip?ids.length/2:0;
 return ids.map((_,slot)=>ids[(slot+offset)%ids.length]);
}
// Keep original evidence across filter, report and table passes. A rejected
// URL or birth date must not disappear on the second lookup.
const dailySourceMember=Symbol('original daily member');
function profileEvidenceConflict(p,card){
 if(!card)return false;
 if(p.birthDate&&card.birthDate&&p.birthDate!==card.birthDate)return true;
 const code=value=>{
  if(typeof value!=='string'||!value.trim())return '';
  const key=value.trim().toUpperCase();
  return ioc[key]||(/^[A-Z]{2}$/.test(key)?key:dailyCountryMap().get(key.toLowerCase()));
 };
 const a=code(p.country),b=code(card.country);
 return !!(a&&b&&a!==b);
}
function explorerMember(row,dir,p,slot,ids){
 if(!p.profileIssue||p.identityConflict)return p;
 const label=p.displayName||p.name,key=supplementNameKey(label);
 let gender=row.event?.gender;
 if(row.provider==='MoviOdds'){
  // A scoped listing authorizes navigation only, never a ranking or fixture join.
  const tours=new Set([gender,sourceMemberRecord(row,dir)?.gender].filter(Boolean));
  const title=row.event?.title||'';
  if(/^W[1-9]\d* |\bWomen$| W[DS]$/.test(title))tours.add('women');
  if(/^M[1-9]\d* |\bMen$| M[DS]$/.test(title))tours.add('men');
  if(tours.size!==1)return p;
  [gender]=tours;
 }
 const ref=ids[slot];
 const slug=ref||(key&&supplementGender.includes(gender)&&dir?.byName&&!Object.hasOwn(dir.byName,key)&&
  dir.explorerLinks?.[gender+'|'+key]);
 if(!explorerPlayerURL(slug)||ref&&ids.indexOf(ref)!==ids.lastIndexOf(ref))return p;
 const tour=dir?.byId?.[slug];
 if(tour===null||supplementGender.includes(gender)&&tour&&tour!==gender)return p;
 return {...p,explorerSlug:slug,explorerFixture:!!ref};
}
function bindDailyProfiles(row,dir=index?.tennisProfiles){
 if(row.teamTie)return row;
 const issues={identity:'ยังยืนยันตัวผู้เล่นไม่ได้',missing:'ไม่พบโปรไฟล์ในฐาน Rallybook',directory:'ยังไม่มีดัชนีโปรไฟล์'};
 const orderedIds=explorerFixtureIds(row);
 const failed=(p,why,conflict=false)=>{
  const safe=row.supplemental?{displayName:p.displayName||p.name,name:p.name,providerRank:p.providerRank,entryRank:p.entryRank}:p;
  return {...safe,[dailySourceMember]:p,identityConflict:conflict,profileIssue:conflict?'ข้อมูลผู้เล่นขัดกัน รอยืนยัน':issues[why]};
 };
 const participants=[],fixture=savedFixture(row,dir),listing=sourceMemberRecord(row,dir);
 const reviewed=reviewedPositions(row,fixture||listing,dir);
 function resolve(p,side,position=0){
  // A retained row can outlive the directory that produced its fallback.
  // Resolve from the current Rallybook index before choosing an external link.
  p=p[dailySourceMember]||p;
  if(p.profileIssue||p.explorerSlug){
   const {profileIssue,explorerSlug,explorerFixture,...source}=p;
   p=source;
  }
  const slot=side===row.b?(row.discipline==='doubles'?2:1):0;
  const ref=orderedIds[slot+position];
  if(ref&&reviewed[slot+position]!==ref&&dir?.linkConflicts?.[row.date+'|'+row.net.id]?.includes(ref))
   return failed(p,'identity',true);
  const saved=fixture?.ids[slot+position],listed=listing?.ids[slot+position];
  const alias=reviewed[slot+position];
  const keySide=side===row.a?'a':'b';
  const entry=fixture?.entryReference,entryValue=entry?.ranks?.[slot];
  const expected={men:'atp',women:'wta'}[row.event?.gender];
  if(!saved&&expected&&row.discipline==='singles'&&!p.entryRank&&Number.isSafeInteger(entryValue)&&
     entryValue>0&&entryValue<=10000&&entry.source==='https://entries.ticktocktennis.com/'+expected&&
     Date.parse(entry.checkedAt)<=Math.min(Date.now(),Date.parse(row.start)))
   p={...p,entryRank:{rank:entryValue,date:entry.date,source:entry.source}};
  const name=p.displayName||p.name,key=supplementNameKey(name);
  const direct=!row.supplemental&&supplementProfile.test(p.url||'');
  const explicit=direct?p.url.split('/')[4]:null;
  if(!direct&&((!key&&!saved&&!listed&&!alias)||/\bteams?\b/i.test(row.event?.title||'')))return failed(p,'identity');
  if(!dir?.byId||!dir?.byName)return failed(p,'directory');
  if(explicit&&dir.byName[key]&&dir.byName[key]!==explicit)return failed(p,'identity');
  if(saved&&key&&Object.hasOwn(dir.byName,key)&&dir.byName[key]!==saved)return failed(p,'identity');
  if(listed&&(dir.byId[listed]!==listing.gender||key&&dir.byName[key]!==listed))return failed(p,'identity');
  if(alias&&((key&&Object.hasOwn(dir.byName,key)&&dir.byName[key]!==alias)||explicit))return failed(p,'identity');
  const id=explicit||saved||listed||alias||dir.byName[key];
  if(id===null||dir.byId[id]===null)return failed(p,'identity');
  if(!id||!Object.hasOwn(dir.byId,id))return failed(p,'missing');
  const wta=alias&&/^wta-[1-9]\d*$/.test(id)&&dir.byId[id]==='women';
  const url=wta?'https://www.wtatennis.com/players/'+id.slice(4)+'/':'https://www.tennisexplorer.com/player/'+id+'/';
  if((!wta&&!supplementProfile.test(url))||(p.url&&p.url!==url))return failed(p,'identity');
  const tours=new Set([dir.byId[id],p.gender,side.gender,row.event?.gender].filter(t=>supplementGender.includes(t)));
  if(tours.size>1)return failed(p,'identity');
  const [profileTour]=tours;
  const card=dir.cards?.[id],local=alias||listed&&!key?null:card?.ranks?.[row.discipline];
  // .net and archive slugs can differ. Block a name-only join if a second
  // local identity exists or the verified provider URL contradicts the fixture.
  if(profileEvidenceConflict(p,card)||ref&&ref!==id&&!saved&&!explicit&&!alias&&
     (Object.hasOwn(dir.byId,ref)||card?.net?.source&&card.net.source!==explorerPlayerURL(ref)))
   return failed(p,'identity',true);
  const usable=Number.isSafeInteger(local?.rank)&&local.rank>0&&local.date<=TODAY&&local.date<=row.date;
  const current=usable&&local.date<=row.date&&local.date>=supplementWeek(row.date);
  const resolved={...p,url,profileTour,gender:profileTour||p.gender,directoryWeek:dir.weeks?.[id]||p.directoryWeek,
   displayName:p.displayName||p.name,name:card?.name||p.name||name,
   country:card?.country||p.country||p.publicationCountry,birthDate:p.birthDate||card?.birthDate,
   flagConflict:profileEvidenceConflict({country:p.publicationCountry},card),
   netProfile:card?.net,localRank:usable?local:null,currentRank:current?local:null,
   profileObservation:!current&&!p.weeklyRank&&!p.providerRank&&saved?
    preMatchProfileRank(row,id,profileTour,card?.net):null,
   dailyOrigin:saved||listed||direct||alias?{day:row.date,fixture:row.id,side:keySide,member:position}:null,
   listingOnly:!!(listed&&!key),
   editionProof:!!(saved&&fixture.editionTeams?.[keySide]),
   partnerProof:!!(saved&&fixture.previousTeams?.[side===row.a?'a':'b']),
   binding:alias?'reviewed':direct?'id':listed?'listing':saved?fixture.book?'paired':'roster':p.url?'archive':'directory'};
  // Provider observations are never backdated into a historical publication.
  if(current&&['WTA','TennisExplorer.net'].includes(local.source)&&!resolved.weeklyRank){
   resolved.weeklyRank=local.rank;resolved.weeklyDate=local.date;
   resolved.weeklySource=local.source==='WTA'?'https://www.wtatennis.com/rankings/'+row.discipline:
    'https://tennisexplorer.net/ranking/atp-men/?date='+local.date+'&t='+row.discipline;
  }
  participants.push(resolved);
  return resolved;
 }
 const sides=[row.a,row.b].map(side=>{
  if(!row.supplemental&&side.members?.length)return {...side,members:side.members.map((m,i)=>resolve(m,side,i))};
  if(!row.supplemental&&row.discipline==='doubles')return failed(side,'identity');
  if(row.supplemental){
   const parts=(side.displayName||side.name||'').split('/').map(n=>n.trim());
   if(parts.length===2&&row.discipline!=='singles'&&parts.every(Boolean))return {...side,members:parts.map((displayName,i)=>resolve({...side.members?.[i],displayName},side,i))};
   if(parts.length!==1||row.discipline==='doubles')return failed(side,'identity');
  }
  return resolve(side,side);
 });
 const unique=p=>participants.some(other=>other!==p&&other.url===p.url)?failed(p,'identity'):p;
 const positions=sides.map((side,i)=>{
  const resolveMember=(p,j=0)=>explorerMember(row,dir,unique(p),i*(row.discipline==='doubles'?2:1)+j,orderedIds);
  return side.members?.length?{...side,members:side.members.map(resolveMember)}:resolveMember(side);
 });
 // Two search records or a fixture and a search can point to the same
 // person. Never send different positions to one external profile.
 const members=positions.flatMap(side=>side.members||[side]);
 const distinct=p=>{
  if(!p.explorerSlug||!members.some(q=>q!==p&&(q.explorerSlug===p.explorerSlug||
     !q.profileIssue&&q.url==='https://www.tennisexplorer.com/player/'+p.explorerSlug+'/')))return p;
  const {explorerSlug,explorerFixture,...rest}=p;
  return rest;
 };
 const [a,b]=positions.map(side=>side.members?{...side,members:side.members.map(distinct)}:distinct(side));
 return {...row,a,b};
}
// These badges use the newest published tour list independently of the
// fixture date. The adjacent match-day and career-high columns stay intact.
let dailyTourTask=null,dailyTourUntil=0,dailyTourQueued=false;
function dailyTourIndex(book,today){
 const index=new Map();
 for(const key of ['TN-MS','TN-WS','TN-MD','TN-WD']){
  const history=book?.[key],day=Object.keys(history||{}).filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&d<=today).sort().at(-1);
  const list=history?.[day];
  if(!day||list?.date!==day||list.key!==key||!Array.isArray(list.rows))continue;
  for(const [rank,id] of list.rows){
   if(!Number.isSafeInteger(rank)||rank<1||!id)continue;
   const token=key+'|'+id;
   index.set(token,index.has(token)?null:{day,rank});
  }
 }
 return index;
}
function dailyTourBadge(p,tour,draw){
 const category=({men:'M',women:'W'})[tour],type=({singles:'S',doubles:'D'})[draw];
 const tag=category==='M'?'ATP':category==='W'?'WTA':'';
 const unknown='<small>ยังไม่ยืนยันอันดับโลก '+tag+'</small>';
 if(!category||!type||p.identityConflict||p.profileIssue||p.listingOnly||!p.url)return unknown;
 // The same verified ATP/WTA week is already in the match projection.
 // A missing or older directory must not mask it with an empty badge.
 if(p.weeklyDate===supplementWeek(TODAY)&&Number.isSafeInteger(p.weeklyRank)&&p.weeklyRank>0&&
    (category==='W'&&/^https:\/\/(?:api|www)\.wtatennis\.com\//.test(p.weeklySource)||
     category==='M'&&/^https:\/\/(?:www\.)?tennisexplorer\.(?:net|com)\/ranking\/atp-men\//.test(p.weeklySource))){
  return '<small>อันดับโลก '+tag+' #'+p.weeklyRank+' · '+esc(p.weeklyDate)+'</small>';
 }
 if(!dailyTourQueued&&typeof document!=='undefined'){
  dailyTourQueued=true;
  // Coalesce the whole table and populate only badges still on screen.
  Promise.resolve().then(async()=>{
   if(!document.querySelector?.('[data-daily-tour]'))return;
   const today=bangkokDay();
   if(!dailyTourTask||Date.now()>=dailyTourUntil){
    dailyTourUntil=Date.now()+3600000;
    dailyTourTask=get('/api/data/center/data/world/TN.json.gz').then(data=>dailyTourIndex(data,today));
   }
   const index=await dailyTourTask;
   for(const node of document.querySelectorAll('[data-daily-tour]')){
    const key=node.dataset.dailyTour,found=index.get(key);
    if(found)node.textContent='อันดับโลก '+(key.startsWith('TN-M')?'ATP':'WTA')+' #'+found.rank+' · '+found.day;
   }
  }).catch(()=>{dailyTourTask=null}).finally(()=>{dailyTourQueued=false});
 }
 return '<small data-daily-tour="'+esc('TN-'+category+type+'|'+p.url)+'">ยังไม่ยืนยันอันดับโลก '+tag+'</small>';
}
function dailyMemberHTML(p,date,gender,draw){
 const name=esc(p.displayName||p.name||'รอตรวจสอบชื่อผู้เล่น');
 const tour=p.profileTour||gender;
 const currentWorld=dailyTourBadge(p,tour,draw);
 const countryLabel=p.country?'<small>'+esc(country(p.country))+(p.flagConflict?' · ประเทศในประกาศอันดับต่างกัน รอตรวจสอบ':p.netProfile?.countryConflict?' · ตาม TennisExplorer.net (ต่างจากคลัง)':'')+'</small>':'';
 let href='';
 const official=p.binding==='reviewed'&&tour==='women'&&/^https:\/\/www\.wtatennis\.com\/players\/([1-9]\d*)\/$/.exec(p.url||'');
 if(!p.profileIssue&&(official||supplementProfile.test(p.url||''))){
  const query=new URLSearchParams({source:'rb:'+(official?'wta-'+official[1]:p.url.split('/')[4]),year:date.slice(0,4)});
  if(supplementGender.includes(tour)){
   query.set('tour',tour);
   if(['singles','doubles'].includes(draw)||p.directoryWeek)query.set('type',tour+'-'+(draw||'singles'));
  }
  if(p.directoryWeek)query.set('week',p.directoryWeek);
  const origin=p.dailyOrigin;
  if(origin?.day===date&&/^[a-z0-9-]{1,150}$/.test(origin.fixture)){
   for(const key of ['day','fixture','side','member'])query.set(key,origin[key]);
  }
  href='/player.html?'+query;
 }
 if(!href){
  const label=(p.displayName||p.name||'').trim();
  const search=label&&p.profileIssue&&supplementText(label).length&&label.length<130?
   ' · <a data-player-search href="players.html?'+esc(new URLSearchParams({q:label,...(supplementGender.includes(tour)?{type:tour+'-'+(draw==='doubles'?'doubles':'singles')}:{})}))+'">ค้นในฐาน</a>':'';
  const url=explorerPlayerURL(p.explorerSlug);
  const lookup=search&&!label.includes('/')&&!/^(?:tbd|bye|unknown|qualifier|winner|loser)$/i.test(label);
  const action=url?'<a data-explorer-profile href="'+url+'" target="_blank" rel="noopener noreferrer"><strong>'+name+'</strong> ↗</a>':
   lookup?'<button type="button" data-explorer-search="'+esc(label)+'" aria-haspopup="dialog">'+name+'</button>':name;
  const note=url?'TennisExplorer.net · '+(p.explorerFixture?'จากคู่แข่งขัน':'ตรงตามชื่อเต็ม'):lookup?'ค้นที่ TennisExplorer.net':'';
  return '<span data-tennis-member class="daily-player-name">'+action+'</span>'+currentWorld+'<small>'+
   (url?note:(note?note+' · ':'')+esc(p.profileIssue||'ยังยืนยันตัวผู้เล่นไม่ได้'))+search+'</small>'+countryLabel;
 }
 const full=p.name&&p.name!==p.displayName&&p.displayName?'<small class="daily-full-name">'+esc(p.name)+'</small>':'';
 const bio=p.binding&&p.birthDate&&p.birthDate<=date?'<small data-member-age>'+esc(age(p,date).split(' ปี')[0])+' ปี ณ วันแข่ง</small>':'';
 return '<a class="daily-player-name" data-tennis-member data-binding="'+esc(p.binding||'id')+'" data-daily-profile href="'+esc(href)+'"><strong>'+name+'</strong></a>'+currentWorld+full+countryLabel+bio;
}
// The provider's GET search returns JSON. Show candidates for an explicit user
// choice; a manual search must never change an athlete's identity or ranks.
function openExplorerSearch(label){
 const dialog=document.createElement('dialog');
 dialog.className='tennis-reader explorer-search';
 dialog.setAttribute('aria-label','ค้นหาผู้เล่นที่ TennisExplorer.net');
 dialog.innerHTML='<form method="dialog"><button aria-label="ปิด">ปิด ×</button></form>'+
  '<h2>ค้นหาที่ TennisExplorer.net</h2><p>'+esc(label)+'</p>'+
  '<form role="search"><input type="search" aria-label="ชื่อผู้เล่น" required minlength="2" maxlength="129"><button>ค้นหา</button></form>'+
  '<section aria-live="polite"></section><a href="'+explorerOrigin+'/list-players/" target="_blank" rel="noopener noreferrer">เปิดหน้าค้นหาของ TennisExplorer.net ↗</a>';
 const form=dialog.querySelector('[role=search]'),input=form.querySelector('input'),host=dialog.querySelector('section');
 input.value=label.replace(/^(?:\p{L}\.\s*)+/u,'')||label;
 let controller;
 form.onsubmit=async event=>{
  event.preventDefault();
  controller?.abort();
  const q=input.value.trim();
  if(q.length<2){host.textContent='ระบุชื่ออย่างน้อย 2 ตัวอักษร';return}
  const request=new AbortController();
  controller=request;
  const {signal}=request,timer=setTimeout(()=>request.abort(),10000);
  host.textContent='กำลังค้นหา…';
  try{
   const res=await fetch(explorerOrigin+'/res/ajax/search.php?s='+encodeURIComponent(q)+'&t=p&all=1',
    {signal,credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'});
   if(!res.ok)throw Error();
   const data=await res.json();
   if(signal.aborted)return;
   const links=Array.isArray(data.links)?data.links.filter(x=>x?.type==='p'&&typeof x.name==='string'&&explorerPlayerURL(x.url)):[];
   if(data.toomuch)host.textContent='พบหลายชื่อ กรุณาระบุชื่อให้ละเอียดขึ้น';
   else if(!links.length){
    host.textContent='ไม่พบชื่อนี้ ลองค้นด้วยนามสกุลหรือแก้การสะกด ';
    const last=q.split(/\s+/).at(-1);
    if(last!==q&&last.length>=2){
     const retry=document.createElement('button');
     retry.type='button';retry.textContent='ค้นหา '+last;
     retry.onclick=()=>{input.value=last;form.requestSubmit()};
     host.append(retry);
    }
   }
   else host.innerHTML='<p>ตรวจชื่อก่อนเปิดโปรไฟล์</p><ul>'+links.slice(0,50).map(x=>
    '<li><a href="'+explorerPlayerURL(x.url)+'" target="_blank" rel="noopener noreferrer">'+esc(x.name)+' ↗</a></li>').join('')+'</ul>';
  }catch{
   if(controller.signal===signal)host.textContent='ค้นหาไม่สำเร็จ ลองอีกครั้งหรือเปิดเว็บต้นทาง';
  }finally{clearTimeout(timer)}
 };
 dialog.addEventListener('close',()=>{controller?.abort();dialog.remove()},{once:true});
 document.body.append(dialog);dialog.showModal();form.requestSubmit();
}
window.addEventListener('click',e=>{
 const button=e.target.closest?.('.daily-table [data-explorer-search]');
 if(button)openExplorerSearch(button.dataset.explorerSearch);
});
function supplementalPlayerHTML(p,date,gender,draw){
 if(p.members?.length)return p.members.map(m=>dailyMemberHTML(m,date,gender,draw)).join('<br>');
 return dailyMemberHTML(p,date,gender,draw);
}
function supplementalRankHTML(p,draw,gender){
 if(p.listingOnly)return '<small>เชื่อมเฉพาะโปรไฟล์จากรหัสคู่เดิม</small>';
 if(p.members)return p.members.map(m=>'<span class="team-member">'+esc(m.displayName)+'<br>'+supplementalRankHTML(m,draw,gender)+'</span>').join('<br>');
 const pub=p.weeklyRank?dailyRankNumber(p.weeklyRank)+'<small><a href="'+esc(p.weeklySource)+'" target="_blank" rel="noopener">'+(p.weeklySource?.includes('wtatennis.com/')?'WTA · ':p.weeklySource?.includes('tennisexplorer.net/')?'TennisExplorer.net · ':'อันดับจากคลัง ')+esc(p.weeklyDate)+'</a></small>':p.providerRank?dailyRankNumber(p.providerRank.rank)+'<small>อันดับเดี่ยวที่ LiveTennisAPI ตรวจ '+esc(dailyEvidenceDate.format(new Date(p.providerRank.checkedAt)))+' เวลาไทย</small>':p.weeklyDate?'ไม่อยู่ในประกาศ '+esc(p.weeklyDate):'ยังไม่ยืนยันอันดับ';
 const entry=p.entryRank&&!p.weeklyRank&&!p.providerRank&&!p.currentRank&&
  ['https://entries.ticktocktennis.com/atp','https://entries.ticktocktennis.com/wta'].includes(p.entryRank.source)&&
  Number.isSafeInteger(p.entryRank.rank)&&p.entryRank.rank>0&&p.entryRank.rank<=10000?'<small><a data-entry-rank href="'+esc(p.entryRank.source)+'" target="_blank" rel="noopener">อันดับตอนสมัคร #'+p.entryRank.rank+' · TickTock Tennis '+esc(p.entryRank.date)+'</a></small>':'';
 const previous=p.previousEdition&&!p.weeklyRank&&!p.providerRank?'<small data-prior-edition>อันดับสัปดาห์ก่อน <b>#'+p.previousEdition.rank+'</b> · คลัง Rallybook '+esc(p.previousEdition.date)+'</small>':'';
 const saved=p.localRank;
 const dated=saved&&!p.weeklyRank&&!p.providerRank&&!p.previousEdition?
  '<small data-saved-rank>'+(p.currentRank?'อันดับสัปดาห์แข่ง':'ล่าสุดในฐาน')+' '+dailyRankNumber(saved.rank)+' · '+esc(saved.source)+' · '+esc(saved.date)+'</small>':'';
 const observed=p.profileObservation;
 const reference=observed?'<details class="tn-rank-reference" data-profile-rank><summary>โปรไฟล์ #'+esc(observed.rank)+'</summary>'+
  '<small>อันดับ'+(draw==='doubles'?'คู่':'เดี่ยว')+'ที่ตรวจพบก่อนแข่ง · ยังไม่ยืนยันวันประกาศ</small><small><a href="'+esc(observed.source)+
  '" target="_blank" rel="noopener">TennisExplorer.net · '+esc(dailyEvidenceDate.format(new Date(observed.checkedAt)))+' เวลาไทย</a></small></details>':'';
 const proof=p.editionProof&&draw==='doubles'?'<small data-edition-proof>ยืนยันจากรหัสคู่เดิมและรายชื่อผู้แข่งขันในรายการสัปดาห์นี้</small>':
  p.partnerProof&&draw==='doubles'?'<small data-team-proof>ยืนยันจากคู่เดิมและรายชื่อในรายการนี้</small>':'';
 return (dated&&p.currentRank?'':pub) +dated+previous+reference+entry+proof+(p.url?highestRank(p,draw,p.profileTour||gender):'');
}

function currentSinglesBadge(r,p){
 if(r.discipline!=='singles'||r.teamTie||p.members?.length||!p.name||p.listingOnly)return '';
 const cat=({men:'MS',women:'WS'})[r.event.gender]||'';
 return '<rb-racket-position data-sport="TN" data-match="'+esc(r.id)+'" data-full="'+esc(p.name)+'" data-pid="'+esc(p.url||'')+'" data-category="'+cat+'"></rb-racket-position>';
}
function retainedTennisStatus(r,now=Date.now()){
 const v=r.verification;
 if(!v?.retained)return '';
 const last=v.priorState;
 if(r.provider!=='LiveTennisAPI'||r.status!=='unconfirmed'||!last||!(Date.parse(last.at)<=now))
  return '<small>ข้อมูลเดิม · ยังไม่ยืนยันรอบนี้</small>';
 const label=last.state==='upcoming'?'อยู่ในตารางรอแข่ง':'กำลังแข่งขัน';
 return '<small data-last-tennis-state>สถานะเดิม · '+label+' ณ '+
  esc(dailyEvidenceDate.format(new Date(last.at)))+' เวลาไทย</small>';
}
function supplementalTennisCells(r){
 const e=r.event,url='odds-history.html?'+new URLSearchParams({sport:'tennis',date:r.date,id:r.priceInfo?.fixtureSourceId||r.id}),unknown='ยังไม่ยืนยัน';
 const provider=r.provider==='TennisExplorer.net'?'TennisExplorer.net':r.provider==='LiveTennisAPI'?'LiveTennisAPI':'MoviOdds';
 const sourceLink=r.net?'<small><a data-tennis-net href="'+esc(r.net.source)+'" target="_blank" rel="noopener">TennisExplorer.net ↗</a> · '+esc(dailyEvidenceDate.format(new Date(r.net.checkedAt)))+'</small>':'';
 // A listing label is display evidence only, never a player ID or rank.
 const utr=provider==='MoviOdds'&&/^UTR Pro .+ (Women|Men)$/.exec(e.title);
 const listed=utr&&(utr[1]==='Women'?'women':'men');
 const gender=({men:'ชาย',women:'หญิง',mixed:'ผสม'}[e.gender&&listed&&e.gender!==listed?'':e.gender||listed]||'');
 const cell=x=>'<td>'+x+'</td>';
 const court=surfaceNames[String(e.surface||'').toUpperCase()]||'ยังไม่ยืนยันพื้นสนาม';
 const singleListing=listed&&gender&&[r.a,r.b].every(p=>p.name&&!p.name.includes('/'));
 const draw=r.teamTie?'ทีม':r.discipline==='doubles'?'คู่':r.discipline==='singles'||singleListing?'เดี่ยว':'';
 const host=e.country?country(e.country):'';
 const head='<td data-export-date="'+esc(r.date)+'" data-export-time="'+esc(r.time||'')+'">'+esc(r.date)+'<br>'+esc(r.time||'ยังไม่ยืนยันเวลา')+changedTimeHTML(r)+(r.dateBasis?'<small>วันที่ตามต้นทาง · ยังไม่ยืนยันวันเวลาไทย</small>':'')+'</td><td data-export-competition="'+esc(e.title)+'" data-export-country="'+esc(host)+'" data-export-level="'+esc(e.level==='ยังไม่ยืนยันระดับ'?'':levelLabel(e.level))+'">'+esc(e.title)+'<small>'+esc([host||'ยังไม่ยืนยันประเทศ',levelLabel(e.level),r.net?'':provider].filter(Boolean).join(' · '))+'</small>'+sourceLink+'</td><td data-export-gender="'+gender+'" data-export-discipline="'+draw+'" data-export-round="'+esc(r.round||'')+'">'+esc([gender,draw].filter(Boolean).join(' · ')||unknown)+'<small>'+esc(r.round||'ยังไม่ยืนยันรอบ')+'</small></td>';
 const prize=e.prizeConflict?'ยอดเงินรางวัลต่างกัน · รอยืนยัน':e.prize&&e.currency?esc(dailyPrizeFormat.format(e.prize)+' '+e.currency):'ยังไม่พบยอดยืนยัน';
 const evidence=(href,text)=>'<small><a href="'+esc(href)+'" target="_blank" rel="noopener noreferrer">'+esc(text)+' ↗</a></small>';
 const retained=r.net?.retainedVenue;
 const metadata=(organizerNews(e.metadataSource)?evidence(e.metadataSource,'เงินรางวัลจากผู้จัด MSLTA'):
  e.metadataSource?.startsWith('https://tennisexplorer.net/')?evidence(e.metadataSource,'เงินรางวัลตาม TennisExplorer.net'+
    (retained?.source===e.metadataSource?' · ตรวจ '+retained.verifiedOn:'')):
  e.metadataSource?evidence(e.metadataSource,'ข้อมูลรายการจากคลัง'):'')+
  (e.entrySource?evidence(e.entrySource,'พื้นสนามตามใบสมัคร'):'');
 const sideCells=p=>r.teamTie?[esc(p.name)+'<small>#—</small>','<small>ไม่ใช้อันดับบุคคล</small>']:
  [supplementalPlayerHTML(p,r.date,e.gender,r.discipline),supplementalRankHTML(p,r.discipline,e.gender)+currentSinglesBadge(r,p)];
 const body=[prizeCourtHTML(prize,esc(court)+(e.venue==='I'?' · ในร่ม':e.venue==='O'?' · กลางแจ้ง':'')+metadata),...sideCells(r.a),...sideCells(r.b)].map(cell).join('');
 const linked=r.priceInfo?.fixtureSourceId||provider==='MoviOdds'&&r.priceInfo?.provider==='MoviOdds'&&r.priceInfo.sameBookmaker===true&&Number.isFinite(Date.parse(r.priceInfo.checkedAt))&&r.prices?.every(n=>typeof n==='number'&&n>1);
 const netQuote=r.net?.prices?.length===2&&r.net.prices.every(v=>Number.isFinite(v)&&v>1);
 const phase=r.priceInfo?.archivedPrice?'ราคาเก็บก่อนแข่ง · คลังราคา':r.priceInfo?.retainedDraw?'ราคาเก็บก่อนแข่ง · ข้อมูลเดิม':Date.parse(r.priceInfo?.checkedAt)<Date.parse(r.start)?'ราคาเก็บก่อนแข่ง':'ราคาที่บันทึก · ยังไม่ยืนยันช่วง';
 const prices=linked?r.prices.map(n=>'<td class="odds"><strong>'+dailyPriceFormat.format(n)+'</strong><small>'+phase+' · bet365 / MoviOdds · '+esc(dailyEvidenceDate.format(new Date(r.priceInfo.checkedAt)))+' เวลาไทย</small></td>').join(''):netQuote?
  r.net.prices.map(n=>'<td class="odds"><strong>'+dailyPriceFormat.format(n)+'</strong><small>TennisExplorer.net · ไม่ระบุเจ้ามือ · '+esc(dailyEvidenceDate.format(new Date(r.net.priceAt||r.net.checkedAt)))+'</small></td>').join(''):partialOdds(r.prices,null,esc(r.source));
 const snapshot=provider!=='MoviOdds'&&r.status==='live'?r.liveSnapshot:null;
 const final=provider!=='MoviOdds'&&r.status==='completed'?r.finalResult:null;
 const result=final?'<small>ผู้ชนะ: '+esc(final.winnerSide===1?(r.a.displayName||r.a.name):(r.b.displayName||r.b.name))+'</small>':'';
 const score=r.sourceCheck?.result==='conflict'?'<strong>สกอร์จากสองแหล่งไม่ตรงกัน</strong>':final?esc(final.line)+'<small>ผลจบจาก '+esc(final.source||'LiveTennisAPI')+' · ตรวจ '+esc(dailyEvidenceDate.format(new Date(final.at)))+' เวลาไทย</small>':snapshot?esc(snapshot.line)+'<small>'+esc(snapshot.source||'LiveTennisAPI')+' · สกอร์ขณะตรวจ '+esc(dailyEvidenceDate.format(new Date(snapshot.at)))+' เวลาไทย · ไม่ใช่ผลสุดท้าย</small>':provider==='LiveTennisAPI'?'ไม่มีผลยืนยัน':'—';
 const end=[esc(statusNames[r.status]||r.status)+result+retainedTennisStatus(r),score,researchButton(r),(provider!=='MoviOdds'&&!r.priceInfo?.fixtureSourceId?'':'<a href="'+esc(url)+'">ประวัติราคา / Export</a>')+'<small>'+provider+' · ข้อมูลแมตช์</small>'+compactTennisEvidence(r,r.source)].map(cell).join('');
 return '<tr data-tennis-source="'+provider+'" data-alternate-id="'+esc(r.alternateId||'')+'" data-fixture-id="'+esc(r.id)+'" data-fixture-status="'+esc(r.status)+'">'+head+body+prices+end+'</tr>';
}
// Count the visible positions (including parallel quotes). Never count a
// search as a player ID or combine unconfirmed names that happen to match.
function profileLinkSummary(root,shown){
 const data=root?.querySelectorAll?.('.daily-compact-table tbody tr');
 if(!data||data.length!==shown.length)return;
 const players=new Set(),outside=new Set();
 let linked=0,total=0,external=0;
 data.forEach((tr,i)=>{
  if(shown[i].teamTie)return;
  for(const m of tr.querySelectorAll('[data-tennis-member]')){
   total++;
   if(m.hasAttribute('data-daily-profile')){
    const id=new URL(m.href).searchParams.get('source');
    if(id?.startsWith('rb:')){players.add(id.slice(3));linked++}
   }else{
    const href=m.querySelector('[data-explorer-profile]')?.href;
    if(!href)continue;
    const slug=new URL(href).pathname.split('/')[2];
    if(explorerPlayerURL(slug)===href){outside.add(slug);external++}
   }
  }
 });
 if(!total)return;
 const summary=document.createElement('p');
 summary.id='daily-profile-summary';
 summary.className='hint';
 const pending=total-linked-external,distinct=new Set([...players,...outside]).size;
 Object.assign(summary.dataset,{total,linked,external,pending,distinctInternal:players.size,distinctExternal:outside.size,distinctConfirmed:distinct});
 summary.textContent='โปรไฟล์ Rallybook · เชื่อมแล้ว '+linked+'/'+total+' ตำแหน่ง · '+players.size+' คนไม่ซ้ำ'+
  (linked<total?' · ในฐานยังรอยืนยัน '+(total-linked)+' ตำแหน่ง':'')+
  ' · ลิงก์ภายนอก TennisExplorer.net '+external+' ตำแหน่ง ('+outside.size+' คนไม่ซ้ำ)'+
  ' · ยังระบุตัวไม่ได้ '+pending+' ตำแหน่ง · มีลิงก์ตรง '+((linked+external)*100/total).toFixed(2)+'%'+
  ' · รวมรหัสผู้เล่นไม่ซ้ำ '+distinct+' รหัส · นับตำแหน่งที่แสดงรวมแถวราคาเสริมตามตัวกรอง';
 root.querySelector('.daily-scroll')?.before(summary);
}
let initialFixture=new URLSearchParams(location.search).get('fixture');
function focusDailyFixture(root){
 if(!initialFixture||!root?.querySelectorAll||root.dataset.dailyLoadComplete!=='true')return;
 const id=initialFixture;
 initialFixture=null;
 if(initialDailyDate!==value('daily-date'))return;
 const hits=[...root.querySelectorAll('.daily-compact-table tr[data-fixture-id]')].filter(tr=>tr.dataset.fixtureId===id);
 if(hits.length!==1)return;
 const tr=hits[0];
 tr.tabIndex=-1;
 tr.classList.add('daily-return-row');
 tr.focus({preventScroll:true});
 tr.scrollIntoView({block:'center',inline:'nearest'});
}
function dailyRankReview(rows){
 const groups=new Map(),seen=new Set(),gaps=[];
 const positive=n=>Number.isSafeInteger(n)&&n>0&&n<=10000;
 let full=0;
 for(const r of rows){
  if(!r.supplemental||!['TennisExplorer.net','LiveTennisAPI'].includes(r.provider)||!r.id||
     seen.has(r.id)||r.teamTie||!['singles','doubles'].includes(r.discipline))continue;
  const level=r.event?.level||'';
  const group=levelMatches(level,'ITF')?'ITF':levelMatches(level,'Challenger')?'Challenger':'';
  if(!group)continue;
  seen.add(r.id);
  const doubles=r.discipline==='doubles',week=supplementWeek(r.date);
  const label=group+(doubles?' คู่':' เดี่ยว');
  if(!groups.has(label))groups.set(label,{label,slots:0,weekly:0,stored:0});
  const stats=groups.get(label),released=(d,n)=>positive(n)&&d>=week&&d<=r.date&&d<=TODAY;
  let complete=true;
  for(const key of ['a','b']){
   const side=r[key]||{};
   for(let i=0;i<(doubles?2:1);i++){
    const p=doubles?side.members?.[i]||{}:side,cur=p.currentRank;
    const weekly=released(p.weeklyDate,p.weeklyRank)||
     (['WTA','ATP','TennisExplorer.net','Rallybook'].includes(cur?.source)&&released(cur.date,cur.rank));
    const stored=weekly||positive(p.localRank?.rank)||positive(p.previousEdition?.rank)||positive(p.providerRank?.rank);
    stats.slots++;
    if(stored)stats.stored++;
    if(weekly){stats.weekly++;continue}
    complete=false;
    gaps.push({side:key.toUpperCase(),id:r.id,event:r.event.title,name:p.displayName||p.name||'รอยืนยันชื่อ',
     reason:p.profileObservation?'มีอันดับจากโปรไฟล์':stored?'มีอันดับต่างวันหรือจากแมตช์':
      p.entryRank?'มีอันดับตอนสมัคร':p.profileIssue||'ยังไม่พบอันดับ'});
   }
  }
  if(complete)full++;
 }
 return {groups:[...groups.values()],gaps,full,matches:seen.size};
}
function dailyRankReviewHTML(rows){
 const report=dailyRankReview(rows);
 if(!report.matches)return '';
 const count=field=>report.groups.reduce((total,g)=>total+g[field],0);
 const tally=(n,d)=>n+'/'+d;
 return '<details class="tn-rank-review" id="daily-rank-review"><summary>ตรวจอันดับ ITF / Challenger · ครบทุกคนในสัปดาห์แข่ง '+
  tally(report.full,report.matches)+' แมตช์</summary><div class="tn-rank-grid">'+report.groups.map(g=>
   '<section><strong>'+g.label+'</strong><span>อันดับสัปดาห์แข่ง <b>'+tally(g.weekly,g.slots)+'</b></span>'+
   '<span>มีอันดับบันทึกไว้ <b>'+tally(g.stored,g.slots)+'</b></span></section>').join('')+'</div>'+
  '<p>นับผู้เล่นทุกตำแหน่ง A/B ตามตัวกรอง รวมสองคนต่อฝั่งในประเภทคู่ เฉพาะตารางแข่งขันหลัก · มีอันดับบันทึกไว้ '+
  tally(count('stored'),count('slots'))+' ตำแหน่ง รวมอันดับเก่าและอันดับจากแมตช์ · แยกอันดับตอนสมัครและโปรไฟล์ออก</p>'+
  (report.gaps.length?'<strong>ยังขาดอันดับสัปดาห์แข่ง '+report.gaps.length+' ตำแหน่ง · เลือกชื่อเพื่อดูแมตช์</strong>'+
   '<div class="tn-rank-list">'+report.gaps.map(g=>'<button type="button" data-rank-study="'+esc(g.id)+'"><span>'+esc(g.side)+' · '+esc(g.name)+
   '</span><small>'+esc(g.event)+' · '+esc(g.reason)+'</small></button>').join('')+'</div>':'')+'</details>';
}
// The source can publish independent receipts out of order. Ignore missing,
// local-time-only and future timestamps rather than using the first row.
function latestDailyObservation(stamps,now){
 let latest='',time=-Infinity;
 for(const stamp of stamps){
  if(typeof stamp!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(stamp))continue;
  const t=Date.parse(stamp);
  if(t<=now&&t>time){time=t;latest=stamp}
 }
 return latest;
}
function liveDailyFieldCoverage(rows,now=Date.now()){
 // Include the archive, but exclude standalone bookmaker listings which
 // may repeat fixtures. Bound odds are already oriented on the match row.
 const fixtures=rows.filter(r=>!r.supplemental||['LiveTennisAPI','TennisExplorer.net'].includes(r.provider)).map(r=>bindDailyProfiles(r));
 const named=x=>typeof x==='string'&&!!x.trim()&&!/^(?:ยังไม่|ไม่ระบุ|รอยืนยัน|unknown$|unconfirmed$|tbd$|bye$|[-—]$)/i.test(x.trim());
 const valid=stamp=>!!latestDailyObservation([stamp],now);
 const sources=new Map();
 function record(provider,stamp){
  const latest=latestDailyObservation([sources.get(provider),stamp],now);
  sources.set(provider,latest);
 }
 const meta=new Map();
 for(const r of fixtures){
  record(r.supplemental?r.provider:'คลัง Rallybook',r.verification?.checkedAt);
  if(r.net)record('TennisExplorer.net',r.net.checkedAt);
  if(r.priceInfo?.fixtureSourceId)record('MoviOdds',r.priceInfo.checkedAt);
  meta.set(r,dailyPrizeCourtCoverage([r]));
 }
 const members=(r,key,test)=>{
  const p=r[key];
  if(r.discipline==='doubles'||p?.members?.length)return p?.members?.length===2&&p.members.every(m=>m&&test(m));
  return !!p&&test(p);
 };
 const linked=p=>!p.profileIssue&&!!p.url;
 const positive=n=>Number.isSafeInteger(n)&&n>0&&n<=10000;
 const ranked=(r,key)=>{
  if(!['singles','doubles'].includes(r.discipline))return false;
  const week=supplementWeek(r.date);
  const published=(rank,date)=>positive(rank)&&week&&date>=week&&date<=r.date&&date<=TODAY;
  return members(r,key,p=>{
   if(p.listingOnly)return false;
   if(!r.supplemental){
    if(r.discipline==='singles')return positive(r.ranks?.[key==='a'?0:1])||r.date>=TODAY&&published(p.rank,p.rankDate);
    return published(p.matchRank,p.matchRankDate)||!!upcomingDoublesRank(p,r.date)||published(p.doublesRank,p.doublesRankDate);
   }
   return published(p.weeklyRank,p.weeklyDate)||published(p.currentRank?.rank,p.currentRank?.date)||
    r.discipline==='singles'&&positive(p.providerRank?.rank)&&valid(p.providerRank.checkedAt);
  });
 };
 const countryKnown=r=>named(r.event.country||r.event.hostName);
 const levelKnown=r=>named(r.event.level)&&!r.event.estimatedTier;
 const drawKnown=r=>['men','women','mixed'].includes(r.event.gender)&&(r.teamTie||['singles','doubles'].includes(r.discipline));
 const price=v=>Number.isFinite(v)&&v>1;
 const priced=(r,i)=>{
  if(!r.supplemental)return price(r.prices?.[i]);
  if(r.priceInfo?.fixtureSourceId)return r.priceInfo.provider==='MoviOdds'&&valid(r.priceInfo.checkedAt)&&price(r.prices?.[i]);
  return r.net?.prices?.length===2&&r.net.prices.every(price)&&valid(r.net.priceAt||r.net.checkedAt);
 };
 const conflict=r=>r.sourceCheck?.result==='conflict'||!!r.net?.resultConflict;
 const scoreEligible=r=>r.status==='completed'||r.status==='live'||conflict(r);
 const scored=r=>{
  if(conflict(r))return false;
  const line=!r.supplemental?r.score:r.status==='completed'?r.finalResult?.line:r.liveSnapshot?.line;
  return named(line)&&/^\d{1,2}[-–]\d{1,2}\b/.test(line);
 };
 const individual=r=>!r.teamTie;
 const thaiTime=r=>{
  if(r.dateBasis||!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(r.time))return false;
  if(!r.supplemental)return true;
  const start=Date.parse(r.start);
  return /(?:Z|[+-]\d{2}:\d{2})$/i.test(r.start)&&Number.isFinite(start)&&bangkokDay(start)===r.date&&thaiStartClock.format(start)===r.time;
 };
 const checks=[
  ['วันและเวลาไทย',thaiTime],
  ['รายการ / ประเทศ / ระดับ',r=>named(r.event.title)&&countryKnown(r)&&levelKnown(r)],
  ['ประเภท / รอบ',r=>drawKnown(r)&&named(r.round)],['เงินรางวัล / สนาม',r=>meta.get(r).both],
  ['ผู้เล่น / ทีม A',r=>members(r,'a',p=>named(p.displayName||p.name))],['อันดับ A',r=>ranked(r,'a'),individual],
  ['ผู้เล่น / ทีม B',r=>members(r,'b',p=>named(p.displayName||p.name))],['อันดับ B',r=>ranked(r,'b'),individual],
  ['ราคา A',r=>priced(r,0)],['ราคา B',r=>priced(r,1)],
  ['สถานะ',r=>!conflict(r)&&named(r.status)&&Object.hasOwn(statusNames,r.status)],['สกอร์รายเซต',scored,scoreEligible],
  ['AI วิเคราะห์',()=>false],['แหล่งข้อมูลและเวลาตรวจ',r=>valid(r.verification?.checkedAt)||valid(r.net?.checkedAt)],
  ['รายการ',r=>named(r.event.title)],['ประเทศเจ้าภาพ',countryKnown],['ระดับการแข่งขัน',levelKnown],
  ['ประเภทการแข่งขัน',drawKnown],['รอบ',r=>named(r.round)],['เงินรางวัล',r=>meta.get(r).prize],['พื้นสนาม',r=>meta.get(r).court],
  ['อันดับครบทั้ง A และ B',r=>ranked(r,'a')&&ranked(r,'b'),individual],
  ['เปิดโปรไฟล์ A',r=>members(r,'a',linked),individual],['เปิดโปรไฟล์ B',r=>members(r,'b',linked),individual],
  ['ผลจบพร้อมสกอร์',r=>scored(r)&&[1,2].includes(r.supplemental?r.finalResult?.winnerSide:r.winner),r=>r.status==='completed'||conflict(r)]
 ];
 return {fixtures:fixtures.length,excluded:rows.length-fixtures.length,conflicts:fixtures.filter(conflict).length,
  sources:[...sources].map(([name,checkedAt])=>({name,checkedAt})),rows:checks.map(([label,available,eligible])=>{
   const group=eligible?fixtures.filter(eligible):fixtures;
   const shown=group.filter(available).length;
   return {label,shown,eligible:group.length,percent:group.length?100*shown/group.length:null};
  })};
}
function liveDailyFieldCoverageHTML(rows){
 const report=liveDailyFieldCoverage(rows);
 if(!report.fixtures)return '';
 const progress=report.rows.filter(r=>r.eligible&&['อันดับ A','อันดับ B','อันดับครบทั้ง A และ B'].includes(r.label))
  .map(r=>{
   const need=Math.max(0,Math.floor(r.eligible*9/10)+1-r.shown);
   return esc(r.label)+' '+r.shown+'/'+r.eligible+' ('+r.percent.toFixed(2)+'%) · '+(need?'ขาดอีก '+need+' แมตช์จึงจะเกิน 90%':'เกิน 90% แล้ว');
  });
 const stamps=report.sources.map(s=>esc(s.name)+' · '+(s.checkedAt?esc(dailyEvidenceDate.format(new Date(s.checkedAt))):'ยังไม่ยืนยันเวลา'));
 return '<details id="daily-live-field-coverage" class="box"><summary>ความครบของคอลัมน์ · '+report.fixtures+' แมตช์ตามตัวกรอง</summary>'+
  (progress.length?'<p data-rank-progress>'+progress.join('<br>')+'</p>':'')+
  '<p>เวลาตรวจล่าสุดของแต่ละแหล่ง (ไทย) · '+stamps.join(' / ')+'</p>'+
  '<p>นับข้อมูลที่มีตามหลักฐานของแต่ละแมตช์ · คู่ต้องครบทั้งสองคนต่อฝั่ง · โปรไฟล์นับเฉพาะ Rallybook · ผลต่างกันรอยืนยัน '+report.conflicts+' แมตช์'+
  ' · ไม่รวมแถวราคาเสริม '+report.excluded+' แถว · — คือไม่มีแมตช์เข้าเกณฑ์ · เป้าหมาย 90%</p>'+
  '<div class="scroll"><table><thead><tr><th>คอลัมน์ / รายละเอียด</th><th>มีข้อมูล / เข้าเกณฑ์</th><th>ความครบ</th></tr></thead><tbody>'+
  report.rows.map(r=>'<tr><td>'+esc(r.label)+'</td><td>'+(r.eligible?r.shown+'/'+r.eligible:'—')+'</td><td>'+(r.percent===null?'—':r.percent.toFixed(2)+'%')+'</td></tr>').join('')+'</tbody></table></div></details>';
}
function liveTennisDailySummary(rows,now=Date.now()){
 const live=rows.filter(r=>r.supplemental&&r.provider==='LiveTennisAPI');
 const receipts=rows.filter(r=>r.net);
 const lastNet=latestDailyObservation(receipts.map(r=>r.net.checkedAt),now);
 const net=receipts.length?'<b>TennisExplorer.net · '+receipts.length+' แมตช์</b> · เวลาไทย · ตรวจ '+(lastNet?esc(dailyEvidenceDate.format(new Date(lastNet))):'ยังไม่ยืนยันเวลา')+'<br>':'';
 if(!live.length)return net?'<small id="daily-live-tennis-source">'+net+'</small>':'';
 const current=live.filter(r=>!r.verification?.retained),retained=live.length-current.length;
 const stamp=latestDailyObservation(current.map(r=>r.verification?.checkedAt),now),t=Date.parse(stamp),valid=!!stamp;
 const time=valid?dailyEvidenceDate.format(new Date(t))+' เวลาไทย':'ยังไม่ยืนยันเวลา';
 const age=valid&&now-t>3600000?' · ข้อมูลเกิน 1 ชม.':'';
 const sample=live[0].verification?.pagesRead===2?'2 หน้า':'หน้าแรก';
 const overlap=live[0].verification?.overlapRowsSkipped||0;
 const additional=current.filter(r=>r.verification?.matchEndpoint).length;
 const origin=!current.length?'ข้อมูลที่เก็บไว้':additional?' /fixtures ('+sample+') '+(current.length-additional)+' คู่ · /matches '+additional+' คู่':sample+' ของ /fixtures';
 return '<small id="daily-live-tennis-source" style="display:block" data-checked-at="'+esc(valid?stamp:'')+'">'+net+'LiveTennisAPI · '+live.length+' แมตช์จาก '+origin+(retained?' · ข้อมูลเดิม '+retained+' คู่':'')+(overlap?' · ตัดแถวซ้ำระหว่างหน้า '+overlap+' แถว':'')+' · ตรวจล่าสุด '+esc(time)+age+' · อาจซ้ำกับแหล่งอื่น · ไม่ใช่ยอดครอบคลุมทั้งหมด</small>';
}
function table(rows,preferred,liveRanks=false){if(!rows.length)return '<p class="empty-state">ยังไม่พบแมตช์ตามตัวเลือกในชุดข้อมูลที่ดึงได้</p>';
return '<div class="scroll daily-scroll" tabindex="0"><table class="daily-table daily-compact-table" style="width:100%;min-width:1600px"><thead><tr>'+["วัน / เวลาไทย", "รายการ / ประเทศ / ระดับ", "ประเภท / รอบ", "เงินรางวัลรวม / พื้นสนามแข่งขัน", "ผู้เล่น / ทีม A", "อันดับ A", "ผู้เล่น / ทีม B", "อันดับ B", "ราคา A", "ราคา B", "สถานะ / ผล", "สกอร์รายเซต (A–B)", "AI วิเคราะห์", "รายละเอียด / ที่มา"].map(x=>'<th scope="col">'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map((r,rowIndex)=>{
r=bindDailyProfiles(r);
if(r.supplemental)return supplementalTennisCells(r);
const e=r.event,source=r.net?.source||'https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');let a=r.a,b=r.b,prices=r.prices,ranks=r.ranks,ages=r.ages,score=r.score,winner=r.winner;
if(preferred&&(b.id===preferred||b.members?.some(m=>m.id===preferred))){[a,b]=[b,a];prices=[prices[1],prices[0]];ranks=[ranks[1],ranks[0]];ages=[ages[1],ages[0]];winner=winner?3-winner:null;score=score.split(' ').map(x=>x.replace(/^(\d+)-(\d+)(.*)$/,'$2-$1$3')).join(' ')}
const odds=prices?.every(x=>x>1)?{player:prices[0],opponent:prices[1],date:r.sourceDate,source:'tennisexplorer',kind:'source_display',url:source}:null;
const cell=x=>'<td>'+x+'</td>';
const analysis='hub.html?'+new URLSearchParams({view:'match',day:r.date,match:r.id});
const profile=(p,playerAge)=>linkPlayer({...p,gender:p.gender||e.gender},r.date,r.discipline)+surfaceLink(p,r.date)+(p.birthDate||p.members?.length?'':'<small>'+age(p,r.date,playerAge)+'</small>');
const ranksCell=(p,atMatch,side)=>{
 const key=(p.url||'').replace('https://www.tennisexplorer.com/','').replace(/\/$/,'');
 const proof=r.verification?.singlesRankingEvidence?.[key];
 const publication=proof && proof.rank===atMatch && proof.date<=r.date && /^https:\/\/www\.tennisexplorer\.com\/ranking\//.test(proof.source)?
  '<small><a href="'+esc(proof.source)+'" target="_blank" rel="noopener">ประกาศ '+esc(proof.date)+'</a></small>':'';
 const high=highestRank(p,r.discipline,r.event.gender);
 return rank(p,r.date,atMatch)+publication+currentSinglesBadge(r,p)+(liveRanks?'<span data-daily-high-row="'+rowIndex+'" data-daily-high-side="'+side+'">'+high+'</span>':high);
};
const court=surfaceNames[e.surface]?(esc(e.surface==='HARD'?'ฮาร์ดคอร์ต (พื้นแข็ง)':e.surface==='MIXED'?'รายการใช้หลายพื้นสนาม · ยังไม่ยืนยันคอร์ตของแมตช์':surfaceNames[e.surface])+(e.venue==='I'?' · ในร่ม':e.venue==='O'?' · กลางแจ้ง':'')+(e.surfaceSource?'<small><a href="'+esc(e.surfaceSource)+'" target="_blank" rel="noopener">ข้อมูลสนาม</a></small>':'')):esc(e.venue==='I'?'ในร่ม · ยังไม่ยืนยันพื้นสนาม':e.venue==='O'?'กลางแจ้ง · ยังไม่ยืนยันพื้นสนาม':'ยังไม่ยืนยันพื้นสนาม');
const category=({mixed:'ผสม',men:'ชาย',women:'หญิง'}[e.gender]||'ยังไม่ยืนยันเพศ')+' · '+(r.discipline==='doubles'?'คู่':'เดี่ยว');
const values=[esc(r.date)+'<br>'+esc(r.time||'รอประกาศเวลา'),'<a href="'+esc(e.url)+'" target="_blank" rel="noopener">'+esc(e.title)+'</a><small>'+esc(country(e.country||e.hostName))+' · '+esc(levelLabel(e.level))+(e.catalogueName?' · ชื่อรายการจาก MoviOdds':'')+'</small>',esc(category)+'<small>'+esc(r.round||'รอยืนยันรอบ')+'</small>',prizeCourtHTML(money(e),court),profile(a,ages[0]),ranksCell(a,ranks[0],'a'),profile(b,ages[1]),ranksCell(b,ranks[1],'b')];
if(r.net)values[1]+='<small><a data-tennis-net href="'+esc(r.net.source)+'" target="_blank" rel="noopener">TennisExplorer.net ↗</a></small>';
const quoteCells=odds?RallybookOdds.cells(odds,{winner,date:r.date,future:r.status==='scheduled'}):partialOdds(prices,winner,source);
const ending=['<span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status]||r.status)+'</span>'+(winner?'<small>'+ (winner===1?'A ชนะ':'B ชนะ')+'</small>':''),esc(score||'—'),researchButton(r)+(window.RallybookHubCore?.pendingAnalysis?.() || 'รอวิเคราะห์'),'<a href="odds-history.html?'+new URLSearchParams({sport:'tennis',date:r.date,id:r.id})+'">ประวัติราคา / Export</a><br><a href="match.html?'+new URLSearchParams({day:r.date,match:r.id})+'">ราคา / Bookmaker</a><br><a href="'+esc(analysis)+'">ข้อมูลสถิติแมตช์</a><br>'+compactTennisEvidence(r,source)];
return '<tr data-fixture-id="'+esc(r.id)+'"><td data-export-date="'+esc(r.date)+'" data-export-time="'+esc(r.time||'')+'">'+values[0]+'</td><td data-export-competition="'+esc(e.title||'')+'" data-export-country="'+esc(e.country||e.hostName?country(e.country||e.hostName):'')+'" data-export-level="'+esc(levelLabel(e.level)||'')+'">'+values[1]+'</td><td data-export-gender="'+esc(({mixed:'ผสม',men:'ชาย',women:'หญิง'})[e.gender]||'')+'" data-export-discipline="'+esc(r.discipline==='doubles'?'คู่':r.discipline==='singles'?'เดี่ยว':'')+'" data-export-round="'+esc(r.round||'')+'">'+values[2]+'</td>'+values.slice(3).map(cell).join('')+quoteCells+ending.map(cell).join('')+'</tr>';

}).join('')+'</tbody></table></div>'}
async function playerPanels(pair,gender,year,filters={}){if(Number(year)!==Number(TODAY.slice(0,4)))return '<p class="hint">เลือกฤดูกาลปัจจุบันเพื่อดูคู่แข่งขันและรายชื่อสมัครล่วงหน้า</p>';await ensureUpcoming();const entries=await RallybookEntries.load();return pair.map(p=>{
let rows=(upcoming[gender]?.[p.id]||[]).map(([date,r])=>unpack(r,date)).filter(r=>r.date>=TODAY);if(filters.status)rows=rows.filter(r=>r.status===filters.status);if(filters.court)rows=rows.filter(r=>r.event.surface===filters.court);if(filters.level)rows=rows.filter(r=>levelMatches(r.event.level,filters.level));
return '<section class="box future-log"><h3>'+esc(p.name)+'</h3>'+RallybookEntries.panel(entries,p,gender,filters.status==='scheduled'?'':filters.status||'')+'<h4>แมตช์ล่วงหน้า / กำลังแข่งขัน · '+rows.length+' แมตช์</h4>'+table(rows,p.id)+'</section>'}).join('')}
async function historyFixtures(p,gender,year,filters={}){
 await ensureUpcoming();
 const rows=(upcoming[gender]?.[p.id]||[]).map(([date,r])=>unpack(r,date)).filter(r=>r.date.startsWith(String(year))&&r.date>=TODAY&&['scheduled','live','unconfirmed','postponed'].includes(r.status)&&(!filters.court||r.event.surface===filters.court)&&(!filters.level||levelMatches(r.event.level,filters.level)));
 const unique=[...new Map(rows.map(r=>[r.id,r])).values()].sort((a,b)=>(a.date+'T'+(a.time||'99:99')).localeCompare(b.date+'T'+(b.time||'99:99')));
 return {count:unique.length,html:unique.map(r=>{
  const side=(r.b.id===p.id||r.b.members?.some(m=>m.id===p.id))?1:0,own=side?r.b:r.a,opp=side?r.a:r.b,e=r.event,prices=side?[r.prices[1],r.prices[0]]:r.prices,source='https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');
  const odds=prices.every(x=>x>1)?{player:prices[0],opponent:prices[1],source:'tennisexplorer',kind:'source_display',url:source}:null;
  return '<tr class="history-fixture" data-history-player="'+p.id+'" data-fixture-id="'+esc(r.id)+'"><td>'+esc(r.date)+'<br><b>'+esc(r.time||'รอประกาศเวลา')+'</b></td><td class="tour"><a href="'+esc(e.url)+'" target="_blank" rel="noopener">'+esc(e.title)+'</a><small>'+esc(country(e.country||e.hostName))+' · '+esc(e.level)+'</small></td><td>'+money(e)+'</td><td>'+esc(surfaceNames[e.surface]||'รอยืนยันพื้นสนาม')+'<small>'+esc(r.round||'รอประกาศรอบ')+'</small></td><td>'+rank(own,r.date,r.ranks[side])+'</td><td>'+linkPlayer(opp,r.date)+'</td><td>'+age(opp,r.date,r.ages[1-side])+'</td><td>'+rank(opp,r.date,r.ranks[1-side])+'</td>'+RallybookOdds.cells(odds,{future:true,date:r.date})+'<td><span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status])+'</span></td><td>รอผลการแข่งขัน<small><a href="'+source+'" target="_blank" rel="noopener">คู่แข่งขันที่ประกาศ ↗</a></small></td></tr>';
 }).join('')};
}

function opponentBio(gender,year,id,date,storedAge,storedCountry){
 const p=RallybookPlayerLinks.resolve(gender,year,id),born=p?.birthDate||window.rallyBirthdays?.[gender]?.[id];let age=storedAge??null;
 if(age==null&&born&&date){const [y,m,d]=born.split('-').map(Number),[yy,mm,dd]=date.split('-').map(Number),value=yy-y-(mm<m||mm===m&&dd<d?1:0);if(Number.isFinite(value)&&value>=0)age=value}
 return {age,country:storedCountry||p?.country||null,countryBasis:storedCountry?'match':'profile'};
}
window.RallybookDaily={playerPanels,historyFixtures,opponentBio,freshnessLabel,tournamentGroups,tournamentListHTML,tournamentSearch,tournamentSearchMatches,tournamentVisible,tournamentTotals,tournamentSort,tournamentSelection,tournamentPresetList,tournamentPresetAdd,tournamentPresetMatch,tournamentPresetStorageKey,tournamentPriceState,tournamentPriceCoverage,tournamentReportSheets,tournamentFavorite,tournamentWatchParse,tournamentWatchChange,tournamentFavoriteGroups};
let renderSeq=0,lastRows=[],initialized=false;
const cachedDays=new Map();
function value(id){return $(id)?.value||''}
function filterRows(rows){
 const query=searchKey(value('daily-search')),gender=value('daily-gender'),level=value('daily-level'),discipline=value('daily-discipline'),status=value('daily-status'),surface=value('daily-surface');
 return rows.filter(r=>
 (!gender||r.event.gender===gender)&&levelMatches(r.event.level,level)&&(!discipline||r.discipline===discipline)&&(!status||(status==='other'?!['scheduled','live','completed'].includes(r.status):r.status===status))&&(!surface||String(r.event.surface||'').toUpperCase()===surface.toUpperCase())&&(!selectedEvents||selectedEvents.has(r.event.groupKey||r.event.url))&&(!query||searchKey([r.a.name,r.b.name,r.a.displayName,r.b.displayName,...[r.a,r.b].flatMap(s=>s.members?.map(m=>m.name)||[]),r.event.title,levelLabel(r.event.level),country(r.event.country)].join(' ')).includes(query)));
}
const initialEvents=new URLSearchParams(location.search).getAll('daily_event');
let selectedEvents=initialEvents.length?new Set(initialEvents.filter(Boolean)):null;
// The default board follows Bangkok. A day link or any manual date stays pinned.
const initialDailyDate=new URLSearchParams(location.search).get('day');
let followBangkokToday=!initialDailyDate;
let eventDate=value('daily-date')||initialDailyDate||TODAY;
function selectDailyDate(date,follow=false){
 followBangkokToday=follow;
 $('daily-date').value=date;
 return renderDaily();
}
function dailyRolloverDue(now){
 const displayed=value('daily-date');
 return followBangkokToday&&!!displayed&&displayed!==bangkokDay(now);
}
function levelPosition(level){
 if(level==='Grand Slam')return 50000;
 if(/^(ATP|WTA)/.test(level))return (level.includes('Challenger')||level==='WTA 125'?20000:30000)+(level.includes('Finals')?2000:Number(level.match(/\d+/)?.[0]||0));
 if(level.startsWith('ITF'))return 10000+Number(level.match(/\d+/)?.[0]||0);
 if(level==='UTR Series')return 9000;
 return 0;
}
function addLevelOptions(select,levels){
 if(!select)return;
 const known=new Set([...select.options].map(o=>o.value));
 for(const level of levels){if(!level||known.has(level))continue;
 const o=new Option(levelLabel(level),level);const group=/^ITF [WM]\d+$/.test(level)?select.querySelector('optgroup[label="ITF '+(level.includes(' W')?'หญิง':'ชาย')+'"]'):null;
 if(group){const next=[...group.children].find(x=>levelPosition(x.value)<levelPosition(level));group.insertBefore(o,next||null)}else select.append(o);known.add(level);
 }
}
// Searching the directory only changes which tournament rows are visible,
// never the selected tournaments or the normal match filters.
function tournamentSearchMatches(group,query){
 const q=String(query||'').normalize('NFKC').trim().toLocaleLowerCase();
 const text=[group.title,group.country,group.countryLabel,group.level,group.gender,group.genderLabel,group.typeLabel].filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase();
 return !q||q.split(/\s+/).every(t=>text.includes(t));
}
// Coverage describes displayed A/B odds, not all markets or a live feed.
function tournamentPriceState(row,supported=true,requireInfo=false){
 if(!supported)return 'priceUnknown';
 const valid=v=>typeof v==='number'&&Number.isFinite(v)&&v>1,count=Array.isArray(row.prices)?row.prices.slice(0,2).filter(valid).length:0;
 if(count&&requireInfo&&!row.priceInfo)return 'priceUnknown';
 return count===2?'priced':count===1?'partial':'missing';
}
function tournamentPriceCoverage(g){return g.matches>0&&!(g.priceUnknown>0)?100*(g.priced||0)/g.matches:null}
function tournamentPriceText(g){const p=tournamentPriceCoverage(g);return p===null?'—':p.toFixed(2)+'%'}
function tournamentPriceValue(g,k){return g.priceUnknown===g.matches&&g.matches>0?'—':Number(g[k])||0}
function tournamentReportSheets(groups,visible,selected,describe,sport,date){
 const heads=['กีฬา','วันแข่ง','ประเทศ','ทัวร์นาเมนต์','ระดับ','Match ทั้งหมด','รอแข่ง','Live ณ เวลาตรวจ','จบแล้ว','อื่น ๆ','A/B ครบ','ไม่ครบ 1 ฝั่ง','ไม่พบราคา A/B','ไม่ทราบ / ไม่รองรับ','Coverage A/B %','เลือก','เวลาเริ่มคู่แรก (ไทย)','เวลาเริ่มคู่สุดท้าย (ไทย)','แมตช์ที่ทราบเวลา','แมตช์เข้าเกณฑ์เวลา'];
 const values=g=>['priced','partial','missing'].map(k=>tournamentPriceValue(g,k)==='—'?'':g[k]||0);
 const pct=g=>{const p=tournamentPriceCoverage(g);return p===null?'':Number(p.toFixed(2))};
 const make=(name,rows)=>({name,rows:[heads,...rows.map(g=>{const d=describe(g);return [sport,date,d.countryLabel||g.country,g.title+(d.typeLabel?' · '+d.typeLabel:''),d.category||'',g.matches,g.scheduled,g.live,g.completed,g.other,...values(g),g.priceUnknown||0,pct(g),selected.has(g.key)?'ใช่':'ไม่',g.firstTime||'',g.lastTime||'',g.timedMatches||0,g.timeEligible||0]})]});
 const chosen=groups.filter(g=>selected.has(g.key)),summary=[['ขอบเขต','รายการ','Match ทั้งหมด','รอแข่ง','Live','จบ','อื่น ๆ','A/B ครบ','ไม่ครบ','ไม่พบ','ไม่ทราบ','Coverage A/B %','เวลาเริ่มคู่แรก (ไทย)','เวลาเริ่มคู่สุดท้าย (ไทย)','แมตช์ที่ทราบเวลา','แมตช์เข้าเกณฑ์เวลา']];
 for(const [name,rows] of [['ทั้งหมด',groups],['ผลค้นหา',visible],['ที่เลือก',chosen]]){const g=tournamentTotals(rows);summary.push([name,g.items,g.matches,g.scheduled,g.live,g.completed,g.other,...values(g),g.priceUnknown,pct(g),g.firstTime||'',g.lastTime||'',g.timedMatches||0,g.timeEligible||0])}
 return [{name:'สรุป',rows:summary},make('รายการทั้งหมด',groups),make('ผลค้นหา',visible),make('รายการที่เลือก',chosen),{name:'นิยาม',rows:[['รายการ','ความหมาย'],['Coverage A/B','คู่ที่มีราคาทั้งสองฝั่งในตารางรายวัน / คู่ทั้งหมด × 100 ไม่ใช่ทุกตลาดหรือราคาสด'],['ไม่พบราคา','ไม่พบราคา A/B ที่ใช้ได้ใน snapshot ไม่ยืนยันว่าต้นทางไม่มีราคา'],['ไม่ทราบ','ไม่รองรับราคา หรือขาดหลักฐานแหล่งราคาที่จำเป็น; ไม่คำนวณ % หากมีคู่ไม่ทราบ'],['ช่วงเวลาเริ่มแข่ง','เวลาไทยตามตารางที่ทราบในวันที่เลือก ไม่รวมคู่เลื่อน ยกเลิก ยุติ หรือ walkover; ไม่ใช้เวลาที่มีข้อขัดแย้งหรือถูกระบุว่าไม่ยืนยัน; ไม่ใช่เวลาจบ'],['กีฬา',sport],['วันแข่ง',date]]}];
}
// Shared with daily-overview.html. Preserve watchlisted matches and other
// sports when modifying league favorites; never alter a corrupted store.
const tournamentWatchStorage='rallybook.daily.watchlist.v1',tournamentWatchLimit=2000;
function tournamentFavorite(g,sport){
 const title=String(g.title||'').trim();if(!title||['ไม่ระบุรายการ','ยังไม่ระบุรายการ'].includes(title))return null;
 const country=String(g.country||''),level=String(g.watchLevel??g.level??'');
 const key=JSON.stringify(['league',sport,...[country,title,level].map(v=>String(v).normalize('NFKC').trim().toLowerCase())]);
 return {key,kind:'league',sport,title,country,level};
}
function tournamentWatchParse(raw){
 const data=JSON.parse(raw||'[]');if(!Array.isArray(data)||data.length>tournamentWatchLimit||data.some(r=>!r||typeof r.key!=='string'||!['league','match'].includes(r.kind)||typeof r.sport!=='string'))throw Error('ข้อมูลรายการโปรดไม่ถูกต้อง · ไม่เขียนทับ');
 return data;
}
function tournamentWatchChange(items,entries,remove=false){
 const next=new Map(items.map(r=>[r.key,r]));
 for(const item of entries){if(!item)continue;if(remove)next.delete(item.key);else if(!next.has(item.key))next.set(item.key,item)}
 if(next.size>tournamentWatchLimit)throw Error('รายการโปรดรวมได้สูงสุด '+tournamentWatchLimit+' รายการ');
 return [...next.values()];
}
function tournamentFavoriteGroups(groups,items,sport){
 const keys=new Set(items.filter(r=>r.kind==='league'&&r.sport===sport).map(r=>r.key));
 return groups.filter(g=>keys.has(tournamentFavorite(g,sport)?.key));
}
function tournamentVisible(group,filters={},checked=false){
 return tournamentSearchMatches(group,filters.query)&&(!filters.country||group.country===filters.country)&&(!filters.level||(Array.isArray(filters.level)?(!filters.level.length||filters.level.includes(group.level)):group.level===filters.level))&&(!filters.status||(filters.status==='other'?Math.max(0,group.matches-group.scheduled-group.live-group.completed)>0:Number(group[filters.status])>0))&&(!filters.price||(filters.price==='gap'?(group.partial||0)+(group.missing||0)>0:Number(group[filters.price])>0))&&(!filters.selectedOnly||checked)&&(!filters.favoriteOnly||filters.favorite===true);
}
function tournamentTotals(groups){
 const totals={items:groups.length,matches:0,scheduled:0,live:0,completed:0,other:0,priced:0,partial:0,missing:0,priceUnknown:0};
 for(const g of groups){
  for(const k of ['matches','scheduled','live','completed','other','priced','partial','missing','priceUnknown','timedMatches','timeEligible'])totals[k]=(totals[k]||0)+(Number(g[k])||0);
  if(g.firstTime&&(!totals.firstTime||g.firstTime<totals.firstTime))totals.firstTime=g.firstTime;
  if(g.lastTime&&(!totals.lastTime||g.lastTime>totals.lastTime))totals.lastTime=g.lastTime;
 }
 return totals;
}
// Daily boards already provide local Bangkok HH:mm. Never infer an unknown time.
function tournamentAddKickoff(g,m){
 if(['postponed','cancelled','abandoned','walkover'].includes(m.status))return;
 g.timeEligible=(g.timeEligible||0)+1;
 if(m.sourceConflicts||m.timeValid===false)return;
 const t=typeof m.time==='string'?m.time.trim():'';
 if(!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t))return;
 g.timedMatches=(g.timedMatches||0)+1;
 g.kickoffTimes??={};g.kickoffTimes[t]=(g.kickoffTimes[t]||0)+1;
 if(!g.firstTime||t<g.firstTime)g.firstTime=t;
 if(!g.lastTime||t>g.lastTime)g.lastTime=t;
}
function tournamentTimeHTML(g){
 const range=g.firstTime&&g.lastTime?esc(g.firstTime+' – '+g.lastTime):'—';
 return range+(g.timeEligible>0&&g.timedMatches!==g.timeEligible?'<br><small>ทราบเวลา '+(g.timedMatches||0)+'/'+g.timeEligible+'</small>':'');
}
function tournamentSort(groups,order,describe){
 const compare=(a,b)=>dailyNumericCollator.compare(String(a??''),String(b??''));
 return [...groups].sort((a,b)=>{
  const x=describe(a),y=describe(b);
  return (order==='start-asc'||order==='start-desc'||order==='end-asc'||order==='end-desc'?(()=>{const k=order.startsWith('end')?'lastTime':'firstTime';return (!a[k]?1:0)-(!b[k]?1:0)||(a[k]&&b[k]?compare(a[k],b[k])*(order.endsWith('desc')?-1:1):0)})():order==='matches-desc'?b.matches-a.matches:order==='matches-asc'?a.matches-b.matches:order==='live-desc'?b.live-a.live:order==='coverage-desc'||order==='coverage-asc'?((tournamentPriceCoverage(a)===null?1:0)-(tournamentPriceCoverage(b)===null?1:0)||((tournamentPriceCoverage(a)??0)-(tournamentPriceCoverage(b)??0))*(order==='coverage-desc'?-1:1)):order==='missing-desc'?((b.missing||0)+(b.partial||0))-((a.missing||0)+(a.partial||0)):order==='name'?compare(a.title,b.title):compare(x.countryLabel||x.country,y.countryLabel||y.country))||compare(a.title,b.title)||compare(a.key,b.key);
 });
}
function tournamentSearch(groups,query='',onlySelected=false,selected=null,order='name',options={}){const rows=groups.filter(g=>tournamentVisible(tournamentDescribe(g),{...options,query,selectedOnly:onlySelected},selected===null||selected.has(g.key)));return order==='original'?rows:tournamentSort(rows,order==='count'?'matches-desc':order==='countAsc'?'matches-asc':order,tournamentDescribe)}
function tournamentSelection(groups,selected,visible,operation){
 const next=new Set(selected===null?groups.map(g=>g.key):selected);
 for(const g of visible)['clear','remove'].includes(operation)?next.delete(g.key):next.add(g.key);
 return next;
}
function tournamentFooterHTML(groups,visible,selected){
 const row=(name,t)=>'<tr><td colspan="3" style="padding:8px">'+name+' · '+t.items+' รายการ</td>'+['matches','timeRange','scheduled','live','completed','other'].map(k=>'<td style="padding:8px;text-align:right">'+(k==='timeRange'?tournamentTimeHTML(t):t[k])+'</td>').join('')+['priced','partial','missing'].map(k=>'<td style="padding:8px;text-align:right">'+tournamentPriceValue(t,k)+'</td>').join('')+'<td style="padding:8px;text-align:right">'+t.priceUnknown+'</td><td style="padding:8px;text-align:right">'+tournamentPriceText(t)+'</td><td></td></tr>';
 return row('รวมทั้งหมด',tournamentTotals(groups))+row('รวมผลค้นหารายการ',tournamentTotals(visible))+row('รวมเฉพาะที่เลือก',tournamentTotals(groups.filter(g=>selected===null||selected.has(g.key))));
}
function tournamentTableHTML(groups,selected,describe,valueOf,allGroups=groups){
 const cell=(v,style='')=>'<td style="padding:8px;vertical-align:middle;'+style+'">'+v+'</td>',num='text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums';
 const heads=['เลือก','ประเทศ','ลีก / ทัวร์นาเมนต์','Match ทั้งหมด','เวลาเริ่มคู่แรก – คู่สุดท้าย (ไทย)','รอแข่ง','Live ณ เวลาตรวจ','จบแล้ว','อื่น ๆ','A/B ครบ','ไม่ครบ 1 ฝั่ง','ไม่พบราคา A/B','ไม่ทราบ','Coverage A/B %','เปิดดู'];
 return '<p class="hint">เลือกหลายรายการได้ · กดดู Match เพื่อเปิดรายการเดียวและล้างตัวกรอง Match เดิม · ยอดนับจากข้อมูลวันที่เลือก · ช่วงเวลาไทยตามตารางที่ทราบ ไม่รวมคู่เลื่อน/ยกเลิก ไม่ใช่เวลาจบคู่สุดท้าย</p><table class="tournament-directory-table" style="width:100%;min-width:1360px;border-collapse:collapse"><thead style="position:sticky;top:0;z-index:1;background:#e7efe9;color:#123f31"><tr>'+heads.map((h,i)=>'<th scope="col" style="padding:8px;text-align:'+(i>=3&&i<=13?'right':'left')+';white-space:nowrap">'+(i===0?'<label><input type="checkbox" data-tournament-master data-tournament-header aria-label="เลือกหรือยกเลิกเฉพาะรายการที่แสดง"> '+esc(h)+'</label>':esc(h))+'</th>').join('')+'</tr></thead><tbody data-tournament-body>'+groups.map((g,i)=>{
  const x=describe(g),checked=selected===null||selected.has(g.key),countCell=k=>g[k]>0?'<button type="button" data-tournament-status="'+k+'" data-tournament-index="'+i+'" title="ดู Match ตามสถานะ">'+g[k]+'</button>':'0';
  return '<tr data-tournament-row="'+i+'" style="border-bottom:1px solid #dbe3dd">'+cell('<input type="checkbox" data-tournament-check="'+i+'" aria-label="เลือก '+esc(g.title)+'" value="'+esc(valueOf(g,i))+'" '+(checked?'checked':'')+'>','text-align:center')+cell(esc(x.countryLabel||g.country||'ไม่ระบุประเทศ'))+cell('<button type="button" data-tournament-star="'+i+'" aria-label="ติดตามรายการ" aria-pressed="false" title="รายการโปรด">☆</button> <button type="button" data-view-tournament="'+i+'" style="background:transparent;color:inherit;text-align:left;text-decoration:underline;border:0;padding:0;font-weight:600">'+esc(g.title)+'</button>'+(x.category?'<br><small>'+esc(x.category)+'</small>':'')+'<br><small style="font-weight:600">ประเภท: '+esc(x.typeLabel||'ยังไม่ยืนยันประเภท')+'</small>')+cell('<b>'+g.matches+' แมตช์</b>',num)+cell(tournamentTimeHTML(g),num)+cell(countCell('scheduled'),num)+cell(countCell('live'),num)+cell(countCell('completed'),num)+cell('<small>อื่น ๆ '+g.other+'</small> '+countCell('other'),num)+cell(tournamentPriceValue(g,'priced'),num)+cell(tournamentPriceValue(g,'partial'),num)+cell(tournamentPriceValue(g,'missing'),num)+cell(g.priceUnknown||0,num)+cell(tournamentPriceText(g),num)+cell('<button type="button" data-open-tournament="'+i+'">ดู Match</button>','white-space:nowrap')+'</tr>';
 }).join('')+'</tbody><tfoot data-tournament-totals style="background:#e7efe9;color:#123f31;font-weight:600">'+tournamentFooterHTML(allGroups,groups,selected)+'</tfoot></table>'+(groups.length?'':'<p>ยังไม่มีรายการในชุดข้อมูลวันที่เลือก</p>');
}
// Presets store exact tournament keys, not match IDs or provider requests.
// They are applied explicitly and only to tournaments present in the loaded day.
function tournamentPresetList(raw){
 let parsed;try{parsed=JSON.parse(raw||'[]')}catch{return []}
 if(!Array.isArray(parsed))return [];
 const names=new Set(),out=[];
 for(const p of parsed){
  if(!p||typeof p.name!=='string'||!p.name.trim()||p.name.length>60||!Array.isArray(p.keys)||!p.keys.length||p.keys.length>1000||p.keys.some(k=>typeof k!=='string'||!k||k.length>2048))continue;
  const name=p.name.trim(),key=name.normalize('NFKC').toLowerCase();if(names.has(key))continue;
  names.add(key);out.push({name,keys:[...new Set(p.keys)]});if(out.length===20)break;
 }
 return out;
}
function tournamentPresetAdd(presets,name,keys){
 name=String(name||'').trim();const ids=[...new Set(keys)];
 if(!name||name.length>60)throw Error('กรอกชื่อชุด 1–60 ตัวอักษร');
 if(!ids.length)throw Error('เลือกอย่างน้อย 1 รายการก่อนบันทึก');
 if(ids.length>1000||ids.some(k=>typeof k!=='string'||!k||k.length>2048))throw Error('ชุดเลือกมีรายการมากเกินไปหรือรหัสไม่ถูกต้อง');
 if(presets.some(p=>p.name.normalize('NFKC').toLowerCase()===name.normalize('NFKC').toLowerCase()))throw Error('ชื่อชุดนี้มีอยู่แล้ว กรุณาใช้ชื่อใหม่');
 if(presets.length>=20)throw Error('บันทึกได้สูงสุด 20 ชุดต่อกีฬา');
 return [...presets,{name,keys:ids}];
}
function tournamentPresetMatch(groups,preset){
 const available=new Set(groups.map(g=>g.key)),keys=new Set(preset.keys);
 const selected=new Set([...keys].filter(k=>available.has(k)));
 return {selected,missing:[...keys].filter(k=>!available.has(k)),totals:tournamentTotals(groups.filter(g=>selected.has(g.key)))};
}
function tournamentPresetStorageKey(sport){return 'rallybook.tournament-presets.v1.'+sport}
function bindTournamentPresets(panel,groups,sport,getSelected,setSelected){
 const q=k=>panel.querySelector('[data-tournament-preset-'+k+']'),name=q('name'),select=q('list'),save=q('save'),load=q('load'),remove=q('remove'),message=q('message');
 let presets=[],available=true,key=tournamentPresetStorageKey(sport);
 try{presets=tournamentPresetList(localStorage.getItem(key))}catch{available=false}
 function refresh(chosen=''){
  select.innerHTML='<option value="">เลือกชุดที่บันทึก</option>'+presets.map((p,i)=>'<option value="'+i+'">'+esc(p.name)+' ('+p.keys.length+' รายการ)</option>').join('');
  select.value=chosen;save.disabled=!available||!groups.length;load.disabled=!available||!groups.length||select.value==='';remove.disabled=!available||select.value==='';if(!available)message.textContent='พื้นที่จัดเก็บในเบราว์เซอร์ไม่พร้อมใช้งาน';
 }
 function write(next){
  try{localStorage.setItem(key,JSON.stringify(next));presets=next;return true}catch{message.textContent='บันทึกในเบราว์เซอร์ไม่สำเร็จ';return false}
 }
 const prior=select.dataset.presetName||'',index=presets.findIndex(p=>p.name===prior);refresh(index<0?'':String(index));
 select.onchange=()=>{select.dataset.presetName=select.value===''?'':presets[Number(select.value)]?.name||'';load.disabled=!available||!groups.length||select.value==='';remove.disabled=!available||select.value==='';message.textContent=''};
 save.onclick=()=>{try{const next=tournamentPresetAdd(presets,name.value,getSelected());if(write(next)){const i=next.length-1;select.dataset.presetName=next[i].name;refresh(String(i));name.value='';message.textContent='บันทึกชุด '+next[i].name+' แล้ว · เฉพาะเบราว์เซอร์นี้'}}catch(e){message.textContent=e.message}};
 load.onclick=()=>{if(select.value==='')return;const p=presets[Number(select.value)];if(!p)return;const result=tournamentPresetMatch(groups,p);if(!result.selected.size){message.textContent='ไม่พบรายการจากชุดนี้ในวันที่เลือก · ไม่เปลี่ยนการเลือกเดิม';return}setSelected(result.selected);message.textContent='โหลด '+result.totals.items+' รายการ / '+result.totals.matches+' Match · ไม่พบในวันนี้ '+result.missing.length+' รายการ (ยังเก็บในชุดเดิม)'};
 remove.onclick=()=>{if(select.value==='')return;const i=Number(select.value),p=presets[i];if(!p)return;if(write(presets.filter((_,j)=>j!==i))){select.dataset.presetName='';refresh();message.textContent='ลบชุด '+p.name+' แล้ว · ไม่เปลี่ยน Match ที่เลือก'}};
}
let tournamentMarketPromise;
function tournamentMarketModule(){if(window.RallybookOddsHistory?.mountTournamentMarketCoverage)return Promise.resolve(window.RallybookOddsHistory);if(!tournamentMarketPromise)tournamentMarketPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/api/data/odds-history.js';script.onload=()=>{if(window.RallybookOddsHistory?.mountTournamentMarketCoverage)resolve(window.RallybookOddsHistory);else reject(Error('ยังไม่มีโมดูลตรวจ Coverage รุ่นนี้'))};script.onerror=()=>reject(Error('โหลดโมดูลตรวจ Coverage ไม่สำเร็จ'));document.head.appendChild(script)}).catch(e=>{tournamentMarketPromise=null;throw e});return tournamentMarketPromise}
function bindTournamentSearch(host,groups,describe,onSelection,onShow=()=>{},sport='tennis',date='',onStatus=()=>{}){
 let panel=host.previousElementSibling;
 if(!panel||!panel.hasAttribute('data-tournament-search-panel')){
  panel=document.createElement('div');panel.setAttribute('data-tournament-search-panel','');panel.style.cssText='margin:10px 0;display:flex;flex-wrap:wrap;gap:8px;align-items:end';
  panel.innerHTML='<label>ค้นหาชื่อรายการ / ประเทศ <input type="search" data-tournament-search placeholder="Premier League, ไทย, ITF"></label><label>ประเทศ <select data-tournament-country></select></label><div>ระดับ <details data-tournament-level style="position:relative;min-width:145px"><summary style="cursor:pointer;border:1px solid #aab8b0;border-radius:6px;padding:9px;background:white">ทุกระดับ</summary><div data-level-options style="position:absolute;z-index:20;background:white;border:1px solid #aab8b0;border-radius:6px;padding:8px;min-width:180px;max-height:300px;overflow:auto;box-shadow:0 4px 12px #0002"></div></details></div><label>ราคา A/B <select data-tournament-price><option value="">ทุกสถานะราคา</option><option value="priced">มีคู่ A/B ครบ</option><option value="gap">มีคู่ขาดราคา</option><option value="partial">มีคู่ราคาไม่ครบ</option><option value="missing">มีคู่ไม่พบราคา</option><option value="priceUnknown">มีคู่ไม่ทราบ / ไม่รองรับ</option></select></label><label>สถานะ <select data-tournament-status><option value="">ทุกสถานะ</option><option value="scheduled">มีคู่รอแข่ง</option><option value="live">มีคู่ Live</option><option value="completed">มีคู่จบแล้ว</option><option value="other">มีสถานะอื่น</option></select></label><label>เรียงตาม <select data-tournament-sort><option value="country">ประเทศ / ชื่อ</option><option value="name">ชื่อรายการ</option><option value="start-asc">คู่แรก เร็ว → ช้า</option><option value="start-desc">คู่แรก ช้า → เร็ว</option><option value="end-asc">คู่สุดท้าย เร็ว → ช้า</option><option value="end-desc">คู่สุดท้าย ช้า → เร็ว</option><option value="matches-desc">Match มาก → น้อย</option><option value="matches-asc">Match น้อย → มาก</option><option value="live-desc">Live มาก → น้อย</option><option value="coverage-desc">Coverage มาก → น้อย</option><option value="coverage-asc">Coverage น้อย → มาก</option><option value="missing-desc">คู่ขาดราคามาก → น้อย</option></select></label><label><input type="checkbox" data-tournament-selected> เฉพาะที่เลือก</label><label><input type="checkbox" data-tournament-favorite-only> เฉพาะรายการโปรด ★</label><button type="button" data-tournament-favorite-add>เพิ่มรายการที่เลือกเป็นรายการโปรด</button><button type="button" data-tournament-favorite-pick>เลือก Match จากรายการโปรด</button><a data-tournament-overview href="daily-overview.html">ภาพรวม / รายการโปรดทุกกีฬา ↗</a><small data-tournament-favorite-message role="status" style="flex-basis:100%"></small><button type="button" data-tournament-select-visible>เลือกทั้งหมดที่แสดง</button><button type="button" data-tournament-clear-visible>ยกเลิกที่แสดง</button><button type="button" data-tournament-clear>ล้างตัวกรองรายการ</button><button type="button" data-tournament-show>ดู Match ที่เลือก</button><button type="button" data-tournament-market-coverage>ตรวจ Coverage 9 ตลาดที่เลือก</button><button type="button" data-tournament-export-xlsx>Export Tournament Excel</button><button type="button" data-tournament-export-csv>Export Tournament CSV (ผลค้นหา)</button><small style="flex-basis:100%">Coverage A/B = คู่ที่มีราคาทั้งสองฝั่งในตารางรายวัน ÷ คู่ทั้งหมด · ไม่ใช่ราคาสดหรือครบทุกตลาด · — หมายถึงประเมินไม่ได้</small><small data-tournament-visible role="status" style="flex-basis:100%"></small><div style="flex-basis:100%;display:flex;flex-wrap:wrap;align-items:end;gap:8px;padding:10px 0;border-top:1px solid #dbe3dd"><label>ชื่อชุดรายการ <input maxlength="60" data-tournament-preset-name placeholder="ลีกที่ติดตาม"></label><button type="button" data-tournament-preset-save>บันทึกชุดที่เลือก</button><label>ชุดที่บันทึก <select data-tournament-preset-list></select></label><button type="button" data-tournament-preset-load>โหลดชุด</button><button type="button" data-tournament-preset-remove>ลบชุดที่เลือก</button><small data-tournament-preset-message role="status" style="flex-basis:100%"></small></div><div data-tournament-market-result style="flex-basis:100%;min-width:0"></div>';
  host.parentElement.insertBefore(panel,host);
 }
 const q=k=>panel.querySelector('[data-tournament-'+k+']'),input=q('search'),country=q('country'),state=q('status'),order=q('sort'),only=q('selected'),status=q('visible'),level=q('level'),price=q('price');
 const levelValues=()=>[...level.querySelectorAll('input[data-level-choice]:checked')].map(x=>x.value);
 const previousLevels=levelValues(),levels=[...new Set(groups.map(g=>g.level).filter(Boolean))].sort(),levelOptions=level.querySelector('[data-level-options]');
 const levelBox=v=>'<label style="display:flex;align-items:center;gap:6px;white-space:nowrap;padding:4px"><input type="checkbox" data-level-choice value="'+esc(v)+'" style="width:18px;height:18px;flex:none"> '+esc(levelLabel(v))+' ('+groups.filter(g=>g.level===v).reduce((n,g)=>n+g.matches,0)+' Match)</label>';
 levelOptions.innerHTML='<button type="button" data-level-all>ทุกระดับ / ล้างที่เลือก</button>'+tennisLevelGroups(levels).map(([f,vs])=>'<details data-level-family style="border-bottom:1px solid #ddd;padding:5px"><summary><input type="checkbox" data-family-choice aria-label="'+esc(f)+'" style="width:18px;height:18px;vertical-align:middle"> '+esc(f)+' ('+vs.length+')</summary><div style="padding-left:16px">'+vs.map(levelBox).join('')+'</div></details>').join('');
 for(const box of levelOptions.querySelectorAll('[data-level-choice]'))box.checked=previousLevels.includes(box.value);
 const syncLevel=()=>{const chosen=levelValues();level.querySelector('summary').textContent=chosen.length?chosen.length+' ระดับที่เลือก':'ทุกระดับ';for(const family of levelOptions.querySelectorAll('[data-level-family]')){const boxes=[...family.querySelectorAll('[data-level-choice]')],master=family.querySelector('[data-family-choice]');master.checked=boxes.every(b=>b.checked);master.indeterminate=boxes.some(b=>b.checked)&&!master.checked;if(master.checked||master.indeterminate)family.open=true}};
 const clearLevels=()=>{for(const box of levelOptions.querySelectorAll('[data-level-choice]'))box.checked=false;syncLevel();};
 for(const master of levelOptions.querySelectorAll('[data-family-choice]')){master.onclick=e=>e.stopPropagation();master.onchange=()=>{for(const box of master.closest('[data-level-family]').querySelectorAll('[data-level-choice]'))box.checked=master.checked;syncLevel();apply()}};
 levelOptions.querySelector('[data-level-all]').onclick=()=>{clearLevels();apply()};
 syncLevel();level.parentElement.hidden=!levels.length;
 const marketResult=q('market-result');marketResult._marketCoverageToken=null;marketResult.innerHTML='';
 const last=country.value,countries=new Map();for(const g of groups)if(g.country)countries.set(g.country,describe(g).countryLabel||g.country);
 country.innerHTML='<option value="">ทุกประเทศ</option>'+[...countries].sort((a,b)=>a[1].localeCompare(b[1],'th')).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('');country.value=countries.has(last)?last:'';
 const entries=()=>[...host.querySelectorAll('[data-tournament-row]')].map(row=>({row,g:groups[Number(row.dataset.tournamentRow)],box:row.querySelector('input[type="checkbox"]')})).filter(x=>x.g&&x.box);
 let reportSelection=null,watch=[],watchReady=true;const favoriteOnly=q('favorite-only'),favoriteMessage=q('favorite-message');
 try{watch=tournamentWatchParse(localStorage.getItem(tournamentWatchStorage))}catch(e){watchReady=false;favoriteMessage.textContent=e.message||'ไม่สามารถอ่านรายการโปรด'}
 q('overview').href='daily-overview.html?date='+encodeURIComponent(date);
 const favoriteKeys=()=>new Set(tournamentFavoriteGroups(groups,watch,sport).map(g=>g.key));
 let favorites=favoriteKeys();
 function changeWatch(items,remove=false){try{const latest=tournamentWatchParse(localStorage.getItem(tournamentWatchStorage)),next=tournamentWatchChange(latest,items,remove);localStorage.setItem(tournamentWatchStorage,JSON.stringify(next));watch=next;favorites=favoriteKeys();favoriteMessage.textContent='บันทึกรายการโปรดแล้ว · ใช้ร่วมกับภาพรวมทุกกีฬาในเบราว์เซอร์นี้';apply()}catch(e){favoriteMessage.textContent=e.message||'บันทึกไม่สำเร็จ'}}
 const selectionSignature=()=>JSON.stringify(entries().filter(e=>e.box.checked).map(e=>e.g.key).sort());
 const visible=e=>tournamentVisible(describe(e.g),{query:input.value,country:country.value,status:state.value,level:levelValues(),price:price.value,selectedOnly:only.checked,favoriteOnly:favoriteOnly.checked,favorite:favorites.has(e.g.key)},e.box.checked);
 function apply(){
  if(reportSelection!==null&&reportSelection!==selectionSignature()){reportSelection=null;marketResult._marketCoverageToken=null;marketResult.textContent='รายการที่เลือกเปลี่ยนแล้ว · กดตรวจ Coverage 9 ตลาดใหม่'}
  const all=entries(),ordered=tournamentSort(groups,order.value,describe),byKey=new Map(all.map(e=>[e.g.key,e])),body=host.querySelector('[data-tournament-body]');
  const shown=all.filter(visible),picked=all.filter(e=>e.box.checked);
  for(const g of ordered){const e=byKey.get(g.key);if(e){e.row.style.display=visible(e)?'':'none';const star=e.row.querySelector('[data-tournament-star]');if(star){const saved=favorites.has(g.key);star.textContent=saved?'★':'☆';star.setAttribute('aria-pressed',String(saved));star.setAttribute('aria-label',(saved?'ยกเลิกติดตาม ':'ติดตาม ')+g.title);star.disabled=!watchReady||!tournamentFavorite(g,sport)}body?.appendChild(e.row)}}
  if(typeof window!=='undefined')window.RallybookTournamentTimeline?.mount(panel,{sport,date,entries:ordered.map(g=>byKey.get(g.key)).filter(e=>e&&visible(e)).map(e=>({g:e.g,desc:describe(e.g),checked:e.box.checked,open:()=>e.row.querySelector('[data-open-tournament]')?.click()}))});
  favoriteOnly.disabled=!watchReady;q('favorite-add').disabled=!watchReady||!picked.some(e=>tournamentFavorite(e.g,sport));q('favorite-pick').disabled=!watchReady||!favorites.size;
  const a=tournamentTotals(shown.map(e=>e.g)),b=tournamentTotals(picked.map(e=>e.g)),c=tournamentTotals(groups),foot=host.querySelector('[data-tournament-totals]');
  const row=(name,t)=>'<tr><td colspan="3" style="padding:8px">'+name+' · '+t.items+' รายการ</td>'+['matches','timeRange','scheduled','live','completed','other'].map(k=>'<td style="padding:8px;text-align:right">'+(k==='timeRange'?tournamentTimeHTML(t):t[k])+'</td>').join('')+['priced','partial','missing'].map(k=>'<td style="padding:8px;text-align:right">'+tournamentPriceValue(t,k)+'</td>').join('')+'<td style="padding:8px;text-align:right">'+t.priceUnknown+'</td><td style="padding:8px;text-align:right">'+tournamentPriceText(t)+'</td><td></td></tr>';
  if(foot)foot.innerHTML=row('รวมทั้งหมด',c)+row('รวมผลค้นหารายการ',a)+row('รวมที่เลือก',b);
  status.textContent='แสดง '+a.items+' / '+c.items+' รายการ ('+a.matches+' Match) · เลือก '+b.items+' รายการ ('+b.matches+' Match) · ค้นหาเฉพาะรายการ ไม่เปลี่ยน Match ที่เลือก';
  q('market-coverage').disabled=!picked.length||!date;q('select-visible').disabled=!shown.length||shown.every(e=>e.box.checked);q('clear-visible').disabled=!shown.some(e=>e.box.checked);const master=host.querySelector('[data-tournament-master]');if(master){master.disabled=!shown.length;master.checked=!!shown.length&&shown.every(e=>e.box.checked);master.indeterminate=shown.some(e=>e.box.checked)&&!master.checked}
 }
 function changeVisible(operation){
  const all=entries(),shown=all.filter(visible),next=tournamentSelection(groups,new Set(all.filter(e=>e.box.checked).map(e=>e.g.key)),shown.map(e=>e.g),operation);
  for(const e of all)e.box.checked=next.has(e.g.key);
  onSelection(next);apply();
 }
 input.oninput=apply;country.onchange=state.onchange=order.onchange=only.onchange=price.onchange=favoriteOnly.onchange=apply;level.onchange=()=>{syncLevel();apply()};
 for(const star of host.querySelectorAll('[data-tournament-star]'))star.onclick=()=>{const g=groups[Number(star.dataset.tournamentStar)],item=g&&tournamentFavorite(g,sport);if(item)changeWatch([item],favorites.has(g.key))};
 q('favorite-add').onclick=()=>changeWatch(entries().filter(e=>e.box.checked).map(e=>tournamentFavorite(e.g,sport)));
 q('favorite-pick').onclick=()=>{const next=new Set(favorites);if(!next.size)return;for(const e of entries())e.box.checked=next.has(e.g.key);onSelection(next);apply();favoriteMessage.textContent='เลือก '+next.size+' รายการโปรดที่พบในวันที่นี้ · รายการที่ไม่มีแข่งยังเก็บไว้'};
 for(const button of host.querySelectorAll('[data-tournament-index]'))button.onclick=()=>{const g=groups[Number(button.dataset.tournamentIndex)];if(g)onStatus(g,button.dataset.tournamentStatus)};
 for(const format of ['xlsx','csv'])q('export-'+format).onclick=()=>{try{const all=entries(),selected=new Set(all.filter(e=>e.box.checked).map(e=>e.g.key)),sheets=tournamentReportSheets(groups,all.filter(visible).map(e=>e.g),selected,describe,sport,date),X=window.RallybookExcel;if(!X?.workbook||!X?.sheetsCSV)throw Error('ระบบ Export ยังไม่พร้อม');const content=format==='xlsx'?X.workbook(sheets):X.sheetsCSV([sheets[2]]),blob=new Blob([content],{type:format==='xlsx'?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='rallybook-tournaments-'+sport+'-'+date+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){status.textContent='Export ไม่สำเร็จ: '+e.message}};
 q('market-coverage').onclick=async()=>{const selected=entries().filter(e=>e.box.checked).map(e=>e.g),token={};reportSelection=selectionSignature();marketResult._marketCoverageToken=token;if(!selected.length){marketResult.textContent='เลือกอย่างน้อยหนึ่งรายการ';return}marketResult.textContent='กำลังเปิดระบบตรวจคลังราคา…';try{const H=await tournamentMarketModule();if(marketResult._marketCoverageToken!==token||!marketResult.isConnected)return;await H.mountTournamentMarketCoverage(marketResult,path=>window.RallybookHubCore.get(path),selected,sport,date)}catch(e){if(marketResult._marketCoverageToken===token)marketResult.textContent=e.message||'เปิดระบบตรวจคลังไม่สำเร็จ'}};
 q('show').onclick=onShow;q('select-visible').onclick=()=>changeVisible('select');q('clear-visible').onclick=()=>changeVisible('clear');
 q('clear').onclick=()=>{input.value=country.value=state.value=price.value='';clearLevels();level.open=false;only.checked=favoriteOnly.checked=false;order.value='country';apply()};
 host.onchange=e=>{const master=host.querySelector('[data-tournament-master]');if(master&&e?.target===master){changeVisible(master.checked?'select':'clear');return}onSelection(new Set(entries().filter(e=>e.box.checked).map(e=>e.g.key)));apply()};
 bindTournamentPresets(panel,groups,sport,()=>entries().filter(e=>e.box.checked).map(e=>e.g.key),next=>{for(const e of entries())e.box.checked=next.has(e.g.key);onSelection(next);apply()});apply();
}
function resetTournamentSearch(host){const p=host?.previousElementSibling;if(p?.hasAttribute('data-tournament-search-panel')){for(const k of ['search','country','status','price'])p.querySelector('[data-tournament-'+k+']').value='';const level=p.querySelector('[data-tournament-level]');if(level){for(const box of level.querySelectorAll('input[data-level-choice]'))box.checked=false;const summary=level.querySelector('summary');if(summary)summary.textContent='ทุกระดับ';level.open=false;}p.querySelector('[data-tournament-selected]').checked=false;p.querySelector('[data-tournament-favorite-only]').checked=false;p.querySelector('[data-tournament-sort]').value='country';p.querySelector('[data-tournament-visible]').textContent=''}}
const tennisTypeLabels={ws:'หญิงเดี่ยว',ms:'ชายเดี่ยว',wd:'หญิงคู่',md:'ชายคู่',xd:'คู่ผสม',unknown:'ยังไม่ยืนยันประเภท'};
function tennisMatchType(r){
 const g=r.event?.gender,d=r.discipline;
 if(d==='mixed'||d==='mixed_doubles'||(d==='doubles'&&g==='mixed'))return 'xd';
 if(d==='singles'&&g==='women')return 'ws';
 if(d==='singles'&&g==='men')return 'ms';
 if(d==='doubles'&&g==='women')return 'wd';
 if(d==='doubles'&&g==='men')return 'md';
 return 'unknown';
}
function tennisTypeText(g){return Object.entries(tennisTypeLabels).filter(([k])=>g.types?.[k]>0).map(([k,v])=>v+(Object.keys(g.types).length>1?' ('+g.types[k]+')':'')).join(' / ')||'ยังไม่ยืนยันประเภท'}
function tournamentGroups(rows){
 const groups=new Map(),seen=new Set();
 for(const r of rows){if(r.id&&seen.has(r.id))continue;if(r.id)seen.add(r.id);const e=r.event,key=e.groupKey||e.url;let g=groups.get(key);
  if(!g){g={key,title:e.title||'ยังไม่ระบุรายการ',level:e.level||'ไม่ระบุระดับ',watchLevel:e.watchLevel??e.level??'',country:e.country||e.hostName||'',gender:e.gender||'',matches:0,scheduled:0,live:0,completed:0,other:0,priced:0,partial:0,missing:0,priceUnknown:0,fixtures:[]};groups.set(key,g)}
  g.matches++;const type=tennisMatchType(r);g.types??={};g.types[type]=(g.types[type]||0)+1;tournamentAddKickoff(g,r);g.fixtures.push({id:r.id,a:r.a?.name||'',b:r.b?.name||'',status:r.status});g[tournamentPriceState(r,true,!!r.supplemental)]++;if(r.status==='completed')g.completed++;else if(r.status==='scheduled'||r.status==='live')g[r.status]++;else g.other++;
 }
 return [...groups.values()].sort((a,b)=>levelPosition(b.level)-levelPosition(a.level)||dailyNumericCollator.compare(a.title,b.title)||String(a.key).localeCompare(String(b.key)));
}
function tournamentDescribe(g){return {...g,typeLabel:tennisTypeText(g),countryLabel:country(g.country),genderLabel:({men:'ชาย',women:'หญิง',mixed:'ผสม'})[g.gender],category:[levelLabel(g.level),({men:'ชาย',women:'หญิง',mixed:'ผสม'})[g.gender]].filter(Boolean).join(' · ')}}
function tournamentListHTML(groups,selected,allGroups=groups){return tournamentTableHTML(groups,selected,tournamentDescribe,g=>g.key,allGroups)}
let pendingDailyLevel='';
function eventOptions(){
 addLevelOptions($('daily-level'),lastRows.map(r=>r.event.level));
 if(pendingDailyLevel&&[...$('daily-level').options].some(o=>o.value===pendingDailyLevel)){
  $('daily-level').value=pendingDailyLevel;pendingDailyLevel='';
 }
 const groups=tournamentGroups(lastRows),keys=new Set(groups.map(g=>g.key));
 if(selectedEvents)selectedEvents=new Set([...selectedEvents].filter(url=>keys.has(url)));
 const host=$('event-list');host.innerHTML=tournamentListHTML(groups,selectedEvents);bindTournamentSearch(host,groups,tournamentDescribe,next=>{selectedEvents=next.size===groups.length?null:next;$('event-summary').textContent='· เลือก '+next.size+' จาก '+groups.length+' รายการ · '+lastRows.length+' แมตช์';drawDaily()},()=>{for(const id of ['gender','level','discipline','status','surface','search']){const el=$('daily-'+id);if(el)el.value=''}drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'})},'tennis',value('daily-date'),(g,status)=>{for(const id of ['gender','level','discipline','surface','search'])$('daily-'+id).value='';$('daily-status').value=status;selectedEvents=new Set([g.key]);eventOptions();drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'})});
 const details=host.closest('details');if(details&&!details.dataset.dailyListReady){details.open=true;details.dataset.dailyListReady='yes'}
 host.style.display='block';host.style.maxHeight='420px';host.style.overflow='auto';
 host.querySelectorAll('[data-view-tournament],[data-open-tournament]').forEach(b=>b.onclick=()=>{
  const g=groups[Number(b.dataset.viewTournament??b.dataset.openTournament)];if(!g)return;
  for(const id of ['gender','level','discipline','status','surface','search']){const el=$('daily-'+id);if(el)el.value=''}
  selectedEvents=new Set([g.key]);eventOptions();drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'});
 });
 $('event-summary').textContent=groups.length?'· เลือก '+(selectedEvents?selectedEvents.size:groups.length)+' จาก '+groups.length+' รายการ · '+lastRows.length+' แมตช์':'· ไม่มีรายการ';
}
function sync(){const overview=$('daily-overview-link');if(overview)overview.href='daily-overview.html?'+new URLSearchParams({date:value('daily-date')});const url=new URL(location.href);url.searchParams.set('day',value('daily-date'));for(const key of ['gender','level','discipline','status','surface','sort']){const v=value('daily-'+key);if(v)url.searchParams.set('daily_'+key,v);else url.searchParams.delete('daily_'+key)}const search=value('daily-search');if(search)url.searchParams.set('daily_q',search);else url.searchParams.delete('daily_q');url.searchParams.delete('daily_event');if(selectedEvents){for(const id of selectedEvents)url.searchParams.append('daily_event',id);if(!selectedEvents.size)url.searchParams.set('daily_event','')}history.replaceState(null,'',url)}
let dailyMonth='';
function drawDateCalendar(){
 const host=$('daily-date-calendar');if(!host)return;
 const selected=value('daily-date')||TODAY;dailyMonth=dailyMonth||selected.slice(0,7);
 const [y,m]=dailyMonth.split('-').map(Number),first=new Date(Date.UTC(y,m-1,1)),days=new Date(Date.UTC(y,m,0)).getUTCDate();
 let cells='';for(let i=0;i<(first.getUTCDay()+6)%7;i++)cells+='<td></td>';
 for(let d=1;d<=days;d++){const date=dailyMonth+'-'+String(d).padStart(2,'0'),available=Object.prototype.hasOwnProperty.call(index.dates,date)||!!index.tennisProfiles?.liveDays?.[date]||!!index.tennisProfiles?.sources?.[date];cells+='<td><button type="button" data-date="'+date+'" aria-label="เลือกวันที่ '+date+'" '+(date===selected?'aria-current="date"':'')+'><b>'+d+'</b><small>'+(available?'มีข้อมูล':'ยังไม่มีข้อมูล')+'</small></button></td>'}
 const parts=cells.match(/<td[\s\S]*?<\/td>/g)||[];while(parts.length%7)parts.push('<td></td>');
 host.innerHTML='<div class="date-calendar-nav"><button type="button" data-month="-1" aria-label="เดือนก่อน">เดือนก่อน</button><strong>'+new Date(Date.UTC(y,m-1,15)).toLocaleDateString('th-TH',{month:'long',year:'numeric',timeZone:'Asia/Bangkok'})+'</strong><button type="button" data-month="1" aria-label="เดือนถัดไป">เดือนถัดไป</button></div><table class="date-calendar"><caption>เลือกวันเพื่อดูรายการแข่งขัน · มีข้อมูลหมายถึงมี snapshot ที่เก็บไว้</caption><thead><tr>'+['จ.','อ.','พ.','พฤ.','ศ.','ส.','อา.'].map(x=>'<th scope="col">'+x+'</th>').join('')+'</tr></thead><tbody>'+Array.from({length:parts.length/7},(_,i)=>'<tr>'+parts.slice(i*7,i*7+7).join('')+'</tr>').join('')+'</tbody></table>';
 host.querySelectorAll('[data-date]').forEach(b=>b.onclick=()=>selectDailyDate(b.dataset.date));
 host.querySelectorAll('[data-month]').forEach(b=>b.onclick=()=>{dailyMonth=new Date(Date.UTC(y,m-1+Number(b.dataset.month),15)).toISOString().slice(0,7);drawDateCalendar()});
}
let lastLoadedDailyDate=null,retryDailyPrimary=false;
async function renderDaily(){TODAY=bangkokDay();dailyMonth=(value('daily-date')||TODAY).slice(0,7);if(index)drawDateCalendar();const seq=++renderSeq;if(eventDate!==value('daily-date')){pendingDailyLevel='';selectedEvents=null;resetTournamentSearch($('event-list'));eventDate=value('daily-date')}const sameDate=lastLoadedDailyDate===value('daily-date');$('daily-results').dataset.dailyLoadComplete='false';if(!sameDate){dailyMonitor($('daily-counts'),null,{});lastRows=[];dailyRenderedRows=null;lastLoadedDailyDate=null;const live=$('daily-live-source-summary');if(live)live.replaceChildren();$('tennis-provider-evidence')?.remove();$('tennis-source-health')?.remove();$('daily-level-summary')?.remove();$('event-list').replaceChildren();bindTournamentSearch($('event-list'),[],g=>g,()=>{});$('event-summary').textContent='';$('daily-results').textContent='กำลังโหลดการแข่งขัน…'}sync();try{await ensure();if(seq!==renderSeq)return;const date=value('daily-date');const hasPrimary=!!index.dates[date];const requests=dailyInputRequests(date,hasPrimary);
 await progressivelyLoadDaily(requests,hasPrimary,async (data,overlay,complete)=>{
  const raw=dailySupplementRows(overlay,date);
  const extra=complete?bindTennisWinnerPrices(await loadSupplementEnrichment(raw,date).catch(()=>raw)):raw;
  if(seq!==renderSeq||value('daily-date')!==date)return;
  retryDailyPrimary=!!data.unavailable;
  if((!hasPrimary||data.unavailable)&&!extra.length){$('daily-results').dataset.dailyLoadComplete='true';if(sameDate){$('daily-range').textContent='ไม่พบชุดข้อมูลรอบใหม่ · แสดงข้อมูลเดิมของ '+date;return}lastRows=[];eventOptions();dailyMonitor($('daily-counts'),[],{date,priceSupported:true});$('daily-counts').textContent='ยังไม่มีข้อมูลวันที่นี้ในชุดที่ดึงได้';$('daily-results').innerHTML='<p class="empty-state">ยังไม่มีข้อมูลวันที่ '+esc(date)+' ในชุดที่เข้าถึงได้ ไม่ได้หมายความว่าวันนี้ไม่มีการแข่งขัน หากเป็นวันล่วงหน้า อาจยังไม่ประกาศคู่แข่งขัน</p>';return}
  // On an existing same-date refresh, retain the full previous board until the new batch is complete.
  if(!complete&&(sameDate||selectedEvents||pendingDailyLevel))return;
  // Avoid an unnecessary second redraw when the supplemental source adds no rows.
  if(complete&&hasPrimary&&data.matches.length&&!extra.length&&!sameDate&&lastLoadedDailyDate===date){
   $('daily-results').dataset.dailyLoadComplete='true';$('daily-overlay-loading')?.remove();return;
  }
  lastRows=mergeArchiveReceipts(data.matches.map(r=>({...unpack(r,date,data),asOf:data.asOf,updatedAt:data.updatedAt})),extra);
  lastLoadedDailyDate=date;eventOptions();if(complete)pendingDailyLevel='';$('daily-results').dataset.dailyLoadComplete=String(complete);drawDaily();
  providerEvidencePanel(date,data,seq);dailySourceHealthPanel(date,data,seq);
 },()=>seq===renderSeq&&value('daily-date')===date);
}catch{if(seq===renderSeq){$('daily-results').dataset.dailyLoadComplete='true';$('daily-overlay-loading')?.remove();if(sameDate){$('daily-range').textContent='ตรวจข้อมูลรอบใหม่ไม่สำเร็จ · แสดงข้อมูลเดิมของ '+value('daily-date');return}dailyMonitor($('daily-counts'),[],{date:value('daily-date'),priceSupported:true});$('daily-results').innerHTML='<p>โหลดข้อมูลไม่สำเร็จ</p><button id="daily-retry">ลองอีกครั้ง</button>';$('daily-retry').onclick=renderDaily}}}
function sortDaily(rows,order){
 const name=(a,b)=>dailyNumericCollator.compare(a.event.title,b.event.title)||a.event.url.localeCompare(b.event.url);
 const time=(a,b)=>(a.time||'99:99').localeCompare(b.time||'99:99');
 return rows.slice().sort((a,b)=>{
  const result=order==='time'?time(a,b)||name(a,b):order==='tournament'?name(a,b)||time(a,b):levelPosition(b.event.level)-levelPosition(a.event.level)||name(a,b)||time(a,b);
  return result||String(a.id).localeCompare(String(b.id));
 });
}
function tennisLevelFamily(level){
 if(/^ATP Challenger/.test(level))return 'ATP Challenger';
 if(/^ATP(?: |$)/.test(level))return 'ATP';
 if(/^WTA(?: |$)/.test(level))return 'WTA';
 if(/^ITF M\d+/.test(level))return 'ITF ชาย';
 if(/^ITF W\d+/.test(level))return 'ITF หญิง';
 if(/^ITF/.test(level))return 'ITF ยังไม่ระบุระดับย่อย';
 if(/^Junior/.test(level))return 'ITF Junior';
 if(/^(unconfirmed|ยังไม่ยืนยันระดับ|ไม่ระบุระดับ)$/.test(level))return 'ยังไม่ยืนยันระดับ';
 return level;
}
function tennisLevelGroups(levels){
 const order=['Grand Slam','ATP','ATP Challenger','WTA','ITF ชาย','ITF หญิง','ITF ยังไม่ระบุระดับย่อย','ITF Junior','UTR Series','Team competition','Olympics','College','Wheelchair','Exhibition','ยังไม่ยืนยันระดับ'];
 const groups=new Map();for(const v of new Set(levels)){const f=tennisLevelFamily(v);if(!groups.has(f))groups.set(f,[]);groups.get(f).push(v)}
 const pos=f=>order.includes(f)?order.indexOf(f):order.length;
 return [...groups].sort((a,b)=>pos(a[0])-pos(b[0])||a[0].localeCompare(b[0])).map(([f,vs])=>[f,vs.sort((a,b)=>levelPosition(b)-levelPosition(a)||a.localeCompare(b))]);
}
function dailyLevelTournamentKey(e){return e.groupKey||e.url||JSON.stringify([e.title||'',e.gender||''])}
function dailyLevelSummary(rows){
 const groups=new Map();
 for(const r of rows){const level=r.event.level||'ไม่ระบุระดับ';const g=groups.get(level)||{matches:0,priced:0,tournamentKeys:new Set(),tournaments:0};g.matches++;g.tournamentKeys.add(dailyLevelTournamentKey(r.event));g.tournaments=g.tournamentKeys.size;if(Array.isArray(r.prices)&&r.prices.length===2&&r.prices.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1))g.priced++;groups.set(level,g)}
 return [...groups].sort((a,b)=>levelPosition(b[0])-levelPosition(a[0])||a[0].localeCompare(b[0]));
}
function tennisGroupCoverageComparison(rows,scope='canonical',granularity='family'){
 const ids=new Map();
 for(const r of rows){
  if(typeof r.id!=='string'||(scope==='supplemental'?!(r.supplemental===true&&r.id.startsWith('mo-tennis-')):r.supplemental||!/^te-\d+$/.test(r.id)))continue;
  if(!ids.has(r.id))ids.set(r.id,[]);
  ids.get(r.id).push(r);
 }
 const groups=new Map();let conflicts=0;
 const pair=r=>Array.isArray(r.prices)&&r.prices.length===2?r.prices.map(v=>typeof v==='number'&&Number.isFinite(v)&&v>1?v:null):[null,null];
 const signature=r=>JSON.stringify([r.event?.level||'ไม่ระบุระดับ',r.event?.groupKey||r.event?.url||'',r.a?.url||r.a?.name||'',r.b?.url||r.b?.name||'',pair(r)]);
 for(const items of ids.values()){
  if(new Set(items.map(signature)).size!==1){conflicts++;continue}
  const r=items[0],level=r.event?.level||'ไม่ระบุระดับ',key=granularity==='level'?level:tennisLevelFamily(level);
  const g=groups.get(key)||{key,matches:0,priced:0,partial:0,noPrice:0,missingA:0,missingB:0};g.matches++;
  const [a,b]=pair(r);if(a===null)g.missingA++;if(b===null)g.missingB++;
  const n=[a,b].filter(v=>v!==null).length;
  g[n===2?'priced':n===1?'partial':'noPrice']++;
  groups.set(key,g);
 }
 const complete=g=>({...g,coverage:g.matches?100*g.priced/g.matches:null,coverageA:g.matches?100*(g.matches-g.missingA)/g.matches:null,coverageB:g.matches?100*(g.matches-g.missingB)/g.matches:null,missingValues:g.missingA+g.missingB,gap:Math.max(0,Math.ceil(g.matches*0.9)-g.priced)});
 const result=[...groups.values()].map(complete).sort((a,b)=>b.gap-a.gap||b.matches-a.matches||a.key.localeCompare(b.key,'th',{numeric:true}));
 const total=complete(result.reduce((a,g)=>{for(const k of ['matches','priced','partial','noPrice','missingA','missingB'])a[k]+=g[k];return a},{key:'ทั้งหมด',matches:0,priced:0,partial:0,noPrice:0,missingA:0,missingB:0}));
 return {scope,granularity,rows:result,total,conflicts,distinctIds:ids.size,groupGap:result.reduce((n,r)=>n+r.gap,0)};
}
function tennisGroupCoverageHTML(rows,scope='canonical',granularity='family'){
 const model=tennisGroupCoverageComparison(rows,scope,granularity);
 const pct=n=>n===null?'—':n.toFixed(2)+'%';
 const cell=g=>'<td>'+g.matches+'</td><td>'+g.priced+'</td><td>'+g.partial+'</td><td>'+g.noPrice+'</td><td>'+(g.coverage===null?'—':g.coverage.toFixed(2)+'%<br><progress aria-label="Coverage" value="'+g.coverage+'" max="100"></progress>')+'</td><td>'+g.gap+'</td><td>'+g.missingA+' / '+pct(g.coverageA)+'</td><td>'+g.missingB+' / '+pct(g.coverageB)+'</td><td>'+g.missingValues+'</td>';
 return '<p>Match ID '+model.distinctIds+' · ตัด ID ขัดแย้ง '+model.conflicts+' · ขาด A/B ถึง 90% รวม '+model.total.gap+' แมตช์ · ผลรวมช่องว่างของแต่ละกลุ่ม '+model.groupGap+' · จำนวนค่าราคาที่ขาดทั้งหมด '+model.total.missingValues+'</p><small>เรียงตามจำนวนคู่ราคาที่ขาดถึง 90% · คำนวณจาก ID ที่ไม่ขัดแย้งในชุดที่โหลดได้ ไม่ใช่จำนวนการแข่งขันทั่วโลก · แยก TennisExplorer กับ MoviOdds เสริม ไม่รวมตัวหารข้ามแหล่ง · ไม่ใช้ตัวกรองตารางรายวัน · ขาด A/B แต่ละฝั่งรวมแมตช์ที่ขาดทั้งสองฝั่งด้วย · Coverage รายฝั่งใช้ตัวหารเดียวกับ Coverage คู่</small><div class="scroll"><table data-tennis-group-comparison aria-label="เปรียบเทียบ Coverage กลุ่มการแข่งขัน"><thead><tr><th>กลุ่ม</th><th>แมตช์</th><th>A/B ครบ</th><th>ขาด 1 ฝั่ง</th><th>ขาด 2 ฝั่ง</th><th>Coverage</th><th>ขาดถึง 90%</th><th>ขาด A / Coverage A</th><th>ขาด B / Coverage B</th><th>ค่าราคาที่ขาด</th></tr></thead><tbody>'+model.rows.map(g=>'<tr><th>'+esc(g.key)+'</th>'+cell(g)+'</tr>').join('')+'</tbody><tfoot><tr><th>รวม</th>'+cell(model.total)+'</tr></tfoot></table></div>';
}
function tennisGroupCoverageControl(rows,scope,granularity){
 return '<details data-group-comparison><summary>เปรียบเทียบ Coverage ระหว่างกลุ่มการแข่งขัน</summary><label>แหล่งข้อมูล <select data-group-source><option value="canonical"'+(scope==='canonical'?' selected':'')+'>TennisExplorer</option><option value="supplemental"'+(scope==='supplemental'?' selected':'')+'>MoviOdds เสริม</option></select></label> <label>ระดับ <select data-group-granularity><option value="family"'+(granularity==='family'?' selected':'')+'>กลุ่มหลัก</option><option value="level"'+(granularity==='level'?' selected':'')+'>ระดับย่อย</option></select></label><div data-group-comparison-result>'+tennisGroupCoverageHTML(rows,scope,granularity)+'</div></details>';
}
function levelTournamentDetails(rows,level){
 const groups=new Map();
 for(const r of rows){
  const e=r.event||{};if((e.level||'ไม่ระบุระดับ')!==level)continue;
  const key=e.groupKey||e.url||'',groupKey=dailyLevelTournamentKey(e);
  let g=groups.get(groupKey);
  if(!g){g={key,title:e.title||'ยังไม่ระบุรายการ',country:e.country||e.hostName||'',matches:0,priced:0,partial:0,noPrice:0,prizes:new Map(),prizeSources:new Map(),surfaces:new Map(),surfacePrices:new Map(),surfaceSources:new Map(),venues:new Set(),venueCounts:new Map(),missingVenue:0,missingSurface:0,missingPrize:0,types:{},firstTime:null,lastTime:null,timedMatches:0,timeEligible:0};groups.set(groupKey,g)}
  g.matches++;
  const type=tennisMatchType(r);g.types[type]=(g.types[type]||0)+1;tournamentAddKickoff(g,r);
  const validPrices=Array.isArray(r.prices)&&r.prices.length===2?r.prices.filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>1).length:0;
  if(validPrices===2)g.priced++;else if(validPrices===1)g.partial++;else g.noPrice++;
  const validPrize=(p,c)=>typeof p==='number'&&Number.isFinite(p)&&p>0&&/^(USD|EUR|GBP|AUD|CAD|CHF|JPY|CNY)$/.test(c||'');
  const retained=typeof mensTournamentPrizes!=='undefined'?mensTournamentPrizes[(e.url||'').split('?')[0]]:null;
  const prize=validPrize(e.prize,e.currency)?[e.prize,e.currency]:retained&&validPrize(retained[0],retained[1])?[retained[0],retained[1]]:null;
  if(prize){
   const id=JSON.stringify(prize),source=validPrize(e.prize,e.currency)?e.prizeSource||e.metadataSource:retained?.[2];
   g.prizes.set(id,prize);
   if(typeof source==='string'&&/^https:\/\//i.test(source)){if(!g.prizeSources.has(id))g.prizeSources.set(id,new Set());g.prizeSources.get(id).add(source)}
  }else g.missingPrize++;
  const surface=e.surface==='HARD'&&e.venue==='I'&&!e.surfaceSource?null:e.surface;
  const surfaceKey=Object.prototype.hasOwnProperty.call(surfaceNames,surface)?surface:'UNKNOWN';
  if(!g.surfacePrices.has(surfaceKey))g.surfacePrices.set(surfaceKey,{matches:0,priced:0,partial:0,noPrice:0});
  const sp=g.surfacePrices.get(surfaceKey);sp.matches++;sp[validPrices===2?'priced':validPrices===1?'partial':'noPrice']++;
  if(surfaceKey!=='UNKNOWN'){
   g.surfaces.set(surface,(g.surfaces.get(surface)||0)+1);
   if(typeof e.surfaceSource==='string'&&/^https:\/\//i.test(e.surfaceSource)){if(!g.surfaceSources.has(surface))g.surfaceSources.set(surface,new Set());g.surfaceSources.get(surface).add(e.surfaceSource)}
  }else g.missingSurface++;
  if(e.venue==='I'||e.venue==='O'){g.venues.add(e.venue);g.venueCounts.set(e.venue,(g.venueCounts.get(e.venue)||0)+1)}else g.missingVenue++;
 }
 return [...groups.values()].sort((a,b)=>dailyNumericCollator.compare(a.title,b.title)||String(a.key).localeCompare(String(b.key)));
}
function levelTournamentSurfaceGroups(groups,surface){
 if(!surface)return groups;
 if(surface==='UNKNOWN')return groups.filter(g=>g.missingSurface>0);
 return groups.filter(g=>g.surfaces.has(surface));
}
function levelTournamentPrizeSort(groups,order){
 // Thai local kickoff times; missing time stays last in either direction.
 if(['start-asc','start-desc','end-asc','end-desc'].includes(order)){
  const field=order.startsWith('start')?'firstTime':'lastTime',dir=order.endsWith('desc')?-1:1;
  return [...groups].sort((a,b)=>Number(!a[field])-Number(!b[field])||(a[field]&&b[field]?dir*a[field].localeCompare(b[field]):0)||dailyNumericCollator.compare(a.title,b.title)||String(a.key).localeCompare(String(b.key)));
 }
 if(!['prize-desc','prize-asc'].includes(order))return groups;
 const prize=g=>g.prizes.size===1?[...g.prizes.values()][0]:null;
 return [...groups].sort((a,b)=>{
  const x=prize(a),y=prize(b);
  if(!x||!y)return Number(!x)-Number(!y)||a.title.localeCompare(b.title,'th');
  return x[1].localeCompare(y[1])||(order==='prize-desc'?y[0]-x[0]:x[0]-y[0])||a.title.localeCompare(b.title,'th');
 });
}
function levelTournamentCountryKey(value){
 const raw=String(value||'').trim();
 if(!raw||['unknown','unconfirmed','n/a','none','-','—'].includes(raw.toLowerCase()))return '';
 return ioc[raw]||(/^[A-Za-z]{2}$/.test(raw)?raw.toUpperCase():dailyCountryMap().get(raw.toLowerCase()))||raw.toLowerCase();
}
function levelTournamentCountryGroups(groups,selected){
 if(!selected)return groups;
 return groups.filter(g=>selected==='UNKNOWN'?!levelTournamentCountryKey(g.country):levelTournamentCountryKey(g.country)===selected);
}
function levelTournamentSelection(selected,visibleKeys,action){
 const next=new Set(selected||[]);
 if(action==='clear')return new Set();
 for(const key of visibleKeys){if(!key)continue;if(action==='remove')next.delete(key);else if(action==='add')next.add(key)}
 return next;
}
const levelTournamentDrafts=new Map();
let levelTournamentDraftDate=null;
function levelTournamentCoverage(groups,target=90){
 const matches=groups.reduce((n,g)=>n+g.matches,0),priced=groups.reduce((n,g)=>n+g.priced,0),partial=groups.reduce((n,g)=>n+g.partial,0),noPrice=groups.reduce((n,g)=>n+g.noPrice,0);
 const required=n=>Math.ceil(n*target/100);
 return {matches,priced,partial,noPrice,coverage:matches?100*priced/matches:null,gap:Math.max(0,required(matches)-priced),perTournamentGap:groups.reduce((n,g)=>n+Math.max(0,required(g.matches)-g.priced),0),atTarget:groups.filter(g=>g.matches>0&&g.priced>=required(g.matches)).length,target};
}
function levelTournamentDashboard(groups){
 const price=levelTournamentCoverage(groups),sum=fn=>groups.reduce((n,g)=>n+fn(g),0);
 return {tournaments:groups.length,...price,
  countryMatches:sum(g=>levelTournamentCountryKey(g.country)?g.matches:0),
  surfaceMatches:sum(g=>g.matches-g.missingSurface),
  prizeMatches:sum(g=>g.prizes.size===1?g.matches-g.missingPrize:0),
  prizeConflictTournaments:groups.filter(g=>g.prizes.size>1).length,
  prizeUnknownTournaments:groups.filter(g=>!g.prizes.size).length,
  venueMatches:sum(g=>g.matches-g.missingVenue),
  formatMatches:sum(g=>g.matches-(g.types.unknown||0)),
  timedMatches:sum(g=>g.timedMatches),timeEligible:sum(g=>g.timeEligible)};
}
function levelTournamentDashboardHTML(groups){
 const d=levelTournamentDashboard(groups);
 const metrics=[['ราคา A/B',d.priced,d.matches],['ประเทศ (ตามกลุ่ม)',d.countryMatches,d.matches],['พื้นสนาม',d.surfaceMatches,d.matches],['เงินรางวัล (ยอดเดียว)',d.prizeMatches,d.matches],['Indoor / Outdoor',d.venueMatches,d.matches],['ประเภทการแข่งขัน',d.formatMatches,d.matches],['เวลาเริ่มแข่ง',d.timedMatches,d.timeEligible]];
 const pct=(n,total)=>total?(100*n/total).toFixed(2)+'%':'—';
 return '<section aria-label="Tournament Dashboard" data-level-dashboard style="border:1px solid #dbe3dd;padding:10px;margin:8px 0"><strong>Tournament Dashboard · ผลการกรอง</strong><p>'+d.tournaments+' ทัวร์นาเมนต์ · '+d.matches+' แมตช์ · เงินรางวัลขัดแย้ง '+d.prizeConflictTournaments+' รายการ · ยังไม่พบยอด '+d.prizeUnknownTournaments+' รายการ</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">'+metrics.map(([label,n,total])=>'<div style="padding:6px;border:1px solid #dbe3dd"><strong>'+esc(label)+'</strong><br><strong>'+pct(n,total)+'</strong> <small>'+n+'/'+total+'</small>'+(total?'<br><progress aria-label="'+esc(label)+'" value="'+n+'" max="'+total+'" style="width:100%"></progress>':'')+'</div>').join('')+'</div><small>สัดส่วนข้อมูลที่พบในชุดที่โหลด ไม่ใช่ความครอบคลุมทั่วโลกหรือการยืนยันจากต้นทางทั้งหมด · เงินรางวัลที่ขัดแย้งไม่นับว่าครบ · เวลาไม่นับคู่ยกเลิก/เลื่อน/ยุติ/walkover</small></section>';
}
function levelTournamentQualityRows(groups){
 const fields=[['price','ราคา A/B','priced','matches'],['country','ประเทศ (ตามกลุ่ม)','countryMatches','matches'],['surface','พื้นสนาม','surfaceMatches','matches'],['prize','เงินรางวัลยอดเดียว','prizeMatches','matches'],['venue','Indoor / Outdoor','venueMatches','matches'],['format','ประเภทการแข่งขัน','formatMatches','matches'],['time','เวลาเริ่มแข่ง','timedMatches','timeEligible']];
 return groups.map(g=>{
  const d=levelTournamentDashboard([g]),metrics=fields.map(([key,label,n,total])=>({key,label,known:d[n],eligible:d[total],missing:d[total]-d[n],pct:d[total]?100*d[n]/d[total]:null}));
  const known=metrics.reduce((n,m)=>n+m.known,0),eligible=metrics.reduce((n,m)=>n+m.eligible,0);
  return {key:g.key,title:g.title,matches:d.matches,gap:d.gap,metrics,known,eligible,missing:eligible-known,pct:eligible?100*known/eligible:null,prizeConflict:d.prizeConflictTournaments>0};
 }).sort((a,b)=>b.missing-a.missing||b.gap-a.gap||dailyNumericCollator.compare(a.title,b.title));
}
function levelTournamentQualityHTML(groups){
 const rows=levelTournamentQualityRows(groups),pct=v=>v===null?'—':v.toFixed(2)+'%';
 const cell=m=>'<td>'+pct(m.pct)+'<small>'+m.known+'/'+m.eligible+'</small></td>';
 return '<details data-level-quality><summary>เปรียบเทียบคุณภาพข้อมูลทัวร์นาเมนต์ · '+rows.length+' รายการ</summary><small>เรียงตามจำนวนช่องที่ขาดมากที่สุด · คะแนนรวม = ช่องที่พบ / ช่องที่เข้าเกณฑ์ทั้ง 7 ตัวชี้วัด ไม่ใช่ความถูกต้องจากต้นทาง · ไม่เฉลี่ยเปอร์เซ็นต์รายทัวร์นาเมนต์ · ตัวหารเวลาอาจต่างจากจำนวนแมตช์</small><div class="scroll"><table aria-label="เปรียบเทียบคุณภาพข้อมูล"><thead><tr><th>ทัวร์นาเมนต์</th><th>แมตช์</th><th>A/B</th><th>ประเทศ</th><th>พื้นสนาม</th><th>เงินรางวัล</th><th>Indoor / Outdoor</th><th>ประเภท</th><th>เวลา</th><th>คะแนนรวม</th><th>ช่องที่ขาด</th><th>ขาด A/B ถึง 90%</th></tr></thead><tbody>'+rows.map(r=>'<tr><th scope="row">'+esc(r.title)+(r.prizeConflict?'<small>เงินรางวัลขัดแย้ง</small>':'')+'</th><td>'+r.matches+'</td>'+r.metrics.map(cell).join('')+'<td>'+pct(r.pct)+'<small>'+r.known+'/'+r.eligible+'</small></td><td>'+r.missing+'</td><td>'+r.gap+'</td></tr>').join('')+'</tbody></table></div></details>';
}
function levelTournamentGapDashboard(groups){
 const quality=levelTournamentQualityRows(groups),fields=new Map();
 for(const r of quality)for(const m of r.metrics){
  if(!fields.has(m.key))fields.set(m.key,{key:m.key,label:m.label,known:0,eligible:0,missing:0,affected:0});
  const f=fields.get(m.key);f.known+=m.known;f.eligible+=m.eligible;f.missing+=m.missing;f.affected+=Number(m.missing>0);
 }
 const rows=[...fields.values()].map(f=>({...f,pct:f.eligible?100*f.known/f.eligible:null})).sort((a,b)=>b.missing-a.missing||a.key.localeCompare(b.key));
 return {fields:rows,affectedTournaments:quality.filter(r=>r.missing>0).length,missingCells:rows.reduce((n,r)=>n+r.missing,0),tournaments:groups.length,price:levelTournamentCoverage(groups)};
}
function levelTournamentGapDashboardHTML(groups){
 const d=levelTournamentGapDashboard(groups);
 return '<section data-level-gap-dashboard aria-label="Dashboard ข้อมูลที่ขาด"><strong>Dashboard ข้อมูลที่ขาด · ผลการกรอง</strong><p>ทัวร์นาเมนต์ที่มีช่องข้อมูลขาด '+d.affectedTournaments+'/'+d.tournaments+' · ช่องที่ขาดรวม '+d.missingCells+' · คู่ที่ขาด A/B เพื่อให้ทุกรายการถึง 90% '+d.price.perTournamentGap+'</p><small>จัดลำดับตามจำนวนช่องที่ขาด ไม่ใช่จำนวนแมตช์ที่ไม่ซ้ำ · ตัวชี้วัด 7 รายการเดียวกับตารางคุณภาพ · ไม่สั่งดึงข้อมูลอัตโนมัติ</small><div class="scroll"><table aria-label="ช่องข้อมูลที่ขาดแยกตามตัวชี้วัด"><thead><tr><th>ตัวชี้วัด</th><th>เข้าเกณฑ์</th><th>พบข้อมูล</th><th>ขาด</th><th>ทัวร์นาเมนต์ที่ได้รับผลกระทบ</th><th>Coverage</th></tr></thead><tbody>'+d.fields.map(r=>'<tr><th scope="row">'+esc(r.label)+'</th><td>'+r.eligible+'</td><td>'+r.known+'</td><td>'+r.missing+'</td><td>'+r.affected+'</td><td>'+(r.pct===null?'—':r.pct.toFixed(2)+'%')+(r.eligible?'<br><progress aria-label="'+esc(r.label)+'" value="'+r.known+'" max="'+r.eligible+'" style="width:100%"></progress>':'')+'</td></tr>').join('')+'</tbody></table></div></section>';
}
function levelTournamentPrizeBands(groups){
 const buckets=new Map();
 const limits=[15000,25000,50000,100000,250000,1000000];
 for(const g of groups){
  let currency='',band=-1,label='ยังไม่พบยอดเงินรางวัล';
  if(g.prizes.size>1){band=-2;label='เงินรางวัลขัดแย้ง'}
  else if(g.prizes.size===1){
   const [amount,c]=[...g.prizes.values()][0];currency=c;
   band=limits.findIndex(n=>amount<=n);if(band<0)band=limits.length;
   const fmt=n=>n.toLocaleString('en-US');
   label=band===0?'≤ '+fmt(limits[0]):band===limits.length?'> '+fmt(limits[band-1]):'> '+fmt(limits[band-1])+' – ≤ '+fmt(limits[band]);
  }
  const key=JSON.stringify([currency,band]);
  if(!buckets.has(key))buckets.set(key,{currency,band,label,items:[]});
  buckets.get(key).items.push(g);
 }
 return [...buckets.values()].sort((a,b)=>Number(!a.currency)-Number(!b.currency)||a.currency.localeCompare(b.currency)||a.band-b.band).map(({items,...b})=>({...b,tournaments:items.length,...levelTournamentCoverage(items)}));
}
function levelTournamentPrizeBandsHTML(groups){
 const rows=levelTournamentPrizeBands(groups),d=levelTournamentCoverage(groups);
 const cells=r=>'<td>'+r.tournaments+'</td><td>'+r.matches+'</td><td>'+r.priced+'</td><td>'+r.partial+'</td><td>'+r.noPrice+'</td><td>'+(r.coverage===null?'—':r.coverage.toFixed(2)+'%')+'</td><td>'+r.gap+'</td>';
 return '<details data-level-prize-bands><summary>สถิติแยกตามช่วงเงินรางวัล · '+rows.length+' กลุ่ม</summary><small>ช่วงตัวเลขใช้สกุลเงินต้นทางแยกกัน ไม่ใช่มูลค่าเทียบเท่ากัน · นับแต่ละทัวร์นาเมนต์ครั้งเดียว · ไม่ประมาณยอดที่ขาดหรือขัดแย้ง · Coverage จากแมตช์ที่บันทึก</small><div class="scroll"><table aria-label="สถิติตามช่วงเงินรางวัล"><thead><tr><th>สกุลเงิน</th><th>ช่วงเงินรางวัล</th><th>ทัวร์นาเมนต์</th><th>แมตช์</th><th>A/B ครบ</th><th>ขาด 1 ฝั่ง</th><th>ไม่พบ 2 ฝั่ง</th><th>Coverage</th><th>ขาดถึง 90%</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.currency||'—')+'</td><th scope="row">'+esc(r.label)+'</th>'+cells(r)+'</tr>').join('')+'</tbody><tfoot><tr><th colspan="2">รวม (ไม่ซ้ำ)</th>'+cells({...d,tournaments:groups.length})+'</tr></tfoot></table></div></details>';
}
function levelTournamentCountryStats(groups){
 const buckets=new Map();
 for(const g of groups){
  const key=levelTournamentCountryKey(g.country)||'';
  if(!buckets.has(key))buckets.set(key,[]);
  buckets.get(key).push(g);
 }
 return [...buckets].map(([key,items])=>({key,label:key?country(items[0].country):'ยังไม่ยืนยันประเทศ',...levelTournamentDashboard(items)})).sort((a,b)=>Number(!a.key)-Number(!b.key)||b.matches-a.matches||a.label.localeCompare(b.label,'th')||a.key.localeCompare(b.key));
}
function levelTournamentCountryStatsHTML(groups){
 const stats=levelTournamentCountryStats(groups),d=levelTournamentDashboard(groups);
 const pct=v=>v===null?'—':v.toFixed(2)+'%';
 const row=x=>'<td>'+x.tournaments+'</td><td>'+x.matches+'</td><td>'+x.priced+'</td><td>'+x.partial+'</td><td>'+x.noPrice+'</td><td>'+pct(x.coverage)+'</td><td>'+x.gap+'</td><td>'+x.perTournamentGap+'</td>';
 const known=stats.filter(x=>x.key).length;
 return '<details data-level-country-stats><summary>สถิติแยกตามประเทศ · '+known+' ประเทศ'+(stats.some(x=>!x.key)?' + ไม่ยืนยันประเทศ':'')+'</summary><small>ประเทศตามกลุ่มทัวร์นาเมนต์ · ผลการกรอง · Coverage ถ่วงน้ำหนักตามจำนวนแมตช์ · ไม่ใช่ยอดทั่วโลก</small><div class="scroll"><table aria-label="สถิติทัวร์นาเมนต์ตามประเทศ"><thead><tr><th>ประเทศ</th><th>ทัวร์นาเมนต์</th><th>แมตช์</th><th>A/B ครบ</th><th>ขาด 1 ฝั่ง</th><th>ไม่พบ 2 ฝั่ง</th><th>Coverage</th><th>ขาดถึง 90% รวม</th><th>ขาดถึง 90% ทุกรายการ</th></tr></thead><tbody>'+stats.map(x=>'<tr><th scope="row">'+esc(x.label)+'</th>'+row(x)+'</tr>').join('')+'</tbody><tfoot><tr><th>รวม</th>'+row(d)+'</tr></tfoot></table></div></details>';
}
function levelTournamentSurfaceStats(groups){
 const buckets=new Map();
 for(const g of groups)for(const [key,counts] of g.surfacePrices){
  if(!buckets.has(key))buckets.set(key,{key,label:key==='UNKNOWN'?'ยังไม่ยืนยันพื้นสนาม':surfaceNames[key],tournaments:0,matches:0,priced:0,partial:0,noPrice:0});
  const b=buckets.get(key);b.tournaments++;
  for(const k of ['matches','priced','partial','noPrice'])b[k]+=counts[k];
 }
 return [...buckets.values()].map(b=>({...b,coverage:b.matches?100*b.priced/b.matches:null,gap:Math.max(0,Math.ceil(b.matches*.9)-b.priced)})).sort((a,b)=>Number(a.key==='UNKNOWN')-Number(b.key==='UNKNOWN')||b.matches-a.matches||a.key.localeCompare(b.key));
}
function levelTournamentSurfaceStatsHTML(groups){
 const stats=levelTournamentSurfaceStats(groups),d=levelTournamentCoverage(groups);
 const cells=x=>'<td>'+x.tournaments+'</td><td>'+x.matches+'</td><td>'+x.priced+'</td><td>'+x.partial+'</td><td>'+x.noPrice+'</td><td>'+(x.coverage===null?'—':x.coverage.toFixed(2)+'%')+'</td><td>'+x.gap+'</td>';
 return '<details data-level-surface-stats><summary>สถิติแยกตามประเภทคอร์ต · '+stats.length+' กลุ่มข้อมูล</summary><small>นับแมตช์ตามพื้นสนามที่บันทึกจริง · ไม่คาดเดาจาก Indoor / Outdoor · ทัวร์นาเมนต์หลายพื้นสนามอาจอยู่หลายแถว จึงไม่บวกจำนวนทัวร์นาเมนต์ข้ามแถว</small><div class="scroll"><table aria-label="สถิติทัวร์นาเมนต์ตามพื้นสนาม"><thead><tr><th>พื้นสนาม</th><th>ทัวร์นาเมนต์</th><th>แมตช์</th><th>A/B ครบ</th><th>ขาด 1 ฝั่ง</th><th>ไม่พบ 2 ฝั่ง</th><th>Coverage</th><th>ขาดถึง 90%</th></tr></thead><tbody>'+stats.map(x=>'<tr><th scope="row">'+esc(x.label)+'</th>'+cells(x)+'</tr>').join('')+'</tbody><tfoot><tr><th>รวม (ไม่ซ้ำ)</th>'+cells({...d,tournaments:groups.length})+'</tr></tfoot></table></div></details>';
}
function levelTournamentHistoryEdition(event){
 if(!event||event.eventIdentity==='unlinked_source_group'||event.catalogueName)return '';
 const url=String(event.url||'');
 const m=url.match(/^https:\/\/www\.tennisexplorer\.com\/([a-z0-9-]+)\/(20\d{2})\/(atp-men|wta-women)\/?(?:\?type=(?:single|double))?$/);
 if(!m||/\butr\b/i.test(m[1])||/^utr-/.test(m[1]))return '';
 return 'https://www.tennisexplorer.com/'+m[1]+'/'+m[2]+'/'+m[3]+'/';
}
function levelTournamentHistoryDates(end,days){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(end)||![7,30].includes(days))return [];
 const t=new Date(end+'T00:00:00Z');if(!Number.isFinite(t.getTime())||t.toISOString().slice(0,10)!==end)return [];
 return Array.from({length:days},(_,i)=>new Date(t.getTime()-(days-1-i)*86400000).toISOString().slice(0,10));
}
function levelTournamentHistorySurfaceKey(e){
 const surface=e?.surface==='HARD'&&e?.venue==='I'&&!e?.surfaceSource?null:e?.surface;
 return Object.prototype.hasOwnProperty.call(surfaceNames,surface)?surface:'UNKNOWN';
}
function levelTournamentCountryHistoryDay(date,countryKey,level,rows,state='loaded',surfaceKey=null){
 if(state!=='loaded')return {date,state,matches:null,priced:null,coverage:null,partial:null,noPrice:null,conflicts:0};
 const byId=new Map();
 for(const r of rows){
  if(r.date!==date||!r.id||r.supplemental)continue;
  if(!byId.has(r.id))byId.set(r.id,[]);
  byId.get(r.id).push(r);
 }
 let matches=0,priced=0,partial=0,noPrice=0,conflicts=0;
 const pair=r=>Array.isArray(r.prices)&&r.prices.length===2?r.prices.map(v=>typeof v==='number'&&Number.isFinite(v)&&v>1?v:null):[null,null];
 const signature=r=>JSON.stringify([r.event?.level||'ไม่ระบุระดับ',levelTournamentCountryKey(r.event?.country||r.event?.hostName),r.event?.groupKey||r.event?.url||'',r.a?.url||r.a?.name||'',r.b?.url||r.b?.name||'',r.discipline||'',pair(r),...(surfaceKey===null?[]:[levelTournamentHistorySurfaceKey(r.event)])]);
 for(const items of byId.values()){
  const relevant=items.filter(r=>(r.event?.level||'ไม่ระบุระดับ')===level&&(countryKey===null||levelTournamentCountryKey(r.event?.country||r.event?.hostName)===countryKey)&&(surfaceKey===null||levelTournamentHistorySurfaceKey(r.event)===surfaceKey));
  if(!relevant.length)continue;
  if(new Set(items.map(signature)).size!==1){conflicts++;continue}
  matches++;const n=pair(relevant[0]).filter(v=>v!==null).length;if(n===2)priced++;else if(n===1)partial++;else noPrice++;
 }
 return {date,state,matches,priced,partial,noPrice,conflicts,coverage:matches?100*priced/matches:null};
}
function levelTournamentCourtHistoryDay(date,surfaceKey,level,rows,state='loaded'){
 return levelTournamentCountryHistoryDay(date,null,level,rows,state,surfaceKey);
}
function levelTournamentLevelHistoryDay(date,level,rows,state='loaded'){
 return levelTournamentCountryHistoryDay(date,null,level,rows,state);
}
function levelTournamentHistoryDay(date,edition,rows,state='loaded'){
 if(state!=='loaded')return {date,state,matches:null,priced:null,coverage:null,partial:null,noPrice:null,conflicts:0};
 const byId=new Map();let matches=0,priced=0,partial=0,noPrice=0,conflicts=0;
 const pair=r=>Array.isArray(r.prices)&&r.prices.length===2?r.prices.map(v=>typeof v==='number'&&Number.isFinite(v)&&v>1?v:null):[null,null];
 const signature=r=>JSON.stringify([levelTournamentHistoryEdition(r.event),r.a?.url||r.a?.name||'',r.b?.url||r.b?.name||'',r.discipline||'',r.time||'',pair(r)]);
 for(const r of rows){
  if(r.date!==date||typeof r.id!=='string'||!/^te-\d+$/.test(r.id)||r.supplemental)continue;
  if(!byId.has(r.id))byId.set(r.id,[]);
  byId.get(r.id).push(r);
 }
 for(const items of byId.values()){
  if(!edition||!items.some(r=>levelTournamentHistoryEdition(r.event)===edition))continue;
  if(new Set(items.map(signature)).size!==1){conflicts++;continue}
  matches++;const n=pair(items[0]).filter(v=>v!==null).length;
  if(n===2)priced++;else if(n===1)partial++;else noPrice++;
 }
 return {date,state,matches,priced,partial,noPrice,conflicts,coverage:matches?100*priced/matches:null};
}
async function levelTournamentHistoryLoad(edition,end,days,available,load,daySummary=levelTournamentHistoryDay){
 const dates=levelTournamentHistoryDates(end,days),out=[];
 // Bounded archive reads; no provider calls. Missing and failed days are not zero.
 for(let i=0;i<dates.length;i+=3){
  const batch=await Promise.all(dates.slice(i,i+3).map(async date=>{
   if(!Object.prototype.hasOwnProperty.call(available||{},date))return daySummary(date,edition,[],'missing');
   try{const rows=await load(date);if(!Array.isArray(rows))throw Error('invalid archive');return daySummary(date,edition,rows)}
   catch{return daySummary(date,edition,[],'failed')}
  }));out.push(...batch);
 }
 return out;
}
function levelTournamentHistoryPeriods(history,period='day'){
 const groups=new Map();
 for(const d of history){
  let key=d.date;
  if(period==='month')key=d.date.slice(0,7);
  if(period==='week'){const day=new Date(d.date+'T00:00:00Z');day.setUTCDate(day.getUTCDate()-((day.getUTCDay()+6)%7));key=day.toISOString().slice(0,10)}
  if(!groups.has(key))groups.set(key,{key,days:0,loaded:0,missing:0,failed:0,matches:0,priced:0});
  const g=groups.get(key);g.days++;
  if(d.state==='loaded'){g.loaded++;g.matches+=d.matches;g.priced+=d.priced}
  else if(d.state==='missing')g.missing++;else g.failed++;
 }
 return [...groups.values()].sort((a,b)=>a.key.localeCompare(b.key)).map(g=>({...g,matches:g.loaded?g.matches:null,priced:g.loaded?g.priced:null,coverage:g.loaded&&g.matches?100*g.priced/g.matches:null}));
}
function levelTournamentHistoryChart(history,period='day'){
 const rows=levelTournamentHistoryPeriods(history,period),label=({day:'รายวัน',week:'รายสัปดาห์ (เริ่มจันทร์)',month:'รายเดือน'})[period]||'รายวัน';
 const w=Math.max(460,rows.length*72+72),h=220,left=45,right=20,top=26,bottom=170,span=w-left-right;
 const x=i=>left+span*(i+.5)/Math.max(1,rows.length),y=v=>bottom-(bottom-top)*v/100;
 const num=v=>v===null?'—':v.toFixed(2)+'%';
 let plot=[0,25,50,75,100].map(v=>'<line x1="'+left+'" y1="'+y(v)+'" x2="'+(w-right)+'" y2="'+y(v)+'" stroke="#dbe3dd"/><text x="'+(left-6)+'" y="'+(y(v)+4)+'" text-anchor="end" font-size="10">'+v+'%</text>').join('');
 plot+='<line x1="'+left+'" y1="'+y(90)+'" x2="'+(w-right)+'" y2="'+y(90)+'" stroke="#b45309" stroke-dasharray="5 3"/>';
 for(let i=1;i<rows.length;i++){const a=rows[i-1],b=rows[i];if(a.coverage!==null&&b.coverage!==null&&a.loaded===a.days&&b.loaded===b.days)plot+='<line x1="'+x(i-1)+'" y1="'+y(a.coverage)+'" x2="'+x(i)+'" y2="'+y(b.coverage)+'" stroke="#2563eb" stroke-width="2"/>'}
 rows.forEach((r,i)=>{const p=x(i),partial=r.loaded!==r.days;
  if(r.coverage!==null)plot+='<circle cx="'+p+'" cy="'+y(r.coverage)+'" r="4" fill="'+(partial?'#fff':'#2563eb')+'" stroke="#2563eb" stroke-width="2"/><text x="'+p+'" y="'+(y(r.coverage)-8)+'" text-anchor="middle" font-size="10">'+num(r.coverage)+'</text>';
  else plot+='<text x="'+p+'" y="'+(bottom-6)+'" text-anchor="middle" fill="#64748b" font-size="10">—</text>';
  plot+='<text x="'+p+'" y="187" text-anchor="middle" font-size="10">'+esc(r.key)+'</text><text x="'+p+'" y="201" text-anchor="middle" font-size="10">'+r.loaded+'/'+r.days+' วัน</text>';
 });
 return '<section data-history-chart="'+esc(period)+'"><strong>Coverage '+esc(label)+'</strong><div style="overflow-x:auto"><svg role="img" aria-label="กราฟ Coverage '+esc(label)+'" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'">'+plot+'</svg></div><small>เส้นประ = เป้าหมาย 90% · จุดกลวง = โหลดไม่ครบช่วง · — = ไม่มีตัวหาร · สัปดาห์/เดือนสรุปเฉพาะวันที่เลือก ไม่ใช่ทั้งเดือนหรือทั้งสัปดาห์เสมอ</small><div class="scroll"><table aria-label="Coverage '+esc(label)+'"><thead><tr><th>ช่วง</th><th>โหลดวัน</th><th>ขาด/ล้มเหลว</th><th>แมตช์</th><th>A/B ครบ</th><th>Coverage</th></tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.key)+'</td><td>'+r.loaded+'/'+r.days+'</td><td>'+r.missing+'/'+r.failed+'</td><td>'+(r.matches??'—')+'</td><td>'+(r.priced??'—')+'</td><td>'+num(r.coverage)+'</td></tr>').join('')+'</tbody></table></div></section>';
}
function levelTournamentPriorYearEnd(end,offset=1){
 if(!levelTournamentHistoryDates(end,7).length||![1,2,3].includes(offset))return '';
 const year=Number(end.slice(0,4))-offset,month=Number(end.slice(5,7)),day=Number(end.slice(8,10));
 const last=new Date(Date.UTC(year,month,0)).getUTCDate();
 return String(year).padStart(4,'0')+'-'+String(month).padStart(2,'0')+'-'+String(Math.min(day,last)).padStart(2,'0');
}
function levelTournamentYearSummary(history){
 const loaded=history.filter(d=>d.state==='loaded'),matches=loaded.reduce((n,d)=>n+d.matches,0),priced=loaded.reduce((n,d)=>n+d.priced,0);
 return {start:history[0]?.date||'',end:history.at(-1)?.date||'',days:history.length,loaded:loaded.length,missing:history.filter(d=>d.state==='missing').length,failed:history.filter(d=>d.state==='failed').length,matches:loaded.length?matches:null,priced:loaded.length?priced:null,coverage:matches?100*priced/matches:null,conflicts:loaded.reduce((n,d)=>n+(d.conflicts||0),0)};
}
function levelTournamentYearComparison(current,prior){
 const a=levelTournamentYearSummary(current),b=levelTournamentYearSummary(prior);
 const comparable=a.days>0&&a.days===b.days&&a.loaded===a.days&&b.loaded===b.days&&a.coverage!==null&&b.coverage!==null&&a.conflicts===0&&b.conflicts===0;
 return {current:a,prior:b,comparable,delta:comparable?a.coverage-b.coverage:null};
}
function levelTournamentYearComparisonHTML(current,prior,level){
 const d=levelTournamentYearComparison(current,prior),pct=v=>v===null?'—':v.toFixed(2)+'%',num=v=>v===null?'—':String(v);
 const cells=r=>'<td>'+esc(r.start)+' – '+esc(r.end)+'</td><td>'+r.loaded+'/'+r.days+'</td><td>'+r.missing+'/'+r.failed+'</td><td>'+num(r.matches)+'</td><td>'+num(r.priced)+'</td><td>'+pct(r.coverage)+(r.coverage===null?'':'<br><progress aria-label="Coverage" value="'+r.coverage+'" max="100"></progress>')+'</td><td>'+r.conflicts+'</td>';
 return '<section data-year-comparison><strong>เปรียบเทียบ Coverage ข้ามปี · '+esc(levelLabel(level))+'</strong><p>ผลต่าง Coverage: '+(d.delta===null?'— (ข้อมูลไม่พอสำหรับเปรียบเทียบ)':(d.delta>0?'+':'')+d.delta.toFixed(2)+' จุดเปอร์เซ็นต์')+'</p><small>เปรียบเทียบช่วงจำนวนวันเท่ากัน สิ้นสุดวัน/เดือนเดียวกันของปีก่อนที่เลือก (29 ก.พ. ปรับเป็น 28 ก.พ. เมื่อจำเป็น) ไม่ใช่ยอดทั้งปี · แสดงผลต่างเฉพาะเมื่อทั้งสองช่วงโหลดครบ มีแมตช์ และไม่มี ID ขัดแย้ง · คลัง TennisExplorer ไม่รวม MoviOdds</small><div class="scroll"><table aria-label="เปรียบเทียบ Coverage ข้ามปี"><thead><tr><th>ช่วง</th><th>วันที่</th><th>โหลดวัน</th><th>ขาด/ล้มเหลว</th><th>แมตช์</th><th>A/B ครบ</th><th>Coverage</th><th>ID ขัดแย้ง</th></tr></thead><tbody><tr><th>ปีที่เลือก</th>'+cells(d.current)+'</tr><tr><th>ปีก่อนที่เลือก</th>'+cells(d.prior)+'</tr></tbody></table></div><details><summary>กราฟช่วงปีที่เลือก</summary>'+levelTournamentHistoryChart(current,'day')+'</details><details><summary>กราฟช่วงปีก่อน</summary>'+levelTournamentHistoryChart(prior,'day')+'</details></section>';
}
function levelTournamentHistoryExportSheets(history,context={}){
 const value=v=>v===null||v===undefined?'':v,percent=v=>v===null||v===undefined?'':Number(v.toFixed(2));
 const periods=period=>[['ช่วง','จำนวนวันที่เลือก','โหลดแล้ว','ไม่มีในดัชนี','โหลดล้มเหลว','แมตช์','A/B ครบ','Coverage %'],...levelTournamentHistoryPeriods(history,period).map(r=>[r.key,r.days,r.loaded,r.missing,r.failed,value(r.matches),value(r.priced),percent(r.coverage)])];
 const daily=[['วันที่','สถานะคลัง','แมตช์','A/B ครบ','Coverage %','ขาด 1 ฝั่ง','ไม่พบ 2 ฝั่ง','ID ขัดแย้ง (ตัดออก)'],...history.map(d=>[d.date,d.state,value(d.matches),value(d.priced),percent(d.coverage),value(d.partial),value(d.noPrice),value(d.conflicts)])];
 const loaded=history.filter(d=>d.state==='loaded'),matches=loaded.reduce((n,d)=>n+d.matches,0),priced=loaded.reduce((n,d)=>n+d.priced,0);
 const summary=[['รายการ','ค่า'],['ขอบเขต',context.scope||'edition'],['ระดับ',context.level||''],['ตัวเลือก',context.selection||''],['วันที่เริ่ม',history[0]?.date||''],['วันที่สิ้นสุด',history.at(-1)?.date||''],['จำนวนวันที่เลือก',history.length],['โหลดแล้ว',loaded.length],['ไม่มีในดัชนี',history.filter(d=>d.state==='missing').length],['โหลดล้มเหลว',history.filter(d=>d.state==='failed').length],['แมตช์รายวันรวม',loaded.length?matches:''],['A/B ครบ',loaded.length?priced:''],['Coverage %',matches?percent(100*priced/matches):''],['เป้าหมาย %',90],['แหล่งข้อมูล','คลัง TennisExplorer เท่านั้น ไม่รวม MoviOdds'],['นิยาม','ถ่วงน้ำหนักตามจำนวนแมตช์ในวันที่โหลดได้; ช่องว่าง = ไม่ทราบ/ไม่มีตัวหาร ไม่ใช่ 0; แมตช์เลื่อนวันอาจนับหลายวัน'],['ช่วงสัปดาห์/เดือน','เฉพาะวันที่เลือก ไม่จำเป็นต้องครบสัปดาห์/เดือน'],['ข้อจำกัด','ข้อมูลย้อนหลัง ไม่ใช่ราคาสด; รายการขาดราคาแยกฝั่งและ ID ขัดแย้งอาจไม่มีในประวัติแบบ edition']];
 return [{name:'สรุป',rows:summary},{name:'รายวัน',rows:daily},{name:'รายสัปดาห์',rows:periods('week')},{name:'รายเดือน',rows:periods('month')}];
}
function levelTournamentHistoryRender(result,history,context){
 result.innerHTML='<div><button type="button" data-history-export="xlsx">Export Excel</button> <button type="button" data-history-export="csv">Export CSV รายวัน</button> <span data-history-export-status aria-live="polite"></span></div>'+levelTournamentHistoryHTML(history,context.scope);
 result.querySelectorAll('[data-history-export]').forEach(b=>b.onclick=()=>{
  const status=result.querySelector('[data-history-export-status]');
  try{
   const X=window.RallybookExcel;if(!X?.workbook||!X?.sheetsCSV)throw Error('ระบบ Export ยังไม่พร้อม');
   const sheets=levelTournamentHistoryExportSheets(history,context),xlsx=b.dataset.historyExport==='xlsx';
   const data=xlsx?X.workbook(sheets):X.sheetsCSV([sheets[1]]);
   const blob=new Blob([data],{type:xlsx?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
   a.href=url;a.download='rallybook-tennis-history-'+context.scope+'-'+String(context.level||'').replace(/[^A-Za-z0-9_-]+/g,'-')+'-'+(history.at(-1)?.date||'archive')+(xlsx?'.xlsx':'.csv');a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
   status.textContent='ส่งออกแล้ว';
  }catch(e){status.textContent='Export ไม่สำเร็จ: '+e.message}
 });
}
function levelTournamentHistoryHTML(history,scope='edition'){
 const loaded=history.filter(d=>d.state==='loaded'),matches=loaded.reduce((n,d)=>n+d.matches,0),priced=loaded.reduce((n,d)=>n+d.priced,0);
 const pct=(p,n)=>n?(100*p/n).toFixed(2)+'%':'—',count=n=>n===null?'—':String(n);
 return '<p>โหลด '+loaded.length+'/'+history.length+' วัน · '+matches+' รายการแมตช์รายวัน · A/B '+priced+'/'+matches+' · '+pct(priced,matches)+'</p>'+levelTournamentHistoryChart(history,'day')+levelTournamentHistoryChart(history,'week')+levelTournamentHistoryChart(history,'month')+'<small>'+(scope==='court'?'เฉพาะคลัง TennisExplorer ตามพื้นสนามระดับแมตช์และระดับการแข่งขันที่เลือก · ไม่อนุมานพื้นสนามจาก Indoor / Outdoor · ตัด ID ขัดแย้ง '+history.reduce((n,d)=>n+(d.conflicts||0),0)+' รายการรายวัน':scope==='level'?'เฉพาะคลัง TennisExplorer ตามระดับที่เลือก ทุกประเทศ · ตัด ID ขัดแย้ง '+history.reduce((n,d)=>n+(d.conflicts||0),0)+' รายการรายวัน':scope==='country'?'เฉพาะคลัง TennisExplorer ตามประเทศสถานที่จัดและระดับที่เลือก · ไม่ใช่สัญชาติผู้เล่น · แยกประเทศไม่ทราบ · ตัด ID ขัดแย้ง '+history.reduce((n,d)=>n+(d.conflicts||0),0)+' รายการรายวัน':'เฉพาะคลัง TennisExplorer ที่มีวันในดัชนีและ URL edition เดียวกัน · ตัด ID ขัดแย้ง '+history.reduce((n,d)=>n+(d.conflicts||0),0)+' รายการรายวัน')+' ไม่รวม MoviOdds · แมตช์ที่เลื่อนไปวันอื่นอาจปรากฏหลายวัน · ไม่ใช่ราคาสด</small><div class="scroll"><table aria-label="ประวัติทัวร์นาเมนต์"><thead><tr><th>วันที่</th><th>สถานะคลัง</th><th>แมตช์</th><th>A/B ครบ</th><th>Coverage</th></tr></thead><tbody>'+history.map(d=>'<tr><td>'+esc(d.date)+'</td><td>'+({loaded:'โหลดแล้ว',missing:'ไม่มีวันในดัชนี',failed:'โหลดไม่สำเร็จ'}[d.state]||'—')+'</td><td>'+count(d.matches)+'</td><td>'+count(d.priced)+'</td><td>'+(d.coverage===null?'—':d.coverage.toFixed(2)+'%')+'</td></tr>').join('')+'</tbody></table></div>';
}
function levelTournamentVenueGroups(groups,venue){
 if(venue==='UNKNOWN')return groups.filter(g=>g.missingVenue>0);
 if(venue==='BOTH')return groups.filter(g=>g.venues.has('I')&&g.venues.has('O'));
 if(venue==='I'||venue==='O')return groups.filter(g=>g.venues.has(venue));
 return groups;
}
function levelTournamentDisciplineGroups(groups,discipline){
 if(!discipline)return groups;
 return groups.filter(g=>(g.types?.[discipline]||0)>0);
}
function levelTournamentPrizeRangeGroups(groups,filter={}){
 const {currency='',min='',max='',mode=''}=filter||{};
 const bound=v=>v===''||v==null?null:Number(v);
 const lo=bound(min),hi=bound(max),valid=v=>v===null||(Number.isFinite(v)&&v>=0);
 if(!valid(lo)||!valid(hi)||(lo!==null&&hi!==null&&lo>hi))return [];
 if((lo!==null||hi!==null)&&(!currency||mode==='unknown'||mode==='conflict'))return [];
 return groups.filter(g=>{
  if(mode==='unknown')return !currency&&!g.prizes.size;
  if(mode==='conflict')return g.prizes.size>1&&(!currency||[...g.prizes.values()].some(p=>p[1]===currency));
  if(!currency&&!mode)return true;
  if(g.prizes.size!==1)return false;
  const [amount,code]=[...g.prizes.values()][0];
  return (!currency||code===currency)&&(lo===null||amount>=lo)&&(hi===null||amount<=hi);
 });
}
function levelTournamentCoverageGroups(groups,mode){
 if(mode==='below')return groups.filter(g=>levelTournamentCoverage([g]).gap>0);
 if(mode==='met')return groups.filter(g=>g.matches>0&&levelTournamentCoverage([g]).gap===0);
 if(mode==='partial')return groups.filter(g=>g.partial>0);
 if(mode==='none')return groups.filter(g=>g.noPrice>0);
 return groups;
}
function levelTournamentExportSheets(rows,level,date,surface='',order='',selectedCountry='',selected=new Set(),coverageMode='',venue='',discipline='',prizeFilter={}){
 const all=levelTournamentDetails(rows,level),visible=levelTournamentPrizeSort(levelTournamentPrizeRangeGroups(levelTournamentDisciplineGroups(levelTournamentVenueGroups(levelTournamentCoverageGroups(levelTournamentCountryGroups(levelTournamentSurfaceGroups(all,surface),selectedCountry),coverageMode),venue),discipline),prizeFilter),order),chosen=all.filter(g=>g.key&&selected.has(g.key));
 const heads=['วันแข่ง','ระดับ','ชื่อทัวร์นาเมนต์','ประเทศ / สถานที่','เงินรางวัล','สกุลเงิน','สถานะเงินรางวัล','ยอดที่พบทั้งหมด','แหล่งเงินรางวัล','พื้นสนาม (จำนวนแมตช์)','แหล่งพื้นสนาม','ในร่ม / กลางแจ้ง','ประเภทการแข่งขัน','เวลาเริ่มคู่แรก (ไทย)','เวลาเริ่มคู่สุดท้าย (ไทย)','แมตช์ทั้งหมด','ราคา A/B ครบ','ยังขาดราคา','Coverage A/B %','เลือก','ราคาเพียงฝั่งเดียว','ไม่พบราคาทั้งสองฝั่ง','ขาดอีกเพื่อถึง 90%','ในร่ม (แมตช์)','กลางแจ้ง (แมตช์)','ไม่ยืนยันสถานที่ (แมตช์)','หญิงเดี่ยว (แมตช์)','ชายเดี่ยว (แมตช์)','หญิงคู่ (แมตช์)','ชายคู่ (แมตช์)','คู่ผสม (แมตช์)','ไม่ยืนยันประเภท (แมตช์)','แมตช์ที่ทราบเวลาเริ่ม','แมตช์ที่อยู่ในเกณฑ์ตรวจเวลา'];
 const links=m=>[...m].map(([k,v])=>k+': '+[...v].sort().join(' | ')).join(' ; ');
 const sheet=(name,groups)=>({name,rows:[heads,...groups.map(g=>{
  const prize=g.prizes.size===1?[...g.prizes.values()][0]:null;
  return [date,level,g.title,country(g.country),prize?prize[0]:'',prize?prize[1]:'',g.prizes.size>1?'ขัดแย้ง':prize?'พบข้อมูล':'ยังไม่ยืนยัน',[...g.prizes.values()].map(([a,c])=>c+' '+a).join(' / '),links(g.prizeSources),
   [...g.surfaces].map(([s,n])=>surfaceNames[s]+' ('+n+')').concat(g.missingSurface?['ยังไม่ยืนยัน ('+g.missingSurface+')']:[]).join(' / '),links(g.surfaceSources),[...g.venues].map(v=>v==='I'?'ในร่ม':'กลางแจ้ง').join(' / '),tennisTypeText(g),g.firstTime||'',g.lastTime||'',g.matches,g.priced,g.matches-g.priced,g.matches?Number((100*g.priced/g.matches).toFixed(2)):'',selected.has(g.key)?'ใช่':'ไม่',g.partial,g.noPrice,levelTournamentCoverage([g]).gap,g.venueCounts.get('I')||0,g.venueCounts.get('O')||0,g.missingVenue,...['ws','ms','wd','md','xd','unknown'].map(k=>g.types?.[k]||0),g.timedMatches,g.timeEligible];
 })]});
 const summary=[['ขอบเขต','ทัวร์นาเมนต์','แมตช์','A/B ครบ','ยังขาดราคา','Coverage A/B %','ประเทศ (แมตช์ตามกลุ่ม)','พื้นสนาม (แมตช์)','เงินรางวัลยอดเดียว (แมตช์)','Indoor / Outdoor (แมตช์)','ประเภทการแข่งขัน (แมตช์)','ทราบเวลา (แมตช์)','เข้าเกณฑ์เวลา (แมตช์)','เงินรางวัลขัดแย้ง (รายการ)','ไม่พบเงินรางวัล (รายการ)','ถึงเป้าหมาย 90% (รายการ)','ขาดอีกเพื่อถึง 90% รวม','ขาดอีกเพื่อให้ทุกรายการถึง 90%']];
 for(const [name,groups] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]]){const d=levelTournamentDashboard(groups);summary.push([name,d.tournaments,d.matches,d.priced,d.matches-d.priced,d.coverage===null?'':Number(d.coverage.toFixed(2)),d.countryMatches,d.surfaceMatches,d.prizeMatches,d.venueMatches,d.formatMatches,d.timedMatches,d.timeEligible,d.prizeConflictTournaments,d.prizeUnknownTournaments,d.atTarget,d.gap,d.perTournamentGap])}
 const countryRows=[['ขอบเขต','รหัสประเทศ','ประเทศ','ทัวร์นาเมนต์','แมตช์','A/B ครบ','ขาด 1 ฝั่ง','ไม่พบ 2 ฝั่ง','Coverage A/B %','ขาดถึง 90% รวม','ขาดถึง 90% ทุกรายการ','พื้นสนาม (แมตช์)','เงินรางวัลยอดเดียว (แมตช์)','Indoor / Outdoor (แมตช์)','ประเภทการแข่งขัน (แมตช์)','ทราบเวลา (แมตช์)','เข้าเกณฑ์เวลา (แมตช์)']];
 for(const [scope,items] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]])for(const x of levelTournamentCountryStats(items))countryRows.push([scope,x.key,x.label,x.tournaments,x.matches,x.priced,x.partial,x.noPrice,x.coverage===null?'':Number(x.coverage.toFixed(2)),x.gap,x.perTournamentGap,x.surfaceMatches,x.prizeMatches,x.venueMatches,x.formatMatches,x.timedMatches,x.timeEligible]);
 const surfaceRows=[['ขอบเขต','รหัสคอร์ต','พื้นสนาม','ทัวร์นาเมนต์','แมตช์','A/B ครบ','ขาด 1 ฝั่ง','ไม่พบ 2 ฝั่ง','Coverage A/B %','ขาดถึง 90%']];
 for(const [scope,items] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]])for(const x of levelTournamentSurfaceStats(items))surfaceRows.push([scope,x.key,x.label,x.tournaments,x.matches,x.priced,x.partial,x.noPrice,x.coverage===null?'':Number(x.coverage.toFixed(2)),x.gap]);
 const qualityRows=[['ขอบเขต','ชื่อทัวร์นาเมนต์','แมตช์','ตัวชี้วัด','พบข้อมูล','เข้าเกณฑ์','ขาด','Coverage %','ช่องรวมที่พบ','ช่องรวมเข้าเกณฑ์','ช่องรวมที่ขาด','คะแนนรวม %','ขาด A/B ถึง 90%','เงินรางวัลขัดแย้ง']];
 for(const [scope,items] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]])for(const r of levelTournamentQualityRows(items))for(const m of r.metrics)qualityRows.push([scope,r.title,r.matches,m.label,m.known,m.eligible,m.missing,m.pct===null?'':Number(m.pct.toFixed(2)),r.known,r.eligible,r.missing,r.pct===null?'':Number(r.pct.toFixed(2)),r.gap,r.prizeConflict?'ใช่':'ไม่']);
 const prizeBandRows=[['ขอบเขต','สกุลเงิน','ช่วงเงินรางวัล','ทัวร์นาเมนต์','แมตช์','A/B ครบ','ขาด 1 ฝั่ง','ไม่พบ 2 ฝั่ง','Coverage A/B %','ขาดถึง 90%']];
 for(const [scope,items] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]])for(const r of levelTournamentPrizeBands(items))prizeBandRows.push([scope,r.currency,r.label,r.tournaments,r.matches,r.priced,r.partial,r.noPrice,r.coverage===null?'':Number(r.coverage.toFixed(2)),r.gap]);
 const gapRows=[['ขอบเขต','ตัวชี้วัด','เข้าเกณฑ์','พบข้อมูล','ขาด','ทัวร์นาเมนต์ที่ได้รับผลกระทบ','Coverage %']];
 for(const [scope,items] of [['ทั้งหมด',all],['ผลการกรอง',visible],['ที่เลือก',chosen]])for(const r of levelTournamentGapDashboard(items).fields)gapRows.push([scope,r.label,r.eligible,r.known,r.missing,r.affected,r.pct===null?'':Number(r.pct.toFixed(2))]);
 return [{name:'สรุป',rows:summary},sheet('ทั้งหมด',all),sheet('ผลการกรอง',visible),sheet('ที่เลือก',chosen),{name:'นิยาม',rows:[['รายการ','ความหมาย'],['วันที่',date],['ระดับ',level],['พื้นสนาม',surface||'ทั้งหมด'],['ประเทศ',selectedCountry||'ทั้งหมด'],['เรียง',order||'ชื่อ'],['เวลาเริ่มแข่ง','เวลาไทย HH:mm; ไม่ใช้คู่ยกเลิก เลื่อน ยุติ หรือ walkover และไม่ใช้เวลาที่ไม่ยืนยัน/ขัดแย้ง; ไม่ใช่เวลาจบ'],['กรอง Coverage',coverageMode||'ทั้งหมด'],['กรอง Indoor / Outdoor',venue||'ทั้งหมด'],['กรองประเภทการแข่งขัน',discipline||'ทั้งหมด'],['สถานะเงินรางวัล',prizeFilter.mode||'ทั้งหมด'],['สกุลเงินที่กรอง',prizeFilter.currency||'ทั้งหมด'],['เงินรางวัลขั้นต่ำ',prizeFilter.min??''],['เงินรางวัลสูงสุด',prizeFilter.max??''],['เป้าหมาย','90% ของราคา A/B ที่บันทึกครบ ไม่ใช่ราคาสด'],['Coverage','ราคา A/B ที่บันทึกครบ / แมตช์ทั้งหมด ไม่ใช่การยืนยันราคาสด'],['ตัวกรอง','แสดงยอดรวมทั้งทัวร์นาเมนต์ ไม่ใช่เฉพาะแมตช์บนคอร์ตที่กรอง'],['เงินรางวัล','คงสกุลเงินต้นทาง ไม่รวมยอดข้ามสกุลเงินหรือใช้ยอดที่ขัดแย้งเป็นตัวเลข'],['ประเทศ','นับประเทศตามกลุ่มทัวร์นาเมนต์ รหัสไม่ทราบแยกต่างหาก ไม่ใช่สัญชาติผู้เล่น']]},{name:'สถิติตามประเทศ',rows:countryRows},{name:'สถิติตามคอร์ต',rows:surfaceRows},{name:'เปรียบเทียบคุณภาพ',rows:qualityRows},{name:'สถิติช่วงเงินรางวัล',rows:prizeBandRows},{name:'ช่องข้อมูลที่ขาด',rows:gapRows}];
}
function levelTournamentDetailsHTML(rows,level,surface='',order='',selectedCountry='',selected=new Set(),coverageMode='',venue='',discipline='',prizeFilter={}){
 const allGroups=levelTournamentDetails(rows,level),groups=levelTournamentPrizeSort(levelTournamentPrizeRangeGroups(levelTournamentDisciplineGroups(levelTournamentVenueGroups(levelTournamentCoverageGroups(levelTournamentCountryGroups(levelTournamentSurfaceGroups(allGroups,surface),selectedCountry),coverageMode),venue),discipline),prizeFilter),order);
 const filters=[['','ทุกประเภทคอร์ต'],['HARD','ฮาร์ดคอร์ต (พื้นแข็ง)'],['CLAY','คอร์ตดิน'],['GRASS','คอร์ตหญ้า'],['CARPET','คอร์ตพรม'],['MIXED','หลายพื้นสนาม'],['UNKNOWN','ยังไม่ยืนยันพื้นสนาม']];
 const controls='<label>กรองทัวร์นาเมนต์ตามพื้นสนาม <select data-level-surface="'+esc(level)+'">'+filters.map(([v,label])=>'<option value="'+esc(v)+'"'+(v===surface?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label> <small>แสดง '+groups.length+'/'+allGroups.length+' ทัวร์นาเมนต์ · จำนวนแมตช์รวมทั้งทัวร์นาเมนต์</small>';
 const sortControl='<label>เรียงลำดับ <select data-level-prize-sort="'+esc(level)+'">'+[['','ชื่อทัวร์นาเมนต์'],['prize-desc','เงินรางวัลมาก → น้อย'],['prize-asc','เงินรางวัลน้อย → มาก'],['start-asc','คู่แรก เร็ว → ช้า'],['start-desc','คู่แรก ช้า → เร็ว'],['end-asc','คู่สุดท้าย เร็ว → ช้า'],['end-desc','คู่สุดท้าย ช้า → เร็ว']].map(([v,label])=>'<option value="'+esc(v)+'"'+(v===order?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label> <small>เงินรางวัลเรียงแยกตามสกุลเงิน · เวลาเริ่มแข่งตามเวลาไทย · ข้อมูลที่ยังไม่ยืนยันอยู่ท้ายตาราง</small>';
 const countryOptions=new Map();
 for(const g of allGroups){const k=levelTournamentCountryKey(g.country);if(k&&!countryOptions.has(k))countryOptions.set(k,country(g.country))}
 const countryChoices=[['','ทุกประเทศ'],...[...countryOptions].sort((a,b)=>a[1].localeCompare(b[1],'th')),['UNKNOWN','ยังไม่ยืนยันประเทศ']];
 const countryControl='<label>ประเทศ / สถานที่ <select data-level-country="'+esc(level)+'">'+countryChoices.map(([v,label])=>'<option value="'+esc(v)+'"'+(v===selectedCountry?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
 const venueControl='<label>Indoor / Outdoor <select data-level-venue="'+esc(level)+'">'+[['','ทุกสถานที่'],['I','ในร่ม'],['O','กลางแจ้ง'],['BOTH','พบทั้งในร่มและกลางแจ้ง'],['UNKNOWN','ยังไม่ยืนยัน Indoor / Outdoor']].map(([v,label])=>'<option value="'+esc(v)+'"'+(v===venue?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
 const disciplineControl='<label>ประเภทการแข่งขัน <select data-level-discipline="'+esc(level)+'">'+[['','ทุกประเภท'],['ws','หญิงเดี่ยว'],['ms','ชายเดี่ยว'],['wd','หญิงคู่'],['md','ชายคู่'],['xd','คู่ผสม'],['unknown','ยังไม่ยืนยันประเภท']].map(([v,label])=>'<option value="'+esc(v)+'"'+(v===discipline?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
 const prizeCurrencyOptions=[...new Set(allGroups.flatMap(g=>[...g.prizes.values()].map(p=>p[1])))].sort();
 const prizeSelect=(field,choices)=>'<select data-level-prize-filter="'+esc(field)+'" data-prize-level="'+esc(level)+'">'+choices.map(([v,label])=>'<option value="'+esc(v)+'"'+(v===(prizeFilter[field]||'')?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select>';
 const prizeInput=(field,label)=>'<label>'+label+' <input type="number" min="0" step="any" data-level-prize-filter="'+field+'" data-prize-level="'+esc(level)+'" value="'+esc(prizeFilter[field]??'')+'"></label>';
 const prizeRangeControl='<div><label>สถานะเงินรางวัล '+prizeSelect('mode',[['','ทั้งหมด'],['known','พบยอดเดียว'],['unknown','ยังไม่พบยอด'],['conflict','ยอดขัดแย้ง']])+'</label> <label>สกุลเงิน '+prizeSelect('currency',[['','ทุกสกุลเงิน'],...prizeCurrencyOptions.map(v=>[v,v])])+'</label> '+prizeInput('min','ขั้นต่ำ')+' '+prizeInput('max','สูงสุด')+' <small>ช่วงเงินรางวัลต้องเลือกสกุลเงินเดียว · รวมขอบเขตขั้นต่ำ/สูงสุด · ไม่แปลงสกุลเงิน</small></div>';
 const coverage=levelTournamentCoverage(groups);
 const coverageControl='<label>กรอง Coverage <select data-level-coverage="'+esc(level)+'">'+[['','ทั้งหมด'],['below','ต่ำกว่า 90%'],['met','ถึง 90%'],['partial','ขาดราคา 1 ฝั่ง'],['none','ไม่พบราคา 2 ฝั่ง']].map(([v,label])=>'<option value="'+esc(v)+'"'+(v===coverageMode?' selected':'')+'>'+esc(label)+'</option>').join('')+'</select></label>';
 const coverageSummary='<p>เป้าหมาย A/B 90% · ถึงเป้าหมาย '+coverage.atTarget+'/'+groups.length+' ทัวร์นาเมนต์ · ขาดอีก '+coverage.gap+' คู่สำหรับยอดรวม / '+coverage.perTournamentGap+' คู่เพื่อให้ทุกรายการถึงเป้าหมาย · ขาดราคา 1 ฝั่ง '+coverage.partial+' คู่ · ไม่พบทั้งสองฝั่ง '+coverage.noPrice+' คู่ · ราคาที่บันทึก ไม่ใช่ราคาสด</p>';
 const yearHistoryControl='<details data-level-year-history data-history-level="'+esc(level)+'"><summary>เปรียบเทียบ Coverage ข้ามปี · '+esc(levelLabel(level))+'</summary><label>ช่วง <select data-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select></label> <label>ย้อนหลัง <select data-history-year-offset><option value="1">1 ปี</option><option value="2">2 ปี</option><option value="3">3 ปี</option></select></label> <button type="button" data-level-year-history-load>เปรียบเทียบ</button><div data-history-result aria-live="polite">ทุกประเทศในระดับนี้ · ไม่ใช้ตัวกรองอื่น</div></details>';
 const levelHistoryControl='<details data-level-tier-history data-history-level="'+esc(level)+'"><summary>ประวัติ Coverage ตามระดับการแข่งขัน · '+esc(levelLabel(level))+'</summary><small>ทุกประเทศในระดับนี้ · ไม่ใช้ตัวกรองอื่น</small> <select aria-label="จำนวนวันย้อนหลัง" data-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select> <button type="button" data-level-tier-history-load>โหลดประวัติระดับ</button><div data-history-result aria-live="polite">เลือกช่วงวันย้อนหลัง</div></details>';
 const courtHistoryControl='<details data-level-court-history data-history-level="'+esc(level)+'"><summary>ประวัติ Coverage ตามพื้นสนาม (ระดับนี้)</summary><label>พื้นสนาม <select data-history-court>'+[...Object.entries(surfaceNames),['UNKNOWN','ยังไม่ยืนยันพื้นสนาม']].map(([key,label])=>'<option value="'+esc(key)+'">'+esc(label)+'</option>').join('')+'</select></label> <select aria-label="จำนวนวันย้อนหลัง" data-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select> <button type="button" data-level-court-history-load>โหลดประวัติพื้นสนาม</button><div data-history-result aria-live="polite">เลือกพื้นสนาม · ทุกประเทศในระดับนี้ · ไม่ใช้ตัวกรองอื่น</div></details>';
 const historyCountries=new Map();
 for(const r of rows){const e=r.event||{};if((e.level||'ไม่ระบุระดับ')!==level)continue;const v=e.country||e.hostName,k=levelTournamentCountryKey(v);if(!historyCountries.has(k))historyCountries.set(k,k?country(v):'ยังไม่ยืนยันประเทศ')}
 const countryHistoryControl='<details data-level-country-history data-history-level="'+esc(level)+'"><summary>ประวัติ Coverage ตามประเทศ (ระดับนี้)</summary><label>ประเทศ <select data-history-country>'+[...historyCountries].sort((a,b)=>Number(!a[0])-Number(!b[0])||a[1].localeCompare(b[1],'th')).map(([k,label])=>'<option value="'+esc(k||'__unknown__')+'">'+esc(label)+'</option>').join('')+'</select></label> <select aria-label="จำนวนวันย้อนหลัง" data-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select> <button type="button" data-level-country-history-load'+(historyCountries.size?'':' disabled')+'>โหลดประวัติประเทศ</button><div data-history-result aria-live="polite">เลือกประเทศจากระดับการแข่งขันนี้ · ไม่ใช้ตัวกรองอื่น</div></details>';
 const historyOptions=new Map();
 for(const r of rows){const e=r.event||{},key=e.groupKey||e.url||'',edition=levelTournamentHistoryEdition(e);if(edition&&groups.some(g=>g.key&&g.key===key)&&!historyOptions.has(edition))historyOptions.set(edition,e.title||edition)}
 const historyControl='<details data-level-history><summary>ประวัติทัวร์นาเมนต์ (คลังย้อนหลัง)</summary><label>รายการ <select data-history-edition>'+[...historyOptions].map(([v,label])=>'<option value="'+esc(v)+'">'+esc(label)+'</option>').join('')+'</select></label> <select aria-label="จำนวนวันย้อนหลัง" data-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select> <button type="button" data-level-history-load'+(historyOptions.size?'':' disabled')+'>โหลดประวัติ</button><div data-history-result aria-live="polite">'+(historyOptions.size?'เลือกทัวร์นาเมนต์และช่วงวัน':'ยังไม่มี URL edition ที่ตรวจสอบได้')+'</div></details>';
 const selectedCount=allGroups.filter(g=>g.key&&selected.has(g.key)).length;
 const selectionControl='<div><button type="button" data-level-select-action="add" data-selection-level="'+esc(level)+'">เลือกทั้งหมดที่แสดง</button> <button type="button" data-level-select-action="remove" data-selection-level="'+esc(level)+'">ยกเลิกที่แสดง</button> <button type="button" data-level-select-action="clear" data-selection-level="'+esc(level)+'">ล้างที่เลือก</button> <button type="button" data-level-select-action="apply" data-selection-level="'+esc(level)+'"'+(selectedCount?'':' disabled')+'>ดู Match ที่เลือก ('+selectedCount+')</button></div>';
 const exportControl='<div><button type="button" data-level-export="xlsx" data-export-level="'+esc(level)+'">Export Excel (ทั้งหมด / กรอง / ที่เลือก)</button> <button type="button" data-level-export="csv" data-export-level="'+esc(level)+'">Export CSV (ผลการกรอง)</button> <button type="button" data-level-export="selected-csv" data-export-level="'+esc(level)+'"'+(selectedCount?'':' disabled')+'>Export CSV (ที่เลือก)</button> <small data-level-export-status aria-live="polite"></small></div>';
 const totals=groups.reduce((a,g)=>({matches:a.matches+g.matches,priced:a.priced+g.priced}),{matches:0,priced:0});
 const sourceLinks=sources=>[...(sources||[])].sort().map((url,i)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">ที่มา '+(i+1)+'</a>').join(' · ');
 const prizeText=g=>{
  if(!g.prizes.size)return 'ยังไม่พบยอดยืนยัน';
  const labels=[...g.prizes].map(([id,[amount,currency]])=>{const links=sourceLinks(g.prizeSources.get(id));return esc(currency+' '+dailyPrizeFormat.format(amount))+(links?'<small>'+links+'</small>':'')});
  return labels.join(' / ')+(labels.length>1?'<small>ข้อมูลเงินรางวัลขัดแย้ง · ต้องตรวจสอบ</small>':'')+(g.missingPrize?'<small>พบยอดใน '+(g.matches-g.missingPrize)+'/'+g.matches+' แมตช์</small>':'');
 };
 const courtText=g=>{
  const labels=[...g.surfaces].map(([s,count])=>{const links=sourceLinks(g.surfaceSources.get(s));return esc(s==='HARD'?'ฮาร์ดคอร์ต (พื้นแข็ง)':surfaceNames[s])+' <small>('+count+' แมตช์)'+(links?' · '+links:'')+'</small>'});
  const venues=[...g.venueCounts].map(([v,n])=>(v==='I'?'ในร่ม':'กลางแจ้ง')+' ('+n+' แมตช์)');if(g.missingVenue)venues.push('ยังไม่ยืนยัน Indoor / Outdoor ('+g.missingVenue+' แมตช์)');
  return (labels.join('<br>')||'ยังไม่ยืนยันพื้นสนาม')+(venues.length?'<small>'+esc(venues.join(' / '))+'</small>':'')+(g.missingSurface&&labels.length?'<small>ทราบพื้นสนาม '+(g.matches-g.missingSurface)+'/'+g.matches+' แมตช์</small>':'');
 };
 return controls+' '+countryControl+' '+sortControl+' '+venueControl+' '+disciplineControl+prizeRangeControl+' '+coverageControl+coverageSummary+levelTournamentDashboardHTML(groups)+levelTournamentGapDashboardHTML(groups)+levelTournamentQualityHTML(groups)+levelTournamentPrizeBandsHTML(groups)+levelTournamentCountryStatsHTML(groups)+levelTournamentSurfaceStatsHTML(groups)+yearHistoryControl+levelHistoryControl+countryHistoryControl+courtHistoryControl+historyControl+selectionControl+exportControl+'<div class="scroll"><table data-level-tournament-table aria-label="'+esc(levelLabel(level)+' รายชื่อทัวร์นาเมนต์')+'"><thead><tr><th>ชื่อทัวร์นาเมนต์</th><th>ประเทศ / สถานที่</th><th>เงินรางวัลรวม</th><th>ประเภทคอร์ต</th><th>ประเภทการแข่งขัน</th><th>คู่แรก – คู่สุดท้าย (ไทย)</th><th>แมตช์</th><th>ราคา A/B ครบ</th><th>ยังขาดราคา</th><th>Coverage</th></tr></thead><tbody>'+groups.map(g=>'<tr><td>'+(g.key?'<input type="checkbox" aria-label="'+esc('เลือก '+g.title)+'" data-level-tournament-check="'+esc(g.key)+'" data-selection-level="'+esc(level)+'"'+(selected.has(g.key)?' checked':'')+'> <button type="button" data-level-tournament="'+esc(g.key)+'" data-tournament-level="'+esc(level)+'">'+esc(g.title)+'</button>':esc(g.title))+'</td><td>'+esc(country(g.country))+'</td><td>'+prizeText(g)+'</td><td>'+courtText(g)+'</td><td>'+esc(tennisTypeText(g))+'</td><td>'+tournamentTimeHTML(g)+'</td><td>'+g.matches+'</td><td>'+g.priced+'/'+g.matches+'</td><td>'+(g.matches-g.priced)+'</td><td>'+(100*g.priced/g.matches).toFixed(2)+'%<small>ขาดอีก '+levelTournamentCoverage([g]).gap+' คู่ ถึง 90%</small></td></tr>').join('')+'</tbody><tfoot><tr><th colspan="6">รวม '+groups.length+' ทัวร์นาเมนต์</th><th>'+totals.matches+'</th><th>'+totals.priced+'/'+totals.matches+'</th><th>'+(totals.matches-totals.priced)+'</th><th>'+(totals.matches?(100*totals.priced/totals.matches).toFixed(2)+'%':'—')+'</th></tr></tfoot></table></div>';
}
function renderLevelSummary(){
 const anchor=$('daily-counts');if(!anchor)return;
 let panel=$('daily-level-summary');
 if(!panel){panel=document.createElement('details');panel.id='daily-level-summary';panel.open=true;anchor.insertAdjacentElement('afterend',panel)}
 const groupSource=panel.querySelector('[data-group-source]')?.value||'canonical',groupGranularity=panel.querySelector('[data-group-granularity]')?.value||'family',groupOpen=!!panel.querySelector('[data-group-comparison][open]');
 const draftDate=value('daily-date');
 if(levelTournamentDraftDate!==draftDate){levelTournamentDrafts.clear();levelTournamentDraftDate=draftDate}
 const groups=dailyLevelSummary(lastRows),counts=new Map(groups),expanded=new Set([...panel.querySelectorAll('[data-summary-family][open]')].map(x=>x.dataset.summaryFamily));
 const openLevels=new Set([...panel.querySelectorAll('[data-summary-level]:not([hidden])')].map(x=>x.dataset.summaryLevel));
 const surfaceFilters=new Map([...panel.querySelectorAll('[data-level-surface]')].map(x=>[x.dataset.levelSurface,x.value]));
 const prizeSorts=new Map([...panel.querySelectorAll('[data-level-prize-sort]')].map(x=>[x.dataset.levelPrizeSort,x.value]));
 const countryFilters=new Map([...panel.querySelectorAll('[data-level-country]')].map(x=>[x.dataset.levelCountry,x.value]));
 const coverageFilters=new Map([...panel.querySelectorAll('[data-level-coverage]')].map(x=>[x.dataset.levelCoverage,x.value]));
 const venueFilters=new Map([...panel.querySelectorAll('[data-level-venue]')].map(x=>[x.dataset.levelVenue,x.value]));
 const disciplineFilters=new Map([...panel.querySelectorAll('[data-level-discipline]')].map(x=>[x.dataset.levelDiscipline,x.value]));
 const prizeFilters=new Map();
 for(const el of panel.querySelectorAll('[data-level-prize-filter]')){const key=el.dataset.prizeLevel,filter=prizeFilters.get(key)||{};filter[el.dataset.levelPrizeFilter]=el.value;prizeFilters.set(key,filter)}
 const totals=vs=>({matches:vs.reduce((n,v)=>n+counts.get(v).matches,0),priced:vs.reduce((n,v)=>n+counts.get(v).priced,0),tournaments:new Set(vs.flatMap(v=>[...counts.get(v).tournamentKeys])).size});
 const itfLevels=groups.map(([v])=>v).filter(v=>levelMatches(v,'ITF')),itf=totals(itfLevels);
 const itfControl=itf.matches?'<p><strong>ITF รวม (ชาย / หญิง / ยังไม่ระบุระดับ)</strong> · '+itf.tournaments+' ทัวร์นาเมนต์ · '+itf.matches+' Match · A/B '+itf.priced+'/'+itf.matches+' · <button type="button" data-itf-view>ดู Match ITF ทั้งหมด</button></p>':'';
 const cells=g=>'<td>'+g.tournaments+'</td><td>'+g.matches+'</td><td>'+g.priced+'</td><td>'+(g.matches-g.priced)+'</td><td>'+(100*g.priced/g.matches).toFixed(2)+'%</td>';
 const families=tennisLevelGroups(groups.map(([v])=>v));
 panel.innerHTML='<summary>จำนวนทัวร์นาเมนต์ แมตช์และราคา A/B แยกตามกลุ่มหลักและระดับย่อย · วันที่เลือก</summary><p>คลิกชื่อกลุ่มเพื่อเปิดระดับย่อย · คลิกระดับย่อยเพื่อเปิดรายชื่อทัวร์นาเมนต์ · คลิกชื่อทัวร์นาเมนต์หรือปุ่มดู Match เพื่อกรองตาราง · นับกลุ่มรายการจากข้อมูลที่โหลดได้ตามวันที่เลือก ไม่ใช่จำนวนทั่วโลก · Junior แยกกลุ่ม</p>'+itfControl+tennisGroupCoverageControl(lastRows,groupSource,groupGranularity)+families.map(([f,vs])=>{const g=totals(vs);return '<details data-summary-family="'+esc(f)+'" '+(expanded.has(f)?'open':'')+' style="margin:5px 0;border:1px solid #dbe3dd;padding:8px"><summary style="cursor:pointer"><strong>'+esc(f)+'</strong> · '+g.tournaments+' ทัวร์นาเมนต์ · '+g.matches+' Match · A/B '+g.priced+'/'+g.matches+' · '+(100*g.priced/g.matches).toFixed(2)+'%</summary><button type="button" data-family-view="'+esc(f)+'">ดู Match ทั้งกลุ่ม</button><div class="scroll"><table><thead><tr><th>ระดับย่อย</th><th>ทัวร์นาเมนต์</th><th>แมตช์</th><th>ราคา A/B ครบ</th><th>ยังขาดราคา</th><th>Coverage</th></tr></thead><tbody>'+vs.map(v=>'<tr><td><button type="button" data-level="'+esc(v)+'" aria-expanded="'+openLevels.has(v)+'">'+(openLevels.has(v)?'▾ ':'▸ ')+esc(levelLabel(v))+'</button> <button type="button" data-level-view="'+esc(v)+'">ดู Match</button></td>'+cells(counts.get(v))+'</tr><tr data-summary-level="'+esc(v)+'" '+(openLevels.has(v)?'':'hidden style="display:none"')+'><td colspan="6">'+(openLevels.has(v)?levelTournamentDetailsHTML(lastRows,v,surfaceFilters.get(v)||'',prizeSorts.get(v)||'',countryFilters.get(v)||'',levelTournamentDrafts.get(v)||new Set(),coverageFilters.get(v)||'',venueFilters.get(v)||'',disciplineFilters.get(v)||'',prizeFilters.get(v)||{}):'')+'</td></tr>').join('')+'</tbody></table></div></details>'}).join('')+(groups.length?'':'<p>ยังไม่มีแมตช์ในชุดข้อมูลวันที่เลือก</p>')+'<button type="button" data-level-clear>ดูทุกระดับ</button>';
 const comparison=panel.querySelector('[data-group-comparison]');
 if(comparison){
  comparison.open=groupOpen;
  const source=comparison.querySelector('[data-group-source]'),granularity=comparison.querySelector('[data-group-granularity]'),result=comparison.querySelector('[data-group-comparison-result]');
  source.onchange=granularity.onchange=()=>{result.innerHTML=tennisGroupCoverageHTML(lastRows,source.value,granularity.value)};
 }
 const select=$('daily-level');
 const choose=(key,label,eventKey=null)=>{if(![...select.options].some(o=>o.value===key))select.add(new Option(label,key));for(const name of ['gender','discipline','status','surface','search']){const el=$('daily-'+name);if(el)el.value=''}selectedEvents=eventKey?new Set([eventKey]):null;select.value=key;eventOptions();drawDaily()};
 panel.querySelectorAll('[data-level]').forEach(b=>b.onclick=()=>{
  const v=b.dataset.level,row=[...panel.querySelectorAll('[data-summary-level]')].find(x=>x.dataset.summaryLevel===v);
  if(!row)return;
  if(!row.hidden){row.hidden=true;row.style.display='none';b.setAttribute('aria-expanded','false');b.textContent='▸ '+levelLabel(v);return}
  row.hidden=false;row.style.display='';renderLevelSummary();choose('exact:'+v,levelLabel(v));
 });
 panel.querySelectorAll('[data-level-surface],[data-level-prize-sort],[data-level-country],[data-level-coverage],[data-level-venue],[data-level-discipline],[data-level-prize-filter]').forEach(s=>s.onchange=()=>renderLevelSummary());
 panel.querySelectorAll('[data-level-year-history-load]').forEach(b=>b.onclick=async()=>{
  const host=b.closest('[data-level-year-history]'),result=host.querySelector('[data-history-result]'),days=Number(host.querySelector('[data-history-days]').value),offset=Number(host.querySelector('[data-history-year-offset]').value),end=value('daily-date'),level=host.dataset.historyLevel,priorEnd=levelTournamentPriorYearEnd(end,offset);
  if(!level||!priorEnd||!levelTournamentHistoryDates(end,days).length)return;
  b.disabled=true;result.textContent='กำลังโหลดคลังย้อนหลัง…';
  try{
   const load=async date=>{
    if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));
    const data=await cachedDays.get(date);if(!Array.isArray(data?.matches))throw Error('invalid archive');
    return data.matches.map(r=>unpack(r,date,data));
   };
   const current=await levelTournamentHistoryLoad(level,end,days,index?.dates,load,levelTournamentLevelHistoryDay);
   const prior=await levelTournamentHistoryLoad(level,priorEnd,days,index?.dates,load,levelTournamentLevelHistoryDay);
   if(result.isConnected&&value('daily-date')===end&&Number(host.querySelector('[data-history-days]').value)===days&&Number(host.querySelector('[data-history-year-offset]').value)===offset)result.innerHTML=levelTournamentYearComparisonHTML(current,prior,level);
   else if(result.isConnected)result.textContent='ตัวเลือกเปลี่ยน กรุณากดเปรียบเทียบอีกครั้ง';
  }catch(e){if(result.isConnected)result.textContent='โหลดประวัติข้ามปีไม่สำเร็จ'}
  finally{if(b.isConnected)b.disabled=false}
 });
 panel.querySelectorAll('[data-level-court-history-load]').forEach(b=>b.onclick=async()=>{
  const host=b.closest('[data-level-court-history]'),result=host.querySelector('[data-history-result]'),surface=host.querySelector('[data-history-court]').value,days=Number(host.querySelector('[data-history-days]').value),end=value('daily-date'),level=host.dataset.historyLevel;
  if(!level||!(surface==='UNKNOWN'||Object.prototype.hasOwnProperty.call(surfaceNames,surface))||!levelTournamentHistoryDates(end,days).length)return;
  b.disabled=true;result.textContent='กำลังโหลดคลังย้อนหลัง…';
  try{
   const history=await levelTournamentHistoryLoad(surface,end,days,index?.dates,async date=>{
    if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));
    const data=await cachedDays.get(date);if(!Array.isArray(data?.matches))throw Error('invalid archive');
    return data.matches.map(r=>unpack(r,date,data));
   },(date,key,rows,state)=>levelTournamentCourtHistoryDay(date,key,level,rows,state));
   if(result.isConnected&&value('daily-date')===end)levelTournamentHistoryRender(result,history,{scope:'court',level,selection:surface});
  }catch(e){if(result.isConnected)result.textContent='โหลดประวัติพื้นสนามไม่สำเร็จ'}
  finally{if(b.isConnected)b.disabled=false}
 });
 panel.querySelectorAll('[data-level-tier-history-load]').forEach(b=>b.onclick=async()=>{
  const host=b.closest('[data-level-tier-history]'),result=host.querySelector('[data-history-result]'),days=Number(host.querySelector('[data-history-days]').value),end=value('daily-date'),level=host.dataset.historyLevel;
  if(!level||!levelTournamentHistoryDates(end,days).length)return;
  b.disabled=true;result.textContent='กำลังโหลดคลังย้อนหลัง…';
  try{
   const history=await levelTournamentHistoryLoad(level,end,days,index?.dates,async date=>{
    if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));
    const data=await cachedDays.get(date);if(!Array.isArray(data?.matches))throw Error('invalid archive');
    return data.matches.map(r=>unpack(r,date,data));
   },levelTournamentLevelHistoryDay);
   if(result.isConnected&&value('daily-date')===end)levelTournamentHistoryRender(result,history,{scope:'level',level,selection:level});
  }catch(e){if(result.isConnected)result.textContent='โหลดประวัติระดับไม่สำเร็จ'}
  finally{if(b.isConnected)b.disabled=false}
 });
 panel.querySelectorAll('[data-level-country-history-load]').forEach(b=>b.onclick=async()=>{
  const host=b.closest('[data-level-country-history]'),result=host.querySelector('[data-history-result]'),selected=host.querySelector('[data-history-country]').value,days=Number(host.querySelector('[data-history-days]').value),end=value('daily-date'),level=host.dataset.historyLevel;
  if(!selected||!levelTournamentHistoryDates(end,days).length)return;
  const countryKey=selected==='__unknown__'?'':selected;
  b.disabled=true;result.textContent='กำลังโหลดคลังย้อนหลัง…';
  try{
   const history=await levelTournamentHistoryLoad(countryKey,end,days,index?.dates,async date=>{
    if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));
    const data=await cachedDays.get(date);if(!Array.isArray(data?.matches))throw Error('invalid archive');
    return data.matches.map(r=>unpack(r,date,data));
   },(date,key,rows,state)=>levelTournamentCountryHistoryDay(date,key,level,rows,state));
   if(result.isConnected&&value('daily-date')===end)levelTournamentHistoryRender(result,history,{scope:'country',level,selection:countryKey||'UNKNOWN'});
  }catch(e){if(result.isConnected)result.textContent='โหลดประวัติประเทศไม่สำเร็จ'}
  finally{if(b.isConnected)b.disabled=false}
 });
 panel.querySelectorAll('[data-level-history-load]').forEach(b=>b.onclick=async()=>{
  const host=b.closest('[data-level-history]'),result=host.querySelector('[data-history-result]'),edition=host.querySelector('[data-history-edition]').value,days=Number(host.querySelector('[data-history-days]').value),end=value('daily-date');
  if(!edition||!levelTournamentHistoryDates(end,days).length)return;
  b.disabled=true;result.textContent='กำลังโหลดคลังย้อนหลัง…';
  try{
   const history=await levelTournamentHistoryLoad(edition,end,days,index?.dates,async date=>{
    if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));
    const data=await cachedDays.get(date);if(!Array.isArray(data?.matches))throw Error('invalid archive');
    return data.matches.map(r=>unpack(r,date,data));
   });
   if(result.isConnected&&value('daily-date')===end)levelTournamentHistoryRender(result,history,{scope:'edition',selection:edition});
  }catch(e){if(result.isConnected)result.textContent='โหลดประวัติไม่สำเร็จ'}
  finally{if(b.isConnected)b.disabled=false}
 });
 panel.querySelectorAll('[data-level-export]').forEach(b=>b.onclick=()=>{
  const level=b.dataset.exportLevel,format=b.dataset.levelExport,status=b.parentElement.querySelector('[data-level-export-status]');
  try{
   const X=window.RallybookExcel;if(!X?.workbook||!X?.sheetsCSV)throw Error('ระบบ Export ยังไม่พร้อม');
   const sheets=levelTournamentExportSheets(lastRows,level,value('daily-date'),surfaceFilters.get(level)||'',prizeSorts.get(level)||'',countryFilters.get(level)||'',levelTournamentDrafts.get(level)||new Set(),coverageFilters.get(level)||'',venueFilters.get(level)||'',disciplineFilters.get(level)||'',prizeFilters.get(level)||{});
   // Read current controls, including a selection changed immediately before export.
   const xlsx=format==='xlsx',data=xlsx?X.workbook(sheets):X.sheetsCSV([sheets[format==='selected-csv'?3:2]]);
   const blob=new Blob([data],{type:xlsx?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
   a.href=url;a.download='rallybook-tennis-'+level.replace(/[^A-Za-z0-9_-]+/g,'-')+'-'+value('daily-date')+(format==='selected-csv'?'-selected':'')+(xlsx?'.xlsx':'.csv');a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
   status.textContent='ส่งออกแล้ว';
  }catch(e){status.textContent='Export ไม่สำเร็จ: '+e.message}
 });
 panel.querySelectorAll('[data-level-tournament-check]').forEach(box=>box.onchange=()=>{
  const level=box.dataset.selectionLevel;
  levelTournamentDrafts.set(level,levelTournamentSelection(levelTournamentDrafts.get(level),[box.dataset.levelTournamentCheck],box.checked?'add':'remove'));
  renderLevelSummary();
 });
 panel.querySelectorAll('[data-level-select-action]').forEach(button=>button.onclick=()=>{
  const level=button.dataset.selectionLevel,action=button.dataset.levelSelectAction;
  const selected=levelTournamentDrafts.get(level)||new Set();
  if(action==='apply'){
   const valid=new Set(levelTournamentDetails(lastRows,level).map(g=>g.key).filter(Boolean));
   const keys=[...selected].filter(k=>valid.has(k));if(!keys.length)return;
   const key='exact:'+level;
   if(![...select.options].some(o=>o.value===key))select.add(new Option(levelLabel(level),key));
   for(const name of ['gender','discipline','status','surface','search']){const el=$('daily-'+name);if(el)el.value=''}
   selectedEvents=new Set(keys);select.value=key;eventOptions();drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'});return;
  }
  const visible=[...panel.querySelectorAll('[data-level-tournament-check]')].filter(box=>box.dataset.selectionLevel===level).map(box=>box.dataset.levelTournamentCheck);
  levelTournamentDrafts.set(level,levelTournamentSelection(selected,visible,action));renderLevelSummary();
 });
 panel.querySelectorAll('[data-level-tournament]').forEach(b=>b.onclick=()=>{
  choose('exact:'+b.dataset.tournamentLevel,levelLabel(b.dataset.tournamentLevel),b.dataset.levelTournament);$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'});
 });
 const scrollMatches=()=>$('daily-results')?.scrollIntoView?.({block:'start',behavior:'smooth'});
 panel.querySelectorAll('[data-level-view]').forEach(b=>b.onclick=()=>{choose('exact:'+b.dataset.levelView,levelLabel(b.dataset.levelView));scrollMatches()});
 panel.querySelectorAll('[data-family-view]').forEach(b=>b.onclick=()=>{choose('family:'+b.dataset.familyView,b.dataset.familyView+' (ทุกระดับย่อย)');scrollMatches()});
 panel.querySelectorAll('[data-itf-view]').forEach(b=>b.onclick=()=>{choose('ITF','ITF ทั้งหมด');scrollMatches()});
 panel.querySelector('[data-level-clear]').onclick=()=>choose('','ทุกระดับ');
}
// Load the shared chart module without requiring a native HTML deployment.
let dailyMonitorPromise=null,dailyMonitorSequence=0;
function dailyMonitor(anchor,rows,options){
 const seq=++dailyMonitorSequence;
 if(!anchor||!anchor.insertAdjacentElement||typeof document==='undefined'||!document.createElement)return;
 let host=document.getElementById('rallybook-daily-monitor');
 if(!host){host=document.createElement('section');host.id='rallybook-daily-monitor';host.className='box';host.setAttribute('aria-live','polite');anchor.insertAdjacentElement('afterend',host)}
 if(rows===null){host.textContent='กราฟ: กำลังโหลดข้อมูลวันที่เลือก…';return}
 const draw=api=>{if(seq===dailyMonitorSequence)host.innerHTML=api.dailyHtml(api.dailyModel(rows,options),options.date)};
 if(window.RallybookMonitorCharts){draw(window.RallybookMonitorCharts);return}
 host.textContent='กำลังโหลดกราฟติดตาม…';
 if(!dailyMonitorPromise)dailyMonitorPromise=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/api/data/monitor-charts.js';
  script.onload=()=>window.RallybookMonitorCharts?resolve(window.RallybookMonitorCharts):reject(Error('missing chart module'));
  script.onerror=()=>reject(Error('chart load failed'));document.head.appendChild(script);
 }).catch(e=>{dailyMonitorPromise=null;throw e});
 dailyMonitorPromise.then(draw).catch(()=>{if(seq===dailyMonitorSequence)host.textContent='โหลดกราฟไม่สำเร็จ · ตารางข้อมูลยังใช้งานได้'});
}
const providerEvidenceFields={
 'TennisExplorer listing':{fixture:'รายการแข่งขัน',storedPair:'ราคา A/B ที่เก็บไว้',observedPair:'พบ A/B จาก listing',observedPartial:'พบราคาเพียงฝั่งเดียว',observedEmpty:'ไม่พบราคาที่ใช้ได้',observationUnknown:'ไม่มีหลักฐานการตรวจ listing'},
 'TennisExplorer detail':{boundDetail:'รายละเอียดที่ผูกกับแมตช์',surface:'พื้นสนาม',venue:'Indoor / Outdoor',round:'รอบการแข่งขัน',startCandidate:'เวลาที่รอตรวจสอบ'},
 'MoviOdds catalogue':{boundTournament:'ชื่อรายการที่ผูกกับแมตช์',identityConflict:'ตัวตนรายการขัดแย้ง'},
 'ITF reviewed crosswalk':{boundMetadata:'ข้อมูลรายการที่ตรวจสอบแล้ว',surface:'พื้นสนาม',venue:'Indoor / Outdoor',prize:'เงินรางวัล'},
 'Dated ranking publications':{boundDrawType:'หลักฐานประเภทการแข่งขันจากอันดับ'}
};
function providerEvidenceModel(report,date,snapshot,ids){
 if(!report||report.date!==date||typeof snapshot!=='string'||!Number.isFinite(Date.parse(snapshot))||report.snapshotUpdatedAt!==snapshot)return null;
 const a=report.providerEvidenceAudit;
 if(!a||!Number.isSafeInteger(a.fixtures)||a.fixtures<0||!a.providers||!Array.isArray(a.conflictingMatchIds))return null;
 const expected=new Set(ids.filter(id=>typeof id==='string'&&/^te-\d+$/.test(id)));
 if(a.fixtures!==expected.size)return null;
 const conflicts=new Set(a.conflictingMatchIds);
 if(conflicts.size!==a.conflictingMatchIds.length||[...conflicts].some(id=>!expected.has(id)))return null;
 const rows=[];
 for(const [provider,fields] of Object.entries(providerEvidenceFields)){
  for(const [key,label] of Object.entries(fields)){
   const metric=a.providers[provider]?.[key];
   if(!metric||metric.total!==a.fixtures||!Number.isSafeInteger(metric.known)||metric.known<0||!Array.isArray(metric.matchIds))return null;
   const matches=new Set(metric.matchIds);
   if(matches.size!==metric.known||metric.matchIds.length!==metric.known||[...matches].some(id=>!expected.has(id)||conflicts.has(id)))return null;
   if(provider==='ITF reviewed crosswalk'&&a.officialCrosswalkReviewed!==true&&metric.known)return null;
   rows.push({provider,key,label,known:metric.known,total:a.fixtures,pct:a.fixtures?100*metric.known/a.fixtures:null});
  }
 }
 return {date,snapshot,fixtures:a.fixtures,conflicts:conflicts.size,reviewed:a.officialCrosswalkReviewed===true,rows};
}
function providerEvidenceHTML(model){
 if(!model)return '<p>ยังไม่มีรายงานหลักฐาน Provider ที่ตรงกับชุดข้อมูลวันที่เลือก</p>';
 const number=v=>v===null?'—':v.toFixed(2)+'%';
 return '<p>วันที่ '+esc(model.date)+' · '+model.fixtures+' Match ID จาก TennisExplorer · ID ขัดแย้ง '+model.conflicts+' · Snapshot '+esc(model.snapshot)+'</p><small>จำนวนหลักฐานที่เก็บไว้ต่อจำนวน Match ID ในคลังของวันนั้น ไม่รวมแมตช์เสริม MoviOdds ไม่ใช่ uptime หรืออัตราดึงข้อมูลสำเร็จของ Provider · แต่ละแหล่งซ้อนทับกันได้ · ไม่ใช้ตัวกรองตารางรายวัน</small><div class="scroll"><table aria-label="หลักฐานข้อมูลแยกตาม Provider"><thead><tr><th>Provider / แหล่งข้อมูล</th><th>หลักฐาน</th><th>จำนวน</th><th>สัดส่วน</th></tr></thead><tbody>'+model.rows.map(r=>'<tr><td>'+esc(r.provider)+'</td><td>'+esc(r.label)+'</td><td>'+r.known+'/'+r.total+'</td><td>'+number(r.pct)+(r.pct===null?'':'<br><progress aria-label="'+esc(r.label)+'" value="'+r.pct+'" max="100"></progress>')+'</td></tr>').join('')+'</tbody></table></div>'+(model.reviewed?'':'<p>ยังไม่มีการยืนยันชุด ITF crosswalk ในรายงานนี้</p>');
}
function providerHistoryDay(date,model,provider,key,state='loaded'){
 if(state!=='loaded')return {date,state,matches:null,priced:null,coverage:null};
 const metric=model?.rows.find(r=>r.provider===provider&&r.key===key);
 // An unreviewed ITF crosswalk is unavailable, not a confirmed zero.
 if(!metric||(provider==='ITF reviewed crosswalk'&&!model.reviewed))return {date,state:'failed',matches:null,priced:null,coverage:null};
 return {date,state:'loaded',matches:metric.total,priced:metric.known,coverage:metric.pct};
}
async function providerHistoryLoad(end,days,provider,key,available,load){
 if(!Object.prototype.hasOwnProperty.call(providerEvidenceFields,provider)||!Object.prototype.hasOwnProperty.call(providerEvidenceFields[provider],key))return [];
 const dates=levelTournamentHistoryDates(end,days),out=[];
 for(let i=0;i<dates.length;i+=3){
  const batch=await Promise.all(dates.slice(i,i+3).map(async date=>{
   if(!Object.prototype.hasOwnProperty.call(available||{},date))return providerHistoryDay(date,null,provider,key,'missing');
   try{return providerHistoryDay(date,await load(date),provider,key)}
   catch{return providerHistoryDay(date,null,provider,key,'failed')}
  }));out.push(...batch);
 }
 return out;
}
function providerHistoryHTML(history,provider,key){
 const label=providerEvidenceFields[provider]?.[key]||'',summary=levelTournamentYearSummary(history);
 const pct=v=>v===null?'—':v.toFixed(2)+'%';
 const table=period=>'<div class="scroll"><table aria-label="ประวัติหลักฐาน '+esc(period)+'"><thead><tr><th>ช่วง</th><th>โหลดวัน</th><th>ไม่มีในดัชนี / รายงานไม่พร้อม</th><th>Match ID</th><th>พบหลักฐาน</th><th>สัดส่วน</th></tr></thead><tbody>'+levelTournamentHistoryPeriods(history,period).map(r=>'<tr><td>'+esc(r.key)+'</td><td>'+r.loaded+'/'+r.days+'</td><td>'+r.missing+'/'+r.failed+'</td><td>'+(r.matches??'—')+'</td><td>'+(r.priced??'—')+'</td><td>'+pct(r.coverage)+(r.coverage===null?'':'<br><progress aria-label="สัดส่วนหลักฐาน" max="100" value="'+r.coverage+'"></progress>')+'</td></tr>').join('')+'</tbody></table></div>';
 return '<section data-provider-history><strong>'+esc(provider)+' · '+esc(label)+'</strong><p>รายงานตรงกับ snapshot '+summary.loaded+'/'+summary.days+' วัน · พบหลักฐาน '+(summary.priced??'—')+'/'+(summary.matches??'—')+' · '+pct(summary.coverage)+'</p><small>สัดส่วนหลักฐานที่เก็บไว้ ถ่วงน้ำหนักตาม Match ID รายวันของรายงานที่ตรวจสอบได้ ไม่ใช่อัตราสำเร็จของ API · รายงานขาด/ไม่ตรง snapshot หรือ ITF ยังไม่ตรวจสอบ ไม่นับเป็น 0 · ไม่มีเป้าหมาย 90% สำหรับทุกตัวชี้วัด · แมตช์เลื่อนวันอาจนับหลายวัน</small><h4>รายวัน</h4>'+table('day')+'<h4>รายสัปดาห์</h4>'+table('week')+'<h4>รายเดือน</h4>'+table('month')+'</section>';
}
function providerHistoryControl(host,date,data,seq){
 const controls=document.createElement('div');controls.innerHTML='<details><summary>ประวัติหลักฐาน Provider ย้อนหลัง</summary><label>แหล่งข้อมูล <select data-provider-history-source>'+Object.keys(providerEvidenceFields).map(p=>'<option value="'+esc(p)+'">'+esc(p)+'</option>').join('')+'</select></label> <label>หลักฐาน <select data-provider-history-field></select></label> <select aria-label="จำนวนวันย้อนหลัง" data-provider-history-days><option value="7">7 วัน</option><option value="30">30 วัน</option></select> <button type="button" data-provider-history-load>โหลดประวัติ</button><div data-provider-history-result aria-live="polite">เลือกแหล่งข้อมูลและตัวชี้วัด</div></details>';
 host.appendChild(controls);
 const source=controls.querySelector('[data-provider-history-source]'),field=controls.querySelector('[data-provider-history-field]'),days=controls.querySelector('[data-provider-history-days]'),button=controls.querySelector('[data-provider-history-load]'),result=controls.querySelector('[data-provider-history-result]');
 const reset=()=>{result.textContent='เลือกแล้ว กดโหลดประวัติ'};
 const fields=()=>{field.innerHTML=Object.entries(providerEvidenceFields[source.value]||{}).map(([k,label])=>'<option value="'+esc(k)+'">'+esc(label)+'</option>').join('');reset()};
 source.onchange=fields;field.onchange=reset;days.onchange=reset;fields();
 button.onclick=async()=>{
  const p=source.value,k=field.value,n=Number(days.value);button.disabled=true;result.textContent='กำลังโหลดคลังรายงาน…';
  try{
   const history=await providerHistoryLoad(date,n,p,k,index?.dates,async day=>{
    if(!cachedDays.has(day))cachedDays.set(day,get('daily/dates/'+day+'.json').catch(e=>{cachedDays.delete(day);throw e}));
    const archived=day===date?data:await cachedDays.get(day);
    if(!Array.isArray(archived?.matches))return null;
    const report=await get('daily/quality/'+day+'.json');
    return providerEvidenceModel(report,day,archived.updatedAt,archived.matches.map(r=>r[0]));
   });
   if(seq===renderSeq&&value('daily-date')===date&&result.isConnected&&source.value===p&&field.value===k&&Number(days.value)===n)result.innerHTML=providerHistoryHTML(history,p,k);
  }catch{if(seq===renderSeq&&result.isConnected)result.textContent='โหลดประวัติไม่สำเร็จ'}
  finally{if(button.isConnected)button.disabled=false}
 };
}
function dailySourceHealthModel(report,date,snapshot,sourceIndex,now=Date.now()){
 const day=report?.days?.find?.(d=>d?.date===date);
 if(report?.auditState!=='checked'||day?.state!=='checked'||!snapshot?.updatedAt||day.snapshotUpdatedAt!==snapshot.updatedAt||
    !Array.isArray(snapshot.matches)||day.matches!==new Set(snapshot.matches.map(r=>r[0])).size)return {state:'unavailable',date};
 const stamp=Date.parse(report.generatedAt),sourceStamp=Date.parse(report.fixtureSourceUpdatedAt);
 const age=now-sourceStamp,auditAge=now-stamp;
 const fresh=Number.isFinite(age)&&age>=0&&age<=3600000&&Number.isFinite(auditAge)&&auditAge>=0&&auditAge<=3600000&&
  report.fixtureSourceUpdatedAt===sourceIndex?.lastSuccessAt&&sourceIndex?.currentSourceState!=='retained_unverified'&&
  sourceIndex?.verifiedThrough===new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const columns=Object.entries(day.columns||{}).map(([field,c])=>{
  const change=day.beforeAfter?.columns?.[field],persistent=day.persistentColumnGaps?.[field];
  return {field,state:c.state,known:c.known,eligible:c.eligible,pct:c.pct,shortfall:c.shortfall90,
   delta:change?.state==='comparable'?change.deltaPercentagePoints:null,
   regressed:change?.state==='comparable'?change.regressed:null,
   persistent24:persistent?.thresholdCounts?.['24']??null};
 });
 return {state:fresh?'fresh':'stale',date,generatedAt:report.generatedAt,sourceUpdatedAt:report.fixtureSourceUpdatedAt,
  quality:day.dataQualityVerification?.state||'unavailable',matches:day.matches,columns};
}
function dailySourceHealthHTML(model){
 if(model.state==='unavailable')return '<p>ยังไม่มีรายงาน Coverage ที่ตรงกับชุดข้อมูลของวันที่เลือก</p>';
 const n=v=>Number.isFinite(v)?esc(v):'—',pct=v=>Number.isFinite(v)?esc(v.toFixed(2))+'%':'—';
 const names={met:'ผ่านเป้าหมาย',below_target:'ต่ำกว่า 90%',not_applicable:'ไม่เข้าเงื่อนไข',unavailable:'ยังไม่ยืนยัน'};
 return '<p><strong>'+(model.state==='fresh'?'ต้นทางและรายงานอยู่ในรอบ 60 นาที':'⚠ ต้นทางหรือรายงานเก่า / ยังไม่ยืนยันรอบใหม่')+'</strong> · '+esc(model.matches)+' แมตช์หลัก</p>'+
 '<p>ต้นทางล่าสุด '+esc(model.sourceUpdatedAt||'—')+' · รายงาน '+esc(model.generatedAt||'—')+' · ตรวจความสอดคล้อง '+esc(model.quality)+'</p>'+
 '<p class="hint">ขอบเขตแมตช์หลักทั้งหมดของวันที่เลือก ไม่ใช่เฉพาะตัวกรองหรือแมตช์เสริม · Δ เทียบ Match ID เดียวกัน · ขาด 24 ชม. นับจากหลักฐานต่อเนื่อง</p>'+
 '<div style="overflow:auto"><table><thead><tr><th>Column</th><th>มี / ทั้งหมด</th><th>Coverage</th><th>ขาดจาก 90%</th><th>Δ (pp)</th><th>ข้อมูลหายเพิ่ม</th><th>ขาด ≥24 ชม.</th><th>สถานะ</th></tr></thead><tbody>'+
 model.columns.map(c=>'<tr><td>'+esc(c.field)+'</td><td>'+n(c.known)+' / '+n(c.eligible)+'</td><td>'+pct(c.pct)+'</td><td>'+n(c.shortfall)+'</td><td>'+n(c.delta)+'</td><td>'+n(c.regressed)+'</td><td>'+n(c.persistent24)+'</td><td>'+esc(names[c.state]||c.state)+'</td></tr>').join('')+'</tbody></table></div>';
}
function dailySourceHealthPanel(date,data,seq){
 const anchor=$('daily-counts');if(!anchor)return;
 let host=$('tennis-source-health');
 if(!host){host=document.createElement('details');host.id='tennis-source-health';host.className='box';anchor.insertAdjacentElement('afterend',host)}
 host.innerHTML='<summary>สถานะต้นทางและ Coverage ทุก Column · '+esc(date)+'</summary><div aria-live="polite">เปิดเพื่อโหลดรายงานตรวจสอบ 90%</div>';
 const result=host.querySelector('div');let requested=false;
 const load=async()=>{
  if(requested||!host.open)return;requested=true;result.textContent='กำลังโหลดรายงาน…';
  try{
   const report=await get('daily/auto-column-coverage.json');
   if(seq===renderSeq&&value('daily-date')===date&&result.isConnected)result.innerHTML=dailySourceHealthHTML(dailySourceHealthModel(report,date,data,index));
  }catch{if(seq===renderSeq&&result.isConnected){result.textContent='โหลดรายงานไม่สำเร็จ · ปิดแล้วเปิดใหม่เพื่อลองอีกครั้ง';requested=false}}
 };
 host.ontoggle=()=>{if(!host.open)requested=false;else load()};if(host.open)load();
}
function providerEvidencePanel(date,data,seq){
 const anchor=$('daily-counts');if(!anchor)return;
 let host=$('tennis-provider-evidence');
 if(!host){host=document.createElement('details');host.id='tennis-provider-evidence';host.className='box';anchor.insertAdjacentElement('afterend',host)}
 host.innerHTML='<summary>หลักฐานข้อมูลแยกตาม Provider · '+esc(date)+'</summary><div data-provider-evidence-result aria-live="polite">เปิดเพื่อโหลดรายงานคุณภาพของวันที่เลือก</div>';
 const result=host.querySelector('[data-provider-evidence-result]');
 let requested=false;
 const load=async()=>{
  if(requested||!host.open)return;requested=true;
  result.textContent='กำลังโหลดรายงาน…';
  try{
   if(!Array.isArray(data?.matches)||!data.updatedAt)throw Error('missing snapshot');
   const report=await get('daily/quality/'+date+'.json');
   if(seq===renderSeq&&value('daily-date')===date&&result.isConnected)result.innerHTML=providerEvidenceHTML(providerEvidenceModel(report,date,data.updatedAt,data.matches.map(r=>r[0])));
  }catch{if(seq===renderSeq&&result.isConnected)result.textContent='ยังไม่มีรายงานคุณภาพที่ตรงกับวันที่เลือก หรือโหลดรายงานไม่สำเร็จ'}
 };
 providerHistoryControl(host,date,data,seq);
 host.ontoggle=load;if(host.open)load();
}
let dailySummaryRows=null,dailyRenderedRows=null;
function careerHighPatchPlan(rows,slots){
 if(!Array.isArray(rows))return null;
 const expected=rows.reduce((n,r)=>n+(r.supplemental?0:2),0);
 if(slots.length!==expected)return null;
 const seen=new Set(),plan=[];
 for(const slot of slots){
  const raw=slot.dataset.dailyHighRow,side=slot.dataset.dailyHighSide;
  if(!/^\d+$/.test(raw||'')||!['a','b'].includes(side))return null;
  const i=Number(raw),r=rows[i],key=i+':'+side;
  if(!r||r.supplemental||!r[side]||seen.has(key))return null;
  seen.add(key);plan.push({slot,row:r,side});
 }
 return plan;
}
function refreshRenderedCareerHigh(){
 const host=$('daily-results'),coverage=$('daily-career-high-coverage');
 if(!host||!coverage||!dailyRenderedRows||dailyRenderedRows.some(r=>r.supplemental&&[r.a,r.b].some(p=>(p.members||[p]).some(m=>m.url))))return false;
 const plan=careerHighPatchPlan(dailyRenderedRows,[...host.querySelectorAll('[data-daily-high-row][data-daily-high-side]')]);
 if(!plan)return false;
 // Update only Career High spans; normal ranks, odds, scroll and expanded match details stay intact.
 for(const {slot,row,side} of plan){
  const html=highestRank(row[side],row.discipline,row.event.gender);
  if(slot.innerHTML!==html)slot.innerHTML=html;
 }
 const report=dailyCareerHighCoverage(dailyRenderedRows),open=coverage.open;
 coverage.outerHTML=dailyCareerHighCoverageHTML(report);
 const next=$('daily-career-high-coverage');if(next)next.open=open;
 return true;
}
function needsDailySummary(previous,rows,panel){return previous!==rows||!panel}
// Use the small per-day fixture index, not the careers archive, for navigation.
function tennisHorizon(dir,today,selected){
 const sources=dir?.sources||{},days=dir?.liveDays||{};
 const dates=new Set([today,...Object.keys(days),...Object.keys(sources)]);
 const limit=dir?.outlookDays===90?90:30;
 const next=new Date(Date.parse(today)+86400000).toISOString().slice(0,10);
 dates.add(next);
 return [...dates].sort().filter(d=>/^20\d\d-\d\d-\d\d$/.test(d)&&d>=today&&Date.parse(d)-Date.parse(today)<=limit*86400000&&new Date(d).toISOString().slice(0,10)===d).map(d=>{
  const info=days[d],n=info?.matches;
  const facts=[];
  if(Number.isSafeInteger(info?.scheduled)&&info.scheduled>0)facts.push('กำหนดแข่ง '+info.scheduled);
  if(Number.isSafeInteger(info?.interrupted)&&info.interrupted>0)facts.push('เลื่อน/ยกเลิก '+info.interrupted);
  if(Number.isSafeInteger(info?.teamTies)&&info.teamTies>0)facts.push('รวมประเภททีม '+info.teamTies);
  const label=d===today?'วันนี้':d===next?'พรุ่งนี้':d.slice(8)+'/'+d.slice(5,7)+(d.slice(0,4)!==today.slice(0,4)?'/'+d.slice(0,4):'');
  return '<a href="index.html?section=daily&amp;day='+d+'" '+(d===selected?'aria-current="date"':'')+'><strong>'+label+'</strong><small>'+(Number.isSafeInteger(n)&&n>0?n+' คู่ในตารางหลัก':sources[d]?.odds?'มีรายการจากราคา':'รอยืนยัน')+'</small>'+
   (facts.length?'<small>'+facts.join(' · ')+'</small>':'')+'</a>';
 }).join('');
}
function playerKey(p){
 return !p?.profileIssue&&supplementProfile.test(p?.url||'')?p.url.split('/')[4]:null;
}
function priorMeetings(r,fixtures,now=Date.now()){
 const width=r.discipline==='singles'?1:r.discipline==='doubles'?2:0;
 const groups=[r.a,r.b].map(side=>(side.members||[side]).map(playerKey));
 const ids=groups.flat(),cut=Math.min(now,Date.parse(r.start));
 if(!width||!['men','women','mixed'].includes(r.event.gender)||!Number.isFinite(cut)||groups.some(g=>g.length!==width)||ids.some(x=>!x)||new Set(ids).size!==ids.length)return null;
 const team=members=>[...members].sort().join('|'),[a,b]=groups.map(team),seen=new Map();
 for(const [key,x] of Object.entries(fixtures||{})){
  const result=x.result,start=Date.parse(x.start),checked=Date.parse(result?.at);
  if(!result||![1,2].includes(result.winner)||!(start<=checked&&checked<cut)||x.gender!==r.event.gender||
     x.ids?.length!==ids.length||x.ids.some(id=>!id)||key===r.date+'|'+r.id)continue;
  const left=team(x.ids.slice(0,width)),right=team(x.ids.slice(width));
  if(!((a===left&&b===right)||(a===right&&b===left)))continue;
  const winner=a===left?result.winner:3-result.winner;
  // A duplicate timestamp for this pairing cannot be counted twice.
  seen.set(start,seen.has(start)?null:{date:x.date,title:x.title,winner,source:result.source});
 }
 return [...seen.entries()].sort((x,y)=>y[0]-x[0]).map(x=>x[1]).filter(Boolean);
}
function tennisPricePairs(row,doc,now=Date.now()){
 const id=row.priceInfo?.fixtureSourceId||row.id,proof=row.priceInfo?.fixtureSourceId?row.priceInfo.origin:row;
 if(doc?.date!==row.date||doc.sport!=='tennis'||!Array.isArray(doc.records)||!proof||!id?.startsWith('mo-tennis-'))return [];
 const kickoff=Date.parse(proof.start),byTime=new Map();
 for(const q of doc.records){
  const time=Date.parse(q.quotedAt),checked=Date.parse(q.checkedAt);
  if(q.matchId!==id||q.market!=='moneyline'||q.provider!=='MoviOdds'||!q.bookmaker||q.unit!=='winner'||
     !['A','B'].includes(q.selection)||!Number.isFinite(q.price)||q.price<=1||
     q.a!==(proof.a?.displayName||proof.a?.name||proof.a)||q.b!==(proof.b?.displayName||proof.b?.name||proof.b)||
     q.source!=='https://moviodds.com/odds?sport=tennis'||!q.sourceMatchId||!id.startsWith('mo-tennis-'+q.sourceMatchId+'-')||
     !(time<=checked&&checked<=now)||![q.quotedAt,q.checkedAt].every(t=>/(Z|[+-]\d\d:\d\d)$/.test(t)))continue;
  const pre=q.period==='match'&&['source_display','prematch'].includes(q.phase)&&checked<kickoff;
  const live=q.period==='match-inplay'&&['live','inplay'].includes(q.phase)&&time>=kickoff;
  if(!pre&&!live)continue;
  const phase=pre?'Pre-Match':'In-Play',key=JSON.stringify([phase,q.bookmaker,time,checked]);
  const item=byTime.get(key)||{phase,book:q.bookmaker,time};
  const side=proof.reversed?(q.selection==='A'?'B':'A'):q.selection;
  if(item[side]!=null&&item[side]!==q.price)item.conflict=true;
  item[side]=q.price;byTime.set(key,item);
 }
 const quotes=new Map();
 for(const x of byTime.values()){
  if(x.conflict||!x.A||!x.B)continue;
  const key=JSON.stringify([x.phase,x.book,x.time]),prior=quotes.get(key);
  if(prior&&(prior.A!==x.A||prior.B!==x.B))prior.conflict=true;
  else if(!prior)quotes.set(key,x);
 }
 return [...quotes.values()].filter(x=>!x.conflict).sort((a,b)=>b.time-a.time);
}
function researchButton(r){
 return '<button type="button" class="tennis-study" data-tennis-study="'+esc(r.id)+'">อันดับ · H2H · ราคา</button>';
}
function openTennisStudy(row){
 const dialog=document.createElement('dialog');
 dialog.className='tennis-reader';
 const members=s=>s.members||[s],names=s=>members(s).map(p=>p.name||p.displayName).join(' / ');
 dialog.setAttribute('aria-label','ข้อมูลการแข่งขัน');
 dialog.innerHTML='<form method="dialog"><button aria-label="ปิด">ปิด ×</button></form><small>'+esc(row.date)+' · '+esc(row.time||'รอเวลา')+' เวลาไทย · '+esc(row.event.title)+'</small><h2>'+esc(names(row.a))+' vs '+esc(names(row.b))+'</h2>'+
 '<nav aria-label="ข้อมูลคู่แข่งขัน"><button>อันดับและคะแนน</button><button>H2H</button><button>Pre-Match / In-Play</button></nav><section aria-live="polite"></section>';
 document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 const host=dialog.querySelector('section'),buttons=[...dialog.querySelectorAll('nav button')];
 let seq=0;
 async function show(i){
  const token=++seq;
  buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
  if(row.teamTie&&i!==2){
   host.textContent=i===0?'การแข่งขันประเภททีม · ไม่ใช้อันดับบุคคลแทนอันดับทีม':
    'ยังไม่มีประวัติการพบกันที่ยืนยันรหัสทีมทั้งสองฝั่ง';
   return;
  }
  if(i===0){
   const profiles=[row.a,row.b].map((s,side)=>'<article><strong>ฝั่ง '+(side?'B':'A')+'</strong>'+members(s).map(p=>{
    const tour=p.profileTour||row.event.gender,draw=row.discipline,rank=p.localRank;
    const link=supplementGender.includes(tour)&&['singles','doubles'].includes(draw)&&playerKey(p)?'<a href="players.html?'+esc(new URLSearchParams({type:tour+'-'+draw,q:p.name||p.displayName,week:supplementWeek(rank?.date||row.date)}))+'">เทียบอันดับรายสัปดาห์ ↗</a>':'';
    return '<p>'+dailyMemberHTML(p,row.date,tour,draw)+'</p><p>'+supplementalRankHTML(p,draw,tour)+'</p>'+
      (Number.isSafeInteger(rank?.points)&&rank.points>=0?'<p>'+rank.points.toLocaleString()+' คะแนน · '+esc(rank.date)+'</p>':'')+link;
   }).join('<hr>')+'</article>');
   host.innerHTML='<div class="tennis-sides">'+profiles.join('')+'</div><p>สกอร์ A–B · '+esc(row.finalResult?.line||row.liveSnapshot?.line||row.score||'ยังไม่มีผลยืนยัน')+'</p>';
  }else if(i===1){
   const history=priorMeetings(row,index?.tennisProfiles?.fixtures);
   host.innerHTML=history?.length?'<h3>พบกัน '+history.length+' ครั้ง · A ชนะ '+history.filter(x=>x.winner===1).length+' · B ชนะ '+history.filter(x=>x.winner===2).length+'</h3>'+
    history.map(x=>'<p><a href="index.html?section=daily&amp;day='+esc(x.date)+'">'+esc(x.date)+'</a> · '+esc(x.title)+' · '+(x.winner===1?'A':'B')+' ชนะ · '+esc(x.source)+'</p>').join(''):
    '<p>'+(history?'ยังไม่พบผลพบกันก่อนแข่งในคลังรายวันที่ตรวจได้':'ยังยืนยันรหัสผู้เล่นหรือเวลาแข่งขันได้ไม่ครบ')+'</p>';
   host.innerHTML+='<small>เฉพาะผลที่ยืนยันก่อนเริ่มแมตช์นี้ในคลังรายวัน แยกเดี่ยว คู่ และสมาชิกของแต่ละทีม</small>';
  }else{
   const id=row.priceInfo?.fixtureSourceId||row.id;
   if(!id?.startsWith('mo-tennis-')){host.textContent='ไม่มีรหัสราคาที่จับคู่ได้พร้อมหลักฐานช่วงราคา';return}
   host.textContent='กำลังอ่านประวัติราคา…';
   const path='odds-history/tennis/'+row.date+'.json.gz';
   const doc=await supplementRead(path,()=>window.RallybookHubCore.get(path));
   if(token!==seq||!dialog.open)return;
   const pairs=tennisPricePairs(row,doc);
   const block=phase=>{
    const list=pairs.filter(x=>x.phase===phase);
    return '<article><strong>'+phase+'</strong>'+(list.length?list.map(x=>'<p>'+esc(x.book)+' · '+esc(dailyEvidenceDate.format(new Date(x.time)))+'<br><b>A '+x.A.toFixed(2)+' &nbsp; B '+x.B.toFixed(2)+'</b></p>').join(''):'<p>ไม่มีราคาคู่ที่ยืนยันช่วงได้</p>')+'</article>';
   };
   host.innerHTML='<p>MoviOdds · ราคาผู้ชนะที่บันทึกไว้ตามเวลาไทย</p>'+(doc?'<div class="tennis-sides">'+block('Pre-Match')+block('In-Play')+'</div>':'<p>โหลดคลังราคาของวันนี้ไม่ได้</p>')+
    '<p><a href="odds-history.html?'+esc(new URLSearchParams({sport:'tennis',date:row.date,id}))+'">ประวัติราคาและส่งออกตามฝั่งต้นทาง ↗</a></p>';
  }
 }
 buttons.forEach((b,i)=>b.onclick=()=>show(i));dialog.showModal();show(0);
}

function drawDaily(){
 setupEntryPreview();
 const horizon=$('tennis-horizon');
 if(horizon)horizon.innerHTML=tennisHorizon(index?.tennisProfiles,TODAY,value('daily-date'));
 const root=$('daily-results');
 if(root)root.onclick=e=>{
  const id=e.target.closest('[data-tennis-study]')?.dataset.tennisStudy||e.target.closest('[data-rank-study]')?.dataset.rankStudy;
  if(!id)return;
  const candidates=dailyRenderedRows.filter(r=>r.id===id);
  if(candidates.length===1)openTennisStudy(candidates[0]);
 };
 const live=liveTennisDailySummary(lastRows),host=$('daily-live-source-summary');if(host)host.innerHTML=live;if(needsDailySummary(dailySummaryRows,lastRows,$('daily-level-summary'))){renderLevelSummary();dailySummaryRows=lastRows}const shown=sortDaily(filterRows(lastRows.map(r=>r.supplemental?bindDailyProfiles(r):r)),value('daily-sort'));$('daily-counts').innerHTML='<strong>'+shown.length.toLocaleString()+' แมตช์</strong> · '+new Set(shown.map(r=>r.event.groupKey||r.event.url)).size+' ทัวร์นาเมนต์ · มีราคาสองฝั่ง '+shown.filter(r=>r.prices?.every(x=>x>1)).length+' แมตช์ · จาก '+lastRows.length+' แมตช์ในวันที่เลือก'+(lastRows.some(r=>r.provider==='MoviOdds')?' · MoviOdds เสริม '+lastRows.filter(r=>r.provider==='MoviOdds').length+' แมตช์':'')+(!host?live:'')+(value('daily-date')===TODAY?' · <a href="/api/data/daily/tennis-match-quality.json" target="_blank" rel="noopener">คุณภาพข้อมูลทุกแมตช์วันนี้</a>':'')+dailyPrizeCourtCoverageHTML(shown);$('daily-results').innerHTML=($('daily-results').dataset.dailyLoadComplete==='false'?'<p id="daily-overlay-loading" class="hint">กำลังตรวจข้อมูลแมตช์เสริม · แสดงข้อมูลที่โหลดได้ก่อน</p>':'')+dailyRankReviewHTML(shown)+table(shown,null,true)+liveDailyFieldCoverageHTML(shown)+dailyCareerHighCoverageHTML(dailyCareerHighCoverage(shown));dailyRenderedRows=shown;profileLinkSummary(root,shown);focusDailyFixture(root);dailyMonitor($('daily-counts'),shown,{date:value('daily-date'),freshness:true,fixtureCheckedAt:r=>r.verification?.checkedAt,providerLabel:r=>r.supplemental?(r.provider||'MoviOdds'):'TennisExplorer',priceSupported:true,priceState:r=>tournamentPriceState(r,true,false),groupLabel:r=>r.event?.title,groupKey:r=>r.event?.url});sync()}
function calendarMissing(e){return ['startDate','endDate','surface','venue','prize','currency','gender'].filter(k=>!e[k]).concat(e.hostName||e.country?[]:['hostName']).concat(e.locationBasis==='historical_location'?['countryVerification']:[])}
function renderCalendar(){
 if(!calendar){showCalendar();return}
 const g=value('calendar-gender'),level=value('calendar-level'),q=searchKey(value('calendar-search')),start=value('calendar-from')||TODAY;
 const week=new Date(start+'T12:00:00Z');week.setUTCDate(week.getUTCDate()-((week.getUTCDay()+6)%7));const monday=week.toISOString().slice(0,10);
 const rows=calendar.events.map(e=>({...e,level:dailyLevel(e)})).filter(e=>(e.endDate||e.startDate||e.date)>=monday&&(!g||e.gender===g)&&(!level||levelMatches(e.level||'',level))&&(!q||searchKey(e.title+' '+country(e.country||e.hostName)).includes(q)));
 const missing=rows.filter(e=>calendarMissing(e).length).length;
 $('calendar-counts').textContent=rows.length+' รายการ · ยังมีรายละเอียดรอยืนยัน '+missing+' รายการ · ตรวจล่าสุด '+(calendar.verifiedAt?new Date(calendar.verifiedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):calendar.asOf);
 const fields={countryVerification:'ประเทศของรายการนี้',startDate:'วันเริ่มจริง',endDate:'วันจบ',hostName:'ประเทศ',surface:'พื้นสนาม',venue:'ในร่ม/กลางแจ้ง',prize:'เงินรางวัล',currency:'สกุลเงิน',gender:'ชาย/หญิง'};
 $('calendar-results').innerHTML=rows.length?'<div class="scroll"><table class="calendar-table"><thead><tr><th>เริ่มบันทึกข้อมูล</th><th>วันเริ่มแข่ง–วันจบ</th><th>ทัวร์นาเมนต์ / ประเทศ</th><th>ชาย / หญิง / ระดับ</th><th>คอร์ต / พื้นสนาม</th><th>เงินรางวัลรวม</th><th>การตรวจสอบ / แหล่งข้อมูล</th></tr></thead><tbody>'+rows.map(e=>{
 const missing=calendarMissing(e).map(k=>fields[k]||k);
 return '<tr><td>'+esc(e.firstRecordedAt?new Date(e.firstRecordedAt).toLocaleDateString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่มีวันที่บันทึก')+'<small>วันที่เริ่มบันทึกในเว็บไซต์</small></td><td>'+(e.startDate?esc(e.startDate):'สัปดาห์เริ่ม '+esc(e.date)+'<small>รอวันเริ่มที่ยืนยัน</small>')+'<br>ถึง '+esc(e.endDate||'ยังไม่ยืนยันวันจบ')+(e.endDateBasis==='published_final'?'<small>ยืนยันจากวันนัดชิงที่แข่งแล้ว</small>':'')+'</td><td><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a><small>'+esc(country(e.country||e.hostName))+'</small>'+(e.locationBasis==='historical_location'?'<small>อ้างอิงสถานที่จากคลัง · รอยืนยันรายการนี้</small>':'')+'</td><td>'+esc(e.gender==='men'?'ชาย':e.gender==='women'?'หญิง':'รอยืนยัน')+'<small>'+esc(levelLabel(e.level)||'ยังไม่ระบุระดับ')+'</small></td><td>'+esc(surfaceNames[e.surface]||'ยังตรวจสอบพื้นสนามไม่ได้')+'<small>'+esc(e.venue==='I'?'ในร่ม':e.venue==='O'?'กลางแจ้ง':'รอยืนยันในร่ม/กลางแจ้ง')+'</small></td><td>'+money(e)+'</td><td>'+(missing.length?'รอยืนยัน: '+esc(missing.join(', ')):'รายละเอียดครบตามแหล่งอ้างอิง')+'<small><a href="'+esc(e.metadataSource||e.calendarSource||e.url)+'" target="_blank" rel="noopener">ตรวจสอบต้นทาง ↗</a></small></td></tr>';
 }).join('')+'</tbody></table></div>':'<p class="empty-state">ยังไม่พบรายการตามตัวเลือกในชุดข้อมูล</p>';
}
function freshnessLabel(i,now=Date.now()){
 const stamp=i?.lastSuccessAt,parsed=typeof stamp==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(stamp)?Date.parse(stamp):NaN;
 const age=now-parsed,valid=Number.isFinite(age)&&age>=0;
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const through=typeof i?.verifiedThrough==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(i.verifiedThrough)?i.verifiedThrough:null;
 const fresh=valid&&age<=3600000&&through===today&&i?.currentSourceState!=='retained_unverified';
 const time=valid?new Date(parsed).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่ยืนยัน';
 const elapsed=valid?' · อายุข้อมูล '+Math.floor(age/60000).toLocaleString('th-TH')+' นาที':'';
 const warning=!valid?' · ⚠ ยังไม่มีเวลาสำเร็จจากต้นทางที่ตรวจสอบได้':through!==today?' · ⚠ ยังไม่ยืนยันข้อมูลของวันนี้':i?.currentSourceState==='retained_unverified'?' · ⚠ รอบล่าสุดยังไม่ยืนยันต้นทาง':!fresh?' · ⚠ ข้อมูลเกินรอบอัปเดต 60 นาที กรุณาดูสถานะอัปเดต':' · ตรวจผลตามหลักฐานต้นทาง';
 return 'TennisExplorer (คลังย้อนหลัง) · ข้อมูลที่ดึงได้ '+Object.keys(i?.dates||{}).length+' วัน · ตรวจข้อมูลต้นทางสำเร็จล่าสุด '+time+' เวลาไทย · ครอบคลุมวันที่ '+(through||'ยังไม่ยืนยัน')+elapsed+warning;
}
async function init(){if(initialized)return;initialized=true;TODAY=bangkokDay();try{await ensure(value('section-select')==='daily'?(new URLSearchParams(location.search).get('day')||TODAY):undefined);const broad=['UTR Series','Grand Slam','ATP Challenger','WTA Challenger','ITF','Junior','College','Team competition','Olympics','Exhibition','Wheelchair'];const tiers=['ATP 250','ATP 500','ATP 1000','ATP Finals','WTA 250','WTA 500','WTA 1000','WTA Finals','WTA 125'];addLevelOptions($('daily-level'),[...broad,...tiers]);addLevelOptions($('calendar-level'),[...broad,...tiers]);$('daily-date').value=new URLSearchParams(location.search).get('day')||TODAY;$('calendar-from').value=TODAY;$('daily-range').textContent=freshnessLabel(index);const query=new URLSearchParams(location.search);pendingDailyLevel=query.get('daily_level')||'';$('daily-status').add(new Option('สถานะอื่น ๆ (ถอนตัว / เลื่อน / ยกเลิก)','other'));$('daily-search').value=query.get('daily_q')||'';for(const k of ['gender','level','discipline','status','surface','sort']){const v=query.get('daily_'+k);if(v&&[...$('daily-'+k).options].some(o=>o.value===v)){$('daily-'+k).value=v;if(k==='level')pendingDailyLevel=''}}const dates=Object.keys(index.dates);$('daily-date').min=dates[0];$('daily-date').onchange=()=>selectDailyDate(value('daily-date'));for(const key of ['gender','level','discipline','status','surface','sort'])$('daily-'+key).onchange=()=>{if(key==='level')pendingDailyLevel='';drawDaily()};$('daily-search').oninput=drawDaily;

 $('events-all').onclick=()=>{selectedEvents=null;eventOptions();drawDaily()};
 $('events-none').onclick=()=>{selectedEvents=new Set();eventOptions();drawDaily()};for(const key of ['gender','level','from'])$('calendar-'+key).onchange=renderCalendar;$('calendar-search').oninput=renderCalendar;for(const [id,offset] of [['daily-prev',-1],['daily-next',1]])$(id).onclick=()=>{const d=new Date(value('daily-date')+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+offset);selectDailyDate(d.toISOString().slice(0,10))};$('daily-today').onclick=()=>selectDailyDate(bangkokDay(),true);if(value('section-select')==='daily')renderDaily();else if(value('section-select')==='tournaments')showCalendar()}catch{initialized=false;$('daily-results').textContent='โหลดข้อมูลรายวันไม่สำเร็จ โปรดโหลดหน้าใหม่'}}
// Avoid full-board refresh storms when switching browser tabs or returning focus.
const DAILY_AUTO_REFRESH_MS=120000;
let refreshingDaily=false,lastDailyAutoCheck=null;
function dailyAutoRefreshDue(now,last){return last===null||now<last||now-last>=DAILY_AUTO_REFRESH_MS}
function usableDailyDirectory(next,prior){
 const map=value=>value&&typeof value==='object'&&!Array.isArray(value);
 if(!map(next)||typeof next.version!=='string'||!next.version)return false;
 // Empty or malformed maps in a partial release cannot invalidate real links.
 return ['byId','byName'].every(k=>map(next[k])&&
  (Object.keys(next[k]).length||!Object.keys(prior?.[k]||{}).length));
}
async function refreshDailyAssets(now=Date.now()){
 if(document.hidden||value('section-select')!=='daily')return;
 const rollover=dailyRolloverDue(now);
 if(refreshingDaily||$('daily-results')?.dataset.dailyLoadComplete==='false'){
  // A pre-midnight request may still be waiting. Supersede it only when
  // following Today. The render sequence discards its late response.
  if(rollover&&index)return selectDailyDate(bangkokDay(now),true);
  return;
 }
 if(!rollover&&!dailyAutoRefreshDue(now,lastDailyAutoCheck))return;
 const seq=renderSeq;
 refreshingDaily=true;lastDailyAutoCheck=now;TODAY=bangkokDay(now);
 try{
  const signal=typeof AbortSignal!=='undefined'?AbortSignal.timeout?.(30000):undefined;
  const previousIndex=index,latest=await get('daily/index.json',signal);
  if(seq!==renderSeq||value('section-select')!=='daily')return;
  if(!latest?.dates||typeof latest.updatedAt!=='string'||!Number.isFinite(Date.parse(latest.updatedAt)))throw Error('Invalid daily index');
  // A partial publication is not proof that a stored profile disappeared.
  if(Date.parse(latest.updatedAt)<Date.parse(previousIndex?.updatedAt))throw Error('Older daily index');
  const priorProfiles=previousIndex?.tennisProfiles;
  if(priorProfiles?.version&&!usableDailyDirectory(latest.tennisProfiles,priorProfiles))
   latest.tennisProfiles=priorProfiles;
  // An unchanged index alone cannot prove independent odds/profile assets are unchanged.
  // Retain the board, but still check both supplement and profile on the normal refresh cycle.
  if(previousIndex&&previousIndex.updatedAt===latest.updatedAt&&previousIndex.lastSuccessAt===latest.lastSuccessAt){
   if(previousIndex.tennisProfiles?.version!==latest.tennisProfiles?.version){
    supplementRequests.clear();calendarReady=null;
   }
   index=latest;refreshCareerHigh();$('daily-range').textContent=freshnessLabel(index);
   if(rollover)return await selectDailyDate(TODAY,true);
   // A live board can arrive independently of the archive index.
   if(retryDailyPrimary||lastLoadedDailyDate!==value('daily-date'))return await renderDaily();
   // A profiles-only publication must rebind even unchanged fixtures. Reuse
   // the current board and the same scheduled reads.
   if(previousIndex.tennisProfiles?.version!==latest.tennisProfiles?.version&&lastRows.length)drawDaily();
   await refreshDailySupplement();return;
  }
  // Invalidate old shards before prefetching, reuse this exact index.
  ready=null;registryReady=null;upcomingReady=null;calendarReady=null;cachedDays.clear();supplementRequests.clear();
  await ensure(rollover?TODAY:value('daily-date'),latest);
  if(seq!==renderSeq||value('section-select')!=='daily')return;
  $('daily-range').textContent=freshnessLabel(index);
  if(rollover)await selectDailyDate(TODAY,true);
  else await renderDaily();
 }catch{
  if(seq!==renderSeq||value('section-select')!=='daily')return;
  // A failed index read must not leave yesterday's board under today's date.
  if(rollover&&index)await selectDailyDate(TODAY,true);
  $('daily-range').textContent='ตรวจอัปเดตไม่สำเร็จ · ระบบจะลองใหม่อัตโนมัติ';
 }finally{refreshingDaily=false}
}
setInterval(()=>refreshDailyAssets(),DAILY_AUTO_REFRESH_MS);window.addEventListener('focus',()=>refreshDailyAssets());
document.addEventListener?.('visibilitychange',()=>{if(!document.hidden)refreshDailyAssets()});
function dailySupplementSignature(rows){
 return JSON.stringify(rows.filter(r=>r.supplemental).map(r=>[r.id,r.date,r.time,r.start,r.round,r.discipline,r.qualifying,r.event,r.a,r.b,r.status,r.prices,r.net,r.priceInfo,r.verification,r.liveSnapshot,r.finalResult,r.dateBasis,r.sourceCheck,r.alternateId,r.teamTie]));
}
async function refreshDailySupplement(){
 const date=value('daily-date'),seq=renderSeq;
 if(lastLoadedDailyDate!==date)return;
 const overlays=await dailySupplementRequests(date);
 if(seq!==renderSeq||date!==value('daily-date'))return;
 const raw=dailySupplementRows(overlays,date);
 let extras=await loadSupplementEnrichment(raw,date).catch(()=>raw);
 if(seq!==renderSeq||date!==value('daily-date'))return;
 const usable=(overlay,provider)=>overlay?.sport==='tennis'&&overlay.date===date&&Array.isArray(overlay.matches)&&
  (provider==='LiveTennisAPI'?overlay.provider===provider:overlay.provider!=='LiveTennisAPI');
 for(const [i,provider] of ['MoviOdds','LiveTennisAPI'].entries())if(!usable(overlays[i],provider)||!overlays[i].matches.length)
  extras.push(...lastRows.filter(r=>r.supplemental&&(r.provider||'MoviOdds')===provider&&!extras.some(x=>x.id===r.id)));
 if(index?.tennisProfiles?.liveDays?.[date]?.netCount&&!overlays[2]?.bindings?.length&&lastRows.some(r=>r.net))return;
 extras=bindTennisWinnerPrices(extras);
 if(dailySupplementSignature(lastRows)===dailySupplementSignature(extras)){const el=$('daily-live-tennis-source');if(el)el.outerHTML=liveTennisDailySummary(lastRows);return;}
 lastRows=mergeArchiveReceipts(lastRows.filter(r=>!r.supplemental),extras);
 eventOptions();drawDaily();
}
function onDailyView(){const section=value('section-select');if(!['daily','tournaments'].includes(section))return;if(!initialized){init();return}if(section==='tournaments')showCalendar();else if(dailyRolloverDue())refreshDailyAssets();else if(lastLoadedDailyDate!==value('daily-date'))renderDaily();else if(lastDailyAutoCheck!==null)refreshDailyAssets()}
window.addEventListener('rallybook:view',onDailyView);onDailyView();
})();

/* Homepage sport navigation: current published data JS also upgrades older static homepage shells. */
(()=>{'use strict';const markup="<nav id=\"rallybook-home-sports-nav\" aria-label=\"Rallybook Sports เมนูการแข่งขันแยกกีฬา\" style=\"box-sizing:border-box;width:100%;padding:16px;margin:12px 0 18px;border:1px solid #a9c9bb;background:#edf5f0;border-radius:12px;color:#17362e\"><h2 style=\"font-size:22px;margin:0 0 8px;color:#164c3c\">Rallybook Sports</h2><p style=\"margin:0 0 12px;font-size:14px\">เลือกดูการแข่งขันรวมทุกกีฬา หรือคลิกชื่อกีฬาเพื่อเปิดหน้ารายวันโดยตรง</p><a href=\"/daily-overview.html\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere;background:#16644f;color:#fff;border-color:#16644f;min-height:52px;font-size:18px;margin-bottom:12px\">การแข่งขันทุกกีฬา →</a><h3 style=\"font-size:15px;margin:10px 0 8px\">10 กีฬาหลัก</h3><div style=\"display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,148px),1fr));gap:8px\"><a href=\"/sports-center.html?sport=FB\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">ฟุตบอล</a><a href=\"/index.html?section=daily\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">เทนนิส</a><a href=\"/sports-center.html?sport=BB\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">บาสเกตบอล</a><a href=\"/sports-center.html?sport=VB\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">วอลเลย์บอล</a><a href=\"/sports.html?sport=badminton\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">แบดมินตัน</a><a href=\"/sports-center.html?sport=BV\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">วอลเลย์บอลชายหาด</a><a href=\"/sports-center.html?sport=BS\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">เบสบอล</a><a href=\"/sports-center.html?sport=IH\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">ฮอกกี้น้ำแข็ง</a><a href=\"/sports-center.html?sport=AF\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">อเมริกันฟุตบอล</a><a href=\"/sports-center.html?sport=TT\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">เทเบิลเทนนิส / ปิงปอง</a></div><h3 style=\"font-size:15px;margin:14px 0 8px\">กีฬาเพิ่มเติม</h3><div style=\"display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,148px),1fr));gap:8px\"><a href=\"/sports.html?sport=futsal\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">ฟุตซอล</a><a href=\"/sports.html?sport=snooker\" style=\"display:flex;align-items:center;justify-content:center;min-height:44px;box-sizing:border-box;padding:9px 12px;border:1px solid #9cbbb0;border-radius:8px;background:#fff;color:#164c3c;font-size:15px;font-weight:700;text-decoration:none;text-align:center;line-height:1.4;overflow-wrap:anywhere\">สนุกเกอร์</a></div></nav>";
function mount(doc){if(!doc||typeof doc.querySelector!=='function'||!doc.getElementById('section-select')||doc.getElementById('rallybook-home-sports-nav'))return false;const main=doc.querySelector('main');if(!main||typeof main.insertAdjacentHTML!=='function')return false;main.insertAdjacentHTML('afterbegin',markup);return true}
window.RallybookHomeSportsNav={mount};mount(typeof document==='undefined'?null:document);
})();
