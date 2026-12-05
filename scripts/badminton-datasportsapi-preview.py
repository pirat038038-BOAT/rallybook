"""DataSportsAPI badminton shadow adapter; no production writes or API calls on import."""
import ast
import copy
import datetime as dt
import gzip
import re
import unicodedata
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo
from collections import Counter

BASE = 'https://api.datasportsapi.com/v2/fixtures'
PROVIDER = 'DataSportsAPI'
TZ = ZoneInfo('Asia/Bangkok')
S = runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportsapi.py')))

def normalize(raw, day, checked):
    if not isinstance(raw, dict) or raw.get('stale') is True:
        raise ValueError('invalid_or_stale_fixture')
    # Both documented full fixture schemas use nested status, team, league,
    # score and UTC startTime. Reuse the conservative sporting validation,
    # never its source identity, credential, quota or network functions.
    row = S['normalize'](raw, day, checked)
    row['id'] = 'datasportsapi-badminton-' + str(raw['id'])
    row['provider'] = PROVIDER
    row['source'] = BASE + '/' + str(raw['id'])
    for proof in row.get('fieldEvidence', {}).values():
        proof.update(provider=PROVIDER, source=row['source'], sourceMatchId=row['id'])
    # Only complete regular series enter final game-level evidence.
    if row['status'] == 'completed' and not S['valid_games'](row):
        row['periodScores'] = [[], []]
    return row

def normalize_summary(raw, day, checked):
    # Summary has a string status and scalar scores, not full fixture proof.
    if not isinstance(raw, dict) or raw.get('status') not in (
            'notstarted', 'inprogress', 'finished', 'postponed', 'canceled'):
        raise ValueError('invalid_summary_status')
    state = raw['status']
    fixture = dict(raw, status={'type':state},
                   homeScore={'current':raw.get('homeScore')},
                   awayScore={'current':raw.get('awayScore')},
                   winner=None)
    row = normalize(fixture, day, checked)
    row['sourceDetail'] = 'summary'
    if state == 'finished':
        # No finish type or explicit winner is supplied in this endpoint.
        row['status'] = 'unconfirmed'
        row['winner'] = None
        row['statusDetail'] = 'summary_finished_unverified'
    return row

def preview(pages, day, checked, mode='full'):
    """Validate already received pages; summary never proves a final winner."""
    if mode not in ('full', 'summary'):
        raise ValueError('invalid_preview_mode')
    stamp = dt.datetime.fromisoformat(checked)
    if stamp.tzinfo is None:
        raise ValueError('missing_observation_timezone')
    accepted, disputed, seen = {}, set(), set()
    invalid_ids = set()
    occurrences = Counter()
    unscoped_rejected = 0
    complete = False
    observed = 0
    for payload in pages:
        if complete:
            raise ValueError('extra_page_after_completion')
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise ValueError('invalid_envelope')
        meta = payload.get('meta')
        cursor, complete = S['board_meta'](meta, day)
        if type(meta.get('count')) is not int or meta['count'] != len(payload['data']):
            raise ValueError('page_count_mismatch')
        if cursor and cursor in seen:
            raise ValueError('repeated_cursor')
        if cursor:
            seen.add(cursor)
        observed += len(payload['data'])
        for raw in payload['data']:
            # An invalid observation with a trustworthy source ID cannot
            # silently disappear while its otherwise valid duplicate survives.
            ident = None
            if isinstance(raw, dict) and raw.get('sport') == 'badminton' and S['integer'](raw.get('id')) and raw['id'] > 0:
                ident = 'datasportsapi-badminton-' + str(raw['id'])
                occurrences[ident] += 1
            try:
                row = (normalize_summary if mode == 'summary' else normalize)(raw, day, checked)
                if ident is None or row['id'] != ident:
                    raise ValueError('invalid_source_identity')
            except (ValueError, TypeError, KeyError, AttributeError):
                if ident is None:
                    unscoped_rejected += 1
                else:
                    invalid_ids.add(ident)
                    accepted.pop(ident, None)
                continue
            if ident in invalid_ids or ident in disputed:
                continue
            if ident in accepted and accepted[ident] != row:
                disputed.add(ident)
                accepted.pop(ident)
            else:
                accepted[ident] = row
        if meta.get('complete') is not True:
            complete = False
            break
    disputed.update(ident for ident in invalid_ids if occurrences[ident] > 1)
    duplicates = sum(occurrences[ident] - 1 for ident in accepted)
    rejected = unscoped_rejected + sum(n for ident, n in occurrences.items() if ident not in accepted)
    rows = list(accepted.values())
    report = dict(provider=PROVIDER, date=day, checkedAt=checked,
                  mode=mode, received=observed, accepted=len(rows), rejected=rejected,
                  identicalDuplicates=duplicates,
                  conflictingIds=len(disputed), boardComplete=complete and not rejected,
                  statusCounts=dict(Counter(r['status'] for r in rows)),
                  populated={k:sum(bool(r.get(k)) for r in rows) for k in
                             ('country','round','gender','discipline')},
                  validFinalGames=sum(S['valid_games'](r) for r in rows),
                  publicationEnabled=False)
    return rows, report


