const assert=require('node:assert/strict');
const {plan,scopeInventory}=require('./football-league-refresh-review.cjs');
const report={historyAvailable:true,tablesAvailable:true,missingDates:['2026-12-14'],leagues:[
 {id:'FB0001',gender:'Men',history:20,standings:1,completed:10,fullLineups:5,teamStats:9,playerStats:8},
 {id:'FB0002',gender:'Women',history:10,standings:0,completed:10,fullLineups:2,teamStats:10,playerStats:10},
 {id:'FB0003',gender:'Men',history:0,standings:0,completed:0,fullLineups:0,teamStats:0,playerStats:0},
 {id:'FB0004',gender:'Women',history:null,standings:null,completed:null,fullLineups:null,teamStats:null,playerStats:null}
]};
const p=plan(report);
assert.equal(p.totalReviewActions,6);
assert.equal(p.queue[0].action,'reviewDailyBoard');
assert.equal(p.queue[1].leagueId,'FB0003');
assert.equal(p.queue[2].action,'reviewSeasonTableBinding');
assert.equal(p.queue[3].gender,'Men');
assert.equal(p.queue[4].gender,'Women');
assert.equal(p.queue[4].shortfall,7);
assert.equal(p.queue[5].action,'reviewPlayerStatPresence');
assert.equal(p.queue.some(x=>x.leagueId==='FB0004'),false);
assert.equal(p.queue.every(x=>x.automaticWriteAllowed===false&&x.providerRequestAuthorized===false),true);
assert.equal(plan(report,2).queue.length,2);
assert.equal(plan({...report,historyAvailable:false,tablesAvailable:false},2).queue[0].priority,0);
assert.equal(plan({...report,missingDates:[],leagues:[]}).totalReviewActions,0);
console.log('Post-refresh recovery review regression passed');

const inv=scopeInventory([{country:'England',competition:'Premier League',gender:'men',provider:'ESPN',sourceContexts:[{provider:'ESPN',feed:'soccer/eng.1'}]},{country:'England',competition:'Premier League',gender:'men',provider:'ESPN',sourceContexts:[{provider:'ESPN',feed:'soccer/all'}]},{competition:'Unknown',provider:'Other'}]);
assert.equal(inv.rawRows,3);
assert.equal(inv.distinctScopes,2);
assert.equal(inv.missingCountry,1);
assert.equal(inv.missingGender,1);
assert.deepEqual(inv.scopes[0].feeds,['soccer/eng.1']);
assert.equal(inv.scopes[0].rows,2);
assert.equal(scopeInventory(null),null);
