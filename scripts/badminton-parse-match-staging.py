"""Offline private staging of Parse match candidates; never official results.

The provisional extractor stores observed names and score text verbatim, not
inferred winners, match dates or official identities. Only explicit source IDs
are accepted. An observation is scoped to the requested tournament and date.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
UTC=dt.timezone.utc
MAX_BYTES=4_000_000
DISCIPLINES=('MS','WS','MD','WD','XD')

def text_field(value,limit):
    if value is None or value=='':
        return None
    if not isinstance(value,str) or len(value.strip())>limit:
        raise ValueError('invalid_text')
    return value.strip() or None

def identity(value):
    if type(value) is int and value>0:
        value=str(value)
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',value):
        raise ValueError('invalid_identity')
    return value

def extract(payload, *, diagnostics=None):
    if not isinstance(payload,dict) or payload.get('status')!='success' or not isinstance(payload.get('data'),(list,dict)):
        raise ValueError('unsupported_envelope')
    pending=[(payload['data'],None,False,0)]
    seen=0
    candidates=[]
    rejected=0
    counts={}
    invalid_optional={}
    while pending:
        node,discipline,conflict,depth=pending.pop()
        seen+=1
        if depth>25 or seen>30000 or len(pending)>30000:
            raise ValueError('shape_limit')
        if isinstance(node,list):
            pending.extend((v,discipline,conflict,depth+1) for v in node if isinstance(v,(dict,list)))
            continue
        if not isinstance(node,dict):
            continue
        declared=node.get('discipline')
        if declared is not None:
            if declared not in DISCIPLINES or (discipline is not None and discipline!=declared):
                conflict=True
            else:
                discipline=declared
        if 'match_id' in node or 'match_code' in node:
            try:
                # Do not substitute match_code for match_id: they may be
                # different namespaces, and a later response may contain both.
                mid=identity(node.get('match_id'))
                counts[mid]=counts.get(mid,0)+1
                if conflict:
                    raise ValueError('category_conflict')
                a=text_field(node.get('player_1_name'),300)
                b=text_field(node.get('player_2_name'),300)
                if not a or not b:
                    raise ValueError('missing_participant')
                optional={}
                bad_fields=[]
                for source,field,limit in (('match_code','matchCode',100),('score_string','scoreText',300),('round','roundText',100)):
                    try:optional[field]=text_field(node.get(source),limit)
                    except (ValueError,TypeError):
                        optional[field]=None
                        bad_fields.append(field)
                invalid_optional[mid]=bad_fields
                candidates.append(dict(matchId=mid,discipline=discipline,playerA=a,playerB=b,**optional))
            except (ValueError,TypeError):
                rejected+=1
            continue
        for k,v in node.items():
            if isinstance(v,(dict,list)):
                scope=discipline
                bad=conflict
                if k in DISCIPLINES:
                    if scope is not None and scope!=k:
                        bad=True
                    else:
                        scope=k
                pending.append((v,scope,bad,depth+1))
    rows=[r for r in candidates if counts[r['matchId']]==1]
    rows.sort(key=lambda r:r['matchId'])
    if diagnostics is not None:
        diagnostics['invalidOptionalFields']={field:sum(field in invalid_optional[r['matchId']] for r in rows)
                                              for field in ('matchCode','scoreText','roundText')}
    return rows,dict(accepted=len(rows),rejected=rejected,ambiguous=len(candidates)-len(rows),
                     unknownDiscipline=sum(r['discipline'] is None for r in rows),
                     missingScore=sum(r['scoreText'] is None for r in rows))

def stage(db,payload,code,requested_date,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation_time')
    code=str(uuid.UUID(code)).upper()
    date=dt.date.fromisoformat(requested_date)
    if date.isoformat()!=requested_date or not 2000<=date.year<=now.year+1:
        raise ValueError('invalid_request_date')
    diagnostics={}
    rows,stats=extract(payload,diagnostics=diagnostics)
    report=dict(stats,**diagnostics,requestsAttempted=0,publicationEnabled=False,officialDataImported=False,
                verifiedMatchCount=None,inserted=0)
    if not rows:
        return dict(report,status='no_usable_candidates')
    stamp=observed.astimezone(UTC).isoformat(timespec='microseconds')
    digest=hashlib.sha256(json.dumps({'rows':rows,'stats':stats},sort_keys=True,
                                    separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    conn=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("CREATE TABLE IF NOT EXISTS match_candidate_snapshots (tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL, observed_at TEXT NOT NULL, digest TEXT NOT NULL, row_count INTEGER NOT NULL, PRIMARY KEY(tournament_code,requested_date,observed_at))")
        conn.execute("CREATE TABLE IF NOT EXISTS match_candidate_rows (tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL, observed_at TEXT NOT NULL, match_id TEXT NOT NULL, match_code TEXT, discipline TEXT, player_a TEXT NOT NULL, player_b TEXT NOT NULL, score_text TEXT, round_text TEXT, PRIMARY KEY(tournament_code,requested_date,observed_at,match_id))")
        key=(code,requested_date,stamp)
        old=conn.execute('SELECT digest FROM match_candidate_snapshots WHERE tournament_code=? AND requested_date=? AND observed_at=?',key).fetchone()
        if old:
            conn.rollback()
            return dict(report,status='already_staged' if old[0]==digest else 'conflicting_snapshot')
        conn.execute('INSERT INTO match_candidate_snapshots VALUES(?,?,?,?,?)',(*key,digest,len(rows)))
        conn.executemany('INSERT INTO match_candidate_rows VALUES(?,?,?,?,?,?,?,?,?,?)',
            [(*key,r['matchId'],r['matchCode'],r['discipline'],r['playerA'],r['playerB'],r['scoreText'],r['roundText']) for r in rows])
        conn.commit()
        return dict(report,status='staged_private_candidates',inserted=len(rows))
    finally:
        conn.close()

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    if path==ROOT or ROOT in path.parents:
        raise ValueError('private_path_required')
    return path

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    code='00000000-0000-4000-8000-00000000000A'
    date='2026-12-08'
    row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-10 21-15')
    second=dict(row,match_id=2,score_string=None)
    def board(rows):
        return dict(status='success',data={'MS':{'Final':rows}})
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'matches.sqlite'
        result=stage(db,board([row,second]),code,date,now,now)
        assert result['inserted']==2 and result['missingScore']==1
        assert 'Synthetic A' not in json.dumps(result)
        assert stage(db,board([second,row]),code.lower(),date,now,now)['status']=='already_staged'
        assert stage(db,board([row]),code,date,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(hours=1)
        assert stage(db,board([dict(row,score_string='21-10 18-21 21-15')]),code,date,later,later)['inserted']==1
        assert stage(db,board([row,dict(row,player_2_name=None)]),code,date,later,later)['status']=='no_usable_candidates'
        assert extract(board([dict(row,discipline='WS')]))[1]['rejected']==1
        assert extract(dict(status='success',data=[row]))[1]['unknownDiscipline']==1
        diagnostics={}
        malformed=dict(row,match_code={'bad':1},score_string=123,round=['Final'])
        accepted,stats=extract(board([malformed]),diagnostics=diagnostics)
        assert stats['accepted']==1 and stats['rejected']==0 and stats['missingScore']==1
        assert all(accepted[0][field] is None for field in ('matchCode','scoreText','roundText'))
        assert diagnostics['invalidOptionalFields']=={'matchCode':1,'scoreText':1,'roundText':1}
        accepted,stats=extract(board([malformed,dict(row,player_2_name=None)]),diagnostics=diagnostics)
        assert not accepted and not any(diagnostics['invalidOptionalFields'].values())
        assert not extract(board([dict(malformed,player_1_name=None)]))[0]
        assert not extract(board([dict(malformed,discipline='WS')]))[0]
        recovered=stage(db,board([malformed]),code,date,later+dt.timedelta(hours=1),later+dt.timedelta(hours=1))
        assert recovered['inserted']==1 and recovered['invalidOptionalFields']['roundText']==1
        with sqlite3.connect(db) as conn:
            assert conn.execute('SELECT COUNT(*) FROM match_candidate_rows').fetchone()[0]==4
            assert conn.execute('SELECT COUNT(*) FROM match_candidate_rows WHERE score_text IS NULL').fetchone()[0]==2
    print('PASS: private match observations, missing values, duplicate quarantine and historical retention')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--db',required=True)
    p.add_argument('--tournament-code',required=True)
    p.add_argument('--requested-date',required=True)
    p.add_argument('--observed-at',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        source,db=private_path(a.input),private_path(a.db)
        if source==db or (db.exists() and source.samefile(db)):
            raise ValueError('distinct_paths_required')
        with source.open('rb') as f:
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('input_too_large')
        result=stage(db,json.loads(raw),a.tournament_code,a.requested_date,
                     dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
        print(json.dumps(result,sort_keys=True))
        return 0 if result['status'] in ('staged_private_candidates','already_staged') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,RecursionError):
        print('Private match candidate input or storage invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
