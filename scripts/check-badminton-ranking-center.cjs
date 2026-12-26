const assert=require('node:assert/strict'),M=require('../dist/badminton-ranking-center.js');
const rows=[{bwfId:'1',name:'<A>',country:'THA',rank:10,points:300,monthChange:20,source:'https://example.invalid'},{bwfId:'2',name:'B',country:'JPN',rank:15,points:250,monthChange:null,source:'javascript:alert(1)'},{bwfId:'3',name:'C',country:'THA',rank:30,points:100,monthChange:-2}];
assert.equal(M.selectRows(rows,{country:'THA',top:20}).length,1);
assert.equal(M.selectRows(rows,{query:'b'})[0].bwfId,'2');
assert.equal(M.selectRows(rows,{sort:'monthChange'}).at(-1).bwfId,'2');
assert.equal(M.rising(rows).length,1);assert(M.table(rows).includes('&lt;A&gt;'));assert(!M.table(rows).includes('javascript:'));
assert.equal(M.sheets({discipline:'MS',date:'2026-11-24'},rows)[0].rows.length,4);
assert(M.movementChart(M.rising(rows),'monthChange','Rising').includes('+20'));
assert(require('node:fs').readFileSync('dist/sports-daily.js','utf8').includes("sport==='badminton'&&nav"));
console.log('PASS: ranking filters, movement, safe rendering and export');

assert.equal(M.falling(rows)[0].bwfId,'3');
assert(M.movementChart(M.falling(rows),'monthChange','Falling').includes('fill="#c53030"'));
assert.deepEqual(M.countryStats(rows).find(g=>g.country==='THA'),{country:'THA',count:2,top10:1,top100:2,points:400});
const hist={dates:['2026-11-10','2026-11-17','2026-11-24','2026-12-01'],participants:{'1':[['2026-11-10',25,100],['2026-11-24',10,300],['2026-12-01',5,500]]}};
const observed=M.historyRows(hist,'1','2026-11-24',52);
assert.deepEqual(observed.map(r=>r.rank),[25,null,10]);
assert.deepEqual(observed.map(r=>r.points),[100,null,300]);
assert(!M.historyChart(observed,'rank','Rank').includes('<line'));
assert(M.historyChart(observed,'points','Points').includes('300'));
assert.equal(M.historyRows(hist,'1','2026-11-24',2).length,2);
assert.equal(M.historyRows(hist,'constructor','2026-11-24').length,0);
assert(!M.historyChart([],'rank','Rank').includes('NaN'));
console.log('PASS: falling ranks, country stats, historical charts and missing observation gaps');

const health={checkedAt:'2026-12-01T12:00:00Z',status:'not_configured',files:0,acceptedFiles:0,storedObservations:0,categories:{MS:{latest:null,participants:0,boundParticipants:0,status:'missing'},WS:{latest:'2026-11-24',ageDays:7,participants:12,boundParticipants:2,status:'observed'}}};
const idx={categories:{MS:{latest:null},WS:{latest:'2026-11-17'}}};const hh=M.rankingHealthHtml(health,idx,Date.parse('2026-12-01T12:30:00Z'));
for(const d of ['MS','WS','MD','WD','XD'])assert(hh.includes(d+' ·'));
assert(hh.includes('ยังไม่มีไฟล์อันดับที่ได้รับอนุญาต')&&hh.includes('ดัชนีและรายงานไม่ตรงกัน')&&!hh.includes('NaN'));
assert(M.rankingHealthHtml(health,idx,Date.parse('2026-12-01T14:00:00Z')).includes('รายงานเกิน 1 ชม.'));
assert(M.rankingHealthHtml(null,idx).includes('ยังไม่มีรายงาน'));
console.log('PASS: ranking source status, category coverage, freshness and mismatch warning');

