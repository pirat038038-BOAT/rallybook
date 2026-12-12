"""Read-only coverage audit of internal Rallybook reference ranking candidates."""
import argparse
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parent
S = runpy.run_path(str(ROOT / 'badmintonstatistics-daily-reference-store.py'))
R = runpy.run_path(str(ROOT / 'badmintonstatistics-daily-reference-readiness.py'))
O = S['O']

def audit(db, board, mapping, day, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if not pathlib.Path(db).is_file():
        raise ValueError('internal_ranking_archive_missing')
    report = O['project'](db, board, mapping, day, now)
    columns = {}
    for name, counts in report['columns'].items():
        n = counts['eligible']
        candidate = counts.get('fillable', 0)
        preserved = counts.get('preserved_non_null', 0)
        columns[name] = dict(eligible=n, newCandidates=candidate,
                             existingUnverified=preserved,
                             candidatePct=round(100*candidate/n, 2) if n else None,
                             outcomes=counts)
    return dict(status='internal_reference_audit', date=day.isoformat(),
                fixtureRows=report['fixtureRows'],
                reviewedFixtureRows=report['reviewedFixtureRows'],
                blockers=report['fixtureBlockers'], columns=columns,
                requestsAttempted=0, publicationEnabled=False,
                officialRankingVerified=False)

def main():
    p = argparse.ArgumentParser()
    for name in ('db', 'board', 'fixture-map'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--date', type=dt.date.fromisoformat, required=True)
    p.add_argument('--authorized-private-use', action='store_true', required=True)
    a = p.parse_args()
    try:
        db = S['P']['private_path'](a.db)
        mapping_path = S['P']['private_path'](a.fixture_map)
        with mapping_path.open('rb') as f:
            raw = f.read(S['P']['LIMIT']+1)
        if len(raw) > S['P']['LIMIT']:
            raise ValueError('input_limit')
        result = audit(db, O['Q']['read'](pathlib.Path(a.board)), json.loads(raw), a.date)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, S['sqlite3'].Error):
        print(json.dumps(dict(status='internal_reference_audit_unavailable',
                              requestsAttempted=0, publicationEnabled=False)))
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
