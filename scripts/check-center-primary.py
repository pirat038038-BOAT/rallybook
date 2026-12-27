"""Check the new Sports Center archives and every link from the daily boards."""
import argparse
from collections import Counter
import datetime as dt
import gzip
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

SPORTS = ('BV', 'BS', 'IH', 'AF', 'TT')
BANGKOK = ZoneInfo('Asia/Bangkok')
DETAIL_FIELDS = ('id', 'home', 'away', 'date', 'code', 'season', 'ft', 'provider', 'sport')


def require(condition, *where):
    if not condition:
        raise ValueError(' '.join(map(str, where)))


def read(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return json.load(stream)


def check_sport(public, sport):
    base = public/'center/data'
    catalog = read(base/'catalog'/(sport + '.json.gz'))
    leagues, registry = catalog['leagues'], catalog['registry']
    require(catalog['sport'] == sport and catalog['primary'] is True, sport, 'catalog mismatch')
    require(len(registry) == len(leagues) and {r['code'] for r in registry} == set(leagues),
            sport, 'registry mismatch')
    require(catalog['defaultCode'] in leagues if leagues else catalog['defaultCode'] is None,
            sport, 'bad default league')
    source = public/'center-feeds'/(sport + '.json.gz')
    if not leagues and source.exists():
        require(not read(source).get('matches'), sport, 'all seeded matches missing from catalog')
    games, refs, results = {}, {}, {}
    sources = Counter()
    count = Counter(leagues=len(leagues), registry=len(registry), seasons=0, timedMatches=0, linkedMatches=0)
    for meta in registry:
        code = meta['code']
        require(re.fullmatch(sport + r'[A-Z0-9]{1,10}', code), sport, 'invalid league code', code)
        league = leagues[code]
        require(league['code'] == code and league['sport'] == sport and league['name']
                and league['country'] in catalog['countryLabels'] and league['seasons']
                and all(league.get(k) == v for k, v in meta.items()), sport, 'invalid registry entry', code)
        for year, summary in league['seasons'].items():
            count['seasons'] += 1
            route = code + '/' + year
            pack = summary['pack']
            require(re.fullmatch(r'\d{4}', year) and pack == code+'Y'+year, route, 'bad season pack')
            entry = read(base/'pack'/(pack + '.json.gz'))[route]
            season, details = entry['league'], entry['details']['games']
            require((season['sport'], season['code'], season['season']) == (sport, code, year),
                    route, 'season mismatch')
            rows = season['rows']
            require(rows and len(rows) == summary['total'] and summary['played'] == sum(bool(r['ft']) for r in rows)
                    and set(details) == {r['id'] for r in rows}, route, 'season totals or details mismatch')
            require(set(summary['teams']) == {r[side] for r in rows for side in ('home', 'away')},
                    route, 'team index mismatch')
            require([summary['first'], summary['last']] == [rows[0]['date'], rows[-1]['date']],
                    route, 'season date range mismatch')
            require(summary['participants']==len(summary['teams'])
                    and summary['registered']==sum(len(c.get('roster') or []) for c in season['clubs'].values())
                    and summary['priced']==sum(bool(d.get('odds') or d.get('priceTrail')) for d in details.values())
                    and summary['rosters']==sum(bool(d.get('lineups')) for d in details.values()),
                    route, 'overview coverage mismatch')
            if summary.get('sourceTable'):
                table = read(public/'center-feeds/tables.json.gz')['tables'][code][year] if summary['sourceTable']=='ESPN' else season['table']
                names = {r['team'] for group in table['groups'] for r in group['rows']}
                require(table['provider']==summary['sourceTable'] and table['season']==year
                        and names and names.issubset(summary['teams']), route, 'bad source standings')
            for g in rows:
                key, native, date = g['id'], g['nativeId'], g['date']
                require(key.startswith(route + '/') and g['sport'] == sport and g['code'] == code
                        and g['season'] == year, route, 'bad match link', key)
                require(native and native not in refs and key not in games, route, 'duplicate ID', key)
                require(g['home'] and g['away'] and g['home'] != g['away'], key, 'invalid opponents')
                utc = dt.datetime.fromisoformat(g['utc'].replace('Z', '+00:00'))
                require(utc.tzinfo and utc.astimezone(BANGKOK).date().isoformat() == date,
                        key, 'Thai date mismatch', date)
                require(bool(g['ft']) == (g['sourceStatus'] == 'completed')
                        and bool(g['live']) == (g['sourceStatus'] == 'live'), key, 'score status mismatch')
                fact = details[key]
                require(all(fact[k] == g[k] for k in DETAIL_FIELDS), key, 'match detail mismatch')
                count['timedMatches'] += bool(fact.get('priceTrail') or fact.get('priceTimes'))
                count['linkedMatches'] += bool(fact.get('odds') or fact.get('priceTrail'))
                games[key] = g
                refs[native] = [date, key]
                sources[g['provider']] += 1
                if g['ft']:
                    results[key] = [date, g['home'], g['away'], *g['ft']]
    require(all(target in games and previous not in games for previous,target in catalog['matchAliases'].items()),
            sport, 'dangling game alias')
    count.update(matches=len(games), finished=len(results))
    for k, value in count.items():
        require(catalog['coverage'][k] == value, sport, 'coverage mismatch', k, value)
    require(catalog['coverage']['sources'] == dict(sources), sport, 'source counts mismatch')
    require(read(base/'refs'/(sport+'.json.gz')) == refs, sport, 'native match links mismatch')
    history = read(base/'history'/(sport+'.json.gz'))
    require(history['sport'] == sport and len(history['rows']) == len(results), sport, 'history totals mismatch')
    for row in history['rows']:
        key = row[7]
        require(results.pop(key, None) == row[:5] and row[9] == games[key]['provider'],
                sport, 'history score or link mismatch', key)

    # Read the published months independently so missing and orphaned days both fail.
    seen = set()
    for path in sorted((base/'dates').glob(sport+'*.json.gz')):
        for date, by_sport in read(path).items():
            require(path.name == sport + (date[:4] if sport in ('BV','AF') else date[:7]) + '.json.gz' and date in catalog['days']
                    and date not in seen and set(by_sport) == {sport}, sport, 'bad daily route', date)
            seen.add(date)
            board, summary = by_sport[sport], catalog['days'][date]
            rows = board['rows']
            codes = {g['code'] for g in rows}
            require(rows and set(board['leagues']) == codes, sport, date, 'daily league index mismatch')
            for code in codes:
                expected = {k: v for k, v in leagues[code].items() if k != 'seasons'}
                require(board['leagues'][code] == expected, sport, date, 'daily league mismatch', code)
            totals = dict(total=len(rows), competitions=len(codes), checked=board['checked'],
                          played=sum(bool(r['ft']) for r in rows), live=sum(bool(r['live']) for r in rows))
            require(all(summary[k] == v for k, v in totals.items()), sport, date, 'daily totals mismatch')
            require(board['sourceIds'] == {r['nativeId']: r['id'] for r in rows},
                    sport, date, 'daily source links mismatch')
            for row in rows:
                key = row['id']
                require(date == row['date'] and games.pop(key, None) == row,
                        sport, date, 'daily match missing, duplicated or inconsistent with season', key)
    require(not games and seen == set(catalog['days']), sport, 'missing daily matches', len(games))
    print(sport, 'leagues', count['leagues'], 'seasons', count['seasons'], 'days', len(seen),
          'matches', count['matches'], 'finished', count['finished'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('public', type=Path)
    root = parser.parse_args().public
    for code in SPORTS:
        check_sport(root, code)
