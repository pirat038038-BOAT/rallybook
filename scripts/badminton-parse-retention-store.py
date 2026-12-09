"""Explicit opt-in private retention candidate sidecar; original archive remains read-only."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
R=runpy.run_path(str(ROOT/'badminton-parse-retained-fields.py'))
S=R['S']
UTC=dt.timezone.utc
PROFILE='parse-retention-v1'

def refresh(source,destination,target,now=None):
    now=now or dt.datetime.now(UTC)
    source,destination=map(S['private_path'],(source,destination))
    if source==destination or (destination.exists() and source.samefile(destination)):
        raise ValueError('distinct_private_paths_required')
    if not destination.parent.is_dir():raise ValueError('private_parent_required')
    records=[]
    report=R['preview'](source,target,now,collect=records)
    if len(records)!=sum(f['recoverableMissing'] for f in report['fields'].values()):
        raise ValueError('candidate_count_mismatch')
    stamp=now.astimezone(UTC).isoformat(timespec='microseconds')
    day=target.isoformat()
    conn=sqlite3.connect(destination,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        names={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view','trigger') AND name NOT LIKE 'sqlite_%'")}
        expected={'retention_runs','retention_candidates'}
        if names and names!=expected:raise ValueError('unexpected_sidecar_schema')
        conn.execute("""CREATE TABLE IF NOT EXISTS retention_runs (
            requested_date TEXT PRIMARY KEY, evaluated_at TEXT NOT NULL,
            profile TEXT NOT NULL, candidate_count INTEGER NOT NULL,
            latest_rows INTEGER NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS retention_candidates (
            tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL,
            match_id TEXT NOT NULL, target_observed_at TEXT NOT NULL,
            field_name TEXT NOT NULL, source_observed_at TEXT NOT NULL,
            candidate_value TEXT NOT NULL,
            PRIMARY KEY(tournament_code,requested_date,match_id,target_observed_at,field_name))""")
        for table,columns,pk in (
            ('retention_runs',('requested_date','evaluated_at','profile','candidate_count','latest_rows'),('requested_date',)),
            ('retention_candidates',('tournament_code','requested_date','match_id','target_observed_at','field_name','source_observed_at','candidate_value'),
             ('tournament_code','requested_date','match_id','target_observed_at','field_name'))):
            info=conn.execute('PRAGMA table_info('+table+')').fetchall()
            actual_pk=tuple(r[1] for r in sorted((r for r in info if r[5]),key=lambda r:r[5]))
            if tuple(r[1] for r in info)!=columns or actual_pk!=pk:raise ValueError('unexpected_sidecar_schema')
        previous=conn.execute('SELECT evaluated_at FROM retention_runs WHERE requested_date=?',(day,)).fetchone()
        if previous and previous[0]>stamp:raise ValueError('older_refresh_rejected')
        old=conn.execute('SELECT COUNT(*) FROM retention_candidates WHERE requested_date=?',(day,)).fetchone()[0]
        # Replace this date's candidate set atomically; stale candidates disappear.
        conn.execute('DELETE FROM retention_candidates WHERE requested_date=?',(day,))
        conn.executemany('INSERT INTO retention_candidates VALUES(?,?,?,?,?,?,?)',records)
        conn.execute('INSERT OR REPLACE INTO retention_runs VALUES(?,?,?,?,?)',(day,stamp,PROFILE,len(records),report['latestRows']))
        conn.commit()
        return dict(status='private_retention_candidates_refreshed',requestedDate=day,evaluatedAt=stamp,
                    profile=PROFILE,previousCandidateCount=old,storedCandidateCount=len(records),
                    fields=report['fields'],requestsAttempted=0,sourceWrites=0,
                    sidecarRefreshed=True,publicationEnabled=False,officialDataImported=False,
                    approvedForProduction=False,requiresRevalidationAfterSourceChange=True)
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    code='00000000-0000-4000-8000-00000000000A'
    row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',
             discipline='MS',round='Final',score_string='21-10 21-15')
    def stage(db,value,stamp):
        S['stage'](db,dict(status='success',data=[value]),code,now.date().isoformat(),stamp,stamp)
    with tempfile.TemporaryDirectory() as td:
        source=pathlib.Path(td)/'source.sqlite'
        dest=pathlib.Path(td)/'retention.sqlite'
        stage(source,row,now)
        later=now+dt.timedelta(hours=1)
        stage(source,dict(row,round=None,score_string=None),later)
        before=source.read_bytes()
        report=refresh(source,dest,now.date(),later)
        assert report['storedCandidateCount']==2 and source.read_bytes()==before
        with sqlite3.connect(dest) as con:
            values=con.execute('SELECT field_name,candidate_value,source_observed_at,target_observed_at FROM retention_candidates ORDER BY field_name').fetchall()
            assert [r[:2] for r in values]==[('completeScore','21-10 21-15'),('round','Final')]
            assert all(r[2]<r[3] for r in values)
        assert refresh(source,dest,now.date(),later)['storedCandidateCount']==2
        final=later+dt.timedelta(hours=1)
        stage(source,row,final)
        before=source.read_bytes()
        report=refresh(source,dest,now.date(),final)
        assert report['previousCandidateCount']==2 and report['storedCandidateCount']==0
        assert source.read_bytes()==before
        with sqlite3.connect(dest) as con:
            assert con.execute('SELECT COUNT(*) FROM retention_candidates').fetchone()[0]==0
        try:refresh(source,source,now.date(),final)
        except ValueError:pass
        else:raise AssertionError('source collision accepted')
        unrelated=pathlib.Path(td)/'unrelated.sqlite'
        with sqlite3.connect(unrelated) as con:con.execute('CREATE TABLE unrelated (value TEXT)')
        before=unrelated.read_bytes()
        try:refresh(source,unrelated,now.date(),final)
        except ValueError:pass
        else:raise AssertionError('unrelated schema accepted')
        assert unrelated.read_bytes()==before
        assert 'Synthetic A' not in json.dumps(report) and '21-10' not in json.dumps(report)
    print('PASS: private provenance sidecar, atomic date refresh, stale removal, source protection')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--match-db',required=True)
    p.add_argument('--retention-db',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        print(json.dumps(refresh(a.match_db,a.retention_db,a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private retention sidecar refresh failed')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
