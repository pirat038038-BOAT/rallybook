"""Bulk as-of A/B reference ranking candidates from an authorized private archive."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-timeline.py'))
H=T['H']
P=H['P']
UTC=dt.timezone.utc
MAX_AGE=dt.timedelta(days=7)

def aware(value):
    t=dt.datetime.fromisoformat(value)
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError('timezone_required')
    return t

def review(db,fixture_map,now=None,*,collect=None,allow_partial=False):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:raise ValueError('invalid_clock')
    if not isinstance(fixture_map,dict) or fixture_map.get('profile')!='reviewed-bstats-member-map-v1' or not isinstance(fixture_map.get('fixtures'),list):
        raise ValueError('invalid_fixture_map')
    fixtures=fixture_map['fixtures']
    ids=collections.Counter()
    for f in fixtures:
        if not isinstance(f,dict) or not isinstance(f.get('fixtureId'),str) or not f['fixtureId'].strip():raise ValueError('invalid_fixture')
        ids[f['fixtureId']]+=1
    db=P['private_path'](db)
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        if con.execute("""SELECT 1 FROM bstats_snapshots s WHERE s.scope='ranking' AND s.row_count!=
             (SELECT COUNT(*) FROM bstats_candidates r WHERE r.scope=s.scope AND r.observed_at=s.observed_at) LIMIT 1""").fetchone():
            raise ValueError('inconsistent_archive')
        if con.execute("""SELECT 1 FROM bstats_candidates r WHERE r.scope='ranking' AND NOT EXISTS
             (SELECT 1 FROM bstats_snapshots s WHERE s.scope=r.scope AND s.observed_at=r.observed_at) LIMIT 1""").fetchone():
            raise ValueError('orphan_candidates')
        snapshots=[]
        for stamp,kind,n in con.execute("SELECT observed_at,kind,row_count FROM bstats_snapshots WHERE scope='ranking' ORDER BY observed_at"):
            t=aware(stamp)
            if t>now or t.utcoffset()!=dt.timedelta(0) or t.isoformat(timespec='microseconds')!=stamp or kind!='ranking' or type(n) is not int or n<1:raise ValueError('invalid_snapshot')
            indexed={}
            disputed=set()
            for (raw,) in con.execute("SELECT payload FROM bstats_candidates WHERE scope='ranking' AND observed_at=?",(stamp,)):
                r=json.loads(raw)
                key=T['identity'](r['category'],r['sourceMemberIds'])
                rank,points=r['rank'],r['points']
                if type(rank) is not int or not 1<=rank<=T['MAX_SAFE'] or type(points) is not int or not 0<=points<=T['MAX_SAFE'] or r.get('rankingType')!='unified_or_unspecified' or r.get('publishedDate') is not None:raise ValueError('invalid_rank_row')
                if key in indexed:disputed.add(key)
                indexed[key]=(rank,points)
            for key in disputed:indexed.pop(key)
            snapshots.append((t,stamp,indexed,disputed))
        outcomes=collections.Counter()
        metrics={s:collections.Counter() for s in ('A','B')}
        for f in fixtures:
            reasons=[]
            keys=None
            if ids[f['fixtureId']]!=1:reason='duplicate_fixture'
            else:
                try:
                    def side_key(field):
                        value=f[field]
                        if allow_partial and value is None:return None
                        return T['identity'](f['discipline'],value)
                    a,b=side_key('sourceMemberIdsA'),side_key('sourceMemberIdsB')
                    if a is None and b is None:raise ValueError('no_reviewed_side')
                    if a is not None and b is not None and not set(a[1]).isdisjoint(b[1]):raise ValueError('overlap')
                    cutoff=min(aware(f['kickoff']),now)
                    keys=(a,b)
                    reason=None
                except (ValueError,TypeError,KeyError):reason='invalid_identity_or_kickoff'
            chosen=None
            if reason is None:
                chosen=next((s for s in reversed(snapshots) if s[0]<=cutoff),None)
                if chosen is None:reason='no_snapshot_before_cutoff'
                elif cutoff-chosen[0]>MAX_AGE:reason='stale_snapshot'
            for i,side in enumerate(('A','B')):
                m=metrics[side]
                m['eligible']+=1
                why=reason
                if why is None:
                    key=keys[i]
                    if key is None:why='opposite_side_unmapped'
                    elif key in chosen[3]:why='ambiguous_rank_identity'
                    elif key not in chosen[2]:why='missing_from_selected_snapshot'
                if why is None:
                    rank,points=chosen[2][keys[i]]
                    m['candidate']+=1
                    if collect is not None:
                        collect.append(dict(fixtureId=f['fixtureId'],side=side,referenceRank=rank,
                            referencePoints=points,observedAt=chosen[1],source='BadmintonStatistics',
                            rankingType='unified_or_unspecified',officialRankingVerified=False))
                else:
                    m[why]+=1
                reasons.append(why)
            outcomes['both_sides' if reasons==[None,None] else 'one_side' if reasons.count(None)==1 else 'neither_side']+=1
        return dict(status='reference_ranking_review',fixtureRows=len(fixtures),sideCoverage={
            side:dict(eligible=m['eligible'],candidateRows=m['candidate'],coveragePct=round(100*m['candidate']/m['eligible'],2) if m['eligible'] else None,
                      blockerCounts={k:v for k,v in m.items() if k not in ('eligible','candidate')}) for side,m in metrics.items()},
            fixtureCoverage=dict(outcomes),rankingType='unified_or_unspecified',officialRankingVerified=False,
            officialPublicationDatesAvailable=False,mappingIndependentlyVerified=False,
            requestsAttempted=0,sourceWrites=0,publicationEnabled=False)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    def board(*rows):
        return '<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+''.join(rows)+'</table>'
    def row(ids,rank,points):
        links=' '.join(f'<a href="/Player?playerid={i}">Test {i}</a>' for i in ids)
        return f'<tr><td>{links}</td><td>{rank}</td><td>MD</td><td>{points}</td></tr>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'history.sqlite'
        url=P['BASE']+'Rankings'
        H['ingest'](db,board(row(['1','2'],5,100),row(['3','4'],9,0)),'ranking',url,now,now)
        later=now+dt.timedelta(days=1)
        H['ingest'](db,board(row(['1','2'],3,120)),'ranking',url,later,later)
        f=dict(fixtureId='test',discipline='MD',sourceMemberIdsA=['2','1'],sourceMemberIdsB=['3','4'],kickoff=(now+dt.timedelta(hours=2)).isoformat())
        def mapping(*rows):return dict(profile='reviewed-bstats-member-map-v1',fixtures=list(rows))
        candidates=[]
        before=db.read_bytes()
        report=review(db,mapping(f),later,collect=candidates)
        assert report['fixtureCoverage']=={'both_sides':1}
        assert [(r['referenceRank'],r['referencePoints']) for r in candidates]==[(5,100),(9,0)]
        new=review(db,mapping(dict(f,kickoff=later.isoformat())),later)
        assert new['fixtureCoverage']=={'one_side':1}
        assert new['sideCoverage']['B']['blockerCounts']=={'missing_from_selected_snapshot':1}
        stale=review(db,mapping(dict(f,kickoff=(later+dt.timedelta(days=8)).isoformat())),later+dt.timedelta(days=8))
        assert stale['sideCoverage']['A']['blockerCounts']=={'stale_snapshot':1}
        assert review(db,mapping(f,f),later)['sideCoverage']['A']['blockerCounts']=={'duplicate_fixture':2}
        assert review(db,mapping(dict(f,sourceMemberIdsB=['1','4'])),later)['fixtureCoverage']=={'neither_side':1}
        assert review(db,mapping(dict(f,kickoff=(now-dt.timedelta(seconds=1)).isoformat())),later)['sideCoverage']['A']['blockerCounts']=={'no_snapshot_before_cutoff':1}
        partial=dict(f,sourceMemberIdsB=None)
        assert review(db,mapping(partial),later)['fixtureCoverage']=={'neither_side':1}
        one=[]
        pr=review(db,mapping(partial),later,collect=one,allow_partial=True)
        assert pr['fixtureCoverage']=={'one_side':1} and len(one)==1 and one[0]['side']=='A'
        assert pr['sideCoverage']['B']['blockerCounts']=={'opposite_side_unmapped':1}
        assert review(db,mapping(dict(partial,sourceMemberIdsA=None)),later,allow_partial=True)['fixtureCoverage']=={'neither_side':1}
        assert db.read_bytes()==before and not report['officialRankingVerified']
        assert 'test' not in json.dumps(report)
    print('PASS: as-of A/B references, doubles membership, stale/absent ranks, no lookahead or archive writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--fixture-map',required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.fixture_map).open('rb') as stream:raw=stream.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        print(json.dumps(review(a.db,json.loads(raw)),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private A/B reference ranking review unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