const weeklyIndex={categories:{MS:{latest:'2026-12-01',dates:[{date:'2026-12-01',count:180,top200:174}]},WS:{latest:'2026-11-24',dates:[{date:'2026-11-24',count:150}]},MD:{latest:'2026-12-08'},WD:{latest:'2026-02-31'},XD:{latest:null}}};
const weekly=M.weeklyStatus(weeklyIndex,'2026-12-05');
assert.deepEqual(weekly.map(x=>x.discipline),['MS','WS','MD','WD','XD']);
assert.deepEqual(weekly.map(x=>x.status),['current','overdue','invalid','missing','missing']);
assert.equal(weekly[0].count,180);assert.equal(weekly[0].topPositions,174);assert.equal(weekly[1].topPositions,null);assert.equal(weekly[0].ageDays,4);
assert.equal(M.weeklyStatus(weeklyIndex,'2026-12-08')[0].status,'current');
assert.equal(M.weeklyStatus(weeklyIndex,'2026-12-09')[0].status,'overdue');
const wh=M.weeklyHtml(weeklyIndex,'2026-12-05','MD');
assert(wh.includes('174 / 200')&&wh.includes('1/5')&&wh.includes('data-ranking-category="MD" aria-pressed="true"'));
assert.equal(M.weeklyStatus(null,'2026-12-05').filter(x=>x.status==='missing').length,5);
const dailySrc=require('node:fs').readFileSync('dist/sports-daily.js','utf8');
assert(dailySrc.includes('sports.html?sport=badminton&section=ranking'));
assert(dailySrc.includes('standalone:true,category:q.get'));
console.log('PASS: dedicated ranking route, five disciplines, weekly freshness and missing/future data');

const styledRows=[{bwfId:'1',rank:1,name:'<Player>',country:'THA',points:1000,weekChange:2,archiveStats:{matches:4,wins:3,losses:1,winPct:75,opponentRankAvg:20.5,opponentRankSamples:2,pricedMatches:1}},{bwfId:'2',rank:2,name:'Pair',points:900,archiveStats:null}];
const styled=M.table(styledRows,{discipline:'MS',date:'2026-12-01'},'rank','asc');
assert(styled.includes('ชุดอันดับ BWF')&&styled.includes('วันเกิด')&&styled.includes('ส่วนสูง')&&styled.includes('75%')&&styled.includes('20.5 (2)')&&styled.includes('ประกาศ 2026-12-01'));
assert(styled.includes('&lt;Player&gt;')&&styled.includes('data-rank-participant="1"')&&styled.includes('aria-sort="ascending"'));
assert.equal(M.selectRows(styledRows,{sort:'wins',direction:'desc'})[0].bwfId,'1');
assert.equal(M.selectRows(styledRows,{sort:'wins',direction:'asc'})[0].bwfId,'1');
assert.equal(M.selectRows(styledRows,{sort:'rank',direction:'desc'})[0].bwfId,'2');
const exported=M.sheets({discipline:'MS',date:'2026-12-01'},styledRows)[0].rows;
assert(exported[0].includes('Opponent rank sample')&&exported[1].at(-1)===1&&exported[2].at(-1)===null);
console.log('PASS: tennis-style rank table, sortable headers, archive statistics and export');

const weeklyExport=M.sheets({discipline:'MS',date:'2026-12-01',weeklyDate:null,previousDate:'2026-11-17'},[{bwfId:'1',rank:1,weekChange:null}])[0].rows;
assert.equal(weeklyExport[1][7],null);
assert(weeklyExport[0].includes('Weekly reference date'));
assert(M.table([]).includes('เปลี่ยนจากสัปดาห์ก่อน'));
console.log('PASS: weekly missing reference is not substituted with older publication');

for(const host of ['https://bwfbadminton.com/','https://bwfbadminton.com/rankings/','https://bwf.tournamentsoftware.com/','https://extranet-api.bwf.sport/'])assert(M.rankingHealthHtml(null,{}).includes('href="'+host+'"'));
assert(M.rankingHealthHtml(null,{}).includes('ไม่ใช่สถานะเชื่อมต่อ API'));
console.log('PASS: official BWF source links remain distinct from measured connectivity');

