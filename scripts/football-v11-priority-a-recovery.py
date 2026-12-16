"""Prioritize actionable gaps in explicitly classified Priority A divisions."""
import collections
import csv
import json
import pathlib
import sys

TARGET=200

def report(inv,quality,history):
    entries={x['directoryId']:x for x in inv['leagues']}
    checks={x['directoryId']:x for x in quality['leagues']}
    seasons={x['directoryId']:x for x in history['leagues']}
    queue=[]
    for p in inv['priorityA']['candidates']:
        lid=p['directoryId'];l=entries[lid];q=checks[lid];s=seasons[lid]
        tasks=[]
        for b in q['blockers']:
            tasks.append({'type':'resolve_'+b,'priority':0,'gapPct':None})
        for m,v in q['metrics'].items():
            if v['status']!='pass':
                tasks.append({'type':'recover_'+m if v['pct'] is not None else 'verify_'+m,'priority':1 if m in ('result','score','historical_rank') else 2,'gapPct':None if v['pct'] is None else round(v['target']-v['pct'],2)})
        for season in s['seasons']:
            for action in season['actions']:
                tasks.append({'type':action,'priority':1,'tableKey':season['tableKey'],'gapPct':None})
        tasks.sort(key=lambda t:(t['priority'],t['type'],t.get('tableKey','')))
        queue.append({'directoryId':lid,'country':l['country'],'league':l['name'],'category':l['category'],'tier':l['tier'],'gate':q['observedGate'],'matches':l['matches'],'tables':l['tables'],'tasks':tasks,'unboundHistoryRows':s['unboundRows']})
    queue.sort(key=lambda l:(l['tier'],not bool(l['tasks']),l['country'],l['league']))
    actions=collections.Counter(t['type'] for l in queue for t in l['tasks'])
    return {'target':TARGET,'selected':len(queue),'shortfall':max(0,TARGET-len(queue)),'countries':len({l['country'] for l in queue}),'gateCounts':dict(collections.Counter(l['gate'] for l in queue)),'taskCounts':dict(actions),'queue':queue,'scope':'Existing explicitly classified divisions only; tasks are review and recovery candidates, not performed recoveries or verified 90% coverage','networkRequests':0,'canonicalWrites':0}

def safe(v):
    if isinstance(v,str) and (v.startswith(('\t','\r','\n')) or v.lstrip().startswith(('=','+','-','@'))):return "'"+v
    return v

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(n):return json.loads((root/n).read_text(encoding='utf-8'))
    out=report(load('football-league-inventory.json'),load('football-league-quality-gate.json'),load('football-historical-season-recovery.json'))
    assert out['selected']<=TARGET and out['selected']==sum(out['gateCounts'].values())
    (root/'football-priority-a-recovery.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    with (root/'football-priority-a-recovery.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['Directory ID','Country','League','Category','Division','Gate','Task','Urgency','Coverage gap percentage points','Native season key'])
        for l in out['queue']:
            for t in l['tasks']:
                w.writerow([safe(v) for v in (l['directoryId'],l['country'],l['league'],l['category'],l['tier'],l['gate'],t['type'],t['priority'],t['gapPct'],t.get('tableKey'))])
    print('Priority A recovery:',out['selected'],'shortfall:',out['shortfall'],'tasks:',sum(out['taskCounts'].values()),out['taskCounts'])
