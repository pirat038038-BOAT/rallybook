"""Private exact-name inventory join against a selected historical BadmintonStatistics page period."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=runpy.run_path(str(ROOT/'scripts/badminton-native-doubles-inventory.py'))
I=D['I'];Q=D['Q'];BKK=D['BKK']
A=runpy.run_path(str(ROOT/'scripts/badminton-native-singles-alias-review.py'))
H=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-ranking-page-archive.py'))
P=H['P']

def join(db,singles,doubles,period,now):
    if type(period) is not dt.date or period>now.astimezone(BKK).date():raise ValueError('invalid_period')
    con=sqlite3.connect(P['private_path'](db).as_uri()+'?mode=ro',uri=True,timeout=10)
    source=collections.defaultdict(set);identities=collections.defaultdict(set)
    pages=0;rows_seen=0;observed_cats=set()
    try:
        con.execute('BEGIN')
        if con.execute('SELECT 1 FROM ranking_page_rows r WHERE NOT EXISTS (SELECT 1 FROM ranking_pages p WHERE p.digest=r.digest) LIMIT 1').fetchone():raise ValueError('orphan_page_rows')
        for digest,raw,count in con.execute('SELECT digest,scope,row_count FROM ranking_pages'):
            scope=json.loads(raw)
            if scope.get('rankingPeriod')!=period.isoformat():continue
            if scope.get('rankingType')!='unified':continue
            scope_cat=scope.get('category')
            # Restrict to unified ranking scopes. Validate exact archived page
            # checksum, row count and identity before comparing names.
            stored=list(con.execute('SELECT ordinal,payload FROM ranking_page_rows WHERE digest=? ORDER BY ordinal',(digest,)))
            rows=[json.loads(v) for _,v in stored]
            if type(count) is not int or count!=len(rows) or [i for i,_ in stored]!=list(range(count)):raise ValueError('page_count_mismatch')
            if hashlib.sha256(H['encode']([scope,rows]).encode()).hexdigest()!=digest:raise ValueError('page_digest_mismatch')
            if scope.get('visibleAcceptedRows')!=count or count>scope['pageSize'] or count>scope['reportedTotalRows']:raise ValueError('scope_count_mismatch')
            pages+=1
            for r in rows:
                cat=r['category']
                if cat!=scope_cat or cat not in ('MS','WS','MD','WD','XD'):raise ValueError('invalid_category')
                ids=r['sourceMemberIds']
                if not isinstance(ids,list) or len(ids)!=(1 if cat in ('MS','WS') else 2) or len(set(ids))!=len(ids) or not all(isinstance(i,str) and i for i in ids):raise ValueError('invalid_member_identity')
                ids=tuple(sorted(ids))
                rank,points=r['rank'],r['points']
                if type(rank) is not int or rank<1 or type(points) is not int or points<0:raise ValueError('invalid_rank')
                if r.get('rankingType')!='unified_or_unspecified' or r.get('publishedDate') is not None:raise ValueError('unexpected_rank_type')
                name=r.get('name')
                label=A['key'](name) if cat in ('MS','WS') else D['P']['pair_name_key'](name)
                observed_cats.add(cat);rows_seen+=1
                identities[cat,ids].add((label,rank,points))
                if label:source[cat,label].add(ids)
    finally:con.close()
    outcomes=collections.Counter();by_cat=collections.Counter();pending=[]
    for r in [*singles,*doubles]:
        single='nativeSideId' in r
        cats=r['observedNativeCategories']
        state=r.get('identityState') if single else r.get('pairEvidenceState')
        label=A['key'](r['observedLabels'][0]) if single and r['observedLabels'] else None
        if not single and len(r['explicitPairNameKeys'])==1:label=tuple(r['explicitPairNameKeys'][0])
        if state not in ('single_observed_native_category','explicit_pair_with_native_category') or len(cats)!=1:why='native_category_or_identity_unusable'
        elif not label:why='unsupported_full_name_or_pair'
        elif cats[0] not in observed_cats:why='category_not_in_selected_period'
        else:
            cat=cats[0];matches=source.get((cat,label),set())
            if not matches:why='no_exact_name_match'
            elif len(matches)!=1:why='ambiguous_source_name'
            else:
                ids=next(iter(matches))
                if len(identities[cat,ids])!=1:why='conflicting_source_identity'
                else:
                    pending.append((r['provider'],cat,ids))
                    continue
        outcomes[why]+=1
    reverse=collections.Counter(pending)
    for p,cat,ids in pending:
        if reverse[p,cat,ids]!=1:outcomes['competing_native_ids']+=1
        else:outcomes['historical_name_review_candidate']+=1;by_cat[cat]+=1
    assert sum(outcomes.values())==len(singles)+len(doubles)
    return dict(status='private_historical_inventory_ranking_join',rankingPeriod=period.isoformat(),
        selectedPages=pages,sourceRowOccurrences=rows_seen,distinctSourceCategoryIdentities=len(identities),
        observedCategories=sorted(observed_cats),nativeInventoryKeys=len(singles)+len(doubles),
        outcomes=dict(outcomes),candidateCategories=dict(by_cat),
        historicalNameCandidates=outcomes['historical_name_review_candidate'],
        currentRankEligible=False,independentIdentityVerified=False,officialRankingVerified=False,
        actualRankWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    now=dt.datetime(2026,12,10,14,tzinfo=BKK);period=dt.date(2025,5,5)
    filters=''.join(f'<select id="{k}"><option selected="selected" value="{v}">{v}</option></select>' for k,v in (
        ('rankingPeriodType','unified'),('rankingPeriodsSelect',period.isoformat()),('categorySelect','MS'),('countrySelection','%'),('pageSizeSelect','25')))
    html=filters+'<input id="rankinglist_totalRows" value="1862"><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    a=dict(provider='Scores24',nativeSideId='a',observedLabels=['Test Alpha'],observedNativeCategories=['MS'],identityState='single_observed_native_category')
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'pages.sqlite'
        H['archive'](db,html,now)
        before=db.read_bytes()
        r=join(db,[a],[],period,now)
        assert r['historicalNameCandidates']==1 and r['candidateCategories']=={'MS':1}
        assert not r['currentRankEligible'] and 'Test Alpha' not in json.dumps(r)
        assert join(db,[a,dict(a,nativeSideId='other')],[],period,now)['outcomes']=={'competing_native_ids':2}
        assert join(db,[dict(a,observedNativeCategories=['WS'])],[],period,now)['outcomes']=={'category_not_in_selected_period':1}
        assert join(db,[a],[],dt.date(2025,5,6),now)['historicalNameCandidates']==0
        assert db.read_bytes()==before
    print('PASS: selected historical ranking period, exact inventory names, collision guards, no current rank assignment')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--period',type=dt.date.fromisoformat,required=True)
    p.add_argument('--db',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    root=ROOT/'dist/sports-daily/badminton'
    board=Q['read'](root/(a.date.isoformat()+'.json.gz'))
    history=[]
    for i in range(1,31):
        path=root/((a.date-dt.timedelta(days=i)).isoformat()+'.json.gz')
        if path.exists():history.append(Q['read'](path))
    now=dt.datetime.now(BKK)
    _,singles=I['build'](board,history,a.date,now)
    _,doubles=D['build'](board,history,a.date,now)
    report=join(a.db,singles,doubles,a.period,now)
    report.update(date=a.date.isoformat(),boardAttemptedAt=board.get('attemptedAt'))
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
