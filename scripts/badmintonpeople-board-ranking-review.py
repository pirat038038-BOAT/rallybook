"""Aggregate-only review of dated third-party rankings against stored daily fixtures."""
import argparse
import collections
import datetime as dt
import json
import hashlib
import os
import tempfile
import pathlib
import runpy
import unicodedata
import urllib.error
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintonpeople-ranking-probe.py'))
Q=runpy.run_path(str(ROOT/'badminton-daily-column-check.py'))
BKK=Q['BKK']

def name_key(value):
    if not isinstance(value,str) or len(value)>300:return None
    return ' '.join(unicodedata.normalize('NFC',value).casefold().split()) or None

def name_order_key(value):
    # Only complete alphabetic name tokens; no initials, fuzzy edits, accent
    # removal, punctuation stripping or doubled tokens. Review-only.
    k=name_key(value)
    if not k:return None
    tokens=k.split()
    if not 2<=len(tokens)<=6 or len(set(tokens))!=len(tokens):return None
    if any(len(t)<2 or not t.isalpha() for t in tokens):return None
    return tuple(sorted(tokens))

def review(board,parsed,day,now,*,collect=None):
    Q['audit'](board,None,day,now)
    dates={}
    index=collections.defaultdict(list)
    order_index=collections.defaultdict(list)
    for cat,r in parsed['categories'].items():
        date=dt.date.fromisoformat(r['displayedDate'])
        if date>now.astimezone(BKK).date():raise ValueError('future_source_date')
        dates[cat]=date
    for r in parsed['rows']:
        cat=r['discipline']
        if cat not in dates or r['displayedDate']!=dates[cat].isoformat():raise ValueError('date_mismatch')
        label=name_key(r['displayName'])
        if label:index[(cat,label)].append(r)
        order=name_order_key(r['displayName']) if cat in ('MS','WS') else None
        if order:order_index[(cat,order)].append(r)
    # Empty dated tables do not establish absence of a particular athlete.
    # Separate missing source coverage from genuine name-search misses.
    row_counts=collections.Counter(r['discipline'] for r in parsed['rows'])
    for cat,meta in parsed['categories'].items():
        if type(meta.get('accepted')) is not int or meta['accepted']!=row_counts[cat]:
            raise ValueError('source_category_count_mismatch')
    # Detect competing board identities under the same exact name within
    # provider/category; a name match is never an approved mapping.
    keys=collections.defaultdict(set)
    order_keys=collections.defaultdict(set)
    identity_names=collections.defaultdict(set)
    for r in board['matches']:
        if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):continue
        cat=Q['Q']['game_category'](r)
        for ident,label in (('aId','a'),('bId','b')):
            k=name_key(r.get(label))
            v=r.get(ident)
            if k and isinstance(v,str) and v.strip():
                keys[(r.get('provider'),cat,k)].add(v)
                identity_names[(r.get('provider'),cat,v)].add(k)
                order=name_order_key(k) if cat in ('MS','WS') else None
                if order:order_keys[(r.get('provider'),cat,order)].add(v)
    metrics={s:collections.Counter() for s in ('A','B')}
    by_cat=collections.defaultdict(collections.Counter)
    order_review=collections.Counter()
    order_sides=set()
    for r in board['matches']:
        cat=Q['Q']['game_category'](r)
        for side,ident,label in (('A','aId','a'),('B','bId','b')):
            k=name_key(r.get(label));v=r.get(ident)
            if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):why='fixture_conflict'
            elif cat not in P['CATS'].values():why='unknown_category'
            elif cat not in dates:why='category_not_observed'
            elif dates[cat]>=day:why='source_date_not_before_fixture_day'
            elif (day-dates[cat]).days>7:why='source_date_stale'
            elif not isinstance(v,str) or not v.strip() or not k:why='missing_identity_or_name'
            elif len(keys[(r.get('provider'),cat,k)])!=1:why='competing_board_identities'
            elif not row_counts[cat]:why='source_category_empty'
            else:
                matches=index.get((cat,k),[])
                if not matches:
                    why='no_exact_name_match'
                    if cat in ('MS','WS'):
                        order=name_order_key(k)
                        provider=r.get('provider')
                        if not order:outcome='unsupported_name_tokens'
                        elif len(order_keys[(provider,cat,order)])!=1 or len(identity_names[(provider,cat,v)])!=1:
                            outcome='competing_board_identity_or_name'
                        else:
                            variants=order_index.get((cat,order),[])
                            if not variants:outcome='no_same_tokens'
                            elif len(variants)!=1:outcome='ambiguous_source_tokens'
                            elif not variants[0]['sourceProfileKeys']:outcome='source_profile_key_unavailable'
                            else:
                                outcome='unapproved_name_order_candidate'
                                order_sides.add((provider,cat,v))
                        order_review[outcome]+=1
                elif len(matches)!=1:why='ambiguous_name_match'
                elif not matches[0]['sourceProfileKeys']:why='source_profile_key_unavailable'
                else:
                    why='unapproved_name_review_candidate'
                    if collect is not None:
                        match=matches[0]
                        collect.append(dict(fixtureId=r['id'],side=side,provider=r.get('provider'),sideId=v,
                            boardName=r.get(label),discipline=cat,source='BadmintonPeople',
                            sourceProfileKeys=list(match['sourceProfileKeys']),sourceName=match['displayName'],
                            sourceDisplayedDate=match['displayedDate'],referenceRank=match['referenceRank'],
                            referencePoints=match['referencePoints'],approved=False,requiresIndependentReview=True))
            metrics[side][why]+=1
            by_cat[cat if cat in P['CATS'].values() else 'unknown'][why]+=1
    totals=collections.Counter()
    for c in metrics.values():totals.update(c)
    examined=sum(totals[k] for k in ('no_exact_name_match','ambiguous_name_match','source_profile_key_unavailable','unapproved_name_review_candidate'))
    candidates=totals['unapproved_name_review_candidate']
    return dict(status='stored_board_reference_review',date=day.isoformat(),fixtureRows=len(board['matches']),
        boardAttemptedAt=board.get('attemptedAt'),sourceCategories=parsed['categories'],
        sideOutcomes={s:dict(c) for s,c in metrics.items()},categoryOutcomes={c:dict(v) for c,v in sorted(by_cat.items())},
        unapprovedSideCandidates=candidates,
        sideOccurrences=2*len(board['matches']),nameSearchSideOccurrences=examined,
        sourceEmptyCategorySideOccurrences=totals['source_category_empty'],
        unapprovedCandidatePctOfSearchedSides=round(100*candidates/examined,2) if examined else None,
        nameOrderReview=dict(singlesExactMissesReviewed=sum(order_review.values()),outcomes=dict(order_review),
            distinctUnapprovedSideKeys=len(order_sides),automaticApprovalEnabled=False,
            includedInExactCandidateCount=False),
        sourceCoverageScope='parsed_dated_tables_only_not_full_world_rankings',
        officialRankingVerified=False,participantBindingVerified=False,publicationEnabled=False,
        actualRankCellsWritten=0,sourceWrites=0,requestsAttempted=0)

