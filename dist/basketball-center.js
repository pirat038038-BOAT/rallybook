(()=>{'use strict';
const FEEDS=new Set(['basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball']);
const dateOk=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const known=v=>typeof v==='string'&&/^[1-9]\d*$/.test(v);
const API_SOURCE='https://api-sports.io/sports/basketball';
function validReviewedApiScope(b){
 if(b.reviewedScope===undefined)return true;
 const q=b.reviewedScope;
 return q&&typeof q==='object'&&/^20\d\d-20\d\d$/.test(q.season||'')&&Array.isArray(q.teamNames)&&q.teamNames.length>=2&&q.teamNames.every(n=>typeof n==='string'&&n.trim()===n&&n.length>0)&&new Set(q.teamNames).size===q.teamNames.length;
}
function reviewedApiFixture(b,r){
 if(!validReviewedApiScope(b))return false;
 const q=b.reviewedScope;
 return q===undefined||r?.season===q.season&&q.teamNames.includes(r.a)&&q.teamNames.includes(r.b)&&r.a!==r.b;
}
function sourceScope(league){
 const b=league?.binding;
 if(b?.provider==='ESPN'&&FEEDS.has(b.feed))return b;
 if(b?.provider==='Scores24'&&typeof b.leagueSlug==='string'&&/^[A-Za-z0-9_-]+$/.test(b.leagueSlug)&&typeof b.leagueName==='string'&&b.leagueName.trim()&&typeof b.sourceCountry==='string'&&b.sourceCountry.trim())return b;
 if(b?.provider==='API-Basketball'&&known(b.leagueId)&&typeof b.sourceCountry==='string'&&b.sourceCountry.trim()&&Array.isArray(b.sourceNames)&&b.sourceNames.length>0&&b.sourceNames.every(n=>typeof n==='string'&&n.trim())&&(b.competitionType===undefined||['League','cup'].includes(b.competitionType))&&validReviewedApiScope(b))return b;
 return null;
}
function apiLeagueRows(board,binding,league,day){
 if(board?.provider!=='API-Basketball'||board.source!==API_SOURCE||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>Date.now())return [];
 const counts=new Map();for(const r of board.matches)if(r?.sourceMatchId)counts.set(r.sourceMatchId,(counts.get(r.sourceMatchId)||0)+1);
 return board.matches.filter(r=>{
  if(!r||r.provider!=='API-Basketball'||r.source!==API_SOURCE||r.leagueId!==binding.leagueId||r.country!==binding.sourceCountry||!binding.sourceNames.includes(r.competition)||r.competitionType!==(binding.competitionType??'League')||!reviewedApiFixture(binding,r)||!known(r.sourceMatchId)||r.id!=='api-basketball-'+r.sourceMatchId||counts.get(r.sourceMatchId)!==1||r.date!==day||r.sourceConflicts||r.kickoffConfirmed===false||r.supplemental||!/^20\d\d(?:-20\d\d)?$/.test(r.season||'')||!Number.isSafeInteger(r.aId)||r.aId<=0||!Number.isSafeInteger(r.bId)||r.bId<=0||r.aId===r.bId||typeof r.a!=='string'||!r.a.trim()||typeof r.b!=='string'||!r.b.trim()||r.gender&&r.gender!==league.gender)return false;
  if(typeof r.start!=='string'||!/(?:Z|[+-]\d\d:\d\d)$/.test(r.start)||!Number.isFinite(Date.parse(r.start)))return false;
  return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(r.start))===day;
 });
}
function leagueRows(board,league,day){
 const binding=sourceScope(league);
 if(!binding||!dateOk(day)||board?.sport!=='basketball'||board.date!==day||!Array.isArray(board.matches))return [];
 if(binding.provider==='API-Basketball')return apiLeagueRows(board,binding,league,day);
 const counts=new Map();for(const r of board.matches)if(r?.id)counts.set(r.id,(counts.get(r.id)||0)+1);
 return board.matches.filter(r=>{
  if(!r||r.provider!==binding.provider||r.date!==day||typeof r.id!=='string'||counts.get(r.id)!==1||r.sourceConflicts||r.kickoffConfirmed===false||r.supplemental||!known(String(r.aId))||!known(String(r.bId))||String(r.aId)===String(r.bId)||typeof r.a!=='string'||!r.a.trim()||typeof r.b!=='string'||!r.b.trim()||typeof r.start!=='string'||!/(?:Z|[+-]\d\d:\d\d)$/.test(r.start)||!Number.isFinite(Date.parse(r.start)))return false;
  if(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(r.start))!==day)return false;
  const ids=[String(r.aId),String(r.bId)],contexts=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider===binding.provider);
  if(contexts.length!==1)return false;
  const c=contexts[0];
  if(c.teamIds?.length!==2||c.teamIds[0]!==ids[0]||c.teamIds[1]!==ids[1])return false;
  if(binding.provider==='ESPN')return /^espn-basketball-[1-9]\d*$/.test(r.id)&&r.gender===league.gender&&c.feed===binding.feed&&Number.isInteger(c.seasonYear)&&c.tableKey==='ESPN|'+c.feed+'|'+c.seasonYear;
  // The catalog gender comes from the reviewed league scope; do not
  // change the native row's gender if the provider did not disclose it.
  if(r.gender!=null&&r.gender!==''&&r.gender!==league.gender)return false;
  const sid=r.id.match(/^scores24-basketball-([A-Za-z0-9_-]{1,120})$/)?.[1];
  return !!sid&&r.discipline==='teams'&&r.country===binding.sourceCountry&&r.competition===binding.leagueName&&c.leagueSlug===binding.leagueSlug&&c.leagueName===binding.leagueName&&c.tableKey==='Scores24|basketball|'+binding.leagueSlug&&String(c.providerMatchId)===sid&&c.sourceTeamIds?.length===2&&c.sourceTeamIds[0]===ids[0]&&c.sourceTeamIds[1]===ids[1]&&typeof r.source==='string'&&/^https:\/\/scores24\.live\/en\/basketball\/m-[A-Za-z0-9-]+$/.test(r.source)&&c.source===r.source;
 });
}
function nativeOrientation(r){
 if(r.provider==='ESPN'||r.provider==='API-Basketball')return ['home','away'];
 // Scores24 normalized arrays currently carry ordered A/B identity but
 // no independently verified home/away designation.
 return [null,null];
}
function final(r){
 if(r.status!=='completed'||r.sourceConflicts||!Array.isArray(r.score)||r.score.length!==2)return null;
 const s=r.score.map(v=>typeof v==='string'&&/^\d+$/.test(v)?Number(v):v);
 return s.every(v=>Number.isSafeInteger(v)&&v>=0)&&r.winner===(s[0]>s[1]?1:s[1]>s[0]?2:'draw')?s:null;
}
const MAX_HISTORY_DAYS=366;
function archiveRangePlan(from,to,manifest){
 if(!dateOk(from)||!dateOk(to)||from>to)return null;
 const days=Math.round((Date.parse(to)-Date.parse(from))/86400000)+1;
 if(days>MAX_HISTORY_DAYS)return null;
 if(!Array.isArray(manifest))return {days,dates:null,missing:null};
 const dates=[...new Set(manifest.filter(d=>dateOk(d)&&d>=from&&d<=to))].sort();
 return {days,dates,missing:days-dates.length};
}
function sampleReadiness(rows,team,opponent,cutoff,now=Date.now()){
 if(!known(team)||!dateOk(cutoff))return null;
 const ids=new Map();for(const r of rows)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 const clean=rows.filter(r=>r&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&final(r));
 return ['overall','home','away','h2h'].map(scope=>{
  if(scope==='h2h'&&!known(opponent)||['home','away'].includes(scope)&&clean.some(r=>r.provider==='Scores24'))return {scope,available:null,windows:[]};
  const n=history(clean,team,opponent,scope,clean.length,cutoff,now).matches;
  return {scope,available:n,windows:[5,10,15,20,25].map(target=>({target,available:Math.min(n,target),missing:Math.max(0,target-n)}))};
 });
}
function history(rows,team,opponent,scope,size,cutoff,now=Date.now()){
 const observed=[],ids=new Map();for(const r of rows)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 for(const r of rows){
  if(!r||typeof r.id!=='string'||ids.get(r.id)!==1||!dateOk(r.date)||r.date>=cutoff||!Number.isFinite(Date.parse(r.start))||Date.parse(r.start)>now)continue;
  const s=final(r);if(!s)continue;
  const side=String(r.aId)===team?0:String(r.bId)===team?1:-1;
  if(side<0||scope==='home'&&nativeOrientation(r)[side]!=='home'||scope==='away'&&nativeOrientation(r)[side]!=='away'||scope==='h2h'&&(!opponent||String(side===0?r.bId:r.aId)!==opponent))continue;
  observed.push({r,pf:s[side],pa:s[1-side]});
 }
 observed.sort((a,b)=>Date.parse(b.r.start)-Date.parse(a.r.start)||a.r.id.localeCompare(b.r.id));
 const selected=observed.slice(0,size),n=selected.length,w=selected.filter(x=>x.pf>x.pa).length,l=selected.filter(x=>x.pf<x.pa).length;
 const avg=key=>n?selected.reduce((s,r)=>s+r[key],0)/n:null;
 return {matches:n,wins:w,losses:l,draws:n-w-l,winPct:n?100*w/n:null,pointsFor:avg('pf'),pointsAgainst:avg('pa'),rows:selected.map(x=>x.r)};
}
function seasonOf(row){
 if(row?.provider==='API-Basketball'&&typeof row.season==='string'&&/^20\d\d(?:-20\d\d)?$/.test(row.season))return row.season;
 if(row?.provider==='ESPN'){
  const c=(Array.isArray(row.sourceContexts)?row.sourceContexts:[]).filter(x=>x?.provider==='ESPN');
  if(c.length===1&&Number.isInteger(c[0].seasonYear)&&c[0].seasonYear>=1900&&c[0].seasonYear<=2100)return String(c[0].seasonYear);
 }
 return null;
}
function seasonChoices(league,rows,catalogue,now=Date.now()){
 const b=sourceScope(league),out=new Map();
 for(const r of rows){const season=seasonOf(r);if(season&&(!b?.reviewedScope||reviewedApiFixture(b,r)))out.set(season,{id:season,name:season+' · พบแมตช์ในคลัง',observed:true});}
 if(b?.provider==='API-Basketball'&&catalogue?.provider===b.provider&&catalogue.source===API_SOURCE&&catalogue.coverageIsEntitlement===false&&Number.isFinite(Date.parse(catalogue.checkedAt))&&Date.parse(catalogue.checkedAt)<=now&&Array.isArray(catalogue.leagues)){
  const candidates=catalogue.leagues.filter(l=>l?.leagueId===b.leagueId);
  if(candidates.length===1&&candidates[0].country===b.sourceCountry&&b.sourceNames.includes(candidates[0].name)&&Array.isArray(candidates[0].seasons)){
   const entries=candidates[0].seasons;
   for(const t of entries){if(typeof t?.season!=='string'||!/^20\d\d(?:-20\d\d)?$/.test(t.season)||b.reviewedScope&&t.season!==b.reviewedScope.season||entries.filter(x=>x?.season===t.season).length!==1)continue;
    const old=out.get(t.season);
    out.set(t.season,{id:t.season,name:t.season+(old?' · พบแมตช์ในคลัง':' · แค็ตตาล็อก'),observed:!!old,start:dateOk(t.start)?t.start:null,end:dateOk(t.end)?t.end:null,coverage:t.coverage,checkedAt:catalogue.checkedAt});
   }
  }
 }
 return [...out.values()].sort((a,b)=>b.id.localeCompare(a.id));
}
function scopedApiDoc(doc,b,season,key,now=Date.now()){
 return !b?.reviewedScope&&doc?.provider==='API-Basketball'&&doc.source===API_SOURCE&&doc.sourceOnly===true&&doc.leagueId===b?.leagueId&&doc.season===season&&Number.isFinite(Date.parse(doc.checkedAt))&&Date.parse(doc.checkedAt)<=now&&Array.isArray(doc[key]);
}
function apiTeamList(doc,b,season,now=Date.now()){
 if(!scopedApiDoc(doc,b,season,'teams',now))return null;
 const counts=new Map();for(const t of doc.teams)counts.set(t?.teamId,(counts.get(t?.teamId)||0)+1);
 return doc.teams.filter(t=>known(t?.teamId)&&counts.get(t.teamId)===1&&typeof t.name==='string'&&t.name.trim()).map(t=>({id:t.teamId,name:t.name,country:t.country??null}));
}
function teamEvidence(doc,b,season,now=Date.now()){
 const out={season,status:'missing_or_unreadable',attemptedAt:null,checkedAt:null,teams:[],rejected:0};
 if(b?.reviewedScope)return {...out,status:'division_metadata_unverified'};
 if(!doc)return out;
 if(doc.provider!=='API-Basketball'||doc.source!==API_SOURCE||doc.sourceOnly!==true||doc.leagueId!==b?.leagueId||doc.season!==season||!Array.isArray(doc.teams))return {...out,status:'scope_invalid'};
 const at=Date.parse(doc.attemptedAt),checked=Date.parse(doc.checkedAt);
 if(!Number.isFinite(at)||at>now)return {...out,status:'timestamp_invalid'};
 out.attemptedAt=doc.attemptedAt;out.status=['ok','partial','partial_retained','plan_restricted','empty'].includes(doc.status)?doc.status:'unknown_status';
 if(!doc.teams.length||out.status==='unknown_status')return out;
 if(!Number.isFinite(checked)||checked>at)return {...out,status:'timestamp_invalid'};
 out.checkedAt=doc.checkedAt;
 const ids=new Map();for(const t of doc.teams)ids.set(t?.teamId,(ids.get(t?.teamId)||0)+1);
 for(const t of doc.teams){
  if(!known(t?.teamId)||ids.get(t.teamId)!==1||typeof t.name!=='string'||!t.name.trim()){out.rejected++;continue;}
  out.teams.push({id:t.teamId,name:t.name,country:typeof t.country==='string'?t.country:null,national:typeof t.national==='boolean'?t.national:null});
 }
 return out;
}
function combinedTeamDirectory(rows,league,season,teamDoc,standingDoc,now=Date.now()){
 const b=sourceScope(league);
 if(b?.provider!=='API-Basketball'||!/^20\d\d(?:-20\d\d)?$/.test(season))return null;
 const evidence=teamEvidence(teamDoc,b,season,now),standing=standingsEvidence(standingDoc,b,season,now),entries=new Map();
 const put=(id,name,kind,extra={})=>{
  if(!known(id)||typeof name!=='string'||!name.trim())return;
  const e=entries.get(id)??{id,name,names:new Set(),sources:new Set(),country:null,national:null,matches:0,ranks:[]};
  e.names.add(name.trim().toLowerCase());e.sources.add(kind);
  if(kind==='fixtures')e.matches++;
  if(kind==='teams'){e.country=extra.country;e.national=extra.national;}
  if(kind==='standings')e.ranks.push({stage:extra.stage,group:extra.group,rank:extra.rank,winPct:extra.winPct,checkedAt:standing.checkedAt});
  entries.set(id,e);
 };
 const counts=new Map();for(const r of rows)counts.set(r?.id,(counts.get(r?.id)||0)+1);
 for(const r of rows)if(r?.provider===b.provider&&r.source===API_SOURCE&&r.leagueId===b.leagueId&&r.season===season&&r.country===b.sourceCountry&&b.sourceNames.includes(r.competition)&&r.competitionType===(b.competitionType??'League')&&reviewedApiFixture(b,r)&&typeof r.id==='string'&&counts.get(r.id)===1&&!r.sourceConflicts){put(String(r.aId),r.a,'fixtures');put(String(r.bId),r.b,'fixtures');}
 for(const t of evidence.teams)put(t.id,t.name,'teams',t);
 for(const t of standing.tables)for(const r of t.rows)put(r.teamId,r.name,'standings',{...r,stage:t.stage,group:t.group});
 return {season,evidence,standing,teams:[...entries.values()].map(e=>({...e,identityConflict:e.names.size>1,names:[...e.names],sources:[...e.sources]})).sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id))};
}
function teamDirectory(rows){
 const out=new Map();
 for(const r of rows)for(const [id,name] of [[String(r.aId),r.a],[String(r.bId),r.b]]){
  const old=out.get(id);if(!old||Date.parse(r.start)>Date.parse(old.start))out.set(id,{id,name,start:r.start});
 }
 return [...out.values()].sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
}
function teamProfile(rows,league,teamId,cutoff,now=Date.now()){
 const b=sourceScope(league);
 if(!b||!known(teamId)||!dateOk(cutoff)||!Array.isArray(rows))return null;
 const counts=new Map();for(const r of rows)counts.set(r?.id,(counts.get(r?.id)||0)+1);
 const own=rows.filter(r=>r&&r.provider===b.provider&&!r.sourceConflicts&&typeof r.id==='string'&&counts.get(r.id)===1&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start))&&(String(r.aId)===teamId||String(r.bId)===teamId));
 const team=teamDirectory(own).find(t=>t.id===teamId);
 if(!team)return null;
 const scopes=b.provider==='Scores24'?['overall']:['overall','home','away'];
 const windows=Object.fromEntries(scopes.map(scope=>[scope,Object.fromEntries([5,10,15,20,25].map(n=>[n,history(own,teamId,'',scope,n,cutoff,now)]))]));
 const finished=own.filter(r=>r.date<cutoff&&Date.parse(r.start)<=now&&final(r)).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id));
 const upcoming=own.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 return {team,provider:b.provider,leagueId:league.id,windows,finished,upcoming};
}
// Team dossier from already source-validated, league-scoped archive rows.
function teamDossier(profile,league,cutoff,scope='overall',size=10,opponent='',overlay=null,now=Date.now()){
 if(!profile||profile.leagueId!==league?.id||profile.provider!==sourceScope(league)?.provider||!known(profile.team?.id)||!dateOk(cutoff)||!HISTORY_WINDOWS.includes(size)||!['overall','home','away','h2h'].includes(scope)||profile.provider==='Scores24'&&['home','away'].includes(scope)||scope==='h2h'&&(!known(opponent)||opponent===profile.team.id)||!Array.isArray(profile.finished))return null;
 const id=profile.team.id,counts=new Map();
 for(const r of profile.finished)counts.set(r?.id,(counts.get(r?.id)||0)+1);
 const rows=profile.finished.filter(r=>r?.provider===profile.provider&&typeof r.id==='string'&&counts.get(r.id)===1&&!r.sourceConflicts&&!r.supplemental&&r.kickoffConfirmed!==false&&dateOk(r.date)&&r.date<cutoff&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&String(r.aId)!==String(r.bId)&&known(String(r.aId))&&known(String(r.bId))&&[String(r.aId),String(r.bId)].includes(id)&&final(r));
 const windows=Object.fromEntries(HISTORY_WINDOWS.map(n=>[n,history(rows,id,opponent,scope,n,cutoff,now)])),sample=windows[size];
 const periodWindows=HISTORY_WINDOWS.map(n=>({size:n,matches:windows[n].matches,periods:historyPeriods(windows[n].rows,id)}));
 const seasons=teamSeasonPerformance(rows,league,id,opponent,scope,cutoff,now);
 const opponents=new Map();
 for(const r of rows){
  const side=String(r.aId)===id?0:1,oid=String(side?r.aId:r.bId),name=side?r.a:r.b;
  const g=opponents.get(oid)??{id:oid,name,latest:null,rows:[]};
  if(!g.latest||Date.parse(r.start)>Date.parse(g.latest)){g.name=name;g.latest=r.start;}
  g.rows.push(r);opponents.set(oid,g);
 }
 const rivals=[...opponents.values()].map(g=>{const h=history(g.rows,id,g.id,'h2h',g.rows.length,cutoff,now);return {id:g.id,name:g.name,latest:g.latest,matches:h.matches,wins:h.wins,losses:h.losses,draws:h.draws,winPct:h.winPct,pf:h.pointsFor,pa:h.pointsAgainst};}).sort((a,b)=>b.matches-a.matches||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
 const trend=[...sample.rows].reverse().map(r=>{
  const score=final(r),side=String(r.aId)===id?0:1;
  return {matchId:r.id,date:r.date,start:r.start,season:seasonOf(r),opponent:side?r.a:r.b,opponentId:String(side?r.aId:r.bId),pf:score[side],pa:score[1-side],margin:score[side]-score[1-side],...historicalRankPair(r,id,overlay),...historicalPreOdds(r,id,overlay)};
 });
 return {team:profile.team,provider:profile.provider,leagueId:league.id,cutoff,scope,size,windows,sample,periodWindows,seasons,rivals,trend,observedFinals:rows.length};
}
function teamDossierCsv(d){
 if(!d)return '';
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 const prefix=[d.leagueId,d.provider,d.team.id,d.team.name,d.scope,d.cutoff];
 const head=['League ID','Provider','Team ID','Team','Scope','Cutoff','Match ID','Date','Start','Season','Opponent ID','Opponent','PF','PA','Margin','Own Rank','Opponent Rank','Rank Diff','Own Odds','Opponent Odds','Rank observed at','Opponent rank observed at','Odds observed at'];
 return '\ufeff'+[head,...d.trend.map(t=>[...prefix,t.matchId,t.date,t.start,t.season,t.opponentId,t.opponent,t.pf,t.pa,t.margin,t.ownRank,t.opponentRank,t.rankDifference,t.ownOdds,t.opponentOdds,t.ownRankCheckedAt,t.opponentRankCheckedAt,t.oddsCheckedAt])].map(row=>row.map(safe).join(',')).join('\r\n');
}
function standingsEvidence(doc,b,season,now=Date.now()){
 const out={season,status:'missing_or_unreadable',checkedAt:null,attemptedAt:null,tables:[],rejectedTables:0,stale:null};
 if(b?.reviewedScope)return {...out,status:'division_metadata_unverified'};
 if(!doc)return out;
 if(doc.provider!=='API-Basketball'||doc.source!==API_SOURCE||doc.sourceOnly!==true||doc.leagueId!==b?.leagueId||doc.season!==season||!Array.isArray(doc.tables))return {...out,status:'scope_invalid'};
 const attempted=Date.parse(doc.attemptedAt),checked=Date.parse(doc.checkedAt);
 if(!Number.isFinite(attempted)||attempted>now)return {...out,status:'timestamp_invalid'};
 out.attemptedAt=doc.attemptedAt;
 out.status=['ok','partial','partial_retained','plan_restricted','empty'].includes(doc.status)?doc.status:'unknown_status';
 if(out.status==='unknown_status')return out;
 if(!doc.tables.length)return out;
 if(!Number.isFinite(checked)||checked>attempted)return {...out,status:'timestamp_invalid'};
 out.checkedAt=doc.checkedAt;out.stale=now-checked>7*86400000;
 const validCount=v=>Number.isSafeInteger(v)&&v>=0&&v<=1000000?v:null;
 for(const t of doc.tables){
  if(!t||typeof t.stage!=='string'||!t.stage.trim()||typeof t.group!=='string'||!t.group.trim()||!Array.isArray(t.rows)||!t.rows.length||doc.tables.filter(x=>x?.stage===t.stage&&x?.group===t.group).length!==1){out.rejectedTables++;continue;}
  const ids=t.rows.map(r=>r?.teamId);
  if(ids.some(id=>!known(id))||new Set(ids).size!==ids.length){out.rejectedTables++;continue;}
  const rows=[];
  for(const r of t.rows){
   if(typeof r.name!=='string'||!r.name.trim())continue;
   const rank=validCount(r.rank)||null,p=validCount(r.played),w=validCount(r.wins),l=validCount(r.losses);
   const coherent=p!==null&&w!==null&&l!==null&&w+l===p;
   if(!rank&&!(coherent&&p>0))continue;
   rows.push({teamId:r.teamId,name:r.name,rank,played:coherent?p:null,wins:coherent?w:null,losses:coherent?l:null,winPct:coherent&&p>0?100*w/p:null,pointsFor:validCount(r.pointsFor),pointsAgainst:validCount(r.pointsAgainst),leaguePoints:validCount(r.leaguePoints)});
  }
  if(rows.length!==t.rows.length){out.rejectedTables++;continue;}
  out.tables.push({stage:t.stage,group:t.group,rows});
 }
 return out;
}
function compareStandingSeasons(current,previous){
 if(!current||!previous||current.season===previous.season)return [];
 // Only one exact team entry per season. No cross-group rank arithmetic.
 const flatten=d=>d.tables.flatMap(t=>t.rows.map(r=>({...r,stage:t.stage,group:t.group})));
 const a=flatten(current),b=flatten(previous),out=[];
 for(const r of a){
  const old=b.filter(x=>x.teamId===r.teamId);
  if(a.filter(x=>x.teamId===r.teamId).length!==1||old.length!==1||r.name.trim().toLowerCase()!==old[0].name.trim().toLowerCase())continue;
  out.push({name:r.name,teamId:r.teamId,current:r,previous:old[0],currentSeason:current.season,previousSeason:previous.season});
 }
 return out;
}
function profileApiRanks(doc,b,season,teamId,now=Date.now()){
 if(!scopedApiDoc(doc,b,season,'tables',now)||!known(teamId))return [];
 const out=[];
 for(const t of doc.tables){
  if(typeof t?.stage!=='string'||!t.stage.trim()||typeof t.group!=='string'||!t.group.trim()||!Array.isArray(t.rows)||doc.tables.filter(x=>x?.stage===t.stage&&x?.group===t.group).length!==1)continue;
  const ids=t.rows.map(r=>r?.teamId);if(ids.some(id=>!known(id))||new Set(ids).size!==ids.length)continue;
  const r=t.rows.find(r=>r.teamId===teamId);
  if(!r||!Number.isInteger(r.rank)||r.rank<=0||typeof r.name!=='string'||!r.name.trim())continue;
  const validCount=v=>Number.isInteger(v)&&v>=0?v:null;
  const played=validCount(r.played),wins=validCount(r.wins),losses=validCount(r.losses),coherent=played!==null&&wins!==null&&losses!==null&&wins+losses===played;
  out.push({season,stage:t.stage,group:t.group,rank:r.rank,name:r.name,played:coherent?played:null,wins:coherent?wins:null,losses:coherent?losses:null,checkedAt:doc.checkedAt});
 }
 return out;
}
const PLAYER_METRICS=['PTS','REB','AST','STL','BLK','TO','PF','OREB','DREB','seconds'];
const playerCount=v=>Number.isSafeInteger(v)&&v>=0&&v<=10000;
function verifiedPlayerTeams(teams,ids,score){
 if(!Array.isArray(teams)||teams.length!==2||!Array.isArray(ids)||!Array.isArray(score))return false;
 const seen=new Set();
 return teams.every((t,i)=>{
  if(t?.teamId!==ids[i]||!Array.isArray(t.players)||!t.players.length)return false;
  let total=0,starters=0;
  for(const p of t.players){
   if(!known(p?.playerId)||seen.has(p.playerId)||typeof p.name!=='string'||!p.name.trim()||typeof p.starter!=='boolean'||typeof p.didNotPlay!=='boolean'||p.starter&&p.didNotPlay||!p.stats||typeof p.stats!=='object'||Array.isArray(p.stats))return false;
   seen.add(p.playerId);if(p.starter)starters++;
   if(p.didNotPlay){if(Object.keys(p.stats).length)return false;continue;}
   if(!playerCount(p.stats.PTS))return false;
   total+=p.stats.PTS;
  }
  return starters===5&&total===score[i];
 });
}
function boundApiPlayers(doc,row,league,now=Date.now()){
 const b=sourceScope(league),score=final(row),at=Date.parse(doc?.checkedAt),attempt=Date.parse(doc?.attemptedAt);
 if(b?.provider!=='API-Basketball'||row?.provider!==b.provider||row.source!==API_SOURCE||row.leagueId!==b.leagueId||row.country!==b.sourceCountry||!b.sourceNames.includes(row.competition)||row.competitionType!==(b.competitionType??'League')||!reviewedApiFixture(b,row)||!score||row.sourceConflicts||doc?.provider!==b.provider||doc.source!==API_SOURCE||doc.sourceOnly!==true||doc.status!=='ok'||doc.basis!=='exact_native_final_player_points_reconciled'||!Number.isFinite(at)||!Number.isFinite(attempt)||at<Date.parse(row.start)||at>attempt||attempt>now)return null;
 const f=doc.fixture;
 if(!f||!['id','sourceMatchId','date','start','leagueId','season','aId','bId'].every(k=>f[k]===row[k])||JSON.stringify(f.score)!==JSON.stringify(row.score)||!verifiedPlayerTeams(doc.teams,[String(row.aId),String(row.bId)],score))return null;
 for(const t of doc.teams)for(const p of t.players){
  const st=p.stats,m=typeof st.MIN==='string'?st.MIN.match(/^(\d{1,3}):([0-5]\d)$/):null;
  if(p.didNotPlay||!m||!Number.isSafeInteger(st.seconds)||st.seconds<=0||st.seconds>86400||st.seconds!==Number(m[1])*60+Number(m[2])||Object.keys(st).some(k=>!['MIN','seconds','PTS','REB','AST','STL','BLK','TO','PF'].includes(k))||Object.entries(st).some(([k,v])=>!['MIN','seconds'].includes(k)&&(!Number.isSafeInteger(v)||v<0||v>10000)))return null;
 }
 return {players:doc.teams,checkedAt:doc.checkedAt};
}
function apiPlayerRecords(rows,league,docs,now=Date.now()){
 const ids=new Map();for(const r of rows)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 const eligible=rows.filter(r=>r?.provider==='API-Basketball'&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&final(r));
 const records=[];let verifiedMatches=0;
 for(const r of eligible){
  const b=boundApiPlayers(docs.get(r.id),r,league,now);if(!b)continue;verifiedMatches++;
  b.players.forEach((t,i)=>t.players.forEach(p=>records.push({playerId:p.playerId,name:p.name,teamId:t.teamId,team:i?r.b:r.a,opponent:i?r.a:r.b,match:r,starter:p.starter,didNotPlay:false,stats:p.stats,checkedAt:b.checkedAt})));
 }
 return {records,eligibleMatches:eligible.length,verifiedMatches};
}
// Player biography fields are optional observed evidence, separate from match stats.
const PLAYER_BIO_KEYS=['birthDate','nationality','height','weight','position','photo'];
function boundPlayerMetadata(entry,r,team,player,now=Date.now()){
 const d=entry?.playerProfiles,at=Date.parse(d?.checkedAt);
 if(d?.basis!=='exact_final_espn_player_metadata_observed'||d.source!==entry?.boxscore?.source||!Number.isFinite(at)||at<Date.parse(r.start)||at>now||!Array.isArray(d.players))return null;
 const found=d.players.filter(x=>x?.playerId===player.playerId);
 if(found.length!==1||found[0].teamId!==team.teamId||found[0].name!==player.name)return null;
 const f=found[0].fields;if(!f||typeof f!=='object'||Array.isArray(f))return null;
 const fields={};
 for(const k of PLAYER_BIO_KEYS){
  const v=f[k];if(typeof v!=='string'||!v.trim()||v.length>(k==='photo'?1000:100))continue;
  if(k==='birthDate'&&(!dateOk(v)||v<'1900-01-01'||Date.parse(v)>Date.parse(r.start)))continue;
  if(k==='photo'&&!/^https:\/\/a\.espncdn\.com\/[A-Za-z0-9_./%-]+\.(?:png|jpg|jpeg|webp)$/.test(v))continue;
  fields[k]=v;
 }
 return Object.keys(fields).length?{fields,checkedAt:d.checkedAt,source:d.source}:null;
}
function playerBiography(records,id,cutoff,now=Date.now()){
 if(!known(id)||!dateOk(cutoff)||!Array.isArray(records))return null;
 const own=records.filter(r=>r?.playerId===id&&r.match?.provider==='ESPN'&&typeof r.match.id==='string'),counts=new Map();
 for(const r of own)counts.set(r.match.id,(counts.get(r.match.id)||0)+1);
 const eligible=own.filter(r=>counts.get(r.match.id)===1&&dateOk(r.match.date)&&r.match.date<cutoff&&final(r.match)&&Number.isFinite(Date.parse(r.match.start))&&Date.parse(r.match.start)<=now&&r.metadata?.fields&&Number.isFinite(Date.parse(r.metadata.checkedAt))&&Date.parse(r.metadata.checkedAt)>=Date.parse(r.match.start)&&Date.parse(r.metadata.checkedAt)<=now);
 const fields={};
 for(const k of PLAYER_BIO_KEYS){
  const obs=eligible.filter(r=>typeof r.metadata.fields[k]==='string').map(r=>({value:r.metadata.fields[k],checkedAt:r.metadata.checkedAt,source:r.metadata.source})).sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt));
  if(!obs.length){fields[k]=null;continue;}
  const first=obs[0];
  fields[k]=obs.some(o=>o.value!==first.value&&(k==='birthDate'||Date.parse(o.checkedAt)===Date.parse(first.checkedAt)))?null:first;
 }
 const birth=fields.birthDate?.value;let age=null;
 if(dateOk(birth)&&birth<=cutoff){
  age=Number(cutoff.slice(0,4))-Number(birth.slice(0,4))-(cutoff.slice(5)<birth.slice(5)?1:0);
 }
 return {fields,age,observedMatches:eligible.length,cutoff};
}
function playerRecords(rows,league,docs,now=Date.now()){
 if(sourceScope(league)?.provider!=='ESPN')return {records:[],eligibleMatches:0,verifiedMatches:0};
 const ids=new Map();for(const r of rows)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 const eligible=rows.filter(r=>r?.provider==='ESPN'&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&final(r));
 const records=[];let verifiedMatches=0;
 for(const r of eligible){
  const doc=docs.get(r.date);
  if(doc?.sport!=='basketball'||doc.date!==r.date)continue;
  const b=boundBox(doc.matches?.[r.id],r,league,now);
  if(!b?.players)continue;
  verifiedMatches++;
  b.players.forEach((t,i)=>t.players.forEach(p=>records.push({playerId:p.playerId,name:p.name,teamId:t.teamId,team:i?r.b:r.a,opponent:i?r.a:r.b,match:r,starter:p.starter,didNotPlay:p.didNotPlay,stats:p.stats,checkedAt:doc.matches[r.id].playerBoxscore.checkedAt,metadata:boundPlayerMetadata(doc.matches[r.id],r,t,p,now)})));
 }
 return {records,eligibleMatches:eligible.length,verifiedMatches};
}
function playerDirectory(records){
 const out=new Map();
 for(const r of records){
  let p=out.get(r.playerId);
  if(!p){p={id:r.playerId,name:r.name,latest:r.match.start,teams:new Map(),appearances:0,reportedGames:0};out.set(r.playerId,p);}
  if(Date.parse(r.match.start)>Date.parse(p.latest)){p.latest=r.match.start;p.name=r.name;}
  p.teams.set(r.teamId,r.team);p.reportedGames++;if(!r.didNotPlay)p.appearances++;
 }
 return [...out.values()].map(p=>({...p,teams:[...p.teams].map(([id,name])=>({id,name}))})).sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
}
const SHOT_KEYS=[['FGM','FGA'],['3PM','3PA'],['FTM','FTA']];
function playerShooting(stats){
 const pairs={};
 for(const [m,a] of SHOT_KEYS)if(playerCount(stats?.[m])&&playerCount(stats?.[a])&&stats[m]<=stats[a]){pairs[m]=stats[m];pairs[a]=stats[a];}
 if(['FGM','FGA','3PM','3PA'].every(k=>k in pairs)&&(pairs['3PM']>pairs.FGM||pairs['3PA']>pairs.FGA||pairs['3PA']-pairs['3PM']>pairs.FGA-pairs.FGM))return {};
 if(SHOT_KEYS.flat().every(k=>k in pairs)&&(!playerCount(stats.PTS)||2*pairs.FGM+pairs['3PM']+pairs.FTM!==stats.PTS))return {};
 return pairs;
}
function advancedPlayerStats(sample){
 const shots=sample.filter(r=>!r.didNotPlay).map(r=>({stats:r.stats,pairs:playerShooting(r.stats)}));
 const total=(rows,k)=>rows.reduce((n,r)=>n+r.pairs[k],0),rates={};
 for(const [label,m,a] of [['FG%','FGM','FGA'],['3PT%','3PM','3PA'],['FT%','FTM','FTA']]){
  const rows=shots.filter(r=>m in r.pairs&&a in r.pairs),made=total(rows,m),attempted=total(rows,a);
  rates[label]={observed:rows.length,made:rows.length?made:null,attempted:rows.length?attempted:null,percent:attempted?100*made/attempted:null};
 }
 const efg=shots.filter(r=>['FGM','FGA','3PM','3PA'].every(k=>k in r.pairs)),ts=shots.filter(r=>SHOT_KEYS.flat().every(k=>k in r.pairs)&&playerCount(r.stats.PTS));
 const fg=total(efg,'FGA'),den=2*(total(ts,'FGA')+.44*total(ts,'FTA'));
 rates['eFG%']={observed:efg.length,percent:fg?100*(total(efg,'FGM')+.5*total(efg,'3PM'))/fg:null};
 rates['TS% (est.)']={observed:ts.length,percent:den?100*ts.reduce((n,r)=>n+r.stats.PTS,0)/den:null};
 return rates;
}
function playerTrend(sample,key){
 return [...sample].reverse().map(r=>{
  const p=playerShooting(r.stats);let value=null;
  if(key==='FG%')value=p.FGA>0?100*p.FGM/p.FGA:null;
  else if(key==='3PT%')value=p['3PA']>0?100*p['3PM']/p['3PA']:null;
  else if(key==='FT%')value=p.FTA>0?100*p.FTM/p.FTA:null;
  else if(['PTS','REB','AST','STL','BLK','TO'].includes(key)&&playerCount(r.stats[key]))value=r.stats[key];
  return {date:r.match.date,opponent:r.opponent,value};
 });
}
function playerCareer(records,id,league,cutoff,now=Date.now()){
 const b=sourceScope(league);
 if(!b||!known(id)||!dateOk(cutoff)||!Array.isArray(records))return null;
 const selected=records.filter(r=>r?.playerId===id&&r.match?.provider===b.provider&&typeof r.match.id==='string');
 const counts=new Map();for(const r of selected)counts.set(r.match.id,(counts.get(r.match.id)||0)+1);
 const clean=selected.filter(r=>{
  const m=r.match,at=Date.parse(m.start),checked=Date.parse(r.checkedAt);
  if(counts.get(m.id)!==1||!dateOk(m.date)||m.date>=cutoff||!Number.isFinite(at)||at>now||!Number.isFinite(checked)||checked<at||checked>now||!final(m)||m.sourceConflicts||!known(r.teamId)||![String(m.aId),String(m.bId)].includes(r.teamId)||typeof r.team!=='string'||!r.team.trim()||typeof r.name!=='string'||!r.name.trim()||typeof r.didNotPlay!=='boolean'||typeof r.starter!=='boolean'||r.didNotPlay&&r.starter||!r.stats||typeof r.stats!=='object'||Array.isArray(r.stats))return false;
  if(b.provider==='ESPN')return m.sourceContexts?.filter(c=>c?.provider==='ESPN').length===1&&m.sourceContexts.some(c=>c.provider==='ESPN'&&c.feed===b.feed)&&m.gender===league.gender;
  if(b.provider==='API-Basketball')return m.source===API_SOURCE&&m.leagueId===b.leagueId&&m.country===b.sourceCountry&&b.sourceNames.includes(m.competition)&&m.competitionType===(b.competitionType??'League')&&reviewedApiFixture(b,m);
  return false;
 }).sort((a,b)=>Date.parse(a.match.start)-Date.parse(b.match.start)||a.match.id.localeCompare(b.match.id));
 const seasons=new Map(),teams=new Map();
 const seasonKey=r=>seasonOf(r.match)??'unknown';
 for(const r of clean){
  const season=seasonKey(r),key=JSON.stringify([season,r.teamId]);
  if(!seasons.has(season))seasons.set(season,[]);seasons.get(season).push(r);
  if(!teams.has(key))teams.set(key,[]);teams.get(key).push(r);
 }
 const summarize=(rs,season,teamId=null)=>{
  const h=playerHistory(rs,id,cutoff,'all');
  return {season,teamId,team:teamId?rs.at(-1).team:null,teamNames:[...new Set(rs.map(r=>r.team))],first:rs[0].match.date,last:rs.at(-1).match.date,reported:h.reportedGames,appearances:h.appearances,starts:h.starts,dnp:b.provider==='ESPN'?h.dnp:null,metrics:h.metrics,shooting:h.shooting};
 };
 const seasonRows=[...seasons].map(([season,rs])=>summarize(rs,season)).sort((a,b)=>b.last.localeCompare(a.last));
 const teamRows=[...teams].map(([key,rs])=>{const [season,tid]=JSON.parse(key);return summarize(rs,season,tid);}).sort((a,b)=>b.last.localeCompare(a.last));
 const transitions=[];
 for(let i=1;i<clean.length;i++)if(clean[i].teamId!==clean[i-1].teamId)transitions.push({previousDate:clean[i-1].match.date,previousTeam:clean[i-1].team,previousSeason:seasonKey(clean[i-1]),nextDate:clean[i].match.date,nextTeam:clean[i].team,nextSeason:seasonKey(clean[i])});
 return {provider:b.provider,leagueId:league.id,playerId:id,name:clean.at(-1)?.name??null,first:clean[0]?.match.date??null,last:clean.at(-1)?.match.date??null,reported:clean.length,excluded:selected.length-clean.length,seasons:seasonRows,teams:teamRows,transitions:transitions.reverse(),basis:'observed_verified_match_history_not_complete_career'};
}
function playerHistory(records,id,cutoff,limit,teamId=''){
 if(!known(id)||!dateOk(cutoff)||![5,10,15,20,25,'all'].includes(limit))return null;
 const reported=records.filter(r=>r.playerId===id&&(!teamId||r.teamId===teamId)&&r.match.date<cutoff).sort((a,b)=>Date.parse(b.match.start)-Date.parse(a.match.start)||a.match.id.localeCompare(b.match.id));
 const played=reported.filter(r=>!r.didNotPlay),sample=limit==='all'?played:played.slice(0,limit);
 const metrics=Object.fromEntries(PLAYER_METRICS.map(k=>{
  const values=sample.map(r=>r.stats[k]).filter(v=>k==='seconds'?Number.isSafeInteger(v)&&v>=0&&v<=86400:playerCount(v));
  return [k,{observed:values.length,average:values.length?values.reduce((a,b)=>a+b,0)/values.length:null,total:values.length?values.reduce((a,b)=>a+b,0):null}];
 }));
 return {reportedGames:reported.length,appearances:played.length,dnp:reported.length-played.length,sample:sample.length,starts:sample.filter(r=>r.starter).length,metrics,shooting:advancedPlayerStats(sample),rows:sample};
}
function boundEvents(entry,r,league,now=Date.now()){
 const box=boundBox(entry,r,league,now),p=entry?.matchEvents,feed=league?.binding?.feed;
 if(!box||!p||p.basis!=='exact_final_espn_score_reconciled_plays'||p.source!==box.box.source||!Number.isFinite(Date.parse(p.checkedAt))||Date.parse(p.checkedAt)<Date.parse(r.start)||Date.parse(p.checkedAt)>now||!Array.isArray(p.events)||!p.events.length||p.events.length>4000)return null;
 const reg=feed==='basketball/mens-college-basketball'?2:4,len=reg===2?1200:feed==='basketball/nba'?720:600;
 if(!FEEDS.has(feed)||p.regulationPeriods!==reg)return null;
 const ids=box.box.teamIds,seen=new Set();let prev=[0,0],period=0,ticks=0;
 for(const e of p.events){
  if(!e||typeof e.id!=='string'||!/^[A-Za-z0-9_-]{1,80}$/.test(e.id)||seen.has(e.id)||!Number.isInteger(e.period)||e.period<1||e.period>20||e.period<period||e.period>period+1||!Number.isInteger(e.clockTenths)||e.clockTenths<0||e.clockTenths>10*(e.period<=reg?len:300)||e.period===period&&e.clockTenths>ticks||typeof e.clock!=='string'||typeof e.text!=='string'||!e.text.trim()||e.text.length>1000||typeof e.type!=='string'||!e.type.trim()||e.type.length>120||typeof e.scoring!=='boolean'||e.teamId!==null&&!ids.includes(e.teamId)||!Array.isArray(e.score)||e.score.length!==2||e.score.some(v=>!Number.isSafeInteger(v)||v<0||v>1000))return null;
  const cm=e.clock.match(/^(\d{1,2}):([0-5]\d)(?:\.(\d))?$/),sm=e.clock.match(/^(\d{1,2})\.(\d)$/);
  const parsed=cm?(Number(cm[1])*60+Number(cm[2]))*10+Number(cm[3]||0):sm?Number(sm[1])*10+Number(sm[2]):null;
  if(parsed!==e.clockTenths)return null;
  const d=e.score.map((v,i)=>v-prev[i]);
  if(d.some(v=>v<0)||(!e.scoring&&d.some(v=>v!==0)))return null;
  if(e.scoring){const side=ids.indexOf(e.teamId);if(side<0||![1,2,3,4].includes(d[side])||d[1-side]!==0)return null;}
  seen.add(e.id);prev=e.score;period=e.period;ticks=e.clockTenths;
 }
 if(period<reg||JSON.stringify(prev)!==JSON.stringify(box.box.score))return null;
 return p;
}
function periodEventSummary(p){
 const groups=[];let previous=[0,0];
 for(const e of p.events){
  let g=groups.at(-1);
  if(!g||g.period!==e.period){g={period:e.period,label:e.period>p.regulationPeriods?'OT'+(e.period-p.regulationPeriods):(p.regulationPeriods===2?'H':'Q')+e.period,points:[0,0],events:0,scoring:0};groups.push(g);}
  g.points=g.points.map((v,i)=>v+e.score[i]-previous[i]);g.events++;if(e.scoring)g.scoring++;
  previous=e.score;
 }
 return groups;
}
function lineupContinuity(games){
 const groups=new Map(),changes=[];
 let previous=null;
 for(const g of [...games].reverse()){
  const ids=g.starters.map(p=>p.playerId).sort(),key=JSON.stringify(ids);
  if(ids.length!==5||new Set(ids).size!==5)continue;
  const old=groups.get(key)??{players:g.starters.map(p=>({id:p.playerId,name:p.name})),games:0,wins:0,losses:0};
  const score=final(g.match),side=String(g.match.aId)===g.starters[0].teamId?0:1;
  old.games++;if(score){old.wins+=Number(score[side]>score[1-side]);old.losses+=Number(score[side]<score[1-side]);}
  groups.set(key,old);
  changes.push({date:g.match.date,opponent:g.opponent,retained:previous?ids.filter(id=>previous.includes(id)).length:null});
  previous=ids;
 }
 return {groups:[...groups.values()].sort((a,b)=>b.games-a.games),changes:changes.reverse()};
}
function lineupHistory(records,teamId,cutoff){
 if(!known(teamId)||!dateOk(cutoff))return [];
 const byMatch=new Map();
 for(const r of records){if(r.teamId!==teamId||r.match.date>=cutoff)continue;if(!byMatch.has(r.match.id))byMatch.set(r.match.id,[]);byMatch.get(r.match.id).push(r);}
 const out=[];
 for(const group of byMatch.values()){
  const starters=group.filter(r=>r.starter&&!r.didNotPlay);
  if(starters.length!==5||new Set(group.map(r=>r.playerId)).size!==group.length)continue;
  out.push({match:group[0].match,opponent:group[0].opponent,starters,bench:group.filter(r=>!r.starter&&!r.didNotPlay),dnp:group.filter(r=>r.didNotPlay)});
 }
 return out.sort((a,b)=>Date.parse(b.match.start)-Date.parse(a.match.start)||a.match.id.localeCompare(b.match.id));
}
const HISTORY_WINDOWS=[5,10,15,20,25];
function verifiedPeriods(r){
 const score=final(r),p=r.periodScores,format=r.halfScoreBasis;
 if(!score||r.periodScoreConflict||r.halfScoreConflict||r.periodScoreBasis==='provider_slots_unverified_format'||(r.provider==='API-Basketball'&&String(r.leagueId)==='116')||!['verified_quarter_sum','reported_halves'].includes(format))return null;
 const regular=format==='reported_halves'?2:4,point=v=>typeof v==='string'&&/^\d+$/.test(v)?Number(v):v;
 if(!Array.isArray(p)||p.length!==2||!p.every(Array.isArray)||p[0].length!==p[1].length||p[0].length<regular||p[0].length>20)return null;
 const nums=p.map(a=>a.map(point));
 if(nums.some(a=>a.some(v=>!Number.isSafeInteger(v)||v<0||v>1000))||nums.some((a,i)=>a.reduce((n,v)=>n+v,0)!==score[i]))return null;
 const result={};for(let i=0;i<regular;i++)result[(regular===2?'H':'Q')+(i+1)]=nums.map(a=>a[i]);
 if(regular===4){result.H1=nums.map(a=>a[0]+a[1]);result.H2=nums.map(a=>a[2]+a[3]);}
 if(r.halfScores!=null&&(!Array.isArray(r.halfScores)||r.halfScores.length!==2||r.halfScores.some((h,i)=>!Array.isArray(h)||h.length!==2||h.some((v,j)=>point(v)!==result['H'+(i+1)][j]))))return null;
 if(nums[0].length>regular)result.OT=nums.map(a=>a.slice(regular).reduce((n,v)=>n+v,0));
 return result;
}
function historyPeriods(sample,team){
 const keys=['Q1','Q2','Q3','Q4','H1','H2','OT'],out=Object.fromEntries(keys.map(k=>[k,{observed:0,wins:0,losses:0,ties:0,pointsFor:0,pointsAgainst:0}]));
 for(const r of sample){
  const p=verifiedPeriods(r),side=String(r.aId)===team?0:String(r.bId)===team?1:-1;if(!p||side<0)continue;
  for(const [k,v] of Object.entries(p)){const t=out[k],a=v[side],b=v[1-side];t.observed++;t.pointsFor+=a;t.pointsAgainst+=b;if(a>b)t.wins++;else if(a<b)t.losses++;else t.ties++;}
 }
 for(const t of Object.values(out)){t.pointsFor=t.observed?t.pointsFor/t.observed:null;t.pointsAgainst=t.observed?t.pointsAgainst/t.observed:null;t.winPct=t.observed?100*t.wins/t.observed:null;}
 return out;
}
function teamSeasonPerformance(rows,league,team,opponent,scope,cutoff,now=Date.now()){
 const b=sourceScope(league);
 if(!b||!known(team)||!dateOk(cutoff)||!['overall','home','away','h2h'].includes(scope)||scope==='h2h'&&(!known(opponent)||opponent===team)||b.provider==='Scores24'&&['home','away'].includes(scope))return null;
 const counts=new Map();for(const r of rows)counts.set(r?.id,(counts.get(r?.id)||0)+1);
 const groups=new Map();
 for(const r of rows){
  if(!r||r.provider!==b.provider||typeof r.id!=='string'||counts.get(r.id)!==1||!dateOk(r.date)||r.date>=cutoff||!Number.isFinite(Date.parse(r.start))||Date.parse(r.start)>now||!final(r)||r.sourceConflicts)continue;
  const season=seasonOf(r)??'unknown';
  if(!groups.has(season))groups.set(season,[]);groups.get(season).push(r);
 }
 return [...groups].map(([season,rs])=>{const h=history(rs,team,opponent,scope,rs.length,cutoff,now);return {season,matches:h.matches,wins:h.wins,losses:h.losses,winPct:h.winPct,pf:h.pointsFor,pa:h.pointsAgainst,margin:h.matches?h.pointsFor-h.pointsAgainst:null};}).filter(v=>v.matches>0).sort((a,b)=>b.season.localeCompare(a.season));
}
function performanceExport(rows){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 return '\ufeff'+[['Provider','League ID','Season scope','Cutoff','Entity type','Entity ID','Entity name','Scope','Window','Observed matches','Bar metric','Bar value','Bar n','Line metric','Line value','Line n'],...rows].map(row=>row.map(safe).join(',')).join('\r\n');
}
function performanceWindows(records,id,cutoff,teamId=''){
 return [5,10,15,20,25].map(n=>{
  const h=playerHistory(records,id,cutoff,n,teamId);if(!h)return null;
  const pts=h.metrics.PTS,min=h.metrics.seconds;
  return {label:String(n),sample:h.sample,bar:pts.average,line:min.average===null?null:min.average/60,barN:pts.observed,lineN:min.observed};
 }).filter(Boolean);
}
// Each metric has its own observed sample; zero remains a valid count.
function playerMetricWindows(records,id,cutoff,barMetric,lineMetric,teamId=''){
 if(!PLAYER_METRICS.includes(barMetric)||!PLAYER_METRICS.includes(lineMetric)||barMetric===lineMetric)return [];
 return [5,10,15,20,25].map(n=>{
  const h=playerHistory(records,id,cutoff,n,teamId);if(!h)return null;
  const b=h.metrics[barMetric],l=h.metrics[lineMetric];
  const value=(m,k)=>m.average===null?null:k==='seconds'?m.average/60:m.average;
  return {label:String(n),sample:h.sample,bar:value(b,barMetric),line:value(l,lineMetric),barN:b.observed,lineN:l.observed};
 }).filter(Boolean);
}
function teamPerformanceWindows(data){
 return [5,10,15,20,25].map(n=>{const h=data.windows[n];return {label:String(n),sample:h.matches,bar:h.matches?h.pointsFor-h.pointsAgainst:null,line:h.winPct,barN:h.matches,lineN:h.matches};});
}
// Shared two-axis window chart. Null observations leave gaps, never zero.
function performanceWindowSvg(points,title,barLabel,lineLabel,lineMax=null){
 if(!Array.isArray(points)||!points.length||points.length>25||points.some(p=>!p||typeof p.label!=='string'||!Number.isSafeInteger(p.sample)||p.sample<0||![p.barN,p.lineN].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=p.sample)||!['bar','line'].every(k=>p[k]===null?p[k+'N']===0:Number.isFinite(p[k])&&p[k+'N']>0)||p.line!==null&&p.line<0))return '';
 if(!points.some(p=>p.bar!==null||p.line!==null))return '';
 if(lineMax!==null&&(!Number.isFinite(lineMax)||lineMax<=0||points.some(p=>p.line!==null&&p.line>lineMax)))return '';
 const w=Math.max(680,points.length*105+124),h=330,l=62,right=62,top=48,bottom=248,span=bottom-top,step=(w-l-right)/points.length,x=i=>l+step*(i+.5);
 const bars=points.map(p=>p.bar).filter(Number.isFinite),lines=points.map(p=>p.line).filter(Number.isFinite);
 const bound=Math.max(5,Math.ceil(Math.max(0,...bars.map(Math.abs))/5)*5),low=bars.some(v=>v<0)?-bound:0,high=bound,limit=lineMax??Math.max(5,Math.ceil(Math.max(0,...lines)/5)*5);
 const by=v=>bottom-span*(v-low)/(high-low),ly=v=>bottom-span*v/limit,zero=by(0),num=v=>Number(v.toFixed(2)).toString();
 const grid=Array.from({length:5},(_,i)=>{const t=i/4,y=top+span*t;return '<line x1="'+l+'" x2="'+(w-right)+'" y1="'+y+'" y2="'+y+'" stroke="#cbd5e1"/><text x="'+(l-7)+'" y="'+(y+4)+'" text-anchor="end">'+num(high-(high-low)*t)+'</text><text x="'+(w-right+7)+'" y="'+(y+4)+'">'+num(limit*(1-t))+'</text>';}).join('');
 const columns=points.map((p,i)=>{if(p.bar===null)return '';const y=by(p.bar),height=Math.abs(zero-y),color=p.bar<0?'#dc2626':'#2563eb';return '<rect x="'+(x(i)-19)+'" y="'+Math.min(y,zero)+'" width="38" height="'+Math.max(height,1)+'" fill="'+color+'"><title>'+esc(barLabel+' '+num(p.bar)+' · n='+p.barN)+'</title></rect><text x="'+x(i)+'" y="'+(height>=18?(zero+y)/2+4:p.bar<0?y+13:y-5)+'" text-anchor="middle" font-weight="700" fill="'+(height>=18?'#fff':'#0f172a')+'">'+num(p.bar)+'</text>';}).join('');
 const segments=points.map((p,i)=>i&&p.line!==null&&points[i-1].line!==null?'<line x1="'+x(i-1)+'" y1="'+ly(points[i-1].line)+'" x2="'+x(i)+'" y2="'+ly(p.line)+'" stroke="#ea580c" stroke-width="2.5"/>':'').join('');
 const dots=points.map((p,i)=>p.line===null?'':'<circle cx="'+x(i)+'" cy="'+ly(p.line)+'" r="4" fill="#ea580c"><title>'+esc(lineLabel+' '+num(p.line)+' · n='+p.lineN)+'</title></circle><text x="'+x(i)+'" y="'+(ly(p.line)-9)+'" text-anchor="middle" font-weight="700" fill="#c2410c" stroke="#fff" stroke-width="2.5" paint-order="stroke">'+num(p.line)+'</text>').join('');
 const labels=points.map((p,i)=>'<text x="'+x(i)+'" y="272" text-anchor="middle">'+esc(p.label)+'</text><text x="'+x(i)+'" y="288" text-anchor="middle">n='+p.sample+'</text><text x="'+x(i)+'" y="304" text-anchor="middle">'+p.barN+' / '+p.lineN+'</text>').join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(title)+'" viewBox="0 0 '+w+' '+h+'" width="'+w+'" height="'+h+'" style="max-width:none;font-family:Arial,sans-serif;font-size:11px" fill="#0f172a"><title>'+esc(title)+'</title><rect width="'+w+'" height="'+h+'" fill="#fff"/><text x="'+l+'" y="17" font-size="14" font-weight="700">'+esc(title)+'</text><text x="7" y="36">'+esc(barLabel)+'</text><text x="'+(w-7)+'" y="36" text-anchor="end" fill="#c2410c">'+esc(lineLabel)+'</text>'+grid+'<line x1="'+l+'" x2="'+(w-right)+'" y1="'+zero+'" y2="'+zero+'" stroke="#64748b"/>'+columns+segments+dots+labels+'<text x="'+(w/2)+'" y="322" text-anchor="middle">Window / sample / metric n (bar / line)</text></svg>';
}
// Historical rank observations must predate kickoff. Do not substitute
// current standings or compare rankings from different table scopes.
// Exact fixture binding for historical odds and ranks; ambiguous entries
// must not be resolved by picking whichever row happens to be first.
// Index only the verified browser snapshot; callers of the pure historical
// helpers can still pass ordinary, mutable test fixtures.
const browserOverlayIndexes=new WeakMap();
function indexBrowserOverlay(doc){
 const index=new Map();
 for(const e of doc.entries){if(typeof e?.id!=='string')continue;const list=index.get(e.id)??[];list.push(e);index.set(e.id,list);}
 browserOverlayIndexes.set(doc,index);return doc;
}
function historicalOverlayEntry(row,overlay){
 if(!row||overlay?.version!==1||overlay.sport!=='basketball'||!Array.isArray(overlay.entries))return {entry:null,conflict:false};
 const identity=JSON.stringify([String(row.id),row.provider,String(row.aId),String(row.bId),row.start,row.date,row.competition,row.country??null,row.gender??null,row.discipline??null]);
 const cached=browserOverlayIndexes.get(overlay);
 const matches=cached?(cached.get(String(row.id))??[]):overlay.entries.filter(e=>e?.id===String(row.id));
 return {entry:matches.length===1&&matches[0].identity===identity?matches[0]:null,conflict:matches.length>0&&(matches.length!==1||matches[0].identity!==identity)};
}
function historicalRankPair(row,team,overlay=null){
 const side=String(row?.aId)===team?0:String(row?.bId)===team?1:-1;
 const kickoff=Date.parse(row?.start);
 if(side<0||!Number.isFinite(kickoff)||row.sourceConflicts||row.kickoffConfirmed===false)return null;
 const {entry,conflict}=historicalOverlayEntry(row,overlay),prior=entry?.ranks;
 const scope=r=>JSON.stringify([r.provider,r.season,r.league??null,r.scope??null,r.group??null,r.conference??null,r.split??null]);
 const valid=r=>r&&Number.isSafeInteger(r.rank)&&r.rank>0&&r.provider&&r.source&&r.season&&(r.league||r.scope)&&typeof r.checkedAt==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(r.checkedAt)&&Number.isFinite(Date.parse(r.checkedAt))&&Date.parse(r.checkedAt)<kickoff&&(r.effectiveAt==null||typeof r.effectiveAt==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(r.effectiveAt)&&Date.parse(r.effectiveAt)<=Date.parse(r.checkedAt));
 const pick=i=>{
  if(conflict||entry?.rankConflicts?.[i]===true)return null;
  const native=v=>row.provider!=='API-Basketball'||(v.provider==='API-Basketball'&&v.source==='https://api-sports.io/sports/basketball'&&v.basis==='observed_native_standings_before_kickoff'&&String(v.teamId)===String(i?row.bId:row.aId)&&v.leagueId===row.leagueId&&v.league===row.leagueId&&v.season===row.season&&typeof v.stage==='string'&&!!v.stage.trim()&&v.scope===v.stage&&typeof v.group==='string'&&!!v.group.trim()&&kickoff-Date.parse(v.checkedAt)<=86400000);
  const ranked=[prior?.[i],row.historicalRanks?.[i],row.standings?.[i]].filter(v=>valid(v)&&native(v)).sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt));
  const best=ranked[0];if(!best||ranked.some(r=>Date.parse(r.checkedAt)===Date.parse(best.checkedAt)&&(r.rank!==best.rank||scope(r)!==scope(best))))return null;
  return best;
 };
 const own=pick(side),opponent=pick(1-side),comparable=!!own&&!!opponent&&scope(own)===scope(opponent)&&(row.provider!=='API-Basketball'||Date.parse(own.checkedAt)===Date.parse(opponent.checkedAt));
 return {ownRank:own?.rank??null,opponentRank:opponent?.rank??null,rankDifference:comparable?opponent.rank-own.rank:null,comparable,ownRankCheckedAt:own?.checkedAt??null,opponentRankCheckedAt:opponent?.checkedAt??null};
}
function historicalPreOdds(row,team,overlay=null){
 const empty={ownOdds:null,opponentOdds:null,oddsCheckedAt:null,oddsBasis:null};
 const side=String(row?.aId)===team?0:String(row?.bId)===team?1:-1,start=Date.parse(row?.start);
 if(side<0||!Number.isFinite(start)||row.sourceConflicts||row.kickoffConfirmed===false)return empty;
 const {entry,conflict}=historicalOverlayEntry(row,overlay);
 if(conflict||entry?.prematchConflict===true)return empty;
 const valid=r=>{
  const p=r?.priceInfo,at=Date.parse(p?.checkedAt),phase=String(p?.phase||'').toLowerCase();
  return r?.start===row.start&&typeof p?.checkedAt==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(p.checkedAt)&&Number.isFinite(at)&&at<start&&p.inPlay!==true&&!['live','inplay','in_play'].includes(phase)&&(p.inPlay===false||['prematch','pre_match','pregame','open','opening','close','closing'].includes(phase))&&Array.isArray(r.prices)&&r.prices.length===2&&r.prices.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1);
 };
 const candidates=[{row:entry?.prematch,basis:'historical_overlay'},{row,basis:'fixture_observation'}].filter(c=>valid(c.row)).sort((a,b)=>Date.parse(b.row.priceInfo.checkedAt)-Date.parse(a.row.priceInfo.checkedAt));
 const best=candidates[0];if(!best)return empty;
 const at=Date.parse(best.row.priceInfo.checkedAt);
 if(candidates.some(c=>Date.parse(c.row.priceInfo.checkedAt)===at&&c.row.prices.some((v,i)=>v!==best.row.prices[i])))return empty;
 return {ownOdds:best.row.prices[side],opponentOdds:best.row.prices[1-side],oddsCheckedAt:best.row.priceInfo.checkedAt,oddsBasis:best.basis};
}
// First and last observed prematch pairs, not official opening/closing prices.
function basketballPrematchHistory(row,doc,now=Date.now()){
 if(!row||row.sourceConflicts||row.kickoffConfirmed===false||!dateOk(row.date)||doc?.sport!=='basketball'||doc.date!==row.date||!Array.isArray(doc.records)||!Number.isFinite(now))return [];
 const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
 const kick=stamp(row.start),id=v=>typeof v==='string'&&v.trim()&&!['0','-1','-2','null','unknown','undefined'].includes(v.toLowerCase());
 if(!Number.isFinite(kick)||!id(row.id)||!id(String(row.aId??''))||!id(String(row.bId??''))||String(row.aId)===String(row.bId))return [];
 const norm=v=>String(v??'').trim().toLowerCase().replace(/[- ]/g,'_'),groups=new Map();
 for(const q of doc.records){
  if(!q||q.matchId!==row.id||q.market!=='moneyline'||q.period!=='match'||q.unit!=='winner'||q.line!==''||!['A','B'].includes(q.selection)||q.identityVerified!==true||q.sameBookmaker!==true||typeof q.provider!=='string'||!q.provider.trim()||typeof q.source!=='string'||!q.source.startsWith('https://'))continue;
  const b=q.dailyBinding;
  if(!b||!['id','aId','bId','start'].every(k=>Object.hasOwn(b,k)&&String(b[k])===String(row[k]))||Object.keys(b).some(k=>!['id','aId','bId','start','provider'].includes(k))||b.provider!=null&&b.provider!==row.provider||q.a!==row.a||q.b!==row.b)continue;
  const book=typeof q.bookmaker==='string'?q.bookmaker.trim():'',bk=norm(book);
  if(!book||['unknown','not_disclosed','n/a','none','null','undefined','_','—','ไม่ระบุ_bookmaker','ไม่ระบุ'].includes(bk))continue;
  const at=stamp(q.checkedAt),phase=norm(q.phase),stage=norm(q.stage);
  const live=q.inPlay===true||[phase,stage].some(v=>['live','inplay','in_play'].includes(v));
  const historical=[phase,stage].some(v=>['open','opening','close','closing','previous','final','historical','history'].includes(v));
  const pre=q.inPlay===false||[phase,stage].some(v=>['prematch','pre_match','pregame','pre_game'].includes(v));
  if(!pre||live||historical||['archive_verified_pair','last_price_change'].includes(norm(q.observationBasis))||!Number.isFinite(at)||at>=kick||at>now||typeof q.price!=='number'||!Number.isFinite(q.price)||q.price<=1||q.price>=100000)continue;
  const key=JSON.stringify([q.provider,q.source,bk]);
  if(!groups.has(key))groups.set(key,{provider:q.provider,source:q.source,bookmaker:book,times:new Map()});
  const g=groups.get(key);
  if(!g.times.has(at))g.times.set(at,[new Set(),new Set()]);
  g.times.get(at)[q.selection==='A'?0:1].add(q.price);
 }
 return [...groups.values()].map(g=>{
  const points=[...g.times.entries()].filter(([,p])=>p.every(v=>v.size===1)).sort((a,b)=>a[0]-b[0]).map(([at,p])=>({checkedAt:new Date(at).toISOString(),a:[...p[0]][0],b:[...p[1]][0]}));
  return {provider:g.provider,source:g.source,bookmaker:g.bookmaker,points,first:points[0]??null,last:points.at(-1)??null,conflictOrIncomplete:g.times.size-points.length};
 }).filter(g=>g.points.length).sort((a,b)=>a.bookmaker.localeCompare(b.bookmaker)||a.provider.localeCompare(b.provider)||a.source.localeCompare(b.source));
}
// V8.24: verified observed prices in chronological order; no interpolation.
function basketballOddsWindow(group,kickoff,hours='all'){
 const start=Date.parse(kickoff);
 if(!Number.isFinite(start)||!['all','6','12','24','48','72'].includes(String(hours))||!Array.isArray(group?.points))return [];
 const from=hours==='all'?-Infinity:start-Number(hours)*3600000,seen=new Map();
 for(const p of group.points){
  const at=Date.parse(p?.checkedAt);
  if(typeof p?.checkedAt!=='string'||!/(?:Z|[+-]\d\d:\d\d)$/.test(p.checkedAt)||!Number.isFinite(at)||at<from||at>=start||![p.a,p.b].every(v=>Number.isFinite(v)&&v>1&&v<100000))continue;
  if(!seen.has(at))seen.set(at,p);else if(seen.get(at)?.a!==p.a||seen.get(at)?.b!==p.b)seen.set(at,null);
 }
 return [...seen.entries()].filter(([,v])=>v).sort((a,b)=>a[0]-b[0]).map(([,v])=>v);
}
function basketballOddsMovementSvg(points,title){
 if(!Array.isArray(points)||!points.length||points.length>30||points.some((p,i)=>!p||!Number.isFinite(Date.parse(p.checkedAt))||i&&Date.parse(p.checkedAt)<=Date.parse(points[i-1].checkedAt)||![p.a,p.b].every(v=>Number.isFinite(v)&&v>1&&v<100000)))return '';
 const prices=points.flatMap(p=>[p.a,p.b]),lo=Math.max(1,Math.floor((Math.min(...prices)-.05)*10)/10),hi=Math.max(lo+.2,Math.ceil((Math.max(...prices)+.05)*10)/10);
 const w=Math.max(740,points.length*100+120),h=350,l=68,r=44,top=65,bottom=250,x=i=>l+(w-l-r)*(i+.5)/points.length,y=v=>bottom-(v-lo)*(bottom-top)/(hi-lo),fmt=v=>v.toFixed(2),colors=['#15803d','#ea580c'];
 const grid=Array.from({length:5},(_,i)=>{const v=lo+(hi-lo)*i/4,yy=y(v);return '<line x1="'+l+'" x2="'+(w-r)+'" y1="'+yy+'" y2="'+yy+'" stroke="#dbe3ed"/><text x="'+(l-8)+'" y="'+(yy+4)+'" text-anchor="end">'+fmt(v)+'</text>';}).join('');
 const lines=['a','b'].map((key,j)=>points.map((p,i)=>{
 const yy=y(p[key]),near=Math.abs(y(p.a)-y(p.b))<18,prev=points[i-1];
 return (prev?'<line x1="'+x(i-1)+'" y1="'+y(prev[key])+'" x2="'+x(i)+'" y2="'+yy+'" stroke="'+colors[j]+'" stroke-width="2" stroke-dasharray="6 4"/>':'')+'<circle cx="'+x(i)+'" cy="'+yy+'" r="4" fill="'+colors[j]+'"><title>'+esc(p.checkedAt+' '+key.toUpperCase()+' '+fmt(p[key]))+'</title></circle><text x="'+x(i)+'" y="'+(yy-9-(near&&j?15:0))+'" text-anchor="middle" font-weight="700" fill="'+colors[j]+'" stroke="white" stroke-width="2" paint-order="stroke">'+fmt(p[key])+'</text>';
 }).join('')).join('');
 const labels=points.map((p,i)=>{const local=new Date(Date.parse(p.checkedAt)+7*3600000).toISOString();return '<text x="'+x(i)+'" y="274" text-anchor="middle">'+local.slice(5,10)+'</text><text x="'+x(i)+'" y="289" text-anchor="middle">'+local.slice(11,19)+'</text>';}).join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(title)+'" viewBox="0 0 '+w+' '+h+'" width="'+w+'" height="'+h+'" style="max-width:none;font:12px Arial,sans-serif" fill="#0f172a"><rect width="'+w+'" height="'+h+'" fill="white"/><text x="'+l+'" y="22" font-size="15" font-weight="bold">'+esc(title)+'</text><text x="'+l+'" y="42" fill="'+colors[0]+'">A · green dashed</text><text x="'+(l+155)+'" y="42" fill="'+colors[1]+'">B · orange dashed</text>'+grid+lines+labels+'<text x="'+w/2+'" y="326" text-anchor="middle">Observation sequence · Bangkok time (UTC+7) · equal spacing, not elapsed-time scale</text></svg>';
}
function basketballOddsMovementCsv(row,group,points){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 const head=['Match ID','Date','Team A','Team B','Bookmaker','Provider','Source','Checked at UTC','Price A','Price B','Change A from first','Change B from first'];
 const first=points[0];
 return '\ufeff'+[head,...points.map(p=>[row.id,row.date,row.a,row.b,group.bookmaker,group.provider,group.source,p.checkedAt,p.a,p.b,Number((p.a-first.a).toFixed(4)),Number((p.b-first.b).toFixed(4))])].map(row=>row.map(safe).join(',')).join('\r\n');
}
function rankTrendSvg(points,name,odds=false){
 if(!Array.isArray(points)||!points.length||points.length>25||points.some(p=>!p||!dateOk(p.date)))return '';
 const series=odds?[['ownOdds','#15803d'],['opponentOdds','#ea580c']]:[['ownRank','#2563eb'],['opponentRank','#dc2626']];
 const valid=(v)=>odds?Number.isFinite(v)&&v>1:Number.isSafeInteger(v)&&v>0;
 const values=points.flatMap(p=>series.map(([k])=>p[k]).filter(valid));
 if(!values.length)return '';
 const w=Math.max(700,points.length*78+124),h=340,l=62,r=62,top=54,bottom=264,span=bottom-top,step=(w-l-r)/points.length,x=i=>l+step*(i+.5);
 const hi=odds?Math.max(2,Math.ceil(Math.max(...values))):Math.max(5,Math.ceil(Math.max(...values)/5)*5);
 const lo=1, y=v=>odds?bottom-span*(v-lo)/(hi-lo):top+span*(v-lo)/(hi-lo);
 const differences=points.map(p=>p.comparable&&Number.isSafeInteger(p.rankDifference)&&valid(p.ownRank)&&valid(p.opponentRank)&&p.rankDifference===p.opponentRank-p.ownRank?p.rankDifference:null);
 const bound=Math.max(4,Math.ceil(Math.max(0,...differences.filter(Number.isFinite).map(Math.abs))/4)*4),by=v=>top+span*(bound-v)/(2*bound),zero=by(0);
 const num=v=>Number(v.toFixed(2)).toString();
 const grid=[0,.25,.5,.75,1].map(t=>{const yy=top+span*t;return '<line x1="'+l+'" x2="'+(w-r)+'" y1="'+yy+'" y2="'+yy+'" stroke="#cbd5e1"/><text x="'+(w-r+6)+'" y="'+(yy+4)+'">'+num(odds?hi-(hi-lo)*t:lo+(hi-lo)*t)+'</text>'+(!odds?'<text x="'+(l-6)+'" y="'+(yy+4)+'" text-anchor="end">'+num(bound*(1-2*t))+'</text>':'')}).join('');
 const bars=odds?'':differences.map((v,i)=>{if(v===null)return '';const yy=by(v),height=Math.abs(yy-zero),color=v>=0?'#2563eb':'#dc2626';return '<rect x="'+(x(i)-15)+'" y="'+Math.min(yy,zero)+'" width="30" height="'+Math.max(1,height)+'" fill="'+color+'" opacity=".65"/><text x="'+x(i)+'" y="'+(height>=17?(yy+zero)/2+4:yy-5)+'" text-anchor="middle" fill="'+(height>=17?'#fff':'#0f172a')+'">'+num(v)+'</text>'}).join('');
 const lines=series.map(([k,c],j)=>points.map((p,i)=>{
  const v=p[k];if(!valid(v))return '';
  const yy=y(v),near=valid(p[series[1-j][0]])&&Math.abs(yy-y(p[series[1-j][0]]))<18;
  const seg=i&&valid(points[i-1][k])?'<line x1="'+x(i-1)+'" y1="'+y(points[i-1][k])+'" x2="'+x(i)+'" y2="'+yy+'" stroke="'+c+'" stroke-width="2" '+(odds?'stroke-dasharray="6 4"':'')+'/>':'';
  return seg+'<circle cx="'+x(i)+'" cy="'+yy+'" r="4" fill="'+c+'"><title>'+esc(p.date+' '+p.opponent+' '+k+' '+v)+'</title></circle><text x="'+x(i)+'" y="'+(yy-9-(near&&j?14:0))+'" text-anchor="middle" font-weight="700" fill="'+c+'" stroke="#fff" stroke-width="2.5" paint-order="stroke">'+num(v)+'</text>';
 }).join('')).join('');
 const labels=points.map((p,i)=>'<text x="'+x(i)+'" y="287" text-anchor="middle">'+esc(p.date.slice(5))+'</text><circle cx="'+x(i)+'" cy="302" r="3.5" fill="'+(p.margin>0?'#2563eb':p.margin<0?'#dc2626':'#64748b')+'"/>').join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(name+(odds?' prematch odds':' historical ranks'))+'" viewBox="0 0 '+w+' '+h+'" width="'+w+'" height="'+h+'" style="max-width:none;font-family:Arial,sans-serif;font-size:11px" fill="#0f172a"><rect width="'+w+'" height="'+h+'" fill="#fff"/><text x="'+l+'" y="20" font-size="14" font-weight="700">'+esc(name)+'</text><text x="8" y="38">'+(odds?'':'Rank difference')+'</text><text x="'+(w-8)+'" y="38" text-anchor="end">'+(odds?'Prematch odds':'Rank (1 = best)')+'</text>'+grid+(!odds?'<line x1="'+l+'" x2="'+(w-r)+'" y1="'+zero+'" y2="'+zero+'" stroke="#64748b"/>':'')+bars+lines+labels+'<text x="'+w/2+'" y="326" text-anchor="middle">Match history · Win / Lose</text></svg>';
}
function historicalComparison(rows,league,a,b,scope,size,cutoff,now=Date.now(),overlay=null){
 const provider=sourceScope(league)?.provider;
 if(!provider||!known(a)||!known(b)||a===b||!['overall','home','away','h2h'].includes(scope)||!HISTORY_WINDOWS.includes(size)||!dateOk(cutoff)||!Number.isFinite(now))return null;
 if(provider==='Scores24'&&['home','away'].includes(scope))return null;
 const ids=new Map();for(const r of rows)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 const clean=rows.filter(r=>r?.provider===provider&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&r.date<cutoff&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&final(r));
 const make=(id,opp)=>{const windows=Object.fromEntries(HISTORY_WINDOWS.map(n=>[n,history(clean,id,opp,scope,n,cutoff,now)])),sample=windows[size];return {windows,sample,periods:historyPeriods(sample.rows,id),trend:[...sample.rows].reverse().map(r=>{const p=final(r),i=String(r.aId)===id?0:1;return {date:r.date,opponent:i?r.a:r.b,pf:p[i],pa:p[1-i],margin:p[i]-p[1-i],...historicalRankPair(r,id,overlay),...historicalPreOdds(r,id,overlay)};})};};
 return {a:make(a,b),b:make(b,a),scope,size,cutoff};
}
// Aggregate only measured detail cells; do not turn unsupported scopes into zero.
function leagueCoverageGroups(master,report,dimension,metric){
 if(!Array.isArray(master)||!Array.isArray(report)||!['country','region','gender','provider'].includes(dimension)||!['period','boxscore','players','lineups','shooting','events'].includes(metric))return [];
 const byId=new Map(report.map(r=>[r.id,r])),groups=new Map();
 if(byId.size!==report.length||report.length!==master.length||master.some(l=>!byId.has(l.id)))return [];
 for(const l of master){
  const r=byId.get(l.id),key=dimension==='provider'?sourceScope(l)?.provider??'Unmapped':l[dimension]??'Unknown';
  if(!groups.has(key))groups.set(key,{key,total:0,mapped:0,observed:0,eligible:0,available:0,unmeasuredLeagues:0});
  const g=groups.get(key);g.total++;if(sourceScope(l))g.mapped++;if(r.status==='observed_matches')g.observed++;
  const c=r.detailCoverage?.[metric];
  if(c&&Number.isSafeInteger(c.eligible)&&Number.isSafeInteger(c.available)&&c.available>=0&&c.eligible>=c.available){g.eligible+=c.eligible;g.available+=c.available;}else g.unmeasuredLeagues++;
 }
 return [...groups.values()].map(g=>({...g,mappingPct:100*g.mapped/g.total,coveragePct:g.eligible?100*g.available/g.eligible:null,missing:g.eligible-g.available,to90:g.eligible?Math.max(0,Math.ceil(g.eligible*9/10)-g.available):null})).sort((a,b)=>(b.to90??-1)-(a.to90??-1)||a.key.localeCompare(b.key));
}
// Per-league 20-module checklist. Code support is not data coverage.
// Per-field goals mirror the daily quality audit; aggregate percentages
// must not hide a missing rank, score or price column.
const LEAGUE_FIELD_TARGETS=[
 [100,['วันแข่งขัน','เวลาแข่งขัน','ประเทศ','ลีก / ทัวร์นาเมนต์','ประเภทการแข่งขัน','ทีม A','ทีม B','สถานะ','สกอร์','คะแนนรายช่วงไม่มีข้อมูลขัดแย้ง']],
 [95,['อันดับลีก A','อันดับลีก B','อันดับฤดูกาลก่อน A','อันดับฤดูกาลก่อน B','ชนะ A','แพ้ A','Win % A','ชนะ B','แพ้ B','Win % B','Q1','Q2','Q3','Q4','H1','H2','คะแนน OT (มีช่วงต่อเวลาจากต้นทาง)','คะแนนรายช่วงตรงกับผลจบ','รูปแบบช่วงคะแนนที่ยืนยันแล้ว']],
 [90,['ราคา A','ราคา B','ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.']]
];
function leagueDailyFieldGoals(columns){
 const cols=Array.isArray(columns)?columns:[],counts=new Map();
 for(const c of cols)if(c&&typeof c.name==='string')counts.set(c.name,(counts.get(c.name)||0)+1);
 return LEAGUE_FIELD_TARGETS.flatMap(([target,names])=>names.map(name=>{
  const c=counts.get(name)===1?cols.find(x=>x.name===name):null;
  const valid=c&&Number.isSafeInteger(c.eligible)&&Number.isSafeInteger(c.available)&&c.eligible>=c.available&&c.available>=0;
  const eligible=valid?c.eligible:null,available=valid?c.available:null;
  const pct=eligible?Math.round(10000*available/eligible)/100:null;
  const gap=eligible?Math.max(0,Math.ceil(eligible*target/100)-available):null;
  return {name,target,eligible,available,pct,gap,state:!valid?'unmeasured':!eligible?'no_sample':gap?'below_target':'target_met'};
 }));
}
function leagueModuleMatrix(league,reports={},day,now=Date.now()){
 if(!league||!dateOk(day)||!Number.isFinite(now))return [];
 const binding=sourceScope(league),provider=binding?.provider??null;
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 const valid=(d,basis)=>d?.schema===1&&d.sport==='basketball'&&d.basis===basis&&Number.isFinite(Date.parse(d.checkedAt))&&Date.parse(d.checkedAt)<=now;
 const find=rs=>{const hits=Array.isArray(rs)?rs.filter(v=>v?.id===league.id):[];return hits.length===1?hits[0]:null;};
 const rd=valid(reports.readiness,'retained_native_fixture_observations_not_worldwide_coverage')?find(reports.readiness.leagues):null;
 const m=rd?.provider===provider&&rd?.mappingStatus===league.status?rd:null;
 const daily=valid(reports.daily,'priority_a_exact_native_daily_column_observations')?find(reports.daily.days?.find(v=>v.date===day)?.leagues):null;
 const d=daily?.provider===provider?daily:null;
 const hist=valid(reports.historical,'retained_historical_observations_not_fixture_completeness')?find(reports.historical.leagues):null;
 const h=hist?.provider===provider?hist.windows?.find(w=>w.days===365):null;
 const metric=c=>c&&count(c.eligible)&&count(c.available)&&c.available<=c.eligible?{eligible:c.eligible,available:c.available}:null;
 const sum=cs=>cs.length&&cs.every(c=>metric(c))?{eligible:cs.reduce((n,c)=>n+c.eligible,0),available:cs.reduce((n,c)=>n+c.available,0)}:null;
 const cols=Array.isArray(d?.columns)?d.columns:[],oddsCols=['ราคา A','ราคา B'].map(k=>cols.find(c=>c.name===k));
 const fieldGoals=leagueDailyFieldGoals(cols);
 const result=[];
 function add(name,target,nav,cell,note,observed=null,feature=false,stamp=null,fields=null){
  const c=metric(cell),pct=c?.eligible?Math.round(10000*c.available/c.eligible)/100:null;
  let state=!binding&&name!=='Basketball League Master'?'unmapped':c?.eligible?(100*c.available>=target*c.eligible?'target_met':'below_target'):c?'no_sample':count(observed)?(observed?'observed_only':'no_sample'):feature?'feature_only':'unmeasured';
  let toTarget=c?.eligible?Math.max(0,Math.ceil(c.eligible*target/100)-c.available):null;
  if(fields&&binding){
   const measured=fields.filter(f=>f.eligible>0),gaps=measured.filter(f=>f.state==='below_target');
   if(!measured.length)state=d?.status==='no_matching_rows'?'no_sample':'unmeasured';
   if(measured.length){
    toTarget=measured.reduce((n,f)=>n+f.gap,0);
    state=gaps.length?'below_target':fields.some(f=>f.state==='unmeasured')?'partial_scope':'target_met';
   }
   note+=' · ผ่าน '+measured.filter(f=>f.state==='target_met').length+'/'+measured.length+' คอลัมน์ที่มีตัวอย่าง · ยังไม่วัด '+fields.filter(f=>f.state==='unmeasured').length+' · เป้าหมายแต่ละคอลัมน์ 90–100%';
  }
  result.push({no:result.length+1,name,target,nav,state,eligible:c?.eligible??null,available:c?.available??null,pct,toTarget,observed:count(observed)?observed:null,note,checkedAt:stamp,fields});
 }
 const rt=m?reports.readiness.checkedAt:null,dt=d?reports.daily.checkedAt:null,ht=h?reports.historical.checkedAt:null;
 const finals=count(m?.completed)?m.completed:null;
 const histNote='ผลจบในคลังย้อนหลัง 365 วัน ไม่ใช่ความครบถ้วนการแข่งขันทั่วโลก';
 const hourly=reports.hourly;
 const health=valid(hourly,'hourly_retained_evidence_not_live_source_validation')?hourlyLeagueRows(hourly,reports.master?.leagues,now):null;
 const dailyHealth=health?.rows.find(r=>r.id===league.id&&r.date===day);
 add('Basketball League Master',100,'league',{eligible:1,available:binding?1:0},'รหัสลีกที่ตรวจสอบแล้ว ไม่ใช่หลักฐานว่าแมตช์ครบ');
 add('Daily Matches',90,'daily',sum(cols),'เซลล์ที่วัดได้ '+day+' · '+(d?.measurement??'ยังไม่มีรายงาน')+' · ตรวจรายคอลัมน์ใน Priority A Columns',null,false,dt,fieldGoals);
 add('Upcoming Fixtures',90,'upcoming',null,'จำนวนแมตช์ล่วงหน้าในรายงาน readiness; ไม่ทราบจำนวนทั้งหมด',m?.upcoming,false,rt);
 const lifecycle=historicalResultLifecycle(h);
 add('Historical Results',90,'historyavailability',lifecycle?{eligible:lifecycle.eligibleResultRows,available:lifecycle.verified_final}:null,lifecycle?'เฉพาะผลจบเทียบกับรายการอดีตที่มีหลักฐานในคลัง 365 วัน; ไม่ใช่ Coverage ตารางแข่งทั้งหมด':h?'ผลจบในคลัง 365 วัน; ไม่ทราบตัวหารแมตช์ทั้งหมด':'ผลจบในช่วง readiness; ยังไม่มีรายงาน 365 วัน',h?h.verifiedFinals:finals,false,h?ht:rt);
 add('Historical Ranking',95,'historical',h?.metrics?.rankA,histNote+' · อันดับฝั่ง A ก่อนแข่ง',null,false,ht);
 add('Opponent Ranking',95,'historical',h?.metrics?.rankB,histNote+' · อันดับฝั่ง B ก่อนแข่ง',null,false,ht);
 add('Odds Database',90,'daily',sum(oddsCols),'ราคา A/B รายวัน นับเซลล์ ไม่ใช่จำนวนคู่ที่มีราคาครบ',null,false,dt,fieldGoals.filter(f=>['ราคา A','ราคา B'].includes(f.name)));
 add('Odds History',90,'historical',null,'ราคาเปิดและการเปลี่ยนแปลงภายในแมตช์: ยังไม่มีตัววัดรายลีก');
 const profiles=teamProfileInventory(reports.historical,league,now);
 add('Team Profile',90,'historyavailability',profiles?.history,profiles?'ทีม-ฤดูกาลที่มีผลจบอย่างน้อย 1 นัดในคลัง 365 วัน · ไม่ใช่ความครบถ้วนโปรไฟล์หรือรายชื่อทีมทั้งหมด':'มีหน้าประวัติทีม; จำนวนโปรไฟล์ที่ครบยังไม่ได้วัด',null,!!binding,profiles?.checkedAt??null);
 if(profiles&&result.at(-1).state==='target_met')result.at(-1).state='partial_scope';
 const playerInv=playerProfileInventory(reports.readiness,league,now);
 add('Player Profile',90,'modules',playerInv?.completeBiography??playerInv?.appearance,playerInv?'ตัวหารเฉพาะผู้เล่น-ฤดูกาลจาก boxscore ที่ยืนยัน · '+(playerInv.completeBiography?'ประวัติส่วนตัวครบ 6 ช่อง':'พบการลงเล่น; ประวัติส่วนตัวยังไม่รองรับ')+' · ไม่ใช่ทะเบียนผู้เล่นทั้งหมด':'จำนวนแมตช์ที่มี Player Stats เป็นข้อมูลตั้งต้น ไม่ใช่ Coverage โปรไฟล์',playerInv?null:m?.detailCoverage?.players?.available,false,playerInv?.checkedAt??rt);
 if(playerInv&&result.at(-1).state==='target_met')result.at(-1).state='partial_scope';
 add('Team Form',90,'historyavailability',profiles?.windows.find(w=>w.size===25),'Overall 25 นัดต่อทีม-ฤดูกาลในคลัง · Home/Away แยกในรายงาน · ไม่ใช่ตารางแข่งทั้งหมด',profiles?null:finals,false,profiles?.checkedAt??rt);
 if(profiles&&result.at(-1).state==='target_met')result.at(-1).state='partial_scope';
 add('H2H',90,'analysis',null,'รองรับคู่ทีมที่เลือก; ยังไม่ได้วัดจำนวนคู่ที่มีประวัติครบ',null,!!binding);
 const lineupInv=lineupCoverageInventory(reports.readiness,league,now);
 add('Lineups',90,'modules',lineupInv?.startingFive??m?.detailCoverage?.lineups,lineupInv?'Starting Five ที่ยืนยันทั้งสองทีม · ตัวสำรองที่ลงสนามและความต่อเนื่องแยกตรวจสอบ · ไม่ใช่รายชื่อก่อนแข่ง':'แมตช์ผลจบที่รองรับรายชื่อตัวจริงและสำรอง',null,false,rt);
 if(lineupInv&&result.at(-1).state==='target_met'&&(lineupInv.benchBothObserved.pct<90||lineupInv.continuity.pct===null||lineupInv.continuity.pct<90))result.at(-1).state='partial_scope';
 const statInv=matchStatisticsCoverage(reports.readiness,league,now);
 add('Match Statistics',90,'modules',statInv?.groups.teamBox??m?.detailCoverage?.boxscore,'Team Box Score · Quarter/Half, Shooting, estimated ratings และ Events แยกวัดรายกลุ่ม',null,false,rt);
 if(statInv&&result.at(-1).state==='target_met'&&Object.entries(statInv.groups).some(([k,v])=>!v||v.pct===null||v.pct<(['period','quarters','halves'].includes(k)?95:90)))result.at(-1).state='partial_scope';
 add('Ranking Graph',95,'historical',h?.metrics?.comparable,'แมตช์ที่อันดับทั้งสองฝ่ายเปรียบเทียบได้ในขอบเขตเดียวกัน',null,false,ht);
 add('Odds Graph',90,'historical',h?.metrics?.odds,'แมตช์ที่มีราคา A/B ก่อนเริ่มจากหลักฐานจริง',null,false,ht);
 add('Data Quality',90,'prioritycolumns',sum(cols),'ความครบถ้วนของเซลล์ที่วัดได้ ณ '+day+' ไม่ใช่ทุกคอลัมน์ทั่วโลก',null,false,dt,fieldGoals);
 add('Auto Update',100,'coverage',null,dailyHealth?'รายงานรายลีก ณ '+health.checkedAt+' · '+(health.fresh?'ไม่เกิน 1 ชั่วโมง':'รายงานเก่า')+' · '+dailyHealth.status+' · ยังไม่มีหลักฐาน SLA ต่อลีก':'ระบบรายชั่วโมงส่วนกลาง; ยังไม่มีหลักฐาน SLA ต่อลีก',null,true,health?.checkedAt??null);
 add('Performance',100,'performance',null,'ยังไม่มีการวัดความเร็วหน้าเว็บจริงรายลีก',null,true);
 add('CSV / Excel Export',100,'historical',null,'รองรับ CSV ที่ Excel เปิดได้; ยังไม่รับรอง XLSX หรือทุกรายงาน',null,true);
 return result;
}
// Season summaries are retained observations, not complete season schedules.
function historicalResultLifecycle(window){
 const v=window?.resultLifecycle,keys=['verified_final','invalid_final','deferred_or_cancelled','unresolved_past','other_review'],count=n=>Number.isSafeInteger(n)&&n>=0;
 if(!v||!keys.every(k=>count(v[k]))||!count(v.observedRows)||v.observedRows!==keys.reduce((n,k)=>n+v[k],0)||v.verified_final!==window.verifiedFinals||!count(v.duplicateAssignmentsExcluded))return null;
 const eligible=v.verified_final+v.invalid_final+v.unresolved_past,pct=eligible?Math.round(10000*v.verified_final/eligible)/100:null,gap=eligible?Math.max(0,Math.ceil(.9*eligible)-v.verified_final):null;
 if(v.eligibleResultRows!==eligible||v.resultCoveragePct!==pct||v.resultRowsTo90!==gap)return null;
 return v;
}
// Validate the published team inventory against its actual rows before use.
function matchStatisticsCoverage(report,league,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!provider||report?.schema!==1||report.sport!=='basketball'||report.basis!=='retained_native_fixture_observations_not_worldwide_coverage'||!Number.isFinite(Date.parse(report.checkedAt))||Date.parse(report.checkedAt)>now||!Array.isArray(report.leagues))return null;
 const hits=report.leagues.filter(l=>l?.id===league.id);
 if(hits.length!==1||hits[0].provider!==provider||hits[0].mappingStatus!==league.status)return null;
 const v=hits[0].detailCoverage?.matchStatisticsInventory;
 if(v?.basis!=='observed_final_match_statistics_and_explicit_source_scope'||!Array.isArray(v.rows)||v.finals!==v.rows.length||v.finals!==hits[0].completed)return null;
 const keys=['teamBox','playerBox','shooting','playerShooting','ratings','events'],fields=['fg','three','ft','orb','drb','reb','ast','tov','stl','blk','pf'],seen=new Set(),espn=provider==='ESPN';
 const supported=k=>espn||provider==='API-Basketball'&&k==='playerBox';
 for(const r of v.rows){
  if(!r||typeof r.id!=='string'||!r.id.trim()||seen.has(r.id)||!dateOk(r.date)||typeof r.season!=='string'||typeof r.a!=='string'||typeof r.b!=='string'||!['period','quarters','halves','observedOT'].every(k=>typeof r[k]==='boolean')||![true,false,null].includes(r.quarterApplicable)||r.quarters&&!r.period||r.halves!==r.period||r.observedOT&&!r.period||!keys.every(k=>supported(k)?typeof r[k]==='boolean':r[k]===null))return null;
  if(espn?(!r.fields||!fields.every(k=>typeof r.fields[k]==='boolean')||(!r.teamBox&&(r.shooting||r.ratings||r.playerBox||r.events||fields.some(k=>r.fields[k])))||r.playerShooting&&!r.playerBox||r.ratings&&!r.shooting):r.fields!==null)return null;
  seen.add(r.id);
 }
 const count=(rows,k)=>rows.filter(r=>r[k]===true).length,n=v.finals,q=v.rows.filter(r=>r.quarterApplicable===true);
 const cell=(c,e,a)=>c?.eligible===e&&c.available===a&&c.missing===e-a&&c.pct===(e?Math.round(10000*a/e)/100:null)&&c.additionalTo90===Math.max(0,Math.ceil(.9*e)-a);
 if(!cell(v.groups?.period,n,count(v.rows,'period'))||!cell(v.groups?.quarters,q.length,count(q,'quarters'))||!cell(v.groups?.halves,n,count(v.rows,'halves'))||!keys.every(k=>supported(k)?cell(v.groups?.[k],n,count(v.rows,k)):v.groups?.[k]===null)||v.quarterFormatUnknown!==v.rows.filter(r=>r.quarterApplicable===null).length||v.halfOnly!==v.rows.filter(r=>r.quarterApplicable===false).length||v.observedOT!==count(v.rows,'observedOT'))return null;
 if(espn?(!fields.every(k=>cell(v.fields?.[k],n,v.rows.filter(r=>r.fields[k]).length))):v.fields!==null)return null;
 return {...v,provider,checkedAt:report.checkedAt,from:report.from,to:report.to};
}
function lineupCoverageInventory(report,league,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!['ESPN','API-Basketball'].includes(provider)||report?.schema!==1||report.sport!=='basketball'||report.basis!=='retained_native_fixture_observations_not_worldwide_coverage'||!Number.isFinite(Date.parse(report.checkedAt))||Date.parse(report.checkedAt)>now||!Array.isArray(report.leagues))return null;
 const hits=report.leagues.filter(l=>l?.id===league.id);
 if(hits.length!==1||hits[0].provider!==provider||hits[0].mappingStatus!==league.status)return null;
 const d=hits[0].detailCoverage,v=d?.lineupInventory;
 if(v?.basis!=='retained_final_lineup_and_adjacent_observed_fixture_coverage'||!Array.isArray(v.teams))return null;
 const count=n=>Number.isSafeInteger(n)&&n>=0,seen=new Set(),sum=k=>v.teams.reduce((n,t)=>n+t[k],0);
 for(const t of v.teams){
  if(!t||!known(t.id)||typeof t.season!=='string'||!t.season.trim()||typeof t.name!=='string'||!t.name.trim()||!Number.isFinite(Date.parse(t.latest))||Date.parse(t.latest)>now||!['eligible','verified','benchObserved','adjacentPairs','comparablePairs','distinctFives'].every(k=>count(t[k]))||t.eligible<1||t.verified>t.eligible||t.benchObserved>t.verified||t.adjacentPairs!==t.eligible-1||t.comparablePairs>Math.min(t.adjacentPairs,Math.max(0,t.verified-1))||t.distinctFives>t.verified||!Array.isArray(t.retainedStarterCounts)||t.retainedStarterCounts.length!==6||!t.retainedStarterCounts.every(count)||t.retainedStarterCounts.reduce((n,x)=>n+x,0)!==t.comparablePairs)return null;
  if(provider==='ESPN'?(!count(t.dnpObserved)||t.dnpObserved>t.verified):t.dnpObserved!==null)return null;
  const key=JSON.stringify([t.season,t.id]);if(seen.has(key))return null;seen.add(key);
 }
 const cell=(x,e,a)=>count(e)&&count(a)&&a<=e&&x?.eligible===e&&x.available===a&&x.missing===e-a&&x.pct===(e?Math.round(10000*a/e)/100:null)&&x.additionalTo90===Math.max(0,Math.ceil(.9*e)-a);
 const n=hits[0].completed,verified=d?.lineups?.available,bench=v.benchBothObserved?.available;
 if(sum('eligible')!==2*n||sum('verified')!==2*verified||!cell(v.startingFive,n,verified)||!cell(v.benchBothObserved,n,bench)||bench>verified||!cell(v.continuity,sum('adjacentPairs'),sum('comparablePairs')))return null;
 if(provider==='ESPN'?(!count(v.dnpObservedMatches)||v.dnpObservedMatches>verified):v.dnpObservedMatches!==null)return null;
 return {...v,provider,checkedAt:report.checkedAt,from:report.from,to:report.to};
}
function playerProfileInventory(report,league,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!['ESPN','API-Basketball'].includes(provider)||report?.schema!==1||report.sport!=='basketball'||report.basis!=='retained_native_fixture_observations_not_worldwide_coverage'||!Number.isFinite(Date.parse(report.checkedAt))||Date.parse(report.checkedAt)>now||!Array.isArray(report.leagues))return null;
 const hits=report.leagues.filter(l=>l?.id===league.id);
 if(hits.length!==1||hits[0].provider!==provider||hits[0].mappingStatus!==league.status)return null;
 const detail=hits[0].detailCoverage,inv=detail?.playerProfileInventory;
 if(inv?.basis!=='verified_boxscore_player_season_observations_not_roster_completeness'||!Array.isArray(inv.entries)||!Array.isArray(inv.windows)||inv.windows.length!==5)return null;
 const n=inv.entries.length,keys=new Set(),ids=new Set(),count=v=>Number.isSafeInteger(v)&&v>=0,core=['PTS','MIN','REB','AST','STL','BLK','TO','PF'];
 for(const t of inv.entries){
  if(!t||!known(t.id)||typeof t.name!=='string'||!t.name.trim()||typeof t.season!=='string'||!t.season.trim()||typeof t.identityReview!=='boolean'||!Number.isFinite(Date.parse(t.latest))||Date.parse(t.latest)>now||!['reportedGames','appearances','teams','shootingGames'].every(k=>count(t[k]))||t.reportedGames<1||t.teams<1||!t.identityReview&&t.appearances>t.reportedGames||t.shootingGames>t.appearances||!core.every(k=>count(t.metrics?.[k])&&t.metrics[k]<=t.appearances))return null;
  if(provider==='ESPN'?(!Array.isArray(t.bioFields)||new Set(t.bioFields).size!==t.bioFields.length||t.bioFields.some(k=>!PLAYER_BIO_KEYS.includes(k))):t.bioFields!==null)return null;
  const k=JSON.stringify([t.season,t.id]);if(keys.has(k))return null;keys.add(k);ids.add(t.id);
 }
 const good=inv.entries.filter(t=>!t.identityReview),games=good.reduce((n,t)=>n+t.appearances,0);
 const cell=(v,e,a)=>v?.eligible===e&&v.available===a&&v.missing===e-a&&v.pct===(e?Math.round(10000*a/e)/100:null)&&v.additionalTo90===Math.max(0,Math.ceil(.9*e)-a);
 if(inv.playerSeasonPairs!==n||inv.uniquePlayerIds!==ids.size||inv.identityReview!==n-good.length||!cell(inv.appearance,n,good.filter(t=>t.appearances>0).length)||!inv.windows.every((w,i)=>w.size===5*(i+1)&&cell(w,n,good.filter(t=>t.appearances>=w.size).length))||!core.every(k=>cell(inv.metrics?.[k],games,good.reduce((n,t)=>n+t.metrics[k],0))))return null;
 if(provider==='ESPN'?(!PLAYER_BIO_KEYS.every(k=>cell(inv.biography?.[k],n,good.filter(t=>t.bioFields.includes(k)).length))||!cell(inv.completeBiography,n,good.filter(t=>t.bioFields.length===PLAYER_BIO_KEYS.length).length)):inv.biography!==null||inv.completeBiography!==null)return null;
 return {...inv,provider,checkedAt:report.checkedAt,from:report.from,to:report.to,matchCoverage:detail.players};
}
function teamProfileInventory(report,league,now=Date.now()){
 if(report?.schema!==1||report.sport!=='basketball'||report.basis!=='retained_historical_observations_not_fixture_completeness'||!Number.isFinite(Date.parse(report.checkedAt))||Date.parse(report.checkedAt)>now||!dateOk(report.today)||!Array.isArray(report.leagues)||!league)return null;
 const matches=report.leagues.filter(l=>l?.id===league.id),provider=sourceScope(league)?.provider;
 if(!provider||matches.length!==1||matches[0].provider!==provider)return null;
 const inv=matches[0].profileInventory;
 if(inv?.basis!=='observed_native_team_season_pairs_not_complete_roster'||!Array.isArray(inv.entries)||!Array.isArray(inv.windows)||inv.windows.length!==5)return null;
 const n=inv.entries.length,count=v=>Number.isSafeInteger(v)&&v>=0,keys=new Set(),ids=new Set();
 if(inv.teamSeasonPairs!==n)return null;
 for(const t of inv.entries){
  if(!t||!known(t.id)||typeof t.season!=='string'||!t.season.trim()||typeof t.name!=='string'||!t.name.trim()||typeof t.identityReview!=='boolean'||!Number.isFinite(Date.parse(t.latest))||Date.parse(t.latest)>now||!['observedFixtures','verifiedFinals','rankedFinals','periodFinals','observedOpponents'].every(k=>count(t[k]))||t.observedFixtures<1||t.verifiedFinals>t.observedFixtures||['rankedFinals','periodFinals','observedOpponents'].some(k=>t[k]>t.verifiedFinals))return null;
  if(provider==='Scores24'?t.homeFinals!==null||t.awayFinals!==null:!count(t.homeFinals)||!count(t.awayFinals)||t.homeFinals+t.awayFinals>t.verifiedFinals)return null;
  const k=JSON.stringify([t.season,t.id]);if(keys.has(k))return null;keys.add(k);ids.add(t.id);
 }
 const good=inv.entries.filter(t=>!t.identityReview);
 const cell=(v,a)=>v?.eligible===n&&v.available===a&&v.missing===n-a&&v.pct===(n?Math.round(10000*a/n)/100:null)&&v.to90===(n?Math.max(0,Math.ceil(.9*n)-a):null);
 if(inv.uniqueTeamIds!==ids.size||inv.identityReview!==n-good.length||!cell(inv.history,good.filter(t=>t.verifiedFinals>0).length))return null;
 if(!inv.windows.every((w,i)=>w.size===5*(i+1)&&cell(w,good.filter(t=>t.verifiedFinals>=w.size).length)&&(provider==='Scores24'?w.home===null&&w.away===null:cell(w.home,good.filter(t=>t.homeFinals>=w.size).length)&&cell(w.away,good.filter(t=>t.awayFinals>=w.size).length))))return null;
 return {...inv,checkedAt:report.checkedAt,today:report.today};
}
function leagueSeasonInventory(report,league,now=Date.now()){
 if(report?.schema!==1||report.sport!=='basketball'||report.basis!=='retained_historical_observations_not_fixture_completeness'||!Number.isFinite(Date.parse(report.checkedAt))||Date.parse(report.checkedAt)>now||!dateOk(report.today)||!Array.isArray(report.leagues)||!league)return null;
 const matches=report.leagues.filter(l=>l?.id===league.id);
 if(matches.length!==1||matches[0].provider!==(sourceScope(league)?.provider??null)||!Array.isArray(matches[0].seasons))return null;
 const rows=matches[0].seasons,seen=new Set(),count=n=>Number.isSafeInteger(n)&&n>=0,keys=['period','rankA','rankB','comparable','odds'];
 for(const v of rows){
  if(!v||typeof v.season!=='string'||!v.season.trim()||seen.has(v.season)||!dateOk(v.firstObserved)||!dateOk(v.lastObserved)||v.firstObserved>v.lastObserved||v.lastObserved>=report.today||!count(v.verifiedFinals)||v.verifiedFinals===0||!count(v.observedTeams)||v.observedTeams<2||v.observedTeams>2*v.verifiedFinals||!count(v.observedMatchDays)||v.observedMatchDays<1||v.observedMatchDays>v.verifiedFinals)return null;
  const q=v.score;
  if(!q||![q.totalPoints,q.sideAWins,q.sideBWins,q.ties,q.homeAwayObserved].every(count)||q.sideAWins+q.sideBWins+q.ties!==v.verifiedFinals||q.homeAwayObserved>v.verifiedFinals||q.averageTotalPoints!==q.totalPoints/v.verifiedFinals)return null;
  if(q.homeAwayObserved?(!count(q.homeWins)||!count(q.awayWins)||q.homeWins+q.awayWins>q.homeAwayObserved):q.homeWins!==null||q.awayWins!==null)return null;
  if(!keys.every(k=>{const c=v.metrics?.[k];return c?.eligible===v.verifiedFinals&&count(c.available)&&c.available<=c.eligible&&c.missing===c.eligible-c.available&&c.pct===Math.round(10000*c.available/c.eligible)/100;}))return null;
  seen.add(v.season);
 }
 return {checkedAt:report.checkedAt,today:report.today,seasons:rows.slice().sort((a,b)=>b.lastObserved.localeCompare(a.lastObserved)||a.season.localeCompare(b.season)),window:matches[0].windows?.find(w=>w.days===365)??null};
}
function hourlyLeagueRows(health,master,now=Date.now()){
 if(health?.schema!==1||health.sport!=='basketball'||health.basis!=='hourly_retained_evidence_not_live_source_validation'||!dateOk(health.date)||!Number.isFinite(Date.parse(health.checkedAt))||Date.parse(health.checkedAt)>now||!Array.isArray(master)||!master.length)return null;
 const q=health.leagueHealth;
 if(!q||!Array.isArray(q.days)||q.days.length!==2||q.days[0]!==health.date||q.days[1]!==new Date(Date.parse(health.date+'T00:00:00Z')+86400000).toISOString().slice(0,10)||!Array.isArray(q.rows)||q.rows.length!==2*master.length)return null;
 const names=new Map(master.map(l=>[l.id,l])),seen=new Set(),count=v=>Number.isSafeInteger(v)&&v>=0,states=['unmapped','unmeasured','no_sample','below_target','partial_scope','target_met'];
 if(names.size!==master.length)return null;
 for(const r of q.rows){
  const l=names.get(r?.id),key=r?.date+'|'+r?.id;
  if(!l||!q.days.includes(r.date)||seen.has(key)||r.provider!==(l.binding?.provider??null)||!states.includes(r.status)||!['measuredFields','unmeasuredFields','belowTargetFields'].every(k=>count(r[k]))||r.measuredFields+r.unmeasuredFields>33||r.belowTargetFields>r.measuredFields||r.observedMatches!==null&&!count(r.observedMatches)||r.cellsToTarget!==null&&!count(r.cellsToTarget)||!Array.isArray(r.oddsFreshness)||r.oddsFreshness.length!==2||r.oddsFreshness.some(f=>!f||!['ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.'].includes(f.name)||f.pct!==null&&(!Number.isFinite(f.pct)||f.pct<0||f.pct>100)))return null;
  seen.add(key);
 }
 const age=Date.parse(q.checkedAt),fresh=q.state==='fresh'&&Number.isFinite(age)&&age<=now&&now-age<=3600000&&now-Date.parse(health.checkedAt)<=3600000;
 return {days:q.days,checkedAt:q.checkedAt,fresh,rows:q.rows.map(r=>({...r,name:names.get(r.id).name,country:names.get(r.id).country,gender:names.get(r.id).gender}))};
}
// Portfolio validation: classify each module independently. Never average
// heterogeneous percentages or count no evidence as complete.
function leaguePortfolioValidation(master,reports={},day,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>typeof l?.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!dateOk(day)||!Number.isFinite(now))return null;
 const states=['target_met','below_target','partial_scope','observed_only','feature_only','no_sample','unmeasured','unmapped','stale_evidence'];
 const blank=()=>Object.fromEntries(states.map(k=>[k,0]));
 const summary=blank(),byModule=new Map(),rows=[];
 for(const l of master.leagues){
  const modules=leagueModuleMatrix(l,{...reports,master},day,now);
  if(modules.length!==20||new Set(modules.map(m=>m.name)).size!==20)return null;
  const counts=blank();
  for(const m of modules){
   // Only daily data claims expire after one hour; historical and standings
   // reports retain their original timestamps and evidence limits.
   const daily=[2,7,17].includes(m.no),at=Date.parse(m.checkedAt);
   const state=daily&&['target_met','below_target','partial_scope'].includes(m.state)&&(!Number.isFinite(at)||now-at>3600000)?'stale_evidence':m.state;
   if(!states.includes(state))return null;
   const g=byModule.get(m.no)??{no:m.no,name:m.name,counts:blank(),measured:0};
   g.counts[state]++;g.measured+=m.eligible>0?1:0;byModule.set(m.no,g);
   counts[state]++;summary[state]++;
   rows.push({id:l.id,league:l.name,country:l.country,gender:l.gender,provider:sourceScope(l)?.provider??null,no:m.no,module:m.name,state,sourceState:m.state,target:m.target,eligible:m.eligible,available:m.available,pct:m.pct,toTarget:m.toTarget,checkedAt:m.checkedAt,note:m.note});
  }
 }
 const leagues=master.leagues.map(l=>{
  const own=rows.filter(r=>r.id===l.id),counts=blank();for(const r of own)counts[r.state]++;
  return {id:l.id,name:l.name,country:l.country,gender:l.gender,provider:sourceScope(l)?.provider??null,counts,fullyValidated:counts.target_met===20};
 });
 return {schema:1,sport:'basketball',basis:'module_evidence_status_not_worldwide_completion',checkedAt:new Date(now).toISOString(),date:day,leagueCount:master.leagues.length,moduleCount:20,checkCount:rows.length,fullyValidatedLeagues:leagues.filter(l=>l.fullyValidated).length,summary,byModule:[...byModule.values()],leagues,rows,requestsAttempted:0};
}
// Mapping review combines two advisory evidence sources, not an approval list.
function mappingReviewQueue(master,native,catalogue,now=Date.now()){
 if(!Array.isArray(master)||!master.length||master.some(l=>typeof l?.id!=='string'||!l.id.trim())||new Set(master.map(l=>l.id)).size!==master.length||!Number.isFinite(now))return null;
 const unmapped=master.filter(l=>!sourceScope(l));
 const validNative=native?.schema===1&&native.sport==='basketball'&&native.basis==='retained_native_scope_candidates_not_mapping_approval'&&Number.isFinite(Date.parse(native.checkedAt))&&Date.parse(native.checkedAt)<=now&&Array.isArray(native.reviews);
 const validCatalogue=catalogue?.schema===1&&catalogue.sport==='basketball'&&catalogue.basis==='manual_retained_catalogue_review_not_mapping_approval'&&Number.isFinite(Date.parse(catalogue.catalogueCheckedAt))&&Date.parse(catalogue.catalogueCheckedAt)<=now&&Array.isArray(catalogue.reviews);
 const one=(rows,id)=>{const hits=rows.filter(r=>r?.id===id);return hits.length===1?hits[0]:null;};
 const validCandidate=(c,gender)=>c?.gender===gender&&c.binding?.provider==='Scores24'&&!!sourceScope({binding:c.binding})&&Number.isSafeInteger(c.observedMatches)&&c.observedMatches>0&&Number.isSafeInteger(c.observedDays)&&c.observedDays>0&&c.observedDays<=c.observedMatches&&typeof c.exactName==='boolean'&&typeof c.alreadyBound==='boolean'&&typeof c.scopeConflict==='boolean';
 return {nativeCheckedAt:validNative?native.checkedAt:null,catalogueCheckedAt:validCatalogue?catalogue.catalogueCheckedAt:null,catalogueStale:validCatalogue?now-Date.parse(catalogue.catalogueCheckedAt)>7*86400000:null,
 rows:unmapped.map(l=>{
  let n=validNative?one(native.reviews,l.id):null;
  if(n?.approved!==false||n?.currentBinding!==null||n?.reviewReason!=='unmapped'||n?.gender!==l.gender||n?.name!==l.name||n?.country!==l.country)n=null;
  let c=validCatalogue?one(catalogue.reviews,l.id):null;
  if(c?.approved!==false||!Array.isArray(c?.candidateIds)||!c.candidateIds.every(v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)))c=null;
  const explicit=(Array.isArray(n?.candidates)?n.candidates:[]).filter(v=>validCandidate(v,l.gender));
  const unknown=(Array.isArray(n?.genderUnverifiedCandidates)?n.genderUnverifiedCandidates:[]).filter(v=>validCandidate(v,null));
  const exact=explicit.filter(v=>v.exactName&&!v.alreadyBound&&!v.scopeConflict);
  const unknownExact=unknown.filter(v=>v.exactName&&!v.alreadyBound&&!v.scopeConflict);
  return {id:l.id,name:l.name,country:l.country,gender:l.gender,priority:exact.length?1:unknownExact.length?2:c?.candidateIds.length?3:4,state:exact.length?'explicit_scope_review':unknownExact.length?'gender_evidence_required':c?.status??'no_verified_candidate',explicit,unknown,candidateIds:c?.candidateIds??[],reason:c?.reason??null,approved:false};
 }).sort((a,b)=>a.priority-b.priority||a.id.localeCompare(b.id))};
}
// Per-page bounded parsed archive cache. In-flight requests share one promise;
// rejected requests are never retained. Clearing invalidates older completions.
function archiveCache(loader,{ttl=180000,max=48,clock=Date.now}={}){
 if(typeof loader!=='function'||typeof clock!=='function'||!Number.isFinite(ttl)||ttl<=0||!Number.isSafeInteger(max)||max<1)throw Error('invalid cache configuration');
 const saved=new Map(),pending=new Map();
 const counters={requests:0,hits:0,joined:0,loads:0,errors:0,evictions:0};
 let generation=0;
 function prune(now){
  for(const [key,e] of saved)if(e.expires<=now||now<e.started){saved.delete(key);counters.evictions++;}
 }
 function get(key){
  if(typeof key!=='string'||!key) return Promise.reject(Error('invalid archive key'));
  counters.requests++;const now=clock();prune(now);
  if(saved.has(key)){
   const e=saved.get(key);saved.delete(key);saved.set(key,e);counters.hits++;return Promise.resolve(e.value);
  }
  if(pending.has(key)){counters.joined++;return pending.get(key);}
  counters.loads++;const token=generation;
  const job=Promise.resolve().then(()=>loader(key)).then(value=>{
   if(value===null||value===undefined)throw Error('empty archive');
   if(token===generation&&clock()>=now&&clock()-now<ttl){
    saved.set(key,{value,started:now,expires:now+ttl});
    while(saved.size>max){saved.delete(saved.keys().next().value);counters.evictions++;}
   }
   return value;
  }).catch(e=>{counters.errors++;throw e;}).finally(()=>{if(pending.get(key)===job)pending.delete(key);});
  pending.set(key,job);return job;
 }
 return {get,clear(){generation++;saved.clear();pending.clear();},stats(){prune(clock());return {...counters,entries:saved.size,pending:pending.size,max,ttl};}};
}
// Only date-scoped basketball archives are retained. Reports and large
// odds/rank archives keep their own existing loading/verification semantics.
function basketballCachePath(p){
 return typeof p==='string'&&/^(?:sports-daily\/basketball\/\d{4}-\d{2}-\d{2}|basketball-api\/\d{4}-\d{2}-\d{2}|sports-detail\/basketball\/boxscores\/\d{4}-\d{2}-\d{2}|basketball-api\/player-stats\/\d{4}-\d{2}-\d{2}\/[1-9]\d*)\.json\.gz$/.test(p);
}
function validCachedArchive(p,d){
 const date=p.match(/\d{4}-\d{2}-\d{2}/)?.[0];
 if(p.startsWith('basketball-api/player-stats/'))return d?.provider==='API-Basketball'&&d?.source===API_SOURCE&&d.sourceOnly===true&&d.fixture?.date===date&&d.fixture?.sourceMatchId===p.split('/').at(-1).slice(0,-8);
 if(d?.sport!=='basketball'||d.date!==date)return false;
 if(p.startsWith('sports-detail/'))return !!d.matches&&typeof d.matches==='object'&&!Array.isArray(d.matches);
 return Array.isArray(d.matches)&&(!p.startsWith('basketball-api/')||d.provider==='API-Basketball'&&d.source===API_SOURCE&&d.sourceOnly===true);
}
// Preserve master IDs and scopes; never infer a country from a league name.
function leagueNavigationGroups(items){
 const groups=new Map();
 for(const l of items){
  const country=l.country||'Unknown scope',region=l.region||'Unknown region';
  const key=JSON.stringify([region,country]);
  if(!groups.has(key))groups.set(key,{key,country,region,leagues:[],types:new Map()});
  const g=groups.get(key),type=l.type||'Other',gender=l.gender||'unknown';
  const tk=JSON.stringify([type,gender]);
  if(!g.types.has(tk))g.types.set(tk,{key:tk,type,gender,leagues:[]});
  g.leagues.push(l);g.types.get(tk).leagues.push(l);
 }
 const byName=(a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id);
 return [...groups.values()].sort((a,b)=>a.country.localeCompare(b.country)||a.region.localeCompare(b.region)).map(g=>({...g,types:[...g.types.values()].sort((a,b)=>a.type.localeCompare(b.type)||a.gender.localeCompare(b.gender)).map(t=>({...t,leagues:t.leagues.sort(byName)}))}));
}
// Dashboard metrics describe only the validated archive selection, not the entire league.
function leagueDashboardRows(rows,now=Date.now()){
 const results=rows.filter(r=>final(r)&&Date.parse(r.start)<=now).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id));
 const upcoming=rows.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 const days=new Map();
 for(const r of upcoming){
  if(!days.has(r.date))days.set(r.date,{date:r.date,count:0,first:r.start,last:r.start});
  const d=days.get(r.date);d.count++;d.last=r.start;
 }
 return {results,upcoming,days:[...days.values()],teams:teamDirectory(rows).length,periods:results.filter(r=>verifiedPeriods(r)).length};
}
function leagueDatePreset(choice,day){
 if(!dateOk(day))return null;
 if(['future7','future14','future30'].includes(choice))return {from:day,to:shift(day,Number(choice.slice(6))-1)};
 if(['30','90','180','365'].includes(choice))return {from:shift(day,-(Number(choice)-1)),to:day};
 return null;
}
const LEAGUE_PERIOD_KEYS=['Q1','Q2','Q3','Q4','H1','H2','OT'];
function bangkokClock(start){
 if(!Number.isFinite(Date.parse(start)))return null;
 return new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(start));
}
// One bin per hour, based on confirmed scheduled start; never infer finish time.
function leagueTimeline(rows,day,now=Date.now()){
 if(!dateOk(day))return null;
 const bins=Array.from({length:24},(_,hour)=>({hour,count:0,matches:[]}));
 for(const r of leagueDashboardRows(rows,now).upcoming){
  if(r.date!==day||r.sourceConflicts||r.kickoffConfirmed===false)continue;
  const localDate=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(r.start));
  if(localDate!==day)continue;
  const clock=bangkokClock(r.start),hour=Number(clock.slice(0,2)),b=bins[hour];
  if(!b)continue;
  b.count++;b.matches.push(r);
 }
 return {day,bins,total:bins.reduce((n,b)=>n+b.count,0)};
}
// Each average has its own denominator. OT is only observed in games with verified OT.
function leaguePeriodSummary(rows,now=Date.now()){
 const results=leagueDashboardRows(rows,now).results;
 const sums=Object.fromEntries(LEAGUE_PERIOD_KEYS.map(k=>[k,{observed:0,total:0}]));
 let verified=0;
 for(const r of results){
  const p=verifiedPeriods(r);if(!p)continue;verified++;
  for(const [k,v] of Object.entries(p)){sums[k].observed++;sums[k].total+=v[0]+v[1];}
 }
 return {matches:results.length,verified,periods:LEAGUE_PERIOD_KEYS.map(k=>({period:k,observed:sums[k].observed,average:sums[k].observed?sums[k].total/sums[k].observed:null}))};
}
function leagueMatchCsv(league,items,now=Date.now()){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^[\s]*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 const heads=['League ID','League','Provider','Season','Native stage','Match ID','Date TH','Time TH','Start ISO','Team A','Team B','Status','Winner',...LEAGUE_PERIOD_KEYS.flatMap(k=>[k+' A',k+' B']),'FT A','FT B'];
 const lines=[heads];
 for(const r of items){
  const score=Date.parse(r.start)<=now?final(r):null,p=score?verifiedPeriods(r):null;
  lines.push([league.id,league.name,r.provider,seasonOf(r),r.provider==='API-Basketball'&&typeof r.round==='string'?r.round:null,r.id,r.date,bangkokClock(r.start),r.start,r.a,r.b,r.status,score?r.winner:null,...LEAGUE_PERIOD_KEYS.flatMap(k=>p?.[k]??[null,null]),...(score??[null,null])]);
 }
 return '\ufeff'+lines.map(r=>r.map(safe).join(',')).join('\r\n');
}
// Archive form tables are analytical samples, not official league standings.
function leagueAnalysisRows(items,league,cutoff,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!provider||!dateOk(cutoff)||!Number.isFinite(now))return [];
 const ids=new Map();for(const r of items)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 return items.filter(r=>r?.provider===provider&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&r.date<cutoff&&Number.isFinite(Date.parse(r.start))&&Date.parse(r.start)<=now&&!r.sourceConflicts&&!r.supplemental&&r.kickoffConfirmed!==false&&known(String(r.aId))&&known(String(r.bId))&&String(r.aId)!==String(r.bId)&&final(r));
}
function leagueFormTable(items,league,scope,size,cutoff,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!['overall','home','away'].includes(scope)||!HISTORY_WINDOWS.includes(size)||provider==='Scores24'&&scope!=='overall')return null;
 const clean=leagueAnalysisRows(items,league,cutoff,now);
 const teams=teamDirectory(clean).map(t=>{
  const h=history(clean,t.id,'',scope,size,cutoff,now);
  return {id:t.id,name:t.name,matches:h.matches,wins:h.wins,losses:h.losses,draws:h.draws,winPct:h.winPct,pf:h.pointsFor,pa:h.pointsAgainst,margin:h.matches?h.pointsFor-h.pointsAgainst:null,complete:h.matches===size,streak:h.rows.reduce((a,r,i)=>{const v=final(r),side=String(r.aId)===t.id?0:1,k=v[side]>v[1-side]?'W':v[side]<v[1-side]?'L':'D';return i===0?{kind:k,count:1,closed:false}:!a.closed&&a.kind===k?{...a,count:a.count+1}:{...a,closed:true};},{kind:'',count:0,closed:false})};
 }).filter(t=>t.matches);
 // Incomplete samples are displayed separately, without assigning a rank.
 teams.sort((a,b)=>Number(b.complete)-Number(a.complete)||b.winPct-a.winPct||b.margin-a.margin||a.name.localeCompare(b.name)||a.id.localeCompare(b.id));
 let position=0;
 return teams.map((t,i)=>{
  const prev=teams[i-1];
  if(t.complete&&(!prev||prev.winPct!==t.winPct||prev.margin!==t.margin))position=i+1;
  return {...t,position:t.complete?position:null};
 });
}
function leagueSeasonCompare(items,league,a,b,cutoff,now=Date.now()){
 if(!a||!b||a===b||a==='unknown'||b==='unknown')return null;
 const clean=leagueAnalysisRows(items,league,cutoff,now),aa=clean.filter(r=>seasonOf(r)===a),bb=clean.filter(r=>seasonOf(r)===b);
 const make=rs=>{const scores=rs.map(final);return {matches:rs.length,teams:teamDirectory(rs).length,average:scores.length?scores.reduce((n,p)=>n+p[0]+p[1],0)/scores.length:null,periods:leaguePeriodSummary(rs,now).verified};};
 const left=make(aa),right=make(bb),other=new Map(teamDirectory(bb).map(t=>[t.id,t]));
 const teams=teamDirectory(aa).filter(t=>other.has(t.id)&&other.get(t.id).name.trim().toLowerCase()===t.name.trim().toLowerCase()).map(t=>{
  const x=history(aa,t.id,'','overall',aa.length,cutoff,now),y=history(bb,t.id,'','overall',bb.length,cutoff,now);
  return {id:t.id,name:t.name,a:x,b:y,winChange:x.winPct-y.winPct};
 });
 return {a,left,b,right,teams};
}
function leagueTeamRankTrend(items,league,team,opponent,scope,size,cutoff,now=Date.now(),overlay=null){
 const provider=sourceScope(league)?.provider;
 if(!provider||!known(team)||!HISTORY_WINDOWS.includes(size)||!dateOk(cutoff)||!['overall','home','away','h2h'].includes(scope)||scope==='h2h'&&(!known(opponent)||opponent===team)||provider==='Scores24'&&['home','away'].includes(scope))return null;
 const sample=history(leagueAnalysisRows(items,league,cutoff,now),team,opponent,scope,size,cutoff,now);
 return [...sample.rows].reverse().map(r=>{
  const p=final(r),i=String(r.aId)===team?0:1;
  return {date:r.date,opponent:i?r.a:r.b,pf:p[i],pa:p[1-i],margin:p[i]-p[1-i],...historicalRankPair(r,team,overlay),...historicalPreOdds(r,team,overlay)};
 });
}
// Native stage labels are retained only where the collector explicitly stores them.
function leagueStageInventory(items,league,now=Date.now()){
 const provider=sourceScope(league)?.provider,counts=new Map(),groups=new Map();
 for(const r of items)counts.set(r?.id,(counts.get(r?.id)||0)+1);
 const clean=items.filter(r=>provider&&r?.provider===provider&&typeof r.id==='string'&&counts.get(r.id)===1&&!r.sourceConflicts&&!r.supplemental&&r.kickoffConfirmed!==false&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start)));
 for(const r of clean){
  const stage=provider==='API-Basketball'&&typeof r.round==='string'&&r.round.trim()?r.round.trim():null,season=seasonOf(r),key=JSON.stringify([season,stage]);
  if(!groups.has(key))groups.set(key,{season,stage,playoff:!!stage&&/\b(?:play[ -]?offs?|quarter[ -]?finals?|semi[ -]?finals?|finals?|round of (?:16|32|64))\b/i.test(stage)&&!/\b(?:regular|preseason|pre-season)\b/i.test(stage),matches:[]});
  groups.get(key).matches.push(r);
 }
 return [...groups.values()].map(g=>({...g,matches:g.matches.sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id)),completed:g.matches.filter(r=>Date.parse(r.start)<=now&&final(r)).length,upcoming:g.matches.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now).length})).sort((a,b)=>Number(b.playoff)-Number(a.playoff)||String(b.season??'').localeCompare(String(a.season??''))||String(a.stage??'').localeCompare(String(b.stage??'')));
}
function leagueCalendarPeriods(items,league,unit,cutoff,now=Date.now()){
 if(!['week','month'].includes(unit))return [];
 const clean=leagueAnalysisRows(items,league,cutoff,now),groups=new Map();
 for(const r of clean){
  const d=new Date(r.date+'T00:00:00Z'),start=unit==='month'?r.date.slice(0,7)+'-01':shift(r.date,-((d.getUTCDay()+6)%7));
  if(!groups.has(start))groups.set(start,[]);groups.get(start).push(r);
 }
 return [...groups].map(([start,rs])=>{
  const d=new Date(start+'T00:00:00Z'),end=unit==='week'?shift(start,6):new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).toISOString().slice(0,10);
  const teams=teamDirectory(rs).map(t=>{
   const h=history(rs,t.id,'','overall',rs.length,cutoff,now),points=h.rows.map(r=>final(r)[String(r.aId)===t.id?0:1]);
   return {id:t.id,name:t.name,matches:h.matches,wins:h.wins,losses:h.losses,winPct:h.winPct,pf:h.pointsFor,pa:h.pointsAgainst,margin:h.pointsFor-h.pointsAgainst,min:Math.min(...points),max:Math.max(...points)};
  }).sort((a,b)=>b.winPct-a.winPct||b.margin-a.margin||b.matches-a.matches||a.name.localeCompare(b.name));
  const scores=rs.map(r=>final(r).reduce((a,b)=>a+b,0)),periods=rs.map(verifiedPeriods).filter(Boolean),ot=periods.filter(p=>p.OT);
  return {start,end,matches:rs.length,teams,average:scores.reduce((a,b)=>a+b,0)/scores.length,min:Math.min(...scores),max:Math.max(...scores),verifiedPeriods:periods.length,ot:ot.length,otPct:periods.length?100*ot.length/periods.length:null,otAverage:ot.length?ot.reduce((n,p)=>n+p.OT[0]+p.OT[1],0)/ot.length:null};
 }).sort((a,b)=>b.start.localeCompare(a.start));
}
function leagueCalendarCsv(league,period){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 return '\ufeff'+[['League ID','Period start','Period end','Team ID','Team','Matches','Wins','Losses','Win %','PF avg','PA avg','Margin','PF min','PF max'],...period.teams.map(t=>[league.id,period.start,period.end,t.id,t.name,t.matches,t.wins,t.losses,t.winPct,t.pf,t.pa,t.margin,t.min,t.max])].map(r=>r.map(safe).join(',')).join('\r\n');
}
// Descriptive team research; all metrics refer to the selected observed sample.
function leagueResearchSample(items,league,team,opponent,scope,size,cutoff,now=Date.now(),overlay=null){
 const provider=sourceScope(league)?.provider;
 if(!provider||!known(team)||!HISTORY_WINDOWS.includes(size)||!dateOk(cutoff)||!['overall','home','away','h2h'].includes(scope)||scope==='h2h'&&(!known(opponent)||opponent===team)||provider==='Scores24'&&['home','away'].includes(scope))return null;
 const h=history(leagueAnalysisRows(items,league,cutoff,now),team,opponent,scope,size,cutoff,now);
 const games=h.rows.map(r=>{
  const side=String(r.aId)===team?0:1,score=final(r),pf=score[side],pa=score[1-side],p=verifiedPeriods(r),rank=historicalRankPair(r,team,overlay);
  const half=p?.H1?p.H1[side]-p.H1[1-side]:null;
  const q3=p?.Q1&&p.Q2&&p.Q3?['Q1','Q2','Q3'].reduce((n,k)=>n+p[k][side]-p[k][1-side],0):null;
  return {id:r.id,date:r.date,start:r.start,season:seasonOf(r),opponent:side?r.a:r.b,orientation:nativeOrientation(r)[side],pf,pa,total:pf+pa,margin:pf-pa,result:pf>pa?'W':pf<pa?'L':'D',half,q3,periods:!!p,ot:p?!!p.OT:null,ownRank:rank?.ownRank??null,opponentRank:rank?.opponentRank??null,rankDifference:rank?.rankDifference??null,rankComparable:rank?.comparable===true};
 });
 const stats=key=>{
  const values=games.map(g=>g[key]),n=values.length;if(!n)return {n,average:null,min:null,max:null,sd:null};
  const average=values.reduce((a,b)=>a+b,0)/n;
  return {n,average,min:Math.min(...values),max:Math.max(...values),sd:n>=2?Math.sqrt(values.reduce((a,b)=>a+(b-average)**2,0)/n):null};
 };
 const count=(label,rs)=>{const n=rs.length,wins=rs.filter(g=>g.result==='W').length,losses=rs.filter(g=>g.result==='L').length;return {label,n,wins,losses,draws:n-wins-losses,winPct:n?100*wins/n:null,margin:n?rs.reduce((a,g)=>a+g.margin,0)/n:null};};
 const buckets=(key,defs)=>defs.map(([label,lo,hi])=>count(label,games.filter(g=>g[key]>=lo&&g[key]<=hi)));
 const totalBins=buckets('total',[['<100',0,99],['100–139',100,139],['140–159',140,159],['160–179',160,179],['180–199',180,199],['200–219',200,219],['220+',220,Infinity]]);
 const marginBins=buckets('margin',[['≤−21',-Infinity,-21],['−20…−11',-20,-11],['−10…−1',-10,-1],['0',0,0],['1–10',1,10],['11–20',11,20],['21+',21,Infinity]]);
 const rankGroups=[count('คู่แข่งอันดับดีกว่า',games.filter(g=>g.rankComparable&&g.rankDifference<0)),count('อันดับเท่ากัน',games.filter(g=>g.rankComparable&&g.rankDifference===0)),count('คู่แข่งอันดับต่ำกว่า',games.filter(g=>g.rankComparable&&g.rankDifference>0)),count('ไม่ทราบ / เทียบไม่ได้',games.filter(g=>!g.rankComparable))];
 const checkpoints=['half','q3'].map(key=>{
  const observed=games.filter(g=>g[key]!==null),behind=observed.filter(g=>g[key]<0),ahead=observed.filter(g=>g[key]>0),tied=observed.filter(g=>g[key]===0);
  const comeback=behind.filter(g=>g.result==='W').length,blown=ahead.filter(g=>g.result==='L').length;
  return {key,observed:observed.length,behind:behind.length,ahead:ahead.length,tied:tied.length,comeback,blown,comebackPct:behind.length?100*comeback/behind.length:null,blownPct:ahead.length?100*blown/ahead.length:null};
 });
 return {team,scope,size,cutoff,matches:h.matches,wins:h.wins,losses:h.losses,draws:h.draws,winPct:h.winPct,pf:stats('pf'),pa:stats('pa'),total:stats('total'),margin:stats('margin'),games,totalBins,marginBins,rankGroups,checkpoints,periods:historyPeriods(h.rows,team)};
}
function leagueResearchCsv(league,reports){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 const heads=['League ID','Provider','Team ID','Scope','Window','Cutoff','Match ID','Season','Date TH','Start ISO','Opponent','Orientation','PF','PA','Total','Margin','Result','Halftime margin','After Q3 margin','Verified periods','OT','Own rank','Opponent rank','Comparable rank difference'];
 return '\ufeff'+[heads,...reports.flatMap(r=>r.games.map(g=>[league.id,league.binding.provider,r.team,r.scope,r.size,r.cutoff,g.id,g.season,g.date,g.start,g.opponent,g.orientation,g.pf,g.pa,g.total,g.margin,g.result,g.half,g.q3,g.periods,g.ot,g.ownRank,g.opponentRank,g.rankDifference]))].map(r=>r.map(safe).join(',')).join('\r\n');
}
// Coverage within the selected retained archive only, never fixture universe coverage.
function leagueArchiveQuality(items,league,now=Date.now()){
 const provider=sourceScope(league)?.provider;
 if(!provider||!Number.isFinite(now))return null;
 const ids=new Map();for(const r of items)ids.set(r?.id,(ids.get(r?.id)||0)+1);
 const clean=items.filter(r=>r?.provider===provider&&typeof r.id==='string'&&ids.get(r.id)===1&&dateOk(r.date)&&Number.isFinite(Date.parse(r.start))&&!r.sourceConflicts&&!r.supplemental&&r.kickoffConfirmed!==false);
 const past=clean.filter(r=>Date.parse(r.start)<=now),completed=past.filter(r=>r.status==='completed'),finals=completed.filter(final),periods=finals.map(verifiedPeriods).filter(Boolean);
 const cell=(label,eligible,available)=>({label,eligible,available,missing:eligible-available,pct:eligible?100*available/eligible:null});
 return {observed:clean.length,rejected:items.length-clean.length,past:past.length,scheduledPast:past.filter(r=>r.status==='scheduled').length,scheduledFuture:clean.filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now).length,futureCompleted:clean.filter(r=>r.status==='completed'&&Date.parse(r.start)>now).length,cells:[cell('FT / winner verified',completed.length,finals.length),cell('Any verified period format',finals.length,periods.length)],quarters:periods.filter(p=>p.Q4).length,halvesOnly:periods.filter(p=>!p.Q4&&p.H2).length};
}
// Recompute per-field targets from the retained plan; never pool denominators
// across dates, providers or fields to hide an individual shortfall.
function leagueRecoveryWorkbench(plan,master,now=Date.now()){
 const at=Date.parse(plan?.checkedAt);
 if(plan?.schema!==1||plan.sport!=='basketball'||plan.basis!=='priority_a_exact_native_daily_column_observations'||plan.target!==90||!Number.isFinite(now)||!Number.isFinite(at)||at>now||!Array.isArray(master)||!master.length||master.some(l=>typeof l?.id!=='string'||!l.id)||new Set(master.map(l=>l.id)).size!==master.length||!Array.isArray(plan.days)||plan.days.length!==3)return null;
 const names=new Map(master.map(l=>[l.id,l])),dates=plan.days.map(d=>d?.date);
 if(dates.some(d=>!dateOk(d))||dates.some((d,i)=>i&&Date.parse(d+'T00:00:00Z')-Date.parse(dates[i-1]+'T00:00:00Z')!==86400000))return null;
 const groups=[],tasks=[];
 const family=f=>f.name.includes('ราคา')?'odds':/อันดับ|Win %|ชนะ|แพ้/.test(f.name)?'rank_form':/คะแนนรายช่วง|รูปแบบช่วงคะแนน|^Q[1-4]$|^H[12]$|คะแนน OT|สกอร์/.test(f.name)?'score_period':'identity_status';
 for(const day of plan.days){
  if(!Array.isArray(day.leagues)||day.leagues.length!==master.length||new Set(day.leagues.map(l=>l?.id)).size!==master.length)return null;
  for(const row of day.leagues){
   const l=names.get(row?.id),provider=sourceScope(l)?.provider??null;
   if(!l||row.provider!==provider||!['observed','no_matching_rows','archive_unavailable','unmapped'].includes(row.status)||(!provider)!==(row.status==='unmapped'))return null;
   const expected=provider==='API-Basketball'?'api_source_only_basic_fields':'canonical_display_audit';
   const observed=row.status==='observed'&&row.measurement===expected&&Number.isSafeInteger(row.rows)&&row.rows>0&&Array.isArray(row.columns);
   const cols=observed?row.columns.filter(c=>Number.isSafeInteger(c?.eligible)&&c.eligible<=row.rows&&Number.isSafeInteger(c.available)&&c.available>=0&&c.available<=c.eligible&&c.missing===c.eligible-c.available):[];
   // Duplicate field names invalidate that field even when one duplicate is malformed.
   const duplicate=new Set(observed?row.columns.map(c=>c?.name).filter((n,i,a)=>a.indexOf(n)!==i):[]);
   const fields=leagueDailyFieldGoals(cols.filter(c=>!duplicate.has(c.name)));
   const measured=fields.filter(f=>f.eligible>0),missing=fields.filter(f=>f.state==='unmeasured').length;
   const meta={date:day.date,id:l.id,name:l.name,country:l.country,gender:l.gender,provider,measurement:observed?expected:null};
   const gaps=measured.filter(f=>f.gap>0);
   groups.push({...meta,status:observed?'observed':row.status==='observed'?'invalid_observation':row.status,rows:observed?row.rows:null,measured:measured.length,unmeasured:missing,noSample:fields.filter(f=>f.state==='no_sample').length,gap:measured.length?gaps.reduce((n,f)=>n+f.gap,0):null});
   for(const field of gaps)tasks.push({...meta,field:field.name,target:field.target,eligible:field.eligible,available:field.available,pct:field.pct,gap:field.gap,family:family(field)});
  }
 }
 tasks.sort((a,b)=>b.gap-a.gap||a.date.localeCompare(b.date)||a.id.localeCompare(b.id)||a.field.localeCompare(b.field));
 return {checkedAt:plan.checkedAt,fresh:now-at<=3600000,dates,groups,tasks};
}
function leagueRecoveryWorkbenchCsv(report,tasks){
 const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 return '\ufeff'+[['Checked at','Fresh at export','Date','League ID','League','Country','Gender','Provider','Measurement','Family','Field','Target %','Eligible','Available','Observed %','Additional cells'],...tasks.map(t=>[report.checkedAt,report.fresh,t.date,t.id,t.name,t.country,t.gender,t.provider,t.measurement,t.family,t.field,t.target,t.eligible,t.available,t.pct,t.gap])].map(r=>r.map(safe).join(',')).join('\r\n');
}
const api={leagueRecoveryWorkbench,leagueRecoveryWorkbenchCsv,leagueArchiveQuality,leagueResearchSample,leagueResearchCsv,leagueStageInventory,leagueCalendarPeriods,leagueCalendarCsv,leagueFormTable,leagueSeasonCompare,leagueTeamRankTrend,leagueTimeline,leaguePeriodSummary,leagueMatchCsv,leagueDashboardRows,leagueDatePreset,leagueNavigationGroups,indexBrowserOverlay,archiveCache,basketballCachePath,validCachedArchive,matchStatisticsCoverage,lineupCoverageInventory,playerProfileInventory,teamProfileInventory,historicalResultLifecycle,mappingReviewQueue,leaguePortfolioValidation,hourlyLeagueRows,leagueSeasonInventory,boundPlayerMetadata,playerBiography,teamDossier,teamDossierCsv,basketballOddsWindow,basketballOddsMovementSvg,basketballOddsMovementCsv,basketballPrematchHistory,leagueDailyFieldGoals,leagueModuleMatrix,leagueCoverageGroups,leagueRows,history,teamDirectory,final,dateOk,sourceScope,nativeOrientation,seasonOf,seasonChoices,scopedApiDoc,apiTeamList,teamProfile,profileApiRanks,verifiedPlayerTeams,playerRecords,playerDirectory,playerHistory,boundBox,playerShooting,advancedPlayerStats,playerTrend,boundEvents,periodEventSummary,lineupHistory,verifiedPeriods,historyPeriods,historicalComparison,historicalRankPair,historicalPreOdds,rankTrendSvg,historicalChartSvg,historicalCsv,standingsEvidence,compareStandingSeasons,teamEvidence,combinedTeamDirectory,archiveRangePlan,sampleReadiness,boundApiPlayers,apiPlayerRecords,lineupContinuity,playerCareer,performanceWindows,playerMetricWindows,teamPerformanceWindows,performanceWindowSvg,teamSeasonPerformance,performanceExport,reviewedApiFixture};
if(typeof window!=='undefined')window.RallybookBasketballCenter=api;
if(typeof module!=='undefined'&&module.exports)module.exports=api;
if(typeof document==='undefined')return;
const $=id=>document.getElementById(id),rawGet=p=>window.RallybookHubCore.get(p);
const dataCache=archiveCache(async p=>{const d=await rawGet(p);if(!validCachedArchive(p,d))throw Error('wrong archive scope');return d;});
const get=p=>basketballCachePath(p)?dataCache.get(p):rawGet(p);
let leagueLoadMetrics=null,leagueLoading=false,leagueLoadError='',loadedRange=null,timelineDay='';
let leagues=[],selected=null,index=null,rows=[],epoch=0,view='league',page=0,failed=0,loaded=0,scopeDates=[];
let rankOverlay=null,rankOverlayRequest=null,rankOverlayUntil=0,rankOverlayGeneration=0;
function clearRankOverlay(){rankOverlayGeneration++;rankOverlay=null;rankOverlayRequest=null;rankOverlayUntil=0;}
function ensureRankOverlay(){
 if(rankOverlayRequest)return {promise:rankOverlayRequest,started:false};
 if(Date.now()<rankOverlayUntil)return {promise:Promise.resolve(),started:false};
 const generation=rankOverlayGeneration,startedAt=Date.now();
 rankOverlay=null;
 const job=rawGet('sports-detail/basketball/historical-ranks.json.gz').then(doc=>{
  if(generation!==rankOverlayGeneration)return;
  if(doc?.version!==1||doc.sport!=='basketball'||!Array.isArray(doc.entries))throw Error('invalid rank overlay');
  rankOverlay=indexBrowserOverlay(doc);rankOverlayUntil=startedAt+180000;
 }).catch(()=>{if(generation===rankOverlayGeneration){rankOverlay=null;rankOverlayUntil=Date.now()+30000;}}).finally(()=>{if(rankOverlayRequest===job)rankOverlayRequest=null;});
 rankOverlayRequest=job;return {promise:job,started:true};
}
let boxRequest=0;let readiness=null;const readinessById=new Map();let catalogue=null;let allRows=[];let seasons=[];let playerId='';let playerMatchId='';let playerSearch='';let metadataProfile=null;
const fmt=v=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';
const link=r=>'sports-match.html?'+new URLSearchParams({sport:'basketball',date:r.date,id:r.id});
const table=(heads,body)=>'<div class="bc-scroll"><table><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+body.join('')+'</tbody></table></div>';
function options(el,values,all){const old=el.value;el.replaceChildren();if(all)el.add(new Option(all,''));for(const v of values)el.add(new Option(typeof v==='string'?v:v.name,typeof v==='string'?v:v.id));if([...el.options].some(o=>o.value===old))el.value=old;}
const directoryExpansion=new Map();
function syncLeagueUrl(){
 const u=new URL(location.href);
 if(selected)u.searchParams.set('league',selected.id);
 u.searchParams.set('view',view);
 if(u.href!==location.href)window.history.replaceState(window.history.state,'',u);
}
function filterCatalog(){
 const region=$('bc-region').value,gender=$('bc-gender').value;
 const mapping=$('bc-mapping').value;
 const candidates=leagues.filter(l=>(!region||l.region===region)&&(!gender||l.gender===gender)&&(!mapping||mapping==='mapped'&&sourceScope(l)||mapping==='catalogue'&&l.status==='catalogue_scope_only'||mapping==='observed'&&readinessById.get(l.id)?.status==='observed_matches'||mapping==='unmapped'&&!sourceScope(l)));
 options($('bc-country'),[...new Set(candidates.map(l=>l.country))].sort(),'ทุกประเทศ / Scope');
 const q=$('bc-search').value.trim().toLocaleLowerCase(),country=$('bc-country').value;
 const found=candidates.filter(l=>(!country||l.country===country)&&(!q||(l.id+' '+l.name+' '+l.country).toLocaleLowerCase().includes(q)));
 $('bc-list-count').textContent=found.length+' / '+leagues.length+' Priority A';
 const host=$('bc-cards');host.replaceChildren();
 const forceOpen=Boolean(q||country);
 const makeGroup=(key,label,active)=>{
  const d=document.createElement('details'),h=document.createElement('summary');
  d.className='bc-directory-group';h.textContent=label;d.append(h);
  d.open=forceOpen||active||(directoryExpansion.get(key)??false);
  d.addEventListener('toggle',()=>{if(!forceOpen&&d.isConnected)directoryExpansion.set(key,d.open);});
  return d;
 };
 for(const g of leagueNavigationGroups(found)){
  const countryNode=makeGroup(g.key,g.country+' · '+g.region+' ('+g.leagues.length+')',g.leagues.some(l=>l.id===selected?.id));
  for(const t of g.types){
   const genderLabel=t.gender==='men'?'ชาย':t.gender==='women'?'หญิง':t.gender;
   const typeNode=makeGroup(JSON.stringify([g.key,t.key]),t.type+' · '+genderLabel+' ('+t.leagues.length+')',t.leagues.some(l=>l.id===selected?.id));
   typeNode.classList.add('bc-directory-type');
   for(const l of t.leagues){
    const btn=document.createElement('button');btn.type='button';btn.className='bc-league';btn.setAttribute('aria-pressed',String(selected?.id===l.id));
    btn.innerHTML='<b>'+esc(l.name)+'</b><small>'+esc(l.id+' · '+(l.level||'—'))+'</small><small>'+esc(sourceScope(l)?l.binding.provider+' · '+(readinessById.get(l.id)?.status==='observed_matches'?'พบ '+readinessById.get(l.id).matches+' นัดในช่วงรายงาน':l.status==='catalogue_scope_only'?'มีรหัสลีก · ยังไม่ยืนยันแมตช์':'มีรหัสลีก · ตรวจข้อมูลจากคลัง'):'รอตรวจสอบ Source Mapping')+'</small>';
    btn.onclick=()=>{if(selected?.id===l.id)return;selected=l;page=0;syncLeagueUrl();filterCatalog();loadLeague('');};
    typeNode.append(btn);
   }
   countryNode.append(typeNode);
  }
  host.append(countryNode);
 }
 if(!found.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='ไม่พบลีกตามตัวกรอง';host.append(empty);}
 if(selected&&!found.some(l=>l.id===selected.id)){const note=document.createElement('p');note.className='muted';note.textContent='ลีกที่เปิดอยู่ไม่ตรงกับตัวกรองด้านซ้าย';host.prepend(note);}
}
function applySeason(){const season=$('bc-season').value;rows=season?allRows.filter(r=>seasonOf(r)===season):allRows;page=0;populateTeams();render();}
function populateTeams(){metadataProfile=null;const ts=teamDirectory(rows);options($('bc-team'),ts,'เลือกทีม A');options($('bc-opponent'),ts,'เลือกทีม B / คู่แข่ง');}
function boundBox(entry,r,league,now=Date.now()){
 const b=entry?.boxscore,p=entry?.playerBoxscore,score=final(r);
 if(!score||entry?.provider!=='ESPN'||entry.feed!==league.binding?.feed||!Number.isInteger(entry.seasonYear)||!r.sourceContexts?.some(c=>c?.provider==='ESPN'&&c.feed===entry.feed&&c.seasonYear===entry.seasonYear)||b?.basis!=='exact_final_espn_boxscore'||b.eventId!==r.id.replace('espn-basketball-','')||b.start!==r.start||JSON.stringify(b.teamIds)!==JSON.stringify([String(r.aId),String(r.bId)])||JSON.stringify(b.score)!==JSON.stringify(score))return null;
 const source='https://site.api.espn.com/apis/site/v2/sports/'+entry.feed+'/summary?event='+b.eventId;
 const at=Date.parse(b.checkedAt);if(b.source!==source||!Number.isFinite(at)||at<Date.parse(r.start)||at>now)return null;
 if(!p)return {box:b,efficiency:entry.efficiency,players:null};
 const pt=Date.parse(p.checkedAt);
 const valid=p.basis==='exact_final_espn_player_boxscore_reconciled_points'&&p.source===source&&Number.isFinite(pt)&&pt>=Date.parse(r.start)&&pt<=now&&verifiedPlayerTeams(p.teams,b.teamIds,score);
 return {box:b,efficiency:entry.efficiency,players:valid?p.teams:null};
}
async function showApiMatchPlayers(mode){
 const request=++boxRequest,league=selected,team=$('bc-team').value;
 const choices=rows.filter(r=>final(r)&&Date.parse(r.start)<=Date.now()&&(!team||[String(r.aId),String(r.bId)].includes(team))).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start));
 if(!choices.length){$('bc-data').textContent='ยังไม่มีผลจบที่ยืนยันได้ในช่วงที่โหลด';return;}
 $('bc-data').innerHTML='<label>เลือกแมตช์ <select id="bc-box-match">'+choices.map(r=>'<option value="'+esc(r.id)+'">'+esc(r.date+' · '+r.a+' – '+r.b)+'</option>').join('')+'</select></label><div id="bc-box-result"></div>';
 const select=$('bc-box-match');let drawId=0;
 async function draw(){
  const token=++drawId,match=choices.find(r=>r.id===select.value),target=$('bc-box-result');
  if(!match||!target)return;target.textContent='กำลังอ่าน Player Stats จากคลัง…';
  let doc;try{doc=await get('basketball-api/player-stats/'+match.date+'/'+match.sourceMatchId+'.json.gz')}catch{}
  if(token!==drawId||request!==boxRequest||selected!==league||view!==mode||!target.isConnected||select.value!==match.id)return;
  const bound=boundApiPlayers(doc,match,league);
  if(!bound){target.textContent='ยังไม่มี Player Stats / Starting Five ที่ตรวจสอบผ่านสำหรับแมตช์นี้';return;}
  const metrics=['MIN','PTS','REB','AST','STL','BLK','TO','PF'];
  target.innerHTML='<p>ผลจบ '+esc(match.score.join(' : '))+' · ตรวจเมื่อ '+esc(bound.checkedAt)+' · ไม่ใช่รายชื่อคาดการณ์ก่อนแข่ง · DNP ไม่ได้รับการยืนยัน</p>'+bound.players.map((t,i)=>'<h3>'+esc(i?match.b:match.a)+'</h3>'+[true,false].map(starter=>'<h4>'+(starter?'Starting Five':'Bench — ผู้เล่นที่ลงสนาม')+'</h4>'+table(['Player ID','Player',...metrics],t.players.filter(p=>p.starter===starter).map(p=>'<tr><td>'+esc(p.playerId)+'</td><td>'+playerButton(p)+'</td>'+metrics.map(k=>'<td>'+esc(p.stats[k])+'</td>').join('')+'</tr>'))).join('')).join('');
  // Keep the exact selected match available for a profile even when outside
  // the most recent 25 games used by the normal player-directory loader.
  wirePlayers(match.id);
 }
 select.onchange=draw;await draw();
}
async function showBox(mode){
 const request=++boxRequest,league=selected;
 const finished=rows.filter(r=>final(r)).slice().reverse(),team=$('bc-team').value;
 const choices=finished.filter(r=>!team||[String(r.aId),String(r.bId)].includes(team));
 if(!choices.length){$('bc-data').textContent='ยังไม่มีผลจบที่ยืนยันได้ในช่วงที่โหลด';return}
 $('bc-data').innerHTML='<label>เลือกแมตช์ <select id="bc-box-match">'+choices.map(r=>'<option value="'+esc(r.id)+'">'+esc(r.date+' · '+r.a+' – '+r.b)+'</option>').join('')+'</select></label><div id="bc-box-result">กำลังโหลด Box Score…</div>';
 const select=$('bc-box-match');
 async function draw(){
  const match=choices.find(r=>r.id===select.value);if(!match)return;
  const target=$('bc-box-result');if(!target)return;
  target.textContent='กำลังโหลด Box Score…';
  let doc;
  try{doc=await get('sports-detail/basketball/boxscores/'+match.date+'.json.gz');}catch{doc=null;}
  if(request!==boxRequest||selected!==league||view!==mode||!target.isConnected||select.value!==match.id)return;
  const bound=doc?.sport==='basketball'&&doc.date===match.date?boundBox(doc.matches?.[match.id],match,league):null;
  if(!bound){target.textContent='ยังไม่พบ Box Score ที่ยืนยันตรงกับแมตช์นี้ในคลัง';return;}
  if(mode==='events'){
   const events=boundEvents(doc.matches?.[match.id],match,league);
   if(!events){target.textContent='ยังไม่มี Play-by-Play ที่ตรวจสอบลำดับเหตุการณ์และคะแนนจบได้สำหรับแมตช์นี้';return;}
   const groups=periodEventSummary(events),labels=new Map(groups.map(g=>[g.period,g.label]));
   target.innerHTML='<p>เหตุการณ์จากต้นทางที่คะแนนสะสมตรงกับผลจบ · ไม่รับประกันว่าเหตุการณ์ที่ไม่ทำคะแนนครบทั้งหมด · ตรวจเมื่อ '+esc(events.checkedAt)+'</p>'+table(['Period',match.a,match.b,'Events','Scoring plays'],groups.map(g=>'<tr>'+[g.label,...g.points,g.events,g.scoring].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<label>ช่วงการแข่งขัน <select id="bc-event-period"><option value="">ทั้งหมด</option>'+groups.map(g=>'<option value="'+g.period+'">'+esc(g.label)+'</option>').join('')+'</select></label> <label><input type="checkbox" id="bc-scoring-only"> เฉพาะจังหวะทำคะแนน</label><div id="bc-event-list"></div>';
   let page=0;
   const renderEvents=()=>{const period=$('bc-event-period').value,scoring=$('bc-scoring-only').checked,found=events.events.filter(e=>(!period||e.period===Number(period))&&(!scoring||e.scoring)),size=100,pages=Math.max(1,Math.ceil(found.length/size));page=Math.min(page,pages-1);$('bc-event-list').innerHTML='<p>พบ '+found.length+' เหตุการณ์ · หน้า '+(page+1)+' / '+pages+'</p>'+table(['Period','Clock','Team','Type','Play','Score A:B'],found.slice(page*size,(page+1)*size).map(e=>'<tr>'+[labels.get(e.period),e.clock,e.teamId===String(match.aId)?match.a:e.teamId===String(match.bId)?match.b:'—',e.type,e.text,e.score.join(' : ')].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<button id="bc-event-prev" '+(!page?'disabled':'')+'>ก่อนหน้า</button> <button id="bc-event-next" '+(page+1>=pages?'disabled':'')+'>ถัดไป</button>';$('bc-event-prev').onclick=()=>{page--;renderEvents();};$('bc-event-next').onclick=()=>{page++;renderEvents();};};
   $('bc-event-period').onchange=$('bc-scoring-only').onchange=()=>{page=0;renderEvents();};renderEvents();return;
  }
  if(mode==='teamstats'){
   const heads=['สถิติ',match.a,match.b],metrics=['FGM','FGA','3PM','3PA','FTM','FTA','REB','AST','STL','BLK','TOV','PF'];
   const e=bound.efficiency?.teams;
   const value=(i,k)=>e?.[i]?.stats?.[k]??null;
   target.innerHTML=table(heads,metrics.map(k=>'<tr><th>'+esc(k)+'</th><td>'+esc(value(0,k))+'</td><td>'+esc(value(1,k))+'</td></tr>'))+'<p class="muted">เฉพาะ Box Score ที่ยืนยันแล้ว · ข้อมูลที่ขาดแสดง —</p>';return;
  }
  if(!bound.players){target.textContent='มี Team Box Score แต่ยังไม่มี Player Box Score / Lineups ที่ผ่านการตรวจสอบ';return}
  const metrics=mode==='players'?['MIN','PTS','REB','AST','STL','BLK','TO','PF']:[];
  target.innerHTML=bound.players.map((t,i)=>'<h3>'+esc(i?match.b:match.a)+'</h3>'+table(['Player ID','Player','Lineup',...metrics],t.players.map(p=>'<tr><td>'+esc(p.playerId)+'</td><td>'+playerButton(p)+'</td>'+[p.didNotPlay?'DNP':p.starter?'Starter':'Bench',...metrics.map(k=>p.stats?.[k])].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))).join('')+'<p class="muted">รายชื่อจากผลจบ ไม่ใช่ Lineups คาดการณ์ก่อนแข่งขัน</p>';wirePlayers();
 }
 select.onchange=draw;await draw();
}
async function showApiStandings(){
 const request=++boxRequest,league=selected,choice=$('bc-season').value,ids=seasons.map(s=>s.id),at=choice?ids.indexOf(choice):0;
 const seasonIds=ids.slice(Math.max(0,at),Math.max(0,at)+2);
 $('bc-data').textContent='กำลังตรวจตารางอันดับที่เก็บไว้…';
 const docs=await Promise.all(seasonIds.map(async season=>{try{return await get('basketball-api/standings/'+league.binding.leagueId+'/'+season+'.json.gz')}catch{return null}}));
 if(request!==boxRequest||view!=='standings'||selected!==league)return;
 const evidence=seasonIds.map((season,i)=>standingsEvidence(docs[i],league.binding,season)),groups=[];
 for(const d of evidence)for(const t of d.tables)groups.push({season:d.season,stage:t.stage,group:t.group,rows:t.rows});
 const standingRow=(g,r)=>'<tr>'+[g.season,g.stage,g.group,r.rank,r.name,r.played,r.wins,r.losses,r.winPct===null?'—':fmt(r.winPct)+'%',r.pointsFor,r.pointsAgainst,r.leaguePoints].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 const status=evidence.map(d=>'<tr>'+[d.season,d.status,d.checkedAt,d.attemptedAt,d.stale===null?'—':d.stale?'เก่ากว่า 7 วัน':'ไม่เกิน 7 วัน',d.tables.length,d.rejectedTables].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 const compared=compareStandingSeasons(evidence[0],evidence[1]);
 $('bc-data').innerHTML='<p>ฤดูกาลที่เลือก (หรือฤดูกาลล่าสุดในรายการที่พบ) และฤดูกาลก่อนหน้าที่มีในรายการ · อาจไม่ใช่ฤดูกาลปฏิทินปัจจุบัน · ไม่ใช่อันดับ ณ วันแข่งขัน</p>'+table(['Season','Source status','Observed at','Attempted at','Age','Tables','Rejected'],status)+'<h4>Verified standings</h4>'+(groups.length?'<label>เลือกฤดูกาล / Stage / Group <select id="bc-standing-group"></select></label><div id="bc-standing-tables"></div>':'<p>ยังไม่มีตารางอันดับที่ยืนยันได้</p>')+'<h4>Season comparison</h4><p>เปรียบเทียบทีมที่มีรหัสและชื่อเดียวกันและพบเพียงหนึ่งกลุ่มต่อฤดูกาล · ไม่คำนวณผลต่างอันดับข้ามกลุ่ม</p>'+(compared.length?table(['Team','Season A','Stage / Group A','Rank A','Win % A','Season B','Stage / Group B','Rank B','Win % B'],compared.map(r=>'<tr>'+[r.name,r.currentSeason,r.current.stage+' / '+r.current.group,r.current.rank,r.current.winPct===null?'—':fmt(r.current.winPct)+'%',r.previousSeason,r.previous.stage+' / '+r.previous.group,r.previous.rank,r.previous.winPct===null?'—':fmt(r.previous.winPct)+'%'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')):'<p>ยังไม่มีข้อมูลสองฤดูกาลที่เปรียบเทียบได้</p>');
 if(groups.length){
  const filter=$('bc-standing-group');
  options(filter,groups.map((g,i)=>({id:String(i),name:[g.season,g.stage,g.group].join(' / ')})),'ทุกกลุ่ม');
  const draw=()=>{
   const chosen=filter.value===''?groups:[groups[Number(filter.value)]].filter(Boolean);
   $('bc-standing-tables').innerHTML=chosen.map(g=>'<h3>'+esc([g.season,g.stage,g.group].join(' / '))+'</h3>'+table(['Season','Stage','Group','Rank','Team','Played','W','L','Win %','PF','PA','League points'],g.rows.map(r=>standingRow(g,r)))).join('');
  };
  filter.onchange=draw;draw();
 }
}
async function showApiTeams(){
 const request=++boxRequest,league=selected,season=$('bc-season').value;
 const observed=teamDirectory(rows);
 $('bc-data').innerHTML='<p>ทีมที่พบจากแมตช์ในช่วงที่เลือก · คลิกชื่อทีมเพื่อดูประวัติ</p>'+table(['Team ID','Team','ล่าสุด'],observed.map(t=>'<tr><td>'+esc(t.id)+'</td><td>'+teamProfileButton(t)+'</td><td>'+esc(t.start)+'</td></tr>'));wireTeamProfiles();
 if(!season){$('bc-data').insertAdjacentHTML('beforeend','<p>เลือกฤดูกาลเพื่อรวมรายชื่อทีมจากคลัง Teams และ Standings</p>');return;}
 const getDoc=kind=>get('basketball-api/'+kind+'/'+league.binding.leagueId+'/'+season+'.json.gz').catch(()=>null);
 const [teamDoc,standingDoc]=await Promise.all([getDoc('teams'),getDoc('standings')]);
 if(request!==boxRequest||view!=='teams'||selected!==league||$('bc-season').value!==season)return;
 const result=combinedTeamDirectory(rows,league,season,teamDoc,standingDoc);
 if(!result)return;
 $('bc-data').innerHTML='<h3>Season Team Directory — '+esc(season)+'</h3><p>Teams: '+esc(result.evidence.status)+' · Standings: '+esc(result.standing.status)+' · ทีมที่พบ '+result.teams.length+' · ไม่ใช่ทะเบียนทีมครบทั้งลีก</p><label>ค้นหาทีม <input type="search" id="bc-team-search" placeholder="ชื่อ / Team ID"></label><div id="bc-team-directory"></div>';
 const draw=()=>{
  const q=$('bc-team-search').value.trim().toLowerCase(),items=result.teams.filter(t=>(t.name+' '+t.id).toLowerCase().includes(q));
  $('bc-team-directory').innerHTML=table(['Team ID','Team','Country','Evidence','Matches in range','Identity'],items.map(t=>'<tr><td>'+esc(t.id)+'</td><td>'+(t.identityConflict?esc(t.name):'<button type="button" data-bc-metadata-team="'+esc(t.id)+'">'+esc(t.name)+'</button>')+'</td>'+[t.country,t.sources.join(' / '),t.matches,t.identityConflict?'ชื่อขัดแย้ง — รอตรวจ':'ตรงตามรหัสต้นทาง'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
  $('bc-team-directory').querySelectorAll('[data-bc-metadata-team]').forEach(button=>button.onclick=()=>{
   const t=result.teams.find(x=>x.id===button.dataset.bcMetadataTeam&&!x.identityConflict);if(!t)return;
   metadataProfile={leagueId:league.id,season,team:t,checkedAt:result.evidence.checkedAt};
   const el=$('bc-team');if(![...el.options].some(o=>o.value===t.id))el.add(new Option(t.name,t.id));
   openTeamProfile(t.id);
  });
 };$('bc-team-search').oninput=draw;draw();
}
function openTeamProfile(id){if(!known(id))return;const t=$('bc-team');if(![...t.options].some(o=>o.value===id))return;t.value=id;view='profile';page=0;document.querySelectorAll('[data-bc-view]').forEach(v=>v.setAttribute('aria-pressed',String(v.dataset.bcView==='profile')));render();}
function teamProfileButton(t){return '<button type="button" data-bc-team-profile="'+esc(t.id)+'">'+esc(t.name)+'</button>';}
function wireTeamProfiles(){document.querySelectorAll('[data-bc-team-profile]').forEach(b=>b.onclick=()=>openTeamProfile(b.dataset.bcTeamProfile));}
async function showTeamProfile(){
 const request=++boxRequest,league=selected,id=$('bc-team').value,season=$('bc-season').value,cutoff=$('bc-cutoff').value;
 const p=teamProfile(rows,league,id,cutoff);
 if(!p){
  const meta=metadataProfile;
  if(meta?.leagueId===league.id&&meta.season===season&&meta.team.id===id&&!meta.team.identityConflict){
   const t=meta.team;
   $('bc-data').innerHTML='<h3>'+esc(t.name)+'</h3><p>API-Basketball · Team ID '+esc(t.id)+' · '+esc(league.name)+' · '+esc(season)+'</p><p>Country '+esc(t.country)+' · National team '+esc(t.national===null?'—':t.national?'Yes':'No')+' · Evidence '+esc(t.sources.join(' / '))+' · Teams observed '+esc(meta.checkedAt)+'</p><p>ยังไม่มีประวัติแมตช์ที่ใช้ได้ในช่วงที่เลือก จึงไม่แสดงสถิติย้อนหลังหรือผู้เล่นที่ไม่ได้ยืนยัน</p><h4>Retained standings</h4>'+table(['Stage','Group','Rank','Win %','Checked At'],t.ranks.map(r=>'<tr>'+[r.stage,r.group,r.rank,r.winPct===null?'—':fmt(r.winPct)+'%',r.checkedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));return;
  }
  $('bc-data').textContent='เลือกทีมจาก Team Directory และกำหนดวันที่อ้างอิง';return;
 }
 const lines=[];for(const [scope,windows] of Object.entries(p.windows))for(const [n,h] of Object.entries(windows))lines.push('<tr>'+[scope,n,h.matches,h.wins,h.losses,fmt(h.winPct),fmt(h.pointsFor),fmt(h.pointsAgainst),h.matches?fmt(h.pointsFor-h.pointsAgainst):'—'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 $('bc-data').innerHTML='<h3>'+esc(p.team.name)+'</h3><p>League '+esc(league.id+' · '+league.name)+' · Provider '+esc(p.provider)+' · Team ID '+esc(id)+' · Season '+esc(season||'ทั้งหมดที่โหลด')+'</p><p class="muted">ประวัติก่อน '+esc(cutoff)+' เวลาไทย · เฉพาะข้อมูลในช่วงวันที่โหลด · ไม่ใช่ประวัติครบทุกการแข่งขัน</p><h4>ผลงานย้อนหลัง 5 / 10 / 15 / 20 / 25 นัด</h4>'+table(['Scope','Requested','Observed','W','L','Win %','PF avg','PA avg','Margin avg'],lines)+(p.provider==='Scores24'?'<p>Home/Away ยังไม่มีหลักฐานฝั่งการแข่งขัน</p>':'')+'<h4>อันดับลีกที่เก็บไว้</h4><div id="bc-profile-rank">กำลังตรวจข้อมูลอันดับ…</div><h4>ตารางแข่งล่วงหน้า ('+p.upcoming.length+')</h4>'+matchTable(p.upcoming.slice(0,25))+'<h4>ประวัติผลจบ ('+p.finished.length+')</h4>'+matchTable(p.finished.slice(0,25))+'<p class="muted">แสดงสูงสุด 25 นัดต่อส่วน · ดู H2H โดยเลือกคู่แข่งในแท็บ Statistics / H2H</p>';

 // Dossier panels use the same season/date selection as the existing profile.
 const profileHost=$('bc-data');
 profileHost.insertAdjacentHTML('beforeend','<h4>Team research dossier</h4><p class="muted">สถิติจากแมตช์ที่ยืนยันแล้วในช่วงที่โหลด · ไม่ใช่ประวัติอาชีพครบทุกฤดูกาล · เลือกคู่แข่งเพื่อดู H2H</p><div class="controls"><label>Scope<select id="bc-team-dossier-scope"><option value="overall">Overall</option>'+ (p.provider==='Scores24'?'':'<option value="home">Home</option><option value="away">Away</option>') +'<option value="h2h">H2H</option></select></label><label>Opponent<select id="bc-team-dossier-opp"></select></label><label>Window<select id="bc-team-dossier-size">'+HISTORY_WINDOWS.map(n=>'<option value="'+n+'">'+n+'</option>').join('')+'</select></label><button type="button" id="bc-team-dossier-csv">Export match history CSV</button><button type="button" id="bc-team-dossier-players">Player directory</button><button type="button" id="bc-team-dossier-lineups">Starting five history</button></div><div id="bc-team-dossier-body"></div>');
 const ds=$('bc-team-dossier-scope'),op=$('bc-team-dossier-opp'),sz=$('bc-team-dossier-size'),body=$('bc-team-dossier-body');
 const base=teamDossier(p,league,cutoff,'overall',10,'',rankOverlay);
 options(op,(base?.rivals||[]).map(t=>({id:t.id,name:t.name+' · '+t.matches+' นัด'})),'เลือกคู่แข่ง');
 const globalScope=$('bc-split').value;
 if([...ds.options].some(o=>o.value===globalScope))ds.value=globalScope;
 if([...op.options].some(o=>o.value===$('bc-opponent').value))op.value=$('bc-opponent').value;
 sz.value=$('bc-window').value;
 const nav=tab=>document.querySelector('[data-bc-view="'+tab+'"]')?.click();
 $('bc-team-dossier-players').onclick=()=>nav('playerdirectory');$('bc-team-dossier-lineups').onclick=()=>nav('lineuphistory');
 function drawDossier(){
  const d=teamDossier(p,league,cutoff,ds.value,Number(sz.value),op.value,rankOverlay);
  $('bc-team-dossier-csv').disabled=!d?.trend.length;
  if(!d){body.textContent='เลือกคู่แข่งที่มีประวัติสำหรับ H2H หรือเปลี่ยน Scope';return;}
  const tr=values=>'<tr>'+values.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
  const f=v=>v==null?'—':fmt(v);
  const win=teamPerformanceWindows(d);
  body.innerHTML='<h4>Form · '+esc(d.scope)+' · '+d.sample.matches+' / '+d.size+' นัด</h4>'+performanceChart(win,p.team.name,'Margin avg','Win %',100)+'<h4>Season history</h4>'+table(['Season','Matches','W','L','Win %','PF avg','PA avg','Margin'],d.seasons.map(t=>tr([t.season,t.matches,t.wins,t.losses,f(t.winPct),f(t.pf),f(t.pa),f(t.margin)])))+'<h4>Quarter / Half / OT by window</h4><p>นับเฉพาะช่วงคะแนนที่ตรวจสอบได้ · OT เฉพาะนัดที่มี OT จริง · NCAA แบบสองครึ่งไม่สร้าง Quarter</p>'+table(['Window','Period','Observed / matches','W','L','Tie','PF avg','PA avg','Win %'],d.periodWindows.flatMap(w=>Object.entries(w.periods).map(([k,v])=>tr([w.size,k,v.observed+'/'+w.matches,v.wins,v.losses,v.ties,f(v.pointsFor),f(v.pointsAgainst),f(v.winPct)]))))+'<h4>Opponent history — all loaded finals</h4>'+table(['Opponent','Matches','W','L','Tie','Win %','PF avg','PA avg'],d.rivals.map(v=>tr([v.name,v.matches,v.wins,v.losses,v.draws,f(v.winPct),f(v.pf),f(v.pa)])))+'<h4>Rank &amp; odds history</h4><p>อันดับและราคาที่บันทึกก่อนแข่งเท่านั้น · ช่องว่างไม่แทนด้วยศูนย์</p>'+[false,true].map(odds=>{const svg=rankTrendSvg(d.trend,p.team.name,odds);return svg?'<div class="bc-scroll">'+svg+'</div>':'<p>ยังไม่มีหลักฐาน '+(odds?'ราคา':'อันดับ')+' ย้อนหลัง</p>';}).join('')+table(['Date','Opponent','PF','PA','Own Rank','Opponent Rank','Rank Diff','Own Odds','Opponent Odds'],d.trend.map(t=>tr([t.date,t.opponent,t.pf,t.pa,t.ownRank,t.opponentRank,t.rankDifference,t.ownOdds,t.opponentOdds])));
  $('bc-team-dossier-csv').onclick=()=>saveHistoryFile(teamDossierCsv(d),'text/csv;charset=utf-8','basketball-team-'+league.id+'-'+id+'-'+d.scope+'-'+cutoff+'.csv');
 }
 ds.onchange=op.onchange=sz.onchange=drawDossier;drawDossier();
 ensureRankOverlay().promise.then(()=>{if(request===boxRequest&&selected===league&&view==='profile'&&body.isConnected)drawDossier();});
 const target=$('bc-profile-rank');
 if(p.provider!=='API-Basketball'){
  const b=league.binding,rankRows=new Map();
  for(const r of rows){const side=String(r.aId)===id?0:String(r.bId)===id?1:-1;if(side<0)continue;const st=r.standings?.[side];const sourceOK=b.provider==='ESPN'?typeof st?.source==='string'&&st.source.startsWith('https://site.api.espn.com/apis/v2/sports/'+b.feed+'/standings?season='):st?.source==='https://scores24.live/en/basketball/l-'+b.leagueSlug+'/standings';if(!sourceOK||st.provider!==b.provider||st.teamId!==id||st.basis!=='latest_verified_table'||!Number.isInteger(st.rank)||st.rank<=0||!Number.isFinite(Date.parse(st.checkedAt))||Date.parse(st.checkedAt)>Date.now())continue;const key=JSON.stringify([st.source,st.scope,st.seasonYear??st.season]);if(!rankRows.has(key)||Date.parse(st.checkedAt)>Date.parse(rankRows.get(key).checkedAt))rankRows.set(key,st);}
  target.innerHTML=rankRows.size?'<p>อันดับจากแมตช์ที่โหลด ไม่ใช่อันดับ ณ วันแข่ง</p>'+table(['Season','Scope','Rank','Checked at'],[...rankRows.values()].map(t=>'<tr>'+[t.seasonYear??t.season,t.scope,t.rank,t.checkedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')):'ยังไม่พบอันดับที่ยืนยันได้';return;
 }
 if(!season){target.textContent='เลือกฤดูกาลเพื่อดูอันดับจากคลัง API-Basketball';return;}
 let doc;try{doc=await get('basketball-api/standings/'+league.binding.leagueId+'/'+season+'.json.gz')}catch{doc=null;}
 if(request!==boxRequest||selected!==league||view!=='profile'||!target.isConnected)return;
 const ranks=profileApiRanks(doc,league.binding,season,id);
 target.innerHTML=ranks.length?'<p>อันดับล่าสุดที่เก็บไว้ แยก Stage/Group ไม่ใช่อันดับ ณ วันแข่ง</p>'+table(['Season','Stage','Group','Rank','Played','W','L','Checked at'],ranks.map(t=>'<tr>'+[t.season,t.stage,t.group,t.rank,t.played,t.wins,t.losses,t.checkedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')):'ยังไม่พบอันดับที่ยืนยันได้สำหรับทีมและฤดูกาลนี้';
}
function openPlayerProfile(id,matchId=''){if(!known(id))return;playerId=id;playerMatchId=matchId;view='playerprofile';document.querySelectorAll('[data-bc-view]').forEach(v=>v.setAttribute('aria-pressed',String(v.dataset.bcView==='playerprofile')));render();}
function playerButton(p){return '<button type="button" data-bc-player="'+esc(p.playerId??p.id)+'">'+esc(p.name)+'</button>';}
function wirePlayers(matchId=''){document.querySelectorAll('[data-bc-player]').forEach(b=>b.onclick=()=>openPlayerProfile(b.dataset.bcPlayer,matchId));}
function shootingTable(h){
 return table(['Shooting','Games observed','Made','Attempts','Rate'],Object.entries(h.shooting).map(([k,m])=>'<tr>'+[k,m.observed,m.made??'—',m.attempted??'—',m.percent===null?'—':fmt(m.percent)+'%'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
}
function trendSvg(points,key){
 const present=points.filter(p=>Number.isFinite(p.value));
 if(!present.length)return '<p>ยังไม่มีข้อมูล '+esc(key)+' ที่ยืนยันได้</p>';
 const max=Math.max(key.endsWith('%')?100:1,...present.map(p=>p.value)),x=i=>40+(points.length===1?331:i*662/(points.length-1)),y=v=>170-150*v/max;
 const lines=points.map((p,i)=>i&&Number.isFinite(p.value)&&Number.isFinite(points[i-1].value)?'<line x1="'+x(i-1)+'" y1="'+y(points[i-1].value)+'" x2="'+x(i)+'" y2="'+y(p.value)+'" stroke="#2563eb" stroke-width="2"/>':'').join('');
 const dots=points.map((p,i)=>Number.isFinite(p.value)?'<circle cx="'+x(i)+'" cy="'+y(p.value)+'" r="4" fill="#2563eb"><title>'+esc(p.date+' '+p.opponent+' '+fmt(p.value))+'</title></circle><text x="'+x(i)+'" y="'+Math.max(11,y(p.value)-9)+'" text-anchor="middle" font-size="10" fill="currentColor">'+esc(Number.isInteger(p.value)?p.value:p.value.toFixed(1))+'</text>':'').join('');
 const dates=points.map((p,i)=>i===0||i===points.length-1||i%5===0?'<text x="'+x(i)+'" y="198" text-anchor="middle" font-size="10" fill="currentColor">'+esc(p.date.slice(5))+'</text>':'').join('');
 return '<div class="bc-scroll"><svg role="img" aria-label="'+esc(key+' trend')+'" viewBox="0 0 720 210" style="min-width:600px;width:100%;height:auto"><path d="M40 20V170H702" stroke="currentColor" opacity=".4" fill="none"/><text x="35" y="23" font-size="10" fill="currentColor" text-anchor="end">'+esc(max.toFixed(0))+'</text><text x="35" y="173" font-size="10" fill="currentColor" text-anchor="end">0</text>'+lines+dots+dates+'</svg></div><p class="muted">เว้นช่วงกราฟเมื่อข้อมูลขาด · '+present.length+' / '+points.length+' นัดมีข้อมูล</p>';
}
function renderAdvanced(h,p,records,directory,cutoff,limit){
 const host=$('bc-advanced');if(!host)return;
 host.innerHTML='<h4>Player performance — 5 / 10 / 15 / 20 / 25</h4><p>ทุกทีมในลีก/ฤดูกาลที่โหลด · แกนซ้าย PTS เฉลี่ย · แกนขวา MIN เฉลี่ย · ตัวหารแต่ละสถิติแสดงใต้กราฟ</p>'+performanceChart(performanceWindows(records,p.id,cutoff),p.name,'PTS avg','MIN avg')+'<h4>Shooting & Efficiency</h4>'+shootingTable(h)+'<p class="muted">เปอร์เซ็นต์รวม = ยิงลงรวม / ยิงทั้งหมดรวม · eFG% = (FGM + 0.5 × 3PM) / FGA · TS% ประมาณ = PTS / [2 × (FGA + 0.44 × FTA)] · ใช้เฉพาะนัดที่มีข้อมูลครบสำหรับแต่ละสูตร · 0 attempts แสดง —</p><h4>Performance Trend</h4><label>Metric <select id="bc-trend-metric">'+['PTS','REB','AST','STL','BLK','TO','FG%','3PT%','FT%'].map(k=>'<option>'+esc(k)+'</option>').join('')+'</select></label><div id="bc-player-trend"></div><h4>Player Comparison</h4><label>เปรียบเทียบกับ <select id="bc-compare-player"><option value="">เลือกผู้เล่น B</option>'+directory.filter(x=>x.id!==p.id).map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name+' · '+x.id)+'</option>').join('')+'</select></label><div id="bc-compare-result"></div>';
 const trend=()=>{const key=$('bc-trend-metric').value;$('bc-player-trend').innerHTML=trendSvg(playerTrend(h.rows,key),key);};$('bc-trend-metric').onchange=trend;trend();
 const compare=()=>{const id=$('bc-compare-player').value,other=directory.find(x=>x.id===id),target=$('bc-compare-result');if(!other){target.textContent='เลือกผู้เล่นอีกคนในลีกและฤดูกาลที่โหลด';return;}
  const a=playerHistory(records,p.id,cutoff,limit,''),b=playerHistory(records,id,cutoff,limit,'');
  const rate=m=>m.percent===null?'—':fmt(m.percent)+'%';
  const tr=(k,x,y)=>'<tr><th>'+esc(k)+'</th>'+[x,y].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
  const body=[tr('Observed games',a.sample,b.sample),...['PTS','REB','AST','STL','BLK','TO'].map(k=>tr(k+' / game',fmt(a.metrics[k].average)+' (n='+a.metrics[k].observed+')',fmt(b.metrics[k].average)+' (n='+b.metrics[k].observed+')')),...Object.keys(a.shooting).map(k=>tr(k,rate(a.shooting[k])+' (n='+a.shooting[k].observed+')',rate(b.shooting[k])+' (n='+b.shooting[k].observed+')'))];
  target.innerHTML='<p class="muted">เปรียบเทียบย้อนหลัง '+limit+' นัด ก่อน '+esc(cutoff)+' ในลีก/ฤดูกาลที่โหลด โดยไม่จำกัดทีมทั้งสองฝั่ง · จำนวนแมตช์อาจต่างกัน</p>'+table(['Metric',p.name,other.name],body)+performanceChart(performanceWindows(records,p.id,cutoff),p.name,'PTS avg','MIN avg')+performanceChart(performanceWindows(records,other.id,cutoff),other.name,'PTS avg','MIN avg');
 };$('bc-compare-player').onchange=compare;compare();
}
function showCareerReport(result,league,cutoff){
 const directory=playerDirectory(result.records);
 $('bc-data').innerHTML='<h3>Player Career &amp; Season History</h3><p>เฉพาะลีก '+esc(league.name)+' · Provider '+esc(league.binding.provider)+' · ก่อน '+esc(cutoff)+' · ทุกฤดูกาลในช่วงวันที่โหลด ไม่จำกัดทีม · '+(league.binding.provider==='API-Basketball'?'ตรวจคลังสูงสุด 25 แมตช์ล่าสุด · ':'')+'ไม่ใช่ประวัติอาชีพทั้งหมดหรือหลักฐานการย้ายทีมอย่างเป็นทางการ</p><label>นักกีฬา <select id="bc-career-player"><option value="">เลือกนักกีฬา</option>'+directory.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name+' · '+p.id)+'</option>').join('')+'</select></label><div id="bc-career-detail"></div>';
 const el=$('bc-career-player');if(directory.some(p=>p.id===playerId))el.value=playerId;
 function draw(){
  const id=el.value,target=$('bc-career-detail');if(!id){target.textContent='เลือกนักกีฬาจากข้อมูลที่ยืนยันแล้ว';return;}
  playerId=id;const c=playerCareer(result.records,id,league,cutoff);
  if(!c?.reported){target.textContent='ยังไม่มีประวัติที่ยืนยันได้ก่อนวันที่อ้างอิง';return;}
  const avg=(r,k)=>r.metrics[k]?.average==null?'—':fmt(k==='seconds'?r.metrics[k].average/60:r.metrics[k].average)+' (n='+r.metrics[k].observed+')';
  const cells=r=>[r.first,r.last,r.reported,r.appearances,r.starts,r.dnp,avg(r,'seconds'),avg(r,'PTS'),avg(r,'REB'),avg(r,'AST')];
  const row=vs=>'<tr>'+vs.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
  const heads=['First observed','Last observed','Reported','Played','Starts','DNP','MIN avg','PTS avg','REB avg','AST avg'];
  target.innerHTML='<h4>'+esc(c.name)+' · '+esc(c.playerId)+'</h4><p>พบ '+c.reported+' รายงาน · '+esc(c.first)+' – '+esc(c.last)+' · แยกฤดูกาลตามรหัสต้นทาง ไม่เทียบข้าม Provider</p><h4>Season totals &amp; averages</h4>'+table(['Season',...heads],c.seasons.map(r=>row([r.season,...cells(r)])))+'<h4>Season performance — PTS / MIN</h4>'+performanceChart([...c.seasons].reverse().slice(-25).map(r=>({label:r.season,sample:r.appearances,bar:r.metrics.PTS.average,line:r.metrics.seconds.average===null?null:r.metrics.seconds.average/60,barN:r.metrics.PTS.observed,lineN:r.metrics.seconds.observed})),c.name,'PTS avg','MIN avg')+'<h4>Teams by season</h4>'+table(['Season','Team ID','Team names observed',...heads],c.teams.map(r=>row([r.season,r.teamId,r.teamNames.join(' / '),...cells(r)])))+'<h4>Observed team changes</h4><p>การเปลี่ยนทีมระหว่างแมตช์ที่พบ อาจมีแมตช์หรือช่วงเวลาที่ขาดหาย ไม่ใช่วันซื้อขายหรือย้ายทีม</p>'+table(['Previous date','Previous team','Previous season','Next date','Next team','Next season'],c.transitions.map(r=>row([r.previousDate,r.previousTeam,r.previousSeason,r.nextDate,r.nextTeam,r.nextSeason])))+'<button type="button" id="bc-career-export">Export season CSV</button>';
  $('bc-career-export').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};const lines=[['Provider','League ID','Player ID','Season','Team ID','Team names','First observed','Last observed','Reported','Played','Starts','DNP','MIN avg','MIN observed','PTS avg','PTS observed','REB avg','REB observed','AST avg','AST observed']];for(const r of c.teams)lines.push([c.provider,c.leagueId,c.playerId,r.season,r.teamId,r.teamNames.join(' / '),r.first,r.last,r.reported,r.appearances,r.starts,r.dnp,...['seconds','PTS','REB','AST'].flatMap(k=>[r.metrics[k].average===null?null:k==='seconds'?r.metrics[k].average/60:r.metrics[k].average,r.metrics[k].observed])]);saveHistoryFile('\ufeff'+lines.map(line=>line.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-career-'+c.playerId+'.csv');};
 }
 el.onchange=draw;draw();
}
function showPerformanceDashboard(result,league,cutoff){
 const team=$('bc-team').value,opp=$('bc-opponent').value,scope=$('bc-split').value,size=Number($('bc-window').value),season=$('bc-season').value,provider=league.binding.provider;
 const names=teamDirectory(rows),a=names.find(t=>t.id===team),b=names.find(t=>t.id===opp);
 const report=a&&b?historicalComparison(rows,league,team,opp,scope,size,cutoff):null;
 const directory=playerDirectory(result.records),playerSupported=provider!=='Scores24',exportRows=[];
 const row=values=>'<tr>'+values.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 const windows=(points,bar,line)=>table(['Window','Observed',bar,'Metric n',line,'Metric n'],points.map(p=>row([p.label,p.sample,fmt(p.bar),p.barN,fmt(p.line),p.lineN])));
 const add=(type,id,name,scope,points,bar,line)=>points.map(p=>[provider,league.id,season||'all_loaded',cutoff,type,id,name,scope,p.label,p.sample,bar,p.bar,p.barN,line,p.line,p.lineN]);
 let teamsHtml='';
 if(report){
  for(const [t,d,other] of [[a,report.a,b],[b,report.b,a]]){
   const points=teamPerformanceWindows(d);exportRows.push(...add('team',t.id,t.name,scope,points,'Margin avg','Win %'));
   const seasons=teamSeasonPerformance(allRows,league,t.id,other.id,scope,cutoff);
   teamsHtml+='<h4>'+esc(t.name)+'</h4>'+performanceChart(points,t.name,'Margin avg','Win %',100)+windows(points,'Margin avg','Win %')+'<h5>Season comparison — ทุกฤดูกาลที่โหลด</h5>'+table(['Season','Observed','W','L','Win %','PF avg','PA avg','Margin avg'],(seasons||[]).map(v=>row([v.season,v.matches,v.wins,v.losses,fmt(v.winPct),fmt(v.pf),fmt(v.pa),fmt(v.margin)])));
  }
 }else teamsHtml='<p>เลือกทีม A และ B ที่แตกต่างกัน และขอบเขตที่รองรับ เพื่อเปรียบเทียบผลงานทีม</p>';
 $('bc-data').innerHTML='<h3>Team &amp; Player Performance Dashboard</h3><p>League '+esc(league.name)+' · '+esc(provider)+' · ก่อน '+esc(cutoff)+' · ฤดูกาล '+esc(season||'ทั้งหมดที่โหลด')+'</p><p>ช่วงย้อนหลัง 5 / 10 / 15 / 20 / 25 นัดซ้อนกัน · กราฟแต่ละรูปมีสเกลของตนเอง · ไม่ใช่การคาดการณ์ผลการแข่งขัน</p><h4>Team performance</h4><p>แกนซ้ายผลต่างคะแนนเฉลี่ย · แกนขวา Win % · '+esc(scope)+'</p>'+teamsHtml+'<h4>Player performance</h4>'+(playerSupported?'<p>พบ Player Box Score ที่ยืนยัน '+result.verifiedMatches+' / '+result.eligibleMatches+' แมตช์ผลจบในช่วงที่โหลด · '+(provider==='API-Basketball'?'ตรวจสูงสุด 25 แมตช์ล่าสุดในลีกก่อนวันที่อ้างอิง · ':'')+'เลือกผู้เล่นสองคนจากข้อมูลที่มี ไม่จำกัดทีม · เปรียบเทียบ PTS / MIN, REB / AST, STL / BLK และ TO / PF ตามจำนวนตัวอย่างจริง</p><div class="controls"><label>Player A<select id="bc-perf-a"></select></label><label>Player B<select id="bc-perf-b"></select></label></div><div id="bc-perf-players"></div>':'<p>แหล่งข้อมูลนี้ยังไม่รองรับ Player Box Score ที่ยืนยันได้</p>')+'<button type="button" id="bc-perf-export">Export performance windows CSV</button>';
 let playerRows=[];
 if(playerSupported){
  const pa=$('bc-perf-a'),pb=$('bc-perf-b'),choices=directory.map(p=>({id:p.id,name:p.name+' · '+p.id}));
  options(pa,choices,'เลือก Player A');options(pb,choices,'เลือก Player B');
  if(directory.some(p=>p.id===playerId))pa.value=playerId;
  function draw(){
   playerRows=[];const chosen=[pa.value,pb.value].filter(Boolean);
   if(new Set(chosen).size!==chosen.length){$('bc-perf-players').textContent='เลือกนักกีฬาคนละคน';return;}
   $('bc-perf-players').innerHTML=chosen.map(id=>{
    const p=directory.find(x=>x.id===id),points=performanceWindows(result.records,id,cutoff);
    playerRows.push(...add('player',id,p.name,'all_teams',points,'PTS avg','MIN avg'));
    const extra=[['REB','AST'],['STL','BLK'],['TO','PF'],['OREB','DREB']].map(([left,right])=>{
     const series=playerMetricWindows(result.records,id,cutoff,left,right),bl=left+' avg',ll=right+' avg';
     playerRows.push(...add('player',id,p.name,'all_teams',series,bl,ll));
     return '<h5>'+esc(bl+' / '+ll)+'</h5>'+performanceChart(series,p.name,bl,ll)+windows(series,bl,ll);
    }).join('');
    const career=playerCareer(result.records,id,league,cutoff);
    const metric=(r,k)=>r.metrics[k].average===null?'—':fmt(k==='seconds'?r.metrics[k].average/60:r.metrics[k].average)+' (n='+r.metrics[k].observed+')';
    return '<h4>'+esc(p.name)+'</h4>'+performanceChart(points,p.name,'PTS avg','MIN avg')+windows(points,'PTS avg','MIN avg')+extra+'<h5>Season statistics — เฉพาะฤดูกาลที่เลือกหรือโหลดทั้งหมด</h5>'+table(['Season','Played','Starts','PTS avg','MIN avg','REB avg','AST avg','STL avg','BLK avg','TO avg','PF avg','OREB avg','DREB avg'],(career?.seasons||[]).map(r=>row([r.season,r.appearances,r.starts,...['PTS','seconds','REB','AST','STL','BLK','TO','PF','OREB','DREB'].map(k=>metric(r,k))])));
   }).join('')||'<p>เลือกนักกีฬาจากรายชื่อที่ยืนยันแล้ว</p>';
  }
  pa.onchange=pb.onchange=draw;draw();
 }
 $('bc-perf-export').onclick=()=>saveHistoryFile(performanceExport([...exportRows,...playerRows]),'text/csv;charset=utf-8','basketball-performance-'+league.id+'-'+cutoff+'.csv');
}
async function showPlayerDirectory(mode){
 const request=++boxRequest,league=selected,sourceRows=(mode==='playercareer'?allRows:rows).slice(),cutoff=$('bc-cutoff').value,team=$('bc-team').value,limit=Number($('bc-window').value);
 const apiOnly=league.binding.provider==='API-Basketball';
 if(!apiOnly&&league.binding.provider!=='ESPN'){if(mode==='performance'){showPerformanceDashboard({records:[],verifiedMatches:0,eligibleMatches:0},league,cutoff);return;}$('bc-data').textContent='ยังไม่มี Player Box Score ที่ยืนยันแล้วสำหรับแหล่งข้อมูลลีกนี้';return;}
 $('bc-data').textContent='กำลังตรวจคลัง Player Box Score…';
 const docs=new Map();
 if(apiOnly){
  // At most 25 retained sidecars per view, never query the provider directly.
  const eligible=sourceRows.filter(r=>final(r)&&r.date<cutoff&&Date.parse(r.start)<=Date.now()&&(['playercareer','performance'].includes(mode)||!team||[String(r.aId),String(r.bId)].includes(team))).sort((a,b)=>Date.parse(b.start)-Date.parse(a.start));
  const pinned=mode==='playerprofile'?eligible.find(r=>r.id===playerMatchId):null;
  const candidates=pinned?[pinned,...eligible.filter(r=>r.id!==pinned.id).slice(0,24)]:eligible.slice(0,25);
  for(let i=0;i<candidates.length;i+=4){await Promise.all(candidates.slice(i,i+4).map(async r=>{try{const doc=await get('basketball-api/player-stats/'+r.date+'/'+r.sourceMatchId+'.json.gz');docs.set(r.id,doc);}catch{}}));if(request!==boxRequest||selected!==league||view!==mode)return;}
 }else{
  const dates=[...new Set(sourceRows.filter(r=>final(r)).map(r=>r.date))];
  for(let i=0;i<dates.length;i+=4){await Promise.all(dates.slice(i,i+4).map(async date=>{try{const doc=await get('sports-detail/basketball/boxscores/'+date+'.json.gz');if(doc?.sport==='basketball'&&doc.date===date)docs.set(date,doc);}catch{}}));if(request!==boxRequest||selected!==league||view!==mode)return;}
 }
 const result=apiOnly?apiPlayerRecords(sourceRows,league,docs):playerRecords(sourceRows,league,docs),directory=playerDirectory(result.records);
 const note='<p class="muted">Player Box Score ยืนยันได้ '+result.verifiedMatches+' / '+result.eligibleMatches+' แมตช์ผลจบในช่วงที่โหลด · '+(apiOnly?'ตรวจเฉพาะสูงสุด 25 นัดล่าสุดตามทีม/วันอ้างอิง · ข้อมูล source-only ไม่อนุมาน DNP หรือ Shooting percentages':'ไม่รวม DNP เป็นนัดลงเล่น')+' · ไม่ใช่ทะเบียนนักกีฬาครบทั้งลีก</p>';
 if(mode==='performance'){showPerformanceDashboard(result,league,cutoff);return;}
 if(mode==='playercareer'){showCareerReport(result,league,cutoff);return;}
 if(mode==='lineuphistory'){
  if(!team){$('bc-data').innerHTML=note+'<p>เลือกทีม A เพื่อดูประวัติตัวจริงย้อนหลัง</p>';return;}
  const all=lineupHistory(result.records,team,cutoff),sample=all.slice(0,limit);const continuity=lineupContinuity(sample);
  $('bc-data').innerHTML=note+'<h3>Starting Five History</h3><p>พบ '+all.length+' นัด · แสดง '+sample.length+' นัดก่อน '+esc(cutoff)+' · ตัวจริงตามต้นทาง ไม่ใช่การคาดการณ์หรือชุดผู้เล่นในสนามทุกจังหวะ</p>'+table(['Date','Opponent','Starting Five','Bench played','DNP','Match'],sample.map(g=>'<tr><td>'+esc(g.match.date)+'</td><td>'+esc(g.opponent)+'</td><td>'+g.starters.map(playerButton).join(' ')+'</td><td>'+esc(g.bench.map(p=>p.name).join(', '))+'</td><td>'+esc(apiOnly?'ยังไม่ยืนยัน':g.dnp.map(p=>p.name).join(', '))+'</td><td><a href="'+esc(apiOnly?'sports.html?sport=basketball&date='+g.match.date:link(g.match))+'">Match</a></td></tr>'))+'<h4>Starting Five combinations</h4><p>สถิติผลชนะ–แพ้เมื่อใช้ตัวจริงชุดนั้นในแมตช์ที่ยืนยันแล้ว ไม่ใช่ประสิทธิภาพขณะผู้เล่นทั้งห้าอยู่ในสนามพร้อมกัน</p>'+table(['Starting Five','Observed games','W','L'],continuity.groups.map(g=>'<tr><td>'+g.players.map(playerButton).join(' ')+'</td>'+[g.games,g.wins,g.losses].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<h4>Lineup continuity</h4><p>จำนวนตัวจริงที่ซ้ำกับแมตช์ที่ยืนยันได้ก่อนหน้า (อาจไม่ใช่แมตช์ติดกันจริง)</p>'+table(['Date','Opponent','Retained starters / 5'],continuity.changes.map(g=>'<tr>'+[g.date,g.opponent,g.retained===null?'—':g.retained+'/5'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));wirePlayers();return;
 }
 if(mode==='playerdirectory'){
  $('bc-data').innerHTML=note+'<label>ค้นหาผู้เล่น <input id="bc-player-search" type="search" placeholder="ชื่อ / Player ID" value="'+esc(playerSearch)+'"></label><div id="bc-player-list"></div>';
  const draw=()=>{const q=$('bc-player-search').value.trim().toLowerCase();playerSearch=$('bc-player-search').value;const found=directory.filter(p=>(!team||p.teams.some(t=>t.id===team))&&(!q||(p.id+' '+p.name).toLowerCase().includes(q)));$('bc-player-list').innerHTML='<p>พบ '+found.length+' คน · แสดงสูงสุด 200 คนต่อผลค้นหา</p>'+table(['Player ID','Player','Teams observed','Reported games','Appearances'],found.slice(0,200).map(p=>'<tr><td>'+esc(p.id)+'</td><td>'+playerButton(p)+'</td>'+[p.teams.map(t=>t.name).join(', '),p.reportedGames,p.appearances].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));wirePlayers();};$('bc-player-search').oninput=draw;draw();return;
 }
 const p=directory.find(x=>x.id===playerId);
 if(!p){$('bc-data').innerHTML=note+'<p>เลือกผู้เล่นจาก Player Directory หรือ Player Stats ก่อน</p>';return;}
 const h=playerHistory(result.records,p.id,cutoff,limit,team);
 if(!h){$('bc-data').innerHTML=note+'<p>ตรวจสอบวันที่และช่วงย้อนหลัง</p>';return;}
 $('bc-data').innerHTML=note+'<h3>'+esc(p.name)+'</h3><p>'+esc(league.binding.provider)+' · Player ID '+esc(p.id)+' · '+esc(league.name)+' · ทีมที่พบในคลัง: '+esc(p.teams.map(t=>t.name).join(', '))+'</p><p>ข้อมูลประวัติส่วนตัวที่ยืนยันได้แสดงใน Player profile evidence ด้านล่าง</p><p>ก่อน '+esc(cutoff)+' · รายงาน '+h.reportedGames+' นัด · ลงเล่น '+h.appearances+' · DNP '+(apiOnly?'ยังไม่ยืนยัน':h.dnp)+' · ตัวอย่างย้อนหลัง '+h.sample+' / '+limit+' นัด · ตัวจริง '+h.starts+'</p>'+table(['Metric','Observed','Total','Average'],PLAYER_METRICS.map(k=>{const m=h.metrics[k];return '<tr>'+[k==='seconds'?'Minutes (exact clock only)':k,m.observed,m.total===null?'—':fmt(k==='seconds'?m.total/60:m.total),m.average===null?'—':fmt(k==='seconds'?m.average/60:m.average)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';}))+'<div id="bc-advanced"></div><h4>Match History</h4>'+table(['Date','Team','Opponent','Role','MIN','PTS','REB','AST','STL','BLK','TO','PF','Match'],h.rows.map(r=>'<tr>'+[r.match.date,r.team,r.opponent,r.starter?'Starter':'Bench',...['MIN','PTS','REB','AST','STL','BLK','TO','PF'].map(k=>r.stats[k])].map(v=>'<td>'+esc(v)+'</td>').join('')+'<td><a href="'+esc(link(r.match))+'">Match Details</a></td></tr>')); 
 const bio=playerBiography(result.records,p.id,cutoff);
 const fields=bio?.fields||{},photo=fields.photo?.value;
 const bioRow=(label,key)=>'<tr>'+[label,fields[key]?.value,fields[key]?.checkedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 const bioPanel='<h4>Player profile evidence</h4><p>ข้อมูลจาก ESPN Summary ที่ตรงกับ Player ID และทีมในแมตช์ · ทีมที่พบล่าสุดไม่ใช่การยืนยันสังกัดปัจจุบัน · ข้อมูลที่ไม่มีหลักฐานแสดง —</p>'+(photo?'<img alt="'+esc(p.name)+'" src="'+esc(photo)+'" width="100" loading="lazy" referrerpolicy="no-referrer">':'')+table(['Field','Observed value','Checked at'],[['วันเกิด','birthDate'],['สัญชาติ','nationality'],['ส่วนสูง','height'],['น้ำหนัก','weight'],['ตำแหน่ง','position']].map(([label,key])=>bioRow(label,key)))+'<p>อายุ ณ '+esc(cutoff)+': '+esc(bio?.age)+' · จำนวนแมตช์ที่พบหลักฐานโปรไฟล์ '+esc(bio?.observedMatches??0)+'</p>';
 $('bc-advanced').insertAdjacentHTML('beforebegin',bioPanel);
 renderAdvanced(h,p,result.records,directory,cutoff,limit);
}
function historicalChartSvg(points,name){
 if(!Array.isArray(points)||!points.length||points.length>25||points.some(p=>!dateOk(p.date)||!Number.isSafeInteger(p.pf)||p.pf<0||!Number.isSafeInteger(p.pa)||p.pa<0||p.margin!==p.pf-p.pa))return '';
 const w=Math.max(660,points.length*56+126),h=324,l=54,rr=70,top=48,base=266,span=base-top,step=(w-l-rr)/points.length,x=i=>l+step*(i+.5);
 const maxScore=Math.max(20,Math.ceil(Math.max(...points.flatMap(p=>[p.pf,p.pa]))/20)*20);
 const maxMargin=Math.max(10,Math.ceil(Math.max(...points.map(p=>Math.abs(p.margin)))/10)*10);
 const sy=v=>base-span*v/maxScore,my=v=>top+span*(maxMargin-v)/(2*maxMargin),zero=my(0),bw=Math.min(34,step*.52);
 const grid=[0,.25,.5,.75,1].map(t=>{const yy=top+t*span;return '<line x1="'+l+'" x2="'+(w-rr)+'" y1="'+yy+'" y2="'+yy+'" stroke="#cbd5e1" stroke-opacity=".8"/><text x="'+(l-8)+'" y="'+(yy+4)+'" text-anchor="end" font-size="11">'+(maxMargin*(1-2*t))+'</text><text x="'+(w-rr+8)+'" y="'+(yy+4)+'" font-size="11">'+(maxScore*(1-t))+'</text>';}).join('');
 const bars=points.map((p,i)=>{const yy=my(p.margin),bh=Math.abs(yy-zero),color=p.margin>0?'#2563eb':p.margin<0?'#dc2626':'#64748b',inside=bh>=16;return '<rect x="'+(x(i)-bw/2)+'" y="'+Math.min(yy,zero)+'" width="'+bw+'" height="'+Math.max(1,bh)+'" fill="'+color+'" rx="1"><title>'+esc(p.date+' '+p.opponent+' · '+p.pf+':'+p.pa)+'</title></rect><text x="'+x(i)+'" y="'+(inside?(yy+zero)/2+4:p.margin<0?yy+12:yy-5)+'" font-size="11" font-weight="600" text-anchor="middle" fill="'+(inside?'#fff':'#0f172a')+'">'+(p.margin>0?'+':'')+p.margin+'</text>';}).join('');
 const series=[['pf','#166534'],['pa','#ea580c']];
 const lines=series.map(([k,c])=>'<polyline points="'+points.map((p,i)=>x(i)+','+sy(p[k])).join(' ')+'" fill="none" stroke="'+c+'" stroke-width="2"/>').join('');
 const dots=points.map((p,i)=>{
  const y1=sy(p.pf),y2=sy(p.pa),near=Math.abs(y1-y2)<17;
  return series.map(([k,c],j)=>{const yy=sy(p[k]),labelY=yy-8-(near&&j?14:0);return '<circle cx="'+x(i)+'" cy="'+yy+'" r="3.4" fill="'+c+'" stroke="#fff" stroke-width=".8"><title>'+esc(p.date+' '+p.opponent+' '+k+' '+p[k])+'</title></circle><text x="'+x(i)+'" y="'+labelY+'" font-size="11" font-weight="600" text-anchor="middle" stroke="#fff" stroke-width="2.4" paint-order="stroke" fill="'+c+'">'+p[k]+'</text>';}).join('');
 }).join('');
 const labels=points.map((p,i)=>'<text x="'+x(i)+'" y="284" font-size="10" text-anchor="middle">'+(i+1)+'</text><text x="'+x(i)+'" y="299" font-size="10" text-anchor="middle">'+esc(p.date.slice(5))+'</text>').join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(name+' score and margin trend')+'" viewBox="0 0 '+w+' '+h+'" width="'+w+'" height="'+h+'" style="max-width:none;height:auto;font-family:Arial,sans-serif" fill="#0f172a"><title>'+esc(name)+'</title><rect width="'+w+'" height="'+h+'" fill="#fff"/><text x="'+l+'" y="18" font-size="13" font-weight="700">'+esc(name)+'</text><text x="8" y="37" font-size="11">ผลต่าง</text><text x="'+(w-8)+'" y="37" text-anchor="end" font-size="11">คะแนน</text>'+grid+'<line x1="'+l+'" x2="'+(w-rr)+'" y1="'+zero+'" y2="'+zero+'" stroke="#64748b" stroke-width="1.1"/>'+bars+lines+dots+labels+'<text x="'+(w/2)+'" y="317" text-anchor="middle" font-size="11">Match History · เก่าไปใหม่</text></svg>';
}
function historicalTrend(points,name,key){
 const svg=historicalChartSvg(points,name);
 if(!svg)return '<h4>'+esc(name)+'</h4><p>ยังไม่มีผลจบในช่วงนี้</p>';
 return '<h4>'+esc(name)+'</h4><p class="muted">แกนซ้าย: ผลต่างคะแนน (น้ำเงินชนะ / แดงแพ้) · แกนขวา: คะแนนได้ (เขียว) / คะแนนเสีย (ส้ม)</p><div class="bc-scroll" data-history-chart="'+esc(key)+'">'+svg+'</div><button type="button" data-history-export="'+esc(key)+'">Export SVG</button>';
}
function historicalCsv(a,b,report){
 const safe=v=>{let t=String(v??'');if(/^[\s]*[=+@-]/.test(t)&&typeof v!=='number')t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
 const lines=[['Team','Scope','Cutoff','Date','Opponent','Points For','Points Against','Margin','Result','Own Rank','Opponent Rank','Rank Difference','Own Prematch Odds','Opponent Prematch Odds','Own Rank Checked At','Opponent Rank Checked At','Odds Checked At']];
 for(const [name,data] of [[a,report.a],[b,report.b]])for(const p of data.trend)lines.push([name,report.scope,report.cutoff,p.date,p.opponent,p.pf,p.pa,p.margin,p.margin>0?'Win':p.margin<0?'Lose':'Tie',p.ownRank,p.opponentRank,p.rankDifference,p.ownOdds,p.opponentOdds,p.ownRankCheckedAt,p.opponentRankCheckedAt,p.oddsCheckedAt]);
 return '\ufeff'+lines.map(r=>r.map(safe).join(',')).join('\r\n');
}
function saveHistoryFile(data,type,filename){
 const url=URL.createObjectURL(new Blob([data],{type})),a=document.createElement('a');a.href=url;a.download=filename;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function performanceChart(points,title,bar,line,max=null){
 const svg=performanceWindowSvg(points,title,bar,line,max);
 return svg?'<div class="bc-scroll">'+svg+'</div>':'<p>ยังไม่มีตัวอย่างที่วัดได้สำหรับ '+esc(title)+'</p>';
}
function showHistorical(team,opponent,scope,size,cutoff){
 const overlayLoad=ensureRankOverlay();if(overlayLoad.started)overlayLoad.promise.then(()=>{if(view==='historical')render();});
 const names=teamDirectory(rows),a=names.find(t=>t.id===team),b=names.find(t=>t.id===opponent);
 if(!a||!b||a.id===b.id){$('bc-data').textContent='เลือกทีม A และทีม B ที่แตกต่างกันก่อนดู Historical Dashboard';return;}
 const report=historicalComparison(rows,selected,a.id,b.id,scope,size,cutoff,Date.now(),rankOverlay);
 if(!report){$('bc-data').textContent='ขอบเขตหรือวันที่ไม่ถูกต้อง หรือแหล่งข้อมูลยังไม่ยืนยันเหย้า/เยือน';return;}
 const rankPanels=[[a.name,report.a],[b.name,report.b]].map(([name,d])=>'<h4>'+esc(name)+'</h4>'+[false,true].map(odds=>{const svg=rankTrendSvg(d.trend,name,odds);return svg?'<div class="bc-scroll">'+svg+'</div>':'<p>ยังไม่มีข้อมูล '+(odds?'ราคาก่อนแข่ง':'อันดับย้อนหลัง')+' ที่ยืนยันได้</p>';}).join('')+table(['Date','Opponent','Own Rank','Opponent Rank','Rank Diff','Own Odds','Opponent Odds'],d.trend.map(p=>'<tr>'+[p.date,p.opponent,p.ownRank,p.opponentRank,p.rankDifference,p.ownOdds,p.opponentOdds].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))).join('');
 const summary=[];
 for(const [label,data] of [[a.name,report.a],[b.name,report.b]])for(const n of HISTORY_WINDOWS){const v=data.windows[n];summary.push('<tr>'+[label,n,v.matches,v.wins,v.losses,v.draws,fmt(v.winPct),fmt(v.pointsFor),fmt(v.pointsAgainst),v.matches?fmt(v.pointsFor-v.pointsAgainst):'—'].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');}
 const periodRows=[];
 for(const [label,data] of [[a.name,report.a],[b.name,report.b]])for(const [period,p] of Object.entries(data.periods))periodRows.push('<tr>'+[label,period,p.observed+'/'+data.sample.matches,p.wins,p.losses,p.ties,fmt(p.winPct),fmt(p.pointsFor),fmt(p.pointsAgainst)].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
 $('bc-data').innerHTML='<h3>'+esc(a.name+' vs '+b.name)+'</h3><p>Scope '+esc(scope)+' · ก่อน '+esc(cutoff)+' เวลาไทย · ฤดูกาล '+esc($('bc-season').value||'ทั้งหมดที่โหลด')+' · '+(scope==='h2h'?'แมตช์ร่วมกัน มุมมองแต่ละทีม':'เปรียบเทียบแต่ละทีมในขอบเขตเดียวกัน')+'</p><h4>Form comparison — 5 / 10 / 15 / 20 / 25</h4>'+table(['Team','Window','Observed','W','L','D','Win %','PF avg','PA avg','Margin avg'],summary)+'<h4>Performance by window — Margin / Win %</h4><p>แกนซ้ายผลต่างคะแนนเฉลี่ย (น้ำเงินบวก / แดงลบ) · แกนขวา Win % (ส้ม) · ช่วงย้อนหลังซ้อนกัน ไม่ใช่กลุ่มตัวอย่างอิสระ</p>'+performanceChart(teamPerformanceWindows(report.a),a.name,'Margin avg','Win %',100)+performanceChart(teamPerformanceWindows(report.b),b.name,'Margin avg','Win %',100)+'<h4>Score & margin trends — '+size+' นัด</h4>'+historicalTrend(report.a.trend,a.name,'a')+historicalTrend(report.b.trend,b.name,'b')+'<h4>Historical ranking &amp; prematch odds</h4><p>อันดับก่อนแข่งเท่านั้น · น้ำเงินอันดับทีม / แดงอันดับคู่แข่ง · เขียวและส้มราคาก่อนแข่งแบบเส้นประ · ช่องว่างหมายถึงไม่มีหลักฐาน</p>'+rankPanels+'<button type="button" id="bc-history-csv">Export Match History CSV</button>'+'<h4>Quarter / Half / OT — '+size+' นัด</h4><p class="muted">เฉพาะคะแนนรายช่วงที่ยืนยันรูปแบบและรวมตรงกับผลจบ · OT นับเฉพาะแมตช์ที่มีช่วงต่อเวลาจริง · ไม่รวม OT ใน H2 · จำนวนตัวอย่างอาจน้อยกว่าประวัติผลจบ</p>'+table(['Team','Period','Observed / matches','W','L','Tie','Win %','PF avg','PA avg'],periodRows)+'<h4>Match History — '+esc(a.name)+'</h4>'+matchTable(report.a.sample.rows)+'<h4>Match History — '+esc(b.name)+'</h4>'+matchTable(report.b.sample.rows);
 const host=$('bc-data'),filename='basketball-'+selected.id+'-'+scope+'-'+cutoff;
 host.querySelectorAll('[data-history-export]').forEach(button=>button.onclick=()=>{const key=button.dataset.historyExport,name=key==='a'?a.name:b.name,svg=historicalChartSvg(report[key].trend,name);if(svg)saveHistoryFile(svg,'image/svg+xml;charset=utf-8',filename+'-'+key+'.svg');});
 $('bc-history-csv').onclick=()=>saveHistoryFile(historicalCsv(a.name,b.name,report),'text/csv;charset=utf-8',filename+'.csv');
 const fixtures=[...new Map([...report.a.sample.rows,...report.b.sample.rows].map(r=>[r.id,r])).values()];
 host.insertAdjacentHTML('beforeend','<h4>Opening / Closing observation archive</h4><p>ราคาแรกและราคาสุดท้ายที่พบก่อนเริ่มแข่ง จากเจ้ามือและแหล่งเดียวกัน · ไม่ใช่ราคาเปิด/ปิดอย่างเป็นทางการ · ข้อมูลไม่มีหลักฐานจะไม่ถูกนำมาใช้</p><div class="controls"><label>Match<select id="bc-price-match"></select></label><button id="bc-price-load" type="button">ตรวจคลังราคา</button></div><div id="bc-price-observations"></div>');
 const picker=$('bc-price-match'),target=$('bc-price-observations');
 options(picker,fixtures.map(r=>({id:r.id,name:r.date+' · '+r.a+' vs '+r.b})),'เลือกแมตช์');
 let priceRequest=0;
 $('bc-price-load').onclick=async()=>{
  const row=fixtures.find(r=>r.id===picker.value),req=++priceRequest;
  if(!row){target.textContent='เลือกแมตช์ก่อน';return;}
  target.textContent='กำลังอ่านคลังราคา…';
  let doc=null;try{doc=await get('odds-history/basketball/'+row.date+'.json.gz');}catch{}
  if(req!==priceRequest||!target.isConnected||picker.value!==row.id)return;
  const books=basketballPrematchHistory(row,doc);
  if(!books.length){target.textContent='ยังไม่พบคู่ราคา A/B ก่อนแข่งขันที่มีหลักฐานเพียงพอ';return;}
  const heads=['Bookmaker','Provider','Observations','First observed','First A','First B','Last observed','Last A','Last B','Change A','Change B','Rejected groups'];
  target.innerHTML=table(heads,books.map(g=>'<tr>'+[g.bookmaker,g.provider,g.points.length,g.first.checkedAt,g.first.a,g.first.b,g.last.checkedAt,g.last.a,g.last.b,g.points.length>1?fmt(g.last.a-g.first.a):null,g.points.length>1?fmt(g.last.b-g.first.b):null,g.conflictOrIncomplete].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
  target.insertAdjacentHTML('beforeend','<h4>Odds movement — observed prematch A/B</h4><div class="controls"><label>Bookmaker / Provider<select id="bc-move-book"></select></label><label>ก่อนเริ่มแข่งขัน<select id="bc-move-window"><option value="all">ทั้งหมด</option><option value="72">72 ชั่วโมง</option><option value="48">48 ชั่วโมง</option><option value="24">24 ชั่วโมง</option><option value="12">12 ชั่วโมง</option><option value="6">6 ชั่วโมง</option></select></label><label>หน้า / 30 จุด<select id="bc-move-page"></select></label><button id="bc-move-export" type="button">Export CSV</button><button id="bc-move-svg" type="button">Export SVG</button></div><div id="bc-move-chart"></div><div id="bc-move-data"></div>');
  const book=$('bc-move-book'),windowEl=$('bc-move-window'),pageEl=$('bc-move-page');
  options(book,books.map((g,i)=>({id:String(i),name:g.bookmaker+' · '+g.provider+' · '+g.source})));
  function draw(reset=false){
   const g=books[Number(book.value)];if(!g)return;
   const pts=basketballOddsWindow(g,row.start,windowEl.value),pages=Math.max(1,Math.ceil(pts.length/30));
   options(pageEl,Array.from({length:pages},(_,i)=>({id:String(i),name:String(i+1)+' / '+pages})));
   if(reset)pageEl.value='0';
   const page=Math.min(pages-1,Number(pageEl.value)||0),visible=pts.slice(page*30,page*30+30),svg=basketballOddsMovementSvg(visible,row.a+' vs '+row.b+' · '+g.bookmaker);
   $('bc-move-chart').innerHTML=svg?'<div class="bc-scroll">'+svg+'</div><p>จุด '+(page*30+1)+'–'+(page*30+visible.length)+' จาก '+pts.length+' จุด · แกน X เรียงตามเวลาบันทึก ระยะห่างเท่ากัน ไม่ใช่สเกลเวลาจริง · ไม่ยืนยันราคาระหว่างจุด</p>':'<p>ไม่มีคู่ราคาที่ผ่านการตรวจสอบในช่วงที่เลือก</p>';
   const first=pts[0];
   $('bc-move-data').innerHTML=table(['Checked at UTC','Price A','Price B','Change A from first','Change B from first'],visible.map(p=>'<tr>'+[p.checkedAt,p.a,p.b,fmt(p.a-first.a),fmt(p.b-first.b)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-move-export').disabled=!pts.length;$('bc-move-svg').disabled=!svg;
   $('bc-move-export').onclick=()=>saveHistoryFile(basketballOddsMovementCsv(row,g,pts),'text/csv;charset=utf-8',filename+'-odds-movement.csv');
   $('bc-move-svg').onclick=()=>{if(svg)saveHistoryFile(svg,'image/svg+xml;charset=utf-8',filename+'-odds-movement-'+(page+1)+'.svg');};
  }
  book.onchange=windowEl.onchange=()=>draw(true);pageEl.onchange=()=>draw();draw(true);
 };
 picker.onchange=()=>{priceRequest++;target.textContent='';};
}
function showCoverage(){
 const report=readiness,c=report?.coverage;
 if(!c||c.basis!=='retained_observations_with_explicit_unsupported_scope'){$('bc-data').textContent='ยังไม่มีรายงาน Coverage V12 ที่ผ่านการวัดจากคลังจริง กรุณาตรวจรอบอัปเดตล่าสุด';return;}
 const age=Date.now()-Date.parse(report.checkedAt),fresh=Number.isFinite(age)&&age>=0&&age<=2*3600000;
 const pct=v=>Number.isFinite(v)?fmt(v)+'%':'—';
 const labels={period:'Quarter / Half / OT',boxscore:'Team Box Score',players:'Player Stats',lineups:'Starting Five / Bench',shooting:'Shooting Stats',events:'Play-by-Play'};
 const rows=Object.entries(labels).map(([k,label])=>{const g=c.groups?.[k];return '<tr>'+[label,g?.observedCompleted,g?.eligible,g?.available,g?.missing,g?.unsupportedCompleted,g?.unmeasuredCompleted,pct(g?.pct),pct(g?.observedLowerBoundPct),g?.additionalTo90,g?.status].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';});
 const providers=Object.entries(c.byProvider||{}).map(([k,p])=>'<tr>'+[k,p.leagues,p.observedLeagues,p.matches,p.completed,p.upcoming].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 const arch=Object.entries(c.archive||{}).map(([k,p])=>'<tr>'+[k,p.available,p.eligible,p.missing,pct(p.pct)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 $('bc-data').innerHTML='<h3>Priority A — Coverage Verification</h3><p>ช่วง '+esc(report.from)+' – '+esc(report.to)+' · วัดเมื่อ '+esc(report.checkedAt)+' · '+(fresh?'รายงานไม่เกิน 2 ชั่วโมง':'รายงานเก่า: ห้ามใช้ยืนยันสถานะปัจจุบัน')+'</p><p><b>เป้าหมายทั่วโลก 90%: ยังยืนยันไม่ได้</b> · ไม่มีบัญชีรายการแข่งขันอิสระสำหรับตัวหารทั้งหมด</p><p>เชื่อมรหัส '+esc(c.mapping?.available)+' / '+esc(c.mapping?.eligible)+' ลีก ('+esc(pct(c.mapping?.pct))+') · พบการแข่งขัน '+esc(c.observedLeagueShare?.available)+' ลีก · ต้องเชื่อมรหัสเพิ่ม '+esc(c.mapping?.additionalTo90)+' ลีกเพื่อถึง 90% ของรายการลีก (ไม่ใช่ Coverage แมตช์)</p><h4>Provider inventory</h4>'+table(['Provider','Mapped / total','Observed leagues','Matches','Completed','Upcoming'],providers)+'<h4>Archive dates</h4>'+table(['Archive','Valid days','Expected days','Missing / invalid','File availability'],arch)+'<h4>Verified detail groups</h4>'+table(['Group','Observed finals','Eligible','Verified','Missing','Unsupported','Unmeasured','Eligible coverage','Verified / all observed finals','To 90% eligible','Status'],rows)+'<p class="muted">Unsupported และ Unmeasured ไม่ถูกซ่อนในตัวหารรวมที่สังเกตได้ · To 90% ใช้เฉพาะขอบเขตที่รองรับ · ตัวเลขทั้งหมดไม่ใช่ Coverage ทั่วโลก</p>';
 $('bc-data').insertAdjacentHTML('beforeend','<h4>Coverage by country / region / gender / provider</h4><div class="controls"><label>Group <select id="bc-cov-group"><option value="country">Country</option><option value="region">Region</option><option value="gender">Gender</option><option value="provider">Provider</option></select></label><label>Metric <select id="bc-cov-metric">'+Object.entries(labels).map(([k,v])=>'<option value="'+esc(k)+'">'+esc(v)+'</option>').join('')+'</select></label><button type="button" id="bc-cov-export">Export group CSV</button></div><div id="bc-cov-groups"></div><div id="bc-cov-health"></div>');
 const group=$('bc-cov-group'),metric=$('bc-cov-metric');
 const heads=['Group','Leagues','Mapped','Mapping %','Observed leagues','Eligible','Available','Missing','Coverage %','To 90%','Unmeasured leagues'];
 const values=g=>[g.key,g.total,g.mapped,fmt(g.mappingPct),g.observed,g.eligible,g.available,g.missing,g.coveragePct===null?'—':fmt(g.coveragePct),g.to90,g.unmeasuredLeagues];
 function draw(){
  const data=leagueCoverageGroups(leagues,report.leagues,group.value,metric.value);
  $('bc-cov-groups').innerHTML=table(heads,data.map(g=>'<tr>'+values(g).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<p>Coverage ใช้เฉพาะเซลล์ที่วัดได้ · ไม่มีตัวอย่างแสดง — · Observed leagues ไม่ใช่จำนวนลีกทั้งหมดที่มีการแข่งขัน</p>';
  $('bc-cov-export').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['Report checked at','Metric',...heads],...data.map(g=>[report.checkedAt,metric.value,...values(g)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-coverage-'+group.value+'-'+metric.value+'.csv');};
 }
 group.onchange=metric.onchange=draw;draw();
 const healthTarget=$('bc-cov-health');
 get('basketball-api/hourly-health.json').then(h=>{
  if(!healthTarget.isConnected||view!=='coverage')return;
  if(h?.sport!=='basketball'||h.basis!=='hourly_retained_evidence_not_live_source_validation'||!Number.isFinite(Date.parse(h.checkedAt))||Date.parse(h.checkedAt)>Date.now()||!Array.isArray(h.warnings))throw Error('invalid health');
  const row=(label,v)=>'<tr>'+[label,v?.state,v?.at,v?.ageMinutes].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>';
  healthTarget.innerHTML='<h4>Hourly health — saved evidence</h4><p>ตรวจเมื่อ '+esc(h.checkedAt)+' · '+(Date.now()-Date.parse(h.checkedAt)>3600000?'รายงานเก่า':'รายงานไม่เกิน 1 ชั่วโมง')+'</p>'+table(['Scope','State at check','Timestamp','Age minutes'],[row('Attempt',h.attempt),row('Snapshot',h.snapshot),row('Public readback',h.publication),row('Integrity',h.integrity)])+'<p>Warnings at check: '+esc(h.warnings.join(', ')||'None')+'</p>';
  if(Array.isArray(h.windows)){
   healthTarget.insertAdjacentHTML('beforeend','<h4>Daily board freshness — yesterday / today / next 2 days</h4><p>สถานะ ณ เวลาตรวจ ไม่ใช่การรับรองว่าต้นทางมีข้อมูลครบ</p>'+table(['Date','State','Checked at','Age min','Matches','Connection'],h.windows.map(v=>'<tr>'+[v.date,v.state,v.at,v.ageMinutes,v.matches,v.connectionStatus].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>')));
  }
  const data=hourlyLeagueRows(h,leagues);
  if(!data){healthTarget.insertAdjacentHTML('beforeend','<p>ยังไม่มีรายงานตรวจสอบรายลีก V8.29 ที่ตรงกับ League Master</p>');return;}
  healthTarget.insertAdjacentHTML('beforeend','<h4>Hourly league column health</h4><p>ตรวจเมื่อ '+esc(data.checkedAt)+' · '+(data.fresh?'รายงานไม่เกิน 1 ชั่วโมง':'รายงานเก่าหรือยังไม่วัด — ไม่ใช้ยืนยันสถานะปัจจุบัน')+' · เป้าหมายรายคอลัมน์ 90–100% · ไม่ใช่ Coverage แมตช์ทั้งลีก</p><div class="controls"><label>Date<select id="bc-health-date"></select></label><label>Status<select id="bc-health-state"><option value="">ทั้งหมด</option><option value="below_target">ต่ำกว่าเป้าหมาย</option><option value="partial_scope">วัดบางคอลัมน์</option><option value="target_met">ผ่านคอลัมน์ที่วัด</option><option value="unmapped">ยังไม่เชื่อม</option><option value="unmeasured">ยังไม่วัด</option><option value="no_sample">ไม่มีตัวอย่าง</option></select></label><button id="bc-health-export" type="button">Export CSV</button></div><div id="bc-health-rows"></div>');
  const day=$('bc-health-date'),state=$('bc-health-state');
  options(day,data.days);
  const headers=['League ID','League','Country','Gender','Provider','State at check','Observed matches','Measured columns','Unmeasured columns','Below target','Cells to target','Fresh odds A %','Fresh odds B %'];
  const values=r=>[r.id,r.name,r.country,r.gender,r.provider,r.status,r.observedMatches,r.measuredFields,r.unmeasuredFields,r.belowTargetFields,r.cellsToTarget,...['ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.'].map(k=>r.oddsFreshness.find(f=>f.name===k)?.pct)];
  function drawHealth(){
   const rows=data.rows.filter(r=>r.date===day.value&&(!state.value||r.status===state.value)).sort((a,b)=>(b.cellsToTarget??-1)-(a.cellsToTarget??-1)||a.id.localeCompare(b.id));
   $('bc-health-rows').innerHTML='<p>พบ '+rows.length+' ลีก</p>'+table(headers,rows.map(r=>'<tr>'+values(r).map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'));
   $('bc-health-export').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['Date','Audit checked at',...headers],...rows.map(r=>[r.date,data.checkedAt,...values(r)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-hourly-leagues-'+day.value+'.csv');};
  }
  day.onchange=state.onchange=drawHealth;drawHealth();
 }).catch(()=>{if(healthTarget.isConnected)healthTarget.textContent='ยังไม่มีรายงาน Hourly Health ที่ตรวจสอบได้';});

}
function showFixtureRecovery(){
 const f=readiness?.fixtureRecovery;
 if(!f||f.schema!==1||f.basis!=='retained_archive_and_allowlisted_collector_diagnostics'){$('bc-data').textContent='ยังไม่มีรายงาน Fixture Recovery V14 จากรอบอัปเดตล่าสุด';return;}
 const names=new Map(leagues.map(l=>[l.id,l.name])),fresh=Date.now()-Date.parse(f.checkedAt)<=7200000&&Date.now()>=Date.parse(f.checkedAt);
 const c=f.collector,archiveRows=Object.entries(f.archive||{}).map(([key,v])=>'<tr>'+[key,v.lastStoredDate,v.storedDates?.length,v.expectedDates?.length,v.missingDates?.join(', ')].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
 const holdRows=(f.activeDateHolds||[]).map(v=>'<tr>'+[v.date,v.issue,v.checkedAt,v.reviewAfter].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
 const list=(ids)=>table(['League ID','League'],(ids||[]).map(id=>'<tr><td>'+esc(id)+'</td><td>'+esc(names.get(id))+'</td></tr>'));
 const futureRows=(f.future||[]).map(v=>'<tr>'+[v.id,names.get(v.id),v.provider,v.upcoming,v.route].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
 $('bc-data').innerHTML='<h3>International Fixture Recovery</h3><p>ตรวจเมื่อ '+esc(f.checkedAt)+' · '+(fresh?'รายงานล่าสุดไม่เกิน 2 ชั่วโมง':'รายงานเก่า — ไม่ใช้ยืนยันสถานะปัจจุบัน')+'</p><h4>API-Basketball collector</h4>'+ (c?table(['Attempt','Status','Reason','Issue','Target date','Requests','Reported remaining'],['<tr>'+[c.attemptedAt,c.status,c.reason,c.issue,c.targetDate,c.requests,c.remaining].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>']):'<p>ยังไม่พบรายงานการเรียกที่ได้รับอนุมัติ</p>')+'<h4>Active date cooldowns at report time</h4>'+ (holdRows.length?table(['Date','Issue','Checked','Review after'],holdRows):'<p>ไม่พบการพักรายวันที่ยังอยู่ในช่วงเวลารายงาน ไม่ได้ยืนยันว่าต้นทางพร้อมใช้งาน</p>')+'<h4>วันนี้ถึงล่วงหน้า 7 วัน</h4>'+table(['Archive','Last stored date','Files present','Expected days','Missing dates'],archiveRows)+'<p class="muted">การมีไฟล์ไม่ใช่หลักฐานว่าไฟล์สดหรือมีการแข่งขันครบ · ไม่ฝืนข้ามข้อจำกัดต้นทางและไม่เรียก API เพิ่มจากรายงาน</p><h4>รายการรอตรวจสอบรหัส ('+f.unmapped.length+')</h4>'+list(f.unmapped)+'<h4>เชื่อมรหัสแล้วแต่ยังไม่พบแมตช์ที่ยืนยันได้ ('+f.noMatches.length+')</h4>'+list(f.noMatches)+'<h4>Upcoming by league</h4>'+table(['League ID','League','Provider','Upcoming observed','Recovery route'],futureRows)+'<p class="muted">จำนวนล่วงหน้าเป็นข้อมูลจากคลังในขอบเขตรายงาน ไม่ใช่จำนวนการแข่งขันทั้งหมดของลีก · 0 ไม่ยืนยันว่าไม่มีการแข่งขัน</p>';
 $('bc-data').insertAdjacentHTML('beforeend','<h4>Unmapped leagues — candidate evidence</h4><div id="bc-mapping-queue">กำลังอ่านหลักฐานแหล่งข้อมูล…</div>');
 const target=$('bc-mapping-queue');
 Promise.all([get('basketball-api/multisource-recovery.json').catch(()=>null),get('basketball-api/league-mapping-evidence-v85.json').catch(()=>null)]).then(([native,catalogue])=>{
  if(!target.isConnected||view!=='fixturesrecovery')return;
  const queue=mappingReviewQueue(leagues,native,catalogue);
  if(!queue){target.textContent='ไม่พบ League Master ที่ตรวจสอบได้';return;}
  const heads=['Priority','League ID','League','Country','Gender','Review status','API candidate IDs','Scores24 explicit','Scores24 gender unknown','Evidence / reason'];
  const scope=v=>v.binding.leagueName+' ['+v.binding.leagueSlug+'] · '+v.observedMatches+' matches'+(v.alreadyBound?' · bound':'')+(v.scopeConflict?' · conflict':'');
  const vals=r=>[r.priority,r.id,r.name,r.country,r.gender,r.state,r.candidateIds.join(', '),r.explicit.map(scope).join(' / '),r.unknown.map(scope).join(' / '),r.reason];
  target.innerHTML='<p>รายการรอตรวจสอบ '+queue.rows.length+' ลีก · Scores24: '+esc(queue.nativeCheckedAt)+' · API catalogue: '+esc(queue.catalogueCheckedAt)+(queue.catalogueStale?' (เก่ากว่า 7 วัน)':'')+' · ไม่มีการอนุมัติรหัสอัตโนมัติ · ห้ามใช้ลีกชื่อคล้ายหรือเพศไม่ยืนยันแทนข้อมูลจริง</p>'+table(heads,queue.rows.map(r=>'<tr>'+vals(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<button id="bc-mapping-queue-csv" type="button">Export mapping review CSV</button>';
  $('bc-mapping-queue-csv').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[heads,...queue.rows.map(vals)].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-mapping-review.csv');};
 }).catch(()=>{if(target.isConnected)target.textContent='อ่านหลักฐานรอตรวจสอบไม่สำเร็จ';});

}
async function showNativeColumnRecovery(target,request){
 let r;try{r=await get('basketball-api/native-column-recovery.json')}catch{}
 if(request!==boxRequest||view!=='recovery'||!target.isConnected)return;
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 if(r?.schema!==1||r.sport!=='basketball'||r.basis!=='native_retained_column_recovery'||r.dryRun!==false||r.requests!==0||!Number.isFinite(Date.parse(r.checkedAt))||Date.parse(r.checkedAt)>Date.now()||!Array.isArray(r.dates)||r.dates.length!==4||new Set(r.dates.map(d=>d.date)).size!==4||!r.dates.every(d=>dateOk(d.date)&&['ok','missing_board','review_required'].includes(d.status)&&(d.status!=='ok'||count(d.changedFixtures)&&d.recoveredFields&&Object.entries(d.recoveredFields).every(([k,v])=>['country','halfScores'].includes(k)&&count(v)&&v<=d.changedFixtures)&&typeof d.saved==='boolean'))){
  target.textContent='ยังไม่มีรายงาน V26 จากการรันจริง';return;
 }
 const labels={ok:'ตรวจแล้ว',missing_board:'ไม่พบไฟล์',review_required:'ต้องตรวจสอบ'};
 const body=r.dates.map(d=>'<tr>'+[d.date,labels[d.status],d.changedFixtures,d.status==='ok'?d.recoveredFields.country??0:null,d.status==='ok'?d.recoveredFields.halfScores??0:null,d.saved===true?'Verified':d.saved===false?'No change':'Unverified'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 target.innerHTML='<h4>Native Missing Column Recovery — V26</h4><p>ตรวจเมื่อ '+esc(r.checkedAt)+' · '+(Date.now()-Date.parse(r.checkedAt)>7200000?'รายงานเก่า':'รายงานไม่เกิน 2 ชั่วโมง')+' · ไม่เรียก API · เติมเฉพาะประเทศของลีกและคะแนนครึ่งที่มีหลักฐานเดิม ไม่เปลี่ยนราคา อันดับ หรือผลจบ</p>'+table(['Date','Status','Changed fixtures','Country','Half scores','Saved/readback'],body)+'<p>ระบบราคาใช้คิวเดิม สลับความเร่งด่วนของแมตช์ก่อนเริ่มกับลำดับเวลาที่ตรวจล่าสุด โดยไม่เพิ่มคำขอ</p>';
}
async function showSummaryQueue(target,request){
 let q;try{q=await get('basketball-api/summary-recovery-queue.json')}catch{}
 if(request!==boxRequest||view!=='recovery'||!target.isConnected)return;
 const nonnegative=v=>Number.isSafeInteger(v)&&v>=0;
 if(q?.schema!==1||q.sport!=='basketball'||q.basis!=='eligible_retained_espn_summary_jobs_after_cooldown'||q.historyDays!==31||q.recentDays!==8||q.maxSummaryAttempts!==1||!Number.isFinite(Date.parse(q.checkedAt))||Date.parse(q.checkedAt)>Date.now()||!nonnegative(q.eligibleJobs)||!Array.isArray(q.groups)||!q.groups.every(g=>['historical','recent'].includes(g.window)&&FEEDS.has(g.feed)&&nonnegative(g.new)&&nonnegative(g.repair))||q.groups.reduce((n,g)=>n+g.new+g.repair,0)!==q.eligibleJobs){
  target.textContent='ยังไม่มีรายงานคิว V25 ที่ตรวจสอบได้';return;
 }
 const labels={historical:'ย้อนหลัง 8–30 วัน',recent:'วันนี้ถึงย้อนหลัง 7 วัน'};
 const groupRows=q.groups.map(g=>'<tr>'+[labels[g.window],g.feed,g.new,g.repair,g.new+g.repair].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 target.innerHTML='<h4>Historical Box Score Recovery — 31 days</h4><p>ตรวจเมื่อ '+esc(q.checkedAt)+' · '+(Date.now()-Date.parse(q.checkedAt)>7200000?'รายงานเก่า':'รายงานไม่เกิน 2 ชั่วโมง')+' · งานที่ผ่านเงื่อนไขและพ้นช่วงพัก '+q.eligibleJobs+' รายการ · รอบนี้เน้น '+esc(labels[q.preferredWindow])+'</p>'+table(['Window','ESPN feed','New','Repair','Eligible jobs'],groupRows)+'<p>ผลรอบล่าสุด '+esc(q.outcome)+' · Summary attempts '+esc(q.summaryAttempts)+' / 1 · Accepted '+esc(q.accepted)+' · เขียนไฟล์ '+esc(q.written===true?'Yes':q.written===false?'No':'—')+'</p><p class="muted">เป็นคิวก่อนเริ่มงาน ไม่ใช่จำนวนแมตช์ขาดทั้งหมด · คำขอ Summary อาจใช้ cache เดิม · รอบ 04:00/16:00 เวลาไทยเน้นประวัติ โดยไม่เพิ่มเพดานเดิม</p>';
}
function showRecovery(){
 const measured=readinessById.get(selected?.id),detail=measured?.detailCoverage;
 if(!detail){$('bc-data').textContent='ยังไม่มีรายงาน Recovery V11 ที่วัดจากคลังจริง';return;}
 const labels={period:'Quarter / Half / OT',boxscore:'Team Box Score',players:'Player Stats',lineups:'Starting Five / Bench',shooting:'Shooting Stats',events:'Play-by-Play'};
 const rows=Object.entries(labels).map(([k,label])=>{const c=detail[k],valid=c&&Number.isSafeInteger(c.eligible)&&Number.isSafeInteger(c.available)&&c.available>=0&&c.eligible>=c.available&&c.missing===c.eligible-c.available&&c.additionalTo90===Math.max(0,Math.ceil(.9*c.eligible)-c.available);const v=valid?[c.eligible,c.available,c.missing,c.eligible?fmt(c.pct)+'%':'—',c.eligible?c.additionalTo90:'—',c.eligible?(c.pct>=90?'ผ่านเป้าหมาย':'ต่ำกว่าเป้าหมาย'):'ไม่มีตัวอย่าง']:['—','—','—','—','—',c===null?'ยังไม่รองรับ':'ยังไม่ได้วัด'];return '<tr>'+[label,...v].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>';});
 const routes={review_source_mapping:'ตรวจสอบรหัสลีกจากต้นทาง',restore_or_verify_archive:'ตรวจสอบหรือกู้คืนคลังข้อมูล',verify_source_schedule_or_offseason:'ตรวจตารางแข่งขันหรือช่วงปิดฤดูกาล',existing_summary_and_daily_recovery:'ใช้คิว Summary และ Daily Recovery เดิม',existing_approved_source_only_recovery:'ใช้เฉพาะระบบ source-only ที่ได้รับอนุมัติเดิม',existing_daily_and_standings_recovery:'ใช้คิว Daily และ Standings เดิม'};
 $('bc-data').innerHTML='<h3>Automatic Data Recovery</h3><p>รายงานช่วง '+esc(readiness.from)+' – '+esc(readiness.to)+' · ตรวจเมื่อ '+esc(readiness.checkedAt)+'</p><p>เส้นทางกู้คืน: '+esc(routes[measured.recoveryRoute]??'ยังไม่ระบุ')+'</p><p class="muted">วัดจากแมตช์ผลจบในคลัง ไม่ใช่จำนวนแมตช์ทั้งหมดของลีก · ช่องยังไม่รองรับไม่ถูกนับเป็น 0% หรือ 100% · จำนวนที่ต้องเติมถึง 90% เป็นเป้าหมายเชิงคำนวณ ไม่รับประกันแหล่งข้อมูล</p>'+table(['Group','Eligible','Available','Missing','Coverage','To 90%','Status'],rows)+'<p>การจัดคิว ESPN ใช้เพดานเดิมหนึ่ง Summary ต่อรอบ โดยหมุนเวียนงานใหม่กับงานเติมข้อมูล · รายงานนี้ไม่เรียก API เพิ่ม</p><div id="bc-summary-queue">กำลังอ่านรายงานคิว V25…</div>';
 showSummaryQueue($('bc-summary-queue'),boxRequest);
 $('bc-data').insertAdjacentHTML('beforeend','<div id="bc-native-recovery">กำลังอ่านรายงาน V26…</div>');showNativeColumnRecovery($('bc-native-recovery'),boxRequest);
}
async function showSeasonInventory(host,league,request){
 let report=null;try{report=await get('basketball-api/historical-coverage.json');}catch{}
 if(request!==boxRequest||selected!==league||view!=='historyavailability'||!host.isConnected)return;
 const d=leagueSeasonInventory(report,league);
 if(!d){host.textContent='ยังไม่มีรายงานฤดูกาลที่ตรงกับลีกนี้หรือรายงานยังไม่ผ่านการตรวจสอบ';return;}
 const headers=['Season','First observed','Last observed','Match days','Teams observed','Finals','A wins','B wins','Ties','Home/Away verified','Home wins','Away wins','Avg total points','Period %','Rank A %','Rank B %','Comparable rank %','Prematch odds %'];
 const values=v=>[v.season,v.firstObserved,v.lastObserved,v.observedMatchDays,v.observedTeams,v.verifiedFinals,v.score.sideAWins,v.score.sideBWins,v.score.ties,v.score.homeAwayObserved,v.score.homeWins,v.score.awayWins,Math.round(v.score.averageTotalPoints*100)/100,...['period','rankA','rankB','comparable','odds'].map(k=>v.metrics[k].pct)];
 host.innerHTML='<h4>Historical season inventory — '+esc(league.name)+'</h4><p>ตรวจเมื่อ '+esc(d.checkedAt)+' · ช่วงย้อนหลัง 365 วัน · ไฟล์ที่ตรวจได้ '+esc(d.window?.validArchiveDays)+' วัน · ไม่ใช่ประวัติครบทุกฤดูกาลหรือจำนวนแมตช์ทั้งหมด · unknown = ต้นทางไม่ระบุฤดูกาล</p>'+table(headers,d.seasons.map(v=>'<tr>'+values(v).map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'))+'<button id="bc-season-inventory-export" type="button">Export season inventory CSV</button>';
 const leagueReport=report.leagues.find(l=>l.id===league.id);
 const lifeRows=(Array.isArray(leagueReport?.windows)?leagueReport.windows:[]).filter(w=>historicalResultLifecycle(w)).map(w=>{const v=historicalResultLifecycle(w);return '<tr>'+[w.days,w.validArchiveDays,v.observedRows,v.verified_final,v.invalid_final,v.unresolved_past,v.deferred_or_cancelled,v.other_review,v.duplicateAssignmentsExcluded,v.resultCoveragePct,v.resultRowsTo90].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>';});
 host.insertAdjacentHTML('beforeend','<h4>Historical result recovery — retained fixtures</h4><p>ผลจบที่ยืนยันได้เทียบกับผลจบผิดปกติและแมตช์ในอดีตที่ยังไม่ยืนยัน · ไม่รวมเลื่อน/ยกเลิกในตัวหาร · ไม่ใช่ความครบถ้วนของตารางแข่งทั้งลีก</p>'+table(['Days','Archive days','Observed rows','Verified finals','Invalid finals','Unresolved past','Deferred/cancelled','Other review','Duplicate exclusions','Result %','To 90%'],lifeRows));
 const profiles=teamProfileInventory(report,league);
 if(profiles){
  const heads=['Season','Team ID','Team','Identity review','Observed fixtures','Verified finals','Home','Away','Opponents','Ranked finals','Period finals','Last observed'];
  const values=t=>[t.season,t.id,t.name,t.identityReview?'Review':'OK',t.observedFixtures,t.verifiedFinals,t.homeFinals,t.awayFinals,t.observedOpponents,t.rankedFinals,t.periodFinals,t.latest];
  host.insertAdjacentHTML('beforeend','<h4>Team profile &amp; form coverage</h4><p>ทีม-ฤดูกาล '+profiles.teamSeasonPairs+' · Team ID '+profiles.uniqueTeamIds+' · มีผลจบอย่างน้อย 1 นัด '+profiles.history.available+'/'+profiles.history.eligible+' · ชื่อต้องตรวจสอบ '+profiles.identityReview+' · ตัวหารมาจากแมตช์ที่พบในคลัง ไม่ใช่ทะเบียนทีมทั้งหมด</p>'+table(['Window','Overall teams','Overall %','To 90%','Home teams','Home %','Away teams','Away %'],profiles.windows.map(w=>'<tr>'+[w.size,w.available,w.pct,w.to90,w.home?.available,w.home?.pct,w.away?.available,w.away?.pct].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<div class="controls"><label>Season<select id="bc-team-inv-season"></select></label><label>Minimum finals<select id="bc-team-inv-min"><option value="0">ทั้งหมด</option><option value="5">ขาด 5 นัด</option><option value="10">ขาด 10 นัด</option><option value="15">ขาด 15 นัด</option><option value="20">ขาด 20 นัด</option><option value="25">ขาด 25 นัด</option></select></label><button id="bc-team-inv-export" type="button">Export team coverage CSV</button></div><div id="bc-team-inv-rows"></div>');
  const seasonEl=$('bc-team-inv-season'),minEl=$('bc-team-inv-min');
  options(seasonEl,[...new Set(profiles.entries.map(t=>t.season))].sort(),'ทุกฤดูกาล');
  const draw=()=>{
   const filtered=profiles.entries.filter(t=>(!seasonEl.value||t.season===seasonEl.value)&&(!Number(minEl.value)||t.identityReview||t.verifiedFinals<Number(minEl.value))).sort((a,b)=>Number(b.identityReview)-Number(a.identityReview)||a.verifiedFinals-b.verifiedFinals||a.name.localeCompare(b.name));
   $('bc-team-inv-rows').innerHTML='<p>'+filtered.length+' รายการ · แสดงสูงสุด 200 · CSV ครบตามตัวกรอง</p>'+table(heads,filtered.slice(0,200).map(t=>'<tr>'+values(t).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-team-inv-export').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['League ID','Provider','Checked at',...heads],...filtered.map(t=>[league.id,sourceScope(league).provider,profiles.checkedAt,...values(t)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-team-coverage-'+league.id+'-'+profiles.today+'.csv');};
  };
  seasonEl.onchange=minEl.onchange=draw;draw();
 }
 $('bc-season-inventory-export').disabled=!d.seasons.length;
 $('bc-season-inventory-export').onclick=()=>{
  const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
  const csv=[['League ID','Country','Gender','Checked at',...headers],...d.seasons.map(v=>[league.id,league.country,league.gender,d.checkedAt,...values(v)])].map(r=>r.map(safe).join(',')).join('\r\n');
  saveHistoryFile('\ufeff'+csv,'text/csv;charset=utf-8','basketball-season-inventory-'+league.id+'-'+d.today+'.csv');
 };
}
function showHistoryAvailability(){
 const team=$('bc-team').value,opp=$('bc-opponent').value,cutoff=$('bc-cutoff').value,manifest=selected?.binding?.provider==='API-Basketball'?readiness?.archiveDates?.api:Object.keys(index?.sports?.basketball?.dates||{});
 const dates=Array.isArray(manifest)?[...new Set(manifest.filter(dateOk))].sort():[];
 const summary=sampleReadiness(rows,team,opp,cutoff);
 $('bc-data').innerHTML='<h3>Historical Archive Availability</h3><p>วันที่แรก / ล่าสุดที่พบไฟล์: '+esc(dates[0])+' – '+esc(dates.at(-1))+' · '+dates.length+' ไฟล์ตามรายการที่มี · โหลดสำเร็จ '+loaded+' วัน · ขาด/อ่านไม่ได้ '+failed+' วัน</p><p class="muted">จำนวนไฟล์ไม่ใช่ความครบถ้วนของแมตช์ทั้งลีก · เลือกทีม A และทีม B เพื่อวัด H2H · เฉพาะแมตช์ผลจบก่อนวันที่อ้างอิง</p>'+(summary?table(['Scope','Available finals','5','10','15','20','25'],summary.map(v=>'<tr><td>'+esc(v.scope)+'</td><td>'+esc(v.available)+'</td>'+(v.windows.length?v.windows.map(w=>'<td>'+w.available+'/'+w.target+(w.missing?' (ขาด '+w.missing+')':'')+'</td>').join(''):'<td colspan="5">ยังไม่รองรับหรือยังไม่ได้เลือกคู่แข่ง</td>')+'</tr>')):'<p>เลือกทีม A เพื่อดูจำนวนตัวอย่างย้อนหลัง</p>');
 $('bc-data').insertAdjacentHTML('beforeend','<div id="bc-season-inventory">กำลังอ่านรายงานฤดูกาล…</div>');
 showSeasonInventory($('bc-season-inventory'),selected,boxRequest);
}
async function showUpcomingCoverage(){
 const request=++boxRequest;
 $('bc-data').textContent='กำลังอ่านรายงานตารางล่วงหน้าจากคลัง…';
 let r;try{r=await get('basketball-api/upcoming-coverage.json')}catch{}
 if(request!==boxRequest||view!=='upcomingcoverage')return;
 if(r?.schema!==1||r.sport!=='basketball'||r.basis!=='retained_native_upcoming_observations_not_fixture_inventory'||!dateOk(r.today)||!Number.isFinite(Date.parse(r.checkedAt))||Date.parse(r.checkedAt)>Date.now()||!Array.isArray(r.days)||r.days.length!==30||r.days.some((d,i)=>d!==shift(r.today,i))||!Array.isArray(r.leagues)||r.leagues.length!==leagues.length||new Set(r.leagues.map(l=>l?.id)).size!==leagues.length||!leagues.every(l=>r.leagues.some(x=>x.id===l.id&&JSON.stringify(x.binding??null)===JSON.stringify(sourceScope(l)??null)))||!['canonical','api'].every(k=>Array.isArray(r.sourceDays?.[k])&&r.sourceDays[k].length===30&&r.sourceDays[k].every((v,i)=>v.date===r.days[i]&&['valid_board','missing_file','unreadable_or_invalid'].includes(v.status)))){
  $('bc-data').textContent='ยังไม่มีรายงาน V19 ที่ตรงกับ League Master ปัจจุบัน';return;
 }
 const stale=r.today!==today()||Date.now()-Date.parse(r.checkedAt)>2*3600000;
 $('bc-data').innerHTML='<h3>Upcoming Fixture Coverage — Priority A</h3><p>เวลาไทย · ตรวจเมื่อ '+esc(r.checkedAt)+' · '+(stale?'รายงานเก่า ไม่ใช่ตารางสด':'รายงานไม่เกิน 2 ชั่วโมง')+'</p><p class="muted">นับเฉพาะแมตช์ Scheduled ที่เวลาเริ่มอยู่หลังเวลาตรวจรายงาน · ไม่รับประกันความครบถ้วนของต้นทาง และไม่รวมรหัสข้าม Provider เป็นแมตช์เดียว</p><div class="controls"><label>ช่วงล่วงหน้า<select id="bc-u-days"><option value="7">7 วัน</option><option value="14">14 วัน</option><option value="30">30 วัน</option></select></label><label>ทวีป<select id="bc-u-region"></select></label><label>ประเทศ<select id="bc-u-country"></select></label><label>เพศ<select id="bc-u-gender"><option value="">ทั้งหมด</option><option value="men">Men</option><option value="women">Women</option></select></label><label>ลีก<select id="bc-u-league"></select></label></div><div id="bc-u-result"></div>';
 const region=$('bc-u-region'),country=$('bc-u-country'),gender=$('bc-u-gender'),league=$('bc-u-league');
 options(region,[...new Set(r.leagues.map(l=>l.region))].sort(),'ทุกทวีป');
 function draw(){
  const n=Number($('bc-u-days').value),dates=r.days.slice(0,n),base=r.leagues.filter(l=>(!region.value||l.region===region.value)&&(!gender.value||l.gender===gender.value));
  options(country,[...new Set(base.map(l=>l.country))].sort(),'ทุกประเทศ');
  const subset=base.filter(l=>!country.value||l.country===country.value);
  options(league,subset.map(l=>({id:l.id,name:l.name+' · '+l.id})),'ทุกลีก');
  const list=subset.filter(l=>!league.value||l.id===league.value);
  const type=l=>l.binding?.provider==='API-Basketball'?'api':l.binding?'canonical':null;
  const board=(kind,d)=>r.sourceDays[kind].find(x=>x.date===d);
  const day=(l,d)=>Array.isArray(l.days)?l.days.find(x=>x.date===d):null;
  const count=(l,d)=>{const k=type(l);if(!k||board(k,d)?.status!=='valid_board')return null;const v=day(l,d);return v&&Number.isSafeInteger(v.count)&&v.count>0?v.count:0;};
  const number=(l,d)=>count(l,d)??0;
  const rows=list.map(l=>{const k=type(l),valid=k?dates.filter(d=>board(k,d)?.status==='valid_board').length:0,total=dates.reduce((s,d)=>s+number(l,d),0);return '<tr>'+[l.id,l.name,l.country,l.gender,l.binding?.provider??'unmapped',valid+'/'+n,valid?total:'—',!k?'รอตรวจสอบรหัส':!valid?'ไม่มีไฟล์ที่ตรวจได้':total?'พบรายการ':'ยังไม่พบรายการ'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';});
  const daily=dates.map(d=>{const c=list.filter(l=>type(l)==='canonical'),a=list.filter(l=>type(l)==='api');return '<tr>'+[d,board('canonical',d).status,c.length&&board('canonical',d).status==='valid_board'?c.reduce((s,l)=>s+number(l,d),0):'—',board('api',d).status,a.length&&board('api',d).status==='valid_board'?a.reduce((s,l)=>s+number(l,d),0):'—'].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';});
  const detail=[];for(const l of list)for(const d of dates){const v=day(l,d),num=count(l,d);if(num>0||league.value)detail.push('<tr>'+[d,l.name,l.binding?.provider??'unmapped',num??'—',num>0?v.first:'—',num>0?v.last:'—',num===null?'ยังวัดไม่ได้':num?'พบรายการ':'ไม่พบรายการในไฟล์'].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');}
  $('bc-u-result').innerHTML='<p>'+esc(dates[0])+' – '+esc(dates.at(-1))+' · '+list.length+' ลีกในตัวกรอง · ไม่พบไฟล์ไม่แสดงเป็นศูนย์ · 0 หมายถึงไม่พบแมตช์ตรงขอบเขตในไฟล์ที่อ่านได้</p><h4>Daily archive and counts</h4>'+table(['Date','Canonical file','ESPN / Scores24','API file','API-Basketball'],daily)+'<h4>League totals</h4>'+table(['League ID','League','Country','Gender','Provider','Readable days','Observed fixtures','Status'],rows)+'<h4>Daily tournament details</h4><p>เวลาเริ่มนัดแรก / นัดสุดท้ายเป็นเวลาไทย · เลือกลีกเพื่อดูทุกวันรวมวันที่ยังไม่มีข้อมูล</p>'+table(['Date','League','Provider','Matches','First','Last','Status'],detail);
 }
 for(const el of [$('bc-u-days'),region,country,gender,league])el.onchange=draw;draw();
}
async function showPriorityColumns(){
 const request=++boxRequest;let r;
 $('bc-data').textContent='กำลังโหลด Priority A Daily Column Plan…';
 try{r=await get('basketball-api/priority-column-plan.json')}catch{}
 if(request!==boxRequest||view!=='prioritycolumns')return;
 if(r?.schema!==1||r.sport!=='basketball'||r.basis!=='priority_a_exact_native_daily_column_observations'||r.target!==90||!Number.isFinite(Date.parse(r.checkedAt))||Date.parse(r.checkedAt)>Date.now()||!Array.isArray(r.days)||r.days.length!==3||!r.days.every(d=>dateOk(d.date)&&Array.isArray(d.leagues)&&d.leagues.length===leagues.length&&new Set(d.leagues.map(l=>l?.id)).size===leagues.length&&leagues.every(l=>d.leagues.some(x=>x.id===l.id&&x.provider===(sourceScope(l)?.provider??null))))){
  $('bc-data').textContent='ยังไม่มีรายงาน V20 ที่ตรงกับ League Master ปัจจุบัน';return;
 }
 const valid=c=>typeof c?.name==='string'&&Number.isSafeInteger(c.eligible)&&Number.isSafeInteger(c.available)&&c.eligible>=c.available&&c.available>=0&&c.missing===c.eligible-c.available&&c.to90===Math.max(0,Math.ceil(c.eligible*9/10)-c.available);
 const names=new Map(leagues.map(l=>[l.id,l])),age=Date.now()-Date.parse(r.checkedAt);
 $('bc-data').innerHTML='<h3>Priority A — Daily Column Recovery Plan</h3><p>ตรวจเมื่อ '+esc(r.checkedAt)+' · '+(age>3600000?'รายงานเก่า ไม่ใช่ข้อมูลสด':'รายงานไม่เกิน 1 ชั่วโมง')+' · เป้าหมายขั้นต่ำ 90% ต่อคอลัมน์</p><p>ไม่ใช่คำสั่งเรียก API เพิ่ม · แยก Canonical Display Audit กับ API source-only basic fields · คอลัมน์ที่ไม่วัดไม่ใช่ 0% หรือ 100%</p><div class="controls"><label>วันที่<select id="bc-p-date"></select></label><label>เพศ<select id="bc-p-gender"><option value="">ทั้งหมด</option><option value="men">Men</option><option value="women">Women</option></select></label><label>ลีก<select id="bc-p-league"></select></label></div><div id="bc-p-workbench"></div><div id="bc-p-body"></div>';
 const work=leagueRecoveryWorkbench(r,leagues);
 const wb=$('bc-p-workbench');
 if(work){
  wb.innerHTML='<h4>Recovery Workbench — เป้าหมาย 100 / 95 / 90%</h4><p>แยกเป้าหมายตามชนิดคอลัมน์ · ไม่ใช่จำนวนแมตช์หรือคำสั่งเรียก API · '+(work.fresh?'รายงานไม่เกิน 1 ชั่วโมง':'หลักฐานเก่า ใช้วางแผนเท่านั้น')+'</p><div class="controls"><label>ช่วงวันที่<select id="bc-wb-date"></select></label><label>Provider<select id="bc-wb-provider"></select></label><label>กลุ่มข้อมูล<select id="bc-wb-family"><option value="">ทั้งหมด</option><option value="identity_status">วัน เวลา ทีม สถานะ</option><option value="score_period">ผลและคะแนนรายช่วง</option><option value="rank_form">อันดับและฟอร์ม</option><option value="odds">ราคาและความสด</option></select></label><button id="bc-wb-export" type="button">Export CSV</button></div><div id="bc-wb-result"></div>';
  options($('bc-wb-date'),work.dates,'ทุกวันที่รายงาน');options($('bc-wb-provider'),[...new Set(work.groups.map(g=>g.provider).filter(Boolean))],'ทุก Provider');
  const renderWork=()=>{
   const day=$('bc-wb-date').value,provider=$('bc-wb-provider').value,family=$('bc-wb-family').value;
   const match=g=>(!day||g.date===day)&&(!provider||g.provider===provider);
   const groups=work.groups.filter(match),tasks=work.tasks.filter(t=>match(t)&&(!family||t.family===family));
   const total=tasks.reduce((n,t)=>n+t.gap,0),row=vs=>'<tr>'+vs.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
   const by=new Map();for(const t of tasks){const k=t.id+'|'+t.date;const v=by.get(k)||{...t,total:0,fields:0};v.total+=t.gap;v.fields++;by.set(k,v);}
   const top=[...by.values()].sort((a,b)=>b.total-a.total||a.date.localeCompare(b.date)||a.id.localeCompare(b.id));
   const states=['observed','no_matching_rows','archive_unavailable','unmapped','invalid_observation'];
   $('bc-wb-result').innerHTML='<p>งานรายคอลัมน์ '+tasks.length+' · เซลล์ที่ต้องเติม '+total+' · League/date ที่มีงาน '+top.length+' · ไม่รวมช่องที่ไม่วัดหรือไม่มีตัวอย่าง</p>'+table(['League/date state','Count'],states.map(k=>row([k,groups.filter(g=>g.status===k).length])))+'<h5>ลำดับลีก / วันที่</h5>'+table(['Date','League','Provider','Fields below target','Cells to target'],top.slice(0,100).map(t=>row([t.date,t.name,t.provider,t.fields,t.total])))+'<h5>รายละเอียดคอลัมน์ (แสดงสูงสุด 250)</h5>'+table(['Date','League','Provider','Field','Target %','Eligible','Available','Observed %','Cells to target'],tasks.slice(0,250).map(t=>row([t.date,t.name,t.provider,t.field,t.target,t.eligible,t.available,fmt(t.pct),t.gap])));
   $('bc-wb-export').onclick=()=>saveHistoryFile(leagueRecoveryWorkbenchCsv(work,tasks),'text/csv;charset=utf-8','basketball-recovery-workbench.csv');
  };
  for(const id of ['bc-wb-date','bc-wb-provider','bc-wb-family'])$(id).onchange=renderWork;renderWork();
 }else wb.textContent='ยังไม่มีแผน Recovery ที่ยืนยันขอบเขตและวันที่ได้';
 const date=$('bc-p-date'),gender=$('bc-p-gender'),league=$('bc-p-league');
 options(date,r.days.map(d=>d.date));date.value=r.days[1].date;
 function draw(){
  const d=r.days.find(x=>x.date===date.value),all=leagues.filter(l=>!gender.value||l.gender===gender.value);
  options(league,all.map(l=>({id:l.id,name:l.name+' · '+l.country})),'ทุกลีก');
  const items=d.leagues.filter(l=>all.some(x=>x.id===l.id)&&(!league.value||league.value===l.id));
  const measured=l=>Array.isArray(l.columns)&&l.columns.every(valid);
  const summary=items.map(l=>{const cols=measured(l)?l.columns:[],eligible=cols.reduce((n,c)=>n+c.eligible,0),available=cols.reduce((n,c)=>n+c.available,0),shortfall=cols.reduce((n,c)=>n+c.to90,0);return {l,eligible,available,shortfall:eligible?shortfall:null};}).sort((a,b)=>(b.shortfall??-1)-(a.shortfall??-1));
  const rows=summary.map(({l,eligible,available,shortfall})=>'<tr>'+[l.id,names.get(l.id)?.name,l.provider??'unmapped',l.status,l.measurement,l.rows,eligible||'—',eligible?available:'—',eligible?fmt(100*available/eligible)+'%':'—',shortfall].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
  const details=items.flatMap(l=>(measured(l)?l.columns:[]).filter(c=>league.value||c.to90>0).map(c=>({l,c}))).sort((a,b)=>b.c.to90-a.c.to90);
  const body=details.slice(0,250).map(({l,c})=>'<tr>'+[names.get(l.id)?.name,l.measurement,c.name,c.eligible,c.available,c.missing,c.eligible?fmt(100*c.available/c.eligible)+'%':'—',c.eligible?c.to90:'—'].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
  const sourceRows=Object.entries(d.sources||{}).map(([k,v])=>'<tr>'+[k,v.status,v.rows,v.matchedRows,v.unassignedRows].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>');
  $('bc-p-body').innerHTML='<h4>Archive assignment</h4>'+table(['Source','State','Stored rows','Assigned Priority A','Unassigned'],sourceRows)+'<h4>League recovery priorities</h4>'+table(['League ID','League','Provider','Status','Measurement','Matches','Eligible cells','Available cells','Coverage','Cells to 90%'],rows)+'<h4>Field gaps ('+details.length+')</h4><p>แสดงสูงสุด 250 รายการตามจำนวนช่องที่ต้องเติม · เลือกลีกเพื่อดูคอลัมน์ที่วัดได้ทั้งหมด · จำนวนช่องไม่ใช่จำนวนแมตช์หรือจำนวน API requests</p>'+table(['League','Measurement','Field','Eligible','Available','Missing','Coverage','To 90%'],body);
 }
 for(const el of [date,gender,league])el.onchange=draw;draw();
}
async function showDatabaseIntegrity(){
 const request=++boxRequest;let r;
 $('bc-data').textContent='กำลังอ่านรายงาน Database Integrity…';
 try{r=await get('basketball-api/database-integrity.json')}catch{}
 if(request!==boxRequest||view!=='integrity')return;
 const n=v=>Number.isSafeInteger(v)&&v>=0,keys=['acceptedRows','uniqueRows','verifiedFinals','boxscoreFilesBound','playerFilesBound','playerRecords'];
 if(r?.schema!==1||r.sport!=='basketball'||r.basis!=='retained_archive_identity_audit_not_global_completeness'||r.requests!==0||!Number.isFinite(Date.parse(r.checkedAt))||Date.parse(r.checkedAt)>Date.now()||!Array.isArray(r.leagues)||r.leagues.length!==leagues.length||new Set(r.leagues.map(l=>l?.id)).size!==leagues.length||!leagues.every(l=>r.leagues.some(x=>x.id===l.id&&x.provider===(sourceScope(l)?.provider??null)))||!r.leagues.every(l=>keys.every(k=>n(l[k]))&&l.uniqueRows<=l.acceptedRows&&l.verifiedFinals<=l.uniqueRows&&l.boxscoreFilesBound<=l.verifiedFinals&&l.playerFilesBound<=l.verifiedFinals)||!r.issues||!Object.values(r.issues).every(n)||!Array.isArray(r.samples)||!['canonical','api'].every(k=>{const b=r.boards?.[k];return b&&['listed','readable','invalid','rawRows','assignedRows','unassignedRows'].every(x=>n(b[x]))&&b.listed===b.readable+b.invalid&&b.rawRows===b.assignedRows+b.unassignedRows;})){
  $('bc-data').textContent='ยังไม่มีรายงาน V28 ที่ตรวจสอบได้และตรงกับ League Master';return;
 }
 const names=new Map(leagues.map(l=>[l.id,l.name])),tr=vs=>'<tr>'+vs.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 const issues=Object.entries(r.issues).sort((a,b)=>b[1]-a[1]);
 $('bc-data').innerHTML='<h3>Database Integrity Verification — V28</h3><p>ตรวจเมื่อ '+esc(r.checkedAt)+' · '+(Date.now()-Date.parse(r.checkedAt)>7200000?'รายงานเก่า':'รายงานไม่เกิน 2 ชั่วโมง')+' · Read-only · ไม่ลบหรือแก้ข้อมูลต้นฉบับ</p><p>ตรวจทุกวันที่อยู่ในรายการคลัง ไม่รวมรหัสข้าม Provider เป็นแมตช์เดียว · ไฟล์ผู้เล่น/Box Score ตรวจเฉพาะแมตช์ผลจบที่จับคู่ลีกได้แบบไม่ซ้ำ · ไม่ใช่การตรวจครบทุกไฟล์ sidecar</p><h4>Archive accounting</h4>'+table(['Archive','Listed','Readable','Invalid','Raw rows','Assigned Priority A','Unassigned'],Object.entries(r.boards).map(([k,b])=>tr([k,b.listed,b.readable,b.invalid,b.rawRows,b.assignedRows,b.unassignedRows])))+'<h4>Integrity issues</h4>'+table(['Issue','Occurrences'],issues.map(([k,v])=>tr([k,v])))+'<p>พบ '+issues.reduce((sum,x)=>sum+x[1],0)+' รายการตรวจสอบ (หนึ่งแมตช์อาจมีหลายปัญหา) · Unassigned ไม่ใช่ข้อผิดพลาดเสมอไป</p><h4>Issue samples (สูงสุด 100)</h4>'+table(['Issue','Archive','Date','League ID','Match ID','Dates / other scope'],r.samples.slice(0,100).map(v=>tr([v.code,v.archive,v.date,v.leagueId,v.matchId,v.dates?.join(', ')??v.leagueIds?.join(', ')??v.otherLeagueId])))+'<h4>League integrity inventory</h4><label>ค้นหาลีก <input id="bc-integrity-search" type="search"></label><div id="bc-integrity-leagues"></div>';
 const input=$('bc-integrity-search');
 function draw(){const q=input.value.toLowerCase().trim();$('bc-integrity-leagues').innerHTML=table(['League ID','League','Provider','Accepted rows','Unique rows','Verified finals','Bound Box Score','Bound Player files','Player records'],r.leagues.filter(l=>(l.id+' '+names.get(l.id)).toLowerCase().includes(q)).map(l=>tr([l.id,names.get(l.id),l.provider,...keys.map(k=>l[k])])));}
 input.oninput=draw;draw();
}
async function showLeagueModules(){
 const request=++boxRequest,league=selected,day=$('bc-cutoff').value;
 if(!league){$('bc-data').textContent='เลือกลีกก่อน';return;}
 $('bc-data').textContent='กำลังตรวจ 20 ระบบของลีก…';
 const [daily,historical,hourly]=await Promise.all([get('basketball-api/priority-column-plan.json').catch(()=>null),get('basketball-api/historical-coverage.json').catch(()=>null),get('basketball-api/hourly-health.json').catch(()=>null)]);
 if(request!==boxRequest||selected!==league||view!=='modules')return;
 const master={sport:'basketball',leagues},reports={readiness,daily,historical,hourly,master},data=leagueModuleMatrix(league,reports,day),labels={unmapped:'ยังไม่เชื่อมแหล่งข้อมูล',target_met:'ถึงเป้าหมายในขอบเขตที่วัด',below_target:'ต่ำกว่าเป้าหมาย',no_sample:'ไม่มีตัวอย่าง',observed_only:'พบข้อมูล / ไม่ทราบตัวหาร',feature_only:'มีฟังก์ชัน / ยังไม่วัด',unmeasured:'ยังไม่วัด',partial_scope:'ผ่านเฉพาะคอลัมน์ที่วัดได้',stale_evidence:'หลักฐานรายวันเก่ากว่า 1 ชั่วโมง'};
 const heads=['No.','Module','Target %','Status','Eligible','Available','Coverage %','To target','Observed only','Evidence','Checked at'];
 const values=r=>[r.no,r.name,r.target,labels[r.state],r.eligible,r.available,r.pct,r.toTarget,r.observed,r.note,r.checkedAt];
 const body=data.map(r=>'<tr>'+values(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'<td><button type="button" data-module-nav="'+esc(r.nav)+'">เปิด</button></td></tr>');
 $('bc-data').innerHTML='<h3>20-module League Development Checklist</h3><p>'+esc(league.name+' · '+league.country+' · '+league.gender)+' · Daily date '+esc(day)+'</p><p>เป้าหมายรายระบบ ไม่ใช่คะแนนความสำเร็จของโค้ด · — หมายถึงไม่มีตัวหารหรือยังไม่ได้วัด · ตรวจเวลารายงานแต่ละรายการก่อนใช้</p>'+table([...heads,'Open'],body)+'<button id="bc-module-export" type="button">Export CSV ลีกนี้</button> <button id="bc-module-export-all" type="button">Export CSV ทุกลีก</button><h4>Daily column goals — '+esc(day)+'</h4><p>แยกเป้าหมายตามชนิดข้อมูล · ช่องที่ไม่มีตัวอย่างหรือยังไม่วัดจะไม่ถูกนับว่าผ่าน</p><div id="bc-module-fields"></div><button id="bc-module-fields-export" type="button">Export CSV รายคอลัมน์ทุกลีก</button>';
 const save=(all)=>{
  const list=all?leagues:[league],csv=[['League ID','League','Country','Gender',...heads],...list.flatMap(l=>leagueModuleMatrix(l,reports,day).map(r=>[l.id,l.name,l.country,l.gender,...values(r)]))];
  const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
  saveHistoryFile('\ufeff'+csv.map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-modules-'+(all?'all':league.id)+'-'+day+'.csv');
 };
 $('bc-module-export').onclick=()=>save(false);$('bc-module-export-all').onclick=()=>save(true);
 const playerInv=playerProfileInventory(readiness,league);
 if(playerInv){
  const heads=['Season','Player ID','Player','Identity status','Reported games','Appearances','Teams observed','Biography fields','PTS','MIN','REB','AST','STL','BLK','TO','PF','Shooting games','Last observed'];
  const vals=t=>[t.season,t.id,t.name,t.identityReview?'Review':'OK',t.reportedGames,t.appearances,t.teams,t.bioFields===null?null:t.bioFields.length+'/6',...['PTS','MIN','REB','AST','STL','BLK','TO','PF'].map(k=>t.metrics[k]),t.shootingGames,t.latest];
  const cells=[...Object.entries(playerInv.biography??{}).map(([k,v])=>['Biography · '+k,v]),...Object.entries(playerInv.metrics).map(([k,v])=>['Stat · '+k,v]),...playerInv.windows.map(v=>['Appearances ≥ '+v.size,v])];
  $('bc-data').insertAdjacentHTML('beforeend','<h4>Player profile coverage — '+esc(league.name)+'</h4><p>ช่วง '+esc(playerInv.from)+' – '+esc(playerInv.to)+' · วัดเมื่อ '+esc(playerInv.checkedAt)+' · ผู้เล่น-ฤดูกาล '+playerInv.playerSeasonPairs+' · Player ID '+playerInv.uniquePlayerIds+' · รอตรวจสอบชื่อ/แมตช์ซ้ำ '+playerInv.identityReview+' · ไม่ใช่รายชื่อผู้เล่นทั้งหมดของลีก</p><p>แมตช์ที่มี Player Stats '+esc(playerInv.matchCoverage?.available)+' / '+esc(playerInv.matchCoverage?.eligible)+' · '+(playerInv.biography?'วัดประวัติส่วนตัว 6 ช่องจาก ESPN':'ประวัติส่วนตัวไม่รองรับในคลัง API-Basketball นี้')+' · DNP ไม่รวมสถิติลงสนาม</p>'+table(['Field / window','Eligible','Available','Coverage %','To 90%'],cells.map(([k,v])=>'<tr>'+[k,v.eligible,v.available,v.pct,v.additionalTo90].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'))+'<div class="controls"><label>Season<select id="bc-player-inv-season"></select></label><label>Filter<select id="bc-player-inv-filter"><option value="">ทั้งหมด</option><option value="bio">ประวัติไม่ครบ / ยังไม่รองรับ</option><option value="5">ขาด 5 นัด</option><option value="10">ขาด 10 นัด</option><option value="15">ขาด 15 นัด</option><option value="20">ขาด 20 นัด</option><option value="25">ขาด 25 นัด</option><option value="review">รอตรวจสอบ</option></select></label><button id="bc-player-inv-csv" type="button">Export player coverage CSV</button></div><div id="bc-player-inv-table"></div>');
  const season=$('bc-player-inv-season'),filter=$('bc-player-inv-filter');
  options(season,[...new Set(playerInv.entries.map(t=>t.season))].sort(),'ทุกฤดูกาล');
  const draw=()=>{
   const list=playerInv.entries.filter(t=>(!season.value||t.season===season.value)&&(!filter.value||(filter.value==='review'?t.identityReview:filter.value==='bio'?t.bioFields?.length!==6:t.identityReview||t.appearances<Number(filter.value)))).sort((a,b)=>Number(b.identityReview)-Number(a.identityReview)||a.appearances-b.appearances||a.name.localeCompare(b.name));
   $('bc-player-inv-table').innerHTML='<p>'+list.length+' รายการ · แสดงสูงสุด 200 · CSV ครบตามตัวกรอง</p>'+table(heads,list.slice(0,200).map(t=>'<tr>'+vals(t).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-player-inv-csv').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['League ID','Provider','Checked at',...heads],...list.map(t=>[league.id,playerInv.provider,playerInv.checkedAt,...vals(t)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-player-coverage-'+league.id+'.csv');};
  };
  season.onchange=filter.onchange=draw;draw();
 }
 const lineupInv=lineupCoverageInventory(readiness,league);
 if(lineupInv){
  const heads=['Season','Team ID','Team','Finals','Starting five','Coverage %','Bench observed','DNP observed','Adjacent pairs','Comparable pairs','Retained 0','Retained 1','Retained 2','Retained 3','Retained 4','Retained 5','Distinct fives','Last observed'];
  const vals=t=>[t.season,t.id,t.name,t.eligible,t.verified,Math.round(10000*t.verified/t.eligible)/100,t.benchObserved,t.dnpObserved,t.adjacentPairs,t.comparablePairs,...t.retainedStarterCounts,t.distinctFives,t.latest];
  const cells=[['Starting Five both teams',lineupInv.startingFive],['Bench played both teams (observed)',lineupInv.benchBothObserved],['Adjacent observed fixture pairs',lineupInv.continuity]];
  $('bc-data').insertAdjacentHTML('beforeend','<h4>Lineup coverage — '+esc(league.name)+'</h4><p>ช่วง '+esc(lineupInv.from)+' – '+esc(lineupInv.to)+' · ตรวจเมื่อ '+esc(lineupInv.checkedAt)+' · ผลจบในคลังเท่านั้น · ไม่ใช่การคาดการณ์ตัวจริง · ความต่อเนื่องเปรียบเทียบเฉพาะผลจบที่ติดกันในคลังและมีรายชื่อทั้งสองนัด ไม่ข้ามนัดที่ไม่มีข้อมูล</p><p>DNP ที่พบในแมตช์ '+esc(lineupInv.dnpObservedMatches)+' · API-Basketball ไม่ยืนยัน DNP · การไม่พบตัวสำรองไม่ได้แปลว่าไม่มีตัวสำรอง</p>'+table(['Metric','Eligible','Available','Coverage %','To 90%'],cells.map(([k,v])=>'<tr>'+[k,v.eligible,v.available,v.pct,v.additionalTo90].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'))+'<div class="controls"><label>Season<select id="bc-lineup-inv-season"></select></label><label>Filter<select id="bc-lineup-inv-filter"><option value="">ทั้งหมด</option><option value="missing">ขาด Starting Five</option><option value="continuity">ขาดความต่อเนื่อง</option></select></label><button id="bc-lineup-inv-csv" type="button">Export lineup coverage CSV</button></div><div id="bc-lineup-inv-rows"></div>');
  const season=$('bc-lineup-inv-season'),filter=$('bc-lineup-inv-filter');
  options(season,[...new Set(lineupInv.teams.map(t=>t.season))].sort(),'ทุกฤดูกาล');
  const draw=()=>{
   const list=lineupInv.teams.filter(t=>(!season.value||t.season===season.value)&&(!filter.value||(filter.value==='missing'?t.verified<t.eligible:t.comparablePairs<t.adjacentPairs))).sort((a,b)=>(b.eligible-b.verified)-(a.eligible-a.verified)||a.name.localeCompare(b.name));
   $('bc-lineup-inv-rows').innerHTML='<p>'+list.length+' ทีม-ฤดูกาล · แสดงสูงสุด 200 · CSV ครบตามตัวกรอง</p>'+table(heads,list.slice(0,200).map(t=>'<tr>'+vals(t).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-lineup-inv-csv').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['League ID','Provider','Checked at',...heads],...list.map(t=>[league.id,lineupInv.provider,lineupInv.checkedAt,...vals(t)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-lineup-coverage-'+league.id+'.csv');};
  };
  season.onchange=filter.onchange=draw;draw();
 }
 const statInv=matchStatisticsCoverage(readiness,league);
 if(statInv){
  const titles={period:'Reconciled periods',quarters:'Q1–Q4 (known quarter format)',halves:'H1–H2',teamBox:'Team Box Score',playerBox:'Player Box Score',shooting:'Team Shooting',playerShooting:'Player Shooting',ratings:'Estimated offensive / defensive rating inputs',events:'Play-by-Play'};
  const goal=k=>['period','quarters','halves'].includes(k)?95:90;
  const cells=[...Object.entries(titles).map(([k,name])=>[name,statInv.groups[k],goal(k)]),...Object.entries(statInv.fields??{}).map(([k,c])=>['Team field · '+k,c,90])];
  const heads=['Date','Season','Match ID','Team A','Team B','Period','Quarter applicable','Q1–Q4','H1–H2','OT observed','Team box','Player box','Team shooting','Player shooting','Rating inputs','Events'];
  const value=v=>v===null?'—':v?'Yes':'No';
  const vals=r=>[r.date,r.season,r.id,r.a,r.b,...['period','quarterApplicable','quarters','halves','observedOT','teamBox','playerBox','shooting','playerShooting','ratings','events'].map(k=>value(r[k]))];
  $('bc-data').insertAdjacentHTML('beforeend','<h4>Match statistics coverage — '+esc(league.name)+'</h4><p>ช่วง '+esc(statInv.from)+' – '+esc(statInv.to)+' · ตรวจเมื่อ '+esc(statInv.checkedAt)+' · ผลจบ '+statInv.finals+' นัดในคลัง · OT ที่ยืนยัน '+statInv.observedOT+' นัด (ไม่ใช่ Coverage OT) · รูปแบบ Quarter ไม่ทราบ '+statInv.quarterFormatUnknown+' นัด · รูปแบบ Half-only '+statInv.halfOnly+' นัด</p><p>Rating เป็นการประมาณจาก FGA, FTA, ORB, TOV ไม่ใช่จำนวน possession จริง · ช่อง — หมายถึงต้นทางไม่รองรับหรือไม่มีตัวอย่าง</p>'+table(['Metric','Target %','Eligible','Available','Coverage %','To target'],cells.map(([k,c,g])=>'<tr>'+[k,g,c?.eligible,c?.available,c?.pct,c?.eligible?Math.max(0,Math.ceil(c.eligible*g/100)-c.available):null].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'))+'<div class="controls"><label>Season<select id="bc-stat-inv-season"></select></label><label>Missing group<select id="bc-stat-inv-filter"></select></label><button id="bc-stat-inv-csv" type="button">Export match statistics coverage CSV</button></div><div id="bc-stat-inv-rows"></div>');
  const season=$('bc-stat-inv-season'),filter=$('bc-stat-inv-filter');
  options(season,[...new Set(statInv.rows.map(r=>r.season))].sort(),'ทุกฤดูกาล');
  options(filter,Object.entries(titles).filter(([k])=>statInv.groups[k]!==null).map(([id,name])=>({id,name})),'ทั้งหมด');
  const draw=()=>{
   const list=statInv.rows.filter(r=>(!season.value||r.season===season.value)&&(!filter.value||r[filter.value]===false&&(filter.value!=='quarters'||r.quarterApplicable===true))).sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
   $('bc-stat-inv-rows').innerHTML='<p>'+list.length+' แมตช์ · แสดงสูงสุด 200 · CSV ครบตามตัวกรอง</p>'+table(heads,list.slice(0,200).map(r=>'<tr>'+vals(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-stat-inv-csv').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['League ID','Provider','Checked at',...heads],...list.map(r=>[league.id,statInv.provider,statInv.checkedAt,...vals(r)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-match-statistics-coverage-'+league.id+'.csv');};
  };
  season.onchange=filter.onchange=draw;draw();
 }
 const fieldHeads=['Column','Target %','Eligible','Available','Coverage %','Cells to target','Status'];
 const fieldValues=f=>[f.name,f.target,f.eligible,f.available,f.pct,f.gap,labels[f.state]];
 const fields=data[1]?.fields||[];
 $('bc-module-fields').innerHTML=table(fieldHeads,[...fields].sort((a,b)=>(b.gap??-1)-(a.gap??-1)).map(f=>'<tr>'+fieldValues(f).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
 $('bc-module-fields-export').onclick=()=>{
  const out=[['League ID','League','Country','Gender','Date',...fieldHeads],...leagues.flatMap(l=>(leagueModuleMatrix(l,reports,day)[1]?.fields||[]).map(f=>[l.id,l.name,l.country,l.gender,day,...fieldValues(f)]))];
  const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};
  saveHistoryFile('\ufeff'+out.map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-daily-field-goals-'+day+'.csv');
 };
 const portfolio=leaguePortfolioValidation(master,reports,day);
 if(portfolio){
  $('bc-data').insertAdjacentHTML('beforeend','<h4>All leagues — 20-module validation</h4><p>'+portfolio.leagueCount+' ลีก · '+portfolio.checkCount+' รายการ · ผ่านครบทั้ง 20 ระบบ '+portfolio.fullyValidatedLeagues+' ลีก · ไม่ใช้ค่าเฉลี่ยเปอร์เซ็นต์ข้ามระบบ</p><div class="controls"><label>Module<select id="bc-portfolio-module"></select></label><label>Status<select id="bc-portfolio-state"></select></label><button id="bc-portfolio-export" type="button">Export filtered CSV</button></div><div id="bc-portfolio-summary"></div><div id="bc-portfolio-rows"></div>');
  const states=Object.keys(portfolio.summary),mod=$('bc-portfolio-module'),state=$('bc-portfolio-state');
  options(mod,portfolio.byModule.map(m=>({id:String(m.no),name:m.no+' · '+m.name})),'ทุกระบบ');
  options(state,states.map(k=>({id:k,name:labels[k]??k})),'ทุกสถานะ');
  $('bc-portfolio-summary').innerHTML=table(['Module',...states.map(k=>labels[k]??k)],portfolio.byModule.map(m=>'<tr>'+[m.name,...states.map(k=>m.counts[k])].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
  const heads=['League ID','League','Country','Gender','Provider','Module','Status','Eligible','Available','Coverage %','To target','Checked at'];
  const values=r=>[r.id,r.league,r.country,r.gender,r.provider,r.module,labels[r.state]??r.state,r.eligible,r.available,r.pct,r.toTarget,r.checkedAt];
  const draw=()=>{
   const filtered=portfolio.rows.filter(r=>(!mod.value||String(r.no)===mod.value)&&(!state.value||r.state===state.value)).sort((a,b)=>(b.toTarget??-1)-(a.toTarget??-1)||a.id.localeCompare(b.id)||a.no-b.no);
   $('bc-portfolio-rows').innerHTML='<p>พบ '+filtered.length+' รายการ · แสดงสูงสุด 200 รายการ · CSV ส่งออกทั้งหมดตามตัวกรอง</p>'+table(heads,filtered.slice(0,200).map(r=>'<tr>'+values(r).map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
   $('bc-portfolio-export').onclick=()=>{const safe=v=>{let t=String(v??'');if(typeof v!=='number'&&/^\s*[=+@-]/.test(t))t="'"+t;return '"'+t.replace(/"/g,'""')+'"';};saveHistoryFile('\ufeff'+[['Date',...heads],...filtered.map(r=>[day,...values(r)])].map(r=>r.map(safe).join(',')).join('\r\n'),'text/csv;charset=utf-8','basketball-module-validation-'+day+'.csv');};
  };
  mod.onchange=state.onchange=draw;draw();
 }
 $('bc-data').querySelectorAll('[data-module-nav]').forEach(b=>b.onclick=()=>{document.querySelector('[data-bc-view="'+b.dataset.moduleNav+'"]')?.click();});
}
function render(){
 boxRequest++;
 const measured=readinessById.get(selected?.id);
 $('bc-readiness').textContent=measured?('รายงาน '+readiness.from+' – '+readiness.to+' · '+(measured.matches===null?'ยังวัดไม่ได้':measured.matches+' นัด · จบ '+measured.completed+' · นัดล่วงหน้า '+measured.upcoming)+' · วันที่มีไฟล์ตรวจได้ '+measured.boardDays):'ยังไม่มีรายงานวัดผลของลีกนี้';
 $('bc-title').textContent=selected?selected.name+' · '+selected.id:'เลือกลีก Priority A';
 const crumb=$('bc-breadcrumb');
 if(crumb){
  const active=[...document.querySelectorAll('[data-bc-view]')].find(b=>b.dataset.bcView===view);
  crumb.textContent=['Basketball',selected?.region,selected?.country,selected?.name,$('bc-season').value||'ทุกฤดูกาล',active?.textContent].filter(Boolean).join(' / ');
 }
 syncLeagueUrl();
 $('bc-scope').textContent=sourceScope(selected)?'ข้อมูล native '+selected.binding.provider+' ตามรหัสลีกที่ตรวจสอบ · โหลด '+loaded+' / '+(loaded+failed)+' วัน (ช่วงที่เลือก) · ไม่มีไฟล์/โหลดไม่ได้ '+failed+' วัน':'ยังไม่ยืนยัน Source Mapping ของลีกนี้ จึงไม่จับคู่จากชื่อหรือสร้างข้อมูลขึ้นเอง';
 const meter=$('bc-cache-health');if(meter){const c=dataCache.stats(),m=leagueLoadMetrics;meter.textContent='Archive cache: '+c.entries+'/'+c.max+' · TTL '+Math.round(c.ttl/1000)+' s · cache hits '+c.hits+' · shared requests '+c.joined+(m?.leagueId===selected?.id?' · โหลดลีกล่าสุด '+m.elapsedMs+' ms · '+m.files+' ไฟล์ · fetch '+m.loads+' · cache '+m.hits+' · shared '+m.joined:'')+' · วัดในหน้านี้ ไม่ใช่ benchmark ก่อน/หลัง';}
 if(leagueLoading){$('bc-data').textContent='กำลังโหลดคลังการแข่งขัน…';return;}
 if(leagueLoadError){$('bc-data').textContent=leagueLoadError;return;}
 if(view==='modules'){showLeagueModules().catch(()=>{if(view==='modules')$('bc-data').textContent='อ่านรายงาน 20 ระบบไม่สำเร็จ';});return;}
 if(view==='prioritycolumns'){showPriorityColumns();return;}
 if(view==='upcomingcoverage'){showUpcomingCoverage();return;}
 if(view==='fixturesrecovery'){showFixtureRecovery();return;}
 if(view==='integrity'){showDatabaseIntegrity();return;}
 if(view==='coverage'){showCoverage();return;}
 if(view==='leaguequality'){showLeagueQuality();return;}
 if(view==='recovery'){showRecovery();return;}
 if(!sourceScope(selected)){$('bc-data').textContent='เลือกรายการที่รองรับ หรือรอการตรวจสอบแหล่งข้อมูลของลีกนี้';return}
 const cutoff=$('bc-cutoff').value,size=Number($('bc-window').value),team=$('bc-team').value,opponent=$('bc-opponent').value,scope=$('bc-split').value;
 if(view==='seasons'){
  const labels={standings:'Standings',players:'Players',odds:'Odds',teamStatistics:'Team Stats',playerStatistics:'Player Stats'};
  const keys=Object.keys(labels),flag=v=>v===true?'ต้นทางระบุว่ารองรับ':v===false?'ไม่รองรับ':'—';
  $('bc-data').innerHTML='<p>ฤดูกาลจากแมตช์ที่โหลดและแค็ตตาล็อก API-Basketball ที่เก็บไว้ · Coverage flags ไม่ใช่สิทธิ์แพ็กเกจหรือหลักฐานว่าดึงได้จริง</p>'+table(['Season','Start','End','พบแมตช์ในช่วงที่โหลด',...keys.map(k=>labels[k])],seasons.map(t=>'<tr>'+[t.id,t.start,t.end,t.observed?'พบ':'ยังไม่พบ',...keys.map(k=>flag(t.coverage?.[k]))].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));return;
 }
 if(['playerdirectory','playerprofile','lineuphistory','playercareer','performance'].includes(view)){showPlayerDirectory(view).catch(()=>{if(['playerdirectory','playerprofile','lineuphistory','playercareer','performance'].includes(view))$('bc-data').textContent='ตรวจคลังผู้เล่นไม่สำเร็จ';});return;}
 if(view==='profile'){showTeamProfile().catch(()=>{});return;}
 if(view==='teams'){
  if(selected.binding.provider==='API-Basketball'){showApiTeams().catch(()=>{});return;}
  $('bc-data').innerHTML=table(['Team ID ('+selected.binding.provider+')','ทีม','ข้อมูลที่พบ'],teamDirectory(rows).map(t=>'<tr><td>'+esc(t.id)+'</td><td>'+teamProfileButton(t)+'</td><td>'+esc(t.start)+'</td></tr>'));wireTeamProfiles();return;
 }
 if(view==='historyavailability'){showHistoryAvailability();return;}
 if(view==='historical'){showHistorical(team,opponent,scope,size,cutoff);return;}
 if(view==='analysis'){
  if(!team||scope==='h2h'&&(!opponent||opponent===team)){ $('bc-data').textContent='เลือกทีม A และเลือกคู่แข่งที่แตกต่างกันสำหรับ H2H';return }
  if(['home','away'].includes(scope)&&selected.binding.provider==='Scores24'){ $('bc-data').textContent='ต้นทาง Scores24 ยังไม่ยืนยันฝั่งเหย้า/เยือนในคลังนี้ เลือก Overall หรือ H2H ได้';return; }
  const h=history(rows,team,opponent,scope,size,cutoff);
  $('bc-data').innerHTML='<p>ย้อนหลัง '+size+' นัด · พบ '+h.matches+' นัด ในช่วงวันที่โหลด ก่อน '+esc(cutoff)+' เวลาไทย · ไม่ใช่ประวัติทั้งหมด</p>'+table(['นัด','ชนะ','แพ้','เสมอ','Win %','ได้เฉลี่ย','เสียเฉลี่ย'],['<tr>'+[h.matches,h.wins,h.losses,h.draws,fmt(h.winPct),fmt(h.pointsFor),fmt(h.pointsAgainst)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'])+matchTable(h.rows);return;
 }
 if(['players','lineups'].includes(view)&&selected.binding.provider==='API-Basketball'){showApiMatchPlayers(view).catch(()=>{if(['players','lineups'].includes(view))$('bc-data').textContent='อ่านคลังผู้เล่นไม่สำเร็จ';});return;}
 if(['players','lineups','teamstats','events'].includes(view)){if(selected.binding.provider!=='ESPN'){$('bc-data').textContent='ยังไม่มี Box Score / Player Stats / Lineups / Match Events ที่ตรวจสอบแล้วสำหรับแหล่งข้อมูลลีกนี้';return;}showBox(view).catch(()=>{$('bc-data').textContent='โหลด Box Score ไม่สำเร็จ'});return; }
 if(view==='standings'){
  if(selected.binding.provider==='API-Basketball'){const league=selected;showApiStandings().catch(()=>{if(view==='standings'&&selected===league&&!leagueLoading)$('bc-data').textContent='ไม่พบตารางลีกจากแหล่งข้อมูลนี้'});return;}
  const last=new Map();
  for(const r of rows)for(const i of [0,1]){const s=r.standings?.[i],id=String(i?r.bId:r.aId);const b=selected.binding,sourceOK=b.provider==='ESPN'?typeof s?.source==='string'&&s.source.startsWith('https://site.api.espn.com/apis/v2/sports/'+b.feed+'/standings?season='):s?.source==='https://scores24.live/en/basketball/l-'+b.leagueSlug+'/standings';if(s?.provider!==b.provider||s.teamId!==id||s.basis!=='latest_verified_table'||!Number.isFinite(s.rank)||s.rank<=0||!sourceOK||!Number.isFinite(Date.parse(s.checkedAt)))continue;const key=JSON.stringify([s.source,s.scope,id]);if(!last.has(key)||Date.parse(s.checkedAt)>Date.parse(last.get(key).checkedAt))last.set(key,{...s,name:i?r.b:r.a,match:r});}
  $('bc-data').innerHTML='<p>เฉพาะอันดับที่พบในแมตช์ช่วงที่โหลด ไม่ใช่ตารางครบทั้งลีก · แยกกลุ่มและฤดูกาล · เปิดรายละเอียดแมตช์เพื่อดูตารางลีกเดิม</p>'+table(['อันดับ','ทีม','กลุ่ม','ฤดูกาล','ชนะ','แพ้','วันที่ตรวจ','รายละเอียด'],[...last.values()].sort((a,b)=>String(a.scope).localeCompare(String(b.scope))||a.rank-b.rank).map(s=>'<tr>'+[s.rank,s.name,s.scope,s.seasonYear??s.season,s.wins,s.losses,s.checkedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'<td><a href="'+esc(link(s.match))+'">ตารางลีก</a></td></tr>'));return;
 }
 const dashboard=leagueDashboardRows(rows);
 if(view==='timeline'){showLeagueTimeline(dashboard);return;}
 if(view==='formtable'){showLeagueForm(size,cutoff);return;}
 if(view==='stages'){showLeagueStages();return;}
 if(view==='calendarstats'){showLeagueCalendar(cutoff);return;}
 if(view==='research'){showLeagueResearch(team,opponent,scope,size,cutoff);return;}
 if(view==='seasoncompare'){showLeagueSeasonCompare(cutoff);return;}
 if(view==='rankhistory'){showLeagueRankHistory(team,opponent,scope,size,cutoff);return;}
 if(view==='leagueperiods'){showLeaguePeriods(team,opponent,scope,size,cutoff);return;}
 if(view==='league'){
  const tiles=[['แมตช์ในคลัง',rows.length,'archive'],['ผลจบที่ตรวจสอบ',dashboard.results.length,'history'],['โปรแกรมล่วงหน้า',dashboard.upcoming.length,'upcoming'],['ทีมที่พบ',dashboard.teams,'teams'],['ผลที่มีคะแนนช่วง',dashboard.periods,'leagueperiods'],['ตารางคะแนน','เปิดดู','standings'],['คุณภาพข้อมูล','ตรวจสอบ','leaguequality']];
  $('bc-data').innerHTML='<p class="muted">ช่วงคลังที่โหลด '+esc(loadedRange?.from)+' ถึง '+esc(loadedRange?.to)+' · ไม่ใช่ยอดทั้งฤดูกาล</p><div class="bc-overview-grid">'+tiles.map(([label,count,target])=>'<button type="button" data-bc-quick="'+target+'"><small>'+esc(label)+'</small><strong>'+esc(count)+'</strong></button>').join('')+'</div><h3>ผลการแข่งขันล่าสุด (สูงสุด 5 นัด)</h3>'+ (dashboard.results.length?leagueResultsTable(dashboard.results.slice(0,5)):'<p class="muted">ยังไม่พบผลที่ยืนยันได้ในช่วงคลังนี้</p>')+'<button type="button" data-bc-quick="history">ผลการแข่งขันทั้งหมด</button><h3>โปรแกรมล่วงหน้า (สูงสุด 5 นัด)</h3>'+(dashboard.upcoming.length?matchTable(dashboard.upcoming.slice(0,5)):'<p class="muted">ยังไม่พบโปรแกรมที่ยืนยันได้ในช่วงคลังนี้</p>')+'<button type="button" data-bc-quick="upcoming">โปรแกรมทั้งหมด</button> <button type="button" data-bc-quick="timeline">Timeline</button>'+leagueScheduleSummary(dashboard.days);
  wireLeagueQuick();return;
 }
 let list=view==='upcoming'?dashboard.upcoming:view==='history'?dashboard.results:view==='daily'?rows.filter(r=>r.date===$('bc-cutoff').value):rows;
 page=Math.min(page,Math.max(0,Math.ceil(list.length/50)-1));
 const emptyNote=list.length?'':'<p class="muted">ไม่พบแมตช์ในข้อมูลที่โหลดตามตัวกรองนี้ · อาจยังไม่มีไฟล์หรือแหล่งข้อมูลไม่ครอบคลุม</p>';
 const extra=view==='archive'?'<p>แมตช์ทุกสถานะในคลังที่โหลด · ไม่จำกัดวันที่ Daily · แยกตามฤดูกาลที่เลือก</p>':view==='upcoming'?leagueScheduleSummary(dashboard.days):view==='history'?'<p class="muted">Q1–Q4 / H1–H2 / OT แสดงเฉพาะคะแนนช่วงที่ตรวจสอบผลรวมตรงกับ FT; — หมายถึงไม่พบข้อมูลหรือไม่ใช้รูปแบบนั้น</p>':'';
 $('bc-data').innerHTML=extra+emptyNote+'<button type="button" id="bc-match-export" '+(!list.length?'disabled':'')+'>Export CSV (ทุกหน้า)</button><p>พบ '+list.length+' นัด · แสดงไม่เกิน 50 นัดต่อหน้า</p>'+(view==='history'?leagueResultsTable(list.slice(page*50,page*50+50)):matchTable(list.slice(page*50,page*50+50)))+'<div class="bc-pages"><button id="bc-prev" '+(!page?'disabled':'')+'>ก่อนหน้า</button><span>'+Math.min(page+1,Math.max(1,Math.ceil(list.length/50)))+' / '+Math.max(1,Math.ceil(list.length/50))+'</span><button id="bc-next" '+((page+1)*50>=list.length?'disabled':'')+'>ถัดไป</button></div>';
 $('bc-match-export').onclick=()=>saveHistoryFile(leagueMatchCsv(selected,list),'text/csv;charset=utf-8','basketball-'+selected.id+'-'+view+'.csv');
 $('bc-prev').onclick=()=>{page--;render()};$('bc-next').onclick=()=>{page++;render()};
}
function showLeagueQuality(){
 const request=++boxRequest,league=selected,host=$('bc-data'),now=Date.now();
 if(!league){host.textContent='เลือกลีกก่อน';return;}
 const q=leagueArchiveQuality(rows,league,now),row=vs=>'<tr>'+vs.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 host.innerHTML='<h3>League Data Quality — '+esc(league.name)+'</h3><p>เฉพาะลีกและฤดูกาลที่เลือก · ไม่ใช่ Coverage ของการแข่งขันทั้งหมด · ไม่มีตัวหารแสดง —</p><div class="controls"><button data-bc-quick="modules" type="button">20 Modules</button><button data-bc-quick="prioritycolumns" type="button">Daily columns</button><button data-bc-quick="coverage" type="button">Global coverage / Hourly health</button><button data-bc-quick="historyavailability" type="button">Historical availability</button></div>'+
 (q?'<h4>Loaded archive</h4><p>ช่วง '+esc(loadedRange?.from)+' – '+esc(loadedRange?.to)+' · โหลดไฟล์ได้ '+loaded+' วัน · ไม่มีไฟล์/โหลดไม่ได้ '+failed+' วัน · ไม่ใช่จำนวนวันที่มีการแข่งขัน</p>'+table(['Observed','Excluded','Past','Past scheduled','Future scheduled','Future completed (review)'],[row([q.observed,q.rejected,q.past,q.scheduledPast,q.scheduledFuture,q.futureCompleted])])+table(['Metric','Eligible','Available','Missing','Observed %'],q.cells.map(c=>row([c.label,c.eligible,c.available,c.missing,fmt(c.pct)])))+'<p>ผลจบที่มี Quarter ยืนยัน '+q.quarters+' นัด · มีเฉพาะ Half '+q.halvesOnly+' นัด · ไม่ใช้เกมแบบ Half-only เป็น Quarter ที่ขาด</p>':'<p>ยังไม่ยืนยัน Source Mapping</p>')+'<div id="bc-league-hourly">กำลังตรวจรายงาน Hourly Health ที่บันทึกไว้…</div>';
 wireLeagueQuick();
 get('basketball-api/hourly-health.json').then(doc=>{
  if(request!==boxRequest||selected!==league||view!=='leaguequality')return;
  const data=hourlyLeagueRows(doc,leagues),target=$('bc-league-hourly');
  if(!data){target.textContent='ยังไม่มีรายงาน Hourly Health ที่ตรงกับ League Master';return;}
  const list=data.rows.filter(r=>r.id===league.id);
  target.innerHTML='<h4>Hourly column health — ลีกนี้</h4><p>รายงาน '+esc(data.checkedAt)+' · '+(data.fresh?'หลักฐานไม่เกิน 1 ชั่วโมง':'รายงานเก่าหรือยังไม่วัด — ไม่ยืนยันสถานะปัจจุบัน')+' · สถานะตามเวลาตรวจ ไม่ใช่การดึงข้อมูลสด · วันนี้และพรุ่งนี้</p>'+table(['Date','State at check','Observed matches','Measured columns','Unmeasured','Below target','Cells to target','Fresh odds A %','Fresh odds B %'],list.map(r=>row([r.date,r.status,r.observedMatches,r.measuredFields,r.unmeasuredFields,r.belowTargetFields,r.cellsToTarget,...['ราคา A ตรวจภายใน 1 ชม.','ราคา B ตรวจภายใน 1 ชม.'].map(k=>fmt(r.oddsFreshness.find(f=>f.name===k)?.pct))])));
 }).catch(()=>{if(request===boxRequest&&selected===league&&view==='leaguequality')$('bc-league-hourly').textContent='โหลดรายงาน Hourly Health ไม่สำเร็จ';});
}
function showLeagueResearch(team,opponent,scope,size,cutoff){
 const host=$('bc-data');
 if(!team){host.textContent='เลือกทีม A เพื่อวิเคราะห์ หรือเลือกทีม B เพิ่มเพื่อเปรียบเทียบ';return;}
 const overlayLoad=ensureRankOverlay();if(overlayLoad.started)overlayLoad.promise.then(()=>{if(view==='research')render();});
 const now=Date.now(),a=leagueResearchSample(rows,selected,team,opponent,scope,size,cutoff,now,rankOverlay);
 if(!a){host.textContent='ตัวกรองไม่รองรับ · H2H ต้องเลือกสองทีมต่างกัน · Scores24 ยังไม่ยืนยันเหย้า/เยือน';return;}
 const b=opponent&&opponent!==team?leagueResearchSample(rows,selected,opponent,team,scope,size,cutoff,now,rankOverlay):null;
 const names=teamDirectory(rows),name=id=>names.find(t=>t.id===id)?.name||id;
 const reports=[a,b].filter(Boolean),row=vs=>'<tr>'+vs.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>';
 const summary=r=>[name(r.team),r.matches+'/'+size,r.wins,r.losses,r.draws,fmt(r.winPct),fmt(r.pf.average),fmt(r.pa.average),fmt(r.margin.average),fmt(r.total.average),fmt(r.pf.sd),fmt(r.margin.sd)];
 host.innerHTML='<h3>Advanced Basketball Research</h3><p>ก่อน '+esc(cutoff)+' เวลาไทย · '+esc(scope.toUpperCase())+' · ย้อนหลัง '+size+' นัด · เฉพาะผลจบในคลังที่เลือก · ไม่ใช่การพยากรณ์ผล</p><p>SD คือส่วนเบี่ยงเบนมาตรฐานของตัวอย่างที่พบ (หารด้วย n) แสดงเมื่อมีอย่างน้อย 2 นัด · — คือไม่มีตัวอย่างหรือไม่รองรับ</p>'+table(['Team','Found / target','W','L','D','Win %','PF avg','PA avg','Margin avg','Total avg','PF SD','Margin SD'],reports.map(r=>row(summary(r))))+'<button type="button" id="bc-research-export" '+(!reports.some(r=>r.matches)?'disabled':'')+'>Export CSV รายแมตช์ A / B</button>';
 $('bc-research-export').onclick=()=>saveHistoryFile(leagueResearchCsv(selected,reports),'text/csv;charset=utf-8','basketball-'+selected.id+'-research-'+cutoff+'.csv');
 const splits=selected.binding.provider==='Scores24'?['overall']:['overall','home','away'];
 host.insertAdjacentHTML('beforeend','<h4>Overall / Home / Away comparison</h4><p>แต่ละ Scope เลือก '+size+' นัดล่าสุดแยกกัน จึงไม่ใช่การแบ่งตัวอย่างเดียวกัน · เหย้า/เยือนตามฝั่งต้นทาง ไม่ยืนยันสนามจริง</p>'+table(['Team','Scope','GP','W','L','D','Win %','PF','PA','Margin'],reports.flatMap(r=>splits.map(k=>{const h=leagueResearchSample(rows,selected,r.team,'',k,size,cutoff,now);return row([name(r.team),k,h.matches,h.wins,h.losses,h.draws,fmt(h.winPct),fmt(h.pf.average),fmt(h.pa.average),fmt(h.margin.average)]);}))));
 const metrics=['pf','pa','total','margin'];
 // Render each team independently so incomplete samples remain visible.
 for(const r of reports){
  const chart=performanceChart(r.games.slice().reverse().map(g=>({label:g.date,sample:1,bar:g.margin,line:g.total,barN:1,lineN:1})),name(r.team)+' · Margin / Total','Margin','Total points');
  const dist=(title,key)=>'<h4>'+title+'</h4>'+table(['Group','n','Share %','W','L','D','Win %','Margin avg'],r[key].map(g=>row([g.label,g.n,fmt(r.matches?100*g.n/r.matches:null),g.wins,g.losses,g.draws,fmt(g.winPct),fmt(g.margin)])));
  host.insertAdjacentHTML('beforeend','<section class="bc-tab-group"><h3>'+esc(name(r.team))+' · '+r.matches+' / '+size+' นัด</h3>'+chart+table(['Metric','n','Min','Average','Max','SD'],metrics.map(k=>{const v=r[k];return row([k.toUpperCase(),v.n,v.min,fmt(v.average),v.max,fmt(v.sd)]);}))+
   dist('การกระจายคะแนนรวม FT','totalBins')+dist('การกระจายผลต่างคะแนน (ทีม − คู่แข่ง)','marginBins')+
   '<p>อันดับก่อนแข่งเทียบเฉพาะตารางขอบเขตเดียวกันต่อแมตช์ · กลุ่มด้านล่างรวมตัวอย่างจากหลายช่วง/ตารางได้ ไม่ใช่อันดับโลก</p>'+dist('ผลงานตามอันดับคู่แข่ง','rankGroups')+
   '<h4>Comeback / Lost lead</h4><p>Comeback = ตามหลัง ณ จุดตรวจแล้วชนะ FT / นัดที่ตามหลัง · Lost lead = นำแล้วแพ้ FT / นัดที่นำ · ใช้คะแนนสะสมที่ตรวจสอบได้ ไม่ใช่คะแนน Q3 เดี่ยว</p>'+table(['Checkpoint','Verified n','Behind','Ahead','Tied','Comeback W','Comeback %','Lost lead L','Lost lead %'],r.checkpoints.map(c=>row([c.key==='half'?'Halftime':'After Q3',c.observed,c.behind,c.ahead,c.tied,c.comeback,fmt(c.comebackPct),c.blown,fmt(c.blownPct)])))+
   '<h4>Q1–Q4 / H1–H2 / OT</h4>'+table(['Period','n','W','L','Tie','Win %','PF avg','PA avg'],LEAGUE_PERIOD_KEYS.map(k=>{const p=r.periods[k];return row([k,p.observed,p.wins,p.losses,p.ties,fmt(p.winPct),fmt(p.pointsFor),fmt(p.pointsAgainst)]);}))+
   '<h4>รายละเอียดแมตช์</h4>'+table(['Date','Opponent','Home/Away','PF','PA','Margin','Result','HT margin','Q3 cumulative margin','Own rank','Opponent rank','Rank diff'],r.games.map(g=>row([g.date,g.opponent,g.orientation,g.pf,g.pa,g.margin,g.result,g.half,g.q3,g.ownRank,g.opponentRank,g.rankDifference])))+'</section>');
 }
}
function showLeagueStages(){
 const data=leagueStageInventory(rows,selected),host=$('bc-data');
 host.innerHTML='<h3>Competition Stage / Playoff Center</h3><p>แยกตามฤดูกาลและชื่อ Stage ที่ต้นทางระบุ · ไม่อนุมานสายการแข่งขัน ผู้ผ่านรอบ หรือ Best-of จากชื่อทีม · ตาราง Conference / Division ดูที่เมนูตารางคะแนน</p><button type="button" data-bc-quick="standings">เปิดตารางคะแนน / กลุ่ม</button>';
 wireLeagueQuick();
 if(!data.length){host.insertAdjacentHTML('beforeend','<p>ยังไม่พบแมตช์ในคลังที่เลือก</p>');return;}
 const summary=data.map(g=>'<tr>'+[g.season,g.stage,g.playoff?'ชื่อรอบ Playoff / Knockout':g.stage?'รอบที่ต้นทางระบุ':'ยังไม่ระบุรอบ',g.matches.length,g.completed,g.upcoming].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>');
 host.insertAdjacentHTML('beforeend',table(['Season','Native stage','Classification','Matches','Final','Upcoming'],summary)+'<div class="controls"><label>เลือกกลุ่ม<select id="bc-stage-group"></select></label><label>หน้า / 50 นัด<select id="bc-stage-page"></select></label><button id="bc-stage-export" type="button">Export CSV กลุ่มนี้</button></div><div id="bc-stage-matches"></div>');
 const picker=$('bc-stage-group'),pager=$('bc-stage-page');
 options(picker,data.map((g,i)=>({id:String(i),name:(g.season??'ไม่ทราบฤดูกาล')+' / '+(g.stage??'ไม่ระบุรอบ')+' · '+g.matches.length})));
 const draw=reset=>{
  const g=data[Number(picker.value)];if(!g)return;
  const pages=Math.max(1,Math.ceil(g.matches.length/50));
  options(pager,Array.from({length:pages},(_,i)=>({id:String(i),name:String(i+1)+' / '+pages})));if(reset)pager.value='0';
  const p=Number(pager.value)||0;$('bc-stage-matches').innerHTML=matchTable(g.matches.slice(p*50,p*50+50));
  $('bc-stage-export').onclick=()=>saveHistoryFile(leagueMatchCsv(selected,g.matches),'text/csv;charset=utf-8','basketball-'+selected.id+'-stage-'+picker.value+'.csv');
 };
 picker.onchange=()=>draw(true);pager.onchange=()=>draw(false);draw(true);
 if(data.every(g=>!g.stage))host.insertAdjacentHTML('beforeend','<p>ยังไม่มีชื่อรอบที่ยืนยันได้จากคลังของลีกนี้ จึงไม่สร้างตารางสายสมมติ</p>');
}
function showLeagueCalendar(cutoff){
 const host=$('bc-data');
 host.innerHTML='<h3>Weekly / Monthly Team Analytics</h3><p>ก่อน '+esc(cutoff)+' เวลาไทย · สัปดาห์จันทร์–อาทิตย์ · เดือนปฏิทิน · เฉพาะผลจบในช่วงคลังและฤดูกาลที่เลือก · ช่วงแรก/สุดท้ายอาจไม่เต็ม</p><div class="controls"><label>ช่วง<select id="bc-calendar-unit"><option value="week">รายสัปดาห์</option><option value="month">รายเดือน</option></select></label><label>เลือกช่วง<select id="bc-calendar-period"></select></label><label>ขั้นต่ำแมตช์<select id="bc-calendar-min"><option>1</option><option>3</option><option>5</option><option>10</option></select></label><button id="bc-calendar-export" type="button">Export CSV</button></div><div id="bc-calendar-summary"></div><div id="bc-calendar-detail"></div>';
 const unit=$('bc-calendar-unit'),picker=$('bc-calendar-period'),minimum=$('bc-calendar-min'),exporter=$('bc-calendar-export');let data=[];
 const draw=()=>{
  const p=data.find(x=>x.start===picker.value),target=$('bc-calendar-detail');exporter.disabled=!p;
  if(!p){target.textContent='ยังไม่มีผลจบที่ตรวจสอบได้';return;}
  const teams=p.teams.filter(t=>t.matches>=Number(minimum.value));
  target.innerHTML='<h4>'+esc(p.start+' – '+p.end)+'</h4><p>ทีมที่ผ่านขั้นต่ำ '+teams.length+' / '+p.teams.length+' · เรียง Win % แล้ว Margin · ไม่ใช่การจัดอันดับทางการ</p>'+table(['Team','GP','W','L','Win %','PF avg','PA avg','Margin','PF min','PF max'],teams.map(t=>'<tr><td>'+teamProfileButton(t)+'</td>'+[t.matches,t.wins,t.losses,fmt(t.winPct),fmt(t.pf),fmt(t.pa),fmt(t.margin),t.min,t.max].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
  const team=$('bc-team').value,series=data.slice().reverse().slice(-25).map(g=>({g,t:g.teams.find(t=>t.id===team)}));
  if(series.some(x=>x.t)){
   const name=series.slice().reverse().find(x=>x.t).t.name;
   target.insertAdjacentHTML('beforeend','<h4>'+esc(name)+' · แนวโน้มคะแนนเฉลี่ย / Win %</h4>'+performanceChart(series.map(({g,t})=>({label:g.start,sample:t?.matches??0,bar:t?.pf??null,line:t?.winPct??null,barN:t?.matches??0,lineN:t?.matches??0})),name,'PF avg','Win %',100)+table(['Period start','GP','PF min','PF avg','PF max','PA avg'],series.map(({g,t})=>'<tr>'+[g.start,t?.matches??0,t?.min,fmt(t?.pf),t?.max,fmt(t?.pa)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')));
  }
  wireTeamProfiles();exporter.onclick=()=>saveHistoryFile(leagueCalendarCsv(selected,{...p,teams}),'text/csv;charset=utf-8','basketball-'+selected.id+'-'+unit.value+'-'+p.start+'.csv');
 };
 const refresh=()=>{
  data=leagueCalendarPeriods(rows,selected,unit.value,cutoff);
  options(picker,data.map(p=>({id:p.start,name:p.start+' – '+p.end+' · '+p.matches+' นัด'})));
  $('bc-calendar-summary').innerHTML='<h4>League scoring / OT by period</h4><p>OT % = เกมที่มี OT ยืนยัน / เกมที่มีคะแนนช่วงยืนยัน ไม่ใช่สัดส่วนจากเกมทั้งหมด</p>'+table(['Start','End','Finals','Teams','Total min','Total avg','Total max','Verified periods','OT games','OT %','OT avg'],data.map(p=>'<tr>'+[p.start,p.end,p.matches,p.teams.length,p.min,fmt(p.average),p.max,p.verifiedPeriods,p.ot,fmt(p.otPct),fmt(p.otAverage)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));draw();
 };
 unit.onchange=refresh;picker.onchange=minimum.onchange=draw;refresh();
}
function showLeagueForm(size,cutoff){
 const scopes=selected.binding.provider==='Scores24'?['overall']:['overall','home','away'];
 $('bc-data').innerHTML='<h3>ตารางฟอร์มทีม — '+size+' นัดล่าสุด</h3><p>ก่อน '+esc(cutoff)+' · จัดลำดับเฉพาะทีมที่มีตัวอย่างครบ '+size+' นัด ตาม Win % แล้วผลต่างคะแนนเฉลี่ย · ทีมตัวอย่างไม่ครบไม่มีลำดับ · ไม่ใช่ตารางคะแนนทางการ</p>'+scopes.map(scope=>{
  const data=leagueFormTable(rows,selected,scope,size,cutoff);
  return '<h4>'+esc(scope.toUpperCase())+'</h4>'+(data?.length?table(['ลำดับฟอร์ม','ทีม','พบ / เป้า','W','L','D','Win %','PF avg','PA avg','Margin','Streak ในตัวอย่าง'],data.map(t=>'<tr><td>'+esc(t.position)+'</td><td>'+teamProfileButton(t)+'</td>'+[t.matches+'/'+size,t.wins,t.losses,t.draws,fmt(t.winPct),fmt(t.pf),fmt(t.pa),fmt(t.margin),t.streak.kind+t.streak.count].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')):'<p>ยังไม่พบผลจบในช่วงนี้</p>');
 }).join('')+(scopes.length===1?'<p>เหย้า/เยือนยังไม่ยืนยันจาก Scores24</p>':'');
 wireTeamProfiles();
}
function showLeagueSeasonCompare(cutoff){
 const choices=[...new Set(leagueAnalysisRows(allRows,selected,cutoff).map(seasonOf).filter(Boolean))].sort((a,b)=>b.localeCompare(a));
 $('bc-data').innerHTML='<h3>เปรียบเทียบฤดูกาลจากคลัง</h3><p>ใช้ทุกฤดูกาลที่มีผลจบในช่วงวันที่โหลด (ไม่จำกัดตามตัวกรอง Season ด้านบน) · จำนวนแมตช์อาจไม่เท่ากัน · ไม่ใช่สถิติครบทั้งฤดูกาล · ไม่เทียบอันดับทางการข้ามกลุ่ม</p>';
 if(choices.length<2){$('bc-data').insertAdjacentHTML('beforeend','<p>ยังไม่พบสองฤดูกาลที่ยืนยันได้ ลองขยายช่วงวันที่โหลด</p>');return;}
 $('bc-data').insertAdjacentHTML('beforeend','<div class="controls"><label>ฤดูกาล A<select id="bc-season-a"></select></label><label>ฤดูกาล B<select id="bc-season-b"></select></label></div><div id="bc-season-comparison"></div>');
 const a=$('bc-season-a'),b=$('bc-season-b');options(a,choices);options(b,choices);a.value=choices[0];b.value=choices[1];
 const draw=()=>{
  const r=leagueSeasonCompare(allRows,selected,a.value,b.value,cutoff),host=$('bc-season-comparison');
  if(!r){host.textContent='เลือกสองฤดูกาลที่แตกต่างกัน';return;}
  const metrics=[['แมตช์',r.left.matches,r.right.matches],['ทีมที่พบ',r.left.teams,r.right.teams],['คะแนนรวมเฉลี่ย',fmt(r.left.average),fmt(r.right.average)],['แมตช์มีคะแนนช่วงยืนยัน',r.left.periods,r.right.periods]];
  host.innerHTML=table(['Metric',r.a,r.b],metrics.map(v=>'<tr>'+v.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'))+'<h4>ทีมที่มีรหัสและชื่อตรงกันทั้งสองฤดูกาล</h4><p>ผลต่าง Win % เป็น percentage points (A − B) · แสดงจำนวนตัวอย่างทั้งสองฝั่ง</p>'+(r.teams.length?table(['ทีม','GP A','W A','L A','Win % A','GP B','W B','L B','Win % B','Δ Win pp'],r.teams.map(t=>'<tr>'+[t.name,t.a.matches,t.a.wins,t.a.losses,fmt(t.a.winPct),t.b.matches,t.b.wins,t.b.losses,fmt(t.b.winPct),fmt(t.winChange)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>')):'<p>ยังไม่มีทีมที่จับคู่ด้วยรหัสและชื่อเดียวกันได้</p>');
 };
 a.onchange=b.onchange=draw;draw();
}
function showLeagueRankHistory(team,opponent,scope,size,cutoff){
 if(!team){$('bc-data').textContent='เลือกทีม A เพื่อดูอันดับย้อนหลัง ไม่จำเป็นต้องเลือกทีม B ยกเว้น H2H';return;}
 const overlayLoad=ensureRankOverlay();if(overlayLoad.started)overlayLoad.promise.then(()=>{if(view==='rankhistory')render();});
 const points=leagueTeamRankTrend(rows,selected,team,opponent,scope,size,cutoff,Date.now(),rankOverlay);
 if(!points){$('bc-data').textContent='ขอบเขตไม่รองรับหรือเลือกตัวกรองไม่ครบ';return;}
 const name=teamDirectory(rows).find(t=>t.id===team)?.name||team,svg=rankTrendSvg(points,name,false),odds=rankTrendSvg(points,name,true);
 const own=points.filter(p=>p.ownRank!=null).length,opp=points.filter(p=>p.opponentRank!=null).length,diff=points.filter(p=>p.rankDifference!=null).length;
 $('bc-data').innerHTML='<h3>'+esc(name)+' · อันดับก่อนแข่ง</h3><p>พบ '+points.length+' / '+size+' นัด · อันดับทีม '+own+' · อันดับคู่แข่ง '+opp+' · ผลต่างที่เทียบได้ '+diff+' · ก่อน '+esc(cutoff)+'</p><p class="muted">อันดับ 1 ดีที่สุด · ผลต่าง = อันดับคู่แข่ง − อันดับทีม · เทียบเฉพาะขอบเขตเดียวกัน · ไม่ใช้ตารางล่าสุดย้อนหลัง</p>'+(svg?'<div class="bc-scroll">'+svg+'</div>':'<p>ยังไม่มีหลักฐานอันดับก่อนแข่ง</p>')+(odds?'<div class="bc-scroll">'+odds+'</div>':'<p>ยังไม่มีราคาก่อนแข่งที่ยืนยันได้</p>')+table(['วันที่','คู่แข่ง','PF','PA','อันดับทีม','อันดับคู่แข่ง','ผลต่าง','ตรวจอันดับทีม','ตรวจอันดับคู่แข่ง'],points.map(p=>'<tr>'+[p.date,p.opponent,p.pf,p.pa,p.ownRank,p.opponentRank,p.rankDifference,p.ownRankCheckedAt,p.opponentRankCheckedAt].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'))+'<button id="bc-rank-export" type="button" '+(!points.length?'disabled':'')+'>Export CSV</button>';
 $('bc-rank-export').onclick=()=>saveHistoryFile(historicalCsv(name,'',{scope,cutoff,a:{trend:points},b:{trend:[]}}),'text/csv;charset=utf-8','basketball-'+selected.id+'-'+team+'-rank-history.csv');
}
function showLeagueTimeline(dashboard){
 const days=dashboard.days;
 if(!days.length){$('bc-data').textContent='ยังไม่พบโปรแกรมล่วงหน้าที่ตรวจสอบได้ในช่วงคลังนี้';return;}
 if(!days.some(d=>d.date===timelineDay))timelineDay=days[0].date;
 $('bc-data').innerHTML='<h3>League Timeline — เวลาไทย</h3><p class="muted">แกน X คือชั่วโมงเริ่มการแข่งขัน 00:00–23:59 · แกน Y คือจำนวนคู่ที่เริ่มในชั่วโมงนั้น ไม่ใช่ระยะเวลาแข่งขัน</p><label>วันที่มีโปรแกรม <select id="bc-timeline-day"></select></label><div id="bc-timeline-chart"></div>'+leagueScheduleSummary(days);
 const sel=$('bc-timeline-day');options(sel,days.map(d=>({id:d.date,name:d.date+' · '+d.count+' นัด'})));sel.value=timelineDay;
 const draw=()=>{
  timelineDay=sel.value;const data=leagueTimeline(rows,timelineDay);
  if(!data)return;
  const max=Math.max(1,...data.bins.map(b=>b.count));
  const svg='<svg class="bc-timeline-svg" viewBox="0 0 1040 240" role="img" aria-label="จำนวนแมตช์ตามชั่วโมง เวลาไทย"><line x1="48" y1="196" x2="1008" y2="196" stroke="#64748b"/><line x1="48" y1="30" x2="48" y2="196" stroke="#64748b"/><text x="43" y="30" text-anchor="end" font-size="12">'+max+'</text><text x="43" y="196" text-anchor="end" font-size="12">0</text>'+data.bins.map(b=>{
   const x=48+b.hour*40,h=155*b.count/max;
   return '<g><title>'+esc(String(b.hour).padStart(2,'0')+':00 · '+b.count+' นัด')+'</title><rect x="'+(x+5)+'" y="'+(196-h)+'" width="30" height="'+h+'" rx="3" fill="#2563eb"/>'+(b.count?'<text x="'+(x+20)+'" y="'+(190-h)+'" text-anchor="middle" font-size="13" font-weight="700">'+b.count+'</text>':'')+'<text x="'+(x+20)+'" y="216" text-anchor="middle" font-size="12">'+String(b.hour).padStart(2,'0')+'</text></g>';
  }).join('')+'<text x="528" y="235" text-anchor="middle" font-size="12">Hour (ICT)</text></svg>';
  const matches=data.bins.flatMap(b=>b.matches);
  $('bc-timeline-chart').innerHTML='<p>พบ '+data.total+' นัดในวันที่เลือก</p><div class="bc-scroll">'+svg+'</div>'+matchTable(matches)+'<button type="button" id="bc-timeline-export" '+(!matches.length?'disabled':'')+'>Export CSV วันที่เลือก</button>';
  $('bc-timeline-export').onclick=()=>saveHistoryFile(leagueMatchCsv(selected,matches),'text/csv;charset=utf-8','basketball-'+selected.id+'-timeline-'+timelineDay+'.csv');
 };
 sel.onchange=draw;draw();
}
function showLeaguePeriods(team,opponent,scope,size,cutoff){
 const report=leaguePeriodSummary(rows),p=report.periods,max=Math.max(1,...p.map(x=>x.average??0));
 const chart='<div class="bc-period-chart">'+p.map(x=>'<div class="bc-period-row"><b>'+x.period+'</b><div class="bc-period-track">'+(x.average===null?'': '<span style="width:'+(100*x.average/max)+'%"></span>')+'</div><strong>'+esc(fmt(x.average))+'</strong><small>n='+x.observed+'</small></div>').join('')+'</div>';
 $('bc-data').innerHTML='<h3>คะแนนเฉลี่ยรวมสองทีม แยกช่วงการแข่งขัน</h3><p>ผลจบที่ตรวจสอบ '+report.matches+' นัด · มีคะแนนช่วงที่ยืนยัน '+report.verified+' นัด · เฉพาะคลังและฤดูกาลที่เลือก</p><p class="muted">แต่ละช่วงใช้จำนวนตัวอย่างของช่วงนั้น · OT เฉพาะเกมที่มี OT ยืนยัน · — ไม่ใช่ 0</p>'+chart+table(['ช่วง','จำนวนตัวอย่าง','คะแนนรวมเฉลี่ย'],p.map(x=>'<tr>'+[x.period,x.observed,fmt(x.average)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
 if(!team){$('bc-data').insertAdjacentHTML('beforeend','<p>เลือกทีม A ด้านบนเพื่อดูคะแนนได้/เสีย และฟอร์มเหย้า/เยือน</p>');return;}
 if(!dateOk(cutoff)||!HISTORY_WINDOWS.includes(size)||scope==='h2h'&&(!opponent||opponent===team)||['home','away'].includes(scope)&&selected.binding.provider==='Scores24'){
  $('bc-data').insertAdjacentHTML('beforeend','<p>ตัวกรองทีมไม่รองรับหรือยังเลือกไม่ครบ · Scores24 ยังไม่ยืนยันเหย้า/เยือน</p>');return;
 }
 const h=history(rows,team,opponent,scope,size,cutoff),periods=historyPeriods(h.rows,team);
 const name=teamDirectory(rows).find(t=>t.id===team)?.name||team;
 const scopes=selected.binding.provider==='Scores24'?['overall']:['overall','home','away'];
 $('bc-data').insertAdjacentHTML('beforeend','<h3>'+esc(name)+' · '+esc(scope)+' · '+size+' นัด</h3><p>ก่อน '+esc(cutoff)+' · พบ '+h.matches+' นัด</p>'+table(['ช่วง','ตัวอย่าง','ชนะ','แพ้','เสมอ','ได้เฉลี่ย','เสียเฉลี่ย','Win %'],LEAGUE_PERIOD_KEYS.map(k=>{const v=periods[k];return '<tr>'+[k,v.observed,v.wins,v.losses,v.ties,fmt(v.pointsFor),fmt(v.pointsAgainst),fmt(v.winPct)].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>';}))+'<h3>ฟอร์ม Overall / Home / Away</h3>'+table(['Scope','ย้อนหลัง','พบ','W','L','Win %','PF','PA'],scopes.flatMap(k=>HISTORY_WINDOWS.map(n=>{const v=history(rows,team,'',k,n,cutoff);return '<tr>'+[k,n,v.matches,v.wins,v.losses,fmt(v.winPct),fmt(v.pointsFor),fmt(v.pointsAgainst)].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>';})))+(selected.binding.provider==='Scores24'?'<p>ไม่แสดงเหย้า/เยือน เพราะยังไม่ยืนยันฝั่งจากต้นทาง</p>':''));
}
function wireLeagueQuick(){
 $('bc-data').querySelectorAll('[data-bc-quick]').forEach(b=>b.onclick=()=>document.querySelector('[data-bc-view="'+b.dataset.bcQuick+'"]')?.click());
}
function leagueScheduleSummary(days){
 if(!days.length)return '';
 const clock=v=>new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(v));
 return '<h3>ช่วงเวลาเริ่มแข่งขันรายวัน (เวลาไทย)</h3><p class="muted">เวลาแรกและสุดท้ายเป็นเวลาเริ่มตามโปรแกรม ไม่ใช่เวลาจบการแข่งขัน</p>'+table(['วันที่','จำนวนแมตช์','เริ่มคู่แรก','เริ่มคู่สุดท้าย'],days.map(d=>'<tr>'+[d.date,d.count,clock(d.first),clock(d.last)].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>'));
}
function leagueResultsTable(list){
 const keys=['Q1','Q2','Q3','Q4','H1','H2','OT'],pair=v=>Array.isArray(v)?v.join(' : '):'—';
 return table(['วัน / เวลาไทย','ทีม A','ทีม B',...keys,'FT','รายละเอียด'],list.map(r=>{
  const periods=verifiedPeriods(r),score=final(r);
  return '<tr><td>'+esc(r.date+' '+(r.time||''))+'</td><td class="'+(r.winner===1?'bc-result-win':r.winner===2?'bc-result-loss':'')+'">'+esc(r.a)+'</td><td class="'+(r.winner===2?'bc-result-win':r.winner===1?'bc-result-loss':'')+'">'+esc(r.b)+'</td>'+keys.map(k=>'<td>'+esc(pair(periods?.[k]))+'</td>').join('')+'<td><b>'+esc(pair(score))+'</b></td><td>'+leagueMatchLink(r)+'</td></tr>';
 }));
}
function leagueMatchLink(r){return r.provider==='API-Basketball'?'Source ID '+esc(r.sourceMatchId)+' · <a href="sports.html?sport=basketball&amp;date='+esc(r.date)+'">Daily Source Board</a>':'<a href="'+esc(link(r))+'">Match / Form / H2H</a>';}
function matchTable(list){return table(['วัน / เวลาไทย','ทีม A','ทีม B','FT / Live','สถานะ','รายละเอียด'],list.map(r=>'<tr>'+[r.date+' '+(r.time||''),r.a,r.b,Array.isArray(r.score)?r.score.map(v=>v??'—').join(' : '):'—',r.status].map(v=>'<td>'+esc(v)+'</td>').join('')+'<td>'+(r.provider==='API-Basketball'?'Source ID '+esc(r.sourceMatchId)+' · <a href="sports.html?sport=basketball&amp;date='+esc(r.date)+'">Daily Source Board</a>':'<a href="'+esc(link(r))+'">Match / Form / H2H</a>')+'</td></tr>'));}
async function loadLeague(preferredSeason=$('bc-season').value){
 const n=++epoch;leagueLoading=true;leagueLoadError='';loadedRange=null;timelineDay='';page=0;const collected=[],started=performance.now(),beforeCache=dataCache.stats();leagueLoadMetrics=null;playerId='';playerMatchId='';playerSearch='';rows=[];allRows=[];seasons=seasonChoices(selected,[],catalogue);options($('bc-season'),seasons,'ทุกฤดูกาล');$('bc-season').value='';loaded=failed=0;scopeDates=[];populateTeams();render();
 if(!sourceScope(selected)){leagueLoading=false;render();return;}
 const a=$('bc-from').value,b=$('bc-to').value;
 const league=selected,apiOnly=league.binding.provider==='API-Basketball';
 const manifest=apiOnly?readiness?.archiveDates?.api:Object.keys(index?.sports?.basketball?.dates||{});
 const plan=archiveRangePlan(a,b,manifest);
 if(!plan){leagueLoading=false;leagueLoadError='เลือกช่วงวันที่ให้ถูกต้อง ไม่เกิน 366 วัน แล้วกดโหลดช่วงวันที่';render();return;}
 // When an archive manifest is unavailable, retain the old bounded discovery
 // limit instead of probing hundreds of missing paths.
 if(plan.dates===null&&plan.days>45){leagueLoading=false;leagueLoadError='ยังไม่มีรายการวันที่ของคลังสำหรับโหลดเกิน 45 วัน';render();return;}
 loadedRange={from:a,to:b};
 const dates=plan.dates??Array.from({length:plan.days},(_,i)=>shift(a,i));scopeDates=dates;failed=plan.days-dates.length;
 $('bc-data').textContent='กำลังโหลดคลังการแข่งขัน…';
 for(let i=0;i<dates.length;i+=4){
  const result=await Promise.all(dates.slice(i,i+4).map(async d=>{try{const doc=await get((apiOnly?'basketball-api/':'sports-daily/basketball/')+d+'.json.gz');if(doc?.sport!=='basketball'||doc.date!==d||!Array.isArray(doc.matches)||apiOnly&&(doc.provider!=='API-Basketball'||doc.source!==API_SOURCE||doc.sourceOnly!==true))throw Error('wrong board');return {ok:true,rows:leagueRows(doc,league,d)}}catch{return {ok:false,rows:[]}}}));
  if(n!==epoch)return;
  for(const r of result){if(r.ok)loaded++;else failed++;collected.push(...r.rows)}
  $('bc-data').textContent='ตรวจคลังแล้ว '+Math.min(i+4,dates.length)+' / '+dates.length+' ไฟล์';
 }
 const counts=new Map();for(const r of collected)counts.set(r.id,(counts.get(r.id)||0)+1);
 rows=collected.filter(r=>counts.get(r.id)===1).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 const afterCache=dataCache.stats();leagueLoadMetrics={leagueId:league.id,elapsedMs:Math.round(performance.now()-started),files:dates.length,requests:afterCache.requests-beforeCache.requests,loads:afterCache.loads-beforeCache.loads,hits:afterCache.hits-beforeCache.hits,joined:afterCache.joined-beforeCache.joined,errors:afterCache.errors-beforeCache.errors};
 allRows=rows;seasons=seasonChoices(league,allRows,catalogue);options($('bc-season'),seasons,'ทุกฤดูกาล');$('bc-season').value=seasons.some(t=>t.id===preferredSeason)?preferredSeason:'';leagueLoading=false;applySeason();
}
async function start(){
 const [master,idx,report,apiCatalogue]=await Promise.all([get('basketball-api/league-master-priority-a.json'),get('sports-daily/index.json'),get('basketball-api/league-readiness.json').catch(()=>null),get('basketball-api/leagues.json.gz').catch(()=>null)]);catalogue=apiCatalogue;if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length)throw Error('League Master ไม่ถูกต้อง');
 leagues=master.leagues;index=idx;
 if(report?.schema===1&&report.sport==='basketball'&&report.basis==='retained_native_fixture_observations_not_worldwide_coverage'&&dateOk(report.from)&&dateOk(report.to)&&Number.isFinite(Date.parse(report.checkedAt))&&Date.parse(report.checkedAt)<=Date.now()&&Array.isArray(report.leagues)&&report.leagues.length===leagues.length&&new Set(report.leagues.map(l=>l?.id)).size===leagues.length&&leagues.every(l=>report.leagues.some(x=>x.id===l.id&&x.provider===(sourceScope(l)?.provider??null)&&x.mappingStatus===l.status))){readiness=report;for(const l of report.leagues)readinessById.set(l.id,l);}
 $('bc-observed').textContent=readiness?String(readiness.leagues.filter(l=>l.status==='observed_matches').length):'—';
 $('bc-catalogue-only').textContent=leagues.filter(l=>l.status==='catalogue_scope_only').length;
 $('bc-total').textContent=leagues.length;$('bc-men').textContent=leagues.filter(l=>l.gender==='men').length;$('bc-women').textContent=leagues.filter(l=>l.gender==='women').length;$('bc-bound').textContent=leagues.filter(l=>l.binding).length;
 options($('bc-region'),[...new Set(leagues.map(l=>l.region))],'ทุกทวีป');$('bc-from').value=shift(today(),-30);$('bc-to').value=shift(today(),7);$('bc-cutoff').value=today();
 for(const k of ['region','country','gender','search','mapping'])$('bc-'+k).addEventListener(k==='search'?'input':'change',filterCatalog);
 for(const k of ['team','opponent','split','window','cutoff'])$('bc-'+k).addEventListener('change',()=>{page=0;render()});
 $('bc-season').onchange=applySeason;
 $('bc-range-preset').onchange=()=>{
  const choice=$('bc-range-preset').value,t=today();
  if(choice==='all'){
   const list=selected?.binding?.provider==='API-Basketball'?readiness?.archiveDates?.api:Object.keys(index?.sports?.basketball?.dates||{});
   const dates=Array.isArray(list)?[...new Set(list.filter(dateOk))].sort():[];
   if(!dates.length){$('bc-data').textContent='ยังไม่พบรายการวันที่ของคลัง';return;}
   const end=dates.at(-1);$('bc-to').value=end;$('bc-from').value=dates[0]<shift(end,-365)?shift(end,-365):dates[0];
  }else{const range=leagueDatePreset(choice,t);if(range){$('bc-from').value=range.from;$('bc-to').value=range.to;}}
 };
 const cacheHealth=document.createElement('p');cacheHealth.id='bc-cache-health';cacheHealth.className='muted';$('bc-scope').after(cacheHealth);
 const moduleTab=document.createElement('button');moduleTab.type='button';moduleTab.dataset.bcView='modules';moduleTab.setAttribute('aria-pressed','false');moduleTab.textContent='20 Modules';document.querySelector('[data-bc-view="coverage"]').before(moduleTab);
 $('bc-reload').onclick=()=>{dataCache.clear();clearRankOverlay();loadLeague()};document.querySelectorAll('[data-bc-view]').forEach(b=>b.onclick=()=>{view=b.dataset.bcView;page=0;document.querySelectorAll('[data-bc-view]').forEach(v=>v.setAttribute('aria-pressed',String(v===b)));render()});
 const params=new URLSearchParams(location.search),leagueParam=params.get('league'),viewParam=params.get('view');
 selected=leagues.find(l=>l.id===leagueParam)||leagues.find(l=>l.id==='BB0001')||leagues[0];
 if([...document.querySelectorAll('[data-bc-view]')].some(b=>b.dataset.bcView===viewParam))view=viewParam;
 document.querySelectorAll('[data-bc-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.bcView===view)));
 filterCatalog();await loadLeague();
}
start().catch(e=>{$('bc-data').textContent='โหลดข้อมูลไม่สำเร็จ: '+e.message});
})();