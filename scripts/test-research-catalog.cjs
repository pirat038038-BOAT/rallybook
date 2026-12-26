// Offline tests use only same-origin public assets from this checkout.
'use strict';
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve('dist');
const origin='http://127.0.0.1';
const manifest=JSON.parse(fs.readFileSync(path.join(root,'research-data/sources.json')));
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  const page=await browser.newPage({timezoneId:'Asia/Bangkok',viewport:{width:1366,height:900}});
  const errors=[];
  let fail=false;
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin!==origin||route.request().method()!=='GET')return route.abort();
    const file=path.resolve(root,'.'+decodeURIComponent(u.pathname).replace(/^\/api\/data\//,'/'));
    if(fail&&file.endsWith('openligadb-bl1.json.gz'))return route.fulfill({status:503});
    return file.startsWith(root+path.sep)&&fs.statSync(file,{throwIfNoEntry:false})?.isFile()?
      route.fulfill({path:file}):route.fulfill({status:404});
  });
  try{
    await page.goto(origin+'/sports-home.html?sport=tennis');
    await page.locator('[data-game=football]').click();
    assert.equal(await page.locator('#source-hub').getAttribute('href'),'research-source-center.html?sport=football');
    await page.locator('#source-hub').click();
    await page.locator('#catalog-list button').first().waitFor();
    assert.equal(await page.locator('#catalog-list button').count(),manifest.sources.filter(s=>s.sport==='football').length);
    await page.locator('#catalog-sports button').first().click();
    assert.equal(await page.locator('#catalog-list button').count(),manifest.sources.length);
    for(const s of manifest.sources){
      await page.locator('[data-key="'+s.id+'"]').click();
      if(s.kind){
        await page.locator('#data-table tbody tr').first().waitFor({timeout:8000});
        assert.equal(await page.locator('#data-table tbody tr').count(),Math.min(s.count,40));
      }else{
        assert.equal(await page.locator('#data-table tbody tr').count(),0);
        assert.equal(await page.locator('#dataset-links [download]').count(),0);
      }
    }
    await page.setViewportSize({width:360,height:840});
    await page.locator('[data-sport=badminton]').click();
    await page.fill('#source-search','ปฏิทิน');
    await page.locator('[data-key=wikidata-badminton]').click();
    await page.locator('#data-table tbody tr').first().waitFor();
    await page.locator('#next-page').click();
    assert.match(await page.locator('#current-page').textContent(),/หน้า 2/);
    await page.fill('#row-search','Sudirman');
    assert(await page.locator('#data-table tbody tr').count()>0);
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    await page.locator('[data-sport=football]').click();
    await page.locator('[data-key=openligadb-bl1]').click();
    await page.locator('#dataset-links a').filter({hasText:'โมดูล 26'}).click();
    await page.waitForFunction(()=>document.getElementById('periodStatus').textContent.includes('OpenLigaDB'),null,{timeout:90000});
    assert.equal(await page.locator('#periodFootballSource').inputValue(),'bl1');
    const day=manifest.date;
    const from=new Date(Date.parse(day)-365*86400000).toISOString().slice(0,10);
    const to=new Date(Date.parse(day)-86400000).toISOString().slice(0,10);
    const expected=manifest.sources.filter(s=>s.provider==='OpenLigaDB').map(s=>
      JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(path.join(root,'research-data',s.id+'.json.gz'))))
      .rows.filter(row=>row[0]>=from&&row[0]<=to).length).reduce((a,b)=>a+b,0);
    await page.locator('#periodFootballSource').selectOption('openliga');
    await page.fill('#periodDate',to);
    await page.locator('#periodLoad').click();
    await page.waitForFunction(()=>!document.getElementById('periodLoad').disabled);
    assert((await page.locator('#periodStatus').textContent()).includes(expected+' / '+expected));
    assert(await page.locator('#periodCsv').isEnabled());
    fail=true;
    await page.locator('#periodLoad').click();
    await page.waitForFunction(()=>!document.getElementById('periodLoad').disabled);
    assert(await page.locator('#periodCsv').isDisabled());
    assert.equal(await page.locator('#periodTable tbody tr').count(),0);
    assert.deepEqual(errors,[]);
    console.log('PASS catalog',manifest.sources.length,'feeds, mobile, search, paging, integration, failure handling, matches',expected);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
