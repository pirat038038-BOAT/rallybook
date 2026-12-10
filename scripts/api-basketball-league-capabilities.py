"""Normalize the documented API-Basketball league/season coverage catalogue.
Coverage flags describe provider data, not free-plan entitlement.
No requests, no logos, no credentials, no canonical league mutations.
"""
import datetime as dt
import pathlib,re,runpy,zlib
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
def safe_read(p):
    try:doc=M['read'](p,{})
    except (OSError,ValueError,EOFError,zlib.error):return {}
    return doc if isinstance(doc,dict) else {}

def catalogue(dist):
    doc=safe_read(path(dist))
    if doc.get('provider')!='API-Basketball' or doc.get('source')!=SOURCE or doc.get('coverageIsEntitlement') is not False or not isinstance(doc.get('leagues'),list) or not doc['leagues']:return {}
    seen=set()
    for r in doc['leagues']:
        if not isinstance(r,dict) or not isinstance(r.get('leagueId'),str) or not re.fullmatch(r'[1-9][0-9]*',r['leagueId']) or r['leagueId'] in seen or not text(r.get('name')) or not isinstance(r.get('seasons'),list):return {}
        seen.add(r['leagueId']);years=set()
        for s in r['seasons']:
            if not isinstance(s,dict) or not isinstance(s.get('season'),str) or not season(s['season']) or s['season'] in years or not isinstance(s.get('coverage'),dict):return {}
            years.add(s['season'])
    return doc

def due(dist,stamp):
    doc=catalogue(dist)
    t=M['instant'](doc.get('checkedAt')) if isinstance(doc,dict) else None
    return not t or t>stamp or (stamp-t).total_seconds()>=7*86400
def publish(dist,rows,stamp):
    doc=normalize(rows,stamp)
    old=catalogue(dist);previous=M['instant'](old.get('checkedAt'))
    # A truncated catalogue must not erase previously observed league or
    # season scopes. Keep the original observation clock; retry only through
    # the existing due/collector gates, never invent new flags.
    def scopes(d):
        return {(r['leagueId'],s['season']):s for r in d.get('leagues',[]) for s in r['seasons']}
    prior=scopes(old);incoming=scopes(doc)
    prior_ids={r['leagueId'] for r in old.get('leagues',[])}
    incoming_ids={r['leagueId'] for r in doc['leagues']}
    lost_flags=any(boolean(v) is not None and boolean(incoming[key]['coverage'].get(k)) is None
                   for key,entry in prior.items() if key in incoming for k,v in entry['coverage'].items())
    partial=bool(old and (not prior_ids<=incoming_ids or not prior.keys()<=incoming.keys() or lost_flags))
    saved=bool(doc['leagues']) and not partial and (not previous or previous<=stamp)
    if saved:M['save'](path(dist),doc)
    return {'received':len(rows),'leagues':len(doc['leagues']),'seasons':doc['seasonCount'],'saved':saved,'priorCatalogueRetained':partial,
            'missingPriorLeagues':len(prior_ids-incoming_ids),'missingPriorSeasons':len(prior.keys()-incoming.keys())}
def coverage(dist,league,year,stamp):
    doc=catalogue(dist)
    if not doc:return {}
    t=M['instant'](doc.get('checkedAt'))
    if not t or t>stamp or (stamp-t).total_seconds()>7*86400:return {}
    rows=[s for r in doc.get('leagues',[]) if r.get('leagueId')==str(league) for s in r.get('seasons',[]) if s.get('season')==str(year)]
    return {k:boolean(v) for k,v in rows[0]['coverage'].items()} if len(rows)==1 else {}

def observed_scope_coverage(dist,stamp,days):
    """Compare retained source league/season observations with the catalogue.
    Neither catalogue entries nor observed fixtures establish worldwide
    fixture coverage, free-plan entitlement, or canonical completeness.
    """
    doc=catalogue(dist);at=M['instant'](doc.get('checkedAt')) if doc else None
    fresh=bool(at and 0<=(stamp-at).total_seconds()<=7*86400 and doc.get('source')==SOURCE and doc.get('coverageIsEntitlement') is False)
    known={}
    if fresh:
        for league in doc['leagues']:
            lid=league['leagueId']
            for entry in league['seasons']:
                key=(lid,season(entry['season']))
                known[key]=entry['coverage'] if key not in known else None
    scopes={};measured=0;invalid=0;observed_rows=0
    for day in sorted(set(days)):
        if date(day)!=day:raise ValueError('invalid date')
        board=safe_read(dist/'basketball-api'/(day+'.json.gz'))
        checked=M['instant'](board.get('checkedAt'))
        rows=board.get('matches')
        if board.get('sport')!='basketball' or board.get('date')!=day or board.get('provider')!='API-Basketball' or board.get('source')!=SOURCE or board.get('sourceOnly') is not True or not checked or checked>stamp or not isinstance(rows,list):continue
        measured+=1
        ids=Counter(r.get('sourceMatchId') for r in rows if isinstance(r,dict) and isinstance(r.get('sourceMatchId'),str))
        for r in rows:
            if not isinstance(r,dict):invalid+=1;continue
            sid=r.get('sourceMatchId');lid=r.get('leagueId');year=season(r.get('season'))
            if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or ids[sid]!=1 or r.get('id')!='api-basketball-'+sid or r.get('date')!=day or r.get('provider')!='API-Basketball' or r.get('source')!=SOURCE or M['instant'](r.get('checkedAt'))!=checked or not isinstance(lid,str) or not re.fullmatch(r'[1-9][0-9]*',lid) or not year:
                invalid+=1;continue
            key=(lid,year);entry=scopes.setdefault(key,{'leagueId':lid,'season':year,'fixtureDateRows':0,'dates':set()})
            entry['fixtureDateRows']+=1;entry['dates'].add(day);observed_rows+=1
    out=[]
    for key,entry in scopes.items():
        flags=known.get(key)
        out.append({**entry,'dates':sorted(entry['dates']),'catalogueStatus':'matched' if isinstance(flags,dict) else 'not_in_verified_catalogue' if fresh else 'catalogue_unavailable','standings':boolean(flags.get('standings')) if isinstance(flags,dict) else None,'odds':boolean(flags.get('odds')) if isinstance(flags,dict) else None})
    out.sort(key=lambda e:(-e['fixtureDateRows'],e['leagueId'],e['season']))
    matched=sum(r['catalogueStatus']=='matched' for r in out)
    return {'scope':'retained_api_source_league_seasons_not_worldwide_or_entitlement','catalogueStatus':'fresh' if fresh else 'unavailable_or_stale','requestedDays':len(set(days)),'measuredDays':measured,'observedFixtureDateRows':observed_rows if measured else None,'invalidRows':invalid if measured else None,'observedScopes':len(out) if measured else None,'matchedScopes':matched if fresh and measured else None,'unmatchedScopes':len(out)-matched if fresh and measured else None,'scopes':out,'requestsAttempted':0}
