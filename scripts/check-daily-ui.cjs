const fs=require('fs'),vm=require('vm'),assert=require('assert');
const elements={'section-select':{value:'history'},'daily-range':{textContent:''}};
const mainTournamentTable=html=>{const start=html.indexOf('<table data-level-tournament-table');assert(start>=0);return html.slice(start,html.indexOf('</table>',start)+8)};
const source=fs.readFileSync(require('path').join(__dirname,'../dist/daily.js'),'utf8').replace("window.addEventListener('rallybook:view'", "window.dailyTest={verifiedTimeChange,preMatchProfileRank,dailyRankReview,dailyRankReviewHTML,upcomingEntryHTML,tennisPricePairs,priorMeetings,tennisHorizon,bindDailyProfiles,enrichEntryRanks,entryCalendar,dailySupplementRows,officialSupplementRank,dailySourceHealthModel,dailySourceHealthHTML,tennisGroupCoverageComparison,tennisGroupCoverageHTML,tennisGroupCoverageControl,providerHistoryDay,providerHistoryLoad,providerHistoryHTML,providerEvidenceModel,providerEvidenceHTML,providerEvidenceFields,levelTournamentPriorYearEnd,levelTournamentYearComparison,levelTournamentYearComparisonHTML,levelTournamentHistoryExportSheets,levelTournamentCourtHistoryDay,levelTournamentHistorySurfaceKey,levelTournamentLevelHistoryDay,levelTournamentCountryHistoryDay,levelTournamentGapDashboard,levelTournamentGapDashboardHTML,levelTournamentPrizeBands,levelTournamentPrizeBandsHTML,levelTournamentQualityRows,levelTournamentQualityHTML,levelTournamentHistoryPeriods,levelTournamentHistoryChart,levelTournamentHistoryEdition,levelTournamentHistoryDates,levelTournamentHistoryDay,levelTournamentHistoryHTML,levelTournamentSurfaceStats,levelTournamentSurfaceStatsHTML,levelTournamentCountryStats,levelTournamentCountryStatsHTML,levelTournamentDashboard,levelTournamentDashboardHTML,levelTournamentCoverage,levelTournamentExportSheets,levelTournamentSelection,levelTournamentDetails,levelTournamentDetailsHTML,renderLevelSummary,verifiedStatus,linkPlayer,age,rank,filterRows,levelMatches,dailyLevel,dailyLevelSummary,tennisLevelGroups,levelLabel,tournamentGroups,tournamentListHTML,tournamentSearch,tournamentTotals,tournamentSelection,unpack,refreshDailyAssets,bindTennisWinnerPrices,supplementalTennisRow,supplementalTennisCells,liveDailyFieldCoverage,liveDailyFieldCoverageHTML,enrichSupplementRows,liveTennisDailySummary,table,dailyPrizeCourtCoverage,dailyPrizeCourtCoverageHTML,dailyCareerHigh,buildCareerHighWtaIndex,dailyCareerHighCoverage,dailyCareerHighCoverageHTML,ensure,ensureUpcoming,ensureCalendar,fetchDailyInputs,progressivelyLoadDaily,needsDailySummary,sortDaily,dailyAutoRefreshDue,dailySupplementSignature,careerHighPatchPlan,dailyFetchPriority,refreshCareerHigh};window.addEventListener('rallybook:view'");
const context={window:{addEventListener(){}},document:{hidden:false,getElementById:id=>elements[id]},location:{search:''},URLSearchParams,Intl,Date,Response,Blob,TextDecoder,Uint8Array,DecompressionStream,setInterval(){},RallybookPlayerLinks:{resolve:(g,y,id)=>id===42?{id}:null},fetch:async()=>{throw Error('offline')}};
vm.createContext(context);vm.runInContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),context);vm.runInContext(source,context);
const api=context.window.dailyTest;
const label=context.window.RallybookDaily.freshnessLabel;
const freshNow=Date.parse('2026-12-14T08:00:00Z');
const sourceIndex={dates:{'2026-12-14':{}},verifiedThrough:'2026-12-14',lastSuccessAt:'2026-12-14T14:00:00+07:00',updatedAt:'2026-12-14T15:00:00+07:00'};
assert(!label(sourceIndex,freshNow).includes('⚠'));
assert(label(sourceIndex,freshNow+1).includes('เกินรอบอัปเดต 60 นาที'));
assert(label({...sourceIndex,lastSuccessAt:'2026-12-14T15:01:00+07:00'},freshNow).includes('ยังไม่มีเวลาสำเร็จ'));
assert(label({...sourceIndex,lastSuccessAt:undefined},freshNow).includes('ยังไม่มีเวลาสำเร็จ'));
assert(label({...sourceIndex,lastSuccessAt:'2026-12-14T14:30:00'},freshNow).includes('ยังไม่มีเวลาสำเร็จ'));
assert(label({...sourceIndex,verifiedThrough:'2026-12-13'},freshNow).includes('ยังไม่ยืนยันข้อมูลของวันนี้'));
assert(label({...sourceIndex,verifiedThrough:'2026-12-15'},freshNow).includes('ยังไม่ยืนยันข้อมูลของวันนี้'));
assert(label({...sourceIndex,verifiedThrough:undefined,asOf:'2026-12-14'},freshNow).includes('ยังไม่ยืนยันข้อมูลของวันนี้'));
assert(label(sourceIndex,freshNow).includes('อายุข้อมูล 60 นาที'));
console.log('PASS: daily source freshness 60-minute boundary, Bangkok date, future and missing timestamps, no local enrichment fallback');

const highUrl='https://www.tennisexplorer.com/player/test-high/';
const highPlayer={url:highUrl,name:'Test Player',gender:'women',birthDate:'1998-01-02'};
const highData={players:{'women:123':{provider:'WTA',source:'https://www.wtatennis.com/players/123/test-player/stats',explorerUrl:highUrl,name:'Player Test',birthDate:'1998-01-02',records:{singles:{rank:12,date:'2025-01-01'}}}},explorerPlayers:{[highUrl]:{provider:'TennisExplorer',source:highUrl,tour:'women',name:'Test Player',birthDate:'1998-01-02',records:{doubles:{rank:45}}}},archiveBestPlayers:{[highUrl]:{source:highUrl,tour:'women',name:'Test Player',records:{doubles:{rank:45,date:'2025-02-01'}}}}};
const highIndex=api.buildCareerHighWtaIndex(highData);
assert.equal(api.dailyCareerHigh(highPlayer,'singles',highData,highIndex).rank,12);
assert.equal(api.dailyCareerHigh(highPlayer,'doubles',highData,highIndex).rank,45);
assert.equal(api.dailyCareerHigh(highPlayer,'doubles',highData,highIndex).dateObserved,true);
assert.equal(api.dailyCareerHigh({...highPlayer,name:'Wrong Player'},'singles',highData,highIndex),null);
assert.equal(api.dailyCareerHigh({...highPlayer,gender:'men'},'singles',highData,highIndex),null);
const archiveOnly={archiveBestPlayers:highData.archiveBestPlayers};
assert.equal(api.dailyCareerHigh(highPlayer,'doubles',archiveOnly,{}).confirmed,false);
const atpOnly={atpPlayers:{[highUrl]:{source:highUrl,provider:'ATP',tour:'men',name:'Test Player',birthDate:'1998-01-02',records:{singles:{rank:3,date:'2025-01-01'}}}}};
assert.equal(api.dailyCareerHigh({...highPlayer,gender:'men'},'singles',atpOnly,{}).rank,3);
assert.equal(api.dailyCareerHigh(highPlayer,'singles',{...highData,players:{}},{}),null);
const shared=context.window.RallybookCareerHigh;
for(const kind of ['singles','doubles']){
 const daily=api.dailyCareerHigh(highPlayer,kind,highData,highIndex);
 const profile=shared.resolve({...highPlayer,url:undefined,explorerUrl:highUrl},kind,highData);
 assert.deepStrictEqual(daily,profile);
}
assert.equal(shared.resolve(highPlayer,'unknown',highData),null);
assert.equal(shared.resolve({...highPlayer,birthDate:'1999-01-02'},'singles',highData),null);
// Real-world pattern: the fixture has an abbreviated name, profile has full name.
const cengizUrl='https://www.tennisexplorer.com/player/cengiz/';
const cengiz={name:'Cengiz B.',url:cengizUrl,gender:'women',birthDate:'1999-10-18'};
const cengizData={archiveBestPlayers:{[cengizUrl]:{name:'Berfu Cengiz',tour:'women',source:cengizUrl,records:{singles:{rank:190,date:'2024-12-23'},doubles:{rank:404,date:'2026-06-15'}}}}};
const cengizProfile=shared.resolve({...cengiz,name:'Berfu Cengiz'},'singles',cengizData);
assert.deepStrictEqual(api.dailyCareerHigh(cengiz,'singles',cengizData,{}),cengizProfile);
assert.equal(cengizProfile.rank,190);
assert.equal(cengizProfile.confirmed,false);
assert.equal(api.dailyCareerHigh(cengiz,'doubles',cengizData,{}).rank,404);
for(const wrong of [{name:'Cengiz X.'},{name:'Other B.'},{gender:'men'},{url:highUrl}]){
 assert.equal(api.dailyCareerHigh({...cengiz,...wrong},'singles',cengizData,{}),null);
}
const aliasConflict={...cengizData,explorerPlayers:{[cengizUrl]:{name:'Banu Cengiz',tour:'women',provider:'TennisExplorer',source:cengizUrl,records:{singles:{rank:10}}}}};
assert.equal(api.dailyCareerHigh(cengiz,'singles',aliasConflict,{}),null);
const aliasDOB={archiveBestPlayers:{[cengizUrl]:{...cengizData.archiveBestPlayers[cengizUrl],birthDate:'2000-01-01'}}};
assert.equal(api.dailyCareerHigh(cengiz,'singles',aliasDOB,{}),null);
const aliasCoverage=api.dailyCareerHighCoverage([{a:cengiz,b:cengiz,discipline:'singles',event:{gender:'women'}}],cengizData,{});
assert.equal(aliasCoverage.total.archiveOnly,2);
assert.equal(aliasCoverage.total.bothSidesAvailable,1);
// Compound surnames, omitted middle names, apostrophe and year suffix.
for(const [short,full,dob] of [
 ['Machado M.','Miguel Angel Machado','2006-06-10'],
 ['Goncalves Ceolin J.','Joao Vitor Goncalves Ceolin','1999-05-03'],
 ['Igor Ribeiro Marcondes','Marcondes Igor','1997-06-16'],
 ['Mateus Alves','Alves Mateus (2001)','2001-01-23'],
 ['Stefano Dagostino',"D'Agostino Stefano",'2003-11-03'],
 ['Yannick Alexandrescou','Alexandrescou Yannick Theodor','2008-01-10']
]){
 const url='https://www.tennisexplorer.com/player/alias-test/';
 const player={name:short,url,gender:'men',birthDate:dob};
 const doc={archiveBestPlayers:{[url]:{name:full,tour:'men',source:url,records:{singles:{rank:300},doubles:{rank:700}}}}};
 assert.equal(api.dailyCareerHigh(player,'singles',doc,{}).rank,300);
 assert.equal(api.dailyCareerHigh(player,'doubles',doc,{}).rank,700);
 assert.equal(api.dailyCareerHigh({...player,gender:'women'},'singles',doc,{}),null);
 assert.equal(api.dailyCareerHigh({...player,url:highUrl},'singles',doc,{}),null);
 assert.equal(api.dailyCareerHigh({...player,name:'Unrelated Person'},'singles',doc,{}),null);
 if(full.includes('(2001)'))assert.equal(api.dailyCareerHigh({...player,birthDate:'2002-01-23'},'singles',doc,{}),null);
}
console.log('TENNIS_DAILY_CAREER_HIGH_REGRESSION passed');
const covRows=[{a:highPlayer,b:{name:'Unknown',url:'https://www.tennisexplorer.com/player/unknown/'},discipline:'singles',event:{level:'WTA 125',gender:'women'}},{a:{members:[highPlayer,highPlayer]},b:{members:[{name:'Unlinked'}]},discipline:'doubles',event:{level:'ITF W15',gender:'women'}},{a:{name:'A'},b:{name:'B'},supplemental:true,event:{level:'Unknown'}}];
const cov=api.dailyCareerHighCoverage(covRows,highData,highIndex);
assert.equal(cov.total.matches,3);assert.equal(cov.total.slots,8);assert.equal(cov.total.confirmed,3);assert.equal(cov.total.missing,1);assert.equal(cov.total.unlinked,4);assert.equal(cov.total.bothSidesConfirmed,0);assert.equal(cov.total.confirmedPct,37.5);
assert.equal(cov.byDiscipline.find(r=>r.label==='doubles').slots,4);
const archiveCoverage=api.dailyCareerHighCoverage([covRows[1]],archiveOnly,{});
assert.equal(archiveCoverage.total.archiveOnly,2);assert.equal(archiveCoverage.total.confirmed,0);assert.equal(archiveCoverage.total.availablePct,50);
assert.equal(api.dailyCareerHighCoverage([],highData,highIndex).total.confirmedPct,null);
assert(api.dailyCareerHighCoverageHTML(cov).includes('37.50%'));assert(api.dailyCareerHighCoverageHTML(cov).includes('ITF W15'));assert(api.dailyCareerHighCoverageHTML(cov).includes('ดีที่สุดในคลังเท่านั้น'));
console.log('TENNIS_DAILY_CAREER_HIGH_COVERAGE_REGRESSION passed');

const conflictingHigh={...highData,archiveBestPlayers:{[highUrl]:{...highData.archiveBestPlayers[highUrl],records:{singles:{rank:8,date:'2025-02-01'},doubles:{rank:45,date:'2025-02-01'}}}}};
const conflictHigh=shared.resolve(highPlayer,'singles',conflictingHigh);
assert.equal(conflictHigh.rank,12);assert.equal(conflictHigh.archiveRank,8);assert.equal(conflictHigh.comparison,'archive_better');assert.equal(conflictHigh.needsReview,true);
const conflictCoverage=api.dailyCareerHighCoverage([covRows[0]],conflictingHigh,api.buildCareerHighWtaIndex(conflictingHigh));
assert.equal(conflictCoverage.total.review,1);assert.equal(conflictCoverage.total.confirmed,0);assert.equal(conflictCoverage.total.availablePct,50);
assert(api.dailyCareerHighCoverageHTML(conflictCoverage).includes('รอตรวจข้อขัดแย้ง'));
assert.equal(shared.resolve(highPlayer,'doubles',conflictingHigh).comparison,'matches');
assert.equal(shared.resolve(highPlayer,'doubles',archiveOnly).comparison,'archive_only');
const disagreeHigh={...highData,explorerPlayers:{[highUrl]:{...highData.explorerPlayers[highUrl],records:{singles:{rank:15}}}}};
assert.equal(shared.resolve(highPlayer,'singles',disagreeHigh).sourceDisagreement,true);
assert.equal(shared.resolve(highPlayer,'singles',disagreeHigh).needsReview,true);
console.log('PASS V23 Career High evidence review, retained source rank and conservative daily coverage');



const ago=n=>new Date(Date.now()-n*60000).toISOString();const start=new Date(Date.now()-120*60000+7*3600000).toISOString();assert.equal(api.verifiedStatus('scheduled',start.slice(0,10),start.slice(11,16),ago(180)),'unconfirmed');assert.equal(api.verifiedStatus('scheduled',start.slice(0,10),start.slice(11,16),ago(1)),'scheduled');assert.equal(api.verifiedStatus('completed',start.slice(0,10),start.slice(11,16),ago(180)),'completed');
const player={id:42,name:'Known Player',gender:'women',url:'https://www.tennisexplorer.com/player/known/'};
assert(api.linkPlayer(player,'2025-04-01').includes('year=2025'));
assert(api.linkPlayer(player,'2026-04-01').includes('year=2026'));
assert(!api.linkPlayer({...player,url:'https://example.test/player'},'2025-04-01').includes('href='));
assert(api.linkPlayer(player,'2024-04-01').includes('/player.html?source='));
const team={members:[{name:'One',birthDate:'2000-01-01',doublesRank:37,doublesRankDate:'2026-11-09'},{name:'Two',birthDate:'1991-03-18',doublesRank:28,doublesRankDate:'2026-11-09'}]};assert(api.age(team,'2025-04-01').includes('25 ปี'));assert(!api.rank(team,'2025-04-01').includes('#28'));assert(api.rank(team,'2026-11-09').includes('#28</strong> คู่'));
assert.equal(api.filterRows([{event:{title:'Brisbane',url:'https://example.test/event',level:'ATP Challenger 75'}}]).length,1);assert(api.levelMatches('ATP Challenger 75','ATP Challenger'));assert(api.levelMatches('WTA 125','Challenger'));context.window.rallyBirthdays={women:{42:'2000-01-01'}};assert.equal(context.window.RallybookDaily.opponentBio('women',2025,42,'2025-04-01',null,'FR').age,25);assert.equal(context.window.RallybookDaily.opponentBio('women',2025,99,'2025-04-01',null,null).age,null);
const tuple=['te-1','12:00','event','a','b','completed',1,'6-1 6-2',[2,3]];
const archive={events:{event:{title:'Historical event',gender:'women'}},players:{a:{name:'Archive A'},b:{name:'Archive B'}}};
assert.equal(api.unpack(tuple,'2025-04-01',archive).a.name,'Archive A');
assert.equal(api.unpack(tuple,'2025-04-01',archive).event.title,'Historical event');
elements['section-select'].value='daily';
(async()=>{await api.refreshDailyAssets();assert(elements['daily-range'].textContent.includes('ตรวจอัปเดตไม่สำเร็จ'));await api.refreshDailyAssets();console.log('Historical links, unknown-player fallback, archive isolation, and failed refresh recovery passed')})().catch(e=>{console.error(e);process.exitCode=1});

const mo=api.supplementalTennisRow({id:'mo-tennis-test-abc',time:'12:00',start:'2026-11-27T05:00:00Z',competition:'Example ITF',a:'Player <A>',b:'Player B',status:'unconfirmed',prices:[1.9,2.1],checkedAt:'2026-11-27T01:00:00Z'},'2026-11-27');
const mc=api.supplementalTennisCells(mo);assert.equal((mc.match(/<td(?: | >|>)/g)||[]).length,14);assert(mc.includes('MoviOdds')&&mc.includes('odds-history.html')&&mc.includes('&lt;A&gt;'));assert(!mc.includes('tennisexplorer.com')&&!mc.includes('match.html?'));assert.equal(mo.winner,null);
const ltaStamp='2026-12-17T08:00:00Z',ltaRow={id:'lta-tennis-7',time:'15:10',start:'2026-12-17T08:10:00Z',competition:'Example ITF',a:'Player C',b:'Player D',prices:[1.9,2.1],checkedAt:ltaStamp};
for(const status of ['live','completed','cancelled','postponed','walkover','retired']){
 const row=api.supplementalTennisRow({...ltaRow,status},'2026-12-17','LiveTennisAPI');
 assert.equal(row.status,status);assert.deepEqual(Array.from(row.prices),[null,null]);
 const html=api.supplementalTennisCells(row);
 assert(html.includes('LiveTennisAPI')&&!html.includes('MoviOdds')&&html.includes('ไม่มีผลยืนยัน')&&html.includes('ยังไม่มีราคายืนยัน'));
 assert(html.includes('data-fixture-status="'+status+'"'));
 const summary=api.liveTennisDailySummary([row],Date.parse(ltaStamp)+3600001);
 assert(summary.includes('หน้าแรก')&&summary.includes('เวลาไทย')&&summary.includes('เกิน 1 ชม.'));
}

{
 const saved=api.supplementalTennisRow({...ltaRow,status:'unconfirmed',retained:true,checkedAt:'2026-12-17T07:10:00Z'},'2026-12-17','LiveTennisAPI');
 const next=api.supplementalTennisRow({...ltaRow,id:'lta-tennis-8',matchEndpoint:'live',competition:'UTR',gender:''},'2026-12-17','LiveTennisAPI');
 assert.equal(next.discipline,'');assert.equal(next.event.gender,'');assert.equal(next.a.providerRank,null);
 const summary=api.liveTennisDailySummary([saved,next],Date.parse(ltaStamp));
 assert(api.supplementalTennisCells(saved).includes('ยังไม่ยืนยันรอบนี้'));
 assert(summary.includes(ltaStamp)&&summary.includes('ข้อมูลเดิม 1 คู่')&&summary.includes('/matches 1 คู่'));
}
const verifiedLive={...ltaRow,status:'live',liveSnapshot:{at:'2026-12-17T07:59:10Z',observedAt:'2026-12-17T08:00:10Z',sets:[1,0],games:[[6,3],[4,4]]}};
const verifiedLiveRow=api.supplementalTennisRow(verifiedLive,'2026-12-17','LiveTennisAPI');
assert(api.supplementalTennisCells(verifiedLiveRow).includes('6–4 3–4'));
assert(api.supplementalTennisCells(verifiedLiveRow).includes('ไม่ใช่ผลสุดท้าย'));
assert.equal(verifiedLiveRow.winner,null);
assert(!api.supplementalTennisRow({...verifiedLive,status:'cancelled'},'2026-12-17','LiveTennisAPI').liveSnapshot);
assert(!api.supplementalTennisRow({...verifiedLive,liveSnapshot:{...verifiedLive.liveSnapshot,at:'2026-12-17T07:50:00Z'}},'2026-12-17','LiveTennisAPI').liveSnapshot);
assert.notEqual(api.dailySupplementSignature([verifiedLiveRow]),api.dailySupplementSignature([{...verifiedLiveRow,liveSnapshot:null}]));
const finalInput={...ltaRow,start:'2026-12-17T07:00:00Z',status:'completed',finalResult:{winnerSide:1,observedAt:'2026-12-17T08:00:10Z',version:1,sets:[2,0],games:[[6,7],[4,5]]}};
const finalRow=api.supplementalTennisRow(finalInput,'2026-12-17','LiveTennisAPI');
const finalHtml=api.supplementalTennisCells(finalRow);
assert(finalHtml.includes('ผู้ชนะ: Player C')&&finalHtml.includes('6–4 7–5')&&finalHtml.includes('ผลจบจาก LiveTennisAPI'));
assert(!api.supplementalTennisRow({...finalInput,status:'cancelled'},'2026-12-17','LiveTennisAPI').finalResult);
assert(!api.supplementalTennisRow({...finalInput,finalResult:{...finalInput.finalResult,winnerSide:2}},'2026-12-17','LiveTennisAPI').finalResult);
const qdraw=api.supplementalTennisRow({...ltaRow,isQualifying:true,roundLabel:'Qualifying: final round',roundCode:'F'},'2026-12-17','LiveTennisAPI');
assert.equal(qdraw.round,'Qualifying: final round');
assert(api.supplementalTennisCells(qdraw).includes('data-export-round="Qualifying: final round"'));
assert.equal(api.supplementalTennisRow({...ltaRow,roundCode:'F'},'2026-12-17','LiveTennisAPI').round,'');
assert.equal(api.supplementalTennisRow({...ltaRow,isQualifying:false,roundCode:'SF'},'2026-12-17','LiveTennisAPI').round,'รอบรองชนะเลิศ');
const twoPages=api.supplementalTennisRow(ltaRow,'2026-12-17','LiveTennisAPI',{pagesRead:2,overlapRowsSkipped:3});
assert(api.liveTennisDailySummary([twoPages],Date.parse(ltaStamp)).includes('2 หน้า ของ /fixtures · ตัดแถวซ้ำระหว่างหน้า 3 แถว'));
console.log('PASS: supplemental tennis rows retain schema and avoid invented profiles or results');
assert.equal(api.dailyLevel({title:'UTR Pro Tennis Series 5',url:'https://www.tennisexplorer.com/utr-pro-tennis-series-5/2026/wta-women/',level:'WTA'}),'UTR Series');
assert.equal(api.dailyLevel({title:'Wimbledon Juniors',level:'ATP'}),'Junior');
assert.equal(api.dailyLevel({title:'Davis Cup',level:'ATP'}),'Team competition');
assert.equal(api.dailyLevel({title:'PTT Thailand Open',level:'ATP'}),'ATP');
assert(api.levelMatches('UTR Series','UTR Series'));assert(!api.levelMatches('UTR Series','ATP'));
const utrMo=api.supplementalTennisRow({id:'mo-tennis-utr-test',competition:'UTR Pro Tennis Series',a:'A',b:'B',time:'12:00',start:'2026-11-27T05:00:00Z'},'2026-11-27');
assert.equal(utrMo.event.level,'UTR Series');assert(api.supplementalTennisCells(utrMo).includes('data-export-level="UTR Series"'));
console.log('PASS: UTR filters and supplemental exports, no ATP/WTA misclassification');

const coverage=Object.fromEntries(api.dailyLevelSummary([
 {event:{level:'UTR Series'},prices:[1.8,2.1]},
 {event:{level:'UTR Series'},prices:[null,2.1]},
 {event:{level:'ATP 250'},prices:[2,1.8]},
 {event:{level:'UTR Series'},prices:['1.9',2.1]}
]));
assert.equal(coverage['UTR Series'].matches,3);
assert.equal(coverage['UTR Series'].priced,1);
assert.equal(coverage['ATP 250'].priced,1);
console.log('PASS: actual UTR count and two-sided price coverage');

