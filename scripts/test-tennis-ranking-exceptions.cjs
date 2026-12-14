// Run: node scripts/test-tennis-ranking-exceptions.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const context={window:{}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/rankings-view.js'),'utf8'),context);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/ranking-analytics.js'),'utf8'),context);
const {load}=context.window.RallybookRankings;
const a='https://example.test/a/',b='https://example.test/b/',c='https://example.test/c/';
const bios=Object.fromEntries([a,b,c].map((url,i)=>[url,{id:String(i),tour:'men',name:'Player '+i}]));
const dates=['2026-11-30','2026-12-07'];
async function run({partial=false,missing=false,provider='TennisExplorer',omitPriorPlayer=false,currentRank}={}){
 const publications={[dates[0]]:{path:'prior',positiveOnly:false},...(missing?{}:{[dates[1]]:{path:'current',positiveOnly:partial}})};
 const manifest={weeks:dates,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{publications,expected:dates,players:omitPriorPlayer?[b,c]:[a,b,c],calendarVerified:true,source:'https://example.test'}}};
 const docs={'ranking-history.json':manifest,'ranking-bios.json.gz':bios,prior:{complete:true,date:dates[0],provider:'TennisExplorer',players:{[a]:{rank:123},[b]:{rank:234}}},current:{complete:true,date:dates[1],provider,positiveOnly:partial,players:{[b]:{rank:200},...(currentRank===undefined?{}:{[a]:{rank:currentRank}})}}};
 return (await load(async p=>docs[p],{type:'men-singles',week:dates[1]})).data;
}
(async()=>{let d=await run();assert.equal(d.players.filter(p=>p.verifiedDropout).length,1);assert.equal(d.players.filter(p=>p.rankStatus==='unranked').length,2);assert.equal(d.players.find(p=>p.url===a).previousRank,123);d=await run({partial:true});assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);assert.equal(d.rankingCoverage[0].comparisonIssues.includes('current-positive-only'),true);assert.equal(d.players.filter(p=>p.rankStatus==='unranked').length,0);assert.equal(d.rankingCoverage[0].dropoutsVerified,false);d=await run({missing:true});assert.equal(d.rankingCoverage[0].dropoutsVerified,false);assert.equal(d.rankingCoverage[0].comparisonIssues.includes('current-unverified'),true);assert.equal(d.rankingCoverage[0].expectedCurrentDate,dates[1]);assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);d=await run({provider:'Other'});assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);assert.equal(d.rankingCoverage[0].comparisonIssues.includes('provider-mismatch'),true);assert.equal(d.rankingCoverage[0].currentProvider,'Other');d=await run({omitPriorPlayer:true});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,true);d=await run({currentRank:0});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,true);d=await run({currentRank:-1});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,false);assert.equal(d.players.find(p=>p.url===a).rankStatus,'unknown');assert.equal(d.rankingCoverage[0].dropoutsVerified,false);d=await run({currentRank:'123'});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,false);await testEntries();await testAllTypes();await testPublicationMetadata();await testManifestProvider();await testDisplayWindow();await testPositiveOnlyHistory();await testPositiveOnlyProfileDisplay();await testAnalyticsIntegration();testProfileEvidence();testExceptionCoverage();console.log('Ranking exception tests passed')})().catch(e=>{console.error(e);process.exitCode=1});
async function testEntries(){
 const old='2026-11-23',weeks=[old,...dates];
 const manifest={weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{publications:{[old]:{path:'older'},[dates[0]]:{path:'prior'},[dates[1]]:{path:'current'}},expected:weeks,players:[a,b,c],calendarVerified:true}}};
 const docs={'ranking-history.json':manifest,'ranking-bios.json.gz':bios,older:{complete:true,date:old,provider:'TennisExplorer',players:{[a]:{rank:310}}},prior:{complete:true,date:dates[0],provider:'TennisExplorer',players:{[b]:{rank:200}}},current:{complete:true,date:dates[1],provider:'TennisExplorer',players:{[a]:{rank:250},[b]:{rank:190},[c]:{rank:500}}}};
 const run=async()=> (await load(async p=>docs[p],{type:'men-singles',week:dates[1],view:'entries'})).data;
 let d=await run();assert.equal(d.players.filter(p=>p.verifiedEntry).length,2);assert.equal(d.players.find(p=>p.url===a).entryStatus,'returned');assert.equal(d.players.find(p=>p.url===a).lastPriorRank,310);assert.equal(d.players.find(p=>p.url===c).entryStatus,'first-observed');
 const original=docs.older;
 docs.older={...original,date:dates[0]};d=await run();assert.equal(d.players.find(p=>p.url===a).entryStatus,'history-incomplete');
 docs.older={...original,complete:false,positiveOnly:true};d=await run();assert.equal(d.players.find(p=>p.url===a).entryStatus,'returned');assert.equal(d.players.find(p=>p.url===c).entryStatus,'history-incomplete');
 delete docs.older;d=await run();assert.equal(d.players.find(p=>p.url===a).entryStatus,'history-incomplete');assert.equal(d.players.find(p=>p.url===c).entryStatus,'history-incomplete');
 docs.prior.positiveOnly=true;d=await run();assert.equal(d.players.filter(p=>p.verifiedEntry).length,0);
}

