'use strict';
const assert=require('node:assert/strict');
const {inventory,aliasCandidates}=require('./football-v11-league-inventory.cjs');
const report=inventory([{country:'England',competition:'Premier League',gender:'men'},{country:'Thailand',competition:'Thai League',gender:'men'}],[{key:'ESPN|soccer/eng.1|2026',leagueName:'English Premier League',rows:[]}]);
assert.equal(report.totals.registered,20);
assert.equal(report.totals.both,1);
assert.equal(report.totals.onlyMatches,1);
assert.equal(report.totals.noData,18);
assert.equal(report.totals.withAnyData,2);
assert.equal(report.leagues.find(x=>x.name==='Thai League 1').status,'matches_only');
assert.equal(inventory([],[]).totals.noData,19);
const thai=report.leagues.find(x=>x.name==='Thai League 1');
assert.deepEqual(thai.actions,['standings_recovery']);
assert.equal(thai.standingsApplicable,true);
assert.equal(thai.completion,'not_verified');
assert.equal(new Set(report.leagues.map(x=>x.directoryId)).size,report.totals.registered);
assert.equal(report.leagues.find(x=>x.name==='FA Cup').standingsApplicable,null);
assert.ok(report.leagues.find(x=>x.name==='FA Cup').actions.includes('standings_applicability_review'));
const samples=[
 {country:'Spain',category:'senior',name:'Test-League',directoryId:'1'},
 {country:'Spain',category:'senior',name:'Test League',directoryId:'2'},
 {country:'Spain',category:'women',name:'Test League',directoryId:'3'},
 {country:'France',category:'senior',name:'Test League',directoryId:'4'}
];
assert.equal(aliasCandidates(samples).length,1);
assert.deepEqual(aliasCandidates(samples)[0].entries.map(x=>x.directoryId),['1','2']);
assert.equal(report.aliasReview.idCollisions,0);
console.log('League inventory and recovery/alias tests passed');
