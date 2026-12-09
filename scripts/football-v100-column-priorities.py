"""Offline advisory coverage priorities; never changes retained data."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
A = runpy.run_path(str(ROOT / 'scripts/football-v913-column-audit.py'))

def report(rows, forms, day, now):
    if not isinstance(rows, list):
        raise ValueError('Expected board matches list')
    ids = collections.Counter(r['id'] for r in rows
        if isinstance(r, dict) and A['text'](r.get('id')))
    groups = collections.defaultdict(list)
    for r in rows:
        if (not isinstance(r, dict) or not A['text'](r.get('id'))
                or ids[r['id']] != 1 or r.get('date') != day
                or r.get('supplemental')):
            continue
        scope = tuple(r[k].strip() if A['text'](r.get(k)) else 'unknown'
                      for k in ('country', 'competition', 'gender'))
        groups[scope].append(r)
    gaps = []
    for scope, matches in groups.items():
        audit = A['measure'](matches, forms, day, now)
        for column, counts in audit['columns'].items():
            if counts['missing']:
                gaps.append(dict(country=scope[0], competition=scope[1],
                    gender=scope[2], column=column, fixtures=len(matches), **counts))
    gaps.sort(key=lambda g: (-g['missing'], g['coveragePct'],
        g['country'], g['competition'], g['gender'], g['column']))
    return dict(date=day, checkedAt=now.isoformat(), inputRows=len(rows),
        evaluatedRows=sum(map(len, groups.values())), scopes=len(groups),
        gaps=gaps, apiRequests=0, advisoryOnly=True,
        basis='Existing column audit eligibility; globally duplicated IDs excluded. Missing cells are not proof of provider availability or recoverability.')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date', required=True)
    args = p.parse_args()
    day = dt.date.fromisoformat(args.date).isoformat()
    board = A['read'](ROOT / 'dist/sports-daily/football' / (day + '.json.gz'))
    if board.get('date') != day or board.get('sport') != 'football':
        raise ValueError('Board identity mismatch')
    path = ROOT / 'dist/sports-detail/football/form' / (day + '.json.gz')
    forms = A['read'](path).get('matches', {}) if path.exists() else {}
    result = report(board['matches'], forms, day, dt.datetime.now(A['TZ']))
    result['formFilePresent'] = path.exists()
    print(json.dumps(result, ensure_ascii=False))

if __name__ == '__main__':
    main()
