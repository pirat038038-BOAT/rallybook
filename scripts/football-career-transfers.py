"""Match the frozen CC0 archive to ESPN soccer rosters. Never infer a fee from a market value."""
import argparse
from collections import defaultdict
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/football-profiles'
DATASET = 'davidcariboo/player-scores'
VERSION = 679
AS_OF = '2026-07-06'
SOURCE = f'https://www.kaggle.com/datasets/{DATASET}/versions/{VERSION}'
CHECKS = {
    'games': 'c24da068cc7444e1e345c274d8d2320226cafc02186a17de2cf766eccb8ae79b',
    'clubs': '26dc6113d8206246145add2c7a318a657b3995fccdb0c9004d65ca6ae5e5968b',
    'appearances': 'c4ba5327f9005e4a9914c0f78c3b07132ef2cf1a4babda379bbf54ffd207ebec',
    'players': 'b94216cf2ff8777b5eddd4fd91402c19e757b366fbdeb4f4437580c302ff2d66',
    'transfers': '5331311c6ec68c2c7a9c22979aff7d6f6fd2cefd96201d1bcfb35998a9d244ae',
}

# Spelling differences checked manually against both publications, including
# birth date, citizenship, and club history. Keys cannot apply to another player.
ALIASES = {
    '196876': ('105470', 'Alisson Becker', 'Alisson'),
    '226177': ('338070', 'Kostas Tsimikas', 'Konstantinos Tsimikas'),
    '414255': ('1414663', 'Talla Ndiaye', 'Mor Talla Ndiaye'),
    '390975': ('1237740', 'Andre Annous', 'Andre Harriman-Annous'),
    '387655': ('1060087', 'Charalambos Kostoulas', 'Charalampos Kostoulas'),
    '415281': ('1323654', 'Malcom Dacosta', 'Malcom Dacosta González'),
    '243578': ('990997', 'Jenson Arron Jones', 'Jenson Jones'),
    '282645': ('503686', 'Danny Ballard', 'Dan Ballard'),
    '387460': ('1079078', 'Tymur Tutierov', 'Timur Tuterov'),
    '302162': ('748319', 'Charly Alcaraz', 'Carlos Alcaraz'),
    '104943': ('234803', 'Andy Robertson', 'Andrew Robertson'),
    '299911': ('537860', 'Mykhailo Mudryk', 'Mykhaylo Mudryk'),
    '304470': ('743591', 'Sávio', 'Savinho'),
    '168531': ('138927', 'Dani Carvajal', 'Daniel Carvajal'),
    '248699': ('318470', 'Matvei Safonov', 'Matvey Safonov'),
    '405585': ('1118495', 'David Daiber', 'David Santos Daiber'),
}


def fetch(name, directory):
    # Stream the large appearances table. Nothing is written before verifying
    # every input file against the pinned publication.
    if directory:
        path = directory / f'{name}.csv'
        source = path.open('rb') if path.exists() else gzip.open(path.with_suffix('.csv.gz'), 'rb')
    else:
        url = f'https://www.kaggle.com/api/v1/datasets/download/{DATASET}/{name}.csv?datasetVersionNumber={VERSION}'
        source = urlopen(Request(url, headers={'User-Agent': 'Rallybook/1.0'}), timeout=90)
    digest = hashlib.sha256()

    def lines():
        total = 0
        for raw in source:
            total += len(raw)
            if total > 200_000_000:
                raise ValueError('Unexpectedly large archive')
            digest.update(raw)
            yield raw.decode('utf-8')

    with source:
        yield from csv.DictReader(lines())
    if digest.hexdigest() != CHECKS[name]:
        raise ValueError(f'{name}.csv must be the verified version {VERSION}')


def read(file):
    with gzip.open(file) as f:
        return json.load(f)


def espn():
    for key, (_, _, people) in read(ROOT / 'data/athletes/rosters.json.gz').items():
        if key.startswith('soccer/') and '.w.' not in key:
            for row in people:
                yield row[:4]
    for key, team in read(ROOT / 'dist/football-rosters.json.gz')['teams'].items():
        if key.startswith('soccer/') and '.w.' not in key:
            for p in team['players']:
                yield p['id'], p['displayName'], (p.get('dateOfBirth') or '')[:10], p.get('nationality')
    for key, team in read(BASE / 'rosters.json.gz').items():
        if '.w.' not in key:
            for pid, row in team['players'].items():
                yield pid, row[0], row[1], row[2]


