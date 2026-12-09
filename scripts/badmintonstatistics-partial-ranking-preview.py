"""Opt-in private one-sided rank/points preview; full fixture map remains unchanged."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
M=runpy.run_path(str(ROOT/'badmintonstatistics-daily-map-builder.py'))
O=M['O']
A=O['A']
P=M['P']

def preview(db,board,registry,day,now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    partial=[]
    report,_=M['build'](board,registry,day,now,collect_partial=partial)
    candidates=[]
    ranks=A['review'](db,dict(profile='reviewed-bstats-member-map-v1',fixtures=partial),
        now,collect=candidates,allow_partial=True)
    rows={r['id']:r for r in board['matches']}
    metrics={f'{field}{side}':collections.Counter(eligible=len(rows)) for field in ('referenceRank','referencePoints') for side in ('A','B')}
    for c in candidates:
        r=rows[c['fixtureId']]
        side=c['side']
        existing=r.get('bstatsReferenceRanks')
        valid=existing is None or isinstance(existing,list) and len(existing)==2
        prior=existing[('A','B').index(side)] if valid and existing is not None else None
        for field in ('referenceRank','referencePoints'):
            m=metrics[field+side]
            m['candidate']+=1
            if not valid or (prior is not None and not isinstance(prior,dict)):m['invalid_existing']+=1
            elif prior and prior.get(field) is not None:m['preserved_non_null']+=1
            elif prior and any(prior.get(k)!=c[k] for k in ('source','observedAt','rankingType')):m['provenance_conflict']+=1
            elif prior and any(prior.get(k) is not None and (type(prior[k]) is not int or prior[k]!=c[k]) for k in ('referenceRank','referencePoints')):m['existing_value_conflict']+=1
            else:m['fillable']+=1
    for m in metrics.values():
        m['no_candidate']=m['eligible']-m['candidate']
    return dict(status='private_partial_ranking_preview',date=day.isoformat(),fixtureRows=len(rows),
        fullMappedFixtures=report['mappedFixtureRows'],partialReviewedFixtures=len(partial),
        rankReview=ranks,columns={k:dict(v) for k,v in metrics.items()},
        potentialAdditionalCells=sum(m['fillable'] for m in metrics.values()),
        oppositeIdentityVerified=False,officialRankingVerified=False,publicationEnabled=False,
        sourceWrites=0,requestsAttempted=0,previewOnly=True)

def self_test():
    now=dt.datetime(2026,12,9,8,tzinfo=dt.timezone.utc)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-09T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    def binding(side,member):
        return dict(provider='Scores24',discipline='MS',sideId=side,sourceMemberIds=[member],
            approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[binding('a','101')])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>100</td><td>100</td></tr></table>'.replace('<td>100</td><td>100</td>','<td>MS</td><td>100</td>')
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes()
        original=json.dumps(board,sort_keys=True)
        r=preview(db,board,registry,day,now)
        assert r['fullMappedFixtures']==0 and r['partialReviewedFixtures']==1
        assert r['potentialAdditionalCells']==2 and r['columns']['referenceRankB']['fillable']==0
        assert preview(db,dict(board,matches=[dict(row,aId='other')]),registry,day,now)['potentialAdditionalCells']==0
        assert preview(db,dict(board,matches=[dict(row,bId='a')]),registry,day,now)['potentialAdditionalCells']==0
        assert preview(db,dict(board,matches=[dict(row,categoryBasis='conflicting_native_match_category')]),registry,day,now)['potentialAdditionalCells']==0
        full=dict(registry,bindings=[binding('a','101'),binding('b','202')])
        assert preview(db,board,full,day,now)['partialReviewedFixtures']==0
        prior=dict(referenceRank=99,referencePoints=None,source='BadmintonStatistics',
            observedAt=now.isoformat(timespec='microseconds'),rankingType='unified_or_unspecified')
        r=preview(db,dict(board,matches=[dict(row,bstatsReferenceRanks=[prior,None])]),registry,day,now)
        assert r['columns']['referencePointsA']['existing_value_conflict']==1 and r['potentialAdditionalCells']==0
        assert json.dumps(board,sort_keys=True)==original and db.read_bytes()==before
    print('PASS: one-sided reviewed rank/points preview, no full-map changes, existing values and archive preserved')

def main():
    p=argparse.ArgumentParser()
    for field in ('db','board','registry'):p.add_argument('--'+field,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        print(json.dumps(preview(a.db,O['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError,sqlite3.Error):
        print('Private partial ranking preview unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
