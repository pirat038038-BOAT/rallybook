'use strict';
// Post-refresh review for the existing hourly job. No new scheduler, provider
// calls, canonical writes or publication. Explicit workflow approval required.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
const {coverageReport,coverageTotals,historicalIndex,historicalSeason,playerRecoveryReview,teamRecoveryReview}=require('../dist/football-league-center.js');
const {stageArchive}=require('./football-lineup-stage.cjs');
const pct=(n,d)=>d?100*n/d:null;

// A board refresh attempt is not proof of fresh match data. Report the two separately.
function freshnessReview(boards,dates,now=Date.now(),maxAgeMs=3600000){
 const map=new Map(),duplicates=new Set();
 for(const b of boards||[]){if(b?.sport!=='football'||!dates.includes(b.date)||!Array.isArray(b.matches))continue;if(map.has(b.date))duplicates.add(b.date);map.set(b.date,b)}
 const age=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v))&&Date.parse(v)<=now?now-Date.parse(v):null;
 const daily=dates.map(date=>{
 const b=duplicates.has(date)?null:map.get(date);
 if(!b)return {date,readable:false,connectionStatus:null,attemptAgeMinutes:null,eligible:null,fresh:null,stale:null,unknown:null,pct:null};
 const ids=new Map();for(const r of b.matches)if(typeof r?.id==='string'&&r.id.trim())ids.set(r.id,(ids.get(r.id)||0)+1);
 const rows=b.matches.filter(r=>r&&r.date===date&&ids.get(r.id)===1&&!r.supplemental&&!r.sourceConflicts&&r.kickoffConfirmed!==false&&['scheduled','live'].includes(r.status));
 let fresh=0,stale=0,unknown=0;
 for(const r of rows){const ms=age(r.checkedAt);if(ms===null)unknown++;else if(ms<=maxAgeMs)fresh++;else stale++}
 const a=age(b.attemptedAt);
 return {date,readable:true,connectionStatus:b.connectionStatus??null,attemptAgeMinutes:a===null?null:a/60000,eligible:rows.length,fresh,stale,unknown,pct:pct(fresh,rows.length)};
 });
 const totals=daily.filter(d=>d.readable).reduce((a,d)=>({eligible:a.eligible+d.eligible,fresh:a.fresh+d.fresh,stale:a.stale+d.stale,unknown:a.unknown+d.unknown}),{eligible:0,fresh:0,stale:0,unknown:0});
 return {maxAgeMinutes:maxAgeMs/60000,daily,...totals,pct:pct(totals.fresh,totals.eligible),scope:'Retained scheduled/live rows across readable football boards; checkedAt recency only, not field-specific odds or upstream completeness'};
}
function targetReview(cohort,threshold=90){
 return Object.fromEntries(['lineups','teamStats','playerStats'].map(k=>{
 const m=cohort[k],n=m.n,d=m.d;
 return [k,{known:n,eligible:d,pct:m.pct,target:threshold,shortfall:d?Math.max(0,Math.ceil(d*threshold/100)-n):null,state:d?m.pct>=threshold?'met':'belowTarget':'unknown'}];
 }));
}


// Explain absent season evidence without converting a cache hit into a verified binding.
function seasonEvidenceGap(r){
 if(historicalSeason(r))return null;
 if(r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id))return 'nonNativeMatchIdentity';
 const ids=[String(r.aId),String(r.bId)];
 if(!ids.every(x=>/^[1-9]\d*$/.test(x))||ids[0]===ids[1])return 'invalidTeamIdentity';
 const cs=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN');
 if(!cs.length)return 'missingNativeSourceContext';
 if(cs.length!==1)return 'ambiguousNativeSourceContext';
 const c=cs[0];
 if(typeof c.feed!=='string'||!/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)||c.feed==='soccer/all')return 'unverifiedLeagueFeed';
 if(!Number.isInteger(c.seasonYear)||c.seasonYear<1900||c.seasonYear>2200)return 'missingSeasonEvidence';
 if(JSON.stringify(c.teamIds)!==JSON.stringify(ids))return 'orderedTeamMismatch';
 if(c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear)return 'sourceTableKeyMismatch';
 return 'conflictingTableKeys';
}