const sr=M.sportradarCatalogHtml();assert(sr.includes('19 รายการ')&&sr.includes('ranking.type_id')&&sr.includes('competitor.players.player.date_of_birth')&&sr.includes('competitor_ranking.points'));
for(const key of ['profile','daily','history','tournament','bracket','timeline','probability','derived']){const h=M.sportradarCatalogHtml(key);assert(h.includes('<table')&&h.includes('สถานะ'));assert(!h.includes('api.sportradar.com/badminton/trial'))}
assert(M.sportradarCatalogHtml('history').includes('30 แมตช์'));assert(M.sportradarCatalogHtml('derived').includes('ต้องมีหลักฐานเพิ่ม'));assert(M.sportradarCatalogPanel().includes('ไม่มีข้อมูล Trial จริง'));assert(M.sportradarCatalogHtml('<script>')===sr);
console.log('PASS: schema-only Sportradar field catalog, nine data groups and no trial API calls');

const cm=M.columnCompleteness([{bwfId:'1',name:'Test',country:'THA',rank:1,points:0,source:'https://bwfbadminton.com/rankings/',weekChange:0,archiveStats:{matches:0,wins:0,losses:0,winPct:null,opponentRankAvg:null,pricedMatches:0}},{bwfId:'2',name:'Other',rank:2,points:10,archiveStats:{opponentRankAvg:20,opponentRankSamples:0}}]);
const metric=k=>cm.find(m=>m.label===k);
assert.equal(metric('คะแนนสะสม').pct,100);assert.equal(metric('ประเทศ').pct,50);assert.equal(metric('Δ อันดับสัปดาห์').present,1);assert.equal(metric('แมตช์ในคลัง').pct,50);assert.equal(metric('อันดับคู่แข่งเฉลี่ย').present,0);assert.equal(metric('วันเกิด').pct,null);assert.equal(metric('วันเกิด').total,null);
assert(M.columnCompleteness([]).every(m=>m.pct===null));assert(M.completenessHtml([],null).includes('ไม่สามารถคำนวณ'));assert(M.completenessHtml([],{date:'2026-12-01',discipline:'MS'}).includes('ตัวหาร 0'));assert(M.completenessHtml([{name:'<script>'}],{date:'<script>',discipline:'MS'}).includes('&lt;script&gt;'));
assert(M.completenessHtml(styledRows,{date:'2026-12-01',discipline:'MS'}).includes('badminton-api-budget.html'));console.log('PASS: ranking column completeness, filtered denominator, genuine zero, unsupported and unknown values');

const guide=M.importGuideHtml();const template=guide.match(/href="(data:text\/csv;charset=utf-8,[^"]+)"/)[1];assert.equal(decodeURIComponent(template.split(',').slice(1).join(',')),'\uFEFFpublishedDate,discipline,bwfId,participantKey,rank,points,source,name,country\r\n');assert(guide.includes('download="bwf-ranking-template.csv"'));assert(guide.includes('--weekly-inbox --authorized --preflight'));assert(guide.includes('--inbox-folder ../approved-ranking-export'));assert(guide.includes('ไม่ใช่การอัปโหลดจากหน้าเว็บ'));assert(M.rankingHealthHtml(null,{}).includes('CSV Template &amp; Preflight'));console.log('PASS: first import guide, header-only template, permission and offline preflight instructions');

const hcIndex={schema:1,categories:Object.fromEntries(['MS','WS','MD','WD','XD'].map(k=>[k,{dates:[]}]))};
for(const k of ['MS','WS','MD','WD','XD'])hcIndex.categories[k].dates.push({date:'2026-11-24',count:10},{date:k==='XD'?'2026-12-02':'2026-12-01',count:20});
hcIndex.categories.MS.dates.push({date:'2026-12-07',count:30},{date:'2026-11-25',count:5});
const hc=M.historyCoverage(hcIndex,'2026-12-07',12);
assert.equal(hc.periods.length,12);assert.equal(hc.periods.at(-1).start,'2026-11-30');assert.equal(hc.allFiveWeeks,2);assert.equal(hc.sameDateWeeks,1);assert.equal(hc.summary[0].observations,35);assert.equal(hc.summary[0].present,2);assert.equal(hc.summary[0].missing,10);
assert.equal(hc.periods.at(-2).cells.MS.publications,2);
assert.equal(M.historyCoverage(null,'2026-12-07',12),null);
const empty={schema:1,categories:Object.fromEntries(['MS','WS','MD','WD','XD'].map(k=>[k,{dates:[]}]))};
assert.equal(M.historyCoverage(empty,'2026-12-07',26).allFiveWeeks,0);
assert(M.historyCoverageHtml(empty,'2026-12-07',26).includes('0 / 130'));
assert(M.historyCoverageHtml(null,'2026-12-07',26).includes('ไม่สามารถคำนวณ'));
const invalid=JSON.parse(JSON.stringify(hcIndex));invalid.categories.MS.dates.push({date:'2026-12-08',count:1});assert.equal(M.historyCoverage(invalid,'2026-12-07',12),null);
invalid.categories.MS.dates.pop();invalid.categories.MS.dates.push({date:'2026-11-24',count:10});assert.equal(M.historyCoverage(invalid,'2026-12-07',12),null);
assert.equal(M.historyCoverage(empty,'2027-01-04',12).periods.at(-1).end,'2027-01-03');
console.log('PASS: completed-week history coverage, same-date alignment, missing index, future/duplicate rejection and calendar-year boundary');

