'use strict';
// node scripts/build_team_historical_ranks.cjs [--write] [--root dist]
const sports=['football','basketball','volleyball'];
const time=v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(v)?Date.parse(v):NaN;
const known=v=>v!=null&&!['','0','-1','-2','None'].includes(String(v));
function identity(r){
 if(!r||r.sourceConflicts||r.kickoffConfirmed===false||!Number.isFinite(time(r.start))||!known(r.id)||!known(r.aId)||!known(r.bId)||String(r.aId)===String(r.bId)||!r.provider||!r.competition||!r.date)return null;
 return JSON.stringify([String(r.id),r.provider,String(r.aId),String(r.bId),r.start,r.date,r.competition,r.country??null,r.gender??null,r.discipline??null]);
}
function validRank(s,start){
 if(!s||!Number.isSafeInteger(s.rank)||s.rank<1||!s.provider||!s.source||!s.season||!(s.league||s.scope))return false;
 const at=time(s.checkedAt),effective=s.effectiveAt==null?at:time(s.effectiveAt);
 return Number.isFinite(at)&&Number.isFinite(effective)&&effective<=at&&at<start;
}
// Reuse the existing ESPN archive's explicitly bound pre-kickoff evidence.
 // Limit age to 24 hours for this overlay; older observations are not treated as match-day ranks.
function retainedFootballRanks(r){
 const p=r?.preKickoffRanks,k=p?.tableKey;
 if(!identity(r)||r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(String(r.id))||p?.basis!=='observed_pre_kickoff'||p.matchId!==r.id||p.start!==r.start||typeof k!=='string'||!/^ESPN\|soccer\/[a-zA-Z0-9._-]+\|\d{4}$/.test(k))return [];
 const keys=[...new Set((Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(v=>typeof v==='string'&&/^ESPN\|soccer\/[a-zA-Z0-9._-]+\|\d{4}$/.test(v)))];
 const ids=[String(r.aId),String(r.bId)],at=time(p.checkedAt),kick=time(r.start);
 if(keys.length!==1||keys[0]!==k||!Array.isArray(p.teamIds)||p.teamIds.length!==2||ids.some((id,i)=>! /^[1-9]\d*$/.test(id)||id!==String(p.teamIds[i]))||!Number.isFinite(at)||at>=kick||kick-at>86400000||!p.scope||!p.season||!Array.isArray(p.ranks)||p.ranks.length!==2||p.ranks[0]===p.ranks[1])return [];
 const pair=p.ranks.map(rank=>({rank,provider:'ESPN',source:p.source,league:k,scope:p.scope,season:p.season,checkedAt:p.checkedAt}));
 return pair.every(v=>validRank(v,kick))?pair:[];
}
function selectRank(candidates,start){
 const valid=candidates.filter(s=>validRank(s,start)).sort((a,b)=>time(b.checkedAt)-time(a.checkedAt));
 if(!valid.length)return null;
 const best=valid[0],scope=s=>JSON.stringify([s.provider,s.league??null,s.scope??null,s.season,s.group??null,s.conference??null,s.split??null]);
 if(valid.some(s=>time(s.checkedAt)===time(best.checkedAt)&&(s.rank!==best.rank||scope(s)!==scope(best))))return null;
 return Object.fromEntries(['rank','provider','source','season','league','scope','group','conference','split','checkedAt','effectiveAt'].filter(k=>best[k]!=null).map(k=>[k,best[k]]));
}

function prePrices(r){
 const p=r.priceInfo,start=time(r.start),at=time(p?.checkedAt),phase=String(p?.phase||'').toLowerCase();
 return !r.sourceConflicts&&r.kickoffConfirmed!==false&&p&&Number.isFinite(start)&&Number.isFinite(at)&&at<start&&p.inPlay!==true&&!['live','inplay','in_play'].includes(phase)&&(p.inPlay===false||['prematch','pre_match','pregame','open','opening','close','closing'].includes(phase))&&Array.isArray(r.prices)&&r.prices.length===2&&r.prices.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1);
}
// Recover archived paired observations only with exact match and side binding.
function boundPrematchQuotes(r,state,sport){
 if(!identity(r))return [];
 const key=String(r.id),start=time(r.start),out=[];
 const quotes=[...(Array.isArray(r.priceQuotes)?r.priceQuotes:[]),...(Array.isArray(state?.offers?.[key])?state.offers[key]:[])];
 for(const q of quotes){
  if(!q||q.identityVerified!==true||q.sourceConflicts||q.conflict||q.inPlay===true||q.sameBookmaker!==true||q.market!=='match_winner'||q.dailyArchiveBridge===true||q.observationBasis==='archive_verified_pair'||typeof q.source!=='string'||!q.source.startsWith('https://')||!q.provider)continue;
  const b=q.rowBinding;
  if(!b||typeof b!=='object'||!['id','provider','aId','bId','start'].every(k=>b[k]!=null&&String(b[k])===String(r[k])))continue;
  const at=time(q.checkedAt),phase=String(q.phase||'').toLowerCase(),stage=String(q.stage||'').toLowerCase();
  const pre=['prematch','pre_match','pregame','open','opening','close','closing'];
  if(!Number.isFinite(at)||at>=start||['live','inplay','in_play','completed','finished','postmatch','post_match'].some(v=>v===phase||v===stage))continue;
  if(!pre.includes(phase)&&!(phase==='source_display'&&(q.inPlay===false||pre.includes(stage))))continue;
  if(q.quotedAt!=null&&(!Number.isFinite(time(q.quotedAt))||time(q.quotedAt)>at))continue;
  if(q.provider==='Scores24'){
   const ids=Array.isArray(q.teamIds)?q.teamIds.map(String):[],original=Array.isArray(q.sourceTeamIds)?q.sourceTeamIds.map(String):[];
   if(!known(q.sourceMatchId)||ids.length!==2||ids[0]===ids[1]||original.length!==2||!ids.every(v=>known(v)&&original.includes(v)))continue;
   const native=r.provider==='Scores24'&&key==='scores24-'+sport+'-'+String(q.sourceMatchId)&&ids[0]===String(r.aId)&&ids[1]===String(r.bId);
   const context=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).some(c=>c?.provider==='Scores24'&&String(c.providerMatchId)===String(q.sourceMatchId)&&Array.isArray(c.teamIds)&&c.teamIds.length===2&&c.teamIds.every((v,i)=>String(v)===ids[i])&&Array.isArray(c.sourceTeamIds)&&c.sourceTeamIds.length===2&&c.sourceTeamIds.every((v,i)=>String(v)===original[i]));
   if(!native&&!context)continue;
  }
  const sides=q.sides;
  if(!Array.isArray(sides)||sides.length!==2||sides.some(v=>!v||typeof v.price!=='number'||!Number.isFinite(v.price)||v.price<=1||typeof v.bookmaker!=='string'||!v.bookmaker.trim())||sides[0].bookmaker.trim().toLowerCase()!==sides[1].bookmaker.trim().toLowerCase())continue;
  const row={start:r.start,prices:sides.map(v=>v.price),priceInfo:{...q,...(pre.includes(phase)?{}:{inPlay:false}),recoveryBasis:'bound_archived_prematch_quote'}};
  if(prePrices(row))out.push(row);
 }
 return out;
}
function selectPreMatchPrices(rows,start){
 const candidates=rows.filter(r=>r&&r.start===start&&prePrices(r)).sort((a,b)=>time(b.priceInfo.checkedAt)-time(a.priceInfo.checkedAt));
 const best=candidates[0];if(!best)return null;
 if(candidates.some(r=>time(r.priceInfo.checkedAt)===time(best.priceInfo.checkedAt)&&r.prices.some((v,i)=>v!==best.prices[i])))return null;
 return {prices:[...best.prices],priceInfo:{...best.priceInfo},start};
}
function coverageReport(completed,ids,index,cohortLabels=null,freezeLabels=false,countsOnly=false){
 const byGroup=new Map(),byId=new Map(),recovery=[];
 for(const r of completed){
  const id=String(r.id),rs=byId.get(id)||[];rs.push(r);byId.set(id,rs);
 }
 const clean=v=>v==null||String(v).trim()===''?'Unknown':String(v);
 const newCounts=()=>({completed:0,rankA:0,rankB:0,both:0,unbound:0,missingA:0,missingB:0,preOddsAB:0,comparableRanks:0,chartReady:0});
 const total=newCounts();
 const recoveryPriority=new Map();
 function add(c,rankA,rankB,unbound,odds,comparable){
  c.completed++;if(rankA)c.rankA++;else c.missingA++;if(rankB)c.rankB++;else c.missingB++;
  if(rankA&&rankB)c.both++;if(comparable)c.comparableRanks++;if(comparable&&odds)c.chartReady++;if(unbound)c.unbound++;if(odds)c.preOddsAB++;
 }
 for(const [id,rs] of byId){
  const r=rs[0],key=identity(r),keys=new Set(rs.map(identity));
  const unbound=!key||keys.size!==1||ids.get(id)?.size!==1;
  const e=unbound?null:index.get(key),a=e?.ranks?.[0],b=e?.ranks?.[1];
  const seasons=new Set([a?.season,b?.season].filter(v=>v!=null).map(String));
  // A calendar year is not a league season; do not infer it from match date.
  const season=r.season!=null?clean(r.season):seasons.size===1?clean([...seasons][0]):'Unknown';
  const country=clean(r.country),competition=clean(r.competition),gender=clean(r.gender);
  const inferred=unbound&&keys.size!==1?['Unknown','Conflicting match identity','Unknown','Unknown']:[country,competition,gender,season];
  const label=freezeLabels?(cohortLabels?.get(id)||inferred):inferred;
  if(cohortLabels&&!freezeLabels)cohortLabels.set(id,label);
  const gk=JSON.stringify(label);
  if(!byGroup.has(gk))byGroup.set(gk,{country:label[0],competition:label[1],gender:label[2],season:label[3],...newCounts()});
  const odds=!unbound&&!!e?.prematch;
  const scope=s=>JSON.stringify([s.provider,s.season,s.league??null,s.scope??null,s.group??null,s.conference??null,s.split??null]);
  const comparable=!!a&&!!b&&scope(a)===scope(b);
  add(total,!!a,!!b,unbound,odds,comparable);add(byGroup.get(gk),!!a,!!b,unbound,odds,comparable);
  if(!countsOnly&&(!comparable||!odds)){
   const reasons=[];
   if(unbound)reasons.push('identity_review');
   else{
    if(!a)reasons.push('missing_rank_a');
    if(!b)reasons.push('missing_rank_b');
    if(a&&b&&!comparable)reasons.push('rank_scope_review');
    if(!odds)reasons.push('missing_prematch_odds');
   }
   const p=recoveryPriority.get(gk)||{country:label[0],competition:label[1],gender:label[2],season:label[3],matches:0,identityReview:0,rankRecovery:0,scopeReview:0,oddsRecovery:0};
   p.matches++;if(reasons.includes('identity_review'))p.identityReview++;if(reasons.includes('missing_rank_a')||reasons.includes('missing_rank_b'))p.rankRecovery++;if(reasons.includes('rank_scope_review'))p.scopeReview++;if(reasons.includes('missing_prematch_odds'))p.oddsRecovery++;recoveryPriority.set(gk,p);
   recovery.push({id,date:unbound&&keys.size!==1?null:r.date,start:unbound?null:r.start,provider:unbound?null:r.provider,country:label[0],competition:label[1],gender:label[2],season:label[3],aId:unbound?null:r.aId,bId:unbound?null:r.bId,rankA:a?.rank??null,rankB:b?.rank??null,reasons});
  }
 }
 const rates=c=>{
  const pct=n=>c.completed?Number((100*n/c.completed).toFixed(2)):null;
  return {...c,rankAPct:pct(c.rankA),rankBPct:pct(c.rankB),bothPct:pct(c.both),preOddsABPct:pct(c.preOddsAB),comparableRanksPct:pct(c.comparableRanks),chartReadyPct:pct(c.chartReady),targetPct:90,missingBothTarget:Math.max(0,Math.ceil(c.completed*.9)-c.both),missingRankATarget:Math.max(0,Math.ceil(c.completed*.9)-c.rankA),missingRankBTarget:Math.max(0,Math.ceil(c.completed*.9)-c.rankB),missingPreOddsTarget:Math.max(0,Math.ceil(c.completed*.9)-c.preOddsAB),missingComparableTarget:Math.max(0,Math.ceil(c.completed*.9)-c.comparableRanks),missingChartTarget:Math.max(0,Math.ceil(c.completed*.9)-c.chartReady)};
 };
 recovery.sort((a,b)=>Number(b.reasons.includes('identity_review'))-Number(a.reasons.includes('identity_review'))||String(b.date||'').localeCompare(String(a.date||''))||a.id.localeCompare(b.id));
 return {...rates(total),recoveryCount:recovery.length,recovery,recoveryPriority:[...recoveryPriority.entries()].map(([k,p])=>({...p,missingChartTarget:rates(byGroup.get(k)).missingChartTarget})).sort((a,b)=>b.missingChartTarget-a.missingChartTarget||b.rankRecovery-a.rankRecovery||b.matches-a.matches||a.competition.localeCompare(b.competition)),groups:[...byGroup.values()].map(rates).sort((a,b)=>b.missingChartTarget-a.missingChartTarget||b.missingBothTarget-a.missingBothTarget||b.completed-a.completed||a.competition.localeCompare(b.competition))};
}

