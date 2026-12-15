const fs=require('fs'),vm=require('vm'),assert=require('assert'),zlib=require('zlib');const c={window:{},Intl,Date,Set,Map};vm.createContext(c);for(const file of ['sports-daily.js','sports-match.js'])vm.runInContext(fs.readFileSync('dist/'+file,'utf8'),c);const M=c.window.RallybookSportsMatch,S=c.window.RallybookSports;
const base={id:'one',date:'2026-11-14',start:'2026-11-14T10:00:00Z',a:'Alpha',b:'Beta',aKey:'A',bKey:'B',status:'completed',winner:1,score:['2','1'],competition:'League',provider:'Test',source:'https://example.com/',checkedAt:'2026-11-16T00:00:00Z'},reverse={...base,id:'two',start:'2026-11-15T10:00:00Z',aKey:'B',bKey:'A',a:'Beta',b:'Alpha',winner:1},draw={...base,id:'three',winner:'draw',score:['0','0']},pending={...base,id:'pending',status:'scheduled'},conflict={...base,id:'conflict',sourceConflicts:true};
assert.deepEqual(JSON.parse(JSON.stringify(M.summary([base,reverse,draw,pending,conflict],'A'))),{played:3,wins:1,draws:1,losses:1});assert.equal(M.outcome(reverse,'A'),'L');assert.equal(M.before([base,reverse],reverse.start).length,1);assert.equal(M.before([base,reverse],reverse.start,true).length,2);assert.equal(M.before([pending,conflict],reverse.start).length,0);
const mixed=[{id:'1',start:'2026-11-15T23:30:00Z'},{id:'2',start:'2026-11-16T05:30:00+07:00'}];assert.equal(M.sort(mixed,'start','desc')[0].id,'1');assert(S.table([base],'football').includes('sports-match.html?sport=football'));
const table={key:'league',leagueName:'League',checkedAt:'2026-11-16T00:00:00Z',rows:[{name:'Alpha',teamKey:'A',rank:1,scope:'Group A',season:'2026',views:{overall:{rank:1,played:2,wins:1,draws:0,losses:1,points:3},home:{rank:null,played:1,wins:1,draws:0,losses:0}}},{name:'<unsafe>',teamKey:'B',scope:'Group A',views:{overall:{rank:null}}}]};const html=M.leagueTable(table,{aKey:'A',bKey:'B',history:[{...base,tableKeys:['league']}]});assert(html.includes('team-focus'));assert(html.includes('&lt;unsafe&gt;'));assert(html.includes('form-pill W'));const home=M.leagueTable(table,{split:'home'});assert(home.includes('match-unknown'));assert(!home.includes('<td>3</td>'));assert(M.leagueTable(null).includes('น็อกเอาต์'));
assert(M.historyTable([{...base,a:'<script>'}],'A','football').includes('&lt;script&gt;'));assert(M.historyTable([reverse],'A','football').includes('form-pill L'));
const detail={...base,id:'espn-football-42',provider:'ESPN',aId:'11',bId:'12',matchMetadata:{provider:'ESPN',eventId:'42',teamIds:['11','12'],start:base.start,homeAwayVerified:true,venue:{name:'<Field>',capacity:20000},attendance:0,neutralSite:false,officials:[{name:'Referee',role:'Main'}]}};
assert(M.footballMatchMetadataHtml(detail).includes('&lt;Field&gt;'));
assert(M.footballMatchMetadataHtml(detail).includes('Referee'));
assert(M.footballMatchMetadataHtml(detail).includes('<dd>0</dd>'));
assert(M.footballMatchMetadataHtml({...detail,bId:'13'}).includes('ยังไม่มีรายละเอียดสนาม'));
assert(M.footballMatchMetadataHtml({...detail,start:'other'}).includes('ยังไม่มีรายละเอียดสนาม'));
assert(M.footballMatchMetadataHtml({...detail,provider:'Scores24'}).includes('ยังไม่มีรายละเอียดสนาม'));
assert(!M.footballMatchMetadataHtml({...detail,matchMetadata:{...detail.matchMetadata,attendance:null}}).includes('<dd>0</dd>'));
const withEvents={...detail,matchMetadata:{...detail.matchMetadata,events:[{teamId:'11',clock:"45'+2",type:'<Goal>',athletes:[{id:'7',name:'<Player>'}]},{teamId:'12',clock:"50'",type:'Yellow Card',athletes:[]},{teamId:'99',clock:'60',type:'Wrong team'}]}};
const eventsHtml=M.footballMatchMetadataHtml(withEvents);
assert(eventsHtml.includes('&lt;Goal&gt;')&&eventsHtml.includes('&lt;Player&gt;')&&eventsHtml.includes('Yellow Card'));
assert(!eventsHtml.includes('Wrong team'));
assert(M.footballMatchMetadataHtml(detail).includes('ยังไม่มีเหตุการณ์'));
const lineup={...detail,matchMetadata:{...detail.matchMetadata,lineups:[{teamId:'11',formation:'4-3-3',elevenConfirmed:true,players:[...Array.from({length:11},(_,i)=>({id:String(i+1),name:'Player '+i,starter:true})),{id:'12',name:'<Bench>',starter:false},{id:'13',name:'Unknown',starter:null}]}]}};
const lineupHtml=M.footballMatchMetadataHtml(lineup);
assert(lineupHtml.includes('4-3-3')&&lineupHtml.includes('พบผู้เล่นตัวจริง 11 คน')&&lineupHtml.includes('&lt;Bench&gt;'));
assert(lineupHtml.includes('ไม่ระบุสถานะ (1)')&&lineupHtml.includes('ยังไม่มีรายชื่อผู้เล่นของแมตช์นี้'));
assert(!M.footballMatchMetadataHtml({...lineup,bId:'99'}).includes('&lt;Bench&gt;'));
assert(!M.footballMatchMetadataHtml({...lineup,matchMetadata:{...lineup.matchMetadata,lineups:[...lineup.matchMetadata.lineups,{teamId:'12',players:[{id:'1',name:'Duplicate',starter:true}]}]}}).includes('&lt;Bench&gt;'));
const page=fs.readFileSync('dist/sports-match.html','utf8'),code=fs.readFileSync('dist/sports-match.js','utf8');for(const m of code.matchAll(/\$\('([^']+)'\)/g))assert(page.includes('id="match-'+m[1]+'"'),'Missing detail control '+m[1]);
for(const sport of ['football','basketball','volleyball','badminton']){const data=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz')));assert(data.matches.length);assert(data.coverage.records===data.matches.length);const daily=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-daily/'+sport+'/2026-11-16.json.gz')));for(const row of daily.matches)assert(data.lookup[row.id]);}
console.log('PASS: all-sport detail routes, W/D/L and reversed A/B, pending/conflict exclusion, match cutoff, true timestamp sorting, honest home/away gaps, league form, source escaping and all daily links');

