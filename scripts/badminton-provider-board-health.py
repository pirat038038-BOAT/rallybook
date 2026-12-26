"""Exact Bangkok-day provider board health; source attempts are not data freshness."""
import argparse
import datetime as dt
import gzip
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))
BKK=dt.timezone(dt.timedelta(hours=7))
PROVIDERS=('Scores24','Betapilive')

def recovery_receipts(meta,board,day,stamp,now):
    """Use the exact dated receipt committed by independent hourly recovery.

    Recovery intentionally leaves the multi-sport index timestamp and the
    historical provider log unchanged. Require the board *and* its matching
    index entry. Neither the publication time nor the audit time is evidence.
    """
    if not isinstance(meta,dict) or not isinstance(board,dict) or stamp is None:return {}
    dates=meta.get('dates')
    entry=dates.get(day) if isinstance(dates,dict) else None
    recovery=board.get('hourlyRecovery')
    if not isinstance(entry,dict) or not isinstance(recovery,dict):return {}
    attempted=Q['timestamp'](entry.get('checkedAt'))
    rows=board.get('matches')
    if (not attempted or not stamp<attempted<=now or
            board.get('sport')!='badminton' or board.get('date')!=day or
            entry['checkedAt']!=board.get('attemptedAt') or entry['checkedAt']!=recovery.get('observedAt') or
            entry.get('connectionStatus') not in ('ok','partial') or
            entry['connectionStatus']!=board.get('connectionStatus') or
            not isinstance(rows,list) or type(entry.get('matches')) is not int or
            type(recovery.get('matches')) is not int or entry['matches']!=len(rows) or
            recovery['matches']!=len(rows) or
            recovery.get('state')!=('recovered' if rows else 'source_returned_zero')):
        return {}
    def reports(records,provider):
        return [r for r in records if isinstance(r,dict) and r.get('date')==day
                and r.get('provider')==provider and r.get('scope','board')=='board'] if isinstance(records,list) else []
    found={}
    for provider,base in [('Scores24','https://scores24.live/en/badminton/'),
                          ('Betapilive','https://stats.betapilive.com/badminton/')]:
        candidates=reports(board.get('sourceHealth'),provider)
        if len(candidates)!=1 or candidates!=reports(meta.get('sources'),provider):continue
        r=candidates[0]
        checked=Q['timestamp'](r.get('checkedAt'))
        count=r.get('matches')
        if (r.get('source')!=base+day or r.get('status')!='ok' or
                type(count) is not int or not 0<=count<=100000 or (count and not rows) or
                any(r.get(k) for k in ('retainedObservation','retainedPages','errors','error',
                                       'rejected','missingPages','missingPageCount','advertisedRowShortfall')) or
                not checked or not attempted<=checked<=now or checked-attempted>dt.timedelta(hours=1)):
            continue
        found[provider]=(attempted,checked,count)
    return found

def health(index,now,day=None,*,board=None):
    if now.utcoffset() is None:raise ValueError('timezone_required')
    day=(day or now.astimezone(BKK).date()).isoformat()
    index=index if isinstance(index,dict) else {}
    stamp=Q['timestamp'](index.get('updatedAt'))
    sports=index.get('sports')
    bad=sports.get('badminton') if isinstance(sports,dict) else None
    history=bad.get('sourceObservationHistory') if isinstance(bad,dict) else None
    history=history if isinstance(history,dict) else {}
    usable_index=stamp is not None and stamp<=now
    receipts=recovery_receipts(bad,board,day,stamp,now)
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
        if provider in receipts:
            attempted,checked,count=receipts[provider]
            recent=now-checked<=dt.timedelta(hours=1) and now-attempted<=dt.timedelta(hours=1)
            row.update(state='recent_full_observation' if recent else 'stale_observation',
                       evidence='independent_hourly_recovery',dayIndexAt=attempted.isoformat(),
                       attemptStatus='ok',attemptedAt=checked.isoformat(),lastUsableAt=checked.isoformat(),
                       lastUsableRows=count,lastUsableStatus='ok',ageSeconds=int((now-checked).total_seconds()))
        rows.append(row)
    return dict(status='exact_day_provider_board_health',date=day,checkedAt=now.isoformat(),
        sourceIndexAt=stamp.isoformat() if usable_index else None,
        sourceIndexStale=now-stamp>dt.timedelta(hours=1) if usable_index else None,
        providers=rows,freshnessThresholdSeconds=3600,
        scope='exact_bangkok_day_dated_board_only',requestsAttempted=0,
        retainedObservationDoesNotProveCurrentAttemptSuccess=True,fixtureFreshnessVerified=False)

