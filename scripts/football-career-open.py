"""CC0 match supplement. Only retain cross-confirmed appearances, never infer an XI."""
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
import argparse
import csv
import gzip
import hashlib
import json
import re
import runpy

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/football-profiles'
OUTPUT = BASE / 'open.json.gz'
TM = runpy.run_path(str(ROOT / 'scripts/football-career-transfers.py'))
SOURCE = TM['SOURCE']
AS_OF = TM['AS_OF']
MAX_PACKET = 6_000_000
HASH = '06af8b0fcffc675eb2dc6363f185caad0ffb6835d018004dcc9a0eb1c5a50145'
URL = 'https://www.transfermarkt.co.uk/'
read = TM['read']
FEEDS = {
    'GB1': ('eng.1', 'English Premier League'), 'FAC': ('eng.fa', 'FA Cup'),
    'CGB': ('eng.league_cup', 'English League Cup'), 'GBCS': ('eng.cs', 'Community Shield'),
    'ES1': ('esp.1', 'LaLiga'), 'CDR': ('esp.copa_del_rey', 'Copa del Rey'),
    'SUC': ('esp.super_cup', 'Supercopa de España'), 'IT1': ('ita.1', 'Serie A'),
    'CIT': ('ita.coppa_italia', 'Coppa Italia'), 'SCI': ('ita.super_cup', 'Supercoppa Italiana'),
    'L1': ('ger.1', 'Bundesliga'), 'DFB': ('ger.dfb_pokal', 'DFB-Pokal'),
    'DFL': ('ger.super_cup', 'German Super Cup'), 'FR1': ('fra.1', 'Ligue 1'),
    'FRCH': ('fra.super_cup', 'Trophée des Champions'),
    'CL': ('uefa.champions', 'UEFA Champions League'), 'CLQ': ('tm.CLQ', 'UEFA Champions League qualifying'),
    'EL': ('uefa.europa', 'UEFA Europa League'), 'ELQ': ('tm.ELQ', 'UEFA Europa League qualifying'),
    'UCOL': ('uefa.europa.conf', 'UEFA Conference League'), 'ECLQ': ('tm.ECLQ', 'UEFA Conference League qualifying'),
    'USC': ('uefa.super_cup', 'UEFA Super Cup'), 'KLUB': ('tm.KLUB', 'FIFA Club World Cup'),
    'NL1': ('ned.1', 'Eredivisie'), 'NLP': ('ned.knvb_beker', 'KNVB Beker'),
    'PO1': ('por.1', 'Liga Portugal'), 'POCP': ('tm.POCP', 'Taça da Liga'),
    'BE1': ('bel.1', 'Belgian Pro League'), 'SC1': ('sco.1', 'Scottish Premiership'),
    'SFA': ('sco.tennents', 'Scottish Cup'), 'TR1': ('tur.1', 'Süper Lig'),
    'GR1': ('gre.1', 'Super League Greece'), 'A1': ('aut.1', 'Austrian Bundesliga'),
    'DK1': ('den.1', 'Danish Superliga'), 'BRA1': ('bra.1', 'Brasileirão Série A'),
    'JAP1': ('jpn.1', 'J1 League'), 'NO1': ('nor.1', 'Eliteserien'), 'MLS1': ('usa.1', 'Major League Soccer'),
    'AUS1': ('aus.1', 'A-League Men'), 'SA1': ('ksa.1', 'Saudi Pro League'),
}
CALENDAR = {'JAP1', 'BRA1', 'NO1', 'MLS1', 'KLUB'}


def fetch(name, directory):
    """Read the same immutable publication as transfers, one file at a time."""
    if name != 'game_lineups':
        yield from TM['fetch'](name, directory)
        return
    if directory:
        path = directory / 'game_lineups.csv'
        f = path.open('rb') if path.is_file() else gzip.open(directory / 'game_lineups.csv.gz', 'rb')
    else:
        url = (f"https://www.kaggle.com/api/v1/datasets/download/{TM['DATASET']}/"
               f"game_lineups.csv?datasetVersionNumber={TM['VERSION']}")
        f = urlopen(Request(url, headers={'User-Agent': 'Rallybook/1.0'}), timeout=90)
    digest = hashlib.sha256()

    def lines():
        length = 0
        for raw in f:
            length += len(raw)
            if length > 416_000_000:
                raise ValueError('Unexpected lineup payload size')
            digest.update(raw)
            yield raw.decode('utf-8')

    with f:
        yield from csv.DictReader(lines())
    if digest.hexdigest() != HASH:
        raise ValueError('Unexpected lineup publication')


