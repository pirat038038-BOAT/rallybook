/* Tournament start-time timeline; consumes the existing validated daily groups. */
(function(root){
'use strict';
const SPORTS={tennis:'เทนนิส',football:'ฟุตบอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
const COLORS={ms:'#2563eb',ws:'#7c3aed',md:'#15803d',wd:'#b45309',xd:'#a16207',football:'#15803d',basketball:'#c2410c',volleyball:'#2563eb',badminton:'#7c3aed',tennis:'#0e7490',unknown:'#64748b'};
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
function entrySport(e,sport){return sport==='all'?e.g.sport:sport;}
function snapshotGroup(g){
 const result={...g,matches:0,live:0,timedMatches:0,timeEligible:0,firstTime:'',lastTime:'',kickoffTimes:{},gapReasons:{conflict:0,invalid:0,missing:0},recovered:0},byId=new Map();
 for(const m of g.fixtures||[]){
  const key=m.id?'id:'+m.id:'row:'+byId.size;
  if(!byId.has(key))byId.set(key,[]);
  byId.get(key).push(m);
 }
 for(const matches of byId.values()){
  result.matches++;
  if(matches.some(m=>m.status==='live'))result.live++;
  const eligible=matches.filter(m=>!['cancelled','postponed','abandoned','walkover'].includes(m.status));
  if(!eligible.length)continue;
  result.timeEligible++;
  const values=new Set(eligible.filter(m=>m.timeValid!==false&&!m.sourceConflicts&&minute(m.time)!==null).map(m=>m.time));
  if(values.size>1||eligible.some(m=>m.sourceConflicts)){result.gapReasons.conflict++;continue;}
  if(eligible.some(m=>m.timeValid===false)){result.gapReasons.invalid++;continue;}
  if(values.size!==1){result.gapReasons.missing++;continue;}
  if(eligible.some(m=>minute(m.time)===null))result.recovered++;
  const time=[...values][0];result.timedMatches++;result.kickoffTimes[time]=(result.kickoffTimes[time]||0)+1;
  if(!result.firstTime||time<result.firstTime)result.firstTime=time;if(!result.lastTime||time>result.lastTime)result.lastTime=time;
 }
 return result;
}
function comparisonBuckets(entries,sport,lo,hi,step){
 const groups=sport==='all'?Object.keys(SPORTS):[sport];
 const bins=kickoffBuckets(entries,lo,hi,step).map(b=>({...b,bySport:{},cumulative:0,activeSports:0}));
 for(const k of groups){
  const counts=kickoffBuckets(entries.filter(e=>entrySport(e,sport)===k),lo,hi,step);
  counts.forEach((b,i)=>bins[i].bySport[k]=b.count);
 }
 let cumulative=0;for(const b of bins){b.cumulative=cumulative+=b.count;b.activeSports=Object.values(b.bySport).filter(n=>n>0).length;}
 return bins;
}
function customWindow(start,end){
 const lo=minute(start),hi=end==='24:00'?1440:minute(end);
 return lo!==null&&hi!==null&&hi>lo?[lo,hi]:null;
}
function coverageRows(entries,sport){
 const groups=sport==='all'?Object.keys(SPORTS):[sport];
 const sum=es=>{
  let eligible=0,known=0,unknown=0;
  for(const {g} of es){
   if(timeGap(g)===null){unknown++;continue;}
   eligible+=g.timeEligible;known+=g.timedMatches;
  }
  return {eligible,known,unknown,missing:eligible-known,percent:eligible?100*known/eligible:null};
 };
 return [{sport:'total',...sum(entries)},...groups.map(k=>({sport:k,...sum(entries.filter(e=>entrySport(e,sport)===k))}))];
}
function axisTicks(lo,hi,step){const ticks=[lo];for(let t=lo+step;t<hi;t+=step)ticks.push(t);if(hi>lo)ticks.push(hi);return ticks;}
function historyDates(end,days){
 if(![7,14,30,60,90,180,365].includes(days)||!/^\d{4}-\d{2}-\d{2}$/.test(end))return [];
 const d=new Date(end+'T00:00:00Z');if(!Number.isFinite(+d)||d.toISOString().slice(0,10)!==end)return [];
 return Array.from({length:days},(_,i)=>new Date(+d-(days-1-i)*86400000).toISOString().slice(0,10));
}
function historySummary(groups){
 const entries=groups.map(g=>({g:snapshotGroup(g)})),c=coverageRows(entries,'all')[0];
 return {matches:entries.reduce((n,e)=>n+e.g.matches,0),known:c.known,eligible:c.eligible,percent:c.percent};
}
function freshness(stamp,now=Date.now()){
 const age=now-Date.parse(stamp||'');return !Number.isFinite(age)||age<0?{state:'unknown',minutes:null}:{state:age>3600000?'older':'within_hour',minutes:Math.floor(age/60000)};
}
// Missing eligible kickoffs cannot be assigned to any time window.
function timeGap(g){
 const eligible=g.timeEligible,known=g.timedMatches;
 if(!Number.isSafeInteger(eligible)||!Number.isSafeInteger(known)||eligible<0||known<0||known>eligible)return null;
 return eligible-known;
}
function timeGapRows(entries){return entries.filter(e=>timeGap(e.g)>0);}
// A gap is a whole-day count. Keep it for exports even when the known
// starts are outside the selected window, without drawing a bar there.
function ganttRows(entries,lo,hi){
 return entries.map(e=>{
  const r=range(e.g);
  return {...e,r,visible:visibleRange(r,lo,hi),gap:timeGap(e.g)};
 }).filter(e=>!e.r||e.visible||e.gap>0);
}
// Geographic grouping of country/territory labels, not sports federation membership.
const CONTINENTS={asia:'เอเชีย',europe:'ยุโรป',africa:'แอฟริกา',northAmerica:'อเมริกาเหนือ',southAmerica:'อเมริกาใต้',oceania:'โอเชียเนีย',antarctica:'แอนตาร์กติกา',unknown:'ไม่ระบุ / นานาชาติ'};
const GEO={
 asia:'AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KP KR KW KG LA LB MO MY MV MN MM NP OM PK PS PH QA SA SG LK SY TW TJ TH TL TR TM AE UZ VN YE IO',
 europe:'AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB VA AX',
 africa:'DZ AO BJ BW BF BI CV CM CF TD KM CG CD DJ EG GQ ER SZ ET GA GM GH GN GW CI KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW',
 northAmerica:'AI AG AW BS BB BZ BM BQ CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC MF PM VC SX TT TC US VG VI',
 southAmerica:'AR BO BR CL CO EC FK GF GY PY PE SR UY VE',
 oceania:'AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV VU WF UM CC CX HM',
 antarctica:'AQ BV GS TF'};
const countryKey=s=>String(s??'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase().replace(/\s+/g,' ');
const countryRegions=new Map();
for(const [region,codes] of Object.entries(GEO))for(const code of codes.split(' ')){
 countryRegions.set(countryKey(code),region);
 for(const locale of ['en','th'])try{countryRegions.set(countryKey(new Intl.DisplayNames([locale],{type:'region',fallback:'none'}).of(code)),region);}catch{}
}
countryRegions.delete('');
for(const [alias,code] of Object.entries({'UK':'GB','USA':'US','United States of America':'US','England':'GB','Scotland':'GB','Wales':'GB','Northern Ireland':'GB','South Korea':'KR','Republic of Korea':'KR','North Korea':'KP','Chinese Taipei':'TW','Taiwan':'TW','Hong Kong':'HK','Czech Republic':'CZ','Türkiye':'TR','Turkey':'TR','Russia':'RU','Viet Nam':'VN','Ivory Coast':'CI','Congo DR':'CD','DR Congo':'CD','UAE':'AE','Thailand':'TH','THA':'TH','CHN':'CN','JPN':'JP','KOR':'KR','AUS':'AU','GBR':'GB','FRA':'FR','GER':'DE','DEU':'DE','ESP':'ES','ITA':'IT','BRA':'BR','ARG':'AR','IND':'IN','INA':'ID','IDN':'ID','MAS':'MY','MYS':'MY','TPE':'TW','HKG':'HK','SGP':'SG','VIE':'VN','VNM':'VN'}))countryRegions.set(countryKey(alias),countryRegions.get(countryKey(code)));
function continentOf(country){return countryRegions.get(countryKey(country))||'unknown';}
function historicalGroups(groups){
 const summarize=g=>{const x=snapshotGroup(g);return {matches:x.matches,known:x.timedMatches,eligible:x.timeEligible,gapReasons:x.gapReasons,recovered:x.recovered,hours:kickoffBuckets([{g:x}],0,1440,60).map(b=>b.count)};};
 return groups.map(g=>{
  const byId=new Map(),genderGroups={men:[],women:[],mixed:[],unknown:[]};
  for(const m of g.fixtures||[]){const key=m.id?'id:'+m.id:'row:'+byId.size;if(!byId.has(key))byId.set(key,[]);byId.get(key).push(m);}
  for(const rows of byId.values()){const values=new Set(rows.map(m=>['men','women','mixed'].includes(m.gender)?m.gender:'unknown'));const key=values.size===1?[...values][0]:'unknown';genderGroups[key].push(...rows);}
  const byGender=Object.fromEntries(Object.entries(genderGroups).map(([k,fixtures])=>[k,summarize({...g,fixtures})]));
  return {title:g.title||'',country:g.country||'',level:g.level||'',...summarize(g),byGender};
 });
}
function historicalAnalysis(days,sports,filters={}){
 const query=String(filters.query||'').trim().toLowerCase(),country=String(filters.country||'').trim().toLowerCase(),sport=filters.sport||'',continent=filters.continent||'',gender=filters.gender||'',dayType=filters.dayType||'';
 const daily=[],week=Array.from({length:7},(_,i)=>({day:i,loaded:0,known:0,hours:Array(24).fill(0)})),rank=new Map();
 for(const day of days){
  const weekday=(new Date(day.date+'T00:00:00Z').getUTCDay()+6)%7;
  if(dayType==='weekday'&&weekday>=5||dayType==='weekend'&&weekday<5)continue;
  const hours=Array(24).fill(0);let known=0,eligible=0,matches=0,loaded=0,expected=0;
  for(const id of sports){if(sport&&id!==sport)continue;expected++;const v=day.sports[id];if(v?.state!=='ok')continue;loaded++;
   for(const raw of v.groups||[]){const part=gender?raw.byGender?.[gender]:null;if(gender&&(!part||!part.matches))continue;const g=gender?{...raw,...part}:raw;if(query&&!String(g.title).toLowerCase().includes(query)||country&&String(g.country).toLowerCase()!==country||continent&&continentOf(g.country)!==continent)continue;
    matches+=g.matches;known+=g.known;eligible+=g.eligible;for(let i=0;i<24;i++)hours[i]+=g.hours[i]||0;
    const key=JSON.stringify([id,g.country,g.title,g.level]);let item=rank.get(key);if(!item){item={sport:id,title:g.title,country:g.country,level:g.level,matches:0,known:0,eligible:0,hours:Array(24).fill(0),knownDates:[],dateHours:{},dateEvidence:{},gapReasons:{conflict:0,invalid:0,missing:0},recovered:0};rank.set(key,item);}
    item.matches+=g.matches;item.known+=g.known;item.eligible+=g.eligible;for(let i=0;i<24;i++)item.hours[i]+=g.hours[i]||0;
    const evidence=item.dateEvidence[day.date]??={known:0,eligible:0};evidence.known+=g.known;evidence.eligible+=g.eligible;
    if(g.known>0){if(!item.dateHours[day.date]){item.dateHours[day.date]=Array(24).fill(0);item.knownDates.push(day.date);}for(let i=0;i<24;i++)item.dateHours[day.date][i]+=g.hours[i]||0;}
    for(const reason of Object.keys(item.gapReasons))item.gapReasons[reason]+=g.gapReasons?.[reason]||0;item.recovered+=g.recovered||0;
   }
  }
  if(loaded){const w=week[weekday];w.loaded++;w.known+=known;for(let i=0;i<24;i++)w.hours[i]+=hours[i];}
  daily.push({date:day.date,hours:loaded?hours:null,known:loaded?known:null,matches:loaded?matches:null,eligible:loaded?eligible:null,loaded,expected});
 }
 return {daily,week,ranking:[...rank.values()].sort((a,b)=>b.matches-a.matches||a.title.localeCompare(b.title))};
}
function scopeEntries(entries,selectedOnly,lowOnly){
 return entries.filter(e=>(!selectedOnly||e.checked)&&(!lowOnly||
  (timeGap(e.g)!==null&&e.g.timeEligible>0&&100*e.g.timedMatches/e.g.timeEligible<90)));
}
function cleanFavoriteWindows(input){
 const raw=Array.isArray(input)?input:input?[{name:'ค่าเดิม',...input}]:[],out=[];
 for(const item of raw){if(!item||typeof item.name!=='string'||typeof item.range!=='string'||!['15','30','60'].includes(String(item.step)))continue;
  const name=item.name.trim().slice(0,60),parts=item.range.split(','),[lo,hi]=parts.map(Number);
  if(!name||parts.length!==2||!parts.every(p=>/^\d+$/.test(p))||!Number.isInteger(lo)||!Number.isInteger(hi)||lo<0||hi>1440||hi<=lo||out.some(x=>x.name===name))continue;
  out.push({name,range:lo+','+hi,step:String(item.step)});if(out.length===20)break;
 }
 return out;
}
function historicalMetrics(model){
 const daily=model.daily.map(d=>({...d,coverage:d.eligible>0?100*d.known/d.eligible:null,missing:d.eligible===null?null:Math.max(0,d.eligible-d.known)}));
 const hours=Array.from({length:24},(_,hour)=>({hour,count:daily.reduce((n,d)=>n+(d.hours?.[hour]||0),0)})).sort((a,b)=>b.count-a.count||a.hour-b.hour);
 const countries=new Map();for(const g of model.ranking){const k=g.country||'',c=countries.get(k)||{country:k,matches:0,known:0,eligible:0};c.matches+=g.matches;c.known+=g.known;c.eligible+=g.eligible;countries.set(k,c);}
 const summarize=x=>({...x,missing:Math.max(0,x.eligible-x.known),coverage:x.eligible?100*x.known/x.eligible:null});
 return {daily,hours,countries:[...countries.values()].map(summarize).sort((a,b)=>b.matches-a.matches||a.country.localeCompare(b.country)),gaps:model.ranking.map(summarize).filter(g=>g.missing>0).sort((a,b)=>b.missing-a.missing||a.title.localeCompare(b.title)),loadedDays:daily.filter(d=>d.loaded>0).length};
}
function historicalChartPeriods(daily,maxPoints=30){
 const size=Math.max(1,Math.ceil(daily.length/maxPoints)),out=[];
 for(let i=0;i<daily.length;i+=size){const days=daily.slice(i,i+size),valid=days.filter(d=>d.loaded>0);const sum=k=>valid.reduce((n,d)=>n+(d[k]||0),0),eligible=sum('eligible'),known=sum('known');
 out.push({start:days[0].date,end:days.at(-1).date,days:days.length,loadedDays:valid.length,expected:days.reduce((n,d)=>n+d.expected,0),loaded:days.reduce((n,d)=>n+d.loaded,0),matches:valid.length?sum('matches'):null,coverage:eligible?100*known/eligible:null});}
 return out;
}
function leagueKey(g){return JSON.stringify([g.sport,g.country,g.title,g.level]);}
function geographicSummary(ranking){
 const countries=new Map(),continents=new Map();
 for(const g of ranking){
  const country=g.country||'',region=continentOf(country);
  for(const [map,key] of [[countries,country],[continents,region]]){
   if(!map.has(key))map.set(key,{key,matches:0,known:0,eligible:0,hours:Array(24).fill(0)});
   const x=map.get(key);x.matches+=g.matches;x.known+=g.known;x.eligible+=g.eligible;
   for(let i=0;i<24;i++)x.hours[i]+=g.hours[i]||0;
  }
 }
 const finish=map=>[...map.values()].map(x=>({...x,missing:Math.max(0,x.eligible-x.known),coverage:x.eligible?100*x.known/x.eligible:null})).sort((a,b)=>b.matches-a.matches||a.key.localeCompare(b.key));
 return {countries:finish(countries),continents:finish(continents)};
}
function calendarPeriods(daily,mode){
 if(!['month','year'].includes(mode))return historicalChartPeriods(daily);
 const groups=new Map();for(const d of daily){const key=d.date.slice(0,mode==='month'?7:4);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(d);}
 return [...groups.entries()].map(([key,days])=>{const p=historicalChartPeriods(days,1)[0];return {...p,key,known:days.some(d=>d.loaded>0)?days.reduce((n,d)=>n+(d.known||0),0):null,eligible:days.some(d=>d.loaded>0)?days.reduce((n,d)=>n+(d.eligible||0),0):null};});
}
function dayTypeSummary(daily){
 return ['weekday','weekend'].map(type=>{const expected=daily.filter(d=>{const w=new Date(d.date+'T00:00:00Z').getUTCDay();return type==='weekend'?w===0||w===6:w!==0&&w!==6;}),valid=expected.filter(d=>d.loaded>0),hours=Array(24).fill(0);for(const d of valid)for(let i=0;i<24;i++)hours[i]+=d.hours?.[i]||0;
  return {type,calendarDays:expected.length,loadedDays:valid.length,known:valid.reduce((n,d)=>n+(d.known||0),0),hours:hours.map(n=>valid.length?n/valid.length:null)};});
}
function timeProfile(ranking){
 return ranking.map(g=>{const known=g.hours.reduce((n,v)=>n+v,0);return {sport:g.sport,country:g.country,title:g.title,level:g.level,known,eligible:g.eligible,shares:g.hours.map(v=>known?100*v/known:null)};});
}
function scheduleProfiles(ranking){
 return ranking.map(g=>{
  const counts=g.hours,known=counts.reduce((n,v)=>n+v,0),coverage=g.eligible?100*known/g.eligible:null,days=g.knownDates?.length||0;
  const ordered=counts.map((count,hour)=>({hour,count})).sort((a,b)=>b.count-a.count||a.hour-b.hour);
  const top=known?ordered.filter(x=>x.count>0).slice(0,3):[],peak=top[0]?.hour??null;
  const q=p=>{if(!known)return null;let n=0;for(let i=0;i<24;i++){n+=counts[i];if(n>=known*p)return i;}return 23;};
  let agreeing=0;for(const d of g.knownDates||[]){const h=g.dateHours[d];if(peak!==null&&h[peak]===Math.max(...h)&&h[peak]>0)agreeing++;}
  const ready=known>=30&&days>=3&&coverage!==null&&coverage>=90;
  return {sport:g.sport,country:g.country,title:g.title,level:g.level,known,days,coverage,peak,top,median:q(.5),q25:q(.25),q75:q(.75),peakDayShare:days?100*agreeing/days:null,ready,topShare:known?100*top.reduce((n,x)=>n+x.count,0)/known:null,gapReasons:g.gapReasons||{},recovered:g.recovered||0};
 });
}
function validForecastDate(target,last){
 if(typeof target!=='string'||typeof last!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(target))return false;
 const d=new Date(target+'T00:00:00Z');return Number.isFinite(+d)&&d.toISOString().slice(0,10)===target&&target>last;
}
// Walk-forward evaluation on retained daily snapshots, not historical as-of odds or live results.
function walkForward(ranking,{windowDays=90,cutoff='9999-12-31'}={}){
 const window=[30,90,180,365].includes(Number(windowDays))?Number(windowDays):90;
 return ranking.map(g=>{
  const dates=Object.keys(g.dateEvidence||{}).filter(d=>d<cutoff).sort(),counts=Array(24).fill(0),details=[];
  let start=0,known=0,eligible=0,knownDays=0,tested=0,hit1=0,hit3=0,skipped=0,unknownTest=0;
  const add=(date,sign)=>{const e=g.dateEvidence[date];known+=sign*e.known;eligible+=sign*e.eligible;if(e.known>0)knownDays+=sign;for(let h=0;h<24;h++)counts[h]+=sign*(g.dateHours[date]?.[h]||0);};
  for(let i=0;i<dates.length;i++){
   const date=dates[i],lower=new Date(Date.parse(date+'T00:00:00Z')-window*86400000).toISOString().slice(0,10);
   while(start<i&&dates[start]<lower)add(dates[start++],-1);
   const e=g.dateEvidence[date],coverage=eligible?100*known/eligible:null,ready=known>=30&&knownDays>=3&&coverage>=90;
   if(e.known>0&&ready){
    const top=counts.map((n,h)=>({h,n})).filter(x=>x.n>0).sort((a,b)=>b.n-a.n||a.h-b.h).slice(0,3).map(x=>x.h);
    const actual=g.dateHours[date],one=actual[top[0]]||0,three=top.reduce((n,h)=>n+actual[h],0);
    tested+=e.known;hit1+=one;hit3+=three;unknownTest+=Math.max(0,e.eligible-e.known);
    details.push({date,trainKnown:known,trainDays:knownDays,trainCoverage:coverage,top,testKnown:e.known,testEligible:e.eligible,hit1:one,hit3:three});
   }else if(e.eligible>0)skipped++;
   add(date,1);
  }
  return {sport:g.sport,country:g.country,title:g.title,level:g.level,windowDays:window,testDays:details.length,skipped,tested,unknownTest,hit1,hit3,top1:tested?100*hit1/tested:null,top3:tested?100*hit3/tested:null,testCoverage:tested+unknownTest?100*tested/(tested+unknownTest):null,details};
 });
}
function distributionRows(ranking){
 return ranking.map(g=>{const known=g.hours.reduce((n,v)=>n+v,0);let cumulative=0;return {sport:g.sport,country:g.country,title:g.title,level:g.level,known,points:g.hours.map((count,hour)=>{cumulative+=count;return {hour,count,share:known?100*count/known:null,cumulative:known?100*cumulative/known:null};})};});
}
function csvCell(value){let s=String(value??'');if(/^\s*[=+\-@]/.test(s)||/^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';}
function timelineRows(entries,sport,date,lo,hi){
 const heads=['วันที่ (ไทย)','กีฬา','ประเทศ','ลีก / ทัวร์นาเมนต์','ประเภท / ระดับ','Match ทั้งหมด','Live ณ เวลาตรวจ','เริ่มคู่แรก','เริ่มคู่สุดท้าย','ทราบเวลา','จำนวนที่ควรมีเวลา','เริ่มแข่งในช่วงที่เลือก','เวลาที่ทราบในช่วง (จำนวน)','คู่ที่ยังไม่ทราบเวลา (ทั้งวัน)'];
 const data=ganttRows(entries,lo,hi).map(e=>{
  const g=e.g,d=e.desc||{},points=kickoffPoints(g,lo,hi);
  return [date,SPORTS[entrySport(e,sport)]||entrySport(e,sport),d.countryLabel||g.country,g.title,
   d.typeLabel||d.category||g.level,g.matches,g.live||0,g.firstTime,g.lastTime,
   e.gap===null?'':g.timedMatches,e.gap===null?'':g.timeEligible,
   points.reduce((n,p)=>n+p.count,0),points.map(p=>p.time+' ('+p.count+')').join(' | '),e.gap??''];
 });
 return [heads,...data];
}
function timelineCSV(entries,sport,date,lo,hi){return '\uFEFF'+timelineRows(entries,sport,date,lo,hi).map(r=>r.map(csvCell).join(',')).join('\r\n');}
function timelineSheets(entries,sport,date,lo,hi,step){
 const sports=sport==='all'?Object.keys(SPORTS):[sport];
 const bins=comparisonBuckets(entries,sport,lo,hi,step);
 return [{name:'Tournament Timeline',rows:timelineRows(entries,sport,date,lo,hi)},{name:'Start Density',rows:[['วันที่ (ไทย)','เริ่มช่วง','สิ้นสุดช่วง',...sports.map(k=>SPORTS[k]),'รวม','สะสมในช่วงที่เลือก','จำนวนกีฬาที่มีคู่เริ่ม'],...bins.map(b=>[date,hhmm(b.start),hhmm(b.end),...sports.map(k=>b.bySport[k]||0),b.count,b.cumulative,b.activeSports])]},{name:'Time Coverage',rows:[['ขอบเขต','ทราบเวลา','ควรมีเวลา','ขาดเวลา','Coverage %','รายการที่ไม่ทราบฐานคำนวณ'],...coverageRows(entries,sport).map(r=>[r.sport==='total'?'รวม':SPORTS[r.sport],r.known,r.eligible,r.missing,r.percent===null?'':Number(r.percent.toFixed(2)),r.unknown])]},{name:'Scope',rows:[['ความหมาย','รายละเอียด'],['ช่วงเวลา','เวลาเริ่มตามตารางใน snapshot ไม่ใช่เวลาจบหรือจำนวนคู่กำลังแข่ง'],['ข้อมูลสะสม','นับจากต้นช่วงที่เลือก ไม่ใช่ยอดทั้งวันเสมอ'],['TBD','คู่ที่ไม่ทราบเวลาแสดงทั้งวัน ไม่สามารถจัดลงช่วงเวลาที่เลือกได้'],['ขอบเขต','เฉพาะรายการที่แสดงและเลือกตามตัวกรอง']]}];
}
const states=new WeakMap();
function mount(panel,options){
 if(!panel||(!SPORTS[options.sport]&&options.sport!=='all'))return;
 const doc=panel.ownerDocument;
 let state=states.get(panel);
 const el=(tag,text,cls)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 if(!state){
  const wrap=el('details',undefined,'rb-timeline');wrap.open=true;wrap.style.cssText='flex-basis:100%;min-width:0;width:100%;border:1px solid #b7c9be;border-radius:8px;padding:10px;box-sizing:border-box';
  const css=el('style');css.textContent='.rb-timeline summary{cursor:pointer;font-weight:700}.rb-timeline .rb-tl-row{display:grid;grid-template-columns:200px minmax(var(--tl-width),1fr);min-width:calc(200px + var(--tl-width));border-bottom:1px solid #dbe3dd}.rb-timeline .rb-tl-name{position:sticky;left:0;z-index:2;background:#f5f8f6;color:#123f31;padding:8px;overflow-wrap:anywhere;display:flex;flex-direction:column;justify-content:center;min-width:0}.rb-timeline .rb-tl-track{position:relative;min-height:58px;background:repeating-linear-gradient(to right,#b7c9be55 0px,#b7c9be55 1px,transparent 1px,transparent var(--tl-step))}.rb-timeline .rb-tl-axis{min-height:32px}.rb-timeline .rb-tl-tick{position:absolute;top:7px;transform:translateX(-50%);white-space:nowrap;font-size:11px}.rb-timeline .rb-tl-bar{position:absolute;top:28px;height:17px;min-width:10px;max-width:100%;padding:0;border:0;border-radius:4px;cursor:pointer;box-sizing:border-box}.rb-timeline .rb-tl-bar:focus-visible{outline:3px solid #111;outline-offset:3px}.rb-timeline .rb-tl-indicator{position:absolute;top:4px;white-space:nowrap;font-size:12px;font-weight:600;transform:translateX(-50%);pointer-events:none;color:inherit}.rb-timeline .rb-tl-now{position:absolute;top:0;bottom:0;border-left:2px dashed #dc2626;pointer-events:none;z-index:1}.rb-timeline .rb-tl-scroll{overflow-x:auto;max-width:100%;border:1px solid #dbe3dd;border-radius:6px}.rb-timeline .rb-tl-controls{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:10px 0}.rb-timeline .rb-tl-name small{font-weight:400}.rb-timeline .rb-tl-name button{padding:0;background:none;border:0;color:inherit;text-align:left;text-decoration:underline;cursor:pointer;font-weight:600}.rb-timeline .rb-tl-note{font-size:13px;line-height:1.5;margin:8px 0}.rb-timeline .rb-tl-legend{display:flex;gap:10px;flex-wrap:wrap;font-size:12px;margin:8px 0}.rb-timeline .rb-tl-legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:4px;vertical-align:middle}@media(max-width:600px){.rb-timeline .rb-tl-row{grid-template-columns:145px minmax(var(--tl-width),1fr);min-width:calc(145px + var(--tl-width))}}';
  const title=el('summary',options.sport==='all'?'Master Tournament Timeline · 5 กีฬาหลัก · เวลาไทย (UTC+7)':'Tournament Time Timeline · เวลาไทย (UTC+7)');
  const note=el('p','แท่ง = เวลาเริ่มคู่แรกถึงเวลาเริ่มคู่สุดท้ายที่ทราบ ไม่ใช่เวลาแข่งขันต่อเนื่องหรือเวลาจบ · คลิกแท่งหรือชื่อรายการเพื่อดู Match','rb-tl-note');
  const controls=el('div',undefined,'rb-tl-controls');
  const windowLabel=el('label','ช่วงเวลา '),windowSelect=el('select');
  for(const [v,t] of [['0,1440','00:00–24:00'],['0,360','00:00–06:00'],['360,720','06:00–12:00'],['720,1080','12:00–18:00'],['1080,1440','18:00–24:00']]){const o=el('option',t);o.value=v;windowSelect.append(o);}windowLabel.append(windowSelect);
  const customStart=el('input'),customEnd=el('input'),customBtn=el('button','ใช้ช่วงเวลาที่กำหนด'),customMsg=el('small');
  customStart.type='time';customStart.value='12:00';customEnd.type='text';customEnd.value='24:00';customEnd.maxLength=5;customEnd.size=6;customEnd.placeholder='HH:MM / 24:00';customBtn.type='button';customMsg.setAttribute('role','status');
  const startLabel=el('label','เริ่ม '),endLabel=el('label','ถึง ');startLabel.append(customStart);endLabel.append(customEnd);
  const tickLabel=el('label','ระยะเส้นเวลา '),tickSelect=el('select');
  for(const v of [60,30,15]){const o=el('option',v+' นาที');o.value=String(v);tickSelect.append(o);}tickLabel.append(tickSelect);
  const selectedLabel=el('label'),selectedOnly=el('input');selectedOnly.type='checkbox';selectedOnly.checked=true;selectedLabel.append(selectedOnly,doc.createTextNode(' เฉพาะรายการที่ติ๊กเลือก'));
  const lowLabel=el('label'),lowOnly=el('input');lowOnly.type='checkbox';lowLabel.append(lowOnly,doc.createTextNode(' เฉพาะ Coverage ต่ำกว่า 90%'));
  const pointsLabel=el('label'),pointsOn=el('input');pointsOn.type='checkbox';pointsOn.checked=true;pointsLabel.append(pointsOn,doc.createTextNode(' แสดงจุดเวลาเริ่มแต่ละคู่'));
  const exportBtn=el('button','Export Timeline CSV'),full=el('button','ขยายเต็มหน้าจอ');exportBtn.type=full.type='button';
  full.hidden=typeof wrap.requestFullscreen!=='function'||!doc.fullscreenEnabled;
  const excel=el('button','Export Timeline Excel');excel.type='button';
  const png=el('button','Export กราฟสรุป PNG');png.type='button';
  const gantt=el('button','Export Gantt PNG');gantt.type='button';
  const saveWindow=el('button','บันทึกช่วงโปรด'),loadWindow=el('button','ใช้ช่วงโปรด');saveWindow.type=loadWindow.type='button';
  const favoriteName=el('input'),favoriteSelect=el('select'),removeWindow=el('button','ลบช่วงโปรด');favoriteName.placeholder='ชื่อช่วงโปรด';favoriteName.maxLength=60;favoriteName.setAttribute('aria-label','ชื่อช่วงโปรด');favoriteSelect.setAttribute('aria-label','ชุดช่วงโปรด');removeWindow.type='button';
  const fitLabel=el('label'),fitOn=el('input');fitOn.type='checkbox';fitLabel.append(fitOn,doc.createTextNode(' พอดีหน้าจอ'));const compactLabel=el('label'),compactOn=el('input');compactOn.type='checkbox';compactLabel.append(compactOn,doc.createTextNode(' แถวกระชับ'));
  const sortLabel=el('label','เรียง Timeline '),sortSelect=el('select');for(const [value,label] of [['default','ตามรายการเดิม'],['first','เวลาเริ่มคู่แรก'],['last','เวลาเริ่มคู่สุดท้าย'],['matches','จำนวนคู่ มาก–น้อย'],['span','ช่วงเวลา ยาว–สั้น']]){const option=el('option',label);option.value=value;sortSelect.append(option);}sortLabel.append(sortSelect);
  const minLabel=el('label','จำนวนคู่ขั้นต่ำ '),minSelect=el('select');for(const v of [0,2,5,10,20,50,100]){const option=el('option',v?String(v)+' คู่':'ทั้งหมด');option.value=String(v);minSelect.append(option);}minLabel.append(minSelect);
  controls.append(minLabel,sortLabel,fitLabel,compactLabel,windowLabel,startLabel,endLabel,customBtn,favoriteName,favoriteSelect,saveWindow,loadWindow,removeWindow,customMsg,tickLabel,selectedLabel,lowLabel,pointsLabel,exportBtn,excel,png,gantt,full);
  const legend=el('div',undefined,'rb-tl-legend'),status=el('p',undefined,'rb-tl-note');status.setAttribute('role','status');
  const scroll=el('div',undefined,'rb-tl-scroll'),unknown=el('div',undefined,'rb-tl-note');
  const density=el('div',undefined,'rb-tl-note');density.setAttribute('aria-live','polite');
  const coverage=el('div',undefined,'rb-tl-note');
  css.textContent+=' .rb-timeline.rb-tl-fit .rb-tl-row{grid-template-columns:minmax(110px,20%) minmax(0,1fr);min-width:0}.rb-timeline.rb-tl-fit .rb-tl-tick{font-size:9px}.rb-timeline.rb-tl-fit .rb-tl-indicator{font-size:10px;max-width:100%;overflow:hidden;text-overflow:ellipsis}.rb-timeline.rb-tl-compact .rb-tl-track:not(.rb-tl-axis){min-height:54px}.rb-timeline.rb-tl-compact .rb-tl-name{padding:3px 6px;font-size:12px}.rb-timeline.rb-tl-compact .rb-tl-bar{top:20px}.rb-timeline.rb-tl-compact .rb-tl-point{top:40px}.rb-timeline button.rb-tl-bar{min-height:17px;max-height:17px;margin:0;line-height:normal;appearance:none}.rb-timeline button.rb-tl-point{min-height:9px;max-height:9px;min-width:9px;max-width:9px;margin:0;line-height:normal;box-sizing:border-box;appearance:none}.rb-timeline .rb-tl-point{position:absolute;top:47px;width:9px;height:9px;border-radius:50%;border:1px solid white;transform:translateX(-50%);padding:0;z-index:2;cursor:pointer}.rb-timeline .rb-tl-point:focus-visible{outline:2px solid #111;outline-offset:2px}.rb-timeline .rb-tl-track:not(.rb-tl-axis){min-height:72px}.rb-timeline:fullscreen{background:#fff;color:#123f31;overflow:auto;padding:20px}.rb-timeline .rb-tl-density{display:flex;align-items:end;gap:2px;height:50px;margin:6px 0}.rb-timeline .rb-tl-density span{flex:1;min-width:0;background:#4d806c;min-height:1px}.rb-timeline .rb-tl-density span[data-peak]{background:#b45309}';
  wrap.append(title,css,note,controls,legend,status,coverage,density,scroll,unknown);panel.append(wrap);
  state={wrap,windowSelect,tickSelect,selectedOnly,lowOnly,pointsOn,fitOn,compactOn,sortSelect,minSelect,legend,status,coverage,density,scroll,unknown,options};
  states.set(panel,state);
  if(typeof root.ResizeObserver==='function'){let lastWidth=-1;state.axisObserver=new root.ResizeObserver(()=>{const width=scroll.clientWidth;if(width===lastWidth)return;lastWidth=width;if(state.fitOn.checked&&state.refreshAxis)state.refreshAxis();});state.axisObserver.observe(scroll);}
  for(const c of [windowSelect,tickSelect,selectedOnly,lowOnly,pointsOn,fitOn,compactOn,sortSelect,minSelect])c.addEventListener('change',()=>render(state));
  customBtn.onclick=()=>{const range=customWindow(customStart.value,customEnd.value.trim());if(!range){customMsg.textContent='กรุณาใช้ HH:MM และเวลาสิ้นสุดมากกว่าเวลาเริ่ม (24:00 ได้)';return;}
   const value=range.join(',');let option=[...windowSelect.options].find(o=>o.value===value);
   if(!option){windowSelect.querySelector('[data-custom-window]')?.remove();option=el('option',hhmm(range[0])+'–'+hhmm(range[1])+' (กำหนดเอง)');option.value=value;option.dataset.customWindow='';windowSelect.append(option);}
   windowSelect.value=value;customMsg.textContent='';render(state);};
  const favoriteKey=()=> 'rallybook.timeline.favorite.v1.'+state.options.sport;
  const readFavorites=()=>cleanFavoriteWindows(JSON.parse(root.localStorage.getItem(favoriteKey())||'null'));
  const refreshFavorites=(name='')=>{favoriteSelect.replaceChildren();try{for(const item of readFavorites()){const o=el('option',item.name+' · '+hhmm(Number(item.range.split(',')[0]))+'–'+hhmm(Number(item.range.split(',')[1])));o.value=item.name;favoriteSelect.append(o);}if(name)favoriteSelect.value=name;}catch{customMsg.textContent='อ่านช่วงโปรดไม่ได้';}};
  refreshFavorites();
  saveWindow.onclick=()=>{try{const name=favoriteName.value.trim().slice(0,60)||'ช่วงโปรด',items=readFavorites(),item={name,range:windowSelect.value,step:tickSelect.value},index=items.findIndex(x=>x.name===name);
   if(index<0){if(items.length>=20)throw Error('บันทึกได้สูงสุด 20 ชุดต่อกีฬา');items.push(item);}else items[index]=item;
   root.localStorage.setItem(favoriteKey(),JSON.stringify(cleanFavoriteWindows(items)));refreshFavorites(name);customMsg.textContent='บันทึกช่วงโปรดในเบราว์เซอร์แล้ว';
  }catch(e){customMsg.textContent=e.message||'บันทึกช่วงโปรดไม่ได้';}};
  loadWindow.onclick=()=>{try{const saved=readFavorites().find(x=>x.name===favoriteSelect.value);if(!saved)throw Error('ยังไม่มีช่วงโปรด');const [lo,hi]=saved.range.split(',').map(Number);customStart.value=hhmm(lo);customEnd.value=hhmm(hi);tickSelect.value=saved.step;favoriteName.value=saved.name;customBtn.click();}catch(e){customMsg.textContent=e.message||'อ่านช่วงโปรดไม่สำเร็จ';}};
  removeWindow.onclick=()=>{try{const name=favoriteSelect.value;if(!name)return;root.localStorage.setItem(favoriteKey(),JSON.stringify(readFavorites().filter(x=>x.name!==name)));refreshFavorites();customMsg.textContent='ลบช่วงโปรดแล้ว';}catch{customMsg.textContent='ลบช่วงโปรดไม่ได้';}};
  gantt.onclick=()=>{try{const o=state.options,[lo,hi]=windowSelect.value.split(',').map(Number),step=Number(tickSelect.value),rows=ganttRows(scopeEntries(o.entries,selectedOnly.checked,lowOnly.checked).filter(e=>Number(e.g.matches||0)>=Number(minSelect.value)),lo,hi);
    if(!rows.length)throw Error('ไม่มีรายการในช่วงที่เลือก');if(rows.length>120)throw Error('กรุณากรองให้เหลือไม่เกิน 120 รายการต่อภาพ');
    const canvas=doc.createElement('canvas'),ticks=axisTicks(lo,hi,step),x=330,w=Math.max(1400,x+ticks.length*60),h=100+rows.length*52;canvas.width=w;canvas.height=h;const ctx=canvas.getContext('2d');if(!ctx)throw Error('Canvas ไม่พร้อม');
    const pos=t=>x+(w-x-20)*(t-lo)/(hi-lo);ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);ctx.fillStyle='#123f31';ctx.font='bold 20px sans-serif';ctx.fillText('Rallybook · '+o.date+' · '+hhmm(lo)+'–'+hhmm(hi)+' ICT',16,26);ctx.font='14px sans-serif';ctx.fillText('เวลาเริ่มคู่แรก–คู่สุดท้ายตามตาราง / ไม่ใช่เวลาจบ',16,49);
    for(const t of ticks){const xx=pos(t);ctx.strokeStyle='#dbe3dd';ctx.beginPath();ctx.moveTo(xx,80);ctx.lineTo(xx,h);ctx.stroke();ctx.fillStyle='#123f31';ctx.font='12px sans-serif';ctx.textAlign=t===hi?'right':t===lo?'left':'center';ctx.fillText(hhmm(t),xx,75);}
    ctx.textAlign='left';rows.forEach((e,i)=>{const y=90+i*52,g=e.g,kind=o.sport==='all'?entrySport(e,o.sport):category(g,o.sport);ctx.fillStyle='#123f31';ctx.font='bold 14px sans-serif';ctx.fillText((o.sport==='all'?SPORTS[g.sport]+' · ':'')+g.title,12,y+15,x-20);ctx.font='12px sans-serif';ctx.fillText([e.desc?.countryLabel||g.country,e.desc?.typeLabel||g.level,g.matches+' Match',e.gap>0?'ขาดเวลา '+e.gap+' คู่ (ทั้งวัน)':''].filter(Boolean).join(' · '),12,y+33,x-20);
     if(e.visible){const rr=e.visible;ctx.fillStyle=COLORS[kind]||COLORS.unknown;ctx.fillRect(Math.min(pos(rr.first),w-26),y+20,Math.max(5,pos(rr.last)-pos(rr.first)),12);ctx.fillStyle='#123f31';ctx.fillText(hhmm(e.r.first)+'–'+hhmm(e.r.last)+' · '+g.matches+' Match',Math.max(x,Math.min(pos(rr.first),w-180)),y+15);if(pointsOn.checked){ctx.fillStyle=COLORS[kind]||COLORS.unknown;for(const p of kickoffPoints(g,lo,hi)){ctx.beginPath();ctx.arc(pos(p.minute),y+39,3,0,Math.PI*2);ctx.fill();}}}
     else{
      const label=e.gap>0?'TBD / ยังไม่ทราบเวลา (ทั้งวัน)':e.gap===null?'ไม่ทราบฐานคำนวณ':
       g.timeEligible===0?'ไม่มีคู่ที่เข้าเกณฑ์เวลา':'ไม่มีช่วงเวลาให้แสดง';
      ctx.fillStyle='#64748b';ctx.fillText(label,x+8,y+25);
     }
     ctx.strokeStyle='#dbe3dd';ctx.beginPath();ctx.moveTo(0,y+49);ctx.lineTo(w,y+49);ctx.stroke();});
    const now=bangkok();if(now.date===o.date&&now.minute>=lo&&now.minute<hi){ctx.strokeStyle='#dc2626';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(pos(now.minute),80);ctx.lineTo(pos(now.minute),h);ctx.stroke();ctx.setLineDash([]);}
    canvas.toBlob(blob=>{if(!blob){customMsg.textContent='สร้าง Gantt PNG ไม่สำเร็จ';return;}const url=root.URL.createObjectURL(blob),a=el('a');a.href=url;a.download='Rallybook-gantt-'+o.sport+'-'+o.date+'.png';a.click();root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);},'image/png');
   }catch(e){customMsg.textContent='Export Gantt ไม่สำเร็จ: '+e.message;}};
  png.onclick=()=>{try{const o=state.options,[lo,hi]=windowSelect.value.split(',').map(Number),step=Number(tickSelect.value),entries=scopeEntries(o.entries,selectedOnly.checked,lowOnly.checked).filter(e=>Number(e.g.matches||0)>=Number(minSelect.value)),bins=comparisonBuckets(entries,o.sport,lo,hi,step),canvas=doc.createElement('canvas');
    const sports=o.sport==='all'?Object.keys(SPORTS):[o.sport],w=Math.max(1200,100+bins.length*38),h=510+sports.length*34;canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d');if(!ctx)throw Error('Canvas ไม่พร้อม');ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);ctx.fillStyle='#123f31';ctx.font='bold 22px sans-serif';ctx.fillText('Rallybook · '+o.date+' · '+hhmm(lo)+'–'+hhmm(hi)+' ICT',24,32);
    ctx.font='15px sans-serif';ctx.fillText('จำนวนคู่ตามเวลาเริ่มที่ทราบ / ไม่ใช่ Live',24,58);
    const x=100,y=95,bw=(w-x-25)/bins.length,peak=Math.max(1,...bins.map(b=>b.count)),maxC=Math.max(1,...bins.map(b=>b.cumulative));
    for(let i=0;i<bins.length;i++){const b=bins[i],height=b.count/peak*145;ctx.fillStyle='#4d806c';ctx.fillRect(x+i*bw+3,y+170-height,Math.max(1,bw-6),height);ctx.fillStyle='#123f31';ctx.font='12px sans-serif';ctx.fillText(String(b.count),x+i*bw+4,y+165-height);ctx.fillText(hhmm(b.start),x+i*bw+2,y+190);}
    ctx.fillStyle='#123f31';ctx.font='15px sans-serif';ctx.fillText('จำนวนสะสมภายในช่วงที่เลือก',24,320);ctx.strokeStyle='#2563eb';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(x,435);
    bins.forEach((b,i)=>ctx.lineTo(x+(i+1)*bw,435-95*b.cumulative/maxC));ctx.stroke();ctx.fillText(String(bins.at(-1)?.cumulative||0),w-55,335);
    const maxSport=Math.max(1,...bins.flatMap(b=>Object.values(b.bySport)));
    sports.forEach((k,r)=>{const yy=475+r*34;ctx.fillStyle='#123f31';ctx.font='13px sans-serif';ctx.fillText(SPORTS[k],8,yy+19);bins.forEach((b,i)=>{const n=b.bySport[k]||0;ctx.fillStyle='rgba(37,99,235,'+(0.08+0.78*n/maxSport)+')';ctx.fillRect(x+i*bw,yy,bw-1,30);ctx.fillStyle=n/maxSport>0.65?'#fff':'#123f31';ctx.fillText(String(n),x+i*bw+5,yy+20);});});
    canvas.toBlob(blob=>{if(!blob){customMsg.textContent='สร้าง PNG ไม่สำเร็จ';return;}const url=root.URL.createObjectURL(blob),a=el('a');a.href=url;a.download='Rallybook-start-summary-'+o.sport+'-'+o.date+'.png';a.click();root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);},'image/png');
   }catch(e){customMsg.textContent='Export PNG ไม่สำเร็จ: '+e.message;}};
  wrap.addEventListener('toggle',()=>{if(wrap.open)updateClock(state);});
  exportBtn.onclick=()=>{const o=state.options,[lo,hi]=state.windowSelect.value.split(',').map(Number),entries=scopeEntries(o.entries,selectedOnly.checked,lowOnly.checked).filter(e=>Number(e.g.matches||0)>=Number(minSelect.value));
   const url=root.URL.createObjectURL(new Blob([timelineCSV(entries,o.sport,o.date,lo,hi)],{type:'text/csv;charset=utf-8'})),a=el('a');a.href=url;a.download='Rallybook-timeline-'+o.sport+'-'+o.date+'.csv';a.click();root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);};
  excel.onclick=()=>{try{const o=state.options,[lo,hi]=state.windowSelect.value.split(',').map(Number),entries=scopeEntries(o.entries,selectedOnly.checked,lowOnly.checked).filter(e=>Number(e.g.matches||0)>=Number(minSelect.value)),X=root.RallybookExcel;if(!X?.workbook)throw Error('ระบบ Excel ยังไม่พร้อม');
   const bytes=X.workbook(timelineSheets(entries,o.sport,o.date,lo,hi,Number(tickSelect.value))),url=root.URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=el('a');a.href=url;a.download='Rallybook-timeline-'+o.sport+'-'+o.date+'.xlsx';a.click();root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
  }catch(e){state.status.textContent+=' · Export Excel ไม่สำเร็จ: '+e.message;}};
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
  const all=scopeEntries(o.entries,s.selectedOnly.checked,s.lowOnly.checked).filter(e=>Number(e.g.matches||0)>=Number(s.minSelect.value));
  const rows=all.map(e=>({...e,r:range(e.g),kind:o.sport==='all'?entrySport(e,o.sport):category(e.g,o.sport)}));
  const timed=rows.filter(e=>visibleRange(e.r,lo,hi)),missing=timeGapRows(rows),unplaced=rows.filter(e=>!e.r&&!(timeGap(e.g)>0)),outside=rows.filter(e=>e.r&&!visibleRange(e.r,lo,hi));
  const sortMode=s.sortSelect.value;if(sortMode!=='default'){const compare=(a,b)=>sortMode==='first'?a.r.first-b.r.first:sortMode==='last'?a.r.last-b.r.last:sortMode==='matches'?(b.g.matches||0)-(a.g.matches||0):(b.r.last-b.r.first)-(a.r.last-a.r.first);timed.sort((a,b)=>compare(a,b)||String(a.g.title).localeCompare(String(b.g.title)));}
  s.legend.replaceChildren();
  const keys=o.sport==='all'?Object.keys(SPORTS):o.sport==='tennis'?Object.keys(LABELS):[o.sport];
  for(const k of keys){const label=el('span'),dot=el('i');dot.style.background=COLORS[k];label.append(dot,doc.createTextNode(LABELS[k]||SPORTS[k]));s.legend.append(label);}
  const nowLabel=el('span','เส้นประแดง = เวลาปัจจุบัน');nowLabel.style.color='#b91c1c';s.legend.append(nowLabel);
  s.status.textContent='วันที่ '+o.date+' · '+timed.length+' รายการในช่วงที่เลือก · คู่ที่ยังไม่ทราบเวลา (ทั้งวัน) '+missing.reduce((n,e)=>n+timeGap(e.g),0)+' คู่ จาก '+missing.length+' รายการ · ช่วงเวลาที่ทราบอยู่นอกช่วง '+outside.length+' รายการ';
  s.clock=el('span');s.status.append(doc.createTextNode(' · '),s.clock);
  s.coverage.replaceChildren(el('strong','ความครบถ้วนเวลาเริ่มตามรายการที่เลือก (ทั้งวัน)'));
  for(const c of coverageRows(all,o.sport)){if(o.sport!=='all'&&c.sport!=='total')continue;const p=el('p',(c.sport==='total'?'รวม':SPORTS[c.sport])+': '+c.known+'/'+c.eligible+' · '+(c.percent===null?'ไม่มีฐานคำนวณ':c.percent.toFixed(2)+'%')+' · ขาด '+c.missing+(c.unknown?' · ไม่ทราบฐานคำนวณ '+c.unknown+' รายการ':''));s.coverage.append(p);}
  if(o.scopeNote)s.coverage.append(el('p',o.scopeNote));
  if(o.freshnessRows?.length){const detail=el('details');detail.append(el('summary','สถานะตรวจดัชนีรายชั่วโมง · '+o.freshnessRows.length+' กีฬา'));
   for(const row of o.freshnessRows){const f=freshness(row.stamp);detail.append(el('p',(SPORTS[row.id]||row.id)+' · '+(f.state==='unknown'?'ไม่ทราบเวลาตรวจ':f.minutes+' นาที · '+(f.state==='older'?'เกิน 1 ชม.':'ภายใน 1 ชม.'))+(row.cached?' · ดัชนีเดิม':'')+(row.error?' · โหลดรายละเอียดไม่สำเร็จ':'')+(row.loadedAt?' · โหลดรายละเอียดล่าสุด '+new Date(row.loadedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'') ));}detail.append(el('small','เวลาตรวจดัชนีไม่ใช่หลักฐานว่าเวลาเริ่มของทุกคู่ได้รับการยืนยันใหม่'));s.coverage.append(detail);}
  const bins=comparisonBuckets(all,o.sport,lo,hi,step),peak=Math.max(0,...bins.map(b=>b.count)),total=bins.reduce((n,b)=>n+b.count,0);
  s.density.replaceChildren(el('strong','จำนวนคู่ตามเวลาเริ่มที่ทราบจากตาราง (ไม่ใช่จำนวน Live)'));
  if(total){const peakText=bins.filter(b=>b.count===peak).map(b=>hhmm(b.start)+'–'+hhmm(b.end)).join(', ');s.density.append(el('p','เริ่มแข่งในช่วง '+total+' คู่ · สูงสุด '+peak+' คู่ / '+step+' นาที · '+peakText));
   const scroll=el('div');scroll.style.overflowX='auto';
   const chart=el('div',undefined,'rb-tl-density');chart.style.cssText='height:125px;min-width:'+Math.max(440,bins.length*58)+'px;align-items:stretch';chart.setAttribute('aria-label','กราฟจำนวนคู่ที่เริ่มในแต่ละช่วงเวลา');
   for(const b of bins){const col=el('div');col.style.cssText='flex:1;display:flex;flex-direction:column;justify-content:end;text-align:center;min-width:0;font-size:11px';const num=el('b',String(b.count));const bar=el('span');bar.style.cssText='flex:none;display:block;height:'+(85*b.count/peak)+'px;min-height:0';bar.title=hhmm(b.start)+'–'+hhmm(b.end)+' : '+b.count+' Match';if(b.count===peak)bar.dataset.peak='';col.append(num,bar,el('small',hhmm(b.start)));chart.append(col);}scroll.append(chart);
   const ns='http://www.w3.org/2000/svg',svg=doc.createElementNS(ns,'svg'),w=Math.max(440,bins.length*58),h=125;svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.style.cssText='display:block;width:100%;min-width:'+w+'px';svg.setAttribute('role','img');svg.setAttribute('aria-label','กราฟจำนวนคู่เริ่มสะสมในช่วงที่เลือก');
   const poly=doc.createElementNS(ns,'polyline'),pts=['0,100'];bins.forEach((b,i)=>pts.push(((i+1)*w/bins.length)+','+(100-85*b.cumulative/total)));poly.setAttribute('points',pts.join(' '));poly.setAttribute('fill','none');poly.setAttribute('stroke','#2563eb');poly.setAttribute('stroke-width','2');svg.append(poly);
   const caption=el('p','กราฟเส้นสะสม · รวม '+total+' คู่ ณ สิ้นช่วง '+hhmm(hi));scroll.append(caption,svg);s.density.append(scroll);
   const sports=o.sport==='all'?Object.keys(SPORTS):[o.sport],heat=el('div');heat.style.overflowX='auto';const table=el('table');table.style.cssText='border-collapse:collapse;min-width:'+Math.max(440,110+bins.length*48)+'px';const head=el('tr');head.append(el('th','กีฬา / เวลา'));for(const b of bins)head.append(el('th',hhmm(b.start)));table.append(head);
   const maxSport=Math.max(1,...bins.flatMap(b=>Object.values(b.bySport)));for(const k of sports){const tr=el('tr');tr.append(el('th',SPORTS[k]));for(const b of bins){const n=b.bySport[k]||0,td=el('td',String(n));td.style.cssText='text-align:center;padding:5px;background:rgba(37,99,235,'+(0.08+0.78*n/maxSport)+');color:'+(n/maxSport>0.65?'white':'#123f31');td.title=SPORTS[k]+' '+hhmm(b.start)+'–'+hhmm(b.end)+' : '+n+' คู่';tr.append(td);}table.append(tr);}heat.append(table);s.density.append(el('strong','Heatmap · จำนวนคู่เริ่มแยกตามกีฬา'),heat);
  }else s.density.append(el('p','ไม่มีเวลาเริ่มที่ยืนยันได้ในช่วงนี้'));
  if(total){
   const detail=el('details'),summary=el('summary','ตารางเวลาเริ่ม · จำนวนสะสม'+(o.sport==='all'?' · เปรียบเทียบ 5 กีฬา':''));detail.append(summary);
   const sports=o.sport==='all'?Object.keys(SPORTS):[o.sport],box=el('div');box.style.overflowX='auto';
   const table=el('table'),head=el('thead'),hr=el('tr');for(const h of ['ช่วงเวลา',...sports.map(k=>SPORTS[k]),'รวม','สะสม',...(o.sport==='all'?['กีฬาที่มีคู่เริ่ม']:[])])hr.append(el('th',h));head.append(hr);table.append(head);
   const body=el('tbody');for(const b of bins){const tr=el('tr');if(b.activeSports>1)tr.style.background='#eef5f1';for(const v of [hhmm(b.start)+'–'+hhmm(b.end),...sports.map(k=>b.bySport[k]||0),b.count,b.cumulative,...(o.sport==='all'?[b.activeSports]:[])])tr.append(el('td',String(v)));body.append(tr);}table.append(body);box.append(table);detail.append(box);
   if(o.sport==='all')detail.append(el('p','ช่วงที่มีกีฬาเริ่มแข่งร่วมกัน ≥ 2 ชนิด: '+bins.filter(b=>b.activeSports>1).length+' ช่วง · ไม่ได้หมายถึงการแข่งขันกำลังดำเนินอยู่พร้อมกัน'));
   s.density.append(detail);
  }
  const left=s.scroll.scrollLeft;s.scroll.replaceChildren();
  s.wrap.classList.toggle('rb-tl-fit',s.fitOn.checked);s.wrap.classList.toggle('rb-tl-compact',s.compactOn.checked);
  s.scroll.style.setProperty('--tl-width',s.fitOn.checked?'0px':Math.max(720,(hi-lo)/step*44)+'px');s.scroll.style.setProperty('--tl-step',Math.min(100,pct(lo+step))+'%');
  const makeRow=()=>{const row=el('div',undefined,'rb-tl-row'),name=el('div',undefined,'rb-tl-name'),track=el('div',undefined,'rb-tl-track');row.append(name,track);s.scroll.append(row);return {name,track};};
  const line=track=>{const n=el('span',undefined,'rb-tl-now');n.hidden=true;n.setAttribute('aria-hidden','true');track.append(n);};
  const axis=makeRow();axis.name.textContent='ลีก / ทัวร์นาเมนต์';axis.track.classList.add('rb-tl-axis');
  s.refreshAxis=()=>{axis.track.querySelectorAll('.rb-tl-tick').forEach(t=>t.remove());
  const labelStep=s.fitOn.checked?Math.max(step,Math.ceil((hi-lo)/Math.max(2,Math.floor((s.scroll.clientWidth-120)/48))/step)*step):step;
  for(const t of axisTicks(lo,hi,labelStep)){const tick=el('span',hhmm(t),'rb-tl-tick');tick.style.left=pct(t)+'%';if(t===lo)tick.style.transform='none';if(t===hi)tick.style.transform='translateX(-100%)';axis.track.append(tick);}};s.refreshAxis();line(axis.track);
  const labelFor=e=>[o.sport==='all'?SPORTS[e.g.sport]:'',e.g.title,e.desc.countryLabel||e.g.country,e.desc.typeLabel||e.desc.category||e.g.level].filter(Boolean).join(' · ');
  const counts=e=>e.g.matches+' Match · Live '+(e.g.live||0)+' · '+(timeGap(e.g)===null?'ไม่ทราบฐานคำนวณ':e.g.timeEligible===0?'ไม่มีคู่ที่เข้าเกณฑ์เวลา':'ทราบเวลา '+e.g.timedMatches+'/'+e.g.timeEligible);
  const open=e=>{if(typeof e.open==='function')e.open();};
  for(const e of timed){const rr=visibleRange(e.r,lo,hi),{name,track}=makeRow(),btn=el('button',(o.sport==='all'?SPORTS[e.g.sport]+' · ':'')+e.g.title);btn.type='button';btn.onclick=()=>open(e);name.append(btn,el('small',[e.desc.countryLabel||e.g.country,e.desc.typeLabel||e.desc.category||e.g.level].filter(Boolean).join(' · ')),el('small',counts(e)));
   const label=hhmm(e.r.first)+'–'+hhmm(e.r.last)+' · '+e.g.matches+' Match',indicator=el('span',label,'rb-tl-indicator');const middle=pct((rr.first+rr.last)/2);indicator.style.left=middle+'%';if(middle<15){indicator.style.transform='none';indicator.style.left='0';}else if(middle>85){indicator.style.transform='translateX(-100%)';indicator.style.left='100%';}
   const bar=el('button',undefined,'rb-tl-bar');bar.type='button';bar.style.left=pct(rr.first)+'%';bar.style.width=(pct(rr.last)-pct(rr.first))+'%';bar.style.background=COLORS[e.kind];if(rr.first===rr.last)bar.style.transform='translateX(-50%)';bar.title=labelFor(e)+' | '+label+' | '+counts(e);bar.setAttribute('aria-label',bar.title);bar.onclick=()=>open(e);track.append(indicator,bar);
   if(s.pointsOn.checked)for(const point of kickoffPoints(e.g,lo,hi)){const dot=el('button',undefined,'rb-tl-point');dot.type='button';dot.style.left=pct(point.minute)+'%';dot.style.background=COLORS[e.kind];dot.title=point.time+' · '+point.count+' Match';dot.setAttribute('aria-label',e.g.title+' '+dot.title);dot.onclick=()=>open(e);track.append(dot);}
   line(track);
  }
  if(!timed.length)s.scroll.append(el('p','ไม่มีรายการที่ทราบเวลาในช่วงที่เลือก','rb-tl-note'));
  s.unknown.replaceChildren();
  if(missing.length){s.unknown.append(el('strong','TBD / คู่ที่ยังไม่ทราบเวลา (ทั้งวัน — ไม่จัดลงช่วงเวลา)'));for(const e of missing){const p=el('p'),b=el('button',labelFor(e)+' · ขาดเวลา '+timeGap(e.g)+' คู่ · '+counts(e));b.type='button';b.onclick=()=>open(e);p.append(b);s.unknown.append(p);}}
  if(unplaced.length){s.unknown.append(el('strong','รายการที่ไม่มีช่วงเวลาให้แสดง'));for(const e of unplaced){const p=el('p'),b=el('button',labelFor(e)+' · '+counts(e));b.type='button';b.onclick=()=>open(e);p.append(b);s.unknown.append(p);}}
  s.scroll.scrollLeft=left;updateClock(s);
 }
}
const api={minute,hhmm,range,visibleRange,category,bangkok,kickoffPoints,kickoffBuckets,snapshotGroup,comparisonBuckets,timelineRows,timelineCSV,timelineSheets,customWindow,coverageRows,axisTicks,historyDates,historySummary,historicalGroups,historicalAnalysis,historicalMetrics,historicalChartPeriods,CONTINENTS,continentOf,leagueKey,geographicSummary,calendarPeriods,dayTypeSummary,timeProfile,scheduleProfiles,validForecastDate,walkForward,distributionRows,scopeEntries,cleanFavoriteWindows,freshness,timeGap,timeGapRows,ganttRows,mount};
if(typeof module==='object'&&module.exports)module.exports=api;
else root.RallybookTournamentTimeline=api;
})(typeof window!=='undefined'?window:globalThis);
