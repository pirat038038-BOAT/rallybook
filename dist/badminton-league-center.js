(function(root){
'use strict';
const disciplines=new Set(['MS','WS','MD','WD','XD']);
const validDay=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
const range=e=>validDay(e.from)&&validDay(e.to)&&e.from<=e.to;
const norm=v=>String(v??'').normalize('NFKC').toLowerCase().trim();
function editions(calendar,year){const events=calendar?.seasons?.[year]?.events;const seen=new Set();return (Array.isArray(events)?events:[]).filter(e=>e&&typeof e.id==='string'&&e.id&&typeof e.name==='string'&&e.name&&!seen.has(e.id)&&seen.add(e.id));}
function filterEvents(events,f){return events.filter(e=>(!f.tier||(calendarTier(e)||'unknown')===f.tier)&&(!f.country||hostCode(e)===f.country)&&(!f.level||(e.level||'unknown')===f.level)&&(!f.q||norm([e.name,e.series,e.country,e.city,e.venue].join(' ')).includes(norm(f.q))));}
function eventDays(e,dates){return range(e)?Object.keys(dates||{}).filter(d=>validDay(d)&&d>=e.from&&d<=e.to).sort():[];}
function linked(m,e,day){if(!m||typeof m!=='object'||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.alsoReportedBy!==undefined&&!Array.isArray(m.alsoReportedBy))return false;const p=m.tournamentCalendar;return !!(range(e)&&validDay(day)&&day>=e.from&&day<=e.to&&m.date===day&&m.id&&p&&p.id===e.id&&p.provider==='Badminton API'&&p.source==='https://badmintonapi.com/documentation/calendar'&&p.associationBasis==='exact_event_title_season_and_confirmed_date_range'&&p.from===e.from&&p.to===e.to&&!m.supplemental&&!m.sourceConflicts?.length&&!(m.alsoReportedBy||[]).some(x=>!x||x.mappingConflict));}
function selectMatches(rows,view,discipline){return rows.filter(m=>(!discipline||category(m)===discipline)&&(view==='results'?m.status==='completed':view==='fixtures'?['scheduled','live'].includes(m.status):true)).sort((a,b)=>(a.date+' '+(a.time||'99:99')).localeCompare(b.date+' '+(b.time||'99:99'))||String(a.id).localeCompare(String(b.id)));}

function calendarSummary(calendar,year){
 const rows=editions(calendar,year),countryCount=new Set(rows.map(hostCode).filter(c=>c!=='unknown')).size;
 const countCatalog=k=>Array.isArray(calendar?.catalogs?.[k]?.entries)?new Set(calendar.catalogs[k].entries.filter(e=>e&&typeof e.id==='string'&&e.id).map(e=>e.id)).size:null;
 return {events:rows.length,countries:countryCount,unknownCountry:rows.filter(e=>hostCode(e)==='unknown').length,series:countCatalog('series'),countryCatalog:countCatalog('countries'),status:calendar?.seasons?.[year]?.status||'unknown'};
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
 if(m.alsoReportedBy!==undefined&&(!Array.isArray(m.alsoReportedBy)||m.alsoReportedBy.some(x=>!x||x.mappingConflict)))return false;
 if(/retir|walk.?over|withdraw|abandon|cancel|default|awarded/i.test(String(m.statusDetail||'')))return false;
 return String(m.score[m.winner-1])==='2'&&['0','1'].includes(String(m.score[2-m.winner]));
}
function participantStats(rows){
 const ids=new Map(),duplicates=new Set();
 for(const m of rows){if(!m?.id)continue;if(ids.has(m.id)){duplicates.add(m.id);continue;}ids.set(m.id,m);}
 const map=new Map();let used=0,excluded=0;
 for(const m of ids.values()){
  if(m.status!=='completed')continue;
  if(duplicates.has(m.id)||!validFinal(m)||category(m)==='unknown'||typeof m.provider!=='string'||!m.provider.trim()||!matchParticipantId(m,m.aId)||!matchParticipantId(m,m.bId)||m.aId===m.bId||![m.a,m.b].every(n=>typeof n==='string'&&n.trim()&&!/^(?:tbd|tba|unknown|none|null|-)$/i.test(n.trim()))){excluded++;continue;}
  used++;
  for(let i=0;i<2;i++){
   const id=i?m.bId:m.aId,name=i?m.b:m.a,key=JSON.stringify([m.provider,category(m),id]);
   if(!map.has(key))map.set(key,{provider:m.provider,discipline:category(m),id,name,played:0,wins:0,losses:0,gamesWon:0,gamesLost:0});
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
 return '\uFEFF'+[header,...rows.map(m=>[e.id,e.name,m.date,m.kickoffConfirmed===false?'':m.time,category(m),m.round,m.a,m.b,m.status,Array.isArray(m.score)?m.score[0]:'',Array.isArray(m.score)?m.score[1]:'',validFinal(m)?(m.winner===1?'A':'B'):'',m.provider,m.source,m.checkedAt])].map(r=>r.map(cell).join(',')).join('\r\n');
}


function category(m){
 if(!m||String(m.categoryBasis||'').startsWith('conflicting_native_'))return 'unknown';
 const g=norm(m.gender),d=norm(m.discipline);
 const map={'men|singles':'MS','women|singles':'WS','men|doubles':'MD','women|doubles':'WD','mixed|doubles':'XD'};
 if(map[g+'|'+d])return map[g+'|'+d];
 const code=String(m.discipline||'').toUpperCase();
 if(!disciplines.has(code))return 'unknown';
 const expected={MS:'men',WS:'women',MD:'men',WD:'women',XD:'mixed'}[code];
 return !g||g===expected?code:'unknown';
}
const participantId=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,120}$/.test(v)&&!['0','-1','-2','unknown','null','none','tbd','tba'].includes(v.toLowerCase());
function matchParticipantId(m,id){return participantId(id)||m.provider==='BWF import'&&category(m).endsWith('D')&&typeof id==='string'&&/^[1-9]\d{0,19}\+[1-9]\d{0,19}$/.test(id)&&new Set(id.split('+')).size===2;}
function pairIdentity(m){
 if(!m||category(m)==='unknown'||typeof m.provider!=='string'||!m.provider.trim()||!matchParticipantId(m,m.aId)||!matchParticipantId(m,m.bId)||m.aId===m.bId||![m.a,m.b].every(n=>typeof n==='string'&&n.trim()&&!/^(?:tbd|tba|unknown|none|null|-)$/i.test(n.trim())))return null;
 return {provider:m.provider,category:category(m),ids:[m.aId,m.bId]};
}
function uniqueMatches(rows){
 const counts=new Map();
 for(const m of rows)if(m?.id)counts.set(m.id,(counts.get(m.id)||0)+1);
 return rows.filter(m=>m?.id&&counts.get(m.id)===1);
}
function finalsSummary(rows){
 const unique=uniqueMatches(rows);
 return [...disciplines].map(cat=>{
  const finals=rows.filter(m=>category(m)===cat&&/^(?:finals?|f|round of 2|last 2)$/.test(norm(m.round)));
  if(!finals.length)return {category:cat,status:'missing'};
  if(finals.length!==1||!unique.includes(finals[0]))return {category:cat,status:'ambiguous',count:finals.length};
  const m=finals[0];
  if(!validFinal(m)||!pairIdentity(m))return {category:cat,status:'unconfirmed',match:m};
  return {category:cat,status:'observed',match:m,winner:m.winner===1?m.a:m.b,runnerUp:m.winner===1?m.b:m.a};
 });
}
function drawColumns(rows){
 const groups=new Map();
 for(const m of selectMatches(rows,'draw','')){
  const label=typeof m.round==='string'&&m.round.trim()?m.round.trim():'รอบยังไม่ยืนยัน';
  if(!groups.has(label))groups.set(label,[]);
  groups.get(label).push(m);
 }
 return [...groups].sort((a,b)=>roundOrder(a[0])-roundOrder(b[0])||a[0].localeCompare(b[0])).map(([round,matches])=>({round,matches}));
}
function headToHead(rows,reference){
 const pair=pairIdentity(reference);
 if(!pair)return null;
 const matches=[];let aWins=0,bWins=0;
 for(const m of uniqueMatches(rows)){
  const p=pairIdentity(m);
  if(!p||!validFinal(m)||p.provider!==pair.provider||p.category!==pair.category||!validDay(m.date)||m.id===reference.id||!validDay(reference.date)||m.date>=reference.date)continue;
  const same=p.ids[0]===pair.ids[0]&&p.ids[1]===pair.ids[1],reverse=p.ids[1]===pair.ids[0]&&p.ids[0]===pair.ids[1];
  if(!same&&!reverse)continue;
  const winner=same?m.winner:3-m.winner;
  if(winner===1)aWins++;else bWins++;
  matches.push({match:m,score: same?m.score:[m.score[1],m.score[0]],winner});
 }
 matches.sort((a,b)=>b.match.date.localeCompare(a.match.date)||String(b.match.time||'').localeCompare(String(a.match.time||'')));
 return {aWins,bWins,matches};
}
function freshness(stamp,now=Date.now()){
 const t=typeof stamp==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(stamp)?Date.parse(stamp):NaN;
 if(!Number.isFinite(t)||t>now)return {status:'unknown',minutes:null};
 const minutes=Math.floor((now-t)/60000);
 return {status:now-t>3600000?'stale':'fresh',minutes};
}
function nativeTier(m,now=Date.now()){
 const p=m?.tournamentTitleLevel;
 if(!p||m.provider!=='Scores24'||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.supplemental||m.kickoffConfirmed===false||!pairIdentity(m)||p.basis!=='literal_native_scores24_tournament_level'||m.alsoReportedBy!==undefined&&(!Array.isArray(m.alsoReportedBy)||m.alsoReportedBy.some(x=>!x||x.mappingConflict)))return '';
 const mid=/^scores24-badminton-([A-Za-z0-9_-]{1,120})$/.exec(m.id||'');
 if(!mid||typeof p.leagueSlug!=='string'||!/^[A-Za-z0-9_-]{1,120}$/.test(p.leagueSlug)||p.provider!==m.provider||p.source!==m.source||p.sourceMatchId!==m.id||p.competition!==m.competition||p.start!==m.start||p.checkedAt!==m.checkedAt||!/^https:\/\/scores24\.live\/en\/badminton\/m-[A-Za-z0-9_-]+$/.test(p.source)||!Array.isArray(p.teamIds)||p.teamIds.length!==2||p.teamIds[0]!==m.aId||p.teamIds[1]!==m.bId||!tiers.includes(p.level)||freshness(p.checkedAt,now).status==='unknown')return '';
 if(typeof m.start!=='string'||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(m.start)||!Number.isFinite(Date.parse(m.start)))return '';
 const local=new Date(Date.parse(m.start)+7*3600000).toISOString();
 if(m.date!==local.slice(0,10)||m.time!==local.slice(11,16))return '';
 const title=String(m.competition||'').replace(/\s+/g,' ').replace(/(?:[,.]\s*|\s+)(?:(?:men|women|mixed)[,.]?\s+)?(?:singles|doubles)$|[,.]\s*(?:ms|ws|md|wd|xd|men|women|mixed)$/i,'').trim();
 if([...title.matchAll(/\b(?:19|20)\d{2}\b/g)].some(x=>x[0]!==m.date.slice(0,4)))return '';
 const literal=/\b(super\s+(?:1000|750|500|300|100)|world tour finals|international challenge|international series|future series)(?:\s+(?:19|20)\d{2})?$/i.exec(title);
 if(!literal||norm(literal[1])!==norm(p.level))return '';
 if(Object.hasOwn(m,'sourceContexts')){
  if(!Array.isArray(m.sourceContexts))return '';
  const own=m.sourceContexts.filter(c=>c?.provider==='Scores24');
  if(!own.length||own.some(c=>c.leagueSlug!==p.leagueSlug||c.tableKey!=='Scores24|badminton|'+p.leagueSlug||c.source!==m.source||c.providerMatchId!==mid[1]||c.leagueName!==m.competition||!['sourceTeamIds','teamIds'].every(k=>Array.isArray(c[k])&&c[k].length===2&&c[k][0]===m.aId&&c[k][1]===m.bId)))return '';
 }
 return p.level;
}
function tierEvidence(e,rows,now=Date.now()){
 const levels=new Set([calendarTier(e),...rows.map(m=>nativeTier(m,now))].filter(Boolean));
 return {level:levels.size===1?[...levels][0]:'',conflict:levels.size>1,levels:[...levels],matchProofs:rows.filter(m=>nativeTier(m,now)).length};
}


function seriesEditions(calendar,event){
 if(typeof event?.series!=='string'||!event.series.trim())return [];
 return Object.keys(calendar?.seasons||{}).filter(y=>/^\d{4}$/.test(y)).flatMap(year=>editions(calendar,year).filter(e=>e.series===event.series).map(e=>({year,event:e}))).sort((a,b)=>b.year.localeCompare(a.year)||String(b.event.from||'').localeCompare(String(a.event.from||'')));
}
function compareEditions(calendar,event,history,discipline=''){
 return archiveEditions(calendar,history).filter(x=>x.event.series===event?.series&&typeof event?.series==='string'&&event.series).map(x=>{
  const visible=selectMatches(x.rows,'draw',discipline);
  return {year:x.year,event:x.event,observed:visible.length,completed:visible.filter(validFinal).length,scheduled:visible.filter(m=>['scheduled','live'].includes(m.status)).length,days:new Set(visible.map(m=>m.date)).size,finals:x.finals.filter(f=>!discipline||f.category===discipline)};
 });
}
function observedRank(m,side){
 if(!m||!validDay(m.date)||!pairIdentity(m)||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.supplemental||![0,1].includes(side)||!Array.isArray(m.bwfRanks)||m.bwfRanks.length!==2)return null;
 const r=m.bwfRanks[side];
 if(!r||!Number.isSafeInteger(r.rank)||r.rank<1||!validDay(r.publishedDate)||r.publishedDate>=m.date||typeof r.bwfId!=='string'||!/^[1-9]\d*(?:\+[1-9]\d*)?$/.test(r.bwfId)||typeof r.source!=='string'||!/^https:\/\/(?:www\.)?(?:bwfbadminton\.com|system\.bwfbadminton\.com|bwf\.tournamentsoftware\.com|extranet-api\.bwf\.sport|bwf\.sport)(?:\/[^?#\s\\]*)?$/i.test(r.source))return null;
 const ids=r.bwfId.split('+'),expected=category(m).endsWith('D')?2:1;
 if(ids.length!==expected||new Set(ids).size!==expected)return null;
 const age=(Date.parse(m.date)-Date.parse(r.publishedDate))/86400000;
 if(age<1||age>14||r.ageDays!==age||m.bwfRanks[1-side]?.bwfId===r.bwfId)return null;
 return r;
}
function formHistory(history,reference,side,limit=10){
 const p=pairIdentity(reference);
 if(!p||![0,1].includes(side)||!validDay(reference.date))return null;
 const matches=[];
 for(const m of uniqueMatches(history)){
  const q=pairIdentity(m);
  if(!q||q.provider!==p.provider||q.category!==p.category||!validFinal(m)||!validDay(m.date)||m.date>=reference.date||m.id===reference.id)continue;
  const i=q.ids.indexOf(p.ids[side]);if(i<0)continue;
  matches.push({match:m,opponent:i?m.a:m.b,won:m.winner===i+1,score:[m.score[i],m.score[1-i]],rank:observedRank(m,i),opponentRank:observedRank(m,1-i)});
 }
 matches.sort((a,b)=>b.match.date.localeCompare(a.match.date)||String(b.match.time||'').localeCompare(String(a.match.time||''))||String(a.match.id).localeCompare(String(b.match.id)));
 const visible=matches.slice(0,[5,10,15,20,25].includes(limit)?limit:matches.length),wins=visible.filter(m=>m.won).length;
 return {total:matches.length,rows:visible,wins,losses:visible.length-wins,winRate:visible.length?100*wins/visible.length:null};
}
function limitH2H(result,limit){
 const matches=result.matches.slice(0,[5,10,15,20,25].includes(limit)?limit:result.matches.length),aWins=matches.filter(m=>m.winner===1).length;
 return {matches,aWins,bWins:matches.length-aWins,total:result.matches.length};
}


function formSeries(rows,cap=50){
 const chronological=[...rows].reverse();let wins=0;
 return chronological.map((r,i)=>{
  if(r.won)wins++;
  const own=r.rank?.rank??null,opponent=r.opponentRank?.rank??null;
  return {date:r.match.date,id:r.match.id,won:r.won,own,opponent,difference:own!==null&&opponent!==null?opponent-own:null,winRate:100*wins/(i+1)};
 }).slice(-cap);
}
function rankIdentity(history,reference,side){
 const f=formHistory(history,reference,side,0);
 if(!f)return {status:'missing',id:null};
 const ids=new Set(f.rows.map(r=>r.rank?.bwfId).filter(Boolean));
 const rank=observedRank(reference,side);if(rank)ids.add(rank.bwfId);
 return {status:ids.size===1?'bound':ids.size?'conflict':'missing',id:ids.size===1?[...ids][0]:null};
}
function archiveBest(doc,discipline,id,cutoff){
 if(!doc||doc.schema!==1||doc.discipline!==discipline||!validDay(cutoff)||!id||!Array.isArray(doc.dates)||!Object.hasOwn(doc.participants||{},id)||!Array.isArray(doc.participants[id]))return null;
 const dates=new Set(doc.dates.filter(d=>validDay(d)&&d<cutoff)),byDate=new Map(),conflicts=new Set();
 for(const r of doc.participants[id]){
  if(!Array.isArray(r)||!dates.has(r[0])||!Number.isSafeInteger(r[1])||r[1]<1||!Number.isSafeInteger(r[2])||r[2]<0)continue;
  if(byDate.has(r[0])&&(byDate.get(r[0])[1]!==r[1]||byDate.get(r[0])[2]!==r[2]))conflicts.add(r[0]);
  byDate.set(r[0],r);
 }
 if(conflicts.size)return null;
 const rows=[...byDate.values()].sort((a,b)=>a[0].localeCompare(b[0]));
 if(!rows.length)return null;
 const best=rows.reduce((a,b)=>b[1]<a[1]?b:a);
 return {rank:best[1],date:best[0],from:rows[0][0],to:rows.at(-1)[0],count:rows.length};
}
function chartScale(points){
 const rankMax=Math.max(2,...points.flatMap(p=>[p.own,p.opponent]).filter(v=>v!==null));
 const diffMax=Math.max(1,...points.map(p=>Math.abs(p.difference??0)));
 return {rankMax,diffMax};
}


const nonnegative=v=>Number.isSafeInteger(v)&&v>=0?v:null;
function countryCatalog(calendar){
 const entries=calendar?.catalogs?.countries?.entries;if(!Array.isArray(entries))return [];
 const map=new Map(),conflicts=new Set();
 for(const r of entries){
  if(!r||typeof r.id!=='string'||!/^[A-Z]{3}$/.test(r.id)||typeof r.name!=='string'||!r.name.trim())continue;
  const row={id:r.id,name:r.name.trim(),players:nonnegative(r.players),active:nonnegative(r.active_players),firstYear:Number.isInteger(r.first_year)&&r.first_year>=1800&&r.first_year<=2100?r.first_year:null,titles:nonnegative(r.titles),byDiscipline:Object.fromEntries([...disciplines].map(d=>[d,nonnegative(r.titles_by_discipline?.[d])]))};
  if(map.has(r.id)&&JSON.stringify(map.get(r.id))!==JSON.stringify(row))conflicts.add(r.id);
  map.set(r.id,row);
 }
 return [...map.values()].filter(r=>!conflicts.has(r.id)).sort((a,b)=>a.name.localeCompare(b.name));
}
function hostCode(e){return typeof e?.country==='string'&&/^[A-Z]{3}$/.test(e.country)?e.country:'unknown';}
function countryDashboard(calendar,year,rows=editions(calendar,year)){
 const registry=new Map(countryCatalog(calendar).map(r=>[r.id,r])),groups=new Map();
 for(const e of rows){
  const code=hostCode(e);
  if(!groups.has(code))groups.set(code,{code,name:registry.get(code)?.name||code,events:0,finished:0,upcoming:0,other:0,dated:0,knownTier:0,series:new Set()});
  const g=groups.get(code);g.events++;
  if(e.status==='finished')g.finished++;else if(e.status==='upcoming')g.upcoming++;else g.other++;
  if(range(e))g.dated++;if(calendarTier(e))g.knownTier++;
  if(typeof e.series==='string'&&e.series)g.series.add(e.series);
 }
 return [...groups.values()].map(g=>({...g,series:g.series.size})).sort((a,b)=>b.events-a.events||a.name.localeCompare(b.name));
}
function monthBounds(year,month){
 if(!/^(?:19|20)\d{2}$/.test(String(year))||!Number.isInteger(month)||month<1||month>12)return null;
 const prefix=String(year)+'-'+String(month).padStart(2,'0');
 return {from:prefix+'-01',to:prefix+'-'+String(new Date(Date.UTC(Number(year),month,0)).getUTCDate()).padStart(2,'0')};
}
function monthEvents(rows,year,month){
 const b=monthBounds(year,month);if(!b)return [];
 return rows.filter(e=>range(e)&&e.from<=b.to&&e.to>=b.from).sort((a,b)=>a.from.localeCompare(b.from)||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
}
function calendarMonths(rows,year){
 return Array.from({length:12},(_,i)=>{const month=i+1,b=monthBounds(year,month),active=monthEvents(rows,year,month);return {month,active:active.length,starts:b?active.filter(e=>e.from>=b.from&&e.from<=b.to).length:0};});
}
function calendarCsv(rows,year){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 return '\uFEFF'+[['season','event_id','tournament','series','host_country','city','venue','start_date','end_date','status','level','literal_bwf_tier','provider','source','observed_at'],...rows.map(e=>[year,e.id,e.name,e.series,hostCode(e)==='unknown'?'':hostCode(e),e.city,e.venue,range(e)?e.from:'',range(e)?e.to:'',e.status,e.level,calendarTier(e),e.provider,e.source,e.observedAt])].map(r=>r.map(cell).join(',')).join('\r\n');
}
function registryCsv(rows){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 return '\uFEFF'+[['association_code','name','catalog_players','catalog_active_players','catalog_first_year','catalog_titles',...disciplines],...rows.map(r=>[r.id,r.name,r.players,r.active,r.firstYear,r.titles,...[...disciplines].map(d=>r.byDiscipline[d])])].map(r=>r.map(cell).join(',')).join('\r\n');
}


function gameScores(m){
 const p=m?.periodScores;
 if(!m||m.periodScoreConflict||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||!Array.isArray(p)||p.length!==2||!p.every(a=>Array.isArray(a))||p[0].length!==p[1].length||p[0].length<1||p[0].length>3)return [];
 const pairs=p[0].map((v,i)=>[v,p[1][i]]);
 if(!pairs.every(pair=>pair.every(v=>/^(?:0|[1-9]\d?)$/.test(String(v))&&Number(v)<=30)))return [];
 const scores=pairs.map(pair=>pair.map(Number));
 if(m.status==='completed'){
  if(!validFinal(m)||scores.length!==Number(m.score[0])+Number(m.score[1]))return [];
  const wins=[0,0];
  for(let i=0;i<scores.length;i++){
   const [a,b]=scores[i],hi=Math.max(a,b),lo=Math.min(a,b);
   if(!(hi===21&&lo<=19||hi>=22&&hi<=29&&hi-lo===2||hi===30&&(lo===28||lo===29))||wins.includes(2))return [];
   wins[a>b?0:1]++;
  }
  if(wins[0]!==Number(m.score[0])||wins[1]!==Number(m.score[1]))return [];
 }else if(m.status!=='live')return [];
 return scores;
}
function archiveEditions(calendar,history,year=''){
 const list=Object.keys(calendar?.seasons||{}).filter(y=>/^\d{4}$/.test(y)).flatMap(y=>editions(calendar,y).map(event=>({year:y,event})));
 const counts=new Map();for(const x of list)counts.set(x.event.id,(counts.get(x.event.id)||0)+1);
 const byId=new Map(list.filter(x=>counts.get(x.event.id)===1&&(!year||year===x.year)).map(x=>[x.event.id,{...x,rows:[]}]));
 const idCounts=new Map();for(const m of history||[])if(m?.id)idCounts.set(m.id,(idCounts.get(m.id)||0)+1);
 for(const m of history||[]){
  const x=byId.get(m?.tournamentCalendar?.id);
  if(x&&linked(m,x.event,m.date))x.rows.push(m);
 }
 return [...byId.values()].map(x=>{
  const safe=x.rows.filter(m=>idCounts.get(m.id)===1),tier=tierEvidence(x.event,safe);
  const finals=finalsSummary(x.rows).map(f=>f.match&&idCounts.get(f.match.id)!==1?{category:f.category,status:'ambiguous'}:f);
  return {...x,rows:safe,duplicateRows:x.rows.length-safe.length,tier,finals};
 }).sort((a,b)=>b.year.localeCompare(a.year)||String(b.event.from||'').localeCompare(String(a.event.from||''))||a.event.name.localeCompare(b.event.name));
}
function archiveFinals(editions,discipline=''){
 return editions.flatMap(x=>x.finals.filter(f=>!discipline||f.category===discipline).map(f=>({year:x.year,event:x.event,tier:x.tier.conflict?'conflict':x.tier.level||'unknown',...f})));
}
function archiveTierStats(editions,discipline=''){
 const groups=new Map();
 for(const x of editions){
  const tier=x.tier.conflict?'conflict':x.tier.level||'unknown';
  if(!groups.has(tier))groups.set(tier,{tier,events:0,rows:[]});
  const g=groups.get(tier);g.events++;g.rows.push(...selectMatches(x.rows,'draw',discipline));
 }
 return [...groups.values()].map(g=>({tier:g.tier,events:g.events,observed:g.rows.length,...participantStats(g.rows)})).sort((a,b)=>b.observed-a.observed||a.tier.localeCompare(b.tier));
}
function editionCoverage(event,dates){
 if(!range(event))return {days:null,indexed:null,ok:null,partial:null,unknown:null};
 const days=Math.round((Date.parse(event.to)-Date.parse(event.from))/86400000)+1,keys=eventDays(event,dates);
 const ok=keys.filter(d=>dates[d]?.connectionStatus==='ok').length,partial=keys.filter(d=>dates[d]?.connectionStatus==='partial').length;
 return {days,indexed:keys.length,ok,partial,unknown:keys.length-ok-partial};
}
function finalCsv(rows){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 return '\uFEFF'+[['season','event_id','tournament','host_country','tier','discipline','final_status','winner','runner_up','score','date','provider','source','match_id'],...rows.map(f=>[f.year,f.event.id,f.event.name,hostCode(f.event),f.tier,f.category,f.status,f.winner,f.runnerUp,f.status==='observed'?f.match.score.join(' : '):'',f.status==='observed'?f.match.date:'',f.status==='observed'?f.match.provider:'',f.status==='observed'?f.match.source:'',f.status==='observed'?f.match.id:''])].map(r=>r.map(cell).join(',')).join('\r\n');
}


function backfillQueue(candidates,dates,today){
 if(!validDay(today)||!dates||typeof dates!=='object'||Array.isArray(dates))return null;
 const events=[],byDate=new Map(),seen=new Set();let expected=0,indexed=0,partial=0,other=0,ok=0;
 for(const {year,event:e} of candidates){
  if(!range(e)||seen.has(e.id))continue;seen.add(e.id);
  const last=e.to<today?e.to:new Date(Date.parse(today)-86400000).toISOString().slice(0,10);
  if(last<e.from)continue;
  const days=Math.round((Date.parse(last)-Date.parse(e.from))/86400000)+1;
  if(days>366)continue;
  const counts={missing:0,partial:0,other:0,ok:0};
  for(let i=0;i<days;i++){
   const day=new Date(Date.parse(e.from)+i*86400000).toISOString().slice(0,10),present=Object.hasOwn(dates,day),status=!present?'missing':dates[day]?.connectionStatus==='ok'?'ok':dates[day]?.connectionStatus==='partial'?'partial':'other';
   counts[status]++;if(status==='ok')continue;
   if(!byDate.has(day))byDate.set(day,{date:day,status,events:[],boardRows:present&&Number.isSafeInteger(dates[day]?.matches)&&dates[day].matches>=0?dates[day].matches:null});
   byDate.get(day).events.push({year,event:e});
  }
  expected+=days;indexed+=days-counts.missing;partial+=counts.partial;other+=counts.other;ok+=counts.ok;
  if(counts.missing+counts.partial+counts.other)events.push({year,event:e,days,...counts});
 }
 const priority={missing:0,other:1,partial:2};
 return {expected,indexed,partial,other,ok,events:events.sort((a,b)=>b.missing-a.missing||b.other-a.other||b.partial-a.partial||a.event.name.localeCompare(b.event.name)),dates:[...byDate.values()].sort((a,b)=>priority[a.status]-priority[b.status]||b.events.length-a.events.length||b.date.localeCompare(a.date)),targetDays:Math.ceil(expected*.9),additionalIndexed:Math.max(0,Math.ceil(expected*.9)-indexed)};
}
function gapCsv(queue){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 return '\uFEFF'+[['date','index_status','board_rows_all_tournaments','event_count','event_ids','tournaments'],...queue.dates.map(d=>[d.date,d.status,d.boardRows,d.events.length,d.events.map(x=>x.event.id).join(' | '),d.events.map(x=>x.event.name).join(' | ')])].map(r=>r.map(cell).join(',')).join('\r\n');
}
function archiveEventRows(history,event){
 return uniqueMatches(history||[]).filter(m=>linked(m,event,m.date)).sort((a,b)=>b.date.localeCompare(a.date)||String(b.time||'').localeCompare(String(a.time||''))||a.id.localeCompare(b.id));
}


function monthlyCoverage(candidates,dates,today){
 if(!validDay(today)||!dates||typeof dates!=='object'||Array.isArray(dates))return null;
 const months=new Map(),seen=new Set();
 for(const {event:e} of candidates){
  if(!e||!range(e)||seen.has(e.id))continue;seen.add(e.id);
  const last=e.to<today?e.to:new Date(Date.parse(today)-86400000).toISOString().slice(0,10);
  const n=(Date.parse(last)-Date.parse(e.from))/86400000+1;if(n<1||n>366)continue;
  for(let i=0;i<n;i++){
   const day=new Date(Date.parse(e.from)+i*86400000).toISOString().slice(0,10),month=day.slice(0,7);
   if(!months.has(month))months.set(month,{month,events:new Set(),days:new Set(),expected:0,indexed:0,ok:0,partial:0,other:0});
   const g=months.get(month);g.events.add(e.id);g.days.add(day);g.expected++;
   if(Object.hasOwn(dates,day)){g.indexed++;const status=dates[day]?.connectionStatus;g[status==='ok'?'ok':status==='partial'?'partial':'other']++;}
  }
 }
 return [...months.values()].sort((a,b)=>a.month.localeCompare(b.month)).map(g=>({month:g.month,events:g.events.size,uniqueDays:g.days.size,uniqueIndexed:[...g.days].filter(d=>Object.hasOwn(dates,d)).length,expected:g.expected,indexed:g.indexed,ok:g.ok,partial:g.partial,other:g.other,missing:g.expected-g.indexed,pct:100*g.indexed/g.expected,additional:Math.max(0,Math.ceil(g.expected*.9)-g.indexed)}));
}
function researchCsv(headers,rows){
 const cell=v=>'"'+String(v??'').replace(/^[\s\uFEFF]*[=+@-]|^[\t\r\n]/,m=>"'"+m).replace(/"/g,'""')+'"';
 return '\uFEFF'+[headers,...rows].map(r=>r.map(cell).join(',')).join('\r\n');
}
function inventorySafe(m){
 return !!(m&&validDay(m.date)&&typeof m.provider==='string'&&m.provider.trim()&&typeof m.competition==='string'&&m.competition.trim()&&!/^(?:unknown|none|null|tbd|tba|-)$/i.test(m.competition.trim())&&!m.supplemental&&(!m.sourceConflicts||Array.isArray(m.sourceConflicts)&&!m.sourceConflicts.length)&&(!m.historyIdentityReview||Array.isArray(m.historyIdentityReview)&&!m.historyIdentityReview.length)&&(m.alsoReportedBy===undefined||Array.isArray(m.alsoReportedBy)&&m.alsoReportedBy.every(x=>x&&!x.mappingConflict)));
}
function competitionInventory(history,calendar){
 const groups=new Map(),eventMap=new Map(),ambiguous=new Set();
 for(const y of Object.keys(calendar?.seasons||{}))for(const e of editions(calendar,y)){if(eventMap.has(e.id))ambiguous.add(e.id);else eventMap.set(e.id,e);}
 let used=0,linkedCount=0;
 for(const m of uniqueMatches(history||[])){
  if(!inventorySafe(m))continue;used++;
  const year=m.date.slice(0,4),country=typeof m.country==='string'&&m.country.trim()?m.country.trim():'unknown',title=m.competition.trim(),provider=m.provider.trim(),key=JSON.stringify([year,country,provider,title]);
  if(!groups.has(key))groups.set(key,{key,year,country,provider,title,rows:[],linked:0,categories:new Set()});
  const g=groups.get(key);g.rows.push(m);g.categories.add(category(m));
  const id=m.tournamentCalendar?.id,e=eventMap.get(id);
  if(e&&!ambiguous.has(id)&&linked(m,e,m.date)){g.linked++;linkedCount++;}
 }
 const result=[...groups.values()].map(g=>{
  const rows=selectMatches(g.rows,'draw','');
  return {...g,rows,categories:[...g.categories].sort(),first:rows[0].date,last:rows[rows.length-1].date,completed:rows.filter(m=>m.status==='completed').length,verified:rows.filter(m=>validFinal(m)&&pairIdentity(m)).length,upcoming:rows.filter(m=>['scheduled','live'].includes(m.status)).length};
 }).sort((a,b)=>b.year.localeCompare(a.year)||b.rows.length-a.rows.length||a.title.localeCompare(b.title)||a.key.localeCompare(b.key));
 return {groups:result,used,excluded:(history||[]).length-used,linked:linkedCount,unlinked:used-linkedCount};
}
function inventoryFilter(groups,f={}){
 const q=norm(f.q);
 return groups.filter(g=>(!f.year||g.year===f.year)&&(!f.country||g.country===f.country)&&(!f.provider||g.provider===f.provider)&&(!f.unlinked||g.linked<g.rows.length)&&(!q||norm(g.title+' '+g.country+' '+g.provider).includes(q)));
}
function inventoryCsv(groups){
 return researchCsv(['match_calendar_year','source_country_label','provider','competition_label','first_observed_date','last_observed_date','rows','completed','verified_regular_results','scheduled_or_live','linked_to_calendar','unlinked','categories'],groups.map(g=>[g.year,g.country,g.provider,g.title,g.first,g.last,g.rows.length,g.completed,g.verified,g.upcoming,g.linked,g.rows.length-g.linked,g.categories.join(' | ')]));
}
function nativeMatchCsv(g,rows){
 return researchCsv(['match_calendar_year','source_country_label','provider','competition_label','match_id','date','time_thailand','category','round','player_A','player_B','status','score_A','score_B','verified_winner','source','checked_at'],rows.map(m=>[g.year,g.country,g.provider,g.title,m.id,m.date,m.kickoffConfirmed===false?'':m.time,category(m),m.round,m.a,m.b,m.status,m.score?.[0],m.score?.[1],validFinal(m)&&pairIdentity(m)?m.winner:'',m.source,m.checkedAt]));
}
// Navigation groups use only explicit calendar evidence; no tournament name guessing.
function navigationGroup(e){
 const tier=calendarTier(e);
 if(tier)return {key:'tier:'+tier,label:tier,order:tiers.indexOf(tier)};
 const level=typeof e?.level==='string'?e.level.trim():'';
 if(level&&norm(level)!=='unknown')return {key:'level:'+level,label:level+' · ระดับ BWF ยังไม่ยืนยัน',order:100};
 return {key:'unknown',label:'ยังไม่ระบุระดับ',order:200};
}
function navigationTree(events,countryLabel=c=>c){
 const countries=new Map(),seen=new Set();
 for(const e of events){
  if(!e||typeof e.id!=='string'||!e.id||typeof e.name!=='string'||!e.name.trim()||seen.has(e.id))continue;
  seen.add(e.id);
  const code=hostCode(e),g=navigationGroup(e);
  if(!countries.has(code))countries.set(code,{code,count:0,groups:new Map()});
  const c=countries.get(code);c.count++;
  if(!c.groups.has(g.key))c.groups.set(g.key,{...g,count:0,series:new Map()});
  const group=c.groups.get(g.key);group.count++;
  const key=typeof e.series==='string'&&e.series.trim()?'series:'+e.series:'event:'+e.id;
  if(!group.series.has(key))group.series.set(key,{key,events:[]});
  group.series.get(key).events.push(e);
 }
 const compare=(a,b)=>a.localeCompare(b);
 return [...countries.values()].map(c=>({...c,groups:[...c.groups.values()].map(g=>({...g,series:[...g.series.values()].map(s=>{
  const events=[...s.events].sort((a,b)=>compare(a.from||'9999',b.from||'9999')||compare(a.name,b.name)||compare(a.id,b.id));
  return {...s,label:events[0].name.replace(/^\\d{4}\\s+/,'').replace(/\\s+\\d{4}$/,''),events};
 }).sort((a,b)=>compare(a.label,b.label)||compare(a.key,b.key))})).sort((a,b)=>a.order-b.order||compare(a.label,b.label))})).sort((a,b)=>(a.code==='unknown')-(b.code==='unknown')||compare(countryLabel(a.code),countryLabel(b.code))||compare(a.code,b.code));
}
function dailyLeagueDashboard(events,board,day){
 if(!validDay(day)||board?.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))return null;
 const active=new Map();
 for(const e of events)if(e?.id&&range(e)&&e.from<=day&&day<=e.to&&!active.has(e.id))active.set(e.id,{event:e,total:0,completed:0,verified:0,scheduled:0,live:0,other:0,first:null,last:null,matches:[]});
 const unique=uniqueMatches(board.matches),duplicatesOrMissing=board.matches.length-unique.length;
 let unlinked=0;
 for(const m of unique){
  const row=active.get(m.tournamentCalendar?.id);
  if(!row||!linked(m,row.event,day)){unlinked++;continue;}
  row.total++;row.matches.push(m);
  if(m.status==='completed'){row.completed++;if(validFinal(m)&&pairIdentity(m))row.verified++;}
  else if(m.status==='scheduled')row.scheduled++;
  else if(m.status==='live')row.live++;
  else row.other++;
  if(m.kickoffConfirmed!==false&&typeof m.time==='string'&&/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(m.time)){
   if(row.first===null||m.time<row.first)row.first=m.time;
   if(row.last===null||m.time>row.last)row.last=m.time;
  }
 }
 return {day,status:board.connectionStatus||'unknown',boardRows:board.matches.length,duplicatesOrMissing,unlinked,rows:[...active.values()]};
}
function dailyCountryTotals(rows){
 const map=new Map();
 for(const r of rows){
  const code=hostCode(r.event);
  if(!map.has(code))map.set(code,{code,events:0,total:0,completed:0,verified:0,scheduled:0,live:0,other:0,first:null,last:null});
  const g=map.get(code);g.events++;
  for(const k of ['total','completed','verified','scheduled','live','other'])g[k]+=r[k];
  if(r.first!==null&&(g.first===null||r.first<g.first))g.first=r.first;
  if(r.last!==null&&(g.last===null||r.last>g.last))g.last=r.last;
 }
 return [...map.values()].sort((a,b)=>b.total-a.total||a.code.localeCompare(b.code));
}
function dailyLeagueCsv(rows,day,year,status){
 return researchCsv(['date_thailand','calendar_season','board_status','host_country','level','event_id','tournament','observed_linked_matches','completed_status','verified_regular_results','scheduled','live','other','first_observed_time','last_observed_time'],rows.map(r=>[day,year,status,hostCode(r.event),navigationGroup(r.event).label,r.event.id,r.event.name,r.total,r.completed,r.verified,r.scheduled,r.live,r.other,r.first,r.last]));
}
function leagueMatchTime(m){
 return m.kickoffConfirmed!==false&&typeof m.time==='string'&&/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(m.time)?m.time:null;
}
function leagueMatchRows(rows,filters={},now=Date.now()){
 const q=norm(filters.q),cats=new Set(filters.categories||[]),out=[];
 for(const r of rows)for(const m of r.matches||[]){
  const cat=category(m),status=['completed','scheduled','live'].includes(m.status)?m.status:'other';
  if(filters.event&&r.event.id!==filters.event||cats.size&&!cats.has(cat)||filters.status&&filters.status!==status||q&&!norm([m.a,m.b,m.round,r.event.name].filter(Boolean).join(' ')).includes(q))continue;
  out.push({event:r.event,match:m,category:cat,status,time:leagueMatchTime(m),freshness:freshness(m.checkedAt,now),games:gameScores(m),winner:validFinal(m)&&pairIdentity(m)?m.winner:null});
 }
 return out.sort((a,b)=>(a.time||'99:99').localeCompare(b.time||'99:99')||a.event.name.localeCompare(b.event.name)||String(a.match.id).localeCompare(String(b.match.id)));
}
function leagueMatchCsv(rows){
 return researchCsv(['date','time_thailand','host_country','level','event_id','tournament','match_id','category','round','player_A','player_B','status','score_A','score_B','game_1','game_2','game_3','verified_winner','provider','source','checked_at','freshness'],rows.map(r=>{const m=r.match;return [m.date,r.time,hostCode(r.event),navigationGroup(r.event).label,r.event.id,r.event.name,m.id,r.category,m.round,m.a,m.b,m.status,Array.isArray(m.score)?m.score[0]:null,Array.isArray(m.score)?m.score[1]:null,...[0,1,2].map(i=>r.games[i]?.join(' : ')),r.winner===1?'A':r.winner===2?'B':'',m.provider,m.source,m.checkedAt,r.freshness.status];}));
}
// Only explicit elimination round labels qualify. Do not infer bracket slots or byes.
function knockoutStage(label){
 const n=roundOrder(label);
 return [30,40,50,60,70,80,90].includes(n)?n:null;
}
function knockoutLabel(n){return ({30:'Round of 128',40:'Round of 64',50:'Round of 32',60:'Round of 16',70:'Quarterfinal',80:'Semifinal',90:'Final'})[n]||'';}
function observedProgression(rows){
 const unique=uniqueMatches(rows),out=[],index=new Map(),entries=[];
 for(const m of unique){
  const p=pairIdentity(m),stage=knockoutStage(m.round);
  if(!p||!stage||!validDay(m.date)||m.supplemental||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview?.length||m.alsoReportedBy!==undefined&&(!Array.isArray(m.alsoReportedBy)||m.alsoReportedBy.some(x=>!x||x.mappingConflict)))continue;
  const entry={m,p,stage};entries.push(entry);
  for(const id of p.ids){
   const key=JSON.stringify([p.provider,p.category,stage,id]);
   if(!index.has(key))index.set(key,[]);
   index.get(key).push(entry);
  }
 }
 for(const {m,p,stage} of entries){
  if(!validFinal(m))continue;
  const id=p.ids[m.winner-1],name=m.winner===1?m.a:m.b;
  const own=index.get(JSON.stringify([p.provider,p.category,stage,id]))||[];
  const next=stage===90?[]:index.get(JSON.stringify([p.provider,p.category,stage+10,id]))||[];
  let status='missing-next',target=null;
  if(own.length!==1||next.length>1)status='ambiguous';
  else if(stage===90)status='final-result';
  else if(next.length===1){
   const candidate=next[0].m,t1=leagueMatchTime(m),t2=leagueMatchTime(candidate);
   if(candidate.date>m.date||candidate.date===m.date&&t1&&t2&&t2>t1){status='observed-next';target=candidate;}
   else status='time-unconfirmed';
  }
  out.push({match:m,provider:p.provider,category:p.category,stage,participantId:id,name,status,next:target});
 }
 return out.sort((a,b)=>a.category.localeCompare(b.category)||a.stage-b.stage||a.match.date.localeCompare(b.match.date)||String(a.match.id).localeCompare(String(b.match.id)));
}
function progressionCsv(rows){
 return researchCsv(['category','provider','round','match_id','date','verified_winner','participant_id','next_round','next_match_id','next_match_date','evidence_status'],rows.map(r=>[r.category,r.provider,knockoutLabel(r.stage),r.match.id,r.match.date,r.name,r.participantId,r.stage<90?knockoutLabel(r.stage+10):null,r.next?.id,r.next?.date,r.status]));
}
function standingsAudit(groups){
 const counts=new Map();
 for(const g of groups){const key=JSON.stringify([g.discipline,norm(g.group)]);counts.set(key,(counts.get(key)||0)+1);}
 return groups.map(g=>({group:g,ambiguous:counts.get(JSON.stringify([g.discipline,norm(g.group)]))>1,participants:g.rows.length,missingPoints:g.rows.filter(r=>typeof r.points!=='number'||!Number.isFinite(r.points)).length,missingPlayed:g.rows.filter(r=>typeof r.views?.overall?.played!=='number'||!Number.isFinite(r.views.overall.played)).length}));
}
function groupStandingsCsv(groups){
 return researchCsv(['event','year','category','group','source_record_status','rank','participant_id','participant','played','wins','losses','games_for','games_against','game_difference','points','source','checked_at'],standingsAudit(groups).flatMap(a=>a.group.rows.map(r=>{const g=a.group,v=r.views?.overall||{};return [g.event,g.year,g.discipline,g.group,g.conflict?'season-conflict':a.ambiguous?'multiple-source-records':'source-record',r.rank,r.teamId,r.name,v.played,r.wins,r.losses,v.for,v.against,v.difference,r.points,g.source,g.checkedAt];})));
}
// Times are local board start times, not match durations. Unknown times stay separate.
function timelineMinute(time){
 if(typeof time!=='string'||!/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(time))return null;
 return Number(time.slice(0,2))*60+Number(time.slice(3));
}
function timelineHourRows(rows,hour=''){
 if(hour==='')return rows;
 if(hour==='unknown')return rows.filter(r=>timelineMinute(r.time)===null);
 if(!/^(?:[01][0-9]|2[0-3])$/.test(hour))return [];
 return rows.filter(r=>{const min=timelineMinute(r.time);return min!==null&&Math.floor(min/60)===Number(hour);});
}
function tournamentTimeline(rows){
 const map=new Map();
 const empty=()=>({total:0,completed:0,scheduled:0,live:0,other:0});
 const add=(bucket,r)=>{bucket.total++;bucket[['completed','scheduled','live'].includes(r.status)?r.status:'other']++;};
 for(const r of rows){
  const e=r.event;if(!e?.id)continue;
  if(!map.has(e.id))map.set(e.id,{event:e,...empty(),first:null,last:null,firstMinute:null,lastMinute:null,hours:Array.from({length:24},empty),unknown:empty()});
  const g=map.get(e.id),minute=timelineMinute(r.time);add(g,r);
  if(minute===null){add(g.unknown,r);continue;}
  add(g.hours[Math.floor(minute/60)],r);
  if(g.firstMinute===null||minute<g.firstMinute){g.firstMinute=minute;g.first=r.time;}
  if(g.lastMinute===null||minute>g.lastMinute){g.lastMinute=minute;g.last=r.time;}
 }
 return [...map.values()].sort((a,b)=>hostCode(a.event).localeCompare(hostCode(b.event))||navigationGroup(a.event).order-navigationGroup(b.event).order||a.event.name.localeCompare(b.event.name)||a.event.id.localeCompare(b.event.id));
}
function tournamentTimelineCsv(rows,day,boardStatus){
 const hours=Array.from({length:24},(_,i)=>String(i).padStart(2,'0'));
 const columns=['total','completed','scheduled','live','other'];
 return researchCsv(['date_thailand','board_status','country','level','event_id','tournament','first_observed_start','last_observed_start',...columns,...columns.map(k=>'unknown_time_'+k),...hours.flatMap(h=>columns.map(k=>'hour_'+h+'_'+k))],rows.map(r=>[day,boardStatus,hostCode(r.event),navigationGroup(r.event).label,r.event.id,r.event.name,r.first,r.last,...columns.map(k=>r[k]),...columns.map(k=>r.unknown[k]),...r.hours.flatMap(b=>columns.map(k=>b[k]))]));
}
function profileIdentity(m){
 if(!validDay(m?.date)||m.supplemental||m.sourceConflicts&&(!Array.isArray(m.sourceConflicts)||m.sourceConflicts.length)||m.historyIdentityReview&&(!Array.isArray(m.historyIdentityReview)||m.historyIdentityReview.length)||m.alsoReportedBy!==undefined&&(!Array.isArray(m.alsoReportedBy)||m.alsoReportedBy.some(x=>!x||x.mappingConflict)))return null;
 return pairIdentity(m);
}
function profileKey(provider,discipline,id){return JSON.stringify([provider,discipline,id]);}
function playerRoster(rows){
 const map=new Map();
 for(const m of uniqueMatches(rows)){
  const p=profileIdentity(m);if(!p)continue;
  for(let i=0;i<2;i++){
   const id=p.ids[i],key=profileKey(p.provider,p.category,id),name=i?m.b:m.a;
   if(!map.has(key))map.set(key,{key,id,provider:p.provider,discipline:p.category,name,aliases:new Set(),lastDate:'',observed:0,played:0,wins:0,losses:0,scheduled:0,live:0});
   const g=map.get(key);g.aliases.add(name);g.observed++;
   if(m.date>g.lastDate||m.date===g.lastDate&&name.localeCompare(g.name)<0){g.lastDate=m.date;g.name=name;}
   if(validFinal(m)){g.played++;g[m.winner===i+1?'wins':'losses']++;}
   else if(m.status==='scheduled')g.scheduled++;
   else if(m.status==='live')g.live++;
  }
 }
 return [...map.values()].map(g=>({...g,aliases:[...g.aliases].sort(),winRate:g.played?100*g.wins/g.played:null})).sort((a,b)=>a.discipline.localeCompare(b.discipline)||a.name.localeCompare(b.name)||a.key.localeCompare(b.key));
}
function playerProfile(rows,player,cutoff,limit=10){
 if(!player||!validDay(cutoff))return null;
 const matches=[],ids=new Set();
 for(const m of uniqueMatches(rows)){
  const p=profileIdentity(m);
  if(!p||p.provider!==player.provider||p.category!==player.discipline||m.date>cutoff)continue;
  const i=p.ids.indexOf(player.id);if(i<0)continue;
  const rank=observedRank(m,i);if(rank)ids.add(rank.bwfId);
  if(!validFinal(m))continue;
  matches.push({match:m,opponent:i?m.a:m.b,won:m.winner===i+1,score:[m.score[i],m.score[1-i]],rank,opponentRank:observedRank(m,1-i)});
 }
 matches.sort((a,b)=>b.match.date.localeCompare(a.match.date)||String(b.match.time||'').localeCompare(String(a.match.time||''))||String(a.match.id).localeCompare(String(b.match.id)));
 const visible=matches.slice(0,[5,10,15,20,25,50].includes(limit)?limit:matches.length),wins=visible.filter(r=>r.won).length;
 return {total:matches.length,rows:visible,wins,losses:visible.length-wins,winRate:visible.length?100*wins/visible.length:null,rankIds:[...ids].sort()};
}
function profileRankSummary(doc,discipline,id,cutoff){
 if(!doc||doc.schema!==1||doc.discipline!==discipline||!validDay(cutoff)||typeof id!=='string'||!id||!Array.isArray(doc.dates)||!Object.hasOwn(doc.participants||{},id)||!Array.isArray(doc.participants[id]))return null;
 const dates=[...new Set(doc.dates.filter(d=>validDay(d)&&d<=cutoff))].sort(),known=new Set(dates),byDate=new Map();
 for(const r of doc.participants[id]){
  if(!Array.isArray(r)||!known.has(r[0])||!Number.isSafeInteger(r[1])||r[1]<1||!Number.isSafeInteger(r[2])||r[2]<0)continue;
  if(byDate.has(r[0])&&(byDate.get(r[0])[1]!==r[1]||byDate.get(r[0])[2]!==r[2]))return {status:'conflict'};
  byDate.set(r[0],r);
 }
 const rows=[...byDate.values()].sort((a,b)=>a[0].localeCompare(b[0])),lastDate=dates.at(-1)||null,priorYear=String(Number(cutoff.slice(0,4))-1);
 const yearEnd=dates.filter(d=>d.startsWith(priorYear+'-')).at(-1)||null;
 const pack=r=>r?{date:r[0],rank:r[1],points:r[2]}:null;
 const best=rows.reduce((a,b)=>!a||b[1]<a[1]?b:a,null);
 return {status:'observed',latestDate:lastDate,latest:pack(byDate.get(lastDate)),lastObserved:pack(rows.at(-1)),priorYear,yearEndDate:yearEnd,yearEnd:pack(byDate.get(yearEnd)),best:pack(best),count:rows.length,from:rows[0]?.[0]||null,to:rows.at(-1)?.[0]||null};
}
function playerProfileCsv(player,rows,scope,cutoff){
 return researchCsv(['scope','cutoff','provider','category','participant_id','participant','date','match_id','competition','opponent','result','games_won','games_lost','own_rank','opponent_rank','rank_difference','own_rank_date','opponent_rank_date'],rows.map(r=>[scope,cutoff,player.provider,player.discipline,player.id,player.name,r.match.date,r.match.id,r.match.competition,r.opponent,r.won?'W':'L',...r.score,r.rank?.rank,r.opponentRank?.rank,r.rank&&r.opponentRank?r.opponentRank.rank-r.rank.rank:null,r.rank?.publishedDate,r.opponentRank?.publishedDate]));
}
// Compare only stored, dated BWF publications; absence is not proof of unranking.
function rankingDates(index,discipline){
 if(index?.schema!==1||!disciplines.has(discipline)||!Array.isArray(index.categories?.[discipline]?.dates))return [];
 const map=new Map(),bad=new Set();
 for(const r of index.categories[discipline].dates){
  if(!validDay(r?.date)||!Number.isSafeInteger(r.count)||r.count<1)continue;
  if(map.has(r.date)&&map.get(r.date).count!==r.count)bad.add(r.date);
  map.set(r.date,{date:r.date,count:r.count});
 }
 return [...map.values()].filter(r=>!bad.has(r.date)).sort((a,b)=>b.date.localeCompare(a.date));
}
function rankingReference(dates,current,mode){
 if(!validDay(current))return null;
 const prior=dates.filter(r=>r.date<current).sort((a,b)=>b.date.localeCompare(a.date));
 const age=d=>(Date.parse(current)-Date.parse(d))/86400000;
 if(mode==='week')return prior.find(r=>age(r.date)>=6&&age(r.date)<=8)?.date||null;
 if(mode==='month')return prior.find(r=>age(r.date)>=28&&age(r.date)<=42)?.date||null;
 if(mode==='year')return prior.find(r=>r.date.startsWith(String(Number(current.slice(0,4))-1)+'-'))?.date||null;
 if(mode==='previous')return prior[0]?.date||null;
 return null;
}
function rankingSnapshot(doc,discipline,date,count){
 if(doc?.schema!==1||doc.discipline!==discipline||doc.date!==date||!validDay(date)||!disciplines.has(discipline)||!Number.isSafeInteger(count)||count<1||!Array.isArray(doc.rows)||doc.rows.length!==count)return null;
 const map=new Map();
 for(const r of doc.rows){
  if(typeof r?.bwfId!=='string'||! /^[1-9][0-9]*(?:[+][1-9][0-9]*)?$/.test(r.bwfId)||r.bwfId.split('+').length!==(discipline.endsWith('D')?2:1)||new Set(r.bwfId.split('+')).size!==r.bwfId.split('+').length||map.has(r.bwfId)||!Number.isSafeInteger(r.rank)||r.rank<1||!Number.isSafeInteger(r.points)||r.points<0)return null;
  map.set(r.bwfId,r);
 }
 return map;
}
function compareRankingSnapshots(current,prior,discipline,dates){
 if(!validDay(current?.date)||!validDay(prior?.date)||prior.date>=current.date)return null;
 const a=rankingSnapshot(current,discipline,current.date,dates.find(r=>r.date===current.date)?.count),b=rankingSnapshot(prior,discipline,prior.date,dates.find(r=>r.date===prior.date)?.count);
 if(!a||!b)return null;
 const rows=[...new Set([...a.keys(),...b.keys()])].map(id=>{
  const now=a.get(id),before=b.get(id),change=now&&before?before.rank-now.rank:null,pointsChange=now&&before?now.points-before.points:null;
  return {id,name:now?.name||before?.name||id,country:now?.country||before?.country||'',rank:now?.rank??null,priorRank:before?.rank??null,points:now?.points??null,priorPoints:before?.points??null,change,pointsChange,status:!before?'new-observation':!now?'missing-observation':change>0?'up':change<0?'down':'same'};
 });
 return {discipline,current:current.date,prior:prior.date,currentCount:a.size,priorCount:b.size,rows};
}
function rankingComparisonRows(result,filters={}){
 const top=[10,50,100,200,500,1000,1800].includes(Number(filters.top))?Number(filters.top):Infinity,q=norm(filters.q);
 return result.rows.filter(r=>Math.min(r.rank??Infinity,r.priorRank??Infinity)<=top&&(!filters.status||r.status===filters.status)&&(!filters.country||r.country===filters.country)&&(!q||norm([r.id,r.name,r.country].join(' ')).includes(q))).sort((a,b)=>
  (filters.sort==='change'?(b.change??-Infinity)-(a.change??-Infinity):filters.sort==='fall'?(a.change??Infinity)-(b.change??Infinity):0)||(a.rank??Infinity)-(b.rank??Infinity)||(a.priorRank??Infinity)-(b.priorRank??Infinity)||a.id.localeCompare(b.id));
}
function rankingComparisonCsv(result,rows){
 return researchCsv(['discipline','current_publication','prior_publication','bwf_id','name','country','current_rank','prior_rank','rank_change','current_points','prior_points','points_change','observation_status'],rows.map(r=>[result.discipline,result.current,result.prior,r.id,r.name,r.country,r.rank,r.priorRank,r.change,r.points,r.priorPoints,r.pointsChange,r.status]));
}
const coverageText=v=>typeof v==='string'&&!!v.trim()&&!/^(?:unknown|n\/?a|none|null|tbd|tba|-|—|ไม่ระบุ|ไม่มีข้อมูล)$/i.test(v.trim());
const coverageSource=v=>typeof v==='string'&&/^https:\/\/[a-z0-9.-]+(?::[0-9]+)?(?:[/?#][^\s\\]*)?$/i.test(v);
function coverageKickoff(m){
 if(!leagueMatchTime(m)||typeof m.start!=='string'||!/(?:Z|[+-][0-9]{2}:[0-9]{2})$/i.test(m.start)||!Number.isFinite(Date.parse(m.start)))return false;
 const local=new Date(Date.parse(m.start)+7*3600000);
 return Number.isFinite(+local)&&local.toISOString().slice(0,10)===m.date&&local.toISOString().slice(11,16)===m.time;
}
function coverageClean(m){
 return !m.supplemental&&(!m.sourceConflicts||Array.isArray(m.sourceConflicts)&&!m.sourceConflicts.length)&&(!m.historyIdentityReview||Array.isArray(m.historyIdentityReview)&&!m.historyIdentityReview.length)&&(m.alsoReportedBy===undefined||Array.isArray(m.alsoReportedBy)&&!m.alsoReportedBy.some(x=>!x||x.mappingConflict));
}
function coverageQuote(m,now){
 const q=m.priceInfo,p=m.prices,s=q?.sides,price=v=>typeof v==='number'&&Number.isFinite(v)&&v>1;
 if(!Array.isArray(p)||p.length!==2||!p.every(price))return 'missing';
 const book=v=>coverageText(v)&&!['not disclosed','not available','no data','ไม่ระบุ bookmaker'].includes(norm(v));
 if(!q||q.market!=='match_winner'||q.identityVerified!==true||q.sameBookmaker===false||q.conflict||q.sourceConflicts&&(!Array.isArray(q.sourceConflicts)||q.sourceConflicts.length)||!coverageSource(q.source)||!Array.isArray(s)||s.length!==2||!s.every((x,i)=>x&&x.price===p[i]&&book(x.bookmaker))||norm(s[0].bookmaker)!==norm(s[1].bookmaker))return 'unverified';
 const phases=[q.phase,q.stage].map(v=>norm(v).replace(/[ _-]+/g,'_')),live=phases.some(v=>['live','inplay','in_play'].includes(v))||q.inPlay===true,pre=phases.some(v=>['prematch','pre_match','pre_game','pregame'].includes(v))||q.inPlay===false;
 if(phases.some(v=>['open','opening','previous','close','closing','final','historical','history'].includes(v))||['last_price_change','historical','history'].includes(norm(q.observationBasis).replace(/[ _-]+/g,'_'))||live&&pre||m.status==='live'&&!live||m.status==='scheduled'&&live)return 'unverified';
 if(q.rowBinding!==undefined){
  const b=q.rowBinding,keys=Object.keys(b||{}).sort().join(',');
  if(!b||!['aId,bId,id,start','aId,bId,id,provider,start'].includes(keys)||!Object.keys(b).every(k=>coverageText(m[k])&&b[k]===m[k]))return 'unverified';
 }
 const state=freshness(q.checkedAt,now).status;return state==='unknown'?'unverified':state;
}
const coverageColumns=[
 ['date','วันที่'],['time','เวลาเริ่มที่ยืนยัน'],['competition','ชื่อการแข่งขัน'],['country','ประเทศเจ้าภาพ (รหัส)'],['event','เชื่อมปฏิทิน'],['level','ระดับการแข่งขัน'],['tier','ระดับ BWF'],['series','ซีรีส์'],['city','เมือง'],['venue','สนาม'],['prize','เงินรางวัลพร้อมสกุล'],['category','ประเภท'],['round','รอบ'],['a','นักกีฬา A'],['b','นักกีฬา B'],['identity','ID คู่แข่งขัน'],['status','สถานะ'],['score','สกอร์ผลปกติ'],['winner','ผู้ชนะผลปกติ'],['game1','Game 1'],['game2','Game 2'],['game3','Game 3 (เมื่อจำเป็น)'],['rankA','อันดับ A ณ วันแข่ง'],['rankB','อันดับ B ณ วันแข่ง'],['pointsA','คะแนน BWF A'],['pointsB','คะแนน BWF B'],['priceA','ราคา A มีหลักฐาน'],['priceB','ราคา B มีหลักฐาน'],['freshPrice','ราคา A/B สด ≤1 ชม.'],['source','แหล่งข้อมูล'],['checkedAt','เวลาตรวจข้อมูล'],['freshMatch','ข้อมูล Match สด ≤1 ชม.']
];
function coverageChecks(m,e,day,now){
 const clean=coverageClean(m),active=['scheduled','live'].includes(m.status),regular=m.status==='completed'&&!/retir|walk.?over|withdraw|abandon|cancel|default|awarded/i.test(String(m.statusDetail||'')),third=regular&&validFinal(m)&&m.score.map(String).sort().join(',')==='1,2';
 const p=e?m.tournamentCalendar:null,g=gameScores(m),a=observedRank(m,0),b=observedRank(m,1),quote=active?coverageQuote(m,now):null;
 const calFresh=p&&freshness(p.checkedAt,now).status!=='unknown'&&now-Date.parse(p.checkedAt)<=86400000;
 const calendarValue=k=>!!calFresh&&coverageText(p[k]);
 const money=p?.prizeMoney,priceOK=quote==='fresh'||quote==='stale',stamp=freshness(m.checkedAt,now).status;
 const tier=tierEvidence(e||{},[m],now);
 const raw={date:validDay(m.date)&&m.date===day,time:coverageKickoff(m),competition:coverageText(m.competition),country:!!calFresh&&/^[A-Z]{3}$/.test(p.hostCountryCode||'')||/^[A-Z]{3}$/.test(m.country||''),event:!!e,level:calendarValue('level')||!!nativeTier(m,now),tier:!!tier.level&&!tier.conflict,series:calendarValue('series'),city:calendarValue('city'),venue:calendarValue('venue'),prize:!!calFresh&&Number.isSafeInteger(money?.amount)&&money.amount>=0&&/^[A-Z]{3}$/.test(money.currency||''),category:category(m)!=='unknown',round:coverageText(m.round),a:coverageText(m.a),b:coverageText(m.b),identity:!!pairIdentity(m),status:['scheduled','live','completed','postponed','cancelled'].includes(m.status),score:regular?validFinal(m):null,winner:regular?validFinal(m)&&!!pairIdentity(m):null,game1:regular?g.length>=1:null,game2:regular?g.length>=2:null,game3:third?g.length===3:null,rankA:!!a,rankB:!!b,pointsA:!!a&&Number.isSafeInteger(a.points)&&a.points>=0,pointsB:!!b&&Number.isSafeInteger(b.points)&&b.points>=0,priceA:active?priceOK:null,priceB:active?priceOK:null,freshPrice:active?quote==='fresh':null,source:coverageText(m.provider)&&coverageSource(m.source),checkedAt:stamp!=='unknown',freshMatch:active?stamp==='fresh':null};
 return Object.fromEntries(Object.entries(raw).map(([k,v])=>[k,v===null?null:!!v&&(clean||k==='date')]));
}
function coverageSummary(entries){
 const columns=coverageColumns.map(([key,label])=>{
  const eligible=entries.filter(r=>r.checks[key]!==null).length,valid=entries.filter(r=>r.checks[key]===true).length,required=Math.ceil(eligible*9/10);
  return {key,label,eligible,valid,missing:eligible-valid,rate:eligible?100*valid/eligible:null,need:Math.max(0,required-valid),status:!eligible?'no-sample':valid>=required?'pass':'gap'};
 });
 const eligible=columns.reduce((n,r)=>n+r.eligible,0),valid=columns.reduce((n,r)=>n+r.valid,0);
 return {matches:entries.length,columns,eligible,valid,rate:eligible?100*valid/eligible:null,pass:columns.filter(r=>r.status==='pass').length,gap:columns.filter(r=>r.status==='gap').length,noSample:columns.filter(r=>r.status==='no-sample').length};
}
function dailyColumnCoverage(board,events,day,now=Date.now(),eventIds=null){
 if(!validDay(day)||board?.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))return null;
 const byId=new Map(),duplicates=new Set();
 for(const e of events){if(!e?.id)continue;if(byId.has(e.id))duplicates.add(e.id);byId.set(e.id,e);}
 const unique=uniqueMatches(board.matches),entries=[];let wrongDate=0,unlinked=0,conflicts=0;
 for(const m of unique){
  if(m.date!==day){wrongDate++;continue;}
  const candidate=byId.get(m.tournamentCalendar?.id),e=candidate&&!duplicates.has(candidate.id)&&linked(m,candidate,day)?candidate:null;
  if(!e)unlinked++;
  if(eventIds!==null&&(!e||!eventIds.has(e.id)))continue;
  if(!coverageClean(m))conflicts++;
  entries.push({match:m,event:e,checks:coverageChecks(m,e,day,now)});
 }
 return {day,boardStatus:board.connectionStatus||'unknown',boardRows:board.matches.length,duplicateOrMissing:board.matches.length-unique.length,wrongDate,unlinked,conflicts,scope:eventIds===null?'board':'linked-filtered',entries,...coverageSummary(entries)};
}
function coverageGroups(report,kind,key){
 const map=new Map();
 for(const r of report.entries){
  const m=r.match,e=r.event,country=e?hostCode(e):/^[A-Z]{3}$/.test(m.country||'')?m.country:'unknown';
  const group=kind==='country'?country:kind==='category'?category(m):kind==='provider'?(coverageText(m.provider)?m.provider:'unknown'):kind==='level'?(e?navigationGroup(e).label:'unknown'):JSON.stringify([country,e?.id||null,e?.name||(coverageText(m.competition)?m.competition:'unknown')]);
  if(!map.has(group))map.set(group,[]);map.get(group).push(r);
 }
 return [...map.entries()].map(([group,entries])=>({group,matches:entries.length,...coverageSummary(entries).columns.find(c=>c.key===key)})).sort((a,b)=>b.need-a.need||b.missing-a.missing||a.group.localeCompare(b.group));
}
function coverageCsv(report){
 return researchCsv(['date','scope','board_status','column','eligible','valid','missing','coverage_pct','needed_for_90','status'],report.columns.map(c=>[report.day,report.scope,report.boardStatus,c.key,c.eligible,c.valid,c.missing,c.rate===null?null:c.rate.toFixed(2),c.need,c.status]));
}
function coverageGapRows(report,key){
 return report.entries.filter(r=>key?r.checks[key]===false:Object.values(r.checks).includes(false)).map(r=>({match:r.match,event:r.event,missing:coverageColumns.filter(([k])=>r.checks[k]===false).map(([k])=>k)})).sort((a,b)=>b.missing.length-a.missing.length||String(a.match.id).localeCompare(String(b.match.id)));
}
function coverageGapCsv(report,rows){
 return researchCsv(['date','scope','board_status','match_id','competition','provider','category','player_a','player_b','missing_columns'],rows.map(r=>[report.day,report.scope,report.boardStatus,r.match.id,r.event?.name||r.match.competition,r.match.provider,category(r.match),r.match.a,r.match.b,r.missing.join('|')]));
}
const rankBindingFields=['provider','aId','bId','start','gender','discipline'];
function rankSidecarScope(sidecar,day){
 return sidecar===null||sidecar===undefined?'unavailable':sidecar.sport==='badminton'&&sidecar.date===day&&sidecar.matches&&typeof sidecar.matches==='object'&&!Array.isArray(sidecar.matches)?'observed':'invalid-scope';
}
// Project the existing exact rank sidecar onto a copy of each row, never
// guess by names or modify the underlying board. A missing sidecar is not
// evidence that the athlete is unranked.
function projectDailyRanks(board,sidecar,day,now=Date.now()){
 if(!validDay(day)||board?.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))return null;
 const status=rankSidecarScope(sidecar,day),today=new Date(now+7*3600000).toISOString().slice(0,10),reasons={},unique=new Set(uniqueMatches(board.matches));
 const matches=board.matches.map(m=>{
  if(!m||typeof m!=='object')return m;
  const row={...m,bwfRanks:[null,null]};
  const entry=status==='observed'&&Object.hasOwn(sidecar.matches,m.id)?sidecar.matches[m.id]:null;
  let reason=!unique.has(m)||m.date!==day?'invalid-row':!coverageClean(m)||!pairIdentity(m)?'identity-review':status!=='observed'?status:!entry?'entry-missing':!entry.binding||Object.keys(entry.binding).length!==rankBindingFields.length||!rankBindingFields.every(k=>Object.hasOwn(entry.binding,k)&&Object.hasOwn(m,k)&&coverageText(m[k])&&entry.binding[k]===m[k])?'binding-mismatch':!Array.isArray(entry.ranks)||entry.ranks.length!==2?'invalid-pair':null;
  if(!reason){
   row.bwfRanks=entry.ranks.slice();
   const verified=[0,1].map(i=>{const r=observedRank(row,i);return r&&r.publishedDate<=today?r:null;});
   row.bwfRanks=verified;
  }
  for(let i=0;i<2;i++){
   const key=(i?'B':'A')+':'+(reason||(row.bwfRanks[i]?'verified':entry.ranks[i]?'invalid-rank-evidence':'rank-missing'));
   reasons[key]=(reasons[key]||0)+1;
  }
  return row;
 });
 return {board:{...board,matches},status,reasons};
}
const recoveryFamilies=[
 ['identity','ตัวตน / ประเภท / วันเวลา',['date','time','competition','category','round','a','b','identity','status'],'Fixture collector / identity review'],
 ['calendar','ข้อมูลทัวร์นาเมนต์',['country','event','level','tier','series','city','venue','prize'],'Badminton API calendar / approved archive'],
 ['results','ผลและคะแนนรายเกม',['score','winner','game1','game2','game3'],'Existing fixture / result collector'],
 ['ranking','อันดับและคะแนน BWF',['rankA','rankB','pointsA','pointsB'],'Exact rank sidecar / approved BWF import'],
 ['prices','ราคาและความสด',['priceA','priceB','freshPrice'],'Existing verified market collector'],
 ['evidence','หลักฐานและความสด Match',['source','checkedAt','freshMatch'],'Existing collector / evidence review']
];
function recoveryQueue(report){
 const need=new Map(report.columns.map(c=>[c.key,c.need]));
 return recoveryFamilies.map(([family,label,fields,route])=>{
  const affected=report.entries.filter(r=>fields.some(k=>r.checks[k]===false));
  const missing=affected.reduce((n,r)=>n+fields.filter(k=>r.checks[k]===false).length,0);
  return {family,label,route,affected:affected.length,missing,needed:fields.reduce((n,k)=>n+(need.get(k)||0),0),fields:fields.filter(k=>need.get(k)>0)};
 }).sort((a,b)=>b.needed-a.needed||b.affected-a.affected||a.family.localeCompare(b.family));
}
function recoverySourceHealth(board,day,now=Date.now()){
 if(board?.sport!=='badminton'||board.date!==day||!Array.isArray(board.sourceHealth))return [];
 return board.sourceHealth.filter(r=>r&&coverageText(r.provider)&&(r.date===day||r.date===null||r.date===undefined)).map(r=>{
  const dated=r.date===day&&(!r.scope||r.scope==='board'),status=coverageText(r.status)?r.status:'unknown',age=freshness(r.checkedAt,now),count=Number.isSafeInteger(r.matches)&&r.matches>=0?r.matches:null;
  const usable=dated&&!r.retainedObservation&&(status==='ok'&&count!==null||status==='partial'&&count>0)&&age.status!=='unknown';
  return {provider:r.provider,scope:r.scope||'unspecified',date:r.date||null,status,count,checkedAt:r.checkedAt||null,age:age.minutes,evidence:usable?age.status:r.retainedObservation?'retained':'unverified'};
 });
}
function recoveryComparison(board){
 const r=board?.columnRecoveryResult,n=v=>Number.isSafeInteger(v)&&v>=0;
 if(r?.status!=='observed_snapshot_comparison'||r.causalRecoveryAttribution!==false||r.rankingScope!=='private_archive_not_measured'||!['beforeRows','afterRows','matchedFixtureRows','newFixtureIds','removedFixtureIds','changedOrIncompleteIdentityRows'].every(k=>n(r[k])))return null;
 if(r.matchedFixtureRows+r.changedOrIncompleteIdentityRows+r.removedFixtureIds!==r.beforeRows||r.matchedFixtureRows+r.changedOrIncompleteIdentityRows+r.newFixtureIds!==r.afterRows||r.afterRows!==board.matches?.length)return null;
 const columns=(obj,before,after)=>Object.entries(obj||{}).filter(([k,c])=>!['rankA','rankB','rankPointsA','rankPointsB'].includes(k)&&c&&['beforeAvailable','afterAvailable','beforeEligible','afterEligible'].every(k=>n(c[k]))&&c.beforeAvailable<=c.beforeEligible&&c.afterAvailable<=c.afterEligible&&c.beforeEligible<=before&&c.afterEligible<=after&&c.netAvailableChange===c.afterAvailable-c.beforeAvailable).map(([key,c])=>({key,beforeAvailable:c.beforeAvailable,afterAvailable:c.afterAvailable,beforeEligible:c.beforeEligible,afterEligible:c.afterEligible,beforePct:c.beforeEligible?100*c.beforeAvailable/c.beforeEligible:null,afterPct:c.afterEligible?100*c.afterAvailable/c.afterEligible:null,delta:c.netAvailableChange})).sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta)||a.key.localeCompare(b.key));
 return {beforeRows:r.beforeRows,afterRows:r.afterRows,matched:r.matchedFixtureRows,added:r.newFixtureIds,removed:r.removedFixtureIds,changed:r.changedOrIncompleteIdentityRows,all:columns(r.columns,r.beforeRows,r.afterRows),same:columns(r.matchedFixtureColumns,r.matchedFixtureRows,r.matchedFixtureRows)};
}
function recoveryCsv(day,comparison){
 return researchCsv(['date','scope','column','before_available','before_eligible','after_available','after_eligible','net_available_change'],[['whole_board',comparison.all],['same_fixture',comparison.same]].flatMap(([scope,rows])=>rows.map(r=>[day,scope,r.key,r.beforeAvailable,r.beforeEligible,r.afterAvailable,r.afterEligible,r.delta])));
}
const menuDefaults=()=>({version:1,overrides:[],folders:[]});
const menuText=(v,max)=>typeof v==='string'&&v.length<=max&&!/[\u0000-\u001f\u007f]/.test(v);
const menuOrder=v=>Number.isInteger(v)&&v>=-999&&v<=999;
const menuYear=v=>typeof v==='string'&&/^[0-9]{4}$/.test(v);
function validateMenuConfig(raw){
 if(!raw||raw.version!==1||!Array.isArray(raw.overrides)||!Array.isArray(raw.folders)||raw.overrides.length>500||raw.folders.length>30)return null;
 const keys=new Set(),folderIds=new Set(),overrides=[],folders=[];
 for(const r of raw.overrides){
  if(!r||!Array.isArray(r.path)||r.path.length<1||r.path.length>4||!r.path.every(k=>menuText(k,400)&&k.length>0)||!menuText(r.label,100)||!menuOrder(r.order)||typeof r.hidden!=='boolean')return null;
  const key=JSON.stringify(r.path);if(keys.has(key))return null;keys.add(key);
  overrides.push({path:[...r.path],label:r.label.trim(),order:r.order,hidden:r.hidden});
 }
 for(const g of raw.folders){
  if(!g||typeof g.id!=='string'||!/^[a-zA-Z0-9_-]{1,64}$/.test(g.id)||folderIds.has(g.id)||!menuText(g.label,100)||!g.label.trim()||!menuOrder(g.order)||typeof g.hidden!=='boolean'||!Array.isArray(g.links)||g.links.length>100)return null;
  folderIds.add(g.id);const links=[],seen=new Set();
  for(const r of g.links){
   if(!r||!menuYear(r.year)||!menuText(r.id,400)||!r.id.trim())return null;
   const k=JSON.stringify([r.year,r.id]);if(seen.has(k))return null;seen.add(k);links.push({year:r.year,id:r.id});
  }
  folders.push({id:g.id,label:g.label.trim(),order:g.order,hidden:g.hidden,links});
 }
 return {version:1,overrides,folders};
}
function menuNodes(events,year,countryLabel=c=>c){
 return navigationTree(events,countryLabel).map(c=>{
  const path=[c.code];
  return {path,label:countryLabel(c.code),kind:'country',children:c.groups.map(g=>{
   const gp=[...path,g.key];
   return {path:gp,label:g.label,kind:'level',children:g.series.map(s=>{
    const sp=[...gp,s.key];
    return {path:sp,label:s.label,kind:'series',children:s.events.map(e=>({path:[...sp,'edition:'+year+':'+e.id],label:year+' · '+(e.from||'ไม่ระบุวัน')+' · '+e.name,kind:'edition',event:e,children:[]}))};
   })};
  })};
 });
}
function menuFlat(nodes,parents=[]){
 return nodes.flatMap(n=>{const trail=[...parents,n.label];return [{...n,trail:trail.join(' › ')},...menuFlat(n.children,trail)];});
}
function applyMenuConfig(nodes,config,showHidden=false){
 const map=new Map((config?.overrides||[]).map(r=>[JSON.stringify(r.path),r]));
 function walk(items,inherited=false){
  return items.map((n,i)=>{
   const r=map.get(JSON.stringify(n.path)),hidden=inherited||!!r?.hidden,children=walk(n.children,hidden);
   return {...n,display:r?.label||n.label,hidden,order:r?.order||0,originalOrder:i,children,count:n.event?1:children.reduce((a,x)=>a+x.count,0)};
  }).filter(n=>(showHidden||!n.hidden)&&n.count>0).sort((a,b)=>a.order-b.order||a.originalOrder-b.originalOrder);
 }
 return walk(nodes);
}
function menuFolders(config,events,year,showHidden=false){
 const byId=new Map(events.map(e=>[e.id,e]));
 return (config?.folders||[]).filter(g=>showHidden||!g.hidden).map((g,i)=>({...g,originalOrder:i,events:g.links.filter(r=>r.year===year&&byId.has(r.id)).map(r=>byId.get(r.id))})).sort((a,b)=>a.order-b.order||a.originalOrder-b.originalOrder);
}
const masterKey=(year,id)=>JSON.stringify([year,id]);
function masterCatalogIndex(entries,validId){
 const groups=new Map();let invalid=0;
 for(const r of Array.isArray(entries)?entries:[]){
  if(!r||typeof r.id!=='string'||!validId(r.id)||!coverageText(r.name)){invalid++;continue;}
  if(!groups.has(r.id))groups.set(r.id,[]);groups.get(r.id).push(r);
 }
 return {groups,invalid,duplicates:[...groups.values()].filter(v=>v.length>1).length};
}
function tournamentMaster(calendar,dates={}){
 const countries=masterCatalogIndex(calendar?.catalogs?.countries?.entries,id=>/^[A-Z]{3}$/.test(id)),series=masterCatalogIndex(calendar?.catalogs?.series?.entries,id=>!!id.trim());
 const seasons=[],byKey=new Map(),byId=new Map(),byTitle=new Map();let invalid=0,rawRows=0;
 for(const year of Object.keys(calendar?.seasons||{}).filter(menuYear).sort().reverse()){
  const season=calendar.seasons[year],raw=Array.isArray(season?.events)?season.events:[],summary={year,status:season?.status||'unknown',raw:raw.length,invalid:0,editions:0,review:0};seasons.push(summary);rawRows+=raw.length;
  for(const e of raw){
   if(!e||!coverageText(e.id)||!coverageText(e.name)){invalid++;summary.invalid++;continue;}
   const key=masterKey(year,e.id);
   if(!byKey.has(key))byKey.set(key,{key,year,event:e,copies:[],summary});
   byKey.get(key).copies.push(e);
  }
 }
 for(const r of byKey.values()){
  const e=r.event;const title=norm(e.name).replace(/\s+/g,' '),country=hostCode(e);
  for(const [map,key] of [[byId,e.id],[byTitle,JSON.stringify([r.year,country,title])]]){
   if(!map.has(key))map.set(key,[]);map.get(key).push(r);
  }
 }
 const rows=[...byKey.values()].map(r=>{
  const {event:e,year,key,copies,summary}=r,country=hostCode(e),tier=calendarTier(e)||'unknown',sid=coverageText(e.series)?e.series:null,cc=countries.groups.get(country)||[],ss=series.groups.get(sid)||[],issues=[];
  const idReuse=byId.get(e.id).length>1,titlePeers=byTitle.get(JSON.stringify([year,country,norm(e.name).replace(/\s+/g,' ')])).length;
  if(copies.length>1)issues.push('duplicate-id-in-season');
  if(idReuse)issues.push('id-reused-across-seasons');
  if(titlePeers>1)issues.push('same-title-review');
  if(country==='unknown')issues.push('host-unknown');else if(cc.length!==1)issues.push(cc.length?'country-master-duplicate':'country-master-missing');
  if(!sid)issues.push('series-missing');else if(ss.length!==1)issues.push(ss.length?'series-master-duplicate':'series-master-missing');
  if(!range(e))issues.push('date-range-missing');else if(e.from.slice(0,4)!==year)issues.push('season-start-year-review');
  if(!coverageText(e.level))issues.push('level-missing');
  if(tier==='unknown')issues.push('bwf-tier-unconfirmed');
  if(!['finished','upcoming','ongoing','live','cancelled','postponed'].includes(e.status))issues.push('status-unconfirmed');
  const checks=[copies.length===1&&!idReuse,country!=='unknown'&&cc.length===1,!!sid&&ss.length===1,range(e),coverageText(e.level),tier!=='unknown',!issues.includes('status-unconfirmed')];
  summary.editions++;if(issues.length)summary.review++;
  return {key,year,event:e,country,countryName:cc.length===1?cc[0].name:country,seriesId:sid,seriesName:ss.length===1?ss[0].name:null,tier,level:coverageText(e.level)?e.level:'unknown',copies:copies.length,issues,metadataPassed:checks.filter(Boolean).length,metadataTotal:checks.length,indexedDays:range(e)?eventDays(e,dates).length:null,openable:copies.length===1&&!idReuse};
 }).sort((a,b)=>b.year.localeCompare(a.year)||String(a.event.from||'9999').localeCompare(String(b.event.from||'9999'))||a.event.name.localeCompare(b.event.name)||a.key.localeCompare(b.key));
 return {rows,seasons,rawRows,invalid,countryMaster:countries,seriesMaster:series};
}
function masterDimension(master,kind){
 if(kind==='season')return master.seasons.map(s=>({key:s.year,label:s.year,editions:s.editions,review:s.review,records:s.raw,status:s.status+' · invalid '+s.invalid}));
 const map=new Map(),registry=kind==='country'?master.countryMaster:kind==='series'?master.seriesMaster:null;
 if(registry)for(const [key,records] of registry.groups)map.set(key,{key,label:records.length===1?records[0].name:key,editions:0,review:0,records:records.length,status:records.length===1?'registered':'duplicate-master'});
 for(const r of master.rows){
  const key=kind==='country'?r.country:kind==='series'?r.seriesId||'':kind==='tier'?r.tier:r.level;
  if(!map.has(key))map.set(key,{key,label:key||'ไม่ระบุ',editions:0,review:0,records:registry?0:null,status:registry?'not-registered':'observed'});
  const g=map.get(key);g.editions++;if(r.issues.length)g.review++;
 }
 return [...map.values()].sort((a,b)=>b.editions-a.editions||a.label.localeCompare(b.label));
}
function validateMasterPriorities(raw){
 if(!raw||raw.version!==1||!Array.isArray(raw.entries)||raw.entries.length>2000)return null;
 const seen=new Set(),entries=[];
 for(const p of raw.entries){
  if(!p||!menuYear(p.year)||!menuText(p.id,400)||!p.id.trim()||!['A','B','C'].includes(p.priority)||!menuText(p.note,250))return null;
  const key=masterKey(p.year,p.id);if(seen.has(key))return null;seen.add(key);entries.push({year:p.year,id:p.id,priority:p.priority,note:p.note.trim()});
 }
 return {version:1,entries};
}
function masterFilter(master,filters={},priorities={entries:[]}){
 const map=new Map(priorities.entries.map(p=>[masterKey(p.year,p.id),p])),q=norm(filters.q);
 return master.rows.map(r=>({...r,priority:map.get(r.key)?.priority||'',reviewNote:map.get(r.key)?.note||''})).filter(r=>(!filters.year||r.year===filters.year)&&(!filters.country||r.country===filters.country)&&(!filters.tier||r.tier===filters.tier)&&(!filters.priority||(filters.priority==='unset'?!r.priority:r.priority===filters.priority))&&(!filters.issue||(filters.issue==='any'?r.issues.length>0:r.issues.includes(filters.issue)))&&(!q||norm([r.event.name,r.event.id,r.country,r.countryName,r.seriesId,r.seriesName,r.reviewNote].join(' ')).includes(q)));
}
function masterMappings(master,history){
 const byId=new Map(master.rows.filter(r=>r.openable).map(r=>[r.event.id,r])),groups=new Map();let linkedRows=0,unlinked=0,excluded=0;
 for(const m of uniqueMatches(history||[])){
  if(!inventorySafe(m))continue;const r=byId.get(m.tournamentCalendar?.id);
  if(!r||!linked(m,r.event,m.date)){unlinked++;continue;}
  linkedRows++;
  const key=JSON.stringify([r.key,m.provider,m.competition]),g=groups.get(key)||{key,editionKey:r.key,year:r.year,eventId:r.event.id,eventName:r.event.name,provider:m.provider,title:m.competition,rows:0,first:m.date,last:m.date};
  g.rows++;if(m.date<g.first)g.first=m.date;if(m.date>g.last)g.last=m.date;groups.set(key,g);
 }
 excluded=(history||[]).length-linkedRows-unlinked;
 return {linkedRows,unlinked,excluded,groups:[...groups.values()].sort((a,b)=>b.rows-a.rows||a.key.localeCompare(b.key))};
}
function masterCsv(rows){
 return researchCsv(['season','calendar_id','calendar_name','host_code','country_master_name','series_id','series_master_name','level','bwf_tier','from','to','calendar_status','raw_copies','indexed_days','metadata_checks_passed','metadata_checks_total','issues','local_priority','local_note'],rows.map(r=>[r.year,r.event.id,r.event.name,r.country,r.countryName,r.seriesId,r.seriesName,r.level,r.tier,r.event.from,r.event.to,r.event.status,r.copies,r.indexedDays,r.metadataPassed,r.metadataTotal,r.issues.join('|'),r.priority,r.reviewNote]));
}
function masterMappingCsv(groups){
 return researchCsv(['season','calendar_id','calendar_name','provider','observed_competition_label','linked_match_rows','first','last'],groups.map(g=>[g.year,g.eventId,g.eventName,g.provider,g.title,g.rows,g.first,g.last]));
}
// Historical completeness is deliberately separate from daily live coverage.
const performanceFields=[['time','เวลาเริ่มยืนยัน'],['category','ประเภท'],['round','รอบ'],['a','ชื่อ A'],['b','ชื่อ B'],['identity','ID A/B'],['status','สถานะ'],['score','ผลปกติ'],['winner','ผู้ชนะยืนยัน'],['game1','Game 1'],['game2','Game 2'],['game3','Game 3 เมื่อจำเป็น'],['source','แหล่งข้อมูล']];
function performancePeriod(day,mode){
 if(!validDay(day))return null;
 if(mode==='day')return day;
 if(mode==='month')return day.slice(0,7);
 if(mode==='year')return day.slice(0,4);
 if(mode==='week'){const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d.toISOString().slice(0,10);}
 return null;
}
function performanceIndex(master,history){
 const byId=new Map(master.rows.filter(r=>r.openable).map(r=>[r.event.id,r])),entries=[];let unlinked=0,excluded=0;
 const unique=uniqueMatches(history||[]);excluded=(history||[]).length-unique.length;
 for(const m of unique){
  if(!inventorySafe(m)){excluded++;continue;}
  const r=byId.get(m.tournamentCalendar?.id);
  if(!r||!linked(m,r.event,m.date)){unlinked++;continue;}
  const identity=!!pairIdentity(m),final=validFinal(m),verified=final&&identity,regular=m.status==='completed'&&!/retir|walk.?over|withdraw|abandon|cancel|default|awarded/i.test(String(m.statusDetail||'')),games=verified?gameScores(m):[],third=final&&Number(m.score[0])+Number(m.score[1])===3;
  const checks={time:coverageKickoff(m),category:category(m)!=='unknown',round:coverageText(m.round),a:coverageText(m.a),b:coverageText(m.b),identity,status:['scheduled','live','completed','postponed','cancelled'].includes(m.status),score:regular?final:null,winner:regular?verified:null,game1:regular?games.length>=1:null,game2:regular?games.length>=2:null,game3:regular&&third?games.length===3:null,source:coverageText(m.provider)&&coverageSource(m.source)};
  entries.push({match:m,edition:r,category:category(m),verified,games,checks});
 }
 return {entries,unlinked,excluded,raw:(history||[]).length};
}
function performanceFilter(data,f={}){
 if(f.from&&!validDay(f.from)||f.to&&!validDay(f.to)||f.from&&f.to&&f.from>f.to)return null;
 return data.entries.filter(r=>(!f.year||r.edition.year===f.year)&&(!f.country||r.edition.country===f.country)&&(!f.tier||r.edition.tier===f.tier)&&(!f.series||r.edition.seriesId===f.series)&&(!f.edition||r.edition.key===f.edition)&&(!f.category||r.category===f.category)&&(!f.from||r.match.date>=f.from)&&(!f.to||r.match.date<=f.to));
}
function performanceSummary(entries){
 const counts={observed:entries.length,completed:0,scheduled:0,live:0,other:0,verified:0,straight:0,decider:0,game1:0,game2:0,game3:0,gamePoints:0,gameCount:0},editions=new Set(),participants=new Set(),days=new Set();
 const columns=performanceFields.map(([key,label])=>({key,label,eligible:0,valid:0}));
 for(const r of entries){
  const m=r.match;editions.add(r.edition.key);days.add(m.date);
  counts[['completed','scheduled','live'].includes(m.status)?m.status:'other']++;
  if(r.verified){counts.verified++;if(Number(m.score[0])+Number(m.score[1])===2)counts.straight++;else counts.decider++;
   for(const id of [m.aId,m.bId])participants.add(JSON.stringify([m.provider,r.category,id]));
   for(let i=0;i<r.games.length;i++){counts['game'+(i+1)]++;counts.gameCount++;counts.gamePoints+=r.games[i][0]+r.games[i][1];}
  }
  for(const c of columns){const v=r.checks[c.key];if(v!==null){c.eligible++;if(v===true)c.valid++;}}
 }
 for(const c of columns){c.rate=c.eligible?100*c.valid/c.eligible:null;c.need=Math.max(0,Math.ceil(c.eligible*.9)-c.valid);}
 const eligible=columns.reduce((n,c)=>n+c.eligible,0),valid=columns.reduce((n,c)=>n+c.valid,0);
 return {...counts,editions:editions.size,days:days.size,participants:participants.size,avgGamePoints:counts.gameCount?counts.gamePoints/counts.gameCount:null,coverage:eligible?100*valid/eligible:null,eligible,valid,columns,pass:columns.filter(c=>c.rate!==null&&c.rate>=90).length,gap:columns.filter(c=>c.rate!==null&&c.rate<90).length,noSample:columns.filter(c=>c.rate===null).length};
}
function performanceGroups(entries,mode){
 const map=new Map();
 for(const r of entries){
  const e=r.edition;
  const key=mode==='season'?e.year:mode==='country'?e.country:mode==='tier'?e.tier:mode==='series'?e.seriesId||'':mode==='edition'?e.key:mode==='category'?r.category:performancePeriod(r.match.date,mode);
  if(key===null)continue;
  const label=mode==='edition'?e.year+' · '+e.event.name+' ['+e.event.id+']':mode==='series'?e.seriesName||key||'ไม่ระบุ Series':mode==='country'?e.countryName:key;
  if(!map.has(key))map.set(key,{key,label,entries:[]});map.get(key).entries.push(r);
 }
 return [...map.values()].map(g=>({key:g.key,label:g.label,...performanceSummary(g.entries)})).sort((a,b)=>['day','week','month','year','season'].includes(mode)?a.key.localeCompare(b.key):b.observed-a.observed||a.label.localeCompare(b.label)||a.key.localeCompare(b.key));
}
function performanceCsv(groups,mode){
 return researchCsv(['group_by','key','label','observed','completed','verified_regular','scheduled','live','other','straight_2_0','decider_2_1','game1_verified','game2_verified','game3_verified','mean_total_points_per_verified_game','provider_scoped_participants','observed_editions','observed_days','valid_cells','eligible_cells','historical_coverage_pct','columns_pass_90','columns_below_90','columns_no_sample'],groups.map(g=>[mode,g.key,g.label,g.observed,g.completed,g.verified,g.scheduled,g.live,g.other,g.straight,g.decider,g.game1,g.game2,g.game3,g.avgGamePoints?.toFixed(2),g.participants,g.editions,g.days,g.valid,g.eligible,g.coverage?.toFixed(2),g.pass,g.gap,g.noSample]));
}
function performanceCoverageCsv(groups,mode){
 return researchCsv(['group_by','key','label','column','eligible','valid','coverage_pct','needed_for_90'],groups.flatMap(g=>g.columns.map(c=>[mode,g.key,g.label,c.key,c.eligible,c.valid,c.rate?.toFixed(2),c.need])));
}
const core={performanceFields,performancePeriod,performanceIndex,performanceFilter,performanceSummary,performanceGroups,performanceCsv,performanceCoverageCsv,masterKey,masterCatalogIndex,tournamentMaster,masterDimension,validateMasterPriorities,masterFilter,masterMappings,masterCsv,masterMappingCsv,menuDefaults,validateMenuConfig,menuNodes,menuFlat,applyMenuConfig,menuFolders,rankSidecarScope,projectDailyRanks,recoveryFamilies,recoveryQueue,recoverySourceHealth,recoveryComparison,recoveryCsv,coverageColumns,coverageKickoff,coverageQuote,coverageChecks,coverageSummary,dailyColumnCoverage,coverageGroups,coverageCsv,coverageGapRows,coverageGapCsv,rankingDates,rankingReference,rankingSnapshot,compareRankingSnapshots,rankingComparisonRows,rankingComparisonCsv,profileIdentity,profileKey,playerRoster,playerProfile,profileRankSummary,playerProfileCsv,timelineMinute,timelineHourRows,tournamentTimeline,tournamentTimelineCsv,knockoutStage,knockoutLabel,observedProgression,progressionCsv,standingsAudit,groupStandingsCsv,leagueMatchTime,leagueMatchRows,leagueMatchCsv,dailyLeagueDashboard,dailyCountryTotals,dailyLeagueCsv,navigationGroup,navigationTree,monthlyCoverage,researchCsv,competitionInventory,inventoryFilter,inventoryCsv,nativeMatchCsv,backfillQueue,gapCsv,archiveEventRows,gameScores,archiveEditions,archiveFinals,archiveTierStats,editionCoverage,finalCsv,countryCatalog,countryDashboard,monthBounds,monthEvents,calendarMonths,calendarCsv,registryCsv,formSeries,rankIdentity,archiveBest,chartScale,seriesEditions,compareEditions,observedRank,formHistory,limitH2H,validDay,range,editions,filterEvents,eventDays,linked,selectMatches,calendarSummary,dailySummary,archivedGroups,eventStandings,calendarTier,seriesCatalog,validFinal,participantStats,roundOrder,matchCsv,category,pairIdentity,uniqueMatches,finalsSummary,drawColumns,headToHead,freshness,nativeTier,tierEvidence};
if(typeof module==='object'&&module.exports)module.exports=core;
if(!root?.document)return;
const doc=root.document,$=id=>doc.getElementById('bl-'+id),get=path=>root.RallybookHubCore.get(path);
const q=new URLSearchParams(root.location.search);
const views=['overview','standings','results','fixtures','draw','finals','stats','players','h2h','form','compare','archive-matches','quality'];
let historyData=null,historyPromise=null,historyError='',h2hEpoch=0,historyEpoch=0;
let leagueDayBoard=null,leagueDayRanks=null,leagueDayError='',leagueDayEpoch=0,leagueDayLoading=false,leagueMatchPage=0;
let standingsData=null,standingsError='',standingsPromise=null,standingsEpoch=0;
let calendar,index,events=[],selected=null,view=views.includes(q.get('view'))?q.get('view'):'overview',epoch=0,loadEpoch=0,matchData=null;
const el=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n};
function anchor(label,path,params={}){const a=el('a',label);a.href=path+'?'+new URLSearchParams(params);return a;}
function options(select,values,all){const old=select.value;select.replaceChildren();if(all)select.append(new Option(all,''));for(const [v,label] of values)select.append(new Option(label,v));if([...select.options].some(o=>o.value===old))select.value=old;}
const countryName=c=>calendar?.catalogs?.countries?.entries?.find(x=>x.id===c)?.name|| (c==='unknown'?'ไม่ระบุประเทศ':c);
function note(t){const n=el('p',t);n.className='bl-note';return n;}
function state(){const p=new URLSearchParams({year:$('year').value,view});if($('country').value)p.set('country',$('country').value);if($('level').value)p.set('level',$('level').value);if($('tier').value)p.set('tier',$('tier').value);if($('search').value)p.set('q',$('search').value);if(selected)p.set('event',selected.id);if($('discipline').value)p.set('discipline',$('discipline').value);root.history.replaceState(null,'','?'+p);}
const menuStorageKey='rallybook.badminton.menu.v1';
let menuConfig=menuDefaults(),menuStorageWarning='',menuPreviewHidden=false;
try{const raw=root.localStorage.getItem(menuStorageKey);if(raw){const parsed=validateMenuConfig(JSON.parse(raw));if(parsed)menuConfig=parsed;else menuStorageWarning='การตั้งค่าเดิมไม่ถูกต้อง · ใช้ค่าเริ่มต้น';}}catch{menuStorageWarning='ไม่สามารถอ่านการตั้งค่าจากเบราว์เซอร์ · ใช้ค่าเริ่มต้น';}
function menuNotice(t){$('menu-status').textContent=t+(menuStorageWarning?' · '+menuStorageWarning:'');}
function saveMenu(next,message){
 const valid=validateMenuConfig(next);if(!valid){menuNotice('ข้อมูลไม่ถูกต้องหรือเกินขีดจำกัด · ไม่บันทึก');return false;}
 menuConfig=valid;menuStorageWarning='';
 try{root.localStorage.setItem(menuStorageKey,JSON.stringify(valid));}catch{menuStorageWarning='บันทึกในเครื่องไม่ได้ · ใช้ได้เฉพาะขณะเปิดหน้านี้ โปรด Export JSON';}
 tree();menuNotice(message);return true;
}
function currentMenuNodes(){return menuNodes(events,$('year').value,countryName);}
function menuEditorNode(){
 const key=$('menu-node').value;
 return menuFlat(currentMenuNodes()).find(n=>JSON.stringify(n.path)===key);
}
function menuNodeFields(){
 const n=menuEditorNode(),r=n&&menuConfig.overrides.find(x=>JSON.stringify(x.path)===JSON.stringify(n.path));
 $('menu-label').value=r?.label||'';$('menu-order').value=r?.order||0;$('menu-hide').checked=!!r?.hidden;
 $('menu-original').textContent=n?'ชื่อจากปฏิทิน: '+n.trail:'เลือกหัวข้อจากฤดูกาล';
 for(const k of ['menu-label','menu-order','menu-hide','menu-save','menu-clear'])$(k).disabled=!n;
}
function menuFolderFields(){
 const g=menuConfig.folders.find(x=>x.id===$('menu-folder').value);
 $('menu-folder-label').value=g?.label||'';$('menu-folder-order').value=g?.order||0;$('menu-folder-hide').checked=!!g?.hidden;
 options($('menu-folder-link'),(g?.links||[]).map(r=>[JSON.stringify([r.year,r.id]),r.year+' · '+(editions(calendar,r.year).find(e=>e.id===r.id)?.name||r.id)]),'เลือกทางลัดที่จะลบ');
 for(const k of ['menu-folder-delete','menu-folder-add-link','menu-folder-remove-link'])$(k).disabled=!g;
}
function showMenuEditor(){
 if(!$('menu-panel').open)return;
 const query=norm($('menu-search').value),kind=$('menu-kind').value,flat=menuFlat(currentMenuNodes()),filtered=flat.filter(n=>(!kind||n.kind===kind)&&(!query||norm(n.trail+' '+n.path.join(' ')).includes(query)));
 const old=$('menu-node').value,visible=filtered.slice(0,300);
 if(filtered.some(n=>JSON.stringify(n.path)===old)&&!visible.some(n=>JSON.stringify(n.path)===old))visible.push(filtered.find(n=>JSON.stringify(n.path)===old));
 options($('menu-node'),visible.map(n=>[JSON.stringify(n.path),n.trail]),'เลือกหัวข้อ');
 $('menu-found').textContent='พบ '+filtered.length+' หัวข้อ · แสดง '+visible.length+' · ปรับแต่งแล้ว '+menuConfig.overrides.length+' / 500 (รวมทุกฤดูกาล)';
 menuNodeFields();
 options($('menu-folder'),menuConfig.folders.map(g=>[g.id,g.label]),'สร้างกลุ่มใหม่');
 options($('menu-event'),events.map(e=>[e.id,e.name+' · '+(e.from||'—')]),'เลือกรายการจากฤดูกาลนี้');
 menuFolderFields();
}
function bindMenuEditor(){
 $('menu-panel').addEventListener('toggle',()=>{if($('menu-panel').open){showMenuEditor();menuNotice('การตั้งค่าเมนูเฉพาะเบราว์เซอร์');}});
 $('menu-search').oninput=showMenuEditor;$('menu-kind').onchange=showMenuEditor;$('menu-node').onchange=menuNodeFields;
 $('menu-preview').onchange=()=>{menuPreviewHidden=$('menu-preview').checked;tree();};
 $('menu-save').onclick=()=>{
  const n=menuEditorNode();if(!n)return;
  const key=JSON.stringify(n.path),label=$('menu-label').value.trim(),order=$('menu-order').valueAsNumber,hidden=$('menu-hide').checked;
  const overrides=menuConfig.overrides.filter(r=>JSON.stringify(r.path)!==key);
  if(label||order!==0||hidden)overrides.push({path:n.path,label,order,hidden});
  saveMenu({...menuConfig,overrides},'บันทึกหัวข้อแล้ว');
 };
 $('menu-clear').onclick=()=>{const n=menuEditorNode();if(n)saveMenu({...menuConfig,overrides:menuConfig.overrides.filter(r=>JSON.stringify(r.path)!==JSON.stringify(n.path))},'คืนค่าหัวข้อเดิมแล้ว');};
 $('menu-folder').onchange=menuFolderFields;
 $('menu-folder-save').onclick=()=>{
  const old=menuConfig.folders.find(g=>g.id===$('menu-folder').value),label=$('menu-folder-label').value.trim(),order=$('menu-folder-order').valueAsNumber,hidden=$('menu-folder-hide').checked;
  let id=old?.id;if(!id){let i=1;while(menuConfig.folders.some(g=>g.id==='folder-'+i))i++;id='folder-'+i;}
  const g={id,label,order,hidden,links:old?.links||[]},folders=old?menuConfig.folders.map(x=>x.id===id?g:x):[...menuConfig.folders,g];
  if(saveMenu({...menuConfig,folders},'บันทึกกลุ่มทางลัดแล้ว')){$('menu-folder').value=id;menuFolderFields();}
 };
 $('menu-folder-delete').onclick=()=>{const id=$('menu-folder').value;if(id&&root.confirm('ลบกลุ่มทางลัดนี้? ไม่ลบรายการจากฐานข้อมูล'))saveMenu({...menuConfig,folders:menuConfig.folders.filter(g=>g.id!==id)},'ลบกลุ่มทางลัดแล้ว');};
 $('menu-folder-add-link').onclick=()=>{
  const id=$('menu-folder').value,e=events.find(e=>e.id===$('menu-event').value),year=$('year').value,g=menuConfig.folders.find(x=>x.id===id);
  if(!g||!e||!menuYear(year)){menuNotice('เลือกกลุ่มและรายการก่อน');return;}
  if(g.links.some(r=>r.year===year&&r.id===e.id)){menuNotice('มีทางลัดนี้แล้ว');return;}
  saveMenu({...menuConfig,folders:menuConfig.folders.map(x=>x.id===id?{...x,links:[...x.links,{year,id:e.id}]}:x)},'เพิ่มทางลัดแล้ว');
 };
 $('menu-folder-remove-link').onclick=()=>{
  const id=$('menu-folder').value,key=$('menu-folder-link').value;if(!id||!key){menuNotice('เลือกทางลัดที่จะลบ');return;}
  saveMenu({...menuConfig,folders:menuConfig.folders.map(x=>x.id===id?{...x,links:x.links.filter(r=>JSON.stringify([r.year,r.id])!==key)}:x)},'ลบทางลัดแล้ว');
 };
 $('menu-reset').onclick=()=>{if(root.confirm('คืนค่าเมนูทั้งหมดและลบกลุ่มทางลัดในเบราว์เซอร์นี้?'))saveMenu(menuDefaults(),'คืนค่าเริ่มต้นแล้ว');};
 $('menu-export').onclick=()=>{
  const url=URL.createObjectURL(new Blob([JSON.stringify(menuConfig,null,2)],{type:'application/json'})),a=el('a');a.href=url;a.download='rallybook-badminton-menu-v1.json';doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
 $('menu-import').onchange=async()=>{
  const input=$('menu-import'),file=input.files?.[0];input.value='';if(!file)return;
  if(file.size>1000000){menuNotice('ไฟล์ใหญ่เกิน 1 MB');return;}
  try{const valid=validateMenuConfig(JSON.parse(await file.text()));if(!valid){menuNotice('รูปแบบไฟล์ไม่ถูกต้อง · คงค่าเดิม');return;}if(root.confirm('แทนที่การตั้งค่าเมนูทั้งหมดด้วยไฟล์นี้?'))saveMenu(valid,'นำเข้าการตั้งค่าแล้ว');}catch{menuNotice('อ่าน JSON ไม่สำเร็จ · คงค่าเดิม');}
 };
}
function tree(){
 const filtered=filteredCalendar(),host=$('tree'),nodes=menuNodes(filtered,$('year').value,countryName),groups=applyMenuConfig(nodes,menuConfig,menuPreviewHidden),folders=menuFolders(menuConfig,filtered,$('year').value,menuPreviewHidden);
 const old=new Map([...host.querySelectorAll('details[data-nav-key]')].map(d=>[d.dataset.navKey,d.open]));
 const branch=(key,label,active,initial,hidden)=>{
  const d=el('details');d.dataset.navKey=JSON.stringify(key);d.open=active||(old.has(d.dataset.navKey)?old.get(d.dataset.navKey):initial);
  if(hidden)d.classList.add('bl-menu-hidden');d.append(el('summary',label+(hidden?' · ซ่อน':'') ));return d;
 };
 const button=(e,label,hidden=false)=>{
  const b=el('button',label+(hidden?' · ซ่อน':''));b.className='bl-event'+(hidden?' bl-menu-hidden':'');b.type='button';b.title=e.name;b.setAttribute('aria-current',String(e.id===selected?.id));b.onclick=()=>choose(e);return b;
 };
 const visible=groups.reduce((n,g)=>n+g.count,0);
 $('count').textContent=groups.length+' กลุ่มประเทศ / '+visible+' รายการในเมนู'+(visible!==filtered.length?' · ซ่อน '+(filtered.length-visible)+' รายการ':'')+' / ปฏิทิน '+filtered.length+' รายการ';
 host.replaceChildren();
 if(folders.length){
  const section=el('div');section.className='bl-menu-shortcuts';section.append(el('h3','กลุ่มทางลัดของฉัน'));
  for(const g of folders){
   const d=branch(['@folder',g.id],g.label+' ('+g.events.length+'/'+g.links.length+')',g.events.some(e=>e.id===selected?.id),false,g.hidden);
   for(const e of g.events)d.append(button(e,e.name+' · '+(e.from||'—')));
   if(!g.events.length)d.append(el('small','ไม่มีทางลัดตรงฤดูกาล/ตัวกรองนี้'));
   section.append(d);
  }
  host.append(section);
 }
 function draw(items,parent){
  for(const n of items){
   if(n.event){parent.append(button(n.event,n.display,n.hidden));continue;}
   const active=!!selected&&menuFlat(n.children).some(x=>x.event?.id===selected.id);
   const d=branch(n.path,n.display+' ('+n.count+')',active,groups.length<=3&&items.length<=3,n.hidden);
   draw(n.children,d);parent.append(d);
  }
 }
 draw(groups,host);
 if(!groups.length)host.append(el('p',filtered.length?'เมนูหลักถูกซ่อน · เปิดแสดงหัวข้อที่ซ่อนใน Menu Management':'ไม่พบรายการตามตัวกรอง'));
 if(selected&&!menuFlat(groups).some(n=>n.event?.id===selected.id))host.append(el('small','รายการที่เปิดอยู่ถูกซ่อนในเมนูหลัก · ข้อมูลยังคงอยู่'));
 showMenuEditor();
 if($('country-panel').open)showCountryCalendar();if($('league-day-panel').open)showLeagueDay();if($('registry-panel').open)showCountryRegistry();if($('history-panel').open)showHistoryCenter();if($('inventory-panel').open)showInventory();if($('master-panel').open)showTournamentMaster();if($('perf-panel').open)showLeaguePerformance();
}
function season(){events=editions(calendar,$('year').value);const m=calendarSummary(calendar,$('year').value);$('catalog').textContent='ปฏิทิน '+m.events+' รายการ · ประเทศเจ้าภาพที่ระบุ '+m.countries+' · ไม่ระบุประเทศ '+m.unknownCountry+' · สถานะ '+m.status+' | ทะเบียนรายการ '+(m.series??'—')+' ซีรีส์ · ทะเบียนประเทศ/สมาคม '+(m.countryCatalog??'—')+' (ไม่ใช่จำนวนประเทศเจ้าภาพ)';options($('country'),[...new Set(events.map(hostCode))].sort().map(c=>[c,countryName(c)]),'ทุกประเทศ');options($('level'),[...new Set(events.map(e=>e.level||'unknown'))].sort().map(x=>[x,x]),'ทุกระดับ');options($('tier'),[...tiers,'unknown'].map(t=>[t,t==='unknown'?'ยังไม่ยืนยันระดับ BWF':t]),'ทุกระดับ BWF');}
function table(rows){const wrap=el('div');wrap.className='bl-table';const t=el('table'),h=el('thead'),tr=el('tr');for(const label of ['วันที่ / เวลาไทย','ประเภท','รอบ','นักกีฬา A','นักกีฬา B','สถานะ','สกอร์','Game 1','Game 2','Game 3','รายละเอียด'])tr.append(el('th',label));h.append(tr);t.append(h);const body=el('tbody');for(const m of rows){const r=el('tr');const score=Array.isArray(m.score)&&m.score.length===2?m.score.map(v=>v??'—').join(' : '):'—';const verifiedGames=gameScores(m),games=[0,1,2].map(i=>verifiedGames[i]?.join(' : ')||'—');const cells=[m.date+' '+(m.kickoffConfirmed===false?'—':m.time||'—'),category(m)==='unknown'?'ยังไม่ยืนยัน':category(m),m.round||'—',m.a||'—',m.b||'—',({completed:'จบแล้ว',scheduled:'รอแข่งขัน',live:'กำลังแข่ง'})[m.status]||m.status||'ไม่ระบุ',score,...games];cells.forEach((v,i)=>{const td=el('td',v);if(validFinal(m)&&((i===3&&m.winner===1)||(i===4&&m.winner===2)))td.className='bl-win';r.append(td);});const td=el('td');td.append(anchor('Match','sports-match.html',{sport:'badminton',date:m.date,id:m.id}));r.append(td);body.append(r);}t.append(body);wrap.append(t);return wrap;}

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
 if(groups.length){
  const audit=standingsAudit(groups);host.append(el('h3','Group Stage · ตารางคะแนนจากต้นทาง'),dataTable(['ประเภท','กลุ่ม','จำนวนแถว','ขาดคะแนน','ขาดจำนวนแข่ง','สถานะ'],audit.map(a=>[a.group.discipline,a.group.group,a.participants,a.missingPoints,a.missingPlayed,a.ambiguous?'พบหลายชุด · ไม่รวมอันดับ':'ข้อมูลต้นทาง'])),csvButton('ส่งออกตารางกลุ่ม CSV','badminton-group-standings-'+$('year').value+'.csv',groupStandingsCsv(groups)));
  for(const a of audit){if(a.ambiguous)host.append(note('กลุ่ม '+a.group.group+' มีหลายชุดข้อมูล ไม่รวมคะแนนหรือเลือกอันดับแทน'));host.append(standingsTable(a.group));}
 }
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



function filteredCalendar(){return filterEvents(events,{country:$('country').value,level:$('level').value,tier:$('tier').value,q:$('search').value});}
function csvButton(label,name,content){
 const b=el('button',label);b.type='button';b.onclick=()=>{
  const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'})),a=el('a');a.href=url;a.download=name;doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };return b;
}
function openEdition(year,e){
 $('year').value=year;season();for(const k of ['country','level','tier','search'])$(k).value='';
 $('country').value=hostCode(e);choose(e);$('title').scrollIntoView({block:'start'});
}
function showCountryCalendar(){
 const host=$('country-content');host.replaceChildren();if(!calendar)return;
 const year=$('year').value,rows=filteredCalendar(),groups=countryDashboard(calendar,year,rows);
 const known=groups.filter(g=>g.code!=='unknown'),unknown=groups.find(g=>g.code==='unknown')?.events||0;
 const metrics=el('div');metrics.className='bl-metrics';
 for(const [label,v] of [['รายการตามตัวกรอง',rows.length],['ประเทศเจ้าภาพ',known.length],['ไม่ระบุประเทศ',unknown],['จบตามสถานะปฏิทิน',rows.filter(e=>e.status==='finished').length],['ล่วงหน้าตามปฏิทิน',rows.filter(e=>e.status==='upcoming').length],['ไม่ทราบช่วงวัน',rows.filter(e=>!range(e)).length]])metrics.append(el('span',label+' '+v));
 host.append(metrics,note('ประเทศเจ้าภาพไม่ใช่สัญชาติผู้เล่น · จำนวนรายการจากปฏิทินที่โหลดเท่านั้น · สถานะตามผู้ให้บริการ ไม่ใช่ผลการแข่งขันที่ยืนยันแล้ว'));
 const table=dataTable(['ประเทศเจ้าภาพ','รายการ','ซีรีส์ที่มี ID','จบตามปฏิทิน','ล่วงหน้า','สถานะอื่น','มีช่วงวัน','มีระดับ BWF จากชื่อ/ข้อมูล'],groups.map(g=>[g.code==='unknown'?'ไม่ระบุประเทศ':g.name+' ('+g.code+')',g.events,g.series,g.finished,g.upcoming,g.other,g.dated,g.knownTier]));
 [...table.querySelectorAll('tbody tr')].forEach((tr,i)=>{
  const g=groups[i],b=el('button',tr.cells[0].textContent);b.type='button';b.onclick=()=>{$('country').value=g.code;$('country').dispatchEvent(new Event('change'));};tr.cells[0].replaceChildren(b);
 });
 host.append(table);
 if(rows.length)host.append(csvButton('ส่งออกปฏิทินตามตัวกรอง (CSV)','badminton-calendar-'+year+'.csv',calendarCsv(rows,year)));
 const months=calendarMonths(rows,year),max=Math.max(1,...months.map(m=>m.active)),chart=el('div');chart.className='bl-month-grid';
 for(const m of months){
  const b=el('button');b.type='button';b.className='bl-month';b.setAttribute('aria-pressed',String(Number($('month').value)===m.month));b.setAttribute('aria-label','เดือน '+m.month+' มีรายการคาบเกี่ยว '+m.active+' เริ่ม '+m.starts);
  const track=el('span');track.className='bl-month-track';const bar=el('span');bar.className='bl-month-bar';bar.style.height=100*m.active/max+'%';track.append(bar);
  b.append(el('strong',String(m.active)),track,el('span',String(m.month).padStart(2,'0')),el('small','เริ่ม '+m.starts));
  b.onclick=()=>{$('month').value=String(m.month);showCountryCalendar();};chart.append(b);
 }
 host.append(el('h3','ปฏิทินรายปี '+year),el('small','แท่ง = รายการที่คาบเกี่ยวเดือน · รายการข้ามเดือนนับในแต่ละเดือนที่คาบเกี่ยว · เริ่ม = จำนวนรายการที่เริ่มในเดือนนั้น'),chart);
 const month=Number($('month').value),visible=month?monthEvents(rows,year,month):[...rows].sort((a,b)=>String(a.from||'9999').localeCompare(String(b.from||'9999'))||a.name.localeCompare(b.name));
 host.append(el('h3',month?'รายการเดือน '+String(month).padStart(2,'0'):'รายการตลอดฤดูกาล'),el('p','พบ '+visible.length+' รายการ'));
 const list=dataTable(['รายการ','ประเทศ','เมือง','เริ่ม','สิ้นสุด','ระดับ','สถานะปฏิทิน'],visible.map(e=>[e.name,countryName(hostCode(e)),e.city,range(e)?e.from:null,range(e)?e.to:null,calendarTier(e)||e.level,e.status]));
 [...list.querySelectorAll('tbody tr')].forEach((tr,i)=>{const b=el('button',visible[i].name);b.type='button';b.onclick=()=>openEdition(year,visible[i]);tr.cells[0].replaceChildren(b);});
 host.append(list);
 if(month&&visible.length)host.append(csvButton('ส่งออกเดือนที่เลือก (CSV)','badminton-calendar-'+year+'-'+String(month).padStart(2,'0')+'.csv',calendarCsv(visible,year)));
}


function bangkokDay(){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
 return ['year','month','day'].map(k=>parts.find(p=>p.type===k)?.value).join('-');
}
function showTournamentTimeline(host,all,boardStatus){
 const rows=tournamentTimeline(all),day=$('league-day').value;
 const box=el('details');box.className='bl-day-timeline';box.open=true;box.append(el('summary','Tournament Timeline · 00:00–24:00 (UTC+7)'));
 box.append(note('แกน X = ชั่วโมงเริ่ม Match · แกน Y = ประเทศ / ระดับ / รายการ · แถบสีฟ้าแสดงช่วงเวลาเริ่มแรก–สุดท้ายที่พบ ไม่ใช่ระยะเวลาการแข่งขัน · คลิกช่องชั่วโมงเพื่อกรองตาราง Match ด้านล่าง'));
 if(!rows.length){box.append(el('p','ไม่มี Match ที่เชื่อมโยงได้ตามตัวกรอง'));host.append(box);return;}
 const legend=el('div');legend.className='bl-tl-legend';
 for(const [key,label] of [['completed','จบแล้ว'],['scheduled','รอแข่งขัน'],['live','Live ล่าสุด'],['other','อื่น'],['mixed','หลายสถานะ']]){const item=el('span',label);item.className='bl-tl-'+key;legend.append(item);}
 box.append(legend,el('p','รายการ '+rows.length+' · Match '+all.length+' · ไม่ยืนยันเวลา '+rows.reduce((n,r)=>n+r.unknown.total,0)+' · สถานะกระดาน '+boardStatus));
 const scroll=el('div');scroll.className='bl-tl-scroll';scroll.tabIndex=0;scroll.setAttribute('aria-label','กราฟเวลาแข่งขันรายทัวร์นาเมนต์ เลื่อนแนวนอนได้');
 const grid=el('div');grid.className='bl-tl-grid';
 const head=el('div');head.className='bl-tl-row bl-tl-head';head.append(el('strong','ประเทศ / ระดับ / รายการ'));
 const axis=el('div');axis.className='bl-tl-axis';
 for(let i=0;i<24;i++)axis.append(el('span',String(i).padStart(2,'0')));
 axis.append(el('small','24:00'));head.append(axis,el('strong','ไม่ทราบเวลา'));grid.append(head);
 const chooseHour=(event,hour)=>{$('league-match-event').value=event;$('league-match-hour').value=hour;leagueMatchPage=0;showLeagueDay();$('league-match-hour').focus();};
 for(const r of rows){
  const row=el('div');row.className='bl-tl-row';
  const label=el('div');label.className='bl-tl-label';label.append(el('small',countryName(hostCode(r.event))+' · '+navigationGroup(r.event).label));
  const name=el('button',r.event.name);name.type='button';name.onclick=()=>chooseHour(r.event.id,'');label.append(name,el('small','Match '+r.total+' · จบ '+r.completed+' · รอ '+r.scheduled+' · Live '+r.live),el('small','เริ่ม '+(r.first||'—')+' – '+(r.last||'—')));row.append(label);
  const track=el('div');track.className='bl-tl-track';
  if(r.firstMinute!==null){const range=el('div');range.className='bl-tl-range';range.style.left=(100*r.firstMinute/1440)+'%';range.style.width=(100*(r.lastMinute-r.firstMinute)/1440)+'%';range.setAttribute('aria-hidden','true');track.append(range);}
  for(let i=0;i<24;i++){
   const b=r.hours[i],h=String(i).padStart(2,'0'),cell=el('div');cell.className='bl-tl-cell';
   if(b.total){
    const statuses=['completed','scheduled','live','other'].filter(k=>b[k]>0);
    const btn=el('button',String(b.total));btn.type='button';btn.className='bl-tl-marker bl-tl-'+(statuses.length===1?statuses[0]:'mixed');
    const description=r.event.name+' · '+h+':00–'+h+':59 · Match '+b.total+' · จบ '+b.completed+' · รอ '+b.scheduled+' · Live '+b.live+' · อื่น '+b.other;
    btn.title=description;btn.setAttribute('aria-label',description);btn.setAttribute('aria-pressed',String($('league-match-event').value===r.event.id&&$('league-match-hour').value===h));btn.onclick=()=>chooseHour(r.event.id,h);cell.append(btn);
   }track.append(cell);
  }
  row.append(track);
  const unknown=el('div');unknown.className='bl-tl-unknown';
  if(r.unknown.total){const b=el('button',String(r.unknown.total));b.type='button';b.setAttribute('aria-label',r.event.name+' ไม่ยืนยันเวลา '+r.unknown.total+' Match');b.setAttribute('aria-pressed',String($('league-match-event').value===r.event.id&&$('league-match-hour').value==='unknown'));b.onclick=()=>chooseHour(r.event.id,'unknown');unknown.append(b);}else unknown.append(el('span','0'));
  row.append(unknown);grid.append(row);
 }
 scroll.append(grid);box.append(scroll,csvButton('ส่งออก Timeline รายชั่วโมง CSV','badminton-timeline-'+day+'.csv',tournamentTimelineCsv(rows,day,boardStatus)));host.append(box);
}

function showLeagueMatches(host,rows,boardStatus){
 const eventSelect=$('league-match-event'),prior=eventSelect.value;
 options(eventSelect,rows.map(r=>[r.event.id,r.event.name]),'ทุกรายการ');
 if(rows.some(r=>r.event.id===prior))eventSelect.value=prior;
 const cats=[...$('league-match-categories').querySelectorAll('input:checked')].map(x=>x.value);
 const base=leagueMatchRows(rows,{event:eventSelect.value,categories:cats,status:$('league-match-status').value,q:$('league-match-search').value});
 showTournamentTimeline(host,base,boardStatus);
 const all=timelineHourRows(base,$('league-match-hour').value);
 const size=100,pages=Math.max(1,Math.ceil(all.length/size));leagueMatchPage=Math.max(0,Math.min(leagueMatchPage,pages-1));
 const page=all.slice(leagueMatchPage*size,(leagueMatchPage+1)*size);
 const stale=all.filter(r=>r.freshness.status==='stale').length,unknown=all.filter(r=>r.freshness.status==='unknown').length;
 host.append(el('h3','Daily & Live Match Center'),el('p','พบ '+all.length+' Match · ตรวจเกิน 1 ชม. '+stale+' · ไม่ทราบเวลาตรวจ '+unknown),note('Live คือสถานะล่าสุดที่บันทึกไว้ ไม่ใช่การถ่ายทอดสด · เวลาไม่ยืนยันแสดง — · ไม่เลือกประเภทใดหมายถึงทุกประเภท'));
 if(!all.length){host.append(el('p','ไม่พบ Match ที่เชื่อมโยงได้ตามตัวกรอง'));return;}
 const t=dataTable(['เวลาไทย','ประเทศ','ระดับ','รายการ','ประเภท','รอบ','นักกีฬา A','นักกีฬา B','สถานะ','สกอร์ A:B','Game 1','Game 2','Game 3','ผู้ชนะยืนยัน','ตรวจล่าสุด','รายละเอียด'],page.map(r=>{
  const m=r.match,score=Array.isArray(m.score)&&m.score.length===2?m.score.map(v=>v??'—').join(' : '):null;
  return [r.time,countryName(hostCode(r.event)),navigationGroup(r.event).label,r.event.name,r.category==='unknown'?'ยังไม่ยืนยัน':r.category,m.round,m.a,m.b,({completed:'จบแล้ว',scheduled:'รอแข่งขัน',live:'Live'})[r.status]||m.status,score,...[0,1,2].map(i=>r.games[i]?.join(' : ')),r.winner===1?'A':r.winner===2?'B':null,m.checkedAt,null];
 }));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{
  const r=page[i],m=r.match;
  if(r.winner)tr.cells[r.winner===1?6:7].className='bl-win';
  tr.cells[8].className='bl-status-'+r.status;
  if(r.freshness.status!=='fresh')tr.cells[14].className='bl-stale';
  const b=el('button',r.event.name);b.type='button';b.onclick=()=>openEdition($('year').value,r.event);tr.cells[3].replaceChildren(b);
  tr.cells[15].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:m.date,id:m.id}));
 });
 host.append(t);
 const nav=el('div');nav.className='bl-controls';
 for(const [label,delta] of [['ก่อนหน้า',-1],['ถัดไป',1]]){
  const b=el('button',label);b.type='button';b.disabled=delta<0?leagueMatchPage===0:leagueMatchPage+1>=pages;b.onclick=()=>{leagueMatchPage+=delta;showLeagueDay();};nav.append(b);
 }
 nav.append(el('span','หน้า '+(leagueMatchPage+1)+' / '+pages),csvButton('ส่งออก Match ตามตัวกรอง CSV','badminton-daily-matches-'+$('league-day').value+'.csv',leagueMatchCsv(all)));host.append(nav);
}

function showRecoveryCenter(host,board,report,projection){
 const box=el('details');box.className='bl-recovery';box.open=true;box.append(el('summary','Automatic Data Recovery · ตรวจคิวและผลจาก Collector'));
 const queue=recoveryQueue(report);
 box.append(note('คิวนี้เป็นการจัดลำดับตรวจสอบตามข้อมูลขาด ไม่ใช่การส่งคำขอ API ใหม่ · ใช้ collector และโควตาเดิม · อันดับต้องผ่านหลักฐานตัวตนและวันประกาศก่อนแข่ง'));
 box.append(dataTable(['กลุ่มงาน','Match ที่ขาด','เซลล์ขาด','เซลล์ต้องเติมถึง 90%','Column ต่ำกว่าเป้า','ช่องทางตรวจสอบ'],queue.map(r=>[r.label,r.affected,r.missing,r.needed,r.fields.join(', '),r.route])));
 box.append(el('h4','Ranking recovery · exact sidecar'),el('p','สถานะ '+projection.status+' · ไม่พบอันดับในคลัง ไม่ได้หมายความว่านักกีฬาไม่มีอันดับจริง'),dataTable(['ฝ่าย / ผลตรวจ','จำนวน'],Object.entries(projection.reasons).sort().map(([k,v])=>[k,v])));
 const health=recoverySourceHealth(board,report.day);
 box.append(el('h4','สถานะผู้ให้ข้อมูลในกระดานวันที่เลือก'),note('Fresh ต้องเป็นการตรวจ board ของวันเดียวกันและไม่ใช่ข้อมูล retained · ตรวจภายใน 1 ชั่วโมง · ไม่ใช่การยืนยันว่าทุก Match ครบ'));
 if(health.length)box.append(dataTable(['Provider','Scope','วันที่','สถานะ','จำนวนรายงาน','ตรวจล่าสุด','อายุ (นาที)','หลักฐาน'],health.map(r=>[r.provider,r.scope,r.date,r.status,r.count,r.checkedAt,r.age,r.evidence])));else box.append(note('ไม่พบหลักฐานการตรวจผู้ให้ข้อมูลในกระดานนี้'));
 const priority=index?.sports?.badminton?.columnRecoveryPriority;
 if(priority&&Array.isArray(priority.prioritizedDates)){
  box.append(el('h4','ลำดับวันที่จาก collector ล่าสุด'),el('p','ตรวจ '+(priority.checkedAt||'ไม่ระบุ')+' · '+(priority.active?'มีการจัดลำดับใหม่':'ไม่เปลี่ยนลำดับ')+' · '+(priority.prioritizedDates.includes(report.day)?'วันที่เลือกอยู่ในลำดับตรวจ':'วันที่เลือกไม่อยู่ในรายการที่บันทึก')));
  box.append(dataTable(['วันที่','ผลค้าง','ประวัติไม่ทราบ','ล่วงหน้าไม่ยืนยัน','เซลล์ขาดถึง 90%'],priority.prioritizedDates.filter(validDay).map(d=>[d,priority.overdueResultDates?.[d]??null,priority.unknownHistoricalDates?.[d]??null,Array.isArray(priority.unverifiedUpcomingDates)?priority.unverifiedUpcomingDates.includes(d)?'ใช่':'—':null,priority.columnShortfallCells?.[d]??null])));
 }
 const comparison=recoveryComparison(board);
 box.append(el('h4','Before / After · การเปลี่ยนแปลงจาก snapshot ที่บันทึก'));
 if(!comparison)box.append(note('ไม่มีผลเปรียบเทียบที่ตรวจสอบรูปแบบได้ · ไม่ใช่ 0%'));
 else{
  box.append(el('p','แถวก่อน '+comparison.beforeRows+' · หลัง '+comparison.afterRows+' · ตัวตนตรงกัน '+comparison.matched+' · ID เพิ่ม '+comparison.added+' · ID หาย '+comparison.removed+' · ตัวตนเปลี่ยน/ไม่ครบ '+comparison.changed),note('ผลเปรียบเทียบของ collector ใช้นิยาม Column ของ collector และทั้งกระดาน ไม่ใช่ตัวกรองด้านบน · ไม่รวมอันดับ private · การเพิ่มขึ้นไม่ยืนยันสาเหตุว่าเกิดจากการเติมข้อมูล · หากก่อนหน้าเป็น 0 แถว อาจเป็นการสร้างคลังครั้งแรก'));
  const fmt=v=>v===null?'—':v.toFixed(2)+'%';
  for(const [label,rows] of [['เฉพาะ Match ที่ตัวตนตรงกัน',comparison.same],['ทั้งกระดาน (จำนวน Match อาจเปลี่ยน)',comparison.all]]){
   const t=dataTable(['Column','ก่อน','หลัง','ก่อน %','หลัง %','ผลต่างจำนวนเซลล์'],rows.map(r=>[r.key,r.beforeAvailable+'/'+r.beforeEligible,r.afterAvailable+'/'+r.afterEligible,fmt(r.beforePct),fmt(r.afterPct),r.delta>0?'+'+r.delta:r.delta]));
   [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{if(rows[i].delta)tr.cells[5].className=rows[i].delta>0?'bl-cov-pass':'bl-cov-gap';});
   box.append(el('h4',label),t);
  }
  box.append(csvButton('ส่งออก Before / After CSV','badminton-recovery-'+report.day+'.csv',recoveryCsv(report.day,comparison)));
 }
 host.append(box);
}
function showDailyCoverage(host,board,day,ids){
 const now=Date.now(),projection=projectDailyRanks(board,leagueDayRanks,day,now);if(!projection)return;
 const report=dailyColumnCoverage(projection.board,events,day,now,$('coverage-scope').value==='linked'?ids:null);if(!report)return;
 const box=el('section');box.className='bl-coverage-box';box.append(el('h3','Data Coverage Center · เป้าหมายราย Column ≥90%'));
 const metrics=el('div');metrics.className='bl-metrics';
 for(const [label,v] of [['Match ที่ตรวจ',report.matches],['Column ถึง 90%',report.pass],['ต่ำกว่าเป้าหมาย',report.gap],['ไม่มีตัวอย่าง',report.noSample],['เซลล์ผ่านรวม',report.rate===null?'—':report.rate.toFixed(2)+'%']])metrics.append(el('span',label+' '+v));
 box.append(metrics,el('p','ขอบเขต '+report.scope+' · สถานะ '+report.boardStatus+' · แถวทั้งกระดาน '+report.boardRows+' · ID ซ้ำ/ขาด '+report.duplicateOrMissing+' · วันที่ไม่ตรง '+report.wrongDate+' · ไม่เชื่อมปฏิทินในฤดูกาล '+report.unlinked+' · แถวขัดแย้ง/เสริมในขอบเขต '+report.conflicts),note('วัดเฉพาะแถวที่เก็บได้ ไม่ใช่จำนวน Match จริงทั่วโลก · เป้าหมายแยกแต่ละ Column · ผลปกติและ Game 1–2 ใช้เฉพาะ Match จบปกติ; Game 3 เฉพาะผลยืนยัน 2:1; ราคาและความสดเฉพาะรอ/Live · ไม่มีตัวอย่างแสดง — ไม่ใช่ 0% หรือผ่าน'));
 const fmt=c=>c.rate===null?'—':c.rate.toFixed(2)+'%';
 const cols=report.columns.slice().sort((a,b)=>b.need-a.need||b.missing-a.missing);
 const table=dataTable(['Column','เข้าเกณฑ์','ผ่าน','ขาด','Coverage','ต้องเติมถึง 90%','สถานะ'],cols.map(c=>[c.label,c.eligible,c.valid,c.missing,fmt(c),c.need,c.status==='pass'?'ผ่าน':c.status==='gap'?'ต่ำกว่าเป้า':'ไม่มีตัวอย่าง']));
 [...table.querySelectorAll('tbody tr')].forEach((tr,i)=>{const c=cols[i];tr.cells[4].className='bl-cov-'+c.status;const b=el('button',c.label);b.type='button';b.onclick=()=>{$('coverage-column').value=c.key;showLeagueDay();$('coverage-column').focus();};tr.cells[0].replaceChildren(b);});
 box.append(table,csvButton('ส่งออก Coverage CSV','badminton-coverage-'+day+'.csv',coverageCsv(report)));
 const key=$('coverage-column').value,kind=$('coverage-group').value;
 if(key){
  const groups=coverageGroups(report,kind,key);
  box.append(el('h4','แยกกลุ่ม · '+coverageColumns.find(c=>c[0]===key)?.[1]),dataTable(['กลุ่ม','Match','เข้าเกณฑ์','ผ่าน','ขาด','Coverage','ต้องเติม'],groups.map(g=>[kind==='tournament'?JSON.parse(g.group).filter(Boolean).join(' · '):kind==='country'?countryName(g.group):g.group,g.matches,g.eligible,g.valid,g.missing,fmt(g),g.need])));
 }
 const gaps=coverageGapRows(report,key),page=gaps.slice(0,100);
 box.append(el('h4','คิวตรวจสอบข้อมูลที่ขาด · '+gaps.length+' Match'),note('แสดงสูงสุด 100 Match เรียงจำนวน Column ขาดมากที่สุด · CSV ครบตามตัวกรอง · เป็นคิวตรวจสอบ ไม่ใช่การเรียก API เพิ่ม'));
 const t=dataTable(['รายการ','นักกีฬา A','นักกีฬา B','Provider','Column ขาด','Match'],page.map(r=>[r.event?.name||r.match.competition,r.match.a,r.match.b,r.match.provider,r.missing.join(', '),null]));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const m=page[i].match;tr.cells[5].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:m.date,id:m.id}));});
 box.append(t,csvButton('ส่งออกคิวตรวจสอบ CSV','badminton-coverage-gaps-'+day+'.csv',coverageGapCsv(report,gaps)));host.append(box);showRecoveryCenter(host,board,report,projection);
}

