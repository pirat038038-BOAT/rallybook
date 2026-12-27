// Run from repo root: node scripts/test-sport-research-browser.cjs
// Playwright + Chromium. All requests use this checkout, with an isolated profile.
// No live Worker, external requests, writes to the archive, or real approvals.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { gzipSync, gunzipSync } = require('node:zlib');
const { chromium } = require('playwright');
const root = path.resolve('dist');
const evidence = process.env.RESEARCH_EVIDENCE_DIR || 'tennis-research-evidence';
const sports = ['football', 'tennis', 'basketball', 'volleyball', 'badminton'];
const centerCodes = {
  football:'FB', basketball:'BB', volleyball:'VB', beachvolleyball:'BV',
  baseball:'BS', hockey:'IH', americanfootball:'AF', tabletennis:'TT'
};
const extendedSports = Object.keys(centerCodes).filter(sport => !sports.includes(sport));
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Bangkok' }).format(new Date());
const origin = 'http://127.0.0.1';
const report = {
  basis: 'Local archive in Chromium. Route counts measure navigation only. Model output and cross-provider identities depend on the sample.',
  sports: [], errors: []
};

// Use closed days from the checkout, even when testing a past release.
function sample(sport) {
  const tennis = sport === 'tennis';
  const read = (dir, file) => JSON.parse(gunzipSync(fs.readFileSync(path.join(root, dir, file))));
  const dates = dir => fs.readdirSync(path.join(root, dir))
    .filter(f => /^\d{4}-\d{2}-\d{2}\.json\.gz$/.test(f) && f.slice(0, 10) < today)
    .sort().reverse();
  const daily = tennis ? 'daily/dates' : 'sports-daily/' + sport;
  const file = dates(daily).find(f => read(daily, f).matches.some(m => (tennis ? m[5] : m.status) === 'completed'));
  assert(file, sport + ': no archived results');
  const to = file.slice(0, 10);
  const from = new Date(Date.parse(to) - 29 * 86400000).toISOString().slice(0, 10);
  const preview = path.join(root, daily, file);
  const oddsDir = 'odds-history/' + sport;
  const odds = dates(oddsDir).find(f => read(oddsDir, f).records?.length);
  return { from, to, preview, oddsDate: odds?.slice(0, 10) };
}

async function route(page, id) {
  const key = typeof id === 'number' ? 'research-module-' + id : id;
  await page.evaluate(key => { location.hash = key; }, key);
  await page.locator('#' + key).waitFor({ state: 'visible' });
}

async function download(page, id) {
  const [file] = await Promise.all([page.waitForEvent('download'), page.locator('#' + id).click()]);
  const data = fs.readFileSync(await file.path());
  assert(data.length, id + ': empty export');
  return data;
}

