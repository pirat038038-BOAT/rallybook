"""Quota-safe dry-run routing: deduplicate league-season recovery work.
Budget is hypothetical until a real provider quota is explicitly supplied and verified.
"""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re

KEY=re.compile(r'^ESPN\|soccer/[a-z]+\.[a-z0-9.]+\|\d{4}$')

def plan(inv,identity,budget):
    if type(budget) is not int or budget<0:raise ValueError('Budget must be a nonnegative integer')
    priority={x['directoryId'] for x in inv['priorityA']['candidates']}
    statuses={x['feed']:x['status'] for x in identity['groups']}
    grouped=collections.defaultdict(list)
    for l in inv['leagues']:
        for t in l['standingsRecovery']['tasks']:
            key=t['tableKey']
            if not KEY.fullmatch(key):raise ValueError('Malformed native season key')
            grouped[key].append({'directoryId':l['directoryId'],'country':l['country'],'league':l['name'],'priorityA':l['directoryId'] in priority,'route':t['route']})
    rows=[]
    for key,refs in sorted(grouped.items()):
        routes={r['route'] for r in refs}
        feed=key.split('|')[1].removeprefix('soccer/')
        if 'retained_table_review' in routes:
            state='retained_evidence_review_first'
        elif routes!={'football_data_candidate'}:
            state='scope_or_provider_review'
        elif statuses.get(feed)!='single_observed_association' or len({r['directoryId'] for r in refs})!=1:
            state='identity_review'
        else:
            state='hypothetical_request_candidate'
        rows.append({'nativeSeasonKey':key,'references':refs,'priorityA':any(r['priorityA'] for r in refs),'status':state,'estimatedUnits':1 if state=='hypothetical_request_candidate' else 0})
    rows.sort(key=lambda x:(not x['priorityA'],x['nativeSeasonKey']))
    eligible=[r for r in rows if r['status']=='hypothetical_request_candidate']
    for i,r in enumerate(eligible):
        r['budgetDecision']='within_hypothetical_budget' if i<budget else 'deferred_budget'
    raw=sum(len(x) for x in grouped.values())
    selected=min(budget,len(eligible))
    return {'mode':'dry_run','scope':'One hypothetical request unit per distinct native season candidate; actual provider cost, historical season availability and live quota are not verified. Retained evidence is reviewed before external requests.','hypotheticalBudgetUnits':budget,'liveQuotaVerified':False,'rawTaskReferences':raw,'distinctNativeSeasonKeys':len(rows),'duplicateTaskReferencesAvoided':raw-len(rows),'statusCounts':dict(collections.Counter(r['status'] for r in rows)),'hypotheticalSelected':selected,'hypotheticalDeferred':len(eligible)-selected,'networkRequests':0,'canonicalWrites':0,'queue':rows}

def test():
    a={'directoryId':'A','country':'England','name':'League','standingsRecovery':{'tasks':[{'tableKey':'ESPN|soccer/eng.1|2026','route':'football_data_candidate'}]}}
    ident={'groups':[{'feed':'eng.1','status':'single_observed_association'}]}
    inv={'priorityA':{'candidates':[a]},'leagues':[a]}
    assert plan(inv,ident,0)['hypotheticalDeferred']==1
    assert plan(inv,ident,1)['hypotheticalSelected']==1
    b={**a,'directoryId':'B','standingsRecovery':{'tasks':[{'tableKey':'ESPN|soccer/eng.1|2026','route':'retained_table_review'}]}}
    out=plan({**inv,'leagues':[a,b]},ident,10)
    assert out['duplicateTaskReferencesAvoided']==1 and out['hypotheticalSelected']==0
    assert out['statusCounts']=={'retained_evidence_review_first':1}

if __name__=='__main__':
    test()
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hypothetical-budget',type=int,default=0)
    p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'))
    a=p.parse_args()
    def load(n):return json.loads((a.root/n).read_text(encoding='utf-8'))
    out=plan(load('football-league-inventory.json'),load('football-league-identity-review.json'),a.hypothetical_budget)
    out['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
    assert out['hypotheticalSelected']<=a.hypothetical_budget
    (a.root/'football-api-quota-plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Quota plan:',{k:v for k,v in out.items() if k!='queue' and k!='scope'})
