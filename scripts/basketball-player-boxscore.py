"""Parse source-reported player stats from a previously validated ESPN final Summary.
No inferred starters, no inferred DNP zeros, no network access.
"""
import datetime as dt
import re
LABELS={'PTS','REB','AST','STL','BLK','TO','PF','OREB','DREB','MIN'}
def integer(v):
    if type(v) is int:return v if 0<=v<=10000 else None
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}',v) and int(v)<=10000:return int(v)
    return None
def minutes(v):
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,3}:[0-5][0-9]',v):
        m,s=map(int,v.split(':'))
        return m*60+s
    # Do not infer seconds from a source's rounded integer minutes.
    return None
SHOOTING_PAIRS={'FG':('FGM','FGA'),'3PT':('3PM','3PA'),'FT':('FTM','FTA')}
SHOOTING_KEYS={k for pair in SHOOTING_PAIRS.values() for k in pair}


def valid_player_stats(stats):
    """Validate a non-DNP ESPN stat line after joining observed fields."""
    if not isinstance(stats, dict) or stats.keys() - LABELS - SHOOTING_KEYS - {'seconds'}:
        return False
    if type(stats.get('PTS')) is not int:
        return False
    for key in (LABELS | SHOOTING_KEYS) - {'MIN'}:
        value = stats.get(key)
        if value is not None and (type(value) is not int or integer(value) is None):
            return False

    # ESPN whole-minute strings are rounded. Only a clock can supply seconds.
    raw = stats.get('MIN')
    seconds = stats.get('seconds')
    if raw is not None and (not isinstance(raw, str) or not re.fullmatch(r'[0-9]{1,3}(?::[0-5][0-9])?', raw)):
        return False
    if seconds is not None and type(seconds) is not int:
        return False
    if minutes(raw) != seconds:
        return False

    rebounds = [stats.get(k) for k in ('OREB', 'DREB', 'REB')]
    if None not in rebounds and rebounds[0] + rebounds[1] != rebounds[2]:
        return False
    return valid_shooting({k: stats[k] for k in SHOOTING_KEYS if stats.get(k) is not None}, stats['PTS'])


def valid_shooting(shots, points):
    for made, attempted in SHOOTING_PAIRS.values():
        if (made in shots) != (attempted in shots):
            return False
        if made in shots and shots[made] > shots[attempted]:
            return False
    if {'FGM', 'FGA', '3PM', '3PA'} <= shots.keys():
        if shots['3PM'] > shots['FGM'] or shots['3PA'] > shots['FGA']:
            return False
        if shots['3PA'] - shots['3PM'] > shots['FGA'] - shots['FGM']:
            return False
    return not SHOOTING_KEYS <= shots.keys() or 2 * shots['FGM'] + shots['3PM'] + shots['FTM'] == points


def shooting(labels,values,points):
    """Keep only complete made-attempted pairs. Missing is not zero."""
    result={}
    for label,(made,attempted) in SHOOTING_PAIRS.items():
        if label not in labels:continue
        v=values[labels.index(label)]
        if not isinstance(v,str):continue
        m=re.fullmatch(r'([0-9]{1,4})-([0-9]{1,4})',v.strip())
        if not m:continue
        a,b=map(int,m.groups())
        if a<=b:result.update({made:a,attempted:b})
    return result if valid_shooting(result, points) else {}

def missing_shooting(player_box):
    if not isinstance(player_box,dict):return True
    teams=player_box.get('teams')
    if not isinstance(teams,list) or not teams:return True
    return any(not SHOOTING_KEYS<=p.get('stats',{}).keys()
               for t in teams for p in t.get('players',[]) if not p.get('didNotPlay'))