async function testAllTypes(){
 const keys=['men-singles','women-singles','men-doubles','women-doubles'];
 const types={},bio={},docs={};
 for(const key of keys){
  const tour=key.split('-')[0],a=key+'/out',b=key+'/in',c=key+'/outside';
  for(const url of [a,b,c])bio[url]={id:url,name:url,tour};
  const publications={};
  for(const [i,day] of dates.entries()){
   const path=key+'/'+day;publications[day]={path,count:2};
   docs[path]={date:day,complete:true,provider:'TennisExplorer',players:{[i?b:a]:{rank:100},[c]:{rank:200}}};
  }
  types[key]={publications,expected:dates,players:[a,b,c],calendarVerified:true};
 }
 docs['ranking-history.json']={weeks:dates,months:['2026-12'],today:'2026-12-13',year:2026,types,mixedPlayers:['men-doubles/out','men-doubles/in','women-doubles/out','women-doubles/in']};
 docs['ranking-bios.json.gz']=bio;
 for(const type of [...keys,'mixed']){
  const d=(await load(async p=>docs[p],{type,week:dates[1],view:'entries'})).data;
  const expected=type==='mixed'?2:1;
  assert.equal(d.players.filter(p=>p.verifiedEntry).length,expected,type+' entries');
  assert.equal(d.players.filter(p=>p.verifiedDropout).length,expected,type+' dropouts');
  assert.equal(d.players.length,type==='mixed'?4:3,type+' roster');
 }
 const path='men-singles/'+dates[1];docs[path].complete=false;
 let d=(await load(async p=>docs[p],{type:'men-singles',week:dates[1]})).data;
 assert.equal(d.rankingCoverage[0].dropoutsVerified,false);
 docs[path].complete=true;docs[path].date=dates[0];
 d=(await load(async p=>docs[p],{type:'men-singles',week:dates[1]})).data;
 assert.equal(d.rankingCoverage[0].dropoutsVerified,false);
}

async function testPublicationMetadata(){
 const {publicationStatus}=context.window.RallybookRankings;
 const day=dates[1],entry={date:day,provider:'A',count:1};
 const pub={date:day,provider:'A',complete:true,players:{[a]:{rank:1}}};
 assert.equal(publicationStatus(entry,pub,day),'complete');
 assert.equal(publicationStatus(entry,{...pub,provider:'B'},day),'invalid');
 assert.equal(publicationStatus({...entry,date:dates[0]},pub,day),'invalid');
 assert.equal(publicationStatus(entry,{...pub,players:{}},day),'invalid');
 assert.equal(publicationStatus(entry,{...pub,players:{[a]:{rank:-1}}},day),'invalid');
}

