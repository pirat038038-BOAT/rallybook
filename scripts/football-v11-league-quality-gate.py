"""Conservative league quality gates: observed archive metrics, never full-world completion."""
import collections
import csv
import json
import math
import pathlib
import sys

def band(v):
    if v is None:return 'unknown'
    if type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=100:raise ValueError('Invalid coverage')
    return '100' if v==100 else '95–<100' if v>=95 else '90–<95' if v>=90 else '70–<90' if v>=70 else '50–<70' if v>=50 else '<50'

def evaluate(l,alias_ids):
    h=l['historyCoverage'];r=l['historicalRanks'];d=l['detailCoverage']['coveragePct']
    metrics={'result':(h['resultCoveragePct'],95),'score':(h['scoreCoveragePct'],95),'team_stats_both':(d['teamStatsBoth'],90),'starting_xi_both':(d['startingXIBoth'],90),'player_stats_partial_both':(d['playerStatsBoth'],90)}
    if l['standingsApplicable'] is True:metrics['historical_rank']=(r['coveragePct'],95)
    values={k:{'pct':v,'target':t,'band':band(v),'status':'unknown' if v is None else 'pass' if v>=t else 'below_target'} for k,(v,t) in metrics.items()}
    blocked=[]
    if l['directoryId'] in alias_ids:blocked.append('alias_review')
    if not l['matches']:blocked.append('no_matches')
    if l['standingsApplicable'] is True and not l['tables']:blocked.append('missing_standings')
    if l['standingsApplicable'] is not True:blocked.append('standings_applicability_review')
    if l['country']=='ไม่ระบุประเทศ':blocked.append('country_review')
    statuses=[x['status'] for x in values.values()]
    observed='blocked' if blocked else 'below_target' if 'below_target' in statuses else 'insufficient_evidence' if 'unknown' in statuses else 'observed_thresholds_met'
    return {'directoryId':l['directoryId'],'country':l['country'],'category':l['category'],'league':l['name'],'observedGate':observed,'blockers':blocked,'metrics':values,'fullCompletion':'not_verified'}

def report(inv):
    aliases={l['directoryId'] for g in inv['aliasReview']['candidates'] for l in g['entries']}
    rows=[evaluate(l,aliases) for l in inv['leagues']]
    priority={l['directoryId'] for l in inv['priorityA']['candidates']}
    for l in rows:l['priorityA']=l['directoryId'] in priority
    bands=collections.defaultdict(collections.Counter)
    for l in rows:
        for k,m in l['metrics'].items():bands[k][m['band']]+=1
    return {'scope':'Observed archive thresholds only; no external fixture denominator, no canonical alias proof, no complete player or odds coverage verification','registered':len(rows),'counts':dict(collections.Counter(l['observedGate'] for l in rows)),'priorityA':dict(collections.Counter(l['observedGate'] for l in rows if l['priorityA'])),'bandsByMetric':{k:dict(v) for k,v in bands.items()},'fullCompletionVerified':0,'leagues':rows}

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    assert [band(x) for x in (None,49.99,50,70,90,95,100)]==['unknown','<50','50–<70','70–<90','90–<95','95–<100','100']
    inv=json.loads((root/'football-league-inventory.json').read_text(encoding='utf-8'))
    out=report(inv)
    assert sum(out['counts'].values())==inv['totals']['registered']
    (root/'football-league-quality-gate.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Quality gate:',out['counts'],'Priority A:',out['priorityA'])
