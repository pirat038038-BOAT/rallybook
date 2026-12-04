// Browser smoke test; no user workbook is committed. Optional exact workbook: node ... /path/file.xlsx
const {chromium}=require("playwright");
const assert=require("node:assert/strict"),fs=require("node:fs"),http=require("node:http"),path=require("node:path"),os=require("node:os"),cp=require("node:child_process");
const root=path.resolve(__dirname,"../dist");
const allowed=new Set(["odds-profit-studio.html","runtime-data.js","odds-profit-core.js","odds-profit-import.js","excel-export.js","hub-core.js"]);
const fixtureRequests=[];let fixtureFail=false;
const server=http.createServer((req,res)=>{const p=new URL(req.url,"http://localhost").pathname.replace(/^\/api\/data\//,"").replace(/^\//,"");
 if(p==="sports-daily/football/2026-12-03.json.gz"){fixtureRequests.push(req.method);if(fixtureFail){res.writeHead(503);res.end("fixture unavailable");return;}res.setHeader("Content-Type","application/json");res.end(require("node:zlib").gzipSync(JSON.stringify({sport:"football",date:"2026-12-03",matches:[{id:"f-1",date:"2026-12-03",a:"Alpha FC",b:"Beta FC",competition:"Demo League",country:"TH",time:"12:00",status:"scheduled"}]})));return;}
 if(p==="odds-history/football/2026-12-03.json.gz"){const base={matchId:"f-1",sport:"football",a:"Alpha FC",b:"Beta FC",market:"1x2",period:"full",unit:"match",bookmaker:"Demo Book",provider:"Demo Source",phase:"opening",checkedAt:"2026-12-03T00:00:00Z"};res.setHeader("Content-Type","application/json");res.end(require("node:zlib").gzipSync(JSON.stringify({sport:"football",date:"2026-12-03",records:[{...base,selection:"1",price:2},{...base,selection:"X",price:3},{...base,selection:"2",price:4},{...base,matchId:"other",selection:"1",price:5}]})));return;}
 if(p==="sports-daily/basketball/2026-12-03.json.gz"){res.setHeader("Content-Type","application/json");res.end(require("node:zlib").gzipSync(JSON.stringify({sport:"basketball",date:"2026-12-03",matches:[{id:"b-1",date:"2026-12-03",a:"Alpha BC",b:"Beta BC",competition:"Demo League",country:"TH",time:"12:00",status:"completed",winner:1,score:[80,70],provider:"Demo Source",checkedAt:"2026-12-03T05:30:00Z"}]})));return;}
 if(p==="odds-history/basketball/2026-12-03.json.gz"){const base={matchId:"b-1",sport:"basketball",a:"Alpha BC",b:"Beta BC",market:"moneyline",period:"full",unit:"match",bookmaker:"Demo Book",provider:"Demo Source",phase:"opening",checkedAt:"2026-12-03T00:00:00Z"};res.setHeader("Content-Type","application/json");res.end(require("node:zlib").gzipSync(JSON.stringify({sport:"basketball",date:"2026-12-03",records:[{...base,selection:"A",price:2},{...base,selection:"B",price:2.1}]})));return;}
 if(!allowed.has(p)){res.writeHead(404);res.end();return;}
 res.setHeader("Content-Type",p.endsWith(".js")?"application/javascript":"text/html; charset=utf-8");res.end(fs.readFileSync(path.join(root,p)));});
(async()=>{
 let browser;const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"profit-browser-"));
 try{
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  const origin="http://127.0.0.1:"+server.address().port;
  browser=await chromium.launch({headless:true});
  const ctx=await browser.newContext({acceptDownloads:true});
  const external=[];await ctx.route("**/*",r=>{if(r.request().url().startsWith(origin+"/"))return r.continue();external.push(r.request().url());return r.abort();});
  const page=await ctx.newPage(),errors=[];page.on("pageerror",e=>errors.push(e.message));page.on("dialog",d=>d.accept());
  await page.goto(origin+"/odds-profit-studio.html");
  const click=label=>page.getByRole("button",{name:label,exact:true}).click();
  const status=async t=>page.locator("#message").filter({hasText:t}).waitFor({state:"visible"});
  assert.equal(await page.locator("#tabs button").count(),19);
  await click("13 Import Export");
  const fixture=process.argv[2]||path.join(tmp,"fixture.xlsx");
  if(!process.argv[2]){
   const bytes=await page.evaluate(()=>Array.from(window.RallybookExcel.workbook([
    {name:"01 Inputs",rows:[[],[],[],[],[],...fields.map(([k,l])=>[l,defaults()[k]])]},
    {name:"11 Bet Log",rows:[[],[],[],[],[],columns,["FIXTURE-1","2026-01-01","Tennis","Match Winner","A",2,100,"Win","","","Test","T-001","TH","Sample Tennis","Alpha","Beta"],["FIXTURE-2","2026-01-02","Football","1X2","Home",1.9,50,"Pending","","","Test"]]}
   ])));
   const stored=path.join(tmp,"stored.xlsx");fs.writeFileSync(stored,Buffer.from(bytes));
   const z=cp.spawnSync("python3",["-c","import zipfile,sys\nwith zipfile.ZipFile(sys.argv[1]) as a, zipfile.ZipFile(sys.argv[2],'w',compression=zipfile.ZIP_DEFLATED) as b:\n for n in a.namelist(): b.writestr(n,a.read(n))",stored,fixture],{encoding:"utf8"});
   assert.equal(z.status,0,z.stderr);
  }
  async function preview(file,mode="append"){await page.getByLabel("Studio import mode",{exact:true}).selectOption(mode);await page.getByLabel("Studio import file",{exact:true}).setInputFiles(file);await click("Preview / Validate");await status("Preview เท่านั้น");}
  await preview(fixture);assert.equal(await page.getByRole("button",{name:"ยืนยันนำเข้า"}).isEnabled(),true);await click("ยืนยันนำเข้า");await status("นำเข้า ");
  const before=await page.evaluate(()=>JSON.stringify({inputs:x,log:rows}));
  assert.ok(JSON.parse(before).log.length>0);
  if(process.argv[2]){assert.equal(JSON.parse(before).log.length,5);assert.ok(Math.abs(await page.evaluate(()=>review(rows).cumulative)-570)<1e-7);}
  else {assert.equal(JSON.parse(before).log.length,2);assert.equal(await page.evaluate(()=>review(rows).cumulative),100);}
  // Duplicates must block Append without mutating state.
  await preview(fixture);assert.equal(await page.getByRole("button",{name:"ยืนยันนำเข้า"}).isEnabled(),false);
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  async function download(label){const p=page.waitForEvent("download");await click(label);const d=await p;const dest=path.join(tmp,d.suggestedFilename());await d.saveAs(dest);return dest;}
  const formulaXlsx=await download("Export Excel 2024 · Formula");
  const inspectFormula=String.raw`import zipfile,sys,json,xml.etree.ElementTree as E
with zipfile.ZipFile(sys.argv[1]) as z:
    ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    wb=E.fromstring(z.read('xl/workbook.xml'))
    sheets=[E.fromstring(z.read('xl/worksheets/sheet%d.xml'%i)) for i in range(1,16)]
    def cell(i,ref):
        return sheets[i].find('.//x:c[@r="'+ref+'"]',ns)
    def formula(i,ref):
        return cell(i,ref).findtext('x:f',None,ns)
    def value(i,ref):
        return cell(i,ref).findtext('x:v',None,ns)
    all_f=[f.text for s in sheets for f in s.findall('.//x:f',ns)]
    cns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','xdr':'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'}
    charts={n:E.fromstring(z.read(n)) for n in z.namelist() if n.startswith('xl/charts/chart') and n.endswith('.xml')}
    chart_info={n:{'scatter':c.find('.//c:scatterChart',cns) is not None,'bar':c.find('.//c:barChart',cns) is not None,'refs':[f.text for f in c.findall('.//c:f',cns)]} for n,c in charts.items()}
    anchors=[len(E.fromstring(z.read('xl/drawings/drawing%d.xml'%i)).findall('xdr:twoCellAnchor',cns)) for i in [1,13]]

    print(json.dumps({'count':len(all_f),'calc':wb.find('x:calcPr',ns).attrib,'input':formula(1,'B6'),'odds':formula(2,'B8'),'scenario':formula(5,'B506'),'bet':formula(11,'I7'),'notes':formula(11,'K7'),'cache':value(11,'I7'),'logRows':len(sheets[11].findall('.//x:row',ns)),'charts':chart_info,'anchors':anchors,'filter':sheets[11].find('x:autoFilter',ns).attrib['ref'],'dropdowns':[d.attrib['sqref'] for d in sheets[11].findall('.//x:dataValidation',ns) if d.attrib['type']=='list'],'conditionalCount':len(sheets[11].findall('.//x:cfRule',ns)),'dxfCount':len(E.fromstring(z.read('xl/styles.xml')).findall('.//x:dxf',ns)),'calendarFilter':formula(0,'B58'),'calendarDate':formula(12,'L20'),'calendarMatch':formula(12,'M20'),'sharedMask':formula(12,'N20'),'compareValidation':formula(0,'B191'),'compareOverlap':formula(0,'B192'),'statusDropdown':any(d.attrib['sqref']=='E54' and d.attrib['type']=='list' for d in sheets[0].findall('.//x:dataValidation',ns)),'unsafe':any('[' in f or 'HYPERLINK(' in f or 'WEBSERVICE(' in f for f in all_f)}))
`;
  const formulaMeta=JSON.parse(cp.execFileSync("python",["-c",inspectFormula,formulaXlsx],{encoding:"utf8"}));
  assert.ok(formulaMeta.count>4300);assert.equal(formulaMeta.calc.fullCalcOnLoad,"1");
  assert.equal(formulaMeta.input,null);assert.equal(formulaMeta.notes,null);
  assert.ok(formulaMeta.odds.includes("'01 Inputs'!"));assert.ok(formulaMeta.scenario.includes("500<="));assert.ok(formulaMeta.bet.includes("Half Win"));assert.equal(formulaMeta.unsafe,false);
  assert.ok(formulaMeta.logRows>=206);assert.equal(formulaMeta.dropdowns.length,2);assert.equal(formulaMeta.conditionalCount,7);assert.equal(formulaMeta.dxfCount,4);
  assert.equal(Object.keys(formulaMeta.charts).length,12);assert.deepEqual(formulaMeta.anchors,[8,4]);for(let i=3;i<=8;i++)assert.ok(formulaMeta.charts["xl/charts/chart1-"+i+".xml"].bar);assert.ok(formulaMeta.charts["xl/charts/chart1-3.xml"].bar);
  assert.ok(formulaMeta.charts["xl/charts/chart1.xml"].bar);assert.ok(formulaMeta.charts["xl/charts/chart1-2.xml"].bar);
  assert.ok(formulaMeta.charts["xl/charts/chart13.xml"].scatter);assert.ok(formulaMeta.charts["xl/charts/chart13-2.xml"].refs.some(v=>v.startsWith("'12 Profit Review'!$J$20:")));
  assert.equal(formulaMeta.filter,"A6:R"+formulaMeta.logRows);assert.ok(formulaMeta.calendarFilter.includes("INVALID FILTER"));assert.ok(formulaMeta.calendarDate.includes("yyyy-mm-dd"));assert.ok(formulaMeta.calendarMatch.includes("00 Dashboard"));assert.ok(formulaMeta.sharedMask.includes("E52")&&formulaMeta.sharedMask.includes("E53")&&formulaMeta.sharedMask.includes("E54"));assert.ok(formulaMeta.compareValidation.includes("INVALID FILTER"));assert.ok(formulaMeta.compareOverlap.includes("OVERLAP"));assert.equal(formulaMeta.statusDropdown,true);

  await preview(formulaXlsx,"replace");await click("ยืนยันนำเข้า");assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  const fullXlsx=await download("Export Excel (.xlsx) · 15 sheets");
  const fullNames=JSON.parse(cp.execFileSync("python",["-c","import zipfile,sys,json,xml.etree.ElementTree as E; z=zipfile.ZipFile(sys.argv[1]); root=E.fromstring(z.read(\"xl/workbook.xml\")); print(json.dumps([e.attrib[\"name\"] for e in root.findall(\".//{*}sheet\")]))",fullXlsx],{encoding:"utf8"}));assert.equal(fullNames.length,15);assert.equal(fullNames[0],"00 Dashboard");assert.equal(fullNames[14],"14 Guide Tests");
  await preview(fullXlsx,"replace");await click("ยืนยันนำเข้า");assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  const xlsx=await download("Export Excel (.xlsx) · 3 sheets"),json=await download("สำรอง Inputs + Log JSON");
  assert.equal(fs.readFileSync(xlsx).readUInt32LE(0),0x04034b50);
  await page.reload();await click("13 Import Export");
  await preview(xlsx,"replace");await click("ยืนยันนำเข้า");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await page.reload();await click("13 Import Export");
  await preview(json,"replace");await click("ยืนยันนำเข้า");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await click("12 Profit Review");assert.ok(await page.locator("#panels svg").count()>=2);
  if(!process.argv[2]){
   await page.getByLabel("กีฬา",{exact:true}).selectOption("Tennis");
   await click("ใช้ตัวกรอง");
   assert.ok((await page.locator("#panels").innerText()).includes("แสดง 1 / 2 รายการ"));
   await page.getByLabel("ประเทศ",{exact:true}).selectOption("TH");await page.getByLabel("จัดกลุ่ม",{exact:true}).selectOption("week");await click("ใช้ตัวกรอง");assert.ok((await page.locator("#panels").innerText()).includes("2026-W01"));
   await page.getByLabel("ช่วงสรุปตามเวลา",{exact:true}).selectOption("quarter");
   await page.getByLabel("ลำดับรายการ",{exact:true}).selectOption("date");await click("ใช้ตัวกรอง");
   const periodCsv=await download("Export CSV · ตามช่วงเวลา");const periodText=fs.readFileSync(periodCsv,"utf8");assert.ok(periodText.includes("Cumulative ROI"));assert.ok(/202[56]-Q[14]/.test(periodText));
   await page.getByText("เปรียบเทียบผลระหว่าง 2 ช่วงเวลา",{exact:true}).click();
   await page.getByLabel("Period A from",{exact:true}).fill("2025-12-29");await page.getByLabel("Period A to",{exact:true}).fill("2026-01-01");
   await page.getByLabel("Period B from",{exact:true}).fill("2026-01-01");await page.getByLabel("Period B to",{exact:true}).fill("2026-01-31");
   await click("เปรียบเทียบช่วงเวลา");assert.ok((await page.locator("#panels").innerText()).includes("ช่วงเวลาซ้อนกัน"));
   const compareCsv=await download("Export CSV · Period Comparison");const compareText=fs.readFileSync(compareCsv,"utf8");assert.ok(compareText.includes("B minus A"));assert.ok(compareText.includes("Tennis"));
   const filtered=await download("Export CSV · ตามตัวกรอง");
   assert.ok(fs.readFileSync(filtered,"utf8").includes("FIXTURE-1"));
   assert.ok(!fs.readFileSync(filtered,"utf8").includes("FIXTURE-2"));
   await click("ล้างตัวกรอง");
  }
  await click("13 Import Export");await click("บันทึกบนเครื่องนี้");await status("บันทึก snapshot บนเบราว์เซอร์แล้ว");
  await page.reload();await click("13 Import Export");
  assert.equal(await page.evaluate(()=>rows.length),0);
  await click("โหลดข้อมูลที่บันทึก");await status("โหลดข้อมูลที่บันทึกแล้ว");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await click("ลบข้อมูลที่บันทึกบนเครื่องนี้");await status("ลบ snapshot แล้ว");
  assert.equal(await page.evaluate(()=>localRequest("get")),undefined);
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await click("11 Bet Log");
  await page.getByText("ค้นหาการแข่งขันจาก Rallybook (อ่านอย่างเดียว)",{exact:true}).click();
  await page.getByLabel("Fixture sport",{exact:true}).selectOption("football");
  await page.getByLabel("Fixture date",{exact:true}).fill("2026-12-03");
  await click("โหลดการแข่งขัน");await click("เลือก football:f-1");
  assert.equal(await page.evaluate(()=>logInputs[9].value),"football:f-1");
  assert.equal(await page.evaluate(()=>logInputs[10].value),"TH");
  assert.equal(await page.evaluate(()=>logInputs[11].value),"Demo League");
  assert.equal(await page.evaluate(()=>logInputs[12].value),"Alpha FC");
  assert.equal(await page.evaluate(()=>logInputs[14].value),"2026-12-03");
  assert.equal(await page.evaluate(()=>logInputs[15].value),"Rallybook published fixture");
  assert.equal(await page.evaluate(()=>logInputs[5].value),"");
  assert.equal(await page.evaluate(()=>logInputs[6].value),"");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await click("ประวัติราคา football:f-1");await page.getByText("ประวัติราคาที่บันทึก · Alpha FC / Beta FC",{exact:true}).waitFor();
  assert.ok((await page.locator("#panels").innerText()).includes("พบ 3 แถว · แสดง 3 แถว"));
  await page.getByLabel("Archive Bookmaker",{exact:true}).selectOption("Demo Book");
  await page.getByText("Historical Odds · Point-in-time audit",{exact:true}).click();
  await page.getByLabel("Historical cutoff (ISO + timezone)",{exact:true}).fill("2026-12-03T00:00:00Z");
  await click("Check historical movement");await status("ตรวจสอบ Historical Movement แล้ว");
  assert.ok(await page.getByText("Insufficient observations for movement",{exact:true}).isVisible());

  const graph=page.getByRole("img",{name:"Historical odds by selection"});assert.ok(await graph.isVisible());assert.equal(await graph.locator("polyline").count(),3);assert.equal(await graph.locator("circle").count(),3);
  await page.getByLabel("Chart time basis",{exact:true}).selectOption("quotedAt");await page.getByText("ไม่มีข้อมูลที่ยืนยันเวลาและแหล่งสำหรับวาดกราฟ",{exact:true}).waitFor();assert.equal(await graph.count(),0);
  await page.getByLabel("Chart time basis",{exact:true}).selectOption("checkedAt");assert.ok(await graph.isVisible());
  await page.getByLabel("Chart mode",{exact:true}).selectOption("overview");assert.equal(await graph.count(),0);assert.ok((await page.locator("#panels").innerText()).includes("น้อยกว่า 2 Bookmakers"));
  await page.getByLabel("Chart mode",{exact:true}).selectOption("individual");assert.ok(await graph.isVisible());
  await page.getByText("เปรียบเทียบข้อมูล Auto / Manual",{exact:true}).click();
  await page.getByLabel("Historical reference",{exact:true}).selectOption({index:1});
  await page.getByLabel("Manual comparison price",{exact:true}).fill("2.05");
  await page.getByLabel("Manual observed timestamp (ISO + timezone)",{exact:true}).fill("2026-12-03T07:30:00+07:00");
  await page.getByLabel("Manual observation source",{exact:true}).fill("My sample record");
  await click("ตรวจสอบความแตกต่าง");await page.getByText("ยืนยันเงื่อนไขข้อมูลตรงกันก่อน",{exact:true}).waitFor();
  await page.getByLabel("Confirm comparable quote",{exact:true}).check();await click("ตรวจสอบความแตกต่าง");
  assert.ok(await page.getByRole("img",{name:"Auto Manual recorded quote comparison"}).isVisible());
  const comparisonCsv=await download("Export CSV · Auto Manual");assert.ok(fs.readFileSync(comparisonCsv,"utf8").includes("My sample record"));
  await click("บันทึกข้อสังเกต Manual");await status("เพิ่ม Manual quote แล้ว");
  assert.equal(await page.evaluate(()=>manualJournal.records.length),1);
  const journalId=await page.evaluate(()=>manualJournal.records[0].id);
  await page.getByText("Manual Odds Database / Audit Trail",{exact:true}).click();
  await click("แก้ไข "+journalId);await page.getByLabel("Journal Decimal odds",{exact:true}).fill("2.15");await click("บันทึกการแก้ไข Manual quote");await status("บันทึกการแก้ไข Manual quote แล้ว");
  assert.equal(await page.evaluate(()=>manualJournal.events[1].before.price),2.05);
  assert.equal(await page.evaluate(()=>manualJournal.events[1].after.price),2.15);
  const auditCsv=await download("Export Manual Audit CSV");assert.ok(fs.readFileSync(auditCsv,"utf8").includes("Before JSON"));
  const manualBackup=await download("Export Manual Journal JSON");
  await click("บันทึก Manual Journal บนเครื่อง");await status("บันทึก Manual Journal บนเครื่องแล้ว");
  await click("ลบ "+journalId);await status("ลบรายการ Manual แล้ว");
  assert.equal(await page.evaluate(()=>manualJournal.records.length),0);
  assert.equal(await page.evaluate(()=>manualJournal.events.length),3);
  await click("โหลด Manual Journal บนเครื่อง");await status("โหลด Manual Journal แล้ว");
  assert.equal(await page.evaluate(()=>manualJournal.records[0].price),2.15);
  await page.getByLabel("Manual journal JSON file",{exact:true}).setInputFiles(manualBackup);await click("Restore Manual Journal JSON");await status("Restore Manual Journal แล้ว");
  assert.equal(await page.evaluate(()=>manualJournal.events.length),2);
  await page.getByText("กราฟประวัติราคา Manual",{exact:true}).click();
  const manualGraph=page.getByRole("img",{name:"Manual historical observations"});assert.ok(await manualGraph.isVisible());
  const manualTrendCsv=await download("Export Manual Trend CSV");assert.ok(fs.readFileSync(manualTrendCsv,"utf8").includes("2.15"));
  await page.getByLabel("Manual from date (TH)",{exact:true}).fill("2026-12-04");assert.equal(await manualGraph.count(),0);
  await page.getByLabel("Manual from date (TH)",{exact:true}).fill("");assert.ok(await manualGraph.isVisible());
  const combinedPanel=page.getByText("กราฟประวัติ Auto / Manual หลายช่วงเวลา",{exact:true}).locator("..");
  await page.getByText("กราฟประวัติ Auto / Manual หลายช่วงเวลา",{exact:true}).click();
  await combinedPanel.getByRole("button",{name:"โหลดกราฟใหม่",exact:true}).click();
  const combinedGraph=page.getByRole("img",{name:"Combined historical observations"});assert.ok(await combinedGraph.isVisible());assert.equal(await combinedGraph.locator("polyline").count(),2);
  const combinedCsv=await download("Export Combined Trend CSV");const combinedText=fs.readFileSync(combinedCsv,"utf8");assert.ok(combinedText.includes("Archive"));assert.ok(combinedText.includes("Manual"));
  await click("ลบ Manual Journal บนเครื่อง");await status("ลบ Manual Journal บนเครื่องแล้ว");assert.equal(await page.evaluate(()=>localRequest("get",undefined,"manual-journal")),undefined);
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);

  const quoteCsv=await download("Export CSV · ประวัติราคา");
  const quoteText=fs.readFileSync(quoteCsv,"utf8");assert.ok(quoteText.includes("Demo Source"));assert.ok(quoteText.includes("football:f-1"));assert.ok(!quoteText.includes('"other"'));
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  assert.deepEqual(fixtureRequests,["GET"]);
  // Manual entry is still editable; an automatic refresh must not overwrite it.
  await page.evaluate(()=>{logInputs[12].value="Manual Alpha";logInputs[12].dispatchEvent(new Event("input"));logInputs[5].value="1.91";});
  assert.equal(await page.evaluate(()=>logInputs[15].value),"Manual");
  await page.clock.install();
  const fixtureResponse=()=>page.waitForResponse(r=>r.url().includes("/sports-daily/football/2026-12-03.json.gz"));
  const archiveResponse=()=>page.waitForResponse(r=>r.url().endsWith("/odds-history/football/2026-12-03.json.gz"));
  let next=fixtureResponse(),nextArchive=archiveResponse();await page.getByLabel("Data mode",{exact:true}).selectOption("auto");await Promise.all([next,nextArchive]);
  await page.getByText(/อ่านคลังราคาสำเร็จ/).waitFor();
  assert.equal(await page.getByLabel("Archive Bookmaker",{exact:true}).inputValue(),"Demo Book");
  assert.equal(await page.getByLabel("Manual comparison price",{exact:true}).inputValue(),"2.05");assert.equal(await page.getByLabel("Manual observation source",{exact:true}).inputValue(),"My sample record");
  assert.equal(await page.getByLabel("Chart time basis",{exact:true}).inputValue(),"checkedAt");assert.ok(await graph.isVisible());
  assert.equal(await page.evaluate(()=>logInputs[12].value),"Manual Alpha");
  assert.equal(await page.evaluate(()=>logInputs[5].value),"1.91");
  fixtureFail=true;next=fixtureResponse();await page.clock.fastForward(3600000);await next;
  await page.getByText(/โหลดไม่ได้: .*แสดงข้อมูลเดิมจาก/).waitFor();
  assert.ok(await page.getByRole("button",{name:"เลือก football:f-1",exact:true}).isVisible());
  fixtureFail=false;next=fixtureResponse();nextArchive=archiveResponse();await click("อัปเดตเดี๋ยวนี้");await Promise.all([next,nextArchive]);await page.getByText(/อ่านการแข่งขันสำเร็จ/).waitFor();
  await page.getByText(/อ่านคลังราคาสำเร็จ/).waitFor();
  await click("หยุด Auto");assert.equal(await page.getByLabel("Data mode",{exact:true}).inputValue(),"manual");
  const count=fixtureRequests.length;await page.clock.fastForward(7200000);assert.equal(fixtureRequests.length,count);
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);assert.ok(fixtureRequests.every(m=>m==="GET"));
  await page.getByLabel("Fixture sport",{exact:true}).selectOption("basketball");await click("โหลดการแข่งขัน");await click("ประวัติราคา basketball:b-1");
  await page.getByText("Published result",{exact:true}).waitFor();
  assert.ok((await page.locator("#panels").innerText()).includes("80 : 70"));
  const resultGraph=page.getByRole("img",{name:"Historical odds by selection"});
  assert.equal(await resultGraph.locator('circle[data-result="Win"]').count(),1);
  assert.equal(await resultGraph.locator('circle[data-result="Loss"]').count(),1);
  assert.equal(await resultGraph.locator('circle[data-result="Win"]').getAttribute("fill"),"#175ad0");
  assert.equal(await resultGraph.locator('circle[data-result="Loss"]').getAttribute("fill"),"#b51f32");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await page.getByText("ตรวจสอบผลตาม Market (Manual Score Model)",{exact:true}).click();
  await page.getByLabel("Result model market",{exact:true}).selectOption("handicap");
  await page.getByLabel("Result model period",{exact:true}).selectOption("regulation");
  await page.getByLabel("Result model unit",{exact:true}).selectOption("goals");
  await page.getByLabel("Result score A",{exact:true}).fill("1");
  await page.getByLabel("Result score B",{exact:true}).fill("1");
  await page.getByLabel("Result line (selected side)",{exact:true}).fill("0.25");
  await click("ตรวจสอบ Score Model");await page.getByText("Confirm score and exact market scope first",{exact:true}).waitFor();
  await page.getByLabel("Confirm score scope",{exact:true}).check();await click("ตรวจสอบ Score Model");
  const model=page.getByText("ตรวจสอบผลตาม Market (Manual Score Model)",{exact:true}).locator("..");
  assert.equal(await model.locator("strong").innerText(),"Half Win");
  await page.getByLabel("Result line (selected side)",{exact:true}).fill("-0.25");
  assert.equal(await page.getByLabel("Confirm score scope",{exact:true}).isChecked(),false);
  await page.getByLabel("Confirm score scope",{exact:true}).check();await click("ตรวจสอบ Score Model");
  assert.equal(await model.locator("strong").innerText(),"Half Loss");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await click("13 Import Export");
  await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  const password="synthetic-test-passphrase-2026";
  const fillVault=async(confirm=false)=>{await page.getByLabel("Private backup passphrase",{exact:true}).fill(password);if(confirm)await page.getByLabel("Confirm private backup passphrase",{exact:true}).fill(password);};
  await fillVault(true);const encryptedFile=await download("Export encrypted private backup");
  const encrypted=JSON.parse(fs.readFileSync(encryptedFile,"utf8"));
  assert.equal(encrypted.cipher,"AES-256-GCM");assert.equal(encrypted.iterations,600000);
  assert.ok(!JSON.stringify(encrypted).includes("My sample record"));assert.ok(!JSON.stringify(encrypted).includes(password));
  const checked=await page.evaluate(async({encrypted,password})=>{
   const decoded=await decryptPrivateBundle(encrypted,password);
   let wrong=false,tampered=false;
   try{await decryptPrivateBundle(encrypted,"different-test-password");}catch{wrong=true;}
   const changed={...encrypted,data:(encrypted.data[0]==="A"?"B":"A")+encrypted.data.slice(1)};
   try{await decryptPrivateBundle(changed,password);}catch{tampered=true;}
   const duplicate=await encryptPrivateBundle(privateBundle(x,rows,manualJournal),password);
   return {wrong,tampered,randomized:duplicate.salt!==encrypted.salt&&duplicate.iv!==encrypted.iv,studio:JSON.stringify({inputs:decoded.inputs,log:decoded.log}),events:decoded.journal.events.length};
  },{encrypted,password});
  assert.equal(checked.wrong,true);assert.equal(checked.tampered,true);assert.equal(checked.randomized,true);assert.equal(checked.studio,before);assert.equal(checked.events,2);
  await page.getByLabel("Encrypted private backup file",{exact:true}).setInputFiles(encryptedFile);
  await fillVault();await click("Verify encrypted file");await status("ตรวจสอบ Private Backup สำเร็จ");
  assert.ok(await page.getByText("ข้อมูลตรงกันทั้งหมด",{exact:true}).isVisible());
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await page.getByLabel("Private backup passphrase",{exact:true}).fill("incorrect-test-passphrase");
  await click("Verify encrypted file");await status("Incorrect passphrase or damaged encrypted backup");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await fillVault(true);await click("Save encrypted snapshot");await status("บันทึก encrypted snapshot แล้ว");
  assert.equal(await page.evaluate(async()=> (await localRequest("get",undefined,"encrypted-private-bundle")).cipher),"AES-256-GCM");
  await fillVault();const verifiedFile=await download("Export verified saved snapshot");
  assert.deepEqual(JSON.parse(fs.readFileSync(verifiedFile,"utf8")),await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle")));
  await page.reload();await click("13 Import Export");await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  assert.equal(await page.evaluate(()=>rows.length),0);
  await fillVault();await click("Verify encrypted snapshot");await status("ตรวจสอบ Private Backup สำเร็จ");
  assert.ok(await page.getByText(/ข้อมูลต่างจากแท็บปัจจุบัน/).isVisible());assert.equal(await page.evaluate(()=>rows.length),0);
  await fillVault();await click("Load encrypted snapshot");await status("โหลด Private Backup แล้ว");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);assert.equal(await page.evaluate(()=>manualJournal.events.length),2);
  await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await page.getByLabel("Encrypted private backup file",{exact:true}).setInputFiles(encryptedFile);
  await fillVault();await click("Restore encrypted file");await status("โหลด Private Backup แล้ว");
  await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("1");
  await fillVault(true);
  await Promise.all([page.waitForNavigation(),click("Save encrypted snapshot & reset tab")]);
  assert.equal(await page.evaluate(()=>rows.length),0);
  assert.equal(await page.evaluate(()=>manualJournal.events.length),0);
  await click("13 Import Export");await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await click("Inspect encrypted workspace slots");await page.getByRole("cell",{name:"Workspace 1",exact:true}).waitFor();
  assert.equal(await page.evaluate(async()=> (await localRequest("get",undefined,"encrypted-private-bundle-1")).cipher),"AES-256-GCM");
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("1");
  await fillVault();await click("Load encrypted snapshot");await status("โหลด Private Backup แล้ว");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("1");
  await click("Delete encrypted snapshot");await status("ลบ encrypted snapshot แล้ว");
  assert.equal(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-1")),undefined);
  assert.ok(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle")));
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("default");
  const oldEnvelope=await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle"));
  await fillVault(true);await click("Save encrypted snapshot");await status("บันทึก encrypted snapshot แล้ว");
  await click("List backup history");await status("ประวัติสำรอง 1 รุ่น");
  const archive=await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-history"));
  assert.equal(archive.entries.length,1);assert.deepEqual(archive.entries[0].envelope,oldEnvelope);
  await fillVault();await click("Verify archived version");await status("ตรวจสอบ Private Backup สำเร็จ");
  const newPassword="rotated-synthetic-passphrase-2026";
  await fillVault();await page.getByLabel("New backup passphrase",{exact:true}).fill(newPassword);await page.getByLabel("Confirm new backup passphrase",{exact:true}).fill(newPassword);
  await click("Change snapshot passphrase");await status("เปลี่ยนรหัสผ่าน snapshot แล้ว");
  const rotated=await page.evaluate(async({password,newPassword})=>{const v=await localRequest("get",undefined,"encrypted-private-bundle");let rejected=false;try{await decryptPrivateBundle(v,password);}catch{rejected=true;}const d=await decryptPrivateBundle(v,newPassword);return {rejected,studio:JSON.stringify({inputs:d.inputs,log:d.log})};},{password,newPassword});
  assert.equal(rotated.rejected,true);assert.equal(rotated.studio,before);
  await page.getByLabel("Private backup passphrase",{exact:true}).fill(newPassword);
  await page.getByLabel("New backup passphrase",{exact:true}).fill(password);
  await click("Compare current and archived backup");await status("เปรียบเทียบ Backup สองรุ่นแล้ว");
  assert.ok(await page.getByText("Backup versions match",{exact:true}).isVisible());
  await click("Backup storage monitor");await status("ตรวจสอบพื้นที่สำรองแล้ว");
  assert.ok(await page.getByText(/Known ciphertext base64:/).isVisible());
  await page.getByLabel("Copy destination workspace",{exact:true}).selectOption("2");
  await page.getByLabel("Private backup passphrase",{exact:true}).fill(newPassword);
  await page.getByLabel("New backup passphrase",{exact:true}).fill(password);
  await page.getByLabel("Confirm new backup passphrase",{exact:true}).fill(password);
  await click("Copy verified snapshot to empty workspace");await status("คัดลอก snapshot ไป Workspace ปลายทางแล้ว");
  const copied=await page.evaluate(async password=>{const v=await localRequest("get",undefined,"encrypted-private-bundle-2"),d=await decryptPrivateBundle(v,password);return {envelope:v,studio:JSON.stringify({inputs:d.inputs,log:d.log})};},password);
  assert.equal(copied.studio,before);
  assert.ok(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle")));
  await click("Copy verified snapshot to empty workspace");await status("Destination already has a snapshot");
  assert.deepEqual(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-2")),copied.envelope);
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("2");
  await click("Delete encrypted snapshot");await status("ลบ encrypted snapshot แล้ว");
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("default");
  await click("List backup history");await status("ประวัติสำรอง 1 รุ่น");
  await fillVault();await click("Restore archived version");await status("โหลด Private Backup แล้ว");
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows})),before);
  await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await click("Delete backup history");await status("ลบประวัติสำรองแล้ว");
  assert.equal(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-history")),undefined);
  assert.ok(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle")));
  await click("Delete encrypted snapshot");await status("ลบ encrypted snapshot แล้ว");
  assert.equal(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle")),undefined);
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("3");
  await page.getByLabel("Auto backup interval",{exact:true}).selectOption("15");
  await fillVault(true);await click("Enable session auto backup");
  const autoStatus=page.locator("#auto-backup-status");await autoStatus.getByText(/last saved .*Saved/).waitFor();
  const autoFirst=await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3"));
  assert.equal(await page.evaluate(()=>autoBackup.session.key.extractable),false);
  assert.equal(await page.getByLabel("Private backup passphrase",{exact:true}).inputValue(),"");
  await click("Run auto backup now");await autoStatus.getByText(/No changes/).waitFor();
  assert.deepEqual(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3")),autoFirst);
  await click("01 Inputs");
  await page.evaluate(()=>{inputs.a.value="2.5";});await click("คำนวณใหม่");
  await click("Run auto backup now");await autoStatus.getByText(/last saved .*Saved/).waitFor();
  const autoSecond=await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3"));
  assert.equal(autoSecond.salt,autoFirst.salt);assert.notEqual(autoSecond.iv,autoFirst.iv);
  assert.equal(await page.evaluate(async password=>(await decryptPrivateBundle(await localRequest("get",undefined,"encrypted-private-bundle-3"),password)).inputs.a,password),2.5);
  assert.deepEqual(await page.evaluate(async()=> (await localRequest("get",undefined,"encrypted-private-bundle-3-history")).entries[0].envelope),autoFirst);
  await page.evaluate(async()=>localRequest("put",await localRequest("get",undefined,"encrypted-private-bundle-3-history").then(h=>h.entries[0].envelope),"encrypted-private-bundle-3"));
  await page.evaluate(()=>{inputs.a.value="2.6";});await click("คำนวณใหม่");
  await click("Run auto backup now");await autoStatus.getByText(/Snapshot changed in another tab/).waitFor();
  assert.equal(await page.evaluate(()=>autoBackup),null);
  assert.deepEqual(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3")),autoFirst);
  await click("13 Import Export");await page.getByText("Private Backup · สำรองข้อมูลเข้ารหัส",{exact:true}).click();
  await page.getByLabel("Private workspace slot",{exact:true}).selectOption("4");
  await fillVault(true);await click("Enable session auto backup");await autoStatus.getByText(/last saved .*Saved/).waitFor();
  await click("Stop auto backup");assert.equal(await page.evaluate(()=>autoBackup),null);
  await page.getByText("Database Health & Activity Center",{exact:true}).click();
  const activeBeforeHealth=await page.evaluate(()=>JSON.stringify({inputs:x,log:rows,events:manualJournal.events}));
  await click("Check database health");await status("ตรวจสอบ Database Health แล้ว");
  assert.ok(await page.getByText("Active database validation: PASS",{exact:true}).isVisible());
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows,events:manualJournal.events})),activeBeforeHealth);
  await page.getByLabel("Activity category",{exact:true}).selectOption("Backup");
  const activityFile=await download("Export activity CSV"),activityText=fs.readFileSync(activityFile,"utf8");
  assert.ok(activityText.includes('"Auto save"'));assert.ok(activityText.includes('"Auto error"'));assert.ok(activityText.includes('"Auto stop"'));
  assert.ok(!activityText.includes(password));assert.ok(!activityText.includes("My sample record"));assert.ok(!activityText.includes('"Export","CSV"'));
  const healthFile=await download("Export health report CSV"),healthText=fs.readFileSync(healthFile,"utf8");
  assert.ok(healthText.includes('"Active validation","PASS"'));assert.ok(healthText.includes("not sports-source accuracy"));assert.ok(!healthText.includes(password));
  await page.getByText("Encrypted Activity Archive",{exact:true}).click();
  const activityPassword="activity-synthetic-test-passphrase";
  const fillActivity=async(confirm=false)=>{await page.getByLabel("Activity archive passphrase",{exact:true}).fill(activityPassword);if(confirm)await page.getByLabel("Confirm activity archive passphrase",{exact:true}).fill(activityPassword);};
  const historyBefore=await page.evaluate(()=>studioActivity);
  await page.getByLabel("Activity archive workspace",{exact:true}).selectOption("3");
  await fillActivity(true);await click("Save encrypted activity archive");await status("บันทึก Activity Archive แล้ว");
  const archived=await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3-activity"));
  assert.equal(archived.kind,"rallybook-activity-encrypted");
  assert.deepEqual(await page.evaluate(async({archived,activityPassword})=>decryptActivityArchive(archived,activityPassword),{archived,activityPassword}),historyBefore);
  await fillActivity(true);const activityEncryptedFile=await download("Export encrypted activity archive");
  assert.ok(!fs.readFileSync(activityEncryptedFile,"utf8").includes("Auto save"));
  await click("Clear session activity");assert.equal(await page.evaluate(()=>studioActivity.length),0);
  await page.getByLabel("Activity archive passphrase",{exact:true}).fill("incorrect-activity-password");
  await click("Load saved activity archive");await status("Incorrect passphrase or damaged activity archive");assert.equal(await page.evaluate(()=>studioActivity.length),0);
  await fillActivity();await click("Verify saved activity archive");await status("ตรวจสอบ Activity Archive สำเร็จ");assert.equal(await page.evaluate(()=>studioActivity.length),0);
  await fillActivity();await click("Load saved activity archive");await status("โหลด Activity Archive แล้ว");assert.deepEqual(await page.evaluate(()=>studioActivity),historyBefore);
  assert.equal(await page.evaluate(()=>JSON.stringify({inputs:x,log:rows,events:manualJournal.events})),activeBeforeHealth);
  await page.getByLabel("Encrypted activity archive file",{exact:true}).setInputFiles(activityEncryptedFile);
  await fillActivity();await click("Verify activity archive file");await status("ตรวจสอบ Activity Archive สำเร็จ");
  await click("Delete saved activity archive");await status("ลบ Activity Archive แล้ว");assert.equal(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3-activity")),undefined);
  assert.ok(await page.evaluate(()=>localRequest("get",undefined,"encrypted-private-bundle-3")));
  await click("Clear session activity");assert.equal(await page.evaluate(()=>studioActivity.length),0);
  await page.reload();assert.equal(await page.evaluate(()=>autoBackup),null);assert.equal(await page.evaluate(()=>studioActivity.length),0);

  await click("15 Forecast Dashboard");
  await page.getByLabel("Forecast odds A",{exact:true}).fill("1.88");await page.getByLabel("Forecast odds B",{exact:true}).fill("1.94");
  await page.getByLabel("Hypothetical stake A",{exact:true}).fill("1000");await page.getByLabel("Hypothetical stake B",{exact:true}).fill("900");
  await page.getByLabel("Assumed P(A), 0–1",{exact:true}).fill("0.52");await page.getByLabel("Sensitivity low P(A)",{exact:true}).fill("0.47");await page.getByLabel("Sensitivity high P(A)",{exact:true}).fill("0.57");
  await click("Calculate forecast");assert.ok(await page.getByRole("img",{name:"Expected P/L sensitivity · A only",exact:true}).isVisible());
  const sensitivityFile=await download("Export forecast sensitivity CSV");assert.ok(fs.readFileSync(sensitivityFile,"utf8").includes("Expected A+B"));
  await page.getByLabel("Forecast Match ID (optional)",{exact:true}).fill("manual-demo");
  await click("Record forecast snapshot");await status("บันทึก Forecast snapshot แล้ว");
  await page.getByText("Forecast History · manual assumptions",{exact:true}).click();
  const forecastJson=await download("Export forecast history JSON");const forecastDoc=JSON.parse(fs.readFileSync(forecastJson,"utf8"));
  assert.equal(forecastDoc.records.length,1);assert.equal(forecastDoc.records[0].assumptions.p,.52);
  await click("Clear forecast history");assert.equal(await page.evaluate(()=>forecastHistory.length),0);
  await page.getByLabel("Forecast history JSON",{exact:true}).setInputFiles(forecastJson);await click("Restore forecast history JSON");await status("Restore Forecast History แล้ว");assert.equal(await page.evaluate(()=>forecastHistory.length),1);
  await page.getByLabel("Assumed P(A), 0–1",{exact:true}).fill("1.2");assert.equal(await page.getByRole("button",{name:"Record forecast snapshot",exact:true}).isEnabled(),false);
  await click("Calculate forecast");await status("Odds > 1");assert.equal(await page.evaluate(()=>forecastHistory.length),1);
  await click("09 Score Sim");await click("เปิด Score Forecast");
  assert.equal(await page.getByLabel("Score forecast sport",{exact:true}).inputValue(),"football");
  await page.getByLabel("Manual score forecast CSV",{exact:true}).fill("A,B,Probability_percent\n1,1,50\n2,1,50");
  await page.getByLabel("Score forecast market",{exact:true}).selectOption("handicap");
  await page.getByLabel("Score forecast line (selected side)",{exact:true}).fill("-0.25");
  await page.getByLabel("Score forecast decimal odds",{exact:true}).fill("1.9");
  await page.getByLabel("Score forecast hypothetical stake",{exact:true}).fill("100");
  await page.getByLabel("Confirm score forecast scope",{exact:true}).check();
  await click("Calculate score forecast");await status("คำนวณ Score Forecast แล้ว");
  assert.ok(await page.getByRole("img",{name:"Score probability · top scores (%)",exact:true}).isVisible());
  const scoreCSV=await download("Export score forecast CSV"),scoreText=fs.readFileSync(scoreCSV,"utf8");
  assert.ok(scoreText.includes('"Half Loss"'));assert.ok(scoreText.includes('"Weighted P/L"'));
  await page.getByLabel("Score forecast model",{exact:true}).selectOption("poisson");
  await page.getByLabel("Score forecast market",{exact:true}).selectOption("1x2");
  await page.getByLabel("Confirm score forecast scope",{exact:true}).check();await click("Calculate score forecast");await status("คำนวณ Score Forecast แล้ว");
  assert.ok(await page.getByText("All score scenarios (1681)",{exact:true}).isVisible());
  await page.getByLabel("Score forecast model",{exact:true}).selectOption("inplay");
  await page.getByLabel("Current score A",{exact:true}).fill("2");await page.getByLabel("Current score B",{exact:true}).fill("1");
  await page.getByLabel("Elapsed minutes",{exact:true}).fill("90");
  await page.getByLabel("Assumed total minutes",{exact:true}).fill("90");
  await page.getByLabel("Confirm score forecast scope",{exact:true}).check();await click("Calculate score forecast");await status("คำนวณ Score Forecast แล้ว");
  const liveFile=await download("Export score forecast CSV"),liveText=fs.readFileSync(liveFile,"utf8");
  assert.ok(liveText.includes("conditional-remaining-poisson-v1"));assert.ok(liveText.includes('"remainingA","0"'));
  await page.getByText("Multi-Market Score · Portfolio Risk",{exact:true}).click();
  await page.getByLabel("Score portfolio positions CSV",{exact:true}).fill("Market,Selection,Line,Odds,Stake,Fee_percent\n1x2,1,,2,100,0\n1x2,2,,2,100,0");
  await page.getByLabel("Confirm common portfolio score scope",{exact:true}).check();
  await click("Calculate portfolio risk");await status("คำนวณ Portfolio Risk แล้ว");
  assert.ok(await page.getByRole("img",{name:"Combined P/L quantiles · 0–100%",exact:true}).isVisible());
  const portfolioFile=await download("Export score portfolio CSV");assert.ok(fs.readFileSync(portfolioFile,"utf8").includes('"Total P/L"'));
  await page.getByLabel("Risk match group ID",{exact:true}).fill("test-match-1");
  await click("Add complete portfolio to risk groups");await status("เพิ่ม Portfolio เข้า Risk Simulation แล้ว");
  await click("Add complete portfolio to risk groups");await status("Unique match group ID required");
  await page.getByLabel("Score forecast sport",{exact:true}).selectOption("basketball");
  assert.equal(await page.getByRole("button",{name:"Export score portfolio CSV",exact:true}).isEnabled(),false);
  assert.equal(await page.getByLabel("Score forecast model",{exact:true}).inputValue(),"manual");
  assert.equal(await page.getByLabel("Score forecast unit",{exact:true}).inputValue(),"points");
  assert.equal(await page.getByRole("button",{name:"Export score forecast CSV",exact:true}).isEnabled(),false);
  await click("04 Hedge");await click("เปิด Hedge Forecast");
  for(const [label,value] of [["Entry odds A","1.88"],["Existing stake A","1000"],["Observed or assumed odds B","2.2"],["Maximum additional simulated exposure","1500"],["Stake increment","1"],["Fee A on winning profit (%)","0"],["Fee B on winning profit (%)","0"],["Target minimum P/L","25"],["Maximum tolerated loss","100"],["Scenario B odds low","1.5"],["Scenario B odds high","3"],["Scenario B odds step","0.05"]])await page.getByLabel(label,{exact:true}).fill(value);
  await page.getByLabel("Confirm mutually exclusive two-outcome scope",{exact:true}).check();await click("Calculate hedge forecast");await status("คำนวณ Hedge Forecast แล้ว");
  assert.ok(await page.getByRole("img",{name:"Conditional minimum P/L by assumed B odds",exact:true}).isVisible());
  const hedgeCSV=await download("Export hedge forecast CSV");assert.ok(fs.readFileSync(hedgeCSV,"utf8").includes("Threshold B odds"));
  await page.getByLabel("Observed or assumed odds B",{exact:true}).fill("1.9");
  assert.equal(await page.getByRole("button",{name:"Export hedge forecast CSV",exact:true}).isEnabled(),false);
  await click("Calculate hedge forecast");await status("Confirm mutually exclusive two-outcome scope first");
  await page.getByText("Multi-Step Hedge · Execution Stress Test",{exact:true}).click();
  for(const [label,value] of [["Stress entry A odds","1.88"],["Stress existing A stake","1000"],["Stress A winning profit fee (%)","0"],["Stress additional exposure cap","1000"],["Stress target minimum P/L","0"],["Stress tolerated loss","100"],["Stress reduction of B winning odds premium (%)","10"]])await page.getByLabel(label,{exact:true}).fill(value);
  await page.getByLabel("Hypothetical hedge steps CSV",{exact:true}).fill("Stake_B,Odds_B,Fee_percent\n400,2.1,0\n455,2.2,0");
  await page.getByLabel("Confirm stress test two-outcome scope",{exact:true}).check();await click("Calculate execution stress");await status("คำนวณ Execution Stress แล้ว");
  assert.ok(await page.getByRole("img",{name:"Execution stress · minimum P/L",exact:true}).isVisible());
  const stressFile=await download("Export execution stress CSV"),stressText=fs.readFileSync(stressFile,"utf8");
  assert.ok(stressText.includes("Prefix filled 2"));assert.ok(stressText.includes("Price shock"));assert.ok(stressText.includes("No additional exposure"));
  await page.getByLabel("Stress additional exposure cap",{exact:true}).fill("800");
  await page.getByLabel("Confirm stress test two-outcome scope",{exact:true}).check();await click("Calculate execution stress");await status("Planned additional exposure exceeds cap");
  assert.equal(await page.getByRole("button",{name:"Export execution stress CSV",exact:true}).isEnabled(),false);
  await click("18 Risk Simulation");
  assert.ok((await page.getByLabel("Risk group distributions CSV",{exact:true}).inputValue()).includes("test-match-1"));
  await page.getByLabel("Risk group distributions CSV",{exact:true}).fill("Group_ID,Exposure,Net,Probability_percent\na,100,-100,50\na,100,100,50\nb,100,50,100");
  await page.getByLabel("Risk starting capital",{exact:true}).fill("200");
  await page.getByLabel("Risk loss / drawdown threshold",{exact:true}).fill("50");
  await page.getByLabel("Risk simulation runs",{exact:true}).selectOption("1000");
  await page.getByLabel("Confirm independent match groups and fixed exposure",{exact:true}).check();
  await click("Calculate Monte Carlo risk");await status("คำนวณ Monte Carlo Risk แล้ว");
  assert.ok(await page.getByRole("img",{name:"Simulated capital · P5",exact:true}).isVisible());
  const riskFile=await download("Export Monte Carlo risk CSV");assert.ok(fs.readFileSync(riskFile,"utf8").includes('"Exact expected P/L","50"'));
  await page.getByLabel("Risk starting capital",{exact:true}).fill("199");
  assert.equal(await page.getByRole("button",{name:"Export Monte Carlo risk CSV",exact:true}).isEnabled(),false);
  await page.getByLabel("Confirm independent match groups and fixed exposure",{exact:true}).check();await click("Calculate Monte Carlo risk");await status("Total hypothetical exposure exceeds starting capital");
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log("PASS: 19 modules, compressed XLSX import, duplicate blocking, XLSX and JSON download/restore, review filters and charts, IndexedDB save/reload/delete, no external requests.");
 }finally{if(browser)await browser.close();server.close();fs.rmSync(tmp,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
