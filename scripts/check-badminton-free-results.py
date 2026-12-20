"""Offline tests of the public Badmintok supplement, never writing fixtures."""
import datetime as dt
import json
from pathlib import Path
import runpy
import urllib.error

mod = runpy.run_path(str(Path(__file__).with_name('badminton-free-results.py')))
data, state = mod['DATA'], mod['STATE']
now = dt.datetime.fromisoformat('2026-12-20T07:00:00+07:00')
footer = '<footer>Updated 15 Dec 2026.</footer>'
tile = '<a class="tile" href="/tournaments/2026/open-2026-10"><span class="ttl">Open</span><span class="sub">9 Dec 2026 to 13 Dec 2026 · City</span></a>'
card = """<li class="match"><div><span>Open</span><span>Major</span><span>MS Final</span><span>13 Dec 2026</span></div>
<span class="team lost"><a href="/players/one-1">ONE</a></span>
<span class="team won"><a href="/players/two-2">TWO</a></span>
<span class="score">9-21 9-21<span class="games">games 0-2</span></span></li>"""
saved = {}
calls = []


def read(path):
    if path not in saved:
        raise FileNotFoundError(path)
    return saved[path]


def request(path):
    calls.append(path)
    return {'/robots.txt':'User-agent: *\nAllow: /\nDisallow: /api/',
            '/tournaments/2026':'<h1>2026</h1>'+tile+footer,
            '/tournaments/2026/open-2026-10':'<h1>Open</h1>'+card+footer}[path].encode()


def limited(path):
    raise urllib.error.HTTPError(path, 429, 'slow down', {'Retry-After':'172800'}, None)


refresh = mod['refresh']
saved.update(refresh(read, now, request))
row, = json.loads(saved[data])['matches']
assert row['date']=='2026-12-13' and 'start' not in row and row['winner']==2
assert refresh(read, now+dt.timedelta(hours=23), request)=={} and len(calls)==3
later = now+dt.timedelta(days=1)
assert data not in refresh(read, later, request)
good = card
for card in [good*2, good.replace('MS Final','XD Final'), good.replace('two-2','two-1'),
             good.replace('9-21','20-21'), good.replace('0-2','2-0'),
             good.replace('13 Dec','16 Dec'), good.replace('Open','Other'), '']:
    delta = refresh(read, later, request)
    assert data not in delta and json.loads(delta[state])['status'].startswith('retained')
card = good
blocked = refresh(read, later, lambda _: b'User-agent: *\nDisallow: /')
assert data not in blocked
denied = refresh(read, later, limited)
assert data not in denied and json.loads(denied[state])['nextCheck']==(later+dt.timedelta(days=2)).isoformat()
print('PASS Badmintok source, dates, scoring, identities, conflicts, access rules, caching and backoff')