const tennisTourRows=[
 {event:{url:'utr-men',title:'UTR Pro Series',level:'UTR Series',gender:'men'},status:'scheduled'},
 {event:{url:'utr-men',title:'UTR Pro Series',level:'UTR Series',gender:'men'},status:'completed'},
 {event:{url:'utr-women',title:'UTR Pro Series',level:'UTR Series',gender:'women'},status:'live'},
 {event:{url:'itf',title:'<ITF>',level:'ITF W15'},status:'walkover'}
];
const tours=api.tournamentGroups(tennisTourRows);assert.equal(tours.length,3);
const utrGroup=tours.find(g=>g.key==='utr-men');assert.equal(utrGroup.matches,2);assert.equal(utrGroup.scheduled,1);assert.equal(utrGroup.completed,1);
assert.equal(tours.reduce((n,g)=>n+g.matches,0),tennisTourRows.length);
const picker=api.tournamentListHTML(tours,new Set(['utr-men']));assert(picker.includes('2 แมตช์')&&picker.includes('&lt;ITF&gt;'));assert.equal((picker.match(/data-view-tournament=/g)||[]).length,3);
console.log('PASS: tennis tournament counts, same-name male/female separation, escaped list and clickable buttons');

{
 const X=api;const gs=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:5,live:2,completed:3,level:'ATP 250'},{key:'b',title:'UTR Pro Tennis',country:'US',matches:8,scheduled:4,live:1,completed:2,level:'UTR Series'},{key:'c',title:'La Liga',country:'ES',matches:6,scheduled:2,live:0,completed:4}];
 const visible=X.tournamentSearch(gs,'utr');assert.equal(visible.length,1);assert.equal(visible[0].key,'b');
 const selected=X.tournamentSelection(gs,new Set(['a']),visible,'add');assert.deepEqual([...selected],['a','b']);
 const removed=X.tournamentSelection(gs,selected,visible,'remove');assert.deepEqual([...removed],['a']);
 assert.equal(X.tournamentSearch(gs,'',true,selected).length,2);assert.equal(X.tournamentSearch(gs,'',false,selected,'count')[0].key,'a');assert.equal(X.tournamentTotals(gs).matches,24);
 const html=X.tournamentListHTML(gs,selected);assert(html.includes('รวมผลค้นหารายการ')&&html.includes('data-tournament-check')&&html.includes('data-open-tournament'));
 console.log('PASS independent tournament search, hidden selection preservation, select/remove visible, selected-only and totals');
}

{
 const X=api;
 const gs=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:5,live:2,completed:3,level:'ATP 250'},{key:'b',title:'UTR Pro Tennis',country:'US',matches:8,scheduled:4,live:0,completed:2,level:'UTR Series'},{key:'c',title:'La Liga',country:'ES',matches:6,scheduled:2,live:0,completed:4}];
 const v=X.tournamentSearch(gs,'',false,null,'countAsc',{country:'GB',status:'live'});assert.equal(v.length,1);assert.equal(v[0].key,'a');
 assert.equal(X.tournamentSearch(gs,'',false,null,'countAsc',{status:'other'})[0].key,'b');
 assert.equal(X.tournamentSearch(gs,'',false,null,'countAsc')[0].key,'c');
 const h=X.tournamentListHTML(v,new Set(['a','c']),gs);assert(h.includes('data-tournament-header')&&h.includes('data-tournament-status="live"')&&h.includes('เฉพาะที่เลือก')&&h.includes('รวมทั้งหมด'));
 console.log('PASS country/status filters, ascending count, selected totals and status buttons');
}

