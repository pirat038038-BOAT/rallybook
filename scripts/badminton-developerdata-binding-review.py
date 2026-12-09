"""Offline aggregate exact-ID binding review. No network, archive writes, or public import."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parent
D=runpy.run_path(str(ROOT/'badminton-developerdata-free-probe.py'))
G=D['G']
MAX_BYTES=4_000_000
UTC=dt.timezone.utc

def private_path(value):
    return G['private_path'](value)

def read(path):
    with private_path(path).open('rb') as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('input_limit')
    return json.loads(raw)

def score_preview(row,binding,reverse):
    """Classify an aligned candidate against explicitly supplied existing A/B scores."""
    if 'existingGames' not in binding:return 'existing_scores_unavailable'
    existing=binding['existingGames']
    source=[list(reversed(g)) if reverse else list(g) for g in row['games']]
    wins=[sum(g[0]>g[1] for g in source),sum(g[1]>g[0] for g in source)]
    # Optional existing final result must agree, even when all game scores are missing.
    if 'existingWinner' in binding and binding['existingWinner'] is not None:
        winner=binding['existingWinner']
        if type(winner) is not int or winner not in (1,2):return 'existing_scores_invalid'
        if winner!=wins.index(2)+1:return 'existing_score_conflict'
    if 'existingSets' in binding and binding['existingSets'] is not None:
        sets=binding['existingSets']
        if not isinstance(sets,list) or len(sets)!=2 or any(type(v) is not int or v<0 or v>2 for v in sets):return 'existing_scores_invalid'
        if sets!=wins:return 'existing_score_conflict'
    # Slots are positional; null means explicitly missing, not a guessed score.
    if not isinstance(existing,list) or len(existing)!=3:return 'existing_scores_invalid'
    missing=0
    for i,g in enumerate(existing):
        if g is None:
            missing+=int(i<len(source))
            continue
        if not isinstance(g,list) or len(g)!=2 or any(type(v) is not int or v<0 or v>30 for v in g):return 'existing_scores_invalid'
        status,parsed=G['parse_score'](f'{g[0]}-{g[1]}')
        if status!='parsed_candidate' or len(parsed)!=1 or not parsed[0][2]:return 'existing_scores_invalid'
        if i>=len(source) or g!=source[i]:return 'existing_score_conflict'
    return 'missing_games_candidate' if missing else 'already_complete_agrees'

def slot_preview(row,binding,classification,slots):
    # Only agreeing rows with explicit valid existing slots qualify. Conflicts,
    # absent evidence and invalid rows are excluded, not counted as empty.
    if classification not in ('missing_games_candidate','already_complete_agrees'):
        return
    for i in range(len(row['games'])):
        slot=slots[i]
        slot['eligible']+=1
        present=binding['existingGames'][i] is not None
        slot['presentBefore']+=int(present)
        slot['fillableMissing']+=int(not present)

def summarize_slots(slots):
    out={}
    for i,slot in enumerate(slots,1):
        n=slot['eligible']
        before=slot['presentBefore']
        added=slot['fillableMissing']
        after=before+added
        if after!=n:raise ValueError('slot_preview_count_mismatch')
        out[f'game{i}']=dict(slot,presentAfterHypotheticalFill=after,
                            coverageBeforePct=round(100*before/n,2) if n else None,
                            coverageAfterHypotheticalFillPct=round(100*after/n,2) if n else None)
    return out

def review(payload,bindings,target):
    if type(target) is not dt.date:raise ValueError('invalid_target')
    diagnostic=D['inspect'](payload,target)
    if not isinstance(bindings,dict) or bindings.get('profile')!='explicit-reviewed-source-id-v1' or bindings.get('requestedUTCDate')!=target.isoformat() or not isinstance(bindings.get('fixtures'),list):
        raise ValueError('invalid_binding_scope')
    # A supplied mapping is a review assertion, not independent proof.
    by_event=collections.defaultdict(list)
    canonical=collections.Counter()
    for b in bindings['fixtures']:
        if not isinstance(b,dict) or not D['stable_id'](b.get('eventId'),'ev') or not isinstance(b.get('fixtureId'),str) or not b['fixtureId'].strip():
            raise ValueError('invalid_binding_row')
        by_event[b['eventId']].append(b)
        canonical[b['fixtureId']]+=1
    ids=collections.Counter(r.get('id') for r in payload['data'] if isinstance(r,dict) and isinstance(r.get('id'),str))
    counts=collections.Counter()
    preview=collections.Counter()
    slots=[dict(eligible=0,presentBefore=0,fillableMissing=0) for _ in range(3)]
    series=collections.Counter()
    for r in payload['data']:
        if not isinstance(r,dict) or not D['stable_id'](r.get('id'),'ev') or ids[r['id']]!=1:continue
        entries=by_event[r['id']]
        if not entries:counts['mapping_missing']+=1;continue
        if len(entries)!=1 or canonical[entries[0]['fixtureId']]!=1:
            counts['mapping_ambiguous']+=1;continue
        b=entries[0]
        category=r.get('discipline')
        expected=1 if category in ('MS','WS') else 2 if category in ('MD','WD','XD') else 0
        a=D['side_ids'](r.get('side1'),expected) if expected else None
        z=D['side_ids'](r.get('side2'),expected) if expected else None
        ba=D['side_ids']({'players':b.get('sideAPlayerIds')},expected) if expected else None
        bz=D['side_ids']({'players':b.get('sideBPlayerIds')},expected) if expected else None
        if not all(x is not None for x in (a,z,ba,bz)) or not a.isdisjoint(z) or not ba.isdisjoint(bz):
            counts['player_identity_invalid']+=1;continue
        tournament=r.get('tournament')
        if category!=b.get('discipline') or not isinstance(tournament,dict) or not D['stable_id'](tournament.get('id'),'tr') or tournament['id']!=b.get('tournamentId') or not D['stable_id'](r.get('match'),'mt') or r['match']!=b.get('drawMatchId'):
            counts['competition_identity_mismatch']+=1;continue
        date_evidence,day=D['start_evidence'](r.get('start'),target)
        if date_evidence!='aware_in_requested_day' or day.isoformat()!=b.get('bangkokDate'):
            counts['date_mismatch_or_unverified']+=1;continue
        forward=a==ba and z==bz
        reverse=a==bz and z==ba
        if not (forward or reverse):counts['player_mapping_mismatch']+=1;continue
        # Reuse the existing strict game/winner/set checks, not a new parser.
        one=D['inspect']({'data':[r],'meta':{}},target)
        if one['jointCandidateReadiness']['structurallyReadyRows']!=1:
            counts['score_or_structure_unready']+=1;continue
        counts['aligned_reverse' if reverse else 'aligned_forward']+=1
        classification=score_preview(r,b,reverse)
        preview[classification]+=1
        slot_preview(r,b,classification,slots)
        if classification in ('missing_games_candidate','already_complete_agrees'):
            series['eligible']+=1
            series['completeBefore']+=int(classification=='already_complete_agrees')
            series['fillable']+=int(classification=='missing_games_candidate')
            series['twoGameMatches' if len(r['games'])==2 else 'threeGameMatches']+=1
    n=diagnostic['uniqueEventRows']
    if sum(counts.values())!=n:raise ValueError('review_count_mismatch')
    aligned=counts['aligned_forward']+counts['aligned_reverse']
    if sum(preview.values())!=aligned or series['eligible']!=series['completeBefore']+series['fillable']:
        raise ValueError('preview_count_mismatch')
    return dict(status='offline_binding_review',eligibleRows=n,alignedCandidateRows=aligned,
                blockedRows=n-aligned,coveragePct=round(100*aligned/n,2) if n else None,
                reasonCounts=dict(counts),scoreFillPreview=dict(eligibleAlignedRows=aligned,classificationCounts=dict(preview),
                missingGamesCandidateRows=preview['missing_games_candidate'],noOverwrite=True,previewOnly=True,
                slotCoverage=summarize_slots(slots),seriesCoverage=dict(eligibleRows=series['eligible'],excludedAlignedRows=aligned-series['eligible'],
                    completeBefore=series['completeBefore'],hypotheticallyFillable=series['fillable'],
                    completeAfterHypotheticalFill=series['eligible'],twoGameMatches=series['twoGameMatches'],threeGameMatches=series['threeGameMatches'],
                    coverageBeforePct=round(100*series['completeBefore']/series['eligible'],2) if series['eligible'] else None,
                    coverageAfterHypotheticalFillPct=100.0 if series['eligible'] else None,
                    scope='aligned_rows_with_valid_agreeing_existing_score_evidence_not_daily_board')),
                requestsAttempted=0,sourceWrites=0,
                mappingIndependentlyVerified=False,approvedForImport=False,publicationEnabled=False)

def self_test():
    target=dt.date(2026,12,8)
    r=dict(id='ev_test',discipline='XD',tournament={'id':'tr_test'},match='mt_test',
           start='2026-12-08T23:00:00Z',status='finished',team_event=False,side1={'players':['pl_a','pl_b']},
           side2={'players':['pl_c','pl_d']},games=[[21,10],[21,15]],sets=[2,0],winner=1)
    b=dict(eventId='ev_test',fixtureId='fixture-test',discipline='XD',tournamentId='tr_test',
           drawMatchId='mt_test',bangkokDate='2026-12-09',sideAPlayerIds=['pl_b','pl_a'],sideBPlayerIds=['pl_c','pl_d'])
    payload=dict(data=[r],meta={})
    mappings=dict(profile='explicit-reviewed-source-id-v1',requestedUTCDate=target.isoformat(),fixtures=[b])
    assert review(payload,mappings,target)['reasonCounts']=={'aligned_forward':1}
    reversed_b=dict(b,sideAPlayerIds=b['sideBPlayerIds'],sideBPlayerIds=b['sideAPlayerIds'])
    assert review(payload,dict(mappings,fixtures=[reversed_b]),target)['reasonCounts']=={'aligned_reverse':1}
    for entries,reason in (([],'mapping_missing'),([b,b],'mapping_ambiguous'),
                           ([dict(b,bangkokDate='2026-12-08')],'date_mismatch_or_unverified'),
                           ([dict(b,tournamentId='tr_other')],'competition_identity_mismatch'),
                           ([dict(b,sideAPlayerIds=['pl_a','pl_e'])],'player_mapping_mismatch')):
        assert review(payload,dict(mappings,fixtures=entries),target)['reasonCounts']=={reason:1}
    assert review(dict(payload,data=[dict(r,winner=2)]),mappings,target)['reasonCounts']=={'score_or_structure_unready':1}
    for patch in ({'status':'live'},{'team_event':True},{'team_event':None}):
        assert review(dict(payload,data=[dict(r,**patch)]),mappings,target)['reasonCounts']=={'score_or_structure_unready':1}
    for existing,patch,expected in (
            ([None,None,None],{},'missing_games_candidate'),
            ([[21,10],None,None],{},'missing_games_candidate'),
            ([[21,10],[21,15],None],{},'already_complete_agrees'),
            ([[21,11],None,None],{},'existing_score_conflict'),
            ([None,None,[21,15]],{},'existing_score_conflict'),
            ([[10,8],None,None],{},'existing_scores_invalid'),
            ([None,None,None],{'existingWinner':2},'existing_score_conflict'),
            ([None,None,None],{'existingSets':[1,2]},'existing_score_conflict')):
        result=review(payload,dict(mappings,fixtures=[dict(b,existingGames=existing,**patch)]),target)
        assert result['scoreFillPreview']['classificationCounts']=={expected:1}
    result=review(payload,dict(mappings,fixtures=[dict(reversed_b,existingGames=[[10,21],None,None],existingWinner=2,existingSets=[0,2])]),target)
    assert result['scoreFillPreview']['missingGamesCandidateRows']==1
    three=dict(r,id='ev_three',match='mt_three',games=[[21,10],[10,21],[21,15]],sets=[2,1])
    b3=dict(b,eventId='ev_three',fixtureId='fixture-three',drawMatchId='mt_three',existingGames=[[21,10],[10,21],None])
    combined=review(dict(payload,data=[r,three]),dict(mappings,fixtures=[dict(b,existingGames=[[21,10],[21,15],None]),b3]),target)['scoreFillPreview']
    assert combined['seriesCoverage']['eligibleRows']==2 and combined['seriesCoverage']['coverageBeforePct']==50.0
    assert combined['slotCoverage']['game3']['eligible']==1 and combined['slotCoverage']['game3']['fillableMissing']==1
    assert combined['slotCoverage']['game1']['presentBefore']==2 and combined['slotCoverage']['game1']['fillableMissing']==0
    assert combined['seriesCoverage']['completeAfterHypotheticalFill']==2
    conflict=review(payload,dict(mappings,fixtures=[dict(b,existingGames=[[21,11],None,None])]),target)['scoreFillPreview']
    assert conflict['seriesCoverage']['excludedAlignedRows']==1 and conflict['seriesCoverage']['coverageBeforePct'] is None
    assert conflict['slotCoverage']['game1']['eligible']==0
    result=review(payload,mappings,target)
    assert result['scoreFillPreview']['classificationCounts']=={'existing_scores_unavailable':1}
    assert 'pl_a' not in json.dumps(result) and 'fixture-test' not in json.dumps(result)
    assert not result['approvedForImport'] and result['requestsAttempted']==0
    print('PASS: exact reviewed IDs, doubles sets, Bangkok rollover, reverse alignment and aggregate-only output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--bindings',required=True)
    p.add_argument('--utc-date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        print(json.dumps(review(read(a.input),read(a.bindings),a.utc_date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        print('Private binding review unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
