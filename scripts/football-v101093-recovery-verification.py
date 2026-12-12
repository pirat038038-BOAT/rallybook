"""Compare an exact Football cohort across refresh and verify recovered cells."""
from collections import Counter
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / 'scripts/football-v101091-auto-recovery.py'))
A = R['A']


def cell_values(row, now):
    """Return eligible stored cells, plus structural and freshness signals."""
    cells, issues, match_time = {}, set(), A['stamp'](row.get('start'))
    for field in (*R['META'], 'status'):
        value = row.get(field)
        if field == 'time' and (not match_time or row.get('kickoffConfirmed') is False
                                or value != match_time.astimezone(A['TZ']).strftime('%H:%M')):
            value = None
        if (field == 'gender' and (not isinstance(value, str) or value not in R['GENDER'])
                or field == 'round' and row.get('roundConflict')):
            value = None
        if field == 'status' and (not isinstance(value, str) or value not in R['STATUS']):
            value = None
        cells[field] = value if A['text'](value) else None

    for i, side in enumerate(('A', 'B')):
        table = A['getside'](row.get('standings'), i)
        invalid_id = bool(table) and table.get('provider') == row.get('provider') and str(table.get('teamId')) != str(row.get(('aId', 'bId')[i]))
        if invalid_id:
            issues.add('standing_team_binding_' + side)
        for view in R['VIEWS']:
            values = R['standing_values'](table, view)
            if not R['valid_stats'](values):
                issues.add('standing_arithmetic_or_value_' + view + side)
            for stat in R['STATS']:
                cells[f'{view}.{stat}{side}'] = (values or {}).get(stat)

    state = row.get('status')
    score = row.get('score')
    if state in ('live', 'completed'):
        cells['score'] = list(map(int, score)) if A['pair'](score) else None
    if state == 'completed':
        winner = row.get('winner')
        cells['winner'] = winner if type(winner) in (str, int) and winner in (1, 2, 'draw') else None
        # Require the same explicit period evidence as the recovery engine.
        for f in ('firstHalf', 'secondHalf'):
            cells[f] = None
        meta = A['obj'](row.get('matchMetadata'))
        if meta.get('regulationHalves'):
            candidate = deepcopy(row)
            candidate['matchMetadata'].pop('regulationHalves')
            if R['NATIVE']['retain_regulation_halves'](candidate, row, now):
                a, b = meta['regulationHalves']['scores']
                cells['firstHalf'], cells['secondHalf'] = [a[0], b[0]], [a[1], b[1]]
            else:
                issues.add('invalid_regulation_halves')

    if state not in ('cancelled', 'postponed', 'abandoned', 'walkover'):
        current = A['obj'](row.get('priceInfo'))
        prices = A['seq'](row.get('prices'))
        if len(prices) != 2 or not current:
            prices = [None, None]
        cells.update({f'price{k}': v if A['price'](v) else None
                      for k, v in zip(('A', 'X', 'B'), (prices[0], current.get('draw'), prices[1]))})
        for field, keys in R['MARKETS'].items():
            quote = A['obj'](row.get(field))
            cells[field] = quote if all(A['price'](A['obj'](quote.get('prices')).get(k)) for k in keys) else None

    fresh = set()
    enabled_freshness = set()
    if state in ('scheduled', 'live'):
        for f in ('priceA', 'priceX', 'priceB', *R['MARKETS']):
            enabled_freshness.add(f)
            quote = A['obj'](row.get('priceInfo') if f.startswith('price') else row.get(f))
            at = A['stamp'](quote.get('checkedAt'))
            if quote and (at is None or at > now):
                issues.add('invalid_odds_timestamp')
            if (cells.get(f) is not None and at and dt.timedelta(0) <= now-at <= dt.timedelta(hours=1)
                    and quote.get('stage') == ('inplay' if state == 'live' else 'prematch')
                    and quote.get('period') == ('match-inplay' if state == 'live' else 'match')
                    and not quote.get('retainedPrematch')
                    and f not in A['obj'](row.get('retainedRecovery'))
                    and quote.get('phase') not in ('open', 'opening', 'close', 'closing', 'previous', 'final')
                    and quote.get('observationBasis') != 'last_price_change'):
                fresh.add(f)
    checked_at = A['stamp'](row.get('checkedAt'))
    if not match_time or not checked_at or checked_at > now:
        issues.add('invalid_fixture_timestamp')
    return cells, issues, fresh, enabled_freshness


