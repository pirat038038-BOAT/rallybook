"""Rebuild retained sports details in ephemeral CI; prohibit Python network access."""
import datetime as dt,gzip,json,pathlib,runpy,socket,subprocess
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
def blocked(*args,**kwargs):
    raise RuntimeError('Offline retained detail build attempted network access')
# Run in-process, with socket creation/connections blocked. No provider keys
# are passed by the workflow, and no commit or deploy step exists.
socket.create_connection=blocked
socket.socket.connect=blocked
socket.socket.connect_ex=blocked
socket.getaddrinfo=blocked
subprocess.Popen=blocked
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def main():
    sports=('football','basketball','volleyball','badminton')
    base=ROOT/'dist/sports-daily'
    before={p:p.read_bytes() for sport in sports for p in (base/sport).glob('*.json.gz')}
    if not before:raise AssertionError('No retained fixtures')
    report=runpy.run_path(str(ROOT/'scripts/build-sports-details.py'))['build']()
    for p,b in before.items():
        if p.read_bytes()!=b:raise AssertionError('Canonical fixture changed: '+str(p))
    for sport in sports:
        detail=read(ROOT/'dist/sports-detail'/sport/'history.json.gz')
        if detail.get('sport')!=sport or not isinstance(detail.get('lookup'),dict):raise AssertionError('Invalid detail archive '+sport)
        rows=0
        for p in (base/sport).glob('*.json.gz'):
            doc=read(p)
            if doc.get('sport')!=sport:raise AssertionError('Wrong sport '+str(p))
            ids=[r['id'] for r in doc['matches']]
            if any(i not in detail['lookup'] for i in ids):raise AssertionError('Missing detail route '+str(p))
            rows+=len(ids)
        if not rows:raise AssertionError('No fixture rows '+sport)
        print(json.dumps({'sport':sport,'retainedFixtureRows':rows,'historyMatches':report[sport]['history'],'allDetailRoutesPresent':True,'canonicalInputsUnchanged':True,'networkRequests':0}),flush=True)
    quality=read(ROOT/'dist/sports-detail/badminton/data-quality.json.gz')
    retention=quality['historyRetentionReview']
    assert retention['canonicalInputsChanged'] is False and retention['requestsAttempted']==0
    assert retention==report['badminton']['historyRetentionReview']
    diagnostics=retention['conflictDiagnostics']
    assert sum(diagnostics['fieldPatterns'].values())==diagnostics['groups']
    assert diagnostics['groups']==sum(retention['counts'].get(k,0) for k in ('cross_date_identity_conflict','same_id_identity_conflict'))
    assert 0<=diagnostics['groupsWithValidFinal']<=diagnostics['groupsWithCompletedObservation']<=diagnostics['groups']
    for field,n in diagnostics['fieldCounts'].items():
        assert sum(v for k,v in diagnostics['fieldPatterns'].items() if field in k.split('+'))==n
    print('BADMINTON_HISTORY_CONFLICT_FIELDS '+json.dumps(diagnostics,sort_keys=True),flush=True)
    kickoff=retention['kickoffReview']
    assert kickoff['groups']==diagnostics['fieldCounts'].get('start',0)
    assert sum(kickoff['reasons'].values())==sum(kickoff['timeDifferenceBuckets'].values())==kickoff['groups']
    assert kickoff['automaticCorrections']==0
    for reason,n in kickoff['reasons'].items():
        assert sum(v.get(reason,0) for v in kickoff['byProvider'].values())==n
        assert 0<=kickoff['validFinalByReason'].get(reason,0)<=n
    print('BADMINTON_KICKOFF_EVIDENCE '+json.dumps(kickoff,sort_keys=True),flush=True)
    recovery=retention['resultRecoveryReview']
    assert recovery['groups']==kickoff['groups']==sum(recovery['reasons'].values())
    assert recovery['groupsWithValidFinal']==sum(kickoff['validFinalByReason'].values())
    assert recovery['groups']-recovery['reasons'].get('no_valid_final',0)==recovery['groupsWithValidFinal']
    assert sum(recovery['candidateGameEvidence'].values())==sum(recovery['reasons'].get(k,0) for k in ('same_day_consistent_final_candidate','cross_day_consistent_final_candidate'))
    assert recovery['automaticCorrections']==0 and recovery['publicationEnabled'] is False
    print('BADMINTON_RESULT_RECOVERY_EVIDENCE '+json.dumps(recovery,sort_keys=True),flush=True)
    detail=read(ROOT/'dist/sports-detail/badminton/history.json.gz')
    evaluator=runpy.run_path(str(ROOT/'scripts/badminton-private-history-evaluation.py'))
    valid_games=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))['valid_games']
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'))
    simulations=[]
    for entry in plan['eligibleDates']:
        day=entry['date']
        empty={'scope':'historical_review_only','publicationEnabled':False,'date':day,'observedAt':now.isoformat(),'rows':[],
               'reports':[{'provider':'SportsAPI','date':day,'status':'deferred','matches':0}]}
        review=evaluator['evaluate'](detail,empty,now,valid_games)
        assert sum(review['reasons'].values())==review['retainedUnresolvedPreviewTargets']
        assert review['confirmedResultsAdded']==review['verifiedKickoffsAdded']==review['requestsAttempted']==0
        assert review['publicationEnabled'] is False and review['capturedRows']==0
        assert review['reasons'].get('exact_result_candidate_time_requires_review',0)==0
        simulations.append(review)
    print('BADMINTON_PRIVATE_CAPTURE_UNAVAILABLE_SIMULATION '+json.dumps(simulations,sort_keys=True),flush=True)
    reviewed=[r for r in detail['matches'] if r.get('historyIdentityReview')]
    for row in reviewed:
        assert row.get('sourceConflicts') and row['status']=='unconfirmed' and row['winner'] is None
        assert row['bwfRanks']==[None,None] and row['prices']==[None,None] and not row.get('priceInfo')
    preview_counts=retention['resultPreviewCounts']
    previews=[r for r in detail['matches'] if r.get('resultReviewPreview')]
    assert preview_counts['eligible']==preview_counts['attached']+preview_counts['excludedByCanonicalBinding']
    assert preview_counts['attached']==len(previews)
    assert preview_counts['confirmedResultsAdded']==0
    independent=retention['independentKickoffReview']
    assert independent['eligibleTargets']==preview_counts['eligible']==sum(independent['reasons'].values())
    assert independent['scope']=='retained_same_day_independent_source_review_only'
    assert independent['automaticCorrections']==independent['confirmedResultsAdded']==independent['requestsAttempted']==0
    assert all(0<n<=independent['reasons'].get('independent_exact_kickoff_candidate',0) for n in independent['candidateProviderCounts'].values())
    print('BADMINTON_INDEPENDENT_KICKOFF_REVIEW '+json.dumps(independent,sort_keys=True),flush=True)
    expanded=retention['expandedKickoffReview']
    assert expanded['scope']=='retained_same_day_ordered_and_reversed_review_only'
    assert expanded['eligibleTargets']==independent['eligibleTargets']==sum(expanded['reasons'].values())
    assert sum(expanded['candidateOrientationCounts'].values())==expanded['reasons'].get('independent_exact_kickoff_candidate',0)
    assert expanded['automaticCorrections']==expanded['confirmedResultsAdded']==expanded['requestsAttempted']==0
    print('BADMINTON_EXPANDED_KICKOFF_REVIEW '+json.dumps(expanded,sort_keys=True),flush=True)
    gap=retention['corroborationGapReview']
    assert gap['scope']=='unresolved_ordered_corroboration_gap_review_only'
    assert gap['targets']==independent['eligibleTargets']-independent['reasons'].get('independent_exact_kickoff_candidate',0)==sum(gap['reasons'].values())
    assert all(0<n<=gap['targets'] for n in gap['sameDateProviderPresence'].values())
    assert gap['requestsAttempted']==gap['automaticCorrections']==gap['confirmedResultsAdded']==0
    print('BADMINTON_CORROBORATION_GAPS '+json.dumps(gap,sort_keys=True),flush=True)
    category=retention['categoryRecoveryReview']
    assert category['scope']=='unresolved_category_and_date_recovery_review_only'
    assert category['categoryTargets']==gap['reasons'].get('category_mismatch_or_missing',0)==sum(category['categoryReasons'].values())
    assert category['noOtherProviderTargets']==gap['reasons'].get('no_other_provider_same_date',0)==sum(category['noOtherProviderTargetsByDate'].values())
    assert all(0<n<=category['categoryTargets'] for n in category['categoryProviderPresence'].values())
    assert all(dt.date.fromisoformat(day).isoformat()==day for day in category['noOtherProviderTargetsByDate'])
    assert category['requestsAttempted']==category['automaticCorrections']==category['confirmedResultsAdded']==0
    print('BADMINTON_CATEGORY_RECOVERY '+json.dumps(category,sort_keys=True),flush=True)
    plan=runpy.run_path(str(ROOT/'scripts/badminton-targeted-history-probe.py'))['plan'](quality,dt.datetime.now(ZoneInfo('Asia/Bangkok')))
    assert sum(d['targets'] for d in plan['eligibleDates'])+plan['deferredOutside30Days']==category['noOtherProviderTargets']
    assert plan['selected']==(plan['eligibleDates'][0] if plan['eligibleDates'] else None)
    assert plan['maxProviderRequests']==4 and plan['publicationEnabled'] is False
    print('BADMINTON_TARGETED_HISTORY_PLAN '+json.dumps(plan,sort_keys=True),flush=True)
    planner=runpy.run_path(str(ROOT/'scripts/badminton-targeted-history-probe.py'))['plan']
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'))
    initial=planner(quality,now)
    if initial['selected']:
        retry=planner(quality,now,{initial['selected']['date']:now.isoformat()})
        assert retry['cooldownDates'][0]['date']==initial['selected']['date']
        assert retry['dueDates']==initial['eligibleDates'][1:]
        assert retry['selected']==(initial['eligibleDates'][1] if len(initial['eligibleDates'])>1 else None)
        print('BADMINTON_TARGETED_RETRY_ROTATION '+json.dumps({'scope':'offline_retry_simulation','initialDate':initial['selected']['date'],'nextSelected':retry['selected'],'cooldownDates':retry['cooldownDates'],'requestsAttempted':0},sort_keys=True),flush=True)
    assert preview_counts['eligible']<=recovery['reasons'].get('same_day_consistent_final_candidate',0)
    for row in previews:
        p=row['resultReviewPreview']
        assert row['status']=='unconfirmed' and row.get('sourceConflicts') and row['winner'] is None
        assert len(row['aliasIds'])==1 and row['date']==p['date']
        assert p['scope']=='same_day_source_result_review_only' and p['confirmedResult'] is False and p['kickoffVerified'] is False
        assert row['bwfRanks']==[None,None] and row['prices']==[None,None]
        assert sum(p['score'])==len(p['periodScores'][0])==len(p['periodScores'][1])
    print('BADMINTON_RESULT_REVIEW_PREVIEWS '+json.dumps(preview_counts,sort_keys=True),flush=True)
    kickoff_counts=retention['kickoffPreviewCounts']
    kickoff_previews=[r for r in detail['matches'] if r.get('kickoffReviewPreview')]
    assert kickoff_counts['eligible']==independent['reasons'].get('independent_exact_kickoff_candidate',0)
    assert kickoff_counts['eligible']==kickoff_counts['attached']+kickoff_counts['excludedByCanonicalBinding']
    assert kickoff_counts['attached']==len(kickoff_previews) and kickoff_counts['verifiedKickoffsAdded']==0
    for row in kickoff_previews:
        p=row['kickoffReviewPreview']
        assert row.get('resultReviewPreview') and row['status']=='unconfirmed' and row['winner'] is None and row.get('sourceConflicts')
        assert p['scope']=='cross_provider_kickoff_candidate_only' and p['date']==row['date']
        assert p['kickoffVerified'] is p['confirmedResult'] is p['upstreamIndependenceVerified'] is False
        assert p['providers'] and row['provider'] not in p['providers']
        assert dt.datetime.fromisoformat(p['candidateStart']).astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==row['date']
    print('BADMINTON_KICKOFF_REVIEW_PREVIEWS '+json.dumps(kickoff_counts,sort_keys=True),flush=True)
    print('BADMINTON_HISTORY_RETENTION '+json.dumps({'counts':retention['counts'],'quarantinedCanonicalRecords':len(reviewed),'canonicalInputsUnchanged':True,'requestsAttempted':0}),flush=True)
    day='2026-12-08'
    p=base/'football'/(day+'.json.gz')
    if p.exists():
        form=read(ROOT/'dist/sports-detail/football/form'/(day+'.json.gz'))
        audit=runpy.run_path(str(ROOT/'scripts/football-v932-projected-coverage.py'))
        r=audit['audit'](read(p)['matches'],form,day,dt.datetime.now(ZoneInfo('Asia/Bangkok')))
        print('FOOTBALL_REBUILT_COVERAGE '+json.dumps({'date':day,'rows':r['evaluatedRows'],'projection':r['projection'],'columns':{k:v for k,v in r['columns'].items() if k in ('rankA','rankB','pointsA','pointsB','verifiedFirstHalf','verifiedSecondHalf','historyAOverall5','historyBOverall5')}},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
