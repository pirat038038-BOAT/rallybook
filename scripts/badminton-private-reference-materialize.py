"""Materialize missing reference rank/points in a new private board, never official ranks."""
import argparse
import collections
import copy
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-daily-map-builder.py'))
O=M['O'];A=O['A'];P=M['P'];Q=O['Q']
BKK=O['BKK']
FIELDS=('referenceRank','referencePoints')
PROVENANCE=('source','observedAt','rankingType')

def materialize(db,board,registry,day,now=None):
    now=now or dt.datetime.now(BKK)
    Q['audit'](board,None,day,now)
    partial=[]
    mapping_report,mapping=M['build'](board,registry,day,now,collect_partial=partial)
    full=mapping['fixtures']
    combined=full+partial
    by_id={f['fixtureId']:f for f in combined}
    if len(by_id)!=len(combined):raise ValueError('overlapping_full_partial_maps')
    # One archive transaction covers both fully and partially mapped fixtures.
    candidates=[]
    review_report=A['review'](db,dict(profile=mapping['profile'],fixtures=combined),now,
        collect=candidates,allow_partial=True)
    clone=copy.deepcopy(board)
    rows={r['id']:r for r in clone['matches']}
    seen=set()
    metrics={f+s:collections.Counter(eligible=len(rows)) for f in FIELDS for s in ('A','B')}
    filled=0;filled_sides=0
    for c in candidates:
        mid,side=c['fixtureId'],c['side']
        if side not in ('A','B') or (mid,side) in seen:raise ValueError('invalid_candidate')
        seen.add((mid,side))
        row=rows[mid];binding=by_id[mid]
        if binding['binding']!={k:row[k] for k in O['FIELDS']} or binding['sourceMemberIds'+side] is None:raise ValueError('candidate_binding_mismatch')
        if c.get('officialRankingVerified') is not False or c.get('source')!='BadmintonStatistics' or c.get('rankingType')!='unified_or_unspecified':raise ValueError('invalid_reference_provenance')
        if type(c['referenceRank']) is not int or c['referenceRank']<1 or type(c['referencePoints']) is not int or c['referencePoints']<0:raise ValueError('invalid_reference_values')
        i=('A','B').index(side)
        existing=row.get('bstatsReferenceRanks')
        valid=existing is None or isinstance(existing,list) and len(existing)==2
        prior=existing[i] if valid and existing is not None else None
        patch={}
        for field in FIELDS:
            metric=metrics[field+side];metric['candidate']+=1
            if not valid or (prior is not None and not isinstance(prior,dict)):why='invalid_existing'
            elif prior and prior.get(field) is not None:why='preserved_non_null'
            elif prior and (prior.get('officialRankingVerified') is True or any(prior.get(k)!=c[k] for k in PROVENANCE)):why='provenance_conflict'
            elif prior and any(prior.get(k) is not None and (type(prior[k]) is not int or prior[k]!=c[k]) for k in FIELDS):why='existing_value_conflict'
            else:
                why='filled_private_reference'
                patch[field]=c[field]
            metric[why]+=1
        if patch:
            item=dict(prior or {})
            item.update({k:c[k] for k in PROVENANCE},officialRankingVerified=False)
            item.update(patch)
            if existing is None:row['bstatsReferenceRanks']=[None,None]
            row['bstatsReferenceRanks'][i]=item
            filled+=len(patch);filled_sides+=1
    for metric in metrics.values():
        metric['no_candidate']=metric['eligible']-metric['candidate']
        if metric['no_candidate']<0:raise ValueError('candidate_denominator_mismatch')
    # Only reference fields may differ from the input board.
    for old,new in zip(board['matches'],clone['matches']):
        if {k:v for k,v in old.items() if k!='bstatsReferenceRanks'}!={k:v for k,v in new.items() if k!='bstatsReferenceRanks'}:raise ValueError('unexpected_board_mutation')
    # Count only values matching a currently reviewed archive candidate.
    # Existing non-null but conflicting reference values are not coverage.
    verified={k:0 for k in metrics}
    for c in candidates:
        i=('A','B').index(c['side'])
        pair=rows[c['fixtureId']].get('bstatsReferenceRanks')
        item=pair[i] if isinstance(pair,list) and len(pair)==2 else None
        if not isinstance(item,dict) or item.get('officialRankingVerified') is not False or any(item.get(k)!=c[k] for k in PROVENANCE):continue
        for field in FIELDS:
            if type(item.get(field)) is int and item[field]==c[field]:
                verified[field+c['side']]+=1
    coverage={}
    for key,metric in metrics.items():
        n=metric['eligible'];after=verified[key]
        before=after-metric['filled_private_reference']
        if not 0<=before<=after<=n:raise ValueError('reference_coverage_count_mismatch')
        target=(9*n+9)//10
        coverage[key]=dict(eligible=n,before=before,after=after,
            beforePct=round(100*before/n,2) if n else None,
            afterPct=round(100*after/n,2) if n else None,
            targetCount=target,additionalTo90=max(0,target-after),
            targetMet=after>=target if n else None)
    report=dict(status='private_reference_board_materialization',date=day.isoformat(),fixtureRows=len(rows),
        fullMappedFixtures=len(full),partialMappedFixtures=len(partial),registryBindings=mapping_report['registryBindings'],
        mappingSideReasons=mapping_report['sideReasons'],mappingFixtureBlockers=mapping_report['fixtureBlockers'],
        archiveSideCoverage=review_report['sideCoverage'],unresolvedDistinctKeys=mapping_report['unresolvedDistinctKeys'],
        columns={k:dict(v) for k,v in metrics.items()},verifiedReferenceCoverage=coverage,filledPrivateReferenceCells=filled,filledPrivateReferenceSides=filled_sides,
        actualOfficialRankWrites=0,productionWrites=0,requestsAttempted=0,publicationEnabled=False,officialRankingVerified=False)
    return report,clone

