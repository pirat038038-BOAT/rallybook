// Run: node tests/score-simulation.cjs
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const js=fs.readFileSync(path.join(__dirname,"../dist/score-simulation.js"),"utf8");
const sandbox={TextDecoder,TextEncoder,Blob,console,crypto:require('node:crypto').webcrypto,btoa,atob};
vm.createContext(sandbox);
vm.runInContext(js.slice(0,js.indexOf("let importGeneration=0;"))+
";globalThis.api={defaults,checkData,metrics,settle,mapWorkbook,testDefault,reconcileWorkbook,snapshotSheets,encodeSnapshotCsv,decodeSnapshotCsv,snapshotXlsx,unzip,librarySummary,libraryCompare,loadLibrary,saveLibrary,actualAnalysis,actualRecordValid,loadActualLog,saveActualLog,fixturePath,fixtureIndexPath,fixtureDayInfo,normalizeFixtures,fixtureBindingValid,multiMatchAnalysis,multiArchive,parseMultiArchive,actualChartSeries,privatePayload,validatePrivatePayload,encryptPrivateBackup,decryptPrivateBackup,restorePrivatePayload,accountCents,validateAccounts,loadAccounts,saveAccounts,addScoreEntry,confirmRealEntry,accountSummary,accountReport,accountPeriodKey,transferAccounts,accountTransfers,portfolioReport,reconcileAccount,scoreLedgerAudit,scoreFormula,advancedGenerate,advancedScoreRows,advancedSettle,advancedCalculate,periodConfig,periodScopes,periodScore,periodGenerate,periodCalculate,liveSnapshot,liveScenarioCheck,liveAppliedScore,modelReturn,advanceObservation,billObservation,makePeriodTemplate,parsePeriodTemplate,validatePeriodLibrary,readPeriodLibrary,writePeriodLibrary,appendPeriodLibrary,removePeriodLibrary,periodLibrarySearch,periodRulesAudit,setScoreState,periodReviewedRows,periodRuleOptions,periodChartData,periodMarketBreakdown,periodFixtureIdentity,periodActualReview,validateMpReviewRecord,validateMpReviewHistory,loadMpReviewHistory,saveMpReviewHistory,addMpReviewHistory,privateStores,accountV4Record,accountScoreReview,accountScoreSport,accountBillActuals,confirmRealBills,accountBillComparison,comparisonChartData,reviewComparisonSeries,billComparisonSeries,ledgerEvidenceSummary,scoreDbCounts,scoreDbCapture,scoreDbRecord,verifyScoreDbRecord,prepareScoreDbRestore,restoreScoreDbRecord,scoreIndexRows,scoreIndexFilter,scoreIndexMatches,scoreIndexPlan};",sandbox);
const {defaults,checkData,metrics,settle,mapWorkbook,testDefault,reconcileWorkbook}=sandbox.api;
let d=defaults();checkData(d);
for(const t of testDefault)assert.ok(Math.abs(settle(...t.slice(0,7)).net-t[7])<1e-7);
assert.equal(d.scenarios.length*d.bets.length,240);
assert.equal(metrics([1,1,0,0,2,99,99,0,0,0,0],d.config).x,1);
d.config[2]="Units won";assert.equal(metrics([1,21,15,19,21,99,99,0,0,0,0],d.config).x,1);
assert.equal(settle("AH","A",-.25,1,1,1.95,1000).outcome,"HALF LOSS");
assert.equal(settle("OU","Under",2.25,1,1,1.95,900).outcome,"HALF WIN");
d.bets[0][2]="Invalid";assert.throws(()=>checkData(d));d=defaults();
const sheets=Object.fromEntries(["START","CONFIG","BETS","SCENARIOS","ENGINE","RESULTS","RULES","TEST_CASES"].map(n=>[n,{}]));
const put=(name,r,arr)=>arr.forEach((value,i)=>sheets[name][String.fromCharCode(65+i)+r]={value});
const header={
BETS:["Bill ID","Market","Pick","Line","Odds","Stake","Period","Enabled","Description","P/L min","P/L max","Notes"],
SCENARIOS:["No.","Scenario","P1 A","P1 B","P2 A","P2 B","P3 A","P3 B","P4 A","P4 B","P5 A","P5 B","Points A","Points B","Units A","Units B","Metric A","Metric B","Total"],
ENGINE:["Scenario","Bill","Market","Pick","Line","Odds","Stake","Metric A","Metric B","Diff","Component 1","Component 2","P/L 1","P/L 2","Net P/L","Outcome"],
RESULTS:["No.","Score"],RULES:["Sport","Phases","Metric","Common periods","Example markets","Important settlement notes"],TEST_CASES:["Market","Pick","Line","Score A","Score B","Odds","Stake","Expected P/L"]};
for(const [name,h] of Object.entries(header))put(name,["SCENARIOS","RESULTS"].includes(name)?4:3,h);
["Sport","Competition rule","Score metric","Phases to include","Period label","Starting bankroll","Scenario count","Settlement scope"].forEach((k,i)=>put("CONFIG",i+3,[k,d.config[i]]));
put("RESULTS",4,["No.","Score",...d.bets.map(b=>b[0]),"Net P/L","Status"]);
d.bets.forEach((b,i)=>put("BETS",i+4,[...b.slice(0,9),"","",b[9]]));
d.scenarios.forEach((s,i)=>put("SCENARIOS",i+5,[s[0],"",...s.slice(1)]));
d.rules.forEach((s,i)=>put("RULES",i+4,s));
d.tests.forEach((s,i)=>put("TEST_CASES",i+4,s));
const mapped=mapWorkbook(sheets);assert.equal(mapped.bets.length,8);assert.equal(mapped.scenarios.length,30);assert.equal(mapped.tests.length,12);
assert.equal(JSON.stringify(mapped.config),JSON.stringify(d.config));
assert.equal(JSON.stringify(mapped.scenarios),JSON.stringify(d.scenarios));
// Independent workbook cache reference rows for four basic score patterns.
const patterns=[
[-1000,1100,360,448,-500,656,-1000,855,919],
[900,-500,360,-700,950,-400,-1000,855,465],
[-1000,-500,-1000,448,-1000,656,-1000,855,-2541],
[-1000,1100,360,448,-500,656,-1000,427.5,491.5]];
patterns.forEach((a,i)=>{
 a.slice(0,8).forEach((v,j)=>{sheets.ENGINE["O"+(4+i*8+j)]={value:v};sheets.RESULTS[String.fromCharCode(67+j)+(5+i)]={value:v};});
 sheets.RESULTS["K"+(5+i)]={value:a[8]};
});
let audit=reconcileWorkbook(sheets,mapped);
assert.equal(audit.groups.ENGINE.match,32);
assert.equal(audit.groups.ENGINE.different,0);
assert.equal(audit.groups.ENGINE.missing,208);
assert.equal(audit.tests.filter(t=>t.pass).length,12);
sheets.ENGINE.O4.value=999;
audit=reconcileWorkbook(sheets,mapped);
assert.equal(audit.groups.ENGINE.different,1);
assert.ok(audit.issues.some(x=>x[0]==="ENGINE"&&x[1]==="O4"));
sheets.BETS.E4.formula="1+1";assert.throws(()=>mapWorkbook(sheets),/สูตร/);
delete sheets.BETS.E4.formula;sheets.SCENARIOS.C5.value=-1;assert.throws(()=>mapWorkbook(sheets));
console.log("12 reference cases + validation, metrics, workbook mapping: PASS");
// Eight-sheet snapshot round trip and CSV validation.
const a=sandbox.api;const snapshot=a.snapshotSheets(a.defaults());const csv=a.encodeSnapshotCsv(snapshot);const imported=a.mapWorkbook(a.decodeSnapshotCsv(csv));assert.equal(JSON.stringify(imported),JSON.stringify(a.defaults()));assert.equal(a.reconcileWorkbook(snapshot,imported).issues.length,0);assert.throws(()=>a.decodeSnapshotCsv(csv+'\r\n"START","A1","123"'));assert.throws(()=>a.decodeSnapshotCsv("invalid"));const sample=a.defaults();sample.bets[0][9]='ไทย, "quote"\n=not a formula';assert.equal(a.mapWorkbook(a.decodeSnapshotCsv(a.encodeSnapshotCsv(a.snapshotSheets(sample)))).bets[0][9],sample.bets[0][9]);
(async()=>{const blob=a.snapshotXlsx(snapshot);const get=await a.unzip(blob);const wb=new TextDecoder().decode(await get("xl/workbook.xml"));for(const name of ["START","CONFIG","BETS","SCENARIOS","ENGINE","RESULTS","RULES","TEST_CASES"])assert.ok(wb.includes('name="'+name+'"'));const eng=new TextDecoder().decode(await get("xl/worksheets/sheet5.xml"));assert.equal((eng.match(/<row r="/g)||[]).length,242);assert.ok(!eng.includes("<f>"));console.log("CSV roundtrip and XLSX archive inspection: PASS");})().catch(e=>{console.error(e);process.exitCode=1;});

// Local library persistence and safe scenario comparison.
const mem={value:null,getItem(){return this.value;},setItem(key,value){this.value=value;}};
const one=a.defaults(),two=a.defaults();const stamp="2026-12-03T00:00:00Z";const entry={id:"one",name:"Example",note:"",created:stamp,updated:stamp,data:one};
assert.equal(a.loadLibrary(mem).items.length,0);a.saveLibrary(mem,{version:1,items:[entry]});assert.equal(JSON.stringify(a.loadLibrary(mem).items[0].data),JSON.stringify(one));
assert.equal(a.librarySummary(one).best,1014);assert.equal(a.librarySummary(one).worst,-2968.5);assert.equal(a.libraryCompare(one,two).rows[0][5],0);two.scenarios[0][1]=1;assert.equal(a.libraryCompare(one,two).rows[0][5],null);two.config[4]="HT";assert.equal(a.libraryCompare(one,two).compatible,false);assert.ok(a.libraryCompare(one,two).rows.every(r=>r[5]===null));
assert.throws(()=>a.saveLibrary(mem,{version:1,items:[entry,entry]}));assert.equal(a.loadLibrary(mem).items.length,1);assert.throws(()=>a.saveLibrary(mem,{version:1,items:Array.from({length:51},(_,i)=>({...entry,id:String(i)}))}));console.log("Local library validation, persistence and comparison: PASS");

// Score Real is a retrospective review, with immutable copied plan and explicit scope.
const real=a.defaults(), review=a.actualAnalysis(real,[0,0,0,0],true);
assert.equal(review.score,"0:0");assert.equal(review.net,919);assert.equal(review.bills.length,8);assert.equal(review.comparisons.length,30);assert.equal(JSON.stringify(review.exact),"[1]");assert.equal(review.comparisons[0].delta,0);
assert.throws(()=>a.actualAnalysis(real,[0,0],true));assert.throws(()=>a.actualAnalysis(real,[0,0,-1,0],true));assert.throws(()=>a.actualAnalysis(real,[0,0,0,0],false));assert.throws(()=>a.actualAnalysis(real,[0,0,0.1,0],true));
const disabled=a.defaults();disabled.bets.forEach(b=>b[7]="No");assert.equal(a.actualAnalysis(disabled,[0,0,0,0],true).net,null);assert.equal(a.actualAnalysis(disabled,[0,0,0,0],true).range,"SKIP");
const actualMemory={value:null,getItem(){return this.value;},setItem(k,v){this.value=v;}};const record={id:"actual-1",sourceId:"source-1",sourceName:"Example",sourceUpdated:"2026-12-01T00:00:00Z",created:"2026-12-03T00:00:00Z",matchId:"manual-1",teamA:"Team A",teamB:"Team B",date:"2026-12-02",evidence:"Manual example",confirmed:true,scores:[0,0,0,0],data:real};
assert.equal(a.loadActualLog(actualMemory).items.length,0);a.saveActualLog(actualMemory,{version:1,items:[record]});real.bets[0][5]=2000;assert.equal(a.actualRecordValid(a.loadActualLog(actualMemory).items[0]).net,919);assert.throws(()=>a.actualRecordValid({...record,date:"2026-02-30"}));assert.throws(()=>a.actualRecordValid({...record,evidence:""}));assert.throws(()=>a.saveActualLog(actualMemory,{version:1,items:[record,record]}));assert.equal(a.loadActualLog(actualMemory).items.length,1);console.log("Score Real validation, frozen snapshot, comparison, storage: PASS");

// Match Database adapters, identity binding and checked-in daily archives.
const fixtureDay="2026-12-02",sportKeys=["football","tennis","basketball","volleyball","badminton"];
assert.throws(()=>a.fixturePath("../foo",fixtureDay));assert.throws(()=>a.fixturePath("football","2026-02-30"));
const f={id:"match-1",date:fixtureDay,a:"Team A",b:"Team B",competition:"League",status:"completed",score:[1,0],provider:"Reference",checkedAt:"2026-12-02T14:00:00Z"};
const normalized=a.normalizeFixtures({matches:[f,{...f,id:"duplicate"},{...f,id:"duplicate",a:"Different"},{...f,id:"other-date",date:"2026-12-01"}]},"football",fixtureDay);
assert.equal(normalized.rows.length,1);assert.equal(normalized.rejected,3);
assert.equal(normalized.rows[0].matchId,"football:2026-12-02:match-1");
const plan=a.defaults(),binding=normalized.rows[0],bound={...record,data:plan,date:fixtureDay,matchId:binding.matchId,teamA:binding.a,teamB:binding.b,fixture:binding};
assert.equal(a.actualRecordValid(bound).net,919);
assert.throws(()=>a.actualRecordValid({...bound,teamA:"Changed"}));
assert.throws(()=>a.actualRecordValid({...bound,fixture:{...binding,status:"live"}}));
assert.throws(()=>a.actualRecordValid({...bound,fixture:{...binding,conflict:true}}));
const wrongSport=a.defaults();wrongSport.config[0]="Tennis";assert.throws(()=>a.actualRecordValid({...bound,data:wrongSport}));
const tennis=a.normalizeFixtures({players:{p:{name:"Player A"},q:{name:"Player B"}},events:{e:{title:"Event"}},matches:[["te-123","12:00","e","p","q","completed",1,"2:0"]]},"tennis",fixtureDay);
assert.equal(tennis.rows[0].a,"Player A");assert.equal(tennis.rows[0].competition,"Event");
const localMemory={value:JSON.stringify(sportKeys.map(sport=>({sport,date:fixtureDay,id:"synthetic-1",a:"Example A",b:"Example B",competition:"Synthetic",status:"completed",score:"1:0",provider:"Synthetic"}))),getItem(){return this.value;}};
const localSandbox={window:{},document:{addEventListener(){}},localStorage:localMemory};
vm.createContext(localSandbox);vm.runInContext(fs.readFileSync(path.join(__dirname,"../dist/local-fixtures.js"),"utf8"),localSandbox);
const local=localSandbox.window.ScoreLocalFixtures;
for(const sport of sportKeys){
 const idx=local.get(a.fixtureIndexPath(sport)),info=a.fixtureDayInfo(idx,sport,fixtureDay);assert.ok(info,sport+" indexed local fixture");
 const doc=local.get(a.fixturePath(sport,fixtureDay)),result=a.normalizeFixtures(doc,sport,fixtureDay);
 assert.equal(result.rows.length,1);assert.equal(result.rows[0].a,"Example A");assert.equal(result.rejected,0);
}
assert.throws(()=>local.validate([{sport:"football"}]));
const duplicate=JSON.parse(localMemory.value)[0];assert.throws(()=>local.validate([duplicate,duplicate]));
assert.throws(()=>local.validate([{...duplicate,date:"2026-02-30"}]));
console.log("Five-sport fixture archive and binding checks: PASS");

// Multi-match review: 1–10 independent library snapshots, exact scenario-ID alignment.
const multiEntry=i=>({matchKey:"match-"+i,sourceId:"source-"+i,name:"Example "+i,data:a.defaults()});
const single=a.multiMatchAnalysis([multiEntry(0)]);assert.equal(single.rows[0].net,919);assert.equal(single.best,1014);
const ten=a.multiMatchAnalysis(Array.from({length:10},(_,i)=>multiEntry(i)));assert.equal(ten.rows.length,30);assert.equal(ten.rows[0].parts.length,10);assert.equal(ten.rows[0].net,9190);assert.equal(ten.best,10140);assert.equal(ten.worst,-29685);
const reordered=multiEntry(1);reordered.data.scenarios.reverse();assert.equal(a.multiMatchAnalysis([multiEntry(0),reordered]).rows[0].net,1838);
assert.throws(()=>a.multiMatchAnalysis([]));assert.throws(()=>a.multiMatchAnalysis(Array.from({length:11},(_,i)=>multiEntry(i))));
assert.throws(()=>a.multiMatchAnalysis([multiEntry(0),{...multiEntry(1),matchKey:" MATCH-0 "}]));
assert.throws(()=>a.multiMatchAnalysis([multiEntry(0),{...multiEntry(1),sourceId:"source-0"}]));
const inactive=multiEntry(1);inactive.data.bets.forEach(b=>b[7]="No");assert.throws(()=>a.multiMatchAnalysis([inactive]));
console.log("Multi-match 1–10, aligned scenario IDs, limits and duplicate rejection: PASS");

const archiveTime="2026-12-03T00:00:00Z", archivedEntry={...multiEntry(1),updated:archiveTime};
const archived=a.multiArchive([archivedEntry],"THB","Review",archiveTime);
archivedEntry.data.bets[0][5]=5000;
const restored=a.parseMultiArchive(JSON.stringify(archived));assert.equal(JSON.stringify(restored),JSON.stringify(archived));
assert.equal(a.multiMatchAnalysis(restored.entries).rows[0].net,919);
assert.throws(()=>a.parseMultiArchive(JSON.stringify({...archived,version:2})));
assert.throws(()=>a.parseMultiArchive(JSON.stringify({...archived,unit:""})));
assert.throws(()=>a.parseMultiArchive(JSON.stringify({...archived,entries:[]})));
assert.throws(()=>a.parseMultiArchive("x".repeat(2000001)));
console.log("Multi-match portable snapshot, immutable restore, validation: PASS");

const chartReview=a.actualAnalysis(a.defaults(),[0,0,0,0],true),chartSeries=a.actualChartSeries(chartReview);
assert.equal(chartSeries.rows.length,30);assert.equal(chartSeries.rows[0].simulation,919);assert.equal(chartSeries.rows[0].actual,919);assert.equal(chartSeries.rows[0].exact,true);assert.equal(chartSeries.scale,2968.5);
assert.ok(chartSeries.rows.some(r=>r.simulation<0));assert.ok(chartSeries.rows.every(r=>r.actual===919));
assert.ok(a.actualChartSeries(a.actualAnalysis(disabled,[0,0,0,0],true)).rows.every(r=>r.simulation===null&&r.actual===null));
console.log("Score Real paired chart, signed scale and missing-value handling: PASS");

(async()=>{
 const storage={data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}};
 const p=a.privatePayload(storage);assert.equal(p.library.items.length,0);assert.equal(p.actual.items.length,0);
 const pw="Synthetic test secret 2026!",encrypted=await a.encryptPrivateBackup(p,pw),encryptedAgain=await a.encryptPrivateBackup(p,pw);
 assert.notEqual(encrypted,encryptedAgain);assert.ok(!encrypted.includes('"library"'));assert.equal(JSON.stringify(await a.decryptPrivateBackup(encrypted,pw)),JSON.stringify(p));
 await assert.rejects(a.decryptPrivateBackup(encrypted,"Incorrect password 123"));
 const changed=JSON.parse(encrypted);changed.data=(changed.data[0]==="A"?"B":"A")+changed.data.slice(1);await assert.rejects(a.decryptPrivateBackup(JSON.stringify(changed),pw));
 await assert.rejects(a.encryptPrivateBackup(p,"short"));
 a.restorePrivatePayload(storage,p,[null,null]);assert.equal(a.privatePayload(storage).actual.items.length,0);
 assert.throws(()=>a.restorePrivatePayload(storage,p,[null,null]));
 const rollback={data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){if(k.includes(".actual."))throw Error("quota");this.data.set(k,v);},removeItem(k){this.data.delete(k);}};
 assert.throws(()=>a.restorePrivatePayload(rollback,p,[null,null]));assert.equal(rollback.data.size,0);
 console.log("Private backup AES-GCM round trip, wrong password, tamper, stale preview and rollback: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});

const pair={id:"pair-1",name:"Account review",simName:"Simulation",realName:"Reported actual",currency:"THB",openDate:"2026-12-01",simOpening:600000,realOpening:600000,entries:[]};
const savedScore={...record,data:a.defaults()};
const linked=a.addScoreEntry(pair,savedScore,"score-1");
assert.equal(a.accountSummary(linked).sim,691900);assert.equal(a.accountSummary(linked).real,600000);assert.equal(a.accountSummary(linked).pending,1);
assert.throws(()=>a.addScoreEntry(linked,savedScore,"score-2"));
const paid=a.confirmRealEntry(linked,"score-1",80000,"2026-12-03","Synthetic evidence");
assert.equal(a.accountSummary(paid).real,680000);assert.equal(a.accountSummary(paid).delta,-11900);assert.equal(a.accountSummary(paid).pending,0);
assert.throws(()=>a.confirmRealEntry(paid,"score-1",80000,"2026-12-03","Duplicate"));
assert.throws(()=>a.confirmRealEntry(linked,"score-1",80000,"2026-12-01","Invalid date"));
const withCash={...paid,entries:[...paid.entries,{id:"cash-1",kind:"cash",date:"2026-12-03",side:"real",action:"deposit",amount:100000,note:"Example deposit"}]};
assert.equal(a.accountSummary(withCash).real,780000);assert.equal(a.accountSummary(withCash).realPL,80000);assert.equal(a.accountSummary(withCash).sim,691900);
const acctStorage={data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}};
a.saveAccounts(acctStorage,{version:1,pairs:[withCash]});
assert.equal(a.loadAccounts(acctStorage).pairs.length,1);
const complete=a.privatePayload(acctStorage);assert.equal(complete.accounts.pairs.length,1);
const old={version:1,created:complete.created,library:complete.library,actual:complete.actual};a.restorePrivatePayload(acctStorage,old);assert.equal(a.loadAccounts(acctStorage).pairs.length,1);
assert.throws(()=>a.validateAccounts({version:1,pairs:[{...linked,entries:[{...linked.entries[0],sim:1}]}]}));
assert.equal(a.accountCents("12.34"),1234);assert.throws(()=>a.accountCents("0.001"));
console.log("Paired accounts: independent balances, frozen score, pending/confirmed, cash flows, backup compatibility: PASS");

const earlyReport=a.accountReport(withCash,{to:"2026-12-02"});
assert.equal(earlyReport.opening.sim,600000);assert.equal(earlyReport.closing.sim,691900);assert.equal(earlyReport.closing.real,600000);assert.equal(earlyReport.cohort.pending,1);assert.equal(earlyReport.matches[0].real,null);
const laterReport=a.accountReport(withCash,{from:"2026-12-03",to:"2026-12-03",grain:"day"});
assert.equal(laterReport.opening.sim,691900);assert.equal(laterReport.opening.real,600000);assert.equal(laterReport.closing.real,780000);assert.equal(laterReport.realPL,80000);assert.equal(laterReport.realCash,100000);assert.equal(laterReport.cohort.count,0);
const completeReport=a.accountReport(withCash,{grain:"month",query:"team a"});
assert.equal(completeReport.cohort.matched,1);assert.equal(completeReport.cohort.delta,-11900);assert.equal(completeReport.periods[0].real,780000);assert.equal(completeReport.periods[0].simPL,91900);
const otherSportReport=a.accountReport(withCash,{sport:"Tennis"});
assert.equal(otherSportReport.cohort.count,0);assert.equal(otherSportReport.closing.real,780000);
assert.equal(a.accountPeriodKey("2027-01-01","week"),"2026-12-28");assert.equal(a.accountPeriodKey("2027-01-04","week"),"2027-01-04");
assert.equal(a.accountReport(pair,{}).closing.real,600000);
assert.throws(()=>a.accountReport(withCash,{from:"2026-12-04",to:"2026-12-02"}));assert.throws(()=>a.accountReport(withCash,{from:"2026-11-30"}));
console.log("Account reporting: posting versus match dates, pending as-of, period grouping, cash flow and filtered cohort: PASS");

const transferPair={...pair,id:"pair-2",name:"Destination",simOpening:0,realOpening:0,entries:[]};
const transferBook={version:1,pairs:[pair,transferPair]};
const transferArgs={from:pair.id,to:transferPair.id,side:"real",date:"2026-12-02",amount:100000,note:"Synthetic transfer",id:"tr-1"};
const transferred=a.transferAccounts(transferBook,transferArgs);
assert.equal(a.accountSummary(transferred.pairs[0]).real,500000);assert.equal(a.accountSummary(transferred.pairs[1]).real,100000);
assert.equal(a.accountSummary(transferred.pairs[0]).sim,600000);assert.equal(a.accountSummary(transferred.pairs[0]).realPL,0);
assert.equal(a.accountTransfers(transferred).length,1);assert.equal(a.accountTransfers(transferred)[0].amount,100000);
assert.equal(transferBook.pairs[0].entries.length,0);
assert.throws(()=>a.transferAccounts(transferred,transferArgs));
assert.throws(()=>a.transferAccounts(transferBook,{...transferArgs,to:pair.id}));
assert.throws(()=>a.transferAccounts(transferBook,{...transferArgs,amount:600001}));
assert.throws(()=>a.transferAccounts(transferBook,{...transferArgs,date:"2026-11-30"}));
assert.throws(()=>a.validateAccounts({version:1,pairs:[transferred.pairs[0],transferPair]}));
const tampered=JSON.parse(JSON.stringify(transferred));tampered.pairs[1].entries[0].amount=90000;assert.throws(()=>a.validateAccounts(tampered));
const tamperedSide=JSON.parse(JSON.stringify(transferred));tamperedSide.pairs[1].entries[0].side="sim";assert.throws(()=>a.validateAccounts(tamperedSide));
const simulatedTransfer=a.transferAccounts(transferred,{...transferArgs,id:"tr-2",side:"sim",amount:50000});
assert.equal(a.accountSummary(simulatedTransfer.pairs[0]).sim,550000);assert.equal(a.accountSummary(simulatedTransfer.pairs[1]).sim,50000);
assert.equal(a.accountSummary(simulatedTransfer.pairs[0]).real,500000);
console.log("Transfer ledger: two-sided conservation, independent ledgers, duplicate, orphan and tamper rejection: PASS");

const fullPortfolio=a.portfolioReport(transferred,"2026-12-03");
assert.equal(fullPortfolio.totals.real,600000);assert.equal(fullPortfolio.totals.realTransfer,0);assert.equal(fullPortfolio.totals.realPL,0);assert.equal(fullPortfolio.totals.realExternal,0);
assert.ok(Object.values(fullPortfolio.checks).every(n=>n===0));assert.equal(fullPortfolio.points.at(-1).real,600000);
const beforeTransfer=a.portfolioReport(transferred,"2026-12-01");assert.equal(beforeTransfer.rows[0].real,600000);assert.equal(beforeTransfer.rows[1].real,0);
const withFuture={version:1,pairs:[withCash,{...transferPair,openDate:"2026-12-05"}]};
const beforeActual=a.portfolioReport(withFuture,"2026-12-02");assert.equal(beforeActual.rows.length,1);assert.equal(beforeActual.totals.pending,1);assert.equal(beforeActual.totals.real,600000);assert.equal(beforeActual.sports[0].pending,1);
const afterActual=a.portfolioReport(withFuture,"2026-12-03");assert.equal(afterActual.totals.real,780000);assert.equal(afterActual.totals.realExternal,100000);assert.equal(afterActual.totals.realPL,80000);assert.equal(afterActual.totals.matchedSim,91900);assert.equal(afterActual.sports[0].realPL,80000);
assert.equal(a.reconcileAccount(withCash,"real","2026-12-03",780000).matched,true);assert.equal(a.reconcileAccount(withCash,"real","2026-12-03",779900).difference,-100);
assert.equal(a.reconcileAccount(withCash,"real","2026-12-02",600000).matched,true);
assert.throws(()=>a.reconcileAccount(withCash,"real","2026-11-30",0));assert.throws(()=>a.portfolioReport(transferred,"2026-02-30"));
assert.equal(a.portfolioReport({version:1,pairs:[]},"2026-12-03").totals.real,0);
console.log("Portfolio: transfer-neutral balances, as-of pending, opening dates, sport summaries, statement reconciliation: PASS");

const auditBefore=a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-02"});
assert.equal(auditBefore.rows.length,8);assert.equal(auditBefore.pending.length,1);assert.equal(auditBefore.pending[0].age,0);
assert.equal(auditBefore.allModel,91900);assert.equal(auditBefore.check,0);assert.equal(auditBefore.confirmedReal,0);assert.equal(auditBefore.matched,0);
const auditAfter=a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-03"});
assert.equal(auditAfter.pending.length,0);assert.equal(auditAfter.confirmedReal,80000);assert.equal(auditAfter.matchedModel,91900);assert.equal(auditAfter.leagues.length,1);
assert.equal(auditAfter.markets.reduce((n,x)=>n+x.model,0)+auditAfter.rounding,auditAfter.allModel);
const ahAudit=a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-03",market:"AH"});
assert.equal(ahAudit.rows.length,2);assert.equal(ahAudit.check,null);assert.equal(ahAudit.confirmedReal,80000);assert.equal(ahAudit.matches.length,1);
assert.equal(a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-03",status:"pending"}).rows.length,0);
assert.equal(a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-03",sport:"Tennis"}).matches.length,0);
assert.throws(()=>a.scoreLedgerAudit({version:1,pairs:[withCash]},{asOf:"2026-12-03",pairId:"missing"}));
console.log("Score ledger audit: bill reconciliation, market filter, league grouping, as-of pending and independent real amounts: PASS");

assert.equal(a.scoreFormula("X+2",[1,3]),3);assert.equal(a.scoreFormula("=Y-1",[1,3]),2);assert.equal(a.scoreFormula("X+2-1",[1,3]),2);assert.equal(a.scoreFormula("5",[1,3]),5);
assert.throws(()=>a.scoreFormula("X-2",[1,3]));assert.throws(()=>a.scoreFormula("alert(1)",[1,3]));assert.throws(()=>a.scoreFormula("X*2",[1,3]));
const advancedRows=a.advancedGenerate({base:[1,2],count:300,mode:"offset",spanA:19,spanB:19});
assert.equal(advancedRows.length,300);assert.equal(new Set(advancedRows.map(r=>r.a+":"+r.b)).size,300);
assert.equal(a.advancedGenerate({base:[0,0],mode:"a-only",count:30})[29].a,29);
assert.equal(a.advancedGenerate({base:[0,0],mode:"b-only",count:30})[29].b,29);
assert.throws(()=>a.advancedGenerate({base:[0,0],count:30,spanA:1,spanB:1}));
assert.throws(()=>a.advancedGenerate({base:[0,0],count:301}));
const advRowCopy=advancedRows.map(r=>({fa:r.fa,fb:r.fb}));advRowCopy[0]={fa:"X+3",fb:"Y-1"};
assert.equal(a.advancedScoreRows(advRowCopy,[1,2])[0].a,4);
const advBill={id:"B1",market:"AH",pick:"A",line:-.25,odds:1.95,stake:1000,targetA:1,targetB:1};
const advCase=(market,pick,line,x,y,expected)=>{const n=a.advancedSettle({...advBill,market,pick,line},x,y).net;if(expected===null)assert.equal(n,null);else assert.ok(Math.abs(n-expected)<1e-7);};
advCase("AH","A",-.25,1,1,-500);advCase("OU","Under",2.25,1,1,475);
advCase("1X2","X",0,1,1,950);advCase("DC","12",0,1,1,-1000);
advCase("DNB","A",0,1,1,0);advCase("ML","A",0,1,1,null);advCase("ML","B",0,1,2,950);
advCase("BTTS","Yes",0,1,1,950);advCase("BTTS","No",0,1,1,-1000);
advCase("TEAM_OU","B Under",1.25,2,1,475);advCase("CORRECT_SCORE","Exact",0,1,1,950);
advCase("ODD_EVEN","Even",0,1,1,950);advCase("WIN_MARGIN","A",2,3,1,950);
assert.throws(()=>a.advancedSettle({...advBill,line:.3},1,1));
assert.equal(a.advancedCalculate(advancedRows,[advBill]).length,300);
assert.throws(()=>a.advancedCalculate(advancedRows,[advBill,advBill]));
const fullAdvanced=a.advancedCalculate(advancedRows,Array.from({length:40},(_,i)=>({...advBill,id:"A"+i})));
assert.equal(fullAdvanced.reduce((n,r)=>n+r.values.length,0),12000);
console.log("Advanced score lab: 300 unique generated rows, safe formula parsing, 11 market families, 12000 model cells: PASS");

const footballPeriods=a.periodConfig("Football",2,"Points"),footballBase=[1,0,0,2];
const footballRows=a.periodGenerate(footballPeriods,footballBase,30,1);
const pBill={id:"P1",scope:"TOTAL",market:"1X2",pick:"2",line:0,odds:2,stake:100,targetA:0,targetB:0};
const fResults=a.periodCalculate(footballPeriods,footballBase,footballRows,[pBill,{...pBill,id:"P2",scope:"H1",pick:"1"},{...pBill,id:"P3",scope:"HT/FT",market:"HTFT",pick:"1/2"}]);
assert.equal(fResults[0].total,"1:2");assert.equal(fResults[0].phases.join(","),"1:0,0:2");assert.equal(fResults[0].net,300);
assert.equal(fResults[0].values[2].score,"1:0 / 1:2");
const hoops=a.periodConfig("Basketball",4,"Points"),hoopsBase=[25,20,30,21,22,30,27,22],fixedHoops=Array.from({length:8},(_,i)=>i%2?"Y":"X");
assert.equal(a.periodScore(fixedHoops,hoopsBase,hoops,"H1").join(":"),"55:41");
assert.equal(a.periodScore(fixedHoops,hoopsBase,hoops,"H2").join(":"),"49:52");
assert.equal(a.periodScore(fixedHoops,hoopsBase,hoops,"TOTAL").join(":"),"104:93");
const tennisPeriods=a.periodConfig("Tennis",3,"Units won"),tennisBase=[6,4,3,6,6,2],fixedSets=["X","Y","X","Y","X","Y"];
assert.equal(a.periodScore(fixedSets,tennisBase,tennisPeriods,"TOTAL").join(":"),"2:1");assert.equal(a.periodScore(fixedSets,tennisBase,tennisPeriods,"S2").join(":"),"3:6");
assert.equal(a.periodScore(fixedSets,tennisBase,a.periodConfig("Tennis",3,"Points"),"TOTAL").join(":"),"15:12");
for(const sport of ["Volleyball","Badminton"]){const c=a.periodConfig(sport,3,"Units won");assert.equal(a.periodScore(fixedSets,[21,19,18,21,21,17],c,"TOTAL").join(":"),"2:1");}
assert.throws(()=>a.periodConfig("Football",3,"Points"));assert.throws(()=>a.periodConfig("Basketball",4,"Units won"));assert.throws(()=>a.periodCalculate(footballPeriods,footballBase,footballRows,[{...pBill,scope:"HT/FT"}]));assert.throws(()=>a.periodScore(["X"],footballBase,footballPeriods,"TOTAL"));
const periodMax=a.periodGenerate(hoops,hoopsBase,300,3,1,"offset",19,19),periodFull=a.periodCalculate(hoops,hoopsBase,periodMax,Array.from({length:40},(_,i)=>({...pBill,id:"P"+i,scope:"Q4"})));
assert.equal(periodFull.length,300);assert.equal(periodFull.reduce((n,r)=>n+r.values.length,0),12000);
console.log("Multi-period lab: five profiles, period-specific formula bases, half/quarter/set/game scores, HT/FT and 12000 cells: PASS");

const liveBase=[1,0,0,0],liveObs=a.liveSnapshot(footballPeriods,{phase:1,scores:liveBase,clock:"60",observedAt:"2026-12-03T12:00:00Z"});
const liveRows=a.periodGenerate(footballPeriods,liveBase,30,1);
const liveBill={id:"L1",scope:"TOTAL",market:"AH",pick:"A",line:-.5,odds:1.9,stake:200};
const liveResults=a.periodCalculate(footballPeriods,liveBase,liveRows,[liveBill,{...liveBill,id:"L2",basis:"REMAINING"}],liveObs);
assert.ok(Math.abs(liveResults[0].values[0].net-180)<1e-7);assert.equal(liveResults[0].values[0].gross,380);assert.equal(liveResults[0].values[1].net,-200);assert.equal(liveResults[0].values[1].gross,0);
assert.equal(liveResults[0].values[0].score,"1:0");assert.equal(liveResults[0].values[1].score,"0:0");
const changedLive=liveRows.map(r=>[...r]);changedLive[0][0]="X+1";assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,changedLive,[liveBill],liveObs));
const liveSecond=[1,0,1,0],obsSecond=a.liveSnapshot(footballPeriods,{phase:1,scores:liveSecond,clock:"65",observedAt:"2026-12-03T12:05:00Z"}),rowsSecond=a.periodGenerate(footballPeriods,liveSecond,30,1);
rowsSecond[0][2]="X-1";assert.throws(()=>a.periodCalculate(footballPeriods,liveSecond,rowsSecond,[liveBill],obsSecond));
assert.throws(()=>a.liveSnapshot(footballPeriods,{phase:0,scores:[0,0,1,0],clock:"20",observedAt:"2026-12-03T12:00:00Z"}));
assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,liveRows,[{...liveBill,scope:"H1",basis:"REMAINING"}],liveObs));
assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,liveRows,[{...liveBill,basis:"REMAINING"}]));
for(const sport of ["Basketball","Tennis","Volleyball","Badminton"]){
 const c=a.periodConfig(sport,3,"Points"),base=[10,8,5,4,0,0],obs=a.liveSnapshot(c,{phase:1,scores:base,clock:"manual",observedAt:"2026-12-03T12:00:00Z"}),rr=a.periodGenerate(c,base,30,1);
 const z=a.periodCalculate(c,base,rr,[{...liveBill,basis:"REMAINING"}],obs);
 assert.equal(z[0].values[0].score,"0:0");assert.equal(z[0].values[0].net,-200);
}
assert.equal(a.modelReturn(null,200),null);assert.equal(a.modelReturn(-100,200),100);
console.log("In-play snapshot: frozen scores, full versus remaining, gross return, five sports and invalid state guards: PASS");

const secondObservation=a.advanceObservation(footballPeriods,liveObs,{phase:1,scores:[1,0,1,0],clock:"70",observedAt:"2026-12-03T12:10:00Z"});
const newObservationRows=a.periodGenerate(footballPeriods,secondObservation.scores,30,1);
const twoEntryResults=a.periodCalculate(footballPeriods,secondObservation.scores,newObservationRows,[{...liveBill,basis:"REMAINING",entry:liveObs},{...liveBill,id:"L2",basis:"REMAINING"}],secondObservation);
assert.equal(twoEntryResults[0].total,"2:0");assert.equal(twoEntryResults[0].values[0].score,"1:0");assert.equal(twoEntryResults[0].values[1].score,"0:0");
assert.ok(Math.abs(twoEntryResults[0].values[0].net-180)<1e-7);assert.equal(twoEntryResults[0].values[1].net,-200);
assert.equal(liveObs.scores.join(","),"1,0,0,0");
assert.throws(()=>a.advanceObservation(footballPeriods,secondObservation,{...secondObservation,observedAt:"2026-12-03T12:09:00Z"}));
assert.throws(()=>a.advanceObservation(footballPeriods,secondObservation,{...secondObservation,scores:[1,0,0,0],observedAt:"2026-12-03T12:11:00Z"}));
assert.throws(()=>a.advanceObservation(footballPeriods,secondObservation,{...secondObservation,scores:[2,0,1,0],observedAt:"2026-12-03T12:11:00Z"}));
assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,liveRows,[{...liveBill,entry:secondObservation}],liveObs));
assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,liveRows,[{...liveBill,entry:liveObs}]));
console.log("Multiple observations: independent bill entry scores, chronological order, frozen phases, no future snapshot: PASS");