def normal(s):
    cleaned = (s or '').casefold().translate(str.maketrans('øłđıð', 'oldid'))
    return ''.join(c for c in unicodedata.normalize('NFKD', cleaned) if c.isalnum())


def valid_day(s):
    try:
        return bool(s and date.fromisoformat(s).isoformat() == s and '1900-01-01' <= s <= AS_OF)
    except ValueError:
        return False


def integer(s):
    return int(s) if str(s).isdigit() else None


def euro(s):
    try:
        amount = Decimal(s)
        if amount.is_finite() and 0 <= amount <= 1_000_000_000 and amount == int(amount):
            return int(amount)
    except (InvalidOperation, TypeError):
        pass
    return None


def matching_ids(rosters, people):
    variants = defaultdict(set)
    for unique, name, dob, nation in rosters:
        if str(unique).isdigit() and int(unique):
            variants[str(unique)].add((normal(name), dob, normal(nation)))
    same_day = defaultdict(list)
    for person in people:
        dob = person['date_of_birth'][:10]
        if valid_day(dob):
            same_day[dob].append(person)
    chosen = {}
    used = defaultdict(list)
    for unique, variants_for_id in variants.items():
        identities = {(name, dob) for name, dob, _ in variants_for_id}
        if len(identities) != 1:
            continue
        name, dob = next(iter(identities))
        if not name or not valid_day(dob):
            continue
        nations = {n for _, _, n in variants_for_id if n}
        candidates = []
        for p in same_day[dob]:
            if not integer(p['player_id']):
                continue
            target = normal(p['name'])
            country_ok = normal(p['country_of_citizenship']) in nations
            exact = target == name and (country_ok or len(name) >= 7 and len(p['name'].split()) > 1)
            alias = ALIASES.get(unique)
            if exact or (alias and country_ok and alias[0] == p['player_id'] and
                         name == normal(alias[1]) and target == normal(alias[2])):
                candidates.append((p, 'name-dob' if exact else 'verified-alias-dob'))
        if len(candidates) == 1:
            chosen[unique] = candidates[0]
            used[candidates[0][0]['player_id']].append(unique)
    return {uid: x for uid, x in chosen.items() if len(used[x[0]['player_id']]) == 1}


def public_profile(p, match):
    i = p['player_id']
    url = p['url']
    image = p['image_url']
    return {
        'tmId': i, 'name': p['name'], 'dob': p['date_of_birth'][:10], 'match': match,
        'foot': p['foot'] if p['foot'] in ('left', 'right', 'both') else None,
        'cityOfBirth': p['city_of_birth'].strip() or None, 'countryOfBirth': p['country_of_birth'].strip() or None,
        'position': (p['sub_position'] or p['position']) if (p['sub_position'] or p['position']) != 'Missing' else None,
        'heightCm': integer(p['height_in_cm']) if 130 <= (integer(p['height_in_cm']) or 0) <= 230 else None,
        'caps': integer(p['international_caps']), 'internationalGoals': integer(p['international_goals']),
        'url': url if re.fullmatch(r'https://www\.transfermarkt\.co\.uk/[-\w]+/profil/spieler/'+i, url) else None,
        'photo': image if re.fullmatch(r'https://img\.a\.transfermarkt\.technology/portrait/header/'+i+r'[-\w.]+(?:\?lm=\d+)?', image) else None,
        'transfers': [],
    }


def attach_transfers(players, records):
    index = {p['tmId']: p for p in players.values()}
    moves = defaultdict(dict)
    memberships = defaultdict(set)
    for r in records:
        pid = r['player_id']
        day = r['transfer_date']
        if pid not in index or not valid_day(day) or day <= index[pid]['dob']:
            continue
        left, right = r['from_club_id'], r['to_club_id']
        old, new = r['from_club_name'].strip(), r['to_club_name'].strip()
        if not integer(left) or not integer(right) or left == right or not old or not new:
            continue
        memberships[pid].update((left, right))
        key = (day, left, right)
        move = {'date': day, 'from': old, 'to': new, 'feeEur': euro(r['transfer_fee'])}
        prev = moves[pid].setdefault(key, move)
        if prev != move:
            moves[pid][key] = None
    for pid, by_date in moves.items():
        index[pid]['transfers'] = sorted((r for r in by_date.values() if r), key=lambda r: r['date'], reverse=True)
    return memberships


