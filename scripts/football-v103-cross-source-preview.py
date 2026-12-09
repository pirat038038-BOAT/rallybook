"""Read-only cross-provider metadata preview, with conflict quarantine."""
import argparse
import collections
import copy
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / 'scripts/football-v102-recovery-preview.py'))
A, R = M['A'], M['R']
FIELDS = ('country', 'round')

def preview(rows, day, now):
    ids = collections.Counter(r['id'] for r in rows
        if isinstance(r, dict) and A['text'](r.get('id')))
    originals = [r for r in rows if isinstance(r, dict)
        and A['text'](r.get('id')) and ids[r['id']] == 1
        and r.get('date') == day and not r.get('supplemental')
        and not r.get('sourceConflicts')
        and isinstance(r.get('fieldEvidence', {}), dict)
        and R['instant'](r.get('checkedAt'))
        and R['instant'](r['checkedAt']) <= now]
    candidates = copy.deepcopy(originals)
    R['recover'](candidates, now)
    changes, conflicts = [], []
    unresolved = collections.Counter()
    coverage = {k:dict(before=0, after=0, eligible=len(originals)) for k in FIELDS}
    for old, new in zip(originals, candidates):
        if new.get('roundConflict') and not old.get('roundConflict'):
            conflicts.append(old['id'])
        for field in FIELDS:
            before = A['text'](old.get(field)) and not (
                field == 'round' and old.get('roundConflict'))
            coverage[field]['before'] += int(bool(before))
            accepted = False
            if not before and not old.get(field) and A['text'](new.get(field)):
                proof = (new.get('fieldEvidence') or {}).get(field)
                if (R['valid_evidence'](proof)
                        and R['instant'](proof['checkedAt']) <= now
                        and proof['provider'] != old.get('provider')
                        and not (field == 'round' and new.get('roundConflict'))
                        and (field != 'country' or new.get('countryBasis') in ('league','venue'))):
                    change = dict(matchId=old['id'], field=field,
                                  value=new[field], evidence=proof)
                    if field == 'country':
                        change['countryBasis'] = new['countryBasis']
                    changes.append(change)
                    accepted = True
            projected = (before or accepted) and not (
                field == 'round' and new.get('roundConflict'))
            coverage[field]['after'] += int(bool(projected))
            if not projected:
                unresolved[field] += 1
    return dict(date=day, checkedAt=now.isoformat(), inputRows=len(rows),
        evaluatedRows=len(originals), excludedRows=len(rows)-len(originals),
        proposedCells=len(changes), changes=changes, roundConflictIds=conflicts,
        unresolved=dict(unresolved), coverage=coverage,
        apiRequests=0, writes=0, advisoryOnly=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date', required=True)
    args = p.parse_args()
    day = dt.date.fromisoformat(args.date).isoformat()
    board = A['read'](ROOT / 'dist/sports-daily/football' / (day + '.json.gz'))
    if board.get('sport') != 'football' or board.get('date') != day:
        raise ValueError('Board identity mismatch')
    print(json.dumps(preview(board['matches'], day, dt.datetime.now(A['TZ'])),
                     ensure_ascii=False))

if __name__ == '__main__':
    main()
