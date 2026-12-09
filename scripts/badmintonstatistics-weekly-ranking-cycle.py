"""Opt-in weekly reference ranking refresh and local A/B review; no scheduler."""
import argparse
import contextlib
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
import urllib.error
from email.message import Message

ROOT=pathlib.Path(__file__).resolve().parent
A=runpy.run_path(str(ROOT/'badmintonstatistics-ab-ranking-review.py'))
C=runpy.run_path(str(ROOT/'badmintonstatistics-collection-health.py'))
F=C['F']
P=F['P']
UTC=dt.timezone.utc
WEEK=dt.timedelta(days=7)

def cycle(db,ledger,fixtures,*,live=False,permission_confirmed=False,now=None,opener=None):
    clock=now or dt.datetime.now(UTC)
    if clock.tzinfo is None or clock.utcoffset() is None:raise ValueError('invalid_clock')
    db,ledger=map(P['private_path'],(db,ledger))
    if db==ledger or (db.exists() and ledger.exists() and db.samefile(ledger)):raise ValueError('distinct_paths_required')
    if not isinstance(fixtures,dict) or fixtures.get('profile')!='reviewed-bstats-member-map-v1' or not isinstance(fixtures.get('fixtures'),list):raise ValueError('invalid_fixture_map')
    health=C['health'](db,ledger,clock)
    rank=health['archive']['kinds']['ranking']
    guard=health['guard']
    observed=rank['newestObservation']
    last_attempt=None
    if ledger.exists():
        with contextlib.closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True,timeout=10)) as con:
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bstats_attempt_history'").fetchone():
                value=con.execute("SELECT MAX(started_at) FROM bstats_attempt_history WHERE kind='ranking'").fetchone()[0]
                if value:last_attempt=C['timestamp'](value,clock)
    fresh=observed is not None and clock-C['timestamp'](observed,clock)<WEEK
    attempt_recent=last_attempt is not None and clock-last_attempt<WEEK
    report=dict(status='dry_run_ready',rankingRefreshDue=not fresh and not attempt_recent,
                requestsAttempted=0,refresh=None,referenceReview=None,rankingObservedAt=observed,
                guardStatus=guard['status'],publicationEnabled=False,officialDataImported=False,
                automaticScheduleEnabled=False,weeklyAttemptIntervalDays=7)
    def local_review():
        if db.exists():
            report['referenceReview']=A['review'](db,fixtures,now or dt.datetime.now(UTC))
    if not live:
        local_review()
        return report
    if not permission_confirmed:
        report['status']='permission_confirmation_required'
    elif fresh:
        report['status']='ranking_observation_recent'
    elif attempt_recent:
        report['status']='weekly_attempt_not_due'
    elif guard['status'] not in ('eligible_by_local_guard','guard_not_initialized'):
        report['status']='collection_guard_active'
    else:
        result=F['collect'](db,ledger,'ranking',live=True,permission_confirmed=True,now=now,opener=opener)
        report['refresh']=result
        report['requestsAttempted']=result['requestsAttempted']
        report['status']='ranking_refresh_observed' if result['status']=='private_capture_complete' else 'ranking_refresh_stopped'
    local_review()
    return report

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    html=b'<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    fixtures=dict(profile='reviewed-bstats-member-map-v1',fixtures=[dict(fixtureId='fixture-test',discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],kickoff=(now+dt.timedelta(days=10)).isoformat())])
    calls=[]
    class Response:
        status=200
        def __init__(self,url):
            self.url=url;self.headers=Message();self.headers['Content-Type']='text/html'
        def geturl(self):return self.url
        def read(self,n):return html[:n]
        def __enter__(self):return self
        def __exit__(self,*args):pass
    def fake(req,timeout):
        calls.append(req.full_url)
        return Response(req.full_url)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite';ledger=pathlib.Path(td)/'guard.sqlite'
        assert cycle(db,ledger,fixtures,now=now,opener=fake)['rankingRefreshDue']
        assert cycle(db,ledger,fixtures,live=True,now=now,opener=fake)['status']=='permission_confirmation_required'
        assert not calls and not db.exists() and not ledger.exists()
        r=cycle(db,ledger,fixtures,live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['status']=='ranking_refresh_observed' and r['requestsAttempted']==1
        assert r['referenceReview']['fixtureCoverage']=={'one_side':1}
        before=(db.read_bytes(),ledger.read_bytes())
        r=cycle(db,ledger,fixtures,live=True,permission_confirmed=True,now=now+dt.timedelta(days=6),opener=fake)
        assert r['status']=='ranking_observation_recent' and len(calls)==1
        assert (db.read_bytes(),ledger.read_bytes())==before
        def blocked(req,timeout):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url,429,'limited',None,None)
        r=cycle(db,ledger,fixtures,live=True,permission_confirmed=True,now=now+WEEK,opener=blocked)
        assert r['status']=='ranking_refresh_stopped' and r['requestsAttempted']==1
        assert db.read_bytes()==before[0]
        r=cycle(db,ledger,fixtures,live=True,permission_confirmed=True,now=now+WEEK+dt.timedelta(days=1),opener=fake)
        assert r['status']=='weekly_attempt_not_due' and len(calls)==2
        assert r['referenceReview']['fixtureCoverage']=={'neither_side':1}
    print('PASS: weekly due checks, one authorized attempt, failed attempt cooldown and local A/B review')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--ledger',required=True)
    p.add_argument('--fixture-map',required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--permission-confirmed',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        path=P['private_path'](a.fixture_map)
        for other in map(P['private_path'],(a.db,a.ledger)):
            if path==other or (other.exists() and path.samefile(other)):raise ValueError('distinct_paths_required')
        with path.open('rb') as stream:raw=stream.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        report=cycle(a.db,a.ledger,json.loads(raw),live=a.live,permission_confirmed=a.permission_confirmed)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('dry_run_ready','ranking_refresh_observed','ranking_observation_recent','weekly_attempt_not_due') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private weekly ranking cycle unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
