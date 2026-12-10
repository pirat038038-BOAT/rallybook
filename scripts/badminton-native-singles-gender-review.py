"""Review missing singles gender against exact native participant histories across competitions."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
N=runpy.run_path(str(ROOT/'scripts/badminton-category-side-evidence.py'))
Q=N['Q']
BKK=N['BKK']
NATIVE={'explicit_native_match_category','explicit_native_stage_category','explicit_native_match_or_stage_fields'}

def review(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    current=N['I']['audit'](board,day,now)
    index=collections.defaultdict(list)
    dates=set()
    for old in history:
        d=dt.date.fromisoformat(old['date'])
        if d>=day or (day-d).days>7 or d in dates:raise ValueError('invalid_history_scope')
        N['I']['audit'](old,d,now);dates.add(d)
        for row in old['matches']:
            cat=Q['Q']['game_category'](row)
            ident=N['identity'](row,d,now)
            if cat not in ('MS','WS') or not ident or row.get('categoryBasis') not in NATIVE:continue
            keys,start,checked=ident
            for p,comp,pid,name in keys:
                index[p,pid].append((name,cat,row['id'],checked,comp))
    outcomes=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    proposals=collections.Counter()
    for row in board['matches']:
        if Q['Q']['game_category'](row)!='unknown':continue
        provider=row.get('provider')
        provider=provider if isinstance(provider,str) and provider else 'unknown'
        if row.get('discipline')!='singles':reason='not_explicit_singles'
        elif N['label'](row.get('gender')) not in (None,'unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล') or (row.get('gender') is not None and not isinstance(row['gender'],str)):reason='gender_not_missing'
        else:
            ident=N['identity'](row,day,now)
            if not ident:reason='binding_unusable'
            else:
                keys,start,checked=ident
                sides=[[v for v in index.get((p,pid),[]) if v[3]<min(start,checked) and v[2]!=row['id']] for p,comp,pid,name in keys]
                if not all(sides):reason='missing_one_or_both_native_histories'
                elif any(any(v[0]!=k[3] for v in items) for k,items in zip(keys,sides)):reason='historical_side_name_conflict'
                else:
                    cats=[{v[1] for v in items} for items in sides]
                    if any(len(c)!=1 for c in cats) or cats[0]!=cats[1]:reason='historical_gender_conflict'
                    elif not any(a[2]!=b[2] for a in sides[0] for b in sides[1]):reason='independent_history_unconfirmed'
                    else:
                        reason='two_native_singles_histories_agree'
                        proposals[next(iter(cats[0]))]+=1
        outcomes[reason]+=1;groups[provider][reason]+=1
    unknown=current['fixtureCategories']['unknown']
    if sum(outcomes.values())!=unknown:raise ValueError('denominator_mismatch')
    return dict(status='stored_native_singles_gender_review',date=day.isoformat(),boardAttemptedAt=current['boardAttemptedAt'],
        fixtureRows=current['fixtureRows'],unknownCategoryRows=unknown,retainedDaysInspected=len(dates),
        outcomes=dict(outcomes),providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(groups.items())],
        reviewCandidates=outcomes['two_native_singles_histories_agree'],proposedCategories=dict(proposals),
        overlappingExistingHistoryCandidatesUnknown=True,automaticCategoryAssignment=False,
        currentFixtureCategoryVerified=False,actualCategoryWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,13,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid/match',
        competition='Synthetic Open 2026',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    base=dict(row,date='2026-12-09',competition='Other Open 2026',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T21:00:00+07:00',gender='women',categoryBasis='explicit_native_match_category')
    a=dict(base,id='old-a',bId='c',b='Test Gamma')
    b=dict(base,id='old-b',aId='d',a='Test Delta')
    old=dict(board,date=base['date'],matches=[a,b])
    before=json.dumps([board,old],sort_keys=True)
    r=review(board,[old],day,now)
    assert r['reviewCandidates']==1 and r['proposedCategories']=={'WS':1}
    assert review(board,[dict(old,matches=[a])],day,now)['reviewCandidates']==0
    assert review(board,[dict(old,matches=[a,dict(b,gender='men')])],day,now)['outcomes']=={'historical_gender_conflict':1}
    assert review(board,[dict(old,matches=[a,dict(b,b='Different Name')])],day,now)['outcomes']=={'historical_side_name_conflict':1}
    assert review(board,[dict(old,matches=[a,dict(b,categoryBasis='inferred')])],day,now)['reviewCandidates']==0
    assert review(dict(board,matches=[dict(row,discipline='doubles')]),[old],day,now)['outcomes']=={'not_explicit_singles':1}
    assert review(board,[dict(old,matches=[dict(base,id='same-pair')])],day,now)['outcomes']=={'independent_history_unconfirmed':1}
    assert 'Test Alpha' not in json.dumps(r) and json.dumps([board,old],sort_keys=True)==before
    print('PASS: exact provider singles participant history, native category, independent matches and conflict guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,8):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    print(json.dumps(review(board,history,a.date),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
