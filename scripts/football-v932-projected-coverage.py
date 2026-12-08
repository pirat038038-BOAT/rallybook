"""Compare stored football columns with independently validated retained standings projection."""
import argparse,copy,datetime as dt,json,pathlib,runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
B=runpy.run_path(str(ROOT/'scripts/football-published-standings.py'))

def project(rows,form,day,now):
    counts=Counter(r.get('id') for r in rows if isinstance(r,dict))
    projected=[];stats=Counter()
    bound=A['obj'](form.get('providerStandings'))
    for raw in rows:
        if not isinstance(raw,dict):
            projected.append(raw);continue
        r=copy.deepcopy(raw);projected.append(r)
        q=bound.get(r.get('id'))
        if not q:continue
        if counts[r.get('id')]!=1 or r.get('sourceConflicts') or r.get('supplemental') or r.get('date')!=day or r.get('kickoffConfirmed') is False or not isinstance(q,dict) or q.get('binding')!=B['binding'](r):
            stats['invalidBinding']+=1;continue
        pair=q.get('standings');kick=A['stamp'](r.get('start'))
        if not isinstance(pair,list) or len(pair)!=2 or not kick:
            stats['invalidPair']+=1;continue
        scope=B['SCOPE'].get(r.get('competition'))
        def valid(s):
            if not isinstance(s,dict):return False
            t=A['stamp'](s.get('checkedAt'))
            return s.get('provider')=='SportAPI.ai' and s.get('source')=='https://sportapi.ai/' and scope and s.get('scope')==scope and A['text'](s.get('season')) and t and t<=min(kick,now) and all(type(s.get(k)) is int for k in ('rank','played','wins','draws','losses','points')) and s['rank']>0 and min(s[k] for k in ('wins','draws','losses'))>=0 and s['played']==sum(s[k] for k in ('wins','draws','losses'))
        if not all(valid(s) for s in pair) or pair[0]['rank']==pair[1]['rank'] or pair[0]['season']!=pair[1]['season'] or pair[0]['checkedAt']!=pair[1]['checkedAt']:
            stats['invalidPair']+=1;continue
        existing=[A['getside'](r.get('standings'),i) for i in range(2)]
        def complete(s):
            overall=A['obj'](A['obj'](s.get('views')).get('overall'))
            return A['count'](s.get('rank')) and s['rank']>0 and type(s.get('points')) is int and all(type(overall.get(k,s.get(k))) is int and overall.get(k,s.get(k))>=0 for k in ('wins','draws','losses'))
        result=[s if complete(s) else pair[i] for i,s in enumerate(existing)]
        if result!=existing:
            r['standings']=result
            stats['projectedFixtures']+=1
    return projected,dict(stats)

def audit(rows,form,day,now):
    forms=A['obj'](form.get('matches'))
    base=A['measure'](rows,forms,day,now)
    projected,stats=project(rows,form,day,now)
    enhanced=A['measure'](projected,forms,day,now)
    fields={}
    for k in sorted(base['columns']):
        a,b=base['columns'][k],enhanced['columns'][k]
        fields[k]={'stored':a,'withValidatedProjection':b,'availableDelta':b['available']-a['available']}
    return {'date':day,'checkedAt':now.isoformat(),'evaluatedRows':base['evaluatedRows'],'projection':stats,'columns':fields,'byFixtureProvider':enhanced['byFixtureProvider'],'networkRequests':0,'basis':'Stored canonical fixtures, bound archive form, independently validated retained SportAPI.ai standings. Excludes browser-only rounds, supplemental fixtures and AI forecasts. Projection is not a live-browser measurement.'}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--date',required=True);a=p.parse_args();day=dt.date.fromisoformat(a.date).isoformat()
    board=A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('wrong board')
    path=ROOT/'dist/sports-detail/football/form'/(day+'.json.gz')
    form=A['read'](path) if path.exists() else {}
    report=audit(board['matches'],form,day,dt.datetime.now(A['TZ']))
    report.update(sourceAttemptedAt=board.get('attemptedAt'),formFilePresent=path.exists())
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
