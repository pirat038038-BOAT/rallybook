"""Offline rank recovery preview; do not replace existing standings."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT / 'scripts/football-v932-projected-coverage.py'))
A = P['A']

def preview(rows, form, day, now):
    ids = collections.Counter(r['id'] for r in rows
        if isinstance(r, dict) and A['text'](r.get('id')))
    eligible = [r for r in rows if isinstance(r, dict)
        and A['text'](r.get('id')) and ids[r['id']] == 1
        and r.get('date') == day and not r.get('sourceConflicts')
        and not r.get('supplemental') and r.get('kickoffConfirmed') is not False]
    projected, stats = P['project'](eligible, form, day, now)
    coverage = {s: dict(eligible=len(eligible), before=0, after=0) for s in ('A','B')}
    proposals = []
    def valid(rank):
        return A['count'](rank) and rank > 0
    for old, new in zip(eligible, projected):
        sides = [A['getside'](old.get('standings'), i) for i in range(2)]
        candidates = [A['getside'](new.get('standings'), i) for i in range(2)]
        for i, side in enumerate(('A','B')):
            existing = sides[i].get('rank')
            rank = candidates[i].get('rank')
            before = valid(existing)
            coverage[side]['before'] += int(before)
            accepted = False
            other = sides[1-i].get('rank')
            # Preserve existing values, and reject conflicting table context.
            if existing is None and valid(rank) and not (valid(other) and other == rank):
                c = candidates[i]
                if c.get('provider') == 'SportAPI.ai' and c != sides[i]:
                    context_ok = all(not s or all(s.get(k) is None or s[k] == c.get(k)
                        for k in ('scope','season','checkedAt','provider')) for s in sides)
                    if context_ok:
                        proposals.append(dict(matchId=old['id'], side=side, rank=rank,
                            evidence={k:c.get(k) for k in ('provider','source','scope','season','checkedAt')},
                            binding=P['B']['binding'](old)))
                        accepted = True
            coverage[side]['after'] += int(before or accepted)
    return dict(date=day, checkedAt=now.isoformat(), inputRows=len(rows),
        evaluatedRows=len(eligible), proposals=proposals, proposedCells=len(proposals),
        coverage=coverage, validation=stats, apiRequests=0, writes=0, advisoryOnly=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date', required=True)
    args = p.parse_args()
    day = dt.date.fromisoformat(args.date).isoformat()
    board = A['read'](ROOT / 'dist/sports-daily/football' / (day + '.json.gz'))
    if board.get('sport') != 'football' or board.get('date') != day:
        raise ValueError('Board identity mismatch')
    path = ROOT / 'dist/sports-detail/football/form' / (day + '.json.gz')
    form = A['read'](path) if path.exists() else {}
    print(json.dumps(preview(board['matches'], form, day, dt.datetime.now(A['TZ'])),
                     ensure_ascii=False))

if __name__ == '__main__':
    main()
