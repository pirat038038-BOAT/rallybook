'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),M=require('../dist/monitor-charts.js');
const rows=[{status:'completed',winner:1,competition:'A',prices:[1.8,2]},{status:'completed',winner:2,sourceConflicts:[{}],competition:'A',prices:[1.9,null]},{status:'completed',winner:'draw',competition:'B'},{status:'live',competition:'B'},{status:'scheduled',competition:'<C>'},{status:'postponed',competition:'D'}];
const m=M.dailyModel(rows,{groupLabel:r=>r.competition,priceState:r=>r.prices?.every(x=>x>1)?'priced':r.prices?.some(x=>x>1)?'partial':'missing'});
assert.equal(m.total,6);assert.deepEqual(m.counts,{scheduled:1,live:1,completed:3,other:1});assert.deepEqual(m.outcomes,{a:1,b:0,draw:1,unconfirmed:1});assert.deepEqual(m.prices,{priced:1,partial:1,missing:4,priceUnknown:0});
assert(M.dailyHtml(m,'2026-11-29').includes('&lt;C&gt;'));assert(M.dailyHtml(m,'2026-11-29').includes('16.7%'));
const extra=M.dailyModel(rows,{priceSupported:false});assert.equal(extra.prices.priceUnknown,6);assert(M.dailyHtml(extra,'').includes('ยังไม่รองรับข้อมูลราคา'));
assert(M.dailyHtml(M.dailyModel([]),'').includes('ยังไม่มีรายการ'));
const many=M.dailyModel(Array.from({length:15},(_,i)=>({competition:String(i)})),{groupLabel:r=>r.competition});assert.equal(many.tournaments.length,13);assert.equal(many.tournaments.reduce((n,r)=>n+r.value,0),15);
for(const path of ['dist/daily.js','dist/sports-daily.js']){const s=fs.readFileSync(path,'utf8');assert(s.includes('/api/data/monitor-charts.js'));assert(s.includes('shown,{date:'));assert(s.includes('dailyMonitor('))}
console.log('PASS: shared filtered daily charts, confirmed results, unknown coverage, extra sports, escaping and grouped totals');

const hrows=[
 {id:'1',status:'completed',winner:1,aKey:'A',bKey:'B',score:['2','0'],date:'2026-11-26',start:'2026-11-26T12:00:00Z'},
 {id:'2',status:'completed',winner:1,aKey:'B',bKey:'A',score:['3','1'],date:'2026-11-27',start:'2026-11-27T12:00:00Z'},
 {id:'3',status:'completed',winner:'draw',aKey:'A',bKey:'B',score:[null,null],date:'2026-11-28',start:'2026-11-28T12:00:00Z'},
 {id:'4',status:'completed',winner:1,aKey:'A',bKey:'B',sourceConflicts:true,score:[4,0]},
 {id:'5',status:'scheduled',winner:1,aKey:'A',bKey:'B',score:[4,0]},
 {id:'6',status:'completed',winner:1,aKey:'C',bKey:'B',score:[4,0]}];
const h=M.historyModel([...hrows,hrows[0]],'A','football');
assert.deepEqual(h.counts,{win:1,draw:1,loss:1});
assert.equal(h.total,3);assert.equal(h.scoredMatches,2);
assert.equal(h.avgFor,1.5);assert.equal(h.avgAgainst,1.5);
assert.equal(h.points[1].scored,1);assert.equal(h.points[1].allowed,3);
assert.equal(h.points[2].scored,null);
assert(M.historyHtml(h).includes('2 / 3 นัด'));assert(M.historyHtml(h).includes('—'));
assert.equal(M.historyModel(hrows,'A','basketball').unit,'คะแนน');
assert(!M.dailyHtml(M.dailyModel(rows,{sport:'basketball'}),'').includes('เสมอ'));
assert(M.dailyHtml(M.dailyModel(rows,{sport:'football'}),'').includes('เสมอ'));
assert(!M.historyHtml(M.historyModel(hrows,'A','basketball')).includes('เสมอ'));
assert(M.historyHtml(M.historyModel(hrows,'A','football')).includes('เสมอ'));
assert.equal(M.historyModel(hrows,'A','volleyball').unit,'เซต');
assert.equal(M.historyModel(hrows,'A','badminton').unit,'เกม');
assert.equal(M.historyModel(hrows,'A','chess').scoredMatches,0);
assert(M.historyHtml(M.historyModel([], 'A','football')).includes('ยังไม่มีผล'));
assert(fs.readFileSync('dist/sports-match.js','utf8').includes("drawHistoryCharts($('summary'),rows,key,sport,mode==='h2h'?match:null,sport==='badminton'?{records,match}:null)"));
console.log('PASS: shared historical charts, selected-side orientation, missing scores, per-sport units and same-filter wiring');

const st={leagueName:'Test',checkedAt:'2026-11-29',rows:[{name:'<A>',scope:'Group A',season:'2026',views:{overall:{rank:1,points:10,difference:4},home:{rank:2,points:0}}},{name:'B',scope:'Group A',season:'2026',views:{overall:{rank:2,points:5,difference:-2}}},{name:'C',scope:'Group B',season:'2026',views:{overall:{rank:1,points:9}}}]};
const standings=M.standingsModel(st,{split:'home',group:'Group A'});
assert.equal(standings.groups.length,1);assert.equal(standings.groups[0].rows.length,2);
assert.equal(standings.groups[0].rows[0].values.points,0);assert.equal(standings.groups[0].rows[1].values.points,null);
assert(M.standingsHtml(standings).includes('&lt;A&gt;'));assert(M.standingsHtml(standings).includes('1 / 2 ทีม'));
assert.equal(M.standingsModel(st).groups.length,2);
assert(M.standingsHtml(M.standingsModel(st),'difference').includes('>-2<'));
assert(M.standingsHtml(M.standingsModel(null)).includes('ยังไม่มีตาราง'));
assert(fs.readFileSync('dist/sports-match.js','utf8').includes("drawStandingsCharts($('standings'),table,split,$('group').value)"));
console.log('PASS: standings scope, group, season, missing versus zero, signed values and chart controls');

