"""Persistent private-host Parse reservation ledger. No network or key access.
Use one durable database across workers; reservations are conservative attempts,
not the provider's billed credits. Never reset it on a worker failure.
"""
import datetime as dt
import pathlib
import sqlite3
import tempfile
import re
import uuid

COST = {'list_tournaments':1,'get_tournament_draws':1,
        'get_tournament_matches':1,'get_rankings':2,
        'get_tournament_draw_bracket':1}
MONTHLY_CAP = 160  # 40 credits left outside this worker's budget
MINUTE_CAP = 4
UTC = dt.timezone.utc
OUTCOMES = frozenset(('preview_ok','preview_partial_or_empty','candidate_shape_observed','no_candidate_rows','no_candidate_nodes','response_or_connection_failed','invalid_input','authentication_failed','access_denied','rate_or_quota_limited','http_error','response_too_large','connection_or_json_failed','response_validation_failed','request_failed','missing_credential','invalid_year','unknown_outcome'))
BACKOFF = {'authentication_failed':86400,'access_denied':86400,'rate_or_quota_limited':21600}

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

DETAIL_ENDPOINTS={'matches':'get_tournament_matches','draws':'get_tournament_draws','bracket':'get_tournament_draw_bracket'}

def detail_scope_endpoint(scope):
    if not isinstance(scope,str):
        return None
    parts=scope.split(':')
    if len(parts) not in (2,3) or parts[0] not in DETAIL_ENDPOINTS:
        return None
    operation,code=parts[:2]
    try:
        if str(uuid.UUID(code)).upper()!=code:
            return None
        if operation=='matches':
            if len(parts)!=3 or dt.date.fromisoformat(parts[2]).isoformat()!=parts[2]:
                return None
        elif len(parts)!=2:
            return None
    except (ValueError,TypeError):
        return None
    return DETAIL_ENDPOINTS[operation]

