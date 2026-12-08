"""Private, versioned game-score projection from staged match observations.
This is a provisional 21-point-format parser, not official match verification.
Score sides are text order only; they are never bound to player A/B.
"""
import argparse
import hashlib
import json
import pathlib
import re
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
PROFILE='candidate-21-point-v2'
CATEGORIES=('MS','WS','MD','WD','XD')
TOKEN=re.compile(r'[0-9]{1,2}-[0-9]{1,2}')

def parse_score(value):
    if value is None or value=='':
        return 'missing',[]
    if not isinstance(value,str) or len(value)>300:
        return 'unsupported',[]
    tokens=value.split()
    if not 1<=len(tokens)<=3 or any(not TOKEN.fullmatch(t) for t in tokens):
        return 'unsupported',[]
    games=[]
    for token in tokens:
        left,right=map(int,token.split('-'))
        high,low=max(left,right),min(left,right)
        gap=high-low
        complete=(high==21 and gap>=2) or (22<=high<=29 and gap==2) or (high==30 and gap in (1,2))
        partial=high<21 or (21<=high<30 and gap<=1)
        if not complete and not partial:
            return 'outside_profile',[]
        games.append((left,right,int(complete)))
    if any(not g[2] for g in games[:-1]):
        return 'outside_profile',[]
    wins=[0,0]
    for i,(left,right,complete) in enumerate(games):
        if max(wins)==2:
            return 'outside_profile',[]
        if complete:
            wins[0 if left>right else 1]+=1
    return 'parsed_candidate',games

def private_path(value):
    path=pathlib.Path(value).expanduser().resolve()
    if path==ROOT or ROOT in path.parents:
        raise ValueError('private_path_required')
    return path

def project(source,destination):
    source,destination=pathlib.Path(source).resolve(),pathlib.Path(destination).resolve()
    if source==destination or (destination.exists() and source.samefile(destination)):
        raise ValueError('distinct_paths_required')
    read=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        read.execute('BEGIN')
        # Refuse an incomplete/corrupt source rather than treating it as empty.
        bad=read.execute("""SELECT 1 FROM match_candidate_snapshots s
            WHERE s.row_count!=(SELECT COUNT(*) FROM match_candidate_rows r
            WHERE r.tournament_code=s.tournament_code AND r.requested_date=s.requested_date
            AND r.observed_at=s.observed_at) LIMIT 1""").fetchone()
        orphan=read.execute("""SELECT 1 FROM match_candidate_rows r
            LEFT JOIN match_candidate_snapshots s ON r.tournament_code=s.tournament_code
            AND r.requested_date=s.requested_date AND r.observed_at=s.observed_at
            WHERE s.observed_at IS NULL LIMIT 1""").fetchone()
        if bad or orphan:
            raise ValueError('inconsistent_source_archive')
        write=sqlite3.connect(destination,timeout=10,isolation_level=None)
        try:
            write.execute('BEGIN IMMEDIATE')
            write.execute("""CREATE TABLE IF NOT EXISTS candidate_game_scores (
                tournament_code TEXT NOT NULL, requested_date TEXT NOT NULL,
                observed_at TEXT NOT NULL, match_id TEXT NOT NULL, profile TEXT NOT NULL,
                source_digest TEXT NOT NULL, discipline TEXT, parse_status TEXT NOT NULL,
                game1_left INTEGER, game1_right INTEGER, game1_complete INTEGER,
                game2_left INTEGER, game2_right INTEGER, game2_complete INTEGER,
                game3_left INTEGER, game3_right INTEGER, game3_complete INTEGER,
                PRIMARY KEY(tournament_code,requested_date,observed_at,match_id,profile))""")
            counts={s:0 for s in ('missing','unsupported','outside_profile','parsed_candidate')}
            inserted=existing=0
            game_counts=[{'present':0,'complete':0,'partial':0} for _ in range(3)]
            series_counts={'two_wins':0,'incomplete':0}
            for code,date,stamp,mid,discipline,score in read.execute("""SELECT tournament_code,
                requested_date,observed_at,match_id,discipline,score_text FROM match_candidate_rows
                ORDER BY tournament_code,requested_date,observed_at,match_id"""):
                if discipline is not None and discipline not in CATEGORIES:
                    raise ValueError('invalid_category')
                status,games=parse_score(score)
                counts[status]+=1
                if status=='parsed_candidate':
                    wins=[0,0]
                    for i,(left,right,complete) in enumerate(games):
                        game_counts[i]['present']+=1
                        game_counts[i]['complete' if complete else 'partial']+=1
                        if complete:wins[0 if left>right else 1]+=1
                    series_counts['two_wins' if max(wins)==2 else 'incomplete']+=1
                digest=hashlib.sha256(json.dumps([discipline,score],ensure_ascii=False,
                                      separators=(',',':')).encode()).hexdigest()
                key=(code,date,stamp,mid,PROFILE)
                values=[v for g in games for v in g]+[None]*(9-3*len(games))
                previous=write.execute("""SELECT source_digest,discipline,parse_status,game1_left,game1_right,game1_complete,game2_left,game2_right,game2_complete,game3_left,game3_right,game3_complete FROM candidate_game_scores
                    WHERE tournament_code=? AND requested_date=? AND observed_at=? AND match_id=? AND profile=?""",key).fetchone()
                if previous:
                    if previous!=(digest,discipline,status,*values):
                        raise ValueError('conflicting_source_or_projection_observation')
                    existing+=1
                    continue
                write.execute('INSERT INTO candidate_game_scores VALUES('+','.join(['?']*17)+')',
                              (*key,digest,discipline,status,*values))
                inserted+=1
            write.commit()
            return dict(status='projected_private_candidates',profile=PROFILE,inserted=inserted,
                        alreadyProjected=existing,sourceObservations=sum(counts.values()),
                        parseCounts=counts,gamePresence={f'game{i+1}':v for i,v in enumerate(game_counts)},
                        seriesShapeCounts=series_counts,coverageScope='all_retained_candidate_observations_not_unique_matches',
                        requestsAttempted=0,publicationEnabled=False,
                        officialDataImported=False,scoreOrientationVerified=False)
        finally:
            write.close()
    finally:
        read.close()

