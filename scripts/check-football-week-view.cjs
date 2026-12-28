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

// Supplementary current tables are independent observations with their own identities.
function reserveSample(country,competition,provider,url,checkedAt=fixture.checkedAt){
 const row={...fixture,country,competition};
 const standings=pair.map((s,i)=>({...s,teamId:String(400+i),name:row[i?'b':'a'],provider,
  source:url,asOf:null,checkedAt,league:competition,seasonYear:2026,season:'2026/2027',basis:'published_league_table'}));
 const previous=standings.map((s,i)=>({rank:3+i,provider:'RSSSF',source:'https://www.rsssf.org/tablesi/iraq2026.html',
  checkedAt,attribution:'Karel Stokkermans / RSSSF',league:competition,teamId:s.teamId,sourceTeamId:s.teamId,
  seasonYear:2025,season:'2025/2026',basis:'closed_same_league_verified_team'}));
 return {row,record:{binding:{...observation.binding,country,competition},standings,sourceTeamIds:standings.map(s=>s.teamId),
  previous,source:url,checkedAt}};
}
const iraq=reserveSample('Iraq','Iraq Stars League','FotMob','https://www.fotmob.com/leagues/524/overview/stars-league');
const reserveView=({row,record}=iraq,patch={},at=now)=>S.footballTeamSeasons(row,{footballReserve:{[row.id]:{...record,...patch}}},at);
const filled=reserveView(),[home,away]=iraq.record.standings,[oldHome,oldAway]=iraq.record.previous;
assert.equal(S.rowCells(filled,'football').length,25);
assert.match(S.rowCells(filled,'football').join(''),/Karel Stokkermans \/ RSSSF/);
assert.equal(filled.standings[0].rank,1);
assert.equal(filled.form.previous[1].rank,4);
assert.deepEqual(iraq.row.standings,[null,null]);
for(const patch of [{sourceTeamIds:['401','400']},{standings:[away,home]},{standings:[home,home]},
 {standings:[null,away]},{standings:[{...home,wins:9},away]},{standings:[{...home,source:'https://bad.test/'},away]},
 {checkedAt:fixture.start},{afterKickoff:true},{binding:{...iraq.record.binding,bId:'other'}},{priorOnly:true}]){
 assert.equal(reserveView(iraq,patch),iraq.row);
}
for(const patch of [{attribution:''},{source:'https://www.rsssf.org/tablesi/iraq2025.html'},
 {source:'https://www.rsssf.org.bad.test/tablesi/iraq2026.html'},{sourceTeamId:'401'},{checkedAt:fixture.start},{rank:0}]){
 const result=reserveView(iraq,{previous:[{...oldHome,...patch},oldAway]});
 assert.equal(result.form.previous[0],null);assert.equal(result.form.previous[1].rank,4);
}
const existing={...iraq.row,standings:[{rank:10,wins:8},{rank:9}],form:{previous:[{rank:20},null]}};
const preserved=reserveView({...iraq,row:existing});
assert.equal(preserved.standings,existing.standings);
assert.equal(preserved.form.previous[0].rank,20);
assert.equal(preserved.form.previous[1].rank,4);
const observed='2026-12-26T12:00:00Z',later=Date.parse(observed)+1000;
const finished=reserveSample('Iraq','Iraq Stars League','FotMob',iraq.record.source,observed);
assert.equal(reserveView(finished,{afterKickoff:true}),finished.row);
assert.equal(reserveView(finished,{},later),finished.row);
const after=reserveView(finished,{afterKickoff:true},later);
assert.equal(after.predictionEligible,false);
const afterCells=S.rowCells(after,'football');
assert.match(afterCells[7],/ข้อมูลหลังเริ่มแข่ง/);
assert.match(afterCells[9],/ข้อมูลหลังเริ่มแข่ง/);
assert.match(afterCells[23],/ไม่ใช้ข้อมูลหลังเริ่มแข่ง/);
for(const spec of [
 ['Gambia','Gambia GFA League','Gambia Football Federation','https://gambiaff.org/gff-division-one-men/'],
 ['Rwanda','Rwanda. National League','Rwanda Premier League','https://rwandapremierleague.rw/table'],
 ['Uganda','Uganda. Premier League','Uganda Premier League','https://upl.co.ug/table/2026-27-table-standings/'],
 ['Tanzania','Tanzania. Premier League','SoccerSTATS.com','https://www.soccerstats.com/en-gb/leagues/tanzania/premier-league/tanzania'],
 ['Mali','Mali. Premiere Division','FootyStats','https://footystats.org/mali/premiere-division'],
 ['Jamaica','Jamaica. National Premier League','AiScore','https://www.aiscore.com/tournament-jamaica-premier-league/w34kgmiy96h1ko9/standings']
]){
 const sample=reserveSample(...spec);
 assert.equal(reserveView(sample,{previous:[null,null]}).standings[0].provider,spec[2]);
 const fake=reserveSample(...spec.slice(0,3),spec[3].replace('https://','https://bad.example/'));
 assert.equal(reserveView(fake),fake.row);
}
const israel=reserveSample('Israel','Israel Premier League','FotMob','https://www.fotmob.com/leagues/127/overview/ligat-haal');
const movedTeam={...israel.record.previous[0],provider:'FotMob',country:'Israel',league:'Israel Leumit League',
 currentTier:1,priorTier:2,currentLeague:'Israel Premier League',basis:'closed_adjacent_league_verified_team',
 source:'https://www.fotmob.com/leagues/128/overview/leumit-league?season=2025%2F2026'};
