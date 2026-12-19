"""Exact Bangkok-day provider board health; source attempts are not data freshness."""
import argparse
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
PROVIDERS=('Scores24','Betapilive')
def health(index,now,day=None):
    if now.utcoffset() is None:raise ValueError('timezone_required')
    day=(day or now.astimezone(BKK).date()).isoformat()
    index=index if isinstance(index,dict) else {}
    stamp=Q['timestamp'](index.get('updatedAt'))
    sports=index.get('sports')
    bad=sports.get('badminton') if isinstance(sports,dict) else None
    history=bad.get('sourceObservationHistory') if isinstance(bad,dict) else None
    history=history if isinstance(history,dict) else {}
    usable_index=stamp is not None and stamp<=now
    rows=[]
    for provider in PROVIDERS:
        entry=history.get(provider+'|'+day+'|board') if usable_index else None
        valid=isinstance(entry,dict) and entry.get('provider')==provider and entry.get('date')==day and entry.get('scope')=='board'
        row=dict(provider=provider,state='no_exact_day_evidence',attemptStatus=None,attemptedAt=None,
                 lastUsableAt=None,lastUsableRows=None,lastUsableStatus=None,ageSeconds=None)
        if valid:
            attempt=Q['timestamp'](entry.get('attemptedAt'))
            status=entry.get('status')
            if attempt is not None and attempt<=stamp and status in ('ok','partial','failed','deferred','not_configured'):
                row.update(attemptStatus=status,attemptedAt=attempt.isoformat())
                observed=Q['timestamp'](entry.get('lastUsableAt'))
                n=entry.get('lastUsableRows');s=entry.get('lastUsableStatus')
                if observed is not None and observed<=attempt and type(n) is int and 0<=n<=100000 and (s=='ok' or s=='partial' and n>0):
                    age=int((now-observed).total_seconds())
                    state='stale_observation' if (now-observed).total_seconds()>3600 else 'recent_full_observation' if s=='ok' else 'recent_partial_observation'
                    row.update(state=state,lastUsableAt=observed.isoformat(),lastUsableRows=n,lastUsableStatus=s,ageSeconds=age)
                else:row['state']='no_usable_observation'
            else:row['state']='invalid_attempt_evidence'
        rows.append(row)
    return dict(status='exact_day_provider_board_health',date=day,checkedAt=now.isoformat(),
        sourceIndexAt=stamp.isoformat() if usable_index else None,
        sourceIndexStale=now-stamp>dt.timedelta(hours=1) if usable_index else None,
        providers=rows,freshnessThresholdSeconds=3600,
        scope='exact_bangkok_day_dated_board_only',requestsAttempted=0,
        retainedObservationDoesNotProveCurrentAttemptSuccess=True,fixtureFreshnessVerified=False)

def has_recent_board(report):
    return report.get('sourceIndexStale') is False and any(
        row.get('state')=='recent_full_observation' and row.get('attemptStatus')=='ok'
        and row.get('attemptedAt')==row.get('lastUsableAt')
        for row in report.get('providers',[]))

def self_test():
    now=dt.datetime(2026,12,10,15,tzinfo=BKK);day=now.date().isoformat()
    entry=dict(provider='Scores24',date=day,scope='board',status='deferred',
        attemptedAt=(now-dt.timedelta(minutes=5)).isoformat(),
        lastUsableAt=(now-dt.timedelta(minutes=30)).isoformat(),lastUsableRows=0,lastUsableStatus='ok')
    def check(e):
        return health(dict(updatedAt=now.isoformat(),sports={'badminton':{'sourceObservationHistory':{'Scores24|'+day+'|board':e}}}),now)['providers'][0]
    assert check(entry)['state']=='recent_full_observation' and check(entry)['attemptStatus']=='deferred'
    assert check(dict(entry,lastUsableAt=(now-dt.timedelta(hours=2)).isoformat()))['state']=='stale_observation'
    assert check(dict(entry,lastUsableAt=(now-dt.timedelta(seconds=3600)).isoformat()))['state']=='recent_full_observation'
    assert check(dict(entry,lastUsableAt=(now-dt.timedelta(seconds=3600,microseconds=1)).isoformat()))['state']=='stale_observation'
    assert check(dict(entry,lastUsableAt=(now+dt.timedelta(hours=1)).isoformat()))['state']=='no_usable_observation'
    assert check(dict(entry,lastUsableStatus='partial',lastUsableRows=0))['state']=='no_usable_observation'
    assert check(dict(entry,lastUsableStatus='partial',lastUsableRows=5))['state']=='recent_partial_observation'
    assert check(dict(entry,date='2026-12-09'))['state']=='no_exact_day_evidence'
    assert check(dict(entry,attemptedAt='bad'))['state']=='invalid_attempt_evidence'
    assert health({},now)['sourceIndexStale'] is None
    index=dict(updatedAt=now.isoformat(),sports={'badminton':{'sourceObservationHistory':{'Scores24|'+day+'|board':entry}}})
    tomorrow=now.date()+dt.timedelta(days=1)
    assert health(index,now,tomorrow)['date']==tomorrow.isoformat()
    assert health(index,now,tomorrow)['providers'][0]['state']=='no_exact_day_evidence'
    assert health(index,now,now.date())==health(index,now)
    assert not has_recent_board(health(index,now))
    entry.update(status='ok',lastUsableAt=entry['attemptedAt'])
    assert has_recent_board(health(index,now))
    assert not has_recent_board(health(index,now,tomorrow))
    print('PASS: exact date provider health, deferred versus retained observations, valid empty boards, stale and future timestamps')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--require-recent-board',action='store_true',help='Exit nonzero unless each requested date has a recent full board observation')
    p.add_argument('--date',type=dt.date.fromisoformat,help='Bangkok calendar date to audit')
    p.add_argument('--today-tomorrow',action='store_true',help='Audit both priority dates independently')
    a=p.parse_args()
    if a.date and a.today_tomorrow:p.error('choose --date or --today-tomorrow')
    if a.self_test:self_test();return
    index=json.loads((ROOT/'dist/sports-daily/index.json').read_text(encoding='utf-8'))
    now=dt.datetime.now(BKK)
    if a.today_tomorrow:
        report=[health(index,now,now.date()+dt.timedelta(days=i)) for i in (0,1)]
    else:report=health(index,now,a.date)
    print(json.dumps(report,sort_keys=True))
    if a.require_recent_board and not all(has_recent_board(item) for item in (report if isinstance(report,list) else [report])):
        raise SystemExit(1)
if __name__=='__main__':main()
