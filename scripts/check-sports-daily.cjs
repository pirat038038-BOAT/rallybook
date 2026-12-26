const fs=require('fs'),vm=require('vm'),assert=require('assert');const c={window:{},Intl,Date,Set,URL,URLSearchParams};vm.createContext(c);vm.runInContext(fs.readFileSync('dist/hub-core.js','utf8'),c);vm.runInContext(fs.readFileSync('dist/sports-daily.js','utf8'),c);const S=c.window.RallybookSports,rows=[{id:'1',a:'Alpha',b:'Beta',competition:'Cup',country:'TH',gender:'women',time:'12:00',status:'scheduled',score:[null,null],checkedAt:'2026-11-15T00:00:00Z',source:'https://www.espn.com/',provider:'ESPN'},{id:'2',a:'Delta',b:'Gamma',competition:'League',country:'US',time:'11:00',status:'completed',winner:2,score:['2','3'],checkedAt:'2026-11-15T00:00:00Z',source:'https://www.espn.com/',provider:'ESPN'}];assert.equal(S.filter(rows,{q:'alpha',gender:'women',leagues:new Set(['Cup'])}).length,1);assert.equal(S.filter(rows,{leagues:new Set()}).length,0);assert.equal(S.filter(rows,{status:'completed',country:'US'})[0].id,'2');assert.equal(S.sort(rows)[0].id,'2');assert.equal(S.result(rows[0]),'ยังไม่ยืนยันผล');assert.equal(S.result(rows[1]),'B ชนะ');assert(S.table(rows,'football').includes('ราคา X'));assert(!S.table(rows,'basketball').includes('ราคา X'));assert(!S.table([{...rows[0],priceInfo:{draw:2}}],'basketball').includes('ราคา X'));assert(S.table([{...rows[0],a:'<script>'}],'football').includes('&lt;script&gt;'));assert(S.csv([{...rows[0],a:'=unsafe'}]).includes("'=unsafe"));console.log('PASS: multi-filter, league checkboxes, sort, exact result status, sport columns, escaping and CSV formula sanitization');

const multi=[{...rows[0],alsoReportedBy:[{provider:'AiScore'}]},rows[1]];assert.equal(S.filter(multi,{provider:'AiScore'}).length,1);assert.equal(S.metrics(multi).all,2);assert.equal(S.metrics(multi).scheduled,1);assert.equal(S.providerCounts(multi).ESPN,2);assert.equal(S.providerCounts(multi).AiScore,1);const strip=S.dateStrip({dates:{'2026-11-16':{matches:0},'2026-11-17':{matches:24}}},'2026-11-16');assert(strip.includes('data-sports-day="2026-11-17"'));assert(strip.includes('aria-current="date"'));assert(strip.includes('24'));assert(S.result({...rows[1],sourceConflicts:[{}]}).includes('รอตรวจ'));console.log('PASS: provider corroboration filters, status counts, date navigation, upcoming badminton counts and unresolved source conflicts');
vm.runInContext(fs.readFileSync('dist/sports-country-codes.js','utf8'),c);
const contextRows=[{...rows[0],id:'a',competition:'National Basketball Association',country:'US',standings:[{rank:2,points:0,wins:3,losses:1,scope:'Eastern Conference',season:'2026-27',source:'https://example.com/',checkedAt:'2026-11-16T00:00:00Z'},null],prices:[1.1,4],priceInfo:{sides:[{bookmaker:'One'},{bookmaker:'Two'}],sameBookmaker:false,source:'https://example.com/',checkedAt:'2026-11-16T00:00:00Z'}},{...rows[0],id:'b',country:'Australia',competition:'WNBA',standings:[{rank:1,points:5}],prices:[1.2,3]},{...rows[0],id:'c'}];
for(const [field,asc,desc]of [['priceA','a','b'],['pointsA','a','b'],['rankA','b','a']]){assert.equal(S.sort(contextRows,field)[0].id,asc);assert.equal(S.sort(contextRows,field,'desc')[0].id,desc);assert.equal(S.sort(contextRows,field)[2].id,'c');assert.equal(S.sort(contextRows,field,'desc')[2].id,'c')}
assert.equal(S.filter(contextRows,{country:'สหรัฐ',league:'NBA',team:'Alpha'}).length,1);assert.equal(S.filter(contextRows,{country:'US'}).length,1);assert.equal(S.filter(contextRows,{league:'NBA'}).length,1);assert.equal(S.filter(contextRows,{league:'WNBA'}).length,1);assert.equal(S.filter(contextRows,{league:'NBA',team:'Unknown'}).length,0);
assert(S.standingCell(contextRows[0],0).includes('Eastern Conference'));assert(S.standingCell(contextRows[0],0).includes('0 คะแนนลีก'));assert(S.priceCell(contextRows[0],0).includes('คนละ Bookmaker'));assert(S.priceCell(rows[0],0).includes('ยังไม่มีราคายืนยัน'));
const html=fs.readFileSync('dist/sports.html','utf8'),js=fs.readFileSync('dist/sports-daily.js','utf8');for(const m of js.matchAll(/\$\('([^']+)'\)/g))assert(html.includes('id="sports-'+m[1]+'"'),'Missing control '+m[1]);assert(html.includes('id="sports-prices" checked'));assert(!html.includes('<body class="sports-hide-prices"'));
console.log('PASS: decimal/rank/zero-point sorting, unknown last both directions, typed Thai-country/league/team combined filters, NBA versus WNBA, standings scope and visible price provenance');
assert(S.checkEvidence({status:'failed',source:'https://example.com/',checkedAt:'2026-11-16T00:00:00Z'},'rank').includes('รอตรวจใหม่'));
assert(S.checkEvidence({status:'ok',source:'https://example.com/',checkedAt:'2026-11-16T00:00:00Z'},'price').includes('ไม่พบราคาคู่นี้'));
assert(S.coverage([{standings:[{rank:null},{rank:1}],prices:[1.5,2.5],priceInfo:{}}],{}).includes('มีอันดับลีก 1 / 2'));
console.log('PASS: missing-field failure versus checked absence, source evidence and honest per-day coverage counts');


const records=[[2,1,2],[0,1,3]], form={records,previous:[null,{rank:4,season:'2025',source:'https://example.org/table'}]};
for(const sport of ['football','basketball','volleyball','badminton']){
 const headers=S.columns(sport), cells=S.rowCells({...rows[0],form,standings:[{views:{overall:{played:10,wins:6,draws:2,losses:2}}},null]},sport);
 assert.equal(cells.length,headers.length);
 const compactHeaders=S.columns(sport,sport==='football');
 assert.equal((S.table(rows,sport).match(/<td /g)||[]).length,2*compactHeaders.length);
 const get=h=>cells[headers.indexOf(h)];
 if(sport!=='badminton'){
   assert(get('ชนะ ทีมA').includes('6 (60%)'));assert(get('ชนะ ทีมB').includes('0 (0%)'));if(sport==='basketball'){assert(get('Win % ทีมB').includes('ยังไม่มีอัตราชนะ'));assert(!headers.includes('เสมอ ทีมB'));}else assert(get('เสมอ ทีมB').includes(sport==='volleyball'?'ไม่เกี่ยวข้อง':'1 (25%)'));
   assert(get('อันดับในลีก/ทัวร์นาเมนต์ก่อน ทีม B').includes('#4'));assert(!get('อันดับในลีกปัจจุบัน ทีม B').includes('#4'));
 }
 assert.equal(headers.filter(h=>h.startsWith('AI')).length,1);
 assert(headers.filter(h=>h.startsWith('AI')).every(h=>get(h).includes('<summary>รอวิเคราะห์</summary>')&&get(h).includes('20 นัดล่าสุด')&&!get(h).includes('%')));
}
console.log('PASS: compact daily schemas, source-specific W/D/L percentages, team B ranks, empty AI slots and aligned exports.');

// Each timestamp describes its own verified source, never the dataset attempt.
const evidenceRow={...rows[0],date:'2026-11-27',provider:'AiScore',source:'https://www.aiscore.com/',checkedAt:'2026-11-27T01:35:14+07:00',alsoReportedBy:[{provider:'Scores24',source:'https://scores24.live/',checkedAt:'2026-11-27T16:17:10+07:00'}]};
const ev=S.rowCells(evidenceRow,'football').at(-1);
assert(ev.includes('ยืนยันข้อมูลแมตช์:')&&ev.includes('AiScore')&&ev.includes('Scores24'));
assert.equal((ev.match(/ยืนยันข้อมูลแมตช์:/g)||[]).length,2);
assert(ev.includes('01:35:14')&&ev.includes('16:17:10'));
assert(!S.rowCells({...evidenceRow,status:'completed'},'football').at(-1).includes('เกิน 1 ชม.'));
assert(S.rowCells({...evidenceRow,checkedAt:'invalid',alsoReportedBy:[]},'football').at(-1).includes('ยังไม่ยืนยันเวลา'));
console.log('PASS: individual source timestamps, preserved historical confirmation and unknown times');

const supplemental={...rows[0],id:'mo-football-test-abc',date:'2026-11-27',provider:'MoviOdds',supplemental:true,source:'https://moviodds.com/odds?sport=soccer',status:'unconfirmed',winner:null};
const sc=S.rowCells(supplemental,'football');assert.equal(sc.length,S.columns('football').length);assert(sc.at(-1).includes('แมตช์เสริม')&&sc.at(-1).includes('odds-history.html'));assert(!sc.join('').includes('sports-match.html'));assert.equal(S.filter([rows[0],supplemental],{provider:'MoviOdds'}).length,1);assert(S.csv([supplemental]).includes('MoviOdds'));
console.log('PASS: source-only fixtures use independent odds route, filtering and unchanged table columns');

const tourRows=[{...rows[0],id:'t1',competition:'Same Cup',country:'TH',status:'scheduled'},{...rows[0],id:'t2',competition:'Same Cup',country:'TH',status:'completed'},{...rows[0],id:'t3',competition:'Same Cup',country:'US',status:'live'},{...rows[0],id:'t4',competition:'<Cup>',country:'TH',status:'unconfirmed'}];
const tg=S.tournamentGroups(tourRows);assert.equal(tg.length,3);
const th=tg.find(g=>g.title==='Same Cup'&&g.country==='TH');assert.equal(th.matches,2);assert.equal(th.scheduled,1);assert.equal(th.completed,1);
const picked=S.filter(tourRows,{tournamentKeys:new Set([th.key])});assert.equal(picked.length,2);assert(picked.every(r=>r.country==='TH'));
assert.equal(S.filter(tourRows,{tournamentKeys:new Set()}).length,0);
assert.equal(tg.reduce((n,g)=>n+g.matches,0),tourRows.length);
const picker=S.tournamentListHTML(tg,new Set([th.key]));assert.equal((picker.match(/data-view-tournament=/g)||[]).length,3);assert(picker.includes('2 แมตช์')&&picker.includes('&lt;Cup&gt;'));
for(const sport of ['football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis'])assert.equal((S.table(picked,sport).match(/<tbody><tr>/g)||[]).length,1);
console.log('PASS: country-scoped tournament counts, same-name separation, single/multi selection, all eleven board categories');

{
 const X=S;const gs=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:5,live:2,completed:3,level:'ATP 250'},{key:'b',title:'UTR Pro Tennis',country:'US',matches:8,scheduled:4,live:1,completed:2,level:'UTR Series'},{key:'c',title:'La Liga',country:'ES',matches:6,scheduled:2,live:0,completed:4}];
 const visible=X.tournamentSearch(gs,'utr');assert.equal(visible.length,1);assert.equal(visible[0].key,'b');
 const selected=X.tournamentSelection(gs,new Set(['a']),visible,'add');assert.deepEqual([...selected],['a','b']);
 const removed=X.tournamentSelection(gs,selected,visible,'remove');assert.deepEqual([...removed],['a']);
 assert.equal(X.tournamentSearch(gs,'',true,selected).length,2);assert.equal(X.tournamentSearch(gs,'',false,selected,'count')[0].key,'a');assert.equal(X.tournamentTotals(gs).matches,24);
 const html=X.tournamentListHTML(gs,selected);assert(html.includes('รวมผลค้นหารายการ')&&html.includes('data-tournament-check')&&html.includes('data-open-tournament'));
 console.log('PASS independent tournament search, hidden selection preservation, select/remove visible, selected-only and totals');
}

{
 const X=S;
 const gs=[{key:'a',title:'Premier League',country:'GB',matches:10,scheduled:5,live:2,completed:3,level:'ATP 250'},{key:'b',title:'UTR Pro Tennis',country:'US',matches:8,scheduled:4,live:0,completed:2,level:'UTR Series'},{key:'c',title:'La Liga',country:'ES',matches:6,scheduled:2,live:0,completed:4}];
 const v=X.tournamentSearch(gs,'',false,null,'countAsc',{country:'GB',status:'live'});assert.equal(v.length,1);assert.equal(v[0].key,'a');
 assert.equal(X.tournamentSearch(gs,'',false,null,'countAsc',{status:'other'})[0].key,'b');
 assert.equal(X.tournamentSearch(gs,'',false,null,'countAsc')[0].key,'c');
 const h=X.tournamentListHTML(v,new Set(['a','c']),gs);assert(h.includes('data-tournament-header')&&h.includes('data-tournament-status="live"')&&h.includes('เฉพาะที่เลือก')&&h.includes('รวมทั้งหมด'));
 console.log('PASS country/status filters, ascending count, selected totals and status buttons');
}

{
 const at='2026-11-17T00:00:00Z',source='https://scores24.live/en/basketball/example';
 for(const [status,label] of [['missing_response','ต้นทางไม่ส่ง Match นี้กลับ'],['no_price','ต้นทางยังไม่มีราคาครบ A/B'],['ambiguous_identity','พบ Match ซ้ำ'],['conflicting_response','ข้อมูลราคาต้นทางขัดแย้งกัน'],['invalid_identity_or_market','ยังยืนยัน Match หรือตลาดราคาไม่ได้'],['deferred','ยังไม่ถึงรอบตรวจ']]){
  const m={...rows[0],priceCheck:{status,checkedAt:at,source}};
  assert(S.table([m],'basketball').includes(label),status);
  const retained={...m,prices:[1.8,2.0],priceInfo:{provider:'Scores24',source,checkedAt:at,sides:[{bookmaker:'Test'},{bookmaker:'Test'}]}};
  const html=S.table([retained],'basketball');assert(html.includes('1.80')&&html.includes('คงราคาบันทึกเดิม'),status);
 }
 console.log('PASS explicit source-check status labels and retained previously verified price');
}

{
 const t='2026-11-30T12:00:00Z',now=Date.parse(t);
 const age=info=>S.dailyPriceAge(info,now);
 assert.equal(age({checkedAt:t}),'recent');
 assert.equal(age({checkedAt:'2026-11-30T10:59:00Z'}),'old');
 assert.equal(age({checkedAt:t,phase:'close'}),'historical');
 assert.equal(age({checkedAt:t,observationBasis:'last_price_change'}),'historical');
 assert.equal(age({checkedAt:'2026-11-30T13:00:00Z'}),'unknown');
 const row={...rows[0],prices:[2.1,3],priceInfo:{provider:'API-Football',source:'https://www.api-football.com/',checkedAt:t,dailyArchiveBridge:true,sides:[{bookmaker:'Book'},{bookmaker:'Book'}],draw:3.2}};
 const html=S.table([row],'football');assert(html.includes('จากคลังราคาที่ตรวจสอบแล้ว')&&html.includes('3.20'));
 console.log('PASS daily price observation age and archive bridge display');
}

{
 const fixture={...rows[0],priceInfo:{provider:'Test'}};
 const cases=[{...fixture,prices:[]},{...fixture,prices:[2]},{...fixture,prices:[2,Infinity]},{...fixture,prices:[2,3]}];
 assert(S.coverage(cases,{}).includes('มีราคา A/B 1 / 4 คู่'));
}

