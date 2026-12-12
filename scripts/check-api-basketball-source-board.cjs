const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c={window:{},Intl,Date,Set,URLSearchParams};vm.createContext(c);
vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),c);
const render=c.window.RallybookSports.apiBasketballBoard,date='2026-12-01';
const row={id:'api-basketball-10',provider:'API-Basketball',date,a:'<Alpha>',b:'Beta',status:'completed',score:[80,60],periodScores:[[20,20,20,20],[15,15,15,15]],canonicalId:'m1',mappingStatus:'matched'};
const doc={sport:'basketball',provider:'API-Basketball',sourceOnly:true,date,checkedAt:'2026-12-01T03:00:00Z',matches:[row,{...row,id:'api-basketball-11',canonicalId:null,mappingStatus:'participant_or_competition_unresolved'},row]};
const html=render(doc,date);
assert(html.includes('2 นัด'));assert(html.includes('ตรงกับตารางหลัก 1 นัด'));assert(html.includes('ยังไม่ยืนยันการจับคู่ 1 นัด'));assert(html.includes('&lt;Alpha&gt;'));assert(html.includes('80 : 60'));assert(html.includes('Q4 20:15'));assert(!html.includes('<Alpha>'));assert.equal(render(doc,'2026-12-02'),'');assert.equal(render({...doc,sourceOnly:false},date),'');
console.log('PASS: separate API source board, unique IDs, cross-source counts, escaped team names, periods and date binding');

const canonicalSeason={...row,id:'espn-basketball-10',provider:'ESPN',competition:'NBA',aId:'1',bId:'2',
  espnSeason:{year:2027,displayName:'2026-27'},fieldEvidence:{espnSeason:{provider:'ESPN',basis:'explicit_espn_event_season',verificationStatus:'verified',
    sourceMatchId:'10',teamIds:['1','2'],source:'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20261201&limit=1000'}}};
const daily=c.window.RallybookSports;
assert(daily.rowCells(canonicalSeason,'basketball')[1].includes('ฤดูกาล 2026-27'));
assert(!daily.rowCells({...canonicalSeason,bId:'3'},'basketball')[1].includes('ฤดูกาล 2026-27'));
assert(!daily.rowCells({...canonicalSeason,sourceConflicts:true},'basketball')[1].includes('ฤดูกาล 2026-27'));
assert(!daily.rowCells(canonicalSeason,'volleyball')[1].includes('ฤดูกาล 2026-27'));
console.log('PASS: Basketball Daily shows an explicit season for its ordered ESPN fixture only');

const tableEvidence={provider:'API-Basketball',source:'https://api-sports.io/sports/basketball',basis:'latest_source_only_table_not_at_kickoff',leagueId:'12',season:'2026-2027',teamId:'137',stage:'Regular',group:'East',checkedAt:'2026-12-01T02:00:00Z',rank:3,played:10,wins:6,losses:4,winPct:99};
const linked={...row,aId:137,bId:138,leagueId:'12',season:'2026-2027',sourceStandings:[tableEvidence,{...tableEvidence,teamId:'138',rank:null,wins:4,losses:6}]};
const standingsHtml=render({...doc,matches:[linked]},date);
assert(standingsHtml.includes('อันดับล่าสุดที่ยืนยัน 1 / 2 ฝั่ง'));
assert(standingsHtml.includes('สถิติชนะ/แพ้ 2 / 2 ฝั่ง'));
assert(standingsHtml.includes('60.00%')&&standingsHtml.includes('40.00%'));
assert(!standingsHtml.includes('99.00%'));
assert(standingsHtml.includes('ไม่ใช่อันดับ ณ เวลาแข่งขัน'));
for(const patch of [{teamId:'999'},{leagueId:'99'},{season:'2025-2026'},{checkedAt:'2026-12-02T00:00:00Z'},{checkedAt:'2026-11-20T00:00:00Z'},{basis:'historical'},{group:''}]){
 const bad=render({...doc,matches:[{...linked,sourceStandings:[{...tableEvidence,...patch},null]}]},date);
 assert(bad.includes('อันดับล่าสุดที่ยืนยัน 0 / 2 ฝั่ง')&&bad.includes('สถิติชนะ/แพ้ 0 / 2 ฝั่ง'));
}
const contradictory=render({...doc,matches:[{...linked,sourceStandings:[{...tableEvidence,played:11},null]}]},date);
assert(contradictory.includes('อันดับล่าสุดที่ยืนยัน 1 / 2 ฝั่ง')&&contradictory.includes('สถิติชนะ/แพ้ 0 / 2 ฝั่ง'));
console.log('PASS: native standings identity, coherent record, source timestamp, separate coverage and missing rank');

