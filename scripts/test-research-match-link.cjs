// Run with Playwright, from the repository root. No requests leave the checkout.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gunzipSync, gzipSync } = require('node:zlib');
const { chromium } = require('playwright');

const root = path.resolve('dist');
const origin = 'http://127.0.0.1';
const today = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Bangkok'}).format(new Date());
const shift = (day, n) => new Date(Date.parse(day) + n * 86400000).toISOString().slice(0,10);
const read = file => JSON.parse(gunzipSync(fs.readFileSync(path.join(root, file))));
const historyFile = sport => 'sports-detail/' + sport + '/history.json.gz';

function example(sport) {
  if (sport === 'tennis') {
    const dir = 'daily/dates';
    for (const file of fs.readdirSync(path.join(root,dir)).sort().reverse()) {
      if (!file.endsWith('.json.gz') || file.slice(0,10) >= today) continue;
      const { date, matches } = read(dir + '/' + file);
      const m = matches.find(row => row[5] === 'completed' && [1,2].includes(row[6]) &&
        row[7] && !/retir|walk|withdraw|cancel|default/i.test(row[7]) && !row[16]?.sourceConflicts?.length);
      if (m) return {id:m[0], aKey:m[3], bKey:m[4], date, provider:'Rallybook tennis snapshot'};
    }
  } else {
    const row = read(historyFile(sport)).matches.find(m => m.date < today && m.status === 'completed' &&
      m.score?.length === 2 && !m.periodScoreConflict && !m.sourceConflicts?.length && m.aKey && m.bKey &&
      (!m.checkedAt || Date.parse(m.checkedAt) >= Date.parse(m.start)) && !/retir|walk|withdraw|cancel|default|penalt|awarded/i.test(m.statusDetail));
    if (row) return row;
  }
  throw Error('Missing test sample for ' + sport);
}

