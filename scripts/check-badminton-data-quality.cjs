const assert=require('node:assert/strict'),Q=require('../dist/badminton-data-quality.js');
const stat={records:4,confirmed:1,eligibleOdds:2,priced:1,validGames:1,rankedBoth:0,unconfirmed:1};
const doc={daily:stat,archive:stat};
const html=Q.qualityHtml(doc);assert(html.includes('50.00% (1/2)'));assert(html.includes('ต่ำกว่าเป้าหมาย'));assert(html.includes('0.00% (0/1)'));assert(html.includes('ไม่มีฐานจำนวนแมตช์จริงทั่วโลก'));
const zero=Object.fromEntries(Object.keys(stat).map(k=>[k,0]));assert(!Q.qualityHtml({daily:zero,archive:zero}).includes('NaN'));
const events=[{name:'<Open>',country:'THA',providers:['test'],dates:[{date:'2026-12-01',counts:{scheduled:2}},{date:'2027-01-01',counts:{cancelled:1}}]}];
const found=Q.selectEvents(events,'2026-11-30',7,'tha');assert.equal(found[0].dates.length,1);assert.equal(Q.selectEvents(events,'2026-11-30',0).at(0).dates.length,2);assert(Q.calendarHtml(found).includes('&lt;Open&gt;'));assert(Q.calendarHtml(found).includes('2 แมตช์'));assert(Q.dailyHtml([{date:'2026-11-30',...stat}]).includes('50.00%'));
console.log('PASS: quality percentages, safe calendar rendering, date windows and empty values');

const fresh={eligible:4,fresh:1,missing:1,stale:1,unverified:1,providers:[{provider:'<API>',eligible:4,fresh:1,missing:1,stale:1,unverified:1}],gaps:[{id:'a',date:'2026-11-30',a:'<A>',b:'B',reason:'missing',provider:'P'},{id:'b',date:'2026-11-30',a:'C',b:'D',reason:'stale',provider:'P'}]};
assert(Q.freshnessHtml(fresh).includes('25.00% (1/4)'));assert(Q.freshnessHtml(fresh).includes('&lt;API&gt;'));
assert.equal(Q.gapRows(fresh,'missing','a').length,1);assert.equal(Q.gapRows(fresh,'stale','a').length,0);
assert(Q.gapHtml(Q.gapRows(fresh,'missing')).includes('&lt;A&gt;'));
assert(!Q.freshnessHtml({eligible:0,fresh:0,missing:0,stale:0,unverified:0,providers:[]}).includes('NaN'));
console.log('PASS: freshness dashboard and searchable gaps');

assert(Q.freshnessHtml(fresh,'วันนี้').includes('· วันนี้ ·'));
assert(Q.freshnessHtml(fresh).includes('ผูกกับแมตช์ได้'));
assert(!Q.freshnessHtml(null,'วันนี้').includes('NaN'));
console.log('PASS: freshness scope and legacy missing report');

const csv=Q.gapCSV(Q.gapRows(fresh,'missing'));assert(csv.includes('"missing"')&&!csv.includes('"stale"'));assert(csv.charCodeAt(0)===0xfeff);assert(Q.gapCSV([{a:'=1+1'}]).includes("'=1+1"));assert(Q.gapCSV([{a:'\tname'}]).includes("'\tname"));
const now=new Date('2026-11-30T05:00:00Z');assert.equal(Q.reportNotice({generatedAt:'2026-11-30T04:00:00Z',asOf:'2026-11-30'},now),'');assert(Q.reportNotice({generatedAt:'2026-11-30T03:59:59Z',asOf:'2026-11-30'},now));assert(Q.reportNotice({generatedAt:'2026-11-30T04:00:00Z',asOf:'2026-11-29'},now));
console.log('PASS: filtered export and stale report warnings');