const template=a.makePeriodTemplate("สูตรคะแนน",footballPeriods,secondObservation.scores,newObservationRows,[{...liveBill,basis:"REMAINING",entry:liveObs}],[liveObs,secondObservation],"2026-12-03T12:20:00Z");
const importedTemplate=a.parsePeriodTemplate(JSON.stringify(template));
assert.equal(importedTemplate.rows.length,30);assert.equal(importedTemplate.history.length,2);assert.equal(importedTemplate.bills[0].entry.clock,"60");
const importedResults=a.periodCalculate(importedTemplate.config,importedTemplate.bases,importedTemplate.rows,importedTemplate.bills,importedTemplate.history.at(-1));
assert.equal(importedResults[0].values[0].score,"1:0");assert.equal(importedResults[0].values[0].gross,380);
assert.throws(()=>a.parsePeriodTemplate(JSON.stringify({...template,version:2})));
assert.throws(()=>a.parsePeriodTemplate(JSON.stringify({...template,history:[secondObservation]})));
assert.throws(()=>a.parsePeriodTemplate(JSON.stringify({...template,history:[secondObservation,liveObs]})));
const brokenTemplate=JSON.parse(JSON.stringify(template));brokenTemplate.rows[0][2]="alert(1)";assert.throws(()=>a.parsePeriodTemplate(JSON.stringify(brokenTemplate)));
assert.throws(()=>a.parsePeriodTemplate("x".repeat(2000001)));
const cleanTemplate=a.parsePeriodTemplate(JSON.stringify({...template,unknown:"ignore",cachedResults:[999]}));assert.equal(cleanTemplate.cachedResults,undefined);assert.equal(cleanTemplate.unknown,undefined);
console.log("Multi-period template: roundtrip, frozen entry, invalid versions/history/formulas, cached results ignored: PASS");