assert.match(S.rowCells(reserveView(israel,{previous:[movedTeam,null]}),'football')[8],/ต่างดิวิชัน · Israel Leumit League/);
const gaps=S.footballRecordReport([filled,fixture,{...filled,form:{previous:[null,oldAway]}}]);
assert.match(gaps,/ขาดเฉพาะอันดับฤดูกาลก่อน <strong>1 คู่/);
assert.match(gaps,/ข้อมูลฤดูกาลปัจจุบันยังไม่ครบ <strong>1 คู่/);
console.log('PASS verified reserves, ordered teams, attributed archives, gaps and post-kickoff labels');

function wikiSample(country,competition,article,club,name){
 const season='2026–27 '+article,source='https://en.wikipedia.org/wiki/'+encodeURIComponent(season.replaceAll(' ','_'));
 const standings=pair.map((s,i)=>({...s,teamId:i?s.teamId:club,name:i?fixture.b:name,league:competition,source,season}));
 const row={...fixture,country,competition,a:name},record={...observation,standings,source,previous:[null,null],
  binding:{...observation.binding,country,competition,a:name},sourceTeamIds:standings.map(s=>s.teamId)};
 return {row,record};
}
const egypt=wikiSample('Egypt','Egypt. Premier League','Egyptian Premier League','El_Qanah_FC','El Qanah');
const egyptPrevious={...egypt.record.standings[0],seasonYear:2025,season:'2025–26 Egyptian Second Division A',
 league:'Egyptian Second Division A',asOf:null,currentLeague:egypt.row.competition,currentTier:1,priorTier:2,
 sourceTeamId:'El_Qanah_FC',country:'Egypt',scope:'Teams',rank:1,basis:'documented_wikipedia_promotion'};
const egyptView=patch=>project(egypt.row,{...egypt.record,previous:[{...egyptPrevious,...patch},null]});
assert.equal(egyptView({}).form.previous[0].rank,1);
assert.match(S.rowCells(egyptView({}),'football')[8],/ดูผลเลื่อนชั้น/);
for(const patch of [{source:observation.source},{sourceTeamId:'unknown'},{country:'other'},{rank:2},
 {scope:'Other'},{teamId:'Abou_Qir_Fertilizers_SC'},{priorTier:1},{seasonYear:2024}]){
 assert.equal(egyptView(patch).form.previous[0],null);
}
const uae=wikiSample('United Arab Emirates','UAE. Pro League','UAE Pro League','Hatta_Club','Hatta');
const fromRSSSF={...oldHome,league:'Division 1',country:uae.row.country,currentLeague:uae.row.competition,
 currentTier:1,priorTier:2,teamId:'Hatta_Club',sourceTeamId:'Hatta_Club',basis:'closed_adjacent_league_verified_team',
 source:'https://www.rsssf.org/tablesu/uae2026.html',attribution:'Hans Schöggl and Karel Stokkermans / RSSSF'};