const cols=[{column:'round',eligible:10,missing:8,sources:['SportsAPI','<BWF>']},{column:'gameScores',eligible:0,missing:0,sources:[]},{column:'rankA',eligible:10,missing:3,sources:['BWF']},{column:'score',eligible:2,missing:3,sources:[]}];
const colDoc={columnGapsToday:cols,columnGapsUpcoming:[cols[2]],days:[{date:'2026-11-30',columnGaps:[cols[0]]}]};
const c=Q.columnRows(colDoc);assert.equal(c.length,3);assert.equal(c[0].column,'round');assert.equal(Q.columnRows(colDoc,'today',true).length,2);assert.equal(Q.columnRows(colDoc,'upcoming').length,1);assert.equal(Q.columnRows(colDoc,'2026-11-30').length,1);assert.equal(Q.columnRows(colDoc,'2027-01-01'),null);
const h=Q.columnHtml(c);assert(h.includes('20.00%')&&h.includes('&lt;BWF&gt;')&&h.includes('—')&&!h.includes('NaN'));
assert(Q.columnHtml(null).includes('ยังไม่มีรายงาน'));
const exported=Q.columnCSV(c,'today','2026-12-01T12:00:00Z');assert(exported.charCodeAt(0)===0xfeff&&exported.includes('"20.00"')&&exported.includes('"gameScores","0","0","0",""'));
assert(Q.columnCSV([{column:'=x',eligible:1,missing:1,sources:[]}],'today','').includes("'=x"));
console.log('PASS: column coverage scopes, zero denominators, filtered aggregate export and escaped rendering');