let periodLocalValue=null;
const periodStore={getItem:()=>periodLocalValue,setItem:(k,v)=>{periodLocalValue=v;}};
const emptyPeriodBook=a.readPeriodLibrary(periodStore);assert.equal(emptyPeriodBook.items.length,0);
const savedPeriodBook=a.writePeriodLibrary(periodStore,a.appendPeriodLibrary(emptyPeriodBook,"tpl1",template));
assert.equal(emptyPeriodBook.items.length,0);assert.equal(savedPeriodBook.items.length,1);
const secondPeriodBook=a.writePeriodLibrary(periodStore,a.appendPeriodLibrary(savedPeriodBook,"tpl2",{...template,name:"Other version"}));
assert.equal(a.readPeriodLibrary(periodStore).items.length,2);
assert.equal(a.periodLibrarySearch(secondPeriodBook,"Football","Other version").length,1);
assert.equal(a.periodLibrarySearch(secondPeriodBook,"Basketball","").length,0);
assert.equal(a.readPeriodLibrary(periodStore).items[1].template.history.length,2);
assert.throws(()=>a.appendPeriodLibrary(secondPeriodBook,"tpl1",template));
assert.throws(()=>a.removePeriodLibrary(secondPeriodBook,"missing"));
assert.throws(()=>a.validatePeriodLibrary({version:1,items:Array.from({length:26},(_,i)=>({id:String(i),template}))}));
const deletedPeriodBook=a.writePeriodLibrary(periodStore,a.removePeriodLibrary(secondPeriodBook,"tpl2"));
assert.equal(deletedPeriodBook.items[0].id,"tpl1");assert.equal(a.readPeriodLibrary(periodStore).items.length,1);
periodLocalValue="{invalid";assert.throws(()=>a.readPeriodLibrary(periodStore));
console.log("Period template library: persist/reload, immutable revisions, filter, duplicate and capacity guards: PASS");