// Daily snapshots record actual build days, never reconstructed historical coverage.
// Prioritize actionable gaps separately from missing source observations.
function leagueRecoveryPlan(coverage){
 const key=v=>JSON.stringify([v.country,v.competition,v.gender,v.season]);
 const groups=new Map(coverage.groups.map(g=>[key(g),g]));
 const plan=new Map();
 for(const item of coverage.recovery){
  const k=key(item),g=groups.get(k);if(!g)throw Error('Recovery plan group missing');
  let p=plan.get(k);if(!p){p={country:g.country,competition:g.competition,gender:g.gender,season:g.season,completed:g.completed,rankGap:g.missingBothTarget,chartGap:g.missingChartTarget,identityReview:0,rankOnly:0,oddsOnly:0,bothMissing:0,scopeReview:0};plan.set(k,p)}
  const r=item.reasons;
  if(r.includes('identity_review'))p.identityReview++;
  else if(r.includes('rank_scope_review'))p.scopeReview++;
  else{
   const rank=r.includes('missing_rank_a')||r.includes('missing_rank_b'),odds=r.includes('missing_prematch_odds');
   if(rank&&odds)p.bothMissing++;
   else if(rank)p.rankOnly++;
   else if(odds)p.oddsOnly++;
   else throw Error('Unknown recovery plan reason');
  }
 }
 const rows=[...plan.values()].map(p=>({...p,singleStepChartCandidates:p.rankOnly+p.oddsOnly,reviewMatches:p.identityReview+p.rankOnly+p.oddsOnly+p.bothMissing+p.scopeReview}));
 if(rows.reduce((n,p)=>n+p.reviewMatches,0)!==coverage.recovery.length)throw Error('Recovery plan totals mismatch');
 return rows.sort((a,b)=>b.singleStepChartCandidates-a.singleStepChartCandidates||b.chartGap-a.chartGap||b.reviewMatches-a.reviewMatches||a.competition.localeCompare(b.competition));
}
const trendMetrics=['rankA','rankB','both','comparableRanks','preOddsAB','chartReady'];
function validDay(day){return typeof day==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(day)&&Number.isFinite(Date.parse(day+'T00:00:00Z'))&&new Date(day+'T00:00:00Z').toISOString().slice(0,10)===day}
function coverageTrend(previous,coverage,day){
 if(!validDay(day))throw Error('Invalid coverage snapshot day');
 const validRow=r=>r&&validDay(r.day)&&r.day<=day&&Number.isSafeInteger(r.completed)&&r.completed>=0&&trendMetrics.every(k=>Number.isSafeInteger(r[k])&&r[k]>=0&&r[k]<=r.completed);
 const row={day,completed:coverage.completed,...Object.fromEntries(trendMetrics.map(k=>[k,coverage[k]]))};
 if(!validRow(row))throw Error('Invalid coverage snapshot counts');
 const map=new Map();
 for(const r of Array.isArray(previous)?previous:[])if(validRow(r))map.set(r.day,{day:r.day,completed:r.completed,...Object.fromEntries(trendMetrics.map(k=>[k,r[k]]))});
 map.set(day,row);
 return [...map.values()].sort((a,b)=>a.day.localeCompare(b.day)).slice(-365);
}
// Compact league snapshots: [country, competition, gender, season, completed, ...trendMetrics].
const leagueTrendFields=['country','competition','gender','season','completed',...trendMetrics];
function leagueCoverageTrend(previous,coverage,day){
 if(!validDay(day))throw Error('Invalid league coverage snapshot day');
 const cutoff=new Date(Date.parse(day+'T00:00:00Z')-89*86400000).toISOString().slice(0,10);
 const validGroup=g=>Array.isArray(g)&&g.length===leagueTrendFields.length&&g.slice(0,4).every(v=>typeof v==='string'&&v.length>0)&&Number.isSafeInteger(g[4])&&g[4]>=0&&g.slice(5).every(v=>Number.isSafeInteger(v)&&v>=0&&v<=g[4]);
 const unique=gs=>new Set(gs.map(g=>JSON.stringify(g.slice(0,4)))).size===gs.length;
 const validSnapshot=r=>r&&validDay(r.day)&&r.day>=cutoff&&r.day<=day&&Array.isArray(r.groups)&&r.groups.every(validGroup)&&unique(r.groups);
 const groups=coverage.groups.map(g=>leagueTrendFields.map(k=>g[k]));
 const snapshot={day,groups};
 if(!validSnapshot(snapshot)||['completed',...trendMetrics].some((k,i)=>groups.reduce((sum,g)=>sum+g[4+i],0)!==coverage[k]))throw Error('League snapshot totals mismatch');
 const map=new Map();
 for(const r of Array.isArray(previous)?previous:[])if(validSnapshot(r))map.set(r.day,r);
 map.set(day,snapshot);
 return [...map.values()].sort((a,b)=>a.day.localeCompare(b.day));
}
// Distinguish evidence lost on an identical cohort from a changing archive rate.
function coverageRegression(coverage,trend){
 const comparison=coverage.archiveRecoveryComparison,alerts=[];
 const exact=comparison?.previousOverlayAvailable===true&&comparison.completed===coverage.completed;
 const validCount=(v,n)=>Number.isSafeInteger(v)&&v>=0&&v<=n;
 if(exact)for(const metric of trendMetrics){
  const m=comparison.metrics?.[metric],n=coverage.completed;
  if(m&&validCount(m.before,n)&&validCount(m.after,n)&&m.after===coverage[metric]&&m.net===m.after-m.before&&m.net<0)alerts.push({kind:'same_cohort_loss',metric,before:m.before,after:m.after,lost:-m.net,completed:n});
 }
 const prev=trend.at(-2),current=trend.at(-1);
 if(prev&&current&&prev.completed>0&&current.completed>0)for(const metric of trendMetrics){
  const before=100*prev[metric]/prev.completed,after=100*current[metric]/current.completed;
  if(before-after>=1-1e-9)alerts.push({kind:'daily_rate_drop',metric,beforeDay:prev.day,afterDay:current.day,beforeCompleted:prev.completed,afterCompleted:current.completed,beforePct:Number(before.toFixed(2)),afterPct:Number(after.toFixed(2)),dropPP:Number((before-after).toFixed(2))});
 }
 return {status:alerts.length?'attention':exact||prev?'no_alert':'no_baseline',sameCohortChecked:exact,dailyCompared:!!(prev&&current&&prev.completed>0&&current.completed>0),dailyDropThresholdPP:1,alerts};
}
// Keep a bounded daily record of observed alerts, including alerts that
// disappear from the current hourly comparison after a subsequent refresh.
function regressionHistory(previous,report,day){
 if(!validDay(day))throw Error('Invalid regression history day');
 const cutoff=new Date(Date.parse(day+'T00:00:00Z')-89*86400000).toISOString().slice(0,10);
 const count=v=>Number.isSafeInteger(v)&&v>=0;
 const rate=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100;
 const valid=a=>a&&trendMetrics.includes(a.metric)&&(a.kind==='same_cohort_loss'?
  count(a.completed)&&count(a.before)&&count(a.after)&&a.before<=a.completed&&a.after<a.before&&a.lost===a.before-a.after:
  a.kind==='daily_rate_drop'&&validDay(a.beforeDay)&&validDay(a.afterDay)&&a.beforeDay<a.afterDay&&count(a.beforeCompleted)&&a.beforeCompleted>0&&count(a.afterCompleted)&&a.afterCompleted>0&&rate(a.beforePct)&&rate(a.afterPct)&&rate(a.dropPP)&&a.dropPP>=1&&Math.abs(a.beforePct-a.afterPct-a.dropPP)<=0.021);
 const days=new Map();
 function add(row){
  if(!row||!validDay(row.day)||row.day<cutoff||row.day>day||!Array.isArray(row.alerts)||typeof row.checked!=='boolean')return;
  const old=days.get(row.day)||{day:row.day,checked:false,alerts:[]};
  old.checked=old.checked||row.checked;
  const keyed=new Map(old.alerts.map(a=>[a.kind+'|'+a.metric,a]));
  for(const a of row.alerts.filter(valid)){
   if(a.kind==='daily_rate_drop'&&a.afterDay!==row.day)continue;
   const k=a.kind+'|'+a.metric,p=keyed.get(k);
   // Retain the largest observed drop, not an inflated sum of hourly alerts.
   if(!p||(a.kind==='same_cohort_loss'?a.lost>p.lost:a.dropPP>p.dropPP))keyed.set(k,a);
  }
  old.alerts=[...keyed.values()].sort((a,b)=>a.kind.localeCompare(b.kind)||a.metric.localeCompare(b.metric));days.set(row.day,old);
 }
 for(const row of Array.isArray(previous)?previous:[])add(row);
 add({day,checked:report.sameCohortChecked||report.dailyCompared,alerts:report.alerts});
 return [...days.values()].sort((a,b)=>a.day.localeCompare(b.day));
}
function missingRankReason(candidates,start){
 const present=candidates.filter(v=>v!=null);
 if(!present.length)return 'no_candidate';
 if(present.some(v=>validRank(v,start)))return 'conflicting_candidates';
 if(present.some(v=>Number.isFinite(time(v?.checkedAt))&&time(v.checkedAt)>=start))return 'observed_at_or_after_start';
 if(present.some(v=>!Number.isFinite(time(v?.checkedAt))))return 'missing_observation_time';
 return 'invalid_rank_or_scope_evidence';
}
// Reuse a native table observation for another fixture only when both teams,
// table identity, gender, season, scope, source and observation time agree.
// The canonical history may omit native sourceContexts. Restore only the
// exact saved fixture binding, never replace an existing or disputed context.
function restoreNativeContext(r,state){
 if(!identity(r)||!['ESPN','Scores24'].includes(r.provider)||r.sourceContexts!=null&&(!Array.isArray(r.sourceContexts)||r.sourceContexts.length))return r;
 const saved=state?.contexts?.[r.id];
 if(!saved||saved.start!==r.start||String(saved.aId)!==String(r.aId)||String(saved.bId)!==String(r.bId)||!Array.isArray(saved.sourceContexts))return r;
 const contexts=saved.sourceContexts.filter(c=>c?.provider===r.provider);
 if(!contexts.length||contexts.some(c=>c.tableEligible===false||c.leagueName!==r.competition||!Array.isArray(c.teamIds)||c.teamIds.length!==2||c.teamIds.some((v,i)=>String(v)!==String(i?r.bId:r.aId))))return r;
 if(Array.isArray(r.tableKeys)&&r.tableKeys.length&&contexts.some(c=>!r.tableKeys.includes(c.tableKey)))return r;
 return {...r,sourceContexts:contexts};
}
function nativeTableContext(r,sport){
 if(!identity(r)||!sports.includes(sport)||sport==='football'&&r.provider!=='Scores24'||!['men','women'].includes(r.gender)||!['ESPN','Scores24'].includes(r.provider))return null;
 const ids=[String(r.aId),String(r.bId)];
 const contexts=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider===r.provider&&c.tableEligible!==false&&c.leagueName===r.competition&&Array.isArray(c.teamIds)&&c.teamIds.length===2&&c.teamIds.every((v,i)=>String(v)===ids[i])&&typeof c.tableKey==='string'&&c.tableKey.startsWith(r.provider+'|'+sport+(r.provider==='ESPN'?'/':'|'))&&(r.provider!=='ESPN'||(Number.isSafeInteger(c.seasonYear)&&c.tableKey.endsWith('|'+c.seasonYear))));
 const keys=[...new Set(contexts.map(c=>c.tableKey))];if(keys.length!==1)return null;
 if(sport==='football'&&(!/^scores24-football-[1-9]\d*$/.test(String(r.id))||!/^Scores24\|football\|[a-zA-Z0-9_-]+$/.test(keys[0])||contexts.some(c=>String(c.providerMatchId)!==String(r.id).slice('scores24-football-'.length)||c.tableKey!=='Scores24|football|'+c.leagueSlug||!Array.isArray(c.sourceTeamIds)||c.sourceTeamIds.length!==2||c.sourceTeamIds.some((v,i)=>String(v)!==ids[i]))))return null;
 // Scores24 table keys may span multiple seasons: require an explicit fixture season.
 const season=typeof r.season==='string'&&r.season.trim()?r.season:null;
 if(r.provider==='Scores24'&&!season)return null;
 return {key:JSON.stringify([r.provider,keys[0],r.country??null,r.gender,r.discipline??null,r.provider==='Scores24'?season:null]),tableKey:keys[0],ids,seasonYear:contexts[0].seasonYear,season};
}
function nativeTableArchive(sport,rows){
 const index=new Map();
 for(const r of rows){
  const c=nativeTableContext(r,sport);if(!c)continue;
  for(let i=0;i<2;i++){
   const v=r.standings?.[i],observed=time(v?.checkedAt);
   // The donor fixture may already have finished. Its dated table is evidence
   // only for later target fixtures, never for that earlier donor's own match.
   if(!v||v.basis!=='latest_verified_table'||v.provider!==r.provider||String(v.teamId)!==c.ids[i]||v.gender!==r.gender||v.league!==r.competition||!Number.isFinite(observed)||!validRank(v,observed+1)||(r.provider==='ESPN'&&v.seasonYear!==c.seasonYear)||(r.provider==='Scores24'&&v.season!==c.season))continue;
   const key=JSON.stringify([c.key,v.source,v.checkedAt,v.season,v.league,v.scope,v.group??null,v.conference??null,v.split??null]);
   if(!index.has(c.key))index.set(c.key,new Map());
   const tables=index.get(c.key);if(!tables.has(key))tables.set(key,new Map());
   const teams=tables.get(key),prior=teams.get(c.ids[i]);
   if(prior===null||prior&&prior.rank!==v.rank)teams.set(c.ids[i],null);else teams.set(c.ids[i],v);
  }
 }
 // Index tables by actual UTC observation day. Only two day buckets can
 // intersect a strict 24-hour pre-match window; keep every conflicting table.
 const dated=new Map();
 for(const [key,tables] of index){
  const buckets=new Map();
  for(const [tableKey,teams] of tables){
   const at=time(JSON.parse(tableKey)[2]);if(!Number.isFinite(at))continue;
   const day=Math.floor(at/86400000);if(!buckets.has(day))buckets.set(day,[]);buckets.get(day).push(teams);
  }
  dated.set(key,buckets);
 }
 return dated;
}
function nativeTablePair(r,sport,index){
 const c=nativeTableContext(r,sport);if(!c)return [];
 const buckets=index.get(c.key);if(!buckets)return [];
 const start=time(r.start),day=Math.floor(start/86400000),pairs=[];
 for(const teams of [...(buckets.get(day-1)||[]),...(buckets.get(day)||[])]){
  const pair=c.ids.map(id=>teams.get(id));if(!pair.every(v=>v&&validRank(v,start)&&start-time(v.checkedAt)<=86400000)||pair[0].rank===pair[1].rank)continue;
  pairs.push(pair);
 }
 pairs.sort((a,b)=>time(b[0].checkedAt)-time(a[0].checkedAt));
 const best=pairs[0];if(!best)return [];
 const signature=p=>JSON.stringify(p.map(v=>[v.rank,v.provider,v.season,v.league,v.scope,v.group??null,v.conference??null,v.split??null]));
 if(pairs.some(p=>time(p[0].checkedAt)===time(best[0].checkedAt)&&signature(p)!==signature(best)))return [];
 return best;
}
// Recover additional observations from the retained provider table cache.
// A table fetched after kickoff is never backdated to the fixture.
function cachedNativePair(r,sport,state){
 const c=nativeTableContext(r,sport);if(!c)return [];
 const table=state?.tables?.[c.tableKey],start=time(r.start),at=time(table?.checkedAt);
 if(!table||table.sport!==sport||table.provider!==r.provider||table.notApplicable||table.leagueName!==r.competition||!table.source||!Number.isFinite(at)||at>=start||start-at>86400000||!Array.isArray(table.rows))return [];
 const pair=c.ids.map(id=>{
  const matches=table.rows.filter(v=>v&&String(v.teamId)===id);
  if(matches.length!==1)return null;
  const v=matches[0];
  if(v.basis!=='latest_verified_table'||v.provider!==r.provider||v.gender!==r.gender||v.league!==r.competition||v.source!==table.source||v.checkedAt!==table.checkedAt||!validRank(v,start)||(r.provider==='ESPN'&&v.seasonYear!==c.seasonYear)||(r.provider==='Scores24'&&v.season!==c.season))return null;
  return v;
 });
 if(pair.some(v=>!v)||pair[0].rank===pair[1].rank)return [];
 const scope=v=>JSON.stringify([v.provider,v.season,v.league,v.scope,v.group??null,v.conference??null,v.split??null]);
 return scope(pair[0])===scope(pair[1])?pair:[];
}
// Direct recovery from observed ESPN football tables, with explicit match/table binding.
function footballArchivePair(r,state){
 if(!identity(r)||r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(String(r.id)))return [];
 const ids=[String(r.aId),String(r.bId)],start=time(r.start);
 if(ids.some(id=>!/^[1-9]\d*$/.test(id)))return [];
 const pattern=/^ESPN\|soccer\/([a-zA-Z0-9._-]+)\|(\d{4})$/;
 const declared=(Array.isArray(r.tableKeys)?r.tableKeys:[]).filter(k=>typeof k==='string'&&pattern.test(k));
 const contexts=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN'&&c.tableEligible!==false&&typeof c.tableKey==='string'&&pattern.test(c.tableKey));
 if(contexts.some(c=>!Array.isArray(c.teamIds)||c.teamIds.length!==2||c.teamIds.some((v,i)=>String(v)!==ids[i])||c.leagueName!==r.competition||c.feed!==c.tableKey.split('|')[1]||String(c.seasonYear)!==c.tableKey.split('|')[2]))return [];
 const keys=[...new Set([...declared,...contexts.map(c=>c.tableKey)])];if(keys.length!==1)return [];
 const key=keys[0],match=pattern.exec(key),archive=state?.footballRankHistory?.[key];
 if(!archive||typeof archive!=='object'||Array.isArray(archive))return [];
 const candidates=[];
 for(const [day,obs] of Object.entries(archive)){
  const at=time(obs?.checkedAt);
  if(!Number.isFinite(at)||at>=start||start-at>86400000||!validDay(day)||new Date(at).toISOString().slice(0,10)!==day)continue;
  const prefix='https://site.api.espn.com/apis/v2/sports/soccer/'+match[1]+'/standings?';
  if(typeof obs.source!=='string'||!obs.source.startsWith(prefix)||obs.source.includes('#'))continue;
  const seasons=obs.source.slice(prefix.length).split('&').filter(v=>v.startsWith('season='));
  if(seasons.length!==1||seasons[0]!=='season='+match[2])continue;
  const pair=ids.map(id=>obs.ranks?.[id]);
  if(!pair.every(v=>Array.isArray(v)&&v.length===3&&typeof v[0]==='string'&&v[0].trim()&&typeof v[1]==='string'&&v[1].trim()&&Number.isSafeInteger(v[2])&&v[2]>0)||pair[0][0]!==pair[1][0]||pair[0][1]!==pair[1][1]||pair[0][2]===pair[1][2])continue;
  candidates.push(pair.map(([scope,season,rank])=>({rank,scope,season,provider:'ESPN',league:key,source:obs.source,checkedAt:obs.checkedAt})));
 }
 candidates.sort((a,b)=>time(b[0].checkedAt)-time(a[0].checkedAt));
 return candidates[0]||[];
}
// Retain genuinely observed ESPN basketball tables between hourly refreshes.
 // At most the earliest observation per UTC day per table, for 90 calendar days.