const revised={...stat,confirmed:4,eligibleGames:2,validGames:1};
assert(Q.qualityHtml({daily:revised,archive:revised}).includes('50.00% (1/2)'));
assert(Q.dailyHtml([{date:'2026-12-01',...revised}]).includes('50.00% (1/2)'));
const trendDoc={days:[{date:'2026-11-29',columnGaps:[{column:'round',eligible:0,missing:0}]},{date:'2026-11-30',columnGaps:[{column:'round',eligible:4,missing:1}]},{date:'2026-12-01',columnGaps:[]}]};
const trend=Q.columnTrendHtml(trendDoc,'round');assert(trend.includes('75.00% (3/4)')&&trend.includes('2026-11-29 · —')&&trend.includes('2026-12-01 · —')&&!trend.includes('NaN'));
assert(Q.columnTrendHtml({days:[]},'round').includes('ยังไม่มีตัวอย่าง'));
console.log('PASS: regular game coverage and daily column trend gaps');
const games={eligible:2,valid:1,missing:1,gapCount:1,gaps:[{id:'m',date:'2026-12-08',a:'<A>',b:'B',category:'MS',provider:'<P>',reason:'missing_games'}],categories:[{category:'MS',eligible:2,valid:1,missing:1}],providers:[{provider:'<P>',eligible:2,valid:1,missing:1}],reasons:{missing_games:1}};
assert(Q.gameQualityHtml(games).includes('50.00% (1/2)'));
assert(Q.gameQualityHtml(games).includes('ไม่มีคะแนนรายเกม'));
assert(Q.gameQualityHtml(games).includes('&lt;A&gt;'));
assert(Q.gameQualityHtml(games).includes('&lt;P&gt;'));
assert(Q.gameQualityHtml({...games,gapCount:9}).includes('รายงานคะแนนไม่สอดคล้องกัน'));
assert(Q.gameQualityHtml(null).includes('ยังไม่มีรายงาน'));
assert(!Q.gameQualityHtml({eligible:0,valid:0,missing:0,gapCount:0,gaps:[],categories:[],providers:[],reasons:{}}).includes('NaN'));
console.log('PASS: game-score gap report, empty and inconsistent counts, escaped match labels');
const period={start:'2026-12-07',end:'2026-12-13',partial:true,observedDays:2,records:4,confirmed:4,eligibleOdds:4,priced:1,eligibleGames:4,validGames:1,rankedBoth:1};
const periods={periodCoverage:{weekly:[period],daily:[]}};
assert.deepEqual(Q.periodRows(periods,'weekly'),[period]);
assert.deepEqual(Q.periodRows(periods,'daily'),[]);
assert.equal(Q.periodRows(periods,'monthly'),null);
assert.equal(Q.periodRows({periodCoverage:{weekly:[{...period,validGames:5}]}},'weekly'),null);
const periodView=Q.periodHtml([period]);assert(periodView.includes('25.00% (1/4)')&&periodView.includes('ยังไม่สิ้นสุด'));
assert(!Q.periodHtml([{...period,eligibleOdds:0,priced:0}]).includes('NaN'));
const periodExport=Q.periodCSV([period],'weekly','2026-12-08T01:00:00Z');
assert(periodExport.charCodeAt(0)===0xfeff&&periodExport.includes('"25.00"')&&periodExport.includes('"2026-12-07"'));
assert(Q.periodCSV([period],'=test','').includes("'=test"));
console.log('PASS: period coverage selector, invalid count rejection, ongoing period, zero denominator and CSV');
const groupBase={records:4,confirmed:2,eligibleOdds:4,priced:1,eligibleGames:2,validGames:1,rankedBoth:0,unconfirmed:1};
const groupDoc={coverageGroups:{last30:{total:groupBase,tournament:[{...groupBase,label:'<Open>',country:'THA'}]}}};
const groups=Q.groupRows(groupDoc,'last30','tournament','tha');
assert.equal(groups.length,1);
assert.equal(Q.groupRows(groupDoc,'last30','tournament','jpn').length,0);
assert.equal(Q.groupRows(groupDoc,'today','tournament'),null);
assert.equal(Q.groupRows({coverageGroups:{last30:{...groupDoc.coverageGroups.last30,total:{...groupBase,records:5}}}},'last30','tournament'),null);
assert(Q.groupHtml(groups,'tournament').includes('&lt;Open&gt;'));
assert(Q.groupHtml(groups,'tournament').includes('25.00% (1/4)'));
assert(Q.groupHtml(groups,'tournament').includes('50.00% (1/2)'));
assert(Q.groupHtml(groups,'tournament').includes('ไม่ใช่การยืนยันรหัสรายการ'));
assert(!Q.groupHtml([{...groups[0],eligibleOdds:0,priced:0}],'provider').includes('NaN'));
assert(Q.groupCSV(groups,'last30','tournament','2026-12-08T02:00:00Z').includes('"25.00"'));
assert(Q.groupCSV([{...groups[0],label:'=bad'}],'last30','tournament','').includes("'=bad"));
console.log('PASS: grouped coverage partitions, filters, bar indicators and filtered CSV');
const snapshotDoc={generatedAt:'2026-12-08T09:00:00+07:00',coverageTrend:[
 {...groupBase,generatedAt:'2026-12-08T06:00:00+07:00'},
 {...groupBase,generatedAt:'2026-12-08T08:00:00+07:00',validGames:0},
 {...groupBase,generatedAt:'2026-12-08T09:00:00+07:00',validGames:2},
 {...groupBase,generatedAt:'2026-12-08T10:00:00+07:00'},
 {...groupBase,generatedAt:'2026-12-08T07:00:00+07:00',validGames:3}
]};
const snapshotRows=Q.trendRows(snapshotDoc,'games');
assert.equal(snapshotRows.length,3);
assert.deepEqual(snapshotRows.map(r=>r.rate),[50,0,100]);
const snapshotHtml=Q.trendSnapshotHtml(snapshotRows,'games');
assert(snapshotHtml.includes('+50.00 จุดเปอร์เซ็นต์'));
assert(snapshotHtml.includes('100.00% (2/2)'));
assert.equal((snapshotHtml.match(/stroke-width="2"/g)||[]).length,1);
assert(!Q.trendSnapshotHtml(Q.trendRows({...snapshotDoc,coverageTrend:[{...groupBase,generatedAt:snapshotDoc.generatedAt,eligibleGames:0,validGames:0}]},'games'),'games').includes('NaN'));
assert.equal(Q.trendRows({},'games'),null);
console.log('PASS: hourly snapshot trend, actual gaps, delta and no-sample handling');
const edition={matched:21,unmatched:42,editionYearConflict:42,editionReviewGroupCount:1,editionReview:[{fixtureLabel:'<Open> 2024, MD',provider:'Scores24',fixtureYear:2024,matches:42,firstDate:'2026-12-08',lastDate:'2026-12-09',candidates:[{id:'tr_test',name:'2026 <Open>',from:'2026-12-08',to:'2026-12-13'}],sampleMatchIds:[{id:'m-test',date:'2026-12-08'}]}]};
const editionHtml=Q.calendarAuditHtml(edition);
assert(editionHtml.includes('ปีขัดแย้ง 42')&&editionHtml.includes('&lt;Open&gt;')&&editionHtml.includes('ไม่ใช่การเชื่อมโยงที่ยืนยันแล้ว'));
assert(editionHtml.includes('id=m-test'));
assert(Q.calendarAuditHtml(null).includes('ยังไม่มีรายงาน'));
assert.equal(Q.columnRows({columnGapsToday:[{column:'prizeMoneyWithCurrency',eligible:21,missing:21,sources:[]}]})[0].missing,21);
console.log('PASS: edition review rendering and calendar field coverage');
const sourceCounts={ok:1,partial:1,failed:2,deferred:5,not_configured:0,retained:8};
const sourcePerf={basis:'reported_scopes_not_http_requests',latestAt:'2026-12-08T12:01:00+07:00',latest:{'<API>':sourceCounts},totals:{'<API>':sourceCounts},history:[{}]};
assert(Q.sourcePerformanceHtml(sourcePerf).includes('25.00% (1/4)'));
assert(Q.sourcePerformanceHtml(sourcePerf).includes('&lt;API&gt;'));
assert(Q.sourcePerformanceHtml(sourcePerf,'totals').includes('รวมผลตรวจจริง 1 รอบ'));
assert(!Q.sourcePerformanceHtml({...sourcePerf,latest:{P:{ok:0,partial:0,failed:0,deferred:9,not_configured:1,retained:0}}}).includes('NaN'));
assert(Q.sourcePerformanceHtml(null).includes('ยังไม่มีรายงาน'));
console.log('PASS: source scope performance denominators and honest empty-state rendering');
const marketReview={basis:'source_attempt_audit_not_current_price_coverage',checkedAt:'2026-12-08T12:00:00+07:00',stale:true,days:{'2026-12-08':{scheduled:{fixtures:3,withExactTarget:2,reasonCounts:{ambiguous_identity:2,not_targeted:1}}}},quarantine:{blockedSlugs:1,affectedFixtures:2,details:[{slug:'<bad>',fixtureCount:2,fixtures:[{id:'x',date:'2026-12-08'}]}]}};
const marketHtml=Q.marketReviewHtml(marketReview,'2026-12-08');
assert(marketHtml.includes('66.67% (2/3)')&&marketHtml.includes('รายงานเก่ากว่า 1 ชั่วโมง')&&marketHtml.includes('&lt;bad&gt;')&&marketHtml.includes('id=x'));
assert(Q.marketReviewHtml(marketReview,'2026-12-09').includes('ยังไม่มีผลตรวจสำหรับวันที่เลือก'));
assert(Q.marketReviewHtml(null,'2026-12-08').includes('ยังไม่มีรายงาน'));
console.log('PASS: market review reasons, stale warning, escaped quarantine and date filtering');