function showLeagueDay(){
 const host=$('league-day-content');host.replaceChildren();
 const day=$('league-day').value,year=$('year').value;
 if(!validDay(day)){host.append(note('เลือกวันที่แข่งขัน'));return;}
 if(leagueDayLoading){host.append(el('p','กำลังโหลดกระดานรายวัน…'));return;}
 if(leagueDayError){host.append(note(leagueDayError));return;}
 if(!leagueDayBoard||leagueDayBoard.date!==day){host.append(note('กดโหลด Match เพื่ออ่านกระดานของวันที่เลือก · ไม่เรียกผู้ให้บริการใหม่'));return;}
 const d=dailyLeagueDashboard(events,leagueDayBoard,day);
 if(!d){host.append(note('กระดานรายวันไม่ถูกต้อง'));return;}
 const ids=new Set(filteredCalendar().map(e=>e.id)),rows=d.rows.filter(r=>ids.has(r.event.id)).sort((a,b)=>countryName(hostCode(a.event)).localeCompare(countryName(hostCode(b.event)))||navigationGroup(a.event).order-navigationGroup(b.event).order||a.event.name.localeCompare(b.event.name));
 const totals=dailyCountryTotals(rows),sum=k=>rows.reduce((n,r)=>n+r[k],0),metrics=el('div');metrics.className='bl-metrics';
 for(const [label,v] of [['รายการในช่วงวัน',rows.length],['Match ที่เชื่อมได้',sum('total')],['จบตามสถานะ',sum('completed')],['ผลปกติยืนยันได้',sum('verified')],['รอแข่งขัน',sum('scheduled')],['Live',sum('live')],['สถานะอื่น',sum('other')]])metrics.append(el('span',label+' '+v));
 host.append(metrics,el('p','วันที่ '+day+' · ฤดูกาล '+year+' · สถานะกระดาน '+d.status+' · แถวทั้งกระดาน '+d.boardRows+' · ไม่เชื่อมกับรายการในฤดูกาล '+d.unlinked+' · ID ซ้ำ/ขาด '+d.duplicatesOrMissing),note('จำนวนจาก Match ที่มีหลักฐานเชื่อมกับปฏิทินเท่านั้น · 0 = ไม่พบ Match ที่เชื่อมได้ ไม่ใช่ไม่มีการแข่งขัน · ไม่ใช่เปอร์เซ็นต์ความครอบคลุมจริง'));
 if(d.status!=='ok')host.append(note('กระดานไม่อยู่ในสถานะ OK: อาจมีข้อมูลขาดหาย'));
 if(!rows.length)host.append(note('ไม่พบรายการที่มีช่วงวันตรงกับวันที่และตัวกรองในฤดูกาลที่เลือก'));
 const heads=['รายการ','Match','จบ','ผลยืนยัน','รอ','Live','อื่น','เวลาแรก','เวลาสุดท้าย'];
 const vals=r=>[r.total,r.completed,r.verified,r.scheduled,r.live,r.other,r.first,r.last];
 const ct=dataTable(['ประเทศ',...heads],totals.map(r=>[countryName(r.code),r.events,...vals(r)]));
 [...ct.querySelectorAll('tbody tr')].forEach((tr,i)=>{const b=el('button',tr.cells[0].textContent);b.type='button';b.onclick=()=>{$('country').value=totals[i].code;$('country').dispatchEvent(new Event('change'));};tr.cells[0].replaceChildren(b);});
 host.append(el('h3','สรุปตามประเทศ'),ct);
 const et=dataTable(['ประเทศ','ระดับ','ทัวร์นาเมนต์',...heads.slice(1)],rows.map(r=>[countryName(hostCode(r.event)),navigationGroup(r.event).label,r.event.name,...vals(r)]));
 [...et.querySelectorAll('tbody tr')].forEach((tr,i)=>{const b=el('button',rows[i].event.name);b.type='button';b.onclick=()=>openEdition(year,rows[i].event);tr.cells[2].replaceChildren(b);});
 host.append(el('h3','รายละเอียดรายลีก / ทัวร์นาเมนต์'),et,anchor('เปิดกระดานรายวันทั้งหมด','sports.html',{sport:'badminton',date:day}));
 if(rows.length)host.append(csvButton('ส่งออกสรุปรายลีก CSV','badminton-league-day-'+day+'.csv',dailyLeagueCsv(rows,day,year,d.status)));
 if($('coverage-enabled').checked)showDailyCoverage(host,leagueDayBoard,day,ids);
 showLeagueMatches(host,rows,d.status);
}
function resetLeagueDay(){
 ++leagueDayEpoch;leagueDayBoard=null;leagueDayRanks=null;leagueDayError='';leagueDayLoading=false;leagueMatchPage=0;$('league-match-hour').value='';$('league-day-load').disabled=false;
}
async function loadLeagueDay(){
 resetLeagueDay();const day=$('league-day').value,n=leagueDayEpoch;
 if(!validDay(day)){showLeagueDay();return;}
 if(!index||!Object.hasOwn(index?.sports?.badminton?.dates||{},day)){leagueDayError='ไม่มีวันที่นี้ในดัชนีที่โหลดได้ · ยังไม่ทราบจำนวน Match';showLeagueDay();return;}
 leagueDayLoading=true;$('league-day-load').disabled=true;showLeagueDay();
 try{
  const board=await get('sports-daily/badminton/'+day+'.json.gz');
  if(n!==leagueDayEpoch)return;
  if(board?.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))throw Error('รูปแบบกระดานไม่ถูกต้อง');
  leagueDayBoard=board;
  // Optional exact rank projection is an existing static archive, not a provider request.
  try{const ranks=await get('sports-detail/badminton/ranks/'+day+'.json.gz');if(n===leagueDayEpoch)leagueDayRanks=ranks;}catch{}
 }catch(e){if(n===leagueDayEpoch)leagueDayError='โหลดกระดานไม่สำเร็จ: '+e.message;}
 finally{if(n===leagueDayEpoch){leagueDayLoading=false;$('league-day-load').disabled=false;showLeagueDay();}}
}

