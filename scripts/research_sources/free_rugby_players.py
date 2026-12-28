"""VigArchive rugby union player facts for Sport Research (Python 3.11+)."""
import argparse
import contextlib
import csv
import gzip
import io
import json
from pathlib import Path
import zipfile

KEYS = ('tries', 'points', 'tackles', 'runs', 'metres', 'try_assists', 'missed_tackles')
SIDES = {'home': 0, 'away': 1}
OUTPUT = 'research-rugby-players.json.gz'
SOURCE = 'https://www.kaggle.com/datasets/archangel0x01/rugby-results-closing-odds-and-match-stats/versions/4'


def records(z, name):
    if z.getinfo(name+'.csv').file_size > 95_000_000:
        raise ValueError('oversized rugby table')
    with z.open(name+'.csv') as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def number(x):
    return int(x) if x and x.isascii() and x.isdigit() and len(x) <= 4 else None


def store_unique(table, key, value):
    table[key] = value if key not in table else None


def player(r, team, score):
    # "runs" is documented as carries by this source. Early matches with no
    # coverage of ball movement or defence can contain whole sides of zeroes.
    stats = [number(r[k]) for k in KEYS]
    for i in (2, 3, 4, 6):
        if not team.get(KEYS[i]):
            stats[i] = None
    if not team.get('tries') and score >= 5 and not stats[0]:
        stats[0] = None
    if not team.get('runs') and not stats[5]:
        stats[5] = None
    if (stats[1] is not None and stats[1] > score or
            stats[0] is not None and 5*stats[0] > score):
        return None
    if not any(n is not None for n in stats):
        return None
    evidence = ('passes', 'offload', 'clean_breaks', 'defenders_beaten', 'lineouts_won',
                'mauls_won', 'rucks_won', 'kicks_from_hand', 'penalties_conceded',
                'yellow_cards', 'red_cards', 'turnovers_conceded')
    if not any(stats) and r['starter'] != 'True' and not any(number(r.get(k)) for k in evidence):
        return None
    return [r['player_id'], r['player_name'], *stats]


def extract(z):
    games, lineup, teams = {}, {}, {}
    for r in records(z, 'games'):
        if r['sport'] != 'union' or r['has_match_stats'] != 'True' or r['has_lineup'] != 'True':
            continue
        scores = tuple(number(r[k+'_score']) for k in SIDES)
        if None in scores or r['home_team'] == r['away_team'] or not r['game_id'].isdigit():
            continue
        store_unique(games, r['game_id'], (r['date'], (r['home_team'], r['away_team']), scores))
    for r in records(z, 'team_match_stats'):
        k = r['game_id'], r['side']
        if games.get(k[0]) and k[1] in SIDES:
            store_unique(teams, k, {v: number(r[v]) for v in KEYS if v in r})
    for r in records(z, 'lineups'):
        key = r['game_id'], r['player_id']
        match = games.get(key[0])
        side = SIDES.get(r['side'])
        if match and side is not None and key[1] and r['player_name']:
            valid = match[1][side] == r['team'] and len(r['player_name']) <= 128
            store_unique(lineup, key, (side, r['player_name']) if valid else None)
    groups = {}
    # Player IDs are unique within the game, even across opposing sides.
    for r in records(z, 'player_match_stats'):
        mid, uid = r['game_id'], r['player_id']
        side = SIDES.get(r['side'])
        team = teams.get((mid, r['side']))
        if not team or side is None or lineup.get((mid, uid)) != (side, r['player_name']):
            continue
        a, b = groups.setdefault(mid, ({}, {}))
        store_unique((a, b)[side], uid, player(r, team, games[mid][2][side]))
    del lineup
    rows = {}
    for mid, pair in groups.items():
        sides = []
        for i, records_by_id in enumerate(pair):
            entries = [v for v in records_by_id.values() if v]
            if sum((p[3] or 0) for p in entries) > games[mid][2][i]:
                entries = []
            sides.append(sorted(entries, key=lambda p: p[0]))
        if all(sides):
            rows['vig-rugby-'+mid] = sides
    return rows


def save(zip_or_path, outdir):
    manager = contextlib.nullcontext(zip_or_path) if isinstance(zip_or_path, zipfile.ZipFile) else zipfile.ZipFile(zip_or_path)
    with manager as z:
        rows = extract(z)
    if not rows:
        raise ValueError('no verified rugby players')
    def encode(values, mode):
        data = dict(schema=1, source=SOURCE, selection=mode, columns=['playerId','name',*KEYS], rows=values)
        return gzip.compress(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode(), compresslevel=6, mtime=0)
    raw = encode(rows, 'verified')
    if len(raw) > 15_000_000:
        raise ValueError('unexpected rugby file size, keeping the current version')
    target = Path(outdir)/OUTPUT
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.tmp')
    tmp.write_bytes(raw)
    tmp.replace(target)
    print('Rugby players', len(rows), sum(len(t) for sides in rows.values() for t in sides), len(raw), flush=True)
    return target


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--zip', type=Path, required=True)
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    save(args.zip, args.out)