async function testAnalyticsIntegration(){
 const {analyze,archiveProfiles,csv}=context.window.RallybookRankingAnalytics;
 const weeks=['2026-11-16','2026-11-23','2026-11-30','2026-12-07'];
 const docs={'ranking-bios.json.gz':bios};
 const publications=Object.fromEntries(weeks.map(day=>[day,{path:day}]));
 docs['ranking-history.json']={weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{expected:weeks,calendarVerified:true,publications,players:[a,b,c]}}};
 for(const [i,day] of weeks.entries())docs[day]={date:day,complete:true,provider:i===0?'A':'B',players:i===0||i===3?{[a]:{rank:10}}:{}};
 const get=async p=>docs[p],options={type:'men-singles',week:weeks.at(-1),limit:4};
 let rows=await analyze(get,options),profiles=await archiveProfiles(get,{...options,players:[{url:a,tour:'men'}]});
 assert.equal(rows.at(-1).entries,1);assert.equal(rows.at(-1).returns,0);assert.equal(profiles.get(a).returnCount,0);
 docs[weeks[0]].provider='B';
 rows=await analyze(get,options);profiles=await archiveProfiles(get,{...options,players:[{url:a,tour:'men'}]});
 assert.equal(rows.at(-1).returns,1);assert.equal(profiles.get(a).returnCount,1);
 const list=(await load(get,{...options,view:'entries'})).data;
 assert.equal(list.players.find(p=>p.url===a).entryStatus,'returned');assert.equal(list.players.filter(p=>p.verifiedEntry).length,rows.at(-1).entries+rows.at(-1).returns);
 docs[weeks[3]].players={[a]:{rank:-1}};
 rows=await analyze(get,options);profiles=await archiveProfiles(get,{...options,players:[{url:a,tour:'men'}]});
 assert.equal(rows.at(-1).verified,false);assert.equal(rows.at(-1).returns,null);assert.equal(profiles.get(a).unrankedStreak,null);
 const exported=csv([['ชื่อ','ค่า'],['=1+1','ข้อความ, ทดสอบ']]);
 assert.equal(exported.charCodeAt(0),0xFEFF);assert.equal(exported.includes("'=1+1"),true);assert.equal(exported.includes('"ข้อความ, ทดสอบ"'),true);
}

function testProfileEvidence(){
 const c={window:{RallybookHubCore:{esc:String},RallybookHistoryControls:{}},URLSearchParams,location:{search:''}};
 vm.createContext(c);
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/players-directory.js'),'utf8'),c);
 const {categoryEvidenceBio,applyProfileSupplement}=c.window.RallybookPlayersDirectory;
 const p={url:'https://example.test/a/',name:'José Test'},r={source:p.url,name:'Test Jose',category:'men',distinctDates:2},m={source:p.url,name:p.name,category:'women',distinctEvents:2};
 const data={rankingArchiveCategoryEvidence:{[p.url]:r},competitionCategoryEvidence:{[p.url]:m}};
 assert.equal(categoryEvidenceBio(null,p,null).length,0);
 assert.equal(categoryEvidenceBio({}, {name:'A'},null).length,0);
 assert.equal(categoryEvidenceBio(data,p,null)[0][1].includes('ขัดแย้ง'),true);
 assert.equal(categoryEvidenceBio({...data,competitionCategoryEvidence:{[p.url]:{...m,name:'Other'}}},p,null)[0][1].includes('ชาย'),true);
 assert.equal(categoryEvidenceBio({rankingArchiveCategoryEvidence:{[p.url]:{...r,distinctDates:1}}},p,null).length,0);
 assert.equal(categoryEvidenceBio(data,p,'women').length,0);
 assert.equal(applyProfileSupplement(null,{name:'A'}).used.length,0);
}

function testExceptionCoverage(){
 const c={window:{RallybookHubCore:{esc:String},RallybookHistoryControls:{}},URLSearchParams,location:{search:''}};
 vm.createContext(c);
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/players-directory.js'),'utf8'),c);
 const {exceptionCoverageStats,exceptionCoverageHTML,physicalFocusHTML}=c.window.RallybookPlayersDirectory;
 const good={country:'TH',birthDate:'2000-02-29',heightCm:180,weightKg:75,hand:'right',photo:'portraits/a.jpg'};
 const bad={...good,birthDate:'2001-02-29',heightCm:999,weightKg:1,country:'unknown',photo:'/portraits/unknown.svg'};
 const stats=exceptionCoverageStats([good,bad],'2026-12-14');
 assert.equal(stats.completeFive,1);assert.equal(stats.completeSix,1);assert.equal(stats.target,2);
 for(const k of ['birthDate','heightCm','weightKg','country','photo'])assert.equal(stats.counts[k],1);
 assert.equal(exceptionCoverageStats([{...good,photo:null}]).completeFive,1);
 assert.equal(exceptionCoverageStats([{...good,birthDate:'2099-01-01'}],'2026-12-14').completeFive,0);
 assert.equal(exceptionCoverageHTML([good,bad],null,'partial',true).includes('ยืนยันได้บางประเภทเท่านั้น'),true);
 assert.equal(exceptionCoverageHTML([],null,'unknown',true).includes('ไม่สรุปจำนวนเป็นศูนย์'),true);
 assert.equal(exceptionCoverageHTML([],null,'unknown',true).includes('<td>0</td>'),false);
 const queue={physicalFocus:{selectedProfiles:4,selectedMissingFields:{heightCm:4,weightKg:3},attemptedMissingFields:{heightCm:2,weightKg:0},newlyAvailableAmongAttempted:{heightCm:1,weightKg:0}}};
 assert.equal(physicalFocusHTML(queue).includes('50.00%'),true);
 assert.equal(physicalFocusHTML(queue).includes('NaN'),false);
 queue.physicalFocus.newlyAvailableAmongAttempted.heightCm=5;
 assert.equal(physicalFocusHTML(queue).includes('250.00%'),false);
}

