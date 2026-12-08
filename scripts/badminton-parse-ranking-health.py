"""Read-only Parse ranking candidate coverage by latest observation."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(ROOT/'badminton-parse-ranking-staging.py'))
UTC=dt.timezone.utc
DISCIPLINES=S['DISCIPLINES']

def health(db,now=None,*,top=100):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or type(top) is not int or not 1<=top<=1800:
        raise ValueError('invalid_scope')
    path=S['private_path'](db)
    report=dict(status='archive_missing',checkedAt=now.isoformat(),topPerDiscipline=top,
                targetPositions=top*len(DISCIPLINES),requestsAttempted=0,
                publicationEnabled=False,officialDataImported=False,publishedRankingWeekVerified=False,
                latestObservation=None,groups=None,rankCoveragePct=None,pointsCoveragePct=None)
    if not path.exists():return report
    conn=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        conn.execute('BEGIN')
        stamps=[]
        for stamp,count in conn.execute('SELECT observed_at,row_count FROM ranking_candidate_snapshots'):
            parsed=dt.datetime.fromisoformat(stamp)
            if parsed.tzinfo is None or parsed>now or type(count) is not int or count<1:
                raise ValueError('invalid_snapshot')
            if conn.execute('SELECT COUNT(*) FROM ranking_candidate_rows WHERE observed_at=?',(stamp,)).fetchone()[0]!=count:
                raise ValueError('snapshot_count_mismatch')
            stamps.append((parsed,stamp))
        if len({p for p,_ in stamps})!=len(stamps):
            raise ValueError('ambiguous_timestamp')
        if conn.execute('SELECT 1 FROM ranking_candidate_rows r WHERE NOT EXISTS (SELECT 1 FROM ranking_candidate_snapshots s WHERE s.observed_at=r.observed_at) LIMIT 1').fetchone():
            raise ValueError('orphan_rows')
        if not stamps:return dict(report,status='no_archived_observations')
        parsed,stamp=max(stamps)
        groups={d:{} for d in DISCIPLINES}
        for discipline,ident,rank,name,points in conn.execute('SELECT discipline,source_player_id,rank,name,points FROM ranking_candidate_rows WHERE observed_at=?',(stamp,)):
            if discipline not in groups or not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident) or type(rank) is not int or not 1<=rank<=100000 or not isinstance(name,str) or not 1<=len(name.strip())<=200 or (points is not None and (type(points) is not int or points<0)):
                raise ValueError('invalid_candidate_row')
            if rank<=top:groups[discipline].setdefault(rank,[]).append(points)
        def pct(n,d):return round(100*n/d,2)
        result={}
        for d,positions in groups.items():
            unique=[v[0] for v in positions.values() if len(v)==1]
            ranks=len(unique)
            points=sum(v is not None for v in unique)
            ambiguous=sum(len(v)>1 for v in positions.values())
            result[d]=dict(targetPositions=top,unambiguousRankPositions=ranks,pointsPositions=points,
                           ambiguousRankPositions=ambiguous,missingRankPositions=top-ranks,
                           missingPointsPositions=top-points,rankCoveragePct=pct(ranks,top),
                           pointsCoveragePct=pct(points,top))
        total_ranks=sum(v['unambiguousRankPositions'] for v in result.values())
        total_points=sum(v['pointsPositions'] for v in result.values())
        return dict(report,status='private_archive_observed',latestObservation=stamp,
                    ageHours=round((now-parsed).total_seconds()/3600,2),snapshotCount=len(stamps),
                    groups=result,rankCoveragePct=pct(total_ranks,report['targetPositions']),
                    pointsCoveragePct=pct(total_points,report['targetPositions']))
    finally:
        conn.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    row=dict(rank=1,player_name='Synthetic Athlete',player_id='source-1',points=123)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'rank.sqlite'
        assert health(db,now)['status']=='archive_missing' and not db.exists()
        S['stage'](db,dict(status='success',data={d:[row] for d in DISCIPLINES}),now,now)
        r=health(db,now,top=2)
        assert r['rankCoveragePct']==50 and r['pointsCoveragePct']==50
        later=now+dt.timedelta(days=7)
        S['stage'](db,dict(status='success',data={'MS':[row,dict(row,player_id='source-2'),dict(row,player_id='source-3',rank=2,points=None)]}),later,later)
        before=db.read_bytes()
        r=health(db,later,top=2)
        assert r['rankCoveragePct']==10 and r['pointsCoveragePct']==0
        assert r['groups']['MS']['ambiguousRankPositions']==1 and r['groups']['WS']['missingRankPositions']==2
        assert 'Synthetic Athlete' not in json.dumps(r) and db.read_bytes()==before
        try:health(db,now)
        except ValueError:pass
        else:raise AssertionError('future observation accepted')
        with sqlite3.connect(db) as conn:conn.execute('UPDATE ranking_candidate_snapshots SET row_count=99')
        try:health(db,later)
        except ValueError:pass
        else:raise AssertionError('invalid archive accepted')
    print('PASS: ranking and points coverage, five disciplines, no mixed snapshots or source writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--top',type=int,default=100)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        r=health(a.db,top=a.top)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status']=='private_archive_observed' else 1
    except (OSError,ValueError,TypeError,sqlite3.Error):
        print('Private ranking archive invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
