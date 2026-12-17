// Offline integration against the actual Daily controls, reader, and gzip decoder.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {gzipSync}=require('node:zlib');

module.exports=async function checkTennisDailyRefresh(browser,origin){
 const root=path.resolve(__dirname,'../dist'),page=await browser.newPage({timezoneId:'America/Los_Angeles'});
 const html=fs.readFileSync(path.join(root,'index.html'),'utf8').replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,'');
 const errors=[],files=new Map(),before='2026-12-31',after='2027-01-01';
 const index={updatedAt:'2026-12-30T01:00:00Z',dates:{'2026-12-30':{matches:1}}};
 let indexOffline=false;
 page.on('pageerror',e=>errors.push(e.message));
 function publish(date,id,checkedAt){
  const time=date===before?'23:59':'03:00';
  files.set('/live-tennis-daily/tennis/'+date+'.json.gz',{date,provider:'LiveTennisAPI',sport:'tennis',schema:1,
   checkedAt,scope:{endpoint:'/fixtures'},matches:[{date,checkedAt,id:'lta-tennis-'+id,provider:'LiveTennisAPI',
    competition:'Fixture '+id,a:'Player A',b:'Player B',time,start:date+'T'+time+':00+07:00',status:'scheduled'}]});
 }
 const visible=async selector=>page.locator(selector).waitFor({state:'visible',timeout:10000});
 const ready=async id=>visible('#daily-results[data-daily-load-complete="true"] tr[data-fixture-id="lta-tennis-'+id+'"]');
 const focus=async stamp=>{
  await page.clock.setFixedTime(new Date(stamp));
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
 };
 const open=async query=>{
  await page.goto(origin+'/index.html?section=daily'+query);
  await page.evaluate(()=>{
   document.getElementById('section-select').value='daily';
   document.getElementById('daily-content').hidden=false;
  });
  for(const name of ['runtime-data.js','career-high-resolver.js','hub-core.js','tournament-timeline.js','daily.js'])
   await page.addScriptTag({path:path.join(root,name)});
 };
 try{
  await page.route('**/*',route=>{
   const url=new URL(route.request().url());
   if(url.origin!==origin)return route.abort();
   const name=url.pathname.replace(/^\/api\/data\//,'/');
   if(name==='/index.html')return route.fulfill({contentType:'text/html',body:html});
   if(name==='/daily/index.json'&&!indexOffline)return route.fulfill({json:index});
   if(name==='/daily/edition-surfaces.json')return route.fulfill({json:{}});
   if(files.has(name))return route.fulfill({contentType:'application/gzip',body:gzipSync(JSON.stringify(files.get(name)))});
   return route.fulfill({status:404,body:'unavailable'});
  });
  await page.clock.setFixedTime(new Date('2026-12-31T16:58:00Z'));
  await open('');
  await visible('#daily-results .empty-state');
  // No change to the primary index. A previously absent file can arrive later.
  publish(before,1,'2026-12-31T16:58:10Z');
  await focus('2026-12-31T16:59:00Z');
  await ready(1);
  assert.match(await page.locator('#daily-date-calendar [aria-current="date"]').innerText(),/มีข้อมูลเสริม/);
  publish(after,2,'2026-12-31T16:58:10Z');
  await focus('2026-12-31T17:00:01Z'); // midnight beats the two-minute throttle
  await ready(2);
  assert.equal(await page.locator('#daily-date').inputValue(),after);
  assert.equal(new URL(page.url()).searchParams.get('day'),after);
  assert.match(await page.locator('#daily-live-tennis-source').innerText(),/รอข้อมูลรอบวันนี้/);
  indexOffline=true;
  publish(after,3,'2026-12-31T17:02:00Z');
  await focus('2026-12-31T17:03:00Z');
  await ready(3);
  assert.equal(await page.locator('#daily-results tr[data-fixture-id]').count(),1);
  assert.doesNotMatch(await page.locator('#daily-live-tennis-source').innerText(),/รอข้อมูลรอบวันนี้/);
  publish(after,4,'2026-12-31T17:01:30Z');
  await focus('2026-12-31T17:06:00Z');
  await page.locator('#daily-live-tennis-source').filter({hasText:'แสดงข้อมูลเดิม'}).waitFor({timeout:10000});
  await ready(3);
  // Manually chosen dates stay pinned, and Today returns to the actual Thai date.
  await page.locator('#daily-prev').click();await ready(1);
  publish(before,5,'2026-12-31T16:58:40Z');
  await focus('2026-12-31T17:09:00Z');await ready(5);
  assert.equal(await page.locator('#daily-date').inputValue(),before);
  publish(after,6,'2026-12-31T17:08:00Z');
  await page.locator('#daily-today').click();await ready(6);
  assert.equal(await page.locator('#daily-date').inputValue(),after);
  // Even a cold start with an unavailable primary index can show a verified supplement.
  await open('&day='+before);await ready(5);
  assert.match(await page.locator('#daily-range').innerText(),/โหลดดัชนีไม่สำเร็จ/);
  // The index can recover before the day file does. Keep the supplement and retry the file.
  indexOffline=false;
  index.dates[before]={matches:0};
  await focus('2026-12-31T17:12:00Z');
  await page.locator('#daily-range').filter({hasText:'โหลดตารางรอบใหม่ไม่สำเร็จ'}).waitFor({timeout:10000});
  await ready(5);
  files.set('/daily/dates/'+before+'.json.gz',{date:before,events:{},players:{},matches:[]});
  await focus('2026-12-31T17:15:00Z');
  await page.locator('#daily-range').filter({hasText:'ข้อมูลที่ดึงได้'}).waitFor({timeout:10000});
  await ready(5);
  assert.equal(await page.locator('#daily-date').inputValue(),before);
  assert.deepEqual(errors,[]);
  console.log('PASS Tennis Daily Chromium: late arrival, Bangkok rollover, stale response, pinned dates and offline index');
 }finally{await page.close();}
};
