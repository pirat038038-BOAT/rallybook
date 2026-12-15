'use strict';
// Recover access to retained standings by native season key, without attaching them
// to an unverified directory label or copying rankings into historical fixtures.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {createHash}=require('node:crypto');
const KEY=/^ESPN\|(soccer\/(?!all\|)[a-z0-9._-]+)\|(\d{4})$/;
function receipt(t){
 const m=KEY.exec(t.key||'');
 if(!m||t.provider!=='ESPN'||!Array.isArray(t.rows)||!t.rows.length)return null;
 const stamp=Date.parse(t.checkedAt);
 if(!Number.isFinite(stamp)||typeof t.checkedAt!=='string'||!/(Z|[+-]\d{2}:\d{2})$/i.test(t.checkedAt))return null;
 const scopes=new Map();
 for(const r of t.rows){
  const id=String(r.teamId??''),rank=r.views?.overall?.rank??r.rank;
  if(!/^[1-9]\d*$/.test(id)||!Number.isSafeInteger(rank)||rank<1||typeof r.scope!=='string'||!r.scope.trim()||r.season==null||!String(r.season).trim())return null;
  if(typeof r.teamKey!=='string'||!/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(r.teamKey)||r.teamKey.split('|').at(-1)!==id)return null;
  const k=JSON.stringify([r.scope,String(r.season)]);
  if(!scopes.has(k))scopes.set(k,{ids:new Set(),ranks:new Set()});
  const g=scopes.get(k);
  if(g.ids.has(id)||g.ranks.has(rank))return null;
  g.ids.add(id);g.ranks.add(rank);
 }
 return {key:t.key,checkedAt:t.checkedAt,leagueName:t.leagueName,rows:t.rows.length,scopes:scopes.size,digest:createHash('sha256').update(JSON.stringify(t)).digest('hex')};
}
function report(master,tables){
 const byKey=new Map(),invalid=new Map();
 for(const t of tables){
  if(!KEY.test(t.key||''))continue;
  const r=receipt(t);
  if(!r){invalid.set(t.key,(invalid.get(t.key)||0)+1);continue;}
  if(!byKey.has(t.key))byKey.set(t.key,new Map());
  byKey.get(t.key).set(r.digest,r);
 }
 const gaps=[],counts={};
 for(const l of master.leagues)for(const s of l.nativeSeasons){
  if(s.retainedTableSnapshots)continue;
  const found=[...(byKey.get(s.tableKey)?.values()||[])].sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt));
  const status=found.length?'native_table_available_review_label':invalid.has(s.tableKey)?'retained_table_validation_failed':'no_retained_native_table';
  counts[status]=(counts[status]||0)+1;
  gaps.push({directoryId:l.directoryId,country:l.country,league:l.league,category:l.category,priorityA:l.priorityA,nativeSeasonKey:s.tableKey,identityStatus:s.identityStatus,status,receipts:found,invalidReceipts:invalid.get(s.tableKey)||0,canonicalAttachAllowed:false});
 }
 return {scope:'Global exact native-season lookup of retained ESPN table receipts; label association, source authenticity and full season coverage not proven. No cross-provider merge or rank backdating.',gapAssociations:gaps.length,distinctGapKeys:new Set(gaps.map(g=>g.nativeSeasonKey)).size,validRetainedNativeKeys:byKey.size,statusCounts:counts,canonicalWrites:0,networkRequests:0,gaps};
}
function test(){
 const assert=require('node:assert/strict');
 const key='ESPN|soccer/eng.1|2026';
 const row={teamId:1,teamKey:'ESPN|football|||1',scope:'overall',season:'2026',rank:1};
 const t={key,provider:'ESPN',checkedAt:'2026-12-15T08:00:00Z',leagueName:'Example',rows:[row]};
 const master={leagues:[{directoryId:'A',league:'Alias',nativeSeasons:[{tableKey:key,retainedTableSnapshots:0}]}]};
 assert.equal(report(master,[t]).statusCounts.native_table_available_review_label,1);
 assert.equal(report(master,[{...t,rows:[row,row]}]).statusCounts.retained_table_validation_failed,1);
 assert.equal(report(master,[]).statusCounts.no_retained_native_table,1);
 assert.equal(report(master,[t,t]).gaps[0].receipts.length,1);
}
if(require.main===module){
 test();
 const master=JSON.parse(fs.readFileSync('football-league-season-master.json','utf8'));
 const tables=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'../dist/sports-detail/football/tables.json.gz')))).tables;
 if(!Array.isArray(tables))throw Error('Invalid standings archive');
 const out=report(master,tables);
 fs.writeFileSync('football-native-standings-recovery.json',JSON.stringify(out,null,2));
 console.log('Native standings recovery:',{...out,gaps:undefined});
}
module.exports={receipt,report};
