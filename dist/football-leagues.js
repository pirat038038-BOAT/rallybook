/* Football League Center V13 — read-only view of the retained archive. */
'use strict';
const V13_TABS={overview:'ภาพรวม',standings:'ตารางคะแนน',history:'ประวัติอันดับ / เปรียบเทียบ',results:'ผลการแข่งขัน',fixtures:'โปรแกรมล่วงหน้า',calendar:'ปฏิทิน',teams:'ทีม',coverage:'ความครบถ้วน'};
const v13Key=e=>JSON.stringify([e.country,e.category,e.name]);
const v13Text=x=>x==null||x===''?'—':String(x);
const v13Day=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x+'T00:00:00Z'))&&new Date(x+'T00:00:00Z').toISOString().slice(0,10)===x;
const v13Stamp=r=>typeof r.start==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(r.start)?Date.parse(r.start):NaN;
const v13NativeSeason=k=>typeof k==='string'?(/^ESPN\|soccer\/(?!all\|)[a-z0-9._-]+\|(\d{4})$/.exec(k)?.[1]||''):'';
function v13MatchSeason(r){
 const keys=[...new Set(Array.isArray(r.tableKeys)?r.tableKeys:[])];
 return keys.length===1?v13NativeSeason(keys[0]):'';
}
function v13Seasons(e){
 return [...new Set([...(e?.seasons||[]),...(e?.matchRows||[]).map(v13MatchSeason)].filter(Boolean).map(String))].sort((a,b)=>b.localeCompare(a,undefined,{numeric:true}));
}
function v13Snapshots(e,season){
 return (e?.tableSnapshots||[]).map((t,i)=>({t,i,rows:(t.rows||[]).filter(r=>!season||String(r.season??'')===season)})).filter(x=>x.rows.length).sort((a,b)=>(Date.parse(b.t.checkedAt)||0)-(Date.parse(a.t.checkedAt)||0)||a.i-b.i);
}
function v13Scope(e,season){
 const rows=e?.matchRows||[];
 if(!season)return rows;
 // Never infer a season from a calendar year or a team name.
 return rows.filter(r=>v13MatchSeason(r)===season);
}
function v13Partition(rows,now,confirmed,validScore){
 const result={results:[],fixtures:[],pending:[],live:[]};
 for(const r of rows){
  const stamp=v13Stamp(r);
  if(confirmed(r)&&validScore(r))result.results.push(r);
  else if(r.status==='scheduled'&&r.kickoffConfirmed!==false&&Number.isFinite(stamp)&&stamp>=now&&!r.sourceConflicts?.length&&!(!Array.isArray(r.sourceConflicts)&&r.sourceConflicts))result.fixtures.push(r);
  else if(r.status==='live')result.live.push(r);
  else result.pending.push(r);
 }
 const asc=(a,b)=>(Number.isFinite(v13Stamp(a))?v13Stamp(a):Infinity)-(Number.isFinite(v13Stamp(b))?v13Stamp(b):Infinity)||String(a.id).localeCompare(String(b.id));
 result.fixtures.sort(asc);result.results.sort((a,b)=>{const x=v13Stamp(a),y=v13Stamp(b);if(!Number.isFinite(x)||!Number.isFinite(y)){if(Number.isFinite(x)!==Number.isFinite(y))return Number.isFinite(x)?-1:1;return String(a.id).localeCompare(String(b.id))}return y-x||String(a.id).localeCompare(String(b.id))});
 return result;
}
function v13Filter(rows,from,to,team){
 if((from&&!v13Day(from))||(to&&!v13Day(to))||(from&&to&&from>to))return null;
 const q=String(team||'').trim().toLocaleLowerCase();
 return rows.filter(r=>(!from||v13Day(r.date)&&r.date>=from)&&(!to||v13Day(r.date)&&r.date<=to)&&(!q||[r.a,r.b].some(x=>String(x??'').toLocaleLowerCase().includes(q))));
}
function v13ThaiDate(stamp){return Number.isFinite(stamp)?new Date(stamp+7*3600000).toISOString().slice(0,10):''}
function v13DateAdd(day,n){return v13Day(day)?new Date(Date.parse(day+'T00:00:00Z')+n*86400000).toISOString().slice(0,10):''}
function v13Range(value,now=Date.now()){
 const today=v13ThaiDate(now);if(value==='tomorrow')return [v13DateAdd(today,1),v13DateAdd(today,1)];
 if(value==='0')return [today,today];
 if(['3','7','14','30','90'].includes(value))return [today,v13DateAdd(today,Number(value)-1)];
 return ['',''];
}
function v13Calendar(rows,mode='day'){
 const groups=new Map();
 for(const r of rows){const t=v13Stamp(r);if(!Number.isFinite(t))continue;
  const day=v13ThaiDate(t),d=new Date(day+'T00:00:00Z'),key=mode==='month'?day.slice(0,7):mode==='week'?v13DateAdd(day,-((d.getUTCDay()+6)%7)):day;
  if(!groups.has(key))groups.set(key,{key,rows:[],minutes:new Map()});const g=groups.get(key);g.rows.push(r);
  const local=new Date(t+7*3600000),minute=local.getUTCHours()*60+local.getUTCMinutes();
  if(!g.minutes.has(minute))g.minutes.set(minute,[]);g.minutes.get(minute).push(r);
 }
 return [...groups.values()].sort((a,b)=>a.key.localeCompare(b.key)).map(g=>({...g,minutes:[...g.minutes].sort((a,b)=>a[0]-b[0])}));
}
// Compare only observed snapshots of the same source competition, never reconstructed standings.
function v13Feed(t){
 const m=/^ESPN\|(soccer\/[a-z0-9._-]+)\|(\d{4})$/.exec(String(t?.key??''));
 if(!m||t.provider!=='ESPN'||!Array.isArray(t.rows)||!t.rows.length||!t.rows.every(r=>String(r.season??'')===m[2]))return null;
 return {league:m[1],season:m[2]};
}
function v13ObservedTime(t){return typeof t?.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(t.checkedAt)?Date.parse(t.checkedAt):NaN}
function v13Week(stamp){const day=v13ThaiDate(stamp);return day?v13DateAdd(day,-((new Date(day+'T00:00:00Z').getUTCDay()+6)%7)):''}
function v13HistoryChoices(entry,base,mode,now=Date.now()){
 const feed=v13Feed(base?.t),time=v13ObservedTime(base?.t);if(!feed||!Number.isFinite(time)||time>now)return [];
 const week=v13Week(time),prev=v13DateAdd(week,-7);
 const candidates=v13Snapshots(entry,'').filter(x=>{
  const f=v13Feed(x.t),t=v13ObservedTime(x.t);
  if(!f||f.league!==feed.league||x.i===base.i||!Number.isFinite(t)||t>=time)return false;
  if(mode==='week')return f.season===feed.season&&v13Week(t)===prev;
  if(mode==='season')return Number(f.season)===Number(feed.season)-1;
  return Number(f.season)<=Number(feed.season);
 });
 // Same source key + same observation timestamp is ambiguous; do not choose arbitrarily.
 const counts=new Map();for(const x of candidates){const k=x.t.key+'|'+v13ObservedTime(x.t);counts.set(k,(counts.get(k)||0)+1)}
 return candidates.filter(x=>counts.get(x.t.key+'|'+v13ObservedTime(x.t))===1);
}
function v13Int(x,min=0){return (typeof x==='number'||typeof x==='string'&&/^-?\d+$/.test(x))&&Number.isSafeInteger(Number(x))&&Number(x)>=min?Number(x):null}
function v13HistoryRows(snap,view){
 const rows=snap?.t?.rows||[],counts=new Map(),out=new Map();
 for(const r of rows){const k=r.teamKey;if(typeof k==='string')counts.set(k,(counts.get(k)||0)+1)}
 for(const r of rows){
  const k=r.teamKey,scope=typeof r.scope==='string'?r.scope.trim():'';
  if(typeof k!=='string'||!/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(k)||k.split('|').at(-1)!==String(r.teamId)||counts.get(k)!==1||!scope||/^(?:—|-|unknown|ไม่ระบุ.*|null|undefined)$/i.test(scope))continue;
  const v=r.views?.[view]??(view==='overall'?r:null);
  out.set(k,{key:k,name:r.name,scope,rank:v13Int(v?.rank,1),points:v13Int(v?.points,-Number.MAX_SAFE_INTEGER),played:v13Int(v?.played)});
 }
 return out;
}
function v13Compare(base,other,view){
 const a=v13Feed(base?.t),b=v13Feed(other?.t);if(!a||!b||a.league!==b.league||!(v13ObservedTime(other.t)<v13ObservedTime(base.t)))return [];
 const left=v13HistoryRows(base,view),right=v13HistoryRows(other,view),keys=new Set([...left.keys(),...right.keys()]);
 return [...keys].map(k=>{const x=left.get(k),y=right.get(k),ok=!!x&&!!y&&x.scope===y.scope;
  return {key:k,name:x?.name??y?.name,scope:x?.scope??y?.scope,current:x??null,previous:y??null,comparable:ok,delta:ok&&x.rank!==null&&y.rank!==null?y.rank-x.rank:null,pointsDelta:ok&&a.season===b.season&&x.points!==null&&y.points!==null?x.points-y.points:null};
 }).sort((x,y)=>(x.current?.rank??Infinity)-(y.current?.rank??Infinity)||String(x.name).localeCompare(String(y.name)));
}
function v13WeeklyHistory(entry,base,view,key,now=Date.now()){
 const f=v13Feed(base?.t),end=v13ObservedTime(base?.t);if(!f||!Number.isFinite(end)||end>now)return [];
 const byWeek=new Map();
 for(const x of v13Snapshots(entry,f.season)){
  const t=v13ObservedTime(x.t);if(!v13Feed(x.t)||x.t.key!==base.t.key||!Number.isFinite(t)||t>end)continue;
  const week=v13Week(t),prev=byWeek.get(week);
  if(!prev||t>prev.t)byWeek.set(week,{x,t,ambiguous:false});
  else if(t===prev.t)prev.ambiguous=true;
 }
 const anchor=v13HistoryRows(base,view).get(key);if(!anchor)return [];
 return [...byWeek].sort((a,b)=>a[0].localeCompare(b[0])).map(([week,o])=>{
  const r=o.ambiguous?null:v13HistoryRows(o.x,view).get(key),ok=r?.scope===anchor.scope;
  return {week,checkedAt:o.x.t.checkedAt,rank:ok?r.rank:null,points:ok?r.points:null,played:ok?r.played:null};
 });
}
function v13StandingRows(rows,view){
 return rows.map(r=>({name:r.name,scope:r.scope,season:r.season,v:r.views?.[view]??(view==='overall'?r:null)})).sort((a,b)=>String(a.scope??'').localeCompare(String(b.scope??''))||(Number(a.v?.rank)||Infinity)-(Number(b.v?.rank)||Infinity)||String(a.name).localeCompare(String(b.name)));
}
if(typeof module!=='undefined'&&module.exports)module.exports={v13Key,v13Day,v13MatchSeason,v13Seasons,v13Snapshots,v13Scope,v13Partition,v13Filter,v13StandingRows,v13ThaiDate,v13DateAdd,v13Range,v13Calendar,v13Feed,v13HistoryChoices,v13HistoryRows,v13Compare,v13WeeklyHistory};
if(typeof document!=='undefined'&&document.getElementById('football-v13'))(async()=>{
 const $=id=>document.getElementById(id),el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!=null)n.textContent=txt;if(cls)n.className=cls;return n};
 const controls=['season','snapshot','from','to','team','view'];let entries=[],entry=null,tab='overview',page=0,loading=false,ready=false;
 const favKey='rallybook.football.leagues.v1';let favorites=new Set();try{const saved=JSON.parse(localStorage.getItem(favKey)||'[]');if(Array.isArray(saved))favorites=new Set(saved.filter(x=>typeof x==='string'))}catch{}
 const url=()=>new URLSearchParams(location.search);
 const link=(label,href)=>{const a=el('a',label);a.href=href;return a};
 function href(e=entry,t=tab,s=$('season').value){const p=new URLSearchParams({tab:t});if(e)p.set('league',v13Key(e));if(s)p.set('season',s);return 'football-leagues.html?'+p}
 function sync(){history.replaceState(null,'',href())}
 function options(id,rows,first){const n=$(id);n.replaceChildren(new Option(first,''));for(const [value,label] of rows)n.add(new Option(label,value))}
 function tree(){
  const root=$('tree'),q=$('search').value.trim().toLocaleLowerCase(),groups=new Map();root.replaceChildren();
  for(const e of entries){if($('favorites-only').checked&&!favorites.has(v13Key(e)))continue;if(q&&!([e.country,e.name,FOOTBALL_CATEGORY_LABELS[e.category]].join(' ').toLocaleLowerCase().includes(q)))continue;
   if(!groups.has(e.country))groups.set(e.country,new Map());const g=groups.get(e.country);if(!g.has(e.category))g.set(e.category,[]);g.get(e.category).push(e)}
  for(const [country,cats] of groups){const d=el('details');d.open=!!q||country===entry?.country;d.append(el('summary',country+' ('+[...cats.values()].reduce((n,x)=>n+x.length,0)+')'));
   for(const [cat,rs] of cats){const sub=el('details');sub.open=!!q||(country===entry?.country&&cat===entry?.category);sub.append(el('summary',(FOOTBALL_CATEGORY_LABELS[cat]||cat)+' ('+rs.length+')'));
    for(const e of rs){const a=link((e.tier?'D'+e.tier+' · ':'')+e.name,href(e,tab,''));if(e===entry)a.setAttribute('aria-current','page');a.append(el('small',e.matches||e.tables?'แมตช์ '+e.matches+' · ตาราง '+e.tables:'ยังไม่พบข้อมูล / เป้าหมาย'));a.onclick=ev=>{if(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.altKey)return;ev.preventDefault();choose(e,'');sync()};sub.append(a)}d.append(sub)}root.append(d)}
  if(!groups.size)root.append(el('p','ไม่พบลีกตามคำค้น'));
 }
 function snapshots(preferred=''){const rows=v13Snapshots(entry,$('season').value);options('snapshot',rows.map(x=>[String(x.i),[...new Set(x.rows.map(r=>r.season||'ไม่ระบุ'))].join(' / ')+' · '+v13Text(x.t.provider)+' · '+v13Text(x.t.checkedAt)]),'ไม่มีชุดตาราง / เลือก');if(rows.length)$('snapshot').value=rows.some(x=>String(x.i)===preferred)?preferred:String(rows[0].i)}
 function favoriteButton(){const yes=!!entry&&favorites.has(v13Key(entry));$('favorite').disabled=!entry;$('favorite').setAttribute('aria-pressed',String(yes));$('favorite').textContent=yes?'★ ลีกโปรด · นำออก':'☆ เพิ่มลีกโปรด'}
 function choose(e,season){entry=e;favoriteButton();options('season',v13Seasons(e).map(s=>[s,s]),'ทุกช่วงในคลัง');if(v13Seasons(e).includes(season))$('season').value=season;snapshots();page=0;tree();render()}
 function table(headers,rows){const wrap=el('div',null,'scroll'),t=el('table'),head=el('thead'),hr=el('tr'),body=el('tbody');for(const h of headers){const th=el('th',h);th.scope='col';hr.append(th)}head.append(hr);for(const row of rows){const tr=el('tr');row.forEach((x,i)=>{const td=el('td');if(x instanceof Node)td.append(x);else td.textContent=v13Text(x);if(headers[i]==='อันดับ'||headers[i]==='สกอร์'||headers[i]==='คะแนน')td.className='rank';if(headers[i]==='ชนะ')td.className='win';if(headers[i]==='แพ้')td.className='loss';if(headers[i]==='อันดับก่อน')td.className='previous-rank';if(headers[i]==='เปลี่ยนอันดับ'&&typeof x==='number'&&x!==0){td.className=x>0?'history-up':'history-down';td.textContent=(x>0?'+':'')+x}tr.append(td)});body.append(tr)}t.append(head,body);wrap.append(t);return wrap}
 function note(s,cls='muted'){return el('p',s,cls)}
 function matchTable(rows){return table(['วันที่ไทย','เวลาไทย','รอบ','ทีม A','สกอร์','ทีม B','สถานะ','แหล่งข้อมูล','เวลาตรวจ','รายละเอียด'],rows.map(r=>[r.date,r.time,r.round,r.a,footballConfirmedResult(r)&&footballValidScore(r)?r.score.join(' : '):'—',r.b,r.status,r.provider,r.checkedAt,r.id&&v13Day(r.date)?link('Match →','sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})):'—']))}
 function showTimeline(rows){
 const mode=$('calendar-mode').value,groups=v13Calendar(rows,mode),root=$('content');
 if(!groups.length)return;
 if(mode!=='day'){root.append(table([mode==='week'?'สัปดาห์เริ่มวันจันทร์':'เดือน','แมตช์ตามตัวกรอง','วันแข่งขัน'],groups.map(g=>[g.key,g.rows.length,new Set(g.rows.map(r=>v13ThaiDate(v13Stamp(r)))).size])));return}
 const wrap=el('div',null,'scroll'),chart=el('div',null,'timeline'),axis=el('div',null,'timeline-axis'),ticks=el('div',null,'timeline-ticks');for(const t of ['00:00','06:00','12:00','18:00','24:00'])ticks.append(el('span',t));axis.append(el('span','วันที่ / นัด'),ticks);chart.append(axis);
 // Full filtered period summary; cap chart rows to avoid very large DOM.
 for(const g of groups.slice(0,31)){const row=el('div',null,'timeline-row'),track=el('div',null,'timeline-track');row.append(el('span',g.key+' · '+g.rows.length,'timeline-label'),track);
  for(const [m,rs] of g.minutes){const hh=String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0'),dot=el('span',String(rs.length),'timeline-dot');dot.style.left=(m/1440*100)+'%';dot.title=hh+' ไทย · '+rs.map(r=>r.a+' – '+r.b).join(' / ');dot.setAttribute('aria-label',dot.title);track.append(dot)}chart.append(row)}
 wrap.append(chart);root.append(note('Timeline เวลาเริ่มแข่งตามโปรแกรมต้นทางในเขตเวลาไทย · ตัวเลขคือจำนวนแมตช์ที่เริ่มเวลาเดียวกัน · ไม่ใช่ระยะเวลาจบการแข่งขัน'),wrap);
 if(groups.length>31)root.append(note('กราฟแสดง 31 วันแรกที่มีโปรแกรม · จำกัดช่วงวันที่เพื่อดูวันอื่น'));
}
 function showMatches(rows,calendar=false){const root=$('content'),filtered=v13Filter(rows,$('from').value,$('to').value,$('team').value);if(filtered===null){root.append(note('ช่วงวันที่ไม่ถูกต้อง','notice'));return}if(!filtered.length){root.append(note('ไม่พบแมตช์ตามขอบเขตที่เลือก · ไม่ได้หมายความว่าไม่มีการแข่งขันจริง','notice'));return}
  if(calendar)showTimeline(filtered);
  const p=footballLeaguePage(filtered,page,50);page=p.index;$('pager').hidden=false;$('page').textContent=(page+1)+' / '+p.pages+' · '+filtered.length+' รายการ';$('prev').disabled=!page;$('next').disabled=page+1>=p.pages;
  if(!calendar){root.append(matchTable(p.rows));return}
  const groups=new Map();for(const r of p.rows){const day=v13Day(r.date)?r.date:'ไม่ระบุวันที่';if(!groups.has(day))groups.set(day,[]);groups.get(day).push(r)}for(const [day,rs] of groups){root.append(el('h3',day,'section-gap'),matchTable(rs))}
 }
 function metric(label,n){const d=el('div',null,'metric');d.append(el('span',label),el('strong',n));return d}
 function rankChart(rows){
 const shown=rows.slice(-26),valid=shown.filter(r=>r.rank!==null);
 if(!valid.length)return note('ยังไม่มีอันดับรายสัปดาห์ที่ยืนยันได้','notice');
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),w=Math.max(640,shown.length*70+60),h=260,max=Math.max(2,...valid.map(r=>r.rank));
 const node=(tag,attrs,txt,parent=svg)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!=null)n.textContent=txt;parent.append(n);return n};
 svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.setAttribute('class','history-chart');svg.setAttribute('role','img');svg.setAttribute('aria-label','กราฟอันดับที่ตรวจพบในแต่ละสัปดาห์ อันดับ 1 อยู่ด้านบน');
 const x=i=>48+i*(w-86)/Math.max(1,shown.length-1),y=r=>28+(r-1)/(max-1)*176;
 for(const r of [...new Set([1,Math.ceil(max/2),max])]){node('line',{x1:42,y1:y(r),x2:w-25,y2:y(r),stroke:'#d6e0e8'});node('text',{x:34,y:y(r)+4,'text-anchor':'end','font-size':12,fill:'#526a7c'},r)}
 let prev=null;shown.forEach((r,i)=>{const px=x(i);node('text',{x:px,y:230,'text-anchor':'middle','font-size':11,fill:'#526a7c'},r.week.slice(5));
  if(r.rank===null){prev=null;return}const py=y(r.rank);
  if(prev&&v13DateAdd(prev.week,7)===r.week)node('line',{x1:prev.x,y1:prev.y,x2:px,y2:py,stroke:'#164d86','stroke-width':2});
  const dot=node('circle',{cx:px,cy:py,r:5,fill:'#164d86'});node('title',{},r.week+' · อันดับ '+r.rank+' · '+r.checkedAt,dot);node('text',{x:px,y:py-10,'text-anchor':'middle','font-size':13,'font-weight':700,fill:'#164d86'},r.rank);prev={x:px,y:py,week:r.week};
 });
 const wrap=el('div',null,'scroll');wrap.append(svg);return wrap;
}
 function showHistory(snap){
 const root=$('content'),view=$('view').value,mode=$('history-mode').value,ref=$('history-reference').value,team=$('history-team').value;
 const choices=v13HistoryChoices(entry,snap,mode),teams=[...v13HistoryRows(snap,view).values()].sort((a,b)=>String(a.name).localeCompare(String(b.name)));
 options('history-reference',choices.map(x=>[String(x.i),v13Feed(x.t).season+' · '+x.t.checkedAt]),'เลือกชุดตาราง');
 if(choices.length)$('history-reference').value=choices.some(x=>String(x.i)===ref)?ref:String(choices[0].i);
 options('history-team',teams.map(r=>[r.key,r.name+' · '+r.scope]),'เลือกทีม');
 if(teams.length)$('history-team').value=teams.some(r=>r.key===team)?team:teams[0].key;
 if(!v13Feed(snap?.t)){root.append(note('เลือกชุดตาราง ESPN ที่มีคีย์ลีกและฤดูกาลเดียวกันอย่างชัดเจนก่อน','notice'));return}
 root.append(note('ชุดหลัก: '+v13Text(snap.t.checkedAt)+' · ฤดูกาล '+v13Feed(snap.t).season+' · ใช้เฉพาะข้อมูลที่เคยบันทึกจริง ไม่สร้างอันดับย้อนหลัง'));
 const other=choices.find(x=>String(x.i)===$('history-reference').value);
 if(other){
  const rs=v13Compare(snap,other,view);
  root.append(el('h3','เปรียบเทียบอันดับ'),note('ชุดก่อน: '+other.t.checkedAt+' · ฤดูกาล '+v13Feed(other.t).season+' · + = อันดับดีขึ้น · — = ไม่สามารถเปรียบเทียบ · ไม่หักคะแนนข้ามฤดูกาล'));
  root.append(rs.length?table(['ทีม','กลุ่ม','อันดับ','อันดับก่อน','เปลี่ยนอันดับ','คะแนน','คะแนนก่อน','ผลต่างคะแนน','สถานะ'],rs.map(r=>[r.name,r.scope,r.current?.rank,r.previous?.rank,r.delta,r.current?.points,r.previous?.points,r.pointsDelta,r.comparable?'กลุ่มตรงกัน':r.current&&r.previous?'กลุ่มไม่ตรง':'พบเพียงชุดเดียว'])):note('ยังไม่มีทีมที่มีรหัสยืนยันสำหรับเปรียบเทียบ'));
 }else root.append(note('ไม่พบชุดตารางตามช่วงที่เลือก · ไม่มีการนำอันดับปัจจุบันไปแทนอดีต','notice'));
 const key=$('history-team').value,series=v13WeeklyHistory(entry,snap,view,key),valid=series.filter(r=>r.rank!==null);
 root.append(el('h3','กราฟอันดับรายสัปดาห์','section-gap'),note('ใช้ชุดล่าสุดที่พบในสัปดาห์ จันทร์–อาทิตย์ ตามเวลาไทย · กราฟแสดง 26 สัปดาห์ที่พบล่าสุด ไม่ลากเส้นข้ามสัปดาห์ที่ขาดข้อมูล'));
 if(!key||!series.length){root.append(note('ยังไม่มีประวัติที่ผูกกับทีมนี้'));return}
 root.append(note('อันดับดีที่สุดที่พบ: '+(valid.length?Math.min(...valid.map(r=>r.rank)):'—')+' · ต่ำที่สุดที่พบ: '+(valid.length?Math.max(...valid.map(r=>r.rank)):'—')+' · สัปดาห์ที่มีอันดับ '+valid.length+'/'+series.length+' (ไม่ใช่สถิติครบฤดูกาล)'),rankChart(series),table(['สัปดาห์เริ่ม','เวลาตรวจ','อันดับ','คะแนน','แข่ง'],series.slice().reverse().map(r=>[r.week,r.checkedAt,r.rank,r.points,r.played])));
 }
 function render(){
  const root=$('content');root.replaceChildren();$('metrics').replaceChildren();$('tabs').replaceChildren();$('pager').hidden=true;$('match-filters').hidden=!['results','fixtures','calendar'].includes(tab);$('standing-filters').hidden=!['standings','history'].includes(tab);$('history-controls').hidden=tab!=='history';$('calendar-controls').hidden=tab!=='calendar';
  for(const [id,label] of Object.entries(V13_TABS)){const a=link(label,href(entry,id));if(id===tab)a.setAttribute('aria-current','page');a.onclick=ev=>{if(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.altKey)return;ev.preventDefault();tab=id;page=0;render();sync()};$('tabs').append(a)}
  if(!entry){$('league-title').textContent='เลือกลีกจากเมนูด้านซ้าย';root.append(note('เลือกประเทศและลีกเพื่อดูข้อมูล'));return}
  const season=$('season').value,rows=v13Scope(entry,season),p=v13Partition(rows,Date.now(),footballConfirmedResult,footballValidScore),ss=v13Snapshots(entry,season),snap=ss.find(x=>String(x.i)===$('snapshot').value);
  $('league-title').textContent=entry.name;$('crumb').textContent=['Football',entry.country,FOOTBALL_CATEGORY_LABELS[entry.category]||entry.category,entry.name,season||'ทุกช่วงในคลัง'].join(' › ');
  $('metrics').append(metric('แมตช์ในคลัง',rows.length),metric('ผลยืนยัน',p.results.length),metric('โปรแกรมอนาคต',p.fixtures.length),metric('สด ณ เวลาตรวจ',p.live.length),metric('รอตรวจ / อื่น ๆ',p.pending.length));
  $('scope-note').textContent=(season?'แมตช์เฉพาะคีย์ฤดูกาล ESPN ที่ระบุโดยตรง · ตารางจากฤดูกาลต้นทาง':'รวมทุกช่วงในคลัง')+' · ไม่ใช่ยอดครบฤดูกาล · เวลาไทย GMT+7 · A/B ไม่รับรองเหย้า/เยือน';
  if(tab==='overview'){root.append(el('h3','ผลการแข่งขันล่าสุด'),p.results.length?matchTable(p.results.slice(0,5)):note('ยังไม่พบผลยืนยัน'),el('h3','โปรแกรมถัดไป','section-gap'),p.fixtures.length?matchTable(p.fixtures.slice(0,5)):note('ยังไม่พบโปรแกรมอนาคตที่ยืนยันเวลาได้'));return}
  if(tab==='results'||tab==='fixtures'||tab==='calendar'){if(tab!=='results')root.append(note('เฉพาะสถานะ scheduled ที่มีเวลาในอนาคต · ไม่รวมแมตช์เลื่อนหรือเวลาที่ผ่านไป'));showMatches(tab==='results'?p.results:p.fixtures,tab==='calendar');return}
  if(tab==='history'){showHistory(snap);return}
  if(tab==='standings'){
   if(!snap){root.append(note('ยังไม่มีชุดตารางจากต้นทางสำหรับลีก/ฤดูกาลนี้ · ฟุตบอลถ้วยบางรอบไม่มีตารางคะแนน','notice'));return}
   const stamp=Date.parse(snap.t.checkedAt),age=Date.now()-stamp;
   root.append(note('ต้นทาง: '+v13Text(snap.t.provider)+' · ตรวจ '+v13Text(snap.t.checkedAt)+' · '+(Number.isFinite(age)&&age>=0?(age>3600000?'เกิน 1 ชั่วโมง':'ภายใน 1 ชั่วโมง'):'ไม่ทราบความสด')));
   const view=$('view').value,rs=v13StandingRows(snap.rows,view),keys=['rank','played','wins','draws','losses','for','against','difference','points'];
   if(!rs.some(r=>r.v)){root.append(note('ต้นทางยังไม่มีข้อมูลมุมมองนี้','notice'));return}
   root.append(table(['อันดับ','ทีม','กลุ่ม','ฤดูกาล','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน'],rs.map(r=>[r.v?.rank,r.name,r.scope,r.season,...keys.slice(1).map(k=>r.v?.[k])])));return
  }
  if(tab==='teams'){const teams=new Map();for(const r of rows)for(const [k,n] of [[r.aKey,r.a],[r.bKey,r.b]])if(footballKnownTeamKey(k)&&n)teams.set(k,n);for(const s of ss)for(const r of s.rows)if(footballKnownTeamKey(r.teamKey)&&r.name)teams.set(r.teamKey,r.name);root.append(note('เฉพาะทีมที่มีรหัสในคลัง · ไม่ใช่รายชื่อสมาชิกลีกอย่างเป็นทางการ'),teams.size?table(['ทีม','รหัสทีม'],[...teams].sort((a,b)=>a[1].localeCompare(b[1])).map(([k,n])=>[n,k])):note('ยังไม่พบทีมที่มีรหัสยืนยัน'));return}
  root.append(table(['รายการตรวจ','จำนวน / สถานะ'],[['แมตช์ในขอบเขต',rows.length],['ผลยืนยันพร้อมสกอร์',p.results.length],['โปรแกรมอนาคต',p.fixtures.length],['สถานะสด ณ เวลาตรวจ',p.live.length],['รอตรวจ / อื่น ๆ',p.pending.length],['ชุดตารางที่พบ',ss.length],['แหล่งข้อมูลของลีก',entry.providers.join(', ')||'—']]),note('จำนวนนี้ไม่ใช่เปอร์เซ็นต์ความครอบคลุมจริง เพราะยังไม่มีตัวหารจำนวนแมตช์ตามปฏิทินทางการ'));
 }
 async function load(){if(loading)return;loading=true;$('reload').disabled=true;$('load-status').textContent='กำลังโหลดคลังข้อมูล…';const prior=url();
  try{const [h,t]=await Promise.allSettled([RallybookHubCore.get('sports-detail/football/history.json.gz'),RallybookHubCore.get('sports-detail/football/tables.json.gz')]);const hm=h.status==='fulfilled'&&Array.isArray(h.value?.matches),tm=t.status==='fulfilled'&&Array.isArray(t.value?.tables);
   if(!hm&&!tm)throw Error('โหลดคลังแมตช์และตารางไม่สำเร็จ');if(ready&&(!hm||!tm))throw Error('โหลดข้อมูลบางส่วนไม่สำเร็จ');
   entries=footballLeagueDirectory(hm?h.value.matches:[],tm?t.value.tables:[]);ready=true;tab=Object.hasOwn(V13_TABS,prior.get('tab'))?prior.get('tab'):'overview';choose(entries.find(e=>v13Key(e)===prior.get('league'))||entries.find(e=>e.country==='England'&&e.name==='Premier League')||entries[0]||null,prior.get('season')||'');sync();
   $('load-status').textContent='ทะเบียน '+entries.length+' ลีก · '+new Set(entries.map(e=>e.country)).size+' ประเทศ/กลุ่ม · มีแมตช์ '+entries.filter(e=>e.matches).length+' ลีก · มีตาราง '+entries.filter(e=>e.tables).length+' ลีก'+(!hm?' · โหลดแมตช์ไม่สำเร็จ':'')+(!tm?' · โหลดตารางไม่สำเร็จ':'')+' · รวมรายการเป้าหมายที่ยังไม่มีข้อมูล';
  }catch(e){$('load-status').textContent=String(e.message||e)+(ready?' · คงข้อมูลจากครั้งก่อน':'')}finally{loading=false;$('reload').disabled=false}
 }
 $('search').oninput=tree;$('favorites-only').onchange=tree;$('favorite').onclick=()=>{if(!entry)return;const key=v13Key(entry),next=new Set(favorites);if(next.has(key))next.delete(key);else next.add(key);try{localStorage.setItem(favKey,JSON.stringify([...next]));favorites=next;$('favorite-note').textContent=' บันทึกในเบราว์เซอร์นี้';favoriteButton();tree()}catch{$('favorite-note').textContent=' ไม่สามารถบันทึกในเบราว์เซอร์'}};$('range').onchange=()=>{[$('from').value,$('to').value]=v13Range($('range').value);page=0;render()};$('calendar-mode').onchange=()=>{page=0;render()};$('history-mode').onchange=()=>{$('history-reference').value='';render()};$('history-reference').onchange=render;$('history-team').onchange=render;$('season').onchange=()=>{snapshots();page=0;render();sync()};$('snapshot').onchange=render;for(const id of ['from','to','team','view'])$(id).oninput=()=>{if(id==='from'||id==='to')$('range').value='';page=0;render()};$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};$('reload').onclick=load;await load();
})();
