"""Exact, source-only completed game player statistics.
Use a reviewed retained game, a single existing reserved request, and no
cross-provider ID join. Never infer DNP or shooting field semantics.
"""
import datetime as dt
import json
import pathlib
import re
import runpy
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
M=T['M']; L=T['L']; SOURCE=T['SOURCE']
ENDPOINT='/games/statistics/players'
def obj(v):return v if isinstance(v,dict) else {}
def count(v):return v if type(v) is int and 0<=v<=10000 else None
def ident(v):return str(v) if type(v) is int and v>0 else None
def path(dist,day,mid):
    if not re.fullmatch(r'[1-9][0-9]{0,11}',mid) or dt.date.fromisoformat(day).isoformat()!=day:raise ValueError('invalid scope')
    return dist/'basketball-api'/'player-stats'/day/(mid+'.json.gz')
def final(row,stamp):
    score=row.get('score')
    start=M['instant'](row.get('start'))
    return (row.get('provider')=='API-Basketball' and row.get('source')==SOURCE and row.get('status')=='completed'
        and not row.get('sourceConflicts') and start and start<=stamp and isinstance(score,list) and len(score)==2
        and all(count(v) is not None for v in score) and score[0]!=score[1]
        and row.get('winner')==(1 if score[0]>score[1] else 2))
# Only fields already supported by the native response parser are repairable.
RECOVERY_KEYS=('REB','AST','STL','BLK','TO','PF')
def player_index(teams,row):
    if not isinstance(teams,list) or len(teams)!=2:return None
    index={}
    for i,t in enumerate(teams):
        if not isinstance(t,dict) or t.get('teamId')!=ident(row.get(('aId','bId')[i])) or not isinstance(t.get('players'),list):return None
        starters=points=0
        for p in t['players']:
            if not isinstance(p,dict) or not isinstance(p.get('playerId'),str) or not re.fullmatch(r'[1-9][0-9]*',p['playerId']) or p['playerId'] in index:return None
            st=p.get('stats')
            if not isinstance(st,dict) or count(st.get('PTS')) is None or type(p.get('starter')) is not bool or p.get('didNotPlay') is not False or not isinstance(p.get('name'),str) or not p['name'].strip():return None
            seconds=st.get('seconds');minute=st.get('MIN')
            m=re.fullmatch(r'(\d{1,3}):([0-5]\d)',minute) if isinstance(minute,str) else None
            if not m or type(seconds) is not int or not 0<seconds<=86400 or seconds!=int(m[1])*60+int(m[2]):return None
            starters+=int(p['starter']);points+=st['PTS']
            index[p['playerId']]=(t['teamId'],p)
        if starters!=5 or points!=row['score'][i]:return None
    return index

def verified_cache(old,row,stamp):
    checked=M['instant'](old.get('checkedAt'))
    return bool(old.get('status')=='ok' and old.get('provider')=='API-Basketball' and old.get('source')==SOURCE and old.get('sourceOnly') is True and old.get('basis')=='exact_native_final_player_points_reconciled' and old.get('fixture')==identity(row) and checked and M['instant'](row['start'])<=checked<=stamp and player_index(old.get('teams'),row) is not None)

def missing_stats(teams,row):
    index=player_index(teams,row)
    return None if index is None else sum(count(p['stats'].get(k)) is None for _,p in index.values() for k in RECOVERY_KEYS)

def strict_extension(old,new,row):
    a,b=player_index(old,row),player_index(new,row)
    if a is None or b is None or a.keys()!=b.keys():return False
    added=False
    for pid,(tid,p) in a.items():
        nt,q=b[pid]
        if tid!=nt or {k:v for k,v in p.items() if k!='stats'}!={k:v for k,v in q.items() if k!='stats'}:return False
        prior,fresh=p['stats'],q['stats']
        if any(k not in fresh or (fresh[k]!=v and not (k in RECOVERY_KEYS and v is None and count(fresh[k]) is not None)) for k,v in prior.items()):return False
        extra=fresh.keys()-prior.keys()
        if any(k not in RECOVERY_KEYS or count(fresh[k]) is None for k in extra):return False
        added=added or bool(extra) or any(prior[k]!=fresh[k] for k in prior)
    return added

def choose(dist,stamp):
    priority=T['priority_scopes'](dist)
    jobs=[]
    today=stamp.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    prefer_repair=stamp.astimezone(dt.timezone(dt.timedelta(hours=7))).hour in (4,16)
    # Keep new collection at eight days; inspect older retained repairs only
    # during the existing two repair opportunities.
    for offset in range(31 if prefer_repair else 8):
        day=(today-dt.timedelta(days=offset)).isoformat()
        board=L['safe_read'](dist/'basketball-api'/(day+'.json.gz'))
        checked=M['instant'](board.get('checkedAt'))
        rows=board.get('matches')
        if board.get('sport')!='basketball' or board.get('date')!=day or board.get('provider')!='API-Basketball' or board.get('source')!=SOURCE or board.get('sourceOnly') is not True or not checked or checked>stamp or not isinstance(rows,list):continue
        ids=Counter(r.get('sourceMatchId') for r in rows if isinstance(r,dict) and isinstance(r.get('sourceMatchId'),str))
        for r in rows:
            if not isinstance(r,dict) or not final(r,stamp) or r.get('date')!=day:continue
            mid=r.get('sourceMatchId');lid=r.get('leagueId');season=r.get('season');expected=priority.get(lid)
            if not isinstance(mid,str) or not re.fullmatch(r'[1-9][0-9]{0,11}',mid) or ids[mid]!=1 or r.get('id')!='api-basketball-'+mid or not T['valid_scope'](lid,season) or not expected:continue
            if r.get('country')!=expected[0] or r.get('competition') not in expected[1] or r.get('competitionType')!=expected[2]:continue
            if not ident(r.get('aId')) or not ident(r.get('bId')) or r['aId']==r['bId']:continue
            if L['coverage'](dist,lid,season,stamp).get('playerStatistics') is not True:continue
            old=L['safe_read'](path(dist,day,mid));at=M['instant'](old.get('attemptedAt'))
            repair=verified_cache(old,r,stamp)
            gaps=missing_stats(old.get('teams'),r) if repair else None
            if offset>=8 and not repair:continue
            if repair and not gaps:continue
            if at and (stamp-at).total_seconds()<7*86400:continue
            jobs.append((repair,at is not None,at.timestamp() if at else 0,-(gaps or 0),-M['instant'](r['start']).timestamp(),mid,r))
    if not jobs:return None
    # Use only the existing reserved request. Two daily slots prefer repair;
    # the remaining slots prefer previously unverified matches.
    preferred=[j for j in jobs if j[0]==prefer_repair] or jobs
    return min(preferred,key=lambda j:j[:-1])[-1]
