"""Read-only failover decision policy, scoped to observed fixture labels.
No external requests, no claim of interchangeable identities.
"""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v11-provider-mapping-audit.py'))
R=M['R'];A=M['A']

def assess(boards,now):
    groups=collections.defaultdict(lambda:collections.defaultdict(collections.Counter))
    for entries in R['index'](boards).values():
        if len(entries)!=1:continue
        day,r=entries[0]
        if r.get('status') not in ('scheduled','live') or r.get('supplemental') or r.get('sourceConflicts') or r.get('date')!=day:continue
        labels=tuple(r.get(k) for k in ('country','competition','gender'))
        if not all(isinstance(x,str) and x.strip() for x in labels) or labels[2] not in ('men','women','mixed'):continue
        provider=r.get('provider')
        if not isinstance(provider,str) or not provider.strip():continue
        c=groups[(day,*labels)][provider];c['observations']+=1
        at=A['stamp'](r.get('checkedAt'))
        if at is not None and dt.timedelta(0)<=now-at<=dt.timedelta(hours=1):
            c['fresh']+=1
            if R['binding'](r,day) is not None:c['freshBound']+=1
    decisions=[]
    for scope,providers in sorted(groups.items()):
        for p,c in sorted(providers.items()):
            if c['fresh']==c['observations']:continue
            alternates=[{'provider':q,'observations':v['observations'],'fresh':v['fresh'],'freshBound':v['freshBound']} for q,v in providers.items() if q!=p and v['freshBound']>0]
            alternates.sort(key=lambda x:(-x['freshBound'],-x['fresh'],x['provider']))
            decisions.append({'date':scope[0],'country':scope[1],'competition':scope[2],'gender':scope[3],'fixtureProvider':p,'observations':c['observations'],'nonFresh':c['observations']-c['fresh'],'alternateReview':alternates,'decision':'review_alternate_identity' if alternates else 'refresh_original_or_wait_for_evidence','autoSwitchAllowed':False})
    return {'checkedAt':now.isoformat(),'scope':'Exact reported daily labels and fresh native observations; does not establish cross-provider match identity or API availability. Unknown category excluded.','groupCount':len(groups),'decisionCounts':dict(collections.Counter(x['decision'] for x in decisions)),'decisions':decisions,'autoSwitches':0,'networkRequests':0,'canonicalWrites':0}

def test():
    now=dt.datetime(2026,12,15,5,tzinfo=dt.timezone.utc)
    day='2026-12-15'
    base={'date':day,'country':'England','competition':'Example','gender':'men','status':'scheduled','start':'2026-12-15T20:00:00+07:00','aId':'1','bId':'2','competitionId':'league','seasonYear':2026}
    rows=[{**base,'id':'1','provider':'P','checkedAt':'2026-12-15T01:00:00Z'},{**base,'id':'2','provider':'Q','checkedAt':'2026-12-15T04:30:00Z'}]
    out=assess({day:{'sport':'football','date':day,'matches':rows}},now)
    assert out['decisionCounts']=={'review_alternate_identity':1}
    assert not out['decisions'][0]['autoSwitchAllowed']
    rows[1]['gender']='women'
    assert assess({day:{'sport':'football','date':day,'matches':rows}},now)['decisionCounts']=={'refresh_original_or_wait_for_evidence':1}

if __name__=='__main__':
    test()
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    out=assess(capture(days,ROOT),now)
    pathlib.Path('football-provider-failover-plan.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Failover plan:',out['decisionCounts'],'scope groups:',out['groupCount'])
