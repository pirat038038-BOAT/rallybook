"""Recover verified finals and explicit walkovers for unique Scores24 fixtures."""
import collections
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import runpy
from zoneinfo import ZoneInfo

BKK = ZoneInfo('Asia/Bangkok')
ROOT = Path(__file__).resolve().parent
VALID = runpy.run_path(str(ROOT / 'badminton-data-quality.py'))['valid_games']
STATE = 'data/badminton-result-checks.json'
HISTORY = 'data/sports-history.json.gz'
PREFIX = 'dist/sports-daily/badminton/'
SOURCE = re.compile(r'https://scores24\.live/en/badminton/m-[A-Za-z0-9-]{1,240}')
# A changed time can corroborate a result for an exact native event, never a
# different fixture or a schedule/price/ranking correction.
MAX_SHIFT = dt.timedelta(hours=1)


def instant(value):
    t = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.utcoffset() is None:
        raise ValueError('timestamp')
    return t


def identity(row):
    if (row.get('provider') != 'Scores24' or not SOURCE.fullmatch(row['source'])
            or not re.fullmatch('scores24-badminton-[1-9][0-9]*', row['id'])
            or row.get('sourceConflicts') or row.get('periodScoreConflict')
            or row.get('supplemental') or row.get('kickoffConfirmed') is False
            or row.get('roundConflict') or str(row.get('roundBasis')).startswith('conflicting_')
            or str(row.get('categoryBasis')).startswith('conflicting_')
            or any(c.get('mappingConflict') for c in row.get('alsoReportedBy', []))):
        raise ValueError('disputed_fixture')
    ids = [row['aId'], row['bId']]
    if (ids[0] == ids[1] or not all(re.fullmatch('[1-9][0-9]*', i) for i in ids)
            or not row['competition'].strip() or row.get('discipline') not in ('singles', 'doubles')):
        raise ValueError('identity')
    ctx, = [c for c in row['sourceContexts'] if c['provider'] == 'Scores24']
    if (ctx.get('providerMatchId') != row['id'].removeprefix('scores24-badminton-')
            or ctx.get('source') != row['source'] or ctx.get('teamIds') != ids
            or ctx.get('sourceTeamIds') != ids or ctx.get('leagueName') != row['competition']
            or not ctx.get('leagueSlug')):
        raise ValueError('source_context')
    teams = {}
    for side, ident in zip(('a', 'b'), ids):
        names = sorted(x.strip() for x in row[side].split('/'))
        if (len(names) != (2 if row['discipline'] == 'doubles' else 1)
                or len(set(names)) != len(names) or not all(names)):
            raise ValueError('members')
        teams[ident] = names
    if set(teams[ids[0]]) & set(teams[ids[1]]):
        raise ValueError('overlapping_members')
    return teams, ctx['leagueSlug']


def pending(row, day, now):
    try:
        missing_walkover = row.get('status') == 'unconfirmed' and row.get('statusDetail') == 'walkover'
        return (row['date'] == day and (row['status'] in ('live', 'scheduled') or missing_walkover)
                and row.get('winner') is None and not row.get('resultEvidence')
                and instant(row['start']).astimezone(BKK).date().isoformat() == day
                and instant(row['start']).astimezone(BKK).strftime('%H:%M') == row['time']
                and day < now.astimezone(BKK).date().isoformat()
                and instant(row['checkedAt']) <= now and bool(identity(row)))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return False


def detail(raw, checked, normalize, *, history_source=None):
    """Validate one fixture using only its own finished-state and scoring evidence."""
    status = raw.get('status') or {}
    league = raw.get('uniqueTournament') or {}
    # Linked team-history nodes omit the repeated title and sport fields.
    # Require the node's own badminton tag and the exact league on the board.
    linked = history_source is not None
    sport = league.get('sportSlug', 'badminton' if linked else None)
    title = raw.get('uniqueTournamentName', league.get('name') if linked else None)
    walkover = status.get('name') == 'walkover' and str(status.get('code')) == '91'
    if (raw.get('sportSlug') != 'badminton' or raw.get('isFinished') is not True
            or raw.get('isLive') is not False or raw.get('isRedirect') or raw.get('isSrl')
            or sport != 'badminton' or not league.get('name') or title != league['name']
            or not (walkover or status.get('name') == 'ended' and str(status.get('code')) == '100')):
        raise ValueError('non_regular_or_unconfirmed')
    parts = raw['resultScores']
    if walkover:
        # No game occurred. Never invent 2:0 or treat a retirement as a walkover.
        winner = raw.get('winner')
        if (linked or type(winner) is not int or winner not in (1, 2)
                or raw.get('resultScore') is not None or parts != []):
            raise ValueError('unverified_walkover')
        event = normalize(raw, league, 'badminton', checked)
        return dict(event, historySource=event['source'], status='completed', statusDetail='walkover',
                    sourceStatusCode='91', winner=winner, score=[None, None], periodScores=[[], []])
    # normalize() verifies individual games and the explicit winner. Also
    # reject unexpected or conflicting summary records from the detail page.
    labels = sorted(str(p['type']) for p in parts)
    if (labels not in (['1', '2', 'Sets'], ['1', '2', '3', 'Sets'])
            or any(p.get('value') != raw['resultScore'] for p in parts if p['type'] == 'Sets')):
        raise ValueError('periods')
    event = normalize(raw, league, 'badminton', checked)
    if not VALID(event):
        raise ValueError('invalid_final')
    event['historySource'] = history_source or event['source']
    return event


