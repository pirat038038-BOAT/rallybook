"""Fill missing basketball form using Betapilive's own club and match IDs.

These are observed prior finals, never a league table or a complete season.
An archive graph key can change when another feed is linked. Do not join on
that key or on a name alone, and do not change any existing graph links.
"""
from collections import Counter, defaultdict
import datetime as dt
import re
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
PREFIX = 'betapilive-basketball-'
SOURCE = 'https://stats.betapilive.com/basketball/match/'
OBJECT_ID = re.compile(r'[a-f0-9]{24}')

# Only these senior club competitions are reviewed for cross-competition
# form. Country here describes the competition, not the club's nationality.
EUROPE = {('Europe', name) for name in ('FIBA Europe Cup', 'EuroCup', 'Euroleague')}
DOMESTIC = {('Poland', 'Poland. Energa Basket Liga'), ('Turkey', 'Turkey. Super League'),
            ('Germany', 'Germany. BBL'), ('Israel', 'Israel. Superleague'),
            ('Europe', 'Latvian-Estonian League')}
ASIA = {('Asia', 'East Asia Super League')}
EAST_ASIA = {('Hong Kong', 'Hong Kong Championship'), ('Taiwan', 'TAYVAN: P. League+'),
             ('Taiwan', 'Taiwan Championship. P League+')}
WJBL = {('Japan', 'Japan. WJBL'), ('Japan', 'Japan. Premier Division. Women')}
SAME_LEAGUE = {('Japan', 'Japan. B League One'), ('Russia', 'VTB League Cup')}
REVIEWED = SAME_LEAGUE | WJBL | EUROPE | DOMESTIC | ASIA | EAST_ASIA


def compatible(a, b):
    if a == b:
        return a in REVIEWED
    return (a in WJBL and b in WJBL or a in EUROPE and b in DOMESTIC
            or a in DOMESTIC and b in EUROPE or a in ASIA and b in EAST_ASIA
            or a in EAST_ASIA and b in ASIA)


def instant(value):
    try:
        ts = dt.datetime.fromisoformat(value)
        return ts if ts.utcoffset() is not None else None
    except (TypeError, ValueError, OverflowError):
        return None


def identity(row, now, reviewed=REVIEWED):
    mid, source = row.get('id'), row.get('source')
    scope = row.get('country'), row.get('competition')
    if (row.get('provider') != 'Betapilive' or row.get('sport', 'basketball') != 'basketball'
            or row.get('discipline') != 'teams' or row.get('ageGroup') not in (None, '')
            or not all(isinstance(v, str) for v in scope) or scope not in reviewed
            or not isinstance(mid, str) or not mid.startswith(PREFIX)
            or not OBJECT_ID.fullmatch(mid[len(PREFIX):]) or not isinstance(source, str)
            or not re.fullmatch(re.escape(SOURCE) + '[a-z0-9-]+-' + mid[len(PREFIX):], source)
            or row.get('kickoffConfirmed') is False or row.get('supplemental')
            or row.get('sourceConflicts') or row.get('genderConflict')
            or not isinstance(row.get('alsoReportedBy', []), list)
            or any(not isinstance(p, dict) or p.get('mappingConflict')
                   for p in row.get('alsoReportedBy') or [])):
        return None
    ids = [row.get(s + 'Id') for s in 'ab']
    names = [row.get(s) for s in 'ab']
    if (not all(isinstance(v, str) and OBJECT_ID.fullmatch(v) for v in ids) or ids[0] == ids[1]
            or not all(isinstance(s, str) and s.strip().lower() not in ('', 'unknown', 'tbd', 'tba') for s in names)
            or names[0].strip().casefold() == names[1].strip().casefold()
            or any(re.search(r'\b(?:u[ -]?\d{2}|youth|junior|reserves?|academy|3x3|virtual|esports?)\b',
                             s, re.I) for s in names)):
        return None
    gender = row.get('gender', '')
    if scope in WJBL:
        # Earlier WJBL rows lack the gender field. Both native names must
        # identify the women's teams in both versions of the competition.
        if gender not in ('', 'women') or not all(s.endswith(' (Women)') for s in names):
            return None
        gender = 'women'
    elif gender not in ('', 'men') or any(re.search(r'\b(?:women|female|ladies)\b|\(W\)', s, re.I) for s in names):
        return None
    start, checked = instant(row.get('start')), instant(row.get('checkedAt'))
    if (not start or not checked or checked > now
            or start.astimezone(TZ).date().isoformat() != row.get('date')):
        return None
    return [(tid, name, gender) for tid, name in zip(ids, names)]


def native_keys(row):
    return ['Betapilive|basketball|' + (row.get('gender') or '') + '||' + row[s + 'Id'] for s in 'ab']


def final(row):
    if (row.get('status') != 'completed' or row.get('statusDetail') != 'finished'
            or row.get('sourceFinalScoreMissing') or row.get('periodScoreConflict')
            or row.get('halfScoreConflict') or type(row.get('winner')) is not int):
        return False
    score = row.get('score')
    if (not isinstance(score, list) or len(score) != 2 or
            not all(type(v) in (int, str) and re.fullmatch('[1-9][0-9]{0,3}', str(v)) for v in score)):
        return False
    a, b = map(int, score)
    return a != b and row['winner'] == (1 if a > b else 2)