const rankDaily={eligible:2,rankA:1,pointsA:1,rankB:0,pointsB:0,both:0,conflictingIds:1};
const rankHtml=Q.qualityHtml({...doc,dailyRankCoverage:{basis:'exact_daily_rank_projection',today:rankDaily,days:{'2026-12-08':rankDaily}}});
assert(rankHtml.includes('อันดับโลก / คะแนนสะสม A/B บนหน้ารายวันจริง')&&rankHtml.includes('50.00% (1/2)')&&rankHtml.includes('ID ขัดแย้ง 1'));
assert(!Q.qualityHtml({...doc,dailyRankCoverage:{basis:'exact_daily_rank_projection',today:{...rankDaily,eligible:0,rankA:0,pointsA:0},days:{}}}).includes('NaN'));
console.log('PASS: daily projection coverage panel and empty denominator');

const officialEvidence={disputedRows:42,uniqueOfficialCandidates:1,ambiguousOfficialCandidates:2,noOfficialCandidate:30,insufficientFixtureEvidence:9,automaticCorrections:0,examples:[{fixtureId:'<source>',officialFixtureId:'bwf-test',calendarId:'<calendar>',date:'2026-12-08',basis:'exact_full_names_kickoff_category_review_only'}]};
const evidenceHtml=Q.calendarAuditHtml({...edition,editionEvidenceReview:officialEvidence});
assert(evidenceHtml.includes('ตรวจหลักฐาน BWF สำหรับปีแข่งขันที่ขัดแย้ง'));
assert(evidenceHtml.includes('แก้ไขอัตโนมัติ 0 คู่')&&evidenceHtml.includes('71.43% (30/42)'));
assert(evidenceHtml.includes('&lt;source&gt;')&&evidenceHtml.includes('id=bwf-test')&&evidenceHtml.includes('&lt;calendar&gt;'));
assert(Q.calendarAuditHtml({...edition,editionEvidenceReview:{...officialEvidence,automaticCorrections:1}}).includes('ไม่สอดคล้องกัน'));
assert(Q.calendarAuditHtml({...edition,editionEvidenceReview:{...officialEvidence,noOfficialCandidate:29}}).includes('ไม่สอดคล้องกัน'));
assert(Q.calendarAuditHtml(edition).includes('รายงานรุ่นเดิม'));
assert(!Q.calendarAuditHtml({...edition,editionYearConflict:0,editionEvidenceReview:{disputedRows:0,uniqueOfficialCandidates:0,ambiguousOfficialCandidates:0,noOfficialCandidate:0,insufficientFixtureEvidence:0,automaticCorrections:0,examples:[]}}).includes('NaN'));
console.log('PASS: edition evidence dashboard, count consistency, safe review links and zero denominators');

