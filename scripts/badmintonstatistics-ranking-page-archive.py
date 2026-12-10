"""Private historical ranking page storage, separate from current-ranking archive."""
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
def encode(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def archive(db,html,now=None):
    now=now or dt.datetime.now(UTC)
    if now.utcoffset() is None:raise ValueError('invalid_clock')
    db=P['private_path'](db)
    report,rows=P['preview'](html,'ranking',P['BASE']+'Rankings')
    scope=report.get('rankingPageScope')
    if scope is None or not rows or report['rejectedRows'] or dt.date.fromisoformat(scope['rankingPeriod'])>now.date():raise ValueError('invalid_scoped_page')
    ids=set()
    for row in rows:
        ident=tuple(sorted(row['sourceMemberIds']))
        if ident in ids:raise ValueError('duplicate_identity')
        ids.add(ident)
    digest=hashlib.sha256(encode([scope,rows]).encode()).hexdigest()
    con=sqlite3.connect(db,timeout=10)
    try:
        con.execute('BEGIN IMMEDIATE')
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and tables!={'ranking_pages','ranking_page_rows'}:raise ValueError('separate_page_archive_required')
        con.execute("""CREATE TABLE IF NOT EXISTS ranking_pages(
            digest TEXT PRIMARY KEY, imported_at TEXT NOT NULL, scope TEXT NOT NULL, row_count INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS ranking_page_rows(
            digest TEXT NOT NULL, ordinal INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(digest,ordinal))""")
        old=con.execute('SELECT scope,row_count FROM ranking_pages WHERE digest=?',(digest,)).fetchone()
        if old:
            stored=[r[0] for r in con.execute('SELECT payload FROM ranking_page_rows WHERE digest=? ORDER BY ordinal',(digest,))]
            if old!=(encode(scope),len(rows)) or stored!=[encode(r) for r in rows]:raise ValueError('stored_page_mismatch')
            inserted=0
        else:
            if con.execute('SELECT 1 FROM ranking_page_rows WHERE digest=?',(digest,)).fetchone():raise ValueError('orphan_page_rows')
            con.execute('INSERT INTO ranking_pages VALUES(?,?,?,?)',(digest,now.astimezone(UTC).isoformat(),encode(scope),len(rows)))
            con.executemany('INSERT INTO ranking_page_rows VALUES(?,?,?)',[(digest,i,encode(r)) for i,r in enumerate(rows)])
            inserted=len(rows)
        con.commit()
        return dict(status='private_scoped_page_archived' if inserted else 'already_archived',scope=scope,
            inserted=inserted,rankRows=len(rows),captureTimeVerified=False,
            currentRankingEligible=False,officialRankingVerified=False,publicationEnabled=False,requestsAttempted=0)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,10,2,tzinfo=UTC)
    filters=''.join(f'<select id="{k}"><option selected="selected" value="{v}">{v}</option></select>' for k,v in (
        ('rankingPeriodType','unified'),('rankingPeriodsSelect','2025-05-05'),('categorySelect','MS'),('countrySelection','%'),('pageSizeSelect','25')))
    html=filters+'<input id="rankinglist_totalRows" value="1862"><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'pages.sqlite'
        r=archive(db,html,now)
        assert r['scope']['rankingPeriod']=='2025-05-05' and r['scope']['reportedTotalRows']==1862
        assert r['inserted']==1 and not r['currentRankingEligible']
        assert archive(db,html,now)['status']=='already_archived'
        history=runpy.run_path(str(ROOT/'badmintonstatistics-history.py'))
        live=pathlib.Path(td)/'current.sqlite'
        r=history['ingest'](live,html,'ranking',P['BASE']+'Rankings',now,now)
        assert r['status']=='scoped_ranking_page_requires_separate_archive' and not live.exists()
        for bad in (html.replace('<td>MS</td>','<td>WS</td>'),html.replace('2025-05-05','2027-05-05'),html.replace('selected="selected"','')):
            try:archive(db,bad,now)
            except ValueError:pass
            else:raise AssertionError('invalid page accepted')
    print('PASS: selected historical ranking scope, isolated page storage, duplicate and current snapshot guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--input',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        db,src=map(P['private_path'],(a.db,a.input))
        if db==src or (db.exists() and src.samefile(db)):raise ValueError('distinct_paths_required')
        with src.open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        print(json.dumps(archive(db,raw.decode('utf-8-sig')),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private scoped ranking page archive unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