const gaps=[{gender:'men',missingFields:['heightCm','heightCm','birthDate']},{gender:'women',missingFields:['heightCm']},{gender:'mixed',missingFields:['<unknown>']},{gender:'unknown',missingFields:[]}];
const cv=M.coverageModel(gaps,{heightCm:'Height'});
assert.equal(cv.total,4);
assert.equal(cv.fields[0].value,2);
assert.equal(cv.fields[0].label,'Height');
assert.equal(cv.noFieldList,1);
assert.deepEqual(cv.genders,{men:1,women:1,mixed:1,unknown:1});
const cvHtml=M.coverageHtml(cv,'Profiles','2026-11-29T00:00:00Z');
assert(cvHtml.includes('50.0%')&&cvHtml.includes('width="150"')&&cvHtml.includes('&lt;unknown&gt;'));
assert(cvHtml.includes('ไม่ใช่จำนวนรายการทั้งหมดในฐานข้อมูล'));
assert(M.coverageHtml(M.coverageModel([]),'','').includes('ไม่ใช่หลักฐาน'));
assert(M.bars('Test',[{label:'A',value:2}],4).includes('width="150"'));
assert(fs.readFileSync('dist/coverage.js','utf8').includes('drawCoverageMonitor(all,'));
console.log('PASS: filtered missing-field monitoring, multi-label counts, full-denominator bars and escaped labels');

const periodRow={status:'completed',a:'<A>',b:'B',provider:'Test',periodScores:[['25',0,'bad',10],[21,25,20]],checkedAt:'2026-11-29'};
const periods=M.periodModel(periodRow,'volleyball');
assert.equal(periods.period,'เซต');assert.equal(periods.unit,'คะแนน');assert.equal(periods.paired,2);
assert.deepEqual(periods.rows,[{index:1,a:25,b:21},{index:2,a:0,b:25},{index:3,a:null,b:20},{index:4,a:10,b:null}]);
assert(M.periodHtml(periods).includes('2 / 4')&&M.periodHtml(periods).includes('&lt;A&gt;')&&M.periodHtml(periods).includes('<td>0</td>')&&M.periodHtml(periods).includes('<td>—</td>'));
assert.equal(M.periodModel(periodRow,'basketball').period,'ช่วง');
assert.equal(M.periodModel(periodRow,'badminton').period,'เกม');
assert.equal(M.periodModel(periodRow,'tennis').unit,'เกม');
assert.equal(M.periodModel({...periodRow,status:'scheduled'},'football').rows.length,0);
assert.equal(M.periodModel({...periodRow,sourceConflicts:[{}]},'volleyball').rows.length,0);
assert(M.periodHtml(M.periodModel({...periodRow,sourceConflicts:[{}]},'volleyball')).includes('ขัดแย้ง'));
assert(M.periodHtml(M.periodModel({...periodRow,status:'live'},'volleyball')).includes('ระหว่างแข่ง'));
assert(fs.readFileSync('dist/sports-match.js','utf8').includes('drawPeriodChart(periodRoot,'));
console.log('PASS: period scores source order, sport units, partial scores, zero, conflicts and match integration');

const momentum=M.periodMomentum(periods);
assert.deepEqual(momentum.rows.map(r=>r.delta),[4,-25,null,null]);
assert.deepEqual(momentum.rows.map(r=>r.gap),[4,-21,null,null]);
assert.equal(momentum.changes,1);
assert.equal(momentum.complete,false);
const gapThenPair=M.periodModel({status:'completed',periodScores:[[2,null,3],[1,2,0]]},'football');
assert.deepEqual(M.periodMomentum(gapThenPair).rows.map(r=>r.cumulativeA),[2,null,null]);
assert.deepEqual(M.periodMomentum(gapThenPair).rows.map(r=>r.delta),[1,null,3]);
assert(M.periodMomentumHtml(gapThenPair).includes('หยุดคำนวณสะสม'));
const ties=M.periodMomentum(M.periodModel({status:'completed',periodScores:[[2,0,0,1],[1,1,1,0]]},'football'));
assert.equal(ties.changes,1);
assert.equal(ties.complete,true);
assert.equal(M.periodMomentum(M.periodModel({status:'live',periodScores:[[0],[0]]},'basketball')).rows[0].gap,0);
assert(M.periodHtml(periods).includes('Momentum'));
assert(M.periodMomentumHtml(periods).includes('ไม่ใช่สกอร์ทางการสะสม'));
console.log('PASS: observed period sums, differential, ties, lead changes and gap-safe cumulative charts');

const periodHistory=[{date:'2025-11-01',outcome:'win',scored:3,allowed:1},{date:'2026-01-01',outcome:'loss',scored:0,allowed:2},{date:'2026-01-02',outcome:'draw',scored:null,allowed:null},{date:'2026-01-03',outcome:'win',scored:2,allowed:0},{date:'2026-02-30',outcome:'win',scored:1,allowed:0},{date:'2026-03-01',outcome:'loss',scored:null,allowed:null}];
const monthly=M.performancePeriods(periodHistory);
assert.deepEqual(monthly.rows.map(r=>r.key),['2025-11','2026-01','2026-03']);
assert.equal(monthly.undated,1);
assert.equal(monthly.rows[1].winRate,100/3);
assert.equal(monthly.rows[1].scored,2);
assert.equal(monthly.rows[1].avgFor,1);
assert.equal(monthly.rows[2].avgFor,null);
assert.equal(monthly.rows[2].winRate,0);
const yearly=M.performancePeriods(periodHistory,'year');
assert.deepEqual(yearly.rows.map(r=>[r.key,r.played,r.winRate]),[['2025',1,100],['2026',4,25]]);
const ph=M.performancePeriodHtml(monthly,'ประตู');
assert(ph.includes('33.33%')&&ph.includes('0.00%')&&ph.includes('ไม่รวม 1 นัด')&&ph.includes('<td>—</td>'));
assert(M.performancePeriodHtml(M.performancePeriods([]),'').includes('ยังไม่มีผล'));
assert(M.historyHtml(h).includes('แนวโน้มผลงานรายเดือน')&&M.historyHtml(h).includes('แนวโน้มผลงานรายปี'));
console.log('PASS: calendar performance charts, win-rate denominator, real zero, missing dates, missing scores and shared filters');