def verified(row, event, now):
    """Project result fields only. Preserve the fixture, bindings and all prices."""
    if (not pending(row, event['date'], now) or event['id'] != row['id']
            or event['source'] != row['source'] or event['competition'] != row['competition']
            or identity(row) != identity(event) or not SOURCE.fullmatch(event['historySource'])
            or any(row.get(k) and event.get(k) != row[k] for k in ('round', 'discipline', 'gender'))):
        raise ValueError('fixture_mismatch')
    start, observed = instant(row['start']), instant(event['start'])
    checked = instant(event['checkedAt'])
    if (observed.astimezone(BKK).date().isoformat() != row['date'] or abs(observed - start) > MAX_SHIFT
            or not max(observed, start, instant(row['checkedAt'])) < checked <= now):
        raise ValueError('kickoff_or_observation')
    walkover = event.get('statusDetail') == 'walkover'
    if walkover:
        if (event.get('status') != 'completed' or event.get('sourceStatusCode') != '91'
                or event['historySource'] != event['source'] or row['status'] == 'live'
                or type(event.get('winner')) is not int or event['winner'] not in (1, 2)
                or any(r.get('score') != [None, None] or r.get('periodScores') != [[], []]
                       for r in (row, event))):
            raise ValueError('unverified_walkover')
    elif row.get('statusDetail') == 'walkover' or event.get('statusDetail') != 'ended' or not VALID(event):
        raise ValueError('invalid_final')
    reverse = event['aId'] != row['aId']
    order = [1, 0] if reverse else [0, 1]
    score = [event['score'][i] for i in order]
    games = [event['periodScores'][i] for i in order]
    if len(row['score']) != 2 or any(v is not None and int(v) > int(score[i]) for i, v in enumerate(row['score'])):
        raise ValueError('score_regression')
    previous_games = row.get('periodScores') or [[], []]
    for i, side in enumerate(previous_games):
        for j, points in enumerate(side):
            if points is not None and (j >= len(games[i]) or int(points) > int(games[i][j])):
                raise ValueError('game_regression')
            # Only the last live game can still be in progress.
            if j < len(side)-1 and str(points) != str(games[i][j]):
                raise ValueError('game_conflict')
    proof = dict(provider='Scores24', sourceMatchId=row['id'], source=row['source'],
                 historySource=event['historySource'], checkedAt=event['checkedAt'],
                 sourceTeamIds=[event['aId'], event['bId']], reversed=reverse,
                 observedStart=event['start'], previousCheckedAt=row['checkedAt'],
                 previousStatus=row['status'], basis='native_match_and_complete_games')
    if walkover:
        proof.update(basis='native_explicit_walkover', sourceStatusCode='91', sourceWinner=event['winner'])
    result = dict(row, status='completed', statusDetail=event['statusDetail'], checkedAt=event['checkedAt'],
                  score=score, periodScores=games, resultEvidence=proof,
                  winner=3-event['winner'] if reverse else event['winner'])
    if not walkover and not VALID(result):
        raise ValueError('orientation')
    # Only carry explicit category evidence from this same event.
    if (not row.get('gender') and not reverse and event.get('gender') in ('men', 'women')
            and event.get('genderBasis') == 'both_explicit_native_participant_gender_fields'):
        result['gender'] = event['gender']
        result['genderBasis'] = event['genderBasis']
        result['fieldEvidence'] = dict(row.get('fieldEvidence') or {}, gender=event['fieldEvidence']['gender'])
    return result


def lookup(row, context, related=None):
    body, stamp = context['fetch'](row['source'], 3600)
    slug = row['source'].rsplit('/m-', 1)[1]
    queries = context['queries'](body)
    match, = [q['state']['data']['data'] for q in queries
              if q['queryKey'][0].get('_id') == 'matchesShow'
              and q['queryKey'][0].get('path') == {'sportSlug': 'badminton', 'matchSlug': slug}]
    event = detail(match, stamp, context['S']['normalize'])
    if related is not None:
        try:
            associated = list(team_history(queries, event, stamp, context['S']['normalize']))
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
            # Invalid optional history must not discard a verified direct result.
            associated = []
        related.extend(associated)
    return event