const ih={mode:'incremental_inbox',checkedAt:'2026-12-07T08:00:00Z',status:'ok',files:4,acceptedFiles:4,checkedFiles:2,unchangedFiles:1,pendingNewFiles:0,deferredRecheckFiles:2,newObservations:1,storedObservations:4,rejected:[]};
const at=Date.parse('2026-12-07T08:30:00Z');
assert.equal(M.incrementalHealth(ih,at).state,'new_data');
assert.equal(M.incrementalHealth({...ih,newObservations:0},at).state,'rotating');
assert.equal(M.incrementalHealth({...ih,checkedFiles:4,deferredRecheckFiles:0,newObservations:0},at).state,'up_to_date');
assert.equal(M.incrementalHealth({...ih,status:'partial',acceptedFiles:3,pendingNewFiles:1,deferredRecheckFiles:1},at).state,'attention');
assert.equal(M.incrementalHealth({...ih,status:'partial',acceptedFiles:3,rejected:[{reason:'ValueError'}]},at).state,'attention');
assert.equal(M.incrementalHealth({...ih,files:0,acceptedFiles:0,checkedFiles:0,unchangedFiles:0,deferredRecheckFiles:0,newObservations:0,storedObservations:0,status:'not_configured'},at).state,'waiting_source');
assert.equal(M.incrementalHealth(ih,at+3600000).state,'stale');
assert.equal(M.incrementalHealth({...ih,acceptedFiles:7},at).state,'invalid');
assert.equal(M.incrementalHealth({status:'ok'},at).state,'unavailable');
assert(M.incrementalHealthHtml(ih,at).includes('ไฟล์เดิมรอตรวจรอบถัดไป'));
assert(M.incrementalHealthHtml(ih,at).includes('ไม่ใช่การเชื่อมต่อ API โดยตรง'));
assert(M.rankingHealthHtml({...health,...ih},idx,at).includes('Automatic Incremental Update'));
console.log('PASS: incremental inbox monitoring, pending work, retained receipts, stale and missing report distinction');
assert(M.incrementalHealthHtml({...ih,receiptReset:true},at).includes('ซ่อมคิวตรวจสอบอัตโนมัติ'));
assert(!M.incrementalHealthHtml(ih,at).includes('ซ่อมคิวตรวจสอบอัตโนมัติ'));
assert(M.rankingHealthHtml({...health,status:'failed',storedObservations:null},idx,at).includes('แสดงข้อมูลอันดับเดิมที่เคยเผยแพร่'));
assert(!M.rankingHealthHtml({...health,status:'not_configured',storedObservations:0},idx,at).includes('แสดงข้อมูลอันดับเดิมที่เคยเผยแพร่'));
assert(M.incrementalHealthHtml({...ih,backupRestored:true,backupStatus:'verified'},at).includes('กู้คืนคลังอันดับจาก Backup'));
assert(M.incrementalHealthHtml({...ih,backupStatus:'failed'},at).includes('สร้างสำเนาไม่สำเร็จ'));
assert(!M.incrementalHealthHtml(ih,at).includes('กู้คืนคลังอันดับจาก Backup'));
assert(M.incrementalHealthHtml({...ih,backupRestored:true,backupGeneration:'previous'},at).includes('สำเนารุ่นก่อนหน้า'));
assert(M.incrementalHealthHtml({...ih,backupRestored:true,backupGeneration:'latest'},at).includes('สำเนาล่าสุด'));
assert(M.incrementalHealthHtml({...ih,integrityStatus:'restored_history',recoveredObservations:3},at).includes('กู้คืนประวัติอันดับที่ขาดหาย · จำนวนรายการ 3'));
assert(M.incrementalHealthHtml({...ih,integrityStatus:'consistent'},at).includes('ไม่ใช่ความครบถ้วนของ BWF ทั้งหมด'));
assert(M.rankingHealthHtml({...health,status:'failed',storedObservations:null,integrityStatus:'conflict'},idx,at).includes('ข้อมูลอันดับขัดแย้งกับ Backup'));