function showBackfill(host,candidates,dates){
 if(!index){host.append(note('ยังไม่มีดัชนีรายวัน'));return;}
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
 const part=k=>parts.find(p=>p.type===k)?.value,day=part('year')+'-'+part('month')+'-'+part('day');
 const q=backfillQueue(candidates,dates,day);if(!q){host.append(note('ไม่สามารถคำนวณช่วงย้อนหลัง'));return;}
 host.append(el('h3','Historical Backfill Queue · ก่อน '+day),el('p','วันสะสมตามรายการ '+q.expected+' · ในดัชนี '+q.indexed+' · OK '+q.ok+' · Partial '+q.partial+' · สถานะอื่น '+q.other+' · ยังไม่มีดัชนี '+(q.expected-q.indexed)),el('p','เป้าหมาย 90% เฉพาะวันในดัชนี: '+q.targetDays+' · ต้องเพิ่มอีก '+q.additionalIndexed+' วันสะสมตามรายการ'),note('คิวเป็นแผนตรวจสอบ ไม่ใช่คำสั่งเรียก API · ตัดวันนี้และอนาคตออก · วันเดียวกันอาจมีหลายรายการ จึงแยกวันสะสมตามรายการกับวันไม่ซ้ำ'));
 const et=dataTable(['ปี','รายการ','วันย้อนหลัง','ไม่มีดัชนี','Partial','สถานะอื่น','OK'],q.events.map(x=>[x.year,x.event.name,x.days,x.missing,x.partial,x.other,x.ok]));
 [...et.querySelectorAll('tbody tr')].forEach((tr,i)=>{const x=q.events[i],b=el('button',x.event.name);b.type='button';b.onclick=()=>openEdition(x.year,x.event);tr.cells[1].replaceChildren(b);});host.append(et);
 const dt=dataTable(['วันที่','สถานะ','จำนวนรายการที่เกี่ยวข้อง','Match ทั้งกระดาน (ไม่ใช่รายรายการ)','รายการ'],q.dates.map(d=>[d.date,d.status,d.events.length,d.boardRows,d.events.map(x=>x.event.name).join(' / ')]));
 [...dt.querySelectorAll('tbody tr')].forEach((tr,i)=>{const d=q.dates[i];tr.cells[0].replaceChildren(anchor(d.date,'sports.html',{sport:'badminton',date:d.date}));});
 host.append(el('h3','คิววันที่ไม่ซ้ำ '+q.dates.length+' วัน'),dt);
 if(q.dates.length)host.append(csvButton('ส่งออกคิว Backfill (CSV)','badminton-backfill-queue.csv',gapCsv(q)));
}
function showEventArchive(host){
 host.append(note('คลังประวัติแยกจากกระดานรายวัน · ใช้เฉพาะ ID รายการและหลักฐานช่วงวันที่ตรงกัน · ไม่รวม Match สองคลังโดยเดาชื่อ'));
 const out=el('div'),b=el('button','โหลด Match ย้อนหลังจากคลัง'),current=epoch,event=selected,disc=$('discipline').value;b.type='button';
 const display=async()=>{b.disabled=true;out.replaceChildren(el('p','กำลังโหลดคลัง…'));const h=await loadHistory();if(current!==epoch||view!=='archive-matches'||!out.isConnected)return;b.disabled=false;out.replaceChildren();if(!h){out.append(note('โหลดคลังไม่สำเร็จ: '+historyError));return;}
  const rows=selectMatches(archiveEventRows(h,event),'draw',disc),completed=rows.filter(validFinal),daily=new Set(matchData?.rows.map(m=>m.id)||[]),only=matchData?rows.filter(m=>!daily.has(m.id)).length:null;
  out.append(el('p','Match ในคลัง '+rows.length+' · ผลผ่านเงื่อนไข '+completed.length+' · วันพบ Match '+new Set(rows.map(m=>m.date)).size+' · ID ไม่พบในกระดานรายวันที่โหลด '+(only??'—')),el('small','ID ต่างกันอาจเป็น alias ของ Match เดียวกัน ไม่สรุปว่าเป็น Match ใหม่'));
  if(rows.length){exportMatches(out,rows);out.append(table(rows));}else out.append(note('ยังไม่มี Match ในคลังที่เชื่อมหลักฐานได้'));
 };b.onclick=display;host.append(b,out);if(historyData)display();
}


