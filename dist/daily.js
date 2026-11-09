(()=>{
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TODAY=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),statusNames={scheduled:'รอแข่งขัน',live:'กำลังแข่งขัน ณ เวลาที่เก็บข้อมูล',completed:'จบการแข่งขัน',retired:'ถอนตัวระหว่างแข่ง',walkover:'ถอนตัวก่อนแข่ง / W/O',cancelled:'ยกเลิกการแข่งขัน',unconfirmed:'รอตรวจสอบข้อมูล'};
const surfaceNames={HARD:'ฮาร์ดคอร์ต',CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',CARPET:'คอร์ตพรม',MIXED:'หลายพื้นสนาม (ตามแมตช์)'};
const countries=new Intl.DisplayNames(['th'],{type:'region'}),english=new Intl.DisplayNames(['en'],{type:'region'}),countryMap=new Map();
for(let a=65;a<=90;a++)for(let b=65;b<=90;b++){const code=String.fromCharCode(a,b);countryMap.set(english.of(code).toLowerCase(),code)}
for(const [name,code] of Object.entries({'turkey':'TR','czech republic':'CZ','great britain':'GB','korea':'KR','russian federation':'RU','chinese taipei':'TW','ivory coast':'CI'}))countryMap.set(name,code);
const ioc={ITA:'IT',ESP:'ES',USA:'US',FRA:'FR',GER:'DE',GBR:'GB',CZE:'CZ',SUI:'CH',NED:'NL',ARG:'AR',AUS:'AU',BRA:'BR',CAN:'CA',CHN:'CN',CRO:'HR',DEN:'DK',FIN:'FI',GRE:'GR',HUN:'HU',IND:'IN',JPN:'JP',KAZ:'KZ',KOR:'KR',LAT:'LV',LTU:'LT',MON:'MC',NOR:'NO',NZL:'NZ',POL:'PL',POR:'PT',ROU:'RO',RSA:'ZA',RUS:'RU',SRB:'RS',SVK:'SK',SLO:'SI',SWE:'SE',THA:'TH',TPE:'TW',TUN:'TN',TUR:'TR',UKR:'UA',UZB:'UZ',BEL:'BE',BIH:'BA',BOL:'BO',BUL:'BG',CHI:'CL',COL:'CO',ECU:'EC',EGY:'EG',GEO:'GE',HKG:'HK',INA:'ID',IRN:'IR',ISR:'IL',MAR:'MA',MEX:'MX',PAR:'PY',PER:'PE',PHI:'PH',VEN:'VE',ZIM:'ZW'};
function country(value){if(!value)return 'ไม่ระบุประเทศ';const code=ioc[value]||(/^[A-Z]{2}$/.test(value)?value:countryMap.get(String(value).toLowerCase()));return code?countries.of(code):value}
let registry,index,upcoming,calendar,ready;
const get=path=>fetch(path.startsWith('daily/dates/')?path+'.gz':path,{cache:'no-store'}).then(async r=>{
 if(!r.ok)throw Error('HTTP '+r.status);
 if(!path.startsWith('daily/dates/'))return r.json();
 const bytes=await r.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
 if(header[0]===31&&header[1]===139)return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
 return JSON.parse(new TextDecoder().decode(bytes));
});
function ensure(){if(!ready)ready=Promise.all(['upcoming-registry','index','upcoming','tournaments'].map(x=>get('daily/'+x+'.json'))).then(([r,i,u,c])=>{registry=r;index=i;upcoming=u;calendar=c;return true}).catch(e=>{ready=null;throw e});return ready}
function linkPlayer(p,date){p=p||{};const name=String(p.name||'').trim()||'รอตรวจสอบชื่อผู้เล่น';const year=Number(String(date).slice(0,4)),gender=p.gender==='men'?'men':'women',known=[2025,2026].includes(year)&&p.id&&RallybookPlayerLinks.resolve(gender,year,p.id,p.name,p.url);const href=known?'?'+new URLSearchParams({tour:p.gender==='men'?'men':'women',section:'history',...(p.gender==='men'?{myear:year,mmode:'single',ma:known.id}:{year,mode:'single',a:known.id})}):p.url;return '<a href="'+esc(href)+'"'+(known?'':' target="_blank" rel="noopener"')+'><strong class="daily-player-name">'+esc(name)+'</strong></a><small>'+esc(country(p.country))+'</small>'}
function age(p,date,fallback){if(p.birthDate){const [y,m,d]=p.birthDate.split('-').map(Number),[yy,mm,dd]=date.split('-').map(Number);return (yy-y-(mm<m||mm===m&&dd<d?1:0))+' ปี<small>ณ วันแข่งขัน</small>'}if(fallback!=null)return esc(fallback)+' ปี<small>อายุอ้างอิงในบันทึก</small>';if(date>=TODAY&&p.snapshotAge!=null)return esc(p.snapshotAge)+' ปี<small>ณ '+esc(p.ageDate)+'</small>';return 'ไม่ระบุ'}
function rank(p,date,value){if(value>0)return '#'+esc(value)+'<small>อันดับช่วงแข่งขัน</small>';if(date>=TODAY&&p.rank>0)return '#'+esc(p.rank)+'<small>ข้อมูล ณ '+esc(p.rankDate)+'</small>';return 'ไม่ระบุ'}
function money(e){
 const known=mensTournamentPrizes[(e.url||'').split('?')[0]];
 if(known)return '<a href="'+esc(known[2])+'" target="_blank" rel="noopener">'+esc(compactPrize(known[0],known[1]))+'</a><small>'+esc(known[3])+'</small>';
 return e.prize>0&&e.currency?(e.metadataSource?'<a href="'+esc(e.metadataSource)+'" target="_blank" rel="noopener">'+esc(compactPrize(e.prize,e.currency))+'</a>':esc(compactPrize(e.prize,e.currency))):'ยังไม่พบยอดยืนยัน';
}
// Use an explicit tier first. For 2026 women's events only, these USD amounts
// each map to one tier in the site's historical records. Mark those as estimates.
function itfTier(event){
 const explicit=/(?:^|[^a-z0-9])([WM])[ _-]?(\d{2,3})(?![a-z0-9])/i;
 const match=explicit.exec(event.level||'')||explicit.exec(event.title||'');
 if(match)return {level:'ITF '+match[1].toUpperCase()+match[2]};
 const tiers={15000:'W15',40000:'W50',60000:'W75',100000:'W100'};
 if(/^ITF/i.test(event.level)&&event.gender==='women'&&event.currency==='USD'&&/\/2026\//.test(event.url)&&tiers[event.prize])
  return {level:'ITF '+tiers[event.prize],estimated:true};
 return {level:'ITF'};
}
function dailyLevel(event){
 if(/\bUTR\b/i.test(event.title)||/\/utr-/i.test(event.url))return 'UTR Series';
 if(/^ITF/i.test(event.level)||/\bITF\b/i.test(event.title))return itfTier(event).level;
 if(event.level==='Challenger'&&event.gender==='men')return 'ATP Challenger';
 return event.level||'ไม่ระบุระดับ';
}
function levelMatches(level,category){
 if(!category)return true;
 const women125=/^WTA (?:125|Challenger)/i.test(level);
 const challenger=women125||/^ATP Challenger/.test(level);
 if(category==='Challenger')return challenger;
 if(category==='WTA Challenger')return women125;
 if(category==='ATP Challenger')return level.startsWith('ATP Challenger');
 if(category==='ATP'||category==='WTA')return level.startsWith(category)&&!challenger;
 if(category==='ITF')return level.startsWith('ITF');
 return level===category;
}
function levelLabel(level){if(/^ITF [WM]\d+$/.test(level))return level.replace(' ','_');if(level==='ITF')return 'ITF · ยังไม่ระบุระดับย่อย';return level==='WTA 125'?'WTA 125 (WTA Challenger)':level}
function searchKey(value){return String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'')}
function isChallenger(event){return /challenger/i.test((event.level||'')+' '+(event.title||''))||/^WTA\s*125\b/i.test(event.level||'')}
function verifiedStatus(status,date,time){if(!time&&date<TODAY&&['scheduled','live','unconfirmed'].includes(status))return 'unconfirmed';const start=Date.parse(date+'T'+(time||'23:59')+':00+07:00');return ['scheduled','live','unconfirmed'].includes(status)&&Date.now()-start>6*3600000?'unconfirmed':status}
function unpack(tuple,date,sourceRegistry=registry){const [id,time,eventKey,a,b,rawStatus,winner,score,prices,round,discipline,basis,sourceDate,ranks,ages,matchGender,verification]=tuple;const event=sourceRegistry.events[eventKey]||{};const status=verifiedStatus(rawStatus,date,time);return {id,date,time,event:{...event,level:dailyLevel(event),estimatedTier:itfTier(event).estimated,gender:matchGender||event.gender},a:{...(sourceRegistry.players[a]||{}),url:sourceRegistry.players[a]?.url||'https://www.tennisexplorer.com/'+a+'/'},b:{...(sourceRegistry.players[b]||{}),url:sourceRegistry.players[b]?.url||'https://www.tennisexplorer.com/'+b+'/'},status,winner:status==='unconfirmed'||status==='cancelled'?null:winner,score:score||'',prices:prices||[null,null],round,discipline,basis,sourceDate,ranks:ranks||[],ages:ages||[],verification}}
function partialOdds(prices,winner,url){return prices.map((n,i)=>typeof n==='number'&&n>1?'<td class="odds'+(winner?(winner===i+1?' odds-won':' odds-lost'):'')+'"><strong>'+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:3}).format(n)+'</strong><a href="'+url+'" target="_blank" rel="noopener">ราคาตามต้นทาง ↗</a></td>':'<td class="odds missing">ยังไม่มีราคายืนยัน</td>').join('')}

