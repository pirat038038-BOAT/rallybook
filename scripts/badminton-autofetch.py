"""Bangkok badminton catch-up job. Run on main after the shared refresh.

Reuse dated receipts, enforce public-source budgets and only publish
verified changes via the existing guarded Git writer.
"""
import argparse
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import runpy
import time
import urllib.error

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
H = runpy.run_path(str(HERE/'hourly-sport-recovery.py'))
R = runpy.run_path(str(HERE/'refresh-sports-daily.py'))
P = H['RECEIPTS']
CLUB = runpy.run_path(str(HERE/'badminton-club-collector.py'))
PUBLISH = runpy.run_path(str(HERE/'badminton-club-publish.py'))['publish']
TZ = H['TZ']
INDEX = 'dist/' + H['INDEX']
DETAIL = 'dist/sports-detail/badminton/history.json.gz'
PREFIX = 'dist/sports-daily/badminton/'
STATE = 'data/badminton-auto-state.json'
RECEIPTS = 'data/badminton-fixture-receipts.json'
BACKOFF = H['BACKOFF']
ERRORS = (OSError, TypeError, ValueError, KeyError, AttributeError, IndexError, OverflowError, EOFError)


def recent(stamp, now):
    value = P['instant'](stamp)
    return bool(value and value.astimezone(TZ).date() == now.astimezone(TZ).date()
                and dt.timedelta(0) <= now-value < dt.timedelta(minutes=50))


def plan(now, state, receipts):
    """One attempt per window. Midnight always starts a different Bangkok day."""
    today = now.astimezone(TZ).date()
    if recent(state.get('checkedAt'), now):
        return None
    calls = []
    # Only fill omitted dated slots, plus one rotating older date to catch late results.
    for offset in (0, 1, -1, -2, -3 - state.get('rotation', 0) % 4):
        day = str(today + dt.timedelta(days=offset))
        entries = {e['provider']: e for e in receipts.get('days', {}).get(day, [])}
        for provider in (('Betapilive', 'Scores24') if offset >= 0 else ('Scores24',)):
            entry = entries.get(provider, {})
            if recent(entry.get('checkedAt'), now):
                continue
            if recent(receipts.get('attemptedAt'), now):
                if entry.get('status') in ('failed', 'empty', 'ok', 'partial', 'invalid'):
                    continue
            calls.append((provider, day))
    return calls


def dated(provider, day, now, deadline):
    if provider == 'Betapilive':
        return R['EXPANDED']['beta_fetch']('badminton', day, deadline)
    return R['badminton_scores24_fetch'](day, now.isoformat(), deadline)


def public_boards(calls, clock, get=dated):
    deadline = time.monotonic() + 65
    rows, reports, blocked = [], [], set()
    for provider, day in calls:
        if provider in blocked or time.monotonic() >= deadline:
            reports.append(dict(provider=provider, date=day, status='deferred'))
            continue
        try:
            group, report = get(provider, day, clock(), deadline)
            if report['provider'] != provider or report['date'] != day:
                raise ValueError('source scope')
            P['record_crossings'](group, report)
            reports.append(report)
            if not report.get('retainedObservation'):
                rows.extend(group)
        except ERRORS as error:
            if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403, 429):
                blocked.add(provider)
            reports.append(dict(provider=provider, date=day, status=R['badminton_public_failure_status'](error)))
    return P['reconcile_crossings'](rows, reports), reports


def update_dates(rows, reports, boards, meta, history, receipts, now):
    """Use the same receipt, collision, result and detail rules as the main job."""
    stats, changed = {}, set()
    today = str(now.astimezone(TZ).date())
    for day, prior in list(boards.items()):
        observed = [r for r in rows if r['date'] == day]
        direct = [r for r in reports if r.get('date') == day]
        if not direct and not observed:
            continue
        clean = R['deduplicate'](observed)
        counters = P['primary'](day, reports, observed, clean, now)
        sources = {r['provider'] for r in direct}
        sources.update(m['provider'] for m in observed)
        previous = [*prior.get('sourcePipeline', []), *receipts.get(day, [])]
        pipeline = {r['provider']: dict(r) for r in previous}
        for item in counters:
            if item['provider'] in sources:
                pipeline[item['provider']] = item
        info = stats[day] = dict(state='retained')
        if clean:
            stamp = max((r['checkedAt'] for r in clean), key=P['instant'])
            candidate = dict(date=day, sport='badminton', matches=clean, attemptedAt=stamp,
                             sourcePipeline=list(pipeline.values()), connectionStatus='partial')
            days = {day: dict(meta['dates'].get(day, {}), checkedAt=stamp, matches=len(clean))}
            try:
                board, entry, details, verified, outcome = H['merge_day'](
                    'badminton', day, now, prior, candidate, dict(sources=reports, dates=days), history)
            except ValueError:
                info['state'] = 'held_for_review'
            else:
                def preserve(items):
                    return [r for r in items if r.get('date') != day or r.get('provider') not in sources
                            or r.get('scope') == 'club_events'] + verified
                board['sourceHealth'] = preserve(prior.get('sourceHealth', []))
                meta['dates'][day] = entry
                meta['sources'] = preserve(meta.get('sources', []))
                boards[day], history = board, details
                changed.add(day)
                pipeline = {r['provider']: r for r in board['sourcePipeline']}
                info.update(outcome)
        for provider, item in pipeline.items():
            item['published'] = sum(r['provider'] == provider for r in boards[day]['matches'])
        info['sources'] = [r for p, r in pipeline.items() if p in sources]
        if day >= today:
            receipts[day] = list(pipeline.values())
    return history, stats, changed


