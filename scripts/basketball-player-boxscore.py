"""Parse source-reported player stats from a previously validated ESPN final Summary.
No inferred starters, no inferred DNP zeros, no network access.
"""
import re
LABELS={'PTS','REB','AST','STL','BLK','TO','PF','OREB','DREB','MIN'}
def integer(v):
    if type(v) is int:return v if 0<=v<=10000 else None
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}',v) and int(v)<=10000:return int(v)
    return None
def minutes(v):
    if isinstance(v,str) and re.fullmatch(r'\d{1,3}:[0-5]\d',v):
        m,s=map(int,v.split(':'))
        return m*60+s
    # Do not infer seconds from a source's rounded integer minutes.
    return None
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
                if 'MIN' in labels:parsed['MIN']=values[labels.index('MIN')] if isinstance(values[labels.index('MIN')],str) and re.fullmatch(r'\d{1,3}(?::[0-5]\d)?',values[labels.index('MIN')]) else None
                if 'MIN' in parsed:parsed['seconds']=minutes(parsed['MIN'])
            players.append({'playerId':pid,'name':name,'starter':starter,'didNotPlay':dnp,'stats':parsed})
        if sum(p['stats'].get('PTS',0) for p in players)!=score[i]:return None
        if sum(p['starter'] for p in players)!=5:return None
        teams.append({'teamId':tid,'players':sorted(players,key=lambda p:(not p['starter'],p['didNotPlay'],p['playerId']))})
    return {'basis':'exact_final_espn_player_boxscore_reconciled_points','teams':teams}
