"""Review category gaps against bounded retained boards; never assign categories."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-board-identity-readiness.py'))
Q=I['Q']
BKK=I['BKK']
CATS={'MS','WS','MD','WD','XD'}

def review(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    initial=I['audit'](board,day,now)
    def label(v):
        return ' '.join(v.split()).casefold() if isinstance(v,str) and v.strip() else None
    def binding(r):
        if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):return None
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('provider','aId','bId','a','b','competition','id','source')):return None
        if r['aId']==r['bId'] or label(r['a'])==label(r['b']):return None
        return (r['provider'],r['competition'],tuple(sorted(((r['aId'],label(r['a'])),(r['bId'],label(r['b']))))))
    index=collections.defaultdict(lambda:collections.defaultdict(set))
    scopes=set()
    for old in history:
        date=dt.date.fromisoformat(old['date'])
        if date>=day or (day-date).days>7 or date in scopes:raise ValueError('invalid_history_scope')
        I['audit'](old,date,now)
        scopes.add(date)
        for r in old['matches']:
            key=binding(r)
            cat=Q['Q']['game_category'](r)
            if key is None or cat not in CATS:continue
            try:
                t=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
                start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
                if t.utcoffset() is None or start.utcoffset() is None or t>now or start.astimezone(BKK).date()!=date:continue
            except (ValueError,TypeError,KeyError,AttributeError):continue
            index[key][cat].add(r['id'])
    reasons=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    for r in board['matches']:
        if Q['Q']['game_category'](r) in CATS:continue
        key=binding(r)
        if key is None:reason='binding_unusable'
        else:
            possible=index.get(key,{})
            if not possible:reason='no_exact_historical_pair'
            elif len(possible)>1:reason='historical_category_conflict'
            else:
                cat=next(iter(possible))
                g,d={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}[cat]
                missing=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
                if any(label(r.get(k)) not in missing+(v,) or (r.get(k) is not None and not isinstance(r[k],str)) for k,v in (('gender',g),('discipline',d))):
                    reason='current_category_conflict'
                else:reason='consistent_history_review_candidate'
        reasons[reason]+=1
        groups[r.get('provider') if isinstance(r.get('provider'),str) and r['provider'].strip() else 'unknown'][reason]+=1
    return dict(status='stored_category_history_review',date=day.isoformat(),boardAttemptedAt=initial['boardAttemptedAt'],
        fixtureRows=initial['fixtureRows'],unknownCategoryRows=initial['fixtureCategories']['unknown'],
        retainedDaysInspected=len(scopes),outcomes=dict(reasons),
        providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(groups.items())],
        candidateRows=reasons['consistent_history_review_candidate'],automaticCategoryAssignment=False,
        actualCoverageIncrease=None,sourceWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    now=dt.datetime(2026,12,9,13,tzinfo=BKK)
    day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid/match',
        aId='a',bId='b',a='Test A',b='Test B',competition='Synthetic Open 2026',
        start='2026-12-09T20:00:00+07:00',gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    prior=dict(row,id='old',date='2026-12-08',start='2026-12-08T20:00:00+07:00',
        checkedAt='2026-12-08T21:00:00+07:00',gender='women')
    history=dict(board,date=prior['date'],matches=[prior])
    before=json.dumps([board,history],sort_keys=True)
    assert review(board,[history],day,now)['candidateRows']==1
    assert review(dict(board,matches=[dict(row,aId='other')]),[history],day,now)['candidateRows']==0
    assert review(dict(board,matches=[dict(row,competition='Synthetic Open 2025')]),[history],day,now)['candidateRows']==0
    assert review(dict(board,matches=[dict(row,discipline='doubles')]),[history],day,now)['outcomes']=={'current_category_conflict':1}
    assert review(dict(board,matches=[dict(row,categoryBasis='conflicting_native_match_category')]),[history],day,now)['outcomes']=={'binding_unusable':1}
    assert review(board,[dict(history,matches=[prior,dict(prior,id='other',gender='men')])],day,now)['outcomes']=={'historical_category_conflict':1}
    assert json.dumps([board,history],sort_keys=True)==before
    print('PASS: exact provider-side pair and edition history, conflicts, no category assignment')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    a=p.parse_args()
    base=ROOT/'dist/sports-daily/badminton'
    try:
        board=Q['read'](base/(a.date.isoformat()+'.json.gz'))
        history=[]
        for offset in range(1,8):
            path=base/((a.date-dt.timedelta(days=offset)).isoformat()+'.json.gz')
            if path.exists():history.append(Q['read'](path))
        print(json.dumps(review(board,history,a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print(json.dumps(dict(status='stored_history_review_unavailable',date=a.date.isoformat(),requestsAttempted=0)))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
