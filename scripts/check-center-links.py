"""Validate the published match graph. Pass the staged public directory as argument."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

SPORTS = {'FB': 'football', 'BB': 'basketball', 'VB': 'volleyball'}


def read(path):
    with gzip.open(path, 'rb') as stream:
        return json.load(stream)


def require(condition, *context):
    if not condition:
        raise ValueError(' '.join(map(str, context)))


def projection(row):
    # Exactly the fields used for history navigation and score display.
    return [row['date'], row['home'], row['away'], *(row.get('ft') or [None, None]),
            *(row.get('ht') or [None, None]), row['id']]


def calendar(data):
    matches = {s: {} for s in SPORTS}
    links = {s: {} for s in SPORTS}
    for path in sorted((data/'months').glob('*.json.gz')):
        for day, sports in read(path).items():
            require(path.name[:7] == day[:7], 'Month mismatch', path, day)
            for sport, board in sports.items():
                if sport not in SPORTS:
                    continue
                for game in board['rows']:
                    key = game['id']
                    require(key not in matches[sport] and game['date'] == day, 'Bad calendar ID', sport, day, key)
                    require(game['code'] in board['leagues'] and key.startswith(game['code']+'/'+game['season']+'/'),
                            'Bad league link', sport, day, key)
                    matches[sport][key] = projection(game)
                links[sport][day] = tuple(board.get(k, {}) for k in ('sourceIds', 'moved', 'review'))
    return matches, links


def check_sport(public, sport, matches, links):
    folder = SPORTS[sport]
    data = public/'center/data'
    catalog = read(data/'catalog'/(sport+'.json.gz'))
    coverage = catalog['coverage']
    finished = set()
    remaining = set(matches)
    groups = defaultdict(list)
    for code, league in catalog['leagues'].items():
        for year, season in league['seasons'].items():
            groups[league.get('pack')].append((code+'/'+year, season))
    for pack, seasons in groups.items():
        # Decode each shard once and release it before reading the next.
        bundle = read(data/'pack'/(pack+'.json.gz')) if pack else {}
        for group, season in seasons:
            fixture = bundle[group]['league'] if pack else read(data/'league'/(group+'.json.gz'))
            teams = set(season['teams'])
            require(len(fixture['rows']) == season['total'], 'Bad season count', group)
            for game in fixture['rows']:
                key = game['id']
                require(key in remaining and key.startswith(group+'/') and matches[key] == projection(game),
                        'Inconsistent season/calendar', sport, key)
                require(game['home'] in teams and game['away'] in teams, 'Missing club', group, key)
                remaining.remove(key)
                if game.get('ft'):
                    finished.add(key)
    require(not remaining, 'Calendar without season', sport, next(iter(remaining), None))
    history = read(data/'history'/(sport+'.json.gz'))
    require(history['sport'] == sport and len(history['rows']) == coverage['finished'], 'Bad index count', sport)
    for row in history['rows']:
        key = row[7]
        require(key in finished and matches[key] == row[:8], 'Broken finished link', sport, key)
        finished.remove(key)
    require(not finished, 'Missing finished record', sport, next(iter(finished), None))

    refs = read(data/'refs'/(sport+'.json.gz'))
    for source, (day, key) in refs.items():
        require((key in matches and matches[key][0] == day) or
                (source == key and day in links and source in links[day][2]), 'Broken reference', sport, source, day, key)
    for old, target in catalog['matchAliases'].items():
        require(refs[old] == [matches[target][0], target], 'Broken old link', sport, old)
    for day, (direct, moved, _) in links.items():
        for source, key in direct.items():
            require(refs.get(source) == [day, key], 'Conflicting source dates', sport, source, day)
            require(matches[key][0] == day, 'Wrong calendar date', sport, day, key)
        for dest, key in moved.values():
            require(matches[key][0] == dest, 'Broken move', sport, day, key)

    def check(day, source):
        direct, moved, review = links[day]
        require(source in refs, 'Not in lookup index', sport, day, source)
        if source in direct:
            return 'direct'
        if source in moved:
            return 'moved'
        require(source in review, 'Unresolved source', sport, day, source)
        return 'review'

    daily, archive = Counter(), Counter()
    seen = set()
    for path in sorted((public/'sports-daily'/folder).glob('????-??-??.json.gz')):
        day = path.name[:10]
        doc = read(path)
        require(doc['date'] == day and doc['sport'] == folder, 'Daily file mismatch', path)
        for row in doc['matches']:
            daily[check(day, row['id'])] += 1
            seen.add((day, row['id']))
    records = sum(daily.values())
    for row in read(public/'sports-detail'/folder/'history.json.gz')['matches']:
        archive[check(row['date'], row['id'])] += 1
        records += (row['date'], row['id']) not in seen
    expected = dict(matches=len(matches), seasons=sum(map(len, groups.values())), dailyRecords=records,
                    historyRecords=sum(archive.values()), historyLinked=archive['direct']+archive['moved'])
    for name, count in expected.items():
        require(coverage[name] == count, 'Count mismatch', sport, name, coverage[name], count)
    print(sport, 'calendar', len(matches), 'finished', coverage['finished'], 'daily', dict(daily),
          'history', dict(archive), 'refs', len(refs), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('public', type=Path)
    root = parser.parse_args().public
    matches, links = calendar(root/'center/data')
    for s in SPORTS:
        check_sport(root, s, matches[s], links[s])
