// Offline regression for the actual inline League Center functions.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),zlib=require('node:zlib');
const html=fs.readFileSync('dist/volleyball-league-center.html','utf8');
const js=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('</script>'));
new vm.Script(js);
const snapshot=JSON.parse(html.match(/<script type="application\/json" id="snapshot">([\s\S]*?)<\/script>/)[1]);
assert.equal(snapshot.targets.length,250);
assert.equal(snapshot.targets.filter(t=>t.priority==='A').length,33);
function section(a,b){const start=js.indexOf(a),end=js.indexOf(b,start+1);assert(start>=0&&end>start,a);return js.slice(start,end)}
const c=vm.createContext({window:{},URL,Date});
vm.runInContext(fs.readFileSync('dist/sports-country-codes.js','utf8'),c);
const code=[
 section('function dateNumber(','function updateSeasonOptions('),
 section('const norm=','function sameScope('),
 section('function textValue(','// V6.76:'),
 section('function validLocalId(','function teamInventory('),
 section('function teamResult(','function teamEntries('),
 section('function setPoint(','function setStatistics('),
 section('function kickoffMinute(','function timelineGroups('),
 section('function auditPresent(','function auditStats('),
 section('const mappingHints=','let mappingPage='),
 section('function prioritySelection(','function mappingControl('),
 section('function upcomingState(','function auditPct('),
 section('function auditPct(','function drawAudit(')
].join('\n');
vm.runInContext(code,c);
const now=Date.parse('2026-12-16T15:00:00Z');
const a={id:'scores24-volleyball-1',provider:'Scores24',country:'Germany',countryBasis:'league',competition:'1st Bundesliga',gender:'men',discipline:'teams',a:'A',b:'B',aId:'1',bId:'2',date:'2026-12-16',time:'19:00',start:'2026-12-16T12:00:00Z',checkedAt:'2026-12-16T10:00:00Z',source:'https://scores24.live/en/volleyball/m-test',season:'2026/27'};
a.sourceContexts=[{provider:'Scores24',providerMatchId:'1',leagueSlug:'germany-1st-bundesliga',tableKey:'Scores24|volleyball|germany-1st-bundesliga',leagueName:a.competition,source:a.source,sourceTeamIds:['1','2'],teamIds:['1','2']}];
const targets=[{key:'VB_GER_M_01',country:'Germany',league:'Bundesliga',gender:'M',priority:'A'},{key:'other',country:'Italy',league:'SuperLega',gender:'M',priority:'A'}];
assert.equal(c.nativeLeagueLead(a,now),'germany-1st-bundesliga');
for(const change of [{checkedAt:'2027-01-01T00:00:00Z'},{sourceContexts:[]},{source:'https://fake.test/en/volleyball/m-test'},{aId:'2'},{countryBasis:'team'},{time:'20:00'},{sourceConflicts:['team']},{discipline:'beach'}])assert.equal(c.nativeLeagueLead({...a,...change},now),'');
const b={...a,provider:'Other',id:'2',competition:'Bundesliga',season:'unknown'},d={...a,id:'scores24-volleyball-4',competition:'Other league',sourceContexts:[{...a.sourceContexts[0],providerMatchId:'4',leagueName:'Other league'}]};
const run=rows=>c.mappingInventory([{rows}],targets,now);
const m=run([a,b,{...b,id:'3',competition:'Unlisted'}]);
assert.equal(m.groups.length,3);
assert(m.groups.some(g=>g.state==='native_candidate'&&g.basis==='explicit_alias_hint'));
assert(m.groups.some(g=>g.state==='name_candidate'&&g.basis==='exact_name'&&g.missingSeason===1));
assert(m.groups.some(g=>g.state==='unassigned'));
assert(run([a,d]).groups.every(g=>g.state==='native_conflict'));
assert.equal(run([a,a]).duplicates,1);
assert.equal(run([a,{...a,season:'2025'}]).conflicts,1);
assert.equal(run([a,{...a,season:'2025'}]).groups.length,0);
const p=c.priorityReadiness(targets,[{t:targets[0],s:{rows:1,percent:50,additional:2}}],m);
assert.equal(p.length,2);assert.equal(p[0].ids.length,1);assert.equal(p[0].labels[0],'2026/27');assert.equal(p[0].additional,2);assert.equal(p[1].percent,null);
assert(m.groups.every(g=>g.providerSeasonId===null));
// Inspect retained boards without assuming provider availability or a fixed count.
const dir='dist/sports-daily/volleyball',report=[];
if(fs.existsSync(dir)){
 for(const name of fs.readdirSync(dir).filter(n=>/^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(n)).sort().slice(-90)){
  const day=name.slice(0,10),doc=JSON.parse(zlib.gunzipSync(fs.readFileSync(dir+'/'+name),{maxOutputLength:32*1024*1024}));
  if(doc.date!==day||doc.sport!=='volleyball'||!Array.isArray(doc.matches))continue;
  report.push({date:day,rows:doc.matches.filter(m=>m&&m.date===day)});
 }
}
// V6.81: registry counts are discovery only and match the source registry.
const expected={};
for(const file of ['volleyball-priority-a-v6.json','volleyball-priority-b-v632.json','volleyball-priority-c-v633.json','volleyball-priority-d-v634.json']){
 for(const t of JSON.parse(fs.readFileSync('data/'+file,'utf8')).targets)expected[t.key]={leadCount:(t.providerLeads||[]).length,bindingCount:(t.providerBindings||[]).length};
}
assert.deepEqual(snapshot.registryDiscovery,expected);
const ab=c.priorityReadiness(snapshot.targets,[],{groups:[]},['A','B'],expected);
assert.equal(ab.length,100);assert.equal(c.prioritySelection(ab,'A').length,33);assert.equal(c.prioritySelection(ab,'B').length,67);
assert.equal(c.readinessSummary(ab).registry,snapshot.targets.filter(t=>['A','B'].includes(t.priority)&&expected[t.key].leadCount>0).length);
assert.equal(c.prioritySelection(ab,'B','','','','registry').length, snapshot.targets.filter(t=>t.priority==='B'&&expected[t.key].leadCount>0).length);
assert.equal(c.prioritySelection(ab,'B','Asia','M').length,snapshot.targets.filter(t=>t.priority==='B'&&t.continent==='Asia'&&t.gender==='M').length);
assert.equal(c.prioritySelection(ab,'AB','','','VB_GER_M_01').length,1);
assert.equal(c.prioritySelection([...ab,{...ab[0],t:{...ab[0].t,priority:'C'}}],'AB').length,100);
// V6.82: classify only scheduled rows with explicit time evidence, and distinguish missing days.
const scheduled={...a,competition:'Bundesliga',status:'scheduled',start:'2026-12-16T16:00:00Z',time:'23:00'};
assert.equal(c.upcomingState(scheduled,now),'future');
assert.equal(c.upcomingState({...scheduled,start:'2026-12-16T12:00:00Z',time:'19:00'},now),'past_due');
assert.equal(c.upcomingState({...scheduled,start:null},now),'time_only');
for(const change of [{time:'25:00'},{time:'22:00'},{kickoffConfirmed:false},{timeValid:false},{sourceConflicts:['time']},{start:'invalid'}])assert.equal(c.upcomingState({...scheduled,...change},now),'review');
assert.equal(c.upcomingState({...scheduled,status:'completed'},now),'other');
const schedRows=[scheduled,{...scheduled,id:'2',start:null},{...scheduled,id:'3',status:'completed'},{...scheduled,id:'4',date:'2026-12-15'},{...scheduled,id:'5',date:'2026-12-17'}];
const days=[{date:'2026-12-17',kind:'missing',rows:[]},{date:'2026-12-16',kind:'loaded',partial:true,rows:schedRows},{date:'2026-12-15',kind:'loaded',rows:[]}];
const upcoming=c.upcomingInventory(days,c.auditInventory(schedRows,targets),targets,now);
assert.equal(upcoming.days.length,2);assert.equal(upcoming.days[0].date,'2026-12-16');assert.equal(upcoming.rows.length,2);
assert.equal(c.upcomingSummary(upcoming.rows).future,1);assert.equal(c.upcomingSummary(upcoming.rows).timeOnly,1);
assert.equal(c.upcomingSelection(upcoming.rows,'B').length,0);assert.equal(c.upcomingSelection(upcoming.rows,'AB','Scores24','future','Germany').length,1);
assert.equal(c.upcomingDayRows(upcoming,upcoming.rows)[1][2],null);
assert.equal(c.upcomingDayRows(upcoming,upcoming.rows)[0][2],2);
// V6.83: strict A/B selected pair, no fresh status for unbound/old/contradictory evidence.
const q={market:'match_winner',period:'match',phase:'prematch',checkedAt:'2026-12-16T14:30:00Z',provider:'Example',source:'https://example.invalid/quote',sameBookmaker:true,sides:[{bookmaker:'Book',price:1.9},{bookmaker:'Book',price:2.1}]};
const priced={...scheduled,prices:[1.9,2.1],priceInfo:q};
assert.equal(c.oddsPairReason(priced,now),'fresh');
assert.equal(c.oddsPairReason({...priced,priceInfo:{...q,checkedAt:'2026-12-16T14:00:00Z'}},now),'fresh');
assert.equal(c.oddsPairReason({...priced,priceInfo:{...q,checkedAt:'2026-12-16T13:59:59Z'}},now),'expired_quote');
for(const [patch,reason] of [
 [{priceInfo:null},'no_selected_quote'],[{sourceConflicts:['x']},'fixture_conflict'],[{time:'22:00'},'invalid_kickoff'],[{aId:'-1'},'identity_mismatch'],
 [{prices:[1.9,null]},'invalid_price_pair'],[{priceInfo:{...q,market:'sets'}},'wrong_market'],[{priceInfo:{...q,sameBookmaker:false}},'bookmaker_missing'],
 [{priceInfo:{...q,sides:[q.sides[0],{bookmaker:'Other',price:2.1}]}},'bookmaker_missing'],[{priceInfo:{...q,sides:[q.sides[0],{bookmaker:'Book',price:2.2}]}},'quote_conflict'],
 [{priceInfo:{...q,source:'javascript:alert(1)'}},'source_missing'],[{priceInfo:{...q,checkedAt:'2026-12-16T15:01:00Z'}},'invalid_observation_time'],
 [{priceInfo:{...q,phase:'close'}},'historical_quote'],[{priceInfo:{...q,phase:'unknown'}},'phase_mismatch'],[{priceInfo:{...q,phase:'live'}},'phase_mismatch'],
 [{priceInfo:{...q,rowBinding:{id:'other',aId:priced.aId,bId:priced.bId,start:priced.start}}},'identity_mismatch']
])assert.equal(c.oddsPairReason({...priced,...patch},now),reason);
assert.equal(c.oddsPairReason({...priced,priceInfo:{...q,rowBinding:{id:priced.id,aId:priced.aId,bId:priced.bId,start:priced.start,provider:priced.provider}}},now),'fresh');
assert.equal(c.oddsPairReason({...priced,status:'live',start:'2026-12-16T14:00:00Z',time:'21:00',priceInfo:{...q,phase:'live',period:'match-inplay'}},now),'fresh');
const oddsRows=[priced,{...priced,id:'2',priceInfo:null},{...priced,id:'3',competition:'Unmapped'},{...priced,id:'4',status:'completed'},{...priced,id:'5'},{...priced,id:'5',status:'completed'},{...priced,id:null}];
const oddsReport=[{date:priced.date,kind:'loaded',rows:oddsRows},{date:'2026-12-17',kind:'missing',rows:[]}];
const oi=c.oddsInventory(oddsReport,c.auditInventory(oddsRows,targets),targets,now),os=c.oddsSummary(oi.rows);
assert.equal(os.n,3);assert.equal(os.fresh,2);assert.equal(os.additional,1);assert.equal(oi.conflicts,1);assert.equal(oi.missing,1);
assert.equal(c.oddsSelection(oi.rows,'unmapped').length,1);assert.equal(c.oddsSelection(oi.rows,'all','','all','gap').length,1);
assert.equal(c.oddsSummary([]).percent,null);assert.equal(c.oddsDayValues(oi,oi.rows)[1][2],null);
assert.equal(c.oddsGroups(oi.rows,x=>x.m.provider)[0].fresh,2);
// V6.84: retained historical results, explicit season labels, provider isolation.
const past={...a,competition:'Bundesliga',date:'2026-12-15',start:'2026-12-15T12:00:00Z',status:'completed',score:[3,0],winner:1,periodScores:[[25,25,25],[20,20,20]]};
assert.equal(c.historyResultState(past,now),'sets_complete');
assert.equal(c.historyResultState({...past,periodScores:null},now),'final_only');
assert.equal(c.historyResultState({...past,winner:2},now),'result_review');
assert.equal(c.historyResultState({...past,aId:'-1'},now),'identity_review');
assert.equal(c.historyResultState({...past,time:'20:00'},now),'time_review');
assert.equal(c.historyResultState({...past,discipline:'beach'},now),'format_review');
assert.equal(c.historyResultState({...past,sourceConflicts:['x']},now),'conflict');
assert.equal(c.historyResultState({...past,status:'scheduled'},now),'not_completed');
const historyRows=[past,past,{...past,id:'h2',provider:'Other'},{...past,id:'h3',season:'unknown',periodScores:null},{...past,id:'h4',season:'2025/26',winner:2},{...past,id:'h5',competition:'Other'},{...past,id:'h6'},{...past,id:'h6',winner:2},{...past,id:null},{...past,id:'h7',status:'scheduled'}];
const hi=c.historyInventory([{date:past.date,kind:'loaded',partial:true,rows:historyRows},{date:'2026-12-14',kind:'missing',rows:[]},{date:a.date,kind:'loaded',rows:[a]}],targets,now);
assert.equal(hi.days.length,2);assert.equal(hi.raw,historyRows.length);assert.equal(hi.inventory.duplicates,1);assert.equal(hi.inventory.conflicts,1);assert.equal(hi.inventory.missing,1);assert.equal(hi.inventory.unmatched,1);
const hs=c.historySummary(hi.rows);assert.equal(hs.n,5);assert.equal(hs.completed,4);assert.equal(hs.finals,3);assert.equal(hs.sets,2);assert.equal(hs.review,1);assert.equal(hs.unknown,1);assert.equal(hs.finalPct,75);assert.equal(hs.setPct,50);
assert.equal(c.historyGroups(hi.rows).length,4);assert.equal(c.historySelection(hi.rows,'all','','unknown').length,1);assert.equal(c.historySelection(hi.rows,'all','Other').length,1);assert.equal(c.historyDetail(hi.rows,'review').length,1);
assert.equal(c.historySummary([]).finalPct,null);assert.equal(c.historyDayValues(hi,hi.rows)[0][2],null);assert.equal(c.historyDayValues(hi,hi.rows)[1][3],5);
assert.equal(c.historySelection(hi.rows,'all','','all','',hi.rows[0].key).every(x=>x.key===hi.rows[0].key),true);
const rows=report.reduce((n,d)=>n+d.rows.length,0);
assert(rows<=50000,'retained test range exceeds web audit limit');
const retained=c.mappingInventory(report,snapshot.targets,Date.now());
const priority=c.priorityReadiness(snapshot.targets,[],retained);
assert.equal(priority.length,33);
assert(retained.groups.every(g=>g.providerSeasonId===null));
const historical=c.historyInventory(report,snapshot.targets,Date.now()),historySummary=c.historySummary(historical.rows);
assert.equal(historySummary.completed,historySummary.finals+historySummary.review);
assert(historySummary.sets<=historySummary.finals);
assert.equal(c.historyGroups(historical.rows).reduce((n,g)=>n+g.n,0),historySummary.n);
console.log('VOLLEYBALL_HISTORY_V684 '+JSON.stringify({days:historical.days.length,loaded:historical.days.filter(d=>d.kind==='loaded').length,raw:historical.raw,matched:historySummary.n,completed:historySummary.completed,finals:historySummary.finals,sets:historySummary.sets,unknownSeason:historySummary.unknown,groups:c.historyGroups(historical.rows).length,officialSeasonCoverage:null}));
console.log('VOLLEYBALL_MAPPING_V680 '+JSON.stringify({days:report.length,rows,groups:retained.groups.length,priorityAWithNameLeads:priority.filter(p=>p.providers.length).length,priorityAWithNativeLeads:priority.filter(p=>p.ids.length).length,priorityAWithSeasonLabels:priority.filter(p=>p.labels.length).length,productionValidated:null}));
