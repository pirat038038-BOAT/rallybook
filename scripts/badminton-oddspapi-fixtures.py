"""Opt-in /v4/fixtures for Bangkok today + tomorrow, one request per six-hour slot.

https://oddspapi.io/en/docs/get-fixtures
https://oddspapi.io/blog/badminton-odds-api/
A hasOdds flag is never an actual price.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import runpy
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DAILY = runpy.run_path(str(ROOT / 'scripts/badminton-daily-sources.py'))
BKK = ZoneInfo('Asia/Bangkok')
UTC = dt.timezone.utc
SOURCE = 'https://oddspapi.io/en/docs/get-fixtures'
URL = 'https://api.oddspapi.io/v4/fixtures'
LIMIT = 4_000_000
STATUS = {0: 'scheduled', 1: 'live', 2: 'completed', 3: 'cancelled'}
DRAWS = {'MS': ('men', 'singles'), 'WS': ('women', 'singles'),
         'MD': ('men', 'doubles'), 'WD': ('women', 'doubles'), 'XD': ('mixed', 'doubles')}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def atomic(path, doc):
    data = json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode()
    if len(data) > LIMIT or path.is_symlink():
        raise ValueError('invalid_file')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def label(value):
    if not isinstance(value, str) or len(value) > 240 or re.search(r'[\x00-\x1f<>]', value):
        return ''
    name = ' '.join(value.split())
    if re.fullmatch(r'unknown|tbd|tba|bye|not decided|to be decided|none|null|[?\-]+', name, re.I):
        return ''
    return name


def draw(title):
    kinds = {DRAWS[c] for c in re.findall(r'\b(?:MS|WS|MD|WD|XD)\b', title)}
    for gender, discipline in DRAWS.values():
        word = gender + (r"(?:['’]?s)?" if gender != 'mixed' else '')
        if re.search(rf'\b(?:{word}[\s,-]+{discipline}|{discipline}[\s,-]+{word})\b', title, re.I):
            kinds.add((gender, discipline))
    return kinds.pop() if len(kinds) == 1 else ('', '')


def normalize(raw, start, end, checked):
    if raw.get('sportId') != 49 or type(raw.get('statusId')) is not int or raw['statusId'] not in STATUS:
        return None
    stamp = raw.get('startTime')
    if not isinstance(stamp, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|\+00:00)', stamp):
        return None
    try:
        when = dt.datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(BKK)
    except (ValueError, OverflowError):
        return None
    if not start <= when < end:
        return None
    a, b = label(raw.get('participant1Name')), label(raw.get('participant2Name'))
    title = label(raw.get('tournamentName'))
    ids = [raw.get(k) for k in ('participant1Id', 'participant2Id', 'tournamentId')]
    if not all(type(k) is int and 0 < k < 2**53 for k in ids) or ids[0] == ids[1]:
        return None
    if not title or not a or not b or a.casefold() == b.casefold():
        return None
    gender, discipline = draw(title)
    category = next((k for k, pair in DRAWS.items() if pair == (gender, discipline)), None)
    if not category or raw.get('category') not in (None, '', category):
        return None
    stage = label(raw.get('round'))
    if raw.get('round') not in (None, '') and not stage:
        return None
    names = [label(name) for side in (a, b) for name in re.split(r'[/&+]', side)]
    size = 2 if discipline == 'doubles' else 1
    if (any(len(re.split(r'[/&+]', side)) != size for side in (a, b))
            or not all(names) or len({DAILY['normalized'](n) for n in names}) != size * 2):
        return None
    return dict(id='op-badminton-' + raw['fixtureId'], sourceMatchId=raw['fixtureId'],
                sourceTournamentId=str(ids[2]), date=when.date().isoformat(),
                time=when.strftime('%H:%M'), start=when.isoformat(), a=a, b=b,
                aId='op-' + str(ids[0]), bId='op-' + str(ids[1]), competition=title,
                provider='OddsPapi', source=SOURCE, checkedAt=checked,
                status=STATUS[raw['statusId']], score=[None, None], winner=None,
                periodScores=[[], []], prices=[None, None], priceQuotes=[], standings=[None, None],
                country='', gender=gender, discipline=discipline, category=category,
                round=stage, supplemental=True)


def parse(payload, start, end, checked, report=None):
    if not isinstance(payload, list) or len(payload) > 5000:
        raise ValueError('invalid_fixture_response')
    days = {(start.date() + dt.timedelta(days=i)).isoformat():
            dict(received=0, validated=0, deduplicated=0, review=0) for i in (0, 1)}
    rows, conflicts = {}, set()
    for raw in payload:
        stamp = DAILY['instant'](raw.get('startTime')) if isinstance(raw, dict) else None
        counter = days.get(stamp.astimezone(BKK).date().isoformat()) if stamp else None
        if counter:
            counter['received'] += 1
        fid = raw.get('fixtureId') if isinstance(raw, dict) else None
        if not isinstance(fid, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}', fid):
            continue
        row = normalize(raw, start, end, checked)
        if row and counter:
            counter['validated'] += 1
            if rows.get(fid) == row:
                counter['deduplicated'] += 1
        if not row or fid in rows and rows[fid] != row:
            conflicts.add(fid)
            continue
        rows[fid] = row
    if report is not None:
        for fid, row in rows.items():
            if fid in conflicts:
                days[row['date']]['review'] += 1
        report.update(days=days, received=len(payload),
                      validated=sum(c['validated'] for c in days.values()))
    return sorted((v for k, v in rows.items() if k not in conflicts), key=lambda r: (r['start'], r['id']))


def reconcile(root, target, incoming, report):
    # Never bind a provider ID across sources or replace a retained identity on conflict.
    prior = DAILY['read'](target, {'matches': []})
    existing = {r['id']: r for r in prior['matches'] if r['date'] in report['days']}
    accepted = []
    for day, counts in report['days'].items():
        other = []
        for folder in ('sports-daily', 'moviodds-daily'):
            doc = DAILY['read'](root / 'dist' / folder / 'badminton' / (day + '.json.gz'))
            if doc is not None:
                if doc.get('sport') != 'badminton' or doc.get('date') != day:
                    raise ValueError('invalid_daily_board')
                other.extend(doc['matches'])
        candidates = [r for r in incoming if r['date'] == day]
        related = DAILY['collision_index']([*existing.values(), *candidates])
        published = DAILY['collision_index'](other)
        for row in candidates:
            saved = existing.get(row['id'])
            conflict = saved and (any(saved.get(k) != row.get(k) for k in
                ('start', 'sourceTournamentId', 'aId', 'bId', 'a', 'b', 'competition', 'gender', 'discipline'))
                or saved.get('round') and row['round'] != saved['round']
                or saved['status'] in ('completed', 'cancelled') and saved['status'] != row['status'])
            hit = next((reason for r in published(row) if (reason := DAILY['collision'](row, r))), None)
            if hit == 'duplicate':
                counts['deduplicated'] += 1
                continue
            if conflict or hit or any(
                    r['id'] != row['id'] and r['date'] == day and (
                        {row['aId'], row['bId']} == {r['aId'], r['bId']}
                        or DAILY['collision'](row, r)) for r in related(row)):
                counts['review'] += 1
                if len(report.setdefault('reviewIds', [])) < 12:
                    report['reviewIds'].append(row['sourceMatchId'])
                continue
            accepted.append(row)
    existing.update({r['id']: r for r in accepted})
    return accepted, sorted(existing.values(), key=lambda r: (r['start'], r['id']))


def allowed(env, now):
    if not env.get('RALLYBOOK_API_LIFECYCLE_JSON'):
        return True
    # Extend only this isolated policy instance. Never change the lifecycle
    # report or authorize a paid or trial plan through the free connector.
    policy = runpy.run_path(str(ROOT / 'scripts/api-lifecycle.py'))
    policy['ACCOUNTS'].setdefault('oddspapi', ('OddsPapi', ('badminton',), 'ODDSPAPI_FREE_KEY', 'free'))
    cfg, bad = policy['policy'](env['RALLYBOOK_API_LIFECYCLE_JSON'])
    state = policy['evaluate']('oddspapi', cfg.get('oddspapi', {}), now, bad)
    return state['plan'] == 'free' and state['automaticRequestsAllowed']


def collect(env, now, root=ROOT, opener=None):
    key = env.get('ODDSPAPI_FREE_KEY', '').strip()
    if env.get('ODDSPAPI_PUBLICATION_APPROVED') != 'yes' or not key:
        return dict(status='not_configured', requestsAttempted=0)
    if not re.fullmatch(r'[a-zA-Z0-9_-]{12,200}', key):
        return dict(status='invalid_key_format', requestsAttempted=0)
    if now.tzinfo is None:
        raise ValueError('offset_required')
    now = now.astimezone(BKK)
    if not allowed(env, now):
        return dict(status='lifecycle_blocked', requestsAttempted=0)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + dt.timedelta(days=2)
    bucket = now.date().toordinal() * 4 + now.hour // 6
    ledger = root / 'data/badminton-oddspapi-quota.json'
    target = root / 'dist/badminton-fixtures/oddspapi.json'
    if ledger.exists() or ledger.is_symlink():
        if ledger.is_symlink() or ledger.stat().st_size > 4096:
            raise ValueError('invalid_ledger')
        prior = json.loads(ledger.read_text(encoding='utf-8'))
        if not isinstance(prior, dict) or type(prior.get('bucket')) is not int or prior['bucket'] < 0:
            raise ValueError('invalid_ledger')
        if prior['bucket'] >= bucket:
            return dict(status='not_due', requestsAttempted=0)
    checked = now.isoformat()
    report = dict(bucket=bucket, checkedAt=checked, status='reserved', requestsAttempted=1)
    atomic(ledger, report)
    try:
        query = urllib.parse.urlencode({'sportId': 49, 'from': start.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                        'to': end.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'apiKey': key})
        url = URL + '?' + query
        request = urllib.request.Request(url, headers={'Accept': 'application/json'})
        with (opener or urllib.request.build_opener(NoRedirect()).open)(request, timeout=15) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError('unexpected_response')
            data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError('response_too_large')
        payload = json.loads(data.decode('utf-8-sig'))
        if key in json.dumps(payload, ensure_ascii=False):
            raise ValueError('invalid_provider_response')
        matches = parse(payload, start, end, checked, report)
        matches, retained = reconcile(root, target, matches, report)
        if not matches:
            report.update(status='no_accepted_rows_retained' if payload else 'empty_retained', accepted=0)
        else:
            doc = dict(sport='badminton', provider='OddsPapi', checkedAt=checked, matches=retained)
            atomic(target, doc)
            report.update(status='published', accepted=len(matches))
    except urllib.error.HTTPError as error:
        report.update(status='http_error_retained', httpStatus=error.code)
    except Exception:
        # Vendor responses and exceptions can contain the credential-bearing URL.
        report.update(status='unavailable_or_invalid_retained')
    atomic(ledger, report)
    return {k: v for k, v in report.items() if k != 'reviewIds'}


def self_test():
    import io
    now = dt.datetime(2026, 12, 26, 0, 1, tzinfo=BKK)
    env = {'ODDSPAPI_FREE_KEY': 'test-only-credential', 'ODDSPAPI_PUBLICATION_APPROVED': 'yes',
           'RALLYBOOK_API_LIFECYCLE_JSON': '{"moviodds":{"plan":"free"}}'}
    row = dict(fixtureId='id554', sportId=49, participant1Id=11, participant2Id=12, tournamentId=601,
               participant1Name='A', participant2Name='B', tournamentName='Open Women’s Singles',
               startTime='2026-12-25T17:00:00.000Z', statusId=0, hasOdds=True)
    other = dict(row, fixtureId='id555', statusId=1, startTime='2026-12-27T16:59:59Z')
    events = [row, row, other, dict(row, fixtureId='id556', startTime='2026-12-27T17:00:00Z')]
    for i, change in enumerate([dict(participant1Name='TBD'), dict(statusId=4), dict(statusId=False),
                                dict(sportId=10), dict(statusId=9), dict(startTime='2026-12-26T00:00:00'),
                                dict(participant2Id=11), dict(participant2Name='<script>')]):
        events.append(dict(row, fixtureId='ignored' + str(i), **change))
    events.extend([dict(other, fixtureId='clash'), dict(row, fixtureId='clash')])
    calls = []

    def response(request, timeout):
        calls.append(urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query))
        data = io.BytesIO(json.dumps(events).encode())
        data.status, data.geturl = 200, lambda: request.full_url
        return data

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def run(hours):
            return collect(env, now + dt.timedelta(hours=hours), root, response)
        assert collect({}, now, root, response)['requestsAttempted'] == 0
        assert collect(dict(env, ODDSPAPI_PUBLICATION_APPROVED='no'), now, root, response)['requestsAttempted'] == 0
        for policy in ('bad', '{"oddspapi":{"enabled":false}}', '{"oddspapi":{"plan":"paid"}}'):
            assert collect(dict(env, RALLYBOOK_API_LIFECYCLE_JSON=policy), now, root, response)['status'] == 'lifecycle_blocked'
        assert not calls and not list(root.iterdir())
        assert run(0)['accepted'] == 2 and run(5)['requestsAttempted'] == 0 and len(calls) == 1
        assert calls[0] == dict(sportId=['49'], apiKey=[env['ODDSPAPI_FREE_KEY']],
                                **{'from': ['2026-12-25T17:00:00Z'], 'to': ['2026-12-27T17:00:00Z']})
        target = root / 'dist/badminton-fixtures/oddspapi.json'
        saved = target.read_bytes()
        first, second = json.loads(saved)['matches']
        assert first['date'] == '2026-12-26' and first['time'] == '00:00'
        assert second['date'] == '2026-12-27' and second['time'] == '23:59'
        assert first['prices'] == [None, None] and not first['priceQuotes'] and second['status'] == 'live'
        assert first['gender'] == 'women' and first['discipline'] == 'singles'
        assert draw('Mixed Doubles') == ('mixed', 'doubles') and draw('WS / XD') == ('', '')
        events.clear()
        assert run(6)['status'] == 'empty_retained' and run(7)['requestsAttempted'] == 0
        events.append(dict(row, tournamentName=env['ODDSPAPI_FREE_KEY']))
        assert run(12)['status'] == 'unavailable_or_invalid_retained'
        def failed(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 429, 'quota', {}, None)
        assert collect(env, now + dt.timedelta(hours=18), root, failed)['httpStatus'] == 429
        assert run(19)['requestsAttempted'] == 0
        assert target.read_bytes() == saved
        assert all(env['ODDSPAPI_FREE_KEY'] not in f.read_text() for f in root.rglob('*.json'))
        assert NoRedirect().redirect_request(None) is None
    print('PASS: OddsPapi opt-in, lifecycle, UTC boundaries, quota, conflicts, retention and redaction')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--collect', action='store_true')
    mode.add_argument('--self-test', action='store_true')
    if parser.parse_args().self_test:
        self_test()
    else:
        try:
            result = collect(os.environ, dt.datetime.now(UTC))
        except Exception:
            result = dict(status='invalid_configuration_or_storage')
        print(json.dumps(result))
