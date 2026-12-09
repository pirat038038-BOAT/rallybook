"""Read-only real stored board identity readiness, no private source data required."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-daily-map-builder.py'))
Q=M['O']['Q']
BKK=M['O']['BKK']

def audit(board,day,now=None):
    now=now or dt.datetime.now(BKK)
    empty=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    pending=[]
    mapping,_=M['build'](board,empty,day,now,collect_unmapped=pending)
    eligible=collections.Counter()
    for r in pending:
        if r['reason']!='unmapped_side':raise ValueError('unexpected_empty_registry_state')
        eligible[r['discipline']]+=1
    total=mapping['fixtureRows']
    side_occurrences=sum(r['affectedSideOccurrences'] for r in pending)
    assert side_occurrences==sum(v.get('unmapped_side',0) for v in mapping['sideReasons'].values())
    providers=collections.defaultdict(list)
    category_gaps=collections.Counter()
    categories=collections.Counter()
    for row in board['matches']:
        provider=row.get('provider')
        provider=provider if isinstance(provider,str) and provider.strip() else 'unknown'
        providers[provider].append(row)
        cat=Q['Q']['game_category'](row)
        categories[cat]+=1
        if cat=='unknown':
            gender=str(row.get('gender') or '').strip().lower()
            discipline=str(row.get('discipline') or '').strip().lower()
            g=gender in ('men','women','mixed')
            d=discipline in ('singles','doubles')
            reason='both_missing_or_unsupported' if not g and not d else 'gender_missing_or_unsupported' if not g else 'discipline_missing_or_unsupported' if not d else 'unsupported_combination'
            category_gaps[reason]+=1
    provider_report=[]
    for provider,rows in sorted(providers.items()):
        keys=[]
        subset=dict(board,matches=rows)
        summary,_=M['build'](subset,empty,day,now,collect_unmapped=keys)
        provider_report.append(dict(provider=provider,fixtureRows=len(rows),
            unknownCategoryRows=sum(Q['Q']['game_category'](r)=='unknown' for r in rows),
            distinctEligibleKeys=len(keys),eligibleSideOccurrences=sum(k['affectedSideOccurrences'] for k in keys),
            sideOutcomes=summary['sideReasons']))
    # Existing source reports are optional; do not interpret missing metrics as zero.
    source_evidence=[]
    for p in board.get('sourceHealth',[]) or []:
        if not isinstance(p,dict) or p.get('provider') not in ('Betapilive','Scores24') or p.get('date')!=day.isoformat():continue
        e=p.get('categoryEvidence')
        counts=e.get('categories') if isinstance(e,dict) else None
        valid=isinstance(counts,dict) and set(counts)<=M['T']['CATS']|{'unknown'} and all(type(n) is int and n>=0 for n in counts.values()) and sum(counts.values())==p.get('matches')
        source_evidence.append(dict(provider=p['provider'],status=p.get('status'),checkedAt=p.get('checkedAt'),
            retainedObservation=p.get('retainedObservation'),categoryEvidenceAvailable=valid,
            categories=counts if valid else None))
    return dict(status='observed_stored_board_identity_readiness',date=day.isoformat(),
        fixtureRows=total,boardAttemptedAt=board.get('attemptedAt'),
        distinctProviderCategorySideKeys=len(pending),eligibleSideOccurrences=side_occurrences,
        eligibleSidePct=round(100*side_occurrences/(2*total),2) if total else None,
        distinctKeysByCategory={c:eligible[c] for c in sorted(M['T']['CATS'])},
        fixtureCategories={c:categories[c] for c in sorted(M['T']['CATS']|{'unknown'})},
        unknownCategoryReasons=dict(category_gaps),providers=provider_report,
        sourceCategoryEvidence=source_evidence,storedCategoryTransition=board.get('categoryTransition'),
        sideOutcomes=mapping['sideReasons'],
        emptyRegistryFixtureBlockers=mapping['fixtureBlockers'],
        actualApprovedRegistryInspected=False,actualSourceArchiveInspected=False,
        actualSourceMatchCoveragePct=None,actualApprovedMappingCoveragePct=None,
        scope='stored_board_structural_eligibility_using_empty_registry_not_actual_mapping_coverage',
        officialRankingVerified=False,publicationEnabled=False,requestsAttempted=0)

def self_test():
    day=dt.date(2026,12,8)
    now=dt.datetime(2026,12,8,12,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,dict(row,id='two',bId='c'),
        dict(row,id='three',bId=None),dict(row,id='four',supplemental=True)])
    original=json.dumps(board,sort_keys=True)
    r=audit(board,day,now)
    assert r['fixtureRows']==4 and r['distinctProviderCategorySideKeys']==3
    assert r['eligibleSideOccurrences']==5 and r['eligibleSidePct']==62.5
    assert r['distinctKeysByCategory']['MS']==3 and r['actualApprovedMappingCoveragePct'] is None
    assert r['sideOutcomes']['B']['invalid_side_id']==1
    assert sum(x['eligibleSideOccurrences'] for x in r['providers'])==5
    assert sum(x['distinctEligibleKeys'] for x in r['providers'])==3
    mixed=dict(board,matches=[row,dict(row,id='bad1',gender=None),dict(row,id='bad2',discipline=None),dict(row,id='bad3',gender='mixed'),dict(row,id='bad4',gender=None,discipline=None,provider='Other')])
    g=audit(mixed,day,now)
    assert g['fixtureCategories']['unknown']==4
    assert g['unknownCategoryReasons']=={'gender_missing_or_unsupported':1,'discipline_missing_or_unsupported':1,'unsupported_combination':1,'both_missing_or_unsupported':1}
    assert sum(p['unknownCategoryRows'] for p in g['providers'])==4
    assert json.dumps(board,sort_keys=True)==original
    assert audit(dict(board,matches=[]),day,now)['eligibleSidePct'] is None
    print('PASS: structural board readiness, unique provider-side keys, blocked sides and unknown real coverage')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    a=p.parse_args()
    try:
        path=ROOT/'dist/sports-daily/badminton'/(a.date.isoformat()+'.json.gz')
        print(json.dumps(audit(Q['read'](path),a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print(json.dumps(dict(status='stored_board_unavailable_or_invalid',date=a.date.isoformat(),requestsAttempted=0)))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
