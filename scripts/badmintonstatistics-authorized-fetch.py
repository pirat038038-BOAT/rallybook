"""Opt-in one-page collection on a private authorized host, never a crawler."""
import argparse
import datetime as dt
import email.utils
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile
import urllib.error
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parent
H=runpy.run_path(str(ROOT/'badmintonstatistics-history.py'))
P=H['P']
UTC=dt.timezone.utc
INTERVAL=dt.timedelta(hours=1)

def source_url(kind,tournament=None):
    if kind=='ranking' and tournament is None:return P['BASE']+'Rankings'
    if kind=='tournaments' and tournament is None:return P['BASE']+'Tournament'
    if kind=='matches' and isinstance(tournament,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',tournament):
        return P['BASE']+'Tournament?tournamentid='+tournament
    raise ValueError('invalid_source_scope')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def provider_guard(con):
    con.execute("""CREATE TABLE IF NOT EXISTS bstats_provider_guard (
        id INTEGER PRIMARY KEY CHECK(id=1), reason TEXT NOT NULL, until_at TEXT)""")

def retry_deadline(header,now):
    # Respect a valid Retry-After, never shorten the conservative six-hour floor.
    floor=now+dt.timedelta(hours=6)
    if not isinstance(header,str):return floor
    try:
        value=header.strip()
        if re.fullmatch(r'[0-9]+',value):
            if len(value)>12:return None
            requested=now+dt.timedelta(seconds=int(value))
        else:
            requested=email.utils.parsedate_to_datetime(value)
            if requested.tzinfo is None:return floor
            requested=requested.astimezone(UTC)
        return max(floor,requested)
    except OverflowError:return None
    except (TypeError,ValueError):return floor

def record_restriction(ledger,code,header,now):
    # Access denial requires human resolution; never retry it automatically.
    until=None if code in (401,403) else retry_deadline(header,now)
    reason='access_denied' if code in (401,403) else 'provider_cooldown'
    con=sqlite3.connect(ledger,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        provider_guard(con)
        old=con.execute('SELECT reason,until_at FROM bstats_provider_guard WHERE id=1').fetchone()
        if old:
            if old[1] is None:
                con.rollback();return
            previous=dt.datetime.fromisoformat(old[1])
            if previous.tzinfo is None:raise ValueError('invalid_guard_clock')
            if until is not None:until=max(until,previous)
        con.execute('INSERT OR REPLACE INTO bstats_provider_guard VALUES(1,?,?)',
                    (reason,until.isoformat() if until is not None else None))
        con.commit()
    finally:con.close()

OUTCOMES={'private_capture_complete','unexpected_response','unexpected_content_type','response_too_large',
          'access_or_rate_limited','http_error','request_failed','no_usable_capture','capture_or_archive_failed'}

def attempt_table(con):
    con.execute("""CREATE TABLE IF NOT EXISTS bstats_attempt_history (
        started_at TEXT PRIMARY KEY, kind TEXT NOT NULL, finished_at TEXT,
        outcome TEXT NOT NULL, http_status INTEGER, inserted INTEGER NOT NULL)""")

def finish_attempt(ledger,started,finished,report):
    if report['status'] not in OUTCOMES or finished<started:
        raise ValueError('invalid_attempt_outcome')
    con=sqlite3.connect(ledger,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        cur=con.execute("""UPDATE bstats_attempt_history SET finished_at=?,outcome=?,http_status=?,inserted=?
            WHERE started_at=? AND outcome='pending'""",
            (finished.isoformat(),report['status'],report.get('httpStatus'),report['inserted'],started.isoformat()))
        if cur.rowcount!=1:raise ValueError('missing_pending_attempt')
        con.commit()
    finally:con.close()

def reserve(ledger,now,kind=None):
    con=sqlite3.connect(ledger,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        con.execute('CREATE TABLE IF NOT EXISTS bstats_request_guard (id INTEGER PRIMARY KEY CHECK(id=1), last_attempt TEXT NOT NULL)')
        provider_guard(con)
        blocked=con.execute('SELECT reason,until_at FROM bstats_provider_guard WHERE id=1').fetchone()
        if blocked:
            if blocked[1] is None:
                con.rollback();return 'provider_review_required'
            until=dt.datetime.fromisoformat(blocked[1])
            if until.tzinfo is None:raise ValueError('invalid_guard_clock')
            if now<until:
                con.rollback();return 'provider_cooldown'
        attempt_table(con)
        if con.execute("SELECT 1 FROM bstats_attempt_history WHERE outcome='pending' LIMIT 1").fetchone():
            con.rollback();return 'attempt_review_required'
        if kind is not None and kind not in ('ranking','tournaments','matches'):
            raise ValueError('invalid_attempt_kind')
        old=con.execute('SELECT last_attempt FROM bstats_request_guard WHERE id=1').fetchone()
        if old:
            previous=dt.datetime.fromisoformat(old[0])
            if previous.tzinfo is None or previous>now:raise ValueError('invalid_guard_clock')
            if now-previous<INTERVAL:
                con.rollback();return 'not_due'
        con.execute('INSERT OR REPLACE INTO bstats_request_guard VALUES(1,?)',(now.isoformat(),))
        if kind is not None:
            con.execute("INSERT INTO bstats_attempt_history VALUES(?,?,NULL,'pending',NULL,0)",(now.isoformat(),kind))
        con.commit()
        return 'reserved'
    finally:con.close()

def collect(db,ledger,kind,*,tournament=None,live=False,permission_confirmed=False,now=None,opener=None):
    url=source_url(kind,tournament)
    fixed_clock=now is not None
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('invalid_time')
    now=now.astimezone(UTC)
    report=dict(kind=kind,requestsAttempted=0,inserted=0,publicationEnabled=False,officialDataImported=False,
                automaticRequestsEnabled=False,minimumIntervalSeconds=int(INTERVAL.total_seconds()))
    if not live:return dict(report,status='dry_run_ready')
    if not permission_confirmed:return dict(report,status='permission_confirmation_required')
    db,ledger=map(P['private_path'],(db,ledger))
    if db==ledger or (db.exists() and ledger.exists() and db.samefile(ledger)) or not db.parent.is_dir() or not ledger.parent.is_dir():
        raise ValueError('distinct_private_paths_required')
    reservation=reserve(ledger,now,kind)
    if reservation!='reserved':return dict(report,status=reservation)
    report['requestsAttempted']=1
    def done(status,**fields):
        result=dict(report,status=status,**fields)
        if status=='guard_write_failed':
            return dict(result,outcomeRecorded=False)
        try:
            finish_attempt(ledger,now,now if fixed_clock else dt.datetime.now(UTC),result)
        except (OSError,ValueError,sqlite3.Error):
            return dict(result,status='attempt_outcome_write_failed',outcomeRecorded=False)
        return dict(result,outcomeRecorded=True)
    request=urllib.request.Request(url,headers={'User-Agent':'Rallybook-Authorized-Private-Research/1.0','Accept':'text/html'})
    opener=opener or urllib.request.build_opener(NoRedirect()).open
    try:
        with opener(request,timeout=25) as response:
            if response.geturl()!=url or response.status!=200:return done('unexpected_response')
            if response.headers.get_content_type()!='text/html':return done('unexpected_content_type')
            raw=response.read(P['LIMIT']+1)
            if len(raw)>P['LIMIT']:return done('response_too_large')
    except urllib.error.HTTPError as exc:
        retry=exc.headers.get('Retry-After') if exc.headers is not None else None
        if exc.code in (401,403,429) or (exc.code==503 and retry is not None):
            try:
                record_restriction(ledger,exc.code,retry,now if fixed_clock else dt.datetime.now(UTC))
            except (OSError,ValueError,sqlite3.Error):
                return done('guard_write_failed',httpStatus=exc.code)
            return done('access_or_rate_limited',httpStatus=exc.code)
        return done('http_error',httpStatus=exc.code)
    except (OSError,ValueError):
        return done('request_failed')
    try:
        # Timestamp reflects actual capture completion, never publication time.
        observed=now if fixed_clock else dt.datetime.now(UTC)
        saved=H['ingest'](db,raw.decode('utf-8-sig'),kind,url,observed,observed)
        report.update(inserted=saved['inserted'],archiveStatus=saved['status'],
                      candidateRows=saved['candidateRows'],rejectedRows=saved['rejectedRows'])
        return done('private_capture_complete' if saved['status'] in ('staged_private_candidates','already_staged') else 'no_usable_capture')
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return done('capture_or_archive_failed')

def self_test():
    from email.message import Message
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    html=b'<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Synthetic A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    calls=[]
    class Response:
        status=200
        def __init__(self,url,body):
            self.url=url;self.body=body;self.headers=Message();self.headers['Content-Type']='text/html'
        def geturl(self):return self.url
        def read(self,n):return self.body[:n]
        def __enter__(self):return self
        def __exit__(self,*args):pass
    def fake(request,timeout):
        calls.append(request.full_url)
        assert timeout==25
        return Response(request.full_url,html)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        assert collect(db,ledger,'ranking',now=now,opener=fake)['status']=='dry_run_ready'
        assert collect(db,ledger,'ranking',live=True,now=now,opener=fake)['status']=='permission_confirmation_required'
        assert not calls and not db.exists() and not ledger.exists()
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['status']=='private_capture_complete' and r['inserted']==1 and len(calls)==1
        r=collect(db,ledger,'tournaments',live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['status']=='not_due' and len(calls)==1
        before=db.read_bytes()
        def blocked(request,timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url,429,'limited',None,None)
        later=now+INTERVAL
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later,opener=blocked)
        assert r['status']=='access_or_rate_limited' and r['requestsAttempted']==1
        assert collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later,opener=fake)['status']=='provider_cooldown'
        assert db.read_bytes()==before and len(calls)==2
        def redirect(request,timeout):return Response('https://example.invalid/',html)
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later+dt.timedelta(hours=6),opener=redirect)
        assert r['status']=='unexpected_response' and db.read_bytes()==before
        assert 'Synthetic A' not in json.dumps(r)
        assert retry_deadline('28800',now)==now+dt.timedelta(hours=8)
        assert retry_deadline('120',now)==now+dt.timedelta(hours=6)
        assert retry_deadline('Tue, 08 Dec 2026 10:00:00 GMT',now)==now+dt.timedelta(hours=10)
        assert retry_deadline('99999999999999999999',now) is None
        def denied(request,timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url,403,'denied',None,None)
        t=later+dt.timedelta(hours=7)
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=t,opener=denied)
        assert r['status']=='access_or_rate_limited'
        n=len(calls)
        r=collect(db,ledger,'tournaments',live=True,permission_confirmed=True,now=t+dt.timedelta(days=30),opener=fake)
        assert r['status']=='provider_review_required' and r['requestsAttempted']==0 and len(calls)==n
        assert db.read_bytes()==before
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        def retry_after(request,timeout):
            headers=Message();headers['Retry-After']='28800'
            raise urllib.error.HTTPError(request.full_url,429,'limited',headers,None)
        assert collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=now,opener=retry_after)['status']=='access_or_rate_limited'
        assert collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=now+dt.timedelta(hours=7),opener=fake)['status']=='provider_cooldown'
        assert collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=now+dt.timedelta(hours=8),opener=fake)['status']=='private_capture_complete'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['outcomeRecorded'] and r['inserted']==1
        with sqlite3.connect(ledger) as con:
            assert con.execute('SELECT kind,outcome,inserted FROM bstats_attempt_history').fetchall()==[('ranking','private_capture_complete',1)]
        later=now+INTERVAL
        assert reserve(ledger,later,'matches')=='reserved'
        n=len(calls)
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later+dt.timedelta(days=30),opener=fake)
        assert r['status']=='attempt_review_required' and r['requestsAttempted']==0 and len(calls)==n
        with sqlite3.connect(ledger) as con:
            assert con.execute("SELECT COUNT(*) FROM bstats_attempt_history WHERE outcome='pending'").fetchone()[0]==1
    print('PASS: explicit permission, one request, durable interval, private archive retention, redirect rejection')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--ledger',required=True)
    p.add_argument('--kind',choices=('ranking','tournaments','matches'),required=True)
    p.add_argument('--tournament-id')
    p.add_argument('--live',action='store_true')
    p.add_argument('--permission-confirmed',action='store_true',help='Confirm operator has source permission for automated collection and private retention')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        r=collect(a.db,a.ledger,a.kind,tournament=a.tournament_id,live=a.live,permission_confirmed=a.permission_confirmed)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('dry_run_ready','not_due','private_capture_complete') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private source capture unavailable; inspect local guard before retry')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
