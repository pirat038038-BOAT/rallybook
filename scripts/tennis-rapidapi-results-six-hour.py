"""Matchstat Basic results-only schedule. Counts only; no public or raw data."""
import datetime as dt
import os
import pathlib
import runpy
import time
import urllib.error
from unittest.mock import patch

ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/tennis-rapidapi-free-collect.py'))
UTC=dt.timezone.utc
DAILY_RESULTS_CAP=8
EXPECTED_PROVIDER_LIMIT=50
# Two calls/slot, 8 * existing 4 MB response ceiling = 32 MB/day of accepted payload.
# The subscription must remain dedicated; this is not a billing meter.
RATE_REMAINING_FLOOR=4

def slot(t):
    return t.astimezone(UTC).replace(hour=(t.astimezone(UTC).hour//6)*6,minute=0,second=0,microsecond=0)

def result_tasks(t):
    today=t.astimezone(UTC).date()
    day0=today-dt.timedelta(days=1)
    return [(tour,f'/tennis/v2/{tour}/results/{day0}/{today}',
             {'pageNo':1,'pageSize':500,'filter':'PlayerGroup:both'}) for tour in ('atp','wta')]

def reserve(t):
    def tx(ledger,at):
        kept,q=C['quota_state'](ledger,at)
        tag='results_every_six_hours'
        other=[r for r in kept if r.get('mode')==tag]
        old=ledger.get('lastResultsSixHourSlot')
        if old and C['stamp'](old)>=slot(at):
            return False,(0,'slot_already_attempted',q)
        if slot(t)!=slot(at):
            return False,(0,'slot_changed_before_reservation',q)
        if q['blockedUntil']:
            return False,(0,'provider_backoff',q)
        if sum(r['count'] for r in other)+2>DAILY_RESULTS_CAP:
            return False,(0,'results_rolling_24h_limit',q)
        if min(q['remainingHour'],q['remaining24h'])<2:
            return False,(0,'shared_reservation_limit',q)
        assert C['reserve_slots'](ledger,at,2)==2
        ledger['reservations'][-1]['mode']=tag
        ledger['lastResultsSixHourSlot']=slot(at).isoformat()
        return True,(2,'reserved',C['quota_state'](ledger,at)[1])
    return C['remote_ledger_transaction'](ROOT,tx,'Reserve six-hour Matchstat results quota',
                                         deadline=t+dt.timedelta(minutes=2))

def quota_safe(q):
    # This did not expose Rapid's platform-wide monthly free-plan header in the
    # live probe. The account-specific Basic hard limit was confirmed separately.
    remaining=q.get('x-ratelimit-requests-remaining')
    month=q.get('x-rate-limit-rapid-free-plans-hard-limit-remaining')
    return (q.get('x-ratelimit-requests-limit')==EXPECTED_PROVIDER_LIMIT and
            type(remaining) is int and RATE_REMAINING_FLOOR<=remaining<EXPECTED_PROVIDER_LIMIT and
            (month is None or month>=RATE_REMAINING_FLOOR))

def batch(tasks, key, get=None, sleep=time.sleep):
    get=get or C['get']
    out=[];warning=None
    for tour,path,params in tasks:
        if out:sleep(1)
        e={'family':'results','dataset':tour,'status':'failed'}
        out.append(e)
        try:
            d,q=get(path,params,key)
            e['quota']=q
            if not quota_safe(q):
                warning='unexpected_or_low_provider_quota'
            if not isinstance(d,dict) or d.get('error') or d.get('success') is False:
                raise ValueError('unexpected Results schema')
            if d.get('pageNo',d.get('page')) not in (None,1):
                raise ValueError('unexpected Results page')
            e.update(C['results_summary'](d,path))
            if e['hasNextPage'] is not False:
                e['coverage']='partial_or_unknown_first_page_only'
            else:
                e['coverage']='provider_page_complete_not_canonical'
            e['status']='observed'
        except urllib.error.HTTPError as err:
            e['httpStatus']=err.code
            if err.code in (401,402,403,429):warning='provider_access_or_billing_warning'
            break
        except Exception as err:
            e['errorType']=type(err).__name__
            if isinstance(err,C['ResponseProblem']):warning='unsafe_provider_response'
            break
        if warning:break
    return out,warning

def main():
    t=C['now']()
    report={'mode':'results_every_six_hours','attemptedAt':t.isoformat(),
            'reserved':0,'requests':0,'endpoints':[],'publicationReady':False,'status':'disabled',
            'limits':{'scheduledResultsRolling24h':DAILY_RESULTS_CAP,'sharedRolling24h':C['CAP']}}
    if (os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main' or
        os.environ.get('GITHUB_EVENT_NAME')!='schedule' or os.environ.get('GITHUB_RUN_ATTEMPT')!='1'):
        report['reason']='first_scheduled_attempt_on_main_only'
        C['finish'](report);return
    env,accounts=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))['apply'](os.environ,t)
    key=env.get('TENNIS_API_FREE_KEY')
    account=next(a for a in accounts if a['id']=='tennis_rapidapi')
    if not account['automaticRequestsAllowed']:
        report['reason']=account['state']
    elif not key:
        report['reason']='missing_key'
    elif os.environ.get('TENNIS_API_FREE_HARD_LIMIT_CONFIRMED')!='true':
        report['reason']='free_hard_limit_not_confirmed'
    if report.get('reason'):
        C['finish'](report);return
    try:
        n,reason,q=reserve(t)
    except Exception as err:
        report.update(status='failed',reason='reservation_failed_no_requests',errorType=type(err).__name__)
        C['finish'](report);raise SystemExit(1)
    report['reserved']=n
    report['localQuotaAfter']=q
    if not n:
        report.update(status='no_safe_quota_slot',reason=reason)
        C['finish'](report);return
    out,warning=batch(result_tasks(t),key)
    report.update(endpoints=out,requests=len(out),unusedReserved=n-len(out))
    success=sum(e['status']=='observed' for e in out)
    report['status']='observed' if success==n else 'partial' if success else 'failed'
    if warning:
        report['stopReason']=warning
        try:
            C['pause_remote'](ROOT,C['now']()+dt.timedelta(hours=24))
        except Exception:
            report['backoffPersistence']='failed'
    C['finish'](report)
    if report['status']=='failed' or report.get('backoffPersistence'):raise SystemExit(1)