{
 const base={...rows[0],status:'scheduled',date:'2026-11-30',time:'12:00',prices:[2,3],priceInfo:{draw:3.2},standings:[{rank:1,points:0,wins:0,draws:0,losses:0},null],form:{previous:[{rank:2},null],records:[[0,0,0],[1,2,3]]}};
 const missing=S.dailyMissingColumns([base],'football');
 const field=name=>missing.find(f=>f.name===name);
 assert.equal(field('ราคา X').missing,0);
 assert.equal(field('คะแนนลีก A').missing,0);
 assert.equal(field('อันดับลีก B').missing,1);
 assert.equal(field('อันดับฤดูกาลก่อน B').missing,1);
 assert.equal(field('ชนะ B').missing,0);
 assert.equal(field('เสมอ A').missing,0);
 assert(!field('สกอร์'));
 assert(S.dailyMissingColumns([{...base,status:'completed',score:[0,0]}],'football').some(f=>f.name==='สกอร์'&&f.missing===0));
 assert(!S.dailyMissingColumns([base],'badminton').some(f=>f.name==='อันดับลีก A'));
 assert(S.dailyMissingColumnsHtml([base],'football').includes('ตรวจสอบคอลัมน์ที่ข้อมูลไม่ครบ'));
}

// BWF ranking fields use their own dated fixture binding, never a league table.
const bm={...rows[0],date:'2026-11-30',start:'2026-11-30T10:00:00+07:00',provider:'Scores24',aId:'1',bId:'2',gender:'men',discipline:'singles'};
const br={bwfId:'12345',rank:25,points:40000,publishedDate:'2026-11-23',source:'https://bwfbadminton.com/rankings/'};
const binding=Object.fromEntries(['provider','aId','bId','start','gender','discipline'].map(k=>[k,bm[k]]));
const rd={sport:'badminton',date:bm.date,matches:{[bm.id]:{binding,ranks:[br,null]}}};
const boundRanks=S.verifiedDailyRanks(bm,rd,bm.date,new Date('2026-11-30T00:00:00+07:00'));
assert.equal(boundRanks[0]?.rank,25);assert.equal(boundRanks[1],null);
assert.equal(S.verifiedDailyRanks({...bm,aId:'wrong'},rd,bm.date)[0],null);
assert.equal(S.verifiedDailyRanks(bm,{...rd,date:'2026-11-29'},bm.date)[0],null);
const rankedBM={...bm,bwfRanks:boundRanks};
assert.equal(S.value(rankedBM,'rankA'),25);assert.equal(S.value(rankedBM,'pointsA'),40000);
const rankCells=S.rowCells(rankedBM,'badminton');
const rankColumns=S.columns('badminton');
const verifiedCell=rankCells[rankColumns.indexOf('อันดับโลก A')];
assert(verifiedCell.includes('#25')&&verifiedCell.includes('ประกาศ 2026-11-23')&&verifiedCell.includes(br.source));
assert(verifiedCell.includes('https://bwfbadminton.com/player/12345'));
assert.deepEqual(S.badmintonProfileLinks({...bm,bwfRanks:[null,null]},0),[]);
{
 const pair={...bm,gender:'mixed',discipline:'doubles',aId:'first',bId:'second'};
 const pairBinding=Object.fromEntries(Object.keys(binding).map(k=>[k,pair[k]]));
 const lookup=(a,b)=>S.verifiedDailyRanks(pair,{...rd,matches:{[pair.id]:{binding:pairBinding,ranks:[a,b]}}},pair.date,new Date('2026-11-30T00:00:00+07:00'));
 const left={...br,bwfId:'11+2'},right={...br,bwfId:'3+4'};
 const ranks=lookup(left,right);
 assert.deepEqual(S.badmintonProfileLinks({...pair,bwfRanks:ranks},0),['https://bwfbadminton.com/player/2','https://bwfbadminton.com/player/11']);
 for(const id of ['1','1+1','1+0','1+2+3','2+<img>','01+2'])assert.equal(lookup({...left,bwfId:id},right)[0],null);
 assert.deepEqual(lookup(left,{...right,bwfId:'4+11'}),[null,null]);
 assert.deepEqual(lookup(left,{...right,publishedDate:'2026-11-24'}),[null,null]);
 const earlier={bwfId:'11+2',publishedDate:'2026-10-01',participantKey:'Scores24|badminton|mixed|doubles|first',source:br.source};
 const project=(profiles,bound=pairBinding,ranks=[null,null])=>S.badmintonDailyBoard({board:{...rd,matches:[pair]},date:pair.date,
  ranks:{...rd,matches:{[pair.id]:{binding:bound,ranks,profiles}}},now:Date.parse('2026-11-30T10:00:00+07:00')}).rows[0];
 const old=project([earlier,null]);
 assert.deepEqual(old.bwfRanks,[null,null]);
 assert.equal(S.badmintonProfileLinks(old,0).length,2);
 assert.match(S.table([old],'badminton'),/ยังไม่ยืนยันอันดับ/);
 for(const change of [{bwfId:'11'},{participantKey:earlier.participantKey+'x'},{source:'https://example.com/'},{publishedDate:pair.date},{publishedDate:'2026-02-30'}]){
  assert.deepEqual(project([{...earlier,...change},null]).bwfProfiles,[null,null]);
 }
 assert.deepEqual(project([earlier,null],{...pairBinding,start:'other'}).bwfProfiles,[null,null]);
 assert.deepEqual(project([earlier,null],pairBinding,[null,{...right,bwfId:'2+3'}]).bwfProfiles,[null,null]);
 assert.deepEqual(project([earlier,{...earlier,participantKey:'Scores24|badminton|mixed|doubles|second'}]).bwfProfiles,[null,null]);
 const native={...pair,provider:'BWF import',source:'https://bwf.tournamentsoftware.com/tournament/event',category:'XD',id:'bwf-badminton-event-match',sourceEventId:'event',sourceMatchId:'match',aId:'101+202',bId:'303+404'};
 assert.equal(S.badmintonProfileLinks(native,1).length,2);
 for(const patch of [{aId:'101+303'},{sourceConflicts:true},{provider:'Scores24'},{source:'https://bwf.tournamentsoftware.com.evil.invalid/tournament/event'}])assert.deepEqual(S.badmintonProfileLinks({...native,...patch},1),[]);
}
const missingCell=rankCells[rankColumns.indexOf('อันดับโลก B')];
assert(missingCell.includes('ยังไม่ยืนยันอันดับ')&&missingCell.includes('ประกาศ BWF')&&missingCell.includes('source=badmintok'));
for(const source of ['https://badmintok.my/rankings','https://bwfbadminton.com.evil.invalid/rankings/','https://bwfbadminton.com/rankings/?secret=1']){
 const wrong={sport:'badminton',date:bm.date,matches:{[bm.id]:{binding,ranks:[{...br,source},null]}}};
 assert.equal(S.verifiedDailyRanks(bm,wrong,bm.date,new Date('2026-11-30T00:00:00+07:00'))[0],null);
}
assert(S.dailyMissingColumns([rankedBM],'badminton').some(f=>f.name==='อันดับโลก B'&&f.missing===1));
console.log('PASS: BWF daily columns and exact rank binding');

assert.equal(S.verifiedDailyRanks(bm,rd,bm.date,new Date('2026-11-22T23:59:00+07:00'))[0],null);

// Badminton daily gap audit distinguishes recorded prices from fresh verified pairs.
const qaNow=Date.parse('2026-12-01T09:00:00+07:00');
const qaInfo={provider:'Scores24',sourceMatchId:'123',market:'match_winner',identityVerified:true,sameBookmaker:true,source:'https://scores24.live/en/badminton/m-123',checkedAt:'2026-12-01T08:30:00+07:00',phase:'prematch',sides:[{price:1.8,bookmaker:'Book'},{price:2.1,bookmaker:'book'}]};
const qaRow={...rows[0],id:'scores24-badminton-123',provider:'Scores24',date:'2026-12-01',status:'scheduled',prices:[1.8,2.1],priceInfo:qaInfo,bwfRanks:[{rank:25,points:0},null]};
assert(S.badmintonFreshPair(qaRow,qaNow));
assert(!S.badmintonFreshPair({...qaRow,status:'live'},qaNow));
assert(!S.badmintonFreshPair({...qaRow,priceInfo:{...qaInfo,rowBinding:{id:'wrong'}}},qaNow));
assert(!S.badmintonFreshPair({...qaRow,priceInfo:{...qaInfo,identityVerified:false}},qaNow));
const qaGaps=S.badmintonColumnGaps([qaRow,{...qaRow,id:'finished',status:'completed',winner:1,score:['2','0'],periodScores:[['21','21'],['20','15']]}],qaNow);
assert.equal(qaGaps.find(x=>x.field==='คะแนนสะสม A').missing,0);
assert.equal(qaGaps.find(x=>x.field==='อันดับโลก B').missing,2);
assert.equal(qaGaps.find(x=>x.field==='คะแนนรายเกม').missing,1);
assert.equal(qaGaps.find(x=>x.field==='ราคาคู่ A/B ยืนยันไม่เกิน 1 ชม.').missing,0);
console.log('PASS: badminton daily column audit uses validated games and phase-specific fresh price pair');

const fdNow=Date.parse('2026-12-01T11:00:00+07:00');
const fdMatch={...rows[0],a:'Alpha',b:'Beta',gender:'men',date:'2026-12-01',status:'scheduled',sourceContexts:[{provider:'ESPN',feed:'soccer/eng.1',seasonYear:2026,tableKey:'ESPN|soccer/eng.1|2026',teamIds:['11','22']}]};
const fdTable={feed:'soccer/eng.1',seasonYear:2026,start:'2026-08-01',end:'2027-05-31',source:'https://api.football-data.org/v4/competitions/PL/standings?season=2026',checkedAt:'2026-12-01T03:30:00Z',rows:[{teamId:1,aliases:['Alpha'],rank:1,points:4,played:3,wins:1,draws:1,losses:1},{teamId:2,aliases:['Beta'],rank:2,points:0,played:3,wins:0,draws:0,losses:3}]};
const fdDoc={provider:'Football-Data.org',enabled:true,tables:{'soccer/eng.1|2026':fdTable}};
const fdPair=S.footballDataPair(fdMatch,fdDoc,fdNow);
assert.equal(fdPair[0].rank,1);assert.equal(fdPair[1].points,0);
assert.equal(S.footballDataPair({...fdMatch,gender:'women'},fdDoc,fdNow)[0],null);
assert.equal(S.footballDataPair({...fdMatch,status:'completed'},fdDoc,fdNow)[0],null);
assert.equal(S.footballDataPair(fdMatch,{...fdDoc,enabled:false},fdNow)[0],null);
assert.equal(S.footballDataPair({...fdMatch,b:'Other'},fdDoc,fdNow)[0],null);
assert.equal(S.footballDataPair(fdMatch,fdDoc,fdNow+25*3600000)[0],null);
const fdFilled={...fdMatch,footballDataStandings:fdPair};
assert(S.standingCell(fdFilled,0).includes('Football data provided by the Football-Data.org API'));
assert(S.dailyMissingColumns([fdFilled],'football').some(f=>f.name==='คะแนนลีก B'&&f.missing===0));
assert(S.dailyMissingColumns([fdFilled],'football').some(f=>f.name==='เสมอ B'&&f.missing===0));
assert.equal(S.footballDataPair({...fdMatch,kickoffConfirmed:false},fdDoc,fdNow)[0],null);
for(const sourceContexts of [null,{},[null,'bad']])assert.equal(S.footballDataPair({...fdMatch,sourceContexts},fdDoc,fdNow)[0],null);
assert.equal(S.footballDataPair({...fdMatch,sourceContexts:[null,...fdMatch.sourceContexts]},fdDoc,fdNow)[0].rank,1);
for(const patch of [{rank:3},{teamId:1000000001},{points:10001}])assert.equal(S.footballDataPair(fdMatch,{...fdDoc,tables:{'soccer/eng.1|2026':{...fdTable,rows:[{...fdTable.rows[0],...patch},fdTable.rows[1]]}}},fdNow)[0],null);
console.log('PASS: free football table fallback exact pair, eligibility, freshness, malformed context and credit');

const fdMatchDoc={provider:'Football-Data.org',enabled:true,checkedAt:'2026-12-01T03:30:00Z',dateFrom:'2026-11-30',dateTo:'2026-12-03',matches:[{date:'2026-12-01',time:'12:00',competition:'Premier League',a:'<script>',b:'Beta',status:'FINISHED',score:[2,0]}]};
assert(S.footballDataBoard(fdMatchDoc,'2026-12-01',fdNow).includes('2 : 0'));
assert(S.footballDataBoard(fdMatchDoc,'2026-12-01',fdNow).includes('&lt;script&gt;'));
assert.equal(S.footballDataBoard(fdMatchDoc,'2026-12-02',fdNow),'');
assert.equal(S.footballDataBoard(fdMatchDoc,'2026-12-01',fdNow+25*3600000),'');
assert(S.footballDataFallbackBoard(fdMatchDoc,'2026-12-01',fdNow).startsWith('<details open>'));
assert.equal(S.footballDataFallbackBoard(fdMatchDoc,'2026-12-02',fdNow),'');
assert.equal(S.footballDataFallbackBoard(fdMatchDoc,'2026-12-01',fdNow+25*3600000),'');
assert.equal(S.footballDataFallbackBoard(null,'2026-12-01',fdNow),'');
console.log('PASS: separate Football-Data.org board, selected day, freshness and escaping');

// Unknown tournament dates are visible in the season catalog, not active OOP.
const calTest={schema:1,seasons:{'2026':{checkedAt:'2026-12-01T08:00:00Z',status:'partial',rejected:1,events:[{provider:'Badminton API',name:'Test Open',from:'2026-12-01',to:'2026-12-06',aliases:['Test Open']},{provider:'Badminton API',name:'Unknown Open',from:null,to:null,aliases:['Unknown Open']}]}}};
const calInfo=S.badmintonSeasonSummary(calTest,'2026-12-01');
assert.equal(calInfo.events.length,2);assert.equal(calInfo.dated,1);assert.equal(calInfo.undated,1);
assert.equal(S.badmintonEventWatch({schema:1,events:calInfo.events},'2026-12-01',[]).length,1);
assert.equal(S.badmintonSeasonSummary(calTest,'2027-01-01'),null);
console.log('PASS: season catalog and explicit missing-date handling');

// Reference catalogs: search, numeric sorting, missing values last, no fabricated counts.
const refCat={schema:1,catalogs:{countries:{entries:[{id:'THA',name:'Thailand',players:611,active_players:201,titles:136,titles_by_discipline:{MS:20,WS:50}},{id:'AAA',name:'Alpha',players:7,active_players:0,titles:0,titles_by_discipline:{MS:0}},{id:'ZZZ',name:'Zulu'}]},series:{entries:[{id:'test-open',name:'Test Open',editions:7},{id:'other-open',name:'Other Open',editions:12}]}}};
assert.equal(S.badmintonReferenceRows(refCat,'countries','tha')[0].id,'THA');
assert.deepEqual(Array.from(S.badmintonReferenceRows(refCat,'countries','','players','desc'),r=>r.id),['THA','AAA','ZZZ']);
assert.deepEqual(Array.from(S.badmintonReferenceRows(refCat,'countries','','MS','asc'),r=>r.id),['AAA','THA','ZZZ']);
assert.equal(S.badmintonReferenceRows(refCat,'countries','Alpha')[0].active_players,0);
assert.equal(S.badmintonReferenceRows(refCat,'series','','editions','desc')[0].id,'other-open');
assert.equal(S.badmintonReferenceRows(refCat,'unknown').length,0);
console.log('PASS: badminton free reference catalog search and sorting');

// Free-tier attribution must remain visible on the daily and match surfaces.
for(const page of ['index.html','sports.html','sports-match.html']){
 const markup=fs.readFileSync('dist/'+page,'utf8');
 const footer=markup.match(/<footer\b[^>]*>[\s\S]*?<\/footer>/g)||[];
 assert(footer.some(x=>x.includes('href="https://sportstatsapi.com"')&&x.includes('>Data: SportStatsAPI</a>')&&!/\bhidden\b|display\s*:\s*none/i.test(x)),'Missing visible SportStatsAPI attribution: '+page);
}
console.log('PASS: visible linked SportStatsAPI attribution on three data surfaces');