const liveEvidence={"schema":1,"scope":"public_example_connection_only","checkedAt":"2026-12-08T01:54:02.974462+00:00","requestedIds":2,"requestsAttempted":2,"lookup":"response_valid","profile":"response_valid","candidateCount":2,"profileFieldCount":8,"profileFieldTotal":8,"runId":47966295934,"jobId":147140981702};
const liveAt=Date.parse('2026-12-08T02:30:00Z');
const liveHtml=M.freeSourceEvidenceHtml(liveEvidence,liveAt);
assert(liveHtml.includes('2 / 2')&&liveHtml.includes('8 / 8')&&liveHtml.includes('47966295934/job/147140981702'));
assert(liveHtml.includes('ไม่ใช่สถานะ API ปัจจุบัน')&&liveHtml.includes('ไม่ใช่ความครบถ้วนของนักกีฬาทั้งหมด'));
assert(M.freeSourceEvidenceHtml({...liveEvidence,profileFieldCount:9},liveAt).includes('ยังไม่มีหลักฐาน'));
assert(M.freeSourceEvidenceHtml(liveEvidence,liveAt-86400000).includes('ยังไม่มีหลักฐาน'));
assert(M.rankingHealthHtml(null,{},liveAt).includes('47966295934'));
assert(M.rankingHealthHtml({...health,status:'not_configured',storedObservations:0},idx,liveAt).includes('ยังไม่มีไฟล์อันดับที่ได้รับอนุญาต'));
console.log('PASS: historical live diagnostic evidence distinct from ranking/source health');

