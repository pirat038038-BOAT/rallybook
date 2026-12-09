"""Apply missing cross-provider metadata only when current evidence is bound."""
import collections
import copy
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/football-v103-cross-source-preview.py'))
R=C['R']

def valid_team_ids(row):
    ids=[row.get(k) for k in ('aId','bId')]
    return (all(type(v) in (str,int) and str(v).strip().lower() not in
                ('','0','-1','-2','none','null','unknown','undefined') for v in ids)
            and str(ids[0])!=str(ids[1]))

def apply(rows,day,now):
    preview=C['preview'](rows,day,now)
    counts=collections.Counter(r['id'] for r in rows if isinstance(r,dict)
        and isinstance(r.get('id'),str))
    by_id={r['id']:r for r in rows if isinstance(r,dict)
        and isinstance(r.get('id'),str) and counts[r['id']]==1}
    # Freeze source observations so fields added during this pass cannot
    # become independent source evidence for another proposal.
    originals=copy.deepcopy(by_id)
    applied=collections.Counter()
    skipped=collections.Counter()
    conflicts=set(preview['roundConflictIds'])
    for change in preview['changes']:
        field=change['field'];mid=change['matchId'];proof=change['evidence']
        row=by_id.get(mid);before=originals.get(mid)
        source=originals.get(proof.get('sourceMatchId'))
        if (field not in ('country','round') or not row or not source
                or not valid_team_ids(row) or not valid_team_ids(source)
                or not R['eligible'](before) or not R['eligible'](source)
                or R['key'](before)!=R['key'](source)
                or not R['compatible'](before,source)
                or row.get(field) or field in (row.get('fieldEvidence') or {})
                or not isinstance(row.get('fieldEvidence',{}),dict)
                or not isinstance(source.get('fieldEvidence',{}),dict)
                or R['proof'](source,field)!=proof
                or not R['valid_evidence'](proof)
                or R['instant'](proof['checkedAt'])>now
                or R['field_value'](source,field)!=change['value']):
            skipped['unverified_or_existing']+=1
            continue
        if field=='round' and (mid in conflicts or row.get('roundConflict') or source.get('roundConflict')):
            skipped['round_conflict']+=1
            continue
        if field=='country':
            basis=change.get('countryBasis')
            if basis not in ('league','venue') or basis!=source.get('countryBasis') or row.get('countryBasis') not in (None,'',basis):
                skipped['country_basis_conflict']+=1
                continue
        row[field]=change['value']
        row.setdefault('fieldEvidence',{})[field]=copy.deepcopy(proof)
        if field=='country':
            row['countryBasis']=basis
        applied[field]+=1
    return dict(date=day,checkedAt=now.isoformat(),mode='verified_missing_only',
        evaluatedRows=preview['evaluatedRows'],proposedCells=preview['proposedCells'],
        appliedCells=sum(applied.values()),appliedByField=dict(applied),
        skipped=dict(skipped),roundConflictIds=sorted(conflicts),
        apiRequests=0,independentWrites=0)
