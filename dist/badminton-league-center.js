(function(root){
'use strict';
const disciplines=new Set(['MS','WS','MD','WD','XD']);
const validDay=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
const range=e=>validDay(e.from)&&validDay(e.to)&&e.from<=e.to;
const norm=v=>String(v??'').normalize('NFKC').toLowerCase().trim();
function editions(calendar,year){const events=calendar?.seasons?.[year]?.events;const seen=new Set();return (Array.isArray(events)?events:[]).filter(e=>e&&typeof e.id==='string'&&e.id&&typeof e.name==='string'&&e.name&&!seen.has(e.id)&&seen.add(e.id));}
function filterEvents(events,f){return events.filter(e=>(!f.tier||(calendarTier(e)||'unknown')===f.tier)&&(!f.country||(e.country||'unknown')===f.country)&&(!f.level||(e.level||'unknown')===f.level)&&(!f.q||norm([e.name,e.series,e.country,e.city,e.venue].join(' ')).includes(norm(f.q))));}
function eventDays(e,dates){return range(e)?Object.keys(dates||{}).filter(d=>validDay(d)&&d>=e.from&&d<=e.to).sort():[];}
function linked(m,e,day){if(!m||typeof m!=='object'||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.alsoReportedBy!==undefined&&!Array.isArray(m.alsoReportedBy))return false;const p=m.tournamentCalendar;return !!(range(e)&&validDay(day)&&day>=e.from&&day<=e.to&&m.date===day&&m.id&&p&&p.id===e.id&&p.provider==='Badminton API'&&p.source==='https://badmintonapi.com/documentation/calendar'&&p.associationBasis==='exact_event_title_season_and_confirmed_date_range'&&p.from===e.from&&p.to===e.to&&!m.supplemental&&!m.sourceConflicts?.length&&!(m.alsoReportedBy||[]).some(x=>!x||x.mappingConflict));}
function selectMatches(rows,view,discipline){return rows.filter(m=>(!discipline||(disciplines.has(m.discipline)?m.discipline:'unknown')===discipline)&&(view==='results'?m.status==='completed':view==='fixtures'?['scheduled','live'].includes(m.status):true)).sort((a,b)=>(a.date+' '+(a.time||'99:99')).localeCompare(b.date+' '+(b.time||'99:99'))||String(a.id).localeCompare(String(b.id)));}

function calendarSummary(calendar,year){
 const rows=editions(calendar,year),countryCount=new Set(rows.map(e=>e.country).filter(Boolean)).size;
 const countCatalog=k=>Array.isArray(calendar?.catalogs?.[k]?.entries)?new Set(calendar.catalogs[k].entries.filter(e=>e&&typeof e.id==='string'&&e.id).map(e=>e.id)).size:null;
 return {events:rows.length,countries:countryCount,unknownCountry:rows.filter(e=>!e.country).length,series:countCatalog('series'),countryCatalog:countCatalog('countries'),status:calendar?.seasons?.[year]?.status||'unknown'};
}
function dailySummary(e,rows,days,loadedDays){
 if(!range(e))return [];
 const start=Date.parse(e.from),end=Date.parse(e.to);
 if(end-start>366*86400000)return [];
 const known=new Set(days),loaded=new Set(loadedDays);
 const byDay=new Map();
 for(const m of rows){if(!byDay.has(m.date))byDay.set(m.date,[]);byDay.get(m.date).push(m);}
 const result=[];
 for(let n=start;n<=end;n+=86400000){
  const date=new Date(n).toISOString().slice(0,10),matches=byDay.get(date)||[];
  const times=matches.filter(m=>m.kickoffConfirmed!==false&&typeof m.time==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(m.time)).map(m=>m.time).sort();
  result.push({date,available:loaded.has(date),indexed:known.has(date),matches:loaded.has(date)?matches.length:null,completed:loaded.has(date)?matches.filter(m=>m.status==='completed').length:null,scheduled:loaded.has(date)?matches.filter(m=>m.status==='scheduled').length:null,live:loaded.has(date)?matches.filter(m=>m.status==='live').length:null,first:times[0]||null,last:times.at(-1)||null});
 }
 return result;
}
// Group standings are read from explicit row scope and season, not the legacy
// league label or slug. Conflicting labels remain visible and cannot bind to a calendar edition.
function archivedGroups(doc){
 if(doc?.sport!=='badminton'||!Array.isArray(doc.tables))return [];
 const groups=[];
 for(const t of doc.tables){
  if(!t||t.provider!=='Scores24'||typeof t.key!=='string'||!/^Scores24\|badminton\|[A-Za-z0-9_-]+$/.test(t.key)||typeof t.source!=='string'||!/^https:\/\/scores24\.live\/en\/badminton\/l-[A-Za-z0-9_-]+\/standings$/.test(t.source)||!Array.isArray(t.rows))continue;
  const map=new Map();
  for(const r of t.rows){
   if(!r||typeof r.scope!=='string'||typeof r.season!=='string'||typeof r.name!=='string'||!r.name.trim()||typeof r.teamId!=='string'||!r.teamId||!Number.isInteger(r.rank)||r.rank<1)continue;
   const s=/^(.+?),\s*(MS|WS|MD|WD|XD)\s+((?:19|20)\d{2})$/.exec(r.season.trim());
   const g=/^(.+?)\s+((?:19|20)\d{2}),\s*(MS|WS|MD|WD|XD),\s*(Group\s+[A-Za-z0-9]+)$/i.exec(r.scope.trim());
   if(!s||!g||norm(s[1])!==norm(g[1])||s[2]!==g[3].toUpperCase()||s[3]!==g[2])continue;
   const key=JSON.stringify([s[1],s[3],s[2],g[4]]);
   if(!map.has(key)){
    const labelYears=[...String(t.leagueName||'').matchAll(/\b(?:19|20)\d{2}\b/g)].map(x=>x[0]);
    map.set(key,{key:t.key+'|'+key,event:s[1],year:s[3],discipline:s[2],group:g[4],label:t.leagueName||'',conflict:labelYears.some(y=>y!==s[3]),source:t.source,checkedAt:t.checkedAt,rows:[],invalid:false});
   }
   const group=map.get(key);
   if(group.rows.some(x=>x.teamId===r.teamId||x.rank===r.rank)){group.invalid=true;continue;}
   group.rows.push(r);
  }
  for(const group of map.values())if(!group.invalid&&group.rows.length)groups.push({...group,rows:group.rows.sort((a,b)=>a.rank-b.rank)});
 }
 return groups.sort((a,b)=>b.year.localeCompare(a.year)||a.event.localeCompare(b.event)||a.discipline.localeCompare(b.discipline)||a.group.localeCompare(b.group));
}
function eventStandings(groups,e,year){
 const title=norm(String(e?.name||'').replace(/^\d{4}\s+/,'').replace(/\s+\d{4}$/,''));
 return groups.filter(g=>!g.conflict&&g.year===String(year)&&norm(g.event)===title);
}


const tiers=['Super 1000','Super 750','Super 500','Super 300','Super 100','World Tour Finals','International Challenge','International Series','Future Series'];
function calendarTier(e){
 if(tiers.includes(e?.level))return e.level;
 const m=String(e?.name||'').match(/\b(super\s+(?:1000|750|500|300|100)|world tour finals|international challenge|international series|future series)(?:\s+(?:[IVX]+|(?:19|20)\d{2}))?\s*$/i);
 return m?tiers.find(t=>norm(t)===norm(m[1]).replace(/\s+/g,' '))||'':'';
}
function seriesCatalog(calendar,query='',level=''){
 const list=calendar?.catalogs?.series?.entries;
 if(!Array.isArray(list))return [];
 const seen=new Set(),out=[];
 for(const s of list){
  if(!s||typeof s.id!=='string'||!s.id||typeof s.name!=='string'||!s.name.trim()||seen.has(s.id))continue;
  seen.add(s.id);
  if(level&&(s.level||'unknown')!==level||query&&!norm(s.name+' '+s.id).includes(norm(query)))continue;
  const available=Object.keys(calendar.seasons||{}).filter(y=>editions(calendar,y).some(e=>e.series===s.id)).sort().reverse();
  out.push({...s,available});
 }
 return out.sort((a,b)=>a.name.localeCompare(b.name));
}
function validFinal(m){
 if(!m||m.status!=='completed'||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.supplemental||![1,2].includes(m.winner)||!Array.isArray(m.score)||m.score.length!==2||!m.score.every(v=>/^[012]$/.test(String(v))))return false;
 if(/retir|walk.?over|withdraw|abandon|cancel|default|awarded/i.test(String(m.statusDetail||'')))return false;
 return String(m.score[m.winner-1])==='2'&&['0','1'].includes(String(m.score[2-m.winner]));
}
function participantStats(rows){
 const ids=new Map(),duplicates=new Set();
 for(const m of rows){if(!m?.id)continue;if(ids.has(m.id)){duplicates.add(m.id);continue;}ids.set(m.id,m);}
 const map=new Map();let used=0,excluded=0;
 const validId=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,120}$/.test(v)&&!['0','-1','-2','unknown','null','none','tbd','tba'].includes(v.toLowerCase());
 for(const m of ids.values()){
  if(m.status!=='completed')continue;
  if(duplicates.has(m.id)||!validFinal(m)||!disciplines.has(m.discipline)||typeof m.provider!=='string'||!m.provider.trim()||!validId(m.aId)||!validId(m.bId)||m.aId===m.bId||![m.a,m.b].every(n=>typeof n==='string'&&n.trim()&&!/^(?:tbd|tba|unknown|none|null|-)$/i.test(n.trim()))){excluded++;continue;}
  used++;
  for(let i=0;i<2;i++){
   const id=i?m.bId:m.aId,name=i?m.b:m.a,key=JSON.stringify([m.provider,m.discipline,id]);
   if(!map.has(key))map.set(key,{provider:m.provider,discipline:m.discipline,id,name,played:0,wins:0,losses:0,gamesWon:0,gamesLost:0});
   const p=map.get(key);p.played++;if(m.winner===i+1)p.wins++;else p.losses++;
   p.gamesWon+=Number(m.score[i]);p.gamesLost+=Number(m.score[1-i]);
  }
 }
 return {used,excluded,rows:[...map.values()].map(p=>({...p,winRate:100*p.wins/p.played})).sort((a,b)=>b.wins-a.wins||b.winRate-a.winRate||a.name.localeCompare(b.name))};
}
function roundOrder(label){
 const v=norm(label);
 if(/^(?:qualifying|qualification|qualifier|q[1-9])\b/.test(v))return 10;
 if(/^(?:group|round robin)\b/.test(v))return 20;
 const n=/^(?:round of|last|1\/)\s*(128|64|32|16|8|4|2)$/.exec(v);
 if(n)return 100-Math.log2(Number(n[1]))*10;
 if(/^(?:quarter.?finals?|qf)$/.test(v))return 70;
 if(/^(?:semi.?finals?|sf)$/.test(v))return 80;
 if(/^(?:bronze|third.place|3rd.place)/.test(v))return 85;
 if(/^(?:finals?|f)$/.test(v))return 90;
 return 99;
}
function matchCsv(e,rows){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 const header=['event_id','tournament','date','time_thailand','discipline','round','player_A','player_B','status','score_A','score_B','winner_verified','provider','source','checked_at'];
 return '\uFEFF'+[header,...rows.map(m=>[e.id,e.name,m.date,m.kickoffConfirmed===false?'':m.time,m.discipline,m.round,m.a,m.b,m.status,Array.isArray(m.score)?m.score[0]:'',Array.isArray(m.score)?m.score[1]:'',validFinal(m)?(m.winner===1?'A':'B'):'',m.provider,m.source,m.checkedAt])].map(r=>r.map(cell).join(',')).join('\r\n');
}

const core={validDay,range,editions,filterEvents,eventDays,linked,selectMatches,calendarSummary,dailySummary,archivedGroups,eventStandings,calendarTier,seriesCatalog,validFinal,participantStats,roundOrder,matchCsv};
if(typeof module==='object'&&module.exports)module.exports=core;
if(!root?.document)return;
const doc=root.document,$=id=>doc.getElementById('bl-'+id),get=path=>root.RallybookHubCore.get(path);
const q=new URLSearchParams(root.location.search);
const views=['overview','standings','results','fixtures','draw','stats','quality'];
let standingsData=null,standingsError='',standingsPromise=null,standingsEpoch=0;
let calendar,index,events=[],selected=null,view=views.includes(q.get('view'))?q.get('view'):'overview',epoch=0,loadEpoch=0,matchData=null;
const el=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n};
function anchor(label,path,params={}){const a=el('a',label);a.href=path+'?'+new URLSearchParams(params);return a;}
function options(select,values,all){const old=select.value;select.replaceChildren();if(all)select.append(new Option(all,''));for(const [v,label] of values)select.append(new Option(label,v));if([...select.options].some(o=>o.value===old))select.value=old;}
const countryName=c=>calendar?.catalogs?.countries?.entries?.find(x=>x.id===c)?.name|| (c==='unknown'?'ไม่ระบุประเทศ':c);
function note(t){const n=el('p',t);n.className='bl-note';return n;}
function state(){const p=new URLSearchParams({year:$('year').value,view});if($('country').value)p.set('country',$('country').value);if($('level').value)p.set('level',$('level').value);if($('tier').value)p.set('tier',$('tier').value);if(selected)p.set('event',selected.id);if($('discipline').value)p.set('discipline',$('discipline').value);root.history.replaceState(null,'','?'+p);}
function tree(){const filtered=filterEvents(events,{country:$('country').value,level:$('level').value,tier:$('tier').value,q:$('search').value});const groups=new Map();for(const e of filtered){const c=e.country||'unknown';if(!groups.has(c))groups.set(c,[]);groups.get(c).push(e);}
 $('count').textContent=groups.size+' ประเทศ / '+filtered.length+' รายการที่พบในปฏิทิน';$('tree').replaceChildren();
 for(const [c,rows] of [...groups].sort((a,b)=>countryName(a[0]).localeCompare(countryName(b[0])))){const d=el('details');d.open=groups.size<=3||rows.some(e=>e.id===selected?.id);d.append(el('summary',countryName(c)+' ('+rows.length+')'));const series=new Map();for(const e of rows){const key=e.series||e.id;if(!series.has(key))series.set(key,[]);series.get(key).push(e);}for(const group of series.values()){const sub=el('details');sub.open=group.some(e=>e.id===selected?.id)||groups.size<=3;sub.append(el('summary',group[0].name.replace(/^\d{4}\s+/,'')));for(const e of group){const b=el('button',$('year').value+' · '+(e.from||'ไม่ระบุวัน'));b.className='bl-event';b.type='button';b.setAttribute('aria-current',String(e.id===selected?.id));b.onclick=()=>choose(e);sub.append(b);}d.append(sub);}$('tree').append(d);}
 if(!filtered.length)$('tree').append(el('p','ไม่พบรายการตามตัวกรอง'));
}
function season(){events=editions(calendar,$('year').value);const m=calendarSummary(calendar,$('year').value);$('catalog').textContent='ปฏิทิน '+m.events+' รายการ · ประเทศเจ้าภาพที่ระบุ '+m.countries+' · ไม่ระบุประเทศ '+m.unknownCountry+' · สถานะ '+m.status+' | ทะเบียนรายการ '+(m.series??'—')+' ซีรีส์ · ทะเบียนประเทศ/สมาคม '+(m.countryCatalog??'—')+' (ไม่ใช่จำนวนประเทศเจ้าภาพ)';options($('country'),[...new Set(events.map(e=>e.country||'unknown'))].sort().map(c=>[c,countryName(c)]),'ทุกประเทศ');options($('level'),[...new Set(events.map(e=>e.level||'unknown'))].sort().map(x=>[x,x]),'ทุกระดับ');options($('tier'),[...tiers,'unknown'].map(t=>[t,t==='unknown'?'ยังไม่ยืนยันระดับ BWF':t]),'ทุกระดับ BWF');}
function table(rows){const wrap=el('div');wrap.className='bl-table';const t=el('table'),h=el('thead'),tr=el('tr');for(const label of ['วันที่ / เวลาไทย','ประเภท','รอบ','นักกีฬา A','นักกีฬา B','สถานะ','สกอร์','Game 1','Game 2','Game 3','รายละเอียด'])tr.append(el('th',label));h.append(tr);t.append(h);const body=el('tbody');for(const m of rows){const r=el('tr');const score=Array.isArray(m.score)&&m.score.length===2?m.score.map(v=>v??'—').join(' : '):'—';const games=[0,1,2].map(i=>{const p=m.periodScores;return !m.periodScoreConflict&&Array.isArray(p)&&p.length===2&&p.every(a=>Array.isArray(a)&&/^\d{1,2}$/.test(String(a[i])))?p[0][i]+' : '+p[1][i]:'—';});const cells=[m.date+' '+(m.kickoffConfirmed===false?'—':m.time||'—'),disciplines.has(m.discipline)?m.discipline:'ยังไม่ยืนยัน',m.round||'—',m.a||'—',m.b||'—',({completed:'จบแล้ว',scheduled:'รอแข่งขัน',live:'กำลังแข่ง'})[m.status]||m.status||'ไม่ระบุ',score,...games];cells.forEach((v,i)=>{const td=el('td',v);if(validFinal(m)&&((i===3&&m.winner===1)||(i===4&&m.winner===2)))td.className='bl-win';r.append(td);});const td=el('td');td.append(anchor('Match','sports-match.html',{sport:'badminton',date:m.date,id:m.id}));r.append(td);body.append(r);}t.append(body);wrap.append(t);return wrap;}