def extend(doc, history, form, now):
    """Add only missing W/L sides, preserving the existing form and rank evidence."""
    if (not isinstance(now, dt.datetime) or now.utcoffset() is None
            or not all(isinstance(d, dict) for d in (doc, history, form))
            or doc.get('sport') != 'basketball' or history.get('sport') != 'basketball'
            or form.get('sport', 'basketball') != 'basketball'
            or not isinstance(doc.get('date'), str) or form.get('date', doc['date']) != doc['date']
            or not isinstance(form.get('matches'), dict) or not isinstance(history.get('lookup'), dict)
            or not all(isinstance(d.get('matches'), list) for d in (doc, history))):
        return 0
    day = doc['date']
    targets = [r for r in doc['matches'] if isinstance(r, dict) and r.get('provider') == 'Betapilive']
    if not targets:
        return 0
    archive = [r for r in history['matches'] if isinstance(r, dict) and isinstance(r.get('id'), str)]
    ids = Counter(r['id'] for r in archive)
    fixtures = Counter(r['id'] for r in doc['matches'] if isinstance(r, dict) and isinstance(r.get('id'), str))
    reversed_ids = history.get('reversedAliases', [])
    if not isinstance(reversed_ids, list) or not all(isinstance(v, str) for v in reversed_ids):
        return 0
    reversed_ids = set(reversed_ids)
    samples = defaultdict(list)
    appearances = Counter()
    saved = {}
    for r in archive:
        mid = r['id']
        if not mid.startswith(PREFIX):
            continue
        if r.get('status') == 'completed':
            # A second same-day appearance (including a conflicting result)
            # is ambiguous for these leagues. Exclude both observations.
            for s in 'ab':
                appearances[str(r.get(s + 'Id')), str(r.get('date'))] += 1
        if (ids[mid] != 1 or history['lookup'].get(mid) != mid or mid in reversed_ids
                or r.get('aliasIds', [mid]) != [mid]):
            continue
        pair = identity(r, now)
        if not pair:
            continue
        keys = [r.get('aKey'), r.get('bKey')]
        if r['date'] == day and keys == native_keys(r):
            saved[mid] = r
        elif r['date'] < day and final(r):
            # A graph alias is acceptable only on an older native match.
            # Both participants still have to carry direct Betapilive IDs.
            if keys[0] == keys[1] or any(key != expected and not re.fullmatch(
                    r'AiScore\|basketball\|\|\|[a-z0-9]+', str(key))
                    for key, expected in zip(keys, native_keys(r))):
                continue
            seen = instant(r['checkedAt'])
            if seen <= instant(r['start']):
                continue
            for i, team in enumerate(pair):
                samples[team].append((r, seen, r['winner'] == i + 1))

    changes = 0
    for row in targets:
        pair = identity(row, now)
        if not pair or row.get('status') not in ('scheduled', 'live', 'completed'):
            continue
        mid = row['id']
        old = saved.get(mid)
        if (not old or fixtures[mid] != 1 or row['date'] != day or
                any(row.get(k) != old.get(k) for k in ('aId', 'bId', 'a', 'b', 'start', 'gender',
                                                       'competition', 'country', 'source'))):
            continue
        binding = dict(ids=[row['aId'], row['bId']], start=row['start'], keys=native_keys(row))
        base = form['matches'].get(mid, dict(**binding, previous=[None, None], records=[None, None],
                                             basis='verified_archive_before_fixture_date', cutoffDate=day))
        if (not isinstance(base, dict) or any(base.get(k) != v for k, v in binding.items())
                or base.get('cutoffDate', day) != day or not isinstance(base.get('hourlyFormEvidence', {}), dict)
                or not isinstance(base.get('records'), list) or len(base['records']) != 2):
            continue
        records = list(base['records'])
        proof = dict(base.get('hourlyFormEvidence', {}))
        for i, team in enumerate(pair):
            side = 'ab'[i]
            if side in proof or (records[i] is not None and not (
                    records[i] == [0, 0, 0] and all(type(v) is int for v in records[i]))):
                continue
            selected = [(m, won) for m, seen, won in samples[team]
                        if appearances[team[0], m['date']] == 1 and seen < instant(row['start'])
                        and compatible((m['country'], m['competition']), (row['country'], row['competition']))]
            if not selected:
                continue
            selected.sort(key=lambda sample: sample[0]['date'])
            wins = sum(won for _, won in selected)
            records[i] = [wins, 0, len(selected) - wins]
            proof[side] = dict(basis='same_native_basketball_club_prior_days',
                               observations=[[m['id'], m['checkedAt']] for m, _ in selected])
            changes += 1
        if records != base['records']:
            form['matches'][mid] = dict(base, records=records, hourlyFormEvidence=proof)
    return changes