async function testSport(page, sport, transport) {
  const { from, to, preview, oddsDate } = sample(sport);
  const entry = { sport, from, to, oddsDate, modules: [] };
  report.sports.push(entry);
  const el = id => page.locator('#' + id);
  const rows = id => el(id).locator('tbody tr').count();
  const click = id => el(id).click();
  const ready = id => page.waitForFunction(id => !document.getElementById(id).disabled, id, { timeout: 120000 });
  const json = async id => JSON.parse(await download(page, id));
  const visit = id => route(page, id);
  const states = () => page.evaluate(() => window.researchModuleReadiness().map(m => m.state));
  const setDate = async (id, date) => {
    await el(id).fill(date);
    await el(id).dispatchEvent('change');
  };
  const upload = (id, data) => el(id).setInputFiles({
    name: id + '.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(data))
  });

  await visit(1);
  if (sport !== await el('sport').inputValue()) {
    await el('sport').selectOption(sport);
    assert.equal(await rows('history'), 0, 'stale match list after sport switch');
    assert.equal(await rows('autoImportTable'), 0, 'stale import summary');
    assert.equal(await rows('autoStatsTable'), 0, 'stale stats after sport switch');
    assert(await el('autoCoverageExport').isDisabled(), 'previous sport export still available');
  }
  await setDate('from', from);
  await setDate('to', to);
  await click('load');
  await ready('load');
  entry.status = await el('status').textContent();
  assert.equal(await el('status').getAttribute('data-archive-state'),'READY',entry.status);
  assert(await el('scope').locator('option').count() > 0, sport + ': ' + entry.status);
  assert((await el('autoImportTable').textContent()).includes(sport), sport + ': snapshot not shared');
  assert((await el('autoStatsStatus').textContent()).includes(sport), sport + ': incorrect statistics scope');
  assert.equal(await rows('autoCoverageTable'), 30, sport + ': daily audit missing');
  const before = await states();
  assert.equal(before[0], 'INPUT_READY');
  assert.equal(before[2], 'SELECT_PAIR');
  if (sport === 'football') {
    const options = await el('a').locator('option').count();
    transport.reject = '/sports-detail/football/history.json.gz';
    await click('load');
    await ready('load');
    transport.reject = '';
    assert(transport.rejected > 0, 'failure injection not reached');
    assert.match(await el('status').textContent(), /snapshot เดิม/);
    assert.equal((await states())[0], 'FALLBACK');
    assert.equal(await el('a').locator('option').count(), options, 'lost choices after failed reload');
    assert.equal(await rows('autoCoverageTable'), 30, 'lost snapshot after failed reload');
    entry.recovered = true;
    await click('load');
    await ready('load');
    assert.equal((await states())[0], 'INPUT_READY');
  }

  assert.equal(await el('together-link').getAttribute('href'),'sports-home.html?sport='+sport);
  assert.equal(await el('db-supplement').getAttribute('href'),'research-source-center.html?sport='+sport);
  // Select a real pair via the dashboard rather than matching by display name.
  await visit('research-sport-dashboard-v33');
  assert(await el('import-check').isVisible());
  await el('import-check-detail').evaluate(d=>d.open=true);
  const checked=(await download(page,'import-check-export')).toString('utf8').trim().split(/\r?\n/);
  assert(checked.length>1);
  let accepted=0;
  for(const line of checked.slice(1)){
    const fields=line.slice(1,-1).split('","');
    assert.equal(fields[0],sport);
    const [read,ok,pending,invalid,duplicate,recovered]=fields.slice(6,12).map(Number);
    assert.equal(read,ok+pending+invalid+duplicate);
    assert(ok>=recovered);
    accepted+=ok;
  }
  assert(entry.status.includes('ผลที่ใช้ '+accepted),'audit reconciles to the applied snapshot');
  await el('import-check-detail').evaluate(d=>d.open=false);
  await visit(1);
  const first=await el('a').locator('option').nth(1).getAttribute('value');
  await el('a').selectOption(first);
  await el('b').selectOption(first);
  assert.equal(await el('b').inputValue(),'');
  assert(await el('selection-note').isVisible());
  assert.equal((await states())[2],'SELECT_PAIR');
  await visit('research-sport-dashboard-v33');
  await click('research-compare');
  await el('research-module-3').waitFor({ state: 'visible' });
  assert.notEqual(await el('a').inputValue(), await el('b').inputValue());
  assert.equal((await states())[2], 'INPUT_READY');
  for (const id of ['form','headtable','history','scoretable','qualitytable','rc47Fields',
    'archivetable','statEngineTable','autoStatsTable','autoQualityFields','sourceReliabilityFields']) {
    assert(await rows(id), sport + ': no results in ' + id);
  }
  await visit(4);
  const history = (await download(page, 'csv')).toString('utf8');
  assert.match(history, /"match_id"/);
  assert(history.split('\n').slice(1).every(line => line.includes('","' + sport + '","')), 'CSV sport mismatch');
  await visit(7);
  await click('backtest');
  assert.equal(await rows('backtable'), 5, sport + ': expected five K values');
  await visit(15);
  if (oddsDate) {
    await setDate('odResearchDate', oddsDate);
    await click('odResearchLoad');
    await ready('odResearchLoad');
    assert(await rows('odResearchTable'), await el('odResearchStatus').textContent());
  }
  await visit(16);
  await click('bootRun');
  assert(await rows('bootTable'), await el('bootStatus').textContent());
  await visit(17);
  await click('updateCheck');
  await ready('updateCheck');
  assert.equal(await rows('updateTable'), 0, 'local checkout cannot assert a live deployment');
  assert.match(await el('updateStatus').textContent(), /404/);
  await visit(18);
  await click('reportClear');
  await click('reportAdd');
  assert.equal(await rows('reportTable'), 2);
  await visit(19);
  await setDate('liveResearchDate', to);
  await click('liveResearchLoad');
  await ready('liveResearchLoad');
  assert(await rows('liveResearchTable'), await el('liveResearchStatus').textContent());
  await visit(20);
  const workspace = await json('workspaceSave');
  assert.deepEqual(workspace.rows.map(row => row[0]), [sport, sport]);
  await visit(18);
  await click('reportClear');
  await visit(20);
  await upload('workspaceFile', workspace);
  await click('workspaceOpen');
  await ready('workspaceOpen');
  assert.equal(await rows('reportTable'), 2, await el('workspaceStatus').textContent());
  await visit(21);
  if (sport === 'football') {
    await el('importFile').setInputFiles({
      name: 'oversized.json.gz', mimeType: 'application/gzip', buffer: gzipSync(Buffer.alloc(10000001, 32))
    });
    await click('importPreview');
    await ready('importPreview');
    assert.match(await el('importStatus').textContent(), /หลังแตกไฟล์เกิน 10 MB/);
    const doc = JSON.parse(gunzipSync(fs.readFileSync(preview)));
    const match = doc.matches.find(m => m.status === 'completed');
    delete match.aKey;
    delete match.bKey;
    await upload('importFile', { sport, date: to, matches: [
      { ...match, bId: 0 }, { ...match, date: from }, { ...match, sport: 'volleyball' }
    ] });
    await click('importPreview');
    await ready('importPreview');
    assert.equal(await rows('importTable'), 0);
    assert.equal(await rows('importIssueTable'), 3);
    assert.match(await el('importIssueTable').textContent(), /INVALID_MATCH_OR_SIDE_ID/);
  }
  await el('importFile').setInputFiles(preview);
  await click('importPreview');
  await ready('importPreview');
  assert(await rows('importTable'), await el('importStatus').textContent());
  assert(await rows('importHistoryTable'));
  const groups=await el('importGroup').locator('option').count();
  assert(groups>=2);
  if(await el('importNext').isEnabled()){
    await click('importNext');
    assert.match(await el('importCount').textContent(),/^101/);
    await click('importPrev');
  }
  await el('importGroup').selectOption({index:1});
  assert(await rows('importForm'));
  const matchId=await el('importTable').locator('tbody tr td').first().textContent();
  await el('importQuery').fill(matchId);
  const selected=(await download(page,'importValidCsv')).toString('utf8');
  assert(selected.includes(matchId)&&selected.includes('"'+sport+'"'));
  await el('importQuery').fill('no-matches-00000000000000');
  assert(await el('importValidCsv').isDisabled());
  await click('importClear');
  assert(await el('import-inspect').isHidden());
  assert.equal(await rows('importTable'),0);
  assert.equal(await rows('importForm'),0);
  assert.equal(await el('status').getAttribute('data-archive-state'),'READY');
  await visit(23);
  await click('fullReportRefresh');
  assert.equal((await download(page, 'fullReportXlsx')).subarray(0, 4).toString('hex'), '504b0304');
  await visit(25);
  await click('mcRun');
  assert(await rows('mcScores'), await el('mcStatus').textContent());

  // Track insufficient model samples separately from successful calculations.
  entry.scopePeriodRows = await rows('periodTable');
  await visit(26);
  await setDate('periodDate', to);
  await el('periodRange').selectOption(sport === 'tennis' ? '90' : '30');
  await click('periodLoad');
  await ready('periodLoad');
  entry.primaryPeriodRows = await rows('periodTable');
  if (!entry.primaryPeriodRows) {
    // The football feed can publish only full-time scores.
    assert.equal(sport, 'football', await el('periodStatus').textContent());
    assert.match(await el('periodStatus').textContent(), /0 \/ [1-9]/);
    assert(await el('periodCsv').isDisabled());
    assert(await el('periodMcRun').isDisabled());
    const source = JSON.parse(fs.readFileSync(path.join(root, 'football-data-matches.json')));
    const date = source.matches?.filter(m => m.status === 'FINISHED' && m.regulationHalves && m.date < today)
      .map(m => m.date).sort().at(-1);
    if (source.enabled && date) {
      await el('periodFootballSource').selectOption('backup');
      await setDate('periodDate', date);
      await click('periodLoad');
      await ready('periodLoad');
      assert.match(await el('periodTable').textContent(), /Football-Data.org/);
      entry.footballBackup = await el('periodStatus').textContent();
    }
  }
  entry.periodRows = await rows('periodTable');
  if (entry.periodRows) {
    await visit(27);
    const largest = await el('periodDistGroup').evaluate(s => [...s.options]
      .sort((a, b) => Number(b.text.split('N=').pop()) - Number(a.text.split('N=').pop()))[0].value);
    assert.equal(JSON.parse(largest)[0], sport, 'stale period scores');
    await el('periodDistGroup').selectOption(largest);
    assert((await el('periodGroupAdvice').textContent()).length);
    if(await el('periodBestGroup').isEnabled())await click('periodBestGroup');
    assert(await rows('periodDistTable'));
    for (const [id, action] of [[28,'periodMcRun'],[32,'regRun'],[33,'wfRun'],[34,'modelCompareRun']]) {
      await visit(id);
      if (await el(action).isEnabled()) await click(action);
    }
    if (await rows('modelHoldoutTable')) {
      assert(await rows('driftTable'));
      assert(await rows('explainTable'));
      assert(await rows('registryTable'));
      await visit(38);
      await click('registrySaveLocal');
      await click('registryLoadLocal');
      assert((await json('registryBackup')).records.length);
    }
  }
  await visit(39);
  await click('unifiedSave');
  await visit(18);
  await click('reportClear');
  assert.equal(await rows('reportTable'), 0);
  await visit(39);
  await click('unifiedLoad');
  assert.equal(await rows('reportTable'), 2, await el('unifiedStatus').textContent());

  await visit(42);
  const quality = await json('autoQualityExport');
  assert.equal(quality.sport, sport);
  assert.equal(quality.sourceRows, quality.accepted + quality.duplicates + quality.rejected);
  entry.accepted = quality.accepted;
  assert(entry.accepted > 0);
  await visit(43);
  const coverage = await json('autoCoverageExport');
  assert.deepEqual([coverage.sport, coverage.from, coverage.to], [sport, from, to]);
  assert.equal(coverage.daily.reduce((sum, d) => sum + d.accepted, 0), entry.accepted);
  entry.daysWithResults = coverage.observedClosedDays;
  await visit(44);
  assert.equal((await json('crossSourceExport')).inputRows, entry.accepted);
  await visit(45);
  await click('recoveryRetry');
  await ready('autoImportRun');
  const review = await json('recoveryExport');
  assert.equal(review.unchanged, entry.accepted);
  assert.equal(review.added + review.removed + review.changed, 0);
  await click('recoveryDiscard');
  await visit(47);
  await click('retryScheduleReset');
  await visit(48);
  const template = await json('identityTemplate');
  assert.equal(template.sport, sport);
  // A blank template verifies import/storage without assigning identities.
  await upload('identityFile', template);
  await ready('identityLibrarySave');
  await visit(50);
  assert.equal((await json('identitySuggestionExport')).sport, sport);
  await visit(51);
  await click('identityLibrarySave');
  await click('identityLibraryLoad');
  assert.match(await el('identityLibraryStatus').textContent(), /เปิด 0 รายการ/);
  await visit(52);
  await click('fuzzyIdentityRun');
  const fuzzy = await json('fuzzyIdentityExport');
  assert.equal(fuzzy.sport, sport);
  await visit(53);
  assert(await el('identityApprove').isDisabled(), 'approval without a chosen pair');
  if (fuzzy.rows.length) {
    await el('identityApprovalPair').selectOption({ index: 1 });
    assert.equal(await rows('identityApprovalPreview'), 2);
  }

  // Record every route without equating a heading, button, or placeholder
  // with a verified data result.
  const final = await states();
  for (let i = 1; i <= 53; i++) {
    await visit(i);
    const panel = await el('research-module-' + i).evaluate(h => {
      const s = h.closest('section');
      const visible = e => e.getClientRects().length > 0;
      return {
        title: h.textContent,
        rows: [...s.querySelectorAll('tbody tr')].filter(visible).length,
        statuses: [...s.querySelectorAll('[role=status], p[id]')].filter(visible)
          .map(p => p.textContent.trim().slice(0, 250)).filter(Boolean),
        enabled: [...s.querySelectorAll('button:enabled')].filter(visible).map(b => b.id)
      };
    });
    entry.modules.push({ ...panel, state: final[i - 1] });
    assert(panel.rows || panel.statuses.length || panel.enabled.length, sport + ': empty panel ' + i);
  }
  console.log(sport, { from, to, accepted: entry.accepted, periodRows: entry.periodRows,
    daysWithResults: entry.daysWithResults, routes: entry.modules.length,
    withoutVisibleTableRows: entry.modules.flatMap((m, i) => m.rows ? [] : [i + 1]) });
}

