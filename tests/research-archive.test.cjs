// Exercise the same archive and period code that runs in sports-research.html.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync('dist/sports-research.html','utf8');
const lines=html.split('\n');
function definition(name){
 const i=lines.findIndex(line=>line.startsWith('function '+name+'(')||line.startsWith('async function '+name+'(')||line.startsWith('const '+name+'='));
 assert.ok(i>=0,'missing definition '+name);
 if(!lines[i].endsWith('{'))return lines[i];
 const j=lines.indexOf('}',i);
 assert.ok(j>i,'unclosed definition '+name);
 return lines.slice(i,j+1).join('\n');
}
const names=['$','validDate','scope','genderGroup','researchTeamClock','autoImportSports','validResultClock','teamRow',
 'footballVerifiedPeriods','volleyballVerifiedSets','basketballVerifiedPeriods','badmintonVerifiedGames',
 'rxOddsTime','dailyFinal','dailyAliasConflict','footballDataPeriods','newerDailyResults','researchArchiveLimit','clean','collectAutoImport',
 'summarizeAutoCoverage','verifiedResearchPeriods','periodDiscipline','mr57Identity','mr57Compare',
 'rc47RowFields','compareRecoverySnapshots','decideSafeRefresh'];
const api=vm.runInNewContext(names.map(definition).join('\n')+'\n({collectAutoImport,dailyFinal,dailyAliasConflict,footballDataPeriods,summarizeAutoCoverage,decideSafeRefresh,periodDiscipline,verifiedResearchPeriods})');
const date='2023-02-01',sport='football',checkedAt=date+'T13:00:00Z';
const pending={id:'01',date,start:date+'T03:00:00Z',provider:'sample',competition:'League',country:'TH',
 a:'AAA',b:'BBB',aId:'11',bId:'12',gender:'men',status:'scheduled',checkedAt:date+'T02:00:00Z',aKey:'key-11',bKey:'key-12'};
