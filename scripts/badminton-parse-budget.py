"""Persistent private-host Parse reservation ledger. No network or key access.
Use one durable database across workers; reservations are conservative attempts,
not the provider's billed credits. Never reset it on a worker failure.
"""
import datetime as dt
import pathlib
import sqlite3
import tempfile

COST = {'list_tournaments':1,'get_tournament_draws':1,
        'get_tournament_matches':1,'get_rankings':2,
        'get_tournament_draw_bracket':1}
MONTHLY_CAP = 160  # 40 credits left outside this worker's budget
MINUTE_CAP = 4
UTC = dt.timezone.utc

def connect(path, initialize=False):
    path = pathlib.Path(path).resolve()
    if not initialize and not path.is_file():
        raise ValueError('persistent_ledger_missing')
    conn = sqlite3.connect(path.as_uri() + ('?mode=rwc' if initialize else '?mode=rw'),
                           uri=True, timeout=10, isolation_level=None)
    return conn

def initialize(path):
    with connect(path, True) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS reservations (id INTEGER PRIMARY KEY, endpoint TEXT NOT NULL, ts INTEGER NOT NULL, credits INTEGER NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS reservations_ts ON reservations(ts)")
    conn.close()

def reserve(path, endpoint, now=None):
    if endpoint not in COST:
        raise ValueError('unknown_endpoint')
    now = now if now is not None else dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    now = now.astimezone(UTC)
    stamp = int(now.timestamp())
    month = int(now.replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
    cost = COST[endpoint]
    conn = connect(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        newest = conn.execute('SELECT MAX(ts) FROM reservations').fetchone()[0]
        used = conn.execute('SELECT COALESCE(SUM(credits),0) FROM reservations WHERE ts>=?',(month,)).fetchone()[0]
        recent = conn.execute('SELECT COUNT(*) FROM reservations WHERE ts>?',(stamp-60,)).fetchone()[0]
        report = dict(estimatedReservedCredits=used, monthlyCap=MONTHLY_CAP,
                      remainingBudget=max(0,MONTHLY_CAP-used), scope='this_persistent_ledger',
                      providerAccountBalanceVerified=False)
        reason = ('clock_regression' if newest is not None and newest>stamp else
                  'monthly_budget' if used+cost>MONTHLY_CAP else
                  'minute_budget' if recent>=MINUTE_CAP else None)
        if reason:
            conn.rollback()
            return dict(report,allowed=False,reason=reason)
        conn.execute('INSERT INTO reservations(endpoint,ts,credits) VALUES(?,?,?)',(endpoint,stamp,cost))
        conn.commit()
        return dict(report,allowed=True,estimatedReservedCredits=used+cost,
                    remainingBudget=MONTHLY_CAP-used-cost,reservedCredits=cost)
    finally:
        conn.close()

def self_test():
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,1,tzinfo=UTC)
        try: reserve(path,'get_rankings',now)
        except ValueError: pass
        else: raise AssertionError('missing ledger must fail closed')
        initialize(path)
        for i in range(4):
            assert reserve(path,'get_rankings',now)['allowed']
        assert reserve(path,'list_tournaments',now)['reason']=='minute_budget'
        # Reopening/initializing cannot erase existing reservations.
        initialize(path)
        assert reserve(path,'get_rankings',now+dt.timedelta(seconds=60))['estimatedReservedCredits']==10
        assert reserve(path,'get_rankings',now)['reason']=='clock_regression'
        for i in range(5,80):
            r=reserve(path,'get_rankings',now+dt.timedelta(minutes=i))
            assert r['allowed']
        assert r['estimatedReservedCredits']==160
        assert reserve(path,'list_tournaments',now+dt.timedelta(hours=3))['reason']=='monthly_budget'
        assert reserve(path,'get_rankings',dt.datetime(2027,1,1,tzinfo=UTC))['estimatedReservedCredits']==2
    print('PASS: persistent weighted quota, pacing, month rollover, missing ledger, clock regression')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        raise SystemExit('Library only; run --self-test for offline validation.')
