"""Private offline match metadata observations, separate from the core archive.
Provisional fields are source evidence, not verified schedules or results.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
STAGE=runpy.run_path(str(ROOT/'scripts/badminton-parse-match-staging.py'))
UTC=dt.timezone.utc
FIELDS=('start_time','duration','status','court')
PROFILE='raw-metadata-v1'

def extract(payload):
    accepted,stats=STAGE['extract'](payload)
    ids={row['matchId'] for row in accepted}
    pending=[(payload['data'],0)]
    seen=0
    rows=[]
    invalid={field:0 for field in FIELDS}
    while pending:
        node,depth=pending.pop()
        seen+=1
        if depth>25 or seen>30000 or len(pending)>30000:
            raise ValueError('shape_limit')
        if isinstance(node,list):
            pending.extend((v,depth+1) for v in node if isinstance(v,(dict,list)))
            continue
        if 'match_id' in node or 'match_code' in node:
            try:
                mid=STAGE['identity'](node.get('match_id'))
            except (ValueError,TypeError):
                continue
            if mid not in ids:
                continue
            values=[]
            for field in FIELDS:
                value=node.get(field)
                if value is None or value=='':
                    values.append(None)
                elif isinstance(value,str) and len(value)<=200 and value.strip():
                    values.append(json.dumps(value,ensure_ascii=False))
                elif type(value) is int and field=='duration' and 0<=value<=10000000:
                    values.append(json.dumps(value))
                else:
                    invalid[field]+=1
                    values.append(None)
            rows.append((mid,*values))
        else:
            pending.extend((v,depth+1) for v in node.values() if isinstance(v,(dict,list)))
    rows.sort()
    if len(rows)!=len(ids) or len({r[0] for r in rows})!=len(rows):
        raise ValueError('inconsistent_candidate_identity')
    return rows,stats,invalid

def stage(db,payload,code,requested_date,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation_time')
    code=str(uuid.UUID(code)).upper()
    day=dt.date.fromisoformat(requested_date)
    if day.isoformat()!=requested_date or not 2000<=day.year<=now.year+1:
        raise ValueError('invalid_request_date')
    rows,stats,invalid=extract(payload)
    present={field:sum(row[i+1] is not None for row in rows) for i,field in enumerate(FIELDS)}
    report=dict(profile=PROFILE,candidateRows=len(rows),fieldPresentCounts=present,
                invalidFieldCounts=invalid,inserted=0,requestsAttempted=0,
                publicationEnabled=False,officialDataImported=False,
                startTimeVerified=False,durationUnitVerified=False,statusVerified=False)
    if not rows:
        return dict(report,status='no_usable_candidates')
    stamp=observed.astimezone(UTC).isoformat(timespec='microseconds')
    key=(code,requested_date,stamp,PROFILE)
    digest=hashlib.sha256(json.dumps([rows,stats,invalid],sort_keys=True,ensure_ascii=False,
                                    separators=(',',':')).encode()).hexdigest()
    conn=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("""CREATE TABLE IF NOT EXISTS match_metadata_snapshots (
            tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL, observed_at TEXT NOT NULL,
            profile TEXT NOT NULL, digest TEXT NOT NULL, row_count INTEGER NOT NULL,
            PRIMARY KEY(tournament_code,requested_date,observed_at,profile))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS match_metadata_rows (
            tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL, observed_at TEXT NOT NULL,
            profile TEXT NOT NULL, match_id TEXT NOT NULL, start_time_raw TEXT, duration_raw TEXT,
            status_raw TEXT, court_raw TEXT,
            PRIMARY KEY(tournament_code,requested_date,observed_at,profile,match_id))""")
        old=conn.execute('SELECT digest FROM match_metadata_snapshots WHERE tournament_code=? AND requested_date=? AND observed_at=? AND profile=?',key).fetchone()
        if old:
            conn.rollback()
            return dict(report,status='already_staged' if old[0]==digest else 'conflicting_snapshot')
        conn.execute('INSERT INTO match_metadata_snapshots VALUES(?,?,?,?,?,?)',(*key,digest,len(rows)))
        conn.executemany('INSERT INTO match_metadata_rows VALUES(?,?,?,?,?,?,?,?,?)',[(*key,*r) for r in rows])
        conn.commit()
        return dict(report,status='staged_private_metadata',inserted=len(rows))
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    code='00000000-0000-4000-8000-00000000000A'
    day='2026-12-08'
    row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',
             start_time='09:30',duration=45,status='Finished',court='Court 1')
    def board(rows):
        return dict(status='success',data={'MS':rows})
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'metadata.sqlite'
        r=stage(db,board([row]),code,day,now,now)
        assert r['inserted']==1 and all(v==1 for v in r['fieldPresentCounts'].values())
        assert not r['startTimeVerified'] and not r['durationUnitVerified'] and not r['statusVerified']
        assert '09:30' not in json.dumps(r) and 'Finished' not in json.dumps(r)
        assert stage(db,board([row]),code.lower(),day,now,now)['status']=='already_staged'
        partial=dict(row,start_time=None,duration=True,status={'unknown':1})
        assert stage(db,board([partial]),code,day,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(hours=1)
        r=stage(db,board([partial]),code,day,later,later)
        assert r['fieldPresentCounts']['start_time']==0 and r['invalidFieldCounts']['duration']==1
        assert r['invalidFieldCounts']['status']==1
        assert stage(db,board([row,dict(row,player_2_name=None)]),code,day,later,later)['status']=='no_usable_candidates'
        with sqlite3.connect(db) as conn:
            assert conn.execute('SELECT COUNT(*) FROM match_metadata_rows').fetchone()[0]==2
            assert conn.execute('SELECT duration_raw FROM match_metadata_rows WHERE duration_raw IS NOT NULL').fetchone()[0]=='45'
    print('PASS: raw metadata snapshots, missing values, duplicate quarantine, no inference')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--db',required=True)
    p.add_argument('--tournament-code',required=True)
    p.add_argument('--requested-date',required=True)
    p.add_argument('--observed-at',required=True)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    try:
        src,db=STAGE['private_path'](a.input),STAGE['private_path'](a.db)
        if src==db or (db.exists() and src.samefile(db)):
            raise ValueError('distinct_paths_required')
        with src.open('rb') as f:
            raw=f.read(STAGE['MAX_BYTES']+1)
        if len(raw)>STAGE['MAX_BYTES']:
            raise ValueError('input_too_large')
        result=stage(db,json.loads(raw),a.tournament_code,a.requested_date,
                     dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
        print(json.dumps(result,sort_keys=True))
        return 0 if result['status'] in ('staged_private_metadata','already_staged') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RecursionError):
        print('Private match metadata input or storage invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
