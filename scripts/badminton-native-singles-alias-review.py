"""Private native singles alias review; exact labels never auto-bind player identities."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import tempfile
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-inventory.py'))
Q=I['Q'];BKK=I['BKK']

def key(label):
    if not isinstance(label,str):return None
    s=' '.join(unicodedata.normalize('NFC',label).casefold().split())
    tokens=s.split()
    if not 2<=len(tokens)<=6 or any(len(t)<2 or not t.isalpha() for t in tokens):return None
    return s

def review(records,*,collect=None):
    groups=collections.defaultdict(list)
    outcomes=collections.Counter()
    seen=set();blocked_labels=set()
    for r in records:
        ident=(r['provider'],r['nativeSideId'])
        if ident in seen:raise ValueError('duplicate_native_key')
        seen.add(ident)
        labels={key(v) for v in r['observedLabels']}
        if r['identityState'] in ('native_id_label_conflict','native_category_conflict'):
            blocked_labels.update(v for v in labels if v is not None)
            outcomes['conflicting_native_record']+=1
        elif len(labels)!=1 or None in labels:
            blocked_labels.update(v for v in labels if v is not None)
            outcomes['unsupported_full_name']+=1
        else:groups[next(iter(labels))].append(r)
    group_outcomes=collections.Counter()
    missing=0;candidate_keys=0
    for label,rows in groups.items():
        providers=collections.Counter(r['provider'] for r in rows)
        cats={c for r in rows for c in r['observedNativeCategories']}
        if label in blocked_labels:why='native_label_conflict_quarantine'
        elif len(rows)==1:why='no_matching_native_label'
        elif any(n>1 for n in providers.values()):why='competing_ids_within_provider'
        elif len(cats)>1:why='native_category_disagreement'
        elif not cats:why='no_explicit_native_category'
        else:
            why='unapproved_cross_provider_name_candidate'
            candidate_keys+=len(rows)
            missing+=sum(r['currentMissingOccurrences'] for r in rows)
            if collect is not None:
                collect.append(dict(normalizedName=label,proposedCategory=next(iter(cats)),
                    nativeKeys=[dict(provider=r['provider'],nativeSideId=r['nativeSideId'],
                        observedNativeCategories=r['observedNativeCategories'],
                        observedDates=r['observedDates'],currentMissingOccurrences=r['currentMissingOccurrences']) for r in rows],
                    approved=False,requiresIndependentIdentityEvidence=True))
        group_outcomes[why]+=1
        outcomes[why]+=len(rows)
    if sum(outcomes.values())!=len(records):raise ValueError('inventory_partition_mismatch')
    return dict(status='native_singles_alias_review',distinctNativeKeys=len(records),
        nativeKeyOutcomes=dict(outcomes),labelGroupOutcomes=dict(group_outcomes),
        unapprovedCandidateGroups=group_outcomes['unapproved_cross_provider_name_candidate'],
        unapprovedCandidateNativeKeys=candidate_keys,candidateMissingSideOccurrences=missing,
        independentIdentityVerified=False,automaticAliasEnabled=False,actualRankWrites=0,
        actualCategoryWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    def row(p,i,label,cat=None,n=0,state=None):
        return dict(provider=p,nativeSideId=i,observedLabels=[label],
            observedNativeCategories=[cat] if cat else [],
            identityState=state or ('single_observed_native_category' if cat else 'no_explicit_native_category'),
            observedDates=['2026-12-09'],currentMissingOccurrences=n)
    a=row('Scores24','a','Test Alpha','MS')
    b=row('Betapilive','b','test alpha',n=1)
    records=[a,b];private=[]
    r=review(records,collect=private)
    assert r['unapprovedCandidateGroups']==1 and r['candidateMissingSideOccurrences']==1
    assert private[0]['approved'] is False and private[0]['proposedCategory']=='MS'
    assert 'Test Alpha' not in json.dumps(r) and 'test alpha' not in json.dumps(r)
    assert review([a,b,row('Scores24','c','Test Alpha')])['labelGroupOutcomes']=={'competing_ids_within_provider':1}
    assert review([a,dict(b,observedNativeCategories=['WS'])])['labelGroupOutcomes']=={'native_category_disagreement':1}
    assert review([dict(a,observedNativeCategories=[]),b])['labelGroupOutcomes']=={'no_explicit_native_category':1}
    assert review([a,dict(b,identityState='native_id_label_conflict')])['unapprovedCandidateGroups']==0
    # A discarded third record must not hide an identity collision.
    for bad in (dict(row('Scores24','c','Test Alpha'),identityState='native_id_label_conflict'),
                dict(row('Other','c','Test Alpha'),observedLabels=['Test Alpha','A. Test'])):
        private=[]
        blocked=review([a,b,bad],collect=private)
        assert blocked['labelGroupOutcomes']=={'native_label_conflict_quarantine':1}
        assert blocked['unapprovedCandidateNativeKeys']==0 and not private

    assert key('A. Smith') is None and key('Alpha / Beta') is None and key('José Test')!=key('Jose Test')
    assert review([])['distinctNativeKeys']==0
    print('PASS: full-name cross-provider review, same-provider collisions, category conflicts and no automatic alias')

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
    inventory,records=I['build'](board,history,a.date)
    candidates=[]
    result=review(records,collect=candidates if a.output_private else None)
    result.update(date=a.date.isoformat(),boardAttemptedAt=inventory['boardAttemptedAt'],
        historicalDatesInspected=inventory['historicalDatesInspected'])
    if a.output_private:
        path=pathlib.Path(a.output_private).expanduser().resolve()
        if path==ROOT or ROOT in path.parents:raise ValueError('private_output_required')
        import os
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(dict(profile='native-singles-alias-review-v1',date=result['date'],approved=False,
                    requiresIndependentIdentityEvidence=True,candidates=candidates),f,ensure_ascii=False,sort_keys=True)
        except BaseException:
            path.unlink(missing_ok=True);raise
        result['privateReviewWritten']=True
    print(json.dumps(result,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
