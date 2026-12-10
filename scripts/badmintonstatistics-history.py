"""Append-only private candidate history from authorized BadmintonStatistics pages."""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
P=runpy.run_path(str(ROOT/'badmintonstatistics-preview.py'))
UTC=dt.timezone.utc

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'))

def scope(kind,source):
    if kind=='matches':
        return 'matches:'+P['source_id'](source,'/Tournament','tournamentid')
    return kind

def ingest(db,html,kind,source,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation_time')
    report,rows=P['preview'](html,kind,source)
    report.update(inserted=0,officialDataImported=False)
    # A filtered ranking page is not an all-category observation. In
    # particular a newly saved historical page must not acquire a current
    # rank merely from its capture timestamp. Use the separate page archive.
    if kind=='ranking' and report.get('rankingPageScope') is not None:
        return dict(report,status='scoped_ranking_page_requires_separate_archive')
    if not rows:return dict(report,status='no_usable_candidates')
    # Keep all observed match rows: no fabricated match ID or name-based merge.
    # Rank rows from the same snapshot must agree on exact category/member set.
    if kind=='ranking':
        grouped={};blocked=set()
        for r in rows:
            key=(r['category'],tuple(sorted(r['sourceMemberIds'])))
            if key in grouped and any(grouped[key][k]!=r[k] for k in ('rank','points','name')):
                blocked.add(key)
            else:grouped[key]=r
        rows=[r for k,r in sorted(grouped.items()) if k not in blocked]
        report['conflictingRankIdentities']=len(blocked)
        report['storedCategoryCounts']={c:sum(r['category']==c for r in rows) for c in sorted(P['CATEGORIES'])}
        if not rows:return dict(report,status='no_usable_candidates')
    stamp=observed.astimezone(UTC).isoformat(timespec='microseconds')
    key=(scope(kind,source),stamp)
    encoded=[canonical(r) for r in rows]
    digest=hashlib.sha256(canonical([report,encoded]).encode()).hexdigest()
    con=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        con.execute('BEGIN IMMEDIATE')
        con.execute("""CREATE TABLE IF NOT EXISTS bstats_snapshots(
            scope TEXT NOT NULL, observed_at TEXT NOT NULL, kind TEXT NOT NULL,
            digest TEXT NOT NULL, row_count INTEGER NOT NULL,
            PRIMARY KEY(scope,observed_at))""")
        con.execute("""CREATE TABLE IF NOT EXISTS bstats_candidates(
            scope TEXT NOT NULL, observed_at TEXT NOT NULL, ordinal INTEGER NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY(scope,observed_at,ordinal))""")
        old=con.execute('SELECT digest FROM bstats_snapshots WHERE scope=? AND observed_at=?',key).fetchone()
        if old:
            con.rollback()
            return dict(report,status='already_staged' if old[0]==digest else 'conflicting_snapshot')
        con.execute('INSERT INTO bstats_snapshots VALUES(?,?,?,?,?)',(*key,kind,digest,len(rows)))
        con.executemany('INSERT INTO bstats_candidates VALUES(?,?,?,?)',[(*key,i,v) for i,v in enumerate(encoded)])
        con.commit()
        return dict(report,status='staged_private_candidates',inserted=len(rows))
    finally:con.close()

def health(db,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('invalid_time')
    path=pathlib.Path(db).resolve()
    con=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.row_count!=(
            SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope
            AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE NOT EXISTS(
            SELECT 1 FROM bstats_snapshots s WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_candidates')
        result={k:dict(snapshots=0,historyRows=0,latestRows=0,scopes=0,newestObservation=None) for k in ('ranking','tournaments','matches')}
        latest={}
        for s,t,kind,n in con.execute('SELECT scope,observed_at,kind,row_count FROM bstats_snapshots ORDER BY observed_at'):
            observed=dt.datetime.fromisoformat(t)
            if observed.tzinfo is None or observed>now or kind not in result or n<1:raise ValueError('invalid_snapshot')
            item=result[kind];item['snapshots']+=1;item['historyRows']+=n
            item['newestObservation']=t
            latest[s]=(t,kind,n)
        catalog=set();match_scopes=set()
        for s,(t,k,n) in latest.items():
            result[k]['scopes']+=1;result[k]['latestRows']+=n
            if k=='tournaments':
                for (payload,) in con.execute('SELECT payload FROM bstats_candidates WHERE scope=? AND observed_at=?',(s,t)):
                    catalog.add(json.loads(payload)['tournamentSourceId'])
            elif k=='matches':match_scopes.add(s.removeprefix('matches:'))
        return dict(status='private_archive_observed',kinds=result,catalogNativeIds=len(catalog),
                    catalogWithMatchSnapshots=len(catalog&match_scopes),
                    matchScopesOutsideLatestCatalog=len(match_scopes-catalog),
                    catalogScopeCoveragePct=round(100*len(catalog&match_scopes)/len(catalog),2) if catalog else None,
                    officialRankingVerified=False,matchDateVerified=False,worldwideCoveragePct=None,
                    publicationEnabled=False,requestsAttempted=0)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    url=P['BASE']+'Rankings'
    header='<tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'
    def rank(points):
        return f'<tr><td><a href="/Player?playerid=101">Synthetic A</a></td><td>1</td><td>MS</td><td>{points}</td></tr>'
    board=lambda rows:'<table>'+header+rows+'</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        first=ingest(db,board(rank(100)),'ranking',url,now,now)
        assert first['inserted']==1
        assert ingest(db,board(rank(100)),'ranking',url,now,now)['status']=='already_staged'
        assert ingest(db,board(rank(101)),'ranking',url,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(days=7)
        assert ingest(db,board(rank(100)+rank(101)),'ranking',url,later,later)['status']=='no_usable_candidates'
        assert ingest(db,board(rank(200)),'ranking',url,later,later)['inserted']==1
        tournament='<table><tr><th>Tournament</th><th>Dates</th><th>Place</th><th>Grade</th></tr><tr><td><a href="/Tournament?tournamentid=ABC">Synthetic Open</a></td><td>1/5/2026-3/5/2026</td><td>Test</td><td>Grade</td></tr></table>'
        assert ingest(db,tournament,'tournaments',P['BASE']+'Tournament',now,now)['inserted']==1
        match='<table><tr>'+''.join('<th>'+v+'</th>' for v in P['MATCH_HEADER'])+'</tr><tr><td>MS</td></tr><tr><td>Final</td><td>-</td><td><a href="/Player?playerid=101">Synthetic A</a></td><td>21-19 / 21-18</td><td><a href="/Player?playerid=202">Synthetic B</a></td><td>-</td><td>45</td></tr></table>'
        assert ingest(db,match,'matches',P['BASE']+'Tournament?tournamentid=ABC',now,now)['inserted']==1
        before=db.read_bytes()
        r=health(db,later)
        assert r['kinds']['ranking']['historyRows']==2 and r['kinds']['ranking']['latestRows']==1
        assert r['catalogScopeCoveragePct']==100 and not r['officialRankingVerified']
        assert 'Synthetic' not in canonical(r) and db.read_bytes()==before
        with sqlite3.connect(db) as con:con.execute('UPDATE bstats_snapshots SET row_count=999')
        try:health(db,later)
        except ValueError:pass
        else:raise AssertionError('corrupt archive accepted')
    print('PASS: append-only candidate history, rank conflict quarantine, exact catalog scope audit, no writes during health')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--input')
    p.add_argument('--kind',choices=('ranking','matches','tournaments'))
    p.add_argument('--source')
    p.add_argument('--observed-at')
    p.add_argument('--health',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        db=P['private_path'](a.db)
        if a.health:
            if any((a.input,a.kind,a.source,a.observed_at)):raise ValueError('health_only')
            report=health(db)
        else:
            if not all((a.input,a.kind,a.source,a.observed_at)):raise ValueError('required_input')
            src=P['private_path'](a.input)
            if src==db or (db.exists() and src.samefile(db)):raise ValueError('distinct_paths_required')
            with src.open('rb') as f:raw=f.read(P['LIMIT']+1)
            if len(raw)>P['LIMIT']:raise ValueError('size_limit')
            report=ingest(db,raw.decode('utf-8-sig'),a.kind,a.source,dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
        print(canonical(report))
        return 0 if report['status'] in ('private_archive_observed','staged_private_candidates','already_staged') else 1
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,OverflowError):
        print('Private source archive unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