async function testMenu(page) {
  await route(page, 'research-sport-dashboard-v33');
  const search = page.locator('#research-menu-search');
  const filter = page.locator('#research-menu-state');
  const items = page.locator('#research-directory-v3 .grid li:visible');
  await page.locator('#research-ready-count').click();
  assert.equal(await filter.inputValue(), 'ready');
  const ready = await page.evaluate(() => window.researchModuleReadiness().filter(m => m.state === 'INPUT_READY').length);
  assert.equal(await items.count(), ready);
  await filter.selectOption('all');
  await search.fill('ฟอร์ม');
  assert(await items.locator('a[href="#research-module-8"]').isVisible(), 'Thai search for form statistics');
  await search.press('Escape');
  assert.equal(await search.inputValue(), '');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('[data-research-sport=basketball]').click();
  await page.waitForFunction(() => !document.getElementById('load').disabled, null, { timeout: 120000 });
  assert.equal(new URL(page.url()).searchParams.get('sport'), 'basketball');
  assert.match(await page.locator('#autoStatsStatus').textContent(), /basketball/);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'mobile page overflow');
  await page.locator('#research-open-menu-v37').click();
  await search.fill('พบกัน');
  await items.locator('a[href="#research-module-3"]').click();
  await page.locator('#research-module-3').waitFor({ state: 'visible' });
  assert(!await page.locator('body.rb-sidebar-open').count(), 'mobile menu obscures selected panel');
  report.menu = { ready, thaiSearch: true, mobileSportSwitch: true };
}

