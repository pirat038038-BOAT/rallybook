"""Bounded opt-in historical SportsAPI review, sharing the production quota ledger.
Default mode is an offline plan. Live observations remain outside the repository.
"""
import argparse,datetime as dt,gzip,json,os,pathlib,runpy,tempfile,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
REPORT=ROOT/'dist/sports-detail/badminton/data-quality.json.gz'
def plan(report,now,attempts=None):
    if now.utcoffset() is None:raise ValueError('Aware current time required')
    r=report.get('historyRetentionReview',{})
    g=r.get('categoryRecoveryReview',{})
    if r.get('scope')!='same_source_id_history_projection' or r.get('canonicalInputsChanged') is not False or r.get('requestsAttempted')!=0 or g.get('scope')!='unresolved_category_and_date_recovery_review_only' or g.get('automaticCorrections')!=0 or g.get('requestsAttempted')!=0:raise ValueError('Unverified report scope')
    at=dt.datetime.fromisoformat(r['checkedAt'])
    if at.utcoffset() is None or not dt.timedelta(0)<=now-at<=dt.timedelta(hours=24):raise ValueError('Missing or stale report')
    dates=g['noOtherProviderTargetsByDate']
    total=g['noOtherProviderTargets']
    if not isinstance(dates,dict) or type(total) is not int or total<0 or any(type(n) is not int or n<=0 for n in dates.values()) or sum(dates.values())!=total:raise ValueError('Invalid recovery counts')
    today=now.astimezone(TZ).date()
    ordered=[]
    for day,n in dates.items():
        d=dt.date.fromisoformat(day)
        if d.isoformat()!=day or d>=today:raise ValueError('Invalid historical date')
        if (today-d).days<=30:ordered.append({'date':day,'targets':n})
    ordered.sort(key=lambda x:(-x['targets'],x['date']))
    attempts=attempts if attempts is not None else {}
    if not isinstance(attempts,dict):raise ValueError('Invalid attempt ledger')
    recent={}
    for day,value in attempts.items():
        if dt.date.fromisoformat(day).isoformat()!=day or not isinstance(value,str):raise ValueError('Invalid attempt record')
        t=dt.datetime.fromisoformat(value)
        if t.utcoffset() is None or t>now:raise ValueError('Invalid attempt timestamp')
        if now-t<dt.timedelta(hours=24):recent[day]=t
    due=[x for x in ordered if x['date'] not in recent]
    deferred=[{**x,'nextEligibleAt':(recent[x['date']]+dt.timedelta(hours=24)).isoformat()} for x in ordered if x['date'] in recent]
    return {'scope':'historical_review_only','checkedAt':at.isoformat(),'eligibleDates':ordered,'dueDates':due,'cooldownDates':deferred,'deferredOutside30Days':total-sum(x['targets'] for x in ordered),'selected':due[0] if due else None,'maxProviderRequests':4,'publicationEnabled':False}
def private_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents or p.suffix!='.json':raise ValueError('Private output must be a JSON file outside repository')
    if p.exists():raise ValueError('Refuse to overwrite previous capture')
    return p
def ledger_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents or p.suffix!='.json':raise ValueError('Attempt ledger must be a JSON file outside repository')
    return p
def read_attempts(p):
    if not p.exists():return {}
    if not p.is_file() or p.stat().st_size>65536:raise ValueError('Invalid attempt ledger file')
    data=json.loads(p.read_text())
    if not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema']!=1 or data.get('scope')!='sportsapi_historical_review_attempts' or not isinstance(data.get('attempts'),dict):raise ValueError('Invalid attempt ledger scope')
    return data['attempts']
def reserve_date(p,attempts,day,now):
    # Called only under the production writer lock. Charge failed attempts too.
    # Retain only the last 30 days; never introduce a second provider quota ledger.
    kept={k:v for k,v in attempts.items() if now-dt.datetime.fromisoformat(v)<=dt.timedelta(days=30)}
    kept[day]=now.isoformat()
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.badminton-attempt-',dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump({'schema':1,'scope':'sportsapi_historical_review_attempts','attempts':kept},f)
            f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.unlink(name)