function summarize({master,archive,tables,boards,cache},now=Date.now()){
 if(!Array.isArray(master)||master.length!==557||new Set(master.map(l=>l.id)).size!==557||master.filter(l=>l.priority==='A').length!==300)throw Error('Invalid League Master');
 const history=archive?.sport==='football'&&Array.isArray(archive.matches)?archive.matches:null;
 const validTables=Array.isArray(tables)?tables:null;
 const validCache=cache?.entries&&typeof cache.entries==='object'&&!Array.isArray(cache.entries)?cache:null;
 const cov=coverageReport(master,history,validTables,boards,now,14);
 const cohorts=Object.fromEntries(['All','Men','Women'].map(g=>{
 const ls=cov.leagues.filter(l=>g==='All'||l.gender===g);
 return [g,{leagues:ls.length,...coverageTotals(ls)}];
 }));
 const player=history?playerRecoveryReview(history,master,now):null;
 const team=history?teamRecoveryReview(history,master,validCache,now):null;
 const stage=history&&validCache?stageArchive(archive,master,validCache,now).report:null;
 const rejections={};
 for(const c of stage?.conflicts||[])for(const x of c.reason||[]){const key=x.reason||'fieldConflict';rejections[key]=(rejections[key]||0)+1}
 const freshness=freshnessReview(boards,Array.from({length:14},(_,i)=>new Date(Date.parse(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now))+'T00:00:00Z')+i*86400000).toISOString().slice(0,10)),now);
 const targets=Object.fromEntries(Object.entries(cohorts).map(([g,c])=>[g,targetReview(c)]));
 const lineupBindingGaps={};
 if(history&&validCache){const rejected=new Set((stage?.conflicts||[]).filter(c=>c.reason?.some(x=>x.reason==='unboundOrUnavailable')).map(c=>c.matchId));for(const r of history){if(!rejected.has(r?.id))continue;const reason=seasonEvidenceGap(r)||'otherEligibilityCondition';lineupBindingGaps[reason]=(lineupBindingGaps[reason]||0)+1}}
 const issues=[];
 if(!history)issues.push('historyUnavailable');
 if(!validTables)issues.push('tablesUnavailable');
 if(!validCache)issues.push('summaryCacheUnavailable');
 if(cov.missingDates.length)issues.push('dailyBoardsUnavailable');
 if(stage?.rejectedMatches)issues.push('lineupCacheRejected');
 if(stage?.conflictMatches)issues.push('lineupCacheConflict');
 if(freshness.stale||freshness.unknown)issues.push('rowFreshnessReview');
 if(Object.values(targets.All).some(t=>t.state==='belowTarget'))issues.push('retainedFieldCoverageBelowTarget');
 return {schema:1,checkedAt:new Date(now).toISOString(),mode:'hourlyReadOnlyReview',state:issues.length?'reviewRequired':'inputsReadable',
 issues,loadedDays:cov.loadedDays,expectedDays:cov.expectedDays,missingDates:cov.missingDates,
 freshness,targets,rawHistory:history?.length??null,index:history?historicalIndex(history,master).diagnostics:null,cohorts,
 playerReview:player?{totalCandidates:player.totalCandidates}:null,
 teamReview:team?{totalCandidates:team.totalCandidates,recoverableCells:team.leagues.reduce((n,l)=>n+l.cacheCandidates,0)}:null,
 lineupStage:stage?{eligible:stage.eligible,cacheMatches:stage.cacheMatches,recoveredMatches:stage.recoveredMatches,recoveredFields:stage.recoveredFields,rejectedMatches:stage.rejectedMatches,conflictMatches:stage.conflictMatches,fullXIBefore:stage.fullXIBefore,fullXIAfter:stage.fullXIAfter,coverageBefore:pct(stage.fullXIBefore,stage.eligible),coverageAfterPreview:pct(stage.fullXIAfter,stage.eligible),rejections,bindingGaps:lineupBindingGaps}:null,
 networkRequests:0,canonicalWrites:0,publicationAuthorized:false,
 note:'Availability within retained data only. Lineup merge is in-memory staging; no production changes. Missing board is not proof of missing fixtures.'};
}
function main(){
 if(process.argv.length!==2)throw Error('Usage: node scripts/football-league-hourly-review.cjs');
 const root=path.join(__dirname,'..'),dist=path.join(root,'dist'),now=Date.now(),files=new Map();
 const read=p=>{try{const bytes=fs.readFileSync(p);files.set(p,crypto.createHash('sha256').update(bytes).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(bytes):bytes).toString('utf8'))}catch{return null}};
 const master=read(path.join(dist,'football-league-master.json'))?.competitions;
 const archive=read(path.join(dist,'sports-detail/football/history.json.gz'));
 const t=read(path.join(dist,'sports-detail/football/tables.json.gz'));
 const cache=read(path.join(root,'data/football-summary-cache.json.gz')),boards=[];
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 for(let i=0;i<14;i++){const date=new Date(Date.parse(today+'T00:00:00Z')+i*86400000).toISOString().slice(0,10);const b=read(path.join(dist,'sports-daily/football',date+'.json.gz'));if(b?.date===date&&b.sport==='football'&&Array.isArray(b.matches))boards.push(b)}
 const report=summarize({master,archive,tables:t?.sport==='football'?t.tables:null,boards,cache},now);
 for(const [p,sha] of files)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==sha)throw Error('Input changed during review: '+path.basename(p));
 report.inputFilesVerified=files.size;
 console.log(JSON.stringify(report,null,2));
}
module.exports={summarize,freshnessReview,targetReview,seasonEvidenceGap};if(require.main===module)main();
