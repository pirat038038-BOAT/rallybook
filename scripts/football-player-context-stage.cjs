'use strict';
// Chain previously recovered native context into actual lineup/player staging.
// Compare canonical, context-only and recovered stages separately.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),zlib=require('node:zlib'),crypto=require('node:crypto');
const {historicalIndex,historicalSeason,playerArchive,playerFieldCoverage,matchDetail,final}=require('../dist/football-league-center.js');
const {stageArchive}=require('./football-lineup-stage.cjs');
const {recoverStarterParticipation}=require('./football-player-participation.cjs');
const {evidence}=require('./football-provider-mapping-stage.cjs');
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
function validateContextStage(original,staged){
 if(original?.sport!=='football'||staged?.sport!=='football'||!Array.isArray(original.matches)||!Array.isArray(staged.matches)||original.matches.length!==staged.matches.length)throw Error('Invalid native stage');
 const {matches:a,...metaA}=original,{matches:b,...metaB}=staged;
 if(!equal(metaA,metaB))throw Error('Archive metadata changed');
 let restored=0;
 for(let i=0;i<a.length;i++){
 const {sourceContexts:c,tableKeys:k,...base}=a[i],{sourceContexts:d,tableKeys:l,...next}=b[i];
 if(!equal(base,next))throw Error('Non-context change');
 if(equal(c,d)&&equal(k,l))continue;
 if(c?.length||!evidence(b[i])||!Array.isArray(l)||!(Array.isArray(k)?k:[]).every(v=>l.includes(v)))throw Error('Invalid context addition');
 const season=historicalSeason(b[i]);
 if(!season||!l.includes(season)||l.some(v=>v!==season&&!(k||[]).includes(v)))throw Error('Unexpected table key addition');
 restored++;
 }
 return restored;
}
function metrics(archive,master,now){
 const idx=historicalIndex(archive.matches,master),cutoff=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const groups=[],uniquePlayers=new Set();
 for(const l of master.filter(x=>x.priority==='A')){
 const completed=(idx.byLeague.get(l.id)||[]).filter(r=>final(r)&&Date.parse(r.start)<now&&r.date<cutoff);
 const players=playerArchive(completed,cutoff),cov=playerFieldCoverage(players);
 const full=completed.filter(r=>matchDetail(r)?.lineups?.length===2&&matchDetail(r).lineups.every(g=>g?.elevenConfirmed===true)).length;
 const matchIds=new Set();
 for(const p of players)for(const r of p.rows){matchIds.add(r.id);uniquePlayers.add(p.id)}
 groups.push({id:l.id,gender:l.gender,completed:completed.length,fullXI:full,nativeBound:completed.filter(r=>historicalSeason(r)).length,playerMatches:matchIds.size,listedPlayerRows:cov.listed,fields:cov.fields});
 }
 const totals={completed:0,fullXI:0,nativeBound:0,playerMatches:0,listedPlayerRows:0,uniquePlayers:uniquePlayers.size,fields:{}};
 for(const g of groups){
 for(const k of ['completed','fullXI','nativeBound','playerMatches','listedPlayerRows'])totals[k]+=g[k];
 for(const [k,v] of Object.entries(g.fields)){const f=totals.fields[k]??(totals.fields[k]={known:0,missing:0});f.known+=v.known;f.missing+=v.missing}
 }
 for(const f of Object.values(totals.fields))f.pct=f.known+f.missing?100*f.known/(f.known+f.missing):null;
 totals.lineupPct=totals.completed?100*totals.fullXI/totals.completed:null;
 return {totals,leagues:groups};
}
function chain(original,context,master,cache,now=Date.now()){
 const restored=validateContextStage(original,context);
 const before=metrics(original,master,now),bound=metrics(context,master,now);
 const result=stageArchive(context,master,cache,now);
 const idx=historicalIndex(result.archive.matches,master),eligible=new Set();
 for(const l of master.filter(x=>x.priority==='A'))for(const r of idx.byLeague.get(l.id)||[])if(final(r)&&Date.parse(r.start)<now)eligible.add(r);
 const participation={eligible:eligible.size,recoveredMatches:0,recoveredPlayed:0};
 const matches=result.archive.matches.map(r=>{
 if(!eligible.has(r))return r;
 const x=recoverStarterParticipation(r,cache.entries[r.id],now);
 if(x.added){participation.recoveredMatches++;participation.recoveredPlayed+=x.added}
 return x.row;
 });
 result.archive={...result.archive,matches};
 const after=metrics(result.archive,master,now);
 for(const k of ['completed','fullXI','nativeBound','playerMatches','listedPlayerRows']){
 if(bound.totals[k]<before.totals[k]||after.totals[k]<bound.totals[k])throw Error('Coverage loss: '+k);
 }
 for(const [k,v] of Object.entries(bound.totals.fields))if(after.totals.fields[k]?.known<v.known)throw Error('Player field loss: '+k);
 return {archive:result.archive,report:{checkedAt:new Date(now).toISOString(),restoredContexts:restored,before,bound,after,participation,cacheRecovery:result.report,networkRequests:0,canonicalWrites:0,publicationAuthorized:false,note:'Player metrics use completed matches before current Bangkok date; lineup staging may include completed matches earlier today. Listed player rows are not all players expected upstream.'}};
}
module.exports={validateContextStage,metrics,chain};
if(require.main===module){
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-player-context-stage.cjs NATIVE_STAGE_REPORT.json');
 const root=path.join(__dirname,'..'),inputs=new Map();
 function read(p){const b=fs.readFileSync(p);inputs.set(p,crypto.createHash('sha256').update(b).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
 const report=read(process.argv[2]);
 if(report.canonicalWrites!==0||report.networkRequests!==0||typeof report.stagedFile!=='string'||!path.basename(path.dirname(report.stagedFile)).startsWith('rallybook-football-native-')||path.basename(report.stagedFile)!=='history.json.gz')throw Error('Invalid native stage report');
 const original=read(path.join(root,'dist/sports-detail/football/history.json.gz')),context=read(report.stagedFile),master=read(path.join(root,'dist/football-league-master.json')).competitions,cache=read(path.join(root,'data/football-summary-cache.json.gz'));
 const result=chain(original,context,master,cache);
 if(result.report.restoredContexts!==report.recovered)throw Error('Native stage count mismatch');
 for(const [p,h] of inputs)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==h)throw Error('Input changed');
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-football-player-')),out=path.join(dir,'history.json.gz'),tmp=out+'.tmp';
 fs.writeFileSync(tmp,zlib.gzipSync(JSON.stringify(result.archive)),{flag:'wx'});fs.renameSync(tmp,out);
 console.log(JSON.stringify({...result.report,stagedFile:out,inputFilesVerified:inputs.size},null,2));
}