const weekBoundary=[{date:'2025-12-28',outcome:'win'},{date:'2025-12-29',outcome:'draw'},{date:'2026-01-01',outcome:'loss'},{date:'2026-01-04',outcome:'win'},{date:'2026-01-05',outcome:'win'},{date:'2026-12-31',outcome:'win'},{date:'2027-01-01',outcome:'loss'}];
assert.deepEqual(M.performancePeriods(weekBoundary,'week').rows.map(r=>[r.key,r.played]),[['2025-W52',1],['2026-W01',3],['2026-W02',1],['2026-W53',2]]);
assert.equal(M.performancePeriods(weekBoundary,'day').rows.length,7);
assert(M.historyHtml(h).includes('แนวโน้มผลงานรายสัปดาห์'));
const manyForm=Array.from({length:30},(_,i)=>({id:String(i),start:new Date(Date.UTC(2026,0,i+1)).toISOString(),outcome:i>=25?'win':'loss',scored:2,allowed:1}));
assert.deepEqual(M.formWindows(manyForm).map(r=>[r.available,r.winRate]),[[5,100],[10,50],[15,100/3],[20,25],[25,20]]);
assert.equal(M.formWindows([{outcome:'win',start:'2026-01-01'}])[0].winRate,null);
assert(M.formWindowsHtml(manyForm,'ประตู').includes('25/25'));
assert.equal(M.formWindows(manyForm.slice(0,3))[4].available,3);
console.log('PASS: ISO week-year, daily aggregation, recent form and partial coverage');

const avgHtml=M.scoreAverageHtml(monthly.rows,'ประตู');
assert(avgHtml.includes('สกอร์เฉลี่ยได้ / เสีย')&&avgHtml.includes('1.00')&&avgHtml.includes('0/1')&&avgHtml.includes('2/3')&&avgHtml.includes('—'));
const zeroAvg=M.scoreAverageHtml([{key:'<zero>',played:1,scored:1,avgFor:0,avgAgainst:0}], 'ประตู');
assert(zeroAvg.includes('&lt;zero&gt;')&&zeroAvg.includes('0.00')&&zeroAvg.includes('1/1'));
assert(M.scoreAverageHtml([{key:'gap',played:1,scored:0,avgFor:null,avgAgainst:null}],'ประตู').includes('ไม่มีคู่สกอร์'));
assert.equal(M.scoreAverageHtml(monthly.rows,null),'');
assert(M.performancePeriodHtml(monthly,'ประตู').includes('aria-label="สกอร์เฉลี่ยได้และเสีย"'));
assert(M.formWindowsHtml(manyForm,'ประตู').includes('aria-label="สกอร์เฉลี่ยได้และเสีย"'));
assert(!M.scoreAverageHtml([{key:'bad',played:1,scored:1,avgFor:NaN,avgAgainst:0}],'ประตู').includes('<svg'));
console.log('PASS: paired average charts, zero vs missing, sample denominator, escaping, invalid score and period/form integration');

const rollingCheck=M.rollingForm([...manyForm].reverse().concat({id:'bad',outcome:'win',start:'2026-01-01'}));
assert.equal(rollingCheck.total,30);assert.equal(rollingCheck.excluded,1);
assert.equal(rollingCheck.rows[3].rate5,null);assert.equal(rollingCheck.rows[4].rate5,0);
assert.equal(rollingCheck.rows[8].rate10,null);assert.equal(rollingCheck.rows[9].rate10,0);
assert.equal(rollingCheck.rows[25].rate5,20);assert.equal(rollingCheck.rows[25].rate10,10);
assert.equal(rollingCheck.rows[29].rate5,100);assert.equal(rollingCheck.rows[29].rate10,50);
const rollingDraw=M.rollingForm(Array.from({length:5},(_,i)=>({id:String(i),start:new Date(Date.UTC(2026,0,i+1)).toISOString(),outcome:i===0?'win':'draw'})));
assert.equal(rollingDraw.rows[4].rate5,20);
assert(M.rollingFormHtml(manyForm).includes('Rolling Win Rate 5 and 10 matches'));
assert(M.rollingFormHtml(manyForm).includes('25 นัดจาก 30'));
assert(M.rollingFormHtml(manyForm.slice(0,4)).includes('อย่างน้อย 5'));
assert(M.rollingFormHtml(manyForm.slice(0,5)).includes('<td>—</td>'));
assert(M.rollingFormHtml(manyForm.map(p=>({...p,opponent:'<unsafe>'}))).includes('&lt;unsafe&gt;'));
assert(M.historyHtml(h).includes('แนวโน้ม Win Rate ต่อเนื่อง'));
console.log('PASS: rolling form full windows, chronology, missing time, draws, labels and history integration');