const official={status:'completed',cevResult:{officialMatchId:'88229',source:'https://www-old.cev.eu/Competition-Area/MatchStatistics.aspx?ID=88229',venue:'<Arena>',goldenSet:[15,11]}};
assert(M.cevResultHtml(official).includes('15 – 11') && M.cevResultHtml(official).includes('&lt;Arena&gt;'));
assert.equal(M.cevResultHtml({...official,status:'scheduled'}),'');
assert.equal(M.cevResultHtml({...official,cevResult:{...official.cevResult,source:'https://invalid.example/'}}),'');

const review={...base,id:'scores24-badminton-1',provider:'Scores24',aId:'11',bId:'12',a:'<Alpha>',b:'Beta',gender:'men',discipline:'singles',status:'unconfirmed',winner:null,sourceConflicts:true,aliasIds:['scores24-badminton-1'],historyIdentityReview:['same_id_identity_conflict'],resultReviewPreview:{scope:'same_day_source_result_review_only',date:base.date,score:[2,1],winner:1,periodScores:[[21,18,21],[17,21,19]],sourceObservations:2,checkedAt:'2026-11-16T00:00:00Z',confirmedResult:false,kickoffVerified:false}};
const previewHtml=M.badmintonReviewHtml(review,null,review.date,review.id);
assert(previewHtml.includes('ยังไม่ยืนยัน')&&previewHtml.includes('Game 3')&&previewHtml.includes('&lt;Alpha&gt;'));
assert(M.badmintonReviewHtml(review,{...review,start:'2026-11-14T11:00:00Z'},review.date,review.id).includes('Game 3'));
for(const daily of [{...review,bId:'other'},{...review,a:'Other'},{...review,provider:'Other'},{...review,date:'2026-11-15'}])assert.equal(M.badmintonReviewHtml(review,daily,review.date,review.id),'');
assert.equal(M.badmintonReviewHtml(review,null,'2026-11-15',review.id),'');
assert.equal(M.badmintonReviewHtml(review,null,review.date,'other'),'');
assert.equal(M.badmintonReviewHtml({...review,aliasIds:[review.id,'other']},null,review.date,review.id),'');
assert.equal(M.badmintonReviewHtml({...review,resultReviewPreview:{...review.resultReviewPreview,confirmedResult:true}},null,review.date,review.id),'');
assert.equal(M.badmintonReviewHtml({...review,resultReviewPreview:{...review.resultReviewPreview,periodScores:[[21,18,21],[20,21,19]]}},null,review.date,review.id),'');
const protectedRow=M.badmintonDisputedDisplay({...review,status:'completed',winner:1,score:['2','1'],prices:[1.5,2.5],priceInfo:{},priceQuotes:[{}],standings:[{}],bwfRanks:[{}]});
assert(!M.validResult(protectedRow)&&protectedRow.score.every(v=>v===null)&&protectedRow.prices.every(v=>v===null)&&protectedRow.bwfRanks.every(v=>v===null)&&protectedRow.priceQuotes.length===0);
assert(review.resultReviewPreview.score[0]===2);
assert(code.includes('badmintonReviewHtml(archivedMatch,row,date,id)')&&code.includes('if(historyDisputed)match=badmintonDisputedDisplay(match)'));
console.log('PASS: exact badminton match review binding, valid game sequence, escaping and disputed display protection');

