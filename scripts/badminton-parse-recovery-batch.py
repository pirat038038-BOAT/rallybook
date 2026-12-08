"""Explicit opt-in private daily recovery batch; no scheduler or publication."""
import argparse
import datetime as dt
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badminton-parse-daily-plan.py'))
W=P['W']
C=runpy.run_path(str(ROOT/'badminton-parse-daily-coverage.py'))
UTC=dt.timezone.utc
BKK=dt.timezone(dt.timedelta(hours=7))

def batch(calendar_db,ledger_db,match_db,target,*,limit=2,live=False,key='',now=None,
          detail=None,checkpoint=None,metadata_db=None):
    if type(limit) is not int or not 1<=limit<=4:
        raise ValueError('invalid_batch_limit')
    clock=now or dt.datetime.now(UTC)
    plan,tasks=P['plan'](calendar_db,ledger_db,target,clock,limit,
                         match_db=match_db,missing_only=True)
    report=dict(targetDate=target.isoformat(),mode='live_opt_in' if live else 'dry_run',
                plannedRequests=len(tasks),requestsAttempted=0,reservedCredits=0,
                stagedScopes=0,insertedCandidateRows=0,skippedNotDue=0,
                outcomes=[],publicationEnabled=False,officialDataImported=False,
                worldwideMatchCoveragePct=None,coverageBefore=None,coverageAfter=None,
                status=plan['status'])
    if metadata_db is not None:
        report['metadata']={'enabled':True,'stagedScopes':0,'insertedRows':0,'failedScopes':0,
                            'fieldPresentCounts':{k:0 for k in ('start_time','duration','status','court')}}
    def emit():
        if checkpoint is not None:
            checkpoint(report)
    if plan['status']!='plan_ready':
        emit()
        return report
    report['coverageBefore']=C['coverage'](calendar_db,match_db,target,clock)['calendarScopeCoveragePct']
    if not live:
        report['status']='dry_run_ready'
        emit()
        return report
    if not isinstance(key,str) or not key.strip():
        report['status']='missing_credential'
        emit()
        return report
    runner=detail or W['match_staging_probe'](match_db,metadata_destination=metadata_db)
    report['status']='batch_in_progress'
    emit()
    for task in tasks:
        # A durable pre-call checkpoint and the ledger's guarded reservation
        # make interruptions visible; never bypass the due slot on retry.
        report['status']='attempt_pending'
        emit()
        result=W['guarded_probe'](ledger_db,'matches',key,now=now,
            due_only=True,tournament_code=task['tournamentCode'],
            match_date=task['matchDate'],detail=runner)
        status=result['status']
        saved=result.get('diagnostic',{}).get('privateStaging',{})
        storage=saved.get('status','not_staged')
        attempts=result['requestsAttempted']
        credits=result.get('budget',{}).get('reservedCredits',0)
        report['requestsAttempted']+=attempts
        report['reservedCredits']+=credits
        outcome=dict(status=status,storageStatus=storage,requestsAttempted=attempts,reservedCredits=credits)
        report['outcomes'].append(outcome)
        if metadata_db is not None and attempts:
            meta=result.get('diagnostic',{}).get('privateMetadata',{})
            meta_status=meta.get('status','not_staged')
            outcome['metadataStatus']=meta_status if meta_status in ('staged_private_metadata','already_staged','no_usable_candidates','conflicting_snapshot','metadata_staging_failed','not_staged') else 'unknown'
            if meta_status in ('staged_private_metadata','already_staged'):
                report['metadata']['stagedScopes']+=1
                report['metadata']['insertedRows']+=meta.get('inserted',0)
                for field in report['metadata']['fieldPresentCounts']:
                    report['metadata']['fieldPresentCounts'][field]+=meta.get('fieldPresentCounts',{}).get(field,0)
            else:
                report['metadata']['failedScopes']+=1
        if status=='not_due':
            report['skippedNotDue']+=1
        elif status=='candidate_shape_observed' and result.get('outcomeRecorded') and storage in ('staged_private_candidates','already_staged'):
            report['stagedScopes']+=1
            report['insertedCandidateRows']+=saved.get('inserted',0)
            if metadata_db is not None and outcome.get('metadataStatus') not in ('staged_private_metadata','already_staged'):
                report['status']='metadata_batch_stopped'
                emit()
                break
        else:
            report['status']='batch_stopped'
            emit()
            break
        report['status']='batch_in_progress'
        emit()
    else:
        report['status']='batch_completed'
    try:
        report['coverageAfter']=C['coverage'](calendar_db,match_db,target,now or dt.datetime.now(UTC))['calendarScopeCoveragePct']
    except (OSError,ValueError,TypeError,sqlite3.Error):
        report['coverageAfterStatus']='unavailable'
        if report['status']=='batch_completed':
            report['status']='coverage_check_failed'
    emit()
    return report

