"""Website-only schedules from the two zero-credit endpoints in The Odds API v4.
https://the-odds-api.com/liveapi/guides/v4/#get-events
https://the-odds-api.com/terms-and-conditions.html
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from html import escape
from http.client import HTTPSConnection
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import runpy
import time
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = runpy.run_path(str(ROOT / 'scripts/oddspapi-preview.py'))
BKK, API = PREVIEW['BKK'], PREVIEW['API']
SPORTS = {
    'handball':'HB', 'cricket':'CR', 'boxing':'BOX', 'mma':'MMA', 'tennis':'TN',
    'rugbyunion':'RG', 'rugbyleague':'RG', 'americanfootball':'AF', 'baseball':'BS',
    'icehockey':'IH', 'basketball':'BB', 'soccer':'FB',
}
LIMIT = 20  # Per sport per Bangkok day, outside the primary tables and exports.
MAX_LEAGUES = 120
TEMPLATE = re.compile(r'<template id="rb-the-odds-events" data-checked="([^"]*)" data-slot="(-?\d+)">.*?</template>', re.S)
EMPTY = '<template id="rb-the-odds-events" data-checked="" data-slot="-1"></template>'


def allowed(env, now):
    policy = runpy.run_path(str(ROOT / 'scripts/api-lifecycle.py'))
    policy['ACCOUNTS'].setdefault('the_odds_api', ('The Odds API', tuple(SPORTS), 'THE_ODDS_API_KEY', 'free'))
    cfg, bad = policy['policy'](env.get('RALLYBOOK_API_LIFECYCLE_JSON', ''))
    state = policy['evaluate']('the_odds_api', cfg.get('the_odds_api', {}), now, bad)
    return state['plan'] == 'free' and state['automaticRequestsAllowed']


def get(key, league, bounds):
    # Fixed host, TLS, no redirects. Never log a URL, body or provider exception.
    path = '/v4/sports/'
    params = {'apiKey': key}
    if league is not None:
        if not re.fullmatch(r'[a-z0-9_]{3,96}', league):
            raise ValueError('invalid league')
        path += league + '/events'
        params.update(bounds)
    conn = HTTPSConnection('api.the-odds-api.com', timeout=8)
    try:
        conn.request('GET', path + '?' + urlencode(params), headers={'Accept':'application/json'})
        res = conn.getresponse()
        last = res.getheader('x-requests-last')
        cost = int(last) if last and re.fullmatch(r'\d{1,8}', last) else None
        if res.status != 200 or cost:
            return res.status, cost, None
        body = res.read(4_000_001)
        if len(body) > 4_000_000:
            raise ValueError('oversized response')
        return res.status, cost, json.loads(body)
    finally:
        conn.close()


def leagues(rows):
    # Cover each in-season sport before taking another league from any one.
    groups = {code: set() for code in SPORTS.values()}
    if not rows or not all(isinstance(r, dict) and isinstance(r.get('key'), str) for r in rows):
        raise ValueError('invalid catalog')
    for row in rows:
        name = row['key']
        code = SPORTS.get(name.partition('_')[0])
        if (code and row.get('active') is True and row.get('has_outrights') is False
                and re.fullmatch(r'[a-z0-9_]{3,96}', name) and not name.endswith('_winner')
                and not PREVIEW['SIMULATED'].search(str(row.get('title', '')))):
            groups[code].add(name)
    return [(name, SPORTS[name.partition('_')[0]]) for batch in zip_longest(*map(sorted, groups.values()))
            for name in batch if name]


def fixtures(rows, league, now, end):
    ids = Counter(r['id'] for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str))
    for row in rows:
        if not isinstance(row, dict) or row.get('sport_key') != league:
            continue
        ref = row.get('id')
        if not isinstance(ref, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,96}', ref) or ids[ref] != 1:
            continue
        a, b, title = (PREVIEW['label'](row.get(k)) for k in ('home_team','away_team','sport_title'))
        if any(not s or ' – ' in s or PREVIEW['SIMULATED'].search(s) for s in (a,b,title)):
            continue
        pair = tuple(sorted((API['clean'](a), API['clean'](b))))
        if not pair[0] or pair[0] == pair[1]:
            continue
        try:
            when = API['instant'](row.get('commence_time')).astimezone(BKK)
        except (ValueError, OverflowError):
            continue
        if now < when < end:
            yield when, pair, a, b, title


def render(events):
    lines, counts = [], {}
    for (day,code), games in sorted(events.items()):
        seen = set()
        for when, pair, a, b, title in sorted(games):
            if pair in seen:
                continue
            seen.add(pair)
            if len(seen) <= LIMIT:
                lines.append(f'<p data-sport="{code}"><time datetime="{when.isoformat()}">{when:%H.%M}</time> '
                             f'<b>{escape(a)} – {escape(b)}</b> <small>{escape(title)}</small></p>')
        counts.setdefault(day, {})[code] = len(seen)
    return '\n'.join(lines), counts, len(lines)


def update(page, env, now, client=get, pause=time.sleep):
    if now.tzinfo is None:
        raise ValueError('offset required')
    now = now.astimezone(BKK)
    tags = list(TEMPLATE.finditer(page))
    if len(tags) != 1:
        raise ValueError('unexpected template')
    tag = tags[0]
    replace = lambda body: page[:tag.start()] + body + page[tag.end():]
    if env.get('THE_ODDS_API_SITE_SCHEDULE') != 'display':
        return replace(EMPTY), {'state':'off'}
    key = env.get('THE_ODDS_API_KEY', '').strip()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{12,128}', key) or not allowed(env, now):
        return replace(EMPTY), {'state':'inactive'}
    slot = now.date().toordinal()*24 + now.hour
    if int(tag[2]) >= slot:
        return page, {'state':'not_due'}
    start, end = PREVIEW['window'](now)
    bounds = {'commenceTimeFrom': API['stamp'](start), 'commenceTimeTo': API['stamp'](end - timedelta(seconds=1))}
    prior = tag[0].replace(f'data-slot="{tag[2]}"', f'data-slot="{slot}"', 1)
    report = dict(state='unavailable', calls=0, creditsReported=0, missingCostHeaders=0,
                  failures=Counter(), checked=Counter())
    deadline = time.monotonic() + 110

    def request(league=None):
        if report['calls']:
            pause(0.4)
        report['calls'] += 1
        try:
            status, cost, rows = client(key, league, bounds)
            if cost is None:
                report['missingCostHeaders'] += 1
            elif cost:
                report['creditsReported'] += cost
                report['state'] = 'unexpected_cost'
                return None
            if status != 200:
                report['failures'][str(status)] += 1
                if status in (401,403,429):
                    report['state'] = 'denied_or_throttled'
                return None
            if not isinstance(rows, list) or len(rows) > 20000 or key in json.dumps(rows, ensure_ascii=False):
                raise ValueError('unexpected response')
            return rows
        except Exception:
            report['failures']['invalid_or_unavailable'] += 1
            return None

    catalog = request()
    if catalog is None:
        return replace(prior), report
    try:
        queue = leagues(catalog)
    except ValueError:
        return replace(prior), report
    report['eligible'] = Counter(code for _,code in queue)
    events = defaultdict(list)
    for league, code in queue[:MAX_LEAGUES]:
        if time.monotonic() >= deadline or sum(report['failures'].values()) >= 5:
            break
        rows = request(league)
        if report['state'] in ('unexpected_cost','denied_or_throttled'):
            return replace(prior), report
        if rows is None:
            continue
        report['checked'][code] += 1
        for match in fixtures(rows, league, now, end):
            events[match[0].date().isoformat(), code].append(match)

    # Never renew an old timestamp after a failed run. In a partial run
    # publish only the rows actually observed this hour, with no data backfill.
    if not report['checked']:
        return replace(prior), report
    markup, counts, size = render(events)
    if key in markup:
        return replace(prior), report
    body = f'<template id="rb-the-odds-events" data-checked="{now.isoformat()}" data-slot="{slot}">{markup}</template>'
    state = 'checked' if report['checked'] == report['eligible'] else 'partial'
    report.update(state=state, upcoming=counts, shortlisted=size)
    return replace(body), report


def main():
    if os.getenv('GITHUB_REPOSITORY') != 'pirat038038-BOAT/rallybook' or os.getenv('GITHUB_REF') != 'refs/heads/main':
        raise SystemExit('Requires trusted main')
    path = ROOT/'dist/center/program.html'
    if path.is_symlink() or path.stat().st_size > 512_000:
        raise SystemExit('Unexpected program page')
    page = path.read_text(encoding='utf-8')
    try:
        result, report = update(page, os.environ, datetime.now(BKK))
        if len(result.encode('utf-8')) > 450_000:
            raise ValueError('oversized page')
    except Exception:
        raise SystemExit('Schedule unavailable') from None
    print('The Odds API event check', json.dumps(report, sort_keys=True))
    if report['state'] not in ('checked', 'not_due', 'off'):
        print('::warning::The Odds API schedule status ' + report['state'])
    if result != page:
        path.write_text(result, encoding='utf-8')


if __name__ == '__main__':
    main()