def has_recent_board(report):
    return any(
        (report.get('sourceIndexStale') is False or row.get('evidence')=='independent_hourly_recovery')
        and row.get('state')=='recent_full_observation' and row.get('attemptStatus')=='ok'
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
    # A dated receipt may supersede stale multi-sport metadata, but only for
    # that date, matching the committed board, and inside the same 60 minutes.
    start=(now-dt.timedelta(hours=1)).isoformat()
    checked=(now-dt.timedelta(minutes=59)).isoformat()
    receipt=dict(provider='Scores24',date=day,source='https://scores24.live/en/badminton/'+day,
                 status='ok',checkedAt=checked,matches=0)
    meta=dict(sources=[receipt],dates={day:dict(checkedAt=start,connectionStatus='partial',matches=0)})
    index=dict(updatedAt=(now-dt.timedelta(days=10)).isoformat(),sports={'badminton':meta})
    board=dict(sport='badminton',date=day,attemptedAt=start,matches=[],connectionStatus='partial',
               hourlyRecovery=dict(state='source_returned_zero',matches=0,observedAt=start),sourceHealth=[receipt])
    def recent(b=board,i=index,t=now):
        return has_recent_board(health(i,t,now.date(),board=b))
    current=health(index,now,board=board)
    assert current['sourceIndexStale'] and recent() and not current['fixtureFreshnessVerified']
    assert current['providers'][0]['lastUsableRows']==0 and current['providers'][0]['ageSeconds']==3540
    assert not recent(t=now+dt.timedelta(microseconds=1))
    assert not recent(None) and not recent(dict(board,date=tomorrow.isoformat()))
    assert not recent(dict(board,matches=[{}])) and not recent(dict(board,hourlyRecovery={}))
    assert not recent(dict(board,sourceHealth=[receipt,receipt])) and not recent(dict(board,sourceHealth=[]))
    assert not recent(i=dict(index,updatedAt=(now+dt.timedelta(seconds=1)).isoformat()))
    for change in (dict(source=receipt['source']+'/details'),dict(status='partial'),dict(status='deferred'),
                   dict(retainedObservation=True),dict(checkedAt=(now+dt.timedelta(seconds=1)).isoformat()),
                   dict(checkedAt=(now-dt.timedelta(hours=2)).isoformat()),dict(scope='detail'),
                   dict(matches=True),dict(matches=1),dict(rejected=[1]),dict(errors=['failed'])):
        bad=dict(receipt,**change)
        assert not recent(dict(board,sourceHealth=[bad]),dict(index,sports={'badminton':dict(meta,sources=[bad])}))
    beta=dict(receipt,provider='Betapilive',source='https://stats.betapilive.com/badminton/'+day,matches=1)
    live=dict(board,matches=[{}],hourlyRecovery=dict(state='recovered',matches=1,observedAt=start),sourceHealth=[beta])
    live_meta=dict(meta,sources=[beta],dates={day:dict(meta['dates'][day],matches=1)})
    assert recent(live,dict(index,sports={'badminton':live_meta}))
    assert not recent(live,dict(index,sports={'badminton':dict(live_meta,sources=[dict(beta,status='failed')])}))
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
    def audit(day):
        path=ROOT/'dist/sports-daily/badminton'/(day.isoformat()+'.json.gz')
        try:
            with gzip.open(path,'rt',encoding='utf-8') as stream:board=json.load(stream)
        except (OSError,EOFError,ValueError):
            board=None
        return health(index,now,day,board=board)
    if a.today_tomorrow:
        report=[audit(now.date()+dt.timedelta(days=i)) for i in (0,1)]
    else:report=audit(a.date or now.date())
    print(json.dumps(report,sort_keys=True))
    if a.require_recent_board and not all(has_recent_board(item) for item in (report if isinstance(report,list) else [report])):
        raise SystemExit(1)
if __name__=='__main__':main()
