"""Offline regression checks. Archived responses are only test inputs."""
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy

M = runpy.run_path(str(Path(__file__).with_name('badminton-club-publish.py')))
P = M['P']
publish = M['publish']
captures = json.loads(gzip.decompress(M['CLUB']['ARCHIVE'].read_bytes()))
now = dt.datetime.fromisoformat('2026-12-26T14:31:00+07:00')
blank = ({}, {'dates': {}, 'sources': []}, {'sport': 'badminton', 'lookup': {}, 'matches': []})
frozen = deepcopy((captures, blank))
boards, meta, history, report = publish(captures, *blank, now)
assert (captures, blank) == frozen
assert [report[k] for k in M['COUNTERS']] == [60, 48, 0, 12, 48, 0, 48]
assert report['changedDays'] == ['2026-12-24', '2026-12-25', '2026-12-26']
assert history['coverage']['confirmedResults'] == 44 and len(history['lookup']) == 48
for day, board in boards.items():
    n = 8 if day == '2026-12-26' else 20
    assert len(board['matches']) == n == meta['dates'][day]['matches']
    assert board['attemptedAt'] == meta['dates'][day]['checkedAt']
    assert next(r['published'] for r in board['sourcePipeline'] if r['provider'] == 'AiScore') == n
    assert all(P['aiscore_bound'](row, board['sourceHealth']) for row in board['matches'])
    assert all(history['lookup'][r['id']] == r['id'] for r in board['matches'])
    assert all(r['status'] == 'completed' or r['status'] == 'scheduled' and r['score'] == [None, None]
               and dt.datetime.fromisoformat(r['start']) > now for r in board['matches'])

state = (boards, meta, history)
second = publish(captures, *state, now)
assert second[:3] == state and not second[3]['changedDays'] and second[3]['deduplicated'] == 48
assert publish([], *state, now)[:3] == state
assert publish([], *blank, now)[:3] == blank
for offset in (dt.timedelta(hours=-1), dt.timedelta(hours=1)):
    assert publish(captures, *blank, now+offset)[:3] == blank

# Missing detail budget must not suppress independently proven singles.
partial = [dict(c, details={}) for c in captures]
first = publish(partial, *blank, now)
assert 0 < first[3]['added'] < 48
assert all(r['discipline'] == 'singles' for r in first[2]['matches'])
filled = publish(captures, *first[:3], now)
assert filled[2] == history and filled[3]['added'] == 48-first[3]['added']
assert filled[3]['deduplicated'] == first[3]['added']
assert publish(captures, *filled[:3], now)[:3] == filled[:3]

# Restrict a real event to one capture for a scheduled -> final retry.
def one_match():
    cap = deepcopy(captures[0])
    event = next(m for m in cap['schedule']['matches']
                 if m['id'] in cap['details'] and m['id'] in cap['schedule']['dom'])
    mid = event['id']
    cap['schedule']['matches'] = [event]
    cap['league']['matches'] = [m for m in cap['league']['matches'] if m['id'] == mid]
    cap['details'] = {mid: cap['details'][mid]}
    return cap, mid


cap, mid = one_match()
key = 'aiscore-badminton-'+mid
day = '2026-12-24'
for mutate in (lambda c: c['schedule'].update(retainedObservation=True),
               lambda c: c['details'][mid].update(checkedAt=(now-dt.timedelta(minutes=61)).isoformat()),
               lambda c: c['details'][mid]['found'][0]['awayTeam']['doubleTeams'].reverse(),
               lambda c: c['league']['matches'][0].update(round='Final'),
               lambda c: c['league']['matches'][0].update(matchTime=100),
               lambda c: c['league'].update(competition={'id': 'wrong'}),
               lambda c: c['schedule']['dom'].update({mid: 'different result'}),
               lambda c: c['schedule'].update(source='https://example.invalid/badminton')):
    broken = deepcopy(cap)
    mutate(broken)
    assert publish([broken], *blank, now)[:3] == blank
