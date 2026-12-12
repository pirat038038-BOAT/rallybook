"""Offline ESPN basketball Summary parser and estimated efficiency metrics."""
import argparse
import datetime as dt
import json
from pathlib import Path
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
COUNTS={'offensiveRebounds':'orb','defensiveRebounds':'drb','totalRebounds':'reb','assists':'ast',
        'turnovers':'tov','teamTurnovers':'team_tov','totalTurnovers':'total_tov','steals':'stl','blocks':'blk','fouls':'pf'}
RATING_BASIS='estimated_team_possessions_0.44_fta'

def stat_count(item):
    values=[count(item[k]) for k in ('value','displayValue') if item.get(k) is not None]
    return values[0] if values and len(set(values))==1 else None

def team_stats(group):
    items=group.get('statistics') if isinstance(group,dict) else None
    if not isinstance(items,list):return {}
    found={}
    for item in items:
        if not isinstance(item,dict):continue
        k=item.get('name')
        if not isinstance(k,str):continue
        if k in SHOTS:
            name=SHOTS[k];v=pair(item.get('displayValue'))
        elif k in COUNTS:
            name=COUNTS[k];v=stat_count(item)
        else:continue
        found.setdefault(name,[]).append(v)
    out={k:vs[0] for k,vs in found.items() if None not in vs and len(set(vs))==1}
    # ESPN publishes a total that does not always equal TO plus team TO.
    if 'total_tov' in found:
        out.pop('tov',None)
        if 'total_tov' in out:
            out['tov']=out.pop('total_tov')
            out['turnoverBasis']='totalTurnovers'
    elif 'tov' in out:
        if 'team_tov' not in found or out.get('team_tov')==0:out['turnoverBasis']='turnovers'
        else:del out['tov']
    out.pop('team_tov',None)
    fg,three=out.get('fg'),out.get('three')
    if fg and three and (three[0]>fg[0] or three[1]>fg[1] or three[1]-three[0]>fg[1]-fg[0]):
        del out['fg'],out['three']
    if all(k in out for k in ('orb','drb','reb')) and out['orb']+out['drb']!=out['reb']:
        del out['reb']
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
    if c.get('id') is not None and str(c['id'])!=mid[1]:return None
    league=header.get('league')
    slug=league.get('slug') if isinstance(league,dict) else None
    contexts=row.get('sourceContexts')
    feeds={ctx['feed'] for ctx in contexts if isinstance(ctx,dict) and ctx.get('provider')=='ESPN'
           and isinstance(ctx.get('feed'),str)} if isinstance(contexts,list) else set()
    if slug and feeds and feeds!={'basketball/'+str(slug)}:return None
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
        if t.get('id') is not None and str(t['id'])!=ids[i]:return None
        if t.get('winner') is not None and t['winner'] is not (scores[i]>scores[1-i]):return None
        found=[g for g in groups if isinstance(g,dict) and isinstance(g.get('team'),dict) and str(g['team'].get('id'))==ids[i]]
        if len(found)!=1:return None
        stats=team_stats(found[0])
        if all(k in stats for k in ('fg','three','ft')):
            if 2*stats['fg'][0]+stats['three'][0]+stats['ft'][0]!=scores[i]:return None
        out.append(stats)
    parsed={'basis':'exact_final_espn_boxscore','eventId':mid[1],'teamIds':ids,'score':scores,'start':row['start'],'teams':out}
    source=doc.get('source')
    if (isinstance(source,str) and re.fullmatch(r'https://site\.api\.espn\.com/apis/site/v2/sports/basketball/[a-z0-9-]+/summary\?event='+mid[1],source)
            and (not slug or source.endswith(f'/basketball/{slug}/summary?event={mid[1]}'))):
        parsed['source']=source
        if instant(doc.get('checkedAt')):parsed['checkedAt']=doc['checkedAt']
    return parsed

def valid_pair(values):
    if isinstance(values,(tuple,list)) and len(values)==2:
        made,attempted=map(count,values)
        if made is not None and attempted is not None and made<=attempted:return made,attempted
    return None,None

def box_counts(stats):
    fgm,fga=valid_pair(stats.get('fg'))
    threes,three_attempts=valid_pair(stats.get('three'))
    ftm,fta=valid_pair(stats.get('ft'))
    return {'FGM':fgm,'FGA':fga,'3PM':threes,'3PA':three_attempts,'FTM':ftm,'FTA':fta,
            **{key:count(stats.get(key.lower())) for key in ('ORB','DRB','REB','AST','TOV','STL','BLK','PF')}}

def possession_units(stats):
    """Keep estimates in hundredths to aggregate without intermediate rounding."""
    fga,fta,orb,tov=(stats[key] for key in ('FGA','FTA','ORB','TOV'))
    if None in (fga,fta,orb,tov):return None
    units=100*(fga-orb+tov)+44*fta
    return units if units>0 else None

