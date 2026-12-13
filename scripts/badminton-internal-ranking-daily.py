"""Private daily ranking projection from existing Rallybook archive; no network or public writes."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent
M = runpy.run_path(str(ROOT / 'badmintonstatistics-daily-map-builder.py'))
O = M['O']
P = M['P']

def project(db, board, registry, day, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    db = P['private_path'](db)
    if not db.is_file():
        raise ValueError('ranking_archive_missing')
    partial = []
    report, mapping = M['build'](board, registry, day, now, collect_partial=partial)
    records = []
    O['project'](db, board, mapping, day, now, collect=records)
    # One-sided verified identity may be evaluated independently.
    extra = []
    O['A']['review'](db, dict(profile=mapping['profile'], fixtures=partial),
                     now, collect=extra, allow_partial=True)
    rows = {r['id']: r for r in board['matches']}
    for c in extra:
        row = rows[c['fixtureId']]
        prior = row.get('bstatsReferenceRanks')
        # Do not combine existing cells and a new observation.
        if prior is not None and (not isinstance(prior,list) or len(prior)!=2 or prior[('A','B').index(c['side'])] is not None):
            continue
        records.append(dict(fixtureId=c['fixtureId'], side=c['side'],
            binding={k:row[k] for k in O['FIELDS']}, source=c['source'],
            observedAt=c['observedAt'], rankingType=c['rankingType'],
            officialRankingVerified=False, referenceRank=c['referenceRank'],
            referencePoints=c['referencePoints']))
    keys = [(r['fixtureId'],r['side']) for r in records]
    if len(keys)!=len(set(keys)):
        raise ValueError('duplicate_candidate')
    n=len(rows)
    columns={}
    for side in ('A','B'):
        for field in ('referenceRank','referencePoints'):
            available=sum(r['side']==side and field in r for r in records)
            columns[field+side]=dict(eligible=n,newCandidates=available,
                candidatePct=round(100*available/n,2) if n else None,
                additionalTo90=max(0,(9*n+9)//10-available))
    return dict(status='private_internal_daily_projection',date=day.isoformat(),
        rows=n,columns=columns,mapping=report,requestsAttempted=0,
        publicationEnabled=False,officialRankingVerified=False), records

def self_test():
    import tempfile
    now=dt.datetime(2026,12,13,8,tzinfo=dt.timezone.utc)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-13T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[
        dict(provider='Scores24',discipline='MS',sideId='a',sourceMemberIds=['101'],
             approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        O['A']['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes()
        report,records=project(db,board,registry,day,now)
        assert len(records)==1 and records[0]['side']=='A'
        assert report['columns']['referenceRankA']['candidatePct']==100
        assert report['columns']['referenceRankB']['additionalTo90']==1
        assert db.read_bytes()==before
    print('PASS: offline one-sided internal ranking projection')

def main():
    p=argparse.ArgumentParser()
    for name in ('db','registry','board'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(O['BKK']).date())
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:
            raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        report,_=project(a.db,O['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private internal ranking projection unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
