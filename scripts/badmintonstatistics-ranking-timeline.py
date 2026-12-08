"""Read-only Unified Rankings observation timeline; not BWF publication history."""
import argparse
import datetime as dt
import json
import pathlib
import re
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
H=runpy.run_path(str(ROOT/'badmintonstatistics-history.py'))
UTC=dt.timezone.utc
CATS={'MS','WS','MD','WD','XD'}
MAX_SAFE=9007199254740991

def identity(category,ids):
    n=1 if category in ('MS','WS') else 2
    if category not in CATS or not isinstance(ids,list) or len(ids)!=n or any(not isinstance(i,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',i) for i in ids) or len(set(ids))!=n:
        raise ValueError('invalid_native_identity')
    return category,tuple(sorted(ids))

def timeline(db,category,member_ids,now=None):
    key=identity(category,member_ids)
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None:raise ValueError('invalid_time')
    # Hold a read transaction across validation and data selection.
    con=sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.scope='ranking'
            AND s.row_count!=(SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_rank_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE r.scope='ranking' AND NOT EXISTS(
            SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_rank_candidates')
        points=[];previous=None;observations=0;missing=0
        for stamp,kind,count in con.execute("SELECT observed_at,kind,row_count FROM bstats_snapshots WHERE scope='ranking' ORDER BY observed_at"):
            t=dt.datetime.fromisoformat(stamp)
            if t.tzinfo is None or t>now or t.utcoffset()!=dt.timedelta(0) or t.isoformat(timespec='microseconds')!=stamp or kind!='ranking' or type(count) is not int or count<1:
                raise ValueError('invalid_rank_snapshot')
            observations+=1;found=None
            for (payload,) in con.execute("SELECT payload FROM bstats_candidates WHERE scope='ranking' AND observed_at=?",(stamp,)):
                row=json.loads(payload)
                rid=identity(row['category'],row['sourceMemberIds'])
                if rid!=key:continue
                if found is not None:raise ValueError('duplicate_rank_identity')
                rank,score=row['rank'],row['points']
                if type(rank) is not int or not 1<=rank<=MAX_SAFE or type(score) is not int or not 0<=score<=MAX_SAFE or row.get('rankingType')!='unified_or_unspecified' or row.get('publishedDate') is not None:
                    raise ValueError('invalid_rank_candidate')
                found=(rank,score)
            item={'observedAt':stamp,'rank':None,'points':None,'rankChange':None,'pointsChange':None}
            if found is None:
                missing+=1;previous=None
            else:
                item.update(rank=found[0],points=found[1])
                if previous is not None:
                    item.update(rankChange=previous[0]-found[0],pointsChange=found[1]-previous[1])
                previous=found
            points.append(item)
        return dict(status='private_ranking_timeline',category=category,observations=observations,
                    observedRows=observations-missing,missingObservations=missing,series=points,
                    rankingType='unified_or_unspecified',officialRankingVerified=False,
                    officialPublicationDatesAvailable=False,publicationEnabled=False,requestsAttempted=0)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    url=H['P']['BASE']+'Rankings'
    def row(ids,rank,points,cat='MD'):
        links=' '.join(f'<a href="/Player?playerid={i}">Test {i}</a>' for i in ids)
        return f'<tr><td>{links}</td><td>{rank}</td><td>{cat}</td><td>{points}</td></tr>'
    def board(*rows):
        return '<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+''.join(rows)+'</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'history.sqlite'
        for offset,html in enumerate((board(row(['1','2'],5,100)),board(row(['2','1'],3,130)),
                board(row(['1','3'],1,200)),board(row(['1','2'],4,120)),board(row(['1','2'],4,140)))):
            t=now+dt.timedelta(days=offset)
            assert H['ingest'](db,html,'ranking',url,t,t)['inserted']==1
        before=db.read_bytes()
        result=timeline(db,'MD',['2','1'],now+dt.timedelta(days=4))
        assert result['observedRows']==4 and result['missingObservations']==1
        assert [(r['rankChange'],r['pointsChange']) for r in result['series']]==[(None,None),(2,30),(None,None),(None,None),(0,20)]
        assert not result['officialRankingVerified'] and db.read_bytes()==before
        assert timeline(db,'MD',['1','9'],now+dt.timedelta(days=4))['observedRows']==0
        try:timeline(db,'MD',['1','1'],now)
        except ValueError:pass
        else:raise AssertionError('invalid pair accepted')
        try:timeline(db,'MD',['1','2'],now)
        except ValueError:pass
        else:raise AssertionError('future archive accepted')
    print('PASS: ordered observation timeline, exact doubles membership, missing gaps, read-only archive')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--category',choices=sorted(CATS),required=True)
    p.add_argument('--member-id',action='append',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        report=timeline(H['P']['private_path'](a.db),a.category,a.member_id)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        print('Private ranking timeline unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
