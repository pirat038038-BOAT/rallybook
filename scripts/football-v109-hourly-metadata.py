"""Apply only verified missing football metadata; no requests or independent writes."""
import collections
import copy
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = runpy.run_path(str(ROOT/'scripts/football-v102-recovery-preview.py'))
R = P['R']

def apply(rows, day, now):
    counts = collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and isinstance(r.get('id'),str))
    by_id = {r['id']:r for r in rows if isinstance(r,dict)
        and isinstance(r.get('id'),str) and counts[r['id']]==1}
    safe = [r for r in by_id.values() if 'fieldEvidence' not in r or isinstance(r['fieldEvidence'],dict)]
    preview = P['preview'](safe, day, now)
    applied = collections.Counter()
    for change in preview['changes']:
        row = by_id.get(change['matchId'])
        field = change['field']
        if not row or field not in ('gender','discipline','round') or row.get(field) or row.get('sourceConflicts') or row.get('supplemental'):
            continue
        evidence = row.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence,dict):
            continue
        # Recompute against the current fixture; never accept a detached proposal.
        candidate = copy.deepcopy(row)
        R['recover_verified_competition_type'](candidate,now)
        proof = (candidate.get('fieldEvidence') or {}).get(field)
        if candidate.get(field)!=change['value'] or proof!=change['evidence'] or not R['valid_evidence'](proof):
            continue
        row[field]=candidate[field]
        if evidence is None:
            row['fieldEvidence']={}
        row['fieldEvidence'][field]=copy.deepcopy(proof)
        applied[field]+=1
    return dict(mode='verified_missing_only',date=day,checkedAt=now.isoformat(),
        evaluatedRows=preview['evaluatedRows'],proposedCells=preview['proposedCells'],
        appliedCells=sum(applied.values()),appliedByField=dict(applied),
        apiRequests=0,independentWrites=0)
