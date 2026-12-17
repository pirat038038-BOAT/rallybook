"""Browser QA with the retained 15–16 December 2026 Daily and odds assets.

From the repository root, run:
    node scripts/build-tennis-tournament-master.mjs
    python scripts/check-tennis-tournament-browser.py
Requires Python Playwright and Chromium. Set RALLYBOOK_CHROMIUM if needed.
"""
import csv
import gzip
import io
import os
import re
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

DIST = Path(__file__).resolve().parents[1] / 'dist'


class ArchiveHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def do_GET(self):
        self.path = self.path.removeprefix('/api/data')
        file = Path(self.translate_path(self.path))
        if file.suffix == '.json' and not file.exists() and file.with_suffix('.json.gz').is_file():
            body = gzip.decompress(file.with_suffix('.json.gz').read_bytes())
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *_args):
        pass


def csv_data(page, selector):
    with page.expect_download() as pending:
        page.locator(selector).click()
    payload = Path(pending.value.path()).read_text(encoding='utf-8-sig')
    return list(csv.DictReader(io.StringIO(payload)))


def workbook(page, selector, chart=False):
    with page.expect_download() as pending:
        page.locator(selector).click()
    with zipfile.ZipFile(pending.value.path()) as archive:
        assert archive.testzip() is None
        assert 'xl/worksheets/sheet1.xml' in archive.namelist()
        assert not re.search(rb'<f(?:[ >])', archive.read('xl/worksheets/sheet1.xml'))
        if chart:
            assert 'xl/worksheets/sheet2.xml' in archive.namelist()
            assert 'xl/charts/chart2.xml' in archive.namelist()


def player_history(page, tournament, player):
    page.locator('#perf-query').fill(tournament)
    selector = page.locator('#perf-family')
    expect(selector).not_to_have_value('')
    page.locator('#perf-from').fill('2026-12-15')
    page.locator('#perf-to').fill('2026-12-16')
    page.locator('#perf-load').click()
    expect(page.locator('#perf-player')).to_be_enabled(timeout=40_000)
    page.locator('#perf-player-query').fill(player)
    page.locator('#perf-player').select_option(index=1)
    page.locator('#perf-kind').select_option('matches')