def live(board,day,now):
    report=dict(status='source_unavailable',date=day.isoformat(),requestsAttempted=1,actualRankCellsWritten=0,publicationEnabled=False)
    try:
        req=urllib.request.Request(P['SOURCE'],headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(P['NoRedirect']()).open(req,timeout=20) as r:
            if r.status!=200 or r.geturl()!=P['SOURCE'] or r.headers.get_content_type()!='text/html':return dict(report,reason='unexpected_response')
            raw=r.read(P['CAP']+1)
            if len(raw)>P['CAP']:return dict(report,reason='response_too_large')
            encoding=r.headers.get_content_charset() or 'utf-8'
        parsed=P['parse'](raw.decode(encoding),now.astimezone(BKK).date(),private_rows=True)
        return dict(review(board,parsed,day,now),requestsAttempted=1)
    except urllib.error.HTTPError as e:return dict(report,reason='http_error',httpStatus=e.code)
    except (OSError,ValueError,TypeError,KeyError,LookupError):return dict(report,reason='fetch_or_validation_failed')

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    if path==ROOT.parent or ROOT.parent in path.parents:
        raise ValueError('private_path_must_be_outside_repository')
    return path

def saved_review(board,raw,day,observed,now,*,collect):
    if observed.utcoffset() is None or now.utcoffset() is None or observed>now:
        raise ValueError('invalid_observation_time')
    if len(raw)>P['CAP']:raise ValueError('response_too_large')
    parsed=P['parse'](raw.decode('utf-8-sig'),observed.astimezone(BKK).date(),private_rows=True)
    report=review(board,parsed,day,now,collect=collect)
    report['captureObservedAt']=observed.isoformat()
    report['captureSha256']=hashlib.sha256(raw).hexdigest()
    report['distinctCandidateSideKeys']=len({(x['provider'],x['discipline'],x['sideId']) for x in collect})
    report['captureObservedBeforeFixtureDay']=observed.astimezone(BKK).date()<day
    return report

def write_private_queue(path,report,candidates):
    path=private_path(path)
    # Exclusive create, private POSIX permissions; never overwrite an existing file.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(profile='badmintonpeople-unapproved-identity-review-v1',
                date=report['date'],captureObservedAt=report['captureObservedAt'],
                captureSha256=report['captureSha256'],approved=False,
                requiresIndependentReview=True,officialRankingVerified=False,
                publicationEnabled=False,candidates=candidates),f,sort_keys=True)
    except BaseException:
        path.unlink(missing_ok=True)
        raise

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,10,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    html="<div>Men's Singles · Top 100 · Updated 8 December 2026</div><table><tr>"+''.join('<th>'+h+'</th>' for h in P['HEADER'])+'</tr><tr><td>1</td><td><a href="/test-player-a/">Test A</a></td><td>THA</td><td>20</td><td>100</td><td>—</td></tr></table>'
    parsed=P['parse'](html,day,private_rows=True)
    r=review(board,parsed,day,now)
    assert r['unapprovedSideCandidates']==1 and r['actualRankCellsWritten']==0
    assert r['sideOutcomes']['B']=={'no_exact_name_match':1}
    assert 'Test A' not in json.dumps(r)
    assert review(dict(board,matches=[row,dict(row,id='two',aId='other')]),parsed,day,now)['unapprovedSideCandidates']==0
    assert review(board,P['parse'](html.replace('8 December','10 December'),day,private_rows=True),day,now)['sideOutcomes']['A']=={'source_date_not_before_fixture_day':1}
    assert review(board,P['parse'](html.replace('8 December','1 December'),day,private_rows=True),day,now)['sideOutcomes']['A']=={'source_date_stale':1}
    assert review(dict(board,matches=[dict(row,categoryBasis='conflicting_native_match_category')]),parsed,day,now)['unapprovedSideCandidates']==0
    empty_html="<div>Women's Singles · Top 100 · Updated 8 December 2026</div><table><tr>"+''.join('<th>'+h+'</th>' for h in P['HEADER'])+'</tr></table>'
    both=P['parse'](html+empty_html,day,private_rows=True)
    women=dict(row,id='women',gender='women')
    combined=review(dict(board,matches=[row,women]),both,day,now)
    assert combined['sideOccurrences']==4 and combined['nameSearchSideOccurrences']==2
    assert combined['sourceEmptyCategorySideOccurrences']==2
    assert combined['unapprovedCandidatePctOfSearchedSides']==50.0
    assert combined['categoryOutcomes']['WS']=={'source_category_empty':2}
    assert combined['categoryOutcomes']['MS']=={'unapproved_name_review_candidate':1,'no_exact_name_match':1}
    assert review(dict(board,matches=[women]),both,day,now)['unapprovedCandidatePctOfSearchedSides'] is None
    try:review(board,dict(both,rows=[]),day,now)
    except ValueError:pass
    else:raise AssertionError('inconsistent parsed count accepted')
    candidates=[]
    raw=html.encode()
    capture=saved_review(board,raw,day,now,now,collect=candidates)
    assert capture['distinctCandidateSideKeys']==1 and capture['captureObservedBeforeFixtureDay'] is False
    assert len(candidates)==1 and candidates[0]['fixtureId']=='one' and candidates[0]['side']=='A'
    assert candidates[0]['approved'] is False and candidates[0]['referenceRank']==1
    assert capture['actualRankCellsWritten']==0 and 'Test A' not in json.dumps(capture)
    with tempfile.TemporaryDirectory() as td:
        out=pathlib.Path(td)/'queue.json'
        write_private_queue(out,capture,candidates)
        original=out.read_bytes()
        assert json.loads(original)['candidates']==candidates
        try:write_private_queue(out,capture,candidates)
        except FileExistsError:pass
        else:raise AssertionError('existing queue overwritten')
        assert out.read_bytes()==original
    try:private_path(ROOT/'invalid.json')
    except ValueError:pass
    else:raise AssertionError('repository path accepted')
    try:saved_review(board,raw,day,now+dt.timedelta(seconds=1),now,collect=[])
    except ValueError:pass
    else:raise AssertionError('future capture accepted')
    # Same tokens in another order are not an exact identity match.
    order_html=html.replace('Test A</a>','Alex Taylor</a>')
    order_parsed=P['parse'](order_html,day,private_rows=True)
    reordered=dict(row,a='Taylor Alex',b='Other Player')
    queue=[]
    o=review(dict(board,matches=[reordered]),order_parsed,day,now,collect=queue)
    assert o['unapprovedSideCandidates']==0 and not queue
    assert o['nameOrderReview']['outcomes']=={'unapproved_name_order_candidate':1,'no_same_tokens':1}
    assert o['nameOrderReview']['distinctUnapprovedSideKeys']==1
    duplicate=dict(reordered,id='two',aId='other',a='Alex Taylor')
    o=review(dict(board,matches=[reordered,duplicate]),order_parsed,day,now)
    assert o['nameOrderReview']['outcomes']['competing_board_identity_or_name']==1
    assert o['nameOrderReview']['distinctUnapprovedSideKeys']==0
    ambiguous=order_html.replace('Alex Taylor</a>','Alex James Taylor</a>').replace('</table>','<tr><td>2</td><td><a href="/test-player-b/">Taylor James Alex</a></td><td>THA</td><td>20</td><td>90</td><td>—</td></tr></table>')
    o=review(dict(board,matches=[dict(reordered,a='James Alex Taylor')]),P['parse'](ambiguous,day,private_rows=True),day,now)
    assert o['unapprovedSideCandidates']==0 and o['nameOrderReview']['distinctUnapprovedSideKeys']==0
    assert o['nameOrderReview']['outcomes']['ambiguous_source_tokens']==1
    assert name_order_key('A Taylor') is None and name_order_key('Taylor-Tom Alex') is None
    assert name_order_key('Taylor Taylor') is None
    assert name_order_key('Taylor Alex')==name_order_key('Alex Taylor')
    print('PASS: dated source, exact name candidate review, category and competing identity guards, aggregate-only output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--live',action='store_true')
    g.add_argument('--saved-html')
    p.add_argument('--observed-at')
    p.add_argument('--output-review')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    if a.live:
        if a.observed_at or a.output_review or a.authorized_private_use:p.error('private options require saved HTML')
        r=live(board,a.date,dt.datetime.now(BKK))
    else:
        if not (a.observed_at and a.output_review and a.authorized_private_use):p.error('saved HTML requires observed-at, output-review and authorization')
        try:
            src,out=map(private_path,(a.saved_html,a.output_review))
            if src==out or out.exists():raise ValueError('new_private_output_required')
            with src.open('rb') as f:raw=f.read(P['CAP']+1)
            candidates=[]
            r=saved_review(board,raw,a.date,dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')),
                dt.datetime.now(BKK),collect=candidates)
            write_private_queue(out,r,candidates)
            r['queueWritten']=True
        except (OSError,ValueError,TypeError,KeyError,LookupError):
            print('Private saved ranking review unavailable or invalid')
            return 1
    print(json.dumps(r,sort_keys=True))
    return 0 if r['status']=='stored_board_reference_review' else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
