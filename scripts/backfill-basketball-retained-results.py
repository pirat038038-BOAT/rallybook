"""Offline retained basketball result recovery. Dry-run by default.
Use --apply only in an isolated maintenance checkout, not during a refresh.
No API requests or modification of source snapshots.
"""
import argparse
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M'];P=B['P']

def run(day,dist,apply=False):
    src_path=dist/'basketball-api'/(day+'.json.gz')
    can_path=dist/'sports-daily'/'basketball'/(day+'.json.gz')
    src,ss=P['read_input'](M['read'],src_path,day,'matches')
    can,cs=P['read_input'](M['read'],can_path,day,'matches')
    result={'date':day,'sourceInputStatus':ss,'canonicalInputStatus':cs,'dryRun':not apply,'saved':False}
    if ss!='ok' or cs!='ok':return result
    result.update(B['recover_retained_results'](can,src,dt.datetime.now(dt.timezone.utc)))
    if apply and result.get('status')=='ok' and result.get('changedFixtures'):
        M['save'](can_path,can)
        result['saved']=True
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date',action='append',required=True,help='Explicit YYYY-MM-DD, repeat for more dates')
    parser.add_argument('--apply',action='store_true',help='Write eligible missing canonical fields in an isolated checkout')
    args=parser.parse_args()
    try:days=sorted(set(dt.date.fromisoformat(day).isoformat() for day in args.date))
    except ValueError:parser.error('Invalid date')
    failed=False
    for day in days:
        result=run(day,ROOT/'dist',args.apply)
        print('BASKETBALL_RETAINED_BACKFILL '+json.dumps(result,ensure_ascii=True))
        failed=failed or result.get('status')!='ok'
    if failed:raise SystemExit(1)
