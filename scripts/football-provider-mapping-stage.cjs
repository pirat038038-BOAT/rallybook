'use strict';
// Native feed evidence inventory, not a live provider connection or authorization.
const {historicalIndex,historicalSeason,final,resolveLeagueId}=require('../dist/football-league-center.js');
function evidence(r){
 if(!r||!final(r))return null;
 const key=historicalSeason(r);if(!key)return null;
 const c=r.sourceContexts.find(x=>x?.provider==='ESPN');
 const feed=key.split('|')[1],mid=r.id.slice('espn-football-'.length);
 if(c.tableEligible===false||c.leagueSlug!==feed.split('/')[1]||typeof c.leagueName!=='string'||!c.leagueName.trim()||typeof c.source!=='string')return null;
 try{const u=new URL(c.source);if(u.protocol!=='https:'||u.hostname!=='www.espn.com'||u.port||u.username||u.password||!(new RegExp('/gameId/'+mid+'(?:/|$)').test(u.pathname)||JSON.stringify(u.searchParams.getAll('gameId'))===JSON.stringify([mid])))return null}catch{return null}
 return {feed,season:c.seasonYear,label:c.leagueName.trim(),matchId:r.id,teamIds:[String(r.aId),String(r.bId)],start:r.start,source:c.source};
}
function mappingInventory(master,rows,now=Date.now()){
 const idx=historicalIndex(rows,master),owner=new Map(),unmapped=new Map(),leagues=[];
 // Include B/C owners when checking collisions; never let a Priority A label hide a conflict.
 for(const l of master){
 const obs=new Map();
 for(const r of idx.byLeague.get(l.id)||[]){
 if(Date.parse(r.start)>=now)continue;
 const e=evidence(r);if(!e)continue;
 if(!obs.has(e.feed))obs.set(e.feed,new Map());
 const pair=JSON.stringify([Date.parse(e.start),...e.teamIds.slice().sort()]);
 const group=obs.get(e.feed);if(!group.has(pair))group.set(pair,e);
 if(!owner.has(e.feed))owner.set(e.feed,new Set());owner.get(e.feed).add(l.id);
 }
 if(l.priority!=='A')continue;
 const feeds=[...obs].map(([feed,es])=>({feed,distinctEvents:es.size,seasons:[...new Set([...es.values()].map(e=>e.season))].sort(),labels:[...new Set([...es.values()].map(e=>e.label))].sort(),examples:[...es.values()].slice(0,3)})).sort((a,b)=>b.distinctEvents-a.distinctEvents||a.feed.localeCompare(b.feed));
 leagues.push({id:l.id,name:l.name,country:l.country,gender:l.gender,feeds});
 }
 // Unmapped records are review material only. Track possible feed collisions, never assign by slug.
 const accepted=new Set([...idx.byLeague.values()].flat());
 const counts=new Map();for(const r of rows)if(typeof r?.id==='string')counts.set(r.id,(counts.get(r.id)||0)+1);
 for(const r of rows){
 if(!r||accepted.has(r)||counts.get(r.id)!==1||r.sourceConflicts||r.supplemental||r.kickoffConfirmed===false||!Number.isFinite(Date.parse(r.start))||Date.parse(r.start)>=now||resolveLeagueId(r,master))continue;
 const e=evidence(r);if(!e)continue;
 const k=JSON.stringify([e.feed,r.country??null,r.competition??null,r.gender??null,e.label]);
 if(!unmapped.has(k))unmapped.set(k,{feed:e.feed,country:r.country??null,competition:r.competition??null,gender:r.gender??null,nativeLabel:e.label,events:new Set(),examples:[]});
 const x=unmapped.get(k);x.events.add(e.matchId);if(x.examples.length<3)x.examples.push(e);
 }
 const unresolved=[...unmapped.values()].map(({events,...x})=>({...x,distinctEvents:events.size})).sort((a,b)=>b.distinctEvents-a.distinctEvents||a.feed.localeCompare(b.feed));
 const states={},byGender={Men:{},Women:{}};
 for(const l of leagues){
 for(const f of l.feeds){f.ownerIds=[...owner.get(f.feed)].sort();f.unmappedScopes=unresolved.filter(x=>x.feed===f.feed).length}
 const f=l.feeds[0];
 l.state=!f?'noEvidence':l.feeds.length!==1||f.ownerIds.length!==1?'ambiguous':f.unmappedScopes?'unresolvedScope':f.distinctEvents<2?'singleObservation':'reviewCandidate';
 l.providerRequestAuthorized=false;l.canonicalWriteAllowed=false;
 states[l.state]=(states[l.state]||0)+1;const g=byGender[l.gender]??(byGender[l.gender]={});g[l.state]=(g[l.state]||0)+1;
 }
 return {total:leagues.length,states,byGender,leagues,unresolved,acceptedRows:idx.diagnostics.accepted,networkRequests:0,canonicalWrites:0};
}
function compare(master,before,after,now=Date.now()){
 const a=mappingInventory(master,before,now),b=mappingInventory(master,after,now);
 return {checkedAt:new Date(now).toISOString(),before:{states:a.states,byGender:a.byGender,acceptedRows:a.acceptedRows},after:b,changed:b.leagues.filter(l=>a.leagues.find(x=>x.id===l.id)?.state!==l.state).map(l=>({id:l.id,from:a.leagues.find(x=>x.id===l.id)?.state,to:l.state})),networkRequests:0,canonicalWrites:0,note:'Recovered context and observed feed evidence are candidates only; no live feed verification or collection approval.'};
}
module.exports={evidence,mappingInventory,compare};
if(require.main===module){
 const fs=require('node:fs'),zlib=require('node:zlib'),path=require('node:path');
 if(process.argv.length!==3)throw Error('Usage: node scripts/football-provider-mapping-stage.cjs NATIVE_STAGE_REPORT.json');
 const root=path.join(__dirname,'..'),read=p=>JSON.parse((p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p)).toString('utf8'));
 const report=read(process.argv[2]);if(report.canonicalWrites!==0||report.networkRequests!==0||typeof report.stagedFile!=='string'||!path.basename(path.dirname(report.stagedFile)).startsWith('rallybook-football-native-')||path.basename(report.stagedFile)!=='history.json.gz')throw Error('Invalid native stage report');
 const master=read(path.join(root,'dist/football-league-master.json')).competitions,archive=read(path.join(root,'dist/sports-detail/football/history.json.gz')),staged=read(report.stagedFile);
 if(archive.sport!=='football'||staged.sport!=='football'||archive.matches.length!==staged.matches.length)throw Error('Invalid stage archive');
 for(let i=0;i<archive.matches.length;i++){const {sourceContexts:a,tableKeys:b,...x}=archive.matches[i],{sourceContexts:c,tableKeys:d,...y}=staged.matches[i];if(JSON.stringify(x)!==JSON.stringify(y))throw Error('Non-context change in stage')}
 console.log(JSON.stringify(compare(master,archive.matches,staged.matches),null,2));
}
