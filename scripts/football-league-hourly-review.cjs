'use strict';
// Post-refresh review for the existing hourly job. No new scheduler, provider
// calls, canonical writes or publication. Explicit workflow approval required.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto');
const {coverageReport,coverageTotals,historicalIndex,playerRecoveryReview,teamRecoveryReview}=require('../dist/football-league-center.js');
const {stageArchive}=require('./football-lineup-stage.cjs');
const pct=(n,d)=>d?100*n/d:null;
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
 const issues=[];
 if(!history)issues.push('historyUnavailable');
 if(!validTables)issues.push('tablesUnavailable');
 if(!validCache)issues.push('summaryCacheUnavailable');
 if(cov.missingDates.length)issues.push('dailyBoardsUnavailable');
 if(stage?.rejectedMatches)issues.push('lineupCacheRejected');
 if(stage?.conflictMatches)issues.push('lineupCacheConflict');
 return {schema:1,checkedAt:new Date(now).toISOString(),mode:'hourlyReadOnlyReview',state:issues.length?'reviewRequired':'inputsReadable',
 issues,loadedDays:cov.loadedDays,expectedDays:cov.expectedDays,missingDates:cov.missingDates,
 rawHistory:history?.length??null,index:history?historicalIndex(history,master).diagnostics:null,cohorts,
 playerReview:player?{totalCandidates:player.totalCandidates}:null,
 teamReview:team?{totalCandidates:team.totalCandidates,recoverableCells:team.leagues.reduce((n,l)=>n+l.cacheCandidates,0)}:null,
 lineupStage:stage?{eligible:stage.eligible,cacheMatches:stage.cacheMatches,recoveredMatches:stage.recoveredMatches,recoveredFields:stage.recoveredFields,rejectedMatches:stage.rejectedMatches,conflictMatches:stage.conflictMatches,fullXIBefore:stage.fullXIBefore,fullXIAfter:stage.fullXIAfter,coverageBefore:pct(stage.fullXIBefore,stage.eligible),coverageAfterPreview:pct(stage.fullXIAfter,stage.eligible),rejections}:null,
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
module.exports={summarize};if(require.main===module)main();
