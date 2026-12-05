const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const origin = 'https://rallybook-wta-th.primebead25.chatgpt.site';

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
    assert.match(row.count, /^[0-9,]+$/, sport);
    total += Number(row.count.replaceAll(',', ''));
    console.log(day, sport, row.count);
  }
  assert.ok(total > 0, 'Expected actual indexed fixtures');
  await page.locator('a[href$="in-play.html"]:visible').first().click();
  await page.locator('#inplay-table').waitFor({ state: 'attached' });
  assert.equal(new URL(page.url()).origin, origin);
  await page.locator('a[href$="daily-overview.html"]:visible').first().click();
  await page.locator('#overview-date').waitFor();
}

(async () => {
  const browser = await chromium.launch();
  try { await verify(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
