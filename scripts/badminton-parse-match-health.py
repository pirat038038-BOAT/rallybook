"""Standalone read-only aggregate health for the existing private match archive."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile
import uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
UTC=dt.timezone.utc
DISCIPLINES=('MS','WS','MD','WD','XD')
GAME=runpy.run_path(str(ROOT/'scripts/badminton-parse-game-score.py'))
STAGE=runpy.run_path(str(ROOT/'scripts/badminton-parse-match-staging.py'))

def score_shape(text):
    """Use shared provisional score parser, never verify an official result."""
    if text is None or not text.strip():
        return 'missing'
    status,games=GAME['parse_score'](text)
    if status=='unsupported':
        return 'other_format'
    if status!='parsed_candidate':
        return 'inconsistent_or_incomplete'
    wins=[0,0]
    for left,right,complete in games:
        if not complete or max(wins)==2:
            return 'inconsistent_or_incomplete'
        wins[0 if left>right else 1]+=1
    return f'{len(games)}_game_pattern' if max(wins)==2 else 'inconsistent_or_incomplete'

def archive_health(db,requested_date,now=None,*,code=None):
    now=now or dt.datetime.now(UTC)
    date=dt.date.fromisoformat(requested_date)
    if now.tzinfo is None or date.isoformat()!=requested_date or not 2000<=date.year<=now.year+1:
        raise ValueError('invalid_health_scope')
    code=str(uuid.UUID(code)).upper() if code is not None else None
    path=pathlib.Path(db).resolve()
    conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=10,isolation_level=None)
    try:
        conn.execute('BEGIN')
        where='requested_date=?' if code is None else 'requested_date=? AND tournament_code=?'
        params=(requested_date,) if code is None else (requested_date,code)
        by_scope={}
        for tournament,stamp,count in conn.execute('SELECT tournament_code,observed_at,row_count FROM match_candidate_snapshots WHERE '+where,params):
            if str(uuid.UUID(tournament)).upper()!=tournament or type(count) is not int or count<1:
                raise ValueError('invalid_snapshot_scope')
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None or parsed>now:
                raise ValueError('invalid_snapshot_timestamp')
            by_scope.setdefault(tournament,[]).append((parsed,stamp))
        boards=[]
        for tournament,observations in sorted(by_scope.items()):
            observations.sort()
            if len({p for p,_ in observations})!=len(observations):
                raise ValueError('ambiguous_snapshot_timestamp')
            boards.append((tournament,observations[-1][1],len(observations)))
        # Detect mismatched row counts and orphaned rows within the selected scope.
        bad=conn.execute('SELECT 1 FROM match_candidate_snapshots s WHERE '+where+
            ' AND s.row_count!=(SELECT COUNT(*) FROM match_candidate_rows r WHERE r.tournament_code=s.tournament_code AND r.requested_date=s.requested_date AND r.observed_at=s.observed_at) LIMIT 1',params).fetchone()
        orphan=conn.execute('SELECT 1 FROM match_candidate_rows r WHERE '+where+
            ' AND NOT EXISTS (SELECT 1 FROM match_candidate_snapshots s WHERE s.tournament_code=r.tournament_code AND s.requested_date=r.requested_date AND s.observed_at=r.observed_at) LIMIT 1',params).fetchone()
        if bad or orphan:
            raise ValueError('inconsistent_archive')
        history=conn.execute('SELECT COUNT(*) FROM match_candidate_rows WHERE '+where,params).fetchone()[0]
        groups={d:0 for d in (*DISCIPLINES,'unknown')}
        shapes={s:0 for s in ('missing','other_format','inconsistent_or_incomplete','2_game_pattern','3_game_pattern')}
        total=absent=changed=compared=0
        stamps=[]
        fields=('matchCode','discipline','playerA','playerB','round','scoreText')
        present=dict.fromkeys(fields,0)
        game_present=[0,0,0]
        game_complete=[0,0,0]
        deciding_eligible=0
        new_ids=0
        for tournament,stamp,_ in boards:
            stamps.append(stamp)
            scope=(tournament,requested_date,stamp)
            rows=conn.execute('SELECT match_id,match_code,discipline,player_a,player_b,score_text,round_text FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',scope).fetchall()
            current={row[0]:row[1:] for row in rows}
            total+=len(rows)
            for row in rows:
                groups[row[2] or 'unknown']+=1
                shapes[score_shape(row[5])]+=1
                for field,value in zip(fields,(row[1],row[2],row[3],row[4],row[6],row[5])):
                    if isinstance(value,str) and value.strip() and (field!='discipline' or value in DISCIPLINES):present[field]+=1
                status,games=GAME['parse_score'](row[5])
                if status=='parsed_candidate':
                    for i,(_,_,complete) in enumerate(games):
                        game_present[i]+=1
                        game_complete[i]+=complete
                    if len(games)>=2 and games[0][2] and games[1][2] and (games[0][0]>games[0][1])!=(games[1][0]>games[1][1]):
                        deciding_eligible+=1
            observations=by_scope[tournament]
            prev=observations[-2][1] if len(observations)>1 else None
            if prev:
                old={row[0]:row[1:] for row in conn.execute('SELECT match_id,match_code,discipline,player_a,player_b,score_text,round_text FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?',(tournament,requested_date,prev))}
                compared+=1
                absent+=len(old.keys()-current.keys())
                new_ids+=len(current.keys()-old.keys())
                changed+=sum(old[k]!=current[k] for k in old.keys() & current.keys())
        def measure(n,d):
            return dict(eligible=d,present=n,missing=d-n,coveragePct=round(100*n/d,2) if d else None)
        column_coverage={field:measure(present[field],total) for field in fields}
        game_observations={f'game{i+1}':dict(present=game_present[i],complete=game_complete[i],partial=game_present[i]-game_complete[i]) for i in range(3)}
        return dict(status='private_archive_observed' if boards else 'no_archived_observations',
                    requestedDate=requested_date,checkedAt=now.astimezone(UTC).isoformat(),
                    tournamentScopes=len(boards),snapshotCount=sum(b[2] for b in boards),
                    historicalCandidateRows=history,latestCandidateRows=total if boards else None,
                    disciplineCounts=groups if boards else None,scoreShapeCounts=shapes if boards else None,
                    oldestScopeObservation=min(stamps,key=dt.datetime.fromisoformat) if stamps else None,newestScopeObservation=max(stamps,key=dt.datetime.fromisoformat) if stamps else None,
                    columnCoverage=column_coverage,gameObservations=game_observations,
                    decidingGameCoverage=measure(game_present[2],deciding_eligible),
                    scoreOrientationVerified=False,coverageScope='latest_private_candidate_rows_per_tournament_scope',
                    comparedScopes=compared,priorIdsAbsent=absent if compared else None,
                    changedSharedRows=changed if compared else None,newIdsInComparedScopes=new_ids if compared else None,requestsAttempted=0,
                    publicationEnabled=False,officialDataImported=False,verifiedMatchCount=None,
                    worldwideCoveragePct=None,requestedDateVerified=False,scoreRulesetVerified=False)
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    date='2026-12-08'
    code='00000000-0000-4000-8000-00000000000A'
    other='00000000-0000-4000-8000-00000000000B'
    row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-18 21-19')
    def board(rows):
        return dict(status='success',data={'MS':rows})
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'matches.sqlite'
        try: archive_health(db,date,now)
        except sqlite3.Error: pass
        else: raise AssertionError('missing archive must not be created')
        assert not db.exists()
        STAGE['stage'](db,board([row,dict(row,match_id=2,score_string=None)]),code,date,now,now)
        later=now+dt.timedelta(hours=1)
        STAGE['stage'](db,board([dict(row,score_string='21-18 19-21 30-29')]),code,date,later,later)
        STAGE['stage'](db,dict(status='success',data=[dict(row,score_string=None)]),other,date,later,later)
        before=db.read_bytes()
        h=archive_health(db,date,later)
        assert h['historicalCandidateRows']==4 and h['latestCandidateRows']==2
        assert h['tournamentScopes']==2 and h['comparedScopes']==1
        assert h['priorIdsAbsent']==1 and h['changedSharedRows']==1
        assert h['disciplineCounts']['unknown']==1 and h['scoreShapeCounts']['missing']==1
        assert h['scoreShapeCounts']['3_game_pattern']==1
        assert h['columnCoverage']['scoreText']==dict(eligible=2,present=1,missing=1,coveragePct=50.0)
        assert h['columnCoverage']['discipline']['coveragePct']==50.0
        assert h['columnCoverage']['round']['coveragePct']==0.0
        assert h['gameObservations']['game3']==dict(present=1,complete=1,partial=0)
        assert h['decidingGameCoverage']['coveragePct']==100.0 and h['newIdsInComparedScopes']==0
        try:archive_health(db,date,now)
        except ValueError:pass
        else:raise AssertionError('future observation must fail closed')
        assert archive_health(db,date,later,code=code.lower())['latestCandidateRows']==1
        empty=archive_health(db,'2026-12-09',later)
        assert empty['latestCandidateRows'] is None and empty['columnCoverage']['scoreText']['coveragePct'] is None
        assert 'Synthetic A' not in json.dumps(h) and code not in json.dumps(h)
        assert db.read_bytes()==before
        with sqlite3.connect(db) as conn:
            conn.execute('UPDATE match_candidate_snapshots SET row_count=99')
        try: archive_health(db,date,later)
        except ValueError: pass
        else: raise AssertionError('corrupt snapshot must be rejected')
    assert score_shape('21-19 30-29')=='2_game_pattern'
    assert score_shape('21-10 21-15 21-9')=='inconsistent_or_incomplete'
    assert score_shape('21-18 12-10')=='inconsistent_or_incomplete'
    assert score_shape('RET')=='other_format'
    print('PASS: standalone private match health, shared score parser, integrity and no source writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--requested-date',required=True)
    p.add_argument('--tournament-code')
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    try:
        print(json.dumps(archive_health(STAGE['private_path'](a.db),a.requested_date,code=a.tournament_code),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private match archive unavailable or inconsistent')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