async function testManifestProvider(){
 const {analyze}=context.window.RallybookRankingAnalytics;
 const weeks=['2026-11-23',...dates],pubs=Object.fromEntries(weeks.map(d=>[d,{path:d,provider:'Other',date:d}]));
 const docs={'ranking-bios.json.gz':bios,'ranking-history.json':{weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{expected:weeks,publications:pubs,calendarVerified:true,players:[a,b,c]}}}};
 docs[weeks[0]]={date:weeks[0],complete:true,players:{[a]:{rank:310}}};
 docs[weeks[1]]={date:weeks[1],complete:true,players:{[b]:{rank:200}}};
 docs[weeks[2]]={date:weeks[2],complete:true,players:{[a]:{rank:100}}};
 const get=async p=>docs[p],options={type:'men-singles',week:weeks[2],view:'entries',limit:3};
 let list=(await load(get,options)).data,trend=(await analyze(get,options)).at(-1);
 assert.equal(list.players.find(p=>p.url===a).entryStatus,'returned');
 assert.equal(trend.returns,1);assert.equal(list.rankingCoverage[0].dropoutsVerified,true);
 pubs[weeks[2]].provider='Different';
 list=(await load(get,options)).data;trend=(await analyze(get,options)).at(-1);
 assert.equal(list.rankingCoverage[0].dropoutsVerified,false);
 assert.equal(list.rankingCoverage[0].comparisonIssues.includes('provider-mismatch'),true);
 assert.equal(list.players.some(p=>p.verifiedDropout||p.verifiedEntry),false);
 assert.equal(trend.verified,false);assert.equal(trend.out,null);
 pubs[weeks[2]].provider='Other';pubs[weeks[0]].provider='Different';
 list=(await load(get,options)).data;
 assert.equal(list.players.find(p=>p.url===a).entryStatus,'history-incomplete');
 docs[weeks[2]].provider='Different';
 list=(await load(get,options)).data;
 assert.equal(list.rankingCoverage[0].currentStatus,'invalid');
}

async function testDisplayWindow(){
 const {analyze}=context.window.RallybookRankingAnalytics;
 const weeks=['2026-11-09','2026-11-16','2026-11-23','2026-11-30','2026-12-07'];
 const pubs=Object.fromEntries(weeks.map(d=>[d,{path:d,provider:'A',date:d}]));
 const docs={'ranking-bios.json.gz':bios,'ranking-history.json':{weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{expected:weeks,publications:pubs,calendarVerified:true,players:[a,b,c]}}}};
 for(const [i,d] of weeks.entries())docs[d]={date:d,complete:true,players:i===0||i===4?{[a]:{rank:100}}:{[b]:{rank:200}}};
 const get=async p=>docs[p],opts={type:'men-singles',week:weeks.at(-1)};
 const all=await analyze(get,{...opts,limit:5});
 let progress=[];
 const last=await analyze(get,{...opts,limit:1,onProgress:(n,total)=>progress.push([n,total])});
 assert.equal(last.length,1);assert.equal(last[0].returns,1);assert.equal(last[0].entries,0);
 assert.equal(JSON.stringify(last[0]),JSON.stringify(all.at(-1)));
 assert.equal(progress.at(-1).join('/'),'5/5');
 const short=await analyze(get,{...opts,limit:2});
 assert.equal(JSON.stringify(short),JSON.stringify(all.slice(-2)));
 pubs[weeks[0]].provider='B';
 assert.equal((await analyze(get,{...opts,limit:1}))[0].entries,1);
 pubs[weeks[0]].provider='A';docs[weeks[0]].complete=false;
 assert.equal((await analyze(get,{...opts,limit:1}))[0].returns,0);
}