def verified_cells(before, after, now, planned=None, rejects=None):
    left, right = R['index'](before), R['index'](after)
    count = Counter()
    lost, gained, verified, structural, freshness, eligible_freshness = (Counter() for _ in range(6))
    planned = planned or {}
    for mid in left.keys() | right.keys():
        first, second = left.get(mid, ()), right.get(mid, ())
        if len(first) > 1 or len(second) > 1:
            count['duplicateMatchIds'] += 1
            continue
        if not first or not second:
            count['fixturesOnlyAfter' if second else 'fixturesOnlyBefore'] += 1
            continue
        d1, old = first[0]
        d2, new = second[0]
        key = R['binding'](old, d1)
        new_key = R['binding'](new, d2)
        if key is None or key != new_key or not R['same_metadata'](old, new):
            count['unverifiedOrChangedIdentity'] += 1
            if (old.get('aId'), old.get('bId')) != (new.get('aId'), new.get('bId')):
                structural['orderedTeamsChanged'] += 1
            if key and new_key and key[-2:] != new_key[-2:]:
                structural['competitionOrSeasonChanged'] += 1
            if not A['stamp'](old.get('start')) or not A['stamp'](new.get('start')):
                structural['invalidKickoff'] += 1
            elif old.get('sourceConflicts') or new.get('sourceConflicts'):
                structural['sourceConflict'] += 1
            continue
        count['comparedFixtures'] += 1
        left_cells, _, _, _ = cell_values(old, now)
        right_cells, issues, fresh, fresh_possible = cell_values(new, now)
        structural.update(issues)
        freshness.update(fresh)
        eligible_freshness.update(fresh_possible)
        planned_entry = planned.get(mid)
        flagged = A['obj'](new.get('retainedRecovery'))
        expected, planned_flags = {}, {}
        if planned_entry and planned_entry[0] == d2:
            expected = cell_values(planned_entry[1], now)[0]
            planned_flags = A['obj'](planned_entry[1].get('retainedRecovery'))
        for field in left_cells.keys() & right_cells.keys():
            a, b = left_cells[field], right_cells[field]
            count['comparableCells'] += 1
            count['missingBefore'] += a is None
            count['missingAfter'] += b is None
            if a is not None and b is None:
                lost[field] += 1
            elif a is None and b is not None:
                gained[field] += 1
        applied = {field for field in right_cells.keys() & planned_flags.keys()
                   if flagged.get(field) == planned_flags[field]}
        if any(right_cells[field] is None or expected.get(field) != right_cells[field] for field in applied):
            structural['recovered_value_mismatch'] += 1
        else:
            verified.update(applied)
    count['invalidBeforeRows'] = sum(len(doc['matches']) for doc in before.values()) - sum(map(len, left.values()))
    count['invalidAfterRows'] = sum(len(doc['matches']) for doc in after.values()) - sum(map(len, right.values()))
    denominator = count['comparableCells']
    for stage in ('Before', 'After'):
        count.setdefault('missing' + stage, 0)
    return dict(checkedAt=now.isoformat(), scope='same unique fixture binding and mutually eligible cells',
                counts=dict(count), newlyAvailableByColumn=dict(gained), lostByColumn=dict(lost),
                verifiedRecoveredByColumn=dict(verified), verifiedRecoveredCells=sum(verified.values()),
                newlyAvailableCells=sum(gained.values()), previouslyAvailableNowMissing=sum(lost.values()),
                rejectedRecoveryCandidates=rejects or {}, structuralIssues=dict(structural),
                oddsFreshness={k: dict(fresh=freshness[k], eligible=n) for k, n in eligible_freshness.items()},
                storedCoveragePct={k.lower(): round(100*(denominator-count['missing'+k])/denominator, 2)
                                   if denominator else None for k in ('Before','After')}, networkRequests=0)


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before-root', required=True, type=Path)
    parser.add_argument('--after-root', required=True, type=Path)
    parser.add_argument('--date', required=True, type=dt.date.fromisoformat, action='append')
    args = parser.parse_args()
    days = [d.isoformat() for d in args.date]
    capture = runpy.run_path(str(ROOT / 'scripts/football-v10102-data-loss-audit.py'))['capture']
    print(json.dumps(verified_cells(capture(days, args.before_root), capture(days, args.after_root),
                                    dt.datetime.now(dt.timezone.utc)), ensure_ascii=False, sort_keys=True))
