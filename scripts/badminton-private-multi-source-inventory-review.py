"""Compare dated private ranking captures with native singles inventory, without rank writes."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-inventory.py'))
A=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-alias-review.py'))
C=runpy.run_path(str(ROOT/'scripts/badminton-combined-ranking-review.py'))
Q=I['Q'];BKK=I['BKK'];R=C['R'];K=C['K']

def review(records,people,tok,day,now):
    adapted,_=K['adapt'](tok)
    indexes={}
    availability={}
    for name,parsed in (('BadmintonPeople',people),('Badmintok',adapted)):
        dates={}
        for cat,meta in parsed['categories'].items():
            if cat not in ('MS','WS'):continue
            date=dt.date.fromisoformat(meta['displayedDate'])
            if date>now.astimezone(BKK).date():raise ValueError('future_source_date')
            dates[cat]=date
        counts=collections.Counter(r['discipline'] for r in parsed['rows'])
        for cat in dates:
            if counts[cat]!=parsed['categories'][cat]['accepted']:raise ValueError('source_count_mismatch')
        index=collections.defaultdict(list)
        for row in parsed['rows']:
            cat=row['discipline']
            if cat not in dates:continue
            if row['displayedDate']!=dates[cat].isoformat():raise ValueError('date_mismatch')
            rank,points=row['referenceRank'],row['referencePoints']
            if type(rank) is not int or rank<1 or type(points) is not int or points<0:raise ValueError('invalid_reference_values')
            label=A['key'](row['displayName'])
            keys=row['sourceProfileKeys']
            if label and isinstance(keys,list) and len(keys)==1 and isinstance(keys[0],str) and keys[0]:
                index[cat,label].append((keys[0],rank,points))
        indexes[name]=index
        availability[name]={cat:dict(displayedDate=date.isoformat(),sourceRows=counts[cat],
            eligibleDate=0<(day-date).days<=7) for cat,date in sorted(dates.items())}
    # Enforce unique labels within a native provider/category before
    # reviewing source identity. Never combine the source profile keys.
    labels=collections.defaultdict(set)
    blocked_names=set()
    valid={}
    ids=set()
    for r in records:
        ident=(r['provider'],r['nativeSideId'])
        if ident in ids:raise ValueError('duplicate_native_id')
        ids.add(ident)
        names={A['key'](v) for v in r['observedLabels']}
        cats=r['observedNativeCategories']
        if r['identityState']!='single_observed_native_category' or len(cats)!=1 or cats[0] not in ('MS','WS') or len(names)!=1 or None in names:
            # An unresolved third identity cannot make a name unique just
            # because it was excluded from the eligible candidate index.
            blocked_names.update(v for v in names if v is not None)
            continue
        cat=cats[0];label=next(iter(names))
        valid[ident]=(cat,label)
        labels[ident[0],cat,label].add(ident[1])
    per_source={name:collections.Counter() for name in indexes}
    matches={name:{} for name in indexes}
    for name,index in indexes.items():
        reverse=collections.Counter()
        for (cat,label),values in index.items():
            for profile,rank,points in values:reverse[cat,profile]+=1
        for r in records:
            ident=(r['provider'],r['nativeSideId'])
            if ident not in valid:why='native_name_or_category_unusable'
            else:
                cat,label=valid[ident]
                meta=availability[name].get(cat)
                if label in blocked_names:why='native_label_conflict_quarantine'
                elif len(labels[ident[0],cat,label])!=1:why='competing_native_ids'
                elif meta is None:why='category_not_observed'
                elif not meta['eligibleDate']:why='source_date_outside_window'
                elif not meta['sourceRows']:why='source_category_empty'
                else:
                    rows=index.get((cat,label),[])
                    if not rows:why='no_exact_name_match'
                    elif len(rows)!=1:why='ambiguous_source_name'
                    elif reverse[cat,rows[0][0]]!=1:why='ambiguous_source_profile'
                    else:
                        why='unapproved_name_candidate'
                        matches[name][ident]=(cat,meta['displayedDate'],rows[0][1],rows[0][2])
            per_source[name][why]+=1
    x=matches['BadmintonPeople'];y=matches['Badmintok']
    overlap=collections.Counter()
    for ident in x.keys()&y.keys():
        a,b=x[ident],y[ident]
        if a[0]!=b[0]:raise ValueError('category_mismatch')
        why='different_source_dates' if a[1]!=b[1] else 'same_date_values_agree' if a[2:]==b[2:] else 'same_date_values_disagree'
        overlap[why]+=1
    union=x.keys()|y.keys()
    if any(sum(v.values())!=len(records) for v in per_source.values()):raise ValueError('inventory_partition_mismatch')
    return dict(status='private_multi_source_singles_inventory_review',date=day.isoformat(),
        nativeSinglesKeys=len(records),eligibleNativeNameCategoryKeys=len(valid),
        sourceAvailability=availability,sourceOutcomes={k:dict(v) for k,v in per_source.items()},
        peopleOnly=len(x.keys()-y.keys()),badmintokOnly=len(y.keys()-x.keys()),
        overlapOutcomes=dict(overlap),distinctUnapprovedNativeKeys=len(union),
        candidateMissingSideOccurrences=sum(r['currentMissingOccurrences'] for r in records if (r['provider'],r['nativeSideId']) in union),
        independentIdentityVerified=False,officialRankingVerified=False,actualRankWrites=0,
        requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,14,tzinfo=BKK)
    row=dict(provider='Scores24',nativeSideId='a',observedLabels=['Test Alpha'],
        observedNativeCategories=['MS'],identityState='single_observed_native_category',currentMissingOccurrences=1)
    people=dict(categories={'MS':dict(displayedDate='2026-12-08',accepted=1)},rows=[
        dict(discipline='MS',displayedDate='2026-12-08',displayName='Test Alpha',
            referenceRank=1,referencePoints=100,sourceProfileKeys=['/test-alpha/'])])
    html="<p>The BWF world ranking in all five events, published 8 Dec 2026.</p><h2>men's singles · top 50</h2><a href='/player/test-alpha'>1 Test Alpha THA · 100 pts–</a>"
    tok=K['T']['parse'](html,day,private_rows=True)
    result=review([row],people,tok,day,now)
    assert result['distinctUnapprovedNativeKeys']==1 and result['overlapOutcomes']=={'same_date_values_agree':1}
    assert result['candidateMissingSideOccurrences']==1
    changed=K['T']['parse'](html.replace('100 pts','101 pts'),day,private_rows=True)
    assert review([row],people,changed,day,now)['overlapOutcomes']=={'same_date_values_disagree':1}
    assert review([row,dict(row,nativeSideId='other')],people,tok,day,now)['distinctUnapprovedNativeKeys']==0
    for third in (dict(row,nativeSideId='other',identityState='native_id_label_conflict'),
                  dict(row,provider='Other',observedNativeCategories=[]),
                  dict(row,provider='Other',observedLabels=['Test Alpha','A. Test'])):
        blocked=review([row,third],people,tok,day,now)
        assert blocked['distinctUnapprovedNativeKeys']==0
        assert all(v.get('native_label_conflict_quarantine')==1 for v in blocked['sourceOutcomes'].values())

    assert review([dict(row,observedNativeCategories=[])],people,tok,day,now)['distinctUnapprovedNativeKeys']==0
    assert review([row],people,tok,day+dt.timedelta(days=8),now+dt.timedelta(days=8))['distinctUnapprovedNativeKeys']==0
    assert 'Test Alpha' not in json.dumps(result) and not result['independentIdentityVerified']
    print('PASS: dated private multi-source inventory comparison, collision guards, no rank writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--people-html',required=True)
    p.add_argument('--badmintok-html',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'scripts/badminton-parse-local-worker.py'))
    def read(path,cap):
        with W['private_path'](path).open('rb') as f:raw=f.read(cap+1)
        if len(raw)>cap:raise ValueError('size_limit')
        return raw.decode('utf-8-sig')
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    now=dt.datetime.now(BKK)
    inv,records=I['build'](board,history,a.date,now)
    people=R['P']['parse'](read(a.people_html,R['P']['CAP']),now.date(),private_rows=True)
    tok=K['T']['parse'](read(a.badmintok_html,K['T']['CAP']),now.date(),private_rows=True)
    report=review(records,people,tok,a.date,now)
    report.update(boardAttemptedAt=inv['boardAttemptedAt'],historicalDatesInspected=inv['historicalDatesInspected'])
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