function bangkokDay(){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
 const part=k=>parts.find(p=>p.type===k)?.value;return part('year')+'-'+part('month')+'-'+part('day');
}
function showMonthlyCoverage(host,candidates,dates){
 if(!index){host.append(note('ยังไม่มีดัชนีรายวัน'));return;}
 const rows=monthlyCoverage(candidates,dates,bangkokDay());
 if(!rows?.length){host.append(note('ไม่พบช่วงวันย้อนหลังตามตัวกรอง'));return;}
 host.append(el('h3','Monthly Historical Coverage'),note('นับเฉพาะวันก่อนวันนี้ตามเวลาไทย · แบ่งรายการข้ามเดือนตามวันจริง · วันซ้อนกันนับแยกในวันสะสม แต่ไม่นับซ้ำในวันไม่ซ้ำ · 90% เป็นเป้าหมายวันในดัชนี ไม่ใช่ Match จริง'));
 const t=dataTable(['เดือน','รายการคาบเกี่ยว','วันไม่ซ้ำ','วันไม่ซ้ำในดัชนี','วันสะสม','วันในดัชนี','OK','Partial','อื่น','ขาด','% ดัชนี','เพิ่มถึง 90%'],rows.map(r=>[r.month,r.events,r.uniqueDays,r.uniqueIndexed,r.expected,r.indexed,r.ok,r.partial,r.other,r.missing,r.pct.toFixed(2)+'%',r.additional]));
 const detail=el('div');[...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{
  const r=rows[i],b=el('button',r.month);b.type='button';b.onclick=()=>{
   detail.replaceChildren(el('h3','คิวตรวจสอบ '+r.month));
   const [y,m]=r.month.split('-'),bounds=monthBounds(y,Number(m));
   const clipped=candidates.filter(x=>range(x.event)&&x.event.from<=bounds.to&&x.event.to>=bounds.from).map(x=>({...x,event:{...x.event,from:x.event.from<bounds.from?bounds.from:x.event.from,to:x.event.to>bounds.to?bounds.to:x.event.to}}));
   const q=backfillQueue(clipped,dates,bangkokDay());
   detail.append(dataTable(['วันที่','สถานะ','รายการ','Match ทั้งกระดาน'],q.dates.map(d=>[d.date,d.status,d.events.map(x=>x.event.name).join(' / '),d.boardRows])));
   if(q.dates.length)detail.append(csvButton('ส่งออกคิวเดือนนี้ (CSV)','badminton-backfill-'+r.month+'.csv',gapCsv(q)));else detail.append(note('ไม่พบวันขาดหรือ Partial ตามดัชนี'));
  };tr.cells[0].replaceChildren(b);
  const bar=el('span');bar.className='bl-coverage-meter';const fill=el('span');fill.style.width=Math.min(100,r.pct)+'%';bar.append(fill);tr.cells[10].append(bar);
 });
 host.append(t,csvButton('ส่งออกสรุปรายเดือน (CSV)','badminton-monthly-coverage.csv',researchCsv(['month','events','unique_days','unique_indexed','event_days','indexed','ok','partial','other','missing','index_pct','additional_to_90'],rows.map(r=>[r.month,r.events,r.uniqueDays,r.uniqueIndexed,r.expected,r.indexed,r.ok,r.partial,r.other,r.missing,r.pct.toFixed(2),r.additional]))),detail);
}
let inventoryPage=0,inventoryCache=null,inventoryHistory=null;
const masterStorageKey='rallybook.badminton.master-priority.v1';
let masterPriorities={version:1,entries:[]},masterWarning='',masterCache=null,masterCalendar=null,masterIndex=null,masterPage=0,masterMapCache=null,masterMapHistory=null;
try{const raw=root.localStorage.getItem(masterStorageKey);if(raw){const p=validateMasterPriorities(JSON.parse(raw));if(p)masterPriorities=p;else masterWarning='การตั้งค่า Priority เดิมไม่ถูกต้อง';}}catch{masterWarning='อ่านการตั้งค่า Priority ไม่ได้';}
function masterNotice(message){$('master-status').textContent=message+(masterWarning?' · '+masterWarning:'');}
function masterSave(next){
 const p=validateMasterPriorities(next);if(!p){masterNotice('ข้อมูลไม่ถูกต้องหรือเกิน 2,000 รายการ · ไม่บันทึก');return false;}
 masterPriorities=p;masterWarning='';try{root.localStorage.setItem(masterStorageKey,JSON.stringify(p));}catch{masterWarning='บันทึกในเครื่องไม่ได้ · ใช้เฉพาะ session นี้';}
 return true;
}
let perfCache=null,perfCalendar=null,perfHistory=null,perfPage=0;
function performanceChart(host,groups,key){
 const chart=el('div');chart.className='bl-perf-chart';
 const values=groups.map(g=>key==='coverage'?g.coverage:key==='verified'?g.verified:g.observed),max=key==='coverage'?100:Math.max(1,...values);
 for(let i=0;i<groups.length;i++){
  const g=groups[i],v=values[i],row=el('div');row.className='bl-perf-row';const label=el('span',g.label);label.title=g.label;
  const track=el('div');track.className='bl-perf-track';
  if(key==='coverage'){const target=el('i');target.className='bl-perf-target';target.title='90%';track.append(target);}
  if(v!==null){const bar=el('div');bar.className='bl-perf-bar'+(key==='coverage'&&v<90?' bl-perf-low':'');bar.style.width=(100*v/max)+'%';track.append(bar);}
  const value=el('strong',v===null?'—':key==='coverage'?v.toFixed(2)+'%':String(v));row.append(label,track,value);chart.append(row);
 }
 host.append(chart);
}
function showLeaguePerformance(){
 if(!$('perf-panel').open)return;
 const host=$('perf-content');host.replaceChildren();
 if(!calendar){host.append(note('ยังไม่ได้โหลดปฏิทิน'));return;}
 if(!historyData){
  const b=el('button',historyPromise?'กำลังโหลดคลัง…':'โหลดคลัง Match เพื่อวิเคราะห์');b.type='button';b.disabled=!!historyPromise;
  host.append(note('ใช้คลังประวัติที่มีอยู่ ไม่เรียก Provider เพิ่ม · หลังรีเฟรชปฏิทินต้องโหลดคลังใหม่เพื่อไม่ใช้ข้อมูลเก่า'));
  if(historyError)host.append(note(historyError));
  if(historyPromise)historyPromise.then(()=>{if(b.isConnected)showLeaguePerformance();});
  b.onclick=async()=>{b.disabled=true;await loadHistory();if(b.isConnected)showLeaguePerformance();};host.append(b);return;
 }
 if(perfCalendar!==calendar||perfHistory!==historyData||!perfCache){
  const master=tournamentMaster(calendar);perfCache=performanceIndex(master,historyData);perfCalendar=calendar;perfHistory=historyData;perfPage=0;
  options($('perf-year'),master.seasons.map(s=>[s.year,s.year]),'ทุกฤดูกาล');
  options($('perf-country'),masterDimension(master,'country').filter(g=>g.editions).map(g=>[g.key,g.label+' ('+g.key+')']),'ทุกประเทศ');
  options($('perf-tier'),[...new Set(master.rows.map(r=>r.tier))].sort().map(t=>[t,t]),'ทุกระดับ');
  options($('perf-series'),masterDimension(master,'series').filter(g=>g.key&&g.editions).map(g=>[g.key,g.label+' ['+g.key+']']),'ทุก Series');
  options($('perf-edition'),master.rows.filter(r=>r.openable).map(r=>[r.key,r.year+' · '+r.event.name+' ['+r.event.id+']']),'ทุก Edition');
 }
 const mode=$('perf-group').value,f={year:$('perf-year').value,country:$('perf-country').value,tier:$('perf-tier').value,series:$('perf-series').value,edition:$('perf-edition').value,category:$('perf-category').value,from:$('perf-from').value,to:$('perf-to').value},rows=performanceFilter(perfCache,f);
 if(!rows){host.append(note('ช่วงวันที่ไม่ถูกต้อง'));return;}
 const s=performanceSummary(rows),groups=performanceGroups(rows,mode),fmt=v=>v===null?'—':v.toFixed(2)+'%';
 const metrics=el('div');metrics.className='bl-metrics';
 for(const [label,v] of [['Match ที่พบ',s.observed],['จบ',s.completed],['ผลยืนยัน',s.verified],['รอ/Live',s.scheduled+s.live],['Edition ที่พบ',s.editions],['วันมี Match',s.days],['ID นักกีฬา/คู่ แยก Provider',s.participants],['2:0',s.straight],['2:1',s.decider],['Historical coverage',fmt(s.coverage)]])metrics.append(el('span',label+' '+v));
 host.append(metrics,note('ทั้งคลัง '+perfCache.raw+' แถว · เชื่อมปฏิทินผ่าน '+perfCache.entries.length+' · ไม่เชื่อม '+perfCache.unlinked+' · กันออก '+perfCache.excluded+' · สถิติเฉพาะ Match ที่พบและผ่านเงื่อนไข ไม่ใช่จำนวนจริงทั่วโลก · ช่วงไม่มีแถวไม่แสดงเป็น 0 Match · สถานะรอ/Live เป็นสถานะที่เก็บในคลัง ไม่ใช่ Live ปัจจุบัน'));
 if(!rows.length){host.append(note('ไม่มีตัวอย่างที่ผ่านเงื่อนไขตามตัวกรองนี้'));return;}
 const maxPage=Math.max(0,Math.ceil(groups.length/50)-1);perfPage=Math.min(perfPage,maxPage);const page=groups.slice(perfPage*50,perfPage*50+50);
 host.append(el('h3','กราฟ '+$('perf-metric').selectedOptions[0].textContent),note('แสดงสูงสุด 24 กลุ่มจากหน้าตารางปัจจุบัน · เส้นประ 90% ใช้เฉพาะกราฟ Coverage'));
 performanceChart(host,page.slice(0,24),$('perf-metric').value);
 const table=dataTable(['กลุ่ม','Match','จบ','ยืนยัน','รอ','Live','อื่น','2:0','2:1','Game 1','Game 2','Game 3','คะแนนรวมเฉลี่ย/เกม','ID นักกีฬา/คู่','Edition','วัน','Coverage','Column ผ่าน/ขาด/ไม่มีตัวอย่าง'],page.map(g=>[g.label,g.observed,g.completed,g.verified,g.scheduled,g.live,g.other,g.straight,g.decider,g.game1,g.game2,g.game3,g.avgGamePoints?.toFixed(2),g.participants,g.editions,g.days,fmt(g.coverage),g.pass+'/'+g.gap+'/'+g.noSample]));
 [...table.querySelectorAll('tbody tr')].forEach((tr,i)=>{const g=page[i];if(g.coverage!==null)tr.cells[16].className=g.coverage>=90?'bl-cov-pass':'bl-cov-gap';});
 const pager=el('div');pager.className='bl-controls';
 for(const [label,delta] of [['ก่อนหน้า',-1],['ถัดไป',1]]){const b=el('button',label);b.type='button';b.disabled=perfPage+delta<0||perfPage+delta>maxPage;b.onclick=()=>{perfPage+=delta;showLeaguePerformance();};pager.append(b);}pager.append(el('span','หน้า '+(perfPage+1)+' / '+(maxPage+1)+' · '+groups.length+' กลุ่ม'));
 host.append(table,pager,csvButton('Export Performance CSV','badminton-league-performance.csv',performanceCsv(groups,mode)),csvButton('Export Coverage รายกลุ่ม/Column CSV','badminton-league-performance-coverage.csv',performanceCoverageCsv(groups,mode)));
 host.append(el('h3','เปรียบเทียบฤดูกาลตามตัวกรอง'),dataTable(['ฤดูกาล','Match','ผลยืนยัน','2:0','2:1','Game 3','Coverage'],performanceGroups(rows,'season').map(g=>[g.key,g.observed,g.verified,g.straight,g.decider,g.game3,fmt(g.coverage)])));
 host.append(el('h3','Coverage ราย Column · ขอบเขตประวัติ'),note('13 ตัวชี้วัดที่เหมาะกับคลังประวัติ ไม่รวมราคา อันดับ หรือความสด 1 ชั่วโมง · Game 3 ใช้เมื่อผลปกติยืนยัน 2:1 · คะแนนเกมและผู้ชนะต้องผ่านการตรวจตัวตน · ค่าเฉลี่ยรวมไม่แทนการผ่าน 90% ทุก Column'));
 const cov=dataTable(['Column','เข้าเกณฑ์','ผ่าน','Coverage','ต้องเติมถึง 90%'],s.columns.map(c=>[c.label,c.eligible,c.valid,fmt(c.rate),c.need]));
 [...cov.querySelectorAll('tbody tr')].forEach((tr,i)=>{const c=s.columns[i];if(c.rate!==null)tr.cells[3].className=c.rate>=90?'bl-cov-pass':'bl-cov-gap';});host.append(cov);
 const stats=participantStats(rows.map(r=>r.match));
 host.append(el('h3','นักกีฬา / คู่แข่งขัน · 50 อันดับตามจำนวนชนะที่พบ'),note('แยก Provider และประเภท · ไม่ใช่อันดับ BWF · ไม่แยกคู่เป็นรายบุคคล'),dataTable(['ชื่อ','ประเภท','Provider','แข่ง','ชนะ','แพ้','Win %'],stats.rows.slice(0,50).map(p=>[p.name,p.discipline,p.provider,p.played,p.wins,p.losses,p.winRate.toFixed(2)+'%'])),csvButton('Export Participant CSV','badminton-league-participants.csv',researchCsv(['name','category','provider','id','played','wins','losses','win_pct'],stats.rows.map(p=>[p.name,p.discipline,p.provider,p.id,p.played,p.wins,p.losses,p.winRate.toFixed(2)]))));
}
function bindLeaguePerformance(){
 $('perf-panel').addEventListener('toggle',()=>{if($('perf-panel').open)showLeaguePerformance();});
 for(const k of ['perf-year','perf-country','perf-tier','perf-series','perf-edition','perf-category','perf-from','perf-to','perf-group','perf-metric'])$(k).onchange=()=>{perfPage=0;showLeaguePerformance();};
}
function showTournamentMaster(){
 if(!$('master-panel').open)return;
 const host=$('master-content');host.replaceChildren();if(!calendar){host.append(note('ยังไม่ได้โหลดปฏิทิน'));return;}
 if(masterCalendar!==calendar||masterIndex!==index||!masterCache){
  masterCalendar=calendar;masterIndex=index;masterCache=tournamentMaster(calendar,index?.sports?.badminton?.dates||{});masterMapCache=null;masterPage=0;
  options($('master-year'),masterCache.seasons.map(s=>[s.year,s.year]),'ทุกฤดูกาล');
  options($('master-country'),masterDimension(masterCache,'country').map(g=>[g.key,g.label+' ('+g.key+')']),'ทุกประเทศ');
  options($('master-tier'),[...new Set(masterCache.rows.map(r=>r.tier))].sort().map(t=>[t,t]),'ทุกระดับ BWF');
  options($('master-issue'),[['any','มีประเด็นตรวจสอบ'],...[...new Set(masterCache.rows.flatMap(r=>r.issues))].sort().map(x=>[x,x])],'ทั้งหมด');
 }
 const m=masterCache,rows=masterFilter(m,{year:$('master-year').value,country:$('master-country').value,tier:$('master-tier').value,priority:$('master-priority').value,issue:$('master-issue').value,q:$('master-search').value},masterPriorities);
 const metrics=el('div');metrics.className='bl-metrics';
 for(const [k,v] of [['แถวปฏิทินดิบ',m.rawRows],['Edition ID/ฤดูกาล',m.rows.length],['แถวผิดรูปแบบ',m.invalid],['รายการตามตัวกรอง',rows.length],['ต้องตรวจสอบ',rows.filter(r=>r.issues.length).length],['Priority A',rows.filter(r=>r.priority==='A').length]])metrics.append(el('span',k+' '+v));
 host.append(metrics,note('ทะเบียนจากข้อมูลที่โหลดเท่านั้น · แถว ID ซ้ำรวมเป็นกลุ่มตรวจสอบ ไม่เลือกข้อมูลใดเป็นหลักฐานยืนยัน · 7 ข้อ Metadata เป็นการตรวจทะเบียน ไม่ใช่ Coverage Match 90% · จำนวนวันในดัชนีไม่ยืนยันว่ามี Match ของรายการนั้น'));
 const dimension=$('master-dimension').value,groups=masterDimension(m,dimension);
 host.append(el('h3','Master registry · ทั้งคลัง'),dataTable(['ID / รหัส','ชื่อ','Edition','Edition มีประเด็น','แถวทะเบียน','สถานะ'],groups.map(g=>[g.key,g.label,g.editions,g.review,g.records,g.status])));
 host.append(el('p','Country master: ID ซ้ำ '+m.countryMaster.duplicates+' · แถวผิดรูปแบบ '+m.countryMaster.invalid+' | Series master: ID ซ้ำ '+m.seriesMaster.duplicates+' · แถวผิดรูปแบบ '+m.seriesMaster.invalid));
 const maxPage=Math.max(0,Math.ceil(rows.length/50)-1);masterPage=Math.min(masterPage,maxPage);const page=rows.slice(masterPage*50,masterPage*50+50);
 const table=dataTable(['ปี','ID','ชื่อรายการ','ประเทศ','Series ID','ระดับ / BWF','วันเริ่ม – สิ้นสุด','สถานะ','วันในดัชนี','Metadata','ประเด็น','Priority / หมายเหตุ','เปิด'],page.map(r=>[r.year,r.event.id,r.event.name,r.country,r.seriesId,r.level+' / '+r.tier,(r.event.from||'—')+' – '+(r.event.to||'—'),r.event.status,r.indexedDays,r.metadataPassed+'/'+r.metadataTotal,r.issues.join(', '),null,null]));
 [...table.querySelectorAll('tbody tr')].forEach((tr,i)=>{
  const r=page[i];if(r.issues.length)tr.cells[10].className='bl-master-review';
  const p=el('select');p.setAttribute('aria-label','Priority '+r.event.name);options(p,[['A','A'],['B','B'],['C','C']],'ไม่กำหนด');p.value=r.priority;
  const n=el('input');n.maxLength=250;n.value=r.reviewNote;n.placeholder='หมายเหตุ';n.setAttribute('aria-label','หมายเหตุ '+r.event.name);
  const b=el('button','บันทึก');b.type='button';b.onclick=()=>{const entries=masterPriorities.entries.filter(x=>masterKey(x.year,x.id)!==r.key);if(!p.value&&n.value.trim()){masterNotice('เลือก Priority ก่อนบันทึกหมายเหตุ');return;}if(p.value)entries.push({year:r.year,id:r.event.id,priority:p.value,note:n.value.trim()});if(masterSave({version:1,entries})){masterNotice('บันทึก Priority เฉพาะเครื่องแล้ว');showTournamentMaster();}};
  tr.cells[11].append(p,n,b);
  if(r.openable){const open=el('button','เปิด');open.type='button';open.onclick=()=>openEdition(r.year,r.event);tr.cells[12].append(open);}else tr.cells[12].textContent='ตรวจ ID ก่อน';
 });
 const pager=el('div');pager.className='bl-controls';for(const [label,delta] of [['ก่อนหน้า',-1],['ถัดไป',1]]){const b=el('button',label);b.type='button';b.disabled=masterPage+delta<0||masterPage+delta>maxPage;b.onclick=()=>{masterPage+=delta;showTournamentMaster();};pager.append(b);}pager.append(el('span','หน้า '+(masterPage+1)+' / '+(maxPage+1)+' · '+rows.length+' รายการ'));
 host.append(el('h3','Tournament Master · Edition'),table,pager,csvButton('Export Tournament Master CSV','badminton-tournament-master.csv',masterCsv(rows)));
 host.append(el('h3','Provider mapping evidence · คลัง Match'),note('แสดงเฉพาะการเชื่อมปฏิทินที่ผ่านเงื่อนไขเดิมและ ID ไม่ซ้ำ · ชื่อจาก Provider เป็นหลักฐานที่พบ ไม่ใช่การสร้าง ID mapping ใหม่หรืออนุมัติชื่อคล้ายกัน'));
 if(!historyData){const b=el('button',historyPromise?'กำลังโหลดคลัง…':'โหลดหลักฐานจากคลัง Match');b.type='button';b.disabled=!!historyPromise;if(historyError)host.append(note(historyError));if(historyPromise)historyPromise.then(()=>{if(b.isConnected)showTournamentMaster();});b.onclick=async()=>{b.disabled=true;await loadHistory();if(b.isConnected)showTournamentMaster();};host.append(b);return;}
 if(masterMapHistory!==historyData||!masterMapCache){masterMapHistory=historyData;masterMapCache=masterMappings(m,historyData);}
 const a=masterMapCache,keys=new Set(rows.map(r=>r.key)),links=a.groups.filter(g=>keys.has(g.editionKey));
 host.append(el('p','ทั้งคลัง: Match เชื่อม '+a.linkedRows+' · ไม่เชื่อม '+a.unlinked+' · กันออก '+a.excluded+' · กลุ่มตามตัวกรอง '+links.length+' (แสดง 100 กลุ่มแรก)'),dataTable(['ปี','Calendar ID','Provider','ชื่อจาก Provider','Match เชื่อม','วันแรก','วันล่าสุด'],links.slice(0,100).map(g=>[g.year,g.eventId,g.provider,g.title,g.rows,g.first,g.last])),csvButton('Export Mapping Evidence CSV','badminton-master-mapping-evidence.csv',masterMappingCsv(links)));
}
function bindTournamentMaster(){
 $('master-panel').addEventListener('toggle',()=>{if($('master-panel').open){masterNotice('Priority เป็นการจัดกลุ่มส่วนตัว ไม่เปลี่ยน Collector');showTournamentMaster();}});
 for(const k of ['master-year','master-country','master-tier','master-priority','master-issue','master-dimension'])$(k).onchange=()=>{masterPage=0;showTournamentMaster();};
 $('master-search').oninput=()=>{masterPage=0;showTournamentMaster();};
}
function showInventory(){
 const host=$('inventory-content');host.replaceChildren();
 host.append(note('ทะเบียนชื่อการแข่งขันจากคลัง Match แยกปีวันที่แข่งขัน / ป้ายประเทศต้นทาง / ผู้ให้บริการ / ชื่อเต็ม · ไม่ใช่ทะเบียนลีกทางการ ไม่ยืนยันประเทศเจ้าภาพหรือฤดูกาลจากป้ายนี้ · ยังไม่จัดประเภทลีกภายในประเทศจนมีหลักฐาน'));
 if(!historyData){
  const b=el('button',historyPromise?'กำลังโหลดคลัง…':'โหลดทะเบียนจากคลัง Match');b.type='button';b.disabled=!!historyPromise;
  if(historyError)host.append(note('โหลดคลังไม่สำเร็จ: '+historyError));
  if(historyPromise)historyPromise.then(()=>{if(b.isConnected&&$('inventory-panel').open)showInventory();});
  b.onclick=async()=>{b.disabled=true;await loadHistory();if(b.isConnected&&$('inventory-panel').open)showInventory();};host.append(b);return;
 }
 if(inventoryHistory!==historyData||!inventoryCache){
  inventoryHistory=historyData;inventoryCache=competitionInventory(historyData,calendar);inventoryPage=0;
  for(const [k,field] of [['inventory-year','year'],['inventory-country','country'],['inventory-provider','provider']]){
   const s=$(k),old=s.value,values=[...new Set(inventoryCache.groups.map(g=>g[field]))].sort();if(field==='year')values.reverse();options(s,values.map(v=>[v,v]),'ทั้งหมด');if(values.includes(old))s.value=old;
  }
 }
 const data=inventoryCache,groups=inventoryFilter(data.groups,{year:$('inventory-year').value,country:$('inventory-country').value,provider:$('inventory-provider').value,q:$('inventory-search').value,unlinked:$('inventory-unlinked').checked});
 host.append(el('p','ทั้งคลัง: '+data.groups.length+' กลุ่มชื่อ · '+data.used+' Match ID ผ่านเงื่อนไขทะเบียน · '+data.excluded+' แถวถูกกันออก · '+data.unlinked+' Match ยังไม่เชื่อมปฏิทิน'),el('p','ตามตัวกรอง '+groups.length+' กลุ่ม · '+groups.reduce((n,g)=>n+g.rows.length,0)+' Match'));
 if(!groups.length){host.append(note('ไม่พบรายการตามตัวกรอง'));return;}
 const size=50,max=Math.ceil(groups.length/size)-1;inventoryPage=Math.max(0,Math.min(max,inventoryPage));
 const visible=groups.slice(inventoryPage*size,(inventoryPage+1)*size),detail=el('div');
 const t=dataTable(['ปี Match','ป้ายประเทศ','ผู้ให้บริการ','ชื่อการแข่งขัน','วันแรก','วันล่าสุด','Match','จบ','ผลผ่านเงื่อนไข','รอ / Live','เชื่อมปฏิทิน','ยังไม่เชื่อม'],visible.map(g=>[g.year,g.country,g.provider,g.title,g.first,g.last,g.rows.length,g.completed,g.verified,g.upcoming,g.linked,g.rows.length-g.linked]));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{
  const g=visible[i],b=el('button',g.title);b.type='button';b.onclick=()=>{
   detail.replaceChildren(el('h3',g.title),el('p',g.year+' · '+g.country+' · '+g.provider+' · '+g.categories.join(' / ')),note('วันแรก/ล่าสุดคือวันที่พบ Match ในคลัง ไม่ใช่วันเปิด/ปิดฤดูกาลทางการ'));
   const disc=el('select'),mode=el('select'),out=el('div');options(disc,g.categories.map(v=>[v,v]),'ทุกประเภท');options(mode,[['draw','ทั้งหมด'],['results','ผลการแข่งขัน'],['fixtures','รอ / Live']]);const renderRows=()=>{
    const rows=selectMatches(g.rows,mode.value,disc.value==='unknown'?'':disc.value).filter(m=>disc.value!=='unknown'||category(m)==='unknown');
    out.replaceChildren(el('p','พบ '+rows.length+' Match · แสดงสูงสุด 100 แถวล่าสุด'),table([...rows].reverse().slice(0,100)));
    if(rows.length)out.append(csvButton('ส่งออก Match ทั้งหมดตามตัวกรอง (CSV)','badminton-native-matches.csv',nativeMatchCsv(g,rows)));
   };disc.onchange=mode.onchange=renderRows;detail.append(disc,mode,out);renderRows();detail.scrollIntoView({block:'nearest'});
  };tr.cells[3].replaceChildren(b);
 });
 const controls=el('div');controls.className='bl-controls';const prev=el('button','ก่อนหน้า'),next=el('button','ถัดไป');prev.type=next.type='button';prev.disabled=inventoryPage===0;next.disabled=inventoryPage===max;prev.onclick=()=>{inventoryPage--;showInventory();};next.onclick=()=>{inventoryPage++;showInventory();};
 controls.append(prev,el('span','หน้า '+(inventoryPage+1)+' / '+(max+1)),next,csvButton('ส่งออกทะเบียนตามตัวกรอง (CSV)','badminton-native-competition-inventory.csv',inventoryCsv(groups)));
 host.append(controls,t,detail);
}
function showHistoryCenter(){
 const host=$('history-content');host.replaceChildren();if(!calendar)return;
 const year=$('history-year').value,disc=$('history-discipline').value,query=norm($('history-search').value),country=$('history-country').value,mode=$('history-mode').value;
 $('history-tier').disabled=['coverage','backfill','monthly'].includes(mode);$('history-discipline').disabled=['coverage','backfill','monthly'].includes(mode);$('history-observed').disabled=mode!=='finals';
 const filter=x=>(!country||hostCode(x.event)===country)&&(!query||norm(x.event.name+' '+(x.event.series||'')).includes(query));
 const candidates=Object.keys(calendar.seasons||{}).filter(y=>!year||y===year).flatMap(y=>editions(calendar,y).map(event=>({year:y,event}))).filter(filter);
 const dates=index?.sports?.badminton?.dates||{};
 host.append(note('คลังนี้แยกประเทศเจ้าภาพออกจากสัญชาตินักกีฬา · ผลรอบชิงที่พบไม่ใช่ทะเบียนแชมป์ทางการ · วันในดัชนีไม่ใช่เปอร์เซ็นต์ Match ครบถ้วน'));
 if(mode==='monthly'){showMonthlyCoverage(host,candidates,dates);return;}
 if(mode==='backfill'){showBackfill(host,candidates,dates);return;}
 if(mode==='coverage'){
  host.append(el('p','พบ '+candidates.length+' รายการในปฏิทินตามตัวกรอง'));
  const t=dataTable(['ปี','รายการ','ประเทศ','วันตามปฏิทิน','วันในดัชนี','วัน OK','วัน Partial','สถานะอื่น','วันไม่มีดัชนี'],candidates.map(x=>{const c=editionCoverage(x.event,dates);return [x.year,x.event.name,countryName(hostCode(x.event)),c.days,index?c.indexed:null,index?c.ok:null,index?c.partial:null,index?c.unknown:null,index&&c.days!==null?c.days-c.indexed:null];}));
  [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const x=candidates[i],b=el('button',x.event.name);b.type='button';b.onclick=()=>openEdition(x.year,x.event);tr.cells[1].replaceChildren(b);});
  host.append(t,note('ยังไม่สามารถคำนวณเป้าหมาย 90% ของ Match จริงได้โดยไม่มีจำนวนอ้างอิงจากผู้จัด'));
  return;
 }
 if(!historyData){
  const b=el('button',historyPromise?'กำลังโหลดคลัง…':'โหลดคลังผลย้อนหลัง');b.type='button';b.disabled=!!historyPromise;
  if(historyError)host.append(note('โหลดคลังไม่สำเร็จ: '+historyError));
  if(historyPromise)historyPromise.then(()=>{if(b.isConnected&&$('history-panel').open)showHistoryCenter();});
  b.onclick=async()=>{b.disabled=true;b.textContent='กำลังโหลดคลัง…';await loadHistory();if($('history-panel').open)showHistoryCenter();};
  host.append(b);return;
 }
 const data=archiveEditions(calendar,historyData,year).filter(filter),tier=$('history-tier').value;
 const visible=data.filter(x=>!tier||(x.tier.conflict?'conflict':x.tier.level||'unknown')===tier);
 const finals=archiveFinals(visible,disc),observed=finals.filter(f=>f.status==='observed');
 host.append(el('p','รายการ '+visible.length+' · Match เชื่อมได้ '+visible.reduce((s,x)=>s+x.rows.length,0)+' · ผลรอบชิงที่พบ '+observed.length+' · หลายผล/ขัดแย้ง '+finals.filter(f=>f.status==='ambiguous').length+' · ไม่ยืนยัน '+finals.filter(f=>f.status==='unconfirmed').length+' · ไม่พบ '+finals.filter(f=>f.status==='missing').length));
 if(mode==='tiers'){
  const stats=archiveTierStats(visible,disc);
  host.append(dataTable(['ระดับ','รายการในปฏิทิน','Match ที่พบ','ผลที่ใช้คำนวณ','ผลจบที่ไม่ผ่าน','นักกีฬา / คู่ แยก ID'],stats.map(g=>[g.tier,g.events,g.observed,g.used,g.excluded,g.rows.length])));
  for(const g of stats){
   const box=el('details');box.append(el('summary',g.tier+' · '+g.rows.length+' นักกีฬา / คู่'));
   box.append(dataTable(['นักกีฬา / คู่','ประเภท','แหล่ง','แข่ง','ชนะ','แพ้','เกมได้','เกมเสีย','Win %'],g.rows.slice(0,100).map(p=>[p.name,p.discipline,p.provider,p.played,p.wins,p.losses,p.gamesWon,p.gamesLost,p.winRate.toFixed(2)+'%'])));
   if(g.rows.length>100)box.append(el('small','แสดง 100 แถวแรกตามจำนวนชนะ · กรองประเทศ รายการ ปี หรือประเภทเพื่อจำกัดผล'));
   host.append(box);
  }
  return;
 }
 const shown=$('history-observed').checked?observed:finals;
 const status={observed:'ผลรอบชิงที่พบ',ambiguous:'หลายผล / ขัดแย้ง',unconfirmed:'ไม่ยืนยัน',missing:'ไม่พบ'};
 const t=dataTable(['ปี','รายการ','เจ้าภาพ','ระดับ','ประเภท','ผู้ชนะ','รองชนะเลิศ','สกอร์','สถานะ','Match'],shown.map(f=>[f.year,f.event.name,countryName(hostCode(f.event)),f.tier,f.category,f.winner,f.runnerUp,f.status==='observed'?f.match.score.join(' : '):null,status[f.status],null]));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const f=shown[i],b=el('button',f.event.name);b.type='button';b.onclick=()=>openEdition(f.year,f.event);tr.cells[1].replaceChildren(b);if(f.status==='observed'){tr.cells[5].className='bl-win';tr.cells[9].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:f.match.date,id:f.match.id}));}});
 host.append(t);
 if(shown.length)host.append(csvButton('ส่งออกผลรอบชิงตามตัวกรอง (CSV)','badminton-final-history.csv',finalCsv(shown)));
}