const uaeView=(prior,patch={})=>S.footballTeamSeasons(uae.row,{
 footballTeamSeasons:{[uae.row.id]:uae.record},
 footballReserve:{[uae.row.id]:{...uae.record,priorOnly:true,previous:[prior,null],...patch}}
},now);
assert.equal(uaeView(fromRSSSF).form.previous[0].rank,3);
assert.equal(uaeView(fromRSSSF).standings,uae.record.standings);
assert.match(S.rowCells(uaeView(fromRSSSF),'football')[8],/Hans Schöggl and Karel Stokkermans/);
assert.equal(uaeView({...fromRSSSF,attribution:'Karel Stokkermans / RSSSF'}).form.previous[0],null);
assert.equal(uaeView(fromRSSSF,{sourceTeamIds:uae.record.sourceTeamIds.slice().reverse()}).form.previous[0],null);
assert.equal(uaeView(fromRSSSF,{source:'https://example.org/'}).form.previous[0],null);
for(const country of ['India','France','Spain','Saudi Arabia','Portugal']){
 const row={...fixture,country};
 const prior={...moved,country,currentTier:2,priorTier:3};
 assert.equal(project(row,{...observation,binding:{...observation.binding,country},previous:[prior,null]}).form.previous[0],prior);
}
console.log('PASS promotion evidence, independent UAE previous-only sources and additional league paths');
const lateWiki={...egypt.row,provider:'MoviOdds',supplemental:true};
const lateDoc={...egypt.record,binding:{...egypt.record.binding,provider:'MoviOdds'}};
const latePrior={...lateDoc.standings[0],basis:'closed_same_league_verified_club_article',
 source:'https://en.wikipedia.org/wiki/2025%E2%80%9326_Egyptian_Premier_League',seasonYear:2025,
 season:'2025–26 Egyptian Premier League',sourceTeamId:'El_Qanah_FC',afterKickoff:true,
 predictionEligible:false,checkedAt:observed,asOf:null};
const lateView=(patch={},at=later)=>S.footballTeamSeasons(lateWiki,{footballTeamSeasons:{[lateWiki.id]:
 {...lateDoc,previous:[{...latePrior,...patch},null]}}},at);
assert.equal(lateView().predictionEligible,false);
assert.equal(lateView().standings[0].checkedAt,fixture.checkedAt);
assert.match(S.rowCells(lateView(),'football')[8],/ข้อมูลหลังเริ่มแข่ง/);
assert.equal(lateView({},now).form.previous[0],null);
for(const patch of [{afterKickoff:false},{predictionEligible:true},{teamId:'bad'},{source:'https://bad.test'}]){
 assert.equal(lateView(patch).form.previous[0],null);
}
const iraqi={...oldHome,provider:'Wikipedia',league:'Iraqi Premier Division League',country:'Iraq',
 source:'https://en.wikipedia.org/wiki/2025%E2%80%9326_Iraqi_Premier_Division_League',basis:'closed_adjacent_league_verified_team',
 currentLeague:iraq.row.competition,currentTier:1,priorTier:2,license:pair[0].license,
 attribution:'Wikipedia contributors · extracted standings · CC BY-SA 4.0'};
assert.equal(reserveView(iraq,{previous:[iraqi,null]}).form.previous[0],iraqi);
assert.equal(reserveView(iraq,{previous:[{...iraqi,license:''},null]}).form.previous[0],null);
const jordan=reserveSample('Jordan','Jordan League','Jordan Football Association',
 'https://www.jfa.jo/ranking_tourn.php?id=1&title=%D8%A7%D9%84%D8%AA%D8%B1%D8%AA%D9%8A%D8%A8');
assert.equal(reserveView(jordan).standings[0].provider,'Jordan Football Association');
assert.equal(fromOtherLeague({priorTier:9,currentTier:8}).form.previous[0].priorTier,9);
console.log('PASS display-only closed ranks, Iraqi attribution, Jordan FA and tier 9');
const jordanian={...iraqi,league:'Jordanian First Division League',country:'Jordan',currentLeague:jordan.row.competition,
 source:'https://en.wikipedia.org/wiki/2025_Jordanian_First_Division_League'};
