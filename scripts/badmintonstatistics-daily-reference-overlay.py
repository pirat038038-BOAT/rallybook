"""Private, missing-only daily reference rank overlay, not an official rank import."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
A=runpy.run_path(str(ROOT/'badmintonstatistics-ab-ranking-review.py'))
Q=runpy.run_path(str(ROOT/'badminton-daily-column-check.py'))
P=A['P']
BKK=dt.timezone(dt.timedelta(hours=7))
FIELDS=Q['FIELDS']

def project(db,board,mapping,day,now=None,*,collect=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None or type(day) is not dt.date:raise ValueError('invalid_scope')
    date=day.isoformat()
    if not isinstance(board,dict) or board.get('sport')!='badminton' or board.get('date')!=date or not isinstance(board.get('matches'),list):raise ValueError('invalid_board')
    if not isinstance(mapping,dict) or mapping.get('profile')!='reviewed-bstats-member-map-v1' or mapping.get('date')!=date or not isinstance(mapping.get('fixtures'),list):raise ValueError('invalid_map')
    indexed=collections.defaultdict(list)
    for f in mapping['fixtures']:
        if not isinstance(f,dict) or not isinstance(f.get('fixtureId'),str) or not f['fixtureId']:raise ValueError('invalid_mapping')
        indexed[f['fixtureId']].append(f)
    matched=[]
    rows={}
    reasons=collections.Counter()
    for r in board['matches']:
        if not isinstance(r,dict) or r.get('date')!=date or not isinstance(r.get('id'),str) or not r['id'] or r['id'] in rows:raise ValueError('invalid_board_row')
        rows[r['id']]=r
        if r.get('sourceConflicts') or r.get('supplemental'):
            reasons['fixture_conflict_or_supplemental']+=1;continue
        maps=indexed.get(r['id'],[])
        if len(maps)!=1:
            reasons['mapping_missing' if not maps else 'mapping_ambiguous']+=1;continue
        f=maps[0]
        if not all(k in r for k in FIELDS) or f.get('binding')!={k:r[k] for k in FIELDS}:
            reasons['binding_mismatch']+=1;continue
        try:
            kickoff=A['aware'](r['start'])
            if kickoff.astimezone(BKK).date()!=day or A['aware'](f['kickoff'])!=kickoff:raise ValueError('kickoff_mismatch')
            if Q['Q']['game_category'](r)!=f['discipline']:raise ValueError('category_mismatch')
        except (ValueError,TypeError,KeyError):
            reasons['date_or_category_mismatch']+=1;continue
        matched.append(f)
    candidates=[]
    review=A['review'](db,dict(profile=mapping['profile'],fixtures=matched),now,collect=candidates)
    metrics={f'{field}{side}':collections.Counter() for field in ('referenceRank','referencePoints') for side in ('A','B')}
    by_id={(c['fixtureId'],c['side']):c for c in candidates}
    # Only the separate reference namespace is eligible. Never alter bwfRanks,
    # official ranking sidecars, existing non-null cells or source fixture rows.
    for ident,r in rows.items():
        existing=r.get('bstatsReferenceRanks')
        valid_container=existing is None or (isinstance(existing,list) and len(existing)==2)
        for i,side in enumerate(('A','B')):
            prior=existing[i] if valid_container and existing is not None else None
            valid_prior=valid_container and (prior is None or isinstance(prior,dict))
            c=by_id.get((ident,side))
            patch={}
            for field in ('referenceRank','referencePoints'):
                m=metrics[field+side]
                m['eligible']+=1
                if not valid_prior:m['invalid_existing']+=1;continue
                v=prior.get(field) if prior else None
                if v is not None:
                    m['preserved_non_null']+=1;continue
                if c is None:m['no_candidate']+=1;continue
                # Do not mix fields from unrelated observations.
                if prior and any(prior.get(k)!=c[k] for k in ('source','observedAt','rankingType')):
                    m['provenance_conflict']+=1;continue
                if prior and any(prior.get(k) is not None and (type(prior[k]) is not int or prior[k]!=c[k]) for k in ('referenceRank','referencePoints')):
                    m['existing_value_conflict']+=1;continue
                m['fillable']+=1
                patch[field]=c[field]
            if patch and collect is not None:
                collect.append(dict(fixtureId=ident,side=side,binding={k:r[k] for k in FIELDS},
                    source=c['source'],observedAt=c['observedAt'],rankingType=c['rankingType'],
                    officialRankingVerified=False,**patch))
    return dict(status='private_daily_reference_preview',date=date,fixtureRows=len(rows),reviewedFixtureRows=len(matched),
        fixtureBlockers=dict(reasons),referenceReview=review,columns={k:dict(m) for k,m in metrics.items()},
        sourceWrites=0,requestsAttempted=0,publicationEnabled=False,officialRankingVerified=False,previewOnly=True)

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=dt.timezone.utc)
    day=now.astimezone(BKK).date()
    r=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
           start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    f=dict(fixtureId='fixture',discipline='MS',sourceMemberIdsA=['101'],sourceMemberIdsB=['202'],
           kickoff=r['start'],binding={k:r[k] for k in FIELDS})
    board=dict(sport='badminton',date=day.isoformat(),matches=[r])
    mapping=dict(profile='reviewed-bstats-member-map-v1',date=day.isoformat(),fixtures=[f])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr><tr><td><a href="/Player?playerid=202">Test B</a></td><td>2</td><td>MS</td><td>0</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes()
        original=json.dumps(board,sort_keys=True)
        records=[]
        report=project(db,board,mapping,day,now,collect=records)
        assert report['reviewedFixtureRows']==1 and len(records)==2
        assert report['columns']['referenceRankA']['fillable']==1 and records[1]['referencePoints']==0
        assert json.dumps(board,sort_keys=True)==original and db.read_bytes()==before
        assert not report['officialRankingVerified']
        bad=dict(board,matches=[dict(r,aId='other')])
        assert project(db,bad,mapping,day,now)['fixtureBlockers']=={'binding_mismatch':1}
        prior=dict(referenceRank=5,source='other',observedAt='older',rankingType='other')
        existing=dict(board,matches=[dict(r,bstatsReferenceRanks=[prior,None],bwfRanks=[{'rank':9},None])])
        result=project(db,existing,mapping,day,now)
        assert result['columns']['referenceRankA']['preserved_non_null']==1
        assert result['columns']['referencePointsA']['provenance_conflict']==1
        assert result['columns']['referenceRankB']['fillable']==1
        conflicting=dict(records[0],referenceRank=99,referencePoints=None)
        result=project(db,dict(board,matches=[dict(r,bstatsReferenceRanks=[conflicting,None])]),mapping,day,now)
        assert result['columns']['referencePointsA']['existing_value_conflict']==1
    print('PASS: daily fixture binding, missing-only reference cells, official rank isolation, no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--board',required=True)
    p.add_argument('--fixture-map',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.fixture_map).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        print(json.dumps(project(a.db,Q['read'](pathlib.Path(a.board)),json.loads(raw),a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,A['sqlite3'].Error):
        print('Private daily reference preview unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