const unifiedEvidence={schema:1,scope:'historical_unified_view_only',checkedAt:'2026-12-08T15:14:51.885856+00:00',earliestVisibleDate:'1990-01-01',latestVisibleDate:'2025-05-05',selectedViewDate:'2025-05-05',dateOptions:1801,accepted:25,rejected:0,categoryCounts:{MS:25,WS:0,MD:0,WD:0,XD:0},requestsAttempted:1,officialBwf:false,publicationEnabled:false,publishedDate:null,runId:48091151412};
const unifiedAt=Date.parse('2026-12-08T15:15:00Z');
const unifiedHtml=M.unifiedSourceEvidenceHtml(unifiedEvidence,unifiedAt);
assert(unifiedHtml.includes('582 วัน')&&unifiedHtml.includes('1990-01-01')&&unifiedHtml.includes('48091151412'));
assert(unifiedHtml.includes('MS 25')&&unifiedHtml.includes('WS 0')&&unifiedHtml.includes('ไม่ใช้เติม BWF Ranking A/B'));
assert(M.unifiedSourceEvidenceHtml({...unifiedEvidence,accepted:26},unifiedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.unifiedSourceEvidenceHtml({...unifiedEvidence,latestVisibleDate:'2026-12-09'},unifiedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.unifiedSourceEvidenceHtml({...unifiedEvidence,officialBwf:true},unifiedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.unifiedSourceEvidenceHtml(unifiedEvidence,unifiedAt-86400000).includes('ยังไม่มีหลักฐาน'));
assert(M.rankingHealthHtml(null,{},unifiedAt).includes('582 วัน'));
assert(M.rankingHealthHtml(health,idx,unifiedAt).includes('582 วัน'));
console.log('PASS: historical Unified Rankings source evidence, age, count reconciliation and separate official rank status');

const datedEvidence={schema:1,scope:'third_party_reference_only',checkedAt:'2026-12-08T15:29:15.245683+00:00',displayedDate:'2026-12-08',accepted:100,rejected:0,requestsAttempted:1,officialBwfVerified:false,participantBindingVerified:false,publicationEnabled:false,runId:48094114868,categories:{MS:{accepted:100,keys:98,missingLinks:2},WS:{accepted:0,keys:0,missingLinks:0},MD:{accepted:0,keys:0,missingLinks:0},WD:{accepted:0,keys:0,missingLinks:0},XD:{accepted:0,keys:0,missingLinks:0}}};
const datedAt=Date.parse('2026-12-08T15:30:00Z');
const datedHtml=M.datedReferenceEvidenceHtml(datedEvidence,datedAt);
assert(datedHtml.includes('100 / 500')&&datedHtml.includes('20.00%')&&datedHtml.includes('98.00%')&&datedHtml.includes('48094114868'));
assert(datedHtml.includes('ตารางว่างไม่ได้แปลว่าไม่มีนักกีฬา')&&datedHtml.includes('ไม่ใช่ BWF Player ID'));
assert(M.datedReferenceEvidenceHtml(datedEvidence,datedAt+8*86400000).includes('ข้อมูลเก่าเกิน 7 วัน'));
assert(M.datedReferenceEvidenceHtml({...datedEvidence,accepted:101},datedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.datedReferenceEvidenceHtml({...datedEvidence,displayedDate:'2026-12-09'},datedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.datedReferenceEvidenceHtml({...datedEvidence,officialBwfVerified:true},datedAt).includes('ยังไม่มีหลักฐาน'));
assert(M.datedReferenceEvidenceHtml(datedEvidence,datedAt-86400000).includes('ยังไม่มีหลักฐาน'));
assert(M.rankingHealthHtml(null,{},datedAt).includes('100 / 500'));
assert(M.rankingHealthHtml(health,idx,datedAt).includes('100 / 500'));
console.log('PASS: dated ranking reference coverage, source-local identity gaps, stale date and separate official rank status');

const tokEvidence={schema:1,scope:'third_party_reference_only',checkedAt:'2026-12-08T15:51:36.607501+00:00',displayedDate:'2026-12-01',officialBwfVerified:false,participantBindingVerified:false,publicationEnabled:false,runId:48098704399,categories:{MS:[50,50,50],WS:[50,50,50],MD:[50,50,0],WD:[50,49,0],XD:[50,50,0]}};
const tokAt=Date.parse('2026-12-09T01:51:00Z');
const tokHtml=M.badmintokEvidenceHtml(tokEvidence,tokAt);
assert(tokHtml.includes('250 / 250')&&tokHtml.includes('249 / 250')&&tokHtml.includes('100 / 100')&&tokHtml.includes('48098704399')&&tokHtml.includes('ข้อมูลเก่าเกิน 7 วัน'));
assert(tokHtml.includes('ไม่ใช่อันดับ BWF ทางการ')&&tokHtml.includes('ลิงก์สมาชิกประเภทคู่ไม่ใช่รหัสคู่'));
assert(M.badmintokEvidenceHtml({...tokEvidence,categories:{...tokEvidence.categories,WD:[50,49,1]}},tokAt).includes('ยังไม่มีหลักฐาน'));
assert(M.badmintokEvidenceHtml({...tokEvidence,displayedDate:'2026-12-09'},tokAt).includes('ยังไม่มีหลักฐาน'));
assert(M.badmintokEvidenceHtml({...tokEvidence,publicationEnabled:true},tokAt).includes('ยังไม่มีหลักฐาน'));
assert(M.badmintokEvidenceHtml(tokEvidence,tokAt-86400000).includes('ยังไม่มีหลักฐาน'));
assert(M.rankingHealthHtml(null,{},tokAt).includes('250 / 250'));
assert(M.rankingHealthHtml(health,idx,tokAt).includes('249 / 250'));
console.log('PASS: measured Badmintok five-category reference, separate dates and no doubles identity inference');

const weekIndex={categories:{
 MS:{dates:[{date:'2027-01-10',count:10},{date:'2027-01-03',count:500},{date:'2026-12-29',count:499},{date:'2026-12-29',count:499}]},
 WS:{dates:[{date:'2027-01-04',count:500},{date:'2026-12-22',count:500},{date:'2026-02-31',count:5}]}
}};
const weeks=M.rankingWeeks(weekIndex,'2027-01-05');
assert.deepEqual(weeks.map(w=>w.start),['2027-01-04','2026-12-28','2026-12-21']);
assert.deepEqual(weeks[1],{start:'2026-12-28',end:'2027-01-03',dates:{MS:['2027-01-03','2026-12-29']}});
assert.equal(weeks[0].dates.MS,undefined);
assert.deepEqual(M.rankingWeeks(null,'2027-01-05'),[]);
const ranks=Array.from({length:205},(_,i)=>({bwfId:String(i+1),rank:i+1,weekChange:i===199?11:0}));
ranks.push({bwfId:'invalid',rank:0},{bwfId:'tie-at-200',rank:200});
const top200=M.selectRows(ranks,{top:500,sort:'rank',direction:'desc'});
assert.equal(top200.length,201); // Both entries tied for rank 200 are in scope.
assert.equal(M.selectRows(ranks).at(-1).rank,200);
assert.equal(M.selectRows(ranks,{top:50}).length,50);
assert.equal(M.rankingPage(top200,0).rows[0].rank,200);
assert.equal(M.rankingPage(top200,0).rows.length,100);
const last=M.rankingPage(top200,10);
assert.deepEqual([last.index,last.pages,last.rows.at(-1).rank],[2,3,1]);
const sheets=M.sheets({discipline:'WS',date:'2027-01-04'},top200)[0].rows;
assert.equal(sheets.length,202);
assert.equal(sheets.find(row=>row[2]==='200')[8],11);
assert(!sheets.some(row=>row[2]==='201'));
assert(M.table([{rank:1,bwfId:'1',weekChange:4},{rank:2,bwfId:'2',weekChange:-1},{rank:3,bwfId:'3',weekChange:0}]).includes('↑ +4'));
console.log('PASS: observed week selection across years, missing categories, Top 200 scope, ties, movement and export');

const route='https://example.invalid/sports.html?sport=badminton&section=ranking';
assert(M.rankingSourceView(route).official && M.rankingSourceView(route).html.includes('1–200'));
const topView=M.rankingSourceView(route+'&source=badmintok');
assert(!topView.official && topView.html.includes('src="https://badmintok.my/rankings"'));
assert(topView.html.includes('Badmintok · อันดับ 1–50') && topView.html.includes('sandbox="allow-scripts allow-same-origin"'));
assert(topView.html.includes('source=bwf'));
for(const deepLink of ['&category=WS','&week=2026-12-07','&source=bwf']){
 const view=M.rankingSourceView(route+deepLink);
 assert(view.official && !view.html.includes('<iframe'));
 assert(view.html.includes('source=badmintok'));
}
assert(!M.rankingSourceView(route+'&category=MS&source=badmintok').official);
const privateView=M.rankingSourceView(route+'&source=private');
assert(privateView.privateLibrary && !privateView.official && !privateView.html.includes('<iframe'));
assert(privateView.html.includes('source=badmintok') && privateView.html.includes('source=bwf'));
assert(privateView.html.includes('source=private" aria-current="page"'));
console.log('PASS: Badmintok Top 50 source, direct browser frame and preserved BWF deep links');


const dates=M.comparisonDates(weekIndex,'MS','2027-01-04','2027-01-05');
assert.deepEqual(dates.map(d=>d.date),['2027-01-03','2026-12-29']);
assert.deepEqual(M.comparisonDates(weekIndex,'WS','2026-12-22','2027-01-05'),[]);
const rankRow=(bwfId,rank,points,name=bwfId)=>({bwfId,rank,points,name,country:'THA'});
const old={schema:1,discipline:'MS',date:'2026-11-03',rows:[rankRow('1',30,100),rankRow('2',2,500),rankRow('3',5,200),rankRow('4',200,10),rankRow('6',7,50)]};
const current={schema:1,discipline:'MS',date:'2026-12-22',rows:[rankRow('1',10,250,'<A>'),rankRow('2',250,300),rankRow('3',5,210),rankRow('5',4,100),rankRow('6',8,55)]};
const comparison=M.compareSnapshots(current,old),byId=Object.fromEntries(comparison.rows.map(r=>[r.id,r]));
assert.deepEqual([byId[1].change,byId[1].pointsChange,byId[1].state],[20,150,'up']);
assert.deepEqual([byId[2].rank,byId[2].change,byId[2].state],[250,-248,'down']);
assert.equal(byId[3].state,'same');
assert.equal(byId[4].state,'prior_only');assert.equal(byId[4].change,null);
assert.equal(byId[5].state,'current_only');assert.equal(byId[5].priorRank,null);
assert.deepEqual(M.comparisonRows(comparison,'down').map(r=>r.id),['6','2']);
assert.deepEqual(M.comparisonRows(comparison,'','<A>','THA').map(r=>r.id),['1']);
assert(M.comparisonHtml(comparison,comparison.rows).includes('&lt;A&gt;'));
assert(M.comparisonHtml(comparison,comparison.rows).includes('ไม่ได้ยืนยันว่าเข้าอันดับใหม่หรือหลุดอันดับโลก'));
assert.equal(M.comparisonSheet(comparison).rows.find(r=>r[3]==='1')[8],20);
assert.throws(()=>M.compareSnapshots(current,{...old,discipline:'WS'}));
assert.throws(()=>M.compareSnapshots(current,{...old,date:current.date}));
assert.throws(()=>M.compareSnapshots(current,{...old,rows:[...old.rows,old.rows[0]]}));
assert.throws(()=>M.compareSnapshots(current,{...old,rows:[rankRow('1',0,10)]}));
assert.throws(()=>M.compareSnapshots(current,{...old,rows:[rankRow('1',1,-1)]}));
console.log('PASS: arbitrary dated comparison, exact stable identities, missing sides, out-of-range movement, filters, CSV and safe rendering');
assert.deepEqual(M.comparisonRows(comparison,'dropped').map(r=>r.id),['2']);
assert.deepEqual(M.comparisonRows(comparison,'unknown').map(r=>r.id),['5','4']);
assert.equal(M.comparisonSheet(comparison).rows.find(r=>r[3]==='2').at(-1),'dropped');
{
 const full=Array.from({length:200},(_,i)=>rankRow(String(i+1),i+1,200-i));
 const updated=[...full.slice(0,199),rankRow('999',200,1)];
 const diff=M.compareSnapshots({...current,rows:updated},{...old,rows:full});
 assert.deepEqual(M.comparisonRows(diff,'entered').map(r=>r.id),['999']);
 assert.deepEqual(M.comparisonRows(diff,'dropped').map(r=>r.id),['200']);
 assert(M.comparisonHtml(diff,diff.rows).includes('เข้าใหม่ใน 200 อันดับแรก 1'));
 assert(M.comparisonHtml(diff,diff.rows).includes('หลุด 200 อันดับแรก 1'));
 const md={...current,discipline:'MD',rows:[rankRow('101+2',30,250)]};
 const prior={...old,discipline:'MD',rows:[rankRow('2+101',222,30)]};
 const pairs=M.compareSnapshots(md,prior);
 assert.deepEqual(M.comparisonRows(pairs,'entered').map(r=>r.id),['2+101']);
 for(const html of [M.comparisonHtml(pairs,pairs.rows),M.table(md.rows,md)]){
  assert(html.includes('https://bwfbadminton.com/player/101'));
  assert(html.includes('https://bwfbadminton.com/player/2'));
 }
 assert.throws(()=>M.compareSnapshots({...md,rows:[...md.rows,...prior.rows]},prior));
 for(const id of ['1','2+2','1+','1+02','x+y'])assert.throws(()=>M.compareSnapshots({...md,rows:[rankRow(id,1,40)]},prior));
}
console.log('PASS: separate Top 200 entry and exit, uncertain partial list, exact doubles identity, profile links and export');
