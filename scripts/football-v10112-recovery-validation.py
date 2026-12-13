"""Read-only validation of existing football archive recovery."""
import argparse
import copy
import datetime as dt
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT/'scripts/football-v10111-coverage-monitor.py'))
B = M['B']


def validate(board, archive, day, now):
    before = M['measure'](board['matches'], day, now)
    projected = copy.deepcopy(board)
    stats = B['bridge'](projected, archive, 'football', day, now)
    after = M['measure'](projected['matches'], day, now)
    protected = ('id','aId','bId','a','b','start','date','status','score','winner')
    issues = []
    if len(board['matches']) != len(projected['matches']):
        issues.append('fixtureCountChanged')
    lost = 0
    for old, new in zip(board['matches'], projected['matches']):
        if any(old.get(k) != new.get(k) for k in protected):
            issues.append('protectedFixtureFieldChanged')
        t = B['complete_existing'](old,'football',now)
        u = B['complete_existing'](new,'football',now)
        if t is not None and (u is None or u < t):
            lost += 1
    if lost:
        issues.append('validatedQuoteLostOrRegressed')
    if before['eligible'] != after['eligible']:
        issues.append('eligibleCohortChanged')
    if after['stored'] < before['stored'] or after['fresh'] < before['fresh']:
        issues.append('coverageRegressed')
    return dict(before=before, projected=after, archiveAvailable=stats.get('archiveAvailable'),
                lostQuotes=lost, issues=sorted(set(issues)), safePreview=not issues)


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
            if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
                result=dict(state='missingOrInvalidBoard')
            elif not all(isinstance(r,dict) for r in board['matches']):
                result=dict(state='invalidRows')
            else:
                result=validate(board,archive,day,now)
        except (OSError,ValueError,EOFError,TypeError,KeyError,AttributeError):
            result=dict(state='validationError')
        report.append(dict(date=day,**result))
    print(json.dumps(dict(checkedAt=now.isoformat(),canonicalWrites=0,networkRequests=0,days=report),indent=2))


if __name__=='__main__':
    main()
