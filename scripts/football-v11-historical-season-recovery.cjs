'use strict';
// Historical season recovery queue. Explicit native season keys only.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {footballLeagueDirectory,footballPreKickoffRanks,footballValidScore}=require('../dist/football.js');
const {priorityQueue,inventory}=require('./football-v11-league-inventory.cjs');
const keyPattern=/^ESPN\|soccer\/(?!all\|)[a-z0-9._-]+\|\d{4}$/;
function seasonAudit(rows,tables,now=Date.now()){
 const ids=new Map(),groups=new Map();
 const validId=m=>typeof m.id==='string'&&m.id.trim();
 for(const m of rows)if(validId(m))ids.set(m.id,(ids.get(m.id)||0)+1);
 const get=k=>{if(!groups.has(k))groups.set(k,{tableKey:k,seasonYear:Number(k.split('|').at(-1)),storedRows:0,completedRows:0,verifiedResults:0,verifiedRankPairs:0,retainedTableSnapshots:0,missingResultRows:0,missingRankRows:0});return groups.get(k)};
 let unboundRows=0;
 for(const m of rows){
  const keys=[...new Set(Array.isArray(m.tableKeys)?m.tableKeys:[])],t=Date.parse(m.start);
  if(m.provider!=='ESPN'||!validId(m)||ids.get(m.id)!==1||m.supplemental||m.sourceConflicts?.length||m.kickoffConfirmed===false||keys.length!==1||typeof keys[0]!=='string'||!keyPattern.test(keys[0])||!Number.isFinite(t)||typeof m.start!=='string'||!/(Z|[+-]\d{2}:\d{2})$/i.test(m.start)||!['aId','bId'].every(k=>/^[1-9]\d*$/.test(String(m[k])))||String(m.aId)===String(m.bId)||!/^espn-football-[1-9]\d*$/.test(m.id)||!m.date||new Date(t+7*3600000).toISOString().slice(0,10)!==m.date||![Number(m.date.slice(0,4)),Number(m.date.slice(0,4))-1].includes(Number(keys[0].split('|').at(-1)))){unboundRows++;continue}
  const g=get(keys[0]);g.storedRows++;
  if(m.status!=='completed')continue;
  g.completedRows++;
  if(t<now&&footballValidScore(m)&&[1,2,'draw'].includes(m.winner))g.verifiedResults++;else g.missingResultRows++;
  if(t<now&&footballPreKickoffRanks(m,m.aKey)&&footballPreKickoffRanks(m,m.bKey))g.verifiedRankPairs++;else g.missingRankRows++;
 }
 for(const t of tables)if(typeof t.key==='string'&&keyPattern.test(t.key)&&Array.isArray(t.rows)&&t.rows.length)get(t.key).retainedTableSnapshots++;
 return {unboundRows,seasons:[...groups.values()].sort((a,b)=>b.seasonYear-a.seasonYear||a.tableKey.localeCompare(b.tableKey)).map(g=>({...g,actions:[...(!g.retainedTableSnapshots?['table_snapshot_review']:[]),...(!g.storedRows?['fixture_history_review']:[]),...(g.missingResultRows?['result_evidence_review']:[]),...(g.missingRankRows?['pre_kickoff_rank_evidence_review']:[])]}))};
}
function report(matches,tables){
 const rows=footballLeagueDirectory(matches,tables),inv=inventory(matches,tables),priority=new Set(inv.priorityA.candidates.map(l=>l.directoryId));
 if(rows.length!==inv.leagues.length)throw Error('Directory mismatch');
 const leagues=rows.map((l,i)=>({directoryId:inv.leagues[i].directoryId,country:l.country,name:l.name,category:l.category,priorityA:priority.has(inv.leagues[i].directoryId),...seasonAudit(l.matchRows,l.tableSnapshots)}));
 const totals={unboundRows:0,leagueSeasonGroups:0,missingTableGroups:0,missingRankRows:0,missingResultRows:0};
 for(const l of leagues){totals.unboundRows+=l.unboundRows;for(const g of l.seasons){totals.leagueSeasonGroups++;totals.missingTableGroups+=Number(!g.retainedTableSnapshots);totals.missingRankRows+=g.missingRankRows;totals.missingResultRows+=g.missingResultRows}}
 return {totals,scope:'Native ESPN league-season keys in retained archive; table existence is not complete standings; rank gaps require pre-kickoff evidence; no inferred seasons, network calls or canonical writes',leagues};
}
if(require.main===module){
 const assert=require('node:assert/strict');assert.equal(seasonAudit([{id:'x'}],[]).unboundRows,1);
 assert.equal(seasonAudit([],[{key:'ESPN|soccer/eng.1|2025',rows:[{}]}]).seasons[0].retainedTableSnapshots,1);
 const root=path.join(__dirname,'../dist/sports-detail/football'),read=(f,k)=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root,f))))[k];
 console.log(JSON.stringify(report(read('history.json.gz','matches'),read('tables.json.gz','tables')),null,2));
}
module.exports={seasonAudit,report};
