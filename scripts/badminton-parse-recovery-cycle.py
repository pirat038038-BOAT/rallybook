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
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def cycle(calendar_db,ledger_db,match_db,target,*,limit=3,live=False,key='',now=None,
          calendar=None,detail=None,checkpoint=None,repair_core_fields=False):
    if type(limit) is not int or not 1<=limit<=4:
        raise ValueError('invalid_cycle_limit')
    cal,ledger,match=map(W['private_path'],(calendar_db,ledger_db,match_db))
    clock=lambda: now or dt.datetime.now(UTC)
    ready=R['readiness'](cal,ledger,match,target,clock())
    report=dict(targetDate=target.isoformat(),mode='live_opt_in' if live else 'dry_run',
                maxRequests=limit,requestsAttempted=0,reservedCredits=0,
                publicationEnabled=False,officialDataImported=False,readinessBefore=ready,
                readinessAfter=None,calendarOutcome=None,matchBatch=None)
    def emit(status):
        report['status']=status
        if checkpoint is not None:checkpoint(report)
        return report
    if ready['matchArchiveStatus'] not in ('private_archive_observed','no_archived_observations'):
        return emit('match_archive_not_ready')
    if ready['calendarStatus']=='archive_invalid':
        return emit('calendar_archive_invalid')
    if not live:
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
    def match_checkpoint(value):
        report['matchBatch']=value
        emit('match_batch_in_progress')
    batch=B['batch'](cal,ledger,match,target,limit=remaining,live=True,key=key,now=now,
                     detail=detail,checkpoint=match_checkpoint,repair_core_fields=repair_core_fields)
    report['matchBatch']=batch
    report['requestsAttempted']+=batch['requestsAttempted']
    report['reservedCredits']+=batch['reservedCredits']
    report['readinessAfter']=R['readiness'](cal,ledger,match,target,clock())
    return emit('cycle_completed' if batch['status']=='batch_completed' else 'match_batch_stopped')

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    C=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    M=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        M['initialize'](match)
        calls=[]
        row=dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',
                 tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
        def calendar(key,year):
            calls.append('calendar')
            saved=C['ingest'](cal,dict(status='success',data=dict(year=year,tournaments=[row],total_tournaments=1)),year,now,now)
            return dict(status='preview_ok',requestsAttempted=1,privateStaging=saved)
        def detail(key,operation,code,date):
            calls.append('matches')
            saved=M['stage'](match,dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B')]}),code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved)
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail)
        assert r['status']=='dry_run_ready' and not calls and not cal.exists()
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key',limit=1)
        assert r['status']=='cycle_limit_reached' and r['requestsAttempted']==1 and calls==['calendar']
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key',limit=2)
        assert r['status']=='cycle_completed' and r['requestsAttempted']==1 and calls==['calendar','matches']
        assert r['matchBatch']['coverageAfter']==100.0 and 'Synthetic A' not in json.dumps(r)
        assert 'synthetic-key' not in json.dumps(r)
        r=cycle(cal,ledger,match,target,now=now,calendar=calendar,detail=detail,live=True,key='synthetic-key')
        assert r['requestsAttempted']==0 and len(calls)==2
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/n for n in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        M['initialize'](match)
        r=cycle(cal,ledger,match,target,now=now,live=True,key='synthetic-key',
                calendar=lambda *a:dict(status='rate_or_quota_limited',requestsAttempted=1),detail=detail)
        assert r['status']=='calendar_refresh_stopped' and r['requestsAttempted']==1 and r['matchBatch'] is None
    print('PASS: dry run, calendar-to-match cycle, total cap, no duplicate calls, failure stop')

def main():
    p=argparse.ArgumentParser()
    for field in ('calendar-db','ledger-db','match-db','report'):p.add_argument('--'+field,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--limit',type=int,default=3)
    p.add_argument('--repair-core-fields',action='store_true')
    p.add_argument('--live',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=list(map(W['private_path'],(a.calendar_db,a.ledger_db,a.match_db,a.report)))
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x==y or (x.exists() and y.exists() and x.samefile(y)):
                    raise ValueError('distinct_private_paths_required')
        cal,ledger,match,out=paths
        if not out.parent.is_dir():raise ValueError('report_parent_required')
        r=cycle(cal,ledger,match,a.date or dt.datetime.now(BKK).date(),limit=a.limit,live=a.live,
                key=os.environ.get('PARSE_API_KEY',''),checkpoint=lambda value:W['save_report'](out,value),
                repair_core_fields=a.repair_core_fields)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('cycle_completed','dry_run_ready','cycle_limit_reached') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private cycle unavailable; inspect durable ledger and report before retry')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
