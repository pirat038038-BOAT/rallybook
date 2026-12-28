const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const c={window:{},Intl,Date,Set,URL,URLSearchParams};
vm.createContext(c);
for(const f of ['hub-core','sports-daily','sports-country-codes']){
 vm.runInContext(fs.readFileSync('dist/'+f+'.js','utf8'),c);
}
const S=c.window.RallybookSports,now=Date.parse('2026-12-26T02:00:00Z');
const original=Object.freeze({date:'2026-12-26',time:'00:00',start:'2026-12-26T00:00:00+07:00',
 a:'USM Alger',b:'MC Alger',country:'Algeria',competition:'Algeria. Ligue 1',provider:'Betapilive',
 id:'betapilive-football-1234',aId:'a1',bId:'b2',status:'scheduled',score:[null,null],
 checkedAt:'2026-12-25T15:00:00Z',source:'https://stats.betapilive.com/football/match/1234',prices:[2,3]});
const final={...original,start:'2026-12-25T17:00:00.000Z',b:'Alger',competition:'Ligue 1',provider:'Scores24',
 id:'scores24-football-345',checkedAt:'2026-12-25T20:00:00Z',status:'completed',winner:1,score:[2,0],prices:[null,null]};
const [a,b]=S.footballBoardView([original,final],now);
assert.equal(a.status,'unconfirmed');
assert.equal(original.status,'scheduled');
assert.equal(b.status,'completed');
assert.equal(a.score[0],null);assert.equal(b.prices[0],null);
assert.equal(a.reviewPeer.provider,'Scores24');assert.equal(b.reviewPeer.provider,'Betapilive');
assert.match(S.footballSourceSummary([a,b]),/พบ 1 คู่/);
assert.match(S.rowCells(a,'football')[5],/รอยืนยันผล.*เลยเวลาเริ่ม.*scores24-football-345/);
assert.equal(S.rowCells(b,'football').length,25);
for(const change of [{start:'2026-12-25T17:01:00Z'},{date:'2026-12-25'},{country:'Egypt'},
 {competition:'League Cup'},{a:'Alger',b:'USM Alger'},{kickoffConfirmed:false},{sourceConflicts:[{}]},
 {gender:'women'},{provider:original.provider},{b:'USM Alger'}]){
 assert(!S.footballBoardView([{...original,gender:'men'},{...final,...change}],now).some(r=>r.reviewPeer));
}
assert(!S.footballBoardView([original,final,{...final,id:'other'}],now).some(r=>r.reviewPeer));
const [live,old,late,postponed,cancelled,future]=S.footballBoardView([
 {...original,status:'live',checkedAt:'2026-12-26T01:00:00Z'},
 {...original,status:'live',checkedAt:'2026-12-26T00:59:59Z',score:['0','1']},
 {...original,status:'live',checkedAt:'2026-12-26T02:00:01Z'},
 {...original,status:'postponed'}, {...original,status:'cancelled'},
 {...original,start:'2026-12-26T02:00:10Z'}],now);
assert.equal(live.status,'live');assert.equal(old.status,'unconfirmed');assert.equal(late.status,'unconfirmed');
assert.match(S.rowCells(old,'football')[6],/0 – 1.*ครั้งล่าสุด/);
assert.equal(postponed.status,'postponed');assert.equal(cancelled.status,'cancelled');assert.equal(future.status,'scheduled');
const rows=[a,b,live,old,late,postponed,cancelled,future],counts=S.metrics(rows,'football');
for(const status of ['scheduled','unconfirmed','live','other','completed']){
 assert.equal(counts[status],S.filter(rows,{sport:'football',status}).length);
}
assert.equal(counts.unconfirmed,3);assert.equal(counts.other,2);
assert.equal(S.metrics(rows,'volleyball').other,5);
const strip=S.dateStrip({dates:{'2026-12-26':{matches:8},'2027-01-02':{matches:46},'2027-01-03':{matches:17}}},original.date,'football');
assert.match(strip,/2027-01-02/);assert.doesNotMatch(strip,/2027-01-03/);
console.log('PASS: football peer review, no field transfers, Bangkok week rollover, stale states and filters');
const receipt={state:'recovered',updated:2,added:1,retained:5,observedAt:original.checkedAt};
const doc={matches:rows,attemptedAt:original.checkedAt,hourlyRecovery:receipt};
assert.match(S.footballUpdateText(doc),/อัปเดต 2 · เพิ่ม 1 · คงข้อมูลเดิม 5/);
assert.doesNotMatch(S.footballUpdateText({...doc,matches:[a]}),/อัปเดต/);
assert.doesNotMatch(S.footballUpdateText({...doc,attemptedAt:final.checkedAt}),/อัปเดต/);

