"""Read-only football source fallback planning, without provider requests."""
import argparse
import collections
import datetime as dt
import json
import runpy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v10111-coverage-monitor.py'))
D=runpy.run_path(str(ROOT/'scripts/football-v101061-odds-gap-diagnostics.py'))
B=M['B']
ACTIONS={
    'fresh_archive_not_on_daily':(1,'validate_archive_projection'),
    'complete_archive_stale':(2,'review_retained_quote_then_refresh'),
    'partial_or_conflicting_sets':(3,'review_complete_same_book_triplet'),
    'archive_records_rejected':(4,'review_source_identity_and_stage'),
    'no_archive_1x2_records':(5,'review_approved_source_availability'),
    'archive_missing':(6,'check_archive_ingestion'),
}


def plan(board,archive,day,now):
    report=D['diagnose'](board,archive,day,now)
    coverage=M['measure'](board['matches'],day,now)
    queue=[]
    for fixture in report['missingFixtures']:
        priority,action=ACTIONS[fixture['reason']]
        queue.append(dict(**fixture,priority=priority,action=action,
                          requiresNetwork=action in ('review_retained_quote_then_refresh','review_approved_source_availability'),
                          automaticWriteAllowed=False))
    queue.sort(key=lambda r:(r['priority'],r['country'],r['competition'],r['matchId']))
    counts=collections.Counter(r['action'] for r in queue)
    return dict(coverage=coverage,diagnosticEligible=report['overall']['eligible'],
                cohortCountsAgree=coverage['eligible']==report['overall']['eligible'] and coverage['eligible']-coverage['fresh']==len(queue),
                actions=dict(counts),queue=queue,providerEvidence=report['byQuoteProvider'],
                excludedQuoteLegs=report['excludedQuoteLegs'],
                note='Provider evidence is historical observation, not live availability. All actions are review candidates.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days',type=int,default=7,choices=range(1,32))
    p.add_argument('--dist',type=Path,default=ROOT/'dist')
    args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    today=now.astimezone(M['TZ']).date()
    report=[]
    for i in range(args.days):
        day=(today+dt.timedelta(days=i)).isoformat()
        try:
            board=B['read'](args.dist/'sports-daily'/'football'/(day+'.json.gz'))
            archive=B['read'](args.dist/'odds-history'/'football'/(day+'.json.gz'))
            result=dict(state='missingBoard') if board is None else plan(board,archive,day,now)
        except (OSError,ValueError,EOFError,TypeError,KeyError,AttributeError):
            result=dict(state='diagnosticError')
        report.append(dict(date=day,**result))
    print(json.dumps(dict(checkedAt=now.isoformat(),networkRequests=0,canonicalWrites=0,days=report),indent=2))


if __name__=='__main__':
    main()
