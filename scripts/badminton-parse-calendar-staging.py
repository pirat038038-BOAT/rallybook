"""Private offline Parse tournament observation archive; no network or publication."""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/badminton-parse-calendar-probe.py'))
UTC=dt.timezone.utc

def private_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:
        raise ValueError('private_path_outside_checkout_required')
    return p

def ingest(db,payload,year,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation_time')
    if type(year) is not int or not 1900<=year<=now.year+1:
        raise ValueError('invalid_year')
    summary,rows=P['inspect'](payload,year,include_candidates=True)
    report=dict(summary,year=year,requestsAttempted=0,publicationEnabled=False,
                officialDataImported=False,source='Parse BWF calendar candidate')
    if not rows:
        return dict(report,status='no_usable_candidates',inserted=0)
    # Record separate observations; never update the earlier source evidence.
    checked=observed.astimezone(UTC).isoformat()
    rows.sort(key=lambda r:(r['tournamentId'],r['tournamentCode']))
    canonical=json.dumps({'year':year,'summary':summary,'rows':rows},sort_keys=True,separators=(',',':'),ensure_ascii=False)
    digest=hashlib.sha256(canonical.encode('utf-8')).hexdigest()
    conn=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("CREATE TABLE IF NOT EXISTS calendar_snapshots (year INTEGER NOT NULL, observed_at TEXT NOT NULL, digest TEXT NOT NULL, complete INTEGER NOT NULL, received INTEGER NOT NULL, PRIMARY KEY(year,observed_at))")
        conn.execute("CREATE TABLE IF NOT EXISTS calendar_candidates (year INTEGER NOT NULL, observed_at TEXT NOT NULL, tournament_id INTEGER NOT NULL, tournament_code TEXT NOT NULL, name TEXT NOT NULL, start_date TEXT, end_date TEXT, PRIMARY KEY(year,observed_at,tournament_id), UNIQUE(year,observed_at,tournament_code))")
        previous=conn.execute('SELECT digest FROM calendar_snapshots WHERE year=? AND observed_at=?',(year,checked)).fetchone()
        if previous:
            conn.rollback()
            return dict(report,status='already_staged' if previous[0]==digest else 'conflicting_snapshot',inserted=0)
        # A later partial board cannot erase earlier rows; compare against
        # the latest earlier observation, without inventing missing dates.
        earlier=conn.execute('SELECT MAX(observed_at) FROM calendar_snapshots WHERE year=? AND observed_at<?',(year,checked)).fetchone()[0]
        old={r[0]:r[1:] for r in conn.execute('SELECT tournament_id,tournament_code,name,start_date,end_date FROM calendar_candidates WHERE year=? AND observed_at=?',(year,earlier))} if earlier else {}
        changes=0
        for r in rows:
            if r['tournamentId'] in old and old[r['tournamentId']]!=(r['tournamentCode'],r['name'],r['startDate'],r['endDate']):
                changes+=1
        conn.execute('INSERT INTO calendar_snapshots VALUES(?,?,?,?,?)',(year,checked,digest,int(summary['structurallyComplete']),summary['received']))
        conn.executemany('INSERT INTO calendar_candidates VALUES(?,?,?,?,?,?,?)',[(year,checked,r['tournamentId'],r['tournamentCode'],r['name'],r['startDate'],r['endDate']) for r in rows])
        conn.commit()
        return dict(report,status='staged_private_candidates',inserted=len(rows),changedPreviouslyObservedRows=changes,
                    previouslyObservedRowsNotInResponse=len(set(old)-{r['tournamentId'] for r in rows}))
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    row=dict(tournament_id=1,tournament_code='00000000-0000-4000-8000-000000000001',tournament_name='Synthetic Open',date_start='2026-12-01',date_end='2026-12-05')
    second=dict(row,tournament_id=2,tournament_code='00000000-0000-4000-8000-000000000002')
    def board(rows,total=None):
        return dict(status='success',data=dict(year=2026,tournaments=rows,total_tournaments=len(rows) if total is None else total))
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'staging.sqlite'
        r=ingest(db,board([row,second]),2026,now,now)
        assert r['inserted']==2 and r['requestsAttempted']==0
        assert 'Synthetic Open' not in json.dumps(r)
        assert ingest(db,board([second,row]),2026,now,now)['status']=='already_staged'
        assert ingest(db,board([row]),2026,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(days=1)
        r=ingest(db,board([dict(row,date_end=None)],2),2026,later,later)
        assert r['inserted']==1 and not r['structurallyComplete']
        assert r['changedPreviouslyObservedRows']==1 and r['previouslyObservedRowsNotInResponse']==1
        assert ingest(db,board([row,row]),2026,later,later)['status']=='no_usable_candidates'
        with sqlite3.connect(db) as conn:
            assert conn.execute('SELECT COUNT(*) FROM calendar_candidates').fetchone()[0]==3
            assert conn.execute('SELECT end_date FROM calendar_candidates WHERE tournament_id=1 AND observed_at=?',(now.isoformat(),)).fetchone()[0]=='2026-12-05'
    print('PASS: private append-only tournament observations, deduplication and partial retention')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--db',required=True)
    p.add_argument('--year',required=True,type=int)
    p.add_argument('--observed-at',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        source=private_path(a.input)
        db=private_path(a.db)
        if source==db or (db.exists() and source.samefile(db)):
            raise ValueError('distinct_input_and_database_required')
        with source.open('rb') as f:
            raw=f.read(P['MAX_BYTES']+1)
        if len(raw)>P['MAX_BYTES']:
            raise ValueError('input_too_large')
        report=ingest(db,json.loads(raw),a.year,dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('staged_private_candidates','already_staged') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private staging input or database invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
