"""Private reviewed singles profile linkage to retained provider identities; never infer BWF IDs."""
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
I=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-inventory.py'))
W=runpy.run_path(str(ROOT/'scripts/badminton-wikidata-profile.py'))
P=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-preview.py'))
Q=I['Q'];BKK=I['BKK']
LIMIT=32_000_000
FIELDS=('name','birthDate','ageAtDate','heightCm','weightKg','playingHandId','citizenshipIds','sportCountryIds')

def timestamp(s):
    t=dt.datetime.fromisoformat(s)
    if t.utcoffset() is None:raise ValueError('timezone_required')
    return t

def review(records,registry,captures,now):
    if registry.get('profile')!='reviewed-native-bwf-singles-v1' or not isinstance(registry.get('bindings'),list):raise ValueError('invalid_profile_registry')
    if not isinstance(captures,list):raise ValueError('invalid_captures')
    if now.utcoffset() is None:raise ValueError('timezone_required')
    binding=collections.defaultdict(set);reverse=collections.defaultdict(set)
    # BWF and Wikidata IDs must have a one-to-one relationship across
    # the entire reviewed registry, even across providers/categories.
    bwf_to_q=collections.defaultdict(set);q_to_bwf=collections.defaultdict(set)
    native_claims=collections.defaultdict(set)
    provider_bwf=collections.defaultdict(set);provider_q=collections.defaultdict(set)
    for b in registry['bindings']:
        p,i,c,bwf,q=(b[k] for k in ('provider','sideId','category','bwfId','wikidataId'))
        if not all(isinstance(v,str) and v.strip()==v and v for v in (p,i,bwf)) or c not in ('MS','WS'):raise ValueError('invalid_binding')
        W['W']['query']([bwf]);W['qid'](q)
        if b.get('approved') is not True or timestamp(b['reviewedAt'])>now or not isinstance(b.get('evidence'),str) or not b['evidence'].strip():raise ValueError('invalid_review')
        binding[p,i,c].add((bwf,q));reverse[p,c,bwf,q].add(i)
        bwf_to_q[bwf].add(q);q_to_bwf[q].add(bwf)
        native_claims[p,i].add((c,bwf,q))
        provider_bwf[p,bwf].add(i);provider_q[p,q].add(i)
    indexed=collections.defaultdict(list)
    for capture in captures:
        checked=timestamp(capture['checkedAt'])
        if checked>now:raise ValueError('future_capture')
        bwf,q=capture['bwfId'],capture['wikidataId']
        profile=W['profile'](capture['entityData'],bwf,q,checked.astimezone(BKK).date())
        indexed[bwf,q].append((checked,profile))
    outcomes=collections.Counter();fields=collections.Counter();missing_fields=collections.Counter();output=[];seen=set()
    # Distinguish missing profile attributes from missing identity/capture
    # evidence. Coverage counts alone do not authorize additional lookups.
    for record in records:
        p,i=record['provider'],record['nativeSideId']
        if (p,i) in seen:raise ValueError('duplicate_native_key')
        seen.add((p,i))
        cats=record['observedNativeCategories']
        if record['identityState']!='single_observed_native_category' or len(cats)!=1 or cats[0] not in ('MS','WS'):why='native_identity_or_category_unusable'
        else:
            c=cats[0];matches=binding[p,i,c]
            if not matches:why='approved_binding_missing'
            elif len(matches)!=1:why='ambiguous_binding'
            else:
                bwf,q=next(iter(matches))
                if len(bwf_to_q[bwf])!=1 or len(q_to_bwf[q])!=1 or len(native_claims[p,i])!=1:why='conflicting_registry_identity'
                elif len(reverse[p,c,bwf,q])!=1 or len(provider_bwf[p,bwf])!=1 or len(provider_q[p,q])!=1:why='competing_native_ids'
                elif not indexed[bwf,q]:why='profile_capture_missing'
                else:
                    latest=max(t for t,_ in indexed[bwf,q])
                    versions=[r for t,r in indexed[bwf,q] if t==latest]
                    if any(r!=versions[0] for r in versions):why='conflicting_latest_capture'
                    elif now-latest>dt.timedelta(days=30):why='profile_capture_stale'
                    else:
                        why='private_profile_candidate'
                        profile=versions[0]
                        for f in FIELDS:
                            if profile.get(f) is not None and profile[f]!=[]:fields[f]+=1
                            else:missing_fields[f]+=1
                        output.append(dict(provider=p,sideId=i,category=c,checkedAt=latest.isoformat(),
                            profile={k:profile[k] for k in (*FIELDS,'wikidataId','bwfIdCandidate','source','sourceRevision','license','asOf')},
                            independentlyVerified=False))
        outcomes[why]+=1
    assert sum(outcomes.values())==len(records)
    return dict(status='private_singles_profile_review',nativeSinglesKeys=len(records),outcomes=dict(outcomes),
        profileCandidates=len(output),fieldCoverageCounts=dict(fields),
        fieldRecoveryNeeds={f:dict(eligibleCandidates=len(output),available=fields[f],missing=missing_fields[f]) for f in FIELDS},
        officialIdentityVerified=False,
        imageReuseEnabled=False,requestsAttempted=0,productionWrites=0,publicationEnabled=False),output

