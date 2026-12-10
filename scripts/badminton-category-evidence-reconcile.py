"""Reconcile broad and native-only historical category evidence on the same retained board."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
H=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-category-history-review.py'))
N=runpy.run_path(str(ROOT/'scripts/badminton-category-side-evidence.py'))
BKK=H['BKK']

def reconcile(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    broad=[];native=[]
    h=H['review'](board,history,day,now,collect=broad)
    n=N['review'](board,history,day,now,collect=native)
    def index(rows,field,expected):
        out={}
        for row in rows:
            k=row['fixtureId']
            if k in out or row[field] not in H['CATS'] or row.get('approved') is not False:
                raise ValueError('invalid_review_candidate')
            out[k]=row[field]
        if len(out)!=expected:raise ValueError('candidate_count_mismatch')
        return out
    a=index(broad,'suggestedCategory',h['secondarySideHistory']['candidateRows'])
    b=index(native,'proposedCategory',n['candidateRows'])
    if h['fixtureRows']!=n['fixtureRows'] or h['unknownCategoryRows']!=n['unknownCategoryRows'] or h['boardAttemptedAt']!=n['boardAttemptedAt']:
        raise ValueError('board_scope_mismatch')
    partitions=collections.Counter()
    categories=collections.defaultdict(collections.Counter)
    for mid in a.keys()|b.keys():
        if mid not in b:reason='broad_history_only'
        elif mid not in a:reason='native_history_only'
        elif a[mid]!=b[mid]:reason='conflicting_proposals'
        else:reason='both_reviews_agree'
        partitions[reason]+=1
        if reason!='conflicting_proposals':categories[reason][a.get(mid,b.get(mid))]+=1
    union=len(a.keys()|b.keys())
    total=h['fixtureRows'];unknown=h['unknownCategoryRows'];known=total-unknown
    if union>unknown or sum(partitions.values())!=union:raise ValueError('invalid_partition')
    agree=partitions['both_reviews_agree']
    return dict(status='stored_category_evidence_reconciled',date=day.isoformat(),
        boardAttemptedAt=h['boardAttemptedAt'],fixtureRows=total,knownCategoryRows=known,
        unknownCategoryRows=unknown,retainedDaysInspected=h['retainedDaysInspected'],
        broadHistoryCandidates=len(a),nativeHistoryCandidates=len(b),distinctCandidateRows=union,
        candidatePartitions=dict(partitions),candidateCategories={k:dict(v) for k,v in sorted(categories.items())},
        agreedReviewCandidates=agree,
        projectedKnownIfAgreedConfirmed=known+agree,
        projectedKnownPctIfAgreedConfirmed=round(100*(known+agree)/total,2) if total else None,
        agreementIsIndependentCurrentFixtureVerification=False,automaticCategoryAssignment=False,
        actualCategoryWrites=0,requestsAttempted=0,publicationEnabled=False)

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
    old=dict(board,date=base['date'],matches=[a,b])
    before=json.dumps([board,old],sort_keys=True)
    r=reconcile(board,[old],day,now)
    assert r['candidatePartitions']=={'both_reviews_agree':1}
    assert r['candidateCategories']=={'both_reviews_agree':{'WS':1}}
    assert r['projectedKnownPctIfAgreedConfirmed']==100.0 and r['actualCategoryWrites']==0
    assert reconcile(board,[dict(old,matches=[a,dict(b,categoryBasis='inferred')])],day,now)['candidatePartitions']=={'broad_history_only':1}
    assert reconcile(board,[dict(old,matches=[a])],day,now)['distinctCandidateRows']==0
    assert 'Test A' not in json.dumps(r) and json.dumps([board,old],sort_keys=True)==before
    assert reconcile(dict(board,matches=[]),[],day,now)['projectedKnownPctIfAgreedConfirmed'] is None
    print('PASS: same-board evidence reconciliation, overlap isolation, projections and no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    base=ROOT/'dist/sports-daily/badminton'
    board=H['Q']['read'](base/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,8):
        path=base/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(H['Q']['read'](path))
    print(json.dumps(reconcile(board,history,a.date),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
