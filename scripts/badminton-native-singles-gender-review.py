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

def review(board,history,day,now=None,*,window=7,collect=None):
    if type(window) is not int or not 1<=window<=30:raise ValueError('invalid_history_window')
    now=now or dt.datetime.now(BKK)
    current=N['I']['audit'](board,day,now)
    index=collections.defaultdict(list)
    name_index=collections.defaultdict(list)
    all_native_ids=collections.defaultdict(list)
    dates=set()
    for old in history:
        d=dt.date.fromisoformat(old['date'])
        if d>=day or (day-d).days>window or d in dates:raise ValueError('invalid_history_scope')
        N['I']['audit'](old,d,now);dates.add(d)
        for row in old['matches']:
            cat=Q['Q']['game_category'](row)
            ident=N['identity'](row,d,now)
            if not ident:continue
            keys,start,checked=ident
            for p,comp,pid,name in keys:
                all_native_ids[p,pid].append((name,cat,row['id'],checked))
                if cat not in ('MS','WS') or row.get('categoryBasis') not in NATIVE:continue
                index[p,pid].append((name,cat,row['id'],checked,comp))
                name_index[name].append((p,pid,cat,row['id'],checked))
    outcomes=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    proposals=collections.Counter()
    coverage=collections.Counter()
    identity_gaps=collections.Counter()
    identity_gaps_by_provider=collections.defaultdict(collections.Counter)
    historical_rows=sum(len(old['matches']) for old in history)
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
                coverage[str(sum(bool(v) for v in sides))+'_sides_with_prior_native_history']+=1
                for k,items in zip(keys,sides):
                    if items:continue
                    p,comp,pid,name=k
                    cutoff=min(start,checked)
                    prior=[v for v in all_native_ids.get((p,pid),[]) if v[3]<cutoff and v[2]!=row['id']]
                    names=[v for v in name_index.get(name,[]) if v[4]<cutoff and v[3]!=row['id']]
                    same_provider={v[1] for v in names if v[0]==p and v[1]!=pid}
                    other_provider={(v[0],v[1]) for v in names if v[0]!=p}
                    if prior and any(v[0]!=name for v in prior):gap='native_id_label_conflict'
                    elif prior:gap='native_id_seen_without_explicit_singles_category'
                    elif same_provider and other_provider:gap='name_only_matches_multiple_provider_scopes'
                    elif same_provider:gap='same_provider_name_different_id'
                    elif other_provider:gap='other_provider_name_only'
                    else:gap='no_prior_id_or_explicit_singles_name'
                    identity_gaps[gap]+=1
                    identity_gaps_by_provider[provider][gap]+=1
                if not all(sides):reason='missing_one_or_both_native_histories'
                elif any(any(v[0]!=k[3] for v in items) for k,items in zip(keys,sides)):reason='historical_side_name_conflict'
                else:
                    cats=[{v[1] for v in items} for items in sides]
                    if any(len(c)!=1 for c in cats) or cats[0]!=cats[1]:reason='historical_gender_conflict'
                    elif not any(a[2]!=b[2] for a in sides[0] for b in sides[1]):reason='independent_history_unconfirmed'
                    else:
                        reason='two_native_singles_histories_agree'
                        cat=next(iter(cats[0]))
                        proposals[cat]+=1
                        if collect is not None:collect[row['id']]=cat
        outcomes[reason]+=1;groups[provider][reason]+=1
    if sum(identity_gaps.values())!=2*coverage['0_sides_with_prior_native_history']+coverage['1_sides_with_prior_native_history']:raise ValueError('side_gap_partition_mismatch')
    unknown=current['fixtureCategories']['unknown']
    if sum(outcomes.values())!=unknown:raise ValueError('denominator_mismatch')
    return dict(status='stored_native_singles_gender_review',date=day.isoformat(),boardAttemptedAt=current['boardAttemptedAt'],
        fixtureRows=current['fixtureRows'],unknownCategoryRows=unknown,retainedDaysInspected=len(dates),
        historyWindowDays=window,retainedHistoryRowsInspected=historical_rows,distinctNativeParticipantKeys=len(index),
        singlesHistorySideCoverage=dict(coverage),
        missingNativeSideHistoryReasons=dict(identity_gaps),
        missingNativeSideHistoryOccurrences=sum(identity_gaps.values()),
        missingNativeSideHistoryByProvider={p:dict(v) for p,v in sorted(identity_gaps_by_provider.items())},
        nameOnlyMatchesAreNotIdentityBindings=True,
        outcomes=dict(outcomes),providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(groups.items())],
        reviewCandidates=outcomes['two_native_singles_histories_agree'],proposedCategories=dict(proposals),
        overlappingExistingHistoryCandidatesUnknown=True,automaticCategoryAssignment=False,
        currentFixtureCategoryVerified=False,actualCategoryWrites=0,requestsAttempted=0,publicationEnabled=False)

