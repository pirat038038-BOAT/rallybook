"""Read-only Badmintok dated singles and explicit doubles name review."""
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

def pair_shape(value):
    # The existing daily duplicate review recognizes slash and plus. Preserve
    # the same explicit delimiters, without guessing missing name boundaries.
    if not isinstance(value,str) or not value.strip() or len(value)>300:return 'missing_or_invalid_label',None
    if not re.search(r'[/+]',value):return 'no_supported_separator',None
    parts=re.split(r'\s*[/+]\s*',value)
    if len(parts)!=2 or any(not p.strip() for p in parts):return 'invalid_member_count',None
    names=[R['name_key'](p) for p in parts]
    if not all(names):return 'missing_member_name',None
    if names[0]==names[1]:return 'repeated_member_name',None
    if any(not 2<=len(n.split())<=6 for n in names):return 'incomplete_member_name',None
    if any(any(len(t)<2 for t in n.split()) for n in names):return 'initial_or_short_token',None
    if any(any(not t.isalpha() for t in n.split()) for n in names):return 'unsupported_name_characters',None
    return ('explicit_plus_pair' if '+' in value else 'explicit_slash_pair'),tuple(sorted(names))

def pair_name_key(value):
    return pair_shape(value)[1]

def pair_label_audit(board,day,now):
    Q['audit'](board,None,day,now)
    counts=collections.Counter()
    providers=collections.defaultdict(collections.Counter)
    categories=collections.defaultdict(collections.Counter)
    for row in board['matches']:
        cat=Q['Q']['game_category'](row)
        if cat not in ('MD','WD','XD'):continue
        provider=row.get('provider')
        if provider not in ('Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'):provider='other'
        for side in ('a','b'):
            reason,_=pair_shape(row.get(side))
            counts[reason]+=1
            providers[provider][reason]+=1
            categories[cat][reason]+=1
    return dict(status='observed_doubles_label_shape',date=day.isoformat(),boardAttemptedAt=board.get('attemptedAt'),
        fixtureRows=len(board['matches']),doublesSideOccurrences=sum(counts.values()),
        explicitPairSideOccurrences=counts['explicit_slash_pair']+counts['explicit_plus_pair'],
        outcomes=dict(counts),providerOutcomes={k:dict(v) for k,v in sorted(providers.items())},
        categoryOutcomes={k:dict(v) for k,v in sorted(categories.items())},
        pairIdentityVerified=False,publicationEnabled=False,actualRankCellsWritten=0,requestsAttempted=0)

def initial_pair_signature(value):
    # Permit exactly one abbreviated given name plus an explicit surname,
    # or complete given name + surname. Never infer surname order.
    if not isinstance(value,str) or len(value)>300:return None
    parts=re.split(r'\s*[/+]\s*',value)
    if len(parts)!=2:return None
    members=[]
    abbreviated=False
    for part in parts:
        name=R['name_key'](part)
        if not name:return None
        tokens=name.split()
        if len(tokens)!=2:return None
        given,surname=tokens
        if not surname.isalpha() or len(surname)<3:return None
        if given.endswith('.'):
            given=given[:-1]
            if len(given)!=1:return None
        if not given.isalpha():return None
        abbreviated=abbreviated or len(given)==1
        members.append((surname,given[0],given))
    if members[0][:2]==members[1][:2]:return None
    return tuple(sorted(members)),abbreviated

