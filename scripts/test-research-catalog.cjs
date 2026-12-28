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
  let fail=false, broken=false, corruptExtra=false;
  let registry=null, wrongHalf=false, badSport=false, holdRecent=null;
  const gzip=require('node:zlib').gzipSync;
  const dates=n=>new Date(Date.now()-n*86400000).toISOString().slice(0,10);
  const recent={schema:1,from:dates(30),to:dates(1),
    columns:['date','time','a','b','scoreA','scoreB','league','provider','id','gender','discipline','detail'],sports:{}};
  for(const sport of ['tennis','football','volleyball','basketball','badminton']){
    recent.sports[sport]={state:'ready',read:32,excluded:0,ambiguous:0,invalid:[],missing:[],supplement:[],
      rows:Array.from({length:32},(_,i)=>[dates(i===0?1:2),'10:00','Side '+i,'=Fixture',2,0,'Open','Example',
        sport+'-'+i,'men',i?'doubles':'singles',''])};
  }
  async function download(selector){
    const [event]=await Promise.all([page.waitForEvent('download'),page.locator(selector).click()]);
    return fs.readFileSync(await event.path(),'utf8').split('\r\n');
  }
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',async route=>{
    const u=new URL(route.request().url());
    if(u.origin!==origin||route.request().method()!=='GET')return route.abort();
    const file=path.resolve(root,'.'+decodeURIComponent(u.pathname).replace(/^\/api\/data\//,'/'));
    if(file.endsWith('/research-recent.json.gz')){
      if(holdRecent)await holdRecent;
      const doc=structuredClone(recent);
      if(broken)doc.schema=7;
      if(badSport)doc.sports.tennis.rows[1][8]=doc.sports.tennis.rows[0][8];
      return route.fulfill({body:gzip(JSON.stringify(doc))});
    }
    if(registry&&file.endsWith('/research-data/sources.json'))return route.fulfill({json:registry});
    if(wrongHalf&&file.endsWith('openligadb-bl1.json.gz')){
      // A proxy can return decoded JSON. Keep the metadata and row count intact.
      const data=JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(file)));
      data.rows[0][5]=data.rows[0][3]+1;
      return route.fulfill({json:data});
    }
    if(corruptExtra&&file.endsWith('wikidata-tennis.json.gz'))return route.fulfill({body:gzip(JSON.stringify({}))});
    if(fail&&file.endsWith('openligadb-bl1.json.gz'))return route.fulfill({status:503});
    return file.startsWith(root+path.sep)&&fs.statSync(file,{throwIfNoEntry:false})?.isFile()?
      route.fulfill({path:file}):route.fulfill({status:404});
  });
  try{
    await page.goto(origin+'/sports-home.html?sport=tennis');
    await page.locator('#sport-picker [data-game=football]').click();
    assert.equal(await page.locator('#research-frame,#source-hub').count(),0);
    const research=page.locator('header #open-research');
    assert.equal(await research.getAttribute('href'),'sports-research.html?sport=football');
    const hub=page.locator('header #research-hub-nav');
    assert.equal(await hub.getAttribute('href'),'research-hub.html?sport=football');
    assert(await hub.isVisible());
    await research.click();
    await page.waitForURL(origin+'/sports-research.html?sport=football');
    assert.equal(await page.locator('#sport').inputValue(),'football');
    const catalog=page.locator('#db-supplement');
    assert.equal(await catalog.getAttribute('href'),'research-source-center.html?sport=football');
    await catalog.click();
    await page.waitForURL(origin+'/research-source-center.html?sport=football');
    await page.locator('#catalog-list button').first().waitFor();
    await page.locator('#recent-csv').waitFor();
    async function checkLinks(sport) {
      const suffix=sport?'?sport='+sport:'';
      assert.equal(await page.locator('#source-research').getAttribute('href'),'sports-research.html'+suffix);
      assert.equal(await page.locator('#source-home').getAttribute('href'),'sports-home.html'+suffix);
    }
    await checkLinks('football');
    assert.equal(await page.locator('#catalog-list button').count(),manifest.sources.filter(s=>s.sport==='football').length);
    await page.locator('#catalog-sports button').first().click();
    assert.equal(await page.locator('#catalog-list button').count(),manifest.sources.length);
    await checkLinks('');
    assert.equal((await download('#catalog-csv')).length,manifest.sources.length+1);
    assert.equal(await page.locator('#recent-table tbody tr').count(),30);
    assert.equal(await page.locator('#recent-plot button').count(),30);
    await page.locator('[data-sport=tennis]').click();
    await checkLinks('tennis');
    await page.locator('#recent-next').click();
    assert.equal(await page.locator('#recent-table tbody tr').count(),2);
    await page.locator('#recent-plot button').last().click();
    const csv=await download('#recent-csv');
    assert.equal(csv.length,2);
    assert(csv[1].includes("'=Fixture"));
    assert(csv[1].includes('match=tennis-0'));
    await page.fill('#recent-start',dates(1));
    await page.fill('#recent-end',dates(2));
    assert(await page.locator('#recent-csv').isDisabled());
    await page.locator('#recent-clear').click();
    await page.fill('#recent-q','side 31');
    assert.equal(await page.locator('#recent-table tbody tr').count(),1);
    await page.reload();
    await page.locator('#recent-scroll').waitFor();
    assert.equal(await page.locator('#recent-q').inputValue(),'side 31');
    assert.equal(await page.locator('#recent-table tbody tr').count(),1);
    corruptExtra=true;
    await page.locator('[data-key=wikidata-tennis]').click();
    await page.waitForFunction(()=>document.querySelector('#row-status').textContent.includes('เปิดข้อมูลไม่ได้'));
    assert(await page.locator('#rows-csv').isHidden());
    corruptExtra=false;
    broken=true;
    await page.reload();
    await page.locator('#recent-retry').waitFor();
    assert(await page.locator('#recent-body').isHidden());
    await page.locator('#rows-csv').waitFor();
    await page.fill('#row-search','Wimbledon');
    await page.fill('#row-from','1950-01-01');
    const partial=await download('#rows-csv');
    assert(partial.length>1&&partial.slice(1).every(r=>r.includes('Wimbledon')&&r.includes('CC0')));
    await page.reload();
    await page.locator('#rows-csv').waitFor();
    assert.equal(await page.locator('#row-search').inputValue(),'Wimbledon');
    assert.equal(await page.locator('#row-from').inputValue(),'1950-01-01');
    assert.equal((await download('#rows-csv')).length,partial.length);
    broken=false;
    await page.locator('#recent-retry').click();
    await page.locator('#recent-body').waitFor();
    await page.locator('#catalog-sports button').first().click();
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
    // A corrupt manifest must never turn into an apparent zero sources count.
    registry={...manifest,sources:[...manifest.sources,manifest.sources[0]]};
    let release;
    holdRecent=new Promise(resolve=>{release=resolve;});
    badSport=true;
    await page.goto(origin+'/research-source-center.html?sport=tennis&find=old-filter');
    await page.locator('#catalog-retry').waitFor();
    await page.locator('[data-sport=football]').click();
    assert.match(await page.locator('#catalog-status').textContent(),/อ่านทะเบียนไม่ได้/);
    assert.equal(await page.locator('#source-totals div').count(),0);
    assert(await page.locator('#catalog-csv').isDisabled());
    release();holdRecent=null;
    await page.locator('#recent-scroll').waitFor();
    assert.equal(await page.locator('#recent-q').inputValue(),'');
    assert.equal(await page.locator('#recent-table tbody tr').count(),30);
    await page.locator('[data-sport=""]').click();
    assert.match(await page.locator('#recent-count').textContent(),/128 คู่/);
    assert.match(await page.locator('#recent-status').textContent(),/เทนนิส/);
    await page.locator('[data-sport=tennis]').click();
    assert.equal(await page.locator('#recent-table tbody tr').count(),0);
    assert(await page.locator('#recent-csv').isDisabled());
    assert(await page.locator('#recent-plot').isHidden());
    assert.match(await page.locator('#recent-audit').textContent(),/ไม่ผ่านการตรวจ/);
    badSport=false;
    await page.locator('#recent-retry').click();
    await page.locator('#recent-scroll').waitFor();
    assert.match(await page.locator('#recent-count').textContent(),/32 คู่/);
    assert.equal(await page.locator('[data-sport=tennis] small').count(),1);
    await page.locator('[data-sport=football]').click();
    const previous=new Date(Date.parse(manifest.date)-86400000).toISOString().slice(0,10);
    registry={...manifest,sources:manifest.sources.map(s=>s.id==='openligadb-bl1'?
      {...s,retainedFrom:previous,refreshError:'download'}:s)};
    await page.locator('#catalog-retry').click();
    await page.locator('#catalog-retained').waitFor();
    await page.locator('#source-type').selectOption('retained');
    assert((await download('#catalog-csv')).some(r=>r.includes(previous)&&r.includes('download')));
    wrongHalf=true;
    await page.locator('[data-key=openligadb-bl1]').click();
    await page.locator('#row-retry').waitFor();
    assert((await page.locator('#dataset-freshness').textContent()).includes(previous));
    assert.equal(await page.locator('#data-table tbody tr,#dataset-links [download]').count(),0);
    assert(await page.locator('#rows-csv').isHidden());
    wrongHalf=false;
    await page.locator('#row-retry').click();
    await page.locator('#data-table tbody tr').first().waitFor();
    assert((await download('#rows-csv'))[1].includes('ใช้ข้อมูลรอบ '+previous));
    registry=null;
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
    await page.waitForURL(origin+'/sports-research.html?sport=football&league=bl1#research-module-26');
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
    await page.setViewportSize({width:375,height:812});
    await page.goto(origin+'/research-hub.html?sport=football');
    assert.equal(await page.locator('#sport option').count(),19);
    for(const id of ['provider','size']){
      const state=await page.locator('#'+id).evaluate(e=>{
        const css=getComputedStyle(e);
        return e.selectedOptions[0].text.trim()&&css.color!==css.backgroundColor;
      });
      assert.equal(state,true,id+' selection must be readable');
    }
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    await page.selectOption('#size','5');
    assert(await page.locator('#freeFeeds .free-row').count()>=8);
    assert(await page.locator('#freeCsv').isEnabled());
    await page.click('#openForm');
    await page.locator('#splitResults strong').first().waitFor();
    assert.equal(await page.inputValue('#windowSize'),'5');
    assert.equal(await page.locator('#splitResults strong').count(),2);
    const lenses=await page.locator('#lxView option').evaluateAll(nodes=>nodes.map(n=>n.value));
    assert.equal(lenses.length,13);
    for(const lens of lenses){
      await page.selectOption('#lxView',lens);
      assert.equal(new URL(page.url()).searchParams.get('lens'),lens);
      await page.waitForFunction(()=>!document.getElementById('lxBody').innerText.includes('กำลังตรวจหลักฐาน'));
      assert((await page.locator('#lxBody').innerText()).trim(),lens);
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),lens);
    }
    await page.click('#lxBuilder');
    await page.fill('#lx-rankMin','30');
    await page.fill('#lx-rankMax','10');
    await page.click('#lxBody form button[type=submit]');
    assert((await page.locator('#lxBody [role=alert]').innerText()).trim());
    await page.fill('#lx-rankMin','1');
    await page.click('#lxBody form button[type=submit]');
    assert.equal(new URL(page.url()).searchParams.get('lx_rankMax'),'10');
    await page.click('#lxReset');
    assert.equal(new URL(page.url()).searchParams.get('lx_rankMax'),null);
    assert.deepEqual(errors,[]);
    console.log('PASS catalog',manifest.sources.length,'feeds, mobile, search, paging, integration, failure handling, matches',expected);
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
