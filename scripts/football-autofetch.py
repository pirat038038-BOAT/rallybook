"""Recover the Bangkok football board independently of the shared sports refresh."""
import argparse
import copy
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
SOURCE = runpy.run_path(str(ROOT / 'scripts/football-autofetch-source.py'))
H = SOURCE['H']
GATE = runpy.run_path(str(ROOT / 'scripts/tennis-hourly-schedule-gate.py'))
TZ = H['TZ']
STATE = 'data/football-auto-state.json'
INDEX = H['INDEX']
HISTORY = H['FOOTBALL_ARCHIVE'] + '/history.json.gz'


def read(path, default):
    try:
        return H['load'](path.read_bytes(), path.suffix == '.gz')
    except FileNotFoundError:
        return default


def fresh(index, doc, now):
    """A different sport's success or a saved pre-midnight schedule cannot suppress today."""
    day = now.date().isoformat()
    observed = H['instant'](doc.get('attemptedAt'))
    outcome = doc.get('hourlyRecovery')
    if (not observed or observed > now or observed.astimezone(TZ).date() != now.date()
            or not isinstance(outcome, dict) or outcome.get('observedAt') != doc.get('attemptedAt')
            or outcome.get('matches') != len(doc['matches'])
            or doc.get('connectionStatus') not in ('ok', 'partial')):
        return False
    health = {'sports': {'football': {day: outcome}}}
    proof = GATE['football_attempt'](index, health, observed, now)
    # An empty feed can recover within the hour, so check it again sooner.
    return proof == 'recovered' or (proof == 'verified_empty' and now - observed < GATE['FOOTBALL_RETRY_INTERVAL'])


def compress(doc):
    return gzip.compress(H['encoded'](doc), mtime=0)


def bundle(root, index, prior, rows, reports, now, finished):
    """Build a single validated publication. Leave the shared refresh clock untouched."""
    day, stamp = now.date().isoformat(), now.isoformat()
    dist = root / 'dist'
    if not rows or any(r.get('checkedAt') != stamp or r.get('provider') not in ('ESPN', 'Scores24')
                       or r.get('sport', 'football') != 'football' for r in rows):
        raise ValueError('unverified_rows')
    candidate = dict(sport='football', date=day, attemptedAt=stamp, matches=rows, connectionStatus='partial')
    evidence = dict(lastAttemptAt=stamp, sources=reports, dates={day: dict(matches=len(rows), checkedAt=stamp)})
    history = H['load']((dist / HISTORY).read_bytes(), True)
    doc, entry, updated, sources, outcome = H['merge_day'](
        'football', day, finished, prior, candidate, evidence, history)
    meta = index['sports']['football']
    meta['dates'][day] = entry
    meta['sources'] = [r for r in meta['sources'] if r.get('date') != day] + sources
    meta.update(lastAttemptAt=stamp, connectionStatus=doc['connectionStatus'], coverage=doc['coverage'])
    if not fresh(index, doc, finished):
        raise ValueError('unverified_publication')
    checks = H['PLAN']['preflight']('football', day, finished, meta, doc, updated, prior)
    # A validated ESPN spillover is a partial board by design. Its native
    # fixture IDs and kickoffs were verified by merge_day and fresh above.
    if set(checks['blockers']) - {'no_positive_dated_source_evidence'}:
        raise ValueError('invalid_fixture_publication')
    assets = {INDEX: H['encoded'](index)}
    if updated is not history:
        assets[HISTORY] = compress(updated)
        H['refresh_football_master'](assets, lambda name: (dist / name).read_bytes())
    form_path = f'sports-detail/football/form/{day}.json.gz'
    try:
        previous = read(root / H['PREVIOUS_FILE'], {})
        saved = read(dist / form_path, {'matches': {}})
        form, stats = H['recover_form']('football', doc, saved, updated, previous, finished)
        if form != saved:
            assets[form_path] = compress(form)
        outcome['teamForm'] = stats
    except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError, IndexError) as exc:
        outcome['teamForm'] = {'state': 'retained', 'reason': type(exc).__name__}
    assets[f'sports-daily/football/{day}.json.gz'] = compress(doc)
    return {'dist/' + name: raw for name, raw in assets.items()}, outcome


def cycle(root, clock, collect=SOURCE['collect']):
    now = clock().astimezone(TZ)
    day = now.date().isoformat()
    index = H['load']((root / 'dist' / INDEX).read_bytes())
    meta = index['sports']['football']
    prior = read(root / f'dist/sports-daily/football/{day}.json.gz', dict(sport='football', date=day, matches=[]))
    count = len(H['board_rows'](prior, 'football', day))
    if meta['dates'].get(day, {}).get('matches', count) != count:
        raise ValueError('index_board_count_mismatch')
    report = dict(date=day, checkedAt=now.isoformat(), before=count)
    if fresh(index, prior, now):
        return {}, dict(report, state='already_verified', observedAt=prior['attemptedAt'])
    last = read(root / STATE, {})
    checked = H['instant'](last.get('checkedAt'))
    if (checked and checked.astimezone(TZ).date() == now.date()
            and dt.timedelta(0) <= now - checked < GATE['FOOTBALL_RETRY_INTERVAL']):
        return {}, dict(report, state='retry_cooldown')
    prior_policy = read(root / H['BACKOFF'], {})
    policy = copy.deepcopy(prior_policy)
    rows, reports = collect(now, clock, backoff=policy)
    finished = clock().astimezone(TZ)
    report['sources'] = [{k: r[k] for k in ('provider', 'date', 'status', 'accepted', 'matches', 'rejected')
                          if k in r} for r in reports]
    assets = {}
    if finished.date() != now.date() or finished < now:
        report.update(state='retained', reason='clock_changed')
    elif not rows:
        report.update(state='retained', reason='no_verified_fixtures')
    else:
        try:
            assets, outcome = bundle(root, index, prior, rows, reports, now, finished)
            report.update(outcome)
        except ValueError as exc:
            if str(exc) not in ('no_verified_fixture_advance', 'no_verified_source_for_day',
                                'inconsistent_or_stale_board', 'unverified_rows', 'unverified_publication'):
                raise
            report.update(state='retained', reason=str(exc))
    retained = H['retain_backoff'](prior_policy, policy, finished)
    if retained != prior_policy:
        assets[H['BACKOFF']] = H['encoded'](retained)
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
    print(json.dumps(report, ensure_ascii=False))
    if not args.apply or not assets:
        return
    commit = H['push_assets'](base, assets)
    if commit and any(path.startswith('dist/') for path in assets):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as handle:
            print('commit=' + commit, file=handle)


if __name__ == '__main__':
    main()
