"""Retain exact native football season evidence; never infer season from date/cache."""
import datetime as dt
import re
import copy
from urllib.parse import urlsplit,parse_qs

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t.timestamp() if t.tzinfo else None
    except (AttributeError,TypeError,ValueError,OverflowError):return None

def event_url(value,mid):
    if not isinstance(value,str):return False
    try:
        u=urlsplit(value)
        return u.scheme=='https' and u.netloc=='www.espn.com' and (re.search(r'/gameId/'+mid+r'(?:/|$)',u.path) is not None or parse_qs(u.query).get('gameId')==[mid])
    except ValueError:return False

def identity(row):
    if not isinstance(row,dict) or row.get('provider')!='ESPN' or row.get('sourceConflicts') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return None
    mid=row.get('id')
    ids=[str(row.get(k)) for k in ('aId','bId')]
    t=instant(row.get('start'))
    if not isinstance(mid,str) or not re.fullmatch(r'espn-football-[1-9]\d*',mid) or not all(re.fullmatch(r'[1-9]\d*',i) for i in ids) or ids[0]==ids[1] or t is None:return None
    return mid,tuple(ids),t

def completed_score(row):
    s=row.get('score')
    if row.get('status')!='completed' or row.get('winner') not in (1,2,'draw') or isinstance(row.get('winner'),bool) or not isinstance(s,list) or len(s)!=2 or not all(re.fullmatch(r'\d{1,4}',str(v)) for v in s):return None
    return tuple(map(int,s)),row['winner']

def native_contexts(row):
    ident=identity(row)
    if not ident:return []
    mid,ids,_=ident
    cs=row.get('sourceContexts') or []
    if not isinstance(cs,list):return []
    candidates={}
    for c in cs:
        if not isinstance(c,dict) or c.get('provider')!='ESPN':continue
        slug=c.get('leagueSlug');year=c.get('seasonYear');feed=c.get('feed');key=c.get('tableKey')
        if not isinstance(slug,str) or not re.fullmatch(r'[a-zA-Z0-9._-]+',slug) or slug=='all' or type(year) is not int or not 1900<=year<=2200 or feed!='soccer/'+slug or key!='ESPN|'+feed+'|'+str(year) or c.get('teamIds')!=list(ids) or c.get('tableEligible') is False or not isinstance(c.get('leagueName'),str) or not c['leagueName'].strip() or not event_url(c.get('source'),mid.removeprefix('espn-football-')):return []
        # Repeated identical native feed evidence is not a second league binding.
        signature=(feed,year,c['leagueName'].strip().casefold())
        candidates.setdefault(signature,c)
    if len(candidates)!=1:return []
    c=next(iter(candidates.values()))
    keys=row.get('tableKeys') or []
    if not isinstance(keys,list):return []
    native_keys={k for k in keys if isinstance(k,str) and k.startswith('ESPN|soccer/')}
    if native_keys and native_keys!={c['tableKey']}:return []
    return [copy.deepcopy(c)]

def project(record,best):
    # Only the selected native observation may supply season context.
    if identity(record) is None or identity(record)!=identity(best) or record.get('status')!=best.get('status') or (record.get('status')=='completed' and (completed_score(record) is None or completed_score(record)!=completed_score(best))):return False
    if record.get('sourceContexts'):return False
    cs=native_contexts(best)
    if not cs:return False
    keys=record.get('tableKeys') or []
    if not isinstance(keys,list):return False
    native_keys={k for k in keys if isinstance(k,str) and k.startswith('ESPN|soccer/')}
    if native_keys and native_keys!={cs[0]['tableKey']}:return False
    record['sourceContexts']=cs
    if cs[0]['tableKey'] not in keys:record['tableKeys']=[*keys,cs[0]['tableKey']]
    return True