{
 const X=context.window.RallybookDaily,base={event:{url:'time-a',title:'Time League',country:'TH',level:'ATP 250'},a:{name:'A'},b:{name:'B'}},other={...base,event:{...base.event,url:'time-b',title:'Other League'}};
 const fixtures=[{...base,id:'late',time:'23:10',status:'scheduled'},{...base,id:'early',time:'00:00',status:'completed'},{...base,id:'unknown',time:'TBD',status:'scheduled'},{...base,id:'badtime',time:'24:00',status:'scheduled'},{...base,id:'cancel',time:'23:59',status:'cancelled'},{...base,id:'postpone',time:'22:00',status:'postponed'},{...base,id:'late',time:'23:58',status:'scheduled'},{...other,id:'single',time:'09:30',status:'scheduled'}];
 const groups=X.tournamentGroups(fixtures),g=groups.find(r=>r.title==='Time League'),single=groups.find(r=>r.title==='Other League');
 assert.equal(g.matches,6);assert.equal(g.firstTime,'00:00');assert.equal(g.lastTime,'23:10');assert.equal(g.timedMatches,2);assert.equal(g.timeEligible,4);assert.equal(single.firstTime,'09:30');assert.equal(single.lastTime,'09:30');
 const html=X.tournamentListHTML(groups,new Set(groups.map(r=>r.key)));assert(html.includes('เวลาเริ่มคู่แรก – คู่สุดท้าย (ไทย)')&&html.includes('00:00 – 23:10')&&html.includes('ทราบเวลา 2/4')&&html.includes('09:30 – 09:30'));
 const rowWidths=[...html.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map(m=>[...m[1].matchAll(/<t[dh](?:\s[^>]*)?>/g)].reduce((n,c)=>n+Number(c[0].match(/colspan="(\d+)"/)?.[1]||1),0));assert(rowWidths.every(n=>n===15));assert(html.includes('ประเภท: '));
 const missing={...g,key:'missing',firstTime:null,lastTime:null};assert.equal(X.tournamentSort([single,missing,g],'start-asc',r=>r)[0].key,g.key);assert.equal(X.tournamentSort([single,missing,g],'end-desc',r=>r).at(-1).key,'missing');
 const sheet=X.tournamentReportSheets(groups,groups,new Set(groups.map(r=>r.key)),r=>r,'tennis','2026-12-01')[1].rows;const row=sheet.find(r=>r[3]==='Time League');assert.equal(row.at(-4),'00:00');assert.equal(row.at(-3),'23:10');assert.equal(row.at(-2),2);assert.equal(row.at(-1),4);assert.equal(row.length,sheet[0].length);
 console.log('PASS: tournament kickoff range, Thai midnight, missing time, excluded postponed/cancelled, sorting, aligned footer and export');
}

{
 const H=context.window.RallybookHomeSportsNav;let mounted='',writes=0;const main={insertAdjacentHTML(pos,html){assert.equal(pos,'afterbegin');mounted=html;writes++}};
 const doc={getElementById:id=>id==='section-select'?{}:id==='rallybook-home-sports-nav'&&mounted?{}:null,querySelector:s=>s==='main'?main:null};
 assert.equal(H.mount(doc),true);assert.equal(H.mount(doc),false);assert.equal(writes,1);assert.equal(H.mount({getElementById:()=>null,querySelector:()=>main}),false);
 const native=fs.readFileSync(require('path').join(__dirname,'../dist/index.html'),'utf8');assert(native.includes('<main>'+mounted));assert.equal((native.match(/id="rallybook-home-sports-nav"/g)||[]).length,1);assert(native.indexOf('id="rallybook-home-sports-nav"')<native.indexOf('id="section-select"'));
 const routes=[...mounted.matchAll(/href="([^"]+)"/g)].map(x=>x[1]);assert.deepEqual(routes,["/daily-overview.html","/sports-center.html?sport=FB","/index.html?section=daily","/sports-center.html?sport=BB","/sports-center.html?sport=VB","/sports.html?sport=badminton","/sports-center.html?sport=BV","/sports-center.html?sport=BS","/sports-center.html?sport=IH","/sports-center.html?sport=AF","/sports-center.html?sport=TT","/sports.html?sport=futsal","/sports.html?sport=snooker"]);assert.equal(new Set(routes).size,13);assert(mounted.includes('การแข่งขันทุกกีฬา')&&mounted.includes('min-height:52px')&&mounted.includes('grid-template-columns:repeat(auto-fit'));
 console.log('PASS: prominent homepage all-sports and 12 verified sport links, native/legacy shell parity, duplicate prevention, responsive grid and no private routes');
}

const rankEmphasis=api.rank({},'2026-12-03',104);
assert(rankEmphasis.includes('<strong class="daily-rank-number" style="font-size:18px;font-weight:700;line-height:1.35">#104</strong>'));
assert(api.rank(team,'2026-11-09').includes('>#28</strong> คู่'));
assert(!api.rank({},'2026-12-03',0).includes('daily-rank-number'));
assert(!api.rank({},'2026-12-03',null).includes('daily-rank-number'));
assert(!api.rank(team,'2025-04-01').includes('daily-rank-number'));

{
 const X=context.window.RallybookDaily;
 const types=[['women','singles','ws'],['men','singles','ms'],['women','doubles','wd'],['men','doubles','md'],['mixed','doubles','xd'],['','singles','unknown']];
 const rows=types.map(([gender,discipline],i)=>({id:'type-'+i,event:{url:'type-test',title:'Type test',gender},discipline,status:'scheduled'}));
 const groups=X.tournamentGroups(rows);assert.equal(groups.length,1);assert.equal(groups[0].matches,6);for(const [,,key] of types)assert.equal(groups[0].types[key],1);
 const html=X.tournamentListHTML(groups,null);for(const label of ['หญิงเดี่ยว','ชายเดี่ยว','หญิงคู่','ชายคู่','คู่ผสม','ยังไม่ยืนยันประเภท'])assert(html.includes(label));
 console.log('PASS: competition types and mixed-format count reconciliation');
}

{
 const headers=['วัน / เวลาไทย','รายการ / ประเทศ / ระดับ','ประเภท / รอบ','เงินรางวัลรวม / พื้นสนามแข่งขัน','ผู้เล่น / ทีม A','อันดับ A','ผู้เล่น / ทีม B','อันดับ B','ราคา A','ราคา B','สถานะ / ผล','สกอร์รายเซต (A–B)','AI วิเคราะห์','รายละเอียด / ที่มา'];
 const head=html=>[...html.matchAll(/<th scope="col">([^<]*)<\/th>/g)].map(m=>m[1]);
 const cells=html=>[...html.matchAll(/<td(?:\s[^>]*)?>([\s\S]*?)<\/td>/g)].map(m=>m[1]);
 const supplement=api.table([mo]);
 assert.deepEqual(head(supplement),headers);
 const sc=cells(supplement);
 assert.equal(sc.length,14);assert(sc[3].includes('ยังไม่พบยอดยืนยัน')&&sc[3].includes('ยังไม่ยืนยันพื้นสนาม'));assert(sc[4].includes('Player &lt;A&gt;'));assert(sc[6].includes('Player B'));
 context.mensTournamentPrizes={};
 // The daily renderer uses the shared prize formatter, not loaded by this isolated VM fixture.
 context.compactPrize=(amount,currency)=>currency==='USD'?'$'+(amount/1000000)+'M':String(amount);
 const regular={id:'te-123',date:'2026-12-08',time:'10:00',sourceDate:'2026-12-08',event:{title:'Test Open',gender:'men',level:'ATP 250',surface:'HARD',venue:'I',prize:2000000,currency:'USD',prizeSource:'https://example.test/prize',surfaceSource:'https://example.test/court',url:'https://example.test/open'},discipline:'singles',status:'scheduled',round:'1R',a:{id:1,name:'Alpha Player',gender:'men',url:'https://example.test/alpha'},b:{id:2,name:'Bravo Player',gender:'men',url:'https://example.test/bravo'},ranks:[31,47],ages:[24,25],prices:[1.8,null],score:'',winner:null};
 const html=api.table([regular]),rc=cells(html);
 assert.deepEqual(head(html),headers);assert.equal(rc.length,14);
 assert(rc[3].includes('class="daily-prize-value"')&&rc[3].includes('class="daily-court-value"'));assert(sc[3].includes('class="daily-prize-value"')&&sc[3].includes('class="daily-court-value"'));
 assert(rc[3].includes('ฮาร์ดคอร์ต')&&rc[3].includes('ในร่ม')&&rc[3].includes('$2M')&&rc[3].includes('https://example.test/prize')&&rc[3].includes('https://example.test/court'));
 assert(rc[4].includes('Alpha Player'));assert(rc[5].includes('#31')&&rc[5].includes('อันดับช่วงแข่งขัน'));assert(rc[6].includes('Bravo Player'));assert(rc[7].includes('#47'));assert(rc[8].includes('1.80'));assert(rc[9].includes('ยังไม่มีราคายืนยัน'));
 const rev=cells(api.table([regular],2));assert(rev[3].includes('ฮาร์ดคอร์ต'));assert(rev[4].includes('Bravo Player'));assert(rev[5].includes('#47'));assert(rev[6].includes('Alpha Player'));assert(rev[9].includes('1.80'));
 const root=require('path').join(__dirname,'../dist');
 for(const css of ['style.css','hub.css'])assert(fs.readFileSync(require('path').join(root,css),'utf8').includes('.daily-compact-table td:nth-child(5)'));
 assert(fs.readFileSync(require('path').join(root,'mobile-tools.js'),'utf8').includes('?[6,8,13]'));
 const coverageRows=[regular,{...regular,event:{...regular.event,prize:null,currency:null,surface:null,venue:'I'}},{...regular,event:{...regular.event,surface:'MIXED'}},{...regular,event:{...regular.event,surface:'HARD',surfaceSource:null}},{...mo,supplemental:true}];
 const quality=JSON.parse(JSON.stringify(api.dailyPrizeCourtCoverage(coverageRows)));
 assert.deepEqual(quality,{matches:5,prize:3,court:1,venue:4,both:1,mixed:1});
 const coverageHTML=api.dailyPrizeCourtCoverageHTML(coverageRows);
 assert(coverageHTML.includes('เงินรางวัล 3/5 (60.00%)')&&coverageHTML.includes('ชนิดคอร์ต 1/5 (20.00%)')&&coverageHTML.includes('ครบ 1/5 (20.00%)'));
 assert.equal(api.dailyPrizeCourtCoverageHTML([]),'');
 console.log('PASS: merged prize/court before A for canonical and supplemental rows, reversed player view, unchanged odds and responsive column positions');
}

{
 const e={url:'https://www.tennisexplorer.com/example/2026/wta-women/',title:'Example <W15>',level:'ITF W15',country:'TH',prize:15000,currency:'USD',surface:'HARD',venue:'O',surfaceSource:'https://example.test/court'};
 const rows=[{id:'te-1',event:e,prices:[1.8,2.1]},{id:'te-2',event:{...e,prize:null,currency:null,surface:'CLAY'},prices:[1.8,null]},
 {id:'te-3',event:{...e,url:e.url.replace('example','other'),title:'Other W15',prize:null,currency:null,surface:null,venue:'I'},prices:[Infinity,2]},
 {id:'te-4',event:{...e,url:e.url.replace('example','w50'),title:'Example W50',level:'ITF W50',prize:40000,surface:'GRASS'},prices:[1.9,2]}];
 const groups=api.levelTournamentDetails(rows,'ITF W15');
 assert.equal(groups.length,2);assert.equal(groups.reduce((n,g)=>n+g.matches,0),3);
 assert.equal(groups.reduce((n,g)=>n+g.priced,0),1);
 const first=groups.find(g=>g.key===e.url);assert.equal(first.prizes.size,1);assert.equal(first.missingPrize,1);assert.equal(first.surfaces.size,2);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15');
 for(const label of ['Example &lt;W15&gt;','Other W15','USD 15,000','ฮาร์ดคอร์ต (พื้นแข็ง)','คอร์ตดิน','ยังไม่พบยอดยืนยัน','ยังไม่ยืนยันพื้นสนาม','ในร่ม','กลางแจ้ง','50.00%','data-level-tournament'])assert(html.includes(label),label);
 assert(!html.includes('Example W50')&&!html.includes('USD 40,000'));
 const w50=api.levelTournamentDetailsHTML(rows,'ITF W50');assert(w50.includes('Example W50')&&w50.includes('USD 40,000')&&w50.includes('คอร์ตหญ้า'));
 const conflict=api.levelTournamentDetailsHTML([...rows,{id:'te-5',event:{...e,prize:25000,currency:'EUR'},prices:[]}],'ITF W15');
 assert(conflict.includes('ข้อมูลเงินรางวัลขัดแย้ง')&&conflict.includes('EUR 25,000'));
 const indoors=api.levelTournamentDetailsHTML([{event:{...e,venue:'I',surfaceSource:null},prices:[]}],'ITF W15');
 assert(indoors.includes('ยังไม่ยืนยันพื้นสนาม')&&indoors.includes('ในร่ม')&&!mainTournamentTable(indoors).includes('ฮาร์ดคอร์ต'));
 assert.equal(Object.fromEntries(api.dailyLevelSummary(rows))['ITF W15'].priced,1);
 console.log('PASS: level drilldown shows distinct tournament, actual prize and surface, unknown/conflicting evidence, escaped titles and consistent price counts');
}

{
 const e={url:'https://www.tennisexplorer.com/next/2026/wta-women/',title:'Next W15',level:'ITF W15',gender:'women',prize:15000,currency:'USD',surface:'CLAY'};
 const rows=[{id:'te-100',event:e,time:'08:00',status:'scheduled',discipline:'singles',prices:[1.8,2.1]},
 {id:'te-101',event:e,time:'15:30',status:'scheduled',discipline:'doubles',prices:[1.8,null]},
 {id:'te-102',event:e,time:'23:59',status:'cancelled',discipline:'singles',prices:[]},
 {id:'te-103',event:{...e,url:e.url.replace('next','second'),title:'Second W15'},time:null,status:'scheduled',discipline:'singles',prices:[2,3]}];
 const groups=api.levelTournamentDetails(rows,'ITF W15'),g=groups.find(g=>g.key===e.url);
 assert.equal(g.matches,3);assert.equal(g.firstTime,'08:00');assert.equal(g.lastTime,'15:30');assert.equal(g.types.ws,2);assert.equal(g.types.wd,1);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15');
 for(const label of ['08:00 – 15:30','หญิงเดี่ยว','หญิงคู่','ยังขาดราคา','รวม 2 ทัวร์นาเมนต์','2/4','50.00%'])assert(html.includes(label),label);
 const detailTable=html.slice(html.indexOf('<table data-level-tournament-table'),html.indexOf('</table>',html.indexOf('<table data-level-tournament-table'))+8);
 const widths=[...detailTable.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map(m=>[...m[1].matchAll(/<t[dh](?:\s[^>]*)?>/g)].reduce((n,c)=>n+Number(c[0].match(/colspan="(\d+)"/)?.[1]||1),0));
 assert(widths.length===4&&widths.every(n=>n===10),widths);
 const render=api.renderLevelSummary.toString();
 assert(render.includes('selectedEvents=eventKey?new Set([eventKey]):null')&&render.includes("choose('','ทุกระดับ')"));
 console.log('PASS: tournament detail totals, formats, Thai time range, excluded cancelled kickoff and reset navigation');
}

{
 const e={url:'https://www.tennisexplorer.com/proof/2026/wta-women/',title:'Proof W15',level:'ITF W15',gender:'women',prize:15000,currency:'USD',surface:'HARD',prizeSource:'https://example.test/purse?x=1&y=2',surfaceSource:'https://example.test/hard'};
 const rows=[{id:'te-200',event:e,prices:[]},{id:'te-201',event:e,prices:[]},{id:'te-202',event:{...e,surface:'CLAY',surfaceSource:'https://example.test/clay'},prices:[]},{id:'te-203',event:{...e,surface:'GRASS',surfaceSource:'javascript:alert(1)',prizeSource:'javascript:alert(2)'},prices:[]}];
 const g=api.levelTournamentDetails(rows,'ITF W15')[0];
 assert.equal(g.surfaces.get('HARD'),2);assert.equal(g.surfaces.get('CLAY'),1);assert.equal(g.prizeSources.values().next().value.size,1);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15');
 for(const label of ['ฮาร์ดคอร์ต (พื้นแข็ง)','(2 แมตช์)','คอร์ตดิน','คอร์ตหญ้า','https://example.test/purse?x=1&amp;y=2','https://example.test/hard','https://example.test/clay','rel="noopener noreferrer"'])assert(html.includes(label),label);
 assert(!html.includes('javascript:'));
 assert.equal((html.match(/href="https:\/\/example.test\/purse/g)||[]).length,1);
 assert.equal((html.match(/href="https:\/\/example.test\/hard/g)||[]).length,1);
 console.log('PASS: separate court counts, original prize/court source links, deduplicated evidence and unsafe link rejection');
}


{
 const base={level:'ITF W15',gender:'women',prize:15000,currency:'USD'};
 const rows=[{id:'te-300',event:{...base,url:'https://example.test/a',title:'A W15',surface:'HARD'},prices:[1.8,2.1]},
 {id:'te-301',event:{...base,url:'https://example.test/a',title:'A W15',surface:'CLAY'},prices:[]},
 {id:'te-302',event:{...base,url:'https://example.test/b',title:'B W15',surface:'GRASS'},prices:[]},
 {id:'te-303',event:{...base,url:'https://example.test/c',title:'C W15'},prices:[]}];
 const hard=api.levelTournamentDetailsHTML(rows,'ITF W15','HARD');
 assert(hard.includes('A W15')&&!hard.includes('B W15')&&!hard.includes('C W15'));
 assert(hard.includes('แสดง 1/3 ทัวร์นาเมนต์')&&hard.includes('จำนวนแมตช์รวมทั้งทัวร์นาเมนต์')&&hard.includes('value="HARD" selected'));
 assert(hard.includes('50.00%')&&hard.includes('คอร์ตดิน'));
 const unknown=api.levelTournamentDetailsHTML(rows,'ITF W15','UNKNOWN');
 assert(unknown.includes('C W15')&&!unknown.includes('A W15')&&!unknown.includes('B W15'));
 const empty=api.levelTournamentDetailsHTML(rows,'ITF W15','CARPET');
 assert(empty.includes('แสดง 0/3 ทัวร์นาเมนต์')&&!empty.includes('NaN'));
 const all=api.levelTournamentDetailsHTML(rows,'ITF W15');
 assert(all.includes('แสดง 3/3 ทัวร์นาเมนต์')&&all.includes('A W15')&&all.includes('B W15')&&all.includes('C W15'));
 assert(api.renderLevelSummary.toString().includes('surfaceFilters.get(v)'));
 console.log('PASS: tournament surface filter, multi-surface inclusion, unknown surface, empty result and full tournament totals');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD'};
 const rows=[['Small USD',15000,'USD'],['Large USD',40000,'USD'],['Small EUR',10000,'EUR'],['Large EUR',30000,'EUR'],['Missing Prize',null,null],['Conflict Prize',15000,'USD'],['Conflict Prize',25000,'USD']].map(([title,prize,currency],i)=>({id:'sort-'+i,event:{...base,title,url:'https://example.test/'+encodeURIComponent(title),prize,currency},prices:[]}));
 const desc=api.levelTournamentDetailsHTML(rows,'ITF W15','HARD','prize-desc');
 const asc=api.levelTournamentDetailsHTML(rows,'ITF W15','HARD','prize-asc');
 assert(mainTournamentTable(desc).indexOf('Large USD')<mainTournamentTable(desc).indexOf('Small USD')&&mainTournamentTable(desc).indexOf('Large EUR')<mainTournamentTable(desc).indexOf('Small EUR'));
 assert(mainTournamentTable(asc).indexOf('Small USD')<mainTournamentTable(asc).indexOf('Large USD')&&mainTournamentTable(asc).indexOf('Small EUR')<mainTournamentTable(asc).indexOf('Large EUR'));
 assert(mainTournamentTable(desc).indexOf('Small USD')<mainTournamentTable(desc).indexOf('Missing Prize')&&mainTournamentTable(desc).indexOf('Small USD')<mainTournamentTable(desc).indexOf('Conflict Prize'));
 assert(desc.includes('value="prize-desc" selected')&&desc.includes('เรียงแยกตามสกุลเงิน'));
 assert(api.renderLevelSummary.toString().includes('prizeSorts.get(v)'));
 console.log('PASS: prize order within currency, unknown and conflicting values last, combined surface filter');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD',prize:15000,currency:'USD'};
 const rows=[['Bangkok A','TH','HARD'],['Bangkok B','Thailand','CLAY'],['Bangkok C','THA','HARD'],['Tokyo','JP','HARD'],['Unknown place','','HARD']].map(([title,country,surface],i)=>({id:'country-'+i,event:{...base,title,url:'https://example.test/'+i,country,surface},prices:[]}));
 const th=api.levelTournamentDetailsHTML(rows,'ITF W15','','prize-desc','TH');
 assert(th.includes('Bangkok A')&&th.includes('Bangkok B')&&th.includes('Bangkok C')&&!th.includes('Tokyo')&&!th.includes('Unknown place'));
 assert(th.includes('แสดง 3/5 ทัวร์นาเมนต์')&&th.includes('value="TH" selected'));
 const combined=api.levelTournamentDetailsHTML(rows,'ITF W15','HARD','prize-desc','TH');
 assert(combined.includes('Bangkok A')&&combined.includes('Bangkok C')&&!combined.includes('Bangkok B')&&combined.includes('แสดง 2/5 ทัวร์นาเมนต์'));
 const unknown=api.levelTournamentDetailsHTML(rows,'ITF W15','','','UNKNOWN');
 assert(unknown.includes('Unknown place')&&!unknown.includes('Bangkok A')&&unknown.includes('แสดง 1/5 ทัวร์นาเมนต์'));
 const noMatch=api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY','','JP');
 assert(noMatch.includes('แสดง 0/5 ทัวร์นาเมนต์')&&!noMatch.includes('NaN'));
 assert(api.renderLevelSummary.toString().includes('countryFilters.get(v)'));
 console.log('PASS: country aliases, combined surface/country filter, missing country and independent level state');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD',prize:15000,currency:'USD'};
 const rows=[['A W15','TH'],['B W15','TH'],['C W15','JP']].map(([title,country],i)=>({id:'multi-'+i,event:{...base,title,url:'https://example.test/multi'+i,country},prices:[]}));
 const a=rows[0].event.url,b=rows[1].event.url,c=rows[2].event.url;
 const original=new Set([c]),selected=api.levelTournamentSelection(original,[a,b],'add');
 assert.equal(selected.size,3);assert.equal(original.size,1);
 const removed=api.levelTournamentSelection(selected,[a,b],'remove');assert.deepEqual([...removed],[c]);
 assert.equal(api.levelTournamentSelection(selected,[],'clear').size,0);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','','','TH',selected);
 assert(html.includes('ดู Match ที่เลือก (3)')&&html.includes('เลือกทั้งหมดที่แสดง'));
 assert.equal((html.match(/data-level-tournament-check="[^"]+"[^>]* checked/g)||[]).length,2);
 assert(!html.includes('C W15'));
 const none=api.levelTournamentDetailsHTML(rows,'ITF W15');assert(none.includes('disabled>ดู Match ที่เลือก (0)'));
 const render=api.renderLevelSummary.toString();assert(render.includes('selectedEvents=new Set(keys)')&&render.includes('levelTournamentDrafts.clear()'));
 console.log('PASS: per-level multi-selection, preserve hidden selected tournaments, clear and apply guard');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD',prize:15000,currency:'USD',prizeSource:'https://example.test/prize',surfaceSource:'https://example.test/court'};
 const a={...base,title:'A',url:'https://example.test/a',country:'TH'},b={...base,title:'B',url:'https://example.test/b',country:'JP',surface:'CLAY'},c={...base,title:'C',url:'https://example.test/c',country:'TH',prize:null,currency:null,surface:null};
 const rows=[{event:a,prices:[1.8,2]},{event:a,prices:[]},{event:b,prices:[2,3]},{event:c,prices:[]},{event:{...c,prize:25000,currency:'USD'},prices:[]},{event:{...c,prize:30000,currency:'EUR'},prices:[]}];
 const selected=new Set([b.url,c.url]);
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','HARD','prize-desc','TH',selected);
 assert.equal(sheets.length,10);assert.equal(sheets[1].rows.length,4);assert.equal(sheets[2].rows.length,2);assert.equal(sheets[3].rows.length,3);
 const out=sheets[2].rows[1];assert.equal(out[4],15000);assert.equal(out[5],'USD');assert.equal(out[15],2);assert.equal(out[16],1);assert.equal(out[18],50);assert(out[8].includes('https://example.test/prize'));assert(out[10].includes('https://example.test/court'));
 const conflict=sheets[3].rows.find(r=>r[2]==='C');assert.equal(conflict[4],'');assert.equal(conflict[5],'');assert.equal(conflict[6],'ขัดแย้ง');assert(conflict[7].includes('EUR 30000')&&conflict[9].includes('ยังไม่ยืนยัน'));
 assert.equal(sheets[0].rows[1][2],6);assert.equal(sheets[0].rows[2][2],2);assert.equal(sheets[0].rows[3][2],4);
 for(const s of sheets.slice(1,4))assert(s.rows.every(r=>r.length===s.rows[0].length));
 const empty=api.levelTournamentExportSheets([],'ITF W15','2026-12-08');assert.equal(empty[0].rows[1][5],'');
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',selected);assert(html.includes('data-level-export="xlsx"')&&html.includes('data-level-export="selected-csv"'));
 console.log('PASS: tournament export scopes, numeric prize and coverage, unknown/conflicting evidence, source links and zero denominator');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD',prize:15000,currency:'USD',country:'TH'};
 const a={...base,title:'Full A',url:'https://example.test/full'},b={...base,title:'Gap B',url:'https://example.test/gap'},c={...base,title:'Partial C',url:'https://example.test/partial'};
 const rows=[...Array.from({length:10},(_,i)=>({id:'a'+i,event:a,prices:[1.8,2]})),{id:'b1',event:b,prices:[2,3]},{id:'b2',event:b,prices:[]},{id:'c1',event:c,prices:[1.9,null]}];
 const groups=api.levelTournamentDetails(rows,'ITF W15'),coverage=api.levelTournamentCoverage(groups);
 assert.equal(coverage.matches,13);assert.equal(coverage.priced,11);assert.equal(coverage.partial,1);assert.equal(coverage.noPrice,1);assert.equal(coverage.gap,1);assert.equal(coverage.perTournamentGap,2);assert.equal(coverage.atTarget,1);
 const below=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'below');
 assert(!below.includes('Full A')&&below.includes('Gap B')&&below.includes('Partial C')&&below.includes('value="below" selected'));
 const met=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'met');assert(met.includes('Full A')&&!met.includes('Gap B'));
 const partial=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'partial');assert(partial.includes('Partial C')&&!partial.includes('Gap B'));
 const none=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'none');assert(none.includes('Gap B')&&!none.includes('Partial C'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','','','',new Set(),'below');assert.equal(sheets[2].rows.length,3);
 const gap=sheets[2].rows.find(r=>r[2]==='Gap B');assert.equal(gap[20],0);assert.equal(gap[21],1);assert.equal(gap[22],1);
 assert.equal(api.levelTournamentCoverage([]).coverage,null);assert.equal(api.levelTournamentCoverage([]).gap,0);
 const invalid=api.levelTournamentDetails([{event:a,prices:[Infinity,2]},{event:a,prices:['2',null]}],'ITF W15')[0];assert.equal(invalid.partial,1);assert.equal(invalid.noPrice,1);
 console.log('PASS: weighted coverage, 90% aggregate versus tournament gap, partial/no prices, filter/export parity and empty/invalid prices');
}

{
 const base={level:'ITF W15',gender:'women',surface:'HARD',prize:15000,currency:'USD',country:'TH'};
 const a={...base,title:'Indoor A',url:'https://example.test/indoor',venue:'I'},b={...base,title:'Outdoor B',url:'https://example.test/outdoor',venue:'O'},c={...base,title:'Both C',url:'https://example.test/both',venue:'I'},d={...base,title:'Unknown D',url:'https://example.test/unknown'};
 const rows=[a,b,c,{...c,venue:'O'},d].map((event,i)=>({id:'venue-'+i,event,prices:[1.8,2.1]}));
 const groups=api.levelTournamentDetails(rows,'ITF W15');
 const both=groups.find(g=>g.key===c.url);assert.equal(both.venueCounts.get('I'),1);assert.equal(both.venueCounts.get('O'),1);
 assert.equal(groups.find(g=>g.key===d.url).missingVenue,1);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','I');
 assert(html.includes('Indoor A')&&html.includes('Both C')&&!html.includes('Outdoor B')&&!html.includes('Unknown D'));
 assert(html.includes('แสดง 2/4 ทัวร์นาเมนต์')&&html.includes('value="I" selected'));
 const outside=api.levelTournamentDetailsHTML(rows,'ITF W15','HARD','','TH',new Set(),'met','O');
 assert(outside.includes('Outdoor B')&&outside.includes('Both C')&&!outside.includes('Indoor A'));
 const mixed=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','BOTH');
 assert(mixed.includes('Both C')&&!mixed.includes('Outdoor B')&&mixed.includes('ในร่ม (1 แมตช์)')&&mixed.includes('กลางแจ้ง (1 แมตช์)'));
 const unknown=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','UNKNOWN');
 assert(unknown.includes('Unknown D')&&!unknown.includes('Indoor A')&&unknown.includes('ยังไม่ยืนยัน Indoor / Outdoor (1 แมตช์)'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','','','',new Set(),'','BOTH');
 assert.equal(sheets[2].rows.length,2);assert.equal(sheets[2].rows[1][2],'Both C');assert.deepEqual(Array.from(sheets[2].rows[1].slice(-11,-8)),[1,1,0]);
 assert(api.renderLevelSummary.toString().includes('venueFilters.get(v)')&&api.renderLevelSummary.toString().includes('venueFilters.get(level)'));
 console.log('PASS: indoor/outdoor/mixed/unknown tournament filters, explicit venue counts, combined controls and export parity');
}

{
 const base={level:'ITF W15',surface:'CLAY',venue:'O',prize:15000,currency:'USD',country:'TH'};
 const a={...base,title:'Singles A',url:'https://example.test/singles',gender:'women'},b={...base,title:'Doubles B',url:'https://example.test/doubles',gender:'women'},d={...base,title:'Mixed D',url:'https://example.test/mixed',gender:'mixed'},u={...base,title:'Unknown U',url:'https://example.test/unknown'};
 const rows=[{event:a,discipline:'singles'},{event:a,discipline:'doubles'},{event:b,discipline:'doubles'},{event:d,discipline:'doubles'},{event:u,discipline:'singles'}].map((r,i)=>({...r,id:'format-'+i,prices:[1.8,2.1]}));
 const singles=api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY','','TH',new Set(),'met','O','ws');
 assert(singles.includes('Singles A')&&!singles.includes('Doubles B')&&!singles.includes('Mixed D')&&!singles.includes('Unknown U'));
 assert(singles.includes('แสดง 1/4 ทัวร์นาเมนต์')&&singles.includes('value="ws" selected'));
 const doubles=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','','wd');
 assert(doubles.includes('Singles A')&&doubles.includes('Doubles B')&&!doubles.includes('Mixed D'));
 const mixed=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','','xd');
 assert(mixed.includes('Mixed D')&&!mixed.includes('Doubles B'));
 const unknown=api.levelTournamentDetailsHTML(rows,'ITF W15','','','',new Set(),'','','unknown');
 assert(unknown.includes('Unknown U')&&!unknown.includes('Singles A'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','','','',new Set(),'','','ws');
 assert.equal(sheets[2].rows.length,2);assert.equal(sheets[2].rows[1][2],'Singles A');
 assert.deepEqual(Array.from(sheets[2].rows[1].slice(-8,-2)),[1,0,1,0,0,0]);assert.equal(sheets[2].rows[1][15],2);
 assert(api.renderLevelSummary.toString().includes('disciplineFilters.get(v)')&&api.renderLevelSummary.toString().includes('disciplineFilters.get(level)'));
 console.log('PASS: explicit match format, mixed and unknown filters, full-tournament counts and export parity');
}

{
 const base={level:'ITF W15',surface:'CLAY',venue:'O',prize:15000,currency:'USD',country:'TH',gender:'women'};
 const a={...base,title:'Early A',url:'https://example.test/early'},b={...base,title:'Late B',url:'https://example.test/late'},u={...base,title:'Unknown U',url:'https://example.test/unknown'};
 const rows=[[a,'00:00','scheduled'],[a,'23:30','scheduled'],[b,'08:00','scheduled'],[b,'12:00','scheduled'],[b,'23:59','cancelled'],[u,'25:00','scheduled'],[u,'01:00','postponed'],[u,'04:00','walkover']].map(([event,time,status],i)=>({id:'time-'+i,event,time,status,discipline:'singles',prices:[1.8,2.1]}));
 const render=order=>api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY',order,'TH',new Set(),'met','O','ws');
 for(const [order,first,second] of [['start-asc','Early A','Late B'],['start-desc','Late B','Early A'],['end-asc','Late B','Early A'],['end-desc','Early A','Late B']]){
  const html=render(order);assert(mainTournamentTable(html).indexOf(first)<mainTournamentTable(html).indexOf(second)&&mainTournamentTable(html).indexOf(second)<mainTournamentTable(html).indexOf('Unknown U'));assert(html.includes('value="'+order+'" selected'));
  const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY',order,'TH',new Set(),'met','O','ws');
  assert.deepEqual(Array.from(sheets[2].rows.slice(1),r=>r[2]),[first,second,'Unknown U']);
  const late=sheets[2].rows.find(r=>r[2]==='Late B'),unknown=sheets[2].rows.find(r=>r[2]==='Unknown U');
  assert.equal(late[13],'08:00');assert.equal(late[14],'12:00');assert.deepEqual(Array.from(late.slice(-2)),[2,2]);
  assert.equal(unknown[13],'');assert.equal(unknown[14],'');assert.deepEqual(Array.from(unknown.slice(-2)),[0,1]);
 }
 console.log('PASS: first/last Thai kickoff sorting both directions, invalid/terminal exclusion, missing-last and export parity');
}

{
 const base={level:'ITF W15',surface:'CLAY',venue:'O',country:'TH',gender:'women'};
 const rows=[['Small USD',15000,'USD'],['Medium USD',25000,'USD'],['Large USD',50000,'USD'],['Euro E',25000,'EUR'],['Missing M',null,null],['Conflict C',25000,'USD'],['Conflict C',30000,'USD']].map(([title,prize,currency],i)=>({id:'range-'+i,event:{...base,title,url:'https://example.test/'+encodeURIComponent(title),prize,currency},discipline:'singles',prices:[1.8,2.1]}));
 const render=filter=>api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY','prize-desc','TH',new Set(),'met','O','ws',filter);
 const range={currency:'USD',min:'15000',max:'25000'};
 const html=render(range);
 assert(html.includes('Small USD')&&html.includes('Medium USD')&&!html.includes('Large USD')&&!html.includes('Euro E')&&!html.includes('Missing M')&&!html.includes('Conflict C'));
 assert(mainTournamentTable(html).indexOf('Medium USD')<mainTournamentTable(html).indexOf('Small USD')&&html.includes('แสดง 2/6 ทัวร์นาเมนต์'));
 assert(render({min:'15000',max:'25000'}).includes('แสดง 0/6 ทัวร์นาเมนต์'));
 assert(render({currency:'USD',min:'30000',max:'15000'}).includes('แสดง 0/6 ทัวร์นาเมนต์'));
 assert(render({mode:'unknown'}).includes('Missing M')&&!render({mode:'unknown'}).includes('Conflict C'));
 assert(render({mode:'conflict',currency:'USD'}).includes('Conflict C')&&!render({mode:'conflict',currency:'USD'}).includes('Medium USD'));
 assert(render({mode:'known'}).includes('Euro E')&&!render({mode:'known'}).includes('Conflict C'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','prize-desc','TH',new Set(),'met','O','ws',range);
 assert.deepEqual(Array.from(sheets[2].rows.slice(1),r=>r[2]),['Medium USD','Small USD']);
 assert(sheets[4].rows.some(r=>r[0]==='เงินรางวัลขั้นต่ำ'&&r[1]==='15000'));
 assert(api.renderLevelSummary.toString().includes('prizeFilters.get(v)')&&api.renderLevelSummary.toString().includes('prizeFilters.get(level)'));
 console.log('PASS: currency-specific inclusive prize range, missing/conflicting amounts, invalid range and export parity');
}

{
 const base={level:'ITF W15',gender:'women',surface:'CLAY',country:'TH',venue:'O',prize:15000,currency:'USD'};
 const a={...base,title:'Dashboard A',url:'https://example.test/dashboard-a'},b={...base,title:'Dashboard B',url:'https://example.test/dashboard-b'},u={title:'Dashboard U',url:'https://example.test/dashboard-u',level:'ITF W15'};
 const rows=[{event:a,time:'08:00',discipline:'singles',prices:[1.8,2.1]},{event:a,time:'09:00',discipline:'doubles',prices:[]},{event:b,time:'10:00',discipline:'singles',prices:[2,3]},{event:{...b,prize:30000},time:'11:00',discipline:'singles',prices:[2,null]},{event:u,status:'cancelled',prices:[]}].map((r,i)=>({...r,id:'dashboard-'+i}));
 const groups=api.levelTournamentDetails(rows,'ITF W15'),d=api.levelTournamentDashboard(groups);
 assert.equal(d.tournaments,3);assert.equal(d.matches,5);assert.equal(d.priced,2);assert.equal(d.coverage,40);assert.equal(d.countryMatches,4);assert.equal(d.surfaceMatches,4);assert.equal(d.prizeMatches,2);assert.equal(d.venueMatches,4);assert.equal(d.formatMatches,4);assert.equal(d.timedMatches,4);assert.equal(d.timeEligible,4);assert.equal(d.prizeConflictTournaments,1);assert.equal(d.prizeUnknownTournaments,1);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY','','TH',new Set(),'','O','ws');
 assert(html.includes('Tournament Dashboard · ผลการกรอง')&&html.includes('2 ทัวร์นาเมนต์ · 4 แมตช์')&&html.includes('50.00%')&&html.includes('100.00%')&&html.includes('เงินรางวัลขัดแย้ง 1 รายการ'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','','TH',new Set([a.url]),'','O','ws');
 assert.deepEqual(Array.from(sheets[0].rows[1].slice(1,15)),[3,5,2,3,40,4,4,2,4,4,4,4,1,1]);
 assert.equal(sheets[0].rows[2][2],4);assert.equal(sheets[0].rows[2][5],50);assert.equal(sheets[0].rows[3][2],2);assert.equal(sheets[0].rows[3][8],2);
 assert(sheets[0].rows.every(r=>r.length===sheets[0].rows[0].length));
 const empty=api.levelTournamentDashboardHTML([]);assert(!empty.includes('NaN')&&!empty.includes('Infinity')&&!empty.includes('<progress')&&empty.includes('—'));
 console.log('PASS: filter-scoped tournament dashboard, weighted metadata coverage, conflicting prizes, eligible time denominator and Excel parity');
}

{
 const base={level:'ITF W15',gender:'women',surface:'CLAY',venue:'O',prize:15000,currency:'USD'};
 const a={...base,title:'Thailand Event',url:'https://example.test/th-a',country:'TH'},b={...base,title:'Thailand Alias',url:'https://example.test/th-b',country:'THA'},j={...base,title:'Japan Event',url:'https://example.test/jp',country:'JP'},u={...base,title:'Unknown Event',url:'https://example.test/unknown',country:''};
 const rows=[{event:a,prices:[1.8,2.1]},{event:a,prices:[1.8,2.1]},{event:a,prices:[1.8,2.1]},{event:b,prices:[]},{event:j,prices:[2,3]},{event:j,prices:[2,null]},{event:u,prices:[]}].map((r,i)=>({...r,id:'country-stats-'+i,discipline:'singles'}));
 const groups=api.levelTournamentDetails(rows,'ITF W15'),stats=api.levelTournamentCountryStats(groups);
 assert.equal(stats.length,3);assert.equal(stats[0].key,'TH');assert.equal(stats[0].tournaments,2);assert.equal(stats[0].matches,4);assert.equal(stats[0].coverage,75);assert.equal(stats[0].gap,1);assert.equal(stats[0].perTournamentGap,1);
 assert.equal(stats[1].key,'JP');assert.equal(stats[1].partial,1);assert.equal(stats[2].key,'');assert.equal(stats[2].noPrice,1);
 for(const k of ['matches','priced','partial','noPrice','tournaments'])assert.equal(stats.reduce((n,r)=>n+r[k],0),api.levelTournamentDashboard(groups)[k]);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','','','TH');
 assert(html.includes('สถิติแยกตามประเทศ · 1 ประเทศ')&&html.includes('75.00%'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','','','TH',new Set([j.url]));
 const sheet=sheets[5];assert.equal(sheet.name,'สถิติตามประเทศ');
 const visible=sheet.rows.filter(r=>r[0]==='ผลการกรอง'),selected=sheet.rows.filter(r=>r[0]==='ที่เลือก');
 assert.equal(visible.length,1);assert.equal(visible[0][1],'TH');assert.equal(visible[0][8],75);
 assert.equal(selected.length,1);assert.equal(selected[0][1],'JP');assert.equal(selected[0][8],50);
 assert(sheet.rows.every(r=>r.length===sheet.rows[0].length));assert(!api.levelTournamentCountryStatsHTML([]).includes('NaN'));
 console.log('PASS: country alias aggregation, weighted coverage, unknown bucket, scope reconciliation and workbook parity');
}

{
 const base={level:'ITF W15',gender:'women',country:'TH',prize:15000,currency:'USD'};
 const a={...base,title:'Mixed Surface A',url:'https://example.test/surface-a'},b={...base,title:'Clay B',url:'https://example.test/surface-b'},u={...base,title:'Indoor Unknown C',url:'https://example.test/surface-c'};
 const rows=[{event:{...a,surface:'HARD'},prices:[1.8,2]},{event:{...a,surface:'CLAY'},prices:[1.8,null]},{event:{...a,surface:'CLAY'},prices:[]},{event:{...b,surface:'CLAY'},prices:[2,3]},{event:{...u,surface:'HARD',venue:'I'},prices:[2,3]}].map((r,i)=>({...r,id:'court-stats-'+i,discipline:'singles'}));
 const groups=api.levelTournamentDetails(rows,'ITF W15'),stats=api.levelTournamentSurfaceStats(groups);
 const clay=stats.find(x=>x.key==='CLAY'),hard=stats.find(x=>x.key==='HARD'),unknown=stats.find(x=>x.key==='UNKNOWN');
 assert.equal(clay.tournaments,2);assert.equal(clay.matches,3);assert.equal(clay.priced,1);assert.equal(clay.partial,1);assert.equal(clay.noPrice,1);assert.equal(clay.gap,2);
 assert.equal(hard.matches,1);assert.equal(hard.coverage,100);assert.equal(unknown.matches,1);assert.equal(unknown.priced,1);
 for(const k of ['matches','priced','partial','noPrice'])assert.equal(stats.reduce((n,r)=>n+r[k],0),api.levelTournamentDashboard(groups)[k]);
 assert.equal(stats.reduce((n,r)=>n+r.tournaments,0),4);
 const html=api.levelTournamentDetailsHTML(rows,'ITF W15','CLAY');
 assert(html.includes('สถิติแยกตามประเภทคอร์ต')&&html.includes('33.33%')&&html.includes('รวม (ไม่ซ้ำ)'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','','',new Set([u.url]));
 const sheet=sheets[6];assert.equal(sheet.name,'สถิติตามคอร์ต');
 const filtered=sheet.rows.filter(r=>r[0]==='ผลการกรอง'),selected=sheet.rows.filter(r=>r[0]==='ที่เลือก');
 assert.equal(filtered.length,2);assert.equal(filtered.reduce((n,r)=>n+r[4],0),4);
 assert.equal(selected.length,1);assert.equal(selected[0][1],'UNKNOWN');assert.equal(selected[0][8],100);
 assert(sheet.rows.every(r=>r.length===sheet.rows[0].length));assert(!api.levelTournamentSurfaceStatsHTML([]).includes('NaN'));
 console.log('PASS: match-level surface price counts, mixed-court distinct total, unknown indoor surface and workbook scope');
}

{
 const edition='https://www.tennisexplorer.com/test-open/2026/wta-women/';
 const e={url:edition,title:'Test Open',level:'ITF W15',gender:'women'};
 assert.equal(api.levelTournamentHistoryEdition({...e,url:edition+'?type=double'}),edition);
 for(const event of [{...e,eventIdentity:'unlinked_source_group'},{...e,catalogueName:true},{...e,url:'https://www.tennisexplorer.com/utr-series/2026/wta-women/'},{...e,url:'https://example.test/test-open/2026/wta-women/'}])assert.equal(api.levelTournamentHistoryEdition(event),'');
 assert.deepEqual(Array.from(api.levelTournamentHistoryDates('2026-12-08',7)),['2026-12-02','2026-12-03','2026-12-04','2026-12-05','2026-12-06','2026-12-07','2026-12-08']);
 assert.equal(api.levelTournamentHistoryDates('2026-02-30',7).length,0);
 assert.equal(api.levelTournamentHistoryDates('2026-12-08',90).length,0);
 const date='2026-12-08',rows=[{id:'te-1',date,event:e,prices:[1.8,2.2]},{id:'te-1',date,event:e,prices:[1.8,2.2]},{id:'te-2',date,event:{...e,url:edition+'?type=double'},prices:[2,null]},{id:'te-3',date,event:{...e,url:edition.replace('2026','2025')},prices:[2,3]},{id:'te-4',date:'2026-12-07',event:e,prices:[2,3]}];
 const d=api.levelTournamentHistoryDay(date,edition,rows);
 assert.equal(d.matches,2);assert.equal(d.priced,1);assert.equal(d.coverage,50);
 const disputed=[...rows,{...rows[0],prices:[1.9,2.2]},{...rows[2],event:{...e,url:edition.replace('2026','2025')}},{id:'mo-tennis-extra',date,event:e,prices:[2,3],supplemental:true}];
 const quarantined=api.levelTournamentHistoryDay(date,edition,disputed);
 assert.equal(quarantined.conflicts,2);assert.equal(quarantined.matches,0);assert.equal(quarantined.coverage,null);
 assert(api.levelTournamentHistoryHTML([quarantined]).includes('ตัด ID ขัดแย้ง 2'));
 const partial=api.levelTournamentHistoryDay(date,edition,[...rows,{id:'te-5',date,event:e,prices:[null,null]}]);
 assert.equal(partial.matches,3);assert.equal(partial.priced,1);assert.equal(partial.partial,1);assert.equal(partial.noPrice,1);
 const wrongIdentity=api.levelTournamentHistoryDay(date,edition,[{...rows[0],a:{url:'a'}},{...rows[0],a:{url:'b'}}]);
 assert.equal(wrongIdentity.conflicts,1);assert.equal(wrongIdentity.matches,0);

 const missing=api.levelTournamentHistoryDay('2026-12-07',edition,[],'missing'),failed=api.levelTournamentHistoryDay('2026-12-06',edition,[],'failed'),empty=api.levelTournamentHistoryDay('2026-12-05',edition,[]);
 assert.equal(missing.matches,null);assert.equal(failed.coverage,null);assert.equal(empty.matches,0);assert.equal(empty.coverage,null);
 const html=api.levelTournamentHistoryHTML([empty,failed,missing,d]);assert(html.includes('โหลด 2/4 วัน')&&html.includes('50.00%')&&html.includes('ไม่มีวันในดัชนี')&&html.includes('โหลดไม่สำเร็จ'));
 const ui=api.levelTournamentDetailsHTML(rows,'ITF W15');assert(ui.includes('data-level-history-load')&&ui.includes('value="'+edition+'"')&&ui.includes('30 วัน'));
 console.log('PASS: exact-edition history, draw URL normalization, date bounds, duplicate IDs, missing vs empty archive and coverage');
}

{
 const day=(date,matches,priced)=>({date,state:'loaded',matches,priced,coverage:matches?100*priced/matches:null});
 const history=[day('2026-11-29',1,1),day('2026-11-30',9,0),day('2026-12-01',1,1),{date:'2026-12-02',state:'missing',matches:null,priced:null,coverage:null},day('2026-12-03',0,0),day('2026-12-04',2,0),{date:'2026-12-07',state:'failed',matches:null,priced:null,coverage:null}];
 const weeks=api.levelTournamentHistoryPeriods(history,'week');
 assert.deepEqual(Array.from(weeks,r=>r.key),['2026-11-23','2026-11-30','2026-12-07']);
 assert.equal(weeks[1].matches,12);assert.equal(weeks[1].priced,1);assert.equal(weeks[1].loaded,4);assert.equal(weeks[1].days,5);assert.equal(weeks[1].missing,1);assert.equal(weeks[1].coverage,100/12);
 assert.equal(weeks[2].matches,null);assert.equal(weeks[2].coverage,null);assert.equal(weeks[2].failed,1);
 const months=api.levelTournamentHistoryPeriods(history,'month');
 assert.equal(months[0].coverage,10);assert.equal(months[1].coverage,100/3);
 const days=api.levelTournamentHistoryPeriods(history,'day');
 assert.equal(days[3].coverage,null);assert.equal(days[4].matches,0);assert.equal(days[4].coverage,null);assert.equal(days[5].coverage,0);
 const html=api.levelTournamentHistoryHTML(history);
 for(const p of ['day','week','month'])assert(html.includes('data-history-chart="'+p+'"'));
 assert(html.includes('stroke-dasharray="5 3"')&&html.includes('8.33%')&&html.includes('0.00%')&&html.includes('fill="#fff"'));
 assert(!html.includes('NaN')&&!html.includes('Infinity'));
 assert(!api.levelTournamentHistoryChart([]).includes('NaN'));
 console.log('PASS: weighted history periods, week/month boundaries, absent vs zero coverage, fixed 0–100 chart and partial archive indicators');
}

{
 const base={level:'ITF W15',gender:'women',country:'TH',surface:'CLAY',venue:'O',prize:15000,currency:'USD'};
 const a={...base,title:'Quality A',url:'https://example.test/quality-a'},b={...base,title:'Quality B',url:'https://example.test/quality-b'},u={level:'ITF W15',title:'Quality <Unknown>',url:'https://example.test/quality-u'};
 const rows=[{event:a,discipline:'singles',time:'08:00',prices:[2,3]},{event:b,discipline:'singles',time:'09:00',prices:[2,null]},{event:{...b,prize:30000},discipline:'singles',status:'cancelled',prices:[]},{event:u,status:'walkover',prices:[]}].map((r,i)=>({...r,id:'quality-'+i}));
 const groups=api.levelTournamentDetails(rows,'ITF W15'),q=api.levelTournamentQualityRows(groups);
 assert.equal(q.length,3);
 assert.equal(q[0].title,'Quality <Unknown>');assert.equal(q[0].eligible,6);assert.equal(q[0].known,0);assert.equal(q[0].pct,0);
 assert.equal(q[1].title,'Quality B');assert.equal(q[1].eligible,13);assert.equal(q[1].known,9);assert.equal(q[1].missing,4);assert.equal(q[1].prizeConflict,true);assert.equal(q[1].gap,2);
 assert.equal(q[2].pct,100);
 assert.equal(q[0].metrics.find(m=>m.key==='time').pct,null);
 const html=api.levelTournamentQualityHTML(groups);assert(html.includes('Quality &lt;Unknown&gt;')&&html.includes('69.23%')&&html.includes('100.00%')&&html.includes('เงินรางวัลขัดแย้ง'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','','',new Set([u.url]));
 const sheet=sheets[7];assert.equal(sheet.name,'เปรียบเทียบคุณภาพ');
 const selected=sheet.rows.filter(r=>r[0]==='ที่เลือก'),filtered=sheet.rows.filter(r=>r[0]==='ผลการกรอง');
 assert.equal(selected.length,7);assert.equal(filtered.length,14);assert(selected.every(r=>r[1]==='Quality <Unknown>'));
 assert.equal(selected.find(r=>r[3]==='เวลาเริ่มแข่ง')[7],'');
 assert(sheet.rows.every(r=>r.length===sheet.rows[0].length));assert(!api.levelTournamentQualityHTML([]).includes('NaN'));
 console.log('PASS: quality comparison uses eligible fields, conflicting prizes, missing-first ranking, escaped names and workbook scope');
}

{
 const base={level:'ITF W15',gender:'women',country:'TH',surface:'CLAY',venue:'O'};
 const fixture=(id,title,prize,currency,prices)=>({id,event:{...base,title,url:'https://example.test/band-'+title,prize,currency},prices,discipline:'singles',time:'08:00'});
 const rows=[fixture('p1','Band A',15000,'USD',[2,3]),fixture('p2','Band B',15001,'USD',[2,null]),fixture('p3','Band C',25000,'USD',[]),fixture('p4','Band D',25001,'USD',[2,3]),fixture('p5','Band E',15000,'EUR',[2,3]),fixture('p6','Band F',null,null,[]),fixture('p7','Band G',15000,'USD',[2,3]),fixture('p8','Band G',25000,'USD',[]),fixture('p9','Band H',1000001,'USD',[2,3])];
 const groups=api.levelTournamentDetails(rows,'ITF W15'),bands=api.levelTournamentPrizeBands(groups);
 assert.equal(groups.length,8);assert.equal(bands.length,7);
 const b=bands.find(r=>r.currency==='USD'&&r.band===1);assert.equal(b.tournaments,2);assert.equal(b.matches,2);assert.equal(b.priced,0);assert.equal(b.partial,1);assert.equal(b.noPrice,1);assert.equal(b.gap,2);
 assert.equal(bands.find(r=>r.currency==='EUR'&&r.band===0).tournaments,1);
 assert.equal(bands.find(r=>r.band===-2).matches,2);assert.equal(bands.find(r=>r.band===-1).matches,1);assert.equal(bands.find(r=>r.band===6).matches,1);
 assert.equal(bands.reduce((n,r)=>n+r.tournaments,0),8);assert.equal(bands.reduce((n,r)=>n+r.matches,0),9);assert.equal(bands.reduce((n,r)=>n+r.priced,0),5);
 const html=api.levelTournamentPrizeBandsHTML(groups);assert(html.includes('สถิติตามช่วงเงินรางวัล')&&html.includes('USD')&&html.includes('EUR')&&html.includes('เงินรางวัลขัดแย้ง')&&html.includes('ยังไม่พบยอดเงินรางวัล'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','','',new Set([rows[0].event.url]));
 assert.equal(sheets.length,10);const sheet=sheets[8];assert.equal(sheet.name,'สถิติช่วงเงินรางวัล');
 const selected=sheet.rows.filter(r=>r[0]==='ที่เลือก');assert.equal(selected.length,1);assert.equal(selected[0][1],'USD');assert.equal(selected[0][4],1);assert.equal(selected[0][8],100);
 assert(sheet.rows.every(r=>r.length===sheet.rows[0].length));assert(!api.levelTournamentPrizeBandsHTML([]).includes('NaN'));
 console.log('PASS: currency-separated prize bands, inclusive boundaries, missing/conflicting prizes, coverage and export scope');
}

{
 const base={level:'ITF W15',gender:'women',country:'TH',surface:'CLAY',venue:'O',prize:15000,currency:'USD'};
 const a={...base,title:'Complete A',url:'https://example.test/complete-a'},b={...base,title:'Gap B',url:'https://example.test/gap-b'},u={level:'ITF W15',title:'Gap C',url:'https://example.test/gap-c'};
 const rows=[{event:a,time:'08:00',discipline:'singles',prices:[2,3]},{event:b,time:'09:00',discipline:'singles',prices:[2,null]},{event:{...b,prize:30000},status:'cancelled',discipline:'singles',prices:[]},{event:u,status:'walkover',prices:[]}].map((r,i)=>({...r,id:'gap-dashboard-'+i}));
 const groups=api.levelTournamentDetails(rows,'ITF W15'),d=api.levelTournamentGapDashboard(groups);
 assert.equal(d.fields.length,7);assert.equal(d.tournaments,3);assert.equal(d.affectedTournaments,2);assert.equal(d.missingCells,10);assert.equal(d.price.perTournamentGap,3);
 const price=d.fields.find(r=>r.key==='price'),prize=d.fields.find(r=>r.key==='prize'),time=d.fields.find(r=>r.key==='time');
 assert.equal(price.eligible,4);assert.equal(price.known,1);assert.equal(price.missing,3);assert.equal(price.affected,2);
 assert.equal(prize.missing,3);assert.equal(prize.affected,2);
 assert.equal(time.eligible,2);assert.equal(time.known,2);assert.equal(time.missing,0);
 assert(d.fields.every((r,i)=>i===0||d.fields[i-1].missing>=r.missing));
 assert.equal(d.missingCells,api.levelTournamentQualityRows(groups).reduce((n,r)=>n+r.missing,0));
 const html=api.levelTournamentGapDashboardHTML(groups);assert(html.includes('ช่องที่ขาดรวม 10')&&html.includes('25.00%')&&html.includes('value="1" max="4"'));
 const sheets=api.levelTournamentExportSheets(rows,'ITF W15','2026-12-08','CLAY','','',new Set([u.url]));
 const sheet=sheets[9];assert.equal(sheet.name,'ช่องข้อมูลที่ขาด');assert.equal(sheets.length,10);
 const filtered=sheet.rows.filter(r=>r[0]==='ผลการกรอง'),selected=sheet.rows.filter(r=>r[0]==='ที่เลือก');
 assert.equal(filtered.reduce((n,r)=>n+r[4],0),4);assert.equal(selected.reduce((n,r)=>n+r[4],0),6);
 assert.equal(selected.find(r=>r[1]==='เวลาเริ่มแข่ง')[6],'');
 assert(sheet.rows.every(r=>r.length===sheet.rows[0].length));
 assert(!api.levelTournamentGapDashboardHTML([]).includes('NaN'));
 console.log('PASS: missing-field dashboard, eligible denominators, affected tournaments, priority and export scope');
}

{
 const date='2026-12-08',base={level:'ITF W15',gender:'women',country:'TH',url:'https://www.tennisexplorer.com/th-test/2026/wta-women/'};
 const fixture=(id,event,prices)=>({id,date,event,prices,discipline:'singles'});
 const a=fixture('te-1',base,[2,3]),b=fixture('te-2',{...base,country:'THA'},[2,null]),c=fixture('te-3',{...base,country:'JP'},[2,3]),d=fixture('te-4',{...base,country:'',hostName:''},[]),e=fixture('te-5',{...base,level:'ITF W50'},[2,3]),f=fixture('te-6',base,[2,3]);
 const rows=[a,{...a},b,c,d,e,f,{...f,prices:[2,null]},{...a,id:'mo-tennis-1',supplemental:true},{...a,id:'te-7',date:'2026-12-07'}];
 const result=api.levelTournamentCountryHistoryDay(date,'TH','ITF W15',rows);
 assert.equal(result.matches,2);assert.equal(result.priced,1);assert.equal(result.partial,1);assert.equal(result.noPrice,0);assert.equal(result.coverage,50);assert.equal(result.conflicts,1);
 assert.equal(api.levelTournamentCountryHistoryDay(date,'JP','ITF W15',rows).coverage,100);
 assert.equal(api.levelTournamentCountryHistoryDay(date,'','ITF W15',rows).matches,1);
 assert.equal(api.levelTournamentCountryHistoryDay(date,'TH','ITF W50',rows).matches,1);
 const missing=api.levelTournamentCountryHistoryDay('2026-12-07','TH','ITF W15',[],'missing');
 assert.equal(missing.matches,null);assert.equal(missing.coverage,null);
 const html=api.levelTournamentHistoryHTML([missing,result],'country');
 assert(html.includes('ตัด ID ขัดแย้ง 1')&&html.includes('50.00%')&&html.includes('ไม่ใช่สัญชาติผู้เล่น'));
 const ui=api.levelTournamentDetailsHTML(rows,'ITF W15');
 assert(ui.includes('data-level-country-history-load')&&ui.includes('value="__unknown__"')&&ui.includes('data-history-level="ITF W15"'));
 console.log('PASS: country historical scope, alias normalization, excluded conflicting duplicates and supplemental rows, missing-day chart states');
}

{
 const date='2026-12-08',base={level:'ITF W15',gender:'women',country:'TH',url:'https://www.tennisexplorer.com/level-test/2026/wta-women/'};
 const fixture=(id,event,prices)=>({id,date,event,prices,discipline:'singles'});
 const a=fixture('te-1',base,[2,3]),b=fixture('te-2',{...base,country:'JP'},[2,null]),c=fixture('te-3',{...base,country:''},[]),d=fixture('te-4',{...base,level:'ITF W50'},[2,3]),e=fixture('te-5',base,[2,3]);
 const rows=[a,{...a},b,c,d,e,{...e,event:{...base,level:'ITF W50'}},{...a,id:'mo-tennis-1',supplemental:true}];
 const result=api.levelTournamentLevelHistoryDay(date,'ITF W15',rows);
 assert.equal(result.matches,3);assert.equal(result.priced,1);assert.equal(result.partial,1);assert.equal(result.noPrice,1);assert.equal(result.conflicts,1);assert.equal(result.coverage,100/3);
 assert.equal(api.levelTournamentLevelHistoryDay(date,'ITF W50',rows).matches,1);
 assert.equal(api.levelTournamentLevelHistoryDay(date,'ITF W75',rows).coverage,null);
 const missing=api.levelTournamentLevelHistoryDay('2026-12-07','ITF W15',[],'missing');assert.equal(missing.matches,null);
 const html=api.levelTournamentHistoryHTML([missing,result],'level');assert(html.includes('ทุกประเทศ')&&html.includes('33.33%')&&html.includes('ตัด ID ขัดแย้ง 1'));
 const ui=api.levelTournamentDetailsHTML(rows,'ITF W15');assert(ui.includes('data-level-tier-history-load')&&ui.includes('data-history-level="ITF W15"')&&ui.includes('value="__unknown__"'));
 console.log('PASS: exact-tier historical coverage, all countries, cross-tier duplicate conflicts and archive scope');
}

{
 const date='2026-12-08',base={level:'ITF W15',gender:'women',country:'TH',url:'https://www.tennisexplorer.com/court-test/2026/wta-women/'};
 const fixture=(id,event,prices)=>({id,date,event:{...base,...event},prices,discipline:'singles'});
 const a=fixture('te-1',{surface:'HARD'},[2,3]),b=fixture('te-2',{surface:'CLAY'},[2,null]),c=fixture('te-3',{surface:'HARD',venue:'I'},[2,3]),d=fixture('te-4',{surface:'HARD',venue:'I',surfaceSource:'https://example.test/court'},[2,3]),e=fixture('te-5',{surface:'GRASS'},[]),f=fixture('te-6',{surface:'HARD'},[2,3]);
 const rows=[a,{...a},b,c,d,e,f,{...f,event:{...f.event,surface:'CLAY'}},fixture('te-7',{surface:'MIXED'},[2,3]),fixture('te-8',{surface:'HARD',level:'ITF W50'},[2,3]),{...a,id:'mo-tennis-1',supplemental:true}];
 const hard=api.levelTournamentCourtHistoryDay(date,'HARD','ITF W15',rows);
 assert.equal(hard.matches,2);assert.equal(hard.priced,2);assert.equal(hard.coverage,100);assert.equal(hard.conflicts,1);
 const clay=api.levelTournamentCourtHistoryDay(date,'CLAY','ITF W15',rows);assert.equal(clay.matches,1);assert.equal(clay.partial,1);assert.equal(clay.coverage,0);assert.equal(clay.conflicts,1);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'UNKNOWN','ITF W15',rows).matches,1);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'GRASS','ITF W15',rows).noPrice,1);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'MIXED','ITF W15',rows).matches,1);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'CARPET','ITF W15',rows).coverage,null);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'HARD','ITF W50',rows).matches,1);
 assert.equal(api.levelTournamentCourtHistoryDay(date,'HARD','ITF W15',[],'failed').matches,null);
 assert.equal(api.levelTournamentHistorySurfaceKey({surface:'toString'}),'UNKNOWN');
 const html=api.levelTournamentHistoryHTML([hard],'court');assert(html.includes('ไม่อนุมานพื้นสนามจาก Indoor / Outdoor')&&html.includes('100.00%')&&html.includes('ตัด ID ขัดแย้ง 1'));
 const ui=api.levelTournamentDetailsHTML(rows,'ITF W15');assert(ui.includes('data-level-court-history-load')&&ui.includes('data-history-court'));
 console.log('PASS: match-level historical court scope, unsourced indoor hard unknown, conflicting court IDs and absent archive');
}

{
 const day=(date,matches,priced,partial,noPrice,conflicts=0)=>({date,state:'loaded',matches,priced,coverage:matches?100*priced/matches:null,partial,noPrice,conflicts});
 const history=[day('2026-11-30',9,0,2,7),day('2026-12-01',1,1,0,0),{date:'2026-12-02',state:'missing',matches:null,priced:null,coverage:null,partial:null,noPrice:null,conflicts:0},day('2026-12-03',0,0,0,0),{date:'2026-12-04',state:'failed',matches:null,priced:null,coverage:null},day('2026-12-05',2,1,1,0,1)];
 const sheets=api.levelTournamentHistoryExportSheets(history,{scope:'court',level:'ITF W15',selection:'CLAY'});
 assert.deepEqual(Array.from(sheets,s=>s.name),['สรุป','รายวัน','รายสัปดาห์','รายเดือน']);
 const summary=Object.fromEntries(sheets[0].rows.slice(1));assert.equal(summary['ขอบเขต'],'court');assert.equal(summary['ระดับ'],'ITF W15');assert.equal(summary['ตัวเลือก'],'CLAY');assert.equal(summary['Coverage %'],16.67);assert.equal(summary['โหลดแล้ว'],4);
 const daily=sheets[1].rows;assert.equal(daily[1][4],0);assert.equal(daily[3][2],'');assert.equal(daily[4][2],0);assert.equal(daily[4][4],'');assert.equal(daily[5][4],'');assert.equal(daily[6][7],1);
 const week=sheets[2].rows[1];assert.equal(week[0],'2026-11-30');assert.equal(week[1],6);assert.equal(week[2],4);assert.equal(week[3],1);assert.equal(week[4],1);assert.equal(week[7],16.67);
 assert.equal(sheets[3].rows[1][7],0);assert.equal(sheets[3].rows[2][7],66.67);
 for(const s of sheets)assert(s.rows.every(r=>r.length===s.rows[0].length));
 const empty=api.levelTournamentHistoryExportSheets([{date:'2026-12-02',state:'missing',matches:null,priced:null,coverage:null}]);assert.equal(empty[2].rows[1][5],'');assert.equal(empty[2].rows[1][7],'');
 console.log('PASS: history export context, weighted daily/weekly/monthly rows, missing vs zero and fixed workbook widths');
}

{
 assert.equal(api.levelTournamentPriorYearEnd('2026-12-08',1),'2025-12-08');
 assert.equal(api.levelTournamentPriorYearEnd('2024-02-29',1),'2023-02-28');
 assert.equal(api.levelTournamentPriorYearEnd('2024-02-29',3),'2021-02-28');
 assert.equal(api.levelTournamentPriorYearEnd('2026-02-30',1),'');
 assert.equal(api.levelTournamentPriorYearEnd('2026-12-08',4),'');
 const day=(date,matches,priced,conflicts=0)=>({date,state:'loaded',matches,priced,coverage:matches?100*priced/matches:null,conflicts});
 const current=[day('2026-12-07',9,9),day('2026-12-08',1,0)],prior=[day('2025-12-07',3,1),day('2025-12-08',7,4)];
 const result=api.levelTournamentYearComparison(current,prior);
 assert.equal(result.comparable,true);assert.equal(result.current.coverage,90);assert.equal(result.prior.coverage,50);assert.equal(result.delta,40);
 assert.equal(api.levelTournamentYearComparison(current,[prior[0]]).delta,null);
 assert.equal(api.levelTournamentYearComparison(current,[prior[0],{date:'2025-12-08',state:'missing',matches:null,priced:null,coverage:null}]).delta,null);
 assert.equal(api.levelTournamentYearComparison(current,[day('2025-12-07',0,0),day('2025-12-08',0,0)]).delta,null);
 assert.equal(api.levelTournamentYearComparison(current,[prior[0],{...prior[1],conflicts:1}]).delta,null);
 assert.equal(api.levelTournamentYearComparison([],[]).delta,null);
 const html=api.levelTournamentYearComparisonHTML(current,prior,'ITF W15');
 assert(html.includes('+40.00 จุดเปอร์เซ็นต์')&&html.includes('90.00%')&&html.includes('50.00%')&&html.includes('2025-12-08'));
 assert(api.levelTournamentYearComparisonHTML(current,[],'ITF W15').includes('ข้อมูลไม่พอสำหรับเปรียบเทียบ'));
 const ui=api.levelTournamentDetailsHTML([{id:'year-test',event:{level:'ITF W15',title:'Year test'},prices:[2,3]}],'ITF W15');
 assert(ui.includes('data-level-year-history-load')&&ui.includes('data-history-year-offset'));
 console.log('PASS: year-over-year comparable archive windows, leap day handling, weighted coverage, missing data and conflict gates');
}
{
 const date='2026-12-08',snapshot='2026-12-08T10:00:00+07:00',ids=['te-1','te-2','te-2','mo-tennis-1'];
 const providers=Object.fromEntries(Object.entries(api.providerEvidenceFields).map(([p,fields])=>[p,Object.fromEntries(Object.keys(fields).map(k=>[k,{total:2,known:0,matchIds:[]}]))]));
 providers['TennisExplorer listing'].fixture={total:2,known:1,matchIds:['te-1']};
 providers['TennisExplorer listing'].storedPair={total:2,known:1,matchIds:['te-1']};
 const report={date,snapshotUpdatedAt:snapshot,providerEvidenceAudit:{fixtures:2,conflictingMatchIds:['te-2'],officialCrosswalkReviewed:false,providers}};
 const model=api.providerEvidenceModel(report,date,snapshot,ids);
 assert(model);assert.equal(model.fixtures,2);assert.equal(model.conflicts,1);
 assert.equal(model.rows.find(r=>r.key==='storedPair').pct,50);
 const html=api.providerEvidenceHTML(model);
 assert(html.includes('50.00%')&&html.includes('0.00%')&&html.includes('ไม่ใช่ uptime')&&html.includes('MoviOdds'));
 assert.equal(api.providerEvidenceModel(report,'2026-12-07',snapshot,ids),null);
 assert.equal(api.providerEvidenceModel(report,date,'2026-12-08T11:00:00+07:00',ids),null);
 assert.equal(api.providerEvidenceModel(report,date,snapshot,['te-1']),null);
 const bad=JSON.parse(JSON.stringify(report));
 bad.providerEvidenceAudit.providers['TennisExplorer listing'].storedPair.matchIds=['te-2'];
 assert.equal(api.providerEvidenceModel(bad,date,snapshot,ids),null);
 bad.providerEvidenceAudit.providers['TennisExplorer listing'].storedPair.matchIds=['te-1','te-1'];
 assert.equal(api.providerEvidenceModel(bad,date,snapshot,ids),null);
 const empty=JSON.parse(JSON.stringify(report));empty.providerEvidenceAudit.fixtures=0;empty.providerEvidenceAudit.conflictingMatchIds=[];
 for(const metrics of Object.values(empty.providerEvidenceAudit.providers))for(const metric of Object.values(metrics))Object.assign(metric,{total:0,known:0,matchIds:[]});
 const zero=api.providerEvidenceModel(empty,date,snapshot,[]);assert(zero&&zero.rows.every(r=>r.pct===null));
 assert(!api.providerEvidenceHTML(zero).includes('NaN'));
 assert(api.providerEvidenceHTML(null).includes('ยังไม่มีรายงาน'));
 console.log('PASS: provider dashboard exact snapshot/date, canonical ID scope, overlap and conflict guards, unknown vs zero coverage');
}

{
 const p='TennisExplorer listing',k='storedPair',model=(n,m)=>({reviewed:true,rows:[{provider:p,key:k,total:n,known:m,pct:n?100*m/n:null}]});
 const a=api.providerHistoryDay('2026-12-01',model(9,0),p,k);
 const b=api.providerHistoryDay('2026-12-02',model(1,1),p,k);
 const c=api.providerHistoryDay('2026-12-03',null,p,k,'missing');
 const d=api.providerHistoryDay('2026-12-04',null,p,k);
 const e=api.providerHistoryDay('2026-12-05',model(0,0),p,k);
 assert.equal(a.coverage,0);assert.equal(b.coverage,100);assert.equal(c.state,'missing');assert.equal(d.state,'failed');assert.equal(e.coverage,null);
 const unreviewed={reviewed:false,rows:[{provider:'ITF reviewed crosswalk',key:'prize',total:9,known:0,pct:0}]};
 assert.equal(api.providerHistoryDay('2026-12-01',unreviewed,'ITF reviewed crosswalk','prize').state,'failed');
 const html=api.providerHistoryHTML([a,b,c,d,e],p,k);
 assert(html.includes('10.00%')&&html.includes('3/5 วัน')&&html.includes('ไม่ใช่อัตราสำเร็จของ API')&&html.includes('รายสัปดาห์')&&html.includes('รายเดือน'));
 assert(!html.includes('NaN'));
 (async()=>{
  let reads=0;const history=await api.providerHistoryLoad('2026-12-07',7,p,k,{'2026-12-01':true,'2026-12-02':true,'2026-12-03':true},async date=>{reads++;if(date==='2026-12-03')throw Error('offline');return model(2,1)});
  assert.equal(reads,3);assert.equal(history.length,7);assert.equal(history[0].coverage,50);assert.equal(history[2].state,'failed');assert.equal(history[3].state,'missing');
  assert.equal((await api.providerHistoryLoad('2026-12-07',7,'invalid',k,{},async()=>{throw Error('unexpected')})).length,0);
  console.log('PASS: historical provider evidence, weighted periods, missing/unreviewed states and bounded indexed reads');
 })().catch(e=>{console.error(e);process.exitCode=1});
}

{
 const row=(id,level,prices,supplemental=false)=>({id,event:{level,title:level,url:'https://example.test/'+level},prices,supplemental});
 const a=row('te-1','ITF W15',[2,3]),b=row('te-2','ITF W50',[2,null]),c=row('te-3','ATP 250',[2,3]),d=row('te-4','ITF W15',[]),e=row('te-5','ATP 250',[2,3]);
 const rows=[a,{...a},b,c,d,e,{...e,event:{...e.event,level:'ATP 500'}},row('mo-tennis-1','ITF W15',[2,3],true),row('mo-tennis-2','ITF W15',[],true)];
 const family=api.tennisGroupCoverageComparison(rows);
 assert.equal(family.distinctIds,5);assert.equal(family.conflicts,1);assert.equal(family.total.matches,4);assert.equal(family.total.priced,2);assert.equal(family.total.coverage,50);assert.equal(family.total.gap,2);
 assert.equal(family.rows[0].key,'ITF หญิง');assert.equal(family.rows[0].matches,3);assert.equal(family.rows[0].partial,1);assert.equal(family.rows[0].noPrice,1);
 const level=api.tennisGroupCoverageComparison(rows,'canonical','level');assert.equal(level.rows.length,3);assert.equal(level.total.matches,4);assert.equal(level.rows.find(r=>r.key==='ITF W50').coverage,0);
 const mo=api.tennisGroupCoverageComparison(rows,'supplemental','family');assert.equal(mo.total.matches,2);assert.equal(mo.total.coverage,50);assert.equal(mo.conflicts,0);
 const empty=api.tennisGroupCoverageComparison([]);assert.equal(empty.total.coverage,null);assert.equal(empty.total.gap,0);
 const html=api.tennisGroupCoverageHTML(rows);assert(html.includes('50.00%')&&html.includes('ตัด ID ขัดแย้ง 1')&&html.includes('ขาดถึง 90%'));
 assert(api.tennisGroupCoverageControl(rows,'supplemental','level').includes('value="supplemental" selected'));
 console.log('PASS: family/tier coverage, distinct canonical and supplemental scopes, conflict quarantine and weighted target gaps');
}

{
 const row=(id,prices)=>({id,event:{level:'ITF W15',url:'https://example.test/w15'},prices});
 const rows=[row('te-101',[1.5,2]),row('te-102',[1.5,null]),row('te-103',[null,2]),row('te-104',[]),row('te-105',[1,Infinity])];
 const g=api.tennisGroupCoverageComparison(rows).total;
 assert.equal(g.matches,5);assert.equal(g.priced,1);assert.equal(g.partial,2);assert.equal(g.noPrice,2);
 assert.equal(g.missingA,3);assert.equal(g.missingB,3);assert.equal(g.missingValues,6);
 assert.equal(g.coverageA,40);assert.equal(g.coverageB,40);assert.equal(g.coverage,20);
 assert.equal(g.missingValues,g.partial+2*g.noPrice);
 const asymmetric=api.tennisGroupCoverageComparison([row('te-106',[1.5,null])]).total;
 assert.equal(asymmetric.coverageA,100);assert.equal(asymmetric.coverageB,0);
 const empty=api.tennisGroupCoverageComparison([]).total;
 assert.equal(empty.coverageA,null);assert.equal(empty.coverageB,null);assert.equal(empty.missingValues,0);
 const html=api.tennisGroupCoverageHTML(rows);
 assert(html.includes('Coverage A')&&html.includes('Coverage B')&&html.includes('3 / 40.00%')&&html.includes('จำนวนค่าราคาที่ขาดทั้งหมด 6'));
 console.log('PASS: per-side coverage, invalid values, asymmetric gaps and empty scope');
}

{
 const date='2026-12-03',id='te-123',a='player/a',b='player/b',source='https://www.world.tennis/en/tournament/m15-san-diego-ca/usa/2026/m-itf-usa-2026-054/';
 const registry={events:{e:{title:'Futures',eventIdentity:'unlinked_source_group'}},players:{}};
 const binding={matchId:id,participants:[a,b],localDate:date,time:'08:00',discipline:'singles',sourceMatchId:'421',title:'M15 San Diego',level:'ITF M15',gender:'men'};
 const detail={matchId:id,participants:[a,b],sourceDate:date,discipline:'singles',source:'https://www.tennisexplorer.com/match-detail/?id=123',surface:'CLAY'};
 const meta={...binding,source,startDate:'2026-11-30',endDate:'2026-12-06',prize:15000,currency:'USD'};
 const fixture=[id,'08:00','e',a,b,'completed',1,'6-2 6-2',[],null,'singles','Thailand',date,[],[],'men',{matchFields:detail,catalogueTournament:{...binding,source:'https://moviodds.com/odds?sport=tennis'},catalogueMetadata:meta}];
 const event=api.unpack(fixture,date,registry).event;
 assert.equal(event.prize,15000);assert.equal(event.prizeSource,source);assert.equal(event.surface,'CLAY');assert(!event.venue);
 fixture[16].catalogueMetadata={...meta,hostCountry:'US',hostCountrySource:source};
 assert.equal(api.unpack(fixture,date,registry).event.country,'US');
 assert.equal(api.unpack(fixture,date,registry).event.countrySource,source);
 registry.events.e.country='CA';
 assert.equal(api.unpack(fixture,date,registry).event.country,'CA');
 delete registry.events.e.country;
 fixture[16].catalogueMetadata={...meta,hostCountry:'CA',hostCountrySource:source};
 assert(!api.unpack(fixture,date,registry).event.country);

 fixture[16].catalogueMetadata={...meta,surface:'HARD'};
 assert.equal(api.unpack(fixture,date,registry).event.prize,undefined);
 console.log('PASS: reviewed prize-only metadata displayed with independent court proof, explicit conflict rejected');
 delete fixture[16].matchFields;
 const courtOnly={...binding,source,startDate:meta.startDate,endDate:meta.endDate,surface:'HARD',surfaceSource:source,venue:'I'};
 fixture[16].catalogueMetadata=courtOnly;
 const courtEvent=api.unpack(fixture,date,registry).event;
 assert.equal(courtEvent.surface,'HARD');assert.equal(courtEvent.venue,'I');assert.equal(courtEvent.surfaceSource,source);assert.equal(courtEvent.prize,undefined);
 registry.events.e.prize=25000;registry.events.e.currency='USD';registry.events.e.prizeSource='https://example.test/edition';
 const retained=api.unpack(fixture,date,registry).event;
 assert.equal(retained.prize,25000);assert.equal(retained.prizeSource,'https://example.test/edition');
 fixture[16].catalogueMetadata={...courtOnly,surface:undefined,venue:'I'};
 assert.equal(api.unpack(fixture,date,registry).event.surface,undefined);
 console.log('PASS: court-only metadata, independent archived prize and venue-only no surface inference');

}

// Simulate native HTML without the new resolver and a stalled career-high download.
(async()=>{
 const calls=[],corePaths=['daily/index.json','daily/edition-surfaces.json'];
 const mockFetch=async path=>{calls.push(path);if(/^(?:\/api\/data\/)?career-high\.json(?:\.gz)?$/.test(path))return new Promise(()=>{});if(!corePaths.includes(path))throw Error('Unexpected profile download '+path);return {ok:true,json:async()=>({dates:{},events:[]})}};
 const legacyDoc={hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null};
 const legacy={...context,window:{addEventListener(){}},document:legacyDoc,fetch:mockFetch};
 vm.createContext(legacy);vm.runInContext(source,legacy);
 assert.equal(await legacy.window.dailyTest.ensure(),true);
 assert.equal(legacy.window.dailyTest.dailyCareerHigh(highPlayer,'singles',highData,{}),null);
 assert.equal(legacy.window.dailyTest.rank({},'2026-12-08',31).includes('#31'),true);
 assert.deepEqual(calls.sort(),corePaths.slice().sort());
 const stalled={...context,window:{addEventListener(){},RallybookCareerHigh:context.window.RallybookCareerHigh},document:legacyDoc,fetch:mockFetch};
 vm.createContext(stalled);vm.runInContext(source,stalled);
 assert.equal(await stalled.window.dailyTest.ensure(),true);
 assert(calls.includes('/api/data/career-high.json.gz'));
 assert(!calls.some(p=>p.startsWith('singles-data/')||p.startsWith('doubles-data/')));
 // Successful saved profile data must survive a later failed refresh.
 let failures=false;
 const retry={...context,window:{addEventListener(){},RallybookCareerHigh:context.window.RallybookCareerHigh},document:legacyDoc,fetch:async path=>{
  if(path.endsWith('career-high.json.gz'))throw Error('compressed route not yet published');
  if(path.endsWith('career-high.json')){if(failures)throw Error('offline');if(path.startsWith('/api/data/'))return new Response('unavailable',{status:404});return new Response(JSON.stringify(highData))}
  return {ok:true,json:async()=>({dates:{},events:[]})};
 }};
 vm.createContext(retry);vm.runInContext(source,retry);
 const R=retry.window.dailyTest;
 assert.equal(await R.refreshCareerHigh(1000000),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,12);
 failures=true;
 assert.equal(await R.refreshCareerHigh(1120001),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,12);
 console.log('TENNIS_DAILY_LEGACY_HTML_AND_NONBLOCKING_PROFILE_REGRESSION passed');
})().catch(e=>{console.error(e);process.exitCode=1});

// Browser without gzip transport: recover the exact rank from plain JSON.
(async()=>{
 const calls=[],legacyDoc={hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null};
 const compact={...highData,transport:'daily-career-high-v1',combinedCoverage:{checkedAt:'2026-12-15T12:00:00Z'}};
 let stale=false;
 const env={...context,window:{addEventListener(){}},document:legacyDoc,fetch:async path=>{
  calls.push(path);
  if(path==='/api/data/career-high-daily.json')return new Response(JSON.stringify(stale?{...compact,combinedCoverage:{checkedAt:'2026-12-14T12:00:00Z'}}:compact));
  return new Response('unavailable',{status:503});
 }};
 vm.createContext(env);
 vm.runInContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),env);
 vm.runInContext(source,env);
 const R=env.window.dailyTest;
 assert.equal(await R.refreshCareerHigh(1000000),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,12);
 assert.deepEqual(calls,['/api/data/career-high.json.gz','/api/data/career-high-daily.json']);
 stale=true;
 assert.equal(await R.refreshCareerHigh(1120001),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,12);
 console.log('PASS plain JSON rank recovery and stale snapshot retention');
})().catch(e=>{console.error(e);process.exitCode=1});

// Read actual gzip bytes, not just mocked parsed JSON. A failed newer refresh must
// not silently downgrade to the retained old JSON once gzip has succeeded.
(async()=>{
 const {gzipSync}=require('node:zlib');
 const calls=[],legacyDoc={hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null};
 let fail=false;
 const fresh=JSON.parse(JSON.stringify(highData));
 fresh.players['women:123'].records.singles.rank=9;
 const gz=gzipSync(JSON.stringify(fresh));
 const env={...context,window:{addEventListener(){}},document:legacyDoc,fetch:async path=>{
  calls.push(path);
  if(path.endsWith('career-high.json.gz'))return fail?new Response('unavailable',{status:503}):new Response(gz);
  if(path.endsWith('career-high.json'))return new Response(JSON.stringify(highData));
  throw Error('Unexpected fixture request '+path);
 }};
 vm.createContext(env);
 vm.runInContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),env);
 vm.runInContext(source,env);
 const R=env.window.dailyTest;
 assert.equal(await R.refreshCareerHigh(1000000),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,9);
 assert.deepEqual(calls,['/api/data/career-high.json.gz']);
 fail=true;
 assert.equal(await R.refreshCareerHigh(1120001),true);
 assert.equal(R.dailyCareerHigh(highPlayer,'singles').rank,9);
 assert.deepEqual(calls,['/api/data/career-high.json.gz','/api/data/career-high.json.gz','/api/data/career-high-daily.json','career-high.json.gz']);
 assert(R.rank({},'2026-12-08',31).includes('#31'));
 console.log('PASS actual gzip Career High decode, no stale JSON downgrade, retained rank, original match rank');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 const improved={...highData,explorerPlayers:{[highUrl]:{...highData.explorerPlayers[highUrl],records:{singles:{rank:9,checkedAt:'2026-12-10'}}}}};
 const r=context.window.RallybookCareerHigh.resolve(highPlayer,'singles',improved);
 assert.equal(r.rank,9);assert.equal(r.checkedAt,'2026-12-10');
 assert.equal(api.rank({},'2026-12-08',31).includes('#31'),true);
 assert(source.includes('class="daily-career-high-number" style="color:#1555b6'));
 console.log('PASS blue career-high styling and improved verified profile rank without normal A/B changes');
}

{
 const report=api.dailyCareerHighCoverage(covRows,highData,highIndex);
 assert.equal(report.total.targetSlots,8);
 assert.equal(report.total.confirmedShortfall,5);
 assert.equal(report.total.availableShortfall,5);
 assert.equal(report.byDiscipline.find(x=>x.label==='doubles').targetSlots,4);
 const archive=api.dailyCareerHighCoverage([covRows[1]],archiveOnly,{});
 assert.equal(archive.total.confirmedShortfall,4);
 assert.equal(archive.total.availableShortfall,2);
 const empty=api.dailyCareerHighCoverage([],highData,highIndex).total;
 assert.equal(empty.targetSlots,0);assert.equal(empty.confirmedShortfall,0);
 const html=api.dailyCareerHighCoverageHTML(report);
 assert(html.includes('ขาดอีก 5 ช่องเพื่อถึง 90% ที่ยืนยัน'));
 assert(html.includes('ขาดจากเป้าหมายรวมคลัง'));
 console.log('PASS distinct confirmed and available 90% target shortfalls');
}

// Performance regression: unrelated datasets must not delay daily fixtures.
(async()=>{
 const requested=[];let finishDay;const finishOverlay=[];
 const day='2026-12-10';
 const dayPath='daily/dates/'+day+'.json.gz';
 const fixture={date:day,matches:[],players:{},events:{}};
 const delayed={...context,TextEncoder,window:{addEventListener(){},RallybookHubCore:{get(path){requested.push(path);return new Promise(resolve=>{finishOverlay.push(resolve)})}}},document:{hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null},fetch:async path=>{
  requested.push(path);
  if(path===dayPath)return new Promise(resolve=>{finishDay=()=>resolve({ok:true,arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify(fixture)).buffer})});
  if(path==='daily/upcoming.json'||path==='daily/tournaments.json')return new Promise(()=>{});
  return {ok:true,json:async()=>({dates:{},events:[]})};
 }};
 vm.createContext(delayed);vm.runInContext(source,delayed);
 const R=delayed.window.dailyTest;await R.ensure();
 assert(!requested.includes('daily/upcoming.json')&&!requested.includes('daily/tournaments.json'));
 const pending=R.fetchDailyInputs(day,true);
 await Promise.resolve();
 assert(requested.includes(dayPath)&&requested.includes('moviodds-daily/tennis/'+day+'.json.gz')&&requested.includes('live-tennis-daily/tennis/'+day+'.json.gz'));
 assert.equal(finishOverlay.length,2);for(const resolve of finishOverlay)resolve(null);finishDay();
 const [data,overlay]=await pending;assert.equal(data.date,day);assert.deepEqual(Array.from(overlay),[null,null]);
 assert.equal(requested.filter(p=>p===dayPath).length,1);
 console.log('PASS fast Daily: unrelated assets excluded; exact-day shard and overlay requested in parallel');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 const rows=[{id:'te-1',event:{title:'ITF 10',url:'https://example.test/10',level:'ITF W15'},time:'10:00'},{id:'te-2',event:{title:'ITF 2',url:'https://example.test/2',level:'ITF W15'},time:'10:00'}];
 assert.equal(api.sortDaily(rows,'tournament')[0].id,'te-2');
 assert.equal(api.sortDaily(rows,'time')[0].id,'te-2');
 assert(api.needsDailySummary(null,rows,{}));
 assert(!api.needsDailySummary(rows,rows,{}));
 assert(api.needsDailySummary(rows,rows,null));
 assert(api.needsDailySummary(rows,rows.slice(),{}));
 // A filter change reads each DOM control once, not once per row.
 const oldGet=context.document.getElementById;let reads=0;
 context.document.getElementById=id=>{if(id.startsWith('daily-'))reads++;return oldGet(id)};
 try{assert.equal(api.filterRows(Array.from({length:500},()=>rows[0])).length,500);assert.equal(reads,6);}
 finally{context.document.getElementById=oldGet;}
 console.log('PASS fast Daily rendering: numeric sort, single filter reads and reuse of unchanged tournament summary');
}

(async()=>{
 let finishOverlay;const seen=[];
 const primary={matches:[['te-1']]};
 const requests={primary:Promise.resolve(primary),overlay:new Promise(resolve=>{finishOverlay=resolve})};
 const pending=api.progressivelyLoadDaily(requests,true,(data,extra,complete)=>seen.push({data,extra,complete}),()=>true);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(seen.length,1);assert.equal(seen[0].complete,false);assert.equal(seen[0].data,primary);
 finishOverlay({matches:[{id:'mo-tennis-2'}]});
 await pending;assert.equal(seen.length,2);assert.equal(seen[1].complete,true);
 let current=true,release;const canceled=[];
 const stale=api.progressivelyLoadDaily({primary:Promise.resolve(primary),overlay:new Promise(resolve=>{release=resolve})},true,(d,e,c)=>canceled.push(c),()=>current);
 await new Promise(resolve=>setImmediate(resolve));current=false;release(null);await stale;assert.deepEqual(canceled,[false]);
 const supplementalOnly=[];
 await api.progressivelyLoadDaily({primary:Promise.resolve({matches:[]}),overlay:Promise.resolve({matches:[]})},false,(d,e,c)=>supplementalOnly.push(c),()=>true);
 assert.deepEqual(supplementalOnly,[true]);
 console.log('PASS progressive primary paint, completed overlay, date switch isolation, supplemental-only date');
})().catch(e=>{console.error(e);process.exitCode=1});

(async()=>{
 const day='2026-12-10',path='daily/dates/'+day+'.json.gz',calls=[];
 let releaseSurface,releaseDay;
 const data={date:day,matches:[],events:{},players:{}};
 const slow={...context,TextEncoder,window:{addEventListener(){}},document:{hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null},fetch:async url=>{
  calls.push(url);
  if(url==='daily/index.json')return {ok:true,json:async()=>({dates:{[day]:{matches:1}}})};
  if(url==='daily/upcoming-registry.json')throw Error('Registry must not block Daily');
  if(url==='daily/edition-surfaces.json')return new Promise(resolve=>{releaseSurface=()=>resolve({ok:true,json:async()=>({})})});
  if(url===path)return new Promise(resolve=>{releaseDay=()=>resolve({ok:true,arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify(data)).buffer})});
  throw Error('unexpected '+url);
 }};
 vm.createContext(slow);vm.runInContext(source,slow);
 const R=slow.window.dailyTest;
 const init=R.ensure(day);
 await new Promise(resolve=>setImmediate(resolve));
 assert(calls.includes(path),'Date shard must start while surfaces are still pending');
 assert(!calls.includes('daily/upcoming-registry.json'));
 releaseDay();releaseSurface();await init;
 const [doc]=await R.fetchDailyInputs(day,true);
 assert.equal(doc.date,day);assert.equal(calls.filter(x=>x===path).length,1);
 console.log('PASS initial exact-date prefetch: overlaps metadata and reuses one shard transfer');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 assert(api.dailyAutoRefreshDue(1000,null));
 assert(!api.dailyAutoRefreshDue(120999,1000));
 assert(api.dailyAutoRefreshDue(121000,1000));
 assert(api.dailyAutoRefreshDue(999,1000));
 const core={id:'te-1'},extra={id:'mo-tennis-2',supplemental:true,date:'2026-12-10',prices:[1.5,2.5]};
 assert.equal(api.dailySupplementSignature([core,extra]),api.dailySupplementSignature([extra]));
 assert.notEqual(api.dailySupplementSignature([extra]),api.dailySupplementSignature([{...extra,prices:[1.6,2.4]}]));
 assert.notEqual(api.dailySupplementSignature([extra]),api.dailySupplementSignature([]));
 console.log('PASS automatic refresh coalescing and independent supplemental changes');
}

{
 const rows=[{a:{name:'A'},b:{name:'B'}},{supplemental:true},{a:{members:[{name:'C'},{name:'D'}]},b:{members:[{name:'E'},{name:'F'}]}}];
 const slot=(i,side)=>({dataset:{dailyHighRow:String(i),dailyHighSide:side}});
 const slots=[slot(0,'a'),slot(0,'b'),slot(2,'a'),slot(2,'b')];
 const plan=api.careerHighPatchPlan(rows,slots);
 assert.equal(plan.length,4);assert.equal(plan[2].row,rows[2]);assert.equal(plan[2].side,'a');
 assert.equal(api.careerHighPatchPlan(rows,slots.slice(1)),null);
 assert.equal(api.careerHighPatchPlan(rows,[slots[0],slots[0],slots[2],slots[3]]),null);
 assert.equal(api.careerHighPatchPlan(rows,[slots[0],slot(1,'b'),slots[2],slots[3]]),null);
 assert.equal(api.careerHighPatchPlan(rows,[slots[0],slot(999,'b'),slots[2],slots[3]]),null);
 console.log('PASS career high partial DOM patch plan: exact sides, doubles, supplemental exclusion, stale nodes rejected');
}

{
 assert.equal(api.dailyFetchPriority('daily/index.json'),'high');
 assert.equal(api.dailyFetchPriority('daily/dates/2026-12-10.json'),'high');
 assert.equal(api.dailyFetchPriority('career-high.json.gz'),'low');
 assert.equal(api.dailyFetchPriority('daily/edition-surfaces.json'),'auto');
}
(async()=>{
 const day='2026-12-10',path='daily/dates/'+day+'.json.gz',calls=[];
 let release;
 const slow={...context,TextEncoder,window:{addEventListener(){},RallybookCareerHigh:context.window.RallybookCareerHigh},document:{hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null},fetch:async (url,options)=>{
  calls.push({url,priority:options.priority});
  if(url===path)return new Promise(resolve=>{release=()=>resolve({ok:true,arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify({date:day,matches:[]})).buffer})});
  if(url==='daily/index.json')return {ok:true,json:async()=>({dates:{[day]:{matches:1}}})};
  if(url==='daily/edition-surfaces.json')return {ok:true,json:async()=>({})};
  if(url.endsWith('career-high.json.gz'))return new Promise(()=>{});
  throw Error('unexpected '+url);
 }};
 vm.createContext(slow);vm.runInContext(source,slow);
 await slow.window.dailyTest.ensure(day);
 assert(calls.some(x=>x.url===path&&x.priority==='high'));
 assert(!calls.some(x=>x.url.includes('career-high.')));
 release();await new Promise(resolve=>setImmediate(resolve));
 assert(calls.some(x=>x.url==='/api/data/career-high.json.gz'&&x.priority==='auto'));
 console.log('PASS Daily priority transport: saved profile download waits for exact-day shard');
})().catch(e=>{console.error(e);process.exitCode=1});

(async()=>{
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const path='daily/dates/'+today+'.json.gz';
 const calls=[];let releaseIndex,releaseDay;
 const doc={date:today,matches:[],events:{},players:{}};
 const env={...context,TextEncoder,window:{addEventListener(){}},document:{hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null},fetch:async url=>{
  calls.push(url);
  if(url==='daily/index.json')return new Promise(resolve=>{releaseIndex=listed=>resolve({ok:true,json:async()=>({dates:listed?{[today]:{matches:0}}:{}})})});
  if(url===path)return new Promise(resolve=>{releaseDay=()=>resolve({ok:true,arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify(doc)).buffer})});
  if(url==='daily/edition-surfaces.json')return {ok:true,json:async()=>({})};
  throw Error('unexpected '+url);
 }};
 vm.createContext(env);vm.runInContext(source,env);
 const R=env.window.dailyTest,init=R.ensure(today);
 await new Promise(resolve=>setImmediate(resolve));
 assert(!calls.includes(path),'Missing archive files must not be requested speculatively');
 releaseIndex(true);await init;
 assert(calls.includes(path),'Start an indexed day immediately');
 releaseDay();
 const [data]=await R.fetchDailyInputs(today,true);
 assert.equal(data.date,today);assert.equal(calls.filter(x=>x===path).length,1);
 // A new .net day has no archive. Never request an absent legacy file.
 calls.length=0;
 const env2={...env,window:{addEventListener(){}}};
 vm.createContext(env2);vm.runInContext(source,env2);
 const S=env2.window.dailyTest,missing=S.ensure(today);
 await new Promise(resolve=>setImmediate(resolve));
 releaseIndex(false);await missing;
 const [empty]=await S.fetchDailyInputs(today,false);
 assert.equal(empty.matches.length,0);assert.equal(empty.date,undefined);
 assert(!calls.includes(path));
 console.log('PASS current-day lookups avoid missing archive shards and reuse indexed data');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 const mk=(id,level,key,title)=>({id,event:{level,groupKey:key,title,gender:level.includes(' W')?'women':'men'},prices:[1.5,2],status:'scheduled',a:{name:'A'},b:{name:'B'}});
 const rows=[mk('te-10001','ITF M25','a','M25 Alpha'),mk('te-10002','ITF M25','a','M25 Alpha'),mk('te-10003','ITF M25','b','M25 Beta'),mk('te-10004','ITF M15','c','M15 Gamma'),mk('te-10005','ITF W15','d','W15 Delta'),mk('te-10006','ATP 250','e','ATP Epsilon')];
 const counts=Object.fromEntries(api.dailyLevelSummary(rows));
 assert.equal(counts['ITF M25'].tournaments,2);assert.equal(counts['ITF M25'].matches,3);
 assert.equal(counts['ITF M15'].tournaments,1);assert.equal(api.levelTournamentDetails(rows,'ITF M25').length,2);
 assert.equal(Object.fromEntries(api.dailyLevelSummary([mk('te-10007','ITF M25','new','New day')]))['ITF M25'].tournaments,1);
 let html='',buttons=[],detailRows=[],viewButtons=[],familyButtons=[],tournamentButtons=[],itfButtons=[],drawCount=0,scrollCount=0;
 const select={options:[],value:'',add(o){this.options.push(o)}};
 const panel={get innerHTML(){return html},set innerHTML(v){
  html=v;buttons=[...v.matchAll(/<button type="button" data-level="([^"]+)"/g)].map(m=>({dataset:{level:m[1]},setAttribute(){}}));
  detailRows=[...v.matchAll(/<tr data-summary-level="([^"]+)" ([^>]*)>/g)].map(m=>({dataset:{summaryLevel:m[1]},hidden:m[2].includes('hidden'),style:{}}));
  viewButtons=[...v.matchAll(/data-level-view="([^"]+)"/g)].map(m=>({dataset:{levelView:m[1]}}));
  familyButtons=[...v.matchAll(/data-family-view="([^"]+)"/g)].map(m=>({dataset:{familyView:m[1]}}));
  tournamentButtons=[...v.matchAll(/<button type="button" data-level-tournament="([^"]+)" data-tournament-level="([^"]+)"/g)].map(m=>({dataset:{levelTournament:m[1],tournamentLevel:m[2]}}));
  itfButtons=v.includes('data-itf-view')?[{}]:[];
 },querySelector(q){return q==='[data-level-clear]'?{}:null},querySelectorAll(q){
  return q==='[data-level]'?buttons:q==='[data-summary-level]'?detailRows:q==='[data-summary-level]:not([hidden])'?detailRows.filter(x=>!x.hidden):q==='[data-level-view]'?viewButtons:q==='[data-family-view]'?familyButtons:q==='[data-level-tournament]'?tournamentButtons:q==='[data-itf-view]'?itfButtons:[];
 }};
 const el=id=>id==='daily-level-summary'?panel:id==='daily-level'?select:id==='daily-counts'||id==='daily-results'?{scrollIntoView(){scrollCount++}}:null;
 const harness=new Function('$','value','lastRows','dailyLevelSummary','tennisLevelGroups','levelLabel','levelMatches','levelTournamentDetailsHTML','tennisGroupCoverageControl','esc','eventOptions','drawDaily','Option',
  'let selectedEvents=null,levelTournamentDraftDate="",levelTournamentDrafts=new Map();'+api.renderLevelSummary.toString()+';return {render:renderLevelSummary,selection:()=>selectedEvents,setRows:r=>{lastRows=r}};'
 )(el,()=> '2026-12-12',rows,api.dailyLevelSummary,api.tennisLevelGroups,api.levelLabel,api.levelMatches,api.levelTournamentDetailsHTML,()=>'',String,()=>{},()=>{drawCount++},function(label,value){this.value=value});
 harness.render();assert(html.includes('<th>ทัวร์นาเมนต์</th>'));assert(html.includes('4 ทัวร์นาเมนต์ · 5 Match'));assert(!html.includes('M25 Alpha'));
 buttons.find(b=>b.dataset.level==='ITF M25').onclick();
 assert(html.includes('M25 Alpha')&&html.includes('M25 Beta'),'opening a collapsed tier must render tournament names immediately even with cached daily summary');
 assert.equal(select.value,'exact:ITF M25');assert.equal(drawCount,1);
 tournamentButtons.find(b=>b.dataset.levelTournament==='b').onclick();assert.equal(select.value,'exact:ITF M25');assert(harness.selection().has('b'));
 viewButtons.find(b=>b.dataset.levelView==='ITF M15').onclick();assert.equal(select.value,'exact:ITF M15');assert.equal(harness.selection(),null);
 familyButtons.find(b=>b.dataset.familyView==='ITF ชาย').onclick();assert.equal(select.value,'family:ITF ชาย');
 itfButtons[0].onclick();assert.equal(select.value,'ITF');assert.equal(harness.selection(),null);assert(scrollCount>=3);
 assert.equal(rows.filter(r=>api.levelMatches(r.event.level,select.value)).length,5);
 harness.setRows([mk('te-10007','ITF M25','new','New day')]);harness.render();assert(html.includes('1 ทัวร์นาเมนต์ · 1 Match'));assert(!html.includes('M25 Alpha'));
 console.log('PASS: tier tournament counts, lazy expansion with cached summary, tournament/tier/family/ITF match buttons, new-day counts');
}


(async()=>{
 const day='2026-12-10',path='daily/dates/'+day+'.json.gz',calls=[];
 let releaseSurface,releaseDay;
 const doc={date:day,matches:[],events:{},players:{}};
 const latest={dates:{[day]:{matches:0}},updatedAt:'2026-12-10T10:00:00+07:00'};
 const env={...context,TextEncoder,window:{addEventListener(){}},
  document:{hidden:false,getElementById:id=>id==='section-select'?{value:'history'}:null},
  fetch:async url=>{
   calls.push(url);
   if(url==='daily/index.json')throw Error('Index must not be downloaded again');
   if(url==='daily/edition-surfaces.json')return new Promise(resolve=>{releaseSurface=()=>resolve({ok:true,json:async()=>({})})});
   if(url===path)return new Promise(resolve=>{releaseDay=()=>resolve({ok:true,arrayBuffer:async()=>new TextEncoder().encode(JSON.stringify(doc)).buffer})});
   throw Error('unexpected '+url);
  }};
 vm.createContext(env);vm.runInContext(source,env);
 const R=env.window.dailyTest,init=R.ensure(day,latest);
 await new Promise(resolve=>setImmediate(resolve));
 assert(calls.includes(path)&&calls.includes('daily/edition-surfaces.json'));
 assert(!calls.includes('daily/index.json'));
 releaseDay();releaseSurface();await init;
 const [data]=await R.fetchDailyInputs(day,true);
 assert.equal(data.date,day);
 assert.equal(calls.filter(x=>x===path).length,1);
 assert.equal(calls.filter(x=>x==='daily/index.json').length,0);
 console.log('PASS V2.13: reuse already verified index, parallel shard fetch and single transfer');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 const date='2026-12-15',stamp='2026-12-15T10:00:00+07:00',now=Date.parse('2026-12-15T10:30:00+07:00');
 const board={updatedAt:stamp,matches:[['te-1'],['te-2']]};
 const idx={lastSuccessAt:stamp,verifiedThrough:date,currentSourceState:'verified'};
 const report={auditState:'checked',generatedAt:stamp,fixtureSourceUpdatedAt:stamp,days:[{date,state:'checked',matches:2,snapshotUpdatedAt:stamp,
 columns:{priceAB:{state:'below_target',known:1,eligible:2,pct:50,shortfall90:1}},
 beforeAfter:{columns:{priceAB:{state:'comparable',deltaPercentagePoints:0,regressed:1}}},
 persistentColumnGaps:{priceAB:{thresholdCounts:{'24':1}}},dataQualityVerification:{state:'valid'}}]};
 const model=api.dailySourceHealthModel(report,date,board,idx,now);
 assert.equal(model.state,'fresh');assert.equal(model.columns[0].persistent24,1);
 assert.equal(model.columns[0].delta,0);assert(api.dailySourceHealthHTML(model).includes('50.00%'));
 assert.equal(api.dailySourceHealthModel(report,date,board,idx,now+3600000).state,'stale');
 assert.equal(api.dailySourceHealthModel(report,date,board,{...idx,currentSourceState:'retained_unverified'},now).state,'stale');
 assert.equal(api.dailySourceHealthModel(report,date,{...board,updatedAt:'different'},idx,now).state,'unavailable');
 assert.equal(api.dailySourceHealthModel(report,date,{...board,matches:[]},idx,now).state,'unavailable');
 assert.equal(api.dailySourceHealthModel(report,'2026-12-16',board,idx,now).state,'unavailable');
 assert(label({...idx,dates:{},currentSourceState:'retained_unverified'},now).includes('รอบล่าสุดยังไม่ยืนยันต้นทาง'));
 console.log('PASS V2.14 source health: exact snapshot, stale source, zero delta and date isolation');
}

// The two data sources keep distinct match IDs. A player link uses the same
// edition roster, never the supplement's match number or a fuzzy global name.
{
 const day='2026-12-20', week='2026-12-14', url='https://www.tennisexplorer.com/test-open/2026/atp-men/';
 const profile=slug=>'https://www.tennisexplorer.com/player/'+slug+'/';
 const fixture={id:'lta-tennis-999',start:day+'T18:00:00Z',competition:'Test Open (France)',a:'John Test',b:'Mike Other',gender:'men',surface:'hard',status:'scheduled',prices:[1.4,2.5]};
 const row=api.supplementalTennisRow(fixture,day,'LiveTennisAPI');
 const shard={date:'2026-12-16',events:{e:{url,title:'Test Open challenger',gender:'men',country:'FR',prize:63000,currency:'USD',prizeSource:url,level:'Challenger'}},
  players:{a:{url:profile('test'),name:'John Test',gender:'men'},b:{url:profile('other'),name:'Mike Other',gender:'men'}},
  matches:[['te-10','12:00','e','a','b','completed',1,'6-0 6-0',[1.2,3.4],'F','singles']]};
 const pub={'men-singles':{date:week,gender:'men',discipline:'singles',complete:true,source:'https://www.tennisexplorer.com/ranking/atp-men/?date='+week+'&t=singles',players:{[profile('test')]:{rank:25}}}};
 const wta={provider:'WTA Official',positiveOnly:true,complete:false,date:week,gender:'women',discipline:'singles',
  source:'https://api.wtatennis.com/tennis/players/ranked?page=0&pageSize=100&type=rankSingles&sort=asc&metric=SINGLES',
  players:{[profile('example')]:{officialId:7,rank:22}}};
 const bound={url:profile('example')},lookup=(side,entry=wta,draw='singles')=>api.officialSupplementRank(side,entry,week,day,'women',draw);
 assert.equal(lookup(bound).weeklyRank,22);
 assert.equal(lookup({name:'Example'}).weeklyRank,undefined);
 assert.equal(lookup(bound,wta,'doubles').weeklyRank,undefined);
 assert.equal(lookup(bound,{...wta,date:'2026-12-21'}).weeklyRank,undefined);
 assert.equal(lookup({...bound,weeklyRank:13}).weeklyRank,13);
 const enrich=(r=row, d=shard, rank=pub)=>api.enrichSupplementRows([r],[d],[],rank,day)[0];
 const good=enrich(),html=api.supplementalTennisCells(good);
 assert.equal(good.a.url,profile('test'));assert.equal(good.b.url,profile('other'));
 assert.equal(good.a.weeklyRank,25);assert.equal(good.b.weeklyRank,null);
 assert.equal(good.event.prize,63000);assert.equal(good.event.country,'FR');
 assert.equal(good.id,fixture.id);assert.equal(good.winner,null);assert(good.prices.every(v=>v==null));
 assert.equal((html.match(/data-daily-profile/g)||[]).length,2);
 assert(html.includes('/player.html?source=')&&html.includes('ประกาศ '+week));
 assert(!html.includes('6-0 6-0')&&!html.includes('match.html?')&&!html.includes('3.40'));
 assert.equal(enrich(row,{...shard,date:'2026-12-13'}).a.url,undefined);
 assert.equal(enrich(row,{...shard,events:{e:{...shard.events.e,country:'IT'}}}).a.url,undefined);
 assert.equal(enrich(row,shard,{'men-singles':{...pub['men-singles'],complete:false}}).a.weeklyRank,null);
 assert.equal(enrich(row,{...shard,players:{...shard.players,c:{url:profile('test-2'),name:'John Test',gender:'men'}},
  matches:[...shard.matches,['te-11','12:00','e','c','b','completed',2,'6-0 6-0',[],'F','singles']]}).a.url,undefined);
 const tournament=api.supplementalTennisRow({...fixture,competition:'Test Open (France) - Qualification',isQualifying:false,roundCode:'SF'},day,'LiveTennisAPI');
 assert.equal(tournament.round,'รอบคัดเลือก');
 console.log('PASS retained same-edition profile identity, dated ranks, prize and match-source isolation');
}

{
 const day='2026-12-19', stamp=day+'T04:00:00Z';
 const untimed=api.supplementalTennisRow({id:'lta-tennis-fixture-17',competition:'Exact open',gender:'women',status:'unconfirmed',
  a:'A One',b:'B Two',start:null,time:null,dateBasis:'provider_event_date',checkedAt:stamp},day,'LiveTennisAPI');
 assert(api.supplementalTennisCells(untimed).includes('วันที่ตามต้นทาง'));
 const native=api.supplementalTennisRow({id:'lta-tennis-19',competition:'Exact open',gender:'women',status:'completed',
  a:'A One',b:'B Two',start:day+'T03:00:00Z',time:'10:00',checkedAt:stamp,
  matchFields:{draw:'singles',tier:'wta_125',surface:'hard',indoor:true,observedAt:stamp,ranks:[{rank:29,checkedAt:stamp},null]}},day,'LiveTennisAPI');
 assert.equal(native.event.level,'WTA 125');assert.equal(native.event.venue,'I');assert.equal(native.a.providerRank.rank,29);
 assert(api.supplementalTennisCells(native).includes('อันดับเดี่ยวที่ LiveTennisAPI'));
 const coverage=api.liveDailyFieldCoverage([untimed,native,{...native,provider:'MoviOdds'}]);
 const by=Object.fromEntries(coverage.rows.map(x=>[x.label,[x.shown,x.eligible]]));
 assert.equal(coverage.fixtures,2);
 assert.equal(JSON.stringify(by['วันและเวลาไทย']),'[1,2]');
 assert.equal(JSON.stringify(by['อันดับ A']),'[1,2]');
 assert.equal(JSON.stringify(by['ราคา A']),'[0,2]');
 assert.equal(JSON.stringify(by['ผลจบพร้อมสกอร์']),'[0,1]');
 assert.equal(JSON.stringify(api.liveDailyFieldCoverage([untimed]).rows.find(x=>x.label==='สกอร์รายเซต').eligible),'0');
 assert(api.liveDailyFieldCoverageHTML([native]).includes('ความครบของคอลัมน์'));
 console.log('PASS Tennis Daily exact native rank/venue and coverage eligibility, unknown prices, date-only fixture');
}

{
 const day='2026-12-19', at='2026-12-19T05:00:00Z', start='2026-12-19T10:00:00Z';
 const source='https://moviodds.com/odds?sport=tennis';
 const fixture={id:'lta-tennis-42',a:'Jana One',b:'Rina Two',competition:'W15 Hua Hin 2',gender:'women',start,status:'scheduled',time:'17:00',checkedAt:at};
 const proof={provider:'MoviOdds',source,market:'match_winner',phase:'source_display',sameBookmaker:true,checkedAt:at,sides:[{price:2.2,bookmaker:'bet365'},{price:1.8,bookmaker:'bet365'}]};
 const market={id:'mo-tennis-123-test',a:fixture.b,b:fixture.a,competition:'W15 Hua Hin 2 WS',start,status:'scheduled',time:'17:00',checkedAt:at,prices:[2.2,1.8],priceInfo:proof};
 const mk=(v,p)=>api.supplementalTennisRow(v,day,p);
 const bind=(f=fixture,m=market)=>api.bindTennisWinnerPrices([mk(f,'LiveTennisAPI'),mk(m)],Date.parse('2026-12-19T06:00:00Z'));
 const open=mk({...fixture,a:'J. One',b:'R. Two',competition:'Open'},'LiveTennisAPI');
 const ticket=mk({...market,competition:'Open'});
 const roster={byId:{one:'women',two:'women'},byName:{'jana one':'one','rina two':'two'},cards:{one:{name:'Jana One'},two:{name:'Rina Two'}},
  fixtures:{[day+'|'+fixture.id]:{date:day,start,a:'J. One',b:'R. Two',gender:'women',title:'Open',ids:['one','two']}}};
 const joined=(r=ticket,dir=roster,extra=[])=>api.bindTennisWinnerPrices([open,r,...extra],Date.parse(at),dir);
 assert.equal(joined().length,1);
 assert.deepEqual(Array.from(joined()[0].prices),[1.8,2.2]);
 assert.equal(joined(ticket,{...roster,byName:{'jana one':null,'rina two':'two'}}).length,2);
 assert.equal(joined(ticket,{...roster,byId:{one:'men',two:'women'}}).length,2);
 assert.equal(joined({...ticket,event:{...ticket.event,title:'Other'}}).length,2);
 assert.equal(joined({...ticket,start:'2026-12-19T10:01:00Z'}).length,2);
 assert.equal(joined(ticket,roster,[{...ticket,id:'mo-tennis-other'}]).length,3);
 const linked=bind();assert.equal(linked.length,1);assert.deepEqual(Array.from(linked[0].prices),[1.8,2.2]);
 assert(api.supplementalTennisCells(linked[0]).includes('ราคาเก็บก่อนแข่ง · bet365 / MoviOdds'));
 const coverage=api.liveDailyFieldCoverage(linked);
 assert.equal(coverage.rows.find(r=>r.label==='ราคา A').shown,1);
 for(const m of [
  {...market,a:'Other Player'}, {...market,competition:'W15 Hua Hin 3 WS'}, {...market,competition:'W25 Hua Hin 2 WS'},
  {...market,competition:'W15 Hua Hin 2 WD'}, {...market,start:'2026-12-19T10:01:00Z'}, {...market,prices:[null,1.8]},
  {...market,priceInfo:{...proof,checkedAt:start}}, {...market,priceInfo:{...proof,source:'https://malformed.test'}},
  {...market,priceInfo:{...proof,phase:'live'}}
 ])assert.equal(bind(fixture,m).length,2);
 for(const f of [{...fixture,id:'lta-tennis-fixture-42'},{...fixture,competition:'W15 Hua Hin 2 - Qualification'},{...fixture,status:'cancelled'},{...fixture,a:'J. One'}])assert.equal(bind(f).length,2);
 assert.equal(api.bindTennisWinnerPrices([mk(fixture,'LiveTennisAPI'),mk(market),mk({...market,id:'mo-tennis-duplicate'})]).length,3);
 const draw={...fixture,competition:'W15 Hua Hin 2 (Thailand)',isQualifying:true,roundLabel:'Qualifying: round of 32',matchFields:{tier:'itf_w15',draw:'singles'}};
 const slip={...market,sourceSignature:{home:market.a,away:market.b,league:market.competition,kickoffUtc:start}};
 const paired=bind(draw,slip);
 assert.equal(paired.length,1);
 assert.deepEqual(Array.from(paired[0].prices),[1.8,2.2]);
 assert.equal(paired[0].round,draw.roundLabel);
 assert(api.supplementalTennisCells(paired[0]).includes('id='+market.id));
 assert.equal(bind(draw,market).length,2);
 for(const patch of [{isQualifying:false},{roundCode:'F'},{time:'16:59'},{sourceSignature:{...slip.sourceSignature,away:'Other Player'}},
  {priceInfo:{...proof,checkedAt:start}},{a:'R. Two'},{gender:'men'}]){
  assert.equal(bind(draw,{...slip,...patch}).length,2,JSON.stringify(patch));
 }
 for(const patch of [{matchFields:null},{matchFields:{tier:'itf_w35',draw:'singles'}},{retained:true},
   {competition:'W15 Hua Hin 3 (Thailand)'},{time:'17:30'},{roundLabel:''},{gender:'men'}]){
  assert.equal(bind({...draw,...patch},slip).length,2,JSON.stringify(patch));
 }
 const stored={...draw,matchEndpoint:'upcoming',retained:true,status:'unconfirmed',
  matchFields:{...draw.matchFields,binding:'d'.repeat(64),observedAt:at}};
 const replayed=bind(stored,slip);
 assert.equal(replayed.length,1);
 assert.deepEqual(Array.from(replayed[0].prices),[1.8,2.2]);
 assert.equal(replayed[0].status,'unconfirmed');
 assert.equal(replayed[0].verification.checkedAt,at);
 const shown=api.supplementalTennisCells(replayed[0]);
 assert(shown.includes('data-last-tennis-state')&&shown.includes('สถานะเดิม · อยู่ในตารางรอแข่ง ณ'));
 assert.equal(api.liveDailyFieldCoverage(replayed).rows.find(r=>r.label==='สถานะ').shown,0);
 const previousLive={...stored,matchEndpoint:'live',checkedAt:start,matchFields:{...stored.matchFields,observedAt:start}};
 assert(api.supplementalTennisCells(mk(previousLive,'LiveTennisAPI')).includes('สถานะเดิม · กำลังแข่งขัน ณ'));
 for(const patch of [{matchEndpoint:'live'},{originalStart:start},{status:'postponed'},{retained:false},
    {matchFields:{...stored.matchFields,observedAt:start}},{matchFields:{...stored.matchFields,binding:'invalid'}},
    {checkedAt:'invalid'},{checkedAt:at.slice(0,-1)},{start:'invalid'},{start:'2026-12-20T10:00:00Z'}]){
  assert(!api.supplementalTennisCells(mk({...stored,...patch},'LiveTennisAPI')).includes('data-last-tennis-state'));
 }
 console.log('PASS retained schedule and live observations show their source time without counting as current');
 assert(api.supplementalTennisCells(replayed[0]).includes('ราคาเก็บก่อนแข่ง · ข้อมูลเดิม'));
 for(const patch of [{matchEndpoint:'live'},{originalStart:start},{status:'postponed'},
    {matchFields:{...stored.matchFields,observedAt:start}},{matchFields:{...stored.matchFields,binding:'invalid'}}]){
  assert.equal(bind({...stored,...patch},slip).length,2);
 }
 const late={...slip,checkedAt:start,priceInfo:{...proof,checkedAt:start}};
 const archive={...proof,quotedAt:at,downloadedAt:at,sides:[{price:1.7,bookmaker:'bet365'},{price:2.4,bookmaker:'bet365'}]};
 const history=priorWinner=>bind(stored,{...late,priorWinner});
 assert.equal(history().length,2);
 const nextPoll={...slip,checkedAt:'2026-12-19T05:02:00Z',priorWinner:archive,
  priceInfo:{...proof,checkedAt:'2026-12-19T05:02:00Z'}};
 assert.deepEqual(Array.from(bind(stored,nextPoll)[0].prices),[2.4,1.7]);
 assert.deepEqual(Array.from(bind(draw,nextPoll)[0].prices),[1.8,2.2]);
 const historic=history(archive);
 assert.equal(historic.length,1);
 assert.deepEqual(Array.from(historic[0].prices),[2.4,1.7]);
 assert(api.supplementalTennisCells(historic[0]).includes('ราคาเก็บก่อนแข่ง · คลังราคา'));
 for(const patch of [{quotedAt:start},{downloadedAt:start},{phase:'live'},{checkedAt:start},{source:'https://example.org/'},
     {checkedAt:'2026-12-19T05:01:00Z',downloadedAt:'2026-12-19T05:02:00Z'},{sides:archive.sides.slice(1)}]){
  assert.equal(history({...archive,...patch}).length,2,JSON.stringify(patch));
 }
 console.log('PASS retained qualifier replay preserves status and excludes stale, late or unsupported quotes');
 const extra=mk({...draw,id:'lta-tennis-73',isQualifying:false,roundLabel:null},'LiveTennisAPI');
 const native=mk(draw,'LiveTennisAPI'),book=mk(slip);
 assert.equal(api.bindTennisWinnerPrices([native,book,extra]).length,3);
 const cells=api.supplementalTennisCells(mk({...slip,priceInfo:{...proof,checkedAt:start}}));
 assert(!cells.includes('ราคาเก็บก่อนแข่ง')&&cells.includes('ยังไม่ยืนยันช่วง'));
 const enrich=rows=>api.enrichSupplementRows(rows,[],[],{},day)[0];
 const other=mk({...draw,id:'lta-tennis-74',competition:'W15 Hua Hin 2 (Vietnam)'},'LiveTennisAPI');
 assert.equal(enrich([book,native]).event.country,'TH');
 assert(!enrich([book,native,other]).event.country);
 assert(!enrich([book,{...native,date:'2026-12-18'}]).event.country);
 assert(!enrich([book,native]).round);
 const utr=mk({...market,competition:'UTR Pro Test Women'});
 assert(api.supplementalTennisCells(utr).includes('หญิง · เดี่ยว'));
 assert(!utr.discipline&&!utr.event.gender);
 console.log('PASS unmarked ITF price needs a unique timed full-name draw, native qualifying proof and an intact listing signature');
 console.log('PASS: tennis winner prices require one exact fixture, bookmaker, pair, phase, time, draw and edition; reversed prices align to A/B');
}
{
 const day='2026-12-19', at='2026-12-19T06:00:00Z', start='2026-12-19T07:30:00Z', now=Date.parse('2026-12-19T06:15:00Z');
 const source='https://moviodds.com/odds?sport=tennis';
 const live={id:'lta-tennis-77',a:'Ivanova/ Kostova',b:'Garnevska/ Simeonova',competition:'W15 Antalya 12',gender:'women',start,time:'14:30',status:'scheduled',checkedAt:at};
 const m={id:'mo-tennis-19-proven',a:'Ivanova/Kostova',b:'Garnevska/Simeonova',competition:'W15 Antalya WD',start,time:'14:30',status:'scheduled',checkedAt:at,prices:[1.62,2.20],
  priceInfo:{provider:'MoviOdds',source,market:'match_winner',phase:'source_display',sameBookmaker:true,checkedAt:at,sides:[{price:1.62,bookmaker:'bet365'},{price:2.2,bookmaker:'bet365'}]}};
 const from=(v,p)=>api.supplementalTennisRow(v,day,p), l=from(live,'LiveTennisAPI');
 const pair=(x=m,more=[])=>api.bindTennisWinnerPrices([l,from(x),...more],now);
 assert.equal(pair().length,1);assert.deepEqual(Array.from(pair()[0].prices),[1.62,2.2]);
 for(const x of [{...m,competition:'W15 Antalya 3 WD'},{...m,competition:'W15 Antalya'},{...m,a:'Ivanova/ Other'},{...m,competition:'W50 Antalya WD'}])assert.equal(pair(x).length,2);
 const otherEdition=from({...live,id:'lta-tennis-fixture-78',competition:'W15 Antalya 13',a:'Different/Pair',dateBasis:'provider_event_date',start:null},'LiveTennisAPI');
 assert.equal(pair(m,[otherEdition]).length,3);
 const exact=from({...m,id:'mo-tennis-22-copy',competition:'W15 Antalya 12 WD'});
 assert.equal(pair(m,[exact]).length,3);
 const gz=n=>JSON.parse(require('zlib').gunzipSync(fs.readFileSync(n)));
 if(process.env.RALLYBOOK_TENNIS_FIXTURES&&process.env.RALLYBOOK_TENNIS_MOVI){
  const fixtures=gz(process.env.RALLYBOOK_TENNIS_FIXTURES), odds=gz(process.env.RALLYBOOK_TENNIS_MOVI);
  const input=[...fixtures.matches.map(v=>api.supplementalTennisRow(v,fixtures.date,'LiveTennisAPI')),...odds.matches.map(v=>api.supplementalTennisRow(v,odds.date))];
  const decoded=api.bindTennisWinnerPrices(input,Date.parse(odds.checkedAt)+60000);
  console.log('READBACK REPLAY',JSON.stringify({day:day,pairs:decoded.filter(x=>x.provider==='LiveTennisAPI'&&x.priceInfo?.fixtureSourceId).length,retainedSource:decoded.filter(x=>x.provider==='MoviOdds'&&x.prices?.every(n=>typeof n==='number'&&n>1)).length}));
 }
 console.log('PASS: ITF edition omission requires same four exact names, one daily edition, official draw tag and exact instant');
}

{
 const day='2026-12-28',sun='2026-12-27';
 const event=JSON.parse(fs.readFileSync('dist/daily/tennis-free.json','utf8')).events.find(e=>e.id==='mslta:757');
 assert(event&&event.prize===35000&&event.startDate===sun&&event.endDate==='2027-01-02');
 const render=(date=day,qualifying=true,calendar=[event],patch={})=>{
  const row=api.supplementalTennisRow({id:'lta-tennis-9',a:'Alpha Example',b:'Beta Example',competition:'W35 Pune (India)',gender:'women',
   isQualifying:qualifying,start:date+'T04:00:00Z',time:'11:00',surface:'hard'},date,'LiveTennisAPI');
  row.event={...row.event,...patch};
  return api.enrichSupplementRows([row],[],calendar,{},date)[0];
 };
 assert.equal(render().event.prize,35000);
 assert.equal(render(sun).event.prize,35000);
 assert(!render(sun,false).event.prize);
 assert(!render('2027-01-03').event.prize);
 for(const patch of [{gender:'men'},{title:'W15 Pune'},{country:'USA'},{metadataSource:'https://mslta.org.example/news/details/757'}]){
  assert(!render(day,true,[{...event,...patch}]).event.prize);
 }
 const conflict=render(day,true,[event],{prize:50000,currency:'USD'});
 assert.equal(conflict.event.prize,50000);
 assert(api.supplementalTennisCells(conflict).includes('รอยืนยัน'));
 assert.equal(api.liveDailyFieldCoverage([conflict]).rows.find(x=>x.label==='เงินรางวัล').shown,0);
 const html=api.supplementalTennisCells(render());
 assert(html.includes('35,000 USD')&&html.includes(event.metadataSource)&&html.includes('data-export-country="อินเดีย"'));
 console.log('PASS Pune opening qualifiers, final in previous edition, conflicting prize, source and export');
}
{
 const day='2026-12-21',title='M15 Example';
 const base=api.supplementalTennisRow({id:'mo-tennis-190',a:'Alpha One',b:'Beta Two',competition:title,time:'10:00',
    start:day+'T03:00:00Z',status:'scheduled',prices:[]},day);
 const list={source:'https://entries.ticktocktennis.com/atp',publishedAt:'2026-12-18T16:59:00-05:00',
  checkedAt:'2026-12-19T09:00:00+07:00',events:[{date:day,title,surface:'HARD',players:[['Alpha One',19],['Beta Two',106]]}]};
 const doc={schema:1,lists:{men:list}};
 const fill=(row=base,source=list)=>api.enrichEntryRanks([row],{schema:1,lists:{men:source}},day)[0];
 const preview=events=>api.upcomingEntryHTML({schema:1,lists:{men:{...list,events}}},day,Date.parse(day+'T14:00:00Z'));
 const itf={...list.events[0],level:'ITF M15'};
 const challenger={...itf,title:'City (CH 75)',level:'ATP Challenger',date:'2026-12-28'};
 const html=preview([itf,challenger,{...itf,date:'2027-02-01',title:'Too late'}]);
 assert(html.includes('ITF 1 รายการ · Challenger 1 รายการ')&&html.includes('#106')&&!html.includes('Too late'));
 assert(!preview([itf,itf]).includes('#19'));
 assert(!preview([{...itf,players:[['Alpha One',0],['Beta Two',null]]}]).includes('entry-draw'));
 assert(!preview([{...itf,title:'<script>bad</script>'}]).includes('<script>'));
 const enriched=fill();
 const current={...base,event:{...base.event,title:'M15 Example (India)'}};
 const retained={...itf,publishedAt:'2026-12-14T08:00:00Z',checkedAt:'2026-12-15T08:00:00Z'};
 assert.equal(fill(current,{...list,events:[retained]}).a.entryRank.date,'2026-12-14');
 assert(!fill(current,{...list,events:[{...retained,checkedAt:'2026-12-20T08:00:00Z'}]}).a.entryRank);
 assert(!fill({...current,editionWeek:'2026-12-28'}).a.entryRank);
 assert.equal(enriched.a.entryRank.rank,19);assert.equal(enriched.b.entryRank.rank,106);
 assert.equal(fill({...base,a:base.b,b:base.a}).a.entryRank.rank,106);
 assert(!enriched.a.weeklyRank&&!enriched.a.providerRank);
 assert(api.supplementalTennisCells(enriched).includes('อันดับตอนสมัคร #19'));
 assert(!fill({...base,a:{...base.a,providerRank:{rank:12}}}).a.entryRank);
 assert(!fill({...base,discipline:'doubles'}).a.entryRank);
 assert(!fill({...base,event:{...base.event,gender:'women'}}).a.entryRank);
 assert(!fill({...base,a:{name:'A. One'}}).a.entryRank);
 assert(!fill(base,{...list,source:'https://example.com/'}).a.entryRank);
 assert(!fill(base,{...list,events:[...list.events,...list.events]}).a.entryRank);
 assert(!fill(base,{...list,events:[{...list.events[0],players:[...list.events[0].players,['Alpha One',1]]}]}).a.entryRank);
 assert(!fill(base,{...list,events:[{...list.events[0],date:'2026-12-14'}]}).a.entryRank);
 assert.equal(api.entryCalendar(api.entryCalendar([],doc),doc).length,1);
 const prior='2026-12-14',url='https://www.tennisexplorer.com/player/alpha-one/';
 const release=discipline=>({date:prior,gender:'men',discipline,complete:true,checkedAt:prior+'T14:00:00Z',
  source:'https://www.tennisexplorer.com/ranking/atp-men/?date='+prior+'&t='+discipline,
  players:{[url]:{name:'One Alpha',rank:discipline==='singles'?32:100}}});
 const editions={'men-singles':release('singles'),'men-doubles':release('doubles')};
 const recovered=(row=base,patch={},week=prior)=>api.enrichSupplementRows([row],[],[],{},day,{week,publications:{...editions,...patch}})[0];
 const saved=recovered();
 assert.equal(saved.a.previousEdition.rank,32);assert(!saved.a.weeklyRank&&!saved.b.previousEdition);
 assert(api.supplementalTennisCells(fill(saved)).includes('อันดับสัปดาห์ก่อน <b>#32'));
 assert(!recovered({...base,a:{...base.a,providerRank:{rank:12}}}).a.previousEdition);
 assert(!recovered({...base,start:prior+'T12:00:00Z'}).a.previousEdition);
 assert(!recovered(base,{'men-doubles':null}).a.previousEdition);
 assert(!recovered(base,{'men-singles':{...release('singles'),checkedAt:null}}).a.previousEdition);
 assert(!recovered(base,{'men-singles':{...release('singles'),players:{[url]:{name:'One Alpha',rank:0}}}}).a.previousEdition);
 const twin=release('doubles');
 assert(!recovered(base,{'men-doubles':{...twin,players:{[url.replace('alpha-one','alpha-twin')]:{name:'One Alpha',rank:4}}}}).a.previousEdition);
 console.log('PASS entry ranks A/B, tournament dates, gender, duplicate rejection and current-rank separation');
}

{
 const first='2026-12-21',next='2026-12-22',source=id=>'https://www.tennisexplorer.com/player/'+id+'/';
 const snapshot=(date,a,b,provider='LiveTennisAPI')=>({sport:'tennis',date,provider,matches:[
  {provider,date,id:provider==='LiveTennisAPI'?'lta-tennis-12':'mo-tennis-12',supplemental:true,a,b,competition:'Open'}]});
 const today=snapshot(first,'Anna One','Bea Two'),tomorrow=snapshot(next,'New Person','Anna One','MoviOdds');
 const old={byId:{one:'women',two:'women'},byName:{'anna one':'one','bea two':'two'}};
 const latest={byId:{...old.byId,new:'women'},byName:{...old.byName,'new person':'new','duplicate name':null}};
 const resolve=(doc,dir=latest)=>api.bindDailyProfiles(api.dailySupplementRows([doc],doc.date)[0],dir);
 assert.equal(api.dailySupplementRows([today,null],next).length,0);
 assert.equal(resolve(today,old).b.url,source('two'));
 assert.match(resolve(tomorrow,old).a.profileIssue,/ไม่พบโปรไฟล์/);
 assert.equal(resolve(tomorrow).a.url,source('new'));
 assert.equal(resolve(tomorrow).b.url,source('one'));
 const reverse=resolve(snapshot(next,'Bea Two','One Anna'));
 assert.equal(reverse.a.url,source('two'));assert.equal(reverse.b.url,source('one'));
 for(const [a,b] of [['A. One','Two'],['Duplicate Name','A. B. Two'],['Anna One','One Anna']]){
  const r=resolve(snapshot(next,a,b));
  for(const p of [r.a,r.b]){assert.match(p.profileIssue,/ยืนยันตัว/);assert(!p.url)}
 }
 const pair=resolve(snapshot(next,'Anna One / B. Two','New Person / Bea Two'));
 assert.equal(pair.a.members[0].url,source('one'));assert(!pair.a.members[1].url);
 assert.equal(pair.b.members[0].url,source('new'));assert.equal(pair.b.members[1].url,source('two'));
 assert.equal((api.supplementalTennisCells(pair).match(/data-daily-profile/g)||[]).length,3);
 const primary={event:{gender:'women'},discipline:'doubles',a:{members:[{name:'A. One',url:source('one')},{name:'Duplicate Name',url:source('unknown')}]},
  b:{members:[{name:'Bea Two',url:source('two')},{name:'New Person',url:source('new')}]}};
 const linked=api.bindDailyProfiles({...primary,date:next,id:'te-1234'},latest);
 assert.equal(linked.b.members[1].dailyOrigin.member,1);
 assert.equal(linked.b.members[1].dailyOrigin.side,'b');
 assert.match(api.linkPlayer(linked.b,next),/fixture=te-1234&amp;side=b&amp;member=1/);
 assert.equal((api.linkPlayer(linked.a,next).match(/data-daily-profile/g)||[]).length,1);
 assert.equal((api.linkPlayer(linked.b,next).match(/data-daily-profile/g)||[]).length,2);
 assert(api.bindDailyProfiles({...primary,event:{gender:'men'}},latest).a.members[0].profileIssue);
 const conflict=api.bindDailyProfiles({...reverse,a:{name:'Anna One',url:source('two')}},latest);
 assert(!conflict.a.url);
 console.log('PASS Tennis Daily A/B reversal, duplicate IDs and names, initials, primary and supplemental pairs, new-day profile vs absent snapshot');
}
{
 const row={date:'2026-12-26',id:'mo-tennis-7-ab',discipline:'singles',event:{gender:'men'},start:'2026-12-26T12:00:00Z',
  a:{name:'A',url:'https://www.tennisexplorer.com/player/one/'},b:{name:'B',url:'https://www.tennisexplorer.com/player/two/'}};
 const now=Date.parse('2026-12-26T15:00:00Z');
 const base={matchId:row.id,a:'A',b:'B',provider:'MoviOdds',source:'https://moviodds.com/odds?sport=tennis',sourceMatchId:'7',bookmaker:'bet365',market:'moneyline',period:'match',unit:'winner',selection:'A',price:2,phase:'source_display',quotedAt:'2026-12-26T09:00:00Z',checkedAt:'2026-12-26T10:00:00Z'};
 const both=x=>[x,{...x,selection:'B',price:1.8}];
 const live={...base,quotedAt:'2026-12-26T13:10:00Z',checkedAt:'2026-12-26T13:12:00Z',period:'match-inplay',phase:'live'};
 const pairs=(records,r=row)=>api.tennisPricePairs(r,{date:row.date,sport:'tennis',records},now);
 assert.equal(pairs([...both(base),...both(live),...both({...base,checkedAt:'2026-12-26T11:00:00Z'})]).length,2);
 for(const patch of [{period:'match-inplay'},{phase:'live'},{b:'C'},{sourceMatchId:'6'},{price:1},{matchId:'wrong'},{checkedAt:'2026-12-26T14:00:00Z'}])assert.equal(pairs(both({...base,...patch})).length,0);
 assert.equal(pairs([base,{...both(base)[1],bookmaker:'other'}]).length,0);
 assert.equal(pairs([...both(base),{...base,price:3}]).length,0);
 const swapped={...row,id:'lta-tennis-1',priceInfo:{fixtureSourceId:row.id,origin:{a:'A',b:'B',start:row.start,reversed:true}}};
 assert.equal(pairs(both(base),swapped)[0].A,1.8);
 const meeting={start:'2026-12-20T06:00:00Z',gender:'men',ids:['two','one'],result:{at:'2026-12-20T09:00:00Z',winner:1}};
 assert.equal(api.priorMeetings(row,{old:meeting},now)[0].winner,2);
 assert.equal(api.priorMeetings(row,{old:meeting,duplicate:meeting},now).length,0);
 for(const patch of [{ids:['other','two']},{gender:'women'},{result:{at:row.start,winner:2}}])assert.equal(api.priorMeetings(row,{old:{...meeting,...patch}},now).length,0);
 const doubles={...row,discipline:'doubles',a:{members:[row.a,{url:row.a.url.replace('one','three')}]},b:{members:[row.b,{url:row.b.url.replace('two','four')}]}};
 assert.equal(api.priorMeetings(doubles,{old:{...meeting,ids:['three','one','four','two']}},now)[0].winner,1);
 assert.equal(api.priorMeetings(doubles,{old:{...meeting,ids:['three','two','four','one']}},now).length,0);
 const days=api.tennisHorizon({liveDays:{'2026-12-29':{matches:3},'2027-01-30':{matches:1}}},row.date,row.date);
 assert(days.includes('2026-12-27')&&days.includes('2026-12-29')&&!days.includes('2027-01-30'));
 const outlook=api.tennisHorizon({outlookDays:90,liveDays:{
  '2027-02-05':{matches:13,teamTies:13,scheduled:13},'2027-03-26':{matches:1,interrupted:1},
  '2027-03-27':{matches:2},'2027-02-30':{matches:1}}},row.date,'2027-02-05');
 assert(outlook.includes('05/02/2027')&&outlook.includes('รวมประเภททีม 13')&&outlook.includes('เลื่อน/ยกเลิก 1'));
 assert(outlook.includes('2027-03-26')&&!outlook.includes('2027-03-27')&&!outlook.includes('2027-02-30'));
 const tie=api.supplementalTennisRow({id:'lta-tennis-fixture-22',start:'2027-02-05T03:00:00Z',time:'10:00',
  contestKind:'team',competition:'Cup',a:'A',b:'B',gender:'men',status:'scheduled'},'2027-02-05','LiveTennisAPI');
 assert(tie.teamTie&&!tie.discipline);
 assert(api.supplementalTennisCells(tie).includes('ไม่ใช้อันดับบุคคล'));
 const quality=api.liveDailyFieldCoverage([tie]).rows;
 assert.equal(quality.find(r=>r.label==='อันดับ A').eligible,0);
 assert.equal(quality.find(r=>r.label==='วันและเวลาไทย').eligible,1);
 console.log('PASS upcoming dates, paired price phases, timestamps, duplicates, reversed odds and H2H teams');
}

{
 const day='2026-12-26',time='14:00',start=day+'T07:00:00Z';
 const raw={id:'lta-tennis-987',a:'B. Two',b:'A. One',gender:'women',competition:'W35 Pune 2',time,start,status:'scheduled'};
 const r=api.supplementalTennisRow(raw,day,'LiveTennisAPI');
 const entryReference={ranks:[414,55],source:'https://entries.ticktocktennis.com/wta',date:'2026-12-16',checkedAt:'2026-12-16T09:00:00Z'};
 const rec={date:day,title:raw.competition,gender:raw.gender,ids:[null,'one'],start,a:raw.a,b:raw.b,entryReference};
 const bind=(v,row=r)=>api.bindDailyProfiles(row,{fixtures:{[day+'|'+raw.id]:v},byName:{},byId:{one:'women'},cards:{}});
 const linked=bind(rec);
 assert(!linked.a.url&&!linked.a.currentRank&&!linked.a.weeklyRank&&!linked.b.entryRank);
 assert(api.supplementalTennisCells(linked).includes('อันดับตอนสมัคร #414'));
 assert(!bind({...rec,start:day+'T07:01:00Z'}).a.entryRank);
 assert(!bind({...rec,entryReference:{...entryReference,source:'javascript:alert(1)'}}).a.entryRank);
 assert(!bind({...rec,entryReference:{...entryReference,checkedAt:day+'T07:01:00Z'}}).a.entryRank);
 const alt={...raw,date:day,id:'lta-tennis-988',competition:'W35 Pune (India)',a:'Bea Two',b:'Ayana One',provider:'LiveTennisAPI'};
 const fields=rank=>({draw:'singles',observedAt:day+'T06:00:00Z',ranks:[{rank,checkedAt:day+'T05:00:00Z'},null]});
 const board={date:day,sport:'tennis',provider:'LiveTennisAPI'};
 const link={...raw,date:day,liveStart:start,draw:'singles',alternate:alt,source:'https://tennisexplorer.net/live-match-detail/?id=987'};
 const merge=(primary,other)=>api.dailySupplementRows([{...board,matches:[{...raw,date:day,provider:board.provider,matchFields:primary},other]},
  {...board,provider:'TennisExplorer.net',bindings:[link]}],day);
 const duplicate={...alt,matchFields:fields(33)};
 assert.equal(merge(null,duplicate)[0].a.providerRank.rank,33);
 assert.equal(merge(fields(21),duplicate)[0].a.providerRank.rank,21);
 assert(!merge(null,{...duplicate,a:alt.b,b:alt.a})[0].a.providerRank);
 console.log('PASS alternate ranks, retained entry display and stale fixture guards');
}

// Replay an open tab over Bangkok midnight without downloading provider data.
async function checkBangkokBoard(){
 const before=Date.parse('2026-12-31T16:59:59Z'),after=before+1000;
 const board={dates:{},updatedAt:'2026-12-31T16:59:00Z'};
 function boot(search='',read=async()=>({ok:true,json:async()=>board})){
  const fields={'section-select':{value:'history'},'daily-date':{value:'2026-12-31'},'daily-range':{},'daily-results':{dataset:{}}};
  const calls=[];
  const env={window:{addEventListener(){}},document:{getElementById:id=>fields[id]},calls,
   location:{search},Intl,Date,URLSearchParams,setInterval(){},fetch:read,board,before};
  const probe=fs.readFileSync(require('path').join(__dirname,'../dist/daily.js'),'utf8').replace(
   "window.addEventListener('rallybook:view'",`
    index=board;lastDailyAutoCheck=before;
    refreshCareerHigh=()=>{};
    renderDaily=async()=>{renderSeq++;calls.push(value('daily-date'))};
    window.clockTest={bangkokDay,dailyRolloverDue,selectDailyDate,refreshDailyAssets};
    window.addEventListener('rallybook:view'`);
  vm.runInNewContext(probe,env);
  fields['section-select'].value='daily';
  return {...env.window.clockTest,calls,fields};
 }
 const live=boot();
 assert.strictEqual(live.bangkokDay(before),'2026-12-31');
 assert.strictEqual(live.bangkokDay(after),'2027-01-01');
 await live.refreshDailyAssets(before);
 assert.deepStrictEqual(live.calls,[]);
 await live.refreshDailyAssets(after);
 assert.deepStrictEqual(live.calls,['2027-01-01']);
 await live.selectDailyDate('2026-12-31');
 assert(!live.dailyRolloverDue(after));
 await live.selectDailyDate('2027-01-01',true);
 assert(live.dailyRolloverDue(after+86400000));
 const pinned=boot('?day=2026-12-31');
 await pinned.refreshDailyAssets(after);
 assert.deepStrictEqual(pinned.calls,[]);
 // A date with no published shard yet can acquire matches even under the same index.
 await pinned.refreshDailyAssets(after+120000);
 assert.deepStrictEqual(pinned.calls,['2026-12-31']);
 const offline=boot('',async()=>({ok:false,status:503}));
 await offline.refreshDailyAssets(after);
 assert.deepStrictEqual(offline.calls,['2027-01-01']);
 let release;
 const race=boot('',()=>new Promise(resolve=>{release=resolve}));
 const slow=boot('',()=>new Promise(resolve=>{release=resolve}));
 const old=slow.refreshDailyAssets(before-125000);
 await slow.refreshDailyAssets(after);
 release({ok:true,json:async()=>board});
 await old;
 assert.deepStrictEqual(slow.calls,['2027-01-01']);
 const pending=race.refreshDailyAssets(after);
 await race.selectDailyDate('2027-01-05');
 release({ok:true,json:async()=>board});
 await pending;
 assert.deepStrictEqual(race.calls,['2027-01-05']);
 console.log('PASS Bangkok midnight, pinned dates, unchanged index retry, outage and manual selection during refresh');
}
checkBangkokBoard().catch(err=>{console.error(err);process.exitCode=1});

async function checkDailyRankCatalog(){
 const paths=[],fields={'section-select':{value:'history'}};
 const env={window:{addEventListener(){}},document:{getElementById:id=>fields[id]},location:{search:''},
  URLSearchParams,Intl,Date,TextDecoder,Uint8Array,setInterval(){},fetch:async path=>{
   paths.push(path);
   return {ok:true,arrayBuffer:async()=>Buffer.from('{}'),json:async()=>({})};
  }};
 const js=fs.readFileSync(require('path').join(__dirname,'../dist/daily.js'),'utf8')
  .replace("window.addEventListener('rallybook:view'", "window.read=supplementRankReads;window.addEventListener('rallybook:view'");
 vm.runInNewContext(js,env);
 const week='2026-12-21',previous='2026-12-14',types=['men-singles','men-doubles','women-singles','women-doubles'];
 const catalog={publications:Object.fromEntries(types.map(t=>[t,[previous]])),
  official:{'women-singles':[week],'women-doubles':[]}};
 const args=[week,'2099-01-01',catalog];
 const [first,second]=await Promise.all([env.window.read(...args),env.window.read(...args)]);
 assert.strictEqual(first.older.week,previous);
 assert.strictEqual(second.publications['men-singles'],null);
 assert.deepStrictEqual(paths.sort(),['official-ranking-history/'+week+'-women-singles.json.gz',
  ...types.map(t=>'daily/rankings/'+previous+'-'+t+'.json.gz')].sort());
 // Reports deployed before the catalog still use the existing exact paths.
 await env.window.read(week,'2099-01-01',{publications:{}});
 assert(paths.includes('daily/rankings/index.json'));
 for(const t of types)assert(paths.includes('daily/rankings/'+week+'-'+t+'.json.gz'));
 console.log('PASS verified ranking files only, WTA fallback, coalesced reads, older snapshot compatibility');
}
checkDailyRankCatalog().catch(err=>{console.error(err);process.exitCode=1});

// Count player slots once per fixture and keep pre-match references out of weekly totals.
{
 const day='2026-12-24', start=day+'T07:00:00Z', checkedAt=day+'T02:00:00Z';
 const raw={id:'lta-tennis-878',provider:'LiveTennisAPI',competition:'M15 Bali 5',gender:'men',date:day,time:'14:00',start,
  a:'Alpha/ Beta',b:'Gamma/ Delta',status:'scheduled',checkedAt,originalStart:day+'T06:00:00Z',originalStartCheckedAt:day+'T01:00:00Z'};
 const row=api.supplementalTennisRow(raw,day,'LiveTennisAPI');
 assert(api.supplementalTennisCells(row).includes('เลื่อนจาก 13:00'));
 for(const bad of [{originalStart:start},{originalStart:'2026-12-23T06:00:00Z'},{originalStartCheckedAt:checkedAt},{originalStart:day+'T06:00:00'}])
  assert.strictEqual(api.verifiedTimeChange({...raw,...bad},day),null);
 const net={source:'https://tennisexplorer.net/player/alpha/',gender:'men',reported:{doubles:50,singles:6},checkedAt};
 const ids=['alpha','beta','gamma','delta'];
 const dir={byId:Object.fromEntries(ids.map(id=>[id,'men'])),byName:{},fixtures:{
  [day+'|'+raw.id]:{date:day,start,title:raw.competition,a:raw.a,b:raw.b,gender:'men',ids,editionTeams:{a:{teamId:'123'}}}},
  cards:{alpha:{ranks:{doubles:{rank:100,date:'2026-12-14',source:'Rallybook'}},net},
   beta:{ranks:{doubles:{rank:115,date:'2026-12-21',source:'Rallybook'}}}}};
 for(const bad of [{checkedAt:start},{checkedAt:'2026-12-18T01:00:00Z'},{gender:'women'},{countryConflict:true},
   {source:'https://tennisexplorer.net/player/beta/'},{reported:{singles:6}},{reported:{doubles:0}}])
  assert.strictEqual(api.preMatchProfileRank(row,'alpha','men',{...net,...bad}),null);
 const linked=api.bindDailyProfiles(row,dir),html=api.supplementalTennisCells(linked);
 assert(html.includes('data-edition-proof')&&html.includes('โปรไฟล์ #50'));
 const report=api.dailyRankReview([linked,linked,{...linked,id:'alt',provider:'MoviOdds'},{...linked,id:'tie',teamTie:true}]);
 assert.strictEqual(report.matches,1);
 assert.strictEqual(report.groups[0].slots,4);
 assert.strictEqual(report.groups[0].weekly,1);
 assert.strictEqual(report.groups[0].stored,2);
 assert.strictEqual(report.gaps.length,3);
 assert.strictEqual(report.full,0);
 assert(api.dailyRankReviewHTML([linked]).includes('data-rank-study="lta-tennis-878"'));
 assert.strictEqual(api.dailyRankReviewHTML([]),'');
}

// A same-edition team roster supplies profile links only. It cannot carry
// match statistics or prices from a different fixture.
{
 const day='2026-12-24',id='mo-tennis-412-aaaa',start=day+'T06:00:00Z';
 const raw={id,date:day,start,time:'13:00',competition:'W35 Example WD',a:'West/North',b:'South/East',provider:'MoviOdds'};
 const row=api.supplementalTennisRow(raw,day,'MoviOdds');
 const entry={ids:['west','north',null,null],date:day,start,title:raw.competition,
  a:raw.a,b:raw.b,gender:'women',draw:'doubles'};
 const bind=patch=>api.bindDailyProfiles(row,{byName:{},byId:{west:'women',north:'women'},
  sourceMembers:{[day+'|'+id]:{...entry,...patch}},cards:{west:{ranks:{doubles:{date:day,rank:123}}}}});
 const linked=bind({}),html=api.supplementalTennisCells(linked);
 assert.strictEqual((html.match(/data-daily-profile/g)||[]).length,2);
 assert.strictEqual((html.match(/data-player-search/g)||[]).length,2);
 assert(html.includes('source=rb%3Anorth')&&html.includes('fixture='+id+'&amp;side=a&amp;member=1'));
 assert.strictEqual(linked.a.members[0].localRank,null);
 assert(!html.includes('#123'));
 for(const patch of [{a:raw.b,b:raw.a},{date:'2026-12-23'},{start:day+'T07:00:00Z'},
   {title:'W35 Different WD'},{gender:'men'},{draw:'singles'},{ids:['west','west',null,null]}]){
  assert(!api.supplementalTennisCells(bind(patch)).includes('data-daily-profile'));
 }
 const enrich=patch=>api.bindDailyProfiles(row,{
  byId:{west:'women',north:'women',south:'women',east:'women'},byName:{},
  sourceMembers:{[day+'|'+id]:entry},cards:{south:{ranks:{doubles:{date:day,rank:55}}}},
  reviewedMembers:{[day+'|'+id]:{...entry,provider:'MoviOdds',sourceId:'net-20',priorRounds:['net-10','net-11','net-12'],
    ids:[null,null,'south','east'],...patch}}});
 const archive={method:'draw-history',evidence:['net-12'],provider:'MoviOdds',...entry,
  ids:['west','north','south','east']};
 const historic=patch=>api.bindDailyProfiles(row,{
   byId:{west:'women',north:'women',south:'women',east:'women'},byName:{},
   reviewedMembers:{[day+'|'+id]:{...archive,...patch}}});
 assert.equal(historic({}).b.members[0].binding,'reviewed');
 for(const patch of [{date:'2026-12-23'},{evidence:[]},{a:raw.b,b:raw.a},{gender:'men'},
  {ids:['west','north','south','south']},{provider:'LiveTennisAPI'}]){
  assert(!historic(patch).b.members[0].url);
 }
 const reviewed=enrich({});
 assert.equal(reviewed.b.members[1].binding,'reviewed');
 assert.equal(reviewed.b.members[1].dailyOrigin.member,1);
 assert.equal(reviewed.b.members[0].localRank,null);
 assert.equal(reviewed.b.members[0].currentRank,null);
 for(const invalid of [{provider:'LiveTennisAPI'},{start:day+'T12:00:00Z'},{gender:'men'},
  {a:raw.b,b:raw.a},{priorRounds:['net-10','net-11','net-10']},
  {ids:[null,null,'west','east']},{ids:['south',null,null,'east']}]){
  assert(!enrich(invalid).b.members[1].url);
 }
 console.log('PASS exact Daily source listing, side/member links, conflicting roster, unlinked search and rank isolation');
}

{
 const day='2026-12-27',start=day+'T06:00:00Z';
 const raw={id:'lta-tennis-1',date:day,start,time:'13:00',competition:'W15 Test',gender:'women',
  a:'Rhea Arora',b:'Saily Prashantkumar Thakkar'};
 const row=api.supplementalTennisRow(raw,day,'LiveTennisAPI');
 const dir={byId:{},byName:{},explorerLinks:{'women|arora rhea':'arora-7091a'}};
 const render=(r,d=dir)=>api.supplementalTennisCells(api.bindDailyProfiles(r,d));
 const quote=api.supplementalTennisRow({...raw,id:'mo-tennis-1-ab',gender:'',competition:'UTR Pro Test Women'},day,'MoviOdds');
 assert(render(quote).includes('data-explorer-profile'));
 assert(!render({...quote,event:{...quote.event,gender:'men'}}).includes('data-explorer-profile'));
 assert(!render({...quote,event:{...quote.event,title:'UTR Pro Test'}}).includes('data-explorer-profile'));
 const html=render(row);
 assert(html.includes('href="https://tennisexplorer.net/player/arora-7091a/" target="_blank" rel="noopener noreferrer"'));
 assert(html.includes('data-explorer-search="'+raw.b+'"'));
 assert(!html.includes('data-daily-profile')&&!api.bindDailyProfiles(row,dir).a.url);
 const updated={...dir,byId:{local:'women'},byName:{'arora rhea':'local'}};
 const local=render(row,updated);
 assert(local.includes('source=rb%3Alocal')&&!local.includes('arora-7091a'));
 assert(!render(row,{...dir,byName:{'arora rhea':null}}).includes('data-explorer-profile'));
 assert(!render(row,{...dir,explorerLinks:{'women|arora rhea':'../unsafe'}}).includes('data-explorer-profile'));
 const pair=api.supplementalTennisRow({...raw,a:'Alice West / Rhea Arora',b:'J. North / Ana East'},day,'LiveTennisAPI');
 assert.equal((render(pair).match(/data-explorer-profile/g)||[]).length,1);
 assert.equal((render(pair).match(/data-explorer-search/g)||[]).length,3);
 const net={...raw,checkedAt:start,draw:'singles',source:'https://tennisexplorer.net/live-match-detail/?id=123',
  playerIds:['right','left'],orderedPlayerIds:['left','right']};
 const ordered=render({...row,net});
 const evidence={...updated,cards:{local:{name:'Rhea Arora',birthDate:'2000-01-02',country:'IN',ranks:{singles:{rank:23,date:day}}}}};
 for(const mismatch of [{country:'THA'},{birthDate:'2000-02-01'},{gender:'men'},
                        {url:'https://www.tennisexplorer.com/player/different/'}]){
  const rejected=api.bindDailyProfiles({...row,a:{...row.a,...mismatch}},evidence);
  const again=api.bindDailyProfiles(rejected,evidence);
  assert(again.a.profileIssue&&!again.a.url&&!again.a.localRank&&!again.a.explorerSlug);
 }
 const oldFlag=api.bindDailyProfiles({...row,a:{...row.a,country:'IND',publicationCountry:'TH'}},evidence);
 assert(oldFlag.a.url&&oldFlag.a.flagConflict);
 const conflicting=api.bindDailyProfiles({...row,net},{...evidence,byId:{...updated.byId,left:'women'}});
 assert(!conflicting.a.url&&!conflicting.a.explorerSlug&&!conflicting.a.localRank);
 assert.equal(conflicting.b.explorerSlug,'right');
 const conflictIndex={...evidence,linkConflicts:{[day+'|'+row.id]:['left']}};
 const blocked=api.bindDailyProfiles({...row,net},conflictIndex);
 assert(!blocked.a.url&&!blocked.a.explorerSlug&&blocked.a.identityConflict);
 assert.equal(blocked.b.explorerSlug,'right');
 const searchOnly=render(blocked,conflictIndex);
 assert(searchOnly.includes('data-explorer-search="Rhea Arora"')&&!searchOnly.includes('/player/left/'));
 assert(searchOnly.includes('ข้อมูลผู้เล่นขัดกัน รอยืนยัน'));
 assert(!render({...row,net:{...net,originId:'net-999'}},{byId:{},byName:{}}).includes('data-explorer-profile'));
 const repeated={...dir,explorerLinks:{...dir.explorerLinks,'women|prashantkumar thakkar saily':'arora-7091a'}};
 assert.equal((render(row,repeated).match(/data-explorer-search/g)||[]).length,2);
 const mixed={...pair,event:{...pair.event,gender:'mixed'}};
 mixed.net={...net,a:pair.a.name,b:pair.b.name,draw:'doubles',gender:'mixed',orderedPlayerIds:['one','two','three','four']};
 const links=render(mixed,{byId:{},byName:{}});
 assert.deepStrictEqual([...links.matchAll(/tennisexplorer\.net\/player\/([a-z]+)\//g)].map(m=>m[1]),mixed.net.orderedPlayerIds);
 assert(ordered.indexOf('/player/left/')>=0&&ordered.indexOf('/player/left/')<ordered.indexOf('/player/right/'));
 for(const change of [{a:raw.b},{orderedPlayerIds:undefined},{orderedPlayerIds:['same','same']},{source:'https://other.test/'}])
  assert(!render({...row,net:{...net,...change}},{byId:{},byName:{}}).includes('data-explorer-profile'));
 // Reuse the SAME previously rendered rows, including the old fallback,
 // when only the directory changes. External cache entries may still exist.
 for(const initial of [row,pair,{...row,net}]){
  const old=api.bindDailyProfiles(initial,dir);
  const current=api.bindDailyProfiles(old,updated);
  const member=current.a.members?.[1]||current.a;
  assert(!member.profileIssue&&!member.explorerSlug&&!member.explorerFixture);
  assert.equal(member.url,'https://www.tennisexplorer.com/player/local/');
  const markup=api.supplementalTennisCells(current);
  assert.equal((markup.match(/data-daily-profile/g)||[]).length,1);
  assert(markup.includes('source=rb%3Alocal')&&!markup.includes('arora-7091a')&&!markup.includes('/player/left/'));
  assert.equal(current.b.name,initial.b.name);
  assert((old.a.members?.[1]||old.a).profileIssue);
 }
 const addedAfterSearch=api.bindDailyProfiles(api.bindDailyProfiles(row,dir),
  {...updated,byId:{second:'women'},byName:{'prashantkumar thakkar saily':'second'}});
 assert(api.supplementalTennisCells(addedAfterSearch).includes('source=rb%3Asecond'));
 assert(!api.supplementalTennisCells(addedAfterSearch).includes('data-explorer-search'));
 console.log('PASS daily external links, internal precedence, search, doubles and ordered fixture guards');
}

{
 const date='2026-12-24',start=date+'T05:00:00Z',checkedAt=date+'T08:00:00Z';
 const final={games:[[6,6],[3,4]],sets:[2,0],winnerSide:1};
 const raw={id:'lta-tennis-24',a:'A. One',b:'B. Two',competition:'W35 Pune',date,start,time:'12:00',
  gender:'women',status:'completed',checkedAt,provider:'LiveTennisAPI',finalResult:{...final,observedAt:checkedAt,version:1}};
 const link={...raw,source:'https://tennisexplorer.net/live-match-detail/?id=123',sourceTime:'13:00',
  draw:'singles',liveStart:start,start:date+'T06:00:00Z',time:'13:00',final,orderedPlayerIds:['one','two']};
 const merge=changes=>api.dailySupplementRows([{date,sport:'tennis',provider:raw.provider,matches:[raw]},
  {date,provider:'TennisExplorer.net',bindings:[{...link,...changes}]}],date)[0];
 const r=merge({}),html=api.supplementalTennisCells(r);
 assert.equal(r.a.name,raw.a);assert.equal(r.b.name,raw.b);
 assert(html.includes('เวลาเริ่มต่างกัน')&&html.includes('ผลและสกอร์ตรงกัน'));
 assert(html.includes('เริ่ม 12:00')&&html.includes('เริ่ม 13:00'));
 for(const change of [{final:null,resultConflict:true},{final:{...final,games:[[7,6],[5,4]]}}]){
  const conflict=merge(change);
  assert.equal(conflict.status,'unconfirmed');assert(!conflict.finalResult);
  assert(api.supplementalTennisCells(conflict).includes('สกอร์จากสองแหล่งไม่ตรงกัน'));
 }
 const archive={...r,id:'te-1',supplemental:false,
  a:{name:raw.b,url:'https://www.tennisexplorer.com/player/two/'},
  b:{name:raw.a,url:'https://www.tennisexplorer.com/player/one/'},
  net:{...link,archiveId:'te-1',archiveFlip:true,archiveTime:'13:00',archiveSides:['player/two','player/one']}};
 const bound=api.bindDailyProfiles(archive,{byId:{},byName:{}});
 assert.equal(bound.a.explorerSlug,'two');assert.equal(bound.b.explorerSlug,'one');
 console.log('PASS keep Rallybook order, archive orientation, source times and disputed scores');
}

// A profile-only publication should change the link in an open Daily tab,
// even when the fixture timestamp and cached TennisExplorer link are unchanged.
(async()=>{
 const day='2026-12-27',updatedAt=day+'T03:00:00Z';
 const fields={'section-select':{value:'history'},'daily-date':{value:day},'daily-range':{},'daily-results':{dataset:{}}};
 const old={version:'v1',byId:{},byName:{},explorerLinks:{'women|arora rhea':'arora-7091a'}};
 const board={dates:{},updatedAt,tennisProfiles:old};
 const next={...board,tennisProfiles:{...old,version:'v2',byId:{local:'women'},byName:{'arora rhea':'local'}}};
 const calls=[],renders=[];
 const env={window:{addEventListener(){}},document:{hidden:false,getElementById:id=>fields[id]},
  location:{search:'?day='+day},Intl,Date,URLSearchParams,setInterval(){},board,day,renders,
  fetch:async url=>{calls.push(url);return {ok:true,json:async()=>({...next})}}};
 const probe=source.replace("window.addEventListener('rallybook:view'",`
  index=board;lastLoadedDailyDate=day;
  const fixture=supplementalTennisRow({id:'lta-tennis-12',a:'Rhea Arora',b:'Player Two',competition:'W15 Test',gender:'women'},day,'LiveTennisAPI');
  lastRows=[bindDailyProfiles(fixture)];
  refreshCareerHigh=()=>{};refreshDailySupplement=async()=>{};
  drawDaily=()=>renders.push(table(lastRows));
  drawDaily();
  window.addEventListener('rallybook:view'`);
 vm.runInNewContext(probe,env);
 fields['section-select'].value='daily';
 const now=Date.parse(updatedAt);
 assert(renders[0].includes('https://tennisexplorer.net/player/arora-7091a/'));
 await env.window.dailyTest.refreshDailyAssets(now);
 assert(renders[1].includes('source=rb%3Alocal')&&!renders[1].includes('arora-7091a'));
 await env.window.dailyTest.refreshDailyAssets(now+119999);
 assert.equal(calls.length,1);
 for(const [i,dir] of [undefined,{version:'empty',byId:{},byName:{}},{version:'malformed',byId:[],byName:{}}].entries()){
  next.tennisProfiles=dir;
  await env.window.dailyTest.refreshDailyAssets(now+120000*(i+1));
 }
 next.updatedAt='2026-12-26T23:00:00Z';
 next.tennisProfiles=old;
 await env.window.dailyTest.refreshDailyAssets(now+480000);
 assert.equal(renders.length,2);
 assert.deepStrictEqual(calls,Array(5).fill('daily/index.json'));
 console.log('PASS open Daily tab reverts to Rallybook after profile-only publication and retains it during a partial refresh');
})().catch(e=>{console.error(e);process.exitCode=1});


async function checkSlowDailySources(){
 const raw=fs.readFileSync(require('path').join(__dirname,'../dist/daily.js'),'utf8')
  .replace("window.addEventListener('rallybook:view'", "window.bounded=boundedSupplementRows;window.addEventListener('rallybook:view'");
 const ctx={...context,document:{getElementById:()=>null},window:{addEventListener(){}},setTimeout,clearTimeout};
 vm.runInNewContext(raw,ctx);
 const date='2026-12-28';
 const association=JSON.parse(fs.readFileSync('dist/daily/tennis-free.json','utf8')).events.find(e=>e.id==='mslta:757');
 const fixture=api.supplementalTennisRow({id:'lta-tennis-99',time:'11:00',start:date+'T04:00:00Z',
  a:'Alpha Example',b:'Beta Example',gender:'women',competition:'W35 Pune (India)',isQualifying:true},date,'LiveTennisAPI');
 const waiting=new Promise(()=>{});
 const entries={schema:1,lists:{women:{source:'https://entries.ticktocktennis.com/wta',
  publishedAt:'2026-12-21T12:00:00Z',checkedAt:'2026-12-22T12:00:00Z',events:[
   {date,title:'W35 Pune',surface:'HARD',players:[['Alpha Example',12],['Beta Example',null]]}]}}};
 const [row]=await ctx.window.bounded([fixture],date,[association],{
  ranks:waiting,calendar:waiting,archive:Promise.reject(new Error('offline')),entries:Promise.resolve(entries)},5);
 assert.equal(row.event.prize,35000);
 assert.equal(row.event.surface,'HARD');
 assert.equal(row.a.entryRank.rank,12);
 assert(!row.a.weeklyRank&&!row.b.entryRank);
 const [calendarOnly]=await ctx.window.bounded([fixture],date,[],{
  calendar:Promise.resolve({events:[association]}),entries:waiting},5);
 assert.equal(calendarOnly.event.prize,35000);
 const [partial]=await ctx.window.bounded([fixture],date,[association],{ranks:waiting,calendar:waiting,entries:waiting},5);
 assert.equal(partial.event.prize,35000);
 assert(!partial.a.entryRank&&!fixture.event.prize);
 console.log('PASS independent calendar, slow rank, failed archive and stalled entry list preserve verified fields');
}
checkSlowDailySources().catch(error=>{console.error(error);process.exitCode=1});