def cycle(root, clock, get=dated, collect=CLUB['collect']):
    read = P['read']
    now = clock().astimezone(TZ)
    today = now.date()
    state = read(root/STATE, {})
    attempts = read(root/RECEIPTS, {})
    calls = plan(now, state, attempts)
    if calls is None:
        return {}, {'status': 'recent_badminton_attempt'}
    index, history = read(root/INDEX), read(root/DETAIL)
    meta = index['sports']['badminton']
    boards = {}
    for offset in range(-6, 2):
        day = str(today+dt.timedelta(days=offset))
        board = read(root/(PREFIX+day+'.json.gz'), dict(sport='badminton', date=day, matches=[]))
        rows = H['board_rows'](board, 'badminton', day)
        if meta['dates'].get(day, {}).get('matches', len(rows)) != len(rows):
            raise ValueError('inconsistent daily index')
        boards[day] = board
    counts = {day: len(b['matches']) for day, b in boards.items()}
    saved = read(root/BACKOFF, {})
    rows, reports = public_boards(calls, clock, get)
    # A positive board can be reused for link discovery. Never retry a
    # failed rolling request through another route in the same window.
    receipts = {k:[dict(item) for item in v] for k,v in attempts.get('days', {}).items() if k in boards and k >= str(today)}
    last = next((x for x in receipts.get(str(today), []) if x['provider'] == 'AiScore'), {})
    rolling = not (recent(last.get('checkedAt'), now) or recent(attempts.get('rollingCheckedAt'), now)
                   or recent(attempts.get('attemptedAt'), now) and last.get('status') in ('failed', 'invalid'))
    retry = saved.get('www.aiscore.com', {}).get('retryAfter', 0)
    if not rolling and last.get('status') in ('failed', 'invalid'):
        retry = max(retry, now.timestamp()+60)
    try:
        native, checks, captures, scan = collect(meta, boards, state.get('club', {}), clock(),
                                                 rolling=rolling, retry_after=retry)
    except ERRORS as exc:
        native, checks, captures, scan = [], [], [], dict(status='failed', reason=type(exc).__name__)
    if checks:
        scan['rolling'] = {k: checks[0][k] for k in ('checkedAt', 'listedMatches', 'matches', 'status')
                           if k in checks[0]}
        proofs = P['aiscore_receipts'](native, checks[0])
        reports.extend(proofs)
        rows.extend(r for r in native if P['aiscore_bound'](r, proofs))
    elif rolling and scan.get('status') in ('failed', 'invalid'):
        reports.append(dict(date=str(today), provider='AiScore', status=scan['status']))
    finished = clock().astimezone(TZ)
    updated = read(root/BACKOFF, {})
    if scan.get('retryAfter'):
        updated.setdefault('www.aiscore.com', {})['retryAfter'] = scan['retryAfter']
    policy = H['retain_backoff'](saved, updated, finished)
    assets = {}
    if policy != saved:
        assets[BACKOFF] = H['encoded'](policy)
    if scan.get('cooldown'):
        meta['publicAiScoreCooldown'] = scan['cooldown']
    history, observations, changes = update_dates(rows, reports, boards, meta, history, receipts, finished)
    boards, meta, history, publication = PUBLISH(captures, boards, meta, history, finished)
    changes.update(publication['changedDays'])
    for day in publication['changedDays']:
        if day >= str(today):
            updated = {r['provider']: r for r in receipts.get(day, [])}
            updated['AiScore'] = next(r for r in boards[day]['sourcePipeline'] if r['provider'] == 'AiScore')
            receipts[day] = list(updated.values())
    if changes:
        for day in sorted(changes):
            board = boards[day]
            rows = H['board_rows'](board, 'badminton', day)
            if not counts[day] <= len(rows) == meta['dates'][day]['matches'] or not rows:
                raise ValueError('invalid badminton projection')
            assets[PREFIX+day+'.json.gz'] = gzip.compress(H['encoded'](board), mtime=0)
        assets[DETAIL] = gzip.compress(H['encoded'](history), mtime=0)
        if str(today) in changes:
            meta.update(lastAttemptAt=boards[str(today)]['attemptedAt'], connectionStatus='partial')
    if changes or scan.get('cooldown'):
        index['sports']['badminton'] = meta
        assets[INDEX] = H['encoded'](index)
    # Count all retained providers even when the latest shared attempt failed.
    for day, items in receipts.items():
        for item in items:
            item['published'] = sum(r['provider'] == item['provider'] for r in boards[day]['matches'])
    if receipts != attempts.get('days', {}):
        assets[RECEIPTS] = H['encoded'](dict(days=receipts, attemptedAt=now.isoformat()))
    report = dict(checkedAt=now.isoformat(), rotation=(state.get('rotation', 0)+1) % 4,
                  club=scan, observations=observations, publication=publication,
                  days={day:dict(before=counts[day], after=len(doc['matches'])) for day,doc in boards.items()})
    assets[STATE] = H['encoded'](report)
    return assets, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='publish through GitHub Actions on main')
    args = parser.parse_args()
    if args.apply and (os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('GITHUB_REF') != 'refs/heads/main'
                       or os.getenv('GITHUB_REPOSITORY') != 'pirat038038-BOAT/rallybook'):
        raise SystemExit('Authorized main workflow only')
    base = H['git']('rev-parse', 'HEAD').decode().strip() if args.apply else None
    assets, report = cycle(ROOT, lambda: dt.datetime.now(TZ))
    print(json.dumps({k:v for k,v in report.items() if k != 'club'} |
                     {'club': {k:v for k,v in report.get('club', {}).items() if k != 'lastDetails'}}))
    if not args.apply or not assets:
        return
    commit = H['push_assets'](base, assets)
    if commit and any(path.startswith('dist/') for path in assets):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as handle:
            print('commit='+commit, file=handle)


if __name__ == '__main__':
    main()
