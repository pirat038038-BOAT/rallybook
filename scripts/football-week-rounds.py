"""Bind explicit LiveScore matchdays to existing football fixtures. No I/O."""
from collections import Counter, defaultdict
import datetime as dt
import re
import unicodedata
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
BASIS = 'exact_livescore_league_teams_kickoff_ErnInf'
BINDING = ('provider', 'id', 'source', 'aId', 'bId', 'a', 'b', 'start', 'country', 'competition')
# Exact daily country and league -> LiveScore stage name and competition ID.
# No cup stages, venue-country exceptions or team aliases.
LEAGUES = {
    ('England', 'English Premier League'): ('Premier League', '65'),
    ('England', 'Premier League'): ('Premier League', '65'),
    ('England', 'England. Premier League'): ('Premier League', '65'),
    ('England', 'EFL Championship'): ('Championship', '70'),
    ('England', 'EFL League One'): ('League 1', '71'),
    ('England', 'EFL League Two'): ('League 2', '72'),
    ('England', 'National League'): ('National League', '123'),
    ('England', 'England. National League'): ('National League', '123'),
    ('England', 'England. National League North'): ('National League: North', '568'),
    ('England', 'England. National League South'): ('National League: South', '569'),
    ('England', 'England. Northern Premier League'): ('Northern Premier League', '571'),
    ('England', 'England. Southern Premier League. Central'): ('Southern League Premier: Central', '574'),
    ('England', 'England. Southern Premier League. South'): ('Southern League Premier: South', '573'),
    ('Scotland', 'SPFL Premiership'): ('Premiership', '69'),
    ('Scotland', 'SPFL Championship'): ('Championship', '769'),
    ('Scotland', 'SPFL League One'): ('League 1', '770'),
    ('Scotland', 'SPFL League Two'): ('League 2', None),
    ('Wales', 'Wales. Premier League'): ('JD Cymru Premier', '130'),
    ('Italy', 'Italian Serie B'): ('Serie B', '110'),
    ('Italy', 'Serie A'): ('Serie A', '77'),
    ('France', 'Ligue 1'): ('Ligue 1', '68'),
    ('Belgium', 'Belgian Pro League'): ('Belgian Pro League', '73'),
    ('Belgium', 'Belgium. Jupiler League'): ('Belgian Pro League', '73'),
    ('Portugal', 'Liga Portugal'): ('Primeira Liga', '79'),
    ('Australia', 'A-League Men'): ('A-League', '128'),
    ('Saudi Arabia', 'Saudi Pro League'): ('Saudi Professional League', '403'),
    ('Thailand', 'Thailand. Thai Premier League'): ('Thai League', None),
    ('Indonesia', 'Indonesia. Super League'): ('Super League', '1034'),
    ('India', 'Indian Football League'): ('Indian Football League', None),
}
CONFLICTS = ('conflict', 'sourceConflicts', 'roundConflict', 'genderConflict', 'countryConflict',
             'competitionConflict', 'kickoffConflict', 'timeConflict', 'mappingConflict',
             'supplemental', 'virtual', 'simulated', 'isVirtual', 'isSimulated')
EXCLUDED = re.compile(r'\b(?:tbd|tba|unknown|none|null|undefined|to be determined|to be announced|'
                      r'virtual|simulated|esports?|efootball|srl|u[- ]?\d{2}|under[- ]?\d{2}|youth|women)\b', re.I)


def source_url(day):
    return 'https://prod-public-api.livescore.com/v1/api/app/date/soccer/'+day.replace('-', '')+'/7?MD=1'


def number(value):
    return isinstance(value, str) and bool(re.fullmatch('[1-9][0-9]{0,18}', value))


def names(home, away):
    if not all(isinstance(n, str) and any(c.isalpha() for c in n) and not EXCLUDED.search(n)
               for n in (home, away)):
        return None
    pair = tuple(unicodedata.normalize('NFC', n.strip()).casefold() for n in (home, away))
    return pair if pair[0] != pair[1] else None