// Compare resolved local URLs, so relative and absolute hrefs have the same
// meaning while the exact center, sport code, date and fragment remain tested.
async function checkDailyRoutes(page,sport,day) {
  const code=centerCodes[sport];
  const center=code && 'sports-center.html?sport='+code+'&day='+day;
  const daily=sport==='tennis'?'index.html?section=daily&day='+day:'sports.html?sport='+sport+'&date='+day;
  for(const [selector,route] of [
    ['#all-games',center||daily],
    ['#sport-center',center?center+'#overview':'sport-center.html?sport='+sport+'&date='+day]
  ]){
    const href=await page.locator(selector).evaluate(a=>a.href);
    assert.equal(href,origin+'/'+route,sport+' '+selector+' route');
  }
}

async function testExtendedSports(page) {
  report.extendedSports = [];
  for (const sport of extendedSports) {
    // The daily centers for these sports are assembled at release time.
    // Check their routes separately from the research archives in this checkout.
    const file=path.join(root,'research-data','deep-'+sport+'.json.gz');
    const archive=JSON.parse(gunzipSync(fs.readFileSync(file)));
    const day=archive.rows.map(r=>r.date).filter(d=>d<today).sort().at(-1);
    assert(day, sport+': no historical samples');
    await page.goto(origin+'/sports-home.html?sport='+sport+'&date='+day);
    assert.equal(await page.locator('#sport-picker [aria-current=true]').getAttribute('data-game'),sport);
    await checkDailyRoutes(page,sport,day);
    const open=page.locator('header #open-research');
    assert.equal(await open.getAttribute('href'),'sports-research.html?sport='+sport);
    await open.click();
    await page.waitForURL(origin+'/sports-research.html?sport='+sport);
    await page.waitForFunction(()=>!document.getElementById('load').disabled,null,{timeout:120000});
    assert.equal(await page.locator('#sport').inputValue(),sport);
    assert.equal(await page.locator('#research-deep-link').getAttribute('href'),'research-deep.html?sport='+sport);
    assert.equal(await page.locator('#together-link').getAttribute('href'),'sports-home.html?sport='+sport);
    assert.equal(await page.locator('#status').getAttribute('data-archive-state'),'READY',sport);
    assert.equal(await page.locator('#autoCoverageTable tbody tr').count(),30);
    assert.equal(await page.evaluate(()=>window.researchModuleReadiness().length),53);
    await page.locator('#research-compare').click();
    assert(await page.locator('#headtable tbody tr').count(),sport+': missing H2H');
    for(let i=1;i<=53;i++)await route(page,i);
    report.extendedSports.push({sport,day,routes:53,periodRows:await page.locator('#periodTable tbody tr').count()});
    assert.deepEqual(report.errors,[]);
  }
}

