"""Publish independently verified AiScore club events from this collection only."""
from collections import Counter, defaultdict
import datetime as dt
from functools import cache
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
CLUB = runpy.run_path(str(HERE / 'badminton-club-results.py'))
P = CLUB['RECEIPTS']
TZ = CLUB['TZ']
instant = P['instant']
require = CLUB['require']
COMPARE = runpy.run_path(str(HERE / 'badminton-category-transition.py'))['compare']
LEAGUES = {'MS': 'ndkz69cz430cgq3', 'WS': '527r3dce242a17e', 'MD': 'wv78x6cp9v4hjkr',
           'WD': 'edq09gcmjl3uyqx', 'XD': '34kgm3c28ori1ko'}
BASIS = 'aiscore_club_fixtures'
ERRORS = (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError, OSError)
COUNTERS = ('received', 'validated', 'deduplicated', 'review', 'added', 'updated', 'published')


@cache
def hourly_helpers():
    # The hourly runner imports this module as well.
    return runpy.run_path(str(HERE / 'hourly-sport-recovery.py'))


def verified(capture, mid, now):
    schedule = capture['schedule']
    comp = schedule['competition']
    require(comp['id'] in LEAGUES.values(), 'unapproved league')
    league = capture['league']
    desc = league.get('competition') or {}
    require(all(desc.get(k, comp[k]) == comp[k] for k in ('id', 'name', 'sportId')), 'league conflict')
    for page in (league, schedule, capture.get('details', {}).get(mid)):
        if page is not None:
            t = instant(page['checkedAt'])
            require(t and dt.timedelta(0) <= now-t <= dt.timedelta(hours=1)
                    and not page.get('retainedObservation'), 'cached or expired evidence')
    row = CLUB['verified_event'](capture, mid, now)
    code = row['sourceStage']['name'].split(', ')[-1]
    require(row['sourceLeagueId'] == LEAGUES[code], 'wrong native league for category')
    for side in ('a', 'b'):
        for name in row[side].split('/'):
            require(name.strip().casefold() not in ('', '-', 'unknown', 'tba', 'tbd', 'bye', 'n/a'),
                    'unidentified participant')
    return row


def collect(captures, now, report):
    """One rejected match never invalidates unrelated evidence on the page."""
    today = now.astimezone(TZ).date()
    rows, ambiguous = {}, set()
    for capture in captures:
        try:
            events = capture['schedule']['matches']
            require(isinstance(events, list), 'invalid schedule')
        except ERRORS:
            report['invalidCaptures'] += 1
            continue
        for event in events:
            try:
                require(type(event['matchTime']) is int, 'bad kickoff')
                date = dt.datetime.fromtimestamp(event['matchTime'], TZ).date()
            except ERRORS:
                report['undated'] += 1
                continue
            if not -6 <= (date-today).days <= 1:
                continue
            day = date.isoformat()
            stats = report['days'].setdefault(day, dict.fromkeys(COUNTERS, 0))
            stats['received'] += 1
            try:
                row = verified(capture, event['id'], now)
            except ERRORS:
                stats['review'] += 1
                if isinstance(event.get('id'), str):
                    ambiguous.add('aiscore-badminton-' + event['id'])
                continue
            stats['validated'] += 1
            mid = row['id']
            if mid in rows:
                if rows[mid] == row:
                    stats['deduplicated'] += 1
                else:
                    ambiguous.add(mid)
                    stats['review'] += 1
            else:
                rows[mid] = row
    grouped = defaultdict(dict)
    for mid, row in rows.items():
        if mid in ambiguous:
            report['days'][row['date']]['review'] += 1
        else:
            grouped[row['date']][mid] = row
    return grouped


def conflict(a, b):
    if a['id'] == b['id'] or not P['collision'](a, b):
        return False
    # A club player can also play a different discipline. Require two
    # independently verified lineups, never an exception based on names.
    return not (b.get('provider') == 'AiScore' and b.get('sourceLeagueId') in LEAGUES.values()
                and a['sourceLeagueId'] != b['sourceLeagueId'] and a['start'] != b.get('start')
                and P['aiscore_identity'](b, b.get('checkedAt'))
                and P['distinct_club_members'](a, b))