assert(!Q.calendarAuditHtml({...edition,editionEvidenceReview:{...officialEvidence,examples:[{...officialEvidence.examples[0],date:'invalid-date'}]}}).includes('id=bwf-test'));

const cross={schema:1,status:'observed',scope:'stored_cross_date_source_id_review_only',checkedAt:'2026-12-09T03:33:00Z',asOf:'2026-12-09',requestedDays:7,observedDays:7,missingDates:[],storedRows:430,crossDateSourceIdGroups:16,affectedStoredRows:32,groupsWithCompletedRow:0,cancellationScopeGroups:16,groupsByProvider:{Scores24:16},affectedRowsByDate:{'2026-12-08':16,'2026-12-09':16},affectedStatusByDate:{'2026-12-08':{scheduled:16},'2026-12-09':{cancelled:16}},reviewActionCounts:{hold_status_review:16},cancellationEvidenceCounts:{cancellation_observed_after_schedule:16},automaticCorrections:0,requestsAttempted:0};
const crossNow=Date.parse('2026-12-09T03:34:00Z');
const crossHtml=Q.crossDateReviewHtml(cross,crossNow);
assert(crossHtml.includes('16 กลุ่ม')&&crossHtml.includes('7.44% (32/430)')&&crossHtml.includes('พบข้อมูลยกเลิกหลังข้อมูลโปรแกรม'));
assert(Q.crossDateReviewHtml(cross,crossNow+7200000).includes('รายงานเกิน 1 ชั่วโมง'));
assert(Q.crossDateReviewHtml({...cross,status:'partial_archive',observedDays:6,missingDates:['2026-12-03']},crossNow).includes('ขาดไฟล์ 2026-12-03'));
assert(Q.crossDateReviewHtml({...cross,status:'archive_unavailable_or_invalid'},crossNow).includes('อ่านคลังข้อมูลข้ามวันไม่สำเร็จ'));
assert(Q.crossDateReviewHtml({...cross,affectedStoredRows:33},crossNow).includes('ยังไม่มีรายงาน'));
assert(Q.crossDateReviewHtml({...cross,automaticCorrections:1},crossNow).includes('ยังไม่มีรายงาน'));
assert(Q.crossDateReviewHtml(cross,crossNow-120000).includes('ยังไม่มีรายงาน'));
assert(Q.crossDateReviewHtml({...cross,groupsByProvider:{'<unsafe>':16}},crossNow).includes('&lt;unsafe&gt;'));
console.log('PASS: cross-date monitor scope, stale, partial/invalid archive, aggregate consistency and escaping');

