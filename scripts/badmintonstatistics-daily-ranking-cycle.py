"""Opt-in private daily reference refresh with guarded weekly source acquisition."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
from email.message import Message

ROOT=pathlib.Path(__file__).resolve().parent
W=runpy.run_path(str(ROOT/'badmintonstatistics-weekly-ranking-cycle.py'))
S=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-store.py'))
P=W['P']
UTC=dt.timezone.utc
BKK=S['O']['BKK']

def distinct(paths):
    for i,x in enumerate(paths):
        for y in paths[:i]:
            if x==y or (x.exists() and y.exists() and x.samefile(y)):
                raise ValueError('distinct_paths_required')

def cycle(db,ledger,destination,board,mapping,day,*,live=False,permission_confirmed=False,now=None,opener=None):
    clock=now or dt.datetime.now(UTC)
    if clock.tzinfo is None or clock.utcoffset() is None or type(day) is not dt.date:
        raise ValueError('invalid_clock_or_day')
    db,ledger,destination=map(P['private_path'],(db,ledger,destination))
    distinct([db,ledger,destination])
    if not all(p.parent.is_dir() for p in (db,ledger,destination)):raise ValueError('private_parent_required')
    date=day.isoformat()
    if not isinstance(board,dict) or board.get('sport')!='badminton' or board.get('date')!=date or not isinstance(board.get('matches'),list):
        raise ValueError('invalid_board')
    if not isinstance(mapping,dict) or mapping.get('date')!=date or mapping.get('profile')!='reviewed-bstats-member-map-v1' or not isinstance(mapping.get('fixtures'),list):
        raise ValueError('invalid_mapping')
    seen=set()
    for row in board['matches']:
        if not isinstance(row,dict) or row.get('date')!=date or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in seen:
            raise ValueError('invalid_board_row')
        seen.add(row['id'])
    for f in mapping['fixtures']:
        if not isinstance(f,dict) or not isinstance(f.get('fixtureId'),str) or not f['fixtureId']:
            raise ValueError('invalid_mapping_row')
    # Use the existing weekly guard only for today's/future board; historical
    # fixtures cannot benefit from a capture made today.
    permitted=live and permission_confirmed
    historical=day<clock.astimezone(BKK).date()
    report=dict(date=date,status='dry_run_ready',rankingCycle=None,referenceStore=None,
                referencePreview=None,requestsAttempted=0,publicationEnabled=False,
                officialRankingVerified=False,automaticScheduleEnabled=False)
    ranking=W['cycle'](db,ledger,dict(profile=mapping['profile'],fixtures=[]),
        live=permitted and not historical,permission_confirmed=permission_confirmed,now=now,opener=opener)
    report['rankingCycle']=ranking
    report['requestsAttempted']=ranking['requestsAttempted']
    checked=now or dt.datetime.now(UTC)
    if live and not permission_confirmed:
        report['status']='permission_confirmation_required'
    elif not db.exists():
        report['status']='ranking_archive_unavailable' if live else 'dry_run_ready'
    elif permitted:
        try:
            report['referenceStore']=S['refresh'](db,destination,board,mapping,day,checked)
            report['status']='private_daily_reference_refreshed'
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            report['status']='reference_store_failed'
    elif not live and db.exists():
        report['referencePreview']=S['O']['project'](db,board,mapping,day,checked)
    report['historicalNetworkRefreshSkipped']=historical
    # A successful private projection must not conceal a failed provider call.
    report['providerRefreshFailed']=ranking['status']=='ranking_refresh_stopped'
    if report['providerRefreshFailed'] and report['status']=='private_daily_reference_refreshed':
        report['status']='private_reference_refreshed_provider_failed'
    return report

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    fixture=dict(fixtureId=row['id'],discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],
        kickoff=row['start'],binding={k:row[k] for k in S['O']['FIELDS']})
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    mapping=dict(profile='reviewed-bstats-member-map-v1',date=day.isoformat(),fixtures=[fixture])
    html=b'<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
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
        db,ledger,dest=[pathlib.Path(td)/n for n in ('archive.sqlite','ledger.sqlite','reference.sqlite')]
        args=(db,ledger,dest,board,mapping,day)
        assert cycle(*args,now=now,opener=fake)['status']=='dry_run_ready'
        assert cycle(*args,live=True,now=now,opener=fake)['status']=='permission_confirmation_required'
        assert not calls and not any(p.exists() for p in (db,ledger,dest))
        r=cycle(*args,live=True,permission_confirmed=True,now=now,opener=fake)
        assert r['status']=='private_daily_reference_refreshed' and r['requestsAttempted']==1
        assert r['referenceStore']['storedCandidateCells']==2
        before=[p.read_bytes() for p in (db,ledger,dest)]
        r=cycle(*args,now=now,opener=fake)
        assert r['referencePreview']['columns']['referenceRankA']['fillable']==1
        assert [p.read_bytes() for p in (db,ledger,dest)]==before
        later=now+dt.timedelta(minutes=5)
        r=cycle(*args,live=True,permission_confirmed=True,now=later,opener=fake)
        assert r['requestsAttempted']==0 and len(calls)==1 and r['referenceStore']['storedCandidateCells']==2
        old=now+dt.timedelta(days=8)
        r=cycle(*args,live=True,permission_confirmed=True,now=old,opener=fake)
        assert r['historicalNetworkRefreshSkipped'] and r['requestsAttempted']==0 and len(calls)==1
        assert r['referenceStore']['storedCandidateCells']==2
        assert db.read_bytes()==before[0] and ledger.read_bytes()==before[1]
        try:cycle(db,ledger,db,board,mapping,day,now=now)
        except ValueError:pass
        else:raise AssertionError('path collision accepted')
    print('PASS: guarded source acquisition, private daily projection, historical no-fetch, dry-run preservation')

def main():
    p=argparse.ArgumentParser()
    for key in ('db','ledger','reference-db','board','fixture-map'):p.add_argument('--'+key,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--permission-confirmed',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=[P['private_path'](a.db),P['private_path'](a.ledger),P['private_path'](a.reference_db),
               pathlib.Path(a.board).resolve(),P['private_path'](a.fixture_map)]
        distinct(paths)
        with paths[4].open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        r=cycle(*paths[:3],S['O']['Q']['read'](paths[3]),json.loads(raw),a.date,
            live=a.live,permission_confirmed=a.permission_confirmed)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status'] in ('dry_run_ready','private_daily_reference_refreshed') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private daily ranking cycle unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