const catalogue=c.window.RallybookSports.apiBasketballCatalogue;
const catalogueDoc={provider:'API-Basketball',coverageIsEntitlement:false,leagues:Array.from({length:55},(_,i)=>({leagueId:String(i+1),country:i===0?'USA':'France',name:i===0?'NBA':'League '+i,seasons:[{season:'2026-2027',coverage:{standings:true,odds:false}},{season:'2024',coverage:{odds:i===0}}]}))};
let all=catalogue(catalogueDoc);assert.equal(all.leagues,55);assert.equal(all.seasonCount,110);assert.equal(all.total,110);assert.equal(all.rows.length,50);assert.equal(catalogue(catalogueDoc,{page:8}).rows.length,10);assert.equal(catalogue(catalogueDoc,{query:'nba',season:'2024',coverage:'odds'}).total,1);assert.equal(catalogue(catalogueDoc,{season:'2026-2027',coverage:'odds'}).total,0);assert.equal(catalogue({...catalogueDoc,coverageIsEntitlement:true}).total,0);
console.log('PASS: source league catalogue filters, explicit provider coverage, pagination and entitlement distinction');
const halfRow={...row,periodScores:[[30,35,10],[35,30,7]],halfScores:[[30,35],[35,30]],halfScoreBasis:'reported_halves',score:[75,72]};
const halves=render({...doc,matches:[halfRow]},date);
assert(halves.includes('H1 30:35') && halves.includes('H2 35:30') && halves.includes('OT1 10:7'));
assert(!halves.includes('Q1 30:35'));

const legacyNCAA={...row,leagueId:'116',halfScores:[[40,30],[40,30]],halfScoreBasis:'verified_quarter_sum'};
for(const ncaa of [legacyNCAA,{...legacyNCAA,periodScoreBasis:'provider_slots_unverified_format',halfScores:null,halfScoreBasis:null},{...legacyNCAA,leagueId:116},{...legacyNCAA,leagueId:undefined,periodScoreBasis:'provider_slots_unverified_format'}]){
 const h=render({...doc,matches:[ncaa]},date);
 assert(h.includes('ช่องต้นทาง 1 20:15')&&h.includes('ยังไม่ยืนยันรูปแบบช่วงคะแนน'));
 assert(!h.includes('Q1 20:15')&&!h.includes('H1 40:30')&&!h.includes('OT1'));
 assert(h.includes('80 : 60'));
}
const women=render({...doc,matches:[{...legacyNCAA,leagueId:'423',periodScoreBasis:'provider_reported_slots'}]},date);
assert(women.includes('Q4 20:15')&&women.includes('H1 40:30'));
console.log('PASS: NCAA men legacy/new raw slots are not labeled verified quarters or halves; women unaffected');