function table(rows,preferred){if(!rows.length)return '<p class="empty-state">ยังไม่พบแมตช์ตามตัวเลือกในชุดข้อมูลที่ดึงได้</p>';
return '<div class="scroll daily-scroll" tabindex="0"><table class="daily-table"><thead><tr><th>วันที่ / เวลาไทย</th><th>ทัวร์นาเมนต์ / ประเทศ / ระดับ</th><th>เงินรางวัลรวม</th><th>พื้นสนาม / รอบ</th><th>ผู้เล่น A / ประเทศ</th><th>อายุ A</th><th>อันดับ A</th><th>ผู้เล่น B / ประเทศ</th><th>อายุ B</th><th>อันดับ B</th><th>ราคา A</th><th>ราคา B</th><th>สถานะ / ผล</th><th>สกอร์ A–B</th><th>แหล่งข้อมูล</th></tr></thead><tbody>'+rows.map(r=>{
const e=r.event,source='https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');let a=r.a,b=r.b,prices=r.prices,ranks=r.ranks,ages=r.ages,score=r.score,winner=r.winner;
if(preferred&&b.id===preferred){[a,b]=[b,a];prices=[prices[1],prices[0]];ranks=[ranks[1],ranks[0]];ages=[ages[1],ages[0]];winner=winner?3-winner:null;score=score.split(' ').map(x=>x.replace(/^(\d+)-(\d+)(.*)$/,'$2-$1$3')).join(' ')}
const odds=prices?.every(x=>x>1)?{player:prices[0],opponent:prices[1],date:r.sourceDate,source:'tennisexplorer',kind:'source_display',url:source}:null;
return '<tr><td>'+esc(r.date)+'<br><b>'+esc(r.time||'ยังไม่ประกาศเวลา')+'</b>'+(r.basis!=='Thailand'?'<small>วันที่ต้นทาง · ไม่ทราบเวลา</small>':'<small>เวลาไทย UTC+7</small>')+'</td><td class="tour"><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a><small>'+esc(country(e.country||e.hostName))+' · '+esc(levelLabel(e.level))+(e.estimatedTier?' · ประเมินจากเงินรางวัล':'')+'</small><small>'+(r.discipline==='doubles'?'ประเภทคู่':'ประเภทเดี่ยว')+'</small></td><td>'+money(e)+'</td><td>'+esc(surfaceNames[e.surface]||e.surface||'ไม่ระบุ')+(e.venue==='I'?' · ในร่ม':'')+'<small>'+esc(r.round||'ยังไม่ระบุรอบ')+'</small></td><td class="oppname">'+linkPlayer(a,r.date)+'</td><td>'+age(a,r.date,ages[0])+'</td><td>'+rank(a,r.date,ranks[0])+'</td><td class="oppname">'+linkPlayer(b,r.date)+'</td><td>'+age(b,r.date,ages[1])+'</td><td>'+rank(b,r.date,ranks[1])+'</td>'+(odds?RallybookOdds.cells(odds,{winner,date:r.date,future:r.status==='scheduled'}):partialOdds(prices,winner,source))+'<td><span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status]||r.status)+'</span>'+(winner?'<small class="'+(preferred?(winner===1?'win':'loss'):'')+'">'+((winner===1?'A ชนะ · ':'B ชนะ · ')+esc(winner===1?a.name:b.name))+'</small>':(r.status==='cancelled'?'<small>ไม่มีผลผู้ชนะ</small>':['unconfirmed','retired','walkover'].includes(r.status)?'<small>รอตรวจสอบข้อมูลผู้ชนะ</small>':'<small>ยังไม่ประกาศผลผู้ชนะ</small>'))+'</td><td>'+esc(score||'—')+'</td><td><a href="'+source+'" target="_blank" rel="noopener">รายละเอียด ↗</a><small>ข้อมูล ณ '+esc(r.verification?.checkedAt||r.updatedAt||r.asOf||registry.asOf)+'</small>'+(r.verification?.primarySource?'<a href="'+esc(r.verification.primarySource)+'" target="_blank" rel="noopener">หลักฐานยืนยันผล ↗</a>':'')+'</td></tr>'
}).join('')+'</tbody></table></div>'}
async function playerPanels(pair,gender,year,filters={}){await ensure();const entries=await RallybookEntries.load();return pair.map(p=>{
let rows=(upcoming[gender]?.[p.id]||[]).map(([date,r])=>unpack(r,date)).filter(r=>r.date>=TODAY);if(filters.status)rows=rows.filter(r=>r.status===filters.status);if(filters.court)rows=rows.filter(r=>r.event.surface===filters.court);if(filters.level)rows=rows.filter(r=>r.event.level===filters.level);
return '<section class="box future-log"><h3>'+esc(p.name)+'</h3>'+RallybookEntries.panel(entries,p,gender,filters.status==='scheduled'?'':filters.status||'')+'<h4>แมตช์ล่วงหน้า / กำลังแข่งขัน · '+rows.length+' แมตช์</h4>'+table(rows,p.id)+'</section>'}).join('')}
window.RallybookDaily={playerPanels};
let renderSeq=0,lastRows=[],initialized=false;
const cachedDays=new Map();
function value(id){return $(id)?.value||''}
function filterRows(rows){const query=searchKey(value('daily-search'));return rows.filter(r=>
!isChallenger(r.event)&&(!value('daily-gender')||r.event.gender===value('daily-gender'))&&levelMatches(r.event.level,value('daily-level'))&&(!value('daily-discipline')||r.discipline===value('daily-discipline'))&&(!value('daily-status')||r.status===value('daily-status'))&&(!value('daily-surface')||r.event.surface===value('daily-surface'))&&(!selectedEvents||selectedEvents.has(r.event.url))&&(!query||searchKey([r.a.name,r.b.name,r.event.title,levelLabel(r.event.level),country(r.event.country)].join(' ')).includes(query)))}
const initialEvents=new URLSearchParams(location.search).getAll('daily_event');
let selectedEvents=initialEvents.length?new Set(initialEvents.filter(Boolean)):null;
let eventDate=value('daily-date')||new URLSearchParams(location.search).get('day')||TODAY;
function levelPosition(level){
 if(level==='Grand Slam')return 50000;
 if(/^(ATP|WTA)/.test(level))return (level.includes('Challenger')||level==='WTA 125'?20000:30000)+(level.includes('Finals')?2000:Number(level.match(/\d+/)?.[0]||0));
 if(level.startsWith('ITF'))return 10000+Number(level.match(/\d+/)?.[0]||0);
 return 0;
}
function eventOptions(){
 const select=$('daily-level'),known=new Set([...select.options].map(o=>o.value));
 for(const {event} of lastRows){
  if(/^ITF [WM]\d+$/.test(event.level)&&!known.has(event.level)){
   const group=select.querySelector('optgroup[label="ITF '+(event.level.includes(' W')?'หญิง':'ชาย')+'"]');
   const next=[...group.children].find(o=>levelPosition(o.value)<levelPosition(event.level));group.insertBefore(new Option(levelLabel(event.level),event.level),next||null);known.add(event.level);
  }
 }
 const ranked=lastRows.filter(r=>!isChallenger(r.event)).sort((a,b)=>levelPosition(b.event.level)-levelPosition(a.event.level)||a.event.title.localeCompare(b.event.title));
 const events=new Map(ranked.map(r=>[r.event.url,r.event.title+' · '+levelLabel(r.event.level)]));
 if(selectedEvents)selectedEvents=new Set([...selectedEvents].filter(url=>events.has(url)));
 $('event-list').innerHTML=[...events].map(([url,title])=>'<label><input type="checkbox" value="'+esc(url)+'" '+(!selectedEvents||selectedEvents.has(url)?'checked':'')+'> '+esc(title)+'</label>').join('');
 $('event-summary').textContent=events.size?'· เลือก '+(selectedEvents?selectedEvents.size:events.size)+' จาก '+events.size+' รายการ':'· ไม่มีรายการ';
}
function sync(){const url=new URL(location.href);url.searchParams.set('day',value('daily-date'));for(const key of ['gender','level','discipline','status','surface','sort']){const v=value('daily-'+key);if(v)url.searchParams.set('daily_'+key,v);else url.searchParams.delete('daily_'+key)}url.searchParams.delete('daily_event');if(selectedEvents){for(const id of selectedEvents)url.searchParams.append('daily_event',id);if(!selectedEvents.size)url.searchParams.set('daily_event','')}history.replaceState(null,'',url)}
async function renderDaily(){const seq=++renderSeq;if(eventDate!==value('daily-date')){selectedEvents=null;eventDate=value('daily-date')}lastRows=[];$('event-list').replaceChildren();$('event-summary').textContent='';sync();$('daily-results').textContent='กำลังโหลดการแข่งขัน…';try{await ensure();if(seq!==renderSeq)return;const date=value('daily-date');if(!index.dates[date]){lastRows=[];eventOptions();$('daily-counts').textContent='ยังไม่มีข้อมูลวันที่นี้ในชุดที่ดึงได้';$('daily-results').innerHTML='<p class="empty-state">ยังไม่มีข้อมูลวันที่ '+esc(date)+' ในชุดที่เข้าถึงได้ ไม่ได้หมายความว่าวันนี้ไม่มีการแข่งขัน หากเป็นวันล่วงหน้า อาจยังไม่ประกาศคู่แข่งขัน</p>';return}if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));const data=await cachedDays.get(date);if(seq!==renderSeq)return;lastRows=data.matches.map(r=>({...unpack(r,date,data),asOf:data.asOf,updatedAt:data.updatedAt}));eventOptions();drawDaily()}catch{if(seq===renderSeq){$('daily-results').innerHTML='<p>โหลดข้อมูลไม่สำเร็จ</p><button id="daily-retry">ลองอีกครั้ง</button>';$('daily-retry').onclick=renderDaily}}}
function sortDaily(rows,order){
 const name=(a,b)=>a.event.title.localeCompare(b.event.title,'th',{numeric:true})||a.event.url.localeCompare(b.event.url);
 const time=(a,b)=>(a.time||'99:99').localeCompare(b.time||'99:99');
 return rows.slice().sort((a,b)=>{
  const result=order==='time'?time(a,b)||name(a,b):order==='tournament'?name(a,b)||time(a,b):levelPosition(b.event.level)-levelPosition(a.event.level)||name(a,b)||time(a,b);
  return result||String(a.id).localeCompare(String(b.id));
 });
}
function drawDaily(){const shown=sortDaily(filterRows(lastRows),value('daily-sort'));$('daily-counts').innerHTML='<strong>'+shown.length.toLocaleString()+' แมตช์</strong> · '+new Set(shown.map(r=>r.event.url)).size+' ทัวร์นาเมนต์ · มีราคาสองฝั่ง '+shown.filter(r=>r.prices?.every(x=>x>1)).length+' แมตช์ · จาก '+lastRows.length+' แมตช์ในวันที่เลือก';$('daily-results').innerHTML=table(shown);sync()}
function renderCalendar(){const g=value('calendar-gender'),level=value('calendar-level'),q=value('calendar-search').toLowerCase(),start=value('calendar-from')||TODAY;const rows=calendar.events.filter(e=>e.date>=start&&(!g||e.gender===g)&&(!level||(level==='Challenger'?(e.level||'').includes('Challenger'):level==='ATP'?(e.level||'').startsWith('ATP')&&!(e.level||'').includes('Challenger'):level==='WTA'?(e.level||'').startsWith('WTA'):(e.level||'').startsWith(level)))&&(!q||(e.title+' '+(e.country||e.hostName||'')).toLowerCase().includes(q)));$('calendar-counts').textContent=rows.length+' รายการตามปฏิทิน / ประกาศที่เข้าถึงได้';$('calendar-results').innerHTML=rows.length?'<div class="scroll"><table class="calendar-table"><thead><tr><th>เริ่มรายการ / วันแข่งที่พบ</th><th>ทัวร์นาเมนต์</th><th>ประเภท / ระดับ</th><th>ประเทศ</th><th>พื้นสนาม</th><th>เงินรางวัล</th><th>สถานะข้อมูล</th></tr></thead><tbody>'+rows.map(e=>'<tr><td>'+esc(e.date)+'</td><td><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a></td><td>'+(e.gender==='men'?'ชาย':'หญิง')+'<small>'+esc(e.level||'ไม่ระบุระดับ')+'</small></td><td>'+esc(country(e.country||e.hostName))+'</td><td>'+esc(surfaceNames[e.surface]||e.surface||'ไม่ระบุ')+(e.venue==='I'?' · ในร่ม':'')+'</td><td>'+money(e)+'</td><td>'+(e.status==='entry_list'?'มี Entry List ประกาศ':e.status==='published_matches'?'มีคู่แข่งขันประกาศ':'ประกาศในปฏิทิน')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="empty-state">ยังไม่พบรายการตามตัวเลือกในชุดข้อมูล</p>'}
async function init(){if(initialized)return;initialized=true;try{await ensure();$('daily-date').value=new URLSearchParams(location.search).get('day')||TODAY;$('calendar-from').value=TODAY;$('daily-range').textContent='ข้อมูลที่ดึงได้ '+Object.keys(index.dates).length+' วัน · อัปเดต '+(index.updatedAt?new Date(index.updatedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):index.asOf)+' น. เวลาไทย · ตรวจผลตามหลักฐานต้นทาง';const query=new URLSearchParams(location.search);for(const k of ['gender','level','discipline','status','surface','sort']){const v=query.get('daily_'+k);if(v&&[...$('daily-'+k).options].some(o=>o.value===v))$('daily-'+k).value=v}const dates=Object.keys(index.dates);$('daily-date').min=dates[0];$('daily-date').onchange=renderDaily;for(const key of ['gender','level','discipline','status','surface','sort'])$('daily-'+key).onchange=drawDaily;$('daily-search').oninput=drawDaily;
 $('event-list').onchange=()=>{const boxes=[...$('event-list').querySelectorAll('input')],checked=boxes.filter(b=>b.checked);selectedEvents=checked.length===boxes.length?null:new Set(checked.map(b=>b.value));$('event-summary').textContent='· เลือก '+checked.length+' จาก '+boxes.length+' รายการ';drawDaily()};
 $('events-all').onclick=()=>{selectedEvents=null;eventOptions();drawDaily()};
 $('events-none').onclick=()=>{selectedEvents=new Set();eventOptions();drawDaily()};for(const key of ['gender','level','from'])$('calendar-'+key).onchange=renderCalendar;$('calendar-search').oninput=renderCalendar;for(const [id,offset] of [['daily-prev',-1],['daily-next',1]])$(id).onclick=()=>{const d=new Date(value('daily-date')+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+offset);$('daily-date').value=d.toISOString().slice(0,10);renderDaily()};$('daily-today').onclick=()=>{$('daily-date').value=TODAY;renderDaily()};renderDaily();renderCalendar()}catch{initialized=false;$('daily-results').textContent='โหลดข้อมูลรายวันไม่สำเร็จ โปรดโหลดหน้าใหม่'}}
let refreshingDaily=false;async function refreshDailyAssets(){if(document.hidden||value('section-select')!=='daily'||refreshingDaily)return;refreshingDaily=true;try{ready=null;await ensure();cachedDays.clear();await renderDaily();$('daily-range').textContent='ข้อมูลที่ดึงได้ '+Object.keys(index.dates).length+' วัน · อัปเดต '+(index.updatedAt?new Date(index.updatedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):index.asOf)+' · เวลาไทย'}catch{$('daily-range').textContent='ตรวจอัปเดตไม่สำเร็จ · กำลังแสดงข้อมูลล่าสุดที่โหลดไว้ ระบบจะลองใหม่อัตโนมัติ'}finally{refreshingDaily=false}}setInterval(refreshDailyAssets,120000);window.addEventListener('focus',refreshDailyAssets);
window.addEventListener('rallybook:view',()=>{if(value('section-select')!=='history')init()});if(value('section-select')!=='history')init();
})();
