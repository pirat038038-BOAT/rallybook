"""Private offline match candidate archive; explicit provisional schema only."""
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
DISCIPLINES=('MS','WS','MD','WD','XD')
MAX_BYTES=4_000_000

def private_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:
        raise ValueError('private_path_required')
    return p

def candidate_rows(payload):
    # Explicit discipline lists only. Never recursively guess a match record.
    if not isinstance(payload,dict) or payload.get('status')!='success' or not isinstance(payload.get('data'),dict):
        raise ValueError('unsupported_envelope')
    boards=payload['data']
    if not any(isinstance(boards.get(d),list) for d in DISCIPLINES):
        raise ValueError('unsupported_match_layout')
    groups={}
    candidates=[]
    identities={}
    for discipline in DISCIPLINES:
        board=boards.get(discipline)
        group=dict(scopePresent=isinstance(board,list),received=0,accepted=0,rejected=0,ambiguous=0)
        groups[discipline]=group
        if not isinstance(board,list):
            continue
        group['received']=len(board)
        for raw in board:
            try:
                if not isinstance(raw,dict):
                    raise ValueError()
                ident=raw['match_id']
                if type(ident) is int and ident>0:
                    ident=str(ident)
                if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident):
                    raise ValueError()
                identities[ident]=identities.get(ident,0)+1
                if raw.get('discipline',discipline)!=discipline:
                    raise ValueError()
                a,b=raw['player_1_name'],raw['player_2_name']
                if not all(isinstance(n,str) and 1<=len(n.strip())<=300 for n in (a,b)):
                    raise ValueError()
                score=raw.get('score_string')
                if score is not None and (not isinstance(score,str) or len(score)>200):
                    raise ValueError()
                candidates.append((ident,discipline,a.strip(),b.strip(),score))
            except (ValueError,KeyError,TypeError):
                group['rejected']+=1
    rows=[]
    for row in candidates:
        group=groups[row[1]]
        if identities[row[0]]!=1:
            group['ambiguous']+=1
        else:
            group['accepted']+=1
            rows.append(row)
    return sorted(rows),groups