const lmBase={country:'GB',competition:'League <test>',gender:'men',provider:'ESPN',status:'scheduled',standings:[{rank:1,points:0,views:{overall:{wins:0,draws:0,losses:0}}},null]};
const lmAlt={rank:2,points:0,wins:0,draws:0,losses:0};
const lmRows=[lmBase,{...lmBase,status:'live',footballDataStandings:[lmAlt,lmAlt]},{...lmBase,status:'completed'},{...lmBase,provider:'Other',gender:'women'}];
const lm=S.footballLeagueMonitor(lmRows);
assert.equal(lm.length,2);
const lmMen=lm.find(g=>g.provider==='ESPN');
assert.equal(lmMen.matches,2);assert.equal(lmMen.primary,10);assert.equal(lmMen.recovered,5);assert.equal(lmMen.missing,5);assert.equal(lmMen.coveragePct,75);
assert.equal(lm.find(g=>g.provider==='Other').coveragePct,50);
assert(S.footballLeagueMonitorHtml(lmRows).includes('League &lt;test&gt;'));
assert(S.footballLeagueMonitorHtml(lmRows).includes('75.00%'));
assert.equal(S.footballLeagueMonitorHtml([]),'');
assert.equal(S.footballLeagueMonitor([{...lmBase,standings:[{rank:0,points:0,wins:0,draws:0,losses:0},null],form:{records:[[1,2,3],[1,2,3]]}}])[0].primary,4);
console.log('PASS: football league monitor separates verified fallback, zero counts, source scope and excludes historical form');

// Free player discovery: source IDs and name scores are not verified identities.
const discovery={schema:1,playerSearch:{alpha:{query:'Alpha Test',checkedAt:'2026-12-01T11:00:00Z',bindingStatus:'unverified_candidates',candidates:[{id:'pl_one',name:'Alpha Test',country:'THA',score:100},{id:'pl_two',name:'Alpha T',country:'DEN',score:80},{id:'tr_wrong',name:'Alpha Test',country:'THA',score:100}]},empty:{query:'Beta Test',checkedAt:'2026-12-01T11:00:00Z',bindingStatus:'unverified_candidates',candidates:[]},wrong:{query:'Wrong',checkedAt:'2026-12-01T11:00:00Z',bindingStatus:'verified',candidates:[{id:'pl_wrong',name:'Wrong',score:100}]}}};
assert.equal(S.badmintonPlayerCandidates(discovery).length,2);
assert.equal(S.badmintonPlayerCandidates(discovery,'pl_two')[0].country,'DEN');
assert.equal(S.badmintonPlayerCandidates(discovery,'','THA').length,1);
assert.equal(S.badmintonPlayerCandidates(discovery,'','',true)[0].id,'pl_one');
assert(S.badmintonPlayerCandidates(discovery).every(x=>x.bindingStatus==='unverified_candidates'));
assert.equal(S.badmintonPlayerCandidates({schema:1}).length,0);
console.log('PASS: badminton cached player search filters and unverified candidate safeguards');

// Missing source values must not look complete, nor historical prices look current.
const placeholders={...qaRow,time:' TBD ',competition:'unknown',country:'ไม่มีข้อมูล',round:'-',gender:'null',discipline:'singles',a:'TBD',b:'unknown',status:'unknown'};
const missingFields=S.badmintonColumnGaps([placeholders],qaNow);
for(const field of ['เวลา','รายการ','ประเทศ','รอบ','ประเภท','ผู้แข่งขัน A','ผู้แข่งขัน B','สถานะ'])assert.equal(missingFields.find(x=>x.field===field).missing,1);
for(const priceInfo of [{...qaInfo,phase:' opening '},{...qaInfo,stage:' closing '},{...qaInfo,observationBasis:' last_price_change '},{...qaInfo,checkedAt:'2026-11-30T11:00:00'}])assert(!S.badmintonFreshPair({...qaRow,priceInfo},qaNow));
const invalidScore=S.badmintonColumnGaps([{...qaRow,status:'completed',score:['unknown','2'],statusDetail:'Awarded'}],qaNow);
assert.equal(invalidScore.find(x=>x.field==='คะแนน').missing,1);
assert.equal(invalidScore.find(x=>x.field==='คะแนนรายเกม').eligible,0);
console.log('PASS: badminton placeholders, invalid score and explicit price time evidence');

{
 const t=Date.parse('2026-12-01T08:00:00Z'), stamp=new Date(t).toISOString();
 const r={time:'15:00',competition:'League',a:'<script>',b:'Beta',status:'completed',score:[2,0],checkedAt:stamp};
 const day={window:'complete',sourceCheckedAt:{'2026-11-30':stamp,'2026-12-01':stamp},matches:[r]};
 const doc={provider:'SportAPI.ai',enabled:true,checkedAt:stamp,days:{'2026-12-01':day}};
 const html=S.sportApiFootballBoard(doc,'2026-12-01',t,true);
 assert(html.includes('SportAPI.ai')&&html.includes('2 : 0')&&html.includes('&lt;script&gt;')&&html.includes('<details open>'));
 assert(!S.sportApiFootballBoard({...doc,enabled:false},'2026-12-01',t));
 assert(!S.sportApiFootballBoard(doc,'2026-12-01',t+7200001));
 assert(!S.sportApiFootballBoard({...doc,days:{'2026-12-01':{...day,matches:[{...r,status:'live'}]}}},'2026-12-01',t).includes('2 : 0'));
 console.log('PASS SportAPI.ai isolated source board');
}

const retainedCal={schema:1,seasons:{'2026':{checkedAt:'2026-12-01T08:00:00Z',status:'partial',events:[{provider:'Badminton API',name:'Old Open',observedAt:'2026-11-30T08:00:00Z',retainedPrevious:true},{provider:'Badminton API',name:'Legacy'},{provider:'Badminton API',name:'New Open',observedAt:'2026-12-01T08:00:00Z',retainedPrevious:false}]}}};
const retainedInfo=S.badmintonSeasonSummary(retainedCal,'2026-12-01');assert.equal(retainedInfo.retained,1);assert.equal(retainedInfo.unverifiedTime,1);assert.equal(retainedInfo.events.length,3);
console.log('PASS: calendar retained and legacy evidence counts');

{
 const now=Date.parse('2026-12-01T08:00:00Z'),stamp=new Date(now).toISOString();
 const pair={season:'2026/27',checkedAt:stamp,a:{rank:1,points:7,wins:2,draws:1,losses:0},b:{rank:2,points:-1,wins:0,draws:0,losses:3}};
 const r={time:'15:00',competition:'League',a:'A',b:'B',status:'scheduled',score:[null,null],checkedAt:stamp,standings:pair};
 const doc={provider:'SportAPI.ai',enabled:true,checkedAt:stamp,days:{'2026-12-01':{window:'complete',sourceCheckedAt:{'2026-11-30':stamp,'2026-12-01':stamp},matches:[r]}}};
 const html=S.sportApiFootballBoard(doc,'2026-12-01',now);
 assert(html.includes('อันดับ 1 · 7 คะแนน')&&html.includes('อันดับ 2 · -1 คะแนน')&&html.includes('ช/ส/พ 2/1/0'));
 r.status='completed';assert(!S.sportApiFootballBoard(doc,'2026-12-01',now).includes('อันดับ 1 · 7 คะแนน'));
 r.status='scheduled';pair.checkedAt='2026-11-29T08:00:00Z';assert(!S.sportApiFootballBoard(doc,'2026-12-01',now).includes('อันดับ 1 · 7 คะแนน'));
 console.log('PASS SportAPI.ai current standings display and historical/expiry guards');
}

{
 const now=Date.parse('2026-12-01T08:00:00Z'),stamp=new Date(now).toISOString();
 const team={rank:1,points:0,wins:0,draws:0,losses:0};
 const pair={season:'2026/27',checkedAt:stamp,a:team,b:{...team,rank:2}};
 const r={time:'15:00',competition:'League <A>',a:'A',b:'B',status:'scheduled',checkedAt:stamp,standings:pair};
 const doc={provider:'SportAPI.ai',enabled:true,checkedAt:stamp,days:{'2026-12-01':{window:'complete',sourceCheckedAt:{'2026-11-30':stamp,'2026-12-01':stamp},matches:[r,{...r,standings:null},{...r,status:'completed'}]}}};
 const html=S.sportApiFootballBoard(doc,'2026-12-01',now);
 assert(html.includes('Monitoring ตารางคะแนน SportAPI.ai · 1/2 · 50.00%'));
 assert(html.includes('League &lt;A&gt;'));
 pair.checkedAt='2026-11-29T08:00:00Z';
 assert(S.sportApiFootballBoard(doc,'2026-12-01',now).includes('0/2 · 0.00%'));
 doc.days['2026-12-01'].matches=[{...r,status:'completed'}];
 assert(S.sportApiFootballBoard(doc,'2026-12-01',now).includes('0/0 · —'));
 console.log('PASS SportAPI.ai standings coverage monitor and expiry');
}

const seasonFilterRows=[{name:'Alpha Open',country:'THA',from:'2026-12-02',to:'2026-12-06',status:'upcoming',level:'senior',prizeMoney:100},{name:'Beta Cup',country:'JPN',from:'2026-12-10',to:'2026-12-12',status:'upcoming',level:'junior',prizeMoney:200},{name:'Unknown Open',country:'THA',from:null,to:null,status:'unknown'},{name:'Past Open',country:'THA',from:'2026-11-01',to:'2026-11-04',status:'finished'}];
const seasonNames=rows=>Array.from(rows,x=>x.name);
assert.deepEqual(seasonNames(S.badmintonSeasonRows(seasonFilterRows,'2026-12-01',{range:'7'})),['Alpha Open']);
assert.deepEqual(seasonNames(S.badmintonSeasonRows(seasonFilterRows,'2026-12-01',{range:'30',sort:'prize'})),['Beta Cup','Alpha Open']);
assert.deepEqual(seasonNames(S.badmintonSeasonRows(seasonFilterRows,'2026-12-01',{range:'undated',country:'THA'})),['Unknown Open']);
assert.deepEqual(seasonNames(S.badmintonSeasonRows(seasonFilterRows,'2026-12-03',{range:'active',level:'senior'})),['Alpha Open']);
assert.deepEqual(seasonNames(S.badmintonSeasonRows(seasonFilterRows,'2026-12-01',{range:'past',status:'finished'})),['Past Open']);
assert.equal(S.badmintonSeasonRows(seasonFilterRows,'2026-12-01',{query:'jpn',level:'senior'}).length,0);
console.log('PASS: season calendar search, date ranges, missing dates, category and sort');

{
 const mixed=[{...rows[0],id:'first',country:'US',competition:'NCAA'},{...rows[1],id:'second',country:'JP',competition:'SV League'},{...rows[0],id:'third',country:'TH',competition:'Thailand League'}];
 for(const sport of ['football','basketball','volleyball','badminton','baseball']){
  const t=S.table(mixed,sport);
  assert.equal((t.match(/<table\b/g)||[]).length,1);
  assert.equal((t.match(/<thead>/g)||[]).length,1);
  assert.equal((t.match(/<tbody>/g)||[]).length,1);
  assert.equal((t.match(/<tr>/g)||[]).length,mixed.length+1);
  assert(t.indexOf('NCAA')<t.indexOf('SV League')&&t.indexOf('SV League')<t.indexOf('Thailand League'));
  assert(!t.includes('sports-country')&&!t.includes('sports-league'));
  assert.equal(S.filter(mixed,{country:'JP'}).length,1);
 }
 assert(!html.includes('id="sports-view"'));
 assert(!js.includes("$('view')"));
 assert(js.includes("shown.length?table(shown,sport):"));
 assert(js.includes("u.searchParams.delete('view')"));
 console.log('PASS continuous daily table across countries and leagues, single header and preserved filters');
}

{
 const attributes={},hero={textContent:'รวมหลายลีก แยกตามประเทศและรายการ'};
 let removed=0;const legacy={closest:s=>s==='label'?{remove(){removed++}}:null};
 const result={setAttribute(k,v){attributes[k]=v}};
 const doc={getElementById:id=>id==='sports-view'?legacy:id==='sports-results'?result:null,querySelector:s=>s==='main .hero p'?hero:null};
 S.syncContinuousDailyShell(doc);
 assert.equal(removed,1);
 assert(hero.textContent.includes('แสดงในตารางเดียวต่อเนื่อง'));
 assert.equal(attributes.tabindex,'0');
 assert(attributes['aria-label'].includes('เลื่อนแนวนอนได้'));
 assert.doesNotThrow(()=>S.syncContinuousDailyShell({getElementById:()=>null,querySelector:()=>null}));
 assert(js.includes('async function start(){syncContinuousDailyShell(document);'));
 console.log('PASS continuous daily legacy shell migration and accessible shared scroll region');
}

{
 let writes=0,markup='',width=6000;
 const host={scrollLeft:1750,clientWidth:1000,get scrollWidth(){return width},get firstElementChild(){return markup?{}:null},set innerHTML(v){markup=v;writes++;this.scrollLeft=0},get innerHTML(){return markup}};
 S.renderContinuousResults(host,'<table>first</table>');assert.equal(host.scrollLeft,1750);assert.equal(writes,1);
 S.renderContinuousResults(host,'<table>first</table>');assert.equal(writes,1);
 host.scrollLeft=2000;S.renderContinuousResults(host,'<table>updated</table>');assert.equal(host.scrollLeft,2000);assert.equal(writes,2);
 width=1300;S.renderContinuousResults(host,'<table>narrow</table>');assert.equal(host.scrollLeft,300);
 width=1000;S.renderContinuousResults(host,'<p>empty</p>');assert.equal(host.scrollLeft,0);
 assert(js.includes("continuousRenderCache.delete($('results'))"));
 console.log('PASS continuous daily horizontal position survives same-date refresh; unchanged table is not rebuilt; narrower results clamp scroll');
}

