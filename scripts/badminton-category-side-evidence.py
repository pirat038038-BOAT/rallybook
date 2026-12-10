"""Review category gaps using independently observed native side IDs in retained boards."""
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
CATS={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}

def label(v):
    return ' '.join(v.split()).casefold() if isinstance(v,str) and v.strip() else None

def identity(r,day,now):
    if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):return None
    if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('provider','competition','source','id','aId','bId','a','b')):return None
    if r['aId']==r['bId'] or label(r['a'])==label(r['b']):return None
    try:
        start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
        checked=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
        if start.utcoffset() is None or checked.utcoffset() is None or start.astimezone(BKK).date()!=day or checked>now:return None
    except (ValueError,TypeError,KeyError,AttributeError):return None
    keys=[(r['provider'],r['competition'],r[id],label(r[name])) for id,name in (('aId','a'),('bId','b'))]
    return keys,start,checked

def review(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    current=I['audit'](board,day,now)
    index=collections.defaultdict(list)
    scopes=set()
    for old in history:
        d=dt.date.fromisoformat(old['date'])
        if d>=day or (day-d).days>7 or d in scopes:raise ValueError('invalid_history_scope')
        I['audit'](old,d,now);scopes.add(d)
        for r in old['matches']:
            cat=Q['Q']['game_category'](r)
            binding=identity(r,d,now)
            if cat not in CATS or binding is None:continue
            # Require native explicit category basis, not inherited or guessed category.
            if r.get('categoryBasis') not in ('explicit_native_match_category','explicit_native_stage_category','explicit_native_match_or_stage_fields'):continue
            keys,start,checked=binding
            for key in keys:index[key].append((cat,r['id'],checked,tuple(sorted(keys))))
    outcomes=collections.Counter()
    by_provider=collections.defaultdict(collections.Counter)
    for r in board['matches']:
        if Q['Q']['game_category'](r) in CATS:continue
        binding=identity(r,day,now)
        if binding is None:why='binding_unusable'
        else:
            keys,start,checked=binding
            # Exclude evidence captured after current kickoff. The same prior
            # A/B pairing alone is handled by the existing exact-pair review.
            current_pair=tuple(sorted(keys))
            sides=[[v for v in index.get(k,[]) if v[2]<min(start,checked) and v[3]!=current_pair and v[1]!=r['id']] for k in keys]
            if not all(sides):why='missing_independent_side_history'
            else:
                cats=[{v[0] for v in items} for items in sides]
                if any(len(c)!=1 for c in cats) or cats[0]!=cats[1]:why='historical_category_conflict'
                else:
                    cat=next(iter(cats[0]))
                    g,d=CATS[cat]
                    missing=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
                    if any(label(r.get(k)) not in missing+(v,) or (r.get(k) is not None and not isinstance(r[k],str)) for k,v in (('gender',g),('discipline',d))):why='current_category_conflict'
                    elif not any(a[1]!=b[1] for a in sides[0] for b in sides[1]):why='not_distinct_history_matches'
                    else:why='two_side_history_review_candidate'
        outcomes[why]+=1
        provider=r.get('provider')
        by_provider[provider if isinstance(provider,str) and provider else 'unknown'][why]+=1
    n=current['fixtureCategories']['unknown']
    if sum(outcomes.values())!=n:raise ValueError('denominator_mismatch')
    return dict(status='stored_category_side_evidence',date=day.isoformat(),boardAttemptedAt=current['boardAttemptedAt'],
        fixtureRows=current['fixtureRows'],unknownCategoryRows=n,retainedDaysInspected=len(scopes),
        outcomes=dict(outcomes),providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(by_provider.items())],
        candidateRows=outcomes['two_side_history_review_candidate'],automaticCategoryAssignment=False,
        independentIdentityVerified=False,sourceWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    now=dt.datetime(2026,12,10,12,tzinfo=BKK);day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid/match',
        competition='Synthetic Open 2026',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    base=dict(row,date='2026-12-09',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T21:00:00+07:00',gender='women',categoryBasis='explicit_native_match_category')
    a=dict(base,id='old-a',bId='c',b='Test C')
    b=dict(base,id='old-b',aId='d',a='Test D')
    history=dict(board,date=base['date'],matches=[a,b])
    assert review(board,[history],day,now)['candidateRows']==1
    assert review(board,[dict(history,matches=[a])],day,now)['candidateRows']==0
    assert review(board,[dict(history,matches=[a,dict(b,gender='men')])],day,now)['outcomes']=={'historical_category_conflict':1}
    assert review(board,[dict(history,matches=[a,dict(b,categoryBasis='inferred')])],day,now)['candidateRows']==0
    assert review(board,[dict(history,matches=[dict(base,id='same-pair')])],day,now)['candidateRows']==0
    assert review(dict(board,matches=[dict(row,gender='men',discipline=None)]),[history],day,now)['outcomes']=={'current_category_conflict':1}
    assert review(board,[dict(history,matches=[a,dict(b,checkedAt='2026-12-10T13:00:00+07:00')])],day,now)['candidateRows']==0
    print('PASS: exact provider-side identity, distinct prior matches, native category, time and conflict guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    root=ROOT/'dist/sports-daily/badminton'
    try:
        board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
        history=[]
        for i in range(1,8):
            path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
            if path.exists():history.append(Q['read'](path))
        print(json.dumps(review(board,history,a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print('Stored side category evidence unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