const directH2H=[
 {id:'a',status:'completed',winner:1,aKey:'A',bKey:'B',score:[2,0],start:'2026-11-01T12:00:00Z'},
 {id:'b',status:'completed',winner:1,aKey:'B',bKey:'A',score:[3,1],start:'2026-11-02T12:00:00Z'},
 {id:'c',status:'completed',winner:'draw',aKey:'B',bKey:'A',score:[0,0],start:'2026-11-03T12:00:00Z'},
 {id:'d',status:'completed',winner:2,aKey:'B',bKey:'A',score:[null,2],start:'2026-11-04'},
 {id:'other',status:'completed',winner:1,aKey:'A',bKey:'C',score:[10,0]},
 {id:'conflict',status:'completed',winner:1,aKey:'A',bKey:'B',sourceConflicts:[{}],score:[10,0]},
 {id:'future',status:'scheduled',winner:1,aKey:'A',bKey:'B',score:[10,0]},
 {id:'ambiguous',status:'completed',winner:1,aKey:'A',bKey:'B',score:[1,0],start:'2026-11-05T12:00:00Z'},
 {id:'ambiguous',status:'completed',winner:2,aKey:'A',bKey:'B',score:[0,1],start:'2026-11-05T12:00:00Z'}
];
const h2h=M.h2hModel([...directH2H,directH2H[0]],'A','B','football');
assert.equal(h2h.total,4);assert.equal(h2h.undated,1);assert.equal(h2h.ambiguous,1);
assert.deepEqual(h2h.windows.map(r=>r.total),[3,3,3,3,3,4]);
assert.deepEqual([h2h.windows[5].a,h2h.windows[5].draw,h2h.windows[5].b],[2,1,1]);
assert.equal(h2h.windows[5].scored,3);assert.equal(h2h.windows[5].avgA,1);assert.equal(h2h.windows[5].avgB,1);
const h2hReverse=M.h2hModel(directH2H,'B','A','basketball');
assert(!M.h2hHtml(h2hReverse,'B','A').includes('เสมอ'));
assert(M.h2hHtml(h2h,'A','B').includes('เสมอ'));
assert.equal(h2hReverse.windows[5].a,1);assert.equal(h2hReverse.windows[5].b,2);assert.equal(h2hReverse.unit,'คะแนน');
assert.equal(M.h2hModel(directH2H,'A','A','football').total,0);
assert.equal(M.h2hModel(directH2H,null,'B','football').total,0);
const h2hOut=M.h2hHtml(h2h,'<Team A>','Team B');
assert(h2hOut.includes('&lt;Team A&gt;')&&h2hOut.includes('50.00%')&&h2hOut.includes('3/5')&&h2hOut.includes('ตัดรหัสขัดแย้ง 1'));
assert(M.h2hHtml(M.h2hModel([],'A','B','football'),'A','B').includes('ยังไม่มีผล'));
assert(fs.readFileSync('dist/sports-match.js','utf8').includes('api.h2hModel(rows,h2h.aKey,h2h.bKey,sport)'));
console.log('PASS: H2H exact identity, reverse sides, deduplication, conflicting IDs, undated data, partial scores, sample counts and filter wiring');

const venueFixture=(n,home,neutral,winner,score)=>{
 const start=new Date(Date.UTC(2026,10,n,12)).toISOString(),aId=home?'123':'456',bId=home?'456':'123';
 return {id:'espn-football-'+n,provider:'ESPN',start,date:start.slice(0,10),status:'completed',winner,score,aId,bId,aKey:home?'A':'B',bKey:home?'B':'A',matchMetadata:{provider:'ESPN',eventId:String(n),teamIds:[aId,bId],start,homeAwayVerified:true,neutralSite:neutral}};
};
const venueRows=[venueFixture(1,true,false,1,[2,0]),venueFixture(2,false,false,1,[3,1]),venueFixture(3,false,true,'draw',[0,0]),venueFixture(4,true,undefined,1,[1,0]),venueFixture(5,false,false,2,[1,2])];
const wrongBinding=venueFixture(6,true,false,1,[2,0]);wrongBinding.matchMetadata.teamIds.reverse();
venueRows.push(wrongBinding);
const venueHistory=M.historyModel(venueRows,'A','football');
assert.deepEqual(venueHistory.points.map(p=>p.venue),['home','away','neutral','unknown','away','unknown']);
const venue=M.venueFormModel(venueHistory.points,venueHistory.unit);
assert.equal(venue.total,6);assert.equal(venue.verified,4);assert.equal(venue.unknown,2);
assert.deepEqual(venue.groups.map(g=>g.played),[1,2,1,2]);
assert.deepEqual(venue.groups.map(g=>g.winRate),[100,50,0,100]);
assert.equal(venue.groups[1].avgFor,1.5);assert.equal(venue.groups[1].avgAgainst,2);
assert.equal(M.verifiedVenue(venueRows[0],0,'basketball'),'unknown');
assert.equal(M.verifiedVenue({...venueRows[0],provider:'Other'},0,'football'),'unknown');
assert.equal(M.verifiedVenue({...venueRows[0],start:'wrong'},0,'football'),'unknown');
assert.equal(M.verifiedVenue({...venueRows[0],matchMetadata:{...venueRows[0].matchMetadata,homeAwayVerified:false}},0,'football'),'unknown');
assert.equal(M.venueFormModel([], 'ประตู').groups[0].winRate,null);
assert(M.venueFormHtml(venue).includes('66.67%'));
assert(M.venueFormHtml(venue).includes('สนามกลาง Win Rate 0.00%'));
assert(M.venueFormHtml(M.venueFormModel([{outcome:'win'}],'ประตู')).includes('ยังไม่มีหลักฐานสนามเพียงพอ'));
assert(M.historyHtml(venueHistory).includes('เปรียบเทียบฟอร์มเหย้า / เยือน / สนามกลาง'));
assert(!M.historyHtml(M.historyModel(venueRows,'A','basketball')).includes('เปรียบเทียบฟอร์มเหย้า / เยือน / สนามกลาง'));
console.log('PASS: verified home/away/neutral evidence, reverse sides, unknown and mismatched metadata, zero vs missing, score orientation and sport gating');