async function testSeparatePages(page) {
  // The schedule can use ordinary sports archives. A Research page, its
  // assets and supplementary catalog should load only after a deliberate click.
  const researchRequests = [];
  const monitor = req => {
    const path = decodeURIComponent(new URL(req.url()).pathname);
    if (/\/(?:sports-research\.html|research-[^/]+)/.test(path)) researchRequests.push(path);
  };
  page.on('request', monitor);
  await page.setViewportSize({ width: 1366, height: 960 });
  const { to } = sample('football');
  await page.goto(origin + '/sports-home.html?sport=football&date=' + to);
  const open = page.locator('header #open-research');
  const selected = page.locator('#sport-picker [aria-current=true]');
  await page.locator('#games-list li').first().waitFor();
  assert.equal(await page.locator('#research-frame,#source-hub,#research-directory-v3,input[type=password]').count(),0);
  for (const target of [open,page.locator('#games-list')]) {
    const box=await target.boundingBox();
    assert(box && box.y>=0 && box.y<800, 'not visible at first paint');
  }
  for (const sport of sports) {
    const day = sample(sport).to;
    await page.locator('#sport-picker [data-game='+sport+']').click();
    await page.locator('#games-day').fill(day);
    await page.locator('#games-list li').first().waitFor();
    assert.equal(await page.locator('#home-date').inputValue(),day);
    assert.equal(await selected.getAttribute('data-game'),sport);
    const url = new URL(page.url());
    assert.equal(url.searchParams.get('sport'),sport);
    assert.equal(url.searchParams.get('date'),day);
    assert.equal(await open.getAttribute('href'),'sports-research.html?sport='+sport);
    await checkDailyRoutes(page,sport,day);
  }
  await page.setViewportSize({ width: 360, height: 900 });
  assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  // A failed or empty refresh of the same badminton day must keep the last board.
  const day=await page.locator('#games-day').inputValue();
  const rows=await page.locator('#games-list li').count();
  assert(rows>0 && await page.locator('#home-badminton').isVisible());
  const path='**/sports-daily/badminton/'+day+'.json.gz*';
  for(const status of [503,200]){
    await page.route(path,route=>route.fulfill({status,json:{date:day,sport:'badminton',matches:[]}}));
    await page.locator('#games-reload').click();
    await page.waitForFunction(()=>!document.getElementById('games-state').textContent.includes('กำลังโหลด'));
    assert.match(await page.locator('#games-state').innerText(),/คงตาราง/);
    assert.equal(await page.locator('#games-list li').count(),rows);
    await page.unroute(path);
  }
  await page.goto(origin+'/sports.html?sport=badminton&date='+day);
  await page.waitForFunction(n=>document.querySelectorAll('#sports-results table tbody tr').length===n,rows);
  await page.route(path,route=>route.fulfill({json:{date:day,sport:'badminton',matches:[]}}));
  await page.locator('#sports-refresh').click();
  await page.waitForFunction(()=>document.getElementById('sports-status').textContent.includes('คงตาราง'));
  assert.equal(await page.locator('#sports-results table tbody tr').count(),rows);
  assert.equal(await page.locator('#sports-enrichment [data-badminton-sources]').count(),1);
  await page.unroute(path);
  await page.goto(origin+'/sports-home.html?sport=badminton&date='+day);
  await page.locator('#games-list li').first().waitFor();
  // A missing fixture day must not retain the previous sport's matches.
  await page.locator('#games-day').fill('2001-01-01');
  await page.waitForFunction(()=>document.getElementById('games-state').textContent.includes('ยังไม่มีไฟล์'));
  assert.equal(await page.locator('#games-list li').count(),0);
  assert(await page.locator('#home-badminton').isHidden());
  assert.equal(await open.getAttribute('href'),'sports-research.html?sport=badminton');
  assert.deepEqual(researchRequests, [], 'daily page fetched Research without a click');
  page.off('request', monitor);

  // A missing day on the daily page must not narrow the Research window.
  await open.click();
  await page.waitForURL(origin+'/sports-research.html?sport=badminton');
  await page.locator('#db59Metrics').waitFor({state:'visible'});
  await page.waitForFunction(()=>!document.getElementById('load').disabled,null,{timeout:120000});
  assert.equal(await page.locator('#games-day,#sport-picker,input[type=password]').count(),0);
  assert.equal(await page.locator('#sport').inputValue(),'badminton');
  const from = await page.locator('#from').inputValue();
  const toDay = await page.locator('#to').inputValue();
  assert.equal(toDay,today);
  assert(Date.parse(from) < Date.parse(toDay),'expected an independent research range');
  assert.equal(await page.locator('#research-directory-v3 li').count(),53);
  await page.locator('#research-open-menu-v37').click();
  await page.locator('#research-menu-search').fill('H2H');
  await page.locator('#research-directory-v3 a[href="#research-module-3"]').first().click();
  await page.locator('#research-module-3').waitFor({state:'visible'});
  assert(!await page.locator('body.rb-sidebar-open').count(), 'mobile menu obscures selected panel');
  assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));

  // Change sport in Research and return via the header, without transferring
  // either a module hash or the research date range to the daily page.
  await page.locator('[data-research-sport=volleyball]').click();
  await page.waitForFunction(()=>!document.getElementById('load').disabled,null,{timeout:120000});
  assert.equal(await page.locator('#together-link').getAttribute('href'),'sports-home.html?sport=volleyball');
  page.on('request', monitor);
  await page.locator('#together-link').click();
  await page.waitForURL(origin+'/sports-home.html?sport=volleyball');
  assert.equal(await selected.getAttribute('data-game'),'volleyball');
  assert.equal(await page.locator('#games-day').inputValue(),today);
  assert.equal(await open.getAttribute('href'),'sports-research.html?sport=volleyball');
  const volleyballDay = sample('volleyball').to;
  await page.locator('#home-date').fill(volleyballDay);
  await page.locator('#games-list li').first().waitFor();
  assert.equal(await page.locator('#games-day').inputValue(),volleyballDay);
  page.off('request',monitor);
  assert.deepEqual(researchRequests, [], 'return to daily page fetched Research assets');
  report.separatePages={sports:sports.length,automaticResearchRequests:researchRequests.length,
    roundTrip:'badminton → Research → volleyball → Daily',mobileMenu:true,missingDay:true};
}

