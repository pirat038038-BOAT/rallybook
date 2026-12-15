'use strict';
// One read-only dashboard for CI stages from the same checkout. Never authorize publication.
const int=v=>Number.isSafeInteger(v)&&v>=0;
function coverage(id,known,eligible,target=90){
 if(!int(known)||!int(eligible)||known>eligible)throw Error('Invalid counts: '+id);
 return {id,known,eligible,target,pct:eligible?100*known/eligible:null,shortfall:eligible?Math.max(0,Math.ceil(target*eligible/100)-known):null,state:!eligible?'unknown':known*100>=target*eligible?'met':'belowTarget'};
}
function verify(r,name){
 if(!r||r.networkRequests!==0||r.canonicalWrites!==0||r.publicationAuthorized===true)throw Error('Unsafe stage: '+name);
}
function integrate({hourly,native,mapping,history,players,teams,odds,daily},now=Date.now()){
 for(const [k,v] of Object.entries({hourly,native,mapping,history,players,teams,odds,daily}))verify(v,k);
 if(hourly.mode!=='hourlyReadOnlyReview'||hourly.schema!==1)throw Error('Invalid hourly report');
 for(const [k,v] of Object.entries({hourly,players,odds,daily})){
 const at=Date.parse(v.checkedAt);
 if(!Number.isFinite(at)||at>now||now-at>3600000)throw Error('Stale or invalid report: '+k);
 }
 if(!int(native.recovered)||players.restoredContexts!==native.recovered||teams.restoredContexts!==native.recovered)throw Error('Context stages differ');
 if(!int(native.totalRows)||hourly.rawHistory!==native.totalRows||history.before!==native.totalRows||!int(history.added)||history.after!==history.before+history.added)throw Error('Archive stages differ');
 if(mapping.after.total!==300||Object.values(mapping.after.states).some(v=>!int(v))||Object.values(mapping.after.states).reduce((n,v)=>n+v,0)!==300)throw Error('Invalid mapping totals');
 if(hourly.expectedDays!==14||!int(hourly.loadedDays)||hourly.loadedDays>14||!Array.isArray(hourly.missingDates)||hourly.missingDates.length!==14-hourly.loadedDays)throw Error('Invalid board count');
 for(const r of [odds,daily])if(JSON.stringify([...r.missingDates].sort())!==JSON.stringify([...hourly.missingDates].sort()))throw Error('Board scope mismatch');
 const metrics=[coverage('dailyBoards',hourly.loadedDays,14,100),coverage('fixtureFreshness',hourly.freshness.fresh,hourly.freshness.eligible),coverage('priorityAHistory',hourly.cohorts.All.history.found,hourly.cohorts.All.history.known)];
 const p=players.after.totals,t=teams.totals;
 metrics.push(coverage('startingXI',p.fullXI,p.completed),coverage('playerHistory',p.playerMatches,p.completed),coverage('teamFullStats',t.afterFull,t.completed));
 for(const [k,v] of Object.entries(p.fields))metrics.push(coverage('player.'+k,v.known,v.known+v.missing));
 for(const [k,v] of Object.entries(t.fields))metrics.push(coverage('team.'+k,v.after,v.eligible));
 const o=odds.totals.after;
 for(const k of ['priceA','priceX','priceB','complete','freshComplete'])metrics.push(coverage('odds.'+k,o[k],o.eligible));
 for(const [k,v] of Object.entries(daily.totals))metrics.push(coverage('daily.'+k,v.after,v.eligible));
 const gaps=metrics.filter(m=>m.state!=='met').sort((a,b)=>(b.shortfall??-1)-(a.shortfall??-1)||a.id.localeCompare(b.id));
 return {schema:1,checkedAt:new Date(now).toISOString(),mode:'combinedReadOnlyStagingReview',state:gaps.length?'reviewRequired':'retainedTargetsMet',metrics,gaps,stageResults:{restoredContexts:native.recovered,historyAdded:history.added,lineupFieldsAdded:players.cacheRecovery.recoveredFields,teamFieldsAdded:t.addedFields,oddsFilled:odds.filled,dailyFieldsFilled:Object.values(daily.totals).reduce((n,v)=>n+v.filled,0),mappingStates:mapping.after.states},missingDates:hourly.missingDates,networkRequests:0,canonicalWrites:0,publicationAuthorized:false,releaseReady:false,note:'Independent staging branches from one retained snapshot, not a merged production archive. Denominators differ by field and stage. No upstream completeness, actual hourly scheduler execution or publication is established.'};
}
module.exports={coverage,integrate};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-hourly-stage-validation.cjs REPORT_DIR');
 const names={hourly:'football-league-hourly-review',native:'football-native-context-stage',mapping:'football-provider-mapping-stage',history:'football-historical-backfill-stage',players:'football-player-context-stage',teams:'football-team-context-stage',odds:'football-1x2-recovery-stage',daily:'football-daily-column-stage'};
 const inputs={},hashes={};
 for(const [k,n] of Object.entries(names)){const b=fs.readFileSync(path.join(process.argv[2],n+'.json'));inputs[k]=JSON.parse(b);hashes[k]=crypto.createHash('sha256').update(b).digest('hex')}
 console.log(JSON.stringify({...integrate(inputs),reportHashes:hashes},null,2));
}