def advance(old, row, now, hourly):
    """Accept exact stage fills and forward finals. A recheck alone changes no clock."""
    identity = ('id', 'date', 'start', 'time', 'source', 'provider', 'competition', 'sourceLeagueId',
                'round', 'discipline', 'aId', 'bId', 'a', 'b', 'aMemberIds', 'bMemberIds')
    checked = instant(old.get('checkedAt'))
    require(checked and checked <= now and all(old.get(k) == row.get(k) for k in identity)
            and old.get('gender') in (None, '', row['gender'])
            and old.get('sourceStage') in (None, row['sourceStage'])
            and old.get('bestOf') in (None, 3) and old.get('gamePointTarget') in (None, 15)
            and not any(old.get(k) for k in ('sourceConflicts', 'supplemental', 'roundConflict',
                                             'periodScoreConflict', 'historyIdentityReview'))
            and not any(p.get('mappingConflict') for p in old.get('alsoReportedBy', []))
            and old.get('kickoffConfirmed') is not False, 'unsafe prior fixture')
    result = old
    if not old.get('gender'):
        result = dict(old, gender=row['gender'], categoryBasis=row['categoryBasis'],
                      sourceStage=row['sourceStage'], stageEvidence=row['clubEvidence']['schedule'])
    if old['status'] == 'completed':
        require(row['status'] == 'completed' and old.get('winner') == row['winner']
                and hourly['score_pair'](old.get('score')) == hourly['score_pair'](row['score'])
                and old.get('periodScores') in (None, [], [[], []], row['periodScores']),
                'conflicting final')
        if old.get('periodScores') == row['periodScores']:
            return result
    elif row['status'] == 'scheduled':
        require(old['status'] == 'scheduled' and old.get('score') in (None, [], [None, None])
                and old.get('winner') is None, 'regressive status')
        return result
    else:
        require(old['status'] in ('unconfirmed', 'scheduled', 'live') and old.get('winner') is None,
                'prior outcome conflict')
        scores = hourly['score_pair'](old.get('score'))
        require(not scores or all(x <= int(y) for x, y in zip(scores, row['score'])), 'decreasing score')
        prior = old.get('periodScores') or [[], []]
        require(len(prior) == 2 and all(
            isinstance(values, list) and len(values) <= len(final) and
            all(v is None or (str(v).isdigit() and int(v) <= final[i]) for i, v in enumerate(values))
            for values, final in zip(prior, row['periodScores'])), 'decreasing game points')
    updated = hourly['integrate'](result, row, 'badminton')
    require(updated and not updated.get('periodScoreConflict'), 'stale or conflicting advance')
    updated.update({key: row[key] for key in ('periodScores', 'gamePointTarget', 'bestOf', 'clubEvidence',
                                              'statusDetail', 'sourceStage', 'categoryBasis')})
    updated['priorClubObservation'] = {k: old[k] for k in
                                       ('checkedAt', 'status', 'score', 'periodScores', 'clubEvidence') if k in old}
    return updated


def receipt(day, stats, rows):
    return dict(provider='AiScore', basis=BASIS, scope='board', date=day, status='partial', sourceSportId=24,
                received=stats['received'], validated=stats['validated'], matches=len(rows),
                identicalDuplicates=stats['deduplicated'], review=stats['review'], published=stats['published'],
                checkedAt=stats['observedAt'], eventProofs={k: P['aiscore_fingerprint'](r) for k, r in rows.items()},
                eventCheckedAt={k: r['checkedAt'] for k, r in rows.items()})


def replace_receipt(sources, new):
    return [r for r in sources if r.get('date') != new['date'] or r.get('basis') != BASIS] + [new]


def revise_day(prior, entry, rows, changes, stats, now, hourly):
    day = prior['date']
    matches = sorted(rows.values(), key=lambda r: (r.get('start') or '', r['id']))
    observation = stats['observedAt']
    stamp = max((s for s in (prior.get('attemptedAt'), entry.get('checkedAt'), observation)
                 if instant(s)), key=instant)
    counts = Counter(r['provider'] for r in matches)
    new = receipt(day, stats, changes)
    health = replace_receipt(prior.get('sourceHealth', []), new)
    # event clocks differ between league and detail responses. Bind a
    # per-clock proof for aiscore_bound without inventing a common check.
    groups = defaultdict(dict)
    for r in prior.get('sourceHealth', []):
        if r.get('date') == day and r.get('basis') == BASIS:
            for mid, proof in r.get('eventProofs', {}).items():
                if mid in rows and mid not in changes and proof == P['aiscore_fingerprint'](rows[mid]):
                    groups[rows[mid]['checkedAt']][mid] = proof
    for mid, row in changes.items():
        if row['checkedAt'] != observation:
            groups[row['checkedAt']][mid] = new['eventProofs'][mid]
    for checked, proofs in groups.items():
        health.append(dict(provider='AiScore', basis=BASIS, scope='club_events', date=day, status='partial',
                           checkedAt=checked, matches=len(proofs), eventProofs=proofs))
    pipeline = {item['provider']: dict(item, published=counts[item['provider']])
                for item in prior.get('sourcePipeline', [])}
    for item in P['primary'](day, health, list(changes.values()), matches, now):
        pipeline.setdefault(item['provider'], item)
    pipeline['AiScore'] = P['entry']('AiScore', 'partial', observation, now, stats['received'],
                                     stats['validated'], stats['deduplicated'], stats['review'], counts['AiScore'])
    board = dict(prior, matches=matches, attemptedAt=stamp, connectionStatus='partial',
                 providerCounts={**prior.get('providerCounts', {}), **counts}, sourceHealth=health,
                 sourcePipeline=list(pipeline.values()), clubRecovery=dict(stats),
                 coverage='AiScore · เฉพาะคู่ที่ยืนยันจากหน้าลีกและตารางแข่งขันได้')
    saved = dict(entry, matches=len(matches), checkedAt=stamp, connectionStatus='partial')
    board['categoryTransition'] = saved['categoryTransition'] = COMPARE(prior['matches'], matches, day, now)
    board['columnRecoveryResult'] = saved['columnRecoveryResult'] = hourly['badminton_comparison'](
        prior, board, day, now)
    return board, saved, new


