"""Review Badmintok dated Top 50 against stored fixtures; never infer pair identity."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
import urllib.error
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintok-ranking-probe.py'))
R=runpy.run_path(str(ROOT/'badmintonpeople-board-ranking-review.py'))
Q=R['Q']
BKK=R['BKK']

def adapt(parsed):
    day=parsed['displayedDate']
    categories={cat:dict(v,displayedDate=day) for cat,v in parsed['categories'].items() if v['accepted']}
    rows=[]
    failures=0
    for r in parsed['rows']:
        # Require an unambiguous whitespace boundary before the country code.
        # Never derive a name or BWF ID from a profile slug.
        m=re.fullmatch(r'([1-9][0-9]?)\s+(.+?)\s+([A-Z]{3})\s*·\s*([0-9,]+)\s*pts\s*(?:[–—-]|[▲▼]\s*\d+)?',r['sourceRowLabel'])
        if not m or int(m[1])!=r['referenceRank'] or int(m[4].replace(',',''))!=r['referencePoints']:
            failures+=1
            continue
        cat=r['discipline']
        key=r['sourceParticipantKeyCandidate'] if cat in ('MS','WS') else None
        rows.append(dict(discipline=cat,displayedDate=day,displayName=m[2],
            referenceRank=r['referenceRank'],referencePoints=r['referencePoints'],sourceProfileKeys=[key] if key else []))
    # Shared review now checks accepted counts against adapted rows.
    for cat,meta in categories.items():meta['accepted']=sum(r['discipline']==cat for r in rows)
    return dict(categories=categories,rows=rows),failures

def review(board,parsed,day,now,*,collect=None):
    adapted,failures=adapt(parsed)
    candidates=[] if collect is not None else None
    r=R['review'](board,adapted,day,now,collect=candidates)
    if collect is not None:
        collect.extend(dict(c,source='Badmintok') for c in candidates)
    r.update(source='Badmintok',sourceDisplayedDate=parsed['displayedDate'],
        sourceCategories=parsed['categories'],sourceRowsAccepted=parsed['accepted'],
        sourceRowsWithStrictName=len(adapted['rows']),sourceNameBoundaryRejected=failures,
        sourceTop50Target=250,pairIdentityVerified=False,
        scope='unapproved_singles_name_candidates_and_unbound_doubles_label_comparison')
    return r

def live(board,day,now):
    report=dict(status='source_unavailable',date=day.isoformat(),requestsAttempted=1,actualRankCellsWritten=0,publicationEnabled=False)
    try:
        req=urllib.request.Request(P['SOURCE'],headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(P['NoRedirect']()).open(req,timeout=20) as resp:
            if resp.status!=200 or resp.geturl()!=P['SOURCE'] or resp.headers.get_content_type()!='text/html':return dict(report,reason='unexpected_response')
            raw=resp.read(P['CAP']+1)
            if len(raw)>P['CAP']:return dict(report,reason='response_too_large')
            encoding=resp.headers.get_content_charset() or 'utf-8'
        parsed=P['parse'](raw.decode(encoding),now.astimezone(BKK).date(),private_rows=True)
        if not parsed['accepted']:return dict(report,reason='no_accepted_rows')
        return dict(review(board,parsed,day,now),requestsAttempted=1)
    except urllib.error.HTTPError as e:return dict(report,reason='http_error',httpStatus=e.code)
    except (OSError,ValueError,TypeError,KeyError,LookupError):return dict(report,reason='fetch_or_validation_failed')

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,10,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    html='<p>The BWF world ranking in all five events, published 8 Dec 2026.</p>'
    html+="<h2>men's singles · top 50</h2><a href='/player/test-a'>1 Test A THA · 100 pts–</a>"
    html+="<h2>men's doubles · top 50</h2><a href='/player/test-b'>1 Test A / Test B THA · 200 pts–</a>"
    html+="<h2>women's singles · top 50</h2><a href='/player/test-c'>1 Test CTHA · 100 pts–</a>"
    parsed=P['parse'](html,day,private_rows=True)
    result=review(board,parsed,day,now)
    assert result['unapprovedSideCandidates']==1 and result['sourceNameBoundaryRejected']==1
    assert result['sourceRowsWithStrictName']==2 and result['actualRankCellsWritten']==0
    double=dict(row,discipline='doubles',a='Test A / Test B')
    result=review(dict(board,matches=[double]),parsed,day,now)
    assert result['unapprovedSideCandidates']==0 and result['sideOutcomes']['A']=={'source_profile_key_unavailable':1}
    assert 'Test A' not in json.dumps(result) and '/player/test' not in json.dumps(result)
    stale=P['parse'](html.replace('8 Dec','1 Dec'),day,private_rows=True)
    assert review(board,stale,day,now)['sideOutcomes']['A']=={'source_date_stale':1}
    print('PASS: strict source name boundary, dated singles review, no doubles pair inference, aggregate output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--live',action='store_true',required=True)
    a=p.parse_args()
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    r=live(board,a.date,dt.datetime.now(BKK))
    print(json.dumps(r,sort_keys=True))
    return 0 if r['status']=='stored_board_reference_review' else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