const rankSandbox={window:{}};
require('node:vm').runInNewContext(fs.readFileSync('dist/rank-history-charts.js','utf8'),rankSandbox);
const RH=rankSandbox.window.RallybookRankHistory;
const rankPoint=(i,value,publication,status='ranked')=>({start:'2026-01-'+String(i).padStart(2,'0'),end:'2026-01-'+String(i).padStart(2,'0'),label:String(i),value,publication,status});
const rankRows=[rankPoint(1,25,'2026-01-01'),rankPoint(2,20,'2026-01-02'),rankPoint(3,20,'2026-01-02'),rankPoint(4,24,'2026-01-04'),rankPoint(5,24,'2026-01-05'),rankPoint(6,null,null,'unknown'),rankPoint(7,10,'2026-01-07'),rankPoint(8,0,'2026-01-08','unranked'),rankPoint(9,9,'2026-01-09'),rankPoint(10,8,'2026-01-09')];
const rm=RH.movementSeries(rankRows);
assert.deepEqual(Array.from(rm,p=>p.delta),[null,5,null,-4,0,null,null,null,null,null]);
assert.deepEqual(Array.from(rm,p=>p.kind),['unknown','up','held','down','same','unknown','unknown','unknown','unknown','unknown']);
const aligned=RH.alignSeries([rankRows.slice(0,2),[rankRows[0],rankRows[2]]]);
assert.equal(aligned[0].length,3);assert.equal(aligned[1][1].status,'unknown');
assert.equal(aligned[0][2].value,null);assert.equal(aligned[1][2].value,20);
const moveHTML=RH.movementHtml([{name:'<Player A>'}],[rankRows]);
assert(moveHTML.includes('&lt;Player A&gt;')&&moveHTML.includes('+5')&&moveHTML.includes('-4')&&moveHTML.includes('คงประกาศเดิม')&&moveHTML.includes('3 / 9'));
assert(RH.movementHtml([{name:'A'}],[[rankRows[0]]]).includes('ยังไม่มีคู่ประกาศใหม่'));
assert.match(fs.readFileSync('dist/rank-history-charts.js','utf8'), /body\.innerHTML\s*=\s*[^;]*\+combinedHtml\(config\.players,\s*rows,\s*labels\.checked,\s*compact\)/);
console.log('PASS: tennis rank movement, held publication, unknown and unranked gaps, same-date conflict, calendar alignment and escaping');

const freshnessNow=Date.parse('2026-11-29T13:00:00Z');
const freshRows=[
 {status:'scheduled',checkedAt:'2026-11-29T12:00:00Z',prices:[1.8,2],priceInfo:{checkedAt:'2026-11-29T19:00:00+07:00'}},
 {status:'live',checkedAt:'2026-11-29T11:59:59Z',prices:[2,1.9],priceInfo:{checkedAt:'2026-11-29T11:00:00Z'}},
 {status:'scheduled',checkedAt:'2026-11-29T13:01:00Z',prices:[2,1.9],priceInfo:{checkedAt:'2026-11-29T13:01:00Z'}},
 {status:'live',checkedAt:'2026-11-29T12:00:00',prices:[2,null]},
 {status:'scheduled',checkedAt:null,prices:[2,1.8]},
 {status:'completed',checkedAt:'2026-11-28T01:00:00Z',prices:[2,2]},
 {status:'cancelled',checkedAt:null}
];
const fm=M.freshnessModel(freshRows,freshnessNow);
assert.equal(fm.total,5);assert.equal(fm.excluded,2);
assert.deepEqual(fm.fixtures,{fresh:1,stale:1,unknown:3});
assert.deepEqual(fm.prices,{fresh:1,stale:1,unknown:2,incomplete:1});
assert(M.freshnessHtml(fm).includes('20.0%'));
assert(M.freshnessHtml(M.freshnessModel([],freshnessNow)).includes('ไม่ประเมินความสด'));
assert(M.freshnessHtml(M.freshnessModel(freshRows,freshnessNow,false)).includes('ยังไม่รองรับการวัดความสดราคา'));
assert(M.dailyHtml(M.dailyModel(freshRows,{freshness:true,now:freshnessNow}),'2026-11-29').includes('ความสดของข้อมูล 1 ชั่วโมง'));
assert.equal(M.dailyModel(freshRows).freshness,null);
assert(fs.readFileSync('dist/sports-daily.js','utf8').includes('freshness:true,priceSupported'));
console.log('PASS: active-only hourly freshness, one-hour boundary, future/missing/naive timestamps, incomplete A/B, unsupported prices and same-filter integration');


const conflictingHistory=[hrows[0],{...hrows[0],winner:2,score:['0','2']},hrows[1],{...hrows[1],score:[3,1]},hrows[2],{...hrows[2],sourceConflicts:[{}]}];
for(const input of [conflictingHistory,[...conflictingHistory].reverse()]){
 const model=M.historyModel(input,'A','football');
 assert.equal(model.total,1);
 assert.equal(model.ambiguous,2);
 assert.deepEqual(model.counts,{win:0,draw:0,loss:1});
 assert.equal(model.avgFor,1);assert.equal(model.avgAgainst,3);
 assert(M.historyHtml(model).includes('ตัดรหัสแมตช์ที่มีข้อมูลขัดแย้ง 2 รายการ'));
}
const opponentConflict=M.historyModel([hrows[0],{...hrows[0],bKey:'C'}],'A','football');
assert.equal(opponentConflict.total,0);assert.equal(opponentConflict.ambiguous,1);
assert(M.historyHtml(opponentConflict).includes('ตัดรหัสแมตช์ที่มีข้อมูลขัดแย้ง 1 รายการ'));
assert.equal(M.historyModel([hrows[0],{...hrows[0],b:'Alternative label'}],'A','football').total,1);
console.log('PASS: conflicting history IDs excluded independent of input order; normalized duplicate score, opponent identity, explicit conflict and visible warning');


const tennisNow=Date.parse('2026-11-30T00:00:00Z');
const tennisRows=[
 {status:'scheduled',verification:{checkedAt:'2026-11-29T23:00:00Z'},prices:[1.8,2]},
 {status:'scheduled',verification:{checkedAt:'2026-11-29T22:59:59Z'},prices:[1.8,2],priceInfo:{checkedAt:'2026-11-29T23:30:00Z'},supplemental:true},
 {status:'live',verification:{checkedAt:'2026-11-30T00:01:00Z'},prices:[1.9,null]},
 {status:'scheduled',checkedAt:'2026-11-29T23:59:00Z',updatedAt:'2026-11-29T23:59:00Z',prices:[2,2]},
 {status:'completed',verification:{checkedAt:'2026-11-29T23:55:00Z'},prices:[2,2]},
 {status:'unconfirmed',verification:{checkedAt:'2026-11-29T23:55:00Z'},prices:[2,2]}
];
const tennisFresh=M.dailyModel(tennisRows,{freshness:true,now:tennisNow,fixtureCheckedAt:r=>r.verification?.checkedAt}).freshness;
assert.equal(tennisFresh.total,4);
assert.equal(tennisFresh.excluded,2);
assert.deepEqual(tennisFresh.fixtures,{fresh:1,stale:1,unknown:2});
assert.deepEqual(tennisFresh.prices,{fresh:1,stale:0,unknown:2,incomplete:1});
assert(M.freshnessHtml(tennisFresh).includes('25.0%'));
assert(fs.readFileSync('dist/daily.js','utf8').includes('freshness:true,fixtureCheckedAt:r=>r.verification?.checkedAt'));
console.log('PASS: tennis fixture verification schema, separate price evidence, no document timestamp substitution, exact hour and filtered active scope');