function dataTable(headers,rows){
 const wrap=el('div');wrap.className='bl-table';const t=el('table'),head=el('thead'),tr=el('tr');
 for(const label of headers){const th=el('th',label);th.scope='col';tr.append(th);}head.append(tr);t.append(head);
 const body=el('tbody');for(const row of rows){const tr=el('tr');for(const value of row)tr.append(el('td',String(value??'—')));body.append(tr);}t.append(body);wrap.append(t);return wrap;
}
const number=v=>typeof v==='number'&&Number.isFinite(v)?v:'—';
function standingsTable(g){
 const box=el('section');box.className='bl-group';
 box.append(el('h3',g.event+' · '+g.year+' · '+g.discipline+' · '+g.group));
 if(g.conflict)box.append(note('ปีในหัวตารางต้นทางไม่ตรงกับปีในแถวข้อมูล: '+g.label+' · แสดงเพื่อการตรวจสอบเท่านั้น ไม่ผูกกับปฏิทินฤดูกาล'));
 box.append(dataTable(['อันดับ','นักกีฬา / คู่','แข่ง','ชนะ','แพ้','เกมได้','เกมเสีย','ผลต่างเกม','คะแนน'],g.rows.map(r=>{const v=r.views?.overall||{};return [r.rank,r.name,number(v.played),number(r.wins),number(r.losses),number(v.for),number(v.against),number(v.difference),number(r.points)];})));
 const a=el('a','Scores24 · ตารางต้นทาง');a.href=g.source;a.target='_blank';a.rel='noopener noreferrer';
 box.append(el('small','ตรวจล่าสุด: '+(g.checkedAt||'ไม่ระบุ')),a);return box;
}
function drawArchive(){
 const host=$('archive-content');host.replaceChildren();
 if(standingsError){host.append(note('โหลดตารางไม่สำเร็จ: '+standingsError));return;}
 if(!standingsData){host.append(el('p','กำลังโหลดคลังตารางคะแนน…'));return;}
 const groups=standingsData,year=$('archive-year').value,disc=$('archive-discipline').value;
 const visible=groups.filter(g=>(!year||g.year===year)&&(!disc||g.discipline===disc));
 host.append(el('p','พบ '+visible.length+' กลุ่มจาก '+groups.length+' กลุ่มในคลัง · แสดงค่าจากต้นทาง ไม่คำนวณคะแนนแทน'));
 for(const g of visible)host.append(standingsTable(g));
 if(!visible.length)host.append(note('ไม่มีตารางที่มีปีและกลุ่มชัดเจนตามตัวกรองนี้'));
}
async function loadStandings(){
 if(standingsData)return standingsData;
 if(standingsPromise)return standingsPromise;
 const n=++standingsEpoch;standingsError='';
 standingsPromise=(async()=>{try{
  const d=await get('sports-detail/badminton/tables.json.gz');
  if(d?.sport!=='badminton'||!Array.isArray(d.tables))throw Error('รูปแบบคลังตารางไม่ถูกต้อง');
  if(n!==standingsEpoch)return null;
  standingsData=archivedGroups(d);
  options($('archive-year'),[...new Set(standingsData.map(g=>g.year))].sort().reverse().map(y=>[y,y]),'ทุกปี');
  return standingsData;
 }catch(e){if(n===standingsEpoch)standingsError=e.message;return null;}finally{if(n===standingsEpoch){standingsPromise=null;if($('archive').open)drawArchive();if(view==='standings'&&selected)render();}}})();
 return standingsPromise;
}
function showStandings(host){
 if(standingsError){host.append(note('โหลดคลังตารางไม่สำเร็จ: '+standingsError));return;}
 if(!standingsData){host.append(el('p','กำลังโหลดคลังตารางคะแนน…'));loadStandings();return;}
 const groups=eventStandings(standingsData,selected,$('year').value).filter(g=>!$('discipline').value||g.discipline===$('discipline').value);
 if(groups.length){for(const g of groups)host.append(standingsTable(g));}
 else host.append(note('ยังไม่มีตารางกลุ่มที่ตรงชื่อรายการ ปี และประเภทโดยไม่มีปีขัดแย้ง ไม่สร้างคะแนนจากผลบางส่วน'));
 const b=el('button','เปิดคลังตารางย้อนหลัง');b.type='button';b.onclick=()=>{$('archive').open=true;drawArchive();$('archive').scrollIntoView({block:'start'});};
 host.append(b,el('p','อันดับโลก BWF ไม่ใช่ตารางคะแนนลีก'),anchor('อันดับโลก BWF','sports.html',{sport:'badminton',section:'ranking'}));
}
function showTimeline(host,e,d){
 const days=dailySummary(e,d.rows,d.days,d.loadedDays);
 if(!days.length){host.append(note('ไม่มีช่วงวันที่ยืนยันสำหรับ Timeline'));return;}
 const max=Math.max(1,...days.map(x=>x.matches??0));
 const box=el('div');box.className='bl-timeline';
 for(const x of days){
  const line=el('div');line.className='bl-time-row';line.append(el('span',x.date));
  const track=el('div');track.className='bl-track';
  if(x.available){const bar=el('div');bar.className='bl-bar';bar.style.width=(100*x.matches/max)+'%';track.append(bar);}
  else track.classList.add('bl-unavailable');
  line.append(track,el('span',x.available?String(x.matches):'—'));box.append(line);
 }
 host.append(el('h3','Timeline จำนวน Match ตามวัน'),box,el('small','จำนวนเฉพาะ Match ที่เชื่อมหลักฐานได้ · — = ยังไม่ได้โหลด/ไม่มีในดัชนี · 0 = ไม่พบ Match ที่เชื่อมได้'));
 host.append(dataTable(['วันที่','Match','จบ','รอ','Live','เวลาแรกที่พบ','เวลาสุดท้ายที่พบ','สถานะคลัง'],days.map(x=>[x.date,x.matches,x.completed,x.scheduled,x.live,x.first,x.last,x.available?'โหลดแล้ว':x.indexed?'โหลดไม่สำเร็จ':'ไม่มีในดัชนี'])));
}


