"""Offline regression for the basketball collector and independent hourly publisher."""
import datetime as dt
import gzip
import json
import runpy
from pathlib import Path

H = runpy.run_path(str(Path(__file__).with_name('hourly-sport-recovery.py')))
W, C = H['BASKETBALL_WINDOW'], H['SPORT_CONTEXT']
now = dt.datetime.fromisoformat('2025-12-31T01:30:00+07:00')
stamp = (now - dt.timedelta(minutes=5)).isoformat()
days = [now.date() + dt.timedelta(days=i) for i in range(8)]
dates = list(map(str, days))
feed = 'basketball/nba'
key = 'ESPN|basketball/nba|2026'


def fixture(i):
    source = f'https://www.espn.com/nba/game/_/gameId/{100+i}'
    ctx = dict(provider='ESPN', feed=feed, teamIds=['1', '2'], leagueSlug='nba',
               leagueName='NBA', seasonYear=2026, tableKey=key, source=source)
    return dict(id=f'espn-basketball-{100+i}', date=dates[i], time='02:00',
                start=str(days[i] - dt.timedelta(days=1)) + 'T19:00Z', checkedAt=stamp,
                a='Alpha', b='Beta', aId='1', bId='2', competition='NBA', gender='men',
                source=source, provider='ESPN', sourceContexts=[ctx], status='scheduled')


def board(day, rows, status='ok'):
    report = dict(provider='ESPN', feed=feed, date=str(day), status=status, accepted=len(rows),
                  source=f'https://site.api.espn.com/apis/site/v2/sports/{feed}/scoreboard?dates={day:%Y%m%d}&limit=1000')
    W['observations'](rows, report)
    return report


base = [('beta', 'football', None, None, days[0])]
jobs = base.copy()
feeds = [(k, k) for k in W['LEAGUES']]
assert W['extend_jobs'](jobs, feeds, days[:3], days[0], 7) == days
assert jobs[:1] == base
assert all(s == 'basketball' and p in ('espn', 'scores24') and d in days[3:]
           for p, s, _, _, d in jobs[1:])
for day in days[3:]:
    assert sorted(f for p, _, f, _, d in jobs if d == day and p == 'espn') == sorted(W['LEAGUES'])
    assert jobs.count(('scores24', 'basketball', None, None, day)) == 1

# The January 1 game comes from the December 31 US board. Its local date,
# ordered team IDs, observation time and exact ESPN board must all agree.
rows = [fixture(i) for i in range(8)]
source = [board(day - dt.timedelta(days=1), [row]) for day, row in zip(days, rows)]
reports = W['local_reports']([*source, board(days[-1], [])], days)
assert [r['date'] for r in reports if r['status'] == 'ok' and r['accepted'] == 1] == dates
row, proof = rows[1], reports[1]
assert W['proven'](row, [proof]) and proof['observations'][row['id']][0] == '2025-12-31'
for bad in (dict(row, aId='8'), dict(row, checkedAt=now.isoformat()), dict(row, sourceContexts=[])):
    assert not W['proven'](bad, [proof])
for bad in (dict(proof, observations={}), dict(proof, observations={row['id']: [None]}),
            dict(proof, boards=[dict(source[1], source=source[0]['source'])])):
    assert not W['proven'](row, [bad])
conflict = W['local_reports']([source[1], board(days[1], [dict(row, bId='9')])], days[1:2])[0]
assert conflict['status'] == 'partial' and conflict['accepted'] == 0 and not W['proven'](row, [conflict])


def packed(doc):
    return gzip.compress(H['encoded'](doc), mtime=0)


def reader(files):
    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]
    return read


history = 'sports-detail/basketball/history.json.gz'
prior = dict(id='archived-game', date='2025-12-29', start='2025-12-29T09:00Z', status='completed')
archive = dict(sport='basketball', matches=[prior], lookup={prior['id']: prior['id']})
index = {'sports': {s: dict(dates={}, sources=[]) for s in H['SPORTS']}}
old = {H['INDEX']: H['encoded'](index), history: packed(archive)}
meta = index['sports']['basketball']
meta.update(sources=reports, dates={d: dict(matches=1, checkedAt=stamp) for d in dates})
paths = [f'sports-daily/basketball/{d}.json.gz' for d in dates]
new = {path: packed(dict(sport='basketball', date=r['date'], matches=[r],
                         attemptedAt=stamp, connectionStatus='partial')) for path, r in zip(paths, rows)}
new[H['INDEX']] = H['encoded'](index)
assets, report = H['bundle'](reader(old), reader(new), now, {'state': 'retired_archive_only'})
for sport, outcomes in report['sports'].items():
    assert list(outcomes) == (dates if sport == 'basketball' else dates[:2])
assert all(json.loads(gzip.decompress(assets[p]))['matches'] == [r] for p, r in zip(paths, rows))
assert set(json.loads(assets[H['INDEX']])['sports']['basketball']['dates']) == set(dates)
published = json.loads(assets[H['INDEX']])['sports']['basketball']['dates']
assert all(published[day]['tournaments'] == 1 for day in dates)
count = W['tournament_count']
assert count([dict(row, country='USA'), dict(rows[2], country='USA'),
              dict(rows[3], country='Canada'), dict(rows[4], country='USA', competition='WNBA')]) == 3