def ratio(numerator,denominator,scale=1):
    return round(scale*numerator/denominator,2) if numerator is not None and denominator is not None and denominator>0 else None

def ratings(points_for,points_against,units):
    return {'offensiveRating':ratio(points_for,units,10000),'defensiveRating':ratio(points_against,units,10000),
            'netRating':ratio(points_for-points_against,units,10000)}

def game_inputs(parsed):
    if not isinstance(parsed,dict) or parsed.get('basis')!='exact_final_espn_boxscore':return None
    teams=parsed.get('teams');scores=parsed.get('score')
    if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams) or not isinstance(scores,list) or len(scores)!=2:return None
    points=list(map(count,scores))
    if None in points:return None
    return points,[box_counts(t) for t in teams]

def efficiency(parsed):
    """Calculate independent shooting metrics and team-denominator ratings."""
    inputs=game_inputs(parsed)
    if inputs is None:return None
    points,counts=inputs
    units=[possession_units(c) for c in counts]
    teams=[]
    for i,c in enumerate(counts):
        fgm,fga,three,fta=(c[k] for k in ('FGM','FGA','3PM','FTA'))
        effective=fgm+0.5*three if fgm is not None and three is not None else None
        true_shots=2*(100*fga+44*fta) if fga is not None and fta is not None else None
        teams.append({'stats':c,'turnoverBasis':parsed['teams'][i].get('turnoverBasis'),
                      'fgPct':ratio(fgm,fga,100),'threePointPct':ratio(three,c['3PA'],100),
                      'ftPct':ratio(c['FTM'],fta,100),'effectiveFgPct':ratio(effective,fga,100),
                      'trueShootingPct':ratio(points[i],true_shots,10000),
                      'estimatedPossessions':ratio(units[i],100),'assistTurnoverRatio':ratio(c['AST'],c['TOV']),
                      **ratings(points[i],points[1-i],units[i])})
    # Keep the previous game-level estimate as a separate value. Team ratings
    # use that side's own estimate, including when the opposing stats are absent.
    common_estimate=ratio(sum(units),200) if None not in units else None
    return {'basis':'estimated_common_game_possessions_0.44_fta','estimatedPossessions':common_estimate,
            'ratingBasis':RATING_BASIS,'teams':teams}

def aggregate_efficiency(games,team_id):
    """Aggregate a team's selected games, regardless of its home/away side."""
    team_id=str(team_id)
    if not isinstance(games,(list,tuple)) or not re.fullmatch(r'[1-9][0-9]*',team_id):return None
    seen={};points_for=points_against=units=games_with_possessions=0
    for parsed in games:
        inputs=game_inputs(parsed)
        if inputs is None:return None
        ids=parsed.get('teamIds');eid=str(parsed.get('eventId'))
        if (not isinstance(ids,list) or len(ids)!=2 or not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) for v in ids)
            or ids[0]==ids[1] or not re.fullmatch(r'[1-9][0-9]*',eid)):return None
        if team_id not in ids:continue
        identity=(ids,parsed.get('start'),inputs)
        if eid in seen:
            if seen[eid]!=identity:return None
            continue
        seen[eid]=identity
        i=ids.index(team_id);points,counts=inputs
        points_for+=points[i];points_against+=points[1-i]
        estimate=possession_units(counts[i])
        if estimate is not None:
            units+=estimate;games_with_possessions+=1
    if not seen:return None
    denominator=units if games_with_possessions==len(seen) else None
    return {'teamId':team_id,'basis':'summed_points_and_'+RATING_BASIS,'games':len(seen),
            'gamesWithPossessions':games_with_possessions,'pointsFor':points_for,'pointsAgainst':points_against,
            'estimatedPossessions':ratio(denominator,100),**ratings(points_for,points_against,denominator)}

