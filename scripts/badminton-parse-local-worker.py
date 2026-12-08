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

def guarded_probe(db, operation, key, year=None, now=None, calendar=None, ranking=None):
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
        budget=B['reserve'](db,endpoint,now)
    except (OSError,ValueError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')
    report['budget']=budget
    if not budget['allowed']:
        return dict(report,status='provider_hold' if budget['reason']=='provider_hold' else 'budget_blocked')
    # Reserve before I/O and never refund: even a failed transport might bill.
    try:
        result=(calendar or C['probe'])(key,year) if operation=='calendar' else (ranking or R['probe'])(key)
    except (OSError,ValueError,TypeError):
        result=dict(status='request_failed',requestsAttempted=1)
    report['diagnostic']=result
    report['requestsAttempted']=result['requestsAttempted']
    report['status']=result['status']
    status=result['status']
    reason=None
    if status in ('authentication_failed','access_denied','rate_or_quota_limited'):
        reason=status
    elif status in ('request_failed','connection_or_json_failed') or (
            status=='http_error' and type(result.get('httpStatus')) is int and 500<=result['httpStatus']<=599):
        reason='transient_failure'
    if reason:
        try:
            report['providerHold']=B['record_failure'](db,reason,now)
        except (OSError,ValueError,sqlite3.Error):
            report['holdPersistenceFailed']=True
            report['status']='ledger_unavailable'
    return report

def recovery_plan(report):
    """Conservative advice for a future invocation, never performs a retry."""
    status=report['status']
    if status in ('preview_ok','candidate_shape_observed'):
        return dict(action='no_retry_needed', earliestRetryUTC=None)
    if status=='provider_hold':
        hold=report.get('budget',{}).get('providerHold') or {}
        return dict(action='review_provider_hold',earliestRetryUTC=hold.get('untilUTC'))
    if status=='budget_blocked':
        return dict(action='check_local_budget',earliestRetryUTC=None)
    if status in ('authentication_failed','access_denied','missing_credential'):
        return dict(action='verify_credentials_or_access',earliestRetryUTC=None)
    if status=='rate_or_quota_limited':
        return dict(action='verify_provider_quota_before_retry',earliestRetryUTC=None)
    if status in ('connection_or_json_failed','request_failed','http_error'):
        http=report.get('diagnostic',{}).get('httpStatus')
        if status=='http_error' and (type(http) is not int or not 500<=http<=599):
            return dict(action='review_http_error',earliestRetryUTC=None)
        checked=dt.datetime.fromisoformat(report['checkedAt'])
        return dict(action='review_then_retry',earliestRetryUTC=(checked+dt.timedelta(minutes=30)).isoformat())
    if status=='ledger_unavailable':
        return dict(action='restore_existing_ledger_access',earliestRetryUTC=None)
    return dict(action='review_configuration_or_response',earliestRetryUTC=None)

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
    p.add_argument('--status',action='store_true',help='Read local quota without an API request')
    p.add_argument('--clear-provider-hold',action='store_true',help='Clear only after verifying provider access or balance')
    p.add_argument('--operation',choices=('calendar','ranking'))
    p.add_argument('--year',type=int)
    p.add_argument('--report')
    p.add_argument('--live',action='store_true')
    a=p.parse_args()
    try:
        db=private_path(a.db)
        if a.clear_provider_hold:
            if a.status or a.initialize or a.live or a.operation or a.year is not None or a.report:
                p.error('clear-provider-hold must be a separate operator action')
            B['clear_provider_hold'](db)
            print('Provider hold cleared; reservations retained')
            return 0
        if a.status:
            if a.initialize or a.live or a.operation or a.year is not None or a.report:
                p.error('status must be separate from initialization and live operations')
            print(json.dumps(B['inspect_budget'](db),sort_keys=True))
            return 0
        if a.initialize:
            if a.live or a.operation or a.report:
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
        report=guarded_probe(db,a.operation,os.environ.get('PARSE_API_KEY',''),a.year)
        report['recoveryPlan']=recovery_plan(report)
        save_report(target,report)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('preview_ok','candidate_shape_observed') else 1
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
            return {'status':'rate_or_quota_limited','requestsAttempted':1}
        assert guarded_probe(db,'ranking','secret',now=now,ranking=mock)['status']=='ledger_unavailable'
        B['initialize'](db)
        assert B['inspect_budget'](db,now)['remainingBudget']==160
        assert guarded_probe(db,'ranking','',now=now,ranking=mock)['status']=='missing_credential'
        assert guarded_probe(db,'calendar','secret',year=None,now=now)['status']=='invalid_year'
        first=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
        assert first['status']=='rate_or_quota_limited' and first['providerHold']['untilUTC'] is None
        blocked=guarded_probe(db,'ranking','secret',now=now,ranking=mock)
        assert blocked['status']=='provider_hold' and blocked['requestsAttempted']==0 and len(calls)==1
        assert recovery_plan(blocked)['action']=='review_provider_hold'
        B['initialize'](db)
        assert B['inspect_budget'](db,now)['providerHold']['reason']=='rate_or_quota_limited'
        B['clear_provider_hold'](db)
        assert B['inspect_budget'](db,now)['estimatedReservedCredits']==2
        def ok(key):
            calls.append(1)
            return {'status':'candidate_shape_observed','requestsAttempted':1}
        for _ in range(3):
            r=guarded_probe(db,'ranking','secret',now=now,ranking=ok)
            assert r['status']=='candidate_shape_observed'
        assert r['budget']['estimatedReservedCredits']==8
        r=guarded_probe(db,'ranking','secret',now=now,ranking=ok)
        assert r['status']=='budget_blocked' and r['requestsAttempted']==0 and len(calls)==4
        assert recovery_plan(r)['action']=='check_local_budget'
        assert recovery_plan(dict(r,status='rate_or_quota_limited'))['earliestRetryUTC'] is None
        assert recovery_plan(dict(r,status='authentication_failed'))['action']=='verify_credentials_or_access'
        assert recovery_plan(dict(r,status='request_failed'))['earliestRetryUTC']==(now+dt.timedelta(minutes=30)).isoformat()
        assert recovery_plan(dict(r,status='http_error',diagnostic={'httpStatus':503}))['action']=='review_then_retry'
        assert recovery_plan(dict(r,status='http_error',diagnostic={'httpStatus':404}))['action']=='review_http_error'
        assert recovery_plan(dict(r,status='candidate_shape_observed'))['action']=='no_retry_needed'
        assert recovery_plan(dict(r,status='ledger_unavailable'))['action']=='restore_existing_ledger_access'
        assert 'secret' not in json.dumps(r)
        path=pathlib.Path(td)/'report.json'
        save_report(path,r)
        assert json.loads(path.read_text())==r
    print('PASS: reserve before request, fail closed, no refunds, atomic private report')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
