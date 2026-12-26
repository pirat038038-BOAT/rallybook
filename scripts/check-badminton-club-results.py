"""Replay reviewed fixtures and verify that conflicting results cannot be published."""
from collections import Counter
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy

C = runpy.run_path(str(Path(__file__).with_name('badminton-club-results.py')))
pages = json.loads(gzip.decompress(C['ARCHIVE'].read_bytes()))
now = dt.datetime.fromisoformat('2026-12-26T14:31:00+07:00')
index = C['stage_index'](now)
assert len(index) == 60
assert not C['stage_index'](now - dt.timedelta(days=1))


def refused(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('ambiguous evidence accepted')


for day in ('2026-12-24', '2026-12-25'):
    rows, report = C['recover'](pages, day, [], now)
    assert report['received'] == report['validated'] == len(rows) == 20
    assert set(report['eventProofs']) == {r['id'] for r in rows}
    assert Counter(r['sourceStage']['name'][-2:] for r in rows) == dict.fromkeys(C['CATEGORIES'], 4)
    assert all(C['VALID_GAMES'](r) for r in rows)
    assert all(len(set(r['aMemberIds'] + r['bMemberIds'])) == 4
               for r in rows if r['discipline'] == 'doubles')
    assert C['recover'](pages, day, rows, now) == (rows, None)
    assert C['recover']([], day, rows, now) == (rows, None)
    recovered, log = C['recover'](pages, day, rows[::2], now)
    assert recovered == rows and log['identicalDuplicates'] == 10
    prior = dict(rows[0], winner=3-rows[0]['winner'])
    refused(lambda: C['recover'](pages, day, [prior], now))
    reversed_row = dict(rows[0], id='other', a=rows[0]['b'], b=rows[0]['a'])
    refused(lambda: C['recover'](pages, day, [reversed_row], now))

assert C['recover'](pages, '2026-12-27', [], now) == ([], None)
refused(lambda: C['recover'](pages, '2026-12-26', [], now))
wd = next(p for p in pages if p['schedule']['stages'][0]['name'].endswith('WD'))
mid = wd['schedule']['matches'][0]['id']
for mutate in (lambda c, m: m.update(sportId=1), lambda c, m: m.update(matchTime=m['matchTime']+60),
               lambda c, m: m.update(statusId=23), lambda c, m: m.update(round='final'),
               lambda c, m: m['bmScores'].update(p1=[15, 0]),
               lambda c, m: m['homeTeam']['doubleTeams'].reverse(),
               lambda c, m: m['homeTeam']['doubleTeams'].pop(),
               lambda c, m: m['homeTeam'].update(id=m['awayTeam']['id']),
               lambda c, m: m['homeTeam']['doubleTeams'][0].update(id=m['awayTeam']['doubleTeams'][0]['id']),
               lambda c, m: c['schedule']['stages'][0].update(name='China Badminton Super League 2026, MD'),
               lambda c, m: c['league']['matches'].append(c['league']['matches'][0]),
               lambda c, m: c['details'].pop(mid)):
    case = deepcopy(wd)
    mutate(case, case['details'][mid]['found'][0])
    refused(lambda: C['final'](case, mid, now))

row = next(r for r in rows if r['gender'] == 'men' and r['discipline'] == 'doubles')
for field in ('id', 'start', 'aId', 'bId', 'a', 'b', 'sourceLeagueId', 'source', 'round'):
    bad = dict(row, gender='')
    bad[field] = 'unknown'
    C['apply_stage'](bad, index)
    assert not bad['gender']
test = dict(row, gender='')
C['apply_stage'](test, index)
assert test['gender'] == 'men' and test['stageEvidence']['sourceHash']
for points, expected in [([20,18], True), ([15,14], False), ([19,18], False), ([20,17], False)]:
    final = dict(row, periodScores=[[points[0],15],[points[1],5]], score=['2','0'], winner=1)
    assert C['VALID_GAMES'](final) == expected
    assert not C['VALID_GAMES'](dict(final, competition='Other doubles'))
print('PASS: 40 historical finals, 5 categories, player IDs, deuce, conflicts, partial and repeated replay')