def write_private(path,original,clone,report):
    path=P['private_path'](path)
    payload=dict(profile='private-bstats-reference-board-v1',officialRankingVerified=False,publicationEnabled=False,
        originalBoardSha256=hashlib.sha256(json.dumps(original,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        report=report,board=clone)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,sort_keys=True)
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    now=dt.datetime(2026,12,10,8,tzinfo=dt.timezone.utc);day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles',bwfRanks=[None,{'rank':9}])
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    def binding(side,member):
        return dict(provider='Scores24',discipline='MS',sideId=side,sourceMemberIds=[member],
            approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[binding('a','101')])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>0</td></tr><tr><td><a href="/Player?playerid=202">Test Beta</a></td><td>2</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        original=json.dumps(board,sort_keys=True);before=db.read_bytes()
        r,c=materialize(db,board,registry,day,now)
        assert r['partialMappedFixtures']==1 and r['filledPrivateReferenceCells']==2
        assert r['verifiedReferenceCoverage']['referenceRankA']==dict(eligible=1,before=0,after=1,beforePct=0.0,afterPct=100.0,targetCount=1,additionalTo90=0,targetMet=True)
        assert r['verifiedReferenceCoverage']['referenceRankB']['additionalTo90']==1
        assert r['mappingSideReasons']=={'A':{'mapped':1},'B':{'unmapped_side':1}}
        assert r['archiveSideCoverage']['A']['candidateRows']==1
        assert r['archiveSideCoverage']['B']['blockerCounts']=={'opposite_side_unmapped':1}
        assert r['unresolvedDistinctKeys']==1
        assert c['matches'][0]['bstatsReferenceRanks'][0]['referencePoints']==0
        assert c['matches'][0]['bstatsReferenceRanks'][1] is None
        assert c['matches'][0]['bwfRanks']==row['bwfRanks']
        repeat=materialize(db,c,registry,day,now)[0]
        assert repeat['filledPrivateReferenceCells']==0
        assert repeat['verifiedReferenceCoverage']['referencePointsA']['before']==1
        full=dict(registry,bindings=[binding('a','101'),binding('b','202')])
        assert materialize(db,board,full,day,now)[0]['filledPrivateReferenceCells']==4
        assert materialize(db,board,dict(registry,bindings=[]),day,now)[0]['filledPrivateReferenceCells']==0
        prior=dict(c['matches'][0]['bstatsReferenceRanks'][0],referenceRank=99,referencePoints=None)
        conflicting=dict(board,matches=[dict(row,bstatsReferenceRanks=[prior,None])])
        conflict=materialize(db,conflicting,registry,day,now)[0]
        assert conflict['filledPrivateReferenceCells']==0
        assert conflict['verifiedReferenceCoverage']['referenceRankA']['after']==0
        invalid=dict(board,matches=[dict(row,bstatsReferenceRanks=[{'officialRankingVerified':True},None])])
        assert materialize(db,invalid,registry,day,now)[0]['filledPrivateReferenceCells']==0
        out=pathlib.Path(td)/'private-board.json'
        write_private(out,board,c,r)
        saved=out.read_bytes()
        assert json.loads(saved)['board']==c
        try:write_private(out,board,c,r)
        except FileExistsError:pass
        else:raise AssertionError('overwrote output')
        assert out.read_bytes()==saved and db.read_bytes()==before
        assert json.dumps(board,sort_keys=True)==original
    print('PASS: approved full/partial mapping, missing-only private rank/points, zero points, official fields preserved, exclusive output')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-private',help='New private JSON envelope; omit for preview only')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    board=Q['read'](pathlib.Path(a.board))
    report,clone=materialize(a.db,board,json.loads(raw),a.date)
    if a.output_private:
        write_private(a.output_private,board,clone,report)
        report['privateBoardWritten']=True
    else:report['privateBoardWritten']=False
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