def strongest(counts, minimum):
    winners = counts.most_common(2)
    if not winners or winners[0][1] < minimum:
        return None
    if len(winners) > 1 and winners[1][1] * 3 > winners[0][1]:
        return None
    return winners[0][0]


def club_links(rosters, people, clubs):
    """A club is supported by many distinct ID-verified players, never a matching name alone."""
    by_name = defaultdict(set)
    for c in clubs:
        by_name[c['name'].strip()].add(c['club_id'])
    witnesses = defaultdict(set)
    same_season = defaultdict(set)
    labels = {}
    for key, team in sorted(rosters.items()):
        feed, tid, year = key.split('/')
        if '.w.' in feed or not tid.isdigit():
            continue
        labels[tid] = team['name']
        for pid, row in team['players'].items():
            person = people.get(pid)
            if not person or person['dob'] != row[1]:
                continue
            for season, name, *_ in person['seasons']:
                if season != min(2025, int(year)) or len(by_name[name]) != 1:
                    continue
                pair = (next(iter(by_name[name])), tid)
                witnesses[pair].add(pid)
                if season == int(year):
                    same_season[pair].add(pid)
    forward, reverse = defaultdict(Counter), defaultdict(Counter)
    for (tm, tid), group in witnesses.items():
        forward[tm][tid] = reverse[tid][tm] = len(group)
    result = {}
    for pair, group in witnesses.items():
        tm, tid = pair
        # For a roster from the year after publication require a stronger consensus.
        minimum = 6 if len(same_season[pair]) >= 6 else 10
        if tid == strongest(forward[tm], minimum) and tm == strongest(reverse[tid], minimum):
            result[tm] = [tid, labels[tid], len(group), len(same_season[pair])]
    return result


def accepted_games(rows, links):
    games = {}
    for g in rows:
        comp, gid = g['competition_id'], g['game_id']
        a, b = g['home_club_id'], g['away_club_id']
        if comp not in FEEDS or not gid.isdigit() or a not in links or b not in links or a == b:
            continue
        slug = g['url'].removeprefix(URL).partition('/')[0]
        if (not TM['valid_day'](g['date']) or not re.fullmatch(r'[a-z0-9_-]{1,150}', slug)
                or g['url'] != URL + slug + '/index/spielbericht/' + gid):
            continue
        scores = [g['home_club_goals'], g['away_club_goals']]
        if not all(s.isdigit() for s in scores) or g['aggregate'] != ':'.join(scores):
            continue
        year = TM['season_year'](g)
        if not year or gid in games:
            raise ValueError('Invalid or duplicate fixture')
        games[gid] = [int(gid), g['date'], comp, year, a, b, *map(int, scores), g['stadium'] or None,
                      g['referee'] or None, TM['integer'](g['attendance']), slug, []]
    return games


def link_appearances(games, by_tm, lineups, appearances):
    sheets = {}
    for r in lineups:
        gid, tm, club = r['game_id'], r['player_id'], r['club_id']
        g = games.get(gid)
        if not g or tm not in by_tm or g[1] != r['date'] or club not in (g[4], g[5]):
            continue
        role = {'starting_lineup': 1, 'substitutes': 0}.get(r['type'])
        if role is None:
            continue
        key = (gid, tm)
        shirt = TM['integer'](r['number'])
        sheets[key] = None if key in sheets else (int(club == g[5]), role, shirt)
    for r in appearances:
        gid, tm, club = r['game_id'], r['player_id'], r['player_club_id']
        record = sheets.get((gid, tm))
        if not record:
            continue
        g = games[gid]
        side, role, shirt = record
        if g[4+side] != club or g[1] != r['date'] or g[2] != r['competition_id'] or g[1] <= by_tm[tm][1]:
            continue
        fields = ('minutes_played', 'goals', 'assists', 'yellow_cards', 'red_cards')
        if (g[3], club) not in by_tm[tm][2]:
            continue
        if not all(r[k].isdigit() for k in fields):
            continue
        minutes, goals, assists, yellow, red = (int(r[k]) for k in fields)
        if not 1 <= minutes <= 130 or max(goals, assists) > g[6+side] or yellow > 2 or red > 1:
            continue
        g[-1].append([int(by_tm[tm][0]), side, role, minutes, goals, assists, yellow, red, shirt])


