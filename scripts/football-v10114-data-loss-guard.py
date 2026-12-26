"""Compare fixed football snapshots before publishing a refresh; no writes."""
import argparse
import datetime as dt
import json
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))
V=runpy.run_path(str(ROOT/'scripts/football-v101093-recovery-verification.py'))


def assess(before,after,started,finished):
    audit=A['compare'](before,after,started,finished)
    verification=V['verified_cells'](before,after,finished)
    reasons=[]
    if not before:
        reasons.append('noBaseline')
    if audit['missingAfterDates']:
        reasons.append('missingSnapshot')
    if audit['missingPreviouslyAvailableCells'] or verification['previouslyAvailableNowMissing']:
        reasons.append('previouslyAvailableCellsMissing')
    counts=audit['counts']
    for key in ('ambiguousDuplicateIds','fixture_absent_from_window',
                'snapshot_unavailable','identityChangedOrUnverified',
                'dateChangedOrUnbound','nonOverlappingSnapshot'):
        if counts.get(key,0):
            reasons.append(key)
    if audit['invalidBeforeRows'] or audit['invalidAfterRows']:
        reasons.append('invalidRows')
    if verification['structuralIssues']:
        reasons.append('structuralIssues')
    if verification['counts'].get('duplicateMatchIds') or verification['counts'].get('unverifiedOrChangedIdentity'):
        reasons.append('unverifiedCohort')
    if not counts.get('comparableFixtures'):
        reasons.append('noComparableFixtures')
    return dict(state='reviewRequired' if reasons else 'noDetectedRegression',
                reasons=sorted(set(reasons)),availabilityAudit=audit,
                verification=verification,canonicalWrites=0,networkRequests=0)


def timestamp(value):
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:
        raise ValueError('Timezone required')
    return t


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before-root',required=True,type=Path)
    p.add_argument('--after-root',required=True,type=Path)
    p.add_argument('--date',required=True,action='append',type=dt.date.fromisoformat)
    p.add_argument('--started-at',required=True,type=timestamp)
    p.add_argument('--finished-at',required=True,type=timestamp)
    p.add_argument('--strict',action='store_true')
    args=p.parse_args()
    days=sorted({d.isoformat() for d in args.date})
    before=A['capture'](days,args.before_root)
    after=A['capture'](days,args.after_root)
    report=assess(before,after,args.started_at,args.finished_at)
    absent=sorted(set(days)-before.keys())
    if absent:
        report['missingBaselineDates']=absent
        report['state']='reviewRequired'
        report['reasons'].append('requestedBaselineMissing')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(args.strict and report['state']=='reviewRequired')


if __name__=='__main__':
    raise SystemExit(main())