async function testPositiveOnlyHistory(){
 const {analyze,archiveProfiles}=context.window.RallybookRankingAnalytics;
 const weeks=['2026-11-23','2026-11-30','2026-12-07'];
 const pubs=Object.fromEntries(weeks.map(d=>[d,{path:d,provider:'A',date:d}]));
 const docs={'ranking-bios.json.gz':bios,'ranking-history.json':{weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{expected:weeks,publications:pubs,calendarVerified:true,players:[a,b,c]}}}};
 docs[weeks[0]]={date:weeks[0],complete:false,positiveOnly:true,players:{[a]:{rank:310}}};
 docs[weeks[1]]={date:weeks[1],complete:true,players:{[b]:{rank:200}}};
 docs[weeks[2]]={date:weeks[2],complete:true,players:{[a]:{rank:100}}};
 const get=async p=>docs[p],opts={type:'men-singles',week:weeks.at(-1),limit:3};
 let rows=await analyze(get,opts);
 assert.equal(rows[0].out,null);assert.equal(rows[1].out,null);
 assert.equal(rows[2].out,1);assert.equal(rows[2].returns,1);assert.equal(rows[2].entries,0);
 assert.equal((await analyze(get,{...opts,limit:1}))[0].returns,1);
 assert.equal((await archiveProfiles(get,{...opts,players:[{url:a,tour:'men'}]})).get(a).returnCount,1);
 assert.equal((await load(get,{...opts,view:'entries'})).data.players.find(p=>p.url===a).entryStatus,'returned');
 pubs[weeks[0]].provider='B';rows=await analyze(get,opts);
 assert.equal(rows[2].returns,0);assert.equal(rows[2].entries,1);
 pubs[weeks[0]].provider='A';docs[weeks[0]].date=weeks[1];
 assert.equal((await analyze(get,opts))[2].returns,0);
}

async function testPositiveOnlyProfileDisplay(){
 const {analyze,archiveProfiles,rankChart}=context.window.RallybookRankingAnalytics;
 const weeks=['2026-11-23','2026-11-30','2026-12-07'];
 const pubs=Object.fromEntries(weeks.map(d=>[d,{path:d,provider:'A',date:d}]));
 const docs={'ranking-bios.json.gz':bios,'ranking-history.json':{weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{expected:weeks,publications:pubs,calendarVerified:true,players:[a,b,c]}}}};
 docs[weeks[0]]={date:weeks[0],complete:true,players:{[a]:{rank:310}}};
 docs[weeks[1]]={date:weeks[1],complete:false,positiveOnly:true,players:{[a]:{rank:100}}};
 docs[weeks[2]]={date:weeks[2],complete:true,players:{[a]:{rank:200}}};
 const get=async p=>docs[p],opts={type:'men-singles',week:weeks.at(-1),limit:3,source:a,tour:'men'};
 const rows=await analyze(get,opts),partial=rows[1].current[0];
 assert.equal(partial.rank,100);assert.equal(partial.date,weeks[1]);assert.equal(partial.known,false);assert.equal(partial.positiveOnly,true);
 assert.equal(rows[1].out,null);assert.equal(rows[2].out,null);
 const absent=await analyze(get,{...opts,source:b});assert.equal(absent[1].current[0].rank,null);assert.equal(absent[1].current[0].positiveOnly,false);
 const chart=rankChart(rows);assert.equal(chart.includes('#b45309'),true);assert.equal(chart.includes('<line '),false);
 const profiles=await archiveProfiles(get,{...opts,players:[{url:a,tour:'men'},{url:b,tour:'men'}]});
 assert.equal(profiles.get(a).archiveBestRank,100);assert.equal(profiles.get(a).archiveBestDate,weeks[1]);assert.equal(profiles.get(a).knownWeeks,2);assert.equal(profiles.get(a).missingWeeks,1);
 assert.equal(profiles.get(b).rankHistoryStatus,'unknown');
 const only=await archiveProfiles(get,{...opts,week:weeks[1],players:[{url:a,tour:'men'}]});
 assert.equal(only.get(a).lastRank,100);assert.equal(only.get(a).unrankedStreak,null);
 delete pubs[weeks[0]];const partialOnly=await archiveProfiles(get,{...opts,week:weeks[1],players:[{url:a,tour:'men'}]});
 assert.equal(partialOnly.get(a).rankHistoryStatus,'observed');assert.equal(partialOnly.get(a).knownWeeks,0);assert.equal(partialOnly.get(a).dropCount,null);
}
