"""Compare two dated reference sources on the SAME stored board, without rank writes."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parent
R=runpy.run_path(str(ROOT/'badmintonpeople-board-ranking-review.py'))
K=runpy.run_path(str(ROOT/'badmintok-board-ranking-review.py'))
Q=R['Q']
BKK=R['BKK']

def token_order_key(name):
    key=R['name_key'](name)
    if not key:return None
    tokens=key.split()
    # Only full alphabetic tokens, no initials, punctuation or pair delimiters.
    if not 2<=len(tokens)<=6 or len(set(tokens))!=len(tokens) or any(len(t)<2 or not t.isalpha() for t in tokens):return None
    return ' '.join(sorted(tokens))

def order_preview(board,parsed,day,now,exact):
    """Counterfactual singles review, not an automatic name alias or rank fill."""
    import copy
    b=copy.deepcopy(board)
    p=copy.deepcopy(parsed)
    # Keep exact labels intact when a name cannot safely be reordered.
    # Exclude doubles from this preview entirely, not from the exact review.
    b['matches']=[r for r in b['matches'] if Q['Q']['game_category'](r) in ('MS','WS')]
    for r in b['matches']:
        for field in ('a','b'):
            if isinstance(r.get(field),str):
                k=token_order_key(r[field])
                r[field]=k if k else 'unsupported-board-name:'+r[field]
    p['categories']={k:v for k,v in p['categories'].items() if k in ('MS','WS')}
    p['rows']=[r for r in p['rows'] if r['discipline'] in ('MS','WS')]
    for r in p['rows']:
        k=token_order_key(r['displayName'])
        r['displayName']=k if k else 'unsupported-source-name:'+r['displayName']
    candidates=[]
    R['review'](b,p,day,now,collect=candidates)
    # The shared audit rejects competing provider identities and ambiguous
    # source names after reordering. Never count an exact candidate again.
    keys={(c['fixtureId'],c['side']) for c in candidates}
    return keys-exact

def combine(board,people,tok,day,now):
    a=[];b=[]
    ar=R['review'](board,people,day,now,collect=a)
    br=K['review'](board,tok,day,now)
    adapted,_=K['adapt'](tok)
    R['review'](board,adapted,day,now,collect=b)
    def indexed(rows,report):
        result={}
        for row in rows:
            key=(row['fixtureId'],row['side'])
            if key in result:raise ValueError('duplicate_side_occurrence')
            if type(row['referenceRank']) is not int or row['referenceRank']<1 or type(row['referencePoints']) is not int or row['referencePoints']<0:raise ValueError('invalid_reference_values')
            result[key]=row
        if len(result)!=report['unapprovedSideCandidates']:raise ValueError('candidate_count_mismatch')
        return result
    ai,bi=indexed(a,ar),indexed(b,br)
    common=ai.keys()&bi.keys()
    outcomes=collections.Counter()
    for key in common:
        x,y=ai[key],bi[key]
        if x['discipline']!=y['discipline']:raise ValueError('category_mismatch')
        if x['sourceDisplayedDate']!=y['sourceDisplayedDate']:why='different_source_dates'
        elif (x['referenceRank'],x['referencePoints'])==(y['referenceRank'],y['referencePoints']):why='same_date_values_agree'
        else:why='same_date_values_disagree'
        outcomes[why]+=1
    unique=ai.keys()|bi.keys()
    adapted,_=K['adapt'](tok)
    order_a=order_preview(board,people,day,now,set(unique))
    order_b=order_preview(board,adapted,day,now,set(unique))
    order_union=order_a|order_b
    if len(unique|order_union)>2*len(board['matches']):raise ValueError('denominator_mismatch')
    return dict(status='combined_private_reference_review',date=day.isoformat(),fixtureRows=len(board['matches']),
        boardAttemptedAt=board.get('attemptedAt'),sideOccurrences=2*len(board['matches']),
        peopleCandidates=len(ai),badmintokCandidates=len(bi),
        peopleOnly=len(ai.keys()-bi.keys()),badmintokOnly=len(bi.keys()-ai.keys()),
        overlappingSideOccurrences=len(common),overlapOutcomes=dict(outcomes),
        distinctUnapprovedSideOccurrences=len(unique),distinctCandidateFixtures=len({k[0] for k in unique}),
        sourceReports=dict(badmintonPeople=ar,badmintok=br),
        singlesTokenOrderPreview=dict(peopleAdditionalSideOccurrences=len(order_a),
            badmintokAdditionalSideOccurrences=len(order_b),distinctAdditionalSideOccurrences=len(order_union),
            overlappingAdditionalSideOccurrences=len(order_a&order_b),
            distinctAdditionalFixtures=len({k[0] for k in order_union}),previewOnly=True,
            independentReviewRequired=True,automaticAliasEnabled=False),
        agreementVerifiesIdentity=False,officialRankingVerified=False,participantBindingVerified=False,
        actualRankCellsWritten=0,publicationEnabled=False,requestsAttempted=0,sourceWrites=0)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,10,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    html="<div>Men's Singles · Top 100 · Updated 8 December 2026</div><table><tr>"+''.join('<th>'+h+'</th>' for h in R['P']['HEADER'])+'</tr><tr><td>1</td><td><a href="/test-player-a/">Test A</a></td><td>THA</td><td>20</td><td>100</td><td>—</td></tr></table>'
    tok="<p>The BWF world ranking in all five events, published 8 Dec 2026.</p><h2>men's singles · top 50</h2><a href='/player/test-a'>1 Test A THA · 100 pts–</a><a href='/player/test-b'>2 Test B THA · 90 pts–</a>"
    people=R['P']['parse'](html,day,private_rows=True)
    def go(h):return combine(board,people,K['T']['parse'](h,day,private_rows=True),day,now)
    r=go(tok)
    assert r['peopleCandidates']==1 and r['badmintokCandidates']==2
    assert r['distinctUnapprovedSideOccurrences']==2 and r['overlappingSideOccurrences']==1
    assert r['overlapOutcomes']=={'same_date_values_agree':1} and r['badmintokOnly']==1
    assert go(tok.replace('100 pts','101 pts'))['overlapOutcomes']=={'same_date_values_disagree':1}
    assert go(tok.replace('8 Dec','7 Dec'))['overlapOutcomes']=={'different_source_dates':1}
    assert 'Test A' not in json.dumps(r) and '/player/test' not in json.dumps(r)
    assert r['actualRankCellsWritten']==0 and not r['agreementVerifiesIdentity']
    variant=dict(board,matches=[dict(row,a='Aaa Test',b='Bee Test')])
    people2=R['P']['parse'](html.replace('Test A','Test Aaa'),day,private_rows=True)
    tok2=K['T']['parse'](tok.replace('Test A','Test Aaa').replace('Test B','Test Bee'),day,private_rows=True)
    v=combine(variant,people2,tok2,day,now)
    assert v['distinctUnapprovedSideOccurrences']==0
    assert v['singlesTokenOrderPreview']['distinctAdditionalSideOccurrences']==2
    assert v['singlesTokenOrderPreview']['overlappingAdditionalSideOccurrences']==1
    collision=dict(variant,matches=[variant['matches'][0],dict(variant['matches'][0],id='two',aId='other')])
    assert combine(collision,people2,tok2,day,now)['singlesTokenOrderPreview']['peopleAdditionalSideOccurrences']==0
    assert token_order_key('A. Test') is None and token_order_key('Aaa / Bee') is None
    print('PASS: same-board two-source deduplication, date/value agreement buckets and aggregate isolation')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--board',required=True)
    p.add_argument('--people-html',required=True)
    p.add_argument('--badmintok-html',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
        def read(path,cap):
            with W['private_path'](path).open('rb') as f:raw=f.read(cap+1)
            if len(raw)>cap:raise ValueError('size_limit')
            return raw.decode('utf-8-sig')
        now=dt.datetime.now(BKK)
        people=R['P']['parse'](read(a.people_html,R['P']['CAP']),now.date(),private_rows=True)
        tok=K['T']['parse'](read(a.badmintok_html,K['T']['CAP']),now.date(),private_rows=True)
        print(json.dumps(combine(Q['read'](pathlib.Path(a.board)),people,tok,a.date,now),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print('Private combined ranking review unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
