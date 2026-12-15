"""Provider performance from stored snapshots; not live API uptime or market attribution."""
import collections
import datetime as dt
import html
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
O=runpy.run_path(str(ROOT/'scripts/football-v11-league-odds-audit.py'))
M=runpy.run_path(str(ROOT/'scripts/football-v11-provider-mapping-audit.py'))
A=O['A']

def pct(n,d):return round(100*n/d,2) if d else None

def audit(boards,now):
    groups=collections.defaultdict(lambda:{'counts':collections.Counter(),'labels':set(),'markets':{f:collections.Counter() for f in O['FIELDS']},'reasons':collections.Counter()})
    ids=collections.Counter(r['id'] for doc in boards.values() for r in doc['matches'] if isinstance(r,dict) and isinstance(r.get('id'),str))
    malformed=0
    for day,doc in boards.items():
        for r in doc['matches']:
            if not isinstance(r,dict):
                malformed+=1;continue
            g=groups[str(r.get('provider') or 'unknown')];c=g['counts'];c['rows']+=1
            if r.get('status') not in ('scheduled','live'):continue
            c['active']+=1
            mid=r.get('id')
            if not isinstance(mid,str) or not mid.strip() or ids[mid]!=1 or r.get('sourceConflicts') or r.get('supplemental') or r.get('date')!=day:
                c['identity_review']+=1;continue
            c['eligible']+=1
            g['labels'].add(tuple(str(r.get(k) or 'unknown') for k in ('country','competition','gender')))
            at=A['stamp'](r.get('checkedAt'))
            c['unknown_age' if not at or at>now else 'fresh' if now-at<=dt.timedelta(hours=1) else 'stale']+=1
            g['reasons'][M['diagnose'](r,day)]+=1
            for f,state in O['classify'](r,now).items():g['markets'][f][state]+=1
    result=[]
    for provider,g in sorted(groups.items()):
        c=g['counts'];n=c['eligible']
        markets={f:{'eligible':sum(v.values()),'fresh':v['fresh'],'storedNotFresh':v['stored_not_fresh'],'missing':v['missing'],'invalid':v['invalid'],'freshPct':pct(v['fresh'],sum(v.values())),'storedPct':pct(v['fresh']+v['stored_not_fresh'],sum(v.values()))} for f,v in g['markets'].items()}
        result.append({'fixtureProvider':provider,'rows':c['rows'],'active':c['active'],'eligible':n,'identityReview':c['identity_review'],'observedLeagueLabels':len(g['labels']),'fresh':c['fresh'],'stale':c['stale'],'unknownAge':c['unknown_age'],'freshPct':pct(c['fresh'],n),'nativeBound':g['reasons']['bound'],'nativeBoundPct':pct(g['reasons']['bound'],n),'bindingReasons':dict(g['reasons']),'markets':markets})
    return {'checkedAt':now.isoformat(),'dates':sorted(boards),'malformedRows':malformed,'providers':result,'networkRequests':0,'canonicalWrites':0,'scope':'Grouped by fixture provider, not odds supplier. Stored active snapshots only. API request success rates and external completeness are not measured.'}

def render(report):
    def e(x):return html.escape(str('—' if x is None else x),quote=True)
    headers=['Fixture provider','Rows','Active','Eligible','Identity review','League labels','Fresh %','Native binding %','1X2 fresh %','Double chance fresh %','Handicap fresh %','O/U fresh %']
    rows=[[p['fixtureProvider'],p['rows'],p['active'],p['eligible'],p['identityReview'],p['observedLeagueLabels'],p['freshPct'],p['nativeBoundPct'],*(p['markets'][f]['freshPct'] for f in O['FIELDS'])] for p in report['providers']]
    return '<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Football Provider Performance</title><style>body{font:15px system-ui;margin:24px;color:#173652}table{border-collapse:collapse;white-space:nowrap}th,td{padding:9px;border:1px solid #ccd8e3}th{background:#173652;color:white}</style><h1>Provider Performance – Football</h1><p>'+e(report['checkedAt'])+'</p><p>'+e(report['scope'])+'</p><div style="overflow:auto"><table><thead><tr>'+''.join('<th>'+e(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table></div></html>'

if __name__=='__main__':
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    boards=capture(days,ROOT)
    report=audit(boards,now)
    assert pct(0,0) is None and pct(1,2)==50
    assert all(p['eligible']==p['fresh']+p['stale']+p['unknownAge'] and p['active']==p['eligible']+p['identityReview'] for p in report['providers'])
    pathlib.Path('football-provider-performance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    pathlib.Path('football-provider-performance.html').write_text(render(report),encoding='utf-8')
    print('Provider performance:',[(p['fixtureProvider'],p['eligible'],p['freshPct'],p['nativeBoundPct']) for p in report['providers']])