assert.equal(reserveView(jordan,{previous:[jordanian,null]}).form.previous[0],jordanian);
assert.equal(reserveView(jordan,{previous:[{...jordanian,source:iraqi.source},null]}).form.previous[0],null);
const alef=reserveSample('Israel','Israel Liga Alef South','FootyStats','https://footystats.org/israel/liga-alef-south');
const ifa={...movedTeam,league:'League B - South A',currentLeague:alef.row.competition,currentTier:3,priorTier:4,
 provider:'Israel Football Association',attribution:'Israel Football Association',scope:'ตารางรอบที่ 23',
 source:'https://www.football.org.il/en/Components.asmx/LeagueTable?league_id=73&season_id=27&box=20&round_id=23&componentTitle='};
assert.equal(reserveView(alef,{previous:[ifa,null]}).form.previous[0],ifa);
assert.equal(reserveView(alef,{previous:[{...ifa,source:ifa.source.slice(0,-1)},null]}).form.previous[0],null);

function womenSample(country,competition,provider,article,names,ids){
 const row={...fixture,country,competition,provider,gender:'women',a:names[0],b:names[1],supplemental:provider==='MoviOdds'};
 const side=(i,old)=>{
  const season=(old?'2025–26 ':'2026–27 ')+article;
  const source='https://en.wikipedia.org/wiki/'+encodeURIComponent(season.replaceAll(' ','_')).replaceAll("'","%27");
  return {...sampleStanding(i,old),league:competition,gender:'women',teamId:ids[i],sourceTeamId:ids[i],
   name:names[i].replace(/ \(W(?:omen)?\)$/,''),season,source,asOf:old?null:observation.asOf};
 };
 const standings=[side(0,false),side(1,false)];
 return {row,record:{...observation,binding:{...observation.binding,country,competition,provider,gender:'women',
  a:names[0],b:names[1]},standings,previous:[side(0,true),side(1,true)],source:standings[0].source,sourceTeamIds:ids}};
}
const leagueWomen=[
 womenSample('India','India Championship. Women','Betapilive',"Indian Women's League",
   ['East Bengal (Women)','Kickstart (Women)'],['East_Bengal_FC_(women)','Kickstart_FC_(women)']),
 womenSample('India','India League Women','MoviOdds',"Indian Women's League",
   ['East Bengal Club (W)','Kickstart Karnataka FC (W)'],['East_Bengal_FC_(women)','Kickstart_FC_(women)']),
 womenSample('Morocco','Morocco League Women','MoviOdds',"Moroccan Women's Championship D1",
   ['UTS Touarga (W)','FAR Rabat (W)'],['Union_Touarga_Sportif_(women)','AS_FAR_(women)']),
 womenSample('Jordan','Jordan League Women','MoviOdds',"Jordan Women's Pro League",
   ['Al Orthodoxi (W)','Al Naser (W)'],["Orthodox_Club_(women's_football)",'Al-Nasser_SC_(women)'])
];
const jordanWomen=leagueWomen[3].record;
jordanWomen.standings[1].name='Al-Nasser';
jordanWomen.previous[1]={...jordanWomen.standings[1],basis:'documented_wikipedia_promotion',
 country:'Jordan',league:"Jordan Women's First Division League",season:"2025 Jordan Women's First Division League",
 currentLeague:'Jordan League Women',currentTier:1,priorTier:2,scope:'Teams',seasonYear:2025,rank:1,asOf:null};