def reserve(path, endpoint, now=None, due_scope=None, guarded=False):
    if endpoint not in COST:
        raise ValueError('unknown_endpoint')
    now = now if now is not None else dt.datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError('timezone_required')
    now = now.astimezone(UTC)
    stamp = int(now.timestamp())
    month = int(now.replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
    cost = COST[endpoint]
    interval = None
    if due_scope is not None:
        if endpoint == 'get_rankings' and due_scope == 'ranking':
            interval = 7*86400
        elif endpoint == 'list_tournaments' and isinstance(due_scope,str) and re.fullmatch(r'calendar:[0-9]{4}',due_scope):
            interval = 86400
        elif endpoint in DETAIL_ENDPOINTS.values() and detail_scope_endpoint(due_scope)==endpoint:
            interval = 86400
        else:
            raise ValueError('invalid_due_scope')
    conn = connect(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        # Additive migration preserves every prior credit reservation.
        conn.execute("CREATE TABLE IF NOT EXISTS due_slots (scope TEXT PRIMARY KEY, next_ts INTEGER NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS probe_outcomes (reservation_id INTEGER PRIMARY KEY, status TEXT NOT NULL, finished_ts INTEGER NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS guarded_attempts (reservation_id INTEGER PRIMARY KEY)")
        # A reservation from the guarded worker is unresolved until the
        # outcome commits. Legacy reservations are not assumed to be in flight.
        unresolved = conn.execute("SELECT MAX(r.ts) FROM guarded_attempts g JOIN reservations r ON r.id=g.reservation_id LEFT JOIN probe_outcomes o ON o.reservation_id=g.reservation_id WHERE o.reservation_id IS NULL").fetchone()[0]
        blocked = conn.execute("SELECT MAX(o.finished_ts + CASE WHEN o.status IN ('authentication_failed','access_denied') THEN 86400 WHEN o.status='rate_or_quota_limited' THEN 21600 ELSE 0 END) FROM probe_outcomes o WHERE o.status IN ('authentication_failed','access_denied','rate_or_quota_limited')").fetchone()[0]
        next_ts = None
        if interval is not None:
            row = conn.execute('SELECT next_ts FROM due_slots WHERE scope=?',(due_scope,)).fetchone()
            next_ts = row[0] if row else None
        newest = conn.execute('SELECT MAX(ts) FROM reservations').fetchone()[0]
        used = conn.execute('SELECT COALESCE(SUM(credits),0) FROM reservations WHERE ts>=?',(month,)).fetchone()[0]
        recent = conn.execute('SELECT COUNT(*) FROM reservations WHERE ts>?',(stamp-60,)).fetchone()[0]
        report = dict(estimatedReservedCredits=used, monthlyCap=MONTHLY_CAP,
                      remainingBudget=max(0,MONTHLY_CAP-used), scope='this_persistent_ledger',
                      providerAccountBalanceVerified=False)
        reason = ('clock_regression' if newest is not None and newest>stamp else
                  'unresolved_attempt' if unresolved is not None and unresolved+21600>stamp else
                  'provider_cooldown' if blocked is not None and blocked>stamp else
                  'not_due' if next_ts is not None and next_ts>stamp else
                  'monthly_budget' if used+cost>MONTHLY_CAP else
                  'minute_budget' if recent>=MINUTE_CAP else None)
        if reason:
            conn.rollback()
            if reason=='unresolved_attempt':
                report['nextEligibleAt']=dt.datetime.fromtimestamp(unresolved+21600,UTC).isoformat()
            if reason=='provider_cooldown':
                report['nextEligibleAt']=dt.datetime.fromtimestamp(blocked,UTC).isoformat()
            if reason=='not_due':
                report['nextEligibleAt']=dt.datetime.fromtimestamp(next_ts,UTC).isoformat()
            return dict(report,allowed=False,reason=reason)
        reservation_id=conn.execute('INSERT INTO reservations(endpoint,ts,credits) VALUES(?,?,?)',(endpoint,stamp,cost)).lastrowid
        if guarded:
            conn.execute('INSERT INTO guarded_attempts(reservation_id) VALUES(?)',(reservation_id,))
        if interval is not None:
            next_ts=stamp+interval
            conn.execute('INSERT INTO due_slots(scope,next_ts) VALUES(?,?) ON CONFLICT(scope) DO UPDATE SET next_ts=excluded.next_ts',(due_scope,next_ts))
            report['nextEligibleAt']=dt.datetime.fromtimestamp(next_ts,UTC).isoformat()
        conn.commit()
        return dict(report,allowed=True,estimatedReservedCredits=used+cost,
                    remainingBudget=MONTHLY_CAP-used-cost,reservedCredits=cost,reservationId=reservation_id)
    finally:
        conn.close()

def record_outcome(path,reservation_id,status,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(reservation_id) is not int:
        raise ValueError('invalid_outcome')
    status=status if isinstance(status,str) and status in OUTCOMES else 'unknown_outcome'
    stamp=int(now.timestamp())
    conn=connect(path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT ts FROM reservations WHERE id=?',(reservation_id,)).fetchone()
        if not row or stamp<row[0]:
            raise ValueError('invalid_reservation')
        conn.execute('INSERT INTO probe_outcomes(reservation_id,status,finished_ts) VALUES(?,?,?)',(reservation_id,status,stamp))
        conn.commit()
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
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,8,tzinfo=UTC)
        initialize(path)
        first=reserve(path,'get_rankings',now,'ranking')
        assert first['allowed'] and first['estimatedReservedCredits']==2
        again=reserve(path,'get_rankings',now+dt.timedelta(hours=1),'ranking')
        assert not again['allowed'] and again['reason']=='not_due' and again['estimatedReservedCredits']==2
        assert first['nextEligibleAt']==again['nextEligibleAt']
        assert reserve(path,'list_tournaments',now+dt.timedelta(hours=1),'calendar:2026')['allowed']
        assert reserve(path,'list_tournaments',now+dt.timedelta(hours=1),'calendar:2027')['allowed']
        assert reserve(path,'list_tournaments',now+dt.timedelta(hours=2),'calendar:2026')['reason']=='not_due'
        assert reserve(path,'get_rankings',now+dt.timedelta(days=7),'ranking')['allowed']
        try: reserve(path,'get_rankings',now+dt.timedelta(days=7),'calendar:2026')
        except ValueError: pass
        else: raise AssertionError('invalid scope')
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,8,tzinfo=UTC)
        initialize(path)
        first=reserve(path,'get_rankings',now)
        record_outcome(path,first['reservationId'],'rate_or_quota_limited',now)
        blocked=reserve(path,'list_tournaments',now+dt.timedelta(hours=1))
        assert blocked['reason']=='provider_cooldown' and blocked['estimatedReservedCredits']==2
        second=reserve(path,'list_tournaments',now+dt.timedelta(hours=6))
        assert second['allowed'] and second['estimatedReservedCredits']==3
        record_outcome(path,second['reservationId'],'authentication_failed',now+dt.timedelta(hours=6))
        assert reserve(path,'get_rankings',now+dt.timedelta(hours=29))['reason']=='provider_cooldown'
        assert reserve(path,'get_rankings',now+dt.timedelta(hours=30))['allowed']
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,8,tzinfo=UTC)
        initialize(path)
        old=reserve(path,'list_tournaments',now)
        pending=reserve(path,'get_rankings',now,guarded=True)
        assert pending['allowed']
        denied=reserve(path,'list_tournaments',now+dt.timedelta(minutes=1),guarded=True)
        assert denied['reason']=='unresolved_attempt' and denied['estimatedReservedCredits']==3
        record_outcome(path,pending['reservationId'],'candidate_shape_observed',now+dt.timedelta(minutes=1))
        second=reserve(path,'list_tournaments',now+dt.timedelta(minutes=2),guarded=True)
        assert second['allowed']
        assert reserve(path,'get_rankings',now+dt.timedelta(hours=6),guarded=True)['reason']=='unresolved_attempt'
        # An interrupted request is not refunded or marked successful.
        resumed=reserve(path,'get_rankings',now+dt.timedelta(hours=6,minutes=2),guarded=True)
        assert resumed['allowed'] and resumed['estimatedReservedCredits']==6
    with tempfile.TemporaryDirectory() as directory:
        path=pathlib.Path(directory)/'quota.sqlite'
        now=dt.datetime(2026,12,8,tzinfo=UTC)
        initialize(path)
        code='00000000-0000-4000-8000-00000000000A'
        scope='matches:'+code+':2026-12-08'
        assert reserve(path,'get_tournament_matches',now,scope)['allowed']
        assert reserve(path,'get_tournament_matches',now+dt.timedelta(hours=1),scope)['reason']=='not_due'
        for invalid in ('matches:'+code+':2026-02-30','matches:'+code.lower()+':2026-12-08','draws:'+code,'matches:'+'A'*36+':2026-12-08'):
            try: reserve(path,'get_tournament_matches',now+dt.timedelta(hours=1),invalid)
            except ValueError: pass
            else: raise AssertionError('invalid detail scope')
        assert reserve(path,'get_tournament_matches',now+dt.timedelta(days=1),scope)['estimatedReservedCredits']==2
    print('PASS: persistent weighted quota, pacing, month rollover, missing ledger, clock regression')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        raise SystemExit('Library only; run --self-test for offline validation.')
