"""Read-only Badmintok dated singles ranking review against stored fixture sides."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import runpy
import urllib.error
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badmintok-ranking-probe.py'))
R=runpy.run_path(str(ROOT/'badmintonpeople-board-ranking-review.py'))
Q=R['Q']
BKK=R['BKK']

def adapt(parsed):
    # Only a visibly separated country token establishes a label boundary.
    # Never derive a name from a URL slug or a single doubles member link.
    cats={}
    rows=[]
    outcomes=collections.Counter()
    for cat,meta in parsed['categories'].items():
        if cat not in ('MS','WS'):continue
        cats[cat]=dict(displayedDate=parsed['displayedDate'],accepted=0)
    for row in parsed['rows']:
        cat=row['discipline']
        if cat not in cats:
            outcomes['doubles_pair_not_supported']+=1
            continue
        if not row.get('sourceParticipantKeyCandidate'):
            outcomes['singles_unique_key_missing']+=1
            continue
        m=re.fullmatch(r'([1-9][0-9]?)\s+(.+?)\s+([A-Z]{3})\s*·\s*([0-9,]+)\s*pts\s*(?:[–—-]|[▲▼]\s*\d+)?',row['sourceRowLabel'])
        if not m or int(m[1])!=row['referenceRank'] or int(m[4].replace(',',''))!=row['referencePoints'] or not R['name_key'](m[2]):
            outcomes['singles_name_boundary_unconfirmed']+=1
            continue
        rows.append(dict(discipline=cat,displayedDate=row['displayedDate'],displayName=m[2],
            referenceRank=row['referenceRank'],referencePoints=row['referencePoints'],
            sourceProfileKeys=[row['sourceParticipantKeyCandidate']]))
        cats[cat]['accepted']+=1
        outcomes['singles_exact_name_searchable']+=1
    if sum(outcomes.values())!=parsed['accepted']:raise ValueError('source_count_mismatch')
    return dict(categories=cats,rows=rows),dict(outcomes)

def review(board,parsed,day,now,*,collect=None):
    adapted,counts=adapt(parsed)
    candidates=[] if collect is not None else None
    report=R['review'](board,adapted,day,now,collect=candidates)
    if collect is not None:collect.extend(dict(c,source='Badmintok') for c in candidates)
    report.update(source='Badmintok',sourceDisplayedDate=parsed['displayedDate'],
        rawSourceCategories=parsed['categories'],sourceRowOutcomes=counts,
        doublesPairIdentitySupported=False,sourceCoverageScope='dated_top50_singles_only_review_not_official_ranks')
    return report

def live(board,day,now):
    failed=dict(status='source_unavailable',date=day.isoformat(),requestsAttempted=1,
        actualRankCellsWritten=0,publicationEnabled=False)
    try:
        req=urllib.request.Request(T['SOURCE'],headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(T['NoRedirect']()).open(req,timeout=20) as response:
            if response.status!=200 or response.geturl()!=T['SOURCE'] or response.headers.get_content_type()!='text/html':
                return dict(failed,reason='unexpected_response')
            raw=response.read(T['CAP']+1)
            if len(raw)>T['CAP']:return dict(failed,reason='response_too_large')
            encoding=response.headers.get_content_charset() or 'utf-8'
        parsed=T['parse'](raw.decode(encoding),now.astimezone(BKK).date(),private_rows=True)
        return dict(review(board,parsed,day,now),requestsAttempted=1)
    except urllib.error.HTTPError as e:return dict(failed,reason='http_error',httpStatus=e.code)
    except (OSError,ValueError,TypeError,KeyError,LookupError):return dict(failed,reason='fetch_or_validation_failed')

def self_test():
    day=dt.date(2026,12,10)
    now=dt.datetime(2026,12,10,12,tzinfo=BKK)
    html='<p>The BWF world ranking in all five events, published 8 Dec 2026.</p>'
    html+="<h2>Men's singles · top 50</h2><a href='/player/test-a'>1 Test A THA · 1,000 pts–</a><a href='/player/test-b'>2 Test BTHA · 900 pts–</a>"
    html+="<h2>Women's singles · top 50</h2><a href='/player/test-c'>1 Test C JPN · 800 pts–</a>"
    html+="<h2>Mixed doubles · top 50</h2><a href='/player/test-d'>1 Test D / Test E THA · 700 pts–</a>"
    parsed=T['parse'](html,day,private_rows=True)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row,dict(row,id='two',gender='mixed',discipline='doubles')])
    report=review(board,parsed,day,now)
    assert report['unapprovedSideCandidates']==1 and report['actualRankCellsWritten']==0
    assert report['sourceRowOutcomes']=={'singles_exact_name_searchable':2,'singles_name_boundary_unconfirmed':1,'doubles_pair_not_supported':1}
    assert report['categoryOutcomes']['XD']=={'category_not_observed':2}
    assert report['nameSearchSideOccurrences']==2 and not report['publicationEnabled']
    assert 'Test A' not in json.dumps(report) and '/player/test-a' not in json.dumps(report)
    reordered=review(dict(board,matches=[dict(row,a='Alpha Beta',b='Gamma Delta')]),
        T['parse'](html.replace('Test A THA','Beta Alpha THA'),day,private_rows=True),day,now)
    assert reordered['unapprovedSideCandidates']==0
    assert reordered['nameOrderReview']['outcomes']['unapproved_name_order_candidate']==1
    assert reordered['nameOrderReview']['distinctUnapprovedSideKeys']==1
    stale=T['parse'](html.replace('8 Dec','1 Dec'),day,private_rows=True)
    assert review(board,stale,day,now)['unapprovedSideCandidates']==0
    print('PASS: Badmintok singles name boundary, unique link, date and pair exclusion, aggregate-only review')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--live',action='store_true',required=True)
    a=p.parse_args()
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    report=live(board,a.date,dt.datetime.now(BKK))
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='stored_board_reference_review' else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