def identity(row):
    return {k:row.get(k) for k in ('id','sourceMatchId','date','start','leagueId','season','aId','bId','score')}
def normalize(row,rows,stamp):
    if not final(row,stamp) or not isinstance(rows,list) or not 1<=len(rows)<=60:return None
    mid=row.get('sourceMatchId');ids=[ident(row.get(k)) for k in ('aId','bId')]
    if not all(ids) or ids[0]==ids[1]:return None
    teams={tid:[] for tid in ids};seen=set()
    for raw in rows:
        if not isinstance(raw,dict):return None
        pid=ident(obj(raw.get('player')).get('id'));name=obj(raw.get('player')).get('name')
        tid=ident(obj(raw.get('team')).get('id'));gid=ident(obj(raw.get('game')).get('id'))
        role=raw.get('type');minute=raw.get('minutes');pts=count(raw.get('points'))
        if gid!=mid or tid not in teams or not pid or pid in seen or not isinstance(name,str) or not name.strip() or role not in ('starters','bench') or pts is None:return None
        seen.add(pid)
        match=re.fullmatch(r'(\d{1,3}):([0-5]\d)',minute) if isinstance(minute,str) else None
        if not match:return None
        seconds=int(match[1])*60+int(match[2])
        # A zero-minute record is not evidence of DNP. A positive score at
        # zero minutes is ambiguous; do not publish that game.
        if seconds>86400 or (not seconds and pts):return None
        if not seconds:
            if role=='starters':return None
            continue
        stats={'PTS':pts,'MIN':minute,'seconds':seconds}
        for dst,src in [('REB',obj(raw.get('rebounds')).get('total')),('AST',raw.get('assists')),('STL',raw.get('steals')),('BLK',raw.get('blocks')),('TO',raw.get('turnovers')),('PF',raw.get('personal_fouls'))]:
            n=count(src)
            if n is not None:stats[dst]=n
        teams[tid].append({'playerId':pid,'name':name.strip(),'starter':role=='starters','didNotPlay':False,'stats':stats})
    out=[]
    for i,tid in enumerate(ids):
        players=teams[tid]
        if sum(p['starter'] for p in players)!=5 or sum(p['stats']['PTS'] for p in players)!=row['score'][i]:return None
        out.append({'teamId':tid,'players':players})
    return out
def store(dist,row,rows,stamp,denied=False):
    p=path(dist,row['date'],row['sourceMatchId']);old=L['safe_read'](p);at=M['instant'](old.get('attemptedAt'))
    if at and at>stamp:return {'status':'newer_cache_retained'}
    teams=None if denied else normalize(row,rows,stamp)
    status='plan_restricted' if denied else 'ok' if teams else 'unverified'
    if verified_cache(old,row,stamp):
        checked=M['instant'](old.get('checkedAt'))
        if not teams or stamp<=checked or not strict_extension(old['teams'],teams,row):
            # Keep the observation time and all verified fields unchanged.
            # Record the actual attempt separately for cooldown and plan denial.
            outcome='no_verified_extension' if teams else status
            M['save'](p,{**old,'attemptedAt':stamp.isoformat(),'lastAttemptStatus':outcome})
            return {'status':'verified_retained','lastAttemptStatus':outcome,'gameId':row['sourceMatchId']}
        status='ok'
    doc={'provider':'API-Basketball','source':SOURCE,'sourceOnly':True,'basis':'exact_native_final_player_points_reconciled','fixture':identity(row),'attemptedAt':stamp.isoformat(),'checkedAt':stamp.isoformat() if teams else None,'status':status,'teams':teams or []}
    M['save'](p,doc)
    return {'status':status,'gameId':row['sourceMatchId'],'players':sum(len(t['players']) for t in teams or [])}
def endpoint_pause(dist,stamp):
    # One explicit plan denial pauses this new endpoint for seven days.
    for p in (dist/'basketball-api'/'player-stats').glob('*/*.json.gz'):
        doc=L['safe_read'](p);at=M['instant'](doc.get('attemptedAt'))
        if (doc.get('status')=='plan_restricted' or doc.get('lastAttemptStatus')=='plan_restricted') and at and 0<=(stamp-at).total_seconds()<7*86400:return True
    return False
