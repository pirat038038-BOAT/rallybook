const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'../dist/sports-daily.js'),'utf8');
const start=src.indexOf('function footballHistoryWindows('),end=src.indexOf('function footballHistorySummary(',start);
assert.ok(start>=0&&end>start);
const {validate,render}=Function('esc',src.slice(start,end)+'\nreturn {validate:footballHistoryGoalWindows,render:footballHistoryGoalSummary};')(String);
const ns=[5,10,15,20,25],day='2026-12-09',kick=day+'T20:00:00+07:00',keys=['ESPN|football|men||1','ESPN|football|men||2'];
const windows=Object.fromEntries(ns.map(n=>[n,{played:2,wins:1,draws:0,losses:1,complete:false}]));
const goals=Object.fromEntries(ns.map(n=>[n,{played:2,scoreSamples:1,complete:false,goalsFor:0,goalsAgainst:2,goalDifference:-2}]));
const scopes=w=>({overall:structuredClone(w),home:structuredClone(w),away:structuredClone(w)});
const row={date:day,start:kick,aId:'1',bId:'2',form:{ids:['1','2'],start:kick,keys,
 footballHistoryWindows:{basis:'canonical_completed_archive_before_fixture_date',cutoffDate:day,teams:[scopes(windows),scopes(windows)],h2h:windows},
 footballHistoryGoals:{basis:'canonical_recorded_final_score_before_fixture_date',cutoffDate:day,keys,teams:[scopes(goals),scopes(goals)],h2h:goals}}};
assert.ok(validate(row));
assert.match(render(row),/0 \/ 2 \/ -2/);
assert.match(render(row),/1\/5/);
for(const mutate of [g=>g.h2h[5].scoreSamples=3,g=>g.h2h[5].goalDifference=2,g=>g.h2h[5].complete=true,g=>g.keys=['bad','wrong'],g=>g.cutoffDate='2026-12-10']){
 const bad=structuredClone(row);mutate(bad.form.footballHistoryGoals);assert.equal(validate(bad),null);
}
assert.equal(validate({...row,kickoffConfirmed:false}),null);
assert.equal(validate({...row,sourceConflicts:true}),null);
console.log('Football V10.10.5 historical goal windows UI passed');
