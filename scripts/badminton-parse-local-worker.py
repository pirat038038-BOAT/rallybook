"""Guarded local diagnostic worker; no publication or automatic installation."""
import argparse
import datetime as dt
import json
import os
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
B=runpy.run_path(str(ROOT/'badminton-parse-budget.py'))
C=runpy.run_path(str(ROOT/'badminton-parse-calendar-probe.py'))
R=runpy.run_path(str(ROOT/'badminton-parse-rankings-probe.py'))
UTC=dt.timezone.utc

def guarded_probe(db, operation, key, year=None, now=None, calendar=None, ranking=None, due_only=False):
    simulated_clock=now is not None
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    report={'checkedAt':now.astimezone(UTC).isoformat(),'operation':operation,
            'requestsAttempted':0,'publicationEnabled':False,
            'officialDataImported':False}
    if operation not in ('calendar','ranking'):
        return dict(report,status='invalid_operation')
    if not isinstance(key,str) or not key.strip():
        return dict(report,status='missing_credential')
    if operation=='calendar' and (type(year) is not int or not now.year-5<=year<=now.year+1):
        return dict(report,status='invalid_year')
    endpoint='list_tournaments' if operation=='calendar' else 'get_rankings'
    try:
        scope=('ranking' if operation=='ranking' else f'calendar:{year}') if due_only else None
        budget=B['reserve'](db,endpoint,now,due_scope=scope,guarded=True)
    except (OSError,ValueError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')
    report['budget']=budget
    if not budget['allowed']:
        reason=budget.get('reason')
        return dict(report,status=reason if reason in ('not_due','provider_cooldown','unresolved_attempt') else 'budget_blocked')
    # Reserve before I/O and never refund: even a failed transport might bill.
    try:
        result=(calendar or C['probe'])(key,year) if operation=='calendar' else (ranking or R['probe'])(key)
    except (OSError,ValueError,TypeError):
        result={'status':'request_failed','requestsAttempted':1}
    report['diagnostic']=result
    report['requestsAttempted']=result['requestsAttempted']
    report['status']=result['status']
    try:
        B['record_outcome'](db,budget['reservationId'],result['status'],now if simulated_clock else dt.datetime.now(UTC))
        report['outcomeRecorded']=True
    except (OSError,ValueError,sqlite3.Error):
        report['outcomeRecorded']=False
        report['status']='outcome_storage_failed'
    return report

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    # Prevent publishing the SQLite ledger or reports through this checkout.
    if path==ROOT.parent or ROOT.parent in path.parents:
        raise ValueError('private_path_outside_checkout_required')
    return path

def save_report(path,report):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
        temporary=pathlib.Path(f.name)
        try:
            json.dump(report,f,ensure_ascii=True,sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--initialize',action='store_true')
    p.add_argument('--operation',choices=('calendar','ranking'))
    p.add_argument('--year',type=int)
    p.add_argument('--report')
    p.add_argument('--live',action='store_true')
    p.add_argument('--due-only',action='store_true',help='Reserve at most once per configured interval')
    a=p.parse_args()
    try:
        db=private_path(a.db)
        if a.initialize:
            if a.live or a.operation or a.report or a.due_only:
                p.error('initialization must be separate')
            B['initialize'](db)
            print('Persistent ledger ready')
            return 0
        if not a.live or not a.operation or not a.report:
            p.error('explicit --live, --operation and --report required')
        target=private_path(a.report)
        if target==db or not target.parent.is_dir():
            p.error('distinct report path in existing private directory required')
        if target.exists() and db.exists() and os.path.samefile(target,db):
            p.error('report must not refer to ledger')
        report=guarded_probe(db,a.operation,os.environ.get('PARSE_API_KEY',''),a.year,due_only=a.due_only)
        save_report(target,report)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('preview_ok','candidate_shape_observed','not_due') else 1
    except (OSError,ValueError,sqlite3.Error):
        print('Private worker configuration or storage error')
        return 1

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        calls=[]
        def mock(key):
            calls.append(1)
            return {'status':'connection_or_json_failed','requestsAttempted':1}
        assert guarded_probe(db,'ranking','secret',now=now,ranking=mock)['status']=='ledger_unavailable'
        B['initialize'](db)
        assert guarded_probe(db,'ranking','',now=now,ranking=mock)['status']=='missing_credential'
        assert guarded_probe(db,'calendar','secret',year=None,now=now)['status']=='invalid_year'
        for _ in range(4):
            r=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
            assert r['status']=='connection_or_json_failed'
        assert r['budget']['estimatedReservedCredits']==8
        r=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
        assert r['status']=='budget_blocked' and r['requestsAttempted']==0 and len(calls)==4
        assert 'secret' not in json.dumps(r)
        path=pathlib.Path(td)/'report.json'
        save_report(path,r)
        assert json.loads(path.read_text())==r
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        calls=[]
        def failed(key):
            calls.append(1)
            return {'status':'rate_or_quota_limited','requestsAttempted':1}
        first=guarded_probe(db,'ranking','secret',now=now,ranking=failed,due_only=True)
        assert first['status']=='rate_or_quota_limited'
        later=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(hours=1),ranking=failed,due_only=True)
        assert later['status']=='provider_cooldown' and later['requestsAttempted']==0 and len(calls)==1
        assert later['budget']['estimatedReservedCredits']==2
        next_week=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(days=7),ranking=failed,due_only=True)
        assert next_week['requestsAttempted']==1 and len(calls)==2
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        def denied(key):
            return {'status':'authentication_failed','requestsAttempted':1}
        result=guarded_probe(db,'ranking','secret',now=now,ranking=denied)
        assert result['outcomeRecorded']
        def forbidden(*args):
            raise AssertionError('network must not be called')
        blocked=guarded_probe(db,'calendar','secret',year=2026,now=now+dt.timedelta(hours=1),calendar=forbidden)
        assert blocked['status']=='provider_cooldown' and blocked['requestsAttempted']==0
        assert blocked['budget']['estimatedReservedCredits']==2
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'ledger.sqlite'
        B['initialize'](db)
        pending=B['reserve'](db,'get_rankings',now,guarded=True)
        def forbidden(*args):
            raise AssertionError('unresolved request must block network')
        blocked=guarded_probe(db,'calendar','secret',year=2026,now=now+dt.timedelta(minutes=1),calendar=forbidden)
        assert blocked['status']=='unresolved_attempt' and blocked['requestsAttempted']==0
        assert blocked['budget']['estimatedReservedCredits']==2
        B['record_outcome'](db,pending['reservationId'],'request_failed',now+dt.timedelta(minutes=1))
        r=guarded_probe(db,'ranking','secret',now=now+dt.timedelta(minutes=2),ranking=lambda key:{'status':'candidate_shape_observed','requestsAttempted':1})
        assert r['outcomeRecorded'] and r['budget']['estimatedReservedCredits']==4
    print('PASS: reserve before request, fail closed, no refunds, atomic private report')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