const ruleAudit=(sport,count,scores,options={})=>a.periodRulesAudit(a.periodConfig(sport,count,"Points"),scores,options);
assert.equal(ruleAudit("Football",2,["1:0","0:1"]).status,"COMPLETE");
assert.equal(ruleAudit("Football",1,["1:0"]).status,"PARTIAL");
assert.equal(ruleAudit("Basketball",4,["20:20","20:20","20:20","20:20"]).status,"OVERTIME REQUIRED");
assert.equal(ruleAudit("Basketball",4,["20:20","21:20","20:20","20:20"]).status,"COMPLETE");
assert.equal(ruleAudit("Tennis",3,["6:4","7:6","0:0"]).status,"COMPLETE");
assert.equal(ruleAudit("Tennis",3,["6:4","7:6","6:4"]).status,"INVALID");
assert.equal(ruleAudit("Tennis",4,["6:4","3:6","7:6","6:2"],{tennisFormat:5}).status,"COMPLETE");
assert.equal(ruleAudit("Tennis",3,["6:4","5:5","0:0"]).units,"1:0");
assert.equal(ruleAudit("Tennis",3,["6:4","5:5","6:4"]).status,"INVALID");
assert.equal(a.setScoreState("Tennis",7,4,0),"INVALID");
assert.equal(ruleAudit("Volleyball",5,["25:20","20:25","26:24","23:25","15:13"]).status,"COMPLETE");
assert.equal(ruleAudit("Volleyball",5,["25:20","25:20","25:20","0:0","0:0"]).status,"COMPLETE");
assert.equal(a.setScoreState("Volleyball",26,22,0),"INVALID");
assert.equal(a.setScoreState("Volleyball",16,15,4),"PARTIAL");
assert.equal(a.setScoreState("Badminton",30,29,0,"21"),"COMPLETE");
assert.equal(a.setScoreState("Badminton",31,29,0,"21"),"INVALID");
assert.equal(a.setScoreState("Badminton",21,20,0,"15"),"COMPLETE");
assert.equal(a.setScoreState("Badminton",22,20,0,"15"),"INVALID");
assert.equal(ruleAudit("Badminton",3,["15:12","21:20","0:0"],{badmintonRule:"15"}).status,"COMPLETE");
assert.equal(ruleAudit("Badminton",3,["21:19","20:20","0:0"]).status,"PARTIAL");
assert.equal(ruleAudit("Badminton",3,["0:0","21:19","0:0"]).status,"INVALID");
console.log("Score rules audit: all five sports, incomplete versus complete, no post-match sets, two badminton profiles: PASS");