assert publish([{}, None, {'schedule': {'matches': [None]}}], *state, now)[:3] == state
assert publish([cap, cap], *blank, now)[3]['deduplicated'] == 1
disputed = deepcopy(cap)
disputed['league']['matches'][0].update(round='Final')
assert publish([cap, disputed], *blank, now)[:3] == blank

def stamp(c, observed):
    for page in (c['league'], c['schedule'], c['details'][mid]):
        page['checkedAt'] = observed.isoformat()


# Same verified match, observed the previous evening and again after play.
earlier = dt.datetime.fromisoformat('2026-12-23T23:30:00+07:00')
scheduled = deepcopy(cap)
stamp(scheduled, earlier)
for m in (scheduled['schedule']['matches'][0], scheduled['league']['matches'][0],
          scheduled['details'][mid]['found'][0]):
    m.update(statusId=1, matchStatus=1)
    del m['bmScores']
dom = scheduled['schedule']['dom']
dom[mid] = dom[mid].split(' 2 15 15 ')[0] + ' - - Overview H2H'
upcoming = publish([scheduled], *blank, earlier)
assert upcoming[3]['added'] == 1 and upcoming[0][day]['matches'][0]['status'] == 'scheduled'
assert upcoming[0][day]['matches'][0]['winner'] is None
for row in (upcoming[0][day]['matches'][0], upcoming[2]['matches'][0]):
    row['prices'] = [1.9, 1.8]
    row['priceInfo'] = {'checkedAt': earlier.isoformat()}
before = deepcopy(upcoming)
final = publish([cap], *upcoming[:3], now)
assert upcoming == before and final[3]['updated'] == 1 and final[3]['added'] == 0
for row in (final[0][day]['matches'][0], final[2]['matches'][0]):
    assert row['status'] == 'completed' and M['CLUB']['VALID_GAMES'](row)
    assert row['priorClubObservation']['checkedAt'] == earlier.isoformat()
    assert row['prices'] == [1.9, 1.8] and row['priceInfo']['checkedAt'] == earlier.isoformat()
assert publish([cap], *final[:3], now)[:3] == final[:3]

for change in (dict(round='Final'), dict(sourceConflicts=True), dict(gender='men'),
               dict(status='live', periodScores=[[28], [26]]),
               dict(status='completed', winner=2, score=['0', '2'])):
    blocked = deepcopy(upcoming[:3])
    blocked[0][day]['matches'][0].update(change)
    assert publish([cap], *blocked, now)[:3] == blocked
blocked = deepcopy(upcoming[:3])
blocked[2]['lookup'][key] = 'other'
assert publish([cap], *blocked, now)[:3] == blocked
blocked = deepcopy(upcoming[:3])
blocked[2]['matches'][0]['aMemberIds'].reverse()
assert publish([cap], *blocked, now)[:3] == blocked
blocked = deepcopy(upcoming[:3])
prior = blocked[0][day]['matches'][0]
prior.update(id='other', provider='Other', a=prior['b'], b='/'.join(reversed(prior['a'].split('/'))))
blocked[2].update(matches=[], lookup={})
assert publish([cap], *blocked, now)[:3] == blocked

# Native stage can identify an existing row without changing its observation.
stage = deepcopy(upcoming[:3])
for row in (stage[0][day]['matches'][0], stage[2]['matches'][0]):
    row.update(gender='', categoryBasis='explicit_native_competition')
    row.pop('sourceStage')
enriched = publish([scheduled], *stage, earlier)
assert enriched[3]['updated'] == 1
assert enriched[0][day]['matches'][0]['checkedAt'] == earlier.isoformat()
assert enriched[2]['matches'][0]['gender'] == 'mixed'
assert enriched[2]['matches'][0]['aKey'].startswith('AiScore|badminton|mixed|doubles|')

# Do not turn a current lookup into an unlimited history crawl.
for offset, expected in ((6, 1), (7, 0)):
    trial = deepcopy(cap)
    checked = earlier + dt.timedelta(days=offset+1)
    stamp(trial, checked)
    assert publish([trial], *blank, checked)[3]['added'] == expected
print('PASS: offline club publication, 48 verified fixtures, exact partner IDs, partial budgets, retries, history and clocks')