def compare_windows(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    short_history=[old for old in history if 1<=(day-dt.date.fromisoformat(old['date'])).days<=7]
    a={};b={}
    short=review(board,short_history,day,now,window=7,collect=a)
    long=review(board,history,day,now,window=30,collect=b)
    partition=collections.Counter()
    added=collections.Counter()
    for mid in a.keys()|b.keys():
        if mid not in a:partition['additional_long_window_candidate']+=1;added[b[mid]]+=1
        elif mid not in b:partition['short_candidate_not_retained']+=1
        elif a[mid]!=b[mid]:partition['proposed_category_changed']+=1
        else:partition['same_candidate']+=1
    if sum(partition.values())!=len(a.keys()|b.keys()):raise ValueError('candidate_partition_mismatch')
    return dict(status='native_singles_history_window_comparison',date=day.isoformat(),fixtureRows=short['fixtureRows'],
        unknownCategoryRows=short['unknownCategoryRows'],boardAttemptedAt=short['boardAttemptedAt'],
        shortWindow=short,longWindow=long,distinctReviewCandidates=len(a.keys()|b.keys()),
        candidatePartitions=dict(partition),additionalProposedCategories=dict(added),
        actualCategoryWrites=0,requestsAttempted=0,automaticCategoryAssignment=False,publicationEnabled=False)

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
    older=dict(old,date='2026-11-25',matches=[dict(b,date='2026-11-25',start='2026-11-25T20:00:00+07:00',checkedAt='2026-11-25T21:00:00+07:00')])
    extra=compare_windows(board,[dict(old,matches=[a]),older],day,now)
    assert extra['shortWindow']['reviewCandidates']==0 and extra['longWindow']['reviewCandidates']==1
    assert extra['candidatePartitions']=={'additional_long_window_candidate':1}
    assert extra['additionalProposedCategories']=={'WS':1}
    assert extra['shortWindow']['singlesHistorySideCoverage']=={'1_sides_with_prior_native_history':1}
    contradictory=dict(older,matches=[dict(older['matches'][0],gender='men',id='older-conflict')])
    assert compare_windows(board,[old,contradictory],day,now)['candidatePartitions']=={'short_candidate_not_retained':1}
    assert compare_windows(board,[old],day,now)['candidatePartitions']=={'same_candidate':1}
    assert 'Test Alpha' not in json.dumps(extra)
    only_a=review(board,[dict(old,matches=[a])],day,now)
    assert only_a['missingNativeSideHistoryReasons']=={'no_prior_id_or_explicit_singles_name':1}
    alias=dict(b,bId='changed-id')
    assert review(board,[dict(old,matches=[a,alias])],day,now)['missingNativeSideHistoryReasons']=={'same_provider_name_different_id':1}
    cross=dict(b,provider='Betapilive')
    assert review(board,[dict(old,matches=[a,cross])],day,now)['missingNativeSideHistoryReasons']=={'other_provider_name_only':1}
    no_cat=dict(b,gender=None,categoryBasis='')
    assert review(board,[dict(old,matches=[a,no_cat])],day,now)['missingNativeSideHistoryReasons']=={'native_id_seen_without_explicit_singles_category':1}
    assert review(board,[dict(old,matches=[a,dict(no_cat,b='Different Name')])],day,now)['missingNativeSideHistoryReasons']=={'native_id_label_conflict':1}
    assert review(board,[dict(old,matches=[a,alias,cross|{'id':'cross'}])],day,now)['missingNativeSideHistoryReasons']=={'name_only_matches_multiple_provider_scopes':1}
    assert review(board,[dict(old,matches=[a,alias])],day,now)['reviewCandidates']==0
    print('PASS: exact provider singles participant history, native category, independent matches and conflict guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--compare-windows',action='store_true')
    a=p.parse_args()
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31 if a.compare_windows else 8):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    result=compare_windows(board,history,a.date) if a.compare_windows else review(board,history,a.date)
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