const europeanBill={...liveBill,market:"EH",line:-1,pick:"X",odds:3.2,stake:200};
assert.ok(Math.abs(a.advancedSettle(europeanBill,2,1).net-440)<1e-7);
assert.equal(a.advancedSettle({...europeanBill,pick:"1"},2,1).net,-200);
assert.equal(a.advancedSettle({...europeanBill,pick:"2"},1,1).outcome,"WIN");
assert.equal(a.advancedSettle({...europeanBill,pick:"1"},3,1).outcome,"WIN");
assert.throws(()=>a.advancedSettle({...europeanBill,line:-0.5},2,1));
const reviewedTennis=a.periodConfig("Tennis",3,"Units won");
const reviewRows=[{id:1,phases:["6:4","6:3","0:0"]},{id:2,phases:["6:4","5:5","0:0"]},{id:3,phases:["6:4","6:3","6:2"]}];
const reviewed=a.periodReviewedRows(reviewedTennis,reviewRows,{},"COMPLETE");
assert.equal(reviewed.all.length,3);assert.deepEqual(reviewed.visible.map(r=>r.id),[1]);
assert.equal(a.periodReviewedRows(reviewedTennis,reviewRows,{tennisFormat:5},"COMPLETE").visible[0].id,3);
assert.equal(a.periodReviewedRows(reviewedTennis,reviewRows,{},"OVERTIME REQUIRED").visible.length,0);
assert.equal(reviewRows[0].audit,undefined);
const ruleTemplate=a.makePeriodTemplate("Profile settings",footballPeriods,secondObservation.scores,newObservationRows,[{...liveBill,basis:"REMAINING",entry:liveObs}],[liveObs,secondObservation],"2026-12-03T12:20:00Z",{tennisFormat:5,badmintonRule:"15"});
assert.deepEqual({...a.parsePeriodTemplate(JSON.stringify(ruleTemplate)).rules},{tennisFormat:5,badmintonRule:"15"});
const legacyTemplate={...ruleTemplate};delete legacyTemplate.rules;
assert.deepEqual({...a.parsePeriodTemplate(JSON.stringify(legacyTemplate)).rules},{tennisFormat:3,badmintonRule:"21"});
assert.throws(()=>a.parsePeriodTemplate(JSON.stringify({...ruleTemplate,rules:{tennisFormat:4}})));
console.log("European handicap, diagnostic filter and backward-compatible saved rule profile: PASS");