{
 const X=S,base={competition:'Time League',country:'TH',a:'A',b:'B'},other={...base,competition:'Other League'};
 const fixtures=[{...base,id:'late',time:'23:10',status:'scheduled'},{...base,id:'early',time:'00:00',status:'completed'},{...base,id:'unknown',time:'TBD',status:'scheduled'},{...base,id:'badtime',time:'24:00',status:'scheduled'},{...base,id:'cancel',time:'23:59',status:'cancelled'},{...base,id:'postpone',time:'22:00',status:'postponed'},{...base,id:'late',time:'23:58',status:'scheduled'},{...other,id:'single',time:'09:30',status:'scheduled'}];
 const groups=X.tournamentGroups(fixtures),g=groups.find(r=>r.title==='Time League'),single=groups.find(r=>r.title==='Other League');
 assert.equal(g.matches,6);assert.equal(g.firstTime,'00:00');assert.equal(g.lastTime,'23:10');assert.equal(g.timedMatches,2);assert.equal(g.timeEligible,4);assert.equal(single.firstTime,'09:30');assert.equal(single.lastTime,'09:30');
 const html=X.tournamentListHTML(groups,new Set(groups.map(r=>r.key)));assert(html.includes('เวลาเริ่มคู่แรก – คู่สุดท้าย (ไทย)')&&html.includes('00:00 – 23:10')&&html.includes('ทราบเวลา 2/4')&&html.includes('09:30 – 09:30'));
 const rowWidths=[...html.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map(m=>[...m[1].matchAll(/<t[dh](?:\s[^>]*)?>/g)].reduce((n,c)=>n+Number(c[0].match(/colspan="(\d+)"/)?.[1]||1),0));assert(rowWidths.every(n=>n===15));
 const missing={...g,key:'missing',firstTime:null,lastTime:null};assert.equal(X.tournamentSort([single,missing,g],'start-asc',r=>r)[0].key,g.key);assert.equal(X.tournamentSort([single,missing,g],'end-desc',r=>r).at(-1).key,'missing');
 const sheet=X.tournamentReportSheets(groups,groups,new Set(groups.map(r=>r.key)),r=>r,'football','2026-12-01')[1].rows;const row=sheet.find(r=>r[3]==='Time League');assert.equal(row.at(-4),'00:00');assert.equal(row.at(-3),'23:10');assert.equal(row.at(-2),2);assert.equal(row.at(-1),4);assert.equal(row.length,sheet[0].length);
 console.log('PASS: tournament kickoff range, Thai midnight, missing time, excluded postponed/cancelled, sorting, aligned footer and export');
}

{
const E=require('../dist/elo-calibration-rc.js'),assert=require('node:assert/strict');
const make=(date,i,w=1)=>({id:'m'+i,date,start:date+'T10:00:00+07:00',aKey:'A',bKey:'B',a:'A',b:'B',status:'completed',provider:'Test',gender:'men',score:w===1?[2,0]:[0,2],winner:w});
const rows=Array.from({length:30},(_,i)=>make('2026-11-'+String(i+1).padStart(2,'0'),i,i%3?1:2));
const doc={sport:'football',matches:rows},q={sport:'football',provider:'Test',gender:'men',discipline:'',from:'2026-11-01',split:'2026-11-21',to:'2026-11-30'};
let v=E.evaluate(doc,q);assert.equal(v.count,30);assert.equal(v.train[0].n,15);assert.equal(v.holdoutN,10);assert(v.selected!==null&&v.holdout!==null);assert.equal(E.options(doc,'football')[0].n,30);
const changed={...doc,matches:rows.map((r,i)=>i>=20?{...r,winner:r.winner===1?2:1,score:[r.score[1],r.score[0]]}:r)};assert.equal(E.evaluate(changed,q).selected,v.selected);assert.deepEqual(E.evaluate(changed,q).train,v.train);
const same={sport:'football',matches:Array.from({length:8},(_,i)=>({...make('2026-11-01',i),start:'2026-11-01T'+String(i+8).padStart(2,'0')+':00:00+07:00'}))};assert.equal(E.evaluate(same,q).train[0].n,0);
assert.equal(E.evaluate({...doc,matches:[...rows,rows[0]]},q).excludedDuplicates,2);
assert.equal(E.eligible({...rows[0],score:rows[0].score.map(String)},q),true);assert.equal(E.eligible({...rows[0],score:['','2']},q),false);assert.equal(E.eligible({...rows[0],sourceConflicts:true},q),false);assert.equal(E.eligible({...rows[0],statusDetail:'Walkover'},q),false);assert.equal(E.eligible({...rows[0],score:[1,1]},q),false);
assert.equal(E.evaluate({...doc,matches:rows.slice(0,3)},q).selected,null);assert.throws(()=>E.evaluate(doc,{...q,split:q.from}));assert.throws(()=>E.evaluate(doc,{...q,sport:'tennis'}));
console.log('PASS sports-only Elo RC: chronological daily batches, verified archive identity, no same-day or holdout leakage, duplicates, result conflicts, minimum sample and scope');
}

const dcRow={...rows[0],doubleChanceQuote:{prices:{'1X':1.3,'12':1.4,'X2':1.6},stage:'unknown',period:'match',checkedAt:'2026-12-03T03:00:00Z',provider:'MoviOdds',bookmaker:'<book>'}};
const dcIndex=S.columns('football').indexOf('Double Chance');
assert(dcIndex>=0 && S.rowCells(dcRow,'football')[dcIndex].includes('1X 1.30 · 12 1.40 · X2 1.60') && S.rowCells(dcRow,'football')[dcIndex].includes('&lt;book&gt;'));
assert(!S.columns('basketball').includes('Double Chance'));
assert.equal(S.rowCells({...dcRow,doubleChanceQuote:{...dcRow.doubleChanceQuote,prices:{'1X':1.3}}},'football')[dcIndex],'—');
{
 const now=Date.parse('2026-12-05T12:00:00Z'), stamp=new Date(now-3600000).toISOString();
 const match={...dcRow,status:'scheduled',start:'2026-12-05T14:00:00Z',doubleChanceQuote:{...dcRow.doubleChanceQuote,stage:'prematch',checkedAt:stamp}};
 const total={...match.doubleChanceQuote,prices:{Over:1.91,Under:1.95},line:2.5};
 const handicap={...match.doubleChanceQuote,prices:{A:1.82,B:2.01},line:-0.75};
 assert(S.footballMarketCell(match,'doubleChance',now).includes('ตรวจพบภายใน 1 ชั่วโมง'));
 assert(S.footballMarketCell(match,'doubleChance',now+1).includes('ราคาเก่า'));
 assert(S.footballMarketCell({...match,status:'completed'},'doubleChance',now).includes('ราคาที่บันทึกไว้'));
 assert.equal(S.footballMarketCell(match,'doubleChance',now-3600001),'—');
 assert.equal(S.footballMarketCell({...match,sourceConflicts:true},'doubleChance',now),'—');
 assert(S.footballMarketCell({...match,goalsTotalQuote:total},'totals',now).includes('เส้น 2.5 · Over 1.91 · Under 1.95'));
 assert(S.footballMarketCell({...match,asianHandicapQuote:handicap},'handicap',now).includes('A (-0.75) 1.82 · B (+0.75) 2.01'));
 assert(!S.columns('volleyball').includes('Asian Handicap'));
 console.log('PASS football totals, signed spread, freshness boundary, future and completed guards');
}
{
 const now=Date.parse('2026-12-10T05:00:00Z'),stamp=new Date(now-3600000).toISOString();
 const q={provider:'MoviOdds',bookmaker:'bet365',checkedAt:stamp,stage:'prematch',period:'match'};
 const m={...dcRow,status:'scheduled',start:'2026-12-10T08:00:00Z',doubleChanceQuote:{...q,prices:{'1X':1.3,'12':1.4,'X2':1.6}},asianHandicapQuote:{...q,line:-.25,prices:{A:1.9,B:1.9}},goalsTotalQuote:{...q,line:2.5,prices:{Over:1.9,Under:1.9}}};
 const field=(rows,name,at=now)=>S.dailyMissingColumns(rows,'football',at).find(f=>f.name===name);
 for(const name of ['Double Chance','Asian Handicap','Over/Under (ประตู)']){
  assert.equal(field([m],name).missing,0);
  assert.equal(field([m],name+' ตรวจภายใน 1 ชม.').missing,0);
  assert.equal(field([m],name+' ตรวจภายใน 1 ชม.',now+1).missing,1);
  assert.equal(field([{...m,status:'live'}],name+' ตรวจภายใน 1 ชม.').missing,1);
  assert.equal(field([{...m,sourceConflicts:true}],name).missing,1);
  assert.equal(field([{...m,status:'cancelled'}],name),undefined);
  assert.equal(field([{...m,status:'completed'}],name+' ตรวจภายใน 1 ชม.'),undefined);
  assert(!S.dailyMissingColumns([m],'basketball',now).some(f=>f.name===name));
 }
 assert.equal(field([{...m,goalsTotalQuote:{...m.goalsTotalQuote,prices:{Over:1.9}}}],'Over/Under (ประตู)').missing,1);
 const p=S.footballColumnPriorities([{name:'วันแข่งขัน',eligible:20,missing:1},{name:'เวลาแข่งขัน',eligible:20,missing:2},{name:'Double Chance',eligible:20,missing:8},{name:'Asian Handicap',eligible:20,missing:2}]);
 assert.deepEqual(Array.from(p,x=>[x.name,x.target,x.shortfall]),[['Double Chance',90,6],['เวลาแข่งขัน',95,1],['วันแข่งขัน',100,1]].sort((a,b)=>b[2]-a[2]||({'Double Chance':8,'เวลาแข่งขัน':2,'วันแข่งขัน':1}[b[0]]-{'Double Chance':8,'เวลาแข่งขัน':2,'วันแข่งขัน':1}[a[0]])));
 assert(!S.columns('football').some(h=>/Odd|Even/.test(h)));
 assert(S.dailyMissingColumnsHtml([m],'football').includes('ลำดับเติมข้อมูลคอลัมน์เดิม'));
 console.log('PASS football existing market coverage, current-stage freshness, target shortfalls and no new daily columns');
}
{
 const now=Date.parse('2026-12-10T05:00:00Z');
 const m={...dcRow,id:'a1',country:'Thailand',competition:'League <X>',gender:'men',discipline:'teams',status:'scheduled',start:'2026-12-10T08:00:00Z',doubleChanceQuote:null};
 const rows=[m,{...m,id:'a2'},{...m,id:'b1',gender:'women'},{...m,id:'c1',country:'Japan'},{...m,id:'d1',discipline:'unknown'},{...m,id:'duplicate'},{...m,id:'duplicate',country:'Elsewhere'},{...m,id:'supplement',supplemental:true}];
 const r=S.footballLeagueColumnCoverage(rows,now);
 assert.equal(r.inputRows,8);assert.equal(r.excluded,3);assert.equal(r.evaluatedRows,5);
 assert.equal(r.leagues.length,4);assert.equal(r.leagues[0].fixtures,2);
 assert.equal(r.leagues.reduce((n,g)=>n+g.fixtures,0),5);
 const full=S.dailyMissingColumns(rows.slice(0,5),'football',now);
 assert.equal(r.leagues.reduce((n,g)=>n+g.eligible,0),full.reduce((n,f)=>n+f.eligible,0));
 assert.equal(r.leagues.reduce((n,g)=>n+g.missing,0),full.reduce((n,f)=>n+f.missing,0));
 for(const g of r.leagues){
  assert.equal(g.available+g.missing,g.eligible);
  assert.equal(g.shortfall,g.priority.reduce((n,f)=>n+f.shortfall,0));
  assert(g.priority.some(f=>f.name==='Double Chance'));
 }
 const h=S.footballLeagueColumnCoverageHtml(rows,now);
 assert(h.includes('League &lt;X&gt;')&&!h.includes('League <X>'));
 assert(h.includes('ขาดถึงเป้าหมาย')&&h.includes('ไม่ระบุ'));
 assert.equal(S.footballLeagueColumnCoverageHtml([]),'');
 assert(!S.columns('football').some(h=>/Odd|Even/.test(h)));
 console.log('PASS football league coverage identity scope, reconciliation, priorities and escaped rendering');
}
{
 const now=Date.parse('2026-12-10T05:00:00Z');
 const m={...dcRow,id:'class-1',competition:'Subsoccer',gender:'',status:'scheduled',start:'2026-12-10T08:00:00Z'};
 const cases=[['Subsoccer','small_sided'],['Short Football 4x4','small_sided'],['Beach Soccer Cup','beach'],['Futsal League','futsal'],['11x11 Football','eleven_a_side'],['Esoccer Battle','simulated'],['Virtual Football 4x4','conflicting'],['Bundesliga','unknown'],['MLS+','unknown']];
 for(const [competition,format] of cases)assert.equal(S.footballCompetitionClass({...m,competition}).format,format);
 const c=S.footballCompetitionClass({...m,competition:'U19 Cup',gender:'women'});
 assert.equal(c.age,'youth');assert.equal(c.event,'cup');assert.equal(c.gender,'women');
 assert.equal(S.footballCompetitionClass({...m,competition:'Reserve League'}).age,'reserve');
 assert.equal(S.footballCompetitionClass({...m,competition:'Club Friendly'}).event,'friendly');
 assert.equal(S.footballCompetitionClass({...m,competition:'Women League'}).gender,'unknown');
 assert.equal(S.footballCompetitionClass({...m,sourceConflicts:true}).format,'unknown');
 const rows=[m,{...m,id:'class-2',competition:'Esoccer Battle'},{...m,id:'class-3',competition:'Bundesliga'},{...m,id:'class-dup'},{...m,id:'class-dup'},{...m,id:'class-sup',supplemental:true}];
 const report=S.footballCompetitionCoverage(rows,now);
 assert.equal(report.evaluatedRows,3);assert.equal(report.excluded,3);
 assert.equal(report.categories.length,3);
 const all=S.dailyMissingColumns(rows.slice(0,3),'football',now);
 assert.equal(report.categories.reduce((n,c)=>n+c.eligible,0),all.reduce((n,f)=>n+f.eligible,0));
 assert.equal(report.categories.reduce((n,c)=>n+c.missing,0),all.reduce((n,f)=>n+f.missing,0));
 assert(S.footballCompetitionCoverageHtml(rows,now).includes('ฟุตบอลสนามเล็ก'));
 assert(!S.columns('football').some(h=>/Odd|Even/.test(h)));
 console.log('PASS football audit-only format, age, event and recorded-gender groups; explicit markers only');
}
assert(S.simulatedFootball({competition:'Esoccer Battle - 8 mins play'}));
assert(!S.simulatedFootball({competition:'FIFA Intercontinental Cup'}));
const fbCoverage=S.footballCoverageHtml({coverageDate:'2026-12-05',generatedAt:'08:00Z',footballMapping:{eligible:4,states:{matched:1,supplemental:2,unmatched:1},catalogued:5,excludedSimulated:1,sourceCheckedAt:'<time>'},coverage:{football:{matches:10,marketCoverage:{doubleChance:{recordedFullMatchCount:4,freshFullMatchCount:2}}}}});
assert(fbCoverage.includes('1 / 4 (25.0%)')&&fbCoverage.includes('4 / 10 (40.0%)')&&fbCoverage.includes('2 / 10 (20.0%)')&&fbCoverage.includes('&lt;time&gt;'));

const apiQuote={...dcRow.doubleChanceQuote,provider:'API-Football',stage:'prematch',line:-0.5,prices:{A:1.8,B:2.1}};
const apiMarket=S.footballMarketCell({...dcRow,asianHandicapQuote:apiQuote},'handicap');
assert(apiMarket.includes('API-Football') && apiMarket.includes('A (-0.5) 1.80') && apiMarket.includes('B (+0.5) 2.10'));
const footballMarkets=S.footballCoverageHtml({footballMapping:{lineMarketAudit:{date:'2026-12-05',groups:{'<probe>':{offered:5,accepted:3,stale_market:2}}}},coverage:{football:{matches:10,explicitAsianHandicap:{recordedFullMatchCount:1,freshFullMatchCount:0},marketCoverage:{handicap:{recordedFullMatchCount:4,freshFullMatchCount:3}}}}});
assert(footballMarkets.includes('<th>Asian Handicap</th><td>1 / 10 (10.0%)')&&footballMarkets.includes('<th>Handicap ทุกประเภท</th><td>4 / 10 (40.0%)'));
assert(footballMarkets.includes('&lt;probe&gt;')&&footballMarkets.includes('ราคาเก่า 2'));
assert(fbCoverage.includes('<th>Asian Handicap</th><td>—</td>'));
console.log('PASS separate named Asian, generic handicap and source rejection counts in football coverage');

{
 const shape='match_or_absent|prematch|label=home_name_signed_negative|side=home_marker|n2=unsigned_number|line=split_line|handicap=signed_negative';
 const mapping={eligible:1578,states:{matched:160,supplemental:1007,review_only:41,unmatched:370},lineMarketAudit:{date:'2026-12-05',rejectedSelectionShapes:{'asian handicap':{counts:{[shape]:5,'<PRIVATE>':2},otherCount:3},'private source':{counts:{[shape]:9}}}}};
 const report={targetPctEachMarket:80,footballMapping:mapping,coverage:{football:{matches:308,marketCoverage:{'1x2':{recordedFullMatchCount:112,freshFullMatchCount:61},totals:{recordedFullMatchCount:308,freshFullMatchCount:309}},explicitAsianHandicap:{recordedFullMatchCount:35,freshFullMatchCount:35}}}};
 const view=S.footballCoverageHtml(report);
 assert(view.includes('1167 / 1578 (74.0%)'));
 assert(view.includes('ฐานหลัก 247 คู่'));
 assert(view.includes('<th>1X2</th><td>135</td><td>186</td>'));
 assert(view.includes('<th>Asian Handicap</th><td>212</td><td>212</td>'));
 assert(view.includes('<th>Over/Under</th><td>0</td><td>—</td>'));
 assert(view.includes(shape)&&view.includes('รูปแบบอื่นที่ตัวเก็บข้อมูลรวมไว้</td><td>3'));
 assert(!view.includes('PRIVATE')&&!view.includes('private source'));
 assert(!S.footballCoverageHtml({...report,footballMapping:{...mapping,states:{...mapping.states,matched:161}}}).includes('รายการต้นทางที่ระบุตัวตนได้'));
 assert(!S.footballCoverageHtml({...report,targetPctEachMarket:101}).includes('ช่องว่างถึงเป้าหมาย'));
 assert(!S.footballCoverageHtml({footballMapping:{lineMarketAudit:{groups:{}}}}).includes('วิเคราะห์รูปแบบราคาที่ปฏิเสธ'));
 console.log('PASS football mapping denominator, market target gaps, invalid counters and category-only diagnostics');
}

const mo={id:'mo-football-test',supplemental:true,provider:'MoviOdds',sourceMatchId:'10',start:'2026-12-05T12:00Z',a:'Alpha',b:'Beta',competition:'England Championship'};
const moDoc={supplementalStandings:{[mo.id]:{sourceMatchId:'10',start:mo.start,names:['Alpha','Beta'],competition:mo.competition,standings:[{rank:3},{rank:6}],previous:[{rank:4},null]}}};
assert(S.footballOverlayStandings(mo,moDoc).standings[1].rank===6);
for(const changed of [{start:'other'},{sourceMatchId:'11'},{a:'Beta'},{provider:'ESPN'},{sourceConflicts:true}])assert.strictEqual(S.footballOverlayStandings({...mo,...changed},moDoc),null);
const sourceStandings={providerStandings:{[mo.id]:{binding:[mo.provider,mo.sourceMatchId,null,null,mo.a,mo.b,mo.start,mo.competition],standings:[{rank:6,wins:0,draws:2,losses:1},{rank:4,wins:1,draws:0,losses:2}]}}};
assert.strictEqual(S.footballProviderStandings(mo,sourceStandings).standings[0].wins,0);
assert.strictEqual(S.footballProviderStandings({...mo,b:'Wrong'},sourceStandings).standings,undefined);


{
 const horizon={timezone:'Asia/Bangkok',referenceDate:'2026-12-05',overlayWindow:{total:1356,states:{matched:129,supplemental:1023,review_only:24,unmatched:180}},byHorizon:{
  today:{total:694,states:{matched:77,supplemental:537,review_only:24,unmatched:56}},
  next_1_to_3_days:{total:662,states:{matched:52,supplemental:486,unmatched:124}},
  next_4_to_7_days:{total:127,states:{matched:29,unmatched:98}},
  next_8_plus_days:{total:79,states:{matched:20,unmatched:59}},
  invalid_kickoff:{total:1,states:{matched:2}}
 }};
 const html=S.footballCoverageHtml({footballMapping:{dateCoverage:horizon}});
 assert(html.includes('614 / 694 (88.5%)'));
 assert(html.includes('538 / 662 (81.3%)'));
 assert(html.includes('1152 / 1356 (85.0%)'));
 assert(html.includes('29 / 127 (22.8%)'));
 assert(html.includes('20 / 79 (25.3%)'));
 assert(!html.includes('เวลาไม่ถูกต้อง'));
 assert(!S.footballCoverageHtml({footballMapping:{dateCoverage:{...horizon,timezone:'UTC'}}}).includes('ความครอบคลุมตามช่วงวันแข่งขัน'));
 console.log('PASS football horizon dashboard uses explicit Bangkok dates and valid state totals');
}


{
 const report={footballMapping:{leagueGapsByHorizon:{today:{leagueCount:3,rows:[
  {league:'No gap',total:5,matched:4,supplemental:0,reviewOnly:0,unmatched:1,gapTo80:0},
  {league:'<league>',total:5,matched:1,supplemental:1,reviewOnly:1,unmatched:2,gapTo80:2},
  {league:'Invalid',total:2,matched:2,supplemental:1,reviewOnly:0,unmatched:0,gapTo80:0}
 ]}}}};
 const html=S.footballCoverageHtml(report);
 assert(html.includes('&lt;league&gt;')&&html.includes('2 / 5 (40.0%)')&&html.includes('2 / 3 ลีกต้นทาง'));
 assert(html.indexOf('&lt;league&gt;')<html.indexOf('No gap'));
 assert(!html.includes('Invalid'));
 assert(!S.footballCoverageHtml({footballMapping:{leagueGapsByHorizon:{today:{leagueCount:0,rows:report.footballMapping.leagueGapsByHorizon.today.rows}}}}).includes('ลีกที่ควรเร่งกู้ข้อมูล'));
 const canonicalRows=[{league:'Supplemental only',total:5,matched:0,supplemental:5,reviewOnly:0,unmatched:0,gapTo80:4},{league:'Wrong canonical gap',total:5,matched:0,supplemental:5,reviewOnly:0,unmatched:0,gapTo80:0}];
 const canonHtml=S.footballCoverageHtml({footballMapping:{canonicalLeagueGapsByHorizon:{today:{leagueCount:2,rows:canonicalRows}}}});
 assert(canonHtml.includes('ลีกที่ควรเร่งจับคู่ฐานหลัก')&&canonHtml.includes('Supplemental only')&&canonHtml.includes('0 / 5 (0.0%)')&&!canonHtml.includes('Wrong canonical gap'));
 console.log('PASS football league gap UI ranking, distinct canonical target and validation');
}


{
 const html=S.footballCoverageHtml({footballSourceFreshness:{state:'older_than_hour',ageMinutes:61},quotaSlotStatus:{reason:'hour_already_reserved',utcHour:'2026-12-05T03',remainingDaily:100,remainingMonthly:3680,nextHourUtc:'2026-12-05T04:00:00Z'}});
 assert(html.includes('61 นาที')&&html.includes('จองโควตาชั่วโมงนี้แล้ว')&&html.includes('3680'));
 assert(S.footballCoverageHtml({footballSourceFreshness:{state:'unknown',ageMinutes:null}}).includes('ไม่ทราบอายุข้อมูลต้นทาง'));
 assert(!S.footballCoverageHtml({quotaSlotStatus:{reason:'__proto__'}}).includes('โควตา MoviOdds'));
 console.log('PASS football quota and observation freshness UI');
}


{
 const replay={mode:'retained_identity_replay_only',sourceRows:5,primaryDateFiles:1,counts:{candidateCanonical:3,notBound:2,previouslyUnresolvedCandidate:1},duplicateClasses:{cross_provider_candidates:1},previouslyUnresolvedByLeague:{'<UEFA>':1}};
 const html=S.footballCoverageHtml({footballRetainedReplay:replay});
 assert(html.includes('3 / 5 (60.0%)')&&html.includes('&lt;UEFA&gt;')&&html.includes('หลายผู้ให้บริการ 1'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...replay,sourceRows:4}}).includes('ตรวจจับคู่ซ้ำจากข้อมูลที่เก็บไว้'));
 console.log('PASS football retained replay dashboard and denominator guard');
}