def initial_pair_review(board,parsed,day,now):
    # Secondary review only. Full source names must be explicit; neither
    # initials nor the single linked member prove the pair identity.
    cats=('MD','WD','XD')
    source_day=dt.date.fromisoformat(parsed['displayedDate'])
    if source_day>now.astimezone(BKK).date():raise ValueError('future_source_date')
    source_index=collections.defaultdict(list)
    for row in parsed['rows']:
        cat=row['discipline']
        if cat not in cats:continue
        if row['displayedDate']!=source_day.isoformat():raise ValueError('source_date_mismatch')
        m=re.fullmatch(r'([1-9][0-9]?)\s+(.+?)\s+([A-Z]{3})\s*·\s*([0-9,]+)\s*pts\s*(?:[–—-]|[▲▼]\s*\d+)?',row['sourceRowLabel'])
        sig=initial_pair_signature(m[2]) if m and pair_name_key(m[2]) else None
        if sig and not sig[1]:
            key=tuple(x[:2] for x in sig[0])
            source_index[cat,key].append(sig[0])
    def conflict(r):
        return bool(r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'))
    def valid(r,ident):
        return isinstance(r.get('provider'),str) and bool(r['provider'].strip()) and isinstance(ident,str) and bool(ident.strip()) and r.get('aId')!=r.get('bId')
    reverse=collections.defaultdict(set)
    labels=collections.defaultdict(set)
    for row in board['matches']:
        cat=Q['Q']['game_category'](row)
        if cat not in cats or conflict(row):continue
        for side in ('a','b'):
            ident=row.get(side+'Id')
            if not valid(row,ident):continue
            label=R['name_key'](row.get(side))
            labels[row['provider'],cat,ident].add(label)
            sig=initial_pair_signature(row.get(side))
            if sig:reverse[row['provider'],cat,tuple(x[:2] for x in sig[0])].add(ident)
    outcomes=collections.Counter()
    by_cat=collections.defaultdict(collections.Counter)
    candidates=set()
    for row in board['matches']:
        cat=Q['Q']['game_category'](row)
        if cat not in cats:continue
        for side in ('a','b'):
            label=row.get(side)
            # This diagnostic only addresses the short-token blocker.
            if pair_shape(label)[0]!='initial_or_short_token':continue
            ident=row.get(side+'Id')
            sig=initial_pair_signature(label)
            if conflict(row):reason='fixture_conflict'
            elif cat not in parsed['categories']:reason='category_not_observed'
            elif source_day>=day or (day-source_day).days>7:reason='source_date_outside_review_window'
            elif not valid(row,ident):reason='missing_or_conflicting_board_identity'
            elif not sig or not sig[1]:reason='unsupported_initial_pattern'
            else:
                key=tuple(x[:2] for x in sig[0])
                if len(reverse[row['provider'],cat,key])!=1 or len(labels[row['provider'],cat,ident])!=1:
                    reason='competing_board_pair_identity'
                else:
                    matches=[p for p in source_index.get((cat,key),[]) if all(len(x[2])==1 or x[2]==y[2] for x,y in zip(sig[0],p))]
                    if not matches:reason='no_compatible_full_pair'
                    elif len(matches)!=1:reason='ambiguous_full_pair'
                    else:
                        reason='unapproved_initial_pair_candidate'
                        candidates.add((row['provider'],cat,ident))
            outcomes[reason]+=1
            by_cat[cat][reason]+=1
    return dict(reviewedSideOccurrences=sum(outcomes.values()),outcomes=dict(outcomes),
        categoryOutcomes={c:dict(v) for c,v in sorted(by_cat.items())},
        distinctUnapprovedSideKeys=len(candidates),automaticApprovalEnabled=False,
        pairIdentityVerified=False,actualRankCellsWritten=0,publicationEnabled=False)

def doubles_review(board,parsed,day,now):
    cats=('MD','WD','XD')
    index=collections.defaultdict(list)
    src=collections.Counter()
    source_day=dt.date.fromisoformat(parsed['displayedDate'])
    if source_day>now.astimezone(BKK).date():raise ValueError('future_source_date')
    for row in parsed['rows']:
        cat=row['discipline']
        if cat not in cats:continue
        if row['displayedDate']!=source_day.isoformat():raise ValueError('source_date_mismatch')
        m=re.fullmatch(r'([1-9][0-9]?)\s+(.+?)\s+([A-Z]{3})\s*·\s*([0-9,]+)\s*pts\s*(?:[–—-]|[▲▼]\s*\d+)?',row['sourceRowLabel'])
        pair=pair_name_key(m[2]) if m and int(m[1])==row['referenceRank'] and int(m[4].replace(',',''))==row['referencePoints'] else None
        src['explicit_pair_names' if pair else 'pair_name_boundary_unconfirmed']+=1
        if pair:index[(cat,pair)].append(row)
    if sum(src.values())!=sum(parsed['categories'].get(c,{}).get('accepted',0) for c in cats):
        raise ValueError('doubles_source_count_mismatch')
    keys=collections.defaultdict(set)
    identity_names=collections.defaultdict(set)
    def conflict(row):
        return bool(row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'))
    def valid_identity(row,ident):
        return isinstance(row.get('provider'),str) and bool(row['provider'].strip()) and isinstance(ident,str) and bool(ident.strip()) and row.get('aId')!=row.get('bId')
    for row in board['matches']:
        cat=Q['Q']['game_category'](row)
        if cat not in cats or conflict(row):continue
        for side in ('a','b'):
            pair=pair_name_key(row.get(side));ident=row.get(side+'Id')
            if pair and valid_identity(row,ident):
                keys[(row['provider'],cat,pair)].add(ident)
                identity_names[(row['provider'],cat,ident)].add(pair)
    outcomes=collections.Counter()
    by_cat=collections.defaultdict(collections.Counter)
    distinct=set()
    for row in board['matches']:
        cat=Q['Q']['game_category'](row)
        if cat not in cats:continue
        for side in ('a','b'):
            pair=pair_name_key(row.get(side));ident=row.get(side+'Id')
            if conflict(row):reason='fixture_conflict'
            elif cat not in parsed['categories']:reason='category_not_observed'
            elif source_day>=day or (day-source_day).days>7:reason='source_date_outside_review_window'
            elif not valid_identity(row,ident):reason='missing_or_conflicting_board_identity'
            elif not pair:reason='board_pair_name_boundary_unconfirmed'
            elif len(keys[(row['provider'],cat,pair)])!=1 or len(identity_names[(row['provider'],cat,ident)])!=1:
                reason='competing_board_pair_identity'
            elif not index.get((cat,pair)):reason='no_exact_pair_names'
            elif len(index[(cat,pair)])!=1:reason='ambiguous_source_pair_names'
            else:
                reason='unapproved_pair_name_candidate'
                distinct.add((row['provider'],cat,ident))
            outcomes[reason]+=1
            by_cat[cat][reason]+=1
    return dict(sourceRowOutcomes=dict(src),sideOccurrences=sum(outcomes.values()),sideOutcomes=dict(outcomes),
        categoryOutcomes={c:dict(v) for c,v in sorted(by_cat.items())},
        distinctUnapprovedPairSideKeys=len(distinct),participantBindingVerified=False,
        pairIdentityVerified=False,automaticApprovalEnabled=False,includedInSinglesCandidateCount=False,
        actualRankCellsWritten=0,publicationEnabled=False)

def review(board,parsed,day,now):
    adapted,counts=adapt(parsed)
    report=R['review'](board,adapted,day,now)
    report.update(source='Badmintok',sourceDisplayedDate=parsed['displayedDate'],
        rawSourceCategories=parsed['categories'],sourceRowOutcomes=counts,
        doublesPairIdentitySupported=False,doublesNameReview=doubles_review(board,parsed,day,now),
        doublesLabelAudit=pair_label_audit(board,day,now),
        doublesInitialReview=initial_pair_review(board,parsed,day,now),
        sourceCoverageScope='dated_top50_singles_and_unapproved_pair_name_review_not_official_ranks')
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
    html+="<h2>Mixed doubles · top 50</h2><a href='/player/test-d'>1 Test Delta / Test Echo THA · 700 pts–</a>"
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
    assert report['doublesNameReview']['sourceRowOutcomes']=={'explicit_pair_names':1}
    assert report['doublesNameReview']['sideOutcomes']=={'board_pair_name_boundary_unconfirmed':2}
    pair_board=dict(board,matches=[dict(row,gender='mixed',discipline='doubles',
        a='Test Echo / Test Delta',b='Other One / Other Two')])
    pairs=review(pair_board,parsed,day,now)
    assert pairs['doublesNameReview']['sideOutcomes']=={'unapproved_pair_name_candidate':1,'no_exact_pair_names':1}
    assert pairs['doublesNameReview']['distinctUnapprovedPairSideKeys']==1
    assert pairs['unapprovedSideCandidates']==0 and not pairs['doublesNameReview']['pairIdentityVerified']
    assert 'Test Echo' not in json.dumps(pairs)
    duplicated=dict(pair_board['matches'][0],id='duplicate',aId='other')
    assert review(dict(pair_board,matches=pair_board['matches']+[duplicated]),parsed,day,now)['doublesNameReview']['distinctUnapprovedPairSideKeys']==0
    ambiguous=T['parse'](html+"<a href='/player/test-e'>2 Test Echo / Test Delta THA · 600 pts–</a>",day,private_rows=True)
    assert review(pair_board,ambiguous,day,now)['doublesNameReview']['sideOutcomes']['ambiguous_source_pair_names']==1
    assert pair_name_key('Test Delta / Test Delta') is None and pair_name_key('T D / Test Echo') is None
    assert pair_name_key('Test Delta Test Echo') is None and pair_name_key('Test D / Test E') is None
    plus_board=dict(pair_board,matches=[dict(pair_board['matches'][0],a='Test Echo + Test Delta')])
    plus=review(plus_board,parsed,day,now)
    assert plus['doublesNameReview']['distinctUnapprovedPairSideKeys']==1
    assert plus['doublesLabelAudit']['outcomes']=={'explicit_plus_pair':1,'explicit_slash_pair':1}
    shapes=pair_label_audit(dict(pair_board,matches=[dict(pair_board['matches'][0],a='Test D / Test E',b='Single Name')]),day,now)
    assert shapes['outcomes']=={'initial_or_short_token':1,'no_supported_separator':1}
    assert sum(shapes['providerOutcomes']['Scores24'].values())==shapes['doublesSideOccurrences']==2
    assert pair_shape('Alpha Beta / Gamma Delta + Echo Foxtrot')[0]=='invalid_member_count'
    assert pair_shape('Alpha Beta / Alpha Beta')[0]=='repeated_member_name'
    initial_html=html.replace('Test Delta / Test Echo','Alex Delta / Morgan Echo')
    initial_parsed=T['parse'](initial_html,day,private_rows=True)
    initial_board=dict(pair_board,matches=[dict(pair_board['matches'][0],a='M. Echo / A Delta')])
    ir=review(initial_board,initial_parsed,day,now)
    assert ir['doublesInitialReview']['outcomes']=={'unapproved_initial_pair_candidate':1}
    assert ir['doublesInitialReview']['distinctUnapprovedSideKeys']==1
    assert ir['doublesNameReview']['distinctUnapprovedPairSideKeys']==0
    assert ir['actualRankCellsWritten']==0 and 'Morgan Echo' not in json.dumps(ir)
    ambiguous_initial=T['parse'](initial_html+"<a href='/player/test-e'>2 Andrew Delta / Morgan Echo THA · 600 pts–</a>",day,private_rows=True)
    assert review(initial_board,ambiguous_initial,day,now)['doublesInitialReview']['outcomes']=={'ambiguous_full_pair':1}
    wrong_full=dict(initial_board,matches=[dict(initial_board['matches'][0],a='M Echo / Andrew Delta')])
    assert review(wrong_full,initial_parsed,day,now)['doublesInitialReview']['outcomes']=={'no_compatible_full_pair':1}
    competing=dict(initial_board,matches=initial_board['matches']+[dict(initial_board['matches'][0],id='dup',aId='different')])
    assert review(competing,initial_parsed,day,now)['doublesInitialReview']['outcomes']=={'competing_board_pair_identity':2}
    assert initial_pair_signature('Delta A / Echo M') is None
    stale=T['parse'](html.replace('8 Dec','1 Dec'),day,private_rows=True)
    assert review(board,stale,day,now)['unapprovedSideCandidates']==0
    assert review(pair_board,stale,day,now)['doublesNameReview']['sideOutcomes']=={'source_date_outside_review_window':2}
    print('PASS: Badmintok singles name boundary, unique link, date and pair exclusion, aggregate-only review')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--live',action='store_true')
    g.add_argument('--board-only',action='store_true')
    a=p.parse_args()
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    now=dt.datetime.now(BKK)
    report=pair_label_audit(board,a.date,now) if a.board_only else live(board,a.date,now)
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status'] in ('stored_board_reference_review','observed_doubles_label_shape') else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