def season_year(row):
    # This edition marks Aug 2023–Aug 2024 EFL Cup games with the preceding
    # season. Do not shift other competitions (notably July 2020 postponements).
    day = date.fromisoformat(row['date'])
    if row['competition_id'] == 'CGB':
        return day.year - int(day.month < 7)
    value = int(row['season'])
    return value if day.year - value in (0, 1, 2) else None


def attach_seasons(players, clubs, games, appearances, memberships):
    # The source's player_current_club_id is unsuitable for historical joins.
    index = {p['tmId']: p for p in players.values()}
    names = {row['club_id']: row['name'].strip() for row in clubs}
    matches = {}
    for g in games:
        if g['competition_type'] == 'national_team_competition' or not valid_day(g['date']):
            continue
        if not g['season'].isdigit() or not g['home_club_goals'].isdigit() or not g['away_club_goals'].isdigit():
            continue
        if g['game_id'] in matches:
            raise ValueError('Ambiguous game ID')
        sides = {}
        for side in ('home', 'away'):
            club = g[f'{side}_club_id']
            title = names.get(club) or g[f'{side}_club_name'].strip()
            if club and title:
                sides[club] = title
        season = season_year(g)
        if season is not None:
            matches[g['game_id']] = (season, g['date'], g['competition_id'], sides)

    stats = defaultdict(dict)
    seen = set()
    for r in appearances:
        pid = r['player_id']
        match = matches.get(r['game_id'])
        if not match or pid not in index:
            continue
        season, day, competition, sides = match
        club = r['player_club_id']
        if day != r['date'] or competition != r['competition_id'] or club not in sides:
            continue
        # Exclude contradictory rows (e.g. a 2018 debut attributed to the
        # opposing team). No club is assigned from contemporary squad data.
        if club not in memberships[pid]:
            continue
        if day <= index[pid]['dob']:
            continue
        key = r['game_id'], pid
        if key in seen:
            raise ValueError('Duplicate player appearance')
        seen.add(key)
        line = stats[pid].setdefault((season, club), [season, sides[club], 0, 0, 0, 0, 0, 0])
        line[2] += 1
        for i, field in enumerate(('goals', 'assists', 'minutes_played', 'yellow_cards', 'red_cards'), 3):
            value = integer(r[field])
            line[i] = line[i] + value if line[i] is not None and value is not None else None
    for pid, profile in index.items():
        profile['seasons'] = sorted(stats[pid].values(), key=lambda r: -r[0])


def build(directory=None):
    selected = matching_ids(espn(), fetch('players', directory))
    players = {uid: public_profile(*row) for uid, row in selected.items()}
    memberships = attach_transfers(players, fetch('transfers', directory))
    for p, _ in selected.values():
        if integer(p['current_club_id']):
            memberships[p['player_id']].add(p['current_club_id'])
    attach_seasons(players, fetch('clubs', directory), fetch('games', directory), fetch('appearances', directory), memberships)
    return {'schema': 1, 'asOf': AS_OF, 'source': SOURCE, 'players': players}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv-dir', type=Path, help='Directory with verified inputs, .csv or .csv.gz')
    args = parser.parse_args()
    doc = build(args.csv_dir)
    profiles = doc['players']
    total = sum(bool(p['transfers']) for p in profiles.values())
    if total < 1000:
        raise ValueError('Unexpectedly incomplete transfer archive')
    rows = [t for p in profiles.values() for t in p['transfers']]
    packed = gzip.compress(json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode(), mtime=0)
    BASE.mkdir(parents=True, exist_ok=True)
    (BASE / 'transfers.json.gz').write_bytes(packed)
    print(f"{len(profiles)} matched ESPN IDs, {total} with transfers, {len(rows)} moves, "
          f"{sum(bool(t['feeEur']) for t in rows)} positive reported fees, "
          f"{sum(t['feeEur'] == 0 for t in rows)} listed at zero")