def test():
    t=dt.datetime(2026,12,18,12,37,tzinfo=UTC)
    assert [x[0] for x in result_tasks(t)]==['atp','wta']
    assert all(x[1].endswith('/2026-12-17/2026-12-18') and x[2]['pageSize']==500 for x in result_tasks(t))
    assert slot(t).hour==12 and slot(t+dt.timedelta(hours=5))==slot(t)
    q={'x-ratelimit-requests-limit':50,'x-ratelimit-requests-remaining':49}
    assert quota_safe(q) and not quota_safe({}) and not quota_safe({**q,'x-ratelimit-requests-limit':100})
    assert not quota_safe({**q,'x-ratelimit-requests-remaining':2})
    ledger={'version':1,'reservations':[]}
    clock=[t]
    def mocked(_root,change,*args,**kwargs):return change(ledger,clock[0])[1]
    with patch.dict(C,{'remote_ledger_transaction':mocked}):
        assert reserve(t)[0]==2
        assert reserve(t)[:2]==(0,'slot_already_attempted')
        for hour in (6,12,18):
            clock[0]=t+dt.timedelta(hours=hour)
            assert reserve(clock[0])[0]==2
        clock[0]=t+dt.timedelta(hours=24,minutes=-1)
        assert reserve(clock[0])[:2]==(0,'results_rolling_24h_limit')
        clock[0]=t+dt.timedelta(hours=24)
        assert reserve(clock[0])[0]==2
    def mockget(_path,_params,_key):
        return {'data':[],'hasNextPage':True,'pageNo':1},q
    out,w=batch(result_tasks(t),'fake',mockget,sleep=lambda _:None)
    assert len(out)==2 and not w and all(e['coverage']=='partial_or_unknown_first_page_only' for e in out)
    out,w=batch(result_tasks(t),'fake',lambda *_:({'data':[],'hasNextPage':False},{}))
    assert len(out)==1 and w=='unexpected_or_low_provider_quota'
    def denied(path,params,key):raise urllib.error.HTTPError(path,429,'',{},None)
    out,w=batch(result_tasks(t),'fake',denied)
    assert len(out)==1 and out[0]['httpStatus']==429 and w=='provider_access_or_billing_warning'
    print('PASS six-hour Matchstat: two datasets, page-one cap, duplicate slot, eight/day, low quota and HTTP backoff')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:test()
    elif not sys.argv[1:]:main()
    else:raise SystemExit('unexpected arguments')