const mixedConfig=a.periodConfig("Tennis",3,"Points"),mixedBase=[0,0,0,0,0,0],mixedRows=Array.from({length:30},()=>["6","4","3","6","6","2"]);
const mixedBill={...liveBill,id:"S",unit:"COMPLETED_UNITS"},mixedBills=[mixedBill,{...mixedBill,id:"G",unit:"RAW",line:-3.5}];
const mixedResults=a.periodCalculate(mixedConfig,mixedBase,mixedRows,mixedBills);
assert.equal(mixedResults[0].values[0].score,"2:1");assert.equal(mixedResults[0].values[1].score,"15:12");
assert.ok(Math.abs(mixedResults[0].values[0].net-180)<1e-7);assert.equal(mixedResults[0].values[1].net,-200);
const pendingMixed=a.periodCalculate(mixedConfig,mixedBase,mixedRows,mixedBills,null,{tennisFormat:5});
assert.equal(pendingMixed[0].net,null);assert.equal(pendingMixed[0].values[0].gross,null);
assert.equal(pendingMixed[0].values[0].outcome,"UNRESOLVED PARTIAL");
assert.throws(()=>a.periodCalculate(mixedConfig,mixedBase,mixedRows,[{...mixedBill,scope:"S1"}]));
assert.throws(()=>a.periodCalculate(footballPeriods,liveBase,liveRows,[mixedBill]));
const mixedTemplate=a.makePeriodTemplate("Mixed units",mixedConfig,mixedBase,mixedRows,mixedBills,[]);
assert.equal(a.parsePeriodTemplate(JSON.stringify(mixedTemplate)).bills[1].unit,"RAW");
assert.equal(a.parsePeriodTemplate(JSON.stringify(template)).bills[0].unit,"DEFAULT");
for(const [sport,scores,raw] of [["Volleyball",["25","20","25","22","25","19","0","0","0","0"],"75:61"],["Badminton",["21","19","21","17","0","0"],"42:36"]]){
 const c=a.periodConfig(sport,scores.length/2,"Units won"),rr=Array.from({length:30},()=>scores.slice()),result=a.periodCalculate(c,Array(scores.length).fill(0),rr,mixedBills)[0];
 assert.equal(result.values[0].score,sport==="Volleyball"?"3:0":"2:0");assert.equal(result.values[1].score,raw);
}
console.log("Independent aggregate units: completed sets/games and raw totals, no premature results, template roundtrip: PASS");

const chartBills=[{market:"AH",scope:"TOTAL",stake:200,unit:"COMPLETED_UNITS"},{market:"OU",scope:"TOTAL",stake:100,unit:"RAW"},{market:"AH",scope:"S1",stake:100}];
const chartRows=[{id:1,total:"2:0",values:[{net:180},{net:null},{net:50}]},{id:2,total:"2:1",values:[{net:-200},{net:90},{net:0}]},{id:3,total:"1:2",values:[{net:0},{net:0},{net:0}]}];
const chartAll=a.periodChartData(chartRows,chartBills);
assert.equal(chartAll.points[0].net,null);assert.equal(chartAll.points[1].net,-110);assert.equal(chartAll.points[2].net,0);
assert.equal(chartAll.unresolved,1);assert.equal(chartAll.negative,1);assert.equal(chartAll.zero,1);assert.equal(chartAll.stake,400);
const chartAH=a.periodChartData(chartRows,chartBills,{market:"AH",scope:"TOTAL",unit:"COMPLETED_UNITS"});
assert.equal(chartAH.points[0].net,180);assert.equal(chartAH.points[1].net,-200);assert.equal(chartAH.scale,200);assert.equal(chartAH.count,1);assert.equal(chartAH.stake,200);
assert.equal(a.periodChartData(chartRows,chartBills,{market:"ML"}).count,0);assert.equal(a.periodChartData([],chartBills).scale,1);
const chartGroups=a.periodMarketBreakdown(chartRows[0],chartBills);assert.equal(chartGroups.length,3);assert.equal(chartGroups[0].gross,380);assert.equal(chartGroups[1].net,null);assert.equal(chartGroups[1].gross,null);assert.equal(chartGroups[2].net,50);
const longChart=a.periodChartData(Array.from({length:300},(_,i)=>({...chartRows[i%3],id:i+1})),chartBills);assert.equal(longChart.points.length,300);assert.equal(longChart.unresolved,100);
console.log("Scenario charts: market/scope/unit filters, independent alternatives, unresolved values, 300 rows: PASS");

const periodBound=a.periodFixtureIdentity(footballPeriods,binding);
assert.equal(periodBound.matchId,binding.matchId);assert.equal(periodBound.score,"1:0");
assert.throws(()=>a.periodFixtureIdentity(mixedConfig,binding));
assert.throws(()=>a.periodFixtureIdentity(footballPeriods,{...binding,conflict:true}));
assert.throws(()=>a.periodFixtureIdentity(footballPeriods,{...binding,matchId:"other"}));
const boundTemplate=a.makePeriodTemplate("Archive match",footballPeriods,liveBase,liveRows,[liveBill],[liveObs],"2026-12-03T12:20:00Z",{},periodBound);
const restoredBound=a.parsePeriodTemplate(JSON.stringify(boundTemplate));assert.equal(restoredBound.fixture.matchId,binding.matchId);
assert.equal(restoredBound.history[0].clock,"60");assert.equal(a.parsePeriodTemplate(JSON.stringify(template)).fixture,null);
assert.throws(()=>a.parsePeriodTemplate(JSON.stringify({...boundTemplate,fixture:{...periodBound,conflict:true}})));
for(const sport of sportKeys){
 const doc=local.get(a.fixturePath(sport,fixtureDay));
 const candidate=a.normalizeFixtures(doc,sport,fixtureDay).rows.find(r=>!r.conflict);
 const c=a.periodConfig({football:"Football",tennis:"Tennis",basketball:"Basketball",volleyball:"Volleyball",badminton:"Badminton"}[sport],1,"Points");
 assert.ok(candidate);assert.equal(a.periodFixtureIdentity(c,candidate).matchId,candidate.matchId);
}
console.log("Multi-period archive identity: five synthetic local sports, template roundtrip, conflict and mismatch rejection: PASS");

const reviewV4=a.periodActualReview(boundTemplate,[1,0,1,0],true);
assert.equal(reviewV4.actual.total,"2:0");assert.equal(reviewV4.comparisons.length,30);assert.ok(Math.abs(reviewV4.actual.net-180)<1e-7);
assert.equal(reviewV4.range,"WITHIN");assert.ok(reviewV4.exact.length>0);
assert.throws(()=>a.periodActualReview(boundTemplate,[0,0,1,0],true));
assert.throws(()=>a.periodActualReview(boundTemplate,[1,0,1,0],false));
assert.throws(()=>a.periodActualReview(boundTemplate,[1,0],true));
const tennisReviewTemplate=a.makePeriodTemplate("Tennis review",mixedConfig,mixedBase,mixedRows,mixedBills,[]);
const tennisV4=a.periodActualReview(tennisReviewTemplate,[6,4,3,6,6,2],true);
assert.equal(tennisV4.actual.values[0].score,"2:1");assert.equal(tennisV4.actual.values[1].score,"15:12");assert.equal(tennisV4.exact.length,30);
assert.throws(()=>a.periodActualReview(tennisReviewTemplate,[6,4,5,5,0,0],true));
const notPlayedBill={...liveBill,scope:"S3",unit:"DEFAULT"},notPlayedTemplate=a.makePeriodTemplate("Unplayed",mixedConfig,mixedBase,mixedRows,[notPlayedBill],[]);
const notPlayedReview=a.periodActualReview(notPlayedTemplate,[6,4,6,4,0,0],true);
assert.equal(notPlayedReview.actual.net,null);assert.equal(notPlayedReview.actual.values[0].outcome,"UNRESOLVED NOT PLAYED");assert.equal(notPlayedReview.range,"UNRESOLVED");
assert.equal(notPlayedTemplate.rows[0][4],"6");
console.log("Multi-period retrospective review: frozen source, score checks, complete-only comparison and unplayed-period guard: PASS");