const targetNow=Date.parse('2026-11-30T00:00:00Z');
const targetRows=Array.from({length:6},(_,i)=>({status:'scheduled',competition:i<3?'<League>':'Other',key:i<3?'L1':'L2',provider:i%2?'P2':'P1',prices:i===3?[2,null]:[2,2],priceInfo:i===4?null:{checkedAt:i===5?'2026-11-29T22:59:59Z':'2026-11-29T23:00:00Z'}}));
targetRows.push({status:'completed',competition:'Excluded',provider:'P3',prices:[2,2],priceInfo:{checkedAt:'2026-11-29T23:59:00Z'}});
const targetOpts={now:targetNow,freshness:true,groupLabel:r=>r.competition,groupKey:r=>r.key,providerLabel:r=>r.provider};
const target=M.freshnessGroups(targetRows,targetOpts);
assert.deepEqual(target.overall,{label:'ทั้งหมด',total:6,fresh:3,stale:1,unknown:1,incomplete:1,target:5,gap:2,rate:50});
assert.deepEqual(target.tournaments.map(r=>[r.label,r.total,r.fresh,r.gap]),[['Other',3,0,3],['<League>',3,3,0]]);
assert.equal(target.providers.reduce((n,r)=>n+r.total,0),6);
assert.equal(target.providers.reduce((n,r)=>n+r.fresh,0),3);
const targetHtml=M.freshnessGroupsHtml(target);
assert(targetHtml.includes('50.00%')&&targetHtml.includes('ต้องเพิ่มอีก 2 นัด')&&targetHtml.includes('&lt;League&gt;')&&targetHtml.includes('x1="240"')&&!targetHtml.includes('Excluded'));
assert.equal(M.freshnessGroups([],targetOpts).overall.rate,null);
assert(M.freshnessGroupsHtml(M.freshnessGroups([],targetOpts)).includes('ไม่มีแมตช์'));
assert.equal(M.dailyModel(targetRows,{...targetOpts,priceSupported:false}).priceTarget,null);
assert(M.dailyHtml(M.dailyModel(targetRows,targetOpts),'2026-11-30').includes('เป้าหมายความครอบคลุมราคา'));
assert.equal(M.freshnessGroups(targetRows.slice(0,3),targetOpts).overall.gap,0);
assert.equal(M.freshnessGroups([{...targetRows[0],priceInfo:null}],targetOpts).overall.gap,1);
const dailyProviderSource=fs.readFileSync('dist/daily.js','utf8').match(/providerLabel:(r=>r\.supplemental[^,]+)/)?.[1];
assert(dailyProviderSource,'Daily provider callback is missing');
const dailyProviderLabel=new Function('return ('+dailyProviderSource+')')();
assert.equal(dailyProviderLabel({supplemental:true,provider:'LiveTennisAPI'}),'LiveTennisAPI');
assert.equal(dailyProviderLabel({supplemental:true}),'MoviOdds');
assert.equal(dailyProviderLabel({supplemental:false}),'TennisExplorer');
assert(fs.readFileSync('dist/sports-daily.js','utf8').includes('providerLabel:r=>r.provider'));
console.log('PASS: scoped 80% active A/B freshness target, integer gap, partitioned providers and tournaments, no stale/unknown/incomplete credit, unsupported and empty scope');


const gapNow=Date.parse('2026-11-30T00:00:00Z');
const gapRow=(prices,checkedAt,status)=>({status:'scheduled',prices,priceInfo:{checkedAt},priceCheck:status===undefined?undefined:{status}});
const gapRows=[
 gapRow([null,null],null,'failed'),gapRow([2,null],null,'no_price'),
 gapRow([2,2,3],null,'ambiguous_identity'),gapRow([2,2],null),
 gapRow([2,2],'2026-11-29T23:30:00','deferred'),
 gapRow([2,2],'2026-11-30T00:01:00Z','conflicting_response'),
 gapRow([2,2],'2026-11-29T22:59:59Z','missing_response'),
 gapRow([2,2],'2026-11-29T23:00:00Z','failed'),
 {...gapRow([2,2],null,'failed'),status:'completed'}
];
const gapModel=M.priceGapModel(gapRows,gapNow);
assert.equal(gapModel.total,8);assert.equal(gapModel.fresh,1);assert.equal(gapModel.gap,7);
assert.deepEqual(gapModel.reasons,{missing:1,partial:1,invalidPair:1,noTimestamp:1,invalidTimestamp:1,futureTimestamp:1,stale:1});
assert.equal(Object.values(gapModel.checks).reduce((a,b)=>a+b,0),7);
assert.equal(gapModel.checks.failed,1);assert.equal(gapModel.checks.unrecorded,1);
assert.equal(gapModel.fresh,M.freshnessModel(gapRows,gapNow).prices.fresh);
assert.equal(gapModel.gap,gapModel.total-M.freshnessGroups(gapRows,{now:gapNow}).overall.fresh);
assert.equal(M.priceGapModel([gapRow([2,2],null,'__proto__')],gapNow).checks.other,1);
assert.equal(M.priceGapModel([gapRow([2,2],null,'<unsafe>')],gapNow).checks.other,1);
assert(!M.priceGapHtml(M.priceGapModel([gapRow([2,2],null,'<unsafe>')],gapNow)).includes('<unsafe>'));
assert(M.priceGapHtml(gapModel).includes('7 / 8')&&M.priceGapHtml(gapModel).includes('ห้ามนำยอดมาบวกกัน'));
assert(M.priceGapHtml(M.priceGapModel([],gapNow)).includes('ไม่มีแมตช์'));
assert(M.priceGapHtml(M.priceGapModel([gapRows[7]],gapNow)).includes('ทั้ง 1 นัด'));
assert.equal(M.dailyModel(gapRows,{freshness:true,priceSupported:false,now:gapNow}).priceGap,null);
assert(M.dailyHtml(M.dailyModel(gapRows,{freshness:true,now:gapNow}),'2026-11-30').includes('Price Gap Diagnostics'));
console.log('PASS: mutually exclusive price gap observations, independent check status, freshness parity, active scope, unknown status and unsupported sports');