def stage(db,payload,tournament_code,query_date,observed,now=None):
    now=now or dt.datetime.now(UTC)
    if observed.tzinfo is None or now.tzinfo is None or observed>now:
        raise ValueError('invalid_observation')
    code=str(uuid.UUID(tournament_code)).upper()
    if type(query_date) is not dt.date or not 2000<=query_date.year<=now.year+1:
        raise ValueError('invalid_query_date')
    rows,groups=candidate_rows(payload)
    report=dict(groups=groups,inserted=0,requestsAttempted=0,publicationEnabled=False,
                officialDataImported=False,verifiedMatchCount=None,worldwideCoveragePct=None,
                queryDateIsVerifiedMatchDate=False)
    if not rows:
        return dict(report,status='no_usable_candidates')
    stamp=observed.astimezone(UTC).isoformat(timespec='microseconds')
    scope=(code,query_date.isoformat(),stamp)
    digest=hashlib.sha256(json.dumps(dict(rows=rows,groups=groups),sort_keys=True,
                                    ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    conn=sqlite3.connect(db,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS match_candidate_snapshots (tournament_code TEXT NOT NULL, query_date TEXT NOT NULL, observed_at TEXT NOT NULL, digest TEXT NOT NULL, row_count INTEGER NOT NULL, PRIMARY KEY(tournament_code,query_date,observed_at))')
        conn.execute('CREATE TABLE IF NOT EXISTS match_candidate_rows (tournament_code TEXT NOT NULL, query_date TEXT NOT NULL, observed_at TEXT NOT NULL, source_match_id TEXT NOT NULL, discipline TEXT NOT NULL, side_a TEXT NOT NULL, side_b TEXT NOT NULL, raw_score TEXT, PRIMARY KEY(tournament_code,query_date,observed_at,source_match_id))')
        old=conn.execute('SELECT digest FROM match_candidate_snapshots WHERE tournament_code=? AND query_date=? AND observed_at=?',scope).fetchone()
        if old:
            conn.rollback()
            return dict(report,status='already_staged' if old[0]==digest else 'conflicting_snapshot')
        conn.execute('INSERT INTO match_candidate_snapshots VALUES(?,?,?,?,?)',(*scope,digest,len(rows)))
        conn.executemany('INSERT INTO match_candidate_rows VALUES(?,?,?,?,?,?,?,?)',[(*scope,*row) for row in rows])
        conn.commit()
        return dict(report,status='staged_private_candidates',inserted=len(rows))
    finally:
        conn.close()

def archive_health(db,query_date,now=None,*,tournament_code=None):
    """Aggregate newest observations per query scope; never infer real fixtures."""
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(query_date) is not dt.date or not 2000<=query_date.year<=now.year+1:
        raise ValueError('invalid_health_scope')
    code=str(uuid.UUID(tournament_code)).upper() if tournament_code is not None else None
    date=query_date.isoformat()
    db=pathlib.Path(db).resolve()
    conn=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN')
        params=(date,) if code is None else (date,code)
        where='query_date=?' if code is None else 'query_date=? AND tournament_code=?'
        boards=conn.execute('SELECT tournament_code,MAX(observed_at),COUNT(*) FROM match_candidate_snapshots WHERE '+where+' GROUP BY tournament_code',params).fetchall()
        groups={d:dict(candidateRows=0,withoutRawScore=0) for d in DISCIPLINES}
        history=conn.execute('SELECT COUNT(*) FROM match_candidate_rows WHERE '+where,params).fetchone()[0]
        total=missing=changed=absent=compared=0
        stamps=[]
        for tournament,stamp,snapshots in boards:
            stamps.append(stamp)
            scope=(tournament,date,stamp)
            rows=conn.execute('SELECT source_match_id,discipline,side_a,side_b,raw_score FROM match_candidate_rows WHERE tournament_code=? AND query_date=? AND observed_at=?',scope).fetchall()
            current={r[0]:r[1:] for r in rows}
            total+=len(rows)
            for row in rows:
                blank=row[4] is None or not row[4].strip()
                groups[row[1]]['candidateRows']+=1
                groups[row[1]]['withoutRawScore']+=int(blank)
                missing+=int(blank)
            previous=conn.execute('SELECT MAX(observed_at) FROM match_candidate_snapshots WHERE tournament_code=? AND query_date=? AND observed_at<?',scope).fetchone()[0]
            if previous is not None:
                old={r[0]:r[1:] for r in conn.execute('SELECT source_match_id,discipline,side_a,side_b,raw_score FROM match_candidate_rows WHERE tournament_code=? AND query_date=? AND observed_at=?',(tournament,date,previous))}
                compared+=1
                absent+=len(old.keys()-current.keys())
                changed+=sum(old[k]!=current[k] for k in old.keys() & current.keys())
        return dict(status='private_archive_observed' if boards else 'no_archived_observations',
                    queryDate=date,checkedAt=now.astimezone(UTC).isoformat(),
                    tournamentScopes=len(boards),snapshotCount=sum(b[2] for b in boards),
                    historicalCandidateRows=history,
                    latestCandidateRows=total if boards else None,
                    withoutRawScore=missing if boards else None,
                    groups=groups if boards else None,
                    oldestScopeObservation=min(stamps) if stamps else None,
                    newestScopeObservation=max(stamps) if stamps else None,
                    comparedScopes=compared,priorIdsAbsent=absent if compared else None,
                    changedSharedRows=changed if compared else None,
                    requestsAttempted=0,publicationEnabled=False,officialDataImported=False,
                    verifiedMatchCount=None,worldwideCoveragePct=None,
                    queryDateIsVerifiedMatchDate=False)
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    date=now.date()
    code='00000000-0000-4000-8000-00000000000A'
    row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-10 21-15')
    payload=dict(status='success',data={'MS':[row],'WD':[dict(row,match_id=2,score_string=None)]})
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'matches.sqlite'
        try: archive_health(db,date,now)
        except sqlite3.Error: pass
        else: raise AssertionError('missing archive must not be created')
        assert not db.exists()
        r=stage(db,payload,code,date,now,now)
        assert r['inserted']==2 and not r['queryDateIsVerifiedMatchDate']
        assert 'Synthetic A' not in json.dumps(r)
        assert stage(db,payload,code.lower(),date,now,now)['status']=='already_staged'
        partial=dict(status='success',data={'MS':[dict(row,score_string=None)]})
        assert stage(db,partial,code,date,now,now)['status']=='conflicting_snapshot'
        later=now+dt.timedelta(hours=1)
        assert stage(db,partial,code,date,later,later)['inserted']==1
        dup=dict(status='success',data={'MS':[row],'WS':[dict(row,player_2_name=None)]})
        assert stage(db,dup,code,date,later,later)['status']=='no_usable_candidates'
        try: candidate_rows(dict(status='success',data={'MS':{'Final':[row]}}))
        except ValueError: pass
        else: raise AssertionError('unknown layout must not be guessed')
        with sqlite3.connect(db) as conn:
            assert conn.execute('SELECT COUNT(*) FROM match_candidate_rows').fetchone()[0]==3
            assert conn.execute('SELECT COUNT(*) FROM match_candidate_rows WHERE discipline="WD"').fetchone()[0]==1
        h=archive_health(db,date,later)
        assert h['latestCandidateRows']==1 and h['historicalCandidateRows']==3
        assert h['withoutRawScore']==1 and h['priorIdsAbsent']==1 and h['changedSharedRows']==1
        assert h['groups']['WD']['candidateRows']==0 and h['comparedScopes']==1
        assert 'Synthetic A' not in json.dumps(h) and code not in json.dumps(h)
        assert archive_health(db,date+dt.timedelta(days=1),later)['latestCandidateRows'] is None
        second='00000000-0000-4000-8000-00000000000B'
        assert stage(db,payload,second,date,later,later)['inserted']==2
        combined=archive_health(db,date,later)
        assert combined['tournamentScopes']==2 and combined['latestCandidateRows']==3
        assert combined['withoutRawScore']==2 and combined['comparedScopes']==1
        assert archive_health(db,date,later,tournament_code=code.lower())['latestCandidateRows']==1
    print('PASS: scoped private match snapshots, duplicate quarantine, history retention and aggregate health')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input')
    p.add_argument('--health',action='store_true')
    p.add_argument('--db',required=True)
    p.add_argument('--tournament-code')
    p.add_argument('--query-date',required=True,type=dt.date.fromisoformat)
    p.add_argument('--observed-at')
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    try:
        db=private_path(a.db)
        if a.health:
            if a.input is not None or a.observed_at is not None:
                p.error('health must be separate from staging')
            print(json.dumps(archive_health(db,a.query_date,tournament_code=a.tournament_code),sort_keys=True))
            return 0
        if a.input is None or a.observed_at is None or a.tournament_code is None:
            p.error('staging requires input, observed-at and tournament-code')
        source=private_path(a.input)
        if source==db or (db.exists() and source.samefile(db)):
            raise ValueError('distinct_paths_required')
        with source.open('rb') as f:
            raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('input_too_large')
        report=stage(db,json.loads(raw),a.tournament_code,a.query_date,
                     dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')))
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('staged_private_candidates','already_staged') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private match candidate input or storage invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