{
 const replay={mode:'retained_identity_replay_only',sourceRows:5,primaryDateFiles:1,counts:{candidateCanonical:2,notBound:3},contextRetainedRows:2,contextFieldCounts:{country:1,gender:1},canonicalTransitions:{sameCanonicalId:1,changedCanonicalId:1,previousCanonicalNotBound:1},unboundReasons:{context_conflict:2,participant_or_competition_unresolved:1}};
 const html=S.footballCoverageHtml({footballRetainedReplay:replay});
 assert(html.includes('ID เปลี่ยน ต้องตรวจสอบ 1')&&html.includes('ไม่พบคู่เดิม 1')&&html.includes('บริบทขัดแย้ง 2'));
 assert(html.includes('รายการที่เก็บบริบทหรือสถานะยืนยันจริง')&&html.includes('ไม่มีบริบท 3 รายการ'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...replay,contextRetainedRows:6}}).includes('รายการที่เก็บบริบท'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...replay,contextFieldCounts:{country:3}}}).includes('รายการที่เก็บบริบท'));
 assert(S.footballCoverageHtml({footballRetainedReplay:{...replay,contextRetainedRows:0,contextFieldCounts:{}}}).includes('ไม่มีบริบท 5 รายการ'));
 console.log('PASS football replay identity transitions and context audit UI');
}


{
 const replay={mode:'retained_identity_replay_only',sourceRows:5,primaryDateFiles:1,counts:{candidateCanonical:1,notBound:4,previouslyUnresolvedCandidate:1},duplicateReviewPriorities:{exact_cross_provider_review:1,kickoff_disagreement:1},duplicateProviderGroups:{'espn + scores24':2},previouslyUnresolvedByHorizon:{next_4_to_7_days:1},duplicateByLeague:{'<test>':2}};
 const html=S.footballCoverageHtml({footballRetainedReplay:replay});
 assert(html.includes('เวลาเดียวกัน หลายแหล่ง รอตรวจ 1')&&html.includes('espn + scores24 2')&&html.includes('&lt;test&gt;: 2')&&html.includes('ล่วงหน้า 4–7 วัน 1'));
 const priorEntries=[{sourceMatchId:'204331310',league:'Netherlands Eredivisie',home:'Willem II',away:'Feyenoord',kickoffUtc:'2026-12-05T15:30:00Z',previousMatchId:'betapilive-football-old',candidateMatchId:null,reason:'ambiguous_scoped_identity',reviewCandidates:[{matchId:'espn-football-new',provider:'ESPN',kickoffDifferenceSeconds:0}]},{sourceMatchId:'2',league:'Test',home:'<script>',away:'B',kickoffUtc:'2026-12-05T15:30:00Z',previousMatchId:'old',candidateMatchId:'new',reason:'changedCanonicalId'}];
 const priorReplay={...replay,counts:{candidateCanonical:2,notBound:3,previouslyUnresolvedCandidate:1},canonicalTransitions:{changedCanonicalId:1,previousCanonicalNotBound:1},priorCanonicalReview:{total:2,entries:priorEntries,truncated:false}};
 const priorHtml=S.footballCoverageHtml({footballRetainedReplay:priorReplay});
 assert(priorHtml.includes('ตรวจสอบ Match ID เดิมที่ต้องทบทวน')&&priorHtml.includes('Willem II')&&priorHtml.includes('espn-football-new')&&priorHtml.includes('&lt;script&gt;')&&!priorHtml.includes('<script>'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...priorReplay,priorCanonicalReview:{...priorReplay.priorCanonicalReview,total:3}}}).includes('ตรวจสอบ Match ID เดิมที่ต้องทบทวน'));
 const dated={...replay,duplicateReviewPriorities:{pending_kickoff:1,kickoff_disagreement:1},duplicateReviewByDate:[{date:'2026-12-06',total:1,priorities:{pending_kickoff:1}},{date:'2026-12-05',total:1,priorities:{kickoff_disagreement:1}}]};
 const dateHtml=S.footballCoverageHtml({footballRetainedReplay:dated});
 assert(dateHtml.includes('ตรวจรายการซ้ำตามวันแข่งขัน')&&dateHtml.includes('เวลาแข่งขันยังไม่ยืนยัน 1')&&dateHtml.indexOf('2026-12-05')<dateHtml.indexOf('2026-12-06'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...dated,duplicateReviewByDate:[dated.duplicateReviewByDate[0]]}}).includes('ตรวจรายการซ้ำตามวันแข่งขัน'));
 console.log('PASS football replay review priorities and recovery horizons UI');
}


{
 const api={mode:'private_probe',status:'ok',reservedToday:1,internalDailyCap:90,remainingInternalDaily:89,probePages:68,probePageResults:10,providerRemainingAtProbe:99};
 const html=S.footballCoverageHtml({footballApiReadiness:api});
 assert(html.includes('68 หน้า')&&html.includes('เหลือ 89')&&html.includes('ไม่เผยแพร่ราคา'));
 assert(!S.footballCoverageHtml({footballApiReadiness:{...api,mode:'approved_supplement'}}).includes('68 หน้า'));
 assert(!S.footballCoverageHtml({footballApiReadiness:{...api,status:'__proto__'}}).includes('<h4>API-Football</h4>'));
 console.log('PASS football API readiness UI and private probe scope');
}


{
 const gaps={missing:238,recoverableMissing:164,unconfirmedStatusMissing:17,terminalMissing:57,gapTo80:177,gapAfterAllActiveRecovery:13};
 const report={coverage:{football:{matches:308}},recoveryPlanning:{status:'ok',sports:{football:{marketGaps:{explicitAsianHandicap:gaps}}}}};
 const html=S.footballCoverageHtml(report);
 assert(html.includes('<th>Asian Handicap</th><td>238</td><td>164</td><td>17</td><td>57</td><td>177</td><td>13</td>'));
 assert(!S.footballCoverageHtml({...report,recoveryPlanning:{...report.recoveryPlanning,status:'failed'}}).includes('แผนกู้ข้อมูลราคาที่ขาดตามสถานะแมตช์'));
 assert(!S.footballCoverageHtml({coverage:report.coverage,recoveryPlanning:{status:'ok',sports:{football:{marketGaps:{explicitAsianHandicap:{...gaps,missing:239}}}}}}).includes('แผนกู้ข้อมูลราคาที่ขาดตามสถานะแมตช์'));
 console.log('PASS football recovery market gap UI and count validation');
}


{
 const history={networkRequests:0,historicalBoardFiles:2,visited:2,deferred:0,archiveMissing:1,invalidBoard:0,invalidArchive:0,cacheHit:0,replayed:1,eligibleRows:1,projectedFieldPresence:{handicap:1},changes:{handicap:1}};
 const html=S.footballCoverageHtml({footballHistoricalRecovery:history});
 assert(html.includes('ตรวจไฟล์ 2 / 2')&&html.includes('ไม่มีคลังราคา 1')&&html.includes('ความคืบหน้ากู้ราคาย้อนหลัง'));
 assert(!S.footballCoverageHtml({footballHistoricalRecovery:{...history,visited:3}}).includes('ความคืบหน้ากู้ราคาย้อนหลัง'));
 console.log('PASS football historical recovery progress UI and count guards');
}


{
 const history={networkRequests:0,boardRowsWithoutArchive:110,archiveGapDates:[{date:'2026-11-13',state:'archiveMissing',boardRows:110},{date:'<script>',state:'archiveMissing',boardRows:2}]};
 const html=S.footballCoverageHtml({footballHistoricalRecovery:history});
 assert(html.includes('2026-11-13')&&html.includes('พบ 110 แถว')&&!html.includes('<script>'));
 console.log('PASS football missing historical archive dates and date validation');
}


{
 const report={lastAttempt:{attemptedAt:'2026-12-05T05:02:38Z',sports:{football:{status:'failed',detail:'decoded_limit',decodedCapBytes:320000000}}}};
 const html=S.footballCoverageHtml(report);
 assert(html.includes('ขนาดข้อมูลหลังคลายบีบอัดเกินขีดจำกัด')&&html.includes('320 MB')&&html.includes('ข้อมูลที่บันทึกสำเร็จก่อนหน้า'));
 assert(!S.footballCoverageHtml({lastAttempt:{sports:{football:{status:'ok'}}}}).includes('รอบเก็บล่าสุดไม่สำเร็จ'));
 console.log('PASS football collector failure and retained coverage distinction');
}