def safe_rows(g):
    if not g[-1] or len(g[-1]) != len({p[0] for p in g[-1]}):
        return False
    for side in (0, 1):
        players = [p for p in g[-1] if p[1] == side]
        if sum(p[2] for p in players) > 11 or sum(p[4] for p in players) > g[6+side]:
            return False
    return True


def build(load):
    snapshot = read(BASE/'transfers.json.gz')
    if snapshot['asOf'] != AS_OF or snapshot['source'] != SOURCE:
        raise ValueError('Wrong player publication')
    people = snapshot['players']
    labels = list(load('clubs'))
    identities = defaultdict(set)
    for c in labels:
        identities[c['name'].strip()].add(c['club_id'])
    by_tm = {p['tmId']: (pid, p['dob'], {(year, next(iter(identities[club]))) for year, club, *_ in p['seasons']
                                          if len(identities[club]) == 1})
             for pid, p in people.items()}
    if len(by_tm) != len(people):
        raise ValueError('Ambiguous athlete identities')
    clubs = club_links(read(BASE/'rosters.json.gz'), people, labels)
    games = accepted_games(load('games'), clubs)
    link_appearances(games, by_tm, load('game_lineups'), load('appearances'))
    events = sorted((g for g in games.values() if safe_rows(g)), key=lambda g: (g[1], g[0]))
    pids = {str(row[0]) for g in events for row in g[-1]}
    return dict(schema=1, source=SOURCE, asOf=AS_OF, clubs=clubs, games=events,
                ids={k: [people[k]['tmId'], people[k]['dob']] for k in sorted(pids)})


def publish(packet):
    body = gzip.compress(json.dumps(packet, separators=(',', ':'), ensure_ascii=False).encode(), compresslevel=6, mtime=0)
    if not 500 <= len(packet['games']) or len(body) > MAX_PACKET:
        raise ValueError(f"Refuse {len(packet['games'])} matches, {len(body)} bytes")
    OUTPUT.write_bytes(body)
    print('Open match archive', len(packet['games']), 'games', sum(len(g[-1]) for g in packet['games']),
          'participations', len(packet['ids']), 'people', len(body), 'bytes')


LOCAL_FEEDS = {'E0': 'eng.1', 'SP1': 'esp.1', 'D1': 'ger.1', 'F1': 'fra.1', 'I1': 'ita.1', 'FAC': 'eng.fa', 'SC0': 'sco.1'}


def same_season(left, right):
    def parts(value):
        match = re.fullmatch(r'(\d{4})(?:[-/](\d{2}|\d{4}))?', str(value))
        if not match:
            return None
        year, end = match.groups()
        if end and end not in (str(int(year)+1), str(int(year)+1)[-2:]):
            return None
        return year
    return bool(parts(left) and parts(left) == parts(right))


def matched_game(reg, window, incoming):
    """Return an existing row, 'new', or None for ambiguous/incompatible evidence."""
    if not window:
        return 'new'
    if len(window) != 1:
        return None
    gi = next(iter(window))
    old = reg.games[gi]
    feed = old.get('feed') or LOCAL_FEEDS.get(old['id'].partition('/')[0])
    if (feed == incoming['feed'] and same_season(old.get('season'), incoming['season'])
            and all(old[k] == incoming[k] for k in ('aId', 'bId', 'day', 'score'))):
        return gi
    return None


def stage_game(reg, row, clubs, eligible):
    gid, day, comp, year, home, away, ga, gb, ground, ref, attendance, slug, rows = row
    a, b = clubs[home][0], clubs[away][0]
    if a == b or a not in reg.teams or b not in reg.teams:
        return
    if not str(gid).isdigit() or not re.fullmatch(r'[a-z0-9_-]{1,150}', slug):
        raise ValueError('Invalid published fixture URL')
    source = f'{URL}{slug}/index/spielbericht/{gid}'
    feed, league = FEEDS[comp]
    season = str(year) if comp in CALENDAR else f'{year}/{(year+1)%100:02d}'
    players = []
    for uid, side, started, minutes, goals, assists, yellow, red, number in rows:
        pid = str(uid)
        if pid not in eligible:
            continue
        players.append(dict(id=pid, teamId=(a, b)[side], name=reg.people[pid]['name'],
                            role='starter' if started else 'sub', minutes=minutes,
                            goals=goals, assists=assists, yellow=yellow, red=red, jersey=number))
    return dict(id=f'tm-{gid}', day=day, sourceDay=True, feed=feed, league=league, season=season,
                aId=a, bId=b, a=reg.teams[a]['name'], b=reg.teams[b]['name'], score=[ga, gb],
                venue=ground, referee=ref, attendance=attendance, source=source,
                appearanceSource=source, players=players)


