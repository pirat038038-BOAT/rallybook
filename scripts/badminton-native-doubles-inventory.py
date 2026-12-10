"""Inventory provider-scoped doubles side IDs; a side ID is not an individual player ID."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-inventory.py'))
P=runpy.run_path(str(ROOT/'scripts/badmintok-board-ranking-review.py'))
E=I['E'];Q=I['Q'];BKK=I['BKK']
CATS={'MD','WD','XD'}

def build(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    current=E['I']['audit'](board,day,now)
    seen=set();items={};blocked=0;target=0
    for doc in [board,*history]:
        d=dt.date.fromisoformat(doc['date'])
        if d in seen or d>day or (day-d).days>30:raise ValueError('invalid_history_scope')
        E['I']['audit'](doc,d,now);seen.add(d)
        for row in doc['matches']:
            if row.get('discipline')!='doubles':continue
            cat=Q['Q']['game_category'](row)
            if d==day and cat=='unknown':target+=2
            identity=E['identity'](row,d,now)
            if not identity:
                if d==day and cat=='unknown':blocked+=2
                continue
            keys,start,checked=identity
            for side,k in zip(('a','b'),keys):
                provider,comp,pid,name=k
                shape,pair=P['pair_shape'](row[side])
                item=items.setdefault((provider,pid),dict(labels=set(),pairKeys=set(),shapes=set(),
                    categories=set(),fixtures=set(),dates=set(),missing=0,first=checked,last=checked))
                item['labels'].add(row[side]);item['shapes'].add(shape)
                if pair:item['pairKeys'].add(pair)
                if cat in CATS and row.get('categoryBasis') in I['NATIVE']:item['categories'].add(cat)
                item['fixtures'].add((d.isoformat(),row['id']));item['dates'].add(d.isoformat())
                item['first']=min(item['first'],checked);item['last']=max(item['last'],checked)
                if d==day and cat=='unknown':item['missing']+=1
    states=collections.Counter();providers=collections.defaultdict(collections.Counter)
    missing=collections.Counter();shapes=collections.Counter();records=[]
    for (provider,pid),item in sorted(items.items()):
        labels={E['label'](v) for v in item['labels']}
        pairs=item['pairKeys'];cats=item['categories']
        # Reversed member order is acceptable only when every observed label
        # has explicit full pair syntax and all pair keys are identical.
        full=all(P['pair_name_key'](v) for v in item['labels'])
        if len(pairs)>1 or (len(labels)>1 and not (full and len(pairs)==1)):state='native_pair_label_conflict'
        elif len(cats)>1:state='native_pair_category_conflict'
        elif not full:state='member_names_incomplete'
        elif not cats:state='explicit_pair_without_native_category'
        else:state='explicit_pair_with_native_category'
        states[state]+=1;providers[provider][state]+=1;missing[state]+=item['missing']
        for shape in item['shapes']:shapes[shape]+=1
        records.append(dict(provider=provider,nativePairSideId=pid,observedLabels=sorted(item['labels']),
            explicitPairNameKeys=[list(k) for k in sorted(pairs)],observedNativeCategories=sorted(cats),
            pairEvidenceState=state,distinctFixtureObservations=len(item['fixtures']),observedDates=sorted(item['dates']),
            firstObservedAt=item['first'].isoformat(),lastObservedAt=item['last'].isoformat(),
            currentMissingOccurrences=item['missing'],individualMemberIdsVerified=False,automaticAssignmentEnabled=False))
    if sum(missing.values())+blocked!=target:raise ValueError('current_missing_side_partition')
    return dict(status='native_doubles_side_inventory',date=day.isoformat(),boardAttemptedAt=current['boardAttemptedAt'],
        historicalDatesInspected=len(seen)-1,distinctNativeDoublesSideKeys=len(records),pairEvidenceStates=dict(states),
        providers=[dict(provider=p,pairEvidenceStates=dict(v)) for p,v in sorted(providers.items())],
        labelShapeKeyCountsNonExclusive=dict(shapes),currentUnknownCategoryDoublesSideOccurrences=target,
        currentBlockedSideOccurrences=blocked,currentMissingSideStates=dict(missing),
        individualMemberIdsVerified=False,globalPairIdentityVerified=False,actualCategoryWrites=0,
        actualRankWrites=0,requestsAttempted=0,publicationEnabled=False),records

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,14,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',competition='Synthetic Open',
        source='https://example.invalid/match',aId='a',bId='b',a='Test Alpha / Test Beta',b='Test Gamma / Test Delta',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline='doubles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    prior=dict(row,id='old',date='2026-12-09',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T21:00:00+07:00',gender='women',categoryBasis='explicit_native_match_category',
        a='Test Beta + Test Alpha',b='T. Gamma / T. Delta')
    old=dict(board,date=prior['date'],matches=[prior])
    before=json.dumps([board,old],sort_keys=True)
    report,records=build(board,[old],day,now)
    assert report['distinctNativeDoublesSideKeys']==2
    assert report['pairEvidenceStates']=={'explicit_pair_with_native_category':1,'native_pair_label_conflict':1}
    assert report['currentUnknownCategoryDoublesSideOccurrences']==2
    assert all(not r['individualMemberIdsVerified'] for r in records)
    assert 'Test Alpha' not in json.dumps(report)
    assert build(board,[],day,now)[0]['pairEvidenceStates']=={'explicit_pair_without_native_category':2}
    short=dict(board,matches=[dict(row,b='T. Gamma / T. Delta')])
    assert build(short,[],day,now)[0]['pairEvidenceStates']['member_names_incomplete']==1
    bad=dict(board,matches=[dict(row,sourceConflicts=['conflict'])])
    assert build(bad,[],day,now)[0]['currentBlockedSideOccurrences']==2
    assert json.dumps([board,old],sort_keys=True)==before
    print('PASS: native doubles side inventory, explicit pair boundaries, reordered full names and conflict guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    report,_=build(board,history,a.date)
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