const trend1={...cross,checkedAt:'2026-12-09T02:33:00Z'};
const trend2={...cross,checkedAt:'2026-12-09T03:33:00Z',crossDateSourceIdGroups:15,cancellationScopeGroups:15,affectedStoredRows:30};
const crossTrend=Q.crossDateTrendHtml([trend1,trend2],crossNow);
assert(crossTrend.includes('ผลตรวจจริง 2 รอบ')&&crossTrend.includes('-1 กลุ่ม')&&crossTrend.includes('การลดลงไม่ใช่หลักฐาน'));
assert(Q.crossDateTrendHtml([trend2,{...trend2,checkedAt:'2026-12-09T03:34:00Z'}],crossNow).includes('ผลตรวจจริง 1 รอบ'));
assert(Q.crossDateTrendHtml([{...trend1,status:'partial_archive'},{...trend2,affectedStoredRows:999}],crossNow).includes('ยังไม่มีประวัติ'));
assert(Q.crossDateTrendHtml([{...trend2,checkedAt:'2026-12-09T04:33:00Z'}],crossNow).includes('ยังไม่มีประวัติ'));
assert(Q.crossDateTrendHtml([trend1],crossNow+8*86400000).includes('ยังไม่มีประวัติ'));
console.log('PASS: cross-date trend observed samples, deduplication, future/stale/partial rejection and rolling-window caveat');

const retentionReview={scope:'same_source_id_history_projection',checkedAt:'2026-12-09T04:54:32Z',canonicalInputsChanged:false,requestsAttempted:0,counts:{cross_date_identity_conflict:30,same_id_identity_conflict:40},conflictDiagnostics:{groups:70,groupsWithCompletedObservation:5,groupsWithValidFinal:3,fieldCounts:{date:30,start:30,gender:40},fieldPatterns:{'date+start':30,gender:40}}};
const retentionNow=Date.parse('2026-12-09T05:00:00Z');
const retentionHtml=Q.historyRetentionHtml(retentionReview,retentionNow);
assert(retentionHtml.includes('หลักฐานขัดแย้ง 70')&&retentionHtml.includes('ผ่านเงื่อนไข 3')&&retentionHtml.includes('เวลาแข่งขัน'));
assert(Q.historyRetentionHtml({...retentionReview,conflictDiagnostics:{...retentionReview.conflictDiagnostics,groups:71}},retentionNow).includes('ยังไม่มีรายงาน'));
assert(Q.historyRetentionHtml({...retentionReview,conflictDiagnostics:{...retentionReview.conflictDiagnostics,fieldCounts:{date:29,start:30,gender:40}}},retentionNow).includes('ยังไม่มีรายงาน'));
assert(Q.historyRetentionHtml(retentionReview,retentionNow+7200000).includes('รายงานเกิน 1 ชั่วโมง'));
assert(Q.historyRetentionHtml(retentionReview,retentionNow-3600000).includes('ยังไม่มีรายงาน'));
assert(Q.historyRetentionHtml({...retentionReview,canonicalInputsChanged:true},retentionNow).includes('ยังไม่มีรายงาน'));
console.log('PASS: history retention monitor counts, conflicting field partitions, stale and invalid evidence');

const recoveryReview={scope:'same_source_id_history_projection',canonicalInputsChanged:false,requestsAttempted:0,resultRecoveryReview:{groups:70,groupsWithValidFinal:54,reasons:{no_valid_final:16,identity_unconfirmed:11,same_day_consistent_final_candidate:40,cross_day_consistent_final_candidate:3},candidateGameEvidence:{consistent_valid_game_series_candidate:43},automaticCorrections:0,publicationEnabled:false},resultPreviewCounts:{eligible:40,attached:39,excludedByCanonicalBinding:1,confirmedResultsAdded:0}};
const recoveryHtml=Q.resultRecoveryHtml(recoveryReview);
assert(recoveryHtml.includes('คะแนนรายเกมสอดคล้อง 43')&&recoveryHtml.includes('39 / 40')&&recoveryHtml.includes('ผลยืนยันที่เพิ่ม 0'));
assert(Q.resultRecoveryHtml({...recoveryReview,resultPreviewCounts:{...recoveryReview.resultPreviewCounts,attached:40}}).includes('ยังไม่มีรายงาน'));
assert(Q.resultRecoveryHtml({...recoveryReview,resultPreviewCounts:{...recoveryReview.resultPreviewCounts,confirmedResultsAdded:1}}).includes('ยังไม่มีรายงาน'));
assert(Q.resultRecoveryHtml({...recoveryReview,resultRecoveryReview:{...recoveryReview.resultRecoveryReview,publicationEnabled:true}}).includes('ยังไม่มีรายงาน'));
console.log('PASS: result recovery preview counters, unconfirmed status and count consistency');

