"""Same-board category, mapping readiness and official rank coverage audit."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-board-identity-readiness.py'))
Q=I['Q']
BKK=I['BKK']
RANK_COLUMNS=('rankA','rankB','rankPointsA','rankPointsB')

def review(board,sidecar,day,now):
    readiness=I['audit'](board,day,now)
    actual=Q['audit'](board,sidecar,day,now)
    n=readiness['fixtureRows']
    if actual['rows']!=n:raise ValueError('board_count_mismatch')
    known=n-readiness['fixtureCategories']['unknown']
    sides=readiness['sideOutcomes']
    columns={c['column']:c for c in actual['columns']}
    if any(sum(sides[s].values())!=n or sum(actual['rankGapReasons'][s].values())!=n for s in ('A','B')):raise ValueError('side_count_mismatch')
    # An empty registry measures structural eligibility, not actual mapping.
    eligible=sum(sides[s].get('unmapped_side',0) for s in ('A','B'))
    if eligible!=readiness['eligibleSideOccurrences']:raise ValueError('eligible_count_mismatch')
    def pct(a,b):return round(100*a/b,2) if b else None
    counts={k:dict(available=columns[k]['available'],eligible=columns[k]['eligible'],coveragePct=columns[k]['coveragePct']) for k in RANK_COLUMNS}
    actual_sides=sum(actual['rankGapReasons'][s].get('available',0) for s in ('A','B'))
    if actual_sides!=counts['rankA']['available']+counts['rankB']['available']:raise ValueError('rank_count_mismatch')
    # Actual official coverage and reference structural eligibility are
    # separate populations, not sequential stages of the same pipeline.
    blockers=collections.Counter()
    for s in ('A','B'):
        for reason,num in sides[s].items():
            if reason!='unmapped_side':blockers[reason]+=num
    if sum(blockers.values())+eligible!=2*n:raise ValueError('blocker_count_mismatch')
    return dict(status='same_board_rank_readiness_audit',date=day.isoformat(),
        boardAttemptedAt=actual['boardAttemptedAt'],fixtureRows=n,knownCategoryRows=known,
        categoryCoveragePct=pct(known,n),unknownCategoryRows=n-known,categoryGapReasons=readiness['unknownCategoryReasons'],
        sideOccurrences=2*n,structurallyEligibleReferenceSides=eligible,structuralEligibilityPct=pct(eligible,2*n),
        structuralSideBlockers=dict(blockers),distinctEligibleProviderCategorySideKeys=readiness['distinctProviderCategorySideKeys'],
        actualApprovedMappingCoveragePct=None,actualReferenceRankingCoveragePct=None,
        officialRankSidecarStatus=actual['rankSidecar'],officialRankColumns=counts,
        officialRankSideOccurrencesAvailable=actual_sides,officialRankSideCoveragePct=pct(actual_sides,2*n),
        officialRankGapReasons=actual['rankGapReasons'],
        rankingGapCells=actual['taskGapCounts']['ranking']['missingCells'],
        rankingEligibleCells=actual['taskGapCounts']['ranking']['eligibleCells'],
        actualApprovedRegistryInspected=False,actualReferenceArchiveInspected=False,
        referenceReadinessIsNotOfficialCoverage=True,requestsAttempted=0,sourceWrites=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,15,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        competition='Synthetic Open',source='https://example.invalid/match',start='2026-12-10T20:00:00+07:00',
        checkedAt=now.isoformat(),gender='men',discipline='singles',status='scheduled')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,dict(row,id='two',gender=None)])
    rank=dict(rank=12,points=100,publishedDate='2026-12-08',source='https://bwf.sport/rankings')
    sc=dict(sport='badminton',date=day.isoformat(),matches={'one':dict(binding={k:row[k] for k in Q['FIELDS']},ranks=[rank,None])})
    before=json.dumps(board,sort_keys=True)
    result=review(board,sc,day,now)
    assert result['knownCategoryRows']==1 and result['structurallyEligibleReferenceSides']==2
    assert result['officialRankSideOccurrencesAvailable']==1 and result['officialRankSideCoveragePct']==25
    assert result['structuralSideBlockers']=={'unknown_category':2}
    assert result['rankingGapCells']==6 and result['rankingEligibleCells']==8
    assert result['actualApprovedMappingCoveragePct'] is None
    assert review(board,None,day,now)['officialRankSideOccurrencesAvailable']==0
    assert review(dict(board,matches=[]),None,day,now)['structuralEligibilityPct'] is None
    assert json.dumps(board,sort_keys=True)==before and 'Test A' not in json.dumps(result)
    print('PASS: same-board category and structural mapping readiness versus actual rank sidecar coverage')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    day=a.date.isoformat()
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/f'{day}.json.gz')
    path=ROOT/'dist/sports-detail/badminton/ranks'/f'{day}.json.gz'
    print(json.dumps(review(board,Q['read'](path) if path.exists() else None,a.date,dt.datetime.now(BKK)),sort_keys=True))
    return 0

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
