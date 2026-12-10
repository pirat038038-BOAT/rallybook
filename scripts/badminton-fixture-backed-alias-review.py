"""Review native singles aliases against exact independently observed cross-provider fixtures."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-alias-review.py'))
I=A['I'];E=I['E'];Q=I['Q'];BKK=I['BKK']

def review(board,history,day,now=None):
    now=now or dt.datetime.now(BKK)
    inventory,records=I['build'](board,history,day,now)
    candidates=[]
    aliases=A['review'](records,collect=candidates)
    # Index exact full-name pair, start instant and literal competition label
    # in each retained board. Do not use fuzzy labels or reversed ID guesses.
    fixtures=collections.defaultdict(list)
    for doc in [board,*history]:
        d=dt.date.fromisoformat(doc['date'])
        for row in doc['matches']:
            if row.get('discipline')!='singles':continue
            identity=E['identity'](row,d,now)
            if not identity:continue
            keys,start,checked=identity
            names=[A['key'](row.get(side)) for side in ('a','b')]
            if not all(names) or names[0]==names[1]:continue
            category=Q['Q']['game_category'](row)
            if category not in ('MS','WS') or row.get('categoryBasis') not in I['NATIVE']:continue
            label=E['label'](row.get('competition'))
            if not label:continue
            participants={name:(k[0],k[2]) for name,k in zip(names,keys)}
            fixtures[(d.isoformat(),start,label,tuple(sorted(names)))].append((row['provider'],row['id'],category,participants))
    evidence=collections.defaultdict(set)
    for key,rows in fixtures.items():
        # Duplicate fixtures within a provider or conflicting categories
        # invalidate the cohort; they are not independent corroboration.
        counts=collections.Counter(r[0] for r in rows)
        if any(n!=1 for n in counts.values()) or len({r[2] for r in rows})!=1:continue
        for i,a in enumerate(rows):
            for b in rows[i+1:]:
                if a[0]==b[0]:continue
                for name in key[3]:
                    pair=tuple(sorted((a[3][name],b[3][name])))
                    evidence[pair,a[2]].add(key)
    outcomes=collections.Counter()
    missing=0
    for candidate in candidates:
        ids=sorted((r['provider'],r['nativeSideId']) for r in candidate['nativeKeys'])
        cat=candidate['proposedCategory']
        pairs=[(a,b) for i,a in enumerate(ids) for b in ids[i+1:]]
        counts=[len(evidence.get((pair,cat),set())) for pair in pairs]
        if counts and min(counts)>=2:
            why='two_or_more_exact_fixture_witnesses_per_pair'
            missing+=sum(r['currentMissingOccurrences'] for r in candidate['nativeKeys'])
        elif counts and min(counts)>=1:why='one_exact_fixture_witness_per_pair'
        elif any(counts):why='partial_provider_pair_witness'
        else:why='no_exact_cross_provider_fixture_witness'
        outcomes[why]+=1
    if sum(outcomes.values())!=aliases['unapprovedCandidateGroups']:raise ValueError('candidate_partition_mismatch')
    return dict(status='native_singles_fixture_backed_alias_review',date=day.isoformat(),
        boardAttemptedAt=inventory['boardAttemptedAt'],historicalDatesInspected=inventory['historicalDatesInspected'],
        distinctNativeKeys=len(records),unapprovedCandidateGroups=len(candidates),candidateOutcomes=dict(outcomes),
        missingSideOccurrencesWithTwoWitnesses=missing,
        independentlyVerifiedGlobalIdentity=False,automaticAliasEnabled=False,
        actualCategoryWrites=0,actualRankWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,14,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',competition='Synthetic Open',
        source='https://example.invalid/match',aId='a',bId='b',a='Test Alpha',b='Test Beta',
        start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender='men',discipline='singles',
        categoryBasis='explicit_native_match_category')
    other=dict(row,id='two',provider='Betapilive',aId='x',bId='y')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,other])
    old=dict(board,date='2026-12-09',matches=[dict(r,date='2026-12-09',id=r['id']+'-old',
        start='2026-12-09T20:00:00+07:00',checkedAt='2026-12-09T12:00:00+07:00') for r in board['matches']])
    before=json.dumps([board,old],sort_keys=True)
    assert review(board,[],day,now)['candidateOutcomes']=={'one_exact_fixture_witness_per_pair':2}
    r=review(board,[old],day,now)
    assert r['candidateOutcomes']=={'two_or_more_exact_fixture_witnesses_per_pair':2}
    assert 'Test Alpha' not in json.dumps(r)
    changed=dict(board,matches=[row,dict(other,competition='Different Open')])
    assert review(changed,[],day,now)['candidateOutcomes']=={'no_exact_cross_provider_fixture_witness':2}
    assert review(dict(board,matches=[row,other,dict(other,id='dup')]),[],day,now)['candidateOutcomes']=={'no_exact_cross_provider_fixture_witness':2}
    assert json.dumps([board,old],sort_keys=True)==before
    print('PASS: exact cross-provider fixture witnesses, independent dates, duplicate rejection and no automatic mapping')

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
    print(json.dumps(review(board,history,a.date),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