const fixture={...original,start:'2026-12-26T18:30:00+07:00',country:'England',competition:'England. National League North',
 time:'18:30',a:'Alpha',b:'Brackley Town',discipline:'teams',standings:[null,null]};
function sampleStanding(i,previous){
 const year=previous?2025:2026,season=previous?'2025–26 National League':'2026–27 National League';
 const source='https://en.wikipedia.org/wiki/'+encodeURIComponent(season.replaceAll(' ','_'));
 const teamId=fixture[i?'b':'a'].replaceAll(' ','_')+'_F.C.';
 const overall={rank:i+1,played:4,wins:3-i,draws:i,losses:1};
 return {...overall,views:{overall},source,teamId,sourceTeamId:teamId,league:fixture.competition,scope:'North',
  provider:'Wikipedia',license:'https://creativecommons.org/licenses/by-sa/4.0/',seasonYear:year,season,asOf:'2026-12-19',
  basis:previous?'closed_same_league_verified_club_article':'reviewed_league_ordered_club_articles',checkedAt:fixture.checkedAt};
}
const pair=[sampleStanding(0,false),sampleStanding(1,false)];
const observation={binding:{...fixture,sourceMatchId:null,gender:null},sourceTeamIds:pair.map(s=>s.teamId),source:pair[0].source,
 asOf:pair[0].asOf,checkedAt:pair[0].checkedAt,standings:pair,previous:[sampleStanding(0,true),sampleStanding(1,true)]};
const project=(row=fixture,obs=observation)=>S.footballTeamSeasons(row,{footballTeamSeasons:{[fixture.id]:obs}},now);
const withStats=project();
assert.equal(S.footballRecordCoverage([withStats]).flat().join(','),'1,1,1,1,1,1,1,1,1,1');
assert.equal(S.rowCells(withStats,'football').length,25);
assert.match(S.rowCells(withStats,'football').join(''),/Wikipedia contributors.*CC BY-SA 4.0/);
assert.equal(S.footballRecordReport([withStats]).split('<b>1 / 1</b>').length,11);
assert.deepEqual(fixture.standings,[null,null]);
for(const change of [{start:'2026-12-26T19:00:00+07:00'},{aId:'other'},{b:'Other'},{competition:'Cup'},
 {gender:'women'},{provider:'ESPN'},{kickoffConfirmed:false},{sourceConflicts:true}]){
 const row={...fixture,...change};
 assert.equal(project(row),row);
}
for(const change of [{sourceTeamIds:observation.sourceTeamIds.slice().reverse()},{standings:[pair[0],pair[0]]},
 {standings:[{...pair[0],played:8},pair[1]]},{checkedAt:fixture.start},{asOf:'2026-12-30'}]){
 assert.equal(project(fixture,{...observation,...change}),fixture);
}
const native={...fixture,provider:'ESPN',standings:pair};
const adjacent={rank:2,basis:'closed_adjacent_espn_division',checkedAt:fixture.checkedAt,sourceMatchId:native.id,sourceTeamId:native.aId,
 league:'English League Championship',season:'2025-26 English League Championship',country:'England',leagueSlug:'eng.2',
 currentLeagueSlug:'eng.1',source:'https://site.api.espn.com/apis/v2/sports/soccer/eng.2/standings?season=2025&groups=50&limit=1000'};
const withPrior=item=>S.footballTeamSeasons({...native,competition:'English Premier League',form:{start:native.start,
 ids:[native.aId,native.bId],priorDivision:[item,null]}},{},now);
assert.equal(withPrior(adjacent).form.previous[0],adjacent);
assert.equal(withPrior({...adjacent,sourceTeamId:native.bId}).form.previous,undefined);
assert.equal(withPrior({...adjacent,currentLeagueSlug:'eng.5'}).form.previous,undefined);
assert.match(S.footballRecordReport([withStats,fixture]),/ครบ 1 \/ 2 คู่/);
const moved={...observation.previous[0],basis:'closed_adjacent_wikipedia_division',country:'England',
 currentLeague:fixture.competition,league:'National League South',currentTier:6,priorTier:6,asOf:null};