async function run() {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_PATH});
  try {
    const page = await browser.newPage({timezoneId:'Asia/Bangkok'});
    const errors = [];
    let mock, reads = 0;
    page.on('pageerror',e=>errors.push(e.stack || e.message));
    await page.route('**/*', req => {
      const url = new URL(req.request().url());
      if (url.origin !== origin || req.request().method() !== 'GET') return req.abort();
      const rel = decodeURIComponent(url.pathname).replace(/^\/(api\/data\/)?/, '');
      if (rel.endsWith('history.json.gz') || rel === 'daily/index.json') reads++;
      if (mock && rel === historyFile('football')) return req.fulfill(mock);
      const file = path.resolve(root, rel);
      if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) return req.fulfill({status:404});
      return req.fulfill({path:file});
    });
    await page.addInitScript(() => {
      const sport = new URL(location.href).searchParams.get('sport');
      localStorage.setItem('rallybook.research.ui.v39',JSON.stringify({
        version:1,sport,from:'2000-01-01',to:'2000-01-02',n:'5',venue:'b',menu:'research-module-7',
        filters:{scope:'old',a:'wrong',b:'wrong2',league:'stale',surface:'clay',rankband:'100'}
      }));
    });
    async function open(params, hash='') {
      await page.goto(origin+'/sports-research.html?'+new URLSearchParams(params)+hash);
      await page.waitForFunction(()=> !document.querySelector('#load').disabled);
      assert.deepEqual(errors, []);
      return page.evaluate(()=>{
        const byId=id=>document.getElementById(id);
        const status=byId('research-match-status');
        const v=Object.fromEntries(['sport','from','to','n','venue','a','b','league','surface','rankband','scope'].map(id=>[id,byId(id).value]));
        return {...v,state:status.dataset.state,notice:status.textContent,hash:location.hash,
          pair:byId('research-pair').selectedOptions[0]?.textContent, h2h:byId('headtable').textContent,
          archive:byId('status').textContent};
      });
    }
    const query=(sport,m)=>({sport,match:m.id,provider:m.provider,from:shift(m.date,-6),to:m.date});
    const football=example('football');
    const base=query('football',football);
    for (const sport of ['football','tennis','basketball','volleyball','badminton']) {
      const m = sport === 'football' ? football : example(sport);
      const params = query(sport,m);
      if (sport==='tennis') delete params.provider;
      const result = await open(params);
      assert.equal(result.state,'selected',JSON.stringify(result));
      assert.equal(result.hash,'#research-module-3');
      await page.locator('#research-module-3').waitFor({state:'visible'});
      assert(await page.locator('#research-match-status').isVisible());
      assert.equal(result.sport,sport);
      assert.equal(result.from,params.from);
      assert.equal(result.to,m.date);
      assert.equal(result.n,'all');
      assert.equal(JSON.parse(result.scope)[0],m.provider);
      assert.equal(result.a,m.aKey);
      assert.equal(result.b,m.bKey);
      assert.equal(result.venue+result.league+result.surface+result.rankband,'');
      assert(result.h2h.includes(m.date));
      assert(result.notice.includes(m.date));
      for (const side of ['a','b']) {
        const name = await page.locator('#'+side+' option:checked').textContent();
        assert(result.pair.includes(name));
      }
      console.log(sport,m.date,'OK');
    }

    const other = {...football,provider:'Second provider'};
    mock = {body:gzipSync(JSON.stringify({sport:'football',matches:[other,football]}))};
    const {provider,...withoutProvider} = base;
    const ambiguous = await open(withoutProvider);
    assert.equal(ambiguous.state,'ambiguous');
    assert.equal(ambiguous.a+ambiguous.b,'');
    const explicit = await open({...base,from:shift(base.to,-89)},'#research-module-2');
    assert.equal(explicit.state,'selected');
    assert.equal(JSON.parse(explicit.scope)[0],provider);
    assert.equal(explicit.hash,'#research-module-2');
    await page.locator('#a').selectOption('',{force:true});
    assert(!new URL(page.url()).searchParams.has('match'));
    assert(await page.locator('#research-match-status').isHidden());

    // More than 30 other pairs, and a newer match in the opposite order.
    const older = {...football,date:shift(football.date,-1),start:new Date(Date.parse(football.start)-86400000).toISOString()};
    const latest = {...football,id:'another',a:football.b,b:football.a,aKey:football.bKey,bKey:football.aKey};
    const extra = Array.from({length:35},(_,i)=>({...football,id:'extra-'+i,aKey:'x'+i,a:'Example '+i}));
    mock={body:gzipSync(JSON.stringify({sport:'football',matches:[...extra,older,latest]}))};
    const dashboard = await open(base,'#research-sport-dashboard-v33');
    assert.equal(dashboard.hash,'#research-sport-dashboard-v33');
    assert.equal(dashboard.pair,football.a+' – '+football.b+' (2)');
    await page.locator('#research-compare').click();
    await page.locator('#research-module-3').waitFor({state:'visible'});
    assert.equal(await page.locator('#headtable tbody tr').count(),2);
    assert.equal(await page.locator('#a').inputValue(),football.aKey);
    assert.equal(await page.locator('#b').inputValue(),football.bKey);

    for (const patch of [{match:'not-in-archive'},{provider:'unknown'}]) {
      const r=await open({...base,...patch});
      assert.equal(r.state,'missing');
      assert.equal(r.a+r.b,'');
    }
    mock={status:503};
    assert.equal((await open(base)).state,'failed');
    const before=reads;
    for (const bad of [{from:shift(base.to,-90)},{to:shift(today,1)},{from:'2025-02-29'},{from:''},{to:''},{from:shift(base.to,1)},{sport:'unknown'},{match:''},{provider:''}]) {
      assert.equal((await open({...base,...bad})).state,'invalid');
    }
    assert.equal((await open([...Object.entries(base),['match','again']])).state,'invalid');
    assert.equal(reads,before,'invalid links must not read an archive');
    mock=null;
    const normal=await open({sport:'football',from:base.from,to:base.to},'#research-module-7');
    assert.equal(normal.from,'2000-01-01');
    assert.equal(normal.hash,'#research-module-7');
    assert.equal(normal.notice,'');
    assert.deepEqual(errors,[]);
    console.log('OK: provider disambiguation, bounds, archived preferences, custom routes, missing results and failed load');
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e);process.exitCode=1});