def self_test():
    calstage=runpy.run_path(str(ROOT/'badminton-parse-calendar-staging.py'))
    matchstage=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match=[pathlib.Path(td)/name for name in ('calendar.sqlite','ledger.sqlite','matches.sqlite')]
        W['B']['initialize'](ledger)
        rows=[dict(tournament_id=i,tournament_code=f'00000000-0000-4000-8000-{i:012d}',
                   tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
              for i in range(1,4)]
        calstage['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=3)),2026,now,now)
        payload=dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B')]})
        matchstage['stage'](match,payload,rows[0]['tournament_code'],target.isoformat(),now,now)
        before=(cal.read_bytes(),ledger.read_bytes(),match.read_bytes())
        calls=[]
        def fake(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved)
        r=batch(cal,ledger,match,target,now=now,detail=fake)
        assert r['status']=='dry_run_ready' and r['plannedRequests']==2 and not calls
        assert before==(cal.read_bytes(),ledger.read_bytes(),match.read_bytes())
        checkpoints=[]
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,limit=1,
                detail=fake,checkpoint=lambda value:checkpoints.append(value['status']))
        assert r['status']=='batch_completed' and r['stagedScopes']==1 and r['reservedCredits']==1
        assert r['coverageBefore']==33.33 and r['coverageAfter']==66.67
        assert len(calls)==1 and 'attempt_pending' in checkpoints
        assert 'synthetic-key' not in json.dumps(r) and calls[0] not in json.dumps(r)
        def blocked(*args):
            calls.append('blocked')
            return dict(status='rate_or_quota_limited',requestsAttempted=1)
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,detail=blocked)
        assert r['status']=='batch_stopped' and r['requestsAttempted']==1
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,detail=fake)
        assert r['status']=='provider_or_request_guard_active' and r['requestsAttempted']==0
        assert len(calls)==2
    with tempfile.TemporaryDirectory() as td:
        cal,ledger,match,meta=[pathlib.Path(td)/name for name in ('calendar.sqlite','ledger.sqlite','matches.sqlite','metadata.sqlite')]
        W['B']['initialize'](ledger)
        rows=[dict(tournament_id=i,tournament_code=f'00000000-0000-4000-8000-{i:012d}',
                   tournament_name='Synthetic Open',date_start='2026-12-07',date_end='2026-12-09')
              for i in range(1,4)]
        calstage['ingest'](cal,dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=3)),2026,now,now)
        metastage=runpy.run_path(str(ROOT/'badminton-parse-match-metadata.py'))
        payload=dict(status='success',data={'MS':[dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',start_time='09:30',duration=45,status='Finished',court='Court 1')]})
        calls=[]
        def fake_meta(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            metadata=metastage['stage'](meta,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved,privateMetadata=metadata)
        # Planner requires an initialized core match archive; seed one of
        # three scopes to match the existing recovery-batch contract.
        matchstage['stage'](match,payload,rows[0]['tournament_code'],target.isoformat(),now,now)
        dry=batch(cal,ledger,match,target,now=now,detail=fake_meta,metadata_db=meta)
        assert dry['status']=='dry_run_ready' and not calls and not meta.exists()
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,limit=1,detail=fake_meta,metadata_db=meta)
        assert r['status']=='batch_completed' and r['reservedCredits']==1 and r['requestsAttempted']==1
        assert r['metadata']['stagedScopes']==1 and r['metadata']['insertedRows']==1
        assert all(v==1 for v in r['metadata']['fieldPresentCounts'].values()) and len(calls)==1
        assert 'Synthetic A' not in json.dumps(r) and '09:30' not in json.dumps(r)
        def fail_meta(key,operation,code,date):
            calls.append(code)
            saved=matchstage['stage'](match,payload,code,date,now,now)
            return dict(status='candidate_shape_observed',requestsAttempted=1,privateStaging=saved,privateMetadata={'status':'metadata_staging_failed','inserted':0})
        r=batch(cal,ledger,match,target,live=True,key='synthetic-key',now=now,limit=2,detail=fail_meta,metadata_db=meta)
        assert r['status']=='metadata_batch_stopped' and r['requestsAttempted']==1 and len(calls)==2
        assert r['stagedScopes']==1 and r['metadata']['failedScopes']==1
        assert r['coverageAfter']==100.0
    print('PASS: dry run, bounded guarded batch, checkpoint, cooldown and scope recovery')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--calendar-db',required=True)
    p.add_argument('--ledger-db',required=True)
    p.add_argument('--match-db',required=True)
    p.add_argument('--report',required=True)
    p.add_argument('--metadata-db',help='Optional distinct private raw metadata archive')
    p.add_argument('--date',type=dt.date.fromisoformat)
    p.add_argument('--limit',type=int,default=2)
    p.add_argument('--live',action='store_true',help='Explicitly allow guarded requests')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=list(map(W['private_path'],(a.calendar_db,a.ledger_db,a.match_db,a.report)))
        if len(set(paths))!=4 or not paths[3].parent.is_dir():
            raise ValueError('distinct_private_paths_required')
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x.exists() and y.exists() and x.samefile(y):
                    raise ValueError('distinct_private_paths_required')
        cal,ledger,match,out=paths
        metadata=None
        if a.metadata_db:
            metadata=W['private_path'](a.metadata_db)
            if metadata in paths or not metadata.parent.is_dir() or (metadata.exists() and any(x.exists() and metadata.samefile(x) for x in paths)):
                raise ValueError('distinct_private_metadata_path_required')
        r=batch(cal,ledger,match,a.date or dt.datetime.now(BKK).date(),limit=a.limit,
                live=a.live,key=os.environ.get('PARSE_API_KEY',''),
                checkpoint=lambda value:W['save_report'](out,value),metadata_db=metadata)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('dry_run_ready','batch_completed') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private recovery batch unavailable; inspect durable ledger and report before retry')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