const bd=(id,score,periodScores,winner=1,extra={})=>({id,aKey:'A',bKey:'B',status:'completed',score,periodScores,winner,...extra});
const bdRows=[bd('straight',[2,0],[[21,22],[12,20]]),bd('comeback',[2,1],[[18,21,30],[21,15,29]]),bd('reverse',[0,2],[[19,15],[21,21]],2),bd('bad',[2,0],[[21,21],[20,12]]),bd('missing',[2,0],null),bd('retired',[2,0],[[21,21],[12,12]],1,{statusDetail:'Retired'}),bd('conflict',[2,0],[[21,21],[12,12]],1,{sourceConflicts:[{}]})];
const bm=M.badmintonGameModel([...bdRows,bdRows[0]],'A');
assert.equal(bm.eligible,7);assert.equal(bm.valid,3);assert.deepEqual(bm.results,{'2:0':1,'2:1':1,'0:2':1,'1:2':0});
assert.equal(bm.games[0].win,1);assert.equal(bm.games[2].winRate,100);assert.equal(bm.comebackWins,1);assert.equal(bm.comeback,2);assert.equal(bm.deuceWins,2);
assert.equal(M.badmintonGameModel(bdRows,'B').results['2:0'],1);
assert.equal(M.badmintonGameModel([bdRows[0],{...bdRows[0],winner:2}],'A').valid,0);
assert.equal(M.badmintonGameModel([bd('extra',[2,1],[[21,21,10],[12,12,21]])],'A').valid,0);
assert.equal(M.badmintonGameModel([],'A').games[0].winRate,null);
assert(M.historyHtml(M.historyModel(bdRows,'A','badminton')).includes('วิเคราะห์รายเกม'));
assert.equal(M.historyModel(bdRows,'A','football').badminton,null);
console.log('PASS: badminton verified scores, side reversal, comeback, deciding game, deuce, duplicates, incomplete and invalid scores');

assert.deepEqual(bm.excluded,{conflict:1,nonRegular:1,missing:1,invalid:1,mismatch:0});
assert.equal(Object.values(bm.excluded).reduce((a,b)=>a+b,0)+bm.valid,bm.eligible);
assert.equal(bm.points.find(p=>p.id==='straight').for,43);
assert.equal(bm.points.find(p=>p.id==='comeback').against,65);
assert(M.badmintonGameHtml(bm).includes('คะแนนรวมต่อแมตช์'));
assert(!M.badmintonGameHtml(M.badmintonGameModel([],'A')).includes('NaN'));
console.log('PASS: badminton point totals and exclusion accounting');

const grouped=M.badmintonGameModel(bdRows.map((r,i)=>({...r,competition:i===0?'<Open>':'Tour',discipline:'MS'})),'A');
assert.equal(M.badmintonGroups(grouped,'competition').reduce((s,g)=>s+g.played,0),grouped.valid);
assert.equal(M.badmintonGroups(grouped,'discipline')[0].win,2);
assert(M.badmintonGameHtml(grouped).includes('&lt;Open&gt;'));
assert(M.badmintonGameHtml(grouped).includes('ฟอร์มย้อนหลัง'));
assert(!M.badmintonGameHtml(M.badmintonGameModel([],'A')).includes('NaN'));
console.log('PASS: badminton tournament and discipline summaries, safe labels and rolling windows');

for(const level of [100,300,500,750,1000])assert.equal(M.badmintonLevel('BWF Super '+level),'Super '+level);
assert.equal(M.badmintonLevel('World Junior Championships'),'World Junior Championships');
assert.equal(M.badmintonLevel('World Championships'),'World Championships');
assert.equal(M.badmintonLevel('Thomas Cup'),'Thomas Cup');
assert.equal(M.badmintonLevel('International Challenge'),'International Challenge');
assert.equal(M.badmintonLevel('Unspecified Open'),'ไม่ยืนยันระดับ');
assert.equal(M.badmintonLevel('Super 10000'),'ไม่ยืนยันระดับ');
assert.equal(M.badmintonGroups(grouped,'level').reduce((s,g)=>s+g.played,0),grouped.valid);
assert(M.badmintonGameHtml(grouped).includes('ผลงานแยกตามระดับที่ระบุชัดเจน'));
console.log('PASS: explicit badminton tournament levels and unknown classification');

const levelHtml=M.badmintonGameHtml(grouped);
assert(levelHtml.includes('จำนวนแมตช์ตามระดับการแข่งขัน'));
assert(levelHtml.includes('อัตราชนะตามระดับการแข่งขัน'));
assert(levelHtml.includes('ผลต่างคะแนนเฉลี่ยตามระดับ'));
assert(!levelHtml.includes('NaN'));
console.log('PASS: badminton level monitoring charts');

assert(levelHtml.includes('สเกลคงที่ 0–100%'));
assert(levelHtml.includes('เส้นกลาง = 0'));
assert(levelHtml.includes('อัตราชนะรายเกม'));
assert(levelHtml.includes('อัตราชนะในสถานการณ์เฉพาะ'));
assert(M.badmintonGameHtml(M.badmintonGameModel([],'A')).includes('ไม่มีตัวอย่าง'));
assert(M.badmintonGameHtml(M.badmintonGameModel([bdRows[0]],'B')).includes('fill="#c53030"'));
console.log('PASS: fixed-scale rate charts and signed badminton point differences');

