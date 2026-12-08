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
        conn.execute("CREATE TABLE IF NOT EXISTS provider_hold (id INTEGER PRIMARY KEY CHECK(id=1), reason TEXT NOT NULL, until_ts INTEGER)")
    conn.close()

def active_hold(conn, stamp):
    row=conn.execute('SELECT reason, until_ts FROM provider_hold WHERE id=1').fetchone()
    if row is None or (row[1] is not None and row[1]<=stamp):
        return None
    return dict(reason=row[0], untilUTC=None if row[1] is None else
                dt.datetime.fromtimestamp(row[1],UTC).isoformat())

def record_failure(path, reason, now=None):
    """Keep provider-wide holds durable; a transient error cannot shorten a hold."""
    if reason not in ('authentication_failed','access_denied','rate_or_quota_limited','transient_failure'):
        raise ValueError('unknown_hold_reason')
    now=now if now is not None else dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    stamp=int(now.timestamp())
    until=stamp+1800 if reason=='transient_failure' else None
    conn=connect(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        old=conn.execute('SELECT reason,until_ts FROM provider_hold WHERE id=1').fetchone()
        if old is None or (old[1] is not None and (until is None or until>old[1])):
            conn.execute('INSERT OR REPLACE INTO provider_hold(id,reason,until_ts) VALUES(1,?,?)',(reason,until))
        conn.commit()
        return active_hold(conn,stamp)
    finally:
        conn.close()

def clear_provider_hold(path):
    """Explicit operator action after verifying access or provider balance."""
    conn=connect(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('DELETE FROM provider_hold WHERE id=1')
        conn.commit()
    finally:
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
        hold=active_hold(conn,stamp)
        report['providerHold']=hold
        reason = ('clock_regression' if newest is not None and newest>stamp else
                  'provider_hold' if hold else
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

def inspect_budget(path, now=None):
    """Read a consistent snapshot without reserving credits or creating a ledger."""
    now = now if now is not None else dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    now = now.astimezone(UTC)
    stamp = int(now.timestamp())
    month_start = now.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    next_month = (month_start + dt.timedelta(days=32)).replace(day=1)
    path = pathlib.Path(path).resolve()
    conn = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10,
                           isolation_level=None)
    try:
        conn.execute('BEGIN')
        newest = conn.execute('SELECT MAX(ts) FROM reservations').fetchone()[0]
        used = conn.execute('SELECT COALESCE(SUM(credits),0) FROM reservations WHERE ts>=?',
                            (int(month_start.timestamp()),)).fetchone()[0]
        recent = conn.execute('SELECT COUNT(*) FROM reservations WHERE ts>?',
                              (stamp-60,)).fetchone()[0]
        clock_ok = newest is None or newest <= stamp
        remaining = max(0, MONTHLY_CAP-used)
        hold=active_hold(conn,stamp)
        # The fourth-most-recent request must leave the rolling window.
        # If an imported ledger has more than four requests, this is still safe.
        pace_until = stamp
        if recent >= MINUTE_CAP:
            boundary = conn.execute('SELECT ts FROM reservations WHERE ts>? ORDER BY ts DESC LIMIT 1 OFFSET ?',
                                    (stamp-60, MINUTE_CAP-1)).fetchone()[0]
            pace_until = boundary + 60
        def endpoint_status(cost):
            if not clock_ok:
                return dict(allowed=False, reason='clock_regression', earliestLocalRetryUTC=None)
            if hold and hold['untilUTC'] is None:
                return dict(allowed=False,reason='provider_hold',earliestLocalRetryUTC=None)
            if cost > remaining:
                retry = max(int(next_month.timestamp()), pace_until)
                reason = 'monthly_budget'
            elif recent >= MINUTE_CAP:
                retry = pace_until
                reason = 'minute_budget'
            else:
                retry = stamp
                reason = 'available'
            if hold:
                retry=max(retry,int(dt.datetime.fromisoformat(hold['untilUTC']).timestamp()))
                reason='provider_hold'
            return dict(allowed=reason=='available', reason=reason,
                        earliestLocalRetryUTC=dt.datetime.fromtimestamp(retry,UTC).isoformat())
        details = {endpoint: endpoint_status(cost) for endpoint,cost in COST.items()}
        return dict(checkedAt=now.isoformat(), scope='this_persistent_ledger',
                    providerAccountBalanceVerified=False, estimatedReservedCredits=used,
                    monthlyCap=MONTHLY_CAP, remainingBudget=remaining,
                    nextLedgerMonthUTC=next_month.isoformat(), rollingMinuteRequests=recent,
                    minuteCap=MINUTE_CAP, clockOK=clock_ok, providerHold=hold,
                    endpointAllowed={endpoint: item['allowed'] for endpoint,item in details.items()},
                    endpointStatus=details)
    finally:
        conn.close()

def self_test():
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,1,tzinfo=UTC)
        try: reserve(path,'get_rankings',now)
        except ValueError: pass
        else: raise AssertionError('missing ledger must fail closed')
        try: inspect_budget(path,now)
        except sqlite3.Error: pass
        else: raise AssertionError('inspection must not create a missing ledger')
        assert not path.exists()
        initialize(path)
        for i in range(4):
            assert reserve(path,'get_rankings',now)['allowed']
        assert reserve(path,'list_tournaments',now)['reason']=='minute_budget'
        snapshot=inspect_budget(path,now)
        assert snapshot['estimatedReservedCredits']==8 and snapshot['rollingMinuteRequests']==4
        assert not any(snapshot['endpointAllowed'].values())
        assert snapshot['endpointStatus']['get_rankings']==dict(
            allowed=False, reason='minute_budget',
            earliestLocalRetryUTC=(now+dt.timedelta(seconds=60)).isoformat())
        assert inspect_budget(path,now)==snapshot  # no reservations made by inspection
        assert all(inspect_budget(path,now+dt.timedelta(seconds=60))['endpointAllowed'].values())
        # Reopening/initializing cannot erase existing reservations.
        initialize(path)
        assert reserve(path,'get_rankings',now+dt.timedelta(seconds=60))['estimatedReservedCredits']==10
        assert reserve(path,'get_rankings',now)['reason']=='clock_regression'
        for i in range(5,80):
            r=reserve(path,'get_rankings',now+dt.timedelta(minutes=i))
            assert r['allowed']
        assert r['estimatedReservedCredits']==160
        assert reserve(path,'list_tournaments',now+dt.timedelta(hours=3))['reason']=='monthly_budget'
        assert inspect_budget(path,now+dt.timedelta(hours=3))['remainingBudget']==0
        blocked=inspect_budget(path,now+dt.timedelta(hours=3))['endpointStatus']['get_rankings']
        assert blocked['reason']=='monthly_budget' and blocked['earliestLocalRetryUTC'].startswith('2027-01-01')
        clock=inspect_budget(path,now)
        assert not clock['clockOK']
        assert clock['endpointStatus']['get_rankings']['earliestLocalRetryUTC'] is None
        january=inspect_budget(path,dt.datetime(2027,1,1,tzinfo=UTC))
        assert january['remainingBudget']==160 and january['nextLedgerMonthUTC'].startswith('2027-02-01')
        assert reserve(path,'get_rankings',dt.datetime(2027,1,1,tzinfo=UTC))['estimatedReservedCredits']==2
        # 159 weighted credits leave room for a calendar request but not rankings.
        other=pathlib.Path(directory)/'partial.sqlite'
        initialize(other)
        for i in range(79):
            assert reserve(other,'get_rankings',now+dt.timedelta(minutes=i))['allowed']
        late=now+dt.timedelta(minutes=80)
        assert reserve(other,'list_tournaments',late)['allowed']
        partial=inspect_budget(other,late)
        assert partial['remainingBudget']==1
        assert partial['endpointStatus']['list_tournaments']['allowed']
        assert partial['endpointStatus']['get_rankings']['reason']=='monthly_budget'
        hold_db=pathlib.Path(directory)/'hold.sqlite'
        initialize(hold_db)
        assert reserve(hold_db,'list_tournaments',now)['allowed']
        record_failure(hold_db,'transient_failure',now)
        assert reserve(hold_db,'get_rankings',now)['reason']=='provider_hold'
        assert inspect_budget(hold_db,now)['estimatedReservedCredits']==1
        assert inspect_budget(hold_db,now)['endpointStatus']['get_rankings']['earliestLocalRetryUTC']==(now+dt.timedelta(minutes=30)).isoformat()
        assert reserve(hold_db,'get_rankings',now+dt.timedelta(minutes=30))['allowed']
        record_failure(hold_db,'rate_or_quota_limited',now+dt.timedelta(minutes=30))
        initialize(hold_db)  # migration is idempotent and retains holds and credits
        record_failure(hold_db,'transient_failure',now+dt.timedelta(minutes=31))
        assert inspect_budget(hold_db,now+dt.timedelta(days=31))['providerHold']['reason']=='rate_or_quota_limited'
        assert reserve(hold_db,'list_tournaments',now+dt.timedelta(days=31))['reason']=='provider_hold'
        clear_provider_hold(hold_db)
        assert inspect_budget(hold_db,now+dt.timedelta(minutes=31))['estimatedReservedCredits']==3
        assert reserve(hold_db,'list_tournaments',now+dt.timedelta(minutes=31))['allowed']
    print('PASS: persistent weighted quota, pacing, month rollover, missing ledger, clock regression')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        raise SystemExit('Library only; run --self-test for offline validation.')