def overlap(rows, archive, day):
    # Read-only comparison using the exact canonical identity policy, without
    # loading its network collectors or writing to the existing database.
    if not isinstance(archive, dict) or archive.get('date') != day or archive.get('sport') != 'badminton' or not isinstance(archive.get('matches'), list):
        return {'status':'archive_unavailable'}
    tree = ast.parse(pathlib.Path(__file__).with_name('refresh-sports-daily.py').read_text())
    names = {'identity','badminton_name_key','badminton_competition_key','badminton_exact_association','badminton_reported_sources','badminton_can_merge','badminton_prior_compatible','badminton_field_fill'}
    scope = {'dt':dt,'re':re,'unicodedata':unicodedata,'copy':copy}
    exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names], type_ignores=[]),'canonical_identity','exec'),scope)
    exact = scope['badminton_exact_association']
    key = scope['badminton_name_key']
    old = [r for r in archive['matches'] if isinstance(r,dict) and r.get('date')==day and isinstance(r.get('id'),str)]
    archive_id_counts = Counter(r['id'] for r in old)
    def disputed(r):
        links=r.get('alsoReportedBy',[])
        return bool(r.get('sourceConflicts') or not isinstance(links,list) or any(not isinstance(p,dict) or p.get('mappingConflict') for p in links))
    def same_provider(a,b):
        return a.get('provider')==b.get('provider')
    def safe(a,b):
        if archive_id_counts[b['id']]!=1 or disputed(a) or disputed(b):return False
        if same_provider(a,b):
            return scope['badminton_prior_compatible'](a,b)
        return scope['badminton_can_merge'](a,b)
    # Count all exact identity candidates before filtering unsafe bindings:
    # a conflicting second candidate must not make a first candidate unique.
    edges = [[j for j,b in enumerate(old) if exact(a,b)] for a in rows]
    incoming = Counter(j for candidates in edges for j in candidates)
    unique = ambiguous = unmatched = blocked = existing = 0
    safe_targets = set()
    ambiguous_targets = set()
    blocked_targets = set()
    fields = ('country','round','gender','discipline')
    gaps = Counter()
    verified_gaps = Counter()
    blocked_gaps = Counter()
    metadata_conflicts = Counter()
    recoverable_rows = 0
    recovery_targets = set()
    game_recovery_targets = set()
    final_review_targets = set()
    result_gaps = Counter()
    def known(v):
        return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('unknown','n/a','-','tbd','tba','null','none','ไม่ระบุ','ไม่มีข้อมูล')
    def final_result(r):
        score=r.get('score')
        winner=r.get('winner')
        if (r.get('status')!='completed' or r.get('sourceConflicts') or
            re.search(r'retir|walkover|walk.over|withdraw|abandon|cancel|default|awarded',str(r.get('statusDetail') or ''),re.I) or
            type(winner) is not int or winner not in (1,2) or
            not isinstance(score,list) or len(score)!=2 or
            not all(re.fullmatch(r'[0-2]',str(v)) for v in score)):
            return None
        values=list(map(str,score))
        if values[winner-1]!='2' or values[2-winner] not in ('0','1'):
            return None
        return values,winner
    def result_audit(a,b):
        # Align to the archived A/B order; use the production field recovery
        # policy on copies, never publish a score or overwrite evidence.
        source,target=copy.deepcopy(a),copy.deepcopy(b)
        if key(source.get('a'))==key(target.get('b')):
            for field in ('score','periodScores'):
                if isinstance(source.get(field),list) and len(source[field])==2:
                    source[field]=source[field][::-1]
            if type(source.get('winner')) is int and source['winner'] in (1,2):
                source['winner']=3-source['winner']
            source['a'],source['b']=source['b'],source['a']
            source['aId'],source['bId']=source.get('bId'),source.get('aId')
        incoming=final_result(source);old=final_result(target)
        if incoming is None:
            if source.get('statusDetail')=='summary_finished_unverified':
                result_gaps['summaryFinalUnverified']+=1
            return
        result_gaps['verifiedSourceFinals']+=1
        if target.get('periodScoreConflict') or source.get('periodScoreConflict'):
            result_gaps['blockedPeriodConflicts']+=1
            return
        if old is None:
            if target.get('status') in ('scheduled','live','unconfirmed') and not target.get('sourceConflicts'):
                result_gaps['possibleFinalStatusReview']+=1
            else:
                result_gaps['blockedFinalStatus']+=1
            return
        if incoming!=old:
            result_gaps['conflictingFinalResults']+=1
            return
        result_gaps['agreeingFinalResults']+=1
        before=copy.deepcopy(target.get('periodScores'))
        scope['badminton_field_fill'](target,source)
        if target.get('periodScoreConflict'):
            result_gaps['conflictingGameScores']+=1
        elif target.get('periodScores')!=before and S['valid_games'](target):
            result_gaps['possibleGameScoreRecovery']+=1
    for a, candidates in zip(rows,edges):
        if not candidates:
            unmatched += 1
        elif len(candidates)!=1 or incoming[candidates[0]]!=1:
            ambiguous += 1
            ambiguous_targets.update(candidates)
        elif not safe(a,old[candidates[0]]):
            blocked += 1
            blocked_targets.add(candidates[0])
        else:
            safe_targets.add(candidates[0])
            b = old[candidates[0]]
            if same_provider(a,b):existing += 1
            else:unique += 1
            before_game=result_gaps['possibleGameScoreRecovery']
            before_final=result_gaps['possibleFinalStatusReview']
            result_audit(a,b)
            if result_gaps['possibleGameScoreRecovery']>before_game:game_recovery_targets.add(candidates[0])
            if result_gaps['possibleFinalStatusReview']>before_final:final_review_targets.add(candidates[0])
            # Exercise the real field-fill policy on a private copy. A
            # populated source value is not proof it can fill the archive.
            target=copy.deepcopy(b)
            source=copy.deepcopy(a)
            scope['badminton_field_fill'](target,source)
            filled=False
            for field in fields:
                if known(a.get(field)) and not known(b.get(field)):
                    gaps[field] += 1
                    if known(target.get(field)) and target[field].strip()==a[field].strip() and isinstance(target.get('fieldEvidence',{}).get(field),dict):
                        verified_gaps[field] += 1
                        filled=True
                    else:
                        blocked_gaps[field] += 1
                elif known(a.get(field)) and known(b.get(field)) and a[field].strip().casefold()!=b[field].strip().casefold():
                    metadata_conflicts[field] += 1
            recoverable_rows += int(filled)
            if filled:recovery_targets.add(candidates[0])
    # Reverse coverage is measured against this observed archive only.
    # Assign every retained row to exactly one category. Duplicated archive
    # identities never count as verified even if only one kickoff matches.
    reverse = Counter()
    by_status = {}
    by_tournament = {}
    for i,r in enumerate(old):
        if i in safe_targets:state='verified'
        elif i in ambiguous_targets:state='ambiguous'
        elif i in blocked_targets:state='blocked'
        else:state='noExactCandidate'
        reverse[state]+=1
        status=r.get('status')
        status=status if isinstance(status,str) and status in ('scheduled','live','completed','postponed','cancelled','unconfirmed') else 'other'
        by_status.setdefault(status,Counter())[state]+=1
        # Use observed archive labels, not inferred tournament editions.
        # Keep countries and categories separate; no fuzzy grouping.
        group=tuple(r[k].strip() if known(r.get(k)) else '' for k in ('competition','country','gender','discipline'))
        entry=by_tournament.setdefault(group,Counter())
        entry[state]+=1
        entry['metadataRecoveryRows']+=int(i in recovery_targets)
        entry['gameRecoveryRows']+=int(i in game_recovery_targets)
        entry['finalStatusReviewRows']+=int(i in final_review_targets)
    def counts(c):
        return {'rows':sum(c[k] for k in ('verified','ambiguous','blocked','noExactCandidate')),**{k:c[k] for k in ('verified','ambiguous','blocked','noExactCandidate')}}
    return dict(status='review_only',archiveRows=len(old),archiveAttemptedAt=archive.get('attemptedAt'),
                archiveOverlap=counts(reverse),
                archiveOverlapByStatus={k:counts(v) for k,v in sorted(by_status.items())},
                archiveOverlapByTournament=[dict(zip(('competition','country','gender','discipline'),group))|counts(c)|{k:c[k] for k in ('metadataRecoveryRows','gameRecoveryRows','finalStatusReviewRows')} for group,c in sorted(by_tournament.items())],
                tournamentGroupingBasis='observed_archive_labels_not_verified_editions',
                duplicateArchiveIds=sum(n>1 for n in archive_id_counts.values()),
                previewRows=len(rows),uniqueExactPairs=unique,ambiguousPreviewRows=ambiguous,
                unmatchedPreviewRows=unmatched,blockedIdentityRows=blocked,existingSourceRows=existing,
                possibleMissingFieldRecovery={k:gaps[k] for k in fields},
                verifiedMetadataDryRun={k:verified_gaps[k] for k in fields},
                blockedMetadataDryRun={k:blocked_gaps[k] for k in fields},
                differentPopulatedMetadata={k:metadata_conflicts[k] for k in fields},
                rowsWithVerifiedMetadataRecovery=recoverable_rows,
                resultReview={k:result_gaps[k] for k in ('verifiedSourceFinals','summaryFinalUnverified','possibleFinalStatusReview','blockedFinalStatus','blockedPeriodConflicts','conflictingFinalResults','agreeingFinalResults','conflictingGameScores','possibleGameScoreRecovery')},
                policy='no_auto_merge_or_novel_fixture_claim')

