"""Build point-in-time form for each daily fixture from the deduplicated match archive."""
import collections
import gzip
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUTCOMES = (1, 'draw', 2)

def usable(row):
    return (row['status'] == 'completed' and not row.get('sourceConflicts')
            and row.get('winner') in OUTCOMES and len(row.get('score') or []) == 2
            and all(s is not None for s in row['score']))

def known(key):
    return bool(key and key.split('|')[-1] not in ('None', '', 'null', 'undefined', '-1', '-2', '0'))

def previous_ranks(row, previous):
    result = [None, None]
    options = [[], []]
    for ctx in row.get('sourceContexts', []):
        table = previous.get(ctx.get('tableKey'))
        if not table or ctx.get('tableEligible') is False:
            continue
        if table.get('currentSeason'):
            if row['date'][:4] not in table['fixtureYears']:
                continue
        elif not table['end'] or table['end'][:10] >= row['date']:
            continue
        for side, team in enumerate((ctx.get('teamIds') or [])[:2]):
            ranks = table['teams'].get(str(team), [])
            if len(ranks) == 1:
                options[side].append(dict(rank=ranks[0][0], scope=ranks[0][1], season=table['season'], source=table['source']))
    for side, ranks in enumerate(options):
        if ranks and all(r == ranks[0] for r in ranks):
            result[side] = ranks[0]
    return result

def build(sport, matches, daily_rows, keys, save, basketball_previous=None):
    cache = ROOT / 'data/previous-league-tables.json.gz'
    previous = json.loads(gzip.decompress(cache.read_bytes())) if cache.exists() else {}
    prior = runpy.run_path(str(ROOT/'scripts/basketball-previous-rank-recovery.py')) if sport=='basketball' and basketball_previous else None
    teams = collections.defaultdict(lambda: [0, 0, 0])
    fixtures_by_date = collections.defaultdict(list)
    finals_by_date = collections.defaultdict(list)
    for row in daily_rows.values():
        fixtures_by_date[row['date']].append(row)
    for match in matches:
        if usable(match):
            finals_by_date[match['date']].append(match)
    verified = 0
    for date in sorted(fixtures_by_date.keys() | finals_by_date.keys()):
        records = {}
        for row in fixtures_by_date.get(date, []):
            pair = keys(row)
            if not all(known(str(value)) for value in (row.get('aId'),row.get('bId'),*pair)) or pair[0] == pair[1]:
                continue
            prev=previous_ranks(row,previous)
            if prior:
                recovered=prior['ranks'](row,basketball_previous)
                prev=[a if a is not None else b for a,b in zip(prev,recovered)]
            records[row['id']] = {'ids':[row['aId'],row['bId']], 'start':row['start'], 'keys':pair,
                                  'records':[teams[k].copy() for k in pair], 'previous':prev}
        if date in fixtures_by_date:
            save(ROOT/'dist/sports-detail'/sport/'form'/(date+'.json.gz'), {'matches':records})
            verified += len(records)
        for match in finals_by_date.get(date, []):
            a,b = match['aKey'],match['bKey']
            if a!=b and known(a) and known(b):
                outcome = OUTCOMES.index(match['winner'])
                teams[a][outcome] += 1
                teams[b][2-outcome] += 1
    print(sport,'verified fixture identities',verified,'/',len(daily_rows),flush=True)
