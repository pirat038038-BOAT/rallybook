
// Isolated browser smoke test on repository assets (not a production deployment).
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path"),http=require("node:http"),assert=require("node:assert/strict");
const root=path.resolve(__dirname,"../dist");
const server=http.createServer((req,res)=>{
 try{const u=new URL(req.url,"http://127.0.0.1");const p=u.pathname.replace(/^\/api\/data\//,"/");const file=path.resolve(root,"."+p);
 if(!file.startsWith(root+path.sep)||!fs.statSync(file).isFile()){res.writeHead(404).end();return;}
 const type=file.endsWith(".js")?"application/javascript":file.endsWith(".html")?"text/html":file.endsWith(".css")?"text/css":file.endsWith(".json")?"application/json":"application/octet-stream";
 res.writeHead(200,{"Content-Type":type});fs.createReadStream(file).pipe(res);
 }catch{res.writeHead(404).end();}
});
(async()=>{
 let browser;
 try{
 await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
 browser=await chromium.launch({headless:true});
 const page=await browser.newPage({acceptDownloads:true}),errors=[];
 page.on("pageerror",e=>errors.push(e.message));page.on("dialog",d=>d.accept());
 await page.goto("http://127.0.0.1:"+server.address().port+"/score-simulation.html");
 await page.waitForSelector("#resultGrid tbody tr");
 assert.equal(await page.locator("#resultGrid tbody tr").count(),30);
 assert.equal(await page.locator("#engineGrid tbody tr").count(),240);
 // Export the generated XLSX and reimport through the actual file input.
 const download=page.waitForEvent("download");await page.locator("#snapshotExcel").click();
 const xlsx=await download;
 // Browser download path may omit the filename; specify it explicitly.
 const xlsxBytes=fs.readFileSync(await xlsx.path());
 await page.locator("#file").setInputFiles({name:"snapshot.xlsx",mimeType:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buffer:xlsxBytes});
 await page.locator("#preview").click();await page.waitForFunction(()=>!document.getElementById("apply").disabled);
 assert.match(await page.locator("#auditBox").innerText(),/860/);
 await page.locator("#apply").click();
 await page.locator("#libraryName").fill("Browser fixture one");await page.locator("#libraryNew").click();
 await page.locator("#libraryName").fill("Browser fixture two");await page.locator("#libraryNew").click();
 assert.equal(await page.locator("#libraryGrid tbody tr").count(),2);
 // Manual archived-score review.
 await page.locator("#actualSource").selectOption({index:1});
 for(const [id,value] of Object.entries({actualMatchId:"browser-match",actualDate:"2026-12-02",actualTeamA:"A",actualTeamB:"B",actualEvidence:"Synthetic browser test"}))await page.locator("#"+id).fill(value);
 for(let i=0;i<4;i++)await page.locator("#actualScore"+i).fill("0");
 await page.locator("#actualConfirm").check();await page.locator("#actualPreview").click();
 assert.equal(await page.locator("#actualBills tbody tr").count(),8);
 assert.equal(await page.locator("#actualChart .actual-chart-column").count(),30);
 assert.equal(await page.locator("#actualChart .actual-chart-bar").count(),60);
 await page.locator("#actualSave").click();assert.equal(await page.locator("#actualHistory tbody tr").count(),1);
 // Existing same-origin archived data, not a new provider call.
 await page.locator("#fixtureDate").fill("2026-12-02");await page.locator("#fixtureLoad").click();
 await page.waitForFunction(()=>document.querySelectorAll("#fixtureGrid tbody tr").length===225);
 // Combine two saved snapshots and verify backup/restore.
 await page.locator("#multiCount").selectOption("2");
 const rows=page.locator("#multiInputs .multi-row");
 for(let i=0;i<2;i++){await rows.nth(i).locator("input").fill("browser-"+i);await rows.nth(i).locator("select").selectOption({index:i+1});}
 await page.locator("#multiUnit").fill("THB");await page.locator("#multiConfirm").check();await page.locator("#multiCalculate").click();
 assert.equal(await page.locator("#multiGrid tbody tr").count(),30);
 await page.locator("#multiName").fill("Browser review");const event=page.waitForEvent("download");await page.locator("#multiBackup").click();
 const json=await event;const buf=fs.readFileSync(await json.path());
 await page.reload();await page.locator("#multiFile").setInputFiles({name:"review.json",mimeType:"application/json",buffer:buf});await page.locator("#multiRestore").click();
 await page.waitForFunction(()=>document.querySelectorAll("#multiGrid tbody tr").length===30);
 assert.equal(await page.locator("#libraryGrid tbody tr").count(),2);
 assert.equal(await page.locator("#actualHistory tbody tr").count(),1);
 
 // Paired ledgers: score snapshot changes only the simulated balance.
 for(const [id,v] of Object.entries({accountName:"Browser pair",accountSimName:"Model",accountRealName:"Reported",accountOpenDate:"2026-12-01",accountSimOpening:"6000",accountRealOpening:"6000"}))await page.locator("#"+id).fill(v);
 await page.locator("#accountCreate").click();await page.locator("#accountScore").selectOption({index:1});
 await page.locator("#accountUnitConfirm").check();await page.locator("#accountLink").click();
 assert.match(await page.locator("#accountMetrics").innerText(),/6,919\.00/);
 assert.match(await page.locator("#accountEntries").innerText(),/รอยอดจริง/);
 await page.locator("#accountPending").selectOption({index:1});
 await page.locator("#accountRealAmount").fill("800");await page.locator("#accountRealDate").fill("2026-12-03");await page.locator("#accountReference").fill("Synthetic receipt");await page.locator("#accountRealConfirm").check();await page.locator("#accountRecordReal").click();
 assert.match(await page.locator("#accountMetrics").innerText(),/6,800\.00/);
 assert.match(await page.locator("#accountMetrics").innerText(),/-119\.00/);
 // As-of account reporting preserves balances independently of match filters.
 await page.locator("#accountFrom").fill("2026-12-01");await page.locator("#accountTo").fill("2026-12-02");await page.locator("#accountReportApply").click();
 assert.match(await page.locator("#accountReportMetrics").innerText(),/6,919\.00/);
 assert.match(await page.locator("#accountMatchGrid").innerText(),/รอตรวจ/);
 assert.equal(await page.locator("#accountBalanceChart svg").count(),1);
 await page.locator("#accountTo").fill("2026-12-03");await page.locator("#accountSport").selectOption("Tennis");await page.locator("#accountReportApply").click();
 assert.equal(await page.locator("#accountMatchGrid tbody tr").count(),0);
 assert.match(await page.locator("#accountReportMetrics").innerText(),/6,800\.00/);
 await page.locator("#accountReportReset").click();
 assert.equal(await page.locator("#accountMatchGrid tbody tr").count(),1);
 // Record a synthetic internal transfer and verify both ledger legs.
 const originalPair=await page.locator("#accountSelect").inputValue();
 for(const [id,v] of Object.entries({accountName:"Destination pair",accountSimName:"Model B",accountRealName:"Reported B",accountOpenDate:"2026-12-01",accountSimOpening:"0",accountRealOpening:"0"}))await page.locator("#"+id).fill(v);
 await page.locator("#accountCreate").click();const destinationPair=await page.locator("#accountSelect").inputValue();
 await page.locator("#transferFrom").selectOption(originalPair);await page.locator("#transferTo").selectOption(destinationPair);await page.locator("#transferSide").selectOption("real");
 await page.locator("#transferDate").fill("2026-12-03");await page.locator("#transferAmount").fill("1000");await page.locator("#transferNote").fill("Synthetic transfer");await page.locator("#transferConfirm").check();await page.locator("#transferRecord").click();
 assert.equal(await page.locator("#transferGrid tbody tr").count(),1);
 assert.match(await page.locator("#accountMetrics").innerText(),/1,000\.00/);
 await page.locator("#accountSelect").selectOption(originalPair);assert.match(await page.locator("#accountMetrics").innerText(),/5,800\.00/);
 // Consolidated balances remain unchanged by internal transfer, and reconciliation is read-only.
 await page.locator("#portfolioAsOf").fill("2026-12-03");await page.locator("#portfolioApply").click();
 assert.equal(await page.locator("#portfolioGrid tbody tr").count(),2);
 assert.match(await page.locator("#portfolioMetrics").innerText(),/6,800\.00/);
 assert.equal(await page.locator("#portfolioChart svg").count(),1);
 assert.equal(await page.locator("#portfolioSportGrid tbody tr").count(),1);
 await page.locator("#reconcileDate").fill("2026-12-03");await page.locator("#reconcileStatement").fill("5800");await page.locator("#reconcileRun").click();
 assert.match(await page.locator("#reconcileStatus").innerText(),/ยอดตรงกัน/);
 await page.locator("#reconcileStatement").fill("5700");await page.locator("#reconcileRun").click();
 assert.match(await page.locator("#reconcileStatus").innerText(),/ยอดไม่ตรง/);
 assert.match(await page.locator("#accountMetrics").innerText(),/5,800\.00/);
 await page.locator("#portfolioAsOf").fill("2026-12-02");await page.locator("#portfolioApply").click();assert.match(await page.locator("#portfolioMetrics").innerText(),/6,000\.00/);
 // Bill audit uses the frozen Score Real record, with no allocation of real amounts to bills.
 await page.locator("#ledgerAuditDate").fill("2026-12-02");await page.locator("#ledgerAuditApply").click();
 assert.equal(await page.locator("#ledgerBillGrid tbody tr").count(),8);
 assert.equal(await page.locator("#ledgerPendingGrid tbody tr").count(),1);
 await page.locator("#ledgerAuditDate").fill("2026-12-03");await page.locator("#ledgerAuditMarket").selectOption("AH");await page.locator("#ledgerAuditApply").click();
 assert.equal(await page.locator("#ledgerBillGrid tbody tr").count(),2);
 assert.equal(await page.locator("#ledgerPendingGrid tbody tr").count(),0);
 assert.match(await page.locator("#ledgerAuditMetrics").innerText(),/800\.00/);
 assert.equal(await page.locator("#ledgerLeagueGrid tbody tr").count(),1);
 const auditDownload=page.waitForEvent("download");await page.locator("#ledgerAuditExport").click();assert.match((await auditDownload).suggestedFilename(),/score-ledger-audit/);
 // Backup nonempty collections in the actual browser and verify password rejection and restore.
 const secret="Synthetic browser backup 2026!";
 await page.locator("#privatePass").fill(secret);await page.locator("#privatePassConfirm").fill(secret);
 const archiveEvent=page.waitForEvent("download");await page.locator("#privateExport").click();
 const privateFile=await archiveEvent, privateBytes=fs.readFileSync(await privateFile.path());
 assert.equal(JSON.parse(privateBytes.toString()).cipher,"AES-256-GCM");
 assert.ok(!privateBytes.toString().includes("Browser fixture one"));
 await page.evaluate(()=>{localStorage.removeItem("rallybook.score-simulation.library.v1");localStorage.removeItem("rallybook.score-simulation.actual.v1");localStorage.removeItem("rallybook.score-simulation.accounts.v1");});await page.reload();
 assert.equal(await page.locator("#libraryGrid tbody tr").count(),0);
 await page.locator("#privateFile").setInputFiles({name:"private.json",mimeType:"application/json",buffer:privateBytes});
 await page.locator("#privateRestorePass").fill("Wrong browser password 2026");await page.locator("#privatePreview").click();
 await page.waitForFunction(()=>document.getElementById("privateStatus").textContent.includes("รหัสผ่านไม่ถูกต้อง"));
 assert.equal(await page.locator("#privateApply").isDisabled(),true);
 await page.locator("#privateRestorePass").fill(secret);await page.locator("#privatePreview").click();await page.waitForFunction(()=>!document.getElementById("privateApply").disabled);
 assert.equal(await page.locator("#libraryGrid tbody tr").count(),0);
 await page.locator("#privateApply").click();
 assert.equal(await page.locator("#libraryGrid tbody tr").count(),2);assert.equal(await page.locator("#actualHistory tbody tr").count(),1);
 await page.locator("#accountSelect").selectOption(originalPair);assert.match(await page.locator("#accountMetrics").innerText(),/5,800\.00/);assert.equal(await page.locator("#transferGrid tbody tr").count(),1);
 console.log("Browser encrypted private backup and paired accounts restore: PASS");

 // Extended score lab, editable formula and automatic recalculation.
 assert.equal(await page.locator("#advScoreGrid tbody tr").count(),30);
 await page.locator("#advBaseA").fill("2");await page.locator("#advBaseB").fill("1");
 await page.locator("#advScoreGrid tbody tr").first().locator("input").first().fill("X+2");
 assert.match(await page.locator("#advResultGrid tbody tr").first().innerText(),/4:1/);
 await page.locator("#advCount").fill("60");await page.locator("#advMode").selectOption("offset");await page.locator("#advSpanA").fill("9");await page.locator("#advSpanB").fill("9");await page.locator("#advGenerate").click();
 assert.equal(await page.locator("#advResultGrid tbody tr").count(),60);
 await page.locator("#advAddBill").click();assert.equal(await page.locator("#advBillGrid tbody tr").count(),9);
 await page.locator("#advBillGrid tbody tr").last().locator("select").first().selectOption("BTTS");
 assert.equal(await page.locator("#advDetailGrid tbody tr").count(),9);
 await page.locator("#advScoreGrid tbody tr").first().locator("input").first().fill("X-99");assert.equal(await page.locator("#advExport").isDisabled(),true);
 await page.locator("#advScoreGrid tbody tr").first().locator("input").first().fill("X");assert.equal(await page.locator("#advExport").isDisabled(),false);
 console.log("Advanced score lab browser formulas, auto mode, market edits and invalid-input checks: PASS");
 // Multi-period profiles and scoped markets.
 assert.equal(await page.locator("#mpScoreGrid tbody tr").count(),30);
 const mpBase=page.locator("#mpBaseGrid tbody tr");
 await mpBase.nth(0).locator("input").first().fill("1");
 await mpBase.nth(1).locator("input").last().fill("2");
 assert.match(await page.locator("#mpResultGrid tbody tr").first().innerText(),/1:2/);
 await page.locator("#mpSport").selectOption("Basketball");await page.locator("#mpProfileApply").click();
 assert.equal(await page.locator("#mpBaseGrid tbody tr").count(),4);
 await page.locator("#mpCount").fill("60");await page.locator("#mpPhase").selectOption("3");await page.locator("#mpGenerate").click();
 assert.equal(await page.locator("#mpResultGrid tbody tr").count(),60);
 await page.locator("#mpSport").selectOption("Tennis");await page.locator("#mpCountPeriods").fill("3");await page.locator("#mpMetric").selectOption("Units won");await page.locator("#mpProfileApply").click();
 assert.equal(await page.locator("#mpBaseGrid tbody tr").count(),3);
 await page.locator("#mpScoreGrid tbody tr").first().locator("input").first().fill("X-1");assert.equal(await page.locator("#mpExport").isDisabled(),true);
 await page.locator("#mpScoreGrid tbody tr").first().locator("input").first().fill("X+1");assert.equal(await page.locator("#mpExport").isDisabled(),false);
 console.log("Multi-period lab browser sport profiles, automatic generation and formula validation: PASS");
 // In-play observation locks previous periods and retains full versus remaining basis.
 await page.locator("#mpSport").selectOption("Football");await page.locator("#mpProfileApply").click();
 await page.locator("#mpBaseGrid tbody tr").first().locator("input").first().fill("1");
 await page.locator("#mpLivePhase").selectOption("1");await page.locator("#mpLiveClock").fill("นาที 60");await page.locator("#mpLiveApply").click();
 assert.match(await page.locator("#mpLiveStatus").innerText(),/นาที 60/);
 assert.equal(await page.locator("#mpBaseGrid tbody tr").first().locator("input").first().isDisabled(),true);
 assert.equal(await page.locator("#mpScoreGrid tbody tr").first().locator("input").first().isDisabled(),true);
 const bill=page.locator("#mpBillGrid tbody tr").first();
 await bill.locator("select").nth(1).selectOption("AH");
 await bill.locator("input").nth(1).fill("-0.5");await bill.locator("input").nth(4).fill("1.9");await bill.locator("input").nth(5).fill("200");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/180\.00/);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/380\.00/);
 await page.locator("#mpBillGrid tbody tr").first().locator("select").nth(3).selectOption("REMAINING");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/-200\.00/);
 // Advance a manual observation and preserve the old bill's reference.
 await page.locator("#mpNextPhase").selectOption("1");
 await page.locator("#mpNextClock").fill("นาที 70");
 await page.locator("#mpAdvanceGrid tbody tr").nth(1).locator("input").first().fill("1");
 await page.locator("#mpAdvance").click();
 assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),2);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/นาที 60/);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/180\.00/);
 await page.locator("#mpBillGrid tbody tr").first().locator("select").last().selectOption("CURRENT");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/นาที 70/);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/-200\.00/);
 // Download and restore a portable template with both observations.
 await page.locator("#mpTemplateName").fill("Browser score template");
 const templateEvent=page.waitForEvent("download");await page.locator("#mpTemplateSave").click();
 const templateFile=await templateEvent,templateBytes=fs.readFileSync(await templateFile.path());
 const templateObject=JSON.parse(templateBytes.toString());assert.equal(templateObject.history.length,2);
 await page.locator("#mpLiveClear").click();assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),0);
 await page.locator("#mpTemplateFile").setInputFiles({name:"template.json",mimeType:"application/json",buffer:templateBytes});
 await page.locator("#mpTemplatePreview").click();await page.waitForFunction(()=>!document.getElementById("mpTemplateApply").disabled);
 assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),0);
 await page.locator("#mpTemplateApply").click();
 assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),2);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/นาที 70/);
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/-200\.00/);
 console.log("Portable multi-period template browser round-trip: PASS");
 // Browser-local collection persists across reload, and opens only after confirmation.
 await page.locator("#mpLibrarySave").click();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),1);
 await page.locator("#mpTemplateName").fill("Second local template");await page.locator("#mpLibrarySave").click();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),2);
 await page.locator("#mpLibraryQuery").fill("Second local");
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),1);
 await page.reload();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),2);
 await page.locator("#mpLibraryQuery").fill("Browser score template");
 await page.locator("#mpLibrarySelect").selectOption({index:1});await page.locator("#mpLibraryOpen").click();
 assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),0);
 await page.locator("#mpTemplateApply").click();assert.equal(await page.locator("#mpHistoryGrid tbody tr").count(),2);
 await page.locator("#mpLibraryQuery").fill("Second local");await page.locator("#mpLibrarySelect").selectOption({index:1});await page.locator("#mpLibraryDelete").click();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),0);
 await page.locator("#mpLibraryQuery").fill("");assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),1);
 console.log("Local period template collection browser persistence and preview restore: PASS");
 await page.locator("#mpLiveClear").click();
 assert.equal(await page.locator("#mpBaseGrid tbody tr").first().locator("input").first().isDisabled(),false);
 console.log("In-play manual snapshot and full/remaining return browser test: PASS");
 // Score rule report is independent of the model calculation and updates with profile choice.
 await page.locator("#mpSport").selectOption("Tennis");await page.locator("#mpCountPeriods").fill("3");await page.locator("#mpMetric").selectOption("Units won");await page.locator("#mpProfileApply").click();
 const scoreCells=page.locator("#mpScoreGrid tbody tr").first().locator("input");
 for(const [i,v] of ["6","4","7","6","0","0"].entries())await scoreCells.nth(i).fill(v);
 await page.locator("#mpTennisFormat").selectOption("3");assert.match(await page.locator("#mpRuleGrid tbody tr").first().innerText(),/COMPLETE/);
 assert.equal(await page.locator("#mpRuleGrid tbody tr").count(),30);
 await scoreCells.nth(4).fill("6");await scoreCells.nth(5).fill("4");
 assert.match(await page.locator("#mpRuleGrid tbody tr").first().innerText(),/INVALID/);
 await page.locator("#mpTennisFormat").selectOption("5");
 assert.match(await page.locator("#mpRuleGrid tbody tr").first().innerText(),/COMPLETE/);
 assert.equal(await page.locator("#mpResultGrid tbody tr").count(),30);
 console.log("Score rule audit browser profile and sequence diagnostics: PASS");
 await page.locator("#mpRuleFilter").selectOption("COMPLETE");
 assert.equal(await page.locator("#mpResultGrid tbody tr").count(),1);
 await page.locator("#mpRuleFilter").selectOption("OVERTIME REQUIRED");
 assert.equal(await page.locator("#mpResultGrid tbody tr").count(),0);
 await page.locator("#mpRuleFilter").selectOption("ALL");
 assert.equal(await page.locator("#mpResultGrid tbody tr").count(),30);
 await page.locator("#mpBillGrid tbody tr").first().locator("select").nth(1).selectOption("EH");
 await page.locator("#mpBillGrid tbody tr").first().locator("select").nth(2).selectOption("X");
 await page.locator("#mpBillGrid tbody tr").first().locator("input").nth(1).fill("-3");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/WIN/);
 await page.locator("#mpTemplateName").fill("Rule settings test");await page.locator("#mpLibrarySave").click();
 await page.locator("#mpTennisFormat").selectOption("3");await page.locator("#mpLibraryOpen").click();await page.locator("#mpTemplateApply").click();
 assert.equal(await page.locator("#mpTennisFormat").inputValue(),"5");
 console.log("European handicap, status filter and rule profile restore browser test: PASS");
 // Explicit units must wait for a complete match under the selected profile.
 await page.locator("#mpTennisFormat").selectOption("3");
 await page.locator("#mpScoreGrid tbody tr").first().locator("input").nth(4).fill("0");
 await page.locator("#mpScoreGrid tbody tr").first().locator("input").nth(5).fill("0");
 const mixedFirst=page.locator("#mpBillGrid tbody tr").first();
 await mixedFirst.locator("select").nth(4).selectOption("COMPLETED_UNITS");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/2:0/);
 await page.locator("#mpAddBill").click();
 const mixedSecond=page.locator("#mpBillGrid tbody tr").nth(1);
 await mixedSecond.locator("select").nth(4).selectOption("RAW");
 assert.match(await page.locator("#mpDetailGrid tbody tr").nth(1).innerText(),/13:10/);
 await page.locator("#mpTennisFormat").selectOption("5");
 assert.match(await page.locator("#mpDetailGrid tbody tr").first().innerText(),/UNRESOLVED PARTIAL/);
 await page.locator("#mpTemplateName").fill("Mixed units template");await page.locator("#mpLibrarySave").click();
 await page.locator("#mpLibraryOpen").click();await page.locator("#mpTemplateApply").click();
 assert.equal(await page.locator("#mpBillGrid tbody tr").first().locator("select").nth(4).inputValue(),"COMPLETED_UNITS");
 console.log("Mixed score unit controls and unresolved guard browser test: PASS");
 // Chart uses the same diagnostic filter, retains nulls, and pages alternatives without summing them.
 await page.locator("#mpSport").selectOption("Football");await page.locator("#mpProfileApply").click();
 await page.locator("#mpCount").fill("60");await page.locator("#mpPhase").selectOption("1");await page.locator("#mpGenerate").click();
 assert.equal(await page.locator("#mpNetChart [data-point]").count(),30);
 assert.equal(await page.locator("#mpNetChart [data-indicator]").count(),30);
 await page.locator("#mpChartPage").selectOption("2");
 assert.equal(await page.locator("#mpNetChart [data-point]").first().getAttribute("data-point"),"31");
 await page.locator("#mpAddBill").click();await page.locator("#mpBillGrid tbody tr").nth(1).locator("select").nth(1).selectOption("OU");
 await page.locator("#mpChartMarket").selectOption("OU");
 assert.equal(await page.locator("#mpChartPage").inputValue(),"1");
 assert.equal(await page.locator("#mpMarketBreakdown tbody tr").count(),2);
 await page.locator("#mpRuleFilter").selectOption("INVALID");
 assert.equal(await page.locator("#mpNetChart [data-point]").count(),0);
 await page.locator("#mpRuleFilter").selectOption("ALL");
 assert.equal(await page.locator("#mpNetChart [data-point]").count(),30);
 console.log("Scenario chart browser indicators, paging, market and rule filtering: PASS");
 // V4 archive selection and retrospective review preserve a separate saved source.
 await page.locator("#mpFixtureDate").fill("2026-12-02");await page.locator("#mpFixtureLoad").click();
 await page.waitForFunction(()=>document.querySelectorAll("#mpFixtureGrid tbody tr").length>0);
 await page.locator("#mpFixtureGrid tbody button:not([disabled])").first().click();
 assert.match(await page.locator("#mpFixtureBinding").innerText(),/football:2026-12-02:/);
 await page.locator("#mpTemplateName").fill("Archive retrospective test");await page.locator("#mpLibrarySave").click();
 await page.locator("#mpReviewRefresh").click();
 await page.locator("#mpReviewSource").selectOption({label:"Archive retrospective test · Football"});
 assert.equal(await page.locator("#mpReviewMatch").getAttribute("readonly"),"");
 for(const [i,v] of ["0","0","1","0"].entries())await page.locator("#mpReviewScore"+i).fill(v);
 await page.locator("#mpReviewEvidence").fill("Synthetic retrospective browser test");
 await page.locator("#mpReviewConfirm").check();await page.locator("#mpReviewRun").click();
 assert.match(await page.locator("#mpReviewMetrics").innerText(),/100\.00/);
 assert.equal(await page.locator("#mpReviewCompare tbody tr").count(),30);
 assert.equal(await page.locator("#mpReviewExport").isDisabled(),false);
 await page.locator("#mpReviewSave").click();assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),1);
 await page.locator("#mpReviewSave").click();assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),1);
 await page.locator("#mpReviewScore2").fill("2");assert.equal(await page.locator("#mpReviewExport").isDisabled(),true);
 await page.reload();assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),1);
 await page.locator("#mpReviewHistorySelect").selectOption({index:1});await page.locator("#mpReviewHistoryOpen").click();
 assert.match(await page.locator("#mpReviewMetrics").innerText(),/100\.00/);
 assert.equal(await page.locator("#mpReviewCompare tbody tr").count(),30);
 // V4 review and template collections are included in the encrypted backup.
 await page.locator("#privatePass").fill(secret);await page.locator("#privatePassConfirm").fill(secret);
 const v4Event=page.waitForEvent("download");await page.locator("#privateExport").click();
 const v4File=await v4Event,v4Bytes=fs.readFileSync(await v4File.path());
 assert.ok(!v4Bytes.toString().includes("Archive retrospective test"));
 const v4TemplateCount=await page.locator("#mpLibraryGrid tbody tr").count();
 await page.evaluate(()=>{localStorage.removeItem("rallybook.multi-period-template.library.v1");localStorage.removeItem("rallybook.multi-period-review.history.v1");});
 await page.reload();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),0);assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),0);
 await page.locator("#privateFile").setInputFiles({name:"v4-backup.json",mimeType:"application/json",buffer:v4Bytes});
 await page.locator("#privateRestorePass").fill(secret);await page.locator("#privatePreview").click();
 await page.waitForFunction(()=>!document.getElementById("privateApply").disabled);
 assert.match(await page.locator("#privatePreviewGrid").innerText(),/Score Real History V4/);
 await page.locator("#privateApply").click();
 assert.equal(await page.locator("#mpLibraryGrid tbody tr").count(),v4TemplateCount);
 assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),1);
 await page.locator("#mpReviewHistorySelect").selectOption({index:1});await page.locator("#mpReviewHistoryOpen").click();
 assert.match(await page.locator("#mpReviewMetrics").innerText(),/100\.00/);
 console.log("V4 encrypted backup browser restore of templates and retrospective history: PASS");
 // Post the frozen retrospective review to the existing account model, not the reported actual side.
 for(const [id,value] of Object.entries({accountName:"V4 model pair",accountSimName:"V4 simulation",accountRealName:"V4 reported",accountOpenDate:"2026-12-01",accountSimOpening:"6000",accountRealOpening:"6000"}))await page.locator("#"+id).fill(value);
 await page.locator("#accountCreate").click();
 await page.locator("#accountV4Source").selectOption({index:1});
 await page.locator("#accountV4Confirm").check();await page.locator("#accountV4Link").click();
 assert.match(await page.locator("#accountEntries").innerText(),/Score Real V4/);
 assert.match(await page.locator("#accountMetrics").innerText(),/6,100\.00/);
 assert.match(await page.locator("#accountMetrics").innerText(),/6,000\.00/);
 await page.locator("#accountV4Confirm").check();await page.locator("#accountV4Link").click();
 assert.equal(await page.locator("#accountEntries tbody tr").count(),1);
 await page.locator("#accountBillActualEntry").selectOption({index:1});
 await page.locator("#actualBillAmount0").fill("80");await page.locator("#actualBillRef0").fill("Synthetic item receipt");
 await page.locator("#accountBillActualDate").fill("2026-12-03");await page.locator("#accountBillActualReference").fill("Synthetic V4 receipt");
 await page.locator("#accountBillActualConfirm").check();await page.locator("#accountBillActualApply").click();
 assert.equal(await page.locator("#accountBillActualApply").isDisabled(),true);
 assert.equal(await page.locator("#accountPending option").count(),1);
 assert.match(await page.locator("#accountBillActualGrid").innerText(),/80\.00/);
 console.log("Itemized actual browser confirmation and no second posting: PASS");
 assert.match(await page.locator("#accountMetrics").innerText(),/6,080\.00/);
 console.log("V4 account bridge browser separate actual confirmation and duplicate protection: PASS");
 await page.locator("#mpReviewHistoryQuery").fill("no-such-match");assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),0);
 await page.locator("#mpReviewHistoryQuery").fill("");await page.locator("#mpReviewHistorySelect").selectOption({index:1});await page.locator("#mpReviewHistoryDelete").click();
 assert.equal(await page.locator("#mpReviewHistoryGrid tbody tr").count(),0);
 console.log("Retrospective history browser persistence, duplicate, reopen and delete: PASS");
 console.log("Archive match binding and independent retrospective review browser test: PASS");
 assert.deepEqual(errors,[]);console.log("Browser XLSX round-trip, local library, Score Real, archive read, multi-match backup/restore: PASS");
 }finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exitCode=1;});