assert count([dict(row, competition='')]) is None
assert count([]) == 0
detail = json.loads(gzip.decompress(assets[history]))
assert prior in detail['matches'] and len(detail['matches']) == 9
assert all(detail['lookup'][r['id']] == r['id'] for r in rows)

# Missing, corrupt, unproven or all-failed dates do not block other days.
held = dict(new)
del held[paths[0]]
held[paths[1]] = b'not gzip'
meta['sources'][2] = dict(reports[2], observations={})
meta['sources'][3] = W['local_reports']([board(days[3], [], 'failed')], days[3:4])[0]
meta['sources'][4] = W['local_reports']([board(days[3], []), board(days[4], [])], days[4:5])[0]
meta['dates'][dates[4]]['matches'] = 0
held[paths[4]] = packed(dict(sport='basketball', date=dates[4], matches=[], attemptedAt=stamp, connectionStatus='partial'))
held[H['INDEX']] = H['encoded'](index)
partial, status = H['bundle'](reader(old), reader(held), now, {})
assert not set(paths[:4]).intersection(partial) and set(paths[4:]).issubset(partial)
assert all(status['sports']['basketball'][d]['state'] == 'retained' for d in dates[:4])
assert json.loads(gzip.decompress(partial[paths[4]]))['matches'] == []

# A zero response cannot overwrite an earlier confirmed fixture.
assets[paths[4]] = packed(dict(sport='basketball', date=dates[4], matches=[rows[4]],
                              attemptedAt='2025-12-31T01:00:00+07:00'))
retained, status = H['bundle'](reader(assets), reader(held), now, {})
assert paths[4] not in retained and history not in retained
assert status['sports']['basketball'][dates[4]]['state'] == 'retained'

# One table per league, regardless of how many dates contain games.
entry = dict(team=dict(id='1', displayName='Alpha'),
             stats=[dict(type='rank', value=2), dict(type='total', displayValue='5-2')])
table = dict(name='NBA', uid='s:40~l:46~s:2026', season=dict(year=2026), standings=dict(entries=[entry]))
state, calls = {'tables': {}}, []
W['refresh_standings'](rows, days[0], state, lambda url: calls.append(url) or table, C, float('inf'))
assert calls == [W['standings_url'](feed, 2026)]
fresh = dict(state['tables'][key]['rows'][0], checkedAt=stamp)
old_rank = dict(fresh, rank=3, checkedAt=(now - dt.timedelta(hours=1)).isoformat())
for patch in ({'teamId': '2'}, {'checkedAt': 'invalid'}, {'checkedAt': '2026-01-02T00:00Z'},
              {'checkedAt': '2025-12-30T00:00Z'}, {}):
    saved = dict(row, standings=[old_rank, None])
    W['merge_standings'](saved, dict(row, standings=[dict(fresh, **patch), None]), now, C)
    assert saved['standings'] == [old_rank if patch else fresh, None]
print('PASS basketball seven-day window, Thai date evidence, hourly history, failures and table freshness')

# A native TBD is carried without fabricating a start time or changing the
# displayed score. A later kickoff needs exactly the same event and sides.
tbd = dict(row, time=None, kickoffConfirmed=False, score=[None,None])
assert W['pending_time'](tbd) and not W['pending_time'](dict(tbd, status='live'))
confirmed = dict(row, kickoffConfirmed=True, start='2025-12-31T21:00Z', time='04:00')
assert W['confirm_time'](tbd, confirmed)['start'] == confirmed['start']
assert W['confirm_time'](tbd, dict(confirmed, aId='77')) == tbd
assert W['confirm_time'](tbd, dict(confirmed, time='12:00')) == tbd
ai = dict(row, id='aiscore-basketball-123', provider='AiScore',
          source='https://www.aiscore.com/basketball/match-a-b/123')
rolling = dict(provider='AiScore', status='ok', date=None, checkedAt=stamp,
               sourceHash='a'*64, source='https://www.aiscore.com/en/today-matches/basketball')
receipts = W['rolling_receipts']([ai], rolling)
assert W['proven'](ai, receipts) and not W['proven'](dict(ai, bId='8'), receipts)
assert not W['proven'](dict(ai, date=dates[2]), receipts)
assert W['rolling_receipts']([dict(ai, checkedAt='old')], rolling) == []
assert W['same_game']([row], ai)
print('PASS provisional tip-off and row-bound rolling board receipts')

def clippers(provider, slug, team, name):
    r = dict(row, provider=provider, id=provider+'-123', aId=team, a=name, score=[None,None])
    r['sourceContexts']=[dict(provider=provider, teamIds=[team,r['bId']], leagueSlug=slug, source=r['source'])]
    return r

one = clippers('ESPN', 'nba', '12', 'LA Clippers')
two = clippers('Scores24', 'usa-nba', '3425', 'Los Angeles Clippers')
collapse = W['collapse_schedule']
assert len(collapse([one,two])) == 1
for change in (dict(aId='9'),dict(b='Other'),dict(start='2025-12-31T22:00Z'),
               dict(prices=[1.8,1.9]),dict(status='completed'),dict(sourceConflicts=True)):
    assert len(collapse([one, dict(two, **change)])) == 2
print('PASS reviewed NBA schedule aliases and result preservation')