function showCountryRegistry(){
 const host=$('registry-content');host.replaceChildren();if(!calendar)return;
 const query=norm($('registry-search').value),rows=countryCatalog(calendar).filter(r=>!query||norm(r.id+' '+r.name).includes(query)),source=calendar.catalogs?.countries;
 host.append(note('ทะเบียนประเทศ/สมาคมจาก Badminton API · จำนวนผู้เล่นและ titles เป็นค่าที่แหล่งข้อมูลรายงาน ไม่ใช่ยอดแชมป์ที่ Rallybook ตรวจสอบครบทุกปี · ไม่ใช่จำนวนลีกในประเทศ'),el('p','พบ '+rows.length+' สมาคม · สถานะ '+(source?.status||'ไม่ทราบ')+' · ตรวจ '+(source?.checkedAt||'—')));
 const table=dataTable(['รหัส','ประเทศ / สมาคม','ผู้เล่นในทะเบียน','Active','ปีแรก','Titles ในทะเบียน','MS','WS','MD','WD','XD','รายการเจ้าภาพในฤดูกาล'],rows.map(r=>[r.id,r.name,r.players,r.active,r.firstYear,r.titles,...[...disciplines].map(d=>r.byDiscipline[d]),events.filter(e=>hostCode(e)===r.id).length]));
 host.append(table);
 if(rows.length)host.append(csvButton('ส่งออกทะเบียนสมาคม (CSV)','badminton-country-catalog.csv',registryCsv(rows)));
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
   for(const e of editions(calendar,y).filter(e=>e.series===s.id)){const b=el('button',y+' · '+(e.from||e.name));b.type='button';b.onclick=()=>openEdition(y,e);td.append(b);}
  }if(!s.available.length)td.textContent='ยังไม่มีปฏิทิน';r.append(td);body.append(r);
 }t.append(body);wrap.append(t);host.append(wrap);
}
let rankCompareIndex=null,rankCompareResult=null,rankCompareEpoch=0,rankComparePage=0;
function rankCompareReset(){
 ++rankCompareEpoch;rankCompareResult=null;rankComparePage=0;$('rank-compare-content').replaceChildren();$('rank-compare-load').disabled=true;
}
function rankCompareDates(){
 rankCompareReset();
 const d=$('rank-compare-category').value,dates=rankingDates(rankCompareIndex,d).filter(r=>r.date<=bangkokDay());
 const current=$('rank-compare-current'),prior=$('rank-compare-prior');
 options(current,dates.map(r=>[r.date,r.date+' · '+r.count+' รายการ']));
 options(prior,dates.filter(r=>r.date<current.value).map(r=>[r.date,r.date+' · '+r.count+' รายการ']),'เลือกประกาศอ้างอิง');
 const mode=$('rank-compare-mode').value;
 if(mode!=='custom')prior.value=rankingReference(dates,current.value,mode)||'';
 prior.disabled=mode!=='custom';
 $('rank-compare-load').disabled=!current.value||!prior.value;
 $('rank-compare-content').append(note(!dates.length?'ยังไม่มีประกาศอันดับในดัชนีสำหรับประเภทนี้ · ไม่ใช่ไม่มีนักกีฬาอันดับโลก':!prior.value?'ไม่มีประกาศอ้างอิงตามช่วงที่เลือก · เลือกวันที่เองได้':'เลือกโหลดเพื่อเปรียบเทียบประกาศที่จัดเก็บไว้'));
}
async function loadRankCompareIndex(){
 rankCompareReset();rankCompareIndex=null;const n=rankCompareEpoch;
 $('rank-compare-content').append(el('p','กำลังโหลดดัชนีอันดับ…'));
 try{
  const index=await get('badminton-ranking/index.json');
  if(n!==rankCompareEpoch)return;
  if(index?.schema!==1||!index.categories)throw Error('ดัชนีไม่ถูกต้อง');
  rankCompareIndex=index;rankCompareDates();
 }catch(e){if(n===rankCompareEpoch)$('rank-compare-content').replaceChildren(note('โหลดดัชนีอันดับไม่สำเร็จ: '+e.message));}
}
async function loadRankCompare(){
 rankCompareReset();const n=rankCompareEpoch,d=$('rank-compare-category').value,a=$('rank-compare-current').value,b=$('rank-compare-prior').value,dates=rankingDates(rankCompareIndex,d);
 if(!dates.some(r=>r.date===a)||!dates.some(r=>r.date===b)||b>=a||a>bangkokDay()){$('rank-compare-content').append(note('เลือกประกาศสองวันที่ถูกต้อง'));return;}
 $('rank-compare-content').append(el('p','กำลังโหลดอันดับสองประกาศ…'));
 try{
  const [current,prior]=await Promise.all([get('badminton-ranking/'+d+'/'+a+'.json.gz'),get('badminton-ranking/'+d+'/'+b+'.json.gz')]);
  if(n!==rankCompareEpoch)return;
  if(current?.date!==a||prior?.date!==b)throw Error('วันที่ในไฟล์ไม่ตรงกับที่เลือก');
  rankCompareResult=compareRankingSnapshots(current,prior,d,dates);
  if(!rankCompareResult)throw Error('รูปแบบ / จำนวนแถว / ID ไม่ตรงกับดัชนี หรือข้อมูลซ้ำ');
  options($('rank-compare-country'),[...new Set(rankCompareResult.rows.map(r=>r.country).filter(Boolean))].sort().map(c=>[c,c]),'ทุกประเทศ');
  showRankCompare();
 }catch(e){if(n===rankCompareEpoch)$('rank-compare-content').replaceChildren(note('เปรียบเทียบไม่สำเร็จ: '+e.message));}
 finally{if(n===rankCompareEpoch)$('rank-compare-load').disabled=false;}
}
function showRankCompare(){
 const r=rankCompareResult;if(!r)return;
 const host=$('rank-compare-content');host.replaceChildren();
 const rows=rankingComparisonRows(r,{top:$('rank-compare-top').value,status:$('rank-compare-status').value,country:$('rank-compare-country').value,q:$('rank-compare-search').value,sort:$('rank-compare-sort').value});
 const labels={up:'อันดับดีขึ้น',down:'อันดับลดลง',same:'คงเดิม','new-observation':'พบเฉพาะประกาศใหม่','missing-observation':'พบเฉพาะประกาศเก่า'};
 const metrics=el('div');metrics.className='bl-metrics';
 for(const [k,label] of Object.entries(labels))metrics.append(el('span',label+' '+rows.filter(x=>x.status===k).length));
 host.append(el('p',r.discipline+' · '+r.prior+' → '+r.current+' · แถวในคลัง '+r.priorCount+' → '+r.currentCount+' · ตรงตัวกรอง '+rows.length),metrics,note('ผลต่างอันดับ = อันดับเก่า − อันดับใหม่ · ค่าบวกคือดีขึ้น · พบเฉพาะประกาศใหม่/เก่าไม่ยืนยันว่าเข้า/หลุดอันดับจริง เพราะคลังอาจไม่ครบ · Top N นับผู้ที่อยู่ในช่วงอันดับอย่างน้อยหนึ่งประกาศ'));
 const chart=el('div');chart.className='bl-rank-movement';
 const movers=[...rows].filter(x=>x.change!==null&&x.change!==0).sort((a,b)=>Math.abs(b.change)-Math.abs(a.change)).slice(0,10),max=Math.max(1,...movers.map(x=>Math.abs(x.change)));
 if(movers.length){
  chart.append(el('h4','การเปลี่ยนแปลงอันดับสูงสุด 10 รายการตามตัวกรอง'));
  for(const x of movers){const line=el('div');line.className='bl-rank-move-row';line.append(el('span',x.name),el('strong',(x.change>0?'+':'')+x.change));const track=el('div');track.className='bl-rank-move-track';const bar=el('div');bar.className=x.change>0?'bl-rank-up-bar':'bl-rank-down-bar';bar.style.width=(100*Math.abs(x.change)/max)+'%';track.append(bar);line.append(track);chart.append(line);}host.append(chart);
 }
 const size=100,pages=Math.max(1,Math.ceil(rows.length/size));rankComparePage=Math.min(rankComparePage,pages-1);const page=rows.slice(rankComparePage*size,(rankComparePage+1)*size);
 const t=dataTable(['BWF ID','นักกีฬา / คู่','ประเทศ','อันดับเก่า','อันดับใหม่','Δ อันดับ','คะแนนเก่า','คะแนนใหม่','Δ คะแนน','สถานะ'],page.map(x=>[x.id,x.name,x.country,x.priorRank,x.rank,x.change===null?null:(x.change>0?'+':'')+x.change,x.priorPoints,x.points,x.pointsChange===null?null:(x.pointsChange>0?'+':'')+x.pointsChange,labels[x.status]]));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const x=page[i];tr.cells[5].className=x.change>0?'bl-win':x.change<0?'bl-form-loss':'';tr.cells[3].className='bl-rank-prior';});
 host.append(t);
 const nav=el('div');nav.className='bl-controls';
 for(const [label,delta] of [['ก่อนหน้า',-1],['ถัดไป',1]]){const b=el('button',label);b.type='button';b.disabled=delta<0?rankComparePage===0:rankComparePage+1>=pages;b.onclick=()=>{rankComparePage+=delta;showRankCompare();};nav.append(b);}
 nav.append(el('span','หน้า '+(rankComparePage+1)+' / '+pages),csvButton('ส่งออกอันดับตามตัวกรอง CSV','badminton-ranking-'+r.discipline+'-'+r.current+'.csv',rankingComparisonCsv(r,rows)));host.append(nav);
}