def capture(p,day,collector,quota,detail_cache,now):
    rows,reports=collector([day],deadline=time.monotonic()+45,quota_path=quota,detail_cache_path=detail_cache,priority_date=day)
    if any(r.get('date')!=day or r.get('provider')!='SportsAPI' for r in rows):raise ValueError('Out-of-scope source response')
    # Private review only. Never edit daily archives or promote verified fixtures.
    data={'scope':'historical_review_only','date':day,'observedAt':now.isoformat(),'publicationEnabled':False,'rows':rows,'reports':reports}
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.badminton-review-',dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False)
        # Atomic non-overwriting link; private file mode from mkstemp.
        os.link(name,p)
    finally:os.unlink(name)
    return {'date':day,'rows':len(rows),'boardStatuses':[r.get('status') for r in reports if r.get('date')==day],'publicationEnabled':False}
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--execute',action='store_true')
    cli.add_argument('--private-output')
    cli.add_argument('--attempt-ledger',help='Persistent private retry ledger shared by every targeted review invocation')
    cli.add_argument('--self-test',action='store_true')
    args=cli.parse_args()
    if args.self_test:return self_test()
    now=dt.datetime.now(TZ)
    with gzip.open(REPORT,'rb') as f:
        raw=f.read(16_000_001)
    if len(raw)>16_000_000:raise ValueError('Report too large')
    report=json.loads(raw)
    ledger=ledger_path(args.attempt_ledger) if args.attempt_ledger else None
    if not args.execute:
        p=plan(report,now,read_attempts(ledger) if ledger else None)
        print(json.dumps(p,ensure_ascii=False));return
    if not args.private_output or ledger is None:cli.error('--execute requires --private-output and --attempt-ledger outside repository')
    output=private_path(args.private_output)
    if output==ledger:raise ValueError('Output and attempt ledger must be separate')
    if os.environ.get('SPORTSAPI_BADMINTON_PUBLICATION_APPROVED')!='true' or not os.environ.get('SPORTSAPI_BADMINTON_KEY','').strip():raise ValueError('Approved existing SportsAPI configuration required')
    source=runpy.run_path(str(ROOT/'scripts/badminton-sportsapi.py'))
    lock=runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))
    with lock['exclusive']('sports-writer') as acquired:
        if not acquired:raise RuntimeError('Sports writer active; no calls')
        quota=source['QUOTA_FILE']
        if not quota.is_file():raise ValueError('Existing production quota ledger required')
        now=dt.datetime.now(TZ)
        attempts=read_attempts(ledger)
        p=plan(report,now,attempts)
        print(json.dumps(p,ensure_ascii=False))
        if not p['selected']:return
        source['quota_state'](quota,now)
        day=p['selected']['date']
        reserve_date(ledger,attempts,day,now)
        print(json.dumps(capture(output,day,source['collect'],quota,quota.with_name('badminton-sportsapi-detail-attempts.json'),now)))
def self_test():
    now=dt.datetime(2026,12,9,14,tzinfo=TZ)
    r={'historyRetentionReview':{'scope':'same_source_id_history_projection','checkedAt':now.isoformat(),'canonicalInputsChanged':False,'requestsAttempted':0,'categoryRecoveryReview':{'scope':'unresolved_category_and_date_recovery_review_only','automaticCorrections':0,'requestsAttempted':0,'noOtherProviderTargetsByDate':{'2026-11-19':22,'2026-11-20':1,'2026-10-01':2},'noOtherProviderTargets':25}}}
    p=plan(r,now)
    assert p['selected']=={'date':'2026-11-19','targets':22} and p['deferredOutside30Days']==2
    try:plan(r,now+dt.timedelta(days=2))
    except ValueError:pass
    else:raise AssertionError('Stale report accepted')
    with tempfile.TemporaryDirectory() as d:
        output=private_path(pathlib.Path(d)/'review.json')
        calls=[]
        def fake(days,**kw):
            calls.append(days)
            return [{'date':days[0],'provider':'SportsAPI'}],[{'date':days[0],'status':'ok'}]
        result=capture(output,'2026-11-19',fake,pathlib.Path(d)/'quota.json',pathlib.Path(d)/'cache.json',now)
        assert calls==[['2026-11-19']] and result['rows']==1 and not result['publicationEnabled']
        assert json.loads(output.read_text())['scope']=='historical_review_only'
        assert output.stat().st_mode&0o077==0
        try:private_path(output)
        except ValueError:pass
        else:raise AssertionError('Existing capture accepted')
    with tempfile.TemporaryDirectory() as d:
        ledger=ledger_path(pathlib.Path(d)/'attempts.json')
        assert read_attempts(ledger)=={}
        reserve_date(ledger,{},'2026-11-19',now)
        attempts=read_attempts(ledger)
        second=plan(r,now,attempts)
        assert second['selected']=={'date':'2026-11-20','targets':1}
        assert second['cooldownDates'][0]['date']=='2026-11-19'
        reserve_date(ledger,attempts,'2026-11-20',now)
        assert plan(r,now,read_attempts(ledger))['selected'] is None
        tomorrow=now+dt.timedelta(hours=24)
        assert plan(r,tomorrow,read_attempts(ledger))['selected']=={'date':'2026-11-19','targets':22}
        assert ledger.stat().st_mode&0o077==0
        try:plan(r,now,{'2026-11-19':(now+dt.timedelta(seconds=1)).isoformat()})
        except ValueError:pass
        else:raise AssertionError('Future attempt accepted')
    print('PASS: persistent retry rotation, 24-hour date cooldown, failed-attempt reservation')
    print('PASS: targeted history plan, stale guard, private capture and no publication')
if __name__=='__main__':main()
