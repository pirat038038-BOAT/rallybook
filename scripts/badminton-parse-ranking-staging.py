"""Private offline ranking candidate snapshots; never official BWF rankings.
Accept only explicitly scoped candidate lists. A source observation date is not
a ranking publication date. Do not invent doubles member identities.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
DISCIPLINES=('MS','WS','MD','WD','XD')
UTC=dt.timezone.utc
MAX_BYTES=4_000_000

def candidate_rows(payload):
    if not isinstance(payload,dict) or payload.get('status')!='success' or not isinstance(payload.get('data'),dict):
        raise ValueError('unsupported_envelope')
    data=payload['data']
    groups={}
    rows=[]
    for discipline in DISCIPLINES:
        board=data.get(discipline)
        report=dict(received=0,accepted=0,rejected=0,ambiguous=0,scopePresent=isinstance(board,list))
        groups[discipline]=report
        if not isinstance(board,list):
            continue
        report['received']=len(board)
        candidates=[]
        identities={}
        for raw in board:
            try:
                if not isinstance(raw,dict) or raw.get('discipline',discipline)!=discipline:
                    raise ValueError()
                ident=raw['player_id']
                if type(ident) is int and ident>0:
                    ident=str(ident)
                if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident):
                    raise ValueError()
                identities[ident]=identities.get(ident,0)+1
                rank=raw['rank']
                name=raw['player_name']
                points=raw.get('points')
                if type(rank) is not int or rank<1 or rank>100000:
                    raise ValueError()
                if not isinstance(name,str) or not 1<=len(name.strip())<=200:
                    raise ValueError()
                if points is not None and (type(points) is not int or points<0):
                    raise ValueError()
                candidates.append(dict(discipline=discipline,sourcePlayerId=ident,rank=rank,
                                       name=name.strip(),points=points))
            except (ValueError,KeyError,TypeError):
                report['rejected']+=1
        for row in candidates:
            if identities[row['sourcePlayerId']]!=1:
                report['ambiguous']+=1
            else:
                rows.append(row)
                report['accepted']+=1
    return sorted(rows,key=lambda r:(r['discipline'],r['rank'],r['sourcePlayerId'])),groups

def stage(db,payload,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation_time')
    rows,groups=candidate_rows(payload)
    report=dict(groups=groups,requestsAttempted=0,publicationEnabled=False,
                officialDataImported=False,publishedRankingWeekVerified=False,
                inserted=0)
    if not rows:
        return dict(report,status='no_usable_candidates')
    stamp=observed.astimezone(UTC).isoformat(timespec='microseconds')
    digest=hashlib.sha256(json.dumps({'rows':rows,'groups':groups},sort_keys=True,
                                    ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
    conn=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("CREATE TABLE IF NOT EXISTS ranking_candidate_snapshots (observed_at TEXT PRIMARY KEY, digest TEXT NOT NULL, row_count INTEGER NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS ranking_candidate_rows (observed_at TEXT NOT NULL, discipline TEXT NOT NULL, source_player_id TEXT NOT NULL, rank INTEGER NOT NULL, name TEXT NOT NULL, points INTEGER, PRIMARY KEY(observed_at,discipline,source_player_id))")
        old=conn.execute('SELECT digest FROM ranking_candidate_snapshots WHERE observed_at=?',(stamp,)).fetchone()
        if old:
            conn.rollback()
            return dict(report,status='already_staged' if old[0]==digest else 'conflicting_snapshot')
        conn.execute('INSERT INTO ranking_candidate_snapshots VALUES(?,?,?)',(stamp,digest,len(rows)))
        conn.executemany('INSERT INTO ranking_candidate_rows VALUES(?,?,?,?,?,?)',
                         [(stamp,r['discipline'],r['sourcePlayerId'],r['rank'],r['name'],r['points']) for r in rows])
        conn.commit()
        return dict(report,status='staged_private_candidates',inserted=len(rows))
    finally:
        conn.close()

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    if path==ROOT or ROOT in path.parents:
        raise ValueError('private_path_outside_checkout_required')
    return path

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    row=dict(rank=1,player_name='Synthetic Athlete',player_id='source-1',points=123)
    payload=dict(status='success',data={d:[row] for d in DISCIPLINES})
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'candidates.sqlite'
        report=stage(db,payload,now,now)
        assert report['inserted']==5 and not report['publishedRankingWeekVerified']
        assert 'Synthetic Athlete' not in json.dumps(report)
        assert stage(db,payload,now,now)['status']=='already_staged'
        partial=dict(status='success',data={'MS':[dict(row,rank=2,points=None)]})
        assert stage(db,partial,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(days=7)
        assert stage(db,partial,later,later)['inserted']==1
        dup=dict(status='success',data={'MS':[row,dict(row,rank='bad')]})
        assert stage(db,dup,later,later)['status']=='no_usable_candidates'
        assert candidate_rows(dict(status='success',data={'MS':[dict(row,discipline='WS')]}))[1]['MS']['rejected']==1
        with sqlite3.connect(db) as conn:
            assert conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows').fetchone()[0]==6
            assert conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows WHERE discipline=?',('MD',)).fetchone()[0]==1
    print('PASS: private candidate history, explicit disciplines, duplicate quarantine, no official publication')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',required=True)
    parser.add_argument('--db',required=True)
    parser.add_argument('--observed-at',required=True)
    parser.add_argument('--authorized-private-use',action='store_true',required=True)
    args=parser.parse_args()
    try:
        src,db=private_path(args.input),private_path(args.db)
        if src==db or (db.exists() and src.samefile(db)):
            raise ValueError('distinct_paths_required')
        with src.open('rb') as f:
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('input_too_large')
        report=stage(db,json.loads(raw),dt.datetime.fromisoformat(args.observed_at.replace('Z','+00:00')))
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('staged_private_candidates','already_staged') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private ranking candidate input or storage invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
