"""Compare two retained daily football snapshots without confusing cohort changes with field recovery."""
import argparse,datetime as dt,json,pathlib,runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))

def valid_rows(rows,day):
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    return {r['id']:r for r in rows if isinstance(r,dict) and A['text'](r.get('id')) and ids[r['id']]==1 and r.get('date')==day and not r.get('supplemental')}

def compare(old,new,old_forms,new_forms,day,now):
    # Both snapshots measured at one clock; freshness is not a historical
    # point-in-time comparison. Only stable exact fixture bindings are paired.
    a,b=valid_rows(old,day),valid_rows(new,day)
    def bind(r):return tuple(r.get(k) for k in ('provider','aId','bId','start','a','b'))
    common=set(a)&set(b)
    stable=sorted(k for k in common if bind(a[k])==bind(b[k]) and A['stamp'](a[k].get('start')) and all(A['text'](str(a[k].get(f) or '')) for f in ('aId','bId')) and str(a[k]['aId'])!=str(a[k]['bId']))
    before=A['measure']([a[k] for k in stable],old_forms,day,now)['columns']
    after=A['measure']([b[k] for k in stable],new_forms,day,now)['columns']
    fields={}
    for k in sorted(set(before)|set(after)):
        if k.endswith(('Fresh','RecentlyChecked')):continue
        x,y=before.get(k),after.get(k)
        comparable=bool(x and y and x['eligible']==y['eligible'])
        # Same denominator counts do not prove same status-dependent cohort.
        if k in ('score','winner','verifiedFirstHalf','verifiedSecondHalf','priceA','priceB','priceX','doubleChanceQuote','asianHandicapQuote','goalsTotalQuote'):
            comparable=comparable and all(a[i].get('status')==b[i].get('status') for i in stable)
        fields[k]={'before':x,'after':y,'sameDenominator':comparable,'availableDelta':y['available']-x['available'] if comparable else None,'coveragePointDelta':round(y['coveragePct']-x['coveragePct'],2) if comparable else None}
    return {'date':day,'checkedAt':now.isoformat(),'oldRows':len(a),'newRows':len(b),'addedIds':len(set(b)-set(a)),'removedIds':len(set(a)-set(b)),'changedOrUnboundCommonIds':len(common)-len(stable),'exactCommonFixtures':len(stable),'columns':fields,'basis':'Retained canonical snapshots only, same exact identity cohort; freshness excluded; status-dependent fields not compared when any fixture status changes. No browser supplements, no new data requests.'}

def load(root,day):
    board=A['read'](root/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('board identity mismatch')
    path=root/'dist/sports-detail/football/form'/(day+'.json.gz')
    forms=A['read'](path).get('matches',{}) if path.exists() else {}
    return board,forms

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=pathlib.Path,required=True)
    p.add_argument('--date',required=True)
    args=p.parse_args();day=dt.date.fromisoformat(args.date).isoformat()
    old,of=load(args.baseline,day);new,nf=load(ROOT,day)
    result=compare(old['matches'],new['matches'],of,nf,day,dt.datetime.now(A['TZ']))
    result.update(baselineAttemptedAt=old.get('attemptedAt'),currentAttemptedAt=new.get('attemptedAt'))
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
