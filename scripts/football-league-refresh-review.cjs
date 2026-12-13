'use strict';
// Offline post-refresh reporting. Never writes canonical files or contacts providers.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {coverageReport,coverageTotals,historicalIndex,playerRecoveryReview,teamRecoveryReview}=require('../dist/football-league-center.js');
function plan(report,limit=20){
 if(!Number.isInteger(limit)||limit<1||limit>50)throw Error('limit must be 1..50');
 const actions=[];
 if(!report.historyAvailable)actions.push({priority:0,action:'reviewHistoryInput'});
 if(!report.tablesAvailable)actions.push({priority:0,action:'reviewStandingsInput'});
 for(const date of report.missingDates)actions.push({priority:1,action:'reviewDailyBoard',date});
 for(const l of report.leagues){
  if(l.history===0)actions.push({priority:2,action:'reviewLeagueMappingOrHistory',leagueId:l.id,gender:l.gender});
  if(l.history>0&&l.standings===0)actions.push({priority:3,action:'reviewSeasonTableBinding',leagueId:l.id,gender:l.gender});
  if(l.completed>0){
   for(const [field,action] of [['fullLineups','reviewLineups'],['teamStats','reviewTeamStats'],['playerStats','reviewPlayerStatPresence']]){
    if(l[field]===null)continue;
    const shortfall=Math.max(0,Math.ceil(l.completed*.9)-l[field]);
    if(shortfall)actions.push({priority:4,action,leagueId:l.id,gender:l.gender,shortfall,denominator:l.completed});
   }
  }
 }
 // Alternate men/women within priority bands so one large league group does not monopolize review.
 const ordered=[];
 for(const p of [...new Set(actions.map(a=>a.priority))].sort((a,b)=>a-b)){
  const band=actions.filter(a=>a.priority===p).sort((a,b)=>(b.shortfall||0)-(a.shortfall||0)||String(a.date||a.leagueId||'').localeCompare(String(b.date||b.leagueId||''))||a.action.localeCompare(b.action));
  const men=band.filter(a=>a.gender==='Men'),women=band.filter(a=>a.gender==='Women');
  ordered.push(...band.filter(a=>!['Men','Women'].includes(a.gender)));
  while(men.length||women.length){if(men.length)ordered.push(men.shift());if(women.length)ordered.push(women.shift())}
 }
 return {totalReviewActions:ordered.length,queue:ordered.slice(0,limit).map(a=>({...a,automaticWriteAllowed:false,providerRequestAuthorized:false}))};
}
// Summarize raw labels for manual mapping review. No fuzzy association or provider authorization.
function scopeInventory(rows){
 if(!Array.isArray(rows))return null;
 const scopes=new Map();
 for(const r of rows){
  if(!r||typeof r!=='object')continue;
  const fields=['country','competition','gender','provider'].map(k=>typeof r[k]==='string'&&r[k].trim()?r[k].trim():null);
  const key=JSON.stringify(fields);
  if(!scopes.has(key))scopes.set(key,{country:fields[0],competition:fields[1],gender:fields[2],provider:fields[3],rows:0,feeds:new Set()});
  const x=scopes.get(key);x.rows++;
  for(const c of Array.isArray(r.sourceContexts)?r.sourceContexts:[])if(c?.provider==='ESPN'&&typeof c.feed==='string'&&/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)&&c.feed!=='soccer/all')x.feeds.add(c.feed);
 }
 return {rawRows:rows.length,distinctScopes:scopes.size,missingCountry:rows.filter(r=>!r||typeof r.country!=='string'||!r.country.trim()).length,missingGender:rows.filter(r=>!r||typeof r.gender!=='string'||!r.gender.trim()).length,scopes:[...scopes.values()].sort((a,b)=>b.rows-a.rows||String(a.competition).localeCompare(String(b.competition))).map(x=>({...x,feeds:[...x.feeds].sort()}))};
}
function read(p){const b=fs.readFileSync(p);return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
function load(p,key){try{const x=read(p);if(x.sport!=='football'||!Array.isArray(x[key]))return null;return x[key]}catch{return null}}
function main(){
 const args=process.argv.slice(2);
 if(args.length>1)throw Error('Usage: node scripts/football-league-refresh-review.cjs [dist-directory]');
 const root=args[0]||path.join(__dirname,'../dist'),now=Date.now();
 const master=read(path.join(root,'football-league-master.json')).competitions;
 if(!Array.isArray(master)||master.length!==557||new Set(master.map(l=>l.id)).size!==557||master.filter(l=>l.priority==='A').length!==300)throw Error('Invalid league master');
 const h=load(path.join(root,'sports-detail/football/history.json.gz'),'matches'),t=load(path.join(root,'sports-detail/football/tables.json.gz'),'tables');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),boards=[];
 for(let i=0;i<14;i++){
  const date=new Date(Date.parse(today+'T00:00:00Z')+i*86400000).toISOString().slice(0,10);
  try{const b=read(path.join(root,'sports-daily/football',date+'.json.gz'));if(b.date===date&&b.sport==='football'&&Array.isArray(b.matches))boards.push(b)}catch{}
 }
 let cache=null;try{const x=read(path.join(root,'../data/football-summary-cache.json.gz'));if(x?.entries&&typeof x.entries==='object'&&!Array.isArray(x.entries))cache=x}catch{}
 const r=coverageReport(master,h,t,boards,now);
 const totals=coverageTotals(r.leagues);
 console.log(JSON.stringify({...r,totals,historyIndexDiagnostics:h?historicalIndex(h,master).diagnostics:null,scopeInventory:scopeInventory(h),playerRecovery:h?playerRecoveryReview(h,master,now):null,teamRecovery:h?teamRecoveryReview(h,master,cache,now):null,...plan(r),state:!r.historyAvailable||!r.tablesAvailable||r.missingDates.length?'partialInputs':'inputsReadable',networkRequests:0,canonicalWrites:0,note:'Review only; 90% shortfalls refer to retained completed matches, not global completeness. No fixtures in a league may be legitimate.'},null,2));
}
module.exports={plan,scopeInventory};if(require.main===module)main();