function observedTableHistory(sport,previous,state,day){
 if(!sports.includes(sport))return [];
 const tables=new Map();
 const cutoff=day&&validDay(day)?new Date(Date.parse(day+'T00:00:00Z')-90*86400000).toISOString().slice(0,10):null;
 function add(key,table){
  const match=typeof key==='string'&&/^ESPN\|(basketball|volleyball)\/([a-zA-Z0-9._-]+)\|(\d{4})$/.exec(key);
  const scores=typeof key==='string'&&/^Scores24\|(football|basketball|volleyball)\|([a-zA-Z0-9_-]+)$/.exec(key);
  if(scores&&scores[1]!==sport)return;
  const provider=scores?'Scores24':'ESPN';
  if((!scores&&(!match||match[1]!==sport))||table?.sport!==sport||table.provider!==provider||table.notApplicable||typeof table.leagueName!=='string'||!table.leagueName||!Number.isFinite(time(table.checkedAt))||!Array.isArray(table.rows))return;
  const d=new Date(time(table.checkedAt)).toISOString().slice(0,10);
  if(cutoff&&(d<cutoff||d>day))return;
  const prefix=match?'https://site.api.espn.com/apis/v2/sports/'+sport+'/'+match[2]+'/standings?':null;
  if(scores?table.source!=='https://scores24.live/en/'+(sport==='football'?'soccer':sport)+'/l-'+scores[2]+'/standings':typeof table.source!=='string'||!table.source.startsWith(prefix)||table.source.includes('#')||table.source.slice(prefix.length).split('&').filter(v=>v.startsWith('season=')).join('&')!=='season='+match[3])return;
  const counts=new Map();for(const v of table.rows)if(v&&known(v.teamId))counts.set(String(v.teamId),(counts.get(String(v.teamId))||0)+1);
  const rows=table.rows.filter(v=>v&&known(v.teamId)&&counts.get(String(v.teamId))===1&&(scores||/^[1-9]\d*$/.test(String(v.teamId)))&&v.provider===provider&&v.basis==='latest_verified_table'&&v.source===table.source&&v.checkedAt===table.checkedAt&&v.league===table.leagueName&&(scores?typeof v.season==='string'&&!!v.season.trim():String(v.seasonYear)===match[3])&&['men','women'].includes(v.gender)&&validRank(v,time(table.checkedAt)+1)).map(v=>Object.fromEntries(['teamId','rank','provider','basis','source','checkedAt','league','season','seasonYear','scope','gender','group','conference','split','effectiveAt'].filter(k=>v[k]!=null).map(k=>[k,v[k]])));
  if(!rows.length)return;
  // Exclude all duplicate team identities, even if one duplicate has invalid rank.
  if(!tables.has(key))tables.set(key,new Map());
  const byHour=tables.get(key),hour=new Date(time(table.checkedAt)).toISOString().slice(0,13),prior=byHour.get(hour);
  const observation={sport,provider,leagueName:table.leagueName,source:table.source,checkedAt:table.checkedAt,rows};
  if(table.conflicting===true)observation.conflicting=true;
  if(!prior||time(table.checkedAt)<time(prior.checkedAt))byHour.set(hour,observation);
  else if(time(table.checkedAt)===time(prior.checkedAt)){
   const signature=t=>JSON.stringify([t.source,t.leagueName,t.rows.map(v=>JSON.stringify(v)).sort()]);
   if(prior.conflicting||observation.conflicting||signature(prior)!==signature(observation))byHour.set(hour,{...prior,conflicting:true});
  }
 }
 for(const item of Array.isArray(previous)?previous:[])if(item&&Array.isArray(item.tables))for(const table of item.tables)add(item.key,table);
 for(const [key,table] of Object.entries(state?.tables||{}))add(key,table);
 return [...tables].sort(([a],[b])=>a.localeCompare(b)).map(([key,byHour])=>({key,tables:[...byHour.entries()].sort(([a],[b])=>a.localeCompare(b)).slice(-2160).map(([,v])=>v)}));
}
function observedHistoryPair(r,sport,index,diagnostics=null){
 const c=nativeTableContext(r,sport);
 if(!c||!['ESPN','Scores24'].includes(r.provider))return [];
 const candidates=[];
 for(const table of index.get(c.tableKey)||[]){
  const start=time(r.start),at=time(table.checkedAt);
  if(at>=start||start-at>86400000)continue;
  if(table.conflicting===true){candidates.push({at,conflict:true});continue}
  const pair=cachedNativePair(r,sport,{tables:{[c.tableKey]:table}});
  if(pair.length===2)candidates.push({at,pair});
 }
 candidates.sort((a,b)=>b.at-a.at);
 const best=candidates[0];if(best?.conflict&&diagnostics)diagnostics.conflictAt=best.at;
 return best&&!best.conflict?best.pair:[];
}
const basketballTableHistory=(previous,state,day)=>observedTableHistory('basketball',previous,state,day);
const basketballHistoryPair=(r,index)=>observedHistoryPair(r,'basketball',index);

