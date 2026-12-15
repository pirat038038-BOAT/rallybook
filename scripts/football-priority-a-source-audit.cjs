'use strict';
// Read retained Rallybook data only. A mapping candidate is not a confirmed provider connection.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {leagueRows,final,boundMetadata}=require('../dist/football-league-center.js');
function feedOf(r){
 if(r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id)||![r.aId,r.bId].every(v=>/^[1-9]\d*$/.test(String(v)))||String(r.aId)===String(r.bId))return null;
 const cs=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='ESPN');
 if(cs.length!==1)return null;
 const c=cs[0];
 if(!/^soccer\/[a-zA-Z0-9._-]+$/.test(c.feed)||c.feed==='soccer/all'||!Number.isInteger(c.seasonYear)||c.tableKey!=='ESPN|'+c.feed+'|'+c.seasonYear||JSON.stringify(c.teamIds)!==JSON.stringify([String(r.aId),String(r.bId)]))return null;
 const keys=Array.isArray(r.tableKeys)?r.tableKeys.filter(k=>typeof k==='string'&&k.startsWith('ESPN|soccer/')):[];
 if(keys.length&&new Set(keys).size!==1||keys.length&&keys[0]!==c.tableKey)return null;
 return c.feed;
}
function audit(master,history,boards,now){
 const candidates=[],feedOwners=new Map();
 for(const l of master.filter(l=>l.priority==='A')){
  const old=leagueRows(history,l,master),completed=old.filter(final);
  const fixtures=boards.flatMap(b=>leagueRows(b.matches,l,master).filter(r=>r.status==='scheduled'&&Date.parse(r.start)>now));
  const observed=[...old,...fixtures],feeds=new Map();
  for(const r of observed){const f=feedOf(r);if(!f)continue;if(!feeds.has(f))feeds.set(f,new Set());feeds.get(f).add(r.id)}
  for(const f of feeds.keys()){if(!feedOwners.has(f))feedOwners.set(f,new Set());feedOwners.get(f).add(l.id)}
  const metadata=completed.map(boundMetadata).filter(Boolean);
  const lineups=m=>m.teamIds.every(id=>Array.isArray(m.lineups)&&m.lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players)&&g.players.length>0).length===1);
  candidates.push({id:l.id,name:l.name,country:l.country,gender:l.gender,history:old.length,completed:completed.length,
   upcoming:new Set(fixtures.map(r=>r.id)).size,teamStats:metadata.filter(m=>m.teamIds.every(id=>Object.values(m.teamStats?.[id]||{}).some(v=>typeof v==='number'&&Number.isFinite(v)))).length,
   lineupGroupsBoth:metadata.filter(lineups).length,playerStats:metadata.filter(m=>lineups(m)&&m.lineups.some(g=>g.players.some(p=>p.matchStats&&Object.values(p.matchStats).some(v=>Number.isSafeInteger(v)&&v>=0)))).length,
   feedCandidates:[...feeds].map(([feed,ids])=>({feed,distinctFixtures:ids.size})).sort((a,b)=>b.distinctFixtures-a.distinctFixtures||a.feed.localeCompare(b.feed))});
 }
 for(const c of candidates){const f=c.feedCandidates;c.mappingState=!f.length?'noEvidence':f.length!==1||feedOwners.get(f[0].feed).size!==1?'ambiguous':f[0].distinctFixtures<2?'singleObservation':'reviewCandidate'}
 const states={};for(const c of candidates)states[c.mappingState]=(states[c.mappingState]||0)+1;
 return {checkedAt:new Date(now).toISOString(),priority:'A',total:candidates.length,states,leagues:candidates,networkRequests:0,canonicalWrites:0,note:'Counts describe retained matched records only. No upstream completeness or live provider availability is inferred.'};
}
function read(p){return JSON.parse(p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)).toString('utf8'):fs.readFileSync(p,'utf8'))}
function main(){
 const dist=process.argv[2]||path.join(__dirname,'../dist'),now=Date.now();
 const {competitions}=read(path.join(dist,'football-league-master.json'));
 const history=read(path.join(dist,'sports-detail/football/history.json.gz'));
 if(!Array.isArray(history.matches))throw Error('Invalid archive');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const boards=[],missingDates=[];
 for(let i=0;i<14;i++){const d=new Date(Date.parse(today+'T00:00:00Z')+i*86400000).toISOString().slice(0,10);
  try{const b=read(path.join(dist,'sports-daily/football',d+'.json.gz'));if(b.sport!=='football'||b.date!==d||!Array.isArray(b.matches))throw Error('invalid board');boards.push(b)}catch{missingDates.push(d)}}
 console.log(JSON.stringify({...audit(competitions,history.matches,boards,now),missingDates,loadedDays:boards.length},null,2));
}
module.exports={audit,feedOf};if(require.main===module)main();