const final={...pending,status:'completed',score:[1,0],winner:1,periodScores:[[0,1],[0,0]],checkedAt};
delete final.aKey;delete final.bKey;
const stored={...pending,...final};
const readFixture=(matches,board=[final],override={})=>async path=>{
 if(path==='sports-detail/football/history.json.gz')return {sport,generatedAt:pending.checkedAt,matches};
 if(path==='sports-daily/index.json')return {sports:{football:{dates:{[date]:{matches:board.length,checkedAt}}}}};
 if(path==='sports-daily/football/'+date+'.json.gz')return {sport,date,matches:board,...override};
 throw Error('Unexpected read '+path);
};
const collect=(read,active=()=>true)=>api.collectAutoImport(sport,date,date,read,active,undefined,undefined,true);
test('newer final reuses canonical keys without mutating archive, counts one match, and protects against regression', async()=>{
 const v=await collect(readFixture([pending]));
 assert.equal(v.rows.length,1);
 assert.equal(v.dailyRecovery.accepted,1);
 assert.equal(v.rows[0].aKey,pending.aKey);
 assert.equal(v.rows[0].dailyCheckedAt,checkedAt);
 assert.equal(v.rows[0].footballPeriods.length,2);
 assert.equal(pending.status,'scheduled');
 const coverage=api.summarizeAutoCoverage(v,'2023-02-02');
 assert.equal(coverage.daily[0].sourceRows,1);
 assert.equal(coverage.daily[0].dailyRecovered,1);
 assert.equal(coverage.observedClosedDays,1);
 const bad=await collect(readFixture([pending],[final],{sport:'volleyball'}));
 assert.equal(bad.dailyRecovery.failed[0],date);
 assert.equal(bad.rows.length,0);
 assert.equal(api.decideSafeRefresh(v,bad,'2023-02-02').action,'REVIEW_REQUIRED');
 const unchanged=await collect(readFixture([stored]));
 assert.equal(api.decideSafeRefresh(v,unchanged,'2023-02-02').action,'UNCHANGED_ACCEPTED');
});
test('wrong identities, ambiguous matches, conflicts and older observations cannot resolve a fixture',async()=>{
 for(const patch of [{provider:'Other'},{id:'02'},{aId:null},{aId:'12',bId:'11'},{gender:'women'},
  {date:'2023-02-02'},{start:date+'T04:00:00Z'},{competition:'Other'},{periodScoreConflict:true},
  {sourceConflicts:['A']},{checkedAt:pending.checkedAt},{checkedAt:'2999-01-01T00:00:00Z'},{winner:2}]){
   assert.equal(api.dailyFinal(pending,{...final,...patch},sport),null,JSON.stringify(patch));
 }
 for(const status of ['completed','cancelled','postponed','unconfirmed']){
  assert.equal(api.dailyFinal({...pending,status},final,sport),null);
 }
 const mismatch=await collect(readFixture([pending],[final],{matches:[final,null]}));
 assert.equal(mismatch.dailyRecovery.failed[0],date);
 assert.equal(mismatch.rows.length,0);
 const dup=await collect(readFixture([pending],[final,final]));
 assert.equal(dup.rows.length,0);
 assert.equal(dup.rejected,1);
 const stale=await collect(readFixture([stored],[{...final,score:[0,3],winner:2}]));
 assert.equal(stale.rows[0].winner,1);
});
test('failed daily supplement leaves verified rows intact, cancellation prevents partial application',async()=>{
 const withMissing=[stored,{...pending,id:'other'}];
 const read=readFixture(withMissing);
 const v=await collect(path=>path.startsWith('sports-detail/')?read(path):Promise.reject(Error('HTTP 503')));
 assert.equal(v.rows.length,1);assert.equal(v.rejected,1);assert.equal(v.dailyRecovery.failed[0],'index');
 let current=true;
 await assert.rejects(collect(async path=>{
  if(path.includes('/football/'+date))current=false;
  return read(path);
 },()=>current),/CANCELLED/);
});
test('row limit applies to selected rows, manual history preserves long ranges without enabling automation',async()=>{
 const v=await collect(readFixture([...Array(100001).fill({date:'2021-01-01'}),stored]));
 assert.equal(v.rows.length,1);assert.equal(v.sourceRows,1);
 await assert.rejects(collect(readFixture(Array(100001).fill(stored))),/IMPORT_ROW_LIMIT/);
 const args=[sport,'2021-01-01',date,readFixture([stored])];
 await assert.rejects(api.collectAutoImport(...args),/AUTO_IMPORT_MAX_365_DAYS/);
 const long=await api.collectAutoImport(...args,undefined,undefined,undefined,false,{manual:true});
 assert.equal(long.dayAudit,null);assert.equal(long.rows.length,1);
});
test('period studies require sport-specific evidence, separate basketball formats and reject conflicting totals',async()=>{
 for(const [kind,score,periodScores,n] of [
  ['football',[1,0],[[1,0],[0,0]],2],
  ['basketball',[68,61],[[21,19,14,14],[10,13,19,19]],4],
  ['basketball',[68,61],[[32,36],[28,33]],2],
  ['volleyball',[3,0],[[25,25,25],[20,19,21]],3],
  ['badminton',[2,0],[[21,21],[11,15]],2]
 ]){
  const read=async()=>({sport:kind,matches:[{...stored,discipline:'singles',score,periodScores}]});
  const {rows:[row]}=await api.collectAutoImport(kind,date,date,read);
  assert.equal(api.verifiedResearchPeriods(kind,row).length,n);
  if(kind==='basketball')assert.match(api.periodDiscipline(row),n===2?/two_segments/:/four_plus/);
 }
 const v=await collect(readFixture([{...stored,periodScores:[[2,1],[0,0]]}]));
 assert.equal(api.verifiedResearchPeriods(sport,v.rows[0]),null);
});
test('disagreeing confirmed aliases block recovery, reversed aliases align scores only',async()=>{
 const m={...pending,aliasIds:['01','02']},alias={...final,id:'02',score:[0,1],winner:2};
 const v=await collect(readFixture([m],[final,alias]));
 assert.equal(v.rows.length,0);
 const byId=new Map([['02',alias]]);
 assert.equal(api.dailyAliasConflict(m,api.dailyFinal(m,final,sport),byId,new Set(['02'])),false);
});
test('Football-Data.org periods stay independent and require timestamp, identity and final-score checks',()=>{
 const item={sourceMatchId:9,date,checkedAt,start:pending.start,competition:'League',a:'AAA',b:'BBB',
  source:'https://www.football-data.org/',status:'FINISHED',score:[2,1],
  regulationHalves:{basis:'Football-Data.org explicit halfTime and REGULAR fullTime',firstHalf:[1,0],secondHalf:[1,1],final:[2,1],checkedAt}};
 const doc={provider:'Football-Data.org',enabled:true,checkedAt,dateFrom:date,dateTo:date,matches:[item]};
 const read=matches=>api.footballDataPeriods({...doc,matches},date,date,Date.parse(checkedAt));
 const rows=read([item]);
 assert.equal(rows.length,1);
 assert.equal(rows[0].provider,doc.provider);
 assert.equal(rows[0].footballPeriods[1].b,1);
 assert.equal(read([item,item]).length,0);
 for(const patch of [{status:'CANCELLED'},{score:[2,0]},{checkedAt:'2023-01-31T23:01:00Z'},{sourceMatchId:null},{start:'2023-01-31T08:00:00Z'},{regulationHalves:{...item.regulationHalves,secondHalf:[0,1]}}]){
  assert.equal(read([{...item,...patch}]).length,0,JSON.stringify(patch));
 }
});

test('an archive final cannot predate play or arrive from the future',async()=>{
 for(const checkedAt of [pending.checkedAt,'2999-01-01T00:00:00Z','2023-02-01T11:00:00']){
  const v=await collect(readFixture([{...stored,checkedAt}]));
  assert.equal(v.rows.length,0);
  assert.equal(v.rejected,1);
 }
});