def self_test():
    row={'id':'espn-basketball-123','provider':'ESPN','status':'completed','aId':'1','bId':'2','start':'2026-12-10T12:00:00Z','score':[100,90],'winner':1}
    def group(tid,fg,three,ft):
        vals=[{'name':k,'displayValue':v} for k,v in zip(SHOTS,(fg,three,ft))]
        values={'offensiveRebounds':10,'defensiveRebounds':30,'totalRebounds':40,'assists':24,
                'turnovers':11,'teamTurnovers':3,'totalTurnovers':12,'steals':6,'blocks':4,'fouls':17}
        vals.extend({'name':key,'displayValue':str(value)} for key,value in values.items())
        return {'team':{'id':tid},'statistics':vals}
    doc={'header':{'id':'123','competitions':[{'id':'123','date':row['start'],'status':{'type':{'completed':True}},
         'competitors':[{'homeAway':'home','id':'1','team':{'id':'1'},'score':'100','winner':True},
                        {'homeAway':'away','id':'2','team':{'id':'2'},'score':'90','winner':False}]}]},
         'boxscore':{'teams':[group('2','35-80','10-25','10-20'),group('1','40-80','10-25','10-20')]}}
    p=parse_boxscore(row,doc)
    assert p and p['teams'][0]['fg']==(40,80)
    e=efficiency(p)
    team=e['teams'][0]
    assert team['stats']=={'FGM':40,'FGA':80,'3PM':10,'3PA':25,'FTM':10,'FTA':20,'ORB':10,'DRB':30,
                           'REB':40,'AST':24,'TOV':12,'STL':6,'BLK':4,'PF':17}
    assert team['turnoverBasis']=='totalTurnovers' and team['assistTurnoverRatio']==2
    assert [team[k] for k in ('fgPct','threePointPct','ftPct','effectiveFgPct','trueShootingPct')]==[50,40,50,56.25,56.31]
    assert e['estimatedPossessions']==90.8 and team['estimatedPossessions']==90.8 and team['netRating']==11.01
    assert 'pace' not in e and all('pace' not in t for t in e['teams'])
    assert parse_boxscore({**row,'aId':'2','bId':'1'},doc) is None
    assert parse_boxscore({**row,'score':[101,90]},doc) is None
    assert parse_boxscore({**row,'sourceConflicts':True},doc) is None
    assert parse_boxscore({**row,'start':'2026-12-10T12:01:00Z'},doc) is None
    wrong_shots={**doc,'boxscore':{'teams':[doc['boxscore']['teams'][0],group('1','41-80','10-25','10-20')]}}
    assert parse_boxscore(row,wrong_shots) is None
    assert team_stats({'statistics':[{'name':'turnovers','displayValue':'9'},
                                    {'name':'totalTurnovers','displayValue':'unknown'}]})=={}
    assert 'tov' not in team_stats({'statistics':[{'name':'turnovers','displayValue':'9'},
                                                  {'name':'teamTurnovers','displayValue':'1'}]})
    partial=efficiency({**p,'teams':[{'fg':(0,0),'three':(0,0),'ft':(0,0),'orb':0,'tov':0,'ast':2},p['teams'][1]]})
    assert all(partial['teams'][0][k] is None for k in ('fgPct','threePointPct','ftPct','effectiveFgPct',
        'trueShootingPct','estimatedPossessions','offensiveRating','defensiveRating','netRating','assistTurnoverRatio'))
    assert partial['estimatedPossessions'] is None and partial['teams'][1]['offensiveRating']==99.12
    assert partial['teams'][0]['stats']['PF'] is None
    negative=efficiency({**p,'teams':[{**p['teams'][0],'orb':120},p['teams'][1]]})
    assert negative['teams'][0]['estimatedPossessions'] is None and negative['teams'][0]['fgPct']==50

    second={**p,'eventId':'124','teamIds':['2','1'],'score':[120,100],
            'teams':[{**p['teams'][1],'fg':(50,95)},{**p['teams'][0],'fg':(40,102)}]}
    assert efficiency(second)['teams'][1]['offensiveRating']==88.65
    combined=aggregate_efficiency([p,second,p],'1')
    assert (combined['games'],combined['pointsFor'],combined['pointsAgainst'],combined['estimatedPossessions'])==(2,200,210,203.6)
    assert [combined[k] for k in ('offensiveRating','defensiveRating','netRating')]==[98.23,103.14,-4.91]
    assert aggregate_efficiency([p,{**p,'score':[101,90]}],'1') is None
    incomplete=aggregate_efficiency([p,{**second,'teams':[second['teams'][0],{}]}],'1')
    assert incomplete['gamesWithPossessions']==1 and incomplete['offensiveRating'] is None
    print('PASS basketball boxscore binding, shooting, turnovers, null denominators and possession-weighted ratings')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture',type=Path,help='One retained canonical fixture as JSON')
    ap.add_argument('--summary',type=Path,help='The corresponding ESPN Summary JSON')
    args=ap.parse_args()
    if bool(args.fixture)!=bool(args.summary):ap.error('Provide both --fixture and --summary')
    if args.fixture:
        try:
            parsed=parse_boxscore(json.loads(args.fixture.read_text()),json.loads(args.summary.read_text()))
        except (ValueError,OSError) as e:
            ap.error(str(e))
        if parsed is None:ap.error('The summary did not match the verified final fixture')
        print(json.dumps({'boxscore':parsed,'efficiency':efficiency(parsed)},ensure_ascii=False,indent=2))
    else:self_test()
