"""Build a private native singles participant inventory from retained fixture observations.

Provider-scoped IDs are not global player IDs. Unknown gender stays unknown.
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
N=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-gender-review.py'))
E=N['N']
Q=N['Q']
BKK=N['BKK']
NATIVE=N['NATIVE']

def build(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    E['I']['audit'](board,day,now)
    dates=set()
    inventory={}
    for doc in [board,*history]:
        d=dt.date.fromisoformat(doc['date'])
        if d>day or (day-d).days>30 or d in dates:raise ValueError('invalid_inventory_scope')
        E['I']['audit'](doc,d,now);dates.add(d)
        for row in doc['matches']:
            if row.get('discipline')!='singles':continue
            ident=E['identity'](row,d,now)
            if not ident:continue
            keys,start,checked=ident
            cat=Q['Q']['game_category'](row)
            for i,(provider,comp,pid,name) in enumerate(keys):
                item=inventory.setdefault((provider,pid),dict(provider=provider,nativeSideId=pid,
                    labels=set(),nativeCategories=set(),fixtureKeys=set(),observedDates=set(),currentMissingOccurrences=0,
                    firstObservedAt=checked,lastObservedAt=checked))
                item['labels'].add(row[('a','b')[i]])
                item['fixtureKeys'].add((d.isoformat(),row['id']))
                item['observedDates'].add(d.isoformat())
                item['firstObservedAt']=min(item['firstObservedAt'],checked)
                item['lastObservedAt']=max(item['lastObservedAt'],checked)
                if cat in ('MS','WS') and row.get('categoryBasis') in NATIVE:item['nativeCategories'].add(cat)
                if d==day and cat=='unknown':item['currentMissingOccurrences']+=1
    records=[];states=collections.Counter();providers=collections.defaultdict(collections.Counter)
    missing=collections.Counter()
    for key,item in sorted(inventory.items()):
        labels={E['label'](v) for v in item['labels']}
        cats=item['nativeCategories']
        if len(labels)!=1:state='native_id_label_conflict'
        elif len(cats)>1:state='native_category_conflict'
        elif len(cats)==1:state='single_observed_native_category'
        else:state='no_explicit_native_category'
        states[state]+=1;providers[key[0]][state]+=1
        missing[state]+=item['currentMissingOccurrences']
        records.append(dict(provider=key[0],nativeSideId=key[1],observedLabels=sorted(item['labels']),
            observedNativeCategories=sorted(cats),identityState=state,
            distinctFixtureObservations=len(item['fixtureKeys']),observedDates=sorted(item['observedDates']),
            firstObservedAt=item['firstObservedAt'].isoformat(),lastObservedAt=item['lastObservedAt'].isoformat(),
            currentMissingOccurrences=item['currentMissingOccurrences'],
            globalPlayerIdentityVerified=False,automaticAssignmentEnabled=False))
    return dict(status='private_native_singles_inventory',date=day.isoformat(),
        boardAttemptedAt=board.get('attemptedAt'),historicalDatesInspected=len(dates)-1,
        distinctNativeSinglesKeys=len(records),identityStates=dict(states),
        providers=[dict(provider=p,identityStates=dict(v)) for p,v in sorted(providers.items())],
        currentMissingSideOccurrences=sum(missing.values()),currentMissingSideStates=dict(missing),
        globalPlayerIdentityVerified=False,actualCategoryWrites=0,actualRankWrites=0,
        requestsAttempted=0,publicationEnabled=False),records

def write_private(path,board,report,records):
    path=pathlib.Path(path).expanduser().resolve()
    if path==ROOT or ROOT in path.parents:raise ValueError('private_output_required')
    if len(records)!=report['distinctNativeSinglesKeys']:raise ValueError('inventory_count_mismatch')
    payload=dict(profile='native-singles-participant-inventory-v1',date=report['date'],
        boardSha256=hashlib.sha256(json.dumps(board,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        globalPlayerIdentityVerified=False,automaticAssignmentEnabled=False,records=records)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,sort_keys=True)
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,14,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',competition='Synthetic Open',
        source='https://example.invalid/match',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    prior=dict(row,id='old',date='2026-12-09',start='2026-12-09T20:00:00+07:00',
        checkedAt='2026-12-09T21:00:00+07:00',gender='women',categoryBasis='explicit_native_match_category',bId='c',b='Test Gamma')
    old=dict(board,date=prior['date'],matches=[prior])
    before=json.dumps([board,old],sort_keys=True)
    report,records=build(board,[old],day,now)
    assert report['distinctNativeSinglesKeys']==3 and report['currentMissingSideOccurrences']==2
    assert report['identityStates']=={'single_observed_native_category':2,'no_explicit_native_category':1}
    assert report['currentMissingSideStates']['single_observed_native_category']==1
    assert report['currentMissingSideStates']['no_explicit_native_category']==1
    assert all(not x['globalPlayerIdentityVerified'] for x in records)
    assert 'Test Alpha' not in json.dumps(report)
    conflict=dict(old,matches=[prior,dict(prior,id='other',gender='men')])
    assert build(board,[conflict],day,now)[0]['identityStates']['native_category_conflict']==2
    changed=dict(old,matches=[dict(prior,a='Different Alpha')])
    assert build(board,[changed],day,now)[0]['identityStates']['native_id_label_conflict']==1
    other=dict(old,matches=[dict(prior,provider='Betapilive')])
    assert build(board,[other],day,now)[0]['distinctNativeSinglesKeys']==4
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'inventory.json'
        write_private(path,board,report,records)
        saved=path.read_bytes()
        assert len(json.loads(saved)['records'])==3
        try:write_private(path,board,report,records)
        except FileExistsError:pass
        else:raise AssertionError('inventory overwritten')
        assert saved==path.read_bytes()
    assert json.dumps([board,old],sort_keys=True)==before
    print('PASS: provider-scoped singles inventory, conflicting names/categories, exclusive private export and no automatic binding')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    if bool(a.output_private)!=a.authorized_private_use:p.error('private export requires explicit authorization')
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    report,records=build(board,history,a.date)
    if a.output_private:write_private(a.output_private,board,report,records);report['privateInventoryWritten']=True
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
