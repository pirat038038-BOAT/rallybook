'use strict';
const assert=require('node:assert/strict');
const {leagueRecoveryWorkbench:build,leagueRecoveryWorkbenchCsv:csv}=require('../dist/basketball-center.js');
const master=[
 {id:'1',name:'=NCAA',country:'USA',gender:'women',binding:{provider:'ESPN',feed:'basketball/womens-college-basketball'}},
 {id:'2',name:'Cup',country:'Europe',gender:'women',binding:{provider:'API-Basketball',leagueId:'360',sourceCountry:'Europe',sourceNames:['EuroCup Women'],competitionType:'cup'}},
 {id:'3',name:'Unknown',country:'Asia',gender:'men'}
];
const now=Date.parse('2026-12-31T12:00:00Z'),checkedAt='2026-12-31T11:30:00Z';
const cell=(name,eligible,available)=>({name,eligible,available,missing:eligible-available});
const rows=[
 {id:'1',provider:'ESPN',status:'observed',measurement:'canonical_display_audit',rows:20,columns:[cell('วันแข่งขัน',20,19),cell('ราคา A',20,17),cell('Q1',20,18),cell('Q2',0,0),cell('Q3',20,10),cell('Q3',20,19),cell('Q4',21,20)]},
 {id:'2',provider:'API-Basketball',status:'observed',measurement:'source_only_basic_fields',rows:5,columns:[cell('สกอร์',5,4)]},
 {id:'3',provider:null,status:'unmapped',rows:null,columns:null}
];
const plan={schema:1,sport:'basketball',basis:'priority_a_exact_native_daily_column_observations',target:90,checkedAt,days:['2026-12-30','2026-12-31','2027-01-01'].map(date=>({date,leagues:rows}))};
const r=build(plan,master,now);
assert.ok(r.fresh);
assert.equal(r.groups.length,9);
assert.equal(r.tasks.length,12);
assert.equal(r.tasks.reduce((n,t)=>n+t.gap,0),12);
assert.deepEqual([...new Set(r.tasks.map(t=>t.target))].sort(),[100,90,95]);
assert.equal(r.tasks.filter(t=>t.family==='odds').length,3);
assert.equal(r.tasks.filter(t=>t.family==='score_period').length,6);
assert.equal(r.tasks.filter(t=>t.family==='identity_status').length,3);
assert.equal(r.tasks.filter(t=>t.field==='Q3'||t.field==='Q4').length,0);
assert.equal(r.groups[0].measured,3);
assert.equal(r.groups[0].noSample,1);
assert.equal(r.groups[0].gap,3);
assert.equal(r.groups[1].gap,1);
assert.equal(r.groups[2].gap,null);
assert.equal(build(plan,master,now+3600000).fresh,false);
assert.equal(build(plan,master,now-3600000),null);
assert.equal(build({...plan,days:[plan.days[0],plan.days[0],plan.days[2]]},master,now),null);
assert.equal(build(plan,[...master,master[0]],now),null);
const bad=JSON.parse(JSON.stringify(plan));bad.days[0].leagues[1].provider='ESPN';
assert.equal(build(bad,master,now),null);
const wrong=JSON.parse(JSON.stringify(plan));wrong.days[0].leagues[1].measurement='canonical_display_audit';
assert.equal(build(wrong,master,now).groups[1].status,'invalid_observation');
const out=csv(r,r.tasks);
assert.ok(out.startsWith('\ufeff'));
assert.ok(out.includes('"\'=NCAA"'));
assert.equal(out.split('\r\n').length,13);
console.log('PASS recovery workbench: per-field goals, scope, duplicates, missing and stale evidence, CSV');
