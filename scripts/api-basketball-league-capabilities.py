"""Normalize the documented API-Basketball league/season coverage catalogue.
Coverage flags describe provider data, not free-plan entitlement.
No requests, no logos, no credentials, no canonical league mutations.
"""
import datetime as dt
import pathlib,re,runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
SOURCE='https://api-sports.io/sports/basketball'
def text(v):return v.strip() if isinstance(v,str) and v.strip() else None
def season(v):
    s=str(v) if type(v) in (str,int) else ''
    return s if re.fullmatch(r'20\d\d(?:-20\d\d)?',s) else None
def date(v):
    try:return dt.date.fromisoformat(v).isoformat() if isinstance(v,str) else None
    except ValueError:return None
def boolean(v):return v if type(v) is bool else None
def normalize(rows,stamp):
    result=[];seen=Counter(r.get('id') for r in rows if isinstance(r,dict) and type(r.get('id')) is int)
    for r in rows:
        if not isinstance(r,dict) or type(r.get('id')) is not int or r['id']<=0 or seen[r['id']]!=1 or not text(r.get('name')):continue
        c=r.get('country');c=c if isinstance(c,dict) else {}
        seasons=r.get('seasons');seasons=seasons if isinstance(seasons,list) else []
        keys=Counter(season(s.get('season')) for s in seasons if isinstance(s,dict))
        clean=[]
        for s in seasons:
            if not isinstance(s,dict):continue
            key=season(s.get('season'))
            if not key or keys[key]!=1:continue
            cov=s.get('coverage');cov=cov if isinstance(cov,dict) else {}
            games=cov.get('games');games=games if isinstance(games,dict) else {}
            stats=games.get('statistics');stats=stats if isinstance(stats,dict) else {}
            start,end=date(s.get('start')),date(s.get('end'))
            if start and end and start>end:continue
            clean.append({'season':key,'start':start,'end':end,'coverage':{'standings':boolean(cov.get('standings')),'players':boolean(cov.get('players')),'odds':boolean(cov.get('odds')),'teamStatistics':boolean(stats.get('teams')),'playerStatistics':boolean(stats.get('players'))}})
        result.append({'leagueId':str(r['id']),'name':text(r['name']),'type':text(r.get('type')),'country':text(c.get('name')),'countryCode':text(c.get('code')),'seasons':sorted(clean,key=lambda s:s['season'],reverse=True)})
    result.sort(key=lambda r:(r['country'] or '',r['name'],r['leagueId']))
    return {'provider':'API-Basketball','source':SOURCE,'checkedAt':stamp.isoformat(),'coverageIsEntitlement':False,'sourceCount':len(rows),'leagues':result,'seasonCount':sum(len(r['seasons']) for r in result)}
def path(dist):return dist/'basketball-api'/'leagues.json.gz'
# Failed catalogue refreshes must not consume the spare request every hour.
# Preserve actual last-success timestamp and existing verified data.
RETRY_HOURS={'empty':24,'provider_plan_restricted':168,'free_plan_headers_unconfirmed':6,
             'invalid_quota_header':6,'http_429':1,'connection_error':6,
             'invalid_json':6,'provider_error_or_invalid_schema':6,'response_limit':6}
def due(dist,stamp):
    doc=M['read'](path(dist),{})
    if not isinstance(doc,dict) or doc.get('provider')!='API-Basketball':return True
    attempted=M['instant'](doc.get('attemptedAt'))
    hours=RETRY_HOURS.get(doc.get('attemptStatus'),0)
    if attempted and 0<=(stamp-attempted).total_seconds()<hours*3600:return False
    t=M['instant'](doc.get('checkedAt'))
    return not t or t>stamp or (stamp-t).total_seconds()>=7*86400
def record_failure(dist,stamp,reason):
    if reason not in RETRY_HOURS:return False
    doc=M['read'](path(dist),{})
    if not isinstance(doc,dict) or doc.get('provider')!='API-Basketball' or doc.get('coverageIsEntitlement') is not False:
        doc={'provider':'API-Basketball','source':SOURCE,'checkedAt':None,
             'coverageIsEntitlement':False,'sourceCount':0,'leagues':[],'seasonCount':0}
    doc.update(attemptedAt=stamp.isoformat(),attemptStatus=reason)
    M['save'](path(dist),doc)
    return True
def publish(dist,rows,stamp):
    doc=normalize(rows,stamp)
    if doc['leagues']:
        doc.update(attemptedAt=stamp.isoformat(),attemptStatus='ok')
        M['save'](path(dist),doc)
    else:record_failure(dist,stamp,'empty')
    return {'received':len(rows),'leagues':len(doc['leagues']),'seasons':doc['seasonCount'],'saved':bool(doc['leagues'])}
def coverage(dist,league,year,stamp):
    doc=M['read'](path(dist),{})
    if not isinstance(doc,dict) or doc.get('provider')!='API-Basketball':return {}
    t=M['instant'](doc.get('checkedAt'))
    if not t or t>stamp or (stamp-t).total_seconds()>7*86400:return {}
    rows=[s for r in doc.get('leagues',[]) if r.get('leagueId')==str(league) for s in r.get('seasons',[]) if s.get('season')==str(year)]
    return rows[0].get('coverage',{}) if len(rows)==1 else {}
