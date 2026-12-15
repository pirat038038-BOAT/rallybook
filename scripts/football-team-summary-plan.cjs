'use strict';
// Read-only prioritized summary jobs using exact restored native season evidence.
const {historicalIndex,historicalSeason,final,boundMetadata,verifiedTeamFields}=require('../dist/football-league-center.js');
const {evidence}=require('./football-provider-mapping-stage.cjs');
const HOUR=3600000, WEEK=7*24*HOUR;
function plan(archive,master,cache,now=Date.now(),limit=8){
 if(archive?.sport!=='football'||!Array.isArray(archive.matches)||!Array.isArray(master)||!cache?.entries||!Number.isSafeInteger(limit)||limit<1||limit>8)throw Error('Invalid inputs');
 const index=historicalIndex(archive.matches,master),groups=[],candidates=[],fields=Object.keys(verifiedTeamFields(null));
 for(const l of master.filter(x=>x.priority==='A')){
  const group={leagueId:l.id,gender:l.gender,completed:0,missingCells:0,unbound:0,complete:0,cooldown:0,ready:0};groups.push(group);
  for(const r of index.byLeague.get(l.id)||[]){
   if(!final(r)||Date.parse(r.start)>=now)continue;
   group.completed++;
   const m=boundMetadata(r),ids=[String(r.aId),String(r.bId)];
   const missing=ids.flatMap(id=>fields.filter(k=>verifiedTeamFields(m?.teamStats?.[id])[k]===null).map(field=>({teamId:id,field})));
   group.missingCells+=missing.length;
   if(!missing.length){group.complete++;continue}
   const season=historicalSeason(r),proof=evidence(r);
   if(!season||!proof||r.matchMetadata&&!m){group.unbound++;continue}
   const attempt=cache.attempts?.[r.id]?.at,at=typeof attempt==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(attempt)?Date.parse(attempt):NaN;
   if(attempt!=null&&(!Number.isFinite(at)||at>now||now-at<WEEK)){group.cooldown++;continue}
   group.ready++;
   const core=missing.filter(x=>x.field!=='expectedGoals').length;
   candidates.push({matchId:r.id,leagueId:l.id,gender:l.gender,season,feed:proof.feed,start:r.start,teamIds:ids,score:r.score.map(Number),missing,coreMissing:core,lastAttempt:attempt??null,source:proof.source,providerRequestAuthorized:false,canonicalWriteAllowed:false});
  }
 }
 candidates.sort((a,b)=>b.coreMissing-a.coreMissing||b.missing.length-a.missing.length||Date.parse(b.start)-Date.parse(a.start)||a.matchId.localeCompare(b.matchId));
 // Rotate genders where possible; one league cannot consume the entire plan
 // while other ready leagues have yet to receive a slot.
 const jobs=[],used=new Set(),round=new Set();
 while(jobs.length<limit&&jobs.length<candidates.length){
  const gender=jobs.at(-1)?.gender==='Men'?'Women':'Men';
  let next=candidates.find(c=>!used.has(c.matchId)&&!round.has(c.leagueId)&&c.gender===gender)||candidates.find(c=>!used.has(c.matchId)&&!round.has(c.leagueId));
  if(!next){round.clear();continue}
  jobs.push(next);used.add(next.matchId);round.add(next.leagueId);
 }
 const totals=groups.reduce((a,g)=>{for(const k of ['completed','missingCells','unbound','complete','cooldown','ready'])a[k]+=g[k];return a},{completed:0,missingCells:0,unbound:0,complete:0,cooldown:0,ready:0});
 if(totals.completed!==totals.complete+totals.unbound+totals.cooldown+totals.ready)throw Error('Population mismatch');
 return {schema:1,checkedAt:new Date(now).toISOString(),totals,groups,jobs,limit,networkRequests:0,canonicalWrites:0,publicationAuthorized:false,note:'Read-only request plan. Missing xG is not proof of provider support. No requests have been made.'};
}
module.exports={plan};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto'),root=path.join(__dirname,'..'),inputs=new Map();
 function read(p){const b=fs.readFileSync(p);inputs.set(p,crypto.createHash('sha256').update(b).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))}
 const report=read(process.argv[2]);if(report.networkRequests!==0||report.canonicalWrites!==0||typeof report.stagedFile!=='string'||path.basename(report.stagedFile)!=='history.json.gz'||!path.basename(path.dirname(report.stagedFile)).startsWith('rallybook-football-native-'))throw Error('Invalid native stage report');
 const a=read(report.stagedFile);if(a.matches.length!==report.totalRows)throw Error('Context row count mismatch');
 const result=plan(a,read(path.join(root,'dist/football-league-master.json')).competitions,read(path.join(root,'data/football-summary-cache.json.gz')));
 for(const [p,h] of inputs)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==h)throw Error('Input changed');
 console.log(JSON.stringify({...result,inputFilesVerified:inputs.size},null,2));
}
