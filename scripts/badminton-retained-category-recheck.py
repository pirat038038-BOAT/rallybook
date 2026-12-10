"""Recheck saved category proposals against a later retained board without network calls."""
import argparse
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/badminton-category-confirmation-preview.py'))
N=P['N']
BKK=P['BKK']

def recheck(baseline,observed,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    candidates=[]
    report=N['review'](baseline,history,day,now,collect=candidates)
    queue=dict(profile='badminton-category-side-review-v1',date=day.isoformat(),
        boardSha256=P['digest'](baseline),approved=False,candidates=candidates)
    result,_=P['preview'](baseline,observed,queue,day,now)
    result.update(status='retained_category_recheck',baselineAttemptedAt=baseline.get('attemptedAt'),
        observedAttemptedAt=observed.get('attemptedAt'),retainedDaysInspected=report['retainedDaysInspected'],
        actualCategoryWrites=0,privateRowsExported=False)
    return result

def self_test():
    now=dt.datetime(2026,12,10,13,tzinfo=BKK);day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid/match',
        competition='Synthetic Open 2026',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',checkedAt='2026-12-10T12:00:00+07:00',gender=None,discipline='singles')
    baseline=dict(sport='badminton',date=day.isoformat(),matches=[row])
    prior=dict(row,date='2026-12-09',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T21:00:00+07:00',gender='women',categoryBasis='explicit_native_match_category')
    old=dict(baseline,date=prior['date'],matches=[dict(prior,id='left',bId='c',b='Test Gamma'),
        dict(prior,id='right',aId='d',a='Test Delta')])
    newer=dict(baseline,matches=[dict(row,gender='women',checkedAt=now.isoformat(),categoryBasis='explicit_native_match_category')])
    before=json.dumps([baseline,newer,old],sort_keys=True)
    r=recheck(baseline,newer,[old],day,now)
    assert r['candidateRows']==r['hypotheticalRecoveredCategories']==1
    assert r['actualCategoryWrites']==0 and 'Test Alpha' not in json.dumps(r)
    assert recheck(baseline,baseline,[old],day,now)['outcomes']=={'newer_observation_required':1}
    assert recheck(baseline,newer,[],day,now)['candidateRows']==0
    assert json.dumps([baseline,newer,old],sort_keys=True)==before
    print('PASS: reconstruct native history candidates and recheck newer retained observations without writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--baseline',required=True)
    p.add_argument('--observed',required=True)
    p.add_argument('--history-dir',required=True)
    a=p.parse_args()
    root=pathlib.Path(a.history_dir)
    history=[]
    for i in range(1,8):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(N['Q']['read'](path))
    baseline=N['Q']['read'](pathlib.Path(a.baseline))
    observed=N['Q']['read'](pathlib.Path(a.observed))
    print(json.dumps(recheck(baseline,observed,history,a.date),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
