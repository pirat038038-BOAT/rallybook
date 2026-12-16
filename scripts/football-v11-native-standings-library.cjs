'use strict';
// Materialize retained, validated standings for exact native-season lookup.
// The new read model never attaches a table to an unverified league or rewrites archives.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {receipt}=require('./football-v11-native-standings-recovery.cjs');
function build(recovery,tables,now=Date.now()){
 const valid=new Map();
 for(const t of tables){
  const p=receipt(t);
  if(!p||Date.parse(p.checkedAt)>now)continue;
  if(!valid.has(p.key))valid.set(p.key,new Map());
  valid.get(p.key).set(p.digest,{receipt:p,table:t});
 }
 const keys=[...new Set(recovery.gaps.map(g=>g.nativeSeasonKey))].sort();
 const records=[],unresolved=[];
 for(const key of keys){
  const rows=[...(valid.get(key)?.values()||[])];
  if(!rows.length){unresolved.push({key,reason:'no_valid_retained_snapshot'});continue;}
  const latest=Math.max(...rows.map(r=>Date.parse(r.receipt.checkedAt)));
  const choices=rows.filter(r=>Date.parse(r.receipt.checkedAt)===latest);
  if(choices.length!==1){unresolved.push({key,reason:'conflicting_latest_snapshots'});continue;}
  const {receipt:p,table:t}=choices[0];
  records.push({nativeSeasonKey:key,receipt:p,table:t});
 }
 const available=new Set(records.map(r=>r.nativeSeasonKey));
 const gapRows=recovery.gaps.map(g=>({directoryId:g.directoryId,league:g.league,country:g.country,nativeSeasonKey:g.nativeSeasonKey,previousDirectoryTableAvailable:false,nativeLookupAvailable:available.has(g.nativeSeasonKey),canonicalAttachAllowed:false}));
 return {scope:'Retained native standings read model, exact provider/competition/season lookup only. Latest valid observation is not current or pre-kickoff ranking. No league alias merge or external completeness certification.',checkedAt:new Date(now).toISOString(),metrics:{gapAssociations:gapRows.length,distinctGapKeys:keys.length,beforeDirectoryTablesForGaps:0,afterNativeLookupAssociations:gapRows.filter(g=>g.nativeLookupAvailable).length,afterNativeLookupKeys:records.length,materializedTeamRows:records.reduce((n,r)=>n+r.table.rows.length,0),canonicalRecoveredAssociations:0},records,gapRows,unresolved,canonicalWrites:0,networkRequests:0};
}
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function render(out){
 const sections=out.records.map(r=>{
  const rows=r.table.rows.slice().sort((a,b)=>String(a.scope).localeCompare(String(b.scope))||(a.views?.overall?.rank??a.rank)-(b.views?.overall?.rank??b.rank));
  return '<details><summary>'+esc(r.nativeSeasonKey)+' · '+esc(r.table.leagueName)+' · '+r.table.rows.length+' teams</summary><p>Observed: '+esc(r.receipt.checkedAt)+'</p><table><thead><tr><th>Scope</th><th>Season</th><th>Rank</th><th>Team</th><th>Played</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>GD</th><th>Pts</th></tr></thead><tbody>'+rows.map(t=>{const v=t.views?.overall||{};return '<tr>'+[t.scope,t.season,v.rank??t.rank,t.name??t.teamKey,v.played??t.played,v.wins??t.wins,v.draws??t.draws,v.losses??t.losses,v.for??t.goalsFor,v.against??t.goalsAgainst,v.difference??t.goalDifference,v.points??t.points].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></details>';
 }).join('');
 return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football Native Standings</title><style>body{font:15px system-ui;margin:24px;color:#173652}details{margin:12px 0;padding:12px;border:1px solid #ccd8e3;overflow:auto}summary{cursor:pointer;font-weight:700}table{border-collapse:collapse;width:100%;white-space:nowrap}td,th{padding:8px;border:1px solid #dde5ed}th{background:#173652;color:white}input{padding:10px;width:min(400px,90%)}[hidden]{display:none}</style><h1>Rallybook – Native Standings Library</h1><p>'+esc(out.scope)+'</p><p>Native keys: '+out.metrics.afterNativeLookupKeys+' · Team rows: '+out.metrics.materializedTeamRows+' · Associations available for review: '+out.metrics.afterNativeLookupAssociations+'</p><input id="q" aria-label="Search standings" placeholder="ค้นหารหัสลีก / ชื่อลีก">'+sections+'<script>const q=document.querySelector("#q");q.addEventListener("input",()=>{for(const d of document.querySelectorAll("details"))d.hidden=!d.querySelector("summary").textContent.toLowerCase().includes(q.value.trim().toLowerCase())})</script></html>';
}
function test(){
 const assert=require('node:assert/strict'),key='ESPN|soccer/eng.1|2026';
 const row={teamId:1,teamKey:'ESPN|football|||1',scope:'overall',season:'2026',rank:1};
 const t={key,provider:'ESPN',leagueName:'Example',checkedAt:'2026-12-15T08:00:00Z',rows:[row]};
 const recovery={gaps:[{nativeSeasonKey:key,directoryId:'A'},{nativeSeasonKey:key,directoryId:'B'}]},now=Date.parse('2026-12-15T09:00:00Z');
 const a=build(recovery,[t,t],now);
 assert.equal(a.metrics.afterNativeLookupKeys,1);assert.equal(a.metrics.afterNativeLookupAssociations,2);assert.equal(a.metrics.materializedTeamRows,1);assert.equal(a.metrics.canonicalRecoveredAssociations,0);
 assert.equal(build(recovery,[t,{...t,rows:[{...row,rank:2}]}],now).unresolved[0].reason,'conflicting_latest_snapshots');
 assert.equal(build(recovery,[t],now-7200000).metrics.afterNativeLookupKeys,0);
 assert(render(a).includes('Example'));
}
if(require.main===module){
 test();
 const recovery=JSON.parse(fs.readFileSync('football-native-standings-recovery.json','utf8'));
 const tables=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'../dist/sports-detail/football/tables.json.gz')))).tables;
 const out=build(recovery,tables);
 fs.writeFileSync('football-native-standings-library.json',JSON.stringify(out,null,2));
 fs.writeFileSync('football-native-standings-library.html',render(out));
 console.log('Native standings library:',out.metrics,'unresolved:',out.unresolved.length);
}
module.exports={build,render};