async function run() {
  fs.mkdirSync(evidence, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_PATH });
  try {
    const page = await browser.newPage({ timezoneId: 'Asia/Bangkok', viewport: { width: 1440, height: 900 } });
    const transport = { reject: '', rejected: 0 };
    page.on('pageerror', e => report.errors.push(e.stack || e.message));
    page.on('dialog', d => d.accept());
    await page.route('**/*', async r => {
      const url = new URL(r.request().url());
      if (url.origin !== origin || r.request().method() !== 'GET') return r.abort();
      const rel = decodeURIComponent(url.pathname).replace(/^\/api\/data\//, '/');
      if (rel === transport.reject) {
        transport.rejected++;
        return r.fulfill({ status: 503 });
      }
      const file = path.resolve(root, '.' + rel);
      if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile())
        return r.fulfill({ status: 404 });
      return r.fulfill({ path: file });
    });
    await page.goto(origin + '/sports-research.html?sport=football#research-module-1');
    await page.waitForFunction(() => !document.getElementById('load').disabled, null, { timeout: 120000 });
    await route(page, 'research-verification-v410');
    await page.locator('#it520Run').click();
    await page.waitForFunction(() => !document.getElementById('it520Run').disabled);
    report.localChecks = await page.locator('#it520Status').textContent();
    assert.match(report.localChecks, /LOCAL CHECKS PASS/);
    for (const sport of sports) {
      await testSport(page, sport, transport);
      assert.deepEqual(report.errors, []);
    }
    await testMenu(page);
    await testExtendedSports(page);
    await testSeparatePages(page);
    await page.goto(origin+'/research-source-center.html');
    await page.locator('#check').click();
    await page.waitForFunction(()=>!document.getElementById('check').disabled,null,{timeout:120000});
    assert.equal(await page.locator('#results tr').count(),5);
    assert.equal(await page.locator('#results td[data-failed]').count(),0,await page.locator('#results').textContent());
    assert.match(await page.locator('#release').textContent(),/404/);
    report.sourceAudit=await page.locator('#progress').textContent();
    await page.setViewportSize({width:1440,height:900});
    report.deep=await require('./test-research-deep.cjs')(page,origin,[...sports,...extendedSports]);
    report.player=await require('./test-research-player.cjs')(page,origin);
    assert.deepEqual(report.errors, []);
  } catch (e) {
    report.failure = e.stack;
    throw e;
  } finally {
    fs.writeFileSync(path.join(evidence, 'sport-research-browser.json'), JSON.stringify(report, null, 2));
    await browser.close();
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
