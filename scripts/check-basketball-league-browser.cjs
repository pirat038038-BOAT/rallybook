'use strict';
// Browser integration test with deterministic synthetic archive fixtures.
// No live provider, secrets, deployment, or real user data required.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'../dist');
const master=JSON.parse(fs.readFileSync(path.join(root,'basketball-api/league-master-priority-a.json'),'utf8'));
const nba=master.leagues.find(l=>l.id==='BB0001');
const wnba=master.leagues.find(l=>l.id==='BB0002');
const make=(id,date,score,season=2027,extra={})=>({
 id:'espn-basketball-'+id,date,time:'19:00',start:date+'T12:00:00Z',provider:'ESPN',gender:'men',aId:1,bId:2,a:'Fixture Team A',b:'Fixture Team B',
 status:'completed',score,winner:score[0]>score[1]?1:2,
 sourceContexts:[{provider:'ESPN',teamIds:['1','2'],feed:nba.binding.feed,seasonYear:season,tableKey:'ESPN|'+nba.binding.feed+'|'+season}],...extra
});
const fixtures=[
 make(101,'2026-12-13',[100,90],2027,{halfScoreBasis:'verified_quarter_sum',periodScores:[[20,20,20,40],[25,25,20,20]]}),
 make(102,'2026-12-14',[80,90],2027,{halfScoreBasis:'verified_quarter_sum',periodScores:[[25,25,20,10],[20,20,20,30]]}),
 make(103,'2026-12-15',[90,80],2026),
 make(104,'2026-12-17',[0,0],2027,{status:'scheduled',score:null,winner:null})
];
const dates=Object.fromEntries(fixtures.map(r=>[r.date,{}]));
const index={sports:{basketball:{dates}}};
const fixed=new Date('2026-12-16T12:00:00Z');
const plan={schema:1,sport:'basketball',basis:'priority_a_exact_native_daily_column_observations',target:90,checkedAt:'2026-12-16T11:30:00Z',days:['2026-12-15','2026-12-16','2026-12-17'].map(date=>({date,leagues:master.leagues.map(l=>l.id===nba.id?{id:l.id,provider:'ESPN',status:'observed',measurement:'canonical_display_audit',rows:10,columns:[{name:'ราคา A',eligible:10,available:2,missing:8,to90:7},{name:'วันแข่งขัน',eligible:10,available:9,missing:1,to90:0}]}:{id:l.id,provider:l.binding?.provider??null,status:l.binding?'archive_unavailable':'unmapped',rows:null,columns:null})}))};
async function run(){
 const browser=await chromium.launch({headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.clock.setFixedTime(fixed);
  await page.route('**/*',async route=>{
   const p=new URL(route.request().url()).pathname;
   const json=data=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
   const asset=(file,type)=>route.fulfill({status:200,contentType:type,body:fs.readFileSync(path.join(root,file))});
   if(p==='/basketball-center.html')return asset('basketball-center.html','text/html; charset=utf-8');
   if(p==='/runtime-data.js')return route.fulfill({status:200,contentType:'application/javascript',body:''});
   if(p==='/api/data/hub-core.js')return asset('hub-core.js','application/javascript');
   if(p==='/api/data/basketball-center.js')return asset('basketball-center.js','application/javascript');
   if(p==='/basketball-api/league-master-priority-a.json')return json(master);
   if(p==='/sports-daily/index.json')return json(index);
   if(p==='/basketball-api/priority-column-plan.json')return json(plan);
   if(p==='/sports-detail/basketball/historical-ranks.json.gz')return json({version:1,sport:'basketball',entries:[]});
   const date=p.match(/^\/sports-daily\/basketball\/(\d{4}-\d{2}-\d{2})\.json\.gz$/)?.[1];
   if(date&&dates[date])return json({sport:'basketball',date,matches:fixtures.filter(r=>r.date===date)});
   return route.fulfill({status:404,body:'fixture intentionally unavailable'});
  });
  const data=page.locator('#bc-data'),tab=v=>page.locator('[data-bc-view="'+v+'"]');
  const contains=async str=>page.waitForFunction(s=>document.getElementById('bc-data').textContent.includes(s),str,{timeout:10000});
  const select=async(v,str)=>{await tab(v).click();await contains(str);assert.equal(await tab(v).getAttribute('aria-pressed'),'true');assert.equal(new URL(page.url()).searchParams.get('view'),v);};
  await page.goto('http://127.0.0.1:4173/basketball-center.html?league=BB0001&view=league');
  await contains('Fixture Team A');
  assert.equal(await page.locator('[data-bc-view]').count(),37);
  assert.equal(await page.locator('#bc-total').textContent(),String(master.leagues.length));
  assert.ok((await page.locator('#bc-breadcrumb').textContent()).includes(nba.name));
  await data.locator('[data-bc-quick="archive"]').click();
  await contains('พบ 4 นัด');
  assert.equal(new URL(page.url()).searchParams.get('view'),'archive');
  await select('history','พบ 3 นัด');
  await select('upcoming','พบ 1 นัด');
  await select('timeline','พบ 1 นัดในวันที่เลือก');
  assert.equal(await data.locator('svg').count(),1);
  await select('daily','พบ 0 นัด');
  await select('seasoncompare','ทีมที่มีรหัสและชื่อตรงกัน');
  await page.locator('#bc-season-a').selectOption('2026');
  await contains('เลือกสองฤดูกาลที่แตกต่างกัน');
  await page.locator('#bc-season-b').selectOption('2027');
  await contains('ทีมที่มีรหัสและชื่อตรงกัน');
  await select('stages','Native stage');
  await contains('ไม่สร้างตารางสายสมมติ');
  await page.locator('#bc-team').selectOption('1');
  await page.locator('#bc-opponent').selectOption('2');
  await page.locator('#bc-window').selectOption('5');
  await select('leagueperiods','ฟอร์ม Overall / Home / Away');
  await select('formtable','ตารางฟอร์มทีม');
  await select('calendarstats','Weekly / Monthly Team Analytics');
  await page.locator('#bc-calendar-unit').selectOption('month');
  await contains('2026-12-31');
  await select('rankhistory','อันดับก่อนแข่ง');
  await select('research','Comeback / Lost lead');
  assert.ok((await data.textContent()).includes('Fixture Team B'));
  const downloadPromise=page.waitForEvent('download');
  await page.locator('#bc-research-export').click();
  const download=await downloadPromise;
  assert.ok(download.suggestedFilename().endsWith('.csv'));
  assert.ok(fs.readFileSync(await download.path(),'utf8').includes('Fixture Team A'));
  await select('leaguequality','FT / winner verified');
  await contains('โหลดรายงาน Hourly Health ไม่สำเร็จ');
  await select('prioritycolumns','Recovery Workbench');
  await contains('เซลล์ที่ต้องเติม 24');
  await page.locator('#bc-wb-date').selectOption('2026-12-17');
  await contains('เซลล์ที่ต้องเติม 8');
  await page.locator('#bc-wb-family').selectOption('odds');
  await contains('เซลล์ที่ต้องเติม 7');
  const wbDownload=page.waitForEvent('download');
  await page.locator('#bc-wb-export').click();
  const wbFile=await wbDownload;
  const wbCsv=fs.readFileSync(await wbFile.path(),'utf8');
  assert.ok(wbCsv.includes('2026-12-17'));
  assert.ok(!wbCsv.includes('2026-12-15'));
  assert.ok(wbCsv.includes('ราคา A'));
  // Invalid range remains visible across tab navigation, then recovers.
  await page.locator('#bc-from').fill('2026-12-20');
  await page.locator('#bc-to').fill('2026-12-01');
  await page.locator('#bc-reload').click();
  await contains('เลือกช่วงวันที่ให้ถูกต้อง');
  await select('history','เลือกช่วงวันที่ให้ถูกต้อง');
  await page.locator('#bc-from').fill('2026-12-13');
  await page.locator('#bc-to').fill('2026-12-17');
  await page.locator('#bc-reload').click();
  await contains('พบ 3 นัด');
  // Mobile overflow must stay inside scrollable tables/charts.
  await page.setViewportSize({width:390,height:844});
  await select('league','Fixture Team A');
  const width=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth}));
  assert.ok(width.scroll<=width.client+1,JSON.stringify(width));
  await page.locator('#bc-search').fill(wnba.id);
  await page.locator('.bc-league').filter({hasText:wnba.id}).click();
  await contains('ยังไม่พบผลที่ยืนยันได้');
  assert.equal(new URL(page.url()).searchParams.get('league'),wnba.id);
  assert.equal(await page.locator('#bc-team').inputValue(),'');
  assert.equal(await page.locator('#bc-opponent').inputValue(),'');
  await page.reload();
  await contains('ยังไม่พบผลที่ยืนยันได้');
  assert.equal(new URL(page.url()).searchParams.get('league'),wnba.id);
  assert.deepEqual(errors,[]);
  console.log('Basketball browser smoke passed: archive, history, timeline, seasons, research, CSV, quality, range recovery, mobile and league deep links');
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
