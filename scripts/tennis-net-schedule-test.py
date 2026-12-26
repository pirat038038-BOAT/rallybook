"""Offline regression coverage for the free tennis listings and profile queues."""
import datetime as dt
import json
from pathlib import Path
import runpy
from urllib.parse import parse_qs, urlsplit

net = runpy.run_path(str(Path(__file__).with_name('tennis-net.py')))


def refresh_at(now):
    requests = []
    state = {key: now.isoformat() for key in ('profiles', 'singles', 'doubles')}

    def read(path):
        if path == net['STATE']:
            return json.dumps(state).encode()
        raise FileNotFoundError(path)

    def request(path):
        requests.append(path)
        pieces = parse_qs(urlsplit(path).query)
        day = dt.date(*(int(pieces[k][0]) for k in ('year', 'month', 'day')))
        return f'<div id="center"><span class="tab">{day:%d. %m. %Y}</span></div>'.encode()

    net['refresh'](read, now, request, lambda _: None)
    assert len(set(requests)) == len(requests) == 6
    return requests


for month, boundary in [(1, 6), (7, 5)]:
    midnight = dt.datetime(2026, month, 1, tzinfo=net['TH'])
    yesterday = midnight.date() - dt.timedelta(days=1)
    suffix = f'/?type=all&year={yesterday.year}&month={yesterday.month}&day={yesterday.day}'
    before = refresh_at(midnight + dt.timedelta(hours=boundary, seconds=-1))
    after = refresh_at(midnight + dt.timedelta(hours=boundary))
    assert '/matches' + suffix in before and '/results' + suffix in after
    assert '/results' + suffix not in before and '/matches' + suffix not in after

today = dt.date(2026, 12, 26)
state = {}
rotation = []
for elapsed in (0, 3, 7, 11, 15, 20, 23):
    local = net['outlook_date'](today, state)
    rotation.append((local - today).days)
    state['outlook:' + local.isoformat()] = f'2026-12-26T{elapsed:02}:00:00+07:00'
assert rotation == [2, 3, 4, 5, 6, 7, 2]
assert net['outlook_date'](today + dt.timedelta(days=1), state) == today + dt.timedelta(days=8)

directory = dict(fixtures={}, byId={}, cards={})
for num, (offset, members) in enumerate([
        (1, ['other', 'shared']), (8, ['late', None]), (7, ['week', None, None, None]),
        (-1, ['past', 'unknown']), (0, ['shared', 'unranked'])]):
    date = (today + dt.timedelta(days=offset)).isoformat()
    directory['fixtures'][str(num)] = dict(date=date, ids=members)
    for slug in filter(None, members):
        directory['cards'][slug] = dict(ranks={})
        directory['byId'][slug] = 'women'
directory['cards']['shared']['ranks']['singles'] = {'rank': 20}
queue = list(net['profile_queue'](directory, {}, today))
assert [item[0] for item in queue] == ['unranked', 'shared', 'other', 'week']
print('PASS CET/CEST midnight, constant request count, drift-safe rotation and unique profile priority')

# An evening ITF row on the source's previous day is tomorrow in Bangkok.
page = b'''<div id="center"><span class="tab">25. 12. 2026</span><table>
<tr class="head"><td class="t-name"><a href="/live-tournament/?name=Test%20ITF&amp;flag=fr"><span class="type-men2"></span>Test ITF</a></td></tr>
<tr id="m1"><td class="time">19:15</td><td class="t-name">Player A</td>
<td><a href="/live-match-detail/?id=1&amp;dt=2026-12-25&amp;turl=%2Flive-tournament%2F%3Fname%3DTest%2520ITF%26flag%3Dfr">detail</a></td></tr>
<tr id="m1b"><td class="t-name">Player B</td></tr></table></div>'''
now = dt.datetime(2026, 12, 26, 0, 17, tzinfo=net['TH'])
rows = list(net['listing'](page, today - dt.timedelta(days=1), now))
assert len(rows) == 1 and (rows[0]['date'], rows[0]['time']) == ('2026-12-26', '01:15')

for i in range(20):
    slug = 'next-' + str(i)
    directory['byId'][slug] = 'women'
    directory['cards'][slug] = dict(ranks={})
    directory['fixtures'][slug] = dict(date='2026-12-27', ids=[slug, None])
calls = []


def unavailable(path):
    calls.append(path)
    raise OSError()


def missing(_):
    raise FileNotFoundError()


net['names']['build'] = lambda *a, **kw: directory
net['refresh_profiles'](missing, now, unavailable, lambda _: None,
                        lambda key, hours: key != 'profile:shared', {})
assert len(set(calls)) == len(calls) == 12
assert calls[0] == '/player/unranked/' and '/player/shared/' not in calls
print('PASS previous CET ITF fixture and 12-slot profile cap with cooldown')
