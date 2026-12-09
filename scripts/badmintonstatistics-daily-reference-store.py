"""Authorized private daily reference candidate sidecar; no public board writes."""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
O=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-overlay.py'))
P=O['P']
UTC=dt.timezone.utc
PROFILE='bstats-daily-reference-v1'

def encode(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def digest(value):
    return hashlib.sha256(encode(value).encode('utf-8')).hexdigest()

def refresh(source,destination,board,mapping,day,now=None):
    now=now or dt.datetime.now(UTC)
    source,destination=map(P['private_path'],(source,destination))
    if source==destination or (destination.exists() and source.samefile(destination)):
        raise ValueError('distinct_private_paths_required')
    if not destination.parent.is_dir():raise ValueError('private_parent_required')
    records=[]
    report=O['project'](source,board,mapping,day,now,collect=records)
    expected=sum(m.get('fillable',0) for m in report['columns'].values())
    if expected!=sum(sum(k in r for k in ('referenceRank','referencePoints')) for r in records):
        raise ValueError('candidate_count_mismatch')
    date=day.isoformat()
    stamp=now.astimezone(UTC).isoformat(timespec='microseconds')
    fingerprint=digest(board)
    map_fingerprint=digest(mapping)
    con=sqlite3.connect(destination,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        names={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view','trigger') AND name NOT LIKE 'sqlite_%'")}
        if names and names!={'reference_runs','reference_candidates'}:raise ValueError('unexpected_sidecar_schema')
        con.execute("""CREATE TABLE IF NOT EXISTS reference_runs(
            date TEXT PRIMARY KEY,profile TEXT NOT NULL,evaluated_at TEXT NOT NULL,
            board_digest TEXT NOT NULL,map_digest TEXT NOT NULL,candidate_count INTEGER NOT NULL,
            cell_count INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS reference_candidates(
            date TEXT NOT NULL,fixture_id TEXT NOT NULL,side TEXT NOT NULL,payload TEXT NOT NULL,
            PRIMARY KEY(date,fixture_id,side))""")
        for table,columns,pk in (
            ('reference_runs',('date','profile','evaluated_at','board_digest','map_digest','candidate_count','cell_count'),('date',)),
            ('reference_candidates',('date','fixture_id','side','payload'),('date','fixture_id','side'))):
            info=con.execute('PRAGMA table_info('+table+')').fetchall()
            actual_pk=tuple(r[1] for r in sorted((r for r in info if r[5]),key=lambda r:r[5]))
            if tuple(r[1] for r in info)!=columns or actual_pk!=pk:raise ValueError('unexpected_sidecar_schema')
        old=con.execute('SELECT profile,evaluated_at FROM reference_runs WHERE date=?',(date,)).fetchone()
        if old and (old[0]!=PROFILE or old[1]>stamp):raise ValueError('incompatible_or_older_refresh')
        previous=con.execute('SELECT COUNT(*) FROM reference_candidates WHERE date=?',(date,)).fetchone()[0]
        con.execute('DELETE FROM reference_candidates WHERE date=?',(date,))
        con.executemany('INSERT INTO reference_candidates VALUES(?,?,?,?)',
            [(date,r['fixtureId'],r['side'],encode(r)) for r in records])
        con.execute('INSERT OR REPLACE INTO reference_runs VALUES(?,?,?,?,?,?,?)',
            (date,PROFILE,stamp,fingerprint,map_fingerprint,len(records),expected))
        con.commit()
        return dict(status='private_daily_reference_refreshed',date=date,evaluatedAt=stamp,
                    profile=PROFILE,previousCandidateSides=previous,storedCandidateSides=len(records),
                    storedCandidateCells=expected,columns={k:dict(v,fillablePct=round(100*v.get('fillable',0)/v['eligible'],2) if v.get('eligible') else None) for k,v in report['columns'].items()},
                    fixtureRows=report['fixtureRows'],fixtureBlockers=report['fixtureBlockers'],
                    requestsAttempted=0,sourceWrites=0,publicationEnabled=False,
                    officialRankingVerified=False,requiresRevalidationAfterInputChange=True)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.astimezone(O['BKK']).date()
    row=dict(id='fixture-test',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    fixture=dict(fixtureId=row['id'],discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],
        kickoff=row['start'],binding={k:row[k] for k in O['FIELDS']})
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    mapping=dict(profile='reviewed-bstats-member-map-v1',date=day.isoformat(),fixtures=[fixture])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr><tr><td><a href="/Player?playerid=202">Test B</a></td><td>2</td><td>MS</td><td>0</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        source=pathlib.Path(td)/'archive.sqlite'
        dest=pathlib.Path(td)/'reference.sqlite'
        O['A']['H']['ingest'](source,html,'ranking',P['BASE']+'Rankings',now,now)
        before=source.read_bytes()
        original=encode(board)
        r=refresh(source,dest,board,mapping,day,now)
        assert r['storedCandidateSides']==2 and r['storedCandidateCells']==4
        assert r['columns']['referenceRankA']['fillablePct']==100
        assert source.read_bytes()==before and encode(board)==original
        with sqlite3.connect(dest) as c:
            stored=[json.loads(v[0]) for v in c.execute('SELECT payload FROM reference_candidates ORDER BY side')]
            assert stored[1]['referencePoints']==0
            assert all(not x['officialRankingVerified'] for x in stored)
            assert c.execute('SELECT board_digest,map_digest FROM reference_runs').fetchone()==(digest(board),digest(mapping))
        assert refresh(source,dest,board,mapping,day,now)['storedCandidateSides']==2
        changed=dict(board,matches=[dict(row,bId='changed')])
        later=now+dt.timedelta(minutes=1)
        r=refresh(source,dest,changed,mapping,day,later)
        assert r['previousCandidateSides']==2 and r['storedCandidateSides']==0
        assert r['fixtureBlockers']=={'binding_mismatch':1}
        with sqlite3.connect(dest) as c:assert c.execute('SELECT COUNT(*) FROM reference_candidates').fetchone()[0]==0
        try:refresh(source,dest,board,mapping,day,now)
        except ValueError:pass
        else:raise AssertionError('older refresh accepted')
        try:refresh(source,source,board,mapping,day,later)
        except ValueError:pass
        else:raise AssertionError('source collision accepted')
        assert source.read_bytes()==before and 'fixture-test' not in encode(r)
    print('PASS: private daily A/B candidate storage, zero points, input fingerprints, stale removal and source protection')

def main():
    p=argparse.ArgumentParser()
    for key in ('db','reference-db','board','fixture-map'):p.add_argument('--'+key,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        paths=[P['private_path'](a.db),P['private_path'](a.reference_db),pathlib.Path(a.board).resolve(),P['private_path'](a.fixture_map)]
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x==y or (x.exists() and y.exists() and x.samefile(y)):raise ValueError('distinct_paths_required')
        with paths[3].open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        print(encode(refresh(paths[0],paths[1],O['Q']['read'](paths[2]),json.loads(raw),a.date)))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private daily reference storage unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