def apply(reg, packet=None, snapshot=None):
    """Load a bounded local publication into an already-populated registry, offline."""
    if packet is None:
        if not OUTPUT.exists():
            return Counter()
        packet = read(OUTPUT)
    if snapshot is None:
        snapshot = read(BASE/'transfers.json.gz')
    if packet['source'] != SOURCE or snapshot['source'] != SOURCE or packet['schema'] != 1:
        raise ValueError('Invalid open career publication')
    eligible = set()
    for pid, (tm, dob) in packet['ids'].items():
        p = snapshot['players'].get(pid)
        if (p and p['dob'] == dob and p['tmId'] == tm and pid in reg.people
                and reg.births.get(pid) == {dob}):
            eligible.add(pid)
    by_team = defaultdict(set)
    by_player = defaultdict(set)
    occupied = set()
    dates = []
    for gi, g in enumerate(reg.games):
        ordinal = date.fromisoformat(g['day']).toordinal()
        dates.append(ordinal)
        for tid in (g['aId'], g['bId']):
            by_team[tid, ordinal].add(gi)
    for pid, logs in reg.logs.items():
        for gi, side, _ in logs:
            occupied.add(gi)
            if pid in eligible:
                by_player[pid].add(dates[gi])

    counts = Counter()
    for row in packet['games']:
        gid = 'tm-'+str(row[0])
        if gid in reg.seen:
            continue
        g = stage_game(reg, row, packet['clubs'], eligible)
        if not g:
            continue
        a, b, day = g['aId'], g['bId'], g['day']
        when = date.fromisoformat(day).toordinal()
        # The archive records only a civil date. Existing Bangkok dates may
        # differ by one day. Never create a duplicate around midnight.
        days = (when-1, when, when+1)
        near = set()
        for t in (a, b):
            for d in days:
                near.update(by_team.get((t, d), ()))
        gi = matched_game(reg, near, g)
        if gi is None or gi in occupied:
            continue
        players = [p for p in g['players'] if by_player[p['id']].isdisjoint(days)]
        if not players:
            continue
        if gi == 'new':
            gi = len(reg.games)
            g['players'] = players
            reg.add(g)
            for t in (a, b):
                by_team[t, when].add(gi)
            counts['new'] += 1
        else:
            # This match has a score and no archived player rows at all.
            other = reg.games[gi]
            if not other.get('feed'):
                other['feed'] = g['feed']
            other['appearanceSource'] = g['source']
            other.setdefault('archiveIds', []).append(gid)
            reg.seen.add(gid)
            for p in players:
                pid, tid, name = p['id'], p['teamId'], p['name']
                reg.person(pid, name, tid)
                reg.appearance_names.setdefault((pid, tid), name)
                stats = {k: v for k, v in p.items() if k not in ('id', 'teamId', 'name') and v is not None}
                reg.logs[pid].append([gi, int(tid == b), stats])
            counts['merged'] += 1
        occupied.add(gi)
        for p in players:
            by_player[p['id']].add(when)
            counts[p['role']] += 1
            counts['goals'] += p['goals']
        counts['matches'] += 1
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh', action='store_true', help='Rebuild the pinned publication, up to four streamed files')
    parser.add_argument('--csv-dir', type=Path, help='Use locally downloaded CSVs or CSV.gz files')
    args = parser.parse_args()
    if args.refresh:
        if OUTPUT.exists() and read(OUTPUT)['asOf'] == AS_OF and not args.csv_dir:
            print('Pinned release already imported. No request needed.')
        else:
            publish(build(lambda k: fetch(k, args.csv_dir)))
    else:
        packet = read(OUTPUT)
        print('Publication', packet['asOf'], len(packet['games']), 'match records')