def instant(value):
    try:
        stamp = dt.datetime.fromisoformat(value)
        return stamp if stamp.tzinfo else None
    except (TypeError, ValueError):
        return None


def daily_key(row):
    country, league = row.get('country'), row.get('competition')
    if not isinstance(country, str) or not isinstance(league, str):
        return None
    mapping = LEAGUES.get((country, league))
    sides = names(row.get('a'), row.get('b'))
    start = instant(row.get('start'))
    if not mapping or not sides or not start or start.second or start.microsecond:
        return None
    try:
        local = start.astimezone(TZ)
    except OverflowError:
        return None
    if row.get('date') == local.date().isoformat() and row.get('time') == local.strftime('%H:%M'):
        return country, mapping[0], int(local.strftime('%Y%m%d%H%M%S')), sides


def safe(row):
    provider = row.get('provider')
    others = row.get('alsoReportedBy', [])
    if provider not in ('ESPN', 'Betapilive', 'AiScore', 'Scores24'):
        return False
    source, mid = row.get('source'), row.get('id')
    if not isinstance(source, str) or not source.startswith('https://') or not isinstance(mid, str):
        return False
    if provider == 'ESPN':
        event_id = mid.removeprefix('espn-football-')
        meta = row.get('matchMetadata', {})
        if (not number(event_id) or not re.fullmatch(r'https://www\.espn\.com/soccer/match/_/gameId/'
                +event_id+r'(?:/[^\s]*)?', source) or not isinstance(meta, dict)
                or meta.get('homeAwayVerified') is not True or meta.get('eventId') != event_id
                or meta.get('source') != source or meta.get('teamIds') != [row.get('aId'), row.get('bId')]
                or instant(meta.get('start')) != instant(row.get('start'))):
            return False
    return (re.fullmatch(provider.lower()+'-football-[a-zA-Z0-9_-]+', mid)
            and row.get('kickoffConfirmed') is True and row.get('sport', 'football') == 'football'
            and row.get('discipline') in (None, '', 'teams') and row.get('gender') in (None, '', 'men')
            and row.get('status') in ('scheduled', 'live', 'completed')
            and row.get('identityVerified') is not False and not any(row.get(k) for k in CONFLICTS)
            and all(isinstance(row.get(k), str) and re.fullmatch('[A-Za-z0-9_]+', row[k])
                    and row[k] != '0' and not EXCLUDED.search(row[k]) for k in ('aId', 'bId'))
            and row['aId'] != row['bId'] and isinstance(others, list)
            and all(isinstance(p, dict) and not p.get('mappingConflict') for p in others))


def valid_evidence(row, proof):
    """Preserve this one binding without trusting a new fixture provider."""
    key = daily_key(row)
    if not key or not safe(row) or not isinstance(proof, dict):
        return False
    country, league, kickoff, sides = key
    ids, teams = proof.get('sourceTeamIds'), proof.get('sourceTeams')
    n = proof.get('ErnInf')
    return (row.get('roundBasis') == proof.get('basis') == BASIS and proof.get('provider') == 'LiveScore'
            and proof.get('dailyBinding') == {k: row[k] for k in BINDING}
            and proof.get('source') == source_url(row['date']) and instant(proof.get('checkedAt')) is not None
            and proof.get('country') == country and proof.get('league') == league and proof.get('Esd') == kickoff
            and proof.get('competitionId') == LEAGUES[country, row['competition']][1]
            and number(proof.get('sourceMatchId')) and number(proof.get('stageId'))
            and isinstance(ids, list) and len(ids) == 2 and all(map(number, ids)) and ids[0] != ids[1]
            and isinstance(teams, list) and len(teams) == 2 and names(*teams) == sides
            and number(n) and int(n) <= 46 and row.get('round') == 'Matchweek '+n)