function showCatalog(){
 const host=$('series-content');host.replaceChildren();
 if(!calendar){host.append(el('p','ยังไม่ได้โหลดทะเบียนรายการ'));return;}
 const rows=seriesCatalog(calendar,$('series-search').value,$('series-level').value);
 host.append(el('p','พบ '+rows.length+' ซีรีส์ · ปีแรก/ล่าสุดและจำนวนครั้งเป็นข้อมูลทะเบียน ไม่ใช่ประวัติ Match ที่โหลดครบ'));
 const wrap=el('div');wrap.className='bl-table';const t=el('table'),h=el('thead'),tr=el('tr');
 for(const label of ['ซีรีส์','ระดับ','ปีแรก','ปีล่าสุด','จำนวนครั้งในทะเบียน','ฤดูกาลที่มีปฏิทิน'])tr.append(el('th',label));h.append(tr);t.append(h);
 const body=el('tbody');for(const s of rows){
  const r=el('tr');for(const v of [s.name,s.level||'—',s.first_year??'—',s.last_year??'—',s.editions??'—'])r.append(el('td',String(v)));
  const td=el('td');for(const y of s.available){
   const b=el('button',y);b.type='button';b.onclick=()=>{$('year').value=y;season();for(const k of ['country','level','tier','search'])$(k).value='';const e=events.find(e=>e.series===s.id);if(e){$('search').value=e.name;choose(e);$('title').scrollIntoView({block:'start'});}};td.append(b);
  }if(!s.available.length)td.textContent='ยังไม่มีปฏิทิน';r.append(td);body.append(r);
 }t.append(body);wrap.append(t);host.append(wrap);
}
function showStats(host,rows){
 const s=participantStats(rows);
 host.append(note('สถิติจาก Match จบแล้วที่ยืนยันสกอร์และตัวตนตามแหล่งข้อมูล ไม่ใช่อันดับ BWF หรือสถิติทั้งทัวร์นาเมนต์ · แยกผู้ให้บริการและประเภท ไม่รวมคนชื่อคล้าย'),el('p','Match ที่นำมาคำนวณ '+s.used+' · จบแล้วแต่ไม่ผ่านเงื่อนไข '+s.excluded));
 if(!s.rows.length){host.append(el('p','ยังไม่มีข้อมูลที่ผ่านเงื่อนไข'));return;}
 host.append(dataTable(['นักกีฬา / คู่','ประเภท','แหล่ง','แข่ง','ชนะ','แพ้','เกมได้','เกมเสีย','ผลต่างเกม','Win %'],s.rows.map(p=>[p.name,p.discipline,p.provider,p.played,p.wins,p.losses,p.gamesWon,p.gamesLost,p.gamesWon-p.gamesLost,p.winRate.toFixed(2)+'%'])));
}
function exportMatches(host,rows){
 if(!rows.length)return;
 const b=el('button','ส่งออก Match ที่แสดง (CSV)');b.type='button';b.onclick=()=>{
  const blob=new Blob([matchCsv(selected,rows)],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='badminton-'+String(selected.id).replace(/[^A-Za-z0-9_-]/g,'_')+'-'+view+'.csv';doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };host.append(b);
}

function render(){const host=$('content');host.replaceChildren();if(!selected){$('title').textContent='เลือกรายการ';$('meta').textContent='';$('tabs').hidden=true;$('discipline-box').hidden=true;host.append(el('p','เลือกประเทศและรายการจากเมนูด้านซ้าย'));return;}
 $('tabs').hidden=false;$('discipline-box').hidden=!['results','fixtures','draw','standings','stats'].includes(view);for(const b of $('tabs').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.view===view));
 $('title').textContent=selected.name;$('meta').textContent=[countryName(selected.country||'unknown'),selected.city,selected.venue,selected.from&&selected.to?selected.from+' – '+selected.to:'วันยังไม่ยืนยัน',selected.level,calendarTier(selected)||'ยังไม่ยืนยันระดับ BWF',selected.status].filter(Boolean).join(' · ');
 if(view==='standings'){showStandings(host);return;}
 if(!matchData){host.append(el('p','กำลังโหลด Match จากคลังรายวัน…'));return;}
 const d=matchData,rows=selectMatches(d.rows,view,$('discipline').value);
 if(view==='overview'){const metrics=el('div');metrics.className='bl-metrics';for(const [k,v] of [['Match ที่เชื่อมได้',d.rows.length],['จบแล้ว',selectMatches(d.rows,'results','').length],['รอ / Live',selectMatches(d.rows,'fixtures','').length],['วันโหลดสำเร็จ',d.loaded+'/'+d.expected]])metrics.append(el('span',k+' '+v));host.append(metrics,el('p','ข้อมูลจากปฏิทินและคลังรายวันเดิม ไม่ใช่จำนวน Match ทั้งหมดของรายการ'));if(validDay(selected.from))host.append(anchor('เปิดหน้ารายวัน ณ วันเริ่ม','sports.html',{sport:'badminton',date:selected.from}));if(Number.isSafeInteger(selected.prizeMoney)&&selected.prizeMoney>=0)host.append(el('p','เงินรางวัลตามปฏิทิน: '+selected.prizeMoney.toLocaleString('en-US')+' (ต้นทางไม่ระบุสกุลเงิน)'));showTimeline(host,selected,d);}
 else if(view==='quality'){host.append(el('p','วันในดัชนีที่โหลดสำเร็จ: '+d.loaded+'/'+d.expected+' · โหลดผิดพลาด: '+d.failed+' · วันแหล่งข้อมูล partial: '+d.partial),el('p','Match ที่มีหลักฐานเชื่อมกับรายการนี้: '+d.rows.length+' · Match อื่นหรือยังไม่ยืนยันในวันที่อ่าน: '+d.unlinked),el('p','ช่วงวันที่ไม่มีในดัชนี: '+(range(selected)?Math.max(0,Math.round((Date.parse(selected.to)-Date.parse(selected.from))/86400000)+1-d.expected):'ไม่ทราบ')),el('p','เวลาปฏิทิน: '+(calendar.seasons[$('year').value]?.checkedAt||'ไม่ทราบ')),note('ยังคำนวณความครบถ้วนจริงไม่ได้หากไม่มีจำนวน Match อ้างอิงจากผู้จัด'));return;}
 else if(view==='stats'){showStats(host,rows);}
 else {exportMatches(host,rows);if(view==='draw')host.append(note('แสดงรอบที่พบจาก Match จริง ไม่ใช่สายแข่งขันเต็มหรือการจับคู่รอบถัดไป'));if(rows.length){if(view==='draw'){const rounds=new Map();for(const m of rows){const k=m.round||'รอบยังไม่ยืนยัน';if(!rounds.has(k))rounds.set(k,[]);rounds.get(k).push(m);}for(const [r,list] of [...rounds].sort((a,b)=>roundOrder(a[0])-roundOrder(b[0])||a[0].localeCompare(b[0])))host.append(el('h3',r),table(list));}else host.append(table(rows));}else host.append(note('ยังไม่พบ Match ที่ยืนยันตรงกับรายการและตัวกรองนี้ ไม่ได้หมายความว่าไม่มีการแข่งขัน'));}
 if(!d.expected||d.failed||d.partial||range(selected)&&d.expected<Math.round((Date.parse(selected.to)-Date.parse(selected.from))/86400000)+1)host.append(note('คลังรายวันครอบคลุมไม่ครบหรือมีสถานะ partial โปรดตรวจหน้า Data Quality'));
}
async function choose(e){const n=++epoch;selected=e;matchData=null;tree();state();render();if(!e)return;const dates=index?.sports?.badminton?.dates||{},days=eventDays(e,dates);const d={rows:[],days,loadedDays:[],expected:days.length,loaded:0,failed:0,partial:0,unlinked:0};const seen=new Set();for(let i=0;i<days.length;i+=4){await Promise.all(days.slice(i,i+4).map(async day=>{try{const board=await get('sports-daily/badminton/'+day+'.json.gz');if(board.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))throw Error('Invalid board');d.loaded++;d.loadedDays.push(day);if(board.connectionStatus!=='ok')d.partial++;for(const m of board.matches){if(linked(m,e,day)){const key=day+'|'+m.id;if(!seen.has(key)){seen.add(key);d.rows.push(m);}}else d.unlinked++;}}catch{d.failed++;}}));if(n!==epoch)return;}if(n===epoch){matchData=d;render();}}
async function load(){const n=++loadEpoch;++epoch;++standingsEpoch;standingsData=null;standingsError='';standingsPromise=null;if($('archive').open){drawArchive();loadStandings();}selected=null;matchData=null;render();$('refresh').disabled=true;$('status').textContent='กำลังโหลดปฏิทินและดัชนี…';try{const [c,i]=await Promise.all([get('badminton-season-calendar.json'),get('sports-daily/index.json').catch(()=>null)]);if(n!==loadEpoch)return;calendar=c;index=i;options($('series-level'),[...new Set(seriesCatalog(c).map(s=>s.level||'unknown'))].sort().map(v=>[v,v]),'ทุกระดับ');showCatalog();const years=Object.keys(c.seasons||{}).filter(y=>/^\d{4}$/.test(y)).sort().reverse();if(!years.length)throw Error('ไม่พบฤดูกาล');options($('year'),years.map(y=>[y,y]));const current=new URLSearchParams(root.location.search);$('year').value=years.includes(current.get('year'))?current.get('year'):years.includes(String(new Date().getFullYear()))?String(new Date().getFullYear()):years[0];season();for(const k of ['country','level','tier','discipline'])if([...$(k).options].some(o=>o.value===current.get(k)))$(k).value=current.get(k);$('status').textContent='ปฏิทิน: '+years.length+' ฤดูกาล · ดัชนีรายวัน '+(index?'โหลดสำเร็จ':'โหลดไม่สำเร็จ')+' · ไม่รับรองว่าครบทุกลีก';const e=events.find(e=>e.id===current.get('event'));await choose(e||null);}catch(e){if(n===loadEpoch)$('status').textContent='โหลดไม่สำเร็จ: '+e.message;}finally{if(n===loadEpoch)$('refresh').disabled=false;}}
$('year').onchange=()=>{season();choose(null);};for(const k of ['country','level','tier','search'])$(k).addEventListener(k==='search'?'input':'change',()=>{if(selected&&!filterEvents([selected],{country:$('country').value,level:$('level').value,tier:$('tier').value,q:$('search').value}).length)choose(null);else{tree();state();}});$('discipline').onchange=()=>{state();render();};for(const b of $('tabs').querySelectorAll('button'))b.onclick=()=>{view=b.dataset.view;state();render();};$('archive').addEventListener('toggle',()=>{if($('archive').open){drawArchive();loadStandings();}});for(const k of ['archive-year','archive-discipline'])$(k).onchange=drawArchive;$('archive-refresh').onclick=()=>{++standingsEpoch;standingsData=null;standingsError='';standingsPromise=null;drawArchive();loadStandings();};$('series-search').oninput=showCatalog;$('series-level').onchange=showCatalog;$('refresh').onclick=load;load();
})(typeof window==='undefined'?null:window);