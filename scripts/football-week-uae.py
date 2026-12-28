"""Official UAEFA U21 cup group records, with same-age league fallback."""
import datetime as dt
import json
import re
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Dubai')
BASE = 'https://www.uaefa.ae/api/'
CUP = BASE+'standings?lang=en&competition_id=2583'
LEAGUE = BASE+'standings?lang=en&competition_id=2582'
MATCHES = BASE+'matches?lang=en&competition_id=2583'
CUP_NAME = 'Emirates Cup 21 Years'
LEAGUE_NAME = '21 Years League'
CLUBS = {
    'Al Wasl SC U21': ('2', 'Al Wasl'),
    'Baniyas SC U21': ('5', 'Baniyas'),
    'Al Jazira SC U21': ('9', 'Al Jazira'),
    'Al Dhaid U21': ('24', 'Al Dhaid'),
    'Emirates Club U21': ('16', 'Emirates'),
    'Al Fujairah U21': ('15', 'Fujairah'),
    'Shabab Al Ahli Dubai U21': ('6', 'Shabab Al Ahli Dubai'),
    'Al Urooba U21': ('13', 'Al Orooba'),
}
GROUPS = {
    '8567': ('Group Stage - First Group', {'2', '24', '619', '521'}),
    '8568': ('Group Stage - Second Group', {'6', '15', '19'}),
    '8871': ('Group Stage - Group C', {'16', '13', '615'}),
    '8872': ('Group Stage - Group D', {'9', '5', '3'}),
}
REVIEWED = {pair[0] for pair in CLUBS.values()}
ALL = set.union(*(v[1] for v in GROUPS.values()))


def valid(condition):
    if not condition:
        raise ValueError('Unverified UAE U21 publication')


def jobs(row, now):
    if (row.get('provider') == 'MoviOdds' and row.get('competition') == 'UAE U21 Cup'
            and row.get('gender') == '' and row.get('country') == '' and row.get('a') != row.get('b')
            and all(row.get(k) in CLUBS and not row.get(k+'Id') for k in ('a', 'b'))
            and dt.date(2026, 7, 1) <= now.date() < dt.date(2027, 7, 1)
            and '2026-07-01' <= str(row.get('date')) < '2027-07-01'):
        return {MATCHES: False, CUP: False, LEAGUE: False}
    return {}


def fixtures(data):
    competition, = data['matches']
    valid(data['active_season'] == '59' and competition['attributes'] == {
        'competition_id': '2583', 'competition': CUP_NAME})
    games, seen = [], set()
    for item in competition['items']:
        valid(item['competition_id'] == '2583' and item['competition'] == CUP_NAME)
        if item['stage'] == 'Group Stage':
            continue
        stamp = dt.datetime.strptime(item['time'], '%Y-%m-%d %I:%M %p').replace(tzinfo=TZ)
        sides = [(item['club1_id'], item['club1']), (item['club2_ld'], item['club2'])]
        if not all(side in CLUBS.values() for side in sides):
            continue
        valid(dt.date(2026, 7, 1) <= stamp.date() < dt.date(2027, 7, 1)
              and sides[0] != sides[1] and item['match_id'] not in seen)
        seen.add(item['match_id'])
        games.append([sides[0][0], sides[1][0], stamp.isoformat()])
    valid(games)
    return games


def number(value):
    valid(isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,3}', value))
    return int(value)


def standings(data, url, checked):
    cup = url == CUP
    league = CUP_NAME if cup else LEAGUE_NAME
    groups = GROUPS if cup else {'8564': ('One Stage - One Group', ALL | {'424'})}
    rows, seen = [], set()
    for group in data['standings']:
        meta = group['@attributes']
        valid(meta['competition'] == league and meta['competition_id'] == ('2583' if cup else '2582'))
        group_id = meta['group_id']
        if group_id not in groups:
            continue  # Knockout pairings have ord=-1. They are not a ranking.
        scope, ids = groups[group_id]
        valid(group_id not in seen and meta['round_id'] == ('4722' if cup else '4719')
              and meta['name'] == scope and {r['club_id'] for r in group['r']} == ids
              and len(group['r']) == len(ids))
        seen.add(group_id)
        net, diff, draws, last = 0, 0, 0, None
        for i, r in enumerate(group['r'], 1):
            rank, p, w, d, losses, gf, ga, gd, pts = (number(r[k]) for k in
                ('ord', 'p', 'w', 'd', 'l', 'f', 'a', 'gd', 'pts'))
            valid(i == rank and min(w, d, losses, gf, ga) >= 0 and p == w+d+losses
                  and gf-ga == gd and pts == 3*w+d and (last is None or pts <= last))
            if cup:
                # Group C had one inactive club. Verify every active side
                # completed its single round robin before taking its rank.
                active = ids-{'615'}
                valid(p == (len(active)-1 if r['club_id'] in active else 0))
            net += w-losses
            diff += gd
            draws += d
            last = pts
            if r['club_id'] not in REVIEWED:
                continue
            valid((r['club_id'], r['club']) in CLUBS.values() and p > 0)
            rows.append(dict(teamId=r['club_id'], name=r['club'], rank=rank, played=p, wins=w, draws=d,
                             losses=losses, seasonYear=2026, season='2026/2027', scope=scope,
                             league=league, provider='UAEFA', source=url, checkedAt=checked,
                             attribution='United Arab Emirates Football Association'))
        valid(net == diff == 0 and draws % 2 == 0)
    valid(seen == set(groups) and len(rows) == len(CLUBS))
    return rows


def parse(raw, url, checked, now):
    try:
        valid(url in (MATCHES, CUP, LEAGUE) and isinstance(raw, bytes) and len(raw) < 2_000_000)
        stamp = dt.datetime.fromisoformat(checked)
        valid(dt.timedelta() <= now-stamp < dt.timedelta(days=1)
              and dt.date(2026, 7, 1) <= stamp.astimezone(TZ).date() < dt.date(2027, 7, 1))
        data = json.loads(raw)
        valid(data['error'] is False)
        if url == MATCHES:
            return dict(checkedAt=checked, games=fixtures(data))
        return dict(checkedAt=checked, rows=standings(data, url, checked))
    except (IndexError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        raise ValueError('Invalid UAEFA publication') from exc


def lookup(row, tables, now):
    if not jobs(row, now):
        return
    try:
        start = dt.datetime.fromisoformat(row['start'])
        if not start.tzinfo:
            return
    except (KeyError, ValueError, TypeError):
        return
    pair = [CLUBS[row[s]][0] for s in ('a', 'b')]
    expected = pair+[start.astimezone(TZ).isoformat()]
    if tables.get(MATCHES, {}).get('games', []).count(expected) != 1:
        return
    # Pick one competition for both teams. Group names remain side-specific.
    for url in (CUP, LEAGUE):
        rows = tables.get(url, {}).get('rows', [])
        matches = [[v for v in rows if v.get('teamId') == club and v.get('source') == url
                    and v.get('seasonYear') == 2026] for club in pair]
        if all(len(v) == 1 for v in matches):
            return dict(standings=[dict(v[0]) for v in matches], previous=[None, None])