def self_test():
    import datetime as dt
    import runpy
    stage=runpy.run_path(str(ROOT/'scripts/badminton-parse-match-staging.py'))['stage']
    assert parse_score('21-18 19-21 30-29')==('parsed_candidate',[(21,18,1),(19,21,1),(30,29,1)])
    assert parse_score('21-18 12-10')==('parsed_candidate',[(21,18,1),(12,10,0)])
    assert parse_score('22-19')[0]=='outside_profile'
    assert parse_score('12-10 21-19')[0]=='outside_profile'
    assert parse_score('21-18 RET')[0]=='unsupported'
    assert parse_score(None)==('missing',[])
    assert parse_score('21-18 21-19 10-9')[0]=='outside_profile'
    assert parse_score('18-21 19-21 21-17')[0]=='outside_profile'
    assert parse_score('21-18 18-21 10-9')==('parsed_candidate',[(21,18,1),(18,21,1),(10,9,0)])
    assert parse_score('21-18 21-19')[0]=='parsed_candidate'
    with tempfile.TemporaryDirectory() as td:
        source=pathlib.Path(td)/'source.sqlite'
        dest=pathlib.Path(td)/'games.sqlite'
        now=dt.datetime(2026,12,8,tzinfo=dt.timezone.utc)
        row=dict(match_id=1,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-18 19-21 30-29')
        def board(rows):
            return dict(status='success',data={'MS':rows})
        code='00000000-0000-4000-8000-00000000000A'
        stage(source,board([row,dict(row,match_id=2,score_string=None)]),code,'2026-12-08',now,now)
        before=source.read_bytes()
        r=project(source,dest)
        assert r['inserted']==2 and r['parseCounts']['parsed_candidate']==1
        assert r['gamePresence']['game3']=={'present':1,'complete':1,'partial':0}
        assert r['seriesShapeCounts']=={'two_wins':1,'incomplete':0}
        assert not r['scoreOrientationVerified'] and source.read_bytes()==before
        assert project(source,dest)['alreadyProjected']==2
        with sqlite3.connect(dest) as conn:
            conn.execute("UPDATE candidate_game_scores SET game1_left=20 WHERE match_id='1'")
        try:project(source,dest)
        except ValueError:pass
        else:raise AssertionError('changed projection must fail closed')
        with sqlite3.connect(dest) as conn:
            conn.execute("UPDATE candidate_game_scores SET game1_left=21 WHERE match_id='1'")
        later=now+dt.timedelta(hours=1)
        stage(source,board([dict(row,score_string='21-18 21-19')]),code,'2026-12-08',later,later)
        assert project(source,dest)['inserted']==1
        with sqlite3.connect(dest) as conn:
            assert conn.execute('SELECT COUNT(*) FROM candidate_game_scores').fetchone()[0]==3
            assert conn.execute('SELECT game3_left,game3_right FROM candidate_game_scores WHERE game3_complete=1').fetchone()==(30,29)
        with sqlite3.connect(source) as conn:
            conn.execute("UPDATE match_candidate_rows SET score_text='21-10' WHERE match_id='1'")
        try: project(source,dest)
        except ValueError: pass
        else: raise AssertionError('conflicting observation must fail')
        with sqlite3.connect(dest) as conn:
            assert conn.execute('SELECT COUNT(*) FROM candidate_game_scores').fetchone()[0]==3
    print('PASS: private game score candidates, profile boundaries, no source mutation, historical retention')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source-db',required=True)
    p.add_argument('--output-db',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        result=project(private_path(a.source_db),private_path(a.output_db))
        print(json.dumps(result,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private game score projection failed')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:
        self_test()
    else:
        sys.exit(main())
