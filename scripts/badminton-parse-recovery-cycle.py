"""Explicit opt-in private calendar-to-match recovery cycle."""
import argparse
import datetime as dt
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
R=runpy.run_path(str(ROOT/'badminton-parse-first-run-readiness.py'))
B=runpy.run_path(str(ROOT/'badminton-parse-recovery-batch.py'))
W=R['W']
K=runpy.run_path(str(ROOT/'badminton-parse-ranking-health.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def cycle(calendar_db,ledger_db,match_db,target,*,limit=3,live=False,key='',now=None,
          calendar=None,detail=None,checkpoint=None,repair_core_fields=False,metadata_db=None,game_db=None,ranking_db=None,ranking_top=100,ranking=None,protect_weekly_ranking=False,retention_db=None):
    if type(limit) is not int or not 1<=limit<=4:
        raise ValueError('invalid_cycle_limit')
    if type(protect_weekly_ranking) is not bool or (protect_weekly_ranking and ranking_db is None):
        raise ValueError('ranking_protection_requires_archive')
    cal,ledger,match=map(W['private_path'],(calendar_db,ledger_db,match_db))
    metadata_db=W['private_path'](metadata_db) if metadata_db is not None else None
    game_db=W['private_path'](game_db) if game_db is not None else None
    ranking_db=W['private_path'](ranking_db) if ranking_db is not None else None
    retention_db=W['private_path'](retention_db) if retention_db is not None else None
    if type(ranking_top) is not int or not 1<=ranking_top<=1800:raise ValueError('invalid_ranking_top')
    paths=[cal,ledger,match]+[x for x in (metadata_db,game_db,ranking_db,retention_db) if x is not None]
    for i,x in enumerate(paths):
        if not x.parent.is_dir():raise ValueError('private_parent_required')
        for y in paths[:i]:
            if x==y or (x.exists() and y.exists() and x.samefile(y)):
                raise ValueError('distinct_private_paths_required')
    clock=lambda: now or dt.datetime.now(UTC)
    ready=R['readiness'](cal,ledger,match,target,clock())
    report=dict(targetDate=target.isoformat(),mode='live_opt_in' if live else 'dry_run',
                maxRequests=limit,requestsAttempted=0,reservedCredits=0,
                publicationEnabled=False,officialDataImported=False,readinessBefore=ready,
                readinessAfter=None,calendarOutcome=None,matchBatch=None,
                metadataRequested=metadata_db is not None,gameProjectionRequested=game_db is not None,
                retentionRequested=retention_db is not None,rankingRequested=ranking_db is not None,rankingProtectionEnabled=protect_weekly_ranking,
                rankingProtectedRequestSlots=0,rankingProtectedCredits=0,rankingRefresh=None,rankingCycleStatus='not_requested' if ranking_db is None else 'not_run')
    def emit(status):
        report['status']=status
        if checkpoint is not None:checkpoint(report)
        return report
    if ready['matchArchiveStatus'] not in ('private_archive_observed','no_archived_observations'):
        return emit('match_archive_not_ready')
    if ready['calendarStatus']=='archive_invalid':
        return emit('calendar_archive_invalid')
    def ranking_protection(capacity):
        # This is a planning holdback, not a ledger reservation. The final
        # ranking worker still atomically checks the shared ledger.
        if not protect_weekly_ranking or capacity<1:return capacity
        preview=K['refresh'](ranking_db,ledger,clock(),top=ranking_top)
        report['rankingRefresh']=preview
        if preview['status']!='dry_run_ready':return capacity
        h=K['L']['health'](ledger,clock())
        if h['status']!='ledger_ready':return capacity
        cost=preview['estimatedRefreshCredits']
        calendar_hold=int(not live and ready['calendarRefreshEligible'])
        if h['remainingBudget']<cost+calendar_hold or h['minuteCap']-h['recentAttempts']<1+calendar_hold:
            return capacity
        report.update(rankingProtectedRequestSlots=1,rankingProtectedCredits=cost)
        return max(0,min(capacity-1,h['remainingBudget']-cost-calendar_hold,
                         h['minuteCap']-h['recentAttempts']-1-calendar_hold))
    if not live:
        if ranking_db is not None:
            report['rankingRefresh']=K['refresh'](ranking_db,ledger,clock(),top=ranking_top)
            report['rankingCycleStatus']='advisory_only_after_matches'
        if ready['matchPlanReady']:
            # Preview the actual selected recovery options, not just the base plan.
            capacity=ranking_protection(limit-int(ready['calendarRefreshEligible']))
            if capacity>0:
                report['matchBatch']=B['batch'](cal,ledger,match,target,limit=capacity,now=now,
                    metadata_db=metadata_db,game_db=game_db,repair_core_fields=repair_core_fields,retention_db=retention_db)
        return emit('dry_run_ready')
    if not isinstance(key,str) or not key.strip():
        return emit('missing_credential')
    remaining=limit
    if ready['calendarRefreshEligible']:
        emit('calendar_attempt_pending')
        result=W['guarded_probe'](ledger,'calendar',key,year=target.year,now=now,
                                 due_only=True,calendar=calendar or W['calendar_staging_probe'](cal))
        saved=result.get('diagnostic',{}).get('privateStaging',{})
        attempts=result['requestsAttempted']
        credits=result.get('budget',{}).get('reservedCredits',0)
        report.update(requestsAttempted=attempts,reservedCredits=credits,
                      calendarOutcome=dict(status=result['status'],storageStatus=saved.get('status','not_staged'),
                                           requestsAttempted=attempts,reservedCredits=credits))
        remaining-=attempts
        ready=R['readiness'](cal,ledger,match,target,clock())
        report['readinessAfter']=ready
        if result['status'] not in ('preview_ok','preview_partial_or_empty') or not result.get('outcomeRecorded') or saved.get('status') not in ('staged_private_candidates','already_staged'):
            return emit('calendar_refresh_stopped')
        emit('calendar_refresh_observed')
    if not ready['matchPlanReady']:
        return emit('match_plan_unavailable')
    if remaining<=0:
        return emit('cycle_limit_reached')
    emit('match_batch_pending')
    calendar_attempts=report['requestsAttempted']
    calendar_credits=report['reservedCredits']
    def match_checkpoint(value):
        report['matchBatch']=value
        report['requestsAttempted']=calendar_attempts+value['requestsAttempted']
        report['reservedCredits']=calendar_credits+value['reservedCredits']
        emit('match_batch_in_progress')
    match_capacity=ranking_protection(remaining)
    if match_capacity:
        batch=B['batch'](cal,ledger,match,target,limit=match_capacity,live=True,key=key,now=now,
                         detail=detail,checkpoint=match_checkpoint,repair_core_fields=repair_core_fields,
                         metadata_db=metadata_db,game_db=game_db,retention_db=retention_db)
        report['matchBatch']=batch
        report['requestsAttempted']=calendar_attempts+batch['requestsAttempted']
        report['reservedCredits']=calendar_credits+batch['reservedCredits']
        report['readinessAfter']=R['readiness'](cal,ledger,match,target,clock())
        if batch['status']!='batch_completed':
            return emit('match_batch_stopped')
    else:
        report['matchBatch']={'status':'deferred_for_weekly_ranking','requestsAttempted':0,'reservedCredits':0}
        emit('match_batch_deferred')
    if ranking_db is not None:
        if report['requestsAttempted']>=limit:
            report['rankingCycleStatus']='deferred_cycle_limit'
        else:
            base_attempts=report['requestsAttempted']
            base_credits=report['reservedCredits']
            def rank_checkpoint(value):
                report['rankingRefresh']=value
                report['requestsAttempted']=base_attempts+value['requestsAttempted']
                report['reservedCredits']=base_credits+value['reservedCredits']
                emit('ranking_refresh_in_progress')
            try:
                ranks=K['refresh'](ranking_db,ledger,now,top=ranking_top,live=True,key=key,
                                   runner=ranking,checkpoint=rank_checkpoint)
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
                report['rankingCycleStatus']='ranking_refresh_unavailable'
                return emit('ranking_refresh_stopped')
            report['rankingRefresh']=ranks
            report['rankingCycleStatus']=ranks['status']
            report['requestsAttempted']=base_attempts+ranks['requestsAttempted']
            report['reservedCredits']=base_credits+ranks['reservedCredits']
            if ranks['status'] not in ('fresh_observation','refresh_deferred','ranking_refresh_observed'):
                return emit('ranking_refresh_stopped')
    return emit('cycle_completed')

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    C=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    M=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    MS=runpy.run_path(str(ROOT/'badminton-parse-match-metadata.py'))
    RS=K['S']
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        M['initialize'](match)
        meta,games=[pathlib.Path(td)/n for n in ('metadata.sqlite','games.sqlite')]
        ranks=pathlib.Path(td)/'ranks.sqlite'
        retention=pathlib.Path(td)/'retention.sqlite'
        calls=[]
        row=dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',
                 tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
        def calendar(key,year):
            calls.append('calendar')
            saved=C['ingest'](cal,dict(status='success',data=dict(year=year,tournaments=[row],total_tournaments=1)),year,now,now)
            return dict(status='preview_ok',requestsAttempted=1,privateStaging=saved)
        def detail(key,operation,code,date):
            calls.append('matches')
            payload=dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',court='Court 1',score_string='21-18 21-17')]})
            saved=M['stage'](match,payload,code,date,now,now)
            metadata=MS['stage'](meta,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved,privateMetadata=metadata)
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail)
        assert r['status']=='dry_run_ready' and not calls and not cal.exists()
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key',limit=1)
        assert r['status']=='cycle_limit_reached' and r['requestsAttempted']==1 and calls==['calendar']
        preview=cycle(cal,ledger,match,target,now=now,metadata_db=meta,game_db=games,retention_db=retention)
        assert preview['retentionRequested'] and not retention.exists()
        assert preview['matchBatch']['plannedRequests']==1 and not meta.exists() and not games.exists()
        checkpoints=[]
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key',limit=2,
                metadata_db=meta,game_db=games,retention_db=retention,checkpoint=lambda v:checkpoints.append((v['status'],v['requestsAttempted'],v['reservedCredits'])))
        assert r['status']=='cycle_completed' and r['requestsAttempted']==1 and calls==['calendar','matches']
        assert r['matchBatch']['coverageAfter']==100.0 and 'Synthetic A' not in json.dumps(r)
        assert r['matchBatch']['metadataColumnCoverageAfter']['court']['coveragePct']==100.0
        assert r['matchBatch']['gameProjection']['inserted']==1
        assert r['matchBatch']['retentionStore']['sidecarRefreshed'] and retention.exists()
        assert r['matchBatch']['retentionStore']['requestsAttempted']==0
        assert ('match_batch_in_progress',1,1) in checkpoints
        assert r['reservedCredits']==1
        assert 'synthetic-key' not in json.dumps(r)
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key')
        assert r['requestsAttempted']==0 and len(calls)==2
        def ranking(key):
            calls.append('ranking')
            row=dict(player_id='synthetic-1',player_name='Synthetic Athlete',rank=1,points=100)
            saved=RS['stage'](ranks,dict(status='success',data={d:[row] for d in RS['DISCIPLINES']}),now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved)
        r=cycle(cal,ledger,match,target,now=now,ranking_db=ranks,ranking_top=1)
        assert r['rankingRefresh']['estimatedRefreshCredits']==2 and not ranks.exists()
        r=cycle(cal,ledger,match,target,now=now,live=True,key='synthetic-key',ranking_db=ranks,ranking_top=1,ranking=ranking)
        assert r['status']=='cycle_completed' and r['rankingCycleStatus']=='ranking_refresh_observed'
        assert r['requestsAttempted']==1 and r['reservedCredits']==2
        assert r['rankingRefresh']['rankingAfter']['pointsCoveragePct']==100
        assert calls==['calendar','matches','ranking']
        r=cycle(cal,ledger,match,target,now=now,live=True,key='synthetic-key',ranking_db=ranks,ranking=ranking)
        assert r['rankingCycleStatus']=='fresh_observation' and r['requestsAttempted']==0
        try:cycle(cal,ledger,match,target,now=now,retention_db=ranks,ranking_db=ranks)
        except ValueError:pass
        else:raise AssertionError('retention/ranking path collision accepted')
        try:cycle(cal,ledger,match,target,now=now,metadata_db=match)
        except ValueError:pass
        else:raise AssertionError('archive collision accepted')
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        M['initialize'](match)
        r=cycle(cal,ledger,match,target,now=now,live=True,key='synthetic-key',
                calendar=lambda *a:dict(status='rate_or_quota_limited',requestsAttempted=1),detail=detail)
        assert r['status']=='calendar_refresh_stopped' and r['requestsAttempted']==1 and r['matchBatch'] is None
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match,ranks=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite','ranks.sqlite')]
        W['B']['initialize'](ledger)
        M['initialize'](match)
        C['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=[row],total_tournaments=1)),2026,now,now)
        calls=[]
        r=cycle(cal,ledger,match,target,now=now,limit=1,ranking_db=ranks,protect_weekly_ranking=True)
        assert r['rankingProtectedRequestSlots']==1 and r['rankingProtectedCredits']==2
        assert r['matchBatch'] is None and not ranks.exists()
        r=cycle(cal,ledger,match,target,now=now,limit=1,live=True,key='synthetic-key',
                ranking_db=ranks,ranking=ranking,detail=detail,protect_weekly_ranking=True)
        assert r['status']=='cycle_completed' and r['matchBatch']['status']=='deferred_for_weekly_ranking'
        assert r['requestsAttempted']==1 and r['reservedCredits']==2 and calls==['ranking']
        r=cycle(cal,ledger,match,target,now=now,limit=1,ranking_db=ranks,protect_weekly_ranking=True)
        assert r['rankingProtectedRequestSlots']==0 and r['matchBatch']['plannedRequests']==1
    print('PASS: dry run, calendar-to-match cycle, total cap, ranking holdback, failure stop')

def main():
    p=argparse.ArgumentParser()
    for field in ('calendar-db','ledger-db','match-db','report'):p.add_argument('--'+field,required=True)
    p.add_argument('--metadata-db',help='Distinct private metadata archive')
    p.add_argument('--project-games',help='Distinct private game projection archive')
    p.add_argument('--retention-db',help='Optional distinct authorized private retention sidecar after live match batch')
    p.add_argument('--ranking-db',help='Optional weekly private ranking archive after match recovery')
    p.add_argument('--ranking-top',type=int,default=100)
    p.add_argument('--protect-weekly-ranking',action='store_true',help='Hold back one request slot and two local credits when weekly ranking is due')
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--limit',type=int,default=3)
    p.add_argument('--repair-core-fields',action='store_true')
    p.add_argument('--live',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=list(map(W['private_path'],(a.calendar_db,a.ledger_db,a.match_db,a.report)))
        metadata=W['private_path'](a.metadata_db) if a.metadata_db else None
        games=W['private_path'](a.project_games) if a.project_games else None
        ranks=W['private_path'](a.ranking_db) if a.ranking_db else None
        retention=W['private_path'](a.retention_db) if a.retention_db else None
        paths.extend(x for x in (metadata,games,ranks,retention) if x is not None)
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x==y or (x.exists() and y.exists() and x.samefile(y)):
                    raise ValueError('distinct_private_paths_required')
        cal,ledger,match,out=paths[:4]
        if not out.parent.is_dir():raise ValueError('report_parent_required')
        r=cycle(cal,ledger,match,a.date or dt.datetime.now(BKK).date(),limit=a.limit,live=a.live,
                key=os.environ.get('PARSE_API_KEY',''),checkpoint=lambda value:W['save_report'](out,value),
                repair_core_fields=a.repair_core_fields,metadata_db=metadata,game_db=games,
                ranking_db=ranks,ranking_top=a.ranking_top,protect_weekly_ranking=a.protect_weekly_ranking,retention_db=retention)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('cycle_completed','dry_run_ready','cycle_limit_reached') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private cycle unavailable; inspect durable ledger and report before retry')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
