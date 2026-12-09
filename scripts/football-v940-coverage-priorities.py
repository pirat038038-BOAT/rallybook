"""Prioritize verified football column gaps from retained data; no provider requests."""
import argparse,datetime as dt,json,pathlib,runpy,math
ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/football-v932-projected-coverage.py'))
A=P['A']
def category(k):
    if k in ('date','time','country','competition','a','b','status','source','gender','discipline','round'):return 'fixture_metadata'
    if k in ('score','winner','verifiedFirstHalf','verifiedSecondHalf'):return 'results'
    if k.startswith(('rank','points','wins','draws','losses','previousRank')):return 'standings'
    if k.startswith(('archiveForm','history','h2h')):return 'history'
    if k.endswith(('Fresh','RecentlyChecked')):return 'freshness'
    return 'stored_prices'
def prioritize(report):
    result={}
    for key,item in report['columns'].items():
        group=category(key)
        v=item['withValidatedProjection'];n=v['eligible'];c=v['available']
        if type(n) is not int or type(c) is not int or not 0<=c<=n:raise ValueError('invalid counts '+key)
        target=100 if key in ('date','time','country','competition','a','b','status','source','discipline') else 90 if group in ('stored_prices','freshness') or key.startswith('previousRank') else 95
        need=(n*target+99)//100
        result.setdefault(group,[]).append({'column':key,'eligible':n,'available':c,'coveragePct':round(c*100/n,2) if n else None,'targetPct':target,'targetCount':need,'gapToTarget':max(0,need-c),'storedAvailable':item['stored']['available'],'projectionDelta':item['availableDelta']})
    for group,items in result.items():
        items.sort(key=lambda r:(-r['gapToTarget'],r['coveragePct'] if r['coveragePct'] is not None else 101,r['column']))
    return result

def audit(day,now):
    board=A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('wrong board')
    path=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    form=A['read'](path) if path.exists() else {}
    report=P['audit'](board['matches'],form,day,now)
    return {'date':day,'checkedAt':now.isoformat(),'sourceAttemptedAt':board.get('attemptedAt'),'evaluatedRows':report['evaluatedRows'],'formFilePresent':path.exists(),'projection':report['projection'],'priorities':prioritize(report),'networkRequests':0,'basis':report['basis'],'targetPolicy':'Planning targets only; standings/history denominators include fixtures with potentially unavailable source tables; freshness is separate from stored prices; no change to acquisition quotas.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True);a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    print(json.dumps(audit(day,dt.datetime.now(A['TZ'])),ensure_ascii=False))
if __name__=='__main__':main()