const calendarFields=['tournamentCalendarId','hostCountryCode','hostCity','tournamentLevel','tournamentSeries','venue','prizeMoneyAmount','prizeMoneyWithCurrency'];
const calendarMetric={currentFresh:{available:1,eligible:10},validAtBoardAttempt:{available:3,eligible:10},retainedOnlyAvailable:3};
const historicalCalendar={status:'historical_calendar_evidence_coverage',historicalEvidenceNotCurrentFreshness:true,productionWrites:0,requestsAttempted:0,publicationEnabled:false,checkedAt:'2026-12-10T09:00:00Z',requestedDates:30,observedDates:29,missingDates:['2026-11-10'],retainedFixtureOccurrences:10,columns:Object.fromEntries(calendarFields.map(k=>[k,calendarMetric]))};
const calendarNow=Date.parse('2026-12-10T09:30:00Z');
const historicalHtml=Q.historicalCalendarHtml(historicalCalendar,calendarNow);
assert(historicalHtml.includes('29/30')&&historicalHtml.includes('30.00% (3/10)')&&historicalHtml.includes('10.00% (1/10)'));
assert(Q.historicalCalendarHtml(historicalCalendar,calendarNow+3600000).includes('รายงานเกิน 1 ชั่วโมง'));
assert(Q.historicalCalendarHtml({...historicalCalendar,productionWrites:1},calendarNow).includes('ยังไม่มีรายงาน'));
assert(Q.historicalCalendarHtml({...historicalCalendar,observedDates:30},calendarNow).includes('ยังไม่มีรายงาน'));
assert(Q.historicalCalendarHtml({...historicalCalendar,columns:{}},calendarNow).includes('ยังไม่มีรายงาน'));
assert(Q.historicalCalendarHtml({status:'archive_unavailable_or_invalid'},calendarNow).includes('ไม่สำเร็จ'));
console.log('PASS: historical calendar monitor separate freshness clocks, missing dates and invalid reports');

const healthNow=Date.parse('2026-12-10T09:00:00Z');
const boardHealth={status:'exact_day_provider_board_health',scope:'exact_bangkok_day_dated_board_only',date:'2026-12-10',checkedAt:'2026-12-10T09:00:00Z',sourceIndexAt:'2026-12-10T08:55:00Z',sourceIndexStale:false,requestsAttempted:0,fixtureFreshnessVerified:false,providers:[{provider:'Scores24',state:'recent_full_observation',attemptStatus:'deferred',lastUsableAt:'2026-12-10T08:30:00Z',ageSeconds:1800,lastUsableRows:0},{provider:'Betapilive',state:'no_usable_observation',attemptStatus:'failed',lastUsableAt:null,ageSeconds:null,lastUsableRows:null}]};
const boardHealthHtml=Q.providerBoardHealthHtml(boardHealth,healthNow);
assert(boardHealthHtml.includes('deferred')&&boardHealthHtml.includes('30 นาที')&&boardHealthHtml.includes('<td>0</td>')&&boardHealthHtml.includes('ไม่มีข้อมูลที่ใช้ได้'));
assert(Q.providerBoardHealthHtml(boardHealth,healthNow+7200000).includes('รายงานเกิน 1 ชั่วโมง'));
assert(Q.providerBoardHealthHtml({...boardHealth,fixtureFreshnessVerified:true},healthNow).includes('ยังไม่มีรายงาน'));
assert(Q.providerBoardHealthHtml(boardHealth,healthNow-1000).includes('ยังไม่มีรายงาน'));
console.log('PASS: exact-day provider board health, separate attempts and usable observations, valid zero rows and stale reports');
