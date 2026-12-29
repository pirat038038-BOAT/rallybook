"""Build club and ground evidence by ESPN football ID. No network or name joins."""
import argparse
import gzip
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/football-profiles'
SOURCE = BASE / 'clubs-source.json.gz'
OUTPUT = BASE / 'clubs.json.gz'
HISTORY = ROOT / 'dist/sports-detail/football/history.json.gz'


def read(path):
    with gzip.open(path) as fh:
        return json.load(fh)


def https(url):
    if not isinstance(url, str) or re.search(r'[\s\\]', url):
        return False
    p = urlsplit(url)
    return bool(p.scheme == 'https' and p.hostname and '.' in p.hostname
                and not p.username and not p.password)


def check(clubs):
    # Reject invalid new imports before replacing the published version.
    for tid, row in clubs.items():
        def require(ok):
            if not ok:
                raise ValueError(f'Invalid football club evidence for {tid}')
        require(re.fullmatch('[1-9][0-9]*', tid) and row.get('name'))
        require(date.fromisoformat(row['checkedAt']).isoformat() == row['checkedAt'])
        if row.get('address') or row.get('website'):
            require(https(row.get('source')))
        if 'addressKind' in row or 'legalName' in row:
            require(row.get('addressKind') == 'registered' and row.get('address')
                    and isinstance(row.get('legalName'), str) and row['legalName'].strip())
        st = row['stadium']
        require(st.get('name') and https(st.get('source')))
        for obj in (row, st):
            for k, v in obj.items():
                if k.lower().endswith('source') or k == 'website':
                    require(https(v))
        if 'capacity' in st:
            require(type(st['capacity']) is int and 0 < st['capacity'] <= 300000)
        if 'lat' in st or 'lon' in st:
            for k, lim in [('lat', 90), ('lon', 180)]:
                require(type(st.get(k)) in (int, float) and -lim <= st[k] <= lim)
            require(st['lat'] != 0 or st['lon'] != 0)
        if st.get('observed'):
            require(st.get('matches', 0) >= 2 and 'address' not in row)
    return clubs


def observation(game):
    # Require a verified home role, domestic club league and completed game.
    # Do not infer a permanent stadium or postal address from a match.
    if (game.get('provider') != 'ESPN' or game.get('status') != 'completed'
            or game.get('sourceConflicts') or game.get('neutralSite')
            or not any(re.fullmatch(r'ESPN\|soccer/[a-z]{3}(?:\.w)?\.[1-5]\|\d{4}', key)
                       for key in game.get('tableKeys') or [] if isinstance(key, str))):
        return
    tid, away = game.get('aId'), game.get('bId')
    meta = game.get('matchMetadata') or {}
    event = str(meta.get('eventId') or '')
    if (not isinstance(tid, str) or not re.fullmatch('[1-9][0-9]*', tid)
            or not away or tid == away or not game.get('a')
            or not re.fullmatch('[1-9][0-9]*', event)
            or game.get('id') != 'espn-football-'+event
            or meta.get('provider') != 'ESPN' or meta.get('teamIds') != [tid, away]
            or meta.get('homeAwayVerified') is not True or meta.get('neutralSite')):
        return
    venue = meta.get('venue') or {}
    source = meta.get('source')
    key = tuple(str(venue.get(k) or '').strip() for k in ('name', 'city', 'country'))
    if (not all(key) or not https(source) or urlsplit(source).hostname not in ('www.espn.com','espn.com')
            or not re.search('/'+event+'(?:/|$)', urlsplit(source).path)):
        return
    try:
        day = date.fromisoformat(meta['checkedAt'][:10]).isoformat()
        matchday = date.fromisoformat(game['date']).isoformat()
    except (ValueError, KeyError, TypeError):
        return
    return tid, key, event, (matchday, day, source, game['a'])


def build(seeds, matches):
    clubs = dict(check(seeds))
    observed = defaultdict(lambda: defaultdict(dict))
    for match in matches:
        info = observation(match)
        if not info:
            continue
        tid, key, event, evidence = info
        if tid not in clubs:
            observed[tid][key][event] = evidence
    for tid, venues in observed.items():
        if len(venues) != 1:
            continue
        (name, city, country), games = next(iter(venues.items()))
        if len({row[0] for row in games.values()}) < 2:
            continue
        day, checked, source, team = max(games.values())
        ground = dict(name=name, city=city, country=country, source=source,
                      observed=True, matches=len(games), lastMatch=day)
        clubs[tid] = dict(name=team, checkedAt=checked, stadium=ground, source=source)
    return check(clubs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--history', type=Path, default=HISTORY)
    args = parser.parse_args()
    clubs = build(read(args.source), read(args.history)['matches'])
    packed = json.dumps(clubs, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    tmp = args.output.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(packed.encode(), mtime=0))
    tmp.replace(args.output)
    print(len(clubs), 'clubs', sum('address' in v for v in clubs.values()), 'club addresses',
          sum('website' in v for v in clubs.values()), 'websites',
          sum('lat' in v['stadium'] for v in clubs.values()), 'stadium pins',
          sum('address' in v['stadium'] for v in clubs.values()), 'stadium addresses',
          sum('capacity' in v['stadium'] for v in clubs.values()), 'capacities',
          sum(bool(v['stadium'].get('observed')) for v in clubs.values()), 'observed only')


if __name__ == '__main__':
    main()