def archive_overlap(rows, day, root=None):
    root = pathlib.Path(root) if root is not None else pathlib.Path(__file__).resolve().parents[1]
    if dt.date.fromisoformat(day).isoformat()!=day:
        raise ValueError('invalid_date')
    try:
        with gzip.open(root/'dist'/'sports-daily'/'badminton'/(day+'.json.gz'),'rt',encoding='utf-8') as f:
            archive = json.load(f)
    except (OSError,ValueError):
        return {'status':'archive_unavailable'}
    return overlap(rows, archive, day)

def self_test():
    day='2026-12-02'
    checked=day+'T12:00:00+07:00'
    raw=dict(sport='badminton',id=41,startTime=day+'T02:00:00Z',
             home=dict(id=1,name='Synthetic A',kind='individual'),
             away=dict(id=2,name='Synthetic B',kind='individual'),
             league=dict(id=9,name='Synthetic Men Singles'),
             status=dict(type='finished',finish='regular'),winner='home',
             homeScore=dict(current=2,periods=dict(period1=21,period2=21)),
             awayScore=dict(current=0,periods=dict(period1=15,period2=17)))
    def page(items,cursor=None):
        return dict(data=items,meta=dict(date=day,sport='badminton',tz='Asia/Bangkok',
                    count=len(items),complete=True,nextCursor=cursor,hasNextPage=bool(cursor)))
    rows,r=preview([page([raw])],day,checked)
    assert r['boardComplete'] and r['validFinalGames']==1
    assert rows[0]['id']=='datasportsapi-badminton-41' and rows[0]['provider']==PROVIDER
    assert rows[0]['time']=='09:00' and rows[0]['prices']==[None,None]
    assert not r['publicationEnabled']
    rows,r=preview([page([raw],'next')],day,checked)
    assert not r['boardComplete'] and len(rows)==1
    rows,r=preview([page([raw],'next'),page([dict(raw,stale=True),dict(raw,startTime=day+'T03:00:00Z')])],day,checked)
    assert not rows and r['conflictingIds']==1 and r['rejected']==3
    rows,r=preview([page([raw,dict(raw,id=42,sport='football')])],day,checked)
    assert len(rows)==1 and r['rejected']==1 and not r['boardComplete']
    rows,r=preview([page([raw,raw,dict(raw,startTime=day+'T03:00:00Z')])],day,checked)
    assert not rows and r['rejected']==3 and r['identicalDuplicates']==0
    # A malformed same-ID observation blocks the entire group, in either
    # order or across pages. Unrelated valid IDs remain available for review.
    for invalid in (dict(raw,stale=True),dict(raw,startTime='bad'),
                    dict(raw,home=None),dict(raw,startTime='2026-12-03T02:00:00Z')):
        for pair in ([raw,invalid],[invalid,raw]):
            for pages in ([page(pair+[dict(raw,id=43)])],
                          [page([pair[0]],'next'),page([pair[1],dict(raw,id=43)])]):
                kept,report=preview(pages,day,checked)
                assert [r['id'] for r in kept]==['datasportsapi-badminton-43']
                assert report['conflictingIds']==1 and report['rejected']==2
                assert report['identicalDuplicates']==0 and not report['boardComplete']
                assert report['received']==report['accepted']+report['rejected']+report['identicalDuplicates']
    kept,report=preview([page([raw,raw,dict(raw,stale=True)])],day,checked)
    assert not kept and report['rejected']==3 and report['identicalDuplicates']==0
    kept,report=preview([page([raw,dict(raw,sport='football')])],day,checked)
    assert len(kept)==1 and report['rejected']==1 and report['conflictingIds']==0
    kept,report=preview([page([dict(raw,stale=True)])],day,checked)
    assert not kept and report['rejected']==1 and report['conflictingIds']==0
    summary=dict(raw,status='finished',homeScore=2,awayScore=0)
    rows,r=preview([page([summary])],day,checked,mode='summary')
    assert len(rows)==1 and rows[0]['status']=='unconfirmed' and rows[0]['winner'] is None
    assert r['validFinalGames']==0 and rows[0]['periodScores']==[[],[]]
    rows,r=preview([page([dict(summary,status='notstarted',homeScore=None,awayScore=None)])],day,checked,mode='summary')
    assert rows[0]['status']=='scheduled'
    full,_=preview([page([raw])],day,checked)
    candidate=dict(full[0],provider='Scores24',id='scores24-badminton-1',a=full[0]['b'],b=full[0]['a'],country='')
    full[0]['country']='Thailand'
    archive=dict(sport='badminton',date=day,matches=[candidate])
    audit=overlap(full,archive,day)
    assert audit['uniqueExactPairs']==1 and audit['possibleMissingFieldRecovery']['country']==1
    assert audit['verifiedMetadataDryRun']['country']==1 and audit['rowsWithVerifiedMetadataRecovery']==1
    assert candidate['country']=='' and full[0]['country']=='Thailand'
    unproven=copy.deepcopy(full[0]);unproven.setdefault('fieldEvidence',{})['country']={'provider':'Other','source':'https://example.invalid','checkedAt':checked}
    result=overlap([unproven],archive,day)
    assert result['possibleMissingFieldRecovery']['country']==1 and result['verifiedMetadataDryRun']['country']==0 and result['blockedMetadataDryRun']['country']==1
    assert result['rowsWithVerifiedMetadataRecovery']==0
    result=overlap(full,dict(archive,matches=[dict(candidate,country='Malaysia')]),day)
    assert result['differentPopulatedMetadata']['country']==1 and result['verifiedMetadataDryRun']['country']==0
    assert overlap(full,dict(archive,matches=[candidate,dict(candidate,id='other-badminton-2')]),day)['ambiguousPreviewRows']==1
    assert overlap(full,dict(archive,matches=[dict(candidate,sourceConflicts=[{}])]),day)['blockedIdentityRows']==1
    assert overlap(full,dict(archive,date='2026-12-01'),day)['status']=='archive_unavailable'
    assert overlap(full+[dict(full[0],id='datasportsapi-badminton-42')],archive,day)['ambiguousPreviewRows']==2
    link=dict(provider=PROVIDER,source=full[0]['source'],sourceMatchId=full[0]['id'],
              teamIds=[full[0]['bId'],full[0]['aId']],sourceLeagueId=full[0]['sourceLeagueId'])
    bound=dict(candidate,alsoReportedBy=[link])
    assert overlap(full,dict(archive,matches=[bound]),day)['uniqueExactPairs']==1
    for change in (dict(teamIds=['changed','changed']),dict(sourceMatchId='other'),dict(sourceLeagueId='other'),dict(mappingConflict=True)):
        bad=dict(bound,alsoReportedBy=[dict(link,**change)])
        result=overlap(full,dict(archive,matches=[bad]),day)
        assert result['blockedIdentityRows']==1 and result['possibleMissingFieldRecovery']['country']==0
        assert overlap(full,dict(archive,matches=[candidate,bad]),day)['ambiguousPreviewRows']==1
    own=dict(full[0],country='')
    result=overlap(full,dict(archive,matches=[own]),day)
    assert result['existingSourceRows']==1 and result['uniqueExactPairs']==0
    assert overlap(full,dict(archive,matches=[dict(own,aId='changed')]),day)['blockedIdentityRows']==1
    # Reverse denominators are distinct from the provider-side counts.
    no_match=dict(candidate,id='unrelated',start=day+'T15:00:00+07:00',status='scheduled')
    result=overlap(full,dict(archive,matches=[candidate,no_match]),day)

    assert result['archiveOverlap']=={'rows':2,'verified':1,'ambiguous':0,'blocked':0,'noExactCandidate':1}
    assert result['archiveOverlapByStatus']['scheduled']['noExactCandidate']==1
    duplicate=dict(no_match,id=candidate['id'])
    result=overlap(full,dict(archive,matches=[candidate,duplicate]),day)
    assert result['duplicateArchiveIds']==1 and result['blockedIdentityRows']==1
    assert result['archiveOverlap']['verified']==0 and result['archiveOverlap']['blocked']==1
    result=overlap(full,dict(archive,matches=[candidate,dict(candidate,id='other')]),day)
    assert result['archiveOverlap']['ambiguous']==2 and result['ambiguousPreviewRows']==1
    result=overlap(full,dict(archive,matches=[dict(candidate,alsoReportedBy='invalid')]),day)
    assert result['archiveOverlap']['blocked']==1
    result=overlap([],archive,day)
    assert result['archiveOverlap']['noExactCandidate']==1
    assert result['archiveOverlap']['verified']==0
    # Tournament groups use archive labels and preserve independent
    # denominator and recovery counts, including missing labels.
    groups=overlap(full,dict(archive,matches=[candidate,dict(no_match,country='Malaysia'),dict(no_match,id='unknown',competition=None,country='TBD')]),day)
    breakdown=groups['archiveOverlapByTournament']
    assert len(breakdown)==3 and sum(g['rows'] for g in breakdown)==3
    for field in ('verified','ambiguous','blocked','noExactCandidate'):
        assert sum(g[field] for g in breakdown)==groups['archiveOverlap'][field]
    assert sum(g['metadataRecoveryRows'] for g in breakdown)==1
    assert next(g for g in breakdown if not g['competition'])['country']==''
    assert next(g for g in breakdown if g['country']=='Malaysia')['noExactCandidate']==1
    assert overlap([],dict(archive,matches=[]),day)['archiveOverlapByTournament']==[]
    # Archive sides are reversed: incoming 2:0 becomes 0:2.
    reversed_final=dict(candidate,score=['0','2'],winner=2,periodScores=[[],[]])
    result=overlap(full,dict(archive,matches=[reversed_final]),day)['resultReview']
    assert result['agreeingFinalResults']==1 and result['possibleGameScoreRecovery']==1
    assert overlap(full,dict(archive,matches=[reversed_final]),day)['archiveOverlapByTournament'][0]['gameRecoveryRows']==1
    result=overlap(full,dict(archive,matches=[dict(reversed_final,score=['2','0'],winner=1)]),day)['resultReview']
    assert result['conflictingFinalResults']==1 and result['possibleGameScoreRecovery']==0
    result=overlap(full,dict(archive,matches=[dict(reversed_final,periodScores=[['16','18'],['21','21']])]),day)['resultReview']
    assert result['conflictingGameScores']==1
    result=overlap(full,dict(archive,matches=[dict(reversed_final,periodScoreConflict=True)]),day)['resultReview']
    assert result['blockedPeriodConflicts']==1
    result=overlap(full,dict(archive,matches=[dict(reversed_final,status='scheduled',score=[None,None],winner=None)]),day)['resultReview']
    assert result['possibleFinalStatusReview']==1 and result['possibleGameScoreRecovery']==0
    assert overlap(full,dict(archive,matches=[dict(reversed_final,status='scheduled',score=[None,None],winner=None)]),day)['archiveOverlapByTournament'][0]['finalStatusReviewRows']==1
    compact,_=preview([page([summary])],day,checked,mode='summary')
    assert overlap(compact,dict(archive,matches=[reversed_final]),day)['resultReview']['summaryFinalUnverified']==1
    assert reversed_final['periodScores']==[[],[]]
    print('PASS: DataSportsAPI shadow adapter identity, local dates, partial pages, scores and quarantine; exact overlap, source binding and final result audit')

if __name__=='__main__':
    self_test()