def event_teams(event):
    a, b = event.get('T1'), event.get('T2')
    if all(isinstance(t, list) and len(t) == 1 and isinstance(t[0], dict) for t in (a, b)):
        return a[0], b[0]


def apply(rows, doc, day, now):
    stats = dict(filled=0, eligible=0, ambiguous=0, sourceEvents=0, sourceValid=False)
    if not isinstance(doc, dict) or type(doc.get('Ts')) is not int or not isinstance(doc.get('Stages'), list):
        return stats
    try:
        stamp = dt.datetime.fromtimestamp(doc['Ts'], dt.timezone.utc)
        if not dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=24):
            return stats
    except (OSError, ValueError, TypeError, OverflowError):
        return stats
    stats['sourceValid'] = True
    events = defaultdict(list)
    event_ids = Counter()
    for stage in doc['Stages']:
        if not isinstance(stage, dict) or not isinstance(stage.get('Events'), list):
            continue
        for event in stage['Events']:
            if not isinstance(event, dict):
                continue
            stats['sourceEvents'] += 1
            event_ids[str(event.get('Eid'))] += 1
            teams = event_teams(event)
            if not teams or type(event.get('Esd')) is not int:
                continue
            key = (str(stage.get('Cnm')), str(stage.get('Snm')), event['Esd'], names(*(t.get('Nm') for t in teams)))
            events[key].append((stage, event, teams))

    # Count duplicates before checking round presence or eligibility on either side.
    rows = [r for r in rows if isinstance(r, dict)]
    ids = Counter(str(r.get('id')) for r in rows)
    keys = Counter(map(daily_key, rows))
    for row in rows:
        key = daily_key(row)
        evidence = row.get('fieldEvidence', {})
        checked = instant(row.get('checkedAt'))
        if (not key or row.get('date') != day or not safe(row) or not isinstance(evidence, dict)
                or not checked or checked > now
                or 'round' in evidence or row.get('round') not in ('', None) or row.get('roundBasis') not in ('', None)):
            continue
        stats['eligible'] += 1
        if not events.get(key):
            continue
        if ids[row['id']] != 1 or keys[key] != 1 or len(events[key]) != 1:
            stats['ambiguous'] += 1
            continue
        stage, event, teams = events[key][0]
        if event_ids[str(event.get('Eid'))] != 1:
            stats['ambiguous'] += 1
            continue
        kickoff = instant(row['start'])
        if (type(event.get('Spid')) is not int or event['Spid'] != 1
                or any(obj.get(k) for obj in (stage, event, *teams) for k in CONFLICTS)
                or (row['status'] == 'scheduled' and (event.get('Eps') != 'NS' or kickoff <= now))
                or (row['status'] != 'scheduled' and kickoff > stamp)
                or (row['status'] == 'completed' and event.get('Eps') not in ('FT', 'AET', 'AP'))
                or (row['status'] == 'live' and not re.fullmatch(r"HT|[0-9]{1,3}(?:\+[0-9]+)?'", str(event.get('Eps'))))
                or event.get('kickoffConfirmed') is False or not number(event.get('ErnInf'))):
            continue
        proof = dict(provider='LiveScore', basis=BASIS, source=source_url(day), checkedAt=stamp.isoformat(),
                     sourceMatchId=event.get('Eid'), sourceTeamIds=[t.get('ID') for t in teams],
                     sourceTeams=[t['Nm'] for t in teams], stageId=stage.get('Sid'), competitionId=stage.get('CompId'),
                     country=key[0], league=key[1], Esd=event['Esd'], ErnInf=event['ErnInf'],
                     dailyBinding={k: row[k] for k in BINDING})
        patch = dict(round='Matchweek '+event['ErnInf'], roundBasis=BASIS)
        if valid_evidence({**row, **patch}, proof):
            row.update(**patch, fieldEvidence={**evidence, 'round': proof})
            stats['filled'] += 1
    return stats