def publish(captures, boards, meta, history, now):
    """Return copy-on-write day, index and direct history projections. No archive fallback."""
    require(now.tzinfo is not None, 'timezone required')
    report = dict(provider='AiScore', days={}, changedDays=[], invalidCaptures=0, undated=0)
    grouped = collect(captures, now, report)
    result, dates, sources = dict(boards), dict(meta.get('dates', {})), list(meta.get('sources', []))
    lookup = dict(history['lookup'])
    details = {r['id']: r for r in history['matches']}
    require(history.get('sport') == 'badminton' and len(details) == len(history['matches']), 'invalid history')
    hourly = hourly_helpers() if grouped else None
    recorded = Counter(r['id'] for doc in boards.values() if doc for r in doc.get('matches', []))
    for day, batch in sorted(grouped.items()):
        prior = boards.get(day) or dict(sport='badminton', date=day, matches=[], errors=[])
        entry = dates.get(day, {})
        rows = {r['id']: r for r in prior['matches']}
        stats = report['days'][day]
        if (prior.get('sport') != 'badminton' or prior.get('date') != day
                or len(rows) != len(prior['matches']) or entry.get('matches', len(rows)) != len(rows)
                or any(r.get('date') != day for r in rows.values())):
            stats['review'] += len(batch)
            continue
        changes, clocks = {}, []
        for mid, row in batch.items():
            try:
                old, target = rows.get(mid), details.get(mid)
                require(recorded[mid] == int(old is not None), 'event appears on another date')
                require(lookup.get(mid, mid) == mid and (target or mid not in lookup), 'alias conflict')
                if old is None:
                    require(not target and not any(conflict(row, r) for r in (*rows.values(), *batch.values())),
                            'ambiguous fixture')
                    updated = row
                else:
                    updated = advance(old, row, now, hourly)
                detail = advance(target, row, now, hourly) if target else updated
                if old == updated and detail == target:
                    stats['deduplicated'] += 1
                    continue
                saved = hourly['direct_detail']('badminton', detail)
                if target:
                    saved.update({k: target[k] for k in ('aliasIds', 'tableKeys') if k in target})
            except ERRORS:
                stats['review'] += 1
                continue
            stats['added' if old is None else 'updated'] += 1
            changes[mid] = rows[mid] = updated
            details[mid], lookup[mid] = saved, mid
            clocks.append(row['checkedAt'])
        if changes:
            stats.update(observedAt=max(clocks, key=instant), retained=len(rows)-len(changes),
                         published=sum(r.get('provider') == 'AiScore' for r in rows.values()))
            result[day], dates[day], latest = revise_day(prior, entry, rows, changes, stats, now, hourly)
            sources = replace_receipt(sources, latest)
            report['changedDays'].append(day)
    for day, stats in report['days'].items():
        stats['published'] = sum(r.get('provider') == 'AiScore'
                                 for r in (result.get(day) or {}).get('matches', []))
    report.update({k: sum(s[k] for s in report['days'].values()) for k in COUNTERS})
    if not report['changedDays']:
        return boards, meta, history, report
    archive = sorted(details.values(), key=lambda r: (r.get('start') or '', r['id']), reverse=True)
    coverage = dict(history.get('coverage', {}), records=len(archive),
                    completed=sum(r.get('status') == 'completed' for r in archive),
                    confirmedResults=sum(r.get('status') == 'completed' and r.get('winner') in (1, 2)
                                         and not r.get('sourceConflicts') for r in archive))
    coverage.update({'from': min(r['date'] for r in archive), 'to': max(r['date'] for r in archive)})
    return result, dict(meta, dates=dates, sources=sources), dict(history, matches=archive, lookup=lookup,
                                                                 coverage=coverage), report
