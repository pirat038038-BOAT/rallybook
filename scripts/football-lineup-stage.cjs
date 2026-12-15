'use strict';
// Additive, match-bound recovery from retained cache. No network, no canonical writes.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),zlib=require('node:zlib'),crypto=require('node:crypto');
const {historicalIndex,historicalSeason,boundMetadata,final,matchDetail}=require('../dist/football-league-center.js');
const fields=['minutesPlayed','goals','assists','yellowCards','redCards'];
const text=v=>typeof v==='string'&&v.trim().length>0;
const time=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));
const clone=x=>JSON.parse(JSON.stringify(x));
const missing=v=>v===null||v===undefined;
const formation=v=>text(v)&&/^[1-9](?:-[1-9]){2,4}$/.test(v)&&v.split('-').reduce((a,b)=>a+Number(b),0)===10;
const validStat=(k,v)=>k==='played'?typeof v==='boolean':Number.isSafeInteger(v)&&v>=0;
function groupsValid(groups,ids){
 if(!Array.isArray(groups))return false;
 const teams=new Set(),players=new Set();
 for(const g of groups){
 if(!g||!ids.includes(g.teamId)||teams.has(g.teamId)||!Array.isArray(g.players)||!g.players.length)return false;
 teams.add(g.teamId);
 if(!missing(g.formation)&&!formation(g.formation))return false;
 if(!missing(g.elevenConfirmed)&&typeof g.elevenConfirmed!=='boolean')return false;
 if(g.players.filter(p=>p?.starter===true).length>11||g.elevenConfirmed===true&&g.players.filter(p=>p?.starter===true).length!==11)return false;
 for(const p of g.players){
 if(!p||typeof p.id!=='string'||!/^[1-9]\d*$/.test(p.id)||!text(p.name)||players.has(p.id)||!missing(p.starter)&&typeof p.starter!=='boolean')return false;
 players.add(p.id);
 if(p.matchStats!==undefined&&p.matchStats!==null&&(typeof p.matchStats!=='object'||Array.isArray(p.matchStats)))return false;
 const st=p.matchStats||{};
 if(st.played===false&&(p.starter===true||['minutesPlayed','goals','assists'].some(k=>Number.isSafeInteger(st[k])&&st[k]>0)))return false;
 }
 }
 return true;
}
function recoverLineup(row,item,now=Date.now()){
 const reject=reason=>({row,changes:[],conflicts:[{reason}],status:'rejected'});
 const season=historicalSeason(row),m=boundMetadata(row);
 if(!item||!season||!final(row)||row.sourceConflicts||row.supplemental||row.kickoffConfirmed===false||!time(row.start)||Date.parse(row.start)>=now)return reject('unboundOrUnavailable');
 if(row.matchMetadata&&!m)return reject('metadataConflict');
 const ids=[String(row.aId),String(row.bId)],feed=season.split('|')[1],b=item.binding;
 const source=item.lineupSource??item.source,checkedAt=item.lineupCheckedAt??item.checkedAt;
 if(!b||b.id!==row.id||b.start!==row.start||JSON.stringify(b.teamIds)!==JSON.stringify(ids)||JSON.stringify(b.score)!==JSON.stringify(row.score.map(Number))||item.feed!==feed||source!=='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/summary?event='+row.id.slice('espn-football-'.length)||!time(checkedAt)||Date.parse(checkedAt)<Date.parse(row.start)||Date.parse(checkedAt)>now)return reject('cacheIdentityOrTimestamp');
 const old=m?.lineups??[],cached=item.lineups;
 if(!groupsValid(old,ids)||!groupsValid(cached,ids)||!cached.length)return reject('invalidLineupGroups');
 const next=clone(old),changes=[],conflicts=[];
 const note=(teamId,playerId,field,value)=>changes.push({teamId,playerId,field,value,source,checkedAt});
 function fill(o,k,v,tid,pid,valid){
 if(!valid(v))return;
 if(missing(o[k])){o[k]=v;note(tid,pid,k,v)}
 else if(o[k]!==v)conflicts.push({teamId:tid,playerId:pid,field:k,retained:o[k],cached:v});
 }
 for(const cg of cached){
 let g=next.find(x=>x.teamId===cg.teamId);
 if(!g){g={teamId:cg.teamId,players:[]};next.push(g)}
 const tid=cg.teamId;
 fill(g,'formation',cg.formation,tid,null,formation);
 for(const cp of cg.players){
 let p=g.players.find(x=>x.id===cp.id);
 if(!p){p={id:cp.id,name:cp.name};g.players.push(p);note(tid,cp.id,'player',cp.name)}
 else if(p.name!==cp.name){conflicts.push({teamId:tid,playerId:cp.id,field:'name',retained:p.name,cached:cp.name});continue}
 for(const k of ['position','jersey'])fill(p,k,cp[k],tid,cp.id,text);
 fill(p,'starter',cp.starter,tid,cp.id,v=>typeof v==='boolean');
 for(const k of ['played',...fields]){
 if(!validStat(k,cp.matchStats?.[k]))continue;
 if(missing(p.matchStats))p.matchStats={};
 const before=changes.length;
 fill(p.matchStats,k,cp.matchStats[k],tid,cp.id,v=>validStat(k,v));
 if(changes.length>before)changes.at(-1).field='matchStats.'+k;
 }
 }
 // elevenConfirmed is a derived flag; only upgrade on explicit cache confirmation and exact 11 starters.
 if(cg.elevenConfirmed===true&&g.players.filter(p=>p.starter===true).length===11&&g.elevenConfirmed!==true){g.elevenConfirmed=true;note(tid,null,'elevenConfirmed',true)}
 }
 if(conflicts.length||!groupsValid(next,ids))return {row,changes:[],conflicts:conflicts.length?conflicts:[{reason:'mergedLineupConflict'}],status:'conflict'};
 if(!changes.length)return {row,changes,conflicts,status:'unchanged'};
 const metadata={...(m||{provider:'ESPN',eventId:row.id.slice('espn-football-'.length),teamIds:ids,start:row.start,homeAwayVerified:true,checkedAt,source}),lineups:next};
 // Preserve section-level provenance; append precise per-field recovery evidence separately.
 const prior=metadata.lineupRecoveryEvidence;
 if(prior!==undefined&&!Array.isArray(prior))return reject('invalidPriorRecoveryEvidence');
 metadata.lineupRecoveryEvidence=[...(prior||[]),...changes];
 return {row:{...row,matchMetadata:metadata},changes,conflicts,status:'recovered'};
}
function stageArchive(archive,master,cache,now=Date.now()){
 if(archive?.sport!=='football'||!Array.isArray(archive.matches)||!Array.isArray(master)||!cache?.entries||typeof cache.entries!=='object'||Array.isArray(cache.entries))throw Error('Invalid staging inputs');
 const index=historicalIndex(archive.matches,master),eligible=new Set(),byLeague=new Map();
 for(const l of master.filter(l=>l.priority==='A'))for(const r of index.byLeague.get(l.id)||[])if(final(r)&&Date.parse(r.start)<now){eligible.add(r);byLeague.set(r,l.id)}
 const report={checkedAt:new Date(now).toISOString(),eligible:eligible.size,cacheMatches:0,recoveredMatches:0,recoveredFields:0,conflictMatches:0,rejectedMatches:0,fullXIBefore:0,fullXIAfter:0,networkRequests:0,canonicalWrites:0,changes:[],conflicts:[]};
 const full=r=>matchDetail(r)?.lineups.every(g=>g?.elevenConfirmed)===true;
 const matches=archive.matches.map(r=>{
 if(!eligible.has(r))return r;
 if(full(r))report.fullXIBefore++;
 const item=cache.entries[r.id];let after=r;
 if(item){report.cacheMatches++;const x=recoverLineup(r,item,now);after=x.row;
 if(x.status==='recovered'){report.recoveredMatches++;report.recoveredFields+=x.changes.length;report.changes.push({matchId:r.id,leagueId:byLeague.get(r),fields:x.changes})}
 if(x.status==='conflict'||x.status==='rejected'){report[x.status==='conflict'?'conflictMatches':'rejectedMatches']++;report.conflicts.push({matchId:r.id,reason:x.conflicts})}
 }
 if(full(after))report.fullXIAfter++;
 if(full(r)&&!full(after))throw Error('Full XI regression: '+r.id);
 // Match-level fields outside matchMetadata must remain exactly unchanged.
 const {matchMetadata:before,...base}=r,{matchMetadata:later,...updated}=after;
 if(JSON.stringify(base)!==JSON.stringify(updated))throw Error('Canonical row altered');
 return after;
 });
 return {archive:{...archive,matches},report};
}
function main(){
 const args=process.argv.slice(2);
 if(args.some(x=>x!=='--stage')||args.length>1)throw Error('Usage: node scripts/football-lineup-stage.cjs [--stage]');
 const root=path.join(__dirname,'..'),read=p=>JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p)).toString('utf8'));
 const file=path.join(root,'dist/sports-detail/football/history.json.gz'),hash=()=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'),before=hash();
 const master=read(path.join(root,'dist/football-league-master.json')).competitions,archive=read(file),cache=read(path.join(root,'data/football-summary-cache.json.gz'));
 const result=stageArchive(archive,master,cache);
 if(args.includes('--stage')){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-lineup-stage-')),out=path.join(dir,'history.json.gz');
 const tmp=out+'.tmp';fs.writeFileSync(tmp,zlib.gzipSync(JSON.stringify(result.archive)),{flag:'wx'});fs.renameSync(tmp,out);
 result.report.stagedFile=out;result.report.stagedMatches=result.archive.matches.length;
 }
 if(hash()!==before)throw Error('Canonical archive changed');
 result.report.canonicalSha256=before;
 console.log(JSON.stringify(result.report,null,2));
}
module.exports={recoverLineup,stageArchive};if(require.main===module)main();