{
 const scenario={mode:'conditional_identity_only',sourceRows:1627,baselineCombined:1285,stableCanonical:232,retainedSupplemental:1053,newCandidates:29,priorCanonicalNeedsReview:0,scenarioCombined:1314,targetCount:1302,gapTo80:0};
 const replay={mode:'retained_identity_replay_only',sourceRows:1627,primaryDateFiles:17,counts:{candidateCanonical:261,notBound:1366,previouslyUnresolvedCandidate:29},combinedIdentityScenario:scenario,unresolvedDateInventory:[{date:'2026-12-16',unresolved:1,sameDateBoardMissing:1}]};
 const html=S.footballCoverageHtml({footballRetainedReplay:replay});
 assert(html.includes('กรณีจำลองบนชุดข้อมูลต้นทางเดิม')&&html.includes('ไม่ใช่ผลเผยแพร่จริง')&&html.includes('2026-12-16'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...replay,combinedIdentityScenario:{...scenario,scenarioCombined:1320}}}).includes('กรณีจำลองบนชุดข้อมูลต้นทางเดิม'));
 assert(!S.footballCoverageHtml({footballRetainedReplay:{...replay,unresolvedDateInventory:[{date:'2026-12-16',unresolved:1,sameDateBoardMissing:2}]}}).includes('วันที่ยังต้องตรวจการจับคู่'));
 const breakdown={...replay,unresolvedReasonsByDate:[{date:'2026-12-16',total:1,reasons:{participant_or_competition_unresolved:1}}]};
 assert(S.footballCoverageHtml({footballRetainedReplay:breakdown}).includes('สาเหตุที่ต้องกู้ข้อมูล แยกตามวันแข่งขัน'));
 for(const row of [{date:'2026-12-16',total:1,reasons:{unknown:1}},{date:'2026-12-16',total:1,reasons:{participant_or_competition_unresolved:2}},{date:'2026-12-17',total:1,reasons:{participant_or_competition_unresolved:1}}])assert(!S.footballCoverageHtml({footballRetainedReplay:{...breakdown,unresolvedReasonsByDate:[row]}}).includes('สาเหตุที่ต้องกู้ข้อมูล แยกตามวันแข่งขัน'));
 console.log('PASS football conditional target scenario, date inventory and unresolved reason guards');
}

{
 const day='2026-12-07',group={country:'IT',competition:'<script>Serie A2',gender:'men',matches:3,completeFreshMatches:1,shortfallTo90:2,active:{matches:2,completeFreshMatches:1,shortfallTo90:1}};
 const report={date:day,generatedAt:'2026-12-07T05:50:00Z',sports:{volleyball:{archiveGapAudit:{status:'measured',matches:3,reasonCounts:{completeFresh:1},byCompetition:[group]}}}};
 const html=S.volleyballLeagueCoverageHtml(report,day);
 assert(html.includes('33.33%')&&html.includes('50.00%')&&html.includes('&lt;script&gt;Serie A2')&&!html.includes('<script>'));
 assert(html.includes('ไม่ใช่ราคาสด'));
 assert(!S.volleyballLeagueCoverageHtml(report,'2026-12-08').includes('33.33%'));
 assert(S.volleyballLeagueCoverageHtml(null,day).includes('ยังไม่มีรายงาน'));
 for(const patch of [{matches:2},{completeFreshMatches:4},{shortfallTo90:0},{active:{matches:4,completeFreshMatches:1,shortfallTo90:3}}]){
  const invalid={...report,sports:{volleyball:{archiveGapAudit:{...report.sports.volleyball.archiveGapAudit,byCompetition:[{...group,...patch}]}}}};
  assert(S.volleyballLeagueCoverageHtml(invalid,day).includes('ยังตรวจสอบความสอดคล้องไม่ได้'));
 }
 console.log('PASS volleyball league coverage UI date, totals, escaping and active scope');
}

{
 const base={...rows[0],status:'scheduled',start:'2026-12-08T14:00:00Z',standings:[{wins:6,losses:4,played:10,source:'https://example.com/table'},null],form:{records:[[20,0,1],[0,0,5]]},prices:[1.5,2.5],
             priceInfo:{checkedAt:'2026-12-08T13:00:00Z',source:'https://example.com/odds',stage:'prematch',market:'match_winner',sameBookmaker:true,sides:[{price:1.5,bookmaker:'Book'},{price:2.5,bookmaker:'Book'}]}};
 const headers=S.columns('basketball'),cells=S.rowCells(base,'basketball'),cell=h=>cells[headers.indexOf(h)];
 assert(cell('Win % ทีมA').includes('60.00%')&&cell('Win % ทีมA').includes('ตารางฤดูกาล'));
 assert(cell('Win % ทีมB').includes('0.00%')&&cell('Win % ทีมB').includes('คลังก่อนวันแข่ง'));
 assert(!headers.includes('เสมอ ทีมA'));
 const withDraw={...base,priceInfo:{...base.priceInfo,draw:3.75}};
 assert(!headers.some(h=>/เสมอ|ราคา X/.test(h)));
 assert.deepEqual(S.columns('basketball',true),headers);
 const explicit=S.rowCells(withDraw,'basketball',true);
 assert.equal(explicit.length,headers.length);
 assert(explicit[headers.indexOf('ราคา B')].includes('2.50'));
 const mixed=S.table([withDraw,base],'basketball');
 assert(!mixed.includes('3.75'));
 assert.equal((mixed.match(/<td /g)||[]).length,2*headers.length);
 assert(S.table([withDraw],'football').includes('3.75'));
 for(const standing of [{wins:6},{wins:6,losses:4,played:11},{wins:6,draws:1,losses:4},{wins:0,losses:0},{wins:true,losses:4}]){
  const invalid={...base,standings:[standing,null]};
  assert(S.rowCells(invalid,'basketball')[headers.indexOf('Win % ทีมA')].includes('ยังไม่มีอัตราชนะ'));
  assert(S.dailyMissingColumns([invalid],'basketball').find(f=>f.name==='Win % A').missing===1);
 }
 const now=Date.parse('2026-12-08T13:30:00Z'),field=(m,name)=>S.dailyMissingColumns([m],'basketball',now).find(f=>f.name===name);
 assert(field(base,'Win % A').missing===0&&field(base,'Win % B').missing===0);
 assert(field(base,'ราคา A ตรวจภายใน 1 ชม.').missing===0);
 assert(field({...base,priceInfo:{...base.priceInfo,checkedAt:'2026-12-08T12:00:00Z'}},'ราคา A ตรวจภายใน 1 ชม.').missing===1);
 assert(field({...base,priceInfo:{...base.priceInfo,phase:'close'}},'ราคา B ตรวจภายใน 1 ชม.').missing===1);
 assert(field({...base,priceInfo:{...base.priceInfo,checkedAt:'2026-12-08T14:00:00Z'}},'ราคา B ตรวจภายใน 1 ชม.').missing===1);
 assert(!field({...base,status:'completed'},'ราคา A ตรวจภายใน 1 ชม.'));
 assert(!S.dailyMissingColumns([base],'basketball').some(f=>f.name==='เสมอ A'));
 assert(S.dailyMissingColumns([base],'football').some(f=>f.name==='เสมอ A'));
 console.log('PASS basketball Win % display and column coverage use coherent season or archive W/L, and recent recorded prices are separate from historical prices');
}
{
 const now=Date.parse('2026-12-26T07:30:00Z'),at='2026-12-26T07:20:00Z',source='https://moviodds.com/odds?sport=basketball';
 const q={market:'match_winner',checkedAt:at,stage:'prematch',phase:'source_display',period:'match',sameBookmaker:true,
          provider:'MoviOdds',source,sourceMatchId:'12',observationBasis:'market_polled_at',identityVerified:true,
          sides:[{bookmaker:'bet365',price:1.8},{bookmaker:'bet365',price:2.1}]};
 const base={...rows[0],aId:'11',bId:'22',date:'2026-12-26',start:'2026-12-26T08:00:00Z',checkedAt:at,prices:[1.8,2.1],priceInfo:q};
 const playing={...base,status:'live',start:'2026-12-26T07:00:00Z'};
 const live={...playing,priceInfo:{...q,stage:'inplay',phase:'live',period:'match-inplay'}};
 const cell=m=>S.priceCell(m,0,'basketball',now);
 const recent=m=>S.dailyMissingColumns([m],'basketball',now).filter(f=>f.name.includes('ตรวจภายใน 1 ชม.')).map(f=>f.missing).join(',');
 const missing={...base,prices:[null,null],priceInfo:null};
 const stale={...base,priceInfo:{...q,checkedAt:'2026-12-26T06:29:59Z',retainedPrematch:true}};
 assert.equal(S.columns('basketball').length,21);
 assert.equal(recent(base),'0,0');assert.equal(recent(live),'0,0');
 for(const word of ['1.80','ราคาก่อนแข่ง','bet365','14:20','เวลาไทย','ตรวจใน 1 ชม.'])assert(cell(base).includes(word),word);
 assert(cell(live).includes('ราคาระหว่างแข่ง'));assert(cell(stale).includes('เกิน 1 ชม.'));
 assert(cell({...base,status:'completed',priceInfo:{...q,phase:'close'}}).includes('ราคาปิดตามต้นทาง'));
 assert(!cell({...base,status:'completed'}).includes('ราคาปิด'));
 assert(cell({...missing,status:'completed'}).includes('ไม่พบราคาปิด'));
 assert(cell({...missing,kickoffConfirmed:false}).includes('ยังไม่ยืนยันเวลาเริ่ม'));
 assert(cell(missing).includes('ยังไม่มีราคายืนยันครบ A/B'));
 assert(cell({...playing,priceInfo:{...q,checkedAt:'2026-12-26T06:59:00Z'}}).includes('ราคาบันทึกเดิม'));
 for(const row of [playing,stale,{...base,kickoffConfirmed:false},{...base,start:playing.start},
    {...live,checkedAt:'2026-12-26T05:00:00Z'},{...live,start:'2026-12-26T02:00:00Z'},
    {...base,priceInfo:{...q,stage:null}},{...base,priceInfo:{...q,phase:'live'}},
    {...base,priceInfo:{...q,identityVerified:false}},{...base,priceInfo:{...q,observationBasis:'last_price_change'}},
    {...base,priceInfo:{...q,sides:[q.sides[0],{price:2.1,bookmaker:'Other'}]}},
    {...base,priceInfo:{...q,rowBinding:{id:'another'}}},{...base,prices:[1.8,null]}]){
  assert.equal(recent(row),'1,1');assert(!cell(row).includes('ตรวจใน 1 ชม.'));
 }
 const overlay={...base,provider:'MoviOdds',supplemental:true,sourceMatchId:'12',source,priceInfo:{...q,stage:null}};
 assert.equal(recent(overlay),'0,0');assert.equal(recent({...overlay,sourceMatchId:'13'}),'1,1');
 assert(!cell({...base,priceInfo:{...q,checkedAt:'invalid',source:'javascript:alert(1)'}}).match(/Invalid Date|javascript:/));
 const summary=S.coverage([base,stale,missing,live,{...missing,status:'cancelled'}],{sport:'basketball'},now);
 for(const word of ['ราคา A/B ครบชุด 3 / 4','ตรวจใน 1 ชม. 2 คู่','ราคาบันทึกเดิม 1 คู่','ยังไม่ครบชุด 1 คู่','14:20'])assert(summary.includes(word),word);
 console.log('PASS basketball pregame, in-play and closing observations, missing reasons, Bangkok times and coverage');
}
{
 const slug='womens-college-basketball',feed='basketball/'+slug,tableKey='ESPN|'+feed+'|2027';
 const game=n=>'https://www.espn.com/'+slug+'/game/_/gameId/'+n+'/away-home';
 const final={id:'espn-basketball-44',checkedAt:'2026-12-07T01:30:00Z',start:'2026-12-06T23:00:00Z',
              teamIds:['33','11'],teams:['Gamma','Alpha'],winner:2,score:[60,71],source:game(44)};
 const proof={basis:'native_espn_same_season_prior_finals',tableKey,observations:[[final.id,final.checkedAt]],finals:[final]};
 const start='2026-12-09T13:00:00Z',ids=['11','22'];
 const m={...rows[0],id:'espn-basketball-55',start,source:game(55),aId:ids[0],bId:ids[1],standings:[null,null],
          sourceContexts:[{provider:'ESPN',leagueSlug:slug,feed,tableKey,seasonYear:2027,teamIds:ids,source:game(55)}],
          form:{ids,start,records:[[1,0,0],[0,0,1]],hourlyFormEvidence:{a:proof}}};
 const view=patch=>S.rowCells({...m,form:{...m.form,hourlyFormEvidence:{a:{...proof,finals:[{...final,...patch}]}}}},'basketball');
 const idx=h=>S.columns('basketball').indexOf(h);
 for(const name of ['ชนะ ทีมA','แพ้ ทีมA','Win % ทีมA'])assert(view({})[idx(name)].includes(game(44)));
 assert(!view({})[idx('ชนะ ทีมB')].includes(game(44)));
 for(const change of [{source:game(444)},{source:game(44).replace('www.espn.com','www.espn.com.invalid')},
    {source:game(44).replace('womens-','mens-')},{winner:1},{teamIds:['33','22']},{teams:['Gamma','Other']},
    {checkedAt:'2026-12-10T00:01:00Z'},{id:m.id}]){
  const cell=view(change)[idx('ชนะ ทีมA')];
  assert(!cell.includes('ผลนัดล่าสุด · ESPN'));assert(cell.includes('#history-section'));
 }
 console.log('PASS college basketball W/L links use the bound native ESPN game with local archive fallback');
}


{
 const m={id:'mo-basketball-123-0123456789abcdef',sourceMatchId:'123',provider:'MoviOdds',source:'https://moviodds.com/odds?sport=basketball',supplemental:true,date:'2026-12-08',start:'2026-12-08T10:00:00Z',checkedAt:'2026-12-08T08:00:00Z',a:'Alpha',b:'Beta',competition:'Spain LF Challenge Women',country:'',gender:'',discipline:'',status:'unconfirmed',sourceSignature:{home:'Alpha',away:'Beta',league:'Spain LF Challenge Women',kickoffUtc:'2026-12-08T10:00:00Z'}};
 const now=Date.parse('2026-12-08T09:00:00Z'),project=x=>S.basketballSupplementalMetadata(x,m.date,now);
 const p=project(m);
 assert.equal(p.country,'Spain');assert.equal(p.gender,'women');assert.equal(p.discipline,'teams');assert.equal(p.status,'unconfirmed');
 assert.equal(p.fieldEvidence.country.category,m.competition);assert.equal(p.fieldEvidence.gender.checkedAt,m.checkedAt);assert.equal(m.country,'');
 for(const bad of [{...m,a:'Other'},{...m,sourceMatchId:'999'},{...m,country:'Portugal'},{...m,gender:'men'},{...m,checkedAt:'2026-12-08T10:00:00Z'},{...m,source:'https://unknown.test/'},{...m,sourceConflicts:[{}]}])assert.strictEqual(project(bad),bad);
 const virtual={...m,competition:'Ebasketball Battle - 4x5mins',sourceSignature:{...m.sourceSignature,league:'Ebasketball Battle - 4x5mins'}};
 const v=project(virtual);assert.equal(v.discipline,'ebasketball');assert.equal(v.country,'');assert.equal(v.gender,'');
 const unknown={...m,competition:'Spain unreviewed unknown tournament',sourceSignature:{...m.sourceSignature,league:'Spain unreviewed unknown tournament'}};
 assert.equal(project(unknown).country,'');assert.equal(project(unknown).gender,'');
 console.log('PASS exact source-label basketball metadata and virtual category, no fabricated status or participant change');
 // Retained-data replay: measure the actual daily overlay, without writing it.
 const zlib=require('node:zlib');
 const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const path='dist/moviodds-daily/basketball/'+day+'.json.gz';
 if(fs.existsSync(path)){
  const doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(path)));
  const rows=doc.matches.filter(x=>x.supplemental===true&&x.provider==='MoviOdds'&&x.date===day);
  const count=arr=>({country:arr.filter(x=>!!x.country).length,gender:arr.filter(x=>!!x.gender).length,category:arr.filter(x=>!!x.gender||!!x.discipline).length,virtual:arr.filter(x=>x.discipline==='ebasketball').length});
  const after=rows.map(x=>S.basketballSupplementalMetadata(x,day));
  for(let i=0;i<rows.length;i++){for(const k of ['id','a','b','start','status','score','prices','checkedAt'])assert.deepEqual(after[i][k],rows[i][k]);for(const k of ['country','gender','discipline'])if(rows[i][k])assert.equal(after[i][k],rows[i][k]);}
  console.log('BASKETBALL_SUPPLEMENTAL_METADATA_PREVIEW '+JSON.stringify({date:day,rows:rows.length,before:count(rows),after:count(after)}));
 }
}


