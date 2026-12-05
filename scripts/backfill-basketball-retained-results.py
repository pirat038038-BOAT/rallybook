"""Offline retained basketball result recovery. Dry-run by default.
Use --apply in an isolated maintenance checkout or as a sequential step
in the existing refresh runner, never alongside another writer.
No API requests or modification of source snapshots.
"""
import argparse
import datetime as dt
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M'];P=B['P']

def run(day,dist,apply=False,now=None):
    src_path=dist/'basketball-api'/(day+'.json.gz')
    can_path=dist/'sports-daily'/'basketball'/(day+'.json.gz')
    src,ss=P['read_input'](M['read'],src_path,day,'matches')
    can,cs=P['read_input'](M['read'],can_path,day,'matches')
    result={'date':day,'sourceInputStatus':ss,'canonicalInputStatus':cs,'dryRun':not apply,'saved':False}
    if ss!='ok' or cs!='ok':return result
    result.update(B['recover_retained_results'](can,src,now if now is not None else dt.datetime.now(dt.timezone.utc)))
    if apply and result.get('status')=='ok' and result.get('changedFixtures'):
        M['save'](can_path,can)
        result['saved']=True
    return result

def recent_dates(now):
    """Exactly three Bangkok dates, matching the existing fixture refresh."""
    today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    return [(today-dt.timedelta(days=n)).isoformat() for n in (2,1,0)]

def run_recent(dist,apply=False,now=None):
    now=now if now is not None else dt.datetime.now(dt.timezone.utc)
    results=[]
    for day in recent_dates(now):
        result=run(day,dist,apply,now)
        if 'status' not in result and result['sourceInputStatus']=='missing' and result['canonicalInputStatus'] in ('missing','ok'):
            result['status']='no_retained_snapshot'
        results.append(result)
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    selection=parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--date',action='append',help='Explicit YYYY-MM-DD, repeat for more dates')
    selection.add_argument('--recent',action='store_true',help='Today and the two previous Bangkok dates')
    parser.add_argument('--apply',action='store_true',help='Write eligible missing canonical fields in a sequential maintenance step')
    args=parser.parse_args()
    if args.recent:results=run_recent(ROOT/'dist',args.apply)
    else:
        try:days=sorted(set(dt.date.fromisoformat(day).isoformat() for day in args.date))
        except ValueError:parser.error('Invalid date')
        results=[run(day,ROOT/'dist',args.apply) for day in days]
    failed=False
    for result in results:
        print('BASKETBALL_RETAINED_BACKFILL '+json.dumps(result,ensure_ascii=True),flush=True)
        failed=failed or result.get('status') not in ('ok','no_retained_snapshot')
    if failed:raise SystemExit(1)
