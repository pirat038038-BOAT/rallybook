"""Offline, strict basketball box-score parser and efficiency calculation.

The input contract is an ESPN-style summary document, not a verified live feed.
No network requests, no writes, and no inferred zero statistics.
"""
import datetime as dt
import re

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):
        return None

def count(v):
    if type(v) is int:return v if 0<=v<=10000 else None
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,5}',v):
        n=int(v)
        return n if n<=10000 else None
    return None

def pair(v):
    if not isinstance(v,str) or not re.fullmatch(r'[0-9]{1,5}-[0-9]{1,5}',v):return None
    a,b=map(count,v.split('-'))
    return (a,b) if a is not None and b is not None and a<=b else None

SHOTS={'fieldGoalsMade-fieldGoalsAttempted':'fg','threePointFieldGoalsMade-threePointFieldGoalsAttempted':'three','freeThrowsMade-freeThrowsAttempted':'ft'}
COUNTS={'offensiveRebounds':'orb','defensiveRebounds':'drb','totalRebounds':'reb','assists':'ast','turnovers':'tov'}

def team_stats(group):
    items=group.get('statistics')
    if not isinstance(items,list):return {}
    found={}
    for item in items:
        if not isinstance(item,dict):continue
        k=item.get('name')
        if not isinstance(k,str):continue
        if k in SHOTS:
            name=SHOTS[k];v=pair(item.get('displayValue'))
        elif k in COUNTS:
            name=COUNTS[k];v=count(item.get('value',item.get('displayValue')))
        else:continue
        found.setdefault(name,[]).append(v)
    out={k:vs[0] for k,vs in found.items() if None not in vs and len(set(vs))==1}
    fg,three=out.get('fg'),out.get('three')
    if fg and three and (three[0]>fg[0] or three[1]>fg[1] or three[1]-three[0]>fg[1]-fg[0]):
        return {}
    return out

def parse_boxscore(row,doc):
    """Require exact final event, ordered home/away team IDs, start and scores."""
    if not isinstance(row,dict) or not isinstance(doc,dict) or row.get('provider')!='ESPN' or row.get('status')!='completed' or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False:return None
    mid=re.fullmatch(r'espn-basketball-([1-9][0-9]*)',str(row.get('id')))
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if not mid or ids[0]==ids[1] or not all(re.fullmatch(r'[1-9][0-9]*',v) for v in ids):return None
    scores=row.get('score');start=instant(row.get('start'))
    if not start or not isinstance(scores,list) or len(scores)!=2:return None
    scores=list(map(count,scores))
    if None in scores or type(row.get('winner')) not in (int,str) or row.get('winner')!=(1 if scores[0]>scores[1] else 2 if scores[1]>scores[0] else 'draw'):return None
    header=doc.get('header')
    if not isinstance(header,dict) or str(header.get('id'))!=mid[1]:return None
    comps=header.get('competitions')
    if not isinstance(comps,list) or len(comps)!=1 or not isinstance(comps[0],dict):return None
    c=comps[0]
    state=c.get('status')
    if not isinstance(state,dict) or not isinstance(state.get('type'),dict) or state['type'].get('completed') is not True:return None
    if instant(c.get('date'))!=start:return None
    teams=c.get('competitors')
    if not isinstance(teams,list) or len(teams)!=2:return None
    box=doc.get('boxscore')
    groups=box.get('teams') if isinstance(box,dict) else None
    if not isinstance(groups,list) or len(groups)!=2:return None
    out=[]
    for i,side in enumerate(('home','away')):
        matches=[t for t in teams if isinstance(t,dict) and t.get('homeAway')==side]
        if len(matches)!=1:return None
        t=matches[0]
        if not isinstance(t.get('team'),dict) or str(t['team'].get('id'))!=ids[i] or count(t.get('score'))!=scores[i]:return None
        found=[g for g in groups if isinstance(g,dict) and isinstance(g.get('team'),dict) and str(g['team'].get('id'))==ids[i]]
        if len(found)!=1:return None
        stats=team_stats(found[0])
        if all(k in stats for k in ('fg','three','ft')):
            if 2*stats['fg'][0]+stats['three'][0]+stats['ft'][0]!=scores[i]:return None
        out.append(stats)
    return {'basis':'exact_final_espn_boxscore','eventId':mid[1],'teamIds':ids,'score':scores,'start':row['start'],'teams':out}

def efficiency(parsed):
    """Estimate possessions with FGA + .44*FTA - ORB + TOV; never exact pace.

    The formula is a proposed convention, not a provider-reported possession.
    Average both sides' estimates as a common game denominator for ratings.
    """
    if not isinstance(parsed,dict) or parsed.get('basis')!='exact_final_espn_boxscore':return None
    teams=parsed.get('teams');scores=parsed.get('score')
    if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams) or not isinstance(scores,list) or len(scores)!=2 or any(count(v) is None for v in scores):return None
    est=[]
    for t in teams:
        if not all(k in t for k in ('fg','ft','orb','tov')):return None
        fg,ft=t['fg'],t['ft']
        if not all(isinstance(v,(tuple,list)) and len(v)==2 and all(type(n) is int and count(n) is not None for n in v) and v[0]<=v[1] for v in (fg,ft)):return None
        if any(type(t[k]) is not int or count(t[k]) is None for k in ('orb','tov')):return None
        p=fg[1]+.44*ft[1]-t['orb']+t['tov']
        if p<=0:return None
        est.append(p)
    denom=sum(est)/2
    a,b=map(int,scores)
    return {'basis':'estimated_common_game_possessions_0.44_fta','estimatedPossessions':round(denom,2),
            'teams':[{'offensiveRating':round(100*x/denom,2),'defensiveRating':round(100*y/denom,2),'netRating':round(100*(x-y)/denom,2)} for x,y in ((a,b),(b,a))]}

def self_test():
    row={'id':'espn-basketball-123','provider':'ESPN','status':'completed','aId':'1','bId':'2','start':'2026-12-10T12:00:00Z','score':[100,90],'winner':1}
    def group(tid,fg,three,ft):
        vals=[{'name':k,'displayValue':v} for k,v in zip(SHOTS,(fg,three,ft))]
        vals.extend([{'name':'offensiveRebounds','value':10},{'name':'turnovers','value':12}])
        return {'team':{'id':tid},'statistics':vals}
    doc={'header':{'id':'123','competitions':[{'date':row['start'],'status':{'type':{'completed':True}},'competitors':[{'homeAway':'home','team':{'id':'1'},'score':'100'},{'homeAway':'away','team':{'id':'2'},'score':'90'}]}]},'boxscore':{'teams':[group('2','35-80','10-25','10-20'),group('1','40-80','10-25','10-20')]}}
    p=parse_boxscore(row,doc)
    assert p and p['teams'][0]['fg']==(40,80)
    e=efficiency(p)
    assert e['estimatedPossessions']==90.8 and e['teams'][0]['netRating']==11.01
    assert parse_boxscore({**row,'aId':'2','bId':'1'},doc) is None
    assert parse_boxscore({**row,'score':[101,90]},doc) is None
    assert parse_boxscore({**row,'sourceConflicts':True},doc) is None
    assert efficiency({**p,'teams':[{},p['teams'][1]]}) is None
    print('PASS basketball boxscore identity, scoring reconciliation and estimated ratings')

if __name__=='__main__':
    self_test()
