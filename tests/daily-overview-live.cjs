const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = 'https://rallybook-sports.pirat038038.workers.dev';

async function verify(browser) {
  const page = await browser.newPage({ timezoneId: 'Asia/Bangkok' });
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.locator('a[href$="daily-overview.html"]:visible').first().click();
  await page.waitForURL(url => url.origin === origin && /^\/daily-overview(?:\.html)?$/.test(url.pathname));
  await page.waitForFunction(() => document.querySelector('#overview-status')?.textContent.includes('โหลดดัชนีสำเร็จทั้ง 3 ชุด'));
  await page.locator('#overview-core').click();
  const day = await page.locator('#overview-date').inputValue();
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Bangkok' }).format(new Date());
  assert.equal(day, today);
  const expected = new Set(['tennis', 'football', 'basketball', 'volleyball', 'badminton']);
  const rows = await page.locator('#overview-rows tr').evaluateAll(nodes => nodes.map(row => ({
    count: row.querySelector('td.num').textContent,
    href: row.querySelector('.open-sport').href,
  })));
  assert.equal(rows.length, expected.size);
  let total = 0;
  for (const row of rows) {
    const url = new URL(row.href);
    assert.equal(url.origin, origin);
    const sport = url.searchParams.get('sport') || 'tennis';
    assert.ok(expected.delete(sport), sport);
    assert.equal(url.searchParams.get(sport === 'tennis' ? 'day' : 'date'), day);
    assert.ok(row.count === '—' || /^[0-9,]+$/.test(row.count), sport);
    if (row.count !== '—') total += Number(row.count.replaceAll(',', ''));
    console.log(day, sport, row.count);
  }
  assert.ok(total > 0, 'Expected actual indexed fixtures');
  const live = page.locator('#overview-rows tr').filter({hasText:'LiveTennisAPI'});
  if (await live.count()) {
    await page.locator('#overview-none').click();
    await page.locator('#overview-sports input[value="tennis"]').check();
    const expected = Number((await live.locator('td.num').first().innerText()).replaceAll(',', ''));
    await page.locator('#directory-load').click();
    await page.locator('#match-rows a.open-sport').first().waitFor();
    const summary = await page.locator('#match-message').innerText();
    assert.ok(summary.includes('/ '+expected+' '), summary);
    console.log('LIVE_DIRECTORY',day,summary);
  }
  await page.locator('a[href$="in-play.html"]:visible').first().click();
  await page.locator('#inplay-table').waitFor({ state: 'attached' });
  assert.equal(new URL(page.url()).origin, origin);
  await page.locator('a[href$="daily-overview.html"]:visible').first().click();
  await page.locator('#overview-date').waitFor();
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try { await verify(browser); await auditBoards(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });

// Count only rows in the selected board. Nested history and quality tables
// also contain scores, links and prices, but are not additional fixtures.
function measure(sport) {
  const tennis = sport === 'tennis';
  const badminton = sport === 'badminton';
  const host = document.querySelector(tennis ? '#daily-results' : '#sports-results');
  const rows = [...host.querySelectorAll('td[data-export-date]')].map(cell => cell.parentElement);
  const count = test => rows.filter(test).length;
  const metric = { rows: rows.length };
  for (const field of ['date','time','competition','country','level','round','gender','discipline','season','venue']) {
    const attr = 'data-export-' + field;
    metric[field] = count(r => [...r.cells].some(c => c.getAttribute(attr)));
  }
  metric.source = count(r => tennis ? r.dataset.tennisSource || r.cells[13]?.querySelector('a') : r.cells[r.cells.length-1].querySelector('a[href^="https://"]'));
  if (!tennis) {
    for (const [column, label] of [['drawPrice','ราคา X'],['doubleChance','Double Chance'],['handicap','Asian Handicap'],['totals','Over/Under (ประตู)']]) {
      metric[column] = count(r => {
        const index = [...r.closest('table').tHead.rows[0].cells].findIndex(c => c.textContent === label);
        if (index < 0) return false;
        return column === 'drawPrice' ? r.cells[index].querySelector('b') :
          /[0-9]/.test(r.cells[index].firstChild?.textContent || '');
      });
    }
  }
  if (tennis) {
    metric.court = count(r => /ฮาร์ดคอร์ต|ดิน|หญ้า|พรม/.test(r.cells[3].querySelector('.daily-court-value')?.textContent || ''));
    metric.prize = count(r => /[0-9]/.test(r.cells[3].querySelector('.daily-prize-value')?.textContent || ''));
  }
  const status = r => tennis ? r.dataset.fixtureStatus : r.cells[5].querySelector('.sports-state')?.classList[1];
  for (const state of new Set(rows.map(status))) metric[state || 'unknown'] = count(r => status(r) === state);
  metric.score = count(r => /\d/.test(r.cells[tennis ? 11 : 6].firstChild?.textContent || ''));
  for (const [i, side] of ['A','B'].entries()) {
    const name = r => r.cells[tennis ? 4 + i * 2 : 3 + i];
    metric['name'+side] = count(r => name(r).textContent.trim());
    metric['profile'+side] = count(r => name(r).querySelector('a[data-daily-profile], a[data-team-history]'));
    metric['links'+side] = rows.reduce((sum,r) => sum+name(r).querySelectorAll('a[data-daily-profile], a[data-team-history]').length,0);
    metric['price'+side] = count(r => {
      const index = tennis ? 8+i : [...r.closest('table').tHead.rows[0].cells].findIndex(c => c.textContent === 'ราคา '+side);
      return r.cells[index]?.querySelector(tennis ? 'strong' : '.sports-price');
    });
    metric['rank'+side] = count(r => tennis ? r.cells[5+2*i].querySelector('.daily-rank-number') :
      /^#\d/.test(r.cells[7+(badminton?2:5)*i]?.textContent || ''));
    if (tennis) {
      metric['careerHigh'+side] = count(r => r.cells[5+2*i].querySelector('.daily-career-high-number'));
    } else if (badminton) {
      metric['points'+side] = count(r => r.cells[8+2*i].querySelector('b'));
    } else {
      for (const [j,key] of ['previous','wins','drawsOrWinPct','losses'].entries()) {
        metric[key+side] = count(r => /^#?\d/.test(r.cells[8+5*i+j]?.textContent || ''));
      }
    }
  }
  return metric;
}

async function auditBoards(browser) {
  const context = await browser.newContext({timezoneId:'Asia/Bangkok'});
  const page = await context.newPage();
  const release = await (await page.request.get(origin+'/api/updates/status')).json();
  assert.equal(release.status,'served');
  assert.equal(release.site,origin);
  console.log('RELEASE', release.commit, JSON.stringify(release.sportFreshness));
  const today = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
  for (const day of [today, new Date(Date.parse(today)+86400000).toISOString().slice(0,10)]) {
    for (const sport of ['tennis','football','basketball','volleyball','badminton']) {
      const tennis = sport === 'tennis';
      const path = tennis ? '/index.html?section=daily&day='+day : '/sports.html?sport='+sport+'&date='+day;
      await page.goto(origin+path,{waitUntil:'domcontentloaded'});
      await page.waitForFunction(t => t ? document.querySelector('#daily-results')?.dataset.dailyLoadComplete === 'true' :
        document.querySelector('#sports-count')?.textContent.includes('แมตช์ในชุดข้อมูล'),tennis,{timeout:90000});
      const metrics = await page.evaluate(measure,sport);
      if (tennis) await require("./daily-overview-live.tennis.cjs")(page,day);
      if (!tennis && await page.evaluate(() => !!window.RallybookSports?.historyIdentity)) {
        assert.equal(metrics.profileA, metrics.profileB);
        if (metrics.rows && !metrics.profileA) console.log('NO_VERIFIED_HISTORY', day, sport);
      }
      if (!metrics.rows) {
        console.log('EMPTY_BOARD',day,sport,(await page.locator(tennis?'#daily-results':'#sports-status').innerText()).slice(0,240));
        assert.equal(await page.locator('#daily-retry').count(),0);
      }
      console.log('BOARD',day,sport,JSON.stringify(metrics));
      if (!metrics.rows) continue;
      for (const [i, side] of ['a','b'].entries()) {
        const selector = tennis ? '#daily-results td:nth-child('+(5+i*2)+') a[data-daily-profile]' :
          '#sports-results td:nth-child('+(4+i)+') a[data-team-history]';
        let link = page.locator(selector).first();
        const bound = await link.count();
        if (!bound && !tennis && !await page.evaluate(() => !!window.RallybookSports?.historyIdentity)) link = page.locator('#sports-results td:nth-child('+(4+i)+') a[href^="sports-match.html"]').first();
        if (!await link.count()) continue;
        const label = await link.innerText();
        const [detail] = await Promise.all([context.waitForEvent('page'),link.click({modifiers:['Control']})]);
        try {
          const heading = detail.locator(tennis ? '#player-profile h1' : '#match-history-label');
          await heading.waitFor({timeout:60000});
          const result = await heading.innerText();
          console.log('CLICK',day,sport,side,label,detail.url(),result);
          const target = new URL(detail.url());
          assert.equal(target.origin,origin);
          if (tennis) {
            assert.equal(target.pathname,'/player.html');
            assert.ok(target.searchParams.get('source') && result.trim());
          }
          else if (bound) {
            assert.equal(target.searchParams.get('side'),side);
            assert.equal(target.hash,'#history-section');
            assert.equal(await detail.locator('#match-history-modes [data-mode="'+side+'"]').getAttribute('aria-pressed'),'true');
            assert.ok(result.startsWith('ประวัติ · '+label+' · '));
          }
        } finally { await detail.close(); }
      }
    }
  }
  // This archived board includes primary doubles and both supplements.
  // Exercise individual partner links even when today's fixtures are all singles.
  if (process.env.GITHUB_EVENT_NAME === 'pull_request') {
    const archive = '2026-12-17';
    await page.goto(origin+'/index.html?section=daily&day='+archive,{waitUntil:'domcontentloaded'});
    await page.waitForSelector('#daily-results[data-daily-load-complete=true]',{timeout:90000});
    await require('./daily-overview-live.tennis.cjs')(page,archive);
  }
  await context.close();
}