// Independent API-Basketball evidence: review only, never silently replace canonical ranks.
function apiBasketballRankReview(history,boards,overlay=null){
 const source='https://api-sports.io/sports/basketball',byId=new Map(),duplicates=new Set();
 for(const r of history){const id=String(r?.id);if(byId.has(id))duplicates.add(id);else byId.set(id,r)}
 const candidates=[],counts={sourceBoards:0,sourceFixtures:0,rankedSourcePairs:0,exactCanonicalPairs:0,quarantined:0,rejected:0,ambiguousCanonicalPairs:0};
 const normalized=v=>typeof v==='string'?v.trim().toLowerCase():'';
 const score=v=>Array.isArray(v)&&v.length===2&&v.every(x=>typeof x==='number'?Number.isSafeInteger(x)&&x>=0:typeof x==='string'&&/^\d+$/.test(x))?v.map(Number):null;
 for(const {doc,blocked} of Array.isArray(boards)?boards:[]){
  if(doc?.sport!=='basketball'||doc.provider!=='API-Basketball'||doc.source!==source||doc.sourceOnly!==true||!validDay(doc.date)||!Array.isArray(doc.matches)||!(blocked instanceof Set))continue;
  counts.sourceBoards++;
  const ids=new Map();for(const f of doc.matches)ids.set(f?.id,(ids.get(f?.id)||0)+1);
  for(const f of doc.matches){
   counts.sourceFixtures++;
   if(!Array.isArray(f?.historicalRanks)||f.historicalRanks.length!==2||!f.historicalRanks.every(v=>v&&Number.isSafeInteger(v.rank)&&v.rank>0))continue;
   counts.rankedSourcePairs++;
   const sid=String(f.sourceMatchId),start=time(f.start),at=time(f.checkedAt),r=byId.get(String(f.canonicalId));
   if(blocked.has(sid)){counts.quarantined++;continue}
   const fs=score(f.score),rs=score(r?.score);
   const pair=f.historicalRanks;
   if(f.provider!=='API-Basketball'||f.source!==source||f.id!=='api-basketball-'+sid||!/^[1-9]\d*$/.test(sid)||ids.get(f.id)!==1||f.date!==doc.date||f.status!=='completed'||f.sourceConflicts||f.kickoffConfirmed===false||f.mappingStatus!=='matched'||!identity(r)||duplicates.has(String(f.canonicalId))||r.status!=='completed'||r.date!==f.date||time(r.start)!==start||!Number.isFinite(at)||at<start||!fs||!rs||fs[0]===fs[1]||fs.some((v,i)=>v!==rs[i])||f.winner!==r.winner||!normalized(f.a)||!normalized(f.b)||normalized(f.a)!==normalized(r.a)||normalized(f.b)!==normalized(r.b)||!normalized(f.country)||normalized(f.country)!==normalized(r.country)||!normalized(f.competition)||normalized(f.competition)!==normalized(r.competition)||!/^\d+$/.test(String(f.leagueId))||typeof f.season!=='string'||!f.season||![f.aId,f.bId].every(v=>/^[1-9]\d*$/.test(String(v)))||String(f.aId)===String(f.bId)||pair.some((v,i)=>v.provider!=='API-Basketball'||v.source!==source||v.basis!=='observed_native_standings_before_kickoff'||String(v.teamId)!==String(i?f.bId:f.aId)||String(v.leagueId)!==String(f.leagueId)||String(v.league)!==String(f.leagueId)||v.season!==f.season||!v.stage||!v.group||v.scope!==v.stage||!validRank(v,start)||start-time(v.checkedAt)>86400000)||pair[0].checkedAt!==pair[1].checkedAt||pair[0].stage!==pair[1].stage||pair[0].group!==pair[1].group||pair[0].rank===pair[1].rank){counts.rejected++;continue}
   candidates.push({canonicalId:r.id,sourceId:f.id,date:f.date,start:f.start,leagueId:f.leagueId,season:f.season,ranks:pair.map(v=>v.rank),checkedAt:pair[0].checkedAt,source});
  }
 }
 const perCanonical=new Map();for(const c of candidates)perCanonical.set(c.canonicalId,(perCanonical.get(c.canonicalId)||0)+1);
 const unique=candidates.filter(c=>perCanonical.get(c.canonicalId)===1);
 counts.exactCanonicalPairs=unique.length;counts.ambiguousCanonicalPairs=candidates.length-unique.length;
 const canonicalEntries=new Map();
 const eligible=overlay?.version===1&&overlay.sport==='basketball'&&Array.isArray(overlay.entries);
 if(eligible)for(const e of overlay.entries){if(!e||typeof e.identity!=='string')continue;canonicalEntries.set(e.identity,canonicalEntries.has(e.identity)?null:e)}
 const groups=new Map();
 const gaps={baselineAvailable:!!eligible,missingBoth:0,missingOne:0,alreadyBoth:0,conflictReview:0,unknown:0};
 for(const c of unique){
  const r=byId.get(String(c.canonicalId)),key=identity(r),e=canonicalEntries.get(key);
  let status='unknown';
  if(eligible){
   if(canonicalEntries.has(key)&&!e||e?.rankConflicts?.some(v=>v===true))status='conflictReview';
   else{const n=[0,1].filter(i=>validRank(e?.ranks?.[i],time(r.start))).length;status=n===2?'alreadyBoth':n===1?'missingOne':'missingBoth'}
  }
  c.canonicalRankStatus=status;gaps[status]++;
  const groupKey=JSON.stringify([r.country,r.competition,c.leagueId,c.season]);
  const g=groups.get(groupKey)||{country:r.country,competition:r.competition,leagueId:c.leagueId,season:c.season,candidates:0,missingBoth:0,missingOne:0,alreadyBoth:0,conflictReview:0,unknown:0};
  g.candidates++;g[status]++;groups.set(groupKey,g);
 }
 return {...counts,basis:'independent_source_review_only',gaps,groups:[...groups.values()].sort((a,b)=>(b.missingBoth+b.missingOne)-(a.missingBoth+a.missingOne)||b.candidates-a.candidates),candidates:unique};
}
function buildOverlay(sport,history,daily,previous={},snapshotDay=null,state=null){
 if(!sports.includes(sport)||!Array.isArray(history)||!Array.isArray(daily))throw Error('Invalid archive input');
 const groups=new Map(),ids=new Map();
 const nativeRows=rows=>rows.map(r=>sport==='football'&&r.provider!=='Scores24'?r:restoreNativeContext(r,state));
 history=nativeRows(history);daily=nativeRows(daily);
 const nativeIndex=nativeTableArchive(sport,[...history,...daily]);
 const basketballHistory=sport==='basketball'?basketballTableHistory(previous?.version===1&&previous.sport===sport?previous.basketballTableHistory:null,state,snapshotDay):[];
 const basketballIndex=new Map(basketballHistory.map(v=>[v.key,v.tables]));
 const volleyballHistory=sport==='volleyball'?observedTableHistory(sport,previous?.version===1&&previous.sport===sport?previous.volleyballTableHistory:null,state,snapshotDay):[];
 const volleyballIndex=new Map(volleyballHistory.map(v=>[v.key,v.tables]));
 const footballScoresTableHistory=sport==='football'?observedTableHistory(sport,previous?.version===1&&previous.sport===sport?previous.footballScoresTableHistory:null,state,snapshotDay):[];
 const footballScoresIndex=new Map(footballScoresTableHistory.map(v=>[v.key,v.tables]));
 function add(r){
  const key=identity(r);if(!key)return;
  const id=String(r.id),identities=ids.get(id)||new Set();identities.add(key);ids.set(id,identities);
  if(!groups.has(key))groups.set(key,{id,identity:key,start:time(r.start),startText:r.start,priceRows:[],observedPriceRows:[],ranks:[[],[]],rankConflictAt:null});
  const g=groups.get(key);
  if(r.priceInfo||r.prices?.some(v=>v!=null))g.observedPriceRows.push(r);
  if(prePrices(r))g.priceRows.push(r);
  const quotes=boundPrematchQuotes(r,state,sport);g.priceRows.push(...quotes);g.observedPriceRows.push(...quotes);
  const retained=sport==='football'&&r.provider==='ESPN'?retainedFootballRanks(r):nativeTablePair(r,sport,nativeIndex);
  const diagnostic={};
  const cached=sport==='football'&&r.provider==='ESPN'?footballArchivePair(r,state):sport==='football'?observedHistoryPair(r,sport,footballScoresIndex,diagnostic):cachedNativePair(r,sport,state);
  const observed=sport==='basketball'?observedHistoryPair(r,sport,basketballIndex,diagnostic):sport==='volleyball'?observedHistoryPair(r,sport,volleyballIndex,diagnostic):[];
  if(Number.isFinite(diagnostic.conflictAt))g.rankConflictAt=Math.max(g.rankConflictAt??-Infinity,diagnostic.conflictAt);
  for(let side=0;side<2;side++)g.ranks[side].push(r.historicalRanks?.[side],r.standings?.[side],r.footballDataStandings?.[side],retained[side],cached[side],observed[side]);
 }
 history.forEach(add);daily.forEach(add);
 const old=new Map((previous?.version===1&&previous.sport===sport&&Array.isArray(previous.entries)?previous.entries:[]).map(e=>[e.identity,e]));
 const entries=[],baselineEntries=[];
 for(const g of groups.values()){
  if(ids.get(g.id).size!==1)continue;
  const prior=old.get(g.identity);
  const baseline=g.ranks.map((c,i)=>selectRank([prior?.ranks?.[i]],g.start));
  const baselinePrice=selectPreMatchPrices([prior?.prematch],g.startText);
  if(baseline.some(Boolean)||baselinePrice)baselineEntries.push({id:g.id,identity:g.identity,ranks:baseline,...(baselinePrice?{prematch:baselinePrice}:{})});
  // A disputed table cannot be recovered indirectly from the latest cache,
  // canonical standings or a previously written overlay. Only newer verified
  // rank evidence may supersede its conflict timestamp.
  const priorConflict=time(prior?.rankConflictAt);
  const conflictAt=Math.max(g.rankConflictAt??-Infinity,Number.isFinite(priorConflict)&&priorConflict<g.start?priorConflict:-Infinity);
  const rankSideConflictAt=[conflictAt,conflictAt];
  const ranks=g.ranks.map((c,i)=>{
   const priorSide=time(prior?.rankSideConflictAt?.[i]);
   if(Number.isFinite(priorSide)&&priorSide<g.start)rankSideConflictAt[i]=Math.max(rankSideConflictAt[i],priorSide);
   const valid=[...c,prior?.ranks?.[i]].filter(v=>validRank(v,g.start)&&time(v.checkedAt)>rankSideConflictAt[i]);
   const selected=selectRank(valid,g.start);
   if(!selected&&valid.length)rankSideConflictAt[i]=Math.max(rankSideConflictAt[i],...valid.map(v=>time(v.checkedAt)));
   return selected;
  });
  // Persist the timestamp of contradictory same-time quotes. A later verified
  // pre-match quote may resolve the conflict, but an older cached quote may not.
  const priceCandidates=[...g.priceRows,prior?.prematch].filter(v=>v&&v.start===g.startText&&prePrices(v));
  const priceAt=time(prior?.prematchConflictAt);
  let prematchConflictAt=Number.isFinite(priceAt)&&priceAt<g.start?priceAt:-Infinity;
  const latestPriceAt=priceCandidates.reduce((at,v)=>Math.max(at,time(v.priceInfo.checkedAt)),-Infinity);
  const latestPrices=priceCandidates.filter(v=>time(v.priceInfo.checkedAt)===latestPriceAt);
  if(latestPrices.length>1&&latestPrices.some(v=>v.prices.some((p,i)=>p!==latestPrices[0].prices[i])))prematchConflictAt=Math.max(prematchConflictAt,latestPriceAt);
  const prematch=selectPreMatchPrices(priceCandidates.filter(v=>time(v.priceInfo.checkedAt)>prematchConflictAt),g.startText);
  // Retain negative evidence for the graph: an unresolved tie must not fall back to a single canonical row.
  const rankConflicts=g.ranks.map((c,i)=>!ranks[i]&&(Number.isFinite(rankSideConflictAt[i])||[...c,prior?.ranks?.[i]].some(v=>validRank(v,g.start))));
  const prematchConflict=!prematch&&(Number.isFinite(prematchConflictAt)||priceCandidates.length>0);
  if(ranks.some(Boolean)||prematch||rankConflicts.some(Boolean)||prematchConflict)entries.push({id:g.id,identity:g.identity,ranks,...(prematch?{prematch}:{}),...(rankConflicts.some(Boolean)?{rankConflicts}:{}),...(Number.isFinite(conflictAt)?{rankConflictAt:new Date(conflictAt).toISOString()}:{}),...(rankSideConflictAt.some(Number.isFinite)?{rankSideConflictAt:rankSideConflictAt.map(at=>Number.isFinite(at)?new Date(at).toISOString():null)}:{}),...(prematchConflict?{prematchConflict:true}:{}),...(Number.isFinite(prematchConflictAt)?{prematchConflictAt:new Date(prematchConflictAt).toISOString()}:{} )});
 }
 entries.sort((a,b)=>a.id.localeCompare(b.id));
 const index=new Map(entries.map(e=>[e.identity,e]));
 const completed=history.filter(r=>r.status==='completed'&&!r.sourceConflicts&&[1,2,'draw'].includes(r.winner)&&Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>v!=null));
 const cohortLabels=new Map();
 const coverage=coverageReport(completed,ids,index,cohortLabels),baseline=coverageReport(completed,ids,new Map(baselineEntries.map(e=>[e.identity,e])),cohortLabels,true,true);
 const rankGapReasons={A:{},B:{},identityReview:0},oddsGapReasons={};
 for(const item of coverage.recovery){
  if(item.reasons.includes('identity_review')){rankGapReasons.identityReview++;continue}
  // Use the unique identity already verified by coverageReport.
  const matchKey=ids.get(item.id)?.values().next().value,g=groups.get(matchKey),prior=old.get(matchKey);
  if(item.reasons.includes('missing_prematch_odds')){
   const observed=[...(g?.observedPriceRows||[]),prior?.prematch].filter(Boolean);
   const eligible=observed.filter(r=>r.start===g?.startText&&prePrices(r));
   const k=index.get(matchKey)?.prematchConflict||eligible.length?'conflicting_candidates':!observed.length?'no_candidate':observed.some(r=>r.priceInfo?.inPlay===true||['live','inplay','in_play'].includes(String(r.priceInfo?.phase||'').toLowerCase()))?'live_observation':observed.some(r=>Number.isFinite(time(r.priceInfo?.checkedAt))&&time(r.priceInfo.checkedAt)>=g.start)?'observed_at_or_after_start':observed.some(r=>!Number.isFinite(time(r.priceInfo?.checkedAt)))?'missing_observation_time':'invalid_price_or_phase';
   oddsGapReasons[k]=(oddsGapReasons[k]||0)+1;
  }
  for(const [side,label,reason] of [[0,'A','missing_rank_a'],[1,'B','missing_rank_b']])if(item.reasons.includes(reason)){
   const k=index.get(matchKey)?.rankConflicts?.[side]?'conflicting_candidates':missingRankReason([...(g?.ranks[side]||[]),prior?.ranks?.[side]],g?.start);
   rankGapReasons[label][k]=(rankGapReasons[label][k]||0)+1;
  }
 }
 coverage.rankGapReasons=rankGapReasons;
 coverage.oddsGapReasons=oddsGapReasons;
 coverage.leagueRecoveryPlan=leagueRecoveryPlan(coverage);
 const metrics=['rankA','rankB','both','comparableRanks','preOddsAB','chartReady'];
 coverage.archiveRecoveryComparison={basis:'same_current_completed_matches_previous_overlay_vs_rebuilt_archive',completed:coverage.completed,previousOverlayAvailable:previous?.version===1&&previous.sport===sport&&Array.isArray(previous.entries),metrics:Object.fromEntries(metrics.map(k=>[k,{before:baseline[k],after:coverage[k],net:coverage[k]-baseline[k]}]))};
 const groupKey=g=>JSON.stringify([g.country,g.competition,g.gender,g.season]);
 const baselineGroups=new Map(baseline.groups.map(g=>[groupKey(g),g]));
 const previousAvailable=coverage.archiveRecoveryComparison.previousOverlayAvailable;
 coverage.archiveRecoveryComparison.groups=coverage.groups.map(g=>{
  const b=baselineGroups.get(groupKey(g));
  if(!b||b.completed!==g.completed)throw Error('Recovery group cohort mismatch');
  return {country:g.country,competition:g.competition,gender:g.gender,season:g.season,completed:g.completed,metrics:Object.fromEntries(metrics.map(k=>[k,{before:previousAvailable?b[k]:null,after:g[k],net:previousAvailable?g[k]-b[k]:null}]))};
 }).sort((a,b)=>Math.abs(b.metrics.both.net??0)-Math.abs(a.metrics.both.net??0)||b.completed-a.completed||a.competition.localeCompare(b.competition));
 const priorTrend=previous?.version===1&&previous.sport===sport?previous.coverageTrend:null;
 const trend=snapshotDay===null?[]:coverageTrend(priorTrend,coverage,snapshotDay);
 coverage.regression=coverageRegression(coverage,trend);
 const previousAlerts=previous?.version===1&&previous.sport===sport?previous.regressionHistory:null;
 const alerts=snapshotDay===null?[]:regressionHistory(previousAlerts,coverage.regression,snapshotDay);
 const previousLeagueTrend=previous?.version===1&&previous.sport===sport?previous.leagueCoverageTrend:null;
 const leagueTrend=snapshotDay===null?[]:leagueCoverageTrend(previousLeagueTrend,coverage,snapshotDay);
 return {version:1,sport,entries,coverage,coverageTrend:trend,leagueCoverageTrend:leagueTrend,regressionHistory:alerts,...(sport==='basketball'?{basketballTableHistory:basketballHistory}:sport==='volleyball'?{volleyballTableHistory:volleyballHistory}:{footballScoresTableHistory})};
}
function selfTest(){
 const s=(rank,checkedAt='2026-12-01T08:00:00Z')=>({rank,checkedAt,provider:'test',source:'https://example.com',league:'League',scope:'overall',season:'2026'});
 const r={id:'m1',provider:'test',aId:'1',bId:'2',a:'A',b:'B',start:'2026-12-01T12:00:00Z',date:'2026-12-01',competition:'League',country:'X',gender:'men',discipline:'teams',status:'completed',winner:1,score:[1,0]};
 const old={...r,status:'scheduled',standings:[s(4),s(8)]};
 const late={...r,standings:[s(1,'2026-12-01T13:00:00Z'),s(2,'2026-12-01T13:00:00Z')]};
 const a=buildOverlay('football',[late],[old]);
 const day1=buildOverlay('football',[late],[],{},'2026-12-01');
 const day2=buildOverlay('football',[late],[old],day1,'2026-12-03');
 const sameDay=buildOverlay('football',[late],[old],day2,'2026-12-03');
 const second={...r,id:'m2',competition:'Other league',country:'Y',gender:'women',season:'2025/26',prices:[1.8,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}};
 const grouped=buildOverlay('football',[late,second],[old]).coverage;
 const espn={...r,id:'espn-football-123',provider:'ESPN',tableKeys:['ESPN|soccer/eng.1|2026']};
 const evidence={basis:'observed_pre_kickoff',tableKey:espn.tableKeys[0],matchId:espn.id,start:espn.start,teamIds:['1','2'],checkedAt:'2026-12-01T08:00:00Z',source:'https://example.com/standings',scope:'overall',season:'2026',ranks:[4,8]};
 const bound={...espn,preKickoffRanks:evidence};
 const pricedDaily={...old,prices:[1.8,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}};
 const conflictingRank=buildOverlay('football',[late],[old,{...old,standings:[s(3),s(8)]}]);
 const conflictingPrice=buildOverlay('football',[late],[{...old,prices:[1.8,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}},{...old,prices:[1.9,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}}]);
 const native={...r,provider:'ESPN',gender:'men',discipline:'teams',country:'US',competition:'NBA',sourceContexts:[{provider:'ESPN',tableKey:'ESPN|basketball/nba|2026',leagueName:'NBA',seasonYear:2026,teamIds:['1','2']}]};
 const nativeStanding=(id,rank)=>({...s(rank),provider:'ESPN',teamId:id,league:'NBA',gender:'men',seasonYear:2026,basis:'latest_verified_table'});
 const donor={...native,id:'donor',standings:[nativeStanding('1',4),nativeStanding('2',8)]};
 const cache={tables:{[native.sourceContexts[0].tableKey]:{sport:'basketball',provider:'ESPN',leagueName:'NBA',source:donor.standings[0].source,checkedAt:donor.standings[0].checkedAt,rows:donor.standings}}};
 const footballArchive={footballRankHistory:{[espn.tableKeys[0]]:{'2026-12-01':{checkedAt:'2026-12-01T08:00:00Z',source:'https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026&groups=50',ranks:{'1':['overall','2026',4],'2':['overall','2026',8]}}}}};
 const basketballKey=native.sourceContexts[0].tableKey;
 const historicalSource='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2026&groups=50';
 const historicalTable={...cache.tables[basketballKey],source:historicalSource,rows:donor.standings.map(v=>({...v,source:historicalSource}))};
 const basketballState={tables:{[basketballKey]:historicalTable}};
 const firstBasketball=buildOverlay('basketball',[],[],{},'2026-12-01',basketballState);
 const laterTable={...historicalTable,checkedAt:'2026-12-01T14:00:00Z',rows:historicalTable.rows.map(v=>({...v,checkedAt:'2026-12-01T14:00:00Z',rank:v.rank+1}))};
 const savedContext={contexts:{[native.id]:{aId:native.aId,bId:native.bId,start:native.start,sourceContexts:native.sourceContexts}}};
 const withoutContext={...native,sourceContexts:[]};
 const volleyKey='ESPN|volleyball/womens-college-volleyball|2026';
 const volley={...native,gender:'women',competition:'NCAA Women',sourceContexts:[{...native.sourceContexts[0],tableKey:volleyKey,leagueName:'NCAA Women'}]};
 const volleySource='https://site.api.espn.com/apis/v2/sports/volleyball/womens-college-volleyball/standings?season=2026';
 const volleyTable={sport:'volleyball',provider:'ESPN',leagueName:volley.competition,source:volleySource,checkedAt:'2026-12-01T08:00:00Z',rows:donor.standings.map(v=>({...v,gender:'women',league:volley.competition,source:volleySource}))};
 const volleyState={tables:{[volleyKey]:volleyTable}};
 const volleyFirst=buildOverlay('volleyball',[],[],{},'2026-12-01',volleyState);
 const scoresVolleyKey='Scores24|volleyball|test-league',scoresVolleySource='https://scores24.live/en/volleyball/l-test-league/standings';
 const scoresVolley={...volley,provider:'Scores24',season:'2026',sourceContexts:[{provider:'Scores24',tableKey:scoresVolleyKey,leagueName:volley.competition,teamIds:['1','2']}]};
 const scoresVolleyTable={...volleyTable,provider:'Scores24',source:scoresVolleySource,rows:volleyTable.rows.map(v=>({...v,provider:'Scores24',source:scoresVolleySource}))};
 const scoresVolleyState={tables:{[scoresVolleyKey]:scoresVolleyTable}};
 const scoresVolleyFirst=buildOverlay('volleyball',[],[],{},'2026-12-01',scoresVolleyState);
 const scoresBasketKey='Scores24|basketball|nba';
 const scoresBasketSource='https://scores24.live/en/basketball/l-nba/standings';
 const scoresBasket={...native,provider:'Scores24',season:'2026',sourceContexts:[{provider:'Scores24',tableKey:scoresBasketKey,leagueName:native.competition,teamIds:['1','2']}]};
 const scoresBasketTable={sport:'basketball',provider:'Scores24',leagueName:native.competition,source:scoresBasketSource,checkedAt:'2026-12-01T08:00:00Z',rows:donor.standings.map(v=>({...v,provider:'Scores24',source:scoresBasketSource}))};
 const scoresBasketState={tables:{[scoresBasketKey]:scoresBasketTable}};
 const scoresBasketFirst=buildOverlay('basketball',[],[],{},'2026-12-01',scoresBasketState);
 const apiSource='https://api-sports.io/sports/basketball';
 const apiCanonical={...native,a:'Alpha',b:'Beta',score:[80,70],winner:1,status:'completed'};
 const apiFixture={...apiCanonical,id:'api-basketball-99',sourceMatchId:'99',canonicalId:apiCanonical.id,provider:'API-Basketball',source:apiSource,mappingStatus:'matched',leagueId:'12',season:'2026',checkedAt:'2026-12-01T12:00:00Z',historicalRanks:['1','2'].map((id,i)=>({rank:i+1,teamId:id,leagueId:'12',league:'12',season:'2026',stage:'Regular',scope:'Regular',group:'A',provider:'API-Basketball',source:apiSource,basis:'observed_native_standings_before_kickoff',checkedAt:'2026-12-01T08:00:00Z'}))};
 const apiBoard={sport:'basketball',provider:'API-Basketball',source:apiSource,sourceOnly:true,date:apiFixture.date,matches:[apiFixture]};
 const apiReview=(f=apiFixture,blocked=new Set())=>apiBasketballRankReview([apiCanonical],[{doc:{...apiBoard,matches:[f]},blocked}]);
 const scoresFootballKey='Scores24|football|test-league',scoresFootballSource='https://scores24.live/en/soccer/l-test-league/standings';
 const scoresFootball={...scoresVolley,id:'scores24-football-99',sourceContexts:[{...scoresVolley.sourceContexts[0],tableKey:scoresFootballKey,providerMatchId:'99',leagueSlug:'test-league',sourceTeamIds:['1','2']}]};
 const scoresFootballTable={...scoresVolleyTable,sport:'football',source:scoresFootballSource,rows:scoresVolleyTable.rows.map(v=>({...v,source:scoresFootballSource}))};
 const scoresFootballState={tables:{[scoresFootballKey]:scoresFootballTable}};
 const scoresFootballFirst=buildOverlay('football',[],[],{},'2026-12-01',scoresFootballState);
 const boundQuote={provider:'Scores24',source:'https://scores24.live/en/volleyball/odds',market:'match_winner',identityVerified:true,sameBookmaker:true,phase:'source_display',stage:'prematch',checkedAt:'2026-12-01T09:00:00Z',sourceMatchId:'123',teamIds:['1','2'],sourceTeamIds:['1','2'],sides:[{price:1.8,bookmaker:'Test'},{price:2.1,bookmaker:'Test'}]};
 const quoteFixture={...r,id:'scores24-volleyball-123',provider:'Scores24'};
 const quote={...boundQuote,rowBinding:Object.fromEntries(['id','provider','aId','bId','start'].map(k=>[k,quoteFixture[k]]))};
 const quoteState={offers:{[quoteFixture.id]:[quote]}};
 const bucketDonor={...donor,standings:donor.standings.map(v=>({...v,checkedAt:'2026-11-30T12:00:00Z'}))};
 const oldBucketDonor={...donor,standings:donor.standings.map(v=>({...v,checkedAt:'2026-11-29T12:00:00Z'}))};
 const bucketIndex=nativeTableArchive('basketball',[bucketDonor,oldBucketDonor]);
 const planTest=buildOverlay('football',[late,second],[old]).coverage.leagueRecoveryPlan;
 const alertExample={kind:'same_cohort_loss',metric:'both',completed:10,before:8,after:6,lost:2};
 const alertDay=regressionHistory([],{sameCohortChecked:true,dailyCompared:false,alerts:[alertExample]},'2026-12-01');
 const checks={
  alertHistorySameDay:regressionHistory(alertDay,{sameCohortChecked:true,dailyCompared:false,alerts:[]},'2026-12-01')[0].alerts.length===1,
  alertHistoryNoInflation:regressionHistory(alertDay,{sameCohortChecked:true,dailyCompared:false,alerts:[alertExample]},'2026-12-01')[0].alerts[0].lost===2,
  alertHistoryWorstDrop:regressionHistory(alertDay,{sameCohortChecked:true,dailyCompared:false,alerts:[{...alertExample,after:5,lost:3}]},'2026-12-01')[0].alerts[0].lost===3,
  alertHistoryExpires:regressionHistory(alertDay,{sameCohortChecked:false,dailyCompared:false,alerts:[]},'2027-04-01').length===1,
  alertHistoryRejectMalformed:regressionHistory([],{sameCohortChecked:true,dailyCompared:false,alerts:[{...alertExample,lost:9}]},'2026-12-01')[0].alerts.length===0,
  alertHistoryFirstRun:day1.regressionHistory.length===1&&day1.regressionHistory[0].checked===false,
  alertHistoryCrossSport:buildOverlay('basketball',[],[],{version:1,sport:'football',regressionHistory:alertDay},'2026-12-02').regressionHistory.length===1,
  planSeparateBottlenecks:planTest.some(p=>p.competition==='League'&&p.oddsOnly===1&&p.rankOnly===0)&&planTest.some(p=>p.competition==='Other league'&&p.rankOnly===1&&p.oddsOnly===0),
  planNoDoubleCount:buildOverlay('football',[late],[]).coverage.leagueRecoveryPlan[0].bothMissing===1&&buildOverlay('football',[late],[]).coverage.leagueRecoveryPlan[0].reviewMatches===1,
  planIdentity:buildOverlay('football',[{...late,kickoffConfirmed:false}],[]).coverage.leagueRecoveryPlan[0].identityReview===1,
  planEmpty:buildOverlay('football',[late],[pricedDaily]).coverage.leagueRecoveryPlan.length===0,
  performanceWindowBoundary:nativeTablePair(native,'basketball',bucketIndex).length===2,
  performanceWindowRejectOld:nativeTablePair({...native,start:'2026-12-01T12:00:01Z'},'basketball',bucketIndex).length===0,
  performanceOnlyTwoDays:(()=>{const key=nativeTableContext(native,'basketball').key,day=Math.floor(time(native.start)/86400000),buckets=bucketIndex.get(key);return buckets.has(day-2)&&!buckets.has(day)&&buckets.has(day-1)})(),
  performanceBaselineCounts:(()=>{const ids=new Map([[r.id,new Set([identity(r)])]]),index=new Map(),labels=new Map(),full=coverageReport([r],ids,index,labels),lean=coverageReport([r],ids,index,labels,true,true);return JSON.stringify(full.groups)===JSON.stringify(lean.groups)&&full.completed===lean.completed&&full.both===lean.both&&full.recovery.length===1&&lean.recovery.length===0})(),
  boundOddsCache:buildOverlay('volleyball',[quoteFixture],[],{},null,quoteState).coverage.preOddsAB===1,
  boundOddsDaily:buildOverlay('volleyball',[quoteFixture],[{...quoteFixture,priceQuotes:[quote]}]).coverage.preOddsAB===1,
  boundOddsNoBinding:boundPrematchQuotes(quoteFixture,{offers:{[quoteFixture.id]:[{...quote,rowBinding:null}]}},'volleyball').length===0,
  boundOddsWrongSide:boundPrematchQuotes(quoteFixture,{offers:{[quoteFixture.id]:[{...quote,teamIds:['2','1']}]}},'volleyball').length===0,
  boundOddsWrongKickoff:boundPrematchQuotes({...quoteFixture,start:'2026-12-01T13:00:00Z'},quoteState,'volleyball').length===0,
  boundOddsLive:boundPrematchQuotes({...quoteFixture,priceQuotes:[{...quote,inPlay:true}]},null,'volleyball').length===0,
  boundOddsUnknownPhase:boundPrematchQuotes({...quoteFixture,priceQuotes:[{...quote,stage:null}]},null,'volleyball').length===0,
  boundOddsMixedBooks:boundPrematchQuotes({...quoteFixture,priceQuotes:[{...quote,sides:[quote.sides[0],{...quote.sides[1],bookmaker:'Other'}]}]},null,'volleyball').length===0,
  boundOddsNoProjection:boundPrematchQuotes({...quoteFixture,priceQuotes:[{...quote,dailyArchiveBridge:true}]},null,'volleyball').length===0,
  boundOddsConflict:buildOverlay('volleyball',[quoteFixture],[{...quoteFixture,priceQuotes:[quote,{...quote,sides:[{...quote.sides[0],price:1.9},quote.sides[1]]}]}]).coverage.preOddsAB===0,
  scoresFootballHistory:buildOverlay('football',[scoresFootball],[],scoresFootballFirst,'2026-12-02').coverage.both===1,
  scoresFootballCurrentCache:buildOverlay('football',[scoresFootball],[],{},'2026-12-01',scoresFootballState).coverage.both===1,
  scoresFootballWrongSeason:buildOverlay('football',[{...scoresFootball,season:'2027'}],[],scoresFootballFirst,'2026-12-02').coverage.both===0,
  scoresFootballWrongMatch:buildOverlay('football',[{...scoresFootball,id:'scores24-football-100'}],[],scoresFootballFirst,'2026-12-02').coverage.both===0,
  scoresFootballWrongTeams:buildOverlay('football',[{...scoresFootball,sourceContexts:[{...scoresFootball.sourceContexts[0],sourceTeamIds:['2','1']}]}],[],scoresFootballFirst,'2026-12-02').coverage.both===0,
  scoresFootballWrongTime:buildOverlay('football',[{...scoresFootball,start:'2026-12-01T07:00:00Z'}],[],scoresFootballFirst,'2026-12-02').coverage.both===0,
  scoresFootballWrongSource:observedTableHistory('football',[],{tables:{[scoresFootballKey]:{...scoresFootballTable,source:'https://scores24.live/en/football/l-test-league/standings'}}},'2026-12-01').length===0,
  apiRankReviewExact:apiReview().exactCanonicalPairs===1,
  apiRankReviewMissingBoth:(()=>{const q=apiBasketballRankReview([apiCanonical],[{doc:apiBoard,blocked:new Set()}],buildOverlay('basketball',[apiCanonical],[]));return q.gaps.missingBoth===1&&q.groups[0].missingBoth===1&&q.candidates[0].canonicalRankStatus==='missingBoth'})(),
  apiRankReviewAlreadyBoth:(()=>{const q=apiBasketballRankReview([apiCanonical],[{doc:apiBoard,blocked:new Set()}],buildOverlay('basketball',[apiCanonical],[{...apiCanonical,standings:[s(4),s(8)]}]));return q.gaps.alreadyBoth===1&&q.gaps.missingBoth===0})(),
  apiRankReviewUnknown:apiReview().gaps.unknown===1,
  apiRankReviewDuplicateCanonical:apiBasketballRankReview([apiCanonical,{...apiCanonical,sourceConflicts:true}],[{doc:apiBoard,blocked:new Set()}]).exactCanonicalPairs===0,
  apiRankReviewMissingTeamId:apiReview({...apiFixture,aId:null,historicalRanks:[{...apiFixture.historicalRanks[0],teamId:null},apiFixture.historicalRanks[1]]}).exactCanonicalPairs===0,
  apiRankReviewQuarantine:apiReview(apiFixture,new Set(['99'])).quarantined===1,
  apiRankReviewWrongScore:apiReview({...apiFixture,score:[70,80]}).exactCanonicalPairs===0,
  apiRankReviewWrongTeam:apiReview({...apiFixture,a:'Other'}).exactCanonicalPairs===0,
  apiRankReviewWrongScope:apiReview({...apiFixture,historicalRanks:[apiFixture.historicalRanks[0],{...apiFixture.historicalRanks[1],group:'B'}]}).exactCanonicalPairs===0,
  apiRankReviewNoPromotion:buildOverlay('basketball',[apiCanonical],[]).coverage.both===0,
  scoresBasketHistoryRetained:buildOverlay('basketball',[scoresBasket],[],scoresBasketFirst,'2026-12-02').coverage.both===1,
  scoresBasketHistoryWrongSeason:buildOverlay('basketball',[{...scoresBasket,season:'2027'}],[],scoresBasketFirst,'2026-12-02').coverage.both===0,
  scoresBasketHistoryMissingSeason:buildOverlay('basketball',[{...scoresBasket,season:null}],[],scoresBasketFirst,'2026-12-02').coverage.both===0,
  scoresBasketHistoryNoBackdate:buildOverlay('basketball',[{...scoresBasket,start:'2026-12-01T07:00:00Z'}],[],scoresBasketFirst,'2026-12-02').coverage.both===0,
  scoresBasketHistoryNoCrossSport:observedTableHistory('volleyball',[],scoresBasketState,'2026-12-01').length===0,
  scoresBasketHistoryWrongSource:observedTableHistory('basketball',[],{tables:{[scoresBasketKey]:{...scoresBasketTable,source:'https://scores24.live/en/volleyball/l-nba/standings'}}},'2026-12-01').length===0,
  scoresVolleyRetained:buildOverlay('volleyball',[scoresVolley],[],scoresVolleyFirst,'2026-12-02',null).coverage.both===1,
  scoresVolleyWrongSeason:buildOverlay('volleyball',[{...scoresVolley,season:'2027'}],[],scoresVolleyFirst,'2026-12-02',null).coverage.both===0,
  scoresVolleyUnknownSeason:buildOverlay('volleyball',[{...scoresVolley,season:null}],[],scoresVolleyFirst,'2026-12-02',null).coverage.both===0,
  scoresVolleyLate:buildOverlay('volleyball',[{...scoresVolley,start:'2026-12-01T07:00:00Z'}],[],scoresVolleyFirst,'2026-12-02',null).coverage.both===0,
  scoresVolleyWrongSource:observedTableHistory('volleyball',[],{tables:{[scoresVolleyKey]:{...scoresVolleyTable,source:'https://example.com'}}},'2026-12-01').length===0,
  scoresVolleyDuplicate:(()=>{const h=observedTableHistory('volleyball',[],{tables:{[scoresVolleyKey]:{...scoresVolleyTable,rows:[...scoresVolleyTable.rows,{...scoresVolleyTable.rows[0],rank:null}]}}},'2026-12-01');return observedHistoryPair(scoresVolley,'volleyball',new Map(h.map(v=>[v.key,v.tables]))).length===0})(),
  volleyObservedRetained:buildOverlay('volleyball',[volley],[],volleyFirst,'2026-12-02').coverage.both===1,
  volleyObservedNoBackdate:buildOverlay('volleyball',[{...volley,start:'2026-12-01T07:00:00Z'}],[],volleyFirst,'2026-12-02').coverage.both===0,
  volleyObservedNoCrossSport:observedTableHistory('basketball',[],volleyState,'2026-12-01').length===0,
  volleyObservedRetention:observedTableHistory('volleyball',volleyFirst.volleyballTableHistory,null,'2027-04-01').length===0,
  restoreNativeFromCache:buildOverlay('basketball',[withoutContext],[donor],{},null,savedContext).coverage.both===1,
  restoreNativeRejectWrongStart:restoreNativeContext({...withoutContext,start:'2026-12-01T13:00:00Z'},savedContext).sourceContexts.length===0,
  restoreNativeRejectReversed:restoreNativeContext({...withoutContext,aId:'2',bId:'1'},savedContext).sourceContexts.length===0,
  restoreNativeKeepExisting:restoreNativeContext({...withoutContext,sourceContexts:[{...native.sourceContexts[0],tableEligible:false}]},savedContext).sourceContexts[0].tableEligible===false,
  restoreNativeRejectDifferentTable:restoreNativeContext({...withoutContext,tableKeys:['other']},savedContext).sourceContexts.length===0,
  restoreNativeNoMutation:withoutContext.sourceContexts.length===0,
  hourlyNativeConflictNoCacheBypass:(()=>{const conflict={...historicalTable,rows:historicalTable.rows.map(v=>({...v,rank:v.rank+1}))};const q=buildOverlay('basketball',[{...native,standings:historicalTable.rows}],[],firstBasketball,'2026-12-01',{tables:{[basketballKey]:conflict}});return q.coverage.both===0&&q.entries[0].rankConflicts.every(Boolean)&&q.coverage.rankGapReasons.A.conflicting_candidates===1})(),
  hourlyNativeConflictPersists:(()=>{const conflict={...historicalTable,rows:historicalTable.rows.map(v=>({...v,rank:v.rank+1}))};const q=buildOverlay('basketball',[native],[],firstBasketball,'2026-12-01',{tables:{[basketballKey]:conflict}});const next=buildOverlay('basketball',[{...native,standings:historicalTable.rows}],[],{...q,basketballTableHistory:[]},'2026-12-02');return next.coverage.both===0&&next.entries[0].rankConflicts.every(Boolean)})(),
  hourlyNativeRetainsTwo:(()=>{const h=observedTableHistory('basketball',firstBasketball.basketballTableHistory,{tables:{[basketballKey]:laterTable}},'2026-12-01');return h[0].tables.length===2})(),
  hourlyNativeSelectsLatestBeforeKickoff:(()=>{const h=observedTableHistory('basketball',firstBasketball.basketballTableHistory,{tables:{[basketballKey]:laterTable}},'2026-12-01');const pair=observedHistoryPair({...native,start:'2026-12-01T15:00:00Z'},'basketball',new Map(h.map(v=>[v.key,v.tables])));return pair.length===2&&pair[0].checkedAt===laterTable.checkedAt})(),
  hourlyNativeRejectsConflictingSameInstant:(()=>{const conflicting={...historicalTable,rows:historicalTable.rows.map(v=>({...v,rank:v.rank+1}))};const h=observedTableHistory('basketball',firstBasketball.basketballTableHistory,{tables:{[basketballKey]:conflicting}},'2026-12-01');return h[0].tables[0].conflicting===true&&observedHistoryPair(native,'basketball',new Map(h.map(v=>[v.key,v.tables]))).length===0})(),
  basketballHistoryRetained:buildOverlay('basketball',[native],[],firstBasketball,'2026-12-02',null).coverage.both===1,
  basketballHistorySurvivesLateCache:buildOverlay('basketball',[native],[],firstBasketball,'2026-12-02',{tables:{[basketballKey]:laterTable}}).coverage.both===1,
  basketballHistoryNoBackdate:buildOverlay('basketball',[{...native,start:'2026-12-01T07:00:00Z'}],[],firstBasketball,'2026-12-02',null).coverage.both===0,
  basketballHistoryRetention:basketballTableHistory(firstBasketball.basketballTableHistory,null,'2027-04-01').length===0,
  basketballHistoryRejectSource:basketballTableHistory([],cache,'2026-12-01').length===0,
  basketballHistoryRejectDuplicate:(()=>{const h=basketballTableHistory([],{tables:{[basketballKey]:{...historicalTable,rows:[...historicalTable.rows,historicalTable.rows[0]]}}},'2026-12-01');return basketballHistoryPair(native,new Map(h.map(v=>[v.key,v.tables]))).length===0})(),
  basketballHistoryNoCrossSport:!buildOverlay('volleyball',[],[],firstBasketball,'2026-12-02',basketballState).basketballTableHistory,
  cacheRecover:buildOverlay('basketball',[native],[],{},null,cache).coverage.both===1,
  cacheRejectLate:cachedNativePair({...native,start:'2026-12-01T07:00:00Z'},'basketball',cache).length===0,
  cacheRejectOld:cachedNativePair({...native,start:'2026-12-03T12:00:00Z'},'basketball',cache).length===0,
  cacheRejectWrongSport:cachedNativePair(native,'volleyball',cache).length===0,
  cacheRejectDuplicate:(()=>{const k=native.sourceContexts[0].tableKey;return cachedNativePair(native,'basketball',{tables:{[k]:{...cache.tables[k],rows:[...donor.standings,donor.standings[0]]}}}).length===0})(),
  cacheRejectScope:(()=>{const k=native.sourceContexts[0].tableKey;return cachedNativePair(native,'basketball',{tables:{[k]:{...cache.tables[k],rows:[donor.standings[0],{...donor.standings[1],scope:'East'}]}}}).length===0})(),
  nativeTableRecover:buildOverlay('basketball',[native],[donor]).coverage.both===1,
  nativeTableRecoverLaterFixture:buildOverlay('basketball',[native],[{...donor,start:'2026-12-01T06:00:00Z'}]).coverage.both===1,
  nativeTableNeverBackdateDonor:buildOverlay('basketball',[{...donor,start:'2026-12-01T06:00:00Z'}],[]).coverage.both===0,
  nativeScores24SeasonGuard:(()=>{const row={...native,provider:'Scores24',season:'2026',sourceContexts:[{provider:'Scores24',tableKey:'Scores24|basketball|nba',leagueName:'NBA',teamIds:['1','2']}]};const other={...row,id:'scores-donor',standings:[{...nativeStanding('1',4),provider:'Scores24'},{...nativeStanding('2',8),provider:'Scores24'}]};return buildOverlay('basketball',[row],[other]).coverage.both===1&&buildOverlay('basketball',[{...row,season:'2027'}],[other]).coverage.both===0&&buildOverlay('basketball',[{...row,season:null}],[other]).coverage.both===0})(),
  nativeTableRejectCrossGender:buildOverlay('basketball',[{...native,gender:'women'}],[donor]).coverage.both===0,
  nativeTableRejectWrongTable:buildOverlay('basketball',[{...native,sourceContexts:[{...native.sourceContexts[0],tableKey:'ESPN|basketball/nba-other|2026'}]}],[donor]).coverage.both===0,
  nativeTableRejectLate:buildOverlay('basketball',[{...native,start:'2026-12-01T07:00:00Z'}],[donor]).coverage.both===0,
  nativeTableRejectOld:buildOverlay('basketball',[{...native,start:'2026-12-03T12:00:00Z'}],[donor]).coverage.both===0,
  nativeTableRejectAmbiguous:buildOverlay('basketball',[native],[donor,{...donor,id:'other',standings:[nativeStanding('1',5),nativeStanding('2',8)]}]).coverage.both===0,
  persistentSideRankConflict:(()=>{const q=buildOverlay('football',[late],[old],conflictingRank);return q.entries[0].ranks[0]===null&&q.entries[0].ranks[1].rank===8&&q.entries[0].rankSideConflictAt[0]&&q.entries[0].rankSideConflictAt[1]===null})(),
  sideRankConflictNoCandidates:(()=>{const q=buildOverlay('football',[late],[],conflictingRank);return q.entries[0].rankConflicts[0]===true&&q.entries[0].ranks[1].rank===8})(),
  newerSideRankResolvesConflict:(()=>{const q=buildOverlay('football',[late],[{...old,standings:[s(5,'2026-12-01T11:00:00Z'),s(8)]}],conflictingRank);return q.entries[0].ranks[0].rank===5&&q.coverage.both===1})(),
  explicitRankConflict:conflictingRank.entries[0]?.rankConflicts?.[0]===true&&conflictingRank.entries[0]?.ranks[0]===null,
  persistentOddsConflict:(()=>{const next=buildOverlay('football',[late],[pricedDaily],conflictingPrice);return next.coverage.preOddsAB===0&&next.entries[0].prematchConflict===true&&next.coverage.oddsGapReasons.conflicting_candidates===1})(),
  persistentOddsConflictWithoutCandidates:(()=>{const next=buildOverlay('football',[late],[],conflictingPrice);return next.coverage.preOddsAB===0&&next.entries[0].prematchConflictAt==='2026-12-01T09:00:00.000Z'})(),
  newerPrematchQuoteResolvesConflict:(()=>{const next=buildOverlay('football',[late],[{...pricedDaily,priceInfo:{...pricedDaily.priceInfo,checkedAt:'2026-12-01T09:30:00Z'}}],conflictingPrice);return next.coverage.preOddsAB===1&&!next.entries[0].prematchConflict})(),
  liveQuoteCannotResolveConflict:(()=>{const next=buildOverlay('football',[late],[{...pricedDaily,priceInfo:{...pricedDaily.priceInfo,checkedAt:'2026-12-01T09:30:00Z',inPlay:true}}],conflictingPrice);return next.coverage.preOddsAB===0&&next.entries[0].prematchConflict===true})(),
  explicitOddsConflict:conflictingPrice.entries[0]?.prematchConflict===true&&!conflictingPrice.entries[0]?.prematch,
  recoverDailyOdds:buildOverlay('football',[late],[pricedDaily]).coverage.chartReady===1,
  recoverDailyOddsRejectReversed:buildOverlay('football',[late],[{...pricedDaily,aId:'2',bId:'1'}]).coverage.preOddsAB===0,
  recoverDailyOddsRejectLive:buildOverlay('football',[late],[{...pricedDaily,priceInfo:{...pricedDaily.priceInfo,inPlay:true}}]).coverage.preOddsAB===0,
  recoverDailyOddsRejectTie:buildOverlay('football',[late],[pricedDaily,{...pricedDaily,prices:[1.9,2.1]}]).coverage.preOddsAB===0,
  recoverDailyOddsRetain:buildOverlay('football',[late],[],buildOverlay('football',[late],[pricedDaily])).coverage.chartReady===1,
  footballArchiveRecover:buildOverlay('football',[espn],[],{},null,footballArchive).coverage.both===1,
  footballArchiveContextOnly:footballArchivePair({...espn,tableKeys:[],sourceContexts:[{provider:'ESPN',tableKey:espn.tableKeys[0],teamIds:['1','2'],leagueName:espn.competition,feed:'soccer/eng.1',seasonYear:2026}]},footballArchive).length===2,
  footballArchiveRejectLate:footballArchivePair({...espn,start:'2026-12-01T08:00:00Z'},footballArchive).length===0,
  footballArchiveRejectOld:footballArchivePair({...espn,start:'2026-12-03T12:00:00Z'},footballArchive).length===0,
  footballArchiveRejectWrongKey:footballArchivePair({...espn,tableKeys:['ESPN|soccer/eng.2|2026']},footballArchive).length===0,
  footballArchiveRejectMissingTeam:footballArchivePair({...espn,bId:'999'},footballArchive).length===0,
  footballArchiveRejectScope:(()=>{const st=JSON.parse(JSON.stringify(footballArchive));st.footballRankHistory[espn.tableKeys[0]]['2026-12-01'].ranks['2'][0]='other';return footballArchivePair(espn,st).length===0})(),
  retainedEspn:buildOverlay('football',[bound],[]).coverage.both===1,
  retainedEspnNoOtherSport:buildOverlay('basketball',[bound],[]).coverage.both===0,
  retainedEspnRejectBinding:['matchId','start','tableKey'].every(k=>retainedFootballRanks({...bound,preKickoffRanks:{...evidence,[k]:'wrong'}}).length===0),
  retainedEspnRejectLate:retainedFootballRanks({...bound,preKickoffRanks:{...evidence,checkedAt:espn.start}}).length===0,
  retainedEspnRejectOld:retainedFootballRanks({...bound,preKickoffRanks:{...evidence,checkedAt:'2026-11-29T08:00:00Z'}}).length===0,
  retainedEspnRejectReverse:retainedFootballRanks({...bound,preKickoffRanks:{...evidence,teamIds:['2','1']}}).length===0,
  retainedEspnRejectAmbiguous:retainedFootballRanks({...bound,tableKeys:[...espn.tableKeys,'ESPN|soccer/eng.2|2026']}).length===0,
  preMatch:a.entries[0]?.ranks[0]?.rank===4&&a.coverage.both===1,
  rejectLate:buildOverlay('football',[late],[]).entries.length===0,
  retain:buildOverlay('football',[late],[],a).entries[0]?.ranks[1]?.rank===8,
  rejectChanged:buildOverlay('football',[late],[{...old,start:'2026-12-01T11:00:00Z'}]).entries.length===0,
  rejectReversed:buildOverlay('football',[late],[{...old,aId:'2',bId:'1'}]).entries.length===0,
  rejectConflict:buildOverlay('football',[late],[{...old,sourceConflicts:true}]).entries.length===0,
  rejectTie:selectRank([s(1),s(2)],time(r.start))===null,
  rejectFutureEffective:selectRank([{...s(3),effectiveAt:'2026-12-02T00:00:00Z'}],time(r.start))===null,
  threeSports:sports.every(sp=>buildOverlay(sp,[late],[old]).coverage.bothPct===100),
  missingNotZero:buildOverlay('basketball',[],[]).coverage.bothPct===null,
  groupCounts:grouped.groups.length===2&&grouped.completed===2&&grouped.both===1&&grouped.bothPct===50,
  priorityGap:grouped.groups[0].competition==='Other league'&&grouped.groups[0].missingBothTarget===1,
  targetBreakdown:grouped.missingRankATarget===1&&grouped.missingRankBTarget===1&&grouped.missingPreOddsTarget===1&&grouped.missingComparableTarget===1&&grouped.missingChartTarget===2,
  recoveryQueue:grouped.recoveryCount===2&&grouped.recovery.find(x=>x.id==='m1')?.reasons.join(',')==='missing_prematch_odds'&&grouped.recovery.find(x=>x.id==='m2')?.reasons.join(',')==='missing_rank_a,missing_rank_b',
  recoveryScope:buildOverlay('basketball',[late],[{...old,standings:[{...s(4),group:'East'},{...s(8),group:'West'}]}]).coverage.recovery[0]?.reasons.includes('rank_scope_review'),
  recoveryIdentity:buildOverlay('football',[{...late,kickoffConfirmed:false}],[]).coverage.recovery[0]?.reasons.join(',')==='identity_review',
  preOdds:grouped.preOddsAB===1&&grouped.preOddsABPct===50,
  seasonKnown:grouped.groups.some(g=>g.season==='2025/26'&&g.gender==='women'),
  seasonUnknown:buildOverlay('volleyball',[late],[]).coverage.groups[0].season==='Unknown',
  chartReady:buildOverlay('football',[{...late,prices:[1.8,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-12-01T09:00:00Z'}}],[old]).coverage.chartReady===1,
  crossGroupNotComparable:buildOverlay('basketball',[late],[{...old,standings:[{...s(4),group:'East'},{...s(8),group:'West'}]}]).coverage.comparableRanks===0,
  priorityRecovery:grouped.recoveryPriority.length===2&&grouped.recoveryPriority[0].competition==='Other league'&&grouped.recoveryPriority[0].rankRecovery===1&&grouped.recoveryPriority[0].matches===1&&grouped.recoveryPriority[0].missingChartTarget===1,
  priorityIdentity:buildOverlay('football',[{...late,kickoffConfirmed:false}],[]).coverage.recoveryPriority[0].identityReview===1,
  priorityNoDoubleCount:buildOverlay('football',[late],[]).coverage.recoveryPriority[0].matches===1&&buildOverlay('football',[late],[]).coverage.recoveryPriority[0].rankRecovery===1,
  recoveryBaseline: a.coverage.archiveRecoveryComparison.metrics.both.before===0&&a.coverage.archiveRecoveryComparison.metrics.both.after===1&&a.coverage.archiveRecoveryComparison.metrics.both.net===1&&!a.coverage.archiveRecoveryComparison.previousOverlayAvailable,
  recoveryRetained:buildOverlay('football',[late],[],a).coverage.archiveRecoveryComparison.metrics.both.net===0,
  recoveryConflictLoss:buildOverlay('football',[late],[{...old,standings:[s(3),s(8)]}],a).coverage.archiveRecoveryComparison.metrics.both.net===-1,
  trendDays:day2.coverageTrend.length===2&&day2.coverageTrend[0].both===0&&day2.coverageTrend[1].both===1&&day2.coverageTrend[1].day==='2026-12-03',
  trendSameDay:sameDay.coverageTrend.length===2,
  trendOtherSport:buildOverlay('basketball',[late],[old],day2,'2026-12-03').coverageTrend.length===1,
  trendInvalid:coverageTrend([{...day2.coverageTrend[0],both:99},{...day2.coverageTrend[0],day:'2026-12-04'}],day2.coverage,'2026-12-03').length===1,
  groupRecoveryFirstRun:a.coverage.archiveRecoveryComparison.groups[0].metrics.both.before===null&&a.coverage.archiveRecoveryComparison.groups[0].metrics.both.after===1,
  groupRecoveryStableSeason:(()=>{const prior=buildOverlay('football',[late],[]);const next=buildOverlay('football',[late],[old],prior);const g=next.coverage.archiveRecoveryComparison.groups[0];return g.season==='2026'&&g.completed===1&&g.metrics.both.before===0&&g.metrics.both.net===1})(),
  groupRecoveryLoss:buildOverlay('football',[late],[{...old,standings:[s(3),s(8)]}],a).coverage.archiveRecoveryComparison.groups[0].metrics.both.net===-1,
  groupRecoverySum:(()=>{const next=buildOverlay('football',[late,second],[old],buildOverlay('football',[late,second],[]));const d=next.coverage.archiveRecoveryComparison;return metricsSum(d.groups,'both')===d.metrics.both.net;function metricsSum(gs,k){return gs.reduce((n,g)=>n+g.metrics[k].net,0)}})(),
  gapLate:buildOverlay('football',[late],[]).coverage.rankGapReasons.A.observed_at_or_after_start===1,
  gapMissing:buildOverlay('football',[second],[]).coverage.rankGapReasons.B.no_candidate===1,
  gapConflict:buildOverlay('football',[late],[old,{...old,standings:[s(3),s(8)]}]).coverage.rankGapReasons.A.conflicting_candidates===1,
  gapIdentity:buildOverlay('football',[{...late,kickoffConfirmed:false}],[]).coverage.rankGapReasons.identityReview===1,
  oddsGapNoCandidate:buildOverlay('football',[late],[]).coverage.oddsGapReasons.no_candidate===1,
  oddsGapConflict:buildOverlay('football',[late],[pricedDaily,{...pricedDaily,prices:[1.9,2.1]}]).coverage.oddsGapReasons.conflicting_candidates===1,
  oddsGapLive:buildOverlay('football',[late],[{...pricedDaily,priceInfo:{...pricedDaily.priceInfo,inPlay:true}}]).coverage.oddsGapReasons.live_observation===1,
  oddsComparison:buildOverlay('football',[late],[pricedDaily]).coverage.archiveRecoveryComparison.metrics.preOddsAB.net===1,
  leagueTrendDates:day2.leagueCoverageTrend.length===2&&day2.leagueCoverageTrend[0].groups[0][3]==='Unknown'&&day2.leagueCoverageTrend[1].groups[0][3]==='2026',
  leagueTrendSameDay:sameDay.leagueCoverageTrend.length===2,
  leagueTrendOtherSport:buildOverlay('basketball',[late],[old],day2,'2026-12-03').leagueCoverageTrend.length===1,
  leagueTrendRetention:leagueCoverageTrend(day2.leagueCoverageTrend,day2.coverage,'2027-03-04').length===1,
  leagueTrendRejectInvalid:leagueCoverageTrend([{day:'2026-12-01',groups:[[1]]}],day2.coverage,'2026-12-03').length===1,
  leagueTrendTotals:(()=>{try{leagueCoverageTrend([], {...day2.coverage,completed:99},'2026-12-03');return false}catch(e){return true}})(),
  regressionFirstRun:a.coverage.regression.status==='no_baseline',
  regressionExactLoss:buildOverlay('football',[late],[{...old,standings:[s(3),s(8)]}],a).coverage.regression.alerts.some(v=>v.kind==='same_cohort_loss'&&v.metric==='both'&&v.lost===1),
  regressionRetained:buildOverlay('football',[late],[],a).coverage.regression.status==='no_alert',
  regressionDailyRate:(()=>{const q=buildOverlay('football',[late,second],[old],day2,'2026-12-04');return q.coverage.regression.alerts.some(v=>v.kind==='daily_rate_drop'&&v.metric==='both'&&v.dropPP===50&&v.beforeCompleted===1&&v.afterCompleted===2)&&!q.coverage.regression.alerts.some(v=>v.kind==='same_cohort_loss'&&v.metric==='both')})(),
  regressionZeroDenominator:buildOverlay('football',[],[],day2,'2026-12-04').coverage.regression.dailyCompared===false,
  duplicateNotCounted:buildOverlay('football',[late,late],[old]).coverage.completed===1
 };
 if(Object.values(checks).some(v=>!v))throw Error(JSON.stringify(checks));
 return checks;
}
function main(args){
 const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
 if(args.includes('--self-test')){console.log(JSON.stringify(selfTest(),null,2));return}
 const rootArg=args.indexOf('--root'),root=rootArg>=0?args[rootArg+1]:'dist',write=args.includes('--write');
 if(!root)throw Error('Missing --root path');
 const reviewArg=args.indexOf('--review-dir'),reviewDir=reviewArg>=0?args[reviewArg+1]:null;
 if(reviewArg>=0&&(!reviewDir||reviewDir.startsWith('--')||write))throw Error('--review-dir requires a directory and cannot be combined with --write');
 if(reviewDir){
  const archiveRoot=fs.realpathSync(root);
  fs.mkdirSync(reviewDir,{recursive:true});
  const reviewRoot=fs.realpathSync(reviewDir);
  if(reviewRoot===archiveRoot||reviewRoot.startsWith(archiveRoot+path.sep))throw Error('Review directory must be outside archive root');
 }
 const read=p=>JSON.parse(z.gunzipSync(fs.readFileSync(p)).toString('utf8'));
 const rows=d=>{if(!Array.isArray(d?.matches))throw Error('Missing matches');return d.matches};
 const cacheArg=args.indexOf('--context-cache');
 const cachePath=cacheArg>=0?args[cacheArg+1]:path.join(path.dirname(root),'data','sports-context.json.gz');
 if(cacheArg>=0&&(!cachePath||cachePath.startsWith('--')||!fs.existsSync(cachePath)))throw Error('Missing context cache');
 const state=fs.existsSync(cachePath)?read(cachePath):null;
 let failed=false;
 for(const sport of sports){
  try{
   const dir=path.join(root,'sports-detail',sport),dailyDir=path.join(root,'sports-daily',sport),output=path.join(dir,'historical-ranks.json.gz');
   const hist=rows(read(path.join(dir,'history.json.gz'))),daily=[];
   let files=0;const errors=[];
   for(const name of fs.readdirSync(dailyDir).sort()){
    if(!/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(name))continue;
    try{for(const r of rows(read(path.join(dailyDir,name))))daily.push(r);files++}catch(e){errors.push(name+': '+e.message)}
   }
   const prev=fs.existsSync(output)?read(output):{};
   const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
   const result=buildOverlay(sport,hist,daily,prev,day,state);
   if(sport==='basketball'){
    const boards=[],folder=path.join(root,'basketball-api');
    if(fs.existsSync(folder))for(const name of fs.readdirSync(folder).sort()){
     if(!/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(name))continue;
     const d=name.slice(0,10),q=path.join(path.dirname(root),'data','basketball-observation-conflicts',d+'.json');
     try{
      const doc=read(path.join(folder,name));if(doc.date!==d)continue;
      const queue=fs.existsSync(q)?JSON.parse(fs.readFileSync(q,'utf8')):{version:1,date:d,entries:{}};
      if(queue.version!==1||queue.date!==d||!queue.entries||typeof queue.entries!=='object'||Array.isArray(queue.entries))continue;
      boards.push({doc,blocked:new Set(Object.keys(queue.entries))});
     }catch(e){console.warn('API-Basketball review skipped '+d+': '+e.message)}
    }
    const {candidates,...summary}=apiBasketballRankReview(hist,boards,result);
    result.coverage.apiBasketballSourceReview=summary;
    if(reviewDir)fs.writeFileSync(path.join(reviewDir,'basketball-api-rank-review.json'),JSON.stringify({ ...summary,candidates},null,2),{flag:'wx'});
   }
   const {recovery,...summary}=result.coverage;
   console.log(JSON.stringify({sport,mode:write?'write':'dry-run',files,errors,entries:result.entries.length,coverageTrendDays:result.coverageTrend.length,leagueCoverageTrendDays:result.leagueCoverageTrend.length,...summary}));
   if(errors.length){failed=true;continue}
   if(write){const tmp=output+'.tmp';fs.writeFileSync(tmp,z.gzipSync(JSON.stringify(result)));fs.renameSync(tmp,output)}
   if(reviewDir){
    const dest=path.join(reviewDir,sport+'-historical-ranks.json.gz');
    fs.writeFileSync(dest,z.gzipSync(JSON.stringify(result)),{flag:'wx'});
   }
  }catch(e){console.error(sport+': '+e.message);failed=true}
 }
 if(failed)process.exitCode=1;
}
if(typeof module!=='undefined')module.exports={identity,validRank,selectRank,prePrices,coverageReport,buildOverlay,coverageTrend,leagueCoverageTrend,selfTest};
if(typeof require!=='undefined'&&require.main===module)main(process.argv.slice(2));