const recoveryHealth=c.window.RallybookSports.apiBasketballRecoveryHealth;
const health={schema:1,sport:'basketball',scope:'three_bangkok_dates_completed_result_fields',checkedAt:'2026-12-01T04:00:00Z',lastStoredSourceObservationAt:'2026-12-01T03:00:00Z',activeAlertCount:1,newAlertCount:0,days:[{date:'2026-11-29',canonicalStatus:'ok',completedRows:10,completeRows:8,trackedFields:4,reviewFields:1,conflictCount:1},{date:'2026-11-30',canonicalStatus:'ok',completedRows:0,completeRows:0,trackedFields:0,reviewFields:0,conflictCount:0},{date:'2026-12-01',canonicalStatus:'missing',completedRows:null,completeRows:null,trackedFields:null,reviewFields:null,conflictCount:null}]};
const now=Date.parse('2026-12-01T05:00:00Z'),h=recoveryHealth(health,date,now);
assert(h.includes('80.00%')&&h.includes('ยังไม่วัด')&&h.includes('แจ้งเตือนค้าง 1')&&h.includes('aria-current="date"'));
// Match a whole rendered percentage, not the suffix of 80.00%.
assert(!h.includes('> 0.00%</td>'));
assert.equal((h.split('<details>')[0].match(/<td>ยังไม่วัด<\/td>/g)||[]).length,2);
const zeroHealth={...health,days:[{...health.days[0],completeRows:0},...health.days.slice(1)]};
assert(recoveryHealth(zeroHealth,date,now).includes('> 0.00%</td>'));
assert(recoveryHealth(health,date,now+4*3600000).includes('เก่าเกิน 3 ชั่วโมง'));
assert.equal(recoveryHealth({...health,checkedAt:'2026-12-02T00:00:00Z'},date,now),'');
assert.equal(recoveryHealth({...health,days:[health.days[0],health.days[0],health.days[2]]},date,now),'');
assert(!recoveryHealth({...health,days:[{...health.days[0],completeRows:11},...health.days.slice(1)]},date,now).includes('110.00%'));
const gaps={identity_review:0,conflict_review:0,invalid_final:0,missing_or_invalid_periods:1,format_unverified:0,missing_halves:1};
const withGaps={...health,days:[{...health.days[0],gapCounts:gaps},...health.days.slice(1)]};
const gapHtml=recoveryHealth(withGaps,date,now);
assert(gapHtml.includes('รายละเอียดสาเหตุข้อมูลขาด')&&gapHtml.includes('<td>2026-11-29</td><td>0</td><td>0</td><td>0</td><td>1</td><td>0</td><td>1</td>'));
const invalidGaps={...withGaps,days:[{...withGaps.days[0],gapCounts:{...gaps,missing_halves:2}},...withGaps.days.slice(1)]};
assert(recoveryHealth(invalidGaps,date,now).includes('<td>2026-11-29</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td>'));
const previewDoc={...health,days:[{...health.days[0],retainedPreview:{status:'preview_verified',additionalCompleteRows:1}},{...health.days[1],retainedPreview:{status:'no_result_gap',additionalCompleteRows:0}},{...health.days[2],retainedPreview:{status:'no_retained_snapshot',additionalCompleteRows:null}}]};
const previewHtml=recoveryHealth(previewDoc,date,now);
assert(previewHtml.includes('ประเมินการกู้คืนจากข้อมูลเดิม (ยังไม่บันทึก)'));
assert(previewHtml.includes('80.00%')&&previewHtml.includes('<td>2026-11-29</td><td>1</td><td>90.00%</td>'));
assert(previewHtml.includes('ไม่มีข้อมูลต้นทางที่เก็บไว้'));
const badPreview={...previewDoc,days:[{...previewDoc.days[0],retainedPreview:{status:'preview_verified',additionalCompleteRows:3}},...previewDoc.days.slice(1)]};
assert(!recoveryHealth(badPreview,date,now).includes('110.00%'));
assert(recoveryHealth(badPreview,date,now).includes('<td>2026-11-29</td><td>—</td><td>ยังไม่วัด</td>'));
const diagnostics={...health,collectorEfficiency:{provider:'API-Basketball',scope:'latest_approved_attempt',state:'recent',attemptedAt:'2026-12-01T03:00:00Z',requests:2,sourceRows:12,matchedRows:9,verifiedRecoveredFields:3,newOddsArchiveRecords:8},days:[{...health.days[0],fieldIntegrity:{state:'ok',trackedFields:4,retainedFields:2,missingFields:1,reviewFields:1,unverifiedFields:0}},health.days[1],{...health.days[2],boardFreshness:{state:'over_one_hour',attemptedAt:'2026-12-01T02:00:00Z'},fieldIntegrity:{state:'canonical_unavailable',trackedFields:4,missingFields:null,unverifiedFields:4}}]};
const diag=recoveryHealth(diagnostics,date,now);
assert(diag.includes('ความสดใหม่และข้อมูลที่เคยกู้คืน'));
assert(diag.includes('<td>120.00</td><td>เกิน 1 ชั่วโมง</td>'));
assert(diag.includes('<td>4</td><td>2</td><td>1</td><td>1</td><td>0</td>'));
assert(diag.includes('ประวัติราคาต่อ Request 4.00'));
assert(diag.includes('Request 2'));
assert(!recoveryHealth({...diagnostics,collectorEfficiency:{...diagnostics.collectorEfficiency,requests:3}},date,now).includes('ประสิทธิภาพ API-Basketball รอบล่าสุด'));
const inconsistent={...diagnostics,days:[{...diagnostics.days[0],fieldIntegrity:{...diagnostics.days[0].fieldIntegrity,missingFields:9}},...diagnostics.days.slice(1)]};
assert(!recoveryHealth(inconsistent,date,now).includes('<td>9</td>'));
console.log('PASS: basketball recovery dashboard, validated denominators, unknown and stale states, additive integrity and efficiency diagnostics');