def self_test():
    now=dt.datetime(2026,12,10,15,tzinfo=BKK)
    r=dict(provider='Scores24',nativeSideId='a',observedNativeCategories=['MS'],identityState='single_observed_native_category')
    b=dict(provider='Scores24',sideId='a',category='MS',bwfId='100',wikidataId='Q10',approved=True,
        reviewedAt=now.isoformat(),evidence='synthetic review')
    registry=dict(profile='reviewed-native-bwf-singles-v1',bindings=[b])
    def claim(prop,v):
        return dict(rank='normal',mainsnak=dict(property=prop,snaktype='value',datavalue=dict(value=v)))
    e=dict(id='Q10',type='item',lastrevid=123,labels={'en':{'value':'Test Alpha'}},
        claims={'P31':[claim('P31',{'entity-type':'item','id':'Q5'})],'P3620':[claim('P3620','100')]})
    capture=dict(checkedAt=now.isoformat(),bwfId='100',wikidataId='Q10',entityData={'entities':{'Q10':e}})
    report,rows=review([r],registry,[capture],now)
    assert report['profileCandidates']==1 and rows[0]['profile']['name']=='Test Alpha'
    assert report['fieldRecoveryNeeds']['name']==dict(eligibleCandidates=1,available=1,missing=0)
    assert report['fieldRecoveryNeeds']['heightCm']==dict(eligibleCandidates=1,available=0,missing=1)
    assert all(v['available']+v['missing']==v['eligibleCandidates'] for v in report['fieldRecoveryNeeds'].values())
    assert 'commonsFileCandidate' not in rows[0]['profile'] and 'Test Alpha' not in json.dumps(report)
    assert review([r],dict(registry,bindings=[]),[capture],now)[0]['outcomes']=={'approved_binding_missing':1}
    assert review([r],registry,[capture],now+dt.timedelta(days=31))[0]['outcomes']=={'profile_capture_stale':1}
    assert review([r],dict(registry,bindings=[b,dict(b,sideId='b')]),[capture],now)[0]['outcomes']=={'competing_native_ids':1}
    assert review([dict(r,observedNativeCategories=[])],registry,[capture],now)[0]['profileCandidates']==0
    # A conflicting ID must block even when the competing registry
    # entry is not in the requested provider inventory or has no capture.
    for conflict in (dict(b,provider='Betapilive',sideId='other',wikidataId='Q11'),
                     dict(b,provider='Betapilive',sideId='other',bwfId='200'),
                     dict(b,category='WS')):
        blocked,output=review([r],dict(registry,bindings=[b,conflict]),[capture],now)
        assert blocked['outcomes']=={'conflicting_registry_identity':1} and not output
    assert review([r],dict(registry,bindings=[b,dict(b,sideId='other',category='WS')]),[capture],now)[0]['outcomes']=={'competing_native_ids':1}
    assert review([r],dict(registry,bindings=[b,dict(b,provider='Betapilive',sideId='other')]),[capture],now)[0]['profileCandidates']==1
    assert review([r],dict(registry,bindings=[b,b]),[capture],now)[0]['profileCandidates']==1

    print('PASS: approved native singles BWF links, exact Wikidata entity validation, stale and competing identity guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--registry',required=True)
    p.add_argument('--captures',required=True)
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    def read(path):
        with P['private_path'](path).open('rb') as f:raw=f.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('input_limit')
        return json.loads(raw)
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    now=dt.datetime.now(BKK)
    _,records=I['build'](board,history,a.date,now)
    report,rows=review(records,read(a.registry),read(a.captures),now)
    report['date']=a.date.isoformat()
    if a.output_private:
        path=P['private_path'](a.output_private)
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(dict(profile='private-native-singles-profiles-v1',report=report,rows=rows),f,ensure_ascii=False,sort_keys=True)
        except BaseException:
            path.unlink(missing_ok=True);raise
    print(json.dumps(dict(report,privateProfilesWritten=bool(a.output_private)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
