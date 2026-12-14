// Read-only audit of the actual retained ranking archive. No network or database writes.
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../dist'),context={window:{}};
vm.createContext(context);
for(const file of ['rankings-view.js','ranking-analytics.js'])vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),context,{filename:file});
const {load}=context.window.RallybookRankings,{analyze}=context.window.RallybookRankingAnalytics;
const cache=new Map();
async function get(relative){
 const file=path.resolve(root,relative);
 if(!file.startsWith(root+path.sep))throw Error('Invalid archive path');
 if(cache.has(file))return cache.get(file);
 const raw=fs.readFileSync(file),doc=JSON.parse((file.endsWith('.gz')?zlib.gunzipSync(raw):raw).toString('utf8'));
 cache.set(file,doc);return doc;
}
function sameKeys(a,b,label){assert.deepEqual([...a].sort(),[...b].sort(),label)}
(async()=>{
 const m=await get('ranking-history.json'),bios=await get('ranking-bios.json.gz');
 const weeks=[...new Set(m.weeks)].filter(w=>w<=m.today).sort().slice(-5);
 assert.ok(weeks.length,'No retained ranking weeks');
 const rows=[];
 for(const type of ['men-singles','women-singles','men-doubles','women-doubles','mixed']){
  const history=await analyze(get,{type,week:weeks.at(-1),limit:weeks.length});
  const full=await analyze(get,{type,week:weeks.at(-1),limit:m.weeks.length});
  assert.equal(JSON.stringify(history),JSON.stringify(full.slice(-weeks.length)),type+' short and annual analytics must agree');
  for(const week of weeks){
   const {data}=await load(get,{type,week,view:'entries'}),trend=history.find(r=>r.week===week);
   assert.ok(trend,'Missing analytics week '+week);
   const comparable=data.rankingCoverage.filter(c=>c.entriesVerified&&c.dropoutsVerified);
   assert.equal(trend.verified,comparable.length===data.rankingCoverage.length,type+' '+week+' full validation');
   assert.equal(trend.partial,comparable.length>0&&comparable.length<data.rankingCoverage.length,type+' '+week+' partial validation');
   const accepted=new Set(data.players.map(p=>p.url));
   const missing=trend.events.filter(e=>!accepted.has(e.url)||bios[e.url]?.tour!==e.tour);
   const bound=trend.events.filter(e=>accepted.has(e.url)&&bios[e.url]?.tour===e.tour);
   const eventKey=e=>e.tour+'|'+e.url,playerKey=p=>p.tour+'|'+p.url;
   const drop=data.players.filter(p=>p.verifiedDropout),enter=data.players.filter(p=>p.verifiedEntry);
   sameKeys(drop.map(playerKey),bound.filter(e=>e.kind==='out').map(eventKey),type+' '+week+' dropout identity set');
   sameKeys(enter.map(playerKey),bound.filter(e=>e.kind!=='out').map(eventKey),type+' '+week+' entrant identity set');
   rows.push({type,week,verified:trend.verified?'full':trend.partial?'partial':'unverified',
    players:data.players.length,dropouts:trend.out,entrants:trend.entries==null?null:trend.entries+trend.returns,
    displayedDropouts:drop.length,displayedEntrants:enter.length,eventsWithoutMatchingProfile:missing.length,
    returnedInArchive:enter.filter(p=>p.entryStatus==='returned').length,
    historyIncomplete:enter.filter(p=>p.entryStatus==='history-incomplete').length,
    comparisonIssues:Array.from(data.rankingCoverage).filter(c=>c.comparisonIssues?.length).map(c=>({type:c.type,issues:c.comparisonIssues,currentProvider:c.currentProvider,previousProvider:c.previousProvider,expectedCurrentDate:c.expectedCurrentDate,expectedPreviousDate:c.expectedPreviousDate}))});
  }
 }
 const summary=Object.fromEntries(['full','partial','unverified'].map(k=>[k,rows.filter(r=>r.verified===k).length]));
 const report={archiveDate:m.today,weeks,summary,scope:'retained snapshots; mixed uses individual doubles rankings; counts are not live coverage',displayRangeConsistency:'last five weeks equal annual analytics',rows};
 console.log(JSON.stringify(report,null,2));
 if(process.env.GITHUB_STEP_SUMMARY){
  const fmt=v=>v==null?'—':String(v);
  const columns=['type','week','verified','players','dropouts','entrants','displayedDropouts','displayedEntrants','eventsWithoutMatchingProfile','returnedInArchive','historyIncomplete'];
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Tennis 10 retained archive audit\n\nArchive date: '+m.today+'\n\n| '+columns.join(' | ')+' |\n| '+columns.map(()=> '---').join(' | ')+' |\n'+rows.map(r=>'| '+columns.map(k=>fmt(r[k])).join(' | ')+' |').join('\n')+'\n\nUnknown totals are not zero. Events without matching profiles are reported separately. No source requests.\n\nFull: '+summary.full+' / '+rows.length+'; partial: '+summary.partial+'; unverified: '+summary.unverified+'\n\n### Comparison blockers\n'+rows.flatMap(r=>r.comparisonIssues.map(c=>'- '+r.type+' '+r.week+': '+c.type+' — '+c.issues.join(', ')+' ('+(c.previousProvider||'—')+' → '+(c.currentProvider||'—')+')')).join('\n')+'\n');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
