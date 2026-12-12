import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
import gzip,json

dist=Path(__file__).resolve().parents[1] / 'dist'
base='https://volleyball.local'
bundle='sports-detail/volleyball/set-analysis.json.gz'
with gzip.open(dist/bundle,'rt') as stream:
    data=json.load(stream)
archive_date=datetime.fromisoformat(data['meta']['publishedCutoff']).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()

def route(request):
    path=urlsplit(request.request.url).path
    filename=dist/path.replace('/api/data/','/').lstrip('/')
    if not filename.is_file():
        request.fulfill(status=404);return
    media={'html':'text/html; charset=utf-8','js':'application/javascript; charset=utf-8',
           'json':'application/json','gz':'application/gzip'}.get(filename.suffix.lstrip('.'),'application/octet-stream')
    request.fulfill(path=filename,content_type=media)

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('RALLYBOOK_BROWSER_BIN'),args=['--no-sandbox'])
    page=browser.new_page(accept_downloads=True,locale='en-US',viewport={'width':1400,'height':900})
    page.route(base+'/**',route)
    errors=[];requests=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.on('request',lambda request:requests.append(urlsplit(request.url).path))
    page.goto(base+'/sports.html?sport=volleyball&date='+archive_date)
    expect(page.locator('#sports-volleyball-analysis-link')).to_be_visible()
    expect(page.locator('#sports-results th',has_text='เซต 5')).to_be_visible(timeout=15000)
    assert not any(p.endswith(bundle) for p in requests), 'Daily loaded analysis eagerly'
    started=time.perf_counter()
    page.locator('#sports-volleyball-analysis-link').click()
    expect(page.locator('.vb-analysis h2')).to_have_text('ภาพรวม')
    expect(page.locator('.vb-summary').first).to_contain_text(f"{data['meta']['eligible']:,}")
    print(f"Analysis ready in {time.perf_counter()-started:.2f}s with a {((dist/bundle).stat().st_size+1023)//1024} KiB gzip")
    assert sum(p.endswith(bundle) for p in requests)==1
    page.locator('.vb-analysis aside a',has_text='ผลย้อนหลัง').click()
    expect(page.locator('[data-result] tbody tr')).to_have_count(30)
    next_control=page.locator('[data-next]')
    next_control.click()
    expect(page.locator('[data-page]')).to_contain_text('2 /')
    with page.expect_download() as ready:
        page.locator('[data-export]').click()
    rows=Path(ready.value.path()).read_text(encoding='utf-8-sig').splitlines()
    assert len(rows)==data['meta']['eligible']+1 and rows[0].startswith('"Date Bangkok","Time Bangkok","Country","League"')
    page.locator('.vb-analysis aside a',has_text='ฟอร์มทีมและรายเซต').click()
    team=max({t[0] for m in data['matches'] for t in m['teams']},key=lambda k:sum(k in [t[0] for t in m['teams']] for m in data['matches']))
    page.select_option('select[name="team"]',team)
    page.select_option('select[name="window"]','5')
    expect(page.locator('[data-result] tbody tr')).to_have_count(5)
    page.locator('.vb-analysis aside a',has_text='สถิติพบกัน').click()
    page.select_option('select[name="team"]',team)
    page.locator('select[name="opponent"]').select_option(index=1)
    expect(page.locator('[data-result] tbody tr').first).to_be_visible()
    page.locator('input[name="asOf"]').fill(min(m['date'] for m in data['matches'])+'T00:00')
    page.locator('input[name="asOf"]').dispatch_event('change')
    expect(page.locator('[data-result]')).to_contain_text('ไม่มีข้อมูลตามตัวกรอง')
    page.locator('.vb-analysis aside a',has_text='English').click()
    expect(page.locator('.vb-analysis h2')).to_have_text('Head-to-head')
    page.set_viewport_size({'width':390,'height':850})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('.vb-analysis aside a',has_text='League standings').click()
    expect(page.locator('[data-standings] tbody tr').first).to_be_visible()
    assert not errors,errors
    print('PASS: native navigation, Daily lazy loading, current standings, archive pagination/CSV, five-match team form, H2H cutoff, language and mobile layout')
    browser.close()
