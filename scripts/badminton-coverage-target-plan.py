"""Quantify the exact cell/fixture shortfall to 90% of the stored daily board."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
Q=runpy.run_path(str(ROOT/'scripts/badminton-daily-column-check.py'))
I=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-board-identity-readiness.py'))
BKK=Q['BKK']
RANKS=('rankA','rankB','rankPointsA','rankPointsB')

def target(eligible,available):
    if type(eligible) is not int or type(available) is not int or not 0<=available<=eligible:raise ValueError('invalid_coverage_counts')
    required=(eligible*9+9)//10
    return dict(eligible=eligible,available=available,targetCount=required,
        additionalRequired=max(0,required-available),
        targetMet=available>=required if eligible else None,
        coveragePct=round(100*available/eligible,2) if eligible else None)

def plan(board,sidecar,day,now):
    daily=Q['audit'](board,sidecar,day,now)
    identity=I['audit'](board,day,now)
    n=daily['rows']
    if identity['fixtureRows']!=n:raise ValueError('board_count_mismatch')
    columns={c['column']:target(c['eligible'],c['available']) for c in daily['columns']}
    if len(columns)!=len(daily['columns']):raise ValueError('duplicate_column')
    category=columns['category']
    if category['available']!=n-identity['fixtureCategories']['unknown']:raise ValueError('category_count_mismatch')
    providers=[]
    for p in daily['providers']:
        data={c['column']:target(c['eligible'],c['available']) for c in p['columns']}
        providers.append(dict(provider=p['provider'],fixtureRows=p['rows'],category=data['category'],
            rankingColumns={k:data[k] for k in RANKS},
            taskGroups={k:dict(v,**target(v['eligibleCells'],v['eligibleCells']-v['missingCells'])) for k,v in p['taskGapCounts'].items()}))
    for k in ('eligible','available'):
        if sum(p['category'][k] for p in providers)!=category[k]:raise ValueError('provider_partition_mismatch')
        for col in RANKS:
            if sum(p['rankingColumns'][col][k] for p in providers)!=columns[col][k]:raise ValueError('rank_partition_mismatch')
    # Existing category-known fixtures are the prerequisite scope, not a
    # promise that identities or rankings can actually be recovered.
    known=n-identity['fixtureCategories']['unknown']
    rank_scope={}
    for col in RANKS:
        c=columns[col]
        if c['eligible']!=n:raise ValueError('unexpected_rank_denominator')
        rank_scope[col]=dict(maximumIfAllKnownCategoriesFilled=known,
            additionalCategoryKnownFixturesNeeded=max(0,c['targetCount']-known),
            actualRankCellsMissing=c['eligible']-c['available'])
    tasks={k:dict(v,**target(v['eligibleCells'],v['eligibleCells']-v['missingCells'])) for k,v in daily['taskGapCounts'].items()}
    priority=sorted((k for k,v in columns.items() if v['additionalRequired']>0),
        key=lambda k:(-columns[k]['additionalRequired'],k))
    return dict(status='stored_badminton_coverage_target_plan',date=day.isoformat(),
        boardAttemptedAt=daily['boardAttemptedAt'],fixtureRows=n,targetPct=90,
        columns=columns,columnsBelowTarget=priority,columnsWithoutEligibleRows=[k for k,v in columns.items() if v['targetMet'] is None],
        taskGroups=tasks,providers=providers,rankingCategoryPrerequisite=rank_scope,
        structuralIdentityEligibleSideOccurrences=identity['eligibleSideOccurrences'],
        actualApprovedRegistryInspected=False,actualSourceArchiveInspected=False,
        theoreticalCategoryCeilingNotForecast=True,worldwideCoveragePct=None,
        actualRankWrites=0,actualCategoryWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,15,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        a='Test Alpha',b='Test Beta',start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    rows=[dict(row,id=str(i)) for i in range(10)]
    rows[-1]=dict(rows[-1],gender=None,provider='Betapilive')
    board=dict(sport='badminton',date=day.isoformat(),matches=rows)
    before=json.dumps(board,sort_keys=True)
    r=plan(board,None,day,now)
    assert r['columns']['category']['targetMet'] is True
    assert r['columns']['rankA']['additionalRequired']==9
    assert r['rankingCategoryPrerequisite']['rankA']['additionalCategoryKnownFixturesNeeded']==0
    assert r['rankingCategoryPrerequisite']['rankA']['maximumIfAllKnownCategoriesFilled']==9
    rows[-2]=dict(rows[-2],gender=None)
    assert plan(board,None,day,now)['rankingCategoryPrerequisite']['rankA']['additionalCategoryKnownFixturesNeeded']==1
    assert target(145,55)['additionalRequired']==76
    assert target(145,0)['targetCount']==131
    assert target(0,0)['targetMet'] is None
    assert plan(dict(board,matches=[]),None,day,now)['fixtureRows']==0
    assert json.dumps(dict(board,matches=[*rows[:-2],dict(rows[-2],gender='men'),rows[-1]]),sort_keys=True)==before
    print('PASS: exact integer target counts, provider partitions, empty eligibility, category prerequisite and no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/(a.date.isoformat()+'.json.gz'))
    path=ROOT/'dist/sports-detail/badminton/ranks'/(a.date.isoformat()+'.json.gz')
    print(json.dumps(plan(board,Q['read'](path) if path.exists() else None,a.date,dt.datetime.now(BKK)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
