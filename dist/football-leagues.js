/* Football League Center V13 — read-only view of the retained archive. */
'use strict';
const V13_TABS={overview:'ภาพรวม',standings:'ตารางคะแนน',history:'ประวัติอันดับ / เปรียบเทียบ',form:'ฟอร์มทีม 5–25 นัด',compare:'เปรียบเทียบทีม A/B',results:'ผลการแข่งขัน',fixtures:'โปรแกรมล่วงหน้า',calendar:'ปฏิทิน',teams:'ทีม',players:'นักฟุตบอล / Squad',analytics:'เปรียบเทียบผู้เล่น A/B',career:'ประวัติผู้เล่นรายฤดูกาล',keepers:'ผู้รักษาประตู',coverage:'ความครบถ้วนในคลัง',quality:'Daily Data Quality 90%'};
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
 if(!m||m[1]==='soccer/all'||t.provider!=='ESPN'||!Array.isArray(t.rows)||!t.rows.length||!t.rows.every(r=>String(r.season??'')===m[2]))return null;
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
function v13TeamIdentity(k,id){return typeof k==='string'&&/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(k)&&k.split('|').at(-1)===String(id??'')}
function v13MatchPair(r){return Number.isFinite(v13Stamp(r))&&v13TeamIdentity(r.aKey,r.aId)&&v13TeamIdentity(r.bKey,r.bId)&&r.aKey!==r.bKey?JSON.stringify([v13Stamp(r),...[r.aKey,r.bKey].sort()]):null}
function v13MatchAliases(r){return new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(x=>typeof x==='string'&&x.trim()):[])])}
function v13ArchiveIndex(matches){
 const ids=new Map(),pairs=new Map(),aliases=new Map(),byKey=new Map(),inc=(m,k)=>m.set(k,(m.get(k)||0)+1);
 for(const r of matches){
  if(!r)continue;
  if(Array.isArray(r.tableKeys))for(const k of new Set(r.tableKeys)){if(typeof k!=='string')continue;if(!byKey.has(k))byKey.set(k,[]);byKey.get(k).push(r)}
  if(typeof r.id!=='string')continue;
  inc(ids,r.id);const p=v13MatchPair(r);if(p)inc(pairs,p);for(const a of v13MatchAliases(r))inc(aliases,a);
 }
 return {ids,pairs,aliases,byKey};
}
function v13FormIndex(matches,snap,venue,now=Date.now(),archive=null){
 const feed=v13Feed(snap?.t),cutoff=v13ObservedTime(snap?.t);
 if(!feed||!Number.isFinite(cutoff)||cutoff>now)return null;
 const key=snap.t.key,{ids,pairs,aliases,byKey}=archive||v13ArchiveIndex(matches),teams=new Map();
 let candidates=0,accepted=0;const acceptedRows=[];
 for(const r of byKey.get(key)||[]){
  candidates++;
  const t=v13Stamp(r),p=v13MatchPair(r);
  if(new Set(r.tableKeys).size!==1||r.provider!=='ESPN'||r.status!=='completed'||r.supplemental||r.kickoffConfirmed===false||(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:r.sourceConflicts)||!/^espn-football-[1-9]\d*$/.test(r.id)||ids.get(r.id)!==1||!p||pairs.get(p)!==1||t>=cutoff||[...v13MatchAliases(r)].some(a=>aliases.get(a)!==1)||v13ThaiDate(t)!==r.date)continue;
  if(!Array.isArray(r.score)||r.score.length!==2||r.score.some(x=>v13Int(x)===null))continue;
  const [a,b]=r.score.map(Number);if(r.winner!==(a===b?'draw':a>b?1:2))continue;accepted++;acceptedRows.push(r);
  for(const [k,opponentKey,gf,ga] of [[r.aKey,r.bKey,a,b],[r.bKey,r.aKey,b,a]]){if(!teams.has(k))teams.set(k,[]);teams.get(k).push({id:r.id,t,date:r.date,opponentKey,gf,ga,result:gf>ga?'W':gf<ga?'L':'D',venue:venue(r,k)})}
 }
 for(const rs of teams.values())rs.sort((a,b)=>b.t-a.t||a.id.localeCompare(b.id));
 return {teams,candidates,accepted,acceptedRows};
}
function v13FormTable(index,snap,view,limit,scope='',query=''){
 if(!index)return [];const n=[5,10,15,20,25].includes(limit)?limit:10,q=String(query).trim().toLocaleLowerCase();
 const rows=[...v13HistoryRows(snap,'overall').values()].filter(r=>!scope||r.scope===scope).map(r=>{
  const available=(index.teams.get(r.key)||[]).filter(m=>view==='overall'||m.venue===view),rs=available.slice(0,n),w=rs.filter(m=>m.result==='W').length,d=rs.filter(m=>m.result==='D').length,l=rs.length-w-d,gf=rs.reduce((s,m)=>s+m.gf,0),ga=rs.reduce((s,m)=>s+m.ga,0);
  return {...r,available:available.length,n:rs.length,w,d,l,gf:rs.length?gf:null,ga:rs.length?ga:null,gd:rs.length?gf-ga:null,formPoints:rs.length?3*w+d:null,sequence:rs.map(m=>m.result).join(' '),complete:rs.length===n,formRank:null};
 });
 rows.sort((a,b)=>a.scope.localeCompare(b.scope)||Number(b.complete)-Number(a.complete)||(b.formPoints??-1)-(a.formPoints??-1)||(b.gd??-Infinity)-(a.gd??-Infinity)||(b.gf??-1)-(a.gf??-1)||String(a.name).localeCompare(String(b.name)));
 let group=null,position=0,last=null;
 for(const r of rows){if(r.scope!==group){group=r.scope;position=0;last=null}if(!r.complete)continue;position++;if(last&&last.formPoints===r.formPoints&&last.gd===r.gd&&last.gf===r.gf)r.formRank=last.formRank;else r.formRank=position;last=r}
 return rows.filter(r=>!q||String(r.name).toLocaleLowerCase().includes(q));
}
function v13ClubHref(snap,key,view='overall'){
 const f=v13Feed(snap?.t);if(!f||!['overall','home','away'].includes(view))return null;
 const rs=snap.t.rows.filter(r=>r.teamKey===key);
 if(rs.length!==1||!v13TeamIdentity(key,rs[0].teamId))return null;
 const params={club:key,tableKey:snap.t.key,season:f.season,checkedAt:snap.t.checkedAt??'',view};
 return 'football.html?'+Object.entries(params).map(([k,v])=>encodeURIComponent(k)+'='+encodeURIComponent(v)).join('&')+'#football-club-profile';
}
function v13CompareTeams(index,snap,a,b,view,limit){
 if(!index||a===b||!['overall','home','away'].includes(view))return null;
 const teams=v13HistoryRows(snap,'overall'),left=teams.get(a),right=teams.get(b);if(!left||!right)return null;
 const n=[5,10,15,20,25].includes(limit)?limit:10;
 const stats=(key,team)=>{
  const all=(index.teams.get(key)||[]).filter(r=>view==='overall'||r.venue===view),rows=all.slice(0,n),count=rows.length,w=rows.filter(r=>r.result==='W').length,d=rows.filter(r=>r.result==='D').length,l=count-w-d,gf=rows.reduce((s,r)=>s+r.gf,0),ga=rows.reduce((s,r)=>s+r.ga,0);
  return {...team,rows,count,available:all.length,w,d,l,gf:count?gf:null,ga:count?ga:null,points:count?3*w+d:null,winPct:count?100*w/count:null,drawPct:count?100*d/count:null,lossPct:count?100*l/count:null,complete:count===n};
 };
 const h2h=(index.teams.get(a)||[]).filter(r=>r.opponentKey===b);
 return {a:stats(a,left),b:stats(b,right),h2h:h2h.slice(0,n),h2hTotal:h2h.length,requested:n,sameScope:left.scope===right.scope};
}
function v13AlignWeeks(a,b){
 const ma=new Map(a.map(r=>[r.week,r])),mb=new Map(b.map(r=>[r.week,r]));
 return [...new Set([...ma.keys(),...mb.keys()])].sort().map(week=>({week,a:ma.get(week)??null,b:mb.get(week)??null}));
}
const V13_PLAYER_METRICS=[['goals','ประตู'],['assists','แอสซิสต์'],['appearances','ลงสนาม'],['minutesPlayed','นาที'],['yellowCards','ใบเหลือง'],['redCards','ใบแดง']];
const v13PlayerKey=(club,id)=>JSON.stringify([club,String(id)]);
function v13PlayerModel(index,snap,explicitStats){
 if(!index||!v13Feed(snap?.t))return null;
 const clubs=v13HistoryRows(snap,'overall'),coverage=new Map([...clubs].map(([k,c])=>[k,{...c,eligible:index.teams.get(k)?.length??0,lineups:0}])),players=new Map();
 for(const r of index.acceptedRows||[]){
  const m=r.matchMetadata,ids=[String(r.aId),String(r.bId)];
  if(!m||m.provider!=='ESPN'||'espn-football-'+m.eventId!==r.id||m.start!==r.start||m.homeAwayVerified!==true||!Array.isArray(m.teamIds)||m.teamIds.length!==2||m.teamIds.some((id,i)=>id!==ids[i])||ids[0]===ids[1]||!Array.isArray(m.lineups))continue;
  const groups=ids.map(id=>{const gs=m.lineups.filter(g=>g?.teamId===id);if(gs.length!==1||!Array.isArray(gs[0].players)||!gs[0].players.length)return null;const ps=gs[0].players;if(ps.some(p=>!p||!/^[1-9]\d*$/.test(String(p.id))||typeof p.name!=='string'||!p.name.trim())||new Set(ps.map(p=>String(p.id))).size!==ps.length)return null;return ps});
  // Any cross-team player identity conflict invalidates both groups, even if the other group is malformed.
  const rawIds=ids.map(id=>new Set(m.lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players)).flatMap(g=>g.players.map(p=>String(p?.id??'')).filter(x=>/^[1-9]\d*$/.test(x)))));
  if([...rawIds[0]].some(id=>rawIds[1].has(id)))continue;
  for(const [side,k,opp] of [[0,r.aKey,r.b],[1,r.bKey,r.a]]){
   const c=coverage.get(k),ps=groups[side];if(!c||!ps)continue;c.lineups++;
   for(const p of ps){
    const id=String(p.id),key=v13PlayerKey(k,id);
    if(!players.has(key))players.set(key,{key,id,clubKey:k,club:c.name,scope:c.scope,name:p.name,latest:0,rows:[]});
    const out=players.get(key),stamp=v13Stamp(r);if(stamp>out.latest){out.latest=stamp;out.name=p.name}
    const stats=explicitStats(p);out.rows.push({id:r.id,date:r.date,stamp,opponent:opp,role:p.starter===true?'starter':p.starter===false?'bench':'unknown',stats,keeper:v13KeeperStats(p,stats)});
   }
  }
 }
 for(const p of players.values()){
  p.rows.sort((a,b)=>b.stamp-a.stamp||a.id.localeCompare(b.id));p.listed=p.rows.length;p.teamMatches=coverage.get(p.clubKey).eligible;p.teamLineups=coverage.get(p.clubKey).lineups;
  p.metrics={};for(const [k] of V13_PLAYER_METRICS){const vals=p.rows.map(r=>k==='appearances'?(typeof r.stats.played==='boolean'?Number(r.stats.played):null):r.stats[k]).filter(v=>Number.isSafeInteger(v)&&v>=0);p.metrics[k]={known:vals.length,total:vals.length?vals.reduce((s,v)=>s+v,0):null}}
 }
 return {clubs:coverage,players:[...players.values()]};
}
function v13PlayerFilter(model,club,query,metric){
 const q=String(query??'').trim().toLocaleLowerCase(),k=V13_PLAYER_METRICS.some(([id])=>id===metric)?metric:'goals';
 return (model?.players||[]).filter(p=>(!club||p.clubKey===club)&&(!q||[p.name,p.id,p.club].some(v=>String(v??'').toLocaleLowerCase().includes(q)))).sort((a,b)=>(b.metrics[k].total??-1)-(a.metrics[k].total??-1)||b.metrics[k].known-a.metrics[k].known||a.name.localeCompare(b.name)||a.key.localeCompare(b.key));
}
function v13SquadRows(directory,snap,club='',query=''){
 const f=v13Feed(snap?.t);if(!f)return [];const clubs=v13HistoryRows(snap,'overall'),q=String(query??'').trim().toLocaleLowerCase();
 return directory.filter(p=>p.feed===f.league&&clubs.has(p.clubKey)&&(!club||p.clubKey===club)&&(!q||[p.name,p.id,p.club,p.nationality,p.position].some(v=>String(v??'').toLocaleLowerCase().includes(q))));
}
function v13PlayerWindow(player,limit){
 if(!player||!Array.isArray(player.rows))return null;
 const n=limit==='all'?player.rows.length:[5,10,15,20,25].includes(Number(limit))?Number(limit):10;
 const rows=[...player.rows].sort((a,b)=>b.stamp-a.stamp||a.id.localeCompare(b.id)).slice(0,n),metrics={};
 for(const [k] of V13_PLAYER_METRICS){
  const vals=rows.map(r=>k==='appearances'?(typeof r.stats?.played==='boolean'?Number(r.stats.played):null):r.stats?.[k]).filter(v=>Number.isSafeInteger(v)&&v>=0);
  metrics[k]={known:vals.length,total:vals.length?vals.reduce((s,v)=>s+v,0):null};
 }
 const rates={};
 for(const k of ['goals','assists']){
  // Only paired observations with positive minutes and a known numerator.
  // Do not divide a season-wide numerator by partially observed minutes.
  const pairs=rows.filter(r=>Number.isSafeInteger(r.stats?.[k])&&r.stats[k]>=0&&Number.isSafeInteger(r.stats?.minutesPlayed)&&r.stats.minutesPlayed>0&&r.stats.played!==false);
  const minutes=pairs.reduce((s,r)=>s+r.stats.minutesPlayed,0),total=pairs.reduce((s,r)=>s+r.stats[k],0);
  rates[k]={known:pairs.length,minutes,total:minutes?total:null,per90:minutes?90*total/minutes:null};
 }
 return {player,rows,requested:limit==='all'?null:n,complete:rows.length===n,metrics,rates,starts:rows.filter(r=>r.role==='starter').length,bench:rows.filter(r=>r.role==='bench').length};
}
function v13PlayerCompare(model,a,b,limit){
 if(!model||!a||!b||a===b)return null;
 const left=model.players.find(p=>p.key===a),right=model.players.find(p=>p.key===b);
 if(!left||!right)return null;
 return {a:v13PlayerWindow(left,limit),b:v13PlayerWindow(right,limit)};
}
function v13PlayerSeries(a,b,metric,max=25){
 if(!V13_PLAYER_METRICS.some(([k])=>k===metric)||!a||!b)return [];
 const size=Math.min(max,Math.max(a.rows.length,b.rows.length)),value=r=>{const x=metric==='appearances'?(typeof r?.stats?.played==='boolean'?Number(r.stats.played):null):r?.stats?.[metric];return Number.isSafeInteger(x)&&x>=0?x:null};
 // Align by recency, not calendar date or shared match identity.
 return Array.from({length:size},(_,i)=>{const offset=size-i-1,ar=a.rows[offset]??null,br=b.rows[offset]??null;return {offset:offset+1,a:ar,b:br,av:value(ar),bv:value(br)}});
}
function v13CareerSnapshots(entry,base,now=Date.now(),max=8){
 const f=v13Feed(base?.t);if(!f)return {snapshots:[],ambiguous:[],omitted:0};
 const groups=new Map();
 for(const x of v13Snapshots(entry,'')){
  const feed=v13Feed(x.t),t=v13ObservedTime(x.t);if(!feed||feed.league!==f.league||!Number.isFinite(t)||t>now)continue;
  if(!groups.has(feed.season))groups.set(feed.season,[]);groups.get(feed.season).push(x);
 }
 const snapshots=[],ambiguous=[];
 for(const [season,xs] of [...groups].sort((a,b)=>Number(b[0])-Number(a[0]))){
  const t=v13ObservedTime(xs[0].t);if(xs.filter(x=>v13ObservedTime(x.t)===t).length!==1){ambiguous.push(season);continue}
  snapshots.push(xs[0]);
 }
 return {snapshots:snapshots.slice(0,max),ambiguous,omitted:Math.max(0,snapshots.length-max)};
}
function v13CareerDirectory(models){
 const people=new Map();
 for(const {season,model} of models){
  for(const p of model?.players||[]){
   if(!/^[1-9]\d*$/.test(String(p.id)))continue;
   if(!people.has(p.id))people.set(p.id,{id:p.id,name:p.name,latest:p.latest,clubs:new Set(),seasons:new Set()});
   const person=people.get(p.id);if(p.latest>person.latest){person.name=p.name;person.latest=p.latest}person.clubs.add(p.club);person.seasons.add(season);
  }
 }
 return [...people.values()].sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
}
function v13CareerHistory(models,id){
 if(!/^[1-9]\d*$/.test(String(id)))return [];
 return models.map(({season,snap,model})=>{
  const clubs=(model?.players||[]).filter(p=>p.id===id).map(p=>({player:p,window:v13PlayerWindow(p,'all'),first:p.rows.at(-1)?.date,last:p.rows[0]?.date}));
  // Preserve club evidence separately. Do not sum duplicated matches or infer transfer dates.
  const all=clubs.flatMap(c=>c.player.rows),ids=new Set(),duplicate=all.some(r=>{if(ids.has(r.id))return true;ids.add(r.id);return false});
  const combined=clubs.length&&!duplicate?v13PlayerWindow({rows:all},'all'):null;
  return {season,snap,clubs,combined,duplicate};
 }).sort((a,b)=>Number(a.season)-Number(b.season));
}
function v13CareerValue(row,metric){
 const w=row?.combined;if(!w)return null;
 if(metric==='goals90'||metric==='assists90')return w.rates[metric==='goals90'?'goals':'assists'].per90;
 return w.metrics[metric]?.total??null;
}
const V13_KEEPER_METRICS=[['saves','Saves'],['shotsOnTargetFaced','Shots on target faced'],['goalsConceded','Goals conceded'],['cleanSheets','Clean sheet'],['minutesPlayed','นาที']];
function v13KeeperStats(p,stats){
 if(!/^(g|gk|goalkeeper)$/i.test(String(p?.position??'').trim()))return null;
 const out={},raw=p.matchStats;
 if(typeof stats?.played==='boolean')out.played=stats.played;
 if(p.matchStats?.played===false||!(stats?.played===true||stats?.minutesPlayed>0))return out;
 if(Number.isSafeInteger(stats.minutesPlayed)&&stats.minutesPlayed>=0)out.minutesPlayed=stats.minutesPlayed;
 for(const [k] of V13_KEEPER_METRICS){if(k==='minutesPlayed')continue;const n=raw?.[k];if(Number.isSafeInteger(n)&&n>=0)out[k]=n}
 if(out.cleanSheets!==undefined&&(![0,1].includes(out.cleanSheets)||out.cleanSheets===1&&out.goalsConceded>0))delete out.cleanSheets;
 if(out.saves!==undefined&&out.shotsOnTargetFaced!==undefined&&out.saves>out.shotsOnTargetFaced){delete out.saves;delete out.shotsOnTargetFaced}
 return out;
}
function v13KeeperWindow(p,limit){
 const n=limit==='all'?Infinity:[5,10,15,20,25].includes(Number(limit))?Number(limit):10;
 const rows=(p?.rows||[]).filter(r=>r.keeper!==null&&r.keeper!==undefined).sort((a,b)=>b.stamp-a.stamp||a.id.localeCompare(b.id)).slice(0,n);
 if(!rows.length)return null;
 const metrics={};for(const [k] of V13_KEEPER_METRICS){const vals=rows.map(r=>r.keeper[k]).filter(v=>Number.isSafeInteger(v)&&v>=0);metrics[k]={known:vals.length,total:vals.length?vals.reduce((s,v)=>s+v,0):null}}
 const played=rows.filter(r=>typeof r.keeper.played==='boolean'),paired=rows.filter(r=>Number.isSafeInteger(r.keeper.saves)&&Number.isSafeInteger(r.keeper.shotsOnTargetFaced)&&r.keeper.shotsOnTargetFaced>0&&r.keeper.saves<=r.keeper.shotsOnTargetFaced),shots=paired.reduce((s,r)=>s+r.keeper.shotsOnTargetFaced,0),saves=paired.reduce((s,r)=>s+r.keeper.saves,0);
 const conceded=rows.filter(r=>Number.isSafeInteger(r.keeper.goalsConceded)&&Number.isSafeInteger(r.keeper.minutesPlayed)&&r.keeper.minutesPlayed>0),minutes=conceded.reduce((s,r)=>s+r.keeper.minutesPlayed,0),goals=conceded.reduce((s,r)=>s+r.keeper.goalsConceded,0);
 return {player:p,rows,complete:rows.length>=n||n===Infinity,metrics,appearances:{known:played.length,total:played.length?played.filter(r=>r.keeper.played).length:null},savePct:shots?100*saves/shots:null,saveSample:{matches:paired.length,shots,saves},conceded90:minutes?90*goals/minutes:null,concededSample:{matches:conceded.length,minutes,goals}};
}
function v13KeeperTable(model,limit,sort,query=''){
 const q=String(query??'').trim().toLocaleLowerCase(),value=w=>sort==='savePct'?w.savePct:w.metrics[sort]?.total;
 return (model?.players||[]).map(p=>v13KeeperWindow(p,limit)).filter(w=>w&&(!q||[w.player.name,w.player.club,w.player.id].some(x=>String(x??'').toLocaleLowerCase().includes(q)))).sort((a,b)=>{const x=value(a),y=value(b);if(x==null&&y!=null)return 1;if(y==null&&x!=null)return -1;return (sort==='goalsConceded'?(x??0)-(y??0):(y??0)-(x??0))||a.player.name.localeCompare(b.player.name)||a.player.key.localeCompare(b.player.key)});
}
function v13KeeperSeries(a,b,metric){
 if(!V13_KEEPER_METRICS.some(([k])=>k===metric)||!a||!b)return [];
 const size=Math.min(25,Math.max(a.rows.length,b.rows.length)),value=r=>Number.isSafeInteger(r?.keeper?.[metric])?r.keeper[metric]:null;
 return Array.from({length:size},(_,i)=>{const offset=size-i-1,ar=a.rows[offset]??null,br=b.rows[offset]??null;return {offset:offset+1,a:ar,b:br,av:value(ar),bv:value(br)}});
}
function v14QualityMetric(v){
 if(!v||!Number.isSafeInteger(v.eligible)||!Number.isSafeInteger(v.available)||v.eligible<=0||v.available<0||v.available>v.eligible)return null;
 const {eligible:n,available:a}=v;return {eligible:n,available:a,missing:n-a,percent:100*a/n,needed:Math.max(0,Math.ceil(n*.9)-a),pass:a*100>=n*90};
}
function v14QualityRows(day,column,query='',filter=''){
 if(day?.status!=='observed'||!Array.isArray(day.leagues))return [];
 const q=String(query).trim().toLocaleLowerCase();
 return day.leagues.filter(l=>!q||[l.country,l.league].some(x=>String(x??'').toLocaleLowerCase().includes(q))).map(l=>({...l,metric:v14QualityMetric(l.columns?.[column])})).filter(l=>!filter||filter==='unknown'&&!l.metric||filter==='gap'&&l.metric&&!l.metric.pass||filter==='pass'&&l.metric?.pass).sort((a,b)=>(b.metric?.needed??-1)-(a.metric?.needed??-1)||(a.metric?.percent??101)-(b.metric?.percent??101)||String(a.league).localeCompare(String(b.league)));
}
function v14Freshness(stamp,now=Date.now()){
 const t=v13ObservedTime({checkedAt:stamp});return !Number.isFinite(t)?'unknown':t>now?'future':now-t<=3600000?'fresh':'stale';
}
function v13Csv(rows){
 return '\uFEFF'+rows.map(row=>row.map(x=>{let s=x==null?'':String(x);if(typeof x==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}).join(',')).join('\r\n');
}
function v13StandingRows(rows,view){
 return rows.map(r=>({name:r.name,teamKey:r.teamKey,scope:r.scope,season:r.season,v:r.views?.[view]??(view==='overall'?r:null)})).sort((a,b)=>String(a.scope??'').localeCompare(String(b.scope??''))||(Number(a.v?.rank)||Infinity)-(Number(b.v?.rank)||Infinity)||String(a.name).localeCompare(String(b.name)));
}
if(typeof module!=='undefined'&&module.exports)module.exports={v13Key,v13Day,v13MatchSeason,v13Seasons,v13Snapshots,v13Scope,v13Partition,v13Filter,v13StandingRows,v13ThaiDate,v13DateAdd,v13Range,v13Calendar,v13Feed,v13HistoryChoices,v13HistoryRows,v13Compare,v13WeeklyHistory,v13FormIndex,v13FormTable,v13ClubHref,v13CompareTeams,v13AlignWeeks,v13PlayerModel,v13PlayerFilter,v13SquadRows,v13PlayerWindow,v13PlayerCompare,v13PlayerSeries,v13ArchiveIndex,v13CareerSnapshots,v13CareerDirectory,v13CareerHistory,v13CareerValue,v13KeeperStats,v13KeeperWindow,v13KeeperTable,v13KeeperSeries,v14QualityMetric,v14QualityRows,v14Freshness,v13Csv};
if(typeof document!=='undefined'&&document.getElementById('football-v13'))(async()=>{
 const $=id=>document.getElementById(id),el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!=null)n.textContent=txt;if(cls)n.className=cls;return n};
 const controls=['season','snapshot','from','to','team','view'];let entries=[],archiveMatches=[],archiveTables=[],entry=null,tab='overview',page=0,loading=false,ready=false;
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
 function clubLink(snap,key,name,view='overall'){const h=v13ClubHref(snap,key,view);return h?link(name,h):name}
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
 function rankChart(rows,mode='rank'){
 const points=mode==='points',field=points?'points':'rank',shown=rows.slice(-26),valid=shown.filter(r=>r[field]!==null);
 if(!valid.length)return note('ยังไม่มีข้อมูลรายสัปดาห์ที่ยืนยันได้','notice');
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),w=Math.max(640,shown.length*70+60),h=260,max=points?Math.max(1,...valid.map(r=>r.points)):Math.max(2,...valid.map(r=>r.rank)),min=points?Math.min(0,...valid.map(r=>r.points)):1;
 const node=(tag,attrs,txt,parent=svg)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!=null)n.textContent=txt;parent.append(n);return n};
 svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.setAttribute('class','history-chart');svg.setAttribute('role','img');svg.setAttribute('aria-label',points?'กราฟคะแนนสะสมที่ตรวจพบในแต่ละสัปดาห์':'กราฟอันดับที่ตรวจพบในแต่ละสัปดาห์ อันดับ 1 อยู่ด้านบน');
 const x=i=>48+i*(w-86)/Math.max(1,shown.length-1),y=r=>28+(points?(max-r):(r-min))/(max-min)*176;
 for(const r of [...new Set([min,Math.round((min+max)/2),max])]){node('line',{x1:42,y1:y(r),x2:w-25,y2:y(r),stroke:'#d6e0e8'});node('text',{x:34,y:y(r)+4,'text-anchor':'end','font-size':12,fill:'#526a7c'},r)}
 let prev=null;shown.forEach((r,i)=>{const px=x(i);node('text',{x:px,y:230,'text-anchor':'middle','font-size':11,fill:'#526a7c'},r.week.slice(5));
  if(r[field]===null){prev=null;return}const py=y(r[field]);
  if(prev&&v13DateAdd(prev.week,7)===r.week)node('line',{x1:prev.x,y1:prev.y,x2:px,y2:py,stroke:'#164d86','stroke-width':2});
  const dot=node('circle',{cx:px,cy:py,r:5,fill:'#164d86'});node('title',{},r.week+' · '+(points?'คะแนน ':'อันดับ ')+r[field]+' · '+r.checkedAt,dot);node('text',{x:px,y:py-10,'text-anchor':'middle','font-size':13,'font-weight':700,fill:'#164d86'},r[field]);prev={x:px,y:py,week:r.week};
 });
 const wrap=el('div',null,'scroll');wrap.append(svg);return wrap;
}
 function exportRows(button,filename,headers,rows,meta){
 if(!rows.length)return;
 $('export-controls').hidden=false;button.hidden=false;button.disabled=false;button.onclick=()=>{
  const csv=v13Csv([[...meta.map(x=>x[0]),...headers],...rows.map(r=>[...meta.map(x=>x[1]),...r])]),url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=link('',url);a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
}
 let formCache=null,playerCache=null,archiveIndex=null,careerCache=null,rosterDirectory=null,rosterState='idle',rosterRequest=0;
 function archiveIndexFor(){if(!archiveIndex)archiveIndex=v13ArchiveIndex(archiveMatches);return archiveIndex}
 function formIndexFor(snap){if(!formCache||formCache.entry!==entry||formCache.snap!==snap?.t){formCache={entry,snap:snap?.t,index:v13FormIndex(archiveMatches,snap,footballVerifiedVenue,Date.now(),archiveIndexFor())}}return formCache.index}
 function showForm(snap){
 const root=$('content'),view=$('view').value,n=Number($('form-limit').value),old=$('form-scope').value;
 const scopes=[...new Set([...v13HistoryRows(snap,'overall').values()].map(r=>r.scope))].sort();options('form-scope',scopes.map(x=>[x,x]),'ทุกกลุ่ม');if(scopes.includes(old))$('form-scope').value=old;
 const index=formIndexFor(snap);if(!index){root.append(note('ต้องเลือกชุดตาราง ESPN ที่ระบุฤดูกาลและเวลาตรวจชัดเจน','notice'));return}
 const rs=v13FormTable(index,snap,view,n,$('form-scope').value,$('form-query').value);
 root.append(note('ฟอร์มย้อนหลัง '+n+' นัด · เวลาเริ่มแมตช์ก่อนเวลาตรวจชุดตาราง '+snap.t.checkedAt+' · '+view+' · ไม่ใช่ตารางคะแนนทางการ · เหย้า/เยือนต้องมีหลักฐานต้นทาง'),note('แมตช์ผูกคีย์ฤดูกาล '+index.candidates+' · ผ่านเกณฑ์ '+index.accepted+' · ทีมที่มีครบ '+rs.filter(r=>r.complete).length+'/'+rs.length+' · อันดับฟอร์มแยกกลุ่ม เฉพาะทีมที่ครบจำนวนแมตช์ · คิด 3/1/0 คะแนน ไม่รวมบทลงโทษ · ผลจากคลังปัจจุบัน ไม่รับรองว่าทราบผลแล้ว ณ เวลาตรวจตาราง · ฟอร์มเรียงล่าสุดก่อน'));
 const headers=['อันดับฟอร์ม','ทีม','กลุ่ม','อันดับลีก','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนนฟอร์ม','ฟอร์มล่าสุด','สถานะ'],cells=rs.map(r=>[r.formRank,r.name,r.scope,r.rank,r.n,r.n?r.w:null,r.n?r.d:null,r.n?r.l:null,r.gf,r.ga,r.gd,r.formPoints,r.sequence,r.complete?'ครบ '+n:'ไม่ครบ '+r.n+'/'+n]);
 root.append(rs.length?table(headers,cells.map((r,i)=>r.map((v,j)=>j===1?clubLink(snap,rs[i].key,v,view):v))):note('ไม่พบทีมที่มีรหัสยืนยันตามตัวกรอง'));
 exportRows($('export-main'),'rallybook-football-form.csv',headers,cells,[['ลีก',entry.name],['ฤดูกาล',v13Feed(snap.t).season],['เวลาตรวจ',snap.t.checkedAt],['มุมมอง',view],['ย้อนหลัง',n]]);
 }
 function compareChart(series,mode,names){
 const field=mode==='points'?'points':'rank',shown=series.slice(-26),values=shown.flatMap(r=>[r.a?.[field],r.b?.[field]]).filter(Number.isFinite);
 if(!values.length)return note('ยังไม่มีข้อมูลกราฟที่ยืนยันได้');
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),w=Math.max(640,shown.length*76+70),h=280,points=field==='points',max=Math.max(points?1:2,...values),min=points?Math.min(0,...values):1;
 const node=(tag,attrs,txt,parent=svg)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!=null)n.textContent=txt;parent.append(n);return n};
 svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.setAttribute('class','history-chart');svg.setAttribute('role','img');svg.setAttribute('aria-label','เปรียบเทียบ '+names.join(' และ ')+' '+field);
 const x=i=>52+i*(w-92)/Math.max(1,shown.length-1),y=v=>35+(points?max-v:v-min)/(max-min)*185;
 for(const v of [...new Set([min,Math.round((min+max)/2),max])]){node('line',{x1:45,y1:y(v),x2:w-25,y2:y(v),stroke:'#d6e0e8'});node('text',{x:38,y:y(v)+4,'text-anchor':'end','font-size':12},v)}
 shown.forEach((r,i)=>node('text',{x:x(i),y:250,'text-anchor':'middle','font-size':11},r.week.slice(5)));
 for(const [side,color,offset] of [['a','#164d86',-10],['b','#a04a12',17]]){let prev=null;shown.forEach((r,i)=>{const v=r[side]?.[field];if(!Number.isFinite(v)){prev=null;return}const px=x(i),py=y(v);if(prev&&v13DateAdd(prev.week,7)===r.week)node('line',{x1:prev.x,y1:prev.y,x2:px,y2:py,stroke:color,'stroke-width':2});const dot=node('circle',{cx:px,cy:py,r:side==='a'?5:3,fill:color});node('title',{},names[side==='a'?0:1]+' · '+r.week+' · '+v,dot);node('text',{x:px,y:py+offset,'text-anchor':'middle','font-size':12,'font-weight':700,fill:color},v);prev={x:px,y:py,week:r.week}})}
 const wrap=el('div',null,'scroll');wrap.append(svg);return wrap;
}
 function compareBars(m){
 const root=el('div',null,'compare-bars');
 for(const [label,key] of [['ชนะ %','winPct'],['เสมอ %','drawPct'],['แพ้ %','lossPct'],['ประตูได้','gf'],['ประตูเสีย','ga']]){
  const row=el('div',null,'compare-bar-row'),bars=el('div'),max=key.endsWith('Pct')?100:Math.max(1,m.a[key]??0,m.b[key]??0);
  row.append(el('b',label),bars);
  for(const [team,color] of [[m.a,'#9cc8ef'],[m.b,'#f6c39d']]){const track=el('div',null,'compare-bar-track'),fill=el('div',null,'compare-bar-fill'),v=team[key];fill.style.width=(v==null?0:v/max*100)+'%';fill.style.background=color;track.append(fill,el('span',team.name+' · '+(v==null?'—':key.endsWith('Pct')?v.toFixed(2)+'%':v),'compare-bar-number'));bars.append(track)}root.append(row);
 }return root;
}
 function showCompare(snap){
 const root=$('content'),view=$('view').value,n=Number($('compare-limit').value),oldA=$('compare-a').value,oldB=$('compare-b').value,teams=[...v13HistoryRows(snap,'overall').values()].sort((a,b)=>String(a.name).localeCompare(String(b.name)));
 const opts=teams.map(r=>[r.key,r.name+' · '+r.scope]);options('compare-a',opts,'เลือกทีม A');options('compare-b',opts,'เลือกทีม B');
 if(teams.length)$('compare-a').value=teams.some(r=>r.key===oldA)?oldA:teams[0].key;
 if(teams.length>1)$('compare-b').value=teams.some(r=>r.key===oldB)?oldB:teams.find(r=>r.key!==$('compare-a').value).key;
 const a=$('compare-a').value,b=$('compare-b').value,index=formIndexFor(snap),m=v13CompareTeams(index,snap,a,b,view,n);
 if(!m){root.append(note('เลือกสองทีมต่างกันจากชุดตารางที่มีรหัสทีมและฤดูกาลยืนยัน','notice'));return}
 root.append(note('ฟอร์ม '+n+' นัด · '+view+' · คีย์ลีกฤดูกาลเดียวกัน · เวลาเริ่มก่อน '+snap.t.checkedAt+' · ผลจากคลังปัจจุบัน · ไม่ใช่การทำนายผล'));
 const profiles=el('p');profiles.append(clubLink(snap,a,'Team Profile A · '+m.a.name,view),document.createTextNode(' | '),clubLink(snap,b,'Team Profile B · '+m.b.name,view));root.append(profiles);
 const headers=['สถิติ',m.a.name,m.b.name],pct=v=>v===null?null:v.toFixed(2)+'%',cells=[['กลุ่ม',m.a.scope,m.b.scope],['อันดับลีก (รวม)',m.a.rank,m.b.rank],['แมตช์ที่ใช้',m.a.count,m.b.count],['ชนะ',m.a.count?m.a.w:null,m.b.count?m.b.w:null],['เสมอ',m.a.count?m.a.d:null,m.b.count?m.b.d:null],['แพ้',m.a.count?m.a.l:null,m.b.count?m.b.l:null],['ชนะ %',pct(m.a.winPct),pct(m.b.winPct)],['เสมอ %',pct(m.a.drawPct),pct(m.b.drawPct)],['แพ้ %',pct(m.a.lossPct),pct(m.b.lossPct)],['ประตูได้',m.a.gf,m.b.gf],['ประตูเสีย',m.a.ga,m.b.ga],['คะแนนฟอร์ม',m.a.points,m.b.points]];
 if(!m.a.complete||!m.b.complete)root.append(note('ข้อมูลฟอร์มไม่ครบตามจำนวนที่เลือกอย่างน้อยหนึ่งทีม · จำนวนแมตช์อาจต่างกัน','notice'));
 root.append(table(headers,cells),compareBars(m));
 exportRows($('export-main'),'rallybook-football-team-compare.csv',headers,cells,[['ลีก',entry.name],['ฤดูกาล',v13Feed(snap.t).season],['เวลาตรวจ',snap.t.checkedAt],['มุมมอง',view],['ย้อนหลัง',n],['รหัส A',a],['รหัส B',b]]);
 root.append(el('h3','กราฟเปรียบเทียบรายสัปดาห์','section-gap'));
 if(m.sameScope){const series=v13AlignWeeks(v13WeeklyHistory(entry,snap,view,a),v13WeeklyHistory(entry,snap,view,b));root.append(note('A สีน้ำเงิน · B สีส้ม · ไม่ลากเส้นข้ามสัปดาห์ที่ขาดข้อมูล'),compareChart(series,$('compare-chart').value,[m.a.name,m.b.name]))}else root.append(note('ทีมอยู่คนละกลุ่ม ไม่เปรียบเทียบอันดับหรือคะแนนบนกราฟเดียวกัน','notice'));
 root.append(el('h3','Head-to-Head · '+m.a.name+' vs '+m.b.name,'section-gap'),note('เฉพาะลีกและฤดูกาลที่เลือก · ทุกสนาม · จากมุมมองทีม A · พบ '+m.h2hTotal+' นัด แสดงล่าสุดไม่เกิน '+n));
 const hh=['วันที่ไทย','ทีม A','สกอร์','ทีม B','ผล A','สนาม A','Match'],hr=m.h2h.map(r=>[r.date,m.a.name,r.gf+' : '+r.ga,m.b.name,r.result,r.venue,link('Match →','sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id}))]);
 root.append(hr.length?table(hh,hr):note('ยังไม่พบ H2H ที่ผ่านเกณฑ์ในฤดูกาลนี้'));
 exportRows($('export-series'),'rallybook-football-h2h.csv',['วันที่ไทย','Match ID','ทีม A','ได้','เสีย','ทีม B','ผล A','สนาม A'],m.h2h.map(r=>[r.date,r.id,m.a.name,r.gf,r.ga,m.b.name,r.result,r.venue]),[['ลีก',entry.name],['ฤดูกาล',v13Feed(snap.t).season],['เวลาตรวจ',snap.t.checkedAt]]);
 $('export-series').textContent='ส่งออก H2H CSV';
 }
 async function loadSquads(){
 if(rosterState==='loading')return;rosterState='loading';const req=++rosterRequest;
 try{const data=await RallybookHubCore.get('football-rosters.json.gz');if(req!==rosterRequest)return;if(!data?.teams||typeof data.teams!=='object'||Array.isArray(data.teams))throw Error('invalid roster');rosterDirectory=footballPlayerDirectory(archiveTables,data);rosterState='ready'}
 catch{if(req!==rosterRequest)return;rosterState='failed'}
 if(tab==='players')render();
}
 function playerModelFor(snap){const index=formIndexFor(snap);if(!playerCache||playerCache.index!==index||playerCache.snap!==snap?.t){playerCache={index,snap:snap?.t,model:v13PlayerModel(index,snap,footballExplicitPlayerStats)}}return playerCache.model}
 function showPlayers(snap){
 const root=$('content'),feed=v13Feed(snap?.t),mode=$('player-mode').value,old=$('player-club').value,query=$('player-query').value,sort=$('player-sort').value,oldDetail=$('player-detail').value;
 $('player-sort').disabled=mode==='squad';$('player-detail').disabled=mode==='squad';
 if(!feed){root.append(note('เลือกชุดตาราง ESPN ที่มีฤดูกาลชัดเจนก่อน','notice'));return}
 const clubs=[...v13HistoryRows(snap,'overall').values()].sort((a,b)=>String(a.name).localeCompare(String(b.name)));
 options('player-club',clubs.map(c=>[c.key,c.name]),'ทุกทีม');if(clubs.some(c=>c.key===old))$('player-club').value=old;const club=$('player-club').value;
 if(mode==='squad'){
  options('player-detail',[],'เลือกผู้เล่น');
  root.append(note('รายชื่อผู้เล่นล่าสุดจากต้นทาง · ไม่ใช่รายชื่อย้อนหลังของฤดูกาลที่เลือก · ไม่ใช้เป็นหลักฐานการลงสนาม'));
  if(rosterState==='idle')loadSquads();
  if(rosterState==='loading'){root.append(note('กำลังโหลดรายชื่อผู้เล่น…'));return}
  if(rosterState==='failed'){const b=el('button','ลองโหลดรายชื่อใหม่');b.type='button';b.onclick=()=>{loadSquads();render()};root.append(note('โหลดรายชื่อไม่สำเร็จ','notice'),b);return}
  const rs=v13SquadRows(rosterDirectory||[],snap,club,query),all=v13SquadRows(rosterDirectory||[],snap),heads=['นักฟุตบอล','ทีม','รหัสผู้เล่น','เบอร์','ตำแหน่ง','สัญชาติ','เกิด','ส่วนสูง','น้ำหนัก','เวลาตรวจ'],cells=rs.map(p=>[p.name,p.club,p.id,p.jersey,p.position,p.nationality,p.dateOfBirth,p.height,p.weight,p.checkedAt]);
  root.append(note('พบรายชื่อใน '+new Set(all.map(p=>p.clubKey)).size+'/'+clubs.length+' ทีมที่มีรหัสยืนยัน · ตรงตัวกรอง '+rs.length+' รายการ · แสดงไม่เกิน 100 รายการ ส่งออกได้ทั้งหมด'));
  root.append(rs.length?table(heads,cells.slice(0,100).map((r,i)=>r.map((v,j)=>j===1?clubLink(snap,rs[i].clubKey,v):v))):note('ไม่พบรายชื่อที่จับคู่รหัสและลีกได้'));
  exportRows($('export-main'),'rallybook-football-squad.csv',heads,cells,[['ลีก',entry.name],['คีย์ต้นทาง',feed.league],['ประเภท','รายชื่อล่าสุด ไม่ใช่รายชื่อย้อนหลัง']]);return;
 }
 const model=playerModelFor(snap);if(!model){root.append(note('ไม่มีคลังแมตช์ที่ผูกฤดูกาลและเวลาตรวจได้','notice'));return}
 const cov=[...model.clubs.values()].filter(c=>!club||c.key===club),eligible=cov.reduce((s,c)=>s+c.eligible,0),lineups=cov.reduce((s,c)=>s+c.lineups,0),rs=v13PlayerFilter(model,club,query,sort);
 root.append(note('ฤดูกาล '+feed.season+' · แมตช์เริ่มก่อน '+snap.t.checkedAt+' · ทุกสนาม · สถิติที่มีหลักฐานในคลังปัจจุบัน ไม่ใช่ตารางดาวซัลโวทางการ · ผู้เล่นแยกตามสโมสร ไม่รวมข้ามทีม'),note('ชุดรายชื่อทีมต่อแมตช์ที่ผ่านการตรวจ '+lineups+'/'+eligible+' · '+(eligible?(100*lineups/eligible).toFixed(2)+'%':'—')+' ของแมตช์ที่ผ่านเกณฑ์ในคลัง ไม่ใช่ความครอบคลุมทั้งลีก · — = ไม่มีหลักฐาน ไม่ใช่ 0 · ตัวเลขในวงเล็บ = จำนวนแมตช์ที่มีค่าสถิติ / จำนวนแมตช์ที่พบชื่อ'));
 const heads=['นักฟุตบอล','ทีม','รหัสผู้เล่น','พบชื่อ','รายชื่อทีม/แมตช์ทีม',...V13_PLAYER_METRICS.map(x=>x[1])],fmt=(p,k)=>p.metrics[k].total===null?'—':p.metrics[k].total+' ('+p.metrics[k].known+'/'+p.listed+')',cells=rs.map(p=>[p.name,p.club,p.id,p.listed,p.teamLineups+'/'+p.teamMatches,...V13_PLAYER_METRICS.map(([k])=>fmt(p,k))]);
 root.append(note('พบ '+rs.length+' รายการผู้เล่น-ทีม · เรียงยอดที่มีหลักฐาน ไม่จัดอันดับทางการ · แสดงไม่เกิน 100 รายการ ส่งออกได้ทั้งหมด'));
 const displayed=rs.slice(0,100);
 root.append(rs.length?table(heads,cells.slice(0,100).map((r,i)=>r.map((v,j)=>{const p=displayed[i];if(j===1)return clubLink(snap,p.clubKey,v);if(j!==0)return v;const b=el('button',v);b.type='button';b.onclick=()=>{$('player-detail').value=p.key;render()};return b}))):note('ยังไม่พบข้อมูลผู้เล่นที่ผ่านการตรวจในฤดูกาลนี้'));
 const csvHeads=['นักฟุตบอล','ทีม','รหัสผู้เล่น','รหัสทีม','พบชื่อ','รายชื่อทีมที่ผ่าน','แมตช์ทีมในคลัง',...V13_PLAYER_METRICS.flatMap(([k,l])=>[l,l+' จำนวนแมตช์ที่มีข้อมูล'])];
 exportRows($('export-main'),'rallybook-football-player-stats.csv',csvHeads,rs.map(p=>[p.name,p.club,p.id,p.clubKey,p.listed,p.teamLineups,p.teamMatches,...V13_PLAYER_METRICS.flatMap(([k])=>[p.metrics[k].total,p.metrics[k].known])]),[['ลีก',entry.name],['ฤดูกาล',feed.season],['เวลาตรวจตาราง',snap.t.checkedAt],['ประเภท','ยอดจากข้อมูลที่มีหลักฐาน']]);
 options('player-detail',rs.map(p=>[p.key,p.name+' · '+p.club]),'เลือกผู้เล่น');if(rs.some(p=>p.key===oldDetail))$('player-detail').value=oldDetail;
 const selected=rs.find(p=>p.key===$('player-detail').value);if(!selected)return;
 root.append(el('h3',selected.name+' · '+selected.club,'section-gap'),note('รหัส '+selected.id+' · พบชื่อ '+selected.listed+' นัด · ตัวจริง '+selected.rows.filter(r=>r.role==='starter').length+' · รายชื่อสำรอง '+selected.rows.filter(r=>r.role==='bench').length+' · สำรองไม่ได้แปลว่าลงสนาม'));
 const detailHeads=['วันที่','คู่แข่ง','สถานะรายชื่อ',...V13_PLAYER_METRICS.map(x=>x[1]),'Match'],detailVals=r=>[r.date,r.opponent,r.role,...V13_PLAYER_METRICS.map(([k])=>k==='appearances'?(typeof r.stats.played==='boolean'?Number(r.stats.played):null):r.stats[k])];
 root.append(table(detailHeads,selected.rows.slice(0,100).map(r=>[...detailVals(r),link('Match →','sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id}))])));
 exportRows($('export-series'),'rallybook-football-player-history.csv',detailHeads,selected.rows.map(r=>[...detailVals(r),r.id]),[['ลีก',entry.name],['ฤดูกาล',feed.season],['นักฟุตบอล',selected.name],['รหัสผู้เล่น',selected.id],['รหัสทีม',selected.clubKey]]);
 $('export-series').textContent='ส่งออกประวัติผู้เล่น CSV';
 }
 function playerChart(series,metric,names){
 const values=series.flatMap(r=>[r.av,r.bv]).filter(Number.isFinite);if(!values.length)return note('ยังไม่มีค่าสถิติที่ยืนยันได้สำหรับกราฟนี้');
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),w=Math.max(640,series.length*72+80),h=270,max=Math.max(1,...values),step=(w-86)/Math.max(1,series.length),x=i=>48+(i+.5)*step,y=v=>35+(max-v)/max*180;
 const node=(tag,attrs,txt,parent=svg)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!=null)n.textContent=txt;parent.append(n);return n};
 svg.setAttribute('viewBox','0 0 '+w+' '+h);svg.setAttribute('class','history-chart');svg.setAttribute('role','img');svg.setAttribute('aria-label','เปรียบเทียบ '+metric+' ของ '+names.join(' และ ')+' ตามลำดับแมตช์ที่พบชื่อ');
 for(const v of [...new Set([0,Math.round(max/2),max])]){node('line',{x1:44,y1:y(v),x2:w-20,y2:y(v),stroke:'#d6e0e8'});node('text',{x:38,y:y(v)+4,'text-anchor':'end','font-size':12},v)}
 series.forEach((r,i)=>{const px=x(i);node('text',{x:px,y:246,'text-anchor':'middle','font-size':11},r.offset===1?'ล่าสุด':'-'+(r.offset-1));
 for(const [side,v,color,shift] of [['a',r.av,'#164d86',-step*.19],['b',r.bv,'#a04a12',step*.19]]){
  if(v===null){node('text',{x:px+shift,y:207,'text-anchor':'middle','font-size':12,fill:color},'—');continue}
  const bw=Math.min(18,step*.32),bar=node('rect',{x:px+shift-bw/2,y:y(v),width:bw,height:Math.max(1,215-y(v)),fill:color,rx:2});
  node('title',{},names[side==='a'?0:1]+' · '+r[side].date+' · '+(r[side].opponent??'')+' · '+v,bar);node('text',{x:px+shift,y:y(v)-7,'text-anchor':'middle','font-size':12,'font-weight':700,fill:color},v);
 }});
 const wrap=el('div',null,'scroll');wrap.append(svg);return wrap;
}
 function showAnalytics(snap){
 const root=$('content'),feed=v13Feed(snap?.t),model=playerModelFor(snap);
 if(!feed||!model){root.append(note('เลือกชุดตาราง ESPN ที่มีฤดูกาลและคลังแมตช์ยืนยันก่อน','notice'));return}
 const choose=(side,exclude='')=>{const id='analytics-'+side,old=$(id).value,rs=v13PlayerFilter(model,'',$('analytics-query-'+side).value,'goals').filter(p=>p.key!==exclude);
 options(id,rs.map(p=>[p.key,p.name+' · '+p.club+' · ID '+p.id]),'เลือกผู้เล่น '+side.toUpperCase());if(rs.some(p=>p.key===old))$(id).value=old;else if(rs.length)$(id).value=rs[0].key;return $(id).value};
 const a=choose('a'),b=choose('b',a),limit=$('analytics-limit').value,m=v13PlayerCompare(model,a,b,limit);
 if(!m){root.append(note('ต้องมีผู้เล่นสองรายการที่แตกต่างกันและมีหลักฐานในฤดูกาลนี้','notice'));return}
 const name=x=>x.player.name+' · '+x.player.club,fmt=(x,k)=>x.metrics[k].total===null?'—':x.metrics[k].total+' ('+x.metrics[k].known+'/'+x.rows.length+')',rate=(x,k)=>x.rates[k].per90===null?'—':x.rates[k].per90.toFixed(2),sample=(x,k)=>x.rates[k].known+' นัด / '+x.rates[k].minutes+' นาที';
 root.append(note('ลีก '+entry.name+' · ฤดูกาล '+feed.season+' · ทุกสนาม · เฉพาะแมตช์ที่พบชื่อในรายชื่อทีมและเริ่มก่อน '+snap.t.checkedAt+' · ไม่ใช่จำนวนแมตช์ที่ลงสนามจริง'),note('สถิติในวงเล็บ = จำนวนแมตช์ที่มีค่า / จำนวนแมตช์ที่พบชื่อ · — = ไม่ทราบ · ต่อ 90 นาทีใช้เฉพาะแมตช์ที่มีทั้งค่าสถิติและนาทีมากกว่า 0'));
 if(!m.a.complete||!m.b.complete)root.append(note('จำนวนแมตช์ที่พบชื่อไม่ครบช่วงที่เลือกอย่างน้อยหนึ่งคน','notice'));
 const heads=['สถิติ',name(m.a),name(m.b)],cells=[['รหัสผู้เล่น',m.a.player.id,m.b.player.id],['จำนวนแมตช์ที่พบชื่อ',m.a.rows.length,m.b.rows.length],['ตัวจริง',m.a.starts,m.b.starts],['รายชื่อสำรอง',m.a.bench,m.b.bench],...V13_PLAYER_METRICS.map(([k,l])=>[l,fmt(m.a,k),fmt(m.b,k)]),['ประตู / 90 นาที',rate(m.a,'goals'),rate(m.b,'goals')],['หลักฐานประตู / 90',sample(m.a,'goals'),sample(m.b,'goals')],['แอสซิสต์ / 90 นาที',rate(m.a,'assists'),rate(m.b,'assists')],['หลักฐานแอสซิสต์ / 90',sample(m.a,'assists'),sample(m.b,'assists')]];
 root.append(table(heads,cells));
 const profiles=el('p');profiles.append(clubLink(snap,m.a.player.clubKey,'Team A · '+m.a.player.club),document.createTextNode(' | '),clubLink(snap,m.b.player.clubKey,'Team B · '+m.b.player.club));root.append(profiles);
 const meta=[['ลีก',entry.name],['ฤดูกาล',feed.season],['เวลาตรวจตาราง',snap.t.checkedAt],['ช่วง',limit],['รหัสผู้เล่น A',m.a.player.id],['รหัสทีม A',m.a.player.clubKey],['รหัสผู้เล่น B',m.b.player.id],['รหัสทีม B',m.b.player.clubKey]];
 exportRows($('export-main'),'rallybook-football-player-compare.csv',heads,cells,meta);
 const metric=$('analytics-metric').value,series=v13PlayerSeries(m.a,m.b,metric);
 root.append(el('h3','กราฟ '+(V13_PLAYER_METRICS.find(x=>x[0]===metric)?.[1]??metric)+' รายแมตช์','section-gap'),note('A น้ำเงิน · B ส้ม · แกน X = ลำดับย้อนหลังของแต่ละคน ไม่ใช่วันเดียวกัน · กราฟล่าสุดไม่เกิน 25 นัด · ไม่เติมค่าที่หาย'),playerChart(series,metric,[name(m.a),name(m.b)]));
 const detailHeads=['ผู้เล่น','ทีม','วันที่ไทย','คู่แข่ง','สถานะรายชื่อ',...V13_PLAYER_METRICS.map(x=>x[1]),'Match ID'];
 const details=[...['a','b'].flatMap(side=>m[side].rows.map(r=>({side,p:m[side].player,r})))],vals=({p,r})=>[p.name,p.club,r.date,r.opponent,r.role,...V13_PLAYER_METRICS.map(([k])=>k==='appearances'?(typeof r.stats.played==='boolean'?Number(r.stats.played):null):r.stats[k]),r.id];
 for(const side of ['a','b']){const ds=details.filter(d=>d.side===side);root.append(el('h3','ประวัติ '+name(m[side]),'section-gap'),table(detailHeads,ds.slice(0,100).map(d=>[...vals(d).slice(0,-1),link('Match →','sports-match.html?'+new URLSearchParams({sport:'football',date:d.r.date,id:d.r.id}))])));}
 exportRows($('export-series'),'rallybook-football-player-compare-matches.csv',['ฝั่ง','รหัสผู้เล่น','รหัสทีม',...detailHeads],details.map(d=>[d.side.toUpperCase(),d.p.id,d.p.clubKey,...vals(d)]),meta);
 $('export-series').textContent='ส่งออกประวัติ A/B CSV';
 }
 function careerModelsFor(snap){
 const feed=v13Feed(snap?.t);if(!feed)return null;
 if(careerCache?.entry===entry&&careerCache.feed===feed.league)return careerCache;
 const chosen=v13CareerSnapshots(entry,snap),idx=archiveIndexFor(),models=chosen.snapshots.map(s=>({season:v13Feed(s.t).season,snap:s,model:v13PlayerModel(v13FormIndex(archiveMatches,s,footballVerifiedVenue,Date.now(),idx),s,footballExplicitPlayerStats)}));
 careerCache={entry,feed:feed.league,chosen,models,directory:v13CareerDirectory(models)};return careerCache;
}
 function careerChart(rows,metric){
 const values=rows.map(r=>v13CareerValue(r,metric)),known=values.filter(Number.isFinite);if(!known.length)return note('ยังไม่มีหลักฐานสำหรับกราฟนี้');
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),w=Math.max(440,rows.length*100+70),max=Math.max(...known,1),step=(w-70)/rows.length,y=v=>36+(max-v)/max*165;
 const node=(tag,attrs,txt,parent=svg)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(txt!=null)n.textContent=txt;parent.append(n);return n};
 svg.setAttribute('viewBox','0 0 '+w+' 250');svg.setAttribute('class','history-chart');svg.setAttribute('role','img');svg.setAttribute('aria-label','กราฟผลงานตามฤดูกาลที่มีหลักฐาน');
 const rate=metric.endsWith('90'),fmt=v=>rate?v.toFixed(2):String(v);
 for(const v of [...new Set([0,rate?max/2:Math.round(max/2),max])]){node('line',{x1:48,y1:y(v),x2:w-12,y2:y(v),stroke:'#d6e0e8'});node('text',{x:43,y:y(v)+4,'text-anchor':'end','font-size':11},fmt(v))}
 rows.forEach((r,i)=>{const x=50+(i+.5)*step,v=values[i];node('text',{x,y:230,'text-anchor':'middle','font-size':12},r.season);
 if(v===null){node('text',{x,y:193,'text-anchor':'middle','font-size':13},'—');return}
 const bar=node('rect',{x:x-18,y:y(v),width:36,height:Math.max(1,201-y(v)),fill:'#164d86',rx:3});node('title',{},r.season+' · '+fmt(v)+' · '+r.combined.rows.length+' รายชื่อแมตช์',bar);node('text',{x,y:y(v)-8,'text-anchor':'middle','font-size':12,'font-weight':700,fill:'#164d86'},fmt(v));
 });
 const wrap=el('div',null,'scroll');wrap.append(svg);return wrap;
 }
 function showCareer(snap){
 const root=$('content'),cache=careerModelsFor(snap);if(!cache){root.append(note('เลือกชุดตาราง ESPN ที่ระบุฤดูกาลชัดเจนก่อน','notice'));return}
 const {chosen,models,directory}=cache,q=$('career-query').value.trim().toLocaleLowerCase(),old=$('career-player').value,people=directory.filter(p=>!q||[p.name,p.id,...p.clubs].some(v=>String(v??'').toLocaleLowerCase().includes(q)));
 options('career-player',people.map(p=>[p.id,p.name+' · ID '+p.id+' · '+p.seasons.size+' ฤดูกาล']),'เลือกนักฟุตบอล');if(people.some(p=>p.id===old))$('career-player').value=old;else if(people.length)$('career-player').value=people[0].id;
 const person=people.find(p=>p.id===$('career-player').value);
 root.append(note('ประวัติจากคีย์ลีก '+cache.feed+' · ใช้ชุดตารางล่าสุดที่ไม่กำกวมของแต่ละฤดูกาล สูงสุด 8 ฤดูกาล · ไม่ใช่ประวัติอาชีพครบทุกลีก'),note('พบ '+models.length+' ฤดูกาลที่ใช้ตรวจได้ · '+directory.length+' รหัสผู้เล่น · ตัดชุดล่าสุดที่กำกวม '+chosen.ambiguous.length+' ฤดูกาล'+(chosen.ambiguous.length?' ('+chosen.ambiguous.join(', ')+')':'')+' · นอกช่วงแสดง '+chosen.omitted+' ฤดูกาล'));
 if(!person){options('career-a',[],'เลือกฤดูกาล');options('career-b',[],'เลือกฤดูกาล');root.append(note('ไม่พบผู้เล่นที่มีหลักฐานรายชื่อในแมตช์'));return}
 const rows=v13CareerHistory(models,person.id),available=rows.filter(r=>r.combined),seasons=available.map(r=>r.season).reverse(),select=(id,defaultValue)=>{const prior=$(id).value;options(id,seasons.map(s=>[s,s]),'เลือกฤดูกาล');$(id).value=seasons.includes(prior)?prior:defaultValue||'';return $(id).value},a=select('career-a',seasons[0]),b=select('career-b',seasons[1]);
 root.append(el('h3',person.name+' · ID '+person.id,'section-gap'),note('— = ไม่มีหลักฐาน ไม่ใช่ 0 · ยอดรวมเฉพาะแมตช์ที่พบชื่อ · รวมสโมสรภายในลีกเดียวกันเมื่อ Match ID ไม่ซ้ำ · ไม่ยืนยันวันที่ย้ายทีมจากการพบชื่อ'));
 const fmt=(w,k)=>!w||w.metrics[k].total===null?'—':w.metrics[k].total+' ('+w.metrics[k].known+'/'+w.rows.length+')',rate=(w,k)=>w?.rates[k].per90==null?'—':w.rates[k].per90.toFixed(2)+' ('+w.rates[k].known+' นัด / '+w.rates[k].minutes+' นาที)';
 const heads=['ฤดูกาล','สโมสรที่พบชื่อ','แมตช์ที่พบชื่อ',...V13_PLAYER_METRICS.map(x=>x[1]),'ประตู / 90','Assist / 90','เวลาตรวจตาราง'];
 const vals=r=>[r.season,r.clubs.map(c=>c.player.club).join(' / '),r.combined?.rows.length,...V13_PLAYER_METRICS.map(([k])=>fmt(r.combined,k)),rate(r.combined,'goals'),rate(r.combined,'assists'),r.snap.t.checkedAt];
 root.append(table(heads,rows.map(vals)));
 if(rows.some(r=>r.duplicate))root.append(note('พบ Match ID ซ้ำข้ามสโมสร: งดรวมยอดของฤดูกาลนั้น','notice'));
 const meta=[['ลีก',entry.name],['คีย์ลีก',cache.feed],['รหัสผู้เล่น',person.id],['ชื่อ',person.name]];
 const csvHeads=['ฤดูกาล','สโมสรที่พบชื่อ','แมตช์ที่พบชื่อ',...V13_PLAYER_METRICS.flatMap(([k,l])=>[l,l+' จำนวนแมตช์ที่มีข้อมูล']),'ประตู / 90','นาทีที่ใช้คำนวณประตู / 90','Assist / 90','นาทีที่ใช้คำนวณ Assist / 90','เวลาตรวจตาราง'];
 exportRows($('export-main'),'rallybook-football-player-seasons.csv',csvHeads,rows.map(r=>{const w=r.combined;return [r.season,r.clubs.map(c=>c.player.club).join(' / '),w?.rows.length,...V13_PLAYER_METRICS.flatMap(([k])=>[w?.metrics[k].total,w?.metrics[k].known]),w?.rates.goals.per90,w?.rates.goals.minutes,w?.rates.assists.per90,w?.rates.assists.minutes,r.snap.t.checkedAt]}),meta);
 const ra=rows.find(r=>r.season===a),rb=rows.find(r=>r.season===b);
 if(ra?.combined&&rb?.combined&&a!==b){
  const wa=ra.combined,wb=rb.combined,delta=(x,y)=>x==null||y==null?'—':(x-y>0?'+':'')+String(Math.round((x-y)*100)/100);
  root.append(el('h3','เปรียบเทียบฤดูกาล A/B','section-gap'),note('ผลต่าง A − B ของยอดที่มีหลักฐานเท่านั้น · จำนวนแมตช์และความครบถ้วนอาจไม่เท่ากัน'),table(['สถิติ',a,b,'ผลต่างยอดที่พบ'],[['พบชื่อ',wa.rows.length,wb.rows.length,delta(wa.rows.length,wb.rows.length)],...V13_PLAYER_METRICS.map(([k,l])=>[l,fmt(wa,k),fmt(wb,k),delta(wa.metrics[k].total,wb.metrics[k].total)]),['ประตู / 90',rate(wa,'goals'),rate(wb,'goals'),delta(wa.rates.goals.per90,wb.rates.goals.per90)],['Assist / 90',rate(wa,'assists'),rate(wb,'assists'),delta(wa.rates.assists.per90,wb.rates.assists.per90)]]));
 }else root.append(note('เลือกสองฤดูกาลที่มีหลักฐานและไม่ซ้ำกันเพื่อเปรียบเทียบ'));
 const metric=$('career-metric').value;root.append(el('h3','กราฟพัฒนาการตามฤดูกาล','section-gap'),careerChart(rows,metric));
 const clubs=rows.flatMap(r=>r.clubs.map(c=>({r,c}))),clubHeads=['ฤดูกาล','สโมสร','รหัสทีม','พบชื่อครั้งแรก','พบชื่อครั้งล่าสุด','แมตช์ที่พบชื่อ','ประตู','Assist','นาที'];
 const clubVals=({r,c})=>[r.season,c.player.club,c.player.clubKey,c.first,c.last,c.window.rows.length,fmt(c.window,'goals'),fmt(c.window,'assists'),fmt(c.window,'minutesPlayed')];
 root.append(el('h3','ประวัติสโมสรที่พบหลักฐาน','section-gap'),note('ช่วงวันที่คือวันที่พบชื่อในแมตช์ที่เก็บไว้ ไม่ใช่วันเซ็นสัญญาหรือวันย้ายทีม'),table(clubHeads,clubs.map(x=>{const v=clubVals(x);v[1]=clubLink(x.r.snap,x.c.player.clubKey,x.c.player.club);return v})));
 exportRows($('export-series'),'rallybook-football-player-clubs.csv',clubHeads,clubs.map(clubVals),meta);$('export-series').textContent='ส่งออกประวัติสโมสร CSV';
 }
 function showKeepers(snap){
 const root=$('content'),feed=v13Feed(snap?.t),model=playerModelFor(snap);
 if(!feed||!model){root.append(note('เลือกชุดตาราง ESPN ที่มีฤดูกาลและคลังแมตช์ยืนยันก่อน','notice'));return}
 const limit=$('keeper-limit').value,sort=$('keeper-sort').value,all=v13KeeperTable(model,limit,sort),rs=v13KeeperTable(model,limit,sort,$('keeper-query').value),total=all.reduce((s,w)=>s+w.rows.length,0);
 root.append(note('ลีก '+entry.name+' · ฤดูกาล '+feed.season+' · ทุกสนาม · เฉพาะตำแหน่ง G / GK / Goalkeeper ที่ต้นทางระบุในรายชื่อแมตช์ · ไม่ใช่อันดับผู้รักษาประตูทางการ'),note('พบ '+all.length+' ผู้รักษาประตู-สโมสร · '+total+' รายชื่อแมตช์ในช่วงที่เลือก · — = ไม่ทราบ · ไม่ใช้สกอร์ทีมแทนประตูเสียหรือ Clean Sheet รายบุคคล'));
 const coverage=V13_KEEPER_METRICS.map(([k,l])=>{const n=all.reduce((s,w)=>s+w.metrics[k].known,0);return [l,n,total,total?(100*n/total).toFixed(2)+'%':'—']});
 root.append(table(['คอลัมน์','แมตช์ที่มีค่า','แมตช์ที่พบชื่อ','Coverage ในตัวอย่าง'],coverage));
 const fmt=(w,k)=>w.metrics[k].total===null?'—':w.metrics[k].total+' ('+w.metrics[k].known+'/'+w.rows.length+')',pct=w=>w.savePct===null?'—':w.savePct.toFixed(2)+'%',ga=w=>w.conceded90===null?'—':w.conceded90.toFixed(2),name=w=>w.player.name+' · '+w.player.club;
 const heads=['ผู้รักษาประตู','ทีม','พบชื่อ','ลงสนาม (มีหลักฐาน)',...V13_KEEPER_METRICS.map(x=>x[1]),'Save %','Shots ที่ใช้คำนวณ','GA / 90','นาทีที่ใช้คำนวณ'];
 const vals=w=>[w.player.name,w.player.club,w.rows.length,w.appearances.total===null?'—':w.appearances.total+' ('+w.appearances.known+'/'+w.rows.length+')',...V13_KEEPER_METRICS.map(([k])=>fmt(w,k)),pct(w),w.saveSample.shots,ga(w),w.concededSample.minutes];
 root.append(note('Save % = Saves / Shots on target faced × 100 เฉพาะแมตช์ที่มีทั้งสองค่าและจำนวน Shots มากกว่า 0 · GA/90 ใช้ประตูเสียและนาทีของแมตช์เดียวกัน · เรียงยอดที่พบ ไม่จัดอันดับคุณภาพจากตัวอย่างต่างขนาด'));
 root.append(rs.length?table(heads,rs.slice(0,100).map(w=>{const r=vals(w);r[1]=clubLink(snap,w.player.clubKey,w.player.club);return r})):note('ไม่พบรายชื่อผู้รักษาประตูที่ผ่านเกณฑ์'));
 const meta=[['ลีก',entry.name],['ฤดูกาล',feed.season],['เวลาตรวจตาราง',snap.t.checkedAt],['ช่วง',limit]];
 const csvHeads=['ผู้รักษาประตู','ทีม','รหัสผู้เล่น','รหัสทีม','พบชื่อ','ลงสนาม','จำนวนแมตช์ที่ทราบการลงสนาม',...V13_KEEPER_METRICS.flatMap(([k,l])=>[l,l+' จำนวนแมตช์ที่มีข้อมูล']),'Save %','จำนวนแมตช์ที่ใช้คำนวณ Save %','Shots ที่ใช้คำนวณ','Saves ที่ใช้คำนวณ','GA / 90','จำนวนแมตช์ที่ใช้คำนวณ GA/90','นาทีที่ใช้คำนวณ','ประตูเสียที่ใช้คำนวณ'];
 exportRows($('export-main'),'rallybook-football-goalkeepers.csv',csvHeads,rs.map(w=>[w.player.name,w.player.club,w.player.id,w.player.clubKey,w.rows.length,w.appearances.total,w.appearances.known,...V13_KEEPER_METRICS.flatMap(([k])=>[w.metrics[k].total,w.metrics[k].known]),w.savePct,w.saveSample.matches,w.saveSample.shots,w.saveSample.saves,w.conceded90,w.concededSample.matches,w.concededSample.minutes,w.concededSample.goals]),meta);
 const choose=(id,exclude='')=>{const old=$(id).value,choices=rs.filter(w=>w.player.key!==exclude);options(id,choices.map(w=>[w.player.key,name(w)]),'เลือกผู้รักษาประตู');if(choices.some(w=>w.player.key===old))$(id).value=old;else if(choices.length)$(id).value=choices[0].player.key;return rs.find(w=>w.player.key===$(id).value)};
 const a=choose('keeper-a'),b=choose('keeper-b',a?.player.key);if(!a||!b)return;
 if(!a.complete||!b.complete)root.append(note('อย่างน้อยหนึ่งคนมีรายชื่อแมตช์ไม่ครบช่วงที่เลือก','notice'));
 root.append(el('h3','เปรียบเทียบผู้รักษาประตู A/B','section-gap'),table(['สถิติ',name(a),name(b)],[['พบชื่อ',a.rows.length,b.rows.length],...V13_KEEPER_METRICS.map(([k,l])=>[l,fmt(a,k),fmt(b,k)]),['Save %',pct(a),pct(b)],['Shots ที่ใช้คำนวณ',a.saveSample.shots,b.saveSample.shots],['GA / 90',ga(a),ga(b)],['นาทีที่ใช้คำนวณ',a.concededSample.minutes,b.concededSample.minutes]]));
 const metric=$('keeper-metric').value;
 root.append(note('กราฟย้อนหลังสูงสุด 25 แมตช์ที่พบชื่อ · A น้ำเงิน / B ส้ม · แกน X เป็นลำดับย้อนหลัง ไม่ใช่วันที่ตรงกัน'),playerChart(v13KeeperSeries(a,b,metric),metric,[name(a),name(b)]));
 const details=[...['A','B'].flatMap((side,i)=>(i?b:a).rows.map(r=>({side,w:i?b:a,r})))],dh=['ฝั่ง','ผู้รักษาประตู','รหัสผู้เล่น','รหัสทีม','วันที่','คู่แข่ง',...V13_KEEPER_METRICS.map(x=>x[1]),'Match ID'],dv=({side,w,r})=>[side,w.player.name,w.player.id,w.player.clubKey,r.date,r.opponent,...V13_KEEPER_METRICS.map(([k])=>r.keeper[k]),r.id];
 root.append(el('h3','ประวัติแมตช์ A/B','section-gap'),table(dh,details.slice(0,100).map(d=>[...dv(d).slice(0,-1),link('Match →','sports-match.html?'+new URLSearchParams({sport:'football',date:d.r.date,id:d.r.id}))])));
 exportRows($('export-series'),'rallybook-football-goalkeeper-matches.csv',dh,details.map(dv),meta);$('export-series').textContent='ส่งออกประวัติ GK A/B CSV';
 }
 let qualityData=null,qualityState='idle',qualityRequest=0;
 async function loadQuality(){
 const id=++qualityRequest;qualityState='loading';if(tab==='quality')render();
 try{const d=await RallybookHubCore.get('sports-detail/football/daily-league-quality.json.gz');if(d?.schema!==1||d.sport!=='football'||d.target!==90||!Array.isArray(d.days)||!d.days.every(x=>v13Day(x.date)))throw Error('invalid report');if(id!==qualityRequest)return;qualityData=d;qualityState='ready'}
 catch{if(id!==qualityRequest)return;qualityState='failed'}if(tab==='quality')render();
 }
 function showQuality(){
 const root=$('content');
 if(qualityState==='idle'){void loadQuality();return}
 if(qualityState==='loading')root.append(note('กำลังโหลดรายงานตรวจสอบ…'));
 if(qualityState==='failed')root.append(note('โหลดรายงานไม่สำเร็จ'+(qualityData?' · แสดงรายงานเดิม':' · ยังไม่มีรายงานที่เผยแพร่'),'notice'));
 if(!qualityData)return;
 const d=qualityData,old=$('quality-day').value,dates=d.days.map(x=>[x.date,x.date]);options('quality-day',dates,'เลือกวันที่');$('quality-day').value=dates.some(x=>x[0]===old)?old:dates.find(x=>x[0]===v13ThaiDate(Date.now()))?.[0]||dates[0]?.[0]||'';
 const day=d.days.find(x=>x.date===$('quality-day').value),fresh=v14Freshness(d.checkedAt);
 root.append(note('รายงานทุกประเทศ/ลีกจากป้ายชื่อในรายการรายวัน ไม่จำกัดลีกที่เลือกด้านซ้าย · เวลาไทย · เป้าหมาย 90% ต่อคอลัมน์ · ไม่ใช่ความครบถ้วนเทียบปฏิทินทางการ'),note('เวลาสร้างรายงาน: '+v13Text(d.checkedAt)+' · '+({fresh:'ภายใน 1 ชั่วโมง',stale:'เกิน 1 ชั่วโมง',future:'เวลาอยู่ในอนาคต',unknown:'ไม่ทราบเวลา'}[fresh]),fresh==='fresh'?'muted':'notice'),link('เปิด Coverage Center เดิม / รายละเอียดการดึงข้อมูล','football.html#football-coverage-center'));
 if(day?.status!=='observed'){options('quality-column',[],'ไม่มีข้อมูล');root.append(note('ไม่มีรายงานที่อ่านได้สำหรับวันที่เลือก · ไม่ถือว่า Coverage 0%','notice'));return}
 const cols=Object.entries(day.columns||{}).map(([k,v])=>({k,m:v14QualityMetric(v)})).filter(x=>x.m).sort((a,b)=>b.m.needed-a.m.needed||a.k.localeCompare(b.k)),prev=$('quality-column').value;
 options('quality-column',cols.map(x=>[x.k,x.k]),'เลือกคอลัมน์');$('quality-column').value=cols.some(x=>x.k===prev)?prev:cols[0]?.k||'';
 const col=$('quality-column').value,fmt=m=>m?m.percent.toFixed(2)+'%':'—',status=m=>m?m.pass?'ผ่าน':'ต่ำกว่าเป้า':'ไม่มีตัวหาร',v=m=>m?[m.eligible,m.available,m.missing,fmt(m),m.needed,status(m)]:['—','—','—','—','—','ไม่มีตัวหาร'];
 const f=day.freshness||{},stamp=v14Freshness(day.attemptedAt);
 root.append(table(['รายการ','จำนวน / สถานะ'],[['จำนวนแถวต้นทาง',day.inputRows],['แถวเข้าเกณฑ์',day.evaluatedRows],['แถวซ้ำ / ไม่เข้าเกณฑ์',day.excludedRows],['กลุ่มประเทศ/ลีกที่พบ',day.leagues.length],['คอลัมน์ถึง 90%',cols.filter(x=>x.m.pass).length+' / '+cols.length],['พยายามดึงข้อมูลล่าสุด',day.attemptedAt],['ความสดของเวลาพยายามดึง',stamp],['สถานะการเชื่อมต่อ',day.connectionStatus],['แถวตรวจภายใน 1 ชม. ณ เวลารายงาน',f.fresh??0],['แถวเกิน 1 ชม.',f.stale??0],['แถวไม่ทราบเวลา / อนาคต',(f.unknown??0)+(f.future??0)],['ไฟล์ฟอร์ม',day.formFilePresent?'พบ':'ไม่พบ']]),note('เวลาพยายามดึงข้อมูลไม่ใช่เวลาสำเร็จของทุกแหล่ง · ตัวเลขความสดรายแถวคำนวณ ณ เวลาสร้างรายงาน'));
 const heads=['คอลัมน์','เข้าเกณฑ์','มีข้อมูล','ขาด','Coverage','ต้องเติมให้ถึง 90%','สถานะ'];
 root.append(el('h3','Coverage ทุกคอลัมน์ที่ audit รองรับ','section-gap'),table(heads,cols.map(x=>[x.k,...v(x.m)])));
 const rows=v14QualityRows(day,col,$('quality-query').value,$('quality-filter').value),lh=['ประเทศ','ลีกตามต้นทาง','จำนวนแมตช์',...heads.slice(1)];
 const vals=l=>[l.country,l.league,l.rows,...v(l.metric)];
 root.append(el('h3','ลำดับกลุ่มที่ต้องปรับปรุง: '+(col||'—'),'section-gap'),note('แสดงสูงสุด 100 กลุ่มจาก '+rows.length+' กลุ่ม · CSV ส่งออกทั้งหมดที่ผ่านตัวกรอง · กลุ่มไม่มีตัวหารไม่ถือว่าผ่าน'),table(lh,rows.slice(0,100).map(vals)));
 const meta=[['วันที่',day.date],['เวลาสร้างรายงาน',d.checkedAt],['เป้าหมาย',90]];
 exportRows($('export-main'),'rallybook-football-daily-column-quality.csv',heads,cols.map(x=>[x.k,...v(x.m)]),meta);
 exportRows($('export-series'),'rallybook-football-daily-league-quality.csv',lh,rows.map(vals),[...meta,['คอลัมน์',col]]);$('export-series').textContent='ส่งออก Coverage รายลีก CSV';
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
  const headers=['ทีม','กลุ่ม','อันดับ','อันดับก่อน','เปลี่ยนอันดับ','คะแนน','คะแนนก่อน','ผลต่างคะแนน','สถานะ'],cells=rs.map(r=>[r.name,r.scope,r.current?.rank,r.previous?.rank,r.delta,r.current?.points,r.previous?.points,r.pointsDelta,r.comparable?'กลุ่มตรงกัน':r.current&&r.previous?'กลุ่มไม่ตรง':'พบเพียงชุดเดียว']);root.append(rs.length?table(headers,cells):note('ยังไม่มีทีมที่มีรหัสยืนยันสำหรับเปรียบเทียบ'));exportRows($('export-main'),'rallybook-football-rank-compare.csv',headers,cells,[['ลีก',entry.name],['ชุดหลัก',snap.t.checkedAt],['ชุดก่อน',other.t.checkedAt],['ฤดูกาลหลัก',v13Feed(snap.t).season],['ฤดูกาลก่อน',v13Feed(other.t).season],['มุมมอง',view]]);
 }else root.append(note('ไม่พบชุดตารางตามช่วงที่เลือก · ไม่มีการนำอันดับปัจจุบันไปแทนอดีต','notice'));
 const key=$('history-team').value,series=v13WeeklyHistory(entry,snap,view,key),valid=series.filter(r=>r.rank!==null);
 root.append(el('h3','กราฟอันดับรายสัปดาห์','section-gap'),note('ใช้ชุดล่าสุดที่พบในสัปดาห์ จันทร์–อาทิตย์ ตามเวลาไทย · กราฟแสดง 26 สัปดาห์ที่พบล่าสุด ไม่ลากเส้นข้ามสัปดาห์ที่ขาดข้อมูล'));
 if(!key||!series.length){root.append(note('ยังไม่มีประวัติที่ผูกกับทีมนี้'));return}
 root.append(note('อันดับดีที่สุดที่พบ: '+(valid.length?Math.min(...valid.map(r=>r.rank)):'—')+' · ต่ำที่สุดที่พบ: '+(valid.length?Math.max(...valid.map(r=>r.rank)):'—')+' · สัปดาห์ที่มีอันดับ '+valid.length+'/'+series.length+' (ไม่ใช่สถิติครบฤดูกาล)'),rankChart(series,$('history-chart-mode').value),table(['สัปดาห์เริ่ม','เวลาตรวจ','อันดับ','คะแนน','แข่ง'],series.slice().reverse().map(r=>[r.week,r.checkedAt,r.rank,r.points,r.played])));exportRows($('export-series'),'rallybook-football-weekly-history.csv',['สัปดาห์เริ่ม','เวลาตรวจ','อันดับ','คะแนน','แข่ง'],series.map(r=>[r.week,r.checkedAt,r.rank,r.points,r.played]),[['ลีก',entry.name],['ฤดูกาล',v13Feed(snap.t).season],['รหัสทีม',key],['มุมมอง',view]]);
 }
 function render(){
  const root=$('content');root.replaceChildren();$('metrics').replaceChildren();$('tabs').replaceChildren();$('pager').hidden=true;$('match-filters').hidden=!['results','fixtures','calendar'].includes(tab);$('export-controls').hidden=true;$('export-series').textContent='ส่งออกประวัติรายสัปดาห์ CSV';$('compare-controls').hidden=tab!=='compare';$('player-controls').hidden=tab!=='players';$('analytics-controls').hidden=tab!=='analytics';$('career-controls').hidden=tab!=='career';$('keeper-controls').hidden=tab!=='keepers';$('quality-controls').hidden=tab!=='quality';for(const id of ['export-main','export-series']){$(id).hidden=true;$(id).onclick=null}$('form-controls').hidden=tab!=='form';$('standing-filters').hidden=!['standings','history','form','compare'].includes(tab);$('history-controls').hidden=tab!=='history';$('calendar-controls').hidden=tab!=='calendar';
  for(const [id,label] of Object.entries(V13_TABS)){const a=link(label,href(entry,id));if(id===tab)a.setAttribute('aria-current','page');a.onclick=ev=>{if(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.altKey)return;ev.preventDefault();tab=id;page=0;render();sync()};$('tabs').append(a)}
  if(tab==='quality'){$('league-title').textContent='Daily Data Quality — ทุกลีก';$('crumb').textContent='Football › Daily Data Quality';$('scope-note').textContent='รายงานทุกลีกตามวันที่เลือก ไม่จำกัดฤดูกาล';showQuality();return}
  if(!entry){$('league-title').textContent='เลือกลีกจากเมนูด้านซ้าย';root.append(note('เลือกประเทศและลีกเพื่อดูข้อมูล'));return}
  const season=$('season').value,rows=v13Scope(entry,season),p=v13Partition(rows,Date.now(),footballConfirmedResult,footballValidScore),ss=v13Snapshots(entry,season),snap=ss.find(x=>String(x.i)===$('snapshot').value);
  $('league-title').textContent=entry.name;$('crumb').textContent=['Football',entry.country,FOOTBALL_CATEGORY_LABELS[entry.category]||entry.category,entry.name,season||'ทุกช่วงในคลัง'].join(' › ');
  $('metrics').append(metric('แมตช์ในคลัง',rows.length),metric('ผลยืนยัน',p.results.length),metric('โปรแกรมอนาคต',p.fixtures.length),metric('สด ณ เวลาตรวจ',p.live.length),metric('รอตรวจ / อื่น ๆ',p.pending.length));
  $('scope-note').textContent=(season?'แมตช์เฉพาะคีย์ฤดูกาล ESPN ที่ระบุโดยตรง · ตารางจากฤดูกาลต้นทาง':'รวมทุกช่วงในคลัง')+' · ไม่ใช่ยอดครบฤดูกาล · เวลาไทย GMT+7 · A/B ไม่รับรองเหย้า/เยือน';
  if(tab==='overview'){root.append(el('h3','ผลการแข่งขันล่าสุด'),p.results.length?matchTable(p.results.slice(0,5)):note('ยังไม่พบผลยืนยัน'),el('h3','โปรแกรมถัดไป','section-gap'),p.fixtures.length?matchTable(p.fixtures.slice(0,5)):note('ยังไม่พบโปรแกรมอนาคตที่ยืนยันเวลาได้'));return}
  if(tab==='results'||tab==='fixtures'||tab==='calendar'){if(tab!=='results')root.append(note('เฉพาะสถานะ scheduled ที่มีเวลาในอนาคต · ไม่รวมแมตช์เลื่อนหรือเวลาที่ผ่านไป'));showMatches(tab==='results'?p.results:p.fixtures,tab==='calendar');return}
  if(tab==='history'){showHistory(snap);return}
  if(tab==='form'){showForm(snap);return}
  if(tab==='compare'){showCompare(snap);return}
  if(tab==='players'){showPlayers(snap);return}
  if(tab==='analytics'){showAnalytics(snap);return}
  if(tab==='career'){showCareer(snap);return}
  if(tab==='keepers'){showKeepers(snap);return}
  if(tab==='standings'){
   if(!snap){root.append(note('ยังไม่มีชุดตารางจากต้นทางสำหรับลีก/ฤดูกาลนี้ · ฟุตบอลถ้วยบางรอบไม่มีตารางคะแนน','notice'));return}
   const stamp=Date.parse(snap.t.checkedAt),age=Date.now()-stamp;
   root.append(note('ต้นทาง: '+v13Text(snap.t.provider)+' · ตรวจ '+v13Text(snap.t.checkedAt)+' · '+(Number.isFinite(age)&&age>=0?(age>3600000?'เกิน 1 ชั่วโมง':'ภายใน 1 ชั่วโมง'):'ไม่ทราบความสด')));
   const view=$('view').value,rs=v13StandingRows(snap.rows,view),keys=['rank','played','wins','draws','losses','for','against','difference','points'];
   if(!rs.some(r=>r.v)){root.append(note('ต้นทางยังไม่มีข้อมูลมุมมองนี้','notice'));return}
   root.append(table(['อันดับ','ทีม','กลุ่ม','ฤดูกาล','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน'],rs.map(r=>[r.v?.rank,clubLink(snap,r.teamKey,r.name,view),r.scope,r.season,...keys.slice(1).map(k=>r.v?.[k])])));return
  }
  if(tab==='teams'){const teams=new Map();for(const r of rows)for(const [k,n] of [[r.aKey,r.a],[r.bKey,r.b]])if(footballKnownTeamKey(k)&&n)teams.set(k,n);for(const s of ss)for(const r of s.rows)if(footballKnownTeamKey(r.teamKey)&&r.name)teams.set(r.teamKey,r.name);root.append(note('เฉพาะทีมที่มีรหัสในคลัง · ไม่ใช่รายชื่อสมาชิกลีกอย่างเป็นทางการ'),teams.size?table(['ทีม','รหัสทีม'],[...teams].sort((a,b)=>a[1].localeCompare(b[1])).map(([k,n])=>[clubLink(snap,k,n),k])):note('ยังไม่พบทีมที่มีรหัสยืนยัน'));return}
  root.append(table(['รายการตรวจ','จำนวน / สถานะ'],[['แมตช์ในขอบเขต',rows.length],['ผลยืนยันพร้อมสกอร์',p.results.length],['โปรแกรมอนาคต',p.fixtures.length],['สถานะสด ณ เวลาตรวจ',p.live.length],['รอตรวจ / อื่น ๆ',p.pending.length],['ชุดตารางที่พบ',ss.length],['แหล่งข้อมูลของลีก',entry.providers.join(', ')||'—']]),note('จำนวนนี้ไม่ใช่เปอร์เซ็นต์ความครอบคลุมจริง เพราะยังไม่มีตัวหารจำนวนแมตช์ตามปฏิทินทางการ'));
 }
 async function load(){if(loading)return;loading=true;$('reload').disabled=true;$('load-status').textContent='กำลังโหลดคลังข้อมูล…';const prior=url();
  try{const [h,t]=await Promise.allSettled([RallybookHubCore.get('sports-detail/football/history.json.gz'),RallybookHubCore.get('sports-detail/football/tables.json.gz')]);const hm=h.status==='fulfilled'&&Array.isArray(h.value?.matches),tm=t.status==='fulfilled'&&Array.isArray(t.value?.tables);
   if(!hm&&!tm)throw Error('โหลดคลังแมตช์และตารางไม่สำเร็จ');if(ready&&(!hm||!tm))throw Error('โหลดข้อมูลบางส่วนไม่สำเร็จ');
   formCache=null;playerCache=null;archiveIndex=null;careerCache=null;rosterRequest++;rosterState='idle';rosterDirectory=null;archiveMatches=hm?h.value.matches:[];archiveTables=tm?t.value.tables:[];entries=footballLeagueDirectory(archiveMatches,archiveTables);ready=true;tab=Object.hasOwn(V13_TABS,prior.get('tab'))?prior.get('tab'):'overview';choose(entries.find(e=>v13Key(e)===prior.get('league'))||entries.find(e=>e.country==='England'&&e.name==='Premier League')||entries[0]||null,prior.get('season')||'');sync();
   $('load-status').textContent='ทะเบียน '+entries.length+' ลีก · '+new Set(entries.map(e=>e.country)).size+' ประเทศ/กลุ่ม · มีแมตช์ '+entries.filter(e=>e.matches).length+' ลีก · มีตาราง '+entries.filter(e=>e.tables).length+' ลีก'+(!hm?' · โหลดแมตช์ไม่สำเร็จ':'')+(!tm?' · โหลดตารางไม่สำเร็จ':'')+' · รวมรายการเป้าหมายที่ยังไม่มีข้อมูล';
  }catch(e){$('load-status').textContent=String(e.message||e)+(ready?' · คงข้อมูลจากครั้งก่อน':'')}finally{loading=false;$('reload').disabled=false}
 }
 $('search').oninput=tree;$('favorites-only').onchange=tree;$('favorite').onclick=()=>{if(!entry)return;const key=v13Key(entry),next=new Set(favorites);if(next.has(key))next.delete(key);else next.add(key);try{localStorage.setItem(favKey,JSON.stringify([...next]));favorites=next;$('favorite-note').textContent=' บันทึกในเบราว์เซอร์นี้';favoriteButton();tree()}catch{$('favorite-note').textContent=' ไม่สามารถบันทึกในเบราว์เซอร์'}};$('range').onchange=()=>{[$('from').value,$('to').value]=v13Range($('range').value);page=0;render()};$('calendar-mode').onchange=()=>{page=0;render()};$('history-mode').onchange=()=>{$('history-reference').value='';render()};$('history-reference').onchange=render;$('history-team').onchange=render;$('history-chart-mode').onchange=render;$('form-limit').onchange=render;$('form-scope').onchange=render;$('form-query').oninput=render;$('player-query').oninput=render;$('career-query').oninput=render;$('keeper-query').oninput=render;$('quality-query').oninput=render;for(const id of ['quality-day','quality-column','quality-filter'])$(id).onchange=render;$('quality-reload').onclick=loadQuality;for(const id of ['keeper-limit','keeper-sort','keeper-a','keeper-b','keeper-metric'])$(id).onchange=render;for(const id of ['career-player','career-a','career-b','career-metric'])$(id).onchange=render;for(const id of ['analytics-query-a','analytics-query-b'])$(id).oninput=render;for(const id of ['analytics-a','analytics-b','analytics-limit','analytics-metric'])$(id).onchange=render;for(const id of ['player-club','player-mode','player-sort','player-detail'])$(id).onchange=render;for(const id of ['compare-a','compare-b','compare-limit','compare-chart'])$(id).onchange=render;$('season').onchange=()=>{snapshots();page=0;render();sync()};$('snapshot').onchange=render;for(const id of ['from','to','team','view'])$(id).oninput=()=>{if(id==='from'||id==='to')$('range').value='';page=0;render()};$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};$('reload').onclick=load;await load();
})();
