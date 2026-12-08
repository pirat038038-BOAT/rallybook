"""Quota-guarded private detail diagnostic; no raw data or publication."""
import argparse
import datetime as dt
import io
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parent
B=runpy.run_path(str(ROOT/'badminton-parse-budget.py'))
D=runpy.run_path(str(ROOT/'badminton-parse-detail-probe.py'))
W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
UTC=dt.timezone.utc

def guarded_detail(db,key,operation,code,date='',*,now=None,opener=None):
    simulated_clock=now is not None
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    report=dict(operation=operation,checkedAt=now.astimezone(UTC).isoformat(),
                requestsAttempted=0,publicationEnabled=False,officialDataImported=False)
    try:
        D['build_query'](operation,code,date)
        scope=f'detail:{operation}:{uuid.UUID(code)}'
        if operation=='matches':
            scope+=':'+date
    except (ValueError,TypeError,AttributeError):
        return dict(report,status='invalid_input')
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    endpoint=D['ENDPOINTS'][operation]
    try:
        budget=B['reserve'](db,endpoint,now,due_scope=scope,guarded=True)
    except (OSError,ValueError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')
    report['budget']=budget
    if not budget['allowed']:
        return dict(report,status=budget['reason'])
    try:
        result=D['probe'](key,operation,code,date,opener)
    except (OSError,ValueError,TypeError):
        result=dict(status='request_failed',requestsAttempted=1)
    report.update(diagnostic=result,status=result['status'],requestsAttempted=result['requestsAttempted'])
    try:
        B['record_outcome'](db,budget['reservationId'],result['status'],
                            now if simulated_clock else dt.datetime.now(UTC))
        report['outcomeRecorded']=True
    except (OSError,ValueError,sqlite3.Error):
        report.update(status='outcome_storage_failed',outcomeRecorded=False)
    return report

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    code='00000000-0000-4000-8000-000000000001'
    second='00000000-0000-4000-8000-000000000002'
    date='2026-12-08'
    class Response(io.BytesIO):
        status=200
    calls=[]
    def mock(req,timeout):
        calls.append(req.full_url)
        return Response(json.dumps(dict(status='success',data=[dict(match_id=12,player_1_name='Synthetic A',player_2_name='Synthetic B')])).encode())
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        assert guarded_detail(db,'key','matches','bad',date,now=now,opener=mock)['status']=='invalid_input'
        assert guarded_detail(db,'','matches',code,date,now=now,opener=mock)['status']=='missing_credential'
        first=guarded_detail(db,'key','matches',code,date,now=now,opener=mock)
        assert first['status']=='candidate_shape_observed' and first['outcomeRecorded']
        assert first['budget']['estimatedReservedCredits']==1
        assert 'Synthetic A' not in json.dumps(first)
        again=guarded_detail(db,'key','matches',code.upper(),date,now=now,opener=mock)
        assert again['status']=='not_due' and again['requestsAttempted']==0 and len(calls)==1
        other=guarded_detail(db,'key','matches',second,date,now=now,opener=mock)
        assert other['budget']['estimatedReservedCredits']==2
        health=runpy.run_path(str(ROOT/'badminton-parse-health.py'))['health'](db,now)
        assert health['status']=='ledger_ready' and len(health['dueSlots'])==2
        assert health['diagnosticOutcomes']['get_tournament_matches']['lastOutcome']=='candidate_shape_observed'
        tomorrow=guarded_detail(db,'key','matches',code,date,now=now+dt.timedelta(days=1),opener=mock)
        assert tomorrow['requestsAttempted']==1 and tomorrow['budget']['estimatedReservedCredits']==3
        import urllib.error
        def limited(req,timeout):
            raise urllib.error.HTTPError(req.full_url,429,'private',{},None)
        blocked=guarded_detail(db,'key','draws',code,now=now+dt.timedelta(days=1),opener=limited)
        assert blocked['status']=='rate_or_quota_limited' and blocked['outcomeRecorded']
        paused=guarded_detail(db,'key','bracket',second,now=now+dt.timedelta(days=1),opener=mock)
        assert paused['status']=='provider_cooldown' and paused['requestsAttempted']==0
    print('PASS: shared detail quota, scoped 24h due guard, cooldown and aggregate-only reporting')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--report',required=True)
    p.add_argument('--operation',choices=tuple(D['ENDPOINTS']),required=True)
    p.add_argument('--tournament-code',required=True)
    p.add_argument('--date',default='')
    p.add_argument('--live',action='store_true',required=True)
    a=p.parse_args()
    try:
        db,target=W['private_path'](a.db),W['private_path'](a.report)
        if db==target or not target.parent.is_dir() or (db.exists() and target.exists() and db.samefile(target)):
            raise ValueError('distinct_private_paths_required')
        report=guarded_detail(db,os.environ.get('PARSE_API_KEY',''),a.operation,a.tournament_code,a.date)
        W['save_report'](target,report)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('candidate_shape_observed','not_due') else 1
    except (OSError,ValueError,sqlite3.Error):
        print('Private detail worker configuration or storage error')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
