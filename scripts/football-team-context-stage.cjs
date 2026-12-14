'use strict';
// Add only verified missing team statistics to the context-restored archive.
const {historicalIndex,historicalSeason,final,boundMetadata,teamCachePreview,verifiedTeamFields}=require('../dist/football-league-center.js');
const {validateContextStage}=require('./football-player-context-stage.cjs');
const clone=x=>JSON.parse(JSON.stringify(x));
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function recover(row,item,now){
 const p=teamCachePreview(row,item,now);
 if(p.conflicts.length)return {row,added:0,conflicts:p.conflicts};
 if(!p.candidates.length)return {row,added:0,conflicts:[]};
 const ids=[String(row.aId),String(row.bId)],old=boundMetadata(row);
 const m=clone(old||{provider:'ESPN',eventId:row.id.slice('espn-football-'.length),start:row.start,teamIds:ids,homeAwayVerified:true});
 if(m.teamStats!=null&&(typeof m.teamStats!=='object'||Array.isArray(m.teamStats)))return {row,added:0,conflicts:[{reason:'malformedRetainedStats'}]};
 m.teamStats=m.teamStats||{};
 if(m.teamStatsRecoveryEvidence!=null&&!Array.isArray(m.teamStatsRecoveryEvidence))return {row,added:0,conflicts:[{reason:'malformedEvidence'}]};
 for(const c of p.candidates){
 const t=m.teamStats[c.teamId];
 if(t!=null&&(typeof t!=='object'||Array.isArray(t))||t?.[c.field]!=null)return {row,added:0,conflicts:[{reason:'existingFieldProtected',teamId:c.teamId,field:c.field}]};
 (m.teamStats[c.teamId]??={})[c.field]=c.value;
 }
 for(const c of p.candidates)if(verifiedTeamFields(m.teamStats[c.teamId])[c.field]!==c.value)return {row,added:0,conflicts:[{reason:'mergedStatInvalid'}]};
 m.teamStatsRecoveryEvidence=[...(m.teamStatsRecoveryEvidence||[]),...p.candidates];
 return {row:{...row,matchMetadata:m},added:p.candidates.length,conflicts:[],evidence:p.candidates};
}
function stage(original,context,master,cache,now=Date.now()){
 const restored=validateContextStage(original,context),idx=historicalIndex(context.matches,master);
 const allowed=new Map();for(const l of master.filter(x=>x.priority==='A'))for(const r of idx.byLeague.get(l.id)||[])if(final(r)&&Date.parse(r.start)<now)allowed.set(r,l);
 const fields=Object.keys(verifiedTeamFields(null)),totals={completed:allowed.size,bound:0,cacheMatches:0,addedMatches:0,addedFields:0,conflictMatches:0,beforeFull:0,afterFull:0,fields:Object.fromEntries(fields.map(k=>[k,{before:0,after:0}]))},evidence=[],conflicts=[];
 const matches=context.matches.map(r=>{
 if(!allowed.has(r))return r;
 if(historicalSeason(r))totals.bound++;
 const item=cache?.entries?.[r.id];if(item)totals.cacheMatches++;
 const x=recover(r,item,now),ids=[String(r.aId),String(r.bId)];
 if(x.added){totals.addedMatches++;totals.addedFields+=x.added;evidence.push({matchId:r.id,leagueId:allowed.get(r).id,fields:x.evidence})}
 if(x.conflicts.length){totals.conflictMatches++;conflicts.push({matchId:r.id,conflicts:x.conflicts})}
 const a=ids.map(id=>verifiedTeamFields(boundMetadata(r)?.teamStats?.[id])),b=ids.map(id=>verifiedTeamFields(boundMetadata(x.row)?.teamStats?.[id]));
 for(const k of fields)for(let i=0;i<2;i++){if(a[i][k]!==null&&a[i][k]!==b[i][k])throw Error('Retained stat changed');totals.fields[k].before+=Number(a[i][k]!==null);totals.fields[k].after+=Number(b[i][k]!==null)}
 totals.beforeFull+=Number(a.every(t=>fields.every(k=>t[k]!==null)));totals.afterFull+=Number(b.every(t=>fields.every(k=>t[k]!==null)));
 return x.row;
 });
 for(const f of Object.values(totals.fields)){f.eligible=2*totals.completed;f.pct=f.eligible?100*f.after/f.eligible:null}
 return {archive:{...context,matches},report:{restoredContexts:restored,totals,evidence,conflicts,networkRequests:0,canonicalWrites:0,publicationAuthorized:false}};
}
module.exports={recover,stage};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),os=require('node:os'),crypto=require('node:crypto'),root=path.join(__dirname,'..'),inputs=new Map();
 function read(p){const b=fs.readFileSync(p);inputs.set(p,crypto.createHash('sha256').update(b).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
 const report=read(process.argv[2]);if(report.canonicalWrites!==0||report.networkRequests!==0||typeof report.stagedFile!=='string'||!path.basename(path.dirname(report.stagedFile)).startsWith('rallybook-football-native-')||path.basename(report.stagedFile)!=='history.json.gz')throw Error('Invalid context report');
 const x=stage(read(path.join(root,'dist/sports-detail/football/history.json.gz')),read(report.stagedFile),read(path.join(root,'dist/football-league-master.json')).competitions,read(path.join(root,'data/football-summary-cache.json.gz')));
 if(x.report.restoredContexts!==report.recovered)throw Error('Context count mismatch');
 for(const [p,h] of inputs)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==h)throw Error('Input changed');
 const out=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-football-team-')),'history.json.gz');fs.writeFileSync(out,zlib.gzipSync(JSON.stringify(x.archive)),{flag:'wx'});console.log(JSON.stringify({...x.report,stagedFile:out,inputFilesVerified:inputs.size},null,2));
}
