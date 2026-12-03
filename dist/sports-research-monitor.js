/* RC6: read-only public source and quota monitoring, not provider billing. */
(function(root){
'use strict';
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const time=v=>typeof v==='string'&&/(Z|[+-]\d{2}:\d{2})$/.test(v)&&Number.isFinite(Date.parse(v))?v:null;
const provider=v=>typeof v==='string'&&/^[A-Za-z0-9 ._+-]{1,60}$/.test(v)?v:'Unknown';
const status=v=>['ok','partial','failed','deferred','skipped','attempted','cooldown'].includes(v)?v:'unknown';
function reason(r){const e=typeof r?.error==='string'?r.error:'';
 if(/Retry-After|backoff|cooldown|429|rate.limit/i.test(e))return 'cooldown_or_rate_limit';
 if(/budget|quota|deferred/i.test(e)||r?.status==='deferred')return 'budget_or_deferred';
 if(/403|forbidden|401|unauthorized/i.test(e))return 'access_denied';
 if(/timed?[\s-]*out|timeout/i.test(e))return 'timeout';
 return r?.status==='failed'||r?.error?'other_failure':null;
}
function build(d,report){
 const day=report.window.today,now=Date.parse(report.generatedAt),groups=new Map();
 function add(s,p,r,at){const k=JSON.stringify([s,p]),v=groups.get(k)||{sport:s,provider:p,observedAt:null,observations:0,ok:0,partial:0,failed:0,deferred:0,unknown:0,acceptedReports:0,acceptedSum:null,reasons:{}};
  if(time(at)&&(!v.observedAt||Date.parse(at)>Date.parse(v.observedAt)))v.observedAt=at;
  v.observations++;const st=status(r.status);v[['ok','partial','failed','deferred'].includes(st)?st:'unknown']++;
  const n=count(r.accepted??r.matches);if((st==='ok'||st==='partial')&&n!==null){v.acceptedReports++;v.acceptedSum=(v.acceptedSum??0)+n}
  const why=reason(r);if(why)v.reasons[why]=(v.reasons[why]||0)+1;groups.set(k,v);
 }
 for(const r of Array.isArray(d.reconcile?.sourcePages)?d.reconcile.sourcePages:[])if(r?.sourceDate===day)add('tennis','TennisExplorer archive',{status:r.error?'failed':count(r.matches)!==null?'ok':'unknown',error:r.error,matches:r.matches},r.checkedAt||d.reconcile?.finishedAt);
 for(const sport of ['football','basketball','volleyball','badminton']){const x=d.sports?.sports?.[sport];for(const r of Array.isArray(x?.sources)?x.sources:[])if(r?.date===day)add(sport,provider(r.provider),r,r.checkedAt||x.lastAttemptAt)}
 const sourceRows=[...groups.values()].sort((a,b)=>a.sport.localeCompare(b.sport)||a.provider.localeCompare(b.provider));
 const q=d.quota,m=q?.moviOdds,a=q?.apiSportsDesignOnly,cap=count(m?.internalMonthlyCap),reserved=count(m?.reservedThisMonth),fb=d.fallback?.providerCooldown,until=time(fb?.until);
 const quota={observedAt:time(q?.generatedAt),movi:{enabled:typeof m?.enabled==='boolean'?m.enabled:null,freeAssumption:count(m?.freePlanAssumption),monthlyCap:cap,dailyCap:count(m?.internalDailyCap),plannedPerHour:count(m?.plannedPerHour),reservedMonth:reserved,remainingInternal:cap!==null&&reserved!==null&&reserved<=cap?cap-reserved:null,lastAttemptAt:time(q?.lastAttempt?.attemptedAt),lastStatus:status(q?.lastAttempt?.status)},apiSportsDesign:{dailyCap:count(a?.dailyCapPerSport),reservePerDay:count(a?.reservePerDay),monthly31DayMax:count(a?.monthlyMaxPerSport31Days)}};
 const cooldown={observedAt:time(d.fallback?.checkedAt),status:until&&Date.parse(until)>now&&fb?.status==='cooldown'?'active':'unknown_or_inactive',until,httpStatus:count(fb?.httpStatus),deferredPages:count(d.fallback?.deferredPagesThisRun)};
 const contribution=[],gaps=[];
 for(const s of report.sports){const market=s.sport==='football'?'1x2':'moneyline',v=q?.coverage?.[s.sport],n=count(v?.matches);
  for(const [name,markets] of Object.entries(v?.providerFullMatchContributions||{})){const x=markets?.[market],complete=count(x?.completeOrPresenceMatches),fresh=count(x?.freshCompleteOrPresenceMatches),exclusive=count(x?.exclusiveMatchesAmongNamedProviders);
   if(x?.measurement!=='complete_named_bookmaker_set'||n===null||complete===null||complete>n||fresh===null||fresh>complete||exclusive===null||exclusive>complete)continue;
   contribution.push({sport:s.sport,provider:provider(name),market,matches:n,complete,fresh,exclusive,coverage:n?100*complete/n:null})
  }
  const target=s.sport==='tennis'?90:80,gap=(n,c)=>count(n)!==null&&count(c)!==null&&c<=n?Math.max(0,Math.ceil(n*target/100)-c):null,snapshotNeed=gap(s.snapshot?.matches,s.snapshot?.priced),freshNeed=gap(s.fresh?.matches,s.fresh?.complete),actions=[];
  if(s.status!=='ready')actions.push(s.status==='insufficient_test'?'extend_verified_history':s.status==='incomplete_archive'?'repair_missing_archive_days':'inspect_analysis_inputs');
  if(snapshotNeed===null)actions.push('verify_coverage_evidence');else if(snapshotNeed>0)actions.push('prioritize_missing_snapshot');
  if(freshNeed===null)actions.push('verify_freshness_report');else if(freshNeed>0)actions.push('prioritize_fresh_primary_gap');
  if(sourceRows.some(r=>r.sport===s.sport&&r.reasons.cooldown_or_rate_limit)||cooldown.status==='active'&&['football','basketball'].includes(s.sport))actions.push('respect_existing_cooldown');
  gaps.push({sport:s.sport,target,snapshotNeed,freshNeed,actions});
 }
 gaps.sort((a,b)=>(b.snapshotNeed??-1)-(a.snapshotNeed??-1)||a.sport.localeCompare(b.sport));
 return {schema:'rallybook.research.monitor.v1',day,sourceRows,quota,cooldown,contribution,gaps,sourceFailures:count(d.health?.sourceFailures),detailFailures:count(d.health?.detailFailures),lastReadbackAt:time(d.health?.automation?.lastReadbackAt)};
}
function sheets(m){return [
 {name:'Source observations',rows:[['Sport','Provider','Observed at','Observations','OK','Partial','Failed','Deferred','Unknown','Reports with counts','Accepted sum (overlap possible)','Reason codes'],...m.sourceRows.map(r=>[r.sport,r.provider,r.observedAt,r.observations,r.ok,r.partial,r.failed,r.deferred,r.unknown,r.acceptedReports,r.acceptedSum,JSON.stringify(r.reasons)])]},
 {name:'Quota and cooldown',rows:[['Field','Value'],['Date',m.day],['Quota observed at',m.quota.observedAt],...Object.entries(m.quota.movi).map(([k,v])=>['MoviOdds '+k,v]),...Object.entries(m.quota.apiSportsDesign).map(([k,v])=>['API-Sports design '+k,v]),...Object.entries(m.cooldown).map(([k,v])=>['Fallback '+k,v]),['Last verified readback',m.lastReadbackAt],['Basis','Reservations/internal plans, not account billing or provider remaining credits.']]},
 {name:'Provider contribution',rows:[['Sport','Provider','Market','Canonical matches','Complete','Fresh at plan time','Exclusive among named providers','Coverage %'],...m.contribution.map(r=>[r.sport,r.provider,r.market,r.matches,r.complete,r.fresh,r.exclusive,r.coverage])]},
 {name:'Recovery priorities',rows:[['Sport','Target %','Snapshot gap','Fresh gap at generation','Suggested action codes'],...m.gaps.map(r=>[r.sport,r.target,r.snapshotNeed,r.freshNeed,r.actions.join(' / ')])]}]}
const api={build,reason,sheets};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchMonitor=api;
})(typeof globalThis!=='undefined'?globalThis:this);