const fromOtherLeague=(change={},row=fixture)=>project(row,{...observation,previous:[{...moved,...change},null]});
const lateral=fromOtherLeague();
assert.equal(lateral.form.previous[0].league,'National League South');
assert.match(S.rowCells(lateral,'football').join(''),/ต่างดิวิชัน · National League South/);
for(const patch of [{teamId:'x'},{sourceTeamId:'x'},{currentTier:8},{priorTier:5.5},{country:'Scotland'},
 {currentLeague:'Cup'},{source:'https://example.org'},{asOf:'2026-05-02'},{checkedAt:fixture.start}]){
 assert.equal(fromOtherLeague(patch).form.previous[0],null);
}
const fixed={...fixture,standings:[{rank:6},{rank:3}],form:{previous:[{rank:7},null]}};
assert.equal(fromOtherLeague({},fixed),fixed);
const nativeTable={...fixed,form:{}};
assert.equal(fromOtherLeague({},nativeTable).standings,nativeTable.standings);
for(const code of ['esp','fra']){
 const country=code==='esp'?'Spain':'France',league=code==='esp'?'Spanish LALIGA 2':'French Ligue 2';
 const item={...adjacent,country,league,season:'2025-26 '+league,leagueSlug:code+'.2',currentLeagueSlug:code+'.1',
  source:adjacent.source.replace('eng.2',code+'.2')};
 const row={...native,country,competition:code==='esp'?'LALIGA':'French Ligue 1',form:{start:native.start,
  ids:[native.aId,native.bId],priorDivision:[item,null]}};
 assert.equal(S.footballTeamSeasons(row,{},now).form.previous[0],item);
}
console.log('PASS daily team records, 10 fields, 25 columns, attribution and ordered identity');

// An open, unpinned page tracks Bangkok today, even after device sleep.
let wall=Date.parse('2026-12-31T16:59:59Z');
const clock=S.footballDayClock(null,()=>wall);
assert.equal(clock.read(),'2026-12-31');
assert.equal(clock.delay(),1050);
assert.equal(clock.due(),false);
const timers=new Map(),listeners={},loads=[],input={},button={setAttribute(k,v){this[k]=v}};
let timerId=0;
c.setTimeout=(fn,delay)=>{timers.set(++timerId,{fn,delay});return timerId};
c.clearTimeout=id=>timers.delete(id);
c.document={hidden:false,addEventListener:(event,f)=>{listeners[event]=f}};
c.window.addEventListener=c.document.addEventListener;
const refresh=S.followFootballDays(clock,input,button,()=>loads.push(input.value));
refresh();
assert.equal(button['aria-pressed'],'true');
wall+=1050;
timers.get(timerId).fn();
assert.equal(input.value,'2027-01-01');
listeners.pageshow();
assert.equal(loads.length,2);
assert.equal(timers.size,1);
clock.select('2027-01-04');refresh();
assert.equal(button['aria-pressed'],'false');
c.document.hidden=true;listeners.visibilitychange();
assert.equal(timers.size,0);
wall+=86400000;
c.document.hidden=false;listeners.visibilitychange();
assert.equal(input.value,'2027-01-04');
clock.select(null);refresh();
assert.equal(input.value,'2027-01-02');
wall+=86400000;listeners.pageshow();
assert.equal(input.value,'2027-01-03');
assert.equal(S.footballDayClock('2026-02-30',()=>wall).read(),'2027-01-03');
assert.equal(S.footballDayClock('2026-12-31',()=>wall).read(),'2026-12-31');
wall+=119999;
assert.equal(clock.due(),false);
wall++;
assert.equal(clock.due(),true);
assert.match(S.dateStrip({dates:{}},'2027-01-03','football'),/รอข้อมูล/);
const extraRow={...fixture,id:'mo-football-78-a1',sourceMatchId:'78',provider:'MoviOdds',supplemental:true,
 sourceSignature:{home:fixture.a,away:fixture.b,league:fixture.competition,kickoffUtc:fixture.start}};
const dated={sport:'football',date:fixture.date,supplementalOnly:true,matches:[extraRow]};
assert.equal(S.footballSupplementalRows(dated,fixture.date).length,1);
for(const change of [{date:'2026-12-25'},{sport:'basketball'},{supplementalOnly:false},
 {matches:[extraRow,extraRow]},{matches:[{...extraRow,a:'wrong team'}]},{matches:[null]}]){
 assert.equal(S.footballSupplementalRows({...dated,...change},fixture.date).length,0);
}
assert.match(S.footballUpdateText({awaitingPrimary:true,date:fixture.date}),/รอตารางหลัก.*2026-12-26/);
console.log('PASS Bangkok midnight, explicit dates, wake, two-minute refresh and supplemental identity');
