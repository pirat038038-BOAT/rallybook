"""Read-only local Parse ledger health; no requests, keys or reservations."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
B=runpy.run_path(str(ROOT/'badminton-parse-budget.py'))
UTC=dt.timezone.utc

def health(path,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    now=now.astimezone(UTC)
    stamp=int(now.timestamp())
    month=int(now.replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
    report=dict(checkedAt=now.isoformat(),requestsAttempted=0,publicationEnabled=False,
                providerAccountBalanceVerified=False,scope='this_persistent_ledger')
    try:
        path=pathlib.Path(path).resolve()
        conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
        try:
            conn.execute('BEGIN')
            newest=conn.execute('SELECT MAX(ts) FROM reservations').fetchone()[0]
            if newest is not None and newest>stamp:
                return dict(report,status='clock_regression')
            groups=conn.execute('SELECT endpoint,COUNT(*),SUM(credits),MAX(ts) FROM reservations WHERE ts>=? GROUP BY endpoint',(month,)).fetchall()
            by_endpoint={}
            for endpoint,count,credits,last in groups:
                if endpoint not in B['COST'] or count<0 or credits!=count*B['COST'][endpoint]:
                    return dict(report,status='invalid_ledger')
                by_endpoint[endpoint]=dict(attempts=count,reservedCredits=credits,lastReservedAt=dt.datetime.fromtimestamp(last,UTC).isoformat())
            used=sum(g['reservedCredits'] for g in by_endpoint.values())
            recent=conn.execute('SELECT COUNT(*) FROM reservations WHERE ts>?',(stamp-60,)).fetchone()[0]
            slots={}
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='due_slots'").fetchone():
                for scope,next_ts in conn.execute('SELECT scope,next_ts FROM due_slots'):
                    if scope!='ranking' and not re.fullmatch(r'calendar:[0-9]{4}',scope):
                        return dict(report,status='invalid_ledger')
                    slots[scope]=dict(nextEligibleAt=dt.datetime.fromtimestamp(next_ts,UTC).isoformat(),due=next_ts<=stamp)
            return dict(report,status='budget_exhausted' if used>=B['MONTHLY_CAP'] else 'ledger_ready',
                        monthlyCap=B['MONTHLY_CAP'],estimatedReservedCredits=used,
                        remainingBudget=max(0,B['MONTHLY_CAP']-used),recentAttempts=recent,
                        minuteCap=B['MINUTE_CAP'],byEndpoint=by_endpoint,dueSlots=slots,
                        lastReservationAt=dt.datetime.fromtimestamp(newest,UTC).isoformat() if newest is not None else None)
        finally:
            conn.close()
    except (OSError,ValueError,TypeError,OverflowError,sqlite3.Error):
        return dict(report,status='ledger_unavailable')

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'quota.sqlite'
        assert health(path,now)['status']=='ledger_unavailable' and not path.exists()
        B['initialize'](path)
        assert health(path,now)['estimatedReservedCredits']==0
        B['reserve'](path,'get_rankings',now,'ranking')
        B['reserve'](path,'list_tournaments',now,'calendar:2026')
        before=path.read_bytes()
        r=health(path,now)
        assert r['estimatedReservedCredits']==3 and r['remainingBudget']==157
        assert r['recentAttempts']==2 and not r['dueSlots']['ranking']['due']
        assert r['byEndpoint']['get_rankings']['attempts']==1
        assert health(path,now+dt.timedelta(days=1))['dueSlots']['calendar:2026']['due']
        assert not health(path,now+dt.timedelta(days=1))['dueSlots']['ranking']['due']
        assert health(path,now-dt.timedelta(seconds=1))['status']=='clock_regression'
        assert health(path,dt.datetime(2027,1,1,tzinfo=UTC))['estimatedReservedCredits']==0
        assert path.read_bytes()==before and r['requestsAttempted']==0
    print('PASS: read-only ledger health, due slots, month rollover and missing ledger')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    a=p.parse_args()
    report=health(a.db)
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='ledger_ready' else 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
