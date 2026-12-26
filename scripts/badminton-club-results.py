"""Replay reviewed public AiScore club pages. No network or inferred fixtures.

The archive holds native fields from each league overview and its schedule,
plus individual match records for doubles and singles missing from the visible
schedule. Each source retains its own URL, body digest and observation time.
"""
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import runpy
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'data/multisport-fixtures/aiscore-badminton-club.json.gz'
TZ = ZoneInfo('Asia/Bangkok')
BASE = 'https://www.aiscore.com'
RECEIPTS = runpy.run_path(str(ROOT / 'scripts/badminton-daily-sources.py'))
VALID_GAMES = runpy.run_path(str(ROOT / 'scripts/badminton-data-quality.py'))['valid_games']
CATEGORIES = {
    'MS': ('Singles', 'men'), 'WS': ('Women Singles', 'women'),
    'MD': ('Doubles', 'men'), 'WD': ('Women Doubles', 'women'),
    'XD': ('Mixed Doubles', 'mixed')
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def native(value):
    require(isinstance(value, str) and re.fullmatch('[a-z0-9]{15}', value), 'invalid native ID')
    return value


def unique(records, key):
    (record,) = [item for item in records if item['id'] == key]
    return record


def receipt(page, path, now):
    stamp = RECEIPTS['instant'](page['checkedAt'])
    require(page['source'] == BASE + path and re.fullmatch('[a-f0-9]{64}', page['sourceHash'])
            and stamp and stamp <= now, 'source URL, digest or timestamp mismatch')
    return {k: page[k] for k in ('source', 'sourceHash', 'checkedAt')}


def fixture(capture, mid, now):
    league, schedule = capture['league'], capture['schedule']
    event = unique(schedule['matches'], native(mid))
    overview = unique(league['matches'], mid)
    comp = schedule['competition']
    lid = native(comp['id'])
    evidence = {
        'overview': receipt(league, '/badminton/tournament-/' + lid, now),
        'schedule': receipt(schedule, '/badminton/tournament-undefined/' + lid + '/matches', now)
    }
    require(type(event['matchTime']) is int and event['matchTime'] > 0, 'missing kickoff')
    start = dt.datetime.fromtimestamp(event['matchTime'], TZ)
    require(all(event.get(k) == overview.get(k) for k in
                ('sportId', 'homeTeam', 'awayTeam', 'competition', 'stage', 'matchTime', 'round')),
            'conflicting native fixtures')
    require(event['sportId'] == comp['sportId'] == 24 and event['competition']['id'] == lid
            and comp['country']['name'] == 'China', 'competition mismatch')
    stage = unique(schedule['stages'], event['stage']['id'])
    code = stage['name'].split(', ')[-1]
    require(code in CATEGORIES and stage == unique(league['stages'], stage['id'])
            and stage['name'] == f'China Badminton Super League {start.year}, {code}', 'stage mismatch')
    title, gender = CATEGORIES[code]
    require(comp['name'] == 'China Badminton Super League, ' + title, 'category conflict')
    doubles = code.endswith('D')
    row = dict(id='aiscore-badminton-' + mid, provider='AiScore', date=start.date().isoformat(),
               time=start.strftime('%H:%M'), start=start.isoformat(), sourceLeagueId=lid,
               competition=comp['name'], country='China', countryBasis='league', gender=gender,
               discipline='doubles' if doubles else 'singles', categoryBasis='native_league_stage',
               sourceStage=stage, prices=[None, None])
    if event.get('round'):
        require(isinstance(event['round'], str), 'unknown round')
        row['round'] = event['round']
    slugs = []
    for side, key in (('homeTeam', 'a'), ('awayTeam', 'b')):
        team = event[side + 'Detail']
        tid = native(event[side]['id'])
        for other in (team, unique(league['teams'], tid), unique(schedule['teams'], tid)):
            require(other['id'] == tid and other['name'] == team['name'] and other['sportId'] == 24
                    and other.get('isDouble', False) is doubles, 'team identity conflict')
        require(re.fullmatch('[a-z0-9-]+', team['slug']), 'invalid match slug')
        slugs.append(team['slug'])
        row[key], row[key + 'Id'] = team['name'], tid
    row['source'] = BASE + '/badminton/match-' + '-'.join(slugs) + '/' + mid
    return row, evidence


def stage_index(now):
    """A scoped join to known events only. Bare 'Singles' never implies MS."""
    index = {}
    if not ARCHIVE.is_file():
        return index
    for capture in json.loads(gzip.decompress(ARCHIVE.read_bytes())):
        for event in capture['schedule']['matches']:
            try:
                row, sources = fixture(capture, event['id'], now)
            except (KeyError, ValueError, TypeError):
                continue
            require(row['id'] not in index, 'ambiguous stage binding')
            index[row['id']] = row, sources['schedule']
    return index


def apply_stage(row, index):
    if row.get('gender') or row['id'] not in index:
        return
    expected, source = index[row['id']]
    keys = ('provider', 'competition', 'sourceLeagueId', 'start', 'discipline', 'aId', 'bId',
            'a', 'b', 'source', 'round')
    if all(expected.get(k) == row.get(k) for k in keys):
        row.update(gender=expected['gender'], categoryBasis=expected['categoryBasis'],
                   sourceStage=expected['sourceStage'], stageEvidence=source)


def final(capture, mid, now):
    return verified_event(capture, mid, now, historical=True)


def verified_event(capture, mid, now, *, historical=False):
    """Validate the same two independent page representations for fixtures and finals."""
    row, evidence = fixture(capture, mid, now)
    schedule = capture['schedule']
    event = unique(schedule['matches'], mid)
    overview = unique(capture['league']['matches'], mid)
    status = (event['statusId'], event['matchStatus'])
    scheduled = status == (1, 1) and not historical
    require(all(type(v) is int for v in status) and (status == (100, 3) or scheduled)
            and all(overview.get(k) == event.get(k) for k in ('statusId', 'matchStatus', 'bmScores')),
            'status not corroborated')
    proof = capture.get('details', {}).get(mid)
    if proof:
        evidence['match'] = receipt(proof, row['source'][len(BASE):], now)
        (match,) = proof['found']
        require(all(match[k] == event[k] for k in ('id', 'sportId', 'statusId', 'matchStatus', 'matchTime'))
                and match.get('bmScores') == event.get('bmScores')
                and all(match['competition'][k] == schedule['competition'][k] for k in ('id', 'sportId', 'name'))
                and match.get('round') == event.get('round'), 'match page conflict')
        for side, key in (('homeTeam', 'a'), ('awayTeam', 'b')):
            team = match[side]
            require(team['id'] == row[key+'Id'] and team['name'] == row[key] and team['sportId'] == 24,
                    'participant mismatch')
            players = team['doubleTeams']
            if row['discipline'] == 'doubles':
                require(team.get('isDouble') is True and len(players) == 2
                        and all(p['sportId'] == 24 for p in players)
                        and [p['name'] for p in players] == row[key].split('/'), 'unconfirmed partners')
                ids = [native(p['id']) for p in players]
                require(not set(ids) & {row['aId'], row['bId']}, 'team ID used as player')
                row[key+'MemberIds'] = ids
            else:
                require(not players and not team.get('isDouble'), 'unexpected doubles')
    else:
        require(row['discipline'] == 'singles', 'missing partner evidence')
    start = dt.datetime.fromisoformat(row['start'])
    clocks = [dt.datetime.fromisoformat(item['checkedAt']) for item in evidence.values()]
    local = start.astimezone(ZoneInfo('Asia/Shanghai')).strftime('%d %b %H:%M')

    def confirm_visible(scores):
        if mid in schedule['dom'] or not proof:
            shown = ' '.join([local, row['a'], row['b'], scores, 'Overview H2H'])
            require(schedule['visible'].count(row['source'][len(BASE):]) == 1
                    and schedule['dom'].get(mid) == shown, 'unconfirmed visible fixture')

    if scheduled:
        require(start > now and event.get('bmScores') in (None, {}), 'not a future fixture')
        confirm_visible('- -')
        row.update(checkedAt=max(clocks).isoformat(), status='scheduled', statusDetail='-',
                   winner=None, score=[None, None], periodScores=[[], []], clubEvidence=evidence)
        require(RECEIPTS['aiscore_identity'](row, row['checkedAt']), 'invalid fixture')
        return row
    require(start <= min(clocks) and (not historical or start.date() < now.astimezone(TZ).date()),
            'premature final')
    board = event['bmScores']
    require(all(isinstance(v, list) and len(v) == 2 and all(type(x) is int and 0 <= x <= 20 for x in v)
                for v in board.values()), 'malformed scores')
    scores = board['ft']
    require(max(scores) == 2 and min(scores) in (0, 1), 'missing match winner')
    keys = ['ft'] + ['p'+str(i+1) for i in range(sum(scores))]
    require(set(board) == set(keys), 'incomplete games')
    confirm_visible(' '.join(str(board[k][i]) for i in (0, 1) for k in keys))
    row.update(checkedAt=max(clocks).isoformat(), status='completed', statusDetail='FT',
               winner=scores.index(2)+1, score=list(map(str, scores)), bestOf=3, gamePointTarget=15,
               periodScores=[[board[k][i] for k in keys[1:]] for i in (0, 1)], clubEvidence=evidence)
    require(RECEIPTS['aiscore_identity'](row, row['checkedAt']) and VALID_GAMES(row), 'inconsistent final')
    return row


def recover(captures, day, retained, now):
    """Append historical finals only. Reject conflicting observations as a batch."""
    rows = {r['id']: r for r in retained}
    require(len(rows) == len(retained) and all(r['date'] == day for r in retained), 'invalid prior day')
    matched, duplicates = {}, 0
    for capture in captures:
        for event in capture['schedule']['matches']:
            start = dt.datetime.fromtimestamp(event['matchTime'], TZ)
            if start.date().isoformat() != day:
                continue
            row = final(capture, event['id'], now)
            mid = row['id']
            require(mid not in matched, 'ambiguous event ID')
            matched[mid] = row
    for mid, row in matched.items():
        if mid in rows:
            require(all(rows[mid].get(k) == v for k, v in row.items() if k != 'prices'),
                    'prior observation needs manual review')
            duplicates += 1
            continue
        for old in rows.values():
            if not RECEIPTS['collision'](row, old):
                continue
            # Distinct club disciplines can share a member. Require the
            # full native IDs and the same reviewed capture for both.
            require(old['id'] in matched and old['sourceLeagueId'] != row['sourceLeagueId']
                    and old['start'] != row['start']
                    and RECEIPTS['participants'](old) != RECEIPTS['participants'](row)
                    and RECEIPTS['distinct_club_members'](old, row),
                    'possible duplicate or conflicting identity')
        rows[mid] = row
    if not matched or duplicates == len(matched):
        return retained, None
    n = len(matched)
    report = dict(provider='AiScore', basis='aiscore_league_finals', scope='board',
                  sourceSportId=24, date=day, status='partial', received=n, validated=n,
                  matches=n, identicalDuplicates=duplicates, checkedAt=max(r['checkedAt'] for r in matched.values()),
                  eventProofs={k: RECEIPTS['aiscore_fingerprint'](v) for k, v in matched.items()})
    return sorted(rows.values(), key=lambda r: (r['start'], r['id'])), report