{
 const m={id:'mo-basketball-123-0123456789abcdef',sourceMatchId:'123',provider:'MoviOdds',supplemental:true,date:'2026-12-08',start:'2026-12-08T13:00:00Z',checkedAt:'2026-12-08T10:00:00Z',competition:'NBA',a:'Alpha',b:'Beta'};
 const a={provider:'ESPN',basis:'latest_verified_table',teamId:'1',rank:3,wins:6,losses:4},b={...a,teamId:'2',rank:5};
 const q={sourceMatchId:m.sourceMatchId,date:m.date,start:m.start,checkedAt:m.checkedAt,competition:m.competition,names:[m.a,m.b],basis:'exact_native_league_and_two_official_team_names',standings:[a,b],previous:[{rank:2},null]};
 const doc={basketballSupplementalStandings:{[m.id]:q}};
 const p=S.basketballOverlayStandings(m,doc);
 assert.equal(p.standings[0].rank,3);assert.equal(p.form.previous[0].rank,2);
 const rankless={...a,rank:null,views:{overall:{wins:6,losses:4,played:10}}};
 const recordDoc={basketballSupplementalStandings:{[m.id]:{...q,standings:[rankless,b]}}};
 assert.equal(S.basketballOverlayStandings(m,recordDoc).standings[0].rank,null);
 assert.equal(S.basketballOverlayStandings(m,recordDoc).standings[0].wins,6);
 const badRecord={...rankless,views:{overall:{wins:6,losses:4,played:11}}};
 assert.equal(S.basketballOverlayStandings(m,{basketballSupplementalStandings:{[m.id]:{...q,standings:[badRecord,b]}}}),null);

 assert.equal(S.basketballOverlayStandings({...m,a:'Other'},doc),null);
 assert.equal(S.basketballOverlayStandings({...m,checkedAt:'different'},doc),null);
 assert.equal(S.basketballOverlayStandings({...m,sourceConflicts:true},doc),null);
 assert.equal(S.basketballOverlayStandings({...m,standings:[{rank:9},null]},doc).standings[0].rank,9);
 console.log('PASS basketball supplemental standing projection binds source ID, date, team names and observation timestamp');
}

{
 const now=Date.parse('2026-12-08T13:00:00Z');
 const m={id:'test',provider:'Scores24',date:'2026-12-08',country:'IND',competition:'2026 Odisha Masters, MD',tournamentCalendar:{id:'badmintonapi-tr_test',name:'2026 Odisha Masters',from:'2026-12-08',to:'2026-12-13',provider:'Badminton API',source:'https://badmintonapi.com/documentation/calendar',associationBasis:'exact_event_title_season_and_confirmed_date_range',checkedAt:'2026-12-08T12:00:00Z',hostCountryCode:'IND',level:'Super 100',series:'World Tour',city:'Example',venue:'<Arena>',prizeMoney:{amount:120000,currency:null}}};
 const get=x=>S.badmintonCalendarFields(x,now),p=get(m);
 assert.equal(p.level,'Super 100');assert.equal(p.venue,'<Arena>');assert.equal(p.prizeMoney.amount,120000);assert.equal(p.prizeMoney.currency,null);
 assert(S.badmintonCalendarLine(m,now).includes('&lt;Arena&gt;'));assert(S.badmintonCalendarLine(m,now).includes('ต้นทางไม่ระบุสกุลเงิน'));
 for(const patch of [{country:'THA'},{competition:'2024 Odisha Masters, MD'},{date:'2026-12-14'},{sourceConflicts:[{}]},{supplemental:true},{alsoReportedBy:[{mappingConflict:true}]},{tournamentCalendar:{...m.tournamentCalendar,checkedAt:'2026-12-06T12:00:00Z'}}])assert.equal(Object.keys(get({...m,...patch})).length,0);
 const gaps=S.badmintonColumnGaps([m],now);
 assert.equal(gaps.find(x=>x.field==='สนามแข่งขัน').missing,0);
 assert.equal(gaps.find(x=>x.field==='เงินรางวัลพร้อมสกุลเงิน').missing,1);
 console.log('PASS: badminton fresh bound tournament fields, safe rendering, no inferred currency and wrong edition rejected');
}

{
 const full={...qaRow,status:'completed',winner:1,score:['2','0'],periodScores:[['21','21'],['15','17']]};
 const three={...full,score:['2','1'],periodScores:[['21','18','21'],['15','21','17']]};
 const partial={...three,periodScores:[['21'],['15']]};
 const fields=S.dailyMissingColumns([qaRow,full,three,partial],'badminton',qaNow);
 const f=n=>fields.find(x=>x.name===n);
 assert.equal(f('Game 1').eligible,3);assert.equal(f('Game 1').missing,0);
 assert.equal(f('Game 2').missing,1);assert.equal(f('Game 3').eligible,2);assert.equal(f('Game 3').missing,1);
 assert.equal(f('ผู้ชนะ').missing,0);assert.equal(f('ราคาคู่ A/B ยืนยันไม่เกิน 1 ชม.').eligible,1);
 assert(!S.dailyMissingColumnsHtml([qaRow],'badminton').includes('NaN'));
 for(const patch of [{stage:'live'},{conflict:true},{observationBasis:'history'},{phase:'historical'},{rowBinding:null},{rowBinding:{id:qaRow.id,aId:qaRow.aId,bId:qaRow.bId,start:qaRow.start,provider:'Wrong'}},{sides:[{price:1.8,bookmaker:'TBD'},{price:2.1,bookmaker:'TBD'}]}])assert(!S.badmintonFreshPair({...qaRow,priceInfo:{...qaInfo,...patch}},qaNow));
 assert(S.badmintonFreshPair({...qaRow,priceInfo:{...qaInfo,sides:[{price:1.8,bookmaker:'Book  A'},{price:2.1,bookmaker:'book a'}]}},qaNow));
 console.log('PASS: active daily badminton audit, per-game eligibility, zero denominator and strict price evidence');
}

// Independent aggregate audit of retained canonical rows; no provider requests.
{
 const A=require('./basketball-daily-column-audit.cjs');A.selfTest();
 const day=A.bangkokDate(Date.now()),file='dist/sports-daily/basketball/'+day+'.json.gz';
 if(fs.existsSync(file)){
  const report=A.read(day);
  const {leagueGaps,...summary}=report;
  console.log('BASKETBALL_DAILY_COLUMN_AUDIT '+JSON.stringify(summary));
  console.log('BASKETBALL_LEAGUE_GAP_PRIORITY '+JSON.stringify({date:day,groups:leagueGaps.length,top:leagueGaps.slice(0,12)}));
 }
 else console.log('BASKETBALL_DAILY_COLUMN_AUDIT snapshot unavailable for '+day);
}

{
 const zero={played:0,wins:0,draws:0,losses:0,complete:false};
 const wins={played:2,wins:1,draws:1,losses:0,complete:false};
 const windows=r=>Object.fromEntries([5,10,15,20,25].map(n=>[n,r]));
 const team={overall:windows(wins),home:windows(wins),away:windows(zero)};
 const h={basis:'canonical_completed_archive_before_fixture_date',cutoffDate:'2026-12-08',teams:[team,team],h2h:windows(wins)};
 const m={...rows[0],date:'2026-12-08',start:'2026-12-08T12:00:00Z',aId:'1',bId:'2',form:{ids:['1','2'],start:'2026-12-08T12:00:00Z',footballHistoryWindows:h}};
 assert(S.footballHistoryWindows(m));
 assert(S.footballHistorySummary(m).includes('2/25 นัด'));
 assert(S.table([m],'football').includes('H2H'));
 assert(!S.table([m],'basketball').includes('ฟอร์มย้อนหลัง 5–25 นัด'));
 assert(!S.footballHistoryWindows({...m,bId:'3'}));
 assert(!S.footballHistoryWindows({...m,date:'2026-12-09'}));
 assert(!S.footballHistoryWindows({...m,sourceConflicts:true}));
 console.log('PASS: bound archive football form windows, H2H and sample sizes');
}

{
 const now=Date.parse('2026-12-08T15:00:00Z'),start='2026-12-08T12:00:00Z';
 const h={id:'espn-football-42',teamIds:['11','12'],start,final:[2,1],basis:'ESPN explicit period IDs, regulation final',periods:[1,2],scores:[[1,1],[0,1]],source:'https://www.espn.com/',checkedAt:'2026-12-08T14:00:00Z'};
 const m={...rows[1],id:h.id,aId:'11',bId:'12',start,date:'2026-12-08',score:['2','1'],form:{footballHalves:h}};
 assert(S.footballDailyHalves(m,now));
 assert(S.rowCells(m,'football').join(' ').includes('ครึ่งแรก 1 : 0'));
 for(const patch of [{aId:'12'},{score:['1','1']},{periodScoreConflict:true},{sourceConflicts:[{}]},{status:'live'},{form:{footballHalves:{...h,checkedAt:'2027-01-01T00:00:00Z'}}}])assert(!S.footballDailyHalves({...m,...patch},now));
 const f=S.dailyMissingColumns([m,{...m,form:null},{...m,status:'scheduled'}],'football',now).find(x=>x.name==='สกอร์ครึ่งแรก');
 assert.equal(f.eligible,2);assert.equal(f.missing,1);
 console.log('PASS: football regulation half display, exact binding and completion denominator');
}

{
 const date='2026-12-08',now=Date.parse('2026-12-08T15:00:00Z'),start='2026-12-08T16:00:00Z',checkedAt='2026-12-08T14:00:00Z';
 const m={...rows[0],id:'espn-football-42',date,start,aId:'11',bId:'12',gender:'men',competition:'English Premier League',sourceContexts:[{provider:'ESPN',feed:'soccer/eng.1',seasonYear:2026,tableKey:'ESPN|soccer/eng.1|2026',teamIds:['11','12'],source:rows[0].source}]};
 const q={sourceMatchId:99,date,start,a:m.a,b:m.b,competitionCode:'PL',round:'Matchweek 15',source:'https://www.football-data.org/',checkedAt};
 const doc={provider:'Football-Data.org',enabled:true,dateFrom:date,dateTo:date,checkedAt,matches:[q]};
 const bind=(r=[m],d=doc)=>S.footballDataRoundBindings(r,d,date,now);
 assert.equal(bind().get(m.id).round,'Matchweek 15');
 assert(S.rowCells({...m,...bind().get(m.id)},'football').join(' ').includes('รอบ: Football-Data.org'));
 for(const patch of [{round:'Existing'},{gender:'women'},{aId:'12'},{sourceConflicts:true},{competition:'Unknown Cup'},{kickoffConfirmed:false},{supplemental:true}])assert.equal(bind([{...m,...patch}]).size,0);
 for(const patch of [{a:m.b,b:m.a},{round:'Unknown'},{competitionCode:'SA'},{checkedAt:'2026-12-09T00:00:00Z'}])assert.equal(bind([m],{...doc,matches:[{...q,...patch}]}).size,0);
 assert.equal(bind([m,m]).size,0);
 assert.equal(bind([m],{...doc,matches:[q,{...q,sourceMatchId:100}]}).size,0);
 assert.equal(bind([m],{...doc,enabled:false}).size,0);
 assert.equal(bind([{...m,roundConflict:true}]).size,0);
 for(const patch of [{dateFrom:null},{dateTo:null},{dateFrom:'invalid'},{dateTo:'invalid'}])assert.equal(bind([m],{...doc,...patch}).size,0);
 // A duplicate source row is ambiguous even when the second observation
 // would fail individual timestamp/source validation.
 for(const patch of [{checkedAt:'2026-12-09T00:00:00Z'},{source:'https://example.org/'},{sourceMatchId:null}])assert.equal(bind([m],{...doc,matches:[q,{...q,sourceMatchId:100,...patch}]}).size,0);
 console.log('PASS: unique ordered football round binding, source attribution and rejection of ambiguous evidence');
}

{
 const day='2026-12-10',now=Date.parse('2026-12-10T06:00:00Z'),proof={officialMatchCode:'CLVM 21',identityBasis:'exact_reviewed_cev_dec10_cl_provider_fixture'};
 const old={...rows[0],id:'betapilive-volleyball-6b0f7ba3cdd963bcfc47fde5',date:day,provider:'Betapilive',start:'2026-12-10T01:00:00+07:00',checkedAt:'2026-12-09T16:56:00+07:00',gender:'men',round:'Pool A',aId:'abc',bId:'def',fieldEvidence:{gender:proof,round:proof}},final={...rows[1],id:'scores24-volleyball-77236466',date:day,provider:'Scores24',start:'2026-12-09T18:00:00Z',checkedAt:'2026-12-10T03:33:00Z',gender:'men',round:'Pool A',aId:'123',bId:'456',score:['3','1'],fieldEvidence:{gender:proof,round:proof}};
 const audit={checkedAt:'2026-12-10T05:45:00Z',effectiveResultView:{policy:'analysis_only_keep_raw_source_rows',sourceRows:2,analysisRows:1,matchIds:[final.id],resolvedAliases:[{aliasMatchId:old.id,retainedMatchId:final.id,officialMatchCode:'CLVM 21'}]}};
 const doc={sport:'volleyball',date:day,matches:[old,final],volleyballColumnAudit:audit},before=JSON.stringify(doc);
 const view=S.volleyballAnalysisSelection(doc,day,now);assert(view.valid);assert.equal(view.rows.length,1);assert.equal(view.rows[0].id,final.id);assert.equal(view.removed,1);
 assert(S.volleyballAnalysisHtml(doc,day,now).includes('1 / 2'));assert.equal(JSON.stringify(doc),before);
 assert(!S.volleyballAnalysisSelection(doc,day,now+3600000).valid);
 assert(!S.volleyballAnalysisSelection(doc,'2026-12-11',now).valid);
 for(const patch of [{status:'live'},{sourceConflicts:[{}]},{start:'2026-12-10T02:00:00+07:00'},{fieldEvidence:{}},{provider:'Scores24'},{gender:'women'},{aId:'-1'},{bId:'abc'},{round:'Pool C'},{kickoffConfirmed:false},{checkedAt:'2026-12-10T04:00:00Z'}])assert(!S.volleyballAnalysisSelection({...doc,matches:[{...old,...patch},final]},day,now).valid);
 for(const patch of [{matchIds:['missing']},{matchIds:[final.id,final.id],analysisRows:2},{resolvedAliases:[]},{sourceRows:3}])assert(!S.volleyballAnalysisSelection({...doc,volleyballColumnAudit:{...audit,effectiveResultView:{...audit.effectiveResultView,...patch}}},day,now).valid);
 for(const patch of [{score:['2','1']},{score:[null,3]},{score:[3,3]},{checkedAt:'2026-12-10T06:01:00Z'},{provider:'Betapilive'},{timeValid:false}])assert(!S.volleyballAnalysisSelection({...doc,matches:[old,{...final,...patch}]},day,now).valid);
 assert(S.volleyballAnalysisSelection({...doc,matches:[{...old,sourceConflicts:[]},{...final,sourceConflicts:[]}]},day,now).valid);
 assert.equal(S.volleyballAnalysisHtml({...doc,sport:'football'},day,now),'');
 console.log('PASS: volleyball analysis selection validates retained snapshot, fails closed, and leaves primary table unchanged');
}