def shooting_extension(old,new):
    """Only a strict shooting-field superset of the same player evidence."""
    if not isinstance(old,dict) or not isinstance(new,dict):return False
    if {k:v for k,v in old.items() if k not in ('teams','checkedAt')}!={k:v for k,v in new.items() if k not in ('teams','checkedAt')}:return False
    a,b=old.get('teams'),new.get('teams')
    if not isinstance(a,list) or not isinstance(b,list) or len(a)!=2 or len(b)!=2:return False
    added=False
    for x,y in zip(a,b):
        if x.get('teamId')!=y.get('teamId') or len(x.get('players',[]))!=len(y.get('players',[])):return False
        for p,q in zip(x['players'],y['players']):
            if {k:v for k,v in p.items() if k!='stats'}!={k:v for k,v in q.items() if k!='stats'}:return False
            prior,fresh=p.get('stats',{}),q.get('stats',{})
            if any(k not in fresh or fresh[k]!=v for k,v in prior.items()):return False
            extra=fresh.keys()-prior.keys()
            if not extra<=SHOOTING_KEYS or p.get('didNotPlay') and extra:return False
            added=added or bool(extra)
    return added

# Missing source counts are recoverable, including explicit zero. Do not
# change any previously verified count, player identity, role or minutes.
CORE_RECOVERY_KEYS={'REB','AST','STL','BLK','TO','PF','OREB','DREB'}
def missing_player_stats(player_box):
    if missing_shooting(player_box):return True
    return any(any(integer(p.get('stats',{}).get(k)) is None for k in CORE_RECOVERY_KEYS)
               for t in player_box['teams'] for p in t.get('players',[]) if not p.get('didNotPlay'))

def player_stats_extension(old,new):
    """Strict extension of the same independently parsed final player box."""
    if not isinstance(old,dict) or not isinstance(new,dict):return False
    if {k:v for k,v in old.items() if k not in ('teams','checkedAt')}!={k:v for k,v in new.items() if k not in ('teams','checkedAt')}:return False
    a,b=old.get('teams'),new.get('teams')
    if not isinstance(a,list) or not isinstance(b,list) or len(a)!=2 or len(b)!=2:return False
    allowed=CORE_RECOVERY_KEYS|SHOOTING_KEYS
    added=False
    for x,y in zip(a,b):
        if {k:v for k,v in x.items() if k!='players'}!={k:v for k,v in y.items() if k!='players'} or len(x.get('players',[]))!=len(y.get('players',[])):return False
        for p,q in zip(x['players'],y['players']):
            if {k:v for k,v in p.items() if k!='stats'}!={k:v for k,v in q.items() if k!='stats'}:return False
            prior,fresh=p.get('stats'),q.get('stats')
            if not isinstance(prior,dict) or not isinstance(fresh,dict):return False
            for k,v in prior.items():
                if k not in fresh:return False
                if fresh[k]!=v:
                    if k not in CORE_RECOVERY_KEYS or v is not None or type(fresh[k]) is not int or integer(fresh[k]) is None:return False
                    added=True
            extra=fresh.keys()-prior.keys()
            if not extra<=allowed or p.get('didNotPlay') and (extra or prior!=fresh):return False
            if any(type(fresh[k]) is not int or integer(fresh[k]) is None for k in extra):return False
            added=added or bool(extra)
    return added