const trend=c.window.RallybookSports.apiBasketballCoverageTrend;
const trendDoc={schema:1,sport:'basketball',scope:'same_day_completed_result_fields',checkedAt:'2026-12-01T04:00:00Z',points:[
 {date:'2026-11-30',observedAt:'2026-11-30T16:00:00Z',completedRows:10,completeRows:7},
 {date:'2026-12-01',observedAt:'2026-12-01T03:00:00Z',completedRows:10,completeRows:8},
 {date:'2026-12-01',observedAt:'2026-12-01T04:00:00Z',completedRows:20,completeRows:19},
 {date:'2026-12-01',observedAt:'2026-12-01T04:30:00Z',completedRows:30,completeRows:30}]};
assert(trend(trendDoc,'hourly',now).includes('80.00%'));
assert(trend(trendDoc,'hourly',now).includes('ยังไม่วัด'));
assert(trend(trendDoc,'daily',now).includes('95.00%'));
assert(!trend(trendDoc,'daily',now).includes('80.00%'));
assert(trend(trendDoc,'weekly',now).includes('26 / 30'));
assert(trend(trendDoc,'weekly',now).includes('86.67%'));
assert(trend(trendDoc,'monthly',now).includes('19 / 20'));
assert(!trend(trendDoc,'monthly',now).includes('27 / 30'));
assert.equal(trend({...trendDoc,checkedAt:'2026-12-02T00:00:00Z'},'daily',now),'');
console.log('PASS: basketball actual observation trends, missing hours, daily deduplication and weighted period aggregation');

const columnTrend=c.window.RallybookSports.apiBasketballColumnTrend;
const columnDoc={schema:1,sport:'basketball',scope:'rolling_three_bangkok_dates_eligible_cells',checkedAt:'2026-12-01T04:00:00Z',points:[
 {date:'2026-11-30',observedAt:'2026-11-30T16:00:00Z',eligibleCells:100,availableCells:70},
 {date:'2026-12-01',observedAt:'2026-12-01T03:00:00Z',eligibleCells:100,availableCells:80},
 {date:'2026-12-01',observedAt:'2026-12-01T04:00:00Z',eligibleCells:200,availableCells:190},
 {date:'2026-12-01',observedAt:'2026-12-01T04:30:00Z',eligibleCells:300,availableCells:300}]};
assert(columnTrend(columnDoc,'hourly',now).includes('80.00%'));
assert(columnTrend(columnDoc,'daily',now).includes('95.00%'));
assert(!columnTrend(columnDoc,'daily',now).includes('80.00%'));
assert(!columnTrend(columnDoc,'daily',now).includes('270 / 300'));
assert(columnTrend(columnDoc,'daily',now).includes('ยังไม่วัด'));
for(const mode of ['weekly','monthly']){
 const chart=columnTrend(columnDoc,mode,now);
 assert(chart.includes('190 / 200')&&chart.includes('95.00%')&&chart.includes('<svg'));
 assert(!chart.includes('270 / 300')&&!chart.includes('300 / 300'));
 assert(chart.includes('Target 95%'));
}
const gapColumnDoc={...columnDoc,points:[{date:'2026-12-01',observedAt:'2026-12-01T01:00:00Z',eligibleCells:100,availableCells:80},columnDoc.points[2]]};
const gapChart=columnTrend(gapColumnDoc,'hourly',now);
assert(gapChart.includes('ยังไม่วัด')&&!gapChart.includes('<polyline'));
assert(columnTrend(columnDoc,'hourly',now).includes('<polyline'));
assert(!columnTrend({...columnDoc,points:[]},'monthly',now).includes('<svg'));
assert(!/NaN|Infinity/.test(columnTrend(columnDoc,'daily',now)));
assert(h.includes('ต้องเติมถึง 95%')&&h.includes('ลำดับการเติมคะแนนรายช่วง'));
assert(gapHtml.includes('<td>1</td><td>2026-11-29</td><td>1</td><td>2</td>'));
assert(recoveryHealth(invalidGaps,date,now).includes('ไม่มีรายการที่ยืนยันว่าขาดคะแนนรายช่วง'));
assert.equal(columnTrend({...columnDoc,scope:'wrong'},'daily',now),'');
assert.equal(columnTrend({...columnDoc,checkedAt:'2026-12-02T00:00:00Z'},'daily',now),'');
assert(!columnTrend({...columnDoc,points:[{...columnDoc.points[2],availableCells:201}]},'daily',now).includes('100.50%'));
console.log('PASS: overall column coverage history uses latest observation per date, never sums overlapping windows');