let reviewHistoryRaw=null;
const reviewHistoryStore={getItem:()=>reviewHistoryRaw,setItem:(k,v)=>{reviewHistoryRaw=v;}};
const reviewRecordV4={id:"rv4",matchId:boundTemplate.fixture.matchId,evidence:"Synthetic review",reviewedAt:"2026-12-03T12:30:00Z",confirmed:true,template:boundTemplate,scores:[1,0,1,0]};
const historyEmpty=a.loadMpReviewHistory(reviewHistoryStore);
assert.equal(historyEmpty.items.length,0);
const savedHistory=a.saveMpReviewHistory(reviewHistoryStore,a.addMpReviewHistory(historyEmpty,reviewRecordV4));
assert.equal(savedHistory.items.length,1);assert.equal(historyEmpty.items.length,0);
const reopenedV4=a.validateMpReviewRecord(a.loadMpReviewHistory(reviewHistoryStore).items[0]);
assert.ok(Math.abs(reopenedV4.review.actual.net-180)<1e-7);assert.equal(reopenedV4.review.comparisons.length,30);
assert.throws(()=>a.addMpReviewHistory(savedHistory,{...reviewRecordV4,id:"different-id"}));
assert.throws(()=>a.validateMpReviewRecord({...reviewRecordV4,matchId:"wrong"}));
assert.throws(()=>a.validateMpReviewRecord({...reviewRecordV4,confirmed:false}));
assert.throws(()=>a.validateMpReviewRecord({...reviewRecordV4,scores:[0,0,1,0]}));
assert.throws(()=>a.validateMpReviewHistory({version:1,items:Array.from({length:51},(_,i)=>({...reviewRecordV4,id:String(i)}))}));
assert.equal(a.validateMpReviewRecord({...reviewRecordV4,net:999999}).record.net,undefined);
a.saveMpReviewHistory(reviewHistoryStore,{version:1,items:[]});assert.equal(a.loadMpReviewHistory(reviewHistoryStore).items.length,0);
console.log("Retrospective history: local persistence, independent frozen source, duplicate/mismatch guards and recomputation: PASS");

