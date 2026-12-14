'use strict';
// Offline historical backfill from retained observations only. Never changes an existing match.
const {historicalIndex,resolveLeagueId,final}=require('../dist/football-league-center.js');
const {evidence,mappingInventory}=require('./football-provider-mapping-stage.cjs');
const time=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v));
const dayFmt=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'});
const validKey=v=>typeof v==='string'&&v.trim()&&!['0','-1','-2','none','null','undefined','unknown',''].includes(v.split('|').at(-1).toLowerCase());
const aliases=r=>[...new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(x=>typeof x==='string'&&x.trim()):[])])];
const scoreOK=r=>final(r)&&(r.winner==='draw'?Number(r.score[0])===Number(r.score[1]):Number(r.score[r.winner-1])>Number(r.score[2-r.winner]));
function expand(archive,observations,master,now=Date.now()){
 if(archive?.sport!=='football'||!Array.isArray(archive.matches)||!Array.isArray(observations)||!Array.isArray(master))throw Error('Invalid backfill input');
 const old=archive.matches,idx=historicalIndex(old,master),mapping=mappingInventory(master,old,now);
 const eligible=new Map(mapping.leagues.filter(l=>l.state==='reviewCandidate').map(l=>[l.id,l.feeds[0].feed]));
 const teamKeys=new Map(),ids=new Set(),pairDates=new Map(),knownNames=new Map();
 const remember=(m,k,v)=>{if(!m.has(k))m.set(k,new Set());m.get(k).add(v)};
 const pair=(a,b)=>JSON.stringify([a,b].sort());
 const pairStamp=(a,b,t)=>{const k=pair(a,b);if(!pairDates.has(k))pairDates.set(k,[]);pairDates.get(k).push(t)};
 // All archive IDs, aliases and pair histories block duplicates, even outside Priority A.
 for(const r of old){
 if(!r||typeof r.id!=='string')continue;
 for(const id of aliases(r))ids.add(id);
 if(validKey(r.aKey)&&validKey(r.bKey)&&time(r.start))pairStamp(r.aKey,r.bKey,Date.parse(r.start));
 }
 for(const id of Object.keys(archive.lookup||{}))ids.add(id);
 for(const [league,rows] of idx.byLeague)for(const r of rows){
 const e=evidence(r);if(!e||!eligible.has(league)||eligible.get(league)!==e.feed||!time(r.start)||Date.parse(r.start)>=now||!scoreOK(r))continue;
 for(const [native,key,name] of [[r.aId,r.aKey,r.a],[r.bId,r.bKey,r.b]]){
 if(validKey(key)&&typeof name==='string'&&name.trim()){
 const k=JSON.stringify([league,String(native)]);remember(teamKeys,k,key);
 remember(knownNames,k,name.trim().toLowerCase());
 }
 }
 }
 const raw=new Map();
 for(const o of observations){
 const r=o?.row;if(r?.provider!=='ESPN'||typeof r.id!=='string'||!/^espn-football-[1-9]\d*$/.test(r.id))continue;
 if(!raw.has(r.id))raw.set(r.id,[]);raw.get(r.id).push(o);
 }
 const report={before:old.length,rawNativeIds:raw.size,eligibleLeagues:eligible.size,alreadyPresent:0,invalidOrUnmapped:0,conflicting:0,unknownTeamIdentity:0,pairCollision:0,added:0,byLeague:{},evidence:[],networkRequests:0,canonicalWrites:0};
 const proposed=[],accepted=[];
 for(const [id,group] of raw){
 if(ids.has(id)){report.alreadyPresent++;continue}
 const valid=[];let conflict=false;
 for(const o of group){
 const r=o.row;
 if(r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!time(r.start)||r.date!==dayFmt.format(new Date(r.start))){conflict=true;continue}
 if(r.status!=='completed')continue;
 if(!scoreOK(r)){conflict=true;continue}
 const e=evidence(r),l=resolveLeagueId(r,master);
 if(!e||!l||eligible.get(l)!==e.feed||Date.parse(r.start)>=now)continue;
 valid.push({r,e,l,origin:o.origin});
 }
 if(!valid.length){report[conflict?'conflicting':'invalidOrUnmapped']++;continue}
 const v=valid[0],sig=x=>JSON.stringify([x.l,x.e.feed,x.e.season,Date.parse(x.r.start),x.e.teamIds,x.r.score.map(Number),x.r.winner]);
 // All observations of the native ID must agree on ordered teams, kickoff and final result, even if context is missing.
 for(const o of group){
 const r=o.row;
 if(String(r.aId)!==v.e.teamIds[0]||String(r.bId)!==v.e.teamIds[1]||Date.parse(r.start)!==Date.parse(v.r.start)||r.status==='completed'&&(!scoreOK(r)||JSON.stringify(r.score.map(Number))!==JSON.stringify(v.r.score.map(Number))||r.winner!==v.r.winner))conflict=true;
 }
 if(conflict||valid.some(x=>sig(x)!==sig(v))){report.conflicting++;continue}
 const {r,e,l}=v;
 const keys=e.teamIds.map((native,i)=>{
 const k=JSON.stringify([l,native]),ks=teamKeys.get(k),names=knownNames.get(k),name=i?r.b:r.a;
 return ks?.size===1&&typeof name==='string'&&names?.has(name.trim().toLowerCase())?[...ks][0]:null;
 });
 if(keys.some(k=>!k)||keys[0]===keys[1]){report.unknownTeamIdentity++;continue}
 const stamp=Date.parse(r.start);
 if((pairDates.get(pair(...keys))||[]).some(t=>Math.abs(t-stamp)<=36*3600000)){report.pairCollision++;continue}
 // Keep the minimum verified historical fields. Do not import raw odds, player stats or guessed ranks.
 const row={id,provider:'ESPN',date:r.date,time:new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(r.start)),start:r.start,a:r.a,b:r.b,aId:e.teamIds[0],bId:e.teamIds[1],aKey:keys[0],bKey:keys[1],country:r.country,competition:r.competition,gender:r.gender,status:'completed',score:r.score.map(Number),winner:r.winner,source:e.source,checkedAt:r.checkedAt??null,sourceContexts:r.sourceContexts,tableKeys:['ESPN|'+e.feed+'|'+e.season],aliasIds:[id],prices:[null,null]};
 proposed.push({row,l,stamp,proof:{matchId:id,leagueId:l,sourceFile:v.origin,feed:e.feed,season:e.season}});
 }
 const pendingPairs=new Map();for(const x of proposed){const k=pair(x.row.aKey,x.row.bKey);if(!pendingPairs.has(k))pendingPairs.set(k,[]);pendingPairs.get(k).push(x)}
 for(const x of proposed){if(pendingPairs.get(pair(x.row.aKey,x.row.bKey)).some(y=>y!==x&&Math.abs(y.stamp-x.stamp)<=36*3600000)){report.pairCollision++;continue}accepted.push(x.row);report.evidence.push(x.proof);report.byLeague[x.l]=(report.byLeague[x.l]||0)+1}
 const all=[...old,...accepted];
 const verified=historicalIndex(all,master),retained=new Set([...verified.byLeague.values()].flat());
 const oldAccepted=new Set([...idx.byLeague.values()].flat());
 if([...oldAccepted].some(r=>!retained.has(r))||accepted.some(r=>!retained.has(r)))throw Error('Backfill caused identity regression');
 const lookup={...(archive.lookup||{})};for(const r of accepted)lookup[r.id]=r.id;
 const dates=all.map(r=>r?.date).filter(d=>typeof d==='string').sort();
 const out={...archive,matches:all,lookup,coverage:{...(archive.coverage||{}),records:all.length,completed:all.filter(r=>r?.status==='completed').length,confirmedResults:all.filter(r=>r?.status==='completed'&&[1,2,'draw'].includes(r.winner)&&!r.sourceConflicts).length,from:dates[0]??null,to:dates.at(-1)??null},staging:{kind:'retainedHistoricalBackfill',checkedAt:new Date(now).toISOString(),publicationAuthorized:false}};
 report.added=accepted.length;report.after=all.length;report.acceptedBefore=idx.diagnostics.accepted;report.acceptedAfter=verified.diagnostics.accepted;
 return {archive:out,report};
}
module.exports={expand};
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),os=require('node:os'),crypto=require('node:crypto');
 const root=path.join(__dirname,'..'),inputs=new Map();
 const read=p=>{const b=fs.readFileSync(p);inputs.set(p,crypto.createHash('sha256').update(b).digest('hex'));return JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(b):b).toString('utf8'))};
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-historical-backfill-stage.cjs NATIVE_STAGE_REPORT.json');
 const s=read(process.argv[2]);
 if(s.canonicalWrites!==0||s.networkRequests!==0||typeof s.stagedFile!=='string'||!path.basename(path.dirname(s.stagedFile)).startsWith('rallybook-football-native-')||path.basename(s.stagedFile)!=='history.json.gz')throw Error('Invalid native stage report');
 const archive=read(s.stagedFile),master=read(path.join(root,'dist/football-league-master.json')).competitions;
 const canonical=read(path.join(root,'dist/sports-detail/football/history.json.gz'));
 if(archive.matches.length!==canonical.matches.length)throw Error('Native stage row count changed');
 for(let i=0;i<archive.matches.length;i++){const {sourceContexts:a,tableKeys:b,...x}=canonical.matches[i],{sourceContexts:c,tableKeys:d,...y}=archive.matches[i];if(JSON.stringify(x)!==JSON.stringify(y))throw Error('Invalid native stage mutation')}
 const raw=[],extra=path.join(root,'data/sports-history.json.gz');if(fs.existsSync(extra))for(const row of Object.values(read(extra).matches?.football||{}))raw.push({origin:'data/sports-history.json.gz',row});
 const dir=path.join(root,'dist/sports-daily/football');
 for(const name of fs.readdirSync(dir).filter(s=>s.endsWith('.json.gz')).sort()){
 const b=read(path.join(dir,name)),date=name.slice(0,-8);
 if(b.sport==='football'&&b.date===date&&Array.isArray(b.matches))for(const row of b.matches)if(row?.date===date)raw.push({origin:'dist/sports-daily/football/'+name,row});
 }
 const result=expand(archive,raw,master);
 for(const [p,h] of inputs)if(crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')!==h)throw Error('Input changed');
 const out=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-football-history-')),'history.json.gz'),tmp=out+'.tmp';
 fs.writeFileSync(tmp,zlib.gzipSync(JSON.stringify(result.archive)),{flag:'wx'});fs.renameSync(tmp,out);
 console.log(JSON.stringify({...result.report,stagedFile:out,inputFilesVerified:inputs.size,publicationAuthorized:false},null,2));
}
