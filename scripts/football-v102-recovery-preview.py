"""Offline missing-only recovery preview; never writes data or calls providers."""
import argparse
import collections
import copy
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT / 'scripts/football-v100-column-priorities.py'))
R = runpy.run_path(str(ROOT / 'scripts/football-daily-field-recovery.py'))
A = P['A']

def preview(rows, day, now):
    ids = collections.Counter(r['id'] for r in rows
        if isinstance(r, dict) and A['text'](r.get('id')))
    changes = []
    unresolved = collections.Counter()
    eligible = 0
    for row in rows:
        if (not isinstance(row, dict) or not A['text'](row.get('id'))
                or ids[row['id']] != 1 or row.get('date') != day
                or row.get('supplemental') or row.get('sourceConflicts')):
            continue
        eligible += 1
        candidate = copy.deepcopy(row)
        R['recover_verified_competition_type'](candidate, now)
        for field, allowed in (('gender', ('men','women','mixed')),
                               ('discipline', ('teams',)),
                               ('round', tuple(R['ESPN_NATIVE_TITLED_ROUNDS'].values()))):
            if field=='round' and not candidate.get('round'):
                continue  # Round eligibility is separate; no inference on general fixtures.
            if row.get(field) in allowed:
                continue
            evidence = (candidate.get('fieldEvidence') or {})
            proof = evidence.get(field) if isinstance(evidence, dict) else None
            if (not row.get(field) and candidate.get(field) in allowed
                    and R['valid_evidence'](proof)
                    and R['instant'](proof['checkedAt']) <= now):
                changes.append(dict(matchId=row['id'], field=field,
                    value=candidate[field], evidence=proof))
            else:
                unresolved[field] += 1
    return dict(date=day, checkedAt=now.isoformat(), inputRows=len(rows),
        evaluatedRows=eligible, excludedRows=len(rows)-eligible,
        proposedCells=len(changes), changes=changes, unresolved=dict(unresolved),
        apiRequests=0, writes=0, advisoryOnly=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date', required=True)
    args = p.parse_args()
    day = dt.date.fromisoformat(args.date).isoformat()
    board = A['read'](ROOT / 'dist/sports-daily/football' / (day + '.json.gz'))
    if board.get('date') != day or board.get('sport') != 'football':
        raise ValueError('Board identity mismatch')
    print(json.dumps(preview(board['matches'], day, dt.datetime.now(A['TZ'])),
                     ensure_ascii=False))

if __name__ == '__main__':
    main()