(async()=>{
 const memory=()=>({data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}});
 const src=memory(),dst=memory();
 a.writePeriodLibrary(src,{version:1,items:[{id:"backup-template",template:boundTemplate}]});
 a.saveMpReviewHistory(src,savedHistory);
 const payload=a.privatePayload(src),keys=a.privateStores().map(([key])=>key);
 assert.equal(keys.length,5);assert.equal(payload.periodLibrary.items.length,1);assert.equal(payload.periodReviews.items.length,1);
 const pw="Synthetic V4 backup password!",encrypted=await a.encryptPrivateBackup(payload,pw),decoded=await a.decryptPrivateBackup(encrypted,pw);
 a.restorePrivatePayload(dst,decoded,keys.map(k=>dst.getItem(k)));
 assert.equal(a.readPeriodLibrary(dst).items.length,1);assert.equal(a.loadMpReviewHistory(dst).items.length,1);
 assert.ok(Math.abs(a.validateMpReviewRecord(a.loadMpReviewHistory(dst).items[0]).review.actual.net-180)<1e-7);
 const old={...payload};delete old.periodLibrary;delete old.periodReviews;
 a.restorePrivatePayload(dst,old);assert.equal(a.loadMpReviewHistory(dst).items.length,1);assert.equal(a.readPeriodLibrary(dst).items.length,1);
 const before=keys.map(k=>dst.getItem(k));a.saveMpReviewHistory(dst,{version:1,items:[]});
 assert.throws(()=>a.restorePrivatePayload(dst,payload,before));assert.equal(a.loadMpReviewHistory(dst).items.length,0);
 const rollback=memory(),original=rollback.setItem;rollback.setItem=function(k,v){if(k===keys[4])throw Error("quota");original.call(this,k,v);};
 assert.throws(()=>a.restorePrivatePayload(rollback,payload));assert.equal(rollback.data.size,0);
 assert.throws(()=>a.validatePrivatePayload({...payload,periodReviews:{version:1,items:[{...reviewRecordV4,confirmed:false}]}}));
 console.log("V4 encrypted backup: all five stores, legacy preservation, stale preview and last-store rollback: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});

const v4AccountRecord=a.accountV4Record(reviewRecordV4),v4Pair=a.addScoreEntry(pair,v4AccountRecord,"v4-entry");
const v4Book={version:1,pairs:[v4Pair]};
a.validateAccounts(v4Book);assert.equal(a.accountSummary(v4Pair).sim,618000);assert.equal(a.accountSummary(v4Pair).real,600000);assert.equal(a.accountSummary(v4Pair).pending,1);
assert.equal(a.accountReport(v4Pair,{sport:"Football"}).matches[0].score,"2:0");
assert.equal(a.portfolioReport(v4Book,"2026-12-03").totals.sim,618000);
const v4Ledger=a.scoreLedgerAudit(v4Book,{asOf:"2026-12-03"});assert.equal(v4Ledger.check,0);assert.equal(v4Ledger.rows.length,boundTemplate.bills.length);assert.equal(v4Ledger.pending.length,1);
const v4Confirmed=a.confirmRealEntry(v4Pair,"v4-entry",15000,"2026-12-03","Synthetic evidence");
assert.equal(a.accountSummary(v4Confirmed).real,615000);assert.equal(a.accountSummary(v4Confirmed).delta,-3000);
assert.throws(()=>a.addScoreEntry(v4Pair,v4AccountRecord,"repeat"));
assert.throws(()=>a.validateAccounts({version:1,pairs:[{...v4Pair,entries:[{...v4Pair.entries[0],sim:1}]}]}));
assert.throws(()=>a.accountScoreReview({...v4AccountRecord,date:"2026-12-01"}));
assert.throws(()=>a.accountV4Record({...reviewRecordV4,template:{...boundTemplate,fixture:null}}));
const v4AccountStore={data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}};
a.saveAccounts(v4AccountStore,v4Book);assert.equal(a.accountScoreReview(a.loadAccounts(v4AccountStore).pairs[0].entries[0].record).score,"2:0");
assert.equal(a.privatePayload(v4AccountStore).accounts.pairs[0].entries[0].record.format,"period-review-v1");
console.log("V4 account bridge: frozen review, shared reports, independent actual balance, duplicate and tamper rejection: PASS");

const itemizedV4=a.accountBillComparison(v4Pair.entries[0]).filter(b=>b.model!==null).map(b=>({billId:b.id,amount:15000,reference:"Synthetic bill receipt"}));
const v4Itemized=a.confirmRealBills(v4Pair,"v4-entry",itemizedV4,"2026-12-03","Synthetic combined receipt");
a.validateAccounts({version:1,pairs:[v4Itemized]});
assert.equal(a.accountSummary(v4Itemized).real,615000);assert.equal(a.accountSummary(v4Itemized).sim,618000);
assert.equal(a.accountBillComparison(v4Itemized.entries[0])[0].delta,-3000);
assert.throws(()=>a.confirmRealEntry(v4Itemized,"v4-entry",15000,"2026-12-03","Duplicate"));
assert.throws(()=>a.confirmRealBills(v4Itemized,"v4-entry",itemizedV4,"2026-12-03","Duplicate"));
assert.throws(()=>a.confirmRealBills(v4Pair,"v4-entry",[],"2026-12-03","Missing"));
assert.throws(()=>a.confirmRealBills(v4Pair,"v4-entry",[{...itemizedV4[0],billId:"unknown"}],"2026-12-03","Wrong"));
assert.throws(()=>a.validateAccounts({version:1,pairs:[{...v4Itemized,entries:[{...v4Itemized.entries[0],real:1}]}]}));
assert.equal(a.accountBillComparison(v4Confirmed.entries[0])[0].real,null);
const legacyItemPair=a.addScoreEntry(pair,record,"legacy-items");
const legacyItems=a.accountBillComparison(legacyItemPair.entries[0]).filter(b=>b.model!==null).map(b=>({billId:b.id,amount:1000,reference:"Synthetic receipt"}));
const legacyItemized=a.confirmRealBills(legacyItemPair,"legacy-items",legacyItems,"2026-12-03","Synthetic aggregate");
assert.equal(a.accountSummary(legacyItemized).real,608000);
assert.throws(()=>a.confirmRealBills(legacyItemPair,"legacy-items",legacyItems.map((b,i)=>i===1?{...b,billId:legacyItems[0].billId}:b),"2026-12-03","Duplicate"));
console.log("Itemized actuals: both formats, exact aggregate, no duplicate posting, missing and tampered amounts rejected: PASS");

const pairChart=a.reviewComparisonSeries(reviewV4);
assert.equal(pairChart.points.length,30);assert.equal(pairChart.paired,30);
assert.equal(a.reviewComparisonSeries(reviewV4,"EXACT").points.length,reviewV4.exact.length);
assert.equal(a.reviewComparisonSeries(notPlayedReview).paired,0);
const billChart=a.billComparisonSeries(a.accountBillComparison(v4Itemized.entries[0]));
assert.equal(billChart.points[0].model,180);assert.equal(billChart.points[0].reported,150);assert.equal(billChart.scale,180);assert.equal(billChart.paired,1);
assert.equal(a.billComparisonSeries(a.accountBillComparison(v4Confirmed.entries[0])).points[0].reported,null);
const mixedChart=a.comparisonChartData([{id:1,model:-200,reported:0},{id:2,model:null,reported:180}]);
assert.equal(mixedChart.scale,200);assert.equal(mixedChart.paired,1);assert.equal(mixedChart.points[0].reported,0);
assert.equal(a.comparisonChartData(Array.from({length:300},(_,i)=>({id:i,model:1,reported:-2}))).points.length,300);
assert.throws(()=>a.comparisonChartData([{id:1,model:NaN,reported:0}]));
assert.throws(()=>a.reviewComparisonSeries(reviewV4,"OTHER"));
console.log("Paired comparison chart data: retrospective, itemized actual, exact filters, missing/zero distinction and 300 rows: PASS");

const evidenceBook={version:1,pairs:[v4Itemized,{...v4Confirmed,id:"aggregate-pair"}, {...v4Pair,id:"pending-pair"}]};
const evidenceReport=a.scoreLedgerAudit(evidenceBook,{asOf:"2026-12-03"});
const evidenceSummary=a.ledgerEvidenceSummary(evidenceReport);
assert.equal(evidenceSummary.itemized,1);assert.equal(evidenceSummary.aggregate,1);
assert.equal(evidenceSummary.markets[0].paired,1);assert.equal(evidenceSummary.markets[0].missing,2);
assert.equal(evidenceSummary.markets[0].delta,-3000);
assert.equal(evidenceSummary.sports[0].delta,-6000);
assert.equal(evidenceSummary.aging[0].count,1);
assert.equal(evidenceReport.rows.filter(r=>r.billReal!==null).length,1);
const beforeEvidence=a.ledgerEvidenceSummary(a.scoreLedgerAudit(evidenceBook,{asOf:"2026-12-02"}));
assert.equal(beforeEvidence.itemized,0);assert.equal(beforeEvidence.aggregate,0);
assert.equal(beforeEvidence.markets[0].delta,null);assert.equal(beforeEvidence.aging[0].count,3);
const olderEvidence=a.ledgerEvidenceSummary(a.scoreLedgerAudit(evidenceBook,{asOf:"2027-01-03"}));
assert.equal(olderEvidence.aging[3].count,1);
const zeroActual=a.confirmRealBills(v4Pair,"v4-entry",itemizedV4.map(x=>({...x,amount:0})),"2026-12-03","Synthetic zero");
const zeroEvidence=a.ledgerEvidenceSummary(a.scoreLedgerAudit({version:1,pairs:[zeroActual]},{asOf:"2026-12-03"}));
assert.equal(zeroEvidence.markets[0].paired,1);assert.equal(zeroEvidence.markets[0].real,0);assert.equal(zeroEvidence.markets[0].delta,-18000);
const noMarket=a.ledgerEvidenceSummary(a.scoreLedgerAudit(evidenceBook,{asOf:"2026-12-03",market:"EH"}));
assert.equal(noMarket.markets.length,0);assert.equal(noMarket.sports[0].count,3);
console.log("Ledger evidence dashboard: as-of aging, matched-only market and sport summaries, zero versus missing, market isolation: PASS");

(async()=>{
 const storage={data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}};
 a.saveAccounts(storage,{version:1,pairs:[v4Itemized]});a.writePeriodLibrary(storage,{version:1,items:[{id:"db-template",template:boundTemplate}]});a.saveMpReviewHistory(storage,savedHistory);
 const capture=a.scoreDbCapture(storage),record=await a.scoreDbRecord(capture.payload),verified=await a.verifyScoreDbRecord(record);
 assert.equal(verified.counts.pairs,1);assert.equal(verified.counts.entries,1);assert.equal(verified.counts.templates,1);assert.equal(verified.counts.reviews,1);assert.equal(verified.sha256.length,64);
 assert.equal(verified.bytes,Buffer.byteLength(JSON.stringify(record.payload),"utf8"));
 await assert.rejects(a.verifyScoreDbRecord({...record,sha256:"0".repeat(64)}));
 await assert.rejects(a.verifyScoreDbRecord({...record,counts:{...record.counts,entries:9}}));
 await assert.rejects(a.verifyScoreDbRecord({...record,payload:{...record.payload,created:"2026-12-04T00:00:00Z"}}));
 await assert.rejects(a.verifyScoreDbRecord({...record,version:2}));
 assert.equal(a.loadAccounts(storage).pairs.length,1);
 let reads=0;const changing={getItem(k){return ++reads>5&&k.includes(".library.")?"changed":null;}};
 assert.throws(()=>a.scoreDbCapture(changing));
 console.log("IndexedDB staging manifest: validated five stores, byte count, hash tamper, source change and no source mutation: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});

(async()=>{
 const mem=()=>({data:new Map(),getItem(k){return this.data.get(k)??null;},setItem(k,v){this.data.set(k,v);},removeItem(k){this.data.delete(k);}});
 const src=mem(),dst=mem(),keys=a.privateStores().map(([key])=>key);
 a.saveAccounts(src,{version:1,pairs:[v4Itemized]});a.writePeriodLibrary(src,{version:1,items:[{id:"restore-template",template:boundTemplate}]});a.saveMpReviewHistory(src,savedHistory);
 const record=await a.scoreDbRecord(a.privatePayload(src)),preview=await a.prepareScoreDbRestore(record,dst);
 assert.equal(preview.current.pairs,0);assert.equal(preview.counts.pairs,1);assert.equal(dst.data.size,0);
 dst.setItem(keys[0],"{}");await assert.rejects(a.restoreScoreDbRecord(record,dst,preview));assert.equal(dst.getItem(keys[0]),"{}");
 const repair=await a.prepareScoreDbRestore(record,dst);assert.equal(repair.current,null);
 await assert.rejects(a.restoreScoreDbRecord({...record,savedAt:"2026-01-01T00:00:00Z"},dst,repair));
 await assert.rejects(a.restoreScoreDbRecord({...record,sha256:"0".repeat(64)},dst,repair));
 const restored=await a.restoreScoreDbRecord(record,dst,repair);assert.equal(restored.pairs,1);assert.equal(restored.reviews,1);assert.equal(dst.data.size,5);
 assert.equal(a.accountSummary(a.loadAccounts(dst).pairs[0]).real,615000);
 const rollback=mem(),oldRaw="broken-but-preserved";rollback.setItem(keys[0],oldRaw);
 const failed=await a.prepareScoreDbRestore(record,rollback),write=rollback.setItem;
 rollback.setItem=function(k,v){if(k===keys[4])throw Error("quota");write.call(this,k,v);};
 await assert.rejects(a.restoreScoreDbRecord(record,rollback,failed));assert.equal(rollback.data.size,1);assert.equal(rollback.getItem(keys[0]),oldRaw);
 const incomplete={...record.payload};delete incomplete.periodReviews;
 await assert.rejects(a.prepareScoreDbRestore(await a.scoreDbRecord(incomplete),mem()));
 console.log("IndexedDB recovery: explicit preview, corrupt-source repair, stale target/snapshot rejection, five-store restore and rollback: PASS");
})().catch(e=>{console.error(e);process.exitCode=1;});

const projectionPayload={...a.privatePayload(v4AccountStore),periodLibrary:{version:1,items:[{id:"index-template",template:boundTemplate}]},periodReviews:savedHistory};
const projection=a.scoreIndexRows(projectionPayload);
assert.equal(projection.accounts.length,1);assert.equal(projection.transactions.length,1);assert.equal(projection.matches.length,2);assert.equal(projection.templates.length,1);assert.equal(projection.history.length,1);
const projected=projection.transactions[0];
assert.equal(projected.matchId,v4AccountRecord.matchId);assert.equal(projected.model,18000);assert.equal(projected.real,null);assert.equal(projected.sport,"Football");
const indexFilter=a.scoreIndexFilter({store:"transactions",accountId:v4Pair.id,sport:"Football",market:boundTemplate.bills[0].market,from:"2026-12-02",to:"2026-12-02",size:10});
assert.equal(a.scoreIndexPlan(indexFilter).index,"accountId");assert.ok(a.scoreIndexMatches(projected,indexFilter));
assert.ok(!a.scoreIndexMatches(projected,{...indexFilter,from:"2026-12-03"}));
assert.ok(!a.scoreIndexMatches(projected,{...indexFilter,matchId:"different"}));
assert.equal(a.scoreIndexPlan(a.scoreIndexFilter({from:"2026-12-01"})).index,"date");
assert.equal(a.scoreIndexPlan(a.scoreIndexFilter({market:"AH"})).index,"market");
assert.throws(()=>a.scoreIndexFilter({store:"unknown"}));assert.throws(()=>a.scoreIndexFilter({size:15}));assert.throws(()=>a.scoreIndexFilter({from:"2026-12-04",to:"2026-12-03"}));
assert.equal(new Set(projection.matches.map(r=>r.key)).size,2);
console.log("IndexedDB projection and query planning: independent source references, exact filters, date bounds and null actuals: PASS");