def parse_players(doc,box):
    if not isinstance(box,dict) or box.get('basis')!='exact_final_espn_boxscore':return None
    ids=box.get('teamIds');score=box.get('score')
    if not isinstance(ids,list) or len(ids)!=2 or len(set(ids))!=2 or not isinstance(score,list) or len(score)!=2:return None
    groups=(doc.get('boxscore') or {}).get('players')
    if not isinstance(groups,list) or len(groups)!=2:return None
    seen=set();teams=[]
    for i,tid in enumerate(ids):
        found=[g for g in groups if isinstance(g,dict) and isinstance(g.get('team'),dict) and str(g['team'].get('id'))==tid]
        if len(found)!=1:return None
        stats=found[0].get('statistics')
        if not isinstance(stats,list) or len(stats)!=1 or not isinstance(stats[0],dict):return None
        group=stats[0];labels=group.get('labels');athletes=group.get('athletes')
        if not isinstance(labels,list) or any(not isinstance(k,str) for k in labels) or len(set(labels))!=len(labels) or 'PTS' not in labels or not isinstance(athletes,list) or not athletes:return None
        players=[]
        for p in athletes:
            if not isinstance(p,dict) or not isinstance(p.get('athlete'),dict):return None
            athlete=p['athlete'];pid=str(athlete.get('id'));name=athlete.get('displayName')
            if not re.fullmatch(r'[1-9][0-9]*',pid) or pid in seen or not isinstance(name,str) or not name.strip():return None
            seen.add(pid);dnp=p.get('didNotPlay');starter=p.get('starter')
            if type(dnp) is not bool or type(starter) is not bool or (dnp and starter):return None
            values=p.get('stats')
            if dnp:
                parsed={}
            else:
                if not isinstance(values,list) or len(values)!=len(labels):return None
                parsed={k:integer(v) for k,v in zip(labels,values) if k in LABELS and k!='MIN'}
                if parsed.get('PTS') is None:return None
                parsed.update(shooting(labels,values,parsed['PTS']))
                if 'MIN' in labels:
                    raw = values[labels.index('MIN')]
                    parsed['MIN'] = raw if isinstance(raw, str) and re.fullmatch(r'[0-9]{1,3}(?::[0-5][0-9])?', raw) else None
                    parsed['seconds'] = minutes(parsed['MIN'])
                if not valid_player_stats(parsed):
                    return None
            players.append({'playerId':pid,'name':name,'starter':starter,'didNotPlay':dnp,'stats':parsed})
        if sum(p['stats'].get('PTS',0) for p in players)!=score[i]:return None
        if sum(p['starter'] for p in players)!=5:return None
        teams.append({'teamId':tid,'players':sorted(players,key=lambda p:(not p['starter'],p['didNotPlay'],p['playerId']))})
    return {'basis':'exact_final_espn_player_boxscore_reconciled_points','teams':teams}


def player_profile_observations(doc, players, start=None):
    """Only explicitly supplied metadata from the reconciled ESPN player rows."""
    if not isinstance(players,dict) or players.get('basis')!='exact_final_espn_player_boxscore_reconciled_points':return []
    try:
        match_day = dt.datetime.fromisoformat(start).date() if start else dt.date.today()
    except (TypeError, ValueError):
        return []
    accepted={(t['teamId'],p['playerId']):p['name'] for t in players['teams'] for p in t['players']}
    def text(value,limit=100):
        return value.strip() if isinstance(value,str) and 0<len(value.strip())<=limit else None
    out=[]
    for group in (doc.get('boxscore') or {}).get('players',[]):
        tid=str(group['team']['id'])
        for row in group['statistics'][0]['athletes']:
            a=row['athlete'];pid=str(a.get('id'));name=a.get('displayName')
            if accepted.get((tid,pid))!=name:continue
            position=a.get('position');headshot=a.get('headshot');country=a.get('citizenship')
            fields={'position':text(position.get('displayName') or position.get('name') or position.get('abbreviation')) if isinstance(position,dict) else None,
                    'height':text(a.get('displayHeight'),40),'weight':text(a.get('displayWeight'),40),
                    'nationality':text(country)}
            birth=a.get('dateOfBirth')
            if isinstance(birth,str):
                try:
                    day = dt.date.fromisoformat(birth) if len(birth) == 10 else dt.datetime.fromisoformat(birth).date()
                    if birth[:10] == day.isoformat() and 1900 <= day.year and day < match_day:
                        fields['birthDate'] = day.isoformat()
                except ValueError:pass
            href=headshot.get('href') if isinstance(headshot,dict) else None
            if isinstance(href,str) and re.fullmatch(r'https://a\.espncdn\.com/[A-Za-z0-9_./%-]+\.(?:png|jpg|jpeg|webp)',href):fields['photo']=href
            fields={k:v for k,v in fields.items() if v is not None}
            if fields:out.append({'teamId':tid,'playerId':pid,'name':name,'fields':fields})
    return out