function showPlayerCenter(host,rows){
 const roster=playerRoster(rows),controls=el('div'),list=el('div'),out=el('div'),search=el('input'),select=el('select'),limit=windowSelect(),cutoff=el('input'),scope=el('select'),loadButton=el('button','แสดงโปรไฟล์'),rankButton=el('button','โหลดอันดับ BWF จากคลัง');
 controls.className='bl-controls';search.type='search';search.placeholder='ชื่อ / ID / แหล่ง';search.setAttribute('aria-label','ค้นหานักกีฬาและคู่');
 cutoff.type='date';cutoff.value=bangkokDay();cutoff.max=bangkokDay();cutoff.setAttribute('aria-label','ข้อมูลถึงวันที่');
 options(scope,[['event','เฉพาะรายการนี้'],['archive','ทุกการแข่งขันในคลัง']]);options(limit,[[5,'5 Match'],[10,'10 Match'],[15,'15 Match'],[20,'20 Match'],[25,'25 Match'],[50,'50 Match'],['all','ทั้งหมด']]);limit.value='10';
 for(const [label,input] of [['ค้นหา',search],['นักกีฬา / คู่',select],['ขอบเขต',scope],['ข้อมูลถึงวันที่',cutoff],['จำนวน Match',limit]]){const l=el('label',label);l.append(input);controls.append(l);}
 loadButton.type=rankButton.type='button';controls.append(loadButton,rankButton);
 host.append(el('h3','Player & Pair Center'),note('ทะเบียนจาก Match ที่เชื่อมกับรายการนี้ · แยกผู้ให้บริการ ประเภท และ ID · คู่ MD/WD/XD เป็นตัวตนของคู่ ไม่แยกเป็นนักกีฬาเดี่ยว · ไม่รวมด้วยชื่อ'),el('p','พบ '+roster.length+' ตัวตนนักกีฬา/คู่ตามแหล่งข้อมูล (อาจมีบุคคลเดียวกันหลายแหล่ง)'),controls,list,out);
 if(!roster.length){loadButton.disabled=rankButton.disabled=true;list.append(note('ยังไม่พบตัวตนที่ยืนยันได้'));return;}
 let serial=0,visible=[],profile=null,player=null,rankBox=null,activeCutoff=null;
 function clear(){++serial;profile=null;player=null;rankBox=null;activeCutoff=null;out.replaceChildren();loadButton.disabled=!select.value;rankButton.disabled=true;}
 function refreshList(){
  const q=norm(search.value);visible=roster.filter(p=>!q||norm([p.name,p.id,p.provider,...p.aliases].join(' ')).includes(q));
  options(select,visible.map(p=>[p.key,p.name+' · '+p.discipline+' · '+p.provider+' · '+p.id]),'เลือกนักกีฬา / คู่');
  list.replaceChildren(el('p','ตรงตัวกรอง '+visible.length+' · แสดงทะเบียนสูงสุด 100 แถว (เลือกได้ทั้งหมดจากรายการค้นหา)'));
  const page=visible.slice(0,100),t=dataTable(['นักกีฬา / คู่','ประเภท','แหล่ง','Match ที่พบ','ผลยืนยัน','ชนะ','แพ้','Win %','รอ','Live'],page.map(p=>[p.name,p.discipline,p.provider,p.observed,p.played,p.wins,p.losses,p.winRate===null?null:p.winRate.toFixed(2)+'%',p.scheduled,p.live]));
  [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const b=el('button',page[i].name);b.type='button';b.onclick=()=>{select.value=page[i].key;clear();loadButton.focus();};tr.cells[0].replaceChildren(b);});list.append(t);clear();
 }
 search.oninput=refreshList;for(const input of [select,scope,cutoff,limit])input.onchange=clear;
 loadButton.onclick=async()=>{
  const p=roster.find(x=>x.key===select.value),day=cutoff.value;
  if(!p||!validDay(day)||day>bangkokDay()){out.replaceChildren(note('เลือกนักกีฬาและวันที่ไม่เกินวันนี้'));return;}
  const n=++serial;loadButton.disabled=true;rankButton.disabled=true;out.replaceChildren(el('p','กำลังอ่านข้อมูล…'));
  const selectedScope=scope.value,history=selectedScope==='archive'?await loadHistory():rows;
  if(n!==serial||!out.isConnected)return;
  loadButton.disabled=false;out.replaceChildren();
  if(!history){out.append(note('โหลดคลังประวัติไม่สำเร็จ: '+historyError));return;}
  const f=playerProfile(history,p,day,Number(limit.value));if(!f)return;
  player=p;profile=f;activeCutoff=day;
  out.append(el('h3',p.name),el('p',p.discipline+' · '+p.provider+' · ID '+p.id),el('p','ชื่อที่พบในรายการ: '+p.aliases.join(' / ')),el('p','ผลปกติที่ยืนยันได้ '+f.total+' Match · แสดง '+f.rows.length+' · ชนะ '+f.wins+' · แพ้ '+f.losses+' · Win '+(f.winRate===null?'—':f.winRate.toFixed(2)+'%')),note('สถิติตามขอบเขตและวันที่ที่เลือก ไม่ใช่สถิติครบทั้งอาชีพ · ไม่รวมผลถอนตัว/Walkover หรือผลขัดแย้ง'));
  rankBox=el('div');rankBox.className='bl-group';out.append(rankBox);rankButton.disabled=false;
  const bar=el('div');bar.className='bl-form-strip';for(const r of [...f.rows].reverse().slice(-50)){const tile=el('span',r.won?'W':'L');tile.className=r.won?'bl-form-win':'bl-form-loss';tile.title=r.match.date+' · '+r.opponent;bar.append(tile);}out.append(bar);showFormCharts(out,f.rows);
  const page=f.rows.slice(0,200),t=dataTable(['วันที่','รายการ','คู่แข่ง','ผล','สกอร์','อันดับตนเอง','อันดับคู่แข่ง','ผลต่างอันดับ','Match'],page.map(r=>[r.match.date,r.match.competition,r.opponent,r.won?'W':'L',r.score.join(' : '),r.rank?.rank,r.opponentRank?.rank,r.rank&&r.opponentRank?r.opponentRank.rank-r.rank.rank:null,null]));
  [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const r=page[i];tr.cells[3].className=r.won?'bl-win':'bl-form-loss';tr.cells[8].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:r.match.date,id:r.match.id}));});
  if(f.rows.length>page.length)out.append(note('ตารางแสดงล่าสุด 200 Match · CSV ครบตามช่วงที่เลือก'));
  out.append(t,csvButton('ส่งออกประวัตินักกีฬา CSV','badminton-player-'+day+'.csv',playerProfileCsv(p,f.rows,selectedScope,day)));
 };
 rankButton.onclick=async()=>{
  if(!profile||!player||!rankBox)return;
  const n=serial,p=player,day=activeCutoff,box=rankBox;rankButton.disabled=true;box.replaceChildren(el('p','กำลังตรวจสอบตัวตนและคลังอันดับ BWF…'));
  try{
   const history=await loadHistory();if(n!==serial||!box.isConnected)return;
   if(!history)throw Error(historyError||'ไม่พบคลังประวัติ');
   const ids=new Set([...profile.rankIds,...playerProfile(history,p,day,0).rankIds,...playerProfile(rows,p,day,0).rankIds]);
   box.replaceChildren();
   if(ids.size!==1){box.append(note(ids.size?'พบ BWF ID ขัดแย้ง · ไม่สรุปอันดับ':'ยังไม่พบ BWF ID ที่ยืนยันได้'));return;}
   const id=[...ids][0],archive=await get('badminton-ranking/'+p.discipline+'/history.json.gz');if(n!==serial||!box.isConnected)return;
   const r=profileRankSummary(archive,p.discipline,id,day);
   if(!r||r.status==='conflict'){box.append(note(r?'อันดับในคลังขัดแย้ง':'ไม่พบประวัติอันดับที่ใช้ได้'));return;}
   const fmt=v=>v?v.rank+' · '+v.date+' · '+v.points+' คะแนน':'—';
   box.append(el('h4','BWF ID '+id+' · ณ '+day),dataTable(['รายการ','อันดับ / วันที่ประกาศ / คะแนน'],[['อันดับในประกาศล่าสุดที่มี ('+(r.latestDate||'—')+')',fmt(r.latest)],['อันดับที่พบล่าสุดของตัวตนนี้',fmt(r.lastObserved)],['อันดับดีที่สุดที่พบในคลัง',fmt(r.best)],['ประกาศสุดท้ายที่มีของปี '+r.priorYear+' ('+(r.yearEndDate||'—')+')',fmt(r.yearEnd)]]),note('มีข้อมูล '+r.count+' ประกาศ ('+(r.from||'—')+' – '+(r.to||'—')+') · ไม่รับรองว่าเป็นอันดับปัจจุบันหรือสูงสุดตลอดอาชีพ · ไม่พบในประกาศไม่ได้หมายถึงไม่มีอันดับ'));
  }catch(e){if(n===serial&&box.isConnected)box.replaceChildren(note('โหลดอันดับไม่สำเร็จ: '+e.message));}
  finally{if(n===serial&&box.isConnected)rankButton.disabled=false;}
 };
 refreshList();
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


