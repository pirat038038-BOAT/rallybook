"""Read-only revalidation of private daily A/B reference candidates against current inputs."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-store.py'))
P=S['P']
UTC=dt.timezone.utc

def readiness(source,sidecar,board,mapping,day,now=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None or type(day) is not dt.date:
        raise ValueError('invalid_scope')
    source,sidecar=map(P['private_path'],(source,sidecar))
    if source==sidecar or (sidecar.exists() and source.samefile(sidecar)):
        raise ValueError('distinct_private_paths_required')
    report=dict(status='sidecar_missing',date=day.isoformat(),checkedAt=now.isoformat(),
        storedCandidateSides=0,revalidatedCandidateSides=0,revalidatedCandidateCells=0,
        columns=None,requestsAttempted=0,sourceWrites=0,publicationEnabled=False,
        officialRankingVerified=False,approvedForPublicDisplay=False)
    if not sidecar.exists():return report
    con=sqlite3.connect(sidecar.as_uri()+'?mode=ro',uri=True,timeout=10)
    try:
        con.execute('BEGIN')
        run=con.execute('SELECT profile,evaluated_at,board_digest,map_digest,candidate_count,cell_count FROM reference_runs WHERE date=?',(day.isoformat(),)).fetchone()
        rows=con.execute('SELECT fixture_id,side,payload FROM reference_candidates WHERE date=?',(day.isoformat(),)).fetchall()
        if run is None:
            if rows:raise ValueError('orphan_sidecar_candidates')
            return dict(report,status='date_not_evaluated')
        profile,stamp,bhash,mhash,n,cells=run
        observed=S['O']['A']['aware'](stamp)
        if profile!=S['PROFILE'] or observed>now or type(n) is not int or n<0 or type(cells) is not int or cells<0 or len(rows)!=n:
            raise ValueError('invalid_sidecar_run')
        report['storedCandidateSides']=n
        report['evaluatedAt']=stamp
        if bhash!=S['digest'](board) or mhash!=S['digest'](mapping):
            return dict(report,status='inputs_changed_refresh_required')
        stored={}
        for ident,side,payload in rows:
            r=json.loads(payload)
            if not isinstance(r,dict) or r.get('fixtureId')!=ident or r.get('side')!=side or side not in ('A','B') or (ident,side) in stored:
                raise ValueError('invalid_stored_candidate')
            stored[ident,side]=r
        count=sum(sum(k in r for k in ('referenceRank','referencePoints')) for r in stored.values())
        if count!=cells:raise ValueError('sidecar_cell_count_mismatch')
        fresh=[]
        preview=S['O']['project'](source,board,mapping,day,now,collect=fresh)
        expected={(r['fixtureId'],r['side']):r for r in fresh}
        if len(expected)!=len(fresh):raise ValueError('duplicate_projection')
        # Exact canonical comparison (including type, value, binding, observation)
        # ensures new or disappeared candidates and modified records fail closed.
        same={key for key in stored.keys() & expected.keys() if S['encode'](stored[key])==S['encode'](expected[key])}
        report['changedCandidateSides']=len(stored.keys() & expected.keys())-len(same)
        report['removedCandidateSides']=len(stored.keys()-expected.keys())
        report['newCandidateSides']=len(expected.keys()-stored.keys())
        if len(same)!=len(stored) or len(same)!=len(expected):
            return dict(report,status='source_or_freshness_changed_refresh_required')
        counts=collections.Counter(k+r['side'] for r in stored.values() for k in ('referenceRank','referencePoints') if k in r)
        total=preview['fixtureRows']
        report['columns']={k:dict(eligible=total,revalidated=counts[k],
            coveragePct=round(100*counts[k]/total,2) if total else None) for k in ('referenceRankA','referenceRankB','referencePointsA','referencePointsB')}
        return dict(report,status='private_candidates_revalidated' if n else 'no_eligible_reference_candidates',
                    revalidatedCandidateSides=n,revalidatedCandidateCells=cells)
    finally:con.close()

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture-test',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    fixture=dict(fixtureId=row['id'],discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],
        kickoff=row['start'],binding={k:row[k] for k in S['O']['FIELDS']})
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    mapping=dict(profile='reviewed-bstats-member-map-v1',date=day.isoformat(),fixtures=[fixture])
    def html(rank):
        return '<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>'+str(rank)+'</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        source,sidecar=[pathlib.Path(td)/n for n in ('source.sqlite','reference.sqlite')]
        assert readiness(source,sidecar,board,mapping,day,now)['status']=='sidecar_missing'
        assert not sidecar.exists()
        S['O']['A']['H']['ingest'](source,html(1),'ranking',P['BASE']+'Rankings',now,now)
        S['refresh'](source,sidecar,board,mapping,day,now)
        before=(source.read_bytes(),sidecar.read_bytes())
        r=readiness(source,sidecar,board,mapping,day,now)
        assert r['status']=='private_candidates_revalidated' and r['revalidatedCandidateCells']==2
        assert r['columns']['referenceRankA']['coveragePct']==100 and r['columns']['referenceRankB']['coveragePct']==0
        assert not r['approvedForPublicDisplay'] and 'fixture-test' not in json.dumps(r)
        assert readiness(source,sidecar,dict(board,matches=[dict(row,bId='changed')]),mapping,day,now)['status']=='inputs_changed_refresh_required'
        assert (source.read_bytes(),sidecar.read_bytes())==before
        later=now+dt.timedelta(minutes=1)
        S['O']['A']['H']['ingest'](source,html(2),'ranking',P['BASE']+'Rankings',later,later)
        r=readiness(source,sidecar,board,mapping,day,later)
        assert r['status']=='source_or_freshness_changed_refresh_required' and r['changedCandidateSides']==1
        assert r['revalidatedCandidateCells']==0
        S['refresh'](source,sidecar,board,mapping,day,later)
        assert readiness(source,sidecar,board,mapping,day,later)['revalidatedCandidateCells']==2
        with sqlite3.connect(sidecar) as c:c.execute('UPDATE reference_runs SET cell_count=999')
        try:readiness(source,sidecar,board,mapping,day,later)
        except ValueError:pass
        else:raise AssertionError('corrupt cell count accepted')
    print('PASS: read-only revalidation, current source comparison, exact input fingerprints and integrity checks')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','reference-db','board','fixture-map'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        path=P['private_path'](a.fixture_map)
        with path.open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        report=readiness(a.db,a.reference_db,S['O']['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date)
        print(json.dumps(report,sort_keys=True))
        return 0 if report['status'] in ('private_candidates_revalidated','no_eligible_reference_candidates') else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private daily reference readiness unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
