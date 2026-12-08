"""Bounded API-Basketball team directory from documented /teams league+season.
Separate source scope; a team ID never implies an automatic canonical alias.
"""
import pathlib,re,runpy,datetime as dt
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
L=runpy.run_path(str(ROOT/'scripts/api-basketball-league-capabilities.py'))
M=L['M']
SOURCE=L['SOURCE']
def valid_scope(league,season):
    return isinstance(league,str) and bool(re.fullmatch(r'[1-9][0-9]{0,11}',league)) and L['season'](season)==season and isinstance(season,str)
def path(dist,league,season):
    if not valid_scope(league,season):raise ValueError('invalid_team_scope')
    return dist/'basketball-api'/'teams'/league/(season+'.json.gz')
def scoped_cache(p,lid,s,key):
    doc=L['safe_read'](p)
    if doc.get('leagueId')!=lid or doc.get('season')!=s or doc.get('provider')!='API-Basketball' or doc.get('sourceOnly') is not True or not isinstance(doc.get(key),list):return {}
    if any(not isinstance(r,dict) for r in doc[key]):return {}
    if key=='teams' and any(not isinstance(r.get('teamId'),str) or not L['text'](r.get('name')) for r in doc[key]):return {}
    if key=='tables' and any(not L['text'](r.get('stage')) or not L['text'](r.get('group')) or not isinstance(r.get('rows'),list) or any(not isinstance(t,dict) or not isinstance(t.get('teamId'),str) or not L['text'](t.get('name')) for t in r['rows']) for r in doc[key]):return {}
    return doc

def metadata_pause(dist,kind,stamp):
    """Temporary endpoint-local pause after two distinct recent league denials.
    Existing scoped caches are the evidence; a successful observation resets
    the streak. No additional API call or inferred permanent entitlement.
    """
    if kind not in ('teams','standings'):raise ValueError('invalid_metadata_endpoint')
    key='teams' if kind=='teams' else 'tables'
    cutoff=stamp-dt.timedelta(hours=24)
    denied={};latest_success=None
    for p in (dist/'basketball-api'/kind).glob('*/*.json.gz'):
        lid=p.parent.name;s=p.name[:-8]
        if not valid_scope(lid,s):continue
        doc=scoped_cache(p,lid,s,key)
        if not doc:continue
        attempt=M['instant'](doc.get('attemptedAt'))
        if not attempt or not cutoff<attempt<=stamp:continue
        checked=M['instant'](doc.get('checkedAt'))
        if doc[key] and checked and cutoff<checked<=attempt:
            latest_success=max(latest_success,checked) if latest_success else checked
        if doc.get('status')=='plan_restricted':
            denied[lid]=max(denied.get(lid,attempt),attempt)
    recent=sorted((t for t in denied.values() if latest_success is None or t>latest_success),reverse=True)
    return recent[1]+dt.timedelta(hours=24) if len(recent)>=2 else None

def endpoint_pause(dist,stamp):
    return metadata_pause(dist,'teams',stamp)

def choose(dist,games,stamp):
    # Prioritize leagues appearing most often in the already downloaded games.
    # A failed entitlement check cools down seven days; an empty response one day.
    counts=Counter()
    for g in games:
        if not isinstance(g,dict) or not isinstance(g.get('league'),dict):continue
        l=g['league'];lid=l.get('id');s=L['season'](l.get('season'))
        if type(lid) is not int or not s or not valid_scope(str(lid),s):continue
        counts[(str(lid),s)]+=1
    choices=[]
    for (lid,s),n in counts.items():
        t=None
        p=path(dist,lid,s);doc=scoped_cache(p,lid,s,'teams')
        if not isinstance(doc,dict):doc={}
        if doc.get('leagueId')==lid and doc.get('season')==s and doc.get('provider')=='API-Basketball':
            t=M['instant'](doc.get('attemptedAt'))
            ttl=86400 if doc.get('status') in ('empty','partial_retained','partial') else 7*86400
            if t and 0<=(stamp-t).total_seconds()<ttl:continue
        # First visit previously unchecked scopes, then the oldest eligible check.
        choices.append((t is not None,t.timestamp() if t else 0,-n,lid,s))
    if not choices:return None
    *_,lid,s=min(choices)
    return {'league':lid,'season':s}
def store(dist,params,rows,stamp,denied=False):
    lid,s=params['league'],params['season'];p=path(dist,lid,s)
    old=scoped_cache(p,lid,s,'teams')
    if not isinstance(old,dict) or old.get('leagueId')!=lid or old.get('season')!=s or old.get('provider')!='API-Basketball':old={}
    previous=M['instant'](old.get('attemptedAt'))
    if previous and previous>stamp:return {'status':'newer_cache_retained','received':len(rows),'normalized':0,'retained':len(old['teams']),'leagueId':lid,'season':s}
    counts=Counter(r.get('id') for r in rows if isinstance(r,dict) and type(r.get('id')) is int)
    teams=[]
    for r in rows:
        if not isinstance(r,dict) or type(r.get('id')) is not int or r['id']<=0 or counts[r['id']]!=1 or not L['text'](r.get('name')):continue
        c=r.get('country');c=c if isinstance(c,dict) else {}
        teams.append({'teamId':str(r['id']),'name':L['text'](r['name']),'country':L['text'](c.get('name')),'countryCode':L['text'](c.get('code')),'national':L['boolean'](r.get('national'))})
    teams.sort(key=lambda r:(r['name'],r['teamId']))
    # A smaller or partially invalid response cannot erase an independently
    # verified complete directory. Preserve the prior snapshot intact,
    # including its observation time, rather than mixing observation dates.
    old_ids={r['teamId'] for r in old.get('teams',[])}
    new_ids={r['teamId'] for r in teams}
    partial=bool(teams) and (len(teams)!=len(rows) or bool(old_ids-new_ids))
    status='plan_restricted' if denied else 'partial_retained' if partial and old_ids else 'partial' if partial else 'ok' if teams else 'empty'
    doc={'provider':'API-Basketball','source':SOURCE,'leagueId':lid,'season':s,'attemptedAt':stamp.isoformat(),'status':status,'sourceOnly':True,'teams':old.get('teams',[]),'checkedAt':old.get('checkedAt')}
    if status in ('ok','partial'):doc.update(teams=teams,checkedAt=stamp.isoformat())
    M['save'](p,doc)
    return {'status':status,'received':len(rows),'normalized':len(teams),'retained':len(doc['teams']),'leagueId':lid,'season':s}