const profileRows=bdRows.map((r,i)=>({...r,a:'<A>',b:'B',date:'2026-11-20',start:'2026-11-20T12:00:00Z',discipline:'singles',provider:'test'}));
const prof=M.badmintonProfile(profileRows,'A','2026-11-21T00:00:00Z');
assert.equal(prof.gameSamples,3);assert.equal(prof.aliases[0],'<A>');assert.equal(M.badmintonProfile(profileRows,'A','2026-11-20T00:00:00Z').records,0);
assert(M.badmintonProfileComparison(profileRows,'A','B','<A>','B','2026-11-21T00:00:00Z').includes('&lt;A&gt;'));
const rank={rank:25,points:40000,publishedDate:'2026-11-17',ageDays:3};
const ranked={...profileRows[0],bwfRanks:[rank,{...rank,rank:40}]};
assert.equal(M.badmintonRankHistory([ranked],'A')[0].opponent,40);
assert.equal(M.badmintonRankHistory([ranked],'B')[0].own,40);
assert.equal(M.badmintonRankHistory([{...ranked,bwfRanks:[{...rank,publishedDate:'2026-11-20'},null]}],'A')[0].own,null);
assert(M.historyHtml(M.historyModel([ranked],'A','badminton')).includes('อันดับ BWF ณ วันแข่งขัน'));
console.log('PASS: badminton archive profiles and historical ranking chart');

{
const rankRows=M.badmintonRankHistory([ranked],'A');
assert.equal(rankRows[0].ownPoints,40000);assert.equal(rankRows[0].outcome,'win');
assert.equal(M.badmintonRankBuckets(rankRows)[2].played,1);
assert.equal(M.badmintonRankBuckets(rankRows,'own')[1].win,1);
assert.equal(M.badmintonRankHistory([ranked,{...ranked,winner:2}],'A').length,0);
assert.equal(M.badmintonRankHistory([{...ranked,bwfRanks:[{...rank,ageDays:4},null]}],'A')[0].own,null);
assert.equal(M.badmintonRankBuckets(M.badmintonRankHistory([{...ranked,bwfRanks:[null,null]}],'A')).at(-1).played,1);
const rankingHtml=M.historyHtml(M.historyModel([ranked],'A','badminton'));
assert(rankingHtml.includes('คะแนนสะสม BWF ณ วันแข่ง'));assert(rankingHtml.includes('อัตราชนะตามช่วงอันดับคู่แข่ง'));assert(!rankingHtml.includes('NaN'));
console.log('PASS: BWF points chart, rank bands, exact date age and duplicate conflict protection');

}

// Extra badminton situation metrics use independent verified denominators.
assert.deepEqual(bm.situations.firstGameWon,{played:1,win:1});
assert.deepEqual(bm.situations.straight,{played:2,win:1});
assert.deepEqual(bm.situations.deciding,{played:1,win:1});
assert.deepEqual(bm.situations.closeGame,{played:4,win:2});
assert(M.badmintonGameHtml(bm).includes('ชนะในแมตช์ตัดสินเกม 3'));
assert(M.badmintonGameHtml(bm).includes('เกมสูสีใช้จำนวนเกม'));
assert.equal(M.badmintonGameModel([bd('awarded',[2,0],[[21,21],[12,12]],1,{statusDetail:'Awarded'})],'A').excluded.nonRegular,1);
assert.equal(M.badmintonGameModel([bdRows[0],{...bdRows[0],competition:'Different event'}],'A').valid,0);
assert.equal(M.badmintonGameModel([],'A').situations.deciding.played,0);
console.log('PASS: first-game conversion, two/three-game performance, close games and inconsistent archive metadata');

{
// Execute the actual coverage-page renderer in a minimal DOM environment.
const vm=require('node:vm'),elements=new Map();
const sandbox={window:{},URLSearchParams,location:{search:''},document:{getElementById:id=>{
 if(id.startsWith('coverage-recovery-'))return null;
 if(!elements.has(id))elements.set(id,{value:''});return elements.get(id);
}},fetch:()=>new Promise(()=>{})};
const code=fs.readFileSync('dist/coverage.js','utf8');
assert(code.includes('function recoveryPanel('));
vm.runInNewContext(code.replace('let monitorPromise=null,monitorSeq=0;',()=> 'globalThis.recoveryPanel=recoveryPanel;let monitorPromise=null,monitorSeq=0;'),sandbox);
const now=Date.parse('2026-12-08T07:30:00Z');
const t={primaryCoverageGoal:{allFixtures:{matches:4,completeFreshMatches:2}},winnerAudit:{recoveryMatchIds:['te-1','te-2']},
 combinedGapQueue:{missingMatches:2,lanes:{normal_source_retry:{matches:1,matchIds:['te-1']},review_fixture_start:{matches:1,matchIds:['te-2']}}}};
const report={date:'2026-12-08',generatedAt:'2026-12-08T07:20:00Z',sports:{tennis:t}};
const render=x=>sandbox.recoveryPanel(x,now);
assert(render(report).html.includes('50.00%'));
assert(render(report).html.includes('match-detail/?id=1'));
assert(render(report).html.includes('ตรวจซ้ำตามรอบปกติ'));
assert.equal(render({...report,generatedAt:'2026-12-08T06:00:00Z'}).html,'');
assert.equal(render({...report,generatedAt:'2026-12-08T08:00:00Z'}).html,'');
const duplicate=JSON.parse(JSON.stringify(report));
duplicate.sports.tennis.combinedGapQueue.lanes.review_fixture_start.matchIds=['te-1'];
assert.equal(render(duplicate).html,'');
assert.equal(render({generatedAt:report.generatedAt,sports:{tennis:{}}}).html,'');
assert(fs.readFileSync('dist/coverage.html','utf8').includes('id="coverage-recovery-results"'));
console.log('PASS: coverage recovery panel renders unique current fixture IDs and rejects stale, future, duplicate or missing reports.');
}