def verify(page, url, width):
    errors = []
    page.on('pageerror', lambda error: errors.append(error.stack or str(error)))
    page.clock.set_fixed_time('2026-12-16T03:00:00Z')  # Keep the sampled Daily date stable.
    response = page.goto(url + '/tennis-league-center.html#performance')
    assert response.status == 200
    page.locator('#from').fill('2026-12-13')
    page.locator('#to').fill('2026-12-16')
    page.locator('#load').click()
    expect(page.locator('#status')).to_contain_text('Daily สำเร็จ 4/4')

    player_history(page, 'Limoges WS', 'Polina Iatcenko')
    single = page.locator('#view tr').filter(has_text='te-3402378')
    expect(single).to_contain_text('6-2 7-5')
    exported = next(row for row in csv_data(page, '#perf-export') if row['Match ID'] == 'te-3402378')
    assert (exported['Player side'], exported['Own odds'], exported['Opponent odds'], exported['Winner side']) == ('B', '1.58', '2.29', 'A')
    workbook(page, '#perf-xlsx', chart=True)

    single.get_by_role('button', name='กราฟราคา te-3402378').click()
    expect(page.locator('#perf-odds')).to_be_visible()
    expect(page.locator('#perf-odds-csv')).to_be_enabled(timeout=40_000)
    quotes = csv_data(page, '#perf-odds-csv')
    assert quotes and {row['Match ID'] for row in quotes} == {'te-3402378'}
    assert {row['Side'] for row in quotes} == {'A', 'B'}
    workbook(page, '#perf-odds-xlsx')
    page.locator('#perf-odds form button').click()
    expect(page.locator('#perf-odds')).to_be_hidden()

    page.locator('#perf-kind').select_option('ranking')
    expect(page.get_by_role('img', name='กราฟความต่างอันดับ อันดับตนเอง และราคา')).to_be_visible()
    page.locator('[data-ranking-series="odds"]').uncheck()
    page.locator('#perf-limit').select_option('5')
    page.locator('#perf-peer').select_option(index=1)
    page.locator('#perf-kind').select_option('comparison')
    expect(page.locator('#view table')).to_be_visible()
    assert {row['ฝั่ง'] for row in csv_data(page, '#perf-export')} == {'A', 'B'}
    page.locator('#perf-from').fill('2027-01-01')
    expect(page.locator('#perf-export')).to_be_disabled()

    page.locator('#perf-query').fill('Nonthaburi 4 challenger')
    selector = page.locator('#perf-family')
    choices = selector.locator('option').all_text_contents()
    selector.select_option(index=next(i for i, value in enumerate(choices) if 'MD' in value))
    page.locator('#perf-from').fill('2026-12-15')
    page.locator('#perf-to').fill('2026-12-16')
    page.locator('#perf-load').click()
    expect(page.locator('#perf-player')).to_be_enabled(timeout=40_000)
    page.locator('#perf-player').select_option(index=1)
    page.locator('#perf-kind').select_option('matches')
    for position in range(1, len(page.locator('#perf-player option').all())):
        page.locator('#perf-player').select_option(index=position)
        if page.get_by_role('button', name='กราฟราคา te-3401782').count():
            break
    doubles = page.locator('#view tr').filter(has_text='te-3401782')
    expect(doubles).to_be_visible()
    assert doubles.locator('a[href^="player.html"]').count() == 2
    assert page.locator('.perf-summary a[href^="player.html"]').count() == 2
    doubles.get_by_role('button', name='กราฟราคา te-3401782').click()
    expect(page.locator('#perf-odds-csv')).to_be_enabled(timeout=40_000)
    assert {row['Match ID'] for row in csv_data(page, '#perf-odds-csv')} == {'te-3401782'}
    page.locator('#perf-odds form button').click()

    page.locator('#perf-source').select_option('archive')
    page.locator('#perf-archive').click()
    expect(page.locator('#perf-status')).to_contain_text('729/729', timeout=40_000)
    page.locator('#perf-query').fill('Australian Open')
    choices = selector.locator('option').all_text_contents()
    selector.select_option(index=next(i for i, value in enumerate(choices) if 'Australian Open · MS' in value))
    page.locator('#perf-from').fill('2025-01-01')
    page.locator('#perf-to').fill('2026-02-10')
    expect(page.locator('#perf-status')).to_contain_text('2 ช่วงโหลด')
    page.locator('#perf-load').click()
    expect(page.locator('#perf-player')).to_be_enabled(timeout=60_000)
    seasons = csv_data(page, '#perf-export')
    assert seasons and {row['batches'] for row in seasons} == {'2'}
    assert all(row['conflictingIDs'].isdigit() for row in seasons)

    page.locator('[data-tab="records"]').click()
    for kind in ['titles', 'surface', 'rank', 'odds', 'health']:
        page.locator('#records-kind').select_option(kind)
        assert csv_data(page, '#records-export')
    workbook(page, '#records-xlsx')
    page.locator('[data-tab="quality"]').click()
    expect(page.get_by_role('heading', name='ความครบถ้วนตามคอลัมน์')).to_be_visible()
    assert not errors, errors
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    page.locator('[data-future-days="14"]').click()
    expect(page.locator('#to')).to_have_value('2026-12-29')
    page.locator('[data-future-days="30"]').click()
    expect(page.locator('#to')).to_have_value('2027-01-14')
    page.reload()
    expect(page.locator('#to')).to_have_value('2027-01-14')
    expect(page.locator('#match-xlsx')).to_be_enabled(timeout=30_000)
    assert not errors, errors
    print(f'PASS Chromium {width}px: history, profiles, stages, comparison, CSV, Excel and coverage', flush=True)


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), ArchiveHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('RALLYBOOK_CHROMIUM', '/usr/bin/chromium'),
                args=['--no-sandbox'])
            for width in (1440, 390):
                page = browser.new_page(viewport={'width': width, 'height': 980}, accept_downloads=True)
                verify(page, f'http://127.0.0.1:{server.server_port}', width)
                page.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