function showDraw(host,rows){
 host.append(note('ผังรอบจาก Match ที่พบเท่านั้น ไม่ใช่สายแข่งขันทางการ · ไม่สร้างตำแหน่งสายหรือคาดการณ์คู่แข่งขัน · แยกประเภทการแข่งขันและแสดงเส้นทางจาก ID ที่ตรงกัน'));
 if(!rows.length){host.append(el('p','ยังไม่พบ Match ที่เชื่อมกับรายการ'));return;}
 const unique=uniqueMatches(rows);
 if(unique.length!==rows.length)host.append(note('ตัด Match ID ซ้ำหรือขาด '+(rows.length-unique.length)+' แถวออกจากผัง'));
 for(const cat of [...disciplines,'unknown']){
 const matches=unique.filter(m=>category(m)===cat);if(!matches.length)continue;
 host.append(el('h3',cat==='unknown'?'ประเภทไม่ยืนยัน':cat));
 const grid=el('div');grid.className='bl-draw-grid';
 for(const group of drawColumns(matches)){
  const col=el('section');col.className='bl-round';col.append(el('h3',group.round+' ('+group.matches.length+')'));
  for(const m of group.matches){
   const card=el('article');card.className='bl-match-card';
   card.append(el('small',[category(m),m.date,m.kickoffConfirmed===false?'':m.time,m.status].filter(Boolean).join(' · ')));
   for(let i=0;i<2;i++){
    const line=el('div');line.className='bl-side';if(validFinal(m)&&m.winner===i+1)line.classList.add('bl-win');
    line.append(el('span',(i?m.b:m.a)||'—'),el('b',String(m.score?.[i]??'—')));card.append(line);
   }
   card.append(anchor('รายละเอียด Match','sports-match.html',{sport:'badminton',date:m.date,id:m.id}));col.append(card);
  }grid.append(col);
 }host.append(grid);
 }
 const paths=observedProgression(rows),labels={'observed-next':'พบผู้ชนะในรอบถัดไป','missing-next':'ยังไม่พบรอบถัดไป','ambiguous':'ข้อมูลหลาย Match · ไม่เชื่อม','time-unconfirmed':'ลำดับเวลาไม่ยืนยัน','final-result':'ผลรอบชิงที่พบ'};
 host.append(el('h3','Observed knockout progression'),note('ตรวจจากผู้ให้ข้อมูลเดียวกัน ประเภทเดียวกัน ID นักกีฬา/คู่ตรงกัน และรอบถัดไปตามลำดับเวลา ไม่ใช่การรับรองตำแหน่งในสายแข่งขันหรือสิทธิ์เข้ารอบ'));
 if(paths.length){const t=dataTable(['ประเภท','รอบ','ผู้ชนะ','รอบถัดไป','สถานะ','Match ต้นทาง','Match ถัดไป'],paths.map(r=>[r.category,knockoutLabel(r.stage),r.name,r.stage<90?knockoutLabel(r.stage+10):null,labels[r.status],null,null]));
 [...t.querySelectorAll('tbody tr')].forEach((tr,i)=>{const r=paths[i];tr.cells[5].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:r.match.date,id:r.match.id}));if(r.next)tr.cells[6].replaceChildren(anchor('Match','sports-match.html',{sport:'badminton',date:r.next.date,id:r.next.id}));});host.append(t,csvButton('ส่งออกเส้นทางที่พบ CSV','badminton-knockout-'+$('year').value+'.csv',progressionCsv(paths)));}
 else host.append(note('ยังไม่พบผล Knockout ที่มีหลักฐานเพียงพอ'));
}
function showFinals(host,rows){
 host.append(note('ผลรอบชิงชนะเลิศที่พบในคลัง ไม่ใช่ทะเบียนแชมป์ทางการ · ถ้ามีหลายรอบชิงหรือผลขัดแย้ง จะไม่สรุปผู้ชนะ'));
 for(const f of finalsSummary(rows)){
  if($('discipline').value&&$('discipline').value!==f.category)continue;
  const box=el('section');box.className='bl-group';box.append(el('h3',f.category));
  if(f.status==='observed'){
   const w=el('p','ผู้ชนะรอบชิงที่พบ: '+f.winner);w.className='bl-win';box.append(w,el('p','รองชนะเลิศ: '+f.runnerUp),table([f.match]));
  }else box.append(el('p',f.status==='ambiguous'?'พบหลายรายการรอบชิง ต้องตรวจสอบ':f.status==='unconfirmed'?'ยังไม่ยืนยันผลรอบชิง':'ยังไม่พบรอบชิงในคลัง'));
  host.append(box);
 }
}
async function loadHistory(){
 if(historyData)return historyData;
 if(historyPromise)return historyPromise;
 historyError='';const n=++historyEpoch;
 historyPromise=(async()=>{try{const h=await get('sports-detail/badminton/history.json.gz');if(h?.sport!=='badminton'||!Array.isArray(h.matches))throw Error('รูปแบบคลังประวัติไม่ถูกต้อง');if(n!==historyEpoch)return null;historyData=h.matches;return historyData;}catch(e){if(n===historyEpoch)historyError=e.message;return null;}finally{if(n===historyEpoch)historyPromise=null;}})();
 return historyPromise;
}
function windowSelect(){const s=el('select');options(s,[[5,'5 Match'],[10,'10 Match'],[15,'15 Match'],[20,'20 Match'],[25,'25 Match'],['all','ทั้งหมด']]);s.value='10';return s;}
function showH2H(host,rows){
 const candidates=uniqueMatches(rows).filter(m=>pairIdentity(m)&&validDay(m.date));
 host.append(note('H2H ก่อนวันที่ Match ที่เลือก · ใช้ ID นักกีฬา/คู่ จากผู้ให้บริการเดียวกันและประเภทเดียวกันเท่านั้น · ไม่นับวันเดียวกันหรือผลที่ขัดแย้ง'));
 if(!candidates.length){host.append(el('p','ยังไม่มีคู่แข่งขันที่มี ID ครบ'));return;}
 const select=el('select'),label=el('label','เลือก Match '),out=el('div'),limit=windowSelect();
 label.append(select);options(select,candidates.map(m=>[m.id,m.date+' · '+category(m)+' · '+m.a+' / '+m.b]),'เลือกคู่แข่งขัน');
 const button=el('button','โหลด H2H จากคลังประวัติ');button.type='button';button.disabled=true;select.onchange=()=>{++h2hEpoch;button.disabled=!select.value;out.replaceChildren();};
 button.onclick=async()=>{
  const ref=candidates.find(m=>m.id===select.value);if(!ref)return;
  const n=++h2hEpoch,current=epoch;out.replaceChildren(el('p','กำลังโหลดคลังประวัติ…'));button.disabled=true;
  const history=await loadHistory();if(n!==h2hEpoch||current!==epoch||view!=='h2h'||!out.isConnected)return;
  button.disabled=false;out.replaceChildren();
  if(!history){out.append(note('โหลดคลังประวัติไม่สำเร็จ: '+historyError));return;}
  const full=headToHead(history,ref);
  if(!full){out.append(note('ไม่สามารถยืนยันตัวตนของคู่แข่งขัน'));return;}
  const result=limitH2H(full,Number(limit.value));
  out.append(el('h3',ref.a+' '+result.aWins+' : '+result.bWins+' '+ref.b),el('p','แสดง '+result.matches.length+' จาก '+result.total+' Match ก่อน '+ref.date+' ในคลัง ไม่ใช่ประวัติทั้งหมด'));
  if(result.matches.length)out.append(dataTable(['วันที่','รายการ','สกอร์ A : B','ผู้ชนะ'],result.matches.map(r=>[r.match.date,r.match.competition,r.score.join(' : '),r.winner===1?ref.a:ref.b])));
 };
 limit.onchange=()=>{++h2hEpoch;out.replaceChildren();button.disabled=!select.value;};host.append(label,limit,button,out);
}
function showFreshness(){
 const stamp=index?.sports?.badminton?.lastAttemptAt||null,f=freshness(stamp);
 $('freshness').textContent='คลังรายวันตรวจล่าสุด: '+(stamp||'ไม่ทราบ')+' · '+(f.status==='unknown'?'ไม่ทราบอายุข้อมูล':f.minutes+' นาที'+(f.status==='stale'?' · เกิน 1 ชั่วโมง':' · ภายใน 1 ชั่วโมง'))+' · เวลาตรวจไม่รับรองว่าดึงข้อมูลครบ';
 $('freshness').className=f.status==='fresh'?'bl-catalog':'bl-note';
}


