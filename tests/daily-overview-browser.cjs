// Offline Chromium smoke test: all HTTP is restricted to a local fixture server.
// Run with Playwright installed: node tests/daily-overview-browser.cjs
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const http=require('node:http');
const zlib=require('node:zlib');
const root=path.resolve(__dirname,'../dist');
const day='2026-11-28',stamp=day+'T03:00:00Z';
const fixture={id:'f1',time:'12:00',a:'Alpha FC',b:'Beta FC',competition:'Thai Test League',country:'TH',level:'Premier',gender:'men',status:'completed',score:[0,0],prices:[1.8,2.1],priceInfo:{source:'fixture'}};
const health={generatedAt:stamp,sourceUpdatedAt:stamp,automation:{cadence:'hourly',cron:'17 * * * *',runId:'1234',lastReadbackAt:stamp,lastVerifiedVersion:'GitHub 1233'},sportsDaily:{football:{matches:1,connectionStatus:'partial',attemptedAt:stamp}}};
const monitoring={schema:1,generatedAt:stamp,points:[{observedAt:day+'T00:35:00Z',recordedAt:stamp,sports:{football:{matches:20,markets:{moneyline:{fresh:10,recorded:15,namedFresh:8}}}}},{observedAt:day+'T02:35:00Z',recordedAt:stamp,sports:{football:{matches:10,markets:{moneyline:{fresh:4,recorded:8,namedFresh:2},totals:{fresh:6,recorded:9,namedFresh:3}}},tennis:{matches:5,markets:{moneyline:{fresh:0,recorded:2,namedFresh:0}}},basketball:{matches:0,markets:{moneyline:{fresh:0}}}}}],quotas:[],efficiency:[{provider:'MoviOdds',sport:'football',observedAt:day+'T02:55:00Z',status:'ok',requests:2,matched:17,newRecords:21},{provider:'MoviOdds',sport:'tennis',observedAt:day+'T01:00:00Z',status:'failed',requests:1,matched:9,newRecords:9},{provider:'API-Football',sport:'football',observedAt:day+'T03:00:00Z',status:'stopped',requests:3},{provider:'MoviOdds',sport:'football',observedAt:day+'T01:00:00Z',status:'failed',requests:1}]};
const docs={
 'daily/index.json':{dates:{[day]:{matches:0,checkedAt:stamp}},lastSuccessAt:stamp},
 'sports-daily/index.json':{sports:{football:{dates:{[day]:{matches:1,tournaments:1,checkedAt:stamp}}}}},
 'sports-extra/index.json':{sports:{}},
 'center/data/supplement.json':{sports:{}},
 ['sports-daily/football/'+day+'.json.gz']:{matches:[fixture]},
 ['odds-history/football/'+day+'.json.gz']:{records:[]},
 'daily/update-health.json':health,
 'odds-history/monitoring.json':monitoring
};
const allowed=new Set(['daily-overview.html','runtime-data.js','excel-export.js','odds-history.js','style.css','tournament-timeline.js']);
const requested=[],failedPaths=new Set();
const server=http.createServer((req,res)=>{
 const u=new URL(req.url,'http://localhost'),p=u.pathname.replace(/^\/api\/data\//,'').replace(/^\//,'');
 requested.push(u.pathname);
 if(failedPaths.has(p)){res.writeHead(503);res.end('simulated outage');return;}
 if(Object.hasOwn(docs,p)){
  const bytes=Buffer.from(JSON.stringify(docs[p]));
  res.setHeader('Content-Type','application/json');
  // Serve raw gzip bytes without Content-Encoding; the page decodes these.
  res.end(p.endsWith('.gz')?zlib.gzipSync(bytes):bytes);return;
 }
 if(allowed.has(p)&&fs.existsSync(path.join(root,p))){
  res.setHeader('Content-Type',p.endsWith('.js')?'application/javascript':p.endsWith('.css')?'text/css':'text/html; charset=utf-8');
  res.end(fs.readFileSync(path.join(root,p)));return;
 }
 res.writeHead(404);res.end('offline fixture unavailable');
});
(async()=>{
 let browser;const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-smoke-'));
 try{
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const origin='http://127.0.0.1:'+server.address().port;
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||undefined});
  const context=await browser.newContext({acceptDownloads:true});
  await context.route('**/*',r=>r.request().url().startsWith(origin+'/')?r.continue():r.abort());
  const page=await context.newPage(),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',d=>d.accept());
  // Freeze Date only; browser timers and download cleanup must continue running.
  await page.clock.setFixedTime(new Date(day+'T03:10:00Z'));
  const text=async(selector,needle)=>{await page.locator(selector).filter({hasText:needle}).waitFor({state:'visible'})};
  async function openDetails(selector){await page.locator(selector).evaluate(e=>{const d=e.closest('details');if(d)d.open=true})}
  async function download(selector,ext){
   await openDetails(selector);
   const promise=page.waitForEvent('download');await page.locator(selector).click();const d=await promise;
   assert.ok(d.suggestedFilename().endsWith(ext),d.suggestedFilename());
   const file=path.join(tmp,d.suggestedFilename());await d.saveAs(file);
   const bytes=fs.readFileSync(file);assert.ok(bytes.length>20);
   if(ext==='.xlsx'){assert.equal(bytes.readUInt32LE(0),0x04034b50);assert.ok(bytes.includes(Buffer.from('xl/workbook.xml')))}
   return bytes;
  }
  await page.goto(origin+'/daily-overview.html?date='+day+'&sports=football');
  await text('#overview-status','โหลดดัชนีสำเร็จ');
  await text('#overview-rows','ฟุตบอล');
  assert.equal(await page.locator('#overview-rows tr').count(),1);
  await page.locator('#directory-load').click();
  await text('#directory-rows','Thai Test League');
  await text('#match-rows','Alpha FC');
  assert.ok(requested.includes('/api/data/sports-daily/football/'+day+'.json.gz'));
  await page.locator('#directory-timeline .rb-tl-bar').waitFor({state:'visible'});
  assert.equal(await page.locator('#directory-timeline .rb-tl-point').count(),1);
  await page.locator('#directory-timeline button').filter({hasText:'บันทึกช่วงโปรด'}).click();
  await page.locator('#directory-timeline button').filter({hasText:'ใช้ช่วงโปรด'}).click();
  const pngPromise=page.waitForEvent('download');await page.locator('#directory-timeline button').filter({hasText:'Export Gantt PNG'}).click();const png=await pngPromise;assert.ok(png.suggestedFilename().endsWith('.png'));
  await openDetails('#timeline-history-load');await page.locator('#timeline-history-load').click();await text('#timeline-history-status','ตรวจแล้ว 7 ชุด');await text('#timeline-history-result','1/1');assert.equal(await page.locator('#timeline-history-result tbody tr').count(),7);
  await download('#timeline-history-export','.xlsx');
  await text('#timeline-history-analysis','Hourly Heatmap');
  await page.locator('#timeline-history-analysis svg[aria-label="กราฟแท่งจำนวนแมตช์และเส้น Coverage เปอร์เซ็นต์"]').waitFor({state:'visible'});
  await text('#timeline-history-analysis','Time Gap Priority');
  await text('#timeline-history-analysis','Continent Analytics');
  await page.locator('#timeline-history-continent').selectOption('asia');
  await page.locator('#timeline-history-period').selectOption('month');
  await page.locator('#timeline-history-compare').selectOption({index:0});
  await text('#timeline-history-analysis','Tournament Comparison');
  await page.locator('#timeline-history-analysis svg[aria-label="กราฟเส้นเปรียบเทียบเวลาเริ่มของลีกที่เลือก"]').waitFor({state:'visible'});
  await page.locator('#timeline-history-gender').selectOption('men');
  await text('#timeline-history-analysis','Weekday vs Weekend');
  await page.locator('#timeline-history-day-type').selectOption('weekend');
  await text('#timeline-history-analysis','Historical Time Profile');
  await text('#timeline-history-analysis','Schedule Forecast Baseline');
  await text('#timeline-history-analysis','Tournament Time Stability');
  await text('#timeline-history-analysis','Missing Time Evidence');
  await text('#timeline-history-analysis','Forecast Backtesting');
  await page.locator('#timeline-history-backtest-window').selectOption('30');
  await text('#timeline-history-analysis','Future Match Calendar');
  await page.locator('#timeline-history-calendar-days').selectOption('14');
  assert.equal(await page.locator('#timeline-history-analysis a[target="_blank"]').count(),14);
  await page.locator('#timeline-history-forecast-date').fill(day);
  await text('#timeline-history-analysis','กรุณาเลือกวันที่หลังวันสุดท้าย');
  await text('#timeline-history-analysis','Monthly Timeline');
  await text('#timeline-history-analysis','Yearly Timeline');
  await page.locator('#timeline-history-league').fill('Thai Test League');
  await text('#timeline-history-analysis','Thai Test League');
  await download('#timeline-history-analysis-export','.xlsx');
  await page.locator('#match-all').click();
  await page.locator('#match-save').click();
  await text('#watch-rows','Alpha FC');
  const backup=JSON.parse((await download('#watch-backup','.json')).toString('utf8'));
  assert.equal(backup.format,'rallybook-watchlist');assert.equal(backup.items.length,1);
  await openDetails('#overview-preset-name');
  await page.locator('#overview-preset-name').fill('Offline test');
  await page.locator('#overview-preset-save').click();
  await text('#overview-preset-status','บันทึกชุดแล้ว');
  const presets=JSON.parse((await download('#overview-preset-export','.json')).toString('utf8'));
  assert.equal(presets.items[0].name,'Offline test');
  const csv=(await download('#match-csv','.csv')).toString('utf8');assert.ok(csv.includes('Alpha FC'));
  const xlsx=await download('#match-export','.xlsx');assert.ok(xlsx.includes(Buffer.from('Alpha FC')));
  await openDetails('#quality-market-load');
  await page.locator('#quality-market-load').click();
  await text('#quality-market-result','Odds Coverage');
  assert.ok(requested.includes('/api/data/odds-history.js'));
  await openDetails('#quality-health-load');
  await page.locator('#quality-health-load').click();
  await text('#quality-health-result','1234');
  const healthXlsx=await download('#quality-health-export','.xlsx');assert.ok(healthXlsx.includes(Buffer.from('Sport source status')));
  await openDetails('#quality-history-load');
  await page.locator('#quality-history-load').click();
  await text('#quality-history-result','Coverage');
  await page.locator('#quality-history-period').selectOption('week');
  await page.locator('#quality-history-graph svg[aria-label="กราฟความครบถ้วนของจุดตรวจ"]').waitFor({state:'visible'});
  await page.locator('#quality-history-graph svg[aria-label="จำนวนชั่วโมงที่พบและไม่พบจุดตรวจ"]').waitFor({state:'visible'});
  assert.equal(await page.locator('#quality-history-graph svg').count(),2);
  const trend=page.locator('#quality-history-sports svg[aria-label="แนวโน้มความครบถ้วนห้ากีฬาหลัก"]');
  await trend.waitFor({state:'visible'});
  await text('#quality-history-sports','46.67%');
  await page.locator('#quality-history-period').selectOption('hour');
  assert.equal(await trend.locator('circle').count(),3);
  assert.ok((await trend.locator('circle title').allTextContents()).some(t=>t.includes('0.00%')));
  await page.locator('#quality-history-metric').selectOption('recorded');
  assert.ok((await trend.locator('circle title').allTextContents()).some(t=>t.includes('75.00%')));
  await page.locator('#quality-history-market').selectOption('totals');
  assert.equal(await trend.locator('circle').count(),1);
  assert.ok((await trend.locator('circle title').allTextContents()).some(t=>t.includes('90.00%')));
  await page.locator('#quality-history-market').selectOption('moneyline');
  await page.locator('#quality-history-metric').selectOption('fresh');
  await page.locator('#quality-history-period').selectOption('week');
  const provider=page.locator('#quality-history-result details').filter({has:page.locator('summary').filter({hasText:'Provider evidence'})});
  assert.equal(await provider.count(),1);
  assert.equal(await provider.evaluate(e=>e.open),false);
  await provider.locator('summary').click();
  const providerRows=provider.locator('tbody tr');
  assert.equal(await providerRows.count(),6);
  const football=await providerRows.nth(0).locator('td').allTextContents();
  assert.deepEqual(football.slice(3),['ok','15','within_hour','2','17','21','8.5','10.5']);
  const tennis=await providerRows.nth(1).locator('td').allTextContents();
  assert.deepEqual(tennis.slice(3),['failed','130','older','1','—','—','—','—']);
  const basketball=await providerRows.nth(2).locator('td').allTextContents();
  assert.equal(basketball[3],'unknown');assert.equal(basketball[6],'—');
  const api=await providerRows.nth(5).locator('td').allTextContents();
  assert.equal(api[3],'stopped');assert.equal(api[6],'3');assert.equal(api[7],'—');
  await provider.locator('summary').click();
  const historyXlsx=await download('#quality-history-export','.xlsx');assert.ok(historyXlsx.includes(Buffer.from('Period summary')));
  assert.ok(historyXlsx.includes(Buffer.from('xl/charts/chart5.xml')));
  assert.ok(historyXlsx.includes(Buffer.from('xl/charts/chart6.xml')));
  assert.ok(historyXlsx.includes(Buffer.from('xl/charts/chart9.xml')));assert.ok(historyXlsx.includes(Buffer.from('Sport trend chart')));assert.ok(historyXlsx.includes(Buffer.from('Sport trend data')));assert.ok(historyXlsx.includes(Buffer.from('Provider evidence')));assert.ok(historyXlsx.includes(Buffer.from('Matched / request')));assert.ok(historyXlsx.includes(Buffer.from('Count chart')));assert.ok(historyXlsx.includes(Buffer.from('Coverage chart')));assert.ok(historyXlsx.includes(Buffer.from('<c:scatterChart>')));
  await page.reload();await text('#overview-status','โหลดดัชนีสำเร็จ');await text('#watch-rows','Alpha FC');
  await openDetails('#overview-preset-list');assert.ok(await page.locator('#overview-preset-list option').filter({hasText:'Offline test'}).count());
  // Round-trip imports: remove the original, restore from the actual downloaded file.
  await page.locator('#watch-rows [data-watch-remove]').click();
  await page.locator('#watch-file').setInputFiles({name:'watch.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(backup))});
  await text('#watch-rows','Alpha FC');
  await page.locator('#watch-file').setInputFiles({name:'duplicate.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(backup))});
  await text('#watch-storage','ซ้ำ 1 รายการ');
  await page.locator('#watch-file').setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:Buffer.from('{}')});
  await text('#watch-storage','นำเข้าไม่สำเร็จ');
  await text('#watch-rows','Alpha FC');
  await page.locator('#overview-preset-list').selectOption('Offline test');
  await page.locator('#overview-preset-delete').click();
  assert.equal(await page.locator('#overview-preset-list option').filter({hasText:'Offline test'}).count(),0);
  await page.locator('#overview-preset-file').setInputFiles({name:'presets.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(presets))});
  await text('#overview-preset-status','นำเข้าแล้ว 1 ชุด');
  await page.locator('#overview-preset-file').setInputFiles({name:'duplicate.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(presets))});
  await text('#overview-preset-status','ข้ามชื่อซ้ำ 1 ชุด');
  await page.locator('#overview-preset-file').setInputFiles({name:'bad.json',mimeType:'application/json',buffer:Buffer.from('{}')});
  await text('#overview-preset-status','นำเข้าไม่สำเร็จ');
  await page.locator('#overview-preset-list').selectOption('Offline test');
  await page.locator('#overview-preset-apply').click();
  assert.equal(await page.locator('#overview-date').inputValue(),day);
  // Simulate a failed refresh with cached index retained, then recovery.
  failedPaths.add('sports-daily/index.json');
  await page.locator('#overview-refresh').click();
  await text('#overview-status','บางชุดโหลดไม่สำเร็จ');
  await text('#overview-rows','ใช้ดัชนีเดิม');
  failedPaths.delete('sports-daily/index.json');
  await page.locator('#overview-refresh').click();
  await text('#overview-status','โหลดดัชนีสำเร็จ');
  // Failed snapshot must report an error, not claim zero matches.
  failedPaths.add('sports-daily/football/'+day+'.json.gz');
  await page.locator('#directory-load').click();
  await text('#directory-message','โหลดไม่สำเร็จ');
  await text('#quality-rows','โหลดรายละเอียดไม่สำเร็จ');
  failedPaths.delete('sports-daily/football/'+day+'.json.gz');
  await page.locator('#directory-load').click();
  await text('#match-rows','Alpha FC');
  // Mobile viewport: key controls and scrollable report remain operable.
  await page.setViewportSize({width:390,height:844});
  await openDetails('#quality-history-load');
  await page.locator('#quality-history-load').click();
  await text('#quality-history-result','Coverage');
  await page.locator('#quality-history-graph svg[aria-label="กราฟความครบถ้วนของจุดตรวจ"]').waitFor({state:'visible'});
  await page.locator('#quality-history-graph svg[aria-label="จำนวนชั่วโมงที่พบและไม่พบจุดตรวจ"]').waitFor({state:'visible'});
  assert.equal(await page.locator('#quality-history-graph svg').count(),2);
  await page.locator('#overview-next').click();
  assert.equal(await page.locator('#overview-date').inputValue(),'2026-11-29');
  // Independent fixture day: exercise every supported sport without external requests.
  const allDay='2026-11-29';
  const core=['football','basketball','volleyball','badminton'];
  const supplemental=['futsal','snooker','chess','mma','boxing','muaythai','handball','rugby','cricket'];
  const extra=['baseball','hockey','americanfootball','beachvolleyball','tabletennis',...supplemental];
  const meta={matches:1,tournaments:1,checkedAt:stamp};
  docs['daily/index.json'].dates[allDay]=meta;
  docs['daily/dates/'+allDay+'.json.gz']={matches:[['tennis-1','09:00','e1','a1','b1','scheduled',null,'',[1.8,2.1]]],events:{e1:{title:'Test Tennis',country:'TH',level:'ITF W15'}},players:{a1:{name:'Tennis A'},b1:{name:'Tennis B'}}};
  // Deliberately omit upcoming-registry.json to test dated snapshot fallback.
  for(const sport of [...core,...extra]){
   if(supplemental.includes(sport)){
    docs['center/data/supplement.json'].sports[sport]={dates:{[allDay]:meta}};
    docs['center-feeds/EX-'+sport+'.json.gz']={sport,matches:[{...fixture,date:allDay,id:sport+'-1',competition:'Test '+sport,a:sport+' A',b:sport+' B',provider:'test',checkedAt:stamp}]};
    continue;
   }
   const kind=core.includes(sport)?'sports-daily':'sports-extra';
   const index=docs[kind+'/index.json'].sports;
   index[sport]??={dates:{}};
   index[sport].dates[allDay]=meta;
   docs[kind+'/'+sport+'/'+allDay+'.json.gz']={matches:[{...fixture,id:sport+'-1',competition:'Test '+sport,a:sport+' A',b:sport+' B',prices:sport==='basketball'?[1.8]:sport==='volleyball'?[]:[1.8,2.1]}]};
  }
  await page.setViewportSize({width:1280,height:900});
  await page.locator('#overview-all').click();
  await page.locator('#overview-refresh').click();
  await text('#overview-status','โหลดดัชนีสำเร็จ');
  assert.equal(await page.locator('#overview-rows tr').count(),19);
  await page.locator('#directory-load').click();
  await page.waitForFunction(()=>!document.getElementById('directory-load').disabled);
  assert.equal(await page.locator('#directory-rows tr').count(),19);
  assert.equal(await page.locator('#match-rows tr').count(),19);
  await text('#match-rows','Tennis A');
  for(const sport of [...core,...extra])await text('#match-rows',sport+' A');
  await page.locator('#match-all').click();
  const allCsv=(await download('#match-csv','.csv')).toString('utf8');
  assert.equal(allCsv.trim().split(/\r?\n/).length,20);
  // A verified empty snapshot must be distinct from missing/unavailable data.
  const emptyDay='2026-11-30';
  docs['sports-daily/index.json'].sports.football.dates[emptyDay]={matches:0,tournaments:0,checkedAt:stamp};
  docs['sports-daily/football/'+emptyDay+'.json.gz']={matches:[]};
  await page.goto(origin+'/daily-overview.html?date='+emptyDay+'&sports=football');
  await text('#overview-status','โหลดดัชนีสำเร็จ');
  assert.equal(await page.locator('#overview-rows tr td').first().innerText(),'0');
  await page.locator('#directory-load').click();
  await page.waitForFunction(()=>!document.getElementById('directory-load').disabled);
  await text('#directory-message','พบ 0 / 0');
  assert.equal(await page.locator('#match-export').isDisabled(),true);
  const livePath='live-tennis-daily/tennis/'+day+'.json.gz';
  const receipt={path:livePath,date:day,checkedAt:stamp,provider:'LiveTennisAPI',matches:1};
  docs['api/updates/status']={status:'served',tennisLiveSupplement:receipt};
  docs[livePath]={...receipt,sport:'tennis',matches:[{id:'lta-tennis-fixture-42',date:day,provider:'LiveTennisAPI',
    competition:'Test Open',a:'First',b:'Second',status:'scheduled',dateBasis:'provider_event_date'}]};
  await page.goto(origin+'/daily-overview.html?date='+day+'&sports=tennis');
  await text('#overview-rows','LiveTennisAPI');
  assert.equal(await page.locator('#overview-rows tr td').first().innerText(),'1');
  await page.locator('#directory-load').click();
  await text('#match-rows','First');
  await text('#match-rows','รอตรวจสอบ');
  assert.ok((await page.locator('#match-rows a.open-sport').first().getAttribute('href')).includes('section=daily&day='+day));
  await page.locator('#overview-next').click();
  assert.ok(!(await page.locator('#overview-rows').innerText()).includes('LiveTennisAPI'));
  assert.equal(errors.length,0,errors.join('\n'));
  console.log('PASS: nineteen-sport fixture matrix, dated tennis fallback, mixed price completeness, all-sport CSV and verified empty snapshot.');
  console.log('PASS: offline Chromium navigation, gzip fixtures, watchlist and presets persistence and restore, duplicate/invalid imports, CSV/XLSX downloads, market module routing, health/history charts, source failure/recovery, mobile controls and date reset.');
 }finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));fs.rmSync(tmp,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