const kickoffCandidate={scope:'cross_provider_kickoff_candidate_only',date:review.date,candidateStart:'2026-11-14T10:00:00Z',providers:['SportsAPI'],distinctSourceIds:1,checkedAt:'2026-11-16T00:00:00Z',kickoffVerified:false,confirmedResult:false,upstreamIndependenceVerified:false};
const corroborated={...review,kickoffReviewPreview:kickoffCandidate};
const candidateHtml=M.badmintonReviewHtml(corroborated,null,review.date,review.id);
assert(candidateHtml.includes('SportsAPI')&&candidateHtml.includes('เวลาเสนอให้ตรวจสอบ')&&candidateHtml.includes('ยังไม่ยืนยันเวลาแข่งขัน'));
for(const patch of [{kickoffVerified:true},{confirmedResult:true},{upstreamIndependenceVerified:true},{providers:['Scores24']},{providers:['<unsafe>']},{providers:['SportsAPI','SportsAPI']},{candidateStart:'2026-11-15T10:00:00Z'},{checkedAt:'2026-11-13T00:00:00Z'},{distinctSourceIds:0}])assert(!M.badmintonReviewHtml({...corroborated,kickoffReviewPreview:{...kickoffCandidate,...patch}},null,review.date,review.id).includes('เวลาเสนอให้ตรวจสอบ'));
assert.equal(M.badmintonReviewHtml(corroborated,null,'2026-11-15',review.id),'');
console.log('PASS: cross-provider kickoff preview remains separate from verified match time and result');

const boxDate='2026-11-13',boxId='espn-basketball-401909977';
const readBoxFixture=path=>JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/'+path)));
const boxBoard=readBoxFixture('sports-daily/basketball/'+boxDate+'.json.gz');
const boxDoc=readBoxFixture('sports-detail/basketball/boxscores/'+boxDate+'.json.gz');
const boxRow=boxBoard.matches.find(r=>r.id===boxId);
const boxEntry=M.basketballBoxscoreEntry(boxDoc,boxRow,boxDate);
assert(boxEntry);
const renderedBox=M.basketballBoxscoreHtml(boxEntry,{...boxRow,a:'<unsafe>'});
assert(renderedBox.includes('ESPN Summary')&&renderedBox.includes('eFG%')&&renderedBox.includes('TS%')&&renderedBox.includes('<th scope="row">FGA</th><td>102</td><td>99</td>')&&renderedBox.includes('&lt;unsafe&gt;'));
assert(!renderedBox.includes('Pace'));
for(const patch of [{sourceConflicts:true},{kickoffConfirmed:false},{status:'scheduled'},{supplemental:true},
 {sourceContexts:[]},{sourceContexts:[{...boxRow.sourceContexts[0],seasonYear:2026}]},{score:['144','140'],winner:1},
 {aId:boxRow.bId,bId:boxRow.aId}])assert.equal(M.basketballBoxscoreEntry(boxDoc,{...boxRow,...patch},boxDate),null);