{
 const day='2026-12-10',now=Date.parse('2026-12-10T06:00:00Z');
 const r={id:'v1',date:day,provider:'Betapilive',competition:'Test <league>',a:'A <script>',b:'B',status:'completed',start:'2026-12-10T01:00:00+07:00'};
 const gap={matchId:r.id,provider:r.provider,competition:r.competition,status:r.status,reason:'no_set_scores'};
 const g={count:1,byReason:{no_set_scores:1},byProvider:{Betapilive:1},fixtures:[gap]};
 const audit={checkedAt:'2026-12-10T05:45:00Z',matches:1,columns:{periodScores:{missing:1}},setScoreGaps:g};
 const doc={sport:'volleyball',date:day,matches:[r],volleyballColumnAudit:audit},before=JSON.stringify(doc);
 const html=S.volleyballSetGapHtml(doc,day,now);
 assert(html.includes('1 คู่')&&html.includes('01:00')&&html.includes('ไม่มีคะแนนรายเซต')&&html.includes('A &lt;script&gt;'));
 assert(!html.includes('<script>'));assert.equal(JSON.stringify(doc),before);
 assert(S.volleyballSetGapHtml(doc,day,now+3600000).includes('ยังไม่มีรายงาน'));
 assert.equal(S.volleyballSetGapHtml(doc,'2026-12-11',now),'');
 assert.equal(S.volleyballSetGapHtml({...doc,sport:'football'},day,now),'');
 for(const patch of [{count:2},{fixtures:[{...gap,matchId:'bad'}]},{fixtures:[{...gap,status:'live'}]},{fixtures:[{...gap,provider:'Other'}]},{fixtures:[{...gap,reason:'unknown'}]},{byReason:{no_set_scores:2}},{byProvider:{Other:1}}])
   assert(S.volleyballSetGapHtml({...doc,volleyballColumnAudit:{...audit,setScoreGaps:{...g,...patch}}},day,now).includes('ยังไม่มีรายงาน'));
 assert(S.volleyballSetGapHtml({...doc,volleyballColumnAudit:{...audit,columns:{periodScores:{missing:0}}}},day,now).includes('ยังไม่มีรายงาน'));
 assert(S.volleyballSetGapHtml({...doc,volleyballColumnAudit:{...audit,columns:{periodScores:{missing:0}},setScoreGaps:{count:0,byReason:{},byProvider:{},fixtures:[]}}},day,now).includes('ไม่พบช่องที่ขาด'));
 console.log('PASS volleyball set gap panel exact snapshot binding, escaped labels, stale report rejection and read-only rendering');
}

{
 const now=Date.parse('2026-12-12T08:00:00Z');
 const source='https://scores24.live/en/badminton/m-10-12-2026-first-second';
 const m={id:'scores24-badminton-123',provider:'Scores24',source,competition:'Slovenia Future Series, MD',
  aId:'1',bId:'2',start:'2026-12-10T08:00:00Z',checkedAt:'2026-12-10T07:00:00Z'};
 m.tournamentTitleLevel={level:'Future Series',provider:m.provider,source,competition:m.competition,
  sourceMatchId:m.id,teamIds:['1','2'],start:m.start,checkedAt:m.checkedAt,basis:'literal_native_scores24_tournament_level'};
 assert.match(S.badmintonCalendarLine(m,now),/Future Series/);
 assert.match(S.badmintonCalendarLine(m,now),/Scores24/);
 assert.equal(S.badmintonCalendarLine({...m,bId:'3'},now),'');
 assert.equal(S.badmintonCalendarLine({...m,sourceConflicts:true},now),'');
 assert.equal(S.badmintonCalendarLine({...m,alsoReportedBy:[{mappingConflict:true}]},now),'');
 console.log('PASS badminton title level uses exact fixture binding and its own source link');
}

// A stored quote, a stage-verified fresh quote, and category components are independent.
{
 const now=Date.parse('2026-12-17T14:00:00Z');
 const row={id:'f',date:'2026-12-17',start:'2026-12-17T14:30:00Z',time:'21:30',
  a:'A',b:'B',provider:'ESPN',source:'https://www.espn.com/football/',status:'scheduled',
  discipline:'teams',gender:'',prices:[1.8,2.4],priceInfo:{market:'match_winner',
   checkedAt:'2026-12-17T13:35:00Z',source:'https://www.espn.com/football/',draw:3.5,stage:'prematch'}};
 const field=(r,name)=>S.dailyMissingColumns([r],'football',now).find(x=>x.name===name);
 assert.equal(field(row,'ประเภทการแข่งขัน').missing,0);
 assert.equal(field(row,'เพศการแข่งขัน').missing,1);
 assert.equal(field(row,'รายละเอียด / ที่มา').missing,0);
 for(const side of ['A','X','B']){
  assert.equal(field(row,'ราคา '+side+' ตรวจภายใน 1 ชม.').missing,0);
  const wrong={...row,priceInfo:{...row.priceInfo,stage:'inplay'}};
  assert.equal(field(wrong,'ราคา '+side).missing,0);
  assert.equal(field(wrong,'ราคา '+side+' ตรวจภายใน 1 ชม.').missing,1);
 }
 const done={...row,status:'completed',winner:1,sourceConflicts:[{}]};
 assert.equal(field(done,'ผลการแข่งขัน').missing,1);
 assert.equal(field({...done,sourceConflicts:[]},'ผลการแข่งขัน').missing,0);
 assert.equal(field(row,'ผลการแข่งขัน'),undefined);
 console.log('PASS football audit splits type, stage-bound freshness, final result and source without inflating stored coverage');
}

{
 const f={ids:['a','b'],start:'2026-12-17T20:00:00+07:00',footballBoundRecentForm:[{basis:'same_provider_team_id_exact_name_verified_archive',counts:[1,1,0],firstDay:'2026-12-05',lastDay:'2026-12-10',matchIds:['old-one','old-two']},null]};
 const row={id:'fixture',date:'2026-12-17',start:f.start,aId:'a',bId:'b',a:'A',b:'B',form:f,status:'scheduled',
   prices:[1.8,2.4],priceInfo:{draw:3.75,drawBookmaker:'Book',sameBookmaker:true,source:'https://scores24.live/',checkedAt:'2026-12-16T00:00:00Z'}};
 const cell=(r,h)=>S.rowCells(r,'football')[S.columns('football').indexOf(h)];
 assert(cell(row,'เสมอ ทีมA').includes('1 (50%)')&&cell(row,'เสมอ ทีมA').includes('ไม่ใช่สถิติฤดูกาล'));
 assert(cell(row,'แพ้ ทีมA').includes('0 (0%)'));
 assert(!cell({...row,bId:'wrong'},'เสมอ ทีมA').includes('1 (50%)'));
 assert(cell({...row,standings:[{season:'verified',played:5,wins:2,draws:2,losses:1},null]},'เสมอ ทีมA').includes('2 (40%)'));
 const quote=cell(row,'ราคา X');assert(quote.includes('3.75')&&quote.includes('Book')&&quote.includes('ตรวจราคา X')&&quote.includes('เกิน'));
 assert(!cell({...row,priceInfo:{...row.priceInfo,sameBookmaker:false}},'ราคา X').includes('ชุดราคา A/X/B เดียวกัน'));
 assert(!cell({...row,priceInfo:{...row.priceInfo,source:'javascript:unsafe'}},'ราคา X').includes('javascript:'));
 console.log('PASS exact-bound prior-match W/D/L and auditable draw odds, no season overwrite');
}
{
 const now=Date.parse('2026-12-19T06:00:00Z'),t='2026-12-19T05:50:00Z';
 const q={market:'match_winner',checkedAt:t,sameBookmaker:true,sides:[{bookmaker:'X',price:1.5},{bookmaker:'X',price:2.7}]};
 const row={status:'completed',checkAt:t,checkedAt:t,source:'https://example.test/',provider:'source',round:'R1',prices:[1.5,2.7],priceInfo:q,periodScores:[[16,12],[8,24]]};
 const get=(r,s,n)=>S.dailyMissingColumns([r],s,now).find(f=>f.name===n);
 assert.equal(get(row,'basketball','คะแนนรายควอเตอร์').missing,0);
 assert.equal(get({...row,periodScores:[[16],[8,24]]},'basketball','คะแนนรายควอเตอร์').missing,1);
 assert.equal(get({...row,status:'scheduled'},'volleyball','คะแนนรายเซต'),undefined);
 assert.equal(get(row,'basketball','ราคาครบจากชุดเดียวกัน').missing,0);
 assert.equal(get(row,'football','ราคาครบจากชุดเดียวกัน').missing,1);
 assert.equal(get({...row,priceInfo:{...q,draw:3.1,drawBookmaker:'X'}},'football','ราคาครบจากชุดเดียวกัน').missing,0);
 assert.equal(get({...row,priceInfo:{...q,sides:[q.sides[0],{...q.sides[1],bookmaker:'Y'}]}},'volleyball','ราคาครบจากชุดเดียวกัน').missing,1);
 console.log('PASS: recorded same-book A/B and football X, exact checked time, and eligible quarter/set denominators');
}

{
 const row={...rows[0],id:'espn-football-42',date:'2026-12-20',start:'2026-12-20T02:00:00Z',aId:'14',bId:'21'};
 const archive={...row,aKey:'ESPN|football|women||14',bKey:'ESPN|football|women||21'};
 const cells=S.rowCells(row,'football');
 for(const [index,side] of [[3,'a'],[4,'b']]){
  assert(cells[index].includes('data-team-history="'+side+'"'));
  assert(cells[index].includes('side='+side+'&amp;identity='));
  assert(cells[index].includes('#history-section'));
 }
 assert(S.historyBinding(row,archive,null,'football',false));
 for(const patch of [{bId:'14'},{aId:'0'},{aId:null},{aId:'unknown'},{supplemental:true},{sourceConflicts:true},{kickoffConfirmed:false}]){
  assert(!S.historyIdentity({...row,...patch},'football'));
 }
 for(const patch of [{bId:'22'},{a:'Other'},{bKey:archive.aKey},{aKey:'ESPN|basketball|women||14'},{date:'2026-12-21'},{sourceConflicts:true}]){
  assert(!S.historyBinding(row,{...archive,...patch},null,'football',false));
 }
 const alias={...archive,id:'other',aliasIds:[row.id]};
 const form={ids:['14','21'],start:row.start,keys:[archive.bKey,archive.aKey]};
 assert(!S.historyBinding(row,alias,null,'football',true));
 assert(!S.historyBinding(row,alias,form,'football',false));
 assert(S.historyBinding(row,alias,form,'football',true));
 console.log('PASS ordered daily history links, changed sides, missing IDs, conflicts and alias orientation');
}
{
 const source='https://www.espn.com/soccer/match/_/gameId/123';
 const ctx={provider:'ESPN',feed:'soccer/ita.1',leagueSlug:'ita.1',teamIds:['1','2'],tableKey:'ESPN|soccer/ita.1|2026',seasonYear:2026,source};
 const event={...rows[0],id:'espn-football-123',provider:'ESPN',aId:'1',bId:'2',source,sourceContexts:[ctx]};
 const season=patch=>S.rowCells({...event,...patch},'football').join(' ').includes('ฤดูกาล ESPN 2026');
 assert(season({}));
 for(const patch of [{sourceContexts:[{...ctx,teamIds:['2','1']}]},{sourceContexts:[ctx,{...ctx,tableKey:'ESPN|soccer/ita.2|2026'}]},
    {source:'https://www.espn.com/other'},{sourceConflicts:['season']},{provider:'Scores24'}])assert(!season(patch));
 console.log('PASS Daily season year requires one native ESPN context with ordered team IDs');
}

{
 const data=JSON.parse(fs.readFileSync('dist/badminton-free-results.json','utf8'));
 const result=S.badmintonFreeResultsHtml(data,data.sourceUpdated);
 assert(result.includes('data-badmintok')&&result.includes(data.source));
 assert.equal((result.match(/<tr>/g)||[]).length,data.matches.length+1);
 assert.equal(S.badmintonFreeResultsHtml(data,'2000-01-01'),'');
 assert.equal(S.badmintonFreeResultsHtml({...data,source:'https://badmintok.my.example.org/'},data.sourceUpdated),'');
 const escaped=S.badmintonFreeResultsHtml({...data,tournament:'<script>'},data.sourceUpdated);
 assert(!escaped.includes('<script>'));
 console.log('PASS: separate Badmintok result dates, source allowlist, escaping and row count');
}

{
 const slug='womens-college-basketball',feed='basketball/'+slug;
 const base='https://sports.core.api.espn.com/v2/sports/basketball/leagues/'+slug+'/seasons/';
 const proof=y=>({provider:'ESPN',feed,teamId:'22',seasonYear:y,season:(y-1)+'-'+String(y).slice(-2),
  groupId:'51',groupName:'Non-NCAA Division I',groupSource:base+y+'/types/2/groups/51',
  source:base+y+'/types/2/groups/51/teams?limit=1000&page=1',checkedAt:'2025-12-24T10:00Z'});
 const source='https://www.espn.com/'+slug+'/game/_/gameId/123';
 const m={...rows[0],id:'espn-basketball-123',source,provider:'ESPN',aId:'11',bId:'22',standings:[null,null],
  sourceContexts:[{provider:'ESPN',feed,seasonYear:2027,teamIds:['11','22'],source}],
  basketballDivisionEvidence:[null,{current:proof(2027),previous:proof(2026)}]};
 const render=obj=>S.rowCells(obj,'basketball');
 const matched=obj=>render(obj).filter(s=>s.includes('นอกดิวิชัน 1'));
 assert.equal(render(m).length,21);
 assert.equal(matched(m).length,2);
 assert.equal(matched({...m,bId:'11'}).length,0);
 assert.equal(matched({...m,standings:[null,{rank:2}]}).length,1);
 assert.equal(matched({...m,form:{previous:[null,{rank:2}]}}).length,1);
 assert.equal(matched({...m,basketballDivisionEvidence:[null,{current:{...proof(2027),source:'https://example.org/'}}]}).length,0);
 const past={...m,status:'live',score:['8','7'],checkedAt:new Date(Date.now()-3700000).toISOString()};
 assert(render(past).join('').includes('คะแนนครั้งล่าสุดที่ตรวจได้'));
 assert(render(past).join('').includes('รอยืนยันผล'));
 for(const row of [{...past,status:'completed'},{...past,checkedAt:new Date().toISOString()}])
  assert(!render(row).join('').includes('คะแนนครั้งล่าสุดที่ตรวจได้'));
 console.log('PASS NCAA division evidence, ordered binding and stale basketball scores');
}

{
 const match={...qaRow,provider:'AiScore',competition:'China Badminton Super League, Women Doubles',
  status:'completed',statusDetail:'FT',gamePointTarget:15,bestOf:3,winner:2,score:['1','2'],
  periodScores:[[17,10,10],[15,15,15]]};
 const missing=r=>S.badmintonColumnGaps([r],qaNow).find(x=>x.field==='คะแนนรายเกม').missing;
 assert.equal(missing(match),0);
 assert.equal(missing({...match,periodScores:[[20,10,10],[18,15,15]]}),0);
 for(const change of [{competition:'Other Singles'},{provider:'Scores24'},{bestOf:5},
                      {periodScores:[[17,10,10],[16,15,15]]},{periodScores:[[15,10,10],[14,15,15]]}])
  assert.equal(missing({...match,...change}),1);
 console.log('PASS: deuce scores are restricted to verified 15-point club finals');
}

{
 const src='https://stats.betapilive.com/basketball/match/alpha-bravo-'+('a'.repeat(24));
 const b={id:'betapilive-basketball-'+('a'.repeat(24)),source:src,provider:'Betapilive',competition:'Germany. BBL',
   aId:'11',bId:'12',a:'Alpha',b:'Bravo',date:'2026-12-26',start:'2026-12-26T18:30:00+07:00',season:'2026/2027'};
 const season={source:b.source,provider:b.provider,season:b.season,competition:b.competition,start:b.start,
   sourceMatchId:b.id,sourceTeamIds:[b.aId,b.bId],stageId:'1'.repeat(24),checkedAt:'2025-01-01T00:00Z',
   basis:'matching_event_and_board_season'};
 const label=(m,proof)=>S.rowCells({...m,fieldEvidence:{season:proof}},'basketball')[1];
 assert(label(b,season).includes('ฤดูกาล 2026/2027'));
 assert(!label(b,{...season,sourceTeamIds:['12','11']}).includes('2026/2027'));
 assert(!label({...b,sourceConflicts:true},season).includes('2026/2027'));
 const s={...b,provider:'Scores24',competition:'SLB',source:'https://scores24.live/en/basketball/m-test'};
 s.sourceContexts=[{provider:s.provider,leagueName:s.competition,teamIds:[s.aId,s.bId],source:s.source}];
 s.standings=['a','b'].map(k=>({provider:s.provider,teamId:s[k+'Id'],name:s[k],season:'SLB 2026-2027',
  basis:'latest_verified_table',source:'https://scores24.live/en/basketball/l-slb/standings'}));
 assert(label(s,null).includes('ฤดูกาล 2026-2027'));
 s.standings[1].season='SLB 2025-2026';
 assert(!label(s,null).includes('2026-2027'));
 console.log('PASS verified basketball season labels and ordered source identity');
}