def team_history(queries, main, stamp, normalize):
    # Reuse completed team fixtures present on an already fetched, verified
    # detail page. Each candidate must still pass its own full binding below.
    path = dict(sportSlug='badminton', matchSlug=main['source'].rsplit('/m-', 1)[1])
    participants = {'home': main['aId'], 'away': main['bId']}
    for query in queries:
        key = query['queryKey'][0]
        if key.get('_id') != 'matchesTeamMatches' or key.get('path') != path:
            continue
        scope = key.get('query') or {}
        participant = participants.get(scope.get('teamType'))
        if scope.get('status') != 'finished' or not participant:
            continue
        data = query['state']['data'].get('data') or {}
        for edge in data.get('edges', []):
            try:
                event = detail(edge['node'], stamp, normalize, history_source=main['source'])
                if (event['id'] != main['id'] and event['source'] != main['source']
                        and participant in (event['aId'], event['bId'])):
                    yield event
            except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
                continue


def refresh(read, now, context, clock=lambda: dt.datetime.now(BKK)):
    """At most two detail pages per six hours; share host cache and Retry-After."""
    try:
        state = json.loads(read(STATE))
    except FileNotFoundError:
        state = {}
    if state and instant(state['nextCheck']) > now:
        return {}
    today = now.astimezone(BKK).date()
    boards, counts = {}, collections.Counter()
    # Retained finals have no request cost. Check an extended archive, but
    # keep the live request window at 30 days and inspect its boundary too.
    for offset in range(1, 92):
        day = (today - dt.timedelta(days=offset)).isoformat()
        try:
            doc = json.loads(gzip.decompress(read(PREFIX+day+'.json.gz')))
        except FileNotFoundError:
            continue
        if doc['sport'] != 'badminton' or doc['date'] != day:
            raise ValueError('board_scope')
        counts.update(r['id'] for r in doc['matches'])
        for r in doc['matches']:
            counts.update(alias.get('sourceMatchId') for alias in r.get('alsoReportedBy', []))
        if 2 <= offset <= 90:
            boards[day] = doc
    jobs = [(day, r) for day, doc in boards.items() for r in doc['matches']
            if counts[r['id']] == 1 and pending(r, day, now)]
    if not jobs:
        return {}
    history = json.loads(gzip.decompress(read(HISTORY)))['matches']['badminton']
    attempts = {r['id']: state.get('attempts', {}).get(r['id'], '') for _, r in jobs}
    jobs.sort(key=lambda job: (attempts[job[1]['id']], job[1]['status'] != 'live'))
    changed = set()
    related = collections.defaultdict(list)
    examined = set()
    cutoff = (today - dt.timedelta(days=30)).isoformat()
    review = []
    report = collections.Counter()
    for day, row in jobs:
        key = row['id']
        event = history.get(key)
        try:
            neighbours = []
            if event is None:
                if key in related or day < cutoff or report['requested'] >= 2 or report['failed']:
                    continue
                examined.add(key)
                attempts[key] = now.isoformat()
                report['requested'] += 1
                event = lookup(row, context, neighbours)
            update = verified(row, event, clock())
        except OSError:
            report['failed'] += 1
            continue
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as error:
            reason = str(error) if isinstance(error, ValueError) and str(error) in {
                'non_regular_or_unconfirmed', 'fixture_mismatch', 'kickoff_or_observation',
                'invalid_final', 'periods', 'score_regression', 'game_regression', 'game_conflict', 'unverified_walkover'
            } else 'unverified_detail'
            review.append(dict(date=day, matchId=key, reason=reason))
            report['review'] += 1
            continue
        row.update(update)
        changed.add(day)
        report['archive' if key in history else 'detail'] += 1
        for other in neighbours:
            related[other['id']].append(other)
    for day, row in jobs:
        key = row['id']
        if key not in related or key in history or key in examined:
            continue
        try:
            updates = [verified(row, event, clock()) for event in related[key]]
            def signature(r):
                return (r['score'], r['winner'], r['periodScores'],
                        instant(r['resultEvidence']['observedStart']))
            if any(signature(r) != signature(updates[0]) for r in updates[1:]):
                raise ValueError('conflicting_team_results')
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
            review.append(dict(date=day, matchId=key, reason='unverified_team_history'))
            report['review'] += 1
            continue
        row.update(max(updates, key=lambda r: instant(r['checkedAt'])))
        changed.add(day)
        report['teamHistory'] += 1
    if not report:
        return {}
    def encode(doc):
        return json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    assets = {PREFIX+day+'.json.gz': gzip.compress(encode(boards[day]), mtime=0) for day in changed}
    state = dict(nextCheck=(now+dt.timedelta(hours=6)).isoformat(), attemptedAt=now.isoformat(),
                 attempts={k:v for k,v in attempts.items() if v}, counts=dict(report), review=review)
    assets[STATE] = encode(state)
    print('Badminton historical results', dict(report), flush=True)
    return assets