function showComparison(host){
 const available=seriesEditions(calendar,selected);
 host.append(note('เปรียบเทียบเฉพาะฤดูกาลในทะเบียนซีรีส์เดียวกันและ Match ที่มีหลักฐานเชื่อมปฏิทิน · จำนวนที่พบไม่ใช่จำนวนการแข่งขันทั้งหมด'));
 if(!available.length){host.append(el('p','รายการนี้ยังไม่มี ID ซีรีส์'));return;}
 host.append(dataTable(['ปี','รายการ','วันเริ่ม','วันสิ้นสุด','ประเทศ'],available.map(x=>[x.year,x.event.name,x.event.from,x.event.to,countryName(x.event.country||'unknown')])));
 const b=el('button','โหลดเปรียบเทียบและผลรอบชิงย้อนหลัง'),out=el('div');b.type='button';
 b.onclick=async()=>{
  const current=epoch,disc=$('discipline').value;b.disabled=true;out.replaceChildren(el('p','กำลังโหลดคลังประวัติ…'));
  const h=await loadHistory();if(current!==epoch||view!=='compare'||!out.isConnected)return;
  b.disabled=false;out.replaceChildren();if(!h){out.append(note('โหลดประวัติไม่สำเร็จ: '+historyError));return;}
  const data=compareEditions(calendar,selected,h,disc);
  out.append(dataTable(['ปี','รายการ','Match ที่พบ','ผลผ่านเงื่อนไข','รอ / Live','วันที่พบ Match'],data.map(x=>[x.year,x.event.name,x.observed,x.completed,x.scheduled,x.days])));
  const finals=data.flatMap(x=>x.finals.map(f=>[x.year,x.event.name,f.category,f.winner||'—',f.runnerUp||'—',f.status==='observed'?f.match.score.join(' : '):'—',({observed:'ผลรอบชิงที่พบ',ambiguous:'หลายรอบชิง',unconfirmed:'ยังไม่ยืนยัน',missing:'ไม่พบ'})[f.status]]));
  out.append(el('h3','ประวัติผลรอบชิงตามฤดูกาล'),dataTable(['ปี','รายการ','ประเภท','ผู้ชนะ','รองชนะเลิศ','สกอร์','สถานะ'],finals));
 };host.append(b,out);
}

function svgNode(tag,attrs={},label){
 const n=doc.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(label!==undefined)n.textContent=label;return n;
}
function showFormCharts(host,rows){
 const p=formSeries(rows);if(!p.length)return;
 const {rankMax,diffMax}=chartScale(p),w=Math.max(600,100+p.length*68),left=64,right=w-64,top=34,bottom=230,mid=(top+bottom)/2,x=i=>left+(i+.5)*(right-left)/p.length;
 const rankY=v=>top+(bottom-top)*(v-1)/(rankMax-1),diffY=v=>mid-(bottom-top)*.45*v/diffMax;
 const wrap=el('div');wrap.className='bl-chart-scroll';
 const svg=svgNode('svg',{viewBox:'0 0 '+w+' 278',width:w,height:278,role:'img','aria-label':'กราฟผลต่างอันดับและอันดับตนเอง/คู่แข่ง'});
 const line=(x1,y1,x2,y2,stroke,dash)=>svgNode('line',{x1,y1,x2,y2,stroke,'stroke-dasharray':dash||''});
 const txt=(x,y,t,fill='#29463c',size=11,align='middle')=>svgNode('text',{x,y,fill,'font-size':size,'text-anchor':align},String(t));
 svg.append(txt(left,15,'ผลต่างอันดับ (ซ้าย)','#29463c',11,'start'),txt(right,15,'อันดับ (ขวา)','#29463c',11,'end'),line(left,mid,right,mid,'#9eaaa5','4 3'));
 for(const v of [diffMax,0,-diffMax])svg.append(txt(left-8,diffY(v)+4,v,'#29463c',11,'end'));
 for(const v of [1,rankMax])svg.append(txt(right+8,rankY(v)+4,v,'#29463c',11,'start'));
 p.forEach((r,i)=>{
  const px=x(i);svg.append(txt(px,253,r.date.slice(5)),txt(px,268,r.won?'W':'L',r.won?'#1456a0':'#a51f3e'));
  if(r.difference===null)return;
  const y=diffY(r.difference),h=Math.abs(y-mid),rect=svgNode('rect',{x:px-15,y:Math.min(y,mid),width:30,height:Math.max(1,h),fill:r.difference>=0?'#b9dfc9':'#f6b9c8'});
  rect.append(svgNode('title',{},r.date+' ผลต่าง '+r.difference));svg.append(rect,txt(px,h>=14?(y+mid)/2+4:mid-7,r.difference,'#203e34',11));
 });
 for(const [key,color,offset] of [['own','#175ab3',-5],['opponent','#a94f12',13]]){
  let prev=null;p.forEach((r,i)=>{const v=r[key];if(v===null){prev=null;return;}const px=x(i),py=rankY(v);if(prev)svg.append(line(prev.x,prev.y,px,py,color));const dot=svgNode('circle',{cx:px,cy:py,r:4,fill:color});dot.append(svgNode('title',{},r.date+' '+key+' '+v));svg.append(dot,txt(px,py+offset,v,color,12));prev={x:px,y:py};});
 }
 wrap.append(svg);
 if(p.some(r=>r.own!==null||r.opponent!==null))host.append(el('h4','กราฟอันดับย้อนหลัง · แกน Y คู่'),el('small','แท่ง: อันดับคู่แข่ง − ตนเอง (ตัวเลขกลางแท่ง) · เส้นน้ำเงิน: ตนเอง · เส้นส้ม: คู่แข่ง · อันดับ 1 อยู่บน · เว้นช่องที่ไม่มีหลักฐาน'),wrap);
 else host.append(note('ไม่มีอันดับที่ยืนยันได้สำหรับกราฟอันดับ'));
 const rate=svgNode('svg',{viewBox:'0 0 '+w+' 174',width:w,height:174,role:'img','aria-label':'เปอร์เซ็นต์ชนะสะสมในช่วงที่เลือก'}),y=v=>25+105*(1-v/100);
 for(const v of [0,50,100])rate.append(line(left,y(v),right,y(v),'#d5e0da','3 3'),txt(left-8,y(v)+4,v+'%','#29463c',11,'end'));
 let prev=null;p.forEach((r,i)=>{const px=x(i),py=y(r.winRate);if(prev)rate.append(line(prev.x,prev.y,px,py,'#175ab3'));rate.append(svgNode('circle',{cx:px,cy:py,r:4,fill:'#175ab3'}),txt(px,py-8,r.winRate.toFixed(1)+'%','#175ab3'),txt(px,150,r.date.slice(5)));prev={x:px,y:py};});
 const rateWrap=el('div');rateWrap.className='bl-chart-scroll';rateWrap.append(rate);
 host.append(el('h4','Win Rate สะสมในช่วงที่เลือก'),rateWrap,el('small','กราฟแสดงล่าสุด '+p.length+' จาก '+rows.length+' Match · คำนวณเปอร์เซ็นต์สะสมจากจุดเริ่มช่วงที่เลือก'));
}
async function showArchiveBest(host,history,ref,side){
 const identity=rankIdentity(history,ref,side);
 if(identity.status!=='bound'){host.append(note(identity.status==='conflict'?'BWF ID ขัดแย้ง ไม่สรุปอันดับสูงสุด':'ยังไม่มี BWF ID ที่เชื่อมกับอันดับที่ยืนยันได้'));return;}
 try{
  const d=category(ref),archive=await get('badminton-ranking/'+d+'/history.json.gz');
  if(!host.isConnected)return;
  const best=archiveBest(archive,d,identity.id,ref.date);
  host.append(best?el('p','อันดับดีที่สุดในคลัง BWF ก่อน Match: '+best.rank+' · '+best.date+' · '+best.count+' ประกาศ ('+best.from+' – '+best.to+') · ไม่รับรองว่าครบตลอดอาชีพ'):note('ไม่พบประวัติอันดับ BWF ที่ใช้ยืนยันอันดับดีที่สุด'));
 }catch(e){if(host.isConnected)host.append(note('โหลดคลังอันดับไม่สำเร็จ: '+e.message));}
}
function formPanel(host,f,history,ref,i){
 const panel=el('section');panel.className='bl-group';
 panel.append(el('h3',i?ref.b:ref.a),el('p','แสดง '+f.rows.length+' จาก '+f.total+' Match · ชนะ '+f.wins+' · แพ้ '+f.losses+' · Win '+(f.winRate===null?'—':f.winRate.toFixed(2)+'%')));
 const bar=el('div');bar.className='bl-form-strip';for(const r of [...f.rows].reverse()){const tile=el('span',r.won?'W':'L');tile.className=r.won?'bl-form-win':'bl-form-loss';tile.title=r.match.date+' · '+r.opponent;bar.append(tile);}panel.append(bar);
 showFormCharts(panel,f.rows);
 panel.append(dataTable(['วันที่','รายการ','คู่แข่ง','ผล','สกอร์','อันดับตนเอง','อันดับคู่แข่ง','ผลต่างอันดับ (คู่แข่ง − ตนเอง)','วันที่อันดับตนเอง','วันที่อันดับคู่แข่ง'],f.rows.map(r=>[r.match.date,r.match.competition,r.opponent,r.won?'W':'L',r.score.join(' : '),r.rank?.rank,r.opponentRank?.rank,r.rank&&r.opponentRank?r.opponentRank.rank-r.rank.rank:null,r.rank?.publishedDate,r.opponentRank?.publishedDate])));
 const ranked=f.rows.filter(r=>r.rank);
 if(ranked.length)panel.append(el('p','อันดับดีที่สุดในช่วง Match ที่เลือก: '+Math.min(...ranked.map(r=>r.rank.rank))));
 host.append(panel);showArchiveBest(panel,history,ref,i);
}

function showForm(host,rows){
 const candidates=uniqueMatches(rows).filter(m=>pairIdentity(m)&&validDay(m.date));
 host.append(note('ผลงานก่อนวันแข่งขันที่เลือก · ID ผู้ให้บริการและประเภทเดียวกัน · อันดับใช้หลักฐาน BWF ที่เผยแพร่ก่อนวันแข่งขันไม่เกิน 14 วัน · ไม่ใช้ชื่อเพื่อจับคู่'));
 if(!candidates.length){host.append(el('p','ยังไม่มี Match ที่มีตัวตนครบ'));return;}
 const select=el('select'),side=el('select'),limit=windowSelect(),out=el('div'),b=el('button','โหลดผลงานย้อนหลัง');
 options(select,candidates.map(m=>[m.id,m.date+' · '+category(m)+' · '+m.a+' / '+m.b]),'เลือก Match');options(side,[[0,'นักกีฬา A'],[1,'นักกีฬา B'],[2,'เปรียบเทียบ A และ B']]);side.value='2';b.disabled=true;
 for(const s of [select,side,limit])s.onchange=()=>{++h2hEpoch;b.disabled=!select.value;out.replaceChildren();};
 b.onclick=async()=>{
  const ref=candidates.find(m=>m.id===select.value);if(!ref)return;
  const n=++h2hEpoch,current=epoch,i=Number(side.value),max=Number(limit.value);b.disabled=true;out.replaceChildren(el('p','กำลังโหลดประวัติ…'));
  const h=await loadHistory();if(n!==h2hEpoch||current!==epoch||view!=='form'||!out.isConnected)return;
  b.disabled=false;out.replaceChildren();if(!h){out.append(note('โหลดประวัติไม่สำเร็จ: '+historyError));return;}
  const sides=i===2?[0,1]:[i],forms=sides.map(side=>formHistory(h,ref,side,max));
  if(forms.some(f=>!f))return;
  if(i===2)out.append(dataTable(['นักกีฬา / คู่','Match','ชนะ','แพ้','Win %'],forms.map((f,j)=>[j?ref.b:ref.a,f.rows.length,f.wins,f.losses,f.winRate===null?'—':f.winRate.toFixed(2)+'%'])));
  sides.forEach((side,j)=>formPanel(out,forms[j],h,ref,side));
 };host.append(select,side,limit,b,out);
}

function render(){const host=$('content');host.replaceChildren();if(!selected){$('title').textContent='เลือกรายการ';$('meta').textContent='';$('breadcrumb').textContent='';$('tabs').hidden=true;$('discipline-box').hidden=true;host.append(el('p','เลือกประเทศและรายการจากเมนูด้านซ้าย'));return;}
 $('tabs').hidden=false;$('discipline-box').hidden=!['results','fixtures','draw','standings','stats','players','finals','h2h','form','compare','archive-matches'].includes(view);for(const b of $('tabs').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.view===view));
 $('breadcrumb').textContent=['Badminton',countryName(hostCode(selected)),navigationGroup(selected).label,selected.name,$('year').value,$('discipline').value||'ทุกประเภท'].join(' › ');$('title').textContent=selected.name;$('meta').textContent=[countryName(selected.country||'unknown'),selected.city,selected.venue,selected.from&&selected.to?selected.from+' – '+selected.to:'วันยังไม่ยืนยัน',selected.level,calendarTier(selected)||'ยังไม่ยืนยันระดับ BWF',selected.status].filter(Boolean).join(' · ');
 if(view==='standings'){showStandings(host);return;}
 if(view==='compare'){showComparison(host);return;}
 if(view==='archive-matches'){showEventArchive(host);return;}
 if(!matchData){host.append(el('p','กำลังโหลด Match จากคลังรายวัน…'));return;}
 const d=matchData,rows=selectMatches(d.rows,view,$('discipline').value),tier=tierEvidence(selected,d.rows);if(d.duplicates)host.append(note('ตัดแถว Match ID ซ้ำหรือขาด '+d.duplicates+' แถวจากกระดานที่อ่าน (รวมรายการอื่น)'));if(tier.conflict)host.append(note('ระดับการแข่งขันขัดแย้ง: '+tier.levels.join(' / ')));else if(tier.matchProofs)host.append(el('p','ระดับจากหลักฐาน Match: '+tier.level+' · '+tier.matchProofs+' Match (ไม่เปลี่ยนทะเบียนปฏิทิน)'));
 if(view==='overview'){const metrics=el('div');metrics.className='bl-metrics';for(const [k,v] of [['Match ที่เชื่อมได้',d.rows.length],['จบแล้ว',selectMatches(d.rows,'results','').length],['รอ / Live',selectMatches(d.rows,'fixtures','').length],['วันโหลดสำเร็จ',d.loaded+'/'+d.expected]])metrics.append(el('span',k+' '+v));host.append(metrics,el('p','ข้อมูลจากปฏิทินและคลังรายวันเดิม ไม่ใช่จำนวน Match ทั้งหมดของรายการ'));if(validDay(selected.from))host.append(anchor('เปิดหน้ารายวัน ณ วันเริ่ม','sports.html',{sport:'badminton',date:selected.from}));if(Number.isSafeInteger(selected.prizeMoney)&&selected.prizeMoney>=0)host.append(el('p','เงินรางวัลตามปฏิทิน: '+selected.prizeMoney.toLocaleString('en-US')+' (ต้นทางไม่ระบุสกุลเงิน)'));showTimeline(host,selected,d);}
 else if(view==='quality'){host.append(el('p','วันในดัชนีที่โหลดสำเร็จ: '+d.loaded+'/'+d.expected+' · โหลดผิดพลาด: '+d.failed+' · วันแหล่งข้อมูล partial: '+d.partial),el('p','Match ที่มีหลักฐานเชื่อมกับรายการนี้: '+d.rows.length+' · Match อื่นหรือยังไม่ยืนยันในวันที่อ่าน: '+d.unlinked),el('p','ช่วงวันที่ไม่มีในดัชนี: '+(range(selected)?Math.max(0,Math.round((Date.parse(selected.to)-Date.parse(selected.from))/86400000)+1-d.expected):'ไม่ทราบ')),el('p','เวลาปฏิทิน: '+(calendar.seasons[$('year').value]?.checkedAt||'ไม่ทราบ')),note('ยังคำนวณความครบถ้วนจริงไม่ได้หากไม่มีจำนวน Match อ้างอิงจากผู้จัด'));return;}
 else if(view==='stats'){showStats(host,rows);}
 else if(view==='players'){showPlayerCenter(host,rows);}
 else if(view==='finals'){showFinals(host,d.rows);}
 else if(view==='h2h'){showH2H(host,rows);}
 else if(view==='form'){showForm(host,rows);}
 else if(view==='draw'){exportMatches(host,rows);showDraw(host,rows);}
 else {exportMatches(host,rows);if(rows.length)host.append(table(rows));else host.append(note('ยังไม่พบ Match ที่ยืนยันตรงกับรายการและตัวกรองนี้ ไม่ได้หมายความว่าไม่มีการแข่งขัน'));}
 if(!d.expected||d.failed||d.partial||range(selected)&&d.expected<Math.round((Date.parse(selected.to)-Date.parse(selected.from))/86400000)+1)host.append(note('คลังรายวันครอบคลุมไม่ครบหรือมีสถานะ partial โปรดตรวจหน้า Data Quality'));
}
async function choose(e){const n=++epoch;selected=e;matchData=null;tree();state();render();if(!e)return;const dates=index?.sports?.badminton?.dates||{},days=eventDays(e,dates);const d={rows:[],days,loadedDays:[],expected:days.length,loaded:0,failed:0,partial:0,unlinked:0,duplicates:0};for(let i=0;i<days.length;i+=4){await Promise.all(days.slice(i,i+4).map(async day=>{try{const board=await get('sports-daily/badminton/'+day+'.json.gz');if(board.sport!=='badminton'||board.date!==day||!Array.isArray(board.matches))throw Error('Invalid board');d.loaded++;d.loadedDays.push(day);if(board.connectionStatus!=='ok')d.partial++;const unique=uniqueMatches(board.matches);d.duplicates+=board.matches.length-unique.length;for(const m of unique){if(linked(m,e,day))d.rows.push(m);else d.unlinked++;}}catch{d.failed++;}}));if(n!==epoch)return;}if(n===epoch){const unique=uniqueMatches(d.rows);d.duplicates+=d.rows.length-unique.length;d.rows=unique;matchData=d;render();}}
async function load(){if($('rank-compare-panel').open)loadRankCompareIndex();const reloadLeagueDay=!!leagueDayBoard||leagueDayLoading;resetLeagueDay();if($('league-day-panel').open)showLeagueDay();const n=++loadEpoch;++epoch;++h2hEpoch;++historyEpoch;historyData=null;historyPromise=null;historyError='';inventoryCache=null;inventoryHistory=null;inventoryPage=0;++standingsEpoch;standingsData=null;standingsError='';standingsPromise=null;if($('archive').open){drawArchive();loadStandings();}selected=null;matchData=null;render();$('refresh').disabled=true;$('status').textContent='กำลังโหลดปฏิทินและดัชนี…';try{const [c,i]=await Promise.all([get('badminton-season-calendar.json'),get('sports-daily/index.json').catch(()=>null)]);if(n!==loadEpoch)return;calendar=c;index=i;showFreshness();options($('series-level'),[...new Set(seriesCatalog(c).map(s=>s.level||'unknown'))].sort().map(v=>[v,v]),'ทุกระดับ');showCatalog();const years=Object.keys(c.seasons||{}).filter(y=>/^\d{4}$/.test(y)).sort().reverse();if(!years.length)throw Error('ไม่พบฤดูกาล');options($('year'),years.map(y=>[y,y]));options($('history-year'),years.map(y=>[y,y]),'ทุกปี');options($('history-country'),[...new Set(years.flatMap(y=>editions(c,y).map(hostCode)))].sort().map(v=>[v,countryName(v)]),'ทุกประเทศ');options($('history-tier'),[...tiers,'unknown','conflict'].map(v=>[v,v==='unknown'?'ยังไม่ยืนยัน':v==='conflict'?'ขัดแย้ง':v]),'ทุกระดับ');const current=new URLSearchParams(root.location.search);$('search').value=current.get('q')||'';$('year').value=years.includes(current.get('year'))?current.get('year'):years.includes(String(new Date().getFullYear()))?String(new Date().getFullYear()):years[0];season();for(const k of ['country','level','tier','discipline'])if([...$(k).options].some(o=>o.value===current.get(k)))$(k).value=current.get(k);$('status').textContent='ปฏิทิน: '+years.length+' ฤดูกาล · ดัชนีรายวัน '+(index?'โหลดสำเร็จ':'โหลดไม่สำเร็จ')+' · ไม่รับรองว่าครบทุกลีก';const e=events.find(e=>e.id===current.get('event'));if(e&&!filterEvents([e],{country:$('country').value,level:$('level').value,tier:$('tier').value,q:$('search').value}).length){for(const k of ['country','level','tier','search'])$(k).value='';}await choose(e||null);if(n===loadEpoch&&reloadLeagueDay&&$('league-day-panel').open)await loadLeagueDay();}catch(e){if(n===loadEpoch)$('status').textContent='โหลดไม่สำเร็จ: '+e.message;}finally{if(n===loadEpoch)$('refresh').disabled=false;}}
bindMenuEditor();bindTournamentMaster();bindLeaguePerformance();
$('rank-compare-panel').addEventListener('toggle',()=>{if($('rank-compare-panel').open&&!rankCompareIndex)loadRankCompareIndex();});$('rank-compare-refresh').onclick=loadRankCompareIndex;for(const k of ['rank-compare-category','rank-compare-current','rank-compare-mode','rank-compare-prior'])$(k).onchange=()=>{if(rankCompareIndex)rankCompareDates();else loadRankCompareIndex();};$('rank-compare-load').onclick=loadRankCompare;for(const k of ['rank-compare-top','rank-compare-status','rank-compare-country','rank-compare-sort'])$(k).onchange=()=>{rankComparePage=0;showRankCompare();};$('rank-compare-search').oninput=()=>{rankComparePage=0;showRankCompare();};
options($('coverage-column'),coverageColumns,'ทุก Column');$('coverage-column').value='time';for(const k of ['coverage-enabled','coverage-scope','coverage-column','coverage-group'])$(k).onchange=showLeagueDay;
$('league-day').value=bangkokDay();$('league-day').onchange=()=>{resetLeagueDay();showLeagueDay();};$('league-day-load').onclick=loadLeagueDay;for(const k of ['league-match-event','league-match-status','league-match-categories','league-match-hour'])$(k).addEventListener('change',()=>{leagueMatchPage=0;showLeagueDay();});$('league-match-search').oninput=()=>{leagueMatchPage=0;showLeagueDay();};$('league-day-panel').addEventListener('toggle',()=>{if($('league-day-panel').open)showLeagueDay();});$('year').onchange=()=>{season();choose(null);};for(const k of ['country','level','tier','search'])$(k).addEventListener(k==='search'?'input':'change',()=>{if(selected&&!filterEvents([selected],{country:$('country').value,level:$('level').value,tier:$('tier').value,q:$('search').value}).length)choose(null);else{tree();state();}});$('discipline').onchange=()=>{state();render();};for(const b of $('tabs').querySelectorAll('button'))b.onclick=()=>{view=b.dataset.view;state();render();};$('archive').addEventListener('toggle',()=>{if($('archive').open){drawArchive();loadStandings();}});for(const k of ['archive-year','archive-discipline'])$(k).onchange=drawArchive;$('archive-refresh').onclick=()=>{++standingsEpoch;standingsData=null;standingsError='';standingsPromise=null;drawArchive();loadStandings();};$('history-panel').addEventListener('toggle',()=>{if($('history-panel').open)showHistoryCenter();});for(const k of ['history-year','history-country','history-discipline','history-tier','history-mode','history-observed'])$(k).onchange=showHistoryCenter;$('history-search').oninput=showHistoryCenter;$('inventory-panel').addEventListener('toggle',()=>{if($('inventory-panel').open)showInventory();});for(const k of ['inventory-year','inventory-country','inventory-provider','inventory-unlinked'])$(k).onchange=()=>{inventoryPage=0;showInventory();};$('inventory-search').oninput=()=>{inventoryPage=0;showInventory();};$('country-panel').addEventListener('toggle',()=>{if($('country-panel').open)showCountryCalendar();});$('registry-panel').addEventListener('toggle',()=>{if($('registry-panel').open)showCountryRegistry();});$('month').onchange=showCountryCalendar;$('registry-search').oninput=showCountryRegistry;$('series-search').oninput=showCatalog;$('series-level').onchange=showCatalog;$('refresh').onclick=load;root.setInterval(()=>{showFreshness();if($('auto-refresh').checked&&!doc.hidden&&!$('refresh').disabled)load();},3600000);load();
})(typeof window==='undefined'?null:window);