"""End-to-end tests with a private data directory, a fake clock and offline pages."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import tempfile
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE/'badminton-autofetch.py'))
T = runpy.run_path(str(HERE/'check-badminton-club-pages.py'))
C = A['CLUB']
now = dt.datetime.fromisoformat('2026-12-26T10:30:00+07:00')
day, tomorrow, past = '2026-12-26', '2026-12-27', '2026-12-24'
hour = dt.timedelta(hours=1)
allow = b'User-agent: *\nAllow: /'
empty = T['page'](dict(matchesData=dict(matches=[], competitions=[], teams=[], countries=[])),
                  '<title>Badminton</title><p>Total: 0 Matches</p>')
pages = {C['BASE']+'/robots.txt': allow, C['BOARD']: empty}
for cap in T['archive']:
    for key in ('league', 'schedule'):
        pages[cap[key]['source']] = T['make_board'](cap, key)
    for saved in cap['details'].values():
        pages[saved['source']] = T['page'](dict(matchData=saved['found']))


def put(root, data):
    for key, raw in data.items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def start(root, now, links=True):
    sources = [dict(provider='AiScore', source=C['BOARD'], checkedAt=now.isoformat(),
                    leaguePages=T['expected'])] if links else []
    index = dict(sports=dict(badminton=dict(sources=sources, dates={}), football=dict(unchanged=True)))
    detail = dict(sport='badminton', matches=[], lookup={})
    put(root, {A['INDEX']:json.dumps(index).encode(), A['DETAIL']:gzip.compress(json.dumps(detail).encode())})


def offline(url):
    if url not in pages:
        raise TimeoutError()
    return pages[url], now.isoformat()


def collector(*args, **kw):
    return C['collect'](*args, **kw, get=offline, sleep=lambda _: None)


def unavailable(*args):
    raise TimeoutError('never copy provider secrets into an error report')


def forbidden(*args, **kw):
    raise AssertionError('unexpected duplicate provider request')


def dated(provider, when, checked, deadline):
    if provider == 'Betapilive':
        raise TimeoutError('Source frequency limit; retry after next hour')
    base = 'https://scores24.live/en/badminton/'
    rows = []
    if when in (tomorrow, past):
        game = dict(id='scores24-badminton-'+when, date=when, time='16:00',
                    start=when+'T16:00:00+07:00', checkedAt=checked.isoformat(),
                    source=base+'m-'+when, provider=provider, competition='Example Open',
                    status='scheduled', a='A', b='B', aId='1', bId='2',
                    score=[None, None], discipline='singles', gender='men', round='QF')
        rows.append(game)
        if when == past:
            rows.append(dict(game, id=game['id']+'-2', source=game['source']+'-2',
                             status='completed', a='C', b='D', aId='3', bId='4', score=[2, 0], winner=1))
    return rows, dict(provider=provider, scope='board', source=base+when, date=when, status='ok',
                      checkedAt=checked.isoformat(), matches=len(rows))


def denied(code):
    def get(url):
        raise HTTPError(url, code, 'no access', {'Retry-After':'9000'} if code == 429 else {}, None)
    return get


for code in (401, 403, 429):
    opt = dict(rolling=True, sleep=forbidden)
    result = C['collect']({}, {}, {}, now, get=denied(code), **opt)[3]
    assert result['requests'] == 1 and result['status'] == 'failed'
    assert result.get('retryAfter') == (now.timestamp()+9000 if code == 429 else None)
    assert bool(result.get('cooldown')) == (code == 403)
    for i in (1, 2):
        result = C['collect']({}, {}, result, now+i*hour, get=forbidden, **opt,
                              retry_after=now.timestamp()+9000 if code == 429 else 0)[3]
        assert result['requests'] == 0 and result['reason'] == 'provider_pause'
deny = lambda url: (b'User-agent: *\nDisallow: /', now.isoformat())
denial = C['collect']({}, {}, {}, now, rolling=True, get=deny, sleep=forbidden)[3]
assert denial['requests'] == denial['denied'] == 1
old = lambda url: (allow, (now-hour).isoformat())
assert C['collect']({}, {}, {}, now, rolling=True, get=old, sleep=forbidden)[3]['status'] == 'failed'

midnight = now.replace(hour=0, minute=1)
recent = (midnight-dt.timedelta(minutes=2)).isoformat()
assert ('Scores24', day) in A['plan'](midnight, {'checkedAt':recent}, {'attemptedAt':recent})
shared = dict(attemptedAt=now.isoformat(), days={day:[dict(provider='Scores24', status='failed')]})
assert ('Scores24', day) not in A['plan'](now, {}, shared)
assert ('Scores24', tomorrow) in A['plan'](now, {}, shared)
assert ('Scores24', past) in A['plan'](now, {}, shared)
shared['days'][past] = [dict(provider='Scores24', status='empty', checkedAt=now.isoformat())]
assert ('Scores24', past) not in A['plan'](now, {}, shared)
assert ('Scores24', day) in A['plan'](now+hour, {}, shared)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    start(root, now, False)
    put(root, {A['RECEIPTS']:json.dumps(shared).encode()})
    _, result = A['cycle'](root, lambda:now, unavailable, collector)
    assert result['club']['requests'] == 2
    shared['rollingCheckedAt'] = now.isoformat()
    put(root, {A['RECEIPTS']:json.dumps(shared).encode()})
    _, result = A['cycle'](root, lambda:now, unavailable, collector)
    assert result['club']['requests'] == 0
    put(root, {A['RECEIPTS']:b'{}'})
    assets, report = A['cycle'](root, lambda:now, dated, collector)
    assert report['days'][tomorrow]['after'] == report['days'][past]['after'] == 1, report
    assert report['days'][day]['after'] == 0 and A['PREFIX']+day+'.json.gz' not in assets
    assert report['observations'][past]['withheld'] == 1
    assert {r['status'] for r in report['observations'][day]['sources']} == {'deferred','empty'}
    put(root, assets)
    assets, report = A['cycle'](root, lambda:now+hour, unavailable, collector)
    assert not any(path.startswith('dist/') for path in assets)
    assert report['days'][tomorrow]['after'] == 1 and 'secrets' not in json.dumps(report)
    assert json.loads((root/A['INDEX']).read_bytes())['sports']['football'] == dict(unchanged=True)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    start(root, now)
    visits = []
    for i in range(7):
        assets, report = A['cycle'](root, lambda:now, unavailable, collector)
        assert report['club']['requests'] <= C['MAX_PAGES']
        visits.append(report['club']['cursor'])
        put(root, assets)
        assert A['cycle'](root, lambda:now, forbidden, forbidden) == ({}, {'status':'recent_badminton_attempt'})
        now += hour
    assert len(set(visits)) == 5
    assert [v['after'] for v in report['days'].values()] == [0,0,0,0,20,20,8,0], report
    detail = A['P']['read'](root/A['DETAIL'])
    assert len(detail['lookup']) == len(detail['matches']) == len({r['id'] for r in detail['matches']}) == 48
    assert report['publication']['added'] == 0
    assert json.loads((root/A['INDEX']).read_bytes())['sports']['football'] == dict(unchanged=True)

workflow = (HERE.parent/'.github/workflows/hourly-tennis-data.yml').read_text()
job = workflow.split('  badminton_auto:', 1)[1].split('  daily_prices:', 1)[0]
assert 'always() && !cancelled()' in job and "outputs.scope != 'publish_only'" in job
assert 'needs.refresh.result' not in job and 'needs.schedule_gate.outputs.due' not in job
assert 'python scripts/badminton-autofetch.py --apply' in job and 'secrets.' not in job
assert 'needs: [schedule_gate, refresh, football_auto]' in job
assert 'needs: [refresh, football_auto, badminton_auto, daily_prices, football_records]' in workflow and 'needs.badminton_auto.outputs.commit ||' in workflow
assert "steps.badminton_checkout.outcome == 'success' && 'badminton-retry' || '.'" in workflow
print('PASS automatic badminton rollover, source pauses, partial boards, rotating finals and repeated publication')
