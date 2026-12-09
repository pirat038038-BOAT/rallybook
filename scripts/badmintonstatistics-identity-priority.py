"""Hypothetical mapping review priorities; never persist or approve a binding."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
H=runpy.run_path(str(ROOT/'badmintonstatistics-identity-history-review.py'))
M=H['M']
P=H['P']
UTC=dt.timezone.utc

def priority(db,board,registry,day,now=None,*,collect=None):
    now=now or dt.datetime.now(UTC)
    records=[]
    evidence=H['review'](db,board,registry,day,now,collect=records)
    baseline_report,baseline=M['build'](board,registry,day,now)
    def key(r):return r['provider'],r['discipline'],r['sideId']
    eligible={key(r):r for r in records if r['historyStatus']=='history_name_and_members_agree'}
    if len({key(r) for r in records})!=len(records):raise ValueError('duplicate_review_candidate')
    # A counterfactual registry is local to this function, used only to exercise
    # the same mapping guards. Neither it nor its generated map can be exported.
    hypothetical=dict(registry,bindings=registry['bindings']+[
        dict(provider=r['provider'],discipline=r['discipline'],sideId=r['sideId'],
             sourceMemberIds=r['sourceMemberIds'],approved=True,reviewedAt=now.isoformat(),
             evidence='hypothetical review simulation only') for r in eligible.values()])
    _,projected=M['build'](board,hypothetical,day,now)
    already={r['fixtureId'] for r in baseline['fixtures']}
    later={r['fixtureId']:r for r in projected['fixtures']}
    if not already.issubset(later):raise ValueError('hypothetical_mapping_regression')
    unlocked=set(later)-already
    patches=[]
    overlay=M['O']['project'](db,board,projected,day,now,collect=patches)
    baseline_patches=[]
    M['O']['project'](db,board,baseline,day,now,collect=baseline_patches)
    def cell_keys(rows):
        return {(r['fixtureId'],r['side'],k) for r in rows for k in ('referenceRank','referencePoints') if k in r}
    existing_cells=cell_keys(baseline_patches)
    simulated_cells=cell_keys(patches)
    if not existing_cells.issubset(simulated_cells):raise ValueError('hypothetical_cell_regression')
    new_cells=simulated_cells-existing_cells
    cells_per_fixture=collections.Counter(f for f,_,_ in new_cells)
    impacts=collections.defaultdict(collections.Counter)
    single=joint=0
    for fid in unlocked:
        f=later[fid]
        b=f['binding']
        deps={(b['provider'],f['discipline'],b[k]) for k in ('aId','bId')} & eligible.keys()
        if not deps:raise ValueError('missing_hypothetical_dependency')
        direct=len(deps)==1
        single+=int(direct);joint+=int(not direct)
        for k in deps:
            impacts[k]['directFixtures' if direct else 'jointFixtures']+=1
            impacts[k]['potentialReferenceCells']+=cells_per_fixture[fid]
    ordered=[]
    for r in records:
        k=key(r)
        m=impacts[k]
        supported=k in eligible
        item=dict(r,priorityGroup='corroborated_review' if supported else 'additional_evidence_required',
                  directFixtures=m['directFixtures'],jointFixtures=m['jointFixtures'],
                  potentialReferenceCells=m['potentialReferenceCells'],approved=False)
        ordered.append(item)
    ordered.sort(key=lambda r:(r['priorityGroup']!='corroborated_review',
        -r['directFixtures'],-r['potentialReferenceCells'],-r['jointFixtures'],
        -r['matchingEditionCount'],-r['affectedSideOccurrences'],key(r)))
    if collect is not None:collect.extend(ordered)
    total=baseline_report['fixtureRows']
    cols={}
    for field in ('referenceRank','referencePoints'):
        for side in ('A','B'):
            before=sum(s==side and k==field for _,s,k in existing_cells)
            gain=sum(s==side and k==field for _,s,k in new_cells)
            cols[field+side]=dict(eligible=total,fillableBefore=before,hypotheticallyAdded=gain,
                hypotheticalFillableAfter=before+gain,
                hypotheticalCoveragePct=round(100*(before+gain)/total,2) if total else None)
    return dict(status='private_identity_review_priority',date=day.isoformat(),fixtureRows=total,
        candidateCount=len(records),corroboratedReviewCandidates=len(eligible),
        candidatesWithProjectedImpact=sum(r['directFixtures']+r['jointFixtures']>0 for r in ordered),
        mappedFixturesBefore=len(already),hypotheticallyMappedFixtures=len(later),
        hypotheticalNewFixtures=len(unlocked),singleReviewDependencyFixtures=single,
        jointReviewDependencyFixtures=joint,hypotheticalNewReferenceCells=len(new_cells),
        columns=cols,historyOutcomes=evidence['historyOutcomes'],
        hypotheticalOnly=True,automaticApprovalEnabled=False,identityIndependentlyVerified=False,
        officialRankingVerified=False,publicationEnabled=False,requestsAttempted=0,sourceWrites=0)

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        a='Test A',b='Test B',start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    def link(i,n):return f'<a href="/Player?playerid={i}">{n}</a>'
    a,b=link('101','Test A'),link('202','Test B')
    ranking='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'+''.join('<tr><td>'+x+'</td><td>1</td><td>MS</td><td>100</td></tr>' for x in (a,b))+'</table>'
    match='<table><tr>'+''.join('<th>'+h+'</th>' for h in P['MATCH_HEADER'])+'</tr><tr><td>MS</td></tr><tr>'+''.join('<td>'+v+'</td>' for v in ('Final','-',a,'21-19 / 21-18',b,'-','45'))+'</tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        ingest=H['T']['H']['ingest']
        ingest(db,ranking,'ranking',P['BASE']+'Rankings',now,now)
        r=priority(db,board,registry,day,now)
        assert r['hypotheticalNewFixtures']==0 and r['candidateCount']==2
        ingest(db,match,'matches',P['BASE']+'Tournament?tournamentid=ONE',now,now)
        before=db.read_bytes()
        original=json.dumps(registry,sort_keys=True)
        queue=[]
        r=priority(db,board,registry,day,now,collect=queue)
        assert r['jointReviewDependencyFixtures']==1 and r['singleReviewDependencyFixtures']==0
        assert r['hypotheticalNewReferenceCells']==4 and r['hypotheticallyMappedFixtures']==1
        assert all(x['approved'] is False and x['jointFixtures']==1 for x in queue)
        assert r['columns']['referenceRankA']['hypotheticalCoveragePct']==100
        approved=dict(registry,bindings=[dict(provider='Scores24',discipline='MS',sideId='a',
            sourceMemberIds=['101'],approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
        r=priority(db,board,approved,day,now)
        assert r['singleReviewDependencyFixtures']==1 and r['jointReviewDependencyFixtures']==0
        assert db.read_bytes()==before and json.dumps(registry,sort_keys=True)==original
        assert 'Test A' not in json.dumps(r) and not r['publicationEnabled']
    print('PASS: hypothetical review priorities, unique fixture/cell gains, joint dependency and no approval writes')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-review')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        records=[]
        report=priority(a.db,M['O']['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date,collect=records)
        if a.output_review:
            with P['private_path'](a.output_review).open('x',encoding='utf-8') as f:
                json.dump(dict(profile='bstats-prioritized-identity-review-v1',date=a.date.isoformat(),candidates=records),f,sort_keys=True)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private identity priority review unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
