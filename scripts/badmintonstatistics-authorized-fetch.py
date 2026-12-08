"""Opt-in one-page collection on a private authorized host, never a crawler."""
import argparse
import datetime as dt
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

def reserve(ledger,now):
    con=sqlite3.connect(ledger,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        con.execute('CREATE TABLE IF NOT EXISTS bstats_request_guard (id INTEGER PRIMARY KEY CHECK(id=1), last_attempt TEXT NOT NULL)')
        old=con.execute('SELECT last_attempt FROM bstats_request_guard WHERE id=1').fetchone()
        if old:
            previous=dt.datetime.fromisoformat(old[0])
            if previous.tzinfo is None or previous>now:raise ValueError('invalid_guard_clock')
            if now-previous<INTERVAL:
                con.rollback();return False
        con.execute('INSERT OR REPLACE INTO bstats_request_guard VALUES(1,?)',(now.isoformat(),))
        con.commit()
        return True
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
    if not reserve(ledger,now):return dict(report,status='not_due')
    report['requestsAttempted']=1
    request=urllib.request.Request(url,headers={'User-Agent':'Rallybook-Authorized-Private-Research/1.0','Accept':'text/html'})
    opener=opener or urllib.request.build_opener(NoRedirect()).open
    try:
        with opener(request,timeout=25) as response:
            if response.geturl()!=url or response.status!=200:return dict(report,status='unexpected_response')
            if response.headers.get_content_type()!='text/html':return dict(report,status='unexpected_content_type')
            raw=response.read(P['LIMIT']+1)
            if len(raw)>P['LIMIT']:return dict(report,status='response_too_large')
    except urllib.error.HTTPError as exc:
        return dict(report,status='access_or_rate_limited' if exc.code in (401,403,429) else 'http_error',httpStatus=exc.code)
    except (OSError,ValueError):
        return dict(report,status='request_failed')
    try:
        # Timestamp reflects actual capture completion, never publication time.
        observed=now if fixed_clock else dt.datetime.now(UTC)
        saved=H['ingest'](db,raw.decode('utf-8-sig'),kind,url,observed,observed)
        report.update(inserted=saved['inserted'],archiveStatus=saved['status'],
                      candidateRows=saved['candidateRows'],rejectedRows=saved['rejectedRows'])
        return dict(report,status='private_capture_complete' if saved['status'] in ('staged_private_candidates','already_staged') else 'no_usable_capture')
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        return dict(report,status='capture_or_archive_failed')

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
        assert collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later,opener=fake)['status']=='not_due'
        assert db.read_bytes()==before and len(calls)==2
        def redirect(request,timeout):return Response('https://example.invalid/',html)
        r=collect(db,ledger,'ranking',live=True,permission_confirmed=True,now=later+INTERVAL,opener=redirect)
        assert r['status']=='unexpected_response' and db.read_bytes()==before
        assert 'Synthetic A' not in json.dumps(r)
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
