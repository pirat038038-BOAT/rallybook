"""Audit the public football packets using football-career.js player filters.

Usage: python3 scripts/audit-football-appearances.py PUBLIC_ROOT --csv clubs.csv --players players.csv
Coverage compares player/club/competition/season rows, never a whole career.
Only explicit apps totals are targets. A short row is a discrepancy, not proof
of missing data (after transfers a provider may report a multi-club total).
A sheet entry only confirms a player was listed. Only starter, sub and played
confirm participation. The CSV counts distinct matches within each group, so
one fixture may contribute to multiple clubs. Do not sum that column globally.
"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re

# Keep in sync with competitionCodes, gameYear and playerLogs in football-career.js.
CODES = dict(E0='eng.1', WSL='eng.w.1', FAC='eng.fa', WFAC='eng.w.fa',
             SP1='esp.1', I1='ita.1', D1='ger.1', F1='fra.1')
PLAYED = ('starter', 'sub', 'played')
ROLES = PLAYED + ('unused', 'bench', 'listed')
STATES = {
    'complete': 'ตรงกับยอดสรุปที่มากกว่าศูนย์', 'partial': 'ยืนยันบางนัด',
    'missing': 'ยังไม่มีนัดยืนยันตามยอดสรุป', 'excess': 'เกินยอดสรุป',
    'zero': 'ยอดสรุปศูนย์และไม่พบนัดลงเล่น', 'unknown': 'ไม่ระบุยอดลงเล่น',
    'extra': 'มีรายชื่อรายนัดอย่างเดียว',
}
GROUP = ['รายการ', 'ฤดูกาล', 'รหัสทีม', 'ทีม']
COUNTS = {
    'entries': 'รายชื่อรายนัด', 'confirmed': 'ลงเล่นยืนยัน',
    'starter': 'ตัวจริง', 'sub': 'สำรองลงเล่น', 'played': 'ลงเล่นไม่ทราบบทบาท',
    'unused': 'ยืนยันไม่ได้ลงเล่น', 'bench': 'สำรองไม่ยืนยันลงเล่น',
    'listed': 'มีชื่อไม่ทราบบทบาท', 'otherRole': 'สถานะอื่น',
}
CLUB = {
    'players': 'นักเตะ', 'withPlayed': 'นักเตะที่ยืนยันลงเล่น',
    'withoutPlayed': 'นักเตะที่ยังไม่ยืนยันลงเล่น', 'matches': 'นัดที่มีรายชื่อ',
    **COUNTS, 'rows': 'แถวบัญชีฤดูกาล', **STATES,
    'shortWithOtherClub': 'ต่ำกว่ายอดและลงทีมอื่นในฤดูกาลเดียวกัน',
    'targets': 'มีตัวเลขสรุป', 'expected': 'ยอดสรุปรวมเฉพาะที่ระบุ',
    'observed': 'ลงเล่นยืนยันเฉพาะแถวที่มียอด', 'covered': 'ยืนยันไม่เกินยอดแต่ละแถว',
    'gap': 'ผลต่างเฉพาะแถวที่ต่ำกว่ายอด', 'coverage': 'ร้อยละยืนยันเทียบยอด',
}


def season(label):
    return re.sub(r'^(\d{4})-(\d{2})$', r'\1/\2', str(label or ''))


def same_year(label, year):
    return (label == year or
            (label[:4] == year[:4] and any(re.fullmatch('[0-9]{4}', s) for s in (label, year))))


def game_key(g):
    competition = g.get('feed') or CODES.get(str(g['id']).split('/')[0]) or g.get('league') or ''
    return competition, season(g.get('season')) or g['day'][:4]


def checked_games(games, teams):
    ids, fixtures = set(), set()
    keys = []
    for g in games:
        identity = str(g['id'])
        if identity in ids:
            raise ValueError(f'duplicate match ID {identity}')
        ids.add(identity)
        if g['aId'] == g['bId'] or any(g[k] not in teams for k in ('aId', 'bId')):
            raise ValueError(f'invalid teams for match {identity}')
        # Same definition as scope() in the packet builder.
        fixture = (g['day'], g['aId'], g['bId'], tuple(g['score']))
        if fixture in fixtures:
            raise ValueError(f'duplicate fixture {fixture} at match {identity}')
        fixtures.add(fixture)
        keys.append(game_key(g))
    return keys


def status(roster, apps, confirmed):
    if not roster:
        return 'extra'
    if apps is None:
        return 'unknown'
    if confirmed > apps:
        return 'excess'
    if not apps:
        return 'zero'
    if not confirmed:
        return 'missing'
    return 'complete' if confirmed == apps else 'partial'


def packet(folder, name, generation=None):
    with gzip.open(folder / f'football-{name}.json.gz') as src:
        doc = json.load(src)
    if generation is not None and doc.get('generation') != generation:
        raise ValueError(f'wrong generation for football-{name}')
    return doc


def bucket(pid, count):
    # Same stable ASCII ID partition as stage-football-career.py.
    result = 0
    for c in pid:
        result = (result * 31 + ord(c)) % count
    return result


def load_history(folder, index):
    packets = index.get('packets')
    if not packets or packets.get('legacy') is True:
        return packet(folder, 'games')
    count, generation = packets.get('count'), packets.get('generation')
    if type(count) is not int or count < 1 or not isinstance(generation, str) or not generation:
        raise ValueError('invalid player packet manifest')
    games = packet(folder, 'fixtures', generation)['games']

    def batches():
        # Read only the player projection. The sheet projection repeats the same entries.
        for i in range(count):
            logs = packet(folder, f'player-{i}', generation)['logs']
            if any(bucket(pid, count) != i for pid in logs):
                raise ValueError(f'player ID in wrong packet football-player-{i}')
            yield logs

    return {'games': games, 'batches': batches()}


def player_logs(people, history):
    remaining = set(people)
    batches = history['batches'] if 'batches' in history else (history['logs'],)
    for batch in batches:
        for pid, logs in batch.items():
            if pid not in people:
                raise ValueError(f'unknown player {pid}')
            if pid not in remaining:
                raise ValueError(f'duplicate player packet {pid}')
            remaining.remove(pid)
            yield pid, logs
    for pid in remaining:
        yield pid, ()


def audit(index, history, keep_players=True, watch=None):
    people, teams, totals = (index[k] for k in ('people', 'teams', 'totals'))
    games = history['games']
    keys = checked_games(games, teams)
    orphans = totals.keys() - people.keys()
    if orphans:
        raise ValueError(f'unknown player {min(orphans)}')
    rows = []
    clubs = defaultdict(Counter)
    matches = defaultdict(set)
    sides, played_games = set(), set()
    result = Counter(dict.fromkeys(
        [*CLUB, 'playersWithPlayed', 'playersWithoutPlayed', 'playersWithSheets', 'playersWithoutSheets',
         'undated', 'rowsWithSheets', 'positiveTargets', 'shortEqualsCombined'], 0))
    for pid, logs in player_logs(people, history):
        person = people[pid]
        summaries = {}
        groups = defaultdict(Counter)
        for tid, label, feed, _, _, stats, *_ in totals.get(pid, []):
            key = feed, season(label), tid
            if tid not in teams:
                raise ValueError(f'unknown roster team {pid} {key}')
            if key in summaries:
                raise ValueError(f'duplicate season row {pid} {key}')
            value = (stats or {}).get('apps')
            summaries[key] = value if type(value) is int and value >= 0 else None
            groups[key] = Counter()

        seen = set()
        played = 0
        for idx, side, stats in logs:
            if type(idx) is not int or not 0 <= idx < len(games) or type(side) is not int or side not in (0, 1):
                raise ValueError(f'invalid sheet reference {pid} {idx} {side}')
            if idx in seen:
                raise ValueError(f'duplicate player in match {pid} {games[idx]["id"]}')
            seen.add(idx)
            sides.add((idx, side))
            tid = games[idx]['bId' if side else 'aId']
            feed, year = keys[idx]
            year = next((y for f, y, t in summaries
                         if t == tid and f == feed and y and same_year(y, year)), year)
            key = feed, year, tid
            matches[key].add(idx)
            counts = groups[key]
            role = stats.get('role')
            counts[role if role in ROLES else 'otherRole'] += 1
            counts['entries'] += 1
            if role in PLAYED:
                played_games.add(idx)
                counts['confirmed'] += 1
                played += 1

        if 'played' in person and person['played'] != played:
            raise ValueError(f'played count disagrees for player {pid}: {played} vs {person["played"]}')
        result['playersWithPlayed' if played else 'playersWithoutPlayed'] += 1
        result['playersWithSheets' if seen else 'playersWithoutSheets'] += 1
        for key, counts in groups.items():
            feed, year, tid = key
            apps = summaries.get(key)
            confirmed = counts['confirmed']
            state = status(key in summaries, apps, confirmed)
            # Diagnostic only. Matching another team's sheet never fills this team's gap.
            other = sum(c['confirmed'] for (f, y, t), c in groups.items()
                        if t != tid and f and f == feed and y and year and same_year(y, year))
            counts[state] = 1
            counts['players'] = 1
            counts['withPlayed' if confirmed else 'withoutPlayed'] = 1
            if key in summaries:
                counts['rows'] = 1
                if not year:
                    counts['undated'] = 1
                if counts['entries']:
                    counts['rowsWithSheets'] = 1
            if apps is not None:
                counts['targets'] = 1
                counts['positiveTargets'] = int(apps > 0)
                counts['expected'] = apps
                counts['observed'] = confirmed
                counts['covered'] = min(apps, confirmed)
                counts['gap'] = max(0, apps - confirmed)
                if confirmed < apps and other:
                    counts['shortWithOtherClub'] = 1
                    if confirmed + other == apps:
                        counts['shortEqualsCombined'] = 1
            clubs[key].update(counts)
            result.update(counts)
            if keep_players or (watch is not None and (key, pid) in watch):
                rows.append((key, pid, state, apps, other, counts))

    for key, club in clubs.items():
        club['matches'] = len(matches.get(key, ()))
    with_sheets = {i for i, _ in sides}
    result.update({
        'profiles': len(people), 'teams': len(teams), 'matches': len(games),
        'teamSheets': len(sides), 'matchesWithSheets': len(with_sheets),
        'matchesWithPlayed': len(played_games),
        'teamsWithSheets': len({t for _, _, t in matches}),
        'competitionsWithSheets': len({f for f, _, _ in matches if f}),
        'competitions': len({f for f, _ in keys if f}),
        'clubGroups': len(clubs),
    })
    result['seasonGroups'] = result.pop('players')
    result['seasonGroupsWithPlayed'] = result.pop('withPlayed')
    result['seasonGroupsWithoutPlayed'] = result.pop('withoutPlayed')
    years = Counter(g['day'][:4] for g in games)
    report = dict(result)
    report['matchesByYear'] = dict(sorted(years.items()))
    report['sheetMatchesByYear'] = dict(sorted(Counter(games[i]['day'][:4] for i in with_sheets).items()))
    report['coverage'] = percent(result)
    return report, clubs, rows


def percent(counts):
    return round(100 * counts['covered'] / counts['expected'], 2) if counts['expected'] else None


def group_name(index, key):
    feed, year, tid = key
    return [feed, year, tid, index['teams'][tid]['name']]


def club_rows(index, clubs):
    yield GROUP + list(CLUB.values())
    for key, c in sorted(clubs.items()):
        data = {**c, 'coverage': percent(c)}
        if not c['targets']:
            for field in ('expected', 'observed', 'covered', 'gap'):
                data[field] = None
        yield group_name(index, key) + [data.get(k, 0) for k in CLUB]


def player_rows(index, rows):
    yield GROUP + ['รหัสนักเตะ', 'นักเตะ', 'สถานะ', 'ยอดลงเล่นฤดูกาล', 'ลงทีมอื่นในรายการและฤดูกาลนี้',
                   *COUNTS.values()]
    for key, pid, state, apps, other, c in sorted(rows):
        yield (group_name(index, key) + [pid, index['people'][pid]['name'], STATES[state], apps, other]
               + [c[k] for k in COUNTS])


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def export(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as output:
        csv.writer(output).writerows([safe(cell) for cell in row] for row in rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('public', type=Path)
    parser.add_argument('--csv', type=Path, help='Thai CSV by competition, season and club')
    parser.add_argument('--players', type=Path, help='Thai CSV by player within each group')
    args = parser.parse_args(argv)
    if args.csv and args.players and args.csv.resolve() == args.players.resolve():
        parser.error('--csv and --players must be different files')
    folder = args.public / 'center/data/athletes'
    if any(p and p.resolve().parent == folder.resolve() and p.resolve().match('football-*.json.gz')
           for p in (args.csv, args.players)):
        parser.error('CSV output must not overwrite staged packets')
    index = packet(folder, 'index')
    report, clubs, rows = audit(index, load_history(folder, index), keep_players=bool(args.players))
    if args.csv:
        export(args.csv, club_rows(index, clubs))
    if args.players:
        export(args.players, player_rows(index, rows))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