for(const patch of [{source:'https://example.com/'},{checkedAt:'2026-11-01T00:00:00Z'},
 {checkedAt:'2026-12-12T00:00:00'},{teamIds:[...boxEntry.boxscore.teamIds].reverse()}]){
 const invalid={...boxEntry,boxscore:{...boxEntry.boxscore,...patch}};
 assert.equal(M.basketballBoxscoreEntry({...boxDoc,matches:{[boxId]:invalid}},boxRow,boxDate),null);
}
console.log('PASS: verified basketball box score binding, finite metrics, source and orientation guards');


 // Historical rank and chart regression: synthetic evidence, not live coverage.
 {
 const rank=(n,patch={})=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:'2026-11-14T08:00:00Z',...patch});
 const match={...base,aId:'11',bId:'12',standings:[rank(4),rank(8)],prices:[1.75,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-11-14T09:00:00Z'}};
 assert.equal(M.teamRankAt(match,0).rank,4);
 assert.equal(M.teamRankModel([match],'A')[0].rankGap,4);
 assert.equal(M.teamRankAt({...match,standings:[rank(4,{checkedAt:base.start}),rank(8)]},0),null);
 assert.equal(M.teamRankAt({...match,historicalRanks:[rank(3),null]},0),null);
 for(const patch of [{group:'East'},{conference:'East'},{split:'home'},{season:'2027'},{league:'Other'}]){
  const different={...match,standings:[rank(4),rank(8,patch)]};
  assert.equal(M.teamRankModel([different],'A')[0].rankGap,null);
 }
 const mixedScope={...match,standings:[rank(4,{group:'East',conference:'One'}),rank(8,{group:'East',conference:'Two'})]};
 assert.equal(M.teamRankModel([mixedScope],'A')[0].rankGap,null);
 const chart=M.teamRankChart(M.teamRankModel([match],'A'),'odds');
 for(const field of ['own','opp','price','oppPrice'])assert(chart.includes('data-series="'+field+'"'));
 assert(chart.includes('data-rank-indicator="true"'));
 assert.equal(M.teamRankModel([{...match,priceInfo:{...match.priceInfo,inPlay:true}}],'A')[0].price,null);
 console.log('PASS: historical rank scope, timestamp, conflict, indicators and prematch odds guards');
 }

 // Verify recovered odds and conflict flags against the real overlay builder.
 {
 const {buildOverlay}=require('./build_team_historical_ranks.cjs');
 const rank=n=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:'2026-11-14T08:00:00Z'});
 const history={...base,aId:'11',bId:'12',standings:[rank(4),rank(8)],prices:[1.2,5],priceInfo:{phase:'live',checkedAt:'2026-11-14T10:05:00Z'}};
 const daily={...history,status:'scheduled',prices:[1.75,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-11-14T09:00:00Z'}};
 for(const sport of ['football','basketball','volleyball']){
  const overlay=buildOverlay(sport,[history],[daily]);
  const [bound]=M.attachTeamRankOverlay([history],sport,overlay);
  assert.equal(overlay.coverage.chartReady,1);
  assert.equal(M.teamRankModel([bound],'A')[0].price,1.75);
  assert.equal(M.teamRankModel([bound],'B')[0].price,2.1);
  assert.equal(bound.prices[0],1.2);
  assert.equal(M.teamPrePrices(M.attachTeamRankOverlay([{...history,bId:'99'}],sport,overlay)[0])[0],null);
  const disputed=buildOverlay(sport,[history],[daily,{...daily,standings:[rank(3),rank(8)],prices:[1.9,2.1]}]);
  const [blocked]=M.attachTeamRankOverlay([history],sport,disputed);
  assert.equal(disputed.coverage.chartReady,0);
  assert.equal(M.teamRankAt(blocked,0),null);
  assert.equal(M.teamRankAt(blocked,1).rank,8);
  assert(M.teamPrePrices(blocked).every(v=>v===null));
  assert.equal(M.teamRankModel([blocked],'A')[0].rankGap,null);
 }
 console.log('PASS: builder-to-chart overlay integration, exact identity, side orientation and unresolved conflicts across three sports');
 }

 // Recovery dashboard filters and CSV safety.
 {
 const rows=[{id:'=unsafe',country:'TH',competition:'League A',gender:'women',season:'2026',reasons:['missing_rank_a','missing_prematch_odds']},{id:'2',country:'TH',competition:'League B',gender:'men',season:'2025',reasons:['missing_rank_b']},{id:'3',country:'JP',competition:'League A',gender:'women',season:'2026',reasons:['missing_rank_a']}];
 assert.equal(M.rankRecoveryRows(rows,{country:'TH',competition:'League A',gender:'women',season:'2026',reason:'missing_rank_a'}).length,1);
 assert.equal(M.rankRecoveryRows(rows,{country:'TH',reason:'rank_scope_review'}).length,0);
 assert.equal(M.rankRecoveryRows(null).length,0);
 const csv=M.rankRecoveryCsv(M.rankRecoveryRows(rows,{country:'TH',reason:'missing_rank_a'}));
 assert(csv.includes("\"'=unsafe\"")&&csv.includes('missing_rank_a; missing_prematch_odds')&&!csv.includes('League B'));
 console.log('PASS: recovery dashboard combined filters and CSV safety');
 }

 // V3.1: dual axis rank gap, missing observations, chart-only filters and side orientation.
 {
 const rank=(n,patch={})=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:'2026-11-14T08:00:00Z',...patch});
 const rows=Array.from({length:8},(_,i)=>({...base,id:'gap-'+i,aId:'11',bId:'12',date:'2026-11-'+(14+i),start:'2026-11-'+(14+i)+'T10:00:00Z',country:i<3?'JP':'TH',competition:i===7?'Other':'League',standings:i===6?[]:[rank(i%2?8:4),rank(i%2?4:8)],prices:[1.75,2.1],priceInfo:{phase:'prematch',checkedAt:'2026-11-14T09:00:00Z'}}));
 const {buildOverlay}=require('./build_team_historical_ranks.cjs');
 for(const sport of ['football','basketball','volleyball']){
  const bound=M.attachTeamRankOverlay(rows,sport,buildOverlay(sport,rows,[]));
  const p=M.teamRankModel(bound,'A'),html=M.teamRankChart(p,'gap');
  assert.equal(p.length,8);
  assert.equal(p[6].rankGap,null);
  assert.equal((html.match(/data-rank-gap-bar=/g)||[]).length,7);
  for(const field of ['gap','own','opp'])assert(html.includes('data-series="'+field+'"'));
  assert(html.includes('>+4</text>')&&html.includes('>-4</text>')&&!html.includes('NaN'));
  assert.equal(M.teamRankModel(bound,'B')[0].rankGap,-4);
  assert.equal(M.teamRankWindow(bound,'A',{limit:'5'}).map(r=>r.id).join(','),'gap-3,gap-4,gap-5,gap-6,gap-7');
  assert.equal(M.teamRankWindow(bound,'A',{country:'TH',competition:'League',limit:'5'}).length,4);
  assert.equal(M.teamRankWindow(bound,'A',{country:'XX'}).length,0);
  const different={...rows[0],standings:[rank(4),rank(8,{scope:'Other'})]};
  assert(!M.teamRankChart(M.teamRankModel([different],'A'),'gap').includes('data-rank-gap-bar'));
  assert(M.teamRankChart(M.teamRankModel([{...rows[0],standings:[]}],'A'),'gap').includes('ยังไม่มี'));
 }
 console.log('PASS: V3.1 match window and dual-axis rank gap across three sports');
 }

 // V3.2: inclusive dates, above-bar indicators and bounded chart-page export.
 {
 const rank=(n,date)=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:date+'T08:00:00Z'});
 const rows=Array.from({length:61},(_,i)=>{const date=new Date(Date.UTC(2026,9,30+i)).toISOString().slice(0,10);return {...base,id:'export-'+i,a:'A & <B>',aId:'11',bId:'12',date,start:date+'T12:00:00Z',standings:[rank(i%2?4:8,date),rank(12,date)]}});
 const p=M.teamRankModel(rows,'A');
 assert.equal(M.teamRankWindow(rows,'A',{from:'2026-12-01',to:'2026-12-03'}).length,3);
 assert.equal(M.teamRankWindow(rows,'A',{from:'2026-12-01',to:'2026-12-03',limit:'5'}).length,3);
 assert.throws(()=>M.teamRankWindow(rows,'A',{from:'2026-02-30'}));
 assert.throws(()=>M.teamRankWindow(rows,'A',{from:'2026-12-02',to:'2026-12-01'}));
 for(const kind of ['gap','change','odds']){
  const img=M.teamRankImage(p,kind,1);
  assert(img.svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg"'));
  assert(img.svg.includes('2/2')&&img.svg.includes('11 นัด')&&img.svg.includes('A &amp; &lt;B&gt;'));
  assert(!img.svg.includes('NaN'));
  assert.equal(img.width,1210);assert.equal(img.height,460);
 }
 assert.equal((M.teamRankImage(p,'gap',0).svg.match(/data-rank-gap-bar=/g)||[]).length,50);
 assert.equal((M.teamRankImage(p,'gap',1).svg.match(/data-rank-gap-bar=/g)||[]).length,11);
 assert(M.teamRankImage(p,'change',1).svg.includes('data-series="delta"'));
 assert.throws(()=>M.teamRankImage(p,'gap',2));
 assert.throws(()=>M.teamRankImage([],'gap',0));
 console.log('PASS: V3.2 date filters, SVG pages, escaped labels and above-bar rank changes');
 }

 // V3.3: classify the venue only from matching native evidence, including neutral.
 {
 const start='2026-12-01T12:00:00Z';
 const row={...base,date:'2026-12-01',start,aId:'11',bId:'12',provider:'ESPN'};
 const proof={provider:'ESPN',basis:'explicit_espn_home_away_neutral',start,homeId:'11',awayId:'12',neutralSite:false,source:'https://www.espn.com/game',checkedAt:'2026-12-01T13:00:00Z'};
 for(const sport of ['football','basketball','volleyball']){
  const r={...row,id:'espn-'+sport+'-123'},v={...proof,matchId:r.id},bound={...r,venueEvidence:v};
  assert.equal(M.teamRankVenue(bound,'A'),'home');
  assert.equal(M.teamRankVenue(bound,'B'),'away');
  assert.equal(M.teamRankVenue({...bound,venueEvidence:{...v,neutralSite:true}},'B'),'neutral');
  assert.equal(M.teamRankVenue(r,'A'),'unknown');
  for(const patch of [{neutralSite:null},{matchId:'other'},{start:'2026-12-02T12:00:00Z'},{source:'https://example.com'}])
   assert.equal(M.teamRankVenue({...bound,venueEvidence:{...v,...patch}},'A'),'unknown');
  assert.equal(M.teamRankVenue({...bound,sourceConflicts:true},'A'),'unknown');
  assert.equal(M.teamRankVenue({...bound,aId:'12',bId:'11',aKey:'B',bKey:'A'},'A'),'home');
  assert.equal(M.teamRankWindow([bound],'A',{venue:'home'}).length,1);
  assert.equal(M.teamRankWindow([bound],'B',{venue:'home'}).length,0);
  assert.equal(M.teamRankWindow([r],'A',{venue:'unknown'}).length,1);
  assert.equal(M.teamRankModel([bound],'B')[0].venue,'away');
  assert(M.teamRankCsv(M.teamRankModel([bound],'B')).includes('"away"'));
  assert.equal(M.teamRankVenueSummary([bound,r],'A').unknown,1);
 }
 const football={...row,id:'espn-football-123',matchMetadata:{provider:'ESPN',eventId:'123',start,homeAwayVerified:true,teamIds:['11','12'],neutralSite:false,source:proof.source,checkedAt:proof.checkedAt}};
 assert.equal(M.teamRankVenue(football,'A'),'home');
 assert.equal(M.teamRankVenue({...football,venueEvidence:{...proof,matchId:football.id,neutralSite:true}},'A'),'unknown');
 console.log('PASS: V3.3 native venue binding, reverse orientation, neutral and unknown categories across three sports');
 }

 // V3.4: independent form windows and exact H2H orientation.
 {
 const rank=(n,date)=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:date+'T08:00:00Z'});
 const mk=(i,a,b,ar,br)=>{const date='2026-12-'+String(i).padStart(2,'0');return {...base,id:'compare-'+i,date,start:date+'T12:00:00Z',a,b,aKey:a,bKey:b,aId:({A:'11',B:'12',C:'13'})[a],bId:({A:'11',B:'12',C:'13'})[b],standings:[rank(ar,date),rank(br,date)],prices:[1.5,3],priceInfo:{phase:'prematch',checkedAt:date+'T09:00:00Z'},country:'TH'}};
 const rows=[mk(1,'A','B',4,8),mk(2,'B','A',5,9),mk(3,'A','C',6,10),mk(4,'C','B',9,2),mk(5,'A','B',3,7)];
 const {buildOverlay}=require('./build_team_historical_ranks.cjs');
 for(const sport of ['football','basketball','volleyball']){
  const bound=M.attachTeamRankOverlay(rows,sport,buildOverlay(sport,rows,[]));
  const p=M.teamRankComparison(bound,'A','B',{limit:'5'});
  assert.equal(p.a.length,4);assert.equal(p.b.length,4);assert.equal(p.h.length,3);
  assert.equal(p.h.map(x=>x.result).join(','),'W,L,W');
  assert.equal(p.h.map(x=>x.rankGap).join(','),'4,-4,4');
  assert.equal(p.h.map(x=>x.price).join(','),'1.5,3,1.5');
  assert.equal(p.stats.h.w,2);assert.equal(p.stats.h.ready,3);
  assert.equal(M.teamRankComparison([...bound,bound[0]],'A','B').h.length,3);
  const conflict=M.teamRankComparison([...bound,{...bound[0],winner:2}],'A','B');
  assert.equal(conflict.identityReview,1);assert.equal(conflict.h.length,2);
  assert.equal(M.teamRankComparison(bound,'A','B',{from:'2026-12-03'}).h.length,1);
  assert.equal(M.teamRankComparison(bound,'A','B',{competition:'Other'}).stats.h.winRate,null);
  assert.equal(M.teamRankComparison(bound,'A','B',{venue:'home'}).a.length,0);
  assert.equal(M.teamRankComparison(bound,'A','B',{venue:'unknown'}).h.length,3);
  const missing=M.teamRankComparison([{...rows[0],standings:[],prices:[]}],'A','B');
  assert.equal(missing.h[0].rankGap,null);assert.equal(missing.stats.h.ready,0);
  const html=M.teamRankComparisonHtml(p,{a:'<A>',b:'B'},'gap');
  assert(html.includes('&lt;A&gt;')&&html.includes('H2H')&&!html.includes('NaN'));
 }
 assert.throws(()=>M.teamRankComparison(rows,'A','A'));
 console.log('PASS: V3.4 independent form windows, exact H2H, conflict handling, filters and overlay integration across three sports');
 }

 // V3.5: historical opponent rank bands, complete denominators and scope boundaries.
 {
 const pt=(rank,result='W',scope='x',label='League')=>({result,country:'TH',gender:'men',opp:{rank,scope,label}});
 const points=[pt(1),pt(3,'L'),pt(4,'D'),pt(5),pt(6),pt(10,'L'),pt(11),pt(20),pt(21),pt(100),pt(101),pt(0),pt(7,'?'),pt(7,'W',''),pt(3,'W','y','=unsafe')];
 const r=M.opponentRankReport(points),g=r.groups.find(v=>v.label.startsWith('League'));
 assert.equal(r.total,15);assert.equal(r.covered,12);assert.equal(r.groups.length,2);
 assert.equal(r.excluded.invalidResult,1);assert.equal(r.excluded.unknownRank,1);assert.equal(r.excluded.unknownScope,1);
 assert.equal(g.n,11);assert.equal(g.buckets[0].n,2);assert.equal(g.buckets[0].winRate,50);
 assert.equal(g.buckets[1].drawRate,50);assert.equal(g.buckets[2].lossRate,50);assert.equal(g.buckets[8].n,1);
 assert.equal(g.buckets[6].winRate,null);assert.equal(g.buckets[6].low,null);
 assert(g.buckets[0].smallSample&&g.buckets[0].low<50&&g.buckets[0].high>50);
 const broad=M.opponentRankReport(points,'broad').groups.find(v=>v.label.startsWith('League'));
 assert.equal(broad.buckets[0].n,4);assert.equal(broad.buckets[0].winRate,50);
 const zero=M.opponentRankReport([pt(1,'L')]).groups[0].buckets[0];
 assert.equal(zero.winRate,0);assert.equal(zero.low,0);assert(zero.high>0);
 assert.equal(M.opponentRankReport([]).coveragePct,null);
 const html=M.opponentRankReportHtml(r);
 assert(html.includes('data-opponent-win-bar="1"')&&html.includes('data-wilson-interval="1"')&&!html.includes('NaN')&&html.includes('ตัวอย่างน้อย'));
 const csv=M.opponentRankReportCsv(r);
 assert(csv.includes("'=unsafe")&&csv.startsWith('\uFEFF'));assert.equal(csv.split('\r\n').length,19);
 assert.throws(()=>M.opponentRankReport(points,'bad'));
 // Run archived overlay through the real UI model for each supported sport.
 const {buildOverlay}=require('./build_team_historical_ranks.cjs');
 const rank=n=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:'2026-11-14T08:00:00Z'});
 const row={...base,aId:'11',bId:'12',standings:[rank(4),rank(8)]};
 for(const sport of ['football','basketball','volleyball']){
  const bound=M.attachTeamRankOverlay([row],sport,buildOverlay(sport,[row],[]));
  const a=M.opponentRankReport(M.teamRankModel(bound,'A')),b=M.opponentRankReport(M.teamRankModel(bound,'B'));
  assert.equal(a.covered,1);assert.equal(a.groups[0].buckets[2].winRate,100);
  assert.equal(b.covered,1);assert.equal(b.groups[0].buckets[1].winRate,0);
 }
 console.log('PASS: V3.5 rank bands, uncertainty, CSV and three-sport overlay integration');
 }

 // V3.6: rank-gap x pre-match price matrix; boundaries, exclusions and orientation.
 {
 const pt=(gap,price,result='W',scope='x',label='League',oppPrice=2.5)=>({result,rankGap:gap,own:{rank:20,scope,label},opp:{rank:20+gap,scope,label},price,oppPrice,country:'TH',gender:'men'});
 const points=[pt(-11,1.10),pt(-10,1.15,'L'),pt(-6,1.30),pt(-5,1.50,'D'),pt(-1,1.60),pt(0,1.70,'L'),pt(1,1.80),pt(5,1.90),pt(6,2.00),pt(10,2.01),pt(11,3),pt(1,1.80,'L'),pt(1,1.80,'W','y','=unsafe'),pt(1,1.80,'?'),{...pt(1,1.80),opp:null},{...pt(1,1.80),rankGap:2},{...pt(1,1.80),oppPrice:null},{...pt(1,1.80),price:1}];
 const r=M.rankOddsMatrix(points),g=r.groups.find(x=>x.label.startsWith('League'));
 assert.equal(r.total,18);assert.equal(r.covered,13);assert.equal(r.groups.length,2);assert.equal(g.total.n,12);
 assert.equal(r.excluded.result,1);assert.equal(r.excluded.rank,1);assert.equal(r.excluded.scope,1);assert.equal(r.excluded.odds,2);
 assert.equal(g.cells[0][0].n,1);assert.equal(g.cells[1][1].lossRate,100);assert.equal(g.cells[1][2].n,1);
 assert.equal(g.cells[2][3].drawRate,100);assert.equal(g.cells[2][4].n,1);assert.equal(g.cells[3][5].winRate,0);
 assert.equal(g.cells[4][6].n,2);assert.equal(g.cells[4][6].winRate,50);assert.equal(g.cells[4][7].n,1);
 assert.equal(g.cells[5][8].n,1);assert.equal(g.cells[5][9].n,1);assert.equal(g.cells[6][9].n,1);
 assert.equal(g.rowTotals[4].n,3);assert.equal(g.colTotals[6].n,2);assert.equal(g.cells[0][1].winRate,null);assert(g.cells[4][6].smallSample);
 const opp=M.rankOddsMatrix(points,'opp').groups.find(x=>x.label.startsWith('League'));
 assert.equal(opp.colTotals[9].n,12);assert.equal(opp.total.w,g.total.w);
 assert.equal(M.rankOddsMatrix([]).coveragePct,null);assert.throws(()=>M.rankOddsMatrix(points,'bad'));
 const html=M.rankOddsMatrixHtml(r,'lossRate'),csv=M.rankOddsMatrixCsv(r);
 assert(html.includes('data-rank-odds-matrix')&&html.includes('100.00%')&&!html.includes('NaN'));
 assert(csv.includes("'=unsafe"));assert.equal(csv.split('\r\n').length,141);
 const {buildOverlay}=require('./build_team_historical_ranks.cjs');
 const rank=n=>({rank:n,provider:'Test',source:'https://example.com/ranks',season:'2026',league:'League',scope:'overall',checkedAt:'2026-11-14T08:00:00Z'});
 const row={...base,aId:'11',bId:'12',standings:[rank(4),rank(8)],prices:[1.75,2.2],priceInfo:{phase:'prematch',checkedAt:'2026-11-14T09:00:00Z'}};
 for(const sport of ['football','basketball','volleyball']){
  const bound=M.attachTeamRankOverlay([row],sport,buildOverlay(sport,[row],[]));
  const a=M.rankOddsMatrix(M.teamRankModel(bound,'A')),b=M.rankOddsMatrix(M.teamRankModel(bound,'B'));
  assert.equal(a.covered,1);assert.equal(a.groups[0].cells[4][6].winRate,100);
  assert.equal(b.covered,1);assert.equal(b.groups[0].cells[2][9].winRate,0);
  assert.equal(M.rankOddsMatrix(M.teamRankModel(bound,'A'),'opp').groups[0].cells[4][9].winRate,100);
 }
 console.log('PASS: V3.6 matrix boundaries, coverage, CSV and three-sport overlay integration');
 }
