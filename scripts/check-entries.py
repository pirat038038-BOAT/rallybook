"""Regression checks for provider parsing, missing names, and failed refreshes."""
import contextlib
import copy
import datetime as dt
import io
import json
import gzip
import pathlib
import runpy
import shutil
import tempfile
from zoneinfo import ZoneInfo

module = runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-entries.py')))
refresh = module['refresh']
env = refresh.__globals__
root = env['DIST']
today = dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
fixture = '''<div>Entry Lists<span>2026 Season</span></div>
<p class="footer-text">Data updated Nov 1, 2026 at 4:00 PM EST</p>
<script>// WEEK 28 - Nov 9
wtaData.week1 = {"itf":[{name:"W15 Test - Hardcourt",main:[[1,"Test Player","USA","W"]],qual:[],qnext:[]}]};
renderWeek(wtaData.week1, 29);</script>'''
parsed = module['parse_snapshot'](fixture, 'https://example.test', today)
assert parsed['events'][0][0] == '2026-11-09'
assert parsed['events'][0][2]['main'][0][3] == 'W'
try:
    module['parse_snapshot']('<html>Service unavailable</html>', 'https://example.test', today)
except ValueError:
    pass
else:
    raise AssertionError('Invalid response must fail closed')

with tempfile.TemporaryDirectory() as folder:
    dist = pathlib.Path(folder)
    out = dist / 'daily'
    (out / 'dates').mkdir(parents=True)
    for file in ['players.js', 'male-data.js']:
        shutil.copyfile(root / file, dist / file)
    for file in ['entries.json.gz', 'tournaments.json', 'index.json']:
        shutil.copyfile(root / 'daily' / file, out / file)
    index = json.loads((out / 'index.json').read_text())
    for date in index['dates']:
        if date >= today.isoformat():
            shutil.copyfile(root / 'daily/dates' / (date + '.json.gz'), out / 'dates' / (date + '.json.gz'))
    initial = json.loads(gzip.decompress((out / 'entries.json.gz').read_bytes()))
    env.update(DIST=dist, OUT=out)
    def failed(*args):
        raise OSError('Simulated provider failure')
    env['fetch_snapshot'] = failed
    with contextlib.redirect_stdout(io.StringIO()):
        failed_result = refresh()
    def states(data):
        return {(g, pid, e['eventId']): e['status'] for g, ps in data['players'].items() for pid, es in ps.items() for e in es}
    assert states(initial) == states(failed_result), 'Provider failure must preserve player statuses'
    assert all(not report['ok'] for report in failed_result['sources'].values())
    # A successful snapshot missing one previously listed name is unconfirmed,
    # never withdrawn. All other provider declarations are kept intact.
    target = None
    for g, snapshot in initial['snapshots'].items():
        for week, tier, event in snapshot['events']:
            if week >= today.isoformat() and event.get('main'):
                names = {module['norm'](row[1]) for row in event['main']}
                key = g + ':' + week + ':' + module['norm'](event['name'].rpartition(' - ')[0])
                roster_key = 'players' if g == 'women' else 'malePlayers'
                roster = module['declarations'](root / ('players.js' if g == 'women' else 'male-data.js'))[roster_key]
                for p in roster:
                    if module['norm'](p['name']) in names and (g, str(p['id']), key) in states(initial):
                        target = (g, str(p['id']), key)
                        break
            if target:
                break
        if target:
            break
    assert target
    snapshots = copy.deepcopy(initial['snapshots'])
    for week, tier, event in snapshots[target[0]]['events']:
        key = target[0] + ':' + week + ':' + module['norm'](event['name'].rpartition(' - ')[0])
        if key == target[2]:
            event.update(main=[], wc=[], qual=[], qualWc=[], alt=[], qnext=[], qualAlt=[], withdrawn=[])
    env['fetch_snapshot'] = lambda tour, date: snapshots['women' if tour == 'wta' else 'men']
    with contextlib.redirect_stdout(io.StringIO()):
        missing = refresh()
    assert states(missing)[target] == 'unconfirmed'
    assert sum(v == 'withdrawn' for v in states(missing).values()) == sum(v == 'withdrawn' for v in states(initial).values())
    # Explicit provider W flags mark the athlete, not both sides of a W/O.
    withdrawn_snapshots = copy.deepcopy(initial['snapshots'])
    for week, tier, event in withdrawn_snapshots[target[0]]['events']:
        if target[0] + ':' + week + ':' + module['norm'](event['name'].rpartition(' - ')[0]) == target[2]:
            for row in event['main']:
                row.append('W')
    env['fetch_snapshot'] = lambda tour, date: withdrawn_snapshots['women' if tour == 'wta' else 'men']
    with contextlib.redirect_stdout(io.StringIO()):
        withdrawn = refresh()
    assert states(withdrawn)[target] == 'withdrawn'
    env['fetch_snapshot'] = lambda tour, date: snapshots['women' if tour == 'wta' else 'men']
    with contextlib.redirect_stdout(io.StringIO()):
        absent_withdrawn = refresh()
    assert states(absent_withdrawn)[target] == 'withdrawn', 'A missing name must not erase an explicit withdrawal'
print('Entry parsing, failure preservation, and missing-name status checks passed')