for(const {row,record} of leagueWomen){
 const rendered=project(row,record);
 assert.equal(S.footballRecordCoverage([rendered]).flat().join(''),'1111111111');
 assert.equal(S.rowCells(rendered,'football').length,25);
 assert.match(S.rowCells(rendered,'football')[7],/%27/);
 const change={...record,binding:{...record.binding,gender:'men'}};
 const men={...row,gender:'men'};
 assert.equal(project(men,change),men);
 assert.equal(project(row,{...record,standings:record.standings.map(t=>({...t,gender:'men'}))}),row);
 const wrong={...record.standings[0],teamId:'Other'};
 assert.equal(project(row,{...record,standings:[wrong,record.standings[1]],sourceTeamIds:['Other',record.sourceTeamIds[1]]}),row);
}
for(const patch of [{rank:2},{name:'Another'},{source:observation.source},{seasonYear:2024}]){
 const altered={...jordanWomen,previous:[jordanWomen.previous[0],{...jordanWomen.previous[1],...patch}]};
 assert.equal(project(leagueWomen[3].row,altered).form.previous[1],null);
}
console.log('PASS women’s club identity, four source rows, 40 verified fields and Jordanian promotion');
{
 const postponed=reserveSample('Libya','Libya. Premier League','AiScore',
   'https://www.aiscore.com/tournament-libyan-premier-league/0ndkz6izrltgq3z/standings');
 Object.assign(postponed.row,{status:'postponed',provider:'Betapilive'});
 Object.assign(postponed.record.binding,{provider:'Betapilive'});
 Object.assign(postponed.record,{postponed:true,predictionEligible:false});
 for(const t of postponed.record.standings)t.scope='อันดับรวม 28 ทีมตาม AiScore';
 for(const t of postponed.record.previous)Object.assign(t,{source:'https://www.rsssf.org/tablesl/lib2026.html',scope:'รอบสุดท้าย กลุ่ม 1'});
 const shown=reserveView(postponed);
 assert.equal(shown.predictionEligible,false);
 assert.equal(shown.status,'postponed');
 assert.match(S.rowCells(shown,'football').join(' '),/เลื่อนแข่ง · สถิติฤดูกาล/);
 assert.equal(shown.form.previous[1].rank,4);
 assert.ok(!reserveView(postponed,{predictionEligible:true}).standings?.some(Boolean));
 postponed.row.status='scheduled';
 assert.ok(!reserveView(postponed).standings?.some(Boolean));
}

// Independent team sources may cover only one team, division or edition.
{
 const facts=(s,i)=>({...s,fixtureTeam:fixture[i?'b':'a'],name:fixture[i?'b':'a'],attribution:'Wikipedia',
  basis:'verified_team_context',postponed:false,afterKickoff:false,predictionEligible:false});
 const standings=pair.map(facts),previous=observation.previous.map(facts);
 const entry={binding:observation.binding,standings,previous,postponed:false,predictionEligible:false};
 const show=(patch={},row=fixture)=>S.footballTeamSeasons(row,{footballContext:{[fixture.id]:{...entry,...patch}}},now);
 const full=show(),cells=S.rowCells(full,'football');
 assert.equal(cells.length,25);
 assert.equal(full.predictionEligible,false);
 assert.equal(S.footballRecordCoverage([full]).flat().join(''),'1111111111');
 assert.match(cells.join(''),/สถิติอ้างอิงเท่านั้น/);
 assert.match(cells.join(''),/England\. National League North/);
 assert.equal(show({},withStats),withStats);
 const partial=show({standings:[null,standings[1]],previous:[previous[0],null]});
 assert.equal(S.footballRecordCoverage([partial]).flat().join(''),'0100010111');
 assert.equal(S.rowCells(partial,'football').length,25);
 for(const change of [{binding:{...entry.binding,b:'X'}},{postponed:true},{predictionEligible:true}]){
  assert.equal(show(change),fixture);
 }
 for(const fault of [{afterKickoff:true},{fixtureTeam:fixture.b},{wins:7},{seasonYear:2025},
   {source:'https://en.wikipedia.org.example.org/wiki/Test'},{recordSource:'javascript:alert(1)'},
   {source:'https://bogus.com/'},{checkedAt:fixture.start},{license:''},{predictionEligible:true}]){
  const invalid=show({standings:[{...standings[0],...fault},null],previous:[null,null]});
  assert.equal(invalid,fixture);
 }
 assert.equal(show({standings:standings.slice().reverse(),previous:[null,null]}),fixture);
 assert.equal(show({standings:[standings[0],standings[0]],previous:[null,null]}),fixture);
}
console.log('PASS independent standings, one-sided recovery, prediction exclusions and primary precedence');
